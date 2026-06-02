# Final Experiment Specification — OfficeQA Agent Hill-Climb

**Baseline:** 82/133 exact. **Unfixable (excluded from all targets):** UID0120 (scorer bug), UID0062, UID0175 (GT requires revised vintages incompatible with the dominant first-print evidence; accepted residual losses), UID0227 (no reliable general rule found).

**Evaluation rule for every experiment:** never judge by headline score (run noise is ±3pp / ~17 flippable questions). Track three categories per run: (a) target UIDs flipped wrong→right, (b) at-risk UIDs flipped right→wrong, (c) all other flips (noise). An experiment ships only if (a) − (b) is positive and (b) contains no systematic cluster (3+ breaks sharing one rule).

**Ordering (expected-gain / residual-risk after refinements):**
1. E2_conventions (~8 gain / ~1.5 risk)
2. E3_table_external (~7 gain / ~1.5 risk)
3. E1_vintage (~6 gain / ~2.5 risk; highest absolute gain of remaining; E4 depends on it)
4. E4_era_pdf (~1.5 gain / ~0.5 risk; most of its targets co-depend on E1)
5. E6_architecture (~1.5 incremental gain / ~1 risk; amplifies E2)

All rule text below is paste-ready and intentionally contains no question IDs, no specific years, and no question-specific values.

---

## EXPERIMENT 1 (run first): E2_conventions

All edits to `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/finance_terminology_dictionary.yaml` unless noted. New entries are appended to the `entries:` list; amendments replace the named keys of existing entries by `id`.

**Global implementation constraints for every new entry (from adversarial verification of the matcher in `agent/finance_terminology.py`):**
- The matcher does bidirectional word-boundary sub-phrase matching, so NEVER give an entry an alias whose head or tail word is a generic statistical token ("ratio", "index", "coefficient", "rate", "interest", "MAD", "decimal places", "annual rate", "per annum", "general fund", "trust fund").
- Add new behavior only as entries (word-boundary matched), never as new global precedence rules (plain substring matched), except where this spec explicitly amends an existing global rule.
- Acceptance check before shipping: run `lookup()` on the bare terms "ratio", "index", "coefficient", "MAD", "interest", "rate", "transfer", "annual rate" and assert none of the new entries surface.

### Edit E2.1 — New entry: expenditure transfer (G05) — fix_class: general_principle

```yaml
- id: government_finance.expenditure_transfer
  canonical_term: expenditure transfer
  category: government_finance
  priority: high
  aliases:
  - expenditure transfers
  - expenditure transfer to a trust fund
  - expenditure transfers to a trust account
  meaning: An intragovernmental payment recorded as a budget EXPENDITURE of the paying fund and
    a receipt of the receiving fund. In trust-fund tables this appears as the
    transfers-from-General-Fund column on the receipts side of the trust fund, or as a
    transfers-to-the-trust-fund column listed under Expenditures in budget
    receipts-and-expenditures tables. Earmarked tax collections appropriated to a fund are
    presented as deductions from budget receipts, not as budget expenditures, so appropriations
    are NOT expenditure transfers.
  rules:
  - If the QUESTION asks for expenditure transfers (or transfers from the General Fund) and the
    table shows both an appropriations column and a transfers column, use the transfers column.
  - If the question asks for appropriations, use the appropriations column.
  - If the question asks for total receipts or a balance, use the printed Total/Balance row and
    never substitute a single component column.
  do_not_confuse_with:
  - appropriations by Congress (a different column - pick the one the question names; this is a
    symmetric warning, not a preference for either column)
  validation_checks:
  - Quote the question phrase that names the requested column class (transfers vs appropriations
    vs total/balance) before selecting the column.
```

### Edit E2.2 — New entry: computed interest charge (G06) — fix_class: general_principle

```yaml
- id: government_finance.computed_interest_charge
  canonical_term: computed interest charge
  category: government_finance
  priority: high
  aliases:
  - computed annual interest charge
  - computed interest charged
  - computed interest rate on federal securities
  meaning: A Treasury Bulletin term of art for the "Computed Interest Charge and Computed
    Interest Rate" table in the federal-debt (debt-outstanding) section - the annualized interest
    that would accrue on interest-bearing securities outstanding at period end at their applicable
    rates. It is NOT the budget-outlay line for interest on the public debt in the
    fiscal-operations tables, and NOT actual interest paid.
  rules:
  - This entry applies ONLY when the question's own phrase contains the word "computed" adjacent
    to "interest". It must never be applied because a generic word ("interest", "charge", "rate",
    "outlays") matched.
  - When the question says computed interest, search for the Computed Interest Charge table in the
    debt-outstanding section; use its public-debt sub-column (excluding guaranteed securities)
    when the question scopes to public debt.
  - Conversely, when the question asks for interest outlays, interest spending, interest paid, or
    interest as a budget function, use the fiscal-operations outlay tables and do NOT use the
    Computed Interest Charge table.
  - Tie-breaker when two table interpretations remain plausible AND the question contains the
    term-of-art modifier - dispatch searches for BOTH and choose by section anchor, never by
    counting title-word matches. Budget/outlay/receipt/spending wording maps to fiscal-operations
    tables; outstanding/accrual/debt-stock wording maps to federal-debt tables.
  do_not_confuse_with:
  - interest on the public debt (budget outlay)
  - net interest outlays
  validation_checks:
  - Quote the question phrase containing "computed"; if "computed" does not modify "interest" in
    the question, this entry does not apply.
```

### Edit E2.3 — Amend entry `international_finance.liquidity_ratio` (G07) — fix_class: author_convention

Replace the `rules:` block of the existing entry with:

```yaml
  rules:
  - Use the numerator and denominator implied by the source table or question wording; do not
    infer a generic ratio when the question specifies components.
  - Scope - the derived-metric rules below apply ONLY when the question names a metric whose
    formula is not spelled out. If the question explicitly states the numerator and denominator
    ("X out of total Y"), or explicitly mandates an external source or transformation, follow
    those explicit instructions; they always win.
  - When the question asks for a ratio/metric NOT published in the bulletin AND names a specific
    table or section, construct the metric using ONLY columns from that named table. The absence
    of a candidate formula's required inputs from the named source may be used to reject that
    CANDIDATE formula when choosing among interpretations of an ambiguous named metric; it must
    NEVER be used to drop inputs, sources, or conversions the question itself requires
    (question-mandated external data always wins).
  - For a "liquidity ratio" scoped to a liabilities table - it means the within-table share, i.e.
    (sum of columns whose headers carry the liquid/marketable qualifier) / (the total row or
    column matching the holder category named in the question's "liabilities to [holder]"
    phrase). The denominator is NOT automatically the table grand total and NOT the qualifier's
    parent subtotal block; pick whichever total literally matches the named holder. This
    within-table reading overrides the textbook reserves-over-liabilities definition.
```

### Edit E2.4 — Amend entries `regression_correlation.intercept` and `regression_correlation.ordinary_least_squares_regression` (G08) — fix_class: author_convention

Append to the `rules:` of `intercept` (and add a `rules:` block with the same items to `ordinary_least_squares_regression`):

```yaml
  - Encoding precedence - an encoding instruction stated in the question itself (e.g. "treat the
    first year as 0", "use the year as a numeric/untransformed predictor", "use t = 1..N") ALWAYS
    overrides any default below.
  - Default ONLY when the question describes the regressor itself as an "index" (fiscal year
    index, time index, period index) AND specifies no base - encode the regressor as 1-based
    consecutive integers (first period = 1, ..., Nth = N) and do not use raw year numbers. This
    default never applies merely because the word "index" appears somewhere in the question or
    because the regression spans multiple years.
  - The slope and all forecasts are invariant to the index base; this rule governs only which
    intercept to report. When multiple encodings are computed as cross-checks and the question
    gives no explicit base for an index regressor, report the 1-based intercept. If the question
    specifies an encoding, report the intercept under the question's encoding.
  - When fitting on a 1-based index of N observations, the forecast index for the period
    immediately after the last observation is N + 1; verify the prediction index against the
    chosen encoding.
```

### Edit E2.5 — New entry: intermediate rounding cascade (G09) — fix_class: author_convention

```yaml
- id: operation.intermediate_rounding
  canonical_term: intermediate values rounded
  category: operation
  priority: high
  aliases:
  - intermediate values rounded to
  - round intermediate values
  - rounded before computing
  meaning: Handling of a question-specified instruction to round intermediate quantities to a
    stated precision before computing the final derived statistic.
  rules:
  - Trigger - this rule applies ONLY when the question text explicitly instructs rounding of
    intermediate values (e.g. "use the intermediate values rounded to <precision>" or "round ...
    before computing"). The cascade precision is the precision the question states FOR the
    intermediates, never the final-answer precision.
  - When triggered, apply the rounding cascade to EVERY intermediate quantity in the chain - the
    unit-converted inputs AND any derived statistics (quartiles, medians, means, sums) computed
    from them - using round-half-up, so the quantities entering the final operation are themselves
    at the stated precision.
  - When triggered but ambiguous about WHICH intermediates the instruction covers, compute the
    candidate readings and prefer the one where the stated rounding also binds on derived
    statistics (the strictest cascade among readings consistent with the explicit instruction).
  - DEFAULT (no explicit intermediate-rounding instruction in the question) - keep ALL
    intermediates (unit conversions, derived statistics, rates, deviations) at full precision and
    round exactly once, at the final answer. A final-answer precision instruction is never a
    license to round intermediates.
  validation_checks:
  - Quote the question sentence that instructs intermediate rounding; if no such sentence exists,
    confirm all intermediates were kept at full precision.
```

### Edit E2.6 — New entry: SAAR de-annualization (G10) — fix_class: author_convention

```yaml
- id: growth_compounding.saar_deannualization
  canonical_term: seasonally adjusted annual rate
  category: growth_compounding
  priority: high
  aliases:
  - SAAR
  - growth at a seasonally adjusted annual rate
  meaning: A growth observation that the SOURCE reports scaled to an annual rate. When averaging
    multiple such observations into a per-period statistic, each observation must first be
    de-annualized.
  rules:
  - Trigger ONLY when BOTH hold - the question asks for a mean/average of multiple
    period-over-period growth observations, AND the source series itself is labeled "at an annual
    rate", "seasonally adjusted annual rate", or "SAAR". Never trigger on bare "annual rate",
    "annualized", "per annum", or "growth rate" wording in the question alone.
  - When triggered, de-annualize each observation to its per-period equivalent
    ((1 + r/100)^(1/p) - 1, where p is the number of periods per year in the source's reporting
    frequency), compute the mean of the per-period growth factors, and report a per-period rate -
    UNLESS the question's requested output contains "annual", "annualized", or "per year", in
    which case the output must be annualized (question output wording always wins).
  - Carve-outs (never de-annualize) - yields, bond yields, discount rates, interest rates, and
    coupon rates are level quotes conventionally stated per annum and must be averaged as quoted
    (defer to the yield-is-not-return rule). CAGR / compound annual growth rate / continuously
    compounded annual growth rate computed by the agent from levels follows the question's own
    definition of the output unit.
  do_not_confuse_with:
  - yield or discount-rate levels quoted per annum
  - CAGR computed from levels
  validation_checks:
  - Quote the source label showing the series is reported at an annual rate before de-annualizing.
```

### Edit E2.7 — New entry: Gini coefficient (G11) — fix_class: author_convention

```yaml
- id: risk_statistics.gini_coefficient
  canonical_term: Gini coefficient
  category: risk_statistics
  priority: high
  aliases:
  - Gini index of inequality
  meaning: 'Inequality measure over n explicitly listed values, sample/unbiased form. The
    population form (n^2 denominator) yields (n-1)/n times the sample value (exactly half, for
    two values) and is not the intended reading for a Gini of explicitly listed values.'
  formulas:
    gini_sample: sum_i sum_j |x_i - x_j| / (2 * n * (n - 1) * mean(x))
    gini_two_values: abs(a - b) / (a + b)
  rules:
  - Use the n(n-1)-normalized (sample/unbiased) form for a Gini coefficient of explicitly listed
    values; for two values this reduces to |a-b|/(a+b).
  - This sample-form preference applies ONLY to the Gini coefficient. For standard deviation,
    variance, and mean absolute deviation, follow the question's own population/sample wording
    per the existing population-vs-sample rule.
  do_not_confuse_with:
  - population Gini (n^2 normalization / mean-absolute-difference derivation)
  validation_checks:
  - Confirm the denominator uses n*(n-1), not n^2.
```

Implementation constraint: never add "Gini ratio", "ratio", "index", "coefficient", or "MAD" as aliases; never implement as a global precedence rule or confusion pair.

### Edit E2.8 — New entry: published rate precision (G12) — fix_class: author_convention

```yaml
- id: value_unit.published_rate_precision
  canonical_term: official published inflation rate
  category: value_unit
  priority: high
  aliases:
  - official year-over-year inflation rate
  - official 12-month percent change
  - published inflation rate as the multiplier
  meaning: When a question instructs applying a named, published RATE or PERCENT CHANGE from an
    external statistical agency as the multiplier, use the rate at the precision the issuing
    agency officially publishes (consumer-price percent changes are published rounded to one
    decimal place), not an unrounded ratio recomputed from raw index values.
  rules:
  - 'Trigger ONLY when the question explicitly names a published RATE or PERCENT CHANGE as the
    adjustment instrument (e.g. "the official year-over-year inflation rate", "the 12-month
    percent change"). Procedure: derive the percent change from index values, round it to the
    agency-published precision, then apply that rounded rate.'
  - 'DO NOT apply when the question instructs adjustment "using the CPI / CPI-U index", "in
    constant/real dollars of a stated period", or index rebasing: in those cases use the raw
    index ratio at full precision and never round the implied rate. Index-ratio deflation is a
    different operation from applying a published rate.'
  - 'Tie-breaker: the published-precision result wins ONLY when the question names a rate as the
    instrument. When the question names the index, the full-precision index-ratio result is the
    answer and the rounded-rate variant is not a valid cross-check.'
  do_not_confuse_with:
  - CPI index-ratio deflation (full-precision ratio of index values)
  validation_checks:
  - Quote the question phrase naming the adjustment instrument (a rate vs an index) before
    choosing precision handling.
```

### Edit E2.9 — New entry: month-anchored range endpoints (G13) — fix_class: author_convention

```yaml
- id: time_period.month_anchored_range_endpoint
  canonical_term: month-anchored growth span
  category: time_period
  priority: high
  aliases:
  - growth from a named month to a year-only endpoint
  meaning: Date-range convention for growth/CAGR spans whose start is anchored to an explicit
    named calendar month and whose end is given as a bare year.
  rules:
  - 'Trigger ONLY when ALL hold: the start is anchored to an explicit named calendar month; the
    end is given as a bare year with no month and no "end of year" qualifier; and the computation
    is annualized (per-year divisor) or compared/ratioed against an annual series over those same
    years.'
  - When triggered, interpret the endpoint as the SAME month in the ending year, so the period
    spans a whole number of years. End-of-calendar-year is only a secondary cross-check.
  - 'Internal-consistency tie-breaker: prefer the endpoint reading whose elapsed-year count is an
    integer equal to the divisor used in the annualization. A fractional-year span divided by an
    integer year count is inconsistent and must be flagged.'
  - Robustness checks on growth computations must vary the ENDPOINT ROW selection (which table
    date is start/end), not only the elapsed-time divisor - but ONLY when an endpoint is
    under-specified (year-only). When the question explicitly names month and year for both
    endpoints, endpoint-row variation may confirm arithmetic but must never override the
    question-stated dates.
  validation_checks:
  - Confirm the elapsed-year count used in annualization matches the chosen endpoint months.
```

### Edit E2.10 — New entry: percent difference (G14) — fix_class: author_convention

```yaml
- id: operation.percent_difference
  canonical_term: percent difference
  category: operation
  priority: high
  aliases:
  - percentage difference
  - absolute percent difference
  - absolute percentage difference
  meaning: Difference between two quantities expressed in percent terms. The default form is
    directional (divide by the reference value); a symmetric mean-denominator form applies only
    under a strict three-part gate.
  formulas:
    directional_default: abs(a - b) / reference * 100
    symmetric_gated: abs(a - b) / ((a + b) / 2) * 100
  rules:
  - 'Default: when the question designates a direction or reference ("from X to Y", "relative
    to", "compared to", or increase/decrease/growth wording), divide by that reference value (the
    earlier period or the stated base).'
  - 'Symmetric form ONLY when ALL THREE hold: (a) the question''s literal term is "percent
    difference" or "percentage difference" (NOT "relative difference", NOT "percent change");
    (b) the two quantities are joined by the literal word "between ... and ..."; (c) there is no
    directional cue anywhere in the question (no from/to, relative to, compared to,
    increase/decrease/growth/change wording).'
  - 'Sign tie-breaker: if the question implies a signed answer (asks which is lower/higher, or a
    value can be negative), use the directional formula - the symmetric definition is inherently
    unsigned.'
  do_not_confuse_with:
  - percent change (always directional, divides by the earlier/base value)
  - relative difference (keeps its existing directional formula)
  - absolute difference (subtraction in original units)
  validation_checks:
  - Quote the question phrase joining the two quantities; apply the symmetric form only if all
    three gate conditions hold.
```

Companion edit to `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/skills/system_prompt.md`: do NOT modify the existing "relative difference → earlier period = denominator" rule (Phase 4.5 Check 2, lines 238–240). Append one sentence after line 240:

```markdown
Exception: the terminology dictionary's symmetric percent-difference entry takes precedence over
this earlier-period-denominator default only when all three of its gate conditions hold (literal
term "percent difference"/"percentage difference", quantities joined by "between ... and ...",
and no directional cue anywhere in the question).
```

### Edit E2.11 — Amend variance/std-dev entries and global rule (G15) — fix_class: author_convention

(a) In the global precedence rule `population_std_uses_n_sample_std_uses_n_minus_1` (line 85): add `variance` and `standard deviation` to `when_any_present`, and replace `action:` with:

```yaml
  action: Use denominator n for population; n - 1 for sample. Bare "variance" / "standard
    deviation" with no modifier defaults to the POPULATION formula (n). The (n - 1) sample formula
    applies only when "sample" directly modifies the statistic itself ("sample variance", "sample
    standard deviation"). When "sample" modifies a data subset ("the sample months/years X to Y",
    "sample period"), it describes which observations to include and does NOT change the
    estimator.
  validation_checks:
  - Quote every occurrence of "sample" in the question; if ANY directly modifies the statistic,
    use n - 1; otherwise use n.
  - This rule never overrides a distinct named statistic with its own formula (realized variance,
    mean/median absolute deviation, covariance terms inside correlations).
```

(b) In `risk_statistics.variance` (line 1154), replace the `rules:` block with:

```yaml
  rules:
  - Bare "variance" defaults to the population formula (divide by n).
  - Lexical statistic-modifier precedence - if the literal phrase "sample variance" appears
    anywhere in the question, use n - 1; a statistic-modifying "sample" always wins over a
    data-subset "sample" elsewhere in the same question. Only when "sample"/"population" never
    directly precedes "variance" anywhere in the question does the population default apply.
  - Named-statistic carve-out - this default governs only the n vs (n - 1) denominator for the
    plain dispersion-of-observations statistic. It never overrides a distinct named statistic
    with its own formula (e.g. realized variance = sum of squared log returns with no
    denominator). If "variance" is part of a longer named term with its own dictionary entry,
    that entry's formula takes precedence and no denominator is added or changed.
```

(c) Apply the same three rules (substituting "standard deviation") as a `rules:` block on `risk_statistics.standard_deviation` (line 1108).

### Edit E2.12 — New entry: model in native units (G16, harmful → heavily scoped) — fix_class: author_convention

```yaml
- id: transformation.model_native_units
  canonical_term: forecast a series reported in another currency
  category: transformation
  priority: medium
  aliases:
  - forecast converted to another currency
  - smoothed value converted to another currency
  meaning: Ordering convention for running a statistical model on a series published in one
    currency/unit when the answer is requested in a different currency/unit.
  rules:
  - 'Apply model-in-native-units-then-convert-once ONLY when BOTH hold: (a) the statistical
    operation''s output is unit-preserving - a forecast, smoothed value, moving average, or trend
    level that is itself an amount/price to be reported in the target currency; AND (b) the
    conversion is a currency exchange rate. Then run the model on the as-published native series
    and convert only the final outputs (the forecast and any actual/comparison value) using a
    single conversion rate at the forecast/comparison date.'
  - 'Exclusions - never apply to: dimensionless statistics (correlation, R-squared, elasticity,
    coefficient of variation, ratios), where a question''s per-period conversion instruction can
    only refer to the inputs and must be honored as written; and inflation/CPI adjustment to
    constant dollars of a stated base period, where per-period deflation is the substance of the
    requested computation and must be applied per observation as the question directs.'
  - 'Verification: compute both orderings; if they diverge, prefer the ordering the question
    explicitly specifies. Only when the question is genuinely ambiguous about ordering AND the
    output is unit-preserving, prefer model-native-then-convert-once.'
  validation_checks:
  - Classify the output (unit-preserving amount vs dimensionless statistic) before choosing the
    ordering.
```

### Edit E2.13 — Two new entries: implied-instrument metrics + unrounded reporting (G17) — fix_class: general_principle

```yaml
- id: fixed_income.implied_instrument_metric
  canonical_term: implied yield from instrument prices
  category: fixed_income
  priority: medium
  aliases:
  - treat document values as instrument prices
  - implied duration
  - implied rate from two prices
  meaning: Conventions for questions that explicitly frame document values as instrument/security
    prices and ask for an implied quantity (implied yield, implied duration, implied rate).
  rules:
  - Scale invariance - an implied quantity derived from exactly two observations of the same
    instrument must be invariant to the units/scale of the observations. Reject any candidate
    formula whose answer changes if both observations are multiplied by a constant; only ratios
    or differences of the observations may enter. This applies ONLY to implied-instrument-quantity
    questions. Ordinary differences, question-specified non-linear transforms (log, power,
    Box-Cox) of document values, and statistics over document values are exempt - when the
    question pins the units, compute in those units even if the result is scale-dependent.
  - Domain validity - Macaulay duration is a weighted-average time and can never be negative; for
    a zero-coupon position it equals remaining time to maturity. A negative implied DURATION
    means the model closure is wrong - re-derive, never rationalize. This never-negative
    constraint applies ONLY to weighted-average-time quantities. Yield-derived statistics (growth
    rates, returns, spreads, VaR, expected shortfall) CAN legitimately be negative and must never
    be sign-flipped or re-derived merely for being negative.
  - For two prices one period apart at constant continuously compounded yield, the scale-invariant
    implied duration is the log price change divided by the implied per-period yield (= the
    elapsed period).
  validation_checks:
  - Confirm the question frames document values as instrument prices before applying these rules.

- id: operation.unrounded_reporting
  canonical_term: keep this value unrounded
  category: operation
  priority: medium
  aliases:
  - keep unrounded
  - without rounding
  - do not round
  meaning: Reporting convention when the question explicitly says a value must remain unrounded
    but reported to N decimal places.
  rules:
  - '"Keep this value unrounded, reported to N decimal places" (an explicit unrounded/no-rounding
    qualifier combined with a decimal-place count) means truncate to N decimals, not round.'
  - If a question asks to report/express a value to N decimal places WITHOUT an explicit
    unrounded/no-rounding qualifier, use standard rounding (the default).
  validation_checks:
  - Quote the question phrase containing the unrounded/no-rounding qualifier before truncating.
```

Implementation constraint: never put "decimal places", "reported to N decimal places", bare "implied", or bare "treat" in canonical terms or aliases.

### Edit E2.14 — New entry: public debt subject to limitation (G18) — fix_class: general_principle

```yaml
- id: government_finance.public_debt_subject_to_limitation
  canonical_term: public debt subject to statutory debt limitation
  category: government_finance
  priority: high
  aliases:
  - public debt subject to the limitation
  - public debt under the statutory debt limitation
  - public debt subject to the statutory limit
  meaning: 'Question-phrase-to-row mapping for statutory debt limitation tables. "Public debt"
    and "guaranteed securities" are distinct security classes in these tables; the bottom-line
    grand total is their sum. A question asking for public debt subject to / under the statutory
    debt limitation means the public-debt-only line, never the grand total.'
  rules:
  - 'Forward rule: when the question phrase names "public debt" as the quantity subject to the
    limitation, use the "Total public debt" row (subject-to-limitation column) of the
    application-of-limitation table - never the grand-total row that also includes guaranteed
    securities. Prefer the application-table "Total public debt" row over the status-table
    act-authorization row when both exist (they can differ slightly); use the act-authorization
    row only when the question explicitly names that act.'
  - 'Literal-row-match guard: this remapping applies ONLY when the question names "public debt"
    as the quantity. For any other security-class phrase ("total interest-bearing securities
    subject to the limitation", "total marketable securities subject to the limitation", etc.),
    match the literal row label in the table - those rows live inside the public-debt section and
    already exclude guaranteed securities; do NOT add guaranteed securities to them and do NOT
    remap them to the grand total.'
  - 'Reverse direction: use the grand-total line only when the question explicitly asks for the
    total amount of securities outstanding subject to limitation, or for public debt AND
    guaranteed securities together. Never construct that sum for other phrasings.'
  do_not_confuse_with:
  - total securities outstanding subject to statutory debt limitation (grand total including
    guaranteed securities)
  validation_checks:
  - Quote the question's quantity phrase and the chosen row label; flag if the row label includes
    a security class the question did not name.
```

### E2 — Targets, risks, expectations

- **Target UIDs (13 + 1 prevention):** UID0059, UID0084, UID0036, UID0100, UID0102, UID0201, UID0214, UID0219, UID0220, UID0150, UID0240, UID0226 (jointly with E3.G20), UID0110 (formula half; data half needs E3). Prevention-only: UID0175 (stays wrong; G15 prevents future errors).
- **At-risk UIDs (watch in eval):** UID0004, UID0005, UID0013, UID0015, UID0022, UID0031, UID0053, UID0069, UID0086, UID0094, UID0113, UID0114, UID0117, UID0118, UID0136, UID0173, UID0174, UID0182, UID0195, UID0196, UID0203, UID0205, UID0207, UID0212, UID0213, UID0221, UID0222, UID0224, UID0243, UID0244, UID0245. Highest-priority watches: UID0094, UID0113, UID0117, UID0174, UID0196, UID0203, UID0205, UID0213, UID0221.
- **fix_class:** author_convention (E2.3, E2.4, E2.5, E2.6, E2.7, E2.8, E2.9, E2.10, E2.11, E2.12); general_principle (E2.1, E2.2, E2.13, E2.14).
- **Expected gain:** +7 to +10 UIDs. **Confidence: high** — every fix reproduces GT exactly from data the agent already retrieved; refinements gate each rule on explicit question wording so leakage onto correct questions requires violating a stated trigger condition.

---

## EXPERIMENT 2: E3_table_external

### Edit E3.1 — `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/skills/search_protocol.md`: new section "Candidate table enumeration" (G19, part 4 rescoped) — fix_class: general_principle

Add after the "## What to return" section:

```markdown
## Candidate table enumeration (mandatory)

1. Never stop at the first table that reports a requested aggregate. Enumerate EVERY table and
   section in the candidate bulletin(s) whose title, section heading, or row/column labels name
   that aggregate or overlap the question's entity phrase (including small or discontinued
   series), and report each candidate's section heading, table title, exact row/column label,
   and value verbatim.

2. When a question's measure name contains a structural qualifier ("by issues", "by holder",
   "by maturity class", "by denomination"), the value must come from a table whose actual title
   contains that qualifier. Never report a summary-table total as "equivalent" — same-named
   totals in different tables can differ in coverage.

3. Detailed breakdown tables (ownership surveys, issue-level listings) are published with a
   2-3 month lag relative to summary tables. Extend the search window 2-3 editions past the data
   month even after a summary-table match is found.

4. When two tables WITHIN THE SAME BULLETIN report the same aggregate for the same reporting date
   and their values disagree (even by one rounding unit), prefer the dedicated single-date
   snapshot table whose heading names that exact reporting date over a table where that date is
   merely one row; report both values and the conflict to the orchestrator. Disagreement between
   bulletins published at different times is a revision/vintage question, not a table-identity
   question — it remains governed by the orchestrator's vintage policy. This tie-breaker never
   overrides an explicit instruction in the question about which bulletin, vintage, or table to
   use.
```

### Edit E3.2 — `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/skills/system_prompt.md`: new subsection under Phase 3 (G20 refined) — fix_class: general_principle

Insert after Phase 3 (after line 199):

```markdown
### Row/section selection by label match

Before deciding which line items form a requested quantity, check whether the question's wording
matches (verbatim or near-verbatim, ignoring hyphenation, word order, and filler words like
"holdings") a row label, column header, section heading, or printed subtotal/Total row in the
located table. Apply this precedence order:

1. **Explicit aggregation instructions in the question always win.** If the question prescribes
   how to aggregate (e.g. "using only the reported values for the individual months/items",
   "sum of the individual ..."), follow that instruction. Printed subtotal/Total rows may then be
   used only as a cross-check (flag any discrepancy larger than rounding), never as a substitute
   value.

2. **Parsimony scoring decides between competing candidates.** Score each candidate reading
   (single labeled row/section vs compositional sum of separately labeled items) by how completely
   the candidate's section heading + table title + row/column label account for the question's
   words, counting unmatched leftovers in BOTH directions (extra qualifiers in the label that the
   question never mentions, and question words the label never covers). Choose the candidate with
   the fewest unmatched entity nouns. In particular, if the question explicitly names two or more
   entities/series joined by "and" and each named entity has its own labeled row or printed
   subtotal, sum exactly those subtotals — a broader table title, section heading, or grand-Total
   row must never override explicitly named entities.

3. **Subtotal vs grand total.** When a table contains both a subtotal row whose label matches the
   question's noun phrase and a grand-total row whose label adds components the question did not
   name, select the subtotal.

4. **Entity-noun flag (re-verification prompt, not a rejection rule).** Flag a chosen row whose
   label contains entity nouns absent from the question ONLY when some other label in the same
   table accounts for the question's words with fewer leftovers. If no verbatim or near-verbatim
   label exists anywhere in the table (the question uses descriptive language requiring synonym
   mapping), do not flag.

5. Fall back to compositional English parsing (summing separately labeled items joined by "and")
   when no single label matches. When both readings are computable, compute both and choose by
   parsimony (rule 2).
```

### Edit E3.3 — system_prompt.md: new subsection "Printed-figure grounding" (G21, harmful → demoted to tie-breaker) — fix_class: author_convention

Insert immediately after the E3.2 block:

```markdown
### Printed-figure grounding (tie-breakers — never override question wording)

1. Prefer a printed Total row over re-summing rows ONLY when both refer to exactly the same scope
   (same series, same period definition, same table) AND the question does not explicitly
   instruct summing the individual components/months. If the question says "sum the reported
   monthly values" or "using only the individual monthly values", sum them even when a printed
   aggregate differs by a rounding artifact.

2. Calendar/fiscal basis: honor the question's calendar/fiscal wording whenever the bulletin
   prints the sub-period (e.g. monthly) data needed to construct the requested basis. Fall back
   to printed year-labeled totals on the published basis ONLY when the requested basis cannot be
   constructed from printed sub-period figures at all. For ratios, the numerator and denominator
   must be on the same basis — and that basis is the one the question names whenever it is
   constructible.

3. "As reported" narrative figures: when a question contains an explicit "as reported in [named
   publication]" phrase AND names the unit of expression, take each input verbatim from the part
   of the document that prints it in that unit (typically narrative text), even if its precision
   is coarser than the requested rounding — a "rounded to the nearest X" instruction is output
   formatting, never a license to substitute a higher-precision re-derivation from a different
   table. All inputs pinned by the same parallel phrasing must come from the same representation
   type. Ordinary unit conversion of a printed table value (e.g. expressing a millions figure in
   billions) does NOT count as manufacturing a value, and this rule never applies when all inputs
   are available from a single table family in consistent units.
```

### Edit E3.4 — system_prompt.md: new subsection "Resolving ambiguous column identity" (G22 refined) — fix_class: general_principle

Insert after the E3.3 block:

```markdown
### Resolving ambiguous column identity

When a parsed table has mangled multi-level headers and column identity is disputed (e.g.
subagents return conflicting column orderings):

1. Never OVERRIDE a column mapping that is supported by in-document evidence using a magnitude
   recalled from memory or outside world knowledge. When document evidence and a recalled
   magnitude conflict, the document always wins.

2. Recalled magnitudes are admissible ONLY as (a) corroboration of a mapping already supported by
   document evidence, or (b) a red flag that triggers further document verification — never as
   the sole basis for choosing between conflicting mappings, and never to overturn a
   document-supported one.

3. In-document evidence types, in priority order (non-exhaustive):
   - companion summary tables in the same section sharing the column structure;
   - rows whose allocation is logically forced (a row that by definition belongs entirely to one
     holder/category pins that category's column) — applies to holder/category breakdown columns
     only;
   - the constraint that breakdown columns sum to the printed row total — applies to
     holder/category breakdown columns only;
   - cross-checks against other tables in the same bulletin reporting the same aggregate (a
     mapping implying a holder owns more than that holder's published total holdings is wrong);
   - re-reading the original PDF page (crop of the table header region);
   - cross-checking the same series in adjacent bulletins or companion period-summary rows where
     headers parse unambiguously (e.g. monthly values averaging to a printed annual figure).
```

### Edit E3.5 — `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/skills/web_protocol.md`: new section "Vintage rule for external series" (G23, harmful → scoped) — fix_class: author_convention

Add after "## Strategy for common sources":

```markdown
## Vintage rule for external series

Live API values from statistical providers carry only the latest revision. Handle vintages by
series type:

1. **Revision-prone national-accounts aggregates ONLY** (GDP, GNP, national income,
   balance-of-payments levels and growth rates): when a question requires such a series for
   historical periods, fetch the live values AND an archived/real-time vintage of the same series
   (real-time vintage databases, archived editions of official outlook publications,
   contemporaneous official releases), preferring vintages contemporaneous with the period or
   with the source bulletins. Never instruct yourself, or accept an instruction, to "use the most
   recent revision available". Report BOTH vintages with provenance. The orchestrator computes
   the answer under each and prefers the archived/contemporaneous-vintage result when the two
   genuinely disagree after conversion to a common basis (a real data revision, not a rebasing
   artifact).

2. **Never-revised statistical index series (carve-out):** for fixed price indexes (CPI and
   similar) and historical exchange rates, the current official series as published today is the
   sole authoritative version; historical "vintages" differ only by index-base rebasing and
   rounding. For any inflation-adjustment or deflation computation, use the current official
   rebased index, never an older-base contemporaneous publication.

3. When the question explicitly names a reference source, an index base period, or a vintage,
   that specification overrides any vintage preference.

4. When the bulletin's own narrative/charts report contemporaneous values of the external
   statistic AND the requested metric is the one the bulletin itself prints, those bulletin
   values are the correct vintage and take precedence over any web series.
```

### Edit E3.6 — web_protocol.md: new section "Exchange-rate retrieval conventions" (G24 refined) — fix_class: author_convention

```markdown
## Exchange-rate retrieval conventions

1. **Literal calendar dates.** When a question asks for an exchange rate "on"/"from" a specific
   calendar date that falls on a weekend or holiday, retrieve a quote published FOR that literal
   calendar date (retail FX history aggregators that cover every calendar day) rather than
   silently substituting the nearest prior business day from business-day-only central-bank
   series.

2. **Pegged regimes — only when constructing an average yourself.** When the question asks the
   agent to CONSTRUCT an average from monthly/periodic rates (e.g. "mean of monthly rates over
   the period") AND the conversion period falls inside a fixed/pegged exchange-rate regime for
   that specific currency, each month's official rate is the par/peg value, so the mean equals
   the par. Before substituting par: verify the SPECIFIC currency was actually pegged during
   every month of the period (several currencies floated during nominally pegged eras); never
   apply par to a floating-regime currency; for a period spanning a par change, use the correct
   par for each sub-period. When the question instead references a PUBLISHED average-rate
   statistic (e.g. "the [official] annual average exchange rate in year X"), retrieve and use the
   published series value as-is, even if it sits slightly off par.

3. **Rounding-boundary check.** When a retrieved rate must be rounded to coarse precision and the
   unrounded value lies within ~0.5-1% of a rounding boundary, retrieve the rate from at least
   two independent sources and prefer the source type the question itself names (literal-date
   aggregator for "on <date>" questions; the published-average series for "annual/monthly
   average" questions). Fall back to the official-convention source only when the question gives
   no source/convention cue.
```

### Edit E3.7 — system_prompt.md: new planning rule "Corpus-first retrieval" (G25 refined) — fix_class: general_principle

Insert in Phase 1b (after the keyword extraction rule, ~line 166):

```markdown
### Corpus-first retrieval for the target metric

1. Never conclude that the question's TARGET metric (the quantity the question asks to be
   reported) is absent from the bulletin corpus based on prior knowledge of what the bulletins
   publish. Bulletins contain macroeconomic-analysis narrative sections that report
   contemporaneous values of statistics from other agencies (labor productivity, employment,
   prices, output growth).

2. A web-only dispatch for the target metric is allowed ONLY if a corpus search for that metric
   (or a bulletin notice that the series was discontinued / never published) has already been
   performed in this session. Otherwise, always dispatch at least one corpus search for the
   metric's keywords in the bulletins published immediately after each requested period before
   falling back to external web data.

3. "Found in corpus" means the narrative/table value matches the exact metric definition — same
   statistic, same series/tier, same reference period, and a precise figure rather than an
   approximation ("around X"). A near-miss narrative value still counts as confirming absence,
   and web fallback proceeds normally.

4. This is a search-ordering rule only, not a source-priority or vintage rule. Auxiliary
   conversion series (price deflators, exchange rates, unit converters) used only to transform
   bulletin figures are exempt — for those, use the standard modern published series unless the
   question names a specific source, base, or vintage.
```

### Edit E3.8 — system_prompt.md: new planning/verification rule "Degeneracy and data pairing" (G26 refined) — fix_class: general_principle

Insert near the corpus-first rule:

```markdown
### Degeneracy and data-pairing checks

1. **Degeneracy check (retrieval trigger).** If the chosen interpretation causes the
   document-sourced value(s) to cancel EXACTLY/algebraically out of the final expression (so the
   answer depends only on external data such as exchange rates, deflators, or population), treat
   that as strong evidence of misinterpretation. The remedy is a RETRIEVAL action — re-derive the
   reading and fetch the missing period editions of the data point — never a change to the
   arithmetic of a conversion the question explicitly specifies. Two retrieved values merely
   nearly cancelling numerically is NOT a trigger.

2. **Pairing rule (retrieval rule).** When a question compares period X to period Y for a
   recurring bulletin data point (a survey or table published on the same calendar date each
   period), each period label selects that period's edition of the data point to RETRIEVE. Never
   manufacture multiple periods' data by applying different periods' external factors to a single
   retrieved edition. If the plan retrieves fewer document editions than there are distinct
   period labels in the question, that is the misinterpretation signal.

3. **Conversion carve-out.** This rule does not restrict unit or basis conversion. When the
   question asks to express retrieved values in a named target period's constant dollars or
   currency ("in period-Y dollars", "constant period-Y dollars", "using period-Y's rate"),
   multiplying a retrieved value by factor_target / factor_own — or applying the single named
   factor to all retrieved values — is the standard, correct operation, not a violation. Explicit
   factor-basis wording in the question always overrides the pairing default; pairing is only the
   default when the question says "for the corresponding/respective periods" without naming a
   single basis.
```

### E3 — Targets, risks, expectations

- **Target UIDs (13):** UID0130, UID0233, UID0122, UID0147, UID0204, UID0149, UID0223, UID0065, UID0110 (jointly with E2.G10), UID0172, UID0177, UID0183; contributes to UID0226 (with E2.E2.14) and UID0216 (with E1). Excluded as unfixable: UID0227.
- **At-risk UIDs:** UID0058, UID0093, UID0133, UID0182, UID0205, UID0083 (E3.1); UID0169, UID0003, UID0004, UID0005, UID0017 (E3.2/E3.3); UID0001, UID0073, UID0077 (E3.3); UID0027, UID0028, UID0029, UID0019 (E3.4); UID0196, UID0221, UID0213, UID0173, UID0243, UID0244 (E3.5); UID0203 (E3.6); UID0114 (E3.7). Highest-priority watches: UID0001, UID0003/0004/0005 (correlated cluster), UID0027/0028/0029 (correlated cluster), UID0077, UID0169, UID0196, UID0203, UID0205.
- **fix_class:** general_principle (E3.1, E3.2, E3.4, E3.7, E3.8); author_convention (E3.3, E3.5, E3.6).
- **Expected gain:** +6 to +9 UIDs. **Confidence: medium-high** — for the table-identity fixes the predicted and GT values coexist in the same bulletins (vintage-independent); the external-data fixes are scoped to exclude every CPI-deflation question that the unscoped versions would have broken.

---

## EXPERIMENT 3: E1_vintage

### Edit E1.1 — `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/skills/system_prompt.md`: replace the Revision policy (lines 61-94) (G01 + refinement) — fix_class: author_convention

Remove lines 61-73 (the "### Revision policy" block: "use the value from the most recently published bulletin (later issue = more authoritative revision)" and the "Prefer the most recently published bulletin that contains all the needed months in a single table (revised values are more accurate)" clause). KEEP lines 75-94 (the numerical-correction vs structural-reclassification block) and nest it as rule 2 below. Replace with:

```markdown
### Vintage policy (which edition's value to use)

When the same metric appears in multiple bulletins with different values, choose the vintage by
this precedence order (highest first):

1. **Pinned source.** If the question names a specific document or date, use that exact
   bulletin's printed values verbatim, even if other issues show different figures.

2. **Classification-scheme match.** [Keep the existing "Critical distinction — numerical
   correction vs. structural reclassification" block here, unchanged.] In addition: a question
   qualifier describing a reporting or classification STRUCTURE restricts the valid editions to
   those whose printed classification scheme (verified via table footnotes and headings) matches
   the qualifier — regardless of publication date. Within that valid set, apply rules 3-4.

3. **Question-level vintage wording.** If the question explicitly asks for revised / final /
   latest figures, or says "most recently published" / "use the latest table", use the latest
   revision (within the valid edition set). If it says "as originally reported" / "as first
   published", use the first print.

4. **Default — per-period first print, with a preliminary-flag convergence carve-out.** When a
   question asks for a value attributed to a specific period (month, quarter, fiscal year, survey
   date) and rules 1-3 do not apply:

   a. If the first print of that period's value is NOT flagged preliminary by the bulletin, use
      the value exactly as printed in the EARLIEST bulletin whose tables cover that complete
      period (the contemporaneous first-print edition). Do not adopt a revision that first
      appears in an edition published after that period's first print. Later editions may be used
      only to confirm a value or to detect parse errors.

   b. If the first print IS explicitly flagged preliminary (e.g. a "p" marker) AND subsequent
      editions revise it and then converge to a stable value (the same revised figure repeated
      across two or more consecutive later editions), use that stabilized revised value — the
      bulletin itself is signaling that the first print was not the period's settled figure. This
      pattern is characteristic of externally-reported survey data (capital-movement,
      liabilities/claims-by-country, and market-position series).

5. **Multi-period spans assembled across editions.** When a multi-period span is not available in
   any single bulletin, assemble it by taking each period's value under rule 4 from that period's
   own first-print bulletin (or its converged value under 4b). Never reconstruct a period's value
   by differencing cumulative figures across editions when an as-printed figure exists.

6. **Summing individual monthly values.** Sum the individual monthly rows, not an annual summary
   row, sourcing each month under rule 4. Fall back to a single later bulletin containing all
   months only when some month's own bulletin does not report that month at all.
```

Companion consistency edits in the same file:
- Phase 3 (lines 197-198): change "choose the most recent or explicitly revised source" to "choose the source dictated by the Vintage policy".
- Important Rules (lines 282-283): change "check for later revised figures unless the question pins a specific document" to "check every edition in the candidate window and apply the Vintage policy; never assume a later figure is automatically more authoritative".

### Edit E1.2 — system_prompt.md: append after the Vintage policy (G02 + refinement) — fix_class: general_principle

```markdown
### Printed-total reconciliation and cross-edition consensus (detectors with conservative repair)

1. **Printed-total reconciliation (detector).** When a computation uses component values (e.g.
   monthly figures) from a table that also prints an aggregate total of those components, sum the
   components and compare to the printed total.
   - Gap within ~1 unit per component: treat as rounding. When the question asks for a sum of the
     individually reported values, report the component sum unchanged; the printed total is a
     cross-check, never a substitute answer.
   - Gap exceeding ~1 unit per component: an OCR/parse error exists in a specific cell. Repair a
     component cell ONLY if the corrected value is independently confirmed by another edition or
     table that reprints the same row, or by reading the original PDF scan of that cell. Never
     repair purely by arithmetic back-out from the printed total, and never report the printed
     total in place of the requested component sum.

2. **Cross-edition consensus (OCR-artifact override, narrowly gated).** When the same data point
   appears in multiple editions and exactly one edition shows a different value, treat the
   singleton as an OCR artifact (and use the multi-edition consensus value) ONLY when ALL hold:
   - the difference is a single-digit substitution or dropped digit (digit-string edit distance
     of 1);
   - the outlier edition's own to-date / annual total rows contradict its own cell;
   - the outlier value carries no revision marker ("r") and no footnote indicating a coverage or
     definitional change (documented revisions are not OCR noise);
   - the question does not pin that edition and does not ask for the latest bulletin/table.
   Tie-break by internal consistency of the SAME edition (cell vs its own printed totals), never
   by counting how many editions reprint a value.
```

### Edit E1.3 — `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/skills/search_protocol.md`: replace the "Revision rule" section (lines 57-75) and amend Rules (G03, harmful → fully replaced by refinement) — fix_class: general_principle

Replace lines 57-75 with:

```markdown
## Search-window and vintage-reporting rules

1. **Standard window first, unbounded fallback for missing data.** Search every file in the
   candidate list you were given, even after finding a match — do not stop at the first hit. If
   the requested series/cell is NOT found within the standard window, treat absence as
   inconclusive: continue sweeping forward through the corpus until the series reappears or the
   corpus ends. The unbounded sweep is the recovery path for missing data, never the default for
   found data.

2. **Classification-scheme matching.** A question qualifier describing a reporting or
   classification STRUCTURE selects both the row/column to read AND the set of valid editions:
   valid editions are those whose printed classification scheme (verified via table footnotes and
   headings) matches the qualifier — regardless of publication date. Editions (earlier or later)
   that print a same-labeled row under a different scheme are not valid sources for that
   question. Never convert a structural qualifier into a publication-date cutoff.

3. **Report all vintages.** Whenever first-print and later-edition values for the same cell
   differ, report ALL versions, with edition provenance and any "p" (preliminary) / "r" (revised)
   flags and relevant footnotes. Vintage selection is the orchestrator's job under the
   orchestrator's vintage policy — never the subagent's. Never recommend one vintage as "more
   accurate".
```

Also in the "## Rules" section (line 80-81): change "report ALL of them with their publication dates so the orchestrator can identify the most recent revision" to "report ALL of them with their publication dates and p/r flags so the orchestrator can apply its vintage policy".

Also amend system_prompt.md "What to do if the data is not in the expected window" item 1 (lines 54-55): change "try issues up to 2–3 years after the data period" to "widen progressively; if still absent, continue sweeping forward through the whole corpus until the series reappears or the corpus ends — absence inside a window is not evidence that no other vintage exists".

### Edit E1.4 — system_prompt.md: append rule 7 to the Vintage policy (G04 + refinement) — fix_class: author_convention

```markdown
7. **Long multi-period spans of republished historical series (block tiling).** Applies ONLY when
   ALL of the following hold:
   - the question itself does not name the bulletins or edition months and does not require each
     period's own/contemporaneous bulletin (explicit question sourcing always wins);
   - the series is a republished historical series — a table that reprints prior-period values in
     a rolling history window (annual fiscal/calendar aggregates) — and NOT a point-in-time
     snapshot table (maturity schedules, debt-limit status, balances "as of" a date), for which
     per-period contemporaneous sourcing is required and mixing editions is correct;
   - no single bulletin publishes a long-history table covering the entire requested span (have
     search subagents check this first; if one exists, use that single bulletin and skip tiling).

   When all conditions hold: tile the span into non-overlapping blocks equal to the table's
   history window, anchored so the final block ends at the last requested period, and source each
   entire block from ONE bulletin — the same calendar-month edition for every block, taken from
   the year immediately following that block's last data year. Prefer the earliest uniform
   edition month at which every block appears as final (non-estimate) data — typically the
   mid-year edition. Avoid mixing per-period vintages across editions within one assembled
   series. If a prescribed block edition lacks the needed periods or reports the series under a
   different definition/reporting basis than the other blocks, instead choose editions whose
   series definition is consistent across the whole span (typically later bulletins' revised
   history tables). For regression/extrapolation tasks, input-vintage consistency dominates
   point-wise accuracy.
```

### Edit E1.5 — Agent code dispatch templates (G01 propagation) — fix_class: author_convention

In the agent code that builds subagent task descriptions (search-task templates in `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/run.py` or its dispatch helpers): remove all "prefer revised figures" / "most recent revision wins" wording. Replace with: "Report every edition's value for the requested cell with provenance and p/r flags. Do not select or recommend a vintage."

### E1 — Targets, risks, expectations

- **Target UIDs (10):** UID0018, UID0101, UID0124, UID0155, UID0179 (E1.1 alone); UID0007 (E1.1 + E1.2 + E4); UID0193 (E1.1 + E4); UID0216 (E1.1 + E3.3); UID0065 (E1.1 + E3.5/E3.7); UID0140 (E1.4). Accepted residual losses: UID0062, UID0175.
- **At-risk UIDs:** UID0093, UID0058, UID0133 (protected by the 4b convergence carve-out — these are preliminary-flagged survey series that converge; verify the carve-out fires), UID0012, UID0083, UID0003, UID0004, UID0005, UID0073, UID0001, UID0077 (protected by E3.2/E3.3 explicit-aggregation precedence), UID0025, UID0205 (protected by scheme-match and question-wording precedence), UID0057, UID0117, UID0203, UID0103 (protected by E1.4's snapshot-table and question-sourcing exclusions).
- **fix_class:** author_convention (E1.1, E1.4, E1.5); general_principle (E1.2, E1.3).
- **Expected gain:** +5 to +7 UIDs net (gross +6 to +8, minus 0-2 residual breaks if the convergence carve-out under-fires). **Confidence: medium** — the first-print evidence is strong (13 of 16 vintage diagnoses), but this is the single highest-blast-radius change in the system; the at-risk list must be checked question-by-question in the eval run.

---

## EXPERIMENT 4: E4_era_pdf

(Run together with or after E1 — two of its three targets also require E1's vintage fix.)

### Edit E4.1 — system_prompt.md: new section "Chart feature counting protocol" (G27 refined) — fix_class: general_principle

```markdown
### Chart feature counting protocol

Scope: questions whose ANSWER IS A COUNT of repeated visual features on a plotted chart (how many
peaks, troughs, crossings, bars, intersections). Excluded: questions that read values or printed
labels off a chart, locate a single feature (e.g. which period a crossing occurs), or count
text/digits in tables — for those, high-DPI crop reading of printed labels remains the primary
method.

Anti-confabulation rules (unconditional and primary):
- Every claimed feature must point to specific image evidence (coordinates or a crop showing it).
- Never tally a typed-in feature list that was not derived from the image.
- A claimed feature list with suspiciously regular periodicity (one feature every N units for
  many consecutive units) is a confabulation red flag that forces a recount.
- Never increase a count during verification without pointing to specific image evidence for each
  added feature.

Counting procedure:
1. Render the chart region at high DPI to a file.
2. If the plotted series can actually be isolated (distinct colors, or a single plotted series):
   in the Python REPL, load the image, isolate each series by color masking, build a per-column
   trace, and count features algorithmically with peak detection using a minimum prominence and a
   minimum horizontal separation equal to one data-sampling interval of the underlying series.
3. Cross-check with one independent per-segment visual count from crops.
4. Disagreement resolution: the pixel-analysis count wins ONLY if the pipeline self-validates
   (axis ticks recovered, each traced series covers most of the x-range, count stable across two
   prominence/separation settings). Otherwise — including when series differ only by line style
   on grayscale scans, or when the chart prints data labels — the evidence-pointed visual count
   from crops is authoritative.
```

### Edit E4.2 — system_prompt.md: new section "PDF verification of disputed cells" (G28 refined) — fix_class: general_principle

Place adjacent to the existing PDF policy block (after line 277), keeping the existing PDF visual budget in force:

```markdown
### PDF verification of disputed cells (anomaly-gated repair step)

The parsed text corpus contains digit-level OCR errors. PDF verification is a REPAIR step, not a
blanket mandate.

Triggers (any one):
- a printed-total reconciliation fails by more than rounding tolerance (more than ~1 unit per
  component);
- two editions print materially different digits for the same cell;
- parsed text contains illegible or implausible characters in a load-bearing cell.

The mere fact that a value exists in only one edition is NOT by itself a trigger.

Procedure:
1. Verify only the specific disputed cell(s), never every load-bearing cell.
2. Read disputed digits via a high-zoom crop of the cell region (find page, render, crop); never
   rely on a full-page render for digit reading.
3. Override the parsed value ONLY when the scan digits are unambiguously legible AND the override
   passes an independent consistency check (the row/column then re-adds to the printed total, or
   matches another edition's printed value). If the scan read is uncertain or no independent
   check confirms it, keep the parsed-text value (text-first tie-breaker preserved).
4. The existing per-question PDF render/crop budget stays in force; if the budget is exhausted,
   proceed with the best text value and note the ambiguity.
```

### E4 — Targets, risks, expectations

- **Target UIDs (3):** UID0030 (E4.1; residual GT subjectivity of ±1-2 means improvement, not guaranteed exact match); UID0193, UID0007 (E4.2 jointly with E1.1/E1.2).
- **At-risk UIDs:** UID0031, UID0037, UID0035 (E4.1 — protected by the scope exclusion for label-reading and single-feature-location questions); UID0057, UID0083, UID0190, UID0168, UID0044 (E4.2 — protected by the anomaly gate and the existing PDF budget).
- **fix_class:** general_principle (both edits).
- **Expected gain:** +1 to +2.5 UIDs (UID0193/UID0007 conditional on E1 also shipping). **Confidence: low-medium** — UID0030 has GT subjectivity; the other two depend on a clean PDF read of a single cell.

---

## EXPERIMENT 5: E6_architecture

### Edit E6.1 — Agent code + system_prompt.md Phase 4.5 (G29 refined: split into quote-and-justify + gated alternatives) — fix_class: general_principle

**(a) Agent code** (`/root/src/databricks-grounded-reasoning-cup/agent_design/agent/run.py` and the `write_plan` tool schema):
- Add an `alternative_readings` field to the `write_plan` semantic-plan schema: "for every recognized ambiguity in the question, list each plausible alternative reading and the formula it implies; an empty list asserts the question has no recognized ambiguity."
- At Phase 4.5, programmatically inject the literal `semantic_plan.formula` string and the `alternative_readings` list into the verification context (so verification cannot rely on paraphrase or recall).

**(b) Replace Check 0 of Phase 4.5 in system_prompt.md (lines 210-219) with:**

```markdown
**Check 0 — Semantic Plan Compliance (quote and justify)**
The verification context includes the literal `semantic_plan.formula` string. Paste it next to
the formula actually executed in `python_repl` and classify the relationship:
- EQUIVALENT — the same mathematical operation (variable renaming and algebraic rearrangement
  allowed); or
- DEVIATION — a different operation, denominator, encoding, or input set.

Verification by paraphrase or recall of the plan is forbidden — quote both strings.

A DEVIATION is permitted ONLY with an explicit data-grounded justification: the planned
column/table/series does not exist as planned, or units/structure discovered during retrieval
differ from what the plan assumed. A deviation with no stated justification forces a recompute
with the plan formula. Never auto-prefer the plan formula on mere textual mismatch — prefer
whichever formula is consistent with the terminology dictionary AND the data actually found, and
state which one that is.

**Check 0b — Enumerated alternative readings**
For each entry in the plan's `alternative_readings`:
- If an applicable dictionary precedence rule resolves the ambiguity and the chosen reading
  complies with it: cite the rule and name (do not compute) the rejected alternative.
- Otherwise (no applicable rule, or the chosen reading contradicts a rule): COMPUTE each
  enumerated alternative in `python_repl`, present the candidate answers side by side, and select
  by dictionary precedence rules and printed-figure grounding, with these constraints: a computed
  alternative matching a `forbidden_interpretations` item can never be selected, and
  printed-figure/table-label grounding may justify a value but never override a dictionary rule
  about which reading of the question to use.
- A robustness check that only varies nuisance parameters of the already-chosen reading does NOT
  satisfy this requirement.
```

### E6 — Targets, risks, expectations

- **Target UIDs (6, all shared with E2/E3):** UID0102, UID0122, UID0147, UID0150, UID0201, UID0219. E6 is an enforcement layer: it makes the E2 dictionary rules actually bind at computation time (the sharpest documented failure was a plan containing the correct formula that the computation silently overrode and verification rubber-stamped).
- **At-risk UIDs:** UID0225, UID0069, UID0113, UID0017, UID0058, UID0148, UID0205 — all bistable questions currently correct because a precedence rule picked one reading without a full hearing; the "cite the rule, do not compute" gate exists specifically to protect them. Watch UID0225 and UID0017 most closely (no dictionary rule resolves their ambiguity).
- **fix_class:** general_principle.
- **Expected gain:** +1 to +2 UIDs incremental over E2 alone (it converts E2's "should fix" into "does fix" for silent-override failures). **Confidence: medium.** Run E6 only after E2 has shipped — without the new dictionary entries, Check 0b has no precedence rules to cite and degenerates into the risky side-by-side coin flip the verifier warned about.

---

## Cross-experiment notes

1. **Combined expected gain if all five ship and at-risk breaks are contained:** +18 to +26 unique UIDs (34 unique targets across experiments; overlaps: UID0226 E2+E3, UID0216/UID0065 E1+E3, UID0110 E2+E3, UID0007/UID0193 E1+E4, all E6 targets in E2).
2. **Conflict guards already encoded:** E3.1 rule 4 explicitly defers cross-bulletin disagreements to E1's vintage policy; E1's rule 2 (scheme match) sits above its rule 3 (question vintage wording) per the G03 verification; E2's percent-difference entry defers to the untouched system-prompt directional default unless its three-part gate holds; E3.5's CPI carve-out and E3.7's auxiliary-series exemption protect the same set of CPI-deflation questions from two different directions.
3. **Run protocol per experiment:** smoke test (2 questions) after each file edit; then one full run; score with `enrich_results.py` comparing against `/root/src/databricks-grounded-reasoning-cup/agent_design/output/fresh_run_results.jsonl`; attribute every flip to target / at-risk / noise before deciding to keep, refine, or revert. Experiments are independent at the file level except E6→E2 (hard dependency) and E4→E1 (gain dependency); revert decisions can be made per experiment.