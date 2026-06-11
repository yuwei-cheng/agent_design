"""Single-question competition entrypoint, spawned by the cup reference agent.

Contract (consumed by officeqa-cup-kit reference_agent.py solve()):

    python run_question.py <uid> <trace_dir>

- The full question prompt arrives on stdin (read to EOF).
- Exactly ONE JSON object ``{"raw": <final agent text>}`` is written to stdout
  and nothing else — any stray stdout breaks the caller's json.loads. All
  logging goes to stderr.
- Environment:
    OFFICEQA_COMPETITION_MODE  "1" → Agent(competition_mode=True)
    OFFICEQA_DEADLINE_TS       repr(float) unix timestamp of the round deadline
    OFFICEQA_MODEL             optional model override (default claude-opus-4-8)
    OFFICEQA_EFFORT            optional orchestrator effort (default max)
    OFFICEQA_MAX_TURNS         optional turn budget (default 80)
- The caller kills our whole process group on cancellation; we also run our own
  hard salvage timer: at deadline − SALVAGE_MARGIN_SECONDS the agent task is
  cancelled and the best text seen so far is emitted (after a bounded reformat
  attempt if it lacks FINAL_ANSWER tags), so SOMETHING submittable always
  reaches the cup before the window closes.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# agent.run performs the remaining sys.path + PATH setup at import time and
# provides the reformat backstop used for salvaged partial answers.
from agent.run import has_final_answer_tags, reformat_answer  # noqa: E402
from agent.agent import Agent  # noqa: E402

DEFAULT_MODEL = "claude-opus-4-8"
DEFAULT_EFFORT = "max"
DEFAULT_MAX_TURNS = 80

# Cancel the agent this many seconds before the round deadline so there is
# time to reformat + print + let the caller submit before the window closes.
SALVAGE_MARGIN_SECONDS = 35.0
# Hard cap on the salvage-path reformat call (effort=low, max_turns=1).
REFORMAT_TIMEOUT_SECONDS = 20.0


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _emit(raw: str) -> None:
    sys.stdout.write(json.dumps({"raw": raw}))
    sys.stdout.flush()


async def _salvage_text(question: str, partial: str, model: str) -> str:
    """Best-effort: give a partial transcript FINAL_ANSWER tags within a bounded time."""
    if not partial or has_final_answer_tags(partial):
        return partial
    try:
        reformatted = await asyncio.wait_for(
            reformat_answer(question, partial, model),
            timeout=REFORMAT_TIMEOUT_SECONDS,
        )
        if reformatted and has_final_answer_tags(reformatted):
            return partial + "\n\n[REFORMAT_PASS]\n" + reformatted
    except Exception as e:  # noqa: BLE001 — salvage must never raise
        _log(f"salvage reformat failed: {e}")
    return partial


async def _main() -> None:
    uid = sys.argv[1] if len(sys.argv) > 1 else "unknown"
    trace_dir = sys.argv[2] if len(sys.argv) > 2 else None

    question = sys.stdin.read().strip()
    if not question:
        _emit("")
        return

    competition_mode = os.environ.get("OFFICEQA_COMPETITION_MODE") == "1"
    deadline_env = os.environ.get("OFFICEQA_DEADLINE_TS")
    deadline_ts = float(deadline_env) if deadline_env else None
    model = os.environ.get("OFFICEQA_MODEL", DEFAULT_MODEL)
    effort = os.environ.get("OFFICEQA_EFFORT", DEFAULT_EFFORT)
    max_turns = int(os.environ.get("OFFICEQA_MAX_TURNS", DEFAULT_MAX_TURNS))

    trace_path = None
    if trace_dir:
        trace_path = os.path.join(trace_dir, f"{uid}_trace.jsonl")

    agent = Agent(
        model=model,
        effort=effort,
        max_turns=max_turns,
        uid=uid,
        trace_path=trace_path,
        deadline_ts=deadline_ts,
        competition_mode=competition_mode,
    )
    remaining = agent.remaining_seconds()
    _log(
        f"run_question start uid={uid} model={model} effort={effort} "
        f"competition_mode={competition_mode} "
        f"remaining={round(remaining, 1) if remaining is not None else None}s"
    )

    agent_task = asyncio.create_task(agent._run_async(question))

    salvage_after = None
    if deadline_ts is not None:
        salvage_after = max(5.0, deadline_ts - time.time() - SALVAGE_MARGIN_SECONDS)

    raw = ""
    try:
        if salvage_after is None:
            raw = await agent_task
        else:
            try:
                raw = await asyncio.wait_for(asyncio.shield(agent_task), timeout=salvage_after)
            except asyncio.TimeoutError:
                _log(f"salvage timer fired uid={uid}; cancelling agent")
                agent_task.cancel()
                try:
                    await asyncio.wait_for(agent_task, timeout=5.0)
                except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                    pass
                raw = await _salvage_text(question, agent.latest_text, model)
    except Exception:
        _log(f"agent run failed uid={uid}:\n{traceback.format_exc()}")
        # Whatever text accumulated before the failure is still better than nothing.
        raw = agent.latest_text

    _emit(raw or "")
    _log(f"run_question done uid={uid} raw_len={len(raw or '')}")


if __name__ == "__main__":
    asyncio.run(_main())
