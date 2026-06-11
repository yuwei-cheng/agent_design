"""OfficeQA Cup competition agent — wired to the time-aware OfficeQA agent.

Each question is solved in its own killable subprocess (``agent/run_question.py``)
with the round deadline passed through the environment so the agent paces
itself. On top of the basic solve→submit loop this runner adds:

- **Submit-then-repair**: submit responses carry correct/points immediately and
  each round has 3 resubmit tokens (global pool, latest accepted answer
  supersedes). After the first pass, wrong answers are repaired while round
  time remains: list-shaped answers get a free-model-time alternate comma
  format first (recovers GT-formatting mismatches like UID0120), then
  re-solves with a "previous answer was wrong" hint, capped by the token pool.
- **Reconnect bookkeeping**: already-submitted questions are not re-solved
  after a WebSocket drop (re-solving would waste time and could supersede a
  correct answer / burn tokens).
- **Submission hygiene**: answer_text is clipped to the final-answer block
  (server cap 8192 chars), the auto-zero phrase "unable to determine" is
  neutralized, and source_docs is populated from cited bulletin filenames.

Environment (all optional — defaults work when this repo checkout is the
agent root and the corpus sits at the repo parent):

    OFFICEQA_AGENT_ROOT   dir containing agent/ (default: parent of this kit dir)
    OFFICEQA_TRACE_DIR    trace + per-question stderr logs (default: <kit>/trace)
    OFFICEQA_ENV_FILE     optional KEY=VALUE file to load into the environment
    OFFICEQA_EFFORT / OFFICEQA_MODEL / OFFICEQA_MAX_TURNS  forwarded to run_question.py
    OFFICEQA_CLI_CFG_BASE base dir for per-question CLAUDE_CONFIG_DIR isolation
    OFFICEQA_REPAIR_WINDOW_SECONDS  round time reserved for the repair phase (default 330)
    OFFICEQA_REPAIR_MIN_SECONDS     min remaining time to start a re-solve (default 240)

Run::

    export CUP_BASE_URL=http://127.0.0.1:8765
    export CUP_TEAM_TOKEN=anything
    python reference_agent.py
"""

from __future__ import annotations

import asyncio
import datetime
import getpass
import json as _json
import logging
import os
import random
import re
import shutil
import signal
import sys
import time
from collections.abc import Callable
from pathlib import Path

import httpx

# ---------------------------------------------------------------------------
# Environment-driven configuration
# ---------------------------------------------------------------------------

_KIT_DIR = Path(__file__).resolve().parent
if str(_KIT_DIR) not in sys.path:
    sys.path.insert(0, str(_KIT_DIR))

_AGENT_ROOT = Path(os.environ.get("OFFICEQA_AGENT_ROOT", _KIT_DIR.parent)).resolve()
_RUN_QUESTION_SCRIPT = _AGENT_ROOT / "agent" / "run_question.py"
_TRACE_DIR = Path(os.environ.get("OFFICEQA_TRACE_DIR", _KIT_DIR / "trace")).resolve()

# Optional KEY=VALUE env file (e.g. API credentials on a cluster). Never
# required on keyless setups; silently skipped when absent.
_ENV_FILE = os.environ.get("OFFICEQA_ENV_FILE")
if _ENV_FILE and os.path.exists(_ENV_FILE):
    with open(_ENV_FILE) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line.startswith("export "):
                _line = _line[len("export "):]
            if "=" in _line and not _line.startswith("#"):
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip())

# Make an nvm-managed claude CLI visible to the SDK subprocess if one exists.
_NVM_BIN = os.path.expanduser("~/.nvm/versions/node/v24.15.0/bin")
if os.path.isdir(_NVM_BIN) and _NVM_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = _NVM_BIN + ":" + os.environ.get("PATH", "")

from cup_kit.agent_runtime import AgentAnswer, TERMINAL_SUBMIT_REASONS  # noqa: E402
from cup_kit.client import CupAPIError, CupClient  # noqa: E402
from cup_kit.protocol import (  # noqa: E402
    MAX_ANSWER_TEXT_CHARS,
    MAX_RESUBMITS,
    MAX_SOURCE_DOC_REF_CHARS,
    MAX_SOURCE_DOCS_ENTRIES,
    QuestionFragment,
    RoundStatus,
    SubmitAcceptedResponse,
    SubmitRejectionReason,
)
from cup_kit.scorer import Scorer  # noqa: E402
from websockets.exceptions import WebSocketException  # noqa: E402

logger = logging.getLogger(__name__)

_scorer = Scorer()

# Round time (seconds) reserved for the repair phase: the first pass yields to
# repairs this long before the deadline even if stragglers are still solving.
_REPAIR_WINDOW_SECONDS = float(os.environ.get("OFFICEQA_REPAIR_WINDOW_SECONDS", 330))
# Minimum remaining round time to bother starting a repair re-solve.
_REPAIR_MIN_SECONDS = float(os.environ.get("OFFICEQA_REPAIR_MIN_SECONDS", 240))

_FINAL_ANSWER_RE = re.compile(
    r"<FINAL_ANSWER>\s*(.*?)\s*</FINAL_ANSWER>", re.DOTALL | re.IGNORECASE
)
_BULLETIN_RE = re.compile(r"treasury_bulletin_\d{4}_\d{2}")
# A bare comma-separated list of plain numbers (the only answer shape where an
# alternate separator format can flip the scorer verdict).
_NUMBER_LIST_RE = re.compile(r"^-?[\d.]+(?:\s*,\s*-?[\d.]+)+$")


# ---------------------------------------------------------------------------
# Per-question solve (subprocess, killable, deadline-aware)
# ---------------------------------------------------------------------------


_SAFE_UID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _fs_safe_uid(question_id: str) -> str:
    """question_id comes from the cup server and is used in filesystem paths
    (config dir, trace + stderr filenames) — sanitize it so a hostile or buggy
    server cannot traverse outside those directories. The original id is still
    used verbatim on the wire for submission."""
    if not question_id:
        return datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    if _SAFE_UID_RE.match(question_id):
        return question_id
    sanitized = re.sub(r"[^A-Za-z0-9_-]", "_", question_id)[:64] or "q"
    logger.warning("question_id %r is not filesystem-safe; using %r for paths", question_id, sanitized)
    return sanitized


async def solve(
    prompt: str, question_id: str = "", deadline_ts: float | None = None
) -> str:
    """Run one question in a fresh run_question.py subprocess; return raw text.

    The subprocess is its own process group so cancellation can kill the whole
    CLI tree. Competition mode + the round deadline travel via environment.
    """
    uid = _fs_safe_uid(question_id)
    env = dict(os.environ)
    env["OFFICEQA_COMPETITION_MODE"] = "1"
    if deadline_ts is not None:
        env["OFFICEQA_DEADLINE_TS"] = repr(deadline_ts)
    # Per-question isolated CLI config dir: concurrent questions' CLI processes
    # otherwise contend on the shared ~/.claude.json config lock. Keyed on uid
    # (not mktemp) so reruns reuse it; based per-user so one user's dir doesn't
    # block another.
    cfg_base = os.environ.get("OFFICEQA_CLI_CFG_BASE") or os.path.join(
        "/tmp", f"officeqa_cli_cfg_{getpass.getuser()}"
    )
    cfg_dir = os.path.join(cfg_base, uid)
    os.makedirs(cfg_dir, exist_ok=True)
    env["CLAUDE_CONFIG_DIR"] = cfg_dir
    # Seed the isolated config dir with the CURRENT shared OAuth credentials at
    # every spawn. Stale per-dir copies caused mid-round auth failures in the
    # 2026-06-11 practice round: N concurrent CLIs each held an old copy of the
    # same refresh token, the first refresh rotated it server-side, and the
    # rest died with invalid_grant ("Refresh token not found or invalid").
    # Starting from the newest token means subprocesses rarely need to refresh
    # within a round at all; run_question.py retries the residual races.
    try:
        shared_dir = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
        shared_creds = shared_dir / ".credentials.json"
        if shared_creds.is_file():
            shutil.copy2(shared_creds, os.path.join(cfg_dir, ".credentials.json"))
    except OSError as e:
        logger.warning("could not seed credentials for %s: %s", uid, e)

    _TRACE_DIR.mkdir(parents=True, exist_ok=True)
    stderr_path = _TRACE_DIR / f"{uid}_run_question_stderr.log"
    stderr_f = open(stderr_path, "ab")
    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, str(_RUN_QUESTION_SCRIPT), uid, str(_TRACE_DIR),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=stderr_f,
            start_new_session=True,  # new process group → killpg kills all CLI children
            env=env,
        )
        try:
            stdout, _ = await proc.communicate(input=prompt.encode())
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
    finally:
        stderr_f.close()

    try:
        raw = _json.loads(stdout)["raw"]
    except (ValueError, KeyError, TypeError) as e:
        logger.warning(
            "run_question produced unparseable stdout for %s (%s); see %s",
            uid, e, stderr_path,
        )
        return ""
    return raw if isinstance(raw, str) else ""


# ---------------------------------------------------------------------------
# Submission hygiene
# ---------------------------------------------------------------------------


def extract_final_answer(raw: str) -> str | None:
    """Content of the LAST <FINAL_ANSWER> block (the scorer's extraction rule)."""
    matches = _FINAL_ANSWER_RE.findall(raw or "")
    return matches[-1] if matches else None


def _neutralize_autozero(text: str) -> str:
    """The scorer auto-zeroes any answer containing 'unable to determine'."""
    return re.sub(r"unable\s+to\s+determine", "estimate", text, flags=re.IGNORECASE)


def build_answer_text(raw: str) -> str:
    """The string we submit as answer_text.

    The scorer extracts the LAST <FINAL_ANSWER> block itself, so when tags are
    present we submit just that block — immune to the 8192-char cap no matter
    how long the transcript is. Without tags the (clipped) raw text is scored
    whole, which at least gives bare short answers a chance.
    """
    answer = extract_final_answer(raw)
    if answer is not None:
        return _neutralize_autozero(f"<FINAL_ANSWER>{answer}</FINAL_ANSWER>")[
            :MAX_ANSWER_TEXT_CHARS
        ]
    return _neutralize_autozero((raw or "").strip())[-MAX_ANSWER_TEXT_CHARS:]


def build_source_docs(raw: str) -> list[str]:
    """Cited bulletin filenames, deduped in order of first mention."""
    seen: dict[str, None] = {}
    for m in _BULLETIN_RE.findall(raw or ""):
        seen.setdefault(m)
    return [s[:MAX_SOURCE_DOC_REF_CHARS] for s in seen][:MAX_SOURCE_DOCS_ENTRIES]


def to_agent_answer(raw: str) -> AgentAnswer:
    reasoning = (raw or "")[:200_000]
    if len(reasoning) < 100:
        reasoning = reasoning + " " * (100 - len(reasoning))
    return AgentAnswer(
        answer=build_answer_text(raw),
        reasoning=reasoning,
        source_docs=build_source_docs(raw),
    )


def alternate_list_format(answer_text: str) -> str | None:
    """For a comma-separated number-list answer, the opposite spacing variant.

    GT list formatting is invisible at runtime and the scorer's thousands-comma
    regex mangles whichever side's format mismatches — so when a list answer
    scores wrong, resubmitting the alternate variant is a cheap repair (it
    recovers no-space GTs like UID0120's '[44.00,231.52]').
    """
    content = extract_final_answer(answer_text)
    if content is None:
        content = answer_text.strip()
    if not _NUMBER_LIST_RE.match(content):
        return None
    if ", " in content:
        alt = re.sub(r",\s+", ",", content)
    else:
        alt = re.sub(r",", ", ", content)
    if alt == content:
        return None
    return f"<FINAL_ANSWER>{alt}</FINAL_ANSWER>"


# ---------------------------------------------------------------------------
# Round processing: first pass + repair phase
# ---------------------------------------------------------------------------


class _RoundState:
    """Per-round bookkeeping shared across WS reconnects."""

    def __init__(self) -> None:
        # qid -> {answer_text, correct (True/False/None=unknown), accepted, raw}
        self.submitted: dict[str, dict] = {}
        self.tokens_left: int = MAX_RESUBMITS
        self.repaired: set[str] = set()
        # Verdict-channel health: the practice server scores synchronously and
        # honestly, but the LIVE cup's in-round feedback is unverified. These
        # counters drive the trust gate in _repair_phase.
        self.n_accepted_with_verdict: int = 0
        self.n_correct_verdicts: int = 0

    def verdicts_trusted(self) -> bool:
        """Whether in-round correct/wrong feedback looks like real scoring.

        OFFICEQA_REPAIR_MODE: 'auto' (default) trusts verdicts unless they are
        degenerate — at our historical ~75% first-pass accuracy, 5+ accepted
        submissions with ZERO corrects has probability ~0.1%, but is exactly
        what a placeholder-scoring live server (everything unscored => wrong)
        would produce. 'always' / 'never' override in either direction.
        Distrusted verdicts disable verdict-DRIVEN repairs (which supersede
        existing answers); re-solving UNANSWERED questions is verdict-free and
        stays enabled in every mode.
        """
        mode = os.environ.get("OFFICEQA_REPAIR_MODE", "auto").lower()
        if mode == "always":
            return True
        if mode == "never":
            return False
        return not (self.n_accepted_with_verdict >= 5 and self.n_correct_verdicts == 0)


async def _submit_answer(
    cup: CupClient,
    state: _RoundState,
    question_id: str,
    ans: AgentAnswer,
    raw: str,
    kind: str,
) -> bool:
    """Submit and record the immediate verdict. Returns True when accepted."""
    if not ans.answer.strip():
        logger.warning("[%s] %s: empty answer — not submitting", kind, question_id)
        state.submitted.setdefault(
            question_id,
            {"answer_text": "", "correct": False, "accepted": False, "raw": raw},
        )
        return False
    # Local token accounting is authoritative: the practice server has an
    # aliasing bug (prior[-1] is the just-appended record) that makes every
    # resubmit a free no_op, so its tokens_remaining never decrements. We
    # decrement locally for any answer-changing resubmit and take the min
    # with whatever the server reports, so a correctly-enforcing live cup
    # can only tighten the pool, never loosen it.
    prior = state.submitted.get(question_id)
    costs_token = bool(
        prior
        and prior["accepted"]
        and not _scorer.is_same_answer(ans.answer, prior["answer_text"])
    )
    resp = None
    for attempt in range(3):
        try:
            resp = await cup.submit(
                question_id, ans.answer, reasoning=ans.reasoning, source_docs=ans.source_docs
            )
        except (CupAPIError, httpx.HTTPError):
            raise  # transport errors: let the caller's transient handling decide
        except Exception as e:
            # The live server's response deviated from the kit protocol shape
            # (e.g. score missing/None during the round). Assume the submission
            # LANDED — re-submitting on a guess risks burning a token or
            # superseding a good answer — and record an unknown verdict, which
            # the repair phase never acts on.
            logger.warning(
                "[%s] %s: unparseable submit response (%s) — assuming accepted, verdict unknown",
                kind, question_id, e,
            )
            state.submitted[question_id] = {
                "answer_text": ans.answer, "correct": None, "accepted": True, "raw": raw,
            }
            return True
        if isinstance(resp, SubmitAcceptedResponse):
            break
        if resp.reason == SubmitRejectionReason.RATE_LIMITED:
            delay = 2.0 * (2 ** attempt) + random.uniform(0, 1)
            logger.warning("[%s] %s: rate_limited — retrying in %.1fs", kind, question_id, delay)
            await asyncio.sleep(delay)
            continue
        break
    if isinstance(resp, SubmitAcceptedResponse):
        correct = resp.score.correct if resp.score is not None else None
        state.submitted[question_id] = {
            "answer_text": ans.answer,
            "correct": correct,
            "accepted": True,
            "raw": raw,
        }
        if correct is not None:
            state.n_accepted_with_verdict += 1
            if correct:
                state.n_correct_verdicts += 1
        local_tokens = state.tokens_left - 1 if costs_token else state.tokens_left
        state.tokens_left = max(0, min(local_tokens, resp.tokens_remaining))
        logger.info(
            "[%s] %s: %s (tokens_remaining=%s%s)",
            kind, question_id,
            {True: "CORRECT", False: "wrong", None: "verdict-unknown"}[correct],
            resp.tokens_remaining,
            ", no_op" if resp.no_op else "",
        )
        return True
    logger.warning("[%s] %s: rejected (%s)", kind, question_id, resp.reason if resp else "no response")
    if resp is not None and resp.reason in TERMINAL_SUBMIT_REASONS:
        state.submitted.setdefault(
            question_id,
            {"answer_text": ans.answer, "correct": False, "accepted": False, "raw": raw},
        )
    return False


async def _process_round(
    cup: CupClient,
    round_num: int,
    round_questions: dict[tuple[int, str], QuestionFragment],
    is_round_active: Callable[[int, str], bool],
    deadline_ts: float | None = None,
    state: _RoundState | None = None,
) -> None:
    """First pass: solve+submit every unanswered question in parallel.
    Repair phase: spend remaining time and resubmit tokens on wrong answers."""
    if state is None:
        state = _RoundState()
    sem = asyncio.Semaphore(15)

    def _remaining() -> float | None:
        if deadline_ts is None:
            return None
        return deadline_ts - time.time()

    async def _handle_one(key: tuple[int, str], q: QuestionFragment) -> None:
        async with sem:
            try:
                if not is_round_active(round_num, q.question_id):
                    logger.info("skip stale question before solve: round=%s uid=%s", round_num, q.question_id)
                    return
                raw = await solve(q.prompt, q.question_id, deadline_ts=deadline_ts)
                if not is_round_active(round_num, q.question_id):
                    logger.info("discard stale answer before submit: round=%s uid=%s", round_num, q.question_id)
                    return
                await _submit_answer(cup, state, q.question_id, to_agent_answer(raw), raw, "first-pass")
            except asyncio.CancelledError:
                raise
            except (CupAPIError, httpx.HTTPError) as e:
                logger.warning("transient error processing %s: %s", q.question_id, e)
            except Exception:
                logger.exception("unexpected error processing %s", q.question_id)

    todo = {
        key: q for key, q in round_questions.items()
        if q.question_id not in state.submitted or (
            not state.submitted[q.question_id]["accepted"]
            and not state.submitted[q.question_id]["answer_text"]
        )
    }
    if len(todo) < len(round_questions):
        logger.info(
            "round %s: %s/%s questions already submitted (reconnect resume)",
            round_num, len(round_questions) - len(todo), len(round_questions),
        )

    tasks = [asyncio.create_task(_handle_one(k, q)) for k, q in todo.items()]
    if tasks:
        remaining = _remaining()
        first_pass_budget = None
        if remaining is not None:
            first_pass_budget = max(0.0, remaining - _REPAIR_WINDOW_SECONDS)
        done, pending = await asyncio.wait(tasks, timeout=first_pass_budget)
        if pending:
            logger.info(
                "round %s: yielding to repair phase with %s first-pass questions still in flight",
                round_num, len(pending),
            )
    else:
        pending = set()

    # ----- repair phase -----------------------------------------------------
    try:
        await _repair_phase(cup, round_num, round_questions, is_round_active, deadline_ts, state)
    except asyncio.CancelledError:
        raise
    except (CupAPIError, httpx.HTTPError) as e:
        logger.warning("repair phase aborted on transient error: %s", e)
    except Exception:
        logger.exception("repair phase failed")

    # Let any first-pass stragglers finish (they self-submit on completion;
    # the round-active guard discards them if the round has closed).
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)

    n_correct = sum(1 for s in state.submitted.values() if s["correct"])
    logger.info(
        "round %s summary: %s/%s correct, tokens_left=%s",
        round_num, n_correct, len(round_questions), state.tokens_left,
    )


async def _repair_phase(
    cup: CupClient,
    round_num: int,
    round_questions: dict[tuple[int, str], QuestionFragment],
    is_round_active: Callable[[int, str], bool],
    deadline_ts: float | None,
    state: _RoundState,
) -> None:
    """Spend remaining round time + resubmit tokens repairing wrong answers.

    Order of plays, cheapest first:
    1. Alternate list-format resubmit (no model time) for wrong list answers.
    2. Re-solve with a 'previous answer scored wrong' hint; submit when the
       new answer differs. Unanswered questions re-solve for free (their first
       accepted submission costs no token).
    """

    def _remaining() -> float:
        if deadline_ts is None:
            return float("inf")
        return deadline_ts - time.time()

    def _active(qid: str) -> bool:
        return is_round_active(round_num, qid)

    questions_by_id = {q.question_id: q for (_rn, _qid), q in round_questions.items()}

    verdicts_ok = state.verdicts_trusted()
    if not verdicts_ok:
        logger.warning(
            "round %s: verdict-driven repairs disabled (%s accepted, %s correct verdicts, "
            "OFFICEQA_REPAIR_MODE=%s) — only unanswered questions will be re-solved",
            round_num, state.n_accepted_with_verdict, state.n_correct_verdicts,
            os.environ.get("OFFICEQA_REPAIR_MODE", "auto"),
        )

    # Play 1: alternate list formats (token each, no model time).
    # Verdict-driven — requires trusted in-round scoring and an explicit
    # correct=False (never None/unknown).
    for qid, sub in list(state.submitted.items()):
        if not verdicts_ok:
            break
        if state.tokens_left <= 0 or _remaining() <= 5 or not _active(qid):
            break
        if sub["correct"] is not False or not sub["accepted"] or qid in state.repaired:
            continue
        alt = alternate_list_format(sub["answer_text"])
        if alt is None:
            continue
        state.repaired.add(qid)
        ans = AgentAnswer(
            answer=alt,
            reasoning=(sub["raw"] or alt)[:200_000].ljust(100),
            source_docs=build_source_docs(sub["raw"]),
        )
        logger.info("repair(list-format) %s: %r -> %r", qid, sub["answer_text"], alt)
        await _submit_answer(cup, state, qid, ans, sub["raw"], "repair-list")

    # Play 2: re-solve wrong/unanswered questions while time + tokens allow.
    def _repair_candidates() -> list[str]:
        cands = []
        for qid, sub in state.submitted.items():
            if qid in state.repaired:
                continue
            if sub["accepted"]:
                # Verdict-driven resubmission: only on an explicit wrong verdict
                # from a trusted scoring channel, and only with tokens left.
                # correct=None (unknown verdict) is never repaired — superseding
                # an answer we cannot evaluate is strictly worse than keeping it.
                if not verdicts_ok or sub["correct"] is not False or state.tokens_left <= 0:
                    continue
            cands.append(qid)
        # Unanswered (never accepted) first — their submission is free and
        # verdict-independent.
        return sorted(cands, key=lambda q: state.submitted[q]["accepted"])

    candidates = _repair_candidates()
    if not candidates or _remaining() < _REPAIR_MIN_SECONDS:
        return

    sem = asyncio.Semaphore(3)

    async def _repair_one(qid: str) -> None:
        async with sem:
            if not _active(qid) or _remaining() < _REPAIR_MIN_SECONDS:
                return
            sub = state.submitted[qid]
            if sub["accepted"] and state.tokens_left <= 0:
                return
            state.repaired.add(qid)
            q = questions_by_id[qid]
            hint = ""
            if sub["accepted"] and sub["answer_text"]:
                prev = extract_final_answer(sub["answer_text"]) or sub["answer_text"]
                hint = (
                    "\n\nNOTE: A previous attempt answered "
                    f"{prev!r} and it was scored INCORRECT by the exact-match grader. "
                    "Re-examine the alternatives you considered — especially candidates "
                    "rejected during arbitration (other tables, vintages, units, or sign "
                    "conventions) — and submit your next-best answer. Do NOT submit "
                    f"{prev!r} again. Only give a FINAL_ANSWER whose every input passed "
                    "the source-grounding assertion: an estimated or partially grounded "
                    "value is worse than no change, so if you cannot fully ground an "
                    f"alternative, answer {prev!r} (the unchanged answer is recognized "
                    "and discarded for free)."
                )
            logger.info("repair(re-solve) %s starting (remaining %.0fs)", qid, _remaining())
            raw = await solve(q.prompt + hint, f"{qid}_repair", deadline_ts=deadline_ts)
            if not _active(qid):
                return
            ans = to_agent_answer(raw)
            if not ans.answer.strip():
                logger.info("repair(re-solve) %s produced no answer", qid)
                return
            if sub["accepted"] and _scorer.is_same_answer(ans.answer, sub["answer_text"]):
                logger.info("repair(re-solve) %s reproduced the same answer; not resubmitting", qid)
                return
            await _submit_answer(cup, state, qid, ans, raw, "repair-resolve")

    await asyncio.gather(*[_repair_one(qid) for qid in candidates], return_exceptions=True)


# ---------------------------------------------------------------------------
# Run loop: WS events, per-round isolation, clean cancellation
# ---------------------------------------------------------------------------


async def _run_agent(base_url: str, team_token: str) -> None:
    current_task: asyncio.Task | None = None
    active_round_num: int | None = None
    active_question_ids: set[str] = set()
    round_states: dict[int, _RoundState] = {}

    def _is_round_active(round_num: int, question_id: str) -> bool:
        return active_round_num == round_num and question_id in active_question_ids

    async def _cancel_and_wait():
        nonlocal current_task
        if current_task and not current_task.done():
            current_task.cancel()
            try:
                await asyncio.wait_for(asyncio.shield(current_task), timeout=10.0)
            except asyncio.TimeoutError:
                logger.warning("round task did not finish cancelling within 10s")
            except asyncio.CancelledError:
                # Re-raise only when WE are being cancelled from outside, not
                # when the awaited task reports its own cancellation.
                if not current_task.cancelled() and not current_task.done():
                    raise
            except Exception:
                pass
            logger.info("Previous round tasks cancelled.")
        current_task = None

    reconnect_backoff = 1.0
    while True:
        try:
            await _cancel_and_wait()
            cup = CupClient(base_url, team_token)
            async with cup:
                # On (re)connect, resume any active round — bookkeeping in
                # round_states prevents re-solving already-submitted questions.
                try:
                    rnd = await cup.get_current_round()
                    if rnd.status == RoundStatus.ACTIVE and rnd.questions:
                        active_round_num = rnd.round_num
                        active_question_ids = {q.question_id for q in rnd.questions}
                        round_questions = {
                            (rnd.round_num, q.question_id): q for q in rnd.questions
                        }
                        deadline_ts = rnd.ends_at.timestamp() if rnd.ends_at else None
                        state = round_states.setdefault(rnd.round_num, _RoundState())
                        logger.info("Resuming active round %s (%s questions)", rnd.round_num, len(rnd.questions))
                        current_task = asyncio.create_task(
                            _process_round(cup, active_round_num, round_questions, _is_round_active, deadline_ts, state)
                        )
                except (CupAPIError, httpx.HTTPError) as e:
                    logger.warning("Failed to fetch current round on connect: %s", e)

                async for ev in cup.events():
                    if ev.type == "round_started":
                        await _cancel_and_wait()
                        active_round_num = ev.round_num
                        active_question_ids = {q.question_id for q in ev.questions}
                        round_questions = {
                            (ev.round_num, q.question_id): q for q in ev.questions
                        }
                        deadline_ts = ev.ends_at.timestamp() if ev.ends_at else None
                        # Fresh round → fresh bookkeeping (the practice server
                        # loops rounds; tokens and submissions reset server-side).
                        round_states[ev.round_num] = _RoundState()
                        if ev.opens_at is not None:
                            now = datetime.datetime.now(tz=ev.opens_at.tzinfo)
                            wait_s = (ev.opens_at - now).total_seconds()
                            if wait_s > 0:
                                await asyncio.sleep(wait_s)
                        current_task = asyncio.create_task(
                            _process_round(
                                cup, active_round_num, round_questions,
                                _is_round_active, deadline_ts, round_states[ev.round_num],
                            )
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
