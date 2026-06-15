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

## 3. Vintage policy — Treasury-Bulletin-specific revision rules (highest overfit risk in the prompt)

Source: `campaign4/agent/skills/system_prompt.md:105–353` ("Vintage policy" +
"Printed-total reconciliation and cross-edition consensus"), mirrored in
`agent/skills/search_protocol.md:75–120` and `agent/skills/web_protocol.md:58–88`.

**Why this is the most dangerous block to carry over verbatim.** Every rule below
is calibrated to *Treasury Bulletin publishing behaviour*: monthly→quarterly
cadence, a **spring revision cycle that completes by the June (mid-year) edition**,
a **rolling history window**, **`p`/`r` preliminary/revised flags**, a **~2-year
forward settlement window**, and **externally-reported survey series** (TIC,
foreign-currency-position). On a corpus that revises/reprints on a *different*
rhythm, these are "confident, specific, and wrong" — the exact failure mode the
Generalization doc warns about. **Default action: keep the abstract skeleton
(rules 1–3), DELETE the cadence-bound specifics (4c window, 4d, 5–7), and
RE-DERIVE the revision rules from the recon pass once the new corpus's reprint
behaviour is known.**

> Discuss with mentor: does the new corpus even *have* multi-vintage reprinting
> (same datum printed differently across editions)? If **no** → the whole §3 block
> can be deleted, not just edited. If **yes** → recon must answer: (a) what is the
> reprint/revision cadence, (b) is there a "settle-by" edition analogous to June,
> (c) are there preliminary/revised flags, (d) are there externally-reported
> survey series needing a "settled value".

### 3a. Priority skeleton — 🟢 KEEP (corpus-agnostic concepts)

| Rule | File:line | What it says | Verdict |
|------|-----------|--------------|---------|
| 1. Pinned source | `system_prompt.md:110–111` | Question names a doc/date → use that edition's printed value verbatim | **Keep** — universal |
| 3. Question-level vintage wording | `system_prompt.md:137–140` | "as originally reported" → first print; "revised/final/latest" → latest revision | **Keep** — universal |
| 2. Classification-scheme match (concept) | `system_prompt.md:113–135` | Distinguish *numerical correction* from *structural reclassification*; pick the edition whose classification scheme matches the question | **Keep the concept**, but the trigger phrases ("reclassified", "transferred to", "budget reclassifications") are TB-flavored — re-derive examples from new corpus |

### 3b. Default = first print (rule 4) — 🟡 KEEP concept, ⚠️ specifics are TB-bound

| Sub-rule | File:line | Specific rule (as written) | Verdict |
|----------|-----------|----------------------------|---------|
| **4. Default = first print** | `system_prompt.md:142–145` | When rules 1–3 don't apply, use the **first print**, scoped by what the computation needs | **Keep concept** (good default), but "first print" assumes you can identify the earliest covering edition — depends on cadence |
| 4a. Contiguous span | `:146–153` | Sum/avg/regression over a consecutive range → take the **earliest single bulletin** whose table holds the FULL span, use all its printed values; don't adopt revisions from later editions | **Re-derive** — "single bulletin holds the full span" is a TB table-layout assumption |
| 4b. Disjoint periods + endpoint-representation consistency | `:155–190` | Each endpoint from the **earliest edition that prints it in the recurring table column**; all endpoints in the SAME printed form (column, not footnote) | **Keep** representation-consistency concept; **re-derive** "recurring table column" framing |
| 4c. Settled-value carve-out (survey data) | `:192–272` | For **externally-reported survey series** (TIC, by-country liabilities/claims, foreign-currency-position): use the **settled value**, tracked forward over a **~2-year window** (post-1983: through `(Y+2)_12`); window-edge plateau of **≥3 identical printings** = settled; multi-period comparisons track to terminal settlement | 🔴 **DELETE / re-derive** — `(Y+2)_12`, the 2-year window, `p`-flags, and the survey-series list are all TB-specific |
| 4d. Superseded-series carve-out | `:274–289` | Publisher-constructed derived series (average-yield, indexes) recomputed under changed methodology → recomputed series supersedes first print when documented + persistent | 🔴 **DELETE / re-derive** — TB-specific derived series |

### 3c. Cross-edition assembly (rules 5–7) — 🔴 DELETE / re-derive (most TB-specific)

| Rule | File:line | Specific rule (as written) | Verdict |
|------|-----------|----------------------------|---------|
| 5. Assembly across editions | `system_prompt.md:291–316` | Only when no single bulletin covers the span: take each period from the **earliest edition that prints it**; **never** difference cumulative figures across editions; within-edition to-date reconciliation is mandatory | 🔴 Re-derive — "cumulative/to-date rows" is a TB table feature |
| 6. Summing monthly values | `:318–321` | Sum **individual monthly rows**, not an annual summary row; source months from the earliest single bulletin containing all needed months | 🔴 Re-derive — assumes monthly rows + annual summary coexist |
| **7. Long multi-period historical assembly (minimal vintage seams)** | `:323–353` | Partition span into blocks; **source each block from the MID-YEAR (JUNE) edition of the calendar year FOLLOWING the block's last period** — rationale: TB's spring revision cycle completes by June, later-in-year editions re-base older periods, the next December edition drops the oldest period from the rolling window. **Fallback order: June → March (same yr) → September (same yr) → December (block's last period's year, = first print).** Never mix per-period vintages across editions. | 🔴 **DELETE / re-derive** — **this is the literal "prefer the June edition" rule.** The June/March/Sept/Dec fallback chain is 100% TB calendar behaviour and will mislead on any other cadence |

### 3d. Printed-total reconciliation & cross-edition consensus — 🟡 KEEP (OCR/parse hygiene)

| Rule | File:line | What it says | Verdict |
|------|-----------|--------------|---------|
| Printed-total reconciliation | `system_prompt.md:355–367` | Sum components, compare to printed total; gap ≤~1 unit/component = rounding (report component sum); larger gap = OCR error in a cell — repair only if independently confirmed, **never** by arithmetic back-out from the total | **Keep** — generic parse-integrity check, useful on any parsed-PDF corpus |
| Cross-edition consensus (OCR override) | `:369+` | Same datum across editions, exactly one differs by a single-digit substitution/dropped digit → treat singleton as OCR artifact, use consensus | **Keep concept**; "across editions" only works if the new corpus reprints the same datum |

### 3e. Interaction with exchange rates (FX *will* be involved — confirmed)

The vintage rules and the FX rules cross-reference each other; if you keep FX you
must keep the *current-vs-historical* vintage handling for external series, but it
is **lighter** than the TB ledger rules above:

| File:line | Rule | Verdict |
|-----------|------|---------|
| `web_protocol.md:71–88` | For external series (FX, deflators), **"current official series as published today"** is the default vintage; an explicit question source/base overrides | **Keep** — this is the external-data vintage rule, independent of TB cadence |
| `system_prompt.md:585–606` | Exchange-rate dispatch: literal-date quote vs nearest preceding business day; pegged-regime par substitution; defer to web subagent's recommendation | **Keep** (FX in scope) — but verify the new questions actually need pegged-regime/par logic |
| `system_prompt.md:608–622` | External-factor source priority (machine-readable raw → official secondary → display) + precision gate | **Keep** — corpus-agnostic numeric hygiene |

### 3f. Suggested pre-competition action on §3

- [ ] **Decide with mentor:** does the new corpus reprint the same datum across editions at all? (gates whether §3 survives)
- [ ] If yes, **recon must report**: reprint cadence, any "settle-by" edition (June analogue), p/r-style flags, externally-reported survey series.
- [ ] **Delete now (no new-corpus equivalent possible until recon):** rule 7 June/March/Sept/Dec chain (`:337–344`), 4c `(Y+2)` window (`:219–224`), 4d (`:274–289`).
- [ ] **Keep verbatim:** rules 1 & 3 (`:110–111`, `:137–140`), printed-total reconciliation (`:355–367`), external-factor precision (`:608–622`).
- [ ] **Re-derive after recon and re-insert:** rules 4a/4b/5/6 rewritten to the new corpus's table layout and reprint rhythm.
