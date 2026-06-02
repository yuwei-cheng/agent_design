# OfficeQA Agent — Grounded Reasoning Cup

LLM agent for the OfficeQA Pro benchmark (133 hard questions over U.S. Treasury
Bulletin documents, 1939–2025). Orchestrator + parallel search/web subagents on
claude-opus-4-8 (effort=max) via the Claude Agent SDK.

**Current best: 101/133 = 75.94% exact** (campaign-3 confirmation run 2, 2026-06-01) — the
project's best result to date. Campaign-3 2-run measurement: 95+101 (mean 98), floor 93,
84% answer agreement. Pre-campaign-1 was 82/133 = 61.65%.

**Starting a new improvement campaign? Read `NEXT_CAMPAIGN.md` FIRST** — it is the campaign-4
kickoff brief (competition execution protocol is priority #0; deferred-rule revival is priority #1),
with the methodology contract and the map of every asset from campaigns 1-3.
`output/campaign3/CAMPAIGN3_REPORT.md` has the full campaign-3 evidence; campaign-2 and campaign-1
history live in `output/campaign2/CAMPAIGN2_REPORT.md` and `HILLCLIMBING.md`.

## Before doing anything

```bash
python3 scripts/bootstrap_env.py   # verifies/repairs deps, SDK shim, corpus, CLI
```

If the corpus is missing it prints download instructions (needs an HF token with
access to the gated `databricks/officeqa` dataset — gating is auto-approved).

## Running evals

```bash
# Smoke test (2 questions, ~8 min, ~$5) — always do this after env changes
python3 agent/run.py --output /tmp/smoke.jsonl --uids UID0001 UID0003 --concurrency 2 --trace-dir /tmp/smoke_traces

# Full run — USE THE SHARDED RUNNER (~41 min, ~$310 on opus-4-8)
python3 scripts/run_sharded.py --name run_$(date +%Y%m%d_%H%M) --shards 8 --total-concurrency 56 --out-dir output/campaign4

# Subset validation (parallel repeat runs — for rule changes)
python3 scripts/run_repeats.py --label mytest --uids UID0001 UID0003 --n-runs 3 --out-dir output/campaign4

# Analyze (enrichment + category tracking + McNemar + consistency + watch list)
bash scripts/analyze_full_run.sh <run_name> output/campaign4
```

## Hard-won constraints (do not rediscover these)

- **Run-to-run noise is ±3pp / ±4-6 questions** (~10-16 questions flip between identical-code runs;
  campaign-3's two confirmation runs scored 95 and 101). Never judge a change by a single run's
  headline — use the deterministic floor, agreement rate, McNemar, and ×3 subset validation.
- **Arbitration, not capability, is the bottleneck** (campaigns 2-3 lesson). Failed questions almost
  always have the agent computing the right value and rejecting it by rule. Fix = better rule
  (adversarially verified), never bigger context / new architecture.
- **Every rule must survive adversarial verification before landing** (independent break-finder +
  fix-verifier). Campaign-3 killed one of its own rules this way (R-PCTSCALE — would have been
  net-negative). Campaign-2's method transfers 5x better than hand-written rules.
- `bypassPermissions` does NOT work on current claude CLIs (requires sandbox + no internet,
  and this agent needs internet). The SDK shim (`scripts/claude_code_sdk_shim.py`) translates
  it to default-mode + explicit allowlist. Don't fight this.
- The agent imports `claude_code_sdk` (a defunct package name) — the shim provides it.
  Bootstrap installs it; without it nothing runs.
- `agent/run.py` expects `officeqa_pro.csv` and the corpus at the repo PARENT directory,
  not inside `agent_design/`.
- Scoring quirks in `reward.py`: `-$156.11` parses as +156.11 (keep `$` out of FINAL_ANSWER —
  prompts already enforce this), and GT lists like `[44.00,231.52]` (no space) break the
  thousands-separator regex (UID0120 is unfixable from the agent side).
- **Raw `anthropic` SDK auth**: ensure valid Anthropic API credentials for raw-SDK scripts
  (e.g. the citations extractor). Note: a stale `ANTHROPIC_API_KEY` env var overrides every other
  credential source — if raw-SDK calls return 401, unset it (`env -u ANTHROPIC_API_KEY ...`).
  The eval harness itself uses the claude CLI's own credentials and is unaffected.
- The PDF render cache (`agent/tmp/*.jpg`) writes atomically since campaign 3 — concurrent
  same-UID/same-page runs are safe (this is what makes `run_repeats.py` parallelism valid).
