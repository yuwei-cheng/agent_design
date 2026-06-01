"""Stage-0 PTC trace verification.

For each trace file, checks:
  1. The orchestrator calls python_repl and its code uses the bound document
     functions (search_document / read_document / get_document_text).
  2. The orchestrator makes ZERO direct mcp__officeqa__search_document /
     read_document / find_pdf_page tool calls (subagent calls don't count).
  3. A Phase 4.75 grounding-assertion block exists (python_repl code containing
     `assert` + `get_document_text` or `in src`).
  4. Turn-budget warnings — counted if present (normally 0).

Usage:
    python3 scripts/verify_ptc_trace.py --trace-dir /tmp/smoke_traces
"""
import argparse
import json
from pathlib import Path

REMOVED_ORCH_TOOLS = {
    "mcp__officeqa__search_document",
    "mcp__officeqa__read_document",
    "mcp__officeqa__find_pdf_page",
}
BOUND_FNS = ("search_document(", "read_document(", "get_document_text(", "list_documents(", "find_pdf_page(")


def analyze(trace_path: Path) -> dict:
    orch_repl_calls = 0
    orch_repl_with_bound_fns = 0
    orch_direct_text_tool_calls = []
    grounding_assertion_blocks = 0
    turn_warnings = 0
    repl_code_samples = []

    with open(trace_path, encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            is_orch = not e.get("subagent") and e.get("type") not in ("result", "subagent_result")
            for b in e.get("content", []) or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use":
                    name = b.get("name", "")
                    if is_orch and name in REMOVED_ORCH_TOOLS:
                        orch_direct_text_tool_calls.append(name)
                    if is_orch and name == "mcp__officeqa__python_repl":
                        orch_repl_calls += 1
                        code = (b.get("input") or {}).get("code", "") or ""
                        if any(fn in code for fn in BOUND_FNS):
                            orch_repl_with_bound_fns += 1
                            repl_code_samples.append(code[:300])
                        if "assert" in code and ("get_document_text" in code or "search_document" in code):
                            grounding_assertion_blocks += 1
                if b.get("type") == "text" and "<system_warning>" in (b.get("text") or ""):
                    turn_warnings += 1

    return {
        "uid": trace_path.stem.replace("_trace", ""),
        "orch_python_repl_calls": orch_repl_calls,
        "orch_repl_calls_using_bound_fns": orch_repl_with_bound_fns,
        "orch_direct_text_tool_calls": orch_direct_text_tool_calls,  # MUST be empty
        "grounding_assertion_blocks": grounding_assertion_blocks,    # SHOULD be >= 1
        "turn_budget_warnings_seen": turn_warnings,
        "repl_code_samples": repl_code_samples[:3],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace-dir", required=True)
    ap.add_argument("--verbose", action="store_true", help="Print REPL code samples")
    args = ap.parse_args()

    traces = sorted(Path(args.trace_dir).glob("*_trace.jsonl"))
    if not traces:
        print(f"No trace files in {args.trace_dir}")
        return

    all_pass = True
    for tp in traces:
        r = analyze(tp)
        ok_no_direct = len(r["orch_direct_text_tool_calls"]) == 0
        ok_uses_bound = r["orch_repl_calls_using_bound_fns"] > 0
        ok_assertion = r["grounding_assertion_blocks"] >= 1
        status = "PASS" if (ok_no_direct and ok_uses_bound and ok_assertion) else "WARN"
        if not (ok_no_direct and ok_uses_bound):
            status = "FAIL"
            all_pass = False
        print(f"[{status}] {r['uid']}: repl_calls={r['orch_python_repl_calls']} "
              f"using_bound_fns={r['orch_repl_calls_using_bound_fns']} "
              f"direct_text_tools={len(r['orch_direct_text_tool_calls'])} "
              f"assertion_blocks={r['grounding_assertion_blocks']} "
              f"turn_warnings={r['turn_budget_warnings_seen']}")
        if r["orch_direct_text_tool_calls"]:
            print(f"        !! direct calls: {r['orch_direct_text_tool_calls']}")
        if args.verbose:
            for s in r["repl_code_samples"]:
                print(f"        --- code: {s[:200]}")

    print()
    print("ALL PASS" if all_pass else "FAILURES PRESENT — orchestrator not in PTC mode")


if __name__ == "__main__":
    main()
