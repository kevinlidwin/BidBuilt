"""Takeoff plans of an opened Revit or IFC building: its own floor plans, colored by what was measured, for the client's marked
plans. modelmarks.py lays out the sheets; this file says what is on them.

An opened building has no outlines to color, only the triangles of each object, so an object is colored by its shape seen from
above, over the lines of a cut 4 ft above the floor. The quantities are the ones the price was sent from: each object's own
measure times the factor its type is priced with (bim.ref_lines), split by floor.
"""
import os
import re

import numpy as np

import bim
import bimopened
import bimsheets

KIND = {"Door": "walls", "Window": "walls", "Wall": "walls", "Curtain wall": "walls", "Panel or plate": "walls", "Mullion or member": "walls", "Floor or slab": "frame", "Footing": "frame", "Pile": "frame", "Column": "frame",
        "Beam": "frame", "Stair": "frame", "Stair flight": "frame", "Ramp": "frame", "Railing": "frame", "Reinforcing": "frame", "Ceiling or covering": "ceiling", "Roof": "roof", "Room": "finish", "Duct": "air", "Duct fitting": "air",
        "Duct or pipe run": "air", "Duct or pipe fitting": "air", "Air outlet": "air", "Air terminal box": "air", "Fan or pump": "air", "Valve or damper": "air", "Pipe": "plumb", "Pipe fitting": "plumb", "Plumbing fixture": "plumb",
        "Fixture or outlet": "plumb", "Sprinkler": "fire", "Light fixture": "power", "Electrical panel": "power", "Cable tray": "power", "Cable tray fitting": "power", "Cable": "power", "Site": "lot", "Site object": "lot"}
SOLID = ("Wall", "Column", "Curtain wall", "Panel or plate")
UNDER = ("Wall", "Column", "Curtain wall", "Panel or plate", "Door", "Window", "Stair", "Stair flight")
DOTS = 2.5          # pixels of the colored picture for each point of the sheet


def sent(p):
    """[(row of the opened file, its content, the objects taken over by the project's own model)] the price was sent from."""
    import bimserver
    out = []
    held = {x.get("bim") for x in p.get("takeoff") or []}
    for row in (p.get("bim") or {}).get("refs") or []:
        if row["id"] in held:
            try:
                out.append((row, bimserver._ref(p["id"], row["id"]), bimserver._taken(p, row["id"])))
            except (KeyError, OSError, ValueError):     # the file was taken out of the project
                continue
    return out


def shape(p, rid):
    """The triangles of an opened building, (n, 3, 3)."""
    import bimserver
    return np.fromfile(os.path.join(bimserver._folder(p["id"]), rid + ".pos"), "<f4").reshape(-1, 3, 3)


def changed(p, S):
    """How many lines of the opened buildings are no longer what was sent."""
    n = 0
    for row, ref, taken in S:
        now = {r["id"]: r["qty"] for r in bim.ref_lines(ref, row.get("picks") or {}, skip=taken)}
        held = {x["id"]: float(x.get("raw_qty", x.get("qty")) or 0) for x in p["takeoff"] if x.get("bim") == row["id"]}
        said = ((p.get("bim_sent") or {}).get(row["id"]) or {}).get("lines") or len(held)
        n += max(0, len(set(now) - set(held)) - max(0, said - len(held))) + sum(1 for i, q in held.items() if abs(q - now.get(i, 0)) > .005)
    return n


BUILT = ("Wall", "Floor or slab", "Roof", "Ceiling or covering", "Door", "Window", "Column", "Beam", "Stair", "Footing", "Pile", "Railing", "Duct", "Pipe", "Cable tray")
EXPLAINED = re.compile(r"landing|podest|" + bimopened.STANDS, re.I)       # held by the price of its stair, or there already


def unpriced(p, S=None):
    """["18 of Exterior - Brick (wall)"]: the types of the opened buildings that are part of the work, have no price line and were not
    left out by a choice, the largest first."""
    out = []
    for row, ref, taken in sent(p) if S is None else S:
        picks = row.get("picks") or {}
        out += [(g["q"].get("area") or g["q"].get("length") or 0, f"{g['count']} of {_name(g)} ({g['kind'].lower()})") for g in bim.groups(ref, taken) if g["kind"] in BUILT and g["key"] not in picks and g.get("was") not in picks and not EXPLAINED.search(g["type"])]
    return [t for _, t in sorted(out, key=lambda x: -x[0])]


def _name(e):
    """A type as a reader knows it: "Basic Wall:Exterior - Brick" is "Exterior - Brick", but a type named by its size or one word
    alone, such as "Single-Flush:0915 x 2134mm", keeps its family."""
    fam, _, ty = e["type"].partition(":")
    s = ty if re.search(r"[^\W\d_]{4}", ty) and " " in ty and ty != fam or ty.startswith(fam) else f"{fam} {ty}"
    return re.sub(r"^M_", "", s.strip()).replace("_", " ") or e["kind"]


TRADE = {"21": "fire", "22": "plumb", "23": "air", "26": "power", "27": "power", "28": "power", "31": "lot", "32": "lot", "33": "lot"}
LOOSE = ("Other object", "Site object", "Equipment", "Furniture")


def _part(e, a):
    """The part of the work an object is shown with: its kind, or for one whose kind says little the trade it is priced in."""
    of = TRADE.get(str(a.get("csi") or "")[:2])
    return of if of and (e["kind"] in LOOSE or e["kind"] == "Floor or slab" and of == "lot") else KIND.get(e["kind"], "case")


def sheets(p, S, parts):
    """The sheets of the opened buildings, as modelmarks.sheets gives them, with "ref": what modelmarks.pages draws them from."""
    import engine
    A = engine.assemblies()
    out, named, order = [], dict(parts), [k for k, _ in parts]
    for row, ref, taken in S:
        lv = sorted(ref["levels"], key=lambda x: x["elev"]) or [{"id": None, "name": ref["name"], "elev": 0.0}]
        at, held, skip, got = {x["id"]: x for x in lv}, {x["id"] for x in p["takeoff"] if x.get("bim") == row["id"]}, set(taken), {}
        picks, view, over = row.get("picks") or {}, View(p, ref), bimopened.upper(ref)
        for n, e in enumerate(ref["els"]):
            up = n in over                              # a slab above the ground has a price of its own
            pick = None if n in skip else bimopened.pick(picks, e, up)[1]
            i = pick and f"BR-{row['id']}-{pick[0]}"
            q = (1 if pick[1] == "count" else e["q"].get(pick[1]) or 0) * float(pick[2]) if pick else 0
            if i not in held or q <= 0:
                continue
            lid = e.get("level")
            if lid not in at:                           # a file need not say on which floor an object is
                z = e["box"][0][2] if e.get("box") else 0
                lid = next((x["id"] for x in reversed(lv) if x["elev"] <= z + 1.5), lv[0]["id"])
            g = got.setdefault((lid, _part(e, A.get(pick[0]) or {})), {}).setdefault((e["kind"], e["type"], up), {"name": _name(e) + (bim.UPPER if up else "") + ("" if e["kind"] in LOOSE else f" ({e['kind'].lower()})"), "n": 0, "marks": [], "lines": {}})
            g["n"] += 1
            g["lines"][i] = g["lines"].get(i, 0) + q
            if e["tn"]:
                g["marks"].append(("object", n))
        out += [{"level": a, "part": b, "ref": view, "title": f"{at[a]['name']}: {named[b][0].lower()}{named[b][1:]}", "groups": sorted(g.values(), key=lambda x: -len(x["marks"]))}
                for (a, b), g in sorted(got.items(), key=lambda x: (at[x[0][0]]["elev"], order.index(x[0][1])))]
    return out


class View:
    """What the sheets of one opened building are drawn from. The triangles are read only when a sheet is made."""

    def __init__(self, p, ref):
        self.p, self.ref, self._pos, self._cut = p, ref, None, {}

    @property
    def pos(self):
        if self._pos is None:
            self._pos = shape(self.p, self.ref["id"])
        return self._pos

    def bounds(self, s):
        """The ground a sheet covers: the building, and on a lot sheet what is colored too."""
        E = self.ref["els"]
        B = [e["box"] for e in E if e["tn"] and e["kind"] in SOLID and not bimsheets.PLANTS.search(e["type"])]
        if s["part"] == "lot" or not B:
            B = B + [E[m[1]]["box"] for g in s["groups"] for m in g["marks"]]
        return min(b[0][0] for b in B), min(b[0][1] for b in B), max(b[1][0] for b in B), max(b[1][1] for b in B)

    def lines(self, level):
        """The plan under the colors: the cut through this level, or for a roof the nearest one below that cuts walls."""
        lv = sorted(self.ref["levels"], key=lambda x: x["elev"]) or [{"id": None, "elev": 0.0}]
        k = next((n for n, x in enumerate(lv) if x["id"] == level), 0)
        for x in reversed(lv[:k + 1]):
            if x["id"] not in self._cut:
                got = bimsheets.plan_lines(self.ref, self.pos, x["elev"] + bimsheets.CUT)
                self._cut[x["id"]] = np.concatenate([got[c] for c in UNDER if c in got] or [np.zeros((0, 2, 2))])
            if len(self._cut[x["id"]]) > 40 or x is lv[0]:
                return self._cut[x["id"]]
        return np.zeros((0, 2, 2))

    def rooms(self, level):
        """[(name, middle, width)], numbered rooms first: a file can hold area plans drawn over them."""
        return [(e["name"], ((e["box"][0][0] + e["box"][1][0]) / 2, (e["box"][0][1] + e["box"][1][1]) / 2), e["box"][1][0] - e["box"][0][0]) 
                for e in sorted(self.ref["els"], key=lambda e: -len(e.get("no") or "")) if e["kind"] == "Room" and e.get("box") and e["level"] == level]

    def draw(self, pg, sh, s, here, area, X, k):
        """The gray plan, the colored objects and the names of the rooms. X: feet to paper; k: points for each foot."""
        import io
        from PIL import Image, ImageDraw, ImageFilter
        ax0, ay0, ax1, ay1 = area
        W, H = int((ax1 - ax0) * DOTS), int((ay1 - ay0) * DOTS)
        o, u, v = [np.array(X(q), float) for q in ((0, 0), (1, 0), (0, 1))]       # X is a straight scale and turn, so three points give it
        M = np.array([u - o, v - o])
        paper = lambda a: a @ M + o
        L = self.lines(s["level"])                      # the plan goes first, so that a thin wall keeps its color
        q = paper(L) if len(L) else L
        q = q[((q >= (ax0 - 8, ay0 - 8)) & (q <= (ax1 + 8, ay1 + 8))).all(axis=(1, 2))]
        q = q[np.linalg.norm(q[:, 1] - q[:, 0], axis=1) > .25][:bimsheets.MAX_SEGS]
        under = pg.new_shape()
        for a, b in q.tolist():
            under.draw_line(a, b)
        if len(q):
            under.finish(color=(.38, .43, .47), width=.45, lineCap=1)
        under.commit()
        base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dots, E = [], self.ref["els"]
        size = lambda g: sum((E[m[1]]["box"][1][0] - E[m[1]]["box"][0][0]) * (E[m[1]]["box"][1][1] - E[m[1]]["box"][0][1]) for m in g["marks"]) / max(1, len(g["marks"]))
        for g, color, dash in sorted(here, key=lambda x: -size(x[0])):      # small things lie on top of large ones
            mask = Image.new("L", (W, H), 0)
            d = ImageDraw.Draw(mask)
            for _, n in g["marks"]:
                e = E[n]
                t = (paper(self.pos[e["t0"]:e["t0"] + e["tn"], :, :2].astype(float)) - (ax0, ay0)) * DOTS
                lo, hi = t.reshape(-1, 2).min(0), t.reshape(-1, 2).max(0)
                if max(hi - lo) < 5 * DOTS:             # an outlet drawn to size is a speck
                    dots.append((tuple((lo + hi) / 2 / DOTS + (ax0, ay0)), color, dash))
                    continue
                if e["tn"] <= 12 and s["part"] == "lot" and e["kind"] in LOOSE and min(hi - lo) > .8 * max(hi - lo):       # a tree comes as a box
                    d.ellipse((*lo.tolist(), *hi.tolist()), fill=255)
                    continue
                a = np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1]))
                for q in np.unique(np.round(t[a > .2]).reshape(-1, 6), axis=0).tolist():
                    d.polygon(q, fill=255)
            box, thin = mask.getbbox(), s["part"] not in ("lot", "roof", "ceiling")
            if not box:
                continue
            if thin:                                    # a wall or a pipe on paper is thinner than a colored pencil
                box = (max(0, box[0] - 3), max(0, box[1] - 3), min(W, box[2] + 3), min(H, box[3] + 3))
            mask, c = mask.crop(box), tuple(round(x * 255) for x in color)
            if thin:
                mask = mask.filter(ImageFilter.MaxFilter(5))
            base.paste((*c, 240), box, mask)
            base.paste((*c, 105), box, mask.filter(ImageFilter.MinFilter(3)))
        b = io.BytesIO()
        base.save(b, "PNG")
        pg.insert_image((ax0, ay0, ax0 + W / DOTS, ay0 + H / DOTS), stream=b.getvalue())
        for q, color, dash in dots:
            sh.draw_circle(q, 3.4)
            sh.finish(color=color, fill=color, fill_opacity=.5, width=.9, dashes="[4 2] 0" if dash else None)
        import pymupdf
        if s["part"] not in ("frame", "roof", "lot"):
            taken = []
            for name, c, wide in self.rooms(s["level"]):
                fs = min(7, 7 * wide * k * .92 / max(1, pymupdf.get_text_length(name, fontname="helv", fontsize=7)))
                x, y = X(c)
                half = pymupdf.get_text_length(name, fontname="helv", fontsize=fs) / 2
                if name and fs >= 3.4 and not any(abs(x - a) < half + w and abs(y - b) < (fs + h) * .6 for a, b, w, h in taken):
                    taken.append((x, y, half, fs))
                    bimsheets._text_mid(sh, (x, y), name, fs, (.25, .29, .33))
