# Corpus Sizing Analysis for 1M-Context Single-Extraction (Campaign 3, Priority 1)

Date: 2026-06-01
Corpus: `/root/src/databricks-grounded-reasoning-cup/treasury_bulletins_parsed/transformed/*.txt` (697 files)
Raw per-file sizes: `output/campaign3/_corpus_sizes.json`
Token estimate convention: **tokens = chars / 3.6** (number-dense tables; per the campaign brief).

---

## 1. Size distribution (all 697 files)

| Statistic | Chars | Est. tokens (/3.6) |
|---|---:|---:|
| min (1939_01) | 150,312 | 41,753 |
| p10 | 321,804 | 89,390 |
| p25 | 390,162 | 108,378 |
| **median** | **493,288** | **137,024** |
| p75 | 694,778 | 192,994 |
| **p90** | **858,422** | **238,451** |
| p95 | 921,409 | 255,947 |
| p99 | 1,192,752 | 331,320 |
| **max (1977_03)** | **1,300,751** | **361,320** |
| mean | 549,731 | 152,703 |
| **total corpus** | **383,162,413** | **~106.4M** |

- **Files over 400KB: 498 of 697 (71%)**
- Files over 500KB: 334 (48%); over 1MB: 15 (2%)

### By decade (this matters a lot for batching)

| Decade | Count | Median chars | Median est. tokens | Max chars |
|---|---:|---:|---:|---:|
| 1930s | 12 | 203,320 | 56,478 | 225,099 |
| 1940s | 119 | 381,383 | 105,940 | 783,154 |
| 1950s | 120 | 401,114 | 111,421 | 777,475 |
| 1960s | 120 | 661,299 | 183,694 | 961,989 |
| **1970s** | 120 | **803,991** | **223,331** | **1,300,751** |
| 1980s | 63 | 708,818 | 196,894 | 1,272,323 |
| 1990s | 40 | 468,081 | 130,022 | 550,403 |
| 2000s | 40 | 468,647 | 130,180 | 553,824 |
| 2010s | 40 | 370,127 | 102,813 | 557,613 |
| 2020s | 23 | 269,356 | 74,821 | 410,845 |

Key shape: the corpus is bimodal in publication cadence and size. Monthly editions 1939-1989
(big, peaking at 800KB median in the 1970s), quarterly editions 1990-2025 (4/year, 270-470KB).
The 10 largest files are all 1974-1982 (1.08-1.30MB each).

---

## 2. Format of the transformed text

Representative files inspected:
- Small/old: `treasury_bulletin_1955_06.txt` (324KB, monthly era)
- Largest: `treasury_bulletin_1977_03.txt` (1.30MB, peak-size era)
- Modern: `treasury_bulletin_2007_09.txt` (433KB, quarterly era), plus spot checks of 1996_03, 2014_03, 1968_08, 2024_*

### Tables (45-84% of all characters)

Tables are **GitHub-style Markdown pipe tables**, one row per line:

```
| Fiscal year or month > Fiscal year or month | Total on-budget and off-budget results > Total receipts (1) | ... |
| --- | --- | --- |
| 2002 | 1853051 | 1337730 | 515321 | 2007772 | ... |
| Feb | r 120,312 | r 69,732 | 50580 | r 240,305 | ... |
```

Format facts that matter for extraction and citations design:

1. **Multi-level column headers are flattened with `" > "`** — e.g.
   `Income and profits taxes > Corporation 2/`. The header row can be extremely long
   (the 1955 FFO summary header row is ~700 chars).
2. **Values are plain numbers WITHOUT thousands separators** in the vast majority of cells
   (`1853051`, `12555.0`). Exceptions: *revised* figures keep the OCR'd comma form
   (`r 120,312`) — only 16 of 2,903 table rows in 2007_09 contain comma-separated numbers.
3. **Pandas parsing artifacts**: empty cells are the literal string `nan`; many numeric
   columns carry a spurious `.0` suffix (`12555.0`); some header cells are
   `Unnamed: 4_level_1`. Footnote markers ride inside cells as `1/`, `2/`, `(Est.)`, `r`.
4. Values are NOT space-aligned and NOT comma-separated-as-CSV; the pipe is the only
   delimiter.
5. **Table headings are stable, greppable anchors**:
   `TABLE FFO-1.—Summary of Fiscal Operations` (modern, em-dash) /
   `TABLE FFO-1.--Summary of Fiscal Operations` (1990s, double hyphen).
   Table IDs (FFO-1, FD-1, OFS-2, MY-1, PDO-2, CM-I-2, ...) persist across editions
   from ~1976 to 2025. Multi-page tables repeat the heading with a `, con.` suffix.
6. **Each edition has a Table of Contents** mapping table IDs to printed page numbers.
7. Prose sections exist too: "Profile of the Economy" analysis text, and per-section
   introductions ("Table FD-1 summarizes the Federal debt by listing ...").

### Page markers

**There are NO explicit structural page markers** (no `<page>`, no `=== Page N ===`).
However, **printed page artifacts ARE preserved in the text flow**:

- **Running headers**: each printed page contributed a standalone line with the issue date
  ("September 2007", "March 1977") and/or "Treasury Bulletin". In the monthly era
  (1939-1989) these alternate recto/verso ("June 1955" on one side, "Treasury Bulletin"
  on the other). In 2000s+ era every page has the "Month Year" line. The 1996-1998 files
  lack running date headers entirely (FMS-era layout) but keep page numbers.
- **Printed page numbers**: standalone lines containing just the page number, in sequence.
  - 1955_06: clean sequence `A-1, 1, 2, ..., 59`
  - 1996_03: clean sequence `3..143` (2 gaps)
  - 2007_09: sequence `3..109` with one OCR error (`700` where `100` should be) and
    a few gaps (chart/divider pages)
  - 2014_03: sequence `3..114` with gaps at section dividers
  - **1968_08 (chart-heavy 1960s-80s era): standalone numbers are contaminated by chart
    axis labels** (`125 100 75 50 25 0 ...`). Page mapping must rely on running headers +
    longest-increasing-subsequence filtering, not raw standalone numbers.

### Implication for citations chunking

The Anthropic citations feature chunks `plain_text` documents **by sentence, server-side**.
Markdown table rows do not end with sentence punctuation, so sentence chunking over these
files is unpredictable: a 50-row table may collapse into one giant chunk (bad citation
granularity — a citation would point at the whole table) or split mid-row at decimal points.

**Recommendation**: do NOT feed whole bulletins as `plain_text` documents. Use
**`custom` content documents** with one content block per table row (or per page), so a
citation maps deterministically to a row/page. The pipe-table format makes this trivial to
construct: split on lines starting with `|`, prefix each block with
`[<edition> p.<printed page> <TABLE-ID>]`. This also solves the PDF-page mapping problem
(section 5) by construction.

---

## 3. Verifying the "1M context fits ~3-4 full bulletins" claim

Budget: 900K tokens for documents (100K reserved for system prompt + question + response).

| Bulletin size class | Est. tokens | How many fit in 900K |
|---|---:|---:|
| Median (493,288 chars) | 137,024 | **6.57 → 6 whole bulletins** |
| p90 (858,422 chars) | 238,451 | 3.77 → 3 whole bulletins |
| Largest, 1977_03 (1,300,751 chars) | 361,320 | **2.49 → 2 whole bulletins** |
| Modern quarterly avg 1996-2014 (461,365 chars) | 128,157 | 7.02 → 7 whole bulletins |

**Verdict: the brief's "3-4 bulletins" claim is correct only for the large 1960s-1980s
editions (p90-class).** For the median bulletin it is conservative — **6 fit**; for the
modern quarterly era (where most long-series questions live) **7 fit**. For the worst-case
1970s monthlies only **2** fit. Plan capacity using the era of the target editions, not a
single global number.

---

## 4. Long-series questions: batching strategy

Reference workload: a quarterly series 1996-2014 = **76 editions** (4/year × 19 years;
the brief's "~70 editions" estimate is right).

### Option A — whole bulletins (does NOT fit)

- 76 editions total **35,063,770 chars = 9,739,936 tokens**
- At ~7 modern bulletins per 900K context → **11 sequential/parallel batches**
- Cost: ~9.7M input tokens per question; high; and answer assembly spans 11 calls.

### Option B — per-table section extraction (fits in ONE context)

Measured table-section sizes across all 76 editions of 1996-2014 (from `^TABLE <ID>.`
heading to the next `^TABLE` heading, summing `"., con."` continuation pages):

| Table | Found in N/76 editions | Median chars | Median est. tokens | Max chars |
|---|---:|---:|---:|---:|
| FFO-1 (Summary of Fiscal Operations) | 71 | 6,118 | 1,699 | 35,609 |
| FD-1 (Summary of Federal Debt) | 69 | 4,743 | 1,318 | 4,937 |
| OFS-2 (Estimated Ownership) | 75 | 9,145 | 2,540 | 12,564 |
| MY-1 (Market Bid Yields) | 55 | 3,810 | 1,058 | 10,636 |
| FD-5 (Maturity Distribution) | 73 | 2,179 | 605 | 4,735 |

- Typical single-table section: **~4,700 chars ≈ 1,300 tokens**
- **76 editions × 1 table section ≈ 360K chars ≈ 100K tokens → fits in ONE 1M context
  with 9x headroom** (could even do this with a 200K-context model)
- Reduction factor vs whole bulletins: **~97x**

### Option C — per-page window extraction (also fits in ONE context)

Modern-era page ≈ 4,105 chars ≈ 1,140 tokens (median; p90 = 1,185).
(1970s pages are denser: ~5,300 chars ≈ 1,480 tokens.)

| Pages per edition | Total for 76 editions | Est. tokens |
|---|---:|---:|
| 2 | 623,960 chars | 173,322 |
| 3 | 935,940 chars | 259,983 |
| 4 | 1,247,920 chars | 346,644 |

Even the fattest variant (4 pages/edition) is **~347K tokens — fits in one 1M context**.

### Recommended strategy (two-stage table-targeted extraction)

1. **Locate** (cheap, deterministic, no LLM): for each edition in the series range, grep
   for the target table anchor `^TABLE <ID>\.` (handle both `.—` and `.--` separators) and
   slice to the next `^TABLE` heading, including `, con.` continuations. Fall back per
   edition (in order) to: (a) TOC page-number lookup → page-window slice; (b) ±2-page
   window around any line matching the table title text; (c) whole edition.
   Coverage measured: anchor regex alone hits 72-99% of editions depending on table
   (OCR/title drift); the fallbacks close the rest.
2. **Extract** (one LLM call): build ONE request with all 76 table sections as `custom`
   content document blocks (one block per table row, page-stamped titles), citations
   enabled, and ask for the full series in one structured answer with a citation per value.
   Budget: ~100-350K input tokens — fits comfortably; leaves room to also include each
   edition's section introduction prose for vintage/convention disambiguation.
3. **Batching only as a fallback**: if a question genuinely needs whole bulletins (table ID
   unknown, or pre-1976 editions where table IDs don't exist), batch by era:
   - modern quarterly (1990+): 7 editions per call → 76 editions = 11 calls
   - 1960s-80s monthlies: 3-4 editions per call
   - pre-1960: 6-8 editions per call
   Prefer chronological batches with one-edition overlap so series continuity (revisions,
   fiscal-year breaks) is visible to the extractor.

The headline design conclusion: **the 1M context is not the bottleneck — locating the
right 1-4 pages per edition is.** With table-anchored location, an entire 19-year quarterly
series fits in a single citations-grounded extraction call at ~1/10 of the context budget.

---

## 5. Page numbers and citation→PDF-page mapping

**Yes, printed page numbers are preserved**, but as in-flow text, not markup:

- Every era keeps standalone printed page-number lines; 1990s+ also keeps a per-page
  running date header.
- Mapping recipe: scan for standalone integers (and `A-N` style for 1950s front sections),
  keep the longest near-monotone increasing subsequence (this filters out chart axis labels,
  the dominant noise source in 1960s-80s editions), and treat each as the start of a new
  printed page. OCR errors are rare (1 in ~100 pages observed: `700` for `100`) and are
  caught by the monotonicity filter.
- Caveat: the printed page number is the *bulletin's* page numbering, which differs from
  PDF physical page index by a constant offset (cover/TOC pages, e.g. printed p.3 = PDF
  p.~7 in 2007_09). The agent's existing `agent/tmp/officeqa_treasury_bulletin_*_p<N>.jpg`
  artifacts use printed page numbers, so consistency with the existing pipeline is preserved
  if we cite printed pages.
- If documents are fed as `custom` content blocks (recommended above), embed
  `[edition | printed page | table ID]` in each block's text; then citations come back
  carrying the page identity for free, and no post-hoc mapping is needed.

---

## 6. Summary of numbers used elsewhere

- n_files = 697; min/median/p90/max chars = 150,312 / 493,288 / 858,422 / 1,300,751
- Files > 400KB: 498
- Est. tokens (chars/3.6): median 137,024; p90 238,451; max 361,320
- Median bulletins per 900K-token budget: 6 (6.57)
- Largest bulletins per 900K-token budget: 2 (2.49)
- 76-edition quarterly series 1996-2014: 9.74M tokens whole-bulletin (11 batches of ~7) vs
  ~100K tokens table-section extraction (1 call) vs ~260K tokens 3-page-window (1 call)
- Character composition (sanity check on the /3.6 ratio): 16-23% digits, 5-11% pipes,
  19-26% whitespace; 45-84% of chars sit inside markdown table rows.
