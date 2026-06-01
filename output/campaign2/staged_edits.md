# Staged Edits — apply ONLY after Stage-1 C completes

> Exact text for every edit in the integrated change set (R1-R8 + W1-W3).
> Apply in order; smoke test after; then run the validation plan.

## 1. agent/finance_terminology_dictionary.yaml

### 1a. NEW entry: Fisher Ideal / symmetric growth rate (W2, fixes UID0245 flipping)

```yaml
- id: growth_compounding.symmetric_growth_rate
  canonical_term: Fisher Ideal symmetric growth rate
  category: growth_compounding
  priority: high
  aliases:
  - Fisher Ideal growth rate
  - symmetric growth rate
  - midpoint growth rate
  - Fisher symmetric growth
  meaning: A growth rate between two endpoint values that treats both endpoints symmetrically.
    Several near-equivalent symmetric formulas exist (arithmetic-midpoint, log-change,
    geometric-mean denominator); they differ by amounts that can straddle the requested rounding
    precision, so the formula choice must be deterministic, never improvised per run.
  formulas:
    arithmetic_midpoint_form: (B - A) / ((A + B) / 2)   # equivalently 2*(B-A)/(A+B)
  rules:
  - Use the arithmetic-midpoint form for any named symmetric/composite growth-rate term ("Fisher
    Ideal symmetric growth rate", "symmetric growth rate", "midpoint growth rate") unless the
    question writes out a different complete formula.
  - Never substitute the geometric-mean-denominator form (B-A)/sqrt(A*B) or the log-change form
    ln(B/A) for a named symmetric growth rate; these are distinct statistics even though their
    values are close.
  do_not_confuse_with:
  - Fisher Ideal index (a price/quantity index formula combining Laspeyres and Paasche - not a
    two-endpoint growth rate)
  - log return / log change
  - simple percent change ((B-A)/A)
  validation_checks:
  - Confirm the denominator is the average of the two endpoints, not the first endpoint, not the
    geometric mean.
```

### 1b. NEW entry: z-score of an observation vs reference observations (R5b, fixes UID0202)

```yaml
- id: risk_statistics.z_score_vs_reference_set
  canonical_term: z-score relative to other observations
  category: risk_statistics
  priority: high
  aliases:
  - z-score of an observation
  - z score relative to
  - statistically unusual z-score
  meaning: Standardized distance of one observation from the mean of a reference set of other
    observations, in units of the reference set's standard deviation.
  formulas:
    z_score: (x_target - mean(reference_set)) / sample_std(reference_set)   # n-1 denominator
  rules:
  - When a question asks for the z-score of one observation relative to a set of OTHER
    observations and contains no sample/population modifier, use the SAMPLE (n-1) standard
    deviation of the reference set.
  - The bare-"standard deviation"-defaults-to-population rule governs only questions whose
    requested statistic IS a standard deviation or variance; never extrapolate that default to
    z-scores or other statistics that consume an SD internally.
  - The reference set is exactly the observations the question names as the comparison basis
    (e.g. "relative to the increases in July and August" = those two values only, not including
    the target observation).
  do_not_confuse_with:
  - z-score within a full sample that includes the target observation
  - t-statistic
  validation_checks:
  - State the reference set members, its mean, and whether n-1 or n was used (must be n-1 absent
    explicit population wording).
```

### 1c. AMEND entry risk_statistics.value_at_risk: add confidence-level quantile rule (R5a/8E, fixes UID0242)

Append to its `rules:` list:

```yaml
  - Parametric (variance-covariance) VaR - a stated confidence level, including parentheticals
    like "95% = 0.95" or "use 0.95 in formulas", is the argument to the inverse standard-normal
    quantile (z of about 1.645 at 95%, 2.326 at 99%); it is NEVER a literal multiplier on the
    portfolio standard deviation. Treat "use X in formulas" parentheticals as percent-to-decimal
    conversion instructions for the confidence level. Exception - if the question writes out its
    own complete formula (e.g. "VaR = mean - 1.645 * population standard deviation"), follow that
    formula verbatim.
  - For a two-asset "correlation-adjusted" portfolio with "equal-dollar (1:1) weights" - weights
    are 0.5 each, and portfolio variance includes the full cross-term
    2*w1*w2*rho*sigma1*sigma2.
```

Append to its `validation_checks:`:

```yaml
  - Confirm the confidence level entered the calculation through an inverse-normal quantile, not
    as a multiplier.
```

### 1d. NEW entry: TIC by-country calendar-year position (R4, fixes UID0006)

```yaml
- id: international_finance.tic_by_country_annual_position
  canonical_term: by-country claims or liabilities position in a calendar year
  category: international_finance
  priority: high
  aliases:
  - claims owed by a country in a calendar year
  - liabilities to a country in a calendar year
  - highest amount of claims by a country
  - country holdings in a calendar year
  meaning: For TIC by-country position/stock series (claims on foreigners, liabilities to
    foreigners, holdings - tables headed "Position at end of period"), the value attributed to a
    calendar year is the single annual figure the bulletin prints for that year - the
    "Calendar year X" column, which is the December 31 year-end position.
  rules:
  - Whole-year statistics on such series (highest/lowest by country, annual average, year-to-year
    change) are computed from these printed annual figures - one per country per year - never by
    taking the max/min/mean over intra-year monthly or quarterly observations.
  - Superlatives "by a country" range across country rows at that annual data point, excluding
    territory groupings (e.g. British West Indies, Caribbean banking centers, Netherlands
    Antilles), regional aggregates, "all other" rows, and totals.
  - Exception - when the question explicitly requests monthly, quarterly, or end-of-month
    observations within the year, use those observations as requested.
  do_not_confuse_with:
  - flow series (transactions/net purchases during a period - those aggregate over intra-year
    observations)
  validation_checks:
  - Confirm the value came from a "Calendar year X" / year-end column, not an intra-year quarterly
    observation, unless the question explicitly requested intra-year data.
  - Confirm excluded rows (territories, regions, totals) were not selected by a superlative.
```

### 1e. NEW entry: forecast-target clause (R6, fixes UID0198)

```yaml
- id: statistics.forecast_target_series
  canonical_term: forecast target series
  category: statistics
  priority: high
  aliases:
  - forecast the holdings of
  - use the fitted model to forecast
  - fit a model and forecast
  meaning: In forecasting questions, the series to assemble, fit, and forecast is the one named in
    the FORECAST-TARGET clause (the "use the model to forecast X" clause), because a fitted model
    can only forecast the series it was fit on.
  rules:
  - When the data-collection clause and the forecast-target clause name different series, the
    forecast-target clause is authoritative. Never dismiss an explicitly named security type or
    sub-series in the forecast clause as colloquial shorthand for a broader aggregate.
  - If genuinely uncertain which series is meant, compute both readings and report the
    forecast-target one.
  - Scope - this rule applies only to forecasting questions whose two clauses name different
    series. It is NOT a general "specific term beats broad term" rule for non-forecasting
    questions.
  - ARIMA-family fits where the question names no estimation method - use no constant/drift unless
    explicitly requested; compute the forecast with both the library state-space MLE default and a
    simple classical estimator (OLS/CSS regression of the differenced series on its own lag, no
    constant); if the rounded forecasts differ, report the simple-estimator value.
  do_not_confuse_with:
  - the data-collection clause's series (used to locate the table, not necessarily the modeled series)
  validation_checks:
  - Quote the forecast-target clause and confirm the modeled series matches it.
```

### 1f. AMEND entry value_unit.published_rate_precision: printed derived-value primacy (R3/8B, fixes UID0020)

Append to its `rules:` list:

```yaml
  - Printed derived-value primacy (within located bulletin tables) - when the located table
    prints, alongside the underlying level data, the derived quantity the question names as an
    input (e.g. a "Percentage increase" column next to the levels), AND the printed value agrees
    with a re-derivation from the levels up to the table's printed rounding, use the printed value
    exactly as printed for all downstream computation. A request for many decimal places in the
    final answer governs only the rounding of the final result - it is never a reason to re-derive
    inputs at higher precision than printed. The "keep self-computed percent changes at full
    precision" clause above applies only when no printed form of the derived quantity exists.
    If the printed value and re-derivation disagree by MORE than printed rounding, treat as a
    within-bulletin conflict (OCR check path), not as license to pick either.
```

## 2. agent/skills/system_prompt.md

### 2a. Vintage policy additions (R2 + 8C(i)/8D — within-edition amendments only)

In "Cross-edition consensus (OCR-artifact override, narrowly gated)", add a second trigger after
the existing bullet list:

```markdown
   The internal-contradiction criterion may be satisfied EITHER by the outlier edition's own
   to-date/annual total rows contradicting its own cell, OR by a companion table in the SAME
   edition that reprints the same data point with a different value (a true revision appears
   identically in all tables of the revising edition, so this can never fire on real revisions).
```

Add to the vintage policy as a new numbered item (after item 7):

```markdown
8. **Within-pinned-edition revised-basis rows.** When a question-pinned bulletin prints two rows
   for the same period — one on the original reporting basis and one footnoted as "final figures"
   or a new reporting basis — and another pinned source corroborates the final-figures value, use
   the final-figures row. (This also preserves definitional consistency when adjacent periods are
   printed only on the new basis.) This is within-edition adjudication; it never changes which
   EDITION is selected.

9. **Publisher-flagged revisions supersede unflagged first prints.** When a later printing of a
   needed cell carries an explicit revision flag ("r") or a "final figures for [period]" footnote,
   that flagged revised value supersedes the unflagged first print — an extension of the
   settled-value carve-out (4c) trigger to any series whose revision the publisher itself flags.
   Unflagged later printings still never supersede the first print (the 4a/4b default stands).
```

### 2b. Table-selection: verbatim-title rule (R1, fixes UID0051/UID0146)

Add to "Row/section selection by label match", new item before item 1:

```markdown
0. **Corpus-wide verbatim-title precedence.** Before committing to a source table, check (via
   subagent reports or a python_repl corpus search) whether the question's distinctive multi-word
   series-name phrase (3+ content words, e.g. a quoted column header or section title) appears
   verbatim or near-verbatim as a printed table title, section heading, or column header anywhere
   in the candidate corpus. If yes, that exactly-labeled table/column is the leading candidate:
   score competing tables by how completely their printed section heading + table title + column
   header account for the question's wording, and never adopt a differently-labeled but
   semantically similar series without explicitly flagging the label substitution. This precedence
   does NOT apply to short generic phrases ("interest-bearing debt", "amount outstanding", "total
   outstanding") that appear as headers in many sections. The standalone modifier "total
   outstanding" means the all-holders total-amount-outstanding column — never a held-by-a-subset
   column — unless the question names the holder subset.
```

### 2c. Clause-to-column binding (W3, fixes UID0201 flipping)

Add to "Row/section selection by label match" after the new item 0:

```markdown
0b. **Modifier-clause column binding.** When a question's qualifier/exclusion clause (e.g.
    "excluding those attributed to investments") matches a printed column label verbatim or
    near-verbatim (e.g. "Expenditures other than investments"), bind the clause to that printed
    column and use all other printed totals unchanged. Never construct adjusted operands by
    subtracting sub-components from printed totals when a matching printed column exists.
    Internal-consistency check: if the table prints its own net/balance/difference column, the
    chosen operand pair must reproduce it (within rounding).
```

### 2d. Web-data discipline (W1, fixes UID0244/UID0177 flipping) — new subsection after "Exchange-rate dispatch"

```markdown
### External-data precision and source discipline

Corpus values are extracted by code under grounding assertions (Phase 4/4.75). Externally sourced
numeric factors (exchange rates, deflators, index values) must meet an equivalent discipline:

1. **Source priority.** Resolve every external data need in this order: (a) the publishing
   statistical agency's machine-readable raw dataset (CSV/API download, full precision); (b) an
   official secondary distributor's machine-readable data; (c) display values from any source —
   only if (a) and (b) are unavailable, and flagged as display-precision in REASONING.

2. **Precision gate.** Before using a web-sourced conversion factor, check: (factor's rounding
   error) × (multiplicand) must be smaller than half the final answer's rounding unit. A
   3-decimal display value multiplying a value in the hundreds fails this gate (0.0005 × 500 =
   0.25 > half of 0.005). When the gate fails, escalate to a fuller-precision source before
   computing; if no such source exists, note the precision limit in REASONING.

3. **Deterministic regime conventions.** The pegged-regime par-value rule and literal-calendar-date
   rules (above) are mandatory checks, not optional heuristics: every exchange-rate task must
   record whether a fixed/pegged regime applied to the period before selecting a market quote.
```

### 2e. NOT_FOUND verification gate (R7, fixes UID0023) — amend "Corpus-first retrieval" item 2

Append to item 2:

```markdown
   Before accepting any subagent NOT_FOUND as evidence of corpus absence, verify the search
   actually covered the FULL candidate window mandated by the candidate-list rules (every monthly
   issue of the period and its forward window, not a sample); if it did not, re-dispatch with the
   missing editions before any external fallback. A corpus near-miss whose definitional scope is
   narrower than the question's (covers only a subset of the entities or flows the question names)
   does not confirm absence, and an external/web figure may be used only if its definitional scope
   matches the question's.
```

### 2f. Candidate arbitration step (R8A, the meta-pattern) — new Phase 4.6

Insert between Phase 4.5 and Phase 4.75:

```markdown
### Phase 4.6 — Candidate arbitration (mandatory when alternatives exist)

Whenever your work has surfaced more than one candidate value for the final answer — from a sanity
check, an alternative computation path, a competing interpretation, or conflicting sources — you
MUST run an explicit arbitration step before answering:

1. List every candidate value and the reading/source that produced it.
2. For each pair of competing candidates, name the specific rule (from this prompt or the
   terminology dictionary) that decides between them.
3. Record why each losing candidate was rejected.

Never silently discard a candidate that a sanity check produced. If no rule decides between two
candidates, the question is ambiguous: choose the candidate from the more directly-labeled printed
source (label-match parsimony) and note the ambiguity in REASONING.
```

## 3. agent/skills/web_protocol.md (W1 supplement)

Add to the web subagent protocol:

```markdown
## Numeric data precision requirements

When retrieving numeric conversion factors (exchange rates, deflators, index values):
1. Always prefer machine-readable raw data (CSV download, API endpoint) over values displayed on
   web pages — display values are often rounded to 3 or fewer decimals.
2. Report the retrieved value at FULL source precision, never rounded, along with the exact
   source dataset name and the precision the source provides.
3. If only a display-rounded value (3 or fewer significant decimals) is available, say so
   explicitly in the report — the orchestrator needs this to apply its precision gate.
```
