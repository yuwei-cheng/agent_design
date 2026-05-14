"""
Orchestrator agent with search and verification subagents.

Architecture:
  Orchestrator (claude-opus-4-7, effort=max)
    └─ run_search_subagent  → SearchAgent  (claude-opus-4-7, effort=high)
    └─ run_verification_subagent → VerifyAgent (claude-opus-4-7, effort=xhigh)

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

from .prompts import SEARCH_AGENT_PROMPT, SYSTEM_PROMPT, VERIFY_AGENT_PROMPT, WEB_AGENT_PROMPT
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

_ORCHESTRATOR_TOOLS = [
    "WebSearch",
    "WebFetch",
    "Read",
    "mcp__officeqa__run_search_subagent",
    "mcp__officeqa__run_verification_subagent",
    "mcp__officeqa__run_web_search_subagent",
] + [f"mcp__{_MCP_SERVER_NAME}__{t}" for t in _ALL_MCP_TOOL_NAMES]

_SEARCH_AGENT_TOOLS = [f"mcp__{_MCP_SERVER_NAME}__{t}" for t in _DOC_TOOL_NAMES]

_VERIFY_AGENT_TOOLS = [f"mcp__{_MCP_SERVER_NAME}__{t}" for t in _DOC_TOOL_NAMES + ["python_repl"]]

_WEB_AGENT_TOOLS = ["WebSearch", "WebFetch", f"mcp__{_MCP_SERVER_NAME}__fetch_url"]


# ---------------------------------------------------------------------------
# MCP server factory
# ---------------------------------------------------------------------------

def _create_web_mcp_server(server_name: str):
    """Minimal MCP server exposing only the fetch_url tool for the web subagent."""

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
            },
            "required": ["url"],
        },
    )
    async def fetch_url(args):
        try:
            text = _fetch_url(args["url"], timeout=args.get("timeout", 20))
        except Exception as e:
            return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
        return {"content": [{"type": "text", "text": text}]}

    return create_sdk_mcp_server(server_name, tools=[fetch_url])


def _create_mcp_server(
    server_name: str,
    doc_store: DocumentStore,
    pdf_renderer: PDFRenderer | None,
    repl: PythonREPL | None,
):
    """Create an in-process MCP server exposing the given tool instances."""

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

    return create_sdk_mcp_server(server_name, tools=tools)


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
) -> str:
    """Run a subagent query and return the final text."""
    result_received = asyncio.Event()

    async def _stream():
        yield {
            "type": "user",
            "message": {"role": "user", "content": prompt},
            "parent_tool_use_id": None,
        }
        await result_received.wait()

    options = ClaudeCodeOptions(
        model=model,
        max_turns=max_turns,
        system_prompt=system_prompt,
        mcp_servers={_MCP_SERVER_NAME: mcp_server} if mcp_server is not None else {},
        allowed_tools=allowed_tools,
        permission_mode="bypassPermissions",
        cwd=cwd,
        extra_args={"effort": effort},
    )

    final_text = ""
    async for message in query(prompt=_stream(), options=options):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock) and block.text:
                    final_text = block.text
        elif isinstance(message, ResultMessage):
            if message.result:
                final_text = message.result
            result_received.set()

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
        trace_path: str | Path | None = None,
        uid: str | None = None,
    ):
        self.model = model
        self.effort = effort
        self.max_turns = max_turns
        self.uid = uid
        self.doc_store = DocumentStore()
        self.pdf_renderer = PDFRenderer()
        self.repl = PythonREPL()
        self._cwd = str(Path(__file__).parents[2])
        self._trace_file = None
        if trace_path is not None:
            p = Path(trace_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            self._trace_file = p.open("a", encoding="utf-8")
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
                if message.result:
                    final_text = message.result
                result_received.set()

        return final_text

    # ------------------------------------------------------------------
    # Orchestrator MCP server (includes subagent-spawning tools)
    # ------------------------------------------------------------------

    def _build_orchestrator_mcp_server(self):
        """Build the orchestrator's MCP server: document tools + subagent launchers."""
        doc_store = self.doc_store
        pdf_renderer = self.pdf_renderer
        repl = self.repl
        cwd = self._cwd
        model = self.model

        # Build a combined server with document tools + subagent launchers.
        tools = []

        # --- list_documents ---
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
                text = doc_store.list_files(year_start=args.get("year_start"), year_end=args.get("year_end"))
            except Exception as e:
                return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
            return {"content": [{"type": "text", "text": text}]}

        tools.append(list_documents)

        # --- search_document ---
        @tool(
            "search_document",
            "Search for keywords inside a Treasury Bulletin document and return surrounding context.",
            {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "The .txt filename."},
                    "keywords": {"type": "array", "items": {"type": "string"}, "description": "Keywords to search for."},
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

        # --- read_document ---
        @tool(
            "read_document",
            "Read a chunk of a Treasury Bulletin document by character offset.",
            {
                "type": "object",
                "properties": {
                    "filename":  {"type": "string"},
                    "match_pos": {"type": "integer", "description": "Center window on this char position."},
                    "start":     {"type": "integer", "description": "Start offset (default 0)."},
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

        # --- find_pdf_page ---
        @tool(
            "find_pdf_page",
            (
                "Search all pages of a Treasury Bulletin PDF for keywords. "
                "IMPORTANT: printed page numbers ≠ PDF page indices. Always use this tool first. "
                "Do NOT use just to read text."
            ),
            {
                "type": "object",
                "properties": {
                    "filename": {"type": "string"},
                    "keywords": {"type": "array", "items": {"type": "string"}},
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

        # --- read_pdf_pages ---
        @tool(
            "read_pdf_pages",
            (
                "Render PDF pages as images. LAST RESORT — only for charts/diagrams. "
                "Call find_pdf_page first. Max 5 pages. Read the returned file paths with the Read tool."
            ),
            {
                "type": "object",
                "properties": {
                    "filename": {"type": "string"},
                    "pages": {"type": "array", "items": {"type": "integer"}, "description": "1-indexed pages (max 5)."},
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

        # --- python_repl ---
        @tool(
            "python_repl",
            (
                "Execute Python in a persistent, stateful environment. "
                "numpy (np), pandas (pd), scipy.stats, math, statistics are pre-imported. "
                "State persists across calls. Print values to see them."
            ),
            {
                "type": "object",
                "properties": {"code": {"type": "string", "description": "Python code to execute."}},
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
                    "url": {
                        "type": "string",
                        "description": "The URL to fetch.",
                    },
                    "timeout": {
                        "type": "integer",
                        "description": "Request timeout in seconds (default 20).",
                    },
                },
                "required": ["url"],
            },
        )
        async def fetch_url(args):
            try:
                text = _fetch_url(args["url"], timeout=args.get("timeout", 20))
            except Exception as e:
                return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
            return {"content": [{"type": "text", "text": text}]}

        tools.append(fetch_url)

        # --- run_search_subagent ---
        @tool(
            "run_search_subagent",
            (
                "Spawn a dedicated search subagent to locate data in Treasury Bulletin documents. "
                "The subagent will search the specified candidate bulletins and return structured findings. "
                "Use this for broad searches across multiple files. You may call it multiple times in "
                "parallel for different year ranges or data series."
            ),
            {
                "type": "object",
                "properties": {
                    "task": {
                        "type": "string",
                        "description": "Description of what data to find (metric, time period, context).",
                    },
                    "candidate_bulletins": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of bulletin filenames to search first (e.g. ['treasury_bulletin_1941_01.txt']).",
                    },
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Keywords to search for within each bulletin.",
                    },
                    "effort": {
                        "type": "string",
                        "enum": ["low", "medium", "high", "xhigh", "max"],
                        "description": "Thinking effort level for this search. Default: 'high'.",
                    },
                },
                "required": ["task", "candidate_bulletins", "keywords"],
            },
        )
        async def run_search_subagent(args):
            task = args["task"]
            candidates = args.get("candidate_bulletins", [])
            keywords = args.get("keywords", [])
            effort = args.get("effort", "high")

            prompt = (
                f"Search task: {task}\n\n"
                f"Candidate bulletins to search first:\n"
                + "\n".join(f"  - {f}" for f in candidates)
                + f"\n\nKeywords to search for: {keywords}\n\n"
                "Search thoroughly and return your findings in the required format."
            )

            sub_doc_store = DocumentStore()
            sub_server = _create_mcp_server(_MCP_SERVER_NAME, sub_doc_store, None, None)

            try:
                result = await _run_subagent(
                    prompt=prompt,
                    system_prompt=SEARCH_AGENT_PROMPT,
                    model="claude-opus-4-7",
                    effort=effort,
                    max_turns=25,
                    allowed_tools=_SEARCH_AGENT_TOOLS,
                    mcp_server=sub_server,
                    cwd=cwd,
                )
            except Exception as e:
                import traceback
                return {"content": [{"type": "text", "text": f"Search subagent error: {e}\n{traceback.format_exc()}"}], "is_error": True}

            return {"content": [{"type": "text", "text": result}]}

        tools.append(run_search_subagent)

        # --- run_verification_subagent ---
        @tool(
            "run_verification_subagent",
            (
                "Spawn a verification subagent to independently check a proposed answer. "
                "Provide the original question, your proposed answer, and the evidence (document excerpts). "
                "The verifier re-derives the answer from scratch and reports CONFIRMED or DISCREPANCY."
            ),
            {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "The original research question.",
                    },
                    "proposed_answer": {
                        "type": "string",
                        "description": "Your current proposed answer (value, with units).",
                    },
                    "evidence": {
                        "type": "string",
                        "description": "Exact document excerpts (rows, columns, values) used to derive the answer.",
                    },
                    "source_docs": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Bulletin filenames the answer was derived from.",
                    },
                    "effort": {
                        "type": "string",
                        "enum": ["low", "medium", "high", "xhigh", "max"],
                        "description": "Thinking effort level for verification. Default: 'xhigh'.",
                    },
                },
                "required": ["question", "proposed_answer", "evidence"],
            },
        )
        async def run_verification_subagent(args):
            question = args["question"]
            proposed = args["proposed_answer"]
            evidence = args["evidence"]
            sources = args.get("source_docs", [])
            effort = args.get("effort", "xhigh")

            prompt = (
                f"Question: {question}\n\n"
                f"Proposed answer: {proposed}\n\n"
                f"Source documents: {sources}\n\n"
                f"Evidence (document excerpts):\n{evidence}\n\n"
                "Please verify this answer independently."
            )

            sub_doc_store = DocumentStore()
            sub_repl = PythonREPL()
            sub_server = _create_mcp_server(_MCP_SERVER_NAME, sub_doc_store, None, sub_repl)

            try:
                result = await _run_subagent(
                    prompt=prompt,
                    system_prompt=VERIFY_AGENT_PROMPT,
                    model=model,
                    effort=effort,
                    max_turns=30,
                    allowed_tools=_VERIFY_AGENT_TOOLS,
                    mcp_server=sub_server,
                    cwd=cwd,
                )
            except Exception as e:
                import traceback
                return {"content": [{"type": "text", "text": f"Verification subagent error: {e}\n{traceback.format_exc()}"}], "is_error": True}

            return {"content": [{"type": "text", "text": result}]}

        tools.append(run_verification_subagent)

        # --- run_web_search_subagent ---
        @tool(
            "run_web_search_subagent",
            (
                "Spawn a web research subagent to fetch data from the web. Two use cases: "
                "(1) The question names specific sources (e.g. 'World Bank', 'IMF') — pass them in "
                "'sources' and the subagent will use ONLY those sources. "
                "(2) The data could not be found in Treasury Bulletin documents — omit 'sources' "
                "and the subagent will search freely for the best available data. "
                "Never call WebSearch/WebFetch directly when a named source is required."
            ),
            {
                "type": "object",
                "properties": {
                    "task": {
                        "type": "string",
                        "description": "What data to find: metric name, time period, units, and any other context.",
                    },
                    "sources": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "Named data sources required by the question "
                            "(e.g. ['World Bank', 'IMF']). When provided, the subagent uses ONLY "
                            "these sources. Omit to allow free web search as a fallback."
                        ),
                    },
                    "effort": {
                        "type": "string",
                        "enum": ["low", "medium", "high", "xhigh", "max"],
                        "description": "Thinking effort level. Default: 'high'.",
                    },
                },
                "required": ["task"],
            },
        )
        async def run_web_search_subagent(args):
            task = args["task"]
            sources = args.get("sources", [])
            effort = args.get("effort", "high")

            if sources:
                sources_str = ", ".join(sources)
                prompt = (
                    f"Research task: {task}\n\n"
                    f"REQUIRED data sources (use ONLY these): {sources_str}\n\n"
                    "Search thoroughly and return your findings in the required format."
                )
            else:
                prompt = (
                    f"Research task: {task}\n\n"
                    "No specific source is required — search freely and use the most "
                    "authoritative source available. Report which source you used.\n\n"
                    "Return your findings in the required format."
                )

            web_mcp = _create_web_mcp_server(_MCP_SERVER_NAME)
            try:
                result = await _run_subagent(
                    prompt=prompt,
                    system_prompt=WEB_AGENT_PROMPT,
                    model="claude-opus-4-7",
                    effort=effort,
                    max_turns=20,
                    allowed_tools=_WEB_AGENT_TOOLS,
                    mcp_server=web_mcp,
                    cwd=cwd,
                )
            except Exception as e:
                import traceback
                return {"content": [{"type": "text", "text": f"Web search subagent error: {e}\n{traceback.format_exc()}"}], "is_error": True}

            return {"content": [{"type": "text", "text": result}]}

        tools.append(run_web_search_subagent)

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
