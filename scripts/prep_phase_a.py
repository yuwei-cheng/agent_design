"""Prepare per-UID input files for the Phase A error-analysis workflow.

Writes /tmp/phase_a/UID####.json for each dev-wrong UID, containing everything a
diagnosis agent needs: question, GT, prediction, fresh-run reasoning, source files,
category, May-12 diagnosis (if any), and trace path. Also writes an index plus
correct-question summaries used by the adversarial-verification stage.

Usage: python3 scripts/prep_phase_a.py
"""
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENRICHED = os.path.join(HERE, "output", "fresh_run_enriched.json")
FINDINGS = os.path.join(HERE, "output", "analysis_2026-05-31", "all_findings.json")
SPLITS = os.path.join(HERE, "output", "splits.json")
TRACES = os.path.join(HERE, "output", "logs", "fresh_traces")
OUTDIR = "/tmp/phase_a"


def main() -> None:
    os.makedirs(OUTDIR, exist_ok=True)
    enr = json.load(open(ENRICHED, encoding="utf-8"))
    findings = json.load(open(FINDINGS, encoding="utf-8"))
    splits = json.load(open(SPLITS, encoding="utf-8"))

    by_uid = {q["uid"]: q for q in enr["questions"]}
    findings_by_uid = {f["uid"]: f for f in findings}

    dev_uids: dict[str, str] = {}  # uid -> category
    for cat, uids in splits["dev_wrong"].items():
        for u in uids:
            dev_uids[u] = cat

    index = []
    for uid, cat in sorted(dev_uids.items()):
        q = by_uid[uid]
        may = findings_by_uid.get(uid)
        rec = {
            "uid": uid,
            "category": cat,
            "question": q["question"],
            "ground_truth": q["ground_truth"],
            "predicted": q["predicted"],
            "source_files": q.get("source_files", ""),
            "transition_vs_may": (q.get("prior_run") or {}).get("transition"),
            "may_predicted": (q.get("prior_run") or {}).get("predicted"),
            "baseline_predicted": (q.get("baseline") or {}).get("predicted"),
            "fresh_reasoning": q.get("raw_response", ""),
            "may_diagnosis": {
                "category": may.get("category"),
                "final_category": may.get("final_category"),
                "diagnosis": may.get("diagnosis"),
                "fix_suggestion": may.get("fix_suggestion"),
                "fixable": may.get("fixable"),
            } if may else None,
            "trace_path": os.path.join(TRACES, f"{uid}_trace.jsonl"),
            "scores": q["scores"],
        }
        path = os.path.join(OUTDIR, f"{uid}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rec, f, indent=2)
        index.append({"uid": uid, "category": cat, "input_path": path,
                      "trace_exists": os.path.exists(rec["trace_path"])})

    # Correct-question summaries for the adversarial verification stage
    correct = []
    for q in enr["questions"]:
        if q["scores"]["0.0"] == 1.0:
            correct.append({
                "uid": q["uid"],
                "question": q["question"],
                "ground_truth": q["ground_truth"],
                "predicted": q["predicted"],
                "source_files": q.get("source_files", ""),
                "transition_vs_may": (q.get("prior_run") or {}).get("transition"),
                "trace_path": os.path.join(TRACES, f"{q['uid']}_trace.jsonl"),
            })
    with open(os.path.join(OUTDIR, "correct_questions.json"), "w", encoding="utf-8") as f:
        json.dump(correct, f, indent=2)

    with open(os.path.join(OUTDIR, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=2)

    print(f"Wrote {len(index)} dev-UID input files + correct_questions.json ({len(correct)} correct) to {OUTDIR}")
    missing_traces = [r["uid"] for r in index if not r["trace_exists"]]
    if missing_traces:
        print(f"WARNING: missing traces for {missing_traces}")


if __name__ == "__main__":
    main()
