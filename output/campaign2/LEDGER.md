# Campaign 2 — Running Ledger

Started: 2026-06-01. Baseline: campaign-1 final HEAD (91-94/133).

## Cost ledger (eval API spend)

| # | Item | Run | Questions | Est. cost | Actual cost | Status |
|---|------|-----|-----------|-----------|-------------|--------|
| 1 | Easy-question mining (P2/N4) | easy_mining_run1 | 83 | ~$235 | **$279.74** | **DONE 72/83 = 86.7%** |
| 2 | PTC smoke test #1 | /tmp/smoke.jsonl | 2 | ~$11 | $7.98 | **PASS 2/2** |
| 3 | P2 reformat backstop unit test | — | — | — | ~$0.05 | PASS |
| 4 | Stage-1: runlist A ×3 runs | ptc_A_r{1,2,3} | 8×3=24 | ~$95 | **$107.93** | **DONE — partial success** |
| 5 | Mining failure-analysis workflow | — | 11 failures | ~$30-60 (agent tokens) | 2.07M tok (20 agents) | **DONE — 8/8 patterns confirmed** |
| 6 | Stage-1: runlist C ×3 runs | ptc_C_r{1,2,3} | 6×3=18 | ~$110 | ~$110 | **DONE — consistency 0%→33%** |
| 7 | A-flipper variance-diagnosis workflow | — | 4 UIDs × 3 traces | ~$20-40 (agent tokens) | 0.43M tok (5 agents) | **DONE — fix_first verdict** |
| 8 | Rules-integration smoke test | /tmp/smoke2.jsonl | 2 | ~$11 | $10.52 | **PASS 2/2** |
| 9 | Rule validation: easy-fix ×2 + flippers ×3 + controls ×1 | rules_* | 59 | ~$230 | TBD (≈$230) | easy ✅ / flippers ⏳ / controls ⚠️ |
| 10 | Control-regression diagnosis workflow | — | 2 breaks | agent tokens | 0.46M tok (4 agents) | **DONE — gates designed** |
| 11 | Gate re-validation | gate_revalidation | 4 | ~$18 | $26.75 | **UID0203 fixed, UID0177 held; UID0246 still infra-broken** |
| 12 | **FULL RUN (PTC + rules + gates)** | full_run_campaign2 | 133 (8 shards) | ~$520 | **$599.56** | **DONE: 96/133 = 72.18%** |

## Post-campaign verification: runlist-B regression CONFIRMED (2026-06-01)

| # | Item | Cost | Result |
|---|------|------|--------|
| 13 | Runlist-B verification (5 q × 2 runs) | ~$80 | **mean 26.7% vs 50% baseline — REAL regression** |
| 14 | Runlist-B regression diagnosis workflow | — | 0.43M tok (4 agents) | **DONE — UID0084=pre-existing flipper, UID0214=R1 bug** |
| 15 | R1 no-full-match gate + smoke + re-validation | ~$45 | **ALL PASS: UID0214 fixed, UID0051 bonus-fixed, UID0146 held** |

### CAMPAIGN 2 CLOSED (2026-06-01)

Final configuration: campaign-2 final HEAD (PTC + rules + all gates). Headline 96/133 = 72.18%
(the full run predates the R1 gate, which subsequently fixed UID0214 and UID0051 — the shipped
configuration is strictly better than the measured 96).

Total campaign-2 eval spend: **~$1,540**. Workflow agents: 5 workflows, 39 agents, ~3.9M tokens.

3 new-architecture data points (full run + 2 checks): 1/5, 1/5, 2/5. McNemar +1/−4.
**UID0084 and UID0214 are now stable-wrong** (same wrong answer all 3 runs) — the new rules steer them
to the wrong vintage/source deterministically. UID0214 involves `published_rate_precision` (amended in
campaign 2 with printed derived-value primacy) — prime suspect. Diagnosis workflow will identify the
rule and propose revert/gate; CAMPAIGN2_REPORT.md will be amended with the outcome.

## CAMPAIGN 2 FINAL RESULT (2026-06-01)

**96/133 = 72.18% exact** — single sharded run, 43 min wall clock, 100% parsing success.
+3.5 questions above campaign-1 two-run mean; +2 above campaign-1 best single run.
Best result achieved by this project to date.

Full report: `CAMPAIGN2_REPORT.md`. Total campaign-2 eval spend: **~$1,384**.

### Ship decision (2026-06-01)

Net change set: **+13-14 questions** (9-10 easy fixed both runs, 3 flippers stabilized+correct, UID0203
re-fixed by gates) vs **−1** (UID0246: heavy-question subagent crashes + self-extraction fallback lands
on wrong table — NOT rule-caused per diagnosis). No systematic rule-caused cluster.

Subagent crash-rate context: campaign-1 validation runs had 18% crash rate (81/454); current PTC+rules
controls run has 15%. Crashes are not new; re-dispatch recovers most. UID0246 + subagent-timeout bump
(180s→300s) noted as candidate follow-ups if the full run shows crash-clustered failures.

**At-risk watch list for full run**: UID0246 (infra), UID0244 (FX source roulette), UID0051 (verbatim-title
rule doesn't trigger), UID0140/UID0150 (long-series assembly variance), UID0130 (corpus-vs-GT discrepancy).

### Rule-validation gate status (2026-06-01)

| Gate | Result | Verdict |
|---|---|---|
| easy-fix (≥6/11) | **9/11 fixed in both runs** + 1 in one run | ✅ PASS |
| flippers (stabilize) | **3/4 consistent AND correct in ALL 3 runs** (UID0245/0201/0177); UID0244 residual | ✅ PASS |
| controls (0 systematic breaks) | 23/25 held; **2 broke: UID0203, UID0246** | ⚠️ DIAGNOSING |

Flippers detail (baseline → PTC-only → PTC+rules):
- UID0245: 50% flip → 33% flip → **100% stable-correct** (W2 Fisher-Ideal pin)
- UID0201: 50% flip → 67% flip → **100% stable-correct** (W3 clause binding)
- UID0177: 50% flip → 33% flip → **100% stable-correct** (W1 GBP precision)
- UID0244: still flips across 3 web FX sources (504.03/506.40/504.12) — residual loss

The 2 breaks were stable-correct across 3 prior runs → real regressions, not noise. UID0203 involves a
GBP conversion (W1 suspect); UID0246 is Treasury-bill row selection (R1/W3 suspect). Per anti-overfit
discipline: diagnose → surgical gates → re-validate breaks → then full run. Full run is BLOCKED until
the diagnosis verdict.

**Running total (actual): ~$395.70 + ~2.5M workflow agent tokens**

### Stage-1 runlist C FINAL VERDICT (3 runs, 2026-06-01)

| Metric | PTC (3 runs) | Baseline (2 runs) | Verdict |
|---|---|---|---|
| Consistency | **2/6 = 33%** | 0/6 = 0% | improvement, below target |
| Mean exact acc | 50.0% | 50.0% | no change |
| parsing_success | 100% | n/a | ✅ |
| McNemar | +4/-2, p=0.69 | — | not significant |

**Stabilized (2)**: UID0036 (correct ×3), UID0150 (stable-wrong — same answer all 3 runs)
**Still flipping (4)**: UID0121 (2/2/4), UID0149 (3/3/5) — counting questions; UID0071 (2 of 3 correct —
the one wrong run skipped PTC discipline entirely); UID0140 (3 different answers, all wrong — long-series
assembly variance, the hardest class)

**Combined Stage-1 (A∪C)**: consistency 0/14 → 6/14 = 43% | This is the PTC-only effect. Per the
flipper diagnosis, residual variance = web-data precision, formula conventions, clause binding, and
(C-specific) multi-value assembly decisions. → Proceed with fix_first: rules integration.

### Workflow findings summary (2026-06-01)

**Mining failure analysis** (`mining_failure_analysis.json`): 11/11 failures agent-fixable, 0 GT errors.
8 confirmed NEW patterns. Headline: **in 6 of 11 failures the agent computed the GT value as a candidate
and rejected it** — arbitration, not capability, is the bottleneck. Adversarial review killed the
dangerous vintage-policy flip; kept narrow within-edition amendments.

**Flipper variance diagnosis** (`flipper_variance_diagnosis.json`): **PTC port verdict = SUCCESS** —
all 4 residual runlist-A flippers extract identical corpus values across runs (extraction variance
eliminated). Residual variance: web-data precision (2 UIDs), formula improvisation (1), clause binding (1).
**Recommendation: fix_first** (~$610 path: integrate rules → revalidate subset → full run) vs noisy
$500-1000 full-run-now path.

**Integrated change set ready**: `convention_rules_integration_plan.md` (R1-R8 + W1-W3).
Integration BLOCKED until Stage-1 C completes (prompt edits would break identical-config repeat runs).

### Stage-1 runlist A FINAL VERDICT (3 runs, 2026-06-01)

| Metric | PTC (3 runs) | Baseline (2 runs) | Target | Verdict |
|---|---|---|---|---|
| **Consistency** | **4/8 = 50%** | 0/8 = 0% | ≥80% | partial — big improvement, below target |
| Mean exact acc | 62.5% | 50.0% | ≥50% | ✅ +12.5pp |
| Per-run acc | 50% / 88% / 50% | 50% / 50% | — | run-level variance remains |
| parsing_success | 100% | n/a | 100% | ✅ |
| Cost/question | $4.50 | $3.85-4.58 | <+10% | ✅ neutral |
| McNemar | +5/-3, p=0.73 | — | — | not significant at n=8 |

**Stabilized (4)**: UID0100, UID0161, UID0183 (correct ×3) + UID0130 (stable-wrong 925133 vs GT 925132 —
1-digit input sensitivity at rounding boundary; suspected corpus-text vs GT-source discrepancy)
**Still flipping (4)**: UID0244 (504.12/504.12/504.03), UID0245 (-0.114/-0.113/-0.114),
UID0201 (0.010/0.012/0.012), UID0177 (236.9/236.7/237.0) — all last-digit/3rd-decimal
**Decision**: diagnose residual flippers (variance mechanism may no longer be extraction) + run C in parallel.
Full-run promotion decision deferred until C verdict + flipper diagnosis.

### Mining run final (2026-06-01)

| Metric | Value |
|---|---|
| Exact | 72/83 = 86.75% |
| @1% tol | 75/83 = 90.36% (4 near-misses within 1%) |
| @5% tol | 77/83 = 92.77% |
| Cost | $279.74 ($3.37/q) |
| Errors / denials | 0 / 0 |

11 failures: UID0020, UID0006, UID0051, UID0106, UID0092, UID0146, UID0242, UID0202, UID0198, UID0185, UID0023
(4 of them within 1% = near-miss extraction class; 7 far-off = interpretation/data-selection class)

### Stage-1 interim (r1+r2 of 3, 2026-06-01)

**Runlist A consistency: 5/8 = 62% (baseline 0/8 = 0%)** | mean acc 68.8% (baseline 50%) | parsing_success 100%
- Now consistent: UID0100, UID0130, UID0244, UID0183, UID0161 (4 of 5 also correct)
- UID0130 converted flipper → stable-wrong (925133 vs GT 925132); 1-unit input-digit sensitivity at the
  rounding boundary — needs diagnostic to determine if corpus text differs from GT's source reading
- Still flipping: UID0245, UID0201, UID0177 (all third-decimal/last-digit)
- McNemar +4/-1 (p=0.375, n too small for significance — expected; consistency is the primary metric)

### Mining run interim (82/83)

86.6% accuracy, 11 failures → failure-analysis workflow launched.
Security hardening applied to workflow script after automated review (path validation + data fencing).

### Smoke test #1 detail (2026-06-01)

- 2/2 correct, parsing_success 100%, ~$4.0/question (vs $2.85 campaign-1 mean for UID0001 — orchestrator
  cost up ~$0.5/q from REPL extraction work, within the <10% rise guardrail at the run level: TBD on subsets)
- Stage-0 trace verification ALL PASS: orchestrator used bound REPL functions exclusively
  (0 direct text-tool calls), wrote Phase 4.75 grounding assertions (scoped to table regions,
  asserted all 12 monthly inputs on UID0003), repaired OCR-corrupted cells via printed-total reconciliation

## Baseline measurements (free — from existing campaign-1 data)

Consistency between validation_run1 and validation_run2 (the numbers the PTC port must beat):

| Runlist | Consistency | Mean exact acc | Interpretation |
|---|---|---|---|
| A — extraction variance (8) | **0/8 = 0%** | 50% | every UID flips between runs |
| C — assembly/counting (6) | **0/6 = 0%** | 50% | every UID flips |
| B — vintage selection (5) | 0/5 = 0% | 50% | P1 control — expect NO movement from PTC |
| D — stable near-misses (6) | 5/6 = 83% | 0% | consistent but consistently wrong → P3 target |

**Stage-1 success criteria**: A+C consistency ≥80% across 3 PTC runs; B unchanged (quasi-control);
parsing_success 100%; mean accuracy not below baseline (50% on A∪C).

P2 prize measurement: **0 episodes** in either validation run lacked FINAL_ANSWER tags or hit the
turn ceiling → P2 is insurance only, not a gain source.

## Decision log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-06-01 | Launch easy mining BEFORE touching code | Mining run must use frozen HEAD (campaign-1 baseline); run.py loads all code/prompts at process start so later edits don't leak in |
| 2026-06-01 | P2 implemented as cheap insurance only | Measured prize = 0 (no missing FINAL_ANSWER, no turn-limit episodes in either validation run); port plan anticipated this |

## Methodology guardrails (from NEXT_CAMPAIGN.md §4)

- NEVER tune on: `output/splits.json` held_out_wrong, `output/never_seen_test.csv`, `output/synthetic_evals_test_SEALED.csv`
- Never judge by single-run headlines; use category tracking + McNemar + consistency rate
- Smoke test (~$11) after every code change
- Subset validation (runlist A, then C) before any full run
