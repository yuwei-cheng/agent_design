"""
Run the OfficeQA agent evaluation.

Usage:
    python officeqa-agent/agent/run.py --output results_agent.jsonl
    python officeqa-agent/agent/run.py --limit 10
    python officeqa-agent/agent/run.py --difficulty easy
    python officeqa-agent/agent/run.py --resume
    python officeqa-agent/agent/run.py --concurrency 10
"""

import argparse
import asyncio
import csv
import json
import os
import random
import re
import sys
import traceback
from pathlib import Path

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Make the nvm-managed claude CLI visible to the SDK subprocess.
NVM_NODE_BIN = os.path.expanduser("~/.nvm/versions/node/v24.15.0/bin")
if NVM_NODE_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = NVM_NODE_BIN + ":" + os.environ.get("PATH", "")

from reward import score_answer
from agent.agent import Agent

DATA_PATH = os.path.join(REPO_ROOT, "officeqa_pro.csv")
DEFAULT_MODEL = "claude-opus-4-7"
DEFAULT_EFFORT = "max"
DEFAULT_OUTPUT = os.path.join(os.path.dirname(__file__), "results_agent.jsonl")
DEFAULT_CONCURRENCY = 15
DEFAULT_MAX_SUBAGENTS = 5
DEFAULT_TRACE_DIR: str | None = None


def extract_final_answer(text: str) -> str:
    """Pull content from <FINAL_ANSWER> tags; fall back to raw text."""
    if not text:
        return ""
    m = re.search(
        r"<FINAL_ANSWER>\s*(.*?)\s*</FINAL_ANSWER>", text, re.DOTALL | re.IGNORECASE
    )
    return m.group(1).strip() if m else text.strip()


def load_questions(
    csv_path: str,
    difficulty: str | None = None,
    limit: int | None = None,
) -> list[dict]:
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if difficulty:
        rows = [r for r in rows if r["difficulty"] == difficulty]
    if limit:
        rows = rows[:limit]
    return rows


def load_done_uids(output_path: str) -> set[str]:
    done: set[str] = set()
    if not os.path.exists(output_path):
        return done
    with open(output_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    done.add(json.loads(line)["uid"])
                except (json.JSONDecodeError, KeyError):
                    pass
    return done


async def run_one(
    row: dict,
    sem: asyncio.Semaphore,
    out_f,
    file_lock: asyncio.Lock,
    completed: list,
    total: int,
    model: str,
    effort: str,
    tolerance: float,
    retry_delay: float,
    trace_dir: str | None,
    max_subagents: int,
) -> dict:
    async with sem:
        uid = row["uid"]
        question = row["question"]
        ground_truth = row["answer"]

        def _make_agent():
            trace_path = (
                str(Path(trace_dir) / f"{uid}_trace.jsonl") if trace_dir else None
            )
            return Agent(model=model, effort=effort, max_turns=80, max_subagents=max_subagents, uid=uid, trace_path=trace_path)

        # Each question gets its own Agent so PythonREPL state is isolated.
        agent = _make_agent()

        max_retries = 4
        for attempt in range(max_retries):
            try:
                raw_response = await agent._run_async(question)
                predicted = extract_final_answer(raw_response)
                score = score_answer(ground_truth, predicted, tolerance=tolerance)
                status = "ok"
                error = None
                break
            except Exception:
                error = traceback.format_exc()
                if attempt < max_retries - 1:
                    wait = min(60.0, retry_delay * (2 ** attempt)) + random.uniform(0, 1)
                    await asyncio.sleep(wait)
                    agent = _make_agent()  # fresh agent resets REPL state and subagent semaphore
                else:
                    raw_response = ""
                    predicted = ""
                    score = 0.0
                    status = "error"

        result = {
            "uid": uid,
            "difficulty": row["difficulty"],
            "question": question,
            "ground_truth": ground_truth,
            "raw_response": raw_response,
            "predicted": predicted,
            "score": score,
            "model": model,
            "effort": effort,
            "tolerance": tolerance,
            "status": status,
            "error": error,
        }

        async with file_lock:
            out_f.write(json.dumps(result) + "\n")
            out_f.flush()
            completed.append(result)
            idx = len(completed)

        mark = "✓" if score == 1.0 else "✗"
        print(f"[{idx}/{total}] {uid} {mark}  gt={ground_truth!r:20s}  pred={predicted!r:20s}")

        return result


async def run_async(
    output_path: str,
    model: str,
    effort: str,
    tolerance: float,
    difficulty: str | None,
    limit: int | None,
    resume: bool,
    retry_delay: float,
    concurrency: int,
    trace_dir: str | None,
    max_subagents: int,
    exclude_uids: set[str] | None = None,
) -> None:
    questions = load_questions(DATA_PATH, difficulty=difficulty, limit=limit)
    done_uids = load_done_uids(output_path) if resume else set()
    skip = done_uids | (exclude_uids or set())
    pending = [q for q in questions if q["uid"] not in skip]

    if trace_dir:
        Path(trace_dir).mkdir(parents=True, exist_ok=True)

    print(f"Model: {model} | Effort: {effort} | Total: {len(questions)} | Pending: {len(pending)} | Concurrency: {concurrency}")

    sem = asyncio.Semaphore(concurrency)
    file_lock = asyncio.Lock()
    completed: list[dict] = []
    total = len(pending)

    with open(output_path, "a", encoding="utf-8") as out_f:
        tasks = [
            run_one(row, sem, out_f, file_lock, completed, total, model, effort, tolerance, retry_delay, trace_dir, max_subagents)
            for row in pending
        ]
        await asyncio.gather(*tasks)

    correct = sum(r["score"] == 1.0 for r in completed)
    print(f"\nDone. {correct}/{len(completed)} correct. Results written to {output_path}")


def run(
    output_path: str,
    model: str,
    effort: str,
    tolerance: float,
    difficulty: str | None,
    limit: int | None,
    resume: bool,
    retry_delay: float,
    concurrency: int,
    trace_dir: str | None,
    max_subagents: int,
    exclude_uids: set[str] | None = None,
) -> None:
    asyncio.run(run_async(output_path, model, effort, tolerance, difficulty, limit, resume, retry_delay, concurrency, trace_dir, max_subagents, exclude_uids))


def main() -> None:
    parser = argparse.ArgumentParser(description="OfficeQA agent runner")
    parser.add_argument(
        "--output",
        default=DEFAULT_OUTPUT,
        help="Output JSONL file (default: results_agent.jsonl)",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Anthropic model to use (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--effort",
        default=DEFAULT_EFFORT,
        choices=["low", "medium", "high", "xhigh", "max"],
        help=f"Thinking effort level for the orchestrator (default: {DEFAULT_EFFORT})",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=0.0,
        help="Numerical tolerance for scoring (default: 0.0 = exact)",
    )
    parser.add_argument(
        "--difficulty",
        choices=["easy", "hard"],
        default=None,
        help="Filter questions by difficulty",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Run only the first N questions",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip questions already in the output file",
    )
    parser.add_argument(
        "--retry-delay",
        type=float,
        default=5.0,
        help="Seconds to wait after an API error (default: 5.0)",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=DEFAULT_CONCURRENCY,
        help=f"Number of questions to run in parallel (default: {DEFAULT_CONCURRENCY})",
    )
    parser.add_argument(
        "--trace-dir",
        default=DEFAULT_TRACE_DIR,
        help="Directory to write per-question trace JSONL files (default: no tracing)",
    )
    parser.add_argument(
        "--max-subagents",
        type=int,
        default=DEFAULT_MAX_SUBAGENTS,
        help=f"Max subagents running concurrently per question (default: {DEFAULT_MAX_SUBAGENTS})",
    )
    parser.add_argument(
        "--exclude-uids",
        nargs="+",
        default=[],
        metavar="UID",
        help="UIDs to skip (space-separated)",
    )
    args = parser.parse_args()

    run(
        output_path=args.output,
        model=args.model,
        effort=args.effort,
        tolerance=args.tolerance,
        difficulty=args.difficulty,
        limit=args.limit,
        resume=args.resume,
        retry_delay=args.retry_delay,
        concurrency=args.concurrency,
        trace_dir=args.trace_dir,
        max_subagents=args.max_subagents,
        exclude_uids=set(args.exclude_uids) if args.exclude_uids else None,
    )


if __name__ == "__main__":
    main()
