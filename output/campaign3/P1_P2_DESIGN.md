# Campaign 3 — Priority 1 + Priority 2 Design Document

**Date**: 2026-06-01
**Author**: campaign-3 design-research workflow (architect synthesis)
**Status**: DESIGN — no code in this document has been implemented; P0 freeze is in effect.
**Inputs**: UID0140/UID0150/UID0084 trace analyses, corpus sizing analysis
(`corpus_sizing_analysis.md`), long-series question survey
(`long_series_question_survey.json` + summary), citations API probe (blocked —
`citations_api_probe_results.md`), three adversarial verdicts, and the existing
architecture (`agent/agent.py`, `agent/tools.py`, `agent/skills/system_prompt.md`).

---

## 0. Executive summary — what the research changed about the brief

`NEXT_CAMPAIGN.md` framed Priority 1 as "the 1M-context single-extraction architecture
fixes the UID0140/UID0150 long-series class" and Priority 2 as "assert every distinctive
multi-word question phrase survives into keyword layers 1/2." **Both framings were
refuted by the adversarial review and must not be implemented as written.** The evidence:

1. **UID0140 and UID0150 are NOT extraction failures.** UID0150's four campaign-2 runs
   extracted identical, correct values and produced an identical wrong answer (a
   modeling-order convention encoded in the terminology dictionary). UID0140's cleanest
   run (ptc_C_r3) achieved everything single-context extraction would deliver —
   complete, error-free, source-grounded values — and still answered wrong, because the
   CY-literal interpretation was committed at write_plan, before any document was read.
   A 1M read collapses *variance* on UID0140 (4 wrong answers converge to 1 wrong
   answer) but adds **zero exact-match score** on these two UIDs.

2. **The extraction architecture still has a real target — it is just a different set of
   questions.** The survey found 25 fixable wrong-or-unstable multi-value questions; for
   ~17 of them (the "extraction-root-cause targets", §6.3) the binding failure IS
   retrieval/assembly: 1-2 values misread out of 5-40, values pulled from the wrong
   vintage, or half the series never assembled. Multi-value questions fail at 36% vs 17%
   for the rest. This is where P1's score gain lives. Expected realistic gain:
   **+3 to +6 questions** (not the brief's ~4-6 from UID0140/0150).

3. **The brief's ">8 values" routing threshold misses 11 of 25 targets.** Routing must
   key on V ≥ 5 values AND E ≥ 2 editions (primary path), per the survey.

4. **The brief's P2 multi-word-phrase assertion has zero discriminative power** on the 8
   UID0084 traces and falsely flags all 3 correct runs. The verified separator is a
   **single-word, dictionary-anchored check**: a question word that appears in a
   `government_finance` dictionary entry's canonical term (here: "computed") must
   survive into `plan.data_needed` AND at least one keyword. This separates all 8
   observed runs (5 wrong / 3 correct) with 0 false positives, and a vocabulary
   experiment against the live dictionary (this document, §9.2) shows it flags a mean of
   0.42 words/question vs 5.41 for the naive rule.

5. **Two hard prerequisites block P1 implementation**: (a) the Citations API has never
   been exercised in this project — the live probe was blocked by a dead
   `ANTHROPIC_API_KEY` (401, expired/deactivated key); (b) the planned raw-SDK
   extractor cannot authenticate from this environment until a valid API credential
   is provisioned. This is an operator action, not code.

**Bottom line**: P1 is redesigned as a *citations-grounded series extractor for the
extraction-root-cause target class*, with anti-regression machinery for the 25
currently-correct questions that will also route to it. P2 is redesigned as a
*code-level dictionary-anchored plan check* plus a *prompt-level source-commit gate*.
UID0140/UID0150 are explicitly out of scope for both (they need terminology-dictionary
rule fixes — a separate, later workstream).

---

# PART I — P1: `agent/citation_extractor.py`

## 1. Module API

New file `agent/citation_extractor.py`. Pure-Python module, raw `anthropic` SDK (NOT the
claude_code_sdk / CLI path used by the rest of the agent). No imports from
`agent/agent.py` (to avoid cycles); it imports only `agent/tools.py` (`DocumentStore`).

```python
"""
Citations-grounded series extraction over Treasury Bulletin table sections.

Reads whole table-series in ONE Messages API call with citations enabled,
mechanically verifies every returned value against the supplied document
blocks, and returns verified values with per-edition provenance.

This module NEVER selects vintages and NEVER interprets questions - it is a
retrieval mechanism. The orchestrator's vintage policy and semantic plan
remain the deciders.
"""
from dataclasses import dataclass, field

MODEL = "claude-opus-4-8"
MAX_INPUT_TOKENS_PER_CALL = 350_000     # est. tokens = chars / 3.6 (corpus convention)
MAX_OUTPUT_TOKENS = 32_000
CALL_TIMEOUT_SECONDS = 600
MAX_CALLS_PER_QUESTION = 2              # enforced by the MCP tool wrapper, not here


@dataclass
class TableSection:
    edition: str            # "treasury_bulletin_1994_06.txt"
    table_id: str | None    # "FFO-1" or None (pre-1976 / located by title)
    heading: str            # the printed "TABLE FFO-1.--Summary of ..." line
    text: str               # full section text (heading -> next TABLE heading, incl ", con.")
    char_start: int         # offset into the edition file (for traceability)
    char_end: int
    locate_method: str      # "anchor" | "toc_page_window" | "title_window" | "whole_edition"


@dataclass
class ExtractedValue:
    edition: str
    period_label: str        # e.g. "1994 - Jan." exactly as printed
    value_str: str           # digit string exactly as printed ("15248", "r 120,312")
    value: float | None      # parsed numeric (None if unparseable)
    flags: str               # "r" / "p" / footnote markers / ""
    block_index: int | None  # index of the cited content block (None if uncited)
    block_text: str          # full text of the block the value was verified against
    table_heading: str       # heading of the section the block belongs to
    verified: bool           # passed mechanical verification (section 4)
    cited: bool              # the API attached a citation covering this value


@dataclass
class ExtractionResult:
    status: str                         # "ok" | "partial" | "failed" | "unavailable"
    values: list[ExtractedValue] = field(default_factory=list)
    missing: list[dict] = field(default_factory=list)   # [{"period":..., "reason":...}]
    editions_loaded: list[str] = field(default_factory=list)
    editions_missing_table: list[str] = field(default_factory=list)
    n_calls: int = 0                    # API calls made (batching + retries)
    usage: dict = field(default_factory=dict)            # summed token usage
    cost_usd: float = 0.0
    error: str | None = None
    raw_response_paths: list[str] = field(default_factory=list)  # JSON dumps for tracing


# ---------------------------------------------------------------------------
# Public API (called by the MCP tool wrapper in agent.py)
# ---------------------------------------------------------------------------

def extract_series(
    doc_store,                     # tools.DocumentStore (reuses its file cache)
    editions: list[str],           # candidate bulletin filenames, from the plan
    table_id: str,                 # "FFO-1" etc.; "" if unknown
    table_title_keywords: list[str],   # e.g. ["Summary of Fiscal Operations"]
    values_needed: str,            # natural-language spec of rows/columns/periods
    uid: str | None = None,        # for trace file naming
    trace_dir: str | None = None,
) -> ExtractionResult:
    """Top-level entry point. Locate -> batch -> call -> verify -> (retry) -> result."""


# ---------------------------------------------------------------------------
# Stage 1: deterministic location (no LLM)
# ---------------------------------------------------------------------------

def locate_table_sections(
    doc_store, editions: list[str], table_id: str, title_keywords: list[str],
) -> tuple[dict[str, TableSection], list[str]]:
    """Per edition: regex-locate the table section.
    Returns (sections_by_edition, editions_where_not_found)."""


# ---------------------------------------------------------------------------
# Stage 2: request assembly
# ---------------------------------------------------------------------------

def plan_batches(sections: dict[str, TableSection]) -> list[list[str]]:
    """Era-aware batching: greedy chronological packing of editions into batches whose
    summed est. tokens (chars/3.6) stay under MAX_INPUT_TOKENS_PER_CALL.
    One-edition overlap between consecutive batches (series continuity)."""

def build_documents(sections: dict[str, TableSection], batch: list[str]) -> list[dict]:
    """One CUSTOM CONTENT document per edition; one content block per table row.
    See section 3 for exact shapes."""


# ---------------------------------------------------------------------------
# Stage 3: the API call
# ---------------------------------------------------------------------------

def make_client():
    """Credential resolution with stale-key fallback (section 3.4). Returns
    anthropic.Anthropic or None (=> ExtractionResult(status='unavailable'))."""

def call_extraction(client, documents: list[dict], values_needed: str) -> "anthropic.types.Message":
    """One streaming Messages call with citations enabled (section 3)."""


# ---------------------------------------------------------------------------
# Stage 4: mechanical verification (no LLM)
# ---------------------------------------------------------------------------

def parse_and_verify(
    message, sections: dict[str, TableSection], blocks_by_doc: dict[str, list[str]],
) -> tuple[list[ExtractedValue], list[dict]]:
    """Parse VALUE lines, map citations to blocks, verify digit strings.
    Returns (values, failures). See section 4."""
```

**What the orchestrator passes in** (via the MCP tool, section 5): the candidate edition
list and table identity *from its own Phase-1 plan*, plus a values-needed description.
**What comes back**: a compact provenance table (tool-result text) AND the structured
values bound into the orchestrator's Python REPL (PTC discipline, section 5.3).

## 2. Document selection — which bulletins/pages get loaded

Directly implements the corpus-sizing recommendation ("two-stage table-targeted
extraction"). **Whole bulletins are never loaded** except as a last-resort per-edition
fallback.

### 2.1 Stage 1 — deterministic locate (`locate_table_sections`)

Per edition, in order, stop at first success:

1. **Table-ID anchor** (covers ~72-99% of post-1976 editions, per corpus analysis):
   regex `^TABLE\s+{table_id}\.(--|—|-)` (handles em-dash, double-hyphen, OCR single
   hyphen) on `doc_store.get_text(edition)`. Slice from the anchor to the next
   `^TABLE\s+[A-Z]` heading. Then scan forward for `, con.` continuation headings of the
   same table ID and append those slices.
2. **TOC page-number window**: parse the edition's Table of Contents for the table ID →
   printed page N → locate printed-page-number lines (longest near-monotone increasing
   subsequence of standalone integers, which filters chart-axis noise — corpus analysis
   §5) → slice pages N-1 .. N+3.
3. **Title-keyword window**: find the first line matching all `table_title_keywords`
   (case-insensitive, word order free) → slice ±2 pages around it.
4. **Whole edition** (last resort, only when the edition is < 250K chars ≈ 70K tokens;
   otherwise mark the edition as `editions_missing_table` and let the orchestrator's
   subagent fallback handle it).

Pre-1976 editions have no table IDs (`table_id=""`): start at step 3.

### 2.2 Stage 2 — era-aware batching (`plan_batches`)

Capacity numbers from the corpus analysis (tokens = chars/3.6):

| Input class | Typical size | Consequence |
|---|---|---|
| Single table section (modern) | ~4.7K chars ≈ 1.3K tokens | 76 editions ≈ 100K tokens → ONE call |
| Per-edition 4-page window | ~16-21K chars ≈ 4.5-6K tokens | 76 editions ≈ 350K tokens → ONE call |
| Whole modern bulletin | ~460K chars ≈ 128K tokens | max 7 per call |
| Whole 1970s monthly | ~800K-1.3M chars ≈ 220-360K tokens | max 2-3 per call |

Algorithm: sort located sections chronologically; greedily pack editions into batches
until the next edition would push estimated tokens over `MAX_INPUT_TOKENS_PER_CALL`
(350K — deliberately well under the 1M window so prompt + output + thinking always fit,
and so a single call stays in the $1.75-input range). When more than one batch results,
repeat the LAST edition of batch *k* as the FIRST edition of batch *k+1* (one-edition
overlap). Each batch is one independent API call; results are merged by
(edition, period_label) with batch-overlap duplicates deduplicated (and checked for
agreement — disagreement on an overlapped edition marks both copies unverified).

In practice: table-section location succeeds → almost everything is a single call. The
multi-batch path exists for the whole-edition fallback on big monthlies.

## 3. The extraction call — exact Messages API parameters

### 3.1 Document blocks: custom content, NOT plain text

The corpus analysis flags plain-text sentence chunking as the #1 citations risk: pipe
table rows have no sentence punctuation, so server-side chunking is unpredictable
(whole-table chunks → useless citation granularity). Therefore:

**One `document` block per edition, with `source.type: "content"` (custom content), one
inner content block per table row.** Citations on custom content documents come back as
`content_block_location` objects (`start_block_index` / `end_block_index`) — block
indices we control, mapping deterministically to rows. This also sidesteps the
char-index/multi-byte (em-dash) ambiguity entirely.

```python
def build_documents(sections, batch):
    documents = []
    blocks_by_doc = {}   # edition -> list[str], same order as the content blocks
    for edition in batch:
        sec = sections[edition]
        rows = []
        # Row splitting: every line of the section is a block; lines starting with '|'
        # are table rows; heading/prose lines are kept as their own blocks so the
        # model sees column headers and footnotes with the same provenance scheme.
        for line in sec.text.splitlines():
            if not line.strip():
                continue
            rows.append(f"[{edition} | {sec.table_id or 'no-id'}] {line}")
        blocks_by_doc[edition] = rows
        documents.append({
            "type": "document",
            "source": {
                "type": "content",
                "content": [{"type": "text", "text": r} for r in rows],
            },
            "title": edition,
            "citations": {"enabled": True},
            # cache_control goes on the LAST document of the batch only (see 3.3)
        })
    documents[-1]["cache_control"] = {"type": "ephemeral"}
    return documents, blocks_by_doc
```

Every block is prefixed `[<edition> | <table-id>]` so that even if citation objects are
missing/malformed, the cited_text itself carries provenance, and so the model cannot
confuse rows from different editions.

### 3.2 The call

```python
def call_extraction(client, documents, values_needed):
    with client.messages.stream(            # streaming is REQUIRED for large input on opus-4-8
        model=MODEL,
        max_tokens=MAX_OUTPUT_TOKENS,
        thinking={"type": "adaptive"},
        output_config={"effort": "high"},    # extraction is mechanical; max overthinks
        system=EXTRACTOR_SYSTEM_PROMPT,      # frozen string, below
        messages=[{
            "role": "user",
            "content": documents + [{"type": "text", "text": values_needed_prompt(values_needed)}],
        }],
        timeout=CALL_TIMEOUT_SECONDS,
    ) as stream:
        return stream.get_final_message()
```

Constraints honored (verified against the Claude API documentation / opus-4-8 surface):

- **No `temperature`/`top_p`/`top_k`** (400 on opus-4-8).
- **No structured outputs** — citations are documented incompatible with
  `output_config.format` (400). We parse a line-oriented text format instead (3.5).
- **Streaming** — the SDK refuses large non-streaming calls.
- **Citations stay enabled on every call** including retries — toggling citations
  invalidates the prompt cache.
- `thinking: {"type": "adaptive"}` is compatible with citations (to be confirmed by the
  probe; if the probe shows an incompatibility, drop thinking — extraction does not need it).

### 3.3 Prompt caching

`cache_control: {"type": "ephemeral"}` (5-min TTL) on the last document block. Documents
render before the trailing text block, so the entire document set is the cached prefix
and the values-needed text is the volatile suffix. Pays off on:
- the verification-failure retry (same documents, corrective question) — read at 0.1x;
- a second `extract_series_with_citations` call on the same question (different
  values_needed, same table family).

The opus-4-8 minimum cacheable prefix is 4,096 tokens; even a 5-edition table-section
request (~7K tokens) clears it. Cost model per call (at $5/M in, $25/M out):
~100K-token call ≈ $0.55 write / $0.05 read; ~350K-token call ≈ $1.90 write / $0.18 read.

### 3.4 Credential resolution (`make_client`) — the deployment blocker

The probe established: `ANTHROPIC_API_KEY` in this environment is dead (401), it *shadows*
the SDK's profile auto-discovery, and the eval harness is unaffected (CLI credentials).
The extractor must therefore resolve credentials defensively:

```python
_CLIENT = None          # module-level cache; resolution runs once per process
_CLIENT_RESOLVED = False

def make_client():
    global _CLIENT, _CLIENT_RESOLVED
    if _CLIENT_RESOLVED:
        return _CLIENT
    candidates = []
    if os.environ.get("OFFICEQA_CITATIONS_API_KEY"):          # explicit override, highest priority
        candidates.append({"api_key": os.environ["OFFICEQA_CITATIONS_API_KEY"]})
    candidates.append({})                                      # SDK default chain as-is
    for kwargs in candidates:
        try:
            c = anthropic.Anthropic(max_retries=2, **kwargs)
            c.models.retrieve(MODEL)                           # cheap auth preflight, no inference
            _CLIENT = c; _CLIENT_RESOLVED = True; return c
        except anthropic.AuthenticationError:
            continue
        except Exception:
            continue
    # Stale-key fallback: a dead exported ANTHROPIC_API_KEY shadows the SDK credential chain.
    stale = os.environ.pop("ANTHROPIC_API_KEY", None)
    try:
        c = anthropic.Anthropic(max_retries=2)
        c.models.retrieve(MODEL)
        _CLIENT = c; _CLIENT_RESOLVED = True; return c
    except Exception:
        if stale is not None:
            os.environ["ANTHROPIC_API_KEY"] = stale            # restore; do not break the CLI path
    _CLIENT = None; _CLIENT_RESOLVED = True
    return None
```

`make_client() is None` → `ExtractionResult(status="unavailable")` → the MCP tool
returns `CITATION_EXTRACTOR_UNAVAILABLE` → the orchestrator falls back to subagents
(section 6). **A dead credential can therefore never zero out an eval run** — it
degrades to exactly the campaign-2 architecture.

> Operator action required before P1 validation: export
> `OFFICEQA_CITATIONS_API_KEY=<valid key>` for eval runs (the probe script documents
> the unblock steps: `citations_api_probe_results.md` §How to unblock).

### 3.5 Extractor prompt design

System prompt (frozen string — no timestamps/UIDs, so it is byte-stable for caching):

```
You are a precise table-data extractor for U.S. Treasury Bulletin documents.
You receive table sections from one or more bulletin editions as documents,
and a specification of which values to extract.

Rules:
1. Report ONLY values printed in the supplied documents. Never compute, derive,
   interpolate, or recall values from memory.
2. Report each value EXACTLY as printed: keep minus signs and parentheses, do not
   add or remove digit separators, do not rescale units, keep 'r'/'p' flags and
   footnote markers (write them in the flags field).
3. Cite the table row each value comes from.
4. When the same period appears in multiple supplied editions, report EVERY
   edition's printed value as a separate line. Never choose between editions.
5. If a requested period or value is not present in the supplied documents,
   report it as MISSING with a one-line reason. Never substitute a similar row,
   a nearby period, or a different column.
6. Watch for sub-tables with inverted sign conventions (e.g. "Total financing"
   rows mirror "Total surplus or deficit" rows with opposite sign). Extract from
   the row whose label matches the request, never from its mirror.

Output format - one line per (edition, period, value), then missing entries:
VALUE | <edition filename> | <period label exactly as printed> | <value exactly as printed> | <flags or ->
MISSING | <requested period> | <reason>
Do not output anything else after the last line.
```

User-message trailer (after the document blocks):

```
EXTRACTION REQUEST
Table: {table_id or title keywords}
Values needed: {values_needed verbatim from the orchestrator}

Remember: every edition's printed value separately; exact printed form; cite rows;
MISSING for anything not present.
```

Rule 6 is generic anti-confusion guidance derived from the UID0140 r2 transcription
error (Jan-1994 read from the inverted-sign financing sub-table) — it names a structural
property of FFO-type tables, not a specific question.

## 4. Mechanical verification

Two independent layers; both run in `parse_and_verify` with **no LLM involvement**.

**Layer 1 — supplied-blocks check (always available, citation-independent).**
For each parsed `VALUE` line:
1. The claimed edition must be one of the supplied documents.
2. `digits(value_str)` (strip everything but digits and minus) must appear in
   `digits(block)` of at least one block of that edition's document, AND that block must
   also contain the period label (fuzzy: all alphanumeric tokens of the period label
   present in the block). The matching block becomes `block_text` / `block_index`.

This is the same grounding standard as Phase 4.75 (digit string must exist in claimed
source), executed in the extractor instead of the orchestrator REPL, against the exact
text we supplied.

**Layer 2 — citation check (when the API returns citations).**
For each text block of the response carrying citations: collect
`content_block_location` objects → `(document_index, start_block_index..end_block_index)`
→ the cited blocks' text. A `VALUE` line is `cited=True` if some citation attached to
the response text containing it points to a block whose digits contain the value's
digits. Layer 2 failures with Layer 1 passes are recorded (`cited=False, verified=True`)
— useful probe data, not a rejection.

| Layer 1 | Layer 2 | Status |
|---|---|---|
| pass | pass | `verified=True, cited=True` — gold |
| pass | fail/absent | `verified=True, cited=False` — accepted (citations are belt-and-suspenders) |
| fail | any | `verified=False` — never enters the result values used downstream |

**On verification failure** (any requested value where every reported line failed
Layer 1, or any `MISSING` entry the orchestrator's plan says must exist):

1. **One corrective retry** (cache-hit, cheap): re-send the same documents (identical
   prefix → cache read) with an appended correction:
   `"These reported values failed verification against the documents: [...]. These
   requested periods are missing: [...]. Re-extract ONLY these, citing the exact rows."`
   Merge retry results through the same verification.
2. **Still failing** → `status="partial"`. The tool result text lists verified values
   AND explicitly lists the unverified/missing periods with the instruction:
   `"For the periods listed as MISSING/UNVERIFIED, dispatch run_parallel_subagents as
   you would have without this tool."` The orchestrator then uses the existing path for
   the gaps. (This composition is safe: both paths produce values that flow through the
   same vintage policy and Phase 4.75 grounding.)
3. **Total failure** (zero verified values, or the API call itself errored after SDK
   retries) → `status="failed"` → tool text instructs full fallback to subagents.

## 5. MCP tool registration — `extract_series_with_citations`

### 5.1 Where it hooks in

`Agent._build_orchestrator_mcp_server()` (agent/agent.py:733). The new tool is
registered exactly like `run_parallel_subagents` (agent.py:1032-1148): an `@tool`-decorated
async closure appended to `tools` before `create_sdk_mcp_server(...)`, capturing
`agent_self`, `doc_store`, and `cwd`. Three code touch-points:

1. **agent.py:57** — `_ORCHESTRATOR_MCP_TOOL_NAMES`: no change (that list is only for the
   doc-tool subset). Instead:
2. **agent.py:67-74** — `_ORCHESTRATOR_TOOLS`: append
   `"mcp__officeqa__extract_series_with_citations"`.
3. **agent.py:~1148** (after `tools.append(run_parallel_subagents)`) — register the new
   tool:

```python
        # --- extract_series_with_citations (P1, campaign 3) ---
        from . import citation_extractor

        @tool(
            "extract_series_with_citations",
            (
                "Extract a multi-value table series from MANY bulletin editions in one "
                "citations-grounded read, instead of dispatching document search subagents. "
                "Use ONLY when the plan needs >= 5 corpus table values spanning >= 2 editions "
                "of the same recurring table. Returns every edition's printed value with "
                "row-level provenance; the values are also bound into python_repl as the "
                "variable `citation_extract`. This tool never selects vintages and never "
                "interprets the question - the Vintage policy and your semantic plan still govern."
            ),
            {
                "type": "object",
                "properties": {
                    "editions": {
                        "type": "array", "items": {"type": "string"},
                        "description": "Candidate bulletin filenames from the plan (complete list).",
                    },
                    "table_id": {
                        "type": "string",
                        "description": "Printed table ID, e.g. 'FFO-1', 'FD-2', 'MQ-3'. Empty string if unknown or pre-1976.",
                    },
                    "table_title_keywords": {
                        "type": "array", "items": {"type": "string"},
                        "description": "Words from the printed table title, e.g. ['Summary', 'Fiscal Operations'].",
                    },
                    "values_needed": {
                        "type": "string",
                        "description": (
                            "Precise description of the rows/periods and column(s) to extract, e.g. "
                            "'the Total surplus or deficit (-) column value for each printed annual row "
                            "1989 through 2013, plus the 2025 Est. row'. Include the column header wording "
                            "from the plan and the exact period range."
                        ),
                    },
                },
                "required": ["editions", "values_needed", "table_id", "table_title_keywords"],
            },
        )
        async def extract_series_with_citations(args):
            # call-budget guard
            agent_self._citation_calls = getattr(agent_self, "_citation_calls", 0) + 1
            if agent_self._citation_calls > citation_extractor.MAX_CALLS_PER_QUESTION:
                return {"content": [{"type": "text", "text":
                    "CITATION_EXTRACTOR_BUDGET_EXHAUSTED: you have already used this tool twice. "
                    "Fall back to run_parallel_subagents for any remaining values."}]}
            try:
                # run the (blocking, network-bound) extraction off the event loop
                result = await asyncio.get_running_loop().run_in_executor(
                    None,
                    lambda: citation_extractor.extract_series(
                        doc_store=doc_store,
                        editions=args["editions"],
                        table_id=args.get("table_id", ""),
                        table_title_keywords=args.get("table_title_keywords", []),
                        values_needed=args["values_needed"],
                        uid=agent_self.uid,
                        trace_dir=str(Path(agent_self._trace_file.name).parent) if agent_self._trace_file else None,
                    ),
                )
            except Exception as e:
                return {"content": [{"type": "text", "text":
                    f"CITATION_EXTRACTOR_FAILED: {e}. Fall back to run_parallel_subagents."}], "is_error": True}

            agent_self._trace_citation_extraction(result)        # new trace entry type

            if result.status == "unavailable":
                return {"content": [{"type": "text", "text":
                    "CITATION_EXTRACTOR_UNAVAILABLE: no API credential. "
                    "Fall back to run_parallel_subagents exactly as if this tool did not exist."}]}
            if result.status == "failed":
                return {"content": [{"type": "text", "text":
                    f"CITATION_EXTRACTION_FAILED: {result.error}. Fall back to run_parallel_subagents."}]}

            # PTC binding: verified values land in the REPL as data, never re-typed by the model
            verified = [v.__dict__ for v in result.values if v.verified]
            agent_self.repl._globals["citation_extract"] = verified

            lines = [f"CITATION_EXTRACTION status={result.status}  "
                     f"verified={len(verified)}  unverified={sum(1 for v in result.values if not v.verified)}  "
                     f"missing={len(result.missing)}  cost=${result.cost_usd:.2f}"]
            lines.append("edition | period | value | flags | verified")
            for v in result.values:
                lines.append(f"{v.edition} | {v.period_label} | {v.value_str} | {v.flags or '-'} | {v.verified}")
            for m in result.missing:
                lines.append(f"MISSING: {m['period']} - {m['reason']}")
            if result.editions_missing_table:
                lines.append(f"TABLE NOT LOCATED in: {', '.join(result.editions_missing_table)} "
                             "- dispatch run_parallel_subagents for these editions if their values are needed.")
            lines.append(
                "The verified values are bound in python_repl as `citation_extract` "
                "(list of dicts: edition, period_label, value_str, value, flags, block_text, table_heading). "
                "Compute from that variable - never re-type these numbers. "
                "For Phase 4.75, ground each used value with: "
                "assert v['value_str'].replace(',','').lstrip('rp ') in v['block_text'].replace(',','')")
            return {"content": [{"type": "text", "text": "\n".join(lines)}]}

        tools.append(extract_series_with_citations)
```

4. **agent.py `_trace_*` section** — add `_trace_citation_extraction(self, result)`
   writing a `{"type": "citation_extraction", "uid", "ts", "status", "n_values",
   "n_verified", "usage", "cost_usd", "raw_response_paths"}` entry, following the
   `_trace_result` pattern (agent.py:1181). Required so
   `regression_diagnosis_workflow.js` and `verify_ptc_trace.py` can see the new path.

### 5.2 Why this exact pattern

- Closure over `agent_self` / `doc_store` — identical to how `run_parallel_subagents`
  and `write_plan` access shared state today.
- `run_in_executor` because the raw anthropic SDK call is synchronous/blocking and the
  orchestrator's MCP server runs on the asyncio loop.
- The call-budget guard mirrors the verification-budget convention already in the
  system prompt ("at most 2 additional python_repl verification blocks").

### 5.3 PTC discipline preserved

The single most important property of campaign 2 ("PTC port") is: *document values reach
computations through code, never re-typed by the model*. The extractor preserves this:
verified values are placed directly into `agent_self.repl._globals["citation_extract"]`
by the tool (host-side Python), so orchestrator code computes from the bound variable.
The Phase 4.75 grounding assertion for these values runs against `block_text` (also
bound) — the same assert-digit-string-in-source standard, no document re-reading needed.

## 6. Orchestrator routing rule — exact prompt text

Inserted into `agent/skills/system_prompt.md` as a new subsection **immediately before**
"### Phase 2 — Delegate search to subagents" (currently line 536). Uses the survey's
routing thresholds (V ≥ 5, E ≥ 2), refined by the adversarial feedback (explicit
non-goals; explicit fallback semantics; verification-pass mode for single-edition).

```markdown
### Phase 2a — Long-series extraction routing (decide BEFORE dispatching subagents)

After write_plan, count from your plan:
- V = number of distinct corpus table values the computation needs
- E = number of distinct bulletin editions those values span (candidate_bulletins that
  must actually contribute values, not the full revision-check window)

Routing:

1. **V >= 5 AND E >= 2** (a recurring table read across multiple editions): call
   `extract_series_with_citations` INSTEAD of dispatching document search subagents for
   that series. Pass: the candidate edition list, the table ID (e.g. "FFO-1") if the
   table family has one, the printed table title keywords, and a values_needed
   description that names the exact column header wording and period range from your
   plan. Web tasks (if any) still go through run_parallel_subagents with search_tasks=[].

2. **V >= 5 AND E == 1** (many values from a single edition): dispatch search subagents
   as usual. After they report, you MAY additionally call extract_series_with_citations
   on that single edition as a verification pass; when the subagent report and the
   citation-verified extraction disagree on a value, the citation-verified value wins
   (it carries row-level provenance).

3. **V < 5**: never call extract_series_with_citations. Use the existing subagent path.

What this tool does and does not change:

- It returns EVERY edition's printed value with provenance. It never selects a vintage.
  The Vintage policy above still decides which edition's value enters the computation,
  exactly as it does for subagent reports.
- It does not interpret the question. Your semantic plan from Phase 1 still governs
  WHAT series is being extracted. If you are unsure between two interpretations, this
  tool does not resolve that - Phase 4.6 candidate arbitration does.
- Phases 3, 4, 4.5, 4.6, 4.75, and 5 are unchanged. Values returned by this tool are
  bound in python_repl as `citation_extract`; compute from that variable (never re-type
  numbers from the tool output), and run the Phase 4.75 grounding assertion against
  each used value's `block_text` field.
- If the tool returns CITATION_EXTRACTOR_UNAVAILABLE, CITATION_EXTRACTION_FAILED, or
  CITATION_EXTRACTOR_BUDGET_EXHAUSTED, fall back to run_parallel_subagents exactly as
  if this tool did not exist. If it returns status=partial, use the verified values it
  returned and dispatch run_parallel_subagents only for the periods it lists as
  MISSING/UNVERIFIED or the editions where the table was not located.
```

Also add one line to the "## Direct tools" list (system_prompt.md:910):

```markdown
- `extract_series_with_citations` — long-series extraction (V>=5 values across E>=2 editions);
  returns every edition's printed values with row provenance, bound into python_repl as `citation_extract`
```

## 7. Failure modes (from the adversarial review) and mitigations

| # | Failure mode | Source | Mitigation in this design |
|---|---|---|---|
| F1 | **Interpretation failures are untouched** — UID0140 (CY-literal plan), UID0150 (convert-then-smooth dictionary clause) will NOT be fixed; a perfect extraction of the wrong series is still wrong. | Verdict 1 | Scope honesty: these UIDs are excluded from P1 success criteria (§11). The routing prompt explicitly says the tool does not interpret. Their fix is a terminology-dictionary rule change, deferred to a separate campaign-3 workstream after P1/P2. |
| F2 | **Citations API behavior is unverified** (probe blocked): chunking on pipe tables, block-count limits, citation schema, caching with citations, absent-value behavior. | Verdict 2 | (a) The probe is gate P1-G0 — no implementation lands before it passes (§11.1). (b) Custom content blocks avoid the riskiest documented behavior (sentence chunking). (c) Layer-1 verification works without citations at all, so even "citations return nothing useful" degrades to single-call extraction + supplied-blocks verification, which is still stronger grounding than subagent prose reports. |
| F3 | **Dead raw-API credential** in this environment; stale env key shadows profile auth. | Verdict 2 | `make_client()` fallback chain + `status="unavailable"` → orchestrator falls back to subagents. Eval runs can never be zeroed by auth. Operator unblock documented (§3.4). |
| F4 | **Char-index ambiguity** (em-dash multi-byte chars; byte-vs-char offsets). | Verdict 2 | Custom content blocks → block-index citations; char offsets never used for verification. |
| F5 | **Whole-bulletin reads don't fit** for 1970s monthlies (2-3 per 900K) and the agent's CY-monthly interpretations (26 editions ≈ 3.2-3.6M tokens). | Verdict 1 | Two-stage locate means whole bulletins are never the unit of transfer; the 350K/call cap + era-aware batching handles the residual fallback case. |
| F6 | **Regression surface: 25 currently-correct questions route to the new path** (V≥5, multi-edition/recurring: UID0004/0005/0018/0022/0028/0057/0068/0102/0103/0109/0111/0112/0117/0122/0134/0136/0148/0161/0177/0182/0203/0205/0215/0246/0149). | Survey + this analysis | (a) The extractor returns all-edition values and the vintage policy still decides — the *decision* layer is unchanged, only the *retrieval* layer changes. (b) Validation (§11) includes a 6-UID regression-control runlist drawn from exactly this set, gated on zero net regression. (c) Partial-failure semantics never lose data: anything not verified falls back to subagents. |
| F7 | **Routing threshold misses targets** (the brief's ">8 values" missed 11/25). | Survey | V≥5 ∧ E≥2 primary + V≥5 ∧ E=1 verification mode, per survey. |
| F8 | **Cost/latency blowup**: a 350K-token call ≈ $1.90 and 1-5 min; a confused orchestrator could loop on the tool. | This design | MAX_CALLS_PER_QUESTION=2 enforced in the tool wrapper; 600s timeout; cost recorded per call in the trace; full-run cost impact bounded at ~30 routed questions × ≤2 calls × ≤$2 ≈ +$60-120 worst case (typical: ~+$40). |
| F9 | **Sign/mirror-table transcription** (UID0140 r2's -15,248 from the inverted "Total financing" sub-table). | Trace analysis | Extractor system-prompt rule 6 + Layer-1 verification requires the period label AND digits in the SAME block — a mirror-table row has the same digits but its block sits under a different heading; `table_heading` is returned so the orchestrator can check the heading matches the plan's table. |
| F10 | **Prompt-cache invalidation** by toggling citations between calls. | Skill/docs | Citations enabled on every extractor call unconditionally. |
| F11 | **The system-prompt edit itself touches all 133 questions** (routing section is read by every run). | Methodology | The Phase-2a section is purely additive, gated on V/E counting, and instructs "V<5 → exactly the existing path". Validation includes runlist A (mostly V<5) and the smoke pair to confirm no behavioral drift on non-routed questions. |

## 8. What stays UNCHANGED (anti-regression contract)

- **`agent/tools.py`**: untouched. DocumentStore/PythonREPL/PDFRenderer APIs unchanged
  (the extractor only *calls* `doc_store.get_text`).
- **Subagent path**: `_make_search_coro`, `_make_web_coro`, `run_parallel_subagents`,
  `SEARCH_AGENT_PROMPT`, `WEB_AGENT_PROMPT` — byte-identical. Questions with V<5 (61% of
  the set) follow exactly the campaign-2 code path.
- **Phase 1 (lookup_terminology, write_plan)**: unchanged by P1 (P2 touches write_plan,
  see Part II — the two changes are independent and separately validatable).
- **Vintage policy, row/section selection rules, Phases 3/4/4.5/4.6/4.75/5**: unchanged.
  The extractor feeds the same decision machinery that subagent reports feed.
- **`agent/run.py`, `scripts/run_sharded.py`, `scripts/run_repeats.py`, scoring**:
  untouched. The extractor lives entirely inside `Agent`.
- **Failure semantics**: every extractor failure mode maps to "behave as if the tool
  did not exist". The worst-case behavior of the system equals campaign-2 behavior plus
  one wasted tool call.

---

# PART II — P2: plan-verification step

## 9. The assertion logic (what gets checked after write_plan)

### 9.1 What was refuted and what survived

The brief's formulation ("every distinctive multi-word question phrase must appear in
keyword layers 1/2") was tested against all 8 UID0084 traces and **has zero
discriminative power** — every multi-word phrase rule either misses wrong runs or flags
correct ones, and it would force corpus-absent phrases (like "public debt outlays" — the
trap signal itself) into search keys. **Do not implement it.**

What perfectly separates the 8 runs (5 wrong / 3 correct, 0 false positives):

> **A1**: every question word that appears in the terminology dictionary's
> table-selecting vocabulary must appear (case-insensitive substring) in
> `plan.data_needed` AND in at least one keyword (any layer).
> For UID0084 the load-bearing word is "computed": absent from data_needed in all 5
> wrong runs, present in all 3 correct runs.

> **A2**: when the question contains a table-selecting term-of-art, the committed source
> table's printed title must contain that term. Catches runlistB_check_r2 (both tables
> retrieved, arbitration chose "Budget Outlays by Agencies" over "Computed Interest
> Charge"), which no post-write_plan check can catch.

### 9.2 The vocabulary (measured against the live dictionary)

Vocabulary construction was tested against `agent/finance_terminology_dictionary.yaml`
(107 entries) and all 133 questions:

| Rule | Questions with ≥1 flagged word | Mean flags/question | UID0084 flags |
|---|---|---|---|
| naive: any canonical/alias word, ≤2 entries, len≥5 | 132/133 | 8.21 | 11 words (incl. 'using', 'reported') — unusable |
| canonical-term words only, ≤1 entry, len≥6 | 132/133 | 5.41 | 8 words — unusable |
| **canonical-term words of `category: government_finance` entries only, len≥5** | **40/133** | **0.42** | **['computed', 'interest', 'outlays']** |

The government_finance restriction is principled, not tuned: those 14 entries exist
precisely to map question wording → bulletin table family (computed interest charge,
debt subject to limitation, trust account receipts, ...). Words from operation/statistics
entries (OLS, rounding, forecast) don't select tables, so dropping them from keywords
cannot cause a wrong-table answer.

Note the check is **presence-only** (necessary, not sufficient): for UID0084 it requires
'computed', 'interest', AND 'outlays' all to be present in the plan. Correct runs
naturally contain all three (iter1's data_needed: "Annual computed nominal interest
charge ... (treated as outlays)"); wrong runs lack 'computed'. Forcing 'outlays' to
*also* be present does not steer toward the outlay table — the steering harm identified
by the adversarial review applied to forcing *phrases into search keys*, not to
requiring *word presence in the plan text*.

### 9.3 Exact code

**New function in `agent/finance_terminology.py`:**

```python
_TABLE_VOCAB_STOPWORDS = frozenset({
    # generic words that appear in government_finance canonical terms but are not
    # table-selecting on their own
    "total", "federal", "government", "united", "states", "treasury", "fiscal",
    "year", "annual", "account", "accounts",
})

@lru_cache(maxsize=1)
def table_selecting_vocabulary() -> frozenset:
    """Single words from canonical_terms of government_finance dictionary entries.

    These words map question wording to a specific bulletin table family; a plan that
    drops one of them is at risk of dispatching searches to the wrong table.
    """
    data = _load()
    words = set()
    for entry in data.get("entries", []):
        if entry.get("category") != "government_finance":
            continue
        for w in re.findall(r"[a-z]+", _normalise(entry.get("canonical_term", ""))):
            if len(w) >= 5 and w not in _TABLE_VOCAB_STOPWORDS:
                words.add(w)
    return frozenset(words)
```

**Change in `agent/agent.py`:**

(a) `Agent._run_async` stores the question: `self._question_text = question` (first line
of the method); `Agent.__init__` initializes `self._question_text = None` and
`self._plan_check_retry_used = False`.

(b) The `write_plan` tool handler (agent.py:910) gains a pre-write check:

```python
        async def write_plan(args):
            try:
                # ---- P2 plan verification (campaign 3) ----
                from .finance_terminology import table_selecting_vocabulary
                question = (agent_self._question_text or "").lower()
                q_words = set(re.findall(r"[a-z]+", question))
                load_bearing = sorted(q_words & table_selecting_vocabulary())
                if load_bearing and not agent_self._plan_check_retry_used:
                    kw = args.get("keywords") or {}
                    keywords_text = " ".join(
                        kw.get("layer1", []) + kw.get("layer2", []) + kw.get("layer3", [])
                    ).lower()
                    data_needed = str(args.get("data_needed", "")).lower()
                    dropped = [w for w in load_bearing
                               if w not in data_needed or w not in keywords_text]
                    if dropped:
                        agent_self._plan_check_retry_used = True
                        return {"content": [{"type": "text", "text": (
                            "PLAN_VERIFICATION_FAILED. The question contains the table-selecting "
                            f"term(s) {dropped} (terminology-dictionary table vocabulary), but they "
                            "are missing from data_needed and/or every keyword layer. Dropping such "
                            "terms is the leading cause of wrong-table answers: the term names WHICH "
                            "bulletin table the data comes from. Call write_plan again with each of "
                            "these words present in BOTH data_needed AND at least one layer-1 or "
                            "layer-2 keyword. Do not remove any other content from your plan."
                        )}]}
                # ---- end P2 check ----
                plan_path, plan_content = _write_plan(args, cwd=cwd, uid=agent_self.uid)
                agent_self._plan_content = plan_content
            except Exception as e:
                return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
            return {"content": [{"type": "text", "text": f"Plan written to {plan_path}\n\n{plan_content}"}]}
```

Properties:
- **Deterministic, code-level, zero API cost.** No model judgment in the check itself.
- **One forced re-plan maximum** (`_plan_check_retry_used`) — the second write_plan call
  is always accepted, so a question whose plan legitimately paraphrases (or a stubborn
  model) can never loop. This also bounds worst-case cost to one extra orchestrator turn.
- The failure message tells the model exactly what to add and forbids removing content
  (so a re-plan cannot lose the parts that were already right).

### 9.4 A2 — source-commit gate (prompt change)

A post-write_plan code check cannot catch runlistB_check_r2 (the plan was fine; the
final arbitration chose the wrong table). A2 is prompt text added to system_prompt.md
"### Phase 3 — Commit to document(s)", as exception 3 (after the structural-qualifier
acceptance gate, currently ending at line 599):

```markdown
3. **Term-of-art table-title gate.** When the question's own wording contains a
   terminology-dictionary term of art that names a specific bulletin table family
   (flagged by lookup_terminology — e.g. "computed ... interest" -> the Computed
   Interest Charge table; the dictionary entry's rules name the table family), the
   committed source table's printed title must contain that term (verbatim or
   near-verbatim). If no candidate's printed title contains it, issue ONE follow-up
   search restricted to tables whose titles contain the term before committing.
   A generic word the question also contains (e.g. "outlays", "spending") never
   overrides this gate: the term of art is the more specific signal and wins the
   table-selection decision. Record in REASONING which table titles were compared.
```

This is generic (driven by dictionary metadata, the same precedence logic as the
existing corpus-wide verbatim-title rule at item 0 of "Row/section selection"), not a
UID0084-specific hack.

### 9.5 What is deliberately NOT included

- **Gapped alias matching** in `_phrase_matches` (letting "computed nominal interest"
  match the alias "computed interest"): deferred. It changes lookup behavior for all 133
  questions and is partially redundant with A1+A2. Revisit only if UID0084 still fails
  P2 validation.
- **The multi-word phrase assertion** from the brief: refuted, never to be implemented.
- **Any enforcement on lookup_terminology's term list**: the keyword drop happens before
  lookup in 4/5 wrong runs, so checking lookup inputs is useless; checking the plan
  (which the code can do against the question text directly) is the right interception
  point.

## 10. Where P2 lives — summary of changes

| Change | Type | File | Size |
|---|---|---|---|
| `table_selecting_vocabulary()` | code | `agent/finance_terminology.py` | ~25 lines |
| Question storage + retry flag | code | `agent/agent.py` (`__init__`, `_run_async`) | 3 lines |
| Plan check in `write_plan` handler | code | `agent/agent.py` | ~20 lines |
| A2 term-of-art table-title gate | prompt | `agent/skills/system_prompt.md` Phase 3 | ~10 lines |

P2 is independent of P1: it can be implemented, validated, and shipped before, after, or
without P1. **Implement and validate them separately** (methodology contract: never
confound two changes in one validation run).

---

# PART III — Validation plan

## 11. P1 validation

### Gate P1-G0 — citations probe (PREREQUISITE, blocks implementation)

Operator unblocks credentials, then:

```bash
# from agent_design/
ANTHROPIC_API_KEY=<valid-key> python3 output/campaign3/citations_api_probe.py
# or:  env -u ANTHROPIC_API_KEY python3 output/campaign3/citations_api_probe.py
```

Additionally extend the probe (new file `output/campaign3/citations_probe_phase2.py`,
since the original is frozen as a reference) with three custom-content tests:
1. one document, content blocks = the FD-1 table rows of `treasury_bulletin_2010_03.txt`
   → verify `content_block_location` citations and that 5/5 known values are covered;
2. ten documents (10 editions of FFO-1 sections, ~50 blocks each) → verify no
   document-count / block-count rejection, and per-edition citation attribution;
3. absent-value request → verify explicit MISSING behavior, no fabricated citation.

**Pass criteria**: citations-enabled custom-content calls succeed on claude-opus-4-8;
citations carry block indices; ≥ 4/5 known values covered by citations in test 1;
caching works (`cache_read_input_tokens > 0` on a repeat call); absent values are
declared missing, not fabricated. **Fail** → P1 falls back to "single-call extraction
without citations" (Layer-1 verification only — still implementable, lower confidence;
re-estimate before proceeding). Cost: ≤ $10.

### Gate P1-G1 — offline locator coverage (no API, free)

Run `locate_table_sections` against every (table family, edition list) implied by the 25
survey targets + the 25 regression-risk controls. Report per-table coverage by locate
method. **Pass**: ≥ 90% of editions located by methods 1-3 (anchor/TOC/title); no
edition silently misattributed (spot-check 10 sections manually).

### Gate P1-G2 — standalone extractor accuracy (API, no agent loop)

Run `extract_series` directly (pytest-style script in `output/campaign3/`) on 5 known
series with hand-verified ground truth:

| Series | Editions | Why chosen |
|---|---|---|
| FD-1 totals FY2007-2009 + Dec 2009 | 2010_03 | probe continuity (known values) |
| FFO-1 "Total surplus or deficit (-)" annual rows | 1994_06, 1999_06, 2004_06, 2009_06, 2014_06 | UID0140's GT source — tests multi-edition assembly even though UID0140 itself won't be fixed |
| MQ-3 3.5% 1990 bond bid prices | 1972_04 .. 1976_04 | UID0150's source — tests OCR-truncated decimals ("73.3") and pre-1976 location |
| FD-2 computed interest charge 1961-1968 | 1968_10, 1969_12 | UID0084's GT source — tests the table P2 steers toward |
| OFS-2 ownership series (any 8 quarters) | 8 modern editions | largest per-section table family |

**Pass**: ≥ 95% of values extracted exactly (value_str matches hand-verified printed
value), 100% of returned values pass Layer-1 verification (i.e., no unverified value is
ever reported as verified), missing values correctly declared MISSING. Record latency
and cost per call. Cost: ~$15-25.

### Gate P1-G3 — integrated agent runs (the real test)

Three runlists (create as `output/campaign3/runlist_{E,F}.json`):

**Runlist E — extraction targets (expected fixes).** The 9 recurring multi-edition
extraction-root-cause targets:
`UID0100, UID0110, UID0135, UID0147, UID0154, UID0155, UID0179, UID0216, UID0246`
× 3 runs (run_repeats.py).

**Runlist F — regression-risk controls.** 6 currently-correct questions that WILL route
to the new path (drawn from the 25-question risk set, spanning eras and edition counts):
`UID0102 (E=4), UID0111 (E=4), UID0117 (E=5, MQ-3 family), UID0134 (E=3), UID0203 (E=5), UID0205 (V=34)`
× 2 runs.

**Runlist A** (existing, `output/runlist_A_extraction_variance.json`) × 2 runs — mixed
control: 3 of its 8 UIDs route (UID0100/0161/0177), 5 do not; it also overlaps the
campaign-2 baselines for direct comparison.

Plus the standard smoke pair (UID0001, UID0003 — both V<5, must not route) after every
code/prompt change.

**Success criteria** (all must hold):

| Criterion | Threshold |
|---|---|
| Routing fires correctly | Trace verification: extract_series_with_citations called on ≥ 8/9 runlist-E UIDs and 6/6 runlist-F UIDs; NOT called on smoke pair; verified-value rate ≥ 90% on calls that returned ok |
| Target gain (runlist E) | ≥ 3 of 9 UIDs newly correct in ≥ 2 of 3 runs (campaign-2 baseline: all 9 wrong or unstable) |
| No regression (runlist F) | All 6 UIDs correct in ≥ 1 of 2 runs AND ≥ 10/12 question-runs correct (baseline: 100% correct, ±3pp run noise allowed) |
| No regression (runlist A) | Mean accuracy ≥ campaign-2/P0 baseline (use `ptc_A_consistency.json` + the P0 4.8 A-runs); no UID that was stable-correct becomes stable-wrong |
| Variance | Runlist E consistency (same answer across 3 runs) ≥ 6/9 UIDs — the architecture's variance-collapse claim, measured on questions where it CAN help |
| Cost | Mean cost per routed question ≤ 1.5× non-routed mean |

**Failure handling**: any criterion fails → run
`output/campaign2/regression_diagnosis_workflow.js` on the breaks before touching
anything (methodology contract #5); fix; re-run only the affected runlist.

### Gate P1-G4 — full sharded run

Only after G3 passes and only bundled with P2's gate (one full run validates both, since
each was separately subset-validated):

```bash
python3 scripts/run_sharded.py --name c3_p1p2_full --shards 8 --total-concurrency 56 --out-dir output/campaign3
bash scripts/analyze_full_run.sh c3_p1p2_full
```

**Pass**: ≥ P0's 4.8 full-run baseline (or ≥ 96/133 if P0's full run is not done by
then) with category tracking showing the gains come from the multi-value category and no
new losses in other categories exceeding noise.

## 12. P2 validation

### Gate P2-G0 — offline false-positive audit (free, no API)

Script in `output/campaign3/`: for each of the 133 questions, compute
`q_words ∩ table_selecting_vocabulary()`, then check word presence against the
**campaign-2 full-run plans** (extract write_plan args from
`output/logs/full_run_campaign2_traces/UID*_trace.jsonl`). Report: how many
currently-CORRECT questions would have triggered PLAN_VERIFICATION_FAILED.

**Pass**: ≤ 5 of the 96 currently-correct questions trigger (≤ ~5%). The forced re-plan
is designed to be content-preserving, so a trigger is not automatically a regression —
but a high trigger rate means the vocabulary is too broad; tighten the stopword list and
re-audit. (Measured baseline expectation: 40/133 questions have ≥1 flagged word; most
correct plans already contain their flagged words because correct plans keyword the
metric they search for.)

### Gate P2-G1 — target validation: UID0084 × 3 runs

```bash
python3 scripts/run_repeats.py --label p2_uid0084 --uids UID0084 --n-runs 3 --out-dir output/campaign3
```

**Pass criteria** (per the task brief: "UID0084 × 3 runs"):
1. **Mechanism**: in 3/3 runs, the final plan (after any forced re-plan) contains
   "computed" in data_needed AND in ≥1 keyword — verified from traces, and at most one
   PLAN_VERIFICATION_FAILED per run.
2. **Outcome**: ≥ 2/3 runs answer 1.667857 (campaign-2 4.7 baseline: 0/4; campaign-1
   was a 50% coin flip, so require strictly better than coin-flip evidence).
3. The committed table (REASONING text) names "Computed Interest Charge" in every
   correct run (A2 gate engaged where relevant).

### Gate P2-G2 — controls

- **Runlist B** (`output/runlist_B_vintage_selection_variance.json`: UID0012, UID0056,
  UID0058, UID0084, UID0214) × 2 runs — UID0084's home runlist; the other 4 UIDs are
  vintage-selection questions that must not be disturbed by the new write_plan check.
  Pass: non-UID0084 accuracy ≥ campaign-2 baseline (`runlistB_check_consistency.json`).
- **Runlist A × 1 run + smoke pair** — broad control for the prompt change (A2 gate).
  Pass: no stable-correct → wrong flips.
- **The 40-question flag set**: from the P2-G0 audit output, pick the 4-6
  currently-correct questions with the MOST flagged words → 1 run each. Pass: all still
  correct.

## 13. Estimated costs

Based on measured opus-4-8 costs (smoke: $2.10/question; multi-value hard questions
estimated $3.50-4.50; extractor calls $0.60-2.00 each).

| Item | Questions × runs | Est. cost |
|---|---|---|
| **P1** | | |
| P1-G0 probe + phase-2 probe | — | $10 |
| P1-G2 standalone extractor tests | ~15 calls | $25 |
| P1-G3 runlist E × 3 | 27 | $120 + $50 extractor ≈ $170 |
| P1-G3 runlist F × 2 | 12 | $55 + $20 extractor ≈ $75 |
| P1-G3 runlist A × 2 | 16 | $60 |
| Smoke tests (×3 code iterations) | 6 | $13 |
| **P1 subtotal** | | **~$355** |
| **P2** | | |
| P2-G0 offline audit | — | $0 |
| P2-G1 UID0084 × 3 | 3 | $14 |
| P2-G2 runlist B × 2 | 10 | $40 |
| P2-G2 runlist A × 1 + smoke + flag-set | 14 | $55 |
| **P2 subtotal** | | **~$110** |
| **Shared** | | |
| P1-G4 full sharded run (P1+P2 together) | 133 | ~$450-600 (4.8 ran ~47% cheaper on smoke; budget $600) |
| Contingency (one regression-diagnosis re-run cycle) | ~30 | $120 |
| **TOTAL P1+P2** | | **~$1,065-1,185** |

Within the NEXT_CAMPAIGN.md campaign-3 budget (~$2,100-2,700 including the competition
runs).

---

# Appendix A — Implementation order & dependencies

```
P0 (model migration) completes its full run  ──────────────┐
                                                            ▼
[Operator] provision/authorize API credential ──► P1-G0 probe ──► P1 implementation
                                                                   (citation_extractor.py
                                                                    + agent.py tool
                                                                    + system_prompt Phase 2a)
                                                                        │
P2-G0 offline audit ──► P2 implementation                              ▼
(finance_terminology.py + agent.py            P1-G1 → P1-G2 → smoke → P1-G3
 + system_prompt Phase 3 gate)                                          │
        │                                                               │
        ▼                                                               │
 smoke → P2-G1 → P2-G2                                                  │
        └───────────────────────┬───────────────────────────────────────┘
                                ▼
                        P1-G4 full sharded run (both features)
                                ▼
                        Update LEDGER.md, NEXT_CAMPAIGN.md, ship
```

Hard rules carried over from the methodology contract:
- P1 and P2 prompt/code changes are validated on their own subset gates before the
  shared full run.
- Never confound with P0: neither P1 nor P2 lands until P0's full-run baseline exists.
- Trace-diff (regression_diagnosis_workflow.js) before fixing any regression.
- Every cost line lands in `output/campaign3/LEDGER.md`.

# Appendix B — Open questions for the implementer

1. **Probe outcomes** (P1-G0) may force design amendments: block-count limits per
   request, citation coverage on number-dense blocks, whether `thinking: adaptive`
   composes with citations. The design degrades gracefully (Layer-1-only verification)
   but thresholds in §11 should be revisited if citations are weak.
2. **Where does the orchestrator get table IDs?** The plan's `candidate_bulletins` come
   from Phase 1, but table IDs (FFO-1, FD-2...) are model knowledge. The routing prompt
   asks for them "if known"; the locator falls back to title keywords. If G3 traces show
   frequent empty `table_id`, consider adding a static table-family index
   (table ID → title) to the extractor as a lookup aid — data exists in the corpus TOCs.
3. **UID0140/UID0150/dictionary rules**: out of scope here. The natural follow-on
   workstream is terminology-dictionary fixes (the rate-structure clause of
   `transformation.model_native_units`; a "reported values = printed annual rows"
   interpretation rule), validated on runlist C. Expected value: +1-2 questions, but
   high wrong-fix risk — needs its own design pass with the workflow-mining recipe.
4. **Era of competition set**: if the unseen Databricks set skews to pre-1976 monthlies
   (no table IDs), locator coverage drops to title-keyword matching. P1-G1 should
   measure pre-1976 coverage separately and report it as a risk number.
