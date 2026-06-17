"""
Orchestrator agent with parallel subagents.

Architecture:
  Orchestrator (claude-opus-4-8, effort=max)
    └─ run_parallel_subagents → SearchAgent(s) + WebAgent(s) run simultaneously
       (subagents inherit the orchestrator's model)

Custom document tools (list_documents, search_document, read_document,
find_pdf_page, read_pdf_pages, python_repl) are exposed via in-process MCP servers.
Built-in Claude Code tools used: WebSearch, WebFetch, Read.
"""

import asyncio
import concurrent.futures
import datetime
import json
import time
from pathlib import Path
from typing import Literal

from claude_code_sdk import (
    AssistantMessage,
    ClaudeCodeOptions,
    ResultMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    create_sdk_mcp_server,
    query,
    tool,
)

from .finance_terminology import lookup as _lookup_terminology
from .prompts import SEARCH_AGENT_PROMPT, SYSTEM_PROMPT, WEB_AGENT_PROMPT
from .tools import DocumentStore, PDFRenderer, PythonREPL, fetch_url as _fetch_url, write_plan as _write_plan

_MCP_SERVER_NAME = "officeqa"

EffortLevel = Literal["low", "medium", "high", "xhigh", "max"]

_DOC_TOOL_NAMES = [
    "list_documents",
    "search_document",
    "read_document",
    "find_pdf_page",
    "read_pdf_pages",
    "crop_pdf_region",
]

# PTC port: the orchestrator does NOT get direct text-extraction tools
# (search_document / read_document / find_pdf_page). Those are bound INSIDE its
# python_repl so document values are extracted by code, never re-typed from
# prose. It keeps list_documents (small output) and the PDF render/crop tools
# (they return file paths, not text). Subagents keep all direct doc tools —
# their contexts are disposable.
_ORCHESTRATOR_MCP_TOOL_NAMES = [
    "list_documents",
    "read_pdf_pages",
    "crop_pdf_region",
    "python_repl",
    "fetch_url",
]

# run_parallel_subagents is the single dispatch path; the two single-type tools
# are intentionally absent so the orchestrator cannot call them sequentially.
_ORCHESTRATOR_TOOLS = [
    "WebSearch",
    "WebFetch",
    "Read",
    "mcp__officeqa__lookup_terminology",
    "mcp__officeqa__write_plan",
    "mcp__officeqa__run_parallel_subagents",
] + [f"mcp__{_MCP_SERVER_NAME}__{t}" for t in _ORCHESTRATOR_MCP_TOOL_NAMES]

_SEARCH_AGENT_TOOLS = ["Read"] + [f"mcp__{_MCP_SERVER_NAME}__{t}" for t in _DOC_TOOL_NAMES]

_WEB_AGENT_TOOLS = ["WebSearch", "WebFetch", f"mcp__{_MCP_SERVER_NAME}__fetch_url"]

_SUBAGENT_TIMEOUT_SEARCH = 180  # 3 min per document-search subagent
_SUBAGENT_TIMEOUT_WEB = 90      # 1.5 min per web-search subagent

# ---------------------------------------------------------------------------
# Competition deadline pacing (only active when competition_mode=True and a
# deadline_ts is supplied). Stages are keyed on seconds remaining until the
# round deadline:
#   ample    — plenty of time; behave normally
#   warning  — under WARNING_SECONDS: stop opening new retrieval, consolidate
#   critical — under CRITICAL_SECONDS: stop ALL retrieval, finalize immediately
#   expired  — past the deadline
# ---------------------------------------------------------------------------
_DEADLINE_WARNING_SECONDS = 300   # 5 min: begin consolidating
# A single opus effort=max consolidation turn over a large evidence context can
# approach 2 minutes, and stage warnings are only read at turn boundaries — 180s
# reserves a realistic finalization window.
_DEADLINE_CRITICAL_SECONDS = 180  # 3 min: stop retrieval and finalize now
# Keep a small safety margin so a dispatched subagent cannot run past the
# deadline; subagent timeouts are clamped to (remaining - this margin).
_DEADLINE_SUBAGENT_MARGIN = 20
# A clamped subagent budget below this cannot produce useful findings (CLI spawn
# + one model turn alone exceeds it) — refuse the dispatch instead of spawning a
# subagent that is guaranteed to time out.
_DEADLINE_SUBAGENT_MIN_BUDGET = 45


# ---------------------------------------------------------------------------
# Document tool factory — shared by orchestrator and search subagents
# ---------------------------------------------------------------------------

def _build_doc_tools(
    doc_store: DocumentStore,
    pdf_renderer: PDFRenderer | None = None,
    repl: PythonREPL | None = None,
    text_tools: bool = True,
    stage_check=None,
) -> list:
    """Return @tool-decorated callables for document access, closing over the given instances.

    text_tools=False (PTC orchestrator mode): the text-extraction tools
    (search_document / read_document / find_pdf_page) are NOT registered as
    direct MCP tools — they are reachable only as Python functions bound inside
    the REPL, so document values flow into computations through code.

    stage_check: optional zero-arg callable returning a deadline stage string
    (Agent.deadline_stage). When it returns 'critical'/'expired', the expensive
    PDF render tools refuse with a <TIME_LIMIT> result instead of executing —
    keeping the system prompt's competition-mode gating claims truthful.
    """
    tools = []

    def _deadline_refusal():
        """Return a <TIME_LIMIT> tool result when the deadline stage forbids
        heavy retrieval, or None when execution may proceed."""
        if stage_check is None or stage_check() not in ("critical", "expired"):
            return None
        return {"content": [{"type": "text", "text": (
            "<TIME_LIMIT>The round deadline is imminent. PDF rendering is disabled. "
            "Compute and emit your FINAL_ANSWER now from the evidence you already "
            "have.</TIME_LIMIT>"
        )}]}

    @tool(
        "list_documents",
        (
            "List available parsed Combined Statement JSON document filenames, optionally "
            "filtered by fiscal/calendar year range. The corpus is organized by annual "
            "volumes and modern section files, not by monthly or quarterly issue files."
        ),
        {
            "type": "object",
            "properties": {
                "year_start": {"type": "integer", "description": "Include documents from this year onwards."},
                "year_end":   {"type": "integer", "description": "Include documents up to this year."},
            },
            "required": [],
        },
    )
    async def list_documents(args):
        try:
            text = doc_store.list_files(
                year_start=args.get("year_start"),
                year_end=args.get("year_end"),
            )
        except Exception as e:
            return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
        return {"content": [{"type": "text", "text": text}]}

    tools.append(list_documents)

    if text_tools:
        @tool(
            "search_document",
            (
                "Search for keywords inside a parsed Combined Statement JSON document and return surrounding context. "
                "Use this to locate a specific table, account, receipt source, or data series within a document. "
                "For tables spanning many lines, raise context_lines (e.g. 40) to capture the "
                "full table in one window instead of reassembling it across calls."
            ),
            {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "The parsed JSON document filename returned by list_documents.",
                    },
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Keywords to search for (e.g. ['national defense', '1940']).",
                    },
                    "context_lines": {
                        "type": "integer",
                        "description": "Lines of context on each side of a match (default 5; use 40+ for full tables).",
                    },
                    "max_windows": {
                        "type": "integer",
                        "description": "Maximum number of distinct match windows to return (default 10).",
                    },
                },
                "required": ["filename", "keywords"],
            },
        )
        async def search_document(args):
            try:
                text = doc_store.search(
                    args["filename"],
                    args["keywords"],
                    context_lines=args.get("context_lines", 5),
                    max_windows=args.get("max_windows", 10),
                )
            except Exception as e:
                return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
            return {"content": [{"type": "text", "text": text}]}

        tools.append(search_document)

        @tool(
            "read_document",
            (
                "Read a chunk of a parsed Combined Statement JSON document by character offset. "
                "Use match_pos (midpoint of a char range from search_document) to center the window. "
                "Use start to page forward. Output includes line numbers."
            ),
            {
                "type": "object",
                "properties": {
                    "filename":  {"type": "string", "description": "The parsed JSON document filename."},
                    "match_pos": {"type": "integer", "description": "Center window on this char position."},
                    "start":     {"type": "integer", "description": "Start offset (default 0). Ignored if match_pos given."},
                    "length":    {"type": "integer", "description": "Chars to read (default 8000, max 10000)."},
                },
                "required": ["filename"],
            },
        )
        async def read_document(args):
            try:
                text = doc_store.read(
                    args["filename"],
                    start=args.get("start", 0),
                    length=args.get("length", 8000),
                    match_pos=args.get("match_pos"),
                )
            except Exception as e:
                return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
            return {"content": [{"type": "text", "text": text}]}

        tools.append(read_document)

    if pdf_renderer is not None:
        if text_tools:
            @tool(
                "find_pdf_page",
                (
                    "Search all pages of a Combined Statement / receipts PDF for keywords and return matching "
                    "PDF page indices with text snippets. Use this to find the correct PDF page index "
                    "before calling read_pdf_pages. "
                    "IMPORTANT: the printed page number inside the document does NOT equal the PDF "
                    "page index — front matter shifts the numbering. Always use this tool to resolve "
                    "the true PDF page index. Do NOT use just to read text."
                ),
                {
                    "type": "object",
                    "properties": {
                        "filename": {
                            "type": "string",
                            "description": "Parsed JSON or PDF filename; the matching PDF stem is used.",
                        },
                        "keywords": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Keywords to locate (e.g. ['Chart 1', 'foreign exchange']).",
                        },
                    },
                    "required": ["filename", "keywords"],
                },
            )
            async def find_pdf_page(args):
                try:
                    text = pdf_renderer.find_in_pdf(args["filename"], args["keywords"])
                except Exception as e:
                    import traceback
                    return {"content": [{"type": "text", "text": f"Error: {e}\n{traceback.format_exc()}"}], "is_error": True}
                return {"content": [{"type": "text", "text": text}]}

            tools.append(find_pdf_page)

        _read_pdf_desc_page_hint = (
            "Call find_pdf_page first to get the exact page number. "
            if text_tools
            else "Call find_pdf_page(filename, keywords) inside python_repl first to get the exact page number. "
        )

        @tool(
            "read_pdf_pages",
            (
                "Render specific pages of a Combined Statement / receipts PDF as images for visual inspection. "
                "LAST RESORT ONLY: use exclusively for charts, plots, diagrams that cannot be read "
                "from the parsed JSON text. " + _read_pdf_desc_page_hint +
                "Render only the single most relevant page whenever possible. "
                "Returns rendered image file paths; use crop_pdf_region for targeted zooms."
            ),
            {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Parsed JSON or PDF filename; the matching PDF stem is used.",
                    },
                    "pages": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "1-indexed page numbers to render (e.g. [3, 4]). Max 5.",
                    },
                },
                "required": ["filename", "pages"],
            },
        )
        async def read_pdf_pages(args):
            refusal = _deadline_refusal()
            if refusal is not None:
                return refusal
            try:
                content = pdf_renderer.render_pages(args["filename"], args["pages"])
            except Exception as e:
                import traceback
                return {"content": [{"type": "text", "text": f"Error: {e}\n{traceback.format_exc()}"}], "is_error": True}
            return {"content": content}

        tools.append(read_pdf_pages)

        @tool(
            "crop_pdf_region",
            (
                "Render a cropped sub-region of a Combined Statement / receipts PDF page at high resolution. "
                "Use this after read_pdf_pages when you need to zoom into a specific part of a page "
                "(e.g. a single table row, a chart axis, or a dense column of numbers). "
                "Use broad row/table/column-band crops before tiny cell crops; avoid more than "
                "3 crops per visual inspection pass. "
                "Coordinates x0/y0/x1/y1 are normalised 0.0–1.0 fractions of the full page "
                "(origin = top-left). Example: the top-left quarter is x0=0,y0=0,x1=0.5,y1=0.5. "
                "Returns a rendered crop file path for trace/debug review."
            ),
            {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Parsed JSON or PDF filename; the matching PDF stem is used.",
                    },
                    "page": {
                        "type": "integer",
                        "description": "1-indexed page number (same index as used in read_pdf_pages).",
                    },
                    "x0": {"type": "number", "description": "Left edge (0.0 = page left)."},
                    "y0": {"type": "number", "description": "Top edge (0.0 = page top)."},
                    "x1": {"type": "number", "description": "Right edge (1.0 = page right)."},
                    "y1": {"type": "number", "description": "Bottom edge (1.0 = page bottom)."},
                    "dpi": {
                        "type": "integer",
                        "description": "Render resolution (default 216). Use 288 for very dense text.",
                    },
                },
                "required": ["filename", "page", "x0", "y0", "x1", "y1"],
            },
        )
        async def crop_pdf_region(args):
            refusal = _deadline_refusal()
            if refusal is not None:
                return refusal
            try:
                out_path = pdf_renderer.crop_region(
                    args["filename"],
                    args["page"],
                    args["x0"],
                    args["y0"],
                    args["x1"],
                    args["y1"],
                    dpi=args.get("dpi", 216),
                )
            except Exception as e:
                import traceback
                return {"content": [{"type": "text", "text": f"Error: {e}\n{traceback.format_exc()}"}], "is_error": True}
            return {"content": [{"type": "text", "text": str(out_path)}]}

        tools.append(crop_pdf_region)

    if repl is not None:
        if repl.has_doc_bindings:
            # PTC port: enumerate the bound document functions with typed
            # signatures and RETURN FORMAT documentation — mis-guessed return
            # shapes crash generated code, so this is the key reliability lever.
            _repl_description = (
                "Execute Python in a persistent, stateful environment. numpy (np), pandas (pd), "
                "scipy.stats, math, statistics, re, json are pre-imported. State persists across calls.\n"
                "These document functions are bound in the environment — call them directly from code:\n"
                "  list_documents(year_start: int = None, year_end: int = None) -> str\n"
                "      RETURN FORMAT: header line then one '  filename' per line.\n"
                "  search_document(filename: str, keywords: list[str], context_lines: int = 5, "
                "max_windows: int = 10) -> str\n"
                "      RETURN FORMAT: text windows separated by '\\n\\n---\\n\\n', each headed "
                "'[<filename> | chars S–E of T]'. Returns a 'No matches...' string if nothing found. "
                "Use context_lines=40 or more when reading a full table.\n"
                "  read_document(filename: str, start: int = 0, length: int = 8000, "
                "match_pos: int = None) -> str\n"
                "      RETURN FORMAT: '[<filename> | chars S–E of T | lines L1–L2]\\n' + raw text.\n"
                "  get_document_text(filename: str) -> str\n"
                "      RETURN FORMAT: complete raw document text (can exceed 1M chars). ALWAYS assign "
                "to a variable and parse with code; NEVER print it.\n"
                "  find_pdf_page(filename: str, keywords: list[str]) -> str\n"
                "      RETURN FORMAT: 'Page N: ...snippet...' line per matching PDF page.\n"
                "Extract document values with code (search/regex/slice on these functions' returns) and "
                "compute from those variables — never re-type numbers from prose into code. "
                "Print ONLY final values and small summary tables — printed output is capped at 20,000 chars."
            )
        else:
            _repl_description = (
                "Execute Python in a persistent, stateful environment. "
                "numpy (np), pandas (pd), scipy.stats, math, statistics are pre-imported. "
                "State persists across calls. Print values to see them."
            )

        @tool(
            "python_repl",
            _repl_description,
            {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "Python code to execute."},
                },
                "required": ["code"],
            },
        )
        async def python_repl(args):
            try:
                text = repl.execute(args["code"])
            except Exception as e:
                return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
            return {"content": [{"type": "text", "text": text}]}

        tools.append(python_repl)

    return tools


# ---------------------------------------------------------------------------
# MCP server factory
# ---------------------------------------------------------------------------

def _create_mcp_server(
    server_name: str,
    doc_store: DocumentStore,
    pdf_renderer: PDFRenderer | None = None,
    repl: PythonREPL | None = None,
):
    """Create an in-process MCP server exposing document tools."""
    return create_sdk_mcp_server(server_name, tools=_build_doc_tools(doc_store, pdf_renderer, repl))


def _create_web_mcp_server(server_name: str):
    """Minimal MCP server exposing fetch_url for web subagents."""

    @tool(
        "fetch_url",
        (
            "Fetch a URL using browser-like headers, then plain/minimal headers if needed. "
            "Use this when WebFetch returns 403/4xx on a site that would load normally in a browser. "
            "For data download endpoints (CSV, TXT), pass the series/page URL as 'referer' to mimic "
            "a user clicking a download button — this bypasses Referer checks. "
            "One call already tries both request styles; if it returns FETCH_FAILED, do not retry "
            "the same URL or close variants. "
            "Returns up to 80,000 characters of the response body. "
            "Prefer JSON/CSV endpoints over HTML when available."
        ),
        {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "The URL to fetch."},
                "timeout": {"type": "integer", "description": "Timeout in seconds (default 5)."},
            },
            "required": ["url"],
        },
    )
    async def fetch_url(args):
        try:
            text = _fetch_url(args["url"], timeout=args.get("timeout", 5), referer=args.get("referer"))
        except Exception as e:
            return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
        return {"content": [{"type": "text", "text": text}]}

    return create_sdk_mcp_server(server_name, tools=[fetch_url])


# ---------------------------------------------------------------------------
# Subagent runner
# ---------------------------------------------------------------------------

async def _run_subagent(
    prompt: str,
    system_prompt: str,
    model: str,
    effort: EffortLevel,
    max_turns: int,
    allowed_tools: list[str],
    mcp_server=None,
    cwd: str = "",
    trace_file=None,
    uid: str | None = None,
    subagent_role: str | None = None,
    subagent_id: str | None = None,
    partial_holder: list | None = None,
) -> str:
    """Run a subagent query and return the final text.

    partial_holder: optional single-element list the caller keeps a reference
    to; updated with the latest accumulated text so that when an outer
    asyncio.wait_for cancels this coroutine, the findings gathered so far are
    salvageable instead of lost.
    """
    result_received = asyncio.Event()

    def _write(entry: dict):
        if trace_file is not None:
            trace_file.write(json.dumps(entry) + "\n")
            trace_file.flush()

    async def _stream():
        yield {
            "type": "user",
            "message": {"role": "user", "content": prompt},
            "parent_tool_use_id": None,
        }
        await result_received.wait()

    # Write stderr to a sidecar log next to the trace file so subprocess
    # crashes (exit code 1) show their actual error message.
    stderr_log = None
    if trace_file is not None:
        stderr_path = Path(trace_file.name).parent / (
            Path(trace_file.name).stem + f"_{subagent_id or subagent_role or 'sub'}_stderr.log"
        )
        stderr_log = open(stderr_path, "a", encoding="utf-8")

    options = ClaudeCodeOptions(
        model=model,
        max_turns=max_turns,
        system_prompt=system_prompt,
        mcp_servers={_MCP_SERVER_NAME: mcp_server} if mcp_server is not None else {},
        allowed_tools=allowed_tools,
        permission_mode="bypassPermissions",
        cwd=cwd,
        extra_args={"effort": effort, "debug-to-stderr": None},
        debug_stderr=stderr_log,
    )

    final_text = ""
    turn = 0
    # Hold a reference so we can explicitly close the generator in the finally block.
    # Without this, cancellation (e.g. from asyncio.wait_for timeout) leaves the
    # generator open; Python's GC then schedules aclose() as a background Task whose
    # ProcessError(exit 143 / SIGTERM) is never retrieved → noisy warning.
    _gen = query(prompt=_stream(), options=options)
    try:
        async for message in _gen:
            if isinstance(message, AssistantMessage):
                if trace_file is not None:
                    blocks = []
                    for b in message.content:
                        if isinstance(b, TextBlock):
                            blocks.append({"type": "text", "text": b.text})
                        elif isinstance(b, ToolUseBlock):
                            blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
                        elif isinstance(b, ToolResultBlock):
                            blocks.append({"type": "tool_result", "tool_use_id": b.tool_use_id, "content": b.content})
                        elif isinstance(b, ThinkingBlock):
                            blocks.append({"type": "thinking", "thinking": b.thinking})
                        else:
                            blocks.append({"type": type(b).__name__})
                    _write({
                        "uid": uid,
                        "subagent": subagent_role,
                        "subagent_id": subagent_id,
                        "turn": turn,
                        "ts": datetime.datetime.now().isoformat(),
                        "model": message.model,
                        "content": blocks,
                    })
                turn += 1
                for block in message.content:
                    if isinstance(block, TextBlock) and block.text:
                        final_text = block.text
                        if partial_holder is not None:
                            partial_holder[0] = final_text
            elif isinstance(message, ResultMessage):
                if trace_file is not None:
                    _write({
                        "type": "subagent_result",
                        "uid": uid,
                        "subagent": subagent_role,
                        "subagent_id": subagent_id,
                        "ts": datetime.datetime.now().isoformat(),
                        "num_turns": message.num_turns,
                        "total_cost_usd": message.total_cost_usd,
                        "usage": message.usage,
                        "duration_ms": message.duration_ms,
                        "is_error": message.is_error,
                    })
                if message.result:
                    final_text = message.result
                    if partial_holder is not None:
                        partial_holder[0] = final_text
                result_received.set()
    finally:
        # Explicitly close the generator so the subprocess receives SIGTERM.
        # asyncio.shield raises CancelledError (a BaseException, not Exception)
        # when the outer task is cancelled, so "except Exception" misses it and
        # the aclose Task becomes an orphan — subprocess leaks until the process
        # exits.  Catch BaseException to prevent that, then re-raise any
        # CancelledError so cancellation still propagates correctly.
        _pending_cancel = None
        try:
            await asyncio.shield(_gen.aclose())
        except asyncio.CancelledError as _e:
            _pending_cancel = _e
            # shield raised before aclose could finish; wait for it now so the
            # subprocess receives SIGTERM before we propagate the cancellation.
            try:
                await _gen.aclose()
            except Exception:
                pass
        except Exception:
            pass
        if stderr_log is not None:
            stderr_log.close()
        if _pending_cancel is not None:
            raise _pending_cancel

    return final_text


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

class Agent:
    def __init__(
        self,
        model: str = "claude-opus-4-8",
        effort: EffortLevel = "max",
        max_turns: int = 80,
        max_subagents: int = 5,
        trace_path: str | Path | None = None,
        uid: str | None = None,
        deadline_ts: float | None = None,
        competition_mode: bool = False,
    ):
        self.model = model
        self.effort = effort
        self.max_turns = max_turns
        self.max_subagents = max_subagents
        self.uid = uid
        # Competition pacing: when competition_mode is on and a deadline_ts
        # (unix timestamp) is set, the agent injects time warnings and gates
        # retrieval as the deadline approaches. Both default off so normal
        # evaluation runs (run.py) are unaffected.
        self.deadline_ts = deadline_ts
        self.competition_mode = competition_mode
        # Best final-candidate text seen so far in the current run; lets a
        # competition wrapper salvage a partial answer at a hard deadline.
        self.latest_text = ""
        self.doc_store = DocumentStore()
        self.pdf_renderer = PDFRenderer()
        # PTC port: bind document tools into the orchestrator's REPL so values
        # are extracted from document text by code, never re-typed from prose.
        self.repl = PythonREPL(doc_store=self.doc_store, pdf_renderer=self.pdf_renderer)
        self._cwd = str(Path(__file__).parents[2])
        self._subagent_sem: asyncio.Semaphore | None = None  # created lazily inside async context
        self._trace_file = None
        if trace_path is not None:
            p = Path(trace_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            self._trace_file = p.open("a", encoding="utf-8")
        self._subagent_counter = 0
        self._plan_content: str | None = None
        self._mcp_server = self._build_orchestrator_mcp_server()

    def __del__(self):
        if self._trace_file:
            self._trace_file.close()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(self, question: str) -> str:
        """Run the agent on a question and return the raw response text."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(asyncio.run, self._run_async(question)).result()
        else:
            return asyncio.run(self._run_async(question))

    # ------------------------------------------------------------------
    # Deadline awareness (competition mode)
    # ------------------------------------------------------------------

    def remaining_seconds(self) -> float | None:
        """Seconds left until the round deadline, or None when no deadline is set."""
        if self.deadline_ts is None:
            return None
        return self.deadline_ts - time.time()

    def deadline_stage(self) -> str:
        """Classify how much time is left: 'ample' | 'warning' | 'critical' | 'expired'.

        Always 'ample' when competition pacing is inactive (no deadline set or
        competition_mode off), so callers can gate unconditionally.
        """
        if not self.competition_mode or self.deadline_ts is None:
            return "ample"
        remaining = self.remaining_seconds()
        if remaining <= 0:
            return "expired"
        if remaining < _DEADLINE_CRITICAL_SECONDS:
            return "critical"
        if remaining < _DEADLINE_WARNING_SECONDS:
            return "warning"
        return "ample"

    # ------------------------------------------------------------------
    # Async core
    # ------------------------------------------------------------------

    async def _run_async(self, question: str) -> str:
        result_received = asyncio.Event()
        # Shared turn counter: incremented in the message loop, read by the
        # warning injector inside prompt_stream (P2: turn-budget countdown).
        turn_counter = [0]

        async def prompt_stream():
            yield {
                "type": "user",
                "message": {"role": "user", "content": question},
                "parent_tool_use_id": None,
            }
            # Inject up to 3 countdown warnings keyed on observed turn count so
            # the agent consolidates and emits a well-formed FINAL_ANSWER instead
            # of being silently truncated at max_turns.
            thresholds = (0.75, 0.85, 0.95)
            warnings_sent = 0
            # Competition pacing: inject a time warning once per deadline stage
            # ('warning', then 'critical') so the agent stops retrieval and
            # emits a well-formed FINAL_ANSWER before the round deadline.
            deadline_stages_warned: set[str] = set()
            while not result_received.is_set():
                try:
                    await asyncio.wait_for(result_received.wait(), timeout=2.0)
                    break
                except asyncio.TimeoutError:
                    pass
                if result_received.is_set():
                    break
                frac = turn_counter[0] / self.max_turns
                if warnings_sent < 3 and frac >= thresholds[warnings_sent]:
                    warnings_sent += 1
                    remaining = self.max_turns - turn_counter[0]
                    if warnings_sent == 3:
                        body = (
                            "You have run out of turns. Provide your FINAL_ANSWER now, in the "
                            "required format, based on the evidence you already have. Do not "
                            "start new searches."
                        )
                    else:
                        body = (
                            "Begin consolidating. Prioritize verification of values you already "
                            "hold over new searches, and make sure you emit a correctly formatted "
                            f"FINAL_ANSWER before turn {self.max_turns}."
                        )
                    yield {
                        "type": "user",
                        "message": {
                            "role": "user",
                            "content": (
                                f"<system_warning><ctx_window>{remaining} turns left, "
                                f"{turn_counter[0]}/{self.max_turns} used</ctx_window>\n"
                                f"{body}</system_warning>"
                            ),
                        },
                        "parent_tool_use_id": None,
                    }

                stage = self.deadline_stage()
                if stage in ("warning", "critical", "expired") and stage not in deadline_stages_warned:
                    deadline_stages_warned.add(stage)
                    remaining_s = self.remaining_seconds()
                    secs = max(0, int(remaining_s)) if remaining_s is not None else 0
                    if stage == "warning":
                        body = (
                            "You are running low on time. Do NOT open new subagent dispatches or "
                            "web fetches. Consolidate the evidence you already hold, run only "
                            "verification you can finish quickly, and make sure you emit a "
                            "correctly formatted FINAL_ANSWER well before the deadline."
                        )
                    else:  # critical / expired
                        body = (
                            "Time is almost up. STOP all retrieval immediately — no new searches, "
                            "subagents, web fetches, or PDF renders. Based only on the evidence "
                            "you already have, compute and emit your FINAL_ANSWER right now in the "
                            "required format. A formatted best-estimate answer scores; running out "
                            "of time with no answer does not."
                        )
                    yield {
                        "type": "user",
                        "message": {
                            "role": "user",
                            "content": (
                                f"<system_warning><deadline>{secs}s left until the round "
                                f"deadline</deadline>\n{body}</system_warning>"
                            ),
                        },
                        "parent_tool_use_id": None,
                    }

        options = ClaudeCodeOptions(
            model=self.model,
            max_turns=self.max_turns,
            system_prompt=SYSTEM_PROMPT,
            mcp_servers={_MCP_SERVER_NAME: self._mcp_server},
            allowed_tools=_ORCHESTRATOR_TOOLS,
            permission_mode="bypassPermissions",
            cwd=self._cwd,
            extra_args={"effort": self.effort},
        )

        final_text = ""

        async for message in query(prompt=prompt_stream(), options=options):
            if isinstance(message, AssistantMessage):
                self._trace_assistant(turn_counter[0], message)
                turn_counter[0] += 1
                for block in message.content:
                    if isinstance(block, TextBlock) and block.text:
                        final_text = block.text
                        # Exposed so a competition wrapper (run_question.py) can
                        # salvage the best text so far if it must cancel this
                        # coroutine at a hard round deadline.
                        self.latest_text = final_text
            elif isinstance(message, ResultMessage):
                self._trace_result(message)
                if message.is_error:
                    result_received.set()
                    raise RuntimeError(f"Agent session failed (is_error=True): {message.result or final_text}")
                if message.result:
                    final_text = message.result
                    self.latest_text = final_text
                result_received.set()

        return final_text

    # ------------------------------------------------------------------
    # Orchestrator MCP server
    # ------------------------------------------------------------------

    def _build_orchestrator_mcp_server(self):
        """Build the orchestrator's MCP server: document tools + run_parallel_subagents.

        text_tools=False: search_document / read_document / find_pdf_page are NOT
        direct orchestrator tools — they are bound inside python_repl (PTC port).
        """
        tools = _build_doc_tools(
            self.doc_store, self.pdf_renderer, self.repl, text_tools=False,
            stage_check=self.deadline_stage,
        )

        doc_store = self.doc_store
        cwd = self._cwd
        agent_self = self

        # --- lookup_terminology ---
        @tool(
            "lookup_terminology",
            (
                "Look up finance, accounting, statistics, unit, and time-period terms in the "
                "terminology dictionary. Returns the canonical formula, do-not-confuse warnings, "
                "applicable global precedence rules (e.g. 'percent change overrides percentage-point "
                "subtraction'), and confusion pairs relevant to your question. "
                "MUST be the very first tool call — before write_plan, run_parallel_subagents, or any search. "
                "Pass every finance/math/statistics term you can identify from the question."
            ),
            {
                "type": "object",
                "properties": {
                    "terms": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "Finance/math/statistics terms extracted from the question, "
                            "e.g. ['compound annual growth rate', 'yield spread', "
                            "'percentage points', 'sample standard deviation', 'log return']. "
                            "Include every distinct term — more terms yield better coverage."
                        ),
                    },
                },
                "required": ["terms"],
            },
        )
        async def lookup_terminology(args):
            try:
                result = _lookup_terminology(args.get("terms", []))
            except Exception as e:
                return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
            return {"content": [{"type": "text", "text": result}]}

        tools.append(lookup_terminology)

        # --- write_plan ---
        @tool(
            "write_plan",
            (
                "Write a structured research plan to a markdown file. "
                "MUST be called after lookup_terminology and before run_parallel_subagents or any search. "
                "Returns the path of the written plan file."
            ),
            {
                "type": "object",
                "properties": {
                    "data_needed": {
                        "type": "string",
                        "description": (
                            "Exact metric name, time period (e.g. 'calendar year 1950'), "
                            "and units expected in the answer."
                        ),
                    },
                    "task_type": {
                        "type": "string",
                        "description": (
                            "Task classification: 'calendar_year', 'fiscal_year', 'monthly', "
                            "'multi_year', or 'explicit_volume'."
                        ),
                    },
                    "volume_strategy": {
                        "type": "string",
                        "description": (
                            "Forward-window reasoning: which fiscal/calendar year(s), annual "
                            "volumes, sections, transition appendices, or nearby retrospective "
                            "files to check."
                        ),
                    },
                    "candidate_files": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Complete ordered list of parsed JSON document filenames to check.",
                    },
                    "keywords": {
                        "type": "object",
                        "description": "Layered keyword strategy with three levels.",
                        "properties": {
                            "layer1": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Exact specialised phrases verbatim from the question.",
                            },
                            "layer2": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Broader sub-phrases.",
                            },
                            "layer3": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "General descriptors as final fallback.",
                            },
                        },
                        "required": ["layer1", "layer2", "layer3"],
                    },
                    "semantic_plan": {
                        "type": "object",
                        "description": (
                            "Semantic calculation plan derived from lookup_terminology results. "
                            "Locks in the formula and forbidden substitutions before any data retrieval."
                        ),
                        "properties": {
                            "source_measure": {
                                "type": "string",
                                "description": "What financial/statistical quantity is being measured or transformed.",
                            },
                            "operation": {
                                "type": "string",
                                "description": "The requested calculation or transformation.",
                            },
                            "formula": {
                                "type": "string",
                                "description": "Exact formula from the terminology dictionary (e.g. 'ln(value_t / value_t_minus_1)').",
                            },
                            "baseline_or_denominator": {
                                "type": "string",
                                "description": "Reference value used in ratios, percent changes, or relative differences.",
                            },
                            "time_period_interpretation": {
                                "type": "string",
                                "description": "Calendar/fiscal/inclusive/exclusive/monthly/annual interpretation.",
                            },
                            "unit_conversion": {
                                "type": "string",
                                "description": "Any scaling, currency, percent/decimal, percentage-point, or basis-point conversion.",
                            },
                            "forbidden_interpretations": {
                                "type": "string",
                                "description": "Nearby concepts confirmed NOT applicable (from do_not_confuse_with and confusion pairs).",
                            },
                        },
                    },
                    "computation_steps": {
                        "type": "string",
                        "description": (
                            "Formulas or operations needed after finding the data, e.g. "
                            "'sum 12 monthly values', 'divide by 1000 to convert millions to billions', "
                            "'growth rate = (end - start) / start * 100'."
                        ),
                    },
                    "pitfalls": {
                        "type": "string",
                        "description": (
                            "Revision traps, unit mismatches, structural reclassifications, "
                            "confusion pairs, or precedence rules flagged by lookup_terminology."
                        ),
                    },
                    "external_sources": {
                        "type": "string",
                        "description": (
                            "Web sources needed (leave empty if the parsed corpus is sufficient)."
                        ),
                    },
                },
                "required": [
                    "data_needed",
                    "task_type",
                    "volume_strategy",
                    "candidate_files",
                    "keywords",
                    "computation_steps",
                ],
            },
        )
        async def write_plan(args):
            try:
                plan_path, plan_content = _write_plan(args, cwd=cwd, uid=agent_self.uid)
                agent_self._plan_content = plan_content
            except Exception as e:
                return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
            return {"content": [{"type": "text", "text": f"Plan written to {plan_path}\n\n{plan_content}"}]}

        tools.append(write_plan)

        # --- fetch_url ---
        @tool(
            "fetch_url",
            (
                "Fetch a URL using browser-like headers, then plain/minimal headers if needed. "
                "Use this when WebFetch returns 403/4xx on a site that would load normally in a browser. "
                "One call already tries both request styles; if it returns FETCH_FAILED, do not retry "
                "the same URL or close variants. "
                "Returns up to 80,000 characters of the response body. "
                "Prefer JSON/CSV endpoints over HTML when available."
            ),
            {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "The URL to fetch."},
                    "timeout": {"type": "integer", "description": "Timeout in seconds (default 5)."},
                    "referer": {"type": "string", "description": "Referer header value (e.g. the page the download link was on). Helps bypass sites that check Referer before serving data files."},
                },
                "required": ["url"],
            },
        )
        async def fetch_url(args):
            # Competition pacing: block new web fetches once time is critical.
            stage = agent_self.deadline_stage()
            if stage in ("critical", "expired"):
                secs = agent_self.remaining_seconds()
                secs = max(0, int(secs)) if secs is not None else 0
                return {"content": [{"type": "text", "text": (
                    f"<TIME_LIMIT>Only {secs}s remain until the round deadline. Web fetching is "
                    "disabled. Compute and emit your FINAL_ANSWER now from the evidence you "
                    "already have.</TIME_LIMIT>"
                )}]}
            try:
                text = _fetch_url(args["url"], timeout=args.get("timeout", 5), referer=args.get("referer"))
            except Exception as e:
                return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
            return {"content": [{"type": "text", "text": text}]}

        tools.append(fetch_url)

        # --- helpers for building subagent coroutines ---

        def _deadline_budget_section(budget: float | None) -> str:
            """Competition-mode-only prompt prefix telling a subagent its time
            budget and to keep findings incrementally reportable, so a timeout
            salvages partial evidence instead of losing everything."""
            if not agent_self.competition_mode or budget is None:
                return ""
            return (
                f"[TIME BUDGET] You have at most ~{int(budget)} seconds before you are "
                "cut off. After EVERY file or source you check, restate your complete "
                "findings-so-far in your reply text (values + source filenames + flags) "
                "so nothing is lost if the cutoff lands mid-task. If the budget will not "
                "cover everything, prioritize covering MORE files quickly over polishing "
                "any single finding.\n\n"
            )

        def _make_search_coro(task_spec: dict, effort: str, budget: float | None = None,
                              partial_holder: list | None = None):
            task = task_spec["task"]
            candidates = task_spec.get("candidate_files", task_spec.get("candidate_bulletins", []))
            keywords = task_spec.get("keywords", [])
            plan_section = (
                f"[RESEARCH PLAN]\n{agent_self._plan_content}\n[END PLAN]\n\n"
                if agent_self._plan_content else ""
            )
            prompt = (
                f"{_deadline_budget_section(budget)}"
                f"{plan_section}"
                f"Search task: {task}\n\n"
                "MANDATORY: Search ALL of the following parsed corpus files in order. "
                "Do not stop after finding the first match — the same data point "
                "can appear in annual volumes, section files, transition appendices, "
                "or later retrospective tables, and the orchestrator needs every "
                "available value to apply its source-selection policy:\n"
                + "\n".join(f"  - {f}" for f in candidates)
                + f"\n\nKeywords to search for: {keywords}\n\n"
                "For each file that contains the data, record the value AND the "
                "source filename, plus any r (revised) flags, * less-than-$500,000 "
                "markers, and relevant footnotes. Report every source value with "
                "provenance. Do not select or recommend a final source — that is "
                "the orchestrator's job."
            )
            # Reuse the orchestrator's DocumentStore so already-cached files are not re-read.
            sub_server = _create_mcp_server(_MCP_SERVER_NAME, doc_store, PDFRenderer(), None)
            agent_self._subagent_counter += 1
            sid = f"search_{agent_self._subagent_counter:03d}"
            return _run_subagent(
                prompt=prompt,
                system_prompt=SEARCH_AGENT_PROMPT,
                model=agent_self.model,
                effort=effort,
                max_turns=40,
                allowed_tools=_SEARCH_AGENT_TOOLS,
                mcp_server=sub_server,
                cwd=cwd,
                trace_file=agent_self._trace_file,
                uid=agent_self.uid,
                subagent_role="search",
                subagent_id=sid,
                partial_holder=partial_holder,
            )

        def _make_web_coro(task_spec: dict, effort: str, budget: float | None = None,
                           partial_holder: list | None = None):
            task = task_spec["task"]
            sources = task_spec.get("sources", [])
            plan_section = (
                f"[RESEARCH PLAN]\n{agent_self._plan_content}\n[END PLAN]\n\n"
                if agent_self._plan_content else ""
            )
            if sources:
                prompt = (
                    f"{_deadline_budget_section(budget)}"
                    f"{plan_section}"
                    f"Research task: {task}\n\n"
                    f"REQUIRED data sources (use ONLY these): {', '.join(sources)}\n\n"
                    "Search thoroughly and return your findings in the required format."
                )
            else:
                prompt = (
                    f"{_deadline_budget_section(budget)}"
                    f"{plan_section}"
                    f"Research task: {task}\n\n"
                    "No specific source required — use the most authoritative source available.\n\n"
                    "Return your findings in the required format."
                )
            agent_self._subagent_counter += 1
            sid = f"web_{agent_self._subagent_counter:03d}"
            return _run_subagent(
                prompt=prompt,
                system_prompt=WEB_AGENT_PROMPT,
                model=agent_self.model,
                effort=effort,
                max_turns=20,
                allowed_tools=_WEB_AGENT_TOOLS,
                mcp_server=_create_web_mcp_server(_MCP_SERVER_NAME),
                cwd=cwd,
                trace_file=agent_self._trace_file,
                uid=agent_self.uid,
                subagent_role="web",
                subagent_id=sid,
                partial_holder=partial_holder,
            )

        # --- run_parallel_subagents ---
        @tool(
            "run_parallel_subagents",
            (
                "Spawn any number of document search subagents AND web search subagents all at once. "
                "Every task in search_tasks and web_tasks runs simultaneously. "
                "Pass search_tasks=[] to run only web tasks, or web_tasks=[] to run only document tasks. "
                "Use this for all subagent dispatch — it is the single entry point for spawning subagents."
            ),
            {
                "type": "object",
                "properties": {
                    "search_tasks": {
                        "type": "array",
                        "description": "Document search tasks to run in parallel (pass [] if none).",
                        "items": {
                            "type": "object",
                            "properties": {
                                "task": {"type": "string"},
                                "candidate_files": {"type": "array", "items": {"type": "string"}},
                                "keywords": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["task", "candidate_files", "keywords"],
                        },
                    },
                    "web_tasks": {
                        "type": "array",
                        "description": "Web search tasks to run in parallel (pass [] if none).",
                        "items": {
                            "type": "object",
                            "properties": {
                                "task": {"type": "string"},
                                "sources": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["task"],
                        },
                    },
                    "effort": {
                        "type": "string",
                        "enum": ["low", "medium", "high", "xhigh", "max"],
                        "description": "Thinking effort level for all subagents. Default: 'high'.",
                    },
                },
                "required": ["search_tasks", "web_tasks"],
            },
        )
        async def run_parallel_subagents(args):
            # Competition pacing: once time is critical, refuse to open new
            # retrieval so the orchestrator finalizes from evidence in hand.
            stage = agent_self.deadline_stage()
            if stage in ("critical", "expired"):
                secs = agent_self.remaining_seconds()
                secs = max(0, int(secs)) if secs is not None else 0
                return {"content": [{"type": "text", "text": (
                    f"<TIME_LIMIT>Only {secs}s remain until the round deadline. New subagent "
                    "dispatch is disabled. Do NOT retry — compute and emit your FINAL_ANSWER now "
                    "from the evidence you already have.</TIME_LIMIT>"
                )}]}

            # Lazily create the semaphore inside the async context (avoids Python 3.10
            # DeprecationWarning for primitives created outside a running event loop).
            if agent_self._subagent_sem is None:
                agent_self._subagent_sem = asyncio.Semaphore(agent_self.max_subagents)
            sem = agent_self._subagent_sem

            effort = args.get("effort", "high")
            search_specs = args.get("search_tasks", [])
            web_specs = args.get("web_tasks", [])

            def _norm_task(value):
                return " ".join(str(value or "").lower().split())

            def _dedupe_specs(specs, key_fields):
                seen = set()
                deduped = []
                for spec in specs:
                    key = tuple(
                        tuple(_norm_task(v) for v in spec.get(field, []))
                        if isinstance(spec.get(field), list)
                        else _norm_task(spec.get(field))
                        for field in key_fields
                    )
                    if key in seen:
                        continue
                    seen.add(key)
                    deduped.append(spec)
                return deduped

            for spec in search_specs:
                if "candidate_files" not in spec and "candidate_bulletins" in spec:
                    spec["candidate_files"] = spec["candidate_bulletins"]

            search_specs = _dedupe_specs(search_specs, ("task", "candidate_files", "keywords"))
            web_specs = _dedupe_specs(web_specs, ("task", "sources"))

            def _clamp_timeout(base: float) -> float:
                """Shrink a subagent timeout so retrieval ENDS before the critical
                finalization window opens (not merely before the deadline itself).

                May return a value below _DEADLINE_SUBAGENT_MIN_BUDGET — the
                caller must then refuse the dispatch rather than spawn a subagent
                that is guaranteed to time out.
                """
                if not agent_self.competition_mode:
                    return base
                remaining = agent_self.remaining_seconds()
                if remaining is None:
                    return base
                budget = remaining - _DEADLINE_CRITICAL_SECONDS - _DEADLINE_SUBAGENT_MARGIN
                return min(base, budget)

            def _budget_refusal(budget: float) -> str | None:
                """Refusal text when the clamped budget is too small to be useful.

                Re-checked at semaphore acquisition so tasks queued behind a full
                semaphore cannot start after the time they were budgeted for has
                already elapsed.
                """
                if budget >= _DEADLINE_SUBAGENT_MIN_BUDGET:
                    return None
                secs = agent_self.remaining_seconds()
                secs = max(0, int(secs)) if secs is not None else 0
                return (
                    f"<TIME_LIMIT>Skipped: only {secs}s remain until the round deadline — "
                    "not enough for this subagent to produce findings. Do NOT re-dispatch. "
                    "Compute and emit your FINAL_ANSWER now from the evidence you already "
                    "have.</TIME_LIMIT>"
                )

            async def _run_search(task_spec):
                async with sem:
                    budget = _clamp_timeout(_SUBAGENT_TIMEOUT_SEARCH)
                    refusal = _budget_refusal(budget)
                    if refusal is not None:
                        return refusal
                    holder = [""]
                    try:
                        return await asyncio.wait_for(
                            _make_search_coro(task_spec, effort, budget, holder),
                            timeout=budget,
                        )
                    except asyncio.TimeoutError:
                        if holder[0]:
                            return (
                                f"[PARTIAL RESULT — subagent hit its {int(budget)}s time "
                                f"budget; findings up to the cutoff follow]\n{holder[0]}"
                            )
                        raise TimeoutError(
                            f"search subagent timed out after {int(budget)}s with no findings"
                        ) from None

            async def _run_web(task_spec):
                async with sem:
                    budget = _clamp_timeout(_SUBAGENT_TIMEOUT_WEB)
                    refusal = _budget_refusal(budget)
                    if refusal is not None:
                        return refusal
                    holder = [""]
                    try:
                        return await asyncio.wait_for(
                            _make_web_coro(task_spec, effort, budget, holder),
                            timeout=budget,
                        )
                    except asyncio.TimeoutError:
                        if holder[0]:
                            return (
                                f"[PARTIAL RESULT — subagent hit its {int(budget)}s time "
                                f"budget; findings up to the cutoff follow]\n{holder[0]}"
                            )
                        raise TimeoutError(
                            f"web subagent timed out after {int(budget)}s with no findings"
                        ) from None

            coros = (
                [_run_search(t) for t in search_specs]
                + [_run_web(t) for t in web_specs]
            )
            results = await asyncio.gather(*coros, return_exceptions=True)

            parts = []
            for i, spec in enumerate(search_specs):
                r = results[i]
                label = spec.get("task", f"Search {i+1}")[:80]
                if isinstance(r, Exception):
                    parts.append(f"<SEARCH_RESULT task={i+1} label={label!r}>\nError: {r}\n</SEARCH_RESULT>")
                else:
                    parts.append(f"<SEARCH_RESULT task={i+1} label={label!r}>\n{r}\n</SEARCH_RESULT>")

            offset = len(search_specs)
            for j, spec in enumerate(web_specs):
                r = results[offset + j]
                label = spec.get("task", f"Web {j+1}")[:80]
                if isinstance(r, Exception):
                    parts.append(f"<WEB_RESULT task={j+1} label={label!r}>\nError: {r}\n</WEB_RESULT>")
                else:
                    parts.append(f"<WEB_RESULT task={j+1} label={label!r}>\n{r}\n</WEB_RESULT>")

            return {"content": [{"type": "text", "text": "\n\n".join(parts)}]}

        tools.append(run_parallel_subagents)

        return create_sdk_mcp_server(_MCP_SERVER_NAME, tools=tools)

    # ------------------------------------------------------------------
    # Tracing
    # ------------------------------------------------------------------

    def _trace_assistant(self, turn: int, message: AssistantMessage) -> None:
        if self._trace_file is None:
            return
        blocks = []
        for b in message.content:
            if isinstance(b, TextBlock):
                blocks.append({"type": "text", "text": b.text})
            elif isinstance(b, ToolUseBlock):
                blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
            elif isinstance(b, ToolResultBlock):
                blocks.append({"type": "tool_result", "tool_use_id": b.tool_use_id, "content": b.content})
            elif isinstance(b, ThinkingBlock):
                blocks.append({"type": "thinking", "thinking": b.thinking})
            else:
                blocks.append({"type": type(b).__name__})
        entry = {
            "uid": self.uid,
            "turn": turn,
            "ts": datetime.datetime.now().isoformat(),
            "model": message.model,
            "content": blocks,
        }
        self._trace_file.write(json.dumps(entry) + "\n")
        self._trace_file.flush()

    def _trace_result(self, message: ResultMessage) -> None:
        if self._trace_file is None:
            return
        entry = {
            "type": "result",
            "uid": self.uid,
            "ts": datetime.datetime.now().isoformat(),
            "num_turns": message.num_turns,
            "total_cost_usd": message.total_cost_usd,
            "usage": message.usage,
            "duration_ms": message.duration_ms,
            "is_error": message.is_error,
        }
        self._trace_file.write(json.dumps(entry) + "\n")
        self._trace_file.flush()
