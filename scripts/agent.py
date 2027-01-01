#!/usr/bin/env python3
"""Drunk Driver: a tabular Q-learning car that trains a little every morning.

Each run (one per day, from GitHub Actions) plays EPISODES episodes on this
month's track, saves its brain to agent/brain.json and appends one line to
agent/log.json. The profile draws the car's best guess (greedy run) from it.
Slippery road: 10% of the time the car does a random move, so it has to learn
a line that survives mistakes.
"""
import datetime as dt, json, os, random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRAIN = os.path.join(ROOT, "agent", "brain.json")
LOG = os.path.join(ROOT, "agent", "log.json")

# one track per month, picked by month number. '#' grass, '.' road, 'S' start, 'F' finish
TRACKS = [
    [
        "########################",
        "#S.......######........#",
        "########.######.######.#",
        "########.......F######.#",
        "#############.########.#",
        "#.......#####.###......#",
        "#.#####.#####.###.######",
        "#.#####.......###......#",
        "#.###################..#",
        "#......................#",
        "########################",
    ],
    [
        "########################",
        "#S.............#########",
        "##############.#########",
        "#........#####......####",
        "#.######.##########.####",
        "#.######.......####.####",
        "#.############.####.####",
        "#..........###......####",
        "##########.#############",
        "##########F#############",
        "########################",
    ],
    [
        "########################",
        "#S...####.........######",
        "####.####.#######.######",
        "####......#######.....##",
        "#################.###.##",
        "###.........####..###.##",
        "###.#######.####.####.##",
        "###.#######......####..#",
        "###.##################.#",
        "###F...................#",
        "########################",
    ],
]
MOVES = [(-1, 0), (1, 0), (0, -1), (0, 1)]   # up, down, left, right
EPISODES, MAX_STEPS, SLIP = 25, 250, 0.10
ALPHA, GAMMA = 0.5, 0.97


def track_for(day):
    return TRACKS[(day.year * 12 + day.month) % len(TRACKS)]


def find(grid, ch):
    for r, row in enumerate(grid):
        c = row.find(ch)
        if c >= 0:
            return r, c


def step(grid, pos, a, rng, slip=True):
    if slip and rng.random() < SLIP:
        a = rng.randrange(4)
    r, c = pos[0] + MOVES[a][0], pos[1] + MOVES[a][1]
    cell = grid[r][c]
    if cell == "#":       # into the grass: stuck for a turn, and it hurts
        return pos, -10.0, False, "crash"
    if cell == "F":
        return (r, c), 50.0, True, "finish"
    return (r, c), -1.0, False, None


def key(p):
    return f"{p[0]},{p[1]}"


def greedy(grid, Q):
    """the car's best guess, no randomness. returns (path, outcome)."""
    pos, path, seen = find(grid, "S"), [find(grid, "S")], set()
    for _ in range(MAX_STEPS):
        q = Q.get(key(pos), [0, 0, 0, 0])
        a = max(range(4), key=lambda i: (q[i], -i))
        nxt, _, done, why = step(grid, pos, a, None, slip=False)
        nxt = nxt if why != "crash" else pos
        if why == "crash":
            path.append((pos[0] + MOVES[a][0], pos[1] + MOVES[a][1]))
            return path, "crash"
        path.append(nxt)
        if done:
            return path, "finish"
        if nxt in seen:
            return path, "loop"
        seen.add(nxt)
        pos = nxt
    return path, "timeout"


def train(today):
    grid = track_for(today)
    tid = TRACKS.index(grid)
    brain = json.load(open(BRAIN)) if os.path.exists(BRAIN) else {}
    log = json.load(open(LOG)) if os.path.exists(LOG) else []
    if log and log[-1]["date"] == today.isoformat():
        return grid, brain, log            # already trained today
    if brain.get("track") != tid:          # new month, new track: fresh brain
        brain = {"track": tid, "Q": {}, "episodes": 0, "season_start": today.isoformat()}
    Q, rng = brain["Q"], random.Random(today.toordinal())
    done_eps = brain["episodes"]
    finishes = 0
    for e in range(EPISODES):
        eps = max(0.05, 0.6 * (0.992 ** (done_eps + e)))   # explores a lot early, settles later
        pos = find(grid, "S")
        for _ in range(MAX_STEPS):
            q = Q.setdefault(key(pos), [0.0] * 4)
            a = rng.randrange(4) if rng.random() < eps else max(range(4), key=lambda i: q[i])
            nxt, rew, done, why = step(grid, pos, a, rng)
            nq = Q.setdefault(key(nxt), [0.0] * 4)
            target = rew + (0 if done else GAMMA * max(nq))
            q[a] += ALPHA * (target - q[a])
            pos = nxt
            if done:
                finishes += why == "finish"
                break
    brain["episodes"] = done_eps + EPISODES
    path, outcome = greedy(grid, Q)
    log.append({"date": today.isoformat(), "track": tid, "episodes": brain["episodes"],
                "finishes_today": finishes, "greedy": outcome, "steps": len(path) - 1,
                "path": [list(p) for p in path]})
    log = log[-120:]
    os.makedirs(os.path.dirname(BRAIN), exist_ok=True)
    json.dump(brain, open(BRAIN, "w"), separators=(",", ":"))
    with open(LOG, "w") as f:   # one day per line, so diffs read like a diary
        f.write("[\n" + ",\n".join(json.dumps(e, separators=(",", ":")) for e in log) + "\n]\n")
    return grid, brain, log


if __name__ == "__main__":
    import sys
    day = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today()
    g, b, l = train(day)
    print(l[-1]["date"], "track", l[-1]["track"], "eps", l[-1]["episodes"], l[-1]["greedy"], l[-1]["steps"], "finishes", l[-1]["finishes_today"])
