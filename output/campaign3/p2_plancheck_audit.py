#!/usr/bin/env python3
"""P2-PLANCHECK offline false-positive audit (campaign 3, UID0084 class).

Implements the proposed Phase-1 plan checks as standalone offline audits against
existing traces, and measures true/false positive rates.

A1 (PROPOSED — dictionary-anchored plan-vocabulary completeness, TWO-TIER):
   Trigger: the question contains a MULTI-WORD government_finance dictionary term
   (canonical term or alias) as a gappy occurrence — all content words of the term
   appear in the question, in order, with at most GAP interleaved words (this is
   what matches "computed [nominal] interest charged" to the dictionary term
   "computed interest charged").
   Requirement, tier 1 (TABLE-FAMILY terms of art — entries whose dictionary
   meaning ties them to a specific printed table family): every word of the term
   occurrence must be carried into plan.data_needed AND >= 1 keyword layer
   (conjunctive — keywords drive the search, data_needed anchors arbitration;
   a miss in either field is a distinct failure mode).
   Requirement, tier 2 (all other gov-finance terms): every word of the term
   occurrence must be carried SOMEWHERE in data_needed or a keyword layer
   (disjunctive — the term must not be dropped from the plan entirely).
   "Carried" = the word itself appears (stem-matched), or any full term of the
   same dictionary entry appears (so "publicly held debt" -> "debt held by the
   public" still counts).

A1-conj-all (control): the literal diagnosis variant — conjunctive requirement
   for ALL gov-finance terms, not just table-family terms of art.

A1-cooccur (control): looser anchoring — any 2 distinct vocabulary words of the
   same entry co-occurring within a window anchor each other. (First-pass design;
   rejected — generic pairs like "annual"+"rate", "federal"+"government" flood it.)

A1-naive (control): every question word found anywhere in the gov-finance
   vocabulary must be carried (no anchoring). (The refuted multi-word-rule analogue.)

A2 (PROPOSED — committed-table title gate, Phase 3 / 4.6):
   Trigger: the question contains a gappy occurrence of a TABLE-FAMILY term of art
   (a gov-finance entry whose dictionary meaning declares it a term of art for a
   specific printed table family).
   Requirement: the committed table's printed title — extracted from the final
   response's source-grounding/commit context — must contain the words of that
   term occurrence. Catches "right plan, right subagent data, wrong arbitration"
   (the runlistB_check_r2 counterexample).

Measured:
  - True positives:  the 5 known-wrong UID0084 runs must be flagged.
  - True negatives:  the 3 known-correct UID0084 runs must NOT be flagged.
  - False positives: currently-correct questions flagged, in
      * campaign-2 full run (96 correct of 133, model 4.7)
      * campaign-3 A48max r1-r3 + C48max r1-r3 (model 4.8)

READ-ONLY on all inputs. Writes p2_plancheck_audit_results.json next to itself.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

import yaml

REPO = Path("/root/src/databricks-grounded-reasoning-cup")
AGENT_DESIGN = REPO / "agent_design"
DICT_PATH = AGENT_DESIGN / "agent" / "finance_terminology_dictionary.yaml"
CSV_PATH = REPO / "officeqa_pro.csv"
LOGS = AGENT_DESIGN / "output" / "logs"
OUT_DIR = AGENT_DESIGN / "output" / "campaign3"

# Glue words inside canonical terms / aliases.
STOPWORDS = {
    "the", "a", "an", "of", "to", "by", "on", "in", "under", "for", "and",
    "or", "with", "from", "as", "at", "is", "that", "this", "per",
}

# Max number of interleaved non-term words between consecutive term words
# (handles "computed [nominal] interest charged").
GAP = 2

# Window for the rejected co-occurrence control variant.
COOCCUR_WINDOW = 3


# ----------------------------------------------------------------------------
# Tokenization / stemming
# ----------------------------------------------------------------------------

def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


def stem(word: str) -> str:
    w = word
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("es") and len(w) > 4:
        w = w[:-2]
    elif w.endswith("s") and len(w) > 3:
        w = w[:-1]
    if w.endswith("ed") and len(w) > 4:
        w = w[:-2]
    elif w.endswith("ing") and len(w) > 5:
        w = w[:-3]
    return w


def words_match(a: str, b: str) -> bool:
    sa, sb = stem(a), stem(b)
    if sa == sb:
        return True
    shorter, longer = sorted((sa, sb), key=len)
    return len(shorter) >= 5 and longer.startswith(shorter)


def word_in_text(word: str, text_tokens: list[str]) -> bool:
    return any(words_match(word, t) for t in text_tokens)


def term_content_words(term: str) -> list[str]:
    return [w for w in tokenize(term) if w not in STOPWORDS]


def gappy_term_match(term: str, text_tokens: list[str]) -> list[str] | None:
    """If all content words of `term` appear in text_tokens in order with at most
    GAP interleaved tokens between consecutive words, return the matched term
    words. Otherwise None. Tries every possible start position."""
    t_words = term_content_words(term)
    if not t_words:
        return None
    n = len(text_tokens)
    # candidate start positions = positions matching the first term word
    starts = [i for i in range(n) if words_match(t_words[0], text_tokens[i])]
    for s in starts:
        pos = s
        ok = True
        for tw in t_words[1:]:
            nxt = None
            for j in range(pos + 1, min(pos + 2 + GAP, n)):
                if words_match(tw, text_tokens[j]):
                    nxt = j
                    break
            if nxt is None:
                ok = False
                break
            pos = nxt
        if ok:
            return t_words
    return None


# ----------------------------------------------------------------------------
# Dictionary loading
# ----------------------------------------------------------------------------

def load_gov_entries() -> list[dict]:
    with open(DICT_PATH, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    entries = []
    for e in data.get("entries", []):
        if e.get("category") != "government_finance":
            continue
        canonical = e.get("canonical_term", "")
        aliases = e.get("aliases") or []
        terms = [canonical] + list(aliases)
        multi_word_terms = [t for t in terms if len(term_content_words(t)) >= 2]
        vocab: set[str] = set()
        for t in terms:
            vocab.update(term_content_words(t))
        meaning = (e.get("meaning") or "").lower()
        entries.append({
            "id": e.get("id"),
            "canonical": canonical,
            "aliases": aliases,
            "terms": terms,
            "multi_word_terms": multi_word_terms,
            "vocab": vocab,
            "is_table_family": ("term of art" in meaning),
        })
    return entries


# ----------------------------------------------------------------------------
# Anchoring variants
# ----------------------------------------------------------------------------

def dedupe_by_stem(words: list[str]) -> list[str]:
    seen, out = set(), []
    for w in sorted(words):
        s = stem(w)
        if s not in seen:
            seen.add(s)
            out.append(w)
    return out


def find_anchored_terms(question: str, entries: list[dict]) -> list[dict]:
    """PROPOSED anchoring: full multi-word term occurrences (gappy, in order).

    Returns [{entry_id, entry, term, words}] — one record per entry that has at
    least one multi-word term occurring in the question; `words` is the union of
    matched term words across that entry's matching terms (stem-deduped)."""
    q_tokens = tokenize(question)
    out = []
    for entry in entries:
        matched_words: list[str] = []
        matched_terms: list[str] = []
        for term in entry["multi_word_terms"]:
            m = gappy_term_match(term, q_tokens)
            if m:
                matched_terms.append(term)
                matched_words.extend(m)
        if matched_words:
            out.append({
                "entry_id": entry["id"],
                "entry": entry,
                "terms": matched_terms,
                "words": dedupe_by_stem(matched_words),
            })
    return out


def find_anchored_words_cooccur(question: str, entries: list[dict]) -> list[dict]:
    """CONTROL: first-pass co-occurrence anchoring (rejected design)."""
    q_tokens = tokenize(question)
    anchored, seen = [], set()
    for entry in entries:
        positions = []
        for i, tok in enumerate(q_tokens):
            for vw in entry["vocab"]:
                if words_match(tok, vw):
                    positions.append((i, vw))
                    break
        single_word_terms = {
            term_content_words(t)[0] for t in entry["terms"]
            if len(term_content_words(t)) == 1
        }
        for i, vw in positions:
            key = (entry["id"], stem(vw))
            if key in seen:
                continue
            is_single = vw in single_word_terms
            has_neighbor = any(
                abs(j - i) <= COOCCUR_WINDOW + 1 and stem(ow) != stem(vw)
                for j, ow in positions
            )
            if is_single or has_neighbor:
                seen.add(key)
                anchored.append({"word": vw, "entry_id": entry["id"], "entry": entry})
    return anchored


def find_naive_words(question: str, entries: list[dict]) -> list[dict]:
    """CONTROL: any question word in any gov-finance vocab (no anchoring)."""
    q_tokens = tokenize(question)
    out, seen = [], set()
    for entry in entries:
        for vw in entry["vocab"]:
            key = (entry["id"], stem(vw))
            if key in seen:
                continue
            if any(words_match(tok, vw) for tok in q_tokens):
                seen.add(key)
                out.append({"word": vw, "entry_id": entry["id"], "entry": entry})
    return out


# ----------------------------------------------------------------------------
# Plan extraction + carry check
# ----------------------------------------------------------------------------

def extract_plan(trace_path: Path) -> dict | None:
    if not trace_path.exists():
        return None
    plan = None
    with open(trace_path, encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            for c in rec.get("content", []):
                if (
                    isinstance(c, dict)
                    and c.get("type") == "tool_use"
                    and "write_plan" in (c.get("name") or "")
                ):
                    plan = c.get("input")
    return plan


def plan_fields(plan: dict) -> tuple[str, str]:
    data_needed = plan.get("data_needed") or ""
    kw = plan.get("keywords") or {}
    if isinstance(kw, dict):
        keyword_text = " ".join(
            " ".join(v) if isinstance(v, list) else str(v) for v in kw.values()
        )
    else:
        keyword_text = str(kw)
    return data_needed, keyword_text


def carried(word: str, entry: dict, text: str, text_tokens: list[str]) -> bool:
    """Word carried into a plan field: the word itself appears (stem-matched),
    OR any full term (canonical or alias) of the same entry appears (gappy)."""
    if word_in_text(word, text_tokens):
        return True
    return any(gappy_term_match(t, text_tokens) for t in entry["terms"])


def a1_check_anchored(question: str, plan: dict | None, entries: list[dict],
                      conjunctive_all: bool = False) -> list[dict]:
    """PROPOSED two-tier check (or the conjunctive-everywhere control variant).

    Tier 1 (table-family term of art): word must be in data_needed AND keywords.
    Tier 2 (other gov-finance terms):  word must be in data_needed OR keywords.
    With conjunctive_all=True every entry is held to the tier-1 requirement
    (the literal diagnosis wording — kept as a control)."""
    if plan is None:
        return [{"word": None, "entry_id": None, "missing_from": "NO_PLAN_IN_TRACE"}]
    anchors = find_anchored_terms(question, entries)
    data_needed, keyword_text = plan_fields(plan)
    dn_tokens, kw_tokens = tokenize(data_needed), tokenize(keyword_text)
    violations = []
    for a in anchors:
        tier1 = a["entry"]["is_table_family"] or conjunctive_all
        for w in a["words"]:
            in_dn = carried(w, a["entry"], data_needed, dn_tokens)
            in_kw = carried(w, a["entry"], keyword_text, kw_tokens)
            if tier1:
                missing = ([] if in_dn else ["data_needed"]) + ([] if in_kw else ["keywords"])
            else:
                missing = [] if (in_dn or in_kw) else ["data_needed", "keywords"]
            if missing:
                violations.append({
                    "word": w,
                    "entry_id": a["entry_id"],
                    "tier": 1 if tier1 else 2,
                    "matched_terms": a["terms"],
                    "missing_from": "+".join(missing),
                })
    return violations


def a1_check_words(question: str, plan: dict | None, entries: list[dict],
                   finder) -> list[dict]:
    """Shared driver for the cooccur / naive control variants."""
    if plan is None:
        return [{"word": None, "entry_id": None, "missing_from": "NO_PLAN_IN_TRACE"}]
    targets = finder(question, entries)
    data_needed, keyword_text = plan_fields(plan)
    dn_tokens, kw_tokens = tokenize(data_needed), tokenize(keyword_text)
    violations = []
    for t in targets:
        missing = []
        if not carried(t["word"], t["entry"], data_needed, dn_tokens):
            missing.append("data_needed")
        if not carried(t["word"], t["entry"], keyword_text, kw_tokens):
            missing.append("keywords")
        if missing:
            violations.append({
                "word": t["word"],
                "entry_id": t["entry_id"],
                "missing_from": "+".join(missing),
            })
    return violations


# ----------------------------------------------------------------------------
# A2: committed-table title gate
# ----------------------------------------------------------------------------

def extract_commit_context(raw_response: str) -> str:
    """Lines of the final response that record the committed source (bulletin
    filename + table citation, or the source-grounding section), +/- 1 line."""
    lines = raw_response.split("\n")
    idxs: set[int] = set()
    for i, ln in enumerate(lines):
        low = ln.lower()
        if "source-grounded" in low:
            idxs.update({i - 1, i, i + 1})
        elif "treasury_bulletin_" in low and ("table" in low or "values" in low or "from" in low):
            idxs.update({i - 1, i, i + 1})
    if not idxs:
        for i, ln in enumerate(lines):
            low = ln.lower()
            if "table" in low and ("phase 3" in low or "phase 2" in low or "committed" in low):
                idxs.update({i, i + 1})
    if not idxs:
        return raw_response  # lenient fallback: whole response
    keep = [lines[i] for i in sorted(idxs) if 0 <= i < len(lines)]
    return "\n".join(keep)


def a2_check(question: str, raw_response: str, entries: list[dict]) -> list[dict]:
    """For TABLE-FAMILY terms of art occurring (gappy) in the question, the
    committed table context must contain every word of the term occurrence."""
    if not raw_response:
        return []  # nothing to audit
    anchors = [a for a in find_anchored_terms(question, entries)
               if a["entry"]["is_table_family"]]
    if not anchors:
        return []
    ctx = extract_commit_context(raw_response)
    ctx_tokens = tokenize(ctx)
    violations = []
    for a in anchors:
        missing = [w for w in a["words"] if not word_in_text(w, ctx_tokens)]
        if missing:
            violations.append({
                "entry_id": a["entry_id"],
                "matched_terms": a["terms"],
                "missing_words": missing,
            })
    return violations


# ----------------------------------------------------------------------------
# Audit harness
# ----------------------------------------------------------------------------

def load_results(path: Path) -> dict[str, dict]:
    out = {}
    if not path.exists():
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            out[d["uid"]] = d
    return out


def load_questions() -> dict[str, str]:
    with open(CSV_PATH, encoding="utf-8") as f:
        return {r["uid"]: r["question"] for r in csv.DictReader(f)}


def audit_run(run_name: str, trace_dir: Path, results_path: Path,
              questions: dict[str, str], entries: list[dict]) -> dict:
    results = load_results(results_path)
    rows = []
    for uid in sorted(results.keys()):
        res = results[uid]
        q = questions[uid]
        plan = extract_plan(trace_dir / f"{uid}_trace.jsonl")
        rows.append({
            "run": run_name,
            "uid": uid,
            "score": res.get("score"),
            "a1_violations": a1_check_anchored(q, plan, entries),
            "a1_conjall_violations": a1_check_anchored(q, plan, entries, conjunctive_all=True),
            "a1_cooccur_violations": a1_check_words(q, plan, entries, find_anchored_words_cooccur),
            "a1_naive_violations": a1_check_words(q, plan, entries, find_naive_words),
            "a2_violations": a2_check(q, res.get("raw_response") or "", entries),
        })
    return {"run": run_name, "rows": rows}


def main() -> None:
    questions = load_questions()
    entries = load_gov_entries()

    print("=" * 78)
    print("Dictionary government_finance entries (multi-word terms drive the check)")
    print("=" * 78)
    for e in entries:
        tf = "  [TABLE-FAMILY TERM OF ART]" if e["is_table_family"] else ""
        print(f"  {e['id']}{tf}")
        print(f"      multi-word terms: {e['multi_word_terms']}")

    # --- Trigger statistics over all 133 questions -------------------------
    print()
    print("=" * 78)
    print("TRIGGER STATISTICS (all 133 questions, PROPOSED anchoring)")
    print("=" * 78)
    n_with_anchor, total_words = 0, 0
    trigger_detail = {}
    for uid, q in sorted(questions.items()):
        anchors = find_anchored_terms(q, entries)
        words = sorted({w for a in anchors for w in a["words"]})
        if anchors:
            n_with_anchor += 1
            total_words += len(words)
            trigger_detail[uid] = {
                "entries": [a["entry_id"] for a in anchors],
                "words": words,
            }
    print(f"  Questions with >=1 anchored multi-word term: {n_with_anchor}/133")
    print(f"  Avg anchored words per question (over all 133): {total_words/133:.2f}")
    tf_triggers = [uid for uid, d in trigger_detail.items()
                   if any("computed_interest" in e or "subject_to_limitation" in e
                          for e in d["entries"])]
    a2_triggers = [
        uid for uid, q in sorted(questions.items())
        if any(a["entry"]["is_table_family"] for a in find_anchored_terms(q, entries))
    ]
    print(f"  Questions triggering the A2 table-family gate: {a2_triggers}")

    # --- Audits -------------------------------------------------------------
    audits = []
    audits.append(audit_run(
        "campaign2_full",
        LOGS / "full_run_campaign2_traces",
        AGENT_DESIGN / "output" / "campaign2" / "full_run_campaign2.jsonl",
        questions, entries,
    ))
    for name in ["A48max_r1", "A48max_r2", "A48max_r3",
                 "C48max_r1", "C48max_r2", "C48max_r3"]:
        audits.append(audit_run(
            name, LOGS / f"{name}_traces", OUT_DIR / f"{name}.jsonl",
            questions, entries,
        ))

    # --- UID0084 true-positive check ---------------------------------------
    uid84_runs = [
        ("UID0084/full_run_campaign2", LOGS / "full_run_campaign2_traces",
         AGENT_DESIGN / "output" / "campaign2" / "full_run_campaign2.jsonl", "wrong"),
        ("UID0084/fresh", LOGS / "fresh_traces",
         AGENT_DESIGN / "output" / "fresh_run_results.jsonl", "wrong"),
        ("UID0084/validation_run2", LOGS / "validation_run2_traces",
         AGENT_DESIGN / "output" / "validation_run2.jsonl", "wrong"),
        ("UID0084/runlistB_check_r1", LOGS / "runlistB_check_r1_traces",
         AGENT_DESIGN / "output" / "campaign2" / "runlistB_check_r1.jsonl", "wrong"),
        ("UID0084/runlistB_check_r2", LOGS / "runlistB_check_r2_traces",
         AGENT_DESIGN / "output" / "campaign2" / "runlistB_check_r2.jsonl", "wrong"),
        ("UID0084/iter1", LOGS / "iter1_traces",
         AGENT_DESIGN / "output" / "iter1.jsonl", "correct"),
        ("UID0084/iter2", LOGS / "iter2_traces",
         AGENT_DESIGN / "output" / "iter2.jsonl", "correct"),
        ("UID0084/validation_run1", LOGS / "validation_run1_traces",
         AGENT_DESIGN / "output" / "validation_run1.jsonl", "correct"),
        ("UID0084/full_run_48max[in-flight]", LOGS / "full_run_48max_traces",
         OUT_DIR / "full_run_48max_shard0.jsonl", "pending"),
    ]

    print()
    print("=" * 78)
    print("TRUE-POSITIVE CHECK — UID0084 runs (5 wrong must flag, 3 correct must pass)")
    print("=" * 78)
    tp_rows = []
    uid = "UID0084"
    q84 = questions[uid]
    for run_name, trace_dir, results_path, expected in uid84_runs:
        plan = extract_plan(trace_dir / f"{uid}_trace.jsonl")
        if plan is None and expected == "pending":
            print(f"  {run_name:42s} expected={expected:8s} -> trace/plan not found, skipped")
            continue
        res = load_results(results_path).get(uid) or {}
        raw_response = res.get("raw_response") or ""
        score = res.get("score")
        a1 = a1_check_anchored(q84, plan, entries)
        a2 = a2_check(q84, raw_response, entries)
        a1_flag = "FLAGGED" if a1 else "pass"
        a2_flag = "FLAGGED" if a2 else ("pass" if raw_response else "n/a")
        ok = ((expected == "wrong" and a1) or (expected == "correct" and not a1)
              or expected == "pending")
        verdict = "OK" if ok else "** MISMATCH **"
        print(f"  {run_name:42s} expected={expected:8s} score={score} "
              f"A1={a1_flag:8s} A2={a2_flag:8s} {verdict}")
        for v in a1:
            print(f"        A1: word={v['word']!r} entry={v['entry_id']} "
                  f"missing_from={v['missing_from']}")
        for v in a2:
            print(f"        A2: entry={v['entry_id']} missing={v['missing_words']}")
        tp_rows.append({"run": run_name, "expected": expected, "score": score,
                        "a1_violations": a1, "a2_violations": a2})

    # --- False-positive report ----------------------------------------------
    print()
    print("=" * 78)
    print("FALSE-POSITIVE AUDIT — currently-CORRECT questions flagged")
    print("=" * 78)
    fp_summary = {}
    for audit in audits:
        rows = audit["rows"]
        correct_rows = [r for r in rows if r["score"] == 1.0]
        a1_fp = [r for r in correct_rows if r["a1_violations"]]
        a1conj_fp = [r for r in correct_rows if r["a1_conjall_violations"]]
        a1c_fp = [r for r in correct_rows if r["a1_cooccur_violations"]]
        a1n_fp = [r for r in correct_rows if r["a1_naive_violations"]]
        a2_fp = [r for r in correct_rows if r["a2_violations"]]
        fp_summary[audit["run"]] = {
            "n_correct": len(correct_rows),
            "a1_proposed_fp": len(a1_fp),
            "a1_proposed_fp_uids": [r["uid"] for r in a1_fp],
            "a1_conjall_fp": len(a1conj_fp),
            "a1_conjall_fp_uids": [r["uid"] for r in a1conj_fp],
            "a1_cooccur_fp": len(a1c_fp),
            "a1_naive_fp": len(a1n_fp),
            "a2_fp": len(a2_fp),
            "a2_fp_uids": [r["uid"] for r in a2_fp],
        }
        print(f"\n--- {audit['run']} ({len(correct_rows)} currently-correct) ---")
        print(f"  A1 PROPOSED (two-tier, term-occurrence anchoring): {len(a1_fp)} flagged")
        for r in a1_fp:
            words = [(v["word"], v["entry_id"].split(".")[-1], v["missing_from"])
                     for v in r["a1_violations"]]
            print(f"      {r['uid']}: {words}")
        print(f"  A1 control (conjunctive-everywhere, literal diagnosis): {len(a1conj_fp)} flagged")
        for r in a1conj_fp:
            words = [(v["word"], v["entry_id"].split(".")[-1], v["missing_from"])
                     for v in r["a1_conjall_violations"]]
            print(f"      {r['uid']}: {words}")
        print(f"  A1 control (co-occurrence anchoring):    {len(a1c_fp)} flagged "
              f"({sorted(r['uid'] for r in a1c_fp)})")
        print(f"  A1 control (naive, no anchoring):        {len(a1n_fp)} flagged")
        print(f"  A2 table-title gate:                     {len(a2_fp)} flagged")
        for r in a2_fp:
            print(f"      {r['uid']}: {r['a2_violations']}")

    # --- Bonus: wrong questions the A1 check also flags ---------------------
    print()
    print("=" * 78)
    print("BONUS — currently-WRONG campaign-2 questions A1-PROPOSED also flags")
    print("(re-dispatch opportunities, not false positives)")
    print("=" * 78)
    c2 = audits[0]["rows"]
    for r in c2:
        if r["score"] != 1.0 and r["a1_violations"]:
            words = [(v["word"], v["entry_id"].split(".")[-1] if v["entry_id"] else None,
                      v["missing_from"]) for v in r["a1_violations"]]
            print(f"  {r['uid']}: {words}")

    # --- Save JSON -----------------------------------------------------------
    out = {
        "trigger_stats": {
            "n_questions_with_anchor": n_with_anchor,
            "avg_anchored_words_per_question": round(total_words / 133, 3),
            "a2_trigger_uids": a2_triggers,
            "trigger_detail": trigger_detail,
        },
        "fp_summary": fp_summary,
        "tp_rows": tp_rows,
        "audits": audits,
    }
    out_path = OUT_DIR / "p2_plancheck_audit_results.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, default=str)
    print(f"\nFull results written to {out_path}")

    # --- Headline ------------------------------------------------------------
    print()
    print("=" * 78)
    print("HEADLINE")
    print("=" * 78)
    n_wrong_flagged = sum(1 for r in tp_rows if r["expected"] == "wrong" and r["a1_violations"])
    n_wrong = sum(1 for r in tp_rows if r["expected"] == "wrong")
    n_correct_passed = sum(1 for r in tp_rows
                           if r["expected"] == "correct" and not r["a1_violations"])
    n_correct = sum(1 for r in tp_rows if r["expected"] == "correct")
    n_wrong_a2 = sum(1 for r in tp_rows if r["expected"] == "wrong" and r["a2_violations"])
    print(f"A1 true-positive rate on wrong UID0084 runs:    {n_wrong_flagged}/{n_wrong}")
    print(f"A1 pass rate on correct UID0084 runs:           {n_correct_passed}/{n_correct}")
    print(f"A2 true-positive rate on wrong UID0084 runs:    {n_wrong_a2}/{n_wrong}")
    print("  (A2 offline extraction is lenient: runlistB_check_r1 escapes because its")
    print("   REASONING text mentions the term of art while committing to the other table;")
    print("   the prompt-level gate would still bind on its committed table title.)")
    for run, s in fp_summary.items():
        print(f"FP [{run}]: A1-proposed {s['a1_proposed_fp']}/{s['n_correct']}"
              f"  (conj-all {s['a1_conjall_fp']}, cooccur {s['a1_cooccur_fp']}, "
              f"naive {s['a1_naive_fp']})"
              f"  A2 {s['a2_fp']}/{s['n_correct']}")


if __name__ == "__main__":
    sys.exit(main())
