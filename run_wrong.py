"""
Re-run the new agent on questions that were answered incorrectly in the baseline
eval_proall_results.jsonl, using 15 parallel workers.

Usage:
    python officeqa-agent/run_wrong.py
    python officeqa-agent/run_wrong.py --tolerance 0.05   # count loose baseline wrongs
    python officeqa-agent/run_wrong.py --uids UID0005,UID0007
    python officeqa-agent/run_wrong.py --resume
    python officeqa-agent/run_wrong.py --concurrency 10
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
from pathlib import Path

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, AGENT_DIR)

# Make the nvm-managed claude CLI visible to the SDK subprocess.
NVM_NODE_BIN = os.path.expanduser("~/.nvm/versions/node/v24.15.0/bin")
if NVM_NODE_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = NVM_NODE_BIN + ":" + os.environ.get("PATH", "")

from reward import score_answer  # noqa: E402
from agent.agent import Agent    # noqa: E402

DATA_CSV = Path(AGENT_DIR) / "officeqa_pro.csv"
BASELINE_JSONL = Path(AGENT_DIR) / "output" / "eval_proall_results.jsonl"

OUTPUT_DIR = Path(AGENT_DIR) / "output"
OUTPUT_DIR.mkdir(exist_ok=True)
RESULTS_PATH = OUTPUT_DIR / "wrong_rerun_results.jsonl"
TRACE_PATH   = OUTPUT_DIR / "wrong_rerun_trace.jsonl"

MODEL     = "claude-opus-4-7"
MAX_TURNS = 80
TOLERANCES = [0.05, 0.01, 0.001, 0.0]


def extract_final_answer(text: str) -> str:
    if not text:
        return ""
    m = re.search(r"<FINAL_ANSWER>\s*(.*?)\s*</FINAL_ANSWER>", text, re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else text.strip()


def load_baseline() -> dict[str, dict]:
    if not BASELINE_JSONL.exists():
        raise FileNotFoundError(f"Baseline results not found: {BASELINE_JSONL}")
    out: dict[str, dict] = {}
    with BASELINE_JSONL.open() as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                out[r["uid"]] = r
    return out


def load_questions() -> list[dict]:
    with DATA_CSV.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_done_uids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    done: set[str] = set()
    with path.open() as f:
        for line in f:
            try:
                done.add(json.loads(line)["uid"])
            except (json.JSONDecodeError, KeyError):
                pass
    return done


def pick_wrong_rows(
    baseline: dict[str, dict],
    questions: list[dict],
    tolerance: float,
    uids: list[str] | None,
) -> list[dict]:
    """Return question rows that were wrong in the baseline at the given tolerance."""
    tol_key = str(tolerance)
    if uids:
        target = set(uids)
    else:
        target = {uid for uid, r in baseline.items()
                  if r.get("scores", {}).get(tol_key, 0) != 1.0}
    by_uid = {q["uid"]: q for q in questions}
    return [by_uid[uid] for uid in sorted(target) if uid in by_uid]


async def run_one(
    row: dict,
    baseline: dict[str, dict],
    sem: asyncio.Semaphore,
    out_f,
    file_lock: asyncio.Lock,
    completed: list,
    total: int,
    retry_delay: float,
) -> dict:
    async with sem:
        uid       = row["uid"]
        question  = row["question"]
        gt        = row["answer"]
        bl        = baseline.get(uid, {})

        agent = Agent(
            model=MODEL,
            max_turns=MAX_TURNS,
            trace_path=str(TRACE_PATH),
            uid=uid,
        )

        t0 = time.time()
        try:
            raw_response = await agent._run_async(question)
            predicted    = extract_final_answer(raw_response)
            scores       = {str(tol): score_answer(gt, predicted, tolerance=tol)
                            for tol in TOLERANCES}
            status, error = "ok", None
        except Exception:
            raw_response = ""
            predicted    = ""
            scores       = {str(tol): 0.0 for tol in TOLERANCES}
            status       = "error"
            error        = traceback.format_exc()
            await asyncio.sleep(retry_delay)
        dt = time.time() - t0

        record = {
            "uid":               uid,
            "difficulty":        row.get("difficulty", ""),
            "question":          question,
            "ground_truth":      gt,
            "predicted":         predicted,
            "raw_response":      raw_response,
            "scores":            scores,
            "model":             MODEL,
            "status":            status,
            "error":             error,
            "elapsed_s":         round(dt, 1),
            "baseline_predicted": bl.get("predicted"),
            "baseline_scores":   bl.get("scores"),
        }

        async with file_lock:
            out_f.write(json.dumps(record) + "\n")
            out_f.flush()
            completed.append(record)
            idx = len(completed)

        new_mark = "✓" if scores["0.0"] == 1.0 else ("≈" if scores["0.05"] == 1.0 else "✗")
        old_mark = "✓" if bl.get("scores", {}).get("0.0", 0) == 1.0 else (
                   "≈" if bl.get("scores", {}).get("0.05", 0) == 1.0 else "✗")
        delta = ("↑" if new_mark == "✓" and old_mark != "✓"
                 else "↓" if old_mark == "✓" and new_mark != "✓"
                 else "·")
        print(
            f"[{idx}/{total}] {uid} {delta} new={new_mark} old={old_mark} "
            f"({dt:.0f}s)  gt={gt!r:25s}  pred={predicted!r:35s}  "
            f"base={bl.get('predicted', '')!r}"
        )
        return record


def print_summary(records: list[dict], baseline: dict[str, dict]) -> None:
    if not records:
        return
    n = len(records)
    print("\n" + "=" * 90)
    print(f"SUMMARY  ({n} UIDs re-run)")
    print("=" * 90)
    print(f"\n{'Tolerance':>12}  {'New':>10}  {'Baseline':>10}  {'Δ':>8}")
    print("-" * 50)
    for tol in TOLERANCES:
        tol_key = str(tol)
        new_correct = sum(r["scores"].get(tol_key, 0) for r in records)
        bl_correct  = sum(
            baseline.get(r["uid"], {}).get("scores", {}).get(tol_key, 0)
            for r in records
        )
        delta_n   = new_correct - bl_correct
        delta_pct = delta_n / n * 100
        label = f"{tol * 100:.1f}%"
        print(f"{label:>12}  {new_correct:>5.0f}/{n}  {bl_correct:>5.0f}/{n}  "
              f"{delta_n:+.0f} ({delta_pct:+.1f}%)")

    print(f"\n{'UID':10s}  {'old':>4s}  {'new':>4s}  {'Δ':>3s}  gt vs pred")
    print("-" * 90)
    for r in sorted(records, key=lambda x: x["uid"]):
        old = baseline.get(r["uid"], {}).get("scores", {}).get("0.0", 0)
        new = r["scores"]["0.0"]
        d = "↑" if new > old else ("↓" if new < old else "·")
        print(
            f"{r['uid']:10s}  {old:>4.0f}  {new:>4.0f}  {d:>3s}  "
            f"gt={r['ground_truth']!r:25s}  pred={r['predicted']!r:30s}  "
            f"base={baseline.get(r['uid'], {}).get('predicted', '')!r}"
        )


async def run_async(args) -> None:
    baseline  = load_baseline()
    questions = load_questions()

    uids = [u.strip() for u in args.uids.split(",") if u.strip()] if args.uids else None
    pending_q = pick_wrong_rows(baseline, questions, tolerance=args.baseline_tolerance, uids=uids)

    done      = load_done_uids(RESULTS_PATH) if args.resume else set()
    pending   = [q for q in pending_q if q["uid"] not in done]

    print(f"Model: {MODEL}  max_turns: {MAX_TURNS}  concurrency: {args.concurrency}")
    print(f"Baseline wrong at tol={args.baseline_tolerance}: {len(pending_q)}  "
          f"Done: {len(done)}  Pending: {len(pending)}")
    print(f"Results → {RESULTS_PATH}")
    print(f"Trace   → {TRACE_PATH}\n")

    sem       = asyncio.Semaphore(args.concurrency)
    file_lock = asyncio.Lock()
    completed: list[dict] = []
    total = len(pending)

    with RESULTS_PATH.open("a") as out_f:
        tasks = [
            run_one(q, baseline.get(q["uid"], {}), sem, out_f, file_lock,
                    completed, total, args.retry_delay)
            for q in pending
        ]
        await asyncio.gather(*tasks)

    # Merge any previously-resumed records into the summary
    all_recs: list[dict] = []
    with RESULTS_PATH.open() as f:
        for line in f:
            if line.strip():
                try:
                    all_recs.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    target_uids = {q["uid"] for q in pending_q}
    print_summary([r for r in all_recs if r["uid"] in target_uids], baseline)


def main() -> None:
    p = argparse.ArgumentParser(description="Re-run new agent on baseline-wrong questions")
    p.add_argument(
        "--baseline-tolerance",
        type=float,
        default=0.0,
        dest="baseline_tolerance",
        help="Tolerance used to decide which baseline answers count as wrong (default: 0.0 = strict)",
    )
    p.add_argument(
        "--uids",
        default=None,
        help="Comma-separated UIDs to re-run (overrides --baseline-tolerance selection)",
    )
    p.add_argument(
        "--concurrency",
        type=int,
        default=15,
        help="Number of questions to run in parallel (default: 15)",
    )
    p.add_argument(
        "--retry-delay",
        type=float,
        default=5.0,
        dest="retry_delay",
        help="Seconds to wait after an API error (default: 5.0)",
    )
    p.add_argument(
        "--resume",
        action="store_true",
        help="Skip UIDs already written to the output file",
    )
    args = p.parse_args()
    asyncio.run(run_async(args))


if __name__ == "__main__":
    main()
