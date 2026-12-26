"""Sprinklers for a store or an office suite in a building that has them: heads in every room, the pipe that feeds them and the
sheets that show them. The riser, its valves and the street service belong to the building and stay.

add() puts everything in the building model as objects, so the sheets and the estimate hold the same counts. Heads stand in the
middle or at the quarter points of ceiling tiles, clear of lights and air outlets, no farther apart and covering no more floor than
the usual rule for the use allows. Pipe sizes come from a table of heads fed (bimmep.FEEDS). It is a first layout by rule: a
licensed fire protection designer works out the water supply and the pipe sizes.

Lengths are feet."""
import itertools
import math

import bim
import bimmep
import drawclear

G = bim.G
SYS = "Fire protection"
HEAD, PIPE, TIE = "I-HEAD-P", "P-SPR", "FT-SPTIE"
WIDE = 15.0             # most feet between heads, both uses
OUT = 2.5               # how far a short arm reaches from a branch line to a head
UP = .3                 # a pendent head ends this far under its pipe drop
LIGHTS = {"I-TROFFER": (1.25, 2.25), "I-DOWN": (.7, .7), "I-DIFF": (1.4, 1.4), "I-GRILLE": (1.4, 1.4), "DG-FAN": (.9, .9)}      # half the space each keeps clear
TYPE = {"id": TIE, "kind": "item", "name": "Connection to the building's sprinkler main, with drain-down, test and design", "color": "#A3211B", "cost": [], "w": .6, "d": .6, "h": .6, "z": 11, "sys": SYS}
USE = {"ordinary": "Ordinary", "light": "Light"}


def hazard(use, name):
    """The usual class of a room: shops and storage hold more to burn than offices."""
    return "ordinary" if use == "store" or name.startswith(("Storage", "Stock", "Janitor", "Kitchen")) else "light"


# ---------------------------------------------------------------- where heads can stand
def rects(poly):
    """A room with square corners as rectangles, cut the way that gives the fewer."""
    best = None
    for ax in (0, 1):                                                 # slabs across x, then across y
        cuts = sorted({round(p[ax], 3) for p in poly})
        out = []
        for a, b in zip(cuts, cuts[1:]):
            if b - a < .02:
                continue
            m = (a + b) / 2
            hit = sorted(p[1 - ax] for p, q in zip(poly, poly[1:] + poly[:1]) if (p[ax] > m) != (q[ax] > m))
            for lo, hi in zip(hit[::2], hit[1::2]):
                if out and abs(out[-1][1] - a) < .01 and abs(out[-1][2] - lo) < .05 and abs(out[-1][3] - hi) < .05:
                    out[-1][1] = b
                else:
                    out.append([a, b, lo, hi])
        out = [(a, lo, b, hi) if ax == 0 else (lo, a, hi, b) for a, b, lo, hi in out]
        rank = (len(out), sum((c - a) + (d - b) for a, b, c, d in out))
        if best is None or rank < best[0]:
            best = (rank, out)
    return best[1]


def busy(k, level, poly):
    """What hangs in the ceiling of a room: [(x, y, half its width, half its depth)]."""
    out = [(*e["p"], *LIGHTS[e["type"]]) for e in k.items(level) if e["type"] in LIGHTS and G.inside(e["p"], poly)]
    for e in k.items(level):                                          # a kitchen hood holds its own fire suppression
        if e["type"] == "RS-HOOD" and G.inside(e["p"], poly):
            w, d = float(e.get("w") or 8), k.T[e["type"]]["d"]
            out.append((*e["p"], *((d / 2 + .3, w / 2 + .3) if (e.get("rot") or 0) % 180 == 90 else (w / 2 + .3, d / 2 + .3))))
    return out


def clear(p, taken):
    return not any(abs(p[0] - x) < w and abs(p[1] - y) < h for x, y, w, h in taken)


def _lines(lo, hi, n, spots, most):
    """Ways to put n lines across lo to hi on the allowed places, evenly as may be: [(widest gap, lines)]."""
    if n == 1 and hi - lo > most:
        return []
    ideal = [lo + (hi - lo) * (i + .5) / n for i in range(n)]
    fine = len(spots) > 1 and spots[1] - spots[0] < .9
    near = [sorted(spots, key=lambda s: abs(s - c))[::3 if fine else 1][:(6 if fine else 4) if n < 3 else 3 if n < 5 else 2] for c in ideal]
    out = {}
    for v in itertools.islice(itertools.product(*near), 800):
        if any(b - a < bimmep.NEAR for a, b in zip(v, v[1:])):
            continue
        wide = max([2 * (v[0] - lo), 2 * (hi - v[-1])] + [b - a for a, b in zip(v, v[1:])])
        if wide <= most + .01 and v[0] - lo > .4 and hi - v[-1] > .4:
            out[v] = wide
    return sorted(((w, v) for v, w in out.items()))[:12]


def heads(box, tile, taken, cover, others=()):
    """Places for the heads of one rectangle: the fewest that keep the rule and stay clear of lights and air outlets."""
    x0, y0, x1, y1 = box
    W, H = x1 - x0, y1 - y0
    if tile:                                                          # tiles run 2 ft in x and 4 ft in y
        X = [v for i in range(int(W / 2) + 3) for v in [tile[0] + 2 * i + 1] if x0 + .5 < v < x1 - .5]
        Y = [v for j in range(int(H / 4) + 3) for q in (1, 2, 3) for v in [tile[1] + 4 * j + q] if y0 + .5 < v < y1 - .5]
    fine = lambda a, b: [a + .5 + i * .25 for i in range(int((b - a - 1) * 4) + 1)] or [(a + b) / 2]
    if not tile or not X or not Y:
        X, Y = fine(x0, x1), fine(y0, y1)
    free = lambda p: clear(p, taken) and all(math.dist(p, q) >= bimmep.NEAR for q in others)
    counts = sorted(((a, b) for a in range(1, 12) for b in range(1, 20)), key=lambda q: (q[0] * q[1], abs(W / q[0] - H / q[1])))
    for xs, ys, last in ((X, Y, False), (fine(x0, x1), fine(y0, y1), True)):
        done = 0
        for a, b in counts:
            if W / a > WIDE or H / b > WIDE or W * H / a / b > cover * 1.001 or done > (3 if not last else 40):
                continue
            done += 1
            ways = [(s * t, u, v) for s, u in _lines(x0, x1, a, xs, WIDE) for t, v in _lines(y0, y1, b, ys, WIDE) if s * t <= cover * 1.005]
            best = None
            for area, u, v in sorted(ways):
                P = [(x, y) for y in v for x in u]
                bad = [p for p in P if not free(p)]
                if best is None or len(bad) < best[0]:
                    best = (len(bad), P, bad, u, v)
                if not bad:
                    return P
            if best and best[0] <= max(1, len(best[1]) // 3):         # one or two in the way move over by a tile
                got = _nudge(best, xs, ys, box, cover, free)
                if got:
                    return got
    return None


def _nudge(best, X, Y, box, cover, free):
    P = list(best[1])
    for p in best[2]:
        i, rest = P.index(p), [q for q in P if q != p]
        for q in sorted(((x, y) for x in X for y in Y if abs(x - p[0]) <= 4 and abs(y - p[1]) <= 4), key=lambda q: math.dist(p, q)):
            if not free(q) or any(math.dist(q, r) < bimmep.NEAR for r in rest):
                continue
            new = P[:i] + [q] + P[i + 1:]
            if all(s <= WIDE + .01 and t <= WIDE + .01 and s * t <= cover * 1.005 for s, t in (reach(r, new, [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]) for r in new)):
                P = new
                break
        else:
            return None
    return P


def reach(p, every, poly):
    """The spacing of one head across x and along y: to the next head that way, or twice the way to the wall, the larger side."""
    out = []
    for ax in (0, 1):
        wide = 0
        for s in (-1, 1):
            hit = [p[ax] + s * 99]
            for a, b in zip(poly, poly[1:] + poly[:1]):
                if (a[1 - ax] > p[1 - ax]) != (b[1 - ax] > p[1 - ax]):
                    t = a[ax] + (b[ax] - a[ax]) * (p[1 - ax] - a[1 - ax]) / (b[1 - ax] - a[1 - ax])
                    if (t - p[ax]) * s > 0:
                        hit.append(t)
            wall = min(abs(t - p[ax]) for t in hit)
            near = min((abs(q[ax] - p[ax]) for q in every if (q[ax] - p[ax]) * s > .5 and abs(q[1 - ax] - p[1 - ax]) <= abs(q[ax] - p[ax]) - .02), default=99)
            wide = max(wide, min(near, 2 * wall))
        out.append(wide)
    return tuple(out)


def _wrong(P, poly, taken, cover):
    """The heads that break a rule: in the way of a light, too close to another, or with too much floor."""
    out = []
    for i, p in enumerate(P):
        a, b = reach(p, P, poly)
        if not clear(p, taken) or any(math.dist(p, q) < bimmep.NEAR for q in P[:i]) or a > WIDE + .01 or b > WIDE + .01 or a * b > cover * 1.02:
            out.append(p)
    return out


def place(k, use):
    """The heads of every room, as objects. Returns [(object, height of its pipe end)]."""
    import fitout
    level, out = k.main[0], []
    for s in k.sol["spaces"]:
        if s["level"] != level or not s["room"]:
            continue
        r, poly = k.E[s["room"]], [tuple(p) for p in s["poly"]]
        nm, high = r.get("name") or "", float(r.get("height") or fitout.CEIL)
        cover = bimmep.HAZARDS[hazard(use, nm)][1]
        tile = fitout.tiles(poly) if r.get("ceiling") in fitout.GRID else None
        taken, best = busy(k, level, poly), None
        for part in (1, .9, .8, .7, .6):                              # closer where two parts of a room meet and leave a wide place
            got = []
            for box in sorted(rects(poly), key=lambda b: -(b[2] - b[0]) * (b[3] - b[1])):
                if min(box[2] - box[0], box[3] - box[1]) < 2.5 and got:       # a small recess, reached from the heads beside it
                    continue
                got += heads(box, tile, taken, cover * part, got) or heads(box, tile, taken, cover * part * .8, got) or [tuple(p) for row in bimmep.layout([(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])], cover * part, WIDE)[0] for p in row]
            wrong = len(_wrong(got, poly, taken, cover))
            if best is None or wrong < best[0]:
                best = (wrong, got)
            if not wrong:
                break
        for p in best[1]:
            e = k.item(HEAD, level, p, z=round(high - UP, 3), cover=cover)
            out.append((e, high))
    return out


# ---------------------------------------------------------------- the pipe
def _rows(H):
    """Heads that one branch line can feed with short arms: [[head]]."""
    out = []
    for q in sorted(H, key=lambda q: q[0]["p"][1]):
        if out and q[0]["p"][1] - out[-1][0][0]["p"][1] <= 2 * OUT - .6:
            out[-1].append(q)
        else:
            out.append([q])
    return out


def add(k, use):
    """Heads, branch lines, a main and the connection to the building's own main, at the height where they meet the fewest ducts."""
    import fitout
    k.again()
    level = k.main[0]
    spec = "ordinary" if use == "store" else "light"
    k.m["types"].append({**TYPE, "cost": [["FP-DRAIN", "count", 1], ["FP-TEST", "count", 1], ["FP-DESIGN", "count", round((k.box[2] - k.box[0]) * (k.box[3] - k.box[1]))]]})
    H = place(k, use)
    if not H:
        return
    T = {t["id"]: t for t in bim.types_of(k.m).values()}
    names = {round(x["feeds"], 2): x["n"] for x in T[PIPE]["sizes"]}
    size = lambda n: next(names[f] for f in sorted(names) if f >= bimmep.feed_size(n, spec) - .01)
    rows = _rows(H)
    hall = next((s["poly"] for s in k.sol["spaces"] if s["room"] and k.E[s["room"]].get("name") == "Back hall"), None)
    lo, hi = (min(p[0] for p in hall), max(p[0] for p in hall)) if hall else ((k.box[0] + k.box[2]) / 2 - 2, (k.box[0] + k.box[2]) / 2 + 2)
    end = k.box[3] - fitout.TF - .4                                   # where the building's main passes the back wall
    k.again(False)
    R = drawclear.Runs(k)
    R.sys["new"] = SYS
    k.T.setdefault(PIPE, T[PIPE])

    def cost(P, z, n):
        if math.dist(*P) < .06:
            return 0.0
        return R.cost("new", drawclear.pieces(k, {"id": "new", "kind": "pipe", "type": PIPE, "level": level, "path": [list(p) for p in P], "zs": [z, z], "z": z, "size": size(n)})) + .02 * math.dist(*P)

    def drop(p, y, z, tip):
        """The arm from the branch line and the drop to the head."""
        path = [[p[0], y]] + ([[p[0], p[1]]] if abs(p[1] - y) > .06 else []) + [[p[0], p[1]]]
        return path, [z] * (len(path) - 1) + [tip]
    best = None
    for z in (13.3, 12.9, 12.45, 11.0, 10.5):
        for x in (lo + (hi - lo) * t for t in (.5, .22, .78)):
            total, plan = cost([(x, rows[0][0][0]["p"][1]), (x, end)], z, len(H)), []
            for row in rows:
                Q = [q[0]["p"] for q in row]
                a, b = min(p[0] for p in Q), max(p[0] for p in Q)
                mid = [max(q[1] for q in Q) - OUT, min(q[1] for q in Q) + OUT]
                ys = sorted({round(min(max(v, min(mid)), max(mid)), 3) for v in [Q[len(Q) // 2][1], sum(p[1] for p in Q) / len(Q), Q[0][1], Q[0][1] + 1, Q[0][1] - 1]})
                got = min((cost([(min(a, x), y), (max(b, x), y)], z, len(row)) + .02 * sum(abs(p[1] - y) for p in Q), y) for y in ys if y < end - .5)
                total += got[0]
                plan.append(got[1])
            if best is None or total < best[0] - .02:
                best = (total, z, x, plan)
        if best[0] < .05 * len(rows):
            break
    _, z, x, plan = best
    r3 = lambda p: [round(p[0], 3), round(p[1], 3)]
    put = lambda path, zs, n, **kw: k.add("pipe", PIPE, level=level, size=size(n), path=[r3(p) for p in path], zs=[round(v, 3) for v in zs], z=round(zs[0], 3), **kw)
    main = []
    for row, y in zip(rows, plan):
        main.append((y, len(row)))
        for e, tip in row:
            path, zs = drop(e["p"], y, z, tip)
            put(path, zs, 1, shut=[[*r3(path[-1]), round(tip, 3)]])
        for s in (-1, 1):                                             # from the far head in to the main, larger as it feeds more
            Q = sorted({round(e["p"][0], 3) for e, _ in row if (e["p"][0] - x) * s > .05}, key=lambda v: -v * s)
            fed = [sum((e["p"][0] - v) * s > -.01 for e, _ in row) for v in Q]
            at = 0
            for j in range(len(Q)):
                if j == len(Q) - 1 or size(fed[j + 1]) != size(fed[j]):
                    put([(Q[at], y), (Q[j + 1] if j < len(Q) - 1 else x, y)], [z, z], fed[j])
                    at = j + 1
    main.sort()
    n = at = 0
    stops = [v for v, _ in main] + [end]
    for j, (y, c) in enumerate(main):                                 # the front row is the far end
        n += c
        more = n + (main[j + 1][1] if j + 1 < len(main) else 0)
        if j == len(main) - 1 or size(more) != size(n):
            if stops[j + 1] - stops[at] > .05:
                put([(x, stops[at]), (x, stops[j + 1])], [z, z], n, **({"shut": [[*r3((x, end)), round(z, 3)]]} if j == len(main) - 1 else {}))
            at = j + 1
    k.item(TIE, level, (x, end), z=round(z - .3, 3))
    k.again(False)
    k.left = drawclear.settle(k)


# ---------------------------------------------------------------- what is on it, for the checks and the sheets
def table(m, sol):
    """One row for each room: {name, number, use, sf, heads, each, limit, wide, near, bare, hits}."""
    T, E = bim.types_of(m), {e["id"]: e for e in m["els"]}
    H = [e for e in m["els"] if e["kind"] == "item" and T[e["type"]].get("head") and e.get("phase") != "demo"]
    out = []
    for s in sol["spaces"]:
        if not s["room"]:
            continue
        r, poly = E[s["room"]], [tuple(p) for p in s["poly"]]
        mine = [e for e in H if e["level"] == s["level"] and G.inside(e["p"], poly)]
        P = [tuple(e["p"]) for e in mine]
        lim = min((e.get("cover") or T[e["type"]].get("cover") or 225 for e in mine), default=0)
        S = [reach(p, P, poly) for p in P]
        hang = [(*e["p"], *LIGHTS[e["type"]]) for e in m["els"] if e.get("type") in LIGHTS and e["level"] == s["level"] and e.get("phase") != "demo" and G.inside(e["p"], poly)]
        x0, y0, x1, y1 = min(p[0] for p in poly), min(p[1] for p in poly), max(p[0] for p in poly), max(p[1] for p in poly)
        far = 0.0
        for i in range(int((x1 - x0) / 1.5) + 1):                     # the open floor farthest from a head
            for j in range(int((y1 - y0) / 1.5) + 1):
                q = (x0 + .4 + 1.5 * i, y0 + .4 + 1.5 * j)
                if G.inside(q, poly) and P:
                    far = max(far, min(math.dist(p, q) for p in P))
        out.append({"id": s["room"], "name": r.get("name") or "Room", "number": r.get("number") or "", "use": "ordinary" if lim and lim <= 130 else "light", "sf": s["area"], "heads": len(P), "limit": lim, "each": max((a * b for a, b in S), default=0),
                    "wide": max((max(q) for q in S), default=0), "near": min((math.dist(a, b) for a, b in itertools.combinations(P, 2)), default=99), "far": far, "hits": sum(not clear(p, [(a, b, c * .8, d * .8) for a, b, c, d in hang]) for p in P)})
    return out


def checks(m, sol):
    """The heads against the usual spacing rules, for a model that has any."""
    T = bim.types_of(m)
    if not any(e["kind"] == "item" and T[e["type"]].get("head") and e.get("phase") != "demo" for e in m["els"]):
        return []
    R, out = table(m, sol), []
    bare = [r["name"] for r in R if not r["heads"] and r["sf"] > 24]
    out.append([not bare, f"Every room has a sprinkler head; {len(R)} rooms." if not bare else f"No sprinkler head in {', '.join(bare)}."])
    for r in R:
        if not r["heads"]:
            continue
        if r["each"] > r["limit"] * 1.03 or r["wide"] > WIDE + .1 or r["far"] > 10.7:
            out.append([False, f"{r['name']}: the sprinkler heads stand up to {r['wide']:.1f} ft apart and one covers {r['each']:.0f} SF. The rule here is {WIDE:.0f} ft and {r['limit']:.0f} SF."])
        if r["near"] < bimmep.NEAR - .02:
            out.append([False, f"{r['name']}: two sprinkler heads are {r['near']:.1f} ft apart, closer than 6 ft."])
        if r["hits"]:
            out.append([False, f"{r['name']}: a sprinkler head stands in a light or an air outlet."])
    if len(out) == 1:
        out.append([True, f"Sprinkler heads stand no more than {max(r['wide'] for r in R):.1f} ft apart, and each covers no more floor than the rule for its room allows."])
    return out


# ---------------------------------------------------------------- the sheets
RED = (.72, .14, .11)
MINE = lambda t: t.get("sys") == SYS
ROUGH = "Laid out by rule for a first estimate. A licensed fire protection designer tests the water supply, does the hydraulic calculation, sizes the pipe and gets the permit."


def pipes(B):
    return [(B.E[i], r) for i, r in B.R.items() if r["kind"] == "pipe" and B.T[r["type"]].get("sys") == SYS]


def heads_of(B):
    return [(B.E[i], r) for i, r in B.R.items() if r["kind"] == "item" and B.T[r["type"]].get("head")]


def symbol(sh, c, k):
    """A pendent head: a filled dot in a ring."""
    sh.circle(c, 4.6 * k, "medium", RED, fill=(1, 1, 1))
    sh.circle(c, 1.9 * k, "thin", RED, fill=RED)


def _feet(B):
    got = {}
    for e, r in pipes(B):
        got[e.get("size") or "1 in"] = got.get(e.get("size") or "1 in", 0) + r["q"]["length"]
    return sorted(got.items(), key=lambda q: float(sum(float(x) if "/" not in x else int(x[0]) / int(x[2]) for x in q[0].split()[0].split("-"))))


def plan(sh, B, S, info, l):
    import drawmep
    import drawsheets as D
    import fitsheets
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 300 * k
    X, label = D.plan_box(sh, B, nw, (3, 3, 3, 3), most=S["plan_scale"])
    D.shell(sh, X, B, l, walls="gray", items=False, tags=False)
    for i, r, q in fitsheets._items(B, l, {"I-TROFFER": "t", "I-DIFF": "d", "I-GRILLE": "g", "I-DOWN": "l"}):      # lights and air outlets, pale
        w, h = (1, 2) if q == "t" else (1, 1) if q != "l" else (.35, .35)
        a, b = X((B.E[i]["p"][0] - w, B.E[i]["p"][1] + h)), X((B.E[i]["p"][0] + w, B.E[i]["p"][1] - h))
        sh.rect(*a, *b, "thin", D.LIGHT)
    runs = []
    for e, r in pipes(B):
        P = [X(p) for p in e["path"]]
        flat = [P[0]] + [b for a, b in zip(P, P[1:]) if math.dist(a, b) > .5]
        if len(flat) < 2:
            continue
        big = float((e.get("size") or "1").split()[0].split("-")[0]) >= 2
        sh.path(flat, "heavy" if big else "medium", RED)
        for a, b in zip(flat, flat[1:]):
            m = max(1, int(math.dist(a, b) / (9 * k)))
            sh.taken += [(p[0] - 1.5 * k, p[1] - 1.5 * k, p[0] + 1.5 * k, p[1] + 1.5 * k) for p in ((a[0] + (b[0] - a[0]) * j / m, a[1] + (b[1] - a[1]) * j / m) for j in range(m + 1))]
        runs.append((e, r, SYS))
    for e, r in heads_of(B):
        c = X(e["p"])
        symbol(sh, c, k)
        sh.taken.append((c[0] - 6 * k, c[1] - 6 * k, c[0] + 6 * k, c[1] + 6 * k))
    for i, r in B.on(l):
        if r["type"] == TIE:
            c = X(B.E[i]["p"])
            sh.rect(c[0] - 6 * k, c[1] - 6 * k, c[0] + 6 * k, c[1] + 6 * k, "heavy", RED, fill=D.WHITE)
            sh.taken.append((c[0] - 7 * k, c[1] - 7 * k, c[0] + 7 * k, c[1] + 7 * k))
            w = sh.len("Building's main", 8, True) / 2
            sh.put([(c[0] + d * (w + 12 * k), c[1] + v * k) for v in (-13, 0, 13, 26) for d in (-1, 1)] + [(c[0], c[1] - 20 * k)], "Building's main", 8, bold=True, color=RED, box=True)
    D.room_names(sh, X, B, l, area=False, clg=False, color=D.MID)
    drawmep._sizes(sh, X, [q for q in runs if len(q[0]["path"]) > 1 and math.dist(*q[0]["path"][:2]) > OUT + .1], RED)
    fitsheets._foot(sh, X, "Sprinkler plan", label)
    nx = x1 - nw + 18 * k
    y = fitsheets._head(sh, nx, y0, x1, "Legend and counts")
    for draw, t, n in ((lambda c: symbol(sh, c, k), "Sprinkler head, pendent, quick response", str(len(heads_of(B)))), (lambda c: sh.line((c[0] - 14 * k, c[1]), (c[0] + 14 * k, c[1]), "medium", RED), "Sprinkler pipe, under 2 in", f"{sum(q for s, q in _feet(B) if float(s[0]) < 2):,.0f} ft"),
                       (lambda c: sh.line((c[0] - 14 * k, c[1]), (c[0] + 14 * k, c[1]), "heavy", RED), "Sprinkler pipe, 2 in and larger", f"{sum(q for s, q in _feet(B) if float(s[0]) >= 2):,.0f} ft"),
                       (lambda c: sh.rect(c[0] - 6 * k, c[1] - 6 * k, c[0] + 6 * k, c[1] + 6 * k, "heavy", RED), "Connection to the building's main", str(sum(r["type"] == TIE for r in B.R.values())))):
        draw((nx + 14 * k, y))
        ye = sh.para(nx + 36 * k, y - S["note"] * k * .5, t, x1 - nx - 96 * k)
        sh.text(x1, y, n, bold=True, anchor="r")
        y = max(y + 22 * k, ye + 9 * k)
    y = sh.para(nx, y, "Feet include the short arms and the drops to the heads. Pale squares are lights and air outlets.", x1 - nx, S["small"], color=D.MID) + 8 * k
    sh.notes(nx, y, x1 - nx, "Sprinkler notes", [ROUGH, "The riser, its valves, the alarm and the street service are the building's own. They are assumed to be there and large enough, and they stay.",
             "Where the building's main enters this suite is assumed at the back wall. Find the real place before ordering pipe.", "Heads stand in the middle or at the quarter points of ceiling tiles. No head is within 6 ft of another in the same room.",
             "Keep 18 in clear under every head. Shelves higher than 12 ft need a special design.", "Pipe hangs from the structure above the ducts where it can, and steps past a duct where it cannot. Brace it where the code asks for it.",
             "The space over the ceiling is taken as free of anything that burns, so it has no heads. The designer confirms this.", "Shut off and drain the system only with the landlord's and the fire department's agreement, and keep a fire watch while it is off."], bottom=y1)


def _detail(sh, box):
    """A head in the ceiling, seen from the side, not to scale."""
    import drawsheets as D
    k, S = sh.k, sh.S
    x0, y0, x1, y1 = box
    cx = x0 + (x1 - x0) * .34
    top, ceil = y0 + 34 * k, y0 + (y1 - y0) * .72
    sh.line((x0 + 10 * k, y0 + 12 * k), (x0 + (x1 - x0) * .62, y0 + 12 * k), "heavy")
    sh.circle((cx - 62 * k, top), 8 * k, "heavy", RED)                # the branch line, cut across
    sh.line((cx - 62 * k, y0 + 12 * k), (cx - 62 * k, top - 8 * k), "medium")
    for d in (-2.5, 2.5):
        sh.path([(cx - 54 * k, top + d * k), (cx - d * k, top + d * k), (cx - d * k, ceil - 3 * k)], "medium", RED)
    sh.line((x0 + 10 * k, ceil), (cx - 9 * k, ceil), "heavy")
    sh.line((cx + 9 * k, ceil), (x0 + (x1 - x0) * .62, ceil), "heavy")
    sh.path([(cx - 13 * k, ceil + 1 * k), (cx + 13 * k, ceil + 1 * k), (cx + 9 * k, ceil + 5 * k), (cx - 9 * k, ceil + 5 * k)], "medium", fill=D.WHITE, close=True)
    sh.path([(cx - 4 * k, ceil + 5 * k), (cx, ceil + 14 * k), (cx + 4 * k, ceil + 5 * k)], "medium", RED)
    sh.line((cx - 7 * k, ceil + 15 * k), (cx + 7 * k, ceil + 15 * k), "heavy", RED)
    lx = x0 + (x1 - x0) * .66
    for i, (p, t) in enumerate((((x0 + (x1 - x0) * .6, y0 + 12 * k), "Existing structure"), ((cx - 54 * k, top + 5 * k), "Branch line on a hanger"), ((cx + 2 * k, (top + ceil) / 2), "1 in arm and drop, up to 2 ft 6 in over"), ((x0 + (x1 - x0) * .58, ceil), "Ceiling"), ((cx + 11 * k, ceil + 4 * k), "Head with its trim ring, in the middle or at a quarter point of the tile"))):
        y = y0 + 12 * k + i * (y1 - y0 - 40 * k) / 4.6
        sh.path([p, (lx - 14 * k, y), (lx - 4 * k, y)], "thin", D.MID)
        sh.para(lx, y - S["small"] * k * .5, t, x1 - lx, S["small"])


def schedule(sh, B, S, info, l):
    """Every pipe in a slanted view, a head up close, the heads room by room, and what the estimate counts."""
    import drawmep
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    right = max(430 * k, (x1 - x0) * .34)
    X1 = x1 - right - 20 * k
    lev = {q["id"]: q["elev"] for q in B.m["levels"]}
    iso = lambda p: ((p[0] - p[1] * .62) * .9, p[2] * 1.7 + (p[0] * .16 + p[1] * .5))
    box = (x0, y0, X1, y1 - 200 * k)
    L3 = [(e, [iso((*p, z + lev[e["level"]])) for p, z in zip(e["path"], e.get("zs") or [e["z"]] * len(e["path"]))]) for e, _ in pipes(B)]
    pts = [p for _, P in L3 for p in P]
    if pts:
        b = (min(p[0] for p in pts) - 2, min(p[1] for p in pts) - 2, max(p[0] for p in pts) + 2, max(p[1] for p in pts) + 2)
        s_ = min((box[2] - box[0]) / (b[2] - b[0]), (box[3] - box[1] - 40 * k) / (b[3] - b[1])) / 72
        V = D.View(sh, s_, (box[0] + box[2]) / 2 - (b[0] + b[2]) / 2 * s_ * 72, (box[1] + box[3] - 40 * k) / 2 + (b[1] + b[3]) / 2 * s_ * 72)
        for e, P in L3:
            Q = [V(p) for p in P]
            sh.path(Q, "heavy" if float((e.get("size") or "1")[0]) >= 2 else "medium", RED)
            for a, c in zip(Q, Q[1:]):
                m = max(1, int(math.dist(a, c) / (7 * k)))
                sh.taken += [(p[0] - k, p[1] - k, p[0] + k, p[1] + k) for p in ((a[0] + (c[0] - a[0]) * j / m, a[1] + (c[1] - a[1]) * j / m) for j in range(m + 1))]
        for e, r in heads_of(B):
            c = V(iso((*e["p"], r["z"][0] + lev[l["id"]] * 0)))
            sh.path([(c[0] - 3.5 * k, c[1]), (c[0] + 3.5 * k, c[1]), (c[0], c[1] + 5 * k)], "thin", RED, fill=RED, close=True)
        for i, r in B.R.items():
            if r["type"] == TIE:
                c = V(iso((*B.E[i]["p"], sum(r["z"]) / 2)))
                sh.rect(c[0] - 6 * k, c[1] - 6 * k, c[0] + 6 * k, c[1] + 6 * k, "heavy", RED, fill=D.WHITE)
                w = sh.len("Building's main", 8, True) / 2
                sh.put([(c[0] + d * (w + 12 * k), c[1] + v * k) for v in (0, -13, 13) for d in (1, -1)], "Building's main", 8, bold=True)
        for e, P in sorted(L3, key=lambda q: -max(math.dist(a, c) for a, c in zip(q[1], q[1][1:]))):
            a, c = max(zip(P, P[1:]), key=lambda q: math.dist(*q))
            A, C = V(a), V(c)
            t = (e.get("size") or "").replace(" in", '"')
            w = sh.len(t, 7) / 2
            if not t or math.dist(A, C) < 40 * k:
                continue
            for f, (dx, dy) in itertools.product((.5, .3, .7), ((1, .9), (-1, -.9), (1, -.9), (-1, .9))):
                p = (A[0] + (C[0] - A[0]) * f + dx * (w + 3 * k), A[1] + (C[1] - A[1]) * f + dy * 6 * k)
                if sh.free((p[0] - w, p[1] - 3.8 * k, p[0] + w, p[1] + 3.8 * k), .3):
                    sh.text(p[0], p[1], t, 7, anchor="m", color=RED)
                    break
    sh.view_title(x0 + 4 * k, box[3] - 14 * k, 1, "Sprinkler piping diagram", None)
    _detail(sh, (x0, y1 - 180 * k, x0 + min(430 * k, X1 - x0), y1 - 36 * k))
    sh.view_title(x0 + 4 * k, y1 - 14 * k, 2, "Head in a tile ceiling", None)
    if X1 - x0 > 720 * k:
        sh.notes(x0 + 470 * k, y1 - 180 * k, X1 - x0 - 490 * k, "Spacing rules used", [f"{USE[u]} class: at most {bimmep.HAZARDS[u][1]} SF for a head and {WIDE:.0f} ft between heads, half that to a wall." for u in ("light", "ordinary") if any(r["use"] == u for r in table(B.m, B.sol))]
                 + ["A head's floor is its widest spacing one way times its widest spacing the other way, walls counted twice.", "Pipe sizes come from a table of heads fed, larger toward the building's main. The hydraulic calculation can make them smaller or larger."], bottom=y1)
    nx = x1 - right
    R = sorted(table(B.m, B.sol), key=lambda r: str(r["number"]))
    y, _ = D.table(sh, nx, y0, right, "Heads by room", ["No.", "Room", "Class", "SF", "Heads", "SF a head", "Limit", "Widest"], [[r["number"], r["name"], USE[r["use"]], f"{r['sf']:,.0f}", r["heads"], f"{r['each']:.0f}", f"{r['limit']:.0f}", D.feet(r["wide"])] for r in R]
                   + [["", "Total", "", f"{sum(r['sf'] for r in R):,.0f}", sum(r["heads"] for r in R), "", "", ""]], [.65, 2.3, 1.15, .85, .85, .95, .8, 1.0], y1 - 230 * k, S["note"] * .92)
    y = drawmep.pricelist(sh, B, nx, y + 16 * k, right, y1 - 90 * k, MINE, D)
    sh.notes(nx, y + 14 * k, right, "Schedule notes", [ROUGH, "The table above holds the same quantities as the estimate. Head lines include the trim ring; pipe lines include the usual fittings and hangers.", "Not counted: a new riser, valves, backflow preventer, pump or street service, seismic bracing, and work outside this suite."], S["small"] * 1.08, bottom=y1)


KEYS = {"fireplan": plan, "firesched": schedule}
