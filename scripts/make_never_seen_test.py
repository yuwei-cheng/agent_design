"""Create the sealed never-seen test set for generalization testing.

Samples N easy questions from officeqa_full.csv (questions the agent has NEVER
been run on, and which are excluded from all hill-climbing analysis). The resulting
CSV is used exactly twice, at the very end of the campaign:
  1. Run the OLD agent (pre-campaign commit) on it
  2. Run the NEW agent (post-campaign) on it
The delta measures whether the campaign's changes generalize to unseen questions.

DO NOT inspect, analyze, or tune on these questions during the campaign.

Usage: python3 scripts/make_never_seen_test.py
"""
import csv
import os
import random

PARENT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL_CSV = os.path.join(PARENT, "officeqa_full.csv")
PRO_CSV = os.path.join(PARENT, "officeqa_pro.csv")
OUT_CSV = os.path.join(HERE, "output", "never_seen_test.csv")

SEED = 20260531
N = 30


def main() -> None:
    with open(FULL_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)
    with open(PRO_CSV, newline="", encoding="utf-8") as f:
        pro_uids = {r["uid"] for r in csv.DictReader(f)}

    easy = [r for r in rows if r["uid"] not in pro_uids]
    assert all(r["difficulty"] == "easy" for r in easy)

    rng = random.Random(SEED)
    sample = rng.sample(easy, N)
    sample.sort(key=lambda r: r["uid"])

    assert fieldnames is not None
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(sample)

    print(f"Wrote {len(sample)} never-seen easy questions to {OUT_CSV}")
    print(f"UIDs: {' '.join(r['uid'] for r in sample)}")
    print("SEALED: do not inspect or tune on these until the final generalization test.")


if __name__ == "__main__":
    main()
