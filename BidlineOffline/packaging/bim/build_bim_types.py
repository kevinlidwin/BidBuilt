"""Writes app/data/bim_types.json: the starter element types of the building modeler (app/bim.py).

Each type names its size, its layers (for walls, floors and roofs, outside to inside, thickness in inches) and its cost
lines. A cost line is [assembly code, measure, factor]: the assembly comes from app/data/assemblies.json and the measure is
one that bim.py takes off the element (see bim.MEASURES). Sizes and make-ups are BidLine's own starting points, meant to
be copied and edited in the modeler. Run: python packaging/bim/build_bim_types.py"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "..", "app", "data")
CY = 1 / 27
SQ = 1 / 100
T = []


def add(kind, tid, name, color, cost, **kw):
    T.append({"id": tid, "kind": kind, "name": name, "color": color, "cost": [list(c) for c in cost], **kw})


def layered(kind, tid, name, color, layers, cost, **kw):
    add(kind, tid, name, color, cost, layers=[{"name": n, "t": t} for n, t in layers], thick=round(sum(t for _, t in layers), 4), **kw)


A = "area"          # net face area, openings out
G = "area_gross"
V = "volume"
# ---------------------------------------------------------------- walls
GWB = ("PART-FURR", A, 1)
layered("wall", "W-WOOD6-FC", "Exterior wood 2x6, fiber-cement siding", "#C9B79C",
        [("Fiber-cement lap siding", .3125), ("Building wrap", 0), ("OSB sheathing", .4375), ("2x6 studs with batts", 5.5), ("Gypsum board", .5)],
        [("WD-WALL-2X6", A, 1), ("WD-SHEATH-WALL", A, 1), ("WRB", A, 1), ("FC-SIDING", A, 1), ("INS-BATT", A, 1), GWB, ("PNT-EXT", A, 1)], ext=True)
layered("wall", "W-WOOD6-VINYL", "Exterior wood 2x6, vinyl siding", "#D5CFC2",
        [("Vinyl siding", .5), ("Building wrap", 0), ("OSB sheathing", .4375), ("2x6 studs with batts", 5.5), ("Gypsum board", .5)],
        [("WD-WALL-2X6", A, 1), ("WD-SHEATH-WALL", A, 1), ("WRB", A, 1), ("VINYL-SIDING", A, 1), ("INS-BATT", A, 1), GWB], ext=True)
layered("wall", "W-BRICK-WOOD", "Brick veneer on 2x6 wood studs", "#A85C44",
        [("Brick veneer", 3.625), ("Air space", 1), ("Building wrap", 0), ("OSB sheathing", .4375), ("2x6 studs with batts", 5.5), ("Gypsum board", .5)],
        [("BRICK-VEN", A, 1), ("WRB", A, 1), ("WD-SHEATH-WALL", A, 1), ("WD-WALL-2X6", A, 1), ("INS-BATT", A, 1), GWB], ext=True)
layered("wall", "W-MTL-STUD", "Metal panel on 6 in steel studs", "#8C9BA5",
        [("Metal wall panel", 1.5), ("Mineral wool insulation", 2), ("Air and water barrier", 0), ("6 in steel studs", 6), ("Gypsum board", .625)],
        [("MTL-PANEL", A, 1), ("INS-MW-CI", A, 1), ("AIR-BARRIER", A, 1), ("CFMF-WALL", A, 1), GWB], ext=True)
layered("wall", "W-BRICK-CMU", "Brick veneer on 8 in block", "#9C5540",
        [("Brick veneer", 3.625), ("Air space", 1), ("Rigid insulation", 2), ("Air and water barrier", 0), ("8 in concrete block", 7.625)],
        [("BRICK-VEN", A, 1), ("INS-RIGID", A, 1), ("AIR-BARRIER", A, 1), ("CMU-8", A, 1)], ext=True)
layered("wall", "W-CMU8", "Concrete block, 8 in", "#A9AAA5", [("8 in concrete block", 7.625)], [("CMU-8", A, 1)], ext=True)
layered("wall", "W-CMU12", "Concrete block, 12 in", "#9C9D98", [("12 in concrete block", 11.625)], [("CMU-12", A, 1)], ext=True)
layered("wall", "W-CONC8", "Cast-in-place concrete, 8 in", "#B9BCBB", [("Concrete", 8)], [("CONC-WALL", V, CY)], ext=True)
layered("wall", "W-CONC10", "Foundation wall, 10 in concrete, dampproofed", "#ABAFAE", [("Dampproofing", 0), ("Concrete", 10)],
        [("CONC-WALL", V, CY), ("DAMPPROOF", A, 1)], ext=True)
layered("wall", "W-TILTUP", "Tilt-up concrete panel, 7-1/4 in", "#C3C4BE", [("Tilt-up panel", 7.25)], [("PC-TILTUP", A, 1)], ext=True)
layered("wall", "W-STOREFRONT", "Aluminum storefront", "#7FB2CF", [("Storefront framing and glass", 4.5)], [("SF-ALUM", A, 1)], ext=True, glass=True, grid={"w": .17, "v": 5, "h": 0})
layered("wall", "W-CURTAIN", "Glazed curtain wall", "#6EA6C8", [("Curtain wall framing and glass", 7.5)], [("CURTAIN-WALL", A, 1)], ext=True, glass=True, grid={"w": .21, "v": 5, "h": 6})
layered("wall", "W-WOOD4", "Interior wood 2x4 partition", "#E3DDD0",
        [("Gypsum board", .5), ("2x4 studs", 3.5), ("Gypsum board", .5)], [("WD-WALL-2X4", A, 1), ("PART-FURR", A, 2)])
layered("wall", "W-STUD4", "Interior metal stud partition, 3-5/8 in", "#DADCDD",
        [("Gypsum board", .625), ("3-5/8 in steel studs, insulated", 3.625), ("Gypsum board", .625)], [("PART-362-2S", A, 1)])
layered("wall", "W-STUD6", "Interior metal stud partition, 6 in", "#D0D3D5",
        [("Gypsum board", .625), ("6 in steel studs, insulated", 6), ("Gypsum board", .625)], [("PART-600-2S", A, 1)])
layered("wall", "W-SHAFT", "Shaft wall, 2 hour", "#C9C2D2", [("Shaft wall assembly", 4.5)], [("PART-SHAFT", A, 1)])
# ---------------------------------------------------------------- floors
layered("floor", "F-SOG6", "Concrete slab on grade, 6 in", "#BFC1BD", [("Concrete", 6)], [("CONC-SOG", A, 1), ("CONC-CURE", A, 1)])
layered("floor", "F-COMP", "Concrete on composite steel deck", "#B4B7B5", [("Concrete fill", 3.5), ("Composite deck", 2)],
        [("STL-DECK-COMP", A, 1), ("CONC-SLAB-DECK", A, 1)])
layered("floor", "F-WOOD", "Wood I-joist floor", "#C7A878", [("Subfloor", .71875), ("I-joists", 11.875)], [("WD-IJOIST", A, 1), ("WD-SUBFLOOR", A, 1)])
layered("floor", "F-HOLLOW", "Hollow-core plank, 2 in topping", "#B0B3B1", [("Topping", 2), ("Hollow-core plank", 8)],
        [("PC-HOLLOWCORE", A, 1), ("CONC-TOPPING", A, 1)])
layered("floor", "F-DECK", "Wood deck, composite boards", "#A98C6B", [("Deck boards and framing", 9)], [("WD-DECK", A, 1)])
# ---------------------------------------------------------------- roofs (area is on the slope; plan is the level footprint)
layered("roof", "R-SHINGLE", "Asphalt shingles on wood trusses", "#5B5A5C",
        [("Shingles and underlayment", .375), ("Roof sheathing", .625), ("Truss top chord", 3.5)],
        [("WD-TRUSS", "plan", 1), ("WD-SHEATH-ROOF", A, 1), ("ROOF-UNDERLAY", A, SQ), ("ROOF-SHINGLE", A, SQ), ("INS-BLOWN", "plan", 1), ("GUTTER", "eave", 1), ("FLASH-SM", "rake", 1), ("FLASH-SM", "valley", 1), ("FLASH-SM", "step", 1),
         ("WD-WALL-2X6", "dormer_wall", 1), ("WD-SHEATH-WALL", "dormer_wall", 1), ("WRB", "dormer_wall", 1), ("FC-SIDING", "dormer_wall", 1)],
        shape="gable", pitch=6)
add("roof", "R-SHINGLE-G", "Asphalt shingles on wood trusses, no insulation, for a garage", "#5B5A5C", [c for c in T[-1]["cost"] if c[0] != "INS-BLOWN"],
    **{k: v for k, v in T[-1].items() if k in ("layers", "thick", "shape", "pitch")})
layered("roof", "R-METAL", "Standing seam metal on wood trusses", "#4F6B78",
        [("Standing seam panels", 1), ("Roof sheathing", .625), ("Truss top chord", 3.5)],
        [("WD-TRUSS", "plan", 1), ("WD-SHEATH-ROOF", A, 1), ("ROOF-METAL", A, 1), ("INS-BLOWN", "plan", 1), ("GUTTER", "eave", 1), ("FLASH-SM", "rake", 1), ("FLASH-SM", "valley", 1), ("FLASH-SM", "step", 1),
         ("WD-WALL-2X6", "dormer_wall", 1), ("WD-SHEATH-WALL", "dormer_wall", 1), ("WRB", "dormer_wall", 1), ("FC-SIDING", "dormer_wall", 1)],
        shape="gable", pitch=6)
layered("roof", "R-PORCH", "Porch roof, shingles on rafters, panel ceiling", "#5B5A5C",
        [("Shingles and underlayment", .375), ("Roof sheathing", .625), ("Rafters", 5.5)],
        [("WD-RAFTER", "plan", 1), ("WD-SHEATH-ROOF", A, 1), ("ROOF-UNDERLAY", A, .01), ("ROOF-SHINGLE", A, .01), ("SOFFIT", "plan", 1),
         ("GUTTER", "eave", 1), ("FLASH-SM", "rake", 1), ("FLASH-SM", "valley", 1), ("FLASH-SM", "step", 1)], shape="slope", pitch=3)
layered("roof", "R-TPO", "TPO membrane on steel deck", "#D9DCDE",
        [("TPO and cover board", .6), ("Polyiso insulation", 4), ("Steel deck", 1.5)],
        [("STL-DECK", A, 1), ("ROOF-INS", A, 1), ("ROOF-COVER", A, 1), ("ROOF-TPO", A, 1), ("COPING", "perimeter", 1)], shape="flat", pitch=0)
layered("roof", "R-EPDM", "EPDM membrane on wood framing", "#3E4144",
        [("EPDM and cover board", .56), ("Polyiso insulation", 4), ("Sheathing and I-joists", 12.5)],
        [("WD-IJOIST", A, 1), ("WD-SHEATH-ROOF", A, 1), ("ROOF-INS", A, 1), ("ROOF-COVER", A, 1), ("ROOF-EPDM", A, 1), ("COPING", "perimeter", 1)], shape="flat", pitch=0)
layered("roof", "R-CANOPY", "Canopy roof, metal, open below, for a drive-through or a walk; its columns are drawn apart", "#8A959C",
        [("Metal panel", 1.25), ("Framing", 8)], [("PEMB-CANOPY", "plan", 1)], shape="flat", pitch=0)
# ---------------------------------------------------------------- doors and windows (w, h in feet)
add("door", "D-HM-3070", "Hollow metal door, 3'-0\" x 7'-0\"", "#7D8790", [("DOOR-HM", "count", 1), ("PNT-DOOR", "count", 1)], w=3, h=7, leaf=1)
add("door", "D-HM-6070", "Hollow metal pair, 6'-0\" x 7'-0\"", "#7D8790", [("DOOR-HM", "count", 2), ("PNT-DOOR", "count", 2)], w=6, h=7, leaf=2)
add("door", "D-WD-3070", "Wood door in metal frame, 3'-0\" x 7'-0\"", "#A97C50", [("DOOR-WD", "count", 1)], w=3, h=7, leaf=1)
add("door", "D-WD-2868", "Wood door, 2'-8\" x 6'-8\"", "#A97C50", [("DOOR-WD", "count", 1), ("WD-CASING", "trim2", 1)], w=2.6667, h=6.6667, leaf=1)
add("door", "D-AL-3070", "Aluminum entrance door, 3'-0\" x 7'-0\"", "#6EA6C8", [("DOOR-ALUM", "count", 1)], w=3, h=7, leaf=1, glass=True)
add("door", "D-OH-1010", "Overhead sectional door, 10' x 10'", "#9AA3AA", [("DOOR-OH-SECT", "count", 1)], w=10, h=10, leaf=0)
for s in (12, 14):
    add("door", f"D-OH-{s}{s}", f"Overhead sectional door, {s}' x {s}'", "#9AA3AA", [("DOOR-OH-SECT", A, .01)], w=s, h=s, leaf=0)       # by its area against the 10 x 10 door
add("door", "D-OPEN-3070", "Opening in a wall, no door, 3'-0\" x 7'-0\"", "#B0B5B9", [], w=3, h=7, leaf=0, open=True)
add("door", "D-LIFT", "Elevator door, 3'-6\" x 7'-0\", in the elevator's price", "#9AA3AA", [], w=3.5, h=7, leaf=0)
add("window", "N-VINYL-3050", "Vinyl window, 3'-0\" x 5'-0\"", "#8FC1DD", [("WIN-VINYL", A, 1 / 15)], w=3, h=5, sill=2.6667, glass=True)
add("window", "N-VINYL-4040", "Vinyl window, 4'-0\" x 4'-0\"", "#8FC1DD", [("WIN-VINYL", A, 1 / 15)], w=4, h=4, sill=3, glass=True)
add("window", "N-ALUM-5050", "Aluminum window, 5'-0\" x 5'-0\"", "#7FB2CF", [("WIN-ALUM", A, 1), ("SEAL-EXT", "trim", 1)], w=5, h=5, sill=3, glass=True)
add("window", "N-SF-8070", "Storefront window, 8'-0\" x 7'-0\"", "#7FB2CF", [("SF-ALUM", A, 1), ("SEAL-EXT", "trim", 1)], w=8, h=7, sill=.5, glass=True)
# ---------------------------------------------------------------- structure (w, d in inches; plf = pounds per foot)
add("column", "C-W10X33", "Steel column W10x33", "#8A5A44", [("STL-STRUCT", "length", 33 / 2000), ("GROUT-PLATE", "count", 1), ("ANCHOR-BOLT", "count", 4)], w=8, d=9.75, plf=33)
add("column", "C-W12X65", "Steel column W12x65", "#8A5A44", [("STL-STRUCT", "length", 65 / 2000), ("GROUT-PLATE", "count", 1), ("ANCHOR-BOLT", "count", 4)], w=12, d=12.125, plf=65)
add("column", "C-CONC16", "Concrete column, 16 x 16 in", "#B5B8B6", [("CONC-COL", V, CY)], w=16, d=16)
add("column", "C-CONC20R", "Round concrete column, 20 in", "#B5B8B6", [("CONC-COL", V, CY)], w=20, d=20, round=True)
add("column", "C-WOOD66", "Wood post, 6 x 6 in", "#A98C6B", [("WD-POST", "count", 1)], w=5.5, d=5.5)
add("beam", "B-W12X26", "Steel beam W12x26", "#8A5A44", [("STL-STRUCT", "length", 26 / 2000)], w=6.5, d=12.25, plf=26)
add("beam", "B-W18X35", "Steel beam W18x35", "#8A5A44", [("STL-STRUCT", "length", 35 / 2000)], w=6, d=17.75, plf=35)
add("beam", "B-LVL", "LVL beam, 3-1/2 x 11-7/8 in", "#C09A62", [("WD-LVL", "length", 1)], w=3.5, d=11.875)
add("beam", "B-GLULAM", "Glulam beam, 5-1/8 x 18 in", "#C09A62", [("WD-GLULAM", "length", 1)], w=5.125, d=18)
add("beam", "B-CONC", "Concrete grade beam, 12 x 24 in", "#B5B8B6", [("CONC-GRBEAM", V, CY)], w=12, d=24)
add("footing", "G-STRIP24", "Strip footing, 24 x 12 in", "#A6A9A7", [("CONC-FTG", V, CY), ("EXC-STRUC", "dig", CY)], w=24, d=12, strip=True)
add("footing", "G-STRIP36", "Strip footing, 36 x 12 in", "#A6A9A7", [("CONC-FTG", V, CY), ("EXC-STRUC", "dig", CY)], w=36, d=12, strip=True)
add("footing", "G-PAD4", "Pad footing, 4 x 4 ft x 18 in", "#A6A9A7", [("CONC-FTG", V, CY), ("EXC-STRUC", "dig", CY)], w=48, d=18, strip=False)
add("footing", "G-PAD6", "Pad footing, 6 x 6 ft x 24 in", "#A6A9A7", [("CONC-FTG", V, CY), ("EXC-STRUC", "dig", CY)], w=72, d=24, strip=False)
add("footing", "G-PIER12", "Round concrete pier under a post, 12 in x 3 ft 6 in deep", "#A6A9A7", [("CONC-FTG", V, CY), ("EXC-STRUC", "dig", CY)], w=12, d=42, strip=False, round=True)
# risers and treads in inches: 7 1/2 is within the usual house limit of 7 3/4, 7 the usual one elsewhere
WL = [("WD-IJOIST", "landing", 1), ("WD-SUBFLOOR", "landing", 1)]
SL = [("STL-DECK-COMP", "landing", 1), ("CONC-SLAB-DECK", "landing", 1)]
add("stair", "S-WOOD", "Wood stair", "#B48E5E", [("WD-STAIR", "risers", 1)] + WL, w=3.5, build="closed", rmax=7.5, tread=11)
add("stair", "S-WOOD-OPEN", "Wood stair, open risers", "#B48E5E", [("WD-STAIR", "risers", 1)] + WL, w=3.5, build="open", rmax=7.5, tread=11)
add("stair", "S-STEEL", "Steel pan stair with guardrails", "#7C868E", [("STL-STAIR", "risers", 1), ("CONC-STAIR", "risers", 1), ("STL-GUARD", "guard", 1)] + SL, w=4, build="pan", rmax=7, tread=11)
add("stair", "S-MONO", "Steel stair on a middle stringer", "#6C757B", [("STL-STAIR", "risers", 1), ("STL-GUARD", "guard", 1)] + SL, w=4, build="mono", rmax=7, tread=11)
add("stair", "S-PRECAST", "Precast concrete stair with guardrails", "#B4B7B5", [("PC-STAIR", "flights", 1), ("PC-HOLLOWCORE", "landing", 1), ("STL-GUARD", "guard", 1)], w=4, build="solid", rmax=7, tread=11, waist=6)
add("stair", "S-SPIRAL", "Steel spiral stair", "#6C757B", [("STL-STAIR", "risers", 1), ("STL-GUARD", "guard", 1)], w=2.5, build="open", shape="spiral", rmax=7, tread=11)
# a metal building: the shell's price per SF of floor sits on its roof and holds the frames, girts, purlins, panels and trim (app/bimmetal.py)
layered("wall", "W-SHELL", "Metal building wall, panel on girts, insulated", "#8FA3AD", [("Ribbed metal panel", 1.25), ("Girts with insulation between", 8)], [("PEMB-INSUL", A, 1)], ext=True, shell="wall")
layered("roof", "R-SHELL", "Metal building roof, panel on purlins, insulated, with the price of the whole shell", "#5F7480", [("Ribbed metal panel", 1.25), ("Purlins with insulation between", 8)],
        [("PEMB", "plan", 1), ("PEMB-INSUL", A, 1)], shape="gable", pitch=1, shell="roof")
add("column", "C-SHELL", "Metal building column", "#8A5A44", [], w=8, d=18, plf=40, shell="column")
add("beam", "B-SHELL", "Metal building rafter", "#8A5A44", [], w=8, d=20, plf=40, shell="rafter")
add("footing", "G-SHELL", "Pier and footing under a metal building column", "#A6A9A7", [("PEMB-FDN", "count", 1)], w=30, d=36, strip=False)
# ---------------------------------------------------------------- railings (h and post spacing in feet, the rest in inches)
add("railing", "H-PICKET", "Steel guardrail with pickets, 42 in", "#4B545A", [("STL-GUARD", "length", 1)], h=3.5, fill="balusters", gap=4.5, bal_w=.625, rail_w=1.5, rail_d=1.5, post_w=1.5, post_s=5)
add("railing", "H-PIPE", "Pipe guardrail, 42 in", "#8E979D", [("RAIL-PIPE", "length", 1)], h=3.5, fill="rails", rails=1, rail_w=1.66, rail_d=1.66, post_w=1.66, post_s=6, round=True)
add("railing", "H-HAND", "Pipe handrail on a wall, 34 in", "#8E979D", [("RAIL-PIPE", "length", 1)], h=2.8333, fill="none", rail_w=1.5, rail_d=1.5, post_s=0, post_w=1.5, round=True)
add("railing", "H-WOOD", "Wood railing with balusters, 36 in", "#A9794A", [("WD-RAIL", "length", 1)], h=3, fill="balusters", gap=4.5, bal_w=1.25, rail_w=2.5, rail_d=2, post_w=3.5, post_s=6, caps=True)
add("railing", "H-WOOD42", "Wood railing with balusters, 42 in", "#A9794A", [("WD-RAIL", "length", 1)], h=3.5, fill="balusters", gap=4.5, bal_w=1.25, rail_w=2.5, rail_d=2, post_w=3.5, post_s=6, caps=True)
add("railing", "H-GLASS", "Glass panel guardrail, 42 in", "#7F8A91", [("GLZ-RAIL", "length", 1)], h=3.5, fill="glass", rail_w=2, rail_d=1, post_w=2, post_s=5)
add("railing", "H-CABLE", "Cable guardrail, 42 in", "#7F8A91", [("STL-CABLE", "length", 1)], h=3.5, fill="rails", rails=11, rail_w=2, rail_d=1, post_w=2, post_s=4)
# ---------------------------------------------------------------- building services (w, d in inches; dia in inches)
# Runs join by their "sys". A type with sizes lists them: each has its own name, size and price line, and a sprinkler pipe also says how
# many inches of the feed table (bimmep.FEEDS) it stands for. The price of a pipe already holds its usual fittings and hangers.
IN = {"1/2 in": .625, "3/4 in": .875, "1 in": 1.125, "1-1/2 in": 1.625, "2 in": 2.125, "3 in": 3.125, "4 in": 4.125}      # copper, outside
IPS = {"1 in": 1.315, "1-1/2 in": 1.9, "2 in": 2.375, "2-1/2 in": 2.875, "3 in": 3.5, "4 in": 4.5, "6 in": 6.625, "8 in": 8.625, "10 in": 10.75, "12 in": 12.75}


def sized(tid, name, color, sysn, rows, size, more=(), dias=IPS, kind="pipe", **kw):
    """rows: [(size, assembly)] or [(size, assembly, diameter)]; more: price lines every size carries."""
    S = [{"n": r[0], "dia": r[2] if len(r) > 2 else dias[r[0]], "cost": [[r[1], "length", 1], *[list(m) for m in more]]} for r in rows]
    if sysn == "Fire protection":
        for x, r in zip(S, rows):
            x["feeds"] = {"1 in": 1, "1-1/2 in": 1.5, "2 in": 2, "2-1/2 in": 2.5, "3 in": 3, "4 in": 4, "6 in": 6, "8 in": 8}[r[0]]
    s = next(x for x in S if x["n"] == size)
    add(kind, tid, name, color, s["cost"], dia=s["dia"], sys=sysn, sizes=S, size=size, **kw)


BOX = [("HV-DUCT", "lb", 1), ("HV-DUCT-INS", "surface", 1)]
add("duct", "M-DUCT-2414", "Supply duct, 24 x 14 in, insulated", "#4C9BD6", BOX, w=24, d=14, sys="Supply air")
add("duct", "M-DUCT-1210", "Supply duct, 12 x 10 in, insulated", "#4C9BD6", BOX, w=12, d=10, sys="Supply air")
SPIRAL = [("6 in", "HV-SPIRAL6", 6), ("10 in", "HV-SPIRAL10", 10), ("14 in", "HV-SPIRAL14", 14), ("20 in", "HV-SPIRAL20", 20), ("30 in", "HV-SPIRAL30", 30)]
sized("M-SPIRAL-SA", "Supply duct, spiral round", "#4C9BD6", "Supply air", SPIRAL, "14 in", [("HV-SPIRALFTG", "fittings", 1), ("HV-DUCT-INS", "surface", 1)], kind="duct")
sized("M-FLEX", "Flexible supply duct, insulated", "#7FB9E6", "Supply air", [("6 in", "HV-FLEX6", 6), ("8 in", "HV-FLEX8", 8), ("12 in", "HV-FLEX12", 12)], "8 in", kind="duct", flex=True)
add("duct", "M-DUCT-RA", "Return duct, 24 x 16 in", "#E08A3C", [("HV-DUCT", "lb", 1)], w=24, d=16, sys="Return air")
add("duct", "M-DUCT-EA", "Exhaust duct, 12 x 12 in", "#8FA35A", [("HV-DUCT", "lb", 1)], w=12, d=12, sys="Exhaust air")
add("duct", "M-DUCT-OA", "Outside air duct, 18 x 14 in, insulated", "#59B28C", BOX, w=18, d=14, sys="Outside air")
add("pipe", "P-CW", "Domestic water pipe, 1 in, insulated", "#2E7DD1", [("PL-DW", "length", 1), ("PL-INSUL", "length", 1)], dia=1.125, sys="Domestic water")
CU = [("1/2 in", "PL-CU12"), ("3/4 in", "PL-CU34"), ("1 in", "PL-CU1"), ("1-1/2 in", "PL-CU112"), ("2 in", "PL-CU2"), ("3 in", "PL-CU3"), ("4 in", "PL-CU4")]
WRAP = [("PL-INSUL", "length", 1)]
sized("P-CU-CW", "Cold water, copper, insulated", "#2E7DD1", "Cold water", CU, "3/4 in", WRAP, IN)
sized("P-CU-HW", "Hot water, copper, insulated", "#D1483A", "Hot water", CU, "3/4 in", WRAP, IN)
sized("P-PEX-CW", "Cold water, PEX, 1/2 to 1 in", "#5B9BE0", "Cold water", [("3/4 in", "PL-PEX", .875)], "3/4 in")
sized("P-PEX-HW", "Hot water, PEX, 1/2 to 1 in", "#E07366", "Hot water", [("3/4 in", "PL-PEX", .875)], "3/4 in")
add("pipe", "P-SAN", "Sanitary pipe, 4 in", "#4F8A4B", [("PL-SAN", "length", 1)], dia=4.5, sys="Sanitary")
sized("P-SAN-PVC", "Sanitary waste, PVC", "#4F8A4B", "Sanitary", [("2 in", "PL-PVC2"), ("3 in", "PL-PVC3"), ("4 in", "PL-PVC4"), ("6 in", "PL-PVC6")], "4 in")
sized("P-SAN-CI", "Sanitary waste, cast iron", "#3E5F3B", "Sanitary", [("2 in", "PL-CI2"), ("3 in", "PL-CI3"), ("4 in", "PL-CI4"), ("6 in", "PL-CI6")], "4 in")
sized("P-VENT-PVC", "Plumbing vent, PVC", "#93B78F", "Vent", [("2 in", "PL-PVC2"), ("3 in", "PL-PVC3"), ("4 in", "PL-PVC4")], "2 in")
add("pipe", "P-STORM", "Storm drain pipe, 6 in", "#3C6F63", [("PL-STORM", "length", 1)], dia=6.625, sys="Storm")
sized("P-GAS", "Natural gas pipe, black steel", "#D9B32E", "Gas", [("1 in", "PL-GAS"), ("2 in", "PL-GAS2")], "1 in")
sized("P-FUEL", "Fuel pipe, double wall, its trench apart", "#A8552E", "Fuel", [("2 in", "FUEL-PIPE")], "2 in")
add("pipe", "P-HYD", "Hydronic pipe, 2 in, insulated", "#B85FC0", [("HV-PIPE", "length", 1)], dia=2.375, sys="Hydronic")
HYD = [("1 in", "HV-CU1", 1.125), ("2 in", "HV-STL2"), ("4 in", "HV-STL4"), ("6 in", "HV-STL6"), ("8 in", "HV-STL8"), ("10 in", "HV-STL10"), ("12 in", "HV-STL12")]
HYD_INS = {"4 in": "HV-PIPEINS4", "6 in": "HV-PIPEINS8", "8 in": "HV-PIPEINS8", "10 in": "HV-PIPEINS12", "12 in": "HV-PIPEINS12"}      # up to 2 in: HV-PIPEINS
for tid, name, color, sysn in (("P-HWS", "Heating or chilled water supply", "#B85FC0", "Hydronic supply"), ("P-HWR", "Heating or chilled water return", "#8D6AC7", "Hydronic return")):
    sized(tid, name, color, sysn, HYD, "2 in", [("HV-PIPEINS", "length", 1)])
    for z in T[-1]["sizes"]:
        z["cost"][1][0] = HYD_INS.get(z["n"], "HV-PIPEINS")
add("pipe", "P-REFRIG", "Refrigerant lines, insulated", "#5FA8A0", [("HV-REFRIG", "length", 1)], dia=1.5, sys="Refrigerant")
add("pipe", "P-COND", "Condensate drain", "#7D93A6", [("HV-COND", "length", 1)], dia=1.05, sys="Condensate")
SP = [("1 in", "FP-SCH40-1"), ("1-1/2 in", "FP-SCH40-15"), ("2 in", "FP-SCH10-2"), ("2-1/2 in", "FP-SCH10-25"), ("3 in", "FP-SCH10-3"), ("4 in", "FP-MAIN"), ("6 in", "FP-SCH10-6"), ("8 in", "FP-SCH10-8")]
sized("P-SPR", "Sprinkler pipe, steel", "#D0342C", "Fire protection", SP, "1 in")
sized("P-SPR-CPVC", "Sprinkler pipe, CPVC, light hazard", "#E0752F", "Fire protection", [("1 in", "FP-CPVC1")], "1 in")
add("pipe", "P-FIRE", "Sprinkler main, 4 in", "#D0342C", [("FP-MAIN", "length", 1)], dia=4.5, sys="Fire protection")
sized("P-STANDPIPE", "Standpipe, 6 in", "#A3211B", "Standpipe", [("6 in", "FP-STANDPIPE")], "6 in")
add("pipe", "E-EMT", "Conduit with wire, 3/4 in EMT", "#8E8E93", [("EL-EMT", "length", 1)], dia=.922, sys="Power")
sized("E-EMT-E", "Conduit, EMT, empty", "#A5A5AA", "Power", [("1/2 in", "EL-EMT12", .706), ("1 in", "EL-EMT1", 1.163), ("2 in", "EL-EMT2", 2.197), ("4 in", "EL-EMT4", 4.5)], "1 in")
sized("E-FEED", "Feeder, conduit and wire", "#6E6E78", "Power", [("100 A", "EL-FEEDER", 1.74), ("200 A", "EL-FEED200", 2.375), ("400 A", "EL-FEED400", 4)], "100 A")
add("duct", "E-TRAY", "Cable tray, 12 in", "#B9A24A", [("EL-TRAY", "length", 1)], w=12, d=4, sys="Power", tray=True)
add("duct", "E-TRAY-L", "Cable tray, ladder", "#B9A24A", [("EL-TRAY24", "length", 1), ("EL-TRAYFTG", "fittings", 1)], w=24, d=4, sys="Power", tray=True, size="24 in",
    sizes=[{"n": f"{w} in", "w": w, "d": 4, "cost": [[c, "length", 1], ["EL-TRAYFTG", "fittings", 1]]} for w, c in ((6, "EL-TRAY6"), (24, "EL-TRAY24"), (36, "EL-TRAY36"))])
HEAD = {"kind": "pipe", "sys": "Fire protection", "reach": 8, "dia": 1}
# ---------------------------------------------------------------- placed items (w, d, h and z above the level, in feet)
for tid, name, col, code, w, d, h, z, sysn in [
    ("I-WC", "Water closet", "#F4F6F7", "PL-WC", 1.5, 2.4, 2.4, 0, "Plumbing"), ("I-LAV", "Lavatory", "#F4F6F7", "PL-LAV", 1.75, 1.5, .6, 2.25, "Plumbing"),
    ("I-SINK", "Sink", "#E8ECEE", "PL-SINK", 2, 1.75, .7, 2.3, "Plumbing"), ("I-SHOWER", "Shower", "#EAF1F4", "PL-SHOWER", 3, 3, 6.8, 0, "Plumbing"),
    ("I-WH", "Water heater", "#C9CED2", "PL-WH", 2, 2, 5, 0, "Plumbing"), ("I-FD", "Floor drain", "#6F787E", "PL-FD", .6, .6, .1, 0, "Plumbing"),
    ("I-RTU", "Rooftop unit, 5 ton", "#AEB7BD", "HV-RTU", 7, 4.5, 3.8, 0, "HVAC"), ("I-DIFF", "Supply diffuser", "#4C9BD6", "HV-DIFF", 2, 2, .3, 8.7, "HVAC"),
    ("I-GRILLE", "Return grille", "#E08A3C", "HV-GRILLE", 2, 2, .3, 8.7, "HVAC"), ("I-EXH", "Exhaust grille", "#8FA35A", "HV-GRILLE", 1, 1, .3, 8.7, "HVAC"), ("I-TROFFER", "LED troffer, 2 x 4", "#FFF1B8", "LT-TROFFER", 2, 4, .3, 8.7, "Electrical"),
    ("I-HIGHBAY", "LED high-bay light", "#FFF1B8", "LT-HIGHBAY", 1.4, 1.4, .8, 12, "Electrical"), ("I-UH", "Gas unit heater, about 100 MBH, hung and vented", "#AEB7BD", "HV-UH-GAS", 2.5, 2, 2.2, 10, "HVAC"),
    ("I-DOWN", "LED downlight", "#FFF1B8", "LT-DOWN", .5, .5, .4, 8.6, "Electrical"), ("I-RECEP", "Receptacle", "#D0A92B", "EL-RECEP", .3, .2, .4, 1.3, "Electrical"),
    ("I-SWITCH", "Switch", "#D0A92B", "EL-SWITCH", .3, .2, .4, 3.8, "Electrical"), ("I-PANEL", "Panelboard, 225 A", "#7F868B", "EL-PANEL", 1.75, .5, 4, 2, "Electrical"),
    ("I-HEAD", "Sprinkler head", "#D0342C", "FP-HEAD", .3, .3, .3, 8.7, "Fire protection"), ("I-FADEV", "Fire alarm device", "#C5392F", "FA-DEV", .4, .3, .5, 6.7, "Fire alarm"),
        ("I-ELEV", "Hydraulic elevator, 2 stops", "#9AA3AA", "ELEV-HYD", 7, 6, 8, 0, "Conveying")]:
    more = {"I-DIFF": {"feed": {"kind": "duct", "sys": "Supply air", "reach": 12, "dia": 8}}, "I-HEAD": {"head": True, "cover": 225, "space": 15, "feed": HEAD}}.get(tid, {})
    add("item", tid, name, col, [(code, "count", 1)], w=w, d=d, h=h, z=z, sys=sysn, **more)
# skylights and roof hatches: each opens the roof it stands on (bimroof.cuts) and is priced by count at an existing starter price
for tid, name, col, code, w, d, h in [("I-SKYLIGHT", "Skylight, 4 x 4 ft", "#BFD9EA", "SKYLIGHT", 4, 4, .8), ("I-SKYLIGHT-2", "Skylight, 2 x 4 ft", "#BFD9EA", "SKYLIGHT", 2, 4, .8), ("I-HATCH", "Roof hatch, 3 x 2.5 ft", "#9AA3AA", "ROOF-HATCH", 3, 2.5, 1)]:
    add("item", tid, name, col, [(code, "count", 1)], w=w, d=d, h=h, z=0, sys="Roof openings", roofcut=True)
# a restroom: what stands round its toilets (static/modeler/restroom.js puts a whole one in)
add("item", "I-TOILACC", "Restroom accessories, one set: grab bars, mirror, paper and soap holders", "#B9C0C4", [("SP-TA", "count", 1)], w=3, d=.25, h=.2, z=2.75, sys="Restroom", back=True)
add("item", "I-URINAL", "Urinal with flush valve", "#F4F6F7", [("PL-URINAL", "count", 1)], w=1.4, d=1.2, h=2.2, z=1.4, sys="Plumbing", back=True)
add("item", "I-WCSTALL", "Toilet compartment, steel, 3 x 5 ft", "#A9B7BE", [("TOILET-PART", "count", 1)], w=3, d=5, h=5.8, z=0, sys="Restroom", back=True)
add("item", "I-WCSTALL-ACC", "Toilet compartment, steel, accessible, 5 x 5 ft", "#A9B7BE", [("TOILET-PART", "count", 1)], w=5, d=5, h=5.8, z=0, sys="Restroom", back=True)
add("item", "I-PTAC", "Through-the-wall heating and cooling unit", "#D9DDD8", [("HV-PTAC", "count", 1)], w=3.5, d=1.2, h=1.35, z=.35, sys="HVAC", back=True)
add("item", "I-ROOFDRAIN", "Roof drain with overflow", "#6E777C", [("PL-RD", "count", 1)], w=1.3, d=1.3, h=.3, z=.55, sys="Plumbing", onroof=True)
# what keeps rain off an entrance: priced by its square feet, as wide as it is drawn
for tid, name, col, code, w, d, h, z in [("I-CANOPY", "Metal canopy over an entrance, 4 ft deep", "#5F6B73", "CANOPY", 8, 4, .7, 8.5), ("I-AWNING", "Fabric awning, 3 ft deep", "#7C8FA3", "SP-AWNING", 8, 3, 2, 7.5)]:
    add("item", tid, name, col, [(code, "width", d)], w=w, d=d, h=h, z=z, sys="Entrances", back=True, long=True)
# sprinkler heads: the floor one covers at most (SF) and how far apart they stand at most (ft), light hazard, to be checked against the listing
for tid, name, code, z, cover, space in [
        ("I-HEAD-P", "Sprinkler head, pendent, quick response", "FP-PEND-QR", 8.7, 225, 15), ("I-HEAD-C", "Sprinkler head, concealed", "FP-CONCEAL", 8.8, 225, 15), ("I-HEAD-U", "Sprinkler head, upright", "FP-UPRIGHT", 9.3, 225, 15),
        ("I-HEAD-S", "Sprinkler head, sidewall", "FP-SIDEWALL", 8.3, 196, 14), ("I-HEAD-X", "Sprinkler head, extended coverage", "FP-EXTCOV", 8.7, 400, 20), ("I-HEAD-R", "Sprinkler head, residential", "FP-RESHEAD", 8.7, 144, 12),
        ("I-HEAD-D", "Sprinkler head, dry pendent", "FP-DRYPEND", 8.7, 225, 15)]:
    add("item", tid, name, "#D0342C", [(code, "count", 1)], w=.3, d=.3, h=.3, z=z, sys="Fire protection", head=True, cover=cover, space=space, feed=HEAD)
add("item", "I-CASE", "Base cabinets with solid surface top", "#B98F62", [("CW-PLAM", "width", 1), ("CW-CTOP", "width", 1)], w=6, d=2.1, h=3, z=0, sys="Casework")

# ---------------------------------------------------------------- ceilings: height above the floor (z), and the tile lines on the plan
GRID = ("Tile on a suspended grid", 1.5)
layered("ceiling", "L-ACT22", "Acoustical tile ceiling, 2 x 2 ft", "#E9EAE4", [GRID], [("CLG-ACT", A, 1)], z=9, tile=[2, 2])
layered("ceiling", "L-ACT24", "Acoustical tile ceiling, 2 x 4 ft", "#E6E7E1", [GRID], [("CLG-ACT", A, 1)], z=9, tile=[2, 4])
layered("ceiling", "L-ACT-HI", "Acoustical tile ceiling, premium tile", "#EFEFEA", [GRID], [("CLG-ACT-HI", A, 1)], z=9, tile=[2, 2])
layered("ceiling", "L-VINYL", "Washable vinyl-faced tile ceiling", "#EDEEF0", [GRID], [("CLG-VINYL", A, 1)], z=9, tile=[2, 4])
layered("ceiling", "L-GWB", "Gypsum board ceiling on furring, painted", "#F1EEE8", [("Gypsum board", .625), ("Furring channels", .875)], [("CLG-GWB", A, 1), ("PNT-CLG", A, 1)], z=9)
layered("ceiling", "L-WOOD", "Wood panel ceiling", "#B98F62", [("Wood panels on a grid", 2)], [("CLG-WOOD", A, 1)], z=9)
layered("ceiling", "L-METAL", "Metal pan ceiling", "#C6CDD2", [("Metal pans on a grid", 2)], [("CLG-METAL", A, 1)], z=9, tile=[2, 2])

# ---------------------------------------------------------------- a house: what a home builder uses, at the trade forms' own house prices
H = {"use": "house"}
BOARD = ("DRY-WOOD", A, 1)
FRAME6 = [("WD-WALL-2X6", A, 1), ("WD-SHEATH-WALL", A, 1), ("WRB", A, 1)]
IN6 = [("Building wrap", 0), ("OSB sheathing", .4375), ("2x6 studs with batts", 5.5), ("Gypsum board", .5)]
layered("wall", "W-H-FC", "House wall, 2x6, fiber-cement siding", "#C9B79C", [("Fiber-cement siding", .3125), *IN6],
        FRAME6 + [("FC-SIDING", A, 1), ("INS-BATT", A, 1), BOARD, ("PNT-EXT", A, 1)], ext=True, **H)
layered("wall", "W-H-VINYL", "House wall, 2x6, vinyl siding", "#D9D4C5", [("Vinyl siding", .5), *IN6], FRAME6 + [("VINYL-SIDING", A, 1), ("INS-BATT", A, 1), BOARD], ext=True, **H)
layered("wall", "W-H-BRICK", "House wall, 2x6, brick veneer", "#A85C44", [("Brick veneer", 3.625), ("Air space", 1), *IN6], [("BRICK-VEN", A, 1), *FRAME6, ("INS-BATT", A, 1), BOARD], ext=True, **H)
layered("wall", "W-H-GARAGE", "Garage wall, 2x6, fiber-cement siding, board inside", "#CDBFA8", [("Fiber-cement siding", .3125), ("Building wrap", 0), ("OSB sheathing", .4375), ("2x6 studs", 5.5), ("Gypsum board", .5)],
        FRAME6 + [("FC-SIDING", A, 1), BOARD, ("PNT-EXT", A, 1)], ext=True, **H)
layered("wall", "W-H-PART", "House partition, 2x4", "#E3DDD0", [("Gypsum board", .5), ("2x4 studs", 3.5), ("Gypsum board", .5)], [("WD-WALL-2X4", A, 1), ("DRY-WOOD", A, 2)], **H)
layered("wall", "W-H-PART6", "House partition, 2x6, for plumbing", "#DDD5C6", [("Gypsum board", .5), ("2x6 studs", 5.5), ("Gypsum board", .5)], [("WD-WALL-2X6", A, 1), ("DRY-WOOD", A, 2)], **H)
# between apartments: studs in two rows, or channel, keep sound out. A fire rating comes from a tested design the architect picks, so no name promises one
layered("wall", "W-A-PARTY", "Wall between apartments, two rows of 2x4 studs, insulated, one layer each side", "#CBBBD6",
        [("Gypsum board", .625), ("2x4 studs, insulated", 3.5), ("Air space", 1), ("2x4 studs, insulated", 3.5), ("Gypsum board", .625)], [("WD-WALL-2X4", A, 2), ("INS-SOUND", A, 2), ("DRY-WOOD", A, 2)])
layered("wall", "W-A-PARTY2", "Wall between apartments, two rows of 2x4 studs, insulated, two layers each side", "#BBA6CB",
        [("Gypsum board, two layers", 1.25), ("2x4 studs, insulated", 3.5), ("Air space", 1), ("2x4 studs, insulated", 3.5), ("Gypsum board, two layers", 1.25)],
        [("WD-WALL-2X4", A, 2), ("INS-SOUND", A, 2), ("DRY-WOOD", A, 2), ("DRY-2LAYER", A, 2)])
layered("wall", "W-A-CORR", "Corridor wall, 2x6 studs, insulated, resilient channel on one side", "#D5C8DD",
        [("Gypsum board", .625), ("2x6 studs, insulated", 5.5), ("Resilient channel", .5), ("Gypsum board", .625)], [("WD-WALL-2X6", A, 1), ("INS-SOUND", A, 1), ("DRY-RC", A, .5), ("DRY-WOOD", A, 2)])
layered("wall", "W-A-PARTY-M", "Wall between apartments, 6 in steel studs, insulated, two layers each side", "#C3B4CF",
        [("Gypsum board, two layers", 1.25), ("6 in steel studs, insulated", 6), ("Gypsum board, two layers", 1.25)], [("PART-600-2S", A, 1), ("DRY-2LAYER", A, 2)])
layered("floor", "F-A-WOOD", "Floor between apartments, wood I-joists, insulation, poured gypsum topping", "#C9AE86",
        [("Poured gypsum topping", .75), ("Subfloor", .71875), ("I-joists, insulated", 11.875)], [("WD-IJOIST", A, 1), ("WD-SUBFLOOR", A, 1), ("INS-SOUND", A, 1), ("DRY-RC", A, .75), ("FLR-GYPUL", A, 1)])
layered("floor", "F-H-SLAB", "House slab, 4 in, on vapor retarder and stone", "#BFC1BD", [("Concrete", 4)], [("CONC-SOG4", A, 1)], **H)
HEAD1 = ("WD-HEADER", "count", 1)
for tid, name, w, h, color, cost, more in [
        ("D-H-ENTRY", "House entry door, 3'-0\" x 6'-8\"", 3, 6.6667, "#8C4F3A", [("DOOR-RES-EXT", "count", 1), HEAD1, ("PNT-DOOR", "count", 1)], {"leaf": 1}),
        ("D-H-IN28", "House inside door, 2'-8\" x 6'-8\"", 2.6667, 6.6667, "#E9E4DA", None, {"leaf": 1}),
        ("D-H-IN24", "House inside door, 2'-4\" x 6'-8\"", 2.3333, 6.6667, "#E9E4DA", None, {"leaf": 1}),
        ("D-H-PAIR", "House inside pair of doors, 5'-0\" x 6'-8\"", 5, 6.6667, "#E9E4DA", [("DOOR-RES", "count", 2), HEAD1, ("WD-CASING", "trim2", 1), ("PNT-DOOR", "count", 2)], {"leaf": 2}),
        ("D-H-PATIO", "Sliding glass door, 6'-0\" x 6'-8\"", 6, 6.6667, "#6EA6C8", [("DOOR-PATIO", "count", 1), HEAD1], {"leaf": 0, "glass": True}),
        ("D-H-GAR9", "Garage door, 9' x 7'", 9, 7, "#E4E6E6", [("DOOR-GARAGE", "count", 1), HEAD1], {"leaf": 0}),
        ("D-H-GAR16", "Garage door, 16' x 7'", 16, 7, "#E4E6E6", [("DOOR-GARAGE", "count", 1), HEAD1], {"leaf": 0})]:
    add("door", tid, name, color, cost or [("DOOR-RES", "count", 1), HEAD1, ("WD-CASING", "trim2", 1), ("PNT-DOOR", "count", 1)], w=w, h=h, **more, **H)
for tid, w, h, sill, say in [("N-H-3050", 3, 5, 1.6667, "3'-0\" x 5'-0\""), ("N-H-6050", 6, 5, 1.6667, "6'-0\" x 5'-0\", two side by side"), ("N-H-4040", 4, 4, 2.6667, "4'-0\" x 4'-0\""),
                             ("N-H-3030", 3, 3, 3.6667, "3'-0\" x 3'-0\", over a counter"), ("N-H-2030", 2, 3, 3.6667, "2'-0\" x 3'-0\", bath")]:
    add("window", tid, f"House window, vinyl, {say}", "#8FC1DD", [("WIN-VINYL", A, 1 / 15), HEAD1, ("WD-WINTRIM", "count", 1)], w=w, h=h, sill=sill, glass=True, **H)
layered("ceiling", "L-H-GWB", "Gypsum board ceiling on joists, painted", "#F1EEE8", [("Gypsum board", .5)], [("DRY-WOOD", A, 1), ("PNT-CLG", A, 1)], z=8, **H)
TOP = ("CTOP-QUARTZ", "width", 2.1)     # a counter 25 in deep
for tid, name, col, cost, w, d, h, z, sysn in [
        ("I-H-WC", "Toilet", "#F4F6F7", [("PL-WC-TANK", "count", 1)], 1.6, 2.4, 2.5, 0, "Plumbing"),
        ("I-H-VANITY", "Bath vanity with sink", "#EDE7DC", [("PL-LAV-RES", "count", 1), ("WD-CAB", "width", 1), TOP], 3, 1.8, 2.8, 0, "Plumbing"),
        ("I-H-TUB", "Bathtub with shower", "#F4F6F7", [("PL-TUB", "count", 1)], 5, 2.5, 1.7, 0, "Plumbing"),
        ("I-H-SHOWER", "Shower stall, one piece", "#EAF1F4", [("PL-SHWR-RES", "count", 1)], 4, 3, 6.7, 0, "Plumbing"),
        ("I-H-KSINK", "Kitchen sink with disposer and dishwasher hookup", "#DADFE2", [("PL-KSINK", "count", 1)], 2.75, 1.8, .7, 2.35, "Plumbing"),
        ("I-H-WASH", "Washer box, water and drain", "#E8ECEE", [("PL-WASHBOX", "count", 1)], 2.25, 2.4, 3.2, 0, "Plumbing"),
        ("I-H-WH", "Water heater, tank", "#C9CED2", [("PL-WH", "count", 1)], 1.8, 1.8, 5, 0, "Plumbing"),
        ("I-H-BASE", "Kitchen base cabinets with quartz top", "#B98F62", [("WD-CAB", "width", 1), TOP], 6, 2.1, 3, 0, "Casework"),
        ("I-H-WALL", "Kitchen wall cabinets", "#C49C70", [("WD-CAB", "width", 1)], 6, 1, 2.5, 4.5, "Casework"),
        ("I-H-APPL", "Kitchen appliances, one set, shown as the range", "#8D959B", [("APPL-RES", "count", 1)], 2.5, 2.2, 3.1, 0, "Equipment"),
        ("I-H-TILESHWR", "Tiled shower with a glass enclosure, valve and drain", "#DCE7EA", [("TILE-SHOWER", "count", 1), ("GLZ-SHOWER", "count", 1), ("PL-SHOWER", "count", 1)], 5, 3, 7, 0, "Plumbing"),
        ("I-H-TUBTILE", "Tile walls around a tub, 60 SF", "#DCE7EA", [("WT-CER", "count", 60), ("DRY-BACKER", "count", 60)], 5, 2.5, 5, 1.7, "Bath"),
        ("I-H-MIRROR", "Bath mirror, framed", "#C6D8E0", [("SP-MIRROR", "count", 1)], 2, .1, 3, 3.5, "Bath"),
        ("I-H-SPLASH", "Tile backsplash behind the counter, 18 in high", "#E3DCCF", [("WT-CER", "width", 1.5)], 6, .1, 1.5, 3, "Casework"),
        ("I-H-FAN", "Bath fan with a duct to outside", "#EEF1F2", [("HV-EF-CEIL", "count", 1)], 1, 1, .4, 7.6, "HVAC"),
        ("I-H-HOODDUCT", "Range hood duct to outside, with its cap", "#AEB7BD", [("HV-RANGEVENT", "count", 1)], .7, .7, 2, 6, "HVAC"),
        ("I-H-WELL", "Window well at an escape window, with a drain", "#C9CED1", [("SITE-WINWELL", "count", 1)], 4.5, 3, 4, -1, "On the lot"),
        ("I-H-TRENCH", "Trench through the floor slab for new drains, patched", "#C9B79C", [("SLAB-TRENCH", "width", 1)], 10, 1.5, .1, 0, "Plumbing"),
        ("I-H-FURN", "Gas furnace", "#AEB7BD", [("HV-FURNACE", "count", 1)], 1.8, 2.4, 4, 0, "HVAC"),
        ("I-H-HP", "Heat pump, 3 ton, split", "#AEB7BD", [("HV-HEATPUMP", "count", 1)], 1.8, 2.4, 4.5, 0, "HVAC"),
        ("I-H-MINI", "Ductless heat pump, one zone", "#EEF1F2", [("HV-MINISPLIT", "count", 1)], 2.8, .8, 1, 6.5, "HVAC"),
        ("I-H-SERV", "House service, 200 A, meter and panel", "#7F868B", [("EL-SERV-RES", "count", 1)], 1.2, .4, 3, 3, "Electrical"),
        ("I-H-LIGHT", "House ceiling light", "#FFF1B8", [("LT-RES", "count", 1)], 1, 1, .3, 7.7, "Electrical"),
        ("I-H-GFCI", "GFCI receptacle", "#D0A92B", [("EL-GFCI", "count", 1)], .3, .2, .4, 3.5, "Electrical"),
        ("I-H-240", "240 V outlet, range or dryer", "#B78F1F", [("EL-240", "count", 1)], .4, .2, .4, .5, "Electrical"),
        ("I-H-SMOKE", "Smoke and CO alarm", "#F2F2F0", [("EL-SMOKE", "count", 1)], .5, .5, .2, 7.8, "Electrical")]:
    add("item", tid, name, col, cost, w=w, d=d, h=h, z=z, sys=sysn, **H)
BACKED = {"I-WC", "I-LAV", "I-SINK", "I-SHOWER", "I-WH", "I-PANEL", "I-RECEP", "I-SWITCH", "I-CASE", "I-H-WC", "I-H-VANITY", "I-H-TUB", "I-H-SHOWER", "I-H-KSINK", "I-H-WASH", "I-H-WH", "I-H-BASE", "I-H-WALL",
          "I-H-APPL", "I-H-TILESHWR", "I-H-TUBTILE", "I-H-MIRROR", "I-H-SPLASH", "I-H-HOODDUCT", "I-H-WELL", "I-H-FURN", "I-H-MINI", "I-H-SERV", "I-H-GFCI", "I-H-240"}
for t in T:
    if t["id"] in BACKED:
        t["back"] = True                # stands with its back against a wall
    if t["id"] in {"F-WOOD", "F-DECK", "R-SHINGLE", "R-SHINGLE-G", "R-METAL", "S-WOOD", "S-WOOD-OPEN", "H-WOOD", "B-LVL", "C-WOOD66", "G-PIER12", "R-PORCH", "G-STRIP24", "W-CONC8", "W-CONC10", "P-PEX-CW", "P-PEX-HW", "P-SAN-PVC", "P-VENT-PVC", "P-GAS", "M-FLEX", "I-RECEP", "I-SWITCH", "I-DIFF", "I-GRILLE", "I-EXH", "E-EMT"}:
        t["use"] = "both"               # a house uses it too

# ---------------------------------------------------------------- a restaurant's kitchen, and what stores and offices are fitted with
# The same objects Make drawings lays out (app/restaurant.py, app/fitout.py), so both price a kitchen alike
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(DATA, ".."))
import fitout  # noqa: E402
import restaurant  # noqa: E402
COOK = ("RS-RANGE", "RS-GRID", "RS-CHAR", "RS-FRY")
LINE = (*COOK, "RS-TABLE", "RS-DTABLE", "RS-3C", "RS-PREP", "RS-DISH", "RS-ICE", "RS-REACH1", "RS-REACH2", "RS-WALK6", "RS-WALK8", "RS-WALK10")     # stand end to end along a wall
AGAINST = (*LINE, "RS-HAND", "RS-HOOD", "RS-WH", "RS-BOOTH", "FT-MOP", "FT-DF", "FT-EXIT", "FT-EM", "FT-FE", "FT-DATA", "FT-WALLSH", "FT-STOCK", "FT-REF", "RS-FEK")
FITTED = ("FT-CASH", "FT-GONDOLA", "FT-WALLSH", "FT-STOCK", "FT-DESK", "FT-WS", "FT-CONF", "FT-LUNCH", "FT-SOFA", "FT-REF", "FT-MOP", "FT-DF", "FT-EXIT", "FT-EM", "FT-FE", "FT-DATA", "FT-JBOX")
for t in [*(x for x in restaurant.TYPES if x["id"] not in ("RS-EXIT", "RS-GWASTE")), *(x for x in fitout.TYPES if x["id"] in FITTED)]:
    t = json.loads(json.dumps(t))
    t.setdefault("sys", "Furniture")
    if t["id"] in COOK:
        t["cook"] = True
    if t["id"] in LINE:
        t["line"] = True
    if t["id"] in AGAINST:
        t["back"] = True
    if t["kind"] == "item" and any(c[1] == "width" for c in t["cost"]):
        t["long"] = True                # its length is typed before it is placed
    T.append(t)

FINISH = {   # room finish choices: assembly code or none
    "floor": [["", "None"], ["FLR-LVT", "Luxury vinyl tile"], ["FLR-PT", "Porcelain tile"], ["FLR-CPT", "Carpet tile"], ["FLR-WOOD", "Wood"], ["FLR-VCT", "Vinyl composition tile"], ["FLR-SEAL", "Sealed concrete"], ["FLR-EPOXY", "Epoxy"]],
    "ceiling": [["", "None (open)"], ["CLG-ACT", "Acoustical tile"], ["CLG-GWB", "Gypsum board"]],
    "base": [["", "None"], ["BASE-RB", "Rubber base"], ["WD-BASE", "Painted wood base"], ["BASE-TILE", "Tile base"]],
    "walls": [["", "None"], ["PNT-WALL", "Paint"], ["WT-CER", "Ceramic tile"], ["WALLCOVER", "Vinyl wall covering"]],
}

# What each one looks like on the plan and in 3D (app/bimlook.py)
FIG = {"I-TOILACC": "bar", "I-URINAL": "urinal", "I-WCSTALL": "stall", "I-WCSTALL-ACC": "stall", "I-WC": "wc", "I-H-WC": "wctank", "I-LAV": "lav", "RS-HAND": "sink", "I-SINK": "sink2", "I-H-KSINK": "sink2", "RS-3C": "sink3leg", "RS-PREP": "sink1leg", "I-H-VANITY": "vanity", "I-H-TUB": "tub",
       "I-SHOWER": "shower", "I-H-SHOWER": "shower", "I-H-TILESHWR": "showerglass", "FT-MOP": "mop", "I-WH": "tank", "I-H-WH": "tank", "RS-WH": "tank", "I-FD": "drain", "RS-FS": "drain", "I-ROOFDRAIN": "drain",
       "FT-DF": "fountain", "I-CASE": "counter", "I-H-BASE": "counter", "I-H-WALL": "wallcab", "I-H-APPL": "range", "RS-RANGE": "range6", "RS-GRID": "griddle", "RS-CHAR": "char", "RS-FRY": "fry",
       "RS-REACH1": "fridge", "RS-REACH2": "fridge2", "FT-REF": "fridge", "RS-ICE": "fridge", "I-H-WASH": "washer", "RS-TABLE": "worktable", "RS-DTABLE": "worktable", "RS-T2": "table2", "RS-T4": "table4",
       "RS-BOOTH": "booth", "FT-DESK": "desk", "FT-WS": "stations", "FT-CONF": "table", "FT-LUNCH": "table", "FT-SOFA": "waiting", "FT-GONDOLA": "gondola", "FT-WALLSH": "shelves", "FT-STOCK": "shelves",
       "FT-CASH": "checkout", "I-RTU": "rooftop", "RS-MAU": "rooftop", "I-H-HP": "condenser", "I-H-FURN": "furnace", "I-DOWN": "round", "I-H-LIGHT": "round", "I-HIGHBAY": "round", "I-H-SMOKE": "round",
       "RS-EF": "fan", "I-ELEV": "lift", "I-AWNING": "awning"}
for t in T:
    if t["id"] in FIG:
        t["fig"] = FIG.pop(t["id"])
assert not FIG, FIG

if __name__ == "__main__":
    asm = {a["code"] for a in json.load(open(os.path.join(DATA, "assemblies.json"), encoding="utf-8"))}
    used = {c[0] for t in T for x in [t, *t.get("sizes", [])] for c in x.get("cost", [])} | {c for v in FINISH.values() for c, _ in v if c}
    missing = used - asm
    for c in sorted(missing):       # a type keeps its other lines until the trade data has this one
        print("No assembly", c)
    for t in T:
        for x in [t, *t.get("sizes", [])]:
            if "cost" in x:
                x["cost"] = [c for c in x["cost"] if c[0] in asm]
    assert len({t["id"] for t in T}) == len(T)
    with open(os.path.join(DATA, "bim_types.json"), "w", encoding="utf-8") as f:
        json.dump({"types": T, "finishes": FINISH}, f, indent=1)
    print(len(T), "types,", len(used), "assemblies")
