#!/usr/bin/env python3
"""Builds the profile pictures in ./assets from live GitHub data + profile.json.

Runs every day in GitHub Actions (see .github/workflows/refresh.yml).
Everything static (words, projects, stack) lives in profile.json; every number,
chart and "recently pushed" line is pulled fresh from the GitHub API.

Local run:   GH_TOKEN=... python3 scripts/build.py
             USE_GH_CLI=1 python3 scripts/build.py        (uses `gh api`)
             FIXTURE=data.json python3 scripts/build.py   (no network)
"""
import base64, collections, datetime as dt, html, io, json, math, os, subprocess, sys
import time, urllib.parse, urllib.request

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "profile.json"), encoding="utf-8"))
OUT = os.path.join(ROOT, "assets")
FONT_DIR = os.path.join(ROOT, "fonts")
LOGIN = os.environ.get("GH_LOGIN") or CFG["login"]
TZ = dt.timezone(dt.timedelta(minutes=CFG.get("utc_offset_minutes", 0)))
NOW = dt.datetime.now(TZ)
TODAY = NOW.date()

W, P, G = 900, 28, 14          # width, outer padding, gap between boxes
CW = W - 2 * P                 # content width

# ============================================================== data
def api(path, params):
    if os.environ.get("USE_GH_CLI"):
        args = ["gh", "api", "-X", "GET", path]
        for k, v in params.items():
            args += ["-f", f"{k}={v}"]
        r = subprocess.run(args, capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr or r.stdout)
        return json.loads(r.stdout)
    url = f"https://api.github.com/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "profile-refresh",
        **({"Authorization": f"Bearer {os.environ['GH_TOKEN']}"} if os.environ.get("GH_TOKEN") else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def fetch():
    if os.environ.get("FIXTURE"):
        return json.load(open(os.environ["FIXTURE"]))
    repos, page = [], 1
    while True:
        d = api("search/repositories", {"q": f"user:{LOGIN} fork:true", "per_page": 100, "page": page})
        repos += [{k: it.get(k) for k in ("name", "private", "language", "created_at", "pushed_at",
                                         "description", "fork")} for it in d["items"]]
        if len(d["items"]) < 100:
            break
        page += 1
    commits, capped = [], False
    for page in range(1, 11):  # the search API stops at 1,000 results
        d = None
        for attempt in range(3):
            try:
                d = api("search/commits", {"q": f"author:{LOGIN}", "sort": "author-date", "order": "desc",
                                           "per_page": 100, "page": page})
                break
            except Exception as e:  # usually GitHub's search rate limit: wait and try again
                print(f"commit search page {page} failed ({e}); waiting", file=sys.stderr)
                time.sleep(65)
        if d is None:
            # half the data would draw wrong charts, so keep yesterday's pictures instead
            sys.exit("commit search kept failing; leaving the old pictures in place")
        time.sleep(2)  # stay well under the search API's limits
        commits += [{"date": it["commit"]["author"]["date"], "repo": it["repository"]["name"],
                     "owner": it["repository"]["owner"]["login"],
                     "private": it["repository"].get("private", False)} for it in d["items"]]
        if len(d["items"]) < 100:
            break
    else:
        capped = True
    return {"repos": repos, "commits": commits, "capped": capped}


def crunch(raw):
    hide = set(CFG.get("hide_repos", []))
    allow = set(CFG.get("show_private", []))
    chart_hide = set(CFG.get("hide_from_charts", []))
    repos = [r for r in raw["repos"] if r["name"] not in hide]
    own = {r["name"]: r for r in repos if not r.get("fork")}

    def local(ts):
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))

    # 53 week heatmap, weeks start Monday, last column holds today
    end = TODAY
    start = end - dt.timedelta(days=end.weekday()) - dt.timedelta(weeks=52)
    per_day = collections.Counter()
    hours = [0] * 24
    by_repo = collections.Counter()
    by_repo_week = collections.defaultdict(collections.Counter)
    oldest = None
    for c in raw["commits"]:
        t = local(c["date"])               # the author's own local clock
        d = t.date()
        oldest = d if oldest is None or d < oldest else oldest
        if not (start <= d <= end):
            continue
        per_day[d] += 1
        hours[t.hour] += 1
        key = c["repo"] if (not c["private"] or c["repo"] in allow) else "__private__"
        if key not in chart_hide:
            by_repo[key] += 1
        by_repo_week[c["repo"]][(end - d).days // 7] += 1
    truncated = raw.get("capped") and oldest and oldest > start

    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    longest = cur = 0
    for d in days:
        cur = cur + 1 if per_day[d] else 0
        longest = max(longest, cur)
    current = 0
    for d in reversed(days):
        if per_day[d]:
            current += 1
        elif d != TODAY:
            break
    busiest = max(per_day.items(), key=lambda kv: kv[1]) if per_day else (TODAY, 0)

    # languages, weighted by commits in the window (own repos only)
    langs = collections.Counter()
    for name, n in by_repo_week.items():
        r = own.get(name)
        if r and r.get("language"):
            langs[r["language"]] += sum(n.values())
    if not langs:  # fall back to counting repos
        langs = collections.Counter(r["language"] for r in own.values() if r.get("language"))

    # repos started per half-year
    halves = collections.Counter()
    for r in own.values():
        t = local(r["created_at"]).astimezone(TZ)
        halves[(t.year, 1 if t.month <= 6 else 2)] += 1

    # recently pushed: public, or private ones you chose to show
    shown = [r for r in own.values() if (not r["private"]) or r["name"] in allow]
    recent = sorted(shown, key=lambda r: r["pushed_at"] or "", reverse=True)[:4]
    descs = {p["repo"]: p["body"] for p in CFG["projects"]}
    descs.update(CFG.get("descriptions", {}))
    for r in recent:
        r["spark"] = [by_repo_week[r["name"]][w] for w in range(11, -1, -1)]
        r["desc"] = descs.get(r["name"]) or r.get("description") or ""

    return dict(per_day=per_day, start=start, end=end, total=sum(per_day.values()),
                active=len(per_day), longest=longest, current=current, busiest=busiest,
                hours=hours, by_repo=by_repo, langs=langs, halves=halves, recent=recent,
                own=own, truncated=truncated,
                since=min((r['created_at'][:4] for r in own.values()), default=str(TODAY.year)),
                n_public=sum(not r["private"] for r in own.values()),
                n_private=sum(bool(r["private"]) for r in own.values()))


# ============================================================== look
FONTS = {  # key: (family, weight, file)
    "head": ("Chakra Petch", 700, "ChakraPetch-Bold.ttf"),
    "heads": ("Chakra Petch", 600, "ChakraPetch-SemiBold.ttf"),
    "sans": ("IBM Plex Sans", 400, "IBMPlexSans-Regular.ttf"),
    "sansm": ("IBM Plex Sans", 500, "IBMPlexSans-Medium.ttf"),
    "mono": ("JetBrains Mono", 500, "JetBrainsMono-Medium.ttf"),
    "pix": ("Silkscreen", 400, "Silkscreen-Regular.ttf"),
}
_tt = {k: TTFont(os.path.join(FONT_DIR, v[2])) for k, v in FONTS.items()}
USED = {k: set() for k in FONTS}

THEMES = {  # Rosé Pine: Dawn (light) and main (dark)
    "light": dict(bg="#faf4ed", box="#fffaf3", line="#e4dcd6", soft="#f2e9e1", ink="#575279",
                  muted="#797593", faint="#9893a5", c1="#907aa9", c2="#b4637a", c3="#ea9d34",
                  c4="#56949f", c5="#286983", c6="#d7827e"),
    "dark": dict(bg="#191724", box="#1f1d2e", line="#2f2c42", soft="#26233a", ink="#e0def4",
                 muted="#908caa", faint="#6e6a86", c1="#c4a7e7", c2="#eb6f92", c3="#f6c177",
                 c4="#9ccfd8", c5="#31748f", c6="#ebbcba"),
}
PALETTE = ["c1", "c2", "c3", "c4", "c6", "c5"]


def width(text, key, size):
    f = _tt[key]
    cmap, hmtx, upm = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    return sum((hmtx[cmap[ord(c)]][0] if ord(c) in cmap else upm * .5) for c in text) * size / upm


def wrap(text, key, size, maxw):
    lines, cur = [], ""
    for w_ in text.split(" "):
        t = (cur + " " + w_).strip()
        if width(t, key, size) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w_
    return lines + ([cur] if cur else [])


def T(x, y, text, key, size, cls="ink", anchor="start", extra=""):
    USED[key].update(text)
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" class="{cls} f-{key}" font-size="{size}"{a}{extra}>'
            f"{html.escape(text, quote=False)}</text>")


def para(x, y, text, key, size, maxw, lh, cls="muted"):
    lines = wrap(text, key, size, maxw)
    return "".join(T(x, y + i * lh, ln, key, size, cls) for i, ln in enumerate(lines)), len(lines)


def box(x, y, w, h, delay=0.0, cls="bx"):
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="12" class="{cls} rise" '
            f'style="animation-delay:{delay:.2f}s"/>')


def label(x, y, text, cls="faint"):
    return T(x, y, text.upper(), "pix", 10, cls, extra=' letter-spacing="1"')


def chip(x, y, text, cls="c1"):
    w = width(text, "mono", 11.5) + 18
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="22" rx="11" class="fill-{cls}" fill-opacity=".14"/>'
            + T(x + 9, y + 15, text, "mono", 11.5, cls)), w


def ago(ts):
    if not ts:
        return ""
    d = (NOW - dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))).days
    if d <= 0: return "pushed today"
    if d == 1: return "pushed yesterday"
    if d < 14: return f"pushed {d}d ago"
    if d < 60: return f"pushed {d // 7}w ago"
    return f"pushed {d // 30}mo ago"


def fmt(n):
    return f"{n:,}"


def css(t):
    cols = "".join(f".{k}{{fill:{t[k]}}} .fill-{k}{{fill:{t[k]}}} .s-{k}{{stroke:{t[k]}}}"
                   for k in ("c1", "c2", "c3", "c4", "c5", "c6"))
    fam = "".join(f".f-{k}{{font-family:'{v[0]}',{'ui-monospace,monospace' if k in ('mono','pix') else 'system-ui,sans-serif'};font-weight:{v[1]}}}"
                  for k, v in FONTS.items())
    return f"""
.ink{{fill:{t['ink']}}} .muted{{fill:{t['muted']}}} .faint{{fill:{t['faint']}}} .bgc{{fill:{t['bg']}}}
.bx{{fill:{t['box']};stroke:{t['line']};stroke-width:1}} .soft{{fill:{t['soft']}}} .s-line{{stroke:{t['line']}}}
.s-faint{{stroke:{t['faint']}}} {cols} {fam}
@keyframes rise{{from{{opacity:0;transform:translateY(6px)}}to{{opacity:1;transform:none}}}}
@keyframes fade{{from{{opacity:0}}to{{opacity:1}}}}
@keyframes grow{{from{{transform:scaleY(0)}}to{{transform:scaleY(1)}}}}
@keyframes growx{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
@keyframes draw{{from{{stroke-dashoffset:var(--len)}}to{{stroke-dashoffset:0}}}}
@keyframes blink{{0%,49%{{opacity:1}}50%,100%{{opacity:0}}}}
@keyframes zzz{{0%{{opacity:0;transform:translate(0,6px)}}30%{{opacity:1}}100%{{opacity:0;transform:translate(16px,-26px)}}}}
@keyframes breathe{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(-2px)}}}}
.rise{{animation:rise .6s ease-out both}}
.fade{{animation:fade .5s ease-out both}}
.grow{{animation:grow .8s cubic-bezier(.3,1.2,.5,1) both;transform-box:fill-box;transform-origin:bottom}}
.growx{{animation:growx .9s cubic-bezier(.3,1,.5,1) both;transform-box:fill-box;transform-origin:left}}
.blink{{animation:blink 1.1s steps(1) infinite}}
.z{{animation:zzz 3.6s ease-in-out infinite;transform-box:fill-box}}
.breathe{{animation:breathe 4s ease-in-out infinite}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
"""


def font_faces():
    out = []
    for k, (fam, wt, fn) in FONTS.items():
        if not USED[k]:
            continue
        opts = subset.Options()
        opts.flavor = "woff2"
        opts.layout_features = ["kern", "liga"]
        opts.notdef_outline = True
        f = TTFont(os.path.join(FONT_DIR, fn))
        s = subset.Subsetter(opts)
        s.populate(text="".join(sorted(USED[k] | {" "})))
        s.subset(f)
        buf = io.BytesIO()
        f.flavor = "woff2"
        f.save(buf)
        out.append(f"@font-face{{font-family:'{fam}';font-weight:{wt};"
                   f"src:url(data:font/woff2;base64,{base64.b64encode(buf.getvalue()).decode()}) format('woff2')}}")
    return "\n".join(out)


def frame(theme, h, body, title, desc):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" '
            f'role="img" aria-labelledby="t d">\n<title id="t">{html.escape(title)}</title>\n'
            f'<desc id="d">{html.escape(desc)}</desc>\n<style>\n/*FONTS*/\n{css(THEMES[theme])}</style>\n'
            f'<rect width="{W}" height="{h}" rx="16" class="bgc"/>\n{body}\n</svg>\n')


# ============================================================== pixel bits
def pixels(x, y, rows, s, cmap, extra=""):
    out = []
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch in cmap:
                out.append(f'<rect x="{x + i * s:.1f}" y="{y + j * s:.1f}" width="{s}" height="{s}" class="{cmap[ch]}"/>')
    return f"<g{extra}>{''.join(out)}</g>"


LAPTOP = [
    "  ##############  ",
    "  #............#  ",
    "  #............#  ",
    "  #..--....--..#  ",
    "  #............#  ",
    "  #.....oo.....#  ",
    "  #............#  ",
    "  ##############  ",
    "##################",
    " ################ ",
]
CAR = [
    "    ######    ",
    "   #......#   ",
    "##############",
    "#oo########oo#",
    " @@        @@ ",
]


# ============================================================== panels
def panel_hero(d):
    s, y = [], P
    # --- intro box
    lw, rw_ = 540, CW - 540 - G
    h1 = 236
    s.append(box(P, y, lw, h1, 0))
    s.append(label(P + 22, y + 30, f"player one · online since {d['since']}"))
    s.append(T(P + 20, y + 86, CFG["name"], "head", 58, "ink", extra=' letter-spacing="2"'))
    a, b = CFG["tagline"]
    s.append(T(P + 22, y + 122, a, "sansm", 19, "ink"))
    s.append(T(P + 22 + width(a, "sansm", 19), y + 122, b, "sansm", 19, "c2"))
    p, _ = para(P + 22, y + 152, CFG["bio"], "sans", 14, lw - 44, 21, "muted")
    s.append(p)
    # --- status box with sleepy pixel laptop
    x2 = P + lw + G
    s.append(box(x2, y, rw_, h1, .08))
    s.append(label(x2 + 20, y + 30, "status"))
    tx, ty, tw = x2 + 20, y + 44, rw_ - 40
    s.append(f'<rect x="{tx}" y="{ty}" width="{tw}" height="64" rx="8" class="soft"/>')
    for i, c in enumerate(("c2", "c3", "c4")):
        s.append(f'<circle cx="{tx + 14 + i * 12}" cy="{ty + 12}" r="3.5" class="{c}"/>')
    s.append(T(tx + 14, ty + 36, CFG["terminal"][0], "mono", 12, "muted"))
    s.append(T(tx + 14, ty + 54, CFG["terminal"][1], "mono", 13, "ink"))
    cx = tx + 14 + width(CFG["terminal"][1], "mono", 13) + 4
    s.append(f'<rect x="{cx:.1f}" y="{ty + 42}" width="8" height="15" class="c3 blink"/>')
    ps = 6
    lx, ly = x2 + 34, y + 128
    s.append(pixels(lx, ly, LAPTOP, ps, {"#": "fill-c1", "-": "ink", "o": "fill-c2"}, ' class="breathe"'))
    for i, (dx, dy, sz) in enumerate(((128, 6, 16), (142, -12, 13), (154, -28, 10))):
        s.append(T(lx + dx, ly + dy + 20, "z", "pix", sz, "faint z", extra=f' style="animation-delay:{i * 1.1:.1f}s"'))
    s.append(T(x2 + 20, y + h1 - 18, CFG["status_line"], "mono", 11.5, "faint"))
    y += h1 + G

    # --- tiles
    tw_ = (CW - 3 * G) / 4
    tiles = [
        (fmt(d["total"]) + ("+" if d["truncated"] else ""), "commits", "in the last 12 months", "c1"),
        (fmt(d["active"]), "days", "with at least one commit", "c4"),
        (str(d["longest"]), "day streak", (f"longest · current: {d['current']}" if d["current"] > 1 else "longest in a year"), "c3"),
        (fmt(d["n_public"] + d["n_private"]), "repos", f"{d['n_public']} public · {d['n_private']} private", "c2"),
    ]
    for i, (num, unit, sub, c) in enumerate(tiles):
        x = P + i * (tw_ + G)
        s.append(box(x, y, tw_, 98, .15 + i * .06))
        s.append(T(x + 18, y + 50, num, "head", 33, c))
        s.append(T(x + 22 + width(num, "head", 33), y + 50, unit, "heads", 14, "ink"))
        s.append(T(x + 18, y + 76, sub, "mono", 11, "muted"))
    y += 98 + G

    # --- heatmap
    hh = 196
    s.append(box(P, y, CW, hh, .4))
    s.append(label(P + 20, y + 30, "commit heatmap · last 53 weeks"))
    bd, bn = d["busiest"]
    note = f"busiest day: {bd.strftime('%b')} {bd.day}, {bn} commits"
    s.append(T(W - P - 20, y + 30, note, "mono", 11, "muted", "end"))
    nz = sorted(v for v in d["per_day"].values() if v)
    q = [nz[int(len(nz) * f)] for f in (.25, .5, .75)] if nz else [1, 2, 3]
    cell, gap = 11.6, 3
    gx, gy = P + 48, y + 62
    for i, nm in enumerate(("Mon", "Wed", "Fri")):
        s.append(T(P + 20, gy + (i * 2) * (cell + gap) + 9.5, nm, "mono", 9.5, "faint"))
    day, col, last_month = d["start"], 0, None
    cells = []
    while day <= d["end"]:
        r = day.weekday()
        if r == 0:
            if day.month != last_month and day.day <= 7:
                s.append(T(gx + col * (cell + gap), gy - 8, day.strftime("%b"), "mono", 9.5, "faint"))
                last_month = day.month
        n = d["per_day"][day]
        lvl = 0 if not n else 1 + sum(n > v for v in q)
        cls = "soft" if lvl == 0 else "fill-c1"
        op = ["", ' fill-opacity=".3"', ' fill-opacity=".55"', ' fill-opacity=".8"', ""][lvl]
        cells.append(f'<rect x="{gx + col * (cell + gap):.1f}" y="{gy + r * (cell + gap):.1f}" width="{cell}" '
                     f'height="{cell}" rx="2.5" class="{cls}"{op}/>')
        if r == 6:
            col += 1
        day += dt.timedelta(days=1)
    s.append(f'<g class="fade" style="animation-delay:.6s">{"".join(cells)}</g>')
    ly_ = gy + 7 * (cell + gap) + 18
    foot = "auto-refreshed " + TODAY.strftime("%b %d, %Y") + (" · from my latest 1,000 commits" if d["truncated"] else "")
    s.append(T(P + 48, ly_, foot, "mono", 10, "faint"))
    lx_ = W - P - 20 - 5 * (cell + gap) - 70
    s.append(T(lx_, ly_, "less", "mono", 10, "faint"))
    for i, op in enumerate(("", ".3", ".55", ".8", "1")):
        cls = "soft" if i == 0 else "fill-c1"
        o = f' fill-opacity="{op}"' if op else ""
        s.append(f'<rect x="{lx_ + 32 + i * (cell + gap):.1f}" y="{ly_ - 10}" width="{cell}" height="{cell}" rx="2.5" class="{cls}"{o}/>')
    s.append(T(lx_ + 32 + 5 * (cell + gap) + 4, ly_, "more", "mono", 10, "faint"))
    y += hh + G

    # --- commit o'clock + where commits went
    bw = (CW - G) / 2
    bh = 236
    s.append(box(P, y, bw, bh, .55))
    s.append(label(P + 20, y + 30, "commit o'clock · local time"))
    hrs = d["hours"]
    mx = max(hrs) or 1
    peak = hrs.index(max(hrs))
    late = sum(hrs[h] for h in (22, 23, 0, 1, 2, 3, 4))
    pct = round(100 * late / (sum(hrs) or 1))
    s.append(T(P + 20, y + 58, f"{pct}% after 10 PM", "heads", 20, "c2"))
    s.append(T(P + 20, y + 78, f"peak hour: {peak % 12 or 12} {'AM' if peak < 12 else 'PM'}. the laptop sleeps, I don't.", "mono", 11, "muted"))
    cx0, base, ch = P + 22, y + bh - 40, 108
    bwid = (bw - 44) / 24
    bars = []
    for hgt in range(24):
        v = hrs[hgt] / mx * ch
        night = hgt >= 22 or hgt <= 4
        bars.append(f'<rect x="{cx0 + hgt * bwid + 1.5:.1f}" y="{base - max(v, 2):.1f}" width="{bwid - 3:.1f}" '
                    f'height="{max(v, 2):.1f}" rx="2" class="{"fill-c2" if night else "fill-c1"} grow" '
                    f'style="animation-delay:{.7 + hgt * .025:.2f}s"/>')
    s.append("".join(bars))
    s.append(f'<line x1="{cx0}" y1="{base + .5}" x2="{cx0 + 24 * bwid}" y2="{base + .5}" class="s-line"/>')
    for hgt, lab in ((0, "12a"), (6, "6a"), (12, "12p"), (18, "6p")):
        s.append(T(cx0 + hgt * bwid + bwid / 2, base + 17, lab, "mono", 10, "faint", "middle"))

    x2 = P + bw + G
    s.append(box(x2, y, bw, bh, .6))
    s.append(label(x2 + 20, y + 30, "where the commits went"))
    top = d["by_repo"].most_common()
    priv = d["by_repo"].get("__private__", 0)
    rows = [(n, c) for n, c in top if n != "__private__"][:5]
    if priv:
        rows.append(("private stuff", priv))
    rows = sorted(rows, key=lambda r: -r[1])[:6]
    mxr = rows[0][1] if rows else 1
    ry, labw = y + 56, 118
    barw = bw - 40 - labw - 40
    for i, (n, c) in enumerate(rows):
        yy = ry + i * 28
        nm = n if len(n) <= 15 else n[:14] + "…"
        s.append(T(x2 + 20, yy + 12, nm, "mono", 11.5, "ink"))
        L = max(c / mxr * barw, 3)
        col = PALETTE[i % len(PALETTE)]
        s.append(f'<rect x="{x2 + 20 + labw:.1f}" y="{yy + 1}" width="{L:.1f}" height="14" rx="4" '
                 f'class="fill-{col} growx" style="animation-delay:{.8 + i * .07:.2f}s"/>')
        s.append(T(x2 + 26 + labw + L, yy + 12.5, fmt(c), "mono", 11, "muted"))
    y += bh + P
    return int(y), "".join(s)


def spark(x, y, w, h, vals, col):
    mx = max(vals) or 1
    n = len(vals)
    pts = [(x + i * w / (n - 1), y + h - v / mx * h) for i, v in enumerate(vals)]
    line = "M" + "L".join(f"{a:.1f} {b:.1f}" for a, b in pts)
    area = line + f"L{x + w:.1f} {y + h:.1f}L{x:.1f} {y + h:.1f}Z"
    L = sum(math.dist(pts[i], pts[i + 1]) for i in range(n - 1))
    return (f'<path d="{area}" class="fill-{col}" fill-opacity=".14"/>'
            f'<path d="{line}" fill="none" class="s-{col}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" '
            f'stroke-dasharray="{L:.0f}" style="--len:{L:.0f};animation:draw 1.2s .5s ease-out both"/>')


def panel_work(d):
    s, y = [], P
    # --- recently pushed (live)
    rec = d["recent"]
    rh = 46 + len(rec) * 52 + 8
    s.append(box(P, y, CW, rh, 0))
    s.append(label(P + 20, y + 30, "on the workbench · most recent pushes"))
    for i, r in enumerate(rec):
        yy = y + 52 + i * 52
        col = PALETTE[i % len(PALETTE)]
        if i:
            s.append(f'<line x1="{P + 20}" y1="{yy - 10}" x2="{W - P - 20}" y2="{yy - 10}" class="s-line"/>')
        s.append(f'<circle cx="{P + 26}" cy="{yy + 10}" r="4" class="{col}"/>')
        s.append(T(P + 40, yy + 15, r["name"], "heads", 17, "ink"))
        meta = (r.get("language") or "") + ("  ·  private" if r["private"] else "")
        s.append(T(P + 40, yy + 34, meta.strip(" ·"), "mono", 10.5, "faint"))
        dx = P + 230
        wl = wrap(r["desc"], "sans", 13, 400) or [""]
        desc = wl[0]
        if len(wl) > 1:
            while width(desc + "…", "sans", 13) > 400:
                desc = desc.rsplit(" ", 1)[0]
            desc += "…"
        s.append(T(dx, yy + 15, desc, "sans", 13, "muted"))
        s.append(T(dx, yy + 34, ago(r["pushed_at"]), "mono", 10.5, col))
        s.append(spark(W - P - 150, yy - 2, 128, 34, r["spark"], col))
    s.append(T(W - P - 20, y + 30, "commits per week, last 12", "mono", 10, "faint", "end"))
    y += rh + G

    # --- projects
    s.append(T(P + 2, y + 30, "THINGS I BUILD FOR FUN", "head", 24, "ink", extra=' letter-spacing="1"'))
    s.append(T(P + 4 + width("THINGS I BUILD FOR FUN", "head", 24) + 30, y + 29, "(the hard part had my fingerprints on it)", "mono", 11.5, "muted"))
    y += 48
    cw = (CW - G) / 2
    projs = CFG["projects"]
    for rowi in range(0, len(projs), 2):
        pair = projs[rowi:rowi + 2]
        hs = [110 + len(wrap(p["body"], "sans", 13.5, cw - 40)) * 20 + 44 for p in pair]
        bh = max(hs)
        for j, p in enumerate(pair):
            i = rowi + j
            x = P + j * (cw + G)
            col = PALETTE[i % len(PALETTE)]
            s.append(box(x, y, cw, bh, .1 + i * .06))
            s.append(f'<rect x="{x + 20}" y="{y + 20}" width="26" height="4" rx="2" class="fill-{col}"/>')
            s.append(label(x + 54, y + 26, f"{i + 1:02d}"))
            s.append(T(x + 20, y + 54, p["name"], "head", 22, "ink"))
            r = d["own"].get(p.get("repo", ""))
            if r:
                meta = ("private · ask for a tour" if r["private"] else ago(r["pushed_at"]))
                s.append(T(x + cw - 20, y + 26, meta, "mono", 10.5, "faint", "end"))
            cx = x + 20
            for tg in p["tags"]:
                c_, w_ = chip(cx, y + 66, tg, col)
                s.append(c_)
                cx += w_ + 6
            pp, n = para(x + 20, y + 110, p["body"], "sans", 13.5, cw - 40, 20, "muted")
            s.append(pp)
            s.append(T(x + 20, y + 110 + n * 20 + 8, "→ " + p["note"], "mono", 11.5, col))
        y += bh + G

    # --- also shipped
    n = len(CFG["also"])
    aw = (CW - (n - 1) * G) / n
    hs = [62 + len(wrap(a["body"], "sans", 13, aw - 36)) * 19 for a in CFG["also"]]
    ah = max(hs) + 4
    for i, a in enumerate(CFG["also"]):
        x = P + i * (aw + G)
        s.append(box(x, y, aw, ah, .5 + i * .06, "bx"))
        s.append(label(x + 18, y + 26, "also shipped"))
        s.append(T(x + 18, y + 50, a["name"], "heads", 16, PALETTE[(i + 2) % 6]))
        pp, _ = para(x + 18, y + 72, a["body"], "sans", 13, aw - 36, 19, "muted")
        s.append(pp)
    y += ah + P
    return int(y), "".join(s)


def donut(cx, cy, r, sw, parts):
    tot = sum(v for _, v, _ in parts) or 1
    C = 2 * math.pi * r
    out, acc = [], 0.0
    for i, (_, v, col) in enumerate(parts):
        L = v / tot * C
        gap = 3 if len(parts) > 1 else 0
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" class="s-{col}" stroke-width="{sw}" '
                   f'stroke-dasharray="{max(L - gap, .1):.2f} {C:.2f}" stroke-dashoffset="{-acc:.2f}" '
                   f'transform="rotate(-90 {cx} {cy})" style="--len:{L:.1f};animation:fade .6s {.4 + i * .12:.2f}s both"/>')
        acc += L
    return "".join(out)


def panel_stack(d):
    s, y = [], P
    lw = 520
    rw_ = CW - lw - G
    # --- stack chips
    rows = CFG["stack"]
    sh = 44 + len(rows) * 50 + 6
    s.append(box(P, y, lw, sh, 0))
    s.append(label(P + 20, y + 30, "stack · what my hands reach for"))
    for i, (grp, items) in enumerate(rows):
        yy = y + 48 + i * 50
        s.append(T(P + 20, yy + 15, grp, "mono", 11, "faint"))
        cx = P + 130
        col = PALETTE[i % len(PALETTE)]
        for it in items:
            c_, w_ = chip(cx, yy, it, col)
            if cx + w_ > P + lw - 16:
                break
            s.append(c_)
            cx += w_ + 6
    # --- languages donut (live)
    x2 = P + lw + G
    s.append(box(x2, y, rw_, sh, .08))
    s.append(label(x2 + 20, y + 30, "languages · by commits"))
    lg = d["langs"].most_common()
    parts = [(n, v, PALETTE[i]) for i, (n, v) in enumerate(lg[:5])]
    rest = sum(v for _, v in lg[5:])
    if rest:
        parts.append(("other", rest, "c5"))
    tot = sum(v for _, v, _ in parts) or 1
    r = 52
    cxx, cyy = x2 + 20 + r + 6, y + 50 + (sh - 50) / 2
    s.append(donut(cxx, cyy, r, 16, parts))
    s.append(T(cxx, cyy + 6, f"{len(d['langs'])}", "head", 22, "ink", "middle"))
    s.append(T(cxx, cyy + 20, "langs", "mono", 9.5, "faint", "middle"))
    lx = cxx + r + 26
    for i, (n, v, col) in enumerate(parts):
        yy = y + 58 + i * 25
        s.append(f'<rect x="{lx}" y="{yy - 9}" width="10" height="10" rx="2" class="fill-{col}"/>')
        s.append(T(lx + 16, yy, n if len(n) < 11 else n[:10] + "…", "mono", 11.5, "ink"))
        s.append(T(x2 + rw_ - 18, yy, f"{round(100 * v / tot)}%", "mono", 11, "muted", "end"))
    y += sh + G

    # --- the climb (live)
    ch_h = 230
    s.append(box(P, y, CW, ch_h, .2))
    s.append(label(P + 20, y + 30, "the climb · repos started per half-year"))
    hv = d["halves"]
    keys = sorted(hv)
    if keys:
        (y0, h0), (y1, h1) = keys[0], (TODAY.year, 1 if TODAY.month <= 6 else 2)
        keys, k = [], (y0, h0)
        while k <= (y1, h1):
            keys.append(k)
            k = (k[0], 2) if k[1] == 1 else (k[0] + 1, 1)
    mx = max(hv.values()) if hv else 1
    base, top = y + ch_h - 44, y + 62
    slot = (CW - 40) / max(len(keys), 1)
    bwid = min(56, slot * .55)
    for i, k in enumerate(keys):
        v = hv.get(k, 0)
        bx_ = P + 20 + i * slot + (slot - bwid) / 2
        hgt = max(v / mx * (base - top), 2)
        col = "c3" if i == len(keys) - 1 else "c1"
        s.append(f'<rect x="{bx_:.1f}" y="{base - hgt:.1f}" width="{bwid:.1f}" height="{hgt:.1f}" rx="5" '
                 f'class="fill-{col} grow" fill-opacity="{1 if i == len(keys) - 1 else .85}" style="animation-delay:{.4 + i * .1:.2f}s"/>')
        s.append(T(bx_ + bwid / 2, base - hgt - 8, str(v), "heads", 15, col, "middle"))
        s.append(T(bx_ + bwid / 2, base + 20, f"{k[0]} H{k[1]}", "mono", 10.5, "faint", "middle"))
    s.append(f'<line x1="{P + 20}" y1="{base + .5}" x2="{W - P - 20}" y2="{base + .5}" class="s-line"/>')
    s.append(T(W - P - 20, y + 30, "this half so far, in gold", "mono", 10, "faint", "end"))
    y += ch_h + G

    # --- off keyboard + house rules
    bw = (CW - G) / 2
    rules = CFG["rules"]
    rl = [wrap(r_, "sans", 13.5, bw - 70) for r_ in rules]
    hh = max(56 + sum(len(l) * 19 + 12 for l in rl) + 8, 200)
    s.append(box(P, y, bw, hh, .3))
    s.append(label(P + 20, y + 30, "off the keyboard"))
    s.append(pixels(P + bw - 20 - 14 * 5, y + 18, CAR, 5, {"#": "fill-c2", ".": "fill-c4", "o": "fill-c3", "@": "ink"}))
    cx, cy = P + 20, y + 56
    for i, it in enumerate(CFG["off_keyboard"]):
        c_, w_ = chip(cx, cy, it, PALETTE[(i + 1) % 6])
        if cx + w_ > P + bw - 18:
            cx, cy = P + 20, cy + 30
            c_, w_ = chip(cx, cy, it, PALETTE[(i + 1) % 6])
        s.append(c_)
        cx += w_ + 6
    x2 = P + bw + G
    s.append(box(x2, y, bw, hh, .36))
    s.append(label(x2 + 20, y + 30, "house rules"))
    yy = y + 58
    for i, lines in enumerate(rl):
        s.append(T(x2 + 20, yy, f"{i + 1:02d}", "head", 15, PALETTE[i % 6]))
        for j, ln in enumerate(lines):
            s.append(T(x2 + 50, yy + j * 19, ln, "sans", 13.5, "ink"))
        yy += len(lines) * 19 + 12
    y += hh + 12
    s.append(T(P + 4, y + 12, f"rebuilt by a GitHub Action every morning · last run {TODAY.strftime('%b %d, %Y')}", "mono", 10.5, "faint"))
    y += 12 + P - 6
    return int(y), "".join(s)


# ============================================================== main
def main():
    raw = fetch()
    if os.environ.get("SAVE_FIXTURE"):
        json.dump(raw, open(os.environ["SAVE_FIXTURE"], "w"))
    d = crunch(raw)
    os.makedirs(OUT, exist_ok=True)
    panels = {
        "hero": (panel_hero, "Maxxhaj", "Intro, live commit stats, heatmap, commit hours and busiest repos."),
        "work": (panel_work, "Things I build", "Most recent pushes and the projects I build for fun."),
        "stack": (panel_stack, "Stack", "Tools I use, languages by commits, repos started per half-year, hobbies and house rules."),
    }
    built = {}
    for name, (fn, title, desc) in panels.items():
        h, body = fn(d)
        built[name] = (h, body, title, desc)
    faces = font_faces()   # after every panel, so all glyphs are known
    for name, (h, body, title, desc) in built.items():
        for theme in THEMES:
            svg = frame(theme, h, body, title, desc).replace("/*FONTS*/", faces)
            with open(os.path.join(OUT, f"{name}-{theme}.svg"), "w", encoding="utf-8") as f:
                f.write(svg)
        print(f"{name}: {h}px")


if __name__ == "__main__":
    main()
