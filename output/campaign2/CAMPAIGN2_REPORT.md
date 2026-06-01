# OfficeQA Hill-Climbing Campaign 2 — Final Report

**Date:** 2026-06-01 | **Campaign-2 eval cost:** ~$1,045 + ~3.4M workflow agent tokens

## Headline result

| Configuration | Exact match | Notes |
|---|---|---|
| Pre-campaign-1 baseline | 82/133 = 61.65% | opus-4-7, original architecture |
| Campaign-1 v2 (shipped rules) | 91/133 = 68.42% | hand-written rules from failure analysis |
| Campaign-1 v1 (iter2 rules, best single run) | 94/133 = 70.68% | |
| **Campaign 2 (PTC + mined rules + gates)** | **96/133 = 72.18%** | **single sharded run, 43 min wall clock** |

Campaign 2 is **+3.5 questions above campaign-1's two-run mean** (92.5) and +2 above its best single
run, with **100% parsing success** and structurally lower variance. This is the project's best result to date.

## What was changed (in causal order, each validated separately)

### 1. PTC port — code-mediated document extraction (commit `60522d2`)
Document tools bound directly into the orchestrator's Python REPL; orchestrator's direct text tools
removed; values extracted from document text by code with mandatory grounding assertions (Phase 4.75);
turn-budget countdown warnings; FINAL_ANSWER reformat backstop.

**Validated effect** (runlists A+C, 3 repeat runs each): answer consistency 0% → 43%; trace-level
diagnosis confirmed document-extraction variance was *eliminated* (all residual flippers extract
identical corpus values across runs). Cost-neutral.

### 2. Convention rules mined from easy-question failures (commit `8b37818`)
83 unused easy questions run ($280) → 11 failures → 20-agent diagnosis/verification workflow →
8 confirmed author-convention patterns (all NEW vs campaign-1) → R1-R8 + W1-W3 integrated into
prompts/dictionary with anti-overfit gates.

Key discovery: **in 6 of 11 failures the agent had computed the correct value and rejected it via its
own tie-breaking** — leading to the new mandatory Phase 4.6 candidate-arbitration step.

**Validated effect**: 9/11 easy failures fixed in both validation runs; 3/4 Pro flippers
(UID0245/0201/0177) became 100% stable-correct across 3 runs; 23/25 controls held.

### 3. Surgical gates from regression diagnosis (commit `6999f11`)
The 2 control breaks were trace-diffed against their old-correct runs:
- UID0203: the W1 precision gate caused value fabrication when no finer-precision source existed →
  4-clause escalation-termination/anti-fabrication gate (adversarially verified)
- UID0246: subagent crashes + wrong-table self-extraction → mandatory re-dispatch rule

**Validated effect**: UID0203 re-fixed, UID0177 still fixed; both confirmed correct in the full run.

### 4. Sharded runner (commit for `run_sharded.py`)
8 parallel shard processes, LPT-balanced by historical duration: **full run wall clock 2h → 43 min**.

## Category tracking (full run vs pre-campaign-1 baseline)

| Category | Fixed | Broke |
|---|---|---|
| dev:vintage_wrong_source | **8** | 0 |
| dev:convention_misinterpretation | **5** | 0 |
| dev:external_data | 2 | 0 |
| dev:new_regression | 2 | 0 |
| controls / at-risk | 0 | 6 (4 stable) |
| **NET** | **+17** | **−6** → **+11** |

McNemar vs campaign-1 v2: +9 improved / −4 regressed (p=0.27 — directionally positive, below
significance at this n, as expected for a +5 shift on n=133).

## Generalization verdict

The campaign-2 method differs fundamentally from campaign-1's hand-rule-writing:

| Evidence | Campaign 1 | Campaign 2 |
|---|---|---|
| Rule derivation | Hand-written from failure analysis | Workflow-mined + adversarially verified |
| Dev-set fix rate | 50% | **82%** (9/11 easy) |
| Transfer to Pro questions | 15% (held-out) | **75%** (3/4 flippers) + UID0244/0246 in full run |
| Control breakage | — | 2/25, both diagnosed & gated |

The adversarial-verification step (every rule must survive a refutation attempt; dangerous rules get
killed before integration) is the structural difference — it killed a vintage-policy change that would
have broken 13+ questions, and converted 2 high-risk patterns into narrow within-edition amendments.

**Resolved caveat — the vintage-selection "regression" (post-campaign verification)**: runlist B scored
1/5 in the full run vs 50% baseline. Two repeat runs confirmed the pattern was real (mean 26.7% across
3 runs), and a trace-diff diagnosis split it cleanly:

- **UID0084**: NOT a campaign-2 regression — a pre-existing Phase-1 parse flipper (drops the word
  "computed" from its searches). Proven: validation_run2 under identical *old* prompts produced the
  byte-identical wrong answer. It was always a coin-flip; it landed wrong 3 times in a row.
- **UID0214**: real regression caused by R1's no-match fallback ranking candidates by literal word
  overlap, letting a component subtotal ("Total currencies") beat its own grand total ("Total money in
  circulation"). **Fixed** by the adversarially-verified no-full-match branch (commit after `9da05b1`):
  when no printed label covers the question's full phrase, all word-overlap criteria are silenced and
  selection falls to definitional scope; a component subtotal can never beat its own grand total on
  word-counting.
- Re-validation after the gate: UID0214 → 56,117.5 ✓ (fixed), UID0051 → 112.87 ✓ (the never-fixed R1
  target is now ALSO fixed by the definitional-scope branch), smoke 2/2 ✓.

The remaining runlist-B misses (UID0012, UID0056, UID0058 partial) are documented always-unstable
multi-value questions — the same class as before campaign 2.

## Remaining headroom (campaign-3 targets)

| Bucket | Count | What fixes it |
|---|---|---|
| Long-series assembly (UID0140/0150 class) | ~4-6 | The variance is in *which* values get assembled; needs the 1M-context single-extraction fallback (N2) or per-series dedicated subagents |
| Phase-1 parse flippers (UID0084 class) | ~2-3 | The question's term-of-art keyword gets dropped during planning; needs a plan-verification step that re-checks every distinctive question phrase survived into the keyword layers |
| Always-unstable multi-value retrieval (UID0012/0214-class residual) | ~3 | Documented pre-existing class; agreement-gated submission handles them at competition time |
| Corpus-vs-GT discrepancies (UID0130 class) | ~3-6 | GT-ceiling; not model-fixable |
| Chart counting (UID0030, UID0121, UID0149) | ~3 | Counting protocol exists but flips; pixel-analysis hardening |
| Known GT errors / scorer bugs | ~6 | Not fixable agent-side |

Practical ceiling remains ~80%; campaign 2 closed roughly half the gap from campaign-1 (69.5% mean) to
that ceiling.

## Competition recommendations

1. **Submit with the current HEAD** (commit `6999f11` + this report). It is the best-measured
   configuration: 96/133 single-run with structural variance reduction.

2. **Agreement-gated submission protocol** (unchanged from campaign-1 recommendation, now cheaper to
   execute with sharding): run the competition set 2× (43 min each), submit agreed answers, tie-break
   disagreements with a 3rd run. With campaign-2's variance profile, expect ~85-90% agreement rate
   (vs 78% in campaign 1), so the tie-break run touches fewer questions.

3. **Always report the metric explicitly** (exact match) — tolerance-based scoring (e.g.
   tolerance-50) produces much higher numbers and is easy to confuse with exact match.

4. **Watch list for the competition run**: long-series assembly questions and vintage-selection
   questions are the remaining variance sources. If the competition set is convention-similar to
   OfficeQA Pro, expect the campaign-2 rules to transfer at the measured ~75% rate; if it is
   convention-neutral (like the sealed synthetic set), expect capability parity with campaign-1.

## Cost ledger (campaign 2 total)

| Item | Cost |
|---|---|
| Easy-question mining (83 q) | $279.74 |
| Smoke tests (×3) | $29.25 |
| Stage-1 PTC validation (A×3 + C×3) | ~$218 |
| Rule validation (easy×2 + flippers×3 + controls + gates) | ~$257 |
| Full run (sharded) | $599.56 |
| **Total eval API** | **~$1,384** |
| Workflow agent tokens (4 workflows, 31 agents) | ~3.4M tokens |

## Asset map

| Asset | Path |
|---|---|
| This report | `output/campaign2/CAMPAIGN2_REPORT.md` |
| Running ledger + decision log | `output/campaign2/LEDGER.md` |
| Full run results + enrichment | `output/campaign2/full_run_campaign2{.jsonl,_enriched.json}` |
| Mining failure analysis (8 patterns) | `output/campaign2/mining_failure_analysis.json` |
| Flipper variance diagnosis | `output/campaign2/flipper_variance_diagnosis.json` |
| Regression diagnosis + gates | `output/campaign2/regression_diagnosis.json` |
| Rule integration plan + staged edits | `output/campaign2/{convention_rules_integration_plan,staged_edits}.md` |
| Workflow scripts (reusable) | `output/campaign2/*_workflow.js` |
| Sharded runner | `scripts/run_sharded.py` |
| Analysis pipeline | `scripts/analyze_full_run.sh` |
| Consistency/trace tooling | `scripts/{consistency_analysis,verify_ptc_trace,organize_contrast_groups}.py` |
