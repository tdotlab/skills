#!/usr/bin/env python3
"""Generate restrained, editorial 1600x2560 PNG ebook covers purely from code."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

COVER_WIDTH = 1600
COVER_HEIGHT = 2560

THEMES: dict[str, dict[str, tuple[int, int, int]]] = {
    "light": {
        "bg": (247, 245, 240),       # #F7F5F0 warm paper off-white
        "fg": (20, 20, 20),          # #141414 ink black
        "muted": (78, 78, 78),       # #4E4E4E restrained dark grey
        "rule": (35, 35, 35),        # #232323 crisp hairline
        "accent": (110, 42, 42),     # muted editorial oxblood accent rule
    },
    "white": {
        "bg": (255, 255, 255),       # #FFFFFF stark white
        "fg": (15, 15, 15),
        "muted": (75, 75, 75),
        "rule": (25, 25, 25),
        "accent": (30, 58, 95),      # muted slate navy accent rule
    },
    "dark": {
        "bg": (26, 29, 33),          # #1A1D21 deep ink charcoal
        "fg": (242, 240, 235),       # crisp warm paper ink
        "muted": (182, 180, 175),
        "rule": (210, 208, 202),
        "accent": (190, 158, 112),   # muted warm brass accent rule
    },
}

SERIF_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/remy-style-packs/OldStandard-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
    "/usr/share/fonts/opentype/urw-base35/NimbusRoman-Bold.otf",
    "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
    "/System/Library/Fonts/Times.ttc",
]

SERIF_REGULAR_CANDIDATES = [
    "/usr/share/fonts/truetype/remy-style-packs/OldStandard-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf",
    "/usr/share/fonts/opentype/urw-base35/NimbusRoman-Regular.otf",
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
]

SANS_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/remy-style-packs/SpaceGrotesk-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf",
    "/System/Library/Fonts/Helvetica.ttc",
]

SANS_REGULAR_CANDIDATES = [
    "/usr/share/fonts/truetype/remy-style-packs/SpaceGrotesk-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/opentype/urw-base35/NimbusSans-Regular.otf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def _pick_font_path(candidates: list[str]) -> str | None:
    for path in candidates:
        if Path(path).exists():
            return path
    return None


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = _pick_font_path(candidates)
    if path:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: Any) -> float:
    bbox = draw.textbbox((0, 0), text, font=font)
    return float(bbox[2] - bbox[0])


def _line_height(draw: ImageDraw.ImageDraw, font: Any, leading: float = 1.24) -> int:
    bbox = draw.textbbox((0, 0), "Ag", font=font)
    return max(12, int((bbox[3] - bbox[1]) * leading))


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: float) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = ""
    for word in words:
        # Handle ultra-long unbroken tokens by splitting at hyphens or characters if needed
        candidate = f"{current} {word}".strip()
        if _text_width(draw, candidate, font) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = ""
        if _text_width(draw, word, font) <= max_width:
            current = word
        else:
            # Break long word cleanly on hyphens first, else character chunks
            parts = word.split("-")
            if len(parts) > 1:
                buf = ""
                for idx, part in enumerate(parts):
                    piece = f"{part}-" if idx < len(parts) - 1 else part
                    trial = buf + piece
                    if _text_width(draw, trial, font) <= max_width:
                        buf = trial
                    else:
                        if buf:
                            lines.append(buf)
                            buf = ""
                        if _text_width(draw, piece, font) <= max_width:
                            buf = piece
                        else:
                            for ch in piece:
                                if _text_width(draw, buf + ch, font) <= max_width:
                                    buf += ch
                                else:
                                    if buf:
                                        lines.append(buf)
                                    buf = ch
                current = buf
            else:
                buf = ""
                for ch in word:
                    if _text_width(draw, buf + ch, font) <= max_width:
                        buf += ch
                    else:
                        if buf:
                            lines.append(buf)
                        buf = ch
                current = buf
    if current:
        lines.append(current)
    return lines


def _fit_wrapped_block(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_candidates: list[str],
    max_width: float,
    max_height: float,
    start_size: int,
    min_size: int,
    leading: float = 1.24,
) -> tuple[Any, int, list[str], int, float]:
    size = start_size
    hard_min = min(min_size, 18)
    while size >= hard_min:
        font = _load_font(font_candidates, size)
        lines = _wrap_text(draw, text, font, max_width)
        lh = _line_height(draw, font, leading=leading)
        total_h = lh * len(lines)
        max_w = max((_text_width(draw, ln, font) for ln in lines), default=0.0)
        if total_h <= max_height and max_w <= max_width:
            return font, size, lines, lh, max_w
        size -= 4
    font = _load_font(font_candidates, hard_min)
    lines = _wrap_text(draw, text, font, max_width)
    lh = _line_height(draw, font, leading=leading)
    max_w = max((_text_width(draw, ln, font) for ln in lines), default=0.0)
    return font, hard_min, lines, lh, max_w


def _draw_block(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font: Any,
    lh: int,
    x_left: int,
    y_start: int,
    max_width: int,
    color: tuple[int, int, int],
    align: str = "left",
) -> int:
    y = y_start
    for line in lines:
        w = _text_width(draw, line, font)
        if align == "center":
            x = x_left + int((max_width - w) / 2)
        else:
            x = x_left
        draw.text((x, y), line, font=font, fill=color)
        y += lh
    return y


def generate_cover(
    title: str,
    author: str,
    output_path: str,
    subtitle: str = "",
    eyebrow: str = "",
    style: str = "novel",
    theme: str = "light",
) -> dict[str, Any]:
    if style not in ("novel", "paper", "textbook"):
        raise ValueError(f"Unsupported style: {style}")
    if theme not in THEMES:
        raise ValueError(f"Unsupported theme: {theme}")

    palette = THEMES[theme]
    img = Image.new("RGB", (COVER_WIDTH, COVER_HEIGHT), palette["bg"])
    draw = ImageDraw.Draw(img)

    margin_x = int(COVER_WIDTH * 0.125)  # 200px left/right -> 1200px content width
    margin_y = int(COVER_HEIGHT * 0.12)  # ~307px top/bottom
    content_w = COVER_WIDTH - 2 * margin_x

    if style == "novel":
        # Classic print jacket: centered serif, crisp top and bottom hairline rules
        align = "center"
        title_fonts = SERIF_BOLD_CANDIDATES
        sub_fonts = SERIF_REGULAR_CANDIDATES
        meta_fonts = SANS_REGULAR_CANDIDATES
        author_fonts = SERIF_REGULAR_CANDIDATES

        draw.line([(margin_x, margin_y), (COVER_WIDTH - margin_x, margin_y)], fill=palette["rule"], width=2)
        y = margin_y + 70
        if eyebrow:
            eb_font, _, eb_lines, eb_lh, _ = _fit_wrapped_block(
                draw, eyebrow.upper(), meta_fonts, content_w, 120, 34, 24, leading=1.3
            )
            y = _draw_block(draw, eb_lines, eb_font, eb_lh, margin_x, y, content_w, palette["muted"], align="center")
            y += 60

        y_title_start = max(y + 40, int(COVER_HEIGHT * 0.27))
        title_font, title_size, title_lines, title_lh, max_title_w = _fit_wrapped_block(
            draw, title, title_fonts, content_w, 920, 124, 48, leading=1.22
        )
        y = _draw_block(draw, title_lines, title_font, title_lh, margin_x, y_title_start, content_w, palette["fg"], align="center")

        if subtitle:
            y += 45
            sub_font, _, sub_lines, sub_lh, _ = _fit_wrapped_block(
                draw, subtitle, sub_fonts, content_w * 0.9, 320, 52, 30, leading=1.3
            )
            y = _draw_block(draw, sub_lines, sub_font, sub_lh, margin_x, y, content_w, palette["muted"], align="center")

        # Short centered editorial divider rule
        div_y = min(max(y + 60, COVER_HEIGHT - margin_y - 340), COVER_HEIGHT - margin_y - 240)
        draw.line(
            [(COVER_WIDTH // 2 - 120, div_y), (COVER_WIDTH // 2 + 120, div_y)],
            fill=palette["accent"],
            width=3,
        )

        author_avail_h = max(80, COVER_HEIGHT - margin_y - (div_y + 65) - 20)
        author_font, _, author_lines, author_lh, _ = _fit_wrapped_block(
            draw, author, author_fonts, content_w, author_avail_h, 58, 24, leading=1.25
        )
        footer_bottom_y = _draw_block(
            draw,
            author_lines,
            author_font,
            author_lh,
            margin_x,
            div_y + 65,
            content_w,
            palette["fg"],
            align="center",
        )
        draw.line(
            [(margin_x, COVER_HEIGHT - margin_y), (COVER_WIDTH - margin_x, COVER_HEIGHT - margin_y)],
            fill=palette["rule"],
            width=2,
        )

    elif style == "paper":
        # Swiss-grid university press monograph: left-aligned, strong top accent rule
        title_fonts = SANS_BOLD_CANDIDATES
        sub_fonts = SERIF_REGULAR_CANDIDATES
        meta_fonts = SANS_REGULAR_CANDIDATES
        author_fonts = SANS_REGULAR_CANDIDATES

        draw.line([(margin_x, margin_y), (COVER_WIDTH - margin_x, margin_y)], fill=palette["accent"], width=6)
        y = margin_y + 42
        if eyebrow:
            eb_font, _, eb_lines, eb_lh, _ = _fit_wrapped_block(
                draw, eyebrow.upper(), meta_fonts, content_w, 120, 32, 22, leading=1.3
            )
            y = _draw_block(draw, eb_lines, eb_font, eb_lh, margin_x, y, content_w, palette["muted"], align="left")
            y += 40
        else:
            y += 60

        draw.line([(margin_x, y), (COVER_WIDTH - margin_x, y)], fill=palette["rule"], width=2)
        y += 80

        title_font, title_size, title_lines, title_lh, max_title_w = _fit_wrapped_block(
            draw, title, title_fonts, content_w, 1020, 108, 44, leading=1.22
        )
        y = _draw_block(draw, title_lines, title_font, title_lh, margin_x, y, content_w, palette["fg"], align="left")

        if subtitle:
            y += 50
            sub_font, _, sub_lines, sub_lh, _ = _fit_wrapped_block(
                draw, subtitle, sub_fonts, content_w, 340, 48, 28, leading=1.32
            )
            y = _draw_block(draw, sub_lines, sub_font, sub_lh, margin_x, y, content_w, palette["muted"], align="left")

        footer_rule_y = min(max(y + 60, COVER_HEIGHT - margin_y - 260), COVER_HEIGHT - margin_y - 200)
        draw.line([(margin_x, footer_rule_y), (COVER_WIDTH - margin_x, footer_rule_y)], fill=palette["rule"], width=2)

        author_avail_h = max(80, COVER_HEIGHT - margin_y - (footer_rule_y + 45) - 10)
        author_font, _, author_lines, author_lh, _ = _fit_wrapped_block(
            draw, author, author_fonts, content_w, author_avail_h, 46, 22, leading=1.25
        )
        footer_bottom_y = _draw_block(
            draw,
            author_lines,
            author_font,
            author_lh,
            margin_x,
            footer_rule_y + 45,
            content_w,
            palette["fg"],
            align="left",
        )

    else:  # textbook
        # Structured academic textbook: crisp double rule frame top + left vertical accent bar
        title_fonts = SERIF_BOLD_CANDIDATES
        sub_fonts = SANS_REGULAR_CANDIDATES
        meta_fonts = SANS_BOLD_CANDIDATES
        author_fonts = SANS_REGULAR_CANDIDATES

        draw.line([(margin_x, margin_y), (COVER_WIDTH - margin_x, margin_y)], fill=palette["rule"], width=4)
        draw.line([(margin_x, margin_y + 12), (COVER_WIDTH - margin_x, margin_y + 12)], fill=palette["rule"], width=1)
        y = margin_y + 56
        if eyebrow:
            eb_font, _, eb_lines, eb_lh, _ = _fit_wrapped_block(
                draw, eyebrow.upper(), meta_fonts, content_w, 120, 32, 22, leading=1.3
            )
            y = _draw_block(draw, eb_lines, eb_font, eb_lh, margin_x, y, content_w, palette["accent"], align="left")
            y += 70
        else:
            y += 80

        title_start_y = y
        inset_x = margin_x + 36
        inset_w = content_w - 36
        title_font, title_size, title_lines, title_lh, max_title_w = _fit_wrapped_block(
            draw, title, title_fonts, inset_w, 980, 110, 44, leading=1.22
        )
        y = _draw_block(draw, title_lines, title_font, title_lh, inset_x, title_start_y, inset_w, palette["fg"], align="left")
        draw.line([(margin_x, title_start_y + 8), (margin_x, y - 14)], fill=palette["accent"], width=8)

        if subtitle:
            y += 55
            sub_font, _, sub_lines, sub_lh, _ = _fit_wrapped_block(
                draw, subtitle, sub_fonts, content_w, 320, 46, 28, leading=1.32
            )
            y = _draw_block(draw, sub_lines, sub_font, sub_lh, margin_x, y, content_w, palette["muted"], align="left")

        footer_y = min(max(y + 60, COVER_HEIGHT - margin_y - 240), COVER_HEIGHT - margin_y - 190)
        draw.line([(margin_x, footer_y), (COVER_WIDTH - margin_x, footer_y)], fill=palette["rule"], width=2)
        author_avail_h = max(80, COVER_HEIGHT - margin_y - (footer_y + 42) - 10)
        author_font, _, author_lines, author_lh, _ = _fit_wrapped_block(
            draw, author, author_fonts, content_w, author_avail_h, 48, 22, leading=1.25
        )
        footer_bottom_y = _draw_block(
            draw,
            author_lines,
            author_font,
            author_lh,
            margin_x,
            footer_y + 42,
            content_w,
            palette["fg"],
            align="left",
        )

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out), format="PNG", optimize=True)

    return {
        "path": str(out),
        "width": COVER_WIDTH,
        "height": COVER_HEIGHT,
        "style": style,
        "theme": theme,
        "title_font_size": title_size,
        "wrapped_title_lines": title_lines,
        "max_title_line_width": round(max_title_w, 1),
        "footer_bottom_y": footer_bottom_y,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a minimalist 1600x2560 PNG ebook cover from code.")
    parser.add_argument("--title", required=True, help="Book or paper title")
    parser.add_argument("--author", required=True, help="Author(s)")
    parser.add_argument("--output", required=True, help="Output PNG path")
    parser.add_argument("--subtitle", default="", help="Optional subtitle")
    parser.add_argument("--eyebrow", default="", help="Optional small uppercase venue/publisher/series line")
    parser.add_argument("--style", choices=("novel", "paper", "textbook"), default="novel")
    parser.add_argument("--theme", choices=("light", "white", "dark"), default="light")
    args = parser.parse_args()
    info = generate_cover(
        title=args.title,
        author=args.author,
        output_path=args.output,
        subtitle=args.subtitle,
        eyebrow=args.eyebrow,
        style=args.style,
        theme=args.theme,
    )
    print(json.dumps(info, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
