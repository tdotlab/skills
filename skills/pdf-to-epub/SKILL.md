---
name: pdf-to-epub
description: Use when converting a PDF (novel, essay, monograph, narrative nonfiction, scientific paper, technical report, or textbook) into a Kindle-ready or KOReader-ready EPUB 3 file, turning a paper or book into an ebook, or rebuilding a messy EPUB from a source PDF where monochrome dark-mode-safe text, clean metadata, hierarchical TOC, code-only covers, and verified text integrity matter.
---
# PDF to EPUB (`pdf-to-epub`)

Convert source PDFs into publication-grade EPUB 3 ebooks (with EPUB 2 NCX fallback) tuned for both Send to Kindle and KOReader using the bundled Python toolkit (`scripts/inspect_pdf.py`, `scripts/generate_cover.py`, `scripts/build_epub.py`, `scripts/audit_epub.py`) and shared monochrome stylesheet (`assets/ebook.css`).

## Core Invariants

1. **Zero colored or white text, Dark Mode safe**: Never leave blue links, colored headings, or white text. Keep `body` foreground and background unset; force `color: inherit` on links, headings, tables, captions, and spans; allow neutral dark grey (up to `#555555`) only where needed.
2. **Code-only covers when missing**: Use page 1 only when it is a genuine book cover. Otherwise generate a `1600x2560` PNG cover with `python3 scripts/generate_cover.py`. Never call an image generation model, and never use a paper's title/abstract page as a cover.
3. **Full-text read-through at or below 100,000 words**: Every document with `<= 100,000` words gets BOTH a programmatic raw-PDF token diff AND a complete, chunk-by-chunk full-text read-through to catch extraction and OCR typos without rewriting the author's prose. Time pressure does not waive this gate.
4. **Use the bundled scripts**: Always invoke the bundled scripts via `python3 scripts/<name>.py` instead of rewriting EPUB packaging, CSS, cover rendering, or validation boilerplate from scratch.

## Workflow

### Step 1: Inspect and Classify the Source PDF

Run the bundled inspector and render page 1 for visual verification:

```bash
python3 scripts/inspect_pdf.py input.pdf --render-p1 /tmp/p1.png
```

Check the JSON output before extracting anything:

- If `has_text_layer` is `false`, stop and inform the user that the PDF is scanned/image-only (or apply OCR only if supported and explicitly verified during the audit).
- Note `audit_mode` (`full_readthrough` when `word_count <= 100000`, `structural_and_diff` when `> 100000`), `layout` (`single_column`, `multi_column`, or `mixed`), `bookmarks`, and `cover_candidate`.
- Classify the document into one of three `doc_type` values:
  - `novel`: Single-column narrative prose, essays, or monographs. Indented body paragraphs, zero vertical gap between standard paragraphs, centered scene breaks (`* * *`), clean chapter openers.
  - `paper`: Scientific paper or technical report (often multi-column). Block paragraphs, ruled abstract block, numbered sections, hanging-indent references, figures, tables, equations.
  - `textbook`: Reference or instructional book. Deep heading hierarchy (`h1`-`h4`), monochrome left-border callouts (`.callout`) and exercises (`.exercise`), figures, tables, footnotes.

### Step 2: Extract, Reflow, and Clean Text

Write a focused extraction script tailored to the source PDF's layout that outputs a `build_manifest.json` for `scripts/build_epub.py`:

- **Multi-column reading order**: When `layout` is `multi_column` or `mixed`, split full-width headers/abstracts from left and right columns using word/block x-coordinates (`pdfplumber` or `fitz`) and read left column top-to-bottom before right column.
- **Strip recurring artifacts**: Detect and remove repeated running headers, running footers, standalone page numbers, journal mastheads, and watermarks by comparing top and bottom y-coordinate bands across pages. Record any stripped header/footer regexes so you can pass them via `--ignore-pattern` during auditing.
- **Reflow and normalize**: Rejoin soft line wraps into true paragraphs, de-hyphenate split words across line endings while preserving genuine compound hyphens, and repair broken ligatures (`fi`, `fl`, `ff`, `ffi`, `ffl`), soft hyphens (`\u00ad`), detached diacritics, encoding glitches, and stray control characters.
- **Complex elements**:
  - Simple tables: convert to semantic HTML `<table>` markup.
  - Wide tables and dense display equations: crop and render from the PDF as crisp high-DPI monochrome PNGs on an opaque `#FFFFFF` background (never transparent black ink, which disappears in Dark Mode) and embed with `<figure>` and `<figcaption>`.
  - Embedded figures: extract clean figure images, register them in the manifest `images` list (packaged into `OEBPS/images/`), and pair each with `<figure>` and `<figcaption>`.
  - Inline math: clean Unicode plus `<sup>`, `<sub>`, and `<em>` (avoid MathML, which renders inconsistently across Kindle and KOReader).
  - Footnotes and endnotes: wire bidirectionally using `epub:type="noteref"` and `epub:type="footnote"` so pop-up footnotes work on Kindle and KOReader.
- **Track `source_pages`**: Record `"source_pages": [start_page, end_page]` on every chapter in `build_manifest.json` so `audit_epub.py` can verify per-chapter word-count coverage against the raw PDF.

### Step 3: Populate Metadata and Prepare the Cover

Clean all metadata before writing `build_manifest.json`:

- Populate `title`, `creators` (with `name` and `file_as` when applicable), `language` (BCP-47, e.g. `en`), `identifier` (ISBN, DOI, or `urn:uuid:...`), `date`, `publisher` (or journal/venue), and `description` (blurb or abstract). Never leave raw filenames such as `paper_final_v2.pdf` as `title`.
- Populate hierarchical `toc_entries` (`id`, `title`, `level`) matching exact `id="..."` attributes in each chapter's `xhtml_body`.

Prepare the cover image:

- Inspect `/tmp/p1.png`. If page 1 is a genuine book cover (jacket artwork or dedicated cover page), crop/save it cleanly at ~1600px wide (JPEG or PNG) and omit page 1 from the text chapters.
- If page 1 is NOT a genuine cover (for example, an academic paper's title/abstract page or a bare text page), generate a restrained editorial cover purely from code:

```bash
python3 scripts/generate_cover.py \
  --title "Exact Clean Title" \
  --author "Author Name" \
  --subtitle "Optional Subtitle" \
  --eyebrow "OPTIONAL VENUE OR SERIES" \
  --style paper \
  --theme light \
  --output /tmp/cover.png
```

Never invoke an image generation model for a cover.

### Step 4: Build the EPUB

Assemble the EPUB using the bundled deterministic builder (which strips inline `color:` declarations, `<style>` color rules, and `<font>` tags, embeds `assets/ebook.css`, writes EPUB 3 `nav.xhtml` plus EPUB 2 `toc.ncx`, and stores `mimetype` uncompressed at ZIP entry 0):

```bash
python3 scripts/build_epub.py \
  --manifest /tmp/build_manifest.json \
  --output /tmp/output.epub
```

### Step 5: Audit, Full-Text Read-Through, and Rebuild Until Clean

Run the bundled auditor against the **raw source PDF** (never only against your own cleaned text, which hides dropped paragraphs):

```bash
python3 scripts/audit_epub.py \
  --epub /tmp/output.epub \
  --pdf input.pdf \
  --manifest /tmp/build_manifest.json \
  --chunks-dir /tmp/audit_chunks \
  --threshold 100000
```

Add `--ignore-pattern "<regex>"` (repeatable) for intentionally stripped running headers or footers.

Act on the JSON report:

1. **Fix every hard failure (non-zero exit)**: ZIP/`mimetype` errors, malformed XML, broken manifest/spine/TOC/fragment links, missing images, forbidden chromatic or white/light text colors, empty chapters, or catastrophic (>15%) word-count loss.
2. **Resolve warnings**: Inspect `diff.sample_diffs`, `per_chapter_coverage`, and `defects` (`ligatures`, `replacement_chars`, `stray_hyphens`, `standalone_page_numbers`).
3. **If `audit_mode == "full_readthrough"` (`<= 100,000` words)**: Read EVERY exported file in `/tmp/audit_chunks/chunk_*.txt` from start to finish. Fix every genuine extraction or OCR typo (split words, `rn`/`m` or `l`/`I` misreads, dropped punctuation, stray header fragments, mangled symbols) in `build_manifest.json` **without** rewriting, polishing, or paraphrasing the author's wording.
4. **If `audit_mode == "structural_and_diff"` (`> 100,000` words)**: Verify every chapter's `per_chapter_coverage` delta, clear all automated `defects` hits, and spot-check chapter openings, endings, footnotes, and tables.
5. **Rebuild and re-audit**: After any fix, re-run `scripts/build_epub.py` and `scripts/audit_epub.py` until `passed` is `true` and all genuine defects are resolved.

### Step 6: Deliver

Provide the finished `.epub` file along with a brief build report:

- Document type (`novel`, `paper`, or `textbook`) and layout notes
- Metadata populated and TOC depth
- Cover source (extracted from page 1 vs. code-generated via `scripts/generate_cover.py`)
- Audit mode (`full_readthrough` vs. `structural_and_diff`), source vs. EPUB word count, chunks read, and defects fixed

## Quick Reference

| Script / Asset | Purpose |
| :--- | :--- |
| `assets/ebook.css` | Shared monochrome, Dark-Mode-safe Kindle + KOReader stylesheet |
| `scripts/inspect_pdf.py` | Profiles word count, text layer, columns, bookmarks, and page-1 cover candidate |
| `scripts/generate_cover.py` | Code-only `1600x2560` Pillow editorial cover (`novel`, `paper`, `textbook`) |
| `scripts/build_epub.py` | Deterministic EPUB 3 + NCX packager, inline color stripper, uncompressed `mimetype` |
| `scripts/audit_epub.py` | ZIP/XML/link/color validator, raw-PDF token diff, defect scanner, chunk exporter |

## Rationalizations and Red Flags

| Rationalization | Reality |
| :--- | :--- |
| "User is in a hurry, so spot-check instead of reading all chunks under 100k words." | Documents at or below 100,000 words require BOTH the raw-PDF token diff and reading every exported chunk. Spot-checking misses OCR and reflow typos. |
| "Omit `color` on `a` tags so the reader handles links." | Omitting `color: inherit` on `a`, `a:link`, `a:visited` lets readers render blue links. Always rely on `assets/ebook.css` and verify with `audit_epub.py`. |
| "Hardcode `color: #000000` on `body` to guarantee black text." | Hardcoded `#000000` on `body` can break Dark Mode inversion on KOReader and Kindle. Keep `body` foreground/background unset and use `color: inherit` on links/headings. |
| "Page 1 of this scientific paper looks fine as a cover PNG." | A dense two-column title/abstract page is unreadable as a thumbnail. Generate a clean typographic cover with `scripts/generate_cover.py`. |
| "An image model will make a nicer cover faster." | Never call an image generation model for covers. Always use `scripts/generate_cover.py`. |
| "Diff against my cleaned extracted text so headers do not show up." | Diffing against your own cleaned text is circular and hides silently dropped paragraphs. Always pass `--pdf` to `audit_epub.py` and use `--ignore-pattern` for stripped headers. |
| "Skip footnote pop-up links to save time." | Wire footnotes with `epub:type="noteref"` and `epub:type="footnote"` so Kindle and KOReader pop-up footnotes work cleanly. |
