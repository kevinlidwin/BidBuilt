"""Narrow two-story houses of 1,500 to 1,850 SF for twostory.py, two or three bedrooms around a stair that turns back.

Two bays run from the street to the back. The left one has the living room and the kitchen behind it; upstairs the primary bedroom
with its bath and closet, and a bedroom at the back. The right one has the front door, the hall and the stair beside it, then a half
bath, the laundry and a den; upstairs the hall bath behind the stair and a bedroom at the back.

A basement's stair turns back too, right under the main one, behind a door beside the front hall. The stairs then stand clear of
the thicker concrete below, so the right bay is a little wider. A finished basement has a bath at the front, a recreation room
behind it, and the equipment and a bedroom behind the stair.

One home of a row ("row": "end" or "middle") is the same house with one or both of its side walls shared with the next home: no
window, unit or pipe goes through those, and each home builds its own half of them.

A home of a row may have a one-car garage ("garage": 1) at the front of the left bay, in place of the living room. The living room is
then at the back of the right bay, beside the kitchen, and the laundry goes upstairs, over the half bath. The home is deeper for it.

Feet, x along the front and y from the street, as in twostory.py. The helpers that place walls, doors and rooms come from there."""
import math

import bim
import drawbelow as U
import drawgen as D

SF = (1500, 1850)               # at the top of this and above, twostory.py's wider house
ROW = 1650                      # a townhouse where no size is asked for
STAIR, GAP, RISERS, TREAD = 3.0, .33, 18, 11 / 12
RUN = (RISERS // 2 - 1) * TREAD + STAIR       # one flight and the landing
HALL = 3.6                      # clear, beside the stair
FOYER = 4.3
BATH = 7.8                      # the hall bath behind the stair, between wall centers
STRIP = 5.3
CLOSET = 2.3
POWDER, WASH = 4.7, 5.7
BAY = D.TI / 2 + HALL + 2 * STAIR + GAP + .04     # from the wall between the bays to the inside of the outer wall
RISERS0 = 16                    # down to the basement
RUN0 = (RISERS0 // 2 - 1) * TREAD + STAIR
FLIGHT = (RISERS // 2 - 1) * TREAD
GARAGE, CAR_W = 20.0, 11.5      # a one-car garage: how deep it is and the least width, clear
UP_WASH = 5.8                   # the laundry over the half bath, between wall centers
HALF, EQUIP = 5.0, 3.2          # beside a garage: the half bath and the closet for the equipment behind it


def tucked(brief):
    """A townhouse with its garage under the rooms at the front."""
    return bool(brief.get("row") and brief.get("garage"))


def over_garage():
    """The floor over a garage with rooms above: the wood floor, filled with insulation, and the second layer of board under it."""
    t = next(t for t in D.framing_types() if t["id"] == "DG-F-WOOD")
    return {**t, "id": "DG-F-GARAGE", "name": "Wood I-joist floor over the garage, insulated, two layers of 5/8 in Type X below", "layers": [{**q, "name": q["name"] + (", insulated between" if "joist" in q["name"].lower() else "")} for q in t["layers"]], "cost": t["cost"] + [["INS-BATT", "area", 1], ["DRY-2LAYER", "area", 1]]}


GARAGE_WALL = D._t("DG-GARAGE", "wall", "Wall beside the garage: 2x4 studs, insulated, 5/8 in Type X on the garage side", "#8C7B6B", [["WD-WALL-2X4", "area", 1], ["INS-BATT", "area", 1], ["DRY-WOOD", "area", 2]], thick=4.625,
                   layers=[{"name": "Gypsum board, Type X", "t": .625}, {"name": "2x4 studs, insulated", "t": 3.5}, {"name": "Gypsum board", "t": .5}])


# under an inside wall that carries the floor above: the slab is made thicker there. Its cost is the concrete under the slab
THICK = D._t("DG-THICK", "footing", "Thickened slab, 16 in wide, 12 in deep with the slab, under a bearing wall", "#A6A9A7", [["CONC-FTG", "volume", 1 / 27], ["EXC-STRUC", "volume", 1.5 / 27]], w=16, d=6, strip=True)


def shared(brief):
    """The sides of the house that stand against the next home."""
    return {"middle": ("left", "right"), "end": ("right",)}.get(brief.get("row"), ())


def party(te):
    """This home's half of the wall between two homes, as thick as its other walls so that the rooms do not move."""
    return D._t("DG-PARTY", "wall", "Wall to the next home, this home's half: 2x4 studs, sound insulation, two layers of 5/8 in Type X", "#8C7B6B",
                [["WD-WALL-2X4", "area", 1], ["INS-SOUND", "area", 1], ["DRY-WOOD", "area", 1], ["DRY-2LAYER", "area", 1]], thick=round(te * 12, 4), ext=True,
                layers=[{"name": "Gap to the next home", "t": round(te * 12 - 4.75, 4)}, {"name": "2x4 studs, insulated", "t": 3.5}, {"name": "Gypsum board, two layers", "t": 1.25}])


def fits(brief):
    """These rooms can be drawn in a small house."""
    return brief["stories"] == 2 and brief["beds"] <= 3 and brief["baths"] <= 2 and not brief.get("over")


def asked(brief):
    return bool(brief.get("row")) or fits(brief) and 0 < brief["sf"] < SF[1]


def room_for(brief, te):
    """(the gap between the flights, how far the stair stands off the outside wall, the right bay). Over a basement a wall fits in
    the gap, and both stairs clear the concrete."""
    if not brief["basement"]:
        return GAP, 0.0, BAY
    gap, off = D.TI + .05, max(0.0, (16 / 12 if brief["finish"] else U.CONC) - te)
    return gap, off, BAY - GAP + gap + off


def lines(c):
    te = c["te"]
    y0 = te + FOYER
    yh = y0 + RUN
    yb = yh + D.TI / 2 + .02
    W = c["wl"] + c["bay"] + te
    return {**c, "xa": c["wl"], "xb": W, "W": W, "y0": y0, "yt": yh, "yb": yb, "y3": yb + c.get("up", 0.0) + BATH}


def candidates(brief, want):
    te = {t["id"]: t for t in bim.library()["types"]}[D.EXT[brief["walls"]]]["thick"] / 12
    S, out = brief["sf"], []
    strip = STRIP if brief["baths"] >= 2 else 5.0
    gap, off, bay = room_for(brief, te)
    lg = lambda a, k, w=1.0: w * math.log(a / want[k]) ** 2
    car = tucked(brief)
    up, front = (UP_WASH, te + GARAGE + D.TI / 2) if car else (0.0, 0.0)
    for dd in (v / 2 for v in (range(74, 92) if car else range(66, 77))):
        for wl in (v / 4 for v in range(46, 67)):
            q = lines({"te": te, "wl": wl, "bay": bay, "up": up})
            W, fl, fr = q["W"], wl - te - D.TI / 2, bay - D.TI / 2
            area = 2 * W * dd - wl * front
            if wl < te + (CAR_W + D.TI / 2 if car else 11.1) or abs(math.log(area / S)) > .05:
                continue
            last = q["y3"] - 3.4 - strip                              # the back bedroom's door has to reach the hall
            back = dd - te - q["y3"]
            if back < 9.0:
                continue
            for p in (last - .75 * i for i in range(8 if car else 4)):
                big, rear = p - te, dd - te - p - strip
                if big < 10.8 or rear - CLOSET < 8.6:
                    continue
                for yk in ((front,) if car else (v / 2 for v in range(26, 39))):
                    if fl * (dd - yk - te) > (290 if brief["garage"] or "left" in shared(brief) else 400):
                        continue
                    beds = [fl * (rear - CLOSET) + 3.4 * CLOSET, fr * (back - CLOSET) + 3.4 * CLOSET]
                    living = (fl, yk - te) if not car else (fr, dd - te - q["yb"] - HALF - EQUIP)
                    rooms = [lg(living[0] * living[1], "living", 1.5), lg(fl * (dd - yk - te), "kitchen", 1.5), lg(fl * big, "bed1", 1.5)] + [lg(b, "bed") for b in beds]
                    sides = [living[0] / living[1], fl / (dd - yk - te), fl / big, fl / (rear - CLOSET), fr / (back - CLOSET)]
                    cost = 6 * (sum(rooms) / len(rooms) + 4 * max(0, max(beds) / (fl * big) - .9)) + 5 * sum(max(0, abs(math.log(v)) - .35) ** 2 for v in sides) / len(sides) + 6 * abs(math.log(area / S))
                    out.append({"small": True, "cost": cost, "D": dd, "wl": wl, "p": p, "yk": yk, "strip": strip, "te": te, "gap": gap, "off": off, "bay": bay, "up": up, "tuck": front, "flip": False, "f": D.features(dd, W, wl, yk, True, 0, 0, W)})
    return out


def living_floor(K, side, xh, blind, right):
    """The first floor with the living room at the street."""
    c, W, dd, te, ho, G, xa, TI = K.c, K.W, K.dd, K.te, K.ho, K.G, K.xa, D.TI
    wall, opening, room, item, lit, cellar = K.wall, K.opening, K.room, K.item, K.lit, K.brief["basement"]
    y0, yb, yk, inn, end = c["y0"], c["yb"], c["yk"], W - te, dd - te
    room("L1", "Stair hall", xh, y0 + 4, "dry", "hall")
    ks = wall("L1", ho, yk, xa, yk)
    opening(side["L1"], xa, min(yk - 3.6, te + 7.0), "DG-OPEN6")
    opening(ks, xa / 2 + .6, yk, "DG-OPEN6")
    room("L1", "Living room", xa / 2, yk / 2, "dry", "living")
    lit("L1", "front", te, xa, (xa - te) * (yk - te), None if blind else "left", (yk * .5, yk * .78))
    room("L1", "Kitchen and dining", xa / 2, (yk + dd) / 2, "dry", "kitchen")
    D.kitchen(lambda t, x, y, rot=0, **kw: item("L1", t, x, y, rot, **kw), opening, {"rear": K.out["L1"]["rear"], "left": K.out["L1"]["left"]}, xa, bool(blind), dd, yk, te, te)
    behind = wall("L1", xa, yb, W - ho, yb)
    xq, y2 = xa + POWDER, yb + WASH
    yu = y2 if G or cellar else y2 + 3.2                                        # without a garage the laundry holds the water heater and the air handler too
    wall("L1", xq, yb, xq, yu)
    wall("L1", xa, y2, xq, y2)
    wash = wall("L1", xq, yu, W - ho, yu)
    room("L1", "Half bath", (xa + xq) / 2, (yb + y2) / 2, "wet", "half")
    opening(behind, xa + 1.75, yb, "DG-WD-2468", swing=(xa + 1.75, yb + 3), toward=(xa, yb))
    item("L1", "I-LAV", xa + TI / 2 + .95, y2 - TI / 2 - .76, w=1.6)
    item("L1", "I-WC", xq - TI / 2 - 1.3, y2 - TI / 2 - 1.2)
    room("L1", "Laundry", (xq + inn) / 2, (yb + yu) / 2, "wet", "laundry")
    opening(wash, xq + 1.7, yu, "D-WD-2868", swing=(xq + 1.7, yu + 3), toward=(xq, yu))
    item("L1", "DG-WASH", inn - 3.85, yb + TI / 2 + 1.35, 180)
    item("L1", "DG-DRY", inn - 1.4, yb + TI / 2 + 1.35, 180)
    if not G and not cellar:
        item("L1", "I-WH", inn - 1.2, yb + 4.3)
        item("L1", "DG-AHU", inn - 1.3, yu - 1.6)
        item("L1", "DG-PANEL", xq + TI / 2 + .22, yb + 4.6, 90)
    room("L1", "Den", (xa + inn) / 2, (yu + dd) / 2, "bed", "den")
    opening(side["L1"], xa, min(y2 + 2.2, dd - 7.5), "DG-OPEN3")
    lit("L1", "rear", xa, inn, (inn - xa) * (end - y2), right, ((yu + dd) / 2 + .5,))


def garage_floor(K, wall_a, xh, xw, xe, right):
    """The first floor with a garage at the street: the hall runs past the stair and the half bath to the living room at the back, and
    the kitchen is behind the garage. wall_a: the wall between the bays. xw: the line of the hall's other side."""
    c, W, dd, te, ho, xa, TI = K.c, K.W, K.dd, K.te, K.ho, K.xa, D.TI
    wall, opening, room, item, lit = K.wall, K.opening, K.room, K.item, K.lit
    y0, yb, yk, inn, end = c["y0"], c["yb"], c["yk"], W - te, dd - te
    y2, ym = yb + HALF, yb + HALF + EQUIP
    flat = shared(K.brief)
    room("L1", "Stair hall", xh, y0 + 4, "dry", "hall")
    room("L1", "Garage", xa / 2, yk / 2, "garage", "garage")
    opening(K.out["L1"]["front"], (te + xa - TI / 2) / 2, ho, "DG-OH-0907")
    yd = yk - 2.6
    opening(wall_a["cars"], xa, yd, "DG-ENTRY", swing=(xa - 3, yd), toward=(xa, yk))
    K.add("wall", "DG-GARAGE", level="L1", a=[ho, yk], b=[xa, yk], height=D.PLATE)
    item("L1", "DG-PANEL", te + 2.4, yk - TI / 2 - .22)
    # behind the stair: the half bath, then the water heater and the air handler
    beside = wall("L1", xw, yb, xw, ym)
    wall("L1", xw, yb, W - ho, yb)
    wall("L1", xw, y2, W - ho, y2)
    back = wall("L1", xa, ym, W - ho, ym)
    room("L1", "Half bath", (xw + inn) / 2, (yb + y2) / 2, "wet", "half")
    opening(beside, xw, yb + 1.6, "DG-WD-2468", swing=(xw + 3, yb + 1.6), toward=(xw, yb))
    item("L1", "I-WC", inn - 1.35, y2 - TI / 2 - 1.2)
    item("L1", "I-LAV", inn - 3.75, y2 - TI / 2 - .76, w=1.6)
    room("L1", "Utility", (xw + inn) / 2, (y2 + ym) / 2, "wet", "utility")
    opening(back, (xw + inn) / 2, ym, "DG-BIFOLD", swing=((xw + inn) / 2, ym + 9))
    item("L1", "I-WH", inn - 1.1, (y2 + ym) / 2)
    item("L1", "DG-AHU", xw + 1.3, (y2 + ym) / 2)
    # the back: the living room beside the kitchen
    opening(back, xh, ym, "DG-OPEN3")
    room("L1", "Living room", (xa + inn) / 2, (ym + dd) / 2, "dry", "living")
    lit("L1", "rear", xa, inn, (inn - xa) * (end - ym), right, ((ym + dd) / 2 + .5,))
    room("L1", "Kitchen and dining", xa / 2, (yk + dd) / 2, "dry", "kitchen")
    blind = "left" in flat
    D.kitchen(lambda t, x, y, rot=0, **kw: item("L1", t, x, y, rot, **kw), opening, {"rear": K.out["L1"]["rear"], "left": K.out["L1"]["left"]}, xa, blind, dd, yk, te, te)
    opening(wall_a["L1"], xa, min((ym + dd) / 2, dd - 7.4), "DG-OPEN6")


def rooms(K):
    """The rooms of both floors. Gives back (x of the front door, the floor opening's left, right, front and back, the stair's switches,
    the back of the opening over a basement stair)."""
    c, W, dd, te, ho, G, xa, TI = K.c, K.W, K.dd, K.te, K.ho, K.G, K.xa, D.TI
    add, wall, opening, room, item, win, lit = K.add, K.wall, K.opening, K.room, K.item, K.win, K.lit
    beds, baths, cellar, GAP, off = K.brief["beds"], K.brief["baths"], K.brief["basement"], c["gap"], c["off"]
    flat = shared(K.brief)
    blind = G or "left" in flat                                       # no glass on that side
    right = None if "right" in flat else "right"
    y0, yh, yb, y3, yk, p, st = (c[k] for k in ("y0", "yt", "yb", "y3", "yk", "p", "strip"))
    inn = W - te                                                      # inside faces of the outer wall, and of the rear one
    end = dd - te
    xe = inn - off                                                    # the stair's side at the outer wall
    x0 = xe - .02 - 2 * STAIR - GAP                                   # and at the hall
    side = {lv: wall(lv, xa, yk if lv == "L1" and tucked(K.brief) else ho, xa, dd - ho) for lv in ("L1", "L2")}
    if tucked(K.brief):
        side["cars"] = add("wall", "DG-GARAGE", level="L1", a=[xa, ho], b=[xa, yk], height=D.PLATE)
    xh = xa + TI / 2 + HALL / 2                                       # the middle of the hall
    stair = add("stair", "DG-S-HOUSE", level="L1", p=[x0 + STAIR / 2, y0], dir=90, w=STAIR, shape="U", turn="left" if K.flipx else "right", gap=GAP, risers=RISERS, guard="none")
    for s in ("left", "right"):
        add("railing", "H-WOOD", level="L1", stair=stair["id"], side=s)
    add("railing", "H-WOOD", level="L2", path=[[x0 + STAIR + .1, y0 - .12], [x0 - .12, y0 - .12], [x0 - .12, yh]])
    opening(K.out["L1"]["front"], xh, ho, "DG-ENTRY", swing=(xh, 5), toward=(xa, ho))
    if cellar:                                                        # the stair down, under the main one and closed in
        xm, yl = x0 + STAIR + GAP / 2, y0 + FLIGHT
        under = add("stair", "DG-S-BASE", level="L0", p=[x0 + STAIR / 2, y0], dir=90, w=STAIR, shape="U", turn="left" if K.flipx else "right", gap=GAP, risers=RISERS0, guard="none")
        for s in ("left", "right"):
            add("railing", "H-WOOD", level="L0", stair=under["id"], side=s)
        head = wall("L1", xm, y0 - TI / 2, W - ho, y0 - TI / 2)
        wall("L1", xm, y0 - TI / 2, xm, yl)
        x2 = (xm + GAP / 2 + xe) / 2
        opening(head, x2, y0 - TI / 2, "D-WD-2868", swing=(x2, y0 - 3), toward=(W, y0))
        add("wall", D.INN, level="L1", a=[xm, yl], b=[W - ho, yl], base=2.4, height=1.7)      # closes the space under the landing, over the heads of people going down
        for a, b, h in ((y0 + 2 * TREAD, y0 + 5 * TREAD, 1.0), (y0 + 5 * TREAD, yl, 2.6), (yl, yb, 4.1)):      # and beside the first flight
            add("wall", D.INN, level="L1", a=[x0 - TI / 2, a], b=[x0 - TI / 2, b], height=h)
        room("L1", "Basement stair", x2, (y0 + yl) / 2, "dry", "stair")
        if off > .3:                                                  # framed out to the face of the finished wall below
            for lv in ("L1", "L2"):
                wall(lv, xe + TI / 2, y0 - TI / 2 if lv == "L1" else y0, xe + TI / 2, yb)

    if tucked(K.brief):
        garage_floor(K, side, xh, x0 - TI / 2, xe, right)
    else:
        living_floor(K, side, xh, blind, right)

    # ---- second floor
    room("L2", "Hall", xh, y0 + 4, "dry", "hall")
    xw = x0 - TI / 2                                                  # the hall goes on beside the bath
    y4 = yb + c.get("up", 0.0)                                        # the front of the bath, behind a laundry if there is one up here
    beside = wall("L2", xw, yb, xw, y3)
    wall("L2", xw, yb, W - ho, yb)
    stop = wall("L2", xa, y3, W - ho, y3)
    room("L2", "Bath 2" if baths >= 2 else "Bath", (xw + inn) / 2, (y4 + y3) / 2, "wet", "bath")
    opening(beside, xw, y4 + 1.7, "DG-WD-2468", swing=(xw + 3, y4 + 1.7), toward=(xw, y4))
    item("L2", "DG-TUB", (xw + TI / 2 + inn) / 2, y3 - TI / 2 - 1.34)
    item("L2", "I-WC", inn - 1.2, y3 - TI / 2 - 2.67 - 1.35, 270)
    item("L2", "I-LAV", inn - .76, y4 + TI / 2 + 1.3, 270, w=2.2)
    if right:
        win("L2", "right", (y4 + y3) / 2 - .4, "DG-N-2020")
    if y4 > yb:
        wall("L2", xw, y4, W - ho, y4)
        room("L2", "Laundry", (xw + inn) / 2, (yb + y4) / 2, "wet", "laundry")
        opening(beside, xw, yb + 1.75, "D-WD-2868", swing=(xw + 3, yb + 1.75), toward=(xw, yb))
        item("L2", "DG-WASH", inn - 3.75, y4 - TI / 2 - 1.35)
        item("L2", "DG-DRY", inn - 1.4, y4 - TI / 2 - 1.35)
    win("L2", "front", xh, "DG-N-3050")

    def bedroom(name, key, a, b, ya, yz, host, at, swing, toward, wall_, flank):
        opening(host, *at, "D-WD-2868", swing=swing, toward=toward)
        room("L2", name, (a + b) / 2, (ya + yz) / 2, "bed", key)
        mid = (ya + yz) / 2
        lit("L2", wall_, a, b, (b - a) * (yz - ya), flank, (mid, mid + 3.6))
    left = None if blind else "left"
    bedroom("Primary bedroom", "bed1", te, xa, te, p, side["L2"], (xa, p - 2.0), (xa - 3, p - 2.0), (xa, p), "front", left)
    door = wall("L2", ho, p, xa, p)
    wall("L2", ho, p + st, xa, p + st)
    if baths >= 2:
        xc = te + 8.0
        wall("L2", xc, p, xc, p + st)
        K.bath("L2", "Bath 1", te - TI / 2, xc, p, p + st - TI / 2, door, "DG-SHOWER")
        if not blind:
            win("L2", "left", p + st / 2, "DG-N-2020")
        at = (xc + xa) / 2
    else:
        at = xa / 2
    opening(door, at, p, "DG-WD-2468", swing=(at, p + 3), toward=(xa, p))
    room("L2", "Closet 1", at, p + st / 2, "bed", "closet1")
    ya = p + st
    K.closet("L2", ho, xa, ya, 1, bay=xa)
    bedroom("Bedroom 2", "bed", te, xa, ya + CLOSET, end, side["L2"], (xa, ya + 1.75), (xa - 3, ya + 1.75), (xa, ya + 4), "rear", left)
    K.closet("L2", xa, W - ho, y3, 1, bay=xa)
    n = "Bedroom 3" if beds >= 3 else "Den"
    bedroom(n, "bed" if beds >= 3 else "den", xa, inn, y3 + CLOSET, end, stop, (xa + 1.75, y3), (xa + 1.75, y3 + 3), (xa, y3), "rear", right)
    return xh, x0, xe, y0, yh, ((xa + .3, te + 2.2), (xa + .3, y0 + 1.0)), y0 + RUN0


def basement(K, v):
    """The walls, rooms and equipment under a small house, called by drawbelow.build() once its outside walls and slab stand."""
    add, wall, opening, room, item, TI = K.add, K.wall, K.opening, K.room, K.item, D.TI
    W, dd, xa, xs, y0 = v["x1"], v["dd"], v["xa"], v["hx0"], v["y0"]
    fin, walk, f, r, c, q = K.fin, K.walk, K.f, K.r, U.CONC / 2, K.q
    thick = (6.5 if fin else 5.5) / 12
    ye = y0 + RUN0 + .02                                              # the back of the stair
    wall(xs - thick / 2, y0, xs - thick / 2, ye + TI, K.bear)         # carries the floor beside its opening
    add("footing", "DG-STRIPB", level="L0", a=[xs - thick / 2, y0 - .3], b=[xs - thick / 2, ye + TI + .3], offset=-4 / 12)
    posts = K.beam([xa, c], [xa, dd - c])
    ex, x = W - K.t, xa + TI / 2 + 5.3                                # inside of the outer wall; the window at the back of this bay
    if not fin:
        room("L0", "Basement", xa / 2, dd * .42, None, "basement", height=U.WALL0)
        K.way_out(x, xa / 2 if walk else None)
        item("L0", "I-WH", ex - 1.3, ye + 2.0, 270)
        item("L0", "DG-AHU", ex - 1.4, ye + 5.3, 270)
        item("L0", "DG-PANEL", ex - .22, ye + 9.4, 90)
        return
    clear = lambda y, lo, hi: min((lo + (hi - lo) * i / 20 for i in range(21)), key=lambda u: (any(abs(u - p) < 1.75 for p in posts), abs(u - y)))      # a door between the columns
    yb = ye + TI
    wall(xs - thick / 2, ye + TI / 2, W - q, ye + TI / 2)
    deep = max(10.2, min(12.5, (r - yb) * .6))
    ym = r - deep - TI / 2                                            # between the equipment and the bedroom
    wall(xa, ym, W - q, ym)
    line = wall(xa, ye + TI / 2, xa, K.y_rear, height=K.low)
    wall(xa, ye + TI / 2, xs - thick / 2, ye + TI / 2)
    yd = clear(yb + 1.9, yb + 1.6, ym - TI / 2 - 1.6)
    opening(line, xa, yd, "D-WD-2868", swing=(xa - 3, yd), toward=(xa, ym))
    room("L0", "Mechanical and storage", (xa + ex) / 2, (yb + ym) / 2, None, "utility", height=U.WALL0)
    item("L0", "DG-AHU", ex - 1.5, yb + 1.4, 180)
    item("L0", "I-WH", ex - 4.4, yb + 1.3, 180)
    item("L0", "DG-PANEL", ex - .22, ym - TI / 2 - 1.3, 90)
    # the bedroom, its closet beside the door
    yt, xc = ym + TI / 2, xa + 3.6
    yd = clear(yt + 1.7, yt + 1.6, r - 1.7)
    opening(line, xa, yd, "D-WD-2868", swing=(xa + 3, yd), toward=(xa, ym))
    wall(xc, ym, xc, ym + U.CLOSET)
    U.closet(add, opening, room, xc, W - q, ym, 1, U.WALL0)
    room("L0", "Basement bedroom", (xa + ex) / 2, (ym + U.CLOSET + r) / 2, "bed", "bed", height=U.WALL0)
    # the bath at the front, and a closet where the bay is wider than it needs
    y = f + U.BATH + TI / 2
    wide = xa - TI / 2 - K.t
    xr = K.t - TI / 2 if wide < 12.4 else xa - 9.0
    door = wall(xa, q, xa, y, height=K.low)
    side = wall(q, y, xa, y)
    if wide >= 12.4:
        wall(xr, q, xr, y)
        opening(side, (K.t + xr) / 2, y, "DG-WD-2468", swing=((K.t + xr) / 2, y + 3), toward=(0, y))
        room("L0", "Storage", (K.t + xr) / 2, (f + y) / 2, "bed", "closet", height=U.WALL0)
    U.bath(add, opening, room, item, door, xa, xr, f, y, (xa + TI / 2 + 1.0, ym - TI / 2 - 1.0))
    room("L0", "Recreation room", (K.t + xa) / 2, (y + r) / 2, "dry", "rec", height=U.WALL0)
    K.way_out(x, (K.t + xa) / 2 if walk else None)
