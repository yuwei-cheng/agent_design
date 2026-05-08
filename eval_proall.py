"""
Evaluate the OfficeQA agent on questions from officeqa_pro.csv.

Usage:
    python officeqa-agent/eval_proall.py
    python officeqa-agent/eval_proall.py --resume
    python officeqa-agent/eval_proall.py --limit 10
    python officeqa-agent/eval_proall.py --concurrency 10

Each question runs in its own Agent instance so PythonREPL state never leaks
between questions. Use --concurrency to control how many run simultaneously.
"""

import argparse
import asyncio
import csv
import json
import os
import re
import sys
import time
import traceback

REPO_ROOT    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPLORE_DIR  = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR   = os.path.join(EXPLORE_DIR, "output")

sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, EXPLORE_DIR)

# Make the nvm-managed claude CLI visible to the SDK subprocess.
NVM_NODE_BIN = os.path.expanduser("~/.nvm/versions/node/v24.15.0/bin")
if NVM_NODE_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = NVM_NODE_BIN + ":" + os.environ.get("PATH", "")

from reward import score_answer
from agent.agent import Agent

DATA_PATH    = os.path.join(REPO_ROOT, "officeqa_pro.csv")
MODEL        = "claude-opus-4-6"
MAX_TURNS    = 80
CONCURRENCY  = 10   # questions running in parallel (set to 1 for sequential)
N_QUESTIONS  = None # None = all questions
TOLERANCES   = [0.05, 0.01, 0.001, 0.0]

DEFAULT_RESULTS = os.path.join(OUTPUT_DIR, "eval_proall_results.jsonl")
DEFAULT_TRACE   = os.path.join(OUTPUT_DIR, "eval_proall_trace.jsonl")


def extract_final_answer(text: str) -> str:
    if not text:
        return ""
    m = re.search(r"<FINAL_ANSWER>\s*(.*?)\s*</FINAL_ANSWER>", text, re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else text.strip()


def load_questions(n: int | None) -> list[dict]:
    with open(DATA_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows if n is None else rows[:n]


def load_done_uids(path: str) -> set[str]:
    done: set[str] = set()
    if not os.path.exists(path):
        return done
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    done.add(json.loads(line)["uid"])
                except (json.JSONDecodeError, KeyError):
                    pass
    return done


def print_accuracy_table(records: list[dict]) -> None:
    if not records:
        return
    n = len(records)
    print(f"\n{'Tolerance':>12}  {'Correct':>8}  {'Accuracy':>10}")
    print("-" * 36)
    for tol in TOLERANCES:
        correct = sum(r["scores"][str(tol)] for r in records)
        label = f"{tol*100:.1f}%"
        print(f"{label:>12}  {correct:>8.0f}  {correct/n*100:>9.1f}%")
    print()


async def run_one(
    row: dict,
    sem: asyncio.Semaphore,
    out_f,
    file_lock: asyncio.Lock,
    completed: list,
    total: int,
    retry_delay: float,
    trace_path: str | None,
) -> dict:
    async with sem:
        uid      = row["uid"]
        question = row["question"]
        gt       = row["answer"]

        # Each question gets its own Agent so PythonREPL state is isolated.
        agent = Agent(model=MODEL, max_turns=MAX_TURNS, trace_path=trace_path, uid=uid)

        try:
            raw_response = await agent._run_async(question)
            predicted    = extract_final_answer(raw_response)
            scores       = {str(tol): score_answer(gt, predicted, tolerance=tol) for tol in TOLERANCES}
            status       = "ok"
            error        = None
        except Exception:
            raw_response = ""
            predicted    = ""
            scores       = {str(tol): 0.0 for tol in TOLERANCES}
            status       = "error"
            error        = traceback.format_exc()
            await asyncio.sleep(retry_delay)

        record = {
            "uid":          uid,
            "difficulty":   row["difficulty"],
            "question":     question,
            "ground_truth": gt,
            "predicted":    predicted,
            "raw_response": raw_response,
            "scores":       scores,
            "model":        MODEL,
            "status":       status,
            "error":        error,
        }

        async with file_lock:
            out_f.write(json.dumps(record) + "\n")
            out_f.flush()
            completed.append(record)
            idx = len(completed)

        mark = "✓" if scores["0.0"] == 1.0 else "✗"
        tols = "  ".join(f"{t*100:.1f}%={'✓' if scores[str(t)] else '✗'}" for t in TOLERANCES)
        print(f"[{idx}/{total}] {uid} {mark}  {tols}  gt={gt!r:20s}  pred={predicted!r:20s}")

        return record


async def run_async(
    results_path: str,
    trace_path: str,
    limit: int,
    resume: bool,
    retry_delay: float,
    concurrency: int,
) -> None:
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    questions = load_questions(limit)
    done_uids = load_done_uids(results_path) if resume else set()
    pending   = [q for q in questions if q["uid"] not in done_uids]

    print(f"Model: {MODEL}  max_turns: {MAX_TURNS}  concurrency: {concurrency}")
    print(f"Total: {len(questions)}  Done: {len(done_uids)}  Pending: {len(pending)}")
    print(f"Results → {results_path}")
    print(f"Trace   → {trace_path}\n")

    # Load already-completed records for final summary
    finished: list[dict] = []
    if resume and os.path.exists(results_path):
        with open(results_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        finished.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass

    sem       = asyncio.Semaphore(concurrency)
    file_lock = asyncio.Lock()
    completed: list[dict] = []
    total     = len(pending)

    with open(results_path, "a", encoding="utf-8") as out_f:
        tasks = [
            run_one(row, sem, out_f, file_lock, completed, total, retry_delay, trace_path)
            for row in pending
        ]
        new_records = await asyncio.gather(*tasks)

    finished.extend(new_records)
    print(f"\nCompleted {len(finished)} questions.")
    print_accuracy_table(finished)


def run(
    results_path: str,
    trace_path: str,
    limit: int,
    resume: bool,
    retry_delay: float,
    concurrency: int,
) -> None:
    asyncio.run(run_async(results_path, trace_path, limit, resume, retry_delay, concurrency))


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate OfficeQA agent on pro questions")
    parser.add_argument("--results",     default=DEFAULT_RESULTS, help="Output JSONL for results")
    parser.add_argument("--trace",       default=DEFAULT_TRACE,   help="Output JSONL for LLM trace (sequential only)")
    parser.add_argument("--limit",       type=int,   default=None,        help="Limit to first N questions (default: all)")
    parser.add_argument("--resume",      action="store_true",              help="Skip already-completed questions")
    parser.add_argument("--retry-delay", type=float, default=5.0,         help="Seconds to wait after API error")
    parser.add_argument("--concurrency", type=int,   default=CONCURRENCY, help="Number of questions to run in parallel (default: 10)")
    args = parser.parse_args()

    run(
        results_path=args.results,
        trace_path=args.trace,
        limit=args.limit,
        resume=args.resume,
        retry_delay=args.retry_delay,
        concurrency=args.concurrency,
    )


if __name__ == "__main__":
    main()
