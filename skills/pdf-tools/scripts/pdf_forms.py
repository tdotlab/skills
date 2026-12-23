"""Forms: find every place to write, then write there. Works on real fields and on forms that are only drawn."""
import json, os, re
import pymupdf
import pdf as P

COMB, MULTILINE, READONLY = 1 << 24, 1 << 12, 1


# ---------------------------------------------------------------- real fields

def nearest_label(rect, words, side):
    """The printed words a person would read as this box's label."""
    def run(row, rightwards):
        row.sort(key=lambda w: w[0], reverse=not rightwards)
        got = []
        for w in row:
            if got and abs((w[0] - got[-1][2]) if rightwards else (got[-1][0] - w[2])) > 14:
                break
            got.append(w)
        return " ".join(w[4] for w in sorted(got, key=lambda w: w[0]))[:90]

    mid = (rect.y0 + rect.y1) / 2
    level = [w for w in words if abs((w[1] + w[3]) / 2 - mid) < max(6, rect.height * 0.45) or
             (w[1] < rect.y1 and w[3] > rect.y0 and rect.height < 24 and (min(w[3], rect.y1) - max(w[1], rect.y0)) > 0.5 * (w[3] - w[1]))]
    right = run([w for w in level if -1 <= w[0] - rect.x1 < 200], True) if [w for w in level if -1 <= w[0] - rect.x1 < 16] else ""
    left = run([w for w in level if -1 <= rect.x0 - w[2] < 200], False) if [w for w in level if -1 <= rect.x0 - w[2] < 60] else ""
    up = [w for w in words if w[3] <= rect.y0 + 3 and rect.y0 - w[3] < 16 and w[0] < rect.x1 + 40 and w[2] > rect.x0 - 3 and w[0] >= rect.x0 - 6]
    above = ""
    if up:
        base = max(w[3] for w in up)
        above = run([w for w in up if abs(w[3] - base) < 4], True)
    order = (right, left, above) if side == "tick" else (above, left, right) if above and rect.width > 30 else (left, above, right)
    return next((t for t in order if t), "")


def radio_state(w):
    try:
        return str(w.on_state()).lstrip("/")
    except Exception:
        return ""


def field_list(doc, pages):
    """Fields in reading order: name, kind, label, options, limit, what's in it now."""
    out, radios, shared = [], {}, {}
    states = {}
    for p in doc:
        for w in p.widgets():
            if w.field_type_string == "CheckBox":
                states.setdefault(w.field_name, set()).add(radio_state(w))
    shared = {k: len(v) for k, v in states.items()}
    for i in pages:
        page = doc[i]
        words = P.words_of(page)
        for w in sorted(page.widgets(), key=lambda w: (round(w.rect.y0 / 6), w.rect.x0)):
            r = (w.rect * page.rotation_matrix).normalize()
            kind = w.field_type_string
            label = nearest_label(r, words, "tick" if w.field_type_string in ("CheckBox", "RadioButton") else "text")
            if kind == "CheckBox" and shared.get(w.field_name, 0) > 1:
                kind = "TickGroup"                         # several boxes, one name: picking one is the answer
            if kind in ("RadioButton", "TickGroup"):
                st = radio_state(w)
                if w.field_name in radios:
                    radios[w.field_name]["options"][st] = label
                    if w.field_value and str(w.field_value) not in ("Off", "False"):
                        radios[w.field_name]["now"] = st
                    continue
            f = dict(name=w.field_name, page=i + 1, kind=kind, label=label, tip=w.field_label or "", rect=r, options=None,
                     limit=w.text_maxlen or 0, now=w.field_value, readonly=bool((w.field_flags or 0) & READONLY))
            if kind in ("RadioButton", "TickGroup"):
                f["options"], f["now"] = {st: label}, st if str(w.field_value) not in ("Off", "False", "None", "") else ""
                line = [x for x in words if abs((x[1] + x[3]) / 2 - (r.y0 + r.y1) / 2) < 6 and x[2] <= r.x0 + 1]
                f["label"] = " ".join(x[4] for x in line)[-60:]
                radios[w.field_name] = f
            elif kind in ("ComboBox", "ListBox"):
                f["options"] = {str(c[0] if isinstance(c, (list, tuple)) else c): str(c[1] if isinstance(c, (list, tuple)) else c)
                                for c in (w.choice_values or [])}
            out.append(f)
    return out


# ---------------------------------------------------------------- drawn forms

def edges_of(page):
    """Horizontal and vertical ruled lines, seen the way a person sees the page."""
    m, hs, vs = page.rotation_matrix, [], []

    def seg(a, b):
        a, b = pymupdf.Point(a) * m, pymupdf.Point(b) * m
        if abs(a.y - b.y) < 1.2 and abs(a.x - b.x) > 4:
            hs.append([min(a.x, b.x), max(a.x, b.x), (a.y + b.y) / 2])
        elif abs(a.x - b.x) < 1.2 and abs(a.y - b.y) > 4:
            vs.append([min(a.y, b.y), max(a.y, b.y), (a.x + b.x) / 2])

    for d in page.get_drawings():
        for it in d["items"]:
            if it[0] == "l":
                seg(it[1], it[2])
            elif it[0] in ("re", "qu"):
                r = pymupdf.Rect(it[1].rect if it[0] == "qu" else it[1])
                if r.height < 2.5 or r.width < 2.5:
                    seg((r.x0, (r.y0 + r.y1) / 2), (r.x1, (r.y0 + r.y1) / 2)) if r.width > r.height else \
                        seg(((r.x0 + r.x1) / 2, r.y0), ((r.x0 + r.x1) / 2, r.y1))
                elif d.get("color") is not None:
                    for a, b in ((r.tl, r.tr), (r.bl, r.br), (r.tl, r.bl), (r.tr, r.br)):
                        seg(a, b)
    return joined(hs), joined(vs)


def joined(segs):
    """Join pieces of the same line."""
    out = []
    for s in sorted(segs, key=lambda s: (round(s[2]), s[0])):
        for o in reversed(out[-40:]):
            if abs(o[2] - s[2]) < 1.3 and s[0] <= o[1] + 1.5 and s[1] >= o[0] - 1.5:
                o[0], o[1] = min(o[0], s[0]), max(o[1], s[1])
                break
        else:
            out.append(list(s))
    return out


def cells_of(hs, vs):
    """Every smallest box closed by ruled lines on all four sides."""
    t, out = 1.8, []
    if len(hs) * len(vs) > 60000:
        return out
    cross = {}
    for a, h in enumerate(hs):
        for v in vs:
            if h[0] - t <= v[2] <= h[1] + t and v[0] - t <= h[2] <= v[1] + t:
                cross.setdefault(a, []).append(v)
    on = sorted(cross, key=lambda a: hs[a][2])
    for a in on:
        xs = sorted(cross[a], key=lambda v: v[2])
        for v1, v2 in zip(xs, xs[1:]):
            if v2[2] - v1[2] < 4:
                continue
            for b in on:
                y0, y1 = hs[a][2], hs[b][2]
                if y1 - y0 < 4 or v1[1] < y1 - t or v2[1] < y1 - t:
                    continue
                if hs[b][0] <= v1[2] + t and hs[b][1] >= v2[2] - t:
                    out.append(pymupdf.Rect(v1[2], y0, v2[2], y1))
                    break
    return out


def drawn_places(doc, pages):
    """Lines, boxes and table cells to write in. Each gets a short id such as p1-3."""
    out = []
    for i in pages:
        page, places = doc[i], []
        words = P.words_of(page)
        hs, vs = edges_of(page)
        for w in words:                                    # typed underscores count as lines
            if re.fullmatch(r"[_\u2026.]{6,}", w[4]):
                hs.append([w[0], w[2], w[3] - 1])
        words = [w for w in words if not re.fullmatch(r"[_\u2026.]{4,}", w[4])]
        cells = cells_of(hs, vs)
        inside = lambda r: [w for w in words if r.x0 - 1 < (w[0] + w[2]) / 2 < r.x1 + 1 and r.y0 - 1 < (w[1] + w[3]) / 2 < r.y1 + 1]
        full = {tuple(c): inside(c) for c in cells}
        cells.sort(key=lambda c: (round(c.y0 / 3), c.x0))
        used = set()
        for c in cells:                                    # rows of small boxes that take one letter each
            k = tuple(c)
            if k in used or full[k] or c.width > 32 or c.height > 40:
                continue
            row, more = [c], True
            while more:
                more = next((d for d in cells if tuple(d) not in used and not full[tuple(d)] and abs(d.y0 - row[-1].y0) < 1.5 and abs(d.height - c.height) < 1.5
                             and abs(d.width - c.width) < 2.5 and -1 < d.x0 - row[-1].x1 < 4), None)
                if more:
                    row.append(more)
            if len(row) >= 3:
                used |= {tuple(d) for d in row}
                places.append(dict(kind="letters", rect=pymupdf.Rect(row[0].tl, row[-1].br), boxes=row, side="text"))
        for c in cells:
            k = tuple(c)
            if k in used:
                continue
            if not full[k] and 5 <= c.width <= 20 and abs(c.width - c.height) < 3:
                used.add(k)
                places.append(dict(kind="tick", rect=c, side="tick"))
            elif not full[k] and c.width > 14 and c.height > 8 and c.get_area() < 0.6 * page.rect.get_area():
                used.add(k)
                left = [d for d in cells if full[tuple(d)] and d.x1 <= c.x0 + 2 and d.y0 < (c.y0 + c.y1) / 2 < d.y1]
                over = [w for w in words if w[3] <= c.y0 + 2 and w[2] > c.x0 and w[0] < c.x1]
                names = []
                if left:
                    names.append(" ".join(w[4] for w in full[tuple(min(left, key=lambda d: d.x0))]))
                stack = [d for d in cells if d is not c and abs(d.x0 - c.x0) < 3 and abs(d.x1 - c.x1) < 3]
                if over and (left or len(stack) > 1):
                    top = min([d.y0 for d in stack if d.y0 <= c.y0] + [c.y0])
                    head = [w for w in over if w[3] <= top + 2] or over
                    y = max(w[3] for w in head)
                    names.append(" ".join(w[4] for w in sorted(head) if abs(w[3] - y) < 5))
                    inner = [d for d in stack if full[tuple(d)] and d.y0 < c.y0]
                    if inner:
                        names[-1] = " ".join(w[4] for w in full[tuple(min(inner, key=lambda d: d.y0))])
                if names and len(names[0]) < 4 or not names:   # only a line number beside it: take the words of the whole row
                    row = sorted((w for w in words if w[2] <= c.x0 + 1 and abs((w[1] + w[3]) / 2 - (c.y0 + c.y1) / 2) < 5), key=lambda w: w[0])
                    row = " ".join(w[4] for w in row if not re.fullmatch(r"[._\u2026]+", w[4]))
                    if row:
                        names[:1] = [row[-90:] if len(row) > 90 else row]
                places.append(dict(kind="box", rect=c, side="text", label=" / ".join(n[:90] for n in names if n)))
            elif full[k] and c.width > 40 and c.height > 17 and not any(
                    not full[tuple(d)] and abs(d.y0 - c.y0) < 2 and -2 < d.x0 - c.x1 < 3 for d in cells):   # a box with its label printed inside, at the top or left
                txt = full[k]
                low, far = max(w[3] for w in txt), max(w[2] for w in txt)
                small = max(w[3] - w[1] for w in txt) < 0.62 * c.height
                free = pymupdf.Rect(c.x0, low, c.x1, c.y1) if c.y1 - low >= 9 and low - c.y0 < 0.6 * c.height else \
                    pymupdf.Rect(far + 3, c.y0, c.x1, c.y1) if c.x1 - far > 60 and small and txt[0][0] - c.x0 < 12 else None
                if free and not any(o != k and pymupdf.Rect(o) in c for o in full) and len(txt) < 14:
                    places.append(dict(kind="box", rect=free, side="text", label=" ".join(w[4] for w in txt)[:90], maybe=True))
        lines = [h for h in hs if h[1] - h[0] >= 24 and not any(c.x0 < h[1] - 2 and c.x1 > h[0] + 2 and min(abs(c.y0 - h[2]), abs(c.y1 - h[2])) < 2 for c in cells)
                 and h[1] - h[0] < 0.97 * page.rect.width]
        for h in sorted(lines, key=lambda h: (h[2], h[0])):
            up = [w for w in words if w[0] < h[1] - 2 and w[2] > h[0] + 2 and h[2] - 13 < w[3] < h[2] + 4 and w[1] < h[2] - 4]
            if up:
                continue                                   # underlined words or a table rule, nothing to fill
            left = [w for w in words if w[2] <= h[0] + 3 and abs(w[3] - h[2]) < 7]
            cut = max([g[1] for g in lines if g is not h and abs(g[2] - h[2]) < 3 and g[1] <= h[0]] + [0])
            left = sorted(w for w in left if w[0] >= cut - 2)
            under = [w for w in words if 0 <= w[1] - h[2] + 2 < 9 and w[0] < h[1] and w[2] > h[0] - 3]
            if left and h[0] - left[-1][2] < 40:
                label = " ".join(w[4] for w in left)
            elif under:
                label = " ".join(w[4] for w in sorted(under))
            elif h[1] - h[0] > 0.6 * page.rect.width:
                continue
            else:
                label = ""
            tall = 13.0
            over = [w[3] for w in words if w[0] < h[1] and w[2] > h[0] and w[3] < h[2] - 3]
            if over:
                tall = min(tall, max(8.0, h[2] - max(over)))
            places.append(dict(kind="line", rect=pymupdf.Rect(h[0], h[2] - tall, h[1], h[2]), side="text", label=label[-90:]))
        places.sort(key=lambda p: (round(p["rect"].y1 / 7), p["rect"].x0))
        for n, p in enumerate(places, 1):
            p.update(name=f"p{i + 1}-{n}", page=i + 1)
            if not p.get("label"):
                p["label"] = nearest_label(p["rect"], words, p["side"])
        out += places
    return out


# ---------------------------------------------------------------- the two commands

def describe(f):
    opts = ""
    if f.get("options"):
        opts = " options: " + ", ".join(f'"{v or k}"' + (f" ({k})" if v and v != k else "") for k, v in f["options"].items())
    return opts


def cmd_form(a):
    doc = P.open_pdf(a.file, a.password)
    pages = P.parse_pages(a.pages, len(doc))
    found, blank = field_list(doc, pages), {}
    real = bool(found)
    if real:
        print(f"{len(found)} real form fields. name | kind | label printed next to it")
        for f in found:
            bits = [f["name"], {"Text": "text", "CheckBox": "tick", "RadioButton": "pick one", "TickGroup": "pick one", "ComboBox": "pick one", "ListBox": "pick one"}.get(f["kind"], f["kind"]),
                    f"\"{f['label']}\"" + (f" (hint: {f['tip']})" if f["tip"] and f["tip"] not in (f["name"], f["label"]) else "")]
            extra = describe(f) + (f" at most {f['limit']} letters" if f["limit"] else "") + (" LOCKED, leave it" if f["readonly"] else "")
            now = f["now"] if f["now"] not in (None, "", "Off", False) else ""
            print(f"  page {f['page']}: " + " | ".join(bits) + extra + (f" | now: {now}" if now else ""))
            if not f["readonly"]:
                blank[f["name"]] = ""
    else:
        found = drawn_places(doc, pages)
        scans = [i + 1 for i in pages if P.needs_ocr(doc[i])]
        print(f"No real form fields. {len(found)} places to write were found on the page. name | kind | label printed next to it")
        for p in found:
            size = f"{p['rect'].width:.0f} x {p['rect'].height:.0f} pt" + (f", {len(p['boxes'])} boxes" if p["kind"] == "letters" else "")
            print(f"  {p['name']} | {p['kind']} ({size}) | \"{p['label']}\"" + (" (may not be a place to write)" if p.get("maybe") else ""))
            blank[p["name"]] = ""
        if scans:
            print(f"NOTE: pages {scans} are scans, so nothing on them can be found this way.")
        print('If a place is missing, use its position: {"at 1 120 340": "text"} writes on page 1, 120 points from the left and with the\n'
              "bottom of the letters 340 points from the top. `form --images DIR` makes pictures with a ruler to read positions from.")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(blank, fh, indent=1, ensure_ascii=False)
        print("Saved", a.json, "- fill it in, and delete the lines you leave blank")
    if a.images:
        mark(doc, found, pages, a.images)


def mark(doc, found, pages, folder):
    os.makedirs(folder, exist_ok=True)
    for i in pages:
        pm = doc[i].get_pixmap(dpi=110, alpha=False)
        d = pymupdf.open()
        w, h = doc[i].rect.width, doc[i].rect.height
        pg = d.new_page(width=w, height=h)
        pg.insert_image(pg.rect, pixmap=pm)
        for x in range(0, int(w), 50):
            pg.draw_line((x, 0), (x, 6 if x % 100 else 12), color=(0, 0.5, 0), width=0.6)
            pg.insert_text((x + 1, 8), str(x), fontsize=6, color=(0, 0.5, 0))
        for y in range(50, int(h), 50):
            pg.draw_line((0, y), (6 if y % 100 else 12, y), color=(0, 0.5, 0), width=0.6)
            pg.insert_text((1, y - 1), str(y), fontsize=6, color=(0, 0.5, 0))
        for f in found:
            if f["page"] == i + 1:
                pg.draw_rect(f["rect"], color=(0.85, 0, 0), width=0.6)
                pg.insert_text((f["rect"].x0 + 1, f["rect"].y0 + 6), f["name"], fontsize=6, color=(0.85, 0, 0))
        path = os.path.join(folder, f"page-{i + 1}.png")
        pg.get_pixmap(dpi=110).save(path)
        print("picture:", path)


def yes(v):
    return v is True or str(v).strip().lower() in ("true", "yes", "x", "on", "1", "checked")


def match_option(options, v):
    """The export value for an answer given as the export value or as the words shown."""
    v = str(v).strip()
    k = lambda s: re.sub(r"\W", "", str(s)).lower()
    for test in (lambda c, t: v == c, lambda c, t: k(v) in (k(c), k(t)), lambda c, t: len(k(v)) > 2 and k(t).startswith(k(v)),
                 lambda c, t: len(k(v)) > 2 and k(v) in k(t)):
        hit = [c for c, t in options.items() if test(c, t)]
        if len(hit) == 1:
            return hit[0]
    return None


def cmd_fill(a):
    doc = P.open_pdf(a.file, a.password)
    try:
        with open(a.answers, encoding="utf-8-sig") as fh:
            ans = {k: v for k, v in json.load(fh).items() if v not in ("", None)}
    except ValueError as e:
        P.die(f"{a.answers} is not valid JSON: {e}")
    fields = {f["name"]: f for f in field_list(doc, range(len(doc)))}
    spots = {} if fields else {p["name"]: p for p in drawn_places(doc, range(len(doc)))}
    wrong = [k for k in ans if k not in fields and k not in spots and not k.startswith("at ")]
    if wrong:
        P.die(f"no such place: {wrong}. Run `form` and copy the names exactly")
    if P.is_locked(a.file):
        print("NOTE: the owner locked this file against editing. The filled copy has no lock. Tell the user.")
    bad = fill_fields(doc, fields, ans, a) if fields else []
    bad += fill_drawn(doc, spots, ans, a)
    if bad:
        P.die("nothing was saved. Fix these first:\n  " + "\n  ".join(bad))
    if a.flatten and fields:
        doc.bake(annots=False, widgets=True)
    rest = [f'{k} ("{f["label"]}")' for k, f in {**fields, **spots}.items()
            if k not in ans and not f.get("readonly") and not f.get("maybe") and f.get("now") in (None, "", "Off", False)]
    P.save(doc, a.output)
    print(f"Wrote {len(ans)} answers.")
    if rest:
        print("Left blank: " + "; ".join(rest))


def fill_fields(doc, fields, ans, a):
    bad, todo = [], {}
    for k, v in ans.items():
        f = fields.get(k)
        if not f:
            continue
        if f["readonly"]:
            bad.append(f"{k} is locked by the form's maker")
        elif f["kind"] in ("RadioButton", "TickGroup", "ComboBox", "ListBox"):
            m = match_option(f["options"], v)
            if m is None and v is True and f["kind"] == "TickGroup":
                m = next(iter(f["options"]))
            if m is None:
                bad.append(f"{k}: '{v}' is not one choice.{describe(f)}")
            todo[k] = m
        elif f["kind"] == "CheckBox":
            if not yes(v) and str(v).strip().lower() not in ("false", "no", "off", "0"):
                bad.append(f"{k} is a tick box. Use true or false")
            todo[k] = yes(v)
        elif f["kind"] == "Text":
            v = str(v)
            if f["limit"] and len(v) > f["limit"] and not a.allow_long:
                bad.append(f"{k} takes {f['limit']} letters and the answer has {len(v)}. Shorten it, or add --allow-long if it will be printed")
            todo[k] = v
        else:
            bad.append(f"{k} is a {f['kind']} field, which only the person can complete")
    if bad:
        return bad
    looks = []
    for page in doc:
        for w in page.widgets():
            k = w.field_name
            if k not in todo:
                continue
            v, kind = todo[k], w.field_type_string
            if kind in ("RadioButton", "CheckBox"):
                on = radio_state(w) or "Yes"
                hit = on == v if isinstance(v, str) else v
                name = pdf_name(on)
                doc.xref_set_key(w.xref, "AS", name if hit else "/Off")
                doc.xref_set_key(field_root(doc, w.xref), "V", pdf_name(v) if isinstance(v, str) else name if v else "/Off")
                if hit and not mark_works(doc, w.xref, name):
                    looks.append(draw_tick(w, kind) + (name,))
            else:
                if kind == "Text" and w.text_maxlen and len(v) > w.text_maxlen:
                    w.text_maxlen = len(v)
                w.field_value = v
                w.update()
                if kind == "Text":
                    looks.append(draw_value(doc, w, v))
                else:
                    looks.append(draw_value(doc, w, fields[k]["options"][v]))
                    doc.xref_set_key(w.xref, "V", pymupdf.get_pdf_str(v))
    for look in looks:
        swap_look(doc, *look)
    kind, val = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
    if kind == "xref":                                     # the answers are drawn already; viewers must not redraw them
        doc.xref_set_key(int(val.split()[0]), "NeedAppearances", "false")
    elif kind == "dict":
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm/NeedAppearances", "false")
    return []


def pdf_name(s):
    """A PDF name: anything but plain letters is written as #xx."""
    return "/" + "".join(chr(b) if 33 <= b < 127 and chr(b) not in "#/()<>[]{}%" else f"#{b:02X}" for b in s.encode("utf-8"))


def field_root(doc, xref):
    """The object that holds the answer: the box itself, or the parent that several boxes share."""
    while doc.xref_get_key(xref, "T")[0] == "null":
        up = doc.xref_get_key(xref, "Parent")
        if up[0] != "xref":
            break
        xref = int(up[1].split()[0])
    return xref


def mark_works(doc, xref, state):
    """Whether the form's maker supplied a tick mark that every viewer can draw."""
    kind, val = doc.xref_get_key(xref, "AP/N" + state)
    if kind != "xref":
        return False
    look = int(val.split()[0])
    for font in re.findall(rb"/(\S*)\s+[\d.]+\s+Tf", doc.xref_stream(look) or b""):
        if not font or doc.xref_get_key(look, "Resources/Font/" + font.decode("latin1"))[0] == "null":
            return False
    return True


def draw_tick(w, kind):
    """A mark for a box whose maker didn't supply one."""
    W, H = w.rect.width, w.rect.height
    tmp = pymupdf.open()
    pg = tmp.new_page(width=W, height=H)
    r, edge = pg.rect, w.border_width or 0
    round_ = kind == "RadioButton"
    shape = pg.draw_oval if round_ else pg.draw_rect
    if w.fill_color or (w.border_color and edge):
        shape(r + (edge / 2, edge / 2, -edge / 2, -edge / 2), color=w.border_color or None, fill=w.fill_color or None, width=edge)
    q = r + (W * 0.25, H * 0.25, -W * 0.25, -H * 0.25)
    if round_:
        pg.draw_oval(q, color=(0, 0, 0), fill=(0, 0, 0))
    else:
        pg.draw_line(q.tl, q.br, width=max(1, W * 0.1))
        pg.draw_line(q.tr, q.bl, width=max(1, W * 0.1))
    return w.xref, tmp.tobytes(), 0, W, H


def fit(font, text, width, height, big, small, wrap):
    """(size, lines) that fit, or None."""
    size = big
    while size >= small - 0.01:
        lines = []
        for para in text.split("\n"):
            cur = ""
            for word in para.split(" "):
                t = f"{cur} {word}" if cur else word
                if wrap and cur and font.text_length(t, size) > width:
                    lines.append(cur)
                    cur = word
                else:
                    cur = t
            lines.append(cur)
        if max(font.text_length(l, size) for l in lines) <= width and len(lines) * size * 1.18 <= height + size * 0.25:
            return size, lines
        size -= 0.25
    return None


def draw_value(doc, w, text):
    """Give a field a drawn answer with the font inside the file, so that it looks the same in every viewer and on paper."""
    r, flags = w.rect, w.field_flags or 0
    turn = 0
    k = doc.xref_get_key(w.xref, "MK/R")
    if k[0] == "int":
        turn = int(k[1]) % 360
    W, H = (r.height, r.width) if turn in (90, 270) else (r.width, r.height)
    tmp = pymupdf.open()
    pg = tmp.new_page(width=W, height=H)
    edge = w.border_width or 0
    if w.fill_color:
        pg.draw_rect(pg.rect, color=None, fill=w.fill_color)
    if w.border_color and edge:
        pg.draw_rect(pg.rect + (edge / 2, edge / 2, -edge / 2, -edge / 2), color=w.border_color, width=edge)
    font, _ = P.find_font(text, w.text_font if w.text_font not in ("Helv", "HeBo", "") else "Helvetica")
    want = w.text_fontsize or 0
    pad, multi = edge + 2, bool(flags & MULTILINE)
    color = w.text_color if w.text_color and len(w.text_color) in (1, 3, 4) else (0, 0, 0)
    tw = pymupdf.TextWriter(pg.rect, color=color)
    if flags & COMB and w.text_maxlen:
        step, size = W / w.text_maxlen, min(want or 12, H * 0.8)
        for n, c in enumerate(text):
            tw.append((n * step + (step - font.text_length(c, size)) / 2, H / 2 + size * 0.36), c, font=font, fontsize=size)
        if w.border_color and edge:
            for n in range(1, w.text_maxlen):
                pg.draw_line((n * step, 0), (n * step, H), color=w.border_color, width=edge)
    else:
        big = want or (min(12, H * 0.72) if not multi else 11)
        got = fit(font, text, W - 2 * pad, H - 2 * edge if not multi else H - 2 * pad, big, min(4, big), multi)
        size, lines = got or (4, [text])
        if not got or size < 6:
            print(f"NOTE: {w.field_name} is full. Its answer is {'cut off' if not got else 'in very small print'}. Shorten it.")
        q = doc.xref_get_key(w.xref, "Q")
        q = int(q[1]) if q[0] == "int" else 0
        y = pad + size * 0.95 if multi else H / 2 + size * 0.36
        for ln in lines:
            free = W - 2 * pad - font.text_length(ln, size)
            tw.append((pad + free * q / 2, y), ln, font=font, fontsize=size)
            y += size * 1.18
    tw.write_text(pg)
    tmp.subset_fonts()
    return w.xref, tmp.tobytes(), turn, W, H


def swap_look(doc, xref, drawing, turn, W, H, state=None):
    """Put the drawn page into the file as the field's normal appearance."""
    host = pymupdf.open("pdf", drawing)
    scratch = doc.new_page(-1, width=W, height=H)
    try:
        form = scratch.show_pdf_page(scratch.rect, host, 0)
        # show_pdf_page wraps the drawing twice; the inner object is the drawing itself
        inner = re.search(r"(\d+) 0 R", doc.xref_get_key(form, "Resources/XObject/fullpage")[1] or "") if form else None
        target = int(inner[1]) if inner else form
        doc.xref_set_key(target, "Type", "/XObject")
        doc.xref_set_key(target, "Subtype", "/Form")
        mats = {0: None, 90: f"[0 1 -1 0 {H:.3f} 0]", 180: f"[-1 0 0 -1 {W:.3f} {H:.3f}]", 270: f"[0 -1 1 0 0 {W:.3f}]"}
        doc.xref_set_key(target, "Matrix", mats[turn] or "[1 0 0 1 0 0]")
        doc.xref_set_key(xref, "AP", f"<</N <<{state} {target} 0 R>>>>" if state else f"<</N {target} 0 R>>")
    finally:
        doc.delete_page(-1)


def fill_drawn(doc, spots, ans, a):
    bad, jobs = [], []
    for k, v in ans.items():
        if k in spots:
            jobs.append((k, spots[k], v))
        elif k.startswith("at "):
            m = re.fullmatch(r"at (\d+) ([\d.]+) ([\d.]+)", k)
            if not m or not 1 <= int(m[1]) <= len(doc):
                bad.append(f'{k}: write it as "at PAGE LEFT TOP", for example "at 1 120 340"')
                continue
            x, y = float(m[2]), float(m[3])
            jobs.append((k, dict(kind="line", page=int(m[1]), rect=pymupdf.Rect(x - 2, y - 13, doc[int(m[1]) - 1].rect.width - 20, y + 2.5)), v))
    plan = []
    for k, s, v in jobs:
        r = s["rect"]
        if s["kind"] == "tick":
            if yes(v):
                plan.append((s["page"], "tick", r, None, None, None))
            elif str(v).strip().lower() not in ("false", "no", "off", "0"):
                bad.append(f"{k} is a tick box. Use true or false")
            continue
        v = str(v)
        font, _ = P.find_font(v, "Helvetica")
        if s["kind"] == "letters":
            t = v if len(v) <= len(s["boxes"]) else re.sub(r"[\s-]", "", v)
            if len(t) > len(s["boxes"]):
                bad.append(f"{k} has {len(s['boxes'])} boxes and '{v}' has {len(t)} letters")
                continue
            for c, b in zip(t, s["boxes"]):
                size = min(a.size + 1, b.height * 0.8)
                plan.append((s["page"], "text", None, font, size, [(b.x0 + (b.width - font.text_length(c, size)) / 2, (b.y0 + b.y1) / 2 + size * 0.36, c)]))
            continue
        wrap = s["kind"] == "box" and r.height > 22
        got = fit(font, v, r.width - (8 if s["kind"] == "box" else 4), max(r.height - (4 if wrap else 0), 9), a.size, 6, wrap)
        if not got:
            bad.append(f"{k} has room for about {int(r.width / font.text_length('n', 6) * (1 if not wrap else r.height // 7))} letters and the answer has {len(v)}. Shorten it")
            continue
        size, lines = got
        if s["kind"] == "line":
            pts = [(r.x0 + 3, r.y1 - 2.5, lines[0])]
        elif len(lines) == 1 and r.height < 40:
            pts = [(r.x0 + 4, (r.y0 + r.y1) / 2 + size * 0.36, lines[0])]
        else:
            pts = [(r.x0 + 4, r.y0 + 3 + size * (0.95 + 1.18 * n), ln) for n, ln in enumerate(lines)]
        plan.append((s["page"], "text", None, font, size, pts))
    if bad:
        return bad
    for n in sorted({p[0] for p in plan}):
        page = doc[n - 1]
        layer = pymupdf.open()                             # drawn upright, then laid over the page whatever way it is stored
        pg = layer.new_page(width=page.rect.width, height=page.rect.height)
        for _, what, r, font, size, pts in (p for p in plan if p[0] == n):
            if what == "tick":
                q = r + (r.width * 0.2, r.height * 0.2, -r.width * 0.2, -r.height * 0.2)
                pg.draw_line(q.tl, q.br, width=1.3)
                pg.draw_line(q.tr, q.bl, width=1.3)
            else:
                tw = pymupdf.TextWriter(pg.rect)
                for x, y, t in pts:
                    if t:
                        tw.append((x, y), t, font=font, fontsize=size)
                tw.write_text(pg)
        layer.subset_fonts()
        page.show_pdf_page((page.rect * page.derotation_matrix).normalize(), pymupdf.open("pdf", layer.tobytes()), 0, rotate=page.rotation)
    return []
