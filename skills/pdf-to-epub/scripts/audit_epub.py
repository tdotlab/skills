#!/usr/bin/env python3
"""Validate EPUB 3 structure, monochrome/Dark-Mode colors, raw-PDF token diff, and export read-through chunks."""

from __future__ import annotations

import argparse
import difflib
import json
import posixpath
import urllib.parse
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

MAX_DARK_GREY_CHANNEL = 0x55  # #555555 (85)

ALLOWED_KEYWORDS = {"inherit", "currentcolor", "black", "initial", "unset"}

# Broken ligature Unicode codepoints (U+FB00..U+FB06) and replacement char
LIGATURE_RE = re.compile(r"[\ufb00-\ufb06]")
REPLACEMENT_RE = re.compile(r"\ufffd")
STRAY_HYPHEN_RE = re.compile(r"\b[^\W\d_]{2,}-\s+[a-zа-яёà-öø-ÿ]{2,}\b", re.UNICODE)
STANDALONE_PAGE_NUM_RE = re.compile(r"(?m)^\s*\d{1,4}\s*$")


def is_allowed_text_color(value: str) -> bool:
    """Allow inherit/currentColor/black and neutral dark greys <= #555555; reject chromatic or light/white."""
    raw = value.strip().lower()
    raw = re.sub(r"\s*!important\s*$", "", raw).strip()
    if raw in ALLOWED_KEYWORDS:
        return True

    # Hex: #rgb or #rrggbb
    hex_m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", raw)
    if hex_m:
        h = hex_m.group(1)
        if len(h) == 3:
            r, g, b = int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16)
        else:
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return r == g == b and r <= MAX_DARK_GREY_CHANNEL

    # rgb(r, g, b) or rgba(r, g, b, a)
    rgb_m = re.fullmatch(
        r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})(?:\s*,\s*[\d.]+)?\s*\)",
        raw,
    )
    if rgb_m:
        r, g, b = int(rgb_m.group(1)), int(rgb_m.group(2)), int(rgb_m.group(3))
        if max(r, g, b) > 255:
            return False
        return r == g == b and r <= MAX_DARK_GREY_CHANNEL

    return False


def _strip_css_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _scan_css_text_colors(css_text: str, filename: str) -> list[str]:
    violations: list[str] = []
    cleaned = _strip_css_comments(css_text)
    # Match property `color: value` without preceding hyphen (excludes border-color, background-color, etc.)
    for match in re.finditer(r"(?<![a-zA-Z0-9_-])color\s*:\s*([^;}\n]+)", cleaned, flags=re.IGNORECASE):
        val = match.group(1).strip()
        if not is_allowed_text_color(val):
            violations.append(f"Forbidden text color in {filename}: color: {val}")
    return violations


def _scan_inline_html_colors(xhtml_text: str, filename: str) -> list[str]:
    violations: list[str] = []
    if re.search(r"<font\b[^>]*\bcolor\s*=", xhtml_text, flags=re.IGNORECASE):
        violations.append(f"Forbidden legacy <font color=...> tag in {filename}")
    for match in re.finditer(r"""\bstyle\s*=\s*(["'])(.*?)\1""", xhtml_text, flags=re.IGNORECASE | re.DOTALL):
        style_val = match.group(2)
        for decl in style_val.split(";"):
            if ":" not in decl:
                continue
            prop, val = decl.split(":", 1)
            if prop.strip().lower() == "color" and not is_allowed_text_color(val):
                violations.append(f"Forbidden inline text color in {filename}: color: {val.strip()}")
    for style_m in re.finditer(r"<style\b[^>]*>(.*?)</style\s*>", xhtml_text, flags=re.IGNORECASE | re.DOTALL):
        violations.extend(_scan_css_text_colors(style_m.group(1), f"{filename} <style>"))
    return violations


def _resolve_epub_path(base_file: str, href: str) -> tuple[str, str]:
    clean_href = href.strip()
    if "#" in clean_href:
        path_part, frag = clean_href.split("#", 1)
    else:
        path_part, frag = clean_href, ""
    path_part = urllib.parse.unquote(path_part)
    frag = urllib.parse.unquote(frag)
    if not path_part:
        return base_file, frag
    base_dir = posixpath.dirname(base_file)
    resolved = posixpath.normpath(posixpath.join(base_dir, path_part))
    return resolved, frag


def _extract_raw_pdf_pages(pdf_path: str) -> list[str]:
    try:
        import pdfplumber

        with pdfplumber.open(pdf_path) as pdf:
            return [(p.extract_text(x_tolerance=1.5) or "") for p in pdf.pages]
    except Exception:
        pass
    try:
        import fitz

        doc = fitz.open(pdf_path)
        try:
            return [(p.get_text("text") or "") for p in doc]
        finally:
            doc.close()
    except Exception:
        pass
    from pypdf import PdfReader

    reader = PdfReader(pdf_path)
    return [(p.extract_text() or "") for p in reader.pages]


def _normalize_tokens(text: str, ignore_patterns: list[str] | None = None) -> list[str]:
    cleaned = text
    for pat in ignore_patterns or []:
        cleaned = re.sub(pat, " ", cleaned, flags=re.MULTILINE)
    return re.findall(r"[^\W_]+(?:'[^\W_]+)?", cleaned.lower(), re.UNICODE)


BLOCK_TAGS = {
    "p", "div", "section", "article", "aside", "header", "footer", "nav",
    "h1", "h2", "h3", "h4", "h5", "h6", "li", "ol", "ul", "dl", "dt", "dd",
    "blockquote", "pre", "figure", "figcaption", "table", "tr", "td", "th",
    "br", "hr",
}


def _extract_visible_text(root: ET.Element) -> str:
    body = None
    for elem in root.iter():
        if elem.tag.endswith("}body") or elem.tag == "body":
            body = elem
            break
    target = body if body is not None else root
    out: list[str] = []

    def _walk(node: ET.Element) -> None:
        tag = node.tag.split("}")[-1].lower() if isinstance(node.tag, str) else ""
        is_block = tag in BLOCK_TAGS
        if is_block:
            out.append("\n")
        if node.text:
            out.append(node.text)
        for child in node:
            _walk(child)
            if child.tail:
                out.append(child.tail)
        if is_block:
            out.append("\n")

    _walk(target)
    raw = "".join(out)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _export_chunks(
    chapter_texts: list[tuple[str, str]],
    chunks_dir: str,
    target_words: int = 4000,
) -> list[str]:
    out_dir = Path(chunks_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    buf: list[str] = []
    buf_words = 0
    chunk_idx = 1

    def _flush() -> None:
        nonlocal chunk_idx, buf, buf_words
        if not buf:
            return
        fname = out_dir / f"chunk_{chunk_idx:03d}.txt"
        fname.write_text("\n\n".join(buf).strip() + "\n", encoding="utf-8")
        written.append(str(fname))
        chunk_idx += 1
        buf = []
        buf_words = 0

    for ch_name, text in chapter_texts:
        paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
        header = f"=== {ch_name} ==="
        if buf_words > 0 and buf_words + len(text.split()) > target_words:
            _flush()
        buf.append(header)
        for para in paragraphs:
            pw = len(para.split())
            if buf_words > 0 and buf_words + pw > target_words:
                _flush()
                buf.append(f"=== {ch_name} (cont.) ===")
            buf.append(para)
            buf_words += pw

    _flush()
    return written


def audit_epub(
    epub_path: str,
    source_text: str | None = None,
    pdf_path: str | None = None,
    manifest_path: str | None = None,
    ignore_patterns: list[str] | None = None,
    threshold: int = 100000,
    chunks_dir: str | None = None,
) -> dict[str, Any]:
    hard_failures: list[str] = []
    warnings: list[str] = []
    epub_file = Path(epub_path)

    if not epub_file.exists():
        return {
            "passed": False,
            "hard_failures": [f"EPUB not found: {epub_path}"],
            "warnings": [],
        }

    try:
        zf = zipfile.ZipFile(epub_file, "r")
    except zipfile.BadZipFile as exc:
        return {
            "passed": False,
            "hard_failures": [f"Invalid ZIP archive: {exc}"],
            "warnings": [],
        }

    chapter_texts: list[tuple[str, str]] = []
    chapter_word_counts: dict[str, int] = {}

    with zf:
        infos = zf.infolist()
        namelist = set(zf.namelist())

        # 1. mimetype checks
        if not infos or infos[0].filename != "mimetype":
            hard_failures.append("ZIP entry 0 must be 'mimetype'")
        else:
            if infos[0].compress_type != zipfile.ZIP_STORED:
                hard_failures.append("'mimetype' entry must be stored uncompressed (ZIP_STORED)")
            raw_mime = zf.read("mimetype")
            if raw_mime != b"application/epub+zip":
                hard_failures.append(f"'mimetype' content must be exact b'application/epub+zip', got {raw_mime!r}")

        # 2. Parse XML/XHTML and collect element IDs
        parsed_xml: dict[str, ET.Element] = {}
        ids_by_file: dict[str, set[str]] = {}
        for name in sorted(namelist):
            if name.endswith((".xml", ".opf", ".ncx", ".xhtml")):
                raw_bytes = zf.read(name)
                try:
                    root = ET.fromstring(raw_bytes)
                    parsed_xml[name] = root
                    file_ids: set[str] = set()
                    for elem in root.iter():
                        eid = elem.attrib.get("id")
                        if eid:
                            file_ids.add(eid)
                    ids_by_file[name] = file_ids
                except ET.ParseError as exc:
                    hard_failures.append(f"Malformed XML in {name}: {exc}")

                if name.endswith(".xhtml"):
                    txt = raw_bytes.decode("utf-8", errors="replace")
                    hard_failures.extend(_scan_inline_html_colors(txt, name))
            elif name.endswith(".css"):
                css_txt = zf.read(name).decode("utf-8", errors="replace")
                hard_failures.extend(_scan_css_text_colors(css_txt, name))

        # 3. container.xml -> content.opf
        opf_path = None
        if "META-INF/container.xml" not in parsed_xml:
            hard_failures.append("Missing META-INF/container.xml")
        else:
            c_root = parsed_xml["META-INF/container.xml"]
            for elem in c_root.iter():
                if elem.tag.endswith("}rootfile") or elem.tag == "rootfile":
                    opf_path = elem.attrib.get("full-path")
                    break
            if not opf_path or opf_path not in parsed_xml:
                hard_failures.append(f"Missing or unparseable OPF rootfile: {opf_path}")

        spine_files: list[tuple[str, str]] = []
        if opf_path and opf_path in parsed_xml:
            opf_root = parsed_xml[opf_path]
            manifest_map: dict[str, str] = {}
            for elem in opf_root.iter():
                if elem.tag.endswith("}item") or elem.tag == "item":
                    item_id = elem.attrib.get("id", "")
                    href = elem.attrib.get("href", "")
                    resolved, _ = _resolve_epub_path(opf_path, href)
                    manifest_map[item_id] = resolved
                    if resolved not in namelist:
                        hard_failures.append(f"Manifest item '{item_id}' missing from archive: {resolved}")

            for elem in opf_root.iter():
                if elem.tag.endswith("}itemref") or elem.tag == "itemref":
                    idref = elem.attrib.get("idref", "")
                    if idref not in manifest_map:
                        hard_failures.append(f"Spine itemref '{idref}' not found in manifest")
                    else:
                        spine_files.append((idref, manifest_map[idref]))

            # 4. Validate nav.xhtml, toc.ncx, and all <a>/<img> references in XHTML files
            for xname, xroot in parsed_xml.items():
                if xname.endswith(".xhtml"):
                    for elem in xroot.iter():
                        tag = elem.tag.split("}")[-1]
                        if tag == "a" and "href" in elem.attrib:
                            href = elem.attrib["href"]
                            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", href.strip()):
                                continue
                            target_file, frag = _resolve_epub_path(xname, href)
                            if target_file not in namelist:
                                hard_failures.append(f"Broken link in {xname}: {href} -> {target_file}")
                            elif frag and frag not in ids_by_file.get(target_file, set()):
                                hard_failures.append(
                                    f"Broken fragment link in {xname}: {href} (missing id='{frag}' in {target_file})"
                                )
                        elif tag == "img" and "src" in elem.attrib:
                            src = elem.attrib["src"]
                            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", src.strip()):
                                continue
                            target_img, _ = _resolve_epub_path(xname, src)
                            if target_img not in namelist:
                                hard_failures.append(f"Missing image in {xname}: {src} -> {target_img}")
                elif xname.endswith(".ncx"):
                    for elem in xroot.iter():
                        if elem.tag.split("}")[-1] == "content" and "src" in elem.attrib:
                            src = elem.attrib["src"]
                            target_file, frag = _resolve_epub_path(xname, src)
                            if target_file not in namelist:
                                hard_failures.append(f"Broken NCX link in {xname}: {src} -> {target_file}")
                            elif frag and frag not in ids_by_file.get(target_file, set()):
                                hard_failures.append(
                                    f"Broken NCX fragment in {xname}: {src} (missing id='{frag}' in {target_file})"
                                )

        # 5. Extract chapter text in spine order (excluding cover page)
        for idref, spath in spine_files:
            if idref == "cover-page" or spath.endswith("cover.xhtml"):
                continue
            if spath in parsed_xml:
                txt = _extract_visible_text(parsed_xml[spath])
                wc = len(_normalize_tokens(txt))
                chapter_word_counts[idref] = wc
                if wc == 0:
                    hard_failures.append(f"Empty chapter (0 words): {idref} ({spath})")
                chapter_texts.append((idref, txt))

    epub_full_text = "\n\n".join(txt for _, txt in chapter_texts)
    epub_tokens = _normalize_tokens(epub_full_text)
    epub_word_count = len(epub_tokens)

    # 6. Extraction defect regex scans
    ligature_hits = len(LIGATURE_RE.findall(epub_full_text))
    replacement_hits = len(REPLACEMENT_RE.findall(epub_full_text))
    stray_hyphen_hits = len(STRAY_HYPHEN_RE.findall(epub_full_text))
    standalone_page_hits = len(STANDALONE_PAGE_NUM_RE.findall(epub_full_text))
    if ligature_hits:
        warnings.append(f"Found {ligature_hits} un-normalized ligature character(s)")
    if replacement_hits:
        warnings.append(f"Found {replacement_hits} Unicode replacement character(s) (U+FFFD)")
    if stray_hyphen_hits:
        warnings.append(f"Found {stray_hyphen_hits} potential mid-word line-break hyphen(s)")
    if standalone_page_hits:
        warnings.append(f"Found {standalone_page_hits} standalone number line(s) (possible stray page numbers)")

    # 7. Token-by-token diff against raw PDF or source text
    pdf_pages: list[str] = []
    baseline_text = source_text
    if baseline_text is None and pdf_path:
        pdf_pages = _extract_raw_pdf_pages(pdf_path)
        baseline_text = "\n".join(pdf_pages)

    diff_summary: dict[str, Any] = {
        "source_word_count": None,
        "epub_word_count": epub_word_count,
        "delta_percent": None,
        "sample_diffs": [],
    }

    if baseline_text is not None:
        src_tokens = _normalize_tokens(baseline_text, ignore_patterns=ignore_patterns)
        src_wc = len(src_tokens)
        diff_summary["source_word_count"] = src_wc
        if src_wc > 0:
            delta_pct = round(((epub_word_count - src_wc) / src_wc) * 100.0, 2)
            diff_summary["delta_percent"] = delta_pct
            if delta_pct < -15.0:
                hard_failures.append(
                    f"Catastrophic word-count drop: EPUB has {epub_word_count} words vs {src_wc} in source ({delta_pct}%)"
                )
            elif abs(delta_pct) > 1.0:
                warnings.append(
                    f"Word-count delta of {delta_pct}% ({epub_word_count} EPUB vs {src_wc} source)"
                )

        matcher = difflib.SequenceMatcher(None, src_tokens, epub_tokens, autojunk=False)
        sample_diffs: list[dict[str, Any]] = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                continue
            sample_diffs.append(
                {
                    "op": tag,
                    "source": " ".join(src_tokens[i1 : min(i2, i1 + 20)]),
                    "epub": " ".join(epub_tokens[j1 : min(j2, j1 + 20)]),
                    "source_len": i2 - i1,
                    "epub_len": j2 - j1,
                }
            )
            if len(sample_diffs) >= 25:
                break
        diff_summary["sample_diffs"] = sample_diffs

    # Optional per-chapter coverage deltas if manifest has source_pages and pdf_pages exist
    per_chapter_coverage: list[dict[str, Any]] = []
    if manifest_path and pdf_pages:
        manifest_data = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
        for ch in manifest_data.get("chapters", []):
            ch_id = ch.get("id")
            sp = ch.get("source_pages")
            if ch_id and isinstance(sp, list) and len(sp) == 2:
                start_p = max(1, int(sp[0]))
                end_p = min(len(pdf_pages), int(sp[1]))
                raw_slice = "\n".join(pdf_pages[start_p - 1 : end_p])
                src_ch_wc = len(_normalize_tokens(raw_slice, ignore_patterns=ignore_patterns))
                epub_ch_wc = chapter_word_counts.get(ch_id, 0)
                pct = round(((epub_ch_wc - src_ch_wc) / src_ch_wc) * 100.0, 2) if src_ch_wc else 0.0
                per_chapter_coverage.append(
                    {
                        "chapter_id": ch_id,
                        "source_pages": [start_p, end_p],
                        "source_words": src_ch_wc,
                        "epub_words": epub_ch_wc,
                        "delta_percent": pct,
                    }
                )

    audit_mode = "full_readthrough" if epub_word_count <= threshold else "structural_and_diff"
    exported_chunks: list[str] = []
    if audit_mode == "full_readthrough" and chunks_dir and chapter_texts:
        exported_chunks = _export_chunks(chapter_texts, chunks_dir)

    return {
        "passed": len(hard_failures) == 0,
        "audit_mode": audit_mode,
        "threshold": threshold,
        "epub_word_count": epub_word_count,
        "hard_failures": hard_failures,
        "warnings": warnings,
        "defects": {
            "ligatures": ligature_hits,
            "replacement_chars": replacement_hits,
            "stray_hyphens": stray_hyphen_hits,
            "standalone_page_numbers": standalone_page_hits,
        },
        "diff": diff_summary,
        "per_chapter_coverage": per_chapter_coverage,
        "exported_chunks": exported_chunks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit an EPUB against its source PDF/text.")
    parser.add_argument("--epub", required=True, help="Path to generated .epub")
    parser.add_argument("--pdf", default=None, help="Path to source PDF (authoritative baseline)")
    parser.add_argument("--source-text", default=None, help="Optional source text file (fallback for testing)")
    parser.add_argument("--manifest", default=None, help="Optional build_manifest.json for per-chapter source_pages")
    parser.add_argument("--ignore-pattern", action="append", default=[], help="Regex to strip from source before diffing")
    parser.add_argument("--threshold", type=int, default=100000, help="Word count cutoff for full-text read-through")
    parser.add_argument("--chunks-dir", default=None, help="Directory to export ordered read-through .txt chunks")
    args = parser.parse_args()

    src_text = Path(args.source_text).read_text(encoding="utf-8") if args.source_text else None
    report = audit_epub(
        epub_path=args.epub,
        source_text=src_text,
        pdf_path=args.pdf,
        manifest_path=args.manifest,
        ignore_patterns=args.ignore_pattern,
        threshold=args.threshold,
        chunks_dir=args.chunks_dir,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
