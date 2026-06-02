# Final Cold-Audit Verdict — OfficeQA Agent Improvement Campaign

## 1. Overall overfitting risk: MEDIUM

**Medium-high if shipped as-is; low-medium after applying the 19 action items below.**

Rationale:

- The majority of the campaign's additions are sound. Roughly a third are transferable general practice (printed-total reconciliation, conservative OCR repair, anti-confabulation chart handling, degeneracy checks, subagent report-everything neutrality, the agent.py role-boundary cleanup, which is essentially zero-risk). Another large fraction are author-convention bets that cross-examination verified against the corpus rather than against dev answers.
- The campaign's central behavioral change — the first-print / contemporaneous-reader vintage default (rules 4a/4b) and its settled-value carve-out (4c) — survived cross-examination intact. It is grounded in corpus-verified publication structure (silent revisions inside span tables, p/r flags, TIC revision dynamics) and in the benchmark's own source_files metadata, which is evidence about author data-gathering behavior, the most transferable kind of convention. This is the highest-leverage change and the most defensible.
- However, a real overfitting stratum exists and was confirmed: 8 question-specific hacks and 14 suspicious rules in the initial classification, of which cross-examination confirmed 19 need rework. Several of these do not merely fail to help — they prescribe actively wrong behavior whenever they fire on an unseen question (block-tiling recipe, snapshot-level-as-change-answer, SAAR noun-phrase override, FX literal-date-only retrieval, model-native-units demotion of question-supplied rates, the circular implied-duration formula). The risk profile is asymmetric: narrow gates that never fire cost only prompt bloat, but these six-to-eight rules carry real downside.
- No finding required outright removal of an entire rule: every confirmed hack has a salvageable general kernel. That is itself evidence the campaign was disciplined — overfitting crept in at the clause level (protective gates, one-directional carve-outs, verbatim trace quotes), not at the architecture level.

## 2. Composition

**Initial classification, all 76 findings across 5 files:**

| Class | Count | Share |
|---|---|---|
| general_principle | 26 | 34% |
| author_convention | 28 | 37% |
| suspicious | 14 | 18% |
| question_specific_hack | 8 | 11% |

Per file: system_prompt 36 (12 GP / 12 AC / 9 susp / 3 QSH), dictionary 18 (2 / 10 / 2 / 4), search_protocol 11 (5 / 3 / 2 / 1), web_protocol 8 (4 / 3 / 1 / 0), agent.py 3 (3 / 0 / 0 / 0).

**After cross-examination of the 31 flagged findings:**

- 12 ruled **keep** (flags refuted or downgraded; reclassified as corpus-verified author conventions or general principles)
- 19 ruled **generalize** (sound kernel, overfit clauses to strip)
- 0 ruled **remove** (every hack had a salvageable core; deletions happen at the clause level inside generalizations)

**Post-remediation composition (if all action items applied):** ~26 general principles, ~50 author conventions (suspicious items resolved into properly-gated conventions), 0 remaining question-specific hacks.

## 3. Action items (all 19 'generalize' rulings; exact replacement text is in each ruling's `rewording` field)

### system_prompt.md (7)

1. **Vintage rule 4d (superseded-series carve-out, lines 177-195).** Keep the constructed-statistics class restriction, both gates, and the no-op clause. Strip the corpus-verbatim footnote quotes ("Indicates change in composition of the average", weekly-vs-daily averaging example) and the tuned out-of-window sweep parenthetical; restate the sweep as a principled consequence ("verify how later editions reprint the period") rather than an operational directive pointing at a specific edition.

2. **Vintage rule 5 (cumulative-snapshot clause, lines 197-205).** Delete "even if its column header describes to-date coverage" as an unconditional license. Split by question type: level/total questions use the as-printed contemporaneous snapshot; explicit change/difference questions MUST difference printed snapshots and never report a to-date level as a change. Keep the no-cross-edition-differencing prohibition.

3. **Vintage rule 7 (block tiling, lines 212-233).** Keep the three gates and the core principle (fewest bulletins, whole blocks from single editions as final data, definitional consistency, vintage consistency for regression). Strip the same-calendar-month-edition constraint, the "year immediately following the block's last data year" prescription, the "typically the mid-year edition" hint, and the policy-flipping escape hatch.

4. **Exchange-rate dispatch item 1 (literal calendar dates, lines 376-380).** Remove the flat ban on pre-specifying a business-day fallback. Keep the literal-date preference and the don't-pre-empt-the-subagent principle; restore the standard prior-business-day fallback when no literal-date quote exists; keep the named-source override.

5. **Exchange-rate dispatch item 2 (pegged regimes, lines 382-389).** Delete the two needle-threading clauses ("adopt par even when a published annual-average sits slightly off par"; "naming an official source does not convert the question..."). Restate the boundary as compute-vs-retrieve; route genuine conflicts to the deference rule (item 3) instead of pre-empting them.

6. **Degeneracy item 3 (conversion carve-out final clause, lines 431-435).** Replace the verbatim-phrase gate ("for the corresponding/respective periods") with the general condition (per-period factors vs single-named-basis factors); make the named-calendar-date reinterpretation conditional; keep both load-bearing gates.

7. **Printed-figure grounding rule 2, multi-series branch (lines 552-565).** Restore the precedence of the question's named calendar/fiscal basis: allow constructing it from sub-period data when the same table family prints all required series; published-basis fallback only when neither printed totals nor a same-family construction exist; delete the embedded renamed-series elaboration (redundant with vintage rules 2/4b).

### agent/skills/search_protocol.md (3)

8. **Candidate table enumeration item 4.** Replace "(even by one rounding unit)" with "— no matter how small the difference —" (preserves anti-dismissal function, removes the magnitude-quantum fingerprint).

9. **Candidate table enumeration item 4, final sentence.** Replace the one-directional "never demote the snapshot table" with the symmetric principle: edition count is never a ranking criterion in either direction; rank by heading match to the question's reporting date and measure.

10. **Search-window item 3, final sentence (precision neutrality).** Drop the dev-trace quote ("useful if higher precision is desired"); restate symmetrically: printed precision (finer or coarser) is never a ranking criterion; report precision factually.

### agent/skills/web_protocol.md (1)

11. **FX item 1 (literal calendar dates, lines 75-79).** Change from retrieve-only-the-literal-date-aggregator-quote to retrieve and report BOTH the literal-date quote and the prior-business-day official rate with provenance; orchestrator adjudicates. (Apply together with system_prompt action item 4 for consistency.)

### agent/finance_terminology_dictionary.yaml (8)

12. **international_finance.liquidity_ratio, rule 4.** Replace the hard numerator/denominator prescription, the two negative carve-outs (NOT grand total / NOT parent subtotal), and the textbook-definition override with the lexical-matching principle: numerator = columns whose headers carry the metric's qualifier; denominator = the total whose label most literally matches the question's named population.

13. **growth_compounding.saar_deannualization.** Restore "question wording always wins" — SAAR/annual-rate phrases in the question's own noun phrase count as annualized output requests; delete the algebraic-identity prohibition; default to the source's printed annualized unit when the question is silent. Keep the trigger restraint, de-annualization formula, and yield/CAGR carve-outs. (Highest-priority dictionary fix: the trigger phrase appears in 148/697 bulletins, so the current override can fire broadly and produce 4x errors.)

14. **risk_statistics.gini_coefficient.** Add a question-wording override (explicit normalization in the question wins); keep the sample-form n(n-1) default as a tie-break with the principled justification (full 0-1 range); state both formulas neutrally; remove "not the intended reading" and "(exactly half, for two values)" residue.

15. **value_unit.published_rate_precision.** Tighten the trigger to require explicit official-publication wording ("official", "published", "reported", or a named agency); explicitly exclude agent-self-computed percent changes (never round those before applying); drop the asymmetric cross-check-prohibition tie-breaker.

16. **time_period.month_anchored_range_endpoint.** Keep the span-consistency principle, the same-month convention, and explicit-dates-always-win. Make under-specified-endpoint handling symmetric; derive end-of-year demotion from the principle; drop the annual-series trigger arm and the endpoint-row robustness prose.

17. **transformation.model_native_units, third rules item (lines 1953-1961).** Delete the demotion clause that discards question-enumerated per-period rates as "monitoring context". Replace with: follow the structure of question-supplied rates (per-period rates covering inputs convert inputs; a single output-period rate converts outputs); apply the native-units default only when genuinely ambiguous.

18. **fixed_income.implied_instrument_metric.** Delete rule 3 (the circular implied-duration formula that always returns the elapsed period — a memorized answer in disguise). Keep rules 1-2 (scale invariance, duration non-negativity); add the model-closure rule (derive from the question's stated closure; state assumptions when underdetermined).

19. **operation.unrounded_reporting.** Add the scope guard: truncation applies only when the no-rounding qualifier attaches to the reported/final value itself; intermediate-precision qualifiers ("do not round intermediate values") defer to operation.intermediate_rounding's round-once-at-the-end default.

## 4. Transfer prediction

**Expected outcome on an unseen same-author question set: net positive transfer, but smaller than the dev-set improvement.**

- **What transfers reliably (the majority of the diff):** the general principles (~34% of findings) transfer unconditionally — they encode correct data handling regardless of who wrote the questions. The vintage-policy core (4a/4b/4c, the agent.py neutral-funnel rewrite, the report-all-vintages subagent protocol) transfers conditionally on author consistency, and the evidence for it is unusually strong: it rests on corpus-verified publication structure and on the authors' own source_files metadata, not on answer-matching. Since dev-set diagnosis attributed ~44% of failures to vintage policy, retaining this is where most of the realized gain should persist.

- **What will not replicate:** the 19 generalized items' deleted clauses were each tuned to flip one specific dev question. Those individual flips will not recur on unseen questions, so the dev-set headline gain overstates expected unseen-set gain by roughly the number of questions those clauses flipped (single digits). This is the normal, acceptable cost of the campaign.

- **What could actively cost points if NOT remediated:** the SAAR noun-phrase override (broad trigger, 4x error when it misfires), the snapshot-as-change-answer clause, the block-tiling recipe's brittle calendar-month constraints, the FX literal-date-only retrieval (suppresses the standard business-day candidate entirely, unrecoverable downstream), the model-native-units demotion (discards question-supplied data), and the circular implied-duration formula. Unremediated, these plausibly cost 2-5 questions on a 133-question unseen set; remediated, their downside collapses to near zero while their upside (the defensible kernels) is retained.

- **Calibration against noise:** run-to-run noise on this benchmark is ±3pp (~17/133 questions flip between identical runs). The expected unseen-set effect of this campaign after remediation — keep most of the vintage-policy gain, keep the general principles, lose the single-question flips — should be a genuine improvement above that noise floor, but the *unremediated* version risks having its real gains partially cancelled by the active-harm rules. Apply the action items, then validate with at least two unseen-set runs (or the category-tracking method in HILLCLIMBING.md) rather than a single headline number.

- **Bottom line:** this campaign is a legitimate hill-climb wearing a thin layer of dev-set varnish. Strip the varnish (19 clause-level edits, no architectural changes) and the improvement should largely survive contact with the unseen set; ship it unstripped and expect to give back a meaningful fraction of the gain.