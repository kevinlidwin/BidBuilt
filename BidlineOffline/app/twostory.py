"""Two-story houses for drawgen.py: the same kind of model, laid out around a stair.

A hall runs front to back through the middle with the stair along one side of it. Downstairs: living room at the front and
kitchen behind it on one side, a den (or a fifth bedroom) and a family room on the other, a bath at the back of the hall.
Upstairs the hall reaches both sides past the two ends of the stair opening, so every bedroom has its own door on it, and
the hall bath stands over the one below. A garage is a one-story wing with its own roof, or carries rooms of its own, which a
passage off the upstairs hall leads to. A basement lies under the house, not under the garage; its stair runs under the main one.

The arrangement is worked out from the rules in this file and the numbers drawlearn.py holds; nothing is copied from a plan.
Feet. x runs along the front, y from the street to the back, both from the outside corner of the house."""
import math
from types import SimpleNamespace

import bim
import drawbelow
import drawmep
import drawsite
import drawgen as D
import fitout
import smalltwo
from drawbelow import APRON, DOWN, DROP, FLOOR, RISERS0, RUN0, WALL0

RISE = 9.0 + 12.59375 / 12      # floor to floor: a 9 ft plate and the wood floor on it
BAY = 8.3                       # the stair hall, between wall centers
STAIR = 3.5
RISERS, TREAD = 17, 11 / 12     # 7 1/8 in risers
RUN = (RISERS - 1) * TREAD
CLEAR = 9.0 - 6.75              # how high the nosings may be where the floor above ends
FOYER = 4.3                     # clear floor from the front door wall to the first riser
CROSS = 3.9                     # the hall past the head of the stair
STRIP = 6.2                     # the primary bath and closet, between wall centers
CLOSET = 2.3
GARAGE_DEPTH, SETBACK = 23.5, 2.0
SF = (1850, 3200)
PASS = 4.0                      # the passage to the rooms over the garage, between wall centers
TYPES = [
    D._t("DG-S-HOUSE", "stair", "Wood stair, 3'-6\" wide", "#B48E5E", [["WD-STAIR", "risers", 1]], w=STAIR, build="closed", rmax=7.75, tread=11),
]


def lines(c, brief):
    """Where the walls stand for one arrangement, by name."""
    te = c["te"]
    if c.get("small"):
        return smalltwo.lines(c)
    y0 = te + FOYER + c["slack"]
    yt = y0 + RUN
    yb = yt + CROSS
    xa, xb = c["wl"], c["wl"] + BAY
    return {**c, "xa": xa, "xb": xb, "W": xb + c["wr"], "y0": y0, "yt": yt, "yb": yb}


def candidates(brief, want, near=.07):
    te = {t["id"]: t for t in bim.library()["types"]}[D.EXT[brief["walls"]]]["thick"] / 12
    four, S, G = brief["beds"] >= 4, brief["sf"], D.GARAGE[brief["garage"]]
    over, more = PASS if brief["over"] else 0, G * GARAGE_DEPTH if brief["over"] else 0    # what the rooms over the garage take, and add
    strip = STRIP if brief["baths"] >= 2 else 5.0
    out = []
    lg = lambda a, k, w=1.0: w * math.log(a / want[k]) ** 2
    for d2 in range(58, 72):
        dd = d2 / 2
        slack = max(0.0, min(2.4, dd - te - FOYER - RUN - CROSS - te - 6.6))
        back = dd - 2 * te - FOYER - slack - RUN - CROSS          # depth of the bath behind the hall
        if back < 5.3:
            continue
        yb = te + FOYER + slack + RUN + CROSS
        for wl2 in range(23, 37):
            for wr2 in range(21, 37):
                wl, wr = wl2 / 2, wr2 / 2
                if wl < te + 11.4:                                    # the bath and closet strip, and the kitchen's back wall
                    continue
                W = wl + BAY + wr
                area = 2 * W * dd + more
                if S and abs(math.log(area / S)) > near or not S and area > SF[1] + more:
                    continue
                fl, fr = wl - te - .19, wr - te - .19
                for flip in (False, True) if four and not over else (True,):
                    # upstairs left, from the street: bedroom, bath and closet, bedroom. The back room's door must reach the hall.
                    if four:
                        p = yb - 3.4 - strip if not flip else max(10.6 + te, min(12.5, yb - 3.4 - strip - over))
                        big, small = (p - te, dd - p - strip - te) if not flip else (dd - p - over - strip - te, p - te)
                        if small < 9.6 or big < 11:
                            continue
                    else:
                        p = 7.2 + max(0, dd - 30) * .5
                        big, small = dd - p - over - strip - te, 0
                        if big < 11:
                            continue
                    s = max(te + 11.2, min(yb - CROSS - CLOSET - .3, dd * .5))
                    beds = [fr * (s - te - CLOSET), fr * (dd - s - te - CLOSET)] + ([fl * (small - CLOSET)] if four else [])
                    if min(beds) < 78:
                        continue
                    for yk2 in range(26, 36, 2):
                        yk = yk2 / 2
                        if yk > yb - CROSS + .1:
                            continue
                        if brief["garage"] and fl * (dd - yk - te) > 330:         # no window beside the garage, so less glass
                            continue
                        rooms = [lg(fl * (yk - te), "living", 1.5), lg(fl * (dd - yk - te), "kitchen", 1.5), lg(fl * big, "bed1", 1.5)] + [lg(b, "bed") for b in beds]
                        e = sum(rooms) / len(rooms) + 4 * max(0, max(beds) / (fl * big) - .9)
                        sides = [fl / (yk - te), fl / (dd - yk - te), fl / big, fr / (s - te)]
                        shape = sum(max(0, abs(math.log(q)) - .35) ** 2 for q in sides) / len(sides)
                        cost = 6 * e + 5 * shape + .6 * abs(W / dd - 1.2) + .1 * abs(wl - wr) / 4 + (2.5 * abs(math.log(area / S)) if S else 0)
                        out.append({"cost": cost, "D": dd, "wl": wl, "wr": wr, "p": p, "s": s, "yk": yk, "strip": strip, "slack": slack, "te": te, "flip": flip,
                                    "f": D.features(dd, W, wl + BAY, yk, not flip, 0, 0, W)})
    return out


def choose(brief, want, taste=None):
    small = smalltwo.asked(brief)
    C = smalltwo.candidates(brief, want) if small else candidates(brief, want)
    more = D.GARAGE[brief["garage"]] * GARAGE_DEPTH if brief["over"] else 0
    if not C and small:
        fit = next((S for S in range(math.ceil(brief["sf"] / 25 + .1) * 25, smalltwo.SF[1], 25) if smalltwo.candidates({**brief, "sf": S}, want)), smalltwo.SF[1])
        raise D.DrawError(f"No arrangement of {brief['sf']:,} SF fits on two floors with these rooms. About {fit:,} SF does" + (", or leave the basement unfinished." if brief["finish"] else "."))
    if not C and brief["sf"]:                                       # nothing at that size: the nearest that works
        C = candidates(brief, want, .25)
        off = lambda c: abs(math.log((2 * c["D"] * (c["wl"] + BAY + c["wr"]) + more) / brief["sf"]))
        near = min(map(off, C), default=0)
        C = [c for c in C if off(c) < near + .02]
    if not C:
        raise D.DrawError(f"No two-story arrangement fits. Try an area between {SF[0] + more:,.0f} and {SF[1] + more:,.0f} SF, or leave the area empty and let BidLine set it.")
    for c in C:
        c["score"] = c["cost"] - .06 * sum((taste or {}).get(k, 0) * v for k, v in c["f"].items())
    C.sort(key=lambda c: c["score"])
    picks = []
    for c in C:
        if all(c["flip"] != q["flip"] or abs(c["D"] - q["D"]) >= 1.5 or abs(c["wl"] - q["wl"]) >= 1.5 or abs(c["yk"] - q["yk"]) >= 2 for q in picks):
            picks.append(c)
            if len(picks) >= 12 or c["score"] > C[0]["score"] + 1.2:
                break
    return picks[brief["seed"] % len(picks)], len(picks), len(C)


def build(brief, want, taste=None):
    """(model, what was decided), the same shape as drawgen.build()."""
    c, options, tried = choose(brief, want, taste)
    c = lines(c, brief)
    dd, W, xa, xb, y0, yt, yb, te = (c[k] for k in ("D", "W", "xa", "xb", "y0", "yt", "yb", "te"))
    tuck = c.get("tuck") or 0.0                                     # how far back a garage under the front rooms reaches
    G, ext, ho, TI = 0 if tuck else D.GARAGE[brief["garage"]], D.EXT[brief["walls"]], te / 2, D.TI
    beds, baths = brief["beds"], brief["baths"]
    cellar, over = brief["basement"], bool(brief["over"] and G)
    low = -APRON if cellar else 0.0                                 # the garage slab
    lib = {t["id"]: t for t in bim.library()["types"]}
    m = bim.new_model(brief["name"] or "House")
    m["levels"] = [{"id": "L1", "name": "First floor", "elev": 0.0}, {"id": "L2", "name": "Second floor", "elev": round(RISE, 4)}, {"id": "L3", "name": "Plate", "elev": round(RISE + D.PLATE, 4)}]
    if cellar:
        m["levels"].insert(0, {"id": "L0", "name": "Basement", "elev": round(-DOWN, 4)})
    flat = smalltwo.shared(brief)
    m["types"] = [dict(t) for t in D.TYPES + TYPES] + ([smalltwo.party(te)] if flat else []) + ([smalltwo.over_garage()] if tuck or brief["over"] and G else []) + ([dict(smalltwo.GARAGE_WALL)] if tuck else []) + ([] if cellar else [dict(smalltwo.THICK)]) + (drawbelow.types(brief) if cellar else []) + D.framing_types()
    els, rooms = [], []
    flipx = brief["mirror"]
    mx = (lambda x: W - G - x) if flipx else (lambda x: x)
    r3 = lambda v: round(float(v), 4)

    def add(kind, typ=None, **kw):
        e = {"id": f"g{len(els) + 1}", "kind": kind, **({"type": typ} if typ else {})}
        for k, v in kw.items():
            if v is None:
                continue
            if k in ("a", "b", "p"):
                v = [r3(mx(v[0])), r3(v[1])]
            elif k in ("poly", "path"):
                v = [[r3(mx(x)), r3(y)] for x, y in v]
            elif k == "holes":
                v = [[[r3(mx(x)), r3(y)] for x, y in h] for h in v]
            elif k == "rot" and flipx:
                v = -v % 360
            e[k] = v
        els.append(e)
        return e

    def wall(lv, ax, ay, bx, by):
        return add("wall", D.INN, level=lv, a=[ax, ay], b=[bx, by], height=D.PLATE)

    def opening(host, x, y, typ, kind="door", swing=None, toward=None, sill=None):
        a, b = host["a"], host["b"]
        q, LL = (mx(x), y), math.dist(a, b)
        u = ((b[0] - a[0]) / LL, (b[1] - a[1]) / LL)
        at = (q[0] - a[0]) * u[0] + (q[1] - a[1]) * u[1]
        f = 0
        if swing:
            f |= 0 if (mx(swing[0]) - q[0]) * -u[1] + (swing[1] - q[1]) * u[0] > 0 else 1
        if toward:
            f |= 2 if (mx(toward[0]) - q[0]) * u[0] + (toward[1] - q[1]) * u[1] > 0 else 0
        return add(kind, typ, host=host["id"], at=r3(at), flip=f, sill=sill)

    def room(lv, name, x, y, fin, key, **kw):
        fl, cl, ba, wa = D.finish(fin) if fin else ("FLR-SEAL", None, None, None)
        rooms.append((add("room", level=lv, p=[x, y], name=name, floor=fl, ceiling=cl, base_f=ba, walls=wa, **kw)["id"], key))

    def item(lv, typ, x, y, rot=0, **kw):
        return add("item", typ, level=lv, p=[x, y], rot=rot, **kw)
    # the outside walls of both floors; the garage wing leans on the left one
    corner = [(ho, ho), (W - ho, ho), (W - ho, dd - ho), (ho, dd - ho)]
    out = {lv: {nm: add("wall", "DG-PARTY" if nm in flat else ext, level=lv, a=corner[a], b=corner[b], **({"top": "L2", "base": r3(-FLOOR) if cellar else None} if lv == "L1" else {})) for nm, a, b in (("front", 0, 1), ("right", 1, 2), ("rear", 2, 3), ("left", 3, 0))} for lv in ("L1", "L2")}
    win = lambda lv, side, v, typ="DG-N-3050": opening(out[lv][side], *{"front": (v, ho), "rear": (v, dd - ho), "left": (ho, v), "right": (W - ho, v)}[side], typ, "window")

    def lit(lv, side, x0, x1, area, flank=None, ys=()):
        """Two windows on the front or back, and more on the side wall until the glass passes the rule."""
        for f in (.27, .73) if flank or area < 295 else (.2, .5, .8):
            win(lv, side, x0 + (x1 - x0) * f)
        need = max(0, math.ceil(area * D.LIGHT * 1.08 / 12) - 2)
        for y in ys[:max(1, need)] if flank else ():
            win(lv, flank, y)
    def closet(lv, x0, x1, y, s, name="Closet", bay=None):
        """A closet across a room, standing on the wall at y and reaching s (+1 back, -1 front). bay: the x of the room's door
        when the closet has to stop beside it."""
        if bay is not None:
            cx = bay + (3.5 if bay < (x0 + x1) / 2 else -3.5)
            wall(lv, cx, y, cx, y + s * CLOSET)
            x0, x1 = (cx, x1) if bay < cx else (x0, cx)
        f = wall(lv, x0, y + s * CLOSET, x1, y + s * CLOSET)
        n = 2 if x1 - x0 > 12.4 else 1
        for i in range(n):
            q = x0 + (x1 - x0) * (i + .5) / n
            opening(f, q, y + s * CLOSET, "DG-BIFOLD" if (x1 - x0) / n > 5.9 else "DG-WD-2468", swing=(q, y + s * 9))
        room(lv, name, (x0 + x1) / 2, y + s * CLOSET / 2, "bed", "closet")

    def bath(lv, name, x0, x1, ya, yz, door, tub="DG-TUB"):
        """A bath with the tub across its far end and the basin and water closet on the outside wall (yz)."""
        room(lv, name, (x0 + x1) / 2, (ya + yz) / 2, "wet", "bath")
        opening(door, x0 + 1.75, ya, "DG-WD-2468", swing=(x0 + 1.75, ya + (3 if yz > ya else -3)), toward=(x0, ya))
        s = 1 if yz > ya else -1
        rot = 0 if s > 0 else 180
        item(lv, tub, x1 - TI / 2 - 1.34, yz - s * 2.55, 90)
        item(lv, "I-WC", x1 - TI / 2 - 2.67 - 1.35, yz - s * 1.2, rot)
        item(lv, "I-LAV", x0 + TI / 2 + 1.75, yz - s * .76, rot, w=2.5)

    if c.get("small"):                                              # one room wide beside the stair: smalltwo.py lays out both floors
        xp, hx0, hx1, hy, yt, sw, yt1 = smalltwo.rooms(SimpleNamespace(c=c, brief=brief, add=add, wall=wall, opening=opening, room=room, item=item, out=out, win=win, lit=lit, closet=closet, bath=bath, flipx=flipx, W=W, dd=dd, te=te, ho=ho, G=G, xa=xa))
        h0 = hy
    else:
        sw, yt1 = ((xa + .3, te + 2.2), (xb - .3, yt + .3)), yt
        # the walls along the hall stand over each other; so do the ones around the baths behind it
        side = {lv: (wall(lv, xa, ho, xa, dd - ho), wall(lv, xb, ho, xb, dd - ho)) for lv in ("L1", "L2")}
        behind = {lv: wall(lv, xa, yb, xb, yb) for lv in ("L1", "L2")}
        xp = (xa + TI / 2 + xb - TI / 2 - STAIR) / 2                    # middle of the way beside the stair
        xs = xb - TI / 2 - STAIR / 2
        yc = (yt + yb) / 2
        stair = add("stair", "DG-S-HOUSE", level="L1", p=[xs, y0], dir=90, risers=RISERS, guard="none")
        add("railing", "H-WOOD", level="L1", stair=stair["id"], side="right" if flipx else "left")
        hy = y0 + (CLEAR / (RISE / RISERS) - 1) * TREAD                 # the floor above opens where 6'-9" is left over the line of the nosings
        hx0, hx1 = xb - TI / 2 - STAIR, xb - TI / 2
        add("railing", "H-WOOD", level="L2", path=[[hx1, hy - .12], [hx0 - .12, hy - .12], [hx0 - .12, yt]])
        opening(out["L1"]["front"], xp, ho, "DG-ENTRY", swing=(xp, 5), toward=(xa, ho))
        if cellar:                                                      # closed in under the main stair, with its door at the back of the hall
            f0 = yt - RUN0
            h0 = f0 + (((WALL0 - 6.75) / (DOWN / RISERS0)) - 1) * TREAD
            xw = hx0 - TI / 2
            under = add("stair", "DG-S-BASE", level="L0", p=[xs, f0], dir=90, risers=RISERS0, guard="none")
            add("railing", "H-WOOD", level="L0", stair=under["id"], side="right" if flipx else "left")
            wall("L1", xw, h0 - TI / 2, xw, yt + TI / 2)
            head = wall("L1", xw, yt + TI / 2, xb, yt + TI / 2)
            add("wall", D.INN, level="L1", a=[xw, h0 - TI / 2], b=[xb, h0 - TI / 2], height=2.0)
            opening(head, xs, yt + TI / 2, "D-WD-2868", swing=(xs, yt + 3), toward=(xb, yt))
            room("L1", "Basement stair", xs, (h0 + yt) / 2, "dry", "stair")

        # ---- first floor, left: living room at the street, kitchen behind it
        room("L1", "Stair hall", xp, (y0 + yt) / 2, "dry", "hall")
        ks = wall("L1", ho, c["yk"], xa, c["yk"])
        opening(side["L1"][0], xa, (te + c["yk"]) / 2, "DG-OPEN6")
        opening(ks, xa / 2 + 1.2, c["yk"], "DG-OPEN6")
        opening(side["L1"][0], xa, yc, "DG-OPEN3")
        room("L1", "Living room", xa / 2, c["yk"] / 2, "dry", "living")
        lit("L1", "front", te, xa, (xa - te) * (c["yk"] - te), None if G else "left", (c["yk"] * .5, c["yk"] * .78))
        room("L1", "Kitchen and dining", xa / 2, (c["yk"] + dd) / 2, "dry", "kitchen")
        D.kitchen(lambda t, x, y, rot=0, **kw: item("L1", t, x, y, rot, **kw), opening, {"rear": out["L1"]["rear"], "left": out["L1"]["left"]}, xa, bool(G), dd, c["yk"], te, te)
        # right: den or bedroom at the street, family room behind it
        five = beds >= 5
        yr = te + (11.6 + CLOSET if five else max(10.5, min(14, (dd - te) * .44)))
        wall("L1", xb, yr, W - ho, yr)
        xm = (xb + W - te) / 2
        dy = te + FOYER / 2 - .1
        opening(side["L1"][1], xb, dy, "D-WD-2868", swing=(xb + 3, dy), toward=(xb, te))

        if five:
            closet("L1", xb, W - ho, yr, -1)
            room("L1", "Bedroom 5", xm, (te + yr - CLOSET) / 2, "bed", "bed")
        else:
            room("L1", "Den", xm, (te + yr) / 2, "bed", "den")
        lit("L1", "front", xb, W - te, (W - te - xb) * (yr - te), "right", ((te + yr) / 2,))
        opening(side["L1"][1], xb, yc, "DG-OPEN3")
        room("L1", "Family room", xm, (yr + dd) / 2 + 1, "dry", "family")
        lit("L1", "rear", xb, W - te, (W - te - xb) * (dd - yr), "right", ((yt + dd) / 2 + 1, yr + 5.6))
        if not G and not cellar:                                        # the water heater and air handler behind folding doors
            x0 = W - ho - 7.7
            wall("L1", x0, yr, x0, yr + 2.9)
            f = wall("L1", x0, yr + 2.9, W - ho, yr + 2.9)
            opening(f, (x0 + W - te) / 2, yr + 2.9, "DG-BIFOLD", swing=((x0 + W) / 2, yr + 9))
            room("L1", "Utility", (x0 + W - te) / 2, yr + 1.45, "wet", "utility")
            item("L1", "I-WH", W - te - 1.2, yr + 1.3)
            item("L1", "DG-AHU", x0 + 1.4, yr + 1.3)
            item("L1", "DG-PANEL", x0 - 1.4, yr + TI / 2 + .22, 0)

        # ---- behind the hall: baths over each other
        inn = dd - te
        if baths >= 3:
            bath("L1", "Bath 3", xa, xb, yb, inn, behind["L1"])
            win("L1", "rear", xa + 4.2, "DG-N-2020")
        else:
            xq = xb - 3.0
            wall("L1", xq, yb, xq, dd - ho)
            opening(behind["L1"], xa + 1.75, yb, "DG-WD-2468", swing=(xa + 1.75, yb + 3), toward=(xa, yb))
            room("L1", "Half bath", (xa + xq) / 2, (yb + inn) / 2, "wet", "half")
            item("L1", "I-LAV", xa + TI / 2 + 1.05, inn - .76)
            item("L1", "I-WC", xq - TI / 2 - 1.3, inn - 1.2)
            win("L1", "rear", (xa + xq) / 2, "DG-N-2020")
            opening(behind["L1"], (xq + xb) / 2, yb, "DG-WD-2468", swing=((xq + xb) / 2, yb + (3 if cellar else -3)), toward=(xb, yb))
            room("L1", "Closet", (xq + xb) / 2, (yb + inn) / 2, "bed", "closet")
        bath("L2", "Bath 2" if baths >= 2 else "Bath", xa, xb, yb, inn, behind["L2"])
        win("L2", "rear", xa + 4.2, "DG-N-2020")

        # ---- second floor
        room("L2", "Hall", xp, (y0 + yt) / 2 + 2, "dry", "hall")
        four, flip, p, st = beds >= 4, c["flip"], c["p"], c["strip"]
        if over:                                                        # the passage to the rooms over the garage
            yg = p + PASS / 2
            wall("L2", ho, p, xa, p)
            opening(side["L2"][0], xa, yg, "DG-OPEN3")
            room("L2", "Passage", xa / 2, yg, "dry", "hall")
            opening(out["L2"]["left"], ho, yg, "D-WD-2868", swing=(-3, yg), toward=(ho, p + PASS))
        p4 = p                                                          # the front rooms end here; the bath and closet strip starts past the passage
        p += PASS if over else 0
        wall("L2", ho, p, xa, p)
        wall("L2", ho, p + st, xa, p + st)
        lo, hi = els[-2], els[-1]                                       # the two walls of the bath and closet strip
        left = None if G else "left"
        n = 2

        def bedroom(name, key, x0, x1, ya, yz, street, hallx, doory, flank, clos=None):
            """ya to yz: its clear depth without the closet."""
            opening(side["L2"][0 if hallx == xa else 1], hallx, doory, "D-WD-2868", swing=(hallx + (3 if hallx == xb else -3), doory), toward=(hallx, doory - 1 if street else doory + 1))
            room("L2", name, (x0 + x1) / 2, (ya + yz) / 2, "bed", key)
            mid = (ya + yz) / 2
            lit("L2", "front" if street else "rear", x0, x1, (x1 - x0) * (yz - ya), flank, (mid, mid + 4))
        if flip:                                                        # the primary bedroom at the back
            door, ps, py = hi, (p + st, dd - te), (p + st + dd) / 2
            bedroom("Primary bedroom", "bed1", te, xa, p + st, dd - te, False, xa, max(p + st + 1.9, yc - .4) if p + st + 1.9 < yc else p + st + 1.9, left)
        else:
            door, ps, py = lo, (te, p), p / 2
            bedroom("Primary bedroom", "bed1", te, xa, te, p, True, xa, p - 2.0, left)
        s, ya = (-1, p + st) if flip else (1, p)                        # the strip is entered from the primary bedroom
        if baths >= 2:
            xc = te + 8.0
            wall("L2", xc, p, xc, p + st)
            far = (p if flip else p + st) + (TI / 2 if flip else -TI / 2)
            bath("L2", "Bath 1", te - TI / 2, xc, ya, far, door, "DG-SHOWER")
            if not G:
                win("L2", "left", (p + p + st) / 2, "DG-N-2020")
            opening(door, (xc + xa) / 2, ya, "DG-WD-2468", swing=((xc + xa) / 2, ya + s * 3), toward=(xa, ya))
            room("L2", "Closet 1", (xc + xa) / 2, p + st / 2, "bed", "closet1")
        else:
            opening(door, xa / 2, ya, "D-WD-2868", swing=(xa / 2, ya + s * 3), toward=(xa, ya))
            room("L2", "Closet 1", xa / 2, p + st / 2, "bed", "closet1")
        # right: a bedroom at each end, closets back to back between them
        sr = c["s"]
        wall("L2", xb, sr, W - ho, sr)
        yl = te + 3.55                                                  # front of the laundry closet, where there is one
        fd = (yl if four else te) + 1.9 if hy - te < 6.5 else hy - 2.0
        n2 = "Den" if beds < 3 else "Bedroom 2"
        closet("L2", xb, W - ho, sr, -1)
        bedroom(n2, "den" if beds < 3 else "bed", xb, W - te, te, sr - CLOSET, True, xb, min(fd, sr - CLOSET - 1.9), "right")
        closet("L2", xb, W - ho, sr, 1)
        bedroom("Bedroom 3" if beds >= 3 else "Bedroom 2", "bed", xb, W - te, sr + CLOSET, dd - te, False, xb, max(yc, sr + CLOSET + 1.8), "right")
        if four and flip:                                               # the fourth bedroom is at the street
            closet("L2", ho, xa, p4, -1, bay=xa if p4 - CLOSET < yl + 3.4 else None)
            bedroom("Bedroom 4", "bed", te, xa, te, p4 - CLOSET, True, xa, p4 - 1.95 if p4 - CLOSET < yl + 3.4 else yl + 1.9, left)
        elif four:
            closet("L2", ho, xa, p + st, 1, bay=xa)
            bedroom("Bedroom 4", "bed", te, xa, p + st + CLOSET, dd - te, False, xa, p + st + 1.75, left)
        x0 = xa + TI / 2
        if four:                                                        # washer and dryer in a closet over the front door
            f = wall("L2", xa, yl, xb, yl)
            opening(f, (xa + xb) / 2, yl, "DG-BIFOLD", swing=((xa + xb) / 2, yl + 3))
            room("L2", "Laundry", xb - 1.7, (te + yl) / 2, "wet", "laundry")
            item("L2", "DG-WASH", xa + 1.45, te + 1.35, 180)
            item("L2", "DG-DRY", xa + 3.8, te + 1.35, 180)
            win("L2", "front", xp, "DG-N-2020")
        else:
            yq = min(p4 - 1.9, te + 3.4)
            opening(side["L2"][0], xa, yq, "D-WD-2868", swing=(xa - 3, yq), toward=(xa, te))
            room("L2", "Laundry", xa / 2, (te + p4) / 2, "wet", "laundry")
            item("L2", "DG-WASH", te + 1.35, p4 - TI / 2 - 1.35)
            item("L2", "DG-DRY", te + 3.75, p4 - TI / 2 - 1.35)
            for f in (.27, .73):
                win("L2", "front", te + (xa - te) * f)
            win("L2", "front", xp)
    # ---- floors, roofs, foundation
    box = [[0, 0], [W, 0], [W, dd], [0, dd]]
    wing = [[-G, SETBACK], [0, SETBACK], [0, SETBACK + GARAGE_DEPTH], [-G, SETBACK + GARAGE_DEPTH]]
    edge = [(corner_, wall_) for corner_, wall_ in zip(range(4), range(1, 5))]
    q = 5 / 12 if cellar else 4 / 12
    base = [(q, q), (W - q, q), (W - q, dd - q), (q, dd - q)]
    runs, wings = [(base[a], base[b % 4]) for a, b in edge], []
    if G:
        gy0, gy1 = SETBACK, SETBACK + GARAGE_DEPTH
        gp = [(0, gy0 + ho), (-G + ho, gy0 + ho), (-G + ho, gy1 - ho), (0, gy1 - ho)]
        ring = lambda lv, **kw: [add("wall", ext, level=lv, a=(ho, gp[0][1]), b=gp[1], **kw), add("wall", ext, level=lv, a=gp[1], b=gp[2], **kw), add("wall", ext, level=lv, a=gp[2], b=(ho, gp[3][1]), **kw)]
        gw = ring("L1", base=low or None, top="L2" if over else None)
        room("L1", "Garage", -G / 2, (gy0 + gy1) / 2, "garage", "garage", height=round(D.PLATE - low, 4) if cellar else None)
        opening(gw[0], -G / 2, gy0 + ho, "DG-OH-1607" if G > 18 else "DG-OH-0907", sill=low or None)
        yg = min(c["yk"] + 2.1, gy1 - te - 2)
        opening(out["L1"]["left"], ho, yg, "DG-ENTRY", swing=(3 if cellar else -3, yg), toward=(ho, c["yk"]))
        if not (cellar and brief["walkout"]):                       # there the back of the garage stands over the low ground
            opening(gw[2], -G + 3, gy1 - ho, "DG-ENTRY", swing=(-G + 3, gy1 - 5), toward=(-G, gy1), sill=low or None)
        if cellar:
            add("stair", "DG-S-GAR", level="L1", p=[-2 * TREAD, yg], dir=180 if flipx else 0, risers=2, height=APRON, offset=low, guard="none")
        else:
            item("L1", "I-WH", -1.5, gy1 - te - 1.4)
            item("L1", "DG-AHU", -4.0, gy1 - te - 1.3)
            item("L1", "DG-PANEL", -.22, yg - 3.8, 90)
        q = 4 / 12
        wings = [((0, gy0 + q), (-G + q, gy0 + q)), ((-G + q, gy0 + q), (-G + q, gy1 - q)), ((-G + q, gy1 - q), (0, gy1 - q))] if cellar else [((q, gy0 + q), (-G + q, gy0 + q)), ((-G + q, gy0 + q), (-G + q, gy1 - q)), ((-G + q, gy1 - q), (q, gy1 - q))]
    if over:                                                        # rooms on the garage: one, or two with a wall between them
        uw = ring("L2")
        y2 = gy0 + te + 13.6
        if G > 18:
            mid = wall("L2", 0, y2, -G + ho, y2)
            opening(mid, -4.0, y2, "D-WD-2868", swing=(-4.0, y2 + 3), toward=(0, y2))
            room("L2", "Study", -G / 2, (y2 + gy1) / 2, "bed", "den")
            for f in (.3, .7):
                opening(uw[2], -G * f, gy1 - ho, "DG-N-3050", "window")
        room("L2", "Bonus room", -G / 2, (gy0 + (y2 if G > 18 else gy1)) / 2, "bed", "bonus")
        for f in (.27, .73) if G > 18 else (.3, .7):
            opening(uw[0], -G * f, gy0 + ho, "DG-N-3050", "window")
        for y in (gy0 + 7.5,) if G > 18 else (gy0 + 7, gy1 - 6):
            opening(uw[1], -G + ho, y, "DG-N-3050", "window")
        if G > 18:                                                  # joists front to back, on a beam across the middle
            add("beam", "B-W12X26", level="L2", a=[-G + te / 2, (gy0 + gy1) / 2], b=[te / 2, (gy0 + gy1) / 2], offset=r3(-FLOOR))
    if G and not (over and brief["roof"] == "hip"):
        eave = 1.5                                                  # the wing's roof stops against the house wall
        poly = [(mx(x), y) for x, y in ((-G, gy0), (-eave, gy0), (-eave, gy1), (-G, gy1))]
        on = [True, False, True, brief["roof"] == "hip"]
        if flipx:
            poly, on = poly[::-1], [on[2], on[1], on[0], on[3]]     # turned over: front, house side, back, outer side keep their slopes
        gr = add("roof", D.roof_type(brief), level="L3" if over else "L2", offset=None if over else r3(D.PLATE - RISE), overhang=eave, shape=brief["roof"], pitch=brief["pitch"])
        gr["poly"], gr["edges"] = [[r3(x), r3(y)] for x, y in poly], [{"on": v} for v in on]
        for w in uw if over else gw:
            w["roof"] = gr["id"]
    layers = lib[ext]["layers"]
    f = sum(q["t"] for q in layers[:next(j for j, q in enumerate(layers) if "stud" in q["name"].lower())]) / 12      # to the face of the studs, not under the siding or brick
    deck = [[f, f], [W - f, f], [W - f, dd - f], [f, dd - f]]
    if cellar:
        add("floor", "DG-F-WOOD", level="L1", poly=deck, holes=[[(hx0, h0), (hx1, h0), (hx1, yt1), (hx0, yt1)]])
        if G:
            add("floor", "F-SOG6", level="L1", poly=wing, offset=low)
    else:
        add("floor", "F-SOG6", level="L1", poly=box if not G else [[0, 0], [W, 0], [W, dd], [0, dd], *wing[2:], wing[0], [0, SETBACK]], follow="L1")
    if tuck:
        add("floor", "DG-F-GARAGE", level="L2", poly=[[f, f], [xa, f], [xa, tuck], [f, tuck]])
        deck = [[xa, f], [W - f, f], [W - f, dd - f], [f, dd - f], [f, tuck], [xa, tuck]]
    add("floor", "DG-F-WOOD", level="L2", poly=deck, holes=[[(hx0, hy), (hx1, hy), (hx1, yt), (hx0, yt)]])
    if over:
        add("floor", "DG-F-GARAGE", level="L2", poly=[[-G + f, gy0 + f], [0, gy0 + f], [0, gy1 - f], [-G + f, gy1 - f]])
    foot = lambda a, b, z, h=2.0: (add("footing", "G-STRIP24", level="L1", a=a, b=b, offset=r3(z)), add("wall", "W-CONC8", level="L1", a=a, b=b, base=r3(z), height=r3(h)))
    if cellar:
        v = dict(x0=0.0, x1=W, dd=dd, te=te, ext=ext, two=True, xa=xa, xb=xb, yt=yt, hx0=hx0, y0=y0, plan=smalltwo.basement if c.get("small") else None)
        drawbelow.build(add, opening, room, item, brief, v)
        for i, (a, b) in enumerate(wings):                          # beside a walk-out the ground falls away from the garage too
            z = -drawbelow.ground(max(a[1], b[1]), dd) - 2.5 if brief["walkout"] and not brief["held"] and i else low - 2.5
            foot(a, b, z, low - .5 - z)
        drawbelow.outside(add, brief, v, xp, xa - 2.4)
    else:
        for a, b in runs + wings:
            foot(a, b, -2.5)
        ends = [q[1] for r in runs for q in r]
        for x in [xa] if c.get("small") else [xa, xb]:                # the inside walls that carry the second floor, between the foundation walls
            add("footing", "DG-THICK", level="L1", a=[x, min(ends) + 4 / 12], b=[x, max(ends) - 4 / 12], offset=-.5)
    if over and brief["roof"] == "hip":                             # one roof over the house and the wing, with its valleys
        rp = [(0, 0), (W, 0), (W, dd), (0, dd), (0, gy1), (-G, gy1), (-G, gy0), (0, gy0)]
        rf = add("roof", D.roof_type(brief), level="L3", poly=rp, overhang=1.5, shape="hip", pitch=brief["pitch"])
        for w in uw:
            w["roof"] = rf["id"]
    else:
        rf = add("roof", D.roof_type(brief), level="L3", poly=box, follow=None if over or flat else "L2", overhang=1.5, shape=brief["roof"], pitch=brief["pitch"])
        if flat:                                                      # it slopes to the street and the yard, and stops at the shared walls
            a, b = (1.5 if s in flat else 0 for s in ("left", "right"))
            rf["poly"] = [[r3(mx(x)), r3(y)] for x, y in ((a, 0), (W - b, 0), (W - b, dd), (a, dd))][::-1 if flipx else 1]
            rf["edges"] = [{"on": v} for v in (True, False, True, False)]
    for w in out["L2"].values():
        w["roof"] = rf["id"]
    m["els"] = els
    D.electric(m, brief)
    for lv, (x, y) in zip(("L1", "L2"), sw):    # the stair light works from both ends
        els.append({"id": f"sw{lv}", "kind": "item", "type": "DG-SW", "level": lv, "p": [r3(mx(x)), r3(y)], "rot": 90})
    drawmep.add(m, gas=brief.get("heat") == "gas", heads=brief.get("sprinklers"))
    drawsite.add(m, brief, D.DrawError)
    D.number(m)
    m = bim.clean(m)
    bim.follow(m)
    return m, {"brief": brief, "options": options, "tried": tried, "features": c["f"], "size": [round(W + G, 2), round(dd, 2)], "heated": round(2 * W * dd + (G * GARAGE_DEPTH if over else 0) - xa * tuck), "basement": round(W * dd) if cellar else 0, "finish": brief["finish"], "garage": round(G * GARAGE_DEPTH), "stories": 2,
               "keys": dict(rooms), "want": {k: round(v, 1) for k, v in want.items()}}

