#!/usr/bin/env python3
"""One command for everyday PDF jobs. Run `python3 pdf.py --help`, or `python3 pdf.py COMMAND --help`.

First time on a computer: `python3 pdf.py setup`. It makes a private Python environment for this
skill, and every later run uses it by itself. Page numbers start at 1. Input files are never changed.
"""
import argparse, csv, io, json, os, re, shutil, subprocess, sys, tempfile, unicodedata

VENV = os.path.join(os.path.expanduser("~"), ".cache", "pdf-tools-venv")
PACKAGES = ["pymupdf>=1.26,<3", "reportlab>=4,<6"]


def venv_python():
    return os.path.join(VENV, "Scripts", "python.exe") if os.name == "nt" else os.path.join(VENV, "bin", "python")


def setup():
    if not os.path.exists(venv_python()):
        import venv
        venv.create(VENV, with_pip=True)
    subprocess.check_call([venv_python(), "-m", "pip", "install", "-q", "--disable-pip-version-check", *PACKAGES])
    print("Ready. Python packages: ok.")
    print("Reading scans: " + ("ok." if shutil.which("tesseract") else
          "the tesseract program is missing. Only scans need it. Ubuntu: sudo apt install tesseract-ocr. "
          "Mac: brew install tesseract. Windows: winget install UB-Mannheim.TesseractOCR. Termux: pkg install tesseract."))


if __name__ == "__main__" and sys.argv[1:2] == ["setup"]:
    setup()
    sys.exit(0)
try:
    import pymupdf
except ImportError:
    if os.path.exists(venv_python()) and os.path.realpath(sys.prefix) != os.path.realpath(VENV):
        sys.exit(subprocess.call([venv_python(), os.path.abspath(__file__), *sys.argv[1:]]))
    sys.exit("One thing is missing. Run this first, then try again:\n  python3 " + os.path.abspath(__file__) + " setup")

pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8")


# ---------------------------------------------------------------- basics

def die(msg):
    sys.exit("STOPPED: " + msg)


def open_pdf(path, password=None):
    if not os.path.exists(path):
        die(f"there is no file called {path}")
    try:
        doc = pymupdf.open(path)
    except Exception as e:
        die(f"{path} could not be opened as a PDF ({e})")
    if not doc.is_pdf:
        die(f"{path} is not a PDF")
    if not doc.needs_pass and not len(doc):
        die(f"{path} is damaged: no pages can be read from it")
    if doc.needs_pass and not doc.authenticate(password or ""):
        die(f"{path} needs a password. Ask the user for it, then add --password")
    if lift_comments(doc):
        name, doc = doc.name, pymupdf.open("pdf", doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE))
        SOURCE.append(os.path.abspath(name))
    return doc


SOURCE = []                                                # inputs that were re-read from memory, so they can't be overwritten either


def lift_comments(doc):
    """Some programs write comments and links straight into the page, where this library can't see them. Give each its own object."""
    mu, changed = pymupdf.mupdf, False
    try:
        raw = pymupdf._as_pdf_document(doc)
        for i in range(len(doc)):
            page = mu.pdf_lookup_page_obj(raw, i)
            arr = mu.pdf_dict_gets(page, "Annots")
            for k in range(mu.pdf_array_len(arr)):
                item = mu.pdf_array_get(arr, k)
                if mu.pdf_is_dict(item) and not mu.pdf_is_indirect(item):
                    mu.pdf_array_put(arr, k, mu.pdf_add_object(raw, item))
                    changed = True
    except Exception:
        pass
    return changed


def is_locked(path):
    """Opens freely, but its owner set limits on editing or copying."""
    d = pymupdf.open(path)
    return bool(d.metadata and d.metadata.get("encryption")) and not d.needs_pass


def save(doc, out, **kw):
    folder = os.path.dirname(os.path.abspath(out))
    os.makedirs(folder, exist_ok=True)
    if os.path.abspath(out) in SOURCE or (doc.name and os.path.abspath(doc.name) == os.path.abspath(out)):
        die("the output would overwrite the input. Give -o another name")
    opts = dict(garbage=3, deflate=True, encryption=pymupdf.PDF_ENCRYPT_NONE)
    opts.update(kw)
    doc.save(out, **opts)
    print(f"Saved {out} ({len(doc)} page{'s' if len(doc) != 1 else ''}, {os.path.getsize(out) / 1e6:.2f} MB)")


def parse_pages(spec, count):
    if not spec:
        return list(range(count))
    out = []
    for part in spec.split(","):
        m = re.fullmatch(r"\s*(\d*)\s*(-?)\s*(\d*)\s*", part)
        if not m or not (m[1] or m[3]):
            die(f"can't read the page list '{spec}'. Write it like 1-3,5,8-")
        a = int(m[1] or 1)
        b = int(m[3] or count) if m[2] else a
        if not (1 <= a <= count and 1 <= b <= count):
            die(f"'{part}' is outside this file, which has {count} pages")
        out += range(a - 1, b) if a <= b else range(a - 1, b - 2, -1)
    return out


def words_of(page):
    """Words as (x0, y0, x1, y1, text), measured on the page the way a person sees it."""
    m = page.rotation_matrix
    out = []
    for w in page.get_text("words"):
        r = (pymupdf.Rect(w[:4]) * m).normalize()
        out.append((r.x0, r.y0, r.x1, r.y1, w[4]))
    return out


def page_text(page):
    return page.get_text().strip()


def image_cover(page):
    area = abs(page.rect.get_area()) or 1
    try:
        return min(1.0, sum(abs((pymupdf.Rect(i["bbox"]) & (page.rect * page.derotation_matrix)).get_area())
                            for i in page.get_image_info()) / area)
    except Exception:
        return 0.0


def bad_letters(text):
    """Share of characters that are not real text: a broken font map gives these."""
    if not text:
        return 0.0
    return sum(c == "\ufffd" or unicodedata.category(c) in ("Co", "Cn") or (ord(c) < 32 and c not in "\n\t\r")
               for c in text) / len(text)


def needs_ocr(page):
    t = page_text(page)
    return (len(t) < 25 and image_cover(page) > 0.3) or bad_letters(t) > 0.2


def png(page, dpi):
    return page.get_pixmap(dpi=dpi, alpha=False).tobytes("png")


# ---------------------------------------------------------------- reading scans

def tesseract(img, *args, lang="eng"):
    if not shutil.which("tesseract"):
        die("this page is a scan, and the tesseract program that reads scans is missing. Run `pdf.py setup` to see "
            "how to install it. If you can look at pictures, `pdf.py look FILE --images DIR` makes one for each page")
    env = {**os.environ, "OMP_THREAD_LIMIT": "2"}
    r = subprocess.run(["tesseract", "-", "-", *args] if args[:2] == ("--psm", "0") else
                       ["tesseract", "-", "-", "-l", lang, *args], input=img, capture_output=True, env=env)
    return r


def turn_needed(page):
    """How far to turn a scanned page clockwise so that it reads upright: 0, 90, 180 or 270."""
    out = tesseract(png(page, 150), "--psm", "0").stdout.decode("utf-8", "replace")
    deg = re.search(r"Rotate: (\d+)", out)
    conf = re.search(r"Orientation confidence: ([\d.]+)", out)
    return int(deg[1]) if deg and conf and float(conf[1]) >= 2 else 0


def ocr_words(page, lang="eng", dpi=300, psm="6"):
    """Words on a scanned page as (x0, y0, x1, y1, text, confidence)."""
    out = tesseract(png(page, dpi), "--psm", psm, "--dpi", str(dpi), "tsv", lang=lang).stdout.decode("utf-8", "replace")
    k, res, rows = 72 / dpi, [], {}
    for line in out.splitlines()[1:]:
        c = line.split("\t")
        if len(c) >= 12 and c[11].strip() and float(c[10]) >= 0:
            x, y, w, h = (int(v) * k for v in c[6:10])
            res.append((x, y, x + w, y + h, c[11].strip(), float(c[10])))
            rows.setdefault(tuple(c[2:5]), []).append(res[-1])
    return res, rows


def level(words, rows):
    """Take out the slight tilt of a scan, so that words on one printed line share one height."""
    tilt = sorted((r[-1][3] - r[0][3]) / (r[-1][0] - r[0][0]) for r in rows.values() if len(r) > 1 and r[-1][0] - r[0][0] > 100)
    if not tilt:
        return words
    t = tilt[len(tilt) // 2]
    return [(w[0], w[1] - t * w[0], w[2], w[3] - t * w[0], *w[4:]) for w in words]


def upright(page):
    t = turn_needed(page)
    if t:
        page.set_rotation((page.rotation + t) % 360)
    return t


def group_lines(words):
    """Words grouped into lines, top to bottom and left to right."""
    lines = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        mid, h = (w[1] + w[3]) / 2, w[3] - w[1]
        for ln in reversed(lines[-4:]):
            if abs(ln["mid"] - mid) < max(3.0, min(h, ln["h"]) * 0.5):
                ln["w"].append(w)
                n = len(ln["w"])
                ln["mid"] += (mid - ln["mid"]) / n
                ln["h"] += (h - ln["h"]) / n
                break
        else:
            lines.append({"mid": mid, "h": h, "w": [w]})
    lines.sort(key=lambda ln: ln["mid"])
    for ln in lines:
        ln["w"].sort(key=lambda w: w[0])
    return lines


def laid_out(words, width):
    """Plain text that keeps columns lined up."""
    if not words:
        return ""
    chars = [(w[2] - w[0]) / len(w[4]) for w in words if len(w[4]) > 1]
    cw = max(2.5, sorted(chars)[len(chars) // 3] if chars else 5)
    left, out, last = min(w[0] for w in words), [], None
    for ln in group_lines(words):
        if last and ln["mid"] - last > 1.9 * ln["h"]:
            out.append("")
        last, s, end = ln["mid"], "", None
        for w in ln["w"]:
            col = int((w[0] - left) / cw)
            wide = end is not None and w[0] - end > 1.6 * cw
            s = s.ljust(col) if (wide or not s) and col > len(s) else s
            s += ("  " if wide and not s.endswith("  ") else " " if s.strip() and not s.endswith(" ") else "") + w[4]
            end = w[2]
        out.append(s.rstrip())
    return "\n".join(out)


def get_words(page, lang="eng"):
    """(words, note). Reads the page's own text, or the picture when there is none."""
    if not needs_ocr(page):
        return words_of(page), ""
    t = upright(page)
    w = level(*ocr_words(page, lang))
    low = [x[4] for x in w if x[5] < 60]
    note = "read from a scan" + (f", turned {t} degrees" if t else "")
    if low:
        note += f"; check these against the picture: {' '.join(low[:15])}"
    return [x[:5] for x in w], note


# ---------------------------------------------------------------- fonts

FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", "/system/fonts", "/Library/Fonts", "/System/Library/Fonts",
             os.path.expanduser("~/Library/Fonts"), os.path.expanduser("~/.fonts"),
             os.path.expanduser("~/.local/share/fonts"), os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"),
             os.path.join(os.environ.get("PREFIX", "/nonexistent"), "share", "fonts")]
_fonts = None


def font_files():
    """{lowercase name without spaces: path} for every .ttf and .otf on the computer."""
    global _fonts
    if _fonts is None:
        _fonts = {}
        for d in FONT_DIRS:
            for root, _, names in os.walk(d):
                for n in sorted(names):
                    if n.lower().endswith((".ttf", ".otf")):
                        _fonts.setdefault(re.sub(r"[\s_-]", "", n[:-4]).lower(), os.path.join(root, n))
    return _fonts


SANS = ["liberationsans", "arial", "notosans", "roboto", "opensans", "helveticaneue", "segoeui", "dejavusans"]
SERIF = ["liberationserif", "timesnewroman", "times", "notoserif", "dejavuserif", "georgia"]
LAST = ["dejavusans", "arialunicode", "seguisym", "notosanssymbols", "notosanssymbols2", "freesans", "freeserif", "unifont"]


def style_names(base, bold, italic):
    if bold and italic:
        ends = ["bolditalic", "boldoblique", "bi", "z"]
    elif bold:
        ends = ["bold", "bd", "b"]
    elif italic:
        ends = ["italic", "oblique", "i"]
    else:
        ends = ["regular", "", "roman", "book"]
    return [base + e for e in ends]


def covers(font, text):
    return all(c in "\n\r\t " or font.has_glyph(ord(c)) for c in text)


def find_font(text, name="", bold=False, italic=False, serif=False):
    """(font, exact): the named font when this computer has it, else the nearest one that has every letter."""
    files = font_files()
    base = re.sub(r"^[A-Z]{6}\+", "", name or "")
    bold = bold or bool(re.search("bold|black|heavy|semibold", base, re.I))
    italic = italic or bool(re.search("italic|oblique", base, re.I))
    stem = re.sub(r"[\s,_-]|bold|italic|oblique|regular|psmt|mt$|ps$|roman$", "", base, flags=re.I).lower()
    alias = {"helvetica": ["arial", "liberationsans"], "arial": ["liberationsans"], "times": ["timesnewroman", "liberationserif"],
             "timesnew": ["timesnewroman", "liberationserif"], "timesnewroman": ["liberationserif"], "calibri": ["carlito"],
             "cambria": ["caladea"], "courier": ["couriernew", "liberationmono"], "couriernew": ["liberationmono"]}
    exact = [stem] + alias.get(stem, []) if stem else []
    builtin = {"helvetica": "helv", "times": "tiro", "courier": "cour"}.get(stem)
    if builtin and all(ord(c) < 256 for c in text):
        code = {"helv": ["helv", "hebo", "heit", "hebi"], "tiro": ["tiro", "tibo", "tiit", "tibi"],
                "cour": ["cour", "cobo", "coit", "cobi"]}[builtin][bold + 2 * italic]
        return pymupdf.Font(code), True
    serif = serif or bool(re.search("times|serif|roman|georgia|garamond|cambria|book", base, re.I) and not re.search("sans", base, re.I))
    order = [(n, True) for n in exact] + [(n, False) for n in ((SERIF if serif else SANS) + LAST)]
    for n, ex in order:
        for key in style_names(n, bold, italic) + ([] if ex else style_names(n, False, False)):
            if key in files:
                try:
                    f = pymupdf.Font(fontfile=files[key])
                except Exception:
                    continue
                if covers(f, text):
                    return f, ex
    for code in ("helv", "cjk"):
        f = pymupdf.Font(code)
        if covers(f, text) and (code != "helv" or all(ord(c) < 256 for c in text)):
            return f, False
    missing = sorted({c for c in text if not c.isspace() and not pymupdf.Font("cjk").has_glyph(ord(c))})
    die(f"no font on this computer has these letters: {' '.join(missing) or text[:40]}. Install one that does, such as Noto Sans")


# ---------------------------------------------------------------- look

def cmd_look(a):
    doc = open_pdf(a.file, a.password)
    tips = []
    print(f"{a.file}: {len(doc)} pages, {os.path.getsize(a.file) / 1e6:.2f} MB, title: {doc.metadata.get('title') or '(none)'}")
    if is_locked(a.file):
        tips.append("The owner locked this file against editing or copying. It opens without a password, and a new copy won't "
                    "have the lock. Tell the user that.")
    scans, blank = [], []
    for i, p in enumerate(doc):
        t, bits = page_text(p), []
        if p.rotation:
            bits.append(f"stored sideways ({p.rotation})")
        if needs_ocr(p):
            scans.append(i + 1)
            bits.append("SCAN: a picture, no text in it" if len(t) < 25 else "BROKEN TEXT: copies out as nonsense")
        elif not t and not p.get_images() and not p.get_drawings() and not list(p.widgets()):
            blank.append(i + 1)
            bits.append("BLANK")
        else:
            bits.append(f"{len(t)} letters")
        n = len(list(p.widgets()))
        bits += [f"{n} form fields"] * bool(n)
        n = len(p.get_images())
        bits += [f"{n} pictures"] * bool(n)
        n = [x.type[1] for x in p.annots()]
        bits += [f"{len(n)} comments or marks"] * bool(n)
        first = next((ln.strip() for ln in t.splitlines() if ln.strip()), "")
        print(f"  page {i + 1}: {p.rect.width:.0f} x {p.rect.height:.0f} pt, {', '.join(bits)}" + (f' | "{first[:60]}"' if first else ""))
    if scans:
        tips.append(f"Scanned pages: {scans}. Ordinary text tools skip them without a word. `text` and `table` here read them, "
                    "and `ocr` makes them searchable.")
    if blank:
        tips.append(f"Blank pages: {blank}.")
    if doc.is_form_pdf:
        tips.append("It has real form fields. Use `form`, then `fill`.")
    toc = doc.get_toc()
    if toc:
        print("  bookmarks: " + "; ".join(f"{t} (page {p})" for _, t, p in toc[:25]))
    if doc.embfile_count():
        tips.append(f"Files are attached inside: {', '.join(doc.embfile_names())}.")
    for t in tips:
        print("NOTE:", t)
    if a.images:
        pictures(doc, a.images, a.dpi, parse_pages(a.pages, len(doc)))


def pictures(doc, folder, dpi, pages):
    os.makedirs(folder, exist_ok=True)
    for i in pages:
        path = os.path.join(folder, f"page-{i + 1}.png")
        doc[i].get_pixmap(dpi=dpi, alpha=False).save(path)
        print("picture:", path)


# ---------------------------------------------------------------- text and tables

def cmd_text(a):
    doc = open_pdf(a.file, a.password)
    out = []
    for i in parse_pages(a.pages, len(doc)):
        words, note = get_words(doc[i], a.lang)
        body = laid_out(words, doc[i].rect.width) if note or not a.plain else doc[i].get_text(sort=True).rstrip()
        out.append(f"=== page {i + 1}{' (' + note + ')' if note else ''} ===\n{body}\n")
    if a.output:
        with open(a.output, "w", encoding="utf-8") as fh:
            fh.write("\n".join(out))
        print("Saved", a.output)
    else:
        print("\n".join(out))


def chunks(line, gap):
    """Words on one line joined into pieces wherever the space between them is small."""
    out = []
    for w in line["w"]:
        if out and w[0] - out[-1][2] < gap:
            out[-1][2] = w[2]
            out[-1][4] += " " + w[4]
        else:
            out.append([w[0], w[1], w[2], w[3], w[4]])
    return out


def cmd_table(a):
    doc = open_pdf(a.file, a.password)
    names = [c.strip() for c in a.columns.split(",")]
    key = lambda s: re.sub(r"\W", "", s).lower()
    head, rows, notes = None, [], []
    for i in parse_pages(a.pages, len(doc)):
        words, note = get_words(doc[i], a.lang)
        if note:
            notes.append(f"page {i + 1} was {note}")
        lines, start = group_lines(words), 0
        for n, ln in enumerate(lines):
            parts, spots, k = chunks(ln, 0.45 * ln["h"]), [], 0
            for name in names:
                while k < len(parts) and key(name) not in key(parts[k][4]):
                    k += 1
                if k == len(parts):
                    break
                spots.append(parts[k])
                if len(key(parts[k][4])) <= len(key(name)) + 2:
                    k += 1
            if len(spots) == len(names) and len({id(s) for s in spots}) == len(names):
                head, start = [(s[0], s[2]) for s in spots], n + 1
                break
        if head is None:
            continue
        prev, mids = None, [ln["mid"] for ln in lines[start:]]
        steps = sorted(b - a_ for a_, b in zip(mids, mids[1:]))
        step = steps[len(steps) // 2] if steps else 0
        for ln in lines[start:]:
            cells = [""] * len(names)
            for c in chunks(ln, 0.75 * ln["h"]):
                far = [min(abs(c[0] - h0), abs(c[2] - h1), abs((c[0] + c[2]) / 2 - (h0 + h1) / 2)) if not (c[0] < h1 and c[2] > h0)
                       else min(abs(c[0] - h0), abs(c[2] - h1)) * 0.3 for h0, h1 in head]
                j = far.index(min(far))
                cells[j] = (cells[j] + " " + c[4]).strip()
            filled = [j for j, v in enumerate(cells) if v]
            if prev is not None and len(filled) == 1 and filled[0] != 0 and not re.fullmatch(r"[\d$().,% -]+", cells[filled[0]]) \
                    and ln["mid"] - prev["mid"] < max(0.75 * step, 1.3 * max(ln["h"], prev["h"])) and rows[-1][filled[0]]:
                rows[-1][filled[0]] += " " + cells[filled[0]]
            else:
                rows.append(cells)
            prev = ln
    if head is None:
        die(f"no line has all of these headings: {', '.join(names)}. Run `text` and copy the headings exactly as the page shows them")
    with open(a.output, "w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows([names] + rows)
    print(f"Saved {a.output}: {len(rows)} rows, just as printed, with any totals and carried-over lines still in")
    odd = [r for r in rows if not r[0] or sum(1 for c in r if c) < len(names)]
    if odd:
        print(f"{len(odd)} rows have an empty cell. Decide whether each is a real row:")
        for r in odd[:20]:
            print("  ", r)
    for n in notes:
        print("NOTE:", n)


# ---------------------------------------------------------------- scans to searchable

def cmd_ocr(a):
    doc = open_pdf(a.file, a.password)
    done = 0
    for i in parse_pages(a.pages, len(doc)):
        p = doc[i]
        if not needs_ocr(p) and not a.force:
            continue
        t = upright(p)
        dpi = 300
        r = subprocess.run(["tesseract", "-", "-", "-l", a.lang, "--dpi", str(dpi), "-c", "textonly_pdf=1", "pdf"],
                           input=png(p, dpi), capture_output=True, env={**os.environ, "OMP_THREAD_LIMIT": "2"}) \
            if shutil.which("tesseract") else tesseract(b"")
        if r.returncode:
            die("tesseract failed: " + r.stderr.decode("utf-8", "replace")[-300:])
        layer = pymupdf.open("pdf", r.stdout)
        p.show_pdf_page((p.rect * p.derotation_matrix).normalize(), layer, 0, rotate=p.rotation, keep_proportion=False)
        done += 1
        print(f"page {i + 1}: {len(layer[0].get_text('words'))} words added" + (f", turned {t} degrees so it reads upright" if t else ""))
    if not done:
        print("Every page already has text. Nothing to do; add --force to read them anyway.")
    save(doc, a.output)


# ---------------------------------------------------------------- merge, split, shrink, lock

def cmd_merge(a):
    out, toc, seen = pymupdf.open(), [], set()
    for item in a.files:
        path, pages = item, None
        m = re.fullmatch(r"(.+\.pdf):([\d,\s-]+)", item, re.I)
        if m and not os.path.exists(item):
            path, pages = m[1], m[2]
        src = open_pdf(path)
        if is_locked(path):
            print(f"NOTE: {path} was locked by its owner against editing. The joined file has no lock. Tell the user.")
        if src.get_ocgs():
            print(f"NOTE: {path} has layers that can be switched on and off. Joining shows them all. Look at the result.")
        total = len(src)
        pick = parse_pages(pages, total)
        marks = [m for m in src.get_toc()]
        titled = (src.metadata.get("title") or "").strip()
        first = next((ln.strip() for ln in src[pick[0]].get_text().splitlines() if ln.strip()), "")
        if pick != list(range(total)):
            src.select(pick)
        src = pymupdf.open("pdf", src.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE, garbage=1))
        # two forms that use the same field names would overwrite each other, so give clashes a new name
        names = {}
        for p in src:
            for w in p.widgets():
                names.setdefault(w.field_name, []).append(w.xref)
        clash = {n for n in names if n in seen}
        if clash:
            stem = re.sub(r"\W+", "_", os.path.splitext(os.path.basename(path))[0])
            for x in form_roots(src):
                kind, val = src.xref_get_key(x, "T")
                if kind == "string":
                    src.xref_set_key(x, "T", pymupdf.get_pdf_str(f"{stem}.{val}".replace(".", "_")))
            print(f"NOTE: {path} had form fields with the same names as an earlier file. Its fields were renamed so both keep their answers.")
        seen |= {w.field_name for p in src for w in p.widgets()}
        at = len(out)
        out.insert_pdf(src, final=1 if item is a.files[-1] else 0)
        if marks:
            low = min(m[0] for m in marks)
            for lvl, title, pg in marks:
                if pg - 1 in pick:
                    toc.append([lvl - low + 1, title, at + pick.index(pg - 1) + 1])
        else:
            nice = titled if titled and not re.search(r"untitled|anonymous|\.(docx?|pdf|indd)$", titled, re.I) else first
            toc.append([1, (nice or os.path.splitext(os.path.basename(path))[0])[:80], at + 1])
    if toc:
        toc[0][0] = 1
        for k in range(1, len(toc)):
            toc[k][0] = min(toc[k][0], toc[k - 1][0] + 1)
        out.set_toc(toc)
        print("Bookmarks: " + "; ".join(f"{t} (page {p})" for _, t, p in toc))
    save(out, a.output)


def form_roots(doc):
    kind, val = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
    if kind == "xref":
        kind, val = doc.xref_get_key(int(val.split()[0]), "Fields")
    elif kind == "dict":
        kind, val = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/Fields")
    if kind == "xref":
        val = doc.xref_object(int(val.split()[0]))
    return [int(x) for x in re.findall(r"(\d+) 0 R", val or "")]


def slug(s):
    s = unicodedata.normalize("NFKD", s.replace("ł", "l").replace("Ł", "L").replace("ø", "o").replace("Ø", "O"))
    return re.sub(r"[^a-z0-9]+", "-", "".join(c for c in s if not unicodedata.combining(c)).lower()).strip("-") or "part"


def cmd_split(a):
    doc, parts = open_pdf(a.file, a.password), []
    n = len(doc)
    if a.by:
        for i, p in enumerate(doc):
            text = laid_out(get_words(p, a.lang)[0], p.rect.width)
            m = re.search(a.by, text, re.M)
            if m:
                parts.append([slug(m[1] if m.groups() else m[0]), [i]])
            elif parts:
                parts[-1][1].append(i)
            else:
                die(f"page 1 doesn't match '{a.by}', so its name is unknown. Run `text` and look at how the page is worded")
        merged = {}
        for name, pg in parts:
            merged.setdefault(name, []).extend(pg)
        parts = list(merged.items())
    elif a.every:
        parts = [(f"{slug(os.path.splitext(os.path.basename(a.file))[0])}-{k // a.every + 1}", list(range(k, min(k + a.every, n))))
                 for k in range(0, n, a.every)]
    elif a.parts:
        for x in a.parts:
            name, _, pg = x.partition("=")
            if not pg:
                die("write each part like cover=1 or chapter-1=2-9")
            parts.append((name, parse_pages(pg, n)))
    else:
        die("say how to split: --by 'Name: (.+)', --every 5, or --parts cover=1 rest=2-")
    used = []
    for name, pages in parts:
        d = open_pdf(a.file, a.password)
        d.select(pages)
        print(f"pages {[p + 1 for p in pages]}: ", end="")
        save(d, os.path.join(a.output, name + ".pdf"), garbage=4)
        used += pages
    left = [p + 1 for p in range(n) if p not in used]
    if left:
        print(f"NOTE: these pages went nowhere: {left}")


def cmd_shrink(a):
    limit, start = a.max_mb * 1e6, os.path.getsize(a.file)
    for dpi, q in ((None, None), (220, 85), (180, 80), (150, 75), (130, 70), (110, 65), (96, 60), (72, 50)):
        doc = open_pdf(a.file, a.password)
        if dpi:
            doc.rewrite_images(dpi_threshold=dpi + 10, dpi_target=dpi, quality=q)
        data = doc.tobytes(garbage=4, deflate=True, use_objstms=1, encryption=pymupdf.PDF_ENCRYPT_NONE)
        if len(data) < limit:
            os.makedirs(os.path.dirname(os.path.abspath(a.output)), exist_ok=True)
            with open(a.output, "wb") as fh:
                fh.write(data)
            print(f"Saved {a.output}: {start / 1e6:.1f} MB down to {len(data) / 1e6:.2f} MB" +
                  (f", pictures at {dpi} dots per inch" if dpi else ", pictures untouched"))
            if dpi and dpi < 130:
                print("NOTE: the pictures lost a lot of detail. Look at them, and tell the user.")
            return
    die(f"even at the lowest quality it is {len(data) / 1e6:.1f} MB. Split it, or ask for a higher limit")


def cmd_lock(a):
    doc = open_pdf(a.file, a.password)
    if a.remove:
        save(doc, a.output)
    else:
        if not a.set:
            die("give the new password with --set, or use --remove")
        save(doc, a.output, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=a.set, owner_pw=a.set)
        print("It now asks for the password to open.")






def later(module, name):
    """Load a helper file only when its command runs."""
    def run(a):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        getattr(__import__(module), name)(a)
    return run


cmd_form, cmd_fill = later("pdf_forms", "cmd_form"), later("pdf_forms", "cmd_fill")
cmd_replace, cmd_redact = later("pdf_change", "cmd_replace"), later("pdf_change", "cmd_redact")
cmd_check, cmd_make = later("pdf_change", "cmd_check"), later("pdf_make", "build")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND")

    def add(name, fn, help_, out=None, pages=False, lang=False):
        c = s.add_parser(name, help=help_, description=help_)
        c.set_defaults(fn=fn)
        if name not in ("merge", "make"):
            c.add_argument("file")
            c.add_argument("--password", help="password that opens the file")
        if out:
            c.add_argument("-o", "--output", required=out != "optional", help="where to save")
        if pages:
            c.add_argument("--pages", help="for example 1-3,5,8-")
        if lang:
            c.add_argument("--lang", default="eng", help="language of a scan, for example eng, deu or eng+rus")
        return c

    s.add_parser("setup", help="get this computer ready (once)")
    c = add("look", cmd_look, "what is in the file: page sizes, scans, blanks, fields, bookmarks, locks", pages=True)
    c.add_argument("--images", metavar="DIR", help="also save a picture of each page here")
    c.add_argument("--dpi", type=int, default=100)
    c = add("text", cmd_text, "read the text with columns lined up; reads scanned pages too", out="optional", pages=True, lang=True)
    c.add_argument("--plain", action="store_true", help="don't line up columns")
    c = add("table", cmd_table, "copy a table that runs over one or more pages into a CSV file", out=True, pages=True, lang=True)
    c.add_argument("--columns", required=True, help='the headings as printed, for example "Date,Description,Amount"')
    c = add("ocr", cmd_ocr, "make scanned pages searchable and upright, looking the same", out=True, pages=True, lang=True)
    c.add_argument("--force", action="store_true", help="also read pages that already have text")
    c = add("merge", cmd_merge, "join files, keeping bookmarks, links and filled forms", out=True)
    c.add_argument("files", nargs="+", help="a.pdf b.pdf, or a.pdf:1-2,4- for some of its pages")
    c = add("split", cmd_split, "cut one file into several, saved in the folder given with -o", out=True, lang=True)
    c.add_argument("--by", help="start a new file where this pattern shows; its (group) names the file")
    c.add_argument("--every", type=int, help="a new file every N pages")
    c.add_argument("--parts", nargs="+", help="cover=1 body=2-9")
    c = add("shrink", cmd_shrink, "make the file smaller than a limit", out=True)
    c.add_argument("--max-mb", type=float, default=5)
    c = add("lock", cmd_lock, "set or remove a password", out=True)
    c.add_argument("--set", metavar="PASSWORD")
    c.add_argument("--remove", action="store_true")
    c = add("form", cmd_form, "list every place to write in a form, with its label", pages=True)
    c.add_argument("--json", metavar="FILE", help="also save a blank answers file to edit")
    c.add_argument("--images", metavar="DIR", help="also save pictures with each place marked by its name")
    c = add("fill", cmd_fill, "write answers into a form, with or without real fields", out=True)
    c.add_argument("answers", help='JSON file: {"name from the form command": "answer", "a checkbox": true}')
    c.add_argument("--flatten", action="store_true", help="turn the answers into fixed print")
    c.add_argument("--allow-long", action="store_true", help="lift a field's letter limit (fine on paper)")
    c.add_argument("--size", type=float, default=10, help="largest letter size for forms without fields")
    c = add("replace", cmd_replace, "change wording in place, same font and position", out=True, pages=True)
    c.add_argument("changes", nargs="+", help='pairs: "old words" "new words" "old 2" "new 2"')
    c = add("redact", cmd_redact, "black out words and delete them from the whole file, pictures and hidden parts too", out=True, lang=True)
    c.add_argument("words", nargs="+", help="each exact thing to remove")
    c.add_argument("--box", nargs="+", default=[], metavar="PAGE:X0,Y0,X1,Y1", help="also black out these areas")
    c = add("make", cmd_make, "turn a Markdown file into a clean PDF", out=True)
    c.add_argument("source")
    c.add_argument("--title")
    c.add_argument("--author", default="")
    c.add_argument("--size", choices=["letter", "a4"], default="letter")
    c.add_argument("--landscape", action="store_true")
    c.add_argument("--color", default="#1F4E5F", help="heading color")
    c = add("check", cmd_check, "test a finished PDF and save pictures of it", pages=True)
    c.add_argument("--against", metavar="ORIGINAL", help="show what changed from this file")
    c.add_argument("--gone", nargs="+", default=[], help="words that must not be anywhere in the file")
    c.add_argument("--images", metavar="DIR")
    a = p.parse_args()
    try:
        a.fn(a)
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except (pymupdf.mupdf.FzErrorBase, IndexError, ValueError, AssertionError, RuntimeError) as e:
        if os.environ.get("PDF_TOOLS_DEBUG"):
            raise
        die(f"this file has something in it that this tool can't handle ({type(e).__name__}: {str(e)[:150]}). It may be damaged. "
            "If qpdf is installed, `qpdf broken.pdf repaired.pdf` often fixes that; then try again")


if __name__ == "__main__":
    sys.modules["pdf"] = sys.modules["__main__"]
    main()
