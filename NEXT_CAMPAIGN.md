# NEXT CAMPAIGN (4) — Start Here

> Kickoff brief for campaign 4. Written 2026-06-01 at the close of campaign 3.
> Read this fully, then dive into referenced docs as needed. Everything referenced is committed
> in this repo.

> **2026-06-11 UPDATE — campaign 4 is underway on branch `ali/campaign4-kit`; read
> `output/campaign4/CAMPAIGN4_KIT_PLAN.md` after this file.** The cup kit
> (`officeqa-cup-kit-v0.1.5/`) arrived and changed the picture: the competition runs in
> 15-question rounds with ~15-minute windows, so §3 Priority 0's two-full-runs-plus-tie-break
> protocol is IMPOSSIBLE at competition time (it remains the eval instrument). It is replaced
> by single-pass + submit-then-repair (the kit returns correct/wrong per submission immediately,
> 3 resubmit tokens per round — see the rewritten kit `reference_agent.py`). Of §3 Priority 1,
> three rules landed adversarially verified (R-SCOPE sibling-panel amendment, R-PCTSCALE bundle,
> UID0093 table-family entry — UID0214 and UID0113 are now deterministic-correct 3/3) and the
> UID0036 sweep amendment was killed by trace evidence. The UID0120 "unfixable" note in §2 is
> WRONG — see CLAUDE.md.

## 1. Where we are

| Metric | Value |
|---|---|
| **Best agent** | Current HEAD (opus-4-8 + campaign 1-3 rules) |
| **Best single run** | **101/133 = 75.94%** (confirmation run 2) — project-best result |
| 2-run measurement | 95 + 101 (mean 98); floor 93, ceiling 103, 84% agreement |
| Statistical significance | McNemar vs campaign-1: +15/−5, p=0.041 (first significant campaign) |
| Parsing success | 100% |
| Cost per question | $2.34 (~$310/full run) |
| Run-to-run variance | ~10-16 coin-flip questions; everything else deterministic |

Campaign-3 full report: `output/campaign3/CAMPAIGN3_REPORT.md`. Decision log: `output/campaign3/LEDGER.md`.

**THE CENTRAL LESSON OF CAMPAIGNS 2-3 (do not relearn this)**: arbitration/interpretation, not
capability or architecture, is the bottleneck. Every fixed question had the agent computing or locating
the correct value and rejecting it by rule. The fix is always a better rule — adversarially verified
before landing — never a bigger context, never a new architecture. Campaign-3's brief prescribed a
1M-context architecture as priority #1; trace evidence refuted it before implementation and prompt
rules fixed the target questions instead.

## 2. The headroom map (what's left to win)

Practical ceiling remains ~107-110/133 (GT errors + corpus-vs-GT discrepancies cap it). Current floor: 93.

| Bucket | Count | Fixable? | What fixes it |
|---|---|---|---|
| **Deferred rules with documented revival paths** | 4-6 | YES | See §3 priority 2. Each has a written revival path + the exact reason it was deferred |
| **Coin-flip questions** (the disagreement list) | ~10-16 | PARTIAL | Agreement-gated submission handles them at competition time; per-question hardening rules possible for some (UID0093-class table-selection, UID0036-class sweep depth) |
| Citations extractor targets | ~0-3 net | MAYBE | Design complete + API unblocked (`P1_P2_DESIGN.md`); the ~17 extraction-root-cause questions from the survey, minus those since fixed |
| Corpus-vs-GT discrepancies | ~3-5 | NO | GT-ceiling (note: UID0130 flipped CORRECT in run 2 — its boundary is softer than believed) |
| Known GT errors / scorer bugs | ~6 | NO | UID0120 et al. |

## 3. Campaign 4 plan (prioritized)

### Priority 0: Competition execution (whenever the set arrives) — THE PROTOCOL IS VALIDATED

The 2-run agreement protocol was dry-run in campaign 3 (the two confirmation runs). Execute exactly:

1. **Two sharded runs** (`scripts/run_sharded.py --out-dir output/campaign4`, ~41 min, ~$310 each)
2. **Submit the agreed answers** (expect ~84% agreement; 4-5 will be formatting-only variants — they
   score the same)
3. **Tie-break disagreements with a 3rd run of just those questions** (`run_repeats.py`); submit the
   majority answer, or the 3rd run's answer when all three differ
4. **Report exact-match explicitly** (tolerance-based metrics are easy to confuse with exact match)

Total cost ≈ $660-700. No code changes needed — do NOT touch the agent before the competition run.

### Priority 1: Deferred-rule revival (after competition, or before if time allows)

Each was deferred WITH a documented revival path — read it before starting:

| Rule | Target | Revival path | Where documented |
|---|---|---|---|
| R-PCTSCALE + averaging companion | UID0113 (-0.18 vs -17.69) | Needs BOTH the percent-scale rule AND the (begin+end)/2 averaging companion, verified as a bundle | `STAGE2B_INTEGRATION_PLAN.md` §4 |
| R-ASREPORTED | UID0204 (0.18 vs 0.17) | Promote Printed-figure tie-breaker #3 to enforced dictionary entry; target is a 38% flipper so gate on ×5 runs | `p0_regression_diagnosis_full.json` dispositions |
| R-SCOPE + R1-gate 4.8 re-validation | UID0182, UID0214, UID0051 | The campaign-2 R1 no-full-match gate has ZERO demonstrated effect on 4.8; re-validate it on 4.8 first, then amend with reporter-universe arbitration | `p0_regression_diagnosis_full.json` verification |
| P2-PLANCHECK (Stage III) | UID0084 (44% flipper) | Dictionary-anchored single-word check + table-title gate; gated on free offline G0 audit (`p2_plancheck_audit.py`) | `RULES_INTEGRATION_PLAN.md` Rule 4 |

### Priority 2: Coin-flip hardening (the new frontier)

The disagreement list IS the remaining error surface. Two diagnosed mechanisms:

- **UID0093-class (table-selection variance)**: the settlement rule works, but WHICH table gets selected
  upstream flips (TIC country-liabilities vs literal "Treasury liabilities"). Candidate fix: a
  table-family disambiguation entry for "liabilities owed by the U.S. [Treasury/Government] to <country>".
- **UID0036-class (sweep-depth variance)**: the multi-period rule fires correctly, but search subagents
  sometimes don't sweep far enough forward to find late restatements. Candidate fix: the prepared
  follow-up sentence in the Operational requirement (`STAGE2B_INTEGRATION_PLAN.md` §3.2 risk 5).

### Priority 3: Citations extractor (optional; design complete, unblocked)

`P1_P2_DESIGN.md` has the full design. Auth: standard Anthropic API credentials for the raw SDK
(see `citations_api_probe.py` header; a stale `ANTHROPIC_API_KEY` env var causes 401s — unset it).
The probe passed all checks.
Target: the extraction-root-cause questions from `long_series_question_survey.json` that remain wrong.
Expected net gain shrank during campaign 3 (several targets were fixed by rules) — re-run the survey
against the final HEAD before deciding to build.

### Explicitly do NOT redo (settled in campaigns 1-3)

1M-context single-extraction architecture (refuted by trace evidence) · more hand-written rules (use
adversarially-verified workflow-mined rules or nothing) · embeddings/rerankers · single-agent topology ·
removing web subagents · raw-PDF-first reading · thinking/effort changes (max ≈ high ≈ xhigh on accuracy;
max retained for comparability) · vintage-policy global changes (the rule-4b/4c/7 amendments are the
settled endpoint) · multi-word plan-verification assertions (refuted; zero discriminative power).

## 4. Methodology contract (unchanged, do not violate)

1. **Never tune on**: `output/splits.json` → `held_out_wrong`, `output/never_seen_test.csv`,
   `output/synthetic_evals_test_SEALED.csv`.
2. **Never judge a change by a single run's headline.** Campaign-3's two confirmation runs of identical
   code scored 95 and 101. Use: deterministic floor, agreement rate, McNemar, and subset validation ×3.
3. **Smoke test after every code/prompt change** (~$5 on 4.8):
   `python3 agent/run.py --output /tmp/smoke.jsonl --uids UID0001 UID0003 --concurrency 2 --trace-dir /tmp/smoke_traces`
4. **Targeted subset validation before full runs** — use `scripts/run_repeats.py` (parallel repeat runs).
5. **Every rule must survive adversarial verification before landing**: independent break-finder +
   fix-verifier agents; rules that fail get killed (campaign-3 killed R-PCTSCALE this way — it would
   have been net-negative).
6. **Trace-diff before attributing any regression** — check whether the wrong run cites the new rule
   text; "no citation → re-run, never revert."
7. **Keep the cost ledger** (`output/campaign3/LEDGER.md` shows the format).

## 5. Asset map

| What | Where |
|---|---|
| **This brief** | `NEXT_CAMPAIGN.md` |
| Repo instructions + constraints | `CLAUDE.md` |
| Campaign-3 full report (read first) | `output/campaign3/CAMPAIGN3_REPORT.md` |
| Campaign-3 ledger + decision log | `output/campaign3/LEDGER.md` |
| Rules integration plans (exact staged edits + revival paths) | `output/campaign3/{RULES_INTEGRATION_PLAN,STAGE2B_INTEGRATION_PLAN}.md` |
| P0 regression diagnosis (the 4.8-literalism analysis) | `output/campaign3/p0_regression_diagnosis{.md,_full.json}` |
| Citations extractor design + working probe | `output/campaign3/{P1_P2_DESIGN.md,citations_api_probe.py}` |
| **Sharded runner** (all multi-question runs) | `scripts/run_sharded.py --out-dir output/campaign4` |
| **Parallel repeat-run launcher** (subset validation) | `scripts/run_repeats.py` |
| Full-run analysis pipeline | `scripts/analyze_full_run.sh <name> output/campaign4` |
| Consistency/McNemar analysis | `scripts/consistency_analysis.py` |
| Frozen splits + sealed sets (NEVER tune on) | `output/splits.json`, `output/never_seen_test.csv`, `output/synthetic_evals_test_SEALED.csv` |
| The 2 confirmation runs (agreement baseline) | `output/campaign3/confirmation_full_{allrules,run2}.jsonl` |
| Campaign 1-2 history | `HILLCLIMBING.md`, `output/campaign2/CAMPAIGN2_REPORT.md` |

## 6. Cost expectations

| Item | Cost |
|---|---|
| Campaign 3 total (reference) | ~$1,490 eval + ~9.4M workflow tokens |
| Competition protocol (2 runs + tie-break) | ~$660-700 |
| Deferred-rule revival (4 rules, design + validation) | ~$300-400 |
| Coin-flip hardening | ~$150-250 |
| **Campaign 4 estimate (incl. competition)** | **~$1,100-1,350** |
