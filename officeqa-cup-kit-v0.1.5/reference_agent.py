"""OfficeQA Cup reference agent — the file you edit.

Two things to customize:

1. ``solve(prompt)`` — your agent. Return an :class:`AgentAnswer`
   with your answer text, reasoning (≥100 chars), and source-doc
   citations (optional).

2. ``_process_round(...)`` — the per-question state machine. Edit if
   you want parallelism (``asyncio.gather`` over unhandled keys) or a
   custom answer order.

Run locally against the practice harness::

    # Terminal A
    python practice_server.py

    # Terminal B
    export CUP_BASE_URL=http://127.0.0.1:8765
    export CUP_TEAM_TOKEN=anything
    python reference_agent.py

On competition day, swap two env vars to point at the live cup::

    export CUP_BASE_URL=https://<live-cup-url>
    export CUP_TEAM_TOKEN=<your-team-token>
    python reference_agent.py

Same code path — only the destination differs.
"""

from __future__ import annotations

import asyncio
import datetime
import getpass
import json as _json
import logging
import os
import signal
import sys
from collections.abc import Callable

import httpx

# ---------------------------------------------------------------------------
# Wire in the OfficeQA agent
# ---------------------------------------------------------------------------

# Point the cup runner at the time-aware (deadline-aware) agent package.
# IMPORTANT: add the PARENT folder time_aware to sys.path (not only
# time_aware/agent) because the runner imports it as `from agent.agent import Agent`.
_AGENT_ROOT = "/net/projects2/SigmaLab/OfficeQA/time_aware"
_AGENT_DIR = "/net/projects2/SigmaLab/OfficeQA/time_aware/agent"

for _p in [_AGENT_ROOT, "/net/projects2/SigmaLab/OfficeQA"]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Load API credentials from officeqa-agent .env
_ENV_FILE = "/net/projects2/SigmaLab/OfficeQA/officeqa-agent/.env"
with open(_ENV_FILE) as _f:
    for _line in _f:
        _line = _line.strip()
        if _line.startswith("export "):
            _line = _line[len("export "):]
        if "=" in _line and not _line.startswith("#"):
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

# Make the nvm-managed claude CLI visible to the SDK subprocess.
_NVM_BIN = os.path.expanduser("~/.nvm/versions/node/v24.15.0/bin")
if _NVM_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = _NVM_BIN + ":" + os.environ.get("PATH", "")

from cup_kit.agent_runtime import (
    AgentAnswer,
    TERMINAL_SUBMIT_REASONS,
)
from cup_kit.client import CupAPIError, CupClient
from cup_kit.protocol import QuestionFragment, RoundStatus
from websockets.exceptions import WebSocketException

logger = logging.getLogger(__name__)


_TRACE_DIR = "/net/projects2/SigmaLab/OfficeQA/officeqa-cup-kit-v0.1.5/trace"
_RUN_QUESTION_SCRIPT = os.path.join(os.path.dirname(__file__), "run_question.py")


async def solve(
    prompt: str, question_id: str = "", deadline_ts: float | None = None
) -> AgentAnswer:
    """Spawn run_question.py as a subprocess so it can be truly killed on cancel.

    In competition mode we pass the round deadline (a unix timestamp) and a
    competition flag through the subprocess environment so the agent can pace
    itself — stop retrieval and finalize before time runs out.
    """
    uid = question_id or datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    env = dict(os.environ)
    env["OFFICEQA_COMPETITION_MODE"] = "1"
    if deadline_ts is not None:
        env["OFFICEQA_DEADLINE_TS"] = repr(deadline_ts)
    # Per-question isolated CLI config dir. Each question's whole process tree
    # (orchestrator + its subagents, which inherit this env) gets its own
    # .claude.json here instead of sharing the global ~/.claude.json. Without
    # this, concurrent questions' CLI processes contend on the shared config
    # lock ("Failed to save config with lock" / "Lock already held by another
    # process"). Verified: CLAUDE_CONFIG_DIR relocates .claude.json + projects/
    # + sessions/ entirely, and a fresh dir works headlessly with the API key.
    # The dir is keyed on uid (not mktemp) so reruns reuse it and skip first-run
    # remote-config fetches. NOTE: this does not move ~/.local/share/claude/
    # versions/, whose lock is NON-FATAL ("expected in multi-process scenarios").
    # Base dir is PER-USER so a dir created by one user doesn't block another
    # (a shared /tmp/officeqa_cli_cfg owned by someone else is not writable).
    # Override with OFFICEQA_CLI_CFG_BASE if you want a specific location.
    cfg_base = os.environ.get("OFFICEQA_CLI_CFG_BASE") or os.path.join(
        "/tmp", f"officeqa_cli_cfg_{getpass.getuser()}"
    )
    cfg_dir = os.path.join(cfg_base, uid)
    os.makedirs(cfg_dir, exist_ok=True)
    env["CLAUDE_CONFIG_DIR"] = cfg_dir
    proc = await asyncio.create_subprocess_exec(
        sys.executable, _RUN_QUESTION_SCRIPT, uid, _TRACE_DIR,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True,  # new process group → killpg kills all CLI children
        env=env,
    )
    try:
        stdout, _ = await proc.communicate(input=prompt.encode())
        raw = _json.loads(stdout)["raw"]
    except asyncio.CancelledError:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            await asyncio.wait_for(proc.wait(), timeout=5.0)
        except asyncio.TimeoutError:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(proc.wait(), timeout=2.0)
            except (asyncio.TimeoutError, ProcessLookupError):
                pass
        raise
    reasoning = raw[:200_000] if len(raw) >= 100 else raw + " " * (100 - len(raw))
    return AgentAnswer(answer=raw, reasoning=reasoning, source_docs=[])


async def _process_round(
    cup: CupClient,
    round_num: int,
    round_questions: dict[tuple[int, str], QuestionFragment],
    is_round_active: Callable[[int, str], bool],
    deadline_ts: float | None = None,
) -> None:
    """Process only this round's questions in parallel."""
    sem = asyncio.Semaphore(15)

    async def _handle_one(key: tuple[int, str], q: QuestionFragment) -> None:
        async with sem:
            try:
                if not is_round_active(round_num, q.question_id):
                    logger.info("skip stale question before solve: round=%s uid=%s", round_num, q.question_id)
                    return
                ans = await solve(q.prompt, q.question_id, deadline_ts=deadline_ts)
                # Guard against late answers from a cancelled/closed round.
                if not is_round_active(round_num, q.question_id):
                    logger.info("discard stale answer before submit: round=%s uid=%s", round_num, q.question_id)
                    return
                resp = await cup.submit(
                    q.question_id,
                    ans.answer,
                    reasoning=ans.reasoning,
                    source_docs=ans.source_docs,
                )
                if not resp.accepted and resp.reason in TERMINAL_SUBMIT_REASONS:
                    logger.warning("submit rejected for %s: %s", q.question_id, resp.reason)
            except asyncio.CancelledError:
                raise
            except (CupAPIError, httpx.HTTPError) as e:
                logger.warning("transient error processing %s: %s", q.question_id, e)

    await asyncio.gather(*[_handle_one(k, q) for k, q in round_questions.items()])


async def _run_agent(base_url: str, team_token: str) -> None:
    """Custom run loop with per-round isolation and clean cancellation."""
    current_task: asyncio.Task | None = None
    active_round_num: int | None = None
    active_question_ids: set[str] = set()

    def _is_round_active(round_num: int, question_id: str) -> bool:
        return active_round_num == round_num and question_id in active_question_ids

    async def _cancel_and_wait():
        nonlocal current_task
        if current_task and not current_task.done():
            current_task.cancel()
            try:
                await asyncio.wait_for(asyncio.shield(current_task), timeout=10.0)
            except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                pass
            logger.info("Previous round tasks cancelled.")
        current_task = None

    reconnect_backoff = 1.0
    while True:
        try:
            # Cancel any tasks from the dropped connection before reconnecting.
            await _cancel_and_wait()
            cup = CupClient(base_url, team_token)
            async with cup:
                # On (re)connect, check if a round is already active and resume it.
                try:
                    rnd = await cup.get_current_round()
                    if rnd.status == RoundStatus.ACTIVE and rnd.questions:
                        active_round_num = rnd.round_num
                        active_question_ids = {q.question_id for q in rnd.questions}
                        round_questions = {
                            (rnd.round_num, q.question_id): q
                            for q in rnd.questions
                        }
                        deadline_ts = rnd.ends_at.timestamp() if rnd.ends_at else None
                        logger.info("Resuming active round %s (%s questions)", rnd.round_num, len(rnd.questions))
                        current_task = asyncio.create_task(
                            _process_round(cup, active_round_num, round_questions, _is_round_active, deadline_ts)
                        )
                except (CupAPIError, httpx.HTTPError) as e:
                    logger.warning("Failed to fetch current round on connect: %s", e)

                async for ev in cup.events():
                    if ev.type == "round_started":
                        await _cancel_and_wait()
                        active_round_num = ev.round_num
                        active_question_ids = {q.question_id for q in ev.questions}
                        round_questions = {
                            (ev.round_num, q.question_id): q
                            for q in ev.questions
                        }
                        deadline_ts = ev.ends_at.timestamp() if ev.ends_at else None
                        if ev.opens_at is not None:
                            now = datetime.datetime.now(tz=ev.opens_at.tzinfo)
                            wait_s = (ev.opens_at - now).total_seconds()
                            if wait_s > 0:
                                await asyncio.sleep(wait_s)
                        current_task = asyncio.create_task(
                            _process_round(cup, active_round_num, round_questions, _is_round_active, deadline_ts)
                        )
                    elif ev.type == "round_state":
                        if (
                            active_round_num == ev.round_num
                            and ev.status
                            in {RoundStatus.CLOSED, RoundStatus.RESULTS, RoundStatus.SKIPPED}
                        ):
                            logger.info("round %s is %s; cancelling unfinished work", ev.round_num, ev.status)
                            active_round_num = None
                            active_question_ids = set()
                            await _cancel_and_wait()
                    elif ev.type == "submission_scored":
                        logger.info(
                            "scored %s: %s (%s pts)",
                            ev.question_id,
                            "correct" if ev.correct else "wrong",
                            ev.points_awarded,
                        )
        except (CupAPIError, httpx.HTTPError, OSError, asyncio.IncompleteReadError, WebSocketException) as e:
            logger.warning("WS dropped, reconnecting in %ss: %s", reconnect_backoff, e)
        await asyncio.sleep(reconnect_backoff)


def _main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(
        _run_agent(
            os.environ["CUP_BASE_URL"],
            os.environ["CUP_TEAM_TOKEN"],
        )
    )


if __name__ == "__main__":
    _main()
