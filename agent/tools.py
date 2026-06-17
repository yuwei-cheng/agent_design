"""
Tool implementations and schemas for the OfficeQA agent.

DocumentStore reads the parsed Combined Statement of Receipts and Expenditures
JSON files from the treasury_receipts_parsed_JSONs/ directory.

Each file is a parsed-PDF document of the form
    {"document": {"elements": [...], "pages": ...}, "metadata": ..., "error_status": ...}
where every element has a `type` (table, title, section_header, text,
page_header/footer, page_number, figure) and `content` (tables are HTML). On first
access DocumentStore flattens a document into line-oriented plain text and caches it,
so the keyword/char-offset search & read API works unchanged: tables become
pipe-delimited rows ("cell | cell | cell"), one row per line; titles/section headers
are prefixed with #/##; page breaks are marked "[page N]".

Filename schemes (one fiscal year each unless noted):
  combined_statement__historical__cs-<FY>.json          FY 1872-1994 (one file/FY)
  combined_statement__transition__annrpt<YY>.json / ..  FY 1995-2000 (irregular naming)
  combined_statement__modern__<FY>__<section>.json      FY 2001-2024 (~44 sections/FY)
  govinfo_receipts__<FY>__<docid>.json                  FY 1793-1893 (sparse, has gaps)
"""

import bisect
import datetime
import html as _html
import io
import json
import os
import re
import subprocess
import traceback
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import fitz  # PyMuPDF — renders PDFs in-process, no external binary needed
import requests as _requests

DATA_DIR = Path(__file__).parents[2] / "treasury_receipts_parsed_JSONs"

PDF_DIR = Path(__file__).parents[2] / "treasury_receipts_pdfs"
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


# Printed REPL output cap. 20K chars is the cost-conscious compromise — with
# PTC bindings the printed output is the only
# doc-derived text entering orchestrator context, so it must fit a full
# extracted table.
_MAX_REPL_OUTPUT = 20000

# Substrings that indicate bulk filesystem scanning — blocked in the REPL.
_REPL_BLOCKED = ("glob", "os.listdir", "os.walk", "os.scandir", "subprocess")


class PythonREPL:

    """Persistent, stateful Python execution environment for numerical work.

    When constructed with a DocumentStore (and optionally a PDFRenderer), the
    document tools are bound directly into the REPL globals as plain Python
    functions (PTC port: code-mediated extraction). Values are then extracted
    from document text by CODE — never re-typed by the model from prose.
    """

    def __init__(
        self,
        doc_store: "DocumentStore | None" = None,
        pdf_renderer: "PDFRenderer | None" = None,
    ):
        self._globals: dict = {}
        # Pre-import common scientific libraries so the agent doesn't have to.
        exec("import math, statistics, re, json", self._globals)  # noqa: S102
        for stmt in (
            "import numpy as np",
            "import pandas as pd",
            "from scipy import stats",
        ):
            try:
                exec(stmt, self._globals)  # noqa: S102
            except ImportError:
                pass

        # --- PTC binding: document tools as plain Python functions ---
        self.has_doc_bindings = doc_store is not None
        if doc_store is not None:
            self._globals["list_documents"] = doc_store.list_files
            self._globals["search_document"] = doc_store.search
            self._globals["read_document"] = doc_store.read
            # Raw text accessor so code can parse whole tables without printing them.
            self._globals["get_document_text"] = doc_store.get_text
            # Structured accessor: returns the parsed element dicts (tables as HTML)
            # for code that wants table structure rather than the flattened text.
            self._globals["get_document_elements"] = doc_store.get_elements
        if pdf_renderer is not None:
            self._globals["find_pdf_page"] = pdf_renderer.find_in_pdf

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


def _page_of(element: dict) -> int | None:
    """Best-effort page index from an element's bbox (a Python-repr string)."""
    bbox = element.get("bbox")
    if not bbox:
        return None
    m = re.search(r"page_id'?\s*:\s*(\d+)", str(bbox))
    return int(m.group(1)) if m else None


def _clean_cell(cell_html: str) -> str:
    """Strip inner tags and unescape entities from one table cell's HTML."""
    cell = re.sub(r"<[^>]+>", " ", cell_html)
    cell = _html.unescape(cell)
    return re.sub(r"\s+", " ", cell).strip()


def _html_table_to_text(table_html: str) -> str:
    """Render a parsed <table>…</table> into pipe-delimited text rows (one per line)."""
    rows: list[str] = []
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table_html, re.S | re.I):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S | re.I)
        rows.append(" | ".join(_clean_cell(c) for c in cells))
    if not rows:  # not the expected HTML — fall back to a plain tag strip
        return _clean_cell(table_html)
    return "\n".join(rows)


def _flatten_document(raw_json: str) -> str:
    """Flatten a parsed-PDF document JSON into line-oriented searchable text.

    Element order is preserved. A "[page N]" marker is emitted when the page changes;
    tables are wrapped in [TABLE]…[/TABLE] with one pipe-delimited row per line;
    titles/section headers are prefixed with #/## so they stay greppable. If the file
    is not the expected JSON shape it is returned unchanged.
    """
    try:
        data = json.loads(raw_json)
    except (json.JSONDecodeError, ValueError):
        return raw_json

    elements = ((data.get("document") or {}).get("elements")) or []
    out: list[str] = []
    cur_page = None
    for el in elements:
        if not isinstance(el, dict):
            continue
        etype = el.get("type", "")
        content = (el.get("content") or "").strip()
        page = _page_of(el)
        if page is not None and page != cur_page:
            out.append(f"[page {page}]")
            cur_page = page
        if etype == "table":
            out.append(f"[TABLE]\n{_html_table_to_text(content)}\n[/TABLE]")
        elif etype == "title":
            if content:
                out.append(f"# {content}")
        elif etype == "section_header":
            if content:
                out.append(f"## {content}")
        elif etype == "figure":
            cap = content or (el.get("description") or "").strip()
            if cap:
                out.append(f"[FIGURE] {cap}")
        else:  # text, page_header, page_footer, page_number, and anything else
            if content:
                out.append(content)
    text = "\n".join(out).strip()
    return text + "\n" if text else ""


class DocumentStore:
    """Reader for parsed Combined Statement / receipts JSON documents.

    Each document is flattened to line-oriented text on first access (tables become
    pipe-delimited rows) and cached, so search() / read() / get_text() operate on the
    text consistently across the parsed JSON corpus.
    """

    def __init__(self, doc_dir: Path = DATA_DIR):
        self._dir = doc_dir
        self._cache: dict[str, str] = {}
        # Sorted list of all available filenames, built once
        self._all_files: list[str] = sorted(
            p.name for p in self._dir.glob("*.json")
        )

    def _resolve_filename(self, filename: str) -> str:
        if filename not in self._all_files:
            lower_matches = [f for f in self._all_files if f.lower() == filename.lower()]
            if lower_matches:
                filename = lower_matches[0]
        return filename

    def _load(self, filename: str) -> str:
        filename = self._resolve_filename(filename)
        if filename not in self._cache:
            path = self._dir / filename
            if not path.exists():
                raise FileNotFoundError(
                    f"'{filename}' not found in {self._dir}."
                )
            raw = path.read_text(encoding="utf-8", errors="replace")
            self._cache[filename] = _flatten_document(raw)
        return self._cache[filename]

    def get_elements(self, filename: str) -> list[dict]:
        """Return the document's raw parsed elements (structured REPL accessor).

        Use when code needs tables as structure rather than flattened text — e.g.
        iterate elements, keep those with type == 'table', and parse their HTML
        `content` cells directly. Not cached; reads the file each call.
        """
        filename = self._resolve_filename(filename)
        path = self._dir / filename
        if not path.exists():
            raise FileNotFoundError(f"'{filename}' not found in {self._dir}.")
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        return ((data.get("document") or {}).get("elements")) or []

    def get_text(self, filename: str) -> str:
        """Return the complete flattened text of a document (REPL-bound accessor).

        Intended to be called from python_repl code so tables can be parsed
        programmatically without the text ever entering the model's context.
        """
        return self._load(filename)

    def list_files(self, year_start: int | None = None, year_end: int | None = None) -> str:
        """Return available document filenames, optionally filtered by fiscal year.

        Year filtering is by the fiscal year parsed from the filename; for the
        irregular transition-era appendix files the parsed year is approximate.
        """
        files = self._all_files
        if year_start is not None:
            files = [f for f in files if _year_of(f) >= year_start]
        if year_end is not None:
            files = [f for f in files if _year_of(f) <= year_end]
        if not files:
            return "No documents found for the specified year range."
        lines = [f"  {f}" for f in files]
        return (
            f"{len(files)} document(s) available"
            + (f" ({year_start}–{year_end})" if year_start or year_end else "")
            + ":\n"
            + "\n".join(lines)
        )

    def search(
        self,
        filename: str,
        keywords: list[str],
        context_lines: int = _CONTEXT_LINES,
        max_windows: int = _MAX_WINDOWS,
    ) -> str:
        """Return snippets around every keyword match, merged when overlapping.

        context_lines / max_windows let REPL code request wider windows
        (e.g. context_lines=40) when reading a table that spans many lines.
        """
        try:
            text = self._load(filename)
        except FileNotFoundError as e:
            return str(e)

        # Robustness for REPL callers: accept a bare string keyword.
        if isinstance(keywords, str):
            keywords = [keywords]
        keywords = [str(kw).strip() for kw in keywords if str(kw).strip()]
        if not keywords:
            return "No keywords provided for search_document."
        context_lines = max(0, int(context_lines))
        max_windows = max(1, int(max_windows))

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
            start_line = max(0, line_idx - context_lines)
            end_line = min(len(line_starts) - 1, line_idx + context_lines)
            s = line_starts[start_line]
            e = line_starts[end_line + 1] if end_line + 1 < len(line_starts) else total
            if windows and s <= windows[-1][1]:
                windows[-1] = (windows[-1][0], e)
            else:
                windows.append((s, e))

        snippets = []
        for s, e in windows[:max_windows]:
            snippets.append(
                f"[{filename} | chars {s:,}–{e:,} of {total:,}]\n{text[s:e]}"
            )

        result = "\n\n---\n\n".join(snippets)
        if len(windows) > max_windows:
            # Report omitted windows' char positions so callers (REPL code) can
            # jump straight to them with read_document(match_pos=...) instead of
            # re-searching blind.
            omitted = windows[max_windows:]
            positions = ", ".join(str(s) for s, _ in omitted[:50])
            ellipsis = ", ..." if len(omitted) > 50 else ""
            result += (
                f"\n\n[{len(omitted)} more match region(s) omitted at char position(s): "
                f"{positions}{ellipsis}. Use read_document(filename, match_pos=<position>) "
                f"or re-search with max_windows={len(windows)} to see them.]"
            )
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


def _atomic_save_pixmap(pix: "fitz.Pixmap", out_path: Path) -> None:
    """Save a pixmap to out_path atomically (temp file + rename).

    Concurrent eval processes (parallel repeat runs, sharded runs) can render the
    same PDF page at the same time; a plain save lets one process read a
    partially-written JPEG. Renders are deterministic, so last-writer-wins is fine —
    the write just has to be atomic.
    """
    tmp_path = out_path.with_suffix(f".{os.getpid()}.tmp")
    pix.save(str(tmp_path), output="jpeg")
    os.replace(tmp_path, out_path)


def _render_pdf_pages(pdf_path: Path, pages: list[int]) -> list[Path]:
    """Render 1-indexed page numbers to JPEG via PyMuPDF and return their paths."""
    doc = fitz.open(str(pdf_path))
    stem = pdf_path.stem
    out_paths = []
    for page_num in pages:
        page = doc[page_num - 1]  # fitz is 0-indexed
        pix = page.get_pixmap(dpi=_PDF_DPI)
        out_path = TMP_DIR / f"officeqa_{stem}_p{page_num}.jpg"
        _atomic_save_pixmap(pix, out_path)
        out_paths.append(out_path)
    doc.close()
    return out_paths


class PDFRenderer:
    """Renders Combined Statement / receipts PDF pages to JPEG images via PyMuPDF.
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

    def crop_region(
        self,
        filename: str,
        page: int,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        dpi: int = 216,
    ) -> Path:
        """Render a cropped region of a PDF page at higher resolution.

        Coordinates are normalised (0.0–1.0) relative to the full page dimensions.
        Renders directly at the requested DPI (no PIL upscaling), so detail is real.
        """
        pdf_path = _resolve_pdf_path(filename, self._dir)
        doc = fitz.open(str(pdf_path))
        pg = doc[page - 1]
        r = pg.rect  # full page rect in PDF points
        clip = fitz.Rect(
            r.x0 + x0 * r.width,
            r.y0 + y0 * r.height,
            r.x0 + x1 * r.width,
            r.y0 + y1 * r.height,
        )
        mat = fitz.Matrix(dpi / 72, dpi / 72)
        pix = pg.get_pixmap(matrix=mat, clip=clip)
        tag = f"{int(x0*100)}_{int(y0*100)}_{int(x1*100)}_{int(y1*100)}"
        out_path = TMP_DIR / f"officeqa_{pdf_path.stem}_p{page}_crop_{tag}.jpg"
        _atomic_save_pixmap(pix, out_path)
        doc.close()
        return out_path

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
    """Best-effort fiscal year from a receipts/Combined-Statement filename.

    Handles every scheme in the corpus:
      historical  cs-<FY> / cs-<FY>-Appendix
      modern      __modern__<FY>__<section>
      transition  CS_<FY>_Appendix (exact); annrpt<YY> / appendix<YY> (2-digit, approx)
      govinfo     govinfo_receipts__<FY>__<docid>
    Returns 0 only if no year can be parsed.
    """
    m = re.search(r"cs[-_](\d{4})", filename, re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"(?:modern__|CS_)(\d{4})", filename)
    if m:
        return int(m.group(1))
    m = re.search(r"govinfo_receipts__(\d{4})", filename)
    if m:
        return int(m.group(1))
    # Transition annrpt/appendix carry a 2-digit year token (approximate for appendix).
    m = re.search(r"(?:annrpt|appendix)(\d{2})", filename)
    if m:
        yy = int(m.group(1))
        return 1900 + yy if yy >= 70 else 2000 + yy
    # Last resort: any plausible 4-digit year in the name.
    m = re.search(r"(1[789]\d\d|20\d\d)", filename)
    return int(m.group(1)) if m else 0


_MAX_FETCH_BYTES = 80_000

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
    "DNT": "1",
}

_PLAIN_HEADERS = {
    "User-Agent": "python-requests/officeqa",
    "Accept": "*/*",
}


def _truncate_fetch_text(text: str) -> str:
    if len(text) > _MAX_FETCH_BYTES:
        return text[:_MAX_FETCH_BYTES] + "\n[content truncated]"
    return text


def _request_text(url: str, headers: dict, timeout: int) -> str:
    resp = _requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
    resp.raise_for_status()
    return _truncate_fetch_text(resp.text)


def fetch_url(url: str, timeout: int = 5, referer: str | None = None) -> str:
    """Fetch a URL using browser-like headers, then plain headers if needed."""
    browser_headers = dict(_BROWSER_HEADERS)
    if referer:
        browser_headers["Referer"] = referer

    errors = []
    for label, headers in (("browser_headers", browser_headers), ("plain_headers", _PLAIN_HEADERS)):
        try:
            text = _request_text(url, headers=headers, timeout=timeout)
            return f"[fetch_url succeeded with {label}]\n{text}"
        except _requests.HTTPError as e:
            errors.append(f"{label}: HTTP error {e.response.status_code}: {e}")
        except _requests.exceptions.Timeout:
            errors.append(f"{label}: TIMEOUT after {timeout}s")
        except _requests.RequestException as e:
            errors.append(f"{label}: Request failed: {e}")

    return (
        "FETCH_FAILED: both browser_headers and plain_headers failed. "
        "Treat this domain as blocked for this question; do NOT retry this URL "
        "or close variants. Move on to a different source.\n"
        + "\n".join(errors)
    )


def write_plan(args: dict, cwd: str, uid: str | None = None) -> str:
    """Write a structured research plan to plans/{uid}_plan.md and return the path."""
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

    plans_dir = Path(__file__).parent / "plans"
    plans_dir.mkdir(parents=True, exist_ok=True)

    plan_filename = f"{uid}_plan.md" if uid else f"plan_{timestamp}.md"
    plan_path = plans_dir / plan_filename

    keywords = args.get("keywords", {})

    def _fmt_list(items):
        return "\n".join(f"- {k}" for k in items) if items else "*(none)*"

    candidates = args.get("candidate_files", args.get("candidate_bulletins", []))
    candidates_str = "\n".join(f"- {b}" for b in candidates) if candidates else "*(none specified)*"
    volume_strategy = args.get("volume_strategy", args.get("bulletin_strategy", ""))

    semantic = args.get("semantic_plan") or {}

    # Fallback: agent sometimes embeds semantic_plan as a raw JSON string inside
    # pitfalls (e.g. "</pitfalls>\n<parameter name="semantic_plan">{...}").
    # Detect and extract it so the section is still rendered correctly.
    if not semantic:
        pitfalls_raw = args.get("pitfalls", "") or ""
        _sp_match = re.search(r'<parameter name=["\']semantic_plan["\']>\s*(\{.*)', pitfalls_raw, re.DOTALL)
        if _sp_match:
            try:
                semantic = json.loads(_sp_match.group(1).split("</parameter>")[0].strip())
                # Strip the embedded tag (and any stray XML closing tags) from pitfalls.
                cleaned = pitfalls_raw[:_sp_match.start()].rstrip()
                cleaned = re.sub(r"</?[a-zA-Z_]+>$", "", cleaned).rstrip()
                args = {**args, "pitfalls": cleaned}
            except (json.JSONDecodeError, ValueError):
                pass

    def _semantic_field(key: str, label: str) -> str:
        val = semantic.get(key, "")
        return f"**{label}**: {val}" if val else f"**{label}**: *(not specified)*"

    semantic_section = ""
    if semantic:
        semantic_section = f"""
## Semantic Calculation Plan

{_semantic_field("source_measure",           "Source measure")}
{_semantic_field("operation",                "Operation")}
{_semantic_field("formula",                  "Formula")}
{_semantic_field("baseline_or_denominator",  "Baseline / denominator")}
{_semantic_field("time_period_interpretation","Time period interpretation")}
{_semantic_field("unit_conversion",          "Unit conversion")}
{_semantic_field("forbidden_interpretations","Forbidden interpretations")}
"""

    content = f"""# Research Plan

**UID**: {uid or "unknown"}
**Timestamp**: {timestamp}

## Data Needed

{args.get("data_needed", "")}

## Task Type

{args.get("task_type", "")}

## Volume Strategy

{volume_strategy}

### Candidate Files

{candidates_str}

## Keywords

### Layer 1 — exact phrases from question
{_fmt_list(keywords.get("layer1", []))}

### Layer 2 — broader sub-phrases
{_fmt_list(keywords.get("layer2", []))}

### Layer 3 — general descriptors (fallback)
{_fmt_list(keywords.get("layer3", []))}
{semantic_section}
## Computation Steps

{args.get("computation_steps", "")}

## Potential Pitfalls

{args.get("pitfalls", "*(none specified)*")}

## External Sources

{args.get("external_sources", "*(none — parsed corpus expected to be sufficient)*")}
"""
    plan_path.write_text(content, encoding="utf-8")
    return str(plan_path), content
