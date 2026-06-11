# Bug report: officeqa-cup-kit-v0.1.5

**From:** a participating team
**To:** OfficeQA Cup operators
**Date:** 2026-06-11
**Kit version:** `cup_kit.VERSION = 0.1.5`
**Environment:** Python 3.13.12, fastapi 0.117.1, pydantic 2.11.7, uvicorn 0.37.0, httpx 0.28.1

Hi — while wiring our agent up to the practice harness we read the kit code fairly
closely and hit four defects worth flagging before competition day. Three are in
`cup_kit/practice_server.py`, one is packaging/docs. Bug 1 is the important one: it
makes the practice server behave very differently from the documented (and presumably
live) resubmit rules, in the lenient direction — teams that calibrate their resubmit
strategy against practice will overspend tokens on the live cup. Each bug below comes
with severity, exact code reference, a repro, and a suggested fix. We verified every
one directly against the v0.1.5 source; the bug-1 repro script and its output are
included, and we confirmed the one-line patch fixes it.

| # | Bug | Severity | Practice vs live |
|---|-----|----------|------------------|
| 1 | Resubmit-token pool never decrements (list aliasing makes every resubmit a `no_op`); token exhaustion also never enforced | **High** | **Leniency-biased** — unlimited free resubmits in practice |
| 2 | All rejected submissions hardcode `tokens_remaining=0` | Medium | Misleading in the strict direction |
| 3 | WS endpoint accepts the bearer token as a `?token=` query parameter | Low here; **Medium if the live server shares the code path** | n/a (security hygiene) |
| 4 | README's `python -m pytest tests/` cannot run (`tests/` gitignored and absent); `CONTRACT_TEST.md` referenced in `protocol.py` also absent | Low | n/a (docs/packaging) |

---

## Bug 1 — Resubmit-token pool never decrements (HIGH)

### Symptom

Every resubmission — including ones with a genuinely different answer — is classified
as a `no_op`, so `state.resubmits_left` never decrements, `tokens_remaining` is `3`
forever, `superseded_submission_id` is always `null`, and the practice server accepts
unlimited resubmits per round. The documented semantics (`MAX_RESUBMITS = 3` per round,
a changed answer burns a token, an identical answer is a free no-op) are never exercised.

### Root cause

`cup_kit/practice_server.py`, `/v1/submit` handler. Quoting v0.1.5 exactly (line
numbers from the distributed file):

```python
475            prior = state.submissions.get(body.question_id, [])
476            for s in prior:
477                s.superseded = True
...
487            state.submissions.setdefault(body.question_id, []).append(record)
488            superseded_id = prior[-1].submission_id if prior else None
489            # Only consume a resubmit token on a non-no-op resubmit. A
490            # no-op (same normalized answer) doesn't burn a token —
491            # mirrors the live cup behavior.
492            no_op = False
493            if prior:
494                prev = prior[-1]
495                if scorer.is_same_answer(prev.answer_text, body.answer_text):
496                    no_op = True
497                else:
498                    state.resubmits_left = max(0, state.resubmits_left - 1)
```

On a resubmit, `state.submissions.get(...)` at line 475 returns the **live list**
stored in the dict — `prior` is an alias, not a snapshot. The `append` at line 487
therefore also appends to `prior`. By the time the no-op comparison runs at line
494, `prior[-1]` **is the just-appended new record**, so line 495 evaluates
`is_same_answer(new_answer, new_answer)` — trivially `True`, every time. The
token-burn branch at line 498 is unreachable for any resubmit.

(On a *first* submission the `.get(..., [])` default is a fresh detached list, so
`prior` stays empty and the first-submit path behaves correctly — which is why the
bug only shows on resubmits.)

The same aliasing also breaks line 488: `superseded_id` picks up the **new**
submission's own id rather than the previous one. Today that's masked because
`no_op` is always `True` and line 504 nulls it out, but it would surface the moment
the no-op check alone were fixed — both reads of `prior[-1]` need the snapshot.

### Repro

Drop this next to `practice_questions.json` in the kit root and run
`python repro_token_bug.py`:

```python
"""Repro: practice-server resubmit-token pool never decrements."""
import asyncio
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from cup_kit.practice_server import _Config, build_app
from cup_kit.protocol import RoundStatus

cfg = _Config(
    host="127.0.0.1", port=0, start_delay=0, round_seconds=3600,
    questions_path=Path(__file__).resolve().parent / "practice_questions.json",
    once=True,
)
app, state, stop = build_app(cfg)

# Activate round 1 directly (avoids the WS-connect lifecycle gate).
r = state.rounds[0]
r.status = RoundStatus.ACTIVE
r.started_at = datetime.now(timezone.utc)
state.current_idx = 0
qid = r.questions[0].question_id

client = TestClient(app)
HDRS = {"Authorization": "Bearer repro-token"}

def submit(answer: str) -> dict:
    resp = client.post("/v1/submit", headers=HDRS, json={
        "question_id": qid,
        "answer_text": answer,
        "reasoning": "x" * 120,
        "source_docs": [],
    })
    assert resp.status_code == 200, resp.text
    return resp.json()

first = submit("answer alpha")
print(f"1st submit: no_op={first['no_op']}  tokens_remaining={first['tokens_remaining']}")

for i, ans in enumerate(["answer beta", "answer gamma", "answer delta", "answer epsilon"], start=2):
    r2 = submit(ans)  # DIFFERENT answer each time => should burn a token
    print(
        f"submit #{i} (new answer {ans!r}): no_op={r2['no_op']}  "
        f"tokens_remaining={r2['tokens_remaining']}  "
        f"superseded_submission_id={r2['superseded_submission_id']}"
    )
```

Observed output on stock v0.1.5 (4 distinct resubmits, expected `no_op=False` and
3 → 2 → 1 → 0 with the 4th rejected or floored):

```
1st submit: no_op=False  tokens_remaining=3
submit #2 (new answer 'answer beta'):    no_op=True  tokens_remaining=3  superseded_submission_id=None
submit #3 (new answer 'answer gamma'):   no_op=True  tokens_remaining=3  superseded_submission_id=None
submit #4 (new answer 'answer delta'):   no_op=True  tokens_remaining=3  superseded_submission_id=None
submit #5 (new answer 'answer epsilon'): no_op=True  tokens_remaining=3  superseded_submission_id=None
```

### Suggested fix

Minimal patch — snapshot the list before the append mutates it:

```diff
-            prior = state.submissions.get(body.question_id, [])
+            prior = list(state.submissions.get(body.question_id, []))
```

We applied exactly this one-liner and re-ran the repro: tokens decrement 3 → 2 → 1 → 0,
`no_op=False` on changed answers, and `superseded_submission_id` correctly reports the
prior submission's id — both `prior[-1]` reads are fixed at once.

**Second layer, same area:** even with the patch, the 4th distinct resubmit is still
*accepted* at `tokens_remaining=0` — the counter just floors at zero
(`max(0, ...)` at line 498) and `_validate_submit` (lines 299–375) never returns the
`NO_TOKENS` rejection that `SubmitRejectionReason` defines (`cup_kit/protocol.py`
line 76, `NO_TOKENS = "no_tokens"`). If the live cup rejects on exhaustion, the
practice server should too, e.g. inside the submit handler after the prior-snapshot:

```python
if prior and not scorer.is_same_answer(prior[-1].answer_text, body.answer_text) \
        and state.resubmits_left <= 0:
    return JSONResponse(SubmitRejectedResponse(
        reason=SubmitRejectionReason.NO_TOKENS,
        tokens_remaining=0,
    ).model_dump(mode="json"))
```

(It can't live in `_validate_submit` as-is because that function sees neither the
token count nor the scorer — passing them in works too.)

### Why this one matters most

The practice server is the only rehearsal environment teams get, and this bug makes
it **strictly more lenient** than the documented rules: unlimited, free answer
revisions per round. Any team that tunes a resubmit-until-correct loop against
practice (the immediate `correct`/`points_awarded` in the submit response actively
invites this) will walk into the live cup with a strategy that assumes far more than
3 tokens per round — and the live server will presumably start rejecting or, worse,
silently superseding good answers once tokens run out. We'd rank fixing this above
everything else in this report.

---

## Bug 2 — Rejected submissions hardcode `tokens_remaining=0` (MEDIUM)

### Symptom

Every `SubmitRejectedResponse` reports `tokens_remaining: 0` regardless of the
actual pool — including rejections that have nothing to do with tokens
(`answer_empty`, `round_not_yet_open`, `reasoning_too_short`, ...).

### Code reference

`cup_kit/practice_server.py`, `_validate_submit` (lines 299–375): all **ten**
`SubmitRejectedResponse(...)` constructions pass a literal `tokens_remaining=0`
(lines 306, 311, 319, 326, 335, 343, 349, 358, 368, 373). Representative:

```python
303        if not body.answer_text.strip():
304            return SubmitRejectedResponse(
305                reason=SubmitRejectionReason.ANSWER_EMPTY,
306                tokens_remaining=0,
307            )
```

### Impact

An agent that reads token state off the wire gets told "you have nothing left" by
any trivially-rejected submission — e.g. one `round_not_yet_open` rejection during
the live 3-2-1-Go gate would make a token-aware agent believe its pool is empty and
stop repairing wrong answers for the rest of the round. This is the strict-direction
mirror of bug 1: between the two, **no token figure the practice server emits is ever
accurate after the round starts** (accepted responses always say 3, rejections always
say 0). If the live server shares this handler shape, bug 2 bites there too.

### Suggested fix

Thread the real count through: `_validate_submit(body, current_round,
start_delay_seconds, resubmits_left)` and use `tokens_remaining=resubmits_left`
in each rejection. The caller already holds the lock and has `state.resubmits_left`
in scope, so this is mechanical.

---

## Bug 3 — WS endpoint accepts the bearer token as `?token=` (LOW here / MEDIUM if shared with live)

### Code reference

`cup_kit/practice_server.py`, the `/v1/team/events` WebSocket handler:

```python
544        async def team_events(ws: WebSocket) -> None:
545            # WebSocket auth: prefer headers, fall back to ?token=.
546            token_header = ws.headers.get("authorization") or ws.headers.get("x-cup-auth") or ""
547            token_qs = ws.query_params.get("token", "")
548            raw = token_header[7:].strip() if token_header.lower().startswith("bearer ") else token_header.strip()
549            if not raw:
550                raw = token_qs.strip()
```

Line 547 reads the token from the query string; lines 549–550 fall back to it when
no auth header is present.

### Impact

On the loopback practice server this is harmless. But the kit's docstrings say the
wire surface mirrors the live cup, so if the **live** server shares this auth path,
teams could connect with `wss://...?token=<team-secret>` — and URLs, unlike headers,
are routinely captured in reverse-proxy access logs, load-balancer logs, and browser
history. A leaked team token on competition day means submission impersonation.

### Suggested fix

Drop the fallback — it has no consumer. The kit's own client authenticates the WS
exclusively via headers (`cup_kit/client.py` lines 159–165: `_open_ws` passes
`Authorization` and `X-Cup-Auth` through `websockets.connect(url,
additional_headers=headers)` and never appends a query parameter), so removing lines
547 and 549–550 server-side breaks nothing shipped in the kit. If some non-kit
consumer genuinely needs query-string auth, at minimum keep it out of the live
deployment.

---

## Bug 4 — README points at a test suite that isn't in the distribution (LOW)

### Symptom

README.md's "Verify your install" step (line 19) is:

```bash
python -m pytest tests/
```

That command fails immediately in a fresh checkout:

```
ERROR: file or directory not found: tests/
```

### Details

> **PROVENANCE CAVEAT — verify against the original kit archive before reporting this
> one.** The `.gitignore` in our checkout was extended on our side before the first
> commit (it lists our local scripts and a timestamped `test_runs/` dir), and `tests/`
> sits in that same edit. It is likely the distributed kit DID ship `tests/` and our
> repo simply excludes it. If `diff -r <original-kit-download> officeqa-cup-kit-v0.1.5/`
> shows `tests/` in the archive, drop this bug from the operator report — it's our
> packaging, not theirs. The `CONTRACT_TEST.md` absence may be the same situation.

- `tests/` is absent from our checkout while the README both prescribes running it
  (line 19) and lists it in the "What's in this kit" tree (line 177:
  `└── tests/  # what 'python -m pytest tests/' runs`). A `pytest.ini` ships at the
  kit root.
- `cup_kit/protocol.py` (line 17) says "If you're editing the kit and the
  contract test fails, follow ``CONTRACT_TEST.md`` at the kit root" — no
  `CONTRACT_TEST.md` in our checkout.

### Impact

Cosmetic but front-loaded: it's the *first* command a team runs after install, and it
fails. Teams either waste time wondering whether their environment is broken, or skip
install verification entirely — which is the one step that would catch real dependency
problems before competition day.

### Suggested fix

Either ship `tests/` (and `CONTRACT_TEST.md`) in the kit, or remove `tests/` from the
README (lines 19–23 and 177) and the `CONTRACT_TEST.md` pointer from
`cup_kit/protocol.py`, replacing the verify step with something that works in the
distributed checkout, e.g. `python practice_server.py --once --round-seconds 5`
against the stock `reference_agent.py`.

---

## Practice-vs-live skew, summarized

The kit's stated goal is "the agent you build here is the same agent you'll run on
competition day." Bugs 1 and 2 undermine exactly that:

- **Bug 1 makes practice lenient**: unlimited free resubmits, no `no_tokens`
  rejections, `no_op` always true. Teams will calibrate resubmit-heavy strategies
  that the live cup (if it enforces `MAX_RESUBMITS=3`) will punish — likely at the
  worst possible moment, mid-round on competition day.
- **Bug 2 makes the wire data strict**: any rejection claims zero tokens, so
  defensive agents may under-use tokens they actually still have.
- Bug 3 is a security-hygiene question for the live deployment rather than a skew.
- Bug 4 just costs each team a few confused minutes at install time.

Happy to share the repro script as a file, test against a patched build, or expand on
any of this — whichever channel works for you. And thanks for the kit overall: the
typed protocol layer and the instant-feedback practice loop made integration genuinely
pleasant.
