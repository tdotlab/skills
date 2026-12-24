#!/usr/bin/env python3
"""Deterministic EPUB 3 + EPUB 2 NCX packager for Kindle and KOReader."""

from __future__ import annotations

import argparse
import datetime
import html
import json
import mimetypes
import re
import sys
import uuid
import zipfile
from pathlib import Path
from typing import Any

DEFAULT_CSS_PATH = Path(__file__).resolve().parent.parent / "assets" / "ebook.css"


def _clean_style_attr(style_value: str) -> str:
    kept: list[str] = []
    for decl in style_value.split(";"):
        part = decl.strip()
        if not part or ":" not in part:
            continue
        prop, val = part.split(":", 1)
        if prop.strip().lower() == "color":
            continue
        kept.append(f"{prop.strip()}: {val.strip()}")
    return "; ".join(kept)


def strip_inline_colors(xhtml_fragment: str) -> str:
    """Strip inline text color CSS declarations and unwrap legacy <font> tags."""
    # Unwrap <font ...>...</font>
    cleaned = re.sub(r"<font\b[^>]*>", "", xhtml_fragment, flags=re.IGNORECASE)
    cleaned = re.sub(r"</font\s*>", "", cleaned, flags=re.IGNORECASE)

    # Remove text `color:` property from style="..." / style='...' while keeping border-color etc.
    def _replace_style(match: re.Match[str]) -> str:
        quote = match.group(1)
        val = match.group(2)
        new_val = _clean_style_attr(val)
        if not new_val:
            return ""
        return f"style={quote}{new_val}{quote}"

    cleaned = re.sub(
        r"""\bstyle\s*=\s*(["'])(.*?)\1""",
        _replace_style,
        cleaned,
        flags=re.IGNORECASE | re.DOTALL,
    )

    def _clean_style_block(match: re.Match[str]) -> str:
        open_tag, body, close_tag = match.group(1), match.group(2), match.group(3)
        stripped = re.sub(r"(?<![a-zA-Z0-9_-])color\s*:[^;}\n]+;?", "", body, flags=re.IGNORECASE)
        return f"{open_tag}{stripped}{close_tag}"

    cleaned = re.sub(
        r"(<style\b[^>]*>)(.*?)(</style\s*>)",
        _clean_style_block,
        cleaned,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return cleaned


def _guess_media_type(path: str, explicit: str | None = None) -> str:
    if explicit:
        return explicit
    ext = Path(path).suffix.lower()
    if ext in (".jpg", ".jpeg"):
        return "image/jpeg"
    if ext == ".png":
        return "image/png"
    if ext == ".svg":
        return "image/svg+xml"
    if ext == ".webp":
        return "image/webp"
    guessed, _ = mimetypes.guess_type(path)
    return guessed or "application/octet-stream"


def _xml_escape(text: str) -> str:
    return html.escape(str(text), quote=True)


def _build_toc_tree(flat_entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert flat TOC entries [{title, href, level}] into a nested tree."""
    root: list[dict[str, Any]] = []
    stack: list[tuple[int, list[dict[str, Any]]]] = [(0, root)]
    for item in flat_entries:
        lvl = max(1, int(item.get("level", 1)))
        node = {
            "title": item["title"],
            "href": item["href"],
            "level": lvl,
            "children": [],
        }
        while len(stack) > 1 and stack[-1][0] >= lvl:
            stack.pop()
        stack[-1][1].append(node)
        stack.append((lvl, node["children"]))
    return root


def _render_nav_ol(nodes: list[dict[str, Any]], indent: int = 4) -> str:
    if not nodes:
        return ""
    pad = " " * indent
    lines = [f"{pad}<ol>"]
    for n in nodes:
        title = _xml_escape(n["title"])
        href = _xml_escape(n["href"])
        if n["children"]:
            lines.append(f'{pad}  <li><a href="{href}">{title}</a>')
            lines.append(_render_nav_ol(n["children"], indent + 4))
            lines.append(f"{pad}  </li>")
        else:
            lines.append(f'{pad}  <li><a href="{href}">{title}</a></li>')
    lines.append(f"{pad}</ol>")
    return "\n".join(lines)


def _render_ncx_navpoints(
    nodes: list[dict[str, Any]], counter: list[int], indent: int = 4
) -> str:
    pad = " " * indent
    lines: list[str] = []
    for n in nodes:
        counter[0] += 1
        order = counter[0]
        title = _xml_escape(n["title"])
        href = _xml_escape(n["href"])
        lines.append(f'{pad}<navPoint id="navPoint-{order}" playOrder="{order}">')
        lines.append(f"{pad}  <navLabel><text>{title}</text></navLabel>")
        lines.append(f'{pad}  <content src="{href}"/>')
        if n["children"]:
            lines.append(_render_ncx_navpoints(n["children"], counter, indent + 2))
        lines.append(f"{pad}</navPoint>")
    return "\n".join(lines)


def _max_depth(nodes: list[dict[str, Any]], current: int = 1) -> int:
    best = current if nodes else 0
    for n in nodes:
        if n["children"]:
            best = max(best, _max_depth(n["children"], current + 1))
    return best


def _chapter_xhtml(title: str, lang: str, doc_type: str, body_html: str) -> str:
    safe_title = _xml_escape(title)
    safe_lang = _xml_escape(lang)
    body_class = f"doc-{doc_type}"
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<!DOCTYPE html>\n"
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" '
        f'xml:lang="{safe_lang}" lang="{safe_lang}">\n'
        "<head>\n"
        f"  <title>{safe_title}</title>\n"
        '  <link rel="stylesheet" type="text/css" href="../styles/ebook.css"/>\n'
        "</head>\n"
        f'<body class="{body_class}">\n'
        f"{body_html}\n"
        "</body>\n"
        "</html>\n"
    )


def _cover_xhtml(title: str, lang: str, cover_filename: str, alt: str) -> str:
    safe_title = _xml_escape(title)
    safe_lang = _xml_escape(lang)
    safe_alt = _xml_escape(alt or f"{title} cover")
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<!DOCTYPE html>\n"
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" '
        f'xml:lang="{safe_lang}" lang="{safe_lang}">\n'
        "<head>\n"
        f"  <title>{safe_title}</title>\n"
        '  <link rel="stylesheet" type="text/css" href="styles/ebook.css"/>\n'
        "</head>\n"
        '<body class="cover-page" epub:type="cover">\n'
        f'  <img src="images/{_xml_escape(cover_filename)}" alt="{safe_alt}"/>\n'
        "</body>\n"
        "</html>\n"
    )


def build_epub(
    manifest: dict[str, Any],
    output_path: str,
    css_path: str | None = None,
) -> str:
    doc_type = manifest.get("doc_type", "novel")
    if doc_type not in ("novel", "paper", "textbook"):
        raise ValueError(f"Unsupported doc_type: {doc_type}")

    meta = manifest.get("metadata") or {}
    title = str(meta.get("title") or "").strip()
    if not title:
        raise ValueError("manifest.metadata.title is required")

    creators = meta.get("creators") or []
    if isinstance(creators, str):
        creators = [{"name": creators}]
    lang = str(meta.get("language") or "en").strip()
    identifier = str(meta.get("identifier") or f"urn:uuid:{uuid.uuid4()}").strip()
    date_str = str(meta.get("date") or "").strip()
    publisher = str(meta.get("publisher") or "").strip()
    description = str(meta.get("description") or "").strip()
    modified = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    css_file = Path(css_path) if css_path else DEFAULT_CSS_PATH
    if not css_file.exists():
        raise FileNotFoundError(f"Stylesheet not found: {css_file}")
    css_bytes = css_file.read_bytes()
    if css_path:
        import audit_epub as _ae

        css_violations = _ae._scan_css_text_colors(css_bytes.decode("utf-8", errors="replace"), str(css_file))
        if css_violations:
            raise ValueError("; ".join(css_violations))

    cover_spec = manifest.get("cover")
    if not cover_spec or not cover_spec.get("path"):
        raise ValueError("manifest.cover.path is required")
    cover_src = Path(cover_spec["path"])
    if not cover_src.exists():
        raise FileNotFoundError(f"Cover image not found: {cover_src}")
    cover_ext = cover_src.suffix.lower() or ".png"
    cover_filename = f"cover{cover_ext}"
    cover_media_type = _guess_media_type(str(cover_src), cover_spec.get("media_type"))

    chapters = manifest.get("chapters") or []
    if not chapters:
        raise ValueError("manifest.chapters must contain at least one chapter")

    images = manifest.get("images") or []
    manifest_items: list[str] = [
        '    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '    <item id="css" href="styles/ebook.css" media-type="text/css"/>',
        '    <item id="cover-page" href="cover.xhtml" media-type="application/xhtml+xml"/>',
        f'    <item id="cover-image" href="images/{_xml_escape(cover_filename)}" media-type="{_xml_escape(cover_media_type)}" properties="cover-image"/>',
    ]
    spine_items: list[str] = ['    <itemref idref="cover-page"/>']

    image_entries: list[tuple[str, Path]] = []
    seen_img_names: set[str] = {cover_filename}
    for idx, img in enumerate(images, start=1):
        img_path = Path(img["path"])
        if not img_path.exists():
            raise FileNotFoundError(f"Image not found: {img_path}")
        img_name = img.get("filename") or img_path.name
        if img_name in seen_img_names:
            img_name = f"img_{idx}_{img_name}"
        seen_img_names.add(img_name)
        img_id = str(img.get("id") or f"img-{idx}")
        mtype = _guess_media_type(str(img_path), img.get("media_type"))
        manifest_items.append(
            f'    <item id="{_xml_escape(img_id)}" href="images/{_xml_escape(img_name)}" media-type="{_xml_escape(mtype)}"/>'
        )
        image_entries.append((f"OEBPS/images/{img_name}", img_path))

    chapter_files: list[tuple[str, str]] = []
    flat_toc: list[dict[str, Any]] = []
    first_body_href = ""

    for idx, ch in enumerate(chapters, start=1):
        ch_id = str(ch.get("id") or f"ch{idx}")
        ch_title = str(ch.get("title") or f"Chapter {idx}")
        ch_href = f"text/{ch_id}.xhtml"
        if not first_body_href:
            first_body_href = ch_href

        cleaned_body = strip_inline_colors(str(ch.get("xhtml_body") or ""))
        xhtml = _chapter_xhtml(ch_title, lang, doc_type, cleaned_body)
        chapter_files.append((f"OEBPS/{ch_href}", xhtml))
        manifest_items.append(
            f'    <item id="{_xml_escape(ch_id)}" href="{_xml_escape(ch_href)}" media-type="application/xhtml+xml"/>'
        )
        spine_items.append(f'    <itemref idref="{_xml_escape(ch_id)}"/>')

        toc_entries = ch.get("toc_entries")
        if toc_entries:
            for te in toc_entries:
                frag = str(te.get("id") or "").strip()
                href = f"{ch_href}#{frag}" if frag else ch_href
                flat_toc.append(
                    {
                        "title": str(te.get("title") or ch_title),
                        "href": href,
                        "level": int(te.get("level", ch.get("level", 1))),
                    }
                )
        else:
            flat_toc.append(
                {
                    "title": ch_title,
                    "href": ch_href,
                    "level": int(ch.get("level", 1)),
                }
            )

    toc_tree = _build_toc_tree(flat_toc)
    toc_depth = max(1, _max_depth(toc_tree))

    # Build nav.xhtml (EPUB 3)
    nav_xhtml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<!DOCTYPE html>\n"
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" '
        f'xml:lang="{_xml_escape(lang)}" lang="{_xml_escape(lang)}">\n'
        "<head>\n"
        "  <title>Table of Contents</title>\n"
        '  <link rel="stylesheet" type="text/css" href="styles/ebook.css"/>\n'
        "</head>\n"
        "<body>\n"
        '  <nav epub:type="toc" id="toc">\n'
        "    <h1>Table of Contents</h1>\n"
        f"{_render_nav_ol(toc_tree, indent=4)}\n"
        "  </nav>\n"
        '  <nav epub:type="landmarks" id="landmarks" hidden="hidden">\n'
        "    <h2>Landmarks</h2>\n"
        "    <ol>\n"
        '      <li><a epub:type="cover" href="cover.xhtml">Cover</a></li>\n'
        '      <li><a epub:type="toc" href="nav.xhtml">Table of Contents</a></li>\n'
        f'      <li><a epub:type="bodymatter" href="{_xml_escape(first_body_href)}">Start of Content</a></li>\n'
        "    </ol>\n"
        "  </nav>\n"
        "</body>\n"
        "</html>\n"
    )

    # Build toc.ncx (EPUB 2 compatibility)
    ncx_counter = [0]
    toc_ncx = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
        "  <head>\n"
        f'    <meta name="dtb:uid" content="{_xml_escape(identifier)}"/>\n'
        f'    <meta name="dtb:depth" content="{toc_depth}"/>\n'
        '    <meta name="dtb:totalPageCount" content="0"/>\n'
        '    <meta name="dtb:maxPageNumber" content="0"/>\n'
        "  </head>\n"
        f"  <docTitle><text>{_xml_escape(title)}</text></docTitle>\n"
        "  <navMap>\n"
        f"{_render_ncx_navpoints(toc_tree, ncx_counter, indent=4)}\n"
        "  </navMap>\n"
        "</ncx>\n"
    )

    # Build content.opf
    meta_lines = [
        f'    <dc:identifier id="book-id">{_xml_escape(identifier)}</dc:identifier>',
        f"    <dc:title>{_xml_escape(title)}</dc:title>",
        f"    <dc:language>{_xml_escape(lang)}</dc:language>",
    ]
    for c_idx, creator in enumerate(creators, start=1):
        c_name = str(creator.get("name") or "").strip() if isinstance(creator, dict) else str(creator).strip()
        if not c_name:
            continue
        cid = f"creator-{c_idx}"
        meta_lines.append(f'    <dc:creator id="{cid}">{_xml_escape(c_name)}</dc:creator>')
        if isinstance(creator, dict) and creator.get("file_as"):
            meta_lines.append(
                f'    <meta refines="#{cid}" property="file-as">{_xml_escape(creator["file_as"])}</meta>'
            )
    if date_str:
        meta_lines.append(f"    <dc:date>{_xml_escape(date_str)}</dc:date>")
    if publisher:
        meta_lines.append(f"    <dc:publisher>{_xml_escape(publisher)}</dc:publisher>")
    if description:
        meta_lines.append(f"    <dc:description>{_xml_escape(description)}</dc:description>")
    meta_lines.append(f'    <meta property="dcterms:modified">{modified}</meta>')
    meta_lines.append('    <meta name="cover" content="cover-image"/>')

    content_opf = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="book-id">\n'
        '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        + "\n".join(meta_lines)
        + "\n  </metadata>\n"
        "  <manifest>\n"
        + "\n".join(manifest_items)
        + "\n  </manifest>\n"
        '  <spine toc="ncx">\n'
        + "\n".join(spine_items)
        + "\n  </spine>\n"
        "</package>\n"
    )

    container_xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        "  <rootfiles>\n"
        '    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>\n'
        "  </rootfiles>\n"
        "</container>\n"
    )

    cover_page_xhtml = _cover_xhtml(title, lang, cover_filename, str(cover_spec.get("alt") or ""))

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w") as zf:
        # Entry 0 MUST be uncompressed mimetype with no trailing newline
        zf.writestr("mimetype", b"application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", content_opf.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/toc.ncx", toc_ncx.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/cover.xhtml", cover_page_xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/styles/ebook.css", css_bytes, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr(f"OEBPS/images/{cover_filename}", cover_src.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        for arc_name, img_path in image_entries:
            zf.writestr(arc_name, img_path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        for arc_name, xhtml in chapter_files:
            zf.writestr(arc_name, xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)

    return str(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build an EPUB 3 + NCX ebook from a JSON manifest.")
    parser.add_argument("--manifest", required=True, help="Path to build_manifest.json")
    parser.add_argument("--output", required=True, help="Output .epub path")
    parser.add_argument("--css", default=None, help="Optional custom stylesheet path (defaults to assets/ebook.css)")
    args = parser.parse_args()
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    out = build_epub(manifest, args.output, css_path=args.css)
    print(json.dumps({"status": "ok", "output": out}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
