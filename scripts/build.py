#!/usr/bin/env python3
"""MAXXHAJ profile, riso edition. Builds every picture in ./assets.

Runs every morning in GitHub Actions (.github/workflows/refresh.yml):
  1. scripts/agent.py trains the Drunk Driver car a little more
  2. this script pulls live GitHub data (scripts/data.py) and redraws the zine

Look: a two-ink risograph print. Riso red + riso blue, and where they overlap
the paper shows violet. Slightly misregistered on purpose.

Local run:   USE_GH_CLI=1 python3 scripts/build.py
             FIXTURE=data.json python3 scripts/build.py   (no network)
"""
import base64, datetime as dt, html, io, json, math, os, sys

from fontTools import subset
from fontTools.ttLib import TTFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as D          # noqa: E402
import agent as A         # noqa: E402

ROOT, CFG, TODAY, NOW = D.ROOT, D.CFG, D.TODAY, D.NOW
OUT = os.path.join(ROOT, "assets")
FONT_DIR = os.path.join(ROOT, "fonts")
W, P, G = 900, 26, 18
CW = W - 2 * P

# ============================================================== type
FONTS = {  # key: (family, weight, file)
    "disp": ("Jacquard 24", 400, "Jacquard24-Regular.ttf"),
    "mono": ("Departure Mono", 400, "DepartureMono-Regular.otf"),
    "sans": ("Instrument Sans", 400, "InstrumentSans-Regular.ttf"),
    "sanb": ("Instrument Sans", 600, "InstrumentSans-SemiBold.ttf"),
}
_tt = {k: TTFont(os.path.join(FONT_DIR, v[2])) for k, v in FONTS.items()}
USED = {k: set() for k in FONTS}

# ============================================================== inks
THEMES = {
    "light": dict(bg="#F1EDE4", box="#F7F4EC", ink="#0D0C10", muted="#4A4650", faint="#8C8794",
                  line="#0D0C10", red="#FF3D2E", blue="#1E4DFF", purp="#5A1FB8", yel="#FFD23F",
                  dot="#0D0C10", blend="multiply"),
    "dark": dict(bg="#0D0C10", box="#141319", ink="#F1EDE4", muted="#B9B3C2", faint="#6F6A78",
                 line="#F1EDE4", red="#FF4A3B", blue="#3D66FF", purp="#9B6BFF", yel="#FFD23F",
                 dot="#F1EDE4", blend="screen"),
}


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


def misreg(x, y, text, key, size, top="ink", off=(3, 2), extra="", anim=False):
    """riso misregistration: a blue pass printed a hair off, the top pass on it."""
    bx, by = off
    a1 = ' class="slideL"' if anim else ""
    a2 = ' class="slideR"' if anim else ""
    return (f'<g{a1}>{T(x + bx, y + by, text, key, size, "blue mix", extra=extra)}</g>'
            f'<g{a2}>{T(x, y, text, key, size, top, extra=extra)}</g>')


def halftone(x0, y0, x1, y1, dens, cls, step=9, angle=22, rmax=None, op=1, clip=None):
    """riso halftone: dots on a rotated grid, dot area follows dens(x, y) in 0..1."""
    rmax = rmax or step * .62
    a = math.radians(angle)
    ca, sa = math.cos(a), math.sin(a)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    n = int((math.hypot(x1 - x0, y1 - y0) / 2 + step) / step) + 1
    out = []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            u, v = i * step, j * step
            x, y = cx + u * ca - v * sa, cy + u * sa + v * ca
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            d = max(0.0, min(1.0, dens(x, y)))
            if d >= .04:
                out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rmax * math.sqrt(d):.2f}"/>')
    c = f' clip-path="url(#{clip})"' if clip else ""
    return f'<g class="{cls}" fill-opacity="{op}"{c}>{"".join(out)}</g>'


def regmark(x, y, r=6):
    return (f'<g class="s-ink" stroke-width="1.2" fill="none"><circle cx="{x}" cy="{y}" r="{r}"/>'
            f'<line x1="{x - r * 1.8}" y1="{y}" x2="{x + r * 1.8}" y2="{y}"/><line x1="{x}" y1="{y - r * 1.8}" x2="{x}" y2="{y + r * 1.8}"/></g>')


def cropmarks(w, h, m=10, L=14):
    out = []
    for x, y, sx, sy in ((m, m, 1, 1), (w - m, m, -1, 1), (m, h - m, 1, -1), (w - m, h - m, -1, -1)):
        out.append(f'<path d="M{x},{y + sy * L} V{y} H{x + sx * L}" fill="none" class="s-faint" stroke-width="1.2"/>')
    return "".join(out)


_ids = [0]


def cid(p="c"):
    _ids[0] += 1
    return f"{p}{_ids[0]}"


def mark_image(theme, x, y, w):
    """the chosen logo (profile.json: "logo"), embedded as a small png so it needs nothing external."""
    key = CFG.get("logo", "M")
    fn = os.path.join(OUT, "logo", f"mark-{key}-{theme}.png")
    if not os.path.exists(fn):
        return ""
    b64 = base64.b64encode(open(fn, "rb").read()).decode()
    return f'<image x="{x}" y="{y}" width="{w}" height="{w * 640 / 840:.0f}" href="data:image/png;base64,{b64}"/>'


def card(x, y, w, h, delay=0.0, shadow="blue", cut=0, dots=False):
    """hard-edged panel with an off-register shadow. cut>0 clips the top-right corner like a ticket."""
    if cut:
        pts = f"{x},{y} {x + w - cut},{y} {x + w},{y + cut} {x + w},{y + h} {x},{y + h}"
        sh = f"{x + 6},{y + 6} {x + w + 6 - cut},{y + 6} {x + w + 6},{y + 6 + cut} {x + w + 6},{y + h + 6} {x + 6},{y + h + 6}"
        return (f'<g class="rise" style="animation-delay:{delay:.2f}s"><polygon points="{sh}" class="fill-{shadow} mix"/>'
                f'<polygon points="{pts}" class="bx"/></g>')
    k = cid("k")
    dots = halftone(x, y, x + w, y + h, lambda px, py: .5 - math.hypot(px - x - w, py - y - h) / 150, shadow, 8, 30, op=.55) if dots else ""
    return (f'<g class="rise" style="animation-delay:{delay:.2f}s">'
            f'<rect x="{x + 6:.1f}" y="{y + 6:.1f}" width="{w:.1f}" height="{h:.1f}" class="fill-{shadow} mix"/>'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" class="bx"/>{dots}</g>')


def label(x, y, text, cls="faint", anchor="start"):
    return T(x, y, text.upper(), "mono", 11, cls, anchor, extra=' letter-spacing="1.5"')


def tag(x, y, text, cls="red"):
    t = f"[{text}]"
    return T(x, y, t, "mono", 12, cls), width(t, "mono", 12)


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


# ============================================================== marks
def xbar(cx, cy, L, t, ang):
    a = math.radians(ang)
    dx, dy, nx, ny = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
    pts = [(cx + s * dx * L / 2 + u * nx * t / 2, cy + s * dy * L / 2 + u * ny * t / 2)
           for s, u in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return "M" + " L".join(f"{p:.1f},{q:.1f}" for p, q in pts) + " Z"


def xpath(cx, cy, s, t):
    return xbar(cx, cy, s * 1.414, t, 45) + " " + xbar(cx, cy, s * 1.414, t, 135)


def hollow_xx(cx, cy, s, t, off, uid):
    """the mark: a red X and a blue X; where they overlap, violet. no blend modes needed."""
    a, b = xpath(cx - off, cy, s, t), xpath(cx + off, cy, s, t)
    return (f'<defs><clipPath id="cb{uid}"><path d="{b}"/></clipPath></defs>'
            f'<g class="slideR"><path d="{b}" class="fill-blue"/></g>'
            f'<g class="slideL"><path d="{a}" class="fill-red"/></g>'
            f'<g clip-path="url(#cb{uid})" class="fade" style="animation-delay:.9s"><path d="{a}" class="fill-purp"/></g>')


# ============================================================== frame
def css(t):
    cols = "".join(f".{k}{{fill:{t[k]}}} .fill-{k}{{fill:{t[k]}}} .s-{k}{{stroke:{t[k]}}}"
                   for k in ("red", "blue", "purp", "yel", "ink", "muted", "faint"))
    fam = "".join(f".f-{k}{{font-family:'{v[0]}',{'ui-monospace,monospace' if k == 'mono' else 'system-ui,sans-serif'};font-weight:{v[1]}}}"
                  for k, v in FONTS.items())
    return f"""
.bgc{{fill:{t['bg']}}} .bgtext{{fill:{t['bg']}}} .bx{{fill:{t['box']};stroke:{t['line']};stroke-width:1.5}} .s-line{{stroke:{t['line']}}}
.mix{{mix-blend-mode:{t['blend']}}} {cols} {fam}
@keyframes rise{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
@keyframes fade{{from{{opacity:0}}to{{opacity:1}}}}
@keyframes sl{{from{{transform:translateX(-40px);opacity:0}}to{{transform:none;opacity:1}}}}
@keyframes sr{{from{{transform:translateX(40px);opacity:0}}to{{transform:none;opacity:1}}}}
@keyframes jit{{0%,92%,100%{{transform:none}}94%{{transform:translate(2px,-1px)}}96%{{transform:translate(-2px,1px)}}}}
@keyframes blink{{0%,49%{{opacity:1}}50%,100%{{opacity:0}}}}
@keyframes pop{{from{{transform:scale(0)}}to{{transform:scale(1)}}}}
@keyframes draw{{from{{stroke-dashoffset:var(--len)}}to{{stroke-dashoffset:0}}}}
@keyframes grow{{from{{transform:scaleY(0)}}to{{transform:scaleY(1)}}}}
.rise{{animation:rise .6s ease-out both}}
.fade{{animation:fade .6s ease-out both}}
.slideL{{animation:sl .9s cubic-bezier(.2,1,.3,1) both}}
.slideR{{animation:sr .9s cubic-bezier(.2,1,.3,1) both}}
.jit{{animation:jit 7s steps(1) infinite}}
@keyframes tape{{from{{transform:none}}to{{transform:translateX(var(--tw))}}}}
.tape{{animation:tape 18s linear infinite}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}
.spin{{animation:spin 60s linear infinite;transform-box:fill-box;transform-origin:center}}
.blink{{animation:blink 1s steps(1) infinite}}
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
        out.append(f"@font-face{{font-family:'{fam}';font-weight:{wt};"
                   f"src:url(data:font/woff2;base64,{base64.b64encode(buf.getvalue()).decode()}) format('woff2')}}")
    return "\n".join(out)


def frame(theme, h, body, title, desc, secret=""):
    t = THEMES[theme]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" '
            f'role="img" aria-labelledby="t d">\n<title id="t">{html.escape(title)}</title>\n'
            f'<desc id="d">{html.escape(desc)}</desc>\n'
            + (f'<!-- {secret} -->\n' if secret else "")
            + f'<style>\n/*FONTS*/\n{css(t)}</style>\n'
            f'<defs><pattern id="ht" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(22)">'
            f'<circle cx="4" cy="4" r="1" fill="{t["dot"]}" fill-opacity=".09"/></pattern>'
            f'<filter id="grain" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" stitchTiles="stitch"/>'
            f'<feColorMatrix type="saturate" values="0"/><feComponentTransfer><feFuncA type="table" tableValues="0 .07"/></feComponentTransfer></filter></defs>\n'
            f'<rect width="{W}" height="{h}" class="bgc"/>\n<rect width="{W}" height="{h}" fill="url(#ht)"/>\n'
            f'{body.replace("/*MARK*/", mark_image(theme, W - P - 230, P + 26 + 110 - 84, 220))}{cropmarks(W, h)}\n<rect width="{W}" height="{h}" filter="url(#grain)" pointer-events="none"/>\n</svg>\n')


# ============================================================== panels
def rule(s, y, left, right):
    s.append(label(P + 22, y + 10, left, "muted"))
    if right:
        s.append(label(W - P - 22, y + 10, right, "muted", "end"))
    s.append(regmark(P + 6, y + 6))
    s.append(regmark(W - P - 6, y + 6))
    s.append(f'<line x1="{P}" y1="{y + 21}" x2="{W - P}" y2="{y + 21}" class="s-line" stroke-width="2"/>')
    s.append(f'<line x1="{P}" y1="{y + 26}" x2="{W - P}" y2="{y + 26}" class="s-line" stroke-width=".8"/>')


def panel_hero(d):
    s, y = [], P
    issue = TODAY.timetuple().tm_yday
    rule(s, y, f"maxxhaj zine · issue no. {issue} · {TODAY.strftime('%d %b %Y').lower()}",
         "printed every morning · 2 inks")
    y += 26
    name, size = "maxxhaj", 170
    # halftone sun behind the wordmark, riso red
    s.append(halftone(P, y, P + 600, y + 200, lambda px, py: .95 - math.hypot((px - P - 250) / 1.7, py - y - 100) / 150, "red", 9, 22, op=.5))
    s.append(f'<g class="jit">{misreg(P - 4, y + 148, name, "disp", size, "ink", (5, 4), anim=True)}</g>')
    # the logo, with manga speed lines behind it
    lw_ = 200
    lcx, lcy = W - P - 20 - lw_ / 2, y + 110
    lines = []
    for k in range(48):
        ang = 2 * math.pi * k / 48
        r0, r1 = 92 + (k * 37 % 11), 108 + (k * 53 % 12)
        lines.append(f'<line x1="{lcx + r0 * math.cos(ang):.1f}" y1="{lcy + r0 * math.sin(ang):.1f}" '
                     f'x2="{lcx + r1 * math.cos(ang):.1f}" y2="{lcy + r1 * math.sin(ang):.1f}" stroke-width="{1 + k % 3 * .8:.1f}"/>')
    s.append(f'<g class="s-faint spin" stroke-linecap="round">{"".join(lines)}</g>')
    s.append("/*MARK*/")
    y += 196
    a, b = CFG["tagline"]
    s.append(T(P, y + 8, a, "sanb", 24, "ink"))
    s.append(T(P + width(a, "sanb", 24), y + 8, b, "sanb", 24, "red"))
    p, n = para(P, y + 40, CFG["bio"], "sans", 15, 560, 23, "muted")
    s.append(p)
    rx, rw, ry = W - P - 250, 250, y + 2
    s.append(card(rx, ry, rw, 110, .2, "red", cut=18))
    s.append(label(rx + 16, ry + 24, "status", "faint"))
    s.append(T(rx + 16, ry + 50, CFG["terminal"][0], "mono", 13, "muted"))
    s.append(T(rx + 16, ry + 72, CFG["terminal"][1], "mono", 15, "ink"))
    cx = rx + 16 + width(CFG["terminal"][1], "mono", 15) + 4
    s.append(f'<rect x="{cx:.1f}" y="{ry + 59}" width="9" height="16" class="red blink"/>')
    s.append(T(rx + 16, ry + 96, CFG["status_line"], "mono", 11, "faint"))
    y += max(40 + n * 23, 124) + 18
    # ticker tape: scrolls forever
    bits = CFG.get("ticker") or ["now printing", "the car is learning", "agents shipping", "no ai slop"]
    tape = "  ★  ".join(t.upper() for t in bits) + "  ★  "
    tw_ = width(tape, "mono", 13)
    reps = int(W / tw_) + 2
    s.append(f'<rect x="0" y="{y}" width="{W}" height="30" class="ink"/>')
    tk = cid("tk")
    s.append(f'<defs><clipPath id="{tk}"><rect x="0" y="{y}" width="{W}" height="30"/></clipPath></defs>')
    s.append(f'<g clip-path="url(#{tk})"><g style="--tw:-{tw_:.1f}px" class="tape">'
             + T(0, y + 20, tape * reps, "mono", 13, "bgtext", extra=' letter-spacing="0"') + '</g></g>')
    y += 30
    return y + 10, "".join(s)


def panel_stats(d):
    s, y = [], P
    rule(s, y, "field notes · pulled from the github api this morning", "")
    y += 40
    tiles = [
        (fmt(d["total"]) + ("+" if d["truncated"] else ""), "commits", "last 12 months", "red"),
        (fmt(d["active"]), "days", "with a commit", "blue"),
        (str(d["longest"]), "streak", f"longest · now {d['current']}", "purp"),
        (fmt(d["n_public"] + d["n_private"]), "repos", f"{d['n_public']} public · {d['n_private']} private", "ink"),
    ]
    tw = (CW - 3 * G) / 4
    for i, (num, unit, sub, c) in enumerate(tiles):
        x = P + i * (tw + G)
        s.append(misreg(x, y + 62, num, "disp", 70, c, (3, 2)))
        s.append(T(x + width(num, "disp", 70) + 8, y + 58, unit, "sanb", 15, "ink"))
        s.append(T(x, y + 86, sub, "mono", 12, "muted"))
    y += 110
    hh = 170
    s.append(card(P, y, CW, hh, .2, "blue"))
    s.append(label(P + 18, y + 26, "53 weeks, one dot a day"))
    bd, bn = d["busiest"]
    s.append(T(W - P - 18, y + 26, f"loudest day: {bd.strftime('%b').lower()} {bd.day}, {bn} commits", "mono", 11, "muted", "end"))
    nz = sorted(v for v in d["per_day"].values() if v)
    q = [nz[int(len(nz) * f)] for f in (.25, .5, .75)] if nz else [1, 2, 3]
    step_ = (CW - 70) / 53
    gx, gy = P + 50, y + 52
    for i, nm in enumerate(("mon", "wed", "fri")):
        s.append(T(P + 18, gy + (i * 2) * step_ + 4, nm, "mono", 10, "faint"))
    day, col, last_month, cells = d["start"], 0, None, []
    while day <= d["end"]:
        r = day.weekday()
        if r == 0 and day.month != last_month and day.day <= 7:
            s.append(T(gx + col * step_ - 3, gy - 12, day.strftime("%b").lower(), "mono", 10, "faint"))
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
    foot = "refreshed " + TODAY.strftime("%d %b %Y").lower() + (" · from my latest 1,000 commits" if d["truncated"] else "")
    s.append(T(gx - 4, y + hh - 14, foot, "mono", 10, "faint"))
    y += hh + G + 6
    bw, bh = (CW - G) / 2, 150
    s.append(card(P, y, bw, bh, .3, "red"))
    s.append(label(P + 18, y + 26, "when i commit (ist)"))
    mxh = max(d["hours"]) or 1
    hx, base = P + 18, y + bh - 30
    colw = (bw - 36) / 24
    for h_, v in enumerate(d["hours"]):
        hgt = max(2, v / mxh * 80)
        c = "blue" if 0 <= h_ < 6 else "red"
        s.append(f'<rect x="{hx + h_ * colw + 1:.1f}" y="{base - hgt:.1f}" width="{colw - 3:.1f}" height="{hgt:.1f}" '
                 f'class="{c} grow" style="animation-delay:{.4 + h_ * .02:.2f}s"/>')
    for h_ in (0, 6, 12, 18):
        s.append(T(hx + h_ * colw, base + 16, f"{h_:02d}", "mono", 10, "faint"))
    share = round(100 * sum(d["hours"][0:6]) / max(1, sum(d["hours"])))
    s.append(T(P + bw - 18, y + 26, f"{share}% after midnight", "mono", 11, "blue", "end"))
    x2 = P + bw + G
    s.append(card(x2, y, bw, bh, .36, "blue"))
    s.append(label(x2 + 18, y + 26, "languages, by commits"))
    langs = d["langs"].most_common(5)
    tot = sum(v for _, v in langs) or 1
    ly = y + 50
    for i, (lg, v) in enumerate(langs):
        pct = v / tot
        c = ["red", "blue", "purp", "ink", "faint"][i]
        s.append(T(x2 + 18, ly + i * 19 + 4, lg.lower(), "mono", 12, "ink"))
        s.append(f'<rect x="{x2 + 130}" y="{ly + i * 19 - 6}" width="{(bw - 200) * pct:.1f}" height="10" class="{c}"/>')
        s.append(T(x2 + bw - 18, ly + i * 19 + 4, f"{round(pct * 100)}%", "mono", 11, "muted", "end"))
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
    rule(s, y, "exhibit a · drunk driver · tabular q-learning, live", f"{cur['episodes']} practice laps so far")
    y += 40
    rows, cols = len(grid), len(grid[0])
    cell = 22
    tw_, th_ = cols * cell, rows * cell
    tx, ty = P + 8, y + 8
    s.append(card(tx - 8, ty - 8, tw_ + 16, th_ + 16, .1, "blue"))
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
    s.append(T(tx + S[1] * cell + cell / 2, ty + S[0] * cell + 16, "S", "mono", 14, "ink", "middle"))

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
             f'<rect x="-9" y="-7.5" width="5" height="3" fill="#0D0C10"/><rect x="-9" y="4.5" width="5" height="3" fill="#0D0C10"/>'
             f'<rect x="4" y="-6.5" width="3.5" height="2.5" fill="#0D0C10"/><rect x="4" y="4" width="3.5" height="2.5" fill="#0D0C10"/>'
             f'<path d="M-10,-5 L2,-5.5 L11,-1.5 L12,0 L11,1.5 L2,5.5 L-10,5 Z" class="yel" stroke="#0D0C10" stroke-width="1.3" stroke-linejoin="round"/>'
             f'<path d="M-3,-2.6 L3,-2.2 L5.5,0 L3,2.2 L-3,2.6 Z" fill="#0D0C10"/>'
             f'<rect x="-12.5" y="-6" width="2.5" height="12" class="red" stroke="#0D0C10" stroke-width="1"/>'
             f'<animateMotion dur="{dur:.1f}s" repeatCount="indefinite" rotate="auto" path="{mpath}"/></g></g>')
    x2 = tx + tw_ + 34
    rw = W - P - x2
    verdict = {"finish": ("made it.", "red"), "crash": ("into the grass.", "purp"),
               "loop": ("going in circles.", "blue"), "timeout": ("still out there.", "blue")}[cur["greedy"]]
    s.append(label(x2, y + 14, f"day {len(season)} on this track"))
    s.append(misreg(x2, y + 64, verdict[0], "disp", 44, verdict[1], (2, 2)))
    lines = [
        f"best run today: {cur['steps']} moves, {cur['greedy']}",
        f"finished {cur['finishes_today']}/{A.EPISODES} practice laps",
        f"road is wet: {int(A.SLIP * 100)}% of moves go random",
        "new track every month.",
        "the brain resets with it.",
    ]
    for i, ln in enumerate(lines):
        s.append(T(x2, y + 98 + i * 21, ln, "mono", 12, "muted"))
    sy = y + 222
    s.append(label(x2, sy, "best run, day by day"))
    hist = season[-31:]
    bwid = min(12, (rw - 4) / max(1, len(hist)))
    mx_ = max(e["steps"] for e in hist) or 1
    for i, e in enumerate(hist):
        hgt = 5 + 36 * e["steps"] / mx_
        c = "red" if e["greedy"] == "finish" else "blue"
        s.append(f'<rect x="{x2 + i * bwid:.1f}" y="{sy + 56 - hgt:.1f}" width="{bwid - 2.5:.1f}" height="{hgt:.1f}" class="{c} grow"/>')
    s.append(T(x2, sy + 74, "blue: didn't make it · red: made it", "mono", 10, "faint"))
    y += max(th_ + 16, 300)
    return y + P, "".join(s)


def panel_oss(d):
    """guest appearances: pull requests on other people's repos, live from the search api."""
    prs = d["oss"]
    if not prs:
        return 0, ""
    s, y = [], P
    rule(s, y, "guest appearances · prs on other people's repos", "live from the github api")
    y += 44
    nums = [(str(d["oss_merged"]), "merged", "red"), (str(d["oss_open"]), "open", "blue"), (str(d["oss_repos"]), "repos", "purp")]
    x = P
    for num, unit, c in nums:
        s.append(misreg(x, y + 56, num, "disp", 66, c, (3, 2)))
        s.append(T(x + width(num, "disp", 66) + 8, y + 52, unit, "sanb", 15, "ink"))
        x += width(num, "disp", 66) + width(unit, "sanb", 15) + 60
    s.append(T(W - P, y + 52, "merged or still open. closed ones stay off the wall.", "mono", 11, "faint", "end"))
    y += 80
    rows = prs[:12]
    rh = 30
    s.append(card(P, y, CW, 24 + len(rows) * rh, .15, "red"))
    yy = y + 32
    for i, p in enumerate(rows):
        if i:
            s.append(f'<line x1="{P + 16}" y1="{yy - 20}" x2="{W - P - 16}" y2="{yy - 20}" class="s-faint" stroke-width=".6" stroke-dasharray="2 4"/>')
        tagtxt, c = ("MERGED", "red") if p["merged"] else ("OPEN", "blue")
        s.append(f'<rect x="{P + 16}" y="{yy - 14}" width="62" height="19" class="fill-{c}"/>')
        s.append(T(P + 47, yy, tagtxt, "mono", 11, "bgtext", "middle"))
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
        s.append(T(W - P - 16, yy, dt_.strftime("%d %b").lower(), "mono", 11, "faint", "end"))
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
    lines = ["", "| | guest appearance | |", "| --- | --- | --- |"]
    for p in d["oss"][:8]:
        badge = "merged" if p["merged"] else "open"
        t = p["title"].replace("|", "/")
        lines.append(f"| `{badge}` | [{p['repo']}](https://github.com/{p['repo']}/pull/{p['number']}) | {t} |")
    lines.append("")
    new = txt.split(a)[0] + a + "\n".join(lines) + b + txt.split(b)[1]
    open(fn, "w", encoding="utf-8").write(new)


def panel_work(d):
    s, y = [], P
    rule(s, y, "things i build for fun", "the hard part had my fingerprints on it")
    y += 44
    cw = (CW - G) / 2
    projs = CFG["projects"]
    for rowi in range(0, len(projs), 2):
        pair = projs[rowi:rowi + 2]
        bh = max(112 + len(wrap(p["body"], "sans", 14, cw - 44)) * 21 + 30 for p in pair)
        for j, p in enumerate(pair):
            i = rowi + j
            x = P + j * (cw + G)
            sh = ["blue", "red"][(i + rowi // 2) % 2]
            s.append(card(x, y, cw, bh, .08 * i, sh, cut=16 if i % 3 == 0 else 0, dots=i % 3 != 0))
            s.append(misreg(x + 18, y + 56, f"{i + 1:02d}", "disp", 46, sh, (2, 2)))
            s.append(T(x + 80, y + 50, p["name"], "sanb", 21, "ink"))
            r = d["own"].get(p.get("repo", ""))
            if r:
                meta = "private · ask for a tour" if r["private"] else ago(r["pushed_at"])
                s.append(T(x + cw - 20, y + 24, meta, "mono", 10.5, "faint", "end"))
            cx = x + 80
            for tg in p["tags"]:
                t_, w_ = tag(cx, y + 74, tg, "red" if sh == "blue" else "blue")
                s.append(t_)
                cx += w_ + 10
            pp, n = para(x + 20, y + 112, p["body"], "sans", 14, cw - 44, 21, "muted")
            s.append(pp)
            s.append(T(x + 20, y + 112 + n * 21 + 10, "→ " + p["note"], "mono", 12, "ink"))
        y += bh + G
    s.append(label(P, y + 19, "also shipped"))
    cx = P + 132
    for a in CFG["also"]:
        t = a["name"]
        w_ = width(t, "sanb", 15) + 24
        s.append(f'<rect x="{cx:.0f}" y="{y}" width="{w_:.0f}" height="28" fill="none" class="s-purp" stroke-width="1.5" stroke-dasharray="4 3"/>')
        s.append(T(cx + 12, y + 19, t, "sanb", 15, "purp"))
        cx += w_ + 12
    y += 28
    return y + P, "".join(s)


def panel_stack(d):
    """the stack, printed as a shop receipt. the rules next to it."""
    s, y = [], P
    rw = 330
    items = [(it, grp) for grp, lst in CFG["stack"] for it in lst]
    rh = 120 + len(items) * 20 + 80
    rx = P + 6
    teeth = "".join(f" L{rx + rw - k * 10 - 5},{y + rh + 7} L{rx + rw - (k + 1) * 10},{y + rh}" for k in range(rw // 10))
    outline = f"M{rx},{y} H{rx + rw} V{y + rh}{teeth} Z"
    s.append(f'<path d="{outline}" transform="translate(6,6)" class="fill-red mix"/>')
    s.append(f'<path d="{outline}" class="bx"/>')
    s.append(T(rx + rw / 2, y + 40, "MAXXHAJ & SONS", "mono", 17, "ink", "middle"))
    s.append(T(rx + rw / 2, y + 60, "fine tools since " + d["since"], "mono", 11, "muted", "middle"))
    s.append(T(rx + rw / 2, y + 84, "-" * 36, "mono", 11, "faint", "middle"))
    yy = y + 108
    for it, grp in items:
        iw, gw = width(it, "mono", 12), width(grp, "mono", 11)
        dw = width(".", "mono", 12)
        dots = max(2, int((rw - 48 - iw - gw) / dw))
        s.append(T(rx + 20, yy, it, "mono", 12, "ink"))
        s.append(T(rx + 24 + iw, yy, "." * dots, "mono", 12, "faint"))
        s.append(T(rx + rw - 20, yy, grp, "mono", 11, "muted", "end"))
        yy += 20
    s.append(T(rx + rw / 2, yy + 2, "-" * 36, "mono", 11, "faint", "middle"))
    s.append(T(rx + 20, yy + 28, "TOTAL", "mono", 14, "ink"))
    s.append(T(rx + rw - 20, yy + 28, "1 sleep schedule", "mono", 14, "red", "end"))
    s.append(T(rx + rw / 2, yy + 54, "no refunds. no sleep.", "mono", 11, "muted", "middle"))
    x2 = rx + rw + 48
    w2 = W - P - x2
    s.append(label(x2, y + 14, "house rules"))
    ry = y + 40
    for i, rl in enumerate(CFG["rules"]):
        lines = wrap(rl, "sanb", 17, w2 - 50)
        s.append(misreg(x2, ry + 30, f"{i + 1}", "disp", 46, ["red", "blue", "purp", "ink"][i % 4], (2, 2)))
        for k, ln in enumerate(lines):
            s.append(T(x2 + 42, ry + 18 + k * 23, ln, "sanb", 17, "ink"))
        ry += max(52, len(lines) * 23 + 18)
    ry += 14
    s.append(label(x2, ry, "off the keyboard"))
    ry += 30
    cx = x2
    for hob in CFG["off_keyboard"]:
        w_ = width(hob, "sans", 14) + 22
        if cx + w_ > W - P:
            cx, ry = x2, ry + 32
        s.append(f'<rect x="{cx:.0f}" y="{ry - 18}" width="{w_:.0f}" height="25" rx="12.5" fill="none" class="s-blue" stroke-width="1.5"/>')
        s.append(T(cx + 11, ry - 1, hob, "sans", 14, "ink"))
        cx += w_ + 8
    # a rubber stamp, slightly crooked, like it was done by hand
    scx, scy = x2 + w2 / 2, ry + 120
    ring = f'<circle cx="{scx}" cy="{scy}" r="78" fill="none" class="s-red" stroke-width="4"/>' \
           f'<circle cx="{scx}" cy="{scy}" r="66" fill="none" class="s-red" stroke-width="1.5"/>'
    words = f"CERTIFIED COOKED · EST {d['since']} · "
    arc = f'<path id="arc" d="M{scx - 56},{scy} a56,56 0 1,1 112,0 a56,56 0 1,1 -112,0" fill="none"/>'
    USED["mono"].update(words)
    txt = f'<text class="red f-mono" font-size="12" letter-spacing="2.4"><textPath href="#arc">{html.escape(words * 2)}</textPath></text>'
    s.append(f'<g transform="rotate(-12 {scx} {scy})" opacity=".92">{ring}{arc}{txt}'
             f'{T(scx, scy + 14, "XX", "disp", 52, "red", "middle")}</g>')
    y = max(y + rh + 14, scy + 90)
    return y + P, "".join(s)


# ============================================================== main
SECRET = ("you opened the svg source. respect. the car in exhibit a is learning for real: "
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
        "hero": (panel_hero, "maxxhaj", "Giant riso wordmark, the logo, tagline and status."),
        "stats": (panel_stats, "Field notes", "Live commit numbers, a halftone heatmap, commit hours and languages."),
        "agent": (panel_agent, "Drunk Driver", "A tabular Q-learning car that trains every morning; today's best run."),
        "oss": (panel_oss, "Guest appearances", "Pull requests I opened on other people's open-source repos, merged or open."),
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
