"""Measures the columns, beams, joists and footings of an opened model (.rvt or .ifc) from their drawn shape, so that
bimadopt.py can make them objects of the modeler. A member is straight and keeps one section from end to end; what does not
(a curved beam, a column with a capital, a stepped footing) stays as it is, with the reason."""
import math
import re

import numpy as np

import bimcut
import bimgeom as G
import bimifc

PARTS = ("column", "beam", "footing")
OPEN = re.compile(r"joist girder|bar joist|open.?web|k-series|truss", re.I)     # members built up of many bars
NOT = re.compile(r"mullion|stringer|baluster", re.I)


PILES = ((r"\bH[ -]?pile|\bHP\d", "PILE-H"), (r"pipe|tube|rohr", "PILE-PIPE"), (r"precast|driven|ramm", "PILE-CONC"), (r"timber|wood|holz", "PILE-TIMBER"), (r"", "AUGERCAST"))


def _dot(P, u):
    return P[..., 0] * u[0] + P[..., 1] * u[1] + P[..., 2] * u[2]


def _axis(t):
    """The direction the sides of a member run: the one its faces look along the least."""
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    a = np.sqrt((n * n).sum(1))
    keep = a > 1e-10
    n, a = n[keep] / a[keep, None], a[keep]
    if len(a) < 4:
        return None
    w, v = np.linalg.eigh((n * a[:, None]).T @ n)
    u = v[:, 0]
    k = int(np.abs(u).argmax())
    if abs(u[k]) > .99995:                      # square to the building
        u = np.eye(3)[k]
    return u * (1 if u[k] > 0 else -1)


def _sections(t, u, side, up, at):
    """[(area, box middle, width, depth, outline or None)] of the member cut square to its axis at each position. The area comes
    from every line of the cut and the way its face looks, so a small crack in the drawn body does not spoil it."""
    q = np.stack([_dot(t, side), _dot(t, up), _dot(t, u)], axis=-1)
    n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])[:, :2]
    out = []
    for s in at:
        p = q.copy()
        p[..., 2] -= s
        seg, k = bimcut._slice(p)
        if len(seg) < 3:
            continue
        a, b = seg[:, 0], seg[:, 1]
        turn = np.sign((b[:, 1] - a[:, 1]) * n[k, 0] - (b[:, 0] - a[:, 0]) * n[k, 1])
        lo, hi = seg.min((0, 1)), seg.max((0, 1))
        c = (lo + hi) / 2
        a, b = a - c, b - c
        area = abs(float((turn * (a[:, 0] * b[:, 1] - b[:, 0] * a[:, 1])).sum() / 2))
        ring = None
        for near in (.0005, .002):
            R = [r for r in bimcut.rings(seg, near)[0] if abs(G.area(r)) > 1e-6]
            big = max(R, key=lambda r: abs(G.area(r)), default=None)
            if big and all(r is big or G.inside(r[0], big) for r in R) and abs(2 * abs(G.area(big)) - sum(abs(G.area(r)) for r in R) - area) < .03 * area and G.simple(G.clean([tuple(x) for x in big])):
                ring = [(float(x[0] - c[0]), float(x[1] - c[1])) for x in G.ccw([tuple(x) for x in big])]
                break
        out.append((area, (float(c[0]), float(c[1])), float(hi[0] - lo[0]), float(hi[1] - lo[1]), ring))
    return out


def member(t, name=""):
    """{"a", "b": the ends of its middle line, "side", "up": the section's axes, "ring": its outline around that line, "area"} in
    feet, or why not."""
    u = _axis(t)
    if u is None:
        return "has no shape in the file"
    if OPEN.search(name):                       # its long way is the axis; its section is the box around it
        P = t.reshape(-1, 3)
        w, v = np.linalg.eigh(np.cov((P - P.mean(0)).T))
        u = v[:, 2] * (1 if v[int(np.abs(v[:, 2]).argmax()), 2] > 0 else -1)
        if abs(u[2]) < .02:
            u = np.array([u[0], u[1], 0]) / math.hypot(u[0], u[1])
    h = math.hypot(u[0], u[1])
    if h < .02:
        u, side, up = np.array([0, 0, 1.0]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
    else:
        side = np.array([u[1] / h, -u[0] / h, 0.0])
        up = np.cross(side, u)
    s = _dot(t, u)
    s0, s1 = float(s.min()), float(s.max())
    vol = abs(bimifc.volume(t))
    if s1 - s0 < .1 or vol < 1e-6:
        return "has no length"
    if OPEN.search(name):
        x, y = _dot(t, side), _dot(t, up)
        x0, x1, y0, y1 = (float(v) for v in (x.min(), x.max(), y.min(), y.max()))
        c, ring, area = ((x0 + x1) / 2, (y0 + y1) / 2), None, vol / (s1 - s0)
        w, d = x1 - x0, y1 - y0
        if max(w, d) > .35 * (s1 - s0) or area > w * d:
            return "is too short or too heavy for an open joist"
        L = s1 - s0
    else:
        cuts = _sections(t, u, side, up, [s0 + (s1 - s0) * (k + .5) / 15 + 1.3e-4 for k in range(15)])
        area = sorted(x[0] for x in cuts)[len(cuts) // 2] if cuts else 0
        same = [x for x in cuts if abs(x[0] - area) < .06 * area]
        if area <= 0 or len(same) < 8:          # holes and notches are fine, a shape that keeps changing is not
            return "changes its section along its length"
        w, d = (max(x[k] for x in same) for k in (2, 3))
        if max(math.dist(a[1], b[1]) for a in same for b in same) > max(.04, .12 * min(w, d)):
            return "is curved or leans over"
        best = next((x for x in sorted(same, key=lambda x: abs(x[0] - area)) if x[4] and x[2] > .98 * w and x[3] > .98 * d), None)
        c, ring = (best or same[len(same) // 2])[1], best and best[4]
        L = vol / area                          # ends cut at an angle: the middle length
        if not .7 < L / (s1 - s0) < 1.05:
            return "is wider at one end, or not drawn as a closed body"
        L = s1 - s0 if L > .985 * (s1 - s0) else L
    m = (s0 + s1) / 2
    at = lambda s: u * s + side * c[0] + up * c[1]
    return {"a": at(m - L / 2), "b": at(m + L / 2), "side": side, "up": up, "w": float(w), "d": float(d), "area": float(area), "length": L, "vol": vol,
            "ring": ring}


def _round(r):
    R = [math.hypot(*p) for p in r]
    return len(r) >= 10 and max(R) - min(R) < .05 * max(R)


def _turned(r, a):
    """An outline turned by a degrees, about the middle of its own box; and where that middle was."""
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    q = [(p[0] * c - p[1] * s, p[0] * s + p[1] * c) for p in r]
    mx, my = ((min(p[k] for p in q) + max(p[k] for p in q)) / 2 for k in (0, 1))
    return [(p[0] - mx, p[1] - my) for p in q], (mx, my)


def _alike(a, b, tol=.012):
    """Whether two outlines cover each other: no corner of one is off the sides of the other."""
    def off(p, a, b):
        d = (b[0] - a[0], b[1] - a[1])
        k = min(1, max(0, ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / (d[0] ** 2 + d[1] ** 2 or 1)))
        return math.dist(p, (a[0] + d[0] * k, a[1] + d[1] * k))
    far = lambda P, Q: max(min(off(p, Q[i - 1], Q[i]) for i in range(len(Q))) for p in P)
    return abs(abs(G.area(a)) - abs(G.area(b))) < .04 * abs(G.area(a)) and far(a, b) < tol and far(b, a) < tol


def _size(r):
    return tuple(max(p[k] for p in r) - min(p[k] for p in r) for k in (0, 1))


def _section(f):
    """A type's fields from a measured section: w and d in inches, the outline as parts of w and d where it is not a plain
    rectangle, and the part of w x d that is solid."""
    r = f["ring"]
    w, d = _size(r) if r else (f["w"], f["d"])
    out = {"w": round(w * 12, 3), "d": round(d * 12, 3)}
    solid = f["area"] / (w * d)
    if not r:
        return out | {"part": round(solid, 5)}
    if _round(r):
        w = d = 2 * max(math.hypot(*p) for p in r)          # drawn with flat sides inside the round one
        solid = f["area"] / abs(G.area(r)) * math.pi / 4
        return {"w": round(w * 12, 3), "d": round(d * 12, 3), "round": True, **({"part": round(solid, 5)} if solid < .75 else {})}
    if abs(G.area(r)) < .985 * w * d:
        prof = [[round(p[0] / w, 5), round(p[1] / d, 5)] for p in (G.clean(r) if len(r) < 60 else r[::max(1, len(r) // 50)])]
        if G.simple(prof) and len(prof) <= 80:
            out["prof"] = prof
    if solid < .985:
        out["part"] = round(solid, 5)
    return out


class Types:
    """One type for each section of each named type in the file, however its objects are turned."""
    def __init__(self):
        self.seen = {}

    def find(self, kind, name, f):
        """(which variant, its measured section, how far this one is turned from it in degrees or None for a beam turned end for
        end, where its middle moves to)."""
        rows = self.seen.setdefault((kind, name), [])
        r = f["ring"]
        if r and kind == "column":              # squared up to its longest side
            i = max(range(len(r)), key=lambda i: round(math.dist(r[i - 1], r[i]), 3)) if not _round(r) else 0
            a = math.degrees(math.atan2(r[i][1] - r[i - 1][1], r[i][0] - r[i - 1][0])) if not _round(r) else 0.0
            for k, g in enumerate(rows):
                for t in (0, 90, 180, 270):
                    q, _ = _turned(r, -(a + t))
                    if g["ring"] and (_round(q) and _round(g["ring"]) and abs(g["area"] - f["area"]) < .03 * f["area"] or _alike(q, g["ring"])):
                        return k, g, (a + t) % 360
            q, _ = _turned(r, -a)
            rows.append({"ring": q, "area": f["area"], "w": 0, "d": 0})
            return len(rows) - 1, rows[-1], a % 360
        for k, g in enumerate(rows):
            if not r or not g["ring"]:              # no clean outline of one of them: the same size and weight is the same section
                if abs(g["w"] - f["w"]) < .02 and abs(g["d"] - f["d"]) < .02 and abs(g["area"] - f["area"]) < .06 * f["area"]:
                    g["ring"] = g["ring"] or r
                    return k, g, 0
                continue
            if _round(r) and _round(g["ring"]) and abs(g["area"] - f["area"]) < .03 * f["area"] or _alike(r, g["ring"]):
                return k, g, 0
            if _alike([(-p[0], p[1]) for p in r], g["ring"]):
                return k, g, 180
        rows.append({"ring": r, "area": f["area"], "w": f["w"], "d": f["d"]})
        return len(rows) - 1, rows[-1], 0


def footing(slab, name):
    """A rectangular pad or strip from a flat slab measured by bimadopt, or why not."""
    if len(slab["parts"]) != 1 or slab["parts"][0][1]:
        return "is not one plain rectangle"
    P = G.straight(G.clean([tuple(p) for p in slab["parts"][0][0]]))
    n = len(P)
    side = sorted(range(n), key=lambda i: -math.dist(P[i - 1], P[i]))
    u = [(P[side[0]][k] - P[side[0] - 1][k]) / math.dist(P[side[0]], P[side[0] - 1]) for k in (0, 1)]
    along, over = (lambda p: p[0] * u[0] + p[1] * u[1]), (lambda p: p[1] * u[0] - p[0] * u[1])
    far = [i for i in side[1:] if abs(over(P[i]) - over(P[i - 1])) < .01 * math.dist(P[i], P[i - 1])]
    if not 4 <= n <= 6 or not far:
        return "is not a plain rectangle"
    A, B = sorted(map(along, (P[side[0]], P[side[0] - 1]))), sorted(map(along, (P[far[0]], P[far[0] - 1])))
    y0, y1 = over(P[side[0]]), over(P[far[0]])
    w = abs(y1 - y0)
    if w < .2 or n == 4 and w > A[1] - A[0] + .01:
        return "is not a plain rectangle"
    L, s = abs(G.area(P)) / w, [(A[k] + B[k]) / 2 for k in (0, 1)]        # corners cut to meet the next one: the middle length
    if abs(s[1] - s[0] - L) > .06 * L or n != 4 and L < 3 * w or (n != 4 or abs(A[0] - B[0]) + abs(A[1] - B[1]) > .05) and L < 1.6 * w:
        return "is not a plain rectangle"
    m, y = (s[0] + s[1]) / 2, (y0 + y1) / 2
    c = [m * u[0] - y * u[1], m * u[1] + y * u[0]]
    out = {"w": w, "l": L, "d": slab["th"], "z": slab["z"], "vol": L * w * slab["th"]}
    if L > 3 * w or L > 1.6 * w and re.search(r"wall|strip|bearing|continuous|strei", name, re.I):
        return out | {"strip": True, "a": [c[k] - u[k] * L / 2 for k in (0, 1)], "b": [c[k] + u[k] * L / 2 for k in (0, 1)]}
    return out | {"strip": False, "p": c, "rot": math.degrees(math.atan2(u[1], u[0])) % 180}


def convert(els, T, slab, deep, take, parts, price, tid):
    """{"els": [(position, lowest or top height, object)], "types", "made", "left", "taken", "all", "cf": {part: [file, ours]}}.
    slab: measures a flat body (bimadopt._slab_fit); deep: slabs that are too thick for a floor. Heights in the objects are absolute."""
    out = {"els": [], "types": {}, "made": dict.fromkeys(PARTS, 0), "left": [], "taken": [], "all": dict.fromkeys(PARTS, 0), "cf": {p: [0.0, 0.0] for p in PARTS}}
    kinds, r4 = Types(), lambda x: round(float(x), 4)
    for i, e in enumerate(els):
        k = {"Column": "column", "Beam": "beam", "Footing": "footing", "Mullion or member": "beam"}.get(e["kind"]) or ("footing" if i in deep else None)
        if not k or k not in parts or not take(i) or not e["tn"] or e["kind"] == "Mullion or member" and ("of" in e or NOT.search(e["type"])):
            continue
        out["all"][k] += 1
        t, name = T(e), re.sub(r"^[^:]*:", "", e["type"]) or e["type"]
        said = e["q"].get("volume") or abs(bimifc.volume(t))
        base = {"kind": k, "name": name, "color": e["c"], "cost": price(e)}
        pile = False
        if i in deep:                           # as deep as three times its width: a pile, which is a column in the ground
            b = np.ptp(t.reshape(-1, 3), axis=0)
            pile = b[2] > 3 * max(b[0], b[1])
            hard = re.search(r"concrete|beton|\bconc", f"{e['type']} {e.get('mat') or ''}", re.I)
            base["cost"] = [[next(c for rx, c in PILES if re.search(rx, e["type"], re.I)), "length", 1]] if pile else [["CONC-FTG", "volume", 1 / 27], ["EXC-STRUC", "dig", 1 / 27]] if hard else []
        if k == "footing" and not pile:
            s = slab(t, e.get("check") or e["q"].get("volume"))
            f = s if isinstance(s, str) else footing(s, e["type"])
            if isinstance(f, str):
                out["left"].append((i, f))
                continue
            ty = {"id": tid(k, f"{e['type']}|{f['w']:.2f}|{f['d']:.2f}|{'' if f['strip'] else round(f['l'], 2)}"), **base, "w": r4(f["w"] * 12), "d": r4(f["d"] * 12), "strip": f["strip"]}
            if not f["strip"] and f["l"] - f["w"] > .01:
                ty["l"] = r4(f["l"] * 12)
            x = {"a": [r4(v) for v in f["a"]], "b": [r4(v) for v in f["b"]]} if f["strip"] else {"p": [r4(v) for v in f["p"]], "rot": round(f["rot"], 3)}
            got, z = f["vol"], f["z"]
        else:
            f = member(t, e["type"])
            if not isinstance(f, str) and abs(f["area"] * f["length"] / said - 1) > .12:
                f = "has a shape BidLine would change by more than a tenth"
            if isinstance(f, str):
                out["left"].append((i, f))
                continue
            up = f["b"][2] - f["a"][2]
            flat = math.dist(f["a"][:2], f["b"][:2])
            stands = flat < .02 * f["length"]
            kind = "column" if stands else "beam"           # a leaning column is drawn as a steep beam
            n, g, turn = kinds.find(kind, e["type"], f)
            g = {**g, "w": g["w"] or f["w"], "d": g["d"] or f["d"]}
            ty = {"id": tid(kind, f"{e['type']}|{n}"), **base, "kind": kind, "name": name + (f" ({n + 1})" if n else ""), **_section(g)}
            got = f["area"] * f["length"] * (math.pi * max(math.hypot(*p) for p in f["ring"]) ** 2 / abs(G.area(f["ring"])) if f["ring"] and _round(f["ring"]) else 1)
            if stands:
                p = (f["a"] + f["b"]) / 2
                if f["ring"] and not _round(f["ring"]):      # the middle of its box when squared up
                    _, (mx, my) = _turned(f["ring"], -turn)
                    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
                    p = p + np.array([mx * c - my * s, mx * s + my * c, 0])
                x, z = {"p": [r4(p[0]), r4(p[1])], "height": r4(f["length"]), **({"rot": round(turn, 3)} if turn % 360 > .01 else {})}, float(f["a"][2])
            else:
                top = f["up"] * (g["d"] if not g["ring"] else _size(g["ring"])[1]) / 2
                a, b = f["a"] + top, f["b"] + top
                if turn == 180:
                    a, b, up = b, a, -up
                x, z = {"a": [r4(a[0]), r4(a[1])], "b": [r4(b[0]), r4(b[1])], **({"tilt": r4(up)} if abs(up) > .005 else {})}, float(a[2])
            k = k if pile or kind not in parts else kind
        out["types"][ty["id"]] = ty             # the last one seen: an outline may have come in later
        out["els"].append((i, z, {"kind": ty["kind"], "type": ty["id"], **x}))
        out["made"][k] += 1
        out["taken"].append(i)
        out["cf"][k][0] += said
        out["cf"][k][1] += got
    return out
