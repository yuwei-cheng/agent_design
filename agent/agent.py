"""
Orchestrator agent with parallel subagents.

Architecture:
  Orchestrator (claude-opus-4-7, effort=max)
    └─ run_parallel_subagents → SearchAgent(s) + WebAgent(s) run simultaneously

Custom document tools (list_documents, search_document, read_document,
find_pdf_page, read_pdf_pages, python_repl) are exposed via in-process MCP servers.
Built-in Claude Code tools used: WebSearch, WebFetch, Read.
"""

import asyncio
import concurrent.futures
import datetime
import json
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

from .prompts import SEARCH_AGENT_PROMPT, SYSTEM_PROMPT, WEB_AGENT_PROMPT
from .tools import DocumentStore, PDFRenderer, PythonREPL, fetch_url as _fetch_url

_MCP_SERVER_NAME = "officeqa"

EffortLevel = Literal["low", "medium", "high", "xhigh", "max"]

_DOC_TOOL_NAMES = [
    "list_documents",
    "search_document",
    "read_document",
    "find_pdf_page",
    "read_pdf_pages",
]
_ALL_MCP_TOOL_NAMES = _DOC_TOOL_NAMES + ["python_repl", "fetch_url"]

# run_parallel_subagents is the single dispatch path; the two single-type tools
# are intentionally absent so the orchestrator cannot call them sequentially.
_ORCHESTRATOR_TOOLS = [
    "WebSearch",
    "WebFetch",
    "Read",
    "mcp__officeqa__run_parallel_subagents",
] + [f"mcp__{_MCP_SERVER_NAME}__{t}" for t in _ALL_MCP_TOOL_NAMES]

_SEARCH_AGENT_TOOLS = ["Read"] + [f"mcp__{_MCP_SERVER_NAME}__{t}" for t in _DOC_TOOL_NAMES]

_WEB_AGENT_TOOLS = ["WebSearch", "WebFetch", f"mcp__{_MCP_SERVER_NAME}__fetch_url"]

_SUBAGENT_TIMEOUT_SEARCH = 600  # 10 min per document-search subagent
_SUBAGENT_TIMEOUT_WEB = 300     # 5 min per web-search subagent


# ---------------------------------------------------------------------------
# Document tool factory — shared by orchestrator and search subagents
# ---------------------------------------------------------------------------

def _build_doc_tools(
    doc_store: DocumentStore,
    pdf_renderer: PDFRenderer | None = None,
    repl: PythonREPL | None = None,
) -> list:
    """Return @tool-decorated callables for document access, closing over the given instances."""
    tools = []

    @tool(
        "list_documents",
        (
            "List available Treasury Bulletin filenames, optionally filtered by year range. "
            "Publishing schedule: monthly 1939–1982; quarterly (03/06/09/12) from 1983."
        ),
        {
            "type": "object",
            "properties": {
                "year_start": {"type": "integer", "description": "Include bulletins from this year onwards."},
                "year_end":   {"type": "integer", "description": "Include bulletins up to this year."},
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

    @tool(
        "search_document",
        (
            "Search for keywords inside a Treasury Bulletin document and return surrounding context. "
            "Use this to locate a specific table or data series within a bulletin."
        ),
        {
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": "The .txt filename (e.g. 'treasury_bulletin_1941_01.txt').",
                },
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Keywords to search for (e.g. ['national defense', '1940']).",
                },
            },
            "required": ["filename", "keywords"],
        },
    )
    async def search_document(args):
        try:
            text = doc_store.search(args["filename"], args["keywords"])
        except Exception as e:
            return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
        return {"content": [{"type": "text", "text": text}]}

    tools.append(search_document)

    @tool(
        "read_document",
        (
            "Read a chunk of a Treasury Bulletin document by character offset. "
            "Use match_pos (midpoint of a char range from search_document) to center the window. "
            "Use start to page forward. Output includes line numbers."
        ),
        {
            "type": "object",
            "properties": {
                "filename":  {"type": "string", "description": "The .txt filename of the bulletin."},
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
        @tool(
            "find_pdf_page",
            (
                "Search all pages of a Treasury Bulletin PDF for keywords and return matching "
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
                        "description": "Bulletin filename (.txt or .pdf).",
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

        @tool(
            "read_pdf_pages",
            (
                "Render specific pages of a Treasury Bulletin PDF as images for visual inspection. "
                "LAST RESORT ONLY: use exclusively for charts, plots, diagrams that cannot be read "
                "from the .txt file. Call find_pdf_page first to get the exact page number. "
                "Maximum 5 pages per call. "
                "Returns file paths — immediately call the Read tool on each path to view the image."
            ),
            {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Bulletin filename (.txt or .pdf).",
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
            try:
                content = pdf_renderer.render_pages(args["filename"], args["pages"])
            except Exception as e:
                import traceback
                return {"content": [{"type": "text", "text": f"Error: {e}\n{traceback.format_exc()}"}], "is_error": True}
            return {"content": content}

        tools.append(read_pdf_pages)

    if repl is not None:
        @tool(
            "python_repl",
            (
                "Execute Python in a persistent, stateful environment. "
                "numpy (np), pandas (pd), scipy.stats, math, statistics are pre-imported. "
                "State persists across calls. Print values to see them."
            ),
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
            "Fetch a URL using real browser headers to bypass simple bot-blocks (HTTP 403, 429). "
            "Use this when WebFetch returns 403/4xx on a site that would load normally in a browser. "
            "For data download endpoints (CSV, TXT), pass the series/page URL as 'referer' to mimic "
            "a user clicking a download button — this bypasses Referer checks. "
            "Returns up to 80,000 characters of the response body. "
            "Prefer JSON/CSV endpoints over HTML when available."
        ),
        {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "The URL to fetch."},
                "timeout": {"type": "integer", "description": "Timeout in seconds (default 20)."},
            },
            "required": ["url"],
        },
    )
    async def fetch_url(args):
        try:
            text = _fetch_url(args["url"], timeout=args.get("timeout", 20), referer=args.get("referer"))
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
) -> str:
    """Run a subagent query and return the final text."""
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
                result_received.set()
    finally:
        # Explicitly close the generator even if cancelled, so the subprocess
        # receives SIGTERM synchronously here rather than via a background GC Task.
        try:
            await asyncio.shield(_gen.aclose())
        except Exception:
            pass
        if stderr_log is not None:
            stderr_log.close()

    return final_text


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

class Agent:
    def __init__(
        self,
        model: str = "claude-opus-4-7",
        effort: EffortLevel = "max",
        max_turns: int = 80,
        max_subagents: int = 5,
        trace_path: str | Path | None = None,
        uid: str | None = None,
    ):
        self.model = model
        self.effort = effort
        self.max_turns = max_turns
        self.max_subagents = max_subagents
        self.uid = uid
        self.doc_store = DocumentStore()
        self.pdf_renderer = PDFRenderer()
        self.repl = PythonREPL()
        self._cwd = str(Path(__file__).parents[2])
        self._subagent_sem: asyncio.Semaphore | None = None  # created lazily inside async context
        self._trace_file = None
        if trace_path is not None:
            p = Path(trace_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            self._trace_file = p.open("a", encoding="utf-8")
        self._subagent_counter = 0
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
    # Async core
    # ------------------------------------------------------------------

    async def _run_async(self, question: str) -> str:
        result_received = asyncio.Event()

        async def prompt_stream():
            yield {
                "type": "user",
                "message": {"role": "user", "content": question},
                "parent_tool_use_id": None,
            }
            await result_received.wait()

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
        turn = 0

        async for message in query(prompt=prompt_stream(), options=options):
            if isinstance(message, AssistantMessage):
                self._trace_assistant(turn, message)
                turn += 1
                for block in message.content:
                    if isinstance(block, TextBlock) and block.text:
                        final_text = block.text
            elif isinstance(message, ResultMessage):
                self._trace_result(message)
                if message.is_error:
                    result_received.set()
                    raise RuntimeError(f"Agent session failed (is_error=True): {message.result or final_text}")
                if message.result:
                    final_text = message.result
                result_received.set()

        return final_text

    # ------------------------------------------------------------------
    # Orchestrator MCP server
    # ------------------------------------------------------------------

    def _build_orchestrator_mcp_server(self):
        """Build the orchestrator's MCP server: document tools + run_parallel_subagents."""
        tools = _build_doc_tools(self.doc_store, self.pdf_renderer, self.repl)

        doc_store = self.doc_store
        cwd = self._cwd
        agent_self = self

        # --- fetch_url ---
        @tool(
            "fetch_url",
            (
                "Fetch a URL using real browser headers to bypass simple bot-blocks (HTTP 403, 429). "
                "Use this when WebFetch returns 403/4xx on a site that would load normally in a browser. "
                "Returns up to 80,000 characters of the response body. "
                "Prefer JSON/CSV endpoints over HTML when available."
            ),
            {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "The URL to fetch."},
                    "timeout": {"type": "integer", "description": "Timeout in seconds (default 20)."},
                    "referer": {"type": "string", "description": "Referer header value (e.g. the page the download link was on). Helps bypass sites that check Referer before serving data files."},
                },
                "required": ["url"],
            },
        )
        async def fetch_url(args):
            try:
                text = _fetch_url(args["url"], timeout=args.get("timeout", 20), referer=args.get("referer"))
            except Exception as e:
                return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
            return {"content": [{"type": "text", "text": text}]}

        tools.append(fetch_url)

        # --- helpers for building subagent coroutines ---

        def _make_search_coro(task_spec: dict, effort: str):
            task = task_spec["task"]
            candidates = task_spec.get("candidate_bulletins", [])
            keywords = task_spec.get("keywords", [])
            prompt = (
                f"Search task: {task}\n\n"
                f"Candidate bulletins to search first:\n"
                + "\n".join(f"  - {f}" for f in candidates)
                + f"\n\nKeywords to search for: {keywords}\n\n"
                "Search thoroughly and return your findings in the required format."
            )
            # Reuse the orchestrator's DocumentStore so already-cached files are not re-read.
            sub_server = _create_mcp_server(_MCP_SERVER_NAME, doc_store, PDFRenderer(), None)
            agent_self._subagent_counter += 1
            sid = f"search_{agent_self._subagent_counter:03d}"
            return _run_subagent(
                prompt=prompt,
                system_prompt=SEARCH_AGENT_PROMPT,
                model="claude-opus-4-7",
                effort=effort,
                max_turns=40,
                allowed_tools=_SEARCH_AGENT_TOOLS,
                mcp_server=sub_server,
                cwd=cwd,
                trace_file=agent_self._trace_file,
                uid=agent_self.uid,
                subagent_role="search",
                subagent_id=sid,
            )

        def _make_web_coro(task_spec: dict, effort: str):
            task = task_spec["task"]
            sources = task_spec.get("sources", [])
            if sources:
                prompt = (
                    f"Research task: {task}\n\n"
                    f"REQUIRED data sources (use ONLY these): {', '.join(sources)}\n\n"
                    "Search thoroughly and return your findings in the required format."
                )
            else:
                prompt = (
                    f"Research task: {task}\n\n"
                    "No specific source required — use the most authoritative source available.\n\n"
                    "Return your findings in the required format."
                )
            agent_self._subagent_counter += 1
            sid = f"web_{agent_self._subagent_counter:03d}"
            return _run_subagent(
                prompt=prompt,
                system_prompt=WEB_AGENT_PROMPT,
                model="claude-opus-4-7",
                effort=effort,
                max_turns=20,
                allowed_tools=_WEB_AGENT_TOOLS,
                mcp_server=_create_web_mcp_server(_MCP_SERVER_NAME),
                cwd=cwd,
                trace_file=agent_self._trace_file,
                uid=agent_self.uid,
                subagent_role="web",
                subagent_id=sid,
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
                                "candidate_bulletins": {"type": "array", "items": {"type": "string"}},
                                "keywords": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["task", "candidate_bulletins", "keywords"],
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
            # Lazily create the semaphore inside the async context (avoids Python 3.10
            # DeprecationWarning for primitives created outside a running event loop).
            if agent_self._subagent_sem is None:
                agent_self._subagent_sem = asyncio.Semaphore(agent_self.max_subagents)
            sem = agent_self._subagent_sem

            effort = args.get("effort", "high")
            search_specs = args.get("search_tasks", [])
            web_specs = args.get("web_tasks", [])

            async def _run_search(task_spec):
                async with sem:
                    return await asyncio.wait_for(
                        _make_search_coro(task_spec, effort), timeout=_SUBAGENT_TIMEOUT_SEARCH
                    )

            async def _run_web(task_spec):
                async with sem:
                    return await asyncio.wait_for(
                        _make_web_coro(task_spec, effort), timeout=_SUBAGENT_TIMEOUT_WEB
                    )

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
