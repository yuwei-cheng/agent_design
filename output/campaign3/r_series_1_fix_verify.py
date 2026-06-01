"""FIX-VERIFIER test for R-SERIES-1 (target UID0140).

Verifies, without touching any existing file:
1. The staged EDIT 1 YAML parses and appends cleanly to the dictionary.
2. lookup() (the real finance_terminology code, pointed at the patched copy)
   returns the new entry for the exact lookup_terminology terms passed in
   every wrong run (campaign-2 and campaign-3 4.8).
3. The numeric chain: printed FFO-1 annual rows from the GT June editions +
   printed "2025 - Est" row -> cubic fit -> 907,654 exactly; and the
   competing edition choices (December first print) do NOT give 907,654.
"""
import importlib.util
import shutil
import sys
from pathlib import Path

import numpy as np
import yaml

REPO = Path("/root/src/databricks-grounded-reasoning-cup/agent_design")
OUT = REPO / "output/campaign3"
DICT_SRC = REPO / "agent/finance_terminology_dictionary.yaml"
LOOKUP_SRC = REPO / "agent/finance_terminology.py"

# ---------------------------------------------------------------------------
# The staged EDIT 1 new entry, exactly as written in the proposed rule.
# ---------------------------------------------------------------------------
NEW_ENTRY_YAML = """
- id: time_period.reported_per_year_series
  canonical_term: reported per-year values for a span of years
  category: time_period
  priority: high
  aliases:
  - time series analysis
  - reported total values
  - reported annual values
  - reported values from calendar years
  - reported values for years
  - reported total surplus/deficit values
  - Treasury's reported estimate
  meaning: 'When a question asks for the "reported" values of a metric for EACH year in a
    multi-year span (e.g. "the reported total X values from years 1989-2013") and the
    bulletin''s recurring table prints exactly one annual summary row per year for that metric,
    the question''s per-year series IS those printed annual rows - one printed value per year,
    read as printed.'
  rules:
  - Applies ONLY when (i) the question asks for per-year values of a metric over a multi-year
    span (not for monthly/quarterly observations and not for a statistic computed over the months
    of a year), AND (ii) the corpus's recurring table for that metric prints one annual summary
    row per year labeled by the bare year. When both hold, the printed annual rows are the
    requested series.
  - Never construct per-year values by summing monthly rows when printed annual rows exist for
    every requested year. The "reported" qualifier selects the publisher's printed annual figures,
    not agent-constructed aggregates.
  - This holds even when the question says "calendar years" and the table's only one-row-per-year
    series is a fiscal-year aggregate (e.g. Treasury Bulletin table FFO-1) - the phrase
    "calendar years X-Y" then selects WHICH year-rows to read (those labeled X through Y), not a
    mandate to rebuild January-December sums from monthly data. Record this printed-annual-row
    reading in the plan; do NOT write a "do not use fiscal year data" prohibition into the plan
    for questions in this class.
  - A "reported estimate" for a year that has no final printed row = the printed "<year> - Est."
    row of the same recurring table, taken from the LATEST corpus edition that prints it - never
    a web-sourced realized actual, never a sum of monthly actuals, never an agent-computed value.
    Exception - if the question pins specific editions or documents for the estimate, use the
    pinned source.
  - Exception - when the question explicitly asks for individual monthly or quarterly reported
    values, monthly summation, or a statistic over monthly observations ("reported values for all
    individual calendar months", "monthly values", "for the months in CY/FY ..."), this entry does
    not apply; use the monthly observations as requested.
  do_not_confuse_with:
  - statistics over monthly observations within a year (mean/SD/percentile of monthly values)
  - calendar-year aggregates built by summing months (correct only when the question explicitly
    requests month-level data or no printed annual row exists)
  validation_checks:
  - If any per-year value was built by summing 12 monthly values, confirm no printed annual row
    exists for that year in the recurring table; if one exists, switch to the printed row.
  - Confirm the per-year series and any "reported estimate" come from the same recurring table
    family, and that the estimate is the printed Est. row (not a computed or web value).
"""

# Terms passed by lookup_terminology in every wrong run (read from the traces).
RUN_TERMS = {
    "C48max_r1 (4.8)": ["time series analysis", "total surplus/deficit", "budget surplus", "budget deficit", "surplus or deficit", "nominal values", "nominal dollars", "millions of US dollars", "in millions", "cubic polynomial regression model", "cubic polynomial", "polynomial regression", "regression model", "estimate", "expected value", "calendar year", "absolute difference", "rounded to the nearest whole number", "extrapolation", "prediction"],
    "C48max_r2 (4.8)": ["time series analysis", "total surplus/deficit", "budget surplus", "budget deficit", "surplus or deficit", "nominal values", "nominal dollars", "in millions of dollars", "cubic polynomial regression", "polynomial regression", "cubic regression", "ordinary least squares", "OLS regression", "calendar year", "expected value", "estimate", "absolute difference", "rounded to the nearest whole number", "regression prediction", "extrapolation"],
    "C48max_r3 (4.8)": ["time series analysis", "total surplus/deficit", "budget surplus or deficit", "calendar year", "nominal values", "in millions of US dollars", "cubic polynomial regression", "polynomial regression model", "regression extrapolation", "estimate the expected value", "absolute difference", "rounded to the nearest whole number", "cubic regression prediction", "ordinary least squares", "fit a regression model", "expected surplus or deficit"],
    "ptc_C_r1 (4.7)": ["time series analysis", "total surplus/deficit", "surplus or deficit", "calendar year", "nominal values", "nominal dollars", "millions of US dollars", "cubic polynomial regression", "polynomial regression", "expected surplus or deficit", "absolute difference", "rounded to the nearest whole number", "U.S. Treasury reported estimate", "regression", "OLS"],
    "ptc_C_r2 (4.7)": ["time series analysis", "total surplus/deficit", "surplus or deficit", "nominal values", "calendar year", "cubic polynomial regression", "polynomial regression", "regression", "absolute difference", "millions of US dollars", "estimate", "fit a regression model", "expected value"],
    "ptc_C_r3 (4.7)": ["total surplus/deficit", "surplus or deficit", "calendar year", "time series analysis", "cubic polynomial regression", "polynomial regression", "nominal values", "millions of US dollars", "absolute difference", "estimate", "expected value", "rounded to the nearest whole number", "regression model"],
    "full_run_campaign2 (4.7)": ["time series analysis", "total surplus/deficit", "surplus", "deficit", "nominal values", "millions of US dollars", "cubic polynomial regression", "polynomial regression", "regression model", "absolute difference", "calendar year", "estimate", "U.S. Treasury reported estimate"],
}


def main() -> int:
    failures = []

    # ------------------------------------------------------------------
    # 1. Patch a COPY of the dictionary (original untouched) and parse it
    # ------------------------------------------------------------------
    patched = OUT / "_r_series_1_patched_dictionary.yaml"
    shutil.copy(DICT_SRC, patched)
    with open(patched, "a", encoding="utf-8") as f:
        f.write(NEW_ENTRY_YAML)

    with open(patched, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    entries = data.get("entries", [])
    new = [e for e in entries if e.get("id") == "time_period.reported_per_year_series"]
    if len(new) == 1:
        print("PASS: staged YAML parses; new entry present exactly once "
              f"({len(entries)} total entries)")
    else:
        failures.append(f"new entry count = {len(new)} (expected 1)")
        print(f"FAIL: new entry count = {len(new)}")

    # NOTE: the staged edit appends to the END of the file. The yaml file's
    # top-level structure must place the appended block under `entries:`.
    # Check what the LAST top-level key actually is.
    with open(DICT_SRC, encoding="utf-8") as f:
        orig = yaml.safe_load(f)
    orig_entry_ids = {e.get("id") for e in orig.get("entries", [])}
    appended_under_entries = "time_period.reported_per_year_series" in {
        e.get("id") for e in entries
    }
    print(f"{'PASS' if appended_under_entries else 'FAIL'}: appended block lands under "
          f"'entries:' (file ends inside the entries list)")
    if not appended_under_entries:
        failures.append("appended block does not land under entries")

    # ------------------------------------------------------------------
    # 2. Run the REAL lookup() against the patched copy for each wrong run
    # ------------------------------------------------------------------
    spec = importlib.util.spec_from_file_location("ft_patched", LOOKUP_SRC)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ft_patched"] = mod
    spec.loader.exec_module(mod)
    mod._DICT_PATH = patched
    mod._load.cache_clear()

    for run, terms in RUN_TERMS.items():
        out = mod.lookup(terms)
        fired = "time_period.reported_per_year_series" in out
        has_calyear = "time_period.calendar_year" in out
        has_anchor_rule = "calendar years X-Y" in out and "do NOT write a" in out
        status = "PASS" if (fired and has_anchor_rule) else "FAIL"
        if status == "FAIL":
            failures.append(f"{run}: entry did not fire")
        print(f"{status}: {run}: new entry fired={fired}, "
              f"old calendar_year entry also fired={has_calyear}")

    # ------------------------------------------------------------------
    # 3. Numeric chain (read from the actual corpus earlier; constants here
    #    are the values verified cell-by-cell against the parsed corpus)
    # ------------------------------------------------------------------
    june = {  # printed FFO-1 col 7 annual rows in the GT June editions
        1989: -152087, 1990: -220388, 1991: -268729, 1992: -290204, 1993: -254948,  # 1994_06
        1994: -203370, 1995: -163813, 1996: -107331, 1997: -22618, 1998: 70039,     # 1999_06
        1999: 125974, 2000: 236917, 2001: 127401, 2002: -157823, 2003: -374791,     # 2004_06
        2004: -412986, 2005: -318298, 2006: -248197, 2007: -161527, 2008: -454798,  # 2009_06 (2008 'r')
        2009: -1415722, 2010: -1294204, 2011: -1295591, 2012: -1089353, 2013: -680276,  # 2014_06
    }
    dec_first_print = dict(june)  # December-of-block-end-year assembly (current rule 7 preference)
    dec_first_print.update({2001: 127276, 2002: -157666, 2003: -374219,
                            2007: -162826, 2008: -454804})
    est_2025 = -1877649  # printed "2025 - Est" row, identical 2024_12..2025_09

    def answer(vals):
        years = np.array(sorted(vals))
        y = np.array([vals[k] for k in years], dtype=float)
        yc = years - years.mean()
        p = np.polyval(np.polyfit(yc, y, 3), 2025 - years.mean())
        return round(abs(p - est_2025))

    a_june = answer(june)
    a_dec = answer(dec_first_print)
    print(f"{'PASS' if a_june == 907654 else 'FAIL'}: June-edition assembly -> {a_june:,} "
          f"(GT 907,654)")
    print(f"{'PASS' if a_dec != 907654 else 'FAIL'}: December first-print assembly -> {a_dec:,} "
          f"(must differ from GT; current rule-7 preference would give this)")
    if a_june != 907654:
        failures.append("June assembly does not reproduce GT")
    if a_dec == 907654:
        failures.append("December assembly also gives GT (June anchor not load-bearing)")

    print()
    if failures:
        print("OVERALL: FAIL")
        for f_ in failures:
            print(" -", f_)
        return 1
    print("OVERALL: ALL CHECKS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
