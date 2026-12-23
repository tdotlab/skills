"""Turn a Markdown file into a clean PDF: wrapped tables with repeated headings, page numbers, real links, every letter drawn."""
import datetime, os, re, sys
import pdf as P
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (CondPageBreak, HRFlowable, Image, KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

BODY = ["carlito", "calibri", "liberationsans", "arial", "notosans", "roboto", "opensans", "dejavusans"]
MONO = ["dejavusansmono", "liberationmono", "couriernew", "consolas", "menlo", "robotomono", "notosansmono"]


class Fonts:
    """One readable family, plus a stand-in for any letter it lacks."""

    def __init__(self, text):
        files = P.font_files()
        self.spare, self.known, self.lost = [], {}, set()
        need = {c for c in text if not c.isspace()}
        self.ok = False
        for base in BODY:
            found = []
            for b, i in ((0, 0), (1, 0), (0, 1), (1, 1)):
                found.append(next((files[k] for k in P.style_names(base, b, i) if k in files), None))
            if all(found):
                try:
                    for n, f in zip(("Body", "Body-B", "Body-I", "Body-BI"), found):
                        pdfmetrics.registerFont(TTFont(n, f))
                except Exception:
                    continue
                pdfmetrics.registerFontFamily("Body", "Body", "Body-B", "Body-I", "Body-BI")
                self.ok = True
                break
        if not self.ok:                                    # no fonts on this computer: the built-in ones only know western letters
            for n, f in (("Body", "Helvetica"), ("Body-B", "Helvetica-Bold"), ("Body-I", "Helvetica-Oblique"), ("Body-BI", "Helvetica-BoldOblique")):
                pdfmetrics.registerFont(pdfmetrics.Font(n, f, "WinAnsiEncoding"))
            pdfmetrics.registerFontFamily("Body", "Body", "Body-B", "Body-I", "Body-BI")
        self.mono = "Courier"
        for base in MONO:
            f = next((files[k] for k in P.style_names(base, 0, 0) if k in files), None)
            if f:
                try:
                    pdfmetrics.registerFont(TTFont("Mono", f))
                    self.mono = "Mono"
                    break
                except Exception:
                    pass
        for base in P.SANS + P.LAST + sorted(k for k in files if re.search("noto|cjk|zenhei|gothic|gulim|yahei|pingfang|naskh", k)):
            missing = {c for c in need if not self.has("Body", c) and not any(self.has(s, c) for s in self.spare)}
            if not missing:
                break
            f = next((files[k] for k in P.style_names(base, 0, 0) if k in files), None)
            if not f or f.lower().endswith(".otf"):
                continue
            try:
                t = TTFont(f"Spare{len(self.spare)}", f)
            except Exception:
                continue
            if any(ord(c) in t.face.charToGlyph for c in missing):
                pdfmetrics.registerFont(t)
                self.spare.append(t.fontName)

    def has(self, name, c):
        k = (name, c)
        if k not in self.known:
            f = pdfmetrics.getFont(name)
            if hasattr(f.face, "charToGlyph"):
                self.known[k] = ord(c) in f.face.charToGlyph
            else:
                try:
                    c.encode("cp1252")
                    self.known[k] = True
                except UnicodeEncodeError:
                    self.known[k] = False
        return self.known[k]

    def wrap(self, s, base="Body"):
        """Escape the text, and set letters the main font lacks in a font that has them."""
        out, cur, font = [], "", None

        def flush():
            nonlocal cur
            if cur:
                t = cur.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                out.append(f'<font name="{font}">{t}</font>' if font else t)
                cur = ""
        for c in s:
            f = None
            if not c.isspace() and not self.has(base, c):
                f = next((x for x in self.spare if self.has(x, c)), None)
                if f is None:
                    self.lost.add(c)
            if c.isspace() and font:
                f = font if cur else None
            if f != font:
                flush()
                font = f
            cur += c
        flush()
        return "".join(out)


INLINE = re.compile(r"(`[^`]+`)|(!?\[[^\]]*\]\([^)\s]+\))|(<?https?://[^\s<>|]+>?)|(\*\*\*.+?\*\*\*|\*\*.+?\*\*|__.+?__)|((?<![\w*])\*[^\s*][^*]*\*(?!\w)|(?<![\w_])_[^\s_][^_]*_(?!\w))|(~~.+?~~)")


def inline(s, F, link):
    out, at = [], 0
    for m in INLINE.finditer(s):
        out.append(F.wrap(unescape(s[at:m.start()])))
        at, t = m.end(), m[0]
        if m[1]:
            out.append(f'<font name="{F.mono}" size="-1">{F.wrap(t[1:-1], F.mono)}</font>')
        elif m[2]:
            label, url = re.match(r"!?\[([^\]]*)\]\(([^)\s]+)\)", t).groups()
            out.append(f'<a href="{url.replace("&", "&amp;")}" color="{link}">{inline(label, F, link)}</a>')
        elif m[3]:
            url = t.strip("<>")
            tail = re.search(r"[.,;:!?)]*$", url)[0]
            url = url[:len(url) - len(tail)] if tail else url
            out.append(f'<a href="{url.replace("&", "&amp;")}" color="{link}">{F.wrap(url)}</a>{F.wrap(tail)}')
        elif m[4]:
            n = 3 if t.startswith("***") else 2
            x = inline(t[n:-n], F, link)
            out.append(f"<b><i>{x}</i></b>" if n == 3 else f"<b>{x}</b>")
        elif m[5]:
            out.append(f"<i>{inline(t[1:-1], F, link)}</i>")
        else:
            out.append(f"<strike>{inline(t[2:-2], F, link)}</strike>")
    out.append(F.wrap(unescape(s[at:])))
    return "".join(out)


unescape = lambda s: re.sub(r"\\([\\`*_{}\[\]()#+.!|<>~-])", r"\1", s)
plain = lambda s: re.sub(r"[*_`~]|!?\[([^\]]*)\]\([^)]*\)", lambda m: m[1] or "", unescape(s))
cells = lambda ln: [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", ln.strip().strip("|") if not ln.strip().endswith("\\|") else ln.strip()[1:])]


class Pages(canvas.Canvas):
    """Knows the page count before it prints the page numbers."""
    foot = ""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.kept = []

    def showPage(self):
        self.kept.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        for state in self.kept:
            self.__dict__.update(state)
            w, _ = self._pagesize
            self.setFillColor(colors.HexColor("#555555"))
            self.setFont("Body", 8.5)
            self.drawRightString(w - 0.9 * inch - 6, 0.5 * inch, f"Page {self._pageNumber} of {len(self.kept)}")
            if self.foot:
                self.drawString(0.9 * inch + 6, 0.5 * inch, self.foot)
            super().showPage()
        super().save()


def columns(rows, F, size, room):
    """Column widths: enough for the longest word, then shared by how much each column holds."""
    n = len(rows[0])
    w = lambda s, b: sum(pdfmetrics.stringWidth(c, "Body-B" if b else "Body", size) for c in [plain(s)])
    low, want = [0] * n, [0] * n
    for k, r in enumerate(rows):
        for j, c in enumerate(r):
            low[j] = max([low[j]] + [w(x, k == 0) for x in plain(c).split()])
            want[j] = max(want[j], w(c, k == 0))
    pad = 13
    low, want = [min(x, room * 0.5) + pad for x in low], [x + pad for x in want]
    if sum(want) <= room:
        return want if sum(want) < room * 0.75 else [x * room / sum(want) for x in want]
    if sum(low) >= room:
        return None
    extra, need = room - sum(low), [b - a for a, b in zip(low, want)]
    # short columns get what they ask for first, long ones share the rest
    out, left = list(low), extra
    for j in sorted(range(n), key=lambda j: need[j]):
        rest = [k for k in range(n) if need[k] >= need[j] and out[k] == low[k]]
        give = min(need[j], left / max(1, len(rest)))
        out[j] += give
        left -= give
    return out


def build(a):
    if not os.path.exists(a.source):
        P.die(f"there is no file called {a.source}")
    text = open(a.source, encoding="utf-8-sig").read().replace("\r\n", "\n").replace("\t", "    ")
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    F = Fonts(text)
    size = letter if a.size == "letter" else A4
    size = landscape(size) if a.landscape else size
    margin = 0.9 * inch
    room = size[0] - 2 * margin - 12
    main = colors.HexColor(a.color)
    link = "#1A5FB4"
    base = ParagraphStyle("p", fontName="Body", fontSize=10.5, leading=14.5, spaceAfter=7, textColor=colors.HexColor("#1c1c1c"))
    H = {1: ParagraphStyle("h1", parent=base, fontName="Body-B", fontSize=20, leading=24, spaceAfter=10, textColor=main),
         2: ParagraphStyle("h2", parent=base, fontName="Body-B", fontSize=14, leading=18, spaceBefore=12, spaceAfter=6, textColor=main),
         3: ParagraphStyle("h3", parent=base, fontName="Body-B", fontSize=11.5, leading=15, spaceBefore=8, spaceAfter=4)}
    story, title, lines, k, here = [], a.title, text.split("\n"), 0, os.path.dirname(os.path.abspath(a.source))
    para = lambda s, st=base: Paragraph(inline(s, F, link), st)
    LIST = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)")

    def read_list(k, depth):
        items, kind, first = [], None, 1
        while k < len(lines):
            m = LIST.match(lines[k])
            if not m:
                if lines[k].strip() and lines[k].startswith(" " * (depth + 1)) and items:
                    items[-1][0] += " " + lines[k].strip()
                    k += 1
                    continue
                if not lines[k].strip() and k + 1 < len(lines) and LIST.match(lines[k + 1]) and len(LIST.match(lines[k + 1])[1]) >= depth:
                    k += 1
                    continue
                break
            d = len(m[1])
            if d < depth:
                break
            if d > depth + 1 and items:
                sub, k = read_list(k, d)
                items[-1][1].append(sub)
                continue
            this = "1" if m[2][0].isdigit() else "bullet"
            if kind is None:
                kind, first = this, int(re.match(r"\d+", m[2])[0]) if this == "1" else 1
            elif kind != this:
                break
            items.append([m[3], []])
            k += 1
        st = ParagraphStyle("li", parent=base, spaceAfter=3)
        tick = lambda s: re.sub(r"^\[( |x|X)\]\s+", lambda m: "\u2610 " if m[1] == " " else "\u2611 ", s)
        fl = ListFlowable([ListItem([para(tick(t), st)] + sub, leftIndent=18, bulletColor=main) for t, sub in items], bulletType=kind or "bullet",
                          start=first if kind == "1" else "\u2022", bulletFontName="Body", bulletFontSize=10, leftIndent=18, bulletFormat="%s." if kind == "1" else None)
        return fl, k

    while k < len(lines):
        ln = lines[k]
        if not ln.strip():
            k += 1
        elif re.match(r"^\s*(```|~~~)", ln):
            mark, code = ln.strip()[:3], []
            k += 1
            while k < len(lines) and not lines[k].strip().startswith(mark):
                code.append(lines[k])
                k += 1
            k += 1
            fs = min(9, 9 * room / max([1] + [pdfmetrics.stringWidth(c, F.mono, 9) + 16 for c in code]))
            if fs < 6.5:
                import textwrap
                fs, wide = 7.5, int((room - 16) / pdfmetrics.stringWidth("n", F.mono, 7.5))
                code = [x for c in code for x in (textwrap.wrap(c, wide, subsequent_indent="    ", drop_whitespace=False) or [""])]
            F.lost |= {c for x in code for c in x if not c.isspace() and not F.has(F.mono, c)}
            box = Table([[Preformatted("\n".join(code[i:i + 55]), ParagraphStyle("code", fontName=F.mono, fontSize=fs, leading=fs * 1.3))] for i in range(0, max(1, len(code)), 55)], colWidths=[room])
            box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F3F4F5")), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
            story += [box, Spacer(1, 8)]
        elif re.match(r"^#{1,6}\s", ln):
            n, t = len(re.match(r"#+", ln)[0]), re.sub(r"\s+#+$", "", ln.lstrip("#").strip())
            title = title or plain(t)
            h = para(t, H[min(n, 3)])
            h.level, h.words = min(n, 3), plain(t)
            story += [CondPageBreak(1.5 * inch), h]
            k += 1
        elif re.match(r"^\s*([-*_])(\s*\1){2,}\s*$", ln):
            story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#BBBBBB"), spaceBefore=6, spaceAfter=10))
            k += 1
        elif re.match(r"^\s*(\\pagebreak|\\newpage|<!--\s*pagebreak\s*-->)\s*$", ln):
            story.append(PageBreak())
            k += 1
        elif "|" in ln and k + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-+:?\s*)*\|?\s*$", lines[k + 1]):
            rows, marks = [cells(ln)], cells(lines[k + 1])
            k += 2
            while k < len(lines) and "|" in lines[k] and lines[k].strip():
                rows.append(cells(lines[k]))
                k += 1
            n = len(rows[0])
            if any(len(r) > n for r in rows):
                print("NOTE: a table row has more cells than its heading. The extra ones were joined to the last cell.")
            rows = [r[:n - 1] + [" ".join(r[n - 1:])] if len(r) > n else r + [""] * (n - len(r)) for r in rows]
            number = lambda c: not c or bool(re.fullmatch(r"[($€£+-]*[\d.,\s]+[%)A-Za-z]{0,3}", c))
            right = [marks[j].endswith(":") if j < len(marks) and ":" in marks[j] else
                     len(rows) > 1 and any(r[j] for r in rows[1:]) and all(number(plain(r[j])) for r in rows[1:]) for j in range(n)]
            for fs in (9.5, 8.5, 7.5, 6.5):
                widths = columns(rows, F, fs, room)
                if widths:
                    break
            if not widths:
                print(f"NOTE: the table starting '{rows[0][0]}' has {n} columns, too many for this page. Use --landscape or split it.")
                widths = [room / n] * n
            st = [ParagraphStyle("td", parent=base, fontSize=fs, leading=fs * 1.28, spaceAfter=0, splitLongWords=1),
                  ParagraphStyle("tr", parent=base, fontSize=fs, leading=fs * 1.28, spaceAfter=0, alignment=TA_RIGHT)]
            hd = [ParagraphStyle("th", parent=s, fontName="Body-B", textColor=colors.white) for s in st]
            t = Table([[para(c, (hd if i == 0 else st)[right[j]]) for j, c in enumerate(r)] for i, r in enumerate(rows)], colWidths=widths, repeatRows=1, hAlign="LEFT")
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), main), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("NOSPLIT", (0, 0), (-1, 1)),
                                   ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F6F7")]),
                                   ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#CFD5D8")), ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6)]))
            story += [t, Spacer(1, 10)]
        elif LIST.match(ln):
            fl, k = read_list(k, len(LIST.match(ln)[1]))
            story += [fl, Spacer(1, 6)]
        elif ln.lstrip().startswith(">"):
            q = []
            while k < len(lines) and lines[k].lstrip().startswith(">"):
                q.append(lines[k].lstrip()[1:].strip())
                k += 1
            t = Table([[para(" ".join(q), ParagraphStyle("q", parent=base, spaceAfter=0))]], colWidths=[room])
            t.setStyle(TableStyle([("LINEBEFORE", (0, 0), (0, -1), 2.5, main), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F4F6F7"))]))
            story += [t, Spacer(1, 9)]
        elif re.match(r"^\s*!\[[^\]]*\]\([^)]+\)\s*$", ln):
            alt, path = re.match(r"^\s*!\[([^\]]*)\]\(([^)\s]+)", ln).groups()
            path = path if os.path.isabs(path) else os.path.join(here, path)
            if not os.path.exists(path):
                P.die(f"the picture {path} is missing. Web pictures must be downloaded first")
            im = Image(path)
            z = min(1, room / im.imageWidth, 0.6 * size[1] / im.imageHeight)
            im.drawWidth, im.drawHeight = im.imageWidth * z, im.imageHeight * z
            cap = [para(alt, ParagraphStyle("cap", parent=base, fontSize=9, textColor=colors.HexColor("#555555")))] if alt else []
            story.append(KeepTogether([im, Spacer(1, 4)] + cap))
            k += 1
        else:
            buf = [ln.strip() + ("\n" if ln.endswith("  ") or ln.endswith("\\") else " ")]
            k += 1
            while k < len(lines) and lines[k].strip() and not re.match(r"^\s*(#{1,6}\s|```|~~~|>|\||!\[)", lines[k]) and not LIST.match(lines[k]):
                buf.append(lines[k].strip() + ("\n" if lines[k].endswith("  ") or lines[k].endswith("\\") else " "))
                k += 1
            story.append(Paragraph("<br/>".join(inline(x.strip().rstrip("\\"), F, link) for x in "".join(buf).strip().split("\n")), base))
    if F.lost:
        P.die(f"no font on this computer can draw: {' '.join(sorted(F.lost))}. Nothing was saved. Install a font that has them (Noto Sans has most), or change them")
    title = title or os.path.splitext(os.path.basename(a.source))[0]
    foot = "".join(c for c in title if F.has("Body", c) or c == " ")

    class Doc(SimpleDocTemplate):
        def afterFlowable(self, f):
            if hasattr(f, "level"):
                key = f"h{id(f)}"
                self.canv.bookmarkPage(key)
                self._last = min(f.level - 1, getattr(self, "_last", -1) + 1)
                self.canv.addOutlineEntry(f.words, key, self._last)

    Pages.foot = foot[:80]
    os.makedirs(os.path.dirname(os.path.abspath(a.output)), exist_ok=True)
    Doc(a.output, pagesize=size, leftMargin=margin, rightMargin=margin, topMargin=0.85 * inch, bottomMargin=0.95 * inch, title=title,
        author=a.author, creator="pdf-tools").build(story, canvasmaker=Pages)
    print(f"Saved {a.output}: {len(P.open_pdf(a.output))} pages, title '{title}'")
