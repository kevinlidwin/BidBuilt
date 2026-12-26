"""Ducts, pipes, conduit and cable tray of the building modeler: runs with risers, how they join, the fittings that takes,
sprinkler heads and air outlets with the pipe or flex that feeds them, and laying out heads in a room.

A run keeps its corners ("path") and one height ("z"), or a height at every corner ("zs"), all above its level. Two corners
on one spot at different heights make a riser. Runs of one system join where their center lines meet: at an end, along a
side, or where two cross at the same height. What meets there names the fitting. Length is measured along the center lines
through the fittings, the way pipe and duct are taken off."""
import math

import bimgeom as G

TOL = .1                # center lines this close, in feet, meet
STEP = math.radians(22.5)
TRAY = "tray"
HAZARDS = {"light": ("Light: offices, homes, schools", 225, 15), "ordinary": ("Ordinary: shops, parking, kitchens", 130, 15), "extra": ("Extra: some factories and shops with heavy fuel", 100, 12)}
# the most heads a steel pipe of each size usually feeds when sizes are taken from a table and not calculated: (inches, light, ordinary)
FEEDS = ((1, 2, 2), (1.5, 5, 5), (2, 10, 10), (2.5, 30, 20), (3, 60, 40), (4, 200, 100), (6, 400, 275), (8, 9999, 400))
NEAR = 6.0              # heads closer than this can wet and cool each other


def part(e, t):
    """The size a run is drawn and priced at: {w, d, round, name, cost}, in feet. A size picked from the type's list wins over
    the type's own, and a width or depth typed on the run wins over both."""
    s = next((x for x in t.get("sizes") or [] if x["n"] == e.get("size")), None) or {}
    if not s and t.get("sizes") and not e.get("w"):
        s = next((x for x in t["sizes"] if x["n"] == t.get("size")), t["sizes"][0])
    cost = s.get("cost") or t["cost"]
    dia = s.get("dia") or (t.get("dia") if not s.get("w") else None)
    if dia:
        return {"w": dia / 12, "d": dia / 12, "round": True, **({"flex": True} if t.get("flex") else {}), "name": s.get("n") or f"{dia:g} in", "cost": cost}
    w, d = float(e.get("w") or s.get("w", t.get("w", 12)) / 12), float(e.get("d") or s.get("d", t.get("d", 12)) / 12)
    return {"w": w, "d": d, "round": False, "name": f"{round(w * 12, 1):g} x {round(d * 12, 1):g} in", "cost": cost}


def family(t):
    """Runs join only within a system and a kind of run."""
    k = t["kind"] if t["kind"] == "pipe" else TRAY if t.get("tray") or t["id"] == "E-TRAY" else "duct"
    return k, t.get("sys") or "No system"


def heights(e):
    z = float(e["z"] if e.get("z") is not None else 9)
    zs = e.get("zs")
    return [float(x) for x in zs] if zs and len(zs) == len(e["path"]) else [z] * len(e["path"])


def points(e, foot):
    out = []
    for p, h in zip(e["path"], heights(e)):
        q = (float(p[0]), float(p[1]), foot + h)
        if not out or math.dist(q, out[-1]) > 1e-3:
            out.append(q)
    return out


# ---------------------------------------------------------------- small vector work
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _x(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a):
    L = math.sqrt(_dot(a, a)) or 1.0
    return (a[0] / L, a[1] / L, a[2] / L)


def _on(p, u, s):
    return (p[0] + u[0] * s, p[1] + u[1] * s, p[2] + u[2] * s)


def _turn(u, v):
    return math.acos(max(-1.0, min(1.0, _dot(u, v))))


def _spin(v, axis, a):
    c, s = math.cos(a), math.sin(a)
    k, q = _x(axis, v), _dot(axis, v) * (1 - c)
    return tuple(v[i] * c + k[i] * s + axis[i] * q for i in range(3))


# ---------------------------------------------------------------- what meets where
def _meet(a, b, c, d):
    """Where two straight pieces come within TOL of each other: (place along a-b, place along c-d, point), or None."""
    u, v, w = _sub(b, a), _sub(d, c), _sub(a, c)
    A, B, C, D, E = _dot(u, u), _dot(u, v), _dot(v, v), _dot(u, w), _dot(v, w)
    k = A * C - B * B
    if k > 1e-9 * A * C:
        s, t = max(0.0, min(1.0, (B * E - C * D) / k)), 0.0
        t = max(0.0, min(1.0, (B * s + E) / C))
        s = max(0.0, min(1.0, (B * t - D) / A))
        best = [(s, t)]
    else:                       # side by side: only ends can meet
        cl = lambda x: max(0.0, min(1.0, x))
        best = [(0.0, cl(E / C)), (1.0, cl((E + B) / C)), (cl(-D / A), 0.0), (cl((B - D) / A), 1.0)]
    out = []
    for s, t in best:
        p, q = _on(a, u, s), _on(c, v, t)
        if math.dist(p, q) < TOL:
            out.append((math.dist(p, q), s, t, p))
    return min(out)[1:] if out else None


def _nodes(runs):
    """runs: {id: points}, all of one system. The places where a run ends, turns or meets another:
    [{p, arms: [(run, direction, distance to the next corner, end index or None)]}]"""
    seg = sorted(((min(a[0], b[0]) - TOL, max(a[0], b[0]) + TOL, min(a[1], b[1]) - TOL, max(a[1], b[1]) + TOL, i, k, a, b) for i, P in runs.items() for k, (a, b) in enumerate(zip(P, P[1:]))))
    spots, grid = [], {}

    def spot(p):
        c = tuple(int(math.floor(x / 1.0)) for x in p)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for n in grid.get((c[0] + dx, c[1] + dy, c[2] + dz), ()):
                        if math.dist(spots[n]["p"], p) < TOL * 1.5:
                            return n
        spots.append({"p": p, "at": {}})
        grid.setdefault(c, []).append(len(spots) - 1)
        return len(spots) - 1
    for i, P in runs.items():
        for k, p in enumerate(P):
            spots[spot(p)]["at"].setdefault(i, set()).add(float(k))
    live = []
    for s in seg:
        live = [o for o in live if o[1] >= s[0]]
        for o in live:
            if o[4] == s[4] and abs(o[5] - s[5]) < 2 or o[2] > s[3] or s[2] > o[3]:
                continue
            m = _meet(o[6], o[7], s[6], s[7])
            if m:
                n = spots[spot(m[2])]["at"]
                for i, k, f, a, b in ((o[4], o[5], m[0], o[6], o[7]), (s[4], s[5], m[1], s[6], s[7])):
                    L = math.dist(a, b)
                    x = float(k) if f * L < TOL * 1.5 else float(k + 1) if (1 - f) * L < TOL * 1.5 else k + f
                    n.setdefault(i, set()).add(x)
        live.append(s)
    for s in spots:
        arms = []
        for i, ks in s["at"].items():
            P = runs[i]
            for k in ks:
                n = int(k)
                if k == n:
                    for j in (n - 1, n + 1):
                        if 0 <= j < len(P):
                            arms.append((i, _unit(_sub(P[j], P[n])), math.dist(P[j], P[n]), n if n in (0, len(P) - 1) else None))
                else:
                    for j in (n, n + 1):
                        arms.append((i, _unit(_sub(P[j], P[n] if j > n else P[n + 1])), math.dist(P[j], s["p"]), None))
        s["arms"] = arms
    return spots


def _name(deg):
    return next((f"{n} degree elbow" for n in (90, 45, 22.5, 60, 30) if abs(deg - n) < 4), f"{round(deg)} degree elbow")


class System:
    """Every run of a model, joined: fittings by run, trims for the drawing, open ends."""

    def __init__(self, runs):
        """runs: {id: {"P": points, "s": part(), "fam": family(), "level": id}}"""
        self.runs = runs
        self.fit = {i: [] for i in runs}         # run: [{k, p, size, ...}]
        self.extra, self.square, self.open = {i: [] for i in runs}, set(), []
        self.up = {i: i for i in runs}           # runs joined to each other lead to the same one: piece()
        by = {}
        for i, r in runs.items():
            by.setdefault(r["fam"], {})[i] = r["P"]
        for fam, rs in by.items():
            for n in _nodes(rs):
                self._join(fam, n)

    def piece(self, i):
        while self.up[i] != i:
            i = self.up[i]
        return i

    def _join(self, fam, node):
        p, R = node["p"], self.runs
        for a in node["arms"][1:]:
            self.up[self.piece(a[0])] = self.piece(node["arms"][0][0])
        arms = []
        for a in node["arms"]:                   # two runs drawn over each other count once, at the larger size
            k = next((k for k, b in enumerate(arms) if _dot(a[1], b[1]) > .999), None)
            if k is None:
                arms.append(a)
            elif R[a[0]]["s"]["w"] > R[arms[k][0]]["s"]["w"]:
                arms[k] = a
        size = lambda a: R[a[0]]["s"]
        area = lambda a: size(a)["w"] * size(a)["d"]
        if not arms:
            return
        if len(arms) == 1:
            if any(math.dist(p, q) < TOL for q in R[arms[0][0]].get("shut") or ()):
                return
            self.open.append({"fam": fam, "run": arms[0][0], "end": arms[0][3], "p": p, "u": arms[0][1], "level": R[arms[0][0]]["level"]})
            return
        ends = [a for a in arms if a[3] is not None]
        big = max(arms, key=area)
        if len(arms) == 2:
            a, b = arms
            deg = 180 - math.degrees(_turn(a[1], b[1]))
            same = abs(size(a)["w"] - size(b)["w"]) < .01 and abs(size(a)["d"] - size(b)["d"]) < .01 and size(a)["round"] == size(b)["round"]
            low, high = sorted((a, b), key=area)
            if deg > 4 and not (size(a).get("flex") or size(b).get("flex")):       # flex bends without a fitting
                own = a[0] if a[0] == b[0] else (ends[-1][0] if ends else a[0])
                self.fit[own].append({"k": _name(deg), "p": p, "size": size(big)["name"], "deg": deg})
                if a[0] != b[0] and a[3] is not None and b[3] is not None:       # drawn as one bend, by the run that owns it
                    self.extra[own].append(("bend", p, a, b))
            if not same:
                kind = "transition" if fam[0] == "duct" else "reducer"
                self.fit[low[0]].append({"k": kind, "p": p, "size": f"{size(high)['name']} to {size(low)['name']}"})
                if deg <= 4 and low[3] is not None:
                    self.extra[low[0]].append(("loft", p, high, low))
            return
        own = min(ends or arms, key=area)
        for a in arms:
            self.square.add((a[0], tuple(round(x, 3) for x in p)))
        if len(arms) == 3:
            opp = min(((x, y) for k, x in enumerate(arms) for y in arms[k + 1:]), key=lambda q: _dot(q[0][1], q[1][1]))
            side = next(a for a in arms if a is not opp[0] and a is not opp[1])
            straight = _dot(opp[0][1], opp[1][1]) < -.98
            slant = straight and abs(_dot(side[1], opp[0][1])) > .3
            k = "wye" if slant else "tee" if fam[0] != "duct" else "takeoff" if area(side) < .9 * area(big) else "tee"
            if straight and side[3] is not None:
                own = side
            self.fit[own[0]].append({"k": k, "p": p, "size": f"{size(big)['name']} with {size(side)['name']} branch" if size(side)["name"] != size(big)["name"] else size(big)["name"]})
            low, high = sorted(opp, key=area)
            if area(low) < .9 * area(high):      # the main steps down past the branch
                self.fit[low[0]].append({"k": "transition" if fam[0] == "duct" else "reducer", "p": p, "size": f"{size(high)['name']} to {size(low)['name']}"})
                if low[3] is not None:
                    self.extra[low[0]].append(("loft", p, high, low))
        else:
            self.fit[own[0]].append({"k": "cross" if len(arms) == 4 else f"{len(arms)}-way joint", "p": p, "size": size(big)["name"]})
            for k, x in enumerate(arms):         # a main that steps down past a cross
                for y in arms[k + 1:]:
                    low, high = sorted((x, y), key=area)
                    if _dot(x[1], y[1]) < -.98 and area(low) < .9 * area(high):
                        self.fit[low[0]].append({"k": "transition" if fam[0] == "duct" else "reducer", "p": p, "size": f"{size(high)['name']} to {size(low)['name']}"})
        self.extra[own[0]].append(("hub", p, arms, big))

    def nearest(self, fam, level, p, reach):
        """The closest point on a level run of a system: (distance in plan, run, point), or None."""
        best = None
        for i, r in self.runs.items():
            if r["fam"] != fam or r["level"] != level:
                continue
            for a, b in zip(r["P"], r["P"][1:]):
                L = math.dist(a[:2], b[:2])
                if L < .05:
                    continue
                t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L / L))
                q = tuple(a[k] + (b[k] - a[k]) * t for k in range(3))
                d = math.dist(q[:2], p[:2])
                if d <= reach and (best is None or d < best[0] - 1e-6):
                    best = (d, i, q)
        return best


# ---------------------------------------------------------------- solids
def section(s, grow=0.0):
    w, d = s["w"] + grow, s["d"] + grow
    return G.circle(0, 0, w / 2, 12) if s["round"] else [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]


def _frame(u, hint=None):
    """The across and up directions of a run going along u: across is level, and a riser takes them from the piece it joins."""
    h = math.hypot(u[0], u[1])
    if h > 1e-6:
        side = (u[1] / h, -u[0] / h, 0.0)
    elif hint:
        side = hint
    else:
        side = (1.0, 0.0, 0.0)
    return side, _x(side, u)


def _skin(rings, round_, ends=(True, True)):
    """A closed solid through rings of points, and the lines to draw on it."""
    m, e, n = [], [], len(rings[0])
    for A, B in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            m += G.quad(A[i], B[i], B[j], A[j])
            if not round_:
                e += [*A[i], *B[i]]
    A, B = rings[0], rings[-1]
    for i in range(1, n - 1):
        m += [*A[0], *A[i], *A[i + 1], *B[0], *B[i + 1], *B[i]]
    for r, on in zip((A, B), ends):
        if on:
            for i in range(n):
                e += [*r[i], *r[(i + 1) % n]]
    if G.mesh_volume(m) < 0:
        m = [v for t in range(0, len(m), 9) for v in (*m[t:t + 3], *m[t + 6:t + 9], *m[t + 3:t + 6])]
    return m, e


def _ring(o, side, up, sec):
    return [tuple(o[i] + side[i] * a + up[i] * b for i in range(3)) for a, b in sec]


def _stick(a, b, s, hint=None, grow=0.0, ends=(True, True)):
    side, up = _frame(_unit(_sub(b, a)), hint)
    sec = section(s, grow)
    return _skin([_ring(a, side, up, sec), _ring(b, side, up, sec)], s["round"], ends)


def _radius(s, u, v):
    across = s["d"] if not s["round"] and abs(u[2] - v[2]) > .1 else s["w"]
    return across * (1.5 if s["round"] else 1.0), across


def _takeoff(s, u, v, room):
    """How far a bend starts from its corner, and its center line radius: (0, 0) for a square corner."""
    th = _turn(u, v)
    if th < math.radians(4) or th > math.radians(176):
        return 0.0, 0.0
    R, across = _radius(s, u, v)
    k = math.tan(th / 2)
    c = min(R * k, room)
    return (c, c / k) if c / k > across * .55 else (0.0, 0.0)


def _bend(p, u, v, c, R, s, hint=None):
    """An elbow at p, from direction u to direction v."""
    axis = _unit(_x(u, v))
    th = _turn(u, v)
    a = _on(p, u, -c)
    o = _on(a, _x(axis, u), R)                      # the center it turns about
    level = u if math.hypot(u[0], u[1]) > 1e-6 else None
    side, up = _frame(u, hint) if level else (None, None)
    if side is None:                                # out of a riser: take the frame of the level leg back to here
        s2, u2 = _frame(v)
        side, up = _spin(s2, axis, -th), _spin(u2, axis, -th)
    n = max(2, math.ceil(th / STEP))
    sec, rings = section(s), []
    for i in range(n + 1):
        f = th * i / n
        q = _spin(_sub(a, o), axis, f)
        rings.append(_ring((o[0] + q[0], o[1] + q[1], o[2] + q[2]), _spin(side, axis, f), _spin(up, axis, f), sec))
    return _skin(rings, s["round"])


def _even(s, n=24):
    """A section as n points by angle, so that a round one and a flat-sided one can be joined."""
    out = []
    for i in range(n):
        a = 2 * math.pi * (i + .5) / n
        c, q = math.cos(a), math.sin(a)
        r = s["w"] / 2 if s["round"] else min(s["w"] / 2 / max(abs(c), 1e-9), s["d"] / 2 / max(abs(q), 1e-9))
        out.append((r * c, r * q))
    return out


def _loft(p, u, a, b, L, hint=None):
    side, up = _frame(u, hint)
    A, B = (section(a), section(b)) if a["round"] == b["round"] else (_even(a), _even(b))
    return _skin([_ring(p, side, up, A), _ring(_on(p, u, L), side, up, B)], a["round"] or b["round"])


def _hint(P, k):
    """Across, for a riser: from the nearest piece of the run that is not one."""
    for j in sorted(range(len(P) - 1), key=lambda j: abs(j - k)):
        u = _unit(_sub(P[j + 1], P[j]))
        if math.hypot(u[0], u[1]) > 1e-6:
            return _frame(u)[0]
    return None


def draw(net, i):
    """(mesh, lines, mesh of the fittings, their lines) of one run with the fittings it owns."""
    r = net.runs[i]
    P, s = r["P"], r["s"]
    m, e, fm, fe = [], [], [], []

    def put(x, fitting=False):
        (fm if fitting else m).extend(x[0])
        (fe if fitting else e).extend(x[1])
    last = len(P) - 1
    cut = [[0.0, 0.0] for _ in P]            # what a fitting takes at each corner: from the piece before, and from the piece after
    L = [math.dist(a, b) for a, b in zip(P, P[1:])]
    for k in range(1, last):
        if (i, tuple(round(x, 3) for x in P[k])) in net.square:
            continue
        u, v = _unit(_sub(P[k], P[k - 1])), _unit(_sub(P[k + 1], P[k]))
        c, R = _takeoff(s, u, v, .48 * min(L[k - 1], L[k]))
        if c:
            cut[k] = [c, c]
            put(_bend(P[k], u, v, c, R, s, _hint(P, k)))
        else:                                # a square corner: both pieces run past it
            g = 0.0 if _turn(u, v) < .07 else -s["w"] / 2 * (.4 if s["round"] else 1)
            cut[k] = [g, g]
    step = lambda hi, lo: min(max(.5, 1.5 * abs(net.runs[hi[0]]["s"]["w"] - s["w"])), .45 * lo[2])
    for x in net.extra[i]:
        if x[0] == "bend":
            _, p, a, b = x
            sb = max((net.runs[q[0]]["s"] for q in (a, b)), key=lambda q: q["w"] * q["d"])
            u, v = tuple(-q for q in a[1]), b[1]
            c, R = _takeoff(sb, u, v, .48 * min(a[2], b[2]))
            if c:
                put(_bend(p, u, v, c, R, sb))
        elif x[0] == "loft":
            put(_loft(x[1], x[3][1], net.runs[x[2][0]]["s"], s, step(x[2], x[3])), True)
        elif s["round"] and r["fam"][0] == "pipe":
            _, p, arms, big = x
            for a in arms:
                sa = net.runs[a[0]]["s"]
                put(_stick(p, _on(p, a[1], min(sa["w"] * 1.3 + net.runs[big[0]]["s"]["w"] * .5, .4 * a[2])), sa, None, sa["w"] * .22), True)
    for own in sorted(r["ends"]):            # an end that a shared bend or a step in size takes room from
        for x in net.extra[own]:
            if x[0] == "bend":
                _, p, a, b = x
                sb = max((net.runs[q[0]]["s"] for q in (a, b)), key=lambda q: q["w"] * q["d"])
                c, _ = _takeoff(sb, tuple(-q for q in a[1]), b[1], .48 * min(a[2], b[2]))
                c = c or -s["w"] / 2
                for q in (a, b):
                    if q[0] == i and q[3] is not None:
                        cut[q[3]][0 if q[3] else 1] = c
            elif x[0] == "loft" and x[3][0] == i:
                _, p, hi, lo = x
                cut[lo[3]][0 if lo[3] else 1] = step(hi, lo)
    for k in range(last):
        u = _unit(_sub(P[k + 1], P[k]))
        a, b = _on(P[k], u, cut[k][1]), _on(P[k + 1], u, -cut[k + 1][0])
        if _dot(_sub(b, a), u) > .01:
            put(_stick(a, b, s, _hint(P, k)))
    return m, e, fm, fe


def touch(net):
    """Which runs share a fitting, so that drawing one looks only at those."""
    for r in net.runs.values():
        r["ends"] = set()
    for own, xs in net.extra.items():
        for x in xs:
            for a in (x[2], x[3]) if x[0] != "hub" else ():
                net.runs[a[0]]["ends"].add(own)
    return net


def drop(q, p, top, dia):
    """The pipe or flex from a run down (or up) to a head or an outlet: over from the run, then to it."""
    s = {"w": dia / 12, "d": dia / 12, "round": True}
    m, e, L = [], [], 0.0
    c = (p[0], p[1], q[2])
    for a, b in ((q, c), (c, (p[0], p[1], top))):
        if math.dist(a, b) > .05:
            x = _stick(a, b, s)
            m += x[0]
            e += x[1]
            L += math.dist(a, b)
    return m, e, L


def risers(P):
    out = []
    for a, b in zip(P, P[1:]):
        if abs(a[2] - b[2]) > .05 and math.dist(a[:2], b[:2]) < .05:
            out.append([round(a[0], 3), round(a[1], 3), round(min(a[2], b[2]), 3), round(max(a[2], b[2]), 3)])
    return out


def tally(fits):
    out = {}
    for f in fits:
        out[f["k"]] = out.get(f["k"], 0) + 1
    return out


# ---------------------------------------------------------------- sprinkler heads in a room
def layout(poly, cover=225, space=15, table="light"):
    """Heads at even spacing over a room: at most `space` apart and half that from a wall, and none asked to cover more than
    `cover` SF. Returns (rows of points along the longer side, spacing along a row, spacing between rows)."""
    i = max(range(len(poly)), key=lambda k: math.dist(poly[k - 1], poly[k]))
    a = math.atan2(poly[i][1] - poly[i - 1][1], poly[i][0] - poly[i - 1][0])
    c, s = math.cos(-a), math.sin(-a)
    Q = [(x * c - y * s, x * s + y * c) for x, y in poly]
    x0, y0, x1, y1 = min(p[0] for p in Q), min(p[1] for p in Q), max(p[0] for p in Q), max(p[1] for p in Q)
    W, H = x1 - x0, y1 - y0
    best = None
    for ny in range(max(1, math.ceil(H / space - 1e-6)), max(1, math.ceil(H / space - 1e-6)) + 40):
        nx = max(1, math.ceil(max(W / space, W * H / ny / cover) - 1e-6))
        if min(W / nx if nx > 1 else 99, H / ny if ny > 1 else 99) < NEAR and best:
            break
        if best is None or nx * ny < best[0]:
            best = (nx * ny, nx, ny)
    _, nx, ny = best
    back = lambda x, y: [round(x * c + y * s, 3), round(-x * s + y * c, 3)]
    rows = []
    for j in range(ny):
        y = y0 + (j + .5) * H / ny
        row = []
        for k in range(nx):
            x = x0 + (k + .5) * W / nx
            if G.inside((x, y), Q):
                row.append((x, y))
                continue
            got = [(x + a * W / nx / 9, y + b * H / ny / 9) for a in range(-4, 5) for b in range(-4, 5)]     # a corner cuts this cell: the head goes to what is left of it
            got = [q for q in got if G.inside(q, Q)]
            if len(got) > 8:
                row.append(min(got, key=lambda q: (abs(q[1] - y) > .01, math.dist(q, (x, y)))))
        if row:
            rows.append([back(*p) for p in row])
    if not rows:
        return [], 0, 0
    return rows, W / nx, H / ny


def feed_size(n, table="light"):
    k = 1 if table == "light" else 2
    return next(r[0] for r in FEEDS if n <= r[k])


def fill(poly, head, pipe, level, z, table="light", cover=None, space=None, pipes=True):
    """Everything to add for one room: heads, a branch along each row and a main across the rows, each stepped to the number of
    heads past it. Sizes come from a table of heads fed; a designer's calculation can change them."""
    cov, sp = cover or HAZARDS[table][1], space or HAZARDS[table][2]
    rows, dx, dy = layout(poly, cov, sp, table)
    els = [{"kind": "item", "type": head["id"], "level": level, "p": p, "rot": 0, "cover": cov} for r in rows for p in r]
    if not pipes or not pipe:
        return els, dx, dy
    names = {round(x["feeds"], 2): x["n"] for x in pipe.get("sizes") or [] if x.get("feeds")}

    def size(n):
        want = feed_size(n, table)
        return next((names[k] for k in sorted(names) if k >= want - .01), names[max(names)] if names else None)

    def run(P, sz):
        if math.dist(*P) > .05:
            els.append({"kind": "pipe", "type": pipe["id"], "level": level, "path": P, "z": z, **({"size": sz} if sz else {})})

    def stepped(P, n):                   # P from the far end toward the supply, n heads fed at each stretch
        at, k = P[0], 0
        for j in range(1, len(P)):
            if j == len(P) - 1 or size(n[j]) != size(n[j - 1]):
                run([at, P[j]], size(n[j - 1]))
                at = P[j]
    if len(rows) == 1:
        r = rows[0]
        stepped(r, list(range(1, len(r) + 1)))
        return els, dx, dy
    far = [p for r in rows for p in r]
    u = _unit((*[b - a for a, b in zip(rows[0][0], rows[0][-1])], 0)) if len(rows[0]) > 1 else (1.0, 0.0, 0.0)
    along = lambda p: p[0] * u[0] + p[1] * u[1]
    lo, hi = min(map(along, far)), max(map(along, far))
    long = max(rows, key=len)
    n = len(long)
    t = along(long[n // 2]) - (dx / 2 if n > 1 else 0)            # the main runs between the middle heads
    cross = []
    for r in rows:
        k = t - along(r[0])
        c = [round(r[0][0] + u[0] * k, 3), round(r[0][1] + u[1] * k, 3)]
        cross.append((c, len(r)))
        left, right = [p for p in r if along(p) < t - .01], [p for p in reversed(r) if along(p) > t + .01]
        for side in (left, right):
            if side:
                stepped([*side, c], list(range(1, len(side) + 1)) + [len(side)])
    fed, tot = [], 0
    for c, k in cross:
        tot += k
        fed.append(tot)
    stepped([c for c, _ in cross], fed)
    return els, dx, dy
