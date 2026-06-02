# ITERATION-2 REFINEMENT SPEC — OfficeQA Agent

All line numbers refer to current file state at the time of writing. Edits are grouped by root cause; each is verbatim-applicable. No question IDs, years, or GT values appear in any rule text.

Files touched:
- `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/skills/system_prompt.md` (SP)
- `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/skills/search_protocol.md` (SEARCH)
- `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/skills/web_protocol.md` (WEB)
- `/root/src/databricks-grounded-reasoning-cup/agent_design/agent/finance_terminology_dictionary.yaml` (DICT)

---

## 1. BREAK REPAIRS (highest priority)

### EDIT B1 — Unified rewrite of vintage-policy Rule 4c: "settled-value carve-out for externally-reported survey data"
**Repairs breaks: UID0058, UID0093, UID0133. Also fixes still-wrong: UID0036, UID0065; partially repairs UID0172, UID0193.**
**fix_class: author_convention**

All three breaks plus four still-wrongs share one root cause: Rule 4c's gate is simultaneously too strict (requires an explicit "p" flag — fails on silently-revised survey data; requires a literal 2-edition repetition inside the standard window — fails when revisions drift past the window edge, when the period rolls out of the table after one revised print, or when the table is discontinued) and too loose (fires on narrative prose hedging and on permanent table-level "Preliminary figures" headlines). One rewrite fixes all seven.

**File: SP, lines 119–124.**

CURRENT:
```
   c. **Preliminary-flag carve-out.** If a first print under (a) or (b) IS explicitly flagged
      preliminary (e.g. a "p" marker) AND subsequent editions revise it and then converge to a
      stable value (the same revised figure repeated across two or more consecutive later
      editions), use that stabilized revised value — the bulletin itself is signaling that the
      figure was not settled. This pattern is characteristic of externally-reported survey data
      (capital-movement, liabilities/claims-by-country, and market-position series).
```

REPLACEMENT:
```
   c. **Settled-value carve-out for externally-reported survey data.** This carve-out applies ONLY
      to externally-reported survey series — data the bulletin collects from outside reporters
      rather than from Treasury's own ledgers: capital-movement / TIC series,
      liabilities/claims-by-country series, and market-position / foreign-currency-position
      reports filed by market participants — printed in the bulletin's own DATA TABLES. It never
      applies to budget, receipts, outlays, debt, debt-limit, or interest-rate ledger data, and
      never to statistics the bulletin republishes from other agencies in narrative/commentary
      sections.

      **Trigger** — for a series in this class, the carve-out fires when EITHER:
      (i) the first print carries a value-level or column-level preliminary marker (a "p" suffix
          or footnote flag on the specific cell or column); OR
      (ii) later editions are observed to revise the first print, even with no preliminary marker
          (silent revision is routine in this class).

      **What does NOT count as a preliminary marker:**
      - narrative or prose hedging ("results are preliminary", "could be revised", "reflect
        statistical complications") about statistics republished from other agencies — for those,
        rules 4a/4b stand unmodified;
      - a table-level "Preliminary figures" headline that EVERY edition printing the series
        carries — a permanent property of the table, not a settlement signal; rules 4a/4b stand
        unmodified.

      **When the carve-out fires, use the SETTLED value**, determined by tracking the period's
      printed value forward edition-by-edition until settlement — extending PAST the standard
      candidate window if needed (the window bounds where to search for data, never how far to
      follow a preliminary or revised figure to settlement; non-convergence at the window edge is
      not evidence of non-convergence):
      - **Settled** = the value the LATEST editions still reprinting the period agree on (the
        longest unbroken run of consecutive identical printings, never revised again afterward).
        A figure that repeats across two editions but is subsequently revised again is a local
        plateau, not settlement.
      - If the period STOPS being printed (it ages out of the table's columns or the table is
        discontinued from the Bulletin), the figure in the LAST edition that prints the period is
        the settled value — including when only a single revised printing exists.
      - A retroactive restatement of the period printed by the publisher in the same table family
        (including reporting-scope or coverage changes applied retroactively to that period) is
        part of the revision history; never use the structural-reclassification rule to exclude
        it. The publisher's last printing of a period is its final characterization of that
        period's value, and using it keeps multi-period comparisons on a consistent reporting
        basis.
      - If later editions never revise the first print, or revisions never settle while the series
        is still being republished, keep the first print.

      **Operational requirement:** for any series in this survey class, search subagents must
      sweep the full forward window (and beyond it, if the value is still changing at the window
      edge) for revisions of each target cell BEFORE the orchestrator commits to a first-print
      value. An unflagged survey-data first print that later editions silently revise away from is
      treated the same as a "p"-flagged one.
```

**Win-safety:** None of the 15 wins invoked 4c affirmatively (three explicitly noted it did NOT apply because no "p" flag existed and no revision occurred — under the rewrite, trigger (i) still fails for them and trigger (ii) fails because no revision was observed). The class gate excludes all budget/debt/receipts wins. The pinned-vintage win is governed by Rule 1, which has higher precedence and is untouched. The reserve-assets win is official Treasury position data (not in class) and was never revised (trigger (ii) cannot fire).

---

### EDIT B2 — Same-quantity-at-two-precisions tie-breaker
**Repairs break: UID0028.**
**fix_class: author_convention (table selection by label parsimony, never by precision)**

**Edit B2a — File: SP.** Insert a new rule 4 at the end of the "Printed-figure grounding (tie-breakers — never override question wording)" section, immediately after the rule-3 paragraph ending `...this rule never applies when all inputs are available from a single table family in consistent units.` and before `### Resolving ambiguous column identity`:

INSERT:
```
4. Same quantity at two printed precisions: when two tables print the same quantity for the same
   period and entity, and the values agree up to the coarser table's printed rounding (one is a
   rounded representation of the other — not a revision, not a coverage/definitional difference),
   select the table whose title + row/column labels best account for the question's wording
   (label-match parsimony applied at the table level), and report that table's printed figure
   scaled by its stated unit. A competing table's finer decimal precision is never by itself a
   reason to prefer it. Output-format instructions ("enter the full number", "in dollars") govern
   how to scale and format the selected printed figure, never which table to select from. This
   tie-breaker is gated on the values AGREEING up to rounding — genuine disagreements remain
   governed by the vintage policy and the within-bulletin conflict rules.
```

**Edit B2b — File: SEARCH.** In "Search-window and vintage-reporting rules" rule 3 ("Report all vintages"), append after `Never recommend one vintage as "more accurate".`:

INSERT (same paragraph):
```
 Likewise, never recommend or favor a candidate table because its printed precision is finer
   (e.g. "useful if higher precision is desired") — precision is not a selection criterion; report
   precision differences neutrally and let the orchestrator's tie-breakers decide.
```

**Win-safety:** Purely additive; fires only when two tables agree up to rounding, which never occurred in any winning trace. Candidate-table enumeration (which supports the structural-qualifier handling) is untouched — subagents still surface every candidate; they just stop editorializing about precision.

---

### EDIT B3 — FX retrieval-grounding gate (retrieved beats recalled)
**Repairs break: UID0203.**
**fix_class: general_principle**

**Edit B3a — File: WEB.** Add a new item 4 at the end of "## Exchange-rate retrieval conventions" (after the rounding-boundary-check paragraph ending `...only when the question gives no source/convention cue.`, before `## Search strategy`):

INSERT:
```
4. **Retrieval-grounding gate.** A candidate rate counts as "the published series value" ONLY if
   it was actually fetched in this session from a source page or document (URL + excerpt). When
   two candidate rates differ only in decimal precision (one is a rounding of the other) and the
   higher-precision candidate was never actually fetched — it is recalled from model memory or
   asserted by another agent without retrieval evidence — use the actually-retrieved value at the
   precision its source displays. A from-memory recollection of an official series is never
   grounds to override a retrieved published value.
```

**Edit B3b — File: WEB.** In "## Vintage rule for external series" item 2, append after `...use the current official rebased index, never an older-base contemporaneous publication.`:

INSERT (same paragraph):
```
 For exchange rates, "the current official series as published today" means a value actually
   retrieved in this session (see the Retrieval-grounding gate under Exchange-rate retrieval
   conventions); this carve-out never licenses substituting a recalled-from-memory figure for a
   retrieved one.
```

**Win-safety:** Adds an evidence requirement only; weakens no preference ordering. Pegged-par substitution is a regime constant, not a precision refinement of a retrieved value, so the gate's "differ only in decimal precision" trigger never matches it. No FX/external wins exist among the 15 except the CPI win, which is index data (untouched carve-out branch).

---

### EDIT B4 — Output-scale lock (decimal vs percent is a plan field, not an answer-time judgment)
**Repairs break: UID0245.**
**fix_class: general_principle (Check 0 lock) + author_convention (decimal-default unit_rule)**

**Edit B4a — File: SP.** In Phase 4.5 "Check 0 — Semantic Plan Compliance", current bullet list:

CURRENT:
```
- Your computation used **exactly the formula** recorded in `semantic_plan.formula`,
  not a related but distinct one.
- You used the **baseline/denominator** recorded in `semantic_plan.baseline_or_denominator`.
- None of the `semantic_plan.forbidden_interpretations` were applied.
- Any confusion pairs flagged by `lookup_terminology` were avoided.
```

REPLACEMENT:
```
- Your computation used **exactly the formula** recorded in `semantic_plan.formula`,
  not a related but distinct one.
- You used the **baseline/denominator** recorded in `semantic_plan.baseline_or_denominator`.
- None of the `semantic_plan.forbidden_interpretations` were applied.
- Any confusion pairs flagged by `lookup_terminology` were avoided.
- **Output scale**: the value written to `<FINAL_ANSWER>` is the computed result in the
  unit/scale recorded in `semantic_plan.unit_conversion` (decimal vs percent). Multiplying or
  dividing the computed result by 100 between computation and `<FINAL_ANSWER>` is forbidden
  unless the question's own output instruction or the named metric's literal wording explicitly
  requests percent. A percent unit attached to INPUT series never transfers to a derived ratio
  output, and "this is conventionally expressed in percent" is never a reason to rescale.
```

**Edit B4b — File: SP.** Phase 4.5 Check 2 exception paragraph:

CURRENT:
```
Exception: the terminology dictionary's symmetric percent-difference entry takes precedence over
this earlier-period-denominator default only when all three of its gate conditions hold (literal
term "percent difference"/"percentage difference", quantities joined by "between ... and ...",
and no directional cue anywhere in the question).
```

REPLACEMENT:
```
Exception: the terminology dictionary's symmetric percent-difference entry takes precedence over
this earlier-period-denominator default only when all three of its gate conditions hold (literal
term "percent difference"/"percentage difference", quantities joined by "between ... and ...",
and no directional cue anywhere in the question). This exception governs denominator/formula
choice only; it never implies that symmetric or midpoint formulas are expressed in percent —
output scale is governed solely by Check 0's output-scale verification.
```

**Edit B4c — File: DICT,** entry `growth_compounding.growth_rate`:

CURRENT:
```
  formulas:
    growth_rate: (new_value - old_value) / old_value
  do_not_confuse_with:
```

REPLACEMENT:
```
  formulas:
    growth_rate: (new_value - old_value) / old_value
  unit_rule: Formula output is a decimal ratio; multiply by 100 only when the question's own output
    instruction or the named metric's literal wording explicitly requests percent. A percent unit
    attached to INPUT series never makes the output percent.
  do_not_confuse_with:
```

**Win-safety:** The percent-difference win is protected because that entry's own gate requires the literal term "percent difference" — wording that IS an explicit percent request, satisfying the carve-out. No other win performs any decimal↔percent rescaling between computation and answer.

---

## 2. STILL-WRONG FIXES (grouped by root cause)

### Group A — Rules that FIRED but were misapplied (need CORRECTION)

#### EDIT S1 — Orchestrator evidence-acceptance gates (Phase 3)
**Fixes: UID0130 (snapshot preference inverted by reprint-count consensus), UID0233 (structural qualifier pre-resolved wrong, no title gate).**
**fix_class: general_principle**

**Edit S1a — File: SP, Phase 3.** After the paragraph ending `...subagent directly conflicts on the final numeric value or source.` and before `Verification budget:`, INSERT:

```
Exceptions to subagent-assessment sufficiency (the orchestrator must adjudicate these itself):

1. **Within-bulletin cross-table conflict.** If a subagent's results flag a conflict between two
   tables in the SAME bulletin reporting the same aggregate for the same date, do not adopt the
   subagent's bottom-line recommendation. Adjudicate the flagged candidates yourself using the
   row/label-parsimony rules and the snapshot-table preference (prefer the dedicated single-date
   snapshot table whose heading names that exact reporting date). Never resolve a cross-table
   identity conflict by counting how many editions reprint one of the tables — reprint-count /
   cross-edition consensus applies only to the SAME table across editions (OCR/revision
   detection). A dedicated single-date snapshot table is not less reliable because it is printed
   only once.

2. **Structural-qualifier acceptance gate.** When the question's measure name contains a
   structural/classification qualifier (a "by X" phrase such as "by issues", "by holder",
   "by maturity", "by denomination"):
   - Pass the qualifier to subagents verbatim; never assert in the task text what kind of table
     it denotes or which section it lives in — table identity is resolved only by matching
     printed table titles, never by the planner's prior.
   - Accept a returned value only if the subagent's cited table title or section heading contains
     that qualifier verbatim or near-verbatim. If no reported candidate's printed title contains
     it, issue a follow-up search restricted to qualifier-titled tables, extending the window 2-3
     editions past the data month (detailed/survey tables lag summary tables).
   - For such questions, "first print" means the earliest edition that prints the
     qualifier-titled table for the requested date, not the earliest edition printing any
     same-named aggregate.
```

**Edit S1b — File: SEARCH,** "Candidate table enumeration" rule 4, append after `...about which bulletin, vintage, or table to use.`:

INSERT (same paragraph):
```
 The snapshot-table preference stated here must be carried into RECOMMENDED_DOCS — never demote
   the snapshot table because it appears in only one edition.
```

#### EDIT S2 — Degeneracy/pairing trigger corrections
**Fixes: UID0122 (trigger inverted, aggregation form changed), UID0183 (carve-out gate satisfied by document-side wording).**
**fix_class: general_principle**

**Edit S2a — File: SP,** "Degeneracy and data-pairing checks" item 1, append after `Two retrieved values merely nearly cancelling numerically is NOT a trigger.`:

INSERT (same paragraph):
```
 This trigger is one-directional: it applies ONLY when DOCUMENT-sourced values cancel (so the
   answer would depend solely on external data). The converse — an explicitly-instructed EXTERNAL
   conversion factor (deflator/CPI, exchange rate, population) cancelling algebraically out of a
   ratio, share, or other dimensionless statistic — is NOT a trigger and NOT evidence of
   misinterpretation: such conversion clauses may be no-ops; apply them mechanically as written
   and keep the question's stated statistic. Never change the aggregation form of a requested
   statistic (e.g. replacing an arithmetic mean of per-period ratios with a pooled/weighted
   ratio) in order to make an external conversion factor affect the answer; "average" keeps its
   dictionary meaning (equal-weighted arithmetic mean) regardless of whether a conversion cancels.
```

**Edit S2b — File: SP,** "Degeneracy and data-pairing checks" item 3, append after `...without naming a single basis.`:

INSERT (same paragraph):
```
 The carve-out activates only on FACTOR-side wording that names a single basis period. A
   reference date attached to the document data ("as of <date>", "recorded on <date>") is never
   factor-basis wording. If the conversion factors are specified "for the corresponding/
   respective periods" and the chosen reading makes every document-sourced value cancel exactly,
   the carve-out does not apply: the named calendar date identifies which recurring snapshot
   series to use (its month/day pattern), and each period label selects that period's edition to
   retrieve, per the pairing rule.
```

#### EDIT S3 — Orchestrator-side FX dispatch and adjudication (mirror of web protocol)
**Fixes: UID0177 (par overridden by orchestrator), UID0172 rate half (literal-date pre-emption + rounding direction). UID0172's sum half is repaired by B1.**
**fix_class: author_convention**

**Edit S3a — File: SP.** Insert a new subsection immediately after "### Corpus-first retrieval for the target metric" item 4 (ending `...unless the question names a specific source, base, or vintage.`) and before "### Degeneracy and data-pairing checks":

INSERT:
```
### Exchange-rate dispatch and adjudication (orchestrator side)

These mirror the web subagent's exchange-rate retrieval conventions. The orchestrator must not
author task text that pre-empts them, and must not override a subagent recommendation that
follows them.

1. **Literal calendar dates.** When a question asks for an exchange rate on/from a specific
   calendar date, the web-task text must request the quote published FOR that literal calendar
   date and must NOT pre-specify a business-day fallback or restrict sources to business-day-only
   central-bank series. Web-subagent protocol conventions take precedence over conflicting task
   wording.

2. **Pegged regimes (constructed averages).** When the question instructs constructing an average
   of monthly/periodic exchange rates and the conversion period falls inside a verified
   fixed/pegged regime for that currency, the constructed mean equals the official par value —
   adopt the par-based conversion even when a published annual-average series (which records
   market observations) sits slightly off par. Naming an official source for the monthly rates
   does not convert the question into a published-statistic reference; the published-statistic
   carve-out (use the series value as-is) applies only when the question cites the average-rate
   figure itself as the statistic to retrieve, with no instruction to compute the mean.

3. **Deference.** When a web subagent reports both candidate values (par vs published average, or
   literal-date vs business-day quote) and flags which one is convention-correct under its
   documented retrieval conventions, do not override that recommendation with the other value
   absent contrary document evidence.
```

**Edit S3b — File: DICT,** entry `value_unit.currency_conversion`:

CURRENT:
```
  rules:
  - Determine quote direction before multiplying or dividing.
```

REPLACEMENT:
```
  rules:
  - Determine quote direction before multiplying or dividing.
  - 'Rounding direction: when a question names "the A to B exchange rate" and asks for it rounded
    to N places, the quantity to round is the B-per-A multiplier (units of B per one unit of A).
    Round that multiplier and multiply the A amount by it. Never round the inverse (A-per-B) quote
    and then divide - rounding the inverse quote produces a different answer.'
```

#### EDIT S4 — SAAR output-form loophole + chart-form corpus presence
**Fixes: UID0110.**
**fix_class: author_convention**

**Edit S4a — File: DICT,** entry `growth_compounding.saar_deannualization`:

CURRENT:
```
  - When triggered, de-annualize each observation to its per-period equivalent
    ((1 + r/100)^(1/p) - 1, where p is the number of periods per year in the source's reporting
    frequency), compute the mean of the per-period growth factors, and report a per-period rate -
    UNLESS the question's requested output contains "annual", "annualized", or "per year", in
    which case the output must be annualized (question output wording always wins).
```

REPLACEMENT:
```
  - When triggered, de-annualize each observation to its per-period equivalent
    ((1 + r/100)^(1/p) - 1, where p is the number of periods per year in the source's reporting
    frequency), compute the mean of the per-period growth factors, and report a per-period rate -
    UNLESS the question separately states the OUTPUT unit as annual / annualized / per year.
    Source-series labels ("at an annual rate", "seasonally adjusted annual rate", "SAAR") describe
    the INPUT series and never count as requested-output wording, even when they appear inside the
    question's noun phrase for the quantity being averaged. The algebraic identity "a mean of
    annualized rates equals the re-annualized mean of de-annualized rates" is never grounds to
    report the annualized form once this rule is triggered - the per-period rate is the required
    output.
```

**Edit S4b — File: SP,** "Corpus-first retrieval for the target metric" item 3, append after `...and web fallback proceeds normally.`:

INSERT (same paragraph):
```
 Chart-form presence: when a corpus search reports a bulletin chart/figure whose printed caption
   names the EXACT target metric for the requested periods, the metric IS present in the corpus in
   chart form, and the bulletin's contemporaneous vintage governs. Satisfy it either by reading
   the chart values from the PDF (within the existing PDF budget) or by having the web task fetch
   the archived vintage contemporaneous with those bulletin dates; for such a chart-confirmed
   metric, the web-task text must not pin the vintage to "latest".
```

(Deliberately narrow: this is gated on an exact chart-caption match, so it cannot force archived-vintage preference for external series the bulletins never chart — heeding the warning attached to the unfixable external-data case.)

### Group B — Rules that did NOT fire (need STRENGTHENING / surfacing)

#### EDIT S5 — Phase 1a term extraction: procedural and reporting clauses
**Fixes: UID0102 (intermediate-rounding entry never surfaced); part 1 of UID0240 (truncation entry never surfaced).**
**fix_class: general_principle**

**File: SP, Phase 1a.** After the bullet `- Time terms: "calendar year", "fiscal year", "year-over-year", "annual average"`, INSERT:

```
- Procedural/reporting instruction clauses: if the question contains an explicit instruction
  about HOW to compute, round, or report (e.g. "use the intermediate values rounded to
  <precision> before computing <statistic>", "round ... before averaging", "using <method>
  method", "unrounded", "do not round", "without rounding", "rounded to N decimal places"),
  pass the entire clause verbatim as one of the terms AND ALSO pass its key fragments
  ("intermediate values rounded", "unrounded"). These clauses trigger dedicated dictionary
  entries that change the rounding/reporting convention.
```

#### EDIT S6 — model_native_units entry: alias surface + ordering-specification definition
**Fixes: UID0150.**
**fix_class: general_principle (aliases) + author_convention (ordering default)**

**Edit S6a — File: DICT,** entry `transformation.model_native_units`:

CURRENT:
```
  aliases:
  - forecast converted to another currency
  - smoothed value converted to another currency
```

REPLACEMENT:
```
  aliases:
  - forecast converted to another currency
  - smoothed value converted to another currency
  - exponential smoothing
  - simple exponential smoothing
  - one step ahead forecast
  - forecast
  - forecasted value
  - smoothed value
  - moving average forecast
```

**Edit S6b — File: DICT,** same entry:

CURRENT:
```
  - 'Verification: compute both orderings; if they diverge, prefer the ordering the question
    explicitly specifies. Only when the question is genuinely ambiguous about ordering AND the
    output is unit-preserving, prefer model-native-then-convert-once.'
```

REPLACEMENT:
```
  - 'Verification: compute both orderings; if they diverge, prefer the ordering the question
    explicitly specifies. An explicit ordering specification is a procedural statement about WHEN
    to convert relative to the computation (e.g. "convert each observation, then smooth"). A
    question that merely enumerates per-period exchange rates for the input years does NOT
    specify ordering - in particular, when the enumerated rates cannot convert the final reported
    values (the answer''s reference period lies outside the enumerated range), treat the
    enumeration as describing the monitoring context and apply the convert-final-outputs-once
    default. Only when the question is genuinely ambiguous about ordering AND the output is
    unit-preserving, prefer model-native-then-convert-once.'
```

#### EDIT S7 — Period-aligned group totals (candidate generation)
**Fixes: UID0147.**
**fix_class: author_convention**

**File: SP,** "Row/section selection by label match", after rule 5 (ending `...compute both and choose by parsimony (rule 2).`), INSERT:

```
6. **Period-aligned group totals (candidate generation).** When the question requests one value
   per period (per year, per month, etc.) and the located table groups its rows into
   period-labeled sections each having its own printed Total row, you MUST generate and
   parsimony-score the candidate reading "the printed Total of the section whose period label
   equals the requested period" for each requested period. A cross-section aggregate that the
   table itself never prints anywhere is a low-parsimony candidate: prefer it over the
   period-matched printed section Total only when the question explicitly asks for a
   total/aggregate across all sections (e.g. "total outstanding", "across all maturities/years")
   or when no period-matched printed section Total exists. Rule 1 (explicit aggregation
   instructions in the question) still takes precedence over this clause.
```

#### EDIT S8 — Vintage-policy completions: no-differencing, superseded series, label-not-found
**Fixes: UID0193 (part 2 — partial repair with B1), UID0175, part 3 of UID0240.**
**fix_class: author_convention (S8a, S8b) + general_principle (S8c)**

**Edit S8a — File: SP,** Rule 5:

CURRENT:
```
   below and the 4c carve-out). Never reconstruct a period's value by differencing cumulative
   figures across editions when an as-printed figure exists.
```

REPLACEMENT:
```
   below and the 4c/4d carve-outs). Never reconstruct a period's value by differencing cumulative
   figures across editions. When no edition prints a figure for the exact requested sub-period
   (the series is published only as one to-date/cumulative snapshot per issue), use the as-printed
   snapshot from the requested period's own contemporaneous issue, even if its column header
   describes to-date coverage — never construct the period's value by differencing snapshots
   across editions.
```

**Edit S8b — File: SP.** After the full replacement text of rule 4c (Edit B1) and before rule 5, INSERT a new rule 4d:

```
   d. **Superseded-series carve-out (publisher-constructed market statistics only).** When the
      requested metric is a publisher-CONSTRUCTED market statistic (an average-yield series, an
      index, or a similar derived series — never a raw fiscal/debt/survey total) and editions
      later than the first print show a different value for a requested period, the later value
      supersedes the first print ONLY when ALL hold:
      (i) footnotes or table restructuring document that the series itself was retroactively
          recomputed under a changed composition or averaging basis (e.g. "composition of the
          average was revised", a weekly-vs-daily averaging change, a new table title/column
          layout for the series); AND
      (ii) the recomputed value is reprinted identically in every subsequent edition that covers
           the period (permanent supersession — not an "r"-flagged one-off correction, not a
           singleton OCR artifact).
      When both hold, use values from the earliest edition that prints the recomputed series over
      the full requested span (the publisher itself repudiated the original print). Sweep
      requirement: for publisher-constructed market statistics only, before committing
      first-print values, additionally check at least one edition well beyond the standard
      forward window (e.g. the latest corpus edition that still reprints the requested period) —
      retroactive recomputations can first appear several years after the data period. When later
      editions agree with the first print, nothing changes.
```

**Edit S8c — File: SP,** "What to do if the data is not in the expected window", after item 3 (`Vary the keywords...`), INSERT:

```
4. **Question-label-not-found carve-out.** When the question's metric label (its named column/row
   phrase) has no verbatim or near-verbatim match in ANY bulletin contemporaneous with the
   requested periods, never silently substitute a differently-labeled series from those bulletins.
   Sweep forward to the earliest bulletin whose table carries the question's label (retrospective
   or redesigned presentations) and treat that bulletin as the requested series' first print for
   all requested periods. Subagents must flag any label substitution explicitly rather than
   reporting a differently-labeled series as if it were the requested one.
```

#### EDIT S9 — Multi-series calendar/fiscal basis fallback
**Fixes: UID0216 (medium confidence — apply last).**
**fix_class: author_convention**

**File: SP,** "Printed-figure grounding" rule 2:

CURRENT:
```
2. Calendar/fiscal basis: honor the question's calendar/fiscal wording whenever the bulletin
   prints the sub-period (e.g. monthly) data needed to construct the requested basis. Fall back
   to printed year-labeled totals on the published basis ONLY when the requested basis cannot be
   constructed from printed sub-period figures at all. For ratios, the numerator and denominator
   must be on the same basis — and that basis is the one the question names whenever it is
   constructible.
```

REPLACEMENT:
```
2. Calendar/fiscal basis: honor the question's calendar/fiscal wording whenever the bulletin
   prints the sub-period (e.g. monthly) data needed to construct the requested basis.
   - Single-series computations: fall back to printed year-labeled totals on the published basis
     ONLY when the requested basis cannot be constructed from printed sub-period figures at all.
   - Multi-series computations (a per-period ratio or other combination of two or more named
     aggregates): if NO single table family prints ALL the required series on the question's
     named basis, do NOT manufacture the missing series by summing sub-period values. Instead
     take all series together from the summary table that prints them as year-labeled period
     totals on the published basis (numerator and denominator from the same table family), then
     source each period's totals via the existing vintage precedence — in particular the
     classification-scheme rule, so a period whose printed row label matches the question's
     series name is taken from the editions using that classification (each period's own
     contemporaneous edition when the series was renamed/reclassified mid-span).
   For ratios, the numerator and denominator must always be on the same basis.
```

#### EDIT S10 — Implied-metric numerical evaluation (no symbolic short-circuit)
**Fixes: part 2 of UID0240 (only pays off if S5 and S8c also land; uncertain GT-generator inference).**
**fix_class: author_convention**

**File: DICT,** entry `fixed_income.implied_instrument_metric`:

CURRENT:
```
  - For two prices one period apart at constant continuously compounded yield, the scale-invariant
    implied duration is the log price change divided by the implied per-period yield (= the
    elapsed period).
```

REPLACEMENT:
```
  - For two prices one period apart at constant continuously compounded yield, the scale-invariant
    implied duration is the log price change divided by the implied per-period yield. Numerical
    evaluation rule - when the prescribed scale-invariant closure makes the implied quantity
    algebraically independent of the retrieved document values, do not report the symbolic
    constant. Instead evaluate the chain numerically: derive the intermediate implied per-period
    yield from the document values, express that yield at the question's requested reporting
    precision, divide the full-precision log price change by that finite-precision yield, and
    apply the active reporting convention (truncation under an unrounded qualifier) to the result.
    A question that requires retrieving specific document values cannot intend an answer that
    ignores them; the data can only enter through finite-precision evaluation.
```

### Group C — UNFIXABLE / DO NOT ATTEMPT

| UID | Status | Reason |
|---|---|---|
| UID0223 | **Accept as residual loss.** | GT is not reproducible from any current or archived vintage of the question's named sources under any defensible convention. Do NOT add an orchestrator-side forced-archived-vintage rule (would risk flipping external wins whose GTs match live values) and do NOT add an ending-value-denominator growth convention (corrupts the standard definition everywhere). Edit S4b is deliberately gated on chart-caption matches so it cannot fire here. |
| UID0193 (part 3) | **Do not apply** the proposed PDF-crop-overrides-parsed-text loosening. | It would let an uncorroborated vision read override parsed text for any revised-away first-print cell — risk to vintage wins where parsed text is correct outweighs the single-question gain. UID0193 gets partial repair from B1 + S8a only; full repair requires the OCR fix and remains a residual loss. |
| UID0120 | (pre-existing) | Scorer bug, unfixable from the agent side per project constraints. |

---

## 3. PRIORITY ORDER (expected net gain / risk to the 15 wins)

| # | Edit | Repairs | Expected gain | Risk to wins |
|---|---|---|---|---|
| 1 | **B1** (4c settled-value rewrite + 4d ref) | 3 breaks + 2 still-wrong + 2 partial | **+5 to +7** | Low — class gate excludes all 15 wins; trigger (ii) requires observed revision, which never occurred in winning traces |
| 2 | **B2** (precision tie-breaker) | 1 break | **+1** | ~Zero — additive, gated on values agreeing up to rounding |
| 3 | **B3** (FX grounding gate) | 1 break | **+1** | ~Zero — no FX wins exist; adds evidence requirement only |
| 4 | **B4** (output-scale lock) | 1 break | **+1** | Low — percent-difference win protected by its own explicit-percent gate |
| 5 | **S1** (Phase 3 acceptance gates) | 2 still-wrong | **+2** | Low — gates open only on flagged cross-table conflicts / "by X" qualifiers, neither occurred in win traces |
| 6 | **S2** (degeneracy/pairing corrections) | 2 still-wrong | **+2** | Low — excludes only the converse direction the rule text never licensed |
| 7 | **S3** (orchestrator FX mirror + rounding direction) | 1 full + 1 (with B1) | **+2** (with B1) | Low — no FX/currency wins among the 15 |
| 8 | **S5** (procedural-clause term extraction) | 1 full + 1 partial | **+1 to +1.5** | ~Zero — only adds lookup terms; surfaced entries are self-gating |
| 9 | **S4** (SAAR loophole + chart presence) | 1 still-wrong | **+1** | Low-medium — SAAR trigger gate untouched for level/CAGR wins; chart gate requires exact caption match |
| 10 | **S7** (period-aligned group totals) | 1 still-wrong | **+1** | Low — triple-gated, defers to explicit-instruction rule |
| 11 | **S6** (model_native_units aliases) | 1 still-wrong | **+1** | Low — entry's internal currency gate makes it inert elsewhere |
| 12 | **S8** (no-differencing + 4d + label carve-out) | 1 still-wrong + 2 partial | **+1 to +2** | Low-medium — 4d's conjunctive gates exclude all fiscal/debt/survey wins |
| 13 | **S9** (multi-series basis fallback) | 1 still-wrong | **+1** | Medium — medium-confidence diagnosis; gate requires multi-series + no single-table basis |
| 14 | **S10** (implied-metric numerical eval) | partial | **+0 to +1** | Low risk, uncertain payoff — apply last |

**Projected: 6/6 breaks repaired, 10–13 of 17 still-wrong fixed, 0 wins endangered → net +15 to +19 over iter1's +9 (before ±3pp run noise).**

Apply 1–8 unconditionally. Apply 9–12 unconditionally (low risk). Apply 13–14 only if the run budget allows a category-tracked validation; if cuts are needed, cut from the bottom.

---

## 4. REVERTS

**None.** Every iteration-1 rule family has positive net effect once repaired:

- **E1 vintage policy (4a/4b)**: produced 8 vintage wins, caused 3 breaks — all 3 via the 4c gate, repaired by B1 without touching 4a/4b. Keep.
- **E3 candidate-table enumeration**: caused 1 break (precision editorializing), supports structural-qualifier handling. Repaired additively by B2. Keep.
- **E3 web FX conventions**: 0 wins, 1 break — the closest revert candidate. Not reverted because the rules are required infrastructure for two still-wrong FX repairs (S3); B3's grounding gate fixes the break while keeping them. Keep.
- **Phase 4.5 Check-2 symmetric exception**: supports the percent-difference win, caused 1 priming break. Repaired by B4 clarification. Keep.
- **E2 dictionary entries, E4 chart/PDF rules**: caused no breaks. Keep.

---

## 5. fix_class SUMMARY

| Edit | fix_class |
|---|---|
| B1 (4c settled-value) | author_convention |
| B2 (precision tie-breaker) | author_convention |
| B3 (FX grounding gate) | general_principle |
| B4a/B4b (output-scale lock) | general_principle |
| B4c (growth_rate unit_rule) | author_convention |
| S1a/S1b (acceptance gates) | general_principle |
| S2a/S2b (degeneracy/pairing) | general_principle |
| S3a/S3b (FX par + rounding direction) | author_convention |
| S4a/S4b (SAAR + chart presence) | author_convention |
| S5 (procedural term extraction) | general_principle |
| S6a (aliases) | general_principle |
| S6b (ordering default) | author_convention |
| S7 (period-aligned totals) | author_convention |
| S8a (no-differencing) | author_convention |
| S8b (superseded series 4d) | author_convention |
| S8c (label-not-found) | general_principle |
| S9 (multi-series basis) | author_convention |
| S10 (numerical evaluation) | author_convention |