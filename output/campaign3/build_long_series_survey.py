#!/usr/bin/env python3
"""Campaign-3 P1 design survey: long-series / multi-value assembly questions.

Classifies all 133 OfficeQA Pro questions by the number of corpus (Treasury Bulletin)
table values the question requires, identifies the >=5-value "multi-value assembly"
class, and cross-references campaign-2 correctness/stability + GT-ceiling exclusions
to produce the P1 (citations-grounded 1M-context extraction) target and control sets.

Definitions used:
- n_values: estimated count of numeric values that must be EXTRACTED FROM THE CORPUS
  (Treasury Bulletin tables/charts) to compute the answer. External web values
  (CPI, FX rates, GDP) are NOT counted (the citation extractor cannot help with those).
- recurring_table: True when the needed values come from the same recurring table
  family across >=2 bulletin editions (the prime citation-extractor / N2 class).
  False when all corpus values live in a single table/page of a single edition.
- multi_value: n_values >= 5.
- unstable: documented run-to-run flips in campaign-2 era evidence
  (ptc_A/ptc_C consistency, runlistB_check, gate_revalidation).
- is_target: multi_value AND not gt_broken AND (c2 wrong OR unstable).
- control: multi_value AND not gt_broken AND c2 correct AND stable.

Sources:
- ../../officeqa_pro.csv (questions, answers, GT source files)
- output/campaign2/full_run_campaign2.jsonl (c2 score per uid)
- output/campaign2/gt_ceiling_uids.json (GT-broken exclusions)
- output/campaign2/{ptc_A,ptc_C,runlistB_check}_consistency.json + gate_revalidation.jsonl
  (instability evidence)

n_values / year_span / recurring_table are manual classifications made by reading
every question's full text (2026-06-01); they are estimates of extraction load,
not exact cell counts.
"""
import csv
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
AGENT_DESIGN = os.path.abspath(os.path.join(HERE, "..", ".."))
REPO_PARENT = os.path.abspath(os.path.join(AGENT_DESIGN, ".."))

CSV_PATH = os.path.join(REPO_PARENT, "officeqa_pro.csv")
C2_RUN = os.path.join(AGENT_DESIGN, "output", "campaign2", "full_run_campaign2.jsonl")
GT_CEILING = os.path.join(AGENT_DESIGN, "output", "campaign2", "gt_ceiling_uids.json")
OUT_PATH = os.path.join(HERE, "long_series_question_survey.json")

# ---------------------------------------------------------------------------
# Manual classification of every question that needs >=5 corpus values.
# (uid: n_values, year_span, recurring_table, classification note)
# Anything not listed here was read and classified as needing < 5 corpus values.
# ---------------------------------------------------------------------------
MULTI_VALUE = {
    # ---- single-edition series (one table in one bulletin) ----
    "UID0003": (12, "1953", False, "12 monthly defense-expenditure values, one table"),
    "UID0007": (80, "1942-1948", False, "monthly budget expenditures Mar1942-Oct1948, one historical table"),
    "UID0012": (12, "1955", False, "scan ~12 federal departments to find max spender FY1955"),
    "UID0013": (14, "1929-1942", False, "income-tax receipts FY1929-1942, OLS over 14 values"),
    "UID0027": (240, "1960-1969", False, "monthly Aa-corporate & Treasury yields 1960-69 (find max spread month)"),
    "UID0028": (241, "1960-1969", False, "same 240-value spread series + 1 railroad-receipts lookup in 2nd edition"),
    "UID0029": (240, "1960-1969", False, "average spread across 120 months x 2 series"),
    "UID0030": (18, "1990", False, "CHART counting: local maxima on page-5 line plots"),
    "UID0032": (8, "1940", False, "tobacco + wool tariff collections Feb-May 1940 (4+4 values)"),
    "UID0035": (200, "1980", False, "COUNTING: leading-digit '1' across all datapoints on one page"),
    "UID0037": (6, "2004-2006", False, "CHART: payroll employment Q1/Q2 ends x 3 years"),
    "UID0039": (25, "2003", False, "sum monthly outlays of ~25 federal agencies, Jan 2003"),
    "UID0042": (50, "2020", False, "UI tax receipts across 50 states"),
    "UID0049": (9, "1933-1941", False, "defense expenditures FY1933-1941, CV of log growth"),
    "UID0050": (6, "1941", False, "National Defense Series issues in maturity schedule"),
    "UID0053": (10, "1995-1999", False, "2 debt series x 5 fiscal years"),
    "UID0056": (41, "1950-1990", False, "CHART: personal saving rate peak across 41 years"),
    "UID0069": (10, "1990-1999", False, "January New-Aa yields for 10 years, expected shortfall"),
    "UID0071": (8, "2007", False, "TIPS monthly prices Jan-Aug 2007, population stddev"),
    "UID0073": (12, "1981", False, "monthly net outlays by function CY1981"),
    "UID0083": (12, "1980-1981", False, "monthly net outlays by function FY1981"),
    "UID0084": (8, "1961-1968", False, "interest on public debt FY1961-1967 + FY1968 actual, OLS"),
    "UID0108": (12, "2017-2018", False, "monthly excise-tax receipts FY2018, MAD"),
    "UID0114": (49, "1999-2003", False, "monthly AA yields 1999-2002 + Jan 2003 actual, OLS"),
    "UID0118": (12, "1957-1968", False, "June Treasury yields 1957-1968 (12) (+1 external FRED value)"),
    "UID0121": (7, "1980-1981", False, "7 investor categories' bill holdings vs $200M threshold"),
    "UID0123": (6, "1941", False, "American vessels + grand-total tonnage, Jan-Mar 1941"),
    "UID0165": (5, "2000-2004", False, "mutual-fund holdings end-March 2000-2004 (+ external FX)"),
    "UID0173": (5, "1980", False, "Total Federal Securities Feb-Jun FY1980 (+ external CPI)"),
    "UID0175": (6, "1938", False, "high-grade corporate bond yields Jan-Jun 1938"),
    "UID0180": (5, "2005-2009", False, "govt-account debt holdings FY2005-2009, sum"),
    "UID0184": (5, "1948", False, "all FICB debenture yields on one quotation date"),
    "UID0187": (5, "1940", False, "silver production Apr-Aug 1940, geometric mean"),
    "UID0195": (36, "1953-1956", False, "monthly long-bond yields Jul1953-Jun1956, OLS"),
    "UID0211": (5, "1949-1953", False, "annual total savings-bond sales x 5 years"),
    "UID0227": (6, "1982", False, "monthly sales + redemptions Jul-Sep 1982"),
    "UID0238": (15, "1982", False, "maturity schedule CY1982, sum of non-52-week securities"),
    # ---- multi-edition recurring-table series (prime citation-extractor class) ----
    "UID0004": (24, "1940-1953", True, "12 months x 2 years from 2 editions of monthly defense table"),
    "UID0005": (24, "1940-1953", True, "same 24 values as UID0004 (+ external CPI)"),
    "UID0018": (39, "1984-1987", True, "monthly judiciary outlays Jan1984-Mar1987 across 4 March editions"),
    "UID0022": (9, "1990-1998", True, "annual agriculture outlays 1990-1998 across 2 editions"),
    "UID0057": (12, "1969-1980", True, "PROTOTYPE: gross federal debt at end-Jan from 12 separate January bulletins (per question text)"),
    "UID0068": (8, "2016", True, "quarterly OCS rents+royalties CY2016 across 2 editions"),
    "UID0096": (6, "1939-1941", True, "duties collected + dutiable import values per FY x 3 years, 2 editions"),
    "UID0100": (7, "2007-2013", True, "Judicial Branch outlays FY2007-2013 across 2 editions"),
    "UID0102": (12, "2020-2021", True, "monthly corporate income-tax receipts FY2021 across 4 quarterly editions"),
    "UID0103": (50, "1942-1966", True, "Treasury + Moody AAA yields 1942-1966 across 2 editions"),
    "UID0109": (10, "2011-2020", True, "DoD outlays FY2011-2020 across 2 editions"),
    "UID0110": (28, "2013-2019", True, "quarterly real GDP growth CY2013-2019 across 2 editions"),
    "UID0111": (30, "2010-2024", True, "receipts + outlays FY2010-2024 across 4 editions, HP filter"),
    "UID0112": (40, "1991-2010", True, "on-budget + off-budget receipts FY1991-2010 across 4 editions"),
    "UID0117": (5, "1972-1976", True, "calendar-year maturity totals from end-Feb schedules, 5 editions"),
    "UID0122": (12, "2000-2002", True, "ESF FX-holdings + total assets, 6 period-ends across 3 editions"),
    "UID0134": (21, "1962-1965", True, "tax & loan balances Jul-Jan x 3 spans across 3 editions"),
    "UID0135": (6, "1991-1996", True, "Total Liabilities of Foreign Countries CY1991-1996 across 4 editions"),
    "UID0136": (13, "1953-1955", True, "weekly 91-day bill rates in September x 3 years across 3 editions"),
    "UID0140": (26, "1989-2013", True, "surplus/deficit CY1989-2013 (25) + 2025 estimate across 5 editions, cubic fit"),
    "UID0147": (40, "1948-1952", True, "fixed-maturity issues in maturity schedules across 4 editions, OLS"),
    "UID0148": (30, "1972-1974", True, "13-week bill quotations, last week of April x 3 editions"),
    "UID0149": (14, "1962-1963", True, "7 investor categories x 2 years TAB holdings, 2 editions"),
    "UID0150": (5, "1972-1976", True, "3.5% 1990 bond bid prices end-March 1972-1975 + 1976 actual, 5 editions (+ external FX)"),
    "UID0154": (24, "1977-1979", True, "monthly bill outstandings Feb1977-Jan1979 from 2 ownership surveys"),
    "UID0155": (16, "2010-2013", True, "4 reserve assets x end-July x 4 years across 4 editions"),
    "UID0161": (48, "1979-1984", True, "monthly Treasury + New-Aa yields, CY1979 and CY1984, 2 editions"),
    "UID0177": (6, "1950-1952", True, "marketable + nonmarketable debt x 3 periods across 3 editions (+ external FX)"),
    "UID0179": (8, "1975-1976", True, "Belgian-franc + Canadian-dollar positions x 4 quarters across 3 editions"),
    "UID0182": (6, "2009-2011", True, "Canadian-dollar + total liabilities x 3 year-ends across 3 editions"),
    "UID0203": (11, "1960-1964", True, "statutory-debt-limitation components x 5 periods across 5 editions"),
    "UID0205": (34, "1948-1964", True, "receipts + expenditures FY1948-1964 across 2 editions (+ external FX)"),
    "UID0215": (12, "1987-1990", True, "2-year note auction tenders, Q4 x 4 years across 4 editions"),
    "UID0216": (6, "1941-1943", True, "net receipts + defense expenditures per CY x 3 years across 3 editions"),
    "UID0246": (30, "1970-1975", True, "bill schedules (regular weekly/annual + TAB) on 2 dates across 2 editions"),
}

# n_values estimates for the questions needing < 5 corpus values (for completeness).
FEW_VALUE = {
    "UID0001": 1, "UID0009": 2, "UID0010": 2, "UID0015": 2, "UID0017": 3, "UID0019": 4,
    "UID0025": 2, "UID0031": 1, "UID0036": 4, "UID0044": 2, "UID0055": 2, "UID0058": 3,
    "UID0059": 2, "UID0062": 2, "UID0065": 2, "UID0077": 4, "UID0085": 4, "UID0086": 2,
    "UID0093": 3, "UID0094": 4, "UID0097": 3, "UID0101": 2, "UID0113": 4, "UID0120": 3,
    "UID0124": 4, "UID0130": 2, "UID0133": 2, "UID0169": 2, "UID0170": 2, "UID0172": 3,
    "UID0174": 4, "UID0183": 3, "UID0188": 3, "UID0190": 2, "UID0193": 3, "UID0194": 2,
    "UID0196": 2, "UID0201": 4, "UID0204": 2, "UID0207": 2, "UID0212": 2, "UID0213": 2,
    "UID0214": 1, "UID0218": 2, "UID0219": 2, "UID0220": 2, "UID0221": 2, "UID0222": 2,
    "UID0223": 4, "UID0224": 3, "UID0225": 2, "UID0226": 3, "UID0228": 2, "UID0230": 2,
    "UID0233": 2, "UID0237": 2, "UID0240": 2, "UID0243": 3, "UID0244": 2, "UID0245": 2,
    "UID0168": 4,
}

# Few-value questions whose values nevertheless span >=2 editions of the same recurring
# table (below the >=5 threshold but worth tracking as near-threshold cases for routing).
FEW_VALUE_RECURRING = {
    "UID0168": "4 monthly grand totals May-Aug 1939 across 4 editions (quadratic fit)",
    "UID0172": "3 UK liability values across 3 editions (+ external FX); c2 WRONG",
    "UID0188": "3 silver-stock values across 3 editions (+ external prices)",
    "UID0193": "fish-quota quantities Jan/Feb 1939 + Mar 1940 across 2 editions; c2 WRONG",
    "UID0224": "3 bond-yield values across 3 editions",
    "UID0226": "3 statutory-debt values across 3 editions",
}

# Documented run-to-run instability (campaign-2-era evidence) for questions that are
# CORRECT in the c2 full run but cannot be trusted as controls.
UNSTABLE_EVIDENCE = {
    "UID0056": "runlistB_check_consistency.json: 1/3 correct post-c2 (preds 1975/1975/1973); runlist-B documented flipper",
    "UID0071": "ptc_C_consistency.json: 2/3 correct (preds 0.900544/1.170826/0.900544)",
    "UID0149": "ptc_C_consistency.json: 2/3 correct (preds 3/3/5); named in c2 report headroom (counting flips)",
    "UID0246": "gate_revalidation.jsonl: scored 0.0 (39741.80) after gates; c2 regression-diagnosis case (subagent crash + wrong-table self-extraction)",
    # Also-unstable questions that are already wrong in the c2 full run (listed for completeness):
    "UID0012": "runlistB_check_consistency.json: 1/3 (35,533/36,080/16,647)",
    "UID0084": "runlistB_check_consistency.json: 0/3, byte-identical wrong answer (Phase-1 parse flipper)",
    "UID0100": "ptc_A 3/3 correct but full run wrong (last-digit flip 8.705 vs 8.706)",
    "UID0121": "ptc_C_consistency.json: 2/3 correct (preds 2/2/4) but wrong in full run",
    "UID0140": "ptc_C_consistency.json: 0/3, three different answers (355,762/518720/566617)",
    "UID0150": "ptc_C: consistent but wrong 3/3 ([206.06, -4.18])",
}

# Probable root cause notes for targets (from c2 prediction-vs-GT diff + diagnosis files).
TARGET_NOTES = {
    "UID0012": "max-over-departments; vintage-sensitive; always-unstable class (c2 headroom)",
    "UID0013": "OLS coefficients near-miss -> 1-2 of 14 values misread",
    "UID0039": "25-agency sum off by 459/180681 -> 1-2 agency values wrong",
    "UID0049": "CV near-miss (1.54 vs 1.56) -> one of 9 values off",
    "UID0056": "chart-read peak year flips 1973/1975",
    "UID0069": "format/unit error (-0.19 vs -18.51%): assembled values likely right, percent conversion wrong",
    "UID0071": "8-value stddev flips between two answers across runs",
    "UID0084": "Phase-1 parse flipper (drops 'computed') -> P2 plan-verification target, ALSO multi-value",
    "UID0096": "unit error (38.756 vs 0.388): duty-rate ratio scaled wrong; values from 2 editions",
    "UID0100": "OLS intercept last-digit (8.705 vs 8.706): precision on assembled values",
    "UID0110": "picked wrong year AND wrong geometric mean from 28 quarterly values",
    "UID0121": "threshold count over 7 categories (4 vs 2)",
    "UID0135": "mean of 6 cross-edition values badly off (1.04M vs 951K) -> wrong values assembled",
    "UID0140": "PRIME long-series case: 25-value cubic fit, answers vary 100K-900K across runs",
    "UID0147": "fixed-maturity classification across 4 maturity schedules (57.0 vs 39.5)",
    "UID0149": "threshold count flips 3/5 across runs",
    "UID0150": "PRIME long-series case: 5-edition bond-price series + FX, stable-wrong",
    "UID0154": "24-month threshold count (7 vs 12) -> half the months never assembled",
    "UID0155": "16-value geometric mean near-miss (29630 vs 29347)",
    "UID0165": "5 values + VaR + external FX (4447 vs 4928)",
    "UID0179": "8-value correlation near-miss (0.3625 vs 0.3719) -> one value off",
    "UID0180": "5-value sum off by 21 -> one value from wrong vintage/revision",
    "UID0216": "CY receipts/defense ratios from 3 editions (0.48 vs 0.68) -> wrong vintage or CY/FY confusion",
    "UID0238": "maturity-schedule inclusion criteria (95068 vs 80686) -> wrong securities included",
    "UID0246": "bill-schedule sums across 2 editions; c2 regression case, gated but still flips",
}


def main():
    with open(CSV_PATH) as f:
        rows = list(csv.DictReader(f))

    c2 = {}
    with open(C2_RUN) as f:
        for line in f:
            r = json.loads(line)
            c2[r["uid"]] = r

    gt_broken = json.load(open(GT_CEILING))["uids"]

    survey = []
    for r in rows:
        uid = r["uid"]
        n_src = len([s for s in r["source_files"].split("\n") if s.strip()])
        c2_row = c2.get(uid, {})
        c2_correct = c2_row.get("score") == 1.0

        if uid in MULTI_VALUE:
            n_values, year_span, recurring, note = MULTI_VALUE[uid]
            multi = True
        else:
            n_values = FEW_VALUE.get(uid)
            if n_values is None:
                raise KeyError(f"{uid} missing from both classification tables")
            years = sorted(set(re.findall(r"\b(19[2-9]\d|20[0-2]\d)\b", r["question"])))
            year_span = f"{years[0]}-{years[-1]}" if len(years) > 1 else (years[0] if years else None)
            recurring = uid in FEW_VALUE_RECURRING
            note = FEW_VALUE_RECURRING.get(uid, "needs <5 corpus values")
            multi = False

        broken = uid in gt_broken
        unstable = uid in UNSTABLE_EVIDENCE
        is_target = multi and not broken and ((not c2_correct) or unstable)
        if not multi:
            role = "not_multivalue"
        elif broken:
            role = "gt_broken_excluded"
        elif is_target:
            role = "target"
        else:
            role = "control"

        entry = {
            "uid": uid,
            "n_values": n_values,
            "year_span": year_span,
            "recurring_table": recurring,
            "c2_correct": c2_correct,
            "is_target": is_target,
            # --- supplementary fields ---
            "multi_value": multi,
            "role": role,
            "n_gt_source_editions": n_src,
            "gt_broken": broken,
            "gt_broken_reason": gt_broken.get(uid),
            "unstable": unstable,
            "unstable_evidence": UNSTABLE_EVIDENCE.get(uid),
            "c2_predicted": c2_row.get("predicted"),
            "ground_truth": c2_row.get("ground_truth", r["answer"]),
            "extraction_note": note,
            "target_root_cause": TARGET_NOTES.get(uid) if is_target else None,
        }
        survey.append(entry)

    # ---- summary block ----
    mv = [e for e in survey if e["multi_value"]]
    fixable_mv = [e for e in mv if not e["gt_broken"]]
    targets = [e for e in survey if e["is_target"]]
    controls = [e for e in survey if e["role"] == "control"]
    recurring_mv = [e for e in fixable_mv if e["recurring_table"]]
    recurring_targets = [e for e in targets if e["recurring_table"]]
    single_mv = [e for e in fixable_mv if not e["recurring_table"]]
    single_targets = [e for e in targets if not e["recurring_table"]]
    non_mv = [e for e in survey if not e["multi_value"]]
    fixable_non_mv = [e for e in non_mv if not e["gt_broken"]]
    wrong_non_mv = [e for e in fixable_non_mv if not e["c2_correct"]]
    e4 = [e for e in fixable_mv if e["n_gt_source_editions"] >= 4 or e["uid"] == "UID0057"]
    e4_bad = [e for e in e4 if e["is_target"]]
    small_targets = [e for e in targets if e["n_values"] <= 8]

    summary = {
        "n_questions": len(survey),
        "n_multivalue_questions": len(mv),
        "n_multivalue_gt_broken": len(mv) - len(fixable_mv),
        "gt_broken_multivalue_uids": sorted(e["uid"] for e in mv if e["gt_broken"]),
        "n_targets": len(targets),
        "target_uids": sorted(e["uid"] for e in targets),
        "n_targets_wrong": len([e for e in targets if not e["c2_correct"]]),
        "n_targets_correct_but_unstable": len([e for e in targets if e["c2_correct"]]),
        "n_controls": len(controls),
        "control_uids": sorted(e["uid"] for e in controls),
        "failure_rates": {
            "multivalue_fixable": f"{len(targets)}/{len(fixable_mv)} = {len(targets)/len(fixable_mv):.0%} wrong-or-unstable",
            "non_multivalue_fixable": f"{len(wrong_non_mv)}/{len(fixable_non_mv)} = {len(wrong_non_mv)/len(fixable_non_mv):.0%} wrong",
            "recurring_multi_edition": f"{len(recurring_targets)}/{len(recurring_mv)} = {len(recurring_targets)/len(recurring_mv):.0%}",
            "single_edition_multivalue": f"{len(single_targets)}/{len(single_mv)} = {len(single_targets)/len(single_mv):.0%}",
            "four_plus_editions": f"{len(e4_bad)}/{len(e4)} = {len(e4_bad)/len(e4):.0%}",
        },
        "threshold_analysis": {
            "targets_needing_only_5_to_8_values": sorted(e["uid"] for e in small_targets),
            "note": (
                "NEXT_CAMPAIGN.md's draft routing threshold ('>8 values from one table family') "
                f"would miss {len(small_targets)}/{len(targets)} targets."
            ),
        },
    }

    # Main artifact: a top-level ARRAY of per-question records (per task spec).
    with open(OUT_PATH, "w") as f:
        json.dump(survey, f, indent=1)
    # Companion artifact: aggregate stats used for the P1 routing-rule design.
    summary_path = OUT_PATH.replace(".json", "_summary.json")
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=1)
    print(f"Wrote {OUT_PATH} ({len(survey)} rows)")
    print(f"Wrote {summary_path}")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
