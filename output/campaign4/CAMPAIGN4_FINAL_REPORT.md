# Campaign 4 — Final Report (2026-06-11)

> The single entry point for campaign 4. Detail lives in: `CAMPAIGN4_KIT_PLAN.md` (plan +
> evidence base), `CAMPAIGN4_SESSION1_REPORT.md` (competition stack build),
> `OVERNIGHT_REPORT.md` (parallel eval window), `compliance_audit_results.json` (rule-by-rule
> audit), `rule_revival_results.json` + `rules_round2_results.json` (adversarial rule
> pipelines), `KIT_BUG_REPORT.md` (operator bug report, internal use).

## Headline numbers

| Metric | Campaign-3 close | **Campaign-4 close** |
|---|---|---|
| Best full run (default opus-4-8 config) | 101/133 | **102/133** |
| Best full run (claude-fable-5, effort=high) | — | **103/133 (77.4%) — project best** |
| Run-to-run agreement | 84% | **92% (opus) / 98% (fable, non-target qs)** |
| Both-runs-correct floor | 93 | **96** |
| Held-out real set (30q, ×3) | 27/30 (single run) | mean **25.3**, floor 23 — statistically unchanged, zero rule regressions |
| Sealed synthetic (17q) | 17/17 | **17/17** |
| Full competition simulation (9 rounds × 900s), opus | — | **100/133, zero late submissions, zero failures** |
| Full competition simulation (9 rounds × 900s), **fable-high** | — | **111/133 (83.5%), zero late, zero failures, zero salvage firings** |
| Cup-stack validation (fable) | — | **15/15** with 7 min window to spare |
| Questions >900s unpaced (window-risk class) | ~12-16 | **4-6 on fable-high** |

Rules: **10 flippers/deterministic-wrongs hardened** across two adversarially verified
rounds (UID0214, UID0113, UID0093; UID0244, UID0019, UID0237, UID0012, UID0005, UID0219,
UID0018) — every target 3/3 or 5/5 with the rule cited in-trace, every control miss
trace-cleared as rule-free.

The fable-model 9-round rehearsal completed at **111/133 (83.5%)** — rounds 15,13,15,13,
10,11,11,13 of 15 and 10 of 13 — with zero late submissions, zero auth/error failures,
and zero salvage-timer firings (every question finished naturally inside its 900s
window). Repairs converted 8 of 16 resubmissions (50%), though under the practice
server's per-round token rules; adjusted to the live rules (3 tokens total, ≤1/round)
the realistic equivalent is ~104-105/133. Note it ran one round-2 rule short of final
HEAD (launched mid-hardening); its first-pass strength (~103) matches the final-rules
eval runs.

## What worked, in plain terms

1. **Fixing coin-flips beat chasing new capability.** Most remaining errors weren't
   questions the agent couldn't solve — they were questions it solved correctly in one
   run and not the next, because two defensible interpretations existed (which table,
   which vintage, which unit convention) and the agent picked differently each time.
   We listed every question where two identical runs disagreed, diagnosed the exact
   fork in the reasoning from the traces, and wrote a short rule settling that fork.
   Ten questions went from coin-flip or always-wrong to correct in every run. This is
   why agreement rose 84%→92-98% — the score got *predictable*, not just higher.

2. **Every rule had to survive an attack before landing.** Each drafted rule was given
   to independent reviewers whose only job was to break it: find a real question the
   rule would damage, prove its premise wrong from the corpus, show it can't actually
   fix its target. Out of 12 candidates, 2 were killed outright and 2 landed only
   after having a harmful component removed. The rules that survived landed with zero
   regressions on dev, controls, and the held-out sets. Unverified rules are how past
   campaigns lost points; verification is cheap by comparison.

3. **Never trust a symptom without reading the trace.** Three "wrong answers" in the
   first practice round turned out to be auth failures submitted as answers — an
   infrastructure bug, not a reasoning bug. Two apparent rule regressions turned out
   to cite no rule text at all (ordinary variance). The discipline "if the trace
   doesn't cite the new rule, the rule didn't cause it" repeatedly prevented us from
   reverting good changes or shipping wrong fixes.

4. **Time-boxing was solved by budgeting, not speed.** We didn't make the agent faster;
   we made it stop retrieving early enough to always finish: retrieval budgets that end
   before a reserved finalization window, partial results salvaged instead of
   discarded, and a last-resort timer that submits the best formatted answer ~45s
   before the deadline. Result: zero missed windows across a full simulated
   competition, versus a projected ~12% of questions lost.

5. **The scoring feedback loop is worth points.** The cup tells you wrong-or-right the
   moment you submit. The runner uses that to retry failed questions for free and to
   spend the (3 total) resubmit tokens on its most-likely-fixable wrong answers —
   worth roughly +1 to +1.5 under the live token rules.

6. **Assume the practice server lies.** The practice kit diverged from the live rules
   in ways that would have cost real points (tokens reset per round in practice but
   not live; practice never rate-limits; practice always scores instantly). We audited
   every kit rule under the assumption "live may differ", hardened the runner for each
   divergence, and asked the organizers when the stakes were high — which is how the
   token rule got caught.

7. **Spend on measurement before spending on builds.** A free offline audit showed our
   answers already satisfied the stricter cup scorer (no work needed). A $250 fifteen-
   question probe eliminated one model configuration and justified the full runs. A
   trace re-analysis killed a planned extractor build that would have cost ~$170 plus
   permanent per-run cost for ~zero gain.

## Competition-day configuration (the deliverable)

```bash
cd officeqa-cup-kit-v0.1.5
export CUP_BASE_URL=...            # from operators
export CUP_TEAM_TOKEN=...          # from operators
export OFFICEQA_MODEL=claude-fable-5     # recommended (see model decision)
export OFFICEQA_EFFORT=high
python3 reference_agent.py
```

Optional knobs (defaults are correct per current knowledge):
- `OFFICEQA_REPAIR_MODE` auto|always|never — auto self-detects whether live in-round
  verdicts are trustworthy; set explicitly if the operators clarify scoring behavior.
- `OFFICEQA_TOTAL_ROUNDS` (default 6, organizer-confirmed) and
  `OFFICEQA_TOKENS_PER_ROUND` (default: ≤1/round, uncapped final round).
- `OFFICEQA_TRACE_DIR` for traces; `OFFICEQA_REPAIR_WINDOW_SECONDS` (330).

**Pre-day checklist**: `python3 scripts/bootstrap_env.py` · verify `claude` CLI auth ·
do NOT manually dashboard-submit while the agent runs (supersede risk; or set
`OFFICEQA_REPAIR_MODE=never`).

## Organizer-confirmed rules (Slack, 2026-06)

1. **Resubmits: 3 for the WHOLE competition** (practice server's per-round reset is a
   tester-kit convenience). Runner keeps a competition-wide pool, ≤1 spend/round,
   uncapped in the final round. This caps realistic repair upside at ~+1 to +1.5.
2. **6 rounds** × 15 questions × 900s windows (= the README; `real_questions.json`'s 9
   rounds is just the benchmark packaged for practice).

Still unconfirmed (ask if the chance arises): live in-round verdict honesty (drives
repair value), `/v1/submit` rate-limit parameters, warmup/challenge round existence and
whether they count (if warmups exist: never spend a token there —
`OFFICEQA_TOKENS_PER_ROUND=0` for that round would need operator timing, or just rely on
the ≤1/round cap).

## The model decision

claude-fable-5 at effort=high vs the opus-4-8 max default: equal-or-better accuracy
(102/103 vs 101/102), far better window profile (p90 727-748s vs 930s; 4-6 questions
>900s vs 12-16), 98% run agreement, zero errors/refusals in ~460 question-runs, 15/15
through the cup stack. Cost ~3× per question — irrelevant for one competition day.
Effort=max was eliminated (slower AND less accurate — overthinking); effort=low is the
emergency fallback (14/15 probe, every question under 9 minutes).

## What was built (component view)

1. **Competition runner** (`reference_agent.py` rewrite + `agent/run_question.py`):
   submit-then-repair with verdict-trust gating, competition-wide token budget,
   restart rehydration from `/v1/team/status`, tolerant WS event handling, transport
   retries with pending-submission recovery, salvage timer, credential seeding +
   auth-failure retries, submission hygiene (single-line FINAL_ANSWER extraction
   robust to stray tags, never-empty source_docs, non-whitespace reasoning padding,
   thousands-separator-aware list-format repair).
2. **Deadline pacing** (`agent/agent.py`, competition_mode-gated, dormant in evals):
   retrieval budgets end before the critical finalization window, sub-45s dispatches
   refused, partial subagent findings salvaged on timeout, PDF tools gated at critical.
3. **Nine arbitration rules** through the adversarial pipeline (draft → break-finder →
   fix-verifier → judge → ×3/×5 repeats gating with trace-citation verification).
4. **Compliance audit**: 84 kit rules verified compliant; 6 blockers + 12 should-fixes
   found by a 57-agent adversarial audit and fixed (all in the live-vs-practice
   divergence class).

## Closed questions

- Citations extractor: **do-not-build** (all 10 remaining survey targets are
  arbitration/interpretation failures, not extraction; ~0 expected gain vs real
  regression surface).
- 2-run agreement protocol at competition time: impossible under round windows;
  replaced by single-pass + repair. Remains the eval instrument.
- Practice-server bugs (token aliasing, hardcoded tokens_remaining=0, `?token=` WS
  auth): documented in `KIT_BUG_REPORT.md`; runner is immune to all three.

## Watch list (carried into competition)

UID0203 (flipper, mechanism unmined — was mis-bundled in round 2), UID0101 (drift,
-292.57 scaling miss), UID0244 (precision tail, 5/6 with rule), UID0121/UID0130
(chart/GT-boundary), UID0194 (deterministic-wrong, interpretation), UID0182 (single
fable flip). Unseen-set flippers: UID0038/0082/0091/0127 (convention variance —
exactly the repair loop's target class).

## Campaign cost

Evals ~$4,100 (probe + 2 opus confirms + 2 fable fulls + 2 rehearsals + cup rounds +
gating + unseen ×4) · workflow tokens ~10M across understanding, two rule pipelines,
offline analysis, and the compliance audit.
