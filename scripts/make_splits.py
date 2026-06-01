"""Create frozen dev/held-out/control splits for the hill-climbing campaign.

Anti-overfitting design: fixes are designed and iterated ONLY on dev UIDs.
Held-out UIDs are never analyzed or run during iterations — they are evaluated
only in final full runs as a generalization signal. Controls are currently-correct
UIDs at highest risk of regression; they ride along in every subset run.

Stratified by failure category, seeded for reproducibility.

Usage: python3 scripts/make_splits.py   # writes output/splits.json
"""
import json
import os
import random

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENRICHED = os.path.join(HERE, "output", "fresh_run_enriched.json")
OUT = os.path.join(HERE, "output", "splits.json")

SEED = 20260531

# Failure categories of the 51 wrong-at-exact UIDs in the fresh run (2026-05-31).
# Derived from cross-referencing output/analysis_2026-05-31/all_findings.json
# (May-12 diagnoses) with fresh_run_enriched.json transitions.
CATEGORIES: dict[str, list[str]] = {
    "vintage_wrong_source": [
        "UID0007", "UID0018", "UID0039", "UID0056", "UID0065", "UID0101",
        "UID0124", "UID0130", "UID0135", "UID0140", "UID0155", "UID0175",
        "UID0179", "UID0193", "UID0194", "UID0204", "UID0226", "UID0233",
        "UID0238",
    ],
    "convention_misinterpretation": [
        "UID0036", "UID0096", "UID0100", "UID0102", "UID0110", "UID0122",
        "UID0147", "UID0150", "UID0154", "UID0165", "UID0201", "UID0216",
        "UID0220", "UID0237", "UID0240",
    ],
    "new_regression": [
        "UID0010", "UID0049", "UID0059", "UID0062", "UID0084", "UID0149",
        "UID0214", "UID0219",
    ],
    "external_data": ["UID0172", "UID0177", "UID0183", "UID0188", "UID0223"],
    "ambiguous_hard": ["UID0030", "UID0227", "UID0230"],
    "scorer_bug": ["UID0120"],
}

# Held-out fraction per category (scorer_bug stays in dev: it is a documented
# scorer limitation, not a behavior we can tune on).
HOLDOUT_COUNTS = {
    "vintage_wrong_source": 5,
    "convention_misinterpretation": 4,
    "new_regression": 2,
    "external_data": 1,
    "ambiguous_hard": 1,
    "scorer_bug": 0,
}

# Controls part 1: questions fixed between May-12 and fresh run — the most
# regression-prone currently-correct questions.
RECENTLY_FIXED = [
    "UID0003", "UID0005", "UID0017", "UID0058", "UID0069", "UID0113",
    "UID0196", "UID0245", "UID0246",
]

N_STABLE_CONTROLS = 6  # additional stable-correct controls, sampled


def main() -> None:
    rng = random.Random(SEED)
    with open(ENRICHED, encoding="utf-8") as f:
        enr = json.load(f)

    wrong = {q["uid"] for q in enr["questions"] if q["scores"]["0.0"] != 1.0}
    categorized = {u for uids in CATEGORIES.values() for u in uids}
    assert categorized == wrong, (
        f"category lists out of sync with enriched results: "
        f"missing={sorted(wrong - categorized)} extra={sorted(categorized - wrong)}"
    )

    dev, held_out = {}, {}
    for cat, uids in CATEGORIES.items():
        uids_sorted = sorted(uids)
        n_hold = HOLDOUT_COUNTS[cat]
        held = sorted(rng.sample(uids_sorted, n_hold)) if n_hold else []
        dev[cat] = [u for u in uids_sorted if u not in held]
        held_out[cat] = held

    # Controls part 2: stable-correct questions with >=2 source docs (vintage-risk)
    # or statistical computation keywords (convention-risk).
    stat_kw = ("geometric mean", "regression", "correlation", "standard deviation",
               "variance", "CAGR", "Gini", "volatility", "moving average")
    candidates = []
    for q in enr["questions"]:
        uid = q["uid"]
        if uid in wrong or uid in RECENTLY_FIXED:
            continue
        # stable-correct = correct in fresh run AND correct in May run
        prior_ok = (q.get("prior_run") or {}).get("transition") == "held"
        if not prior_ok:
            continue
        n_docs = len([s for s in (q.get("source_files") or "").split("\n") if s.strip()])
        is_stat = any(k.lower() in q["question"].lower() for k in stat_kw)
        if n_docs >= 2 or is_stat:
            candidates.append(uid)
    stable_controls = sorted(rng.sample(sorted(candidates), N_STABLE_CONTROLS))

    controls = sorted(set(RECENTLY_FIXED) | set(stable_controls))

    splits = {
        "seed": SEED,
        "created": "2026-05-31",
        "source_run": "fresh_run_2026-05-31 (82/133 exact)",
        "policy": (
            "Dev UIDs: error analysis + fix design + subset iterations. "
            "Held-out UIDs: NEVER analyzed or run during iterations; evaluated only in "
            "final full runs as generalization signal. Controls: currently-correct, "
            "regression-prone; included in every subset run."
        ),
        "dev_wrong": dev,
        "held_out_wrong": held_out,
        "controls": {
            "recently_fixed": sorted(RECENTLY_FIXED),
            "stable_correct_sampled": stable_controls,
            "all": controls,
        },
        "counts": {
            "dev_wrong": sum(len(v) for v in dev.values()),
            "held_out_wrong": sum(len(v) for v in held_out.values()),
            "controls": len(controls),
        },
    }

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(splits, f, indent=2)

    print(f"Wrote {OUT}")
    print(f"  dev_wrong:      {splits['counts']['dev_wrong']}")
    for cat, uids in dev.items():
        print(f"    {cat}: {len(uids)}: {' '.join(uids)}")
    print(f"  held_out_wrong: {splits['counts']['held_out_wrong']}")
    for cat, uids in held_out.items():
        if uids:
            print(f"    {cat}: {len(uids)}: {' '.join(uids)}")
    print(f"  controls:       {splits['counts']['controls']}: {' '.join(controls)}")


if __name__ == "__main__":
    main()
