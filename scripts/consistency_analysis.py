"""Answer-consistency analysis across repeated runs (campaign 2, PTC validation).

The PTC port targets VARIANCE, so the primary metric is answer-consistency across
repeats — not the headline accuracy of any single run. This script compares:

  - Consistency rate: fraction of UIDs giving an equivalent answer in ALL runs of an arm
  - Per-run and mean accuracy (exact match)
  - McNemar exact test (binomial sign test on discordant per-question pairs) between arms
  - parsing_success rate (target: 100%)

Usage:
    python3 scripts/consistency_analysis.py \
        --new-runs output/campaign2/ptc_A_r1.jsonl output/campaign2/ptc_A_r2.jsonl output/campaign2/ptc_A_r3.jsonl \
        --baseline-runs output/validation_run1.jsonl output/validation_run2.jsonl \
        --runlist output/runlist_A_extraction_variance.json
"""
import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from reward import score_answer  # noqa: E402


def load_jsonl(path: str) -> dict[str, dict]:
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                out[r["uid"]] = r
    return out


def answers_equivalent(a: str, b: str) -> bool:
    """Two predictions count as the same answer if the scorer maps each onto the other."""
    if (a or "").strip() == (b or "").strip():
        return True
    if not a or not b:
        return False
    try:
        return (
            score_answer(a, b, tolerance=0.0) == 1.0
            and score_answer(b, a, tolerance=0.0) == 1.0
        )
    except Exception:
        return False


def is_correct(gt: str, pred: str) -> bool:
    if not pred:
        return False
    try:
        return score_answer(gt, pred, tolerance=0.0) == 1.0
    except Exception:
        return False


def binom_two_sided_p(k: int, n: int) -> float:
    """Exact two-sided binomial test p-value for k successes in n trials at p=0.5
    (= McNemar exact test on n discordant pairs, k in one direction)."""
    if n == 0:
        return 1.0
    p_obs = math.comb(n, k) * 0.5 ** n
    p = sum(
        math.comb(n, i) * 0.5 ** n
        for i in range(n + 1)
        if math.comb(n, i) * 0.5 ** n <= p_obs + 1e-12
    )
    return min(1.0, p)


def arm_stats(uids: list[str], runs: list[dict[str, dict]], label: str) -> dict:
    """Per-arm consistency + accuracy stats."""
    per_uid = {}
    for uid in uids:
        preds, gts, correct, parsing = [], [], [], []
        for run in runs:
            r = run.get(uid)
            if r is None:
                continue
            preds.append(r.get("predicted") or "")
            gts.append(r.get("ground_truth") or "")
            correct.append(is_correct(r.get("ground_truth") or "", r.get("predicted") or ""))
            if "parsing_success" in r:
                parsing.append(bool(r["parsing_success"]))
        if not preds:
            per_uid[uid] = None
            continue
        # consistency: every pairwise prediction equivalent
        consistent = all(
            answers_equivalent(preds[0], p) for p in preds[1:]
        ) if len(preds) > 1 else None
        per_uid[uid] = {
            "n_runs": len(preds),
            "preds": preds,
            "consistent": consistent,
            "correct_per_run": correct,
            "acc": sum(correct) / len(correct),
            "all_correct": all(correct),
            "all_wrong": not any(correct),
            "parsing_success": all(parsing) if parsing else None,
        }

    covered = [u for u in uids if per_uid[u] is not None]
    multi = [u for u in covered if per_uid[u]["consistent"] is not None]
    n_consistent = sum(1 for u in multi if per_uid[u]["consistent"])
    accs = []
    n_runs = max((per_uid[u]["n_runs"] for u in covered), default=0)
    for i in range(n_runs):
        run_correct = [per_uid[u]["correct_per_run"][i] for u in covered if per_uid[u]["n_runs"] > i]
        if run_correct:
            accs.append(sum(run_correct) / len(run_correct))
    parsing_vals = [per_uid[u]["parsing_success"] for u in covered if per_uid[u]["parsing_success"] is not None]

    return {
        "label": label,
        "per_uid": per_uid,
        "covered": covered,
        "consistency_rate": n_consistent / len(multi) if multi else None,
        "n_consistent": n_consistent,
        "n_multi": len(multi),
        "per_run_acc": accs,
        "mean_acc": sum(accs) / len(accs) if accs else None,
        "mean_per_uid_acc": sum(per_uid[u]["acc"] for u in covered) / len(covered) if covered else None,
        "parsing_success_rate": sum(parsing_vals) / len(parsing_vals) if parsing_vals else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-runs", nargs="+", required=True, help="JSONL result files for the NEW architecture")
    ap.add_argument("--baseline-runs", nargs="+", default=[], help="JSONL result files for the baseline")
    ap.add_argument("--runlist", required=True, help="Runlist JSON with all_uids")
    ap.add_argument("--json-out", default=None, help="Optional path to dump full JSON results")
    args = ap.parse_args()

    runlist = json.load(open(args.runlist, encoding="utf-8"))
    uids = runlist["all_uids"]

    new_runs = [load_jsonl(p) for p in args.new_runs]
    base_runs = [load_jsonl(p) for p in args.baseline_runs]

    new = arm_stats(uids, new_runs, "NEW (PTC)")
    base = arm_stats(uids, base_runs, "BASELINE") if base_runs else None

    print(f"Runlist: {args.runlist} ({len(uids)} UIDs) — {runlist.get('purpose', '')}")
    print(f"New runs: {len(new_runs)}  Baseline runs: {len(base_runs)}")
    print()

    # Per-UID table
    hdr = f"{'UID':10s} | {'NEW: consistent':16s} {'acc':>5s} {'preds':45s}"
    if base:
        hdr += f" | {'BASE: consistent':17s} {'acc':>5s}"
    print(hdr)
    print("-" * len(hdr))
    for uid in uids:
        n = new["per_uid"].get(uid)
        b = base["per_uid"].get(uid) if base else None
        n_cons = "—" if n is None else ("yes" if n["consistent"] else "NO" if n["consistent"] is not None else "n/a")
        n_acc = "—" if n is None else f"{n['acc']:.2f}"
        n_preds = "—" if n is None else " / ".join((p[:13] + "…" if len(p) > 14 else p) for p in n["preds"])
        line = f"{uid:10s} | {n_cons:16s} {n_acc:>5s} {n_preds:45s}"
        if base:
            b_cons = "—" if b is None else ("yes" if b["consistent"] else "NO" if b["consistent"] is not None else "n/a")
            b_acc = "—" if b is None else f"{b['acc']:.2f}"
            line += f" | {b_cons:17s} {b_acc:>5s}"
        print(line)

    print()
    for arm in filter(None, [new, base]):
        cr = arm["consistency_rate"]
        pr = arm["parsing_success_rate"]
        print(f"{arm['label']:12s}: consistency {arm['n_consistent']}/{arm['n_multi']}"
              f" = {cr * 100:.0f}%" if cr is not None else f"{arm['label']:12s}: consistency n/a", end="")
        print(f" | per-run acc {[f'{a:.2f}' for a in arm['per_run_acc']]}"
              f" | mean acc {arm['mean_acc'] * 100:.1f}%"
              f" | parsing_success {f'{pr * 100:.0f}%' if pr is not None else 'n/a'}")

    # McNemar between arms (per-question mean accuracy comparison)
    if base:
        improved, regressed, ties = [], [], []
        for uid in uids:
            n, b = new["per_uid"].get(uid), base["per_uid"].get(uid)
            if n is None or b is None:
                continue
            if n["acc"] > b["acc"] + 1e-9:
                improved.append(uid)
            elif n["acc"] < b["acc"] - 1e-9:
                regressed.append(uid)
            else:
                ties.append(uid)
        n_disc = len(improved) + len(regressed)
        p = binom_two_sided_p(len(improved), n_disc)
        print()
        print(f"McNemar (per-question mean-accuracy direction): +{len(improved)} improved, "
              f"-{len(regressed)} regressed, {len(ties)} ties")
        print(f"  improved: {improved}")
        print(f"  regressed: {regressed}")
        print(f"  exact two-sided p = {p:.4f}" + ("  (significant at 0.05)" if p < 0.05 else "  (NOT significant)"))

    if args.json_out:
        dump = {
            "runlist": args.runlist,
            "uids": uids,
            "new": {k: v for k, v in new.items() if k != "per_uid"},
            "new_per_uid": new["per_uid"],
            "baseline": ({k: v for k, v in base.items() if k != "per_uid"} if base else None),
            "baseline_per_uid": (base["per_uid"] if base else None),
        }
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(dump, f, indent=2, default=str)
        print(f"\nFull results written to {args.json_out}")


if __name__ == "__main__":
    main()
