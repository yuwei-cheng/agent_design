# `finance_terminology_dictionary.yaml` — Overfit Classification

Source file: `campaign4/agent/finance_terminology_dictionary.yaml` (3174 lines)

Classification axis: **does the entry's body bind to Treasury-Bulletin-specific
tables / editions / cell values?** The lookup (`finance_terminology.py`) triggers
purely on `canonical_term`/`aliases`, so an entry with generic aliases but
edition-specific content will still fire on a new corpus and inject stale facts.

**Totals:** 🔴 3 overfit · 🟡 5 semi-overfit · 🟢 ~100 generic entries + 10 precedence rules + confusion_pairs.

---

## 🔴 Overfit (3)

Whole entry is built around one known question; aliases are generic, so on a
new (even "similar") corpus they will mis-fire and inject wrong specifics.
**Recommend: isolate behind a corpus/version gate, or strip hardcoded values.**

| id | Line | What's hardcoded |
|----|------|------------------|
| `international_finance.us_liabilities_owed_to_country` | L2497 | TB table-code routing CM-I-2/3/4, CM-III-2, CM-IV-2, IFS-2/3, with "2001 renumbering" era logic |
| `scope.department_total` | L2803 | Defense FY1955 = 35,532+548+0 = **36,080**, Total 64,570; editions 1956_08 / 1958_10 / 1968_01; the 1958_10 column-shift fix |
| `transformation.exchange_rate_source_precedence` | L3044 | `treasury_bulletin_2016_06` yen blank/nan parse, swap to `_2016_09`; FX parse-artifact fix |

---

## 🟡 Semi-overfit (5)

Core rule is generalizable, but the entry is anchored to a TB example, concept,
or hardcoded illustrative value. **Recommend: keep the rule, strip/gate the anchor.**

| id | Line | General rule (keep) | TB anchor (strip / gate) |
|----|------|---------------------|--------------------------|
| `government_finance.computed_interest_charge` | L1824 | (concept definition only) | "Treasury Bulletin term of art" (CICN) — keep only if new corpus is still Treasury Bulletins |
| `time_period.month_anchored_range_endpoint` | L1993 | Under-specified growth/CAGR endpoint inherits the named month; elapsed years = annualization N | OFS-2, 2013 editions, cells 5,147.6 / 5,573.8 / 5,145.1 / 5,571.5, `_2013_09` column-shift (L2042–2052) |
| `international_finance.tic_by_country_annual_position` | L2298 | By-country year value = printed year-end ("Calendar year X") figure; whole-year superlatives exclude regional/territory aggregates | TIC framing + example territories (no hardcoded values — lightest) |
| `time_period.reported_per_year_series` | L2356 | "reported" qualifier → read printed one-row-per-year annual figures, don't re-sum months | FFO-1 example, "Treasury Bulletin table" phrasing (L2388) |
| `transformation.inflation_target_base` | L2698 | CPI "for \<Period X\>" = target base period; convert each value by CPI_X / CPI_own (not a single divisor) | 1954_02 / 1941_01, sums 44,463 / 2,602, CPI 26.8 / 14.0, answers 39,482.03 / 156,197.76 (L2762–2770) |

---

## 🟢 General (corpus-agnostic) — keep as-is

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
