"""Basements under the houses of drawgen.py and twostory.py: unfinished, finished, or open to the back where the ground falls.

Concrete walls all around, a beam on columns under the joists, the equipment, and a way out. A finished basement gets framed and
insulated walls, a recreation room at the foot of the stair, a bedroom with its own way out, and a bath. A walk-out one gets a
wood wall at the back on a deeper footing, a patio door in it, and a deck over that door in place of the steps upstairs.

The arrangement is worked out from the rules in this file; nothing is copied from a plan. Feet; y runs from the street."""
import math
from types import SimpleNamespace

import bimgeom as G
import bimmep
import drawgen as D

FLOOR = 12.59375 / 12           # the wood floor on the basement walls
WALL0 = 8.0
DOWN = WALL0 + FLOOR            # from the first floor to the basement floor
STAIR = 3.5
TREAD = 11 / 12
RISERS0 = 15
RUN0 = (RISERS0 - 1) * TREAD
DROP = FLOOR + 8 / 12           # from the first floor to the ground
APRON = 1.25                    # from the first floor to the garage slab
BEAM = "DG-B-W10"
DEEP = 10.125 / 12              # the beam
CONC = 10 / 12
BATH = 5.3                      # clear depth of the bath
CLOSET = 2.3
LAND = 3.0                      # clear floor at the foot of the stair
HEAD = 16.7                     # the least distance from the front of a one-story house to the head of its stair
DECK = 10.0
ZTOP = 7.85                     # just under the ceiling of a finished basement
FROST = 2.5
_dig = lambda ft: round(ft / 27, 4)
TYPES = [
    D._t("DG-S-BASE", "stair", "Basement stair, wood, 3'-6\" wide", "#B48E5E", [["WD-STAIR", "risers", 1]], w=STAIR, build="closed", rmax=7.75, tread=11),
    D._t("DG-S-GAR", "stair", "Garage steps, wood", "#B48E5E", [["WD-STAIR", "risers", 1]], w=4, build="closed", rmax=7.75, tread=11),
    D._t("DG-S-OUT", "stair", "Entry steps, concrete", "#C9C6BF", [["CONC-STAIR", "risers", 1]], w=5, build="solid", rmax=7.75, tread=12, waist=6),
    D._t("DG-STOOP", "floor", "Concrete landing", "#C9C6BF", [["CONC-FTG", "volume", 1 / 27]], layers=[{"name": "Concrete", "t": 19}]),
    D._t("DG-SLAB4", "floor", "Basement slab, 4 in concrete", "#C9C6BF", [["CONC-SOG", "area", 1], ["CONC-CURE", "area", 1], ["EXC-STRUC", "area", _dig(WALL0 + .33 - 8 / 12)]], layers=[{"name": "Concrete", "t": 4}]),
    D._t("DG-W-BEAR", "wall", "Basement bearing wall, 2x6 studs", "#D9C29A", [["WD-WALL-2X6", "area", 1]], layers=[{"name": "2x6 studs", "t": 5.5}]),
    D._t(BEAM, "beam", "Steel beam W10x22", "#8C6A5D", [["STL-STRUCT", "length", .011]], w=5.75, d=10.125, plf=22),
    D._t("DG-C-PIPE", "column", "Steel pipe column, 3-1/2 in", "#8C6A5D", [["STL-STRUCT", "length", .0046], ["GROUT-PLATE", "count", 1]], w=3.5, d=3.5, round=True),
    # inside the hole that is already dug, so only their own depth is dug again
    D._t("DG-PAD30", "footing", "Pad footing, 30 x 30 x 12 in", "#B9B6AE", [["CONC-FTG", "volume", 1 / 27], ["EXC-STRUC", "volume", 1.5 / 27]], w=30, d=12, strip=False),
    D._t("DG-STRIPB", "footing", "Strip footing, 24 x 12 in, under an inside wall", "#A6A9A7", [["CONC-FTG", "volume", 1 / 27], ["EXC-STRUC", "volume", 1.5 / 27]], w=24, d=12, strip=True),
    D._t("DG-N-3040", "window", "Casement window, 3'-0\" x 4'-0\", in a window well", "#8FC1DD", [["WIN-VINYL", "area", 1 / 15]], w=3, h=4, sill=3.25, glass=True),
    D._t("DG-WELL", "item", "Window well, 54 x 38 in, with a ladder and cover", "#C9CED1", [], w=4.5, d=3.1667, h=6, z=3),
]
MORE = [                                                              # only in a finished or a walk-out basement
    D._t("DG-W-BASE", "wall", "Foundation wall, 10 in concrete, dampproofed, framed and insulated inside", "#ABAFAE", [["CONC-WALL", "area", round(CONC / 27, 5)], ["DAMPPROOF", "area", 1], ["INS-FDN", "area", 1], ["WD-WALL-2X4", "area", 1], ["PART-FURR", "area", 1]],
         layers=[{"name": "Dampproofing", "t": 0}, {"name": "Concrete", "t": 10}, {"name": "Rigid insulation, 2 in", "t": 2}, {"name": "2x4 studs", "t": 3.5}, {"name": "Gypsum board", "t": .5}], ext=True),
    D._t("DG-W-BEARF", "wall", "Basement bearing wall, 2x6 studs, gypsum board both sides", "#D9C29A", [["WD-WALL-2X6", "area", 1], ["PART-FURR", "area", 2]], layers=[{"name": "Gypsum board", "t": .5}, {"name": "2x6 studs", "t": 5.5}, {"name": "Gypsum board", "t": .5}]),
    D._t("DG-SLABW", "floor", "Basement slab, 4 in concrete, dug into a slope", "#C9C6BF", [["CONC-SOG", "area", 1], ["CONC-CURE", "area", 1], ["EXC-STRUC", "area", _dig((WALL0 + .33 - 8 / 12) * .55)]], layers=[{"name": "Concrete", "t": 4}]),
    D._t("DG-STRIPS", "footing", "Strip footing, 24 x 12 in, where the ground falls", "#A6A9A7", [["CONC-FTG", "volume", 1 / 27], ["EXC-STRUC", "length", _dig(4 * 10.4 * .55)]], w=24, d=12, strip=True),
    D._t("DG-STRIPR", "footing", "Strip footing, 24 x 12 in, on the low side", "#A6A9A7", [["CONC-FTG", "volume", 1 / 27], ["EXC-STRUC", "length", _dig(4 * (FROST + 1))]], w=24, d=12, strip=True),
    D._t("DG-PADD", "footing", "Pad footing, 30 x 30 x 12 in, under a deck post", "#B9B6AE", [["CONC-FTG", "volume", 1 / 27], ["EXC-STRUC", "count", _dig(4.5 * 4.5 * (FROST + 1))]], w=30, d=12, strip=False),
    D._t("DG-PATIO", "door", "Sliding patio door, 6'-0\" x 6'-8\"", "#8FC1DD", [["DOOR-PATIO", "count", 1], ["WD-HEADER", "count", 1]], w=6, h=6.6667, leaf=0, glass=True),
    D._t("DG-N-4040", "window", "Double casement window, no post between, 4'-0\" x 4'-0\", in a window well", "#8FC1DD", [["WIN-VINYL", "area", 1 / 15]], w=4, h=4, sill=3.25, glass=True),
    D._t("DG-N-5046", "window", "Window, 5'-0\" x 4'-6\"", "#8FC1DD", [["WIN-VINYL", "area", 1 / 15], ["WD-HEADER", "count", 1]], w=5, h=4.5, sill=2.25, glass=True),
    D._t("DG-DECK", "floor", "Deck, composite boards on wood framing", "#B08D62", [["WD-DECK", "area", 1]], layers=[{"name": "Deck boards", "t": 1}, {"name": "Deck joists", "t": 9.25}]),
    D._t("DG-EJECT", "item", "Sewage pump in a sealed pit, for the basement bath", "#8FA3A0", [["PL-SUMP", "count", 1]], w=1.7, d=1.7, h=.3, z=0, sys="Plumbing"),
    {"id": "DG-SOFFIT", "kind": "shape", "name": "Gypsum board box around a duct or a beam", "color": "#E4E2DB", "cost": [["DRY-SOFFIT", "length", 1]], "meets": "whole"},
    D._t("DG-C-POST", "column", "Wood post, 6 x 6 in, priced with the deck", "#A9794A", [], w=5.5, d=5.5),
]


def types(brief):
    """What a house with this basement adds to the library."""
    return [dict(t) for t in TYPES + (MORE if brief.get("finish") or brief.get("walkout") else [])]


def ground(y, dd, held=False):
    """How far the ground is below the first floor beside a walk-out basement, y from the street. held: retaining walls keep it high up
    to the back wall."""
    if held:
        return DROP if y < dd - 1 else DOWN + .5
    t = max(0.0, min(1.0, (y - 4) / (dd - 5)))
    return DROP + (DOWN + .5 - DROP) * t


def closet(add, opening, room, x0, x1, y, s, height):
    """A closet across a basement bedroom, from its wall at y, reaching s."""
    f = add("wall", D.INN, level="L0", a=[x0, y + s * CLOSET], b=[x1, y + s * CLOSET], height=height)
    opening(f, (x0 + x1) / 2, y + s * CLOSET, "DG-BIFOLD", swing=((x0 + x1) / 2, y + s * 9))
    room("L0", "Closet", (x0 + x1) / 2, y + s * CLOSET / 2, "bed", "closet", height=height)


def bath(add, opening, room, item, wall, xl, xr, f, y, pit=None):
    """A bath at the front of the basement: fixtures on the outside wall (its inside face at f), the door at the back of its wall at xl.
    pit: where the pump stands, if not right behind the bath."""
    TI, s = D.TI, 1 if xr > xl else -1
    room("L0", "Basement bath", (xl + xr) / 2, (f + y) / 2, "wet", "bath", height=WALL0)
    opening(wall, xl, y - 1.75, "DG-WD-2468", swing=(xl + 3 * s, y - 1.75), toward=(xl, y))
    item("L0", "I-LAV", xl + s * (TI / 2 + 1.75), f + .76, 180, w=2.5)
    item("L0", "I-WC", xr - s * (TI / 2 + 2.67 + 1.35), f + 1.2, 180)
    item("L0", "DG-SHOWER", xr - s * (TI / 2 + 1.34), f + 2.55, 90)
    item("L0", "DG-EJECT", *(pit or (xl + TI / 2 + .9, y + TI / 2 + .9)))          # on the other side of the wall, with the equipment


def build(add, opening, room, item, brief, v):
    """v: x0, x1, dd (the outside of the house), te and ext (its outside wall), two (stories), deck (the x of the back door upstairs)
    and the places of the stair and the lines that carry the floor."""
    x0, x1, dd, te, two = v["x0"], v["x1"], v["dd"], v["te"], v["two"]
    fin, walk = bool(brief.get("finish")), bool(brief.get("walkout"))
    slope = walk and not brief.get("held")                            # the ground falls along the sides, or walls hold it
    TI, INN = D.TI, D.INN
    t = 16 / 12 if fin else CONC                                      # the outside walls, and their inside faces
    kind = "DG-W-BASE" if fin else "W-CONC10"
    wall = lambda ax, ay, bx, by, typ=INN, height=WALL0: add("wall", typ, level="L0", a=[ax, ay], b=[bx, by], height=height)
    c, q, back = CONC / 2, t / 2, te if walk else t                   # lines: the middle of the concrete, of the wall
    lines = [((x0, 0), (x1, 0)), ((x1, 0), (x1, dd)), ((x1, dd), (x0, dd)), ((x0, dd), (x0, 0))]
    into = lambda p, d, rear: (p[0] + (d if p[0] == x0 else -d), p[1] + (d if p[1] == 0 else -(rear if walk else d)))
    rear = None
    for a, b in lines:
        if walk and a[1] == dd and b[1] == dd:                        # wood on a deeper footing, with a short concrete wall under it
            rear = add("wall", v["ext"], level="L0", a=into(a, q, te / 2), b=into(b, q, te / 2), height=WALL0)
            f = [(into(p, c, 4 / 12)) for p in (a, b)]
            add("footing", "DG-STRIPR", level="L0", a=f[0], b=f[1], offset=-FROST)
            add("wall", "W-CONC8", level="L0", a=f[0], b=f[1], base=-FROST, height=FROST - .34)
            continue
        add("footing", "DG-STRIPS" if slope and a[1] != b[1] else "G-STRIP24", level="L0", a=into(a, c, 4 / 12), b=into(b, c, 4 / 12), offset=-4 / 12)
        w = add("wall", kind, level="L0", a=into(a, q, te / 2), b=into(b, q, te / 2), base=-4 / 12, height=round(WALL0 + 4 / 12, 4))
        rear = w if a[1] == dd and b[1] == dd else rear
    e = CONC
    yr = dd - (te if walk else e)
    add("floor", "DG-SLABW" if slope else "DG-SLAB4", level="L0", poly=[[x0 + e, e], [x1 - e, e], [x1 - e, yr], [x0 + e, yr]])
    f, r, xl, xr = t, dd - back, x0 + t, x1 - t                       # the inside faces
    y_rear = dd - (te if walk else t) / 2
    bear = "DG-W-BEARF" if fin else "DG-W-BEAR"

    def beam(p, s):
        """A steel beam from p to s with columns under it, 9 ft apart at most."""
        add("beam", BEAM, level="L1", a=p, b=s, offset=round(-FLOOR, 4))
        LL = math.dist(p, s)
        n = math.ceil(LL / 9 - .01)
        out = []
        for i in range(1, n):
            out.append(p[1] + (s[1] - p[1]) * i / n)
            at = [p[j] + (s[j] - p[j]) * i / n for j in (0, 1)]
            add("column", "DG-C-PIPE", level="L0", p=at, height=round(WALL0 - DEEP, 4))
            add("footing", "DG-PAD30", level="L0", p=at, offset=-4 / 12)
        return out
    low = round(WALL0 - DEEP - .02, 4)                                # a partition under the beam

    def way_out(x, door=None):
        """The window at the back that a person can climb out of, or the door and window of a walk-out."""
        if walk:
            opening(rear, x, y_rear, "DG-N-5046" if fin else "DG-N-3050", "window")
            if door is not None:
                opening(rear, door, y_rear, "DG-PATIO")
        else:
            opening(rear, x, y_rear, "DG-N-4040" if fin else "DG-N-3040", "window")
            item("L0", "DG-WELL", x, dd + 3.1667 / 2)
    if v.get("plan"):                                                 # a small two-story house
        return v["plan"](SimpleNamespace(add=add, wall=wall, opening=opening, room=room, item=item, beam=beam, way_out=way_out, fin=fin, walk=walk, f=f, r=r, t=t, q=q, bear=bear, low=low, y_rear=y_rear), v)
    if two:
        xa, xb, yt = v["xa"], v["xb"], v["yt"]
        carry = wall(xb, c, xb, dd - c, bear)
        add("footing", "DG-STRIPB", level="L0", a=[xb, 2 * c], b=[xb, dd - 2 * c], offset=-4 / 12)
        yd = yt + 2.2
        opening(carry, xb, yd, "D-WD-2868", swing=(xb + 3, yd), toward=(xb, dd))
        beam([xa, c], [xa, dd - c])
        x = max(2 * c + 2.6, min(xa - 7.6, xa * .4))                  # clear of the landing at the back door
        door = (xa + xb) / 2
        if fin:
            yb = r - min(10.2, 156 / (xa - xl)) - CLOSET                                    # the bedroom at the back, its closet along its front
            side = wall(xa, yb, xa, y_rear, height=low)
            wall(xl - .3, yb, xa, yb)
            closet(add, opening, room, xl - .3, xa, yb, 1, WALL0)
            x = xl + (xa - xl) * (.5 if walk else .42)
            y = r - 1.9
            opening(side, xa, y, "D-WD-2868", swing=(xa - 3, y), toward=(xa, r))
            room("L0", "Basement bedroom", (xl + xa) / 2, r - 5.1, "bed", "bed", height=WALL0)
            y = f + BATH + TI / 2
            end = xb + min(9.0, xr - xb)
            wall(xb, y, end if end < xr - .1 else x1 - q, y)
            if end < xr - .1:
                wall(end, q, end, y)
            bath(add, opening, room, item, carry, xb, min(end, xr + TI / 2), f, y)
            room("L0", "Recreation room", (xl + xa) / 2, yb * .5, "dry", "rec", height=WALL0)
        else:
            room("L0", "Basement", xa / 2, dd * .42, None, "basement", height=WALL0)
        room("L0", "Mechanical and storage", (xb + x1) / 2, dd * .55, None, "utility", height=WALL0)
        way_out(x, door)
    else:                                                             # the stair along the left wall, one beam from side to side
        f0, yt = v["f0"], v["yt"]
        ym, mid = min(dd / 2, yt - 1.0), yt - 1.9                    # clear of the middle of the hall, where the return grille goes
        if abs(ym - mid) < 1.9:
            ym = mid - 1.9
        add("footing", "DG-STRIPB", level="L0", a=[0, f0], b=[0, yt + TI], offset=-4 / 12)
        wall(0, f0 + .3, 0, yt + TI / 2, bear)
        beam([0, ym], [x1 - c, ym])
        x_door, x = v["deck"], v["deck"] + 9.0
        if fin:
            xm = max(15.0, min(x1 - 22.5, (x0 + x1) * .5))
            behind = wall(x0 + q, yt + TI / 2, 0, yt + TI / 2)         # storage behind the stair
            st = wall(0, yt + TI / 2, 0, y_rear)
            opening(st, 0, yt + 3.2, "D-WD-2868", swing=(-3, yt + 3.2), toward=(0, yt))
            room("L0", "Storage", (x0 + t) / 2, (yt + r) / 2, "bed", "closet", height=WALL0)
            y = f + BATH + TI / 2
            front = wall(xm, q, xm, ym)
            side = wall(xm, ym, xm, y_rear)
            wide = max(10.0, min(12.6, 154 / (r - ym - CLOSET)))      # no larger than its window lights
            xe = xm + wide
            wall(xm, ym, xe, ym, height=low)
            wall(xe, ym, xe, y_rear)
            closet(add, opening, room, xm, xe, ym, 1, WALL0)
            yy = r - 1.9
            opening(side, xm, yy, "D-WD-2868", swing=(xm + 3, yy), toward=(xm, r))
            room("L0", "Basement bedroom", xm + wide / 2, (ym + CLOSET + r) / 2, "bed", "bed", height=WALL0)
            wall(xm, y, xm + 9, y)
            wall(xm + 9, q, xm + 9, y)
            bath(add, opening, room, item, front, xm, xm + 9, f, y)
            opening(front, xm, (y + ym) / 2 + .2, "D-WD-2868", swing=(xm + 3, (y + ym) / 2 + .2), toward=(xm, ym))
            room("L0", "Recreation room", xm / 2, ym * .55, "dry", "rec", height=WALL0)
            room("L0", "Mechanical and storage", (xe + x1) / 2, dd * .5, None, "utility", height=WALL0)
            x = xm + wide / 2
            if not walk and abs(x - v["deck"]) < 5.4:                 # clear of the landing at the back door
                x = min((v["deck"] - 5.4, v["deck"] + 5.4), key=lambda u: (not xm + 2.4 < u < xe - 2.4, abs(u - x)))
            x_door = min(v["deck"], xm - 4.2)
        else:
            room("L0", "Basement", x1 * .4, dd * .3, None, "basement", height=WALL0)
        way_out(x, x_door)
        if walk and fin and x_door > 11:                              # light for the far end of the room
            opening(rear, x_door - 7.5, y_rear, "DG-N-3050", "window")
    ex, ey = x1 - 2 * c - (.5 if fin else 0), dd - (te if walk else 2 * c + (.5 if fin else 0))
    item("L0", "I-WH", ex - 1.6, ey - 1.6)
    item("L0", "DG-AHU", ex - 4.8, ey - 1.6)
    item("L0", "DG-PANEL", ex - .22, dd - 9.0, 90)


def outside(add, brief, v, front, rear, flipx=False):
    """The landing and steps at the front door, and at the back door the same or, over a walk-out, a deck on posts."""
    dd = v["dd"]
    for x, y, s in ((front, 0, -1), (rear, dd, 1)):
        if s > 0 and brief.get("walkout"):
            a, b, z = max(v["x0"], x - 6), min(v["x1"], x + 6), -.1
            add("floor", "DG-DECK", level="L1", poly=[[a, dd], [b, dd], [b, dd + DECK], [a, dd + DECK]], offset=z)
            add("railing", "H-WOOD", level="L1", path=[[a + .2, dd + .1], [a + .2, dd + DECK - .2], [b - .2, dd + DECK - .2], [b - .2, dd + .1]], offset=z)
            for px in (a + .5, b - .5):
                add("footing", "DG-PADD", level="L0", p=[px, dd + DECK - .5], offset=-FROST)
                add("column", "DG-C-POST", level="L0", p=[px, dd + DECK - .5], offset=-FROST, height=round(DOWN + FROST + z - 10.25 / 12, 4))
            continue
        add("floor", "DG-STOOP", level="L1", poly=[[x - 2.5, min(y, y + s * 4)], [x + 2.5, min(y, y + s * 4)], [x + 2.5, max(y, y + s * 4)], [x - 2.5, max(y, y + s * 4)]], offset=-.1)
        add("stair", "DG-S-OUT", level="L1", p=[x, y + s * 6], dir=90 if s < 0 else 270, risers=3, height=round(DROP - .1, 4), offset=round(-DROP, 4), guard="none")


# ---------------------------------------------------------------- pipes and boxed-in ducts, called by drawmep.py
PIT = 2.2                       # how far below the slab the drains reach the pit


def waste(k, X, beams, start, san, jog, names):
    """The drains of a basement bath run under its slab to a pit, whose pump lifts the water into the house drain under the first floor."""
    pit = next((e for e in k.items(k.below) if e["type"] == "DG-EJECT"), None)
    if not pit:
        return
    lo = k.main[0]
    p = tuple(pit["p"])
    k.lay(san, k.below, p, -1.3, None, [{"p": x["q"], "z": x["zd"] + .05, "load": x["drain"], "least": x["least"], "mark": names[x["f"]][0]} for x in X if x["drain"]], "waste", .0208)
    best = None                                                       # the nearest place on a level run of the house drain
    for e in k.m["els"]:
        if e["kind"] == "pipe" and e["type"] == san and e["level"] == lo and math.dist(e["path"][0], e["path"][1]) > 2 and max(e["zs"][:2]) < jog - .2:
            a, b, za, zb = e["path"][0], e["path"][1], e["zs"][0], e["zs"][1]
            L = math.dist(a, b)
            for j in range(1, int(L)):
                t = j / L
                q = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                near = any(min(m["a"][0], m["b"][0]) - .7 < q[0] < max(m["a"][0], m["b"][0]) + .7 and min(m["a"][1], m["b"][1]) - .7 < q[1] < max(m["a"][1], m["b"][1]) + .7 for m in beams)
                out = not (k.box[0] < q[0] < k.box[2] and k.box[1] + 1.5 < q[1] < k.box[3])
                d = abs(q[0] - p[0]) + abs(q[1] - p[1])
                if not near and not out and (best is None or d < best[0]):
                    best = (d, q, za + (zb - za) * t)
    if best:
        _, q, z = best
        r3 = lambda v: [round(v[0], 3), round(v[1], 3)]
        down = k.z[k.below] - k.z[lo]
        path = [r3(p), r3(p), r3((q[0], p[1])), r3(q), r3(q)]
        zs = [round(down + .1, 3), jog, jog, jog, round(z, 3)]
        keep = [i for i in range(len(path)) if i == 0 or math.dist((*path[i], zs[i]), (*path[i - 1], zs[i - 1])) > .06]
        path, zs = [path[i] for i in keep], [zs[i] for i in keep]
        k.add("pipe", san, level=lo, size="2 in", path=path, zs=zs, z=zs[0], shut=[[*path[0], zs[0]], [*path[-1], zs[-1]]], mark="From the pump")


def posts(k):
    """Moves a column along its beam, with its pad, where a duct or a pipe would run through it."""
    k.again(False)
    z0, lines = k.z[k.below], []
    for e in k.c["els"]:
        if e["kind"] in ("duct", "pipe"):
            s, H = bimmep.part(e, k.T[e["type"]]), [k.z[e["level"]] + h - z0 for h in bimmep.heights(e)]
            half, d = (s.get("w") or s.get("dia", 0) / 12 or .2) / 2, s.get("d") or s.get("dia", 0) / 12 or .2
            lines += [(a, b, half) for a, b, x, y in zip(e["path"], e["path"][1:], H, H[1:]) if max(x, y) + d / 2 > 0 and min(x, y) - d / 2 < WALL0 - DEEP]
    beams = [e for e in k.m["els"] if e["kind"] == "beam" and e.get("type") == BEAM]
    solid = [(e["a"], e["b"]) for e in k.m["els"] if e["kind"] == "wall" and e["level"] == k.below]
    cols = [e for e in k.m["els"] if e.get("type") == "DG-C-PIPE"]
    free = lambda p: min((_apart(p, a, b) - h for a, b, h in lines), default=9)
    for c in cols:
        if free(c["p"]) > .2:
            continue
        at = next((b for b in beams if _apart(c["p"], b["a"], b["b"]) < .1), None)
        if not at:
            continue
        L = math.dist(at["a"], at["b"])
        u = [(at["b"][j] - at["a"][j]) / L for j in (0, 1)]
        for d in (.4, -.4, .7, -.7, 1, -1, 1.4, -1.4, 1.8, -1.8):
            p = [round(c["p"][j] + u[j] * d, 3) for j in (0, 1)]
            if free(p) > .2 and not any(.05 < _apart(p, a, b) < .5 and abs((b[0] - a[0]) * u[0] + (b[1] - a[1]) * u[1]) < .1 for a, b in solid):
                for f in k.m["els"]:
                    if f.get("type") == "DG-PAD30" and math.dist(f["p"], c["p"]) < .05:
                        f["p"] = list(p)
                c["p"] = p
                break
    k.again()


def _apart(p, a, b):
    """From a point to a line between two others, in plan."""
    d = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
    t = max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / d)) if d else 0
    return math.hypot(p[0] - a[0] - t * (b[0] - a[0]), p[1] - a[1] - t * (b[1] - a[1]))


def soffits(k):
    """Boxes around the ducts and the beam where they hang under the ceiling of a finished room, as objects that carry their price."""
    k.again()
    rooms = [s["poly"] for s in k.sol["spaces"] if s["level"] == k.below and s["room"] and k.E[s["room"]].get("ceiling")]
    if not rooms or not any(t["id"] == "DG-SOFFIT" for t in k.m["types"]):
        return
    z0, runs = k.z[k.below], []
    for e in k.c["els"]:
        if e["kind"] == "duct" and not k.T[e["type"]].get("flex"):
            s, H = bimmep.part(e, k.T[e["type"]]), [k.z[e["level"]] + h - z0 for h in bimmep.heights(e)]
            for a, b, x, y in zip(e["path"], e["path"][1:], H, H[1:]):
                if math.dist(a, b) > 1 and min(x, y) + s["d"] / 2 > 5.5 and min(x, y) - s["d"] / 2 < WALL0 - .1:
                    runs.append((a, b, s["w"] / 2 + .2, min(x, y) - s["d"] / 2 - .15))
        elif e["kind"] == "beam" and e["type"] == BEAM:
            runs.append((e["a"], e["b"], .4, WALL0 - DEEP - .1))
    rows = {}
    for a, b, w, low in runs:                                         # side by side becomes one box
        i = 0 if abs(a[0] - b[0]) > abs(a[1] - b[1]) else 1
        lo, hi = sorted((a[i], b[i]))
        c = a[1 - i]
        n = max(1, int(hi - lo))
        for j in range(n):
            u, v = lo + (hi - lo) * j / n, lo + (hi - lo) * (j + 1) / n
            m = (u + v) / 2
            if any(G.inside((m, c) if i == 0 else (c, m), P) for P in rooms):
                rows.setdefault(i, []).append([c - w, c + w, u, v, low])
    for i, R in rows.items():
        R.sort(key=lambda r: (r[0], r[2]))
        lanes = []                                                    # [from, to across, pieces]
        for r in R:
            L = next((L for L in lanes if r[0] < L[1] + .3 and max(L[1], r[1]) - L[0] < 4.2), None)
            if L:
                L[1] = max(L[1], r[1])
                L[2].append(r)
            else:
                lanes.append([r[0], r[1], [r]])
        for c0, c1, P in lanes:
            P.sort(key=lambda r: r[2])
            line = []
            for r in P:
                if line and r[2] < line[-1][1] + .6:
                    line[-1] = [line[-1][0], max(line[-1][1], r[3]), min(line[-1][2], r[4]), min(line[-1][3], r[0]), max(line[-1][4], r[1])]
                else:
                    line.append([r[2], r[3], r[4], r[0], r[1]])
            for u, v, low, a0, a1 in line:
                if v - u > 1.5:
                    c, w = (a0 + a1) / 2, (a1 - a0) / 2
                    path = [[u, c], [v, c]] if i == 0 else [[c, u], [c, v]]
                    k.add("shape", "DG-SOFFIT", level=k.below, form="sweep", path=[[round(q, 3) for q in p] for p in path], prof=[[round(-w, 3), 0], [round(w, 3), 0], [round(w, 3), round(WALL0 - low, 3)], [round(-w, 3), round(WALL0 - low, 3)]], z=round(low, 3))
    k.again()


# ---------------------------------------------------------------- what the foundation plan shows besides its outline
def foundation_marks(sh, X, B, cut=None):
    """Dimensions to every foundation wall and pad, a mark on each kind of footing, and the cut for the wall section.
    cut: the sheet that holds the wall section. Returns {footing type name: mark}."""
    import drawsheets as DS
    k = sh.k
    b = B.box
    low = [(i, r) for i, r in B.R.items() if r["kind"] == "wall" and r["z"][1] <= B.base + .1 and r.get("plan", {}).get("poly")]
    out = 5.4 if B.below else 4
    for ax in (0, 1):                                                 # from outside to the middle of each wall between
        at = set()
        for i, r in low + [(i, r) for i, r in B.R.items() if r["type"] == "DG-THICK"]:
            P = r["plan"]["poly"]
            lo, hi = [f(p[j] for p in P) for f in (min, max) for j in (0, 1)], None
            if (lo[3 - ax] - lo[1 - ax]) > 3 * (lo[2 + ax] - lo[ax]) and b[ax] + 1.5 < (lo[ax] + lo[2 + ax]) / 2 < b[ax + 2] - 1.5:
                v = round((lo[ax] + lo[2 + ax]) / 2 * 24) / 24
                if all(abs(v - u) > .3 for u in at):                  # two walls nearly in line share one dimension
                    at.add(v)
        stops = [b[ax], *sorted(at), b[ax + 2]]
        if len(stops) > 2:
            for u, v in zip(stops, stops[1:]):
                if ax == 0:
                    DS.dim(sh, X, (u, b[1]), (v, b[1]), -(out - 2))
                else:
                    DS.dim(sh, X, (b[0], u), (b[0], v), out - 2)
    DS.dim(sh, X, (b[0], b[1]), (b[2], b[1]), -out)
    DS.dim(sh, X, (b[0], b[1]), (b[0], b[3]), out if not B.below else 4)
    pads = [(B.E[i]["p"], r) for i, r in B.R.items() if r["kind"] == "footing" and B.E[i].get("p") and r["z"][1] < B.base + .1]
    for ax in (0, 1):                                                 # pads in a row: along the row, and the row from the wall
        rows = {}
        for p, r in pads:
            rows.setdefault(round(p[1 - ax] * 2) / 2, []).append(p[ax])
        rows = {v: sorted(q) for v, q in rows.items() if len(q) >= 2}
        if not rows or len(rows) > 3:
            continue
        for v, q in rows.items():
            P = [p for i, r in low for p in r["plan"]["poly"] if min(abs(p[1 - ax] - v), 99) < 60]
            lo = max([p[ax] for p in P if p[ax] < q[0] - .5] or [b[ax]])
            hi = min([p[ax] for p in P if p[ax] > q[-1] + .5] or [b[ax + 2]])
            lo, hi = (lo if lo > b[ax] + 2 else b[ax]), (hi if hi < b[ax + 2] - 2 else b[ax + 2])
            stops = [lo, *q, hi]
            for u, w in zip(stops, stops[1:]):
                if w - u > .3:
                    DS.dim(sh, X, *(((u, v), (w, v)) if ax == 0 else ((v, u), (v, w))), -2.6 if ax == 0 else 2.6)
            near = b[1 - ax]
            if v - near > 2:
                at = q[0] + (q[1] - q[0]) * .5
                DS.dim(sh, X, *(((at, near), (at, v)) if ax == 0 else ((near, at), (v, at))), 0)
    rings = [B.E[i]["p"] for i, r in B.R.items() if r["kind"] == "item" and B.T[r["type"]].get("sys") == "Plumbing" and r["z"][0] < B.base + 3 and (not B.below or r["level"] == B.below[0]["id"])]
    rings = sorted((p for p in rings if b[0] + .5 < p[0] < b[2] - .5 and b[1] + .5 < p[1] < b[3] - .5), key=lambda p: (p[0], p[1]))[:14]
    done, drawn = [[], []], [[], []]
    for p in rings:                                                   # each pipe through the slab from the two nearest outside walls
        for ax in (0, 1):
            if any(abs(p[ax] - v) < .25 for v in done[ax]):
                continue                                              # in line with one already measured
            done[ax].append(p[ax])
            near = b[ax] if p[ax] - b[ax] <= b[ax + 2] - p[ax] else b[ax + 2]
            v, o = p[1 - ax], 1 - ax
            between = [q[ax] for q in rings if abs(q[o] - v) < .25 and min(near, p[ax]) + .4 < q[ax] < max(near, p[ax]) - .4]
            start = min(between, key=lambda c: abs(c - p[ax])) if between else near       # from the pipe before it on the same line
            u, w = sorted((start, p[ax]))
            off = 0 if b[o] + 2 < v < b[o + 2] - 2 else 1.5 * (1 if v <= b[o] + 2 else -1) * (1 if ax == 0 else -1)      # clear of a wall it runs beside
            if w - u > .4:
                way = 1 if ax == 0 else -1
                for _ in range(3):                                    # and clear of another dimension along the same line
                    hit = next((q for q, c, d in drawn[ax] if abs(v + off * way - q) < .8 and min(w, d) - max(u, c) > .5), None)
                    if hit is not None:
                        off += .9 * (math.copysign(1, off) if off else way * (1 if v >= hit else -1))
                drawn[ax].append((v + off * way, u, w))
                DS.dim(sh, X, *(((u, v), (w, v)) if ax == 0 else ((v, u), (v, w))), off)
    marks = {}
    foot = sorted(((i, r) for i, r in B.R.items() if r["kind"] == "footing" and r["z"][1] < B.base + .1), key=lambda q: (not B.E[q[0]].get("p"), -q[1]["q"].get("length", 0)))
    foot.sort(key=lambda q: bool(B.E[q[0]].get("p")))                  # strips first, longest first
    for i, r in foot:
        name = B.T[r["type"]]["name"]
        if name in marks:
            continue
        marks[name] = f"F{len(marks) + 1}"
        P = r["plan"]["poly"]
        c = X((sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P)))
        w, h = 9 * k, 6 * k
        spots = [(c[0] + dx * k, c[1] + dy * k) for dx, dy in ((0, 0), (40, 0), (-40, 0), (0, 22), (0, -22), (80, 0), (-80, 0), (40, 22), (-40, -22))]
        at = next((s for s in spots if sh.free((s[0] - w, s[1] - h, s[0] + w, s[1] + h))), spots[0])
        sh.rect(at[0] - w, at[1] - h, at[0] + w, at[1] + h, "thin", fill=DS.WHITE)
        sh.text(at[0], at[1], marks[name], sh.S["small"], True, anchor="m", take=False)
        sh.taken.append((at[0] - w, at[1] - h, at[0] + w, at[1] + h))
    if cut:                                                           # where the wall section is taken, through the front wall
        x = b[0] + (b[2] - b[0]) * .86
        a, c = X((x, b[1] + 3.2)), X((x, b[1] - 2.2))
        sh.line(a, c, "heavy")
        DS.cutmark(sh, (c[0], c[1] + 13 * k), "1", cut, (-1, 0), k)
    return marks


def foundation_lines(sh, X, B):
    """Concrete walls hatched, the partitions of the floor above a slab dashed in, and each outside door marked on the wall
    under it, so the slab can be notched and the pipes set against the rooms."""
    import drawroof
    import drawsheets as DS
    k = sh.k
    step = max(.3, 4.2 / X.p)
    for i, r in B.R.items():
        if r["kind"] == "wall" and r["z"][1] <= B.base + .1 and "oncrete" in B.T[r["type"]]["name"]:
            for a, b in drawroof.hatch(r["plan"]["poly"], (.7071, .7071), step):
                sh.line(X(a), X(b), "thin", DS.MID)
    main = B.main[0]
    if not B.below:
        for i, r in B.on(main):
            if r["kind"] == "wall" and i not in B.ext and r["level"] == main["id"] and not B.T[r["type"]].get("ext") and r["z"][0] >= main["elev"] - .6:
                sh.path([X(p) for p in r["plan"]["poly"]], "thin", DS.LIGHT, dash="dash", close=True)
    doors = 0
    for i, r in B.on(main):
        pl = r.get("plan") or {}
        if r["kind"] != "door" or B.E[i].get("host") not in B.ext or "c" not in pl:
            continue
        (cx, cy), (ux, uy), hw = pl["c"], pl["u"], pl["w"] / 2
        for s in (-hw, hw):
            a, b = (cx + ux * s - uy * .9, cy + uy * s + ux * .9), (cx + ux * s + uy * .9, cy + uy * s - ux * .9)
            sh.line(X(a), X(b), "medium")
        doors += 1
        if pl["w"] >= 7.5:
            c = X((cx, cy))
            cen = X(((B.box[0] + B.box[2]) / 2, (B.box[1] + B.box[3]) / 2))
            flat = abs(ux) > .5
            d = 1 if (cen[1] > c[1] if flat else cen[0] > c[0]) else -1
            sh.text(c[0] + (0 if flat else d * 14 * k), c[1] + (d * 14 * k if flat else 0), f"{DS.feet(pl['w'])} DOOR ABOVE, SLAB NOTCHED", sh.S["small"], anchor="m", rot=0 if flat else 90, box=True)
    return doors


def basement_marks(sh, X, B, l):
    """On a basement plan: the beam overhead with its columns measured, the rest of the house above dashed in, and the
    window well named."""
    import drawsheets as DS
    k = sh.k
    b = B.box_on(l)
    for i, r in B.R.items():
        if r["kind"] != "beam" or not (l["elev"] < r["z"][1] < B.base) or not r.get("plan"):
            continue
        a, c = r["plan"]["a"], r["plan"]["b"]
        sh.line(X(a), X(c), "medium", DS.MID, "center")
        ax = 0 if abs(a[0] - c[0]) >= abs(a[1] - c[1]) else 1
        v = (a[1 - ax] + c[1 - ax]) / 2
        lo, hi = sorted((a[ax], c[ax]))
        at = X((lo + (hi - lo) * .2, v) if ax == 0 else (v, lo + (hi - lo) * .2))
        sh.text(at[0] + (0 if ax == 0 else 9 * k), at[1] - (9 * k if ax == 0 else 0), f"{B.T[r['type']]['name'].upper()} OVERHEAD", sh.S["small"], True, anchor="m", rot=0 if ax == 0 else 90, box=True)
        cols = sorted(B.E[j]["p"][ax] for j, q in B.R.items() if q["kind"] == "column" and q["level"] == l["id"] and abs(B.E[j]["p"][1 - ax] - v) < .6 and lo - .5 < B.E[j]["p"][ax] < hi + .5)
        stops = [b[ax], *[u for u in cols if b[ax] + .5 < u < b[ax + 2] - .5], b[ax + 2]]
        if len(stops) > 2:
            near_, far_ = (X((stops[0], v - 2.4)), X((stops[-1], v - 2.4))) if ax == 0 else (X((v - 2.4, stops[0])), X((v - 2.4, stops[-1])))
            sh.taken.append((min(near_[0], far_[0]) - 2 * k, min(near_[1], far_[1]) - 2 * k, max(near_[0], far_[0]) + 2 * k, max(near_[1], far_[1]) + 2 * k))
            for u, w in zip(stops, stops[1:]):
                DS.dim(sh, X, *(((u, v), (w, v)) if ax == 0 else ((v, u), (v, w))), -2.4 if ax == 0 else 2.4)
            near = b[1 - ax]
            if v - near > 2:
                spans = [[t[ax] for t in q["plan"]["poly"]] for q in B.R.values() if q["level"] == l["id"] and q.get("plan") and q["plan"].get("poly") and (q["kind"] == "item" and q["z"][0] < l["elev"] + 4 or q["kind"] == "room" and q["q"]["area"] < 60)
                         and min(t[1 - ax] for t in q["plan"]["poly"]) < v - .3]
                # off the small rooms, the fixtures and the middle of a bay, where the columns' own dimension is written
                m = min((u + (w - u) * f for u, w in zip(stops, stops[1:]) for f in (.27, .73)), key=lambda m: sum(min(t) - .3 < m < max(t) + .3 for t in spans))
                DS.dim(sh, X, *(((m, near), (m, v)) if ax == 0 else ((near, m), (v, m))), 0)
    out = False
    for i in sorted(B.ext):                                           # the house above, where it reaches past the basement
        P = B.R[i]["plan"]["poly"]
        c = (sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P))
        if B.R[i]["level"] == B.main[0]["id"] and not (b[0] - .7 < c[0] < b[2] + .7 and b[1] - .7 < c[1] < b[3] + .7):
            sh.path([X(p) for p in P], "thin", DS.MID, dash="dash", close=True)
            out = True
    if out:
        w = B.box
        side = max(((b[0] - w[0], ((w[0] + b[0]) / 2, (w[1] + w[3]) / 2)), (w[2] - b[2], ((b[2] + w[2]) / 2, (w[1] + w[3]) / 2)), (b[1] - w[1], ((w[0] + w[2]) / 2, (w[1] + b[1]) / 2)), (w[3] - b[3], ((w[0] + w[2]) / 2, (b[3] + w[3]) / 2))), key=lambda q: q[0])
        if side[0] > 6:
            c = X(side[1])
            garage = any("arage" in B.E[j].get("name", "") for j, _ in B.rooms(B.main[0]))
            sh.put([(c[0], c[1] + d * k) for d in (0, 40, -40, 80, -80)], "NO BASEMENT HERE", sh.S["note"], bold=True, box=True)
            sh.put([(c[0], c[1] + d * k) for d in (14, 54, -26, 94, -66)], "garage slab on grade above" if garage else "first floor above, on its own foundation", sh.S["small"], box=True)
    for i, r in B.R.items():
        if r["kind"] == "item" and "window well" in B.T[r["type"]]["name"].lower():
            P = r["plan"]["poly"]
            c = X((sum(p[0] for p in P) / len(P), max(p[1] for p in P) if sum(p[1] for p in P) / len(P) > (b[1] + b[3]) / 2 else min(p[1] for p in P)))
            up = sum(p[1] for p in P) / len(P) > (b[1] + b[3]) / 2
            sh.put([(c[0] + dx * k, c[1] + (-9 if up else 9) * k) for dx in (0, 90, -90, 150, -150)], "WINDOW WELL WITH LADDER", sh.S["small"], box=True)
    return out
