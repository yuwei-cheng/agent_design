"""
Enrich OfficeQA run results with every metric recoverable from traces.

Produces a single canonical record per question so runs never need to be
repeated to answer new analysis questions:

  - predictions, raw responses, status/error               (from results JSONL)
  - scores at ALL tolerances (0.0, 0.001, 0.01, 0.05)      (recomputed via reward.py)
  - elapsed seconds, API turns, cost USD, token usage      (from trace result events)
  - tool-call counts by tool, subagent dispatch counts     (from trace assistant events)
  - permission denials                                     (from trace tool_result events)
  - transition vs prior runs (improved / regressed / same) (from comparison files)

Usage:
    python3 enrich_results.py \
        --results output/fresh_run_results.jsonl \
        --trace-dir output/logs/fresh_traces \
        --output output/fresh_run_enriched.json \
        [--compare output/correct_rerun_results.jsonl output/wrong_rerun_results.jsonl] \
        [--compare-baseline output/eval_proall_results.jsonl]
"""

import argparse
import csv
import json
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from reward import score_answer  # noqa: E402

TOLERANCES = [0.05, 0.01, 0.001, 0.0]
DENIAL_MARKERS = ("permission", "denied", "not allowed", "haven't granted")


def load_results(path: str) -> dict[str, dict]:
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                out[r["uid"]] = r
    return out


def rescore(ground_truth: str, predicted: str) -> dict[str, float]:
    scores = {}
    for tol in TOLERANCES:
        try:
            scores[str(tol)] = score_answer(ground_truth, predicted, tolerance=tol) if predicted else 0.0
        except Exception:
            scores[str(tol)] = 0.0
    return scores


def analyze_trace(trace_path: Path) -> dict:
    """Extract timing, cost, tool usage, and denial metrics from one trace file."""
    if not trace_path.exists():
        return {}

    timestamps = []
    tool_calls: Counter = Counter()
    subagent_dispatches = 0
    denials = 0
    orchestrator_result = None
    subagent_results = []
    orchestrator_turns = 0

    with open(trace_path, encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue

            if "ts" in e:
                try:
                    timestamps.append(datetime.fromisoformat(e["ts"]))
                except ValueError:
                    pass

            etype = e.get("type")
            if etype == "result":
                orchestrator_result = e
            elif etype == "subagent_result":
                subagent_results.append(e)
            else:
                # assistant turn (orchestrator if no subagent field, else subagent)
                if not e.get("subagent"):
                    orchestrator_turns += 1
                for b in e.get("content", []):
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use":
                        tool_calls[b.get("name", "?")] += 1
                        if b.get("name") == "mcp__officeqa__run_parallel_subagents":
                            inp = b.get("input", {}) or {}
                            search_tasks = inp.get("search_tasks", []) or []
                            web_tasks = inp.get("web_tasks", []) or []
                            n_tasks = (len(search_tasks) if isinstance(search_tasks, list) else 1) + \
                                      (len(web_tasks) if isinstance(web_tasks, list) else 1)
                            subagent_dispatches += n_tasks
                    elif b.get("type") == "tool_result":
                        content = str(b.get("content", "")).lower()
                        if any(m in content for m in DENIAL_MARKERS):
                            denials += 1

    elapsed_s = None
    if len(timestamps) >= 2:
        elapsed_s = (max(timestamps) - min(timestamps)).total_seconds()

    metrics = {
        "elapsed_s": elapsed_s,
        "orchestrator_turns": orchestrator_turns,
        "tool_calls": dict(tool_calls),
        "total_tool_calls": sum(tool_calls.values()),
        "subagent_dispatches": subagent_dispatches,
        "subagent_count": len(subagent_results),
        "permission_denials": denials,
    }

    if orchestrator_result:
        metrics["orchestrator"] = {
            "num_turns": orchestrator_result.get("num_turns"),
            "total_cost_usd": orchestrator_result.get("total_cost_usd"),
            "duration_ms": orchestrator_result.get("duration_ms"),
            "usage": orchestrator_result.get("usage"),
            "is_error": orchestrator_result.get("is_error"),
        }

    if subagent_results:
        metrics["subagents"] = {
            "total_cost_usd": sum(s.get("total_cost_usd") or 0 for s in subagent_results),
            "total_turns": sum(s.get("num_turns") or 0 for s in subagent_results),
            "errors": sum(1 for s in subagent_results if s.get("is_error")),
        }

    # Total question cost = orchestrator + all subagents
    orch_cost = (orchestrator_result or {}).get("total_cost_usd") or 0
    sub_cost = sum(s.get("total_cost_usd") or 0 for s in subagent_results)
    metrics["total_cost_usd"] = orch_cost + sub_cost

    return metrics


def exact(scores: dict | None) -> bool:
    return bool(scores) and scores.get("0.0") == 1.0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True)
    parser.add_argument("--trace-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--questions-csv", default="officeqa_pro.csv")
    parser.add_argument("--compare", nargs="*", default=[],
                        help="Prior-run results JSONL(s) to compute transitions against (merged)")
    parser.add_argument("--compare-baseline", default=None,
                        help="Baseline results JSONL for three-way comparison")
    args = parser.parse_args()

    results = load_results(args.results)
    questions = {r["uid"]: r for r in csv.DictReader(open(args.questions_csv, encoding="utf-8"))}
    trace_dir = Path(args.trace_dir)

    prior: dict[str, dict] = {}
    for p in args.compare:
        prior.update(load_results(p))
    baseline = load_results(args.compare_baseline) if args.compare_baseline else {}

    enriched = []
    for uid, r in sorted(results.items()):
        q = questions.get(uid, {})
        scores = rescore(r["ground_truth"], r.get("predicted", ""))
        trace_metrics = analyze_trace(trace_dir / f"{uid}_trace.jsonl")

        record = {
            "uid": uid,
            "question": r["question"],
            "ground_truth": r["ground_truth"],
            "difficulty": r.get("difficulty"),
            "source_files": q.get("source_files"),
            "predicted": r.get("predicted"),
            "raw_response": r.get("raw_response"),
            "status": r.get("status"),
            "error": r.get("error"),
            "model": r.get("model"),
            "effort": r.get("effort"),
            "scores": scores,
            "trace_metrics": trace_metrics,
            # E5: parsing_success enforcement (P2) — present in campaign-2+ runs
            "parsing_success": r.get("parsing_success"),
            "reformatted": r.get("reformatted"),
        }

        # Transitions vs prior run and baseline
        if prior.get(uid):
            p_scores = prior[uid].get("scores") or rescore(r["ground_truth"], prior[uid].get("predicted", ""))
            record["prior_run"] = {
                "predicted": prior[uid].get("predicted"),
                "scores": p_scores,
                "transition": ("held" if exact(p_scores) and exact(scores)
                               else "regressed" if exact(p_scores)
                               else "improved" if exact(scores)
                               else "still_wrong"),
            }
        if baseline.get(uid):
            b_scores = baseline[uid].get("scores") or rescore(r["ground_truth"], baseline[uid].get("predicted", ""))
            record["baseline"] = {
                "predicted": baseline[uid].get("predicted"),
                "scores": b_scores,
            }

        enriched.append(record)

    # ---- Run-level aggregates ----
    n = len(enriched)
    agg: dict = {"n": n}
    for tol in TOLERANCES:
        c = sum(1 for e in enriched if e["scores"].get(str(tol)) == 1.0)
        agg[f"accuracy_at_{tol}"] = {"correct": c, "total": n, "pct": round(c / n * 100, 2) if n else None}

    # E5: GT-ceiling exclusion — accuracy on the model-fixable subset only
    gt_ceiling_path = Path(__file__).parent / "output" / "campaign2" / "gt_ceiling_uids.json"
    if gt_ceiling_path.exists():
        ceiling_uids = set(json.loads(gt_ceiling_path.read_text())["uids"])
        fixable = [e for e in enriched if e["uid"] not in ceiling_uids]
        nf = len(fixable)
        cf = sum(1 for e in fixable if e["scores"].get("0.0") == 1.0)
        agg["accuracy_fixable_subset"] = {
            "correct": cf, "total": nf,
            "pct": round(cf / nf * 100, 2) if nf else None,
            "excluded_gt_ceiling_uids": sorted(ceiling_uids & set(results.keys())),
        }

    # E5: parsing_success rate (P2 target: 100%)
    ps_vals = [e["parsing_success"] for e in enriched if e.get("parsing_success") is not None]
    if ps_vals:
        agg["parsing_success"] = {
            "rate_pct": round(sum(ps_vals) / len(ps_vals) * 100, 2),
            "failures": [e["uid"] for e in enriched if e.get("parsing_success") is False],
            "reformat_rescues": [e["uid"] for e in enriched if e.get("reformatted")],
        }

    elapsed = [e["trace_metrics"].get("elapsed_s") for e in enriched if e["trace_metrics"].get("elapsed_s")]
    costs = [e["trace_metrics"].get("total_cost_usd") or 0 for e in enriched]
    if elapsed:
        agg["timing_s"] = {
            "mean": round(statistics.mean(elapsed), 1),
            "median": round(statistics.median(elapsed), 1),
            "p90": round(sorted(elapsed)[int(len(elapsed) * 0.9)], 1),
            "max": round(max(elapsed), 1),
        }
    agg["cost_usd"] = {"total": round(sum(costs), 2), "mean_per_question": round(statistics.mean(costs), 3) if costs else None}

    all_tools: Counter = Counter()
    for e in enriched:
        all_tools.update(e["trace_metrics"].get("tool_calls", {}))
    agg["tool_calls_total"] = dict(all_tools.most_common())
    agg["permission_denials_total"] = sum(e["trace_metrics"].get("permission_denials", 0) for e in enriched)
    agg["errors"] = [e["uid"] for e in enriched if e.get("status") != "ok"]

    if prior:
        transitions = Counter(e.get("prior_run", {}).get("transition") for e in enriched if e.get("prior_run"))
        agg["transitions_vs_prior"] = dict(transitions)

    output = {"aggregates": agg, "questions": enriched}
    Path(args.output).write_text(json.dumps(output, indent=2))

    # ---- Console summary ----
    print(f"Enriched {n} questions -> {args.output}\n")
    print("Accuracy:")
    for tol in TOLERANCES:
        a = agg[f"accuracy_at_{tol}"]
        print(f"  @ {tol}: {a['correct']}/{a['total']} = {a['pct']}%")
    if "timing_s" in agg:
        t = agg["timing_s"]
        print(f"Timing: mean {t['mean']}s, median {t['median']}s, p90 {t['p90']}s, max {t['max']}s")
    print(f"Cost: ${agg['cost_usd']['total']} total, ${agg['cost_usd']['mean_per_question']}/question")
    print(f"Permission denials: {agg['permission_denials_total']}")
    print(f"Errors: {agg['errors']}")
    if "accuracy_fixable_subset" in agg:
        a = agg["accuracy_fixable_subset"]
        print(f"Fixable-subset accuracy (GT-ceiling UIDs excluded): {a['correct']}/{a['total']} = {a['pct']}%")
    if "parsing_success" in agg:
        ps = agg["parsing_success"]
        print(f"parsing_success: {ps['rate_pct']}%  failures={ps['failures']}  reformat_rescues={ps['reformat_rescues']}")
    if "transitions_vs_prior" in agg:
        print(f"Transitions vs prior run: {agg['transitions_vs_prior']}")


if __name__ == "__main__":
    main()
