"""The ground a building stands on, and the earth moved for what is built on it.

The ground is a custom shape of form "ground": an outline ("poly") with a height at each corner ("edge", feet above the
shape's level plus "z") and any number of spot heights inside ("spots": [x, y, height]). The surface is flat triangles between
those points. A shape whose type is a pad ("pad": true: a building pad, paving, a walk, a lawn) is cut into that ground or
filled up to it: the soil above the pad's underside is cut, the room below it is fill. Both are measured on a grid of points,
so they are good to about a percent, which is finer than a few spot heights know the ground."""
import math

import bimgeom as G
import bimretain

CY = 1 / 27
FLOOR = 3.0             # how far below its lowest point the ground is drawn as a solid, ft
MOST = 400              # spot heights in one ground


def _t(tid, name, color, *cost, **more):
    return {"id": tid, "kind": "shape", "name": name, "color": color, "cost": [list(c) for c in cost], "meets": "whole", **more}


EARTH = (("EXC-BULK", "cut", round(CY, 6)), ("FILL-ONSITE", "fill", round(CY, 6)), ("GRADE-FINE", "plan", 1))
# starter types: BidLine's own make-ups on starter prices
TYPES = [
    _t("Z-GROUND", "Existing ground", "#A9B58C", ground=True),
    _t("Z-PAD", "Building pad, cut and filled to subgrade", "#C9B98F", *EARTH, pad=True, deep=round(1 / 3, 4)),
    _t("Z-PAVE", "Asphalt paving on stone base", "#6F7378", *EARTH, ("PAVE-HMA", "plan", 1), pad=True, deep=round(10 / 12, 4), lies=True),
    _t("Z-WALK", "Concrete walk", "#C4C6C2", *EARTH, ("CONC-WALK", "plan", 1), pad=True, deep=round(8 / 12, 4), lies=True),
    _t("Z-LAWN", "Lawn, topsoil and seed", "#8FB573", *EARTH[:2], ("TOPSOIL-SEED", "plan", 1), pad=True, deep=round(1 / 3, 4), lies=True, rest=True),
]


def _w(tid, name, color, thick, what, *cost):
    return {"id": tid, "kind": "wall", "name": name, "color": color, "cost": [list(c) for c in cost], "layers": [{"name": what, "t": thick}], "thick": thick, "retain": True, "use": "both"}


# walls that hold back earth: they close no room and carry no roof
TYPES += [
    _w("W-RET-SRW", "Segmental retaining wall, with geogrid and drainage", "#A79F92", 12, "Segmental units", ("SRW-WALL", "area", 1), ("SRW-CAP", "length", 1), ("SRW-PAD", "length", 1)),
    _w("W-RET-CMU", "Block retaining wall, reinforced, on a 4 ft x 12 in footing", "#A9AAA5", 12, "Reinforced concrete block, grouted", ("WALL-CMU-CANT", "area", 1), ("CONC-FTG", "length", round(4 * CY, 6))),
    _w("W-RET-BOULDER", "Boulder retaining wall", "#8C8A84", 30, "Boulders", ("WALL-BOULDER", "area", 1)),
    _w("W-RET-TIMBER", "Timber retaining wall, with deadmen", "#9A7B55", 8, "Timbers", ("WALL-TIMBER", "area", 1)),
    _w("W-RET-GABION", "Gabion retaining wall, 3 ft baskets", "#9B9E9C", 36, "Stone-filled baskets", ("GABION", "volume", round(CY, 6))),
]
COURSE = 2 / 3          # retaining walls are built in courses of 8 in
STEP = 8.0              # longest piece of wall between two steps in its top or foot, ft


def clean(e, o, _f, _pt, _poly, error):
    """Reads a ground's own fields from e into o."""
    o["form"] = "ground"
    P = [list(p) for p in _poly(e.get("poly"), "The ground")]
    edge = list(e.get("edge") or []) if isinstance(e.get("edge"), list) else []
    edge = [_f(edge[i] if i < len(edge) and edge[i] not in (None, "") else 0, "A corner's height", -500, 500) for i in range(len(P))]
    keep = [i for i, p in enumerate(P) if math.dist(p, P[i - 1]) > 1e-6 or len(P) < 2]      # the same corners G.clean keeps, with their heights
    P, edge = [P[i] for i in keep], [edge[i] for i in keep]
    if len(P) < 3 or abs(G.area(P)) < 1 or not G.simple(P):
        raise error("The ground's outline crosses itself or has no area.")
    if G.area(P) < 0:
        P, edge = P[::-1], edge[::-1]
    o["poly"], o["edge"] = P, edge
    spots = []
    for s in (e.get("spots") or [])[:MOST] if isinstance(e.get("spots"), list) else ():
        if not isinstance(s, (list, tuple)) or len(s) != 3:
            raise error("A spot height needs a place and a height.")
        p = _pt(s[:2], "A spot height")
        if G.inside(p, P) and all(math.dist(p, q) > .05 for q in [*P, *(x[:2] for x in spots)]):
            spots.append([p[0], p[1], _f(s[2], "A spot height", -500, 500)])
    if spots:
        o["spots"] = spots
    o.pop("h", None)


def _circle(a, b, c, p):
    """Whether p is inside the circle through a, b, c (counter-clockwise)."""
    ax, ay, bx, by, cx, cy = a[0] - p[0], a[1] - p[1], b[0] - p[0], b[1] - p[1], c[0] - p[0], c[1] - p[1]
    return (ax * ax + ay * ay) * (bx * cy - cx * by) - (bx * bx + by * by) * (ax * cy - cx * ay) + (cx * cx + cy * cy) * (ax * by - bx * ay) > 1e-9


def _mesh(P, spots):
    """Triangles (three point numbers each, counter-clockwise) over the outline P and the points inside it. Points are numbered
    outline first. Thin triangles are swapped for fatter ones where that stays inside the outline."""
    pts = [tuple(p) for p in P] + [tuple(s[:2]) for s in spots]
    num = {p: i for i, p in enumerate(pts[:len(P)])}
    tris = [[num[tuple(q)] for q in t] for t in G.triangles(P)]
    tris = [t if G.cross(pts[t[0]], pts[t[1]], pts[t[2]]) > 0 else t[::-1] for t in tris]
    for k in range(len(P), len(pts)):
        p = pts[k]
        for i, t in enumerate(tris):
            a, b, c = (pts[j] for j in t)
            d = (G.cross(a, b, p), G.cross(b, c, p), G.cross(c, a, p))
            if min(d) > -1e-9:
                new = [[t[j], t[(j + 1) % 3], k] for j in range(3) if d[j] > 1e-7]      # a point on a side makes two, not three
                if len(new) == 2:                                                   # and splits the triangle across that side too
                    j = next(j for j in range(3) if d[j] <= 1e-7)
                    u, v = t[j], t[(j + 1) % 3]
                    for n, o in enumerate(tris):
                        if n != i and u in o and v in o:
                            w = next(x for x in o if x not in (u, v))
                            tris[n] = [w, u, k] if G.cross(pts[w], pts[u], pts[k]) > 0 else [u, w, k]
                            new.append([w, k, v] if G.cross(pts[w], pts[k], pts[v]) > 0 else [k, w, v])
                            break
                tris[i:i + 1] = new
                break
    for _ in range(40):                         # swap the shared side of two triangles when the far corner lies in the other's circle
        moved = False
        side = {}
        for i, t in enumerate(tris):
            for j in range(3):
                side.setdefault(frozenset((t[j], t[(j + 1) % 3])), []).append(i)
        done = set()
        for s, two in side.items():
            if len(two) != 2 or two[0] in done or two[1] in done:
                continue
            u, v = tuple(s)
            a = next(x for x in tris[two[0]] if x not in s)
            b = next(x for x in tris[two[1]] if x not in s)
            t0 = tris[two[0]]
            if not _circle(*(pts[x] for x in t0), pts[b]):
                continue
            if G.cross(pts[a], pts[u], pts[b]) * G.cross(pts[a], pts[v], pts[b]) >= -1e-9:      # the four corners are not convex
                continue
            n1, n2 = [a, u, b], [a, b, v]
            tris[two[0]] = n1 if G.cross(*(pts[x] for x in n1)) > 0 else n1[::-1]
            tris[two[1]] = n2 if G.cross(*(pts[x] for x in n2)) > 0 else n2[::-1]
            done |= set(two)
            moved = True
        if not moved:
            break
    return pts, [t for t in tris if abs(G.cross(*(pts[x] for x in t))) > 1e-9]


def surface(e, z):
    """The ground as triangles of (x, y, height), with z the height of its zero."""
    pts, tris = _mesh(e["poly"], e.get("spots") or [])
    hs = [z + h for h in e["edge"]] + [z + s[2] for s in e.get("spots") or []]
    return [tuple((pts[i][0], pts[i][1], hs[i]) for i in t) for t in tris]


def height(tris, x, y):
    """The ground's height at a place, or None off the ground."""
    for a, b, c in tris:
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12:
            continue
        u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
        v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
        if u >= -1e-7 and v >= -1e-7 and u + v <= 1 + 1e-7:
            return u * a[2] + v * b[2] + (1 - u - v) * c[2]
    return None


def contours(tris, step):
    """Lines of equal height: {height: [((x, y), (x, y)), ...]}."""
    out = {}
    lo, hi = min(p[2] for t in tris for p in t), max(p[2] for t in tris for p in t)
    k = math.floor(lo / step) + 1
    while k * step < hi - 1e-9:
        h = k * step
        for t in tris:
            cut = []
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                if (a[2] >= h) != (b[2] >= h):      # a corner right at this height counts as above it, so lines never break there
                    f = (h - a[2]) / (b[2] - a[2])
                    cut.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
            if len(cut) == 2:
                out.setdefault(round(h, 4), []).append(tuple(cut))
        k += 1
    return out


def step_for(tris):
    span = max(p[2] for t in tris for p in t) - min(p[2] for t in tris for p in t)
    return next((s for s in (.5, 1, 2, 5, 10, 20, 50) if span / s <= 12), 100)


def solve(e, z):
    """The ground as a solid to draw, with what it measures: (mesh, edge lines, quantities, plan, [low, high], notes)."""
    tris = surface(e, z)
    low = min(p[2] for t in tris for p in t) - FLOOR
    m, ed = [], []
    for a, b, c in tris:
        m += [*a, *b, *c, a[0], a[1], low, c[0], c[1], low, b[0], b[1], low]
    P = e["poly"]
    hs = [z + h for h in e["edge"]]
    for i in range(len(P)):
        j = (i + 1) % len(P)
        a, b = (*P[i], hs[i]), (*P[j], hs[j])
        m += G.quad((a[0], a[1], low), (b[0], b[1], low), b, a)
        ed += [*a, *b, a[0], a[1], low, b[0], b[1], low, *a, a[0], a[1], low]
    top = sum(_area3(a, b, c) for a, b, c in tris)
    plan = abs(G.area(P))
    step = step_for(tris)
    lines = [[list(a), list(b)] for segs in contours(tris, step).values() for a, b in segs]
    q = {"count": 1, "plan": plan, "top": top, "perimeter": G.perimeter(P), "height": max(p[2] for t in tris for p in t) - min(p[2] for t in tris for p in t), "spots": len(e.get("spots") or []) + len(P)}
    return m, ed, q, {"poly": [list(p) for p in P], "holes": [], "lines": lines, "ground": True, "step": step,
                      "spots": [[p[0], p[1], round(h - z, 4)] for p, h in zip(P, hs)] + [list(s) for s in e.get("spots") or []]}, [low, max(p[2] for t in tris for p in t)], []


def _area3(a, b, c):
    u, v = (b[0] - a[0], b[1] - a[1], b[2] - a[2]), (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    return .5 * math.sqrt((u[1] * v[2] - u[2] * v[1]) ** 2 + (u[2] * v[0] - u[0] * v[2]) ** 2 + (u[0] * v[1] - u[1] * v[0]) ** 2)


def earthwork(grounds, poly, holes, bottom):
    """Cut and fill in cubic feet for a level underside at `bottom` over an outline, and the part of the outline that lies on a
    ground: (cut, fill, share). grounds is a list of surfaces from surface()."""
    x0, y0, x1, y1 = min(p[0] for p in poly), min(p[1] for p in poly), max(p[0] for p in poly), max(p[1] for p in poly)
    n = max(8, min(70, math.ceil(max(x1 - x0, y1 - y0) / 1.5)))
    dx, dy = (x1 - x0) / n, (y1 - y0) / n
    near = [[t for t in g if max(p[0] for p in t) >= x0 and min(p[0] for p in t) <= x1 and max(p[1] for p in t) >= y0 and min(p[1] for p in t) <= y1] for g in grounds]
    cut = fill = on = every = 0
    for i in range(n):
        for j in range(n):
            p = (x0 + dx * (i + .5), y0 + dy * (j + .5))
            if not G.inside(p, poly) or any(G.inside(p, h) for h in holes):
                continue
            every += 1
            h = next((v for v in (height(g, *p) for g in near) if v is not None), None)
            if h is None:
                continue
            on += 1
            cut += max(0.0, h - bottom)
            fill += max(0.0, bottom - h)
    if not every:
        return 0.0, 0.0, 0.0
    cell = (abs(G.area(poly)) - sum(abs(G.area(h)) for h in holes)) / every      # so that the cells add up to the true area
    return cut * cell, fill * cell, on / every


def _minus(pieces, cut):
    """Convex pieces less one convex counter-clockwise shape, as convex pieces."""
    if not cut:
        return pieces
    x0, y0, x1, y1 = min(p[0] for p in cut), min(p[1] for p in cut), max(p[0] for p in cut), max(p[1] for p in cut)
    out = []
    for q in pieces:
        if max(p[0] for p in q) <= x0 or min(p[0] for p in q) >= x1 or max(p[1] for p in q) <= y0 or min(p[1] for p in q) >= y1:
            out.append(q)
            continue
        for i in range(len(cut)):
            a, b = cut[i - 1], cut[i]
            side = lambda p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
            off = G.clip(q, lambda p: -side(p))
            if len(off) > 2 and abs(G.area(off)) > 1e-5:
                out.append(off)
            q = G.clip(q, side)
            if len(q) < 3 or abs(G.area(q)) < 1e-5:
                break
    return out


def _both(q, cut):
    """The part of a convex piece inside a convex counter-clockwise shape."""
    for i in range(len(cut)):
        a, b = cut[i - 1], cut[i]
        q = G.clip(q, lambda p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]))
        if len(q) < 3:
            return []
    return q if abs(G.area(q)) > 1e-5 else []


def _tris(poly, holes=()):
    return [G.ccw([tuple(p[:2]) for p in t]) for t in G.triangles([tuple(p) for p in poly], [[tuple(p) for p in h] for h in holes or []])]


def lay(e, grounds, flats, over):
    """Paving, a walk or lawn that lies on the ground as it slopes, as thick as its height. flats: [(triangles, top)] of the level
    pads: where it crosses one it lies on that. over: triangles of what it stops at. Returns the mesh, its edges, the quantities
    that change, [foot, top] and the share of it that has ground under it, or None with no ground at all."""
    t, pieces = e["h"], _tris(e["poly"], e.get("holes"))
    for c in over:
        pieces = _minus(pieces, c)
    whole = sum(abs(G.area(q)) for q in pieces)
    set_, high, dug = [], [], 0.0                    # pieces with a height at every corner
    for tris, top in flats:
        for c in tris:
            for q in pieces:
                x = _both(q, c)
                if x:
                    set_.append([(p[0], p[1], top) for p in x])
            pieces = _minus(pieces, c)
    for g in grounds:
        for tri in g:
            c = G.ccw([p[:2] for p in tri])
            x0, y0, x1, y1 = min(p[0] for p in c), min(p[1] for p in c), max(p[0] for p in c), max(p[1] for p in c)
            d = (tri[1][1] - tri[2][1]) * (tri[0][0] - tri[2][0]) + (tri[2][0] - tri[1][0]) * (tri[0][1] - tri[2][1])
            if abs(d) < 1e-9:
                continue
            hit = False
            for q in pieces:
                if max(p[0] for p in q) <= x0 or min(p[0] for p in q) >= x1 or max(p[1] for p in q) <= y0 or min(p[1] for p in q) >= y1:
                    continue
                x = _both(q, c)
                if x:
                    hit = True
                    set_.append([(p[0], p[1], height([tri], *p) or _plane(tri, d, *p)) for p in x])
                    dug += abs(G.area(x)) * t
            if hit and len(grounds) > 1:
                pieces = _minus(pieces, c)
    if not set_:
        return None
    m, on = [], 0.0
    for q in set_:
        on += abs(G.area([p[:2] for p in q]))
        for i in range(1, len(q) - 1):
            a, b, c = q[0], q[i], q[i + 1]
            m += [*a[:2], a[2] + .04, *b[:2], b[2] + .04, *c[:2], c[2] + .04]
            m += [*c[:2], c[2] - t, *b[:2], b[2] - t, *a[:2], a[2] - t]
        high += [p[2] for p in q]
    ed = []
    for ring in (e["poly"], *(e.get("holes") or [])):
        for i in range(len(ring)):
            a, b = ring[i - 1], ring[i]
            n = max(1, math.ceil(math.dist(a, b) / 4))
            P = [(a[0] + (b[0] - a[0]) * j / n, a[1] + (b[1] - a[1]) * j / n) for j in range(n + 1)]
            hs = [next((top for tris, top in flats if any(G.inside(p, c) for c in tris)), None) for p in P]
            hs = [h if h is not None else next((v for g in grounds for v in [height(g, *p)] if v is not None), None) for h, p in zip(hs, P)]
            for p, q, h, k in zip(P, P[1:], hs, hs[1:]):
                if h is not None and k is not None:
                    ed += [*p, h + .04, *q, k + .04]
                    m += G.quad((*p, h - t), (*q, k - t), (*q, k + .04), (*p, h + .04))
    q = {"plan": whole, "volume": on * t, "cut": dug, "fill": 0.0}
    return m, ed, q, [min(high) - t, max(high)], on / whole if whole else 1.0


def _plane(tri, d, x, y):
    """The height of a triangle's plane at a place, for a corner that rounding puts a hair outside it."""
    a, b, c = tri
    u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
    v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
    return u * a[2] + v * b[2] + (1 - u - v) * c[2]


def settle(els, res, T, levels, note):
    """Gives every pad its cut and fill against the ground under it, and says where they do not balance."""
    grounds = [surface(e, levels[e["level"]]["elev"] + float(e.get("z") or 0)) for e in els if e["kind"] == "shape" and e.get("form") == "ground" and e["id"] in res and res[e["id"]].get("ph") != "demo"]
    loose = []
    for e in els:
        if e["kind"] == "railing" and e.get("holds") and e["id"] in res and grounds:
            res[e["id"]]["plan"]["yard"] = True             # on a retaining wall: on the site plan, not on the floor plans
    pads = [e for e in els if e["kind"] == "shape" and T[e["type"]].get("pad") and e["id"] in res and res[e["id"]].get("plan", {}).get("poly")]
    cut = fill = 0.0
    for e in pads:
        r = res[e["id"]]
        if r.get("ph") in ("old", "demo"):
            continue
        if grounds and e.get("lies"):
            live = [x for x in els if x["id"] in res and x["id"] != e["id"] and res[x["id"]].get("ph") != "demo" and res[x["id"]].get("plan", {}).get("poly")]
            flats = [(_tris(x["poly"], x.get("holes")), res[x["id"]]["z"][1]) for x in live if x["kind"] == "shape" and T[x["type"]].get("pad") and not x.get("lies")]
            over = [] if not T[e["type"]].get("rest") else [c for x in live if x["kind"] == "shape" and T[x["type"]].get("pad") and T[x["type"]].get("deep") and x.get("lies") and not T[x["type"]].get("rest") or x["kind"] == "floor" and levels[x["level"]]["elev"] <= levels[e["level"]]["elev"] + .1 for c in _tris(res[x["id"]]["plan"]["poly"])]
            got = lay(e, grounds, flats, over)
            if got:
                m, ed, q, zz, share = got
                r["_parts"], r["_edges"], r["z"] = [{**p, "m": m} for p in r["_parts"][:1]], ed, [round(v, 4) for v in zz]
                r["q"].update({k: round(v, 4) for k, v in q.items()})
                r["plan"]["lies"] = True
                cut += q["cut"]
            else:
                r["q"]["cut"] = r["q"]["fill"] = share = 0.0
            if share < .98:
                note(e, f"{T[e['type']]['name']} reaches past the ground: {1 - share:.0%} of it has none under it.")
            continue
        if not grounds:
            r["q"]["cut"] = r["q"]["fill"] = 0.0
            loose.append(e)
            continue
        c, f, share = earthwork(grounds, r["plan"]["poly"], r["plan"].get("holes") or [], r["z"][0])
        r["q"]["cut"], r["q"]["fill"] = round(c, 3), round(f, 3)
        cut, fill = cut + c, fill + f
        if share < .98:
            note(e, f"{T[e['type']]['name']} reaches past the ground, so cut and fill are counted for {share:.0%} of it.")
    if loose:                                   # one line for all of them
        names = list(dict.fromkeys(T[e["type"]]["name"] for e in loose))
        note(loose[0], f"{' and '.join(names) if len(names) < 3 else f'{len(loose)} pieces of paving, walks and pads'} {'has' if len(loose) == 1 else 'have'} no ground under {'it' if len(loose) == 1 else 'them'}, so no cut or fill is counted. Draw the ground with the Ground and site tool.")
    if pads and grounds and abs(cut - fill) > max(270.0, .15 * max(cut, fill)):
        e = next(x for x in els if x["kind"] == "shape" and x.get("form") == "ground")
        more, less, n = ("cut", "fill", cut - fill) if cut > fill else ("fill", "cut", fill - cut)
        note(e, f"The pads have {n / 27:,.0f} CY more {more} than {less}. " + ("Hauling the extra soil away is not priced." if cut > fill else "The fill is priced as soil from the site, so price bringing in the rest."))


def retain(els, sol, T, levels, pad, typ, over=2.0, rail=None):
    """Walls round a pad where the ground stands more than `over` feet above it (they hold the bank) or below it (they hold the
    pad): [wall objects], in pieces that step with the ground, each buried a tenth of its height and 8 in at least, in whole
    courses. Sides where a wall of the building already stands are left out. Second answer: {"length", "face", "high" (the most
    earth one piece holds), "bank", "below", "off" (feet of side past the ground), "built" (feet of side where a framed or other light
    wall of the building has the bank against it), "against" (how high), "way" (feet left open where paving or a walk comes in)}. rail: a railing type to put on the pieces that hold more than 30 in."""
    e = next(x for x in els if x["id"] == pad)
    r = sol["els"][pad]
    z0, top = levels[e["level"]]["elev"], r["z"][1]
    grounds = [surface(x, levels[x["level"]]["elev"] + float(x.get("z") or 0)) for x in els if x["kind"] == "shape" and x.get("form") == "ground" and x["id"] in sol["els"] and sol["els"][x["id"]].get("ph") != "demo"]
    at = lambda p: next((h for g in grounds for h in [height(g, *p)] if h is not None), None)
    own = [(x["a"], x["b"], T[x["type"]]["thick"] / 24, "oncrete" in T[x["type"]]["name"]) for x in els if x["kind"] == "wall" and not T[x["type"]].get("retain") and x["id"] in sol["els"] and sol["els"][x["id"]].get("ph") != "demo" and sol["els"][x["id"]]["z"][0] < top + 1]
    ways = [x["poly"] for x in els if x["kind"] == "shape" and x.get("lies") and not T[x["type"]].get("rest") and x["id"] in sol["els"] and sol["els"][x["id"]].get("ph") != "demo"]
    t = T[typ]["thick"] / 12
    ring = G.ccw([tuple(p) for p in r["plan"]["poly"]])
    line = G.offset(ring, -t / 2)
    out, tall_ = [], []
    sums = {"length": 0.0, "face": 0.0, "high": 0.0, "bank": 0.0, "below": 0.0, "off": 0.0, "built": 0.0, "against": 0.0, "way": 0.0}
    for i in range(len(ring)):
        a, b, p, q = ring[i], ring[(i + 1) % len(ring)], line[i], line[(i + 1) % len(ring)]
        n = max(1, math.ceil(math.dist(a, b) / STEP - 1e-6))
        for k in range(n):
            on = [(a[0] + (b[0] - a[0]) * (k + j / 8) / n, a[1] + (b[1] - a[1]) * (k + j / 8) / n) for j in range(9)]
            hs = [at(x) for x in on]
            L = math.dist(p, q) / n
            by = [next((c for u, v, w, c in own if _seg(x, u, v) < w + 1), None) for x in on[1:-1]]
            if None not in by:                    # a wall of the building stands here: only earth against a light wall is worth a word
                if None not in hs and not all(by) and max(hs) - top >= over:
                    sums["built"] += L
                    sums["against"] = max(sums["against"], max(hs) - top)
                continue
            if None in hs:
                sums["off"] += L
                continue
            bank, below = max(hs) - top, top - min(hs)
            if max(bank, below) < over:
                continue
            if any(G.inside(on[4], w) for w in ways):          # a drive or a walk comes in here
                sums["way"] += L
                continue
            held = max(bank, below)
            foot = (top if bank >= below else min(hs)) - max(COURSE, held / 10)
            tall = math.ceil(((max(hs) if bank >= below else top) - foot) / COURSE - 1e-6) * COURSE
            c, d = ([round(p[j] + (q[j] - p[j]) * m / n, 3) for j in (0, 1)] for m in (k, k + 1))
            out.append({"kind": "wall", "type": typ, "level": e["level"], "a": c, "b": d, "base": round(foot - z0, 3), "height": round(tall, 3), "holds": pad, "hold": {"low": round((top if bank >= below else min(hs)) - foot, 3)}})
            tall_.append(held)
            sums["length"] += L
            sums["face"] += L * tall
            sums["high"] = max(sums["high"], held)
            sums["bank" if bank >= below else "below"] += L
    rails, sums["railing"] = bimretain.railing(out, tall_, rail, e["level"], pad)
    out += rails
    return out, {k: round(v, 2) for k, v in sums.items()}


def _ht(v):
    """A height in feet as it is printed: 2.5 ft, -1 ft."""
    return f"{v:.1f}".rstrip("0").rstrip(".") + " ft"


def lot(sol, T):
    """Whether paving, walks and lawn reach so far past the building that they need a sheet of their own, ground drawn or not."""
    lies, walls = [], []
    for r in sol["els"].values():
        pl = r.get("plan") or {}
        if r.get("ph") != "demo" and pl.get("poly"):
            if r["kind"] == "shape" and T[r["type"]].get("pad"):
                lies += pl["poly"]
            elif r["kind"] == "wall" and not T[r["type"]].get("retain"):
                walls += pl["poly"]
    if not lies or not walls:
        return False
    a, b = [[f(p[j] for p in P) for f in (min, max) for j in (0, 1)] for P in (lies, walls)]
    return max(b[0] - a[0], b[1] - a[1], a[2] - b[2], a[3] - b[3]) > 20


def on_site(sol, T):
    """Ids of the ground and of what is cut into it: they go on the site plan, not on the floor plans."""
    ground = any(T[r["type"]].get("ground") for r in sol["els"].values() if r["kind"] == "shape" and r.get("ph") != "demo") or lot(sol, T)
    return {i for i, r in sol["els"].items() if r["kind"] in ("item", "railing") and ground and T[r["type"]].get("site") and r.get("ph") != "demo" and r.get("plan") or r["kind"] == "railing" and (r.get("plan") or {}).get("yard") and r.get("ph") != "demo" or r["kind"] == "wall" and ground and T[r["type"]].get("retain") and r.get("ph") != "demo" and r.get("plan", {}).get("poly") or r["kind"] == "shape" and (T[r["type"]].get("ground") or T[r["type"]].get("pad")) and r.get("ph") != "demo" and r.get("plan")}


def clear_spot(poly, others):
    """A place inside an outline for its number: its middle, or for one with other outlines on it the open place farthest from them."""
    mid = (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))
    if G.inside(mid, poly) and not any(G.inside(mid, o) for o in others):
        return mid
    x0, y0, x1, y1 = min(p[0] for p in poly), min(p[1] for p in poly), max(p[0] for p in poly), max(p[1] for p in poly)
    best, far = mid, -1.0
    for i in range(1, 24):
        for j in range(1, 24):
            c = (x0 + (x1 - x0) * i / 24, y0 + (y1 - y0) * j / 24)
            if G.inside(c, poly) and not any(G.inside(c, o) for o in others):
                d = min(_seg(c, o[k - 1], o[k]) for o in (poly, *others) for k in range(len(o)))
                if d > far + .01:
                    best, far = c, d
    return best


def site_page(B, doc, size, no, project, m, sol, T, ids):
    """The site plan: the ground with its lines of equal height and spot heights, the pads, paving and lawn on it with their
    cut and fill, and the building's outline."""
    E = {e["id"]: e for e in m["els"]}
    levels = {l["id"]: l for l in m["levels"]}
    R = [(i, sol["els"][i]) for i in ids]
    grounds = [(i, r) for i, r in R if T[r["type"]].get("ground")]
    held = [r for _, r in R if r["kind"] == "wall"]
    rails = [r for _, r in R if r["kind"] == "railing" and not T[r["type"]].get("site")]
    import bimlot                             # it builds on this module
    stands = [r for _, r in R if r["kind"] in ("item", "railing") and T[r["type"]].get("site")]
    pads = sorted(((i, r) for i, r in R if r["kind"] == "shape" and not T[r["type"]].get("ground")), key=lambda x: not T[x[1]["type"]].get("rest"))      # lawn first, under the others
    low = min((l["elev"] for l in m["levels"]), default=0)
    walls = [r for r in sol["els"].values() if r["kind"] == "wall" and not T[r["type"]].get("retain") and r.get("ph") != "demo" and r.get("plan", {}).get("poly") and r["z"][0] < low + 4 < r["z"][1] + 4]
    pts = [p for _, r in R for p in r["plan"].get("poly") or r["plan"]["path"]] + [p for r in walls for p in r["plan"]["poly"]]
    x0, y0, x1, y1 = min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)
    W, H = B.SIZES.get(size, B.SIZES["tabloid"])
    k = W / 1224
    p, label, X = B._fit((x0 - 8, y0 - 8, x1 + 8, y1 + 8), (44 * k, 44 * k, W - 250 * k, H - 104 * k), B.LOTS)
    pg, area, k = B._sheet(doc, size, "Site plan", no, 0, project, label)
    sh = pg.new_shape()
    words = []
    inner = [s["poly"] for s in sol.get("shells") or [] if levels[s["level"]]["elev"] < low + 4]
    busy = inner + [r["plan"]["poly"] for _, r in pads if not T[r["type"]].get("rest")]
    for i, r in grounds:
        e, pl = E[i], r["plan"]
        z = levels[e["level"]]["elev"] + float(e.get("z") or 0)
        for h, segs in sorted(contours(surface(e, z), pl["step"]).items()):
            for a, b in segs:
                sh.draw_line(X(a), X(b))
            sh.finish(color=B.SOFT, width=.45 * k)
            a, b = max(segs, key=lambda s: math.dist(*s))
            if math.dist(a, b) * p > 30 * k:
                at = [(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f) for f in (.5, .3, .7, .15, .85, .06, .94)]
                words.append((X(next((c for c in at if not any(G.inside((c[0] + d, c[1]), o) for o in busy for d in (-2, 0, 2))), at[0])), _ht(h - z), 6 * k, B.SOFT, "helv"))
        q = [X(a) for a in pl["poly"]]
        sh.draw_polyline(q + q[:1])
        sh.finish(color=B.INK, width=.9 * k, dashes=f"[{9 * k} {3 * k} {2 * k} {3 * k}] 0")
        for s in pl["spots"]:
            c = X(s)
            sh.draw_line((c[0] - 3 * k, c[1]), (c[0] + 3 * k, c[1]))
            sh.draw_line((c[0], c[1] - 3 * k), (c[0], c[1] + 3 * k))
            sh.finish(color=B.INK, width=.7 * k)
            words.append(((c[0] + 14 * k * (-1 if c[0] > (area[0] + area[2]) / 2 else 1), c[1] - 5 * k), _ht(s[2]), 6.5 * k, B.INK, "helv"))
    for n, (i, r) in enumerate(pads, 1):
        t = T[r["type"]]
        rgb = tuple(int(t["color"][j:j + 2], 16) / 255 for j in (1, 3, 5))
        for ring in (r["plan"]["poly"], *(r["plan"].get("holes") or [])):
            q = [X(a) for a in ring]
            sh.draw_polyline(q + q[:1])
            sh.finish(color=B.INK, fill=rgb if ring is r["plan"]["poly"] else (1, 1, 1), fill_opacity=.3, width=.7 * k)
    for ring in inner:                          # the building itself, clear of what lies under it
        q = [X(a) for a in ring]
        sh.draw_polyline(q + q[:1])
        sh.finish(color=None, fill=(1, 1, 1))
    for r in walls:
        q = [X(a) for a in r["plan"]["poly"]]
        sh.draw_polyline(q + q[:1])
        sh.finish(color=B.INK, fill=(.3, .33, .36), width=.3 * k)
    for r in sol["els"].values():               # a canopy over the drive
        if r["kind"] == "roof" and r["type"].startswith("R-CANOPY") and r.get("ph") != "demo":
            q = [X(a) for a in r["plan"]["poly"]]
            sh.draw_polyline(q + q[:1])
            sh.finish(color=B.INK, width=.7 * k, dashes=f"[{6 * k} {3 * k}] 0")
    for r in stands:                            # stalls, trees, fences and the like
        pl, col = r["plan"], tuple(int(T[r["type"]]["color"][j:j + 2], 16) / 255 for j in (1, 3, 5))
        if r["kind"] == "railing":
            sh.draw_polyline([X(a) for a in pl["path"]])
            sh.finish(color=B.INK, width=1.1 * k, dashes=f"[{7 * k} {2 * k}] 0", closePath=False)
            if T[r["type"]].get("site"):
                for a, b in bimlot.ticks(pl["path"], 5 * k / p):
                    sh.draw_line(X(a), X(b))
                sh.finish(color=B.INK, width=.7 * k)
            continue
        q = [X(a) for a in pl["poly"]]
        if T[r["type"]].get("draw") == "stall":
            for a, b in pl["mark"]:
                sh.draw_line(X(a), X(b))
            sh.finish(color=B.INK, width=.5 * k)
            continue
        if pl.get("sym"):                       # a fuel pump, a tank
            for full, ring in pl["sym"]:
                sh.draw_polyline([X(a) for a in ring])
                sh.finish(color=B.INK, fill=col if full else None, fill_opacity=.55 if full else 1, width=.5 * k, closePath=False)
            continue
        sh.draw_polyline(q + q[:1])
        sh.finish(color=B.INK, fill=col, fill_opacity=.55, width=.5 * k)
    for r in held:
        q = [X(a) for a in r["plan"]["poly"]]
        rgb = tuple(int(T[r["type"]]["color"][j:j + 2], 16) / 255 for j in (1, 3, 5))
        sh.draw_polyline(q + q[:1])
        sh.finish(color=B.INK, fill=rgb, width=.8 * k)
    sh.commit()
    for at, t, fs, color, font in words:
        w = len(t) * fs * .26
        pg.draw_rect((at[0] - w, at[1] - fs * .6, at[0] + w, at[1] + fs * .6), color=None, fill=(1, 1, 1), fill_opacity=.8)
        B._text_mid(pg, at, t, fs, color, font=font)
    x, y = W - 232 * k, 70 * k
    pg.insert_text((x, y), "On the ground", fontsize=10 * k, fontname="hebo", color=B.INK)
    cut = fill = 0
    for n, (i, r) in enumerate(pads, 1):
        c = X(clear_spot(r["plan"]["poly"], [x["plan"]["poly"] for j, x in pads if j != i and T[r["type"]].get("rest")] + inner))
        pg.draw_circle(c, 7 * k, color=B.INK, fill=(1, 1, 1), width=.7 * k)
        B._text_mid(pg, c, str(n), 7 * k, font="hebo")
        y += 26 * k
        q = r["q"]
        cut, fill = cut + q.get("cut", 0), fill + q.get("fill", 0)
        pg.insert_text((x, y), f"{n}  {T[r['type']]['name']}"[:44], fontsize=7.5 * k, fontname="hebo", color=B.INK)
        pg.insert_text((x + 9 * k, y + 10 * k), f"{q['plan']:,.0f} SF" + (f", cut {q.get('cut', 0) / 27:,.0f} CY, fill {q.get('fill', 0) / 27:,.0f} CY" if grounds else ""), fontsize=7.5 * k, fontname="helv", color=B.SOFT)
        if len(pads) > 22 and n == 22:
            break
    for ty in dict.fromkeys(r["type"] for r in held):           # retaining walls, by type
        rs = [r for r in held if r["type"] == ty]
        y += 26 * k
        pg.insert_text((x, y), T[ty]["name"].split(",")[0][:44], fontsize=7.5 * k, fontname="hebo", color=B.INK)
        pg.insert_text((x + 9 * k, y + 10 * k), f"{sum(r['q']['length'] for r in rs):,.0f} ft, {sum(r['q']['area'] for r in rs):,.0f} SF of face, {_ht(min(r['z'][1] - r['z'][0] for r in rs))} to {_ht(max(r['z'][1] - r['z'][0] for r in rs))} tall", fontsize=7.5 * k, fontname="helv", color=B.SOFT)
    if stands and y < H - 260 * k:
        y += 30 * k
        pg.insert_text((x, y), "Standing on the lot", fontsize=8.5 * k, fontname="hebo", color=B.INK)
        tally = {}
        for r in sorted(stands, key=lambda r: list(T).index(r["type"])):
            a, b = tally.get(r["type"], (0, 0))
            tally[r["type"]] = (a + r["q"].get("count", 1), b + r["q"].get("length", 0))
        room = max(1, int((H - 170 * k - y) / (12 * k)))
        for j, (ty, (n, ft)) in enumerate(tally.items()):
            if j == room - 1 and len(tally) > room:
                pg.insert_text((x, y + 13 * k), f"and {len(tally) - j} more kinds", fontsize=7.5 * k, fontname="helv", color=B.SOFT)
                y += 12 * k
                break
            y += 12 * k
            pg.insert_text((x, y), f"{f'{ft:,.0f} ft' if ft else f'{n:,.0f}'}  {T[ty]['name'].split(',')[0]}"[:52], fontsize=7.5 * k, fontname="helv", color=B.SOFT)
    if rails:
        y += 26 * k
        pg.insert_text((x, y), "Railing on the walls", fontsize=7.5 * k, fontname="hebo", color=B.INK)
        pg.insert_text((x + 9 * k, y + 10 * k), f"{sum(r['q'].get('length', 0) for r in rails):,.0f} ft, {T[rails[0]['type']]['name']}"[:60], fontsize=7.5 * k, fontname="helv", color=B.SOFT)
    y += 30 * k
    for t in ["No ground is drawn, so cut and", "fill are not counted."] if not grounds else ([f"Cut {cut / 27:,.0f} CY, fill {fill / 27:,.0f} CY in all."] if pads else []) + ["Heights are in feet from the zero of", "the ground. Cut and fill run from the", "ground as drawn to the underside", "of each numbered piece."]:
        pg.insert_text((x, y), t, fontsize=7.5 * k, fontname="helv", color=B.SOFT)
        y += 10 * k
    B._bar(pg, area, p, k)


# ---------------------------------------------------------------- from an opened model
CORNERS, SPOTS = 60, 240        # most corners and spot heights taken from an opened model's terrain


def _seg(p, a, b):
    """How far p is from the piece of line a to b."""
    d = (b[0] - a[0], b[1] - a[1])
    L2 = d[0] ** 2 + d[1] ** 2
    f = 0 if L2 < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / L2))
    return math.dist(p, (a[0] + d[0] * f, a[1] + d[1] * f))


def _thin(ring, most):
    """A closed outline with its least telling corners dropped until no more than `most` are left."""
    r = [tuple(p) for p in ring]
    tol = .05
    while True:
        keep = [r[0]]
        for i in range(1, len(r)):
            a, b, c = keep[-1], r[i], r[(i + 1) % len(r)]
            L = math.dist(a, c)
            off = abs(G.cross(a, c, b)) / L if L > 1e-9 else math.dist(a, b)
            if off > tol:
                keep.append(b)
        if len(keep) >= 3 and (len(keep) <= most or tol > 50) and G.simple(keep):
            return keep
        if len(keep) >= 3 and len(keep) < len(r):
            r = keep
        tol *= 1.6
        if tol > 400:
            return None


def _tops(t, flat=.35):
    """The triangles of a body that face up. flat: how nearly level they must be, 1 for level."""
    import numpy as np
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    L = np.linalg.norm(n, axis=1)
    return t[(L > 1e-9) & (n[:, 2] > flat * np.maximum(L, 1e-12))]


def _hull(pts):
    """The convex outline around points, counter-clockwise."""
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts
    def half(seq):
        out = []
        for p in seq:
            while len(out) > 1 and G.cross(out[-2], out[-1], p) <= 1e-9:
                out.pop()
            out.append(p)
        return out[:-1]
    return half(pts) + half(pts[::-1])


def slope(t):
    """(lowest, highest) point of the top of an opened model's body, or None when it has no top."""
    up = _tops(t)
    return (float(up[:, :, 2].min()), float(up[:, :, 2].max())) if len(up) else None


def fit_ground(t):
    """An opened model's terrain as BidLine's ground: {"poly", "edge", "spots"} with heights in the building's feet, or a few
    words on why not. t: its triangles (n, 3, 3). The outline is the convex one around the terrain, so parts cut out of it for
    a building or paving are bridged from the heights around them, which is the ground as it lay before."""
    import numpy as np
    up = _tops(t, .8)                           # banks graded down to a building or a road are not the ground as it lay
    if len(up) < 1:
        return "has no top to measure"
    V = np.unique(np.round(up.reshape(-1, 3), 2), axis=0)
    box = [float(V[:, 0].min()), float(V[:, 1].min()), float(V[:, 0].max()), float(V[:, 1].max())]
    if box[2] - box[0] < 5 or box[3] - box[1] < 5:
        return "is too small to be ground"
    high = {}
    for x, y, z in V.tolist():                  # at the top of a bank, not its foot
        high[(x, y)] = max(z, high.get((x, y), -1e9))
    ring = _thin(_hull(list(high)), CORNERS)
    if not ring or abs(G.area(ring)) < 25:
        return "has no clear outline"
    edge = [high[min(high, key=lambda q: (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2)] for p in ring]
    cell = max(2.0, math.sqrt((box[2] - box[0]) * (box[3] - box[1]) / SPOTS))
    seen = {}
    for (x, y), z in high.items():              # one height in each square of a grid: the one nearest its middle
        k = (int((x - box[0]) // cell), int((y - box[1]) // cell))
        c = (box[0] + (k[0] + .5) * cell, box[1] + (k[1] + .5) * cell)
        d = (x - c[0]) ** 2 + (y - c[1]) ** 2
        if k not in seen or d < seen[k][0]:
            seen[k] = (d, x, y, z)
    spots = [[x, y, z] for _, x, y, z in sorted(seen.values(), key=lambda s: (s[1], s[2]))
             if G.inside((x, y), ring) and min(_seg((x, y), ring[i - 1], ring[i]) for i in range(len(ring))) > cell / 4]
    inner = [(x, y, z) for (x, y), z in high.items() if G.inside((x, y), ring) and min(_seg((x, y), ring[i - 1], ring[i]) for i in range(len(ring))) > 1]
    mid = up.mean(axis=1)                       # the middle of each larger face too: its height is not in doubt where the ground steps
    big = np.linalg.norm(np.cross(up[:, 1] - up[:, 0], up[:, 2] - up[:, 0]), axis=1) > 8
    inner += [(x, y, z) for x, y, z in np.round(mid[big], 2).tolist() if G.inside((x, y), ring) and min(_seg((x, y), ring[i - 1], ring[i]) for i in range(len(ring))) > 1]
    for _ in range(16):                         # then more where the surface is still off, worst first
        if len(spots) >= SPOTS or not inner:
            break
        tris = surface({"poly": ring, "edge": edge, "spots": spots}, 0)
        off = sorted(((abs((height(tris, x, y) or z) - z), x, y, z) for x, y, z in inner[::max(1, len(inner) // 1500)]), reverse=True)
        if off[0][0] < .25:
            break
        add = []
        for d, x, y, z in off:
            if d < .25 or len(add) >= 16:
                break
            if all(math.dist((x, y), q[:2]) > cell / 2 for q in add) and all(math.dist((x, y), q[:2]) > 1 for q in spots):
                add.append([x, y, z])
        if not add:
            break
        spots += add
    return {"poly": [list(p) for p in ring], "edge": edge, "spots": spots[:MOST]}


def follows(t, tris):
    """Whether the top of an opened model's slab runs with the ground: nine tenths of it within a foot, and nearer to the ground than
    to one level height. Both by the middles of its triangles."""
    up = _tops(t)
    near = all_ = off = 0.0
    rows = []
    for a, b, c in up:
        size = abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]))
        h = height(tris, float(a[0] + b[0] + c[0]) / 3, float(a[1] + b[1] + c[1]) / 3)
        all_ += size
        z = float(a[2] + b[2] + c[2]) / 3
        rows.append((size, z))
        if h is not None:
            near += size * (abs(h - z) < 1)
            off += size * abs(h - z)
    if all_ <= 0 or near < .9 * all_:
        return False
    mean = sum(s * z for s, z in rows) / all_
    return off < sum(s * abs(z - mean) for s, z in rows)


def fit_slab(t, rings):
    """An opened model's pad, paving or walk as an outline with its top: {"poly", "holes", "top", "low"}, or a few words on why
    not. rings: the function that finds the outlines around flat triangles (bimadopt._rings)."""
    up = _tops(t)
    if len(up) < 1:
        return "has no top to measure"
    parts = rings(up[:, :, :2]) if len(up) <= 12000 else None
    if not parts:
        return "has an outline BidLine cannot follow"
    if len(parts) > 1 and sorted(G.area(p[0]) for p in parts)[-2] > .2 * max(G.area(p[0]) for p in parts):
        return "is in several separate pieces"
    ring, holes = max(parts, key=lambda p: G.area(p[0]))
    ring = _thin(ring, CORNERS)
    holes = [h for h in (_thin(h, 30) for h in holes if abs(G.area(h)) > 4) if h]
    if not ring:
        return "has an outline BidLine cannot follow"
    return {"poly": [list(p) for p in ring], "holes": [[list(p) for p in h] for h in holes], "top": float(up[:, :, 2].max()), "low": float(up[:, :, 2].min()), "mean": float(up[:, :, 2].mean())}
