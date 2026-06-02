"""E3 organizer: group rollouts by UID into SUCCESS/FAILURE contrast groups.

Implements step (a) of the contrast-group skill drafting recipe
(output/research_techniques/synthesis.md §E3): collect every available rollout
(results JSONL + trace) for each UID across one or more runs, score it via
reward.py, and emit an index that a drafter session can walk.

Output: a directory with
  - index.json: per-UID list of rollouts {run, score, predicted, gt, trace_path}
  - contrast_uids.json: UIDs that have BOTH success and failure rollouts (the
    most informative contrast groups), plus always-fail and always-pass lists

Usage:
    python3 scripts/organize_contrast_groups.py \
        --runs output/campaign2/easy_mining_run1.jsonl \
        --trace-dirs output/logs/easy_mining_run1_traces \
        --output output/campaign2/contrast_groups_easy
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from reward import score_answer  # noqa: E402


def load_jsonl(path: str) -> list[dict]:
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                out.append(json.loads(line))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True, help="Results JSONL files (one per run)")
    ap.add_argument("--trace-dirs", nargs="+", required=True, help="Trace dirs (parallel to --runs)")
    ap.add_argument("--output", required=True, help="Output directory")
    args = ap.parse_args()

    if len(args.runs) != len(args.trace_dirs):
        sys.exit("--runs and --trace-dirs must have the same length")

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    index: dict[str, list[dict]] = {}
    for run_path, trace_dir in zip(args.runs, args.trace_dirs):
        run_name = Path(run_path).stem
        for r in load_jsonl(run_path):
            uid = r["uid"]
            try:
                score = score_answer(r["ground_truth"], r["predicted"], tolerance=0.0) if r.get("predicted") else 0.0
            except Exception:
                score = 0.0
            trace_path = Path(trace_dir) / f"{uid}_trace.jsonl"
            index.setdefault(uid, []).append({
                "run": run_name,
                "outcome": "SUCCESS" if score == 1.0 else "FAILURE",
                "score": score,
                "predicted": r.get("predicted"),
                "ground_truth": r["ground_truth"],
                "question": r["question"],
                "difficulty": r.get("difficulty"),
                "status": r.get("status"),
                "parsing_success": r.get("parsing_success"),
                "trace_path": str(trace_path) if trace_path.exists() else None,
            })

    contrast, always_fail, always_pass = [], [], []
    for uid, rollouts in sorted(index.items()):
        outcomes = {r["outcome"] for r in rollouts}
        if outcomes == {"SUCCESS", "FAILURE"}:
            contrast.append(uid)
        elif outcomes == {"FAILURE"}:
            always_fail.append(uid)
        else:
            always_pass.append(uid)

    (out_dir / "index.json").write_text(json.dumps(index, indent=2))
    summary = {
        "n_uids": len(index),
        "n_rollouts": sum(len(v) for v in index.values()),
        "contrast_uids": contrast,        # both success and failure rollouts exist
        "always_fail_uids": always_fail,  # failure analysis targets
        "always_pass_uids": always_pass,
    }
    (out_dir / "contrast_uids.json").write_text(json.dumps(summary, indent=2))

    print(f"Indexed {summary['n_rollouts']} rollouts across {summary['n_uids']} UIDs -> {out_dir}")
    print(f"  contrast groups (success+failure): {len(contrast)}: {contrast}")
    print(f"  always-fail: {len(always_fail)}: {always_fail}")
    print(f"  always-pass: {len(always_pass)}")


if __name__ == "__main__":
    main()
