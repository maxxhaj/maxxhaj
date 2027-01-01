#!/usr/bin/env python3
"""MAXXHAJ profile, night shift edition. Builds every picture in ./assets.

Runs every morning in GitHub Actions (.github/workflows/refresh.yml):
  1. scripts/agent.py trains the Drunk Driver car a little more
  2. this script pulls live GitHub data (scripts/data.py) and redraws everything

Look: the same design as maxxhaj.github.io. Flat color, slanted cuts, one red car.
Dark mode gets the night, light mode gets the morning after.

Local run:   USE_GH_CLI=1 python3 scripts/build.py
             FIXTURE=data.json python3 scripts/build.py   (no network)
"""
import base64, datetime as dt, html, io, json, math, os, sys

from fontTools import subset
from fontTools.ttLib import TTFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as D          # noqa: E402
import agent as A         # noqa: E402
from drawings import DRAWINGS  # noqa: E402

ROOT, CFG, TODAY, NOW = D.ROOT, D.CFG, D.TODAY, D.NOW
OUT = os.path.join(ROOT, "assets")
FONT_DIR = os.path.join(ROOT, "fonts")
W, P, G = 900, 26, 18
CW = W - 2 * P

# ============================================================== type
FONTS = {  # key: (family, weight, file)
    "disp": ("Anybody", 850, "Anybody-NightShift.ttf"),
    "sans": ("Instrument Sans", 400, "InstrumentSans-Regular.ttf"),
    "sanb": ("Instrument Sans", 600, "InstrumentSans-SemiBold.ttf"),
}
_tt = {k: TTFont(os.path.join(FONT_DIR, v[2])) for k, v in FONTS.items()}
USED = {k: set() for k in FONTS}

# ============================================================== paint
# red, blue, purp and yel are roles: each theme picks the tone that reads on its background
THEMES = {
    "light": dict(bg="#E9EDF4", box="#FFFFFF", ink="#0E0E14", muted="#3A3D4E", faint="#5A5F75",
                  line="#0E0E14", red="#D9142F", blue="#2B3C9C", purp="#7A0A30", yel="#FFB45E",
                  bgtext="#FFFFFF", disc="#FFB45E", car="day"),
    "dark": dict(bg="#0F1540", box="#1A2256", ink="#FFFFFF", muted="#D5DCFA", faint="#A3AEE0",
                 line="#FFFFFF", red="#FF2436", blue="#54E6DA", purp="#FFB45E", yel="#FFB45E",
                 bgtext="#0E0E14", disc="#FFE9B4", car="night"),
}
SLANT = math.tan(math.radians(12))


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


_ids = [0]


def cid(p="c"):
    _ids[0] += 1
    return f"{p}{_ids[0]}"


def card(x, y, w, h, delay=0.0):
    """a flat square panel."""
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" class="bx rise" '
            f'style="animation-delay:{delay:.2f}s"/>')


def skew(x, y, w, h, cls):
    """a slanted bar, same 12 degree lean as the letters."""
    k = h * SLANT
    return f'<path d="M{x + k:.1f},{y:.1f} H{x + w + k:.1f} L{x + w:.1f},{y + h:.1f} H{x:.1f} Z" class="{cls}"/>'


def stripes(y, x=P, w=CW):
    """the livery: five slanted stripes."""
    out, gap, unit = [], 14, (w - 4 * 14) / 15
    for n, c in ((5, "red"), (2, "yel"), (3, "glass"), (1, "teal"), (4, "glass")):
        out.append(skew(x, y, unit * n, 7, c))
        x += unit * n + gap
    return "".join(out)


def label(x, y, text, cls="faint", anchor="start"):
    return T(x, y, text, "sanb", 13, cls, anchor)


def fmt(n):
    return f"{n:,}"


def ago(ts):
    if not ts:
        return ""
    d = (NOW - dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))).days
    if d <= 0: return "pushed today"
    if d == 1: return "pushed yesterday"
    if d < 14: return f"pushed {d}d ago"
    if d < 60: return f"pushed {d // 7}w ago"
    return f"pushed {d // 30}mo ago"


# ============================================================== shapes
def xbar(cx, cy, L, t, ang):
    a = math.radians(ang)
    dx, dy, nx, ny = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
    pts = [(cx + s * dx * L / 2 + u * nx * t / 2, cy + s * dy * L / 2 + u * ny * t / 2)
           for s, u in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return "M" + " L".join(f"{p:.1f},{q:.1f}" for p, q in pts) + " Z"


def xpath(cx, cy, s, t):
    return xbar(cx, cy, s * 1.414, t, 45) + " " + xbar(cx, cy, s * 1.414, t, 135)


# ============================================================== frame
def css(t):
    cols = "".join(f".{k}{{fill:{t[k]}}} .fill-{k}{{fill:{t[k]}}} .s-{k}{{stroke:{t[k]}}}"
                   for k in ("red", "blue", "purp", "yel", "ink", "muted", "faint", "disc"))
    fam = "".join(f".f-{k}{{font-family:'{v[0]}',system-ui,sans-serif;font-weight:{v[1]}{';font-style:italic;letter-spacing:-.025em' if k == 'disp' else ''}}}"
                  for k, v in FONTS.items())
    return f"""
.bgc{{fill:{t['bg']}}} .bgtext{{fill:{t['bgtext']}}} .bx{{fill:{t['box']}}} .glass{{fill:#2B3C9C}} .teal{{fill:#54E6DA}} .on-d{{fill:#FFF}} .on-l{{fill:#0E0E14}} .s-line{{stroke:{t['line']}}}
{cols} {fam}
@keyframes rise{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
@keyframes roll{{from{{transform:translateX(-960px)}}to{{transform:none}}}}
.roll{{animation:roll .9s cubic-bezier(.16,1,.3,1)}}
@keyframes fade{{from{{opacity:0}}to{{opacity:1}}}}
@keyframes pop{{from{{transform:scale(0)}}to{{transform:scale(1)}}}}
@keyframes draw{{from{{stroke-dashoffset:var(--len)}}to{{stroke-dashoffset:0}}}}
@keyframes grow{{from{{transform:scaleY(0)}}to{{transform:scaleY(1)}}}}
.rise{{animation:rise .6s ease-out both}}
.fade{{animation:fade .6s ease-out both}}
.pop{{animation:pop .4s cubic-bezier(.3,1.6,.5,1) both;transform-box:fill-box;transform-origin:center}}
.grow{{animation:grow .8s cubic-bezier(.3,1.2,.5,1) both;transform-box:fill-box;transform-origin:bottom}}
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
        out.append(f"@font-face{{font-family:'{fam}';font-style:{'italic' if k == 'disp' else 'normal'};font-weight:{wt};"
                   f"src:url(data:font/woff2;base64,{base64.b64encode(buf.getvalue()).decode()}) format('woff2')}}")
    return "\n".join(out)


def car(theme):
    """the MAXX car, embedded so the picture needs nothing external."""
    fn = os.path.join(OUT, "logo", f"car-{THEMES[theme]['car']}.svg")
    return "data:image/svg+xml;base64," + base64.b64encode(open(fn, "rb").read()).decode()


def frame(theme, h, body, title, desc, secret=""):
    t = THEMES[theme]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" '
            f'role="img" aria-labelledby="t d">\n<title id="t">{html.escape(title)}</title>\n'
            f'<desc id="d">{html.escape(desc)}</desc>\n'
            + (f'<!-- {secret} -->\n' if secret else "")
            + f'<style>\n/*FONTS*/\n{css(t)}</style>\n'
            f'<rect width="{W}" height="{h}" class="bgc"/>\n{body.replace("/*CAR*/", car(theme))}\n</svg>\n')


# ============================================================== panels
def rule(s, y, left, right):
    s.append(T(P, y + 34, left, "disp", 34, "ink"))
    if right:
        s.append(T(W - P, y + 32, right, "sans", 13, "faint", "end"))


def panel_hero(d):
    """night in dark mode, sunrise in light mode. the car rolls in once and parks."""
    a, b = (t.strip().replace("'", "’") for t in CFG["tagline"])
    s, y, size = [], 92, 64
    for ln in wrap(a, "disp", size, 560) + wrap(b, "disp", size, 560):
        s.append(T(P, y, ln, "disp", size, "ink"))
        y += 66
    p, n = para(P, y - 12, CFG["bio"], "sans", 17, 480, 26, "muted")
    s.append(p)
    cw_, ch = CW, CW * 386 / 1900
    road = max(y + n * 26 + 24 + ch, 480)
    s.append(f'<circle cx="{W - P - 190}" cy="{road - ch - 62:.0f}" r="128" class="disc"/>')
    s.append(f'<image class="roll" x="{P}" y="{road - ch:.1f}" width="{cw_}" height="{ch:.1f}" href="/*CAR*/"/>')
    s.append(f'<rect x="0" y="{road:.1f}" width="{W}" height="5" class="ink"/>')
    s.append(stripes(road + 24))
    return int(road + 52), "".join(s)


def panel_stats(d):
    s, y = [], P
    rule(s, y, "The odometer", "live from GitHub, redrawn every morning")
    y += 62
    tiles = [
        (fmt(d["total"]) + ("+" if d["truncated"] else ""), "commits in 12 months", "red"),
        (fmt(d["active"]), "days with a commit", "blue"),
        (str(d["longest"]), f"days, longest streak (now {d['current']})", "purp"),
        (fmt(d["n_public"] + d["n_private"]), "repos" + (f", {d['n_private']} private" if d["n_private"] else ", all public"), "ink"),
    ]
    tw = (CW - 3 * G) / 4
    for i, (num, sub, c) in enumerate(tiles):
        x = P + i * (tw + G)
        s.append(T(x, y + 50, num, "disp", 60, c))
        s.append(T(x, y + 78, sub, "sans", 14, "muted"))
    y += 102
    hh = 190
    s.append(card(P, y, CW, hh, .2))
    s.append(label(P + 18, y + 26, "53 weeks, one dot a day"))
    bd, bn = d["busiest"]
    s.append(T(W - P - 18, y + 26, f"loudest day: {bd.strftime('%b').lower()} {bd.day}, {bn} commits", "sans", 12, "muted", "end"))
    nz = sorted(v for v in d["per_day"].values() if v)
    q = [nz[int(len(nz) * f)] for f in (.25, .5, .75)] if nz else [1, 2, 3]
    step_ = (CW - 70) / 53
    gx, gy = P + 50, y + 66
    for i, nm in enumerate(("mon", "wed", "fri")):
        s.append(T(P + 18, gy + (i * 2) * step_ + 4, nm, "sans", 12, "faint"))
    day, col, last_month, cells = d["start"], 0, None, []
    while day <= d["end"]:
        r = day.weekday()
        if r == 0 and day.month != last_month and day.day <= 7:
            s.append(T(gx + col * step_ - 3, gy - 12, day.strftime("%b").lower(), "sans", 12, "faint"))
            last_month = day.month
        n = d["per_day"][day]
        lvl = 0 if not n else 1 + sum(n > v for v in q)
        cx_, cy_ = gx + col * step_, gy + r * step_
        if lvl == 0:
            cells.append(f'<circle cx="{cx_:.1f}" cy="{cy_:.1f}" r="1.3" class="faint"/>')
        else:
            rr = [0, 2.6, 3.7, 4.8, 6.0][lvl]
            c = "red" if lvl < 4 else "purp"
            cells.append(f'<circle cx="{cx_:.1f}" cy="{cy_:.1f}" r="{rr}" class="{c}"/>')
        if r == 6:
            col += 1
        day += dt.timedelta(days=1)
    s.append(f'<g class="fade" style="animation-delay:.5s">{"".join(cells)}</g>')
    foot = "refreshed " + TODAY.strftime("%d %b %Y").lower() + (", from my latest 1,000 commits" if d["truncated"] else "")
    s.append(T(gx - 4, y + hh - 14, foot, "sans", 12, "faint"))
    y += hh + G + 6
    bw, bh = (CW - G) / 2, 150
    s.append(card(P, y, bw, bh, .3))
    s.append(label(P + 18, y + 26, "When I commit (IST)"))
    mxh = max(d["hours"]) or 1
    hx, base = P + 18, y + bh - 30
    colw = (bw - 36) / 24
    for h_, v in enumerate(d["hours"]):
        hgt = max(2, v / mxh * 80)
        c = "blue" if 0 <= h_ < 6 else "red"
        s.append(f'<rect x="{hx + h_ * colw + 1:.1f}" y="{base - hgt:.1f}" width="{colw - 3:.1f}" height="{hgt:.1f}" '
                 f'class="{c} grow" style="animation-delay:{.4 + h_ * .02:.2f}s"/>')
    for h_ in (0, 6, 12, 18):
        s.append(T(hx + h_ * colw, base + 16, f"{h_:02d}", "sans", 12, "faint"))
    share = round(100 * sum(d["hours"][0:6]) / max(1, sum(d["hours"])))
    s.append(T(P + bw - 18, y + 26, f"{share}% after midnight", "sans", 12, "blue", "end"))
    x2 = P + bw + G
    s.append(card(x2, y, bw, bh, .36))
    s.append(label(x2 + 18, y + 26, "Languages, by commits"))
    langs = d["langs"].most_common(5)
    tot = sum(v for _, v in langs) or 1
    ly = y + 50
    for i, (lg, v) in enumerate(langs):
        pct = v / tot
        c = ["red", "blue", "purp", "ink", "faint"][i]
        s.append(T(x2 + 18, ly + i * 19 + 4, lg.lower(), "sans", 12, "ink"))
        s.append(f'<rect x="{x2 + 130}" y="{ly + i * 19 - 6}" width="{(bw - 200) * pct:.1f}" height="10" class="{c}"/>')
        s.append(T(x2 + bw - 18, ly + i * 19 + 4, f"{round(pct * 100)}%", "sans", 12, "muted", "end"))
    y += bh
    return y + P, "".join(s)


def panel_agent(d):
    """Drunk Driver: an RL car that trains a little every morning. its best guess is drawn here."""
    s, y = [], P
    log = json.load(open(A.LOG)) if os.path.exists(A.LOG) else []
    if not log:
        return 0, ""
    cur = log[-1]
    grid = A.TRACKS[cur["track"]]
    month = cur["date"][:7]
    season = [e for e in log if e["track"] == cur["track"] and e["date"][:7] == month]
    rule(s, y, "Drunk driver", f"learning for real, {cur['episodes']} practice laps so far")
    y += 62
    rows, cols = len(grid), len(grid[0])
    cell = 22
    tw_, th_ = cols * cell, rows * cell
    tx, ty = P + 8, y + 8
    s.append(card(tx - 8, ty - 8, tw_ + 16, th_ + 16, .1))
    road = []
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            x, yy = tx + c * cell, ty + r * cell
            if ch == "#":
                road.append(f'<rect x="{x}" y="{yy}" width="{cell}" height="{cell}" class="fill-blue" fill-opacity=".18"/>')
                road.append(f'<circle cx="{x + cell / 2}" cy="{yy + cell / 2}" r="1.6" class="blue" fill-opacity=".6"/>')
            if ch == "F":
                for k in range(4):
                    for m in range(4):
                        if (k + m) % 2 == 0:
                            road.append(f'<rect x="{x + k * cell / 4:.1f}" y="{yy + m * cell / 4:.1f}" width="{cell / 4:.1f}" height="{cell / 4:.1f}" class="ink"/>')
    s.append("".join(road))
    S = A.find(grid, "S")
    s.append(T(tx + S[1] * cell + cell / 2, ty + S[0] * cell + 16, "S", "sans", 14, "ink", "middle"))

    def pts(path):
        return [(tx + c * cell + cell / 2, ty + r * cell + cell / 2) for r, c in path]

    for e in season[-8:-1]:
        pp = pts(e["path"])
        s.append('<polyline points="' + " ".join(f"{a:.0f},{b:.0f}" for a, b in pp) +
                 '" fill="none" class="s-purp" stroke-opacity=".35" stroke-width="2" stroke-linejoin="round"/>')
    pp = pts(cur["path"])
    L = sum(math.dist(pp[i], pp[i + 1]) for i in range(len(pp) - 1)) or 1
    pl = " ".join(f"{a:.1f},{b:.1f}" for a, b in pp)
    s.append(f'<polyline points="{pl}" fill="none" class="s-red" stroke-width="3.5" stroke-linejoin="round" '
             f'stroke-linecap="round" stroke-dasharray="{L:.0f}" style="--len:{L:.0f};animation:draw 2.4s .4s ease-out both"/>')
    if cur["greedy"] == "crash":
        cx_, cy_ = pp[-1]
        s.append(f'<path d="{xpath(cx_, cy_, 14, 4.5)}" class="fill-purp pop" style="animation-delay:2.6s"/>')
    mpath = "M" + " L".join(f"{a - pp[0][0]:.1f},{b - pp[0][1]:.1f}" for a, b in pp)
    dur = max(2.0, len(pp) * .22)
    s.append(f'<g transform="translate({pp[0][0]:.1f},{pp[0][1]:.1f})"><g>'
             # an original top-down hypercar: wedge nose, bubble canopy, fat rear tyres, a wing
             f'<rect x="-9" y="-7.5" width="5" height="3" fill="#0E0E14"/><rect x="-9" y="4.5" width="5" height="3" fill="#0E0E14"/>'
             f'<rect x="4" y="-6.5" width="3.5" height="2.5" fill="#0E0E14"/><rect x="4" y="4" width="3.5" height="2.5" fill="#0E0E14"/>'
             f'<path d="M-10,-5 L2,-5.5 L11,-1.5 L12,0 L11,1.5 L2,5.5 L-10,5 Z" class="red" stroke="#0E0E14" stroke-width="1.3" stroke-linejoin="round"/>'
             f'<path d="M-3,-2.6 L3,-2.2 L5.5,0 L3,2.2 L-3,2.6 Z" fill="#0E0E14"/>'
             f'<rect x="-12.5" y="-6" width="2.5" height="12" class="yel" stroke="#0E0E14" stroke-width="1"/>'
             f'<animateMotion dur="{dur:.1f}s" repeatCount="indefinite" rotate="auto" path="{mpath}"/></g></g>')
    x2 = tx + tw_ + 34
    rw = W - P - x2
    verdict = {"finish": ("made it.", "red"), "crash": ("into the grass.", "purp"),
               "loop": ("going in circles.", "blue"), "timeout": ("still out there.", "blue")}[cur["greedy"]]
    s.append(label(x2, y + 14, f"Day {len(season)} on this track"))
    vs = 44
    while width(verdict[0], "disp", vs) > rw:
        vs -= 1
    s.append(T(x2, y + 56, verdict[0], "disp", vs, verdict[1]))
    lines = [
        f"best run today: {cur['steps']} moves, {cur['greedy']}",
        f"finished {cur['finishes_today']}/{A.EPISODES} practice laps",
        f"road is wet: {int(A.SLIP * 100)}% of moves go random",
        "new track every month.",
        "the brain resets with it.",
    ]
    for i, ln in enumerate(lines):
        s.append(T(x2, y + 98 + i * 21, ln, "sans", 12, "muted"))
    sy = y + 222
    s.append(label(x2, sy, "Best run, day by day"))
    hist = season[-31:]
    bwid = min(12, (rw - 4) / max(1, len(hist)))
    mx_ = max(e["steps"] for e in hist) or 1
    for i, e in enumerate(hist):
        hgt = 5 + 36 * e["steps"] / mx_
        c = "red" if e["greedy"] == "finish" else "blue"
        s.append(f'<rect x="{x2 + i * bwid:.1f}" y="{sy + 56 - hgt:.1f}" width="{bwid - 2.5:.1f}" height="{hgt:.1f}" class="{c} grow"/>')
    s.append(T(x2, sy + 74, "red: made it. the rest: didn't.", "sans", 12, "faint"))
    y += max(th_ + 16, 300)
    return y + P, "".join(s)


def panel_oss(d):
    """guest appearances: pull requests on other people's repos, live from the search api."""
    prs = d["oss"]
    if not prs:
        return 0, ""
    s, y = [], P
    rule(s, y, "In other people’s engines", "live from GitHub")
    y += 62
    nums = [(str(d["oss_merged"]), "merged", "red"), (str(d["oss_open"]), "open", "blue"), (str(d["oss_repos"]), "repos", "purp")]
    x = P
    for num, unit, c in nums:
        s.append(T(x, y + 56, num, "disp", 66, c))
        s.append(T(x + width(num, "disp", 66) + 8, y + 52, unit, "sanb", 15, "ink"))
        x += width(num, "disp", 66) + width(unit, "sanb", 15) + 60
    s.append(T(W - P, y + 52, "closed ones stay off the wall.", "sans", 12, "faint", "end"))
    y += 80
    rows = prs[:12]
    rh = 30
    s.append(card(P, y, CW, 24 + len(rows) * rh, .15))
    yy = y + 32
    for i, p in enumerate(rows):
        if i:
            s.append(f'<line x1="{P + 16}" y1="{yy - 20}" x2="{W - P - 16}" y2="{yy - 20}" class="s-faint" stroke-width=".6" stroke-dasharray="2 4"/>')
        tagtxt, c = ("merged", "red") if p["merged"] else ("open", "blue")
        s.append(f'<rect x="{P + 16}" y="{yy - 14}" width="62" height="19" class="fill-{c}"/>')
        s.append(T(P + 47, yy, tagtxt, "sans", 12, "bgtext", "middle"))
        s.append(T(P + 92, yy, p["repo"], "sanb", 14, "ink"))
        tx = P + 92 + max(230, width(p["repo"], "sanb", 14) + 16)
        title = p["title"]
        maxw = W - P - 90 - tx
        while width(title, "sans", 13) > maxw and len(title) > 4:
            title = title[:-2]
        if title != p["title"]:
            title = title.rstrip() + "…"
        s.append(T(tx, yy, title, "sans", 13, "muted"))
        dt_ = dt.date.fromisoformat(p["created"][:10])
        s.append(T(W - P - 16, yy, dt_.strftime("%d %b").lower(), "sans", 12, "faint", "end"))
        yy += rh
    y += 24 + len(rows) * rh
    return y + P, "".join(s)


def write_readme_oss(d):
    """keeps the clickable list in README.md between the oss markers fresh."""
    fn = os.path.join(ROOT, "README.md")
    if not os.path.exists(fn):
        return
    txt = open(fn, encoding="utf-8").read()
    a, b = "<!-- oss:start -->", "<!-- oss:end -->"
    if a not in txt or b not in txt or not d["oss"]:
        return
    lines = ["", "| | pull request | |", "| --- | --- | --- |"]
    for p in d["oss"][:8]:
        badge = "merged" if p["merged"] else "open"
        t = p["title"].replace("|", "/")
        lines.append(f"| `{badge}` | [{p['repo']}](https://github.com/{p['repo']}/pull/{p['number']}) | {t} |")
    lines.append("")
    new = txt.split(a)[0] + a + "\n".join(lines) + b + txt.split(b)[1]
    open(fn, "w", encoding="utf-8").write(new)


WORK_PAINT = [("#D9142F", "on-d"), ("#FFFFFF", "on-l"), ("#54E6DA", "on-l"),
              ("#2B3C9C", "on-d"), ("#FFB45E", "on-l"), ("#7A0A30", "on-d")]


def panel_work(d):
    """two panels share one slanted cut, like the gap between the M and the A."""
    s, y = [], P
    rule(s, y, "What I build at 2am", "")
    y += 58
    lean, gap, pad = 34, 8, 26
    projs = CFG["projects"]
    for rowi in range(0, len(projs), 2):
        pair = projs[rowi:rowi + 2]
        lw = (CW + lean) * (.54 if rowi % 4 == 0 else .46)          # left panel, at its wide end
        boxes = [(P, lw), (P + lw - lean + gap, CW - lw + lean - gap)]
        txtw = [lw - lean - pad * 2, CW - lw - pad * 2 + 8]
        bodies = [wrap(p["body"], "sans", 15, w) for p, w in zip(pair, txtw)]
        bh = max(len(b) for b in bodies) * 22 + 246
        for j, p in enumerate(pair):
            (x, w), (bg, cls) = boxes[j], WORK_PAINT[(rowi + j) % len(WORK_PAINT)]
            art = DRAWINGS.get(p.get("repo"))
            if art:
                bg, cls = art[:2]
            shape = (f"M{x},{y} H{x + w} L{x + w - lean},{y + bh} H{x} Z" if j == 0 else
                     f"M{x + lean},{y} H{x + w} V{y + bh} H{x} Z")
            s.append(f'<path d="{shape}" fill="{bg}"/>')
            tx = x + pad + (lean if j else 0)
            if art:
                _, _, aw, ah, body = art
                k = min(104 / ah, txtw[j] / aw)
                s.append(f'<g transform="translate({tx:.1f},{y + 24}) scale({k:.3f})" fill="none">{body}</g>')
            size = 30
            while width(p["name"], "disp", size) > txtw[j]:
                size -= 1
            s.append(T(tx, y + 166, p["name"], "disp", size, cls))
            for i, ln in enumerate(bodies[j]):
                s.append(T(tx, y + 196 + i * 22, ln, "sans", 15, cls))
            s.append(T(tx, y + bh - 24, p["note"], "sanb", 14, cls))
        y += bh + gap
    names = [a["name"] for a in CFG["also"]]
    s.append(T(P, y + 26, "Also in the garage: " + ", ".join(names[:-1]) + " and " + names[-1], "sans", 15, "muted"))
    return int(y + 26 + P), "".join(s)


def panel_stack(d):
    """the stack, printed as a shop receipt. the rules next to it."""
    s, y = [], P
    rw = 330
    items = [(it, grp) for grp, lst in CFG["stack"] for it in lst]
    rh = 120 + len(items) * 20 + 80
    rx = P + 6
    teeth = "".join(f" L{rx + rw - k * 10 - 5},{y + rh + 7} L{rx + rw - (k + 1) * 10},{y + rh}" for k in range(rw // 10))
    outline = f"M{rx},{y} H{rx + rw} V{y + rh}{teeth} Z"
    s.append(f'<path d="{outline}" class="bx"/>')
    s.append(T(rx + rw / 2, y + 40, "MAXXHAJ & SONS", "sans", 17, "ink", "middle"))
    s.append(T(rx + rw / 2, y + 60, "fine tools since " + d["since"], "sans", 12, "muted", "middle"))
    s.append(T(rx + rw / 2, y + 84, "-" * 36, "sans", 12, "faint", "middle"))
    yy = y + 108
    for it, grp in items:
        iw, gw = width(it, "sans", 12), width(grp, "sans", 12)
        dw = width(".", "sans", 12)
        dots = max(2, int((rw - 48 - iw - gw) / dw))
        s.append(T(rx + 20, yy, it, "sans", 12, "ink"))
        s.append(T(rx + 24 + iw, yy, "." * dots, "sans", 12, "faint"))
        s.append(T(rx + rw - 20, yy, grp, "sans", 12, "muted", "end"))
        yy += 20
    s.append(T(rx + rw / 2, yy + 2, "-" * 36, "sans", 12, "faint", "middle"))
    s.append(T(rx + 20, yy + 28, "TOTAL", "sans", 14, "ink"))
    s.append(T(rx + rw - 20, yy + 28, "1 sleep schedule", "sans", 14, "red", "end"))
    s.append(T(rx + rw / 2, yy + 54, "no refunds. no sleep.", "sans", 12, "muted", "middle"))
    x2 = rx + rw + 48
    w2 = W - P - x2
    s.append(T(x2, y + 34, "House rules", "disp", 34, "ink"))
    ry = y + 74
    for rl in CFG["rules"]:
        for ln in wrap(rl, "sanb", 17, w2):
            s.append(T(x2, ry, ln, "sanb", 17, "ink"))
            ry += 24
        ry += 10
    ry += 38
    s.append(T(x2, ry, "Off the keyboard", "disp", 34, "ink"))
    hob, n = para(x2, ry + 34, ", ".join(CFG["off_keyboard"]), "sans", 17, w2, 26, "muted")
    s.append(hob)
    ry += 34 + n * 26
    # a rubber stamp, slightly crooked, like it was done by hand
    scx, scy = x2 + w2 / 2, ry + 100
    ring = f'<circle cx="{scx}" cy="{scy}" r="78" fill="none" class="s-red" stroke-width="4"/>' \
           f'<circle cx="{scx}" cy="{scy}" r="66" fill="none" class="s-red" stroke-width="1.5"/>'
    words = f"CERTIFIED COOKED · EST {d['since']} · "
    arc = f'<path id="arc" d="M{scx - 56},{scy} a56,56 0 1,1 112,0 a56,56 0 1,1 -112,0" fill="none"/>'
    USED["sanb"].update(words)
    txt = f'<text class="red f-sanb" font-size="12" letter-spacing="2.4"><textPath href="#arc">{html.escape(words * 2)}</textPath></text>'
    s.append(f'<g transform="rotate(-12 {scx} {scy})" opacity=".92">{ring}{arc}{txt}'
             f'{T(scx, scy + 8, "MAXX", "disp", 22, "red", "middle")}</g>')
    y = max(y + rh + 14, scy + 90)
    return y + P, "".join(s)


# ============================================================== main
SECRET = ("you opened the svg source. respect. the drunk driver is learning for real: "
          "agent/brain.json is its q-table, agent/log.json its diary.")


def main():
    if not os.environ.get("SKIP_AGENT"):
        A.train(TODAY)
    raw = D.fetch()
    if os.environ.get("SAVE_FIXTURE"):
        json.dump(raw, open(os.environ["SAVE_FIXTURE"], "w"))
    d = D.crunch(raw)
    os.makedirs(OUT, exist_ok=True)
    panels = {
        "hero": (panel_hero, "maxxhaj", "My laptop sleeps. My work doesn't. The MAXX car, parked under the moon."),
        "stats": (panel_stats, "The odometer", "Live commit numbers, a dot-a-day heatmap, commit hours and languages."),
        "agent": (panel_agent, "Drunk Driver", "A tabular Q-learning car that trains every morning; today's best run."),
        "oss": (panel_oss, "In other people's engines", "Pull requests I opened on other people's open-source repos, merged or open."),
        "work": (panel_work, "Things I build", "Projects I build for fun."),
        "stack": (panel_stack, "Stack receipt", "My stack printed as a receipt, house rules, and hobbies."),
    }
    built = {}
    for name, (fn, title, desc) in panels.items():
        h, body = fn(d)
        if h:
            built[name] = (h, body, title, desc)
    write_readme_oss(d)
    faces = font_faces()
    for name, (h, body, title, desc) in built.items():
        for theme in THEMES:
            svg = frame(theme, h, body, title, desc, SECRET).replace("/*FONTS*/", faces)
            with open(os.path.join(OUT, f"{name}-{theme}.svg"), "w", encoding="utf-8") as f:
                f.write(svg)
        print(f"{name}: {h}px")


if __name__ == "__main__":
    main()
