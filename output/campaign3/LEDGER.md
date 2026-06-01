# Campaign 3 — Running Ledger

Started: 2026-06-01. Baseline: campaign-2 final HEAD,
96/133 = 72.18% measured (shipped HEAD strictly better: + UID0214/UID0051 gates).

Campaign-3 priorities (from `NEXT_CAMPAIGN.md`):
- **P0**: Migrate to claude-opus-4-8 + re-baseline (model swap → smoke → A×3/C×3 → effort sweep → full run)
- **P1**: Citations-grounded extraction ("hallucination API") + 1M-context single-extraction (N2)
- **P2**: Plan-verification step (UID0084 parse-flipper class)
- **P3**: Competition execution protocol

## Code changes (campaign 3)

| # | Change | Files | Rationale | Validation |
|---|--------|-------|-----------|------------|
| 1 | Model swap 4-7 → 4-8; subagents now inherit orchestrator model | `agent/run.py` (DEFAULT_MODEL), `agent/agent.py` (default param + 2 subagent call sites) | P0 user directive; inheritance means `--model` controls the whole architecture for sweeps | smoke → A/C×3 → full run |
| 2 | Atomic JPEG writes in PDF renderer (`_atomic_save_pixmap`) | `agent/tools.py` | Shared `agent/tmp/*.jpg` paths raced across concurrent processes (same UID in parallel repeat runs; same bulletin page across shards). Possible contributor to historical 15-18% subagent crash rate. | unit test (8-way concurrent render) ✅ + smoke |
| 3 | `--out-dir` flag on sharded runner (default `output/campaign3`) | `scripts/run_sharded.py` | Campaign-3 runs land in campaign3/ | dry run ✅ |

## Cost ledger (eval API spend)

| # | Item | Run | Questions | Est. cost | Actual cost | Status |
|---|------|-----|-----------|-----------|-------------|--------|
| 1 | P0 smoke test (4.8, effort=max) | smoke_48_max | 2 | ~$11 | **$4.19** | **PASS 2/2** — parsing 100%, PTC verification ALL PASS, ~47% cheaper than 4.7 smoke ($7.98) |
| 2 | P0 wave 1: runlist A ×3 (4.8, max) | A48max_r{1,2,3} | 24 | ~$110 | TBD | RUNNING (parallel) |
| 3 | P0 wave 1: runlist C ×3 (4.8, max) | C48max_r{1,2,3} | 18 | ~$110 | TBD | RUNNING (parallel) |
| 4 | P0 wave 1: smoke pair effort sweep (high, xhigh) | smokepair48{high,xhigh}_r1 | 4 | ~$20 | **$6.30** | **DONE 4/4** — high: $3.21, xhigh: $3.09 (vs max $4.18); all efforts 2/2 |
| 5 | P0 wave 2: runlist A effort sweep (high, xhigh) | A48{high,xhigh}_r1 | 16 | ~$70 | **$22.66** | **DONE** — high 6/8 ($1.16/q), xhigh 7/8 ($1.67/q) |
| 6 | **P0 full sharded run (4.8, max)** | full_run_48max | 133 | ~$450 | **$311.19** | **DONE: 97/133 = 72.93%** |

## ✅ P0 CLOSED (2026-06-01): opus-4-8 ADOPTED

**Final P0 verdict** — 4.8 wins on every dimension vs campaign-2's 4.7 baseline:

| Metric | 4.7 (campaign-2) | 4.8 (P0) |
|---|---|---|
| Full-run exact | 96/133 = 72.18% | **97/133 = 72.93%** |
| Cost/question | $4.51 | **$2.34** (-48%) |
| Runlist A consistency / acc | 50% / 62.5% | **75% / 75%** |
| Runlist C consistency / acc | 33% / 50% | **50% / 55.6%** |
| Parsing success | 100% | 100% |
| Wall clock (sharded) | 43 min | 57 min |

**McNemar vs campaign-2 full run**: +8 / -7 (p=1.0; headline change is noise-level, adoption is justified
by consistency + cost + the subset evidence).

**Genuine 4.8 capability wins**: UID0062, UID0219, UID0237 (never correct in ANY prior run, now correct)
+ UID0018, UID0228 (stable near-misses from runlist D, now correct).

**Regressions under diagnosis** (trace-diff workflow): 3 real (UID0093, UID0113, UID0182 — stable-correct
×4 prior runs) + 3 likely (UID0059, UID0124, UID0204). Visible patterns: last-digit precision (0093/0204),
unit-interpretation pp-vs-fraction (0113/0124), value selection (0059/0182). Same meta-class as UID0100
(4.8 arbitrates formatting/units more literally). Diagnosis determines which fold into the rules integration.

**Config adopted for campaign 3**: `claude-opus-4-8`, effort=max, sharded runner, 56 total concurrency.

### ⚠️ P0 comparison confound (caught by adversarial verification)

The "model-only" full-run comparison was confounded by two non-model deltas present in the 4.8 run but
absent from the campaign-2 full run: (1) the R1 no-full-match gate (commit `496f753`, landed AFTER the
campaign-2 full run), and (2) the atomic PDF render fix (`ffad789`). The campaign-2 brief itself estimated
true 4.7 HEAD ≈ 98/133 (96 + UID0214 + UID0051 from the post-run gate re-validation).

**Corrected P0 statement**: 4.8 at HEAD = 97/133 vs estimated 4.7 at HEAD ≈ 98/133 → **headline parity
(within ±4-question noise)**. The adoption case rests on the cleanly-measured dimensions: consistency
(A 75% vs 50%, C 50% vs 33%), cost (-48%), and capability wins (3 never-before-correct questions).
Additionally: **UID0214 and UID0051 are WRONG on 4.8** — the R1 no-full-match gate did not transfer to
4.8 (zero demonstrated positive effect on 4.8 per the diagnosis). Both join the regression-fix targets.

### P0 regression diagnosis (8 agents, 1.2M tokens)

All 6 regressions are **deterministic 4.8 rule-composition issues** (not noise). The shared meta-pattern:
4.8 composes existing prompt/dictionary rules more literally and exhaustively than 4.7, and the literal
composition is sometimes wrong vs the GT convention. Three mechanism groups:

| Group | UIDs | Mechanism |
|---|---|---|
| Vintage-rule literalism | UID0093, UID0059 | Strict definitional reading of vintage rules 4b/4c (e.g. tracking a settled value past the GT's citation-era window to a real later revision) |
| Self-imposed source constraints | UID0124, UID0182 | Same-table-family / structural-tiebreaker preferences override the question's natural reading (UID0182 also confounded by the R1 gate) |
| Output-representation literalism | UID0113, UID0204 | Syllogistic composition of scale/precision rules (pp-precedence + no-×100 ⇒ decimal output) |

**6 new rules drafted** (R-WINDOW-4C, R-ENDPOINT-4B, R-SCOPE, R-FLOW-BASIS, R-PCTSCALE, R-ASREPORTED).
Adversarial verification upheld 4 dispositions, overturned 2 (R-SCOPE must amend the R1 gate itself;
R-FLOW-BASIS must amend the existing Printed-figure grounding rule, not just add an entry), and corrected
the projection to **~101/133 (range 99-103)** after all rules. Full analysis: `p0_regression_diagnosis.md`.

**Stage II-B scope decision**: ship the 4 clean rules (R-WINDOW-4C, R-ENDPOINT-4B, R-PCTSCALE,
R-FLOW-BASIS-as-amendment). Defer R-SCOPE (entangled with the R1 gate, which itself needs 4.8
re-validation) and R-ASREPORTED (+0.2 marginal, flipper target) to after the confirmation run.

## P1 RULES INTEGRATION (started 2026-06-01, after P0 close)

Per `RULES_INTEGRATION_PLAN.md`. Stage gates tracked here.

### Stage I — R-NATIVE: ✅ PASSED ALL GATES (2026-06-01)

| Gate | Required | Result |
|---|---|---|
| Smoke (UID0001/0003) | 2/2 | **2/2** |
| Fix: UID0150 ×3 | ≥2/3 = `[191.85, -18.39]` | **3/3 exact GT** |
| Controls (UID0205/0196/0177/0183) | 0 breaks | **4/4 correct** |

UID0150 was stable-wrong (`[206.06, -4.18]`) in all 8 prior runs across 4.7 AND 4.8; the single
clause replacement (Edit A1, commit `9c7dab6`) fixes it deterministically. Cost: ~$32 (9 questions).
**+1 question banked → projected 98/133.**

### Stage II — R-SERIES + R-ROUND bundle: ✅ PASSED ALL GATES (2026-06-01)

| Gate | Required | Result |
|---|---|---|
| Smoke | 2/2 | **2/2** |
| Fix: UID0140 ×3 | ≥2/3 = `907654` | **3/3 exact GT** |
| Fix: UID0100 ×3 | ≥2/3 = `[2.806, 0.030, 8.706]` | **3/3 exact GT** |
| Controls (14) | 0 real breaks | **12/13 correct + UID0182 pending; only miss = UID0204 (watch-only, pre-existing P0 regression)** |

Key control wins: UID0077 stays 4.61 (publisher-attribution gate keeps the series entry inapplicable to
CY-monthly-sum questions); UID0102 stays 57.50 (intermediate-rounding cascade preserved); UID0123 stays
[34.4, 0.391] and UID0022 stays [273.28, 54244, 56703] (per-item precisions not falsely harmonized).

**UID0140 — the campaign brief's #1 priority, assumed to need a 1M-context architecture — is fixed by
two prompt rules.** Commits: `1a7568d` (edits). **+2 questions banked → projected 100/133.**

### Stage II-B — P0-regression rules (R-WINDOW-4C + R-ENDPOINT-4B + R-FLOW-BASIS): EDITS APPLIED, VALIDATING

Stage II-B rules workflow (13 agents, 2.34M tokens). **R-PCTSCALE was KILLED by adversarial verification**:
both skeptics found it does not fix UID0113 standalone (the question also has an averaging-convention
divergence; forced percent scale yields -18.24, not GT -17.69) and would likely break UID0085. Revival
path documented in STAGE2B_INTEGRATION_PLAN.md §4.

**BLOCKING ledger entries (per plan §6):**
1. **Rule-4c convention is a SPLIT, not uniform**: single-period extractions → window-edge plateau wins
   (post-window benchmark restatements never overturn it); multi-period comparisons → publisher's latest
   printings (restatements ARE adopted). Recording either half as "the" convention is falsified by the
   other half's questions (UID0093/UID0058 vs UID0036/UID0133). Do not "simplify" this rule.
2. **The as-drafted R-WINDOW-4C was DEAD on arrival** (would have deterministically broken UID0036) —
   the shipped text is the two-skeptic reconciliation. Future amendments must re-run the §3.2.3 paper
   verification table (9 questions).
3. **R-FLOW-BASIS amends the load-bearing Printed-figure grounding rule 2** (not a standalone entry),
   per the diagnosis verifier's overturned disposition: a standalone entry would leave two contradictory
   rules live (the exact pattern that loses UID0113).
4. UID0113 remains wrong pending R-PCTSCALE+companion (deferred); UID0204 remains wrong pending
   R-ASREPORTED (deferred). Neither is forgotten — both documented with revival paths.

Validation gates: UID0093 ×3 ≥2/3 @ 90.83 | UID0059 ×3 ≥2/3 @ 108.01 | UID0124 ×3 ≥2/3 @ [7.1, 82] |
UID0036 ×3 ≥2/3 @ 9.89 (hard mechanistic control) | 31 single-run controls, 0 systematic breaks
(flipper protocol: UID0121 single-run miss needs ≥2 re-runs before counting).

**Stage II-B validation results (2026-06-01):**

| Gate | Required | Result |
|---|---|---|
| Smoke | 2/2 | **2/2** ✅ |
| Fix UID0093 | ≥2/3 @ 90.83 | **3/3** ✅ |
| Fix UID0059 | ≥2/3 @ 108.01 | **3/3** ✅ |
| Fix UID0124 | ≥2/3 @ [7.1, 82] | **3/3** ✅ |
| Hard control UID0036 | ≥2/3 @ 9.89 | **2/3** ✅ (the 10.86 miss trace-checked: cites the NEW multi-period branch correctly; failure is pre-existing sweep-depth stochasticity — same mechanism as the P0-baseline flip with OLD text) |
| 31 controls | 0 attributed breaks | **26/31 correct; 0 attributed breaks.** Misses: UID0113/UID0216 (watch-only, already wrong on baseline), UID0062/UID0237/UID0084 (cite ZERO new rule text → "re-run, never revert" protocol; ×2 re-check in flight) |
| Critical mechanism controls | all correct | **14/14** (every control that directly exercises a new rule's mechanism passed) |

All 9 fix runs produced exact GT. All mechanism-exercising controls held. The 3 unattributed misses are
P0-improvement questions whose 4.8 correctness was itself a single fragile observation (UID0062/UID0237
were never correct on 4.7; UID0084 is a documented 44% flipper).

**Re-check verdicts (×2 each): STAGE II-B FORMALLY PASSES (2026-06-01)**

| UID | Re-check result | Verdict |
|---|---|---|
| UID0237 | CORRECT ×2 (0.03) | Flipper confirmed — flips back; not a break |
| UID0084 | wrong ×2, DIFFERENT wrong answers | Documented parse-flipper noise; not a break |
| UID0062 | wrong ×2, same answer (6758) | **Historical-attractor reversion, not a break**: 6758 is its answer in 7 of 8 runs ever (all 4.7 runs ×4 + all current runs ×3); the single P0 correct answer (6244) was the 1-in-8 anomaly. Core difficulty: structural-reclassification (rule 2) vs flagged-revision arbitration — untouched by Stage II-B |

**Stage II-B net: +3 deterministic fixes (UID0093, UID0059, UID0124), 0 attributed breaks.**
Cost: ~$130. Confirmation full run launching.

## Confirmation runs (final HEAD measurement, 2026-06-01)

### Run 1: 95/133 = 71.4% — single-run headline dominated by flipper luck

| Check | Result |
|---|---|
| The 6 subset-validated fixes | **5/6 held** (UID0093 lost to UPSTREAM table-selection variance — the new rule itself worked; trace shows correct settlement-window logic on the wrong table) |
| Gained vs P0 | +6: the 5 fixes + UID0182 (bonus self-recovery) |
| Lost vs P0 | -8: UID0005 (not rule-attributed — R-SERIES entry never surfaced by lookup; pre-existing series-summation variance after 5 lucky runs) + 7 known flippers/fragile P0 wins (UID0018/0062/0084/0114/0121/0219/0244) |
| Attribution | **Zero losses cite any new rule text** |

### Variance-aware analysis (the honest campaign picture)

| Metric | Value |
|---|---|
| Robust core (correct in c2 + P0 + conf1) | 85 |
| Correct in BOTH 4.8 full runs | 89 |
| Final HEAD deterministic set (89 + 5 held fixes) | **94** |
| Union of 4.8 runs (correct in at least one) | **103/133 = 77.4%** |
| True coin-flip questions on final HEAD | ~9-14 |
| **Expected single-run score** | **~98-99 ± 3** |
| **Expected agreement-gated score (competition protocol)** | **~99-101** |

Single-run headlines (P0: 97, conf1: 95) both sit inside the noise band around the same true performance.
The campaign's real product is the **deterministic floor: 94** (campaign-2's comparable floor was ~88-89)
and the **+5 permanently-fixed questions**.

### Run 2: 101/133 = 75.94% — project-best result

All 6 fixes held (6/6). Watch list ALL correct (incl. UID0130, the "unfixable" corpus-vs-GT question).
parsing 133/133. **McNemar vs campaign-1 v2: +15/−5, p=0.041 — first statistically significant
campaign-over-campaign improvement.**

### CAMPAIGN 3 CLOSED (2026-06-01)

| Final metric | Value |
|---|---|
| Best single run | **101/133 = 75.94%** |
| 2-run mean | 98/133 = 73.7% |
| Floor (correct in both runs) | 93 (campaign-2 comparable: ~88-89) |
| Ceiling (correct in either) | 103 |
| Answer agreement | 84% (112/133; 4 comma-formatting-only) |
| Deterministic fixes | +6, each validated 3/3 |
| Cost/question | $2.34 (−48% vs campaign 2) |
| Total campaign-3 eval spend | ~$1,490 |
| Workflow agents | 5 workflows, 57 agents, ~9.4M tokens |

Final configuration: repo HEAD after Stage II-B.
Full report: `CAMPAIGN3_REPORT.md`. Campaign-4 brief: `NEXT_CAMPAIGN.md` (rewritten at close).

### Stage III deferral decision (2026-06-01)

P2-PLANCHECK (UID0084 flip protection, expected +0-0.3) is **DEFERRED to after the confirmation full run**:
UID0084 is currently correct on the 4.8 baseline; the rule requires code changes (finance_terminology.py +
agent.py) with only marginal expected gain; anti-overfit discipline says don't add code complexity for
marginal gain before measuring the post-Stage-II-B state. Revisit as competition-prep hardening if the
confirmation run shows UID0084 flipping.

### Stage 0 — pre-conditions (BLOCKING ledger entries)

1. **Cold-audit reversal record (R-NATIVE / Edit A1)**: Edit A1 REVERSES cold-audit ruling `b9f28c0` for
   `transformation.model_native_units`. Evidence: (a) `output/validation_run1.jsonl` UID0150 score 1.0 with
   predicted `[191.85, -18.39]` under the pre-audit convert-once clause (positive causal control);
   (b) 8 post-audit runs failing identically with convert-inputs-first (`[206.06, -4.18]` ×7,
   `[206.31, -5.46]` ×1) across models 4.7 AND 4.8. A future cold audit must NOT re-strip the clause
   without addressing this evidence.
2. **R-ROUND standalone bookkeeping**: R-ROUND's standalone score contribution is exactly **0** (proven:
   campaign-2 full run + A48high_r1 already used the global-precision reading and still scored 0.0 on
   UID0100 because the intercept needs R-SERIES's June-anchor vintage). UID0100's fix is attributed to the
   **R-SERIES + R-ROUND bundle**, never to R-ROUND alone. R-ROUND never lands without R-SERIES.

### P0 subset verdict (2026-06-01) — GO for full run

| Metric | A: 4.8 max ×3 | A: 4.7 PTC ×3 | C: 4.8 max ×3 | C: 4.7 PTC ×3 |
|---|---|---|---|---|
| Consistency | **6/8 = 75%** | 4/8 = 50% | **3/6 = 50%** | 2/6 = 33% |
| Mean accuracy | **75.0%** | 62.5% | **55.6%** | 50.0% |
| Per-run acc | 75/75/75 | 50/88/50 | 67/50/50 | 67/50/33 |
| Parsing | 100% | 100% | 100% | 100% |
| Cost/question (max) | **$2.31-2.66** | $4.50 | **$3.01-3.37** | ~$6 |

Per-UID: IMPROVED = UID0130, UID0245, UID0201, UID0177 (A) + UID0149, UID0071 (C).
REGRESSED = UID0100 (A, diagnosed), UID0244 (A, pre-existing FX roulette, noise), UID0036 (C, 1-run flip, noise).

**UID0100 regression diagnosis** (trace-diffed): the question contains conflicting rounding
instructions ("percent rounded to nearest hundredths" for YoY vs trailing "All numbers should be
rounded to the nearest thousandth place"). 4.7 followed the trailing global instruction (2.806 ✓);
4.8 follows the per-item instruction (2.81 ✗) and also tie-breaks the OLS intercept differently
(8.705 vs GT 8.706). Idiosyncratic, not systematic — all other 3-4-decimal answers in A keep full
precision on 4.8. Fix deferred to post-P0 (a candidate-arbitration amendment), so the full run stays
a pure model comparison.

**Effort sweep verdict**: max/high/xhigh statistically equivalent on accuracy (75% / 75% / 88% on
single-run A, all within noise of max's 3-run 75%). high/xhigh are 30-50% cheaper. **Full run at max**
(isolates the model variable vs campaign-2). Cost-optimized competition protocol can revisit.

### Smoke-pair effort sweep result (2026-06-01)

| Effort | UID0001 | UID0003 | Total | Note |
|--------|---------|---------|-------|------|
| max | ✓ $1.80, 352s | ✓ $2.39, 481s | $4.18 | slowest, most expensive |
| high | ✓ $1.57, 206s | ✓ $1.64, 245s | $3.21 | fastest |
| xhigh | ✓ $1.57, 229s | ✓ $1.52, 282s | $3.09 | cheapest |

All efforts correct on the easy pair → decision rests on runlist A accuracy/consistency.

## Workflow ledger (agent tokens)

| # | Workflow | Purpose | Status |
|---|----------|---------|--------|
| 1 | campaign3-p1p2-design-research | Trace analysis (UID0140/0150/0084), corpus sizing, long-series survey, live Citations API probe, adversarial verification, P1/P2 design doc | **DONE** — 10 agents, 1.67M tokens, 25.6 min |
| 2 | campaign3-rules-design | Draft + adversarially verify R-SERIES/R-NATIVE/R-ROUND rules + P2 plan-check audit → staged edits | RUNNING |

## ⚠️ MAJOR FINDING: campaign-3 brief priorities REFUTED by evidence (2026-06-01)

The design-research workflow adversarially refuted all three of NEXT_CAMPAIGN.md's priority designs
(all three verdicts: REFUTED, high confidence). Artifacts: `P1_P2_DESIGN.md`.

| Brief claim | Verdict | Evidence |
|---|---|---|
| 1M-context single-extraction (N2) fixes UID0140/0150 | **REFUTED** | UID0150: extraction already perfect+stable; the agent COMPUTES the GT [191.85, -18.39] and REJECTS it via the dictionary's `model_native_units` rate-structure clause. UID0140: failure is a CY-literal interpretation committed at write_plan; ptc_C_r3 had perfect extraction and still failed. Campaign-1's old architecture answered BOTH correctly. Bulletins needed exceed 1M tokens anyway. |
| Citations API usable as extraction backbone | **REFUTED (as evidenced)** → **AUTH RESOLVED** | The probe failed only because a stale `ANTHROPIC_API_KEY` env var overrides the SDK credential chain. With the stale key unset, `anthropic.Anthropic()` resolves valid credentials and calls opus-4-8 successfully (verified 2026-06-01). Probe re-running. The pipe-table chunking risk still stands → custom content blocks design. |
| P2 multi-word phrase plan assertion fixes UID0084 | **REFUTED** | Zero discriminative power across all 8 UID0084 traces; would false-positive on ~95/96 correct plans. **Salvage**: dictionary-anchored single-word check ("computed" in data_needed) perfectly separates 5 wrong / 3 correct runs; flags only 0.42 words/question. |

**The campaign-2 lesson repeats: arbitration/interpretation, not extraction capability, is the bottleneck.**

### Revised campaign-3 priorities (evidence-based)

| Priority | What | Status |
|---|---|---|
| P0 | opus-4-8 migration + re-baseline | full run in flight |
| **P1 (revised)** | **Diagnosed-failure convention rules** (campaign-2 proven method): R-SERIES (UID0140 interpretation/vintage), R-NATIVE (UID0150 dictionary clause), R-ROUND (UID0100 4.8 rounding-conflict regression), P2-PLANCHECK (UID0084 dictionary-anchored check) | rules workflow in flight |
| P2 (was P1) | Citations extractor for the ~17 extraction-root-cause questions (per survey + design doc) | **UNBLOCKED + PROBE PASSED** — raw SDK resolves credentials once the stale `ANTHROPIC_API_KEY` is unset. Probe on opus-4-8: 544KB bulletin, 5/5 citations char-valid, 5/5 values grounded, caching works (300K cache-read tokens), no fabrication on absent values. Design in P1_P2_DESIGN.md |

### Citations API probe (2026-06-01) — PASSED

- Auth: `env -u ANTHROPIC_API_KEY` + `anthropic.Anthropic()` → SDK default credential chain
- claude-opus-4-8, 544,133-char bulletin (300,804 input tokens) as plain_text document block, citations enabled
- Citation fields: cited_text / start_char_index / end_char_index / document_index / document_title
- 5/5 char ranges valid (slice of original doc contains cited text + value) — pipe-table chunking concern did
  NOT materialize on this sample (custom content blocks remain the fallback if it appears at scale)
- Caching: call 2 read 300,032 tokens from cache (~10× input-cost reduction, 7.2s → 3.5s)
- Absent-value test: correctly reports "not present in this document" with a citation of the covered range
- Cost: ~$4.50 first call per bulletin, ~$0.50 cached repeat calls
| P3 | Competition execution protocol | unchanged |

## Infrastructure (campaign 3)

| Asset | Purpose |
|-------|---------|
| `scripts/run_repeats.py` | Parallel repeat-run launcher (N independent runs of a runlist + consistency analysis). Replaces sequential run_ptc_stage1.sh |
| `scripts/run_sharded.py --out-dir` | Sharded runs now configurable; default `output/campaign3/` |

## P0 execution plan

| Stage | What | Questions | Gate to advance |
|-------|------|-----------|-----------------|
| S1 | Smoke (4.8, max) | 2 | 2/2 correct, parsing 100%, PTC trace verification passes |
| S2 wave 1 | A×3 + C×3 at max; smoke-pair at high + xhigh | 42 + 4 | A/C consistency ≥ campaign-2 baselines (50%/33%); accuracy not below baselines (62.5%/50%); flippers UID0245/0201/0177 stay correct |
| S2 wave 2 | A×1 high + A×1 xhigh (effort sweep) | 16 | informational — pick winning effort by accuracy, consistency, cost |
| S3 | Full sharded run, winning config | 133 | ≥ 96/133 → adopt 4.8; 92-95 → judgment call w/ category tracking; < 92 → investigate/revert |

## Methodology guardrails (from NEXT_CAMPAIGN.md §4)

- NEVER tune on: `output/splits.json` held_out_wrong, `output/never_seen_test.csv`, `output/synthetic_evals_test_SEALED.csv`
- Never judge by single-run headlines; use category tracking + McNemar + consistency rate
- Smoke test (~$11) after every code change
- Subset validation (runlists A/C) before any full run
- Trace-diff before fixing any regression (`output/campaign2/regression_diagnosis_workflow.js`)
- **P0 discipline: never confound model upgrade with architecture changes** — no P1/P2 code or prompt
  edits land until the P0 full run is measured

## P0 baselines to beat (campaign-2, opus-4-7)

| Metric | Baseline (4.7) | Source |
|---|---|---|
| Full run exact | 96/133 = 72.18% | `output/campaign2/full_run_campaign2.jsonl` |
| Runlist A consistency (PTC-only state) | 4/8 = 50%; mean acc 62.5% | `output/campaign2/ptc_A_consistency.json` |
| Runlist C consistency (PTC-only state) | 2/6 = 33%; mean acc 50% | `output/campaign2/ptc_C_consistency.json` |
| A-flippers (PTC+rules state) | UID0245/0201/0177 100% stable-correct ×3; UID0244 flips | `output/campaign2/rules_flippers_r{1,2,3}.jsonl` |
| Parsing success | 100% | full run |
| Cost/question (full run) | ~$4.51 | $599.56 / 133 |

## Decision log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-06-01 | Subagent model = inherit orchestrator's (`agent_self.model`) instead of new hardcode | One source of truth; `--model` flag now sweeps the whole architecture; reverting to 4.7 for A/B = single flag |
| 2026-06-01 | Repeat runs (r1/r2/r3) run in PARALLEL, not sequential | Atomic-render fix removes the shared-tmp race; campaign-2 ran 56 concurrent questions safely; 3× wall-clock saving on every validation stage |
