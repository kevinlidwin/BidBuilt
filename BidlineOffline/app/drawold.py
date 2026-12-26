"""What stood in a store or office before the fit-out, as objects that come out, and the demolition plan that shows them.

Nobody has measured the space yet, so the earlier rooms are assumed: a former store or a former office, laid out by rule inside the
same outside walls. Every partition, door, ceiling, light and duct of it is an object of the building model with the phase "demo",
so the plan, its key and the estimate hold the same counts. Move or delete what is not there once the space has been measured.

Lengths are feet; x runs along the storefront, y from the storefront to the back."""
import math

import bim
import bimphase

G = bim.G
KINDS = {"store": "an old store", "office": "an old office"}
_t = lambda id_, kind, name, demo, **k: {"id": id_, "kind": kind, "name": name, "color": "#C98F86", "cost": [], "demo": demo, **k}
TYPES = [
    _t("FT-X-PART", "wall", "Old partition", [["DEMO-PART", "area", 1]], thick=4.875, layers=[{"name": "Old studs and board", "t": 4.875}]),
    _t("FT-X-DOOR", "door", "Old inside door and frame", [["DEMO-DOOR", "count", 1]], w=3, h=7, leaf=1),
    _t("FT-X-OUT", "door", "Old outside door and frame", [["DEMO-DOOR", "count", 1]], w=3, h=7, leaf=1),
    _t("FT-X-PAIR", "door", "Old entrance doors, pair", [["DEMO-DOOR", "count", 2]], w=6, h=7, leaf=2, glass=True),
    _t("FT-X-GLASS", "window", "Old storefront glass and frame", [["DEMO-INT", "area", 1]], w=8, h=8.5, sill=.5, glass=True),
    _t("FT-X-FLOOR", "floor", "Old floor finish", [["DEMO-FLR", "area", 1]], thick=.25, layers=[{"name": "Old floor finish", "t": .25}]),
    _t("FT-X-CASE", "item", "Old counter or cabinets", [["DEMO-INT", "width", 2]], w=8, d=2, h=3, z=0),
    _t("FT-X-FIXT", "item", "Old plumbing fixture", [["DEMO-FIXT", "count", 1]], w=1.6, d=1.8, h=2.5, z=0),
    _t("FT-X-ELEC", "item", "Old outlet or switch", [["EL-DEMO", "count", .5]], w=.35, d=.2, h=.4, z=1.3),
    _t("FT-X-CEIL", "ceiling", "Old ceiling, tile and grid", [["DEMO-CLG", "area", 1]], thick=.75, layers=[{"name": "Old ceiling tile", "t": .75}]),
    _t("FT-X-LIGHT", "item", "Old ceiling light", [["LT-DEMO", "count", 1]], w=2, d=4, h=.3, z=8.9),
    _t("FT-X-AIR", "item", "Old air outlet", [["HV-DIFFDEMO", "count", 1]], w=2, d=2, h=.3, z=8.9),
    _t("FT-X-DUCT", "duct", "Old main duct", [["HV-DUCTDEMO", "lb", 1]], w=18, d=12, sys="Supply air"),
    _t("FT-X-RTU", "item", "Old rooftop unit", [["HV-UNITDEMO", "count", 1]], w=6, d=4, h=3.5, z=.6),
    _t("FT-X-SPR", "pipe", "Old sprinkler branch line with its heads", [["PL-PIPEDEMO2", "length", 1]], dia=1.315, sys="Fire protection"),
]
FLOOR = ("FT-X-PART", "FT-X-DOOR", "FT-X-OUT", "FT-X-PAIR", "FT-X-GLASS", "FT-X-FLOOR", "FT-X-CASE", "FT-X-FIXT", "FT-X-ELEC")
PER_UNIT = 2000         # SF an old rooftop unit is taken to have served
OUTLET = 12.0           # feet of old partition for each outlet on it


def rooms(use, x0, y0, x1, y1):
    """The assumed earlier rooms, inside the outside walls, their edges on the middle of the partitions: [(name, x0, y0, x1, y1)]."""
    W, D = x1 - x0, y1 - y0
    wc = 6.8
    if use == "store":
        b = y1 - min(18.0, max(11.0, D * .24))
        off = min(11.0, max(8.5, W * .28))
        return [("Old sales floor", x0, y0, x1, b), ("Old stock room", x0, b, x1 - off - wc, y1), ("Old office", x1 - off - wc, b, x1 - wc, y1), ("Old toilet room", x1 - wc, b, x1, y1)]
    f, b = y0 + min(14.0, max(10.0, D * .2)), y1 - min(14.0, max(9.5, D * .18))
    d = min(11.0, W * .42)
    n = max(1, int((b - f) / 10.5))
    s = (b - f) / n
    return [("Old waiting room", x0, y0, x1, f), ("Old work area", x0, f, x1 - d, b), *[(f"Old office {i + 1}", x1 - d, f + s * i, x1, f + s * (i + 1)) for i in range(n)],
            ("Old lunch room", x0, b, x1 - wc - 7.5, y1), ("Old storage", x1 - wc - 7.5, b, x1 - wc, y1), ("Old toilet room", x1 - wc, b, x1, y1)]


def add(m, brief, size, inner):
    """Puts the earlier rooms in a finished fit-out. size: the suite's width and depth. inner: half the partition, the side wall
    and the front wall, in feet."""
    use = brief["old"]
    (W, D), (half, side, front) = size, inner
    m["types"] += [dict(t) for t in TYPES]
    new, n = [], [0]
    top = m["levels"][-1]["id"]
    mx = (lambda x: W - x) if brief["mirror"] else (lambda x: x)
    r3 = lambda p: [round(mx(p[0]), 3), round(p[1], 3)]

    def put(kind, typ, **kw):
        n[0] += 1
        e = {"id": f"x{n[0]}", "kind": kind, "type": typ, "phase": "demo"}
        for k, v in kw.items():
            e[k] = r3(v) if k in ("a", "b", "p") else [r3(p) for p in v] if k in ("poly", "path") else v
        new.append(e)
        return e
    item = lambda typ, x, y, rot=0, **kw: put("item", typ, level="L1", p=(x, y), rot=rot, **kw)
    # the storefront, the entrance and the rear door go back in the openings that are there
    for e in [e for e in m["els"] if e["kind"] in ("door", "window")]:
        host = next(w for w in m["els"] if w["id"] == e["host"])
        if host["type"] not in ("FT-FRONT", "FT-REAR"):
            continue
        typ = "FT-X-GLASS" if e["kind"] == "window" else "FT-X-PAIR" if e["type"] == "FT-AL-6070" else "FT-X-OUT"
        n[0] += 1
        new.append({"id": f"x{n[0]}", "kind": e["kind"], "type": typ, "phase": "demo", "host": e["host"], "at": e["at"], **{k: e[k] for k in ("w", "h", "flip", "sill") if e.get(k) is not None}})
    x0, y0, x1, y1 = side, front, W - side, D - front
    R = rooms(use, x0, y0, x1, y1)
    # partitions: every edge two rooms share, once
    lines = {}
    for _, a, b, c, d in R:
        for axis, at, lo, hi in ((0, a, b, d), (0, c, b, d), (1, b, a, c), (1, d, a, c)):
            if (x0 + .1 < at < x1 - .1) if axis == 0 else (y0 + .1 < at < y1 - .1):
                lines.setdefault((axis, round(at, 3)), []).append((lo, hi))
    walls = []
    for (axis, at), spans in sorted(lines.items()):
        run = []
        for lo, hi in sorted(spans):
            if run and lo <= run[-1][1] + .01:
                run[-1][1] = max(run[-1][1], hi)
            else:
                run.append([lo, hi])
        for lo, hi in run:
            walls.append((axis, at, lo, hi, put("wall", "FT-X-PART", level="L1", a=(at, lo) if axis == 0 else (lo, at), b=(at, hi) if axis == 0 else (hi, at), height=9.0)))

    def door(room, axis, at, t):
        """An old door of a room in the partition at `at`, `t` along the building's own axis."""
        w = next(w for w in walls if w[0] == axis and abs(w[1] - at) < .01 and w[2] - .01 <= t <= w[3] + .01)
        a = w[4]["a"]
        p = r3((at, t) if axis == 0 else (t, at))
        put("door", "FT-X-DOOR", host=w[4]["id"], at=round(math.dist(a, p), 3))
        item("FT-X-ELEC", *((at + half, t + 2.1) if axis == 0 else (t + 2.1, at - half)), z=3.8)
    for nm, a, b, c, d in R:
        if nm == "Old sales floor" or nm == "Old work area":
            continue
        if nm == "Old waiting room":
            door(nm, 1, d, a + 4.5)
        elif nm.startswith("Old office ") and use == "office":
            door(nm, 0, a, b + 2.4)
        else:                                                         # the rear rooms open to the front
            door(nm, 1, b, min(c - 3.2, a + 2.6) if nm != "Old toilet room" else a + 2.4)
        if nm == "Old toilet room":
            item("FT-X-FIXT", c - 1.0, d - 1.5, 270)
            item("FT-X-FIXT", c - 1.0, b + 2.2, 270)
        elif nm == "Old lunch room":
            item("FT-X-CASE", (a + c) / 2, d - 1.05, w=round(min(8.0, c - a - 2), 2))
            item("FT-X-FIXT", (a + c) / 2 + 1, d - 3.0)
        elif nm in ("Old stock room", "Old storage"):
            item("FT-X-FIXT", c - 1.1, d - 1.1)                       # the old service sink
    if use == "store":
        item("FT-X-CASE", x0 + min(10.0, (x1 - x0) * .3), y0 + 9.0, 90)
    for axis, at, lo, hi, _ in walls:
        c = max(1, round((hi - lo) / OUTLET))
        for i in range(c):
            t = lo + (hi - lo) * (i + .5) / c
            if all(math.dist(r3((at, t) if axis == 0 else (t, at)), [w["a"][k] + (w["b"][k] - w["a"][k]) * o["at"] / math.dist(w["a"], w["b"]) for k in (0, 1)]) > 1.8 for o in new if o["type"] == "FT-X-DOOR" for w in new if w["id"] == o["host"]):
                item("FT-X-ELEC", *((at - half, t) if axis == 0 else (t, at + half)), 90 if axis == 0 else 0)
    # over each old room: its ceiling, lights and air outlets, and the finish underfoot
    edge = lambda v, w0, w1: v + (0 if abs(v - w0) < .1 else half) if v < (w0 + w1) / 2 else v - (0 if abs(v - w1) < .1 else half)
    for nm, a, b, c, d in R:
        a, c = a + (half if a > x0 + .1 else 0), c - (half if c < x1 - .1 else 0)
        b, d = b + (half if b > y0 + .1 else 0), d - (half if d < y1 - .1 else 0)
        box = [(a, b), (c, b), (c, d), (a, d)]
        put("floor", "FT-X-FLOOR", level="L1", poly=box)
        put("ceiling", "FT-X-CEIL", level="L1", poly=box, height=9.0, mark=nm)
        w, q = c - a, d - b
        nx, ny = max(1, round(w / 9)), max(1, round(q / 10))
        for i in range(nx):
            for j in range(ny):
                item("FT-X-LIGHT", a + w * (i + .5) / nx, b + q * (j + .5) / ny)
        k = max(1, round(w * q / 300))
        for i in range(k):                                            # between the lights, along the longer way
            t = (i + (1 if nx * ny % 2 else .5)) / (k + (1 if nx * ny % 2 else 0))
            at = (a + w * .5 + (0 if nx % 2 == 0 else min(2.4, w / 2 - 1.1)), b + q * t) if q >= w else (a + w * t, b + q * .5 + (0 if ny % 2 == 0 else min(3.6, q / 2 - 1.1)))
            item("FT-X-AIR", *at)
    u = max(1, round(W * D / PER_UNIT))
    for i in range(u):
        lo, hi = y0 + (y1 - y0) * i / u, y0 + (y1 - y0) * (i + 1) / u
        put("item", "FT-X-RTU", level=top, p=(W * .5 + 1, (lo + hi) / 2), rot=0)
        a, b = (W * .5 + 1, lo + 5), (W * .5 + 1, hi - 5)
        put("duct", "FT-X-DUCT", level="L1", path=[a, b], z=11.0, shut=[[*r3(a), 11.0], [*r3(b), 11.0]])
    if brief["sprinklers"]:
        for nm, a, b, c, d in R:
            k = max(1, math.ceil((d - b) / 13))
            for i in range(k):
                y = b + (d - b) * (i + .5) / k
                p, q = (a + 1.5, y), (c - 1.5, y)
                put("pipe", "FT-X-SPR", level="L1", path=[p, q], z=10.2, shut=[[*r3(p), 10.2], [*r3(q), 10.2]])
    m["els"] += new


def gone(m):
    """What comes out, of any building model: [object]."""
    ph = bimphase.phases(m["els"])
    return [e for e in m["els"] if ph[e["id"]] == "demo"]


def after(m):
    """The model as it stands when the work is done, without what comes out."""
    out = {e["id"] for e in gone(m)}
    return {**m, "els": [e for e in m["els"] if e["id"] not in out]} if out else m


# ---------------------------------------------------------------- the sheet
RED, ROSE, PINK = (.72, .16, .12), (.97, .89, .87), (.995, .975, .97)
STAYS = "Outside walls, slab, roof structure and the building's main services stay."
UNPRICED = "Not in the estimate: the survey for asbestos and other hazards, taking them out, dust walls, floor protection, night work, and shutting off and capping services at the building's mains. Add them by hand where they apply."


def rows(B, out):
    """The key: [[number, item, how many, code, quantity, unit]], and each type's number. The lines are the ones the estimate prices."""
    order = {t["id"]: i for i, t in enumerate(TYPES)}
    ids = sorted({e["type"] for e in out}, key=lambda t: (order.get(t, 99), B.T[t]["name"]))
    no = {t: i + 1 for i, t in enumerate(ids)}
    lines = [r for r in bim.lines(B.m, B.sol) if r["id"].startswith("BM-X-")]
    table = []
    for t in ids:
        mine = [r for r in lines if r["id"].startswith(f"BM-X-{t}-")]
        c = sum(e["type"] == t for e in out)
        table += [[str(no[t]) if not i else "", B.T[t]["name"] if not i else "", str(c) if not i else "", r["code"], f"{r['qty']:,.0f}" if r["unit"] == "EA" else f"{r['qty']:,.1f}", r["unit"]] for i, r in enumerate(mine)] or [[str(no[t]), B.T[t]["name"], str(c), "No price yet", "-", "-"]]
    return table, no


def _view(sh, X, B, l, out, no, D, floor):
    """One plan of what comes out: the floor and walls, or the ceiling and what is over it."""
    k, S = sh.k, sh.S
    R = {e["id"]: B.R[e["id"]] for e in out if e["id"] in B.R}
    here = [(i, r) for i, r in R.items() if r["level"] == l["id"] or r["kind"] == "item" and not floor]
    tag = lambda c, t, near=9: sh.put([(c[0] + dx * k, c[1] + dy * k) for dx, dy in ((near, 0), (-near, 0), (0, near), (0, -near), (near, near), (-near, near), (near, -near), (-near, -near), (2 * near, 0), (-2 * near, 0))], str(no[t]), 7, bold=True, color=RED)
    outline = lambda r, w="medium", fill=None: sh.path([X(p) for p in r["plan"]["poly"]], w, RED, fill=fill, dash="dash", close=True)
    for i, r in here:
        if r["kind"] == ("floor" if floor else "ceiling"):
            sh.path([X(p) for p in r["plan"]["poly"]], 0, fill=PINK, close=True)
    for i, r in B.on(l):                                              # what stays
        if r["kind"] in ("wall", "column") and r.get("ph") == "old" or r["kind"] == "wall" and B.T[r["type"]]["name"].startswith("Existing"):
            sh.path([X(p) for p in r["plan"]["poly"]], "medium", fill=(.72, .72, .72), close=True)
    for i, r in here:
        if r["kind"] == "wall":
            outline(r, "medium" if floor else "thin", ROSE if floor else None)
    for i, r in here:
        if r["kind"] not in ("door", "window") or not floor:
            continue
        pl, w, t = r["plan"], r["plan"]["w"], r["plan"]["t"]
        q = lambda x, y: X(D._sq(r, x, y))
        sh.path([q(-w / 2, -t / 2), q(w / 2, -t / 2), q(w / 2, t / 2), q(-w / 2, t / 2)], "medium", RED, fill=D.WHITE, close=True)
        if r["kind"] == "window":
            sh.line(q(-w / 2, 0), q(w / 2, 0), "thin", RED)
        elif pl["leaf"]:
            sy, sx = (1 if pl["flip"] & 1 == 0 else -1), (1 if pl["flip"] & 2 == 0 else -1)
            for h, dd in ([(-w / 2 * sx, w * sx)] if pl["leaf"] == 1 else [(-w / 2, w / 2), (w / 2, -w / 2)]):
                arc = [q(h + dd * math.cos(a * math.pi / 26), sy * abs(dd) * math.sin(a * math.pi / 26)) for a in range(14)]
                sh.path(arc, "thin", RED, dash="dash")
                sh.line(q(h, 0), arc[-1], "medium", RED)
    for i, r in here:
        low = r["z"][0] < l["elev"] + 6
        if r["kind"] in ("duct", "pipe") and not floor:
            sh.path([X(p) for p in r["plan"]["path"]], "heavy" if r["kind"] == "duct" else "thin", RED, dash="dash" if r["kind"] == "duct" else "center")
        elif r["kind"] in ("beam", "railing", "stair", "footing", "shape") and floor and (r["plan"].get("poly") or r["plan"].get("path")):
            sh.path([X(p) for p in r["plan"].get("poly") or r["plan"]["path"]], "medium", RED, dash="dash", close=bool(r["plan"].get("poly")))
        elif r["kind"] in ("item", "column") and low == floor and r["level"] == l["id"]:
            if r["plan"].get("poly") and max(r["q"].get("width") or 1, 0) >= .6:
                outline(r, "thin", D.WHITE)
            else:
                sh.circle(X(B.E[i]["p"]), 2.6 * k, "medium", RED, fill=D.WHITE)
        elif r["kind"] == "item" and not floor and r["level"] != l["id"]:
            outline(r, "heavy")
    for i, r in here:                                                 # the lettering keeps off what is drawn
        if r["kind"] in ("wall", "item") and r["plan"].get("poly") and (r["kind"] == "wall" or (r["z"][0] < l["elev"] + 6) == floor):
            q = [X(p) for p in r["plan"]["poly"]]
            sh.taken.append((min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)))
        elif r["kind"] in ("duct", "pipe") and not floor:
            q = [X(p) for p in r["plan"]["path"]]
            sh.taken.append((min(p[0] for p in q), min(p[1] for p in q) - 2 * k, max(p[0] for p in q), max(p[1] for p in q) + 2 * k))
    # names first, then the numbers of the key, large things before small ones
    for i, r in here:
        if r["kind"] == ("floor" if floor else "ceiling"):
            p = r["plan"]["poly"]
            c = X((sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p)))
            nm = next((B.E[j].get("mark") for j, o in R.items() if o["kind"] == "ceiling" and G.inside((sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p)), o["plan"]["poly"])), None) or B.T[r["type"]]["name"]
            say = f"{no[r['type']]}: {'floor finish' if floor else 'ceiling'}, {r['q']['area']:,.0f} SF"
            w, h = max(sh.len(nm, S["small"], True), sh.len(say, S["small"] * .92)) / 2 + 2 * k, 11 * k
            Q = [X(q) for q in p]
            a0, b0, a1, b1 = min(q[0] for q in Q) + w, min(q[1] for q in Q) + h, max(q[0] for q in Q) - w, max(q[1] for q in Q) - h
            spots = [(a0 + (a1 - a0) * u / 8, b0 + (b1 - b0) * v / 24) for u in range(9) for v in range(25)] if a1 > a0 and b1 > b0 else [c]
            hit = lambda q: sum(max(0, min(q[0] + w, t[2]) - max(q[0] - w, t[0])) * max(0, min(q[1] + h, t[3]) - max(q[1] - h, t[1])) for t in sh.taken)
            c = min(spots, key=lambda q: (round(hit(q)), math.dist(q, c)))
            sh.text(c[0], c[1] - 5 * k, nm, S["small"], True, anchor="m", box=True)
            sh.text(c[0], c[1] + 5.5 * k, say, S["small"] * .92, color=RED, anchor="m", box=True)
    for want in (("wall", "window", "door"), ("duct", "pipe"), ("item", "column", "stair", "railing", "beam", "footing", "shape")):
        for i, r in here:
            if r["kind"] not in want or r["kind"] in ("wall", "door", "window", "stair", "railing", "beam", "footing", "shape") and not floor or r["kind"] in ("duct", "pipe") and floor or r["kind"] in ("item", "column") and (r["z"][0] < l["elev"] + 6) != floor:
                continue
            pl = r["plan"]
            c = pl.get("c") or (B.E[i]["p"] if B.E[i].get("p") else None)
            if not c:
                P = [B.E[i]["a"], B.E[i]["b"]] if B.E[i].get("a") else pl.get("path") or pl.get("poly")
                c = (P[0][0] * .62 + P[-1][0] * .38, P[0][1] * .62 + P[-1][1] * .38)
            tag(X(c), r["type"], 9 if r["kind"] != "door" else 12)


def plan(sh, B, S, info, l):
    """The demolition plan of one floor: walls and floor on one view, the ceiling and what is over it on another, and the key."""
    import drawmep
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 372 * k
    X1 = x1 - nw
    ids = {e["id"] for e in gone(B.m)}
    out = [B.E[i] for i in B.E if i in ids and i in B.R]
    b = (B.box[0] - 2, B.box[1] - 2, B.box[2] + 2, B.box[3] + 2)
    side = [(x0, y0, (x0 + X1) / 2 - 8 * k, y1), ((x0 + X1) / 2 + 8 * k, y0, X1, y1)]
    pile = [(x0, y0, X1, (y0 + y1) / 2 - 4 * k), (x0, (y0 + y1) / 2 + 4 * k, X1, y1)]
    boxes = max((side, pile), key=lambda q: drawmep._place(sh, q[0], b, S["plan_scale"], D)[2])
    table, no = rows(B, out)
    for n, (bx, floor, t) in enumerate(zip(boxes, (True, False), ("Take out: walls, doors, floor", "Take out: ceiling and above")), 1):
        X, label, _ = drawmep._place(sh, bx, b, S["plan_scale"], D)
        _view(sh, X, B, l, out, no, D, floor)
        sh.view_title(bx[0] + 4 * k, bx[3] - 14 * k, n, t, label)
    nx = X1 + 18 * k
    y, _ = D.table(sh, nx, y0, x1 - nx, "What comes out", ["Key", "Item", "No.", "BidLine code", "Quantity", "Unit"], table, [.6, 2.9, .6, 2.15, 1.2, .7], y1 - 200 * k, S["note"] * .9)
    y = sh.para(nx, y + 7 * k, "Red and dashed comes out, gray stays. The numbers on the plans are the keys above. The table holds the same quantities as the estimate.", x1 - nx, S["small"]) + 8 * k
    fit = any(e["type"].startswith("FT-X-") for e in out)
    sh.notes(nx, y, x1 - nx, "Demolition notes", [
        *(["The rooms that come out are assumed, not measured. Walk the space, then move, add or delete them in the building model; the plan and the estimate follow."] if fit else []),
        *([STAYS] if fit else ["What is gray stays. Protect it."]),
        "Have the space surveyed for asbestos and other hazards before anything is taken down. Stop and test if something suspect turns up.",
        "Shut off, lock and tag power, water, gas and sprinklers with the landlord before cutting. Cap pipes and make wires safe at the source.",
        "Check that a wall carries nothing before it comes down.", *(["The new storefront and doors go in the openings that are there. Close them for the night whenever the old ones are out."] if any(e["type"] == "FT-X-GLASS" for e in out) else []),
        "Patch what stays where something came off it, and keep both ways out open while people work.", UNPRICED], S["small"] * 1.06, bottom=y1)
