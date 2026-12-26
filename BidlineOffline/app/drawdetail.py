"""Enlarged typical details for a framed house: the eave, and a window's head and sill. They are drawn from what the model
holds (the wall's thickness and layers, the roof's slope and overhang, the window's head height), in BidLine's own hand. Sizes of
members are placeholders, as on the other sheets."""
import math
import re

P = 18.0         # points for an inch of building: 3" = 1'-0"
LABEL = '3" = 1\'-0"'


def _facts(B):
    """What the details are drawn from, or None when the building is not a framed house with a sloped roof."""
    w = max((B.E[i] for i in B.own), key=lambda e: B.R[e["id"]]["q"]["length"], default=None)
    rf = next((e for e in B.m["els"] if e["kind"] == "roof"), None)
    if not w or not rf:
        return None
    t, rt = B.T[w["type"]], B.T[rf["type"]]
    pitch = float(rf.get("pitch") or rt.get("pitch") or 0)
    names = [str(q.get("name") or "") for q in t.get("layers") or []]
    stud = next((n for n in names if re.search(r"2x\d", n)), "")
    if not pitch or not stud:
        return None
    deep = {"4": 3.5, "6": 5.5, "8": 7.25}.get(re.search(r"2x(\d)", stud).group(1), 5.5)
    side = next((n for n in names if re.search("siding|brick|stucco|veneer", n, re.I)), names[0] if names else "Siding")
    over = max(0.0, (B.box[0] - B.rbox[0])) * 12 or 12.0
    win = next((B.T[e["type"]] for e in B.m["els"] if e["kind"] == "window"), None)
    return {"deep": deep, "stud": stud, "side": side, "pitch": pitch, "over": min(over, 30.0), "roof": rt["name"], "win": win}


class _Pen:
    """Inches of building to the sheet, with leaders to a column of lettering."""

    def __init__(self, sh, ox, oy, col):
        self.sh, self.ox, self.oy, self.col, self.rows = sh, ox, oy, col, []
        self.p = P * sh.k

    def __call__(self, q):
        return self.ox + q[0] * self.p, self.oy - q[1] * self.p

    def box(self, x0, y0, x1, y1, fill=None, w="thin", cross=False):
        a, b = self((x0, y1)), self((x1, y0))
        self.sh.rect(a[0], a[1], b[0], b[1], w, fill=fill)
        if cross:                                                     # wood cut across its length
            self.sh.line(a, b, "thin")
            self.sh.line((a[0], b[1]), (b[0], a[1]), "thin")

    def poly(self, pts, fill=None, w="thin", dash=None, close=True):
        self.sh.path([self(q) for q in pts], w, fill=fill, dash=dash, close=close)

    def batts(self, x0, y0, x1, y1, up=True):
        """Insulation: a line that weaves between two faces."""
        n = max(2, int(abs((y1 - y0) if up else (x1 - x0)) / 2.2))
        pts = [(x0 if j % 2 == 0 else x1, y0 + (y1 - y0) * j / n) if up else (x0 + (x1 - x0) * j / n, y0 if j % 2 == 0 else y1) for j in range(n + 1)]
        self.poly(pts, close=False)

    def say(self, at, text):
        self.rows.append((at, text))

    def letter(self, top):
        sh, k = self.sh, self.sh.k
        y = top
        for at, text in sorted(self.rows, key=lambda r: -r[0][1]):      # each beside what it names, pushed down where they would touch
            a = self(at)
            y = max(y, a[1] - 2 * k)
            sh.circle(a, 1.6 * k, "thin", fill=(0, 0, 0))
            sh.line(a, (self.col - 5 * k, y), "thin")
            sh.text(self.col, y, text, sh.S["small"])
            y += sh.S["small"] * k * 1.75


def eave(sh, B, cell, n):
    """The eave: truss heel on the wall plates, overhang, fascia, gutter, vented soffit and the air way over the insulation."""
    import drawsheets as D
    f = _facts(B)
    if not f:
        return False
    k = sh.k
    x0, y0, x1, y1 = cell
    d, s, oh = f["deep"], f["pitch"] / 12, f["over"]
    run = 18.0
    pen = _Pen(sh, x0 + (oh + 9) * P * k, y0 + (y1 - y0) * .62, x0 + (oh + 9 + run + 3) * P * k)                                                        # how far into the building the drawing goes
    dv = 3.5 * math.sqrt(1 + s * s)
    tail = 3.5 - oh * s
    pen.box(-.5, -16, 0, 0, fill=D.PALE)                              # sheathing
    pen.box(-1.2, -16, -.5, tail - 1.2)                               # siding
    pen.box(0, -16, d, -3)
    pen.batts(.3, -16, d - .3, -3.2)
    pen.box(0, -3, d, -1.5, cross=True)
    pen.box(0, -1.5, d, 0, cross=True)
    pen.box(d, -16, d + .5, -.6, fill=D.PALE)                         # wall board
    pen.box(d + .5, -.6, run, 0, fill=D.PALE)                         # ceiling board
    pen.box(0, 0, run, 3.5)                                           # bottom chord
    pen.poly([(-oh, tail), (run, 3.5 + run * s), (run, 3.5 + run * s + dv), (-oh, tail + dv)])
    pen.poly([(-oh - 1.5, tail + dv + .1), (run, 3.5 + run * s + dv + .1), (run, 3.5 + run * s + dv + .75), (-oh - 1.5, tail + dv + .75)], fill=D.PALE)
    pen.poly([(-oh - 2.3, tail + dv + .85), (run, 3.5 + run * s + dv + 1.15)], w="medium", close=False)
    pen.box(-oh - 1.5, tail - 1.6, -oh, tail + dv)                    # fascia
    pen.poly([(-oh - 1.5, tail + dv - .6), (-oh - 6, tail + dv - .6), (-oh - 6, tail - .9), (-oh - 1.5, tail - .9)], w="medium", close=False)
    pen.poly([(-oh, tail - 1.2), (-1.2, tail - 1.2)], close=False)
    pen.poly([(-oh, tail - .7), (-1.2, tail - .7)], close=False)
    pen.poly([(-oh * .7, tail - .95), (-oh * .3, tail - .95)], w="medium", dash="dot", close=False)
    top = min(12.0, 3.5 + d * s + 1.0)
    for j in range(int((run - d) / 3.2)):                             # insulation over the ceiling, kept clear of the roof deck
        xa = d + j * 3.2
        h = min(12.0, 3.5 + xa * s - 1.2)
        pen.poly([(xa, 3.6), (xa + 1.6, 3.5 + max(1.5, h)), (xa + 3.2, 3.6)], close=False)
    pen.poly([(.5, 3.5 + .5 * s - .9), (run - 2, 3.5 + (run - 2) * s - .9)], dash="dash", close=False)
    pen.say((14, 3.5 + 14 * s + dv + 1.0), f"{f['roof']}, {f['pitch']:g} in 12")
    pen.say((8, 3.5 + 8 * s + dv + .4), "Roof sheathing with clips, underlayment over it")
    pen.say((11, 3.5 + 11 * s + dv / 2), "Truss top chord, by the truss maker")
    pen.say((5, 3.5 + 5 * s - .9), "Air way kept open over the insulation, from the soffit vent up")
    pen.say((15, 5.5), "Ceiling insulation to the energy code")
    pen.say((13, 1.7), "Truss bottom chord, tied down at each bearing")
    pen.say((d / 2, -.8), "Double top plate")
    pen.say((run - 4, -.3), "Gypsum board ceiling")
    pen.say((d / 2, -9), f"{f['stud']}")
    pen.say((-.85, -13), f"{f['side']} over wrap and sheathing")
    pen.say((-oh * .5, tail - .95), "Vented soffit")
    pen.say((-oh - .75, tail + 1), "Fascia board, drip edge over it")
    pen.say((-oh - 4, tail - .9), "Gutter, sloped to the downspouts")
    pen.letter(y0 + 30 * k)
    a, b = pen((-oh, tail - 5)), pen((0, tail - 5))
    sh.line(a, b, "thin")
    for c in (a, b):
        sh.line((c[0] - 3 * k, c[1] + 3 * k), (c[0] + 3 * k, c[1] - 3 * k), "medium")
    sh.text((a[0] + b[0]) / 2, a[1] + 8 * k, D.feet(oh / 12), sh.S["small"], anchor="m", box=True)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Eave", sh.at(LABEL))
    return True


def window(sh, B, cell, n):
    """A window in the outside wall, cut through its head and its sill."""
    import drawsheets as D
    f = _facts(B)
    if not f or not f["win"]:
        return False
    k = sh.k
    x0, y0, x1, y1 = cell
    d = f["deep"]
    pen = _Pen(sh, x0 + 7 * P * k, y0 + (y1 - y0) * .5, x0 + (7 + d + 8) * P * k)
    gap, up, dn = 6.0, 22.0, 20.0                                     # glass shown each side of the break, wall above and below
    for lo, hi in ((gap + 1, gap + up), (-gap - dn, -gap - 1)):       # the wall above the head and below the sill
        pen.box(-.5, lo, 0, hi, fill=D.PALE)
        pen.box(-1.2, lo, -.5, hi)
        pen.box(d, lo, d + .5, hi, fill=D.PALE)
    hb, ht = gap + 2.2, gap + 2.2 + 9.25
    pen.box(0, hb, 1.5, ht, cross=True)                               # header, two pieces with a filler
    pen.box(d - 1.5, hb, d, ht, cross=True)
    pen.box(1.5, hb, d - 1.5, ht, fill=D.PALE)
    pen.box(0, ht, d, ht + 1.5, cross=True)
    pen.box(0, ht + 1.5, d, gap + up)
    pen.batts(.3, ht + 1.7, d - .3, gap + up)
    pen.box(0, gap + .7, d, hb, cross=True)                           # flat piece under the header
    sb = -gap - 2.2
    pen.box(0, sb - 1.5, d, sb, cross=True)                           # rough sill, doubled
    pen.box(0, sb - 3, d, sb - 1.5, cross=True)
    pen.box(0, -gap - dn, d, sb - 3)
    pen.batts(.3, -gap - dn, d - .3, sb - 3.2)
    for lo, hi in ((1.0, gap + .7), (sb, -1.0)):                       # the window's frame and glass, broken in the middle
        pen.box(-1.2, lo, 2.4, hi)
        pen.poly([(.6, lo + .5), (.6, hi - .5)], w="medium", close=False)
        pen.poly([(1.1, lo + .5), (1.1, hi - .5)], w="medium", close=False)
    for y in (1.0, -1.0):
        pen.poly([(-3, y), (-.6, y), (.2, y + .7), (1.0, y - .7), (1.8, y), (d + 2, y)], close=False)
    pen.poly([(-.5, gap + 3.4), (-.5, gap + .9), (-2.0, gap + .5), (-2.0, gap + .1)], w="medium", close=False)        # head flashing
    pen.poly([(2.4, sb + .15), (-1.9, sb - .35), (-1.9, sb - 1.0)], w="medium", close=False)                           # sill pan
    pen.box(d + .5, gap - .4, d + 1.2, gap + 2.9)                     # inside trim at the head
    pen.box(d + .5, sb - 2.6, d + 1.2, sb + .2)
    pen.poly([(2.4, sb + .2), (d + 2.0, sb + .2), (d + 2.0, sb + .9), (2.4, sb + .9)])        # stool
    hd = (f["win"].get("sill") or 0) + (f["win"].get("h") or 0)
    pen.say((d / 2, gap + up - 4), f"{f['stud']}")
    pen.say((d - .75, (hb + ht) / 2), "Header on edge, size on the framing plan, insulated between")
    pen.say((-1.4, gap + .6), "Head flashing over the trim, lapped under the wrap")
    pen.say((.85, gap - 1.2), "Window by its maker, set and sealed as its instructions say")
    pen.say((d + .85, gap + 1.5), "Inside trim")
    pen.say((.85, -gap + 1.5), "Glass as the energy code asks, tempered where the schedule says")
    pen.say((d + 1.2, sb + .55), "Stool and apron")
    pen.say((-.6, sb - .3), "Sill pan sloped out, flashing tape up the sides")
    pen.say((d / 2, sb - 2.2), "Doubled rough sill")
    pen.say((-.85, -gap - dn + 4), f"{f['side']} over wrap and sheathing")
    pen.letter(y0 + 30 * k)
    if hd:
        c = pen((-1.2, gap + up + 2.5))
        sh.text(c[0], c[1], f"WINDOW HEAD {D.feet(hd)} ABOVE THE FLOOR, SIZES IN THE SCHEDULE", sh.S["small"], True)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Window head and sill", sh.at(LABEL))
    return True


def base(sh, B, cell, n):
    """Where the framed wall sits on the foundation: a basement wall with the floor joists on it, or the edge of a slab."""
    import drawsheets as D
    f = _facts(B)
    if not f:
        return False
    k = sh.k
    x0, y0, x1, y1 = cell
    d = f["deep"]
    bl = B.below[0] if B.below else None
    fd = next((r for r in B.R.values() if r["kind"] == "wall" and r["z"][1] <= B.base + .1 and (not bl or r["level"] == bl["id"])), None)
    cw = round(B.T[fd["type"]]["thick"]) if fd else 8.0               # the concrete wall under the framed one
    fl = next((r for r in B.R.values() if bl and r["kind"] == "floor" and abs(r["z"][1] - B.base) < .05), None)
    jd = round((fl["z"][1] - fl["z"][0]) * 12 - .75, 2) if fl else 0   # joist depth under the subfloor
    jd = jd if 7 <= jd <= 16 else (11.875 if bl else 0)
    run = 20.0
    pen = _Pen(sh, x0 + 13 * P * k, y0 + (y1 - y0) * (.62 if bl else .5), x0 + (13 + run + 3) * P * k)
    if bl:                                                            # y = 0 at the top of the concrete wall
        top = 1.5 + jd + .75
        pen.poly([(0, -12), (0, 0), (cw, 0), (cw, -12)], fill=D.PALE, w="medium", close=False)
        pen.box(.25, 0, 5.75, 1.5, cross=True)                        # sill plate
        pen.poly([(3, 1.5), (3, -8), (4.5, -8)], w="medium", close=False)        # anchor bolt
        pen.box(0, 1.5, 1.25, 1.5 + jd, cross=True)                   # rim board
        pen.box(1.25, 1.5, run, 1.5 + 1.5)                            # joist flanges and web
        pen.box(1.25, jd, run, 1.5 + jd)
        pen.poly([(1.25, 1.5 + jd / 2 + .2), (run, 1.5 + jd / 2 + .2)], close=False)
        pen.poly([(1.25, 1.5 + jd / 2 - .2), (run, 1.5 + jd / 2 - .2)], close=False)
        pen.batts(1.4, 3.1, 6.5, jd - .1)
        pen.box(0, 1.5 + jd, run, top, fill=D.PALE)                   # subfloor
        pen.poly([(-10, -5), (0, -5)], w="heavy", close=False)        # the ground
        for j in range(5):
            pen.poly([(-9.5 + j * 2, -5), (-10.5 + j * 2, -6.2)], close=False)
        pen.say((cw / 2, -9), f"Concrete basement wall, {cw:g} in, rebar by the engineer")
        pen.say((3, -5), "Anchor bolt, size and spacing by the engineer")
        pen.say((4.5, .75), "Treated sill plate on a sill seal")
        pen.say((.6, 1.5 + jd * .6), "Rim board, insulated and sealed behind")
        pen.say((14, 1.5 + jd / 2), "Floor joists by their maker")
        pen.say((17, top - .35), "Subfloor, glued and nailed")
        pen.say((-6, -5), "Ground 8 in or more below the siding, sloped away")
    else:                                                             # y = 0 at the top of the slab
        top = 0
        pen.poly([(0, -14), (0, 0), (run, 0), (run, -4), (cw + 6, -4), (cw, -10), (cw, -14)], fill=D.PALE, w="medium", close=False)
        for j in range(9):                                            # gravel under the slab
            pen.sh.circle(pen((cw + 7 + j * 2, -4.9)), .7 * k, "thin")
        pen.poly([(cw + 6, -4.2), (run, -4.2)], w="medium", dash="dash", close=False)
        pen.poly([(3, 1.5), (3, -8), (4.5, -8)], w="medium", close=False)
        pen.poly([(-10, -7), (0, -7)], w="heavy", close=False)
        for j in range(5):
            pen.poly([(-9.5 + j * 2, -7), (-10.5 + j * 2, -8.2)], close=False)
        pen.say((cw / 2, -11), f"Foundation wall, {cw:g} in concrete, on the footing")
        pen.say((3, -5), "Anchor bolt, size and spacing by the engineer")
        pen.say((cw + 12, -2), "Concrete slab on a vapor retarder and gravel")
        pen.say((-6, -7), "Ground 8 in or more below the siding, sloped away")
    pen.box(0 if bl else .25, top, d, top + 1.5, cross=True)          # bottom plate
    pen.box(0, top + 1.5, d, top + 13)
    pen.batts(.3, top + 1.7, d - .3, top + 13)
    pen.box(-.5, top + (-jd - 1.5 if bl else 0), 0, top + 13, fill=D.PALE)
    pen.box(-1.2, top + (-jd - 2.5 if bl else -1), -.5, top + 13)
    pen.box(d, top + .6, d + .5, top + 13, fill=D.PALE)
    pen.box(d + .5, top, d + 1.1, top + 4.5)                          # base trim
    pen.say((d / 2, top + .75), "Bottom plate" if bl else "Treated bottom plate on a sill seal")
    pen.say((d / 2, top + 8), f"{f['stud']}")
    pen.say((-.85, top + 11), f"{f['side']} over wrap and sheathing")
    pen.say((d + .25, top + 6), "Gypsum board, base trim at the floor")
    pen.letter(y0 + 30 * k)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Wall on the basement wall" if bl else "Wall at the slab edge", sh.at(LABEL))
    return True


NOTES = ["These are typical details: they show how the parts go together, not their sizes. Sizes of framing, anchors and reinforcing come from the engineer and the makers.",
         "Lap every layer of wrap and flashing over the one below it, so water runs out and not in.",
         "Seal the wall board, plates and rim to each other where the energy code asks for an air barrier.",
         "Keep wood that touches concrete treated, or separate it from the concrete.",
         "Follow the instructions of the window, siding and roofing makers where they ask for more than is drawn here."]


def shared(sh, B, cell, n):
    """Looking down on the wall between two homes: this one's half, and the next home's dashed beyond the gap."""
    import drawhomefire
    import drawsheets as D
    if not B.party:
        return False
    k = sh.k
    x0, y0, x1, y1 = cell
    ls = {q["name"]: q["t"] for q in B.T["DG-PARTY"]["layers"]}
    gap, stud, board = ls["Gap to the next home"], ls["2x4 studs, insulated"], ls["Gypsum board, two layers"]
    run, h, wide = 26.0, board + stud, 2 * gap
    gap = min(gap, 1.0)                                               # drawn short where brick on the front makes every wall thick
    pen = _Pen(sh, x0 + 2 * P * k, y0 + 44 * k + 2 * (h + gap) * P * k, x0 + (run + 7) * P * k)
    pen.box(0, 0, run, board / 2, fill=D.PALE)                        # y = 0 at the face in this home's room
    pen.box(0, board / 2, run, board, fill=D.PALE)
    pen.poly([(0, h), (run, h)], close=False)
    for a in (4.0, 20.0):
        pen.box(a, board, a + 1.5, h, cross=True)
    for a, b in ((.3, 3.8), (5.7, 19.8), (21.7, run)):
        pen.batts(a, board + .3, b, h - .3, up=False)
    lo = h + 2 * gap                                                  # the next home's half
    for a in (4.0, 20.0):
        pen.poly([(a, lo), (a + 1.5, lo), (a + 1.5, lo + stud), (a, lo + stud)], dash="dash")
    for y in (lo, lo + stud, lo + stud + board / 2, lo + h):
        pen.poly([(0, y), (run, y)], dash="dash", close=False)
    pen.say((14, lo + stud + board / 4), "The next home's half, built with that home")
    pen.say((16, h + gap), f"Gap, {wide:.0f} in on these plans. The listed wall says how wide it may be and what may cross it")
    pen.say((20.75, board + stud * .7), "2x4 studs at 16 in")
    pen.say((12, board + stud * .4), "Sound insulation")
    pen.say((17, board / 4), "Two layers of 5/8 in Type X gypsum board")
    pen.letter(y0 + 30 * k)
    y = pen((0, 0))[1] + 34 * k
    sh.view_title(x0 + 4 * k, y, n, "Wall between homes, seen from above", sh.at(LABEL))
    sh.notes(x0, y + 26 * k, x1 - x0, "Shared wall notes", [
        "This build-up is for a first price. The designer picks a fire-rated wall that has been tested and listed, and draws it from its listing.",
        "Each home stands on its own framing, so that one can fall in a fire and leave the wall of the other standing.",
        "The wall runs without a break from the foundation to the underside of the roof sheathing. The roof beside it follows the same listing, or the wall goes up past the roof.",
        "Keep pipes, ducts and vents out of it. Boxes for outlets and switches need the depth and the spacing that the listing allows.",
        "Keep sprinkler pipe out of this wall as well. The sprinkler sheets show where it runs." if drawhomefire.shown(B) else "The town or the state says whether the homes need sprinklers. None are drawn or priced."])
    return True


def garage(sh, B, cell, n):
    """The wall and the ceiling between a garage and the rooms beside and above it, cut through the wall."""
    import drawsheets as D
    if not any(r["type"] == "DG-GARAGE" for r in B.R.values()):
        return False
    k = sh.k
    x0, y0, x1, y1 = cell
    lo, hi, left, right = -15.0, 21.0, -24.0, 17.0
    pen = _Pen(sh, x0 + (2 - left) * P * k, y0 + (hi + 1) * P * k, x0 + (right - left + 7) * P * k)
    flo, board = 11.875, .625
    for a, b, top in ((-board, 0, -2 * board), (3.5, 4, -.5)):       # the wall below, 0 at the garage side of its studs
        pen.box(a, lo, b, top, fill=D.PALE)
    pen.batts(.3, lo, 3.2, -3.2)
    pen.box(0, lo, 3.5, -3)
    pen.box(0, -3, 3.5, -1.5, cross=True)
    pen.box(0, -1.5, 3.5, 0, cross=True)
    pen.box(left, -board, 0, 0, fill=D.PALE)                          # the ceilings
    pen.box(left, -2 * board, 0, -board, fill=D.PALE)
    pen.box(3.5, -.5, right, 0, fill=D.PALE)
    for a, b in ((left, 1.75), (1.75, right)):                        # joists from both sides, meeting on the wall
        pen.box(a, 0, b, flo)
        for y in (1.5, flo - 1.5):
            pen.poly([(a, y), (b, y)], close=False)
    pen.batts(left, 1.7, .9, flo - 1.7, up=False)
    pen.box(1.2, 0, 2.3, flo, fill=D.PALE, w="medium")                # blocking
    pen.box(left, flo, right, flo + .72, fill=D.PALE)
    up = flo + .72
    pen.box(0, up, 3.5, up + 1.5, cross=True)
    pen.box(0, up + 1.5, 3.5, hi)
    for a, b in ((-.5, 0), (3.5, 4)):
        pen.box(a, up, b, hi, fill=D.PALE)
    for x, y, t in ((-13, -9, "GARAGE"), (10.5, -7.5, "HALL"), (-13, up + 4, "ROOM ABOVE")):
        sh.text(*pen((x, y)), t, sh.S["note"], True, anchor="m")
    pen.say((12, flo + .36), "Subfloor, glued and nailed")
    pen.say((6, flo * .55), "Wood I-joists on the wall")
    pen.say((1.75, flo * .35), "Blocking between the joists over the wall, sealed all around")
    pen.say((-3, flo * .25), "Batts fill the joists over the garage")
    pen.say((-2, -board), "Two layers of 5/8 in Type X board under the joists, joints apart")
    pen.say((1.75, -6), "2x4 studs with batts")
    pen.say((-board / 2, -9), "One layer of 5/8 in Type X, from the slab to the ceiling")
    pen.say((3.75, -12), "Gypsum board, 1/2 in, on the house side")
    pen.letter(y0 + 60 * k)
    y = pen((0, lo))[1] + 34 * k
    sh.view_title(x0 + 4 * k, y, n, "Garage wall and ceiling, cut through the wall", sh.at(LABEL))
    sh.notes(x0, y + 26 * k, x1 - x0, "Garage notes", [
        "New Jersey asks for one hour of fire resistance between a garage and the rooms over it, and lists this board as one way to reach it. Other places may ask for less. The designer confirms it.",
        "Tape and fill the joints. Seal around every pipe, wire, duct and box with a material listed for that use.",
        "The door to the house is solid wood or steel at least 1-3/8 in thick, or 20-minute rated. It closes and latches by itself, and it never opens into a bedroom.",
        "No duct opens into the garage. Water pipes over it stay on the room side of the batts.",
        "The garage floor slopes to its door. Keep the board off the slab, and set whatever makes a flame or a spark as high as its maker and the code ask."])
    return True


def thick(sh, B, x0, y0, x1, y1, n):
    """The slab made thicker under an inside wall that carries the floor above, for the foundation sheet."""
    import drawsheets as D
    r = next((r for r in B.R.values() if r["type"] == "DG-THICK"), None)
    k = sh.k
    if not r or y1 - y0 < 210 * k:
        return False
    t = B.T["DG-THICK"]
    slab = next((-12 * q["z"][0] for q in B.R.values() if q["kind"] == "floor" and abs(q["z"][1] - B.base) < .05), 6.0)
    half, deep, L = t["w"] / 2, slab + t["d"], 12.0
    pen = _Pen(sh, x0 + (L * 6 + 18) * k, y0 + 88 * k, x0 + (2 * L * 6 + 32) * k)
    pen.p = 6 * k                                                     # 1" = 1'-0"
    pen.box(-1.75, 1.5, 1.75, 12)
    for a, b in ((-2.25, -1.75), (1.75, 2.25)):
        pen.box(a, .5, b, 12, fill=D.WHITE)
    pen.box(-1.75, 0, 1.75, 1.5, cross=True)
    pen.poly([(-L, 0), (L, 0), (L, -slab), (half + t["d"] * .5, -slab), (half, -deep), (-half, -deep), (-half - t["d"] * .5, -slab), (-L, -slab)], fill=D.PALE, w="heavy")
    for x in (-half + 3, half - 3):
        sh.circle(pen((x, -deep + 3)), 2 * k, "thin", fill=D.BLACK)
    sh.line(pen((0, 1.2)), pen((0, -min(5.5, slab))), "medium")       # an anchor bolt
    pen.poly([(-L, -slab - .3), (-half - t["d"] * .5 - .2, -slab - .3), (-half - .2, -deep - .3), (half + .2, -deep - .3), (half + t["d"] * .5 + .2, -slab - .3), (L, -slab - .3)], w="medium", dash="dash", close=False)
    pen.say((1.75, 9), "Bearing wall above")
    pen.say((1.75, .8), "Treated plate, bolted")
    pen.say((10, -slab / 2), f"Slab, {slab:.0f} in, one pour")
    pen.say((half - 3, -deep + 3), "Two bars, by the engineer")
    pen.say((half * .4, -deep - .3), "Vapor retarder below")
    pen.letter(y0 + 24 * k)
    a, b, y = pen((-half, 0))[0], pen((half, 0))[0], pen((0, -deep))[1] + 13 * k
    for p, q in (((a, y), (b, y)), ((a, y - 9 * k), (a, y + 3 * k)), ((b, y - 9 * k), (b, y + 3 * k))):
        sh.line(p, q, "thin")
    sh.text((a + b) / 2, y + 8 * k, f"{t['w']:.0f} in", sh.S["small"], anchor="m")
    u = pen((-L, 0))[0] - 6 * k
    sh.line((u, pen((0, 0))[1]), (u, pen((0, -deep))[1]), "thin")
    for v in (0, -deep):
        sh.line((u - 4 * k, pen((0, v))[1]), (u + 4 * k, pen((0, v))[1]), "thin")
    sh.text(u - 7 * k, pen((0, -deep / 2))[1], f"{deep:.0f} in", sh.S["small"], anchor="m", rot=90)
    sh.view_title(x0 + 4 * k, y + 46 * k, n, "Slab under a bearing wall", sh.at('1" = 1\'-0"'))
    return True


def has(B):
    return bool(_facts(B))


def _inch(v):
    """Inches to the nearest sixteenth, as a carpenter writes them."""
    n = round(v * 16)
    w, f = divmod(n, 16)
    if not f:
        return str(w)
    g = math.gcd(f, 16)
    return (f"{w} " if w else "") + f"{f // g}/{16 // g}"


def sheet(sh, B, S, info, l):
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 250 * k
    w = (x1 - x0 - nw) * .6
    ym = y0 + (y1 - y0) * .47
    n = 0
    for fn, cell in ((eave, (x0, y0, x0 + w, ym)), (window, (x0 + w, y0, x1 - nw, y1)), (base, (x0, ym, x0 + w, y1))):
        n += bool(fn(sh, B, cell, n + 1))
    got = sh.notes(x1 - nw + 10 * k, y0 + 6 * k, nw - 16 * k, "Detail notes", NOTES)
    ye = got[0] if isinstance(got, (tuple, list)) else got
    makeup(sh, B, x1 - nw + 10 * k, ye + 22 * k if isinstance(ye, (int, float)) else y0 + 300 * k, nw - 16 * k, y1 - 30 * k)


# ---- door and window types, drawn beside their schedules
TYPE_P = 18.0    # points for a foot: 1/4" = 1'-0"
TYPE_LABEL = '1/4" = 1\'-0"'


def _door_face(sh, x, y, w, h, t, p):
    """One door type seen from the front: x, y is its lower left corner on the floor line."""
    nm = t["name"].lower()
    W, H = w * p, h * p
    sh.rect(x, y - H, x + W, y, "medium")
    if "garage door" in nm or "overhead" in nm:                       # sections that roll up, with raised panels
        n = max(2, round(w / 2.6))
        for q in range(4):
            top = y - H * (q + 1) / 4
            sh.rect(x + 1.5, top + .5, x + W - 1.5, top + H / 4, "thin")
            for j in range(n):
                sh.rect(x + W * (j + .1) / n, top + H * .05, x + W * (j + .9) / n, top + H * .2, "thin")
        return
    if not t.get("leaf"):                                             # an opening with no door: only its trim
        sh.rect(x + 3, y - H + 3, x + W - 3, y, "thin")
        sh.text(x + W / 2, y - H / 2, "OPEN", sh.S["small"], anchor="m")
        return
    n = 2 if t.get("leaf") == 2 else 1
    if "closet" in nm and w >= 4:
        n = 4                                                         # folding pairs
    lw = W / n
    for j in range(n):
        a = x + j * lw
        sh.rect(a + 1.5, y - H + 1.5, a + lw - 1.5, y - 1, "thin")
        if t.get("glass"):
            sh.rect(a + 5, y - H + 5, a + lw - 5, y - 8, "thin")
            sh.line((a + lw * .3, y - H * .35), (a + lw * .55, y - H * .6), "thin")
        elif n == 4:
            for q in range(1, 8):                                     # slats
                sh.line((a + 4, y - H + 6 + q * (H - 12) / 8), (a + lw - 4, y - H + 6 + q * (H - 12) / 8), "thin")
        else:
            for lo, hi in ((.06, .42), (.48, .92)):                   # two panels
                sh.rect(a + lw * .16, y - H * hi, a + lw * .84, y - H * lo, "thin")
        if n <= 2:                                                    # the lever, on the meeting side
            sh.circle((a + (lw - 5 if j == 0 else 5), y - 3 * p), 1.4, "thin", fill=(0, 0, 0))


def _window_face(sh, x, y, w, h, t, p):
    nm = t["name"].lower()
    W, H = w * p, h * p
    sh.rect(x, y - H, x + W, y, "medium")
    sh.rect(x + 2, y - H + 2, x + W - 2, y - 2, "thin")
    if "hung" in nm:
        sh.line((x + 2, y - H / 2), (x + W - 2, y - H / 2), "medium")
        sh.line((x + W / 2, y - H * .42), (x + W / 2, y - H * .12), "thin")          # the lower sash lifts
        sh.path([(x + W / 2 - 3, y - H * .36), (x + W / 2, y - H * .42), (x + W / 2 + 3, y - H * .36)], "thin")
    elif "slid" in nm:
        sh.line((x + W / 2, y - H + 2), (x + W / 2, y - 2), "medium")
        sh.line((x + W * .58, y - H / 2), (x + W * .88, y - H / 2), "thin")
        sh.path([(x + W * .82, y - H / 2 - 3), (x + W * .88, y - H / 2), (x + W * .82, y - H / 2 + 3)], "thin")
    elif "casement" in nm:                                            # the point of the dashes is at the hinges
        sh.path([(x + W - 2, y - H + 2), (x + 2, y - H / 2), (x + W - 2, y - 2)], "thin", dash="dash")
    elif "awning" in nm:
        sh.path([(x + 2, y - 2), (x + W / 2, y - H + 2), (x + W - 2, y - 2)], "thin", dash="dash")
    else:
        n = max(1, round(w / 5))
        for j in range(1, n):
            sh.line((x + j * W / n, y - H + 2), (x + j * W / n, y - 2), "medium")


def types(sh, B, x0, y0, x1, y1):
    """Each kind of door and window in the model, drawn once to scale under the schedules. Returns how many were drawn."""
    import drawsheets as D
    k = sh.k
    p = TYPE_P * k
    S = sh.S
    doors, wins = {}, {}
    for i, r in B.R.items():
        if r["kind"] == "door":
            doors.setdefault((r["type"], round(r["q"]["width"], 2), round(r["q"]["height"], 2)), []).append(str(B.marks[i]))
    wins = dict(D.window_kinds(B))
    n, y = 0, y0
    for title, rows, tall in (("Door types", sorted(doors.items(), key=lambda q: D.in_order(min(q[1], key=D.in_order))), max([q[2] for q in doors] or [0])),
                              ("Window types", list(wins.items()), max([q[3] + q[4] for q in wins] or [0]))):
        if not rows or y + (tall * p + 96 * k) > y1:
            continue
        sh.text(x0, y + S["head"] * k * .5, title.upper(), S["head"], True)
        sh.text(x0 + 150 * k, y + S["head"] * k * .5, "Scale " + TYPE_LABEL + ", seen from the outside", S["small"], color=D.MID)
        y += S["head"] * k * 1.35
        sh.line((x0, y), (x1, y), "medium")
        fy = y + 22 * k + tall * p                                    # the floor line of this row
        x = x0 + 14 * k
        for key, got in rows:
            door = title[0] == "D"
            ty, w, h = (key[0], key[1], key[2]) if door else (key[1], key[2], key[3])
            sill = 0 if door else key[4]
            t = B.T[ty]
            cell = max(w * p, 92 * k) + 26 * k
            if x + cell > x1:                                         # a second row
                if fy + 60 * k + tall * p + 50 * k > y1:
                    break
                x, fy = x0 + 14 * k, fy + 62 * k + tall * p
            sh.line((x - 8 * k, fy), (x + cell - 14 * k, fy), "heavy")
            (_door_face if door else _window_face)(sh, x, fy - sill * p, w, h, t, p)
            if sill:
                sh.text(x + w * p / 2, fy - sill * p / 2, D.feet(sill) + " to the sill", S["small"] * .9, color=D.MID, anchor="m")
            head = t["name"].split(",")[0]
            got = sorted(got, key=D.in_order) if door else got
            mark = (got[0] if len(got) == 1 else f"{got[0]} and {len(got) - 1} more") if door else key[0]
            sh.text(x, fy + 13 * k, ("No. " if door else "Type ") + mark, S["small"], True)
            sh.text(x, fy + 25 * k, f"{D.feet(w)} x {D.feet(h)}", S["small"])
            for j, ln in enumerate(sh.wrap(head, cell - 16 * k, S["small"])[:2]):
                sh.text(x, fy + (37 + 11 * j) * k, ln, S["small"], color=D.MID)
            x += cell
            n += 1
        y = fy + 66 * k
    return n


# ---- stores and offices: how a new partition meets the ceiling, the floor and a door frame
def _wall_of(B):
    """The new partition type used most, as (type, board each side in inches, stud depth in inches, stud name)."""
    n = {}
    for i, r in B.R.items():
        if r["kind"] == "wall" and i not in B.ext:
            n[r["type"]] = n.get(r["type"], 0) + r["q"]["length"]
    if not n:
        return None
    t = B.T[max(n, key=n.get)]
    L = t.get("layers") or []
    stud = next((q for q in L if "stud" in q["name"].lower()), None)
    if not stud:
        return None
    j = L.index(stud)
    return t, sum(q["t"] for q in L[:j]) or .625, stud["t"], stud["name"], (L[0]["name"] if j else "Gypsum board")


def fit_has(B):
    return bool(_wall_of(B))


def _studwall(pen, D, b, d, lo, hi):
    """Board, stud space and board between two heights; x = 0 at one finished face."""
    pen.box(0, lo, b, hi, fill=D.PALE)
    pen.box(b, lo, b + d, hi)
    pen.batts(b + .3, lo, b + d - .3, hi)
    pen.box(b + d, lo, b + d + b, hi, fill=D.PALE)


def _head(sh, B, cell, n, W, clg):
    import drawsheets as D
    t, b, d, stud, board = W
    k = sh.k
    x0, y0, x1, y1 = cell
    T = 2 * b + d
    pen = _Pen(sh, x0 + 20 * P * k, y0 + (y1 - y0) * .6, x0 + (20 + T + 18) * P * k)
    _studwall(pen, D, b, d, -14, 6)
    pen.poly([(b, 4.8), (b, 6), (b + d, 6), (b + d, 4.8)], w="heavy", close=False)             # top track
    pen.poly([(b + d / 2, 6), (b + d / 2 + 9, 15)], w="medium", close=False)                    # the brace up to the structure
    pen.poly([(b + d / 2 + 1.6, 6), (b + d / 2 + 10.6, 15)], w="medium", close=False)
    for u in (8.2, 8.8):
        pen.poly([(b + d / 2 + u - 1, 15.2 + (u - 8.2)), (b + d / 2 + u + 2.4, 14.4 + (u - 8.2))], close=False)
    for s_, a in ((-1, 0), (1, T)):                                   # the ceiling each side: wall angle and tile
        pen.poly([(a, .9), (a, 0), (a + s_ * .9, 0)], w="heavy", close=False)
        pen.box(min(a + s_ * .2, a + s_ * 16), .05, max(a + s_ * .2, a + s_ * 16), .7, fill=D.PALE)
        pen.poly([(a + s_ * 11, .7), (a + s_ * 11, 15)], dash="dash", close=False)              # a hanger wire
    pen.say((b + d / 2 + 6, 12), "Stud brace to the structure above, every 4 ft")
    pen.say((b + d / 2, 5.4), "Top track; the wall stops 6 in above the ceiling")
    pen.say((T + 11, 9), "Hanger wire to the structure")
    pen.say((T + 9, .4), f"Suspended ceiling{' at ' + D.feet(clg) if clg else ''}, wall angle at the partition")
    pen.say((b + d / 2, -6), stud)
    pen.say((T - b / 2, -10), f"{board} each side, taped and finished to above the ceiling")
    pen.letter(y0 + 30 * k)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Partition at the ceiling", sh.at(LABEL))


def _foot(sh, B, cell, n, W):
    import drawsheets as D
    t, b, d, stud, board = W
    k = sh.k
    x0, y0, x1, y1 = cell
    T = 2 * b + d
    pen = _Pen(sh, x0 + 20 * P * k, y0 + (y1 - y0) * .55, x0 + (20 + T + 18) * P * k)
    pen.poly([(-16, -5), (-16, 0), (T + 16, 0), (T + 16, -5)], fill=D.PALE, w="medium", close=False)
    _studwall(pen, D, b, d, .4, 16)
    pen.poly([(b, 1.6), (b, .1), (b + d, .1), (b + d, 1.6)], w="heavy", close=False)            # bottom track
    pen.poly([(b + d / 2, 1.2), (b + d / 2, -1.6)], w="heavy", close=False)                     # its fastener
    for a, s_ in ((0, -1), (T, 1)):                                   # base each side
        pen.box(min(a, a + s_ * .2), 0, max(a, a + s_ * .2), 4)
        pen.poly([(a + s_ * .2, .5), (a + s_ * .7, 0)], w="medium", close=False)
    pen.say((T - b / 2, 12), f"{board} each side, held 1/2 in off the floor")
    pen.say((b + d / 2, 9), stud + ", 16 in on center")
    pen.say((T + .15, 3), "Wall base, 4 in, from the finish schedule")
    pen.say((b + d / 2, .8), "Bottom track fastened to the slab; sealant under it at sound walls")
    pen.say((T + 9, -2.5), "Existing concrete slab, patched and leveled for the new floor")
    pen.letter(y0 + 30 * k)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Partition at the floor", sh.at(LABEL))


def _jamb(sh, B, cell, n, W):
    """Looking down on a door frame at the end of a partition."""
    import drawsheets as D
    t, b, d, stud, board = W
    k = sh.k
    x0, y0, x1, y1 = cell
    T = 2 * b + d
    dr = next((B.T[r["type"]] for i, r in B.R.items() if r["kind"] == "door" and B.E[i].get("host") not in B.ext and B.T[r["type"]].get("leaf")), None)
    pen = _Pen(sh, x0 + 12 * P * k, y0 + (y1 - y0) * .5, x0 + 44 * P * k)
    # the wall runs to the right from x = 0; y = 0 is one finished face
    pen.box(.6, 0, 20, b, fill=D.PALE)
    pen.box(.6, b + d, 20, T, fill=D.PALE)
    pen.batts(4.2, b + .3, 20, b + d - .3, up=False)
    for a in (.6, 2.3):                                               # doubled studs at the frame
        pen.poly([(a + 1.5, b + .2), (a, b + .2), (a, b + d - .2), (a + 1.5, b + d - .2)], w="heavy", close=False)
    f = 2.0                                                           # the frame's face
    pen.poly([(.6, -.12), (-f, -.12), (-f, T * .45), (-f + .62, T * .45), (-f + .62, T * .45 + 1.9), (-f, T * .45 + 1.9), (-f, T + .12), (.6, T + .12)], w="heavy", close=False)
    pen.box(-f - 22, T * .45 - 1.75, -f + .5, T * .45)                # the door, closed against the stop
    for a in (-f - 4.5,):                                             # a hinge
        pen.box(a, T * .45 - 2.0, a + 4.5, T * .45 - 1.75, fill=(0, 0, 0))
    pen.say((12, T - b / 2), f"{board} each side, run into the frame's throat")
    pen.say((8, b + d / 2), stud)
    pen.say((1.4, b + d / 2), "Two studs at each jamb, frame anchored to them")
    pen.say((-f + .3, T * .45 + 1), "Steel door frame, 2 in face, with a stop for the door")
    pen.say((-f - 10, T * .45 - .9), (dr["name"].split(",")[0] if dr else "Door") + ", 1-3/4 in, from the door schedule")
    pen.letter(y0 + 30 * k)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Door frame in a partition, seen from above", sh.at(LABEL))


def _clear(sh, B, cell, n):
    """The clear floor a hinged door needs for a wheelchair coming straight at it, from the 2010 ADA Standards, section 404.2.4."""
    import drawsheets as D
    import math
    k = sh.k
    x0, y0, x1, y1 = cell
    p = 36 * k                                                        # 1/2" = 1'-0"
    ox, oy = x0 + (x1 - x0) * .32, y0 + (y1 - y0) * .44
    X = lambda x, y: (ox + x * p, oy - y * p)
    w = 3.0
    for a, b in ((-3.5, 0), (w, w + 4.2)):                            # the partition each side of the opening
        sh.rect(*X(a, .2), *X(b, -.2), "medium", fill=D.PALE)
    sh.line(X(0, -.2), X(0, -.2 - w), "heavy")                        # the door, open toward the bottom of the sheet
    sh.path([X(w * math.sin(math.radians(q)), -.2 - w * math.cos(math.radians(q))) for q in range(0, 91, 6)], "thin", D.MID)
    sh.path([X(0, -.2), X(w + 1.5, -.2), X(w + 1.5, -5.2), X(0, -5.2)], "medium", dash="dash", close=True)        # pull side
    sh.path([X(0, .2), X(w + 1.0, .2), X(w + 1.0, 4.2), X(0, 4.2)], "medium", dash="dash", close=True)            # push side
    c = X(w / 2 + .75, -4.3)
    sh.text(c[0], c[1], "PULL SIDE", sh.S["small"], True, anchor="m")
    sh.text(c[0], c[1] + 11 * k, "60 in deep, 18 in clear beside the latch", sh.S["small"], anchor="m")
    c = X(w / 2 + .5, 3.3)
    sh.text(c[0], c[1], "PUSH SIDE", sh.S["small"], True, anchor="m")
    sh.text(c[0], c[1] + 11 * k, "48 in deep; 12 in beside the latch", sh.S["small"], anchor="m")
    sh.text(c[0], c[1] + 22 * k, "where the door has a closer and a latch", sh.S["small"], anchor="m")
    c = X(w / 2, .55)
    sh.text(c[0], c[1], "32 in clear or more", sh.S["small"], anchor="m", box=True)
    sh.para(x0 + 4 * k, y1 - 74 * k, "Figures from the 2010 ADA Standards, section 404.2.4, for a hinged door met head on. Other approaches and the code in force here can ask for more: the designer checks each door.", (x1 - x0) * .6, sh.S["small"])
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Clear floor at a hinged door", '1/2" = 1\'-0"')


FIT_NOTES = ["These are typical details: they show how the parts go together, not their sizes. Stud gauge and spacing by the partition's height and the maker's tables.",
             "Partitions that the plans mark as rated or as sound walls run to the structure above, sealed at the top, in place of the brace drawn here.",
             "Put solid backing in the partition wherever a cabinet, bar, basin, shelf or screen hangs on it.",
             "Keep the ceiling grid free of the partitions' weight: hang it from the structure, brace it as the code for this place asks.",
             "Door frames, doors and hardware as scheduled. Leave the clear floor space the accessibility rules ask at each side of a door."]


def fit_sheet(sh, B, S, info, l):
    W = _wall_of(B)
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 250 * k
    w = (x1 - x0 - nw) / 2
    ym = y0 + (y1 - y0) * .5
    hs = [r["q"]["height"] for i, r in B.rooms(l) if r["q"].get("height")]
    _head(sh, B, (x0, y0, x0 + w, ym), 1, W, min(hs) if hs else 0)
    _foot(sh, B, (x0, ym, x0 + w, y1), 2, W)
    _jamb(sh, B, (x0 + w, y0, x1 - nw, ym), 3, W)
    _clear(sh, B, (x0 + w, ym, x1 - nw, y1), 4)
    sh.notes(x1 - nw + 10 * k, y0 + 6 * k, nw - 16 * k, "Detail notes", FIT_NOTES)


def makeup(sh, B, x, y, w, bottom):
    """A table of what each wall, floor and roof of the model is made of, from the layers of its types."""
    import drawsheets as D
    used, rows = {}, []
    for i, r in B.R.items():
        if r["kind"] in ("wall", "floor", "roof") and (B.T[r["type"]].get("layers")) and not r["type"].startswith("DG-SITE") and "landing" not in B.T[r["type"]]["name"].lower():
            used[r["type"]] = used.get(r["type"], 0) + 1
    order = {"wall": 0, "floor": 1, "roof": 2}
    for ty in sorted(used, key=lambda q: (order.get(B.T[q]["kind"], 3), B.T[q]["name"])):
        t = B.T[ty]
        rows.append([t["name"].upper(), ""])
        rows += [["   " + q["name"], _inch(q["t"]) if q["t"] >= .05 else "-"] for q in t["layers"]]
    if rows:
        return D.table(sh, x, y, w, "Walls, floors and roof", ["Layer, outside or top first", "in"], rows, [5, 1.1], bottom, sh.S["small"])[0]
    return y


# ---- a building with a flat roof: its outside wall from the footing to the roof
FLAT_NOTES = ["This section is drawn from the layers of the wall, floor and roof types in the model, at the model's heights. It shows what is there, not how it is fastened.",
              "Lintels, shelf angles, ties, flashing, weeps and movement joints in masonry are by the designer and are not drawn or counted.",
              "The roof's edge (parapet or gravel stop, coping, blocking) and its drains are shown only as far as the model holds them. The designer adds the rest, with the roof's slope.",
              "Steel, deck, slab and foundation sizes are placeholders until the engineer sets them.",
              "Fire ratings, where the code asks for them, are by the designer."]


def flat_facts(B):
    w = max((B.E[i] for i in B.own), key=lambda e: B.R[e["id"]]["q"]["length"], default=None)
    rf = next((e for e in B.m["els"] if e["kind"] == "roof"), None)
    if not w or not rf or B.T[rf["type"]].get("pitch") or rf.get("pitch") or not B.T[w["type"]].get("layers"):
        return None
    return w, rf


def flat_has(B):
    return bool(flat_facts(B))


def flat_sheet(sh, B, S, info, l):
    import drawsheets as D
    w, rf = flat_facts(B)
    k = sh.k
    x0, y0, x1, y1 = sh.area
    t, rt = B.T[w["type"]], B.T[rf["type"]]
    th = t["thick"] / 12
    base = B.base
    ft = next((r for r in B.R.values() if r["kind"] == "footing"), None)
    fd = next((r for r in B.R.values() if r["kind"] == "wall" and r["z"][1] <= base + .1), None)
    rr = B.R[rf["id"]]
    low = (ft["z"][0] if ft else (fd["z"][0] if fd else base - 1)) - base
    top = rr["z"][1] - base
    wtop = max(B.R[i]["z"][1] for i in B.ext) - base
    s, label = next(((a, b) for a, b in ((36.0, '1/2" = 1\'-0"'), (27.0, '3/8" = 1\'-0"'), (18.0, '1/4" = 1\'-0"'), (13.5, '3/16" = 1\'-0"'), (9.0, '1/8" = 1\'-0"')) if (top - low + 3) * a * k < y1 - y0 - 110 * k), (9.0, '1/8" = 1\'-0"'))
    nw = 250 * k
    pen = _Pen(sh, x0 + 190 * k + 3 * s * k, y1 - 70 * k + low * s * k, x0 + 190 * k + (3 + th + 6.5) * s * k)
    pen.p = s * k
    inn = th + 5.0                                                    # how far into the building the floors are drawn
    if ft:
        fw = B.T[ft["type"]]["w"] / 24
        pen.box(th / 2 - fw, ft["z"][0] - base, th / 2 + fw, ft["z"][1] - base, fill=D.PALE, w="heavy")
        pen.say((th / 2 + fw * .5, (ft["z"][0] + ft["z"][1]) / 2 - base), B.T[ft["type"]]["name"] + ", below frost depth")
    if fd:
        h = B.T[fd["type"]]["thick"] / 24
        pen.box(th / 2 - h, fd["z"][0] - base, th / 2 + h, fd["z"][1] - base, fill=D.PALE, w="heavy")
        pen.say((th / 2, (fd["z"][0] + fd["z"][1]) / 2 - base), B.T[fd["type"]]["name"] + ", rebar by the engineer")
    x = 0.0
    n = 0
    for q in t["layers"]:                                             # the wall, layer by layer, outside first
        d = q["t"] / 12
        solid = any(v in q["name"].lower() for v in ("brick", "block", "concrete", "stone", "panel"))
        if d > .02:
            pen.box(x, 0, x + d, wtop, fill=D.PALE if solid else D.WHITE, w="medium" if solid else "thin")
        else:
            pen.poly([(x, 0), (x, wtop)], w="medium", close=False)
        pen.say((x + d / 2, 4.6 - .55 * n), q["name"])
        n += 1
        x += d
    for r in sorted((r for r in B.R.values() if r["kind"] == "floor" and not r["type"].startswith("DG-SITE")), key=lambda r: r["z"][1]):
        z0, z1 = r["z"][0] - base, r["z"][1] - base
        if any(abs(z1 - v) < .05 for v in getattr(pen, "floors", [])):
            continue
        pen.floors = getattr(pen, "floors", []) + [z1]
        on_ground = z1 < .5
        pen.box(th, z0, inn, z1, fill=D.PALE, w="heavy")
        if on_ground:
            for j in range(14):
                sh.circle(pen((th + .3 + (j % 7) * .55, z0 - .15 - .2 * (j // 7))), 1.6 * k, "thin", D.MID)
        pen.say((inn - .8, (z0 + z1) / 2), B.T[r["type"]]["name"] + (", vapor retarder and gravel below" if on_ground else ""))
    z = rr["z"][0] - base
    for q in reversed(rt.get("layers") or [{"name": rt["name"], "t": (rr["z"][1] - rr["z"][0]) * 12}]):       # the roof, deck first
        d = q["t"] / 12
        pen.box(0, z, inn, z + d, fill=D.PALE if "insul" in q["name"].lower() else D.WHITE, w="medium")
        pen.say((inn - 1.6, z + d / 2), q["name"])
        z += d
    pen.poly([(-3, B.grade - base), (th / 2 - (B.T[fd["type"]]["thick"] / 24 if fd else th / 2), B.grade - base)], w="heavy", close=False)
    for j in range(5):
        pen.poly([(-2.8 + j * .5, B.grade - base), (-3.1 + j * .5, B.grade - base - .35)], close=False)
    pen.poly([(inn, low), (inn, top + .6)], dash="dash", close=False)
    pen.letter(y0 + 30 * k)
    lv = [(l_["elev"] - base, l_["name"]) for l_ in B.main] + [(rr["z"][0] - base, "Roof deck")] + ([(ft["z"][1] - base, "Top of footing")] if ft else [])
    for v, nm in lv:                                                  # the levels, named at the outside
        a_ = pen((-3.0, v))
        b_ = (a_[0] - 150 * k, a_[1])
        sh.line(a_, (a_[0] + 1.2 * s * k, a_[1]), "medium")
        sh.path([a_, (a_[0] - 5 * k, a_[1] - 6 * k), (a_[0] + 5 * k, a_[1] - 6 * k)], "thin", fill=(0, 0, 0), close=True)
        sh.text(b_[0], a_[1] - 14 * k, nm, S["small"], True)
        sh.text(b_[0], a_[1] - 3 * k, ("-" if v < -.02 else "") + D.feet(v, S["spaced"]), S["small"])
    sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, "Typical outside wall", label)
    got = sh.notes(x1 - nw + 10 * k, y0 + 6 * k, nw - 16 * k, "Section notes", FLAT_NOTES)
    makeup(sh, B, x1 - nw + 10 * k, got[0] + 22 * k, nw - 16 * k, y1 - 30 * k)
