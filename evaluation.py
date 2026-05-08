#!/usr/bin/env python3
"""Evaluate predictions against ground truth with UID alignment."""

from __future__ import annotations

import argparse
import csv
from typing import Dict, Tuple

from reward import score_answer


def load_uid_to_answer(csv_path: str, answer_column: str) -> Dict[str, str]:
    """Load a mapping of uid -> answer from a CSV."""
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError(f"{csv_path} has no header row.")
        if "uid" not in reader.fieldnames:
            raise ValueError(f"{csv_path} must contain a 'uid' column.")
        if answer_column not in reader.fieldnames:
            raise ValueError(
                f"{csv_path} must contain an '{answer_column}' column. "
                f"Found columns: {reader.fieldnames}"
            )

        uid_to_answer: Dict[str, str] = {}
        for row in reader:
            uid = (row.get("uid") or "").strip()
            answer = (row.get(answer_column) or "").strip()
            if not uid:
                continue
            uid_to_answer[uid] = answer
    return uid_to_answer


def evaluate(
    ground_truth_map: Dict[str, str],
    prediction_map: Dict[str, str],
    tolerance: float,
) -> Tuple[int, int, float]:
    """Return (scored_count, matched_uid_count, avg_score)."""
    common_uids = sorted(set(ground_truth_map).intersection(prediction_map))
    if not common_uids:
        return 0, 0, 0.0

    total_score = 0.0
    scored_count = 0
    for uid in common_uids:
        gt = ground_truth_map[uid]
        pred = prediction_map[uid]
        try:
            score = score_answer(ground_truth=gt, predicted=pred, tolerance=tolerance)
        except Exception:
            score = 0.0
        total_score += score
        scored_count += 1

    avg_score = total_score / scored_count if scored_count else 0.0
    return scored_count, len(common_uids), avg_score


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate officeqa predictions by uid with tolerance-based scoring."
    )
    parser.add_argument(
        "--ground-truth-csv",
        default="officeqa_full.csv",
        help="CSV containing uid and ground-truth answer column (default: officeqa_full.csv).",
    )
    parser.add_argument(
        "--prediction-csv",
        default="officeqa_uid_question_answers.csv",
        help="CSV containing uid and predicted answer column.",
    )
    parser.add_argument(
        "--ground-truth-answer-column",
        default="answer",
        help="Ground truth answer column name.",
    )
    parser.add_argument(
        "--prediction-answer-column",
        default="answer",
        help="Predicted answer column name.",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=0.01,
        help="Tolerance passed to reward.score_answer (default: 0.01).",
    )
    args = parser.parse_args()

    gt_map = load_uid_to_answer(args.ground_truth_csv, args.ground_truth_answer_column)
    pred_map = load_uid_to_answer(args.prediction_csv, args.prediction_answer_column)

    gt_uids = set(gt_map)
    pred_uids = set(pred_map)
    common_uids = gt_uids.intersection(pred_uids)
    only_gt = gt_uids - pred_uids
    only_pred = pred_uids - gt_uids

    scored_count, matched_uid_count, avg_score = evaluate(
        ground_truth_map=gt_map,
        prediction_map=pred_map,
        tolerance=args.tolerance,
    )

    print(f"Tolerance: {args.tolerance}")
    print(f"Ground truth rows: {len(gt_uids)}")
    print(f"Prediction rows: {len(pred_uids)}")
    print(f"UID overlap rows: {matched_uid_count}")
    print(f"UIDs only in ground truth: {len(only_gt)}")
    print(f"UIDs only in predictions: {len(only_pred)}")
    print(f"Scored rows: {scored_count}")
    print(f"Total score: {avg_score * scored_count:.4f}")
    print(f"Average score: {avg_score:.6f}")


if __name__ == "__main__":
    main()
