"""
Tool implementations and schemas for the OfficeQA agent.

DocumentStore reads Treasury Bulletin .txt files from the extracted
treasury_bulletins_parsed/transformed/ directory.

Files are named treasury_bulletin_YYYY_MM.txt and span 1939–2025.
"""

import bisect
import io
import re
import subprocess
import traceback
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import fitz  # PyMuPDF — renders PDFs in-process, no external binary needed
import requests as _requests

TRANSFORMED_DIR = (
    Path(__file__).parents[2]
    / "treasury_bulletins_parsed"
    / "transformed"
)

PDF_DIR = Path(__file__).parents[2] / "treasury_bulletin_pdfs"
TMP_DIR = Path(__file__).parent / "tmp"
TMP_DIR.mkdir(exist_ok=True)

# Maximum pages that can be rendered in a single read_pdf_pages call
_MAX_PDF_PAGES = 5
# JPEG resolution for PDF rendering (DPI)
_PDF_DPI = 120

# Lines of context returned on each side of a keyword match
_CONTEXT_LINES = 5
# Hard cap on characters returned by read_document
_MAX_READ = 100000
# Maximum number of distinct snippet windows returned by search_document
_MAX_WINDOWS = 10


_MAX_REPL_OUTPUT = 5000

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


def _resolve_pdf_path(filename: str, pdf_dir: Path = PDF_DIR) -> Path:
    stem = Path(filename).stem
    pdf_path = pdf_dir / f"{stem}.pdf"
    if not pdf_path.exists():
        raise FileNotFoundError(f"No PDF found for '{filename}' in {pdf_dir}.")
    return pdf_path


def _render_pdf_pages(pdf_path: Path, pages: list[int]) -> list[Path]:
    """Render 1-indexed page numbers to JPEG via PyMuPDF and return their paths."""
    doc = fitz.open(str(pdf_path))
    stem = pdf_path.stem
    out_paths = []
    for page_num in pages:
        page = doc[page_num - 1]  # fitz is 0-indexed
        pix = page.get_pixmap(dpi=_PDF_DPI)
        out_path = TMP_DIR / f"officeqa_{stem}_p{page_num}.jpg"
        pix.save(str(out_path))
        out_paths.append(out_path)
    doc.close()
    return out_paths


class PDFRenderer:
    """Renders Treasury Bulletin PDF pages to JPEG images via PyMuPDF.
    Used by the agent's MCP server; prefer render_pdf_pages() in notebooks.
    """

    def __init__(self, pdf_dir: Path = PDF_DIR):
        self._dir = pdf_dir

    def find_in_pdf(self, filename: str, keywords: list[str]) -> str:
        """Search all pages of a PDF for keywords; return matching page numbers and snippets."""
        try:
            pdf_path = _resolve_pdf_path(filename, self._dir)
        except FileNotFoundError as e:
            return str(e)

        doc = fitz.open(str(pdf_path))
        total_pages = len(doc)
        hits = []
        for i in range(total_pages):
            text = doc[i].get_text()
            matched = [kw for kw in keywords if kw.lower() in text.lower()]
            if matched:
                first = matched[0]
                idx = text.lower().find(first.lower())
                start = max(0, idx - 80)
                end = min(len(text), idx + 160)
                snippet = text[start:end].replace("\n", " ").strip()
                hits.append(f"Page {i + 1}: ...{snippet}...")
        doc.close()

        if not hits:
            return f"No matches for {keywords!r} in {filename} ({total_pages}-page PDF)."
        return (
            f"Found {len(hits)} page(s) matching {keywords!r} in {filename} "
            f"(total {total_pages} pages):\n\n"
            + "\n\n".join(hits)
        )

    def render_pages(self, filename: str, pages: list[int]) -> list[dict]:
        """Render pages to JPEG and return their paths as text.

        The agent should follow up with the Read tool on each path to view the image.
        (create_sdk_mcp_server silently drops image content blocks, so we use paths + Read.)
        """
        import traceback as _tb
        _log = TMP_DIR / "render_pages.log"
        def _write(msg):
            with open(_log, "a") as f:
                f.write(msg + "\n")
        _write(f"--- render_pages called: filename={filename!r} pages={pages}")
        try:
            if not pages:
                raise ValueError("At least one page number is required.")
            pdf_path = _resolve_pdf_path(filename, self._dir)
            _write(f"pdf_path={pdf_path}  exists={pdf_path.exists()}")
            out_paths = _render_pdf_pages(pdf_path, pages[:_MAX_PDF_PAGES])
            _write(f"out_paths={out_paths}")
            lines = [f"Rendered {len(out_paths)} page(s). Use the Read tool on each path to view:\n"]
            lines += [f"  {p}" for p in out_paths]
            result = [{"type": "text", "text": "\n".join(lines)}]
            _write(f"returning: {result[0]['text'][:80]!r}")
            return result
        except Exception as e:
            _write(f"EXCEPTION: {e}\n{_tb.format_exc()}")
            raise



def _year_of(filename: str) -> int:
    """Extract year from treasury_bulletin_YYYY_MM.txt."""
    m = re.search(r"_(\d{4})_", filename)
    return int(m.group(1)) if m else 0


_MAX_FETCH_BYTES = 80_000

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/16.0 Safari/605.1.15"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "DNT": "1",
}


def fetch_url(url: str, timeout: int = 20, referer: str | None = None) -> str:
    """Fetch a URL using browser-like headers to bypass simple bot-blocks (e.g. 403)."""
    headers = dict(_BROWSER_HEADERS)
    if referer:
        headers["Referer"] = referer
    try:
        resp = _requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        resp.raise_for_status()
        text = resp.text
        if len(text) > _MAX_FETCH_BYTES:
            text = text[:_MAX_FETCH_BYTES] + "\n[content truncated]"
        return text
    except _requests.HTTPError as e:
        return f"HTTP error {e.response.status_code}: {e}"
    except _requests.RequestException as e:
        return f"Request failed: {e}"
