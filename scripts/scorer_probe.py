"""Probe reward.py scoring behavior to find format-only misses (free points).

For every currently-wrong question in the fresh run, test whether simple
reformatting of the predicted value would have scored 1.0. Also probes the
UID0120 comma-spacing scorer bug from both directions.

Usage: python3 scripts/scorer_probe.py
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from reward import score_answer  # noqa: E402

ENRICHED = os.path.join(HERE, "output", "fresh_run_enriched.json")


def variants(pred: str, gt: str) -> dict[str, str]:
    """Generate plausible reformattings of a prediction."""
    v: dict[str, str] = {}
    p = pred.strip()
    v["as_is"] = p

    # % sign toggles
    if p.endswith("%"):
        v["strip_pct"] = p[:-1]
    else:
        v["add_pct"] = p + "%"

    # x100 / /100 (percent-vs-decimal confusion)
    try:
        f = float(p.replace(",", "").replace("%", "").replace("[", "").replace("]", ""))
        v["x100"] = f"{f * 100:g}"
        v["div100"] = f"{f / 100:g}"
        v["x100_pct"] = f"{f * 100:g}%"
    except ValueError:
        pass

    # comma-space variants for list answers
    if "," in p:
        v["no_space_after_comma"] = re.sub(r",\s+", ",", p)
        v["space_after_comma"] = re.sub(r",(?=\S)", ", ", p)

    # thousands separators
    v["no_thousands_commas"] = re.sub(r"(?<=\d),(?=\d{3}\b)", "", p)

    # mirror GT's comma style exactly
    gt_s = gt.strip()
    if "," in gt_s and "," in p:
        if re.search(r",\S", gt_s):  # GT has no space after comma
            v["mirror_gt_no_space"] = re.sub(r",\s+", ",", p)
        else:
            v["mirror_gt_space"] = re.sub(r",(?=\S)", ", ", p)
    return v


def main() -> None:
    with open(ENRICHED, encoding="utf-8") as f:
        enr = json.load(f)

    wrong = [q for q in enr["questions"] if q["scores"]["0.0"] != 1.0]
    print(f"Currently wrong at exact: {len(wrong)}")
    print()

    free_points = []
    for q in wrong:
        uid, gt, pred = q["uid"], q["ground_truth"], q["predicted"]
        if not pred:
            continue
        hits = {}
        for name, vp in variants(pred, gt).items():
            if name == "as_is":
                continue
            try:
                if score_answer(gt, vp, tolerance=0.0) == 1.0:
                    hits[name] = vp
            except Exception as e:  # noqa: BLE001
                hits[f"{name}_ERROR"] = str(e)
        if hits:
            free_points.append((uid, gt, pred, hits))

    print("=" * 100)
    print(f"FORMAT-ONLY MISSES (reformatting the prediction scores 1.0): {len(free_points)}")
    print("=" * 100)
    for uid, gt, pred, hits in free_points:
        print(f"\n{uid}")
        print(f"  GT:   {gt!r}")
        print(f"  Pred: {pred!r}")
        for name, vp in hits.items():
            print(f"  -> {name}: {vp!r} scores 1.0")

    # Special probe: UID0120 both directions
    print()
    print("=" * 100)
    print("UID0120 SCORER-BUG PROBE")
    print("=" * 100)
    gt = "[44.00,231.52]"
    for pred in ["[44.00, 231.52]", "[44.00,231.52]", "44.00, 231.52", "44.00,231.52",
                 "[44.0, 231.52]", "44 231.52", "[44.00 231.52]"]:
        s = score_answer(gt, pred, tolerance=0.0)
        print(f"  GT={gt!r}  pred={pred!r}  -> {s}")

    # Also probe: GT with space (would the no-space rule hurt questions whose GT HAS a space?)
    print()
    gt2 = "[44.00, 231.52]"
    for pred in ["[44.00, 231.52]", "[44.00,231.52]"]:
        s = score_answer(gt2, pred, tolerance=0.0)
        print(f"  GT={gt2!r}  pred={pred!r}  -> {s}")

    # Survey: which GTs in the full dataset contain comma-separated lists with/without spaces
    print()
    print("=" * 100)
    print("GT FORMAT SURVEY (all 133 questions)")
    print("=" * 100)
    n_list_nospace, n_list_space = 0, 0
    for q in enr["questions"]:
        gt = q["ground_truth"]
        if re.search(r"\d,\d{1,2}\b", gt) and not re.search(r"\d,\d{3}\b", gt):
            n_list_nospace += 1
            print(f"  list-no-space GT: {q['uid']}: {gt!r}  (correct={q['scores']['0.0']})")
        elif ", " in gt and "[" in gt:
            n_list_space += 1
    print(f"\n  GTs with no-space comma lists: {n_list_nospace}, with space: {n_list_space}")


if __name__ == "__main__":
    main()
