# Campaign 4 — Kit-Bound Optimization Plan

> Written 2026-06-11 on branch `ali/campaign4-kit`, after the ultracode understanding phase
> (5 parallel deep-readers; structured outputs in `output/campaign4/understand_phase.json`).
> Supersedes the parts of `NEXT_CAMPAIGN.md` that predate the cup kit's arrival.

## Ground truth established (evidence, not guesswork)

**Competition format (officeqa-cup-kit-v0.1.5):** rounds of 15 questions with fixed windows
(README claims 6×15×900s; the kit's own `real_questions.json` maps all 133 OfficeQA Pro UIDs
into 9 rounds — actual live format unconfirmed). Round never closes early. Submissions after
the window: rejected (`round_not_active`). 3 resubmit tokens per round (global pool, reset
each round); first submission per question free; **submit responses return correct/points
immediately** — repair-by-resubmit is part of the wire contract. No speed bonus (field exists,
hardcoded False, no scoring path). `ROUND_OPEN_DELAY_SECONDS=3` live ("3-2-1-Go"); rate
limiting exists live but not in practice server. Payload caps: answer ≤8192 chars, reasoning
100–200k (agent type only), ≤64 source docs ≤512 chars each.

**Kit scorer vs parent scorer:** kit is much stricter (single-line ≤250 chars gate, exact
number-count parity, no prose around numeric answers, exact text equality, unit-conflict
rejection, "unable to determine" auto-zero, takes LAST FINAL_ANSWER pair). **Audited all 3
full campaign-3 runs (399 scorings): zero breaks, zero gains** — campaigns 1-3 formatting
rules already produce kit-compliant answers. Currency quirk is FIXED in kit (`-$156.11`
parses correctly). **UID0120 is recoverable** (contrary to CLAUDE.md): submitting the
byte-identical no-space list format `44.00,231.52` scores 1.0 on both scorers — but a
blanket no-space rule would lose 4 other list questions (their GTs have spaces), so the fix
is a repair-loop alternate-format resubmit, not a prompt change.

**Latency (from 3×133 + 30 + 17 question traces, `output/campaign4/latency_per_uid.json`):**
best run p50 444s / p75 665s / p90 930s / max 1502s. 10-20% of questions exceed 900s,
20-28% exceed 720s — measured at 56-way concurrency (upper bound vs competition's 15-way).
Tail drivers: sequential subagent waves (50-80% of wall), 100-320s effort=max ingest turns,
133s mean pre-dispatch ritual, 35-475s repl grounding. **Slow correlates with wrong** (11/16
of >900s questions in the best run were wrong anyway) — deadline cutoffs cost less accuracy
than the miss fraction suggests. Web subagents: 49% die at the 90s timeout (silent timeouts
of still-working sessions, stderr logs empty — not crashes); their partial findings are
currently discarded.

**Time-aware implementation (team's commit, adversarially reviewed):** sound skeleton
(stage machine, one-shot stage warnings, entry gates on `fetch_url` + `run_parallel_subagents`,
timeout clamping; default-off verified safe for evals). High-severity gaps: (1) system prompt
overclaims gating (PDF tools + WebSearch/WebFetch are NOT gated in code); (2) no mid-flight
enforcement — a wave dispatched at 'ample' legally runs deep into the critical window;
(3) the 15s clamp floor spawns doomed subagents even past the deadline; (4) reference agent:
one unexpected solve() exception orphans the whole round (gather without return_exceptions);
(5) subagent timeouts discard partial text and surface an empty error string (str(TimeoutError())
== '' on py3.13); (6) no salvage/early-submit — overruns score zero (~1.6-2.9 questions per
15-question round at historical latencies); (7) `run_question.py` gitignored/absent; hardcoded
/net paths; stderr→DEVNULL; WS reconnect re-solves everything and can burn tokens.

## Workstreams (in execution order)

### WS1 — Time-aware agent hardening (`agent/agent.py`, all competition_mode-gated)
- Clamp budget = `remaining − CRITICAL − margin` (retrieval must END before the critical
  finalization window opens); refuse dispatch (TIME_LIMIT text) when budget < 45s instead of
  the 15s-floor zombie spawn; re-check at semaphore acquisition for queued tasks.
- Critical threshold 120s → 180s (one effort=max consolidation turn can approach 120s).
- Clamp keys on competition_mode too (fix half-activation footgun).
- Subagent partial-text salvage: on timeout return accumulated findings as
  `[PARTIAL — …]` instead of discarding; fix empty TimeoutError string.
- Competition-mode-only subagent prompt prefix: time budget + report-incrementally instruction.
- Gate `read_pdf_pages`/`crop_pdf_region` for the orchestrator at critical (code, matching
  the prompt claim); WebSearch/WebFetch cannot be gated (built-in CLI tools) → prompt
  wording fixed to instruction, not enforcement claim.

### WS2 — System prompt competition section (`agent/skills/system_prompt.md`)
- Fix gating claims to match code; thresholds updated (critical = 3 min).
- Warning-stage verification compression: Phase 4.5's three checks + Phase 4.75 grounding
  as ONE combined turn with ONE repl block (Phase 4.6 arbitration NEVER skipped — it is the
  accuracy backbone per campaigns 2-3).
- One-turn finalization under deadline. All scoped to the competition section — normal-mode
  prompt behavior byte-identical.

### WS3 — Competition runner (`agent/run_question.py` new + kit `reference_agent.py` rewrite)
- `run_question.py`: stdin prompt → stdout `{"raw": …}` exactly once; env-driven
  (OFFICEQA_COMPETITION_MODE / OFFICEQA_DEADLINE_TS / OFFICEQA_MODEL / OFFICEQA_EFFORT);
  hard salvage timer at deadline−35s → cancel agent, attempt 20s-bounded reformat backstop
  on partial text, emit best-so-far; all logging to stderr.
- `reference_agent.py`: env-driven paths (works on this machine and theirs);
  `return_exceptions=True` (no round orphaning); per-uid stderr logs; submitted-question
  bookkeeping across WS reconnects (no re-solve, no token burn); answer clipping (last
  FINAL_ANSWER block, ≤8192); "unable to determine" sanitizer; source_docs populated from
  cited bulletins; **submit-then-repair loop** using immediate feedback + 3 tokens:
  (a) wrong list answers → free alternate-comma-format resubmit (recovers UID0120-class),
  (b) other wrongs → time-budgeted re-solve with "previous answer X scored wrong" hint,
  submit if different, ≤3 tokens, only while round active.

### WS4 — Effort policy for competition day
effort=high ≈ max on accuracy (campaign-3 sweep, pre-validated). Cup runner takes
OFFICEQA_EFFORT; measure high-vs-max latency in the practice round; decide day-of default
on the measurement. Eval runs stay effort=max for comparability.

### WS5 — Quality (deferred-rule revival per NEXT_CAMPAIGN, adversarially gated)
Priority by gain-per-validation-cost: (1) R-SCOPE/R1-gate revalidation+amendment bundle
(up to +2, deterministic targets UID0182/0214/0051, ×3 gates); (2) R-PCTSCALE+averaging
bundle (+0.6, UID0113, ×3); (3) UID0036 sweep-depth sentence (pre-approved draft, light
adversarial pass, ×5); (4) UID0093 table-family dictionary entry (draft from scratch, ×5).
Deferred: R-ASREPORTED (worst gain/validation ratio), P2-PLANCHECK (adds turns to EVERY
question — conflicts with round windows; revisit post-competition).
Every rule: independent break-finder + fix-verifier before landing (methodology contract §5).

### WS6 — Validation ladder
1. Offline unit tests of runner pieces ($0) → 2. normal-mode smoke UID0001+0003 (~$5,
   eval path must be unchanged) → 3. competition protocol smoke vs practice server, trivial
   questions, short window (~$3) → 4. practice round: real round 1 (15 questions × 900s)
   via the full cup stack (~$35) → 5. per-rule repeats gating (run_repeats, ~$50-150).

## Explicitly not doing (and why)
- Blanket no-space list formatting (loses 4 questions to gain 1 — repair loop instead).
- Subagent effort downgrade, early-stop heuristics, speculative dispatch (medium/high quality
  risk; revisit only if practice round still shows window misses).
- Normal-mode timeout/turn changes (eval comparability; deadline pacing handles competition).
- ToolSearch schema preload (~10s/question; no verified SDK switch — parked).
- P2-PLANCHECK + R-ASREPORTED (see WS5).
- 2-run agreement protocol at competition time — IMPOSSIBLE under round windows (a single
  question is already at budget edge). Replaced by: single run + repair loop. The agreement
  protocol remains the EVAL instrument.

## Cost plan
Smokes ~$10 · practice round ~$35 (+optional effort=high comparison round ~$35) ·
rule validation ~$100-200 · total ≈ $150-280 plus workflow tokens.
