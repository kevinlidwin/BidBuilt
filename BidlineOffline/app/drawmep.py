"""The electrical circuits and the plumbing of a building that BidLine lays out, and the sheets that show them.

add() puts real objects in the model: pipes for cold water, hot water, waste and vents, the boxes and valves they need, and the
outlets for equipment. They are priced by the same rule as everything else in the model, so what the sheets count is what the
estimate counts. circuits() works out which devices share a circuit from the model as it stands, so an outlet that a person adds
or takes away is on the next print. The sheets are drawn from the same objects.

The runs are found by bimlayout.route(): a main, branches square to it and a tap to each fixture. All of it is laid out by rule for
a first estimate. A plumber and an electrician have to design and size the real systems, and every sheet says so.

Lengths are feet."""
import math
import re

import bim
import bimlayout as L
import bimroof
import drawair
import fitout
import restaurant

G = bim.G
SIZES = (("1/2 in", .625), ("3/4 in", .875), ("1 in", 1.125))
_t = lambda id_, kind, name, color, cost, **k: {"id": id_, "kind": kind, "name": name, "color": color, "cost": cost, **k}
_pex = lambda id_, name, color, sys_: _t(id_, "pipe", name, color, [["PL-PEX", "length", 1]], dia=.875, sys=sys_, size="3/4 in", sizes=[{"n": n, "dia": d, "cost": [["PL-PEX", "length", 1]]} for n, d in SIZES])
BOTH = [
    _t("DG-IBOX", "item", "Ice maker box with valve", "#F4F6F7", [["PL-WASHBOX", "count", 1]], w=.5, d=.3, h=.5, z=2.5, sys="Plumbing"),
    _t("DG-SHUT", "item", "Main water shutoff valve", "#C9CED1", [["PL-VALVE", "count", 1]], w=.4, d=.4, h=.4, z=1.5, sys="Plumbing"),
    _t("DG-CO", "item", "Cleanout to grade", "#4F8A4B", [["PL-CO", "count", 1]], w=.5, d=.5, h=.1, z=0, sys="Plumbing"),
    _t("DG-VTR", "item", "Vent through the roof, 3 in, with flashing", "#93B78F", [["PL-VTR", "count", 1]], w=.3, d=.3, h=.1, z=9, sys="Plumbing"),
]
HOUSE = [
    _pex("DG-PEX-CW", "Cold water, PEX", "#5B9BE0", "Cold water"), _pex("DG-PEX-HW", "Hot water, PEX", "#E07366", "Hot water"),
    _t("DG-WBOX", "item", "Washer box, hot, cold and drain", "#F4F6F7", [["PL-WASHBOX", "count", 1]], w=.8, d=.3, h=.7, z=3.2, sys="Plumbing"),
    _t("DG-HB", "item", "Hose bibb, frost-free", "#C9CED1", [["PL-HB", "count", 1]], w=.4, d=.4, h=.4, z=1.5, sys="Plumbing"),
    _t("DG-240", "item", "240 V outlet or disconnect, own circuit", "#D9903C", [["EL-240", "count", 1]], w=.4, d=.25, h=.4, z=1.3, sys="Power"),
    _t("DG-APPL", "item", "120 V appliance connection, own circuit", "#E3A24A", [["EL-RES-APPL", "count", 1]], w=.35, d=.2, h=.4, z=1.3, sys="Power"),
]
FITOUT = [_t("DG-WHS", "item", "Water heater, small electric, on a shelf", "#C9CED2", [["PL-WH", "count", 1]], w=1.5, d=1.5, h=1.5, z=6.5, sys="Plumbing")]
# in a house these library objects cost what a house pays
HOME = {"I-WC": "PL-WC-TANK", "I-LAV": "PL-LAV-RES", "I-SINK": "PL-KSINK"}

# fixture: (short name, tag, cold, hot, drain units, smallest drain, supply height, drain height)
FIX = {"wc": ("WC", "P-1", .7, 0.0), "lav": ("LAV", "P-2", 1.75, 1.5), "tub": ("TUB", "P-3", 2.4, 0.0), "shower": ("SHR", "P-4", 3.8, 0.0), "sink": ("SINK", "P-5", 1.75, 1.3), "washer": ("WASH", "P-6", 3.3, 3.0),
       "ice": ("ICE", "P-7", 2.6, None), "hose": ("HB", "P-8", 1.6, None), "mop": ("SS", "P-9", 3.0, 0.0), "fountain": ("DF", "P-10", 2.4, 1.6), "heater": ("WH", "P-11", None, None),
       "hand": ("HS", "P-12", 1.75, 1.5), "three": ("3C", "P-13", 3.2, 1.1), "prep": ("PS", "P-14", 3.2, None), "dish": ("DW", "P-15", 1.5, None), "floorsink": ("FS", "P-16", None, 0.0)}
UNITS = {r[0]: (r[2], r[3]) for r in L.FIXTURES}
UNITS = {"lav": UNITS["lav"], "tub": UNITS["shower"], "shower": UNITS["shower"], "sink": UNITS["sink"], "mop": UNITS["sink"], "washer": ((3, 3, 3, 2),) * 2, "ice": ((.5, 0, 0, 0),) * 2,
         "wc": (UNITS["wc"][0], (5, 0, 4, 3)),                         # a tank, in a shop too: no flush valves are drawn
         "hose": ((2.5, 0, 0, 0),) * 2, "fountain": ((.5, 0, 1, 2),) * 2,
         # a prep sink and a dishwasher empty into a floor sink, not into the drain itself
         "hand": ((1.5, 1.5, 1, 2),) * 2, "three": ((3, 3, 3, 2),) * 2, "prep": ((3, 3, 0, 0),) * 2, "dish": ((0, 4, 0, 0),) * 2, "floorsink": ((0, 0, 4, 3),) * 2}
GREASY = ("three", "floorsink")                                       # drains of a kitchen that go through the grease interceptor


def fixture(t):
    """Which plumbing fixture an object type is, or None."""
    own = {"DG-WBOX": "washer", "DG-IBOX": "ice", "DG-HB": "hose", "FT-MOP": "mop", "FT-DF": "fountain", "DG-WHS": "heater", "RS-WH": "heater", "RS-HAND": "hand", "RS-3C": "three", "RS-PREP": "prep", "RS-DISH": "dish", "RS-FS": "floorsink"}.get(t["id"])
    if own or t["kind"] != "item" or t["id"] in ("DG-SHUT", "DG-CO", "DG-VTR", "RS-GI", "RS-ICE"):
        return own
    k = L.fixture(t)
    return "tub" if k == "shower" and re.search("tub", t["name"], re.I) else k if k in FIX else None


# ---------------------------------------------------------------- the objects
class Mep:
    def __init__(self, m, house):
        self.m, self.house = m, house
        m["types"] += [dict(t) for t in BOTH + (HOUSE if house else FITOUT)]
        if house:
            lib = {t["id"]: t for t in bim.library()["types"]}
            m["types"] += [{**lib[i], "cost": [[c, "count", 1]]} for i, c in HOME.items()]
        c = self.c = bim.clean(m)
        self.sol = bim.solve(c, geometry=False)
        self.T = bim.types_of(c)
        self.E = {e["id"]: e for e in c["els"]}
        self.lv = sorted(c["levels"], key=lambda l: l["elev"])
        self.z = {l["id"]: l["elev"] for l in self.lv}
        rooms = {s["level"] for s in self.sol["spaces"]}
        self.main = [l["id"] for l in self.lv if l["id"] in rooms and l["elev"] > -1]
        self.below = next((l["id"] for l in self.lv if l["elev"] < -4), None)
        self.n, self.faces, self.lids = 0, {}, None
        ext = [e for e in c["els"] if e["kind"] == "wall" and self.T[e["type"]].get("ext") and e["level"] == self.main[0] and float(e.get("base") or 0) > -2]
        P = [p for e in ext for p in self.sol["els"][e["id"]]["plan"]["poly"]]
        self.box = (min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P))
        self.ext = [e for e in ext if e["type"] != "DG-PARTY"]      # nothing goes out through a wall shared with the next home
        self.row = len(self.ext) < len(ext)

    def again(self, solve=True):
        """Reads the model once more, with what was added to it. solve=False: only pipes and ducts are new, no rooms or walls."""
        self.c = bim.clean(self.m)
        self.T = bim.types_of(self.c)
        self.E = {e["id"]: e for e in self.c["els"]}
        if solve:
            self.sol = bim.solve(self.c, geometry=False)

    def add(self, kind, typ, **kw):
        self.n += 1
        e = {"id": f"p{self.n}", "kind": kind, "type": typ, **kw}
        self.m["els"].append(e)
        return e

    def item(self, typ, level, p, rot=0, **kw):
        return self.add("item", typ, level=level, p=[round(p[0], 3), round(p[1], 3)], rot=round(rot % 360, 1), **kw)

    def items(self, level=None):
        return [e for e in self.c["els"] if e["kind"] == "item" and (level is None or e["level"] == level)]

    def back(self, e, along=0.0, off=0.0):
        """A point behind an object, `along` its width from the middle, `off` past its back."""
        d = e.get("d") or self.T[e["type"]]["d"]
        r = math.radians(e.get("rot") or 0)
        y = d / 2 + off
        return (e["p"][0] + along * math.cos(r) - y * math.sin(r), e["p"][1] + along * math.sin(r) + y * math.cos(r))

    def near_wall(self, e, reach=2.5):
        """The wall behind an object: a point on its face, or the object's own back where there is none."""
        r = math.radians(e.get("rot") or 0)
        n = (-math.sin(r), math.cos(r))
        a = e["p"]
        best = None
        for w in self.c["els"]:
            if w["kind"] != "wall" or w["level"] != e["level"]:
                continue
            q = self.sol["els"][w["id"]]["plan"]["poly"]
            for v, less in ((n, 0), ((-n[0], -n[1]), 6), ((n[1], -n[0]), 6), ((-n[1], n[0]), 6)):      # behind it if there is one there
                for t in range(1, int((reach + 1.5) * 10)):
                    if G.inside((a[0] + v[0] * t / 10, a[1] + v[1] * t / 10), q):
                        if best is None or t + less < best[0]:
                            best = (t + less, (a[0] + v[0] * (t - 1) / 10, a[1] + v[1] * (t - 1) / 10))
                        break
        return best[1] if best else self.back(e)

    def openings(self, level, lo=None):
        return [r["plan"] for i, r in self.sol["els"].items() if r["kind"] in ("door", "window") and self.E[self.E[i]["host"]]["level"] == level]

    def outer(self, want, room=1.0, under=0.0):
        """The place on the outside face of the main floor nearest to a point, clear of doors and windows: (point, angle).
        under: a window with its sill above this height does not count."""
        key = (room, under) if under else room
        if key not in self.faces:                                     # the walls and openings stay as they are, so look once
            z = self.z[self.main[0]] + under
            gaps = [r["plan"] for i, r in self.sol["els"].items() if r["kind"] in ("door", "window") and self.E[self.E[i]["host"]]["level"] == self.main[0] and not (under and r["z"][0] > z)]
            S = [s["poly"] for s in self.sol["spaces"] if s["level"] == self.main[0]]
            self.faces[key] = out = []
            for e in self.ext:
                a, b = e["a"], e["b"]
                LL = math.dist(a, b)
                if LL < 3:
                    continue
                u = ((b[0] - a[0]) / LL, (b[1] - a[1]) / LL)
                t = self.T[e["type"]]["thick"] / 24
                for v in ((-u[1], u[0]), (u[1], -u[0])):
                    for j in range(3, int(LL * 2) - 2):
                        q = (a[0] + u[0] * j / 2, a[1] + u[1] * j / 2)
                        if any(G.inside((q[0] + v[0] * 1.2, q[1] + v[1] * 1.2), p) for p in S) or any(math.dist(q, g["c"]) < g["w"] / 2 + room for g in gaps):
                            continue
                        out.append(((q[0] + v[0] * (t + .15), q[1] + v[1] * (t + .15)), math.degrees(math.atan2(u[1], u[0]))))
        return min(self.faces[key], key=lambda f: math.dist(f[0], want), default=(want, 0))

    def through(self, p, levels, shun=(), reach=16.0):
        """The place nearest to p where an inside wall stands on every one of these levels, clear of the doors: where a pipe can
        go up from floor to floor. p itself where there is none."""
        walls = {l: [e for e in self.c["els"] if e["kind"] == "wall" and e["level"] == l and not self.T[e["type"]].get("ext")] for l in levels}
        gaps = {l: self.openings(l) for l in levels}

        def on(q, l):
            for e in walls[l]:
                a, b = e["a"], e["b"]
                LL = math.dist(a, b) or 1
                t = ((q[0] - a[0]) * (b[0] - a[0]) + (q[1] - a[1]) * (b[1] - a[1])) / LL
                if .3 < t < LL - .3 and abs((q[0] - a[0]) * (b[1] - a[1]) - (q[1] - a[1]) * (b[0] - a[0])) / LL < .1:
                    return all(math.dist(q, g["c"]) > g["w"] / 2 + .4 for g in gaps[l])
            return False
        best = None
        for e in walls[levels[0]]:
            a, b = e["a"], e["b"]
            LL = math.dist(a, b)
            for j in range(1, int(LL * 4)):
                q = (a[0] + (b[0] - a[0]) * j / 4 / LL, a[1] + (b[1] - a[1]) * j / 4 / LL)
                d = math.dist(q, p) + 8 * any(r[1] - .4 < q[1] < r[3] + .4 for r in shun)      # level with the stair, pipes would have to cross it
                if d < reach and (best is None or d < best[0]) and all(on(q, l) for l in levels):
                    best = (d, q)
        return best[1] if best else tuple(p)

    def outline(self, level):
        return [s["poly"] for s in self.sol.get("shells") or [] if s.get("level") == level]

    def roof(self, p):
        """The height of the roof over a point."""
        if self.lids is None:
            self.lids = [q for e in self.c["els"] if e["kind"] == "roof" for q in bimroof.surface(e, self.T[e["type"]], self.z[e["level"]] + float(e.get("offset") or 0)).faces]
        return max((k[0] * p[0] + k[1] * p[1] + k[2] for part, k in self.lids if G.inside(p, part)), default=self.lv[-1]["elev"])

    def cover(self, p, h):
        """The height of the roof over a point at height h, which can be a lower roof beside the house, under the edge of the upper one."""
        top = self.roof(p)
        low = [z for z in (k[0] * p[0] + k[1] * p[1] + k[2] for part, k in self.lids if G.inside(p, part)) if top - 5 > z > h - 1]
        return min(low, default=top)

    def clear_of_roof(self, p, z, reach=9.0):
        """The place nearest to p, toward the ridge, where the roof is as high as z, or the highest one within reach."""
        far = p
        for n in range(int(reach * 4) + 1):
            q = max(((p[0] + n / 4 * math.cos(j * math.pi / 8), p[1] + n / 4 * math.sin(j * math.pi / 8)) for j in range(16 if n else 1)), key=lambda q: round(self.roof(q), 4))
            if self.roof(q) >= z:
                return (round(q[0], 3), round(q[1], 3))
            far = max(far, q, key=self.roof)
        return (round(far[0], 3), round(far[1], 3))

    def avoid(self, level, floor, steps=False):
        """Where pipes in or under a floor should not go: over a stair, and along a wall that stands right under them. Rectangles."""
        out = []
        for e in self.c["els"]:
            if e["kind"] == "floor" and e["level"] == floor:
                out += [(min(p[0] for p in h), min(p[1] for p in h), max(p[0] for p in h), max(p[1] for p in h)) for h in e.get("holes") or []]
            if steps and e["kind"] == "floor" and e["type"] == "DG-STOOP" and level == self.main[0]:                    # the landing outside a door
                out.append((min(p[0] for p in e["poly"]) - .3, min(p[1] for p in e["poly"]), max(p[0] for p in e["poly"]) + .3, max(p[1] for p in e["poly"])))
            if e["kind"] == "column" and e["level"] == self.below and level == floor == self.main[0]:
                out.append((e["p"][0] - .45, e["p"][1] - .45, e["p"][0] + .45, e["p"][1] + .45))
            if e["kind"] == "wall" and e["level"] == self.below and level == floor == self.main[0]:
                (ax, ay), (bx, by) = e["a"], e["b"]
                t = self.T[e["type"]]["thick"] / 24 + .15
                out.append((min(ax, bx) - (t if abs(ax - bx) < .1 else -1), min(ay, by) - (t if abs(ay - by) < .1 else -1), max(ax, bx) + (t if abs(ax - bx) < .1 else -1), max(ay, by) + (t if abs(ay - by) < .1 else -1)))
        return out

    def route(self, P, load, start, outline, weigh, avoid, slide, tol=1.5):
        """bimlayout's tree of a main and branches, with places to stay away from. slide: the start may move sideways with the
        main, as a drain may leave the house anywhere along a wall. Returns (tree, start)."""
        def bad(a, b):
            x0, x1, y0, y1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
            near = [r for r in avoid if r[0] < x1 and x0 < r[2] and r[1] < y1 and y0 < r[3] or x0 == x1 and r[0] < x0 < r[2] and r[1] < y1 and y0 < r[3] or y0 == y1 and r[1] < y0 < r[3] and r[0] < x1 and x0 < r[2]]
            if not near:
                return 0.0
            n = max(1, int(math.dist(a, b) / .5))
            Q = [(a[0] + (b[0] - a[0]) * (j + .5) / n, a[1] + (b[1] - a[1]) * (j + .5) / n) for j in range(n)]
            return math.dist(a, b) / n * sum(any(r[0] < q[0] < r[2] and r[1] < q[1] < r[3] for r in near) for q in Q)
        best = None
        for axis in (1,) if slide else (0, 1):
            V = sorted(p[1 - axis] for p in P)
            mid = [(x + y) / 2 for x, y in zip(V, V[1:]) if y - x > tol]
            near = [r[j] + s for r in avoid for j, s in ((1 - axis, -.35), (3 - axis, .35))]
            for c in sorted({round(x, 2) for x in [start[1 - axis], V[len(V) // 2], sum(V) / len(V), *V, *mid, *near]}):
                if abs(c - start[1 - axis]) < .06:                    # the main leaves right from the start
                    c = start[1 - axis]
                at = (c, start[1]) if slide else tuple(start)
                t = L._tree(P, load, at, axis, c, tol)
                cost = 0.0
                for a, b, g, k in t:
                    w = weigh(sum(load[i] for i in g))
                    if best and cost >= best[0]:
                        break
                    cost += w * (math.dist(a, b) * (3.0 if k == "main" and not slide and L._outside(a, b, outline) > 1 else 1.0) + (4.0 * L._outside(a, b, outline) if k != "tap" else 0) + 40.0 * bad(a, b))
                if best is None or cost < best[0] - 1e-6:
                    best = (cost, t, at)
        return best[1], best[2]

    # ------------ one system on one level
    def lay(self, typ, level, start, z0, came, targets, kind, slope=0.0, first=None, avoid=(), slide=False):
        """Pipes from `start` to every target at height z0 over the level, rising by `slope` a foot away from the start. came: the
        height the start comes from, or None. targets: [{p, z, load, least}]. Returns the height reached at each target."""
        if not targets:
            return []
        t = {x["id"]: x for x in bim.types_of(self.m).values()}[typ]
        P = [tuple(x["p"]) for x in targets]
        load = [x["load"] for x in targets]
        size = (lambda g: kind(sum(load[i] for i in g))) if callable(kind) else (lambda g: L.listed(t, max(targets[i]["least"] for i in g) if kind == "vent" else L.pipe_size(kind, sum(load[i] for i in g), False, max(targets[i]["least"] for i in g))))
        tree, start = self.route(P, load, start, self.outline(level), lambda q: 1.0 + .5 * math.log1p(q), avoid, slide)
        self.start = start
        key = lambda p: (round(p[0], 2), round(p[1], 2))
        far = {key(start): 0.0}
        for a, b, *_ in tree:
            far.setdefault(key(b), far.get(key(a), 0.0) + math.dist(a, b))
        zat = lambda p: round(z0 + slope * far.get(key(p), 0.0), 3)
        r3 = lambda p: [round(p[0], 3), round(p[1], 3)]
        base = {"level": level}
        end = [[*r3(start), zat(start)]]
        if came is not None and abs(came - zat(start)) > .05:
            end = [[*r3(start), round(came, 3)]]
            self.add("pipe", typ, **base, size=first or size(range(len(P))), path=[r3(start)] * 2, zs=[round(came, 3), zat(start)], z=round(came, 3), shut=end)
            end = []
        line = []
        for a, b, g, k in tree:                                       # straight pieces of one size become one run
            if k == "tap" or math.dist(a, b) < .02:
                continue
            u, s = ((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)), size(g)
            got = next((r for r in line if r["s"] == s and key(r["b"]) == key(a) and r["u"][0] * u[0] + r["u"][1] * u[1] > .999), None)
            if got:
                got["b"] = b
            else:
                line.append({"a": a, "b": b, "u": u, "s": s})
        for r in line:
            zs = [zat(r["a"]), zat(r["b"])]
            shut = end if end and key(r["a"]) == key(start) else []
            end = [] if shut else end
            self.add("pipe", typ, **base, size=r["s"], path=[r3(r["a"]), r3(r["b"])], zs=zs, z=zs[0], shut=shut)
        out = [z0] * len(P)
        for a, b, g, k in tree:                                       # over to each fixture, then up or down to it
            if k != "tap":
                continue
            x = targets[g[0]]
            out[g[0]] = zat(a)
            path, zs = [r3(a)], [zat(a)]
            if math.dist(a, b) > .06:
                path.append(r3(b))
                zs.append(zat(a))
            if x["z"] is not None and abs(x["z"] - zat(a)) > .06:
                path.append(path[-1])
                zs.append(round(x["z"], 3))
            if len(path) > 1:
                shut = [[*path[-1], zs[-1]]] if x["z"] is not None else []
                if end and key(a) == key(start):
                    shut, end = shut + end, []
                self.add("pipe", typ, **base, size=size(g), path=path, zs=zs, z=zs[0], shut=shut, **({"mark": x["mark"]} if x.get("mark") else {}))
        return out


def add(m, house=True, fire=None, gas=False, heads=False):
    """Puts the equipment outlets and the whole plumbing system in a model that has its rooms, fixtures and outlets."""
    k = Mep(m, house)
    k.gas = gas and house                                             # a furnace, and pipe to what burns gas
    drawair.units(k)
    k.again()
    equipment(k)
    k.again()
    plumbing(k)
    k.again()
    food = not house and restaurant.is_one(e["type"] for e in k.items())
    if k.gas or food:
        import drawgas
    if k.gas:
        drawgas.add(k)
        k.again()
    if food:                                                          # the hood, its fans and makeup air, and the gas pipe
        restaurant.systems(k)
    drawair.ducts(k)
    if k.gas or food and getattr(k, "gasload", None):
        drawgas.sizes(k)
    if fire:                                                          # sprinklers, for a store or an office in a building that has them
        import drawfire
        drawfire.add(k, fire)
    if house and k.below:
        import drawbelow
        drawbelow.posts(k)
        drawbelow.soffits(k)
    if house and heads:                                               # sprinklers for a home, once the lights, ducts and boxes are in place
        import drawhomefire
        drawhomefire.add(k)
    if house:                                                         # the panel carries the arc-fault breakers of its circuits
        c = bim.clean(m)
        n = sum(r["arc"] for r in circuits(c, bim.solve(c, geometry=False))["rows"])
        for t in m["types"]:
            if t["id"] == "DG-PANEL":
                t["cost"] = [["EL-SERV-RES", "count", 1], ["EL-AFCI", "count", n]]


def equipment(k):
    """What needs an outlet of its own, and the boxes and valves of the water system."""
    for e in k.items():
        y, lv, rot = e["type"], e["level"], e.get("rot") or 0
        n = k.T[y]["name"].lower()
        r = math.radians(rot)
        u = (math.cos(r), math.sin(r))
        at = lambda p, s: (p[0] + u[0] * s, p[1] + u[1] * s)
        big = "DG-APPL" if k.gas else "DG-240"                        # what burns gas needs only a plain outlet
        if k.house:
            if y in ("DG-RANGE", "DG-DRY"):
                k.item(big, lv, k.near_wall(e), rot, mark="Range" if y == "DG-RANGE" else "Dryer")
                if y == "DG-RANGE":
                    k.item("DG-APPL", lv, at(k.near_wall(e), .7), rot, z=6.0, mark="Range hood")
            elif y == "DG-REF":
                w = k.near_wall(e)
                k.item("DG-APPL", lv, at(w, -.5), rot, mark="Refrigerator")
                k.item("DG-IBOX", lv, at(w, .6), rot)
            elif y == "DG-DW":
                k.item("DG-APPL", lv, k.near_wall(e), rot, mark="Dishwasher and disposer")
            elif y == "DG-WASH":
                w = k.near_wall(e)
                k.item("DG-WBOX", lv, at(w, -.35), rot)
                k.item("DG-GFCI", lv, at(w, .75), rot)
            elif y == "I-WH":
                k.item(big, lv, (e["p"][0] - 1.25, e["p"][1] + .3), 90, z=4.5, mark="Water heater")
            elif y in ("DG-AHU", "DG-AHA"):
                k.item(big, lv, (e["p"][0], e["p"][1] + .3), 0, z=round(float(e.get("z") or 0) + (4.5 if y == "DG-AHU" else 1.8), 3), mark=e.get("mark") or "Air handler")
        elif y == "FT-REF":
            k.item("DG-IBOX", lv, at(k.near_wall(e), .8), rot)
    if k.house:
        for e in k.items():
            if e["type"] in ("DG-OUT", "DG-MINO"):
                p, rot = k.outer(e["p"], .6 if k.row else 1.0)
                k.item("DG-240", k.main[0], p, rot, z=4.0, mark=e.get("mark") or "Outdoor unit")
        sink = next((e for e in k.items() if e["type"] == "I-SINK"), None)
        spots = [((sink["p"][0] if sink else k.box[2]) , k.box[3] + 3), ((k.box[0] + k.box[2]) / 2, k.box[1] - 3)]
        for want in spots:
            p, rot = k.outer(want, .6 if k.row else 1.0)
            k.item("DG-HB", k.main[0], p, rot)
        return
    if restaurant.is_one(e["type"] for e in k.items()):
        restaurant.equipment(k)
        return
    mop = next((e for e in k.items() if e["type"] == "FT-MOP"), None)
    at = mop["p"] if mop else None
    if not at:                                                        # no janitor's room: over the ceiling of a restroom
        wc = next((e for e in k.items() if e["type"] == "I-WC"), None)
        at = k.back(wc, 0, -2.4) if wc else ((k.box[0] + k.box[2]) / 2, k.box[3] - 4)
    k.item("DG-WHS", k.main[0], at, 0, **({} if mop else {"z": 10.2}))
    k.item("FT-JBOX", k.main[0], (at[0], at[1] - 1.1), 0, z=8.0 if mop else 10.0)


def _cross(a, b, p, q):
    """Whether a run passes over or under a beam's line, a little past its ends too."""
    i = 0 if abs(p[0] - q[0]) < .1 else 1
    lo, hi = sorted((p[1 - i], q[1 - i]))
    return min(a[i], b[i]) < p[i] + .4 and max(a[i], b[i]) > p[i] - .4 and max(a[1 - i], b[1 - i]) > lo - .5 and min(a[1 - i], b[1 - i]) < hi + .5


def plumbing(k):
    house, lo, top = k.house, k.main[0], k.main[-1]
    col = 0 if house else 1
    cw, hw, san, vent = ("DG-PEX-CW", "DG-PEX-HW", "P-SAN-PVC", "P-VENT-PVC") if house else ("P-CU-CW", "P-CU-HW", "P-SAN-PVC", "P-VENT-PVC")
    F = {}
    heater, trap = None, next((e for e in k.items() if e["type"] == "RS-GI"), None)
    for e in k.items():
        f = fixture(k.T[e["type"]])
        if f == "heater":
            heater = e
        elif f:
            w = k.T[e["type"]]["w"] if not e.get("w") else e["w"]
            _, _, zs, zd = FIX[f]
            c, h, d, least = UNITS[f][col]
            p = k.near_wall(e) if f not in ("hose", "washer", "ice") else tuple(e["p"])
            r = math.radians(e.get("rot") or 0)
            u = (math.cos(r), math.sin(r))
            q = p
            if f in ("tub", "shower") and w > 3.5:                    # the valve and the drain are at the end by the inside wall
                def shut_in(s):
                    x = (e["p"][0] + s * u[0] * (w / 2 + .2), e["p"][1] + s * u[1] * (w / 2 + .2))
                    return min(math.dist(x, (min(max(x[0], a[0]), b[0]), min(max(x[1], a[1]), b[1]))) for w_ in k.c["els"] if w_["kind"] == "wall" and w_["level"] == e["level"] for a, b in [[(min(w_["a"][i], w_["b"][i]) for i in (0, 1)), (max(w_["a"][i], w_["b"][i]) for i in (0, 1))]] for a, b in [(tuple(a), tuple(b))])
                gap = {s: shut_in(s) for s in (1, -1)}
                x = (k.box[0] + k.box[2]) / 2, (k.box[1] + k.box[3]) / 2
                s = min((1, -1), key=lambda s: (round(max(0, gap[s] - .5), 1), math.dist(x, (e["p"][0] + s * u[0] * w / 2, e["p"][1] + s * u[1] * w / 2))))
                p = (e["p"][0] + s * u[0] * (w / 2 + .1), e["p"][1] + s * u[1] * (w / 2 + .1))
                q = (e["p"][0] + s * u[0] * (w / 2 - .5), e["p"][1] + s * u[1] * (w / 2 - .5))
                u = (-u[1], u[0])
            elif f == "wc":
                q = k.back(e, 0, -1.0)
            elif f in ("shower", "mop", "floorsink"):
                q = tuple(e["p"])
            F.setdefault(e["level"], []).append({"f": f, "p": p, "q": q, "u": u, "cold": c, "hot": h, "drain": d, "least": least, "zs": zs, "zd": zd, "e": e})
    if not F or not heater:
        return
    off = lambda x, s: (x["p"][0] + x["u"][0] * s, x["p"][1] + x["u"][1] * s)
    two = len(k.main) > 1
    rise = k.z[top] - k.z[lo]
    plate = (k.z[k.lv[-1]["id"]] - k.z[top]) if house else 9.0        # the ceiling over the top floor
    attic = plate + (.95 if house else 2.3)
    # heights over each level's own floor: cold, hot
    if two:
        plane = {top: (-.36, -.24), lo: (9.2, 9.32)}
    else:
        plane = {top: (plate + .2, plate + .35) if house else (10.4, 10.7)}
    if k.below:
        plane[lo] = (-.62, -.48)
    well = k.avoid(top, top) if two else []                             # the stair opening in the second floor
    under = k.avoid(lo, lo) if k.below else well
    hz = heater["level"]
    hr = float(heater["z"] if heater.get("z") is not None else k.T[heater["type"]].get("z") or 0) + k.T[heater["type"]]["h"]
    # ---- water: in beside the heater, up to the pipes of the first floor, and on up in a wall both floors have
    hp = heater["p"]
    box = k.box
    if house:
        home = next((s["poly"] for s in k.sol["spaces"] if s["level"] == hz and G.inside(hp, s["poly"])), None)
        spots = [(hp[0] + dx, hp[1] + dy) for dx, dy in ((1.45, .55), (-1.45, .55), (1.45, -.55), (-1.45, -.55), (.55, -1.45), (-.55, 1.45), (0, -1.45), (0, 1.45))]
        S = next((q for q in spots if not home or G.inside(q, home)), spots[0])      # in the room the heater stands in
        k.item("DG-SHUT", hz, S)
        came = .2 + k.z[hz] - k.z[lo]
    else:
        S = (min(max(hp[0] + (1.6 if hp[0] < (box[0] + box[2]) / 2 else -1.6), box[0] + 1), box[2] - 1), box[3] - .9)
        k.item("DG-SHUT", hz, S, z=9.6)
        came = plane[lo][0] - .8
    ups = [x for x in F.get(top, []) if two]
    cen = lambda X, key: (sum(x["p"][0] * x[key] for x in X) / (sum(x[key] for x in X) or 1), sum(x["p"][1] * x[key] for x in X) / (sum(x[key] for x in X) or 1))
    R = k.through(cen([x for x in ups if x["f"] != "washer"] or ups, "cold"), [lo, top], well) if ups else None
    r2 = lambda s: (R[0] + s * (0 if on_x else .25), R[1] + s * (.25 if on_x else 0))
    if R:                                                             # the hot riser stands beside the cold one in the same wall
        on_x = any(w["kind"] == "wall" and w["level"] == lo and abs(w["a"][0] - w["b"][0]) < .1 and abs(R[0] - w["a"][0]) < .1 and min(w["a"][1], w["b"][1]) < R[1] < max(w["a"][1], w["b"][1]) for w in k.c["els"])
    cellar = [{**x, "zs": x["zs"] + k.z[k.below] - k.z[lo]} for x in F.get(k.below, [])] if k.below else []      # a finished basement hangs on the same pipes
    for j, (typ, sysn, s) in enumerate(((cw, "cold", -.22), (hw, "hot", .22))):
        z = plane[lo][j]
        T = [{"p": off(x, s), "z": x["zs"], "load": x[sysn], "least": 0, "mark": FIX[x["f"]][0]} for x in F.get(lo, []) + cellar if x[sysn]]
        if R:
            T.append({"p": r2(s), "z": None, "load": sum(x[sysn] for x in ups), "least": .75})
        k.lay(typ, lo, S if j == 0 else (hp[0] - .25, hp[1]), z, came if j == 0 else hr + k.z[hz] - k.z[lo], T, sysn, avoid=under)
        if R:
            k.lay(typ, top, r2(s), plane[top][j], z - rise, [{"p": off(x, s), "z": x["zs"], "load": x[sysn], "least": 0, "mark": FIX[x["f"]][0]} for x in ups if x[sysn]], sysn, avoid=well)
    # the heater tees off the service beside it
    tee = 6.6 if house else round(came + .3, 3)
    a, b, c = ([round(v, 3) for v in q] for q in (S, (hp[0] + .25, S[1]), (hp[0] + .25, hp[1])))
    k.add("pipe", cw, level=hz, size="1 in" if heater["type"] == "RS-WH" else "3/4 in", path=[a, b, c, c], zs=[tee, tee, tee, round(hr, 3)], z=tee, shut=[[*c, round(hr, 3)]], mark="WH")
    # ---- waste: a tree for each group upstairs, each to a stack in a wall both floors have, and one under the first floor
    drained = {lv: [x for x in v if x["drain"]] for lv, v in F.items()}
    groups = []
    for x in drained.get(top, []) if two else []:
        near = [g for g in groups if any(math.dist(x["q"], y["q"]) < 9 for y in g)]
        groups = [g for g in groups if g not in near] + [[x] + [y for g in near for y in g]]
    stacks = []
    for g in groups:
        c = (sum(x["q"][0] * x["drain"] for x in g) / sum(x["drain"] for x in g), sum(x["q"][1] * x["drain"] for x in g) / sum(x["drain"] for x in g))
        stacks.append({"g": g, "p": k.through(c, [lo, top], well), "load": sum(x["drain"] for x in g), "least": max(x["least"] for x in g)})
    beams = [e for e in k.c["els"] if e["kind"] == "beam" and e["level"] == lo] if k.below else []
    JOG = -.8                                                         # in the joist space, where a drop steps off the beam under its wall

    def clear(p):
        """p, or a place beside the beam under it."""
        for b in beams:
            i = 0 if abs(b["a"][0] - b["b"][0]) < .1 else 1
            d = p[i] - b["a"][i]
            if abs(d) < .6:
                return tuple(b["a"][i] + (.65 if d >= 0 else -.65) if j == i else p[j] for j in (0, 1))
        return tuple(p)
    T = [{"at": x["q"], "z": x["zd"] + .05, "load": x["drain"], "least": x["least"], "mark": FIX[x["f"]][0]} for x in drained.get(lo, []) if not trap or x["f"] not in GREASY] + [{"at": s["p"], "z": None, "load": s["load"], "least": s["least"]} for s in stacks]
    fat = [x for x in drained.get(lo, []) if x["f"] in GREASY] if trap else []
    if fat:                                                           # the kitchen's own drains meet in the interceptor
        T.append({"at": tuple(trap["p"]), "z": None, "load": sum(x["drain"] for x in fat), "least": 4})
    for t in T:
        t["p"] = clear(t["at"])
        t["top"] = t["z"]
        if t["p"] != tuple(t["at"]):
            t["z"], t["name"] = JOG, t.pop("mark", None)
    if not T:
        return
    big = max(T, key=lambda t: t["load"])["p"]
    if house:
        start = (big[0], box[1] - 4.0 if box[1] > -1 else -4.0)
    else:
        start = (big[0], box[3] - 1.6)
    reach = max(abs(t["p"][0] - start[0]) + abs(t["p"][1] - start[1]) for t in T)
    deep = .55 if not k.below else 1.05 + .3
    z0 = -deep - L.SLOPE * reach - .15
    if fat:                                                           # low enough for the pipes that fall toward the interceptor
        z0 -= .4 + L.SLOPE * max(abs(x["q"][0] - trap["p"][0]) + abs(x["q"][1] - trap["p"][1]) for x in fat)
    if k.below:                                                       # under the steel beam it has to cross
        if beams:
            z0 = min(z0, min(k.sol["els"][b["id"]]["z"][0] for b in beams) - k.z[lo] - .25 - L.SLOPE * max(abs(b["a"][0] - start[0]) + max(abs(b["a"][1] - start[1]), abs(b["b"][1] - start[1])) for b in beams))
    got = k.lay(san, lo, start, round(z0, 3), None, T, "waste", L.SLOPE, avoid=k.avoid(lo, lo, True) if k.below else [], slide=house)
    for _ in range(12):                                               # lower while a run that crosses a beam would touch it
        mine = [e for e in k.m["els"] if e["kind"] == "pipe" and e["type"] == san]
        foul = any(max(e["zs"][:2]) + .2 > k.sol["els"][b["id"]]["z"][0] - k.z[lo] and _cross(e["path"][0], e["path"][1], b["a"], b["b"]) for e in mine for b in beams)
        if not foul:
            break
        k.m["els"] = [e for e in k.m["els"] if e not in mine]
        z0 -= .1
        got = k.lay(san, lo, start, round(z0, 3), None, T, "waste", L.SLOPE, avoid=k.avoid(lo, lo, True) if k.below else [], slide=house)
    for t in T:
        if t["p"] != tuple(t["at"]):
            a, b = ([round(v, 3) for v in q] for q in (t["p"], t["at"]))
            up = t["top"] is not None
            k.add("pipe", san, level=lo, size=L.listed(k.T[san], max(t["least"], 2)), path=[a, b, b] if up else [a, b], zs=[JOG, JOG, round(t["top"], 3)] if up else [JOG, JOG], z=JOG, shut=[[*b, round(t["top"], 3)]] if up else [], **({"mark": t["name"]} if up else {}))
    start = k.start
    if fat:
        P = tuple(trap["p"])
        z = got[-1] + .35
        k.add("pipe", san, level=lo, size="4 in", path=[[round(v, 3) for v in P]] * 2, zs=[round(got[-1], 3), round(z, 3)], z=round(got[-1], 3))
        k.lay("RS-GWASTE", lo, P, round(z, 3), None, [{"p": x["q"], "z": x["zd"] + .05, "load": x["drain"], "least": x["least"], "mark": FIX[x["f"]][0]} for x in fat], "waste", L.SLOPE)
        k.start = start
    if cellar:
        import drawbelow
        drawbelow.waste(k, F[k.below], beams, start, san, JOG, FIX)
    k.item("DG-CO", lo, (start[0] + (.6 if house else .8), start[1] + (.8 if house else 0)))
    for s, t, z in zip(stacks, T[len(T) - len(stacks):], got[len(T) - len(stacks):]):
        z = JOG if t["p"] != tuple(t["at"]) else z
        k.lay(san, top, s["p"], -.72, z - rise, [{"p": x["q"], "z": x["zd"] + .05, "load": x["drain"], "least": x["least"], "mark": FIX[x["f"]][0]} for x in s["g"]], "waste", L.SLOPE, "3 in" if s["least"] >= 3 else None, avoid=well)
    # ---- vents: basins, sinks and washers; a water closet or tub by a basin shares its vent
    def vents(X):
        dry = [x for x in X if x["f"] in ("lav", "sink", "washer", "fountain", "mop", "hand", "three")]
        return dry + [x for x in X if x not in dry and not any(math.dist(x["q"], y["q"]) < 9 for y in dry)]
    target = lambda x: {"p": x["p"] if x["f"] not in ("tub", "shower") else x["p"], "z": x["zd"] + .05 if x["f"] in ("lav", "sink", "washer", "fountain", "hand", "three") else .3, "load": 1, "least": 2, "mark": FIX[x["f"]][0]}
    A = [target(x) for x in vents(drained.get(top, []))]
    A += [{"p": s["p"], "z": -.72, "load": 2, "least": 2} for s in stacks]
    low = vents(drained.get(lo, [])) if two else []
    if low:
        V = k.through((sum(x["p"][0] for x in low) / len(low), sum(x["p"][1] for x in low) / len(low)), [lo, top])
        if any(math.dist(V, s["p"]) < .6 for s in stacks):            # beside the stack, not on it
            V = k.through((V[0] + 1.2, V[1] + 1.2), [lo, top])
        k.lay(vent, lo, V, 9.45, attic + rise, [target(x) for x in low], "vent", first="2 in", avoid=well)
        A.append({"p": V, "z": None, "load": 2, "least": 2})
    if cellar:                                                        # the basement bath and its pump
        X = [x for x in F[k.below] if x["f"] == "lav"]
        pit = next(e for e in k.items(k.below) if e["type"] == "DG-EJECT")
        down = k.z[k.below] - k.z[lo]
        V = k.through(X[0]["p"], [lo, top] if two else [lo])
        if any(math.dist(V, a["p"]) < .7 for a in A) or low and math.dist(V, A[-1]["p"]) < 1:
            V = k.through((V[0] + 1.5, V[1] + 1.5), [lo, top] if two else [lo])
        k.lay(vent, lo, V, -.36, attic + rise if two else attic, [{**target(x), "z": x["zd"] + .05 + down} for x in X] + [{"p": pit["p"], "z": down + .1, "load": 2, "least": 2, "mark": "Sewage pump"}], "vent", first="2 in", avoid=under)
        A.append({"p": V, "z": None, "load": 2, "least": 2})
    s = max(stacks, key=lambda s: s["load"])["p"] if stacks else max(vents(drained[top]), key=lambda x: sum(y["drain"] for y in drained[top] if math.dist(x["q"], y["q"]) < 9))["p"]
    out = (s[0], s[1])
    mid = (box[1] + box[3]) / 2
    if house and abs(s[1] - mid) > 4:                                 # through the back slope or away from the eave
        out = (s[0], s[1] + (2.0 if s[1] < mid else -2.0))
    z = (k.roof(out) if house else fitout.TOP) + 1.0
    k.lay(vent, top, out, attic, z - k.z[top], A, "vent", first="3 in")
    k.item("DG-VTR", top, out, z=round(z - 1.0 - k.z[top], 3))


# ---------------------------------------------------------------- the circuits
SYM = {"DG-RECEP": "r", "DG-GFCI": "g", "DG-SW": "s", "DG-LIGHT": "l", "DG-WLIGHT": "w", "DG-SMOKE": "a", "DG-SMCO": "c", "DG-FAN": "f", "DG-PANEL": "p", "DG-240": "v", "DG-HEAT": "b", "DG-APPL": "q", "I-RECEP": "r", "I-SWITCH": "s", "I-DOWN": "l",
       "I-TROFFER": "t", "I-PANEL": "p", "I-FADEV": "a", "FT-JBOX": "j", "FT-EXIT": "x", "FT-EM": "e"}
BESIDE = "Outside the door"                                           # the mark of a switch that works the lights of the small room next to it
SPACES = (20, 30, 40, 42, 60, 84)


def _near(E, ids, p, level, reach=99):
    got = [(math.dist(E[i]["p"], p), i) for i in ids if E[i]["level"] == level]
    return min(got)[1] if got and min(got)[0] < reach else None


def circuits(m, sol):
    """{"of": {device: circuit number as printed}, "rows": the panel's circuits, "legs": [[switches, lights]], "three": switches that
    work a light from two places, "spaces": panel size}. Devices are grouped by room and level in the usual way for a home or a shop."""
    T, E = bim.types_of(m), {e["id"]: e for e in m["els"]}
    house = not fitout.is_fitout(m)
    home = house and (m.get("use") == "house" or any(e["kind"] == "room" and (e.get("name") or "").startswith(("Bedroom", "Primary bed", "Kitchen")) for e in m["els"]))   # an office building or a warehouse is neither a home nor a fit-out
    lev = {l["id"]: l["elev"] for l in m["levels"]}
    dev = {e["id"]: SYM[e["type"]] for e in m["els"] if e["kind"] == "item" and e["type"] in SYM}
    room = {}
    for i in dev:
        x, y = E[i]["p"]                                              # in the face of a wall it still belongs to the room there
        s = next((s for q in ((x, y), (x + .4, y), (x - .4, y), (x, y + .4), (x, y - .4)) for s in sol["spaces"] if s["level"] == E[i]["level"] and s["room"] and G.inside(q, s["poly"])), None)
        room[i] = (s["room"], E[s["room"]].get("name") or "Room") if s else (None, "Outside" if house else "Suite")
    big = [e for e in m["els"] if e["kind"] == "item" and e["id"] not in dev]

    def near(i, types, d=2.2):
        """The kind of appliance an outlet stands closest to."""
        got = min(((math.dist(e["p"], E[i]["p"]), T[e["type"]]["name"].split(",")[0]) for e in big if e["level"] == E[i]["level"] and e["type"] in types), default=(d, None))
        return got[1] if got[0] < d else None
    rows, used = [], set()

    def put(name, ids, amp, poles=1, arc=False, gfi=False):
        ids = [i for i in ids if i not in used]
        if ids:
            used.update(ids)
            rows.append({"name": name, "ids": ids, "amp": amp, "poles": poles, "arc": bool(arc and home and poles == 1), "gfi": gfi})
    of = lambda *k: [i for i, q in dev.items() if q in k and i not in used]
    plain = lambda n: re.sub(r"\s+\d+$", "", n)

    def label(ids):
        n = list(dict.fromkeys(room[i][1] for i in ids))
        return ", ".join(n[:3]) + (f" and {len(n) - 3} more" if len(n) > 3 else "")

    def pack(ids, most, name, amp, arc, gfi=False):
        """Whole rooms together, up to `most` outlets to a circuit; a room with more is split."""
        by = {}
        for i in sorted(ids, key=lambda i: (lev[E[i]["level"]], str(room[i][0]))):
            by.setdefault((E[i]["level"], room[i][0]), []).append(i)
        ctr = {g: (sum(E[i]["p"][0] for i in v) / len(v), sum(E[i]["p"][1] for i in v) / len(v)) for g, v in by.items()}
        parts = []
        for g, v in by.items():
            n = math.ceil(len(v) / most)
            v = sorted(v, key=lambda i: math.atan2(E[i]["p"][1] - ctr[g][1], E[i]["p"][0] - ctr[g][0]))
            parts += [(g[0], ctr[g], v[len(v) * j // n:len(v) * (j + 1) // n]) for j in range(n)]
        while parts:
            lv, c, v = parts.pop(0)
            while True:                                               # the nearest room on this floor that still fits
                fits = [(math.dist(c, q[1]), j) for j, q in enumerate(parts) if q[0] == lv and len(v) + len(q[2]) <= most]
                if not fits or min(fits)[0] > 30:
                    break
                v = v + parts.pop(min(fits)[1])[2]
            put(f"{name}, {label(v)}", v, amp, arc=arc, gfi=gfi)
    # what has a circuit of its own
    for i in of("v"):                                                 # its mark says what it feeds
        n = E[i].get("mark") or "240 V outlet"
        put(n, [i], {"Range": 50, "Air handler": 60, "Outdoor unit": 40, "Small outdoor unit": 20}.get(re.sub(r" \d$", "", n), 30), 2)
    for i in of("b"):
        put(E[i].get("mark") or "Heater", [i], 15, 2)
    for i in of("q"):
        n = E[i].get("mark") or "Appliance"
        put(n, [i], 20, arc=not n.startswith(("Furnace", "Water heater")), gfi=n.startswith("Dish"))
    if house:
        counter = [i for i in of("g") if room[i][1].startswith("Kitchen") and room[i][0]]
        counter.sort(key=lambda i: (E[i]["p"][1], E[i]["p"][0]))
        for j in (0, 1):
            put(f"Kitchen counter {j + 1}", counter[j::2], 20, arc=True, gfi=True)
        for n, rx, arc in (("Laundry", r"Laundry|Utility", True), ("Garage", r"Garage", False), ("Basement", r"Basement|Mechanical", False), ("Outside", r"Outside", False)):
            put(f"{n} receptacles", [i for i in of("g") if re.match(rx, room[i][1])], 20, arc=arc, gfi=True)
        baths = sorted({room[i] for i in of("g")}, key=lambda r: r[1])
        for r in baths:
            put(f"{r[1]} receptacle", [i for i in of("g") if room[i] == r], 20, gfi=True)
        pack(of("r"), 10, "Receptacles", 15, True)
        put("Smoke and CO alarms", of("a", "c"), 15, arc=True)
        pack(of("l", "w", "f", "t"), 12, "Lights", 15, True)
    else:
        cooks = restaurant.is_one(e["type"] for e in big)
        for i in of("j"):
            if (E[i].get("mark") or "").startswith("RTU-"):
                put(E[i]["mark"], [i], {"3": 25, "5": 35}.get(E[i]["mark"].split(", ")[-1][:1], 60), 3)
        for i in of("j"):
            q = next((v for n, v in restaurant.POWER.items() if (E[i].get("mark") or "").startswith(n)), None)
            if q:                                                     # a kitchen's own, by the name on its box
                put(E[i]["mark"], [i], *q)
        for i in of("j"):
            if near(i, ("DG-WHS", "I-WH"), 1.6):
                put("Water heater", [i], 30, 2)
        sign = [i for i in of("j") if (E[i].get("z") or 0) > 6]
        put("Storefront sign", sign, 20)
        desks = sorted(of("j"), key=lambda i: (round(E[i]["p"][0] / 8), E[i]["p"][1]))
        for j in range(0, len(desks), 2):
            put("Workstations", desks[j:j + 2], 20)
        put("Show window receptacles", [i for i in of("r") if (E[i].get("z") or 0) > 6], 20)
        for i in of("r", "g"):
            a = near(i, ("FT-REF",), 2.0)
            if a and i not in used:
                put("Refrigerator", [i], 20, gfi=dev[i] == "g")
        cash = [i for i in of("r") if near(i, ("FT-CASH",), 3.2)]
        put("Checkout", cash, 20)
        put("Drinking fountain", [i for i in of("g") if near(i, ("FT-DF",), 2.4)], 20, gfi=True)
        put("Restroom receptacles", [i for i in of("g") if room[i][1].startswith("Restroom") or cooks and near(i, ("I-LAV",), 3.0)], 20, gfi=True)
        cook = sorted((i for i in of("g") if room[i][1] == "Kitchen"), key=lambda i: math.atan2(E[i]["p"][1] - E[room[i][0]]["p"][1], E[i]["p"][0] - E[room[i][0]]["p"][0]))
        for j in range(0, len(cook), 4):
            put(f"Kitchen receptacles {j // 4 + 1}", cook[j:j + 4], 20, gfi=True)
        if len(of("g")) > 8:                                          # a clinic has a sink in every exam room
            pack(of("g"), 8, "Counter receptacles", 20, False, True)
        put("Counter receptacles", of("g"), 20, gfi=True)
        pack(of("r"), 8, "Receptacles", 20, False)
        pack(of("t", "l", "f", "x", "e", "w"), 14, "Lights", 20, False)
        put("Alarm devices", of("a", "c"), 20)
    if house and not home:                                            # a rooftop unit placed by hand, with no outlet drawn for it
        taken = {(E[i].get("mark") or "").split(",")[0] for i in dev}
        tops = sorted((e for e in big if "rooftop unit" in T[e["type"]]["name"].lower() and e.get("phase") != "demo"), key=lambda e: (e["p"][1], e["p"][0]))
        for j, e in enumerate(tops, 1):
            nm = next((n for n in (f"RTU-{q}" for q in range(j, 99)) if n not in taken), f"RTU-{j}")
            taken.add(nm)
            tons = re.search(r"([\d.]+) ton", T[e["type"]]["name"])
            put(f"{nm}, {tons[1]} ton rooftop unit" if tons else f"{nm}, rooftop unit", [e["id"]], {"3": 25, "5": 35}.get(tons[1] if tons else "", 60), 3)
    rows.sort(key=lambda r: -r["poles"])                              # wide breakers first, then the rest, left and right in turn
    free, slot = list(range(1, 200)), {}
    for r in rows:
        n = free[0]
        r["no"] = [n + 2 * j for j in range(r["poles"])]
        for x in r["no"]:
            free.remove(x)
            slot[x] = r
        r["at"] = "/".join(str(x) for x in r["no"])
    ref = {i: r["at"] for r in rows for i in r["ids"]}
    # the switches: the lights of their own room, or the nearest ones where a room has no switch of its own
    sw = [i for i, q in dev.items() if q == "s"]
    lit = [i for i, q in dev.items() if q in ("l", "w", "t", "f")]
    has = {room[s][0] for s in sw if E[s].get("mark") != BESIDE}
    dark = {room[i][0] for i in lit if room[i][0]} - has              # lit rooms whose switch stands outside the door
    poly = {s["room"]: (s["level"], s["poly"]) for s in sol["spaces"] if s["room"] in dark}

    def edge(p, P):
        return min(L._apart(p, p, a, b) for a, b in zip(P, P[1:] + P[:1]))
    beside = {}
    for s in sw:
        if E[s].get("mark") == BESIDE:
            got = min(((edge(E[s]["p"], P), q) for q, (lv, P) in poly.items() if lv == E[s]["level"]), default=(9, None))
            if got[0] < 2:
                beside.setdefault(got[1], []).append(s)
    legs = {}
    for i in lit:
        own = tuple(s for s in sw if room[s][0] == room[i][0] and room[i][0] and E[s].get("mark") != BESIDE)
        if not own:                                                   # the one put beside its door, then any
            s = _near(E, beside.get(room[i][0]) or [s for s in sw if E[s].get("mark") != BESIDE] or sw, E[i]["p"], E[i]["level"])
            own = (s,) if s else ()
        if own:
            legs.setdefault(own, []).append(i)
    for own, v in legs.items():
        for s in own:
            ref.setdefault(s, ref.get(v[0], ""))
    used_ = {s for own in legs for s in own}
    for s in sw:                                                      # a switch with no light of its own works with the nearest one
        if s not in used_ and lit:
            i = _near(E, lit, E[s]["p"], E[s]["level"])
            if i:
                ref[s] = ref.get(i, "")
                own = next(o for o, v in legs.items() if i in v) if any(i in v for v in legs.values()) else ()
                v = legs.pop(own, [i])
                legs[own + (s,)] = v
    most = max(slot, default=0)
    return {"of": ref, "rows": rows, "slot": slot, "legs": [[list(o), v] for o, v in legs.items()], "ways": {s: max(len(o) for o in legs if s in o) for s in used_ | {s for o in legs for s in o}}, "spaces": next((n for n in SPACES if n >= most + 2), 84), "room": room, "house": house, "home": home, "dev": dev}


# ---------------------------------------------------------------- on the sheets
SYSTEMS = {"Cold water": ("cold", (.10, .38, .72), "center", "medium"), "Hot water": ("hot", (.78, .20, .14), "dash", "medium"), "Sanitary": ("waste", (.13, .13, .13), None, "heavy"), "Vent": ("vent", (.25, .50, .25), "dash", "medium"), "Grease waste": ("waste", (.55, .38, .10), None, "heavy")}
WATER, DRAIN = ("Cold water", "Hot water"), ("Sanitary", "Vent", "Grease waste")
ROUGH = "All of this is laid out by rule for a first estimate. A plumber and an electrician have to design the real systems."


def one_line(sh, C, x0, y0, x1, y1, D):
    """The power from the street to the panel and on to the large loads, as one line. Drawn from the circuits of the panel
    schedule; nothing in it is sized. Returns False when the sheet has no room for it."""
    k, S = sh.k, sh.S
    big = []
    for no in sorted(C["slot"]):
        r = C["slot"][no]
        if r["no"][0] == no and r["poles"] > 1:
            big.append(r)
    small = sum(1 for no, r in C["slot"].items() if r["no"][0] == no and r["poles"] == 1)
    if y0 + 330 * k > y1:
        return False
    house = C["house"]
    sh.text(x0, y0 + S["head"] * k * .5, "ONE-LINE DIAGRAM", S["head"], True)
    sh.text(x0 + 190 * k, y0 + S["head"] * k * .5, "Not to scale. Nothing here is sized: the electrician and the power company size it.", S["small"], color=D.MID)
    y = y0 + S["head"] * k * 1.35
    sh.line((x0, y), (x1, y), "medium")
    by = y + 62 * k                                                   # the line from the street
    x = x0 + 40 * k
    dash = None if house else "dash"
    sh.circle((x, by), 13 * k, "medium", dash=dash)                   # the power company's transformer: two rings
    sh.circle((x + 15 * k, by), 13 * k, "medium", dash=dash)
    sh.text(x + 7 * k, by + 30 * k, "POWER COMPANY", S["small"], True, anchor="m")
    sh.text(x + 7 * k, by + 42 * k, "transformer" + ("" if house else ", existing"), S["small"], anchor="m")
    mx = x + 150 * k
    sh.line((x + 28 * k, by), (mx - 14 * k, by), "medium", dash=dash)
    sh.circle((mx, by), 14 * k, "medium", dash=dash)
    sh.text(mx, by, "M", S["note"], True, anchor="m")
    sh.text(mx, by + 30 * k, "METER", S["small"], True, anchor="m")
    sh.text(mx, by + 42 * k, "outside, where the power company wants it" if house else "existing, to verify", S["small"], anchor="m")
    px = mx + 200 * k
    sh.line((mx + 14 * k, by), (px - 46 * k, by), "medium", dash=dash)
    sh.text((mx + px) / 2 - 16 * k, by - 10 * k, "SERVICE CONDUCTORS" if house else "EXISTING FEEDER", S["small"], anchor="m")
    bx = px - 30 * k                                                  # the main breaker: a gap with an arc over it
    sh.line((px - 46 * k, by), (bx - 8 * k, by), "medium")
    sh.path([(bx - 8 * k, by), (bx - 4 * k, by - 7 * k), (bx + 4 * k, by - 7 * k), (bx + 8 * k, by)], "medium")
    sh.line((bx + 8 * k, by), (px, by), "medium")
    home = C.get("home", house)
    amps = "200 A" if home else "225 A"
    sh.text(bx, by - 16 * k, "MAIN " + amps, S["small"], True, anchor="m")
    n = len(big) + 1
    step = min(120 * k, (x1 - px - 30 * k) / max(n, 1))
    bus = px + step * n
    sh.line((px, by), (bus, by), 2.6)                                 # the bus of the panel
    sh.rect(px - 60 * k, by - 30 * k, bus + 14 * k, by + 16 * k, "thin", color=D.MID)
    sh.text(px - 56 * k, by - 40 * k, ("LOAD CENTER LP, 120/240 V, 1 PHASE, 3 WIRE" if home else "PANEL P-1, 120/208 V, 3 PHASE, 4 WIRE") + f", {C['spaces']} SPACES", S["small"], True)
    gx = px - 52 * k                                                  # the ground
    sh.line((gx, by), (gx, by + 46 * k), "medium")
    for j, wd in enumerate((9, 6, 3)):
        sh.line((gx - wd * k, by + (46 + 4 * j) * k), (gx + wd * k, by + (46 + 4 * j) * k), "medium")
    sh.text(gx, by + 66 * k, "GROUND", S["small"], True, anchor="m")
    sh.text(gx, by + 78 * k, "rods and water pipe," if house else "existing, to verify", S["small"], anchor="m")
    if house:
        sh.text(gx, by + 90 * k, "bonded as the code asks", S["small"], anchor="m")
    for j in range(n):
        cx = px + step * (j + .5)
        sh.line((cx, by), (cx, by + 26 * k), "medium")
        sh.path([(cx, by + 26 * k), (cx + 7 * k, by + 30 * k), (cx + 7 * k, by + 38 * k), (cx, by + 42 * k)], "medium")
        sh.line((cx, by + 42 * k), (cx, by + 84 * k), "medium")
        if j < len(big):
            r = big[j]
            sh.text(cx + 12 * k, by + 34 * k, f"{r['amp']} A, {r['poles']} pole", S["small"])
            sh.rect(cx - 9 * k, by + 84 * k, cx + 9 * k, by + 102 * k, "medium")
            lines = sh.wrap(r["name"], step - 10 * k, S["small"])[:2]
            for q, ln in enumerate(lines):
                sh.text(cx, by + (116 + 11 * q) * k, ln, S["small"], q == 0, anchor="m")
            sh.text(cx, by + (116 + 11 * len(lines)) * k, f"circuit {r['no'][0]}", S["small"], color=D.MID, anchor="m")
        else:
            sh.text(cx + 12 * k, by + 34 * k, "15 and 20 A, 1 pole", S["small"])
            sh.text(cx, by + 96 * k, f"{small} branch circuits", S["small"], True, anchor="m")
            sh.text(cx, by + 108 * k, "lights and receptacles,", S["small"], anchor="m")
            sh.text(cx, by + 120 * k, "in the schedule above", S["small"], anchor="m")
    return True


def of(B):
    """The circuits of the building being drawn, worked out once for the set."""
    if not hasattr(B, "circ"):
        B.circ = circuits(B.m, B.sol)
    return B.circ


def pipes(B, level=None):
    return [(B.E[i], r, B.T[r["type"]]["sys"]) for i, r in B.R.items() if r["kind"] == "pipe" and B.T[r["type"]].get("sys") in SYSTEMS and (level is None or r["level"] == level)]


def legs(sh, X, B, l, kinds=None):
    """Dashed curves from each switch to the lights it works."""
    C, k = of(B), sh.k
    P = lambda i: B.E[i]["p"]

    def curve(a, b):
        a, b = X(a), X(b)
        d = math.dist(a, b)
        if d < 4 * k:
            return
        c = ((a[0] + b[0]) / 2 - (b[1] - a[1]) * .14, (a[1] + b[1]) / 2 + (b[0] - a[0]) * .14)
        sh.path([((1 - t) ** 2 * a[0] + 2 * t * (1 - t) * c[0] + t * t * b[0], (1 - t) ** 2 * a[1] + 2 * t * (1 - t) * c[1] + t * t * b[1]) for t in (j / 10 for j in range(11))], "thin", (.45, .45, .45), dash="dash")
    for sw, lit in C["legs"]:
        sw, lit = [i for i in sw if B.E[i]["level"] == l["id"]], [i for i in lit if B.E[i]["level"] == l["id"] and (not kinds or C["dev"][i] in kinds)]
        if not lit:
            continue
        for s in sw:
            curve(P(s), P(min(lit, key=lambda i: math.dist(P(i), P(s)))))
        on, off = lit[:1], lit[1:]
        while off:                                                    # then from light to light, the nearest next
            a, b = min(((a, b) for a in on for b in off), key=lambda q: math.dist(P(q[0]), P(q[1])))
            curve(P(a), P(b))
            on.append(b)
            off.remove(b)


def numbers(sh, X, B, ids):
    """The circuit number beside each device, with the fixture's mark in front of it at a light, and a 3 or 4 on a switch that works
    with others."""
    C, k = of(B), sh.k
    mark = light_marks(B) if sh.S.get("panel_sheet") else {}          # without that sheet there is no schedule to look a mark up in
    for i in ids:
        c, kind = X(B.E[i]["p"]), C["dev"].get(i)
        n = C["ways"].get(i, 1) if kind == "s" else 1
        if n > 1:
            own = max((o for o, _ in C["legs"] if i in o), key=len)
            sh.text(c[0] + 6.5 * k, c[1] + 4.5 * k, "3" if own.index(i) < 2 else "4", 6.5, True, anchor="m", take=False)
        t = C["of"].get(i)
        a = mark.get(B.E[i]["type"])
        if a and kind == "t":
            sh.text(c[0], c[1] - 5.5 * k, a, 7, True, anchor="m", take=False, box=True)
            if t:
                sh.text(c[0], c[1] + 5.5 * k, t, 7, anchor="m", take=False, box=True)
            continue
        t = f"{a}-{t}" if a and t else a or t
        if not t:
            continue
        if kind == "t":
            sh.text(*c, t, 7, anchor="m", take=False, box=True)
            continue
        w = sh.len(t, 6.8) / 2
        sh.put([(c[0] + dx * (10.5 * k + w), c[1] + dy * 13.5 * k) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1))], t, 6.8, color=(.55, .15, .1))


def priced(B, kinds):
    """The estimate lines of the objects on these sheets, as BidLine prices them: [[item, code, quantity, unit]]."""
    names = {t["name"] for t in B.T.values() if kinds(t)}
    out = []
    for r in bim.lines(B.m, B.sol):
        n = r["source"]
        if n in names or any(n.startswith(x + ", ") for x in names if x):
            out.append([n if r["code"] != "EL-AFCI" else "Arc-fault breakers in the load center", r["code"], f"{r['qty']:,.0f}" if r["unit"] == "EA" else f"{r['qty']:,.1f}", r["unit"]])
    return out


ELEC = lambda t: t["kind"] == "item" and (t["id"] in SYM or t["id"] == "FT-DATA")
PLUMB = lambda t: t["kind"] == "pipe" and t.get("sys") in SYSTEMS or t["kind"] == "item" and t.get("sys") == "Plumbing"
PRICED = "Priced from the model"


def pricelist(sh, B, x, y, w, bottom, kinds, D):
    """The table, in the smallest type that lets every line fit."""
    rows = priced(B, kinds)
    size = sh.S["note"]
    while size > 6.5 and sum(max(1, len(sh.wrap(r[0], w * .56 - 7 * sh.k, size))) * size * 1.2 + size * .55 for r in rows) * sh.k > bottom - y - 60 * sh.k:
        size -= .4
    return D.table(sh, x, y, w, PRICED, ["Item", "BidLine code", "Quantity", "Unit"], rows, [5.2, 2.1, 1.3, .8], bottom, size)[0]


def light_marks(B):
    """{light type: its mark in the light fixture schedule}."""
    if not hasattr(B, "lmarks"):
        by = {(r[1], r[5]): r[0] for r in fixtures(B)}
        B.lmarks = {t["id"]: by[key] for t in B.T.values() for c in t.get("cost") or [] for key in [(t["name"], c[0])] if key in by}
    return B.lmarks


def fixtures(B):
    """The light fixtures of the model by type: [mark, name, where it mounts, count, price code]. Counts are the model's own."""
    got = {}
    for i, r in B.R.items():
        if r["kind"] != "item":
            continue
        t = B.T[r["type"]]
        code = next((c[0] for c in t.get("cost") or [] if str(c[0]).startswith("LT-")), None)
        if r["kind"] == "item" and code and B.E[i].get("phase") != "demo":
            got.setdefault(t["id"], [t, code, 0])[2] += 1
    rows = []
    for j, (t, code, n) in enumerate(sorted(got.values(), key=lambda q: (-q[2], q[0]["name"])), 1):
        z, nm = t.get("z") or 0, t["name"].lower()
        how = "Wall or ceiling, as shown" if "exit" in nm else "On the wall" if "wall" in nm or "emergency" in nm else "Recessed in the ceiling" if "troffer" in nm or "downlight" in nm or "recessed" in nm else "On the ceiling" if z > 6.9 else "As shown"
        rows.append([f"L{j}", t["name"], how, str(n), "", code])
    return rows


def fixture_table(sh, B, x, y, w, bottom, D):
    rows = fixtures(B)
    if not rows or y + (len(rows) + 4) * 16 * sh.k > bottom:
        return y
    y, _ = D.table(sh, x, y, w, "Light fixture schedule", ["Mark", "Fixture", "Mounting", "Count", "Lamp, watts and color (from the cut sheet)", "BidLine code"], rows, [.6, 3.4, 2.2, .7, 3.6, 1.4], bottom)
    sh.para(x, y + 8 * sh.k, "Each light on the plans carries its mark and its circuit, as in L1-18. Counts are the model's own and match the estimate. BidLine holds no watts or lumens: the designer or the supplier fills the blank column from the fixture chosen, and the energy code's lighting power is checked from it.", w, sh.S["small"], color=D.MID)
    return y + 30 * sh.k


def panel(sh, B, S, info, l):
    import drawsheets as D
    k, C = sh.k, of(B)
    x0, y0, x1, y1 = sh.area
    right = max(430 * k, (x1 - x0) * .32)
    w = x1 - x0 - right - 26 * k
    n = C["spaces"] // 2
    size = S["note"]
    while size > 6.5 and (n + 4) * size * 1.75 * k > y1 - y0 - 70 * k:
        size -= .3
    rows = []
    for j in range(n):
        q = []
        for no in (2 * j + 1, 2 * j + 2):
            r = C["slot"].get(no)
            first = r and r["no"][0] == no
            v = [r["name"] if first else "  (same circuit)", str(len(r["ids"])) if first else "", f"{r['amp']}/{r['poles']}" if first else "", ("AF " if r["arc"] else "") + ("GF" if r["gfi"] else "") if first else ""] if r else ["Spare space", "", "", ""]
            q.append([str(no), *v] if no % 2 else [str(no), *v])
        rows.append(q[0] + q[1])
    house, home = C["house"], C.get("home", C["house"])
    y, _ = D.table(sh, x0, y0, w, "Load center LP, 200 A, 120/240 V" if home else "Panel P-1, 225 A, 120/208 V" if house else "Panel P-1, 120/208 V", ["No.", "Serves", "Pts", "Amps/poles", "Type"] * 2, rows, [.55, 5, .6, 1.25, .8] * 2, y1, size)
    sh.para(x0, y + 8 * k, "Pts: the devices drawn on the circuit. Amps/poles: breaker. AF: arc-fault protection. GF: ground-fault protection at the breaker or at the first outlet. Numbers match the plans.", w, S["small"])
    drew = one_line(sh, C, x0, y + 34 * k, x0 + w, y1, D)
    fixture_table(sh, B, x0, y + (34 + (285 if drew else 0)) * k, w, y1, D)
    nx = x1 - right
    y = pricelist(sh, B, nx, y0, right, y1 - 235 * k, ELEC, D)
    sh.notes(nx, y + 16 * k, right, "Panel notes", [ROUGH, "The table above holds the same counts as the estimate. Each line covers the device, its box and its branch wiring.",
             *(["The range, dryer, water heater and furnaces burn gas. Each has a plain outlet of its own here, and its gas pipe is on the gas piping sheet." if any(r["type"] == "DG-GMETER" for r in B.R.values()) else "Every appliance is electric. For gas, choose it under Heating, hot water and cooking and draw the set again.", "The breaker for each outdoor unit and each " + ("furnace" if any(r["type"] == "DG-GMETER" for r in B.R.values()) else "air handler") + " comes from its nameplate."] if home else
               ["The panel and its service are new: 225 A at 120/208 V is a placeholder until the electrician's load calculation. The breaker for each rooftop unit and each piece of equipment comes from its nameplate.", "A rooftop unit in the model has a circuit here even though no outlet is drawn for it. Its price covers setting and connecting the unit: add the run from the panel and the disconnect switch if your electrician prices them apart.", "Only the devices placed in the model are on a circuit. Receptacles, exit signs and emergency lights that are not in the model are not in this schedule or in the price."] if house else
               ["The panel is taken as existing or new, 225 A. The feeder and the service are existing and only named in the diagram, to verify. The breaker for each rooftop unit comes from its nameplate.", "Exit signs and emergency lights are on the lighting circuit of their room, ahead of its switch."]),
             "Service size, load calculation, wire sizes and breaker types by the electrician."], bottom=y1)


def _place(sh, box, b, most, D):
    s, label = D.fit(b[2] - b[0], b[3] - b[1], box[2] - box[0], box[3] - box[1] - 40 * sh.k, most)
    return D.View(sh, s, (box[0] + box[2]) / 2 - (b[0] + b[2]) / 2 * s * 72, (box[1] + box[3] - 40 * sh.k) / 2 + (b[1] + b[3]) / 2 * s * 72), label, s


def _sizes(sh, X, runs, color=None):
    """A size on each straight run long enough to carry it, on the side where it covers nothing."""
    k = sh.k
    for e, r, sysn in sorted(runs, key=lambda q: -math.dist(q[0]["path"][0], q[0]["path"][1])):
        a, b = e["path"][0], e["path"][1]
        t = (e.get("size") or "").replace(" in", '"')
        w = sh.len(t, 6.8) + 2 * k
        A, Z = X(a), X(b)
        d = math.dist(A, Z)
        if not t or d < w * 1.3:
            continue
        up = abs(A[0] - Z[0]) < abs(A[1] - Z[1])
        for f in (.5, .35, .65, .2, .8):
            c = (A[0] + (Z[0] - A[0]) * f, A[1] + (Z[1] - A[1]) * f)
            for s in (-1, 1):
                p = (c[0] + s * 6 * k, c[1]) if up else (c[0], c[1] + s * 6 * k)
                h = (3.4 * k, w / 2) if up else (w / 2, 3.4 * k)
                if sh.free((p[0] - h[0], p[1] - h[1], p[0] + h[0], p[1] + h[1]), .5):
                    sh.text(p[0], p[1], t, 6.8, anchor="m", rot=90 if up else 0, color=color or SYSTEMS[sysn][1])
                    break
            else:
                continue
            break


def pipe_view(sh, X, B, l, systems, D, over=None):
    k = sh.k
    D.shell(sh, X, B, l, walls="gray", tags=False)
    for e, r, sysn in pipes(B, over) if over else []:                 # what hangs from the floor above
        if sysn in systems and sum(e.get("zs") or [e["z"]]) / 2 < 0 and math.dist(*e["path"][:2]) > .1:
            sh.line(X(e["path"][0]), X(e["path"][1]), "medium", D.MID, SYSTEMS[sysn][2])
    runs = [q for q in pipes(B, l["id"]) if q[2] in systems]
    marks = []
    for e, r, sysn in runs:
        _, color, dash, pen = SYSTEMS[sysn]
        P = [X(p) for p in e["path"]]
        flat = [P[0]] + [b for a, b in zip(P, P[1:]) if math.dist(a, b) > .5]
        if len(flat) > 1:
            sh.path(flat, pen, color, dash=dash)
            for a, b in zip(flat, flat[1:]):                          # lettering keeps off the lines
                m = max(1, int(math.dist(a, b) / (9 * k)))
                sh.taken += [(p[0] - 1.5 * k, p[1] - 1.5 * k, p[0] + 1.5 * k, p[1] + 1.5 * k) for p in ((a[0] + (b[0] - a[0]) * j / m, a[1] + (b[1] - a[1]) * j / m) for j in range(m + 1))]
        zs = e.get("zs") or [e["z"]] * len(P)
        ends = [q[2] for q in e.get("shut") or []]
        if len(P) == 2 and math.dist(*P) < .5 and any(abs(z - zs[0]) < .01 and not -.1 < z < 9.8 for z in ends):      # a pipe that passes between floors
            if zs[0] > 9.8 and l is B.main[-1]:
                continue                                              # the vent through the roof has its own mark
            sh.circle(P[0], 4.2 * k, "medium", color, fill=D.WHITE)
            sh.taken.append((P[0][0] - 5 * k, P[0][1] - 5 * k, P[0][0] + 5 * k, P[0][1] + 5 * k))
            marks.append((P[0], (e.get("size") or "").replace(" in", '"') + {"Sanitary": " stack", "Vent": " vent up", "Cold water": " CW riser", "Hot water": " HW riser"}[sysn], color))
        elif len(P) > 2 or len(P) == 2 and math.dist(P[-1], P[-2]) < .5:
            sh.circle(P[-1], 2.2 * k, "thin", color, fill=color)
    tags = []
    for i, r in B.on(l):
        if r["kind"] != "item":
            continue
        t = B.T[r["type"]]
        f, c = fixture(t), X(B.E[i]["p"])
        if f in FIX and (systems == WATER or f not in ("ice", "hose", "heater")):
            tags.append((c, FIX[f][1], min(t["w"], t["d"]) * X.p / 2, f in ("tub", "shower")))
        elif t["id"] == "DG-SHUT" and systems == WATER:
            sh.path([(c[0] - 6 * k, c[1] - 4 * k), (c[0] + 6 * k, c[1] + 4 * k), (c[0] + 6 * k, c[1] - 4 * k), (c[0] - 6 * k, c[1] + 4 * k)], "thin", fill=D.WHITE, close=True)
            marks.append((c, "Main shutoff", D.BLACK))
        elif t["id"] == "DG-EJECT" and systems == DRAIN:
            sh.circle(c, .85 * X.p, "medium", fill=D.WHITE)
            marks.append((c, "Sewage pump", D.BLACK))
        elif t["id"] in ("DG-CO", "DG-VTR") and systems == DRAIN:
            sh.circle(c, 5 * k, "medium", fill=D.WHITE)
            sh.taken.append((c[0] - 6 * k, c[1] - 6 * k, c[0] + 6 * k, c[1] + 6 * k))
            marks.append((c, "CO" if t["id"] == "DG-CO" else '3" vent through roof', D.BLACK))
    if systems == DRAIN:                                              # where the building drain leaves
        ends = [(e, p) for e, r, s in runs if s == "Sanitary" and e.get("shut") for p in e["shut"] if p[2] < -.3 and len(e["path"]) == 2 and l is B.main[0]]
        for e, p in ends[:1]:
            c = X(p)
            sh.path([(c[0] - 4 * k, c[1]), (c[0] + 4 * k, c[1]), (c[0], c[1] + (7 if p[1] < e["path"][1][1] else -7) * k)], "thin", fill=D.BLACK, close=True)
            marks.append((c, "To sewer", D.BLACK))
    for c, t, color in marks:
        w = sh.len(t, 7) / 2
        sh.put([(c[0] + dx * (8 * k + w), c[1] + dy * 10 * k) for dx, dy in ((1, -1), (-1, -1), (1, 1), (-1, 1), (1, 0), (-1, 0), (1, 2), (-1, 2), (1, -2), (-1, -2))] + [(c[0], c[1] + 22 * k), (c[0], c[1] - 22 * k)]
               + [(c[0] + dx * (x * k + w), c[1] + dy * k) for x in (24, 44) for dx in (1, -1) for dy in (0, -14, 14, -28, 28, -42, 42)], t, 7, color=color)
    for c, t, h, on in tags:
        if on:                                                        # on the tub itself
            sh.text(*c, t, 7.2, True, anchor="m", box=True)
            continue
        sh.put([(c[0] + dx, c[1] + dy) for q in (h + 9 * k, h * .55, h + 20 * k) for dx, dy in ((0, q), (q, 0), (-q, 0), (0, -q), (q, q), (-q, q), (q, -q), (-q, -q))], t, 7.2, bold=True)
    _sizes(sh, X, [q for q in runs if len(q[0]["path"]) > 1])


def plumbing_plan(sh, B, S, info, l):
    """Water on one plan, waste and vents on another, of one floor."""
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 300 * k
    X1 = x1 - nw
    b = B.box
    pad = 2.5
    exits = [p for e, _, s in pipes(B) if s == "Sanitary" for p in e["path"]]
    past = D.stoops(B, l)
    b = (b[0] - pad, min([b[1] - pad - past.get("bottom", 0)] + [p[1] - 2 for p in exits]), b[2] + pad, max([b[3] + pad + past.get("top", 0), *(p[1] + .5 for i, r in B.on(l) if r["kind"] == "item" and "well" in B.T[r["type"]]["name"].lower() for p in r["plan"]["poly"])] + [p[1] + 2 for p in exits]))
    side = [(x0, y0, (x0 + X1) / 2 - 8 * k, y1), ((x0 + X1) / 2 + 8 * k, y0, X1, y1)]
    pile = [(x0, y0, X1, (y0 + y1) / 2 - 4 * k), (x0, (y0 + y1) / 2 + 4 * k, X1, y1)]
    boxes = max((side, pile), key=lambda q: _place(sh, q[0], b, S["plan_scale"], D)[2])
    below = l in B.below
    over = B.main[0]["id"] if below else None
    for n, (bx, sysn, t) in enumerate(zip(boxes, (WATER, DRAIN), ("Water piping", "Waste and vent piping")), 1):
        X, label, _ = _place(sh, bx, b, S["plan_scale"], D)
        pipe_view(sh, X, B, l, sysn, D, over)
        if not below:
            D.room_names(sh, X, B, l, area=False, color=D.MID)
        sh.view_title(bx[0] + 4 * k, bx[3] - 14 * k, n, t, label)
    nx = X1 + 18 * k
    sh.text(nx, y0 + S["head"] * k * .5, "PIPING LEGEND", S["head"], True)
    y = y0 + S["head"] * k * 1.35
    sh.line((nx, y), (x1, y), "medium")
    y += 14 * k
    text = {"Cold water": "Cold water", "Hot water": "Hot water", "Sanitary": "Waste, below the floor", "Vent": "Vent, above the ceiling", "Grease waste": "Grease waste, to the interceptor"}
    feet = {}
    for e, r, s in pipes(B, l["id"]):
        feet[s] = feet.get(s, 0) + r["q"]["length"]
    for s, (_, color, dash, pen) in SYSTEMS.items():
        if feet.get(s):
            sh.line((nx, y), (nx + 40 * k, y), pen, color, dash)
            sh.text(nx + 50 * k, y, text[s])
            sh.text(x1, y, f"{feet[s]:,.0f} ft", bold=True, anchor="r")
            y += 18 * k
    if over:
        sh.line((nx, y), (nx + 40 * k, y), "thin", D.MID, "dash")
        y = sh.para(nx + 50 * k, y - 6 * k, "Pipes of the first floor overhead, counted on its own sheet", x1 - nx - 50 * k) + 6 * k
    y = sh.para(nx, y - 2 * k, "Feet include the drops and risers of this floor. A dot is a pipe that goes up or down to a fixture, a ring one that passes to another floor.", x1 - nx, S["small"], color=D.MID) + 8 * k
    rows = {}
    for i, r in B.on(l):
        f = fixture(B.T[r["type"]]) if r["kind"] == "item" else None
        if f in FIX:
            q = rows.setdefault(FIX[f][1], [FIX[f][1], B.T[r["type"]]["name"].split(",")[0], 0])
            q[2] += 1
    if rows:
        y, _ = D.table(sh, nx, y, x1 - nx, "Fixtures here", ["Mark", "Fixture", "No."], sorted(rows.values(), key=lambda q: int(q[0][2:])), [1, 3.4, .7], y1)
    sh.notes(nx, y + 14 * k, x1 - nx, "Plumbing notes", _notes(B, l), bottom=y1)


def _notes(B, l):
    house = of(B)["house"]
    n = [ROUGH, "Sizes come from the usual fixture loads. The plumber checks them against the code and the water pressure."]
    import drawhard
    if house and not drawhard.lived_in(B):                             # a clinic, a school, an office building from the modeler
        T = {r["type"] for r in B.R.values()}
        first, top = l is B.main[0], l is B.main[-1]
        return n + ["Drains hang under the first floor. Keep head room where people walk." if l in B.below else "Drains slope a quarter inch a foot" + (" and run under the slab. Test them before the concrete is placed." if first and not B.below else " and hang under the floor." if first else " above the ceiling of the floor below."),
                    "Water pipes run above the ceiling and are insulated. " + ("Keep them on the warm side of the roof insulation." if top else "Keep them clear of ducts and lights."),
                    *(["The drain and the water service end at the building in this set." + ("" if B.site else " The lines to the street are not drawn or priced.")] if first else []),
                    *(["Water closets are the tank type unless the model says otherwise. Flush valves need larger water pipes."] if any("WC" in (t or "") for t in T) else []),
                    *(["Hose bibbs are frost-free."] if first and "DG-HB" in T else []),
                    "Stop pipes that pass through rated walls and floors with a listed firestop."]
    if house and l in B.below:
        return n + ["The water comes in beside the heater. " + ("The line from the street is on the site plan." if B.site else "The line from the street is not drawn or priced."), "Drains hang under the first floor and step off the steel beam. Keep head room where people walk.",
                    *(["The bath drains under the slab to a sealed pit. Its sewage pump lifts the water into the house drain through a check valve and a shutoff valve. Lay these drains before the slab."] if any(r["type"] == "DG-EJECT" for r in B.R.values()) else [])]
    if house:
        top = l is B.main[-1]
        slab = l is B.main[0] and not B.below
        return n + ["Drains slope a quarter inch a foot" + (" and run under the slab. Test them before the concrete is placed." if slab else " and hang under the floor, over the basement. They step off the steel beam." if l is B.main[0] else " in the floor. Where they cross joists, use holes the joist maker allows or drop the ceiling below."),
                    "Water pipes run in the floor, over the basement." if l is B.main[0] and B.below else "Water pipes run in the floor." + (" Over the garage, keep them on the room side of the insulation." if any(r["type"] == "DG-F-GARAGE" for r in B.R.values()) else "") if l is not B.main[0] else "Water pipes run above the ceiling, " + ("in the attic. Keep them on the warm side of the insulation, or run them another way where it freezes." if top else "in the floor over it."),
                    "A water closet or tub near a basin is vented through the basin's drain.", *(["The drain is counted here to 4 ft outside the wall. " + ("The line from there to the street is on the site plan." if B.site else "The line to the street is not drawn or priced.")] if l is B.main[0] else []), *(["Hose bibbs are frost-free and sit on the front and back walls."] if l is B.main[0] else [])]
    return n + ["Pipes tie in to the water and sewer already in the building. Find both before pricing: their places here are assumed.", "Cutting and patching the slab for the new drains is not priced from this sheet.", "Water pipes run above the ceiling and are insulated.",
                "Water closets are the tank type. Flush valves need larger water pipes.", *(["The water heater stands on the floor in a drain pan.", "Kitchen sinks and floor sinks drain to the grease interceptor. The restrooms, the hand sink and the service sink do not. The local sewer authority sets its size and may ask for a larger one outside.", "The dishwasher, the ice machine and the prep sink drain through an open gap over a floor sink.", "Water to the ice machine and the dishwasher needs a backflow preventer."] if restaurant.is_one(r["type"] or "" for r in B.R.values()) else ["The water heater stands on a shelf with a drain pan."])]


def riser(sh, B, S, info, l):
    """Every pipe in a slanted view from the front, the fixture schedule, and what the estimate counts."""
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    right = max(430 * k, (x1 - x0) * .32)
    X1 = x1 - right - 20 * k
    lev = {q["id"]: q["elev"] for q in B.m["levels"]}
    iso = lambda p: ((p[0] - p[1] * .62) * .9, p[2] * 1.25 + (p[0] * .16 + p[1] * .5))
    for n, (box, systems, t) in enumerate((((x0, y0, X1, (y0 + y1) / 2 - 6 * k), WATER, "Water riser diagram"), ((x0, (y0 + y1) / 2 + 6 * k, X1, y1), DRAIN, "Waste and vent riser diagram")), 1):
        L3 = []
        for e, r, s in pipes(B):
            if s in systems:
                Z = e.get("zs") or [e["z"]] * len(e["path"])
                L3.append((e, s, [iso((*p, z + lev[e["level"]])) for p, z in zip(e["path"], Z)]))
        pts = [p for _, _, P in L3 for p in P]
        if not pts:
            continue
        b = (min(p[0] for p in pts) - 2, min(p[1] for p in pts) - 1.5, max(p[0] for p in pts) + 2, max(p[1] for p in pts) + 1.5)
        s_ = min((box[2] - box[0]) / (b[2] - b[0]), (box[3] - box[1] - 40 * k) / (b[3] - b[1])) / 72
        V = D.View(sh, s_, (box[0] + box[2]) / 2 - (b[0] + b[2]) / 2 * s_ * 72, (box[1] + box[3] - 40 * k) / 2 + (b[1] + b[3]) / 2 * s_ * 72)
        for e, s, P in L3:
            _, color, dash, pen = SYSTEMS[s]
            Q = [V(p) for p in P]
            sh.path(Q, pen, color, dash=dash)
            for a, c in zip(Q, Q[1:]):
                m = max(1, int(math.dist(a, c) / (7 * k)))
                sh.taken += [(p[0] - k, p[1] - k, p[0] + k, p[1] + k) for p in ((a[0] + (c[0] - a[0]) * j / m, a[1] + (c[1] - a[1]) * j / m) for j in range(m + 1))]
        said = []
        for e, s, P in L3:                                            # the fixture at the end of each drop
            t_ = e.get("mark")
            if not t_ or any(t2 == t_ and math.dist(P[-1], p) < 2.2 for t2, p in said):
                continue
            c = V(P[-1])
            w = sh.len(t_, 7, True) / 2
            sh.circle(c, 1.8 * k, "thin", SYSTEMS[s][1], fill=SYSTEMS[s][1])
            sh.put([(c[0] + dx * (5 * k + w), c[1] + dy * k) for dx, dy in ((1, 0), (-1, 0), (0, 8), (0, -8), (1, 9), (-1, 9), (1, -9), (-1, -9))], t_, 7, bold=True)
            said.append((t_, P[-1]))
        for e, s, P in sorted(L3, key=lambda q: -max(math.dist(a, b_) for a, b_ in zip(q[2], q[2][1:]))):
            a, c = max(zip(P, P[1:]), key=lambda q: math.dist(*q))
            A, C_ = V(a), V(c)
            t_ = (e.get("size") or "").replace(" in", '"')
            w = sh.len(t_, 6.8) / 2
            if not t_ or math.dist(A, C_) < 26 * k:
                continue
            for f in (.5, .3, .7):
                m = (A[0] + (C_[0] - A[0]) * f, A[1] + (C_[1] - A[1]) * f)
                for dx, dy in ((1, .9), (-1, -.9), (1, -.9), (-1, .9)):
                    p = (m[0] + dx * (w + 3 * k), m[1] + dy * 5 * k)
                    if sh.free((p[0] - w, p[1] - 3.6 * k, p[0] + w, p[1] + 3.6 * k), .3):
                        sh.text(p[0], p[1], t_, 6.8, anchor="m", color=SYSTEMS[s][1])
                        break
                else:
                    continue
                break
        sh.view_title(box[0] + 4 * k, box[3] - 14 * k, n, t, None)
    nx = x1 - right
    rows = {}
    for i, r in B.R.items():
        f = fixture(B.T[r["type"]]) if r["kind"] == "item" else None
        if f not in FIX:
            continue
        got = {}
        for e, _, s in pipes(B):
            if e["level"] == r["level"] or f == "heater":
                d = math.dist(e["path"][-1], B.E[i]["p"])
                if e.get("mark") == FIX[f][0] and d < 5 and (s not in got or d < got[s][0]):
                    got[s] = (d, e.get("size") or "")
        need = UNITS.get(f, ((9, 9, 0, 0),) * 2)[0]
        cell = lambda s, on: got[s][1] if on and s in got else "-"
        q = rows.setdefault(f, [FIX[f][1], FIX[f][0], B.T[r["type"]]["name"].split(",")[0], 0, cell("Cold water", need[0]), cell("Hot water", need[1]) if f != "heater" else max((e.get("size") or "" for e, _, s in pipes(B) if s == "Hot water"), key=lambda n: L.inches({"n": n}) if n else 0, default="-"), cell("Grease waste" if "Grease waste" in got else "Sanitary", need[2])])
        q[3] += 1
    y, _ = D.table(sh, nx, y0, right, "Fixture schedule", ["Mark", "Short", "Fixture", "No.", "Cold", "Hot", "Waste"], sorted(rows.values(), key=lambda q: int(q[0][2:])), [.9, 1.05, 3.2, .6, 1.1, 1.1, .9], y1, S["note"] * .92)
    y = pricelist(sh, B, nx, y + 16 * k, right, y1 - 120 * k, PLUMB, D)
    sh.notes(nx, y + 16 * k, right, "Diagram notes", ["The table above holds the same quantities as the estimate. Pipe lines cover the usual fittings and hangers.", ROUGH, "The diagrams are slanted views from the front, not to scale."], bottom=y1)


HIDE = {"DG-GCONN", "DG-CO", "DG-VTR", "DG-SHUT", "DG-WBOX", "DG-IBOX", "DG-WHS"} | drawair.HIDE      # small pieces that only the plumbing and air sheets show
KEYS = {"panel": panel, "plumbing": plumbing_plan, "riser": riser, **drawair.KEYS}
