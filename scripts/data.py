#!/usr/bin/env python3
"""Live GitHub data for the profile: fetch() pulls repos and commits, crunch() turns them into numbers.

Runs every day in GitHub Actions (see .github/workflows/refresh.yml).
Everything static (words, projects, stack) lives in profile.json; every number,
chart and "recently pushed" line is pulled fresh from the GitHub API.

Local run:   GH_TOKEN=... python3 scripts/build.py
             USE_GH_CLI=1 python3 scripts/build.py        (uses `gh api`)
             FIXTURE=data.json python3 scripts/build.py   (no network)
"""
import base64, collections, datetime as dt, html, io, json, math, os, subprocess, sys
import time, urllib.parse, urllib.request


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "profile.json"), encoding="utf-8"))
LOGIN = os.environ.get("GH_LOGIN") or CFG["login"]
TZ = dt.timezone(dt.timedelta(minutes=CFG.get("utc_offset_minutes", 0)))
NOW = dt.datetime.now(TZ)
TODAY = NOW.date()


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
    # pull requests I opened on other people's repos (the open-source side)
    prs = []
    for page in range(1, 4):
        try:
            d = api("search/issues", {"q": f"author:{LOGIN} type:pr -user:{LOGIN}", "sort": "created",
                                      "order": "desc", "per_page": 100, "page": page})
        except Exception as e:
            print(f"pr search failed ({e}); skipping", file=sys.stderr)
            break
        prs += [{"repo": it["repository_url"].split("/repos/")[1], "title": it["title"], "state": it["state"],
                 "merged": bool((it.get("pull_request") or {}).get("merged_at")),
                 "created": it["created_at"], "number": it["number"]} for it in d["items"]]
        if len(d["items"]) < 100:
            break
    return {"repos": repos, "commits": commits, "capped": capped, "prs": prs}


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

    # open source: PRs on repos outside my own orgs and team repos
    skip_owners = {o.lower() for o in CFG.get("oss_skip_owners", [])}
    oss = [p for p in raw.get("prs", []) if p["repo"].split("/")[0].lower() not in skip_owners]
    shown_oss = sorted((p for p in oss if p["merged"] or p["state"] == "open"), key=lambda p: (not p["merged"], p["created"][::-1] and ""), reverse=False)
    shown_oss.sort(key=lambda p: p["created"], reverse=True)
    shown_oss.sort(key=lambda p: not p["merged"])

    return dict(oss=shown_oss, oss_merged=sum(p["merged"] for p in oss),
                oss_open=sum(p["state"] == "open" for p in oss),
                oss_repos=len({p["repo"] for p in shown_oss}),
                per_day=per_day, start=start, end=end, total=sum(per_day.values()),
                active=len(per_day), longest=longest, current=current, busiest=busiest,
                hours=hours, by_repo=by_repo, langs=langs, halves=halves, recent=recent,
                own=own, truncated=truncated,
                since=min((r['created_at'][:4] for r in own.values()), default=str(TODAY.year)),
                n_public=sum(not r["private"] for r in own.values()),
                n_private=sum(bool(r["private"]) for r in own.values()))


