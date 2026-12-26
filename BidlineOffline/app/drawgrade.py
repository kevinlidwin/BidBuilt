"""The ground around a drawn house: how high it is now, how high it ends up, the walls that hold it beside a walk-out basement,
and where the water goes.

The ground as it is comes from heights a person types in from a survey, or from an assumed lot. The finished ground is worked out by
rule: it falls away from the house for the first ten feet, or to a swale halfway to a near lot line, and then meets the ground as it is
at no more than 1 in 3. Everything that costs money is an object in the building model, so the sheet and the estimate agree. Heights
here are feet from the first floor; the sheet adds the height of that floor."""
import math

import numpy as np

import bimgeom as G

TAG = "DG-SITE-"
SPOTS = [("h_fl", "front left corner of the lot"), ("h_fr", "front right corner of the lot"), ("h_bl", "back left corner of the lot"), ("h_br", "back right corner of the lot"),
         ("k_fl", "front left corner of the house"), ("k_fr", "front right corner of the house"), ("k_bl", "back left corner of the house"), ("k_br", "back right corner of the house")]
AWAY = .05                      # 6 in in the first 10 ft
STEEP = 1 / 3
OVER = .2                       # the ground at the house over the ground as it is, so that the side yards drain in a swale
FALL = .02                      # an assumed lot, to the street and to the back
COURSE = 8 / 12                 # one row of wall blocks
BURY = .67                      # at least one row below the low ground
SEG = 4.0
GUARD = 2.5                     # a higher drop gets a guardrail
TALL = 4.0                      # a higher wall gets an engineer's design
DRAIN = .005                    # fall of the footing drain
MINE = ("WALL", "CAP", "WALLGUARD", "WALLENG", "SWALE", "DRAIN", "PIT", "SHAPE")


def _t(i, kind, name, color, cost, **kw):
    return {"id": TAG + i, "kind": kind, "name": name, "color": color, "cost": cost, **kw}


def types(cut, fill):
    return [_t("WALL", "wall", "Segmental retaining wall, blocks with geogrid and drainage stone", "#A79F90", [["SRW-WALL", "area", 1], ["SRW-CAP", "length", 1], ["WALL-EXC", "area", .25], ["EXPORT", "area", .25]], layers=[{"name": "Concrete wall block", "t": 12}]),
            _t("WALLGUARD", "railing", "Steel guardrail on a retaining wall", "#3C3F42", [["STL-GUARD", "length", 1]], h=3.5, fill="balusters", rail_w=1.5, rail_d=1.5, post_w=2, post_s=6),
            _t("WALLENG", "item", "Retaining wall design and soil tests", "#A79F90", [["WALL-DESIGN", "count", 1], ["WALL-TEST", "count", 2]], w=.5, d=.5, h=.1, z=0),
            _t("SWALE", "floor", "Lined swale behind the top of a wall", "#8FB3A0", [["WALL-SWALE", "area", round(1 / 1.5, 5)]], layers=[{"name": "Lined swale", "t": 3}]),
            _t("DRAIN", "pipe", "Footing drain, 6 in perforated pipe in stone and fabric", "#6C93B8", [["UNDERDRAIN-6", "length", 1]], dia=6.625, sys="Footing drain"),
            _t("PIT", "item", "Pit with a pump for the footing drain", "#8FA3A0", [["PL-SUMP", "count", 1]], w=2, d=2, h=.4, z=0),
            _t("SHAPE", "item", "Shaping the lot: soil dug, placed and hauled", "#B08D62", [[c, "count", q] for c, q in (("EXC-BULK", cut), ("FILL-ONSITE", fill), ("EXPORT", max(0, cut - fill))) if q >= 1], w=.5, d=.5, h=.1, z=0),
            _t("SPOT", "item", "Height of the ground, assumed", "#8A8A8A", [], w=.3, d=.3, h=.05, z=0),
            _t("SURVEYED", "item", "Height of the ground, from the survey", "#8A8A8A", [], w=.3, d=.3, h=.05, z=0),
            _t("FLOOR", "item", "Height of the first floor", "#8A8A8A", [], w=.3, d=.3, h=.05, z=0)]


# ---------------------------------------------------------------- what is asked for
def clean(b, n, Error):
    """The heights and the choice about walls. n reads one number: n(field, least, most, what it is when empty)."""
    out = {k: round(n(k, -500, 20000, 0), 2) if b.get(k) not in (None, "") else "" for k in [s[0] for s in SPOTS] + ["floor_at"]}
    lot, own = [out[k] for k, _ in SPOTS[:4]], [out[k] for k, _ in SPOTS[4:]]
    if any(v != "" for v in lot + own) and any(v == "" for v in lot):
        raise Error("Heights from a survey need all four corners of the lot. Fill those in, or leave all the heights empty.")
    if any(v != "" for v in own) and any(v == "" for v in own):
        raise Error("Give the ground at all four corners of the house, or leave those four empty.")
    if out["floor_at"] != "" and lot[0] == "":
        raise Error("The height of the first floor needs the heights at the four corners of the lot too.")
    out["wings"] = b.get("wings") if b.get("wings") in ("yes", "no") else "auto"
    return out


def held(b, down, drop):
    """Whether walls hold the ground beside a walk-out basement, or the ground slopes down along the house."""
    if not (b.get("walkout") and b.get("site")) or b["wings"] == "no":
        return False
    if b["wings"] == "yes":
        return True
    if b["h_fl"] == "":
        return False
    if b["k_fl"] != "":
        fall = (b["k_fl"] + b["k_fr"] - b["k_bl"] - b["k_br"]) / 2
    else:
        fall = (b["h_fl"] + b["h_fr"] - b["h_bl"] - b["h_br"]) / 2 / (b.get("lot_d") or 110) * 30
    return fall < (down + .5 - drop) / 2


# ---------------------------------------------------------------- the two surfaces
class Land:
    """rects: the house on its first floor; lot: x0, y0, x1, y1; rows: [(y, [(x, height)])] of the ground as it is; high: the ground
    against the house; rear: (x0, x1, y, height) of the wall that opens to the back, or None."""

    def __init__(self, rects, lot, rows, high, rear=None, walls=False, deep=0.0):
        self.rects, self.lot, self.high, self.rear, self.walls, self.deep = rects, lot, high, rear, walls, deep
        self.rows = sorted((y, sorted(r)) for y, r in rows)

    def exist(self, x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        Y = [r[0] for r in self.rows]
        Z = [np.interp(x, [p[0] for p in r[1]], [p[1] for p in r[1]]) for r in self.rows]
        out = Z[0].copy()
        for a, b, p, q in zip(Y, Y[1:], Z, Z[1:]):
            t = np.clip((y - a) / max(b - a, .01), 0, 1)
            out = np.where(y >= a, p + (q - p) * t, out)
        return out

    def new(self, x, y):
        import drawbelow
        x, y = np.asarray(x, float), np.asarray(y, float)
        d, qy = np.full(x.shape, 1e9), np.zeros(x.shape)
        for a, b, c, e in self.rects:
            u, v = np.clip(x, a, c), np.clip(y, b, e)
            r = np.hypot(x - u, y - v)
            qy, d = np.where(r < d, v, qy), np.minimum(d, r)
        h = np.full(x.shape, self.high)
        if self.rear:
            a, b, dd, low = self.rear
            if self.walls:                                            # the low ground between the two walls
                court = (x > a) & (x < b) & (y > dd)
                h, d = np.where(court, low, h), np.where(court, y - dd, d)
            else:
                h = np.array([-drawbelow.ground(v, dd) for v in qy.ravel()]).reshape(qy.shape)
        X0, Y0, X1, Y1 = self.lot
        edge = np.maximum(0, np.minimum(np.minimum(x - X0, X1 - x), np.minimum(y - Y0, Y1 - y)))
        R = np.clip(.6 * (d + edge), 5, 10)
        E = self.exist(x, y)
        up, down = np.maximum(0, d - R) * STEEP, np.maximum(0, d - R) * STEEP
        over = h - AWAY * R + up
        if self.rear and self.walls:                                  # dug out until water can run off, or up to the back lot line
            out = np.maximum(self.rear[3] - AWAY * R - .01 * (d - R), self.exist(x, np.full(x.shape, Y1)) - (Y1 - y) * STEEP)
            over = np.where(court, np.minimum(over, out), over)
        far = np.clip(E, h - STEEP * R - down, over)
        near = h + (np.clip(E, h - STEEP * R, h - AWAY * R) - h) * np.minimum(1, d / R)
        return np.where(d < R, near, far)

    def inside(self, x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        out = np.zeros(x.shape, bool)
        for a, b, c, e in self.rects:
            out |= (x > a) & (x < c) & (y > b) & (y < e)
        return out

    def grid(self, step=1.0):
        X0, Y0, X1, Y1 = self.lot
        xs, ys = np.linspace(X0, X1, int(round((X1 - X0) / step)) + 1), np.linspace(Y0, Y1, int(round((Y1 - Y0) / step)) + 1)
        return xs, ys, *np.meshgrid(xs, ys)

    def soil(self):
        """Cubic yards to dig and to place, outside the house."""
        X0, Y0, X1, Y1 = self.lot
        nx, ny = int((X1 - X0) / .75) + 1, int((Y1 - Y0) / .75) + 1
        x, y = np.meshgrid(X0 + (np.arange(nx) + .5) * (X1 - X0) / nx, Y0 + (np.arange(ny) + .5) * (Y1 - Y0) / ny)
        w = (X1 - X0) * (Y1 - Y0) / nx / ny / 27
        dz = np.where(self.inside(x, y), 0, self.new(x, y) - self.exist(x, y))
        return abs(float(dz[dz < 0].sum() * w)), float(dz[dz > 0].sum() * w)

    def sides(self):
        """The two walls beside the low ground: [(x of the face toward the house's corner, 1 or -1 into the low ground, [(y from, y to,
        height of the ground held, height of the low ground, foot, top)])]."""
        if not (self.rear and self.walls):
            return []
        a, b, dd, low = self.rear
        out = []
        for x, s in ((a, 1), (b, -1)):
            ys = np.arange(dd + .05, self.lot[3] - 1, .25)
            hi, lo = self.new(np.full(ys.shape, x - s * .05), ys), self.new(np.full(ys.shape, x + s * 1.05), ys)
            gap = hi - lo
            n = int(np.argmax(gap < 1.0)) if (gap < 1.0).any() else len(ys)
            if not n:
                continue
            end, base, segs = ys[n - 1], None, []
            parts = max(1, math.ceil((end - dd - .1) / SEG - .01))
            foot = min(lo[:n]) - max(BURY, .1 * gap[:n].max())
            for j in range(parts):
                u, v = dd + .1 + (end - dd - .1) * j / parts, dd + .1 + (end - dd - .1) * (j + 1) / parts
                q = (ys >= u - .13) & (ys <= v + .13)
                g, l = float(hi[q].max()), float(lo[q].min())
                f = foot + COURSE * max(0, math.floor((l - max(BURY, .1 * (g - l)) - foot) / COURSE))
                top = f + COURSE * math.ceil((g + .3 - f) / COURSE - .02)
                if segs and abs(segs[-1][4] - f) < .01 and abs(segs[-1][5] - top) < .01:
                    segs[-1] = (segs[-1][0], v, max(segs[-1][2], g), min(segs[-1][3], l), f, top)
                else:
                    segs.append((u, v, g, l, f, top))
            out.append((x, s, segs))
        return out

    def outlet(self, x, y, z):
        """Where a drain that leaves the back of the house at this height comes out of the ground, going straight back, or None."""
        ys = np.arange(y + 1, self.lot[3] - 1.9, .5)
        if not len(ys):
            return None
        g = self.new(np.full(ys.shape, x), ys)
        hit = g < z - (ys - y) * DRAIN - .2
        return float(ys[int(np.argmax(hit))]) if hit.any() else None

    def lets_go(self):
        """Whether water on the low ground behind the house can run to the back of the lot."""
        if not self.rear:
            return True
        a, b, dd, low = self.rear
        ys = np.arange(dd + .5, self.lot[3], 1.0)
        best = min((float(self.new(np.full(ys.shape, x), ys).max()) for x in np.linspace(a + 2, b - 2, 7)), default=0)
        return bool(best <= low + .05)

    def edges(self):
        """The largest step between the finished ground and the neighbor's, for each side of the lot."""
        X0, Y0, X1, Y1 = self.lot
        xs, ys = np.arange(X0, X1 + .1, 1.0), np.arange(Y0, Y1 + .1, 1.0)
        return {k: float(np.abs(self.new(x, y) - self.exist(x, y)).max()) for k, x, y in (("front", xs, np.full(xs.shape, Y0)), ("back", xs, np.full(xs.shape, Y1)), ("left", np.full(ys.shape, X0), ys), ("right", np.full(ys.shape, X1), ys))}


def rows_for(b, lot, box, high, rear, walls):
    """The ground as it is: [(y, [(x, height)])] from the first floor, and the height of that floor."""
    X0, Y0, X1, Y1 = lot
    x0, y0, x1, y1 = box
    if b["h_fl"] == "":
        flat = lambda y, z: (round(y, 3), [(X0, round(z, 3)), (X1, round(z, 3))])
        top = high - OVER
        rows = [flat(Y0, top - FALL * (y0 - Y0)), flat(y0, top)]
        if not rear:
            return rows + [flat(y1, top), flat(Y1, top - FALL * (Y1 - y1))], 100.0
        low, dd = rear[3] - .5, rear[2]
        foot = min(Y1 - 2, dd + (top - low) / STEEP) if walls else dd
        return rows + ([flat(dd, top)] if walls else []) + [flat(foot, low), flat(Y1, low - FALL * (Y1 - foot))], 100.0
    lerp = lambda p, q, t: p + (q - p) * t
    at = lambda x, y: lerp(lerp(b["h_fl"], b["h_fr"], (x - X0) / (X1 - X0)), lerp(b["h_bl"], b["h_br"], (x - X0) / (X1 - X0)), (y - Y0) / (Y1 - Y0))
    own = [b[k] for k in ("k_fl", "k_fr", "k_bl", "k_br")] if b["k_fl"] != "" else [at(x0, y0), at(x1, y0), at(x0, y1), at(x1, y1)]
    side = own[:2] if rear else own
    floor = b["floor_at"] if b["floor_at"] != "" else round(sum(side) / len(side) + OVER - high, 1)
    r = lambda v: round(v - floor, 3)
    return [(Y0, [(X0, r(b["h_fl"])), (X1, r(b["h_fr"]))]), (y0, [(x0, r(own[0])), (x1, r(own[1]))]), (y1, [(x0, r(own[2])), (x1, r(own[3]))]), (Y1, [(X0, r(b["h_bl"])), (X1, r(b["h_br"]))])], floor


# ---------------------------------------------------------------- the objects
def add(m, brief, put, rects, lot, box, high, rear, cellar):
    """Puts the heights, the walls, the drains and the soil in the model. cellar: x0, y0, x1, y1 and the height of the basement floor."""
    walls = bool(brief.get("held")) and rear is not None
    rows, floor = rows_for(brief, lot, box, high, rear, walls)
    L = Land(rects, lot, rows, high, rear, walls)
    r3 = lambda v: round(float(v), 3)
    cut, fill = L.soil()
    m["types"] += types(round(cut), round(fill))
    known = "SPOT" if brief["h_fl"] == "" else "SURVEYED"
    for y, R in L.rows:
        for x, z in R:
            put("item", known, p=[r3(x), r3(y)], z=r3(z))
    put("item", "FLOOR", p=[r3((rects[0][0] + rects[0][2]) / 2), r3((rects[0][1] + rects[0][3]) / 2)], z=0, mark=f"{floor:.2f}")
    if round(cut) >= 1 or round(fill) >= 1:
        put("item", "SHAPE", p=[r3(lot[0] + 2), r3(lot[3] - 2)], z=r3(L.new(lot[0] + 2, lot[3] - 2)))
    tall = 0
    for x, s, segs in L.sides():
        c = x + s * .5
        for u, v, g, l, f, top in segs:
            tall = max(tall, g - l)
            put("wall", "WALL", a=[r3(c), r3(u)], b=[r3(c), r3(v)], base=r3(f), height=r3(top - f))
            if g - l > GUARD:
                put("railing", "WALLGUARD", path=[[r3(c), r3(u)], [r3(c), r3(v)]], offset=r3(top))
        u, v = segs[0][0], segs[-1][1]
        a, b = sorted((x - s * 2.25, x - s * 3.75))
        put("floor", "SWALE", poly=[[r3(a), r3(u)], [r3(b), r3(u)], [r3(b), r3(v)], [r3(a), r3(v)]], offset=r3(L.new(x - s * 3, u)))
    if tall > TALL:
        x, s, segs = L.sides()[0]
        put("item", "WALLENG", p=[r3(x + s * .5), r3(segs[0][0] + .5)], z=r3(segs[0][5]))
    if cellar:
        x0, y0, x1, y1, z = cellar
        z = z - .45
        o, mid = 1.0, (x0 + x1) / 2
        ends = {s: S[-1][1] + .7 for _, s, S in L.sides()}            # behind a wall the drain runs to its end and around it
        far = lambda s: (x0 if s > 0 else x1) + s * (2.5 if s in ends else -o)
        out = [L.outlet(far(s), y1, z - ((x1 - x0) / 2 + y1 - y0 + 5) * DRAIN) if rear else None for s in (1, -1)]
        out = [y and max(y, ends.get(s, 0)) for y, s in zip(out, (1, -1))]

        def lay(P):
            Z = [z]
            for p, q in zip(P, P[1:]):
                Z.append(Z[-1] - math.dist(p, q) * DRAIN)
            put("pipe", "DRAIN", path=[[r3(v) for v in p] for p in P], zs=[r3(v) for v in Z], z=r3(z), shut=[[*[r3(v) for v in P[0]], r3(Z[0])], [*[r3(v) for v in P[-1]], r3(Z[-1])]])
            return P[-1], Z[-1]
        if all(out):
            for x, y, s in zip((x0 - o, x1 + o), out, (1, -1)):
                lay([(mid, y0 - o), (x, y0 - o), (x, y)] + ([(far(s), y)] if s in ends else []))
        else:                                                         # no low ground to reach: to a pit at a back corner
            pit = (x1 + o + 1.5, y1 + o)
            for x in (x0 - o, x1 + o):
                P = [(mid, y0 - o), (x, y0 - o), (x, y1 + o)] + ([(x1 + o, y1 + o)] if x < x0 else [])
                end = lay(P)
            put("item", "PIT", p=[r3(v) for v in pit], z=r3(L.new(*pit)))


# ---------------------------------------------------------------- read back from the model
def land(els, T, R, box, shells, below, walls=None):
    """The surfaces of a model that has them, or None. els: its objects; R: the solved ones; box: the house; shells: its outlines on the
    first floor; below: the outline boxes of a basement and its floor's height, or None."""
    import drawbelow
    import drawsite
    spots = [e for e in els if e.get("type") in (TAG + "SPOT", TAG + "SURVEYED") and e["id"] in R]
    f = drawsite.facts(els, T, R, shells)
    if not f or len({e["p"][1] for e in spots}) < 2:
        return None
    rows = {}
    for e in spots:
        rows.setdefault(e["p"][1], []).append((e["p"][0], float(e.get("z") or 0)))
    rects = [q for s in shells for q in drawsite._rects([tuple(p) for p in s])]
    deck = any(e.get("type") == "DG-DECK" for e in els)
    slope = any(e.get("type") == "DG-SLABW" for e in els)
    high = min([drawsite.GROUND] + ([-drawbelow.DROP] if below else []))
    rear = (below[0], below[2], below[3], below[4] - .5) if below and deck else None
    return Land(rects, f["lot"], list(rows.items()), high, rear, bool(rear) and not slope)


def of_model(m, sol):
    import bim
    T, lv = bim.types_of(m), {l["id"]: l["elev"] for l in m["levels"]}
    main = next((l for l in m["levels"] if l["elev"] > -1), None)
    if not main:
        return None
    shells = [s["poly"] for s in sol["shells"] if s["level"] == main["id"]]
    under = [(s["poly"], lv[s["level"]] - main["elev"]) for s in sol["shells"] if lv[s["level"]] < main["elev"] - 4]
    below = None
    if under:
        P = [p for s, _ in under for p in s]
        below = (min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P), under[0][1])
    return land(m["els"], T, sol["els"], None, shells, below)


def floor_at(els):
    e = next((e for e in els if e.get("type") == TAG + "FLOOR"), None)
    try:
        return float(e["mark"])
    except (TypeError, ValueError, KeyError):
        return 100.0


def drive_slope(els, L):
    """The rise of the driveway from the lot line to the house, a part of its length."""
    q = next((e["poly"] for e in els if e.get("type") == TAG + "DRIVE"), None)
    if not q:
        return None
    x, a, b = sum(p[0] for p in q) / len(q), min(p[1] for p in q), max(p[1] for p in q)
    return (L.high - float(L.new(x, a))) / max(1.0, b - a)


def checks(m, sol):
    L = of_model(m, sol)
    if not L:
        return []
    out = []
    off = {k: v for k, v in L.edges().items() if v > .15}
    out.append([not off, "The finished ground meets the ground as it is at every lot line, no steeper than 1 in 3." if not off else f"The finished ground is {max(off.values()):.1f} ft off the ground as it is at the {' and '.join(off)} lot line. Set the first floor at another height, use a wider lot, or plan a wall there."])
    s = drive_slope(m["els"], L)
    if s is not None:
        out.append([abs(s) <= .15, f"The driveway {'rises' if s >= 0 else 'falls'} {abs(s):.0%} from the street to the house; more than 15% is too steep."])
    if L.rear:
        out.append([L.lets_go(), "Water on the low ground behind the basement runs to the back of the lot." if L.lets_go() else "The ground at the back of the lot is higher than the ground at the basement door, so water would stand there. The basement can't open to the back on this lot without a storm drain."])
    W = L.sides()
    if W:
        t = max(g - l for _, _, S in W for _, _, g, l, _, _ in S)
        end = max(S[-1][1] for _, _, S in W)
        out.append([bool(end < L.lot[3] - 2), f"The retaining walls hold up to {t:.1f} ft of ground and end {L.lot[3] - end:.0f} ft from the back lot line."])
    return out


# ---------------------------------------------------------------- the sheet
def contours(xs, ys, Z, at):
    """Lines of one height over a grid, as chains of points. Cells with no height are left out."""
    seg = []
    for j in range(len(ys) - 1):
        a, b, c, d = Z[j, :-1], Z[j, 1:], Z[j + 1, 1:], Z[j + 1, :-1]
        lo, hi = np.minimum(np.minimum(a, b), np.minimum(c, d)), np.maximum(np.maximum(a, b), np.maximum(c, d))
        for i in np.nonzero((lo < at) & (hi >= at))[0]:
            q = [(xs[i], ys[j], a[i]), (xs[i + 1], ys[j], b[i]), (xs[i + 1], ys[j + 1], c[i]), (xs[i], ys[j + 1], d[i])]
            hit = []
            for k, (p, r) in enumerate(zip(q, q[1:] + q[:1])):
                if (p[2] < at) != (r[2] < at):
                    t = (at - p[2]) / (r[2] - p[2])
                    hit.append((round(p[0] + (r[0] - p[0]) * t, 4), round(p[1] + (r[1] - p[1]) * t, 4)))
            seg += [(hit[n], hit[n + 1]) for n in range(0, len(hit) - 1, 2)]
    ends = {}
    for n, (p, q) in enumerate(seg):
        ends.setdefault(p, []).append(n)
        ends.setdefault(q, []).append(n)
    used, out = set(), []
    for n in range(len(seg)):
        if n in used:
            continue
        used.add(n)
        chain = list(seg[n])
        for way in (1, 0):
            while True:
                p = chain[-1] if way else chain[0]
                nxt = next((i for i in ends[p] if i not in used), None)
                if nxt is None:
                    break
                used.add(nxt)
                q = seg[nxt][1] if seg[nxt][0] == p else seg[nxt][0]
                chain.append(q) if way else chain.insert(0, q)
        out.append(chain)
    return out


def _smooth(c):
    return c[:1] + [((a[0] + 2 * b[0] + d[0]) / 4, (a[1] + 2 * b[1] + d[1]) / 4) for a, b, d in zip(c, c[1:], c[2:])] + c[-1:] if len(c) > 4 else c


BROWN, BLUE, GRAY = (.45, .30, .14), (.16, .38, .62), (.55, .55, .55)


def sheet(sh, B, S, info, l):
    import drawsheets as D
    import drawsite
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 330 * k
    L = B.land
    at = floor_at(B.m["els"])
    asked = any(e.get("type") == TAG + "SURVEYED" for e in B.m["els"])
    a, b, c, d = L.lot
    R = B.site
    of = lambda t: [(i, r) for i, r in R.items() if r["type"] == TAG + t]
    W = L.sides()
    X1, Y1 = x1 - nw, y1 - 44 * k
    left = x0 + (430 * k if W else 0)                                 # the wall's section stands beside the plan
    view = (a - 7, b - 9, c + 7, d + 6)
    s, label = next((q for q in drawsite.SCALES if (view[2] - view[0]) * q[0] * 72 <= X1 - left and (view[3] - view[1]) * q[0] * 72 <= Y1 - y0), drawsite.SCALES[-1])
    X = D.View(sh, s, (left + X1) / 2 - (view[0] + view[2]) / 2 * s * 72, (y0 + Y1) / 2 + (view[1] + view[3]) / 2 * s * 72)
    small = S["small"]
    for t in ("DRIVE", "WALK"):
        for i, r in of(t):
            sh.path([X(p) for p in r["plan"]["poly"]], "thin", D.LIGHT, fill=(.95, .95, .95), close=True)
    for i, r in B.R.items():
        if r.get("type") in ("DG-STOOP", "DG-S-OUT", "DG-DECK"):
            sh.path([X(p) for p in r["plan"]["poly"]], "thin", D.MID, fill=D.WHITE, close=True)
    for q in [q["poly"] for q in B.sol["shells"] if q["level"] == B.main[0]["id"]]:
        sh.path([X(p) for p in q], "heavy", fill=(.93, .93, .93), close=True)
        P = [X(p) for p in q]
        sh.taken.append((min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P)))
    big = max(L.rects, key=lambda q: (q[2] - q[0]) * (q[3] - q[1]))
    mid = X(((big[0] + big[2]) / 2, (big[1] + big[3]) / 2))
    sh.text(mid[0], mid[1] - 9 * k, "FIRST FLOOR", S["head"], True, anchor="m", take=False)
    sh.text(mid[0], mid[1] + 6 * k, f"{at:.2f}", S["head"], True, anchor="m", take=False)
    if B.below:
        sh.text(mid[0], mid[1] + 20 * k, f"Basement floor {at + B.below[0]['elev'] - B.base:.2f}", S["note"], anchor="m", take=False)
    # the walls and the drains
    for i, r in of("SWALE"):
        q = r["plan"]["poly"]
        m = (sum(p[0] for p in q) / 4, min(p[1] for p in q), max(p[1] for p in q))
        sh.line(X((m[0], m[1])), X((m[0], m[2])), "medium", BLUE, "center")
        _arrow(sh, X((m[0], m[2] - 3)), X((m[0], m[2] + .5)), BLUE)
    for i, r in of("DRAIN"):
        p = r["plan"]["path"]
        for u, v in zip(p, p[1:]):
            sh.line(X(u), X(v), "medium", BLUE, "dash")
    for i, r in of("PIT"):
        p = X(r["plan"]["poly"][0]), X(r["plan"]["poly"][2])
        sh.rect(min(p[0][0], p[1][0]), min(p[0][1], p[1][1]), max(p[0][0], p[1][0]), max(p[0][1], p[1][1]), "medium", BLUE, fill=D.WHITE)
    for i, r in of("WALL"):
        P = [X(p) for p in r["plan"]["poly"]]
        sh.path(P, "medium", fill=(.35, .35, .35), close=True)
        sh.taken.append((min(p[0] for p in P) - 2 * k, min(p[1] for p in P), max(p[0] for p in P) + 2 * k, max(p[1] for p in P)))
    sh.path([X(p) for p in ((a, b), (c, b), (c, d), (a, d))], "heavy", dash="center", close=True)
    # lines of equal height: as it is, dashed; finished, solid
    xs, ys, GX, GY = L.grid()
    in_, E, N = L.inside(GX, GY), L.exist(GX, GY) + at, L.new(GX, GY) + at
    N = np.where(in_, np.nan, N)
    if W:
        end = max(q[2][-1][1] for q in W)
        for x, _, _ in W:                                             # the ground jumps at a wall: no line crosses it
            j = int(np.argmin(abs(xs - x)))
            N[(ys > L.rear[2]) & (ys < end), j] = np.nan
    span = float(np.nanmax(N) - np.nanmin(N))
    step = .5 if span < 5 else 1 if span < 24 else 2 if span < 50 else 5      # a nearly flat lot gets a line each half foot
    lines = lambda Z: [(h, ch) for h in (n_ * step for n_ in range(math.ceil(np.nanmin(Z) / step), math.floor(np.nanmax(Z) / step) + 1)) for ch in contours(xs, ys, Z, h + 1e-6) if sum(math.dist(p, q) for p, q in zip(ch, ch[1:])) > 4]
    old, new = lines(E), lines(N)
    for h, ch in old:
        sh.path([X(p) for p in ch], "thin", GRAY, dash="dash")
    for h, ch in new:
        sh.path([X(p) for p in _smooth(_smooth(ch))], "heavy" if h % 5 == 0 else "medium" if h == int(h) else "thin", BROWN)
    # heights at places
    spot = lambda p, t, col=D.BLACK: _spot(sh, X, p, t, col, small, k)
    o = .02
    for p, q in _corners(L):
        spot(p, f"{at + float(L.new(*q)):.1f}")
    for x, s_, segs in W:
        g = segs[0]
        spot((x + s_ * .5, g[0]), f"TW {at + g[5]:.1f}  BW {at + g[3]:.1f}")
        g = segs[-1]
        spot((x + s_ * .5, g[1]), f"TW {at + g[5]:.1f}  BW {at + g[3]:.1f}")
    for i, r in of("DRAIN"):
        p, z = r["plan"]["path"][-1], B.E[i].get("zs") or [0]
        if not of("PIT"):
            sh.circle(X(p), 2.6 * k, "medium", BLUE, D.WHITE)
            spot(p, f"Drain out {at + z[-1]:.1f}", BLUE)
    for i, r in of("PIT"):
        spot(r["plan"]["poly"][2], "Pit and pump", BLUE)
    dr = of("DRIVE")
    if dr:
        q = dr[0][1]["plan"]["poly"]
        m = (sum(p[0] for p in q) / len(q), min(p[1] for p in q))
        spot(m, f"{at + float(L.new(*m)):.1f}")
        v = drive_slope(B.m["els"], L)
        sh.put([X((m[0], m[1] + f * (max(p[1] for p in q) - m[1]))) for f in (.5, .35, .65, .2)], f"Drive {abs(v):.0%} {'down' if v >= 0 else 'up'} to street", small, color=D.MID, box=True)
    for p in ((a, b), (c, b), (a, d), (c, d)):
        spot(p, f"{at + float(L.exist(*p)):.1f}", D.MID)
    for h, ch in new + old:                                           # its height on every line long enough to hold one
        t, solid = f"{h:g}", any(ch is q for _, q in new)
        P = [X(p) for p in ch]
        if sum(math.dist(p, q) for p, q in zip(P, P[1:])) < 60 * k:
            continue
        w = sh.len(t, small, True) / 2 + 2 * k
        for f in (.5, .3, .7, .15, .85, .4, .6):
            q = P[int((len(P) - 1) * f)]
            if x0 < q[0] - w and sh.free((q[0] - w, q[1] - 5 * k, q[0] + w, q[1] + 5 * k), .3):
                sh.text(*q, t, small, solid, BROWN if solid else D.MID, anchor="m", box=True)
                break
    # which way the water runs
    for gx in np.arange(a + 6, c - 5, 13.0):
        for gy in np.arange(b + 7, d - 6, 15.0):
            if L.inside(gx, gy) or any(math.dist((gx, gy), (min(max(gx, q[0]), q[2]), min(max(gy, q[1]), q[3]))) < 2.5 for q in L.rects) or any(abs(gx - x) < 4 for x, _, _ in W) and gy > L.rear[2]:
                continue
            e = .8
            dx, dy = float(L.new(gx + e, gy) - L.new(gx - e, gy)) / 2 / e, float(L.new(gx, gy + e) - L.new(gx, gy - e)) / 2 / e
            m = math.hypot(dx, dy)
            if m < .008:
                continue
            u, v = X((gx + dx / m * 2.2, gy + dy / m * 2.2)), X((gx - dx / m * 2.2, gy - dy / m * 2.2))
            if sh.free((min(u[0], v[0]), min(u[1], v[1]), max(u[0], v[0]), max(u[1], v[1])), .3):
                _arrow(sh, u, v, BLUE)
                sh.text((u[0] + v[0]) / 2 + 3 * k, (u[1] + v[1]) / 2 - 6 * k, f"{m:.0%}", small * .9, color=BLUE)
    if W:
        _detail(sh, L, W, at, (x0, y0 + 6 * k, left - 24 * k, y0 + (Y1 - y0) * .62), S)
    sh.view_title(left + 4 * k, y1 - 14 * k, 1, sh.title, label)
    D.bar(sh, left + 330 * k, y1 - 16 * k, X.p)
    D.north(sh, left + 560 * k, y1 - 24 * k)
    # the words
    nx = x1 - nw + 18 * k
    w = x1 - nx
    head = "HEIGHTS TYPED IN FROM A SURVEY" if asked else "ASSUMED GROUND, NO SURVEY"
    t = ("The ground as it is comes from the heights typed in at the corners of the lot" + (" and the house" if len(L.rows) > 2 else "") + ", with straight slopes between them. A survey has many more points. A licensed engineer sets the final grades.") if asked else \
        f"Nobody has measured this lot. The heights start from a first floor of {at:.2f} picked for this drawing. Type in heights from a survey to see the real slopes. A licensed engineer sets the final grades."
    LL = sh.wrap(t, w - 16 * k, S["note"])
    hh = (len(LL) * S["note"] * 1.32 + 34) * k
    sh.rect(nx, y0, x1, y0 + hh, "heavy")
    sh.text(nx + 8 * k, y0 + 14 * k, head, S["head"], True)
    sh.para(nx + 8 * k, y0 + 25 * k, t, w - 16 * k)
    cut, fill = (max(0, round(v)) for v in L.soil())
    V = [["First floor", f"{at:.2f}"], *([["Basement floor", f"{at + B.below[0]['elev'] - B.base:.2f}"]] if B.below else []), ["Ground at the front of the house", f"{at + L.high:.2f}"], *([["Ground at the basement door", f"{at + L.rear[3]:.2f}"]] if L.rear else []),
         ["Soil to dig", f"{cut + 0:,.0f} CY"], ["Soil to place", f"{fill:,.0f} CY"], ["To haul away" if cut >= fill else "Short, taken from the house dig", f"{abs(cut - fill):,.0f} CY"]]
    y, _ = D.table(sh, nx, y0 + hh + 14 * k, w, "Heights and soil", ["Item", "Amount"], V, [2.4, 1], y1)
    rows = drawsite.priced(B, True)
    if rows:
        y, _ = D.table(sh, nx, y + 12 * k, w, "Priced from the model", ["Item", "BidLine code", "Quantity", "Unit"], rows, [2.5, 2.1, 1.05, .6], y1)
    y += 16 * k
    for draw, t in ((lambda v: sh.line((nx, v), (nx + 40 * k, v), "medium", BROWN), f"Finished ground, a line for each {step} ft"), (lambda v: sh.line((nx, v), (nx + 40 * k, v), "thin", GRAY, "dash"), "Ground as it is"),
                    (lambda v: _arrow(sh, (nx, v), (nx + 34 * k, v), BLUE), "The way water runs, and the slope"), *([(lambda v: sh.line((nx, v), (nx + 40 * k, v), "medium", BLUE, "dash"), "Footing drain")] if of("DRAIN") else []),
                    *([(lambda v: sh.rect(nx, v - 3 * k, nx + 40 * k, v + 3 * k, "medium", fill=(.35, .35, .35)), "Retaining wall. TW is its top, BW the low ground"), (lambda v: sh.line((nx, v), (nx + 40 * k, v), "medium", BLUE, "center"), "Lined swale")] if W else [])):
        draw(y)
        sh.text(nx + 50 * k, y, t)
        y += 14 * k
    sh.notes(nx, y + 4 * k, w, "Grading notes", ["The ground falls at least 6 in in the first 10 ft from the house. Where a lot line is nearer, it falls to a shallow swale between the two.", "No slope is steeper than 1 in 3. Water leaves over the lot's own street side or back, not onto a neighbor's lot. Ask the town where it may go.",
             *(["Walls holding more than 4 ft need a design sealed by an engineer and usually a permit of their own. Test the soil and each layer of fill.", "Keep heavy loads, sheds and roof water away from the top of the walls. The swale behind them carries water around their ends."] if W else []),
             *(["The footing drain runs to the open air at the back. Keep its ends clear and screened."] if of("DRAIN") and not of("PIT") else ["The footing drain ends at a pit with a pump, because the ground nearby is not low enough."] if of("PIT") else []),
             "Splash blocks carry roof water onto ground that falls away. Underground roof drains, dry wells and storm basins are not drawn or priced.", "Topsoil is stripped and spread again with the lawn. Rock, poor soil and water in the ground are not known until test pits are dug."], small * 1.06, bottom=y1)


def _corners(L):
    """Places just outside the corners of the house, once each: [(where the mark goes, where the ground is read)]."""
    out = []
    for a, b, c, d in L.rects:
        for x, y, sx, sy in ((a, b, -1, -1), (c, b, 1, -1), (a, d, -1, 1), (c, d, 1, 1)):
            p = (x + sx * .3, y + sy * .3)
            if not L.inside(*p) and not L.inside(x + sx * .3, y - sy * .3) and not L.inside(x - sx * .3, y + sy * .3) and all(math.dist(p, q) > 3 for q, _ in out):
                out.append((p, (x + sx * .3, y - sy * .3) if L.walls and y >= L.rear[2] - .1 else p))
    if L.rear:
        a, b, dd, _ = L.rear
        out.append((((a + b) / 2, dd + .4), ((a + b) / 2, dd + .4)))
    return out


def _spot(sh, X, p, t, col, size, k):
    c = X(p)
    for q in ((-1, -1), (1, 1)):
        sh.line((c[0] - 3 * k * q[0], c[1] - 3 * k), (c[0] + 3 * k * q[0], c[1] + 3 * k), "medium", col)
    w = sh.len(t, size, True) / 2
    sh.put([(c[0] + dx * (w + 6 * k), c[1] + dy * k) for dy in (-7, 7, -16, 16, 0, -25, 25) for dx in (1, -1, 0) if dx or abs(dy) > 8], t, size, bold=True, color=col, box=True)


def _arrow(sh, u, v, col):
    k = sh.k
    L = math.dist(u, v) or 1
    q = ((v[0] - u[0]) / L, (v[1] - u[1]) / L)
    sh.line(u, v, "thin", col)
    sh.path([v, (v[0] - q[0] * 6 * k - q[1] * 2.6 * k, v[1] - q[1] * 6 * k + q[0] * 2.6 * k), (v[0] - q[0] * 6 * k + q[1] * 2.6 * k, v[1] - q[1] * 6 * k - q[0] * 2.6 * k)], "thin", col, fill=col, close=True)


def _detail(sh, L, W, at, box, S):
    """The tallest part of a wall, cut across: blocks, stone, geogrid, drain, swale and guardrail."""
    import drawsheets as D
    k = sh.k
    g = max((q for _, _, segs in W for q in segs), key=lambda q: q[5] - q[4])
    _, _, hi, lo, foot, top = g
    H = top - foot
    grid = max(4.0, .7 * H)
    wide, tall = grid + 9.5, H + 5.6
    s, label = D.fit(wide, tall, box[2] - box[0], box[3] - box[1] - 40 * k, .5)
    X = D.View(sh, s, box[0] + 3.6 * s * 72, box[1] + (top + 4.2) * s * 72)
    sh.path([X(p) for p in ((-.75, foot - .5), (1.75, foot - .5), (1.75, foot), (-.75, foot))], "medium", fill=(.88, .88, .88), close=True)      # leveling pad
    n = round(H / COURSE)
    for j in range(n):
        z, x = foot + j * COURSE, 0 + j * .04
        sh.path([X(p) for p in ((x, z), (x + 1, z), (x + 1, z + COURSE), (x, z + COURSE))], "medium", fill=(.80, .78, .74), close=True)
    t = (n - 1) * .04
    sh.path([X(p) for p in ((t - .1, top), (t + 1.05, top), (t + 1.05, top + .25), (t - .1, top + .25))], "medium", fill=(.68, .66, .62), close=True)
    sh.path([X(p) for p in ((1.05, foot), (2.05, foot), (2.05, hi - .8), (t + 1.05, hi - .8))], "thin", D.MID, fill=(.95, .95, .95), close=True)
    for j in range(int((hi - .8 - foot) / .5)):
        for u in (1.35, 1.7):
            sh.circle(X((u + (j % 2) * .12, foot + .3 + j * .5)), 1.6 * k, "thin", D.MID)
    G_ = [foot + COURSE * j for j in range(1, n - 1, 2 if n > 6 else 1)][: max(2, n // 2)]
    for z in G_:
        sh.line(X((.2, z)), X((grid, z)), "medium", (.25, .45, .25), "dash")
    sh.circle(X((1.5, foot + .3)), .27 * X.p, "heavy", BLUE, D.WHITE)
    sh.path([X((-3.2, lo - .15)), X((0, lo))], "heavy")
    sw = 3.0
    sh.path([X(p) for p in ((t + 1.05, hi), (sw - .75, hi - .05), (sw, hi - .4), (sw + .75, hi), (grid + 2, hi + .1))], "heavy")
    for j in range(int(grid / .8)):
        q = 4 + j * .8
        if q < grid + 1.8:
            sh.line(X((q, hi + .02)), X((q - .35, hi - .35)), "thin", D.MID)
    if hi - lo > GUARD:
        for u in (t + .5,):
            sh.line(X((u, top + .25)), X((u, top + 3.75)), "heavy")
            for z in (top + .6, top + 3.75):
                sh.line(X((u - .08, z)), X((u + .08, z)), "heavy")
    w = lambda p, q, t_: (sh.path([X(p), X(q)], "thin", D.MID), sh.text(X(q)[0] + 4 * k, X(q)[1], t_, S["small"]))
    ex = grid + 1.2
    w((t + .5, top + 2.6), (ex - 3, top + 3.2), "Guardrail, 42 in, where the drop is over 30 in") if hi - lo > GUARD else None
    w((sw, hi - .35), (ex - 3, hi + 1.3), "Lined swale")
    w((grid - .3, G_[-1]), (ex, G_[-1] + .3), "Geogrid, by the engineer")
    w((1.8, foot + H * .42), (ex, foot + H * .42), "12 in of clean stone")
    w((1.75, foot + .3), (ex, foot + .75), "Drain in stone")
    w((1.6, foot - .3), (ex, foot - .25), "Pad of packed stone")
    D.dim(sh, X, (-1.2, lo), (-1.2, hi), 0, text=D.feet(hi - lo))
    D.dim(sh, X, (0, foot - .5), (grid, foot - .5), -.7, text=f"about {D.feet(round(grid * 2) / 2)}")
    sh.text(*X((-3.1, lo + .45)), f"{at + lo:.1f}", S["small"], True)
    sh.text(*X((grid + 1.2, hi + .5)), f"{at + hi:.1f}", S["small"], True)
    sh.view_title(box[0] + 4 * k, X((0, foot - 2.2))[1] + 14 * k, 2, "Retaining wall section, at its tallest", label)
