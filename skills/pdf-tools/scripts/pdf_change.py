"""Change wording, black things out for good, and check a finished file."""
import io, json, os, re, subprocess
import pymupdf
import pdf as P

SQUASH = re.compile(r"[\s\-\u00ad\u2010-\u2015\u2212]+")
squash = lambda s: SQUASH.sub("", s).lower()


def letters(page):
    """Lines of the page as lists of spans, each with its letters and their exact places."""
    out = []
    for b in page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_PRESERVE_LIGATURES)["blocks"]:
        for ln in b.get("lines", []):
            out.append(ln)
    return out


# ---------------------------------------------------------------- replace

def span_font(doc, page, span, text):
    """(font, same): the file's own font if it has every letter needed, else the same font from this computer."""
    name = span["font"]
    for f in page.get_fonts(full=True):
        if re.sub(r"^[A-Z]{6}\+", "", f[3]) == re.sub(r"^[A-Z]{6}\+", "", name):
            try:
                buf = doc.extract_font(f[0])[3]
                if buf:
                    font = pymupdf.Font(fontbuffer=buf)
                    if P.covers(font, text) and all(font.glyph_advance(ord(c)) > 0 for c in text if not c.isspace()):
                        return font, True
            except Exception:
                pass
    fl = span["flags"]
    return P.find_font(text, name, bold=bool(fl & 16), italic=bool(fl & 2), serif=bool(fl & 4))


def cmd_replace(a):
    if len(a.changes) % 2:
        P.die('give pairs: "old words" "new words"')
    pairs = list(zip(a.changes[::2], a.changes[1::2]))
    doc, count = P.open_pdf(a.file, a.password), {o: 0 for o, _ in pairs}
    if P.is_locked(a.file):
        print("NOTE: the owner locked this file against editing. The changed copy has no lock. Tell the user.")
    for i in P.parse_pages(a.pages, len(doc)):
        page = doc[i]
        jobs = []
        for ln in letters(page):
            chars = [(c, s) for s in ln["spans"] for c in s["chars"]]
            text = "".join(c["c"] for c, _ in chars)
            hits = []
            for old, new in pairs:
                at = text.find(old)
                while at >= 0:
                    if not any(h[0] < at + len(old) and at < h[1] for h in hits):
                        hits.append((at, at + len(old), new, old))
                    at = text.find(old, at + len(old))
            if not hits:
                continue
            hits.sort()
            for h in hits:
                count[h[3]] += 1
            if abs(ln["dir"][1]) > 0.01 or ln["dir"][0] < 0:
                P.die(f"page {i + 1}: '{text[:40]}' runs sideways. Change it in the program that made the PDF")
            # rewrite from the first change to the end of that stretch of text, so what follows moves along with it
            first, end = hits[0][0], hits[-1][1]
            while end < len(chars):
                c, s = chars[end]
                if c["bbox"][0] - chars[end - 1][0]["bbox"][2] > 1.5 * s["size"]:
                    break
                end += 1
            runs, k = [], first
            for at, to, new, _ in hits + [(end, end, None, None)]:
                while k < at:
                    if runs and runs[-1][1] is chars[k][1]:
                        runs[-1][0] += chars[k][0]["c"]
                    else:
                        runs.append([chars[k][0]["c"], chars[k][1]])
                    k += 1
                if new is not None:
                    if runs and runs[-1][1] is chars[at][1]:
                        runs[-1][0] += new
                    else:
                        runs.append([new, chars[at][1]])
                    k = to
            old_box = pymupdf.Rect(chars[first][0]["bbox"])
            for c, _ in chars[first:end]:
                old_box |= pymupdf.Rect(c["bbox"])
            jobs.append((runs, chars[first][0]["origin"], old_box, ln, text))
        fonts = [[(t, s, *span_font(doc, page, s, t)) for t, s in runs] for runs, *_ in jobs]
        for (_, origin, box, ln, text), runs in zip(jobs, fonts):
            wide = sum(f.text_length(t, s["size"]) for t, s, f, _ in runs)
            limit = page.cropbox.width - 18 if page.rotation in (0, 180) else page.cropbox.height - 18
            for w in page.get_text("words"):               # the next words on the same line
                if w[0] > box.x1 + 1 and w[1] < box.y1 - 2 and w[3] > box.y0 + 2:
                    limit = min(limit, w[0] - 4)
            if origin[0] + wide > limit + 0.5:
                P.die(f"page {i + 1}: the new wording is {origin[0] + wide - limit:.0f} points too long for its line ('{text[:50]}'). "
                      "Shorten it, or change the file it came from")
            for t, s, f, same in runs:
                if not same:
                    print(f"NOTE: page {i + 1}: the font {s['font']} isn't on this computer, so '{t[:40]}' uses {f.name}. Look at it.")
            mid, h = (box.y0 + box.y1) / 2, box.height
            page.add_redact_annot(pymupdf.Rect(box.x0 + 0.2, mid - h * 0.12, box.x1 - 0.2, mid + h * 0.12), fill=False, cross_out=False)
        if jobs:
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
            for (_, origin, *_), runs in zip(jobs, fonts):
                x = origin[0]
                for t, s, f, _ in runs:
                    c = s["color"]
                    tw = pymupdf.TextWriter(page.rect * page.derotation_matrix, color=((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255))
                    tw.append((x, origin[1]), t, font=f, fontsize=s["size"])
                    tw.write_text(page)
                    x += f.text_length(t, s["size"])
    for o, n in count.items():
        print(f"'{o}': changed in {n} place{'s' if n != 1 else ''}")
    zero = [o for o, n in count.items() if not n]
    if zero:
        P.die(f"nothing was saved. Not found: {zero}. The words must sit on one line and match exactly. Run `text --plain` to see them. "
              "Words inside a picture or a form field can't be changed this way")
    doc.subset_fonts()
    P.save(doc, a.output, garbage=4)
    left = [(o, i + 1) for i, p in enumerate(pymupdf.open(a.output)) for o in count if squash(o) in squash(p.get_text())
            and not any(squash(o) in squash(n) for _, n in pairs)]
    for o, i in left:
        print(f"NOTE: '{o}' is still on page {i}, probably split over two lines")
    if any(o in (doc.metadata.get("title") or "") for o in count):
        print("NOTE: the file's title still has the old words")


# ---------------------------------------------------------------- redact

def find_rects(items, needle):
    """items: (text, rect) in reading order. Rects of every match, even across a line break or a hyphen."""
    flat, where = "", []
    for t, r in items:
        s = squash(t)
        flat += s
        where += [r] * len(s)
    out, at = [], flat.find(needle)
    while at >= 0:
        group = []
        for r in where[at:at + len(needle)]:
            if group and abs(group[-1].y0 - r.y0) < 3 and r.x0 >= group[-1].x0 - 1:
                group[-1] |= r
            else:
                group.append(pymupdf.Rect(r))
        out += group
        at = flat.find(needle, at + 1)
    return out


def raw_text(path):
    """Everything readable inside the file: every stream, string and hidden part."""
    doc, out = pymupdf.open(path), []
    for x in range(1, doc.xref_length()):
        try:
            obj = doc.xref_object(x)
            out.append(obj)
            out += [bytes.fromhex(h).decode("utf-16-be" if h[:4].lower() == "feff" else "latin1", "replace")
                    for h in re.findall(r"<([0-9A-Fa-f]{6,})>", obj) if len(h) % 2 == 0]
            if doc.xref_is_stream(x) and "/Image" not in obj:
                out.append(doc.xref_stream(x).decode("latin1"))
        except Exception:
            pass
    out += [json.dumps(doc.metadata, ensure_ascii=False), doc.get_xml_metadata() or "", str(doc.get_toc())]
    for p in doc:
        out.append(p.get_text())
        out += [str(x.info) for x in p.annots()] + [str(w.field_value) for w in p.widgets()]
    return "\n".join(out)


def cmd_redact(a):
    doc = P.open_pdf(a.file, a.password)
    needles = {w: squash(w) for w in a.words}
    if any(len(n) < 3 for n in needles.values()):
        P.die("each thing to remove must have at least 3 letters or digits")
    count = {w: 0 for w in a.words}
    has = lambda s: any(n in squash(s or "") for n in needles.values())
    hidden = []
    for i, page in enumerate(doc):
        for an in list(page.annots()):
            if has(an.info.get("content")) or has(an.info.get("subject")) or has(an.info.get("title")):
                page.delete_annot(an)
                hidden.append(f"a comment on page {i + 1}")
        for w in list(page.widgets()):
            if has(str(w.field_value)):
                w.field_value = ""
                w.update()
                hidden.append(f"form field {w.field_name}")
        for l in page.get_links():
            if has(l.get("uri")):
                page.delete_link(l)
                hidden.append(f"a link on page {i + 1}")
        items = [(c["c"], pymupdf.Rect(c["bbox"])) for ln in letters(page) for s in ln["spans"] for c in s["chars"]]
        rects = []
        for w, n in needles.items():
            got = find_rects(items, n)
            count[w] += len(got)
            rects += got
        if page.get_images():
            m = page.derotation_matrix
            seen = [(x[4], pymupdf.Rect(x[:4])) for x in P.ocr_words(page, a.lang, psm="11")[0]] + [("", None)]
            for psm in ("11", "6"):
                ws = P.ocr_words(page, a.lang, psm=psm)[0]
                seen = [(ch, pymupdf.Rect(x[0] + (x[2] - x[0]) * k / len(x[4]), x[1], x[0] + (x[2] - x[0]) * (k + 1) / len(x[4]), x[3]))
                        for x in ws for k, ch in enumerate(x[4])]
                for w, n in needles.items():
                    for r in find_rects(seen, n):
                        r = ((r + (-2, -2, 2, 2)) * m).normalize()
                        if not any((r & q).get_area() > 0.5 * r.get_area() for q in rects):
                            rects.append(r)
                            count[w] += 1
        for b in a.box:
            m_ = re.fullmatch(r"(\d+):([\d.]+),([\d.]+),([\d.]+),([\d.]+)", b)
            if not m_:
                P.die("write --box as PAGE:LEFT,TOP,RIGHT,BOTTOM in points")
            if int(m_[1]) == i + 1:
                rects.append((pymupdf.Rect(*map(float, m_.groups()[1:])) * page.derotation_matrix).normalize())
        for r in rects:
            h = r.height
            page.add_redact_annot(r + (-0.5, h * 0.12 if h > 9 else 0, 0.5, -h * 0.06 if h > 9 else 0), fill=(0, 0, 0), cross_out=False)
        if rects:
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
    md = dict(doc.metadata)
    keep = {k: ("" if has(v) else v) for k, v in md.items() if k in ("title", "author", "subject", "keywords", "creator", "producer")}
    hidden += [f"the file's {k}" for k, v in md.items() if k in keep and has(v)]
    doc.set_metadata(keep)
    doc.del_xml_metadata()
    toc = doc.get_toc()
    if any(has(t[1]) for t in toc):
        doc.set_toc([[l, f"Page {p}" if has(t) else t, p] for l, t, p in toc])
        hidden.append("a bookmark")
    for n in list(doc.embfile_names()):
        print(f"NOTE: the attached file '{n}' was removed, because nothing inside it was checked")
        doc.embfile_del(n)
    P.save(doc, a.output, garbage=4, clean=True)
    for w, n in count.items():
        print(f"'{w}': blacked out in {n} place{'s' if n != 1 else ''}" + ("" if n else ". NOT FOUND on any page. Check the spelling"))
    if hidden:
        print("Also cleaned: " + ", ".join(hidden))
    print()
    verdict(a.output, a.words, a.lang)


def verdict(path, words, lang="eng"):
    """Look for the words again, everywhere, and for loose pieces of them."""
    raw, doc = squash(raw_text(path)), pymupdf.open(path)
    pages = []
    for i, p in enumerate(doc):
        t = p.get_text()
        if p.get_images() and P.shutil.which("tesseract"):
            t += "\n" + "\n".join(" ".join(w[4] for w in ln["w"]) for ln in P.group_lines(P.ocr_words(p, lang, psm="11")[0]))
        pages.append(t)
    ok = True
    for w in words:
        n = squash(w)
        if n in raw or any(n in squash(t) for t in pages):
            print(f"FAILED: '{w}' is still in the file")
            ok = False
    loose = {}
    for w in words:
        for bit in re.findall(r"[^\W\d_]{5,}|\d{4,}", w):
            for i, t in enumerate(pages):
                for ln in t.splitlines():
                    if bit.lower() in ln.lower():
                        loose.setdefault(bit, []).append(f"page {i + 1}: {ln.strip()[:80]}")
    for bit, where in loose.items():
        print(f"LOOK: part of it, '{bit}', still shows. {' | '.join(dict.fromkeys(where))}")
    if ok:
        print("Checked the whole saved file, hidden parts included: " + ("the exact words are gone." if loose else "the words are gone."))
    if loose:
        print("If those pieces should go too, run redact again on the ORIGINAL file with the longer list.")
    return ok


# ---------------------------------------------------------------- check

def cmd_check(a):
    doc, bad = P.open_pdf(a.file, a.password), []
    pages = P.parse_pages(a.pages, len(doc))
    print(f"{a.file}: {len(doc)} pages, {os.path.getsize(a.file) / 1e6:.2f} MB")
    for i in pages:
        p, t = doc[i], doc[i].get_text()
        r = p.rect
        off = [w for w in P.words_of(p) if w[0] < r.x0 - 1 or w[2] > r.x1 + 1 or w[1] < r.y0 - 1 or w[3] > r.y1 + 1]
        near = [w for w in P.words_of(p) if w not in off and (w[0] < 10 or w[2] > r.x1 - 10)]
        if off:
            bad.append(f"page {i + 1}: text runs off the page: {' '.join(w[4] for w in off[:8])}")
        if near:
            bad.append(f"page {i + 1}: text within 10 points of the paper's edge, where printers can't print: {' '.join(w[4] for w in near[:8])}")
        gone = sorted({c for c in t if c in "\ufffd\u25a0\u25a1"})
        if gone or P.bad_letters(t) > 0.01:
            bad.append(f"page {i + 1}: boxes or question marks where letters should be ({' '.join(gone)})")
        bad += missing_glyphs(p, i)
        ws = [w for ln in P.group_lines(P.words_of(p)) for w in zip(ln["w"], ln["w"][1:]) if w[0][2] - w[1][0] > 2.5]
        if ws:
            bad.append(f"page {i + 1}: words printed over each other: {'; '.join(x[4] + ' / ' + y[4] for x, y in ws[:5])}")
        if not t.strip() and not p.get_images() and not p.get_drawings():
            bad.append(f"page {i + 1} is blank")
    if a.against:
        compare(doc, P.open_pdf(a.against), pages)
    for b in bad:
        print("PROBLEM:", b)
    if a.gone:
        verdict(a.file, a.gone)
    if not bad:
        print("No problems found in the text. Look at the pictures too, if you can.")
    if a.images:
        P.pictures(doc, a.images, 100, pages)


def missing_glyphs(page, i):
    """Letters a font can't draw: the text is there, but the page shows a box or nothing."""
    out = set()
    try:
        for s in page.get_texttrace():
            for c in s["chars"]:
                if c[1] == 0 and chr(c[0]).strip() and c[0] != 0xFFFD:
                    out.add(chr(c[0]))
    except Exception:
        return []
    return [f"page {i + 1}: the font can't draw these letters: {' '.join(sorted(out))}"] if out else []


def compare(new, old, pages):
    if len(new) != len(old):
        print(f"The original has {len(old)} pages and this has {len(new)}. Comparing the pages with the same number.")
    for i in pages:
        if i >= len(old):
            break
        a, b = new[i].get_pixmap(dpi=72, colorspace="gray", alpha=False), old[i].get_pixmap(dpi=72, colorspace="gray", alpha=False)
        if (a.width, a.height) != (b.width, b.height):
            print(f"page {i + 1}: the size changed")
            continue
        x, y, W = a.samples, b.samples, a.stride
        rows = [k for k in range(a.height) if x[k * W:(k + 1) * W] != y[k * W:(k + 1) * W]
                and any(abs(p - q) > 50 for p, q in zip(x[k * W:(k + 1) * W], y[k * W:(k + 1) * W]))]
        bands = []
        for k in rows:
            if bands and k - bands[-1][1] <= 4:
                bands[-1][1] = k
            else:
                bands.append([k, k])
        said = []
        for t, u in bands:
            ws = [w[4] for w in P.words_of(new[i]) if w[3] > t and w[1] < u + 1]
            said.append(f"{t}-{u} ({' '.join(ws)[:70]})")
        print(f"page {i + 1}: " + ("looks the same as the original" if not said else "changed at these heights (points from the top): " + "; ".join(said[:15])))
