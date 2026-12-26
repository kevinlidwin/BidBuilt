"""Shapes a person makes in place in the building modeler, for what no other tool draws: an odd pier, a curb, a molding, a ramp,
a reception desk, a pit, a planter.

A shape is made one of three ways ("form"):
  pull   an outline ("poly", with "holes") that stands "h" high. Its sides can lean in by "taper" feet from foot to top, or its
         top can fall by "fall" feet toward "dir" degrees.
  sweep  a section ("prof", points [across, up] in feet, across to the right of the way the path runs) carried along a level
         "path", with mitered corners. "loop" joins the end to the start.
  turn   a section ("prof", points [distance from the center, up]) turned around the point "p" through "deg" degrees from "dir".
"z" is the height of the shape's foot, or of the section's zero line, above its level. Everything is measured off the shape
itself: volume, length along the path, and its faces sorted into top, underside and sides, which is what forms, finish and paint
are bought by. What a shape shares with the walls, floors and shapes it runs into is settled in bimjoin.py."""
import math

import bimgeom as G

FORMS = {"pull": "Pull up an outline", "sweep": "Run along a path", "turn": "Turn around a center"}
FLAT = .5               # a face within 60 degrees of level is a top or an underside; steeper ones are sides
CY = 1 / 27
BARS = 100 / 27         # pounds of reinforcing for each cubic foot: 100 a cubic yard, BidLine's assumption


def _t(tid, name, color, *cost, meets=None):
    return {"id": tid, "kind": "shape", "name": name, "color": color, "cost": [list(c) for c in cost], **({"meets": meets} if meets else {})}


# starter types: BidLine's own make-ups on starter prices
TYPES = [
    _t("Z-CONC", "Concrete shape on the ground", "#B4B8B7", ("CONC-PLACE", "volume", round(CY, 6)), ("FORM-SFCA", "side", 1), ("REBAR", "volume", round(BARS, 4)), ("CONC-FINISH", "top", 1)),
    _t("Z-CONC-UP", "Concrete shape, raised", "#A9AEAD", ("CONC-PLACE", "volume", round(CY, 6)), ("FORM-SFCA", "side", 1), ("FORM-SFCA", "under", 1), ("REBAR", "volume", round(BARS, 4)), ("CONC-FINISH", "top", 1)),
    _t("Z-CONC-PLAIN", "Lean concrete fill", "#C6C8C2", ("CONC-LEAN", "volume", round(CY, 6))),
    _t("Z-STONE", "Shape faced with stone veneer", "#A39B8B", ("STONE-VEN", "side", 1), ("STONE-VEN", "top", 1)),
    _t("Z-CAST", "Cast stone band or cap", "#CFC8B8", ("CAST-STONE", "length", 1), meets="whole"),
    _t("Z-STEEL", "Steel plate or built-up steel", "#7E5A4B", ("STL-MISC", "volume", 490), ("PNT-STEEL", "surface", 1)),
    _t("Z-GWB", "Gypsum board bulkhead, painted", "#E4E2DB", ("CLG-GWB", "side", 1), ("CLG-GWB", "under", 1), ("PNT-CLG", "side", 1), ("PNT-CLG", "under", 1)),
    _t("Z-CROWN", "Wood molding, painted", "#E9E0CF", ("WD-CROWN", "length", 1), ("PNT-TRIM", "length", 1), meets="whole"),
    _t("Z-DESK", "Desk or counter, plastic laminate", "#C29B6C", ("CW-PLAM", "length", 1), ("CW-CTOP", "length", 1), meets="whole"),
    _t("Z-EIFS", "Exterior foam shape, EIFS", "#D9CDB4", ("EIFS", "side", 1), ("EIFS", "top", 1), ("EIFS", "under", 1), meets="whole"),
    _t("Z-FILL", "Granular fill", "#B9A77F", ("FILL-SELECT", "volume", round(CY, 6)), meets="yield"),
    _t("Z-DIG", "Excavation, soil hauled away", "#8B6B4A", ("EXC-STRUC", "volume", round(CY, 6)), ("EXPORT", "volume", round(1.25 * CY, 6)), meets="dig"),
    _t("Z-BLANK", "Shape with no price yet", "#9FB4C4"),
]


def clean(e, o, _f, _pt, _poly, error):
    """Reads a shape's own fields from e into o."""
    f = o["form"] = e.get("form") if e.get("form") in FORMS else "pull"
    if f == "pull":
        o["poly"] = [list(p) for p in G.clean(_poly(e.get("poly"), "A shape"))]
        if len(o["poly"]) < 3 or abs(G.area(o["poly"])) < .005 or not G.simple(o["poly"]):
            raise error("A shape's outline crosses itself or has no area.")
        if G.area(o["poly"]) < 0:
            o["poly"] = o["poly"][::-1]
        o["holes"] = [_poly(h, "An opening") for h in (e.get("holes") or [])[:50]]
        o["h"] = _f(e.get("h") or 1, "A shape's height", .02, 500)
        if e.get("taper"):
            o["taper"] = _f(e["taper"], "How far the sides lean in", -100, 100)
        elif e.get("fall"):
            o["fall"] = _f(e["fall"], "How far the top falls", 0, 500)
            if o["fall"] > o["h"] + 1e-6:
                raise error("The top of a shape can fall by its height at most.")
            if e.get("ramp"):                   # drawn with the ramp tool: the wheelchair access list looks at its slope and width
                o["ramp"] = True
        return
    o.pop("h", None)
    P = [[_f(p[0], "A section", -200, 200), _f(p[1], "A section", -200, 200)] for p in _poly(e.get("prof"), "A shape's section")]
    P = [list(p) for p in G.clean(P)]
    if len(P) < 3 or len(P) > 120 or abs(G.area(P)) < 1e-5 or not G.simple(P):
        raise error("A shape's section crosses itself or has no area.")
    o["prof"] = P if G.area(P) > 0 else P[::-1]
    if f == "sweep":
        Q = [_pt(p, "A shape's path") for p in _poly(e.get("path"), "A shape's path", 2)]
        o["path"] = [p for i, p in enumerate(Q) if not i or math.dist(p, Q[i - 1]) > .005]
        if e.get("loop"):
            if len(o["path"]) > 2 and math.dist(o["path"][0], o["path"][-1]) < .005:
                o["path"].pop()
            if len(o["path"]) > 2:
                o["loop"] = True
        if len(o["path"]) < 2:
            raise error("A shape's path has no length.")
    else:
        if min(p[0] for p in P) < -1e-6:
            raise error("A section that is turned has to stay on one side of its center.")
        o["p"] = _pt(e.get("p"), "A shape")
        o["deg"] = _f(e.get("deg") or 360, "How far the shape turns", 1, 360)


def _faces(m):
    """(top, underside, sides, all) in square feet, from the way each triangle of a closed mesh faces."""
    top = under = side = 0.0
    for i in range(0, len(m), 9):
        ax, ay, az, bx, by, bz, cx, cy, cz = m[i:i + 9]
        ux, uy, uz, vx, vy, vz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        n = math.sqrt(nx * nx + ny * ny + nz * nz)
        if n < 1e-12:
            continue
        if nz / n > FLAT:
            top += n / 2
        elif nz / n < -FLAT:
            under += n / 2
        else:
            side += n / 2
    return top, under, side, top + under + side


def _flip(m):
    return [v for t in range(0, len(m), 9) for v in (*m[t:t + 3], *m[t + 6:t + 9], *m[t + 3:t + 6])]


def _miters(P, loop):
    """At every corner of a path, the step to the right that keeps both sides of the corner one foot off the path."""
    n, out = len(P), []
    right = []
    for i in range(n if loop else n - 1):
        a, b = P[i], P[(i + 1) % n]
        L = math.dist(a, b)
        right.append(((b[1] - a[1]) / L, -(b[0] - a[0]) / L))
    for i in range(n):
        r0, r1 = (right[i - 1], right[i]) if loop else (right[max(i - 1, 0)], right[min(i, n - 2)])
        k = 1 + r0[0] * r1[0] + r0[1] * r1[1]
        if k < .03:                             # it turns almost straight back
            return None
        out.append(((r0[0] + r1[0]) / k, (r0[1] + r1[1]) / k))
    return out


def rings(e):
    """For a section that is run or turned: for each piece of it, the two ends as functions from a distance across to (x, y)."""
    if e["form"] == "sweep":
        P, n, loop = [tuple(p) for p in e["path"]], len(e["path"]), bool(e.get("loop"))
        M = _miters(P, loop) or []
        at = [lambda u, p=p, m=m: (p[0] + m[0] * u, p[1] + m[1] * u) for p, m in zip(P, M)]
        return [(at[i], at[(i + 1) % n]) for i in range(n if loop else n - 1)] if at else []
    w, a0, n, grow = _facets(e)
    at = [lambda u, a=a0 + w * i / n: (e["p"][0] + u * grow * math.cos(a), e["p"][1] + u * grow * math.sin(a)) for i in range(n + 1)]
    return list(zip(at, at[1:]))


def _facets(e):
    """(how far it turns, where it starts, in how many flat pieces, how much wider they stand to hold as much as the round shape)"""
    deg = float(e.get("deg") or 360)
    w, n = math.radians(360.0 if deg > 359.99 else deg), max(3, math.ceil((360 if deg > 359.99 else deg) / 7.5))
    return w, math.radians(float(e.get("dir") or 0)), n, math.sqrt((w / n) / math.sin(w / n))


def solve(e, z):
    """(mesh, edges, quantities, plan, [foot, top], notes) of a shape whose zero is at elevation z."""
    return {"sweep": _sweep, "turn": _turn}.get(e.get("form"), _pull)(e, z)


def _pull(e, z):
    P, h, notes = [tuple(p) for p in e["poly"]], e["h"], []
    holes = [x for x in e.get("holes") or [] if all(G.inside(p, P) for p in x)]
    if len(holes) < len(e.get("holes") or []):
        notes.append("An opening reaches past this shape's edge, so it is not cut out.")
    top = P
    if e.get("taper"):
        M = _miters(P, True)                    # to the right of a counter-clockwise outline is outward
        T = [(p[0] - m[0] * e["taper"], p[1] - m[1] * e["taper"]) for p, m in zip(P, M)] if M else None
        n = len(P)
        if T and all((T[(i + 1) % n][0] - T[i][0]) * (P[(i + 1) % n][0] - P[i][0]) + (T[(i + 1) % n][1] - T[i][1]) * (P[(i + 1) % n][1] - P[i][1]) > 0 for i in range(n)) and G.simple(T):
            top = T
            kept = [x for x in holes if all(G.inside(p, T) and G.inside(p, P) for p in x)]
            if len(kept) < len(holes):
                notes.append("An opening reaches past this shape's top, so it is not cut out.")
                holes = kept
        else:
            notes.append("The sides lean in so far that they meet before the top. This shape is drawn with straight sides.")
    zt, run = z + h, None
    if e.get("fall"):
        a = math.radians(float(e.get("dir") or 0))
        s = [p[0] * math.cos(a) + p[1] * math.sin(a) for p in P]
        lo, span = min(s), max(s) - min(s)
        c = [p[1] * math.cos(a) - p[0] * math.sin(a) for p in P]
        run = {"run": span, "rise": e["fall"], "across": max(c) - min(c)}
        zt = lambda p: z + h - e["fall"] * (p[0] * math.cos(a) + p[1] * math.sin(a) - lo) / span
    if top is P:
        m, vol = G.prism(P, z, zt, holes)
        ed = G.prism_edges(P, z, zt, holes)
    else:
        m = []
        for a, b, c in G.triangles(top, holes):
            m += [a[0], a[1], zt, b[0], b[1], zt, c[0], c[1], zt]
        for a, b, c in G.triangles(P, holes):
            m += [c[0], c[1], z, b[0], b[1], z, a[0], a[1], z]
        ed = G.ring_edges(P, z) + G.ring_edges(top, zt)
        for i in range(len(P)):
            a, b, c, d = P[i - 1], P[i], top[i], top[i - 1]
            m += G.quad((*a, z), (*b, z), (*c, zt), (*d, zt))
            ed += [*P[i], z, *top[i], zt]
        for x in holes:
            r = list(reversed(G.ccw(x)))
            for i in range(len(r)):
                a, b = r[i - 1], r[i]
                m += G.quad((a[0], a[1], z), (b[0], b[1], z), (b[0], b[1], zt), (a[0], a[1], zt))
            ed += G.prism_edges(x, z, zt)
        vol = G.mesh_volume(m)
    t, u, s, every = _faces(m)
    plan = abs(G.area(P)) - sum(abs(G.area(x)) for x in holes)
    q = {"count": 1, "volume": vol, "top": t, "under": u, "side": s, "surface": every, "plan": plan, "perimeter": G.perimeter(P), "height": h, **(run if run and e.get("ramp") else {})}
    lines = [[list(top[i - 1]), list(top[i])] for i in range(len(top))] + [[list(a), list(b)] for a, b in zip(P, top)] if top is not P else []
    return m, ed, q, {"poly": [list(p) for p in P], "holes": [[list(p) for p in x] for x in holes], "lines": lines}, [z, z + h], notes


def _sweep(e, z):
    P, S, loop, notes = [tuple(p) for p in e["path"]], e["prof"], bool(e.get("loop")), []
    L = sum(math.dist(a, b) for a, b in zip(P, P[1:])) + (math.dist(P[-1], P[0]) if loop else 0)
    M = _miters(P, loop)
    if M is None:
        return [], [], {"count": 0}, {"path": [list(p) for p in P], "poly": [list(p) for p in P], "holes": []}, [z, z], ["This shape's path turns straight back on itself."]
    n, k = len(P), len(S)
    at = lambda i, u: (P[i][0] + M[i][0] * u, P[i][1] + M[i][1] * u)
    legs = [(i, (i + 1) % n) for i in range(n if loop else n - 1)]
    us = [p[0] for p in S]
    for i, j in legs:                           # a wide section on the inside of a tight corner would fold over itself
        d = (P[j][0] - P[i][0], P[j][1] - P[i][1])
        if any((at(j, u)[0] - at(i, u)[0]) * d[0] + (at(j, u)[1] - at(i, u)[1]) * d[1] <= 0 for u in (min(us), max(us))):
            notes.append("This section is too wide for a corner of its path, so it folds over itself there and measures wrong. Use a longer leg or a narrower section.")
            break
    ring = [[(*at(i, u), z + v) for u, v in S] for i in range(n)]
    m, ed = [], []
    for i, j in legs:
        for a in range(k):
            b = (a + 1) % k
            m += G.quad(ring[i][a], ring[j][a], ring[j][b], ring[i][b])
            if k <= 12:
                ed += [*ring[i][a], *ring[j][a]]
    for i in range(n):
        for a in range(k):
            ed += [*ring[i][a - 1], *ring[i][a]]
    if not loop:
        for i, back in ((0, False), (n - 1, True)):
            for t in G.triangles(S):
                for u, v in reversed(t) if back else t:
                    m += [*at(i, u), z + v]
    vol = G.mesh_volume(m)
    if vol < 0:
        m, vol = _flip(m), -vol
    t, un, s, every = _faces(m)
    lo, hi = min(us), max(us)
    A, B = [list(at(i, lo)) for i in range(n)], [list(at(i, hi)) for i in range(n)]
    big, small = (A, B) if abs(G.area(A)) > abs(G.area(B)) else (B, A)
    v = [p[1] for p in S]
    q = {"count": 1, "length": L, "volume": vol, "top": t, "under": un, "side": s, "surface": every, "plan": abs(G.area(big)) - abs(G.area(small)) if loop else abs(G.area(A + B[::-1])), "height": max(v) - min(v), "width": hi - lo}
    return m, ed, q, {"path": [list(p) for p in P] + ([list(P[0])] if loop else []), "poly": big if loop else A + B[::-1], "holes": [small] if loop else []}, [z + min(v), z + max(v)], notes


def _turn(e, z):
    S, (cx, cy), deg = e["prof"], e["p"], float(e.get("deg") or 360)
    full = deg > 359.99
    w, a0, n, grow = _facets(e)
    k = len(S)
    ring = [[(cx + u * grow * math.cos(a0 + w * i / n), cy + u * grow * math.sin(a0 + w * i / n), z + v) for u, v in S] for i in range(n + (not full))]
    m, ed = [], []
    for i in range(n):
        j = (i + 1) % len(ring)
        for a in range(k):
            b = (a + 1) % k
            m += G.quad(ring[i][a], ring[j][a], ring[j][b], ring[i][b])
            if k <= 12 and S[a][0] > 1e-6:
                ed += [*ring[i][a], *ring[j][a]]
    if not full:
        for i, back in ((0, False), (n, True)):
            c, s = math.cos(a0 + w * i / n) * grow, math.sin(a0 + w * i / n) * grow
            for t in G.triangles(S):
                for u, v in reversed(t) if back else t:
                    m += [cx + u * c, cy + u * s, z + v]
            for a in range(k):
                ed += [*ring[i][a - 1], *ring[i][a]]
    if G.mesh_volume(m) < 0:
        m = _flip(m)
    # the round shape itself, not its facets: the way each side of the section travels times its length
    top = under = side = vol = 0.0
    for i in range(k):
        (u0, v0), (u1, v1) = S[i], S[(i + 1) % k]
        L = math.dist((u0, v0), (u1, v1))
        face, up = w * (u0 + u1) / 2 * L, (u1 - u0) / L
        vol += w * (u0 * v1 - u1 * v0) * (u0 + u1) / 6
        if -up > FLAT:
            top += face
        elif up > FLAT:
            under += face
        else:
            side += face
    if not full:
        side += 2 * G.area(S)
    lo, hi, v = min(p[0] for p in S), max(p[0] for p in S), [p[1] for p in S]
    arc = lambda r: [[cx + r * grow * math.cos(a0 + w * i / n), cy + r * grow * math.sin(a0 + w * i / n)] for i in range(n + (not full))]
    if full:
        poly, holes = arc(hi), [arc(lo)] if lo > .01 else []
    else:
        poly, holes = arc(hi) + (arc(lo)[::-1] if lo > .01 else [[cx, cy]]), []
    mid = sum((S[i][0] * S[(i + 1) % k][1] - S[(i + 1) % k][0] * S[i][1]) * (S[i][0] + S[(i + 1) % k][0]) for i in range(k)) / 6 / G.area(S)
    q = {"count": 1, "length": w * mid, "volume": vol, "top": top, "under": under, "side": side, "surface": top + under + side, "plan": w / 2 * (hi * hi - lo * lo), "height": max(v) - min(v), "width": 2 * hi}
    return m, ed, q, {"poly": poly, "holes": holes}, [z + min(v), z + max(v)], []
