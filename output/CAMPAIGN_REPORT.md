# OfficeQA Hill-Climbing Campaign — Final Report

**Date:** 2026-05-31 | **Total eval cost:** ~$2,070

## Headline result

| Metric | Pre-campaign | Post-campaign |
|---|---|---|
| **Exact match (golden 133)** | 82/133 = **61.65%** | 91-94/133 = **68.4-70.7%** (mean 69.5%) |
| @0.1% tolerance | 68.42% | 70.7-71.4% |
| @1% tolerance | 73.68% | 77.44% |
| @5% tolerance | 77.44% | 80.5-81.2% |

Two independent full validation runs (different but closely-related rule versions). The shipped rules
are the cold-audit-generalized version — statistically equivalent on the golden set, better expected
transfer.

## Generalization verdict (the user's core requirement)

The campaign maintained strict experimental hygiene: frozen dev/held-out splits, sealed never-seen
test sets, and a cold audit by agents with no campaign context.

| Signal | Result | Meaning |
|---|---|---|
| Dev-wrong fix rate | 50% (19/38) | What we tuned, we fixed |
| **Held-out-wrong fix rate** | **15% (2/13)** | Same categories, never analyzed → real transfer rate |
| Never-seen easy (30 Qs) | OLD 26/30, NEW 25/30 | Net neutral on unseen questions |
| Sealed synthetic (17 Qs) | Both 100% | Zero capability change |
| Cold audit | 0 hacks remaining after remediation | Rules are principled, but principles ≠ coverage |

**Competition expectation: +2 to +6pp over what the pre-campaign agent would score** on an unseen
evalset of similar difficulty. The gap between dev (50%) and held-out (15%) fix rates is the
campaign's most important finding: most golden-set gains come from failure-pattern *coverage*, not
universally-transferable principles.

## What was done (5 phases, 6 workflows, ~440 subagents)

1. **Phase 0**: Infrastructure (subset-run flags, scorer probes, frozen splits, never-seen test sets)
2. **Phase A**: 69-agent error-analysis workflow → 38 corpus-verified diagnoses → 29 fix groups,
   each adversarially risk-checked
3. **Phase B**: Implemented experiments E1-E4 (vintage policy, conventions, table selection, PDF
   verification). Smoke test caught a systematic rule error before it cost $262.
4. **Phase C**: Two iterations of subset eval (79 questions each) + trace-level analysis of every
   break and every unfixed target
5. **Phase D/E**: Two full validation runs, cold audit (76 findings → 19 generalizations applied),
   never-seen generalization tests, 52 verified synthetic eval questions created

## The technical core: what actually moved the number

1. **Vintage policy (+~8 questions)**: The benchmark GT uses the "contemporaneous-reader model" —
   data as printed in the bulletin published right after the period(s) of interest. Contiguous spans
   from the earliest complete-span bulletin; disjoint endpoints from each period's own first print.
   Corpus-verified (e.g., CY1940 defense spending: GT matches the 1941_01 table including its Nov
   revision, not the per-month first prints).
2. **Convention dictionary (+~5)**: Strictly-gated entries for formula conventions (Gini sample form,
   symmetric percent difference, SAAR handling, truncation vs rounding...).
3. **Table selection + OCR handling (+~4)**: Label-match parsimony, snapshot-table preference,
   printed-total reconciliation, cross-edition consensus for parse errors.
4. **External data rules (+~2)**: Pegged-regime FX par values, retrieval grounding.

## Recommendations for the competition

1. **Ship the current HEAD** (generalized rules, commit `31044cf`).
2. **Use agreement-gated self-consistency if budget allows** (2.2x cost, ~+1-2pp + variance reduction):
   run each question twice; submit when answers agree (79% correct when they do); tie-break with a
   third run when they don't.
3. **Expect 22% of questions to be inherently unstable** (multi-value retrieval variance) — no prompt
   fix exists; only self-consistency helps.
4. **If more improvement time exists**: run the agent on the 113 easy officeqa_full questions (~$250)
   as fresh dev data — failure-pattern coverage is the bottleneck, and that set is unmined.

## Cost ledger

| Item | Cost |
|---|---|
| Smoke tests (4 × ~$11) | ~$44 |
| Iteration 1 (79 Qs) | $299.93 |
| Iteration 2 (79 Qs) | $337.64 |
| Synthetic dev run (35 Qs) | $41.48 |
| Validation run 1 (133 Qs) | $523.46 |
| Validation run 2 (133 Qs) | $501.99 |
| Never-seen tests (94 Qs across 4 runs) | ~$320 |
| **Total eval API cost** | **~$2,070** |

(Development tooling costs tracked separately.)

## Deliverables checklist

- [x] Improved agent (committed, every change classified general-principle or author-convention)
- [x] Two full validation runs + per-category attribution
- [x] Generalization report (held-out + never-seen + synthetic deltas)
- [x] 52 verified synthetic eval questions (35 dev + 17 sealed)
- [x] Cold audit with remediation applied
- [x] Updated HILLCLIMBING.md + CLAUDE.md + memory
- [x] Scorer bug report draft for upstream (`output/scorer_bug_report_draft.md` — not filed, needs human review)
