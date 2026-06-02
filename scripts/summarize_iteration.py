"""Per-category transition summary for a hill-climbing iteration.

This implements the category-tracking evaluation methodology: for each failure
category and the control set, report which UIDs flipped correct/incorrect vs the
fresh-run baseline. This is the signal that matters — NOT the headline number
(run-to-run noise is +/-3pp).

Usage: python3 scripts/summarize_iteration.py --enriched output/<run>_enriched.json
"""
import argparse
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPLITS = os.path.join(HERE, "output", "splits.json")

# Known-unstable UIDs: flips here are weak evidence (HILLCLIMBING.md)
UNSTABLE = {"UID0010", "UID0049", "UID0059", "UID0062", "UID0084", "UID0149",
            "UID0214", "UID0219", "UID0005", "UID0058", "UID0069", "UID0113"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--enriched", required=True)
    ap.add_argument("--splits", default=SPLITS)
    args = ap.parse_args()

    enr = json.load(open(args.enriched, encoding="utf-8"))
    splits = json.load(open(args.splits, encoding="utf-8"))

    by_uid = {q["uid"]: q for q in enr["questions"]}

    uid_category: dict[str, str] = {}
    for cat, uids in splits["dev_wrong"].items():
        for u in uids:
            uid_category[u] = f"dev:{cat}"
    for u in splits["controls"]["all"]:
        uid_category[u] = "control"
    # Any other UID in the run that was correct in the fresh run = at-risk control
    # (added per-iteration from the experiment spec's at-risk watch lists)
    held_out = {u for uids in splits.get("held_out_wrong", {}).values() for u in uids}
    for q in enr["questions"]:
        u = q["uid"]
        if u not in uid_category and u not in held_out:
            uid_category[u] = "control:at_risk"

    # Per-category tallies
    print(f"{'category':42s} {'fixed':>6s} {'still_wrong':>12s} {'broke':>6s} {'held':>5s} {'missing':>8s}")
    print("-" * 85)

    total_fixed, total_broke = [], []
    cats = sorted(set(uid_category.values()))
    for cat in cats:
        uids = sorted(u for u, c in uid_category.items() if c == cat)
        fixed, still_wrong, broke, held, missing = [], [], [], [], []
        for u in uids:
            q = by_uid.get(u)
            if q is None:
                missing.append(u)
                continue
            now_correct = q["scores"]["0.0"] == 1.0
            was_correct = cat.startswith("control")  # controls were correct; dev:* were wrong
            if now_correct and not was_correct:
                fixed.append(u)
            elif now_correct and was_correct:
                held.append(u)
            elif not now_correct and was_correct:
                broke.append(u)
            else:
                still_wrong.append(u)
        total_fixed.extend(fixed)
        total_broke.extend(broke)
        print(f"{cat:42s} {len(fixed):>6d} {len(still_wrong):>12d} {len(broke):>6d} {len(held):>5d} {len(missing):>8d}")
        for u in fixed:
            tag = " (unstable)" if u in UNSTABLE else ""
            print(f"    + FIXED  {u}{tag}  pred={by_uid[u]['predicted']!r}")
        for u in broke:
            tag = " (unstable)" if u in UNSTABLE else ""
            print(f"    - BROKE  {u}{tag}  pred={by_uid[u]['predicted']!r}  gt={by_uid[u]['ground_truth']!r}")

    print("-" * 85)
    stable_fixed = [u for u in total_fixed if u not in UNSTABLE]
    stable_broke = [u for u in total_broke if u not in UNSTABLE]
    print(f"NET (all):    +{len(total_fixed)} fixed, -{len(total_broke)} broke  =>  {len(total_fixed) - len(total_broke):+d}")
    print(f"NET (stable): +{len(stable_fixed)} fixed, -{len(stable_broke)} broke  =>  {len(stable_fixed) - len(stable_broke):+d}")

    agg = enr.get("aggregates", {})
    print(f"\nRun aggregates: n={agg.get('n')}  exact={agg.get('accuracy_at_0.0')}  cost=${agg.get('cost_usd', {}).get('total', 0):.2f}")


if __name__ == "__main__":
    main()
