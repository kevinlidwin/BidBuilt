"""Remodels in the building modeler: what stands today and stays, what comes out, and what is new.

An object carries "phase": "old" (existing, stays) or "demo" (existing, comes out); without one it is new work. A door or window
goes out with its wall and a railing with its stair. Only new work is priced as new. What comes out is priced by the removal
lines of its type ("demo", like its cost lines) or, where a type has none, by the rules below. Where a door or window comes out
of a wall that stays, the hole is filled in with that wall's own make-up; where a new one goes into a wall that stays, the hole is
cut. Rooms can have their old floor finish and ceiling taken out first ("strip")."""
import functools
import math
import re

import bimgeom as G
import store

NAMES = {"new": "New", "old": "Existing", "demo": "To be removed"}
STRIP = {"floor": ("DEMO-FLR", "area", "old floor finish, floor area inside the walls"), "ceiling": ("DEMO-CLG", "above", "old ceiling, room area"), "walls": ("DEMO-PLASTER", "wall_old", "old plaster or board, down to the framing, on walls that stay")}
# What goes back on walls stripped to the framing (key "rebuild" of the room): price code, measure, how
REBUILD = {"board": ("DRY-WOOD", "wall_old", "new board on the stripped walls"), "insul": ("INS-BATT", "wall_out", "insulation in the stripped outside walls")}
CY = 1 / 27
FINISHES = ("floor", "ceiling", "base_f", "walls")
# kind, a pattern found in the codes of the type's cost lines or in its name, removal lines. The first that fits is used.
RULES = (
    ("wall", r"^BRICK|^CMU|^STONE", (("DEMO-MAS", "area", 1),)),
    ("wall", r"^CONC-|^PC-", (("DEMO-FDN", "volume", CY),)),
    ("wall", r"", (("DEMO-PART", "area", 1),)),
    ("floor", r"^CONC-|^PC-", (("DEMO-SLAB", "area", 1),)),
    ("floor", r"", (("DEMO-INT", "area", 1),)),
    ("roof", r"^ROOF-SHINGLE", (("RF-TEARSHG", "area", .01),)),
    ("roof", r"", (("DEMO-ROOF", "area", 1),)),
    ("ceiling", r"", (("DEMO-CLG", "area", 1),)),
    ("door", r"", (("DEMO-DOOR", "count", 1),)),
    ("window", r"", (("DEMO-DOOR", "count", 1),)),
    ("column", r"^STL-", (("DEMO-STEEL", "volume", 490),)),        # pounds, from what it weighs
    ("beam", r"^STL-", (("DEMO-STEEL", "volume", 490),)),
    ("shape", r"^STL-", (("DEMO-STEEL", "volume", 490),)),
    ("stair", r"^WD-", (("DEMO-STAIRWD", "risers", 1),)),
    ("stair", r"^STL-STAIR", (("DEMO-STAIRST", "risers", 1),)),
    ("stair", r"^PC-|^CONC-", (("DEMO-STAIRCO", "risers", 1),)),
    ("railing", r"", (("DEMO-RAIL", "length", 1),)),
    ("pipe", r"^EL-", (("EL-CONDDEMO", "length", 1),)),
    ("duct", r"^EL-", (("EL-TRAYDEMO", "length", 1),)),
    ("column", r"^CONC-", (("DEMO-FDN", "volume", CY),)),
    ("beam", r"^CONC-", (("DEMO-FDN", "volume", CY),)),
    ("shape", r"^CONC-", (("DEMO-FDN", "volume", CY),)),
    ("footing", r"", (("DEMO-FDN", "volume", CY),)),
    ("duct", r"^HV-", (("HV-DUCTDEMO", "lb", 1),)),
    ("item", r"^PL-", (("DEMO-FIXT", "count", 1),)),
    ("item", r"^HV-RTU|^HV-AHU", (("HV-UNITDEMO", "count", 1),)),
    ("item", r"^FP-", (("FP-CAPOUT", "count", 1),)),
    ("item", r"^HV-DIFF|^HV-GRILLE", (("HV-DIFFDEMO", "count", 1),)),
    ("item", r"^LT-", (("LT-DEMO", "count", 1),)),
    ("item", r"^LT-|^EL-|^FA-", (("EL-DEMO", "count", .5),)),       # half an hour each: BidLine's assumption
    ("item", r"^CW-|^WD-CAB|^CTOP-|^APPL-|^WT-", (("DEMO-INT", "width", 2),)),        # by the floor they stand on, 2 ft deep
)


WEATHER = {"BRICK-VEN", "FC-SIDING", "VINYL-SIDING", "MTL-PANEL", "WD-SHEATH-WALL", "WRB", "AIR-BARRIER", "PNT-EXT", "INS-MW-CI"}      # what only an outside wall has
SIDING = (("BRICK-VEN", "DEMO-MAS"), ("FC-SIDING", "DEMO-INT"), ("VINYL-SIDING", "DEMO-INT"), ("MTL-PANEL", "DEMO-INT"))


def lining(t):
    """What an existing outside wall takes when an addition puts it indoors: [(price code, measure, how)], its siding off and board on
    that side. Empty for a wall without siding."""
    have = {c[0] for c in t.get("cost") or []}
    off = next((out for code, out in SIDING if code in have), None)
    board = next((c for c in ("DRY-WOOD", "PART-FURR") if c in have), None)
    return [(off, "siding", "siding taken off where the wall now stands indoors"), (board, "between", "board on that side")] if off and board else []


# A frame with board against the room side of a concrete or block wall, as when a basement is finished: name, inches, price codes by its area
LINER = {"wood": ("2x4 studs, insulated, board", 4.5, ("WD-WALL-2X4", "INS-BATT", "DRY-WOOD")), "steel": ("steel studs, insulated, board", 4.25, ("PART-362-1S", "INS-BATT")), "strips": ("furring strips and board", 1.5, ("PART-FURR",))}


def bare(t):
    """True for a wall of concrete or block with no frame or board of its own, and for the wall of a metal building."""
    if t.get("kind") == "wall" and t.get("shell") == "wall":
        return True
    codes = [c[0] for c in t.get("cost") or []]
    return t.get("kind") == "wall" and not t.get("retain") and any(re.search(r"^CONC-WALL|^CMU-|^PC-", c) for c in codes) and not any(re.search(r"^WD-WALL|^PART-|^DRY-|^CFMF", c) for c in codes)


def line_up(els, res, spaces, spots, levels, above, T, box):
    """Measures the frame and board on the room sides of the walls that get one (key "liner" of the wall, or of the room for all of its walls): q["liner"], openings left out. Returns
    its drawing, {wall: [[a, b, a', b'], ...]}, and with box its solids, {wall: [(ring, z0, z1)]}."""
    own, show, solid = {}, {}, {}
    for s in spaces:
        z = levels[s["level"]]["elev"]
        r = res.get(s.get("room") or "")
        h = r["q"].get("height") if r and r["q"].get("area") else 0
        h = h or above.get(s["level"], z + 10) - z
        for k, a, b, n, kind in s.get("lined", ()):
            L = math.dist(a, b)
            if L < .1:
                continue
            u, d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L), LINER[kind][1] / 12
            top = min(z + h, res[k]["z"][1])
            low = max(z, res[k]["z"][0])
            gaps = []
            for o in s["open"]:
                w, j, c, _ = spots[o]
                if w["id"] != k:
                    continue
                m = [(p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1] for p in (_at(w, c[0]), _at(w, c[1]))]
                x0, x1, y0, y1 = max(0, min(m)), min(L, max(m)), max(low, c[2]), min(top, c[3])
                if x1 > x0 and y1 > y0:
                    gaps.append((x0, x1, y0, y1))
            mine = own.setdefault(k, {})
            mine[kind] = mine.get(kind, 0) + max(0, L * (top - low) - sum((g[1] - g[0]) * (g[3] - g[2]) for g in gaps))
            pt = lambda x, v: (a[0] + u[0] * x + n[0] * v, a[1] + u[1] * x + n[1] * v)
            show.setdefault(k, []).append([list(pt(0, 0)), list(pt(L, 0)), list(pt(L, d)), list(pt(0, d))])
            if box:
                cuts, at = sorted(gaps), 0
                for x0, x1, y0, y1 in [*cuts, (L, L, low, low)]:
                    for p, q, lo, hi in ((at, x0, low, top), (x0, x1, low, y0), (x0, x1, y1, top)):
                        if q - p > .02 and hi - lo > .02:
                            solid.setdefault(k, []).append((G.ccw([pt(p, 0), pt(q, 0), pt(q, d), pt(p, d)]), lo, hi))
                    at = max(at, x1)
    for k, v in own.items():
        res[k]["q"]["liner"] = round(sum(v.values()), 1)
        res[k]["lined"] = {x: round(a, 1) for x, a in v.items()}
        if res[k].get("plan") is not None:
            res[k]["plan"]["liner"] = [[[round(c, 4) for c in p] for p in x] for x in show[k]]
    return solid


def _at(w, d):
    """The point on a wall's line, d ft from its start."""
    L = math.dist(w["a"], w["b"]) or 1
    return (w["a"][0] + (w["b"][0] - w["a"][0]) * d / L, w["a"][1] + (w["b"][1] - w["a"][1]) * d / L)


# What a roof or an outside wall that stays can get new: its covering. The frame, sheathing and insulation in the wall stay.
COVER = {"roof": r"^(ROOF-|GUTTER|FLASH-|COPING)", "wall": r"^(BRICK-VEN|FC-SIDING|VINYL-SIDING|MTL-PANEL|WRB|AIR-BARRIER|PNT-EXT)$"}
WHAT = {"roof": "roofing", "wall": "siding"}


def cover(t):
    """The cost lines of a type that are its covering: [(price code, measure, factor)]. Empty where it has none of its own."""
    rx = COVER.get(t.get("kind"))
    rows = [tuple(c) for c in t.get("cost") or [] if rx and re.search(rx, c[0]) and c[1] != "dormer_wall"]
    return rows if t.get("kind") == "roof" and any(c[0].startswith("ROOF-") for c in rows) or t.get("kind") == "wall" and any(c[0] in dict(SIDING) for c in rows) else []


def recover(t, new):
    """An existing roof or wall of type t that gets the covering of type new: [(price code, measure, factor, how)]."""
    out = []
    if t["kind"] == "roof":
        out += [(c, m, f, "old roofing taken off") for c, m, f in removal(t)]
    else:
        out += [(o, "area", 1, "old siding taken off, net area") for c, o in SIDING if any(x[0] == c for x in t.get("cost") or [])][:1]
    return out + [(c, m, f, "") for c, m, f in cover(new)]


def indoors(els, res, spaces, T, warn):
    """Finds the existing outside walls that now stand between two rooms, one of them new, and measures that part:
    q["between"], less the openings that stay."""
    fresh = {e["id"] for e in els if e["kind"] == "room" and e.get("phase") != "old"}
    for w in els:
        r = res.get(w["id"])
        if w["kind"] != "wall" or w.get("phase") != "old" or w.get("bulge") or not r or not lining(T[w["type"]]):
            continue
        L = math.dist(w["a"], w["b"])
        if L < 1:
            continue
        u = ((w["b"][0] - w["a"][0]) / L, (w["b"][1] - w["a"][1]) / L)
        far = T[w["type"]]["thick"] / 24 + .4
        near = [s for s in spaces if s["level"] == w["level"]]

        def side(d, s):
            p = (w["a"][0] + u[0] * d - u[1] * far * s, w["a"][1] + u[1] * d + u[0] * far * s)
            return next((x for x in near if G.inside(p, x["poly"])), None)
        n = max(8, min(200, round(L * 2)))
        got = []
        for k in range(n):
            d = L * (k + .5) / n
            x, y = side(d, 1), side(d, -1)
            got.append(bool(x and y and x is not y and (x.get("room") in fresh or y.get("room") in fresh or not x.get("room") or not y.get("room"))))
        if sum(got) * L / n < 1:
            continue
        at = lambda d: got[max(0, min(n - 1, int(d / L * n)))]
        holes = [o for o in els if o.get("host") == w["id"] and o["id"] in res and res[o["id"]].get("ph") != "demo" and at(o.get("at") or 0)]
        tall = r["q"].get("height") or r["z"][1] - r["z"][0]
        r["q"]["between"] = round(max(0, sum(got) * L / n * tall - sum((o.get("w") or T[o["type"]].get("w") or 0) * (o.get("h") or T[o["type"]].get("h") or 0) for o in holes)), 1)
        shut = sum(res[o["id"]]["q"].get("infill") or 0 for o in els if o.get("host") == w["id"] and o["id"] in res and at(o.get("at") or 0))
        r["q"]["siding"] = round(max(0, r["q"]["between"] - shut), 1)        # where a window was there is none to take off
        look = [o for o in holes if o["kind"] == "window"]
        if not w.get("indoors") or look:
            say = [] if w.get("indoors") else [f"its siding, {r['q']['between']:,.0f} SF, has to come off and board go on"]
            if look:
                say.append(f"{len(look)} window{'s' if len(look) > 1 else ''} in it look{'' if len(look) > 1 else 's'} into a room")
            warn.append({"id": w["id"], "text": f"An existing outside wall now stands indoors: {' and '.join(say)}. Select it: Make it an inside wall."})


def of(e, E):
    """An object's phase, with the one of the wall or stair it belongs to: "new", "old" or "demo"."""
    up = E.get(e.get("host") or e.get("stair") or "")
    if up is not None and up.get("phase") == "demo":
        return "demo"
    return e.get("phase") or "new"


def fresh(e):
    """The finishes of a room that are new work: all of them, or only those in "redo" when the room stands already."""
    return FINISHES if e.get("phase") != "old" else tuple(f for f in FINISHES if f in (e.get("redo") or ()))


def phases(els):
    E = {e["id"]: e for e in els}
    return {e["id"]: of(e, E) for e in els}


@functools.lru_cache(1)
def _codes():
    return {a["code"] for a in store.load_data("assemblies.json")}


def priced(code):
    return code in _codes()


PIPE = ((2.7, "PL-PIPEDEMO2"), (4.7, "PL-PIPEDEMO4"), (8.8, "PL-PIPEDEMO8"), (1e9, "PL-PIPEDEMO12"))       # by outside diameter, in


def removal(t, dia=None):
    """The lines that price taking out an object of this type. dia: a pipe's own outside diameter in inches. A line whose
    assembly this copy of BidLine does not have is passed over for the next rule."""
    if t.get("demo"):
        return [tuple(c) for c in t["demo"]]
    codes = [c[0] for c in t.get("cost") or []] or [""]
    known = _codes()
    if t["kind"] == "pipe" and not any(c.startswith("EL-") for c in codes):
        dia = dia or t.get("dia") or next((x["dia"] for x in t.get("sizes") or [] if x["n"] == t.get("size") and x.get("dia")), 1)
        rows = ((next(c for most, c in PIPE if dia <= most), "length", 1),)
        if any("INSUL" in c for c in codes) or re.search(r"(?<!un)insulated", t["name"], re.I):
            rows += (("HV-INSDEMO", "length", 1),)
        return tuple(r for r in rows if r[0] in known)
    return next((rows for k, rx, rows in RULES if k == t["kind"] and any(re.search(rx, c) for c in codes) and all(r[0] in known for r in rows)), ())


def hard(t):
    """True for a wall of block, brick or concrete, where a new opening is sawn."""
    return any(re.search(r"^BRICK|^CMU|^CONC-|^PC-|^STONE", c[0]) for c in t.get("cost") or [])


def both(a, b):
    """The area two openings (s0, s1, z0, z1) of one wall have in common."""
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[2], b[2]))
