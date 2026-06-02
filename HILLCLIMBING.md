# OfficeQA Hill-Climbing Guide

State as of **2026-06-01**, after campaign 2 (PTC port + workflow-mined convention rules).
This is the working document for improving the agent — read it fully
before changing prompts or code.

## 1. Current performance (n=133, OfficeQA Pro)

| Configuration | Exact | Notes |
|---|---|---|
| Baseline (opus-4-6, old arch) | 71 — 53.38% | |
| Pre-campaign-1 (2026-05-31 fresh run) | 82 — 61.65% | |
| Campaign-1 v2 (shipped rules) | 91 — 68.42% | two-run range 91-94, mean 92.5 |
| Campaign-1 v1 (iter2 rules, best run) | 94 — 70.68% | |
| **Campaign 2 (PTC + mined rules + gates)** | **96 — 72.18%** | **single run, 100% parsing success, 43-min sharded** |

**Campaign 2 full report: `output/campaign2/CAMPAIGN2_REPORT.md`** — what changed, per-change validation,
the generalization verdict (82% dev fix rate / 75% Pro transfer vs campaign-1's 50%/15%), and competition
recommendations. Campaign-2 ledger and decision log: `output/campaign2/LEDGER.md`.

Campaign-2 architecture changes (each validated separately before integration):
1. **PTC port**: document tools bound inside the orchestrator's Python REPL; values extracted by code
   under grounding assertions; direct text tools removed from orchestrator (commit `60522d2`)
2. **Workflow-mined convention rules**: 8 author-convention patterns from easy-question failures,
   adversarially verified, integrated as R1-R8 + W1-W3 (commit `8b37818`)
3. **Surgical gates**: escalation-termination/anti-fabrication for external data; subagent-failure
   recovery (commit `6999f11`)
4. **Sharded runner**: `scripts/run_sharded.py` — full run in 43 min instead of ~2h

## 1b. Campaign-1 reference (superseded but kept for provenance)

| Tolerance | Baseline (opus-4-6, old arch) | Pre-campaign (2026-05-31 fresh run) | **Validation 1 (iter2 rules)** | **Validation 2 (final/shipped rules)** |
|---|---|---|---|---|
| 5%    | 98 — 73.68% | 103 — 77.44% | **108 — 81.20%** | 107 — 80.45% |
| 1%    | 90 — 67.67% | 98 — 73.68%  | 103 — 77.44% | **103 — 77.44%** |
| 0.1%  | 77 — 57.89% | 91 — 68.42%  | **95 — 71.43%** | 94 — 70.68% |
| Exact | 71 — 53.38% | 82 — 61.65%  | **94 — 70.68%** | 91 — 68.42% |

**The campaign-1 shipped rules were validation 2's** (commit `b9f28c0` + later): cold-audit-generalized,
statistically equivalent to iter2 rules on the golden set, better expected transfer to unseen questions.

## 2. THE most important finding: generalization is the bottleneck

The campaign maintained strict dev/held-out splits (`output/splits.json`) and never-seen test sets:

| Generalization signal | Result |
|---|---|
| Dev-wrong fix rate (38 analyzed + tuned questions) | **50%** (19/38) |
| Held-out-wrong fix rate (13 same-category, never analyzed) | **15%** (2/13) |
| Never-seen easy questions (30, same authors, agent never ran on them) | OLD 26/30 vs NEW 25/30 (neutral) |
| Sealed synthetic questions (17, convention-minimal) | Both 100% (no capability change) |

**Interpretation:** ~70% of golden-set gains come from covering specific failure patterns; ~30% from
transferable principles. On an unseen evalset of similar difficulty (the competition), expect
**+2 to +6pp** improvement over what the pre-campaign agent would score, not the +7-9pp seen on the
golden set. Capability is NOT the differentiator (both agents ace convention-minimal questions);
benchmark-author conventions are.

## 3. Where every record lives

| Artifact | Path |
|---|---|
| Frozen dev/held-out/control splits (NEVER tune on held-out) | `output/splits.json` |
| Never-seen test sets (NEVER tune on these) | `output/never_seen_test.csv`, `output/synthetic_evals_test_SEALED.csv` |
| Synthetic eval dev pool (52 verified questions total) | `output/synthetic_evals_dev.csv` |
| Validation runs (final 2 full runs) | `output/validation_run{1,2}_enriched.json` + raw JSONL + traces |
| Iteration runs (79-question subsets) | `output/iter{1,2}_enriched.json` |
| Phase A error analysis (38 diagnoses, 29 fix groups) | `output/analysis_phase_a/` |
| Iteration-1 analysis (23 diagnoses + iter2 spec) | `output/analysis_iter1/` |
| Cold audit (76 findings, 19 generalizations) | `output/cold_audit/` |
| Never-seen test results (old vs new) | `output/never_seen_*_{OLD,NEW}.jsonl` |
| Scorer bug report draft (UID0120) | `output/scorer_bug_report_draft.md` |
| Pre-campaign records | `output/fresh_run_*`, `output/analysis_2026-05-31/` |

## 4. What was changed

### The vintage policy (highest-value change, ~8 questions)
`agent/skills/system_prompt.md` — replaced "use most recently published bulletin" with the
**contemporaneous-reader model**:
- Contiguous spans (sums/averages over consecutive periods): read from the EARLIEST single bulletin
  containing the full span as one table (revisions it already incorporates included).
- Disjoint endpoints (CAGR/comparison values years apart): each period from its OWN first-print bulletin.
- Carve-outs: settled-value for externally-reported survey data (TIC/capital movement/FCP);
  superseded-series for publisher-constructed statistics with documented methodology restatements.
- OCR-error detection: printed-total reconciliation + cross-edition consensus (singleton outliers with
  digit-edit-distance 1 are parse artifacts, not revisions).

### Convention dictionary (~5 questions)
`agent/finance_terminology_dictionary.yaml` — 12 new entries + 5 amendments, all with strict trigger
gates and "question wording always wins" precedence: percent difference (symmetric gate), Gini
normalizations, SAAR de-annualization, intermediate rounding, unrounded=truncate, published-rate
precision, public-debt-vs-grand-total, expenditure transfers, computed interest charge, etc.

### Table selection + external data (~4 questions)
- Row/section selection by label-match parsimony; snapshot-table preference; column-identity rules
- Corpus-first retrieval; degeneracy/pairing checks
- FX conventions (pegged-regime par, literal calendar dates — report both, orchestrator decides)

### Subagent protocol changes
`agent/skills/search_protocol.md`, `web_protocol.md` — report ALL vintages with p/r flags neutrally
(never recommend "most recent" or "more precise"); candidate table enumeration; `agent/agent.py`
dispatch wording updated to match.

## 5. Evaluation methodology (unchanged, still mandatory)

- **Run-to-run noise is ±3-5 questions** — measured directly: the same agent scored 65.8% and 72.2%
  on the same 79 questions in two runs. NEVER judge a change by single-run comparison.
- Use **category tracking** (`scripts/summarize_iteration.py`): did target UIDs flip, did controls hold.
- Subset runs: `scripts/run_iteration.sh <name> <runlist.json> --concurrency 25`
- ~22% of questions (multi-value retrieval: UID0012, 0017, 0018, 0140, 0214, 0219...) produce a
  DIFFERENT answer every run. Prompt rules cannot stabilize them.
- Self-consistency analysis (2 identical-rule runs): when runs agree (78% of questions), the answer is
  76-79% correct. Agreement-gated voting (2 runs + tie-break 3rd) costs 2.2x and adds ~+1-2pp expected,
  mostly variance reduction.

## 6. Remaining levers (in expected-value order)

1. **More dev data, not more rules.** Rule refinement hit its ceiling at iteration 2 (the
   iter1→iter2 marginal gain was half noise). The held-out/never-seen gap shows the limiting factor
   is failure-pattern coverage. Best next step: run the agent on the 113 easy questions of
   `officeqa_full.csv` (~$250), analyze failures there, and check whether new patterns emerge —
   that set was never used for anything except 30 sealed test questions.
2. **Self-consistency for the competition** (+1-2pp, 2.2x cost): 2 runs per question; submit when they
   agree; run a 3rd as tie-break when they don't.
3. **The 1990-2009 era** (was 39% pre-campaign): the parsing damage is real (pandas artifacts, column
   misalignment). The PDF-verification rules help but a corpus-level fix (re-parse those years from
   PDFs) would be more reliable.
4. **Scorer bug report** (`output/scorer_bug_report_draft.md`): file upstream with Databricks; UID0120
   is unwinnable until fixed.
5. **Remaining unfixables**: UID0030 (chart counting, GT subjectivity), UID0227 (ambiguous GT),
   UID0223 (GT not reproducible from named sources), UID0062/0175 (need revised vintages that
   contradict the first-print evidence of 13 other questions).

## 7. Hard-won constraints (do not rediscover)

- All constraints from `CLAUDE.md` still apply (SDK shim, bypassPermissions translation, corpus paths,
  scorer quirks).
- The cold audit (`output/cold_audit/verdict.md`) documents which rules are general principles vs
  author conventions vs (former) hacks. When editing rules, re-read it: protective gates that look
  arbitrary usually exist because removing them broke something — but they also may not transfer.
- The dev/held-out/never-seen discipline is the campaign's most valuable asset. If you tune on
  `splits.json` held_out_wrong or the sealed test sets, you lose the ability to measure generalization.
- Full run cost: ~$500-525 (grew from $441 pre-campaign — the bigger prompts cost more per question).
  Subset (79 questions): ~$300-340.
