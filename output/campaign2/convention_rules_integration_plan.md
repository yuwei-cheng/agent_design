# Convention Rules Integration Plan (from easy-mining failure analysis)

> Derived from `mining_failure_analysis.json` — 11 failures diagnosed, 8 patterns confirmed by
> adversarial verification (20-agent workflow, 2.07M tokens).
> **DO NOT INTEGRATE until Stage-1 C runs complete** (prompt edits mid-sequence would invalidate
> the identical-config consistency measurement).

## Headline findings

1. **All 11 failures are agent-fixable** (0 GT errors among them).
2. **Meta-pattern: in 6 of 11 failures the agent computed the GT value as a candidate and rejected it.**
   The bottleneck is candidate arbitration, not capability — consistent with campaign-1's conclusion.
3. **2 of 11 would have been prevented by the PTC port** (would_ptc_fix_it=true: UID0020, UID0051-class
   transcription paths).
4. The adversarial pass **killed the dangerous vintage-policy flip** (would have broken 13+ Pro
   first-print questions) and kept only within-edition amendments.

## Rules to integrate (final adversarially-revised text)

### R1 — Verbatim-title/header table selection [→ system_prompt.md, "Row/section selection" area]
Fixes: UID0051, UID0146 | Risk: medium | Anti-overfit gate: only multi-word distinctive phrases (3+ content words)

Corpus-wide lexical search for the question's distinctive multi-word series-name phrases before
committing to a source table. Exactly-labeled tables are the leading candidate (table-level parsimony
scoring). Never adopt a differently-labeled but semantically similar series without flagging when an
exactly-labeled candidate exists. NOT applicable to short generic phrases. "Total outstanding" = the
all-holders column unless the question names a holder subset. Survey/detail sections lag 2-3 editions.

### R2 — Within-edition vintage amendments (NOT a vintage-policy change) [→ system_prompt.md, vintage policy]
Fixes: UID0185, UID0106 | UID0092 accepted as residual loss | Risk: was high, now low (gated to within-edition)

(a) **Consensus-gate amendment**: cross-edition consensus OCR override may also be triggered by a
companion table in the SAME edition reprinting the same data point with a different value (e.g. a
debt-summary table vs an ownership-summary table). All other gates stay (digit-edit distance 1, no
revision marker, question doesn't pin the edition).
(b) **Within-pinned-edition revised-basis row rule**: when a question-pinned bulletin prints two rows
for the same period — one original-basis, one footnoted "final figures"/new reporting basis — and
another pinned source corroborates the final-figures value, use the final-figures row.

### R3 — Printed derived-value primacy [→ system_prompt.md, "Printed-figure grounding" tie-breakers]
Fixes: UID0020 | Risk: medium | Gate: printed value must agree with re-derivation up to printed rounding

When the located table prints the derived quantity the question names alongside the levels it derives
from, AND printed value ≈ re-derivation (within printed rounding), use the printed value as-is for all
downstream computation. Requested output precision governs ONLY the final result — never a license to
re-derive inputs at higher precision. Takes precedence over the "keep self-computed percent changes at
full precision" dictionary clause (which now applies only when no printed form exists). If printed and
re-derived disagree by MORE than rounding → within-bulletin conflict path (OCR check), not this rule.

### R4 — Annual-figure semantics for by-country position/stock series [→ finance_terminology_dictionary.yaml]
Fixes: UID0006 | Risk: medium | Gate: TIC by-country position tables only; explicit intra-year requests exempt

For TIC by-country position/stock series (claims/liabilities/holdings, "Position at end of period"
tables), a calendar-year value = the printed "Calendar year X" column (Dec 31 year-end position).
Whole-year statistics (max/avg/change) computed from those printed annual figures, never intra-year
quarterly/monthly observations. Superlatives "by a country" range across country rows, excluding
territory groupings and regional/"all other"/total aggregates. Exception: explicit requests for
monthly/quarterly observations.

### R5 — Quantile-statistics confidence-level convention + z-score sample SD [→ finance_terminology_dictionary.yaml]
Fixes: UID0242, UID0202 | Risk: medium | Gate: only quantile-based risk metrics; spelled-out formulas always win

(a) Parametric VaR: stated confidence level (incl. "95% = 0.95 (use 0.95 in formulas)") is the argument
to the inverse-normal quantile (z≈1.645 at 95%), never a literal multiplier on sigma. "Use X in formulas"
parentheticals = percent-to-decimal conversion instructions. Equal-dollar 1:1 weights = 0.5/0.5.
"Correlation-adjusted" = include the full cross-term. Exception: a spelled-out complete formula wins.
(b) z-score of one observation vs a reference set, no sample/population modifier → SAMPLE (n-1) SD.
The bare-"standard deviation"-defaults-to-population rule governs only bare SD/variance requests, never
z-scores.

### R6 — Forecast-target clause defines the modeled series [→ finance_terminology_dictionary.yaml]
Fixes: UID0198 | Risk: medium | Gate: forecasting questions where two clauses name different series

The forecast-target clause is authoritative (a model can only forecast the series it was fit on). Never
dismiss an explicitly named security type in the forecast clause as shorthand for a broader aggregate;
if uncertain, compute both and report the forecast-target one. ARIMA with no estimation method named:
no constant/drift; compute both library-MLE and simple classical estimator (OLS/CSS on differenced
series); if they differ after rounding, report the simple-estimator value.

### R7 — NOT_FOUND verification gate + external scope-match guard [→ system_prompt.md, corpus-first retrieval]
Fixes: UID0023 | Risk: medium | Mostly enforcement of existing rules

(a) Before accepting a subagent NOT_FOUND: verify the search covered the FULL candidate window mandated
by the candidate-list rule (every monthly issue, not a sample); if not, re-dispatch with missing editions
before external fallback.
(b) A corpus near-miss with narrower definitional scope than the question does NOT confirm absence;
external/web figures usable only if their definitional scope matches the question's.

### R8 — Candidate arbitration step (the meta-pattern process fix) [→ system_prompt.md, new Phase 4.6]
Targets: 6 of 11 failures had GT-in-hand-but-rejected | Risk: low (process only)

Whenever a sanity check, alternative computation, or competing interpretation yields a different value
than the primary path, run an explicit arbitration step before answering: list every candidate value,
the rule used to choose, and why each losing candidate was rejected. (The arbitration step doesn't
change which rule wins — it forces the rules R1-R7 + campaign-1 rules to be consciously applied instead
of ad-hoc tie-breaking.)

## Rules from the flipper variance diagnosis — merge with the above

> The diagnosis confirmed PTC eliminated document-extraction variance: all 4 residual flippers
> extract IDENTICAL corpus values across runs. Residual variance = web data + formula conventions.
> Synthesis recommendation: **fix_first** before any full run.

### W1 — Web-sourced reference data discipline [→ system_prompt.md + web_protocol.md]
Fixes: UID0244, UID0177 flipping | Risk: low | The external-data analogue of Phase 4.75

(a) **Source-priority pinning**: every external data need resolves to a canonical source order
(publishing statistical agency's machine-readable raw data > secondary distributors' display values).
(b) **Precision gate**: a web-sourced conversion factor must come from a machine-readable raw download
(CSV/API), and (factor's rounding error) × (multiplicand) must be < half the final rounding unit.
A 3-decimal display value multiplying a 100s-magnitude number fails the gate → escalate to raw source.
(c) Regime conventions (pegged-rate par values) applied deterministically, not stochastically.

### W2 — Symmetric growth-rate metric definitions [→ finance_terminology_dictionary.yaml]
Fixes: UID0245 flipping | Risk: low | Merges with R5

New dictionary entry: "Fisher Ideal symmetric growth rate" and similar symmetric/composite growth terms
→ arithmetic-midpoint form: g = 2(B−A)/(A+B) = (B−A)/((A+B)/2). Note in entry: near-equivalent symmetric
formulas (midpoint, log-change, geometric-mean denominator) differ exactly at requested rounding
precision, so the convention must be deterministic. Dictionary-miss default for symmetric growth terms:
arithmetic-midpoint form.

### W3 — Clause-to-column binding rule [→ system_prompt.md, row/section selection]
Fixes: UID0201 flipping | Risk: low | Extends R1/label-match parsimony

When a question's modifier/exclusion clause matches a printed column label verbatim or near-verbatim,
bind the clause to that printed column; never construct adjusted operands by subtracting sub-components
from printed totals when a matching printed column exists. Internal-consistency assertion: if the table
prints its own net/difference column, the chosen operand pair must reproduce it.

## Validation plan (after integration)

1. **Smoke test** (~$11): UID0001 + UID0003 — confirm no regression in basic flow.
2. **Targeted easy-failure re-run** (~$37): the 11 failed easy UIDs with new rules. Baseline already
   exists (mining run = same questions, pre-rule prompts). Success: ≥6/11 fixed (the rules nominally
   fix 10/11; UID0092 accepted as loss).
3. **Pro control subset** (~$40): splits.json `controls.all` + the first-print-dependent UIDs — must
   not break. Success: 0 systematic breaks (≤1 flip = noise).
4. Only if 2+3 pass → the rules ship; full-run validation happens together with the PTC full run
   (one combined full run measures both changes vs campaign-1 baseline; attribution comes from the
   subset tests, not the full run).

## What was explicitly REJECTED by adversarial review (do not resurrect)

- Blanket settled-value/latest-vintage preference (contradicts 13+ Pro first-print questions)
- Later-pinned-bulletin precedence as a general rule
- Fiscal-year block reading of vintage policy
- "When question says 'estimated', look for narrative estimates" (wrong for 11 of 12 corpus matches)
- Blanket corpus-wide search before NOT_FOUND (cost-prohibitive; gap is enforcement not rule text)
- Chart-summary-table authoring heuristic (charts list only "selected countries")
