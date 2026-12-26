"""Stair plans and section: each stair of a building with more floors, enlarged on every floor it serves, and cut from the lowest floor to
the highest. All of it is read from the stairs, floors, walls and rails of the model."""
import copy
import math

import numpy as np

import bimgeom as G
import bimstair

PAD = 4.5             # feet shown around the stair
NOTES = ["Steps, landings and openings are at the model's own sizes. The stair maker measures the finished floors before making anything.",
         "Dimensions on the plans are to the edges of the flights, without rails, strings or finishes.",
         "Beams, hangers and connections at the floors and landings are designed by the engineer. The depth under the steps is only drawn, not sized.",
         "Fire ratings of the walls and doors around the stair, smoke control and signs are not decided here."]


def stacks(B):
    """The stairs that stand over each other, lowest first: [[(id, r)]]."""
    import drawstair
    out = []
    for i, r in sorted(drawstair.stairs(B), key=lambda q: q[1]["z"][0]):
        b = _box(r)
        for s in out:
            c = _box(s[-1][1])
            if min(b[2], c[2]) - max(b[0], c[0]) > 2 and min(b[3], c[3]) - max(b[1], c[1]) > 2:
                s.append((i, r))
                break
        else:
            out.append([(i, r)])
    return out


def shown(B, house=False):
    """The stacks that get a sheet. A house with one straight stair has its section on the wall section sheet already."""
    return [s for s in stacks(B) if not house or any(r["q"]["flights"] > 1 for _, r in s)][:3]


def _box(r):
    q = r["plan"]["poly"]
    return min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)


def frame(B, i, r):
    """(layout, its own feet to building feet)."""
    e = B.E[i]
    L = bimstair.layout(e, B.T[r["type"]], r["q"]["height"])
    a = math.radians(float(e.get("dir") or 0))
    c, s = math.cos(a), math.sin(a)
    return L, lambda p: (e["p"][0] + c * p[0] - s * p[1], e["p"][1] + s * p[0] + c * p[1])


def headroom(B, i, r):
    """(least feet over the steps, where in the building, the height it is measured from, "floor", "stair" or "beam": what is over it) under the
    floors, the flights and the beams above, or None where nothing stands over the stair."""
    L, W = frame(B, i, r)
    if L["shape"] == "spiral":
        return None
    z = r["z"][0]
    pts = [(*W((x, y)), z + h) for x, y, h in bimstair.steps(L)]
    slabs = [(f["z"][0], f["plan"]["poly"], f["plan"].get("holes") or []) for f in B.R.values() if f["kind"] == "floor" and f["z"][0] > z + 3]
    low = None
    for x, y, h in pts:
        for under, poly, holes in slabs:
            if (low is None or under - h < low[0]) and G.inside((x, y), poly) and not any(G.inside((x, y), q) for q in holes):
                low = (under - h, (x, y), h, "floor")
    for j, f in B.R.items():                                          # a stair wound around itself counts too, from 4 ft over its own steps
        if f["kind"] in ("stair", "beam") and f["z"][1] > z + 3 and len(f["tri"]):
            q = _over(pts, f["tri"], 4 if j == i else .5)
            if q and (low is None or q[0] < low[0]):
                low = (*q, f["kind"])
    return low


def _over(pts, tri, least):
    """The point with the least height up to a triangle straight over it: (feet, (x, y), height of the point), or None."""
    T, P = np.asarray(tri, float), np.asarray(pts, float)
    a, u, v = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    d = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    keep = (abs(d) > 1e-6) & (T[..., 2].max(1) > P[:, 2].min() + least)
    a, u, v, d = a[keep], u[keep], v[keep], d[keep]
    if not len(d):
        return None
    x, y = P[:, None, 0] - a[None, :, 0], P[:, None, 1] - a[None, :, 1]
    s, t = (x * v[:, 1] - y * v[:, 0]) / d, (u[:, 0] * y - u[:, 1] * x) / d
    up = a[:, 2] + s * u[:, 2] + t * v[:, 2] - P[:, None, 2]
    up = np.where((s >= -1e-6) & (t >= -1e-6) & (s + t <= 1 + 1e-6) & (up > least), up, np.inf)
    n = int(up.min(1).argmin())
    h = float(up[n].min())
    return (h, (float(P[n, 0]), float(P[n, 1])), float(P[n, 2])) if h < 1e6 else None


def walk(r):
    """Feet walked on a stair: along the slope of its flights, and level across its landings."""
    q, a = r["q"], (r.get("plan") or {}).get("arrow") or []
    flat = sum(math.dist(x, y) for x, y in zip(a, a[1:])) - q["run"] if q["flights"] > 1 else 0
    return math.hypot(q["run"], q["height"]) + max(0, flat)


def _cut(poly, bx):
    for j, s, v in ((0, 1, bx[0]), (0, -1, -bx[2]), (1, 1, bx[1]), (1, -1, -bx[3])):
        poly = G.clip([tuple(p) for p in poly], lambda p: s * p[j] - v)
        if len(poly) < 3:
            return []
    return [list(p) for p in poly]


def _near(B, l, bx):
    """The model with only what stands within a box, walls cut at its edge."""
    import drawsheets as D
    B2 = copy.copy(B)
    B2.R = {}
    decks = {i for i, r in D.outside(B, l) if r["kind"] == "floor"}
    inside = lambda p: bx[0] - .01 <= p[0] <= bx[2] + .01 and bx[1] - .01 <= p[1] <= bx[3] + .01
    for i, r in B.R.items():
        q = r.get("plan") or {}
        if (r["kind"] in ("wall", "column") or i in decks) and q.get("poly"):
            c = _cut(q["poly"], bx)
            if c:
                B2.R[i] = {**r, "plan": {**q, "poly": c}}
        elif r["kind"] == "window" and q.get("c"):
            (cx, cy), (ux, uy), w = q["c"], q["u"], q["w"]
            t = [-w / 2 + w * j / 40 for j in range(41)]
            t = [v for v in t if inside((cx + ux * v, cy + uy * v))]
            if len(t) > 4:                                            # what the plan's edge leaves of it
                m = (t[0] + t[-1]) / 2
                B2.R[i] = {**r, "plan": {**q, "c": [cx + ux * m, cy + uy * m], "w": t[-1] - t[0]}}
        elif r["kind"] == "door" and q and inside(q["c"]) or r["kind"] == "stair" and all(inside(p) for p in q["poly"]) or r["kind"] == "railing" and q.get("path") and all(inside(p) for p in q["path"]) or r["kind"] == "floor":
            B2.R[i] = r
    return B2


def _levels(B, stack):
    """The floors a stack serves: [level], lowest first."""
    zs = {round(z, 1) for _, r in stack for z in (r["z"][0], r["z"][0] + r["q"]["height"])}
    return [l for l in B.floors if any(abs(l["elev"] - z) < .7 for z in zs)]


def _plan(sh, B, stack, l, cell, n, scale, first, cut=None):
    import drawsheets as D
    k = sh.k
    bs = [_box(r) for _, r in stack]
    st = (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))
    bx = (st[0] - PAD, st[1] - PAD, st[2] + PAD, st[3] + PAD)
    s, label = scale
    X = D.View(sh, s, (cell[0] + cell[2]) / 2 - (bx[0] + bx[2]) / 2 * s * 72, (cell[1] + cell[3]) / 2 - 16 * k + (bx[1] + bx[3]) / 2 * s * 72)
    D.shell(sh, X, _near(B, l, bx), l, items=False)
    for i, r in stack:
        L, W = frame(B, i, r)
        if first and r is stack[0][1] and L["legs"]:
            for j, g in enumerate(L["legs"]):                         # the flights, along their outer sides
                f, m = bimstair._frame(g), -L["k"] * g["w"] / 2
                a, b = W(f(0, m)), W(f(g["run"], m))
                if g["n"] > 1:
                    D.dim(sh, X, a, b, -L["k"] * 1.5, f"{g['n'] - 1} treads at {g['T'] * 12:.3g} in = {D.feet(g['run'], sh.S['spaced'])}")
                if j == 0 or L["shape"] == "U":
                    e = 0 if j == 0 else g["run"]
                    D.dim(sh, X, W(f(e, -g["w"] / 2)), W(f(e, g["w"] / 2)), 1.3 if j == 0 else -1.3)
            for q in L["land"][:1]:
                x0, x1, y0, y1 = q["box"]
                f = bimstair._frame(L["legs"][0])
                D.dim(sh, X, W(f(x0, y0 if L["k"] > 0 else y1)), W(f(x1, y0 if L["k"] > 0 else y1)), -L["k"] * 1.5)
    if cut:                                                           # where the section is cut, through the middle of the first flight
        L, W = frame(B, *stack[0])
        a = L["legs"][0]["y"]
        look = 1 if L["k"] > 0 else -1                                # it looks to the side the stair turns to
        o, e, v = W((0, a)), W((1, a)), W((0, a + look))
        u, w = (e[0] - o[0], e[1] - o[1]), (v[0] - o[0], v[1] - o[1])
        b = [(p[0] - o[0]) * u[0] + (p[1] - o[1]) * u[1] for p in stack[0][1]["plan"]["poly"]]
        for t, s_ in ((min(b) - 2.9, 1), (max(b) + 2.9, -1)):
            c = X((o[0] + u[0] * t, o[1] + u[1] * t))
            D.cutmark(sh, c, str(cut), sh.no, (w[0], -w[1]), k * .8)
            sh.line((c[0] + s_ * u[0] * 11 * k, c[1] - s_ * u[1] * 11 * k), (c[0] + s_ * u[0] * 24 * k, c[1] - s_ * u[1] * 24 * k), "heavy")
    if not first:                                                     # the opening in this floor
        seen = 0
        for r in B.R.values():
            if r["kind"] == "floor" and abs(r["z"][1] - l["elev"]) < .7:
                for h in r["plan"].get("holes") or []:
                    b = (min(p[0] for p in h), min(p[1] for p in h), max(p[0] for p in h), max(p[1] for p in h))
                    if b[0] >= bx[0] and b[1] >= bx[1] and b[2] <= bx[2] and b[3] <= bx[3]:
                        D.dim(sh, X, (b[0], b[1]), (b[2], b[1]), -1.5)
                        D.dim(sh, X, (b[0], b[1]), (b[0], b[3]), 1.5)
                    seen += min(b[2], st[2]) - max(b[0], st[0]) > 1 and min(b[3], st[3]) - max(b[1], st[1]) > 1
        over = ((st[0] + st[2]) / 2, (st[1] + st[3]) / 2)             # a stair out in the open needs none
        if not seen and any(r["kind"] == "floor" and abs(r["z"][1] - l["elev"]) < .7 and G.inside(over, r["plan"]["poly"]) for r in B.R.values()):
            sh.para(X((bx[0], 0))[0], (cell[1] + cell[3]) / 2, "This floor has no opening over the stair. Use Open the floor above in the modeler.", cell[2] - cell[0] - 60 * k, sh.S["note"], True)
    sh.view_title(X((bx[0], 0))[0], cell[3] - 14 * k, n, l["name"], label)


def _spans(poly, o, u):
    """Where a line crosses an outline: [(from, to)] in feet along it."""
    side = lambda p: -(p[0] - o[0]) * u[1] + (p[1] - o[1]) * u[0]
    at = lambda p: (p[0] - o[0]) * u[0] + (p[1] - o[1]) * u[1]
    out = []
    for a, b in zip(poly, list(poly[1:]) + [poly[0]]):
        da, db = side(a), side(b)
        if (da > 0) != (db > 0):
            t = da / (da - db)
            out.append(at(a) + (at(b) - at(a)) * t)
    out.sort()
    return list(zip(out[::2], out[1::2]))


def _less(spans, cuts):
    for a, b in cuts:
        spans = [q for s, e in spans for q in ((s, min(e, a)), (max(s, b), e)) if q[1] - q[0] > .02]
    return spans


def _section(sh, B, stack, cell, n):
    import drawsheets as D
    k = sh.k
    i0, r0 = stack[0]
    L0, W0 = frame(B, i0, r0)
    o, tip = W0((0, L0["legs"][0]["y"])), W0((1, L0["legs"][0]["y"]))
    u = (tip[0] - o[0], tip[1] - o[1])
    along = lambda p: (p[0] - o[0]) * u[0] + (p[1] - o[1]) * u[1]
    off = lambda p: abs(-(p[0] - o[0]) * u[1] + (p[1] - o[1]) * u[0])
    pts = [along(p) for _, r in stack for p in r["plan"]["poly"]]
    s0, s1 = min(pts) - PAD, max(pts) + PAD
    z0, z1 = stack[0][1]["z"][0], max(r["z"][0] + r["q"]["height"] for _, r in stack)
    bot, top = z0 - 1.2, z1 + 7.5
    s, label = D.fit(s1 - s0 + 7, top - bot, cell[2] - cell[0], cell[3] - cell[1] - 64 * k, .5)
    X = D.View(sh, s, (cell[0] + cell[2]) / 2 - ((s0 + s1) / 2 - 1.5) * s * 72, (cell[1] + cell[3] - 50 * k) / 2 + (bot + top) / 2 * s * 72)
    rect = lambda a, b, c, d, **kw: sh.path([X((a, c)), X((b, c)), X((b, d)), X((a, d))], kw.pop("w", "medium"), close=True, **kw)
    far, near = [], []
    for i, r in stack:
        L, W = frame(B, i, r)
        on = [B.T[q["type"]]["h"] for j, q in B.R.items() if q["kind"] == "railing" and B.E[j].get("stair") == i]
        for j, g in enumerate(L["legs"]):
            f = bimstair._frame(g)
            a, b = W(f(0, 0)), W(f(1, 0))
            c = along(b) - along(a)
            (near if abs(c) > .9 and off(a) < 1 else far).append((L, W, r["z"][0], j, g, f, c, max(on, default=None)))
    def flight(q, cut):
        L, W, z, j, g, f, c, rail = q
        a, m, T = along(W(f(0, 0))), g["n"], g["T"]
        zb = z + g["z"]
        if abs(c) < .9:                                               # seen end on: risers one over another
            v = sorted(along(W(f(0, w))) for w in (-g["w"] / 2, g["w"] / 2))
            for x in range(m):
                rect(v[0], v[1], zb + x * L["r"], zb + (x + 1) * L["r"], w="thin", fill=D.WHITE)
            return
        c = 1 if c > 0 else -1
        step = []
        for x in range(m):
            step += [(a + c * x * T, zb + x * L["r"]), (a + c * x * T, zb + (x + 1) * L["r"])]
        end = a + c * g["run"]
        under = [(end, zb + m * L["r"] - 1.2), (a + c * min(1.25 * T, g["run"]), zb)] if j == 0 else [(end, zb + m * L["r"] - 1.2), (a, zb - .75)]
        sh.path([X(p) for p in step + (under if m > 1 else [(end, zb)])], "heavy" if cut else "medium", D.BLACK if cut else D.MID, fill=(.8, .8, .8) if cut else (.95, .95, .95), close=True)
        if rail and m > 1:
            sh.line(X((a, zb + L["r"] + rail)), X((end, zb + m * L["r"] + rail)), "heavy" if cut else "medium", D.BLACK if cut else D.MID)
            for x in range(m):
                sh.line(X((a + c * x * T, zb + (x + 1) * L["r"])), X((a + c * x * T, zb + (x + 1) * L["r"] + rail)), "thin", D.MID)
    for q in far:                                                     # the floors beyond the cut, where these flights arrive
        W, g, f = q[1], q[4], q[5]
        if abs(q[6]) > .9:
            o2 = W(f(0, 0))
            d = along(o2)
            for fl in B.R.values():
                if fl["kind"] == "floor" and z0 + 1 < fl["z"][1] < z1 + 1:
                    for a, b in _less(_spans(fl["plan"]["poly"], o2, u), [v for h in fl["plan"].get("holes") or [] for v in _spans(h, o2, u)]):
                        a, b = max(a + d, s0), min(b + d, s1)
                        if b - a > .05:
                            rect(a, b, fl["z"][0], fl["z"][1], fill=(.95, .95, .95))
        flight(q, False)
    for i, r in stack:                                                # landings
        L, W = frame(B, i, r)
        for q in L["land"]:
            v = [along(W(p)) for p in q["poly"]]
            up = r["z"][0] + q["z"]
            if q.get("wind"):
                rect(min(v), max(v), up - .5, up + (len(q["wind"]) - 1) * L["r"], w="thin", fill=(.95, .95, .95))
            rect(min(v), max(v), up - .5, up, fill=D.PALE)
    for q in near:
        flight(q, True)
    for f in B.R.values():                                            # floors and walls where the line cuts them
        if f["kind"] == "floor" and f["z"][1] > bot and f["z"][0] < top:
            cuts = [v for h in f["plan"].get("holes") or [] for v in _spans(h, o, u)]
            for a, b in _less(_spans(f["plan"]["poly"], o, u), cuts):
                a, b = max(a, s0), min(b, s1)
                if b - a > .05:
                    rect(a, b, max(f["z"][0], bot), f["z"][1], w="heavy", fill=D.PALE if "oncrete" in B.T[f["type"]]["name"] else (.72, .72, .72))
        if f["kind"] == "wall" and f["z"][1] > bot and f["z"][0] < top:
            for a, b in _spans(f["plan"]["poly"], o, u):
                if a > s0 - .01 and b < s1 + .01 and b - a < 2.5:
                    c, d = max(f["z"][0], bot), min(f["z"][1], top)
                    rect(a, b, c, d, w="medium", fill=(.45, .45, .45))
                    mid = (o[0] + u[0] * (a + b) / 2, o[1] + u[1] * (a + b) / 2)
                    for h in B.R.values():
                        if h["kind"] in ("door", "window") and math.dist(h["plan"]["c"], mid) < h["plan"]["w"] / 2 and h["z"][0] < d and h["z"][1] > c:
                            rect(a, b, max(c, h["z"][0]), min(d, h["z"][1]), w="medium", fill=D.WHITE)
    x = s1 + 1.2
    for i, r in stack:                                                # heights: floor to floor, and to each landing
        L, W = frame(B, i, r)
        z, one = r["z"][0], len(L["legs"]) < 2
        legs = [(z + g["z"], g["n"] + (g.get("wind") or 1) - 1) for g in L["legs"]]
        for (a, m), b in zip(legs, [q[0] for q in legs[1:]] + [z + r["q"]["height"]]):
            ft = D.feet(b - a, sh.S["spaced"])
            t = f"{m} risers at {L['r'] * 12:.2f} in = {ft}"
            if sh.len(t, sh.S["dim"]) > (b - a) * X.p - 8 * k:
                t = f"{m} R = {ft}"
            D.dim(sh, X, (x, a), (x, b), 1e-6, t)
        if not one:
            D.dim(sh, X, (x + 2.6, z), (x + 2.6, z + r["q"]["height"]), 1e-6)
    for i, r in stack:
        h = headroom(B, i, r)
        if h and 1 < h[0] < 14:
            v = along(h[1])
            D.dim(sh, X, (v, h[2]), (v, h[2] + h[0]), 1e-6, f"{h[0] * 12:.0f} in clear")
    for l in B.floors:
        if bot < l["elev"] < top:
            D.flag(sh, X((s0, 0))[0] - 26 * k, X((0, l["elev"]))[1], l["name"], l["elev"] - B.base, True)
    sh.view_title(X((s0, 0))[0], cell[3] - 14 * k, n, "Section up the stair", label)


def sheet(sh, B, S, info, stack):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 300 * k
    ls = _levels(B, stack)
    pick = ls if len(ls) <= 4 else [ls[0], ls[1], ls[-1]]             # the floors between look like the second
    bs = [_box(r) for _, r in stack]
    w, h = max(b[2] for b in bs) - min(b[0] for b in bs) + 2 * PAD, max(b[3] for b in bs) - min(b[1] for b in bs) + 2 * PAD
    pw = (x1 - nw - x0) * .56
    best = None
    for cols in (1, 2):                                               # plans in one column or two, whichever is larger
        rows = math.ceil(len(pick) / cols)
        f = D.fit(w + 1, h + 1, pw / cols - 10 * k, (y1 - y0) / rows - 52 * k, .5)
        if best is None or f[0] > best[0][0]:
            best = f, cols, rows
    f, cols, rows = best
    for n, l in enumerate(pick):
        c, r = n % cols, n // cols
        _plan(sh, B, stack, l, (x0 + pw / cols * c, y0 + (y1 - y0) / rows * r, x0 + pw / cols * (c + 1), y0 + (y1 - y0) / rows * (r + 1)), n + 1, f, n == 0, len(pick) + 1 if n == 0 else None)
    _section(sh, B, stack, (x0 + pw + 10 * k, y0, x1 - nw - 10 * k, y1), len(pick) + 1)
    nx = x1 - nw + 10 * k
    data = []
    for i, r in stack:
        q, h = r["q"], headroom(B, i, r)
        lev = next((l["name"] for l in B.floors if abs(l["elev"] - r["z"][0]) < .7), "")
        data.append([lev, f"{q['risers']:.0f} at {q['riser_in']:.2f} in", f"{q['tread_in']:.3g} in", D.feet(q["width"], S["spaced"]), "open" if h is None else f"{h[0] * 12:.0f} in" if h[0] >= 1 else "closed"])
    y, _ = D.table(sh, nx, y0, nw - 10 * k, "This stair", ["Up from", "Risers", "Treads", "Width", "Head"], data, [1.3, 1.9, 1, 1, .9], y1, S["small"])
    over = sorted({h[3] for h in (headroom(B, i, r) for i, r in stack) if h})
    over = ": the " + " and the ".join({"floor": "floor above", "stair": "flight above", "beam": "beam above"}[v] for v in over) if over else ""
    more = [f"{len(ls)} floors: the plans of the floors between are like {ls[1]['name']}."] if len(ls) > 4 else []
    sh.notes(nx, y + 16 * k, nw - 10 * k, "Stair plan notes", [f"Head is the least height from the line of the steps to what stands over them{over}. \"Open\" means nothing does.", *more, *NOTES], bottom=y1)
