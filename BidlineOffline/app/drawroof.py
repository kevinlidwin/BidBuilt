"""The roof framing of a house: which truss stands where, read from the roofs of the building model.

plan() lays out one roof: common trusses 24 in on center across the shorter way, or as laid out in the modeler, a gable end truss at each gable, and at a hip a
girder, trusses with flat tops behind it and jacks in front of it. Where a lower wing runs into a larger hip roof, short valley
trusses stand on the trusses of that roof. The sheet draws what plan() returns and counts it, so the marks, the lines and the
numbers agree; the area priced comes from the same roofs. Marks and sizes are for a first estimate: no load is calculated, and the
truss maker's own layout takes the place of this one."""
import math

import bim
import bimgeom as G

OC = 2.0                        # trusses, on center
GIRDER = 8.0                    # from the end wall of a hip to its girder, at most
SHEET = 32.0                    # square feet in a sheet of roof sheathing
KINDS = {"T": "Common truss", "GE": "Gable end truss", "HG": "Hip girder truss, 2-ply", "HT": "Hip truss, flat top", "VT": "Valley truss, on the trusses below", "J": "End jacks", "CJ": "Corner jacks, shorter toward the corner", "HJ": "Hip jack, at the corner"}


def trussed(t):
    return t["kind"] == "roof" and any("truss" in q["name"].lower() for q in t.get("layers") or [])


def _box(P):
    return [min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P)]


def _parts(poly):
    """A rectangle, or a rectangle with one narrower wing on a side: [box, wing box or None, (axis, 0 or 1) of the wing's open end]."""
    b = _box(poly)
    full = (b[2] - b[0]) * (b[3] - b[1])
    if any(min(abs(p[0] - q[0]), abs(p[1] - q[1])) > .02 for p, q in zip(poly, poly[1:] + poly[:1])):
        return None
    area = abs(G.area(poly))
    if abs(full - area) < .02 * full:
        return b, None, None
    for ax in (0, 1):
        for cut in sorted({round(p[ax], 3) for p in poly})[1:-1]:
            for side in (0, 1):                                       # the wing is before or after the cut
                P = [p for p in poly if (p[ax] <= cut + .02 if side == 0 else p[ax] >= cut - .02)]
                far = [p[1 - ax] for p in P if abs(p[ax] - cut) > .05]
                if not far:
                    continue
                main, wing = list(b), list(b)
                main[ax + (0 if side == 0 else 2)] = cut
                wing[ax + (2 if side == 0 else 0)] = cut
                wing[1 - ax], wing[3 - ax] = min(far), max(far)
                size = lambda q: (q[2] - q[0]) * (q[3] - q[1])
                if abs(size(main) + size(wing) - area) < .02 * area and size(wing) < size(main):
                    return main, wing, (ax, 1 - side)
    return None


def _slopes(B, i):
    """The slopes a roof drains to as {(axis, end)}, its steepest slope and the box of its outline."""
    r = B.R[i]
    eaves, pitch = set(), 0.0
    o = _box(r["plan"]["poly"])
    f = B.surfaces[i]
    for part, pl in f.faces:
        pitch = max(pitch, math.hypot(pl[0], pl[1]))
        if abs(G.area(part)) > 1 and math.hypot(pl[0], pl[1]) > .01:
            ax = 0 if abs(pl[0]) > abs(pl[1]) else 1
            eaves.add((ax, 0 if pl[ax] > 0 else 1))
    return eaves, pitch, o


def _end(p, kind, d, x):
    return {"at": p, "kind": kind, "d": d, "x": x}


def spacing(e):
    """(feet between the trusses of a roof, the way they span or None): as laid out in the modeler, 24 in where nobody did."""
    f = e.get("frame") or {}
    if "truss" not in str(f.get("name")).lower() or not .9 <= float(f.get("oc") or 0) <= 12:
        return OC, None
    d = float(f.get("dir") or 0) % 180
    return float(f["oc"]), 0 if min(d, 180 - d) < 1 else 1 if abs(d - 90) < 1 else None


def plan(B, i):
    """One roof's trusses: {span axis, pitch, bear: bearing lines, sticks: [{k: kind, a, b: ends in plan, n: feet between bearings}]},
    or None for a shape this does not lay out."""
    import bimroof
    e, t = B.E[i], B.T[B.R[i]["type"]]
    if not hasattr(B, "surfaces"):
        B.surfaces = {}
    if i not in B.surfaces:
        z = next(l["elev"] for l in B.m["levels"] if l["id"] == e["level"]) + float(e.get("offset") or 0)
        B.surfaces[i] = bimroof.surface(e, t, z)
    f = B.surfaces[i]
    if not trussed(t) or f.shape not in ("gable", "hip") or f.dormers["count"] or not (_slopes(B, i)[0]):
        return None
    got = _parts([tuple(p) for p in e["poly"]])
    if not got:
        return None
    main, wing, _ = got
    eaves, pitch, out = _slopes(B, i)
    over = float(e.get("overhang") or 0)
    faces = [pl for part, pl in f.faces if abs(G.area(part)) > 1]
    if max(abs(math.hypot(p[0], p[1]) - pitch) for p in faces) > .02:
        return None                                                   # slopes that differ
    sticks, bear = [], []
    if wing:
        eaves = {(0, 0), (0, 1), (1, 0), (1, 1)}
        if f.shape != "hip":
            return None
    both = [ax for ax in (0, 1) if {(ax, 0), (ax, 1)} <= eaves]
    if not both:
        return None
    ax = min(both, key=lambda q: main[q + 2] - main[q])
    oc, way = spacing(e)
    if way in both and not wing:                                      # the way they were laid out in the modeler
        ax = way
    end = [("hip" if (1 - ax, s) in eaves else "gable") for s in (0, 1)]
    for s in (0, 1):                                                  # an end against a higher wall of the house
        if end[s] == "gable" and not wing:
            q = main[1 - ax + 2 * s] + (over + .6) * (1 if s else -1)
            mid = (main[ax] + main[ax + 2]) / 2
            p = (mid, q) if ax == 0 else (q, mid)
            if any(o != i and r["kind"] == "roof" and r["z"][1] > B.R[i]["z"][1] + .5 and G.inside(p, r["plan"]["poly"]) for o, r in B.R.items()):
                end[s] = "wall"
                main = list(main)
                main[1 - ax + 2 * s] = out[1 - ax + 2 * s]
    _rect(sticks, bear, main, ax, end, over, out if not wing else None, oc)
    if wing:
        wx = got[2][0]                                                # the wing runs this way into the larger roof
        inner = got[2][1]
        end = ["hip", "hip"]
        end[inner] = "wall"
        _rect(sticks, bear, wing, 1 - wx, end, over, None, oc)
        half = (main[wx + 2] - main[wx]) / 2
        lo, hi = wing[1 - wx], wing[3 - wx]
        edge = main[wx + (0 if inner == 1 else 2)]
        d = oc
        while hi - lo - 2 * d > 3 and d < half:
            q = edge + (d if inner == 1 else -d)
            a, b = (q, lo + d), (q, hi - d)
            sticks.append({"k": "VT", "a": a if wx == 0 else a[::-1], "b": b if wx == 0 else b[::-1], "n": hi - lo - 2 * d})
            d += oc
    return {"ax": ax, "pitch": pitch * 12, "bear": bear, "sticks": sticks, "wing": bool(wing), "over": over, "oc": oc}


def _rect(sticks, bear, box, ax, end, over, out, oc=OC):
    """The trusses of a rectangle spanning along ax. end: what is at each end of the other way: gable, hip or wall."""
    ay = 1 - ax
    lo, hi, r0, r1 = box[ax], box[ax + 2], box[ay], box[ay + 2]
    S, half = hi - lo, (hi - lo) / 2
    P = lambda v, r: (v, r) if ax == 0 else (r, v)
    sets = min(GIRDER, max(4.0, 2 * math.floor((half - 2) / 2)))      # a girder no nearer to the ridge than one truss space
    if end[0] == end[1] == "hip":
        sets = min(sets, max(2.0, 2 * math.floor((r1 - r0) / 6)))
    off = [sets if q == "hip" else .15 for q in end]
    a, b = r0 + off[0], r1 - off[1]
    at, r = [a], (r0 if end[0] != "hip" else a) + oc
    while r < b - .5:
        at.append(r)
        r += oc
    at.append(b)
    for n, r in enumerate(at):
        kind = "T"
        if n in (0, len(at) - 1):
            kind = {"gable": "GE", "hip": "HG", "wall": "T"}[end[0 if n == 0 else 1]]
        elif end[0] == "hip" and r - r0 < half - .3 or end[1] == "hip" and r1 - r < half - .3:
            kind = "HT"
        sticks.append({"k": kind, "a": P(lo - over, r), "b": P(hi + over, r), "n": S})
    for v in (lo, hi):
        bear.append((ax, v, r0, r1))
    for s, (q, sg) in enumerate(((r0, 1), (r1, -1))):
        if end[s] != "hip":
            continue
        bear.append((ay, q, lo, hi))
        g = q + sg * sets
        v = lo + oc
        while v < hi - .5:
            n = min(v - lo, hi - v, sets)
            if n > .6:
                sticks.append({"k": "J" if n >= sets - .01 else "CJ", "a": P(v, q - sg * over), "b": P(v, q + sg * n), "n": n})
            v += oc
        d = oc
        while d < sets - .5:                                          # from the side walls to the hip
            for w, si in ((lo, 1), (hi, -1)):
                sticks.append({"k": "CJ", "a": P(w - si * over, q + sg * d), "b": P(w + si * d, q + sg * d), "n": d})
            d += oc
        for w, si in ((lo, 1), (hi, -1)):
            sticks.append({"k": "HJ", "a": P(w - si * over, q - sg * over), "b": P(w + si * sets, g), "n": sets * math.sqrt(2)})


def plans(B):
    """{roof id: its layout, or None where the shape is one this does not lay out}, for roofs on trusses."""
    if not hasattr(B, "trusses"):
        B.trusses = {i: plan(B, i) for i, r in B.R.items() if r["kind"] == "roof" and trussed(B.T[r["type"]])}
    return B.trusses


def shown(B):
    return any(plans(B).values())


def rows(B):
    """What the trusses come to: [[mark, kind, span in feet, how many, sticks]], the longest first in each kind."""
    by = {}
    for p in plans(B).values():
        for s in (p or {}).get("sticks", []):
            key = (s["k"], round(s["n"], 1) if s["k"] in ("T", "GE", "HG", "HT", "J") else 0)
            by.setdefault(key, []).append(s)
    out, n = [], {}
    many = {k: sum(q[0] == k for q in by) for k, _ in by}
    for k in KINDS:
        for key in sorted((q for q in by if q[0] == k), key=lambda q: -q[1]):
            n[k] = n.get(k, 0) + 1
            m = k + (str(n[k]) if many[k] > 1 or k == "T" else "")
            for s in by[key]:
                s["m"] = m
            out.append([m, KINDS[k], max(s["n"] for s in by[key]), len(by[key]), by[key]])
    return out


def bearings(B):
    """How many ends of trusses and jacks sit on a wall: where a connector goes."""
    two = ("T", "GE", "HG", "HT")
    return sum(2 if s["k"] in two else 1 if s["k"] in ("J", "CJ", "HJ") else 0 for p in plans(B).values() if p for s in p["sticks"])


def under(B):
    """The walls the trusses sit on: {wall id: feet between bearings of the trusses on it}."""
    out = {}
    for i, p in plans(B).items():
        if not p:
            continue
        z = B.R[i]["z"][0]
        for ax, v, a, b in p["bear"]:
            far = max(s["n"] for s in p["sticks"] if s["k"] in ("T", "HT", "HG")) if ax == p["ax"] or p["wing"] else GIRDER
            for w, r in B.R.items():
                e = B.E[w]
                if r["kind"] == "wall" and B.T[r["type"]].get("ext") and abs(e["a"][ax] - e["b"][ax]) < .02 and abs(e["a"][ax] - v) < 1.2 and r["z"][1] > z - .6 and r["z"][0] < z - 5 and min(e["a"][1 - ax], e["b"][1 - ax]) < b - 1 and max(e["a"][1 - ax], e["b"][1 - ax]) > a + 1:
                    base = r["z"][0]
                    if z - base < 13:
                        out[w] = max(out.get(w, 0), far)
    return out


FRAME = ("WD-TRUSS", "WD-SHEATH-ROOF", "WD-HARDWARE", "ROOF-RIDGE", "WD-HEADER")
SAID = {"WD-TRUSS": "Roof trusses, by the level area they cover", "WD-SHEATH-ROOF": "Roof sheathing, on the slope", "WD-HARDWARE": "Connectors, hangers and straps, roof and floors", "ROOF-RIDGE": "Ridge vent",
        "WD-HEADER": "Framed openings with headers, all outside walls"}


def priced(B):
    """The framing lines of the estimate, as BidLine prices them."""
    tot = {}
    for r in bim.lines(B.m, B.sol):
        if r["code"] in FRAME:
            q = tot.setdefault(r["code"], [0.0, r["unit"]])
            q[0] += r["qty"]
    return [[SAID[c], c, f"{tot[c][0]:,.0f}", tot[c][1]] for c in FRAME if c in tot]


def sheet(sh, B, S, info, l):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 330 * k
    X, label = D.plan_box(sh, B, nw, (7, 7, 7, 7), B.rbox, S["plan_scale"])
    P, carry = plans(B), under(B)
    table = rows(B)
    for w, r in B.R.items():                                          # walls that carry trusses are dark
        if r["kind"] == "wall" and w in B.ext and (w in carry or r["level"] == B.main[-1]["id"]):
            sh.path([X(q) for q in r["plan"]["poly"]], "medium" if w in carry else "thin", D.BLACK if w in carry else D.LIGHT, fill=(.78, .78, .78) if w in carry else None, close=True)
    pen = {"T": ("thin", D.MID), "GE": ("heavy", D.BLACK), "HG": ("heavy", D.BLACK), "HT": ("thin", D.MID), "VT": ("thin", D.BLACK), "J": ("thin", D.MID), "CJ": ("thin", D.MID), "HJ": ("medium", D.BLACK)}
    for i, p in P.items():
        r = B.R[i]
        for s in (p or {}).get("sticks", []):
            w, c = pen[s["k"]]
            sh.line(X(s["a"]), X(s["b"]), w, c)
            if s["k"] == "HG":                                        # two plies
                d = (0, .22) if p and abs(s["a"][1] - s["b"][1]) < .01 else (.22, 0)
                sh.line(X((s["a"][0] + d[0], s["a"][1] + d[1])), X((s["b"][0] + d[0], s["b"][1] + d[1])), "medium", c)
        sh.path([X(q) for q in r["plan"]["poly"]], "medium", dash="dash", close=True)
        for kd, a, b, _ in B.surfaces[i].lines():
            if kd in ("ridge", "hip", "valley"):
                sh.line(X(a), X(b), "medium", D.MID, "center")
        if not p:
            q = _box(r["plan"]["poly"])
            sh.text(*X(((q[0] + q[2]) / 2, (q[1] + q[3]) / 2)), "Framing of this roof is not laid out", S["note"], True, anchor="m", box=True)
    ring = lambda c, t: (sh.rect(c[0] - 13 * k, c[1] - 7.5 * k, c[0] + 13 * k, c[1] + 7.5 * k, "thin", D.BLACK, D.WHITE), sh.text(*c, t, 8.5, True, anchor="m"))

    def tag(spots, t):
        c = next((q for q in spots if sh.free((q[0] - 14 * k, q[1] - 9 * k, q[0] + 14 * k, q[1] + 9 * k))), spots[0])
        ring(c, t)
    # headers over the openings in the walls that carry trusses
    H = {}
    mid = ((B.box[0] + B.box[2]) / 2, (B.box[1] + B.box[3]) / 2)
    for o, r in B.R.items():
        if r["kind"] in ("door", "window") and B.E[o]["host"] in carry:
            w = r["plan"]["w"]
            H.setdefault(next(z for m, z in D.HEADERS if w <= m + .01), []).append((w, r))
    heads = []
    for n, z in enumerate([z for _, z in D.HEADERS if z in H], 1):
        heads.append([f"H{n}", f"Header, {len(H[z])} opening{'s' if len(H[z]) > 1 else ''} up to {D.feet(max(w for w, _ in H[z]), S['spaced'])}", z])
        for w, r in H[z]:
            sh.line(X(D._sq(r, -w / 2 - .12, 0)), X(D._sq(r, w / 2 + .12, 0)), "heavy", D.BLACK, "dash")
            t = r["plan"]["t"] / 2
            out = max((D._sq(r, 0, t + .9), D._sq(r, 0, -t - .9)), key=lambda q: math.dist(q, mid))
            tag([X(out)], f"H{n}")
    # each kind of truss is named where it stands; runs of the same kind get an arrow with their number
    for i, p in P.items():
        if not p:
            continue
        for m in dict.fromkeys(s["m"] for s in p["sticks"]):
            Q = [s for s in p["sticks"] if s["m"] == m]
            for kd, G_ in _runs(Q, p["oc"]):
                a, b = G_[0], G_[-1]
                at = lambda s, f: X((s["a"][0] + (s["b"][0] - s["a"][0]) * f, s["a"][1] + (s["b"][1] - s["a"][1]) * f))
                if kd == "VT":                                        # they get shorter up the slope: one straight line across all
                    lo, ax = min(G_, key=lambda s: s["n"]), 0 if abs(a["a"][0] - a["b"][0]) > .1 else 1
                    at = lambda s, f, lo=lo, ax=ax: X(tuple(lo["a"][j] + (lo["b"][j] - lo["a"][j]) * f if j == ax else s["a"][j] for j in (0, 1)))
                if kd in ("T", "HT", "VT", "J") and len(G_) > 2:
                    f = next((f for f in ((.3, .7, .2, .8, .4, .6) if kd != "J" else (.55, .4, .7)) if sh.free(_span(at(a, f), at(b, f), 9 * k))), .3)
                    u, v = at(a, f), at(b, f)
                    sh.line(u, v, "medium")
                    for g in (u, v):
                        sh.circle(g, 2.2 * k, "thin", D.BLACK, D.BLACK)
                    c = ((u[0] + v[0]) / 2, (u[1] + v[1]) / 2)
                    flat = abs(u[1] - v[1]) < 1
                    t = f"{len(G_)} {m} AT {p['oc'] * 12:.3g} IN OC"
                    if abs(u[0] - v[0]) + abs(u[1] - v[1]) < sh.len(t, S["note"], True) + 8 * k:
                        t = f"{len(G_)} {m}"
                    sh.text(*c, t, S["note"], True, anchor="m", box=True, rot=0 if flat else 90)
                elif kd in ("GE", "HG", "HJ") or kd in ("T", "HT", "VT", "J"):
                    for s in G_:
                        tag([at(s, f) for f in ((.5, .42, .58, .35, .65) if kd != "HJ" else (.55, .7, .4))], m)
                elif kd == "CJ":
                    s = max(G_, key=lambda s: s["n"])
                    tag([at(s, .4), at(s, .6)], m)
    b = B.rbox
    D.dim(sh, X, (b[0], b[1]), (b[2], b[1]), -4.4)
    D.dim(sh, X, (b[0], b[1]), (b[0], b[3]), 4.4)
    c = B.box
    if c[0] - b[0] > .2:
        D.dim(sh, X, (b[0], b[1]), (c[0], b[1]), -2.6)
        D.dim(sh, X, (c[0], b[1]), (c[2], b[1]), -2.6)
        D.dim(sh, X, (c[2], b[1]), (b[2], b[1]), -2.6)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, sh.title, label)
    D.bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)
    D.north(sh, x0 + 520 * k, y1 - 24 * k)
    nx = x1 - nw + 18 * k
    w = x1 - nx
    t = "Every truss and size on this sheet is a placeholder for pricing and layout. No load was calculated. The truss maker's sealed drawings and a licensed engineer set the real ones."
    L = sh.wrap(t, w - 16 * k, S["note"])
    hh = (len(L) * S["note"] * 1.32 + 34) * k
    sh.rect(nx, y0, x1, y0 + hh, "heavy")
    sh.text(nx + 8 * k, y0 + 14 * k, "PLACEHOLDER SIZES", S["head"], True)
    sh.para(nx + 8 * k, y0 + 25 * k, t, w - 16 * k)
    gaps = " and ".join(f"{q:.3g}" for q in sorted({p["oc"] * 12 for p in P.values() if p}))
    pitch = sorted({round(p["pitch"], 1) for p in P.values() if p})
    y, _ = D.table(sh, nx, y0 + hh + 16 * k, w, "Truss schedule", ["Mark", "Truss", "Longest span", "No."], [[m, n, D.feet(s, S["spaced"]), str(c)] for m, n, s, c, _ in table] + [["", "All trusses and jacks", "", str(sum(r[3] for r in table))]], [.7, 2.6, 1.3, .6], y1)
    if heads:
        y, _ = D.table(sh, nx, y + 14 * k, w, "Headers under the trusses", ["Mark", "Opening", "Size to price with"], heads, [.7, 2.2, 2.2], y1)
    area = sum(r["q"]["area"] for i, r in B.R.items() if i in P)
    y, _ = D.table(sh, nx, y + 14 * k, w, "Priced from the model", ["Item", "BidLine code", "Quantity", "Unit"], priced(B), [2.7, 2.2, 1.05, .6], y1)
    sh.notes(nx, y + 14 * k, w, "Roof framing notes", [
        f"Slope {' and '.join(f'{q:g}' for q in pitch)} in 12, trusses {gaps} in on center. Gray walls carry them. Trusses do not bear on inside walls: leave a gap over those.",
        f"One uplift connector at each bearing, {bearings(B)} in all, sized by the engineer from the uplift on the truss drawings.",
        f"Sheathing 5/8 in with clips between supports, about {math.ceil(area * 1.08 / SHEET)} sheets with 8% waste. Leave 1/8 in between sheets.",
        "Brace the trusses while they are set and for good the way their maker shows. Do not cut or notch one.",
        *(["Outlookers carry the rake overhang over a dropped gable end truss."] if any(r[0].startswith("GE") for r in table) and len({round(B.R[i]["plan"]["poly"][0][0]) for i in B.party}) < 2 else []),
        *(["The shared wall runs up to the roof sheathing past the truss next to it. Its fire rating, and that of the roof beside it, are by the designer."] if B.party else []),
        *(["Jacks hang from the hip girder in hangers sized by the truss maker."] if any(r[0].startswith("HG") for r in table) else []),
        *(["Sheathe the roof below before the valley trusses are set on it, or brace its trusses under them."] if any(r[0].startswith("VT") for r in table) else []),
        *(["Tell the truss maker about the attic " + ("furnace" if any(r["type"] == "DG-GMETER" for r in B.R.values()) else "air handler") + ", its weight and its place."] if any(r["type"] == "DG-AHA" for r in B.R.values()) else [])], bottom=y1)


def _span(u, v, h):
    return min(u[0], v[0]) - h, min(u[1], v[1]) - h, max(u[0], v[0]) + h, max(u[1], v[1]) + h


def _runs(Q, oc=OC):
    """Sticks of one mark, cut into runs that stand side by side."""
    ax = 0 if abs(Q[0]["a"][0] - Q[0]["b"][0]) > abs(Q[0]["a"][1] - Q[0]["b"][1]) else 1
    by = {}
    for s in Q:
        s_ax = 0 if abs(s["a"][0] - s["b"][0]) >= abs(s["a"][1] - s["b"][1]) else 1
        side = round((s["a"][s_ax] if s["k"] in ("J", "CJ", "HJ") else (s["a"][s_ax] + s["b"][s_ax]) / 2), 1) if s["k"] != "HJ" else id(s)
        by.setdefault((s_ax, side), []).append(s)
    for (sx, _), g in by.items():
        g.sort(key=lambda s: s["a"][1 - sx])
        run = [g[0]]
        for s in g[1:]:
            if s["a"][1 - sx] - run[-1]["a"][1 - sx] > oc + .1:
                yield run[0]["k"], run
                run = []
            run.append(s)
        yield run[0]["k"], run


# ---------------------------------------------------------------- what the roof plan shows besides its outline
def creases(r):
    """The ridges and hips of a solved roof, without the lines that lie on its outline."""
    P = r["plan"]["poly"]
    def on_edge(c):
        for a, b in zip(P, P[1:] + P[:1]):
            L = math.dist(a, b)
            if L > .01 and abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / L < .15 and -0.1 <= ((c[0] - a[0]) * (b[0] - a[0]) + (c[1] - a[1]) * (b[1] - a[1])) / L <= L + .1:
                return True
        return False
    return [(a, b) for a, b in r["plan"].get("ridges") or [] if not on_edge(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))]


def plan_marks(sh, X, B):
    """Ridge, hip and valley names, gutters with places for downspouts, the roofing, and pipes that come through.
    Returns (downspouts, pipes through the roof)."""
    import bimroof
    import drawsheets as D
    k = sh.k
    spouts = 0
    lev = {q["id"]: q["elev"] for q in B.m["levels"]}
    roofs = [(i, r) for i, r in B.R.items() if r["kind"] == "roof"]
    for i, r in roofs:
        e, t = B.E[i], B.T[r["type"]]
        f = bimroof.surface(e, t, lev[e["level"]] + float(e.get("offset") or 0))
        down = [(-pl[0] / g, -pl[1] / g) for _, pl in f.faces if (g := math.hypot(pl[0], pl[1])) > .01]
        P = r["plan"]["poly"]
        mid = (sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P))
        high = [q["plan"]["poly"] for q in B.R.values() if q["kind"] == "roof" and q["z"][1] > r["z"][1] + 1]
        named = set()
        for a, b in sorted(creases(r), key=lambda s: -math.dist(*s)):
            flat = min(abs(a[0] - b[0]), abs(a[1] - b[1])) < .05
            name = ("RIDGE AND RIDGE VENT" if down and "shingle" in t["name"].lower() else "RIDGE") if flat else "HIP"
            c = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if name in named or math.dist(a, b) * X.p < 90 * k or any(G.inside(c, h) for h in high):
                continue
            named.add(name)
            q = X(c)
            up = abs(a[0] - b[0]) < .05
            sh.text(q[0] - (8 * k if up else 0), q[1] - (0 if up else 8 * k), name, sh.S["small"], True, anchor="m", rot=90 if up else 0, box=True)
        eaves = []
        for a, b in zip(P, P[1:] + P[:1]):
            L = math.dist(a, b)
            if L < 3:
                continue
            n = ((b[1] - a[1]) / L, -(b[0] - a[0]) / L)
            c = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if (c[0] - mid[0]) * n[0] + (c[1] - mid[1]) * n[1] < 0:
                n = (-n[0], -n[1])
            if any(d[0] * n[0] + d[1] * n[1] > .9 for d in down) and not any(G.inside((c[0] + n[0] * .5, c[1] + n[1] * .5), h) for h in high):
                eaves.append((L, a, b, n))
        for j, (L, a, b, n) in enumerate(sorted(eaves, key=lambda q: -q[0])):
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            for s in ([1.0, L - 1.0] if L >= 20 else [1.0]):                  # a downspout near each end of a long eave
                c = X((a[0] + u[0] * s + n[0] * .45, a[1] + u[1] * s + n[1] * .45))
                w = 3.2 * k
                sh.rect(c[0] - w, c[1] - w, c[0] + w, c[1] + w, "thin", fill=D.WHITE)
                sh.line((c[0] - w, c[1] - w), (c[0] + w, c[1] + w), "thin")
                sh.line((c[0] - w, c[1] + w), (c[0] + w, c[1] - w), "thin")
                spouts += 1
            if j == 0:
                c = X((a[0] + u[0] * L * .3 - n[0] * 1.1, a[1] + u[1] * L * .3 - n[1] * 1.1))
                up = abs(u[0]) < .5
                sh.text(c[0], c[1], "GUTTER, DS AT CROSSED SQUARES", sh.S["small"], anchor="m", rot=90 if up else 0, box=True)
        if not high:                                                  # what covers it, said once on the largest roof
            big = max(roofs, key=lambda q: q[1]["q"].get("area", 0))[0]
            if i == big:
                c, narrow = X(mid), bool(B.party)
                sh.put([(c[0] + dx * k, c[1] + dy * k) for dx, dy in (*((-150, 60), (150, 60), (-150, -60), (150, -60))[:0 if narrow else 4], (0, 90), (0, -90))], t["name"].upper()[:60], sh.S["small"], bold=True, box=True)
    pipes = 0
    for i, r in B.R.items():
        if r["kind"] == "item" and r["type"] == "DG-VTR":
            c = X(B.E[i]["p"])
            sh.circle(c, 3.4 * k, "medium", fill=D.WHITE)
            sh.text(c[0] + 6 * k, c[1] - 6 * k, "VTR", sh.S["small"], box=True)
            pipes += 1
        if r["type"] in ("DG-FVENT", "DG-FAIR") and math.dist(B.E[i]["path"][0], B.E[i]["path"][-1]) < .1:
            c = X(B.E[i]["path"][-1])
            sh.circle(c, 2.6 * k, "medium", fill=D.WHITE)
            if r["type"] == "DG-FVENT":
                sh.put([(c[0] + dx * k, c[1] + dy * k) for dx, dy in ((0, 10), (0, -10), (40, 0), (-40, 0))], "FURNACE VENT AND AIR", sh.S["small"], box=True)
    return spouts, pipes


# ---------------------------------------------------------------- hatching
def hatch(P, u, step, start=0.0):
    """Lines across a polygon: [(a, b)] along the direction u (a unit vector), step apart."""
    n = (-u[1], u[0])
    t = [p[0] * n[0] + p[1] * n[1] for p in P]
    out, k = [], math.floor((min(t) - start) / step) + 1
    while start + k * step < max(t) - 1e-6:
        h, cut = start + k * step, []
        for (a, ta), (b, tb) in zip(zip(P, t), list(zip(P, t))[1:] + [(P[0], t[0])]):
            if (ta >= h) != (tb >= h):
                f = (h - ta) / (tb - ta)
                cut.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
        cut.sort(key=lambda q: q[0] * u[0] + q[1] * u[1])
        out += [(cut[j], cut[j + 1]) for j in range(0, len(cut) - 1, 2)]
        k += 1
    return out


def roof_lines(sh, X, B):
    """The roofing drawn as courses along each slope, and a second line for the gutter outside each eave."""
    import bimroof
    import drawsheets as D
    lev = {q["id"]: q["elev"] for q in B.m["levels"]}
    for i, r in B.R.items():
        if r["kind"] != "roof":
            continue
        e, t = B.E[i], B.T[r["type"]]
        high = [q["plan"]["poly"] for q in B.R.values() if q["kind"] == "roof" and q["z"][1] > r["z"][1] + 1]
        f = bimroof.surface(e, t, lev[e["level"]] + float(e.get("offset") or 0))
        P = r["plan"]["poly"]
        mid = (sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P))
        step = max(1.0, 5.5 / X.p)                                    # a course a foot, or wider where the sheet is small
        for part, pl in f.faces:
            g = math.hypot(pl[0], pl[1])
            if g < .01:
                continue
            d = (-pl[0] / g, -pl[1] / g)
            for a, b in hatch([list(p[:2]) for p in part], (-d[1], d[0]), step):
                c = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                if not any(G.inside(c, h) for h in high):
                    sh.line(X(a), X(b), "thin", D.PALE)
            for a, b in zip(P, P[1:] + P[:1]):                            # the gutter: a line 5 in outside each eave
                L = math.dist(a, b)
                if L < 3:
                    continue
                n = ((b[1] - a[1]) / L, -(b[0] - a[0]) / L)
                c = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                if (c[0] - mid[0]) * n[0] + (c[1] - mid[1]) * n[1] < 0:
                    n = (-n[0], -n[1])
                if d[0] * n[0] + d[1] * n[1] > .9 and not any(G.inside((c[0] + n[0] * .5, c[1] + n[1] * .5), h) for h in high):
                    sh.line(X((a[0] + n[0] * .42, a[1] + n[1] * .42)), X((b[0] + n[0] * .42, b[1] + n[1] * .42)), "thin", D.MID)
