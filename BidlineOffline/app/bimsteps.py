"""Measures stairs and railings of an opened model from their triangles, as the flights of bimstair.py and as paths."""
import itertools
import math

import numpy as np

import bimgeom as G
import bimroof
import bimstair


def _parts(t, tol=1e-3):
    """Triangles grouped into pieces that share corners: an array of piece numbers."""
    _, v = np.unique(np.round(t.reshape(-1, 3) / tol).astype(np.int64), axis=0, return_inverse=True)
    v = v.reshape(-1, 3)
    up = np.arange(v.max() + 1)
    while True:             # the smallest number reaches every corner of a piece
        low = up[v].min(axis=1)
        new = up.copy()
        for k in range(3):
            np.minimum.at(new, v[:, k], low)
        new = new[new]
        if (new == up).all():
            break
        up = new
    return np.unique(up[v[:, 0]], return_inverse=True)[1]


def _treads(t, tol=.02):
    """Level faces looking up, one a height: (height, area, center, corner points in plan), from the lowest."""
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
    A = np.linalg.norm(n, axis=1)
    up = (n[:, 2] > .995 * A) & (A > 1e-6)
    f, a = t[up], A[up]
    if not len(f):
        return []
    z = f[:, :, 2].mean(axis=1)
    order = np.argsort(z)
    cuts = np.flatnonzero(np.diff(z[order]) > tol) + 1
    out = []
    for ii in np.split(order, cuts):
        g = _parts(f[ii] * (1, 1, 0) + (0, 0, 0), .01)
        for k in range(g.max() + 1):
            jj = ii[g == k]
            area = float(a[jj].sum())
            if area > .15:
                p = f[jj][:, :, :2].reshape(-1, 2)
                h, wide = _hull(p)
                if wide < .4 or area < .3 * h:              # the edge of a riser, or the top of a stringer that turns
                    continue
                c = (f[jj][:, :, :2].mean(axis=1) * a[jj][:, None]).sum(axis=0) / area
                out.append({"z": float(z[jj].mean()), "area": min(area, h), "c": c, "p": p})       # some files draw a face more than once
    keep = []
    for i, x in enumerate(out):         # a face just under another one is the layer below it
        lo, hi = x["p"].min(axis=0), x["p"].max(axis=0)
        for y in out:
            if .02 < y["z"] - x["z"] < .35:
                q = np.minimum(hi, y["p"].max(axis=0)) - np.maximum(lo, y["p"].min(axis=0))
                if (q > 0).all() and q.prod() > .6 * (hi - lo).prod():
                    break
        else:
            keep.append(x)
    return keep


def _hull(p):
    """Area of the shape around points in plan, and its least width."""
    q = np.unique(np.round(p, 3), axis=0).tolist()
    h = [q[i] for i in bimroof._hull(q, range(len(q)))] if len(q) > 2 else []
    if len(h) < 3:
        return 0.0, 0.0
    H = np.array(h)
    w = []
    for a, b in zip(H, np.roll(H, -1, axis=0)):
        d = b - a
        L = np.hypot(*d)
        if L > .02:
            w.append(float(np.ptp(H @ np.array([-d[1], d[0]]) / L)))
    return abs(G.area(h)), min(w, default=0.0)


def _extent(p, u):
    d = p @ u
    return float(d.min()), float(d.max())


def fit_stairs(tris):
    """A stair in the file can climb several floors, with the floor itself missing from its steps: one result for each climb,
    or the reason it cannot be described."""
    T = sorted(_treads(tris), key=lambda x: x["z"])
    d = np.diff([x["z"] for x in T])
    d = d[d > .25]
    if len(d) < 2:
        return "has no level treads in the file"
    r = float(np.median(d))
    cut = [i + 1 for i, (a, b) in enumerate(zip(T, T[1:])) if 1.6 * r < b["z"] - a["z"] < 2.4 * r]
    out = []
    for a, b in zip([0, *cut], [*cut, len(T)]):
        f = _fit(T[a:b])
        if isinstance(f, str):
            return f
        out.append(f)
    return out


def _fit(T):
    if len(T) < 2:
        return "has no level treads in the file"
    by = {}
    for x in T:                         # the largest face at each height is the step; tops of stringers are narrow
        k = next((z for z in by if abs(z - x["z"]) < .1), x["z"])
        by.setdefault(k, []).append(x)
    S = [max(v, key=lambda x: x["area"]) for _, v in sorted(by.items())]
    med = float(np.median([s["area"] for s in S]))
    S = [s for s in S if s["area"] > .35 * med]
    if len(S) < 2:
        return "has no level treads in the file"
    dz = np.diff([s["z"] for s in S])
    r = float(np.median(dz))
    if not .25 < r < 1.2 or (np.abs(dz - r) > .08).any():
        return "has steps of different heights"
    foot = S[0]["z"] - r
    C = np.array([s["c"] for s in S])
    m = len(S)
    r3 = lambda x: round(float(x), 4)
    spin = _spiral(S, C, r, foot)
    if spin:
        return spin
    # which way each step climbs: to the next step of about its own size
    flights, i = [], 0
    plain = [s["area"] < 1.35 * med for s in S]
    while i < m:
        if not plain[i] or (flights and i < flights[-1][1] + 2):
            i += 1
            continue
        j = i
        while j + 1 < m and plain[j + 1]:
            d = C[j + 1] - C[j]
            if not .5 < np.linalg.norm(d) < 1.8 or j > i and np.linalg.norm(d - (C[j] - C[j - 1])) > .06:
                break
            j += 1
        if j == i and m <= 3:
            return "has too few steps"
        flights.append((i, j))
        i = j + 1
    firm = _runs(C, plain)              # a wedge can be as large as a step, so the long flights are tried by themselves first
    if len(firm) > 1 and firm != flights:
        f = _legs(S, C, r, foot, firm, {}, 0)
        if not isinstance(f, str):
            return f
    long = [float(np.linalg.norm(C[j] - C[i])) / (j - i) for i, j in flights if j > i]
    alone = [k for k, (i, j) in enumerate(flights) if i == j]
    if not long or len(alone) > 3:
        return "has winding steps or steps of different shapes"
    if alone:                           # a flight of one step does not say which way it climbs: try its four sides
        best = None
        for q in itertools.product(range(4), repeat=len(alone)):
            f = _legs(S, C, r, foot, flights, dict(zip(alone, q)), float(np.median(long)))
            if isinstance(f, str):
                best = best or f
            elif best is None or isinstance(best, str) or f["off"] < best["off"]:
                best = f
        return best
    return _legs(S, C, r, foot, flights, {}, 0)


def _taper(S, i, j, u, v, x0):
    """The sides of a flight that narrows or widens evenly on its way up: ((right, by foot), (left, by foot)) measured from its
    first riser at x0, or None for sides that run along the climb, or that are not straight."""
    lo, hi = [], []
    for q in range(i, j + 1):
        a, b = S[q]["p"] @ u, S[q]["p"] @ v
        for at in (a.min(), a.max()):
            y = b[np.abs(a - at) < .02]
            lo.append((at - x0, y.min()))
            hi.append((at - x0, y.max()))
    out = []
    for e in (np.array(lo), np.array(hi)):
        k, c = np.polyfit(e[:, 0], e[:, 1], 1)
        if np.abs(e[:, 0] * k + c - e[:, 1]).max() > .12:
            return None
        out.append((float(c), float(k)))
    return tuple(out) if abs(out[1][1] - out[0][1]) * (j - i + 1) > .15 else None


def _runs(C, plain):
    """Flights that show themselves: three or more steps evenly on one line, or two at the foot or the top."""
    m, out, i = len(C), [], 0
    while i < m - 1:
        d, j = C[i + 1] - C[i], i
        while j + 1 < m and plain[j] and plain[j + 1] and .5 < np.linalg.norm(d) < 1.8 and np.linalg.norm(C[j + 1] - C[j] - d) < .06:
            j += 1
        if j - i > 1 or j > i and (i == 0 or j == m - 1):
            out.append((i, j))
            i = j
        i += 1
    return out


def _sides(p):
    """The direction of the longest side of a step in plan."""
    q = np.unique(np.round(p, 3), axis=0).tolist()
    H = np.array([q[i] for i in bimroof._hull(q, range(len(q)))])
    d = np.roll(H, -1, axis=0) - H
    d = d[np.argmax(np.hypot(*d.T))]
    return d / np.hypot(*d)


def _legs(S, C, r, foot, flights, turned, T1):
    """The flights and what joins them. turned: which of its four sides a flight of one step climbs toward, and T1 its tread."""
    m = len(S)
    r3 = lambda x: round(float(x), 4)
    legs = []
    for k, (i, j) in enumerate(flights):
        if k in turned:
            u = _sides(S[i]["p"])
            for _ in range(turned[k]):
                u = np.array([-u[1], u[0]])
            d = u * T1
        else:
            d = (C[j] - C[i]) / (j - i)
        go = float(np.linalg.norm(d))
        u = d / go
        if j > i:                           # a flight that tapers to one side: its risers say which way it climbs, not its middles
            n = _sides(S[i]["p"])
            n = np.array([-n[1], n[0]]) if (np.array([-n[1], n[0]]) @ u) > 0 else np.array([n[1], -n[0]])
            if .9 < n @ u < .99999:
                go, u = float(d @ n), n
        v = np.array([-u[1], u[0]])
        P = np.concatenate([S[q]["p"] for q in range(i, j + 1)])
        y0, y1 = _extent(P, v)
        deep = [_extent(S[q]["p"], u) for q in range(i, j + 1)]
        side = [_extent(S[q]["p"], v) for q in range(i, j + 1)]
        size = [(b - a) * (d - c) for (a, b), (c, d) in zip(deep, side)]
        y0, y1 = (float(np.median([x[k] for x in side])) for k in (0, 1))
        back = float(np.median([b - (q - i) * go for q, (a, b) in enumerate(deep, i)]))      # the back edge of a tread is where the next riser stands
        lean = _taper(S, i, j, u, v, back - go) if j > i + 1 else None
        if lean:
            size = [(b - a) * (lean[1][0] - lean[0][0] + (lean[1][1] - lean[0][1]) * (q + .5) * go) for q, (a, b) in enumerate(deep)]
        elif max(b - a for a, b in side) - min(b - a for a, b in side) > .6:
            return "has winding steps or steps of different shapes"
        if k in turned and not .6 * go < deep[0][1] - deep[0][0] < 1.3 * go:
            return "has winding steps or steps of different shapes"
        if any(abs(S[q]["area"] / s - 1) > .2 for q, s in zip(range(i, j + 1), size)):
            return "has winding steps or steps of different shapes"
        more = {}
        if lean:                            # its width at the first riser, and at the last
            (a0, a1), (b0, b1) = lean
            X = (j - i + 1) * go
            y0, y1 = a0, b0
            more = {"w2": b0 - a0 + (b1 - a1) * X, "sh": (a1 + b1) / 2 * X}
        legs.append({"i": i, "j": j, "T": go, "u": u, "w": y1 - y0, "at": u * (back - go) + v * (y0 + y1) / 2, **more})
    if not legs or legs[0]["i"] != 0 and legs[0]["i"] > 1:
        return "does not start with a flight"
    T0 = legs[0]["T"]
    for a, b in zip(legs, legs[1:]):
        if not 2 <= b["i"] - a["j"] <= 13:
            return "has winding steps or steps of different shapes"
        a["wind"] = b["i"] - a["j"] - 1 if b["i"] - a["j"] > 2 else 0       # more than one step between two flights: they wind
    if legs[-1]["j"] < m - 2:
        return "has more than one step between flights"
    # risers: one up to every tread, and one up to the landing or floor each flight reaches
    a0 = math.atan2(legs[0]["u"][1], legs[0]["u"][0])
    p = legs[0]["at"]
    out = []
    for l in legs:
        q = l["at"] - p
        c, s = math.cos(-a0), math.sin(-a0)
        an = math.degrees(math.atan2(l["u"][1], l["u"][0]) - a0)
        out.append({"x": r3(c * q[0] - s * q[1]), "y": r3(s * q[0] + c * q[1]), "a": r3((an + 180) % 360 - 180), "n": l["j"] - l["i"] + 2, "w": r3(l["w"])})
        if l.get("wind"):
            out[-1]["wind"] = l["wind"]
        if l.get("w2"):
            out[-1] |= {"w2": r3(l["w2"]), "sh": r3(l["sh"])}
        if abs(l["T"] - T0) > .03:          # a flight whose treads are deeper or shallower than the first one's
            out[-1]["t"] = r3(l["T"] * 12)
    n = sum(l["n"] + (l.get("wind") or 1) - 1 for l in out)
    for k, (l, b) in enumerate(zip(out, legs)):
        if b["j"] + 1 < m and not l.get("wind"):
            L = S[b["j"] + 1]
            x = _extent(L["p"], b["u"])
            l["deep"] = r3(max(.5, x[1] - float(b["at"] @ b["u"]) - (l["n"] - 1) * b["T"]))
    e = {"p": [r3(x) for x in p], "dir": r3(math.degrees(a0)), "w": r3(legs[0]["w"]), "tread": r3(T0 * 12), "height": r3(n * r)}
    if len(out) == 1 and not out[0].get("w2"):
        e |= {"shape": "straight", "risers": n}
    else:
        e |= {"shape": "legs", "legs": out}
    f = {"z": foot, "r": r, "n": n, "e": e, "area": sum(s["area"] for s in S)}
    # drawn again from these fields, every step must come out where the file has it
    L = bimstair.layout(e, {}, n * r)
    want = [x for l in L["legs"] for q in range(l["n"] - 1) for x in [(l["z"] + (q + 1) * r, bimstair._frame(l)((q + .5) * l["T"], bimstair.edge(l, (q + .5) * l["T"], 0)))]]
    for q in L["land"]:
        for i, w in enumerate(q.get("wind") or []):
            w = G.ccw(w)
            A = G.area(w) or 1e-9
            k = [(a, b, a[0] * b[1] - b[0] * a[1]) for a, b in zip(w, [*w[1:], w[0]])]
            want.append((q["z"] + i * r, (sum((a[0] + b[0]) * x for a, b, x in k) / 6 / A, sum((a[1] + b[1]) * x for a, b, x in k) / 6 / A)))
    c, sn = math.cos(a0), math.sin(a0)
    off = 0.0
    for z, (x, y) in want:
        s0 = min(S, key=lambda q: abs(q["z"] - foot - z))
        d = math.dist(s0["c"], (p[0] + c * x - sn * y, p[1] + sn * x + c * y))
        off = max(off, d)
        if d > .25 or abs(s0["z"] - foot - z) > .15:
            return "has winding steps or steps of different shapes" if any(l.get("wind") for l in out) else "has a shape BidLine would change"
    return {**f, "off": off}


def _spiral(S, C, r, foot):
    """Steps that turn evenly around one center."""
    if len(S) < 5:
        return None
    n = len(S) - (S[-1]["area"] > 1.3 * float(np.median([s["area"] for s in S])))
    c = C[:n]
    M = np.c_[2 * c, np.ones(n)]
    q, *_ = np.linalg.lstsq(M, (c ** 2).sum(axis=1), rcond=None)
    o = q[:2]
    R = np.linalg.norm(c - o, axis=1)
    if R.mean() > 60 or R.std() > .06 * R.mean() + .02:
        return None
    a = np.unwrap(np.arctan2(c[:, 1] - o[1], c[:, 0] - o[0]))
    d = np.diff(a)
    if abs(np.median(d)) < math.radians(3) or (np.abs(d - np.median(d)) > .12 * abs(np.median(d))).any():
        return None
    step = float(np.median(d))
    D = np.concatenate([np.linalg.norm(s["p"] - o, axis=1) for s in S[:n]])
    r3 = lambda x: round(float(x), 4)
    out = float(np.quantile(D, .98))
    inner = float(np.median([np.linalg.norm(s["p"] - o, axis=1).min() for s in S[:n]]))
    if out - inner < 1:
        return None
    e = {"shape": "spiral", "p": [r3(o[0]), r3(o[1])], "rad": r3(inner), "w": r3(out - inner), "step": r3(abs(math.degrees(step))), "risers": n + 1, "height": r3((n + 1) * r), "dir": r3(math.degrees(a[0] - step / 2))}
    if step < 0:
        e["turn"] = "right"
    return {"z": foot, "r": r, "n": n + 1, "e": e, "area": sum(s["area"] for s in S)}


def _chains(t, near=.4):
    """The corners of one bar joined into spots, and the runs between them: [points in order], or None where it branches."""
    v, at = np.unique(np.round(t.reshape(-1, 3), 3), axis=0, return_inverse=True)
    at = at.reshape(-1, 3)
    spot, mid = np.full(len(v), -1), []
    for i in range(len(v)):
        if spot[i] < 0:
            hit = (np.linalg.norm(v - v[i], axis=1) < near) & (spot < 0)
            spot[hit] = len(mid)
            mid.append((v[hit].min(axis=0) + v[hit].max(axis=0)) / 2)
    if len(mid) < 2 or len(mid) > 300:
        return None
    link = {i: set() for i in range(len(mid))}
    for tri in spot[at]:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            if tri[a] != tri[b]:
                link[tri[a]].add(int(tri[b]))
                link[tri[b]].add(int(tri[a]))
    ends = [i for i, l in link.items() if len(l) == 1]
    if len(ends) != 2 or any(len(l) > 2 for l in link.values()):
        return None
    run, last = [ends[0]], None
    while True:
        go = [x for x in link[run[-1]] if x != last]
        if not go:
            break
        last = run[-1]
        run.append(go[0])
    return [mid[i] for i in run]


def fit_rail(t):
    """The runs of a railing's top rail with its height, or the reason it cannot be described."""
    g = _parts(t)
    k = g.max() + 1
    lo, hi = np.full((k, 3), np.inf), np.full((k, 3), -np.inf)
    np.minimum.at(lo, g, t.min(axis=1))
    np.maximum.at(hi, g, t.max(axis=1))
    size = hi - lo
    flat = np.hypot(size[:, 0], size[:, 1])
    long = [i for i in np.argsort(-flat)[:60] if flat[i] > max(1.5, .12 * flat.max())]
    runs = []
    for i in long:
        c = _chains(t[g == i])
        if c is not None:
            runs.append(c)
    one = _line(t)
    if one is not None and (not runs or sum(math.dist(c[0], c[-1]) for c in runs) < .6 * math.dist(one[0], one[-1])):
        runs = [one]                    # all of it stands in one line: its upper edge is the rail
    if not runs:
        return "is curved or has no plain top rail"
    # the top rail: nothing else runs above it at the same place
    seg = lambda c: [(a, b) for a, b in zip(c, c[1:]) if math.dist(a[:2], b[:2]) > .05]
    L = lambda c: sum(math.dist(a, b) for a, b in seg(c))

    def above(c, d):            # how far run d passes over the middle of run c
        if not seg(c):
            return 0
        a, b = max(seg(c), key=lambda s: math.dist(*s))
        m = (a + b) / 2
        for p, q in seg(d):
            u = q[:2] - p[:2]
            s = float((m[:2] - p[:2]) @ u / (u @ u))
            if -.02 <= s <= 1.02 and math.dist(m[:2], p[:2] + u * s) < .5:
                return float(p[2] + (q[2] - p[2]) * s - m[2])
        return 0
    top = [c for i, c in enumerate(runs) if not any(.1 < above(c, d) < 5 for j, d in enumerate(runs) if j != i)]
    top = [c for c in top if L(c) > .3]
    if not top:
        return "is curved or has no plain top rail"
    top.sort(key=L, reverse=True)
    paths = []
    while top:
        path = [np.array(p) for p in top.pop(0)]
        while top:                  # rails that stop at posts or panels are carried on
            best = None
            for i, c in enumerate(top):
                for e in (0, -1):
                    for s in (0, -1):
                        d = math.dist(path[e][:2], c[s][:2])
                        if best is None or d < best[0]:
                            best = (d, i, e, s, abs(path[e][2] - c[s][2]))
            if best[0] > 1.6 or best[4] > 2.5:
                break
            c = top.pop(best[1])
            c = [np.array(p) for p in (c if best[3] == 0 else c[::-1])]
            if abs(above(c, path)) < 5 and _beside(c, path):         # a second bar next to the first
                continue
            path = path + c if best[2] == -1 else c[::-1] + path
        while len(path) > 1 and math.dist(path[0][:2], path[1][:2]) < .12:       # a rail that ends as a post
            path.pop(0)
        while len(path) > 1 and math.dist(path[-1][:2], path[-2][:2]) < .12:
            path.pop()
        path = _simple(path)
        if len(path) > 1 and not any(_beside(path, q["path"]) for q in paths):
            paths.append({"path": path, "length": L(path)})
    if not paths:
        return "is curved or has no plain top rail"
    paths = [q for q in paths if q["length"] > .12 * paths[0]["length"]]
    P = t.reshape(-1, 3)
    for q in paths:                 # how far down it reaches, straight under the rail
        deep = [0.0]
        for a, b in seg(q["path"]):
            u, k = b[:2] - a[:2], math.dist(a[:2], b[:2])
            s = (P[:, :2] - a[:2]) @ u / k ** 2
            off = np.abs((P[:, 0] - a[0]) * u[1] - (P[:, 1] - a[1]) * u[0]) / k
            d = (a[2] + (b[2] - a[2]) * s - P[:, 2])[(s > -.02) & (s < 1.02) & (off < .8)]
            d = d[d < 4.6]
            if len(d):
                deep.append(float(d.max()))
        q["h"] = max(deep)
    return {"paths": paths, "posts": _count(size)}


def _beside(c, path):
    """Whether run c lies along a path that is already there."""
    a, b = max(zip(c, c[1:]), key=lambda s: math.dist(*s))
    m = (a + b) / 2
    for p, q in zip(path, path[1:]):
        u = q[:2] - p[:2]
        k = float(u @ u)
        if k < .01:
            continue
        s = float((m[:2] - p[:2]) @ u / k)
        if -.02 <= s <= 1.02 and math.dist(m[:2], p[:2] + u * s) < .8 and abs(p[2] + (q[2] - p[2]) * s - m[2]) < 2:
            return True
    return False


def _line(t):
    """The upper edge of a railing that stands in one line, or None."""
    p = np.unique(np.round(t.reshape(-1, 3), 2), axis=0)
    c = p[:, :2].mean(axis=0)
    u = np.linalg.eigh(np.cov((p[:, :2] - c).T))[1][:, -1]
    if np.ptp((p[:, :2] - c) @ np.array([-u[1], u[0]])) > .6:
        return None
    s = (p[:, :2] - c) @ u
    q = sorted({(round(float(a), 2), round(float(b), 2)) for a, b in zip(s, p[:, 2])})
    up = []
    for x in q:                     # upper hull
        while len(up) > 1 and (up[-1][0] - up[-2][0]) * (x[1] - up[-2][1]) - (up[-1][1] - up[-2][1]) * (x[0] - up[-2][0]) >= 0:
            up.pop()
        up.append(x)
    out = [np.array([*(c + u * a), b]) for a, b in up]
    return out if up[-1][0] - up[0][0] > 1.5 else None


def _simple(p, tol=.03):
    """Points in a line taken out, and very short pieces."""
    q = [p[0]]
    for x in p[1:]:
        if math.dist(x, q[-1]) > .12:
            q.append(x)
    i = 1
    while i < len(q) - 1:
        a, b, c = q[i - 1], q[i], q[i + 1]
        d = (c - a) / (np.linalg.norm(c - a) or 1)
        if np.linalg.norm((b - a) - d * ((b - a) @ d)) < tol:
            q.pop(i)
        else:
            i += 1
    return q


def _count(size):
    """How many upright bars it has."""
    return int(((size[:, 2] > 1.2) & (np.maximum(size[:, 0], size[:, 1]) < .45)).sum())
