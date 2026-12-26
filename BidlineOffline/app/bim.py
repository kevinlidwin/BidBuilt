"""The building modeler's engine: levels, walls, floors, roofs, openings, structure, building services and rooms as objects.

A model is a plain dictionary kept with the project (p["bim"]), in feet. solve() turns it into solids to draw, plan
outlines, rooms, measured quantities, schedules and checks; lines() turns the quantities into takeoff lines through each
type's cost lines; apply() puts those lines in the project's takeoff, where the engine prices them like every other line.
The browser only draws and edits: every number comes from here. Types start from app/data/bim_types.json (built by
packaging/bim/build_bim_types.py) and can be copied and changed in the model."""
import copy
import datetime as dt
import hashlib
import json
import math
import re

import numpy as np

import bimgeom as G
import bimnotes
import bimroof
import bimarc
import bimcut
import bimdetail
import bimedge
import bimfix
import bimjoin
import bimlook
import bimlot
import bimmetal
import bimopened
import bimretain
import bimmep
import bimphase
import bimshape
import bimsite
import bimstair
import bimtags
import bimunits
import store

KINDS = ("wall", "door", "window", "floor", "ceiling", "roof", "column", "beam", "footing", "stair", "railing", "duct", "pipe", "item", "shape", "room")
LABEL = {"wall": "Walls", "door": "Doors", "window": "Windows", "floor": "Floors", "ceiling": "Ceilings", "roof": "Roofs", "column": "Columns", "beam": "Beams",
         "footing": "Footings", "stair": "Stairs", "railing": "Railings", "duct": "Ducts and trays", "pipe": "Pipes and conduit", "item": "Placed items", "shape": "Custom shapes", "room": "Rooms"}
# what a cost line can multiply, by the name bim_types.json uses
MEASURES = {"area": "net area, SF", "area_gross": "gross area, SF", "volume": "volume, CF", "length": "length, LF", "count": "count, EA", "plan": "level footprint, SF",
            "eave": "eave, LF", "parapet": "inside of the parapet, LF", "beside": "side shared with another flat roof, LF", "rake": "rake, LF", "ridge": "ridge and hips, LF", "valley": "valleys, LF", "step": "dormer and wall flashing, LF", "dormer_wall": "dormer walls, SF", "perimeter": "perimeter, LF", "trim": "opening perimeter, LF",
            "trim2": "casing both sides, LF", "dig": "excavation, CF", "mullion": "mullions, LF", "risers": "risers, EA", "guard": "guardrail without its own railing, LF", "landing": "stair landings, SF", "fittings": "fittings, EA", "elbows": "elbows, EA", "rise": "risers up and down, LF", "drop": "connection to its run, LF", "flights": "stair flights, EA", "stringer": "stringers, LF", "posts": "railing posts, EA", "balusters": "balusters, EA", "panel": "railing panels, SF", "rails": "rails together, LF", "lb": "sheet metal, LB", "surface": "outside surface, SF", "side": "sides, SF", "top": "top face, SF", "under": "underside, SF", "width": "width, LF", "solid": "solid panels, SF", "cut": "soil cut, CF", "fill": "soil filled, CF"}
MAX_ELEMENTS = 5000
DIG_SIDE = 1.0      # working space each side of a footing, ft
# galvanized steel sheet, pounds per square foot by gauge, and the gauge picked by the duct's larger side (inches)
DUCT_GAUGE = ((12, 26, .906), (30, 24, 1.156), (54, 22, 1.406), (84, 20, 1.656), (9e9, 18, 2.156))
CEILING = 9.0       # height of a ceiling whose type gives none, ft
RED = "#C8463C"     # what comes out
DUCT_WASTE = 1.15   # seams, hangers and fittings on straight sheet weight (assumption)


class ModelError(ValueError):
    pass


def library():
    L = store.load_data("bim_types.json")
    fin = {k: [*v, *(x for x in MORE_FINISH.get(k, ()) if bimphase.priced(x[0]) and all(x[0] != c for c, _ in v))] for k, v in L["finishes"].items()}
    return {**L, "types": L["types"] + bimshape.TYPES + bimsite.TYPES + bimlot.TYPES, "finishes": fin, "house": house_room("", True), "rooms": {"house": [[r"bath|laundry|powder", house_room("bath", True)], [r"bed|closet", house_room("bed", True)], ["", house_room("", True)]], "other": OTHER_ROOMS}}


SOLID_PANEL = "GLZ-SPANDREL"     # the adder for a spandrel or insulated panel in a glass wall
WOOD_LID = "DRY-WOOD"       # board on the joists of a house, which comes with its paint
MORE_FINISH = {"ceiling": ((WOOD_LID, "Gypsum board on joists, painted"), ("CLG-VINYL", "Washable vinyl-faced tile")), "floor": (("FLR-LAM", "Laminate or plank"), ("FLR-BROADLOOM", "Carpet and pad"), ("FLR-QUARRY", "Quarry tile"), ("FLR-SHEET", "Sheet flooring, welded seams")), "walls": (("PNT-WALL-RES", "Paint, in a house"), ("FRP", "Fiberglass panels"))}


OTHER_ROOMS = [[re_, dict(zip(("floor", "ceiling", "base_f", "walls"), v))] for re_, v in (      # finishes a room of any other building starts with
    (r"toilet|rest ?room|wash ?room|bath|shower|locker|^(wo)?men('?s)?\b", ("FLR-PT", "CLG-GWB", "BASE-TILE", "PNT-WALL")), (r"office|conference|meeting|open|board|waiting|training", ("FLR-CPT", "CLG-ACT", "BASE-RB", "PNT-WALL")),
    (r"sanctuary|nave\b|worship|chapel", ("FLR-CPT", "CLG-GWB", "WD-BASE", "PNT-WALL")), (r"^gym|gymnasium", ("FLR-WOOD", "", "BASE-RB", "PNT-WALL")),
    (r"kitchen(?!ette)|dish ?wash|scullery|food prep", ("FLR-QUARRY", "CLG-VINYL", "BASE-TILE", "FRP")),
    (r"mech|elec|storage|stor\b|janitor|garage|shop|warehouse|utility", ("FLR-SEAL", "", "BASE-RB", "PNT-WALL")), ("", ("FLR-LVT", "CLG-ACT", "BASE-RB", "PNT-WALL")))]


def house_room(name, joists=False):
    """Finishes a room of a house starts with, by its name: the same prices Finish the estimate uses for a house. joists: the
    ceiling is board on the joists or trusses, not on metal channels."""
    wet, bed = re.search(r"bath|laundry|powder", name, re.I), re.search(r"bed|closet", name, re.I)
    return {"floor": "FLR-PT" if wet else "FLR-BROADLOOM" if bed else "FLR-LAM", "ceiling": WOOD_LID if joists and bimphase.priced(WOOD_LID) else "CLG-GWB", "base_f": "WD-BASE", "walls": "PNT-WALL-RES" if bimphase.priced("PNT-WALL-RES") else "PNT-WALL"}


def types_of(model):
    T = {t["id"]: t for t in library()["types"]}
    for t in model.get("types") or []:
        T[t["id"]] = t
    return T


def new_model(name="Model"):
    return {"v": 1, "name": name, "levels": [{"id": "L1", "name": "Level 1", "elev": 0.0}, {"id": "L2", "name": "Level 2", "elev": 10.0}],
            "grids": [], "types": [], "els": []}


# ---------------------------------------------------------------- reading what the browser sends
def _f(v, what, lo=-1e5, hi=1e5):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ModelError(f"{what} needs a number.")
    if not math.isfinite(x) or not lo <= x <= hi:
        raise ModelError(f"{what} is out of range.")
    return x


def _pt(v, what):
    if not isinstance(v, (list, tuple)) or len(v) < 2:
        raise ModelError(f"{what} needs a point.")
    return [_f(v[0], what), _f(v[1], what)]


def _poly(v, what, least=3):
    if not isinstance(v, (list, tuple)) or not least <= len(v) <= 500:
        raise ModelError(f"{what} needs at least {least} points.")
    return [_pt(p, what) for p in v]


_ID = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")
_CODE = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")
NUMS = {"height": (0.1, 500), "base": (-200, 500), "offset": (-200, 500), "at": (0, 1e5), "sill": (-200, 500), "w": (0.05, 500), "h": (0.05, 500), "pitch": (0, 48),
        "overhang": (0, 20), "rot": (-3600, 3600), "z": (-200, 500), "dir": (-3600, 3600), "d": (0.05, 500), "rise": (0.1, 200), "tilt": (-200, 200), "cutoff": (0.1, 500)}


def clean_type(t):
    if not isinstance(t, dict) or not _ID.match(str(t.get("id") or "")) or t.get("kind") not in KINDS:
        raise ModelError("A type needs an id and a kind.")
    out = {"id": t["id"], "kind": t["kind"], "name": str(t.get("name") or t["id"])[:120], "color": t.get("color") if re.match(r"^#[0-9A-Fa-f]{6}$", str(t.get("color"))) else "#B0B5B9",
           "custom": True}
    for k in ("ext", "glass", "round", "strip", "open", "caps", "tray", "head", "flex", "back", "web", "ground", "pad", "roofcut", "retain", "lies", "rest", "site", "stop", "onroof", "long"):
        if k in t:
            out[k] = bool(t[k])
    for k in ("w", "d", "h", "z", "sill", "dia", "plf", "pitch", "leaf", "rmax", "tread", "waist", "rail_w", "rail_d", "post_w", "post_s", "gap", "bal_w", "rails", "cover", "space", "l", "part", "deep", "aisle"):
        if t.get(k) is not None:
            out[k] = _f(t[k], k, 0, 1000)
    if t.get("shape") in (bimstair.SHAPES if out["kind"] == "stair" else bimroof.SHAPES):
        out["shape"] = t["shape"]
    if out["kind"] == "shape" and t.get("meets") in bimjoin.MEETS:
        out["meets"] = t["meets"]
    if t.get("build") in bimstair.BUILDS:
        out["build"] = t["build"]
    if t.get("fill") in bimstair.FILLS:
        out["fill"] = t["fill"]
    if out["kind"] in ("column", "beam") and isinstance(t.get("prof"), list) and 2 < len(t["prof"]) <= 80:       # its outline, in parts of w and d
        out["prof"] = [[_f(x, "A section", -1, 1) for x in _pt(p, "A section")] for p in t["prof"]]
        if not G.simple(out["prof"]) or abs(G.area(out["prof"])) < 1e-4:
            raise ModelError(f"{out['name']}: the section's outline crosses itself.")
    if t.get("shell") in ("roof", "wall", "column", "rafter"):      # part of a metal building (bimmetal.py)
        out["shell"] = t["shell"]
    if t.get("use") in ("house", "both"):
        out["use"] = t["use"]
    if t.get("sys"):
        out["sys"] = str(t["sys"])[:40]
    if isinstance(t.get("grid"), dict) and out["kind"] == "wall":
        out["grid"] = _grid(t["grid"])
    if t.get("layers"):
        out["layers"] = [{"name": str(x.get("name") or "Layer")[:80], "t": _f(x.get("t") or 0, "Layer thickness", 0, 120)} for x in t["layers"][:20]]
        out["thick"] = round(sum(x["t"] for x in out["layers"]), 4)
        if out["thick"] < .1:
            raise ModelError(f"{out['name']}: the layers add up to less than 1/8 in.")
    out["cost"] = _costs(t.get("cost"), out["name"])
    if t.get("demo"):                           # what taking one out costs (bimphase.py)
        out["demo"] = _costs(t["demo"], out["name"])
    if out["kind"] == "ceiling" and isinstance(t.get("tile"), list) and len(t["tile"]) == 2:
        out["tile"] = [_f(x, "Tile size", .5, 20) for x in t["tile"]]
    if out["kind"] == "item" and out.get("site") and t.get("draw") in {x.get("draw") for x in bimlot.TYPES} - {None}:
        out["draw"] = t["draw"]
    if out["kind"] == "item" and t.get("fig") in bimlook.FIGS:
        out["fig"] = t["fig"]
    if t.get("look") and out["kind"] == "item":           # the shape an opened object had (bimfix.py)
        try:
            bimfix.unpack(t["look"])
        except (TypeError, ValueError):
            raise ModelError(f"{out['name']}: its shape cannot be read.") from None
        out["look"] = t["look"]
    if isinstance(t.get("feed"), dict) and out["kind"] == "item":
        f = t["feed"]
        out["feed"] = {"kind": "pipe" if f.get("kind") == "pipe" else "duct", "sys": str(f.get("sys") or "")[:40], "reach": _f(f.get("reach") or 10, "Reach", .5, 100), "dia": _f(f.get("dia") or 1, "Connection size", .1, 60)}
    if isinstance(t.get("sizes"), list) and out["kind"] in ("duct", "pipe"):
        out["sizes"] = []
        for x in t["sizes"][:60]:
            if not isinstance(x, dict) or not x.get("n"):
                raise ModelError(f"{out['name']}: a size needs a name.")
            y = {"n": str(x["n"])[:30], **{f: _f(x[f], "Size", .05, 1000) for f in ("dia", "w", "d", "feeds") if x.get(f)}}
            if not y.get("dia") and not (y.get("w") and y.get("d")):
                raise ModelError(f"{out['name']}: size {y['n']} needs a diameter, or a width and depth.")
            if x.get("cost"):
                y["cost"] = _costs(x["cost"], out["name"])
            out["sizes"].append(y)
        if t.get("size"):
            out["size"] = str(t["size"])[:30]
    if out["kind"] in ("wall", "floor", "ceiling", "roof") and not out.get("thick"):
        raise ModelError(f"{out['name']} needs at least one layer.")
    return out


def _costs(rows, name):
    out = []
    for c in (rows or [])[:30]:
        if not isinstance(c, (list, tuple)) or len(c) != 3 or not _CODE.match(str(c[0])) or c[1] not in MEASURES:
            raise ModelError(f"{name}: a cost line needs an assembly, a measure and a factor.")
        out.append([str(c[0]), c[1], _f(c[2], "Cost factor", 0, 1e4)])
    return out


def _grid(g):
    """A glass wall's mullions: how wide they are, and either their spacing (v, h: 0 for none) or the ones measured from an
    opened model, as "bars": ["v", place along the wall, foot, head] or ["h", height, start, end]."""
    out = {"w": _f(g.get("w") or .17, "Mullion width", .02, 2)}
    if isinstance(g.get("bars"), list):
        out["bars"] = [["v" if b[0] == "v" else "h", *(_f(x, "A mullion", -50, 5000) for x in b[1:4])] for b in g["bars"][:400] if isinstance(b, (list, tuple)) and len(b) == 4]
    else:
        for k in ("v", "h"):
            x = _f(g.get(k) or 0, "Mullion spacing", 0, 500)
            out[k] = x if x >= .5 else 0
    return out


def _roof_parts(e, o):
    """A roof's own side slopes, raised or lowered points, dormers and the roofs it is joined to."""
    sides = e.get("edges")
    if isinstance(sides, list) and any(sides) and len(sides) == len(o["poly"]):
        rows = []
        for x in sides:
            x = x if isinstance(x, dict) else {}
            r = {n: _f(x[n], "A roof side", lo, hi) for n, lo, hi in (("pitch", 0, 48), ("up", -50, 50), ("over", 0, 20)) if x.get(n) not in (None, "")}
            if x.get("on") is not None:
                r["on"] = bool(x["on"])
            rows.append(r or None)
        if G.area(o["poly"]) < 0:       # sides are kept counter-clockwise, the way the roof is built
            n = len(rows)
            rows = [rows[(n - 2 - i) % n] for i in range(n)]
        o["edges"] = rows
    if G.area(o["poly"]) < 0:
        o["poly"] = o["poly"][::-1]
    if o.get("shape") == "kept":
        F = e.get("faces")
        if not isinstance(F, list) or not 1 <= len(F) <= 500 or any(not isinstance(f, list) or not 3 <= len(f) <= 200 for f in F):
            raise ModelError("A roof kept as opened needs its faces.")
        o["faces"] = [[[*_pt(p, "A roof face"), _f(p[2] if len(p) > 2 else 0, "A roof face", -500, 500)] for p in f] for f in F]
    if e.get("pts"):
        o["pts"] = [[*_pt(p, "A roof point"), _f(p[2] if len(p) > 2 else 0, "A roof point's height", -100, 100)] for p in e["pts"][:60]]
    if e.get("dormers"):
        o["dormers"] = [{"p": _pt(d.get("p"), "A dormer"), "w": _f(d.get("w") or 6, "Dormer width", 1, 60), **({"h": _f(d["h"], "Dormer height", .5, 30)} if d.get("h") not in (None, "") else {}), "shape": "shed" if d.get("shape") == "shed" else "gable",
                         **({"pitch": _f(d["pitch"], "Dormer slope", 0, 48)} if d.get("pitch") not in (None, "") else {})} for d in e["dormers"][:30]]
    if e.get("join"):
        o["join"] = [str(x)[:40] for x in e["join"][:20]]


def clean(m):
    """The model with every field checked; anything unknown is left out. Raises ModelError with a message to show."""
    if not isinstance(m, dict):
        raise ModelError("That is not a model.")
    out = {"v": 1, "name": str(m.get("name") or "Model")[:120], "levels": [], "grids": [], "types": [clean_type(t) for t in (m.get("types") or [])[:300]], "els": []}
    seen = set()
    for l in m.get("levels") or []:
        if not _ID.match(str(l.get("id") or "")) or l["id"] in seen:
            raise ModelError("Every level needs its own id.")
        seen.add(l["id"])
        out["levels"].append({"id": l["id"], "name": str(l.get("name") or l["id"])[:60], "elev": _f(l.get("elev"), "Level elevation", -1000, 5000)})
    if not out["levels"]:
        raise ModelError("A model needs at least one level.")
    if m.get("use") == "house":                 # its lists start with what a house uses
        out["use"] = "house"
    if m.get("access"):                         # the wheelchair access list is on (bimaccess.py)
        out["access"] = True
    out["levels"].sort(key=lambda l: l["elev"])
    if any(b["elev"] - a["elev"] < .5 for a, b in zip(out["levels"], out["levels"][1:])):
        raise ModelError("Two levels are closer than 6 inches.")
    for g in (m.get("grids") or [])[:200]:
        out["grids"].append({"id": str(g.get("id"))[:40], "name": str(g.get("name") or "")[:12], "a": _pt(g.get("a"), "Grid line"), "b": _pt(g.get("b"), "Grid line")})
    T = types_of(out)
    els = m.get("els") or []
    if len(els) > MAX_ELEMENTS:
        raise ModelError(f"A model holds up to {MAX_ELEMENTS:,} objects.")
    ids = set()
    for e in els:
        k = e.get("kind")
        if k not in KINDS or not _ID.match(str(e.get("id") or "")) or e["id"] in ids:
            raise ModelError("An object has no kind or repeats an id.")
        ids.add(e["id"])
        o = {"id": e["id"], "kind": k}
        if k != "room":
            t = T.get(e.get("type"))
            if not t or t["kind"] != k:
                raise ModelError(f"Object {e['id']} uses a type that is not in the library.")
            o["type"] = e["type"]
        if k in ("door", "window"):
            o["host"] = str(e.get("host"))
            o["flip"] = int(e.get("flip") or 0) % 4
        else:
            if e.get("level") not in seen:
                raise ModelError(f"Object {e['id']} is on a level that is gone.")
            o["level"] = e["level"]
        for n, (lo, hi) in NUMS.items():
            if e.get(n) not in (None, "") and not isinstance(e.get(n), (list, tuple)):
                o[n] = _f(e[n], n, lo, hi)
        if k in ("wall", "beam") or k == "footing" and T[o["type"]].get("strip"):
            o["a"], o["b"] = _pt(e.get("a"), k), _pt(e.get("b"), k)
            if math.dist(o["a"], o["b"]) < .05:
                raise ModelError(f"A {k} is too short.")
        elif k in ("floor", "ceiling", "roof"):
            o["poly"] = [list(p) for p in G.clean(_poly(e.get("poly"), k))]
            if len(o["poly"]) < 3 or abs(G.area(o["poly"])) < .05 or not G.simple(o["poly"]):
                raise ModelError(f"A {k} outline crosses itself or has no area.")
            if k in ("floor", "ceiling"):
                o["holes"] = [_poly(h, "An opening") for h in (e.get("holes") or [])[:50]]
                if k == "ceiling" and e.get("p"):       # fills the closed space around this point: see follow()
                    o["p"] = _pt(e["p"], "A ceiling")
                    if e.get("gaps"):
                        o["gaps"] = [_poly(h, "An opening") for h in e["gaps"][:20]]
                if k == "ceiling" and e.get("vault") not in (None, "", 0):      # slopes with the roof over it, this many inches in 12
                    o["vault"] = round(_f(e["vault"], "A ceiling slope", 0, 48), 3)
            elif e.get("shape") in bimroof.SHAPES:
                o["shape"] = e["shape"]
            if k == "roof":
                if e.get("holes"):               # openings cut through it, for skylights, hatches and shafts
                    o["holes"] = [_poly(h, "An opening") for h in e["holes"][:20]]
                o["turn"] = bool(e.get("turn"))
                _roof_parts(e, o)
                if e.get("edge") in bimroof.EDGES and o.get("shape", T[o["type"]].get("shape") or "flat") in ("flat", "shaped"):       # what finishes its rim besides coping
                    o["edge"] = e["edge"]
                    if e["edge"] == "parapet":
                        o["rim"] = _f(e.get("rim") or bimroof.RIM, "Parapet height", .3, 15)
        elif k in ("duct", "pipe"):
            o["path"] = _poly(e.get("path"), k, 2)
            if e.get("zs"):                     # a height at every corner, for a run with risers
                if not isinstance(e["zs"], list) or len(e["zs"]) != len(o["path"]):
                    raise ModelError(f"A {k} with risers needs a height at every point.")
                zs = [_f(x, "A run's height", -200, 500) for x in e["zs"]]
                if max(zs) - min(zs) > .01:
                    o["zs"] = zs
                o["z"] = zs[0]
            if isinstance(e.get("shut"), list):     # where an end meets a cap, a fixture or a machine: not an open end while it stays there
                o["shut"] = [[_f(x, "A run's end", -1e6, 1e6) for x in p[:3]] for p in e["shut"][:2] if isinstance(p, (list, tuple)) and len(p) == 3]
            if e.get("size") and any(x["n"] == e["size"] for x in T[o["type"]].get("sizes") or []):
                o["size"] = str(e["size"])
        elif k == "shape":
            if T[o["type"]].get("ground"):          # the ground itself (bimsite.py)
                bimsite.clean(e, o, _f, _pt, _poly, ModelError)
            else:
                bimshape.clean(e, o, _f, _pt, _poly, ModelError)
                if isinstance(e.get("from"), str) and len(e["from"]) <= 40:      # the slab this pad was made under
                    o["from"] = e["from"]
                if e.get("curb") in bimlot.CURBS and T[o["type"]].get("pad") and o["form"] == "pull":
                    o["curb"] = e["curb"]
                if e.get("lies") and T[o["type"]].get("pad") and o["form"] == "pull":      # on the ground as it slopes (bimsite.lay)
                    o["lies"] = True
                    if isinstance(e.get("over"), str) and len(e["over"]) <= 40:         # the ground this lawn covers
                        o["over"] = e["over"]
                    for x in ("taper", "fall"):
                        o.pop(x, None)
            if e.get("meets") in bimjoin.MEETS:
                o["meets"] = e["meets"]
        elif k == "railing":
            if e.get("stair"):
                o["stair"], o["side"] = str(e["stair"])[:40], "right" if e.get("side") == "right" else "left"
            else:
                o["path"] = [_pt(p, "Railing") for p in _rail(e.get("path"))]
                if e.get("holds"):              # it stands on the retaining walls round this pad
                    o["holds"] = str(e["holds"])[:40]
                if e.get("rim"):                # it stands round the floor opening over this stair
                    o["rim"] = str(e["rim"])[:40]
                if e.get("rise"):               # heights above the level at each point, for a railing that slopes
                    if not isinstance(e["rise"], list) or len(e["rise"]) != len(o["path"]):
                        raise ModelError("A sloping railing needs a height at every point.")
                    o["rise"] = [_f(x, "A railing's height", -500, 500) for x in e["rise"]]
        elif k not in ("door", "window"):
            o["p"] = _pt(e.get("p"), k)
            if k == "item" and e.get("row") and T[o["type"]].get("draw") == "stall":        # stalls side by side
                o["row"] = int(_f(e["row"], "Stalls in a row", 1, 100))
            if k == "item" and e.get("cfm"):
                o["cfm"] = _f(e["cfm"], "An outlet's airflow", 1, 100000)
            if k == "item" and e.get("cover"):
                o["cover"] = _f(e["cover"], "A head's coverage", 10, 2000)
        if k == "stair":
            bimstair.clean(e, o, T[o["type"]], _f)
        if k == "wall" and e.get("bulge"):          # curved: see bimarc.py
            v = _f(e["bulge"], "A wall's curve", -8, 8)
            if abs(v) > .004:
                o["bulge"] = v
                if bimarc.of(o).R < T[o["type"]]["thick"] / 24 + .1:
                    raise ModelError("That curve is too tight for the wall's thickness.")
        if k == "wall" and e.get("holds") and T[o["type"]].get("retain"):      # a retaining wall BidLine put round this pad
            o["holds"] = str(e["holds"])[:40]
        if k == "wall" and e.get("indoors"):
            o["indoors"] = True
        if k == "wall" and e.get("liner") in bimphase.LINER and e.get("phase") != "demo" and not e.get("bulge") and bimphase.bare(T[o["type"]]):
            o["liner"] = e["liner"]             # studs and board on its room side
        if e.get("skin") in T and e.get("phase") == "old" and k in bimphase.COVER and T[e["skin"]]["kind"] == k and bimphase.cover(T[e["skin"]]) and bimphase.cover(T[o["type"]]):
            o["skin"] = e["skin"]               # it stays and gets this type's covering
        if k == "wall" and T[o["type"]].get("retain"):
            bimretain.clean(e, o, _f, _pt, ModelError)
        if k == "wall" and e.get("roof"):
            o["roof"] = str(e["roof"])[:40]
        if k == "wall" and e.get("top") in seen and not o.get("height"):       # the top stays at a level, whatever its elevation
            o["top"] = e["top"]
        if k in ("floor", "roof") and e.get("follow") in seen:                 # the outline stays on the outside of that level's walls
            o["follow"] = e["follow"]
            if e.get("part"):
                o["part"] = True
        if k == "wall" and isinstance(e.get("grid"), dict) and T[o["type"]].get("glass"):
            o["grid"] = _grid(e["grid"])
        if k == "wall" and isinstance(e.get("panels"), list) and T[o["type"]].get("glass") and "bars" not in (o.get("grid") or {}):
            cells = sorted({(int(c[0]), int(c[1])) for c in e["panels"][:2000] if isinstance(c, (list, tuple)) and len(c) == 2 and all(isinstance(x, int) and 0 <= x < 500 for x in c)})
            if cells:                       # panels of a glass wall that are solid: [bay along the wall, row up from the foot]
                o["panels"] = [list(c) for c in cells]
        if k == "wall" and e.get("prof"):       # a top that is not level: [part of the length, height above the foot]
            if not isinstance(e["prof"], list) or not 2 <= len(e["prof"]) <= 80:
                raise ModelError("A wall's top needs 2 to 80 points.")
            pr = [[_f(p[0], "Wall top", 0, 1), _f(p[1], "Wall top", 0, 500)] for p in e["prof"] if isinstance(p, (list, tuple)) and len(p) == 2]
            if len(pr) != len(e["prof"]) or any(b[0] < a[0] for a, b in zip(pr, pr[1:])) or max(p[1] for p in pr) < .1:
                raise ModelError("A wall's top is not a line from one end to the other.")
            o["prof"], o["height"] = pr, max(p[1] for p in pr)
        if k == "room":
            for n in ("name", "number", "floor", "ceiling", "base_f", "walls"):
                if e.get(n):
                    o[n] = str(e[n])[:60]
            if e.get("liner") in bimphase.LINER:
                o["liner"] = e["liner"]         # studs and board on the concrete and block walls round it
            if isinstance(e.get("strip"), list) and any(x in bimphase.STRIP for x in e["strip"]):
                o["strip"] = [x for x in bimphase.STRIP if x in e["strip"]]
                if "walls" in o["strip"] and isinstance(e.get("rebuild"), list) and any(x in bimphase.REBUILD for x in e["rebuild"]):
                    o["rebuild"] = [x for x in bimphase.REBUILD if x in e["rebuild"]]
            if e.get("phase") == "old":          # its finishes stay as they are
                o["phase"] = "old"
                if isinstance(e.get("redo"), list) and any(f in bimphase.FINISHES and o.get(f) for f in e["redo"]):        # but these are new
                    o["redo"] = [f for f in bimphase.FINISHES if f in e["redo"] and o.get(f)]
        elif e.get("phase") in ("old", "demo"):        # existing, or existing and coming out (bimphase.py)
            o["phase"] = e["phase"]
        if e.get("mark"):
            o["mark"] = str(e["mark"])[:24]
        bimunits.mark(e, o)                     # rooms that repeat
        if e.get("deck"):                       # one part of a deck or porch: the id of its floor
            o["deck"] = str(e["deck"])[:40]
            if k == "floor" and isinstance(e.get("made"), dict):       # what was asked for, so it can be built again another way
                w = e["made"]
                o["made"] = {"floor": str(w.get("floor") or "")[:40], "g": _f(w.get("g") or 0, "The ground under a deck", 0, 200), "w": _f(w.get("w") or 4, "The width of the steps", 1, 100),
                             "steps": w["steps"] if w.get("steps") in ("front", "left", "right") else "", "rail": w["rail"] if w.get("rail") in ("all", "none") else "", "roof": bool(w.get("roof"))}
        if e.get("set") and k in ("beam", "column", "footing"):        # laid out together for this floor or roof (bimjoist.py)
            o["set"] = str(e["set"])[:40]
            if k != "beam" and isinstance(e.get("load"), (int, float)) and 0 < e["load"] < 2e7:      # what its own floor puts on it, lb
                o["load"] = round(float(e["load"]))
            if e.get("infill") and k == "beam":
                o["infill"] = True
        if k in ("floor", "roof") and isinstance(e.get("frame"), dict):      # the joists inside it: their direction and spacing
            o["frame"] = {"dir": _f(e["frame"].get("dir") or 0, "The joists' direction", -360, 360), "oc": _f(e["frame"].get("oc") or 1, "The joists' spacing", .3, 60), "name": str(e["frame"].get("name") or "Joists")[:40]}
            if k == "roof" and isinstance(e["frame"].get("lines"), list):      # under a roof of several sides they run several ways: each one, for the drawings
                ln = [[round(_f(v, "A joist", -1e6, 1e6), 2) for v in x] for x in e["frame"]["lines"][:1500] if isinstance(x, (list, tuple)) and len(x) == 4]
                if ln:
                    o["frame"]["lines"] = ln
        out["els"].append(o)
    if isinstance(m.get("views"), list) and m["views"]:      # ways of looking at the model, kept by name
        out["views"] = [_view(v, seen) for v in m["views"][:60] if isinstance(v, dict)]
    if m.get("cuts"):                           # lines whose sections and elevations are drawn (bimcut.py)
        out["cuts"] = bimcut.clean(m["cuts"], _f, _pt, ModelError)
    if m.get("details"):                        # parts drawn larger on the detail sheets (bimdetail.py)
        out["details"] = bimdetail.clean(m["details"], seen, {c["id"] for c in out.get("cuts") or []}, _f)
        if not out["details"]:
            del out["details"]
    if m.get("revs"):                           # revisions of the sheets and the clouds round what changed (bimrevs.py)
        import bimrevs
        out["revs"], cl = bimrevs.clean(m["revs"], m.get("clouds"), {l["id"] for l in out["levels"]})
        if cl:
            out["clouds"] = cl
        if not out["revs"]:
            del out["revs"]
    if m.get("lists"):                          # schedules of your own (bimlists.py)
        import bimlists
        out["lists"] = bimlists.clean(m["lists"], {*KINDS, "unit", "retain"}, {l["id"] for l in out["levels"]}, [*LABEL.values(), "Units", "Retaining walls"])
        if not out["lists"]:
            del out["lists"]
    if m.get("pictures"):                       # 3D pictures kept for sheets: the picture itself is a file beside the project (bimserver)
        pics = []
        for x in m["pictures"][:12] if isinstance(m["pictures"], list) else []:
            if isinstance(x, dict) and _ID.match(str(x.get("id") or "")) and all(y["id"] != x["id"] for y in pics):
                pics.append({"id": str(x["id"]), "name": str(x.get("name") or "3D picture")[:60].strip() or "3D picture", "w": int(_f(x.get("w") or 0, "A picture's width", 16, 8000)), "h": int(_f(x.get("h") or 0, "A picture's height", 16, 8000))})
        if pics:
            out["pictures"] = pics
    if m.get("trace"):                          # drawing sheets and photos laid under a level to draw over (bimtrace.py)
        import bimtrace
        out["trace"] = bimtrace.clean(m["trace"], {l["id"] for l in out["levels"]}, _f, ModelError, _ID)
        if not out["trace"]:
            del out["trace"]
    if m.get("layouts"):                        # sheets laid out by hand (bimpaper.py)
        import bimpaper
        out["layouts"] = bimpaper.clean(m["layouts"], seen, {c["id"] for c in out.get("cuts") or []}, {d["id"] for d in out.get("details") or []}, {x["id"] for x in out.get("pictures") or []})
        if not out["layouts"]:
            del out["layouts"]
    if m.get("alts"):                           # alternates: named sets of objects priced apart from the base bid (alternates below)
        have, alts = {e["id"] for e in out["els"]}, []
        for a in m["alts"][:40] if isinstance(m["alts"], list) else []:
            if not isinstance(a, dict) or not _ID.match(str(a.get("id") or "")) or any(x["id"] == a["id"] for x in alts):
                continue
            ids = sorted({str(i) for i in a.get("ids") or [] if str(i) in have})
            if ids:
                alts.append({"id": str(a["id"]), "name": str(a.get("name") or "Alternate")[:60].strip() or "Alternate", "kind": "add" if a.get("kind") == "add" else "deduct", "ids": ids})
        if alts:
            out["alts"] = alts
            if m.get("alts_print") is True:      # they print in the proposal only when this is switched on
                out["alts_print"] = True
    if m.get("marks_on"):                       # notes and dimensions placed on the plans (bimnotes.py)
        out["marks_on"] = bimnotes.clean(m["marks_on"], seen, {c["id"] for c in out.get("cuts") or []})
        if not out["marks_on"]:
            del out["marks_on"]
    if isinstance(m.get("taken"), dict):        # objects of an opened model that were made editable here
        out["taken"] = {str(k): sorted({int(i) for i in v if isinstance(i, int) and i >= 0})[:20000] for k, v in list(m["taken"].items())[:50] if re.match(r"^r[0-9a-f]{8}$", str(k)) and isinstance(v, list)}
    walls = {e["id"] for e in out["els"] if e["kind"] == "wall"}
    steps = {e["id"]: e["level"] for e in out["els"] if e["kind"] == "stair"}
    out["els"] = [e for e in out["els"] if (e["kind"] not in ("door", "window") or e["host"] in walls) and (not e.get("stair") or e["stair"] in steps)]   # an opening goes with its wall, a railing with its stair
    for e in out["els"]:
        if e.get("stair"):
            e["level"] = steps[e["stair"]]
    if units := bimunits.clean(m.get("units"), out["els"]):
        out["units"] = units
    tags = bimtags.clean(m.get("tags"), out["els"], _f)       # what is tagged on the plans (bimtags.py)
    if tags:
        out["tags"] = tags
    return out


def _rail(path):
    if not isinstance(path, list) or not 2 <= len(path) <= 400:
        raise ModelError("A railing needs at least two points.")
    return path


def _view(v, levels):
    out = {"id": str(v.get("id") or "")[:40], "name": str(v.get("name") or "View")[:60], "level": v.get("level") if v.get("level") in levels else None, "panes": v["panes"] if v.get("panes") in ("plan", "split", "3d") else "split",
           "lv3": v["lv3"] if v.get("lv3") in ("all", "upto", "one", "apart") else "all", "kinds": [str(x)[:40] for x in (v.get("kinds") or [])[:80]], "hid": [str(x)[:60] for x in (v.get("hid") or [])[:3000]]}
    if v.get("by") in ("price", "trade", "cost", "type", "phase"):       # what the building is colored by (bimcolor.py)
        out["by"] = v["by"]
    p, c = v.get("plan"), v.get("cam")
    if isinstance(p, list) and len(p) == 3:
        out["plan"] = [_f(x, "A view", -1e7, 1e7) for x in p]
    if isinstance(c, dict) and isinstance(c.get("t"), list) and len(c["t"]) == 3:
        out["cam"] = {"t": [_f(x, "A view", -1e6, 1e6) for x in c["t"]], **{k: _f(c.get(k) or 0, "A view", -1e6, 1e6) for k in ("yaw", "pitch", "dist")}, "ortho": bool(c.get("ortho"))}
    if isinstance(v.get("clip"), list) and len(v["clip"]) == 2:
        out["clip"] = [[_f(x, "A view", -1e6, 1e6) for x in q[:3]] for q in v["clip"]]
    return out


def _wall_tops(model, order):
    """How high the walls of each level reach: to the next level, and to the level of each roof for the walls that run up to one."""
    at = {l["id"]: l["elev"] for l in order}
    out = {a["id"]: b["elev"] for a, b in zip(order, order[1:])} | {e["id"]: at[e["level"]] + float(e.get("offset") or 0) for e in model["els"] if e["kind"] == "roof" and e["level"] in at}
    rims = {e["id"]: e for e in model["els"] if e.get("edge") == "parapet" and e["kind"] == "roof" and e["id"] in out}
    if rims:                                    # the outside walls that stand past a roof as its parapet
        T = types_of(model)
        for w in model["els"]:
            r = rims.get(w.get("roof")) if w["kind"] == "wall" else None
            if r and bimroof.carries(w, T[w["type"]]):
                out[("rim", w["id"])] = out[r["id"]] + T[r["type"]].get("thick", 0) / 12 + float(r["rim"])
    return out


def _stand(e, levels, above):
    """A wall's foot and top elevations."""
    lev = levels[e["level"]]
    z0 = lev["elev"] + float(e.get("base") or 0)
    if e.get("height"):
        return z0, z0 + float(e["height"])
    if e.get("top") in levels:
        return z0, levels[e["top"]]["elev"]
    if ("rim", e["id"]) in above:
        return z0, above[("rim", e["id"])]
    top = above.get(e["level"], lev["elev"] + 10)
    return z0, max(top, above[e["roof"]]) if e.get("roof") in above else top      # past a mezzanine, up to its roof


def _beside(e, s, tops, els, phase):
    """Length of a flat roof's outline that another flat roof carries on from, no lower than this one, in feet."""
    out, P = 0.0, s.outline
    for i, a in enumerate(P):
        b = P[(i + 1) % len(P)]
        L = math.dist(a, b)
        if L < .05:
            continue
        u, got = ((b[0] - a[0]) / L, (b[1] - a[1]) / L), []
        for o in els:
            x = tops.get(o["id"])
            if o is e or not x or x.shape != "flat" or "demo" in (phase.get(o["id"]), phase.get(e["id"])) or x.under(x.outline[0]) < s.under(a) - .3:
                continue
            for j, c in enumerate(x.outline):
                d = x.outline[(j + 1) % len(x.outline)]
                far = [abs((p[0] - a[0]) * u[1] - (p[1] - a[1]) * u[0]) for p in (c, d)]
                t0, t1 = sorted((p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1] for p in (c, d))
                if max(far) < .75 and min(L, t1) - max(0.0, t0) > .5:
                    got.append((max(0.0, t0), min(L, t1)))
        end = 0.0
        for t0, t1 in sorted(got):
            out += max(0.0, t1 - max(t0, end))
            end = max(end, t1)
    return out


def follow(model):
    """Moves the outlines of floors and roofs that follow walls to where those walls are now. Returns how many changed."""
    es, fills = [e for e in model["els"] if e.get("follow") and e.get("phase") != "demo"], [e for e in model["els"] if e["kind"] == "ceiling" and e.get("p")]
    if not es and not fills:
        return 0
    T, levels = types_of(model), {l["id"]: l for l in model["levels"]}
    order = sorted(model["levels"], key=lambda l: l["elev"])
    above = _wall_tops(model, order)
    every = [{**e, "_z": _stand(e, levels, above)} for e in model["els"] if e["kind"] == "wall"]
    walls, stood = [e for e in every if e.get("phase") != "demo"], [e for e in every if e.get("phase")]
    half = {w["id"]: T[w["type"]]["thick"] / 24 for w in every}
    rings, n, inside = {}, 0, {}
    for e in fills:                     # ceilings that fill a room stay inside its walls
        if e["level"] not in inside:
            inside[e["level"]] = [(inner, inh) for _, _, _, inner, inh in _inner(_closing(walls, levels[e["level"]], T, half), half)]
        got = min((s for s in inside[e["level"]] if G.inside(e["p"], s[0])), key=lambda s: abs(G.area(s[0])), default=None)
        if not got:
            continue
        r4 = lambda ring: [[round(float(c), 4) for c in p] for p in ring]
        new, gaps = r4(G.ccw(G.straight(got[0]))), [r4(h) for h in got[1]]
        if new != e["poly"] or gaps != (e.get("gaps") or []):
            e["poly"], n = new, n + 1
            if gaps:
                e["gaps"] = gaps
            else:
                e.pop("gaps", None)
    for e in es:
        l = levels.get(e["follow"])
        if not l:
            continue
        was = e.get("phase") == "old"           # what stands follows the walls it was built with, not an addition's
        if (l["id"], was) not in rings:
            rings[l["id"], was] = [s["poly"] for s in _shells(_closing(stood if was else walls, l, T, half), half, l["id"])]
        rings_ = rings[l["id"], was]
        if e.get("part"):                       # an addition: up to what stands there already
            rings_ = [q for r in rings_ for q in G.minus(r, [x["poly"] for x in model["els"] if x["kind"] == e["kind"] and x["level"] == e["level"] and x.get("phase") == "old" and x.get("poly")])]
        old = G.ccw(e["poly"])
        c = [sum(p[k] for p in old) / len(old) for k in (0, 1)]
        near = [r for r in rings_ if G.inside(c, r) or any(G.inside(p, old) for p in r) or any(G.inside(p, r) for p in old)]
        if not near:
            continue
        new = G.ccw(max(near, key=lambda r: abs(G.area(r))))
        if len(new) == len(old):         # keep the sides in their order, so each keeps its slope
            k = min(range(len(new)), key=lambda k: sum(math.dist(new[(i + k) % len(new)], old[i]) for i in range(len(old))))
            new = new[k:] + new[:k]
            if max(math.dist(p, q) for p, q in zip(new, old)) < .003:
                continue
        elif e.get("edges"):
            del e["edges"]
        e["poly"] = [[round(float(x), 4) for x in p] for p in new]
        n += 1
    return n


def settle(model):
    """Everything that follows something else, brought up to date after an edit: outlines first, then notes and dimensions."""
    follow(model)
    bimnotes.tie(model)


def cut_rooms(model, sol):
    """The rooms as bimcut.view() names them."""
    lev, mk = {l["id"]: l["elev"] for l in model["levels"]}, marks(model)
    E = {e["id"]: e for e in model["els"]}
    return [{"name": E[i].get("name") or "Room", "sub": mk.get(i, ""), "poly": r["plan"]["poly"], "z": lev[r["level"]], "h": r["q"].get("height")}
            for i, r in sol["els"].items() if r["kind"] == "room" and (r.get("plan") or {}).get("poly")]


def annotations(model, sol, level):
    """The notes and dimensions placed on one level's plan, ready to draw in feet: see bimnotes.drawn()."""
    return bimnotes.drawn(model, level)


# ---------------------------------------------------------------- walls
def _ends(walls, thick):
    """Where each wall's two faces stop: joined at corners, butted into the wall it runs into, square when free.
    {wall id: outline} in plan, counter-clockwise, and {wall id: (s0, s1)} along its center line."""
    W = {}
    for w in walls:
        a, b = w["a"], w["b"]
        L = math.dist(a, b)
        r = thick[w["id"]] / 2 + .1
        u, h, c = ((b[0] - a[0]) / L, (b[1] - a[1]) / L), thick[w["id"]] / 2, bimarc.of(w)
        X, Y = zip(*(c.p if c else (a, b)))
        W[w["id"]] = {"bb": (min(X) - r, min(Y) - r, max(X) + r, max(Y) + r), "a": a, "b": b, "L": L, "u": u, "h": h, "z": w["_z"], "bow": c,
                      "ua": c.way_at(0) if c else u, "ub": c.way_at(c.L) if c else u, "f": h * c.k if c else h}      # the way it runs at each end, and how far its faces are there
    out = {}
    touch = lambda p, q: math.dist(p, q) < .05
    ids = list(W)
    bb = np.array([W[i]["bb"] for i in ids]) if ids else np.zeros((0, 4))
    for i in ids:
        w = W[i]
        corner = {}
        for end in (0, 1):
            P = w["b"] if end else w["a"]
            d = (-w["ub"][0], -w["ub"][1]) if end else w["ua"]     # from the joint into this wall
            n = (-d[1], d[0])                                    # to the left of d
            mates, host = [], None
            for j in (ids[x] for x in np.nonzero((bb[:, 0] <= P[0]) & (bb[:, 1] <= P[1]) & (bb[:, 2] >= P[0]) & (bb[:, 3] >= P[1]))[0]):
                if j == i:
                    continue
                v = W[j]
                if v["z"][0] >= w["z"][1] - .01 or v["z"][1] <= w["z"][0] + .01:
                    continue
                if touch(v["a"], P):
                    mates.append((v["ua"], v["f"]))
                elif touch(v["b"], P):
                    mates.append(((-v["ub"][0], -v["ub"][1]), v["f"]))
                elif v["bow"]:
                    t, off = v["bow"].flat(P)
                    vu = v["bow"].way_at(t)
                    if 0 < t < v["bow"].L and abs(off) <= v["h"] + .05 and abs(d[1] * vu[0] - d[0] * vu[1]) > .25:
                        host = {**v, "a": v["bow"].at(t), "u": vu, "h": v["f"]}
                else:
                    t = (P[0] - v["a"][0]) * v["u"][0] + (P[1] - v["a"][1]) * v["u"][1]
                    off = (P[0] - v["a"][0]) * -v["u"][1] + (P[1] - v["a"][1]) * v["u"][0]
                    if 0 < t < v["L"] and abs(off) <= v["h"] + .05 and abs(d[1] * v["u"][0] - d[0] * v["u"][1]) > .25:
                        host = v
            side = {+1: (P[0] + n[0] * w["f"], P[1] + n[1] * w["f"]), -1: (P[0] - n[0] * w["f"], P[1] - n[1] * w["f"])}
            mid = tuple(P)
            if mates:
                ang = lambda e: math.atan2(d[0] * e[1] - d[1] * e[0], d[0] * e[0] + d[1] * e[1]) % (2 * math.pi)
                mates.sort(key=lambda m: ang(m[0]))
                for sgn, (e, h) in ((+1, mates[0]), (-1, mates[-1])):   # the wall next to our left face, and to our right
                    q = (P[0] + e[1] * h * sgn, P[1] - e[0] * h * sgn)
                    m = G._meet(side[sgn], d, q, e)
                    if m and math.dist(m, P) <= 4 * (w["h"] + h):
                        side[sgn] = m
            elif host:
                hn = (-host["u"][1], host["u"][0])
                s = 1 if d[0] * hn[0] + d[1] * hn[1] > 0 else -1
                q = (host["a"][0] + hn[0] * host["h"] * s, host["a"][1] + hn[1] * host["h"] * s)
                hits = [G._meet(x, d, q, host["u"]) for x in (side[1], side[-1], P)]
                if all(hits) and all(math.dist(x, P) < 4 * (host["h"] + w["h"]) + .1 for x in hits):
                    side[1], side[-1], mid = hits
            if w["bow"] and not mates and not host:             # a free end is cut square to the curve
                side = {k: w["bow"].at(w["bow"].L if end else 0, k * w["h"] * (-1 if end else 1)) for k in (1, -1)}
            corner[end] = (side[1], mid, side[-1])
        l0, m0, r0 = corner[0]
        r1, m1, l1 = corner[1]      # seen from the far end, left and right change places
        if w["bow"]:                # rolled out flat: everything on the wall is worked out there and bent at the end
            c = w["bow"]
            ring = G.clean([c.flat(p) for p in (m0, r0, r1, m1, l1, l0)], 1e-5)
            if G.area(ring) <= 0 or ring[0][0] > c.L / 2:
                ring = [(0, -w["h"]), (c.L, -w["h"]), (c.L, w["h"]), (0, w["h"])]
            S = [p[0] for p in ring]
            out[i] = {**w, "a": (0.0, 0.0), "b": (c.L, 0.0), "u": (1.0, 0.0), "L": c.L, "ring": ring, "plan": c.outline(ring), "s0": min(S), "s1": max(S)}
            continue
        ring = G.clean([m0, r0, r1, m1, l1, l0], 1e-5)
        if G.area(ring) <= 0:       # a wall shorter than its joints: keep it square
            u, h = w["u"], w["h"]
            nn = (-u[1] * h, u[0] * h)
            ring = [(w["a"][0] - nn[0], w["a"][1] - nn[1]), (w["b"][0] - nn[0], w["b"][1] - nn[1]), (w["b"][0] + nn[0], w["b"][1] + nn[1]), (w["a"][0] + nn[0], w["a"][1] + nn[1])]
        S = [(p[0] - w["a"][0]) * w["u"][0] + (p[1] - w["a"][1]) * w["u"][1] for p in ring]
        out[i] = {**w, "ring": ring, "plan": ring, "s0": min(S), "s1": max(S)}
    return out


def _on(j, s):
    """The place in plan and the direction of a point along a wall."""
    if j["bow"]:
        return j["bow"].at(s), j["bow"].way_at(s)
    return (j["a"][0] + j["u"][0] * s, j["a"][1] + j["u"][1] * s), j["u"]


def _profile(j, z0, prof):
    """A wall top given as points along the wall, as (height at a point, the sloped planes it is made of)."""
    S = [p[0] * j["L"] for p in prof]
    Z = [z0 + p[1] for p in prof]
    s_of = lambda p: (p[0] - j["a"][0]) * j["u"][0] + (p[1] - j["a"][1]) * j["u"][1]
    planes = [lambda p: Z[0], lambda p: Z[-1]]
    for a, b, y, z in zip(S, S[1:], Z, Z[1:]):
        k = (z - y) / max(b - a, 1e-6)
        planes.append(lambda p, a=a, y=y, k=k: y + k * (s_of(p) - a))
    return (lambda p: float(np.interp(s_of(p), S, Z))), planes


def _solid_wall(w, j, t, top_fn, openings):
    """Mesh, edges, volume and net area of a wall with its openings cut out. openings: [(s0, s1, z0, z1)]."""
    u, a = w["u"], w["a"]
    s_of = lambda p: (p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1]
    zb = j["z"][0]
    cuts = {round(j["s0"], 6), round(j["s1"], 6)}
    for o in openings:
        cuts |= {round(max(j["s0"], min(j["s1"], x)), 6) for x in o[:2]}
    planes = top_fn[1]
    if j["bow"] and len(planes) > 1:
        cuts |= {round(x, 6) for x in j["bow"].cuts(j["s0"], j["s1"])}
    if len(planes) > 1:   # a change of roof slope above the wall
        P = lambda s: (a[0] + u[0] * s, a[1] + u[1] * s)
        for x in range(len(planes)):
            for y in range(x):
                f0, f1 = planes[x](P(0)) - planes[y](P(0)), planes[x](P(1)) - planes[y](P(1))
                if abs(f1 - f0) > 1e-9:
                    s = -f0 / (f1 - f0)
                    if j["s0"] < s < j["s1"]:
                        cuts.add(round(s, 6))
    cuts = sorted(cuts)
    mesh, vol = [], 0.0
    top = top_fn[0]
    for s0, s1 in zip(cuts, cuts[1:]):
        if s1 - s0 < 1e-5:
            continue
        cell = G.clip(G.clip(j["ring"], lambda p: s_of(p) - s0), lambda p: s1 - s_of(p))
        if len(cell) < 3 or abs(G.area(cell)) < 1e-7:
            continue
        mid = (s0 + s1) / 2
        z = zb
        for o in sorted((o for o in openings if o[0] <= mid <= o[1]), key=lambda o: o[2]):
            if o[2] > z + 1e-6:
                m, v = G.prism(cell, z, o[2])
                mesh += m
                vol += v
            z = max(z, o[3])
        if min(top(p) for p in cell) > z + 1e-6 or z == zb:
            m, v = G.prism(cell, z, lambda p, z=z: max(z, top(p)))
            mesh += m
            vol += v
    if len(planes) > 1:        # the top line follows each change of slope
        edges = G.ring_edges(j["ring"], zb)
        for p, q in zip(j["ring"], [*j["ring"][1:], j["ring"][0]]):
            a0, a1 = s_of(p), s_of(q)
            ts = sorted({0.0, 1.0, *((c - a0) / (a1 - a0) for c in cuts if abs(a1 - a0) > 1e-6 and 0 < (c - a0) / (a1 - a0) < 1)})
            pts = [(p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k) for k in ts]
            for x, y in zip(pts, pts[1:]):
                edges += [*x, top(x), *y, top(y)]
            edges += [*p, zb, *p, top(p)]
    else:
        edges = G.prism_edges(j["ring"], zb, top)
    n = (-u[1], u[0])
    for s0, s1, z0, z1 in openings:
        for side in (-1, 1):
            q = lambda s, z: (a[0] + u[0] * s + n[0] * side * j["h"], a[1] + u[1] * s + n[1] * side * j["h"], z)
            c = [q(s0, z0), q(s1, z0), q(s1, z1), q(s0, z1)]
            for i in range(4):
                edges += [*c[i - 1], *c[i]]
    return mesh, edges, vol


def glass_cells(j, top_fn, grid):
    """How a glass wall with evenly spaced mullions is divided: (bays along it, rows up it, its head)."""
    s0, s1, zb, top = j["s0"], j["s1"], j["z"][0], top_fn[0]
    P = lambda s: (j["a"][0] + j["u"][0] * s, j["a"][1] + j["u"][1] * s)
    hi = max(top(P(s0)), top(P(s1)), top(P((s0 + s1) / 2)))
    return max(1, math.ceil((s1 - s0) / grid["v"] - .02)) if grid.get("v") else 1, max(1, math.ceil((hi - zb) / grid["h"] - .02)) if grid.get("h") else 1, hi


def _solid_panels(j, top_fn, openings, grid, cells):
    """The panels of a glass wall that are solid, not vision glass: (mesh, edges, their area less doors and windows, cells kept)."""
    if not cells or grid.get("bars") is not None:
        return [], [], 0.0, 0
    n, m, hi = glass_cells(j, top_fn, grid)
    s0, s1, zb = j["s0"], j["s1"], j["z"][0]
    w = min(grid["w"], (s1 - s0) / 4)
    mesh, edges, area, kept = [], [], 0.0, 0
    for i, k in cells:
        if i >= n or k >= m:
            continue
        a, b = s0 + w / 2 + (s1 - s0 - w) * i / n, s0 + w / 2 + (s1 - s0 - w) * (i + 1) / n
        lo, up = zb + w / 2 + (hi - zb - w) * k / m, zb + w / 2 + (hi - zb - w) * (k + 1) / m
        net = (b - a) * (up - lo) - sum(max(0.0, min(b, o[1]) - max(a, o[0])) * max(0.0, min(up, o[3]) - max(lo, o[2])) for o in openings)
        if net < .05:
            continue
        kept += 1
        area += net
        if net > (b - a) * (up - lo) - .05:      # a panel a door or window stands in is counted but drawn as the opening
            box = _box_on_wall(j, a, b, lo, up, -min(.07, j["h"]), min(.07, j["h"]))
            mesh += box[0]
            edges += box[1]
    return mesh, edges, area, kept


def _glazing(j, t, top_fn, openings, grid):
    """What a glass wall is drawn with: one pane the size of the wall, and its mullions around the openings.
    (parts, edges, mullion length)"""
    s0, s1, zb = j["s0"], j["s1"], j["z"][0]
    P = lambda s, y=0.0: (j["a"][0] + j["u"][0] * s - j["u"][1] * y, j["a"][1] + j["u"][1] * s + j["u"][0] * y)
    thin = min(.04, j["h"])
    pane, _, _ = _solid_wall(j, {**j, "h": thin, "ring": [P(s0, -thin), P(s1, -thin), P(s1, thin), P(s0, thin)]}, t, top_fn, openings)
    top, w = top_fn[0], min(grid["w"], (s1 - s0) / 4)
    if grid.get("bars") is not None:
        bars = [(k, p, a + (zb if k == "v" else 0), b + (zb if k == "v" else 0)) if k == "v" else (k, p + zb, a, b) for k, p, a, b in grid["bars"]]
    else:
        hi = max(top(P(s0)), top(P(s1)), top(P((s0 + s1) / 2)))
        n = max(1, math.ceil((s1 - s0) / grid["v"] - .02)) if grid.get("v") else 1
        m = max(1, math.ceil((hi - zb) / grid["h"] - .02)) if grid.get("h") else 1
        bars = [("v", s0 + w / 2 + (s1 - s0 - w) * i / n, zb, hi) for i in range(n + 1)] + [("h", zb + w / 2 + (hi - zb - w) * i / m, s0, s1) for i in range(m + 1)]
    mesh, edges, LF = [], [], 0.0
    for k, p, a, b in bars:
        if k == "v":
            if not s0 - .05 <= p <= s1 + .05:
                continue
            q = min(max(p, s0 + w / 2), s1 - w / 2)
            a, b = max(a, zb), min(b, top(P(q)))
            cuts = [(o[2], o[3]) for o in openings if o[0] + .01 < q < o[1] - .01]
        else:
            q = p
            a, b = max(a, s0), min(b, s1)
            if b - a > .05 and top(P((a + b) / 2)) < p - w / 2 - .01:
                continue
            cuts = [(o[0], o[1]) for o in openings if o[2] + .01 < p < o[3] - .01]
        for x, y in sorted(cuts) + [(math.inf, math.inf)]:
            e = min(b, x)
            if e - a > .05:
                box = _box_on_wall(j, q - w / 2, q + w / 2, a, e, -j["h"], j["h"]) if k == "v" else _box_on_wall(j, a, e, max(zb, q - w / 2), q + w / 2, -j["h"], j["h"])
                mesh += box[0]
                edges += box[1]
                LF += e - a
            a = max(a, y)
    return [{"c": t["color"], "a": .42, "m": pane}, {"c": "#5E676E", "m": mesh}], edges, LF


def _box_on_wall(w, s0, s1, z0, z1, y0, y1):
    """A box inside a wall: s along it, y across it."""
    u, a = w["u"], w["a"]
    n = (-u[1], u[0])
    q = lambda s, y: (a[0] + u[0] * s + n[0] * y, a[1] + u[1] * s + n[1] * y)
    r = [q(s0, y0), q(s1, y0), q(s1, y1), q(s0, y1)]
    return G.prism(r, z0, z1)[0], G.prism_edges(r, z0, z1)


def _opening_parts(w, o, t):
    """What fills a door or window opening: a frame, then a leaf or a pane."""
    s0, s1, z0, z1 = o
    if t.get("open"):
        return [], []
    f = min(.17, (s1 - s0) / 6)
    hd = min(w["h"], .2)
    frame, edge = [], []
    bars = [(s0, s0 + f, z0, z1), (s1 - f, s1, z0, z1), (s0 + f, s1 - f, z1 - f, z1)]
    if t["kind"] == "window":
        bars.append((s0 + f, s1 - f, z0, z0 + f))
        if s1 - s0 > 3.5:
            m = (s0 + s1) / 2
            bars.append((m - f / 2, m + f / 2, z0 + f, z1 - f))
    for b in bars:
        m, e = _box_on_wall(w, *b, -hd, hd)
        frame += m
        edge += e
    lo = z0 if t["kind"] == "door" else z0 + f
    leaf, e = _box_on_wall(w, s0 + f, s1 - f, lo, z1 - f, -.07, .07)
    if t["kind"] == "door" and t.get("leaf") == 2:
        q = (s0 + s1) / 2
        _, e2 = _box_on_wall(w, q, q + .001, lo, z1 - f, -.07, .07)
        e += e2
    glass = t["kind"] == "window" or t.get("glass")
    return [{"c": "#5E676E" if glass else t["color"], "m": frame}, {"c": "#9CCBE3" if glass else t["color"], "a": .38 if glass else 1, "m": leaf}], edge + (e if not glass else [])


# ---------------------------------------------------------------- everything together
def _place(e, t):
    v = {k: e[k] if e.get(k) is not None else t.get(k) for k in ("w", "h", "d", "sill", "z")}
    return v


def solve(model, have=None, geometry=True):
    """Everything the screen and the estimate need. have: {id: signature} of the solids the browser already holds; those
    come back without their triangles."""
    T = types_of(model)
    levels = {l["id"]: l for l in model["levels"]}
    order = sorted(model["levels"], key=lambda l: l["elev"])
    above = _wall_tops(model, order)
    els = model["els"]
    warn, res = [], {}

    phase = bimphase.phases(els)
    demo = {i for i, x in phase.items() if x == "demo"}

    def note(e, text, **kw):
        if e["id"] not in demo:                 # nothing to check on what comes out
            warn.append({"id": e["id"], "text": text, **kw})

    def put(e, parts, edges, q, **kw):
        mesh_parts = [{"c": p["c"], "a": p.get("a", 1), "m": p["m"]} for p in parts if p["m"]]
        res[e["id"]] = {"kind": e["kind"], "type": e.get("type"), "level": e.get("level") or kw.pop("level", None), "q": {k: round(float(v), 4) for k, v in q.items()}, "_parts": mesh_parts, "_edges": edges, **kw}
        if phase[e["id"]] != "new" and e["kind"] != "room":
            res[e["id"]]["ph"] = phase[e["id"]]

    def climb(e):
        """How high a stair climbs: its own height, or up to the level above."""
        lev = levels[e["level"]]
        return max(.3, float(e["height"]) if e.get("height") else above.get(e["level"], lev["elev"] + 10) - lev["elev"] - float(e.get("offset") or 0))

    lived_in = home(model)                          # a toilet in a home has a tank
    land = bimlot.ground(els, levels, T, demo)      # what is under foot out on the lot, for what stands there
    runs = {}                   # ducts, pipes and trays, joined before anything is drawn
    for e in els:
        if e["kind"] in ("duct", "pipe"):
            P = bimmep.points(e, levels[e["level"]]["elev"])
            if len(P) > 1:
                runs[e["id"]] = {"P": P, "s": bimmep.part(e, T[e["type"]]), "fam": bimmep.family(T[e["type"]]), "level": e["level"], "shut": [(x, y, z + levels[e["level"]]["elev"]) for x, y, z in e.get("shut") or ()]}
    away = {i: runs.pop(i) for i in list(runs) if i in demo}      # what comes out is joined to itself only
    away = bimmep.touch(bimmep.System(away))
    mep = bimmep.touch(bimmep.System(runs))
    tips = {}                                   # where runs end, by system and level
    for i, r in runs.items():
        for p in (r["P"][0], r["P"][-1]):
            tips.setdefault((*r["fam"], r["level"]), []).append((*p, i))
    E0, outlets, far = {e["id"]: e for e in els}, {}, {}

    # roofs first: walls can run up to them
    roofs, tops, rims = {}, {}, {}
    for e in els:
        if e["kind"] == "roof":
            t = T[e["type"]]
            if e.get("edge") == "parapet":      # it stops at the inside of the walls that run past it
                rims[e["id"]] = bimroof.within(e, [w for w in els if w["kind"] == "wall" and w.get("roof") == e["id"] and ("rim", w["id"]) in above], T)
            s = bimroof.surface({**e, "holes": bimroof.cuts(e, els, T), **({"poly": rims[e["id"]][0], "overhang": 0} if e["id"] in rims else {})}, t, levels[e["level"]]["elev"] + float(e.get("offset") or 0))
            tops[e["id"]] = s
            roofs[e["id"]] = (s.under, [lambda p, q=q: bimroof.at(q, p) for q in s.planes])
    whole = {i: copy.copy(s) for i, s in tops.items()}      # joined roofs are trimmed by each other's full shape
    for e in els:
        if e["kind"] != "roof":
            continue
        t, s = T[e["type"]], tops[e["id"]]
        hidden = 0.0
        met = sum(x[2] for o in e.get("join") or [] if o in whole and o != e["id"] for x in bimroof.crease(whole[e["id"]], whole[o]))      # flashed once, with the roof that joins
        for o in {*(e.get("join") or []), *(x["id"] for x in els if x["kind"] == "roof" and e["id"] in (x.get("join") or []))} - {e["id"]}:
            if o in whole:
                hidden += bimroof.join(s, whole[o])
        for x in s.notes:
            note(e, x)
        beside = _beside(e, s, tops, els, phase) if s.shape == "flat" else 0.0      # no coping where a flat roof goes on into the one beside it
        q = {"count": 1, "plan": 0, "area": 0, "volume": 0, "eave": 0, "rake": 0, "ridge": 0, "valley": met, "step": 0, "opening": 0, "openings": len(s.holes), "perimeter": max(0.0, G.perimeter(e["poly"] if e["id"] in rims else s.outline) - beside), **({"beside": beside} if beside else {}), **({"parapet": rims[e["id"]][1]} if e["id"] in rims else {}), "hidden": hidden, "dormers": s.dormers["count"], "dormer_wall": s.dormers["wall"]}
        mesh, edges, marks_ = [], [], []
        lo, hi = math.inf, -math.inf
        for part, pl in s.faces:
            k = math.sqrt(1 + pl[0] ** 2 + pl[1] ** 2)
            up = t["thick"] / 12 * k                        # thickness measured straight up
            f = lambda p, pl=pl: bimroof.at(pl, p)
            m, v = G.prism(part, f, lambda p, pl=pl, up=up: bimroof.at(pl, p) + up)
            mesh += m
            q["plan"] += abs(G.area(part))
            q["area"] += abs(G.area(part)) * k
            q["volume"] += v
            lo, hi = min(lo, *map(f, part)), max(hi, max(map(f, part)) + up)
        for kind, a, b, L in s.lines():
            q[{"hip": "ridge", "top": "rake" if s.shape != "shaped" else "eave"}.get(kind, kind)] += 0 if s.shape == "vault" and kind in ("ridge", "hip", "valley") else L
            if kind in ("eave", "rake", "top", "opening"):
                m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                z = s.under(m)
                pl = min((pl for part, pl in s.faces), key=lambda pl: abs(bimroof.at(pl, m) - z))
                up = t["thick"] / 12 * math.sqrt(1 + pl[0] ** 2 + pl[1] ** 2)
                for d in (0, up):
                    edges += [*a, bimroof.at(pl, a) + d, *b, bimroof.at(pl, b) + d]
                edges += [*a, bimroof.at(pl, a), *a, bimroof.at(pl, a) + up]
            else:
                mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                near = [pl for part, pl in s.faces if any(math.dist(a, x) < 1e-3 for x in part) or G.inside(mid, part)] or [s.faces[0][1]]
                z = s.under(mid)
                pl = min(near, key=lambda pl: abs(bimroof.at(pl, mid) - z))
                up = t["thick"] / 12 * math.sqrt(1 + pl[0] ** 2 + pl[1] ** 2)
                edges += [*a, bimroof.at(pl, a) + up, *b, bimroof.at(pl, b) + up]
            if s.shape != "vault" or kind in ("eave", "rake", "top", "opening"):
                marks_.append([list(a), list(b)])
        cheeks = []
        for c in s.extra:                                   # dormer walls
            for i in range(1, len(c) - 1):
                cheeks += [*c[0], *c[i], *c[i + 1]]
            for i in range(len(c)):
                edges += [*c[i - 1], *c[i]]
            hi = max(hi, max(p[2] for p in c))
        put(e, [{"c": T.get(e.get("skin"), t)["color"], "m": mesh}, {"c": "#CFC4AE", "m": cheeks}], edges, q, plan={"poly": [list(p) for p in s.outline], "ridges": marks_, "sides": [list(p) for p in G.ccw(e["poly"])]},
            z=[lo if s.faces else 0, hi if s.faces else 0], note=s.shape)

    # walls, with the openings they carry
    by_level = {}
    decks = [(levels[e["level"]]["elev"] + float(e.get("offset") or 0), T[e["type"]]["thick"] / 12, e["poly"]) for e in els if e["kind"] == "floor" and e["id"] not in demo]
    for e in els:
        if e["kind"] == "wall":
            z0, z1 = _stand(e, levels, above)
            if not (e.get("height") or e.get("top") or e.get("roof") or e.get("prof") or T[e["type"]].get("ext")):       # an inside wall stops under the floor above, not on top of it
                ends_ = [[e["a"][k] + (e["b"][k] - e["a"][k]) * s for k in (0, 1)] for s in (.05, .5, .95)]
                z1 = min([z - th for z, th, poly in decks if abs(z - z1) < .6 and z - th > z0 + 3 and all(G.inside(p, poly) for p in ends_)], default=z1)
            if z1 <= z0 + .05:
                z1 = z0 + 1
                note(e, "This wall's top is below its base.")
            by_level.setdefault(e["level"], []).append({**e, "_z": (z0, z1)})
    every = [w for ws in by_level.values() for w in ws]
    thick = {w["id"]: T[w["type"]]["thick"] / 12 for w in every}
    ends = _ends([w for w in every if w["id"] not in demo], thick)
    if any(w["id"] in demo for w in every):     # walls that come out meet the ones that stood beside them, not the new ones
        ends |= {i: j for i, j in _ends([w for w in every if phase[w["id"]] != "new"], thick).items() if i in demo}
    fill = {}
    for e in els:
        if e["kind"] in ("door", "window"):
            fill.setdefault(e["host"], []).append(e)
    spots, holes = {}, {}
    for ws in by_level.values():
        for e in ws:
            t, j = T[e["type"]], ends[e["id"]]
            z0, z1 = e["_z"]
            top = (lambda p, z=z1: z, [lambda p: z1])
            if e.get("prof"):
                top = _profile(j, z0, e["prof"])
            if e.get("roof") in roofs and ("rim", e["id"]) not in above:
                top = roofs[e["roof"]]
                if j["bow"]:
                    under = lambda p, f=top[0], c=j["bow"]: f(c.at(*p))
                    top = (under, [under, under])
            boxes, filled, cut_in = [], [], []
            for o in sorted(fill.get(e["id"], []), key=lambda o: o.get("at") or 0):
                ot = T[o["type"]]
                v = _place(o, ot)
                s = float(o.get("at") or 0)
                sill = float(v["sill"] or 0) if o["kind"] == "window" else float(o.get("sill") or 0)
                b = [s - v["w"] / 2, s + v["w"] / 2, levels[e["level"]]["elev"] + sill, levels[e["level"]]["elev"] + sill + v["h"]]
                lim = min(top[0]((j["a"][0] + j["u"][0] * x, j["a"][1] + j["u"][1] * x)) for x in (max(0, b[0]), min(j["L"], b[1])))
                if b[0] < j["s0"] - .01 or b[1] > j["s1"] + .01:
                    note(o, f"This {o['kind']} runs past the end of its wall.")
                if b[3] > lim + .01:
                    note(o, f"This {o['kind']} is taller than its wall there.")
                if b[2] < z0 - .01:
                    note(o, f"This {o['kind']} starts below its wall.")
                for c in boxes if o["id"] not in demo else ():
                    if b[0] < c[1] - .01 and b[1] > c[0] + .01 and b[2] < c[3] and b[3] > c[2]:
                        note(o, "Two openings overlap in this wall.")
                bb = (max(b[0], j["s0"]), min(b[1], j["s1"]), max(b[2], z0), min(b[3], max(lim, z0)))
                if bb[1] - bb[0] > .05 and bb[3] - bb[2] > .05:
                    if o["id"] not in demo or e["id"] in demo:
                        boxes.append(bb)
                    else:
                        filled.append((o["id"], bb))            # it comes out of a wall that stays
                    if phase[e["id"]] == "old" and phase[o["id"]] == "new":
                        cut_in.append((o["id"], bb))
                    spots[o["id"]] = (e, j, bb, v)
            for i, b in filled:
                holes[i] = {"infill": max(0.0, (b[1] - b[0]) * (b[3] - b[2]) - sum(bimphase.both(b, c) for c in boxes))}
            for i, b in cut_in:
                holes[i] = {"cut_in": max(0.0, (b[1] - b[0]) * (b[3] - b[2]) - sum(bimphase.both(b, c) for _, c in filled))}
                if holes[i]["cut_in"] < .05 * (b[1] - b[0]) * (b[3] - b[2]):
                    holes[i]["fits"] = 1            # it goes into the hole of the one that comes out, under the header that is there
            mesh, edges, vol = _solid_wall(j, j, t, top, boxes)
            th = t["thick"] / 12
            cut = sum((b[1] - b[0]) * (b[3] - b[2]) for b in boxes)
            net = vol / th
            parts, more, bays = [{"c": t["color"], "a": 1, "m": mesh}], {}, None
            if t.get("glass"):
                grid = e.get("grid") or t.get("grid") or {"w": .17, "v": 0, "h": 0}
                parts, edges, more["mullion"] = _glazing(j, t, top, boxes, grid)
                pm, pe, pa, pn = _solid_panels(j, top, boxes, grid, e.get("panels"))
                if pn:
                    parts, edges, more["solid"] = parts + [{"c": "#7C8791", "m": pm}], edges + pe, pa
                bays = list(glass_cells(j, top, grid)[:2]) if grid.get("bars") is None else None
            if j["bow"]:
                parts, edges = [{**x, "m": j["bow"].mesh(x["m"])} for x in parts], j["bow"].lines(edges)
                more["radius"] = j["bow"].R
            put(e, parts, edges,
                {**more, "count": 1, "length": j["L"], "height": z1 - z0, "area": net, "area_gross": net + cut, "volume": vol, "openings": cut},
                plan={"poly": [list(p) for p in j["plan"]], **({"bays": bays} if bays else {})}, z=[z0, max(top[0]((float(s), 0.0)) for s in np.linspace(max(0, j["s0"]), min(j["L"], j["s1"]), j["bow"].n + 1)) if j["bow"] else max(top[0](p) for p in j["ring"])])
    for e in els:
        if e["kind"] not in ("door", "window"):
            continue
        t = T[e["type"]]
        v = _place(e, t)
        q = {"count": 1, "width": v["w"], "height": v["h"], "area": v["w"] * v["h"], "perimeter": 2 * (v["w"] + v["h"]), "trim": 2 * (v["w"] + v["h"]) if e["kind"] == "window" else v["w"] + 2 * v["h"], "trim2": 2 * (v["w"] + 2 * v["h"])}
        spot = spots.get(e["id"])
        if not spot:
            host = next((x for x in els if x["id"] == e["host"]), None)
            note(e, f"This {e['kind']} is not inside its wall, so it is not counted.")
            put(e, [], [], {"count": 0}, level=host and host["level"])
            continue
        w, j, b, _ = spot
        q |= holes.get(e["id"], {})
        parts, edges = _opening_parts(j, b, t)
        if "infill" in q:                       # the wall is whole again there: show what comes out through both faces
            m, edges = _box_on_wall(j, *b, -j["h"] - .04, j["h"] + .04)
            parts = [{"c": T.get(e.get("skin"), t)["color"], "m": m}]
        if j["bow"]:
            parts, edges = [{**x, "m": j["bow"].mesh(x["m"])} for x in parts], j["bow"].lines(edges)
        c, cu = _on(j, (b[0] + b[1]) / 2)
        put(e, parts, edges, q, level=w["level"], plan={"c": list(c), "u": list(cu), "w": b[1] - b[0], "t": 2 * j["h"], "leaf": t.get("leaf", 1), "flip": e.get("flip", 0)}, z=[b[2], b[3]])

    for e in els:
        k = e["kind"]
        if k in ("wall", "roof", "door", "window", "room"):
            continue
        t, lev = T[e["type"]], levels[e["level"]]
        z = lev["elev"] + float(e.get("offset") or 0)
        c = t["color"]
        if k in ("floor", "ceiling"):
            poly = G.ccw(e["poly"])
            cuts = [h for h in [*(e.get("holes") or []), *(e.get("gaps") or [])] if abs(G.area(h)) > .01]
            good = [h for h in cuts if all(G.inside(p, poly) for p in h)]
            if len(good) < len(cuts):
                note(e, f"An opening reaches past this {k}'s edge, so it is not cut out.")
            th = t["thick"] / 12
            if k == "ceiling":                  # its height is to its underside
                z = lev["elev"] + (float(e["z"]) if e.get("z") is not None else t.get("z") or CEILING) + th
                if z > above.get(e["level"], 1e9) + .01 and not e.get("vault"):
                    note(e, "This ceiling is above the next level's floor.")
                if e.get("vault"):
                    s = bimroof.over(poly, z, [(o, tops[o["id"]]) for o in els if o["kind"] == "roof" and o["id"] in tops and o["id"] not in demo])
                    if s and max(abs(v) for pl in s[1].planes for v in pl[:2]) > .01:
                        L = bimroof.lid(poly, good, z - th, th, e["vault"], s[1])
                        if L["over"] > .05:
                            note(e, f"This ceiling runs {bimnotes.feet(L['over'])} into the roof at its low side. Set its height to {bimnotes.feet(z - th - lev['elev'] - L['over'])} or less.")
                        put(e, [{"c": c, "m": L["mesh"]}], L["edges"], {"count": 1, "area": L["area"], "area_gross": L["area"], "plan": L["plan"], "volume": L["area"] * th, "perimeter": G.perimeter(poly) + sum(map(G.perimeter, good)), "height": z - th - lev["elev"], "peak": L["peak"] - lev["elev"], "around": L["around"] - lev["elev"]},
                            plan={"poly": [list(p) for p in poly], "holes": good, "h": round(z - th - lev["elev"], 4), "peak": round(L["peak"] - lev["elev"], 4), "tilt": [[[list(p) for p in part], [pl[0], pl[1], pl[2] - lev["elev"]]] for part, pl in L["faces"]], "ridges": L["ridges"]}, z=[z - th, L["peak"] + th])
                        continue
                    note(e, "No sloped roof stands over this ceiling, so it is flat.")
            try:
                m, v = G.prism(poly, z - th, z, good)
            except ValueError as x:
                note(e, str(x))
                good = []
                m, v = G.prism(poly, z - th, z)
            ar = abs(G.area(poly)) - sum(abs(G.area(h)) for h in good)
            put(e, [{"c": c, "m": m}], G.prism_edges(poly, z - th, z, good), {"count": 1, "area": ar, "area_gross": abs(G.area(poly)), "plan": ar, "volume": v, "perimeter": G.perimeter(poly) + sum(map(G.perimeter, good)), **({"height": z - th - lev["elev"]} if k == "ceiling" else {})},
                plan={"poly": [list(p) for p in poly], "holes": good, **({"h": round(z - th - lev["elev"], 4)} if k == "ceiling" else {})}, z=[z - th, z])
        elif k == "column":
            top = above.get(e["level"], lev["elev"] + 10)
            lid = [u for o in els if o["kind"] == "roof" and o["type"].startswith("R-CANOPY") and o["id"] not in demo and G.inside(tuple(e["p"]), [tuple(p) for p in o["poly"]])
                   for u in [min(f(tuple(e["p"])) for f in roofs[o["id"]][1])] if u > z + 3 and levels[o["level"]]["elev"] <= top + .01]
            h = float(e["height"]) if e.get("height") else (min(lid) if lid else top) - z       # the columns of a canopy end at its underside
            h = max(h, .1)
            w, d = t["w"] / 12, t["d"] / 12
            ring = G.circle(*e["p"], w / 2) if t.get("round") else G.rect(*e["p"], w, d, float(e.get("rot") or 0))
            if t.get("prof"):
                co, si = math.cos(math.radians(float(e.get("rot") or 0))), math.sin(math.radians(float(e.get("rot") or 0)))
                ring = [(e["p"][0] + x * w * co - y * d * si, e["p"][1] + x * w * si + y * d * co) for x, y in G.ccw(t["prof"])]
            if t.get("plf"):
                m, ed = G.bar((*e["p"], z), (*e["p"], z + h), _wide_flange(w, d, float(e.get("rot") or 0)))
                v = t["plf"] / 490 * h
            else:
                m, v = G.prism(ring, z, z + h)
                ed = G.prism_edges(ring, z, z + h) if not t.get("round") else G.ring_edges(ring, z) + G.ring_edges(ring, z + h)
                if t.get("round"):
                    v = math.pi * w * w / 4 * h
                if t.get("part"):
                    v = t["part"] * w * d * h
            put(e, [{"c": c, "m": m}], ed, {"count": 1, "length": h, "volume": v}, plan={"poly": [list(p) for p in ring]}, z=[z, z + h])
        elif k == "beam":
            w, d = t["w"] / 12, t["d"] / 12
            tilt = float(e.get("tilt") or 0)        # how much higher its far end is
            a, b = (*e["a"], z), (*e["b"], z + tilt)
            L = math.dist(a, b)
            sec = [(x, y - d / 2) for x, y in _wide_flange(w, d)] if t.get("plf") else [(-w / 2, -d), (w / 2, -d), (w / 2, 0), (-w / 2, 0)]
            if t.get("round") or t.get("prof"):
                sec = [(x, y - d / 2) for x, y in (G.circle(0, 0, w / 2, 16) if t.get("round") else [(x * w, y * d) for x, y in G.ccw(t["prof"])])]
            m, ed = _open_web(a, b, w, d) if t.get("web") else G.bar(a, b, sec)
            put(e, [{"c": c, "m": m}], ed, {"count": 1, "length": L, "volume": t["plf"] / 490 * L if t.get("plf") else (t.get("part") or (math.pi / 4 if t.get("round") else 1)) * w * d * L}, plan={"a": e["a"], "b": e["b"], "w": w},
                z=[min(z, z + tilt) - d * math.dist(e["a"], e["b"]) / L, max(z, z + tilt)])
        elif k == "footing":
            w, d = t["w"] / 12, t["d"] / 12
            if t.get("strip"):
                L = math.dist(e["a"], e["b"])
                rot = math.degrees(math.atan2(e["b"][1] - e["a"][1], e["b"][0] - e["a"][0]))
                ring = G.rect((e["a"][0] + e["b"][0]) / 2, (e["a"][1] + e["b"][1]) / 2, L, w, rot)
            else:
                L = t["l"] / 12 if t.get("l") else w
                ring = G.circle(*e["p"], w / 2) if t.get("round") else G.rect(*e["p"], L, w, float(e.get("rot") or 0))
            m, v = G.prism(ring, z - d, z)
            if t.get("round"):
                v = math.pi * w * w / 4 * d
            grade = 0.0                             # where the digging starts: the bottom of a building pad over it, which was already cut down to there
            mid = ((e["a"][0] + e["b"][0]) / 2, (e["a"][1] + e["b"][1]) / 2) if t.get("strip") else tuple(e["p"])
            for s in model["els"]:
                if s["kind"] == "shape" and T[s["type"]].get("pad") and s.get("poly") and s.get("phase") != "demo" and s["level"] in levels and G.inside(mid, [tuple(p) for p in s["poly"]]):
                    grade = min(grade, levels[s["level"]]["elev"] + float(s.get("z") or 0))
            deep = max(d, grade - (z - d))
            dig = (L + (0 if t.get("strip") else 2 * DIG_SIDE)) * (w + 2 * DIG_SIDE) * deep
            if t.get("round"):                      # a pier is poured in a hole of its own size, from the ground its top stands at
                dig = v
            put(e, [{"c": c, "m": m}], G.prism_edges(ring, z - d, z) if not t.get("round") else G.ring_edges(ring, z - d) + G.ring_edges(ring, z), {"count": 1, "length": L, "volume": v, "dig": dig}, plan={"poly": [list(p) for p in ring]}, z=[z - d, z])
        elif k == "shape":
            m, ed, q, plan, zz, says = (bimsite if e.get("form") == "ground" else bimshape).solve(e, lev["elev"] + float(e.get("z") or 0))
            for x in says:
                note(e, x)
            if not t["cost"] and phase[e["id"]] == "new" and not t.get("ground"):
                note(e, f"{t['name']} has no price lines, so this shape is not in the estimate. Edit its type to add them.")
            put(e, [{"c": c, "m": m, **({"a": .5} if t.get("ground") else {})}], ed, q, plan=plan, z=zz, meets=bimjoin.meets(e, t))
        elif k == "stair":
            rise = climb(e)
            parts, ed, q, plan = bimstair.stair(e, t, rise, z, {o["side"] for o in els if o.get("stair") == e["id"]})
            put(e, parts, ed, q, plan=plan, z=[z, z + rise])
            if e.get("phase") not in ("old", "demo"):          # one that stands already stays as it is
                if q["riser_in"] > 7.76 and not (plan["legs"] == 0 and float(e.get("rad") or 0) < 1) or q["riser_in"] > 9.51:
                    note(e, f"This stair's risers are {q['riser_in']:.2f} in high. Most codes allow 7 to 7 3/4 in.")
                if q["tread_in"] < 9.99 and plan["legs"]:
                    note(e, f"This stair's treads are {q['tread_in']:.1f} in deep. Most codes ask for 10 to 11 in.")
                if q.get("winders"):
                    note(e, "This stair's winding steps come to a point at the inside corner. Most codes ask for at least 6 in there, so check them.")
                up = max((l["n"] for l in bimstair.layout(e, t, rise)["legs"]), default=0) * q["riser_in"] / 12
                if up > 12.02:
                    note(e, f"This stair climbs {up:.1f} ft in one flight. Most codes ask for a landing at least every 12 ft." + (" Select the stair and set Landing halfway to Yes." if not e.get("rest") and bimstair.shape_of(e, t) == "straight" else ""))
        elif k == "railing":
            drop = 0.0
            if e.get("stair"):
                host = next(x for x in els if x["id"] == e["stair"])
                foot = levels[host["level"]]["elev"] + float(host.get("offset") or 0)
                line, drop = bimstair.along(e, host, T[host["type"]], climb(host))
                pts = [(x, y, foot + h) for x, y, h in line]
            else:
                pts = [(*p, z + h) for p, h in zip(e["path"], e.get("rise") or [0] * len(e["path"]))]
                if t.get("site") and land and not e.get("rise"):      # a fence stands on the ground
                    pts = [(x, y, h + float(e.get("offset") or 0)) for x, y, h in bimlot.fence(e["path"], land, z)]
            if len(pts) < 2 or bimstair.length(pts) < .1:
                note(e, "This railing has no length.")
                put(e, [], [], {"count": 0}, plan={"path": [list(p[:2]) for p in pts], "w": .1}, z=[z, z])
                continue
            parts, ed, q, plan, zz = bimstair.railing(e, t, pts, drop)
            put(e, parts, ed, q, plan=plan, z=zz)
        elif k in ("duct", "pipe"):
            net = away if e["id"] in away.runs else mep
            if e["id"] not in net.runs:
                note(e, "This run has no length.")
                put(e, [], [], {"count": 0}, plan={"path": e["path"], "w": .1})
                continue
            run = net.runs[e["id"]]
            path, sz, fits = run["P"], run["s"], net.fit[e["id"]]
            w, d = sz["w"], sz["d"]
            m, ed, fm, fe = bimmep.draw(net, e["id"]) if geometry else ([], [], [], [])
            L = sum(math.dist(a, b) for a, b in zip(path, path[1:]))
            up = bimmep.risers(path)
            q = {"count": 1, "length": L, "fittings": len(fits), "elbows": sum("elbow" in f["k"] for f in fits), "rise": sum(x[3] - x[2] for x in up), "volume": L * (math.pi * w * w / 4 if sz["round"] else w * d)}
            if k == "duct":
                around = math.pi * w if sz["round"] else 2 * (w + d)
                g = next(g for g in DUCT_GAUGE if max(w, d) * 12 <= g[0])
                q |= {"surface": around * L, "gauge": g[1], "lb": around * L * g[2] * DUCT_WASTE}
            zz = [min(p[2] for p in path) - d / 2, max(p[2] for p in path) + d / 2]
            put(e, [{"c": c, "m": m}] + ([{"c": _shade(c), "m": fm}] if fm else []), ed + fe, q, plan={"path": [list(p[:2]) for p in path], "w": w, "rise": up, "size": sz["name"], "fit": [{"k": f["k"], "n": f["size"], "p": [round(f["p"][0], 3), round(f["p"][1], 3)], "z": round(f["p"][2] - lev["elev"], 3)} for f in fits]}, z=zz)
            on = [l["id"] for l, hi in zip(order, [x["elev"] for x in order[1:]] + [1e9]) if l["id"] == e["level"] or any(x[2] < hi - .1 and x[3] > l["elev"] + .1 for x in up)]
            if len(on) > 1:                 # a riser is on the plan of every level it passes
                res[e["id"]]["on"] = on
        elif k == "item":
            v = _place(e, t)
            zz = lev["elev"] + float(v["z"] or 0)
            if t.get("draw"):                    # it stands on the lot
                parts, ed, q, plan, zs = bimlot.figure(t, e, v, land, zz)
                put(e, parts, ed, q, plan=plan, z=zs)
                continue
            if t.get("roofcut"):                 # a skylight or hatch sits on the roof it opens
                on = next((x for x in els if x["kind"] == "roof" and x["level"] == e["level"] and x["id"] in tops and G.inside(e["p"], x["poly"])), None)
                if on:
                    zz = tops[on["id"]].under(tuple(e["p"])) + T[on["type"]]["thick"] / 12
                else:
                    note(e, f"{t['name']} is not on a roof of its level, so it opens nothing. Move it onto a roof.")
            if t.get("fig") == "rooftop":
                on = next((tops[x["id"]] for x in els if x["kind"] == "roof" and x["level"] == e["level"] and x["id"] in tops and G.inside(e["p"], x["poly"])), None)
                fall = 12 * max(abs(on.under((e["p"][0] + i, e["p"][1] + j)) - on.under(tuple(e["p"]))) for i, j in ((.5, 0), (-.5, 0), (0, .5), (0, -.5))) * 2 if on else 0
                if fall > 2.05:
                    note(e, f"{t['name']} stands on a roof that slopes {fall:.3g} in 12. It needs a flat roof, or a platform that is not counted. A furnace or a split heat pump inside heats a building like this.")
            ring = G.rect(*e["p"], v["w"], v["d"], float(e.get("rot") or 0))
            m, vol = G.prism(ring, zz, zz + v["h"])
            parts, ed, q, plan = [{"c": c, "m": m}], G.prism_edges(ring, zz, zz + v["h"]), {"count": 1, "width": v["w"], **({"cfm": e["cfm"]} if e.get("cfm") else {})}, {"poly": [list(p) for p in ring]}
            if t.get("look"):
                m, edge = bimfix.place(t["look"], e["p"], v["w"], v["d"], v["h"], float(e.get("rot") or 0), zz)
                parts, ed, plan["look"] = [{"c": c, "m": m}], [], edge
            elif t.get("fig") and (got := bimlook.place("wctank" if t["fig"] == "wc" and lived_in else t["fig"], e["p"], v["w"], v["d"], v["h"], float(e.get("rot") or 0), zz, c)):
                parts, ed, plan["sym"] = got
            f = t.get("feed") if e["id"] not in demo else None
            if f and (on := next((i for x, y, h, i in tips.get((f["kind"], f["sys"], e["level"]), ()) if math.dist((x, y), e["p"]) < .3 and zz - .5 < h < zz + v["h"] + 1), None)):
                outlets.setdefault(on, []).append(e["id"])      # a run comes right to it
            elif f:
                got = mep.nearest((f["kind"], f["sys"]), e["level"], e["p"], f["reach"])
                if got:
                    dm, de, dl = bimmep.drop(got[2], e["p"], zz + v["h"] / 2, f["dia"])
                    q["drop"] = dl
                    outlets.setdefault(got[1], []).append(e["id"])
                    plan["feed"] = [[round(x, 3) for x in got[2][:2]], list(e["p"])]
                    if dm:
                        parts.append({"c": T[E0[got[1]]["type"]]["color"], "m": dm})
                        ed = ed + de
                elif any(r["fam"] == (f["kind"], f["sys"]) and r["level"] == e["level"] for r in mep.runs.values()):
                    far.setdefault((e["type"], e["level"]), []).append(e)
            put(e, parts, ed, q, plan=plan, z=[zz, zz + v["h"]])

    bimjoin.settle(els, res, T, phase, levels, note, DIG_SIDE)
    bimsite.settle(els, res, T, levels, note)
    bimretain.settle(els, res, T)
    for e in els:                               # an elevator stops at its own floor and at every floor over it that reaches round its shaft
        if e["kind"] == "item" and T[e["type"]].get("sys") == "Conveying" and e["id"] in res:
            up = {f["level"] for f in els if f["kind"] == "floor" and phase.get(f["id"]) != "demo" and levels[f["level"]]["elev"] > levels[e["level"]]["elev"] + 1 and G.inside(e["p"], f["poly"])}
            res[e["id"]]["q"]["stops"] = max(2, 1 + len(up))
    for e in els:                               # curbs along the edge of paving
        if e.get("curb") and e["id"] in res and res[e["id"]].get("ph") not in ("old", "demo"):
            near = [x for x in els if x["id"] != e["id"] and x["kind"] == "shape" and x["id"] in res and res[x["id"]].get("ph") != "demo"]
            m, ed, L = bimlot.curb(e, res[e["id"]], [x["poly"] for x in near if T[x["type"]].get("lies") and not T[x["type"]].get("rest") and x.get("poly")], [x["poly"] for x in near if x.get("form") == "ground"], land)
            res[e["id"]]["q"]["curb"] = round(L, 3)
            res[e["id"]]["_parts"].append({"c": "#C9CBC7", "a": 1, "m": m})
            res[e["id"]]["_edges"] = res[e["id"]]["_edges"] + ed

    # what the floors above leave over each stair, and where they need a railing round its opening
    slabs = [(i, r["z"][0], r["plan"]["poly"], r["plan"]["holes"]) for i, r in res.items() if r["kind"] == "floor" and i not in demo]
    for e in els:
        if e["kind"] != "stair" or e["id"] in demo or not res[e["id"]].get("plan"):
            continue
        r, t, rise = res[e["id"]], T[e["type"]], climb(e)
        z0, top = r["z"]
        up = [x for x in els if x["id"] not in demo and x["id"] != e["id"] and x["kind"] in ("wall", "stair") and abs(levels[x["level"]]["elev"] - top) < 1]
        r["plan"]["rim"] = bimstair.around(e, t, rise, r["plan"]["well"], [(x["a"], x["b"], T[x["type"]]["thick"] / 12) for x in up if x["kind"] == "wall" and not x.get("bulge")],
                                           [q for x in up if x["kind"] == "stair" for q in (bimstair.foot(x, T[x["type"]], climb(x)) or [res[x["id"]]["plan"]["poly"]])])
        low = bimstair.clearance(e, t, rise, z0, [x for x in slabs if z0 + 3 < x[1] < top])
        if low and low[0] < bimstair.HEADROOM - .02 and phase[e["id"]] != "old":
            on = levels[next(x for x in els if x["id"] == low[1])["level"]]["name"]
            note(e, f"The floor of {on} is closed over this stair. Select the stair and press Open the floor above." if low[0] < 3 else
                 f"The floor of {on} leaves {low[0] * 12:.0f} in of headroom over this stair. Most codes ask for 80 in. Select the stair and press Open the floor above to make the opening longer.")

    bimedge.settle(els, res, T, phase, climb, note)

    # a wall that rises through other levels is on their plans too, and its openings on the plan they are cut by
    for ws in by_level.values():
        for e in ws:
            on = [l["id"] for l in order if l["id"] == e["level"] or e["_z"][0] <= l["elev"] + .5 and e["_z"][1] >= l["elev"] + 3]
            if len(on) > 1:
                res[e["id"]]["on"] = on
            for o in fill.get(e["id"], []):
                if o["id"] in spots:
                    b = spots[o["id"]][2]
                    see = [i for i in on if b[2] < levels[i]["elev"] + 5 and b[3] > levels[i]["elev"] + 1]
                    if see and see != [e["level"]]:
                        res[o["id"]]["on"] = see

    # what hangs down from an upper floor to the ground, as the posts and steps of a deck do, is on the plans it stands on
    for e in els:
        r = res.get(e["id"])
        if r and e["kind"] in ("column", "stair") and r.get("z") and r["z"][0] < levels[e["level"]]["elev"] - 3:
            on = [l["id"] for l in order if l["id"] == e["level"] or r["z"][0] <= l["elev"] + .5 and r["z"][1] >= l["elev"] + 3]
            for i in [e["id"], *(x["id"] for x in els if x.get("stair") == e["id"] and x["id"] in res)] if len(on) > 1 else ():
                res[i]["on"] = on

    stay = {i: r for i, r in res.items() if i not in demo}
    lids = {}
    for i, r in stay.items():
        if r["kind"] == "ceiling":
            lids.setdefault(r["level"], []).append((r["z"][0], r["plan"]["poly"], r["plan"]["holes"], T[r["type"]]["name"], i, r["q"].get("around")))
    rooms, spaces, shells = _rooms(model, levels, above, {l: [w for w in ws if w["id"] not in demo and not T[w["type"]].get("retain")] for l, ws in by_level.items()}, {i: s for i, s in spots.items() if i not in demo}, T, note, put,
                                   [(r["z"][1], h) for r in stay.values() if r["kind"] == "floor" for h in (r.get("plan") or {}).get("holes") or []], lids, decks,
                                   {e["id"]: (spots[e["id"]], x["infill"], e["kind"]) for e in els if (x := holes.get(e["id"], {})) and x.get("infill", 0) > .5})
    _ceilings(els, stay, lids, T, warn)
    _bumps(els, stay, T, warn)
    _ends_in(els, stay, T, warn)
    bimmetal.blocked(els, stay, T, warn)
    bimmetal.loose({"levels": model["levels"], "els": els}, stay, T, warn)
    if any(e.get("liner") for e in els):
        for k, bits in bimphase.line_up(els, res, spaces, spots, levels, above, T, geometry).items():
            for ring, lo, hi in bits:
                res[k]["_parts"].append({"c": "#EFEBE2", "a": 1, "m": G.prism(ring, lo, hi)[0]})
                res[k]["_edges"] = [*res[k]["_edges"], *G.prism_edges(ring, lo, hi)]
    for s in spaces:
        s.pop("lined", None)
    if any(e.get("phase") == "old" for e in els):
        bimphase.indoors(els, res, spaces, T, warn)
    bare = {}                                   # what comes out and has no removal price
    for e in els:
        if e["id"] in demo and res[e["id"]]["q"].get("count") and not bimphase.removal(T[e["type"]]):
            bare.setdefault(e["type"], []).append(e["id"])
    beams = [e["id"] for e in els if e["kind"] == "beam" and e["id"] in demo]
    if beams:
        warn.append({"id": beams[0], "text": f"{len(beams)} beam{'s come' if len(beams) > 1 else ' comes'} out. Shoring what {'they hold' if len(beams) > 1 else 'it holds'} up is not in the price: add DEMO-SHORE to the estimate if it is needed."})
    for ty, ids in bare.items():
        warn.append({"id": ids[0], "text": f"Taking out {len(ids)} of “{T[ty]['name']}” has no price. Add a removal line to the type, or a line to the estimate."})
    for (ty, _), es in far.items():
        f = T[ty]["feed"]
        first, _, rest = T[ty]["name"].partition(",")
        note(es[0], f"{len(es)} {first.lower()}{'' if len(es) == 1 else 's'}{',' + rest if rest else ''} {'is' if len(es) == 1 else 'are'} more than {f['reach']:g} ft from any {f['sys'].lower()} {'pipe' if f['kind'] == 'pipe' else 'duct'} on {'its' if len(es) == 1 else 'their'} level.")
    _heads([e for e in els if e["id"] not in demo], res, spaces, T, note)
    wet = {}                                    # sprinkler pipe with heads on it that nothing joins to the rest
    for i, on in outlets.items():
        if mep.runs[i]["fam"] == ("pipe", "Fire protection") and on:
            wet.setdefault(mep.piece(i), i)
    if len(wet) > 1:
        note(next(e for e in els if e["id"] == list(wet.values())[1]), f"Sprinkler pipe is in {len(wet)} pieces that do not touch. With the Sprinkler head tool, Join to a riser runs a main to them, or draw it with the Pipe tool.")
    clash = _clashes([e for e in els if e["id"] not in demo], res, T)
    for a, b, p in clash:
        warn.append({"id": a, "with": b, "at": p, "clash": True, "text": f"{T[res[a]['type']]['name']} runs through {T[res[b]['type']]['name'][0].lower()}{T[res[b]['type']]['name'][1:]}."})
    have = have or {}
    for i, r in res.items():
        parts, edges = r.pop("_parts"), r.pop("_edges")
        if not geometry:
            continue
        if r.get("ph"):                         # what stands today is drawn paler, what comes out in red
            parts = [{**p, "c": RED if r["ph"] == "demo" else _pale(p["c"]), "a": min(p["a"], .5) if r["ph"] == "demo" else p["a"]} for p in parts]
        body = [[p["c"], p["a"], [round(x, 5) for x in p["m"]]] for p in parts]
        sig = hashlib.md5(json.dumps([body, [round(x, 5) for x in edges]]).encode()).hexdigest()[:12]
        r["sig"] = sig
        if have.get(i) != sig:
            r["parts"] = [{"c": c, "a": a, "m": G.packed(m)} for c, a, m in body]
            r["edges"] = G.packed(edges)
    order_ = sorted(model["levels"], key=lambda l: l["elev"])
    for s in shells:                            # where a floor or a roof covers part of the outline: what is left for the tools to cover
        up = next((l["id"] for l in order_ if l["elev"] > levels[s["level"]]["elev"]), None)
        for k, at_ in (("floor", s["level"]), ("roof", up)):
            on = [e["poly"] for e in els if e["kind"] == k and e["level"] == at_ and abs(e.get("offset") or 0) < 1 and e["id"] not in demo and len(e.get("poly") or []) > 2]
            if on:
                s[k] = [[[round(float(c), 4) for c in p] for p in r] for r in G.minus(s["poly"], on, 12.0)]
    return {"els": res, "rooms": rooms, "spaces": spaces, "shells": shells, "warnings": warn, "mep": _services(mep, outlets, els, res, T)}


def _pale(c):
    return "#" + "".join(f"{int(int(c[k:k + 2], 16) * .35 + 205 * .65):02X}" for k in (1, 3, 5))


def _ceilings(els, res, lids, T, warn):
    """What is wrong with the ceilings: two at one height over each other, or a duct, pipe or tray running through one."""
    for lev, rows in lids.items():
        for n, (z, poly, _, name, i, slopes) in enumerate(rows):
            for z2, p2, *_ in rows[n + 1:]:
                if abs(z - z2) < .1 and G.shared(poly, p2) > 1:
                    warn.append({"id": i, "text": "Two ceilings at the same height overlap here, so that part is counted twice."})
                    break
            top, hit = res[i]["z"][1], []
            for e in els if slopes is None else ():
                r = res.get(e["id"])
                if e["kind"] not in ("duct", "pipe") or not r or r["level"] != lev or "z" not in r:
                    continue
                for p, q, a, b in zip(e["path"], e["path"][1:], bimmep.heights(e), bimmep.heights(e)[1:]):
                    d = r["z"][1] - r["z"][0] if abs(a - b) < .01 and not e.get("zs") else r["plan"]["w"]
                    foot = z - res[i]["plan"]["h"]          # the level's own height
                    if abs(a - b) < .5 and math.dist(p, q) > 1 and foot + a - d / 2 < z - .02 and foot + a + d / 2 > z + .02 and any(G.inside([p[c] + (q[c] - p[c]) * k for c in (0, 1)], poly) for k in (.1, .5, .9)):
                        hit.append(e)
                        break
            if hit:
                one = T[hit[0]["type"]]["name"]
                warn.append({"id": i, "with": hit[0]["id"], "text": f"{one} runs through this ceiling." if len(hit) == 1 else f"{len(hit)} ducts or pipes run through this ceiling, among them {one[0].lower()}{one[1:]}."})


def _wide_flange(w, d, rot=0.0):
    tf, tw = max(.03, d * .045), max(.022, w * .05)
    p = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, -d / 2 + tf), (tw / 2, -d / 2 + tf), (tw / 2, d / 2 - tf), (w / 2, d / 2 - tf), (w / 2, d / 2), (-w / 2, d / 2), (-w / 2, d / 2 - tf),
         (-tw / 2, d / 2 - tf), (-tw / 2, -d / 2 + tf), (-w / 2, -d / 2 + tf)]
    if rot:
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        p = [(x * c - y * s, x * s + y * c) for x, y in p]
    return p


def _meet_up(walls, half):
    """The walls' center lines for closing rooms, [(a, b, id)]: ends that stop within the thickness of another wall are carried
    to it, and a wall that stands inside another one (a glass front set into a wall) is left out."""
    if not walls:
        return []
    A, B = np.array([w["a"] for w in walls], float), np.array([w["b"] for w in walls], float)
    h = np.array([half[w["id"]] for w in walls])
    keep = np.ones(len(walls), bool)

    def onto(p):                       # the nearest point of every wall's line
        d = B - A
        k = np.clip(((p - A) * d).sum(axis=1) / np.maximum((d * d).sum(axis=1), 1e-9), 0, 1)
        q = A + d * k[:, None]
        return q, np.hypot(*(q - p).T)
    for i in range(len(walls)):
        (_, d0), (_, d1) = onto(A[i]), onto(B[i])
        long = np.hypot(*(B - A).T)
        inside = (d0 < h + .02) & (d1 < h + .02) & keep & (long > long[i] + .05)
        inside[i] = False
        keep[i] = walls[i].get("_band") or not inside.any()
    ids = np.nonzero(keep)[0]
    A, B, h = A[ids], B[ids], h[ids]
    for i in range(len(ids)):
        for X in (A, B):
            p = X[i].copy()
            q, d = onto(p)
            d[i] = np.inf
            if not len(d) or d.min() < .02:
                continue
            near = np.concatenate([np.hypot(*(A - p).T), np.hypot(*(B - p).T)])
            near[[i, i + len(ids)]] = np.inf
            j = int(near.argmin())
            if near[j] <= h[i] + h[j % len(ids)] + .15:
                go = (A if j < len(ids) else B)[j % len(ids)].copy()
            else:
                j = int((d - h).argmin())
                if d[j] > h[i] + h[j] + .15:
                    continue
                go = q[j]
            if np.hypot(*(go - (B if X is A else A)[i])) > .3:
                X[i] = go
    return [(tuple(map(float, a)), tuple(map(float, b)), walls[k]["id"]) for a, b, k in zip(A, B, ids)]


def _floored(model, level, ring):
    """Whether the floors of a level reach under nearly all of an outline."""
    F = [e["poly"] for e in model["els"] if e["kind"] == "floor" and e["level"] == level and e.get("phase") != "demo"]
    x, y = [[p[i] for p in ring] for i in (0, 1)]
    at = [q for i in range(16) for j in range(16) if G.inside(q := (min(x) + (max(x) - min(x)) * (i + .5) / 16, min(y) + (max(y) - min(y)) * (j + .5) / 16), ring)]
    return sum(any(G.inside(q, f) for f in F) for q in at) >= .9 * len(at)


def _closing(walls, l, T, half):
    """The center lines that close the rooms of a level: its walls and the ones that rise through it."""
    ws = [w for w in walls if w["level"] == l["id"] or w["_z"][0] <= l["elev"] + .5 and w["_z"][1] >= l["elev"] + 3]
    return _meet_up([x for w in ws if w["_z"][0] >= l["elev"] - .6 or T[w["type"]].get("glass") or w["_z"][1] >= l["elev"] + 6 for x in bimarc.bands(w)], half)   # foundation walls below do not close rooms


def _ends_in(els, res, T, warn):
    """Notes a new wall that ends in a door or a window of the wall it meets. A wall that only laps the frame at the edge is let be, and
    so is one that meets tall storefront glass, where it lands on a mullion, or a cased opening."""
    W = {e["id"]: e for e in els if e["kind"] == "wall" and e.get("a") and not e.get("bulge") and e.get("phase") != "demo" and e["id"] in res}
    ends = [(e, e[k], e["b" if k == "a" else "a"]) for e in W.values() if e.get("phase") != "old" and not T[e["type"]].get("ext") for k in ("a", "b")]
    told = set()
    for o in els:
        w = W.get(o.get("host"))
        pl = res.get(o["id"], {}).get("plan") or {}
        if not w or not pl.get("c") or o.get("phase") == "demo":
            continue
        (cx, cy), (ux, uy), z = pl["c"], pl["u"], res[o["id"]]["z"]
        name = T[o["type"]]["name"]
        if o["kind"] == "window" and z[1] - z[0] > 7.5 or o["kind"] == "door" and re.search(r"cased opening", name, re.I):
            continue
        for e, p, q in ends:
            r = res[e["id"]]
            if e is w or e["id"] in told or r["level"] != res[o["id"]]["level"] or min(r["z"][1], z[1]) - max(r["z"][0], z[0]) < .5:
                continue
            dx, dy = p[0] - cx, p[1] - cy
            off, along, L = -dx * uy + dy * ux, dx * ux + dy * uy, math.dist(p, q)
            half = T[e["type"]]["thick"] / 24
            if L < .5 or abs(off) > pl["t"] / 2 + .3 or abs((q[0] - p[0]) * ux + (q[1] - p[1]) * uy) > L * .5 or abs(along) > pl["w"] / 2 - half:
                continue
            told.add(e["id"])
            warn.append({"id": o["id"], "with": e["id"], "text": f"{T[e['type']]['name']} ends in the middle of {'an' if T[o['type']]['name'][0].lower() in 'aeiou' else 'a'} {T[o['type']]['name'][0].lower()}{T[o['type']]['name'][1:]}. Move one of them."})


def _bumps(els, res, T, warn):
    """Notes a new fixture, cabinet or appliance that stands more than 2 in into another one."""
    tight = 2 / 12
    F = [(e, T[e["type"]], res[e["id"]]) for e in els if e["kind"] == "item" and e["id"] in res and T[e["type"]].get("sys") in ("Plumbing", "Casework", "Equipment", "Kitchen") and not T[e["type"]].get("draw")
         and (res[e["id"]].get("plan") or {}).get("poly")]
    F.sort(key=lambda x: (x[2]["level"], x[2]["z"][0]))

    def deep(a, b):
        most = 1e9
        for P in (a, b):
            for i in range(len(P)):
                n = (P[i][1] - P[i - 1][1], P[i - 1][0] - P[i][0])
                L = math.hypot(*n)
                if L < 1e-6:
                    continue
                s, t = [(p[0] * n[0] + p[1] * n[1]) / L for p in a], [(p[0] * n[0] + p[1] * n[1]) / L for p in b]
                most = min(most, min(max(s), max(t)) - max(min(s), min(t)))
                if most <= tight:
                    return 0
        return most
    told = set()
    for i, (e, t, r) in enumerate(F):
        for o, y, q in F[i + 1:]:
            if e.get("phase") == o.get("phase") == "old" or r["level"] != q["level"] or min(r["z"][1], q["z"][1]) - max(r["z"][0], q["z"][0]) <= tight or math.dist(e["p"], o["p"]) > 40:
                continue
            if "Casework" in (t["sys"], y["sys"]) and "Plumbing" in (t["sys"], y["sys"]):       # a sink is set into its cabinet
                continue
            d = deep(r["plan"]["poly"], q["plan"]["poly"])
            a, b = (o, e) if e.get("phase") == "old" else (e, o)
            if d and a["id"] not in told:
                told.add(a["id"])
                warn.append({"id": a["id"], "text": f"{T[a['type']]['name']} stands {d * 12:.0f} in into {T[b['type']]['name']}. Move one of them."})
    doors = [(e, res[e["id"]]) for e in els if e["kind"] == "door" and e.get("phase") != "demo" and (res.get(e["id"], {}).get("plan") or {}).get("c")]
    for e, t, r in F:                           # the way through a door: its width less 4 in on each side, a foot deep
        if e.get("phase") or e["id"] in told or r["z"][1] - r["z"][0] < .5 or re.search("water heater|washer|dryer", t["name"], re.I):      # these stand right behind the door of a closet of their own
            continue
        for o, d in doors:
            p, z = d["plan"], d.get("z") or r["z"]
            if d["level"] != r["level"] or math.dist(p["c"], e["p"]) > 20 or min(r["z"][1], z[1]) - max(r["z"][0], z[0]) <= tight:
                continue
            u, w, k = p["u"], max(.3, p["w"] / 2 - 1 / 3), p["t"] / 2 + 1
            way = [(p["c"][0] + u[0] * a * w - u[1] * b * k, p["c"][1] + u[1] * a * w + u[0] * b * k) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            if deep(r["plan"]["poly"], way):
                warn.append({"id": e["id"], "text": f"{t['name']} stands in the way of a door. Move one of them."})
                break


def _shells(full, half, level):
    """The outlines of groups of walls, out to their outside faces."""
    out = []
    for ring, keys in G.loops(full, outlines=True):
        edge = G.offset(list(reversed(ring)), [-half[k] for k in list(reversed(keys[:-1])) + [keys[-1]]])
        if G.simple(edge):
            out.append({"level": level, "poly": [[round(c, 4) for c in p] for p in G.straight(edge)]})
    return out


def _inner(full, half):
    """The closed spaces of a set of wall center lines: [(ring, wall of each side, rings inside it, outline inside the wall faces,
    the same for the rings inside)]."""
    out = []
    for ring, keys, holes in G.loops(full):
        try:
            inner = G.offset(ring, [half[k] for k in keys])
            inh = [G.offset(h, [half[k] for k in ks]) for h, ks in holes]
        except (ZeroDivisionError, ValueError):
            continue
        if G.area(inner) - sum(abs(G.area(h)) for h in inh) >= 2 and G.simple(inner):
            out.append((ring, keys, holes, inner, inh))
    return out


def _short_of(ws, T):
    """New inside walls of one level with an end that stops less than 1.75 ft from the next wall: 
    [(wall, feet left, a point on each side of that end)]."""
    out = []
    for w in ws:
        L = math.dist(w["a"], w["b"])
        if w.get("phase") or T[w["type"]].get("ext") or w.get("bulge") or L < 1 or w["_z"][1] - w["_z"][0] < 6:
            continue
        u, h = [(w["b"][i] - w["a"][i]) / L for i in (0, 1)], T[w["type"]]["thick"] / 24
        for q in (w["a"], w["b"]):
            best = None
            for x in ws:
                if x is w:
                    continue
                if x.get("bulge"):              # its curve is not measured: no word on this end
                    if math.dist(q, x["a"]) < 9 or math.dist(q, x["b"]) < 9:
                        best = (0, True)
                        break
                    continue
                dx, dy = x["b"][0] - x["a"][0], x["b"][1] - x["a"][1]
                t = max(0.0, min(1.0, ((q[0] - x["a"][0]) * dx + (q[1] - x["a"][1]) * dy) / (dx * dx + dy * dy or 1)))
                v = (x["a"][0] + dx * t - q[0], x["a"][1] + dy * t - q[1])
                far = math.hypot(*v)
                gap = far - T[x["type"]]["thick"] / 24
                if best is None or gap < best[0]:
                    best = (gap, far < .01 or abs(v[0] * u[0] + v[1] * u[1]) / far < .3)      # beside it, as at a pipe chase
            if best and h + .1 < best[0] < 1.75 and not best[1]:
                s = 1 if q is w["a"] else -1
                foot = (q[0] + u[0] * s * .5, q[1] + u[1] * s * .5)
                out.append((w, best[0], [(foot[0] - u[1] * k * (h + .3), foot[1] + u[0] * k * (h + .3)) for k in (1, -1)]))
    return out


def _rooms(model, levels, above, by_level, spots, T, note, put, wells=(), lids=None, decks=(), closed=None):
    """The enclosed spaces of each level, and the room placed in each: floor area inside the wall faces, wall and base lengths
    and the openings on its sides. wells: (height, outline) of every floor opening, which is neither floor of the room around
    it nor ceiling of the room below. lids: the ceilings drawn on each level, [(height, outline, openings, type name, id)]: where one
    covers a room, the room's own ceiling finish is not counted there, and its height is the room's. closed: {id: (place, area)} of
    the openings closed up in walls that stay. A room that stands already gets paint and base there and on new walls."""
    out, spaces, shells, bare = {}, [], [], []
    tags = [e for e in model["els"] if e["kind"] == "room"]
    for l in model["levels"]:
        # walls that rise through this level from below close its rooms too
        ws = by_level.get(l["id"], []) + [w for k, x in by_level.items() if k != l["id"] for w in x if w["_z"][0] <= l["elev"] + .5 and w["_z"][1] >= l["elev"] + 3]
        if not ws:
            continue
        info = {w["id"]: w for w in ws}
        half = {w["id"]: T[w["type"]]["thick"] / 24 for w in ws}
        full = _closing(ws, l, T, half)
        shells += _shells(full, half, l["id"])     # for the floor and roof tools
        for ring, keys, holes, inner, inh in _inner(full, half):
            who = next((e for e in tags if e["level"] == l["id"] and e.get("liner") and G.inside(e["p"], inner)), {})
            kinds = {k: kind for k in {*keys, *(k for _, ks in holes for k in ks)} if k in info and (kind := info[k].get("liner") or who.get("liner")) and bimphase.bare(T[info[k]["type"]]) and not info[k].get("bulge")}
            if kinds:                           # the room ends at the board
                deep = {k: half[k] + (bimphase.LINER[kinds[k]][1] / 12 if k in kinds else 0) for k in {*keys, *(k for _, ks in holes for k in ks)}}
                try:
                    inner, inh = G.offset(ring, [deep[k] for k in keys]), [G.offset(h, [deep[k] for k in ks]) for h, ks in holes]
                except (ZeroDivisionError, ValueError):
                    kinds = {}
            if any(k in info and info[k]["level"] != l["id"] and T[info[k]["type"]].get("shell") for k in keys) and not _floored(model, l["id"], inner):
                continue                        # the open shop beside a mezzanine is no room of its level
            ar = G.area(inner) - sum(abs(G.area(h)) for h in inh)
            per = G.perimeter(inner) + sum(map(G.perimeter, inh))
            op = []
            sides = [(ring[i], ring[(i + 1) % len(ring)], keys[i]) for i in range(len(ring))] + [(h[i], h[(i + 1) % len(h)], ks[i]) for h, ks in holes for i in range(len(h))]

            def on_side(spot):
                w, j, b, _ = spot
                p = _on(j, (b[0] + b[1]) / 2)[0] if w["id"] in info else None
                return p and any(k == w["id"] and abs(math.dist(a, p) + math.dist(p, q) - math.dist(a, q)) < .02 for a, q, k in sides)
            op += [oid for oid, spot in spots.items() if on_side(spot)]
            shut = [(spot[2][1] - spot[2][0] if kind == "door" else 0, shut_area) for spot, shut_area, kind in (closed or {}).values() if on_side(spot)]
            built, lined, outer = 0.0, [], 0.0  # the faces of new walls and of existing outside walls, inside the room
            for face, line, ks in [(inner, ring, keys), *((n, h, k) for n, (h, k) in zip(inh, holes))]:
                face = face if len(face) == len(line) else line
                built += sum(math.dist(face[i], face[(i + 1) % len(face)]) for i, k in enumerate(ks) if k in info and not info[k].get("phase"))
                outer += sum(math.dist(face[i], face[(i + 1) % len(face)]) for i, k in enumerate(ks) if k in info and info[k].get("phase") == "old" and T[info[k]["type"]].get("ext"))
                for i, k in enumerate(ks):
                    if k in kinds:
                        a, b, (cx, cy) = face[i], face[(i + 1) % len(face)], line[i]
                        n = (a[1] - b[1], b[0] - a[0])
                        n = [x / (math.hypot(*n) or 1) * (1 if (cx - a[0]) * n[0] + (cy - a[1]) * n[1] > 0 else -1) for x in n]        # toward the wall
                        lined.append((k, a, b, n, kinds[k]))
            spaces.append({"level": l["id"], "poly": [list(p) for p in inner], "inner": inh, "area": ar, "per": per, "open": op, "room": None, "shut": shut, "built": built, "outer": outer, "lined": lined,
                           "raw": any(k in info and not info[k].get("bulge") and k not in kinds and bimphase.bare(T[info[k]["type"]]) for k in keys), "girts": any(k in info and k not in kinds and bimmetal.framed(T[info[k]["type"]]) for k in keys), "clear": any(k in info and T[info[k]["type"]].get("glass") for k in keys)})
    for l in dict.fromkeys(e["level"] for e in tags):
        told = set()
        for w, gap, sides in _short_of(by_level.get(l, []), T):
            if w["id"] not in told and any(s["level"] == l and all(G.inside(p, s["poly"]) and not any(G.inside(p, i) for i in s["inner"]) for p in sides) for s in spaces):
                told.add(w["id"])
                note(w, f"This wall stops {bimnotes.feet(gap)} from the next one, so the spaces on its two sides count as one room. Drag its end to the wall, or draw a short wall across the gap.")
    ek = {e["id"]: e for e in model["els"]}
    for e in tags:
        mine = [s for s in spaces if s["level"] == e["level"] and G.inside(e["p"], s["poly"])]
        if not mine:
            note(e, "This room is not closed in by walls.")
            put(e, [], [], {"count": 1, "area": 0})
            continue
        s = min(mine, key=lambda s: s["area"])
        if s["room"]:
            first = ek[s["room"]].get("name") or "Another room"
            gone = any(w["kind"] == "wall" and w["level"] == e["level"] and w.get("phase") == "demo" for w in model["els"]) and e.get("phase") == "old" and ek[s["room"]].get("phase") == "old"
            if gone:      # a remodel took out the wall between two existing rooms
                note(e, f"{first} and {e.get('name') or 'this room'} are one space once the wall between them is out, so {e.get('name') or 'this one'} is not counted. Delete one of the two names.")
            else:
                note(e, f"{first} is in the same space as {e.get('name') or 'this room'}, so {e.get('name') or 'this one'} is not counted. Delete one of the two names, or draw a wall between them.")
            put(e, [], [], {"count": 0, "area": 0})
            continue
        s["room"] = e["id"]
        z = levels[e["level"]]["elev"]
        over = [(max(0.0, G.shared(s["poly"], poly) - sum(G.shared(s["poly"], x) for x in gone)), (lz - z if around is None else around), name) for lz, poly, gone, name, _, around in (lids or {}).get(e["level"], ())]
        over = sorted((x for x in over if x[0] > .5), reverse=True)
        lid = over[0][1] if over and sum(x[0] for x in over) > s["area"] / 2 else 0
        deck = min([t - th - z for t, th, poly in decks if t - th > z + 5 and G.shared(s["poly"], poly) > s["area"] / 2], default=math.inf)      # the underside of the floor above
        h = float(e.get("height") or lid or min((9 if e.get("ceiling") else 0) or above.get(e["level"], z + 10) - z, deck))
        doors = [o for o in s["open"] if ek[o]["kind"] == "door"]
        if s["raw"] and not e.get("phase") and e.get("walls") == "PNT-WALL-RES" and not re.search("util|mechan|storage|garage|furnace", e.get("name") or "", re.I):
            bare.append(e)
        if s["girts"] and not e.get("phase") and e.get("walls"):
            note(e, f"{e.get('name') or 'This room'} has wall finish, but a wall of the metal building behind it shows its girts and insulation. Select the room and pick studs with board at Bare walls.")
        if re.search(r"\bbed ?room", e.get("name") or "", re.I) and not e.get("phase") and not s["clear"] and not any(
                (spots[o][2][1] - spots[o][2][0]) * (spots[o][2][3] - spots[o][2][2]) >= 5.7 and (ek[o]["kind"] == "window" or T[ek[ek[o]["host"]]["type"]].get("ext")) for o in s["open"]):
            note(e, f"{e['name']} has no window to climb out of. Most codes ask for one of at least 5.7 SF clear, or a door to outside, in every bedroom.")
        cut = sum((spots[o][2][1] - spots[o][2][0]) * max(0, min(spots[o][2][3], z + h) - spots[o][2][2]) for o in s["open"])
        dw = sum(spots[o][2][1] - spots[o][2][0] for o in doors)
        gap = lambda at: max(0.0, s["area"] - sum(G.shared(s["poly"], w) - sum(G.shared(k, w) for k in s["inner"]) for t, w in wells if abs(t - at) < 1))
        up = gap(above.get(e["level"], z + 10))
        q = {"count": 1, "area": gap(z), "above": up, "ceiling": max(0.0, up - sum(x[0] for x in over)), "perimeter": s["per"], "height": h, "base": max(0, s["per"] - dw), "wall_area": max(0, s["per"] * h - cut), "volume": s["area"] * h}
        if over and up and q["ceiling"] < up * .01:
            q["ceiling"] = 0.0
        if e.get("phase") == "old" and (s["built"] or s["shut"]):
            mine = [(ek[o], spots[o][2]) for o in s["open"] if not spots[o][0].get("phase")]
            q["patch_wall"] = max(0.0, s["built"] * h - sum((b[1] - b[0]) * max(0, min(b[3], z + h) - b[2]) for _, b in mine)) + sum(a for _, a in s["shut"])
            q["patch_base"] = max(0.0, s["built"] - sum(b[1] - b[0] for o, b in mine if o["kind"] == "door")) + sum(w for w, _ in s["shut"])
        if "walls" in (e.get("strip") or ()):
            q["wall_old"] = max(0.0, q["wall_area"] - q.get("patch_wall", 0))
            q["wall_out"] = max(0.0, s["outer"] * h - sum((spots[o][2][1] - spots[o][2][0]) * max(0, min(spots[o][2][3], z + h) - spots[o][2][2]) for o in s["open"] if spots[o][0].get("phase") == "old" and T[spots[o][0]["type"]].get("ext")))
        put(e, [], [], q, plan={"poly": s["poly"]}, doors=len(doors), **({"lids": list(dict.fromkeys(x[2] for x in over))} if over else {}))
        out[e["id"]] = q
    if bare:                                    # one line for all of them, and it selects them all
        said = [e.get("name") or "This room" for e in bare]
        note(bare[0], f"{said[0]} has bare concrete or block walls. To finish them, select the room and pick studs or furring with board at Bare walls." if len(bare) == 1 else
             f"{', '.join(said[:3 if len(bare) > 4 else -1])} and {f'{len(bare) - 3} more rooms' if len(bare) > 4 else said[-1]} have bare concrete or block walls. To finish them, click this line, which selects the rooms, and pick studs or furring with board at Bare walls.",
             **({"ids": [e["id"] for e in bare]} if len(bare) > 1 else {}))
    for s in spaces:
        del s["inner"], s["shut"], s["built"], s["outer"], s["clear"], s["raw"]
        s["area"], s["per"] = round(s["area"], 2), round(s["per"], 2)
    return out, spaces, shells


def _services(net, outlets, els, res, T):
    """Each system's runs, sizes, fittings and outlets, and the ends that nothing is on."""
    boxes = [(e, res[e["id"]]) for e in els if e["kind"] == "item" and res[e["id"]].get("plan", {}).get("poly")]
    ends = []
    for o in net.open:
        x, y, z = o["p"]
        if any(r["z"][0] - 1 < z < r["z"][1] + 1.5 and min(math.dist((x, y), e["p"]), 99 if not G.inside((x, y), r["plan"]["poly"]) else 0) < .5 for e, r in boxes):
            continue
        ends.append({"sys": o["fam"][1], "run": o["run"], "level": o["level"], "p": [round(x, 3), round(y, 3)], "z": round(z, 3)})
    out = {}
    for i, run in net.runs.items():
        g = out.setdefault(run["fam"], {"kind": run["fam"][0], "name": run["fam"][1], "runs": 0, "length": 0.0, "lb": 0.0, "rise": 0.0, "sizes": {}, "fittings": {}, "outlets": 0, "open": 0})
        q = res[i]["q"]
        g["runs"] += 1
        g["length"] += q["length"]
        g["rise"] += q["rise"]
        g["lb"] += q.get("lb", 0)
        g["sizes"][run["s"]["name"]] = g["sizes"].get(run["s"]["name"], 0) + q["length"]
        g["outlets"] += len(outlets.get(i, ()))
        for k, n in bimmep.tally(net.fit[i]).items():
            g["fittings"][k] = g["fittings"].get(k, 0) + n
    for o in ends:
        next(g for f, g in out.items() if f[1] == o["sys"] and f == net.runs[o["run"]]["fam"])["open"] += 1
    rows = [{**g, "length": round(g["length"], 1), "rise": round(g["rise"], 1), "lb": round(g["lb"], 1), "sizes": {k: round(v, 1) for k, v in sorted(g["sizes"].items())}, "fittings": dict(sorted(g["fittings"].items()))} for _, g in sorted(out.items())]
    return {"systems": rows, "open": ends}


def _shade(c):
    return "#" + "".join(f"{int(int(c[k:k + 2], 16) * .72):02X}" for k in (1, 3, 5))


def _heads(els, res, spaces, T, note):
    """Sprinkler heads against the usual spacing: how much floor each covers, and how close they stand."""
    heads = [e for e in els if e["kind"] == "item" and T[e["type"]].get("cover")]
    if not heads:
        return
    on = {e["level"] for e in heads}
    home = all(e["type"] == "I-HEAD-R" for e in heads)                  # the rule for homes leaves the garage out
    left, bare = list(heads), []
    for s in spaces:
        if s["level"] not in on:
            continue
        box = [f(p[k] for p in s["poly"]) for f in (min, max) for k in (0, 1)]
        got = [e for e in left if e["level"] == s["level"] and box[0] <= e["p"][0] <= box[2] and box[1] <= e["p"][1] <= box[3] and G.inside(e["p"], s["poly"])]
        ids = {e["id"] for e in got}
        left = [e for e in left if e["id"] not in ids]
        name = next((r.get("name") or "A room" for r in els if r["id"] == s.get("room")), "A closed space")
        if s.get("room") in res:
            res[s["room"]]["q"]["heads"] = len(got)
        if not got:
            if s["area"] > 55 and not (home and "garage" in name.lower()):
                bare.append((name, s))
            continue
        lim = min(e.get("cover") or T[e["type"]]["cover"] for e in got)
        if s["area"] > lim * len(got) * 1.01:
            note(got[0], f"{name} has {len(got)} sprinkler head{'s' if len(got) > 1 else ''} for {s['area']:,.0f} SF. At {lim:g} SF a head it needs {math.ceil(s['area'] / lim)}.")
        for i, a in enumerate(got):
            b = next((b for b in got[i + 1:] if math.dist(a["p"], b["p"]) < bimmep.NEAR - .02), None)
            if b:
                note(a, f"Two sprinkler heads in {name[0].lower() + name[1:] if name.startswith('A ') else name} are {math.dist(a['p'], b['p']):.1f} ft apart. Closer than 6 ft, one can keep the other from opening.")
                break
    for i, a in enumerate(left):                 # outside any closed space
        if any(a["level"] == b["level"] and math.dist(a["p"], b["p"]) < bimmep.NEAR - .02 for b in left[i + 1:]):
            note(a, "Two sprinkler heads are closer than 6 ft apart, so one can keep the other from opening.")
            break
    if bare:
        names = ", ".join(n for n, _ in bare[:4]) + (f" and {len(bare) - 4} more" if len(bare) > 4 else "")
        note(next((r for r in els if r["id"] == bare[0][1].get("room")), heads[0]), f"No sprinkler head in {names}. Small closets and baths are sometimes left out by code; check the rest.")


def _open_web(a, b, w, d):
    """An open-web joist from a to b, its top line: two chords and the bars between them."""
    L = math.dist(a, b)
    box = lambda wide, t, z=0.0: [(-wide / 2, z - t), (wide / 2, z - t), (wide / 2, z), (-wide / 2, z)]
    m, _ = G.bar(a, b, box(w, .15))             # no lines on the top chord: seen from afar they would shine through a thin roof
    k = min(d, L / 4)                           # the bottom chord stops short of the ends
    at = lambda s, z: (a[0] + (b[0] - a[0]) * s / L, a[1] + (b[1] - a[1]) * s / L, a[2] + (b[2] - a[2]) * s / L + z)
    low, ed = G.bar(at(k, 0), at(L - k, 0), box(w, .15, -d + .15))
    m = [*m, *low]
    n = max(1, round((L - 2 * k) / (2 * max(d, 1.5))))
    step = (L - 2 * k) / n
    pts = [(0, -.07)] + [p for j in range(n) for p in ((k + step * j, -d + .07), (k + step * (j + .5), -.07))] + [(L - k, -d + .07), (L, -.07)]
    for (s0, z0), (s1, z1) in zip(pts, pts[1:]):
        m += G.bar(at(s0, z0), at(s1, z1), [(-.04, -.04), (.04, -.04), (.04, .04), (-.04, .04)])[0]
    return m, ed


def _clashes(els, res, T):
    """Ducts, pipes and trays that run through a beam or column."""
    solid = [e for e in els if e["kind"] in ("beam", "column") and res[e["id"]].get("plan") and not T[e["type"]].get("web")]      # runs pass through open webs
    out = []
    for e in els:
        if e["kind"] not in ("duct", "pipe") or "z" not in res[e["id"]]:
            continue
        r = res[e["id"]]
        hw = r["plan"]["w"] / 2
        for s in solid:
            q = res[s["id"]]
            if q["z"][0] >= r["z"][1] - .01 or q["z"][1] <= r["z"][0] + .01:
                continue
            if s["kind"] == "beam":
                a, b, w = s["a"], s["b"], q["plan"]["w"] / 2
                L = math.dist(a, b)
                c, u = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
                hx, hy = L / 2, w
            else:
                t = T[s["type"]]
                rot = math.radians(float(s.get("rot") or 0))
                c, u, hx, hy = s["p"], (math.cos(rot), math.sin(rot)), t["w"] / 24, t["d"] / 24
            loc = lambda p: ((p[0] - c[0]) * u[0] + (p[1] - c[1]) * u[1], -(p[0] - c[0]) * u[1] + (p[1] - c[1]) * u[0])
            H = e.get("zs") or []
            H = [h - min(H) for h in H] if len(H) == len(r["plan"]["path"]) else None      # a run that climbs: each length at its own height
            for j, (p, n) in enumerate(zip(r["plan"]["path"], r["plan"]["path"][1:])):
                if H and (q["z"][0] >= r["z"][1] - max(H) + max(H[j], H[j + 1]) - .01 or q["z"][1] <= r["z"][0] + min(H[j], H[j + 1]) + .01):
                    continue
                P, N = loc(p), loc(n)
                lo, hi = 0.0, 1.0
                for x, d, m in ((P[0], N[0] - P[0], hx + hw), (P[1], N[1] - P[1], hy + hw)):
                    if abs(d) < 1e-9:
                        if abs(x) > m - .01:
                            lo, hi = 1, 0
                    else:
                        t0, t1 = sorted(((-m + .01 - x) / d, (m - .01 - x) / d))
                        lo, hi = max(lo, t0), min(hi, t1)
                if lo < hi:
                    k = (lo + hi) / 2
                    out.append((e["id"], s["id"], [round(p[0] + (n[0] - p[0]) * k, 2), round(p[1] + (n[1] - p[1]) * k, 2)]))
                    break
    return out


# ---------------------------------------------------------------- schedules
def _named(name, size):
    """A run's type with its own size: "Supply duct, 24 x 14 in, insulated" drawn at 20 x 10 is "Supply duct, insulated, 20 x 10 in"."""
    return re.sub(r", [\d/.-]+( x [\d/.-]+)? in(?=,|$)", "", name) + f", {size}" if size else name


def schedules(model, sol):
    """The schedule tables: one per kind in the model, one row per object, with the type totals."""
    T = types_of(model)
    lv = {l["id"]: l["name"] for l in model["levels"]}
    E = {e["id"]: e for e in model["els"]}
    fin = {c: n for v in library()["finishes"].values() for c, n in v}
    cols = {"wall": [("length", "Length, ft"), ("height", "Height, ft"), ("area_gross", "Gross SF"), ("openings", "Openings SF"), ("area", "Net SF"), ("volume", "Volume CF"), ("solid", "Solid panels SF"), ("mullion", "Mullions, ft")],
            "door": [("width", "Width, ft"), ("height", "Height, ft")], "window": [("width", "Width, ft"), ("height", "Height, ft"), ("area", "Area SF")],
            "floor": [("area", "Area SF"), ("perimeter", "Perimeter, ft"), ("volume", "Volume CF")], "ceiling": [("height", "Height, ft"), ("area", "Area SF"), ("perimeter", "Perimeter, ft")], "roof": [("plan", "Footprint SF"), ("area", "Roof area SF"), ("eave", "Eaves, ft"), ("rake", "Rakes, ft"), ("ridge", "Ridges and hips, ft"), ("valley", "Valleys, ft")],
            "column": [("length", "Length, ft"), ("volume", "Volume CF")], "beam": [("length", "Length, ft")], "footing": [("length", "Length, ft"), ("volume", "Concrete CF"), ("dig", "Excavation CF")],
            "stair": [("risers", "Risers"), ("riser_in", "Riser, in"), ("tread_in", "Tread, in"), ("width", "Width, ft"), ("run", "Run, ft"), ("landing", "Landings SF")],
            "railing": [("length", "Length, ft"), ("height", "Height, ft"), ("posts", "Posts"), ("balusters", "Balusters"), ("panel", "Panels SF")], "duct": [("length", "Length, ft"), ("fittings", "Fittings"), ("gauge", "Gauge"), ("lb", "Weight, lb")],
            "pipe": [("length", "Length, ft"), ("rise", "Risers, ft"), ("fittings", "Fittings")], "item": [("width", "Width, ft"), ("cfm", "Airflow, CFM")], "shape": [("length", "Length, ft"), ("height", "Height, ft"), ("volume", "Volume CF"), ("side", "Sides SF"), ("top", "Top SF"), ("under", "Underside SF"), ("plan", "Footprint SF"), ("cut", "Cut CF"), ("fill", "Fill CF")], "room": [("area", "Area SF"), ("perimeter", "Perimeter, ft"), ("height", "Ceiling, ft"), ("wall_area", "Wall SF"), ("base", "Base, ft")]}
    out = []
    n = marks(model)
    for k in KINDS:
        rows = []
        for i, r in sol["els"].items():
            if r["kind"] != k:
                continue
            e = E[i]
            row = {"id": i, "mark": n.get(i, ""), "level": lv.get(r["level"], ""), "type": _named(T[e["type"]]["name"], (r.get("plan") or {}).get("size")) + (f", new {bimphase.WHAT[k]}: {T[e['skin']]['name']}" if e.get("skin") in T else "") + (", lined inside: " + " and ".join(bimphase.LINER[x][0] for x in r["lined"]) if r.get("lined") else "") if e.get("type") else e.get("name") or "Room", "vals": [r["q"].get(c) for c, _ in cols[k]]}
            if k == "room":
                row["fin"] = [fin.get(e.get(f) or "", "") if e.get(f) else "" for f in ("floor", "base_f", "walls", "ceiling")]
                if e.get("phase") == "old":     # a room that stands already: what is not new says so
                    row["fin"] = [x and x + ("" if f in bimphase.fresh(e) else ", comes out" if f in (e.get("strip") or ()) else ", existing") for x, f in zip(row["fin"], ("floor", "base_f", "walls", "ceiling"))]
                if r.get("lids"):               # the ceilings drawn over it, then its own finish where they leave some
                    row["fin"][3] = ", ".join(r["lids"] + ([row["fin"][3]] if row["fin"][3] and r["q"]["ceiling"] > 1 else []))
            elif r.get("ph"):
                row["ph"] = r["ph"]
            rows.append(row)
        if rows:
            if k in ("duct", "pipe"):      # added up by the system each type belongs to
                systems = [g for g in sol["mep"]["systems"] if (g["kind"] == "pipe") == (k == "pipe")]
            sums = lambda rows: [None if c in ("height", "width", "riser_in", "tread_in", "gauge", "run") else round(sum(r["vals"][x] or 0 for r in rows), 2) if any(r["vals"][x] is not None for r in rows) else None for x, (c, _) in enumerate(cols[k])]
            tot, by = sums(rows), {}
            if any(r.get("ph") for r in rows):          # a remodel: each phase is added up on its own
                by = {"phases": [[p, sums(got)] for p in bimphase.NAMES if (got := [r for r in rows if (r.get("ph") or "new") == p])]}
            out.append({"kind": k, "title": LABEL[k], "cols": [c for _, c in cols[k]], "fin": ["Floor", "Base", "Walls", "Ceiling"] if k == "room" else [], "rows": rows, "total": tot, **by, **({"systems": systems} if k in ("duct", "pipe") else {})})
    if units := bimunits.schedule(model, sol):
        out.insert(0, units)
    if held := bimretain.schedule(model, sol, T):
        out.insert(0, held)
    return out


def marks(model):
    """A mark for every object that has none of its own: D1, N1, W1 ... in the order they were drawn."""
    pre = {"wall": "W", "door": "D", "window": "N", "floor": "F", "ceiling": "L", "roof": "R", "column": "C", "beam": "B", "footing": "G", "stair": "S", "railing": "H", "duct": "M", "pipe": "P", "item": "I", "shape": "Z", "room": ""}
    n, out = {}, {}
    story = {}                                  # rooms are numbered floor by floor: 101, 102 ... 201; B01 below ground
    for l in sorted(model["levels"], key=lambda l: l["elev"]):
        story[l["id"]] = f"{sum(x != 'B' for x in story.values()) + 1}" if l["elev"] > -1 else "B"
    units = bimunits.rooms(model)               # a room of an apartment goes by the apartment: 101-1, 101-2
    taken = {c["no"] for u in model.get("units") or [] for c in u["copies"]}
    for e in model["els"]:
        if e["id"] in units:
            out[e["id"]] = e.get("mark") or e.get("number") or units[e["id"]]
            continue
        k = (e["kind"], e["level"]) if e["kind"] == "room" else e["kind"]
        n[k] = n.get(k, 0) + 1
        while e["kind"] == "room" and f"{story[e['level']]}{n[k]:02d}" in taken:
            n[k] += 1
        out[e["id"]] = e.get("mark") or e.get("number") or (f"{story[e['level']]}{n[k]:02d}" if e["kind"] == "room" else f"{pre[e['kind']]}{n[k]}")
    return out


# ---------------------------------------------------------------- the estimate
ROOM_COST = (("floor", "area"), ("ceiling", "ceiling"), ("base_f", "base"), ("walls", "wall_area"))


def _flex_in_price(model, sol, T, A):
    """{duct id: feet of it that the price of the diffusers at its ends already includes}."""
    held = {}
    for e in model["els"]:
        if e["kind"] == "item" and e["id"] in sol["els"] and not sol["els"][e["id"]].get("ph"):
            ft = sum(x["f"] * n for c, m, n in T[e["type"]]["cost"] if m == "count" for x in (A.get(c) or {}).get("materials") or [] if x["m"] == "flex_duct")
            if ft:
                held[e["id"]] = [e, sol["els"][e["id"]]["z"], ft]
    out, elev = {}, {l["id"]: l["elev"] for l in model["levels"]}
    if not held:
        return out
    for e in model["els"]:
        if e["kind"] != "duct" or not T[e["type"]].get("flex") or e["id"] not in sol["els"] or sol["els"][e["id"]].get("ph"):
            continue
        P = bimmep.points(e, elev[e["level"]])
        for p in (P[0], P[-1]) if P else ():
            near = [(math.dist(p[:2], d["p"]), i) for i, (d, z, _) in held.items() if z[0] - 1 < p[2] < z[1] + 2]
            far, i = min(near, default=(9, None))
            if i and far < max(held[i][0].get(k) or T[held[i][0]["type"]].get(k) or 1 for k in ("w", "d")) / 2 + .3:
                left = sol["els"][e["id"]]["q"]["length"] - out.get(e["id"], 0)
                out[e["id"]] = out.get(e["id"], 0) + min(left, held.pop(i)[2])       # once for each diffuser
    return out


def _line_id(key, code, how):
    return f"BM-{key}-{code}-{hashlib.md5(how.encode()).hexdigest()[:4]}"


def lines(model, sol, A=None, track=None):
    """Takeoff lines from the model: one for each type and assembly, with how the quantity was reached. track: a dict that takes
    what each object adds, {object id: [(line id, code, quantity)]}."""
    import engine
    A = A or engine.assemblies()
    T = types_of(model)
    E = {e["id"]: e for e in model["els"]}
    agg = {}
    paid = _flex_in_price(model, sol, T, A)
    paid_in = {(E[i]["type"], bimmep.part(E[i], T[E[i]["type"]])["name"]) for i in paid}

    def add(key, code, qty, src, how):
        if code not in A or qty <= 0:
            return
        g = agg.setdefault((key, code, how), {"qty": 0.0, "n": 0, "src": src, "how": how})
        g["qty"] += qty
        g["n"] += 1
        if track is not None:
            track.setdefault(i, []).append((_line_id(key, code, how), code, qty))
    for i, r in sol["els"].items():
        e = E[i]
        if e["kind"] == "room":
            for f, m in ROOM_COST:
                if e.get(f) and f in bimphase.fresh(e):
                    add("ROOM", e[f], (r["q"].get(m, 0) if m != "ceiling" or r["q"].get(m, 0) > 1 else 0) / (9 if A.get(e[f], {}).get("unit") == "SY" else 1), "Rooms", {"area": "floor area inside the walls, less stair openings", "ceiling": "ceiling area, less stair openings", "base": "room perimeter less doors", "wall_area": "wall face less openings"}[m])
            for f, m, how in (("walls", "patch_wall", "existing rooms, on new walls and closed openings"), ("base_f", "patch_base", "existing rooms, along new walls and closed doors")):
                if e.get(f) and f not in bimphase.fresh(e):
                    add("ROOM", e[f], r["q"].get(m, 0), "Rooms", how)
            if e.get("ceiling") == WOOD_LID and "ceiling" in bimphase.fresh(e) and r["q"].get("ceiling", 0) > 1:
                add("ROOM", "PNT-CLG", r["q"]["ceiling"], "Rooms", "ceiling area, less stair openings")
            for f in e.get("strip") or []:
                code, m, how = bimphase.STRIP[f]
                add("X-ROOM", code, r["q"].get(m, 0), "Rooms", f"removal, {how}")
            for f in e.get("rebuild") or []:
                code, m, how = bimphase.REBUILD[f]
                add("ROOM", code, r["q"].get(m, 0), "Rooms", how)
            continue
        t, ph = T[e["type"]], r.get("ph")
        if ph == "demo":
            for code, m, f in bimphase.removal(t, bimmep.part(e, t)["w"] * 12 if t["kind"] == "pipe" else None):
                add(f"X-{t['id']}", code, r["q"].get(m, 0) * f, t["name"], f"removal, {MEASURES[m].split(',')[0]}" + ("" if abs(f - 1) < 1e-9 else f" x {f:.4g}"))
        if r["q"].get("infill"):                # the hole a door or window leaves in a wall that stays, closed with that wall
            w = T[E[e["host"]]["type"]]
            for code, m, f in w["cost"]:
                if E[e["host"]].get("indoors") and code in bimphase.WEATHER or E[e["host"]].get("skin") and code in {c[0] for c in bimphase.cover(w)}:      # the new siding runs over it
                    continue
                if m in ("area", "area_gross", "volume"):
                    add(f"H-{w['id']}", code, r["q"]["infill"] * (w["thick"] / 12 if m == "volume" else 1) * f, f"Openings closed, {w['name']}", "area of the openings filled in" if m != "volume" else "volume of the openings filled in")
        if r["q"].get("cut_in"):
            w = T[E[e["host"]]["type"]]
            add(f"H-{w['id']}", "DEMO-OPENING" if bimphase.hard(w) else "DEMO-PART", r["q"]["cut_in"], f"New openings in {w['name']}", "area cut out of walls that stay")
        if ph == "old" and e.get("indoors") and r["q"].get("between"):
            for code, m, how in bimphase.lining(t):
                add(f"I-{t['id']}", code, r["q"][m], f"{t['name']}, now indoors", how)
        if ph == "old" and e.get("skin") in T:
            for code, m, f, how in bimphase.recover(t, T[e["skin"]]):
                add(f"C-{t['id']}-{e['skin']}", code, r["q"].get(m, 0) * f, f"New {bimphase.WHAT[t['kind']]} on what stands, {T[e['skin']]['name']}", how or MEASURES[m].split(",")[0] + ("" if abs(f - 1) < 1e-9 else f" x {f:.4g}"))
        for kind, much in (r.get("lined") or {}).items():
            say, _, codes = bimphase.LINER[kind]
            for code in codes:
                add(f"L-{kind}", code, much, f"Inside of bare walls: {say}", "area on the room side, openings out")
        if ph:
            continue
        key, src, cost = t["id"], t["name"], bimroof.edge_cost(e, t["cost"]) if e["kind"] == "roof" and e.get("edge") else t["cost"]
        if t.get("sizes"):                      # each size is its own line, at its own price
            sz = bimmep.part(e, t)
            key, src, cost = f"{key}-{re.sub(r'[^A-Za-z0-9]+', '_', sz['name'])}", f"{src}, {sz['name']}", sz["cost"]
        if e.get("curb") and r["q"].get("curb"):
            add(key, bimlot.CURBS[e["curb"]][0], r["q"]["curb"], src, "its edge, less the edge of the lot and where a walk or other paving meets it")
        if e.get("hold"):
            bimretain.lines(e, t, r["q"], lambda code, qty, how: add(key, code, qty, src, how))
        if r["q"].get("stops", 0) > 2 and any(c[0] == "ELEV-HYD" for c in cost):       # its price is for 2 stops
            add(key, "ELEV-STOP", r["q"]["stops"] - 2, src, "stops beyond the 2 its price includes")
        for code, much, how in bimmetal.extra(t, r["q"], not any(k[1] == "PEMB-ENG" for k in agg)):
            add(key, code, much, src, how)
        if e.get("host") in E and bimmetal.framed(T[E[e["host"]]["type"]]):
            add(key, "PEMB-DOOR", 1, src, "a framed opening in the metal wall")
        less = paid.get(i, 0)
        if r["q"].get("solid") and t.get("glass"):      # solid panels in a glass wall: the wall's own price, plus the panel adder
            add(key, SOLID_PANEL, r["q"]["solid"], src, "solid panels, on top of the wall's own price")
        for code, m, f in cost:
            if code == "WD-HEADER" and (r["q"].get("fits") or e.get("host") in E and bimphase.bare(T[E[e["host"]]["type"]])):       # no studs to frame it in a concrete or block wall
                continue
            said = " beyond what the diffusers' price includes" if m == "length" and paid and e["kind"] == "duct" and (e["type"], bimmep.part(e, t)["name"]) in paid_in else ""
            add(key, code, (r["q"].get(m, 0) - (less if m == "length" else 0)) * f, src, MEASURES[m].split(",")[0] + said + ("" if abs(f - 1) < 1e-9 else f" x {f:.4g}"))
    out = []
    for (key, code, how), g in agg.items():
        a = A[code]
        what = "room" if key.endswith("ROOM") else "object"
        out.append({"id": _line_id(key, code, how), "code": code, "desc": "Old siding taken off" if code == "DEMO-INT" and how.startswith("old siding") else a["desc"], "unit": a["unit"], "qty": round(g["qty"], 2),
                    "source": g["src"], "basis": f"Building model: {g['src']}, {g['n']} {what}{'s' if g['n'] != 1 else ''}, {g['how']}", "starter": bool(a.get("starter"))})
    return out


def takeoff_lines(rows, tag="model"):
    return [{"id": r["id"], "code": r["code"], "desc": r["desc"], "unit": r["unit"], "qty": r["qty"], "raw_qty": r["qty"], "method": "manual", "basis": r["basis"], "confidence": "high",
             "corr_factor": 1.0, "corr_n": 0, "alt": [], "mat_unit": 0.0, "lab_unit": 0.0, "bim": tag} for r in rows]


def home(model):
    """Its rooms are those of a home, the ones that stand already too."""
    return model.get("use") == "house" or any(e["kind"] == "room" and re.search(r"\bbed ?room|\bliving room|\bfamily room", e.get("name") or "", re.I) for e in model["els"])


def apply(p, rows, tag="model", floors=None, windows=0, remodel=False, use=""):
    """Puts the model's lines in the project's takeoff in place of the ones it sent before."""
    p["takeoff"] = [x for x in p.get("takeoff") or [] if x.get("bim") != tag] + takeoff_lines(rows, tag)
    p.setdefault("bim_sent", {})[tag] = {"lines": len(rows), "at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "floors": floors or [], "windows": windows, **({"remodel": True} if remodel else {}), **({"use": use} if use else {})}


def price(p, rows):
    """The lines priced at the project's rates without changing the project."""
    import copy
    import engine
    q = {"info": copy.deepcopy(p["info"]), "takeoff": takeoff_lines(rows), "id": p.get("id")}
    try:
        engine.compute(q)
    except (KeyError, TypeError):   # a part of the project the pricing step needs: price on a copy of all of it
        q = copy.deepcopy(p)
        q["takeoff"] = takeoff_lines(rows)
        engine.compute(q)
    pr = {x["id"]: x for x in q["takeoff"]}
    return [{**r, "mat": pr[r["id"]]["mat_unit"], "lab": pr[r["id"]]["lab_unit"], "total": pr[r["id"]]["total"], "hours": round(float(pr[r["id"]].get("lab_hours") or 0) * r["qty"], 1)} for r in rows]


def part(p, model, ids):
    """What the objects with these ids add to the estimate at the project's prices: the priced lines of the model less those of
    the model without them. Doors and windows go with their wall, railings with their stair. Nothing is changed.
    {"count", "total", "hours", "all": the whole model's total, "rows": [{"code", "desc", "source", "unit", "qty", "total", "hours"}]}"""
    ids = {str(i) for i in ids or []}
    gone = {e["id"] for e in model["els"] if e["id"] in ids or e.get("host") in ids or e.get("stair") in ids}
    if not gone:
        raise ModelError("Select something that is part of the building.")
    rest = clean({**model, "els": [e for e in model["els"] if e["id"] not in gone]})
    a = price(p, lines(model, solve(model, geometry=False)))
    b = {r["id"]: r for r in price(p, lines(rest, solve(rest, geometry=False)))}
    rows = []
    for r in a:
        o = b.pop(r["id"], None) or {"qty": 0, "total": 0, "hours": 0}
        rows.append({"code": r["code"], "desc": r["desc"], "source": r.get("source") or "", "unit": r["unit"], "qty": round(r["qty"] - o["qty"], 2), "total": round(r["total"] - o["total"], 2), "hours": round(r["hours"] - o["hours"], 1)})
    for o in b.values():                        # lines the building has only without these objects
        rows.append({"code": o["code"], "desc": o["desc"], "source": o.get("source") or "", "unit": o["unit"], "qty": round(-o["qty"], 2), "total": round(-o["total"], 2), "hours": round(-o["hours"], 1)})
    rows = sorted((r for r in rows if abs(r["total"]) >= .005 or abs(r["qty"]) >= .005), key=lambda r: -abs(r["total"]))
    return {"count": len(gone), "total": round(sum(r["total"] for r in rows), 2), "hours": round(sum(r["hours"] for r in rows), 1), "all": round(sum(r["total"] for r in a), 2), "rows": rows}


def _with(model, ids):
    ids = set(ids)
    return {e["id"] for e in model["els"] if e["id"] in ids or e.get("host") in ids or e.get("stair") in ids}


def base(model):
    """The model that the base bid is priced from: without the objects of alternates that add to it."""
    out = set()
    for a in model.get("alts") or []:
        if a["kind"] == "add":
            out |= _with(model, a["ids"])
    return clean({**model, "els": [e for e in model["els"] if e["id"] not in out]}) if out else model


def alt_models(model, a):
    """(the building with this alternate's objects, the building without them), both beside the base bid's objects."""
    mine, extra = _with(model, a["ids"]), set()
    for o in model.get("alts") or []:
        if o["kind"] == "add" and o["id"] != a["id"]:
            extra |= _with(model, o["ids"])
    extra -= mine if a["kind"] == "add" else set()
    keep = lambda drop: clean({**model, "els": [e for e in model["els"] if e["id"] not in drop]})
    return keep(extra - mine if a["kind"] == "add" else extra), keep(extra | mine)


def alternates(p, model):
    """Each alternate of the model at the project's prices, before overhead and profit: [{"id", "name", "kind", "count", "amount":
    what it adds to (or, below zero, takes off) the base bid, "hours"}]."""
    out = []
    for a in model.get("alts") or []:
        w, wo = alt_models(model, a)
        x, y = (price(p, lines(v, solve(v, geometry=False))) for v in (w, wo))
        d, h = sum(r["total"] for r in x) - sum(r["total"] for r in y), sum(r["hours"] for r in x) - sum(r["hours"] for r in y)
        s = 1 if a["kind"] == "add" else -1
        out.append({"id": a["id"], "name": a["name"], "kind": a["kind"], "count": len(_with(model, a["ids"])), "amount": round(s * d, 2), "hours": round(s * h, 1)})
    return out


def _shafted(e, els, T):
    """Whether walls stand on three sides or more of an elevator on its own level."""
    t, a = T[e["type"]], math.radians(float(e.get("rot") or 0))
    w, d = float(e.get("w") or t["w"]) / 2, float(e.get("d") or t["d"]) / 2
    n = 0
    for x, y in ((w, 0), (-w, 0), (0, d), (0, -d)):
        p = (e["p"][0] + x * math.cos(a) - y * math.sin(a), e["p"][1] + x * math.sin(a) + y * math.cos(a))
        n += any(bimstair._off(p, o["a"], o["b"]) < 2 for o in els if o["kind"] == "wall" and o["level"] == e["level"])
    return n > 2


def _garage(els, T):
    """True for a garage or shed of its own: garage walls all round, and no room but the garage."""
    walls = [T[e["type"]] for e in els if e["kind"] == "wall" and T[e["type"]].get("ext") and (e.get("base") or 0) > -.5]      # not the walls in the ground
    return bool(walls) and all(t["id"] == "W-H-GARAGE" or t["name"].startswith("Garage wall") for t in walls) and not any(
        e["kind"] == "room" and not re.search(r"garage|shop|storage|shed|carport|^room \d*$", e.get("name") or "", re.I) for e in els)


DIGGING = ("Digging the basement out: only the trenches of its footings are counted", "Go to the basement level, Dig the basement out")


def _undug(model, els, T):
    """Whether a new slab lies under the ground, as a basement's does, with no pad that measures the pit."""
    at = {l["id"]: l["elev"] for l in model["levels"]}
    pads = [e for e in model["els"] if e["kind"] == "shape" and T[e["type"]].get("pad") and e.get("phase") != "demo" and e.get("poly")]
    for e in els:
        if e["kind"] == "floor" and at.get(e["level"], 0) <= -4 and any(c[0].startswith(("CONC-SOG", "SLAB-BASE")) for c in T[e["type"]]["cost"]):
            if not any(x.get("from") == e["id"] or sum(G.inside(p, x["poly"]) for p in e["poly"]) * 2 > len(e["poly"]) for x in pads):
                return True
    return False


def kitchen_lacks(els, T, have):
    """What a cooking line needs besides itself, as missing() lists it."""
    if not any(T[e["type"]].get("cook") for e in els if e["kind"] == "item"):
        return []
    hood = "HV-HOOD" in have
    lack = [(hood, "A hood with fire suppression over the cook line", "Select the cooking equipment, Put a hood over it"),
            (not hood or "HV-EF-ROOF" in have, "The exhaust fan of the kitchen hood and its duct", "Item tool, or select the cooking equipment and use Put a hood over it"),
            (not hood or have & {"HV-MAU", "HV-DOAS"}, "Makeup air for the kitchen hood", "Item tool, Makeup air unit on the roof"),
            (have & {"PL-GREASE", "PL-GREASE-HM"}, "A grease interceptor", "Item tool"),
            ("FS-SINK" in have, "A three-compartment sink", "Item tool"),
            (any(e["kind"] == "item" and e["type"] in ("RS-HAND", "I-LAV") for e in els), "A hand sink in the kitchen", "Item tool"),
            (any(c.startswith(("PL-GAS", "GAS-")) for c in have), "Gas pipe to the cooking equipment", "Pipe tool, or Finish the estimate")]
    return [[what, where] for ok, what, where in lack if not ok]


def _near(p, a, b):
    """How far a point is from the stretch between a and b."""
    L = math.dist(a, b) ** 2
    k = max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L)) if L else 0
    return math.dist(p, (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k))


def _said(what, bare, where):      # a name once, with how many rooms carry it
    n = {k: bare.count(k) for k in bare}
    said, more = [k + (f" ({v} rooms)" if v > 1 else "") for k, v in n.items()], sum(list(n.values())[4:])
    return [f"{what} " + ", ".join(said[:4]) + (f" and {more} more room{'s' if more > 1 else ''}" if more else ""), where]


def shut(model, sol):
    """Rooms closed in by walls with no door or opening to them, while others have one."""
    rooms = [(e, sol["els"][e["id"]]["plan"]["poly"]) for e in model["els"] if e["kind"] == "room" and (sol["els"].get(e["id"]) or {}).get("plan", {}).get("poly")]
    ways, lev = {}, {e["id"]: e.get("level") for e in model["els"]}
    for e in model["els"]:
        pl = (sol["els"].get(e["id"]) or {}).get("plan") or {}
        if e["kind"] == "door" and e.get("phase") != "demo" and pl.get("u"):
            (cx, cy), (ux, uy), h = pl["c"], pl["u"], (pl.get("t") or .5) / 2 + .5
            ways.setdefault(lev.get(e.get("host")), []).extend([(cx - uy * h, cy + ux * h), (cx + uy * h, cy - ux * h)])
        elif e["kind"] == "stair" and pl.get("poly"):
            ways.setdefault(e["level"], []).append(tuple(sum(p[i] for p in pl["poly"]) / len(pl["poly"]) for i in (0, 1)))
    into = [(r, any(G.inside(p, poly) for p in ways.get(r["level"], ()))) for r, poly in rooms]
    bare = [r.get("name") or "Room" for r, ok in into if not ok and r.get("phase") != "old" and not re.search(r"shaft|chase|elevator|stair|\bvoid\b|porch|deck|balcon|crawl|attic", r.get("name") or "", re.I)]
    return [_said("Doors to", bare, "Door tool")] if bare and sum(ok for _, ok in into) >= len(into) / 2 else []


def unlit(model, sol):
    """Rooms that got no light or receptacle while others have some, and rooms whose old ones come out with nothing new: [what, where to add it]."""
    T = types_of(model)
    codes = lambda e: [c[0] for c in T[e["type"]].get("cost") or []]
    kinds = (("Lights", lambda c: c.startswith("LT-") and c not in ("LT-EXIT", "LT-EM", "LT-DEMO")), ("Receptacles", lambda c: c in ("EL-RECEP", "EL-GFCI", "EL-FLOORBOX")))
    rooms = [(e, sol["els"][e["id"]]["plan"]["poly"]) for e in model["els"] if e["kind"] == "room" and (sol["els"].get(e["id"]) or {}).get("plan", {}).get("poly")]
    out = []
    for what, fits in kinds:
        its = [e for e in model["els"] if e["kind"] == "item" and any(fits(c) for c in codes(e))]
        if not any(not e.get("phase") for e in its):
            continue                            # none at all: missing() says so for the whole building
        inn = lambda r, poly, ph: any(e["level"] == r["level"] and e.get("phase") in ph and G.inside(e["p"], poly) for e in its)
        bare = []
        for r, poly in rooms:
            name = r.get("name") or "Room"
            if inn(r, poly, (None, "old")) or r.get("phase") == "old" and not inn(r, poly, ("demo",)):
                continue
            if re.search(r"shaft|chase|elevator|\bvoid\b|porch|deck|balcon", name, re.I) or re.search(r"closet|pantry|w\.?i\.?c\b|storage|stor\b", name, re.I) and abs(G.area(poly)) < 60 or what == "Receptacles" and re.search(r"stair|closet|vestibule", name, re.I):
                continue
            bare.append(name)
        if bare:
            out.append(_said(f"{what} in", bare, "Item tool, In every room"))
    return out


def missing(model, rows):
    """What a building of this kind usually has and the model does not price yet: [what, where to add it]."""
    els = [e for e in model["els"] if not e.get("phase")]
    if not any(e["kind"] in ("wall", "floor") for e in els):
        return []
    have, new = {r["code"] for r in rows}, not phased(model)
    house = model.get("use") == "house" or not model.get("use") and not model.get("units") and home(model)
    kinds, T = {e["kind"] for e in els}, types_of(model)
    held = bimretain.missing(model, T, rows) if new else []
    if not kinds & {"floor", "roof", "room"} and not any(e["kind"] == "wall" and not T[e["type"]].get("retain") for e in els):
        return held                             # a job of retaining walls and site work, without a building
    rooms = [e for e in model["els"] if e["kind"] == "room"]
    at = {e["id"]: e for e in model["els"]}
    out = []

    def got(*starts):
        return any(c.startswith(starts) for c in have)

    def say(ok, what, where):
        if not ok:
            out.append([what, where])
    air = any(e["kind"] == "duct" and T[e["type"]].get("sys") not in ("Kitchen exhaust", "Makeup air", "Exhaust air") for e in els)
    heat = air or any(c.startswith("HV-") and "DEMO" not in c and not c.startswith(("HV-EF", "HV-RANGE", "HV-GRILLE", "HV-DUCT", "HV-MAU", "HV-HOOD", "HV-GREASE")) for c in have)      # a bath fan or a hood heats nothing
    shell = [T[e["type"]] for e in els if e["kind"] == "wall" and T[e["type"]].get("ext")]
    inside = bool(shell) and all(not t.get("cost") and t["name"].lower().startswith("existing") for t in shell)      # a store, office or restaurant fitted into a building that stands
    if new:
        say("footing" in kinds or inside, "Footings and foundation walls", "Footing tool, Under the outside walls")
        say("floor" in kinds, "Floor or slab", "Floor tool, Fill inside the outside walls")
        lived = [l for l in model["levels"] if any(e["level"] == l["id"] for e in rooms)]      # the levels with rooms, lowest first
        bare = [l["name"] for l in lived if not any(e["kind"] == "floor" and abs(e.get("offset") or 0) < 2 and e["level"] == l["id"] for e in els)]
        if "floor" in kinds:
            say(not bare, "Floor or slab on " + " and ".join(bare), "Floor tool, Fill inside the outside walls")
        say(len(lived) < 2 or "stair" in kinds, "Stairs between the floors", "Stair tool")
        say(all(_shafted(e, els, T) for e in els if e["kind"] == "item" and T[e["type"]].get("sys") == "Conveying"), "Walls round the elevator shaft", "Select the elevator, Walls round the shaft")
        say("roof" in kinds or inside, "Roof", "Roof tool, Cover the outside walls")
        metal = [e for e in els if e["kind"] == "roof" and T[e["type"]].get("shell")]
        say(all(any(x.get("set") == e["id"] for x in els) for e in metal), "Piers under the columns of the metal building", "Select its roof, Place frames")
        say("roof" not in kinds or metal or not any(t.get("shell") for t in shell), "The metal building itself: its frames, girts and panels are priced with its roof", "Select the roof and pick Metal building roof as its type")
        foot = min((l for l in model["levels"]), key=lambda l: abs(l["elev"]))["id"]
        pads = [e["p"] for e in els if e["kind"] == "footing" and e.get("p")]
        lone = [e for e in els if e["kind"] == "column" and e["level"] == foot and T[e["type"]].get("cost") and not any(math.dist(e["p"], p) < 2 for p in pads) and not any(x["kind"] == "footing" and x.get("a") and _near(e["p"], x["a"], x["b"]) < 1.5 for x in els)]
        say(not lone, f"Pad footings under {len(lone)} column{'s' if len(lone) > 1 else ''}", "Footing tool, a pad under each")
        low = [e for e in els if e["kind"] == "roof" and (e.get("shape") or T[e["type"]].get("shape") or "flat") in ("flat", "shaped") and any(c[0].startswith(("ROOF-TPO", "ROOF-EPDM", "ROOF-PVC", "ROOF-MODBIT", "ROOF-BUR")) for c in T[e["type"]].get("cost") or [])]
        say(not low or got("PL-RD", "RF-SCUPPER", "GUTTER", "RF-GUT"), "Roof drains", "Select the roof, Roof drains")
        say("STL-DECK" not in have or have & {"STL-JOIST", "STL-STRUCT"}, "Joists or beams that carry the steel deck", "Joists and beams tool, or Finish the estimate")
        say(any(T[at[e["host"]]["type"]].get("ext") for e in els if e["kind"] == "door" and e.get("host") in at), "A way in from outside", "Door tool, an outside door")
    if new:
        steps = solve(model, geometry=False)["els"] if house and "stair" in kinds else {}
        few = lambda e: steps.get(e["id"], {"q": {}})["q"].get("risers", 9) < 4      # a house needs no handrail on up to three steps (residential code, R311.7.8)
        bare = [e for e in els if e["kind"] == "stair" and not few(e) and not any(c[1] == "guard" for c in T[e["type"]]["cost"]) and not any(x.get("stair") == e["id"] for x in els)]
        say(not bare, "Railings on the stairs", "Select the stair, Add railings")
    say(rooms, "Rooms, which bring flooring, ceilings, base and paint", "Room tool, Name every closed space")
    if not new:                                 # the building has its services: what the job changes is drawn, and new rooms need theirs
        low = min((l for l in model["levels"] if any(e["kind"] == "wall" and e["level"] == l["id"] for e in model["els"])), key=lambda l: l["elev"], default={"id": ""})["id"]
        new_ = {k for k in ("wall", "floor") if any(e["kind"] == k and e["level"] == low and (k == "floor" or T[e["type"]].get("ext")) for e in els)}
        say(not _undug(model, els, T), *DIGGING)
        say(len(new_) < 2 or "footing" in kinds, "Footings and foundation walls for the addition", "Footing tool, Under the outside walls")
        fresh = [e for e in rooms if e.get("phase") != "old"]
        whole = bool(fresh) and len(fresh) == len(rooms) and any(e["kind"] == "wall" for e in els)      # all of it is fitted out new inside walls that stand
        out += kitchen_lacks(els, T, have)
        if whole and not house and any(re.search(r"rest ?room|toilet|\bbath", e.get("name") or "", re.I) for e in fresh):
            say(got("PL-WC"), "Toilets and sinks in the new restrooms", "Item tool")
        if fresh and (whole or any(e["kind"] == "wall" and T[e["type"]].get("ext") for e in els) or any(e.get("liner") for e in els)):
            say(heat, "Heating and cooling for the new rooms", "Item tool, or System layout")
            say(got("EL-RECEP", "EL-GFCI"), "Receptacles in the new rooms", "Item tool")
            say(any(c.startswith("LT-") and c not in ("LT-EXIT", "LT-EM", "LT-DEMO") for c in have), "Lights in the new rooms", "Item tool")
            if house and any(re.search("bed", e.get("name") or "", re.I) for e in rooms if e.get("phase") != "old"):
                say(got("EL-SMOKE", "FA-"), "A smoke alarm in the new bedroom", "Item tool")
        return out
    if house and _garage(els, T):              # no heat, water or alarms expected in it
        out = [x for x in out if not x[0].startswith("Rooms,")]
        say(got("EL-RECEP", "EL-GFCI"), "Receptacles", "Item tool")
        say(any(c.startswith("LT-") for c in have), "Lights", "Item tool")
        say(got("EL-SERV", "EL-PANEL"), "Electric feed from the house, or a service of its own", "Item tool")
        return out + held
    out += held
    say(not _undug(model, els, T), *DIGGING)
    out += kitchen_lacks(els, T, have)
    say(heat, "Heating and cooling", "Item tool, or System layout" if not house else "Item tool, a furnace, heat pump or ductless unit")
    say(got("EL-SERV", "EL-PANEL"), "Electric service", "Item tool")
    say(got("EL-RECEP", "EL-GFCI"), "Receptacles", "Item tool")
    say(any(c.startswith("LT-") and c not in ("LT-EXIT", "LT-EM") for c in have), "Lights", "Item tool")
    say(got("PL-WC"), "Toilets and other plumbing fixtures", "Item tool")
    if "FUEL-DISP" in have:
        say(got("FUEL-TANK"), "Fuel tank", "Item tool")
        say(got("FUEL-PIPE"), "Fuel pipe from the tank to the pumps", "Pipe or conduit tool")
        say(got("FUEL-LEAK"), "Tank gauge with leak alarm, and the test of the fuel system", "Item tool")
    if not house and rooms and not model.get("units"):
        say(got("LT-EXIT", "LT-EM"), "Exit signs and emergency lights", "Item tool")
    if model.get("units") and not house and any(re.search(r"bed|living|kitchen|guest|suite|studio", e.get("name") or "", re.I) for e in rooms):      # apartments, or rooms people sleep in
        say(got("PL-WH"), "Water heaters", "Item tool")
        say(got("EL-SMOKE", "FA-"), "Smoke alarms", "Item tool")
        say(got("FP-"), "Fire sprinklers", "Sprinkler head tool")
    elif not house:
        say(got("PL-WH") or not got("PL-LAV", "PL-SINK", "PL-KSINK", "PL-SHOWER", "FS-SINK", "PL-MOP"), "Water heater", "Item tool")
    if house:
        say(got("PL-WH"), "Water heater", "Item tool")
        say(got("EL-SMOKE", "FA-"), "Smoke alarms", "Item tool")
    return out


# ---------------------------------------------------------------- a building to start from
STARTS = {"house": "House", "office": "Office building", "warehouse": "Warehouse", "garage": "Detached garage", "metal": "Metal shop building"}


def start_building(use="house", w=40.0, d=28.0, floors=1, fh=None):
    """A complete simple building from a few numbers: something to open, change and price in a minute."""
    if use not in STARTS:
        raise ModelError("Choose a house, an office building, a warehouse, a garage or a metal building.")
    w, d = _f(w, "Width", 12, 1000), _f(d, "Depth", 12, 1000)
    floors = int(_f(floors, "Floors", 1, 12))
    if use in ("warehouse", "garage", "metal"):
        floors = 1
    fh = _f(fh or {"house": 9.5, "office": 13, "warehouse": 24, "garage": 9, "metal": 16}[use], "Floor height", 7, 60)
    m = new_model(f"{STARTS[use]}, {w:g} x {d:g} ft")
    if use in ("house", "garage"):
        m["use"] = "house"
    m["levels"] = [{"id": f"L{i + 1}", "name": "Roof" if i == floors else f"Level {i + 1}", "elev": round(i * fh, 4)} for i in range(floors + 1)]
    els, n, keep = [], [0], {}

    def add(kind, typ=None, **kw):
        n[0] += 1
        e = {"id": f"e{n[0]}", "kind": kind, **({"type": typ} if typ else {}), **{k: v for k, v in kw.items() if v is not None}}
        els.append(e)
        return e["id"]
    box = [[0, 0], [w, 0], [w, d], [0, d]]
    ext = {"house": "W-H-FC", "garage": "W-H-GARAGE", "metal": "W-SHELL", "office": "W-BRICK-CMU", "warehouse": "W-TILTUP"}[use]
    inn = {"house": "W-H-PART", "garage": "W-H-PART", "metal": "W-STUD6", "office": "W-STUD4", "warehouse": "W-STUD6"}[use]
    room = {"house": None, "garage": (None, None, None, None), "metal": ("FLR-SEAL", None, None, None), "office": ("FLR-CPT", "CLG-ACT", "BASE-RB", "PNT-WALL"), "warehouse": ("FLR-SEAL", None, None, None)}[use]
    T = {t["id"]: t for t in library()["types"]}

    def windows(host, L, typ, step, skip=()):
        k = max(1, int(L // step))
        for i in range(k):
            s = (i + .5) * L / k
            if all(abs(s - x) > r + T[typ]["w"] / 2 + .5 for x, r in skip):
                add("window", typ, host=host, at=round(s, 3))
        keep[host] = skip

    def beside():
        """A window in the way of a partition moves along the wall, to the nearest spot that is clear."""
        at = {e["id"]: e for e in els}
        for o in [e for e in els if e["kind"] == "window"]:
            h, half = at[o["host"]], T[o["type"]]["w"] / 2
            L = math.dist(h["a"], h["b"])
            u = [(h["b"][k] - h["a"][k]) / L for k in (0, 1)]
            bad = [(0, half + .75), (L, half + .75)] + [(x, r + half + .4) for x, r in keep.get(h["id"], ())]
            bad += [(e["at"], (T[e["type"]]["w"]) / 2 + half + .5) for e in els if e is not o and e.get("host") == h["id"]]
            for e in els:
                if e["kind"] == "wall" and e is not h and e["level"] == h["level"] and e["type"] == inn:
                    for p in (e["a"], e["b"]):
                        q = (p[0] - h["a"][0], p[1] - h["a"][1])
                        if abs(q[1] * u[0] - q[0] * u[1]) < .3:
                            bad.append((q[0] * u[0] + q[1] * u[1], half + T[inn]["thick"] / 24 + .25))
            free = [s for s in [o["at"], *(x + k * r for x, r in bad for k in (1, -1))] if 0 < s < L and all(abs(s - x) >= r - 1e-6 for x, r in bad)]
            if free:
                o["at"] = round(min(free, key=lambda s: abs(s - o["at"])), 3)

    def rooms_at(lv, items):
        for name, x, y in items:
            add("room", level=lv, p=[x, y], name=name, **(house_room(name, True) if use == "house" else dict(zip(("floor", "ceiling", "base_f", "walls"), room))))
    # the stair: along the middle wall of a house, turning back in the front corner of a narrow one, and in a bay of its own in
    # an office building. Where none of these leaves room to step on and off, the building has no stair and the window says so
    st = types_of({"types": []})["S-WOOD" if use == "house" else "S-STEEL"]
    n_up = math.ceil(fh * 12 / (st.get("rmax") or bimstair.RISER) - 1e-9) - 1
    run = n_up * (st.get("tread") or bimstair.TREAD) / 12
    bays = max(2, round(w / 14))
    half = (math.ceil((n_up + 1) / 2) - 1) * (st.get("tread") or bimstair.TREAD) / 12       # one flight of a stair that turns back
    stair = hole = None
    hy, corner = round(d * .5, 2), False
    if floors > 1 and use == "house":
        sx, sy = round(w * .3 + 4.5, 2), round(d / 2 - 2.3, 2)
        if sx + run < w - 5:
            stair = {"p": [sx, sy], "dir": 0, "w": 3.5}
        elif w >= 20 and d >= 22 and .75 + 3 + half + 3.2 < d - 8:
            foot = round(.75 + 3 + half, 2)
            stair, corner = {"p": [round(w - 5.6, 2), foot], "dir": 270, "w": 3, "shape": "U"}, True
            hy = round(max(d * .5, foot + 3.2), 2)
    if floors > 1 and use == "office" and w / bays > 10 and d / 2 - 3 > half + 8.8:
        stair = {"p": [round(w / bays * .5 + 2.17, 2), round(d / 2 + 7.2, 2)], "dir": 90, "w": 4, "shape": "U"}
    if stair:
        hole = [[round(x, 3) for x in p] for p in bimstair.stair(stair, st, fh, 0)[3]["well"]]
    for f in range(floors):
        lv = f"L{f + 1}"
        top = f == floors - 1
        add("floor", ("F-H-SLAB" if use in ("house", "garage") else "F-SOG6") if f == 0 else {"house": "F-WOOD", "office": "F-COMP"}.get(use, "F-COMP"), level=lv, poly=box, follow=lv,
            holes=[hole] if f and hole else None)
        W = [add("wall", ext, level=lv, a=box[i], b=box[(i + 1) % 4]) for i in range(4)]
        if f == 0:
            for i in range(4):
                add("footing", "G-STRIP24", level=lv, a=box[i], b=box[(i + 1) % 4], offset=-2.5)
                add("wall", "W-CONC8", level=lv, a=box[i], b=box[(i + 1) % 4], base=-2.5, height=2.0)
        clear = round(fh - 1.1, 3) if not top else None
        if use == "garage":                     # one wide door, two doors where they fit, or one narrow door, spread along the front
            fit = next(x for x in (("D-H-GAR16", "D-H-GAR16"), ("D-H-GAR16", "D-H-GAR9"), ("D-H-GAR16",), ("D-H-GAR9",), ()) if sum(T[t]["w"] + 1.5 for t in x) + 1.5 <= w)
            gap, at = (w - sum(T[t]["w"] for t in fit)) / (len(fit) + 1), 0
            for t in fit:
                add("door", t, host=W[0], at=round(at + gap + T[t]["w"] / 2, 2))
                at += gap + T[t]["w"]
            add("door", "D-H-ENTRY", host=W[1], at=round(d * .75, 2))
            windows(W[3], d, "N-H-3050", 14)
            rooms_at(lv, [("Garage", w / 2, d / 2)])
            n_l, n_r = max(1, round(w / 14)), max(1, round(d / 14))
            for i in range(n_l):
                for j in range(n_r):
                    add("item", "I-H-LIGHT", level=lv, p=[round((i + .5) * w / n_l, 2), round((j + .5) * d / n_r, 2)], rot=0)
            back = T[ext]["thick"] / 24 + .1
            for x, y, rot in ((w * .25, d - back, 0), (w * .75, d - back, 0), (back, d * .25, 90), (w - back, d * .4, 270)):
                add("item", "I-H-GFCI", level=lv, p=[round(x, 2), round(y, 2)], rot=rot)
        elif use == "metal":                    # overhead doors in the middle of the front bays, one bay in from the end where it can be
            bays = max(1, math.ceil(w / bimmetal.BAY - 1e-6)) if w >= d else 0        # frames across the front wall, or none when the front is an end wall
            mids, big = [w * (i + .5) / bays for i in range(bays)] if bays else [w / 2], fh >= 13.5 and (w / bays if bays else w) >= 14.5
            big = big and w >= 22
            for x in mids[1::3] or mids[:1]:
                add("door", "D-OH-1212" if big else "D-OH-1010", host=W[0], at=round(x, 2))
            if len(mids) == 1 and w < 22:      # no room beside the big door
                add("door", "D-HM-3070", host=W[1], at=round(d / math.ceil(d / bimmetal.BAY - 1e-6) / 2, 2))
            else:
                add("door", "D-HM-3070", host=W[0], at=round(mids[0] if len(mids) > 1 else mids[0] + 9, 2))
            add("door", "D-HM-3070", host=W[2], at=round(mids[0] if len(mids) > 1 else w / 2, 2))
            rooms_at(lv, [("Shop", w / 2, d / 2)])
            n_l, n_r = max(1, round(w / 20)), max(1, round(d / 20))
            for i in range(n_l):
                for j in range(n_r):
                    add("item", "I-HIGHBAY", level=lv, p=[round((i + .5) * w / n_l, 2), round((j + .5) * d / n_r, 2)], rot=0, z=round(fh - 2, 2))
            back = T[ext]["thick"] / 24 + .1
            add("item", "I-PANEL", level=lv, p=[round(w - back - .15, 2), round(d * .3, 2)], rot=270)
            for i in range(max(2, round(w / 25))):
                add("item", "I-RECEP", level=lv, p=[round((i + .3) * w / max(2, round(w / 25)), 2), round(d - back, 2)], rot=0)
            add("item", "I-UH", level=lv, p=[round(w / n_l if n_l > 1 else w * .25, 2), round(d - 6, 2)], rot=0, z=round(fh - 4, 2))
        elif use == "house":
            mid = add("wall", inn, level=lv, a=[0, hy], b=[w, hy], height=clear)
            x1, x2 = round(w * .3, 2), round(w * .62, 2)
            c1 = add("wall", inn, level=lv, a=[x1, hy], b=[x1, d], height=clear)
            x3 = round(max(w * .78, w * .3 + 7.7 + run), 2) if stair else x2        # 3 ft to step off at the top
            study = f and not corner and w - x3 > 6.5
            c2 = add("wall", inn, level=lv, a=[x3, 0] if f else [x2, hy], b=[x3, hy] if f else [x2, d], height=clear) if study or not f else None
            by = [(w - 3.9, 3.6)] if corner and not top else []                    # no window where the stair and its landing cross it
            if f == 0:
                add("door", "D-H-ENTRY", host=W[0], at=round(w * .5, 2))
                windows(W[0], w, "N-H-4040", 9, [(w * .5, 1.5), *by])
            else:
                windows(W[0], w, "N-H-4040", 9, by)
            windows(W[1], d, "N-H-3050", 12, [(5, 5.5)] if by else ())
            windows(W[2], w, "N-H-3050", 10)
            windows(W[3], d, "N-H-3050", 12)
            add("door", "D-H-IN28", host=mid, at=round(x1 / 2, 2))
            add("door", "D-H-IN28", host=mid, at=round(x1 + (1.8 if x2 - x1 < 11 else 2.5), 2))
            if c2:
                add("door", "D-H-IN28", host=c2 if f else mid, at=2.5 if f else round(max(w * .8, w * .3 + 7 + run) if stair and not corner else w * .8, 2))
            if f == 0:
                rooms_at(lv, [("Living and kitchen", w * .2, d * .25), ("Bedroom 1", x1 / 2, d * .75), ("Bath", (x1 + x2) / 2, d * .75), ("Bedroom 2", (x2 + w) / 2, d * .75)])
                bx = (x1 + x2) / 2
                add("item", "I-H-WC", level=lv, p=[round(bx - (2.5 if x2 - x1 < 11 else 3.2), 2), round(d - 1.8, 2)], rot=0)
                add("item", "I-H-VANITY", level=lv, p=[round(bx if x2 - x1 < 11 else bx - .5, 2), round(d - 1.4, 2)], rot=0)
                tight = x2 - x1 < 11                        # a small bath has its shower beside the door, along the wall
                add("item", "I-H-SHOWER", level=lv, p=[round(x2 - 1.9, 2), round(hy + 2.6, 2)] if tight else [round(bx + 3.2, 2), round(d - 2, 2)], rot=90 if tight else 0)
                add("item", "I-H-BASE", level=lv, p=[1.6 if corner else round(w - 1.6, 2), round(d * .2, 2)], rot=270 if corner else 90, w=round(min(10, d * .35), 2))
            else:
                rooms_at(lv, [("Loft", x1 / 2, d * .25), *([("Office", (x3 + w) / 2, d * .25)] if study else []), ("Bedroom 3", x1 / 2, d * .75), ("Bedroom 4", (x1 + w) / 2, d * .75)])
        elif use == "office":
            y1, y2 = round(d / 2 - 3, 2), round(d / 2 + 3, 2)

            def light(xa, xb, ya, yb, taken):       # one for about each 100 SF in even rows, moved off sprinkler heads and diffusers
                nx, ny = max(1, round((xb - xa) / 10)), max(1, round((yb - ya) / 10))
                for a in range(nx):
                    for b in range(ny):
                        x, y = xa + (xb - xa) * (a + .5) / nx, ya + (yb - ya) * (b + .5) / ny
                        x += next((s for s in (0, 1.5, -1.5, 3, -3) if all(abs(x + s - q[0]) > 1.6 or abs(y - q[1]) > 2.6 for q in taken)), 0)
                        add("item", "I-TROFFER", level=lv, p=[round(x, 2), round(y, 2)])
            H1 = add("wall", inn, level=lv, a=[0, y1], b=[w, y1], height=clear)
            H2 = add("wall", inn, level=lv, a=[0, y2], b=[w, y2], height=clear)
            k = bays
            for i in range(1, k):
                x = round(w * i / k, 2)
                add("wall", inn, level=lv, a=[x, 0], b=[x, y1], height=clear)
                add("wall", inn, level=lv, a=[x, y2], b=[x, d], height=clear)
            for i in range(k):
                x = w * (i + .5) / k
                add("door", "D-WD-3070", host=H1, at=round(x, 2))
                add("door", "D-WD-3070", host=H2, at=round(x, 2))
                rooms_at(lv, [(f"Office {f + 1}{i * 2 + 1:02d}", x, round(y1 * .3, 2)), ("Stair" if stair and i == 0 else f"Office {f + 1}{i * 2 + 2:02d}", x, round(d - y1 * .1 if stair and i == 0 else d - y1 * .3, 2))])
                for yy in (y1 * .62, d - y1 * .62):
                    if stair and i == 0 and yy > y1:
                        continue
                    add("item", "I-DIFF", level=lv, p=[round(x - 3, 2), round(yy, 2)])
                    end = yy + 4 if yy < y1 else yy - 4         # a branch off the corridor duct, ending near the diffuser
                    if abs(end - d / 2) > 2:
                        add("duct", "M-DUCT-1210", level=lv, path=[[round(x - 3, 2), d / 2], [round(x - 3, 2), round(end, 2)]], z=10.5)
                for lo, hi in ((0, y1), (y2, d)):               # heads in each room on one branch from the corridor main
                    rows, _, _ = bimmep.layout([(w * i / k, lo), (w * (i + 1) / k, lo), (w * (i + 1) / k, hi), (w * i / k, hi)])
                    heads = [q for r in rows for q in r]
                    for q in heads:
                        add("item", "I-HEAD-P", level=lv, p=q)
                    taken = heads + [(w * (i + .5) / k - 3, y1 * .62 if not lo else d - y1 * .62)]
                    if not (stair and i == 0 and lo):
                        light(w * i / k, w * (i + 1) / k, lo, hi, taken)
                    for hx in sorted({q[0] for q in heads}):
                        far = max((q[1] for q in heads if q[0] == hx), key=lambda v: abs(v - d / 2))
                        fed = sum(q[0] == hx for q in heads)
                        add("pipe", "P-SPR", level=lv, path=[[hx, far], [hx, d / 2 + 2]], z=9.5, size="1 in" if fed < 3 else "1-1/2 in" if fed < 6 else "2 in")
            rooms_at(lv, [("Corridor", w * .5, d / 2 - 1.6)])
            add("duct", "M-DUCT-2414", level=lv, path=[[3, d / 2], [w - 3, d / 2]], z=10.5)
            add("pipe", "P-SPR", level=lv, path=[[2, d / 2 + 2], [w - 2, d / 2 + 2]], z=9.5, size="4 in")
            if f == 0:                          # the riser that feeds every floor's main
                add("pipe", "P-SPR", level=lv, path=[[2, d / 2 + 2]] * 2, zs=[0, round((floors - 1) * fh + 9.5, 3)], z=0, size="4 in")
            hall = [q for r in bimmep.layout([(0, y1), (w, y1), (w, y2), (0, y2)])[0] for q in r]
            for q in hall:
                add("item", "I-HEAD-P", level=lv, p=q)
            light(0, w, y1, y2, hall)
            if stair:
                add("item", "I-TROFFER", level=lv, p=[round(w / k - 3, 2), round(y2 + 3, 2)])
            for i in (0, 2):
                windows(W[i], w, "N-ALUM-5050", 9, [(w - w / bays / 2, 4.2)] if stair and i == 2 and not top else ())
            if f == 0:
                add("door", "D-AL-3070", host=W[1], at=round(d / 2, 2))
                add("door", "D-AL-3070", host=W[3], at=round(d / 2, 2))
        else:
            k = max(1, int(w // 40))
            for i in range(1, k + 1):
                add("column", "C-W10X33", level=lv, p=[round(w * i / (k + 1), 2), round(d / 2, 2)], height=fh)
                add("footing", "G-PAD6", level=lv, p=[round(w * i / (k + 1), 2), round(d / 2, 2)], offset=-1)
            xs = [0] + [round(w * i / (k + 1), 2) for i in range(1, k + 1)] + [w]
            for a, b in zip(xs, xs[1:]):
                add("beam", "B-W18X35", level=f"L{f + 2}", a=[a, round(d / 2, 2)], b=[b, round(d / 2, 2)], offset=0)
            for i in range(max(1, int(w // 45))):
                add("door", "D-OH-1010", host=W[0], at=round((i + .5) * w / max(1, int(w // 45)), 2))
            add("door", "D-HM-3070", host=W[1], at=5)
            add("door", "D-HM-3070", host=W[3], at=5)
            rooms_at(lv, [("Warehouse", w / 2, d / 4)])
    beside()
    rl = f"L{floors + 1}"
    r = add("roof", {"house": "R-SHINGLE", "garage": "R-SHINGLE-G", "metal": "R-SHELL", "office": "R-TPO", "warehouse": "R-TPO"}[use], level=rl, poly=box, follow=f"L{floors}", overhang=1.5 if use in ("house", "garage") else 0)
    if use in ("house", "garage", "metal"):
        for e in els:
            if e["kind"] == "wall" and e["level"] == f"L{floors}" and e["type"] == ext:
                e["roof"] = r
    if use == "metal":
        out = T[ext]["thick"] / 24           # the roof reaches the outside of its walls
        for e in bimmetal.frames({**m, "els": els}, T, {**next(e for e in els if e["id"] == r), "poly": [[-out, -out], [w + out, -out], [w + out, d + out], [-out, d + out]]}):
            add(e.pop("kind"), e.pop("type"), **e)
    if use == "office":
        add("item", "I-RTU", level=rl, p=[round(w / 2, 2), round(d / 2, 2)], z=.6)
    if stair:
        for f in range(floors - 1):
            i = add("stair", "S-WOOD" if use == "house" else "S-STEEL", level=f"L{f + 1}", **stair)
            for side in ("left", "right"):
                if use == "office" or corner or side == "right":          # the other side of a straight house stair is the wall
                    add("railing", "H-WOOD" if use == "house" else "H-PICKET", level=f"L{f + 1}", stair=i, side=side)
    bents = max(1, math.ceil(w / bimmetal.BAY - 1e-6)) if use == "metal" and w >= d else 2
    for i, x in enumerate([round(w * i / bents, 2) for i in range(bents + 1)]):
        m["grids"].append({"id": f"g{i}", "name": str(i + 1), "a": [x, -10], "b": [x, d + 6]})
    bents = max(1, math.ceil(d / bimmetal.BAY - 1e-6)) if use == "metal" and d > w else 1
    for i, y in enumerate([round(d * i / bents, 2) for i in range(bents + 1)]):
        m["grids"].append({"id": f"h{i}", "name": chr(65 + i) if i < 26 else f"A{i}", "a": [-10, y], "b": [w + 6, y]})
    m["els"] = els
    m = clean(m)
    follow(m)
    if stair:                                   # railings round the openings upstairs
        sol = solve(m, geometry=False)
        for e in [e for e in m["els"] if e["kind"] == "stair"]:
            up = f"L{int(e['level'][1:]) + 1}"
            m["els"] += [{"id": f"{e['id']}r{i}", "kind": "railing", "type": "H-WOOD" if use == "house" else "H-PICKET", "level": up, "rim": e["id"], "path": path} for i, path in enumerate(sol["els"][e["id"]]["plan"]["rim"])]
        m = clean(m)
    return m


# ---------------------------------------------------------------- walls read from a plan sheet
def from_sheet(sheet, level="L1", ext="W-WOOD6-FC", inn="W-WOOD4", height=None, place=None):
    """Model walls and openings from a drawing sheet BidLine has read: its wall lines (sheet["walls"]: horizontal and vertical
    centers in PDF points) and, where the room reader has run, the openings and rooms it kept in sheet["spaces"]. A list given
    as place gets where the sheet's top left corner lies in the model, so the sheet can be laid under its walls."""
    ppf = float(sheet.get("ppf") or 0)
    raw = [w for w in sheet.get("walls") or [] if w["o"] != "x"]
    angled = [w for w in sheet.get("walls") or [] if w["o"] == "x"]
    if ppf <= 0 or not raw:
        raise ModelError("BidLine has no wall lines with a scale for this sheet yet. Set the sheet's scale on its page first.")
    sp = sheet.get("spaces") or {}
    H = float(sheet.get("h") or max(s["b"] if s["o"] == "v" else s["c"] for s in raw))
    segs = []
    for s in raw:
        q = {"o": s["o"], "t": float(s.get("thick_in") or 5) / 12}
        if s["o"] == "h":
            q |= {"c": (H - s["c"]) / ppf, "a": min(s["a"], s["b"]) / ppf, "b": max(s["a"], s["b"]) / ppf}
        else:
            q |= {"c": s["c"] / ppf, "a": (H - max(s["a"], s["b"])) / ppf, "b": (H - min(s["a"], s["b"])) / ppf}
        segs.append(q)
    ops = []
    for o in sp.get("openings") or []:
        x0, y0, x1, y1 = o["bbox"]
        ops.append({"x": (x0 + x1) / 2 / ppf, "y": (H - (y0 + y1) / 2) / ppf, "w": float(o.get("width_ft") or 3), "door": bool(o.get("door"))})
    merged, holes = [], []
    for o in ("h", "v"):   # one wall across its openings
        for s in sorted((s for s in segs if s["o"] == o), key=lambda s: (round(s["c"], 1), s["a"])):
            last = next((m for m in reversed(merged) if m["o"] == o and abs(m["c"] - s["c"]) < .35 and s["a"] >= m["a"]), None)
            if last:
                gap = s["a"] - last["b"]
                mid = (s["a"] + last["b"]) / 2
                hit = next((q for q in ops if abs((q["x"] if o == "h" else q["y"]) - mid) < 1 + gap / 2 and abs((q["y"] if o == "h" else q["x"]) - s["c"]) < 1), None)
                if gap <= .1 or hit and gap < 16:
                    if gap > .1:
                        holes.append((last, mid, gap, hit["door"]))
                    last["b"] = max(last["b"], s["b"])
                    continue
            merged.append(dict(s))
    for m in merged:   # corners stop at the inside face: carry each end to the center of the wall it meets
        for end in ("a", "b"):
            best = None
            for q in merged:
                if q["o"] == m["o"]:
                    continue
                reach = q["t"] / 2 + .6
                if q["a"] - m["t"] - .6 <= m["c"] <= q["b"] + m["t"] + .6 and abs(q["c"] - m[end]) <= reach and (best is None or abs(q["c"] - m[end]) < abs(best - m[end])):
                    best = q["c"]
            if best is not None:
                m[end + "2"] = best
    for m in merged:
        m["a"], m["b"] = m.get("a2", m["a"]), m.get("b2", m["b"])
    merged = [m for m in merged if m["b"] - m["a"] > .5]
    if not merged:
        raise ModelError("No walls long enough to model were found on this sheet.")
    x0 = min(m["a"] if m["o"] == "h" else m["c"] for m in merged)
    y0 = min(m["c"] if m["o"] == "h" else m["a"] for m in merged)
    x1 = max(m["b"] if m["o"] == "h" else m["c"] for m in merged)
    y1 = max(m["c"] if m["o"] == "h" else m["b"] for m in merged)
    if place is not None:
        place[:] = [round(-x0, 4), round(H / ppf - y0, 4)]
    els = []
    for i, m in enumerate(merged):
        c = m["c"] - (y0 if m["o"] == "h" else x0)
        base = x0 if m["o"] == "h" else y0
        a, b = m["a"] - base, m["b"] - base
        edge = min(m["c"] - (y0 if m["o"] == "h" else x0), (y1 if m["o"] == "h" else x1) - m["c"]) < 1
        m["id"], m["base"] = f"pw{i + 1}", m["a"]
        els.append({"id": m["id"], "kind": "wall", "type": ext if edge else inn, "level": level, "a": [round(a, 3), round(c, 3)] if m["o"] == "h" else [round(c, 3), round(a, 3)],
                    "b": [round(b, 3), round(c, 3)] if m["o"] == "h" else [round(c, 3), round(b, 3)], **({"height": height} if height else {})})
    for i, s in enumerate(angled):
        (ax, ay), (bx, by) = s["p"]
        els.append({"id": f"pa{i + 1}", "kind": "wall", "type": inn, "level": level, "a": [round(ax / ppf - x0, 3), round((H - ay) / ppf - y0, 3)],
                    "b": [round(bx / ppf - x0, 3), round((H - by) / ppf - y0, 3)], **({"height": height} if height else {})})
    for i, (m, mid, gap, door) in enumerate(holes):
        if "id" not in m:
            continue
        els.append({"id": f"po{i + 1}", "kind": "door" if door else "window", "type": "D-WD-3070" if door else "N-VINYL-3050", "host": m["id"], "at": round(mid - m["base"], 3), "w": round(gap, 3)})
    for i, r in enumerate(sp.get("rooms") or []):
        ring = r.get("ring") or []
        if len(ring) < 3 or r.get("repeat_of"):
            continue
        pts = [(p[0] / ppf - x0, (H - p[1]) / ppf - y0) for p in ring]
        t = max(G.triangles(pts), key=lambda t: abs(G.cross(*t)), default=None)
        if t:
            els.append({"id": f"pr{i + 1}", "kind": "room", "level": level, "p": [round(sum(p[0] for p in t) / 3, 3), round(sum(p[1] for p in t) / 3, 3)], "name": str(r.get("name") or "Room")[:60]})
    return els


# ---------------------------------------------------------------- opened models (IFC and .rvt): objects by type, matched to price lines
STEEL = 490.0       # pounds per cubic foot
_RULES = [   # kind, words in the type or material name, assembly, measure, factor. The first that fits is suggested.
    ("Wall", r"brick", "BRICK-VEN", "area", 1), ("Wall", r"cmu|block|masonry", "CMU-8", "area", 1), ("Wall", r"stud|partition|interior|gypsum|trennwand|drywall", "PART-362-2S", "area", 1),
    ("Wall", r"concrete|beton|\bconc\b|cl_w", "CONC-WALL", "volume", 1 / 27), ("Wall", r"timber|wood|2x6|frame", "WD-WALL-2X6", "area", 1), ("Wall", r"storefront", "SF-ALUM", "area", 1), ("Wall", r"curtain", "CURTAIN-WALL", "area", 1),
    ("Panel or plate", r"glaz|glass|curtain|system panel|verglas", "CURTAIN-WALL", "area", 1),
    ("Floor or slab", r"hollow", "PC-HOLLOWCORE", "area", 1), ("Floor or slab", r"\bdeck(?:ing)?\b", "CONC-SLAB-DECK", "area", 1), ("Floor or slab", r"wood finish|hardwood|parquet", "FLR-WOOD", "area", 1), ("Floor or slab", r"timber|wood|joist", "WD-IJOIST", "area", 1), ("Floor or slab", r"grade|slab|concrete|beton|generic", "CONC-SOG", "area", 1),
    ("Roof", r"shingle", "ROOF-SHINGLE", "area", 1 / 100), ("Roof", r"seam|metal", "ROOF-METAL", "area", 1), ("Roof", r"epdm", "ROOF-EPDM", "area", 1), ("Roof", r"", "ROOF-TPO", "area", 1),
    ("Ceiling or covering", r"\bgrid\b|acoustic|akustik|lay-?in\b|\bact\b|\b(?:600|610|625) ?x ?(?:600|610|625|1200|1220|1250)\b|2' ?x ?[24]'", "CLG-ACT", "area", 1),
    ("Ceiling or covering", r"gwb|gypsum|plaster|gips|furred|plain|stud layer", "CLG-GWB", "area", 1), ("Ceiling or covering", r"ceiling|grid|tile|compound|decke", "CLG-ACT", "area", 1),
    ("Door", r"overhead|sectional|garage|tor\b", "DOOR-OH-SECT", "count", 1), ("Door", r"glass|curtain|storefront|glas", "DOOR-ALUM", "count", 1), ("Door", r"wood|flush|timber|interior|holz", "DOOR-WD", "count", 1), ("Door", r"", "DOOR-HM", "count", 1),
    ("Window", r"vinyl", "WIN-VINYL", "area", 1 / 15), ("Window", r"", "WIN-ALUM", "area", 1),
    ("Column", r"concrete|beton|\bconc", "CONC-COL", "volume", 1 / 27), ("Column", r"\bw\d|\bw-|wide flange|hss|\buc\b|\bub\b|shs|chs|rhs|steel|stahl|ipe|hea|heb|pipe", "STL-STRUCT", "volume", STEEL / 2000),
    ("Beam", r"^(?!.*wood).*(bar joist|k-series|open.?web|joist girder)", "STL-JOIST", "length", 1), ("Beam", r"glulam", "WD-GLULAM", "length", 1), ("Beam", r"lvl|timber|wood|holz", "WD-LVL", "length", 1), ("Beam", r"concrete|beton|\bconc", "CONC-GRBEAM", "volume", 1 / 27), ("Beam", r"", "STL-STRUCT", "volume", STEEL / 2000),
    ("Footing", r"", "CONC-FTG", "volume", 1 / 27), ("Reinforcing", r"", "REBAR", "volume", STEEL), ("Railing", r"glass|glas\b|panel", "RAIL-PIPE", "length", 1), ("Railing", r"handrail|handlauf|\bpipe\b", "RAIL-PIPE", "length", 1), ("Railing", r"", "STL-GUARD", "length", 1),
    ("Stair", r"wood|residential|timber|holz", "WD-STAIR", "risers", 1),
    ("Stair", r"precast|fertig", "PC-STAIR", "count", 1), ("Stair", r"concrete|beton|brick|cast.in.place", "CONC-PLACE", "volume", 1 / 27), ("Stair", r"", "STL-STAIR", "risers", 1),
    ("Duct or pipe run", r"\bducts?\b|luftkanal", "HV-DUCT", "skin", 1.156), ("Duct or pipe fitting", r"\bducts?\b|luftkanal", "HV-DUCT", "skin", 1.156),
    ("Duct", r"", "HV-DUCT", "skin", 1.156), ("Duct fitting", r"", "HV-DUCT", "skin", 1.156), ("Air outlet", r"return|exhaust|abluft", "HV-GRILLE", "count", 1), ("Air outlet", r"", "HV-DIFF", "count", 1), 
    ("Pipe", r"sanit|waste|vent|soil", "PL-SAN", "length", 1), ("Pipe", r"storm|rain", "PL-STORM", "length", 1), ("Pipe", r"hydronic|heating|chilled|return|supply", "HV-PIPE", "length", 1), ("Pipe", r"fire|sprink", "FP-MAIN", "length", 1), ("Pipe", r"", "PL-DW", "length", 1),
    ("Sprinkler", r"", "FP-HEAD", "count", 1),
    ("Cable tray", r"", "EL-TRAY", "length", 1)]


def paired(name, width=0):
    """True for a door of two leaves, by its type name or its width in feet. BidLine's door prices are for one leaf."""
    return (width or 0) > 4.6 or bool(re.search(r"dbl|double|pair", name, re.I) and not re.search(r"acting", name, re.I))


def _storeys(levels, floors, rooms):
    """[{"name", "area", "edge", "rooms": [[name, SF, perimeter ft]]}] lowest first, for the levels people use. floors: (level,
    SF, edge ft, point, holds(point)). Slabs over one another on a level (a topping, a finish) count once."""
    out, used = [], {r[0] for r in rooms} or {f[0] for f in floors}
    for l in sorted(levels, key=lambda l: l["elev"]):
        if l["id"] not in used:
            continue
        kept, mine = [], [r[1:] for r in rooms if r[0] == l["id"]]
        for f in sorted((f for f in floors if f[0] == l["id"]), key=lambda f: -f[1]):
            if not any(k[4](f[3]) for k in kept):
                kept.append(f)
        slab, net = sum(f[1] for f in kept), sum(r[1] for r in mine)
        out.append({"name": l["name"], "area": round(slab if slab > .6 * net else net * 1.08, 1), "edge": round(kept[0][2], 1) if kept and slab > .6 * net and kept[0][2] >= 3.5 * slab ** .5 else 0,
                    "rooms": [[n, round(a, 1), round(q, 1)] for n, a, q in mine]})
    return [x for x in out if x["area"] > 0]


def storeys(model, sol):
    """The floors and rooms of the project's own model, new and kept, for Finish the estimate."""
    E = {e["id"]: e for e in model["els"]}
    there = [(E[i], r) for i, r in sol["els"].items() if r.get("ph") != "demo" and not str(E[i].get("type") or "").startswith(("DG-SITE-", "DG-DECK", "DG-STOOP"))]     # a drawn lawn, driveway, deck or landing is not a floor of the house

    def slab(r):
        poly = r["plan"]["poly"]
        t = max(G.triangles(poly), key=lambda t: abs(G.area(t)))            # a point surely inside, also in an L or a U
        return [sum(q[k] for q in t) / 3 for k in (0, 1)], lambda pt: G.inside(pt, poly)
    # the floor area of a building counts the openings of its stairs, elevators and shafts, and leaves out a room open to the one below
    T = types_of(model)
    ways = [r["plan"]["poly"] for e, r in there if e["kind"] == "stair" and (r.get("plan") or {}).get("poly")]
    ways = [[(min(p[k] for p in q) + max(p[k] for p in q)) / 2 for k in (0, 1)] for q in ways] + [e["p"] for e, r in there if e["kind"] == "item" and e.get("p") and T[e["type"]].get("sys") == "Conveying"]

    def whole(r):
        return r["q"].get("area", 0) + sum(abs(G.area(h)) for h in r["plan"].get("holes") or [] if abs(G.area(h)) <= 40 or any(G.inside(p, h) for p in ways))
    out = _storeys(model["levels"], [(e["level"], whole(r), G.perimeter(r["plan"]["poly"]), *slab(r)) for e, r in there if e["kind"] == "floor" and (r.get("plan") or {}).get("poly")],
                   [(e["level"], e.get("name") or "Room", r["q"].get("area", 0), r["q"].get("perimeter", 0)) for e, r in there if e["kind"] == "room"])
    for f in out:                               # the walls a townhouse shares with the next homes
        on = {l["id"] for l in model["levels"] if l["name"] == f["name"]}
        party = sum(r["q"].get("length", 0) for e, r in there if e["kind"] == "wall" and e["level"] in on and e["type"] == "DG-PARTY")
        if party:
            f["shared"] = round(party, 1)
    return out


def phased(model):
    """Whether part of what is drawn stands already or comes out, so the job is a remodel."""
    return any(e.get("phase") and e["kind"] != "room" for e in model["els"])


def touched(model, sol):
    """The same for a remodel: only the rooms with work in them. A room counts when any finish is new or taken out, when a new
    wall or a closed opening is on its sides, or when something in it is new or comes out."""
    E = {e["id"]: e for e in model["els"]}
    work = []                                   # (level, a point) of every object that is new or comes out
    for i, r in sol["els"].items():
        pl = r.get("plan") or {}
        if r["kind"] != "room" and r.get("ph") != "old":
            for pt in [pl["c"]] if pl.get("c") else pl.get("path") or ([[sum(q[k] for q in pl["poly"]) / len(pl["poly"]) for k in (0, 1)]] if pl.get("poly") else []):
                work.append((r.get("level"), pt))
    out = []
    for l in sorted(model["levels"], key=lambda l: l["elev"]):
        rooms = []
        for i, r in sol["els"].items():
            e = E[i]
            if e["kind"] != "room" or e["level"] != l["id"] or not r["q"].get("area"):
                continue
            q, poly = r["q"], r["plan"]["poly"]
            if e.get("phase") != "old" or e.get("redo") or e.get("strip") or q.get("patch_wall") or q.get("patch_base") or any(lv == l["id"] and G.inside(pt, poly) for lv, pt in work):
                rooms.append([e.get("name") or "Room", round(q["area"], 1), round(q["perimeter"], 1)])
        if rooms:
            out.append({"name": l["name"], "area": round(sum(x[1] for x in rooms), 1), "edge": 0, "rooms": rooms})
    return out


def _outline(t):
    """The length of the outside edge of a slab, ft, from its triangles (n, 3, 3): the edges of its top that belong to one triangle
    only, those round the outside and not round a shaft. 0 when the triangles do not close."""
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    top = np.round(t[n[:, 2] > .9 * np.linalg.norm(n, axis=1) + 1e-9][:, :, :2] * 100).astype(int)
    if not 0 < len(top) < 20000:
        return 0
    edges, near = {}, {}
    for a, b, c in top.tolist():
        for u, v in ((a, b), (b, c), (c, a)):
            k = tuple(sorted((tuple(u), tuple(v))))
            edges[k] = edges.get(k, 0) + 1
    for u, v in (k for k, m in edges.items() if m == 1 and k[0] != k[1]):
        near.setdefault(u, []).append(v)
        near.setdefault(v, []).append(u)
    best = (0, 0)
    while near:                                         # one ring after the other; the largest is the outside
        at = [next(iter(near))]
        ring, long = set(at), 0
        while at:
            u = at.pop()
            for v in near.get(u, ()):
                long += math.dist(u, v) / 200
                if v not in ring:
                    ring.add(v)
                    at.append(v)
        if any(len(near[u]) % 2 for u in ring):
            return 0
        for u in ring:
            near.pop(u)
        xs, ys = [u[0] for u in ring], [u[1] for u in ring]
        best = max(best, ((max(xs) - min(xs)) * (max(ys) - min(ys)), long))
    size = np.linalg.norm(n, axis=1) / 2
    sides, deep = size[np.abs(n[:, 2]) < .2 * size].sum(), t[:, :, 2].max() - t[:, :, 2].min()
    return float(min(best[1], sides / deep)) if sides and deep else best[1]            # triangles that meet along part of an edge make the first too long


def _by_height(ref):
    """An opened file whose objects name no level: its floors put on levels by the height of their top. Slabs within 4 ft of
    each other are one floor with a step in it, and a pile cap or pad under 20 SF is no floor."""
    E = [e for e in ref["els"] if e.get("box") and e["q"].get("area") and (e["kind"] == "Room" or e["kind"] == "Floor or slab" and e["q"]["area"] >= 20)]
    if not E or any(e["level"] is not None for e in E):
        return ref
    z = lambda e: e["box"][0][2] if e["kind"] == "Room" else e["box"][1][2]
    levels, els = [], []
    for e in sorted(E, key=z):
        if not levels or z(e) - levels[-1]["elev"] > 4:
            levels.append({"id": len(levels), "name": f"Floor {len(levels) + 1}", "elev": z(e)})
        els.append({**e, "level": levels[-1]["id"]})
    return {**ref, "levels": levels, "els": els}


def ref_storeys(ref, pos=None):
    """The same for an opened model. pos: its triangles, for the outside edge of its floors."""
    ref = _by_height(ref)
    def slab(e):
        (x0, y0, _), (x1, y1, _) = e["box"]
        return [(x0 + x1) / 2, (y0 + y1) / 2], lambda p: x0 <= p[0] <= x1 and y0 <= p[1] <= y1
    big = {}
    for e in ref["els"]:
        if pos is not None and e["kind"] == "Floor or slab" and e["q"].get("area") and e["tn"]:
            big[e["level"]] = max(big.get(e["level"], 0), e["q"]["area"])
    edge = lambda e: _outline(np.asarray(pos[e["t0"]:e["t0"] + e["tn"]], float)) if pos is not None and e["q"]["area"] > .3 * big.get(e["level"], 0) else 0
    floors = [(e["level"], e["q"]["area"], edge(e) if e.get("tn") else 0, *slab(e)) for e in ref["els"] if e["kind"] == "Floor or slab" and e["q"].get("area") and e.get("box")]
    rooms = [e for e in ref["els"] if e["kind"] == "Room" and e["q"].get("area") and e.get("box")]
    seen = set()                                    # the same room twice: a file linked in brings its own
    for e in list(rooms):
        spot = (e["level"], *(round(v) for c in e["box"] for v in c[:2]))
        if spot in seen:
            rooms.remove(e)
        seen.add(spot)
    # A file can also hold area plans (Service, Circulation) drawn over the rooms. When the rooms of a level come to more than
    # its floor, the larger outlines that are filled by other rooms are left out.
    for lv in {e["level"] for e in rooms}:
        mine = sorted((e for e in rooms if e["level"] == lv), key=lambda e: -e["q"]["area"])
        if sum(e["q"]["area"] for e in mine) > 1.1 * max([f[1] for f in floors if f[0] == lv], default=1e9):
            for e in list(mine):
                holds = slab(e)[1]
                if sum(x["q"]["area"] for x in mine if x is not e and holds(slab(x)[0])) > .6 * e["q"]["area"]:
                    mine.remove(e)
                    rooms.remove(e)
        # A floor finish that came through as a plain block can be larger than the building: the slab that fits the rooms counts.
        net = sum(e["q"]["area"] for e in mine)
        if any(f[0] == lv and .9 * net < f[1] < 1.5 * net for f in floors):
            floors = [f for f in floors if f[0] != lv or f[1] < 1.5 * net]
    return _storeys(ref["levels"], floors, [(e["level"], e["name"] or "Room", e["q"]["area"], e["q"].get("perimeter") or 0) for e in rooms])


UPPER = ", above the ground"


def groups(ref, skip=()):
    """An opened model's objects by kind and type, with the total of every measure and how many objects it covers. skip: the
    positions of objects that are now part of the project's own model."""
    out, skip, over = {}, set(skip), bimopened.upper(ref)
    slabs = {}
    for n, e in enumerate(ref["els"]):
        if e["kind"] == "Floor or slab" and e["q"].get("area") and e.get("tn"):
            slabs.setdefault(e.get("level"), []).append((e["q"]["area"], e["tn"], n))

    def past(n, e):
        """SF of a plain block of floor finish that lies past the largest slab of its level: the cuts at its edge did not come through."""
        most = max([a for a, t, i in slabs.get(e.get("level"), ()) if i != n and t > 12], default=0)
        return e["q"]["area"] - most if e["kind"] == "Floor or slab" and e.get("tn") == 12 and e["q"].get("area", 0) > 1.05 * most > 500 else 0
    for n, e in enumerate(ref["els"]):
        if n in skip:
            continue
        up = n in over
        key = bimopened.key(e, up)
        g = out.setdefault(key, {"key": key, "kind": e["kind"], "type": e["type"] + (UPPER if up else ""), "count": 0, "mats": {}, "check": 0, "q": {}, "n": {}, **({"was": bimopened.key(e)} if up else {})})
        g["count"] += 1
        if e["kind"] == "Floor or slab" and isinstance(e.get("of"), int) and ref["els"][e["of"]]["kind"] == "Stair":
            hay = f"{ref['els'][e['of']]['type']} {ref['els'][e['of']].get('mat') or ''}".lower()
            g["stair"] = next(c for k, rx, c, _, _ in _RULES if k == "Stair" and re.search(rx, hay)) == "CONC-PLACE"
        if e["kind"] == "Door" and paired(e["type"], e["q"].get("width")):
            g["pair"] = True
        g["check"] += 1 if e.get("check") else 0
        if past(n, e):
            g["past"] = g.get("past", 0) + past(n, e)
        if e.get("mat"):
            g["mats"][e["mat"]] = g["mats"].get(e["mat"], 0) + 1
        for k in ("length", "area", "area_gross", "volume", "skin", "risers"):
            if e["q"].get(k):
                g["q"][k] = round(g["q"].get(k, 0) + e["q"][k], 3)
                g["n"][k] = g["n"].get(k, 0) + 1
    rows = sorted(out.values(), key=lambda g: (g["kind"], -g["count"], g["type"]))
    for g in rows:
        g["mats"] = [m for m, _ in sorted(g["mats"].items(), key=lambda x: -x[1])[:3]]
        hay = " ".join([g["type"], *g["mats"]]).lower()
        own = bimopened.suggest(g["kind"], hay, g["q"], "was" in g, g.pop("stair", None))
        g["suggest"] = own or None if own is not None else bimfix.suggest(g["kind"], g["type"]) if g["kind"] in bimfix.KINDS else next(([c, m, f] for k, rx, c, m, f in _RULES if k == g["kind"] and re.search(rx, hay) and (m == "count" or g["q"].get(m))), None)
        if g.pop("pair", False) and g["suggest"] and not g["suggest"][0].startswith("DOOR-OH"):
            g["suggest"][2] = 2
        if g.get("past") and (g["suggest"] or [""])[0].startswith("FLR-"):
            g["q"]["area"] = round(g["q"]["area"] - g["past"], 3)
        else:
            g.pop("past", None)
    return rows


def ref_lines(ref, picks, A=None, skip=()):
    """Takeoff lines from an opened model: picks is {group key: [assembly, measure, factor] or None to leave the group out}."""
    import engine
    A = A or engine.assemblies()
    agg = {}
    for g in groups(ref, skip):
        p = picks.get(g["key"], picks.get(g.get("was")))
        if not p or p[0] not in A:
            continue
        code, m, f = p
        q = (g["count"] if m == "count" else g["q"].get(m, 0)) * float(f)
        if q <= 0:
            continue
        r = agg.setdefault(code, {"qty": 0.0, "n": 0, "src": []})
        r["qty"] += q
        r["n"] += g["count"]
        r["src"].append(g["type"])
        r["past"] = r.get("past", 0) + (g.get("past", 0) if m == "area" else 0)
    return [{"id": f"BR-{ref['id']}-{c}", "code": c, "desc": A[c]["desc"], "unit": A[c]["unit"], "qty": round(r["qty"], 2), "source": ref["name"],
             "basis": f"Opened model {ref['name']}: {r['n']} objects ({'; '.join(r['src'][:3])}{' and more' if len(r['src']) > 3 else ''})" + (f"; {r['past']:,.0f} SF past the edge of the slab under it left out" if r.get("past") else ""), "starter": bool(A[c].get("starter"))} for c, r in agg.items()]
