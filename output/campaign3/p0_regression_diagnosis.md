# P0 Regression Cross-Classification: 4.7 → 4.8 Migration (full_run_campaign2 → full_run_48max)

> Cross-classifier output for the 6 individually-diagnosed regressions (UID0093, UID0113, UID0182,
> UID0059, UID0124, UID0204). Inputs: the 6 per-question diagnoses, both
> full-run JSONLs, both trace directories, `RULES_INTEGRATION_PLAN.md`, `LEDGER.md`,
> `agent/skills/system_prompt.md`, `agent/finance_terminology_dictionary.yaml`, and fresh trace
> analysis of the 8 improvements (UID0013, UID0058, UID0062, UID0084, UID0121, UID0180, UID0219,
> UID0237).
>
> Date: 2026-06-01. Comparison is model-string-only (zero prompt/rule/code changes between runs).

---

## 1. Executive summary

**The regressions and the improvements are one coin with two faces — but the fixes are still
separable.** All 6 regressions and at least 6 of the 8 improvements are produced by the *same*
4.8 behavioral shift (more deliberate, more literal, more exhaustive rule-following). The same
prompt rules that 4.8 follows "too well" on the regressions are the rules it follows *correctly*
on the improvements:

| 4.8 behavior | Where it BREAKS (regression) | Where it WINS (improvement) |
|---|---|---|
| Tracks revisions to true settlement (rule 4c definitional reading) | **UID0093**: follows CY1986 UK liabilities past the window-edge plateau (90,833) to a +2.5-year restatement (90,815) → 90.82 ≠ GT 90.83 | **UID0058**: finds the silent +1.25-year revision of Dec-2000 euro positions (1,962,446→1,950,622) that 4.7 missed → 44,174 = GT |
| Honors revision/vintage carve-outs strictly (4b, flagged-revision rule) | **UID0059**: rule-4b first-print mandate digs up a footnote ($375,000) as the FY1947 endpoint → 112.53% ≠ GT 108.01% | **UID0062**: publisher-flagged "6,911 r" revision supersedes the first print 7,425 → 6,244 = GT |
| Check 0 output-scale literalism (×100 forbidden unless percent explicitly requested) | **UID0113**: composes Check 0 + the pp-precedence rule syllogistically → reports decimal -0.18 ≠ GT -17.69 | **UID0237**: same clause, verbatim ("did NOT ×100 — percent is not requested") → 0.03 = GT (4.7 rejected 0.03 for the unit wording and answered 122.02) |
| Verbatim/structural matching of question wording to printed labels | **UID0182**: invents a "structural-fit tiebreaker" (side-by-side year columns) → nonbanking-subset table → 0.047 ≠ GT 0.005 | **UID0180**: verbatim label match ("Held by U.S. Government accounts") picks OFS-1 over FD-1 → 19,519,306 = GT. **UID0121**: printed "Jan. 1981" row by label parsimony → 2 = GT. **UID0219**: literal "March 2003 to 2012" = Mar→Mar → 4.2 = GT |
| Self-imposed internal-consistency constraints | **UID0124**: invents "same basis / same table family" requirement → cumulative SBN-1 instead of monthly flows → [0.4, 1967] ≠ GT [7.1, 82] | (no improvement is produced by *invented* constraints — this face is purely net-negative; see §3, Group 2) |

Because the breaking and winning applications of each behavior are distinguishable by **objective
trigger conditions** (revision timing relative to the ~2-year window; footnote vs table column;
output percent wording present vs absent; reporter-universe headings; flow vs stock metric),
every regression can be fixed with a narrowly-gated rule that **provably does not fire on any of
the 8 improvement questions**. None of the fixes requires dampening 4.8's literalism itself —
which is what would put the improvements at risk.

**Bottom line:** 0 of the 6 regressions are covered by the planned rules (R-NATIVE / R-SERIES /
R-ROUND / P2-PLANCHECK — each diagnosis verified non-coverage and this cross-check confirms it).
6 new rules are needed, packaged as 4 integration stages. Projected full-run score after the
complete integration: **~102/133 (range 100–105)**, from 97 baseline + ~2 planned-rule fixes
+ ~4 new-rule fixes − ~1 risk.

---

## 2. The 7th regression (not in the diagnosed set): UID0188 — accept as noise

The full McNemar diff is +8 / −7, not +8 / −6. The 7th regression, UID0188 (silver monetary
stock median; 4.7: 2051.51 ✓ → 4.8: 2051.38 ✗), was correctly excluded from diagnosis: it is
1/6-correct across 4.7-era history with wildly scattered predictions (2052.29, 2087.92, 27895.35,
$2,060.55M, $2,061.42M). The campaign-2 full run was the only run that ever hit it. The 4.8 miss
(2051.38, off by 0.13) is its best wrong answer ever. **Disposition: accept-noise** (classic
±3pp-flipper territory). Not counted in any projection below.

---

## 3. Mechanism groups across the 6 regressions

### Group 1 — Vintage-rule literalism: strict 4b/4c readings vs the GT citation-era convention
**Members: UID0093, UID0059** (both `vintage-source-selection`, both likely-deterministic on 4.8)

Shared root cause: the system prompt's vintage rules 4b/4c each contain both an *operational*
reading (what 4.7 effectively did) and a stricter *definitional* reading (what 4.8 does). The GT
convention rewards the operational reading because OfficeQA GTs are derived from the **citation
bulletin published ~2 years after the data period** — never from the publisher's truly-final
restatement (UID0093) and never from a finer-precision footnote first-print (UID0059).

- UID0093: rule 4c says both "stop when stable at the window edge" (operational) and "a figure
  subsequently revised again is a local plateau, not settlement" + "last edition that prints the
  period" (definitional). 4.8 took the definitional reading, probed past the window, found a real
  +2.5-year restatement, and rejected the GT value it had already computed.
- UID0059: rule 4b says "EARLIEST bulletin that covers THAT period" — 4.8 found that the true
  first print of the FY1947 OASI transfer is a *footnote* at dollar precision ($375,000), used it
  as the CAGR endpoint, and explicitly overruled the precision tie-breaker by quoting 4b.

**Same mechanism as improvements? YES — directly.** UID0058 (improvement) is rule 4c executed by
the same diligence: 4.8 swept far enough forward to find the silent 2002_03 revision of Dec-2000
euro positions and adopted the settled value = GT. UID0062 (improvement) is the flagged-revision
carve-out executed correctly ("6,911 r" supersedes first print). Both improvements were 0/5 and
2/5 on 4.7 respectively. **Any fix that says "track revisions less" or "always prefer first
prints / single tables" would destroy these.** The fixes below instead bound *when* a revision is
admissible (inside the window; in the same representation), which is exactly the line that
separates the regression cases from the improvement cases:

| Question | Revision/precision event | Timing vs ~2-yr window | GT uses it? |
|---|---|---|---|
| UID0058 (improvement) | silent revision 2002_03 of Dec-2000 data | **+1.25 yr — INSIDE** | YES |
| UID0062 (improvement) | flagged "r" revision 1948_12 of FY1947 data | **+1.5 yr — INSIDE** | YES |
| UID0093 (regression) | unflagged restatement 1989_06 of CY1986 data | **+2.5 yr — OUTSIDE** | NO |
| UID0059 (regression) | footnote-precision first print (1948_02) vs column print | (representation split, not timing) | NO — GT uses column |

The window boundary and the representation rule cleanly separate all four cases. This is the
strongest evidence in this document that the regressions are fixable without paying back the
improvements.

### Group 2 — Self-imposed source-selection constraints: invented consistency/structural tiebreakers
**Members: UID0124, UID0182** (UID0124 classified `vintage-source-selection`, UID0182
`vintage-source-selection`; both likely-deterministic on 4.8)

Shared root cause: 4.8 *invents* internal constraints that appear in neither the question nor the
prompt, then lets them override the natural reading at source selection / arbitration:

- UID0124: invented "use the SAME basis for numerator and denominator" + "take the breakdown and
  the total from the SAME table family" → forced the only by-series-with-total table (SBN-1,
  cumulative life-to-date) over the monthly-flow tables (SBN-2/SBN-3) → both answer elements wrong.
- UID0182: invented a "structural-fit tiebreaker" (the table that prints 2009|2010|2011
  side-by-side wins) + hyper-literal scope analysis ("foreign countries strictly excludes int'l
  organizations") → nonbanking-subset table (CM-III-1, ~$80B universe) beat the banks table
  (CM-I-1, ~$4.9T universe) that 4.8 had already valued at the GT answer.

**Same mechanism as improvements? Same faculty, but the harmful half is separable.** The
improvements UID0180, UID0121, UID0219 are won by 4.8's deliberate matching of *question wording*
to *printed labels* (verbatim-label precedence, label parsimony, literal date-range reading). The
regressions are caused by 4.8 *adding things that are not in the question* (a same-table
requirement; a table-layout preference; a definitional exclusion the question never makes). The
fixes below prohibit specific non-sanctioned arbitration criteria ("structural convenience is
never a tiebreaker"; "a single-table preference never licenses switching flow basis") — they do
not touch label matching, which is what produces the improvements. Note also that the campaign-2
**no-full-match gate** (Row/section selection rule 0) already mandates 4.7's behavior on UID0182;
4.8 sidestepped it by declaring definitional scope a wash. R-SCOPE below closes that escape.

### Group 3 — Output-representation literalism: scale/precision instruction composition
**Members: UID0113, UID0204** (UID0113 `unit-format-interpretation`, deterministic; UID0204
`instruction-conflict-arbitration`, NOT deterministic — historic flipper)

Shared root cause: 4.8 composes the prompt's formatting rules syllogistically and lets a
precision/scale phrase override the as-reported / commonsense representation:

- UID0113: precedence rule consumes "percentage points" for formula choice → "therefore no percent
  output instruction remains" → "therefore Check 0 forbids ×100" → reports the decimal. The wrong
  answer is the internally-consistent literal composition of two prompt rules.
- UID0204: "rounded to the nearest hundredths place" read as a license to substitute the
  FFO-1 table figure (1.294236 → 1.29) for the pinned narrative figure ($1.3T → 1.30), the exact
  substitution that the existing Printed-figure-grounding tie-breaker #3 forbids — but that rule
  is soft (never required to be cited), and 4.8 arbitrated from first principles instead.
  Same meta-class as UID0100 (R-ROUND's target): 4.8 arbitrates formatting more literally.

**Same mechanism as improvements? YES — directly, for the scale half.** UID0237 (improvement,
0/5 on 4.7) is won by the *identical* Check 0 clause that loses UID0113: "output kept as a
decimal (did NOT ×100 — percent is not requested, per the output-scale rule)". 4.7 lost UID0237
by doing the opposite (honoring the "billions of nominal dollars" unit wording over the named
metric's dimensionless formula → 122.02). **Any fix phrased as "output unit wording always wins"
or "loosen Check 0" would break UID0237.** The fix below (R-PCTSCALE) triggers ONLY on
percent/percentage-point wording attached to the requested output — UID0237 has no percent
wording anywhere, so it cannot fire there.

---

## 4. The improvements: what 4.8 actually did differently (trace evidence)

| UID | 4.7 → 4.8 | 4.7 history | Mechanism of the 4.8 win | Which regression-fix could touch it |
|---|---|---|---|---|
| UID0237 | 122.02 → **0.03** | 0/5 | Check 0 no-×100 literalism + named-metric formula ("normalized" requires division); rejected 122.02 and 2.98 | **R-PCTSCALE** — protected: no percent wording in question → no trigger |
| UID0058 | 42587 → **44,174** | 2/5 | Rule 4c sweep found silent +1.25-yr revision; adopted settled value | **R-WINDOW-4C** — protected: revision is INSIDE the window → still adopted |
| UID0062 | 6,758 → **6244** | 0/5 | Publisher-flagged "r" revision carve-out overrides 4b first-print | **R-WINDOW-4C / R-ENDPOINT-4B** — protected: flagged-revision carve-out untouched; no footnote/column split |
| UID0219 | 4.1 → **4.2** | 0/5 | Literal reading: "March 2003 to 2012" = Mar→Mar (n=9); "those same years" = annual GDP; also caught an OCR row-shift | **R-FLOW-BASIS** — protected: holdings are a stock, not a flow → no trigger |
| UID0180 | 19,519,285 → **19,519,306** | 3/5 | Verbatim-label-match (OFS-1 col 3 "Held by U.S. Government accounts") over FD-1 domain prior | **R-SCOPE** — protected: no cross-table reporter-universe conflict (same universe both candidates) → no trigger |
| UID0121 | 4 → **2** | 2/5 | Label-match parsimony: printed "Jan. 1981" row; rejected invented 12-month-average reading | **R-PCTSCALE companion (averaging)** — protected: companion fires only for year-average construction over a time series, not a maturity-distribution snapshot |
| UID0084 | 0.880714 → **1.667857** | 1/5 | "computed" term-of-art carried into search/arbitration (P2-PLANCHECK's exact target) | already protected by planned P2-PLANCHECK control set |
| UID0013 | wrong OLS → **[0.096, −184.143]** | 1/5 | More careful series extraction for the 1929–42 receipts regression (extraction completeness, not arbitration) | not in any new rule's trigger surface |

Key asymmetry worth recording: **the three never-correct-on-4.7 wins (UID0062, UID0219, UID0237)
are precisely the ones produced by the same mechanisms as the regressions.** This is why "revert
to 4.7 behavior" is not on the table, and why every new rule below carries an explicit
improvement-protection clause and the 8 improvements join the control runlists.

---

## 5. Dispositions

| UID | Disposition | Rule | Same mechanism as improvements? | Expected Δ/run | Notes |
|---|---|---|---|---|---|
| UID0093 | **(b) new rule** | R-WINDOW-4C | Yes (UID0058/UID0062) — fix is window-scoped, verified compatible | +0.8 | Deterministic on 4.8; corpus-verified mechanism |
| UID0059 | **(b) new rule** | R-ENDPOINT-4B | Yes (UID0062) — fix is representation-scoped, doesn't touch flagged-revision carve-out | +0.8 | Deterministic on 4.8 |
| UID0182 | **(b) new rule** | R-SCOPE | Partially (UID0180/UID0121 use the same arbitration faculty) — fix prohibits only non-sanctioned tiebreakers | +0.7 | n=1 on 4.8 but exposure recurs every run (structure-described searches always surface both tables) |
| UID0124 | **(b) new rule** | R-FLOW-BASIS | No (invented constraints produce no improvements) — purely net-negative face | +0.8 | Deterministic on 4.8 (monthly values never extracted) |
| UID0113 | **(b) new rule** | R-PCTSCALE + AVG-OUTSTANDING companion | Yes (UID0237) — fix triggers only on output percent wording | +0.6 | Scale fix alone yields −18.24 (still wrong); needs the averaging companion; averaging mode is pre-existing 4.7 variance |
| UID0204 | **(b) new rule** (fallback: accept-noise) | R-ASREPORTED | Weakly (same formatting-literalism class as UID0237) | +0.4 | Historic flipper (4/8 lifetime); promote existing soft tie-breaker #3 to enforced gate; DROP THIS ONE FIRST if integration budget forces a cut |

- **Zero regressions are covered by the planned rules** (disposition (a) applies to none): each
  per-question diagnosis verified non-coverage against R-ROUND / R-SERIES / R-NATIVE /
  P2-PLANCHECK, and this cross-check confirms the planned rules' triggers/guards
  (R-ROUND's anti-trigger guard (iv), R-SERIES's inapplicability gate, R-NATIVE's currency scope,
  P2's term-of-art gate) exclude all 6 questions.
- **Zero regressions are accepted as 4.8 trade-offs** (disposition (d)): although the mechanism is
  shared with the improvements, the trade is not forced — every fix is trigger-separable from the
  improvement cases. (d) would be the right call only if a fix required reversing the literalism
  itself.
- **UID0188** (outside the diagnosed set): **(c) accept-noise** (1/6 historical, scattered
  predictions).

---

## 6. New rule drafts (RULES_INTEGRATION_PLAN.md house style)

> All six follow the campaign-2 safety pattern: leading inapplicability guards, self-disabling
> gates, no question-specific content, controls = the 8 improvements + the planned-rule controls.
> Edits are described by anchor text at HEAD `796baa3`; re-verify at apply time. None of these
> land before the planned Stages I–III complete (one variable at a time).

### Rule 5 — R-WINDOW-4C: settlement is judged within the standard forward window

**Fixes UID0093** | Risk: low | Protects: UID0058, UID0062 (verified above)

**Convention:** For the rule-4c settled-value carve-out (externally-reported survey series),
settlement is judged WITHIN the standard forward window (data period + ~2 years). If, at the
window edge, the latest ≥3 consecutive editions print identical values, that value IS the settled
value — stop; do NOT continue tracking past the window. Revisions that first appear more than ~2
years after the data period (post-benchmark restatements) are out of scope and never overturn a
plateau that was stable at the window edge. Only extend past the window when the value is still
changing at the window edge (fewer than 3 consecutive identical printings inside the window) —
this preserves late-settling cases (e.g. a revision appearing 1–2 years after the period and
holding thereafter, which remains the settled value).

**EDIT — `agent/skills/system_prompt.md`, vintage rule 4c:** replace the "extending PAST the
standard candidate window if needed (...)" parenthetical and the "Settled =" bullet with the
window-bounded definition; keep the age-out bullet but subordinate it ("the last-edition-that-
prints-it fallback applies only when no ≥3-printing plateau existed at the window edge"). Keep
trigger conditions, the operational sweep requirement, and the flagged/silent-revision clauses
unchanged (those are what win UID0058).

**Controls:** UID0058 (must stay 44,174 — the inside-window revision must still be adopted),
UID0062 (must stay 6244), UID0093 ×3 (fix check: 90.83), UID0033/UID0111 or other currently-correct
TIC/by-country questions from the full run.

### Rule 6 — R-ENDPOINT-4B: multi-endpoint computations read all endpoints in the same representation

**Fixes UID0059** | Risk: low | Protects: UID0062 (no footnote/column split there)

**Convention:** For multi-endpoint computations (CAGR, ratios, differences between disjoint
periods), all endpoints must be read in the SAME REPRESENTATION — same recurring table family,
same units, same printed precision. (i) "Earliest bulletin that covers that period" in rule 4b
means the earliest bulletin whose RECURRING TABLE COLUMN prints the period's value; a
footnote/prose disclosure of the same quantity at finer precision is corroboration, not the
sourceable cell, and never replaces the column value when the computation's other endpoints exist
only at column precision. (ii) A coarser later reprint of the same number (rounding, not
revision) is NOT a "later revision" under 4b's no-revisions clause, so using the table-column
print of an endpoint does not violate 4b. The flagged-revision carve-out is unaffected: a
publisher-flagged "r" revision of a column value still supersedes its first print.

**EDIT — `agent/skills/system_prompt.md`, vintage rule 4b:** append clauses (i)–(ii) to the
existing 4b paragraph. No existing text removed (4b's first-print-per-endpoint policy stands for
the questions it protects: UID0213/UID0224/UID0237-class).

**Controls:** UID0062 (flagged-revision carve-out must still win → 6244), UID0237 (4b
disjoint-endpoint user, currently correct), UID0219 (pinned-edition endpoints), UID0059 ×3 (fix
check: 108.01).

### Rule 7 — R-SCOPE: cross-table reporter-universe arbitration (extends the no-full-match gate)

**Fixes UID0182** | Risk: low-medium | Protects: UID0180, UID0121

**Convention:** When competing candidate tables print the same metric breakdown for DIFFERENT
reporter universes (section headings name the reporter class, e.g. "Reported by Banks in the
United States" vs "Reported by Nonbanking Business Enterprises"), and the question scopes the
quantity to the U.S. as a whole, the candidate covering the broadest reporter universe consistent
with the question wins; a table whose section heading restricts coverage to a reporter subset the
question never names can NEVER win arbitration against a broader-universe candidate (an
order-of-magnitude smaller printed total is itself scope evidence). Two prohibitions:
(a) table layout / structural convenience (all periods printed side-by-side vs multi-edition
assembly) is NEVER an arbitration criterion — a phrase like "reported values from 2009-2011
inclusive" is a period-range specifier, not a table-structure requirement; (b) "all foreigners"
vs "foreign countries" (the international-organizations distinction) is a recognized
loose-phrasing equivalence and never voids a label/scope match.
**Inapplicability guard:** when competing candidates cover the SAME reporter universe (and differ
only in coverage detail, e.g. with/without agency securities), this rule is silent — the existing
verbatim-label / no-full-match precedence governs (this is what wins UID0180).

**EDIT — `agent/skills/system_prompt.md`, Row/section selection rule 0 (no-full-match branch):**
append the reporter-universe paragraph + the two prohibitions after the existing grand-total-vs-
component clause.

**Controls:** UID0180 (same-universe candidates, must stay 19,519,306), UID0121 (must stay 2),
UID0182 ×3 (fix check: 0.005), UID0033/UID0058 (TIC by-country questions currently correct).

### Rule 8 — R-FLOW-BASIS: dated periods denote period flows, never cumulative-to-date stocks

**Fixes UID0124** | Risk: low | Protects: UID0219, UID0237, UID0180 (all stock questions)

**Convention:** When a question asks for a FLOW metric (redemptions, sales, issues, receipts,
outlays — activity measures) "in/for [Month Year]" or a change "from [Month/Year] to
[Month/Year]", the dated periods denote PERIOD FLOWS (activity during those periods), never
cumulative/life-to-date totals as of those dates, unless the question itself says "cumulative",
"through", "as of", or "to date". When the corpus offers both a by-period flow table and a
cumulative-through-date snapshot table for the same measure (e.g. SBN-2/SBN-3 vs SBN-1), commit
to the by-period table. A share (part/total) for a dated period MAY take its numerator and
denominator from two different tables of the same recurring family, provided both are on the same
period-flow basis for the same period; a preference for sourcing numerator and denominator from a
single table never justifies switching from the flow basis to the cumulative basis.
**Inapplicability guard:** STOCK/level metrics (holdings, amounts outstanding, positions,
"held by" quantities) as of a date are point-in-time snapshots, not flows — this entry never
applies to them, and never converts a stock question into a flow question.

**EDIT — `agent/finance_terminology_dictionary.yaml`:** new entry
`time_period.dated_period_flow_basis` (category: time_period), aliases gated on flow nouns
("redemptions", "sales", "issues") + "from ... to ..." phrasing; appended after the planned
R-SERIES and R-ROUND entries.

**Controls:** UID0219 / UID0237 / UID0180 (stock questions — entry must self-disable),
UID0124 ×3 (fix check: [7.1, 82]), UID0111 or other currently-correct flow questions.

### Rule 9 — R-PCTSCALE + AVG-OUTSTANDING companion: output scale when percent wording is consumed by a precedence rule

**Fixes UID0113 (both halves needed)** | Risk: medium | Protects: UID0237 (verified), UID0121

**Convention (R-PCTSCALE):** Percent/percentage-point wording attached to the requested OUTPUT
quantity ("relative difference in percentage points", "difference/change in percent") is always
an output-scale instruction → report the result ×100, in addition to whatever role a precedence
rule assigns that wording for formula selection. The precedence rule
`relative_difference_overrides_plain_percentage_points_when_both_present` governs ONLY formula
choice; it never deletes the wording's output-scale role. Check 0's "a percent unit attached to
INPUT series never transfers to a derived ratio output" applies only to units of source data
series, never to unit phrases in the question's own output request. "Robust across methods" is
never evidence for the decimal scale.
**Two protection clauses (load-bearing — they protect UID0237):** (1) this rule triggers ONLY on
percent/percentage-point/pp wording; it never generalizes to other unit wording — a non-percent
unit phrase ("in billions of dollars") attached to a named dimensionless metric (normalized /
relative / percent difference) neither changes the formula nor licenses reporting the raw
difference, and never licenses ×100. (2) This rule changes output scale only; the named metric's
formula (including midpoint/arc denominators) is governed by the dictionary as before.

**Convention (AVG-OUTSTANDING companion):** When "average amount outstanding" for a stated
calendar/fiscal year must be constructed from printed end-of-period balances (no printed average
row exists), use (beginning-of-year balance + end-of-year balance)/2, not the 12-month mean of
month-end balances. Guard: applies only to a time series of end-of-period balances across the
requested year; never to a maturity-distribution or cross-sectional snapshot (protects UID0121),
and never when a printed average row exists.

**EDITS:** dictionary entry `operation.output_scale_percent_wording` (R-PCTSCALE) + one
sentence appended to Check 0's output-scale bullet ("Percent wording in the question's own output
request always counts as an explicit percent request, even when a precedence rule also uses that
wording for formula selection"); dictionary entry `operation.average_outstanding_construction`
(companion).

**Controls:** UID0237 ×3 (must stay 0.03 — the critical control), UID0121 (must stay 2), UID0219
(ratio output, no percent wording, must stay 4.2), UID0113 ×3 (fix check: −17.69; component check:
percent scale = R-PCTSCALE working, −17.69 vs −18.24 = companion working), plus the planned
R-ROUND control set (UID0123, UID0221, UID0148, UID0101, UID0017 — formatting questions).

### Rule 10 — R-ASREPORTED: enforced as-reported-representation gate (promotes tie-breaker #3)

**Fixes UID0204 (partially — historic flipper)** | Risk: medium | Lowest priority — drop first if budget-constrained

**Convention:** Promote the existing soft Printed-figure-grounding tie-breaker #3 into a
dictionary entry (so it surfaces via `lookup_terminology` and must be cited in the plan and Phase
4.6). Trigger: the question BOTH names the unit of expression of the inputs ("trillion dollar
...", "billion dollar ...") AND attributes them to named publications/editions ("reported in the
<month year> ... publications"). When triggered: every input must be the figure printed IN THAT
UNIT FORM in the pinned publication (typically narrative text); zero-padding a coarser printed
figure to the requested precision (1.3 → 1.30) is correct and mandatory; substituting a
higher-precision re-derivation from a different-unit table is forbidden. Anti-corroboration
clause: cross-checks computed from NON-pinned editions can never overturn the pinned printed-form
reading at arbitration.

**Controls:** UID0219 (pins an edition but names no unit-of-expression → must not trigger),
UID0124 (pinned bulletins → must not trigger), UID0204 ×3 (fix check: 0.17; expectation ≥2/3,
acknowledging flipper history), planned Stage-II controls.

---

## 7. Updated expected full-run score

Baseline: **97/133 = 72.93%** (full_run_48max).

| Source | Δ questions (expected per full run) |
|---|---|
| **Planned rules (RULES_INTEGRATION_PLAN.md Stages I–III)** | |
| UID0150 (R-NATIVE, deterministic mechanism) | +0.85 to +0.95 |
| UID0140 (R-SERIES, mechanism verified) | +0.6 to +0.75 |
| UID0100 (R-SERIES+R-ROUND bundle) | +0.55 to +0.75 |
| UID0084 (P2-PLANCHECK; already correct on 4.8) | +0 to +0.3 (flip protection) |
| UID0135/UID0216 upside (unverified) | +0 to +2 (not counted) |
| *Planned subtotal* | **+2.0 to +2.75 (point: +2)** |
| **New rules (this document, Stages V–VIII)** | |
| UID0093 (R-WINDOW-4C, deterministic) | +0.8 |
| UID0059 (R-ENDPOINT-4B, deterministic) | +0.8 |
| UID0182 (R-SCOPE, deterministic exposure) | +0.7 |
| UID0124 (R-FLOW-BASIS, deterministic) | +0.8 |
| UID0113 (R-PCTSCALE + companion; averaging variance remains) | +0.6 |
| UID0204 (R-ASREPORTED; historic flipper) | +0.4 |
| *New-rules subtotal* | **+3.5 to +4.5 (point: +4.1)** |
| **Risk** | |
| Planned-rule break risk (per plan: possible-only, gated) | −0 to −0.5 |
| New-rule break risk (6 more rules; improvements protected by verified trigger scoping, but misapplication tail remains; campaign-2 precedent: gated rules cost ≤0.5/stage) | −0.5 to −1.5 |
| *Risk subtotal* | **(point: −1)** |

**Projection: 97 + 2 + 4.1 − 1 ≈ 102/133 = 76.7%** (range **100–105**, i.e. 75.2%–78.9%).

Caveats that bound the projection:
- Run-to-run noise is ±3pp (±4 questions); the projection is an expectation, judged by the
  category-tracking method, never by a single run's headline.
- The two least-certain contributions are UID0204 (flipper, +0.4) and UID0113's averaging
  component. Dropping R-ASREPORTED entirely lowers the point estimate by only 0.4.
- The protection claims for the 8 improvements are verified at the trigger level against the
  actual 4.8 traces (not just the rule text); the residual risk is model misapplication of a rule
  despite a non-firing trigger — the same tail risk class the existing plan's stage gates are
  designed to catch. Every stage's control set includes the relevant improvements.

---

## 8. Integration ordering (extends RULES_INTEGRATION_PLAN.md)

```
Stages 0–IV:  unchanged (planned rules: R-NATIVE → R-SERIES+R-ROUND → P2-PLANCHECK → full run)
Stage V:    R-WINDOW-4C + R-ENDPOINT-4B   [vintage amendments — same file region, disjoint rules
                                           4b/4c; controls: UID0058, UID0062, UID0237, UID0219]
Stage VI:   R-SCOPE + R-FLOW-BASIS        [arbitration prohibitions — prompt rule-0 + dictionary;
                                           controls: UID0180, UID0121, UID0219, UID0237]
Stage VII:  R-PCTSCALE + AVG companion    [output scale — Check 0 + dictionary;
                                           controls: UID0237 ×3 (critical), UID0121, R-ROUND set]
Stage VIII: R-ASREPORTED                  [optional — drop first under budget pressure;
                                           controls: UID0219, UID0124]
Stage IX:   confirmation full run vs the Stage-IV baseline
```

Rationale for the pairing: Stage V's two rules amend adjacent vintage clauses and share a control
set; Stage VI's two rules are both arbitration prohibitions with disjoint triggers (reporter
universes vs flow basis) so control failures still attribute; Stage VII must land after Stage II
(R-ROUND) because they share the formatting-question control set and Check 0 edit region;
Stage VIII is independent and lowest-value.

Estimated additional validation cost (house cost basis, ~$2.3–3.4/question-run):
Stage V ≈ 14 question-runs ≈ $40; Stage VI ≈ 14 ≈ $40; Stage VII ≈ 16 ≈ $45; Stage VIII ≈ 10 ≈ $28.
**New-rules validation total ≈ $150–155**, plus the shared Stage-IX full run (~$310 at observed
4.8 prices).

---

## 9. What this analysis explicitly rules out (do not resurrect)

- **"Revert to 4.7" or any global literalism damper** — would forfeit UID0062, UID0219, UID0237
  (never correct on 4.7) and likely UID0058/UID0121/UID0180/UID0013/UID0084. Net −5 to −8.
- **Treating the regressions as acceptable trade-offs (disposition d)** — unnecessary; every fix
  is trigger-separable from the improvements (§3, §6).
- **A generic "output unit wording always wins" rule for Group 3** — that is exactly 4.7's losing
  reasoning on UID0237 (122.02). Only percent/pp wording gets output-scale force.
- **A generic "prefer single-table sourcing" or "prefer first prints" rule for Groups 1–2** —
  contradicts the flagged-revision carve-out (UID0062) and rule 4c's settled-value purpose
  (UID0058).
- **Folding any of the 6 into planned Stages I–III** — confounds attribution; the planned stages'
  gates and control sets were adversarially verified for their own rules only.
