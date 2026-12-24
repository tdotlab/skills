#!/usr/bin/env python3
"""Inspect a source PDF and emit a structured JSON profile for EPUB conversion."""

from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from pathlib import Path
from typing import Any


def available_pdf_libraries() -> list[str]:
    found: list[str] = []
    for mod in ("pdfplumber", "fitz", "pypdf", "pypdfium2"):
        try:
            importlib.import_module(mod)
            found.append(mod)
        except Exception:
            pass
    return found


def classify_audit_mode(word_count: int, threshold: int = 100000) -> str:
    return "full_readthrough" if word_count <= threshold else "structural_and_diff"


def detect_column_layout(page_word_boxes: list[list[tuple[float, float, float]]]) -> str:
    """Classify layout as single_column, multi_column, or mixed using center-gutter occupancy."""
    if not page_word_boxes:
        return "single_column"

    multi_pages = 0
    evaluated = 0
    for boxes in page_word_boxes:
        if len(boxes) < 12:
            continue
        evaluated += 1
        left_count = 0
        right_count = 0
        crossing_center = 0
        for x0, x1, page_w in boxes:
            if page_w <= 0:
                continue
            mid = page_w * 0.5
            gutter_l = page_w * 0.49
            gutter_r = page_w * 0.51
            if x1 <= gutter_l:
                left_count += 1
            elif x0 >= gutter_r:
                right_count += 1
            elif x0 < mid < x1:
                crossing_center += 1
        total = max(1, len(boxes))
        if left_count >= 6 and right_count >= 6 and (crossing_center / total) < 0.03:
            multi_pages += 1

    if evaluated == 0:
        return "single_column"
    ratio = multi_pages / evaluated
    if ratio >= 0.6:
        return "multi_column"
    if ratio >= 0.2:
        return "mixed"
    return "single_column"


def _flatten_pypdf_outline(reader: Any, outline: Any, level: int = 1) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for entry in outline:
        if isinstance(entry, list):
            items.extend(_flatten_pypdf_outline(reader, entry, level + 1))
        else:
            title = str(getattr(entry, "title", "") or "").strip()
            page_num = None
            try:
                page_num = reader.get_destination_page_number(entry) + 1
            except Exception:
                pass
            if title:
                items.append({"title": title, "level": level, "page": page_num})
    return items


def _render_page_one(pdf_path: str, out_path: str, libs: list[str]) -> bool:
    if "pypdfium2" in libs:
        import pypdfium2 as pdfium

        doc = pdfium.PdfDocument(pdf_path)
        try:
            page = doc[0]
            bitmap = page.render(scale=2.0)
            pil_img = bitmap.to_pil()
            Path(out_path).parent.mkdir(parents=True, exist_ok=True)
            pil_img.save(out_path)
            return True
        finally:
            doc.close()
    if "fitz" in libs:
        import fitz

        doc = fitz.open(pdf_path)
        try:
            pix = doc[0].get_pixmap(dpi=150)
            Path(out_path).parent.mkdir(parents=True, exist_ok=True)
            pix.save(out_path)
            return True
        finally:
            doc.close()
    return False


def inspect_pdf(
    pdf_path: str,
    render_p1: str | None = None,
    threshold: int = 100000,
) -> dict[str, Any]:
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    libs = available_pdf_libraries()
    metadata: dict[str, str] = {}
    bookmarks: list[dict[str, Any]] = []
    page_texts: list[str] = []
    page_word_boxes: list[list[tuple[float, float, float]]] = []
    p1_image_count = 0
    p1_image_area_ratio = 0.0
    page_count = 0

    if "pypdf" in libs:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        page_count = len(reader.pages)
        raw_meta = reader.metadata or {}
        for key, label in (
            ("/Title", "title"),
            ("/Author", "author"),
            ("/Subject", "subject"),
            ("/Creator", "creator"),
            ("/Producer", "producer"),
            ("/CreationDate", "creation_date"),
        ):
            val = raw_meta.get(key)
            if val:
                metadata[label] = str(val).strip()
        try:
            if reader.outline:
                bookmarks = _flatten_pypdf_outline(reader, reader.outline)
        except Exception:
            bookmarks = []

    if "pdfplumber" in libs:
        import pdfplumber

        with pdfplumber.open(str(path)) as pdf:
            page_count = len(pdf.pages)
            sample_indices = set(range(min(page_count, 15)))
            for idx, page in enumerate(pdf.pages):
                txt = page.extract_text(x_tolerance=1.5) or ""
                page_texts.append(txt)
                if idx == 0:
                    page_area = max(1.0, float(page.width or 1.0) * float(page.height or 1.0))
                    imgs = page.images or []
                    p1_image_count = len(imgs)
                    img_area = sum(
                        max(0.0, float(im.get("width", 0.0)) * float(im.get("height", 0.0)))
                        for im in imgs
                    )
                    p1_image_area_ratio = round(min(1.0, img_area / page_area), 3)
                if idx in sample_indices:
                    words = page.extract_words() or []
                    w = float(page.width or 612.0)
                    page_word_boxes.append([(float(wd["x0"]), float(wd["x1"]), w) for wd in words])
    elif "fitz" in libs:
        import fitz

        doc = fitz.open(str(path))
        try:
            page_count = len(doc)
            if not metadata and doc.metadata:
                for k in ("title", "author", "subject", "creator", "producer", "creationDate"):
                    if doc.metadata.get(k):
                        metadata[k] = str(doc.metadata[k]).strip()
            if not bookmarks:
                for lvl, title, pno in doc.get_toc():
                    bookmarks.append({"title": title.strip(), "level": lvl, "page": pno})
            for idx, page in enumerate(doc):
                page_texts.append(page.get_text("text") or "")
                if idx == 0:
                    p1_image_count = len(page.get_images())
                if idx < 15:
                    w = float(page.rect.width or 612.0)
                    words = page.get_text("words") or []
                    page_word_boxes.append([(float(wd[0]), float(wd[2]), w) for wd in words])
        finally:
            doc.close()
    elif "pypdf" in libs:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        for page in reader.pages:
            page_texts.append(page.extract_text() or "")
    else:
        raise RuntimeError("No supported PDF library found (install pdfplumber, pypdf, or PyMuPDF).")

    full_text = "\n".join(page_texts)
    words = re.findall(r"\b\w+\b", full_text)
    word_count = len(words)
    total_chars = sum(len(t.strip()) for t in page_texts)
    avg_chars = round(total_chars / max(1, page_count), 1)
    has_text_layer = avg_chars >= 20.0

    p1_text = page_texts[0] if page_texts else ""
    p1_words = len(re.findall(r"\b\w+\b", p1_text))
    looks_like_paper_first_page = bool(re.search(r"\babstract\b", p1_text, re.IGNORECASE)) and p1_words > 120
    likely_cover = (
        not looks_like_paper_first_page
        and (p1_image_area_ratio >= 0.45 or (p1_image_count >= 1 and p1_words <= 60))
    )

    rendered_p1_path = None
    if render_p1:
        if _render_page_one(str(path), render_p1, libs):
            rendered_p1_path = str(render_p1)

    return {
        "file": str(path),
        "page_count": page_count,
        "word_count": word_count,
        "avg_chars_per_page": avg_chars,
        "has_text_layer": has_text_layer,
        "audit_mode": classify_audit_mode(word_count, threshold=threshold),
        "layout": detect_column_layout(page_word_boxes),
        "metadata": metadata,
        "bookmarks": bookmarks,
        "cover_candidate": {
            "likely_cover": likely_cover,
            "page1_word_count": p1_words,
            "page1_image_count": p1_image_count,
            "page1_image_area_ratio": p1_image_area_ratio,
            "rendered_preview": rendered_p1_path,
        },
        "available_libraries": libs,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect a PDF for EPUB conversion.")
    parser.add_argument("pdf", help="Path to source PDF")
    parser.add_argument("--render-p1", help="Optional path to render page 1 PNG preview")
    parser.add_argument("--threshold", type=int, default=100000, help="Full-readthrough word threshold")
    args = parser.parse_args()
    result = inspect_pdf(args.pdf, render_p1=args.render_p1, threshold=args.threshold)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
