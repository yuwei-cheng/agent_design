# Campaign 4 — Overnight Autonomous Window Report (2026-06-11)

> Everything below ran unattended under the approved $2,500 ceiling. Spend: ~$2,490.
> Branch `ali/campaign4-kit`, all work committed and pushed through `809c07d`+.

## Decisions waiting on you (everything else is done)

1. **Competition-day model.** Fable-high beat opus on every axis that matters for the cup
   (see table). Recommendation: **switch `OFFICEQA_MODEL=claude-fable-5`,
   `OFFICEQA_EFFORT=high` for competition day**, after one cheap validation: a 1-round cup
   rehearsal on Fable-high (~$110) to confirm pacing/runner behavior on the new model, plus
   ideally a second Fable-high full run (~$875) for an agreement measurement. Neither fit the
   overnight ceiling.
2. **Send `KIT_BUG_REPORT.md` to the operators** (4 verified bugs, patches included). Ready to go.
3. **Fable-low full run** (~$850): killed early to protect required-work budget. Its probe
   record (14/15, every question under 9 min, $6.42/q) stands if you want the full-set data.

## Headline numbers

| Run | Score | Notes |
|---|---|---|
| Confirmation r1 (round-1 rules) | **101/133** | ties project best; all 3 rule targets correct |
| **Confirmation r2 (all 9 rules)** | **102/133** | **new opus best**; 9/10 rule targets correct |
| r1↔r2 agreement | **92%** (122/133) | campaign-3 baseline was 84% — flip-hardening is real |
| Both-runs-correct floor | **96** | campaign-3 floor was 93 |
| **Fable-high full run** | **102/133** | new overall best; pre-round-2 rules (same set as r1) |
| Fable probe (15q) | low 14/15 · high 15/15 · max 13/15 | max eliminated (4/15 over 900s, $12/q) |

## The model comparison (competition lens)

| | opus-4-8 max | **fable-5 high** |
|---|---|---|
| Full-run score | 101-102/133 | 102/133 |
| p50 / p90 / max latency | 444 / 930 / 1502s | **367 / 727 / 1136s** |
| Questions >900s (window risk) | ~12-16 | **4** |
| Errors / parse failures | 0 / 0 | 0 / 0 |
| Cost per full run | ~$310 | ~$875 |

Accuracy is within noise of each other; the latency distribution is not — Fable-high cuts
the 900s-window casualty class from ~12% to 3%, which is the single remaining structural
loss mode at competition time. Cost triples, irrelevant for one competition day.
Caveats: n=1 full run (no agreement measurement yet); rules were tuned on opus literalism
but transferred cleanly (Fable gains included five of the six flippers opus dropped).

## Round-2 rules: all six landed and gated

Drafted from the disagreement list, adversarially verified (24 agents), judge-amended
(FX's par-reprint component severed pre-landing), then gated:

- **Targets: 7 of 8 deterministic-correct at 5/5 with byte-identical answers and rule text
  cited in every trace** (UID0244, UID0019, UID0237, UID0012, UID0005, UID0219, UID0018).
- UID0203 was a miner mis-bundle (statutory-debt question in the FX candidate): 0/5 with
  zero rule citations — unaddressed flipper, watch list, not a regression.
- Controls clean: 11/14 at 3/3; UID0062 improved; UID0101's 0/3 trace-cleared as
  pre-round-2 drift (byte-identical to its pre-rules failure; correct again in confirm r2).
- Confirm r2 residual: UID0244 missed once at 504.03 vs 504.12 with the rule cited —
  precision hair, 5/6 overall with the rule.

Cumulative campaign-4 rule wins: round-1 (UID0214, UID0113, UID0093) + round-2 above =
**10 flippers/deterministic-wrongs hardened**.

## Execution fixes (competition-critical, found by trace mining)

The practice round's 3 "wrong" answers were CLI auth failures (concurrent per-question
config dirs racing to rotate one OAuth refresh token → `invalid_grant`), submitted as
answers. Fixed three ways (commit `1403a0f`): fresh credential seeding per spawn,
budget-aware retries in `run_question.py`, error/empty results never submitted (preserves
the free first submission for the repair phase). Verified by stub round-trip.

## Closed questions

- **Citations extractor: do-not-build** (NEXT_CAMPAIGN Priority 3). All 10 remaining survey
  targets verified deterministic-wrong with non-extraction root causes (arbitration/
  interpretation; UID0155 computes the GT and rejects it by rule). Expected gain ~0 against
  ~25 currently-correct questions of regression surface.
- **Effort=max on Fable: eliminated** (slower, pricier, less accurate — overthinking).
- **Corpus defect found**: 2016_06 FCP-II-1 yen weekly rows are corrupted in the parsed
  corpus (duplicate Oct-2015 block); the FX rule carries an escape hatch for it.

## Dress rehearsal: COMPLETE — competition-ready

All 133 questions through the full cup stack, nine 900s rounds, 15-way concurrency,
final rule set, auth fixes, repair loop:

- **100/133 (75.2%) under full competition constraints** — within noise of the
  unconstrained confirmation runs (101/102). The window cost is essentially gone.
- **Zero late rejections** — every submission landed inside its window.
- **Zero auth/error failures across all nine rounds** (the practice round had 3 in one
  round before the fixes).
- **Repair loop earned +4**: 11 repairs submitted, 4 converted to CORRECT. Raw first-pass
  was ~96; repairs closed the gap to 100. Token budgeting held (one round spent all 3,
  most had spares).
- Round-by-round: 14,12,10,12,9,11,11,13 of 15; 8 of 13.

The system is competition-ready on the default opus config. Fable-high would start from
the same stack with a strictly better latency margin.

## Watch list (carried forward)

UID0203 (flipper, mechanism unmined), UID0101 (drift, -292.57 scaling miss), UID0244
(precision tail), UID0121/UID0130 (chart/GT-boundary), UID0194 (deterministic-wrong,
interpretation).

## Morning session addendum (user-approved runs)

- **Fable-high run 2 (final 9-rule set): 103/133 — new all-time best.** Agreement vs its
  run 1 on the 125 non-rule-target questions: **98%** (opus: 92%; campaign-3: 84%). All
  seven round-2 rule targets correct on Fable — the rules transfer across models.
- **Fable cup-validation round: 15/15**, all first-pass, zero repairs, all submissions in
  by T+477s of the 900s window. Competition limits check: every constraint met with margin
  (payloads accepted, tokens unspent, zero errors/refusals across ~326 Fable question-runs).
- **Held-out generalization with all nine rules**: sealed synthetic **17/17** (no change);
  unseen real **24/30** vs 27/30 at campaign-3 HEAD — all three losses trace-verified
  rule-free (zero citations of any new rule; miss shapes are rounding/sign/unit-scale
  flips, the standard convention-variance classes). No rule-caused regression on unseen
  data. Optional: ×3 repeats (~$210) to tighten the point estimate.
- **Kit bug provenance (git history)**: `cup_kit/` was modified by exactly one commit
  ever — the team's initial import — so the three code bugs are the organizers'. The
  missing-`tests/` item is likely OUR repo packaging (the team's pre-commit .gitignore
  excludes `tests/`); the report now says to diff the original kit archive first.
- **Final competition config recommendation**: `OFFICEQA_MODEL=claude-fable-5`,
  `OFFICEQA_EFFORT=high`, pacing thresholds unchanged (tuned on opus's slower turns →
  conservative for Fable). Optional belt-and-braces: full 9-round Fable rehearsal (~$950).
- Harness footgun fixed in docs: zsh does not word-split unquoted `$VARS`, and `run.py`
  exits 0 with "Done. 0/0 correct" when `--uids` matches nothing.

## Spend ledger (window)

Probe $387 · confirm r1 $310 · Fable-high full $875 · gating A ~$95 · controls B ~$100 ·
confirm r2 ~$310 · rehearsal ~$300 · Fable-low (killed) ~$20 → **~$2,400 + workflow tokens**
(offline workflow 0.3M, rules round-2 2.7M).
