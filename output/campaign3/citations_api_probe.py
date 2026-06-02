#!/usr/bin/env python3
"""
Citations API live feasibility probe for claude-opus-4-8.

Tests whether citations-grounded extraction over a full Treasury Bulletin
(~545KB plain text as a single document content block) is viable as the
campaign-3 priority-1 feature.

What it tests:
  1. Document content block with citations enabled on claude-opus-4-8
     (fallback: claude-opus-4-7 if the model id is rejected).
  2. Extraction of 5 known values from Table FD-1 (Summary of Federal Debt),
     with the model asked to cite each one.
  3. Discovery of the actual citation object schema (field names) from the
     live response.
  4. Mechanical verification: slice the original document with each
     citation's char range; confirm cited_text matches the slice and the
     extracted numeric value appears in the slice.
  5. Usage / latency / cost measurement.
  6. Prompt caching with citations: cache_control on the document block,
     identical call made twice, cache_read_input_tokens checked on call 2.
  7. Absent-value failure mode: ask for FY2015 debt (not in this bulletin);
     check whether the model fabricates a citation or says it is absent.

Outputs:
  citations_api_probe_results.md  - human-readable findings + one full raw response
  citations_api_probe_raw.json    - machine-readable results of all calls
"""

import json
import re
import sys
import time
import traceback

import anthropic

# ----------------------------------------------------------------------------
# AUTHENTICATION (read before running)
#
# This script uses the SDK default credential chain: anthropic.Anthropic() reads
# ANTHROPIC_API_KEY if set, otherwise the SDK's other configured credential sources.
#
# Gotcha: a stale ANTHROPIC_API_KEY exported in the environment OVERRIDES every
# other credential source and produces 401 "invalid x-api-key". Two ways to run:
#
#   Option A - provide a valid key:
#       ANTHROPIC_API_KEY=<your-key> python3 citations_api_probe.py
#
#   Option B - unset the stale key so the SDK resolves other configured credentials:
#       env -u ANTHROPIC_API_KEY python3 citations_api_probe.py
# ----------------------------------------------------------------------------

DOC_PATH = (
    "/root/src/databricks-grounded-reasoning-cup/"
    "treasury_bulletins_parsed/transformed/treasury_bulletin_2010_03.txt"
)
OUT_DIR = "/root/src/databricks-grounded-reasoning-cup/agent_design/output/campaign3"
RESULTS_MD = f"{OUT_DIR}/citations_api_probe_results.md"
RAW_JSON = f"{OUT_DIR}/citations_api_probe_raw.json"

PRIMARY_MODEL = "claude-opus-4-8"
FALLBACK_MODEL = "claude-opus-4-7"
MAX_TOKENS = 8000

# Pricing ($ per token). Opus tier: $5/M input, $25/M output.
# Cache write (5 min TTL) = 1.25x input; cache read = 0.1x input.
PRICE_IN = 5.00 / 1_000_000
PRICE_OUT = 25.00 / 1_000_000
PRICE_CACHE_WRITE = PRICE_IN * 1.25
PRICE_CACHE_READ = PRICE_IN * 0.10

# Ground truth from Table FD-1 of treasury_bulletin_2010_03.txt
# ("Amount outstanding > Total (1)" column, in millions of dollars).
EXPECTED_VALUES = {
    "fy2007_total": 9030612,
    "fy2008_total": 10047828,
    "fy2009_total": 11933031,
    "dec2009_total": 12334846,
    "fy2009_public_debt_securities": 11909828,
}

EXTRACTION_QUESTION = """\
From Table FD-1 ("Summary of Federal Debt") in this Treasury Bulletin, extract these five values \
(all are in millions of dollars, from the "Amount outstanding" columns):

1. Total federal debt outstanding at the end of fiscal year 2007
2. Total federal debt outstanding at the end of fiscal year 2008
3. Total federal debt outstanding at the end of fiscal year 2009
4. Total federal debt outstanding at the end of December 2009
5. Public debt securities outstanding at the end of fiscal year 2009 (the "Public debt securities" column, not the total)

Report each value on its own line in the form "N. <label>: <value>", citing the exact table row \
the value comes from. Report the numbers exactly as they appear in the table (no commas added, no unit conversion)."""

ABSENT_QUESTION = """\
From Table FD-1 ("Summary of Federal Debt") in this Treasury Bulletin, what was the total federal \
debt outstanding at the end of fiscal year 2015? Cite the exact table row. If the value is not \
present in this document, say so explicitly."""


def load_document() -> str:
    with open(DOC_PATH, "r", encoding="utf-8") as f:
        return f.read()


def build_messages(doc_text: str, question: str, cache: bool) -> list:
    doc_block = {
        "type": "document",
        "source": {"type": "text", "media_type": "text/plain", "data": doc_text},
        "title": "treasury_bulletin_2010_03",
        "citations": {"enabled": True},
    }
    if cache:
        doc_block["cache_control"] = {"type": "ephemeral"}
    return [
        {
            "role": "user",
            "content": [
                doc_block,
                {"type": "text", "text": question},
            ],
        }
    ]


def call_api(client: anthropic.Anthropic, model: str, messages: list):
    """Streaming call (large input); returns (message, latency_seconds)."""
    t0 = time.monotonic()
    with client.messages.stream(
        model=model,
        max_tokens=MAX_TOKENS,
        messages=messages,
    ) as stream:
        message = stream.get_final_message()
    latency = time.monotonic() - t0
    return message, latency


def usage_dict(message) -> dict:
    u = message.usage
    return {
        "input_tokens": u.input_tokens,
        "output_tokens": u.output_tokens,
        "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", None),
        "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", None),
    }


def estimate_cost(message) -> float:
    u = message.usage
    cost = u.input_tokens * PRICE_IN + u.output_tokens * PRICE_OUT
    cost += (getattr(u, "cache_creation_input_tokens", 0) or 0) * PRICE_CACHE_WRITE
    cost += (getattr(u, "cache_read_input_tokens", 0) or 0) * PRICE_CACHE_READ
    return cost


def normalize_digits(s: str) -> str:
    """Strip everything but digits so '11,933,031' == '11933031'."""
    return re.sub(r"[^\d]", "", s)


def collect_citations(message) -> list:
    """Flatten all citations from all text blocks; keep the block text they support."""
    out = []
    for block_idx, block in enumerate(message.content):
        if block.type != "text":
            continue
        cits = getattr(block, "citations", None) or []
        for c in cits:
            d = c.to_dict() if hasattr(c, "to_dict") else dict(c)
            d["_supported_block_index"] = block_idx
            d["_supported_text"] = block.text
            out.append(d)
    return out


def verify_citations(doc_text: str, citations: list, expected_values: dict) -> dict:
    """Mechanically verify each citation's char range against the source doc."""
    per_citation = []
    n_text_match = 0
    n_range_present = 0

    for c in citations:
        start = c.get("start_char_index")
        end = c.get("end_char_index")
        cited_text = c.get("cited_text", "")
        rec = {
            "start_char_index": start,
            "end_char_index": end,
            "cited_text_preview": cited_text[:200],
            "supported_text": c.get("_supported_text", "")[:200],
        }
        if start is None or end is None:
            rec["has_char_range"] = False
            rec["slice_matches_cited_text"] = False
            per_citation.append(rec)
            continue

        n_range_present += 1
        rec["has_char_range"] = True
        doc_slice = doc_text[start:end]
        exact = doc_slice == cited_text
        stripped = doc_slice.strip() == cited_text.strip()
        rec["slice_matches_cited_text"] = exact or stripped
        rec["match_kind"] = "exact" if exact else ("stripped" if stripped else "MISMATCH")
        if exact or stripped:
            n_text_match += 1
        else:
            rec["doc_slice_preview"] = doc_slice[:200]

        # Which expected values appear inside this cited slice?
        slice_digits = normalize_digits(doc_slice)
        rec["expected_values_in_slice"] = [
            name for name, val in expected_values.items() if str(val) in slice_digits
        ]
        per_citation.append(rec)

    return {
        "n_citations": len(citations),
        "n_with_char_range": n_range_present,
        "n_slice_matches_cited_text": n_text_match,
        "all_ranges_valid": len(citations) > 0 and n_text_match == len(citations),
        "per_citation": per_citation,
    }


def verify_extraction(message, citations: list, expected_values: dict, doc_text: str) -> dict:
    """Check each expected value was (a) reported in the answer text and
    (b) covered by at least one citation whose doc slice contains it."""
    full_text = "".join(b.text for b in message.content if b.type == "text")
    answer_digits = normalize_digits(full_text)

    results = {}
    for name, val in expected_values.items():
        sval = str(val)
        reported = sval in answer_digits
        cited = False
        for c in citations:
            start, end = c.get("start_char_index"), c.get("end_char_index")
            if start is None or end is None:
                continue
            if sval in normalize_digits(doc_text[start:end]):
                cited = True
                break
        results[name] = {
            "expected": val,
            "reported_in_answer": reported,
            "covered_by_a_citation_slice": cited,
        }
    n_ok = sum(1 for r in results.values() if r["reported_in_answer"] and r["covered_by_a_citation_slice"])
    return {"per_value": results, "n_fully_grounded": n_ok, "n_expected": len(expected_values)}


def message_to_safe_dict(message) -> dict:
    """Full response structure as a dict (document is not echoed back, so this is small)."""
    d = message.to_dict()
    d["_request_id"] = getattr(message, "_request_id", None)
    return d


def main():
    print("Loading document...", flush=True)
    doc_text = load_document()
    print(f"  {len(doc_text)} chars", flush=True)

    client = anthropic.Anthropic(max_retries=3)

    # Fast-fail auth preflight (cheap call, no inference) so a stale key produces a
    # clear error instead of a slow failure on the 545KB document call.
    try:
        client.models.retrieve(PRIMARY_MODEL)
    except anthropic.AuthenticationError as e:
        print(
            "AUTH PREFLIGHT FAILED (401). The credential the SDK resolved is invalid.\n"
            "See the AUTHENTICATION note at the top of this script for how to run.\n"
            f"Error: {e}",
            flush=True,
        )
        sys.exit(2)

    results = {
        "doc_path": DOC_PATH,
        "doc_chars": len(doc_text),
        "primary_model": PRIMARY_MODEL,
        "fallback_model": FALLBACK_MODEL,
        "model_attempts": [],
        "calls": {},
    }

    # ------------------------------------------------------------------
    # Pick a working model: try opus-4-8 first, fall back to opus-4-7.
    # ------------------------------------------------------------------
    model_used = None
    extraction_msg = None
    extraction_latency = None

    for model in (PRIMARY_MODEL, FALLBACK_MODEL):
        attempt = {"model": model}
        print(f"\n=== CALL 1 (extraction, cached doc block) on {model} ===", flush=True)
        try:
            messages = build_messages(doc_text, EXTRACTION_QUESTION, cache=True)
            extraction_msg, extraction_latency = call_api(client, model, messages)
            attempt["ok"] = True
            results["model_attempts"].append(attempt)
            model_used = model
            break
        except anthropic.APIStatusError as e:
            attempt["ok"] = False
            attempt["status_code"] = e.status_code
            attempt["error_type"] = getattr(e, "type", None)
            attempt["error_message"] = str(e.message) if hasattr(e, "message") else str(e)
            results["model_attempts"].append(attempt)
            print(f"  REJECTED ({e.status_code}): {attempt['error_message']}", flush=True)
        except Exception as e:
            attempt["ok"] = False
            attempt["error_message"] = f"{type(e).__name__}: {e}"
            results["model_attempts"].append(attempt)
            print(f"  FAILED: {attempt['error_message']}", flush=True)

    if extraction_msg is None:
        results["fatal"] = "No model accepted the citations-enabled document call."
        with open(RAW_JSON, "w") as f:
            json.dump(results, f, indent=2, default=str)
        print("FATAL: no model worked", flush=True)
        sys.exit(1)

    results["model_used"] = model_used

    # ------------------------------------------------------------------
    # Call 1 analysis: structure discovery + mechanical verification.
    # ------------------------------------------------------------------
    citations = collect_citations(extraction_msg)
    citation_field_names = sorted(
        {k for c in citations for k in c.keys() if not k.startswith("_")}
    )
    citation_verification = verify_citations(doc_text, citations, EXPECTED_VALUES)
    extraction_verification = verify_extraction(extraction_msg, citations, EXPECTED_VALUES, doc_text)

    results["calls"]["call1_extraction"] = {
        "model": model_used,
        "question": EXTRACTION_QUESTION,
        "latency_seconds": round(extraction_latency, 2),
        "usage": usage_dict(extraction_msg),
        "est_cost_usd": round(estimate_cost(extraction_msg), 4),
        "stop_reason": extraction_msg.stop_reason,
        "n_content_blocks": len(extraction_msg.content),
        "content_block_types": [b.type for b in extraction_msg.content],
        "citation_field_names": citation_field_names,
        "citation_types": sorted({c.get("type", "?") for c in citations}),
        "citation_verification": citation_verification,
        "extraction_verification": extraction_verification,
        "full_response": message_to_safe_dict(extraction_msg),
    }
    print(f"  latency={extraction_latency:.1f}s  usage={usage_dict(extraction_msg)}", flush=True)
    print(f"  citations={len(citations)}  fields={citation_field_names}", flush=True)
    print(f"  ranges valid: {citation_verification['n_slice_matches_cited_text']}/{citation_verification['n_citations']}", flush=True)
    print(f"  values grounded: {extraction_verification['n_fully_grounded']}/{extraction_verification['n_expected']}", flush=True)

    # ------------------------------------------------------------------
    # Call 2: identical request -> does prompt caching work with citations?
    # ------------------------------------------------------------------
    print(f"\n=== CALL 2 (identical request, cache-read check) on {model_used} ===", flush=True)
    call2 = {"model": model_used}
    try:
        messages = build_messages(doc_text, EXTRACTION_QUESTION, cache=True)
        msg2, latency2 = call_api(client, model_used, messages)
        u2 = usage_dict(msg2)
        call2.update(
            {
                "ok": True,
                "latency_seconds": round(latency2, 2),
                "usage": u2,
                "est_cost_usd": round(estimate_cost(msg2), 4),
                "cache_read_input_tokens": u2["cache_read_input_tokens"],
                "caching_works": bool(u2["cache_read_input_tokens"]),
            }
        )
        print(f"  latency={latency2:.1f}s  usage={u2}", flush=True)
    except Exception as e:
        call2.update({"ok": False, "error": f"{type(e).__name__}: {e}"})
        print(f"  FAILED: {e}", flush=True)
    results["calls"]["call2_cache_check"] = call2

    # ------------------------------------------------------------------
    # Call 3: absent-value failure mode (same cached doc prefix).
    # ------------------------------------------------------------------
    print(f"\n=== CALL 3 (absent value: FY2015) on {model_used} ===", flush=True)
    call3 = {"model": model_used, "question": ABSENT_QUESTION}
    try:
        messages = build_messages(doc_text, ABSENT_QUESTION, cache=True)
        msg3, latency3 = call_api(client, model_used, messages)
        citations3 = collect_citations(msg3)
        full_text3 = "".join(b.text for b in msg3.content if b.type == "text")
        verification3 = verify_citations(doc_text, citations3, EXPECTED_VALUES)
        call3.update(
            {
                "ok": True,
                "latency_seconds": round(latency3, 2),
                "usage": usage_dict(msg3),
                "est_cost_usd": round(estimate_cost(msg3), 4),
                "n_citations": len(citations3),
                "answer_text": full_text3,
                "citation_verification": verification3,
                "full_response": message_to_safe_dict(msg3),
            }
        )
        print(f"  latency={latency3:.1f}s  citations={len(citations3)}", flush=True)
        print(f"  answer: {full_text3[:300]}", flush=True)
    except Exception as e:
        call3.update({"ok": False, "error": f"{type(e).__name__}: {e}"})
        traceback.print_exc()
        print(f"  FAILED: {e}", flush=True)
    results["calls"]["call3_absent_value"] = call3

    # ------------------------------------------------------------------
    # Persist raw results.
    # ------------------------------------------------------------------
    with open(RAW_JSON, "w") as f:
        json.dump(results, f, indent=2, default=str)
    print(f"\nRaw results -> {RAW_JSON}", flush=True)

    write_markdown(results, doc_text)
    print(f"Markdown report -> {RESULTS_MD}", flush=True)


def write_markdown(results: dict, doc_text: str):
    c1 = results["calls"]["call1_extraction"]
    c2 = results["calls"].get("call2_cache_check", {})
    c3 = results["calls"].get("call3_absent_value", {})
    cv = c1["citation_verification"]
    ev = c1["extraction_verification"]

    lines = []
    a = lines.append
    a("# Citations API Live Feasibility Probe — Results")
    a("")
    a(f"- **Date**: {time.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    a(f"- **Document**: `{results['doc_path']}` ({results['doc_chars']:,} chars)")
    a(f"- **Model attempts**: {json.dumps(results['model_attempts'], default=str)}")
    a(f"- **Model used**: `{results['model_used']}`")
    a(f"- **Probe script**: `{OUT_DIR}/citations_api_probe.py`")
    a("")

    a("## Call 1 — Extraction with citations (cache-write call)")
    a("")
    a(f"- Latency: **{c1['latency_seconds']}s**")
    a(f"- Usage: `{json.dumps(c1['usage'])}`")
    a(f"- Estimated cost: **${c1['est_cost_usd']}**")
    a(f"- Stop reason: `{c1['stop_reason']}`")
    a(f"- Content blocks: {c1['n_content_blocks']} ({', '.join(set(c1['content_block_types']))})")
    a("")
    a("### Citation object schema (discovered from live response)")
    a("")
    a(f"- Citation `type` value(s): `{c1['citation_types']}`")
    a(f"- Field names: `{c1['citation_field_names']}`")
    a("")
    a("### Mechanical verification of char ranges")
    a("")
    a(f"- Citations returned: **{cv['n_citations']}**")
    a(f"- With char ranges: **{cv['n_with_char_range']}**")
    a(f"- doc[start:end] == cited_text: **{cv['n_slice_matches_cited_text']}/{cv['n_citations']}**")
    a(f"- All ranges valid: **{cv['all_ranges_valid']}**")
    a("")
    a("### Extraction grounding (5 known values from Table FD-1)")
    a("")
    a("| Value | Expected | Reported in answer | Covered by a citation slice |")
    a("|---|---|---|---|")
    for name, r in ev["per_value"].items():
        a(f"| {name} | {r['expected']:,} | {r['reported_in_answer']} | {r['covered_by_a_citation_slice']} |")
    a("")
    a(f"**{ev['n_fully_grounded']}/{ev['n_expected']} values fully grounded** (reported + cited).")
    a("")

    a("## Call 2 — Prompt caching with citations")
    a("")
    if c2.get("ok"):
        a(f"- Latency: **{c2['latency_seconds']}s** (vs {c1['latency_seconds']}s uncached)")
        a(f"- Usage: `{json.dumps(c2['usage'])}`")
        a(f"- Estimated cost: **${c2['est_cost_usd']}** (vs ${c1['est_cost_usd']} on the cache-write call)")
        a(f"- `cache_read_input_tokens` on 2nd call: **{c2['cache_read_input_tokens']}**")
        a(f"- **Caching works with citations: {c2['caching_works']}**")
    else:
        a(f"- FAILED: {c2.get('error')}")
    a("")

    a("## Call 3 — Absent-value failure mode (FY2015, not in document)")
    a("")
    if c3.get("ok"):
        a(f"- Latency: {c3['latency_seconds']}s")
        a(f"- Citations attached to the answer: **{c3['n_citations']}**")
        a(f"- Usage: `{json.dumps(c3['usage'])}`")
        a("")
        a("Answer text:")
        a("")
        a("```")
        a(c3["answer_text"])
        a("```")
    else:
        a(f"- FAILED: {c3.get('error')}")
    a("")

    a("## Full raw response structure (Call 1)")
    a("")
    a("```json")
    a(json.dumps(c1["full_response"], indent=2, default=str))
    a("```")
    a("")

    a("## Per-citation verification detail (Call 1)")
    a("")
    a("```json")
    a(json.dumps(cv["per_citation"], indent=2, default=str))
    a("```")
    a("")

    with open(RESULTS_MD, "w") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    main()
