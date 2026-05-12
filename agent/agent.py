"""
Claude Code SDK-based agent with document and web search capabilities.

Custom document tools (list_documents, search_document, read_document,
python_repl) are exposed as an in-process MCP server.

Built-in Claude Code tools used: WebSearch, WebFetch.
"""

import asyncio
import concurrent.futures
import datetime
import json
from pathlib import Path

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

from .prompts import SYSTEM_PROMPT
from .tools import DocumentStore, PDFRenderer, PythonREPL

_MCP_SERVER_NAME = "officeqa"
_MCP_TOOL_NAMES = [
    "list_documents",
    "search_document",
    "read_document",
    "find_pdf_page",
    "read_pdf_pages",
    "python_repl",
]
_ALLOWED_TOOLS = [
    "WebSearch",
    "WebFetch",
    "Read",  # needed to view rendered PDF page images
] + [f"mcp__{_MCP_SERVER_NAME}__{t}" for t in _MCP_TOOL_NAMES]


class Agent:
    def __init__(
        self,
        model: str = "claude-opus-4-7",
        max_turns: int = 50,
        trace_path: str | Path | None = None,
        uid: str | None = None,
    ):
        self.model = model
        self.max_turns = max_turns
        self.uid = uid
        self.doc_store = DocumentStore()
        self.pdf_renderer = PDFRenderer()
        self.repl = PythonREPL()
        self._trace_file = None
        if trace_path is not None:
            p = Path(trace_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            self._trace_file = p.open("a", encoding="utf-8")
        self._mcp_server = self._build_mcp_server()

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
            # Inside Jupyter / an existing event loop — run in a thread.
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(asyncio.run, self._run_async(question)).result()
        else:
            return asyncio.run(self._run_async(question))

    # ------------------------------------------------------------------
    # Async core
    # ------------------------------------------------------------------

    async def _run_async(self, question: str) -> str:
        import asyncio

        # SDK MCP servers require streaming mode (bidirectional stdin/stdout).
        # The generator must keep stdin open until the result arrives (so MCP
        # control responses can flow), then exit so end_input() closes stdin
        # and the CLI process can terminate cleanly.
        result_received = asyncio.Event()

        async def prompt_stream():
            yield {
                "type": "user",
                "message": {"role": "user", "content": question},
                "parent_tool_use_id": None,
            }
            await result_received.wait()  # keeps stdin open during MCP calls

        options = ClaudeCodeOptions(
            model=self.model,
            max_turns=self.max_turns,
            system_prompt=SYSTEM_PROMPT,
            mcp_servers={_MCP_SERVER_NAME: self._mcp_server},
            allowed_tools=_ALLOWED_TOOLS,
            permission_mode="bypassPermissions",
            cwd=str(Path(__file__).parents[2]),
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
                result_received.set()  # lets prompt_stream() exit → stdin closes → CLI exits

        return final_text

    # ------------------------------------------------------------------
    # MCP server
    # ------------------------------------------------------------------

    def _build_mcp_server(self):
        """Expose DocumentStore, PDFRenderer, and PythonREPL as an in-process MCP server."""
        doc_store = self.doc_store
        pdf_renderer = self.pdf_renderer
        repl = self.repl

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

        @tool(
            "find_pdf_page",
            (
                "Search all pages of a Treasury Bulletin PDF for keywords and return matching "
                "PDF page indices with text snippets. Use this to find the correct PDF page index "
                "before calling read_pdf_pages. "
                "IMPORTANT: the printed page number inside the document (e.g. in a caption or "
                "header) does NOT equal the PDF page index — front matter shifts the numbering. "
                "Always use this tool to resolve the true PDF page index. "
                "Do NOT use just to read text — use the .txt tools for that."
            ),
            {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Bulletin filename (.txt or .pdf, e.g. 'treasury_bulletin_1952_06.txt').",
                    },
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Keywords to locate (e.g. ['Chart 1', 'Figure', 'foreign exchange']).",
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

        @tool(
            "read_pdf_pages",
            (
                "Render specific pages of a Treasury Bulletin PDF as images for visual inspection. "
                "LAST RESORT ONLY: use exclusively for content that is inherently visual — "
                "charts, plots, diagrams — and cannot be read from the .txt file. "
                "Never use to re-read text or tables already available via text tools. "
                "Call find_pdf_page first to get the exact page number. "
                "Maximum 5 pages per call. "
                "Returns file paths — immediately call the Read tool on each path to view the image."
            ),
            {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Bulletin filename (.txt or .pdf, e.g. 'treasury_bulletin_1952_06.txt').",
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

        return create_sdk_mcp_server(
            _MCP_SERVER_NAME,
            tools=[list_documents, search_document, read_document, find_pdf_page, read_pdf_pages, python_repl],
        )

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
