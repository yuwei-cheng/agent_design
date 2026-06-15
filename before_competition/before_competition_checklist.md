# Before-Competition Checklist

What to review/change before the live run, especially when the organizers ship a
**new (but "very similar") corpus** of PDFs + parsed txt.

Two parts:
1. [New-data migration](#1-new-data-migration--paths-filenames-dates) — paths, filename convention, publication cadence/dates that must be re-pointed.
2. [Terminology dictionary cleanup](#2-terminology-dictionary-overfit-cleanup) — overfit entries that mis-fire on a new corpus.

---

## 1. New-data migration — paths, filenames, dates

### 1a. Filesystem paths & filename convention (highest priority — fails *silently*)

These resolve the corpus on disk. If the new data uses a different directory or
filename prefix, the glob returns **nothing** and every document tool returns
"not found" with **no error** — the agent will think the data is missing.

| File:line | Current value | Change if… |
|-----------|---------------|------------|
| `agent/tools.py:24–28` | `TRANSFORMED_DIR = parents[2]/"treasury_bulletins_parsed"/"transformed"` | parsed-txt folder name/location differs |
| `agent/tools.py:30` | `PDF_DIR = parents[2]/"treasury_bulletin_pdfs"` | PDF folder name/location differs |
| `agent/tools.py:127` | `glob("treasury_bulletin_*.txt")` | **filename prefix differs** — without this fix `_all_files` is empty and `list_documents`/`search`/`read` all silently fail |
| `agent/tools.py:291–293` | `_resolve_pdf_path`: pdf stem == txt stem (`{stem}.pdf`) | the PDF and txt for the same issue don't share a stem |
| `agent/tools.py:428–431` | `_year_of`: `re.search(r"_(\d{4})_", filename)` | year is not encoded as `_YYYY_` in the filename → year-range filtering breaks |

> **Most robust fix:** make the prefix/dir configurable (env var or config) and
> change the glob to `*.txt`. Then `_year_of` can fall back to "first 4-digit run
> in the name."

### 1b. Publication cadence & date windows (drives the planner to build filenames)

`candidate_bulletins` are **constructed by the planner LLM from these rules**, then
searched verbatim (`agent.py:1118`). If the new corpus has a different cadence,
date span, or fiscal calendar, the planner fabricates filenames that don't exist
→ 0 search hits even though the files are on disk.

| File:line | Hardcoded assumption |
|-----------|----------------------|
| `agent/agent.py:147` | tool desc: "Publishing schedule: monthly 1939–1982; quarterly (03/06/09/12) from 1983." |
| `agent/skills/system_prompt.md:4` | filename format `treasury_bulletin_YYYY_MM.txt` |
| `agent/skills/system_prompt.md:43–45` | monthly 1939–1982 / quarterly 1983–present |
| `agent/skills/system_prompt.md:71–83` | cadence rules, the **1983 monthly→quarterly crossover**, forward-window candidate tables, **fiscal-year end dates (Sep 30 post-1976 / Jun 30 pre-1976)** |
| `agent/skills/system_prompt.md:65–66`, `220–221` | **two-year forward revision window** (data ending year Y → include editions through ~`(Y+2)`) |

> **Most robust fix:** have the planner call `list_documents` first and pick
> candidates from the **actually available** filenames, instead of constructing
> names from cadence rules. Demote the cadence/fiscal rules to hints.

### 1c. Corpus span & citation strings (cosmetic — affects wording / source_docs, not score-critical)

| File:line | Current value | Note |
|-----------|---------------|------|
| `agent/tools.py:7` | docstring "span 1939–2025" | update span |
| `reference_agent.py:118` | `_BULLETIN_RE = treasury_bulletin_\d{4}_\d{2}` | citation extraction from transcript; update prefix |
| `reference_agent.py:305` | prose regex "treasury bulletin \<Month\> \<Year\>" | prose-citation fallback |
| `reference_agent.py:311` | default `"U.S. Treasury Bulletin corpus (1939-2025)"` | default source_docs string |

### 1d. NOT a concern (verified)

- `datetime.now()` at `agent/agent.py:583,600,1422,1435` and `agent/tools.py:494`
  is **only log/trace timestamps** — no answer logic depends on the current date.
- `_year_of` regex `_(\d{4})_` is fairly general; only breaks if the year stops
  being delimited by underscores.

### 1e. Smoke test after dropping in new data

- [ ] `list_documents()` returns a **non-empty** list (catches 1a prefix/path mistakes)
- [ ] `search_document(<one known new file>, [<a keyword>])` returns hits
- [ ] one `read_pdf_pages` / render call succeeds (catches 1a PDF-stem mismatch)
- [ ] run 2–3 known questions end-to-end and confirm candidate filenames the
      planner emits actually exist on disk (catches 1b cadence drift)

---

## 2. Terminology dictionary — overfit cleanup

Source file: `campaign4/agent/finance_terminology_dictionary.yaml` (3174 lines)

Classification axis: **does the entry's body bind to Treasury-Bulletin-specific
tables / editions / cell values?** The lookup (`finance_terminology.py`) triggers
purely on `canonical_term`/`aliases`, so an entry with generic aliases but
edition-specific content will still fire on a new corpus and inject stale facts.

**Totals:** 🔴 3 overfit · 🟡 5 semi-overfit · 🟢 ~100 generic entries + 10 precedence rules + confusion_pairs.

### 🔴 Overfit (3)

Whole entry is built around one known question; aliases are generic, so on a
new (even "similar") corpus they will mis-fire and inject wrong specifics.
**Recommend: isolate behind a corpus/version gate, or strip hardcoded values.**

| id | Line | What's hardcoded |
|----|------|------------------|
| `international_finance.us_liabilities_owed_to_country` | L2497 | TB table-code routing CM-I-2/3/4, CM-III-2, CM-IV-2, IFS-2/3, with "2001 renumbering" era logic |
| `scope.department_total` | L2803 | Defense FY1955 = 35,532+548+0 = **36,080**, Total 64,570; editions 1956_08 / 1958_10 / 1968_01; the 1958_10 column-shift fix |
| `transformation.exchange_rate_source_precedence` | L3044 | `treasury_bulletin_2016_06` yen blank/nan parse, swap to `_2016_09`; FX parse-artifact fix |

### 🟡 Semi-overfit (5)

Core rule is generalizable, but the entry is anchored to a TB example, concept,
or hardcoded illustrative value. **Recommend: keep the rule, strip/gate the anchor.**

| id | Line | General rule (keep) | TB anchor (strip / gate) |
|----|------|---------------------|--------------------------|
| `government_finance.computed_interest_charge` | L1824 | (concept definition only) | "Treasury Bulletin term of art" (CICN) — keep only if new corpus is still Treasury Bulletins |
| `time_period.month_anchored_range_endpoint` | L1993 | Under-specified growth/CAGR endpoint inherits the named month; elapsed years = annualization N | OFS-2, 2013 editions, cells 5,147.6 / 5,573.8 / 5,145.1 / 5,571.5, `_2013_09` column-shift (L2042–2052) |
| `international_finance.tic_by_country_annual_position` | L2298 | By-country year value = printed year-end ("Calendar year X") figure; whole-year superlatives exclude regional/territory aggregates | TIC framing + example territories (no hardcoded values — lightest) |
| `time_period.reported_per_year_series` | L2356 | "reported" qualifier → read printed one-row-per-year annual figures, don't re-sum months | FFO-1 example, "Treasury Bulletin table" phrasing (L2388) |
| `transformation.inflation_target_base` | L2698 | CPI "for \<Period X\>" = target base period; convert each value by CPI_X / CPI_own (not a single divisor) | 1954_02 / 1941_01, sums 44,463 / 2,602, CPI 26.8 / 14.0, answers 39,482.03 / 156,197.76 (L2762–2770) |

### 🟢 General (corpus-agnostic) — keep as-is

**Top-of-file rules (L21–115):** the 10 `global_precedence_rules`
(relative_difference_overrides…, percent_change_overrides…, percentage_points_mean…,
yield_is_not_return, explicit_log_terms…, nominal_means_no_inflation…,
real_or_cpi_adjusted…, population_std_vs_sample, calendar_year_not_fiscal,
stock_vs_flow) plus all `confusion_pairs`.

**`entries`, grouped by namespace** (bold = scenario-style entries that live later
in the file but are still fully generic):

- **fixed_income.** (L178–464): average_amount_outstanding, coupon_rate, debt_outstanding, issuance, log_return, maturity, net_issuance, par_value, redemption, redemption_rate, return, simple_return, yield, yield_spread · **+ implied_instrument_metric (L2153)**
- **government_finance.** (L484–627): cash_balance, deficit, gross_receipts, net_receipts, obligations, outlays, public_debt, receipts, refunds, surplus, trust_fund · **+ expenditure_transfer (L1797), public_debt_subject_to_limitation (L2206)**
- **growth_compounding.** (L639–702): cagr, annualized_return, compounded_growth, growth_rate · **+ saar_deannualization (L1886), symmetric_growth_rate (L2240)**
- **international_finance.** (L721–851): balance_of_payments, capital_inflow, capital_outflow, claims, foreign_exchange_holdings, liabilities, liquidity_ratio, marketable_liabilities
- **operation.** (L853–1016): absolute_difference, absolute_percent_change, basis_points, index_number, percent_change, percentage_point_difference, rate, ratio, relative_difference, share · **+ intermediate_rounding (L1857), percent_difference (L2071), unrounded_reporting (L2182), rounding_instruction_precedence (L2418), output_scale_percent_wording (L2584), midpoint_normalized_difference (L2950)**
- **regression_correlation.** (L1034–1176): pearson_correlation, r_squared, intercept, ordinary_least_squares_regression, partial_correlation, prediction_from_regression, slope
- **risk_statistics.** (L1177–1350): coefficient_of_variation, expected_shortfall, population_standard_deviation, quantile, sample_standard_deviation, standard_deviation, tail, value_at_risk, variance · **+ gini_coefficient (L1921), z_score_vs_reference_set (L2270)**
- **statistics.** (L1351–1446): arithmetic_mean, geometric_mean, maximum, median, minimum, rank, weighted_average · **+ forecast_target_series (L2327)**
- **time_period.** (L1447–1578): annual_average, annual_total, calendar_year, exclusive_date_range, fiscal_year, inclusive_date_range, monthly_value, quarter, year_over_year
- **transformation.** (L1579–1665): box_cox_transformation, zipf_exponent, leading_digit, local_maximum, moving_average, natural_logarithm · **+ model_native_units (L2104)**
- **value_unit.** (L1666–1796): cpi_adjustment, currency_conversion, millions/billions/thousands, nominal_dollars, percent_as_decimal, real_dollars · **+ published_rate_precision (L1950)**

---

## 3. Vintage policy — Treasury-Bulletin-specific revision rules (highest overfit risk)

Source: `agent/skills/system_prompt.md:105–372` (Vintage policy + printed-total/
cross-edition rules), mirrored in `search_protocol.md:75–120` and `web_protocol.md:58–88`.

These rules are calibrated to *TB publishing behaviour*: monthly→quarterly cadence,
a **spring revision cycle completing by the June edition**, a rolling history window,
**`p`/`r` flags**, a **~2-year settlement window**, and **externally-reported survey
series** (TIC, FX-position). On a corpus with a different reprint rhythm they are
confident-but-wrong. **Keep the abstract skeleton (1–3), DELETE the cadence-bound
specifics (4c, 4d, 5–7), re-derive the rest after recon.**

| Rule | File:line | Gist | Verdict |
|------|-----------|------|---------|
| 1. Pinned source | `:110–111` | Question names doc/date → use that edition verbatim | 🟢 Keep |
| 2. Classification-scheme match | `:113–135` | Numerical correction vs structural reclassification → pick matching edition | 🟢 Keep concept; re-derive trigger phrases |
| 3. Question vintage wording | `:137–140` | "as originally reported"→first print; "revised/final/latest"→latest | 🟢 Keep |
| 4. Default = first print | `:142–145` | When 1–3 don't apply, use **first print**, scoped to the computation | 🟢 Keep concept |
| 4a. Contiguous span | `:146–153` | Earliest single bulletin holding the FULL span; no later revisions | 🟡 Re-derive (TB table layout) |
| 4b. Disjoint endpoints | `:155–190` | Each endpoint from earliest edition, same printed form (column not footnote) | 🟡 Keep consistency concept; re-derive framing |
| 4c. Settled value (survey) | `:192–272` | Survey series → settled value over **~2yr window** (`(Y+2)_12`); ≥3 identical printings = settled | 🔴 Delete (window/flags/series all TB) |
| 4d. Superseded series | `:274–289` | Recomputed derived series supersedes first print when documented+persistent | 🔴 Delete (TB derived series) |
| 5. Cross-edition assembly | `:291–316` | Each period from earliest edition; never difference cumulatives across editions | 🔴 Re-derive |
| 6. Summing monthly | `:318–321` | Sum monthly rows not annual summary row | 🔴 Re-derive |
| **7. June-edition assembly** | `:323–353` | Partition span; **each block from the MID-YEAR (JUNE) edition of the year AFTER the block's last period**; fallback June→Mar→Sep→Dec. **← the literal "prefer June" rule** | 🔴 Delete (100% TB calendar) |
| Printed-total reconciliation | `:355–367` | Components vs printed total; repair cell only if independently confirmed, never by back-out | 🟢 Keep (parse hygiene) |
| Cross-edition consensus | `:369+` | Single-digit singleton across editions = OCR artifact → use consensus | 🟢 Keep concept |

**FX vintage (FX confirmed in scope, keep — lighter than TB ledger rules):**

| File:line | Rule | Verdict |
|-----------|------|---------|
| `web_protocol.md:71–88` | External series (FX, deflators): default = "current official series as published today"; explicit source/base overrides | 🟢 Keep |
| `system_prompt.md:585–606` | FX dispatch: literal-date vs nearest business day; pegged-regime par; defer to subagent | 🟢 Keep (verify par logic still needed) |
| `system_prompt.md:608–622` | External-factor source priority + precision gate | 🟢 Keep |

**Actions:** (a) if the new corpus does not reprint the same datum across editions,
**delete all of §3**; (b) delete now: rule 7 (`:337–344`), 4c window (`:219–224`),
4d (`:274–289`); (c) keep verbatim: rules 1, 3, printed-total reconciliation, FX
block; (d) re-derive 4a/4b/5/6 after recon.

---

## 4. Other prompt sections — remaining overfit beyond paths/terminology/vintage

Audit of `system_prompt.md` + protocol files for Treasury/OfficeQA-specific content
not covered by §1–§3. The Phase 1→5 workflow, code-mediated extraction (Phase 4),
verify/arbitrate/ground (Phase 4.5/4.6/4.75), and printed-figure grounding
tie-breakers are corpus-agnostic — keep verbatim, not listed here.

| File:line | Section | Overfit content | Verdict |
|-----------|---------|-----------------|---------|
| `system_prompt.md:48–84` | **How to identify the right bulletin** | "Treasury Bulletins are the primary source"; candidate-list tables (`Y_03/Y_06/...`); **1983 monthly→quarterly crossover**; **fiscal-year ends Sep 30 post-1976 / Jun 30 pre-1976**; 2-year forward window | 🔴 **Rewrite from recon** — this is the doc's "rewrite *How to identify the right document*"; whole classification + candidate-list machinery is TB-specific (cadence partly flagged in §1b) |
| `system_prompt.md:799–849` | **Row/section selection by label match** | Rule *logic* is generic (parsimony, grand-total vs subtotal) — **keep**; but hardcodes TB semantics: "Money in Circulation" table, **"currency in circulation" = currency+coin total**, USCC statements, "Total money in circulation" equivalence | 🟡 **Strip embedded examples**, keep the rule logic |
| `system_prompt.md:409` | Degeneracy/pairing example | `FFO-3 "On-budget and Off-budget Outlays by Agency"` named table | 🟡 Cosmetic — strip example |
| `system_prompt.md:1124–1133` | Phase 4.75 grounding example | Illustrative cell values `2,602` / `3,214` in assert snippets | 🟢 Keep (generic example; swap values if desired) |
| `system_prompt.md:1176–1203` | **Chart feature counting** | Domain-general (not wrong-fact overfit), but only relevant if the task has count-features-on-chart questions | 🟢 Keep **only if** new corpus has chart-counting questions; else delete |
| `web_protocol.md:20–44` | Strategy for common sources | World Bank / IMF / FRED / BEA / BLS query conventions | 🟢 Keep (FX/external data in scope; these are the providers, not TB) |
| `system_prompt.md:1251–1308` | **FINAL_ANSWER formatting rules** | Scorer-coupled (no `$`, no unit words, list comma-space, etc.) | 🟢 **Keep verbatim** — kit/scorer unchanged |

**Actions:** (a) rewrite `:48–84` from the recon corpus map (cadence, fiscal calendar,
"primary source" framing); (b) strip TB examples from `:799–849` and `:409`, keep the
generic logic; (c) decide chart-counting (`:1176–1203`) keep/delete by whether the new
task has chart questions; (d) leave FINAL_ANSWER rules and Phase 4.x scaffold untouched.

---

## 5. After the data drops — hand-built smoke eval

- [ ] Once the new PDFs + parsed txt are in, have Claude read a few documents and
      **write a handful of questions** (mix of single-value lookups, multi-period
      computations, and an FX/conversion one), then **solve them end-to-end** with
      the de-overfit agent. Hand-check the answers against the source pages. This is
      the only real adversarial loop available without official Q&A labels — it
      catches parse errors, broken de-overfit edits, and scorer-format mismatches
      before the live round.
