"""Finance terminology dictionary lookup for semantic disambiguation.

Loads finance_terminology_dictionary.yaml and provides a lookup() function
that maps question terms to their canonical definitions, formulas,
do-not-confuse warnings, applicable global precedence rules, and confusion pairs.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

_DICT_PATH = Path(__file__).parent / "finance_terminology_dictionary.yaml"


@lru_cache(maxsize=1)
def _load() -> dict:
    with open(_DICT_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _normalise(text: str) -> str:
    """Lowercase and collapse whitespace for comparison."""
    return re.sub(r"\s+", " ", text.lower().strip())


def _phrase_matches(input_term: str, candidate: str) -> bool:
    """True if input_term and candidate share an exact-phrase relationship.

    Accepts:
    - exact equality after normalisation
    - input_term is a contiguous sub-phrase of candidate (word-boundary aware)
    - candidate is a contiguous sub-phrase of input_term (word-boundary aware)
    """
    inp = _normalise(input_term)
    cnd = _normalise(candidate)
    if inp == cnd:
        return True
    # Word-boundary containment: avoid matching "mean" inside "geometric mean" when
    # looking for the plain word "mean" as an alias of arithmetic_mean.
    # Use a pattern that requires word boundaries.
    escaped = re.escape(inp)
    if re.search(rf"(?<![a-z]){escaped}(?![a-z])", cnd):
        return True
    escaped_cnd = re.escape(cnd)
    if re.search(rf"(?<![a-z]){escaped_cnd}(?![a-z])", inp):
        return True
    return False


def _entry_matches(entry: dict, terms_lower: list[str]) -> bool:
    canonical = entry.get("canonical_term", "")
    aliases = entry.get("aliases", []) or []
    candidates = [canonical] + list(aliases)
    return any(
        _phrase_matches(t, cand)
        for t in terms_lower
        for cand in candidates
        if cand
    )


def _rule_applies(rule: dict, terms_text: str) -> bool:
    when_any = [_normalise(w) for w in (rule.get("when_any_present") or [])]
    when_all = [_normalise(w) for w in (rule.get("when_all_present") or [])]
    unless   = [_normalise(w) for w in (rule.get("unless_present")   or [])]

    applies = False
    if when_any and any(w in terms_text for w in when_any):
        applies = True
    if when_all and all(w in terms_text for w in when_all):
        applies = True

    if applies and unless and any(w in terms_text for w in unless):
        applies = False
    return applies


def _pair_relevant(pair_entry: dict, terms_lower: list[str]) -> bool:
    pair = [_normalise(p) for p in (pair_entry.get("pair") or [])]
    return any(
        _phrase_matches(t, p)
        for t in terms_lower
        for p in pair
        if p
    )


def lookup(terms: list[str]) -> str:
    """Return a concise semantic-disambiguation report for the given terms.

    Args:
        terms: Finance/math/statistics terms extracted from the question.

    Returns:
        Multi-line text: matched entries (with formulas + validation checks),
        applicable global precedence rules, and confusion pairs to watch.
    """
    data = _load()
    terms_lower = [_normalise(t) for t in terms if t.strip()]
    terms_text = " ".join(terms_lower)

    matched_entries: list[dict] = []
    seen_ids: set[str] = set()
    for entry in data.get("entries", []):
        eid = entry.get("id", "")
        if eid in seen_ids:
            continue
        if _entry_matches(entry, terms_lower):
            matched_entries.append(entry)
            seen_ids.add(eid)

    matched_rules: list[dict] = []
    for rule in data.get("global_precedence_rules", []):
        if _rule_applies(rule, terms_text):
            matched_rules.append(rule)

    matched_pairs: list[dict] = []
    seen_pairs: set[tuple] = set()
    for pair_entry in data.get("confusion_pairs", []):
        key = tuple(sorted(_normalise(p) for p in (pair_entry.get("pair") or [])))
        if key in seen_pairs:
            continue
        if _pair_relevant(pair_entry, terms_lower):
            matched_pairs.append(pair_entry)
            seen_pairs.add(key)

    lines: list[str] = ["TERMINOLOGY LOOKUP RESULTS", "=" * 42]

    # ---- Matched entries ----
    if matched_entries:
        lines.append("\nMATCHED TERMS:")
        for e in matched_entries:
            canonical = e.get("canonical_term", "?")
            eid       = e.get("id", "?")
            meaning   = e.get("meaning", "")
            formulas  = e.get("formulas") or {}
            unit_rule = e.get("unit_rule", "")
            rules     = e.get("rules") or []
            do_not    = e.get("do_not_confuse_with") or []
            checks    = e.get("validation_checks") or []

            lines.append(f'\n• "{canonical}" [{eid}]')
            if meaning:
                lines.append(f"  Meaning: {meaning}")
            for fname, formula in formulas.items():
                lines.append(f"  Formula ({fname}): {formula}")
            if unit_rule:
                lines.append(f"  Unit rule: {unit_rule}")
            for r in rules:
                lines.append(f"  Rule: {r}")
            if do_not:
                lines.append(f"  ⚠ Do NOT confuse with: {', '.join(do_not)}")
            if checks:
                lines.append("  Validation checks:")
                for c in checks:
                    lines.append(f"    ✓ {c}")
    else:
        lines.append("\nNo direct term matches found in the dictionary.")

    # ---- Applicable global precedence rules ----
    if matched_rules:
        lines.append("\nAPPLICABLE GLOBAL PRECEDENCE RULES:")
        for rule in matched_rules:
            rid    = rule.get("id", "?")
            action = rule.get("action", "")
            checks = rule.get("validation_checks") or []
            lines.append(f"\n• [{rid}]")
            lines.append(f"  → {action}")
            for c in checks:
                lines.append(f"    ✓ {c}")

    # ---- Confusion pairs ----
    if matched_pairs:
        lines.append("\nCONFUSION PAIRS TO WATCH:")
        for pair_entry in matched_pairs:
            pair = pair_entry.get("pair") or []
            rule = pair_entry.get("rule", "")
            pair_str = " vs. ".join(pair[:2]) if len(pair) >= 2 else (pair[0] if pair else "?")
            lines.append(f"\n• {pair_str}")
            if rule:
                lines.append(f"  Rule: {rule}")

    if not matched_entries and not matched_rules and not matched_pairs:
        lines.append(
            "\nNo matches found. If the question involves calculations, extract "
            "more specific terms (e.g. 'percent change', 'yield spread', 'CAGR', "
            "'sample standard deviation') and call lookup_terminology again."
        )

    return "\n".join(lines)
