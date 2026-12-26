#!/usr/bin/env python3
"""Read job boards and job pages live. Python 3.9 or later, nothing to install. Only reads, never applies.

  jobs.py board gh:canonical lv:NAME ab:NAME --words content,seo   openings on employers' own boards
  jobs.py remote "content writer" --country VN                     remote jobs one country can apply to
  jobs.py remote "content writer" --worldwide                      remote jobs with no country limit
  jobs.py page URL [URL ...] --save FOLDER                         is each job open now? with its full text

Boards: gh Greenhouse, lv Lever, ab Ashby. NAME is the company's short name in its careers link.
"""
import argparse, html, json, re, sys, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BOARDS = {"gh": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
          "lv": "https://api.lever.co/v0/postings/{}?mode=json",
          "ab": "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true"}
CLOSED = re.compile(r"no longer (?:active|available|accepting applications|open|posted)|page not found|"
                    r"\b(?:job|position|posting|role|vacancy|opening)\b[^.!?\n]{0,40}\b(?:(?:has been|was|is now) (?:filled|closed|removed)|has expired|is closed|not found)", re.I)


def says_closed(text):
    """The words that say a job is closed, if any. "Open until the position has been filled" isn't one."""
    for m in CLOSED.finditer(text):
        if not re.search(r"\b(?:until|unless|once|when|if|after|before)\b[^.!?\n]*$", text[max(0, m.start() - 60):m.start()], re.I):
            return " ".join(m[0].split())


def get(url):
    """Returns (final address, body). Raises on any failure."""
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("not a web address")
    ask = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (job search helper)", "Accept": "application/json, text/html;q=0.9, */*;q=0.8"})
    with urllib.request.urlopen(ask, timeout=30) as r:
        return r.geturl(), r.read(6_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")


def words(markup):
    """Plain text of some HTML, one line per paragraph or list item."""
    t = markup or ""
    if "&lt;" in t and "<" not in t:
        t = html.unescape(t)
    t = re.sub(r"(?is)<(script|style|svg|noscript)\b.*?</\1>", " ", t)
    t = re.sub(r"(?i)<li\b[^>]*>", "\n- ", t)
    t = re.sub(r"(?i)<(?:br|/p|/div|/li|/h\d|/tr|/ul|/ol|/section)\b[^>]*>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\xa0]+", " ", t)).strip()


def day(x):
    if isinstance(x, (int, float)):
        return datetime.fromtimestamp(x / 1000 if x > 1e11 else x, timezone.utc).strftime("%Y-%m-%d")
    return (x or "")[:10]


def listing(kind, name):
    """Every opening on one board, as (title, place, posted, address, text)."""
    data = json.loads(get(BOARDS[kind].format(urllib.parse.quote(name)))[1])
    if kind == "gh":
        return [(j["title"], (j.get("location") or {}).get("name", ""), day(j.get("first_published")), j["absolute_url"], words(html.unescape(j.get("content") or ""))) for j in data["jobs"]]
    if kind == "lv":
        rows = []
        for j in data:
            c = j.get("categories") or {}
            text = "\n".join([j.get("descriptionPlain") or ""] + [f"{x.get('text', '')}\n{words(x.get('content'))}" for x in j.get("lists") or []] + [j.get("additionalPlain") or ""])
            rows.append((j["text"], ", ".join(c.get("allLocations") or [c.get("location") or ""]) + f" ({j.get('workplaceType', '')})", day(j.get("createdAt")), j["hostedUrl"], text))
        return rows
    rows = []
    for j in data["jobs"]:
        place = ", ".join([j.get("location") or ""] + [x.get("location", "") for x in j.get("secondaryLocations") or []]) + (" (remote)" if j.get("isRemote") else "")
        pay = (j.get("compensation") or {}).get("compensationTierSummary") or ""
        rows.append((j["title"], place, day(j.get("publishedAt")), j["jobUrl"], (f"Pay: {pay}\n" if pay else "") + (j.get("descriptionPlain") or words(j.get("descriptionHtml")))))
    return rows


def live(url):
    """(OPEN, CLOSED or NOT CONFIRMED, why, text) for one job address."""
    u = urllib.parse.urlsplit(url)
    host, parts = u.netloc.lower(), [p for p in u.path.split("/") if p]
    try:
        m = re.fullmatch(r"(?:job-)?boards(?:-api)?(?:\.eu)?\.greenhouse\.io", host)
        board = None
        if m and "jobs" in parts and parts.index("jobs") + 1 < len(parts):
            i = parts.index("jobs"); board = ("gh", parts[i - 1], parts[i + 1])
        elif host in ("jobs.lever.co", "api.lever.co") and len(parts) >= 2:
            board = ("lv", parts[-2] if host.startswith("api") else parts[0], parts[-1] if host.startswith("api") else parts[1])
        elif host == "jobs.ashbyhq.com" and len(parts) >= 2:
            board = ("ab", urllib.parse.unquote(parts[0]), parts[1])
        if board:
            for title, place, posted, link, text in listing(board[0], board[1]):
                if board[2] in link:
                    return "OPEN", f"on the employer's live board, posted {posted}", f"{title}\nPlace: {place}\nPosted: {posted}\n{text}"
            return "CLOSED", "not on the employer's live board", ""
        if host.endswith(".myworkdayjobs.com") and "job" in parts:
            i = parts.index("job"); site = parts[i - 1]
            data = json.loads(get(f"https://{host}/wday/cxs/{host.split('.')[0]}/{site}/{'/'.join(parts[i:])}")[1])["jobPostingInfo"]
            text = f"{data.get('title')}\nPlace: {data.get('location')}\n{data.get('postedOn')}\n{words(data.get('jobDescription'))}"
            return ("OPEN", f"the employer's site is taking applications, {data.get('postedOn', '').lower()}", text) if data.get("canApply") else ("CLOSED", "the employer's site isn't taking applications", text)
        if host.endswith(".bamboohr.com") and len(parts) >= 2 and parts[0] == "careers":
            data = json.loads(get(f"https://{host}/careers/{parts[1]}/detail")[1])["result"]["jobOpening"]
            text = f"{data.get('jobOpeningName')}\nPay: {data.get('compensation')}\nPosted: {data.get('datePosted')}\n{words(data.get('description'))}"
            is_open = data.get("jobOpeningStatus") == "Open"
            return ("OPEN" if is_open else "CLOSED"), f"the employer's site says {data.get('jobOpeningStatus')}, posted {data.get('datePosted')}", text
        end, page = get(url)
    except urllib.error.HTTPError as e:
        return ("CLOSED", "page not found", "") if e.code in (404, 410) else ("NOT CONFIRMED", f"the site answered {e.code}", "")
    except Exception as e:
        return "NOT CONFIRMED", f"couldn't load it ({type(e).__name__}: {str(e)[:80]})", ""
    text = words(page)
    gone = says_closed(text)
    if gone:
        return "CLOSED", f"the page says '{gone}'", text
    if len([p for p in urllib.parse.urlsplit(end).path.split("/") if p]) < min(2, len(parts)):
        return "CLOSED", f"the link lands on {end}", text
    if len(text) < 600:
        return "NOT CONFIRMED", "the page came back almost empty, it may need a browser", text
    return "OPEN", "the page loads with the posting and nothing says it's closed. Read it to be sure it is this job", text


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = a.add_subparsers(dest="cmd", required=True)
    p = s.add_parser("board"); p.add_argument("boards", nargs="+"); p.add_argument("--words", default="", help="keep titles that hold any of these, comma separated")
    p = s.add_parser("remote"); p.add_argument("query"); p.add_argument("--country"); p.add_argument("--worldwide", action="store_true"); p.add_argument("--limit", type=int, default=20)
    p = s.add_parser("page"); p.add_argument("urls", nargs="+"); p.add_argument("--save", type=Path)
    x = a.parse_args()
    if x.cmd == "board":
        keep = [w.strip().lower() for w in x.words.split(",") if w.strip()]
        def one(b):
            try: return b, listing(*b.split(":", 1)), ""
            except Exception as e: return b, [], f"{type(e).__name__}: {str(e)[:80]}"
        with ThreadPoolExecutor(6) as pool:
            for b, rows, err in pool.map(one, x.boards):
                hits = [r for r in rows if not keep or any(w in r[0].lower() for w in keep)]
                print(f"## {b}: " + (f"no answer ({err})" if err else f"{len(rows)} open, {len(hits)} shown"))
                for r in hits: print("- " + " | ".join(r[:4]))
    elif x.cmd == "remote":
        q = {"q": x.query, "limit": x.limit, "sort": "recent"}
        if x.worldwide: q["worldwide"] = "true"
        elif x.country: q["country"] = x.country
        try: jobs = json.loads(get("https://himalayas.app/jobs/api/search?" + urllib.parse.urlencode(q))[1])["jobs"]
        except Exception as e: sys.exit(f"no answer ({type(e).__name__}: {str(e)[:80]})")
        for j in jobs:
            pay = f"{j['minSalary']}-{j['maxSalary']} {j.get('currency') or ''} {j.get('salaryPeriod') or ''}" if j.get("minSalary") else "pay not stated"
            where = [c if isinstance(c, str) else c.get("name", "") for c in j.get("locationRestrictions") or []]
            print("- " + " | ".join([j["title"], j["companyName"], ", ".join(where[:6]) + (" and more" if len(where) > 6 else "") or "no country listed", pay, f"posted {day(j.get('pubDate'))}, expires {day(j.get('expiryDate'))}", j["guid"]]))
        print("A job board's copies. Open the employer's own page before calling one open.")
    else:
        if x.save: x.save.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(4) as pool:
            for url, (state, why, text) in zip(x.urls, pool.map(live, x.urls)):
                print(f"## {state}: {why}\n{url}")
                if x.save and text:
                    f = x.save / (re.sub(r"[^a-z0-9]+", "-", url.split("://")[1].lower())[:90].strip("-") + ".txt")
                    f.write_text(f"{url}\n[{state}: {why}. Loaded {datetime.now():%Y-%m-%d %H:%M}]\n\n{text}\n", encoding="utf-8")
                    print(f"Full text: {f}\n")
                elif text: print(text + "\n")


if __name__ == "__main__":
    main()
