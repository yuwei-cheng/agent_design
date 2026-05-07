"""
Tool implementations and schemas for the OfficeQA agent.

DocumentStore reads Treasury Bulletin .txt files from the extracted
treasury_bulletins_parsed/transformed/ directory.

Files are named treasury_bulletin_YYYY_MM.txt and span 1939–2025.
"""

import bisect
import io
import re
import traceback
import urllib.request
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

TRANSFORMED_DIR = (
    Path(__file__).parents[2]
    / "treasury_bulletins_parsed"
    / "transformed"
)

# Lines of context returned on each side of a keyword match
_CONTEXT_LINES = 5
# Hard cap on characters returned by read_document
_MAX_READ = 100000
# Maximum number of distinct snippet windows returned by search_document
_MAX_WINDOWS = 10


_MAX_REPL_OUTPUT = 5000
# Max characters returned by fetch_url
_MAX_FETCH = 20000

# Substrings that indicate bulk filesystem scanning — blocked in the REPL.
_REPL_BLOCKED = ("glob", "os.listdir", "os.walk", "os.scandir", "subprocess")


class PythonREPL:
    """Persistent, stateful Python execution environment for numerical work."""

    def __init__(self):
        self._globals: dict = {}
        # Pre-import common scientific libraries so the agent doesn't have to.
        exec("import math, statistics", self._globals)  # noqa: S102
        for stmt in (
            "import numpy as np",
            "import pandas as pd",
            "from scipy import stats",
        ):
            try:
                exec(stmt, self._globals)  # noqa: S102
            except ImportError:
                pass

    def execute(self, code: str) -> str:
        for token in _REPL_BLOCKED:
            if token in code:
                return f"Blocked: '{token}' is not permitted in the Python REPL."

        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        try:
            with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
                exec(code, self._globals)  # noqa: S102
        except Exception:
            return traceback.format_exc()[:_MAX_REPL_OUTPUT]

        out = stdout_buf.getvalue()
        err = stderr_buf.getvalue()
        combined = out + (f"\n[stderr]\n{err}" if err else "")
        if not combined.strip():
            return "(no output)"
        if len(combined) > _MAX_REPL_OUTPUT:
            combined = combined[:_MAX_REPL_OUTPUT] + "\n[output truncated]"
        return combined


class DocumentStore:
    """Reader for extracted Treasury Bulletin .txt files."""

    def __init__(self, doc_dir: Path = TRANSFORMED_DIR):
        self._dir = doc_dir
        self._cache: dict[str, str] = {}
        # Sorted list of all available filenames, built once
        self._all_files: list[str] = sorted(
            p.name for p in self._dir.glob("treasury_bulletin_*.txt")
        )

    def _load(self, filename: str) -> str:
        if filename not in self._cache:
            path = self._dir / filename
            if not path.exists():
                raise FileNotFoundError(
                    f"'{filename}' not found in {self._dir}."
                )
            self._cache[filename] = path.read_text(encoding="utf-8", errors="replace")
        return self._cache[filename]

    def list_files(self, year_start: int | None = None, year_end: int | None = None) -> str:
        """Return available bulletin filenames, optionally filtered by year range."""
        files = self._all_files
        if year_start is not None:
            files = [f for f in files if _year_of(f) >= year_start]
        if year_end is not None:
            files = [f for f in files if _year_of(f) <= year_end]
        if not files:
            return "No bulletins found for the specified year range."
        lines = [f"  {f}" for f in files]
        return (
            f"{len(files)} bulletin(s) available"
            + (f" ({year_start}–{year_end})" if year_start or year_end else "")
            + ":\n"
            + "\n".join(lines)
        )

    def search(self, filename: str, keywords: list[str]) -> str:
        """Return snippets around every keyword match, merged when overlapping."""
        try:
            text = self._load(filename)
        except FileNotFoundError as e:
            return str(e)

        total = len(text)
        pattern = "|".join(re.escape(kw) for kw in keywords)
        matches = list(re.finditer(pattern, text, re.IGNORECASE))

        if not matches:
            return (
                f"No matches for {keywords!r} in {filename} "
                f"(document is {total:,} chars)."
            )

        # Build index of line-start offsets for line-based windowing
        line_starts = [0]
        for i, ch in enumerate(text):
            if ch == "\n":
                line_starts.append(i + 1)

        def char_to_line(pos: int) -> int:
            return bisect.bisect_right(line_starts, pos) - 1

        windows: list[tuple[int, int]] = []
        for m in matches:
            line_idx = char_to_line(m.start())
            start_line = max(0, line_idx - _CONTEXT_LINES)
            end_line = min(len(line_starts) - 1, line_idx + _CONTEXT_LINES)
            s = line_starts[start_line]
            e = line_starts[end_line + 1] if end_line + 1 < len(line_starts) else total
            if windows and s <= windows[-1][1]:
                windows[-1] = (windows[-1][0], e)
            else:
                windows.append((s, e))

        snippets = []
        for s, e in windows[:_MAX_WINDOWS]:
            snippets.append(
                f"[{filename} | chars {s:,}–{e:,} of {total:,}]\n{text[s:e]}"
            )

        result = "\n\n---\n\n".join(snippets)
        if len(windows) > _MAX_WINDOWS:
            result += f"\n\n[{len(windows) - _MAX_WINDOWS} more match region(s) omitted]"
        return result

    def read(
        self,
        filename: str,
        start: int = 0,
        length: int = 8000,
        match_pos: int | None = None,
    ) -> str:
        """Read a contiguous slice of a document by character offset.

        If match_pos is given (e.g. the midpoint of a search snippet's char
        range), the window is centered around that position and start is ignored.
        The window is always snapped to line boundaries so output is never split
        mid-line.
        """
        try:
            text = self._load(filename)
        except FileNotFoundError as e:
            return str(e)

        length = min(length, _MAX_READ)
        total = len(text)

        if match_pos is not None:
            start = max(0, match_pos - length // 2)

        # Snap start backward to the nearest line boundary
        while start > 0 and text[start - 1] != "\n":
            start -= 1

        chunk = text[start : start + length]

        # Compute 1-based line numbers for the header
        line_start = text[:start].count("\n") + 1
        line_end = line_start + chunk.count("\n")

        header = (
            f"[{filename} | chars {start:,}–{start + len(chunk):,} of {total:,}"
            f" | lines {line_start}–{line_end}]\n"
        )
        next_start = start + len(chunk)
        footer = (
            ""
            if next_start >= total
            else (
                f"\n\n[Document continues. "
                f"Call read_document with start={next_start} for next chunk.]"
            )
        )
        return header + chunk + footer


def fetch_url(url: str) -> str:
    """Fetch a URL and return its text content with HTML stripped."""
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; OfficeQA-agent/1.0)"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
            html = raw.decode(charset, errors="replace")
    except urllib.error.URLError as e:
        return f"fetch_url error: {e}"

    # Strip tags with a simple regex pass (good enough for data tables)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<script[^>]*>.*?</script>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.strip()

    if len(text) > _MAX_FETCH:
        text = text[:_MAX_FETCH] + f"\n\n[Page truncated at {_MAX_FETCH:,} chars]"
    return f"[{url}]\n\n{text}"


def _year_of(filename: str) -> int:
    """Extract year from treasury_bulletin_YYYY_MM.txt."""
    m = re.search(r"_(\d{4})_", filename)
    return int(m.group(1)) if m else 0


# ---------------------------------------------------------------------------
# Tool schemas passed to the Claude API
# ---------------------------------------------------------------------------

TOOL_SCHEMAS: list[dict] = [
    {
        "type": "web_search_20260209",
        "name": "web_search",
    },
    {
        "name": "fetch_url",
        "description": (
            "Fetch the full text content of a web page by URL. "
            "Use this after web_search identifies a relevant URL to actually read "
            "the page content — web_search only returns titles and snippets, not the "
            "full data. Essential for reading tables from specific pages like the "
            "Minneapolis Fed CPI table."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The full URL to fetch.",
                },
            },
            "required": ["url"],
        },
    },
    {
        "name": "python_repl",
        "description": (
            "Execute Python code in a persistent, stateful environment. "
            "Use this for all numerical computation: arithmetic, aggregation, "
            "unit conversion, CPI/inflation adjustment, OLS regression, and any "
            "multi-step calculation where intermediate values must be exact. "
            "State persists across calls — variables set in one call are available "
            "in the next. numpy (np), pandas (pd), scipy.stats, math, and statistics "
            "are pre-imported. Print values you want to see."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Python code to execute.",
                },
            },
            "required": ["code"],
        },
    },
    {
        "name": "list_documents",
        "description": (
            "List available Treasury Bulletin filenames, optionally filtered by year range. "
            "Use this first to identify which bulletin(s) are likely to contain the answer. "
            "Publishing schedule: monthly (all 12 months) from 1939–1982; "
            "quarterly (months 03, 06, 09, 12 only) from 1983 onward."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "year_start": {
                    "type": "integer",
                    "description": "Filter to bulletins published in this year or later.",
                },
                "year_end": {
                    "type": "integer",
                    "description": "Filter to bulletins published in this year or earlier.",
                },
            },
            "required": [],
        },
    },
    {
        "name": "search_document",
        "description": (
            "Search for keywords inside a Treasury Bulletin document and return the "
            "surrounding context. Use this to locate a specific table or data series "
            "within a bulletin."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": (
                        "The .txt filename of the bulletin "
                        "(e.g. 'treasury_bulletin_1941_01.txt')."
                    ),
                },
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Keywords to search for "
                        "(e.g. ['national defense', 'expenditures', '1940'])."
                    ),
                },
            },
            "required": ["filename", "keywords"],
        },
    },
    {
        "name": "read_document",
        "description": (
            "Read a chunk of a Treasury Bulletin document by character offset. "
            "Typical workflow: call search_document first; its output shows char ranges "
            "like 'chars 4,200–5,800'. To read broader context around a match, pass "
            "match_pos=(midpoint of that range) — the window will be centered there. "
            "To page forward from a prior read, pass start=(next_start value) shown at "
            "the bottom of the previous result. Output includes line numbers so you can "
            "orient yourself in the document."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": "The .txt filename of the bulletin.",
                },
                "match_pos": {
                    "type": "integer",
                    "description": (
                        "Character position to center the read window on — typically "
                        "the midpoint of a char range returned by search_document "
                        "(e.g. for 'chars 4,200–5,800' use 5000). "
                        "When provided, start is ignored."
                    ),
                },
                "start": {
                    "type": "integer",
                    "description": (
                        "Character offset to start reading from (default 0). "
                        "Use the 'next chunk' start value from a previous read to page forward. "
                        "Ignored when match_pos is provided."
                    ),
                },
                "length": {
                    "type": "integer",
                    "description": "Number of characters to read (default 8000, max 10000).",
                },
            },
            "required": ["filename"],
        },
    },
]
