"""Draws a sheet set from a building model: cover, floor plan, roof plan, elevations, building section, foundation plan,
electrical plan and schedules, as one PDF to scale. Everything is drawn from the model's own objects, so a wall moved in the
building model moves on every sheet. The page layout follows the habits drawlearn.py has measured (sheet size, title strip,
lettering, line weights, scales); the symbols, layout and wording are BidLine's own."""
import datetime as dt
import math
import re
import sys

import numpy as np

import bim
import drawmep
import bimgeom as G
import bimsheets
import drawgen
import drawroof
import drawgrade
import drawmodel
import drawdetail
import drawinside
import clinic
import drawclinic
import drawkitchen
import drawnotes
import drawexit
import drawhard
import drawstair
import drawwell
import drawcounter
import drawwhole
import drawgas
import drawhomefire
import drawsite

BLACK, MID, LIGHT, PALE, WHITE = (0, 0, 0), (.36, .36, .36), (.62, .62, .62), (.86, .86, .86), (1, 1, 1)
SIZES = {"11x17": (17, 11), "24x18": (24, 18), "36x24": (36, 24), "42x30": (42, 30), "48x36": (48, 36)}
STAMP = "NOT FOR CONSTRUCTION"
STAMP_TEXT = "Not for construction, permit or bidding until a licensed professional has reviewed, corrected and sealed these drawings."
LADDER = [(3, '3" = 1\'-0"'), (1.5, '1 1/2" = 1\'-0"'), (1, '1" = 1\'-0"'), (.75, '3/4" = 1\'-0"'), (.5, '1/2" = 1\'-0"'), (.375, '3/8" = 1\'-0"'), (.25, '1/4" = 1\'-0"'), (3 / 16, '3/16" = 1\'-0"'), (.125, '1/8" = 1\'-0"'), (3 / 32, '3/32" = 1\'-0"'), (1 / 16, '1/16" = 1\'-0"'), (1 / 32, '1/32" = 1\'-0"')]
SHEETS = [("G-001", "Cover sheet and general notes", "cover"), ("C-101", "Site plan", "site"), ("C-102", "Grading and drainage plan", "grading"), ("D-101", "Demolition plan", "demo"), ("A-101", "Floor plan", "plan"), ("A-102", "Roof plan", "roof"), ("A-201", "Exterior elevations", "elevations"), ("A-301", "Building section and wall section", "section"),
          ("A-601", "Schedules", "schedules"), ("S-101", "Foundation plan", "foundation"), ("S-102", "Floor framing plan", "framing"), ("S-103", "Roof framing plan", "roofframe"), ("E-101", "Electrical plan", "electrical"),
          ("E-601", "Panel schedule", "panel"), ("P-101", "Plumbing plan", "plumbing"), ("P-601", "Plumbing riser diagrams", "riser"),
          ("M-101", "Heating and cooling plan", "air"), ("M-601", "Heating and cooling schedules", "airsched")]
# sheets that join a set when the model has something for them: they can be left out like the others
MORE = [("G-002", "Exits and occupants", "mexits"), ("A-202", "The whole building", "whole"), ("G-002", "Notes for the engineer and the energy review", "review"), ("A-302", "Wall section", "wallsec"), ("A-401", "Kitchen, bath and cabinet walls", "inside"), ("A-401", "Stair plans and section", "stairplan"),
        ("A-402", "Sales counter or reception desk", "counter"), ("A-501", "Typical details", "typdet"), ("A-501", "Stair details", "stairs"), ("A-501", "Roof edge details", "edge"), ("A-602", "Door hardware sets", "hardware"), ("P-602", "Gas piping", "gas"), ("FP-101", "Home sprinkler plans", "homefire"), ("FP-601", "Home sprinkler diagram and schedule", "homefiresched"), ("A-403", "Exam rooms", "exam"), ("K-101", "Kitchen equipment plan and schedule", "kitchen"), ("K-102", "Kitchen hood, roof and air", "hood")]


def feet(x, spaced=False):
    """A length as drawings print it: 12'-6 1/2\", to the nearest half inch."""
    h = round(abs(x) * 24)
    f, i = divmod(h, 24)
    frac = " 1/2" if i % 2 else ""
    return f"{f}'{' - ' if spaced else '-'}{i // 2}{frac}\""


class Sheet:
    """One page with its title strip. Sizes given in points at full size; positions in points from the top left."""

    def __init__(self, doc, S, no, title):
        self.S, self.no, self.title = S, no, title
        self.W, self.H = S["w"] * 72, S["h"] * 72
        self.k = S["k"]
        self.pg = doc.new_page(width=self.W, height=self.H)
        self.sh = self.pg.new_shape()
        self.taken = []
        self.over = []                                                # drawn on the page after everything else
        m = 36 * self.k
        self.x1 = self.W - m - S["strip"] * 72
        self.area = (m + 14 * self.k, m + 14 * self.k, self.x1 - 14 * self.k, self.H - m - 14 * self.k)
        self.frame(m)

    # ------------ ink
    def line(self, a, b, w="thin", color=BLACK, dash=None):
        self.sh.draw_line(a, b)
        self._fin(w, color, dash)

    def path(self, pts, w="thin", color=BLACK, fill=None, dash=None, close=False):
        pts = [tuple(p) for p in pts]
        self.sh.draw_polyline(pts + [pts[0]] if close else pts)
        self._fin(w, color, dash, fill)

    def circle(self, c, r, w="thin", color=BLACK, fill=None, dash=None):
        self.sh.draw_circle(c, r)
        self._fin(w, color, dash, fill)

    def rect(self, x0, y0, x1, y1, w="thin", color=BLACK, fill=None):
        self.sh.draw_rect((x0, y0, x1, y1))
        self._fin(w, color, None, fill)

    def _fin(self, w, color, dash=None, fill=None):
        pen = self.S["pen"][w] if isinstance(w, str) else w * self.k
        d = {None: None, "dash": f"[{7 * self.k} {4 * self.k}] 0", "center": f"[{16 * self.k} {4 * self.k} {4 * self.k} {4 * self.k}] 0", "dot": f"[{1.5 * self.k} {3 * self.k}] 0"}[dash]
        self.sh.finish(width=pen, color=color if w else None, fill=fill, dashes=d, closePath=False, lineCap=0, lineJoin=0)

    # ------------ lettering
    def len(self, t, size, bold=False):
        import pymupdf
        return pymupdf.get_text_length(t, fontname="hebo" if bold else "helv", fontsize=size * self.k)

    def text(self, x, y, t, size=None, bold=False, color=BLACK, anchor="l", rot=0, box=False, take=True):
        """One line, y at its middle. rot=90 reads from the right side of the sheet."""
        size = size or self.S["note"]
        fs, w = size * self.k, self.len(t, size, bold)
        dx = {"l": 0, "m": -w / 2, "r": -w}[anchor]
        if rot:
            b = (x - fs * .55, y - w - dx, x + fs * .55, y - dx)
        else:
            b = (x + dx, y - fs * .55, x + dx + w, y + fs * .55)
        if box:
            q = 1.5 * self.k
            self.pg_rect(b[0] - q, b[1] - q * .4, b[2] + q, b[3] + q * .4)
        at = (x + fs * .35, y - dx) if rot else (x + dx, y + fs * .35)
        self.sh.insert_text(at, t, fontsize=fs, fontname="hebo" if bold else "helv", color=color, rotate=90 if rot else 0)
        if take:
            self.taken.append(b)
        return b

    def pg_rect(self, x0, y0, x1, y1):
        self.sh.draw_rect((x0, y0, x1, y1))
        self.sh.finish(color=None, fill=WHITE, width=0)

    def wrap(self, t, width, size=None, bold=False):
        size = size or self.S["note"]
        out, cur = [], ""
        for word in t.split():
            if cur and self.len(cur + " " + word, size, bold) > width:
                out.append(cur)
                cur = word
            else:
                cur = (cur + " " + word).strip()
        return out + ([cur] if cur else [])

    def para(self, x, y, t, width, size=None, bold=False, lead=1.32, color=BLACK):
        size = size or self.S["note"]
        for ln in self.wrap(t, width, size, bold):
            self.text(x, y + size * self.k * .5, ln, size, bold, color)
            y += size * self.k * lead
        return y

    def notes(self, x, y, width, title, items, size=None, bottom=None):
        """A numbered list under a heading. Returns where it ended and what did not fit."""
        size = size or self.S["note"]
        k = self.k
        self.text(x, y + self.S["head"] * k * .5, title.upper(), self.S["head"], True)
        y += self.S["head"] * k * 1.35
        self.line((x, y), (x + width, y), "medium")
        y += 7 * k
        for i, t in enumerate(items):
            need = len(self.wrap(t, width - 20 * k, size)) * size * k * 1.32
            if bottom and y + need > bottom:
                return y, items[i:], i
            self.text(x, y + size * k * .5, f"{i + 1}.", size)
            y = self.para(x + 20 * k, y, t, width - 20 * k, size) + 3.5 * k
        return y, [], len(items)

    def free(self, b, pad=1.0):
        return not any(b[0] - pad < q[2] and b[2] + pad > q[0] and b[1] - pad < q[3] and b[3] + pad > q[1] for q in self.taken)

    def put(self, spots, t, size, **kw):
        """The text at the first of several places where it covers nothing; the first place if none is free."""
        w, h = self.len(t, size, kw.get("bold", False)) / 2, size * self.k * .55
        for x, y in spots:
            if self.free((x - w, y - h, x + w, y + h)):
                break
        else:
            x, y = spots[0]
        return self.text(x, y, t, size, anchor="m", **kw)

    # ------------ the page
    def frame(self, m):
        S, k = self.S, self.k
        x0, x1, y1 = self.x1, self.W - m, self.H - m
        self.rect(m, m, x1, y1, "heavy")
        self.line((x0, m), (x0, y1), "heavy")
        px, w = x0 + 10 * k, x1 - x0 - 20 * k
        y = self.para(px, m + 14 * k, S["project"], w, 15, True, 1.2)
        for t in S["lines"]:
            y = self.para(px, y + 3 * k, t, w, S["note"], color=MID)
        # the review box: where the reviewer's seal goes, and what the drawings are until then
        b0 = self.H * .30
        self.rect(px, b0, px + w, b0 + 190 * k, "medium")
        yy = b0 + 12 * k
        for ln in self.wrap(STAMP, w - 16 * k, 14, True):
            self.text(px + w / 2, yy + 7 * k, ln, 14, True, anchor="m")
            yy += 18 * k
        yy = self.para(px + 8 * k, yy + 5 * k, STAMP_TEXT, w - 16 * k, S["small"])
        self.text(px + 8 * k, b0 + 181 * k, "Reviewer's seal and date", S["small"], color=MID)
        yy = b0 + 212 * k
        for t, v in (("Drawn by", "BidLine"), ("Date", S["date"]), ("Project file", S["file"]), ("Sheet size", f"{S['w']:g} x {S['h']:g} in")):
            self.text(px, yy, t, S["small"], color=MID)
            self.text(px + w, yy, v[:26], S["small"], anchor="r")
            self.line((px, yy + 8 * k), (px + w, yy + 8 * k), "thin", LIGHT)
            yy += 17 * k
        yb = y1 - 112 * k
        self.line((x0, yb), (x1, yb), "medium")
        self.para(px, yb + 11 * k, self.title, w, 13, True, 1.2)
        n = S["number"]
        while self.len(self.no, n, True) > w:
            n -= 1
        self.text(px, y1 - 12 * k - n * k * .36, self.no, n, True)
        i = S["index"].index(self.no) + 1 if self.no in S["index"] else 1
        self.text(px + w, yb - 10 * k, f"Sheet {i} of {len(S['index'])}", S["small"], anchor="r", color=MID)

    def view_title(self, x, y, n, title, scale, width=None):
        """The mark under a view: its number in a ring, the title on a rule, the scale below."""
        k = self.k
        r = 13 * k
        self.circle((x + r, y), r, "medium")
        self.text(x + r, y, str(n), 13, True, anchor="m")
        w = width or max(self.len(title, self.S["head"], True), self.len(f"Scale {scale}", self.S["note"])) + 12 * k
        self.line((x + 2 * r, y), (x + 2 * r + w, y), "medium")
        self.text(x + 2 * r + 6 * k, y - 9 * k, title, self.S["head"], True)
        self.text(x + 2 * r + 6 * k, y + 9 * k, f"Scale {scale}" if scale else "Not to scale", self.S["note"])

    def at(self, label):
        """The scale of a detail drawn at a fixed size: on sheets under 34 in wide details shrink with the lettering, and the title says so."""
        return label if self.k > .999 else f"{label}, shrunk to {self.k * 100:.0f}% on this sheet"

    def done(self):
        self.sh.commit()
        for f in self.over:
            f(self.pg)


class View:
    """Feet to page points for one drawing: X maps a point; p is points for a foot."""

    def __init__(self, sheet, s, ox, oy):
        self.p, self.ox, self.oy, self.sheet = s * 72, ox, oy, sheet

    def __call__(self, q):
        return (self.ox + q[0] * self.p, self.oy - q[1] * self.p)


def fit(w_ft, h_ft, w_pt, h_pt, most=None):
    """The largest usual scale at which a view fits."""
    for s, label in LADDER:
        if (most is None or s <= most + 1e-6) and w_ft * s * 72 <= w_pt and h_ft * s * 72 <= h_pt:
            return s, label
    s = min(w_pt / w_ft, h_pt / h_ft) / 72
    return s, ""


# ---------------------------------------------------------------- what is in the model
class Building:
    def __init__(self, m):
        import base64
        self.m = m
        self.T = bim.types_of(m)
        self.sol = bim.solve(m)
        self.site = {i: r for i, r in self.sol["els"].items() if drawsite.is_site(r)}      # the ground around it is on its own sheet
        self.yard = drawmodel.yard(self.sol, self.T)                  # ground drawn in the modeler, with its pads and paving
        self.R = {i: r for i, r in self.sol["els"].items() if i not in self.site and i not in self.yard}
        self.E = {e["id"]: e for e in m["els"]}
        self.marks = bim.marks(m)
        self.sched = bim.schedules(m, self.sol)
        self.floors = [l for l in m["levels"] if any(r["kind"] == "wall" and r["level"] == l["id"] and self.above(r, l) for r in self.R.values())]
        for r in self.R.values():
            r["tri"] = np.concatenate([np.frombuffer(base64.b64decode(p["m"]), "<f4").reshape(-1, 3, 3) for p in r.get("parts") or []] or [np.zeros((0, 3, 3), "f4")]).astype(float)
            r["seg"] = np.frombuffer(base64.b64decode(r["edges"]), "<f4").reshape(-1, 2, 3).astype(float) if r.get("edges") else np.zeros((0, 2, 3))
        # a basement: a level whose outside walls are concrete and stop below the floor over it
        hull = lambda l: [r for r in self.R.values() if r["kind"] == "wall" and r["level"] == l["id"] and self.T[r["type"]].get("ext")]
        self.below = [l for l, up in zip(self.floors, self.floors[1:]) if any("oncrete" in self.T[r["type"]]["name"] for r in hull(l)) and all(r["z"][1] < up["elev"] + .1 for r in hull(l))][:1] if self.floors and self.floors[0]["elev"] < -3 else []
        self.main = [l for l in self.floors if l not in self.below]
        self.base = min((l["elev"] for l in self.main), default=0.0)
        self.joisted = any(r["kind"] == "floor" and any("joist" in q["name"].lower() for q in self.T[r["type"]].get("layers") or []) for r in self.R.values())
        for r in self.R.values():
            if self.joisted and r["kind"] == "beam":                  # its long edges, which the model leaves out
                (ax, ay), (bx, by) = r["plan"]["a"], r["plan"]["b"]
                r["seg"] = np.concatenate([r["seg"], [[[ax, ay, z], [bx, by, z]] for z in r["z"]]])
        pts = [p for i, r in self.R.items() if r["kind"] in ("wall", "column") and r["z"][1] > self.base + 2 and not self.E.get(i, {}).get("deck") for p in r["plan"]["poly"]] or [[0, 0], [10, 10]]
        self.box = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        roofs = [p for r in self.R.values() if r["kind"] == "roof" for p in r["plan"]["poly"]]
        a = pts + roofs
        self.rbox = (min(p[0] for p in a), min(p[1] for p in a), max(p[0] for p in a), max(p[1] for p in a))
        z = [v for r in self.R.values() if r["kind"] in ("wall", "roof", "floor") and "z" in r for v in r["z"]] or [0, 10]
        self.low, self.top = min(z), max(z)
        self.grade = min([self.base - .67] + [max(r["z"][1] for r in hull(l)) - .667 for l in self.below])
        self.ext = {i for i, r in self.R.items() if r["kind"] == "wall" and self.T[r["type"]].get("ext") and r["z"][1] > self.base + 2}
        self.own = {i for i in self.ext if self.R[i]["type"] != "DG-PARTY"} or self.ext      # without the walls shared with the next home
        self.party = self.ext - self.own
        # a basement open to the back: its framed wall, and ground that falls beside the house
        ids = [l["id"] for l in self.below]
        self.open = {i for i, r in self.R.items() if r["kind"] == "wall" and r["level"] in ids and self.T[r["type"]].get("ext") and "oncrete" not in self.T[r["type"]]["name"]}
        self.falls = bool(self.open) and any(r["type"] in ("DG-SLABW", "DG-DECK") for r in self.R.values())
        self.held = self.falls and not any(r["type"] == "DG-SLABW" for r in self.R.values())      # by retaining walls
        pts = [p[0] for i in self.open for p in self.R[i]["plan"]["poly"]]
        self.gap = (min(pts), max(pts)) if pts else (0, 0)            # from side to side of that wall
        self.land = drawgrade.of_model(m, self.sol) if self.site else None
        self.lowest = self.ground(self.box[3]) if self.falls else self.grade
        deck = [p[1] for r in self.R.values() if r["type"] == "DG-DECK" for p in r["plan"]["poly"]]
        self.back = max(deck + [self.rbox[3]])                        # how far the building reaches from the street, with its deck
        self.out = [r["plan"]["poly"] for r in self.R.values() if r["kind"] in ("stair", "column", "floor") and r["plan"].get("poly") and r["z"][1] > self.base - .5 and not r["type"].startswith("DG-")]

        self.edge = {l["id"]: self.box_on(l) for l in self.floors}    # kept for sheets that draw a part of a floor

    def reach(self, ax, seen=None):
        """From where to where the building goes along x (0) or y (1), with the decks, posts and stairs that stand well outside
        its roof. seen: a test for the points of those that a view shows."""
        lo, hi = self.rbox[ax], self.back if ax else self.rbox[2]
        far = [p[ax] for q in self.out if not seen or any(seen(p) for p in q) for p in q]
        a, b = min(far, default=lo), max(far, default=hi)
        return a if a < lo - 2.6 else lo, b if b > hi + 2.6 else hi

    def ground(self, y):
        """The height of the ground beside the building, y from the street."""
        import drawbelow
        return self.base - drawbelow.ground(y, self.box[3], self.held) if self.falls else self.grade

    def beside(self, y):
        """The same, as seen from the side: behind the house the held ground slopes down past the walls."""
        return max(self.lowest, self.grade - max(0, y - self.box[3]) / 3) if self.held else self.ground(y)

    def box_on(self, l):
        """The outside of the walls standing on one level."""
        p = [p for i, r in self.R.items() if r["kind"] in ("wall", "column") and r["type"] != "DG-C-POST" and not self.E.get(i, {}).get("deck") and r["level"] == l["id"] and r["z"][1] > (l["elev"] if l in self.below else self.base) + 2 for p in r["plan"]["poly"]] if len(self.floors) > 1 else []
        return (min(q[0] for q in p), min(q[1] for q in p), max(q[0] for q in p), max(q[1] for q in p)) if p else self.box

    def above(self, r, l):
        return r["z"][1] > l["elev"] + 3 and r["z"][0] < l["elev"] + 2

    def on(self, l):
        return [(i, r) for i, r in self.R.items() if l["id"] in (r.get("on") or [r["level"]]) and r.get("plan") and not (l in self.below and r["kind"] == "wall" and r["level"] != l["id"])]      # the deep foundation of a garage beside a basement is on the foundation plan

    def rooms(self, l):
        got = [(i, r) for i, r in self.on(l) if r["kind"] == "room" and r["plan"].get("poly")]
        no = [str(self.E[i].get("number") or "") for i, _ in got]     # in the order of their numbers, where a person or BidLine gave them
        return [q for _, q in sorted(zip(no, got), key=lambda t: int(t[0]))] if all(n.isdigit() for n in no) else got


# ---------------------------------------------------------------- plans
def _sq(r, s, t):
    """A point on an opening: s along the wall from its center, t across it."""
    c, u = r["plan"]["c"], r["plan"]["u"]
    return (c[0] + u[0] * s - u[1] * t, c[1] + u[1] * s + u[0] * t)


def symbol(sh, X, e, r, t, shade=BLACK, skip=()):
    """How a placed object is drawn on a plan, by what it is."""
    k = sh.k
    name = t["name"].lower()
    p, rot = e["p"], math.radians(e.get("rot") or 0)
    w, d = e.get("w") or t["w"], e.get("d") or t["d"]
    at = lambda x, y: X((p[0] + x * math.cos(rot) - y * math.sin(rot), p[1] + x * math.sin(rot) + y * math.cos(rot)))
    box = lambda x0, y0, x1, y1, **kw: sh.path([at(x0, y0), at(x1, y0), at(x1, y1), at(x0, y1)], close=True, **{"w": "thin", "color": shade, **kw})
    ell = lambda cx, cy, a, b: sh.path([at(cx + a * math.cos(q), cy + b * math.sin(q)) for q in np.linspace(0, 2 * math.pi, 25)], "thin", shade)
    if t["id"].startswith("RS-") and drawkitchen.symbol(sh, name, w, d, box, at, shade, X.p, sys.modules[__name__], skip):
        return
    if "water closet" in name:
        box(-w / 2, d / 2 - .65, w / 2, d / 2)
        ell(0, -.25, .62, .85)
    elif "lavatory" in name:
        box(-w / 2, -d / 2, w / 2, d / 2)
        ell(0, -.05, .7, .48)
    elif "tub" in name:
        box(-w / 2, -d / 2, w / 2, d / 2)
        box(-w / 2 + .25, -d / 2 + .25, w / 2 - .25, d / 2 - .25)
    elif "shower" in name:
        box(-w / 2, -d / 2, w / 2, d / 2)
        sh.line(at(-w / 2, -d / 2), at(w / 2, d / 2), "thin", shade)
        sh.line(at(-w / 2, d / 2), at(w / 2, -d / 2), "thin", shade)
    elif name == "sink" or name.startswith("sink"):
        if w < 1.7:                                                   # one bowl, for washing hands
            box(-w / 2, -d / 2 + .3, w / 2, d / 2 - .4)
            return
        box(-w / 2, -d / 2 + .15, -.05, d / 2 - .25)
        box(.05, -d / 2 + .15, w / 2, d / 2 - .25)
    elif "range" in name:
        box(-w / 2, -d / 2, w / 2, d / 2, fill=WHITE)
        for x in (-.6, .6):
            for y in (-.5, .45):
                sh.circle(at(x, y), .3 * X.p, "thin", shade)
    elif "water heater" in name:
        sh.circle(at(0, 0), w / 2 * X.p, "thin", shade)
        sh.text(*at(0, 0), "WH", 7, anchor="m", color=shade, take=False)
    elif "floor shelving" in name or "stock shelving" in name:
        box(-w / 2, -d / 2, w / 2, d / 2, fill=WHITE)
        if d > 2:
            sh.line(at(-w / 2, 0), at(w / 2, 0), "thin", shade)
        for j in range(1, int(w / 4 + .5)):
            sh.line(at(-w / 2 + 4 * j, -d / 2), at(-w / 2 + 4 * j, d / 2), "thin", shade)
    elif "desk and chair" in name or "reception desk" in name:
        box(-w / 2, -d / 2, w / 2, d / 2, fill=WHITE)
        sh.circle(at(0, d / 2 + .75), .8 * X.p, "thin", shade)
    elif "workstations" in name:
        box(-w / 2, -d / 2, w / 2, d / 2, fill=WHITE)
        sh.line(at(-w / 2, 0), at(w / 2, 0), "medium", shade)
        for s in (-1, 1):
            sh.circle(at(0, s * (d / 2 + .8)), .8 * X.p, "thin", shade)
    elif "conference table" in name or "lunch table" in name:
        box(-w / 2, -d / 2, w / 2, d / 2, fill=WHITE)
        q = max(1, int(w / 2.6))
        for j in range(q):
            for s in (-1, 1):
                sh.circle(at(-w / 2 + w * (j + .5) / q, s * (d / 2 + .7)), .7 * X.p, "thin", shade)
    elif "waiting room chairs" in name:
        for j in range(n_ := max(1, round(w / clinic.SEAT))):
            box(-w / 2 + w / n_ * j + .08, -d / 2, -w / 2 + w / n_ * (j + 1) - .08, d / 2, fill=WHITE)
    elif "waiting chairs" in name:
        for j in range(max(1, round(w / 2.5))):
            q = w / max(1, round(w / 2.5))
            box(-w / 2 + q * j + .1, -d / 2, -w / 2 + q * (j + 1) - .1, d / 2, fill=WHITE)
    elif "grab bars" in name:
        box(-w / 2, -d / 2, w / 2, d / 2)
    elif t.get("sys") == "Conveying":                                 # an elevator: its car crossed out, on every floor it serves
        box(-w / 2, -d / 2, w / 2, d / 2)
        for s in (-1, 1):
            sh.line(at(-w / 2, -s * d / 2), at(w / 2, s * d / 2), "thin", shade)
        sh.text(*at(0, 0), "ELEV", 7, anchor="m", color=shade, take=False)
    else:
        z = r["z"][0]
        box(-w / 2, -d / 2, w / 2, d / 2, fill=WHITE if "cabinet" not in name else None)
        tag = {"refrigerator": "REF", "dishwasher": "DW", "washer": "W", "dryer": "D", "outdoor unit": "OU", "wall unit": "WU", "air handler": "AH", "gas furnace": "F", "gas meter": "GM", "load center": "LP", "drinking fountain": "DF", "hose bibb": "HB", "service sink": "SS", "checkout counter": "Checkout", "order counter": "Order here", "display table": "Table"}
        q = next((v for n, v in tag.items() if n in name and v not in skip), "")
        if q and w > 1:
            sh.text(*at(0, 0), q, 7, anchor="m", color=shade, take=False)
        elif q:
            sh.text(at(0, 0)[0] + 9 * k, at(0, 0)[1], q, 7, color=shade, take=False)


def stair_plan(sh, X, B, r, shade, way, tags, hole=None, up=None, half=False):
    """A stair on a plan: up from this floor to a break line and dashed past it, or down through the opening in this floor.
    up: the stair that climbs over this one, which hides its foot; half: draw only what is before the break line."""
    k, pl = sh.k, r["plan"]
    q = [X(p) for p in pl["poly"]]
    sh.taken.append((min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)))
    a = [list(p) for p in pl.get("arrow") or []]                      # the way up
    one = pl.get("legs") == 1 and len(a) == 2 and math.dist(*a) > 5
    if hole:
        past = lambda p: True
        if up and one and up["plan"].get("arrow"):
            (ux, uy), (vx, vy) = up["plan"]["arrow"][0], up["plan"]["arrow"][-1]
            n_ = math.dist((ux, uy), (vx, vy))
            u = ((vx - ux) / n_, (vy - uy) / n_)
            past = lambda p: (p[0] - ux) * u[0] + (p[1] - uy) * u[1] > n_ * .52 + .5
        else:
            sh.path([X(p) for p in hole], "thin", shade, close=True)
        for c, d in pl["lines"]:
            if G.inside(((c[0] + d[0]) / 2, (c[1] + d[1]) / 2), hole) and past(c):
                sh.line(X(c), X(d), "thin", shade)
        if one:
            u = [(a[1][j] - a[0][j]) / math.dist(*a) for j in (0, 1)]
            while (not G.inside([a[0][j] - u[j] * .4 for j in (0, 1)], hole) or not past([a[0][j] - u[j] * .4 for j in (0, 1)])) and math.dist(*a) > 2:
                a[0] = [a[0][j] + u[j] * .25 for j in (0, 1)]
        a = a[::-1]
    elif one:
        u = [(a[1][j] - a[0][j]) / math.dist(*a) for j in (0, 1)]
        cut = math.dist(*a) * .52
        at = lambda p: (p[0] - a[0][0]) * u[0] + (p[1] - a[0][1]) * u[1]
        for c, d in pl["lines"]:
            if at(c) <= cut or not half:
                sh.line(X(c), X(d), "thin", shade, "dash" if at(c) > cut else None)
        n, w = (-u[1], u[0]), r["q"]["width"] / 2
        P = lambda s, t: X((a[0][0] + u[0] * s + n[0] * t, a[0][1] + u[1] * s + n[1] * t))
        end = math.dist(*a) + .4
        for t in (-w, w):
            sh.line(P(-.4, t), P(cut, t), "thin", shade)
            if not half:
                sh.line(P(cut, t), P(end, t), "thin", shade, "dash")
        sh.line(P(-.4, -w), P(-.4, w), "thin", shade)
        sh.path([P(cut - .3, -w - .15), P(cut + .1, -.25), P(cut + .45, -.1), P(cut - .25, .1), P(cut + .1, .25), P(cut + .5, w + .15)], "medium", shade)
        a = [a[0], [a[0][j] + u[j] * (cut - .7) for j in (0, 1)]]
    else:
        sh.path([X(p) for p in pl["poly"]], "thin", shade, close=True)
        for c, d in pl["lines"]:
            sh.line(X(c), X(d), "thin", shade)
    a = [X(p) for p in a]
    if len(a) > 1 and math.dist(a[-2], a[-1]) > 1:
        n = math.dist(a[-2], a[-1])
        v = ((a[-1][0] - a[-2][0]) / n, (a[-1][1] - a[-2][1]) / n)
        e = a[-1]
        sh.path(a, "medium", shade)
        sh.path([e, (e[0] - v[0] * 8 * k - v[1] * 3.5 * k, e[1] - v[1] * 8 * k + v[0] * 3.5 * k), (e[0] - v[0] * 8 * k + v[1] * 3.5 * k, e[1] - v[1] * 8 * k - v[0] * 3.5 * k)], "thin", shade, fill=shade, close=True)
        if tags:
            m = ((a[0][0] + a[1][0]) / 2, (a[0][1] + a[1][1]) / 2)
            sh.text(*m, f"{way} {r['q']['risers']:.0f} R", sh.S["small"], True, anchor="m", box=True, take=False)


def shell(sh, X, B, l, walls="black", items=True, tags=True, skip=()):
    """Walls, openings, fixtures and stairs of one level."""
    k, S = sh.k, sh.S
    shade = BLACK if walls == "black" else LIGHT
    R = B.on(l)
    over = False                                                      # a stair up from here over one down: each drawn to one side of the break
    for i, r in B.R.items():                                          # a stair that arrives from the floor below, seen through its opening
        if r["kind"] == "stair" and r["level"] != l["id"] and abs(r["z"][0] + r["q"]["height"] - l["elev"]) < .6:
            c = r["plan"]["arrow"][-1] if r["plan"].get("arrow") else (0, 0)
            hole = next((h for _, f in R if f["kind"] == "floor" for h in f["plan"]["holes"] if G.inside(c, h)), None)
            if hole:
                up = next((q for _, q in R if q["kind"] == "stair" and G.inside(c, G.offset(G.ccw(q["plan"]["poly"]), -.5))), None)
                over = over or up
                stair_plan(sh, X, B, r, shade, "DN", tags, hole, up)
    for i, r in R:
        if B.below and r["kind"] == "floor" and "anding" in B.T[r["type"]]["name"]:
            sh.path([X(p) for p in r["plan"]["poly"]], "thin", shade, close=True)
    for i, r in outside(B, l):                                        # the edge of a deck, a walkway or a porch
        if r["kind"] == "floor" and r["level"] == l["id"]:
            sh.path([X(p) for p in r["plan"]["poly"]], "thin", shade, close=True)
    for i, r in R:
        if r["kind"] == "stair":
            if r["z"][0] < l["elev"] - 3 and r["z"][1] < l["elev"] + 2:      # from a deck on this floor down to the ground
                stair_plan(sh, X, B, r, shade, "DN", tags, G.offset(G.ccw([tuple(p) for p in r["plan"]["poly"]]), .05))
            else:
                stair_plan(sh, X, B, r, shade, "UP", tags and r["q"]["risers"] > 3, half=r is over)
        elif r["kind"] == "railing" and len((r.get("plan") or {}).get("path") or []) > 1:
            q = [X(p) for p in r["plan"]["path"]]                     # two lines, the width of the top rail apart
            d = max((r["plan"].get("w") or .15) * X.p, 2 * k) / 2
            for a, b in zip(q, q[1:]):
                n = math.dist(a, b) or 1
                o = ((b[1] - a[1]) / n * d, (a[0] - b[0]) / n * d)
                for s in (-1, 1):
                    sh.line((a[0] + s * o[0], a[1] + s * o[1]), (b[0] + s * o[0], b[1] + s * o[1]), "thin", shade)
        elif r["kind"] == "item" and items and r["type"] not in drawmep.HIDE and r["z"][0] < l["elev"] + 4 and B.T[r["type"]].get("sys") not in ("Lighting", "Life safety") and not (B.T[r["type"]].get("sys") == "Power" and B.T[r["type"]]["w"] < 1):
            symbol(sh, X, B.E[i], r, B.T[r["type"]], shade, skip)
            if r["z"][0] < l["elev"] + 4 and B.T[r["type"]]["w"] > 1 and "cabinet" not in B.T[r["type"]]["name"].lower():
                q = [X(p) for p in r["plan"]["poly"]]
                sh.taken.append((min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)))
    if items:
        for i, r in B.R.items():
            if r["kind"] == "item" and B.T[r["type"]].get("sys") == "Conveying" and r["z"][0] < l["elev"] - 1 and any(
                    f["kind"] == "floor" and f["level"] == l["id"] and G.inside(B.E[i]["p"], f["plan"]["poly"]) for f in B.R.values()):
                symbol(sh, X, B.E[i], r, B.T[r["type"]], shade, skip)
    for i, r in R:
        if r["kind"] == "wall" and (r["z"][0] >= l["elev"] - .6 or r["z"][1] >= l["elev"] + 6) or r["kind"] == "column":
            if over and r["z"][1] < l["elev"] + 3 and G.inside([sum(q[j] for q in r["plan"]["poly"]) / len(r["plan"]["poly"]) for j in (0, 1)], over["plan"]["poly"]):
                continue                                              # a low wall under the steps
            sh.path([X(q) for q in r["plan"]["poly"]], "medium" if walls == "black" else "thin", shade, fill=((.72, .72, .72) if B.T[r["type"]]["name"].startswith("Existing") else (.2, .2, .2)) if walls == "black" else PALE, close=True)
    for i, r in R:
        if r["kind"] not in ("door", "window"):
            continue
        pl, w, t = r["plan"], r["plan"]["w"], r["plan"]["t"]
        sh.path([X(_sq(r, x, y)) for x, y in ((-w / 2, -t / 2), (w / 2, -t / 2), (w / 2, t / 2), (-w / 2, t / 2))], 0, fill=WHITE, close=True)
        for s in (-1, 1):
            sh.line(X(_sq(r, s * w / 2, -t / 2)), X(_sq(r, s * w / 2, t / 2)), "medium", shade)
        if r["kind"] == "window":
            for y in (-t / 2, 0, t / 2):
                sh.line(X(_sq(r, -w / 2, y)), X(_sq(r, w / 2, y)), "thin", shade)
        elif pl["leaf"]:
            sy, sx = (1 if pl["flip"] & 1 == 0 else -1), (1 if pl["flip"] & 2 == 0 else -1)
            fold = "closet" in B.T[r["type"]]["name"].lower()
            if fold:                                                  # folding closet doors
                for s in (-1, 1):
                    sh.path([X(_sq(r, s * w / 2, 0)), X(_sq(r, s * w * .4, sy * w * .2)), X(_sq(r, s * w * .27, 0))], "medium", shade)
            else:
                for h, dd in ([(-w / 2 * sx, w * sx)] if pl["leaf"] == 1 else [(-w / 2, w / 2), (w / 2, -w / 2)]):
                    a = np.linspace(0, math.pi / 2, 14)
                    arc = [X(_sq(r, h + dd * math.cos(q), sy * abs(dd) * math.sin(q))) for q in a]
                    sh.path(arc, "thin", shade)
                    sh.line(X(_sq(r, h, 0)), arc[-1], "medium", shade)
            if B.T[r["type"]]["name"].startswith("Aluminum") or r["z"][0] < 0:
                pass
        else:
            for y in (-t / 2, t / 2):
                sh.line(X(_sq(r, -w / 2, y)), X(_sq(r, w / 2, y)), "thin", LIGHT, "dash")
    if not tags:
        return
    for i, r in R:                                                    # door numbers in rings, window letters in hexagons
        if r["kind"] not in ("door", "window"):
            continue
        t, w = r["plan"]["t"], r["plan"]["w"]
        out = [(0, 1), (0, -1)]
        sy = 1 if r["plan"]["flip"] & 1 == 0 else -1
        rad = 8.2 * k
        reach = t / 2 + rad / X.p + .25
        if r["kind"] == "door":
            if "loset doors" in B.T[r["type"]]["name"]:
                spots = [_sq(r, 0, sy * (reach + .35))]
            else:
                spots = [_sq(r, 0, -sy * reach), _sq(r, w * .1, sy * (reach + .4)), _sq(r, w / 2 + rad / X.p + .3, -sy * reach), _sq(r, -w / 2 - rad / X.p - .3, -sy * reach), _sq(r, 0, -sy * (reach + 1.2)), _sq(r, w * .2, sy * (reach + 1.4))]
        else:
            ctr = ((B.box[0] + B.box[2]) / 2, (B.box[1] + B.box[3]) / 2)
            a, b = _sq(r, 0, reach + .1), _sq(r, 0, -reach - .1)
            spots = [a, b] if math.dist(a, ctr) < math.dist(b, ctr) else [b, a]
        for q in spots:
            c = X(q)
            if sh.free((c[0] - rad, c[1] - rad, c[0] + rad, c[1] + rad)):
                break
        else:
            c = X(spots[0])
        if r["kind"] == "door":
            sh.circle(c, rad, "thin", fill=WHITE)
        else:
            sh.path([(c[0] + rad * 1.08 * math.cos(q), c[1] + rad * 1.08 * math.sin(q)) for q in np.arange(6) * math.pi / 3], "thin", fill=WHITE, close=True)
        sh.taken.append((c[0] - rad, c[1] - rad, c[0] + rad, c[1] + rad))
        sh.text(*c, str(B.marks[i])[:4], 8, anchor="m", take=False)


def dim(sh, X, a, b, off, text=None, side=None):
    """A dimension from a to b. off: feet out from the line a-b (to its left). Ticks at the ends."""
    k = sh.k
    LL = math.dist(a, b)
    if LL < .04:                                                      # nothing to measure: the two points are one
        return
    n = (-(b[1] - a[1]) / LL, (b[0] - a[0]) / LL)
    p, q = X((a[0] + n[0] * off, a[1] + n[1] * off)), X((b[0] + n[0] * off, b[1] + n[1] * off))
    sh.line(p, q, "thin")
    s = 1 if off >= 0 else -1
    pn = (n[0] * s, -n[1] * s)
    for e, f in ((a, p), (b, q)):
        E = X(e)
        if abs(off) * X.p > 10 * k:
            sh.line((E[0] + pn[0] * 5 * k, E[1] + pn[1] * 5 * k), (f[0] + pn[0] * 5 * k, f[1] + pn[1] * 5 * k), "thin", MID)
        sh.line((f[0] - 3.6 * k, f[1] + 3.6 * k), (f[0] + 3.6 * k, f[1] - 3.6 * k), "heavy")
    t = text or feet(LL, sh.S["spaced"])
    mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
    size = sh.S["dim"]
    long = sh.len(t, size) + 6 * k
    lift = size * k * .78
    if abs(q[0] - p[0]) >= abs(q[1] - p[1]):
        spots = [(mid[0], mid[1] - lift)]
        if abs(q[0] - p[0]) < long:
            spots = [(mid[0], mid[1] - lift - size * k * 1.15), (mid[0], mid[1] + lift + 2 * k)] + spots
        sh.put(spots, t, size, box=True)
    else:
        spots = [(mid[0] - lift, mid[1])]
        if abs(q[1] - p[1]) < long:
            spots = [(mid[0] - lift - size * k * 1.15, mid[1]), (mid[0] + lift + 2 * k, mid[1])] + spots
        w, h = size * k * .55, sh.len(t, size) / 2
        x, y = next((s for s in spots if sh.free((s[0] - w, s[1] - h, s[0] + w, s[1] + h))), spots[0])
        sh.text(x, y, t, size, anchor="m", rot=90, box=True)


def stoops(B, l):
    """How far the steps outside the front and back doors push the dimensions out, by side."""
    out = {}
    for i, r in B.R.items():
        if B.below and r["kind"] == "stair" and r["level"] == l["id"] and r["z"][0] < B.base - .5 and l is B.main[0]:
            y = [p[1] for p in r["plan"]["poly"]]
            for side, d in (("bottom", B.box[1] - min(y)), ("top", max(y) - B.box[3])):
                if d > 1:
                    out[side] = max(out.get(side, 0), d - 1.6)
    if B.falls and l in (*B.below, B.main[0]) and B.back > B.box[3] + 3:      # the deck, and its posts on the plan below
        out["top"] = max(out.get("top", 0), B.back - B.box[3] - 1.6)
    if l is B.main[0]:                                                # the outdoor unit of a house
        for r in B.R.values():
            if r["type"] == "DG-OUT":
                q = r["plan"]["poly"]
                for side, d in (("bottom", B.box[1] - min(p[1] for p in q)), ("top", max(p[1] for p in q) - B.box[3]), ("left", B.box[0] - min(p[0] for p in q)), ("right", max(p[0] for p in q) - B.box[2])):
                    if d > 1:
                        out[side] = max(out.get(side, 0), d - 1.6)
    for side, d in clear(B, l).items():
        out[side] = max(out.get(side, 0), d)
    return out


def clear(B, l):
    """The same for posts, stairs and decks drawn by a person: how far they push the dimensions of the walls they stand before."""
    b, out = B.box_on(l), {}
    for _, r in outside(B, l):
        lo, hi = ([f(p[j] for p in r["plan"]["poly"]) for j in (0, 1)] for f in (min, max))
        for side, ax, d in (("bottom", 0, b[1] - lo[1]), ("top", 0, hi[1] - b[3]), ("left", 1, b[0] - lo[0]), ("right", 1, hi[0] - b[2])):
            if 1 < d < 14 and min(hi[ax], b[ax + 2]) - max(lo[ax], b[ax]) > .3:
                out[side] = max(out.get(side, 0), d - 1.6)
    return out


def pads(B, l, pad):
    """The room to leave round a plan (left, below, right, above), with the decks, posts and stairs that stand outside the walls."""
    far = [p for _, r in outside(B, l) for p in r["plan"]["poly"]]
    if not far:
        return pad
    b = B.box
    past = [b[0] - min(p[0] for p in far), b[1] - min(p[1] for p in far), max(p[0] for p in far) - b[2], max(p[1] for p in far) - b[3]]
    return tuple(max(a, v + 1.5) for a, v in zip(pad, past))


def outside(B, l):
    """What a person drew outside the walls that a plan shows: posts, stairs and the floors of decks."""
    b = B.edge.get(l["id"]) or B.box_on(l)
    return [(i, r) for i, r in B.on(l) if r["kind"] in ("column", "stair", "floor") and r["plan"].get("poly") and not r["type"].startswith("DG-") and any(p[0] < b[0] - 1 or p[0] > b[2] + 1 or p[1] < b[1] - 1 or p[1] > b[3] + 1 for p in r["plan"]["poly"])]


def outside_dims(sh, X, B, l, tiers=(2.6, 4.6, 6.6), skip=()):
    """Three strings on each side of the building: openings, walls, and the whole length."""
    x0, y0, x1, y1 = B.box_on(l)
    R = B.on(l)
    solid = {i for i, r in R if i in B.ext or l in B.below and r["kind"] == "wall" and B.T[r["type"]].get("ext")}
    past = stoops(B, l)
    ext = [(B.E[i], B.T[r["type"]]["thick"] / 24) for i, r in R if i in B.ext and not B.E[i].get("bulge") and r["level"] == l["id"]]

    def outer(r, ax, out):
        """Is this opening in an outside wall that nothing stands in front of, seen from one side?"""
        e, c = B.E.get(B.E[next(i for i, q in R if q is r)]["host"]), r["plan"]["c"]
        if not e or e["id"] not in B.ext:
            return False
        return not any(q is not e and abs(q["a"][1 - ax] - q["b"][1 - ax]) < .05 and (q["a"][1 - ax] - c[1 - ax]) * out > .5 and min(q["a"][ax], q["b"][ax]) < c[ax] < max(q["a"][ax], q["b"][ax]) for q, _ in ext)
    used = {}
    for side in ("bottom", "top", "left", "right"):
        if side in skip:                                              # dimensioned by hand
            continue
        hz = side in ("bottom", "top")
        edge = {"bottom": y0, "top": y1, "left": x0, "right": x1}[side]
        lo, hi = (x0, x1) if hz else (y0, y1)
        ax = 0 if hz else 1
        op = sorted({round(r["plan"]["c"][ax], 3) for i, r in R if r["kind"] in ("door", "window") and abs(r["plan"]["u"][ax]) > .9 and (abs(r["plan"]["c"][1 - ax] - edge) < 1.2 or len(B.floors) > 1 and outer(r, ax, -1 if side in ("bottom", "left") else 1))})
        wl = set()
        for i, r in R:
            if r["kind"] == "wall" and i not in solid and not B.E[i].get("bulge") and r["z"][0] >= l["elev"] - .6:
                e = B.E[i]
                if abs(e["a"][ax] - e["b"][ax]) < .02 and min(abs(e["a"][1 - ax] - edge), abs(e["b"][1 - ax] - edge)) < 1.2:
                    wl.add(round(e["a"][ax], 3))
        if len(B.floors) > 1:                                         # where the outline steps in: the outside faces of those walls
            for e, h in ext:
                v = e["a"][ax]
                out = -1 if side in ("bottom", "left") else 1
                near = (max if out > 0 else min)(e["a"][1 - ax], e["b"][1 - ax])
                shut = any(abs(q["a"][1 - ax] - q["b"][1 - ax]) < .05 and (q["a"][1 - ax] - near) * out > .5 and min(q["a"][ax], q["b"][ax]) < v < max(q["a"][ax], q["b"][ax]) for q, _ in ext)
                if abs(e["b"][ax] - v) < .02 and lo + 1.5 < v < hi - 1.5 and not shut:
                    j = min((f["a"][ax] for f, _ in ext if abs(f["b"][ax] - f["a"][ax]) < .02 and abs(f["a"][ax] - v) > 1.5), key=lambda q: abs(q - v), default=v)
                    y = (e["a"][1 - ax] + e["b"][1 - ax]) / 2          # the outside is the side with no room on it
                    back = any(G.inside((v - h - .5, y) if ax == 0 else (y, v - h - .5), s["poly"]) for s in B.sol["spaces"] if s["level"] == l["id"])
                    fwd = any(G.inside((v + h + .5, y) if ax == 0 else (y, v + h + .5), s["poly"]) for s in B.sol["spaces"] if s["level"] == l["id"])
                    if back != fwd:
                        wl.add(round(v + (h if back else -h), 3))
                    elif back and ax == 0:
                        wl.add(round(v - h if j < v else v + h, 3))
        rows = []
        if op:
            rows.append([lo] + op + [hi])
        if wl:
            rows.append([lo] + sorted(wl) + [hi])
        rows.append([lo, hi])
        for q, pts in reversed(list(enumerate(rows))):                # the outer strings first: the inner ones' figures cover their feet
            d = tiers[q] + past.get(side, 0)
            pts = [v for j, v in enumerate(pts) if j == 0 or v - pts[j - 1] > .3]
            for a, b in zip(pts, pts[1:]):
                if side == "bottom":
                    dim(sh, X, (a, y0), (b, y0), -d)
                elif side == "top":
                    dim(sh, X, (a, y1), (b, y1), d)
                elif side == "left":
                    dim(sh, X, (x0, a), (x0, b), d)
                else:
                    dim(sh, X, (x1, a), (x1, b), -d)
        used[side] = tiers[len(rows) - 1] + past.get(side, 0)
    return used


def inside_dims(sh, X, B, l):
    """The clear size of each main room, wall face to wall face, on two short strings inside it."""
    for i, r in B.rooms(l):
        poly = r["plan"]["poly"]
        if r["q"]["area"] < 24 or B.E[i]["name"].startswith(("Closet", "Laundry")):
            continue
        xs, ys = sorted({round(p[0], 3) for p in poly}), sorted({round(p[1], 3) for p in poly})
        w, d = xs[-1] - xs[0], ys[-1] - ys[0]
        obst = [q["plan"]["poly"] for j, q in B.on(l) if q["kind"] == "item" and q["z"][0] < l["elev"] + 4 and B.T[q["type"]]["w"] > 1]
        swing = []
        for j, q in B.on(l):
            if q["kind"] == "door" and q["plan"]["leaf"]:
                sy = 1 if q["plan"]["flip"] & 1 == 0 else -1
                hw = q["plan"]["w"] / 2
                swing.append([_sq(q, -hw, 0), _sq(q, hw, 0), _sq(q, hw, sy * 2 * hw), _sq(q, -hw, sy * 2 * hw)])
        taken = [(min(p[0] for p in o), min(p[1] for p in o), max(p[0] for p in o), max(p[1] for p in o)) for o in obst + swing]

        def span(v, ax):
            """The clear run of the room at a height or station, between wall faces."""
            hit = sorted(a[ax] for a, b in zip(poly, poly[1:] + poly[:1]) if abs(a[ax] - b[ax]) < 1e-3 and min(a[1 - ax], b[1 - ax]) < v < max(a[1 - ax], b[1 - ax]))
            best = max(zip(hit[::2], hit[1::2]), key=lambda s: s[1] - s[0], default=None)
            return best

        def blocked(v, s, ax):
            n = 0
            for t in taken:
                a0, a1, b0, b1 = (t[0], t[2], t[1], t[3]) if ax == 0 else (t[1], t[3], t[0], t[2])
                n += b0 - .3 < v < b1 + .3 and a0 < s[1] and a1 > s[0]
            q = [X((s[0], v)), X((s[1], v))] if ax == 0 else [X((v, s[0])), X((v, s[1]))]
            pad = sh.S["dim"] * sh.k * 1.4
            bb = (min(q[0][0], q[1][0]), min(q[0][1], q[1][1]) - pad, max(q[0][0], q[1][0]), max(q[0][1], q[1][1]) + 3) if ax == 0 else (min(q[0][0], q[1][0]) - pad, min(q[0][1], q[1][1]), max(q[0][0], q[1][0]) + 3, max(q[0][1], q[1][1]))
            return n + 3 * (not sh.free(bb))
        for ax, size, lo, dd in ((0, w, ys[0], d), (1, d, xs[0], w)):
            if size < 4.5:
                continue
            best = None
            for f in (.24, .3, .18, .76, .7, .82, .36, .64, .12, .88):
                v = lo + dd * f
                s = span(v, ax)
                if s and s[1] - s[0] > .82 * size:
                    c = blocked(v, s, ax)
                    if best is None or c < best[0]:
                        best = (c, v, s)
                    if not c:
                        break
            if best and best[0] < 1:
                _, v, s = best
                if ax == 0:
                    dim(sh, X, (s[0], v), (s[1], v), 1e-6)
                else:
                    dim(sh, X, (v, s[0]), (v, s[1]), 1e-6)


def room_names(sh, X, B, l, area=True, clg=True, color=BLACK):
    for i, r in B.rooms(l):
        e = B.E[i]
        poly = r["plan"]["poly"]
        c = e["p"]
        A = r["q"]["area"]
        if A < 1 or A < 8 and e.get("name") == "Basement stair":      # all stair opening: the stair's own arrow says what it is
            continue
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        wide = (max(xs) - min(xs)) * X.p
        small = A < 45
        size = sh.S["note"] if small else sh.S["head"] * .92
        name = (e.get("name") or "Room").upper()
        lines = [name] if sh.len(name, size, True) < wide * .92 else name.split(" ", 1)
        size = min(size, max(6.0, size * wide * .92 / max(sh.len(t, size, True) for t in lines)))
        rows = [(t, size, True) for t in lines]
        rows += [(f"{A:,.0f} SF" + (f"   CLG {feet(r['q']['height'], sh.S['spaced'])}" if clg and A > 80 else ""), sh.S["note"] * (.82 if small else .95), False)] if area and not name.startswith("CLOSET") else []
        best = None
        if len(B.floors) > 1 and re.search("hall", name, re.I) and (len(rows) > 1 or B.below):      # beside a stair there is no width to spare
            rows = [(t, size, True) for t in name.split(" ")] + ([(f"{A:,.0f} SF", *rows[-1][1:])] if area else [])
        h = sum(s * 1.25 for _, s, _ in rows) * sh.k
        w = max(sh.len(t, s, b) for t, s, b in rows)
        big = [s * v for v in np.arange(4.8, 24, 1.2) for s in (1, -1)] if A > 400 else []
        spots = [(dx, dy) for dy in (0, 1.2, -1.2, 2.4, -2.4, 3.6, -3.6, *big) for dx in (0, 1.5, -1.5, 3, -3, *(q * 1.25 for q in big[:16]))]
        for less in (1,) if area else (1, .8):                        # smaller letters where the full size covers something
            if less < 1 and (best is None or best[0]):
                rows = [(t, s * less, b) for t, s, b in rows]
                h, w = h * less, w * less
            elif less < 1:
                break
            for dx, dy in spots:
                if not all(G.inside((c[0] + dx + sx * (w + 6 * sh.k) / X.p / 2, c[1] + dy + sy_ * h / X.p / 2), poly) for sx in (-1, 1) for sy_ in (-1, 1)):
                    continue
                q = X((c[0] + dx, c[1] + dy))
                hit = sum(1 for t in sh.taken if q[0] - w / 2 < t[2] and q[0] + w / 2 > t[0] and q[1] - h / 2 < t[3] and q[1] + h / 2 > t[1])
                if best is None or hit < best[0]:
                    best = (hit, q)
        q = best[1] if best else X(c)
        y = q[1] - h / 2
        for t, s, b in rows:
            sh.text(q[0], y + s * sh.k * .6, t, s, b, anchor="m", color=color, box=True)
            y += s * sh.k * 1.25


def north(sh, x, y):
    k = sh.k
    sh.circle((x, y), 15 * k, "thin")
    sh.path([(x, y - 21 * k), (x - 7 * k, y + 9 * k), (x, y + 3 * k), (x + 7 * k, y + 9 * k)], "thin", fill=BLACK, close=True)
    sh.text(x, y - 28 * k, "N", 10, True, anchor="m")
    sh.text(x, y + 23 * k, "assumed", sh.S["small"], anchor="m", color=MID)


def bar(sh, x, y, p):
    n = next((v for v in (4, 8, 16, 32, 64) if v * p > 80 * sh.k), 128)
    for i in range(4):
        sh.rect(x + i * n * p / 4, y - 3 * sh.k, x + (i + 1) * n * p / 4, y + 3 * sh.k, "thin", fill=BLACK if i % 2 == 0 else WHITE)
    for i in (0, 2, 4):
        sh.text(x + i * n * p / 4, y + 11 * sh.k, f"{n * i // 4}'", sh.S["small"], anchor="m")


def by_hand(B, notes):
    """The sides of the building that already carry a dimension placed by hand."""
    out = set()
    for a in notes:
        if a["kind"] == "dim":
            u, q = a["u"], a["rows"][0]["a"]
            if abs(u[0]) > .99 and not B.box[1] <= q[1] <= B.box[3]:
                out.add("bottom" if q[1] < B.box[1] else "top")
            if abs(u[1]) > .99 and not B.box[0] <= q[0] <= B.box[2]:
                out.add("left" if q[0] < B.box[0] else "right")
    return out


def marks_by_hand(sh, X, notes):
    """Dimensions and notes placed by hand in the building model window, drawn over the plan."""
    if notes:
        sh.over.append(lambda pg: bimsheets._marks(pg, notes, X, X.p, sh.k))


# ---------------------------------------------------------------- looking at the building from outside, and cut through
class Look:
    """The building seen straight on. axis: the way the eye points: '+y' from the street, '-y' from behind, '+x' from the
    left, '-x' from the right. Lines hidden behind something nearer are left out by a depth picture."""
    RES = .05

    def __init__(self, B, axis, cut=None, keep=None):
        s, a = (1 if axis[0] == "+" else -1), axis[1]
        # across the page, up, away from the eye
        self.f = (lambda P: np.stack([P[..., 0] * s, P[..., 2], P[..., 1] * s], -1)) if a == "y" else (lambda P: np.stack([-P[..., 1] * s, P[..., 2], P[..., 0] * s], -1))
        self.B, self.cut = B, cut
        self.ids, tris = [], []
        for i, r in B.R.items():
            if not len(r["tri"]) or (keep and not keep(i, r)):
                continue
            t = self.f(r["tri"])
            if cut is not None:
                t = t[(t[..., 2] > cut + 1e-4).all(axis=1)]
            if len(t):
                tris.append(t)
                self.ids += [i] * len(t)
        T = np.concatenate(tris) if tris else np.zeros((0, 3, 3))
        self.lo = T[..., :2].min(axis=(0, 1)) - .5 if len(T) else np.zeros(2)
        hi = T[..., :2].max(axis=(0, 1)) + .5 if len(T) else np.ones(2)
        self.shape = tuple(int(v) for v in np.ceil((hi - self.lo) / self.RES))[::-1]
        self.z = np.full(self.shape, np.inf)
        self.who = np.full(self.shape, -1, int)
        self.name = sorted(set(self.ids))
        num = {n: j for j, n in enumerate(self.name)}
        for t, i in zip(T, self.ids):
            self._fill(t, num[i])

    def _fill(self, t, n):
        q = (t[:, :2] - self.lo) / self.RES
        a = (q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[2, 0] - q[0, 0]) * (q[1, 1] - q[0, 1])
        if abs(a) < 1e-6:
            return
        x0, y0 = np.maximum(np.floor(q.min(0)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(q.max(0)).astype(int) + 1, self.shape[::-1])
        X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
        w1 = ((X - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[2, 0] - q[0, 0]) * (Y - q[0, 1])) / a
        w2 = ((q[1, 0] - q[0, 0]) * (Y - q[0, 1]) - (X - q[0, 0]) * (q[1, 1] - q[0, 1])) / a
        inn = (w1 >= -1e-6) & (w2 >= -1e-6) & (w1 + w2 <= 1 + 1e-6)
        d = t[0, 2] + w1 * (t[1, 2] - t[0, 2]) + w2 * (t[2, 2] - t[0, 2])
        zz, ww = self.z[y0:y1, x0:x1], self.who[y0:y1, x0:x1]
        put = inn & (d < zz - 1e-6)
        zz[put] = d[put]
        ww[put] = n

    def runs(self, a, b, own=None, tol=.12):
        """The visible parts of a line from a to b (across, up, away)."""
        L = math.dist(a[:2], b[:2])
        if L < .02:
            return []
        n = max(2, int(L / .06))
        t = (np.arange(n) + .5) / n
        P = np.asarray(a)[None] + (np.asarray(b) - np.asarray(a))[None] * t[:, None]
        ij = ((P[:, :2] - self.lo) / self.RES).astype(int)
        vis = np.zeros(n, bool)
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            x, y = np.clip(ij[:, 0] + dx, 0, self.shape[1] - 1), np.clip(ij[:, 1] + dy, 0, self.shape[0] - 1)
            vis |= P[:, 2] <= self.z[y, x] + tol
        out, s = [], None
        for j in range(n + 1):
            v = j < n and vis[j]
            if v and s is None:
                s = j
            elif not v and s is not None:
                if j - s > 1:
                    out.append((a[:2] + (np.asarray(b) - a)[:2] * s / n, a[:2] + (np.asarray(b) - a)[:2] * j / n))
                s = None
        return out

    def edges(self):
        """[(object id, visible line)]"""
        out = []
        for i in self.name:
            for a, b in self.f(self.B.R[i]["seg"]):
                if self.cut is not None and min(a[2], b[2]) < self.cut:
                    continue
                out += [(i, r) for r in self.runs(a, b)]
        return out

    def stripes(self, ids, step, z0=0.0):
        """Level lines across the visible face of some objects, for siding, brick and shingles."""
        nums = [self.name.index(i) for i in ids if i in self.name]
        on = np.isin(self.who, nums)
        out = []
        for n in range(int((self.lo[1] - z0) // step), int((self.lo[1] + self.shape[0] * self.RES - z0) // step) + 1):
            y = z0 + n * step
            j = int((y - self.lo[1]) / self.RES)
            if not 0 <= j < self.shape[0]:
                continue
            row = np.concatenate([[False], on[j], [False]]).astype(int)
            d = np.diff(row)
            for a, b in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]):
                if (b - a) * self.RES > .25:
                    out.append(((self.lo[0] + a * self.RES, y), (self.lo[0] + b * self.RES, y)))
        return out


def flag(sh, x, y, name, z, left=False):
    """A height mark: a level line with its name and height."""
    k = sh.k
    d = -1 if left else 1
    sh.line((x, y), (x + d * 78 * k, y), "thin", BLACK, "center")
    sh.path([(x + d * 78 * k, y), (x + d * 84 * k, y - 5 * k), (x + d * 90 * k, y), (x + d * 84 * k, y + 5 * k)], "thin", fill=BLACK, close=True)
    sh.text(x + d * 74 * k, y - 7 * k, name, sh.S["small"], anchor="r" if not left else "l")
    sh.text(x + d * 74 * k, y + 7 * k, ("-" if z < -.01 else "") + feet(z, sh.S["spaced"]), sh.S["small"], anchor="r" if not left else "l")


def heights(B):
    out = [(B.top, "Top of roof")] if any(r["kind"] == "roof" for r in B.R.values()) else []
    for l in B.m["levels"]:
        nm = {"Floor": "Finished floor", "Plate": "Top of wall plate"}.get(l["name"], l["name"])
        out.append((l["elev"], nm))
    return sorted(out)


def _surface(a, b, g):
    """A line with the part of it that is under the ground left off."""
    a, b = tuple(a), tuple(b)
    if min(a[1], b[1]) >= g or max(a[1], b[1]) <= g:
        return a, b
    m = (a[0] + (b[0] - a[0]) * (g - a[1]) / (b[1] - a[1]), g)
    return (m, b) if a[1] < g else (a, m)


def _above(a, b, g):
    """The parts of a line over ground that slopes: g gives the height of the ground at a place across the view."""
    a, b = tuple(a), tuple(b)
    n = max(1, int(abs(b[0] - a[0]) / .5))
    P = [(a[0] + (b[0] - a[0]) * j / n, a[1] + (b[1] - a[1]) * j / n) for j in range(n + 1)]
    out = []
    for p, q in zip(P, P[1:]):
        u, v = p[1] - g(p[0]), q[1] - g(q[0])
        if u <= 0 and v <= 0:
            continue
        m = (p[0] + (q[0] - p[0]) * u / (u - v), p[1] + (q[1] - p[1]) * u / (u - v)) if u * v < 0 else None
        p, q = (m if u < 0 and m else p), (m if v < 0 and m else q)
        if out and math.dist(out[-1][1], p) < 1e-6:
            out[-1] = (out[-1][0], q)
        else:
            out.append((p, q))
    return out


def _wings(sh, B, X, lo, hi):
    """The two retaining walls and the ground behind them, seen from the back."""
    W = [r for r in B.site.values() if r["type"] == drawgrade.TAG + "WALL"]
    if not W:
        return
    mid = sum(p[0] for r in W for p in r["plan"]["poly"]) / sum(len(r["plan"]["poly"]) for r in W)
    for side in (-1, 1):
        R = [r for r in W if (r["plan"]["poly"][0][0] - mid) * side > 0]
        if not R:
            continue
        x = [-p[0] for r in R for p in r["plan"]["poly"]]
        a, b, top = min(x), max(x), max(r["z"][1] for r in R)
        u, v = (lo, a) if side > 0 else (b, hi)
        sh.path([X(p) for p in ((u, B.lowest), (v, B.lowest), (v, top - .3), (u, top - .3))], "thin", WHITE, fill=WHITE, close=True)      # the bank hides what is under it
        for r in sorted(R, key=lambda r: -r["z"][1]):
            sh.path([X(p) for p in ((a, B.lowest), (b, B.lowest), (b, r["z"][1]), (a, r["z"][1]))], "medium", fill=(.86, .85, .82), close=True)
        g = top - .3
        out = lo if side > 0 else hi                                  # seen from the back, right and left change places
        sh.line(X((a if side > 0 else b, g)), X((out, g)), "heavy")
        sh.text(*X(((a + b) / 2, B.lowest - .9)), "Retaining wall", sh.S["small"], anchor="m", box=True)


def elevation(sh, B, axis, title, n, box, scale, plain=False):
    """One outside view in a page box (x0, y0, x1, y1), its title below it. plain: without heights, names and title."""
    s, label = scale
    k = sh.k
    tucked = {i for i, r in B.R.items() if r["kind"] == "floor" and (r["z"][0] > B.base + 1 or B.below and "oncrete" not in B.T[r["type"]]["name"]) and all(B.box[0] + .02 < p[0] < B.box[2] - .02 and B.box[1] + .02 < p[1] < B.box[3] - .02 for p in r["plan"]["poly"])}      # behind the facing
    skin = B.ext | (B.open if axis != "+y" else set())
    low = B.grade if axis == "+y" else B.lowest                       # the ground at the street hides what is lower behind it
    guards = {i for i, r in B.R.items() if r["kind"] == "railing" and B.E[i].get("deck") and len(r["tri"])}      # of a deck and its stair drawn by a person
    V = Look(B, axis, keep=lambda i, r: i not in tucked and (r["kind"] in ("roof", "column", "stair", "floor", *(("railing",) if B.falls else ())) and not (r["kind"] == "railing" and B.box[1] < r["plan"]["path"][1][1] < B.box[3]) or i in guards or i in skin or r["kind"] in ("door", "window") and B.E[i]["host"] in skin or B.below and r["kind"] == "wall" and "oncrete" in B.T[r["type"]]["name"]) and r["z"][1] > (low if B.below else B.base - .1))
    way = 1 if axis[0] == "+" else -1
    near = {i: (B.R[i]["tri"][..., 1].min() if way > 0 else B.R[i]["tri"][..., 1].max()) for i in V.name}
    land = lambda i: (lambda u: B.beside(-u * way)) if axis[1] == "x" else (lambda u, g=B.ground(near[i]) if B.falls and way < 0 else B.grade: g if not B.held or way > 0 or B.gap[0] < -u < B.gap[1] else B.grade)      # the ground in front of an object
    lo, hi = V.lo[0] + .5, V.lo[0] + V.shape[1] * V.RES - .5
    deep = min([B.grade] + [r["z"][0] for r in B.R.values() if r["kind"] == "footing"])
    X = View(sh, s, (box[0] + box[2]) / 2 - (lo + hi) / 2 * s * 72 - 30 * k, box[3] - 34 * k - max(0, (box[3] - box[1] - 40 * k - (B.top - deep) * s * 72) / 2) + deep * s * 72)
    walls = [i for i in V.name if B.R[i]["kind"] == "wall" and i in skin]
    lap = [i for i in walls if i not in B.party and "brick" not in B.T[B.R[i]["type"]]["name"].lower()]
    for ids, st in ((lap, 7 / 12), ([i for i in walls if i not in lap and i not in B.party], 8 / 12)):
        for a, b in V.stripes(ids, st, B.base) if ids else []:
            for a, b in _above(a, b, (lambda u: B.beside(-u * way)) if axis[1] == "x" else lambda u: low) if B.falls else [(a, b)]:
                sh.line(X(a), X(b), 0.18, LIGHT)
    for a, b in V.stripes([i for i in V.name if B.R[i]["kind"] == "roof"], .5, B.top):
        sh.line(X(a), X(b), 0.18, LIGHT)
    joints = [l["elev"] for l in B.main[0 if B.open else 1:]]                        # the facing runs past the floors between stories
    for i, (a, b) in V.edges():
        if max(a[1], b[1]) < low or B.R[i]["kind"] == "wall" and abs(a[1] - b[1]) < .02 and any(abs(a[1] - z) < .02 for z in joints):
            continue
        kd = B.R[i]["kind"]
        for a, b in _above(a, b, land(i)) if B.falls else [_surface(a, b, B.grade)]:
            sh.line(X(a), X(b), "medium" if kd in ("roof", "wall") else "thin", BLACK)
    for i in V.name:                                                  # glass marks and panel lines
        r = B.R[i]
        if r["kind"] not in ("door", "window"):
            continue
        P = V.f(np.array([[*r["plan"]["c"], r["z"][0]]]))[0]
        j = (int((P[1] + (r["z"][1] - r["z"][0]) / 2 - V.lo[1]) / V.RES), int((P[0] - V.lo[0]) / V.RES))
        face = abs(V.f(np.array([[*r["plan"]["u"], 0.0]]))[0][0]) > .9
        if not face or not (0 <= j[0] < V.shape[0] and 0 <= j[1] < V.shape[1]) or V.who[j] != V.name.index(i):
            continue
        w, z0, z1 = r["plan"]["w"], *r["z"]
        nm = B.T[r["type"]]["name"]
        if nm.startswith("Garage"):
            for q in range(1, 4):
                sh.line(X((P[0] - w / 2 + .1, z0 + (z1 - z0) * q / 4)), X((P[0] + w / 2 - .1, z0 + (z1 - z0) * q / 4)), "thin", MID)
        elif r["kind"] == "window":
            if "hung" in nm:
                sh.line(X((P[0] - w / 2 + .1, (z0 + z1) / 2)), X((P[0] + w / 2 - .1, (z0 + z1) / 2)), "thin")
            elif "Slid" in nm:
                sh.line(X((P[0], z0 + .1)), X((P[0], z1 - .1)), "thin")
            sh.text(*X((P[0], z1 + .75)), str(B.marks[i]), sh.S["small"], anchor="m", box=True)
        elif "entry" in nm.lower():
            for q0, q1 in ((.1, .45), (.55, .92)):
                sh.path([X((P[0] + a * w, z0 + b * (z1 - z0))) for a, b in ((-.33, q0), (.33, q0), (.33, q1), (-.33, q1))], "thin", MID, close=True)
    if B.falls and axis[1] == "x":
        sh.path([X((lo - 2.5 + (hi - lo + 5) * j / 40, B.beside(-way * (lo - 2.5 + (hi - lo + 5) * j / 40)))) for j in range(41)], "heavy")
    else:
        g = B.lowest if way < 0 else B.grade
        sh.line(X((lo - 2.5, g)), X((hi + 2.5, g)), "heavy")
        if B.held and way < 0:                                        # the walls beside the low ground, and the ground they hold
            _wings(sh, B, X, lo - 2.5, hi + 2.5)
        elif B.falls and way < 0:                                     # the higher ground behind, at the back of the garage
            bx = B.box_on(B.below[0])
            for x0, x1 in ((B.box[0], bx[0]), (bx[2], B.box[2])):
                y = [B.R[i]["plan"]["poly"] for i in B.ext if any(x0 + .5 < p[0] < x1 - .5 for p in B.R[i]["plan"]["poly"]) or min(p[0] for p in B.R[i]["plan"]["poly"]) < x0 + .5 and max(p[0] for p in B.R[i]["plan"]["poly"]) > x1 - .5]
                if x1 - x0 > 3 and y:
                    g = B.ground(max(p[1] for P in y for p in P))
                    sh.line(X((-x1, g)), X((-x0, g)), "medium")
    ftg = [r for r in B.R.values() if r["kind"] == "footing"]
    if ftg:                                                           # the foundation below grade, dashed
        for d in sorted({round(r["z"][0], 2) for r in ftg}):          # the basement's, and the shallower ones beside it
            u = V.f(np.array([[p[0], p[1], 0] for r in ftg if abs(r["z"][0] - d) < .02 for p in r["plan"]["poly"]]))[:, 0]
            a, b = u.min(), u.max()
            g = (lambda u: B.beside(-u * way)) if axis[1] == "x" else lambda u: B.lowest if way < 0 else B.grade
            if d < max(g(a), g(b)):
                sh.path([X((a, max(d, g(a)))), X((a, d)), X((b, d)), X((b, max(d, g(b))))], "thin", MID, dash="dash")
    if plain:
        return X, V
    x = X((hi, 0))[0] + 8 * k
    seen = []
    for z, nm in heights(B):
        y = X((0, z))[1]
        if all(abs(y - q) > 26 * k for q in seen):
            flag(sh, x, y, nm, z - B.base)
            seen.append(y)
    pitch = next((e.get("pitch") or B.T[e["type"]].get("pitch") for e in B.m["els"] if e["kind"] == "roof"), 0)
    slopes = [(a, b) for i, (a, b) in V.edges() if B.R[i]["kind"] == "roof" and abs(b[0] - a[0]) > 3 and abs(abs((b[1] - a[1]) / (b[0] - a[0])) - (pitch or 0) / 12) < .02 and pitch]
    if slopes:
        a, b = max(slopes, key=lambda q: math.dist(*q))
        c = X(((a[0] * .7 + b[0] * .3), (a[1] * .7 + b[1] * .3)))
        up = 1 if (b[1] - a[1]) * (b[0] - a[0]) > 0 else -1
        r = 26 * k
        o = (c[0] - (r + 12 * k if up > 0 else -12 * k), c[1] - 26 * k)
        sh.line(o, (o[0] + r, o[1]), "thin")
        xv = o[0] + r if up > 0 else o[0]
        h = r * pitch / 12
        sh.line((xv, o[1]), (xv, o[1] - h if True else o[1]), "thin")
        sh.line((o[0] if up > 0 else o[0] + r, o[1]), (xv, o[1] - h), "thin")
        sh.text(o[0] + r / 2, o[1] + 7 * k, "12", sh.S["small"], anchor="m", take=False)
        sh.text(xv + (8 if up > 0 else -8) * k, o[1] - h / 2, f"{pitch:g}", sh.S["small"], anchor="m", take=False)
    rt = next((B.T[e["type"]] for e in B.m["els"] if e["kind"] == "roof"), None)
    seen = [(int((V.who == j).sum()), B.E[i]["type"]) for j, i in enumerate(V.name) if B.R[i]["kind"] == "wall" and i in skin]
    wt = B.T[max(seen)[1]] if seen else None                          # the wall this side shows most of
    if wt and wt["id"] == "DG-PARTY":
        wt = {"layers": [{"name": "Shared with the next home: no siding, windows, vents or units"}]}
    elif B.party and axis[1] == "y":                                  # the row goes on past the shared walls
        for e, a in ((lo, -1), (hi, 1)):
            if any(abs(V.f(np.array([[*p, 0.0]]))[0][0] - e) < .3 for i in B.party for p in B.R[i]["plan"]["poly"]):
                eave = max(r["z"][0] for r in B.R.values() if r["kind"] == "roof")
                for z in (B.top, eave):
                    sh.line(X((e, z)), X((e + a * 2.5, z)), "thin", MID, dash="dash")
                sh.text(*X((e + a * 1.3, B.base + 5)), "NEXT HOME", sh.S["small"], color=MID, anchor="m", rot=90, box=True)
    kinds = [B.R[q]["kind"] for q in V.name]
    for kd, t in (("roof", rt), ("wall", wt)):                        # what the roof and the walls are faced with, on a clear spot
        nm = ((t or {}).get("layers") or [{}])[0].get("name")
        mask = np.isin(V.who, [j for j, q in enumerate(kinds) if q == kd and (kd != "wall" or V.name[j] in skin)])
        if not nm or not mask.any():
            continue
        w, h = sh.len(nm, sh.S["small"]) + 8 * k, 12 * k
        got = np.argwhere(mask[::4, ::4]) * 4
        mid = got.mean(0)
        for r, c in got[np.argsort(((got - mid) ** 2).sum(1))][::3]:
            q = X((V.lo[0] + c * V.RES, V.lo[1] + r * V.RES))
            a, b = int(h / 2 / X.p / V.RES) + 1, int(w / 2 / X.p / V.RES) + 1
            if r < a or c < b or not mask[r - a:r + a, c - b:c + b].all() or mask[r - a:r + a, c - b:c + b].shape != (2 * a, 2 * b):
                continue
            room = (14 if len(B.floors) > 1 else 0) * k               # not close enough to a window mark to read as one with it
            if sh.free((q[0] - w / 2 - room, q[1] - h / 2, q[0] + w / 2 + room, q[1] + h / 2)):
                sh.text(*q, nm, sh.S["small"], anchor="m", box=True)
                break
    sh.view_title(X((lo, 0))[0], X((0, deep))[1] + 22 * k, n, title, label)
    return X, V


def section(sh, B, at, box, scale, n, title, ax=0):
    """The building cut on a line across the plan; rooms named, what is cut filled. ax 0: the line x = at, looking to the left
    side; ax 1: the line y = at, looking to the back."""
    s, label = scale
    k = sh.k
    V = Look(B, "-x" if ax == 0 else "+y", cut=-at if ax == 0 else at, keep=lambda i, r: r["kind"] in ("wall", "door", "window", "roof", "floor", "item", "stair", "railing", *(("column", "beam") if B.joisted else ())) and r["z"][1] > (B.low if B.below else B.base) - .1 and not (r["kind"] == "item" and B.T[r["type"]].get("sys") in ("Lighting", "Power", "Life safety", "HVAC")))
    y0, y1 = B.reach(1 - ax, (lambda p: p[0] < at) if ax == 0 else lambda p: p[1] > at)
    b0, b1 = B.box[1 - ax], B.box[3 - ax]
    X = View(sh, s, (box[0] + box[2]) / 2 - (y0 + y1) / 2 * s * 72 - 24 * k, box[3] - 40 * k - max(0, (box[3] - box[1] - 60 * k - (B.top - B.low) * s * 72) / 2) + B.low * s * 72)
    tx, ty = X((y0, 0))[0], X((0, B.low))[1] + 58 * k
    for i, (a, b) in V.edges():
        if max(a[1], b[1]) > (B.below[0]["elev"] if B.below else B.base) - .05:
            if B.falls:
                a, b = _surface(a, b, B.below[0]["elev"] - .5)
            sh.line(X(a), X(b), "thin", MID if B.R[i]["kind"] != "roof" else LIGHT)
    cuts = {}
    for i, r in B.R.items():
        if r["kind"] in ("item", "room", "railing") or not len(r["tri"]):
            continue
        q = V.f(r["tri"])
        segs, _ = bimsheets.section(q, (-at if ax == 0 else at) + 1e-4)
        if len(segs):
            cuts[i] = segs
    for i, segs in cuts.items():
        if B.R[i]["kind"] == "beam" and abs(B.R[i]["plan"]["a"][ax] - B.R[i]["plan"]["b"][ax]) > 1:      # a rolled shape is too thin to trace: drawn from its size
            r = B.R[i]
            (p_, q_), (z0, z1) = (r["plan"]["a"], r["plan"]["b"]), r["z"]
            u = p_[1 - ax] + (q_[1 - ax] - p_[1 - ax]) * (at - p_[ax]) / (q_[ax] - p_[ax])
            w = r["plan"]["w"] / 2
            for a0, b0_, a1, b1_ in ((-w, z1 - .05, w, z1), (-w, z0, w, z0 + .05), (-.03, z0, .03, z1)):
                sh.path([X((u + a0, b0_)), X((u + a1, b0_)), X((u + a1, b1_)), X((u + a0, b1_))], "thin", fill=BLACK, close=True)
            continue
        kd, t = B.R[i]["kind"], B.T[B.R[i]["type"]]
        rings = G.loops([(tuple(a), tuple(b), 0) for a, b in segs if math.dist(a, b) > .004], tol=.03)
        conc = "oncrete" in t["name"] or kd == "footing"
        fill = {"door": WHITE, "window": WHITE}.get(kd, PALE if conc else (.45, .45, .45) if kd == "wall" else (.72, .72, .72))
        for ring, _, _ in rings:
            if abs(G.area(ring)) > .01:
                sh.path([X(p) for p in ring], "heavy" if kd not in ("door", "window", "stair", "railing") else "medium", fill=fill, close=True)
    plate = next((l["elev"] for l in B.m["levels"] if l["name"] == "Plate"), None)
    te = .56
    if plate:
        for e in B.m["els"]:                                          # roof trusses and the ceiling, drawn as a diagram
            if e["kind"] != "roof":
                continue
            eave = next(l["elev"] for l in B.m["levels"] if l["id"] == e["level"]) + float(e.get("offset") or 0)
            hit = _across(e["poly"], at, ax)
            if len(hit) < 2 or any(r["kind"] == "floor" and abs(r["z"][1] - eave) < 1 and len(_across(r["plan"]["poly"], at, ax)) > 1 and _across(r["plan"]["poly"], at, ax)[0] < hit[1] - 1 and _across(r["plan"]["poly"], at, ax)[-1] > hit[0] + 1 for r in B.R.values()):
                continue
            a, b = hit[0] + te, hit[-1] - te
            if len(B.floors) > 1:                                     # a wing's roof stops short of the house; its ceiling does not
                ends = [q for w in B.E.values() if w["kind"] == "wall" and w["id"] in B.ext and B.R[w["id"]]["z"][1] > eave - .5 for q in _across(B.R[w["id"]]["plan"]["poly"], at, ax)]
                a, b = max([q for q in ends if q < a + 2.6], default=a), min([q for q in ends if q > b - 2.6], default=b)
            surf = lambda u: _under(B, *((at, u) if ax == 0 else (u, at)), e)
            sh.line(X((a, eave)), X((b, eave)), "medium")
            sh.line(X((a, eave - .05)), X((b, eave - .05)), "thin", MID)
            if len(B.floors) > 1 and abs((surf((a + b) / 2) or 0) - (surf(a + (b - a) * .3) or 0)) < .1:      # cut along the ridge: trusses seen end on
                oc = drawroof.spacing(e)[0]
                for j in range(int((b - a - .4) / oc) + 1):
                    u = a + .2 + j * oc
                    up = surf(max(hit[0], min(hit[-1], u))) or eave + 1
                    sh.path([X((u, eave)), X((u + .125, eave)), X((u + .125, eave + .29)), X((u, eave + .29))], "thin", fill=WHITE, close=True)
                    if up - .3 > eave + .4:
                        sh.path([X((u, up - .3)), X((u + .125, up - .3)), X((u + .125, up)), X((u, up))], "thin", fill=WHITE, close=True)
            else:
                q = 6
                us = [a + (b - a) * j / q for j in range(q + 1)]
                web = []
                for j in range(1, q):
                    web.append((us[j], eave + .29 if j % 2 == 0 else (surf(us[j]) or eave) - .1))
                for p, r in zip([(a, eave + .29)] + web, web + [(b, eave + .29)]):
                    sh.line(X(p), X(r), "thin", MID)
                sh.line(X((a, eave + .29)), X((b, eave + .29)), "thin", MID)
            for j in range(int((b - a) / .5)):                        # insulation over the ceiling
                u = a + j * .5
                sh.path([X((u, eave + .35)), X((u + .25, eave + 1.15)), X((u + .5, eave + .35))], 0.2, LIGHT)
    g = (lambda u: B.ground(u if ax == 0 else at)) if B.falls else lambda u: B.grade
    if len(B.floors) > 1:                                             # the ground meets the building where this line crosses it
        hit = [q for i, r in B.R.items() if (i in B.ext if B.below else r["kind"] == "floor" and abs(r["z"][1] - B.base) < .1) for q in _across(r["plan"]["poly"], at, ax)]
        b0, b1 = min(hit, default=b0), max(hit, default=b1)
    far = B.back + 1.5 if ax == 0 and B.falls else y1 + 3
    for a, b in ((y0 - 3, b0), (b1, far)):
        sh.path([X((a + (b - a) * j / 12, g(a + (b - a) * j / 12))) for j in range(13)], "heavy")
        for j in range(int(abs(b - a) / .7)):
            u = a + j * .7
            sh.line(X((u + .5, g(u + .5))), X((u + .1, g(u + .1) - .4)), "thin", MID)
    for l0 in B.floors:
        for i, r in B.rooms(l0):
            hit = _across(r["plan"]["poly"], at, ax)
            for a, b in zip(hit[::2], hit[1::2]):
                if r["q"]["area"] < 1:                                # all stair opening
                    continue
                nm = B.E[i]["name"].upper()
                foot = max((f["z"][1] for f in B.R.values() if f["kind"] == "floor" and f["level"] == l0["id"] and f["z"][1] < l0["elev"] + .1 and G.inside(B.E[i]["p"], f["plan"]["poly"])), default=l0["elev"])      # a garage slab sits lower
                z = sh.S["note"] * (1.05 if (b - a) > 8 else .85)
                if (b - a) * X.p > sh.len(nm, z, True) + 6 * k:
                    up = 4.6 if len(B.floors) < 2 or not re.search("hall", nm, re.I) else 6.6
                    mid = (a + b) / 2
                    if len(B.floors) > 1 and b - a > 6 and mid + sh.len(nm, z, True) / X.p / 2 > a + (b - a) * .82 - 1.1:      # clear of the height beside it
                        mid = max(a + (b - a) * .82 - 1.1 - sh.len(nm, z, True) / X.p / 2, a + .3 + sh.len(nm, z, True) / X.p / 2)
                    sh.text(*X((mid, l0["elev"] + up)), nm, z, True, anchor="m", box=True)
                if b - a > 6 and plate:
                    u = a + (b - a) * .82
                    dim(sh, X, (u, l0["elev"] if len(B.floors) < 2 else foot), (u, plate if len(B.floors) < 2 else foot + r["q"]["height"]), 1e-6)
    x = X((y1, 0))[0] + 26 * k
    seen = []
    ft = [r["z"] for r in B.R.values() if r["kind"] == "footing"]
    for z, nm in [q for q in heights(B) if ax == 0 or q[1] != "Top of roof"] + ([(min(q[0] for q in ft), "Bottom of footing")] if ft else []):
        y = X((0, z))[1]
        if all(abs(y - q) > 26 * k for q in seen):
            flag(sh, x, y, nm, z - B.base)
            seen.append(y)
    sh.view_title(tx, ty, n, title, label)
    return X


def _across(poly, at, ax):
    """Where a cut line crosses an outline, in order."""
    return sorted(a[1 - ax] + (b[1 - ax] - a[1 - ax]) * (at - a[ax]) / (b[ax] - a[ax]) for a, b in zip(poly, poly[1:] + poly[:1]) if (a[ax] - at) * (b[ax] - at) < 0)


def _under(B, x, y, e):
    """Height of the underside of a roof over a point."""
    import bimroof
    lev = next(l["elev"] for l in B.m["levels"] if l["id"] == e["level"])
    try:
        return bimroof.surface(e, B.T[e["type"]], lev + float(e.get("offset") or 0)).under((x, y))
    except (ValueError, KeyError):
        return None


def stair_section(sh, B, box, n, r=None, title="Stair section"):
    """A straight stair cut along its middle at a larger scale: steps, the floor it reaches, headroom and rails."""
    r = r or next((r for r in climbs(B) if r["q"]["flights"] == 1), None)
    if not r:
        return False
    k, q = sh.k, r["q"]
    N, rise, T, up = int(q["risers"]), q["riser_in"] / 12, q["tread_in"] / 12, q["height"]
    run = (N - 1) * T
    fl = next((f for f in B.R.values() if f["kind"] == "floor" and abs(f["z"][1] - r["z"][0] - up) < .1), None)
    if not fl:
        return False
    z0 = r["z"][0]
    a, b = r["plan"]["arrow"]
    u = [(b[j] - a[j]) / math.dist(a, b) for j in (0, 1)]
    foot = [a[j] - u[j] * min(.4, run / 2) for j in (0, 1)]
    over = lambda x: (lambda p: G.inside(p, fl["plan"]["poly"]) and not any(G.inside(p, h) for h in fl["plan"]["holes"]))([foot[j] + u[j] * x for j in (0, 1)])
    edge = next((x / 100 for x in range(0, int(run * 100)) if not over(x / 100)), None)
    th = fl["z"][1] - fl["z"][0]
    s, label = fit(run + 9, up + 6.5, box[2] - box[0] - 20 * k, box[3] - box[1] - 60 * k, .75)
    X = View(sh, s, (box[0] + box[2]) / 2 - (run + .6) / 2 * s * 72, box[3] - 96 * k)
    z = lambda x: (x / T + 1) * rise                                  # the line of the nosings
    wood = next((f for f in B.R.values() if f["kind"] == "floor" and abs(f["z"][1] - r["z"][0]) < .1 and "oncrete" not in B.T[f["type"]]["name"]), None)
    if wood:                                                          # it stands on a framed floor, open behind the stair down
        far = next((x / 100 for x in range(0, int(run * 100)) if any(G.inside([foot[j] + u[j] * x / 100 for j in (0, 1)], h) for h in wood["plan"]["holes"])), run + 3.4)
        for x0, x1 in [(-3.4, far)] + ([(run, run + 3.4)] if far < run else []):
            sh.path([X((x0, 0)), X((x1, 0)), X((x1, -.06)), X((x0, -.06))], "medium", fill=(.3, .3, .3), close=True)
            sh.path([X((x0, -.06)), X((x1, -.06)), X((x1, wood["z"][0] - wood["z"][1])), X((x0, wood["z"][0] - wood["z"][1]))], "medium", fill=WHITE, close=True)
    else:
        sh.path([X((-3.4, 0)), X((run + 3.4, 0)), X((run + 3.4, -.5)), X((-3.4, -.5))], "medium", fill=PALE, close=True)
    step = []
    for j in range(N):
        step += [(j * T, j * rise), (j * T, (j + 1) * rise)]
    low = [(run, up - 1.35), (1.25 * T, 0)]
    sh.path([X(p) for p in step + low], "heavy", fill=(.86, .86, .86), close=True)
    for j in range(N - 1):                                            # treads with their nosings
        sh.path([X((j * T - .08, (j + 1) * rise)), X(((j + 1) * T, (j + 1) * rise)), X(((j + 1) * T, (j + 1) * rise - .09)), X((j * T - .08, (j + 1) * rise - .09))], "medium", fill=WHITE, close=True)
    for x0, x1 in ([(-3.4, edge)] if edge else []) + [(run, run + 3.4)]:       # the floor above, with its joists
        sh.path([X((x0, up)), X((x1, up)), X((x1, up - .06)), X((x0, up - .06))], "medium", fill=(.3, .3, .3), close=True)
        sh.path([X((x0, up - .06)), X((x1, up - .06)), X((x1, up - th)), X((x0, up - th))], "medium", fill=WHITE, close=True)
        for y in (up - .2, up - th + .13):
            sh.line(X((x0, y)), X((x1, y)), "thin", MID)
        e = x1 if x1 == edge else x0
        d = -.125 if x1 == edge else .125
        for j in (0, 1):
            sh.path([X((e + d * j, up - .06)), X((e + d * (j + 1), up - .06)), X((e + d * (j + 1), up - th)), X((e + d * j, up - th))], "thin", fill=(.8, .8, .8), close=True)
    H = 3.0
    sh.line(X((0, z(0) + H)), X((run, z(run) + H)), "heavy")          # rail at 36 in over the nosings
    for j in range(2 * (N - 1)):
        x = (j + .5) * T / 2
        sh.line(X((x, (int(x / T) + 1) * rise)), X((x, z(x) + H)), "thin", MID)
    for x, y in ((-.05, 0), (run, up)):
        sh.path([X((x - .15, y)), X((x + .15, y)), X((x + .15, y + H + rise + .25)), X((x - .15, y + H + rise + .25))], "medium", fill=WHITE, close=True)
    if edge:
        sh.path([X((edge - 2.6, up + H)), X((edge, up + H)), X((edge, up))], "medium")
        for j in range(8):
            sh.line(X((edge - .3 - j * .3, up)), X((edge - .3 - j * .3, up + H)), "thin", MID)
        dim(sh, X, (edge, z(edge)), (edge, up - th), 1e-6)
    x = 3 * T
    dim(sh, X, (x + 1.5 * T, z(x + 1.5 * T)), (x + 1.5 * T, z(x + 1.5 * T) + H), 1e-6)
    dim(sh, X, (run + 2.4, 0), (run + 2.4, up), 1e-6)
    dim(sh, X, (0, -1.0 if wood else -.5), (run, -1.0 if wood else -.5), -.9, f"{N - 1} treads at {q['tread_in']:.3g} in = {feet(run, sh.S['spaced'])}")
    sh.text(*X((run * .74, up * .2)), f"{N} risers at {q['riser_in']:.2f} in", sh.S["note"], True, anchor="m", box=True)
    sh.text(*X((run * .74, up * .2 - 16 * k / X.p)), f"{q['width'] * 12:.0f} in wide", sh.S["note"], anchor="m", box=True)
    sh.view_title(X((-3.4, 0))[0], box[3] - 6 * k, n, title, label)
    return True


def wall_section(sh, B, box, n):
    """A typical outside wall from footing to roof, drawn from the layers of the wall, floor and roof types in the model."""
    k, S = sh.k, sh.S
    w = max((B.E[i] for i in B.own), key=lambda e: B.R[e["id"]]["q"]["length"], default=None)
    rf = next((e for e in B.m["els"] if e["kind"] == "roof"), None)
    if not w or not rf or not B.T[rf["type"]].get("pitch"):
        return False
    t, rt = B.T[w["type"]], B.T[rf["type"]]
    bl = B.below[0] if B.below else None                              # a basement: the same drawing with its wall below
    slab = next((B.T[e["type"]] for e in B.m["els"] if e["kind"] == "floor" and (not bl or e["level"] == bl["id"])), None)
    ft = next((r for r in B.R.values() if r["kind"] == "footing" and (not bl or r["level"] == bl["id"])), None)
    fd = next((r for r in B.R.values() if r["kind"] == "wall" and r["z"][1] <= B.base + .1 and (not bl or r["level"] == bl["id"])), None)
    mid0 = next((r for r in B.R.values() if bl and r["kind"] == "floor" and abs(r["z"][1] - B.base) < .05), None)
    if bl and not (ft and fd and mid0):
        return False
    s, label = LADDER[1]
    F = [l["elev"] - B.base for l in B.main[1:]]                      # the floors above: the wall is broken in the middle of each
    mids = [max((r for r in B.R.values() if r["kind"] == "floor" and abs(r["z"][1] - f - B.base) < .1), key=lambda r: r["q"]["area"], default=None) for f in F]
    up = {l["id"]: l["elev"] for l in B.m["levels"]}
    last = [0, *F][-1]
    plate = [v for v in (up[e["level"]] + float(e.get("offset") or 0) - B.base for e in B.m["els"] if e["kind"] == "roof") if v > last + 5]
    top_ = round(min(plate, default=last + 9.0), 3)                   # the walls end where the roof sits
    HS = [round((b - (r["z"][1] - r["z"][0] if r else 1.2) if b < top_ else b) - a, 3) for a, b, r in zip([0, *F], [*F, top_], [*mids, None])]      # the wall's height on each floor
    brk = 3.4
    BR = [max(.5, h - 5.6) for h in HS]                               # how much is left out of each, so it fits at this scale
    tall = sum(f - g - b for f, g, b in zip(F, [0, *F], BR))
    b0 = bl["elev"] - B.base if bl else 0                             # the basement floor
    tall += -b0 - brk + .4 if bl else 0
    while ((14.2 + tall) * s * 72 > box[3] - box[1] - 60 * k or 6.6 * s * 72 > (box[2] - box[0]) * .62) and s > .3:
        s, label = next((a, b) for a, b in LADDER if a < s)
    z = lambda v: v - sum(b for f, b in zip([0, *F], BR) if v >= f + 3) + (max(0, min(brk, b0 + 3 + brk - v)) if bl else 0)
    pit = (rf.get("pitch") or rt.get("pitch") or 6) / 12
    X = View(sh, s, box[0] + 2.4 * s * 72, box[3] - max(44 * k, (box[3] - box[1] - (14 + tall) * s * 72) * .5) + (z(ft["z"][0]) if ft else -1) * s * 72)
    P = lambda x, y: X((x, z(y)))
    th = t["thick"] / 12
    box_ = lambda x0, y0, x1, y1, fill=None, w_="medium": sh.path([P(x0, y0), P(x1, y0), P(x1, y1), P(x0, y1)], w_, fill=fill, close=True)
    # outside is to the left: x = 0 at the outside face
    if ft:
        c = th / 2
        fw = B.T[ft["type"]]["w"] / 24
        box_(c - fw, ft["z"][0], c + fw, ft["z"][1], PALE, "heavy")
        for x in (c - fw + .3, c + fw - .3):
            sh.circle(P(x, ft["z"][0] + .3), 2.2 * k, "thin", fill=BLACK)
    if fd:
        h = B.T[fd["type"]]["thick"] / 24
        L_, x_ = [q for q in B.T[fd["type"]].get("layers") or [] if q["t"] > .1], th / 2 - h
        conc = next((j for j, q in enumerate(L_) if "oncrete" in q["name"]), None)
        if len(L_) > 1 and conc is not None:                          # a finished basement: insulation, studs and board inside the concrete
            for j, q in enumerate(L_):
                box_(x_, fd["z"][0] if j == conc else b0, x_ + q["t"] / 12, fd["z"][1], PALE if j == conc else WHITE, "heavy" if j == conc else "thin")
                x_ += q["t"] / 12
        else:
            box_(th / 2 - h, fd["z"][0], th / 2 + h, fd["z"][1], PALE, "heavy")
    if slab and bl:
        x_ = th / 2 + B.T[fd["type"]]["thick"] / 24
        t_ = slab["thick"] / 12
        box_(x_, b0 - t_, 3.4, b0, PALE, "heavy")
        for j in range(12):
            sh.circle(P(max(x_, c + fw) + .15 + (j % 6) * .3, b0 - t_ - .12 - .16 * (j // 6)), 1.8 * k, "thin", MID)
        sh.line(P(x_, b0 - t_ - .02), P(3.4, b0 - t_ - .02), "medium", BLACK, "dash")
        o = c - B.T[fd["type"]]["thick"] / 24
        sh.line(P(o - .04, ft["z"][1]), P(o - .04, B.grade), "heavy")   # dampproofing, and the drain by the footing
        sh.circle(P(c - fw - .35, ft["z"][0] + .3), .17 * s * 72, "medium", fill=WHITE)
        for j in range(10):
            sh.circle(P(c - fw - .12 - (j % 5) * .16, ft["z"][0] + (.68 if j < 5 else .86)), 1.6 * k, "thin", MID)
        box_(th - .6, -(mid0["z"][1] - mid0["z"][0]) - .125, th - .05, -(mid0["z"][1] - mid0["z"][0]), (.8, .8, .8))      # sill plate and its bolt
        sh.line(P(th - .3, -(mid0["z"][1] - mid0["z"][0]) + .08), P(th - .3, -(mid0["z"][1] - mid0["z"][0]) - .7), "heavy")
    elif slab:
        box_(0, -slab["thick"] / 12, 3.4, 0, PALE, "heavy")
        for j in range(16):                                           # gravel below
            sh.circle(P(.85 + (j % 8) * .32, -slab["thick"] / 12 - .12 - .16 * (j // 8)), 1.8 * k, "thin", MID)
        sh.line(P(.7, -slab["thick"] / 12 - .02), P(3.4, -slab["thick"] / 12 - .02), "medium", BLACK, "dash")
    x, notes = 0.0, []
    skin = True                                                       # siding and sheathing run past the floors; studs and board stop at them
    for q in t.get("layers") or []:
        d = q["t"] / 12
        stud = "stud" in q["name"].lower()
        skin = skin and not stud
        parts = [(mid0["z"][0] - B.base if mid0 and skin else 0, top_ - .05)] if skin or not F else [(f, f + h - .05) for f, h in zip((0, *F), HS)]
        if d > .02:
            for lo, hi in parts:
                box_(x, lo, x + d, hi, WHITE, "medium" if stud else "thin")
            if stud:
                for g, tall_, f, r in zip([0, *F], HS, F, mids):      # the rim of each floor
                    if r:
                        box_(x, g + tall_ - .05, x + .1, f - .06, (.8, .8, .8))
                if mid0:
                    box_(x, mid0["z"][0] - B.base, x + .1, -.06, (.8, .8, .8))
                for (lo, hi), H, cut in zip(parts, HS, BR):
                    for j in range(int((H - cut) / .33)):             # batts
                        a = j * .33
                        y0 = a if a < 3 else a + cut
                        y1 = a + .33 if a + .33 < 3 else a + .33 + cut
                        sh.path([P(x + .02, lo + y0), P(x + d - .02, lo + ((y0 + y1) / 2 if y1 - y0 < 1 else y0)), P(x + .02, lo + y1)], 0.25, MID)
                    for a, b in ((0, .125), (H - .3, H - .175), (H - .175, H - .05)):
                        box_(x, lo + a, x + d, lo + b, (.8, .8, .8))
        else:
            sh.line(P(x, 0), P(x, top_ - .05), "medium", MID)
        notes.append((x + d / 2, 3.2 + BR[0] - .42 * len(notes), q["name"]))
        x += d
    if mid0:
        s0 = next((sum(v["t"] for v in t["layers"][:j]) / 12 for j, v in enumerate(t["layers"]) if "stud" in v["name"].lower()), 0)
        d0 = mid0["z"][1] - mid0["z"][0]
        box_(s0, -.06, 3.4, 0, (.3, .3, .3))
        box_(s0 + .1, -d0, 3.4, -.06, WHITE)
        for v in (-.2, -d0 + .13):
            sh.line(P(s0 + .1, v), P(3.4, v), "thin", MID)
        yb = z(b0 + 3)
        for d in (-.06, .06):                                         # the basement wall is broken in the middle too
            sh.path([X((-.35, yb + d)), X((th * .4, yb + d)), X((th * .5, yb + d + .13)), X((th * .6, yb + d - .13)), X((th * .7, yb + d)), X((th + .55, yb + d))], "thin")
    for f, r in zip(F, mids):
        if r:
            ft_ = r["z"][1] - r["z"][0]
            s0 = next((sum(v["t"] for v in t["layers"][:j]) / 12 for j, v in enumerate(t["layers"]) if "stud" in v["name"].lower()), 0)
            box_(s0, f - .06, 3.4, f, (.3, .3, .3))
            box_(s0 + .1, f - ft_ + .0, 3.4, f - .06, WHITE)
            for v in (f - .2, f - ft_ + .13):
                sh.line(P(s0 + .1, v), P(3.4, v), "thin", MID)
            sh.line(P(th, f - ft_ - .05), P(3.4, f - ft_ - .05), "medium")
    # the break
    for f in (0, *F):
        for y in (z(f) + 3 - .06, z(f) + 3 + .06):
            sh.path([X((-.35, y)), X((th * .4, y)), X((th * .5, y + .13)), X((th * .6, y - .13)), X((th * .7, y)), X((th + .35, y))], "thin")
    H = top_
    vault = max((float(e.get("vault") or 0) for e in B.m["els"] if e["kind"] == "ceiling" and e["level"] == B.main[-1]["id"] and w["level"] == e["level"]), default=0) / 12      # a ceiling that slopes with the roof
    vault = min(vault, pit)
    # roof edge: truss bottom chord, top chord by the pitch, sheathing and fascia
    ov = float(rf.get("overhang") or 1.5)
    top = lambda x: H + (x + ov) * pit + .0 - ov * pit + .29
    tc = .29 * math.sqrt(1 + pit * pit)
    lid = lambda x: H + max(0, x - th) * vault                        # the underside of the trusses
    sh.path([P(0, H), P(th, H), P(3.4, lid(3.4)), P(3.4, lid(3.4) + .29), P(th, H + .29), P(0, H + .29)] if vault else [P(0, H), P(3.4, H), P(3.4, H + .29), P(0, H + .29)], "medium", fill=WHITE, close=True)
    sh.path([P(-ov, top(-ov)), P(3.4, top(3.4)), P(3.4, top(3.4) + tc), P(-ov, top(-ov) + tc)], "medium", fill=WHITE, close=True)
    sh.path([P(-ov, top(-ov) + tc), P(3.4, top(3.4) + tc), P(3.4, top(3.4) + tc + .09), P(-ov - .08, top(-ov) - .08 * pit + tc + .09)], "thin", fill=(.3, .3, .3), close=True)
    sh.path([P(-ov - .06, top(-ov) - .06), P(-ov, top(-ov) - .06), P(-ov, top(-ov) + tc), P(-ov - .06, top(-ov) + tc)], "medium", fill=WHITE, close=True)
    sh.path([P(-ov, top(-ov) - .06), P(0, top(-ov) - .06)], "medium")
    sh.line(P(th, H - .05), P(3.4, lid(3.4) - .05), "medium")
    for j in range(8):
        u = th + j * .36
        sh.path([P(u, lid(u) + .3), P(u + .18, min(lid(u) + 1.25, top(u) - .05)), P(u + .36, lid(u + .36) + .3)], 0.25, MID)
    sh.line(P(-1.9, B.grade), P(0 if not fd else th / 2 - h, B.grade), "heavy")
    for j in range(5):
        sh.line(P(-1.8 + j * .4, B.grade), P(-2.05 + j * .4, B.grade - .28), "thin", MID)
    # the levels, named at the outside with their heights from the first floor
    lv = [(H, "Top of wall plate"), (0, B.main[0]["name"])] + [(f, l["name"]) for f, l in zip(F, B.main[1:])] + ([(b0, bl["name"])] if bl else []) + ([(ft["z"][1], "Top of footing")] if ft and not (bl and abs(ft["z"][1] - b0) < 1.2) else [])
    for v, nm in lv:
        a_, b_ = P(-2.35, v), P(-1.45 if abs(v - B.grade) > .5 else -2.0, v)
        sh.line(a_, b_, "medium")
        sh.path([(b_[0], b_[1]), (b_[0] - 5 * k, b_[1] - 6 * k), (b_[0] + 5 * k, b_[1] - 6 * k)], "thin", fill=BLACK, close=True)
        sh.text(a_[0], a_[1] - 16 * k, nm, S["small"], True)
        sh.text(a_[0], a_[1] - 6 * k, ("-" if v < -.02 else "") + feet(v, S["spaced"]), S["small"])
    if S.get("detail_sheet"):                                         # where the enlarged details are taken
        for n_, (cx, cy), (tx_, ty_) in ((1, (-.25, H + .15), (-1.35, H + 1.75)), (3, (.25, -.75 if mid0 else -.1), (-1.5, .9 if mid0 else 1.55))):
            c_, r_ = P(cx, cy), .95 * s * 72
            sh.circle(c_, r_, "medium", dash="dash")
            t_ = P(tx_, ty_)
            u_ = math.dist(c_, t_)
            sh.line((c_[0] + (t_[0] - c_[0]) * r_ / u_, c_[1] + (t_[1] - c_[1]) * r_ / u_), (t_[0] + (c_[0] - t_[0]) * 15 * k / u_, t_[1] + (c_[1] - t_[1]) * 15 * k / u_), "thin")
            sh.circle(t_, 15 * k, "medium", fill=WHITE)
            sh.line((t_[0] - 15 * k, t_[1]), (t_[0] + 15 * k, t_[1]), "thin")
            sh.text(t_[0], t_[1] - 6 * k, str(n_), 9, True, anchor="m")
            sh.text(t_[0], t_[1] + 7 * k, S["detail_sheet"], 5.5, anchor="m")
    # leaders down the right side
    rl = [l["name"] for l in rt.get("layers") or []]
    L = [((1.6, top(1.6) + tc + .05), (rl[0] if rl else rt["name"]) + ", " + f"{pit * 12:g} in 12"), ((2.4, top(2.4) + tc - .02), rl[1] if len(rl) > 1 else "Roof sheathing"), ((2.9, top(2.9) + .15), ("Scissor trusses by the truss maker, sealed design, " + f"{vault * 12:g} in 12 below") if vault else "Roof trusses by the truss maker, sealed design"),
         ((2.0, lid(2.0) + .7), "Ceiling insulation to the energy code"), ((2.6, lid(2.6) - .06), "Gypsum board ceiling")]
    L += [((a, y), nm) for a, y, nm in notes]
    for f, r in list(zip(F, mids))[-1:]:                              # each floor is built alike: named once
        if r:
            L += [((2.2, f - .03), "Subfloor, glued and nailed"), ((2.7, f - .6), "Wood I-joists by their maker, rim board at the wall"), ((2.4, f - (r["z"][1] - r["z"][0]) - .05), "Gypsum board ceiling")]
    if mid0:
        L += [((2.2, -.03), "Subfloor, glued and nailed"), ((2.7, -.6), "Wood I-joists by their maker, rim board at the wall"), ((th - .3, -d0 - .06), "Treated sill plate on a sill seal, anchor bolts by the engineer"),
              ((o - .04, b0 + 1.6), "Dampproofing or waterproofing, with drainage board where the soil is wet"), ((c - fw - .35, ft["z"][0] + .3), "Drain tile in gravel, to daylight or a sump")]
    if slab:
        L += [((2.6, b0 - .2), slab["name"] + ", vapor retarder and gravel below")]
    if fd:
        L += [((th / 2, b0 + 2.4 if bl else -1.2), B.T[fd["type"]]["name"] + ", rebar by the engineer")]
    if ft:
        L += [((th / 2 + .5, ft["z"][0] + .5), B.T[ft["type"]]["name"] + ", below frost depth")]
    tx = P(3.4, 0)[0] + 46 * k
    L.sort(key=lambda q: P(*q[0])[1])
    wd = box[2] - tx
    y = box[1] + 6 * k
    rows = [sh.wrap(nm, wd, S["note"]) for _, nm in L]
    hh = [len(r) * S["note"] * k * 1.25 + 7 * k for r in rows]
    ys = []
    for (a, nm), h in zip(L, hh):
        y = max(y, P(*a)[1] - h / 2)
        ys.append(y)
        y += h
    over = y - (box[3] - 34 * k)
    for j in range(len(ys) - 1, -1, -1):                              # push back up if the last ones ran past the title
        lim = (ys[j + 1] if j + 1 < len(ys) else box[3] - 34 * k) - hh[j]
        ys[j] = min(ys[j], lim)
    for (a, nm), r, yy in zip(L, rows, ys):
        q = P(*a)
        ym = yy + S["note"] * k * .55
        sh.path([(tx - 5 * k, ym), (tx - 20 * k, ym), q], "thin")
        sh.circle(q, 1.6 * k, "thin", fill=BLACK)
        for j, ln in enumerate(r):
            sh.text(tx, yy + S["note"] * k * (.55 + 1.25 * j), ln)
    low = P(0, ft["z"][0] if ft else -1.5)[1]
    sh.view_title(P(-1.9, 0)[0], min(box[3] - 6 * k, max([low] + [q + h for q, h in zip(ys, hh)]) + 40 * k), n, "Typical outside wall", label)
    return True


# ---------------------------------------------------------------- floor framing
JOIST_OC = 16 / 12
HEADERS = [(4, "(2) 2x8"), (6.6, "(2) 2x10"), (10, "(2) 1-3/4 x 9-1/2 LVL"), (99, "(3) 1-3/4 x 14 LVL")]      # widest opening, size to price with until an engineer sets it


def framed(B, l):
    """The joisted floors of a level that have something to stand on."""
    return [(i, r) for i, r in B.R.items() if r["kind"] == "floor" and r["level"] == l["id"] and any("joist" in q["name"].lower() for q in B.T[r["type"]].get("layers") or []) and joists(B, r)]


def joists(B, f):
    """How a wood floor is framed on the walls and beams under it. Joists run the way that gives the shorter span.
    {ax: the way they run, lines: [(across, from, to)], span: longest, bays: [(from, to, [across])], on: ids of
    what they bear on, heads: [(at, from, to)] headers beside an opening, trim: [(across, from, to)] doubled joists}"""
    poly, holes, under = f["plan"]["poly"], f["plan"]["holes"], f["z"][0]
    best = None
    for ax in (0, 1):
        lo, hi = min(p[1 - ax] for p in poly), max(p[1 - ax] for p in poly)
        rows = {}                                                     # walls in line with each other bear as one
        for i, r in B.R.items():
            if r["kind"] == "beam" and -.2 < r["z"][1] - under < f["z"][1] - under + .05 or r["kind"] == "wall" and under - .2 < r["z"][1] < f["z"][1] + .1 and r["z"][0] < under - 3:
                e = B.E[i]
                if abs(e["a"][ax] - e["b"][ax]) < .02 and not e.get("bulge"):
                    rows.setdefault(round(e["a"][ax], 1), []).append((min(e["a"][1 - ax], e["b"][1 - ax]), max(e["a"][1 - ax], e["b"][1 - ax]), i, e["a"][ax]))
        along = [(e["a"][1 - ax], min(e["a"][ax], e["b"][ax]), max(e["a"][ax], e["b"][ax]), B.T[e["type"]]["thick"] / 24 + .1) for i, r in B.R.items() if r["kind"] == "wall" and under - .2 < r["z"][1] < f["z"][1] + .1 and r["z"][0] < under - 3 for e in [B.E[i]] if abs(e["a"][1 - ax] - e["b"][1 - ax]) < .02]
        rows = {c: w for c, w in rows.items() if sum(max(0, min(b, hi) - max(a, lo)) for a, b, _, _ in w) > .7 * (hi - lo)}      # a short partition does not bear
        lines, bays, heads, on, far, loose = [], {}, {}, set(), 0, 0
        n = max(2, math.ceil((hi - lo - .25) / JOIST_OC))
        for j in range(n + 1):
            v = min(lo + .06 + j * JOIST_OC, hi - .06)
            cuts = _across(poly, v, 1 - ax)
            for a, b in zip(cuts[::2], cuts[1::2]):
                runs = [(a, b)]
                for h in holes:
                    q = _across(h, v, 1 - ax)
                    if len(q) > 1:
                        runs = [t for s_, e_ in runs for t in ((s_, min(e_, q[0])), (max(s_, q[-1]), e_)) if t[1] - t[0] > .7]
                for s_, e_ in runs:
                    stops = []
                    for c, w in rows.items():
                        for w0, w1, i, at in w:
                            if w0 - .6 <= v <= w1 + .6 and s_ - 1 < at < e_ + 1:
                                stops.append(at)
                                on.add(i)
                    for end in (s_, e_):
                        if not any(abs(end - t) < 1 for t in stops):
                            if any(abs(end - x[ax]) < .02 for h in holes for x in h):
                                heads.setdefault(round(end, 2), []).append(v)
                            else:
                                loose += 1
                            stops.append(end)
                    stops = sorted(stops)
                    stops = [t for t, u in zip(stops, stops[1:] + [1e9]) if u - t > .6]
                    lines.append((v, s_, e_))
                    if any(abs(c - v) < max(.5, h_) and a0 < s_ + 1.5 and b0 > e_ - 1.5 for c, a0, b0, h_ in along):      # it lies on a wall its whole length
                        continue
                    for t, u in zip(stops, stops[1:]):
                        far = max(far, u - t)
                        bays.setdefault((round(t, 1), round(u, 1)), []).append(v)
        if lines and far and (best is None or (loose, far) < (best["loose"], best["span"])):
            trim = []
            for h in holes:
                for v in (min(p[1 - ax] for p in h), max(p[1 - ax] for p in h)):
                    c = sum(p[ax] for p in h) / len(h)
                    bay = next((q for q in bays if q[0] - .5 < c < q[1] + .5 and q[1] - q[0] > 2 and any(q[0] - .6 < min(p[ax] for p in h) and q[1] + .6 > max(p[ax] for p in h) for _ in (0,))), None)
                    if bay:
                        trim.append((v, *bay))
            best = {"ax": ax, "lines": lines, "span": far, "bays": [(a, b, v) for (a, b), v in bays.items()], "on": on, "heads": [(c, min(v) - JOIST_OC / 2, max(v) + JOIST_OC / 2) for c, v in heads.items()], "trim": trim, "loose": loose}
            for j, (c, a, b) in enumerate(best["heads"]):              # a header runs the length of its opening
                h = min(holes, key=lambda h: min(abs(c - p[ax]) for p in h))
                best["heads"][j] = (c, min(p[1 - ax] for p in h), max(p[1 - ax] for p in h))
    return best if best and best["loose"] < len(best["lines"]) * .2 else None


def framing_marks(sh, X, B, J, on, posts, bx, S):
    """What a framer measures on a framing plan: the columns along their beam, the stair opening and where it starts, the rim
    and the walls below that carry the floor."""
    k = sh.k
    ctr = lambda r: [sum(p[m] for p in r["plan"]["poly"]) / len(r["plan"]["poly"]) for m in (0, 1)]
    for i in on:
        r = B.R[i]
        if r["kind"] == "beam":                                       # a chain along the beam: end, each column under it, end
            a, b = r["plan"]["a"], r["plan"]["b"]
            L = math.dist(a, b)
            if L < 2:
                continue
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            ts = sorted(t for t in (((c[0] - a[0]) * u[0] + (c[1] - a[1]) * u[1], abs((c[0] - a[0]) * u[1] - (c[1] - a[1]) * u[0])) for c in map(ctr, posts)) if t[1] < .6 and .5 < t[0] < L - .5)
            at = [0.0] + [t for t, _ in ts] + [L]
            if len(at) > 2:
                for t0, t1 in zip(at, at[1:]):
                    dim(sh, X, (a[0] + u[0] * t0, a[1] + u[1] * t0), (a[0] + u[0] * t1, a[1] + u[1] * t1), 1.6)
        elif r["kind"] == "wall" and r["q"]["length"] > 8:
            a, b = B.E[i]["a"], B.E[i]["b"]
            inner = bx[0] + 1.5 < (a[0] + b[0]) / 2 < bx[2] - 1.5 and bx[1] + 1.5 < (a[1] + b[1]) / 2 < bx[3] - 1.5
            if inner:
                up = abs(a[0] - b[0]) < .02
                c = X((a[0] * .7 + b[0] * .3, a[1] * .7 + b[1] * .3))
                sh.text(c[0] + (9 * k if up else 0), c[1] - (0 if up else 9 * k), "BEARING WALL BELOW", S["small"], anchor="m", box=True, rot=90 if up else 0)
    for _, r, j in J:
        for h in r["plan"]["holes"]:                                  # the opening: its two sizes, and how far in from the outside
            hx0, hy0, hx1, hy1 = min(p[0] for p in h), min(p[1] for p in h), max(p[0] for p in h), max(p[1] for p in h)
            if len(h) != 4 or hx1 - hx0 < 2 or hy1 - hy0 < 2:
                continue
            c = X(((hx0 + hx1) / 2, (hy0 + hy1) / 2))
            up = hy1 - hy0 > 6
            t = f"{feet(min(hx1 - hx0, hy1 - hy0), S['spaced'])} x {feet(max(hx1 - hx0, hy1 - hy0), S['spaced'])} CLEAR"
            sh.text(c[0] + (11 * k if up else 0), c[1] + (0 if up else 11 * k), t, S["small"], anchor="m", box=True, rot=90 if up else 0)
            if hy0 - bx[1] > 1:
                dim(sh, X, (hx0 + (hx1 - hx0) * .8, bx[1]), (hx0 + (hx1 - hx0) * .8, hy0), 0)
        P = r["plan"]["poly"]
        top = max(P, key=lambda q: (q[1], -q[0]))
        c = X((top[0] + 5, top[1]))
        sh.path([(c[0] - 13 * k, c[1] - 7.5 * k), (c[0] + 13 * k, c[1] - 7.5 * k), (c[0] + 13 * k, c[1] + 7.5 * k), (c[0] - 13 * k, c[1] + 7.5 * k)], "thin", fill=WHITE, close=True)
        sh.text(*c, "RB", 8.5, True, anchor="m")


def framing(sh, B, l, S):
    """The floor framing of one level: what is under it, the joists, headers and beams, all with sizes to be replaced."""
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 300 * k
    X, label = plan_box(sh, B, nw, most=S["plan_scale"])
    floors = framed(B, l)
    J = [(i, r, joists(B, r)) for i, r in floors]
    on = {q for _, _, j in J for q in j["on"]}
    zs = [r["z"][0] for _, r, _ in J]
    near = lambda r: any(z - .2 < r["z"][1] < z + 1.3 and r["z"][0] < z - 3 for z in zs)
    for i, r in B.R.items():                                          # the walls below; the ones that carry joists are dark
        if r["kind"] == "wall" and near(r):
            sh.path([X(q) for q in r["plan"]["poly"]], "medium" if i in on else "thin", BLACK if i in on else LIGHT, fill=(.72, .72, .72) if i in on else None, close=True)
    for _, r, j in J:
        P = lambda a, v: X((a, v) if j["ax"] == 0 else (v, a))
        for v, a, b in j["lines"]:
            sh.line(P(a, v), P(b, v), "thin", MID)
        sh.path([X(q) for q in r["plan"]["poly"]], "heavy", close=True)
        for h in r["plan"]["holes"]:
            sh.path([X(q) for q in h], "medium", fill=WHITE, close=True)
            q = [X(p) for p in h]
            if len(q) == 4:
                sh.line(q[0], q[2], "thin")
                sh.line(q[1], q[3], "thin")
            c = X([sum(p[m] for p in h) / len(h) for m in (0, 1)])
            sh.text(*c, "STAIR OPENING", S["small"], True, anchor="m", box=True, rot=90 if max(p[1] for p in h) - min(p[1] for p in h) > 6 else 0)
        for v, a, b in j["trim"]:
            for d in (-.09, .09):
                sh.line(P(a, v + d), P(b, v + d), "medium")
    marks_, H = {}, {}
    ring = lambda c, t: (sh.path([(c[0] - 13 * k, c[1] - 7.5 * k), (c[0] + 13 * k, c[1] - 7.5 * k), (c[0] + 13 * k, c[1] + 7.5 * k), (c[0] - 13 * k, c[1] + 7.5 * k)], "thin", fill=WHITE, close=True), sh.text(*c, t, 8.5, True, anchor="m"))
    for i, r in B.R.items():                                          # headers over the openings in walls that carry joists
        if r["kind"] in ("door", "window") and B.E[i]["host"] in on:
            w = r["plan"]["w"]
            H.setdefault(next(z for m, z in HEADERS if w <= m + .01), []).append((w, r))
    rows = []
    long = max(j["span"] for _, _, j in J)
    rows.append(["J1", "Floor joists", f"11-7/8 in wood I-joists, 16 in on center, longest span {feet(long, S['spaced'])}"])
    rows.append(["RB", "Rim board", "1-1/8 x 11-7/8 in, all around" + (", and as blocking behind the garage" if any(r["type"] == "DG-F-GARAGE" for _, r, _ in J) and B.party else "")])
    if any(j["heads"] for _, _, j in J):
        rows.append(["FH", "Header at the stair opening", "(2) 1-3/4 x 11-7/8 LVL, joists in hangers"])
        rows.append(["DJ", "Joists beside the opening", "Doubled"])
    for n, (m, z) in enumerate([q for q in HEADERS if q[1] in H]):
        rows.append([f"H{n + 1}", f"Header, {len(H[z])} opening{'s' if len(H[z]) > 1 else ''} up to {feet(max(w for w, _ in H[z]), S['spaced'])}", z])
        for w, r in H[z]:
            pl = r["plan"]
            a, b = X(_sq(r, -w / 2 - .12, 0)), X(_sq(r, w / 2 + .12, 0))
            sh.line(a, b, "heavy", BLACK, "dash")
            c = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            out = [_sq(r, 0, t) for t in ((pl["t"] / 2 + .75), -(pl["t"] / 2 + .75))]
            mid = ((B.box[0] + B.box[2]) / 2, (B.box[1] + B.box[3]) / 2)
            ring(X(max(out, key=lambda q: math.dist(q, mid))), f"H{n + 1}")
    beams = {}
    for i, r in B.R.items():
        if i in on and r["kind"] == "beam":
            nm = B.T[r["type"]]["name"]
            t = beams.setdefault(nm, f"B{len(beams) + 1}")
            a, b = X(r["plan"]["a"]), X(r["plan"]["b"])
            sh.line(a, b, 2.6, BLACK, "center")
            ring((a[0] * .82 + b[0] * .18, a[1] * .82 + b[1] * .18), t)
            if [t, "Beam"] not in [q[:2] for q in rows]:
                rows.append([t, "Beam", f"{nm}, {feet(r['q']['length'], S['spaced'])} long"])
    posts = [r for r in B.R.values() if r["kind"] == "column" and any(abs(r["z"][1] - B.R[i]["z"][0]) < .2 for i in on if B.R[i]["kind"] == "beam")]
    for r in posts:
        sh.path([X(q) for q in r["plan"]["poly"]], "medium", fill=BLACK, close=True)
        c = X([sum(p[m] for p in r["plan"]["poly"]) / len(r["plan"]["poly"]) for m in (0, 1)])
        ring((c[0] + 22 * k, c[1] + 11 * k), "C1")
    if posts:
        rows.append(["C1", f"Columns, {len(posts)}", f"{B.T[posts[0]['type']]['name']}, on footings"])
    for _, r, j in J:
        P = lambda a, v: X((a, v) if j["ax"] == 0 else (v, a))
        for c, a, b in j["heads"]:
            for d in (-.09, .09):
                sh.line(P(c + d, a), P(c + d, b), "heavy")
            q = P(c, a + (b - a) * .3)
            into = any(G.inside((c - .5, (a + b) / 2) if j["ax"] == 0 else ((a + b) / 2, c - .5), h) for h in r["plan"]["holes"])      # the opening is on that side: use the other
            ring((q[0] + (18 * k if into else -18 * k if j["ax"] == 0 else 0), q[1] - (0 if j["ax"] == 0 else 12 * k)), "FH")
        for v, a, b in j["trim"]:
            ring(P(a + (b - a) * .28, v), "DJ")
        for a, b, vs in j["bays"]:                                    # one label for each bay: what, how far apart, how long
            if b - a < 3 or vs[-1] - vs[0] < 3:
                continue
            want = vs[0] + (vs[-1] - vs[0]) * .36
            for v in [v + .3 for v in sorted(vs[:-1], key=lambda v: abs(v - want))]:
                p, q = P(a + .25, v), P(b - .25, v)
                if j["ax"] == 0:
                    bb = (p[0], p[1] - 26 * k, q[0], p[1] + 8 * k)
                else:
                    bb = (p[0] - 26 * k, q[1], p[0] + 8 * k, p[1])
                if sh.free(bb):
                    break
            sh.line(p, q, "medium")
            for e, d in ((p, 1), (q, -1)):
                ux, uy = ((d, 0) if j["ax"] == 0 else (0, -d))
                sh.path([e, (e[0] + ux * 8 * k - uy * 3.5 * k, e[1] + uy * 8 * k - ux * 3.5 * k), (e[0] + ux * 8 * k + uy * 3.5 * k, e[1] + uy * 8 * k + ux * 3.5 * k)], "thin", fill=BLACK, close=True)
            c = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
            wide = b - a > 11
            t = [f"J1  I-JOISTS AT 16 IN OC" if wide else "J1", f"span {feet(b - a, S['spaced'])}"]
            for n, (tx, bold) in enumerate(zip(t, (True, False))):
                if j["ax"] == 0:
                    sh.text(c[0], c[1] - (21 - 12 * n) * k, tx, S["note"] * .92, bold, anchor="m", box=True)
                else:
                    sh.text(c[0] - (21 - 12 * n) * k, c[1], tx, S["note"] * .92, bold, anchor="m", box=True, rot=90)
    # what the floor stands on, measured across
    fl = [p for _, r, _ in J for p in r["plan"]["poly"]]
    ps = [p for r in B.R.values() if r["kind"] == "wall" and near(r) for p in r["plan"]["poly"] if min(q[0] for q in fl) - 1.5 < p[0] < max(q[0] for q in fl) + 1.5 and min(q[1] for q in fl) - 1.5 < p[1] < max(q[1] for q in fl) + 1.5]
    bx = [f(p[m] for p in ps) for f in (min, max) for m in (0, 1)]
    for ax in (0, 1):
        at = sorted({round((B.E[i]["a"][ax]), 2) for i in on if abs(B.E[i]["a"][ax] - B.E[i]["b"][ax]) < .02})
        at = [v for n, v in enumerate(at) if n == 0 or v - at[n - 1] > 1]
        lo, hi = bx[ax], bx[ax + 2]
        at = [lo] + [v for v in at if lo + 1.5 < v < hi - 1.5] + [hi]
        P = (lambda v: (v, bx[1])) if ax == 0 else (lambda v: (bx[0], v))
        s_ = -1 if ax == 0 else 1
        if len(at) > 2:
            for a, b in zip(at, at[1:]):
                dim(sh, X, P(a), P(b), s_ * 3)
        dim(sh, X, P(lo), P(hi), s_ * (5 if len(at) > 2 else 3))
    framing_marks(sh, X, B, J, on, posts, bx, S)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, sh.title, label)
    bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)
    north(sh, x0 + 520 * k, y1 - 24 * k)
    nx = x1 - nw + 18 * k
    w = x1 - nx
    t = "Every size on this sheet is a placeholder for pricing and layout. No load was calculated. A licensed engineer or the joist maker sets the real sizes."
    L = sh.wrap(t, w - 16 * k, S["note"])
    hh = (len(L) * S["note"] * 1.32 + 34) * k
    sh.rect(nx, y0, x1, y0 + hh, "heavy")
    sh.text(nx + 8 * k, y0 + 14 * k, "PLACEHOLDER SIZES", S["head"], True)
    sh.para(nx + 8 * k, y0 + 25 * k, t, w - 16 * k)
    y, _ = table(sh, nx, y0 + hh + 16 * k, w, "Framing schedule", ["Mark", "Member", "Size to price with"], rows, [.75, 1.9, 2.6], y1)
    sh.notes(nx, y + 16 * k, w, "Framing notes", ["Gray walls are below this floor and carry its joists. Keep them in line with the walls or beams under them down to the footing.", "Common loads to confirm: 40 lb per SF live load on floors, 30 in sleeping rooms, and 10 to 15 dead load.",
             "Send the joist maker's layout for review before ordering. It governs spacing, hangers, blocking, web stiffeners and holes.", "Do not cut joist flanges. Drill webs only where the maker's chart allows.", "Double the joists under partitions that run with them, and block under partitions that carry load.",
             *(["Posts at the ends of each beam run down to the foundation."] if beams else []), "Headers have the jack studs and hangers the engineer calls for. Wall bracing, hold-downs and straps are not drawn."], bottom=y1)


# ---------------------------------------------------------------- tables
def table(sh, x, y, width, title, cols, rows, weights, bottom, size=None):
    """A ruled table. Returns where it ended and the rows left over."""
    k, S = sh.k, sh.S
    size = size or S["note"]
    rh = size * k * 1.75
    sh.text(x, y + S["head"] * k * .5, title.upper(), S["head"], True)
    y += S["head"] * k * 1.35
    tot = sum(weights)
    xs = [x]
    for w in weights:
        xs.append(xs[-1] + width * w / tot)
    y0 = y
    sh.rect(x, y, x + width, y + rh, "thin", fill=PALE)

    def row(vals, y, bold=False):
        h = 1
        cells = []
        for j, v in enumerate(vals):
            L = sh.wrap(str(v), xs[j + 1] - xs[j] - 7 * k, size, bold) or [""]
            cells.append(L)
            h = max(h, len(L))
        hh = rh + (h - 1) * size * k * 1.2
        return cells, hh
    cells, hh = row(cols, y, True)
    sh.rect(x, y, x + width, y + hh, "thin", fill=PALE)
    for j, L in enumerate(cells):
        for q, t in enumerate(L):
            sh.text(xs[j] + 4 * k, y + rh / 2 + q * size * k * 1.2, t, size, True)
    y += hh
    left = []
    for n, r in enumerate(rows):
        cells, hh = row(r, y)
        if y + hh > bottom:
            left = rows[n:]
            break
        for j, L in enumerate(cells):
            for q, t in enumerate(L):
                sh.text(xs[j] + 4 * k, y + rh / 2 + q * size * k * 1.2, t, size)
        y += hh
        sh.line((x, y), (x + width, y), "thin", LIGHT)
    for v in xs[1:-1]:
        sh.line((v, y0), (v, y), "thin", LIGHT)
    sh.rect(x, y0, x + width, y, "medium")
    return y, left


# ---------------------------------------------------------------- notes, in BidLine's words. Keys are the subjects drawlearn counts.
NOTES = [
    ("codes", "All work follows the building, energy, plumbing, mechanical and electrical codes in force at the site. Where a code asks for more than these drawings show, the code governs."),
    ("permits", "The contractor obtains the permits and inspections for the work and keeps the approved drawings on site."),
    ("do_not_scale", "Use the written dimensions. Do not measure lengths off a print; ask if one is missing."),
    ("dim_basis", "Outside dimensions run to the outside face of the wall. Inside strings along the building run to the centers of partitions; strings within a room are clear between finished faces."),
    ("field_verify", "Check dimensions, grades and conditions at the site before ordering or building, and report any difference."),
    ("discrepancy", "If two drawings disagree, or a drawing disagrees with the site, stop that part of the work and get a written answer."),
    ("coordinate", "Each trade checks its work against the others before roughing in: ducts, pipes, lights and framing share the same spaces."),
    ("manufacturer", "Install products the way their makers' written instructions say, with the parts they call for."),
    ("blocking", "Put solid backing in the walls for cabinets, grab bars, towel bars, handrails, shelves and wall-hung fixtures before the board goes on."),
    ("insulation", "Insulate walls, ceilings and slab edges to the energy code for the site's climate zone, and seal the air barrier at every hole and joint."),
    ("smoke_alarm", "Smoke alarms: one in each sleeping room, one outside the sleeping rooms and one on every floor, basement included, wired together with battery backup. Carbon monoxide alarms outside the sleeping rooms where fuel is burned or a garage is attached."),
    ("egress_window", "Each sleeping room has a window or door to the outside that is large and low enough to get out of. Confirm the clear opening of the window actually bought."),
    ("safety_glass", "Use tempered glass next to doors, at tubs and showers, and in low, large panes as the code requires."),
    ("gfci", "Receptacles in baths, kitchen, laundry, garage and outdoors have ground-fault protection; living and sleeping rooms have arc-fault protection."),
    ("moisture_gyp", "Use moisture-resistant board in baths, and cement or fiber-cement board behind tile at tubs and showers."),
    ("firestop", "Fill holes for pipes and wires at plates and between floors with a material listed for it."),
    ("protect", "Protect finished work and stored materials from weather and damage until the owner accepts them."),
    ("clean", "Leave the site clean each day and the building ready to move into at the end."),
    ("patch", "Repair and refinish anything the work disturbs so that it matches what is beside it."),
    ("submittals", "Send truss drawings, window sizes and equipment sheets for review before ordering."),
    ("hazard", "If lead, asbestos or another hazard is suspected in existing materials, stop and have it tested."),
    ("accessible", "Confirm with the building official whether accessible or adaptable features are required."),
    ("warranty", "The contractor corrects faulty work for one year after the owner accepts it, and hands over product warranties."),
]
GARAGE_NOTE = "The wall and ceiling between the garage and the house get at least 1/2 in gypsum board on the garage side (5/8 in Type X on the ceiling under habitable rooms; New Jersey lists two layers there and one on the walls), and the door between them is solid or 20-minute rated."
ABBR = [("AFF", "above finished floor"), ("AH", "air handler"), ("CLG", "ceiling"), ("DW", "dishwasher"), ("F", "gas furnace"), ("GM", "gas meter"), ("GWB", "gypsum wallboard"), ("LP", "load center"), ("OC", "on center"), ("REF", "refrigerator"), ("SF", "square feet"), ("TYP", "typical"), ("UNO", "unless noted otherwise"), ("WH", "water heater"), ("WP", "weatherproof")]


def note_list(H, off=(), garage=False, house=True):
    """The general notes for a set, in the order of how often the learned sets cover each subject."""
    use = H.get("subjects") or {}
    floor = {"codes", "do_not_scale", "dim_basis", "field_verify", "discrepancy"} | ({"smoke_alarm", "egress_window", "gfci", "safety_glass", "insulation"} if house else set())
    skip = {"patch", "hazard", "warranty", "accessible"} if house else {"smoke_alarm", "egress_window"}
    out = [(k, t) for k, t in NOTES if k not in off and (k in floor or use.get(k, 0) >= .08 and k not in skip)]
    head = {"codes": 9, "permits": 8, "do_not_scale": 7, "dim_basis": 6, "field_verify": 5, "discrepancy": 4}
    out.sort(key=lambda q: -(head.get(q[0], 0) or use.get(q[0], 0)))
    if garage and "garage" not in off:
        out.append(("garage", GARAGE_NOTE))
    return out


# ---------------------------------------------------------------- the sheets
def cover(sh, B, S, info):
    k = sh.k
    x0, y0, x1, y1 = sh.area
    w = x1 - x0
    y = sh.para(x0, y0 + 6 * k, S["project"], w * .62, 40, True, 1.15)
    for t in S["lines"]:
        y = sh.para(x0, y + 4 * k, t, w * .6, 14, color=MID)
    y = max(y + 16 * k, y0 + 92 * k)
    sh.line((x0, y), (x1, y), "heavy")
    top = y + 14 * k
    c1, c2 = x0 + w * .36, x0 + w * .69
    gap = 22 * k
    # left: the building from the street, sheet index
    ew, eh = c1 - x0 - gap, (y1 - top) * .34
    left, right = B.reach(0)
    fw = right - left + 5
    mine = {i for i, r in B.R.items() if B.E[i].get("deck") and r["kind"] in ("stair", "floor", "column", "railing")}      # a walkway or a porch drawn by a person
    s = min(ew / fw, eh / (B.top - B.grade + 2.5)) / 72
    eh = (B.top - B.grade + 1.5) * s * 72
    V = Look(B, "+y", keep=lambda i, r: r["kind"] == "roof" or i in B.ext or i in mine or B.below and r["z"][1] > B.grade and (r["kind"] == "stair" and r["z"][0] < B.base - .5 or r["kind"] in ("wall", "floor") and "oncrete" in B.T[r["type"]]["name"]) or r["kind"] in ("door", "window") and B.E[i]["host"] in B.ext)
    X = View(sh, s, x0 + ew / 2 - (left + right) / 2 * s * 72, top + eh - 10 * k + B.grade * s * 72)
    for a, b in V.stripes([i for i in V.name if B.R[i]["kind"] == "roof"], .7, B.top):
        sh.line(X(a), X(b), 0.18, LIGHT)
    for i, (a, b) in V.edges():
        if max(a[1], b[1]) > B.grade and not (B.R[i]["kind"] == "wall" and abs(a[1] - b[1]) < .02 and any(abs(a[1] - l["elev"]) < .02 for l in B.main[1:])):
            a, b = _surface(a, b, B.grade)
            sh.line(X(a), X(b), "medium" if B.R[i]["kind"] in ("wall", "roof") else "thin")
    sh.line(X((left - 1.5, B.grade)), X((right + 1.5, B.grade)), "heavy")
    y = top + eh + 14 * k
    y, _ = table(sh, x0, y, ew, "Sheet index", ["Sheet", "Title"], [[n, t] for n, t in S["titles"]], [1, 3.4], y1)
    rooms = [(B.E[i]["name"], r["q"]["area"]) for l in B.floors for i, r in B.rooms(l)]
    data = info["data"]
    y += 18 * k
    y, _ = table(sh, x0, y, ew, "Building data", ["Item", "Drawn as"], data, [1.5, 2.4], y1)
    # middle: general notes; right: the rest of them, symbols, abbreviations
    nw = c2 - c1 - gap
    y, rest, n = sh.notes(c1, top, nw, "General notes", [t for _, t in info["notes"]], bottom=y1)
    y2 = top
    if rest:
        y2 += sh.S["head"] * k * 1.35 + 7 * k
        for i, t in enumerate(rest):
            sh.text(c2, y2 + S["note"] * k * .5, f"{n + i + 1}.", S["note"])
            y2 = sh.para(c2 + 20 * k, y2, t, x1 - c2 - 20 * k) + 3.5 * k
        y2 += 14 * k
    sh.text(c2, y2 + S["head"] * k * .5, "SYMBOLS", S["head"], True)
    y2 += S["head"] * k * 1.35
    sh.line((c2, y2), (x1, y2), "medium")
    y2 += 20 * k
    cx = c2 + 22 * k

    def sym(t):
        nonlocal y2
        sh.text(c2 + 56 * k, y2, t)
        y2 += 27 * k
    sh.circle((cx, y2), 9 * k, "thin")
    sh.text(cx, y2, "01", 8, anchor="m")
    sym("Door number, see door schedule")
    sh.path([(cx + 10 * k * math.cos(q), y2 + 10 * k * math.sin(q)) for q in np.arange(6) * math.pi / 3], "thin", close=True)
    sh.text(cx, y2, "A", 8, anchor="m")
    sym("Window type, see window schedule")
    cutmark(sh, (cx - 4 * k, y2), "A", S["cut_sheet"], (1, 0), k)
    sym("Building section and the sheet it is on")
    sh.circle((cx, y2), 11 * k, "medium")
    sh.text(cx, y2, "1", 11, True, anchor="m")
    sym("View number, under each drawing")
    sh.line((cx - 18 * k, y2), (cx + 16 * k, y2), "thin", BLACK, "center")
    sh.path([(cx + 16 * k, y2), (cx + 22 * k, y2 - 5 * k), (cx + 28 * k, y2), (cx + 22 * k, y2 + 5 * k)], "thin", fill=BLACK, close=True)
    sym("Height above finished floor")
    y2 += 4 * k
    table(sh, c2, y2, x1 - c2, "Abbreviations", ["Short", "Means"], S["abbr"], [1, 3], y1)


def cutmark(sh, c, letter, sheet, d, k):
    """The end of a section line: a ring with its letter and sheet, and a wedge for the way it looks."""
    r = 13 * k
    n = (-d[1], d[0])
    sh.path([(c[0] + n[0] * r * 1.35, c[1] + n[1] * r * 1.35), (c[0] + d[0] * r * 1.65, c[1] + d[1] * r * 1.65), (c[0] - n[0] * r * 1.35, c[1] - n[1] * r * 1.35)], "thin", fill=BLACK, close=True)
    sh.circle(c, r, "medium", fill=WHITE)
    sh.line((c[0] - r, c[1]), (c[0] + r, c[1]), "thin")
    sh.text(c[0], c[1] - r * .45, letter, 9, True, anchor="m")
    sh.text(c[0], c[1] + r * .42, sheet, 6, anchor="m")


def plan_box(sh, B, notes_w=0.0, pad=(8.2, 9.6, 8.2, 9.6), box=None, most=None):
    x0, y0, x1, y1 = sh.area
    k = sh.k
    x1 -= notes_w
    y1 -= 44 * k
    b = box or B.box
    w, h = b[2] - b[0] + pad[0] + pad[2], b[3] - b[1] + pad[1] + pad[3]
    s, label = fit(w, h, x1 - x0, y1 - y0, most)
    X = View(sh, s, (x0 + x1) / 2 - ((b[0] - pad[0]) + (b[2] + pad[2])) / 2 * s * 72, (y0 + y1) / 2 + ((b[1] - pad[1]) + (b[3] + pad[3])) / 2 * s * 72)
    return X, label


def climbs(B):
    """The straight stairs between floors, the one from the first floor before the one from the basement."""
    out = [r for r in B.R.values() if r["kind"] == "stair" and r["plan"].get("legs") == 1 and len(r["plan"].get("arrow") or []) == 2 and (r["q"]["height"] > 6 or len(B.floors) < 2)]
    return sorted(out, key=lambda r: (r["z"][0] < B.base - 1, r["z"][0]))


def section_at(B):
    """Where the building section is cut: across the hall and as many rooms as it can, clear of cross walls."""
    x0, y0, x1, y1 = B.box
    l = B.main[0]
    st = next(iter(climbs(B)), None)
    if len(B.floors) > 1 and st and abs(st["plan"]["arrow"][0][0] - st["plan"]["arrow"][1][0]) < .05:
        ends = [p[0] for r in B.R.values() if r["kind"] == "roof" for q in r["plan"].get("ridges") or [] for p in q]
        return st["plan"]["arrow"][0][0] + max((.3, -.3, .7, -.7), key=lambda d: min([abs(st["plan"]["arrow"][0][0] + d - p) for p in ends] + [.6]))      # up the stair, clear of its middle and of the ends of a ridge
    best = (-1, (x0 + x1) / 2)
    big = 0 if drawhard.is_home(B) else max((r["q"]["area"] for _, r in B.rooms(l)), default=0)      # not a home: its largest room matters most
    for j in range(8, 93):
        x = x0 + (x1 - x0) * j / 100
        near = min([abs(e["a"][0] - x) for i, e in B.E.items() if e["kind"] == "wall" and abs(e["a"][0] - e["b"][0]) < .02] or [9])
        if near < 1.4:
            continue
        rooms, main = [], 0
        for i, r in B.rooms(l):
            p = r["plan"]["poly"]
            if any((a[0] - x) * (b[0] - x) < 0 for a, b in zip(p, p[1:] + p[:1])):
                rooms.append(B.E[i]["name"])
                if big:
                    c = (min(q[0] for q in p) + max(q[0] for q in p)) / 2
                    main = max(main, 4 * r["q"]["area"] / big - abs(x - c) / (x1 - x0))
        s = 3 * ("Hall" in rooms) + 2 * any(n.startswith(("Primary", "Bedroom")) for n in rooms) + len(rooms) * .5 + min(near, 3) * .1 + main
        if s > best[0]:
            best = (s, x)
    return best[1]


def cross_at(B):
    """Where a second section runs from side to side: through the most rooms of both floors, clear of walls and closets."""
    x0, y0, x1, y1 = B.box
    best = (-1, (y0 + y1) / 2)
    for j in range(8, 93):
        y = y0 + (y1 - y0) * j / 100
        if min([abs(e["a"][1] - y) for i, e in B.E.items() if e["kind"] == "wall" and abs(e["a"][1] - e["b"][1]) < .02 and B.R[i]["z"][1] > B.base + 2] or [9]) < 1.2:
            continue
        hit = [B.E[i]["name"] for l in B.floors for i, r in B.rooms(l) if len(_across(r["plan"]["poly"], y, 1)) > 1]
        doors = sum(1 for r in B.R.values() if r["kind"] in ("door", "window") and abs(r["plan"]["u"][1]) > .9 and abs(r["plan"]["c"][1] - y) < r["plan"]["w"] / 2 + .2)
        v = len(hit) - .6 * sum(n.startswith("Closet") for n in hit) - .15 * doors + (1.5 if any("arage" in n for n in hit) else 0)
        if v > best[0]:
            best = (v, y)
    return best[1]


def set_data(B, info):
    """The building facts on the cover, read back from the model."""
    l = B.main[0]
    rm = [(B.E[i], r["q"]["area"]) for f in B.floors for i, r in B.rooms(f)]
    garage = sum(a for e, a in rm if "arage" in e.get("name", ""))
    foot = max((r["q"].get("area_gross", r["q"]["area"]) for r in B.R.values() if r["kind"] == "floor"), default=0)
    out_ = lambda l: sum(abs(G.area(q["poly"])) for q in B.sol["shells"] if q["level"] == l["id"])
    if B.below or len(B.main) > 1 and any(r["kind"] == "beam" for r in B.R.values()):
        foot = out_(l)
    beds = sum(e.get("name", "").startswith(("Bedroom", "Primary bed")) for e, _ in rm)
    baths = sum(e.get("name", "").startswith("Bath") for e, _ in rm)
    more = [n for n in ("bedroom", "bath") if any(e.get("name") == f"Basement {n}" for e, _ in rm)]
    x0, y0, x1, y1 = B.box
    rf = next((e for e in B.m["els"] if e["kind"] == "roof"), None)
    w = next(iter(sorted(B.own)), None)
    data = [["Outside size", f"{feet(x1 - x0)} x {feet(y1 - y0)}"], ["Stories", str(len(B.main)) + (" and a basement" if B.below else "")], ["Footprint", f"{foot:,.0f} SF"]]
    if garage:
        gx = [p for e, a in rm if "arage" in e.get("name", "") for p in B.R[e["id"]]["plan"]["poly"]]
        gw = max(p[0] for p in gx) - min(p[0] for p in gx) + .75
        if len(B.main) < 2:
            data += [["House, outside faces", f"{foot - gw * (y1 - y0):,.0f} SF"]]
        data += [["Garage", f"{garage:,.0f} SF inside"]]
    if len(B.main) > 1:                                               # each floor by the outside of its walls, without the garage
        areas = [(l["name"], out_(l)) for l in B.main]
        if garage:
            t_ = B.T[B.E[min(B.ext)]["type"]]["thick"] / 12
            areas[0] = (areas[0][0], areas[0][1] - (max(p[1] for p in gx) - min(p[1] for p in gx) + 2 * t_) * (max(p[0] for p in gx) - min(p[0] for p in gx) + t_))
        if all(a > 50 for _, a in areas):
            data[2:2] = [[n, f"{a:,.0f} SF"] for n, a in areas] + [[("House, " if drawhard.is_home(B) else "Building, ") + ("both floors" if len(areas) == 2 else "all floors"), f"{sum(a for _, a in areas):,.0f} SF"]]
    if B.below:
        done = [(B.E[i], r["q"]["area"]) for i, r in B.rooms(B.below[0]) if B.E[i].get("ceiling")]
        data.append(["Basement", f"{out_(B.below[0]):,.0f} SF, " + (f"{sum(a for e, a in done):,.0f} SF of it finished rooms" if done else "unfinished") + ", not counted above" + ("; opens to the back" if B.falls else "")])
    if beds:
        data.append(["Bedrooms, baths", f"{beds}, {baths}" + (" and a half bath" if any(e.get("name", "").startswith("Half bath") for e, _ in rm) else "") + (f", and a {' and a '.join(more)} in the basement" if more else "")])
    if w:
        data.append(["Outside walls", B.T[B.E[w]["type"]]["name"]])
    if B.party:
        data.append(["Shared walls", "Both sides, one home in the middle of a row" if len({round(B.R[i]["plan"]["poly"][0][0]) for i in B.party}) > 1 else f"{'Left' if min(p[0] for i in B.party for p in B.R[i]['plan']['poly']) < B.box[0] + 1 else 'Right'} side, the home at the end of a row"])
    if drawhomefire.shown(B):
        data.append(["Sprinklers", f"{len(drawhomefire.drawfire.heads_of(B))} heads, laid out by rule, on the house's own water service"])
    if rf:
        p = rf.get("pitch") or B.T[rf["type"]].get("pitch")
        data.append(["Roof", B.T[rf["type"]]["name"] + (f", {p:g} in 12" if p else "")])
    data += [["Use and construction type", "To be confirmed by the reviewer"], ["Wind, snow, seismic, frost depth", "To be set for the site by the engineer"], ["Site", "Assumed lot, no survey" if B.site else "Not drawn: the row shares one" if B.party else "Not drawn: no survey"]]
    return data


def finish_names(B, e):
    f = {c: n for v in bim.library()["finishes"].values() for c, n in v}
    return [f.get(e.get(k) or "", "-") if e.get(k) else "-" for k in ("floor", "base_f", "walls", "ceiling")]


def in_order(mark):
    """A mark as a sort key: D2 before D10."""
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", str(mark))]


def window_kinds(B):
    """The windows of each kind as (mark, type, width, height, sill), ids. Windows that only carry the number BidLine gave them are
    one kind when they are equal, and their mark reads N1 to N12."""
    kinds, run = {}, {}
    for i, r in B.R.items():
        if r["kind"] == "window":
            e = B.E[i]
            sill = e["sill"] if e.get("sill") is not None else B.T[r["type"]].get("sill") or 0
            key = (r["type"], round(r["q"]["width"], 3), round(r["q"]["height"], 3), round(sill, 2))
            (kinds if e.get("mark") else run).setdefault((str(B.marks[i]), *key) if e.get("mark") else key, []).append(i)
    for key, ids in run.items():
        ids.sort(key=lambda i: in_order(B.marks[i]))
        n = [in_order(B.marks[i]) for i in ids]
        out = [[0, 0]]
        for j in range(1, len(n)):
            if len(n[j]) == len(n[j - 1]) == 3 and n[j][0] == n[j - 1][0] and n[j][1] == n[j - 1][1] + 1:
                out[-1][1] = j
            else:
                out.append([j, j])
        m = [str(B.marks[i]) for i in ids]
        kinds[(", ".join(m[a] if a == b else f"{m[a]}, {m[b]}" if b == a + 1 else f"{m[a]} to {m[b]}" for a, b in out), *key)] = ids
    return sorted(kinds.items(), key=lambda q: in_order(q[0][0]))


def schedules(sh, B, S):
    k = sh.k
    x0, y0, x1, y1 = sh.area
    gap = 26 * k
    w1 = (x1 - x0 - gap) * .53
    l0 = B.floors[0]
    where = {}
    for s in B.sol["spaces"]:
        if s["room"]:
            for o in s["open"]:
                where.setdefault(o, []).append(B.E[s["room"]]["name"])
    dr, hw = [], drawhard.sets(B)[1]
    doors = [(str(B.marks[i]), i) for i, r in B.R.items() if r["kind"] == "door"]
    for mk, i in sorted(doors, key=lambda d: in_order(d[0])):
        t, q = B.T[B.R[i]["type"]], B.R[i]["q"]
        nm = t["name"].split(",")[0]
        rooms = where.get(i, [])
        note = "Self-closing, solid or 20-minute rated" if "Garage" in rooms and len(rooms) > 1 and nm.startswith("Insul") else "Tempered glass" if t.get("glass") else "Outside door, threshold and weatherstrip" if len(rooms) < 2 and t.get("leaf") else ""
        dr.append([mk, f"{feet(q['width'])} x {feet(q['height'])}", nm, " / ".join(sorted(rooms)) or "-", "Pair" if t.get("leaf") == 2 else "None" if not t.get("leaf") else "Single", hw.get(i, "-"), note])
    cut = 0 if S.get("hardware") else 1                               # the column goes with the sheet of sets
    y, left = table(sh, x0, y0, w1, "Door schedule", ["No.", "Size", "Type", "Between", "Leaves", "Hdwe.", "Notes"] if not cut else ["No.", "Size", "Type", "Between", "Leaves", "Notes"], dr if not cut else [q[:5] + q[6:] for q in dr], [.7, 1.8, 2.2, 3.1, .9, .85, 2.5] if not cut else [.7, 1.8, 2.2, 3.2, .9, 2.6], y1)
    wr = []
    for (mk, ty, w, h, sill), ids in window_kinds(B):
        rooms = sorted({n for i in ids for n in where.get(i, [])})
        egress = any(n.startswith(("Bedroom", "Primary")) for n in rooms)
        wr.append([mk, len(ids), f"{feet(w)} x {feet(h)}", B.T[ty]["name"].split(",")[0], feet(sill), feet(sill + h), ("In a window well. Confirm the escape opening" if "window well" in B.T[ty]["name"] else "Tempered glass" if "tempered" in B.T[ty]["name"] else "Confirm escape opening in sleeping rooms" if egress else "")])
    y += 20 * k
    y, _ = table(sh, x0, y, w1, "Window schedule", ["Type", "Count", "Size", "Kind", "Sill", "Head", "Notes"], wr, [.7, .8, 1.8, 2, 1, 1, 3], y1)
    if not left:
        drawdetail.types(sh, B, x0, y + 24 * k, x0 + w1, y1)
    x2 = x0 + w1 + gap
    w2 = x1 - x2
    rr = []
    for l in B.floors:
        for i, r in B.rooms(l):
            e = B.E[i]
            rr.append([B.marks[i], e.get("name") or "Room", *finish_names(B, e), feet(r["q"]["height"]), f"{r['q']['area']:,.0f}" if r["q"]["area"] >= 1 else "-"])
    y, _ = table(sh, x2, y0, w2, "Room finish schedule", ["No.", "Room", "Floor", "Base", "Walls", "Ceiling", "Clg. height", "SF"], rr, [.7, 2.1, 1.9, 1.7, 1, 1.5, 1.2, .8], y1)
    fx = {}
    for i, r in B.R.items():
        t = B.T.get(r.get("type"))
        if r["kind"] == "item" and t.get("sys") not in ("Lighting", "Power", "Life safety"):
            fx[t["name"]] = fx.get(t["name"], 0) + 1
    if fx:
        y, _ = table(sh, x2, y + 20 * k, w2, "Fixtures and equipment", ["Item", "Count", "Maker and model"], [[n, c, "Owner to choose"] for n, c in sorted(fx.items())], [3, .8, 2], y1)
    return left


ESYM = {"DG-RECEP": "r", "DG-GFCI": "g", "DG-SW": "s", "DG-LIGHT": "l", "DG-WLIGHT": "w", "DG-SMOKE": "a", "DG-SMCO": "c", "DG-FAN": "f", "DG-PANEL": "p", "DG-240": "v", "DG-HEAT": "b", "DG-APPL": "q", "I-RECEP": "r", "I-SWITCH": "s", "I-DOWN": "l", "I-TROFFER": "t", "I-PANEL": "p", "I-FADEV": "a"}
ETEXT = {"r": "Receptacle, 15 or 20 A duplex", "g": "Receptacle with ground-fault protection; weatherproof cover outdoors", "s": "Switch, 48 in above the floor", "l": "Ceiling light", "w": "Wall light", "a": "Smoke alarm, wired together, battery backup", "c": "Smoke and carbon monoxide alarm", "f": "Bath exhaust fan, ducted outside", "p": "Load center", "v": "240 V outlet or disconnect on its own circuit", "b": "Electric baseboard heater, 4 ft, with its wiring", "q": "Appliance connection, 120 V, on its own circuit", "t": "Ceiling light, 2 x 4"}


def esym(sh, c, kind, rot=0.0, k=1.0):
    """Electrical symbols, in BidLine's drawing of the usual shapes."""
    r = 5.6 * k
    u = (math.cos(rot), -math.sin(rot))
    n = (-u[1], u[0])
    if kind in ("r", "g"):
        sh.circle(c, r, "thin", fill=WHITE)
        for d in (-.4, .4):
            sh.line((c[0] + u[0] * r * d - n[0] * r * 1.6, c[1] + u[1] * r * d - n[1] * r * 1.6), (c[0] + u[0] * r * d + n[0] * r * 1.6, c[1] + u[1] * r * d + n[1] * r * 1.6), "thin")
        if kind == "g":
            sh.text(c[0] + 8.5 * k, c[1] - 7.5 * k, "G", 6.5, True, anchor="m", take=False)
    elif kind == "b":
        sh.path([(c[0] + u[0] * r * a - n[0] * r * .5 * b, c[1] + u[1] * r * a - n[1] * r * .5 * b) for a, b in ((-1.7, -1), (1.7, -1), (1.7, 1), (-1.7, 1))], "medium", fill=WHITE, close=True)
        sh.text(c[0], c[1], "H", 5.5, True, anchor="m", take=False)
    elif kind in ("v", "q"):
        sh.circle(c, r * 1.15, "medium" if kind == "v" else "thin", fill=WHITE)
        sh.text(c[0], c[1], "240" if kind == "v" else "A", 5.5 if kind == "v" else 7.5, True, anchor="m", take=False)
    elif kind == "s":
        sh.text(c[0], c[1], "S", 11, True, anchor="m", take=False)
    elif kind == "l":
        sh.circle(c, r * 1.25, "medium", fill=WHITE)
        for a in (math.pi / 4, 3 * math.pi / 4):
            sh.line((c[0] - r * 1.25 * math.cos(a), c[1] - r * 1.25 * math.sin(a)), (c[0] + r * 1.25 * math.cos(a), c[1] + r * 1.25 * math.sin(a)), "thin")
    elif kind == "w":
        sh.circle(c, r, "medium", fill=WHITE)
        sh.line((c[0] - n[0] * r, c[1] - n[1] * r), (c[0] + n[0] * r, c[1] + n[1] * r), "medium")
    elif kind in ("a", "c"):
        q = 8 * k
        sh.rect(c[0] - q, c[1] - q * .75, c[0] + q, c[1] + q * .75, "thin", fill=WHITE)
        sh.text(c[0], c[1], "SA" if kind == "a" else "SC", 7, True, anchor="m", take=False)
    elif kind == "f":
        q = 7 * k
        sh.rect(c[0] - q, c[1] - q, c[0] + q, c[1] + q, "thin", fill=WHITE)
        sh.text(c[0], c[1], "F", 8, True, anchor="m", take=False)
    elif kind == "p":
        sh.path([(c[0] - u[0] * 11 * k - n[0] * 3 * k, c[1] - u[1] * 11 * k - n[1] * 3 * k), (c[0] + u[0] * 11 * k - n[0] * 3 * k, c[1] + u[1] * 11 * k - n[1] * 3 * k), (c[0] + u[0] * 11 * k + n[0] * 3 * k, c[1] + u[1] * 11 * k + n[1] * 3 * k), (c[0] - u[0] * 11 * k + n[0] * 3 * k, c[1] - u[1] * 11 * k + n[1] * 3 * k)], "thin", fill=BLACK, close=True)
    elif kind == "t":
        sh.rect(c[0] - 14 * k, c[1] - 7 * k, c[0] + 14 * k, c[1] + 7 * k, "thin", fill=WHITE)


def sheet_settings(H, info, B, names, opts=None):
    """Page size, lettering and line weights for this set, from the learned habits."""
    opts = opts or {}
    plan_s = H.get("plan_scale") or .25
    w, h = B.box[2] - B.box[0] + 17.2, B.box[3] - B.box[1] + 17.2
    pick = opts.get("size") if opts.get("size") in SIZES else None
    if not pick:                                                      # the smallest usual sheet the floor plan fits at the learned scale
        order = ["36x24", "42x30", "48x36"]
        pick = next((n for n in order if w * plan_s <= SIZES[n][0] * .895 - 1.6 - 5.0 and h * plan_s <= SIZES[n][1] - 2.4), order[1])
    W, HH = SIZES[pick]
    k = min(1.0, W / 34) if W < 34 else 1.0
    return {"w": W, "h": HH, "k": k, "strip": W * H.get("strip_share", .095), "note": H.get("note_pt", 9.6), "head": H.get("head_pt", 14.5), "number": H.get("number_pt", 50), "dim": max(8.0, H.get("note_pt", 9.6) * .95), "small": H.get("note_pt", 9.6) * .82,
            "pen": {q: v * max(k, .55) for q, v in (H.get("pen") or {"thin": .4, "medium": .75, "heavy": 1.4}).items()}, "spaced": bool(H.get("spaced")), "project": info["project"], "lines": info["lines"], "date": info.get("date") or dt.date.today().isoformat(),
            "file": info.get("file") or "", "index": [n for n, _ in names], "titles": names, "plan_scale": plan_s, "size": pick}


def pdf(m, H, info, opts=None):
    """The set as PDF bytes, and what is on it. info: project, lines, data, off (sheet and note keys left out)."""
    import pymupdf
    opts = opts or {}
    import drawold
    whole, m = m, drawold.after(m)                                    # what comes out has a sheet of its own; the others show the finished building
    B = Building(m)
    if not B.floors:
        raise ValueError("Draw or generate a building first: the model has no walls.")
    import fitsheets
    fit_out = fitsheets.fitout.is_fitout(m)
    house = any(B.E[i].get("name", "").startswith(("Bedroom", "Primary bed")) for l in B.floors for i, _ in B.rooms(l))
    garage = any("arage" in B.E[i].get("name", "") for l in B.floors for i, _ in B.rooms(l))
    has = lambda kd: any(r["kind"] == kd for r in B.R.values())
    elec = [(i, r) for i, r in B.R.items() if r["kind"] == "item" and r["type"] in ESYM]
    want = []
    for no, title, key in fitsheets.SHEETS if fit_out else SHEETS:
        if key in (opts.get("off") or []) and key != "cover":
            continue
        if key == "demo":
            old = Building(whole) if whole is not m else None
            on = [l for l in old.floors if any(r.get("ph") == "demo" and r["level"] == l["id"] for r in old.R.values())] if old else []
            want += [(no, title, "demo", l) for l in on] if len(on) < 2 else [(f"D-1{j:02d}", f"{l['name']} demolition plan", "demo", l) for j, l in enumerate(on, 1)]
            continue
        if key in ("fireplan", "firesched") and not fitsheets.drawfire.pipes(B):
            continue
        if key == "roof" and not has("roof") or key == "foundation" and not has("footing") or key == "electrical" and not elec:
            continue
        if key == "plan" and len(B.floors) > 1:
            want += [(f"A-1{j:02d}", f"{l['name']} plan", "plan", l) for j, l in enumerate(B.floors, 1 - len(B.below))]
            continue
        if key == "roof" and len(B.floors) > 1:
            no = f"A-1{len(B.main) + 1:02d}"
        if key == "electrical" and len(B.floors) > 1:
            on = [l for l in B.floors if any(r["level"] == l["id"] for _, r in elec)]
            want += [(f"E-1{j:02d}", f"{l['name']} electrical plan", "electrical", l) for j, l in enumerate(on, 1 - len(B.below))]
            continue
        if key in ("plumbing", "riser") and not drawmep.pipes(B) or key == "panel" and not any(B.T[r["type"]]["id"] in ("DG-PANEL", "I-PANEL") for _, r in elec):
            continue
        if key == "plumbing" and len(B.floors) > 1:
            on = [l for l in B.floors if drawmep.pipes(B, l["id"])]
            want += [(f"P-1{j + 1 - len(B.below):02d}", f"{l['name']} plumbing plan", "plumbing", l) for j, l in enumerate(B.floors) if l in on]
            continue
        if key in ("air", "airsched") and not drawmep.drawair.runs(B):
            continue
        if key == "air" and len(B.floors) > 1:
            on = [l for l in B.floors if drawmep.drawair.on(B, l)]
            want += [(f"M-1{j + 1 - len(B.below):02d}", f"{l['name']} heating and cooling plan", "air", l) for j, l in enumerate(B.floors) if l in on]
            continue
        if key == "framing":
            on = [l for l in B.floors if framed(B, l)]
            want += [(f"S-1{j:02d}", f"{l['name']} framing plan", "framing", l) for j, l in enumerate(on, 2)]
            continue
        if key == "grading" and not B.land:
            continue
        if key == "site" and not any(r["type"] == drawsite.TAG + "LAWN" for r in B.site.values()):
            continue
        if key == "roofframe":
            if not drawroof.shown(B):
                continue
            no = f"S-1{2 + sum(q[2] == 'framing' for q in want):02d}"
        if key == "section" and not any(B.T[e["type"]].get("pitch") or e.get("pitch") for e in B.m["els"] if e["kind"] == "roof"):
            title = "Building section"
        want.append((no, title, key, B.main[0]))
    off = opts.get("off") or []
    if drawmodel.has_ground(B) and "msite" not in off and not any(q[2] == "site" for q in want):       # the ground drawn in the modeler
        j = max(j for j, q in enumerate(want) if q[0].startswith("G")) + 1
        want.insert(j, ("C-101", "Site plan", "msite", B.main[0]))
    laid = [l for l in drawmodel.frame_levels(B) if "mframe" not in off and not any(q[2] == "framing" and q[3] is l for q in want)]
    if laid:                                                          # joists and beams laid out in the modeler
        used = {q[0] for q in want}
        nos = [n for n in (f"S-1{j:02d}" for j in range(2, 60)) if n not in used]
        j = max([j for j, q in enumerate(want) if q[0].startswith("S")] or [max(j for j, q in enumerate(want) if q[0][0] in "GCDA")]) + 1
        want[j:j] = [(nos[n], f"{l['name']} framing plan", "mframe", l) for n, l in enumerate(laid)]
    if drawmodel.alts(B) and "alts" not in off:
        no_ = next(n for n in ("G-002", "G-003", "G-004") if n not in {q[0] for q in want})
        j = max(j for j, q in enumerate(want) if q[0].startswith("G")) + 1
        want.insert(j, (no_, "Alternates", "alts", B.main[0]))
    own = drawmodel.own_pages(B, info) if "own" not in off else []
    want += [(f"X-1{n:02d}", page[0][:60] or "Sheet", "own", page) for n, page in enumerate(own, 1)]
    tall = len(B.floors) > 1 and not fit_out and any(q[2] == "section" for q in want)
    if tall:                                                          # sections both ways, and a sheet of their details
        j = next(j for j, q in enumerate(want) if q[2] == "section")
        want[j:j + 1] = [(want[j][0], "Building sections", "section", B.floors[0])]
        steps = climbs(B)
        if steps or any(e["kind"] == "roof" and B.T[e["type"]].get("pitch") for e in B.m["els"]):
            want.insert(j + 1, ("A-302", "Wall and stair sections" if steps else "Wall section", "details", B.floors[0]))
    if not house and not fit_out and "wallsec" not in off and drawdetail.flat_has(B) and any(q[2] == "section" for q in want):
        no_ = next(n for n in ("A-302", "A-303", "A-304") if n not in {q[0] for q in want})
        j = max(j for j, q in enumerate(want) if q[0].startswith("A-3")) + 1
        want.insert(j, (no_, "Wall section", "wallsec", B.floors[0]))
    if not house and not fit_out and "mexits" not in off and drawexit.has(B):
        no_ = next(n for n in ("G-002", "G-003", "G-004", "G-005") if n not in {q[0] for q in want})
        j = max(j for j, q in enumerate(want) if q[0].startswith("G")) + 1
        want.insert(j, (no_, "Exits and occupants", "mexits", B.floors[0]))
    if not fit_out and "review" not in off and drawnotes.has(B):
        no_ = next(n for n in ("G-002", "G-003", "G-004", "G-005") if n not in {q[0] for q in want})
        j = max(j for j, q in enumerate(want) if q[0].startswith("G")) + 1
        want.insert(j, (no_, "Notes for the engineer and the energy review", "review", B.floors[0]))
    if "inside" not in off and drawinside.has(B) and any(q[0].startswith(("A-3", "A-2")) for q in want):
        no_ = next(n for n in ("A-401", "A-402", "A-403") if n not in {q[0] for q in want})
        j = max(j for j, q in enumerate(want) if q[0].startswith(("A-2", "A-3", "A-4"))) + 1
        want.insert(j, (no_, "Kitchen and bath walls" if house else "Cabinet walls", "inside", B.floors[0]))
    if house and not fit_out and "typdet" not in off and drawdetail.has(B) and any(q[0].startswith("A-3") for q in want):
        j = max(j for j, q in enumerate(want) if q[0].startswith(("A-3", "A-4"))) + 1
        want.insert(j, ("A-501", "Typical details", "typdet", B.floors[0]))
    if fit_out and "typdet" not in off and drawdetail.fit_has(B) and any(q[0].startswith("A-4") or q[0].startswith("A-2") for q in want):
        j = max(j for j, q in enumerate(want) if q[0].startswith(("A-2", "A-4"))) + 1
        want.insert(j, ("A-501", "Partition and door details", "typdet", B.floors[0]))
    free = lambda *nos: next(n for n in nos if n not in {q[0] for q in want})
    after = lambda *pre: max([j for j, q in enumerate(want) if q[0].startswith(pre)] or [max(j for j, q in enumerate(want) if q[0][0] in "GCDA")]) + 1
    if fit_out and "whole" not in off and drawwhole.of(B, info):
        want.insert(after("A-2", "A-1"), (free("A-202", "A-203"), "The whole building", "whole", B.floors[0]))
    if fit_out and "counter" not in off and drawcounter.has(B):
        want.insert(after("A-2", "A-4"), (free("A-402", "A-403", "A-404"), "Order counter" if drawkitchen.has(B) else "Sales counter" if any("eception" not in q["name"] for q in drawcounter.counters(B)) else "Reception desk", "counter", B.floors[0]))
    if "exam" not in off and drawclinic.has(B):
        want.insert(after("A-2", "A-4"), (free("A-402", "A-403", "A-404", "A-405"), "Exam rooms", "exam", B.main[0]))
    if not fit_out and not house and "edge" not in off and drawdetail.flat_has(B):
        want.insert(after("A-3", "A-4", "A-5"), (free("A-501", "A-502", "A-503"), "Roof edge details", "edge", B.floors[0]))
    if not fit_out and "stairs" not in off and drawstair.has(B):
        want.insert(after("A-3", "A-4", "A-5"), (free("A-501", "A-502", "A-503"), "Stair details", "stairs", B.floors[0]))
    if not fit_out and "stairplan" not in off:                        # enlarged plans and a section of each stair, before the details
        wells = drawwell.shown(B, B.m.get("use") == "house" or drawhard.is_home(B))
        for n, st in enumerate(wells, 1):
            want.insert(after("A-3", "A-4") if any(q[0].startswith(("A-3", "A-4")) for q in want) else next((j for j, q in enumerate(want) if q[0].startswith("A-5")), len(want)), (free(*(f"A-4{j:02d}" for j in range(1, 20))), "Stair plans and section" if len(wells) < 2 else f"Stair {n} plans and section", "stairplan", st))
    if "gas" not in off and drawgas.has(B):
        want.insert(after("P-") if any(q[0].startswith("P-") for q in want) else len(want), (free("P-602", "P-603"), "Gas piping", "gas", B.floors[0]))
    if not fit_out and drawhomefire.shown(B):                         # sprinklers of a home, a sheet for each floor
        fire_ = [("FP-101" if len(B.floors) < 2 else f"FP-1{j + 1 - len(B.below):02d}", "Sprinkler plan" if len(B.floors) < 2 else f"{l_['name']} sprinkler plan", "homefire", l_) for j, l_ in enumerate(B.floors) if drawhomefire.has_plan(B, l_)] if "homefire" not in off else []
        want += fire_ + ([("FP-601", "Sprinkler diagram and schedule", "homefiresched", B.main[0])] if "homefiresched" not in off else [])
    if fit_out and drawkitchen.has(B):
        for n_, (title_, key_) in enumerate((("Kitchen equipment plan and schedule", "kitchen"), ("Kitchen hood, roof and air", "hood")), 1):
            if key_ not in off:
                want.insert(after("A-", "K-"), (f"K-10{n_}", title_, key_, B.floors[0]))
    if "hardware" not in off and drawhard.has(B) and any(q[2] == "schedules" for q in want):
        want.insert(after("A-6"), (free("A-602", "A-603"), "Door hardware sets", "hardware", B.floors[0]))
    S_hard = any(q[2] == "hardware" for q in want)
    names = [(n, t) for n, t, _, _ in want]
    S = sheet_settings(H, info, B, names, opts)
    info = {**info, "data": fitsheets.data(B, info) if fit_out else set_data(B, info), "notes": fitsheets.notes(H, opts.get("notes_off") or [], bool(fitsheets.drawfire.heads_of(B))) if fit_out else note_list(H, opts.get("notes_off") or [], garage, house)}
    if opts.get("own_notes"):
        info["notes"] += [("own", str(t)[:400]) for t in opts["own_notes"][:20]]
    doc = pymupdf.open()
    at = fitsheets.cut_at(B) if fit_out else section_at(B)
    cross = cross_at(B) if tall else None
    S["cut_sheet"] = next((n for n, _, q, _ in want if q in ("section", "storefront")), "A-301")
    S["abbr"] = (sorted(fitsheets.ABBR + fitsheets.FOOD_ABBR) if drawkitchen.has(B) else sorted(fitsheets.ABBR + [("CFM", "cubic feet of air a minute"), ("RTU", "rooftop unit")]) if clinic.is_one(B.m) else fitsheets.ABBR) if fit_out else [q for q in ABBR if q[0] not in (("AH",) if drawgas.has(B) else ("F", "GM"))]
    S["hardware"] = S_hard
    S["panel_sheet"] = next((n for n, _, q, _ in want if q == "panel"), None)
    S["detail_sheet"] = next((n for n, _, q, _ in want if q == "typdet" and not fit_out), None)
    views = {}
    for no, title, key, l in want:
        sh = Sheet(doc, S, no, title)
        k = sh.k
        x0, y0, x1, y1 = sh.area
        if key == "cover":
            cover(sh, B, S, info)
        elif key == "mexits":
            drawexit.sheet(sh, B, S, info, l)
        elif key in ("hardware", "stairs", "edge", "counter", "stairplan", "whole", "exam"):
            {"exam": drawclinic.sheet, "whole": drawwhole.sheet, "stairplan": drawwell.sheet, "hardware": drawhard.sheet, "stairs": drawstair.sheet, "edge": drawstair.edge_sheet, "counter": drawcounter.sheet}[key](sh, B, S, info, l)
            views[key] = ""
        elif key == "wallsec":
            drawdetail.flat_sheet(sh, B, S, info, l)
            views[key] = ""
        elif key == "review":
            drawnotes.sheet(sh, B, S, info, l, house or B.m.get("use") == "house")
            views[key] = ""
        elif key == "inside":
            drawinside.sheet(sh, B, S, info, l)
            views[key] = ""
        elif key == "typdet":
            (drawdetail.fit_sheet if fit_out else drawdetail.sheet)(sh, B, S, info, l)
            views[key] = drawdetail.LABEL
        elif key in ("msite", "mframe", "alts", "own"):
            {"msite": drawmodel.site_sheet, "mframe": drawmodel.frame_sheet, "alts": drawmodel.alts_sheet, "own": drawmodel.own_sheet}[key](sh, B, S, info, l)
            views[key] = ""
        elif key == "demo":
            drawold.plan(sh, old, S, info, l)
            views[key] = ""
        elif key in drawkitchen.KEYS:
            drawkitchen.KEYS[key](sh, B, S, info, l)
            views[key] = ""
        elif key in drawhomefire.KEYS:
            drawhomefire.KEYS[key](sh, B, S, info, l)
            views[key] = ""
        elif key in drawgas.KEYS:
            drawgas.KEYS[key](sh, B, S, info, l)
        elif key in drawmep.KEYS:
            drawmep.KEYS[key](sh, B, S, info, l)
            views[key] = ""
        elif key in fitsheets.KEYS:
            fitsheets.draw(sh, key, B, S, info, l)
            views[key] = ""
        elif key == "plan":
            nw = 300 * k
            past, own = stoops(B, l), clear(B, l)
            X, label = plan_box(sh, B, nw, pads(B, l, (8.2 + own.get("left", 0), 9.6 + past.get("bottom", 0), 8.2 + own.get("right", 0), 9.6 + past.get("top", 0))), most=S["plan_scale"])
            shell(sh, X, B, l)
            hand = bim.annotations(B.m, B.sol, l["id"]) or []
            outside_dims(sh, X, B, l, skip=by_hand(B, hand))
            if l in B.below:                                          # before the names, which then step off the beam's dimensions
                import drawbelow
                drawbelow.basement_marks(sh, X, B, l)
            room_names(sh, X, B, l)
            inside_dims(sh, X, B, l)
            drawmodel.curves(sh, X, B, l)
            for n_, _, q_, st in want:                                # where a stair is drawn larger
                if q_ == "stairplan" and l in drawwell._levels(B, st):
                    b = drawwell._box(st[0][1])
                    m_ = X(((b[0] + b[2]) / 2, b[3])), X(((b[0] + b[2]) / 2, b[1])), X(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2))
                    sh.put([(m_[1][0], m_[1][1] + d * k) for d in (9, 18)] + [(m_[0][0], m_[0][1] + d * k) for d in (-7, 14, 24)] + [(m_[1][0], m_[1][1] + d * k) for d in (-12, -24)] + [m_[2]], f"See {n_}", S["small"], bold=True, box=True)
            marks_by_hand(sh, X, hand)
            if any(q[2] in ("section", "storefront") for q in want) and l is B.main[0]:
                b = B.box
                for y, d in ((b[1] - 8.5 - past.get("bottom", 0), 1), (b[3] + 8.5 + past.get("top", 0), -1)):
                    c = X((at, y))
                    cutmark(sh, c, "A", S["cut_sheet"], (-1, 0), k)
                    sh.line((c[0], c[1] - d * 15 * k), (c[0], c[1] - d * 34 * k), "heavy")
                if tall:
                    for x, d in ((b[0] - 8.5 - own.get("left", 0), 1), (b[2] + 8.5 + own.get("right", 0), -1)):
                        c = X((x, cross))
                        cutmark(sh, c, "B", S["cut_sheet"], (0, -1), k)
                        sh.line((c[0] + d * 15 * k, c[1]), (c[0] + d * 34 * k, c[1]), "heavy")
            for i, r in outside(B, l):                                # what a person drew there, by name
                if r["kind"] == "floor" and r["level"] == l["id"]:
                    q, b = r["plan"]["poly"], B.box_on(l)
                    lo, hi = ([f(p[j] for p in q) for j in (0, 1)] for f in (min, max))
                    out_ = max(((lo[0], lo[1], hi[0], min(hi[1], b[1])), (lo[0], max(lo[1], b[3]), hi[0], hi[1]), (lo[0], lo[1], min(hi[0], b[0]), hi[1]), (max(lo[0], b[2]), lo[1], hi[0], hi[1])), key=lambda c: (c[2] - c[0]) * (c[3] - c[1]) if c[2] > c[0] and c[3] > c[1] else 0)
                    if min(out_[2] - out_[0], out_[3] - out_[1]) > 2.5:
                        c = X(((out_[0] + out_[2]) / 2, (out_[1] + out_[3]) / 2))
                        nm = B.T[r["type"]]["name"].split(",")[0].upper()
                        sh.put([(c[0] + e * k, c[1] + d * k) for e in (0, 60, -60, 120, -120) for d in (0, 14, -14)], nm if len(nm) < 26 else "DECK", S["note"], bold=True)
            for r in B.R.values():
                if r["type"] == "DG-DECK" and l is B.main[0]:
                    q = r["plan"]["poly"]
                    c = X(((q[0][0] + q[2][0]) / 2, (q[0][1] + q[2][1]) / 2))
                    sh.put([(c[0], c[1] + d * k) for d in (0, 20, -20, 40)], "DECK", S["note"], bold=True)
            sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, title, label)
            bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)
            north(sh, x0 + 520 * k, y1 - 24 * k)
            views["plan"] = label
            nx = x1 - nw + 18 * k
            wt = B.T[B.E[next(iter(sorted(B.own)))]["type"]]["name"] if B.ext else ""
            it = sorted({B.T[r["type"]]["name"] for i, r in B.on(l) if r["kind"] == "wall" and i not in B.ext and not B.T[r["type"]].get("ext") and r["z"][0] > l["elev"] - .6})
            if l in B.below:
                wt = next(B.T[r["type"]]["name"] for r in B.R.values() if r["kind"] == "wall" and r["level"] == l["id"] and B.T[r["type"]].get("ext"))
            pn = [f"Outside walls: {wt}." if wt else "", *(f"Partitions: {n}." for n in it), *(["Doors stand 4 in off the nearest corner unless a dimension says otherwise."] if info.get("draft") else []), *([] if l in B.below else ["Cabinet lines show the space kept for them. Check sizes against the cabinet order."]),
                  "Dashed lines in an opening mean a cased opening with no door."]
            if fit_out:
                pn = ["Gray walls are existing and stay. Black walls are new.", *pn[1:2], "Shelves, desks and tables show the space kept for them. Check the layout with the vendor.", *(["Counters each have a section 36 in long and no higher than 36 in."] if drawcounter.has(B) or not drawkitchen.has(B) else []), *([f"Exam rooms are drawn larger on sheet {next(q[0] for q in want if q[2] == 'exam')}."] if any(q[2] == "exam" for q in want) else []), *(["The kitchen is drawn larger on sheet K-101. The dashed box there is the hood."] if any(q[2] == "kitchen" for q in want) else []), "Keep aisles and the way to both exits open.", "FE marks and exit signs are on the exits sheet."]
            if B.party:
                pn[1:1] = [("The left and right walls are" if len({round(B.R[i]["plan"]["poly"][0][0]) for i in B.party}) > 1 else f"The {'left' if min(p[0] for i in B.party for p in B.R[i]['plan']['poly']) < B.box[0] + 1 else 'right'} wall is") + (" shared with the next home. No window, pipe, vent or duct goes through." if l not in B.below else " shared with the next home.")]
            if l in B.below and info.get("draft"):
                fin = any(B.E[i].get("ceiling") for i, _ in B.rooms(l))
                pn += [*(["Finished rooms have framed and insulated outside walls, gypsum board ceilings and boxes around the ducts and the beam. The storage and mechanical rooms are left open.", "The bath drains to a sealed pit with a sewage pump, which lifts the water to the house drain. Vent the pit and keep its cover within reach.", "Test for radon and for damp walls before the finishes go in."] if fin else ["The basement is unfinished: bare concrete walls, open ceiling, and lights and outlets for working in it."]),
                       *(["The ground falls to the back, where the basement opens under a deck. The other walls hold back earth. A real survey shows whether the lot falls enough."] if B.falls else ["The window at the back opens into a well with a ladder, so a person can climb out. Keep the way to it clear, and drain the well."]), "Confirm water heater and air handler clearances, and a way to carry them in and out.",
                       "The dash-dot line is the beam overhead, with its columns measured along it. Sizes are on the first floor framing plan.", "Dashed outlines show the house above where it reaches past the basement.", "UP gives the way the stair climbs and its number of risers (R). Dashed treads are above the cut."]
            elif house and info.get("draft"):             # true of the houses BidLine lays out, not of every model
                pn += ["Window heads line up at 6'-10\" above the floor unless the schedule says otherwise.", "Confirm water heater, " + ("furnace" if any(r["type"] == "DG-GMETER" for r in B.R.values()) else "air handler") + " and dryer clearances with the equipment bought.", *(["Attic access: 22 x 30 in clear, in the hall ceiling."] if l is B.floors[-1] else [])]
                if len(B.floors) > 1:
                    pn += ["UP and DN give the way the stair climbs and its number of risers (R). Dashed treads are above the cut."]
                    if B.below and l is B.main[0]:
                        pn += ["The basement stair runs down under the main stair, behind a door " + ("beside the front hall." if any(r["kind"] == "stair" and r["type"] == "DG-S-BASE" and r["q"]["flights"] > 1 for r in B.R.values()) else "at the back of the hall.") if len(B.main) > 1 else "The basement stair runs down behind a door in the back hall."]
                    if any(r["type"] == "DG-F-GARAGE" and r["level"] == l["id"] for r in B.R.values()):
                        pn += ["Fill the floor over the garage with insulation, seal it against fumes, and use two layers of 5/8 in Type X board on the garage ceiling below."]
                    if l is not B.main[0]:
                        pn += ["Railing 36 in high around the stair opening. See the stair section."]
            y, _, _ = sh.notes(nx, y0, x1 - nx, "Plan notes", [t for t in pn if t])
            rows = [[str(B.marks[i]), B.E[i].get("name") or "Room", f"{r['q']['area']:,.0f}" if r["q"]["area"] >= 1 else "-"] for i, r in B.rooms(l)]
            y, _ = table(sh, nx, y + 14 * k, x1 - nx, "Rooms", ["No.", "Room", "SF"], rows, [1, 3.2, .9], y1)
        elif key == "roof":
            nw = 300 * k
            X, label = plan_box(sh, B, nw, (6, 6, 6, 6), B.rbox, S["plan_scale"])
            for i, r in B.R.items():
                if r["kind"] == "wall" and i in B.ext:
                    sh.path([X(q) for q in r["plan"]["poly"]], "thin", LIGHT, dash="dash", close=True)
            drawroof.roof_lines(sh, X, B)
            for i, r in B.R.items():
                if r["kind"] != "roof":
                    continue
                e = B.E[i]
                high = [q["plan"]["poly"] for q in B.R.values() if q["kind"] == "roof" and q["z"][1] > r["z"][1] + 1]
                if not high:
                    sh.path([X(q) for q in r["plan"]["poly"]], "heavy", close=True)
                P = r["plan"]["poly"]
                for a, b, w_ in ([(a, b, "heavy") for a, b in zip(P, P[1:] + P[:1])] if high else []) + [(a, b, "medium") for a, b in r["plan"].get("ridges") or []]:
                    n = max(1, int(math.dist(a, b) / .1)) if high else 1       # what lies under a higher roof is dashed
                    at_ = lambda t: (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                    hid = [any(G.inside(at_((j + .5) / n), h) for h in high) for j in range(n)]
                    j = 0
                    while j < n:
                        e_ = next((m_ for m_ in range(j, n) if hid[m_] != hid[j]), n)
                        sh.line(X(at_(j / n)), X(at_(e_ / n)), "thin" if hid[j] else w_, MID if hid[j] else BLACK, "dash" if hid[j] else None)
                        j = e_
                import bimroof
                lev = next(q["elev"] for q in B.m["levels"] if q["id"] == e["level"])
                f = bimroof.surface(e, B.T[e["type"]], lev + float(e.get("offset") or 0))
                for part, pl in f.faces:                              # a slope arrow down each face
                    g = math.hypot(pl[0], pl[1])
                    if g < .01 or abs(G.area(part)) < 20:
                        continue
                    c = (sum(q[0] for q in part) / len(part), sum(q[1] for q in part) / len(part))
                    d = (-pl[0] / g, -pl[1] / g)
                    if len(B.floors) > 1 and abs(G.area(part)) < 260 and not all(G.inside((c[0] + u, c[1] + v), part) for u in (-2, 2) for v in (-1.6, 1.6)):
                        continue                                      # too narrow to hold an arrow; the other faces show the slope
                    a, b = X((c[0] - d[0] * 1.6, c[1] - d[1] * 1.6)), X((c[0] + d[0] * 1.6, c[1] + d[1] * 1.6))
                    sh.line(a, b, "medium")
                    v = (d[0], -d[1])
                    sh.path([b, (b[0] - v[0] * 9 * k - v[1] * 4 * k, b[1] - v[1] * 9 * k + v[0] * 4 * k), (b[0] - v[0] * 9 * k + v[1] * 4 * k, b[1] - v[1] * 9 * k - v[0] * 4 * k)], "thin", fill=BLACK, close=True)
                    sh.text((a[0] + b[0]) / 2 + (30 * k if abs(d[0]) < .5 else 0), (a[1] + b[1]) / 2 - (12 * k if abs(d[0]) >= .5 else 0), f"{g * 12:g} in 12" if abs(g * 12 - round(g * 12)) < .01 else f"{g * 12:.1f} in 12", anchor="m", box=True)
            spouts, vtr = drawroof.plan_marks(sh, X, B)
            b = B.rbox
            dim(sh, X, (b[0], b[1]), (b[2], b[1]), -3.8)
            dim(sh, X, (b[0], b[1]), (b[0], b[3]), 3.8)
            c = B.box
            if c[0] - b[0] > .2:                                      # the overhangs, and the walls below between them
                dim(sh, X, (b[0], b[3]), (c[0], b[3]), 1.6)
                dim(sh, X, (c[2], b[3]), (b[2], b[3]), 1.6)
                dim(sh, X, (b[0], b[1]), (c[0], b[1]), -2.0)
                dim(sh, X, (c[0], b[1]), (c[2], b[1]), -2.0)
                dim(sh, X, (c[2], b[1]), (b[2], b[1]), -2.0)
            if c[1] - b[1] > .2:
                dim(sh, X, (b[0], b[1]), (b[0], c[1]), 2.0)
                dim(sh, X, (b[0], c[1]), (b[0], c[3]), 2.0)
                dim(sh, X, (b[0], c[3]), (b[0], b[3]), 2.0)
            flat_ = [(a_, b_) for r in B.R.values() if r["kind"] == "roof" for a_, b_ in drawroof.creases(r) if abs(a_[1] - b_[1]) < .05 and abs(a_[0] - b_[0]) > 6]
            if flat_:                                                 # where the main ridge lies between the eaves
                a_, b_ = max(flat_, key=lambda q: abs(q[0][0] - q[1][0]))
                if b[1] + 1 < a_[1] < b[3] - 1:
                    dim(sh, X, (b[2], b[1]), (b[2], a_[1]), -2.0)
                    dim(sh, X, (b[2], a_[1]), (b[2], b[3]), -2.0)
            sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, title, label)
            bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)
            q = {n: sum(r["q"].get(n) or 0 for r in B.R.values() if r["kind"] == "roof") for n in ("area", "plan", "eave", "rake", "ridge", "valley")}
            nx = x1 - nw + 18 * k
            pitched = q["area"] > q["plan"] * 1.005
            pn = ["Dashed lines show the outside walls below."] + (["Trusses are designed and sealed by their maker for the loads at the site. Send the truss drawings for review before ordering.", "Underlayment, drip edge at eaves and rakes, and flashing at every wall, pipe and change of slope.",
                  f"Attic vents: 1 SF of clear opening for each 150 SF of attic is {q['plan'] / 150:.1f} SF here, half near the eaves and half near the ridge. The code may allow 1 for 300.", "Gutters along the eaves, with downspouts that empty at least 5 ft from the building." + (f" Crossed squares mark {spouts} places for downspouts, near the ends of the eaves. Move them to suit the grading." if spouts else ""),
                  *([f"VTR marks {vtr} plumbing vent{'s' if vtr != 1 else ''} through the roof, each with a flashing. They are counted on the plumbing sheets."] if vtr else []), *(["Two plastic pipes come through the roof over the furnace: its vent and the air it burns. Flash each one. The furnace's price covers them."] if any(r["type"] == "DG-FVENT" and math.dist(B.E[i]["path"][0], B.E[i]["path"][-1]) < .1 for i, r in B.R.items()) else []), "Dimensions are to the edge of the roof surface, level, and to the outside of the walls below."] if pitched else ["Slope the roof surface to drains or edges at 1/4 in per foot or more."])
            y, _, _ = sh.notes(nx, y0, x1 - nx, "Roof notes", pn)
            table(sh, nx, y + 14 * k, x1 - nx, "Roof measures", ["Item", "Amount"], [["Roof surface", f"{q['area']:,.0f} SF"], ["Area below", f"{q['plan']:,.0f} SF"]] + [[n, f"{q[a]:,.0f} FT"] for a, n in (("eave", "Eaves"), ("rake", "Rakes"), ("ridge", "Ridges and hips"), ("valley", "Valleys")) if q[a] > .5], [2, 1.4], y1)
        elif key == "elevations":
            gx, gy = 20 * k, 18 * k
            hw, hh = (x1 - x0 - gx) / 2, (y1 - y0 - gy) / 2
            front, side = [b - a + 5 for a, b in (B.reach(0), B.reach(1))]
            lw, lh = max(front, side), B.top - min([B.grade] + [r["z"][0] for r in B.R.values() if r["kind"] == "footing"]) + 1
            h3 = (y1 - y0 - 2 * gy) / 3
            two = fit(lw, lh, hw - 110 * k, hh - 40 * k, .25)         # two by two, or the long fronts on rows of their own
            rows = min(fit(front, lh, x1 - x0 - 120 * k, h3 - 40 * k, .25), fit(side, lh, hw - 110 * k, h3 - 40 * k, .25))
            if two[0] >= rows[0]:
                scale = two
                cells = [(x0, y0, x0 + hw, y0 + hh), (x0 + hw + gx, y0, x1, y0 + hh), (x0, y0 + hh + gy, x0 + hw, y1), (x0 + hw + gx, y0 + hh + gy, x1, y1)]
            else:
                scale = rows
                cells = [(x0, y0, x1, y0 + h3), (x0, y0 + h3 + gy, x1, y0 + 2 * h3 + gy), (x0, y0 + 2 * (h3 + gy), x0 + hw, y1), (x0 + hw + gx, y0 + 2 * (h3 + gy), x1, y1)]
            names4 = [("+y", "Front elevation"), ("-y", "Rear elevation"), ("+x", "Left side elevation"), ("-x", "Right side elevation")]
            for n, ((ax, nm), c) in enumerate(zip(names4, cells)):
                elevation(sh, B, ax, nm, n + 1, c, scale)
            views["elevation"] = scale[1]
        elif key == "section" and tall:
            wa, wb, h = [b - a + 7 for a, b in (B.reach(1), B.reach(0, lambda p: p[1] > cross))] + [B.top - B.low + 3]
            wide = x1 - x0 - 250 * k
            row, col = fit(wa + wb, h, wide, y1 - y0 - 80 * k, .5), fit(max(wa, wb), 2 * h, x1 - x0 - 120 * k, y1 - y0 - 190 * k, .5)
            if row[0] >= col[0]:
                sc, m_ = row, x0 + 125 * k + wide * wa / (wa + wb)
                cells = (x0, y0, m_, y1), (m_, y0, x1, y1)
            else:
                sc, m_ = col, (y0 + y1) / 2
                cells = (x0, y0, x1, m_), (x0, m_, x1, y1)
            section(sh, B, at, cells[0], sc, "A", "Section up the stair" if steps else "Section from front to back")
            section(sh, B, cross, cells[1], sc, "B", "Section from side to side", ax=1)
            views["section"] = sc[1]
        elif key == "details":
            sw = (x1 - x0) * .5
            if not wall_section(sh, B, (x0, y0, x0 + sw - 30 * k, y1), 1):
                sh.notes(x0, y0, sw - 60 * k, "Section notes", ["Sizes of framing, reinforcing and connections are set by the engineer."])
            if len(steps) > 1:                                        # the one down to the basement under the one up
                ym = y0 + (y1 - y0) * .385
                low = stair_section(sh, B, (x0 + sw, y0, x1, ym), 2, steps[0], "Main stair")
                low = stair_section(sh, B, (x0 + sw, ym + 8 * k, x1, y0 + (y1 - y0) * .765), 3, steps[1], "Basement stair" if steps[1]["z"][0] < B.base - 1 else "Stair from " + next((l["name"] for l in B.floors if l["id"] == steps[1]["level"]), "the next floor")) or low
            else:
                low = stair_section(sh, B, (x0 + sw, y0, x1, y0 + (y1 - y0) * .72), 2)
            if B.party and not low:
                drawdetail.shared(sh, B, (x0 + sw, y0, x1, y1), 2)
                drawdetail.garage(sh, B, (x0 + sw, y0 + (y1 - y0) * .34, x1, y1), 3)
            if steps and not house:
                sh.notes(x0 + sw, y0 + (y1 - y0) * ((.79 if len(steps) > 1 else .76) if low else 0), x1 - x0 - sw, "Stair notes", ["Confirm risers, treads, width, headroom, handrails and guards with the code for this building's use.", "Measure the finished floors before the stair is made."])
            elif steps:
                sh.notes(x0 + sw, y0 + (y1 - y0) * ((.79 if len(steps) > 1 else .76) if low else 0), x1 - x0 - sw, "Stair and floor notes", ["Common one-family limits, to confirm with the code in force: risers 7-3/4 in at most, treads 10 in at least, 36 in clear width, 6'-8\" clear over the line of the nosings.",
                     "All risers of the flight are within 3/8 in of each other. Measure the finished floors before cutting stringers.", "Handrail 34 to 38 in above the nosings, unbroken from the first riser to the last, with its ends returned to the wall or a post.",
                     "Guards 36 in high or more at the open sides of the stair and the opening above. Space balusters so a 4 in ball does not pass.", "Put 1/2 in gypsum board on the walls and ceiling of any enclosed space under the stair.", "Double the joists or use headers around the stair opening, sized by the joist maker or the engineer."])
        elif key == "section":
            sw = (x1 - x0) * (.60)
            sc = fit(B.rbox[3] - B.rbox[1] + 7, B.top - B.low + 3, sw - 120 * k, y1 - y0 - 80 * k, .5)
            section(sh, B, at, (x0, y0, x0 + sw, y1), sc, "A", "Building section")
            if not wall_section(sh, B, (x0 + sw + 16 * k, y0, x1, y1), 1):
                sh.notes(x0 + sw + 16 * k, y0, x1 - x0 - sw - 16 * k, "Section notes", ["Sizes of framing, reinforcing and connections are set by the engineer."])
            views["section"] = sc[1]
        elif key == "schedules":
            schedules(sh, B, S)
        elif key == "foundation":
            nw = 300 * k
            X, label = plan_box(sh, B, nw, most=S["plan_scale"])
            for i, r in B.R.items():
                if r["kind"] == "footing":
                    sh.path([X(q) for q in r["plan"]["poly"]], "thin", MID, dash="dash", close=True)
            for i, r in B.R.items():
                if r["kind"] == "wall" and r["z"][1] <= B.base + .1:
                    conc = "oncrete" in B.T[r["type"]]["name"]
                    sh.path([X(q) for q in r["plan"]["poly"]], "medium" if conc else "thin", fill=PALE if conc else WHITE, close=True)
            import drawbelow
            fdoors = drawbelow.foundation_lines(sh, X, B)
            slabs = [r for r in B.R.values() if B.below and r["kind"] == "floor" and r["z"][1] < B.base + .1 and "oncrete" in B.T[r["type"]]["name"]]
            for r in slabs:
                sh.path([X(q) for q in r["plan"]["poly"]], "medium" if "slab" in B.T[r["type"]]["name"].lower() else "thin", close=True)
                bx, big = [f(q[j] for q in r["plan"]["poly"]) for f in (min, max) for j in (0, 1)], r["q"]["area"] > 60
                across = any(b["kind"] == "beam" and b["z"][1] < B.base and abs(b["plan"]["a"][1] - b["plan"]["b"][1]) < .1 for b in B.R.values())      # clear of the beam and its lettering
                c = X(((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2) if r["level"] != B.below[0]["id"] else (bx[0] + (bx[2] - bx[0]) * .3, bx[1] + (bx[3] - bx[1]) * .72) if across else (bx[0] + (bx[2] - bx[0]) * .22, (bx[1] + bx[3]) / 2))
                sh.text(c[0], c[1] - (8 * k if big else 0), B.T[r["type"]]["name"].upper().replace("CONCRETE SLAB ON GRADE", "SLAB ON GRADE") if big else "LANDING", sh.S["head"] * .85 if big else sh.S["small"], big, anchor="m", box=True)
                if big:
                    sh.text(c[0], c[1] + 9 * k, "over vapor retarder and 4 in of gravel", anchor="m", box=True)
            for i, r in B.R.items():
                if r["kind"] == "beam" and B.below and r["z"][1] < B.base:
                    a, b = X(r["plan"]["a"]), X(r["plan"]["b"])
                    sh.line(a, b, "heavy", BLACK, "center")
                    flat = abs(a[1] - b[1]) < 1
                    sh.text(*((a[0] * .22 + b[0] * .78, a[1] + 11 * k) if flat else (a[0] - 9 * k, a[1] * .3 + b[1] * .7)), f"{B.T[r['type']]['name']} above (placeholder)", rot=0 if flat else 90, anchor="m", box=True)
                elif r["kind"] == "item" and "window well" in B.T[r["type"]]["name"].lower():
                    sh.path([X(q) for q in r["plan"]["poly"]], "medium", close=True)
                    c = X(B.E[i]["p"])
                    sh.text(c[0], c[1], "WINDOW WELL", sh.S["small"], anchor="m", box=True)
            for i, r in B.R.items():
                if r["kind"] == "floor" and r["level"] == B.floors[0]["id"] and not B.below:
                    sh.path([X(q) for q in r["plan"]["poly"]], "medium", close=True)
                    bx = B.box_on(B.floors[-1])
                    c = X(((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2))
                    sh.text(c[0], c[1] - 8 * k, B.T[r["type"]]["name"].upper(), sh.S["head"], True, anchor="m", box=True)
                    sh.text(c[0], c[1] + 9 * k, "over vapor retarder and 4 in of gravel", anchor="m", box=True)
                elif r["kind"] == "column":
                    sh.path([X(q) for q in r["plan"]["poly"]], "medium", fill=BLACK, close=True)
            for i, r in B.rooms(B.main[0]):                           # the garage slab line and plumbing below the slab
                if "arage" in B.E[i].get("name", ""):
                    q = X(B.E[i]["p"])
                    sh.text(q[0], q[1] + 40 * k, "GARAGE SLAB", sh.S["note"], True, anchor="m", box=True)
                    sh.text(q[0], q[1] + 53 * k, "slope 1/8 in per foot to the door", anchor="m", box=True)
            for i, r in B.R.items():
                if r["kind"] == "item" and B.T[r["type"]].get("sys") == "Plumbing" and r["z"][0] < B.base + 3 and (not B.below or r["level"] == B.below[0]["id"]):
                    c = X(B.E[i]["p"])
                    sh.circle(c, 4 * k, "thin", fill=WHITE)
                    sh.line((c[0] - 6 * k, c[1]), (c[0] + 6 * k, c[1]), "thin")
                    sh.line((c[0], c[1] - 6 * k), (c[0], c[1] + 6 * k), "thin")
            import drawbelow
            ws = next((n for n, _, q, _ in want if q == "details"), next((n for n, _, q, _ in want if q == "section"), None)) if any(B.T[e["type"]].get("pitch") or e.get("pitch") for e in B.m["els"] if e["kind"] == "roof") and not fit_out else None
            fmark = drawbelow.foundation_marks(sh, X, B, ws)
            sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, title, label)
            bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)
            nx = x1 - nw + 18 * k
            vol = {}
            for i, r in B.R.items():
                if r["kind"] == "footing" or r["kind"] == "wall" and r["z"][1] <= B.base + .1 and "oncrete" in B.T[r["type"]]["name"]:
                    q = vol.setdefault(B.T[r["type"]]["name"], [0, 0])
                    q[0] += r["q"]["length"]
                    q[1] += r["q"]["volume"] / 27
            ex = min((r["z"][0] for r in B.R.values() if r["kind"] == "footing"), default=0)
            y, _, _ = sh.notes(nx, y0, x1 - nx, "Foundation notes", ["Footing sizes and reinforcing are placeholders for pricing. The engineer sets them from the soil, the frost depth and the loads.", f"Bottom of footing is drawn {feet(ex - B.base)} below the {'first' if B.below else 'finished'} floor{', and ' + feet(max(r['z'][0] for r in B.R.values() if r['kind'] == 'footing') - B.base) + ' at the garage' if B.below and max(r['z'][0] for r in B.R.values() if r['kind'] == 'footing') > ex + 2 else ''}. Go deeper where frost or soil requires it.",
                                   *(["Drain tile in gravel along the basement footings, led to daylight" + ("" if B.falls else " or a sump") + ". Dampproof or waterproof the walls outside.", "Brace the basement walls, or frame and deck the first floor, before filling against them.", "Where the garage footing meets the basement wall, step it down or bear it on the wall so that it does not rest on loose fill."] if B.below else []),
                                   "Bear on undisturbed soil or tested fill. Keep footings dry until the concrete is placed.", "Anchor bolts, hold-downs and straps by the engineer.", "Crossed rings mark drains and pipes that come up through the slab, each measured from the two nearest outside walls. Set them from the fixture sizes before the pour.",
                                   *(["Dashed walls are the partitions of the floor above, shown to set the pipes by."] if not B.below else []), *([f"Short heavy ticks on the outside walls mark the {fdoors} outside doors above. Lower the top of the wall or notch the slab at each as the door needs."] if fdoors else []),
                                   "Boxed marks F1, F2 name each kind of footing in the table. Dimensions run to the outside of the foundation walls, to the middle of walls between, and to the middle of pads.", *(["The slab is thicker under the inside walls that carry the second floor: see detail 2. Center it on the wall above. Drains cross below it, or in a sleeve."] if any(r["type"] == "DG-THICK" for r in B.R.values()) else []), *(["Cut 1 is the wall section on sheet " + ws + "."] if ws else []),
                                   "Treat the soil for termites where the code requires it.", *(["Retaining walls hold the ground beside the low side at the back. Their own foundation is on the grading plan.", "Set the pads for the deck posts below frost too."] if B.held else ["The ground falls along the sides, so step the side footings down toward the back to stay below frost. The wall at the back stands on a footing of its own below frost.", "Set the pads for the deck posts below frost too."] if B.falls else []), "Slope the ground away from the building at least 6 in within the first 10 ft."])
            y, _ = table(sh, nx, y + 14 * k, x1 - nx, "Footings and walls" if B.below else "Concrete below the slab", ["Mark", "Item", "Feet", "CY"], [[fmark.get(n, "-"), n, f"{a:,.0f}", f"{v:,.1f}"] for n, (a, v) in vol.items()], [.7, 3, .9, .9], y1)
            drawdetail.thick(sh, B, nx, y + 30 * k, x1, y1, 2)
        elif key == "framing":
            framing(sh, B, l, S)
        elif key == "site":
            drawsite.sheet(sh, B, S, info, l)
        elif key == "grading":
            drawgrade.sheet(sh, B, S, info, l)
        elif key == "roofframe":
            drawroof.sheet(sh, B, S, info, l)
        elif key == "electrical":
            nw = 300 * k
            X, label = plan_box(sh, B, nw, pads(B, l, (4, 4, 4, 4)), most=S["plan_scale"])
            shell(sh, X, B, l, walls="gray", tags=False)
            drawmep.legs(sh, X, B, l)
            for i, r in elec:
                if r["level"] == l["id"]:
                    esym(sh, X(B.E[i]["p"]), ESYM[r["type"]], math.radians(B.E[i].get("rot") or 0), k)
                    c = X(B.E[i]["p"])
                    sh.taken.append((c[0] - 9 * k, c[1] - 9 * k, c[0] + 9 * k, c[1] + 9 * k))
            room_names(sh, X, B, l, area=False, color=MID)
            drawmep.numbers(sh, X, B, [i for i, r in elec if r["level"] == l["id"]])
            sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, title, label)
            bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)
            nx = x1 - nw + 18 * k
            cnt = {}
            for i, r in elec:
                if r["level"] != l["id"]:
                    continue
                cnt[ESYM[r["type"]]] = cnt.get(ESYM[r["type"]], 0) + 1
            sh.text(nx, y0 + S["head"] * k * .5, "LEGEND AND COUNTS", S["head"], True)
            y = y0 + S["head"] * k * 1.35
            sh.line((nx, y), (x1, y), "medium")
            y += 18 * k
            for q, t in ETEXT.items():
                if cnt.get(q):
                    esym(sh, (nx + 14 * k, y), q, 0, k)
                    ye = sh.para(nx + 34 * k, y - S["note"] * k * .5, t, x1 - nx - 74 * k)
                    sh.text(x1, y, str(cnt[q]), bold=True, anchor="r")
                    y = max(y + 24 * k, ye + 10 * k)
            sh.notes(nx, y + 8 * k, x1 - nx, "Electrical notes", ["Locations are laid out by rule: no point along a usable wall is more than 6 ft from a receptacle. The electrician confirms them against the code and the furniture.", "Kitchen counters: two or more 20 A small-appliance circuits. Baths and laundry: a 20 A circuit each.",
                     "Separate circuits for the range, dryer, water heater, " + ("furnace" if any(r["type"] == "DG-GMETER" for r in B.R.values()) else "air handler") + " and dishwasher, sized from their nameplates.", "Service size and load calculation by the electrician.", *([f"L1-18 by a light: its mark in the light fixture schedule on sheet {S['panel_sheet']}, then its circuit."] if S.get("panel_sheet") and drawmep.fixtures(B) else []), "The small number by a device is its circuit in the panel schedule. Dashed lines join a switch to its lights; they are not wire routes.", "S with a 3 or 4 beside it: three-way or four-way switches that work the same lights.", *(["Switch the stair light from both floors with three-way switches."] if any(r["kind"] == "stair" for r in B.R.values()) else [])])
        sh.done()
    b = doc.tobytes(deflate=True, garbage=3)
    doc.close()
    return b, {"sheets": [{"no": n, "title": t, "key": q} for n, t, q, _ in want], "size": S["size"], "views": views, "notes": [{"key": a, "text": t} for a, t in info["notes"]]}
