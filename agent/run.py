"""
Run the OfficeQA agent evaluation.

Usage:
    python officeqa-agent/agent/run.py --output results_agent.jsonl
    python officeqa-agent/agent/run.py --limit 10
    python officeqa-agent/agent/run.py --difficulty easy
    python officeqa-agent/agent/run.py --resume
"""

import argparse
import csv
import json
import os
import re
import sys
import time
import traceback

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reward import score_answer
from agent.agent import Agent

DATA_PATH = os.path.join(REPO_ROOT, "officeqa_pro.csv")
DEFAULT_MODEL = "claude-opus-4-7"
DEFAULT_OUTPUT = os.path.join(os.path.dirname(__file__), "results_agent.jsonl")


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


def run(
    output_path: str,
    model: str,
    tolerance: float,
    difficulty: str | None,
    limit: int | None,
    resume: bool,
    retry_delay: float,
) -> None:
    questions = load_questions(DATA_PATH, difficulty=difficulty, limit=limit)
    done_uids = load_done_uids(output_path) if resume else set()
    pending = [q for q in questions if q["uid"] not in done_uids]

    print(f"Model: {model} | Total: {len(questions)} | Pending: {len(pending)}")

    agent = Agent(model=model, max_turns=50)

    with open(output_path, "a", encoding="utf-8") as out_f:
        for i, row in enumerate(pending):
            uid = row["uid"]
            question = row["question"]
            ground_truth = row["answer"]

            print(f"[{i + 1}/{len(pending)}] {uid} ...", end=" ", flush=True)

            try:
                raw_response = agent.run(question)
                predicted = extract_final_answer(raw_response)
                score = score_answer(ground_truth, predicted, tolerance=tolerance)
                status = "ok"
                error = None
            except Exception:
                raw_response = ""
                predicted = ""
                score = 0.0
                status = "error"
                error = traceback.format_exc()
                time.sleep(retry_delay)

            result = {
                "uid": uid,
                "difficulty": row["difficulty"],
                "question": question,
                "ground_truth": ground_truth,
                "raw_response": raw_response,
                "predicted": predicted,
                "score": score,
                "model": model,
                "tolerance": tolerance,
                "status": status,
                "error": error,
            }
            out_f.write(json.dumps(result) + "\n")
            out_f.flush()

            mark = "✓" if score == 1.0 else "✗"
            print(f"{mark}  gt={ground_truth!r:20s}  pred={predicted!r:20s}")

    print(f"\nDone. Results written to {output_path}")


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
    args = parser.parse_args()

    run(
        output_path=args.output,
        model=args.model,
        tolerance=args.tolerance,
        difficulty=args.difficulty,
        limit=args.limit,
        resume=args.resume,
        retry_delay=args.retry_delay,
    )


if __name__ == "__main__":
    main()
