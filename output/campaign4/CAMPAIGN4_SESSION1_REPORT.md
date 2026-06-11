# Campaign 4 — Session 1 Report (2026-06-11)

Branch `ali/campaign4-kit`. Scope: integrate officeqa-cup-kit-v0.1.5, optimize within its
constraints (timing/latency, resources), and execute the deferred quality work — all per
`CAMPAIGN4_KIT_PLAN.md` (read that first for the evidence base).

## Results

| What | Outcome |
|---|---|
| Kit scorer migration risk | **Zero** — audited all 399 historical scorings, no breaks (campaigns 1-3 formatting already kit-compliant) |
| Rule revivals (adversarial pipeline) | 3 landed / 1 killed. **UID0214: 0/2 → 3/3** (56,117.5). **UID0113: 0/2 → 3/3** (-17.69). **UID0093: 1/2 flipper → 3/3**, entry cited in every trace |
| Gating | 9 fix/controls ×3 + 13 misfire probes ×1; all 4 control misses trace-verified rule-free (zero citations of new text; all pre-existing wrongs/flippers) |
| Practice round (15 q × 900s, full cup stack) | **11/15, zero window misses** (baselines without any window: 15/15 and 12/15) |
| Eval-path safety | Smoke 2/2 unchanged; all pacing code is competition_mode-gated, dormant in run.py |
| Expected headline effect | +2 deterministic (UID0214, UID0113) on the 101/133 best → ~103; floor up via UID0093 + flip-control |

## What was built

**Competition runner** (`officeqa-cup-kit-v0.1.5/reference_agent.py` rewrite + new
`agent/run_question.py`): env-driven paths; round-orphaning fixed; per-uid stderr logs;
WS-reconnect bookkeeping (no re-solves, no token burn); submission hygiene (clip to last
FINAL_ANSWER block, neutralize "unable to determine" [kit auto-zero], source_docs from cited
bulletins, path-safe uids); **submit-then-repair** using the kit's immediate per-submission
verdicts + 3 tokens/round (alternate list-format resubmit first — recovers UID0120-class —
then hinted re-solves, local token accounting because the practice server's pool never
decrements due to its no_op aliasing bug); hard salvage timer at deadline−35s with bounded
reformat (fired once in the practice round, landed a formatted submission 13s before close).

**Deadline pacing hardening** (`agent/agent.py`, competition_mode-gated): subagent budgets
end before the critical window (remaining − 180 − 20), refusal below 45s (was: 15s-floor
zombie spawns possibly past the deadline), re-check at semaphore acquisition; critical
120→180s; partial subagent findings salvaged on timeout (49% of web subagents died at the
timeout with their findings discarded and an empty py3.13 error string); subagent prompts
carry their budget + incremental-reporting instruction; PDF tools genuinely gated at
critical (prompt claims now truthful); clamp keys on competition_mode (was half-active on
deadline_ts alone).

**Prompt competition section**: claims match enforcement; warning-stage verification
compression (4.5 + 4.75 in one turn; 4.6 arbitration never skipped); same-turn finalization
at critical; "unable to determine" banned.

**Rules landed** (full evidence in `rule_revival_results.json`): R-SCOPE sibling-panel
amendment (judge severed the cross-table extension after the break-finder proved its premise
corpus-false and that it would sacrifice UID0093); R-PCTSCALE+averaging bundle (geometric-mean
carve-out added for UID0148); UID0093 table-family entry (CM-I-4 instrument-column ban,
era-numbering fix, currency-component exclusions). R-SWEEP-MULTIPERIOD killed: judge verified
from C48max traces that the existing beyond-window trigger already fires on UID0036's
failures — amendment could not flip the target.

## Practice-round detail (the competition rehearsal)

15-way concurrency, one 900s window: 12 first-pass answers in by T+370s; runner yielded to
repairs at T+570s (330s reserve); 3 stragglers all submitted in-window (last at T+867s);
3 repair re-solves ran concurrently — one reproduced its answer (token saved), two changed
answers (tokens spent, both still wrong — repairs are +EV on coin-flips, not guaranteed);
ended 11/15 with 1 token left. Misses: UID0005 (slow flipper whose natural runtime ~1100s
exceeds any 900s window), UID0004/UID0015/UID0019 (ordinary flip noise; 0019 was the late
straggler). One TIME_LIMIT gate refusal; zero pacing events on fast questions.

**Decision: keep effort=max on competition day.** Windows are met with pacing; the
pre-validated effort=high downgrade stays in reserve (set `OFFICEQA_EFFORT=high`) if live
rounds ever show first-pass salvage firings.

## Competition-day runbook

```bash
cd officeqa-cup-kit-v0.1.5
export CUP_BASE_URL=...   CUP_TEAM_TOKEN=...
# optional: OFFICEQA_TRACE_DIR=... OFFICEQA_EFFORT=high
python3 reference_agent.py
```

Pre-day checklist: `python3 scripts/bootstrap_env.py`; re-verify live semantics the practice
server is known-lenient on (token enforcement, rate limits, round count/length — README says
6×15×900s, the kit's own real_questions.json has 9 rounds); confirm `claude` CLI auth.

## Known kit bugs to report to the operators
1. `practice_server.py` resubmit-token pool never decrements: `prior` aliases the live
   submissions list, so `prior[-1]` is the just-appended record and every resubmit is a
   "no_op" (`_validate_submit` also never returns `no_tokens`). Practice is leniency-biased.
2. Rejected responses hardcode `tokens_remaining=0`.
3. README's `python -m pytest tests/` — `tests/` is gitignored/absent in the team checkout.
4. The WS endpoint accepts the bearer token as a `?token=` query parameter (fallback in
   `practice_server.py`). Harmless on the loopback practice server, but if the live cup
   shares this code path, team tokens can leak into proxy/access logs — the kit's own
   client never uses it (header auth only), so the fallback looks droppable server-side.

## Costs (this session)
Eval smoke ~$5 · competition smoke ~$5 · gating 40 question-runs ~$95 · practice round
(15+3 solves) ~$42 ≈ **$150 API** + ~2.4M workflow tokens (understanding + rule pipeline).
