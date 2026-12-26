"""Lays out a building from a short description, as ordinary objects of the building modeler. drawsheets.py then draws the
sheets from that model, so the plans, the schedules and the estimate all describe the same building.

First building type: a one-story house. A living side (living room at the front, kitchen and dining behind it) and a bedroom
side with rooms along both sides of a hall. Many arrangements are tried; each is scored on how close its rooms come to the
sizes BidLine has learned, on their shape, and on what the user has kept or passed over before. Nothing is copied from a plan:
the arrangement is worked out from the rules in this file and the numbers drawlearn.py holds.

Lengths are feet. x runs along the front of the house, y from the front to the back, both from the outside corner of the walls."""
import math
import random
import re

import bim
import drawmep
import drawsite
import fitout

EXT = {"siding": "W-WOOD6-FC", "vinyl": "W-WOOD6-VINYL", "brick": "W-BRICK-WOOD"}
ROOFS = {"shingle": "R-SHINGLE", "metal": "R-METAL"}                    # what a roof is made from: see framing_types()
INN = "W-WOOD4"
TI = 4.5 / 12           # interior wall
HALL = 4.0              # hall between wall centers: 3'-7 1/2" clear
CORE = 9.5              # length of the bath column, between wall centers
PLATE = 9.0             # wall plate above the floor
GARAGE = {0: 0, 1: 14.0, 2: 22.0}
# least room sizes the checks use: common one-family code figures, to be confirmed for the place
MIN_ROOM, MIN_SIDE, LIGHT, EGRESS_SF, EGRESS_SILL = 70, 7.0, .08, 5.7, 44 / 12

_t = lambda id_, kind, name, color, cost, **k: {"id": id_, "kind": kind, "name": name, "color": color, "cost": cost, **k}
TYPES = [
    _t("DG-OPEN6", "door", "Cased opening, 6'-0\" x 7'-0\"", "#E9E4DA", [["WD-CASING", "trim2", 1]], w=6, h=7, leaf=0),
    _t("DG-OPEN3", "door", "Cased opening, 3'-4\" x 7'-0\"", "#E9E4DA", [["WD-CASING", "trim2", 1]], w=3.3333, h=7, leaf=0),
    _t("DG-ENTRY", "door", "Insulated entry door, 3'-0\" x 6'-8\"", "#6B4B3A", [["DOOR-HM", "count", 1], ["WD-HEADER", "count", 1], ["PNT-DOOR", "count", 1]], w=3, h=6.6667, leaf=1),
    _t("DG-WD-2468", "door", "Wood door, 2'-4\" x 6'-8\"", "#A97C50", [["DOOR-WD", "count", 1], ["WD-CASING", "trim2", 1]], w=2.3333, h=6.6667, leaf=1),
    _t("DG-BIFOLD", "door", "Closet doors, 5'-0\" x 6'-8\"", "#BFA27F", [["DOOR-WD", "count", 2], ["WD-CASING", "trim2", .5]], w=5, h=6.6667, leaf=2),
    _t("DG-OH-1607", "door", "Garage door, 16'-0\" x 7'-0\"", "#C9CCCB", [["DOOR-GARAGE", "area", 1 / 63], ["WD-HEADER", "count", 1]], w=16, h=7, leaf=0),
    _t("DG-OH-0907", "door", "Garage door, 9'-0\" x 7'-0\"", "#C9CCCB", [["DOOR-GARAGE", "area", 1 / 63], ["WD-HEADER", "count", 1]], w=9, h=7, leaf=0),
    _t("DG-N-3050", "window", "Single-hung window, 3'-0\" x 5'-0\"", "#8FC1DD", [["WIN-VINYL", "area", 1 / 15], ["WD-HEADER", "count", 1]], w=3, h=5, sill=1.8333, glass=True),
    _t("DG-N-2020", "window", "Awning window, 2'-0\" x 2'-0\", tempered", "#8FC1DD", [["WIN-VINYL", "area", 1 / 15], ["WD-HEADER", "count", 1]], w=2, h=2, sill=4.8333, glass=True),
    _t("DG-N-4030", "window", "Sliding window, 4'-0\" x 3'-0\"", "#8FC1DD", [["WIN-VINYL", "area", 1 / 15], ["WD-HEADER", "count", 1]], w=4, h=3, sill=3.8333, glass=True),
    _t("DG-N-5036", "window", "Sliding window, 5'-0\" x 3'-6\"", "#8FC1DD", [["WIN-VINYL", "area", 1 / 15], ["WD-HEADER", "count", 1]], w=5, h=3.5, sill=3.3333, glass=True),
    _t("DG-TUB", "item", "Bathtub, 60 x 32 in", "#F4F6F7", [["PL-TUB", "count", 1]], w=5, d=2.6667, h=1.5, z=0, sys="Plumbing"),
    _t("DG-SHOWER", "item", "Shower, 60 x 32 in", "#F4F6F7", [["PL-SHOWER", "count", 1]], w=5, d=2.6667, h=6.8, z=0, sys="Plumbing"),
    _t("DG-RANGE", "item", "Range, 30 in", "#DDE1E3", [], w=2.5, d=2.1, h=3, z=0),
    _t("DG-REF", "item", "Refrigerator, 36 in", "#DDE1E3", [], w=3, d=2.4, h=5.8, z=0),
    _t("DG-DW", "item", "Dishwasher, 24 in", "#DDE1E3", [], w=2, d=2.05, h=2.8, z=0),
    _t("DG-WASH", "item", "Washer", "#EEF0F1", [], w=2.25, d=2.5, h=3.2, z=0),
    _t("DG-DRY", "item", "Dryer", "#EEF0F1", [], w=2.25, d=2.5, h=3.2, z=0),
    _t("DG-AHU", "item", "Air handler", "#DDE1E3", [["HV-SPLIT", "count", 3]], w=1.75, d=1.75, h=4, z=0, sys="HVAC"),
    _t("DG-PANEL", "item", "Load center, 200 A", "#C9CED1", [["EL-SERV-RES", "count", 1]], w=1.2, d=.4, h=2.5, z=3.5, sys="Power"),
    _t("DG-RECEP", "item", "Receptacle", "#F0B95B", [["EL-RECEP", "count", 1]], w=.3, d=.2, h=.4, z=1.3, sys="Power"),
    _t("DG-GFCI", "item", "GFCI receptacle", "#F0B95B", [["EL-GFCI", "count", 1]], w=.3, d=.2, h=.4, z=3.5, sys="Power"),
    _t("DG-SW", "item", "Switch", "#F0B95B", [["EL-SWITCH", "count", 1]], w=.3, d=.2, h=.4, z=3.8, sys="Lighting"),
    _t("DG-LIGHT", "item", "LED ceiling light", "#FFF3C4", [["LT-RES", "count", 1]], w=1, d=1, h=.3, z=8.7, sys="Lighting"),
    _t("DG-WLIGHT", "item", "Wall light", "#FFF3C4", [["LT-RES", "count", 1]], w=.8, d=.4, h=.5, z=6.5, sys="Lighting"),
    _t("DG-SMOKE", "item", "Smoke alarm, hard-wired and linked", "#E98A8A", [["EL-SMOKE", "count", 1]], w=.45, d=.45, h=.2, z=8.8, sys="Life safety"),
    _t("DG-SMCO", "item", "Smoke and carbon monoxide alarm", "#E98A8A", [["EL-SMOKE", "count", 1]], w=.45, d=.45, h=.2, z=8.8, sys="Life safety"),
    _t("DG-FAN", "item", "Bath exhaust fan, ducted outside", "#DDE1E3", [["HV-EF-CEIL", "count", 1]], w=1, d=1, h=.4, z=8.6, sys="HVAC"),
]


def framing_types():
    """The library's truss roofs, wood floor and back door with what else their framing takes: connectors, a ridge vent on gables, a header."""
    L = {t["id"]: t for t in bim.library()["types"]}
    own = lambda i, src, more: {**L[src], "id": i, "cost": L[src]["cost"] + more}
    ties = ["WD-HARDWARE", "plan", 1]
    return [own(f"DG-{src}-{s[0].upper()}", src, [ties] + ([["ROOF-RIDGE", "ridge", 1]] if s == "gable" else [])) for src in ROOFS.values() for s in ("gable", "hip")] + \
           [own("DG-F-WOOD", "F-WOOD", [["WD-HARDWARE", "area", 1]]), own("DG-BACK", "D-AL-3070", [["WD-HEADER", "count", 1]])]


roof_type = lambda brief: f"DG-{ROOFS[brief['cover']]}-{brief['roof'][0].upper()}"
FIN = {"wet": ("FLR-PT", "CLG-GWB", "BASE-TILE", "PNT-WALL"), "dry": ("FLR-LVT", "CLG-GWB", "WD-BASE", "PNT-WALL"), "bed": ("FLR-CPT", "CLG-GWB", "WD-BASE", "PNT-WALL"), "garage": ("FLR-SEAL", "CLG-GWB", None, "PNT-WALL")}


def finish(fin):
    """Floor, ceiling, base and walls of a house room: what a new house gets in the modeler too, where that names them."""
    fl, cl, ba, wa = FIN[fin]
    if hasattr(bim, "house_room"):
        q = bim.house_room({"wet": "Bath", "bed": "Bedroom"}.get(fin, "Living"))
        fl, wa = fl if fin == "garage" else q["floor"], q["walls"]
    return fl, cl, ba, wa


class DrawError(ValueError):
    pass


# ---------------------------------------------------------------- the description
_WORDS = {"one": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5, "double": 2}
_N = r"(\d+(?:\.\d+)?|one|single|two|three|four|five|double)"


def _num(x):
    return _WORDS.get(x) or float(x)


def read_brief(text):
    """What a sentence like "3 bed 2 bath brick house, 1,500 sf, 2-car garage, hip roof" asks for: {field: value} and the
    parts of it this version does not draw."""
    t = " " + (text or "").lower().replace(",", "").replace("½", ".5") + " "
    use = fitout.kind_of(t)
    if use != "house":
        return fitout.read_brief(t, use)
    out, cannot = {"use": "house"}, []
    for k, rx in (("beds", _N + r"[\s-]*(?:bed(?:room)?s?|br|bd)\b"), ("baths", _N + r"[\s-]*(?:full\s+)?(?:bath(?:room)?s?|ba)\b"), ("sf", r"(\d{3,5})\s*(?:sf|sq\.?\s*f(?:ee|oo)?t\.?|square[\s-]*f(?:ee|oo)t|s\.f\.)"), ("garage", _N + r"[\s-]*(?:car|bay)\b"),
                  ("pitch", r"(\d{1,2})\s*(?::|/|in|on)\s*12\b")):
        m = re.search(rx, t)
        if m:
            out[k] = _num(m.group(1))
    if "garage" not in out and re.search(r"\bgarage\b", t):
        out["garage"] = 0 if re.search(r"\b(?:no|without)\s+(?:a\s+)?garage", t) else 1
    if re.search(r"\b(?:two|2|three|3|four|4|double)[\s-]*(?:story|storey|stories|storeys|floors?|level)|\bcolonial\b|\bupstairs\b|\bsecond (?:floor|story)", t):
        out["stories"] = 2
    elif re.search(r"\b(?:one|single|1)[\s-]*(?:story|storey|floor|level)|\branch\b", t):
        out["stories"] = 1
    for k, what, rx in (("basement", "", r"\b(?:basement|cellar|walk[\s-]*out)\b"), ("over", "rooms over the garage of a one-story house", r"\b(?:over|above|on top of)\s+(?:the|a|its)?\s*(?:(?:one|two|1|2)[\s-]*car\s+)?garage|\bbonus room|\bfrog\b")):
        if re.search(rx, t) and not (k == "basement" and re.search(r"\b(?:no|without)\s+(?:a\s+)?(?:basement|cellar)", t)):
            if out.get("stories") == 2 or k == "basement":
                out[k] = True
            else:
                cannot.append(what)
    if re.search(r"\btown[\s-]*(?:house|home)s?\b|\brow[\s-]*(?:house|home)s?\b", t):
        out |= {"stories": 2, "row": "end" if re.search(r"\bend\b", t) else "middle"}
        for bad, what in ((out.get("garage", 0) > 1, "a two-car garage under a townhouse"), (out.get("garage") and out.get("basement"), "a basement under a townhouse with a garage"), (out.get("beds", 3) > 3 or out.get("baths", 2) > 2, "a townhouse with more than three bedrooms or two baths"), (re.search(r"walk[\s-]*out", t), "a townhouse basement open to the back"),
                          (out.get("sf") and not 1500 <= out["sf"] <= 1850, "a townhouse under 1,500 or over 1,850 SF")):
            if bad:
                cannot.append(what)
        out.pop("over", None)
    out |= drawsite.read(t)
    if out.get("over") and not out.get("garage"):
        out["garage"] = 2
    if out.get("basement"):
        gap = r"(?:[\w-]+\s+){0,2}"
        if re.search(r"(?<!un)(?<!not )\bfinished\s+" + gap + r"(?:basement|cellar)|(?:basement|cellar)\s+(?:is\s+)?finished|\bfinish (?:the|a) basement|\b(?:bedroom|bath|rec(?:reation)? room)s? in the (?:basement|cellar)", t):
            out["finish"] = True
        if re.search(r"\bwalk[\s-]*out\b|\bdaylight\s+(?:basement|cellar)", t):
            out["walkout"] = True
    if out.get("stories") == 2 and 0 < out.get("sf", 0) < 1850 and not out.get("row"):
        if out["sf"] < 1500:
            cannot.append("a two-story house under 1,500 SF")
        elif out.get("beds", 3) > 3 or out.get("baths", 2) > 2 or out.get("over"):
            cannot.append("a two-story house under 1,850 SF with more than three bedrooms or two baths, or rooms over the garage")
    if re.search(r"\bsprinkler", t):
        out["sprinklers"] = not re.search(r"\b(?:no|without|not)\s+(?:\w+\s+)?sprinkler", t)
    if "studio" in t:
        cannot.append("a studio without a bedroom")
    for k, v, rx in (("roof", "hip", r"\bhip(?:ped)?\b"), ("roof", "gable", r"\bgabled?\b"), ("cover", "metal", r"metal roof|standing seam"), ("cover", "shingle", r"shingle"), ("walls", "brick", r"\bbrick\b"), ("walls", "vinyl", r"\bvinyl\b"),
                     ("walls", "siding", r"fiber[\s-]*cement|hardie|lap siding"), ("heat", "gas", r"(?<!no )(?<!without )(?<!not )\b(?:natural )?gas\b"), ("heat", "electric", r"\ball[\s-]*electric\b|\b(?:no|without) (?:natural )?gas\b|\bheat pumps?\b"), ("mirror", True, r"garage (?:on|to) the right|mirror")):
        if re.search(rx, t):
            out[k] = v
    for rx, what in ((r"\b(?:three|3|four|4)[\s-]*(?:story|storey|stories|storeys|floors?|level)", "more than two stories"), (r"\bsplit[\s-]*level", "a split level"), (fitout.OTHER, "clinics, salons and warehouses"),
                     (r"\bpool\b", "a pool"), (r"\bfireplace\b", "a fireplace"), (r"\bporch\b", "a covered porch")):
        if re.search(rx, t):
            cannot.append(what)
    return out, cannot


def clean_brief(b):
    b = dict(b or {})
    b["use"] = b.get("use") if b.get("use") in fitout.KINDS else "house"

    def n(k, lo, hi, default):
        try:
            v = float(b.get(k) if b.get(k) not in (None, "") else default)
        except (TypeError, ValueError):
            raise DrawError(f"{k} needs a number.")
        if not math.isfinite(v):
            raise DrawError(f"{k} needs a number.")
        return min(hi, max(lo, v))
    if b["use"] != "house":
        return fitout.clean_brief(b, n, DrawError)
    out = {"use": "house", "name": str(b.get("name") or "").strip()[:80], "text": str(b.get("text") or "")[:600], "beds": int(n("beds", 1, 5, 3)), "baths": int(n("baths", 1, 3, 2)), "sf": 0, "garage": int(n("garage", 0, 2, 0)),
           "roof": b.get("roof") if b.get("roof") in ("gable", "hip") else "gable", "cover": b.get("cover") if b.get("cover") in ROOFS else "shingle", "walls": b.get("walls") if b.get("walls") in EXT else "siding",
           "heat": "gas" if b.get("heat") == "gas" else "electric", "pitch": round(n("pitch", 3, 12, 6), 1), "mirror": bool(b.get("mirror")), "seed": int(n("seed", 0, 9999, 0)), "stories": int(n("stories", 1, 2, 1))}
    if out["stories"] == 2:
        out["beds"] = max(2, out["beds"])
    out["baths"] = min(out["baths"], out["beds"] if out["beds"] > 1 and out["stories"] == 1 else 2 if out["beds"] < 2 else 3)      # more baths than bedrooms does not fit this kind of plan
    out["finish"], out["walkout"] = bool(b.get("finish")), bool(b.get("walkout"))
    out["basement"] = bool(b.get("basement"))
    if not out["basement"]:
        out["finish"] = out["walkout"] = False
    out["over"] = bool(b.get("over")) and out["stories"] == 2 and out["garage"] > 0
    out["row"] = b.get("row") if b.get("row") in ("end", "middle") else ""
    out["sprinklers"] = bool(b.get("sprinklers"))
    import smalltwo
    if out["row"]:                                                    # one home of a row: two narrow floors, a roof that slopes to the street and the yard
        out |= {"stories": 2, "beds": min(3, max(2, out["beds"])), "baths": min(2, out["baths"]), "garage": min(1, out["garage"]), "over": False, "roof": "gable", "walkout": False}
        if out["garage"]:                                             # it takes the front of the first floor, on the ground
            out["basement"] = out["finish"] = False
    small = smalltwo.SF[0] if smalltwo.fits(out) else smalltwo.SF[1]
    if b.get("sf") not in (None, "", 0):
        out["sf"] = round(n("sf", *(smalltwo.SF if out["row"] else (500, 3500) if out["stories"] == 1 else [v + (round(GARAGE[out["garage"]] * 23.5) if out["over"] else 0) for v in (small, 3200)]), 1500))
    elif out["row"]:
        out["sf"] = smalltwo.ROW
    out |= drawsite.clean(b, n, DrawError)
    if out["row"]:                                                    # the lots of a row are laid out together
        out["site"] = False
    import drawbelow
    out["held"] = drawsite.drawgrade.held(out, drawbelow.DOWN, drawbelow.DROP)
    out["rooms"] = {k: round(min(900, max(20, float(v))), 1) for k, v in (b.get("rooms") or {}).items() if k in SIZES and isinstance(v, (int, float)) and math.isfinite(v)}
    return out


# ---------------------------------------------------------------- arranging the rooms
SIZES = ("living", "kitchen", "bed1", "bed", "bath", "laundry", "den")
LABEL = {"living": "Living room", "kitchen": "Kitchen and dining", "bed1": "Primary bedroom", "bed": "Other bedrooms", "bath": "Baths", "laundry": "Laundry", "den": "Den", **fitout.ROOM_KEYS}
half = lambda x: round(x * 2) / 2


def _widths(blocks, L):
    """Widths for one side of the hall: fixed blocks keep theirs, the rest share what is left by the size they want."""
    fixed = sum(b["w"] for b in blocks if b.get("fix"))
    free = [b for b in blocks if not b.get("fix")]
    if not free:
        return None
    want = sum(b["w"] for b in free)
    out, x = [], 0.0
    for b in blocks:
        x += b["w"] if b.get("fix") else b["w"] * (L - fixed) / want
        out.append(half(x))
    return [b - a for a, b in zip([0.0] + out, out)]


def candidates(brief, want):
    """Every workable arrangement, each with its rooms' sizes and the measures it is judged by."""
    beds, baths, S = brief["beds"], brief["baths"], brief["sf"]
    strip = 4.3 if brief["basement"] else 0
    others = [("bed", i) for i in range(beds - 1)] or [("den", 0)]
    out = []
    for yf2 in range(21, 31):
        yf = yf2 / 2                                      # hall's front wall
        for rd2 in range(22, 33):
            rd = rd2 / 2                                  # depth of the rooms behind the hall
            D = yf + HALL + rd
            if D > 34 or D < 25:
                continue
            for behind in range(0, len(others) + 1):
                front, rear = others[behind:], others[:behind]
                if not front or len(front) > 3:
                    continue
                for flip in (False, True):                # the primary bedroom behind the hall, or at the street
                    df, dr = (yf, rd) if not flip else (rd, yf)
                    A = [{"k": "laundry", "w": max(5.5, min(8, want["laundry"] / (df - .7))), "fix": True}]
                    if baths == 3:
                        A.append({"k": "bath3", "w": 5.5, "fix": True})
                    A += [{"k": k, "i": i, "w": max(10, want[k] / (df - .7) + .4)} for k, i in front]
                    B = [{"k": k, "i": i, "w": max(10, want[k] / (dr - .7) + .4)} for k, i in rear] + [{"k": "core", "w": CORE, "fix": True}, {"k": "bed1", "w": max(11.5, want["bed1"] / (dr - .7) + .4)}]
                    La, Lb = sum(b["w"] for b in A), sum(b["w"] for b in B)
                    for mix in (.35, .5, .65):
                        L = half(La * mix + Lb * (1 - mix))
                        depth_live = (yf if not flip else rd) + HALL
                        if brief["basement"] and depth_live < 16.8:   # room for the stair down and the landing at its foot
                            continue
                        P = half(S / D - L - strip) if S else half(want["living"] / (depth_live - .7) + .5)
                        if not 13.5 <= P <= 27:
                            continue
                        if brief["basement"] and (P * (D - depth_live) > 325 or P * depth_live > 425):      # no window on the side of the stair
                            continue
                        wa, wb = _widths(A, L), _widths(B, L)
                        if not wa or not wb or min(wa) < 5.4 or min(wb) < 9:
                            continue
                        # the hall runs until both end rooms have a door on it; what is left past it is the primary closet
                        stop = max(L - wb[-1] + 4, L - wa[-1] + 4.2)
                        if not 5 <= L - stop <= 13 or (brief["garage"] or brief["basement"]) and P < 16:
                            continue
                        rooms = [("living", P * depth_live), ("kitchen", P * (D - depth_live))]
                        sides = [P / depth_live, P / (D - depth_live)]
                        ok = True
                        for blocks, ws, d in ((A, wa, df), (B, wb, dr)):
                            for b, w in zip(blocks, ws):
                                if b["k"] in ("bed", "den", "bed1"):
                                    ok &= w >= 9.9 and d >= 10.4
                                    rooms.append((b["k"], (w - .4) * (d - .6)))
                                    sides.append((w - .4) / (d - (.6 if b["k"] == "bed1" else 2.9)))
                                elif b["k"] == "laundry":
                                    rooms.append(("laundry", (w - .4) * (d - .6)))
                        if not ok:
                            continue
                        e = sum((1.5 if k in ("living", "kitchen", "bed1") else 1) * math.log(a / want[k]) ** 2 for k, a in rooms) / len(rooms)
                        big = max((a for k, a in rooms if k == "bed"), default=0)
                        e += 4 * max(0, big / next(a for k, a in rooms if k == "bed1") - .85)       # the primary bedroom is the largest
                        shape = sum(max(0, abs(math.log(s)) - .35) ** 2 for s in sides) / len(sides)
                        W = P + L
                        cost = 6 * e + 5 * shape + .25 * max(0, W / D - 2.1) + (.35 * abs(math.log((W + strip) * D / S)) if S else 0)
                        out.append({"cost": cost, "D": D, "W": W, "P": P, "yf": (yf if not flip else rd), "flip": flip, "A": A, "B": B, "wa": wa, "wb": wb, "stop": P + stop, "behind": behind,
                                    "f": features(D, W, P, depth_live, flip, behind, len(others), L)})
    return out


FEATURES = {"long": "long and shallow rather than compact", "public": "a wide living side", "street_bed": "the primary bedroom at the street", "deep_living": "a deep living room and a shallow kitchen", "rear_beds": "more bedrooms behind the hall", **fitout.FEATURES}


def features(D, W, P, dl, flip, behind, n, L):
    """What an arrangement is like, about -1 to 1 each: what keeping or passing over a plan teaches."""
    c = lambda x: max(-1.0, min(1.0, x))
    return {"long": round(c((W / D - 1.7) * 2), 3), "public": round(c((P / W - .4) * 8), 3), "street_bed": 1.0 if flip else -1.0, "deep_living": round(c((dl / D - .58) * 8), 3), "rear_beds": round(2 * behind / max(1, n) - 1, 3)}


def choose(brief, want, taste=None):
    """The best arrangement for this brief; the seed walks down a short list of ones that differ from each other."""
    C = candidates(brief, want)
    if not C:
        raise DrawError("No arrangement fits. Try a larger area, fewer bedrooms, or leave the area empty and let BidLine set it.")
    for c in C:
        c["score"] = c["cost"] - .06 * sum((taste or {}).get(k, 0) * v for k, v in c["f"].items())
    C.sort(key=lambda c: c["score"])
    picks = []
    for c in C:
        if all(c["flip"] != p["flip"] or c["behind"] != p["behind"] or abs(c["D"] - p["D"]) >= 2 or abs(c["P"] - p["P"]) >= 3 for p in picks):
            picks.append(c)
            if len(picks) >= 12 or c["score"] > C[0]["score"] + 1.2:
                break
    return picks[brief["seed"] % len(picks)], len(picks), len(C)


# ---------------------------------------------------------------- the building as model objects
# a house is priced with house items: {the item of an office or a store: (the item a house gets, how many for one)}
AT_HOME = {"PART-FURR": ("DRY-WOOD", 1), "DOOR-WD": ("DOOR-RES", 1), "DOOR-HM": ("DOOR-RES-EXT", 1), "DOOR-ALUM": ("DOOR-RES-EXT", 1), "DOOR-OH-SECT": ("DOOR-GARAGE", 1),
           "CW-PLAM": ("WD-CAB", 1), "CW-CTOP": ("CTOP-QUARTZ", 2.1), "CONC-SOG": ("CONC-SOG4", 1), "CONC-CURE": (None, 0)}      # the house slab's price holds what it needs
HOME_NAMES = {"DG-BACK": "Back door with glass, 3'-0\" x 7'-0\"", "I-CASE": "Base cabinets with quartz top", "F-SOG6": "Garage and house slab, 4 in, on vapor retarder and stone"}


def at_home(m):
    """The model of a house with house items in its types. A type of the library that changes is kept in the model under its own id,
    so an office drawn later is not touched."""
    T, own = bim.types_of(m), {t["id"]: t for t in m["types"]}
    for i in sorted({e["type"] for e in m["els"] if e.get("type")}):
        t, cost = T[i], []
        for code, by, f in T[i].get("cost") or []:
            if i == "DG-BIFOLD" and code == "DOOR-WD":
                cost.append(["DOOR-BIFOLD", by, 1])
            elif i == "DG-S-OUT" and code == "CONC-STAIR":
                cost.append(["CONC-STEPSITE", by, t.get("w") or 5])         # by the foot of step
            elif code in AT_HOME:
                to, n = AT_HOME[code]
                cost += [[to, by, f * n]] if to else []
            else:
                cost.append([code, by, f])
        if cost != [list(c) for c in t.get("cost") or []]:
            new = {**t, "cost": cost, "name": HOME_NAMES.get(i, t["name"])}
            if i == "F-SOG6":                   # drawn as the slab it is priced as
                new |= {k: T["F-H-SLAB"][k] for k in ("layers", "thick") if k in T["F-H-SLAB"]}
            if i in own:
                own[i].update(new)
            else:
                m["types"].append(new)
    for e in m["els"]:
        if e["kind"] == "room" and e.get("ceiling") == "CLG-GWB":
            e["ceiling"] = bim.WOOD_LID
    return m


def build(brief, want, taste=None):
    """(model, what was decided). The model is a normal one: it opens in the building model window and can be edited there."""
    m, info = _build(brief, want, taste)
    return (at_home(m) if info["brief"]["use"] == "house" else m), info


def _build(brief, want, taste=None):
    brief = clean_brief(brief)
    if brief["use"] != "house":
        return fitout.build(brief, want, taste, DrawError, [t for t in TYPES if t["id"] in ("DG-RECEP", "DG-GFCI", "DG-SW", "DG-FAN")])
    if brief["stories"] == 2:
        import twostory
        return twostory.build(brief, want, taste)
    c, options, tried = choose(brief, want, taste)
    D, P, L = c["D"], c["P"], c["W"] - c["P"]
    G = GARAGE[brief["garage"]]
    ext = EXT[brief["walls"]]
    lib = {t["id"]: t for t in bim.library()["types"]}
    te = lib[ext]["thick"] / 12
    import drawbelow as U
    cellar = brief["basement"]
    SW = te + U.STAIR + TI / 2 if cellar else 0.0                     # a strip for the stair down, between the garage and the living side
    low = -U.APRON if cellar else 0.0                    # the garage slab
    W0, W1 = -G - SW, P + L
    m = bim.new_model(brief["name"] or "House")
    m["levels"] = [{"id": "L1", "name": "Floor", "elev": 0.0}, {"id": "L2", "name": "Plate", "elev": PLATE}]
    if cellar:
        m["levels"][0]["name"] = "First floor"
        m["levels"].insert(0, {"id": "L0", "name": "Basement", "elev": round(-U.DOWN, 4)})
    m["types"] = [dict(t) for t in TYPES] + (U.types(brief) if cellar else []) + framing_types()
    els, n = [], [0]
    mx = (lambda x: x) if not brief["mirror"] else (lambda x: W0 + W1 - x)
    r3 = lambda v: round(float(v), 4)

    def add(kind, typ=None, **kw):
        n[0] += 1
        e = {"id": f"g{n[0]}", "kind": kind, **({"type": typ} if typ else {})}
        for k, v in kw.items():
            if v is None:
                continue
            if k in ("a", "b", "p"):
                v = [r3(mx(v[0])), r3(v[1])]
            elif k in ("poly", "path"):
                v = [[r3(mx(x)), r3(y)] for x, y in v]
            elif k == "holes":
                v = [[[r3(mx(x)), r3(y)] for x, y in h] for h in v]
            elif k == "rot" and brief["mirror"]:
                v = -v % 360
            e[k] = v
        els.append(e)
        return e
    # y runs from the street. When the primary bedroom is at the street, side B of the hall is the front one.
    flip, y1 = c["flip"], c["yf"]
    y2 = y1 + HALL
    ho = te / 2
    H = 9.0
    H0 = -SW if cellar else W0                                        # the left side of the house, or of the house and its garage
    outer = [(H0 + ho, ho), (W1 - ho, ho), (W1 - ho, D - ho), (H0 + ho, D - ho)]
    walls = {}
    for nm, a, b in (("front", 0, 1), ("right", 1, 2), ("rear", 2, 3), ("left", 3, 0)):
        walls[nm] = add("wall", ext, level="L1", a=outer[a], b=outer[b], base=r3(-U.FLOOR) if cellar else None)
    gar = {}
    if cellar and G:                                                  # the garage leans on the left wall, its slab lower
        o = [(H0 + ho, ho), (W0 + ho, ho), (W0 + ho, D - ho), (H0 + ho, D - ho)]
        for nm, a, b in (("front", 1, 0), ("left", 2, 1), ("rear", 3, 2)):
            gar[nm] = add("wall", ext, level="L1", a=o[a], b=o[b], base=low)

    def wall(x0, y0, x1, y1_):
        return add("wall", INN, level="L1", a=[x0, y0], b=[x1, y1_], height=H)

    def opening(host, x, y, typ, kind="door", swing=None, toward=None, mark=None, sill=None):
        """An opening at a place on a wall. swing: a point the door opens toward; toward: a point its hinge stands nearest to."""
        a, b = host["a"], host["b"]
        q = (mx(x), y)
        LL = math.dist(a, b)
        u = ((b[0] - a[0]) / LL, (b[1] - a[1]) / LL)
        at = (q[0] - a[0]) * u[0] + (q[1] - a[1]) * u[1]
        f = 0
        if swing:
            s = (mx(swing[0]) - q[0]) * -u[1] + (swing[1] - q[1]) * u[0]
            f |= 0 if s > 0 else 1
        if toward:
            s = (mx(toward[0]) - q[0]) * u[0] + (toward[1] - q[1]) * u[1]
            f |= 2 if s > 0 else 0
        return add(kind, typ, host=host["id"], at=r3(at), flip=f, mark=mark, sill=sill)

    def room(name, x, y, fin, key, level="L1", **kw):
        fl, cl, ba, wa = finish(fin) if fin else ("FLR-SEAL", None, None, None)
        rooms.append({"name": name, "key": key, "p": (x, y)})
        return add("room", level=level, p=[x, y], name=name, floor=fl, ceiling=cl, base_f=ba, walls=wa, **kw)

    def item(typ, x, y, rot=0, level="L1", **kw):
        return add("item", typ, level=level, p=[x, y], rot=rot, **kw)
    rooms = []
    # living side
    if G or cellar:
        gw = wall(0, ho, 0, D - ho)
    pw = wall(P, ho, P, D - ho)                                       # between the living side and the bedroom side
    ysplit = y2 if not flip else y2                                   # the hall opens into the living room
    ks = wall(0 if G or cellar else ho, ysplit, P, ysplit)
    opening(pw, P, (y1 + y2) / 2, "DG-OPEN3")
    opening(ks, P - 4.6 if P > 15 else P - 4.2, ysplit, "DG-OPEN6")
    # hall and its two rows
    XB = [P + sum(c["wb"][:i]) for i in range(len(c["wb"]) + 1)]
    XA = [P + sum(c["wa"][:i]) for i in range(len(c["wa"]) + 1)]
    ya0, ya1 = (0.0, y1) if not flip else (y2, D)                     # row A, from the street or from the hall
    yb0, yb1 = (y2, D) if not flip else (0.0, y1)
    hall_a = y1 if not flip else y2                                   # the hall wall row A stands on
    hall_b = y2 if not flip else y1
    out_a, out_b = (ho, D - ho) if not flip else (D - ho, ho)         # the outside wall of each row
    sa, sb = (-1 if not flip else 1), (1 if not flip else -1)         # from the hall into the row
    xe = c["stop"]
    wa_ = wall(P, hall_a, W1 - ho, hall_a)
    wb_ = wall(P, hall_b, W1 - ho, hall_b)
    he = wall(xe, y1, xe, y2)
    ext_a, ext_b = walls["front" if not flip else "rear"], walls["rear" if not flip else "front"]
    room("Hall", (P + xe) / 2, (y1 + y2) / 2, "dry", "hall")

    def bedroom(name, key, x0, x1, hallw, hy, oy, s, extw, x_door_max):
        """A bedroom with a closet along the hall and the door beside it."""
        cd = 2.3                                                      # closet, wall center to wall center
        w = x1 - x0
        dz = 3.6                                                      # the door's own bay
        left = x0 + dz <= x_door_max + 1e-6                                  # the door at the left end of the room
        cx0, cx1 = (x0 + dz, x1) if left else (x0, x1 - dz)
        fw = wall(cx0, hy + s * cd, cx1, hy + s * cd)
        cw = cx0 if left else cx1
        wall(cw, hy, cw, hy + s * cd)
        opening(fw, (cx0 + cx1) / 2, hy + s * cd, "DG-BIFOLD" if cx1 - cx0 >= 6.2 else "DG-WD-2468", swing=((cx0 + cx1) / 2, hy + s * 9))
        dx = x0 + 1.95 if left else x1 - 1.95
        opening(hallw, dx, hy, "D-WD-2868", swing=(dx, hy + s * 3), toward=(x0 if left else x1, hy))
        room(name, (x0 + x1) / 2, (hy + s * cd + oy) / 2, "bed", key)
        room("Closet", (cx0 + cx1) / 2, hy + s * cd / 2, "bed", "closet")
        k = max(1, math.ceil((w - .3) * (abs(oy - hy) - 2.6) * LIGHT * 1.08 / 12))
        for i in range(k):
            opening(extw, x0 + w * (i + .5) / k if k > 1 else (x0 + x1) / 2, oy, "DG-N-3050", "window")

    names = {}
    order = [(b, i) for i, b in enumerate(c["A"]) if b["k"] == "bed"] + [(b, i) for i, b in enumerate(c["B"]) if b["k"] == "bed"]
    for q, (b, i) in enumerate(order):
        names[id(b)] = f"Bedroom {q + 2}"
    lx = None
    for i, b in enumerate(c["A"]):
        x0, x1 = XA[i], XA[i + 1]
        if i:
            wall(x0, hall_a, x0, out_a)
        xm, ym = (x0 + x1) / 2, (hall_a + out_a) / 2
        if b["k"] in ("bed", "den"):
            bedroom(names.get(id(b), "Den"), b["k"], x0, x1 if i + 1 < len(c["A"]) else x1 - ho, wa_, hall_a, out_a, sa, ext_a, xe - .2)
        elif b["k"] == "laundry":
            lx = (x0, x1)
            opening(wa_, xm, hall_a, "D-WD-2868", swing=(xm, hall_a + sa * 3), toward=(x1, hall_a))
            room("Laundry", xm, ym, "wet", "laundry")
            far = out_a - sa * (te / 2)
            item("DG-WASH", x0 + TI / 2 + 1.35, far - sa * 1.55, 0 if sa > 0 else 180)
            item("DG-DRY", x0 + TI / 2 + 1.35, far - sa * 4.0, 0 if sa > 0 else 180)
            if not cellar:
                item("I-WH", x1 - TI / 2 - 1.15, far - sa * 1.15)
                item("DG-AHU", x1 - TI / 2 - 1.05, far - sa * 3.4)
                item("DG-PANEL", x0 + TI / 2 + .22, hall_a + sa * 4.2, 90)
        else:                                                         # a third bath: tub across the end, one wall of plumbing
            opening(wa_, xm, hall_a, "DG-WD-2468", swing=(xm, hall_a + sa * 3), toward=(x0, hall_a))
            room("Bath 3", xm, ym, "wet", "bath")
            far = out_a - sa * (te / 2)
            item("DG-TUB", xm, far - sa * 1.35)
            item("I-WC", x1 - TI / 2 - 1.25, far - sa * 4.6, 270)
            item("I-LAV", x1 - TI / 2 - .8, far - sa * 7.4 if ya1 - ya0 > 11 else far - sa * 7.0, 270)
            opening(ext_a, xm, out_a, "DG-N-2020", "window")
    for i, b in enumerate(c["B"]):
        x0, x1 = XB[i], XB[i + 1]
        if b["k"] == "bed1":
            x1 -= ho
            dx = x0 + 2.0
            opening(wb_, dx, hall_b, "D-WD-2868", swing=(dx, hall_b + sb * 3), toward=(x0, hall_b))
            room("Primary bedroom", (x0 + x1) / 2, (hall_b + out_b) / 2, "bed", "bed1")
            opening(wb_, (xe + W1) / 2, hall_b, "D-WD-2868", swing=((xe + W1) / 2, hall_b + sb * 3), toward=(W1, hall_b))
            room("Closet 1", (xe + W1) / 2, (y1 + y2) / 2, "bed", "closet1")
            w = x1 - x0
            for f in (.5,) if w * abs(out_b - hall_b) * LIGHT < 23.5 else (.28, .72):
                opening(ext_b, x0 + w * f, out_b, "DG-N-3050", "window")
            opening(walls["right"], W1 - ho, (hall_b + out_b) / 2 + sb * 1.0, "DG-N-3050", "window")
        elif b["k"] == "bed":
            if i:
                wall(x0, hall_b, x0, out_b)
            bedroom(names[id(b)], "bed", x0, x1, wb_, hall_b, out_b, sb, ext_b, xe)
        else:                                                         # two baths back to back, or a bath and a closet
            if i:
                wall(x0, hall_b, x0, out_b)
            side = wall(x1, hall_b, x1, out_b)
            deep = abs(out_b - hall_b)
            hb = max(5.9, min(6.5, deep / 2))                         # the hall bath's depth between wall centers
            ym = hall_b + sb * hb
            mid = wall(x0, ym, x1, ym)
            two = brief["baths"] >= 2
            # hall bath: tub across the left end, water closet and basin on the shared wall
            opening(wb_, x1 - 1.9, hall_b, "DG-WD-2468", swing=(x1 - 1.9, hall_b + sb * 3), toward=(x1, hall_b))
            room("Bath 2" if two else "Bath", (x0 + x1) / 2, (hall_b + ym) / 2, "wet", "bath")
            face = ym - sb * TI / 2
            item("DG-TUB", x0 + TI / 2 + 1.34, (hall_b + ym) / 2, 90)
            item("I-WC", x0 + TI / 2 + 2.67 + 1.35, face - sb * 1.2, 0 if sb > 0 else 180)
            item("I-LAV", x1 - TI / 2 - 1.75, face - sb * .76, 0 if sb > 0 else 180, w=2.5)
            yy = (ym + out_b) / 2
            inn = out_b - sb * te / 2
            if two:
                opening(side, x1, inn - sb * 1.6, "DG-WD-2468", swing=(x1 + 3, inn - sb * 1.6) if deep - hb < 5.4 else (x1 - 3, inn - sb * 1.6), toward=(x1, inn))
                room("Bath 1", (x0 + x1) / 2, yy, "wet", "bath")
                face = ym + sb * TI / 2
                if abs(inn - face) >= 5:
                    item("DG-SHOWER", x0 + TI / 2 + 1.34, (inn + face) / 2, 90)
                else:
                    item("I-SHOWER", x0 + TI / 2 + 1.55, (inn + face) / 2)
                item("I-WC", x0 + TI / 2 + 2.67 + 1.35, face + sb * 1.2, 180 if sb > 0 else 0)
                item("I-LAV", x1 - TI / 2 - 1.75, face + sb * .76, 180 if sb > 0 else 0, w=2.5)
                opening(ext_b, x0 + 4.6, out_b, "DG-N-2020", "window")
            else:
                opening(side, x1, yy, "D-WD-2868", swing=(x1 + 3, yy), toward=(x1, inn))
                room("Closet 2", (x0 + x1) / 2, yy, "bed", "closet1")
    # living room at the street, kitchen behind it
    lw = bool(G or cellar)                                            # an inside wall on the left of the living side
    room("Living room", P / 2, ysplit / 2, "dry", "living")
    ex = P - 3.0
    opening(walls["front"], ex, ho, "DG-ENTRY", swing=(ex, 5), toward=(P, ho))
    span = ex - 2.2 - (1 if lw else 1.2)
    k = max(3 if span >= 10 else 2, min(math.ceil(P * ysplit * LIGHT * 1.04 / 12) - (not lw), int(span / 3.9)))      # enough glass for its floor
    for i in range(k):
        opening(walls["front"], (1 if lw else 1.2) + span * (i + .5) / k, ho, "DG-N-3050", "window")
    if not lw:
        opening(walls["left"], ho, ysplit * .45, "DG-N-3050", "window")
    room("Kitchen and dining", P / 2, (ysplit + D) / 2, "dry", "kitchen")
    kitchen(item, opening, walls, P, lw, D, ysplit, te, TI / 2 if lw else te)
    yg = ysplit + 2.1                                                 # the door from the kitchen to the garage, or to the hall by the stair
    if cellar:
        yt = ysplit - .1                                              # the head of the stair, under the kitchen door
        f0 = yt - U.RUN0
        h0 = f0 + (((U.WALL0 - 6.75) / (U.DOWN / U.RISERS0)) - 1) * U.TREAD      # the floor opens where 6'-9" is left over the nosings
        s0, s1 = -TI / 2 - U.STAIR, -TI / 2
        under = add("stair", "DG-S-BASE", level="L0", p=[(s0 + s1) / 2, f0], dir=90, risers=U.RISERS0, guard="none")
        add("railing", "H-WOOD", level="L0", stair=under["id"], side="right" if not brief["mirror"] else "left")
        head = wall(H0 + ho, yt + TI / 2, 0, yt + TI / 2)
        wall(H0 + ho, h0 - TI / 2, 0, h0 - TI / 2)
        opening(head, (s0 + s1) / 2, yt + TI / 2, "D-WD-2868", swing=((s0 + s1) / 2, yt + 3), toward=(0, yt))
        room("Basement stair", (s0 + s1) / 2, (h0 + yt) / 2, "dry", "stair")
        opening(gw, 0, h0 / 2 + te / 2, "DG-WD-2468", swing=(3, h0 / 2), toward=(0, 0))
        room("Closet", (s0 + s1) / 2, h0 / 2, "bed", "closet")
        yg = yt + TI + 1.95
        opening(gw, 0, yg, "DG-OPEN3")
        room("Back hall", (s0 + s1) / 2, (yt + D) / 2 + 1, "dry", "hall")
    if G:
        gx = W0 + G / 2
        room("Garage", gx, D / 2, "garage", "garage", **({"height": round(PLATE - low, 4)} if cellar else {}))
        if cellar:
            yd = min(yt + 4.9, D - te - 1.8)                          # past the swing of the stair door
            opening(walls["left"], H0 + ho, yd, "DG-ENTRY", swing=(H0 + 3, yd), toward=(H0, D))
            add("stair", "DG-S-GAR", level="L1", p=[H0 - 2 * U.TREAD, yd], dir=180 if brief["mirror"] else 0, risers=2, height=U.APRON, offset=low, guard="none")
        else:
            opening(gw, 0, yg, "DG-ENTRY", swing=(-3, yg), toward=(0, ysplit))
        opening((gar or walls)["front"], gx, ho, "DG-OH-1607" if G > 18 else "DG-OH-0907", sill=low or None)
        if not (cellar and brief["walkout"]):                         # there the back of the garage stands over the low ground
            opening((gar or walls)["rear"], W0 + 3, D - ho, "DG-ENTRY", swing=(W0 + 3, D - 5), toward=(W0, D), sill=low or None)
    # floor, foundation, roof
    box = [[W0, 0], [W1, 0], [W1, D], [W0, D]]
    q = 4 / 12                                                        # the 8 in stem wall lines up with the outside face
    foot = lambda a, b, z, h=2.0: (add("footing", "G-STRIP24", level="L1", a=a, b=b, offset=r3(z)), add("wall", "W-CONC8", level="L1", a=a, b=b, base=r3(z), height=r3(h)))
    if cellar:
        layers = lib[ext]["layers"]
        f = sum(t["t"] for t in layers[:next(j for j, t in enumerate(layers) if "stud" in t["name"].lower())]) / 12      # to the face of the studs
        add("floor", "DG-F-WOOD", level="L1", poly=[[H0 + f, f], [W1 - f, f], [W1 - f, D - f], [H0 + f, D - f]], holes=[[(s0, h0), (s1, h0), (s1, yt), (s0, yt)]])
        v = dict(x0=H0, x1=W1, dd=D, te=te, ext=ext, two=False, f0=f0, yt=yt, deck=P - 2.4)
        U.build(add, opening, lambda lv, name, x, y, fin, key, **kw: room(name, x, y, fin, key, level=lv, **kw), lambda lv, typ, x, y, rot=0, **kw: item(typ, x, y, rot, level=lv, **kw), brief, v)
        U.outside(add, brief, v, ex, P - 2.4)
        if G:
            add("floor", "F-SOG6", level="L1", poly=[[W0, 0], [H0, 0], [H0, D], [W0, D]], offset=low)
            for i, (a, b) in enumerate((((H0, q), (W0 + q, q)), ((W0 + q, q), (W0 + q, D - q)), ((W0 + q, D - q), (H0, D - q)))):
                z = -U.ground(D, D) - 2.5 if brief["walkout"] and not brief["held"] and i else low - 2.5      # beside a walk-out the ground falls away from the garage too
                foot(a, b, z, low - .5 - z)
    else:
        add("floor", "F-SOG6", level="L1", poly=box, follow="L1")
        base = [(W0 + q, q), (W1 - q, q), (W1 - q, D - q), (W0 + q, D - q)]
        for i in range(4):
            foot(base[i], base[(i + 1) % 4], -2.5)
    rf = add("roof", roof_type(brief), level="L2", poly=box, follow=None if gar else "L1", overhang=1.5, shape=brief["roof"], pitch=brief["pitch"])
    for w in [*walls.values(), *gar.values()]:
        w["roof"] = rf["id"]
    m["els"] = els
    electric(m, brief)
    drawmep.add(m, gas=brief.get("heat") == "gas", heads=brief.get("sprinklers"))
    drawsite.add(m, brief, DrawError)
    number(m)
    m = bim.clean(m)
    bim.follow(m)
    info = {"brief": brief, "options": options, "tried": tried, "features": c["f"], "size": [round(W1 - W0, 2), round(D, 2)], "heated": round((SW + P + L) * D), "basement": round((SW + P + L) * D) if cellar else 0, "finish": brief["finish"], "garage": round(G * D),
            "keys": {e["id"]: r["key"] for e, r in zip([e for e in els if e["kind"] == "room"], rooms)}, "want": {k: round(v, 1) for k, v in want.items()}}
    return m, info


def kitchen(item, opening, walls, P, G, D, ysplit, te, x_i):
    """Cabinets, sink, range, refrigerator and the back door of a kitchen in the back left corner of a floor: 0 to P across,
    ysplit to D deep. G: a garage stands to its left. x_i: the inside face of its left wall."""
    in_r = D - te                                                     # inside face of the rear wall
    dx = P - 2.4                                                      # the back door, clear of the hall side wall
    avail = in_r - 2.1 - ysplit - (3.9 if G else .3)                  # wall for the side leg, past the garage door
    ref_rear = avail < 6.2                                            # no room for the refrigerator on the side: it ends the rear run
    run = min(P * .66, 13.0, dx - 1.9 - x_i - (3.1 if ref_rear else 0))
    sink = x_i + max(2.1 + 2.6, run - 5.0)
    item("I-CASE", x_i + run / 2, in_r - 1.05, 0, w=round(float(run), 4))
    item("I-SINK", sink, in_r - 1.0)
    item("DG-DW", sink + 2.2, in_r - 1.03)
    opening(walls["rear"], sink, D - te / 2, "DG-N-5036", "window")
    if ref_rear:
        item("DG-REF", x_i + run + 1.55, in_r - 1.2)
    if not G and ref_rear:
        opening(walls["left"], te / 2, ysplit + 2.6, "DG-N-3050", "window")
    leg = max(3.0, min(avail - (0 if ref_rear else 3.2), 7.0))
    if not G:
        leg = min(leg, 5.0)
    y_leg = in_r - 2.1 - leg
    item("I-CASE", x_i + 1.05, in_r - 2.1 - leg / 2, 90, w=round(float(leg), 4))
    item("DG-RANGE", x_i + 1.05, in_r - 2.1 - max(1.3, min(leg - 1.4, 2.4)), 90)
    if not ref_rear:
        item("DG-REF", x_i + 1.2, y_leg - 1.6, 90)
    opening(walls["rear"], dx, D - te / 2, "DG-BACK", swing=(dx, D - 5), toward=(P, D))
    short = (P - x_i) * (in_r - ysplit) * LIGHT * 1.02 - 26.4 - (12 if not G and ref_rear else 0)      # glass still missing past the sink window and the back door
    if short > 0:                                                     # a window for the table: beside the back door, else on the side wall
        a_, b_ = x_i + run + (3.1 if ref_rear else 0), dx - 1.9
        if b_ - a_ >= 3.6:
            opening(walls["rear"], (a_ + b_) / 2, D - te / 2, "DG-N-3050", "window")
        elif not G and not ref_rear and y_leg - 3.2 - ysplit > 4.2:
            opening(walls["left"], te / 2, (ysplit + y_leg - 3.2) / 2, "DG-N-3050", "window")
    yr = in_r - 2.1 - max(1.3, min(leg - 1.4, 2.4))
    for a_, b_ in ((x_i, sink - 2.75), (sink + 2.75, x_i + run)):     # wall cabinets each side of the window over the sink
        if b_ - a_ >= 1.5:
            item("I-H-WALL", (a_ + b_) / 2, in_r - .5, 0, w=round(float(b_ - a_), 4))
    for a_, b_ in ((y_leg, yr - 1.4), (yr + 1.4, in_r - 1.0)):        # and each side of the hood over the range
        if b_ - a_ >= 1.5:
            item("I-H-WALL", x_i + .5, (a_ + b_) / 2, 90, w=round(float(b_ - a_), 4))


def number(m):
    """Door numbers in the order they are reached from the front door, and one window letter for each size."""
    T = bim.types_of(m)
    E = {e["id"]: e for e in m["els"]}

    def at(e):
        w = E[e["host"]]
        L = math.dist(w["a"], w["b"])
        return [w["a"][i] + (w["b"][i] - w["a"][i]) * e["at"] / L for i in (0, 1)]
    doors = [e for e in m["els"] if e["kind"] == "door"]
    start = next((at(e) for e in doors if e["type"] == "DG-ENTRY"), [0, 0])
    high = {l["id"]: l["elev"] for l in m["levels"]}
    for i, e in enumerate(sorted(doors, key=lambda e: (high[E[e["host"]]["level"]], T[e["type"]].get("leaf") == 0 and T[e["type"]]["w"] < 8, round(math.dist(at(e), start), 3)))):
        e["mark"] = f"{i + 1:02d}"
    kinds = {}
    for e in m["els"]:
        if e["kind"] == "window":
            kinds.setdefault(e["type"], []).append(e)
    for i, t in enumerate(sorted(kinds, key=lambda t: -T[t]["w"] * T[t]["h"])):
        for e in kinds[t]:
            e["mark"] = "ABCDEFGHJK"[i]
    for j, l in enumerate(sorted(m["levels"], key=lambda l: l["elev"]), -1 if min(high.values()) < -4 else 0):      # a basement counts from 001
        for i, e in enumerate(x for x in m["els"] if x["kind"] == "room" and x["level"] == l["id"]):
            e["number"] = f"{100 * (j + 1) + 1 + i:03d}"


# ---------------------------------------------------------------- outlets, lights and alarms
def electric(m, brief):
    """Receptacles, switches, lights and alarms placed by rule: no point along a wall more than 6 ft from a receptacle, 2 ft at
    kitchen counters, one by each basin, a switch inside each door, alarms in and outside the bedrooms."""
    c = bim.clean(m)
    sol = bim.solve(c, geometry=False)
    T = bim.types_of(c)
    E = {e["id"]: e for e in c["els"]}
    n = [0]

    here = ["L1"]

    def item(typ, p, rot=0, **kw):
        n[0] += 1
        m["els"].append({"id": f"q{n[0]}", "kind": "item", "type": typ, "level": here[0], "p": [round(p[0], 3), round(p[1], 3)], "rot": round(rot, 1), **kw})

    def under(level, p, poly):
        """The point, or the nearest one with a ceiling over it where the stair opening of the floor above takes the ceiling away."""
        lv = [q["id"] for q in c["levels"]]
        up = lv[lv.index(level) + 1] if level in lv[:-1] else None
        for h in [h for e in c["els"] if e["kind"] == "floor" and e["level"] == up for h in e.get("holes") or []]:
            x0, y0, x1, y1 = min(q[0] for q in h), min(q[1] for q in h), max(q[0] for q in h), max(q[1] for q in h)
            if x0 - .6 < p[0] < x1 + .6 and y0 - .6 < p[1] < y1 + .6:
                to = [(x0 - 1.2, p[1]), (x1 + 1.2, p[1]), (p[0], y0 - 1.2), (p[0], y1 + 1.2)]
                to = [q for q in to if all(bim.G.inside((q[0] + a, q[1] + b), poly) for a in (-.7, .7) for b in (-.7, .7))]
                return min(to, key=lambda q: math.dist(p, q)) if to else p
        return p
    turns = any(e["kind"] == "stair" and e.get("type") == "DG-S-BASE" and e.get("shape") == "U" for e in c["els"])
    every = [(e, sol["els"][e["id"]]) for e in c["els"] if e["kind"] == "item"]
    for s in sol["spaces"]:
        if not s["room"]:
            continue
        here[0] = s["level"]
        items = [q for q in every if q[0]["level"] == s["level"]]
        name = E[s["room"]]["name"]
        wet = name.startswith(("Bath", "Half bath", "Basement bath"))
        hall = name in ("Hall", "Stair hall")
        rough = name in ("Garage", "Basement", "Mechanical and storage", "Storage")
        deep = s["level"] == "L0" and not rough                       # a finished room under the first floor: its ceiling is lower
        poly = s["poly"]
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        gaps = []
        for o in s["open"]:
            pl = sol["els"][o].get("plan")
            if pl:
                gaps.append((pl["c"], pl["w"], sol["els"][o]))
        doors = [g for g in gaps if g[2]["kind"] == "door"]
        tall = [r["plan"]["poly"] for e, r in items if e["type"] in ("DG-REF", "DG-TUB", "DG-SHOWER", "I-SHOWER", "I-CASE", "I-WC", "I-LAV", "DG-AHU", "I-WH", "DG-WASH", "DG-DRY")]
        shut = name == "Stair hall" and any(e.get("name") == "Basement stair" and e["level"] == s["level"] for e in c["els"])      # a stair with a wall beside it
        if rough or shut or deep:
            tall += [r["plan"]["poly"] for r in sol["els"].values() if r["kind"] == "stair" and r["level"] == s["level"]]
        # wall runs between door openings
        k = len(poly)
        for i in range(k):
            a, b = poly[i], poly[(i + 1) % k]
            LL = math.dist(a, b)
            if LL < 2 or wet or name.startswith(("Closet", "Laundry", "Utility", "Basement stair")):
                continue
            u = ((b[0] - a[0]) / LL, (b[1] - a[1]) / LL)
            nrm = (-u[1], u[0])
            cut = []
            for g, w, r in doors:
                t = (g[0] - a[0]) * u[0] + (g[1] - a[1]) * u[1]
                off = abs((g[0] - a[0]) * nrm[0] + (g[1] - a[1]) * nrm[1])
                if off < .7 and -.1 < t < LL + .1:
                    cut.append((t - w / 2 - .25, t + w / 2 + .25))
            for q in tall:                                            # behind cabinets and fixtures is not usable wall
                ts = [(p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1] for p in q]
                os_ = [(p[0] - a[0]) * nrm[0] + (p[1] - a[1]) * nrm[1] for p in q]
                if min(os_) < .6 and max(os_) > 0 and max(ts) > 0 and min(ts) < LL:
                    cut.append((min(ts), max(ts)))
            runs, x = [], 0.0
            for s0, s1 in sorted(cut):
                if s0 - x > 2:
                    runs.append((x, s0))
                x = max(x, s1)
            if LL - x > 2:
                runs.append((x, LL))
            for s0, s1 in runs:
                q = max(1, math.ceil((s1 - s0) / (24 if rough else 12)))
                for j in range(q):
                    t = s0 + (s1 - s0) * (j + .5) / q
                    item("DG-GFCI" if rough else "DG-RECEP", (a[0] + u[0] * t + nrm[0] * .1, a[1] + u[1] * t + nrm[1] * .1), math.degrees(math.atan2(u[1], u[0])))
        if name.startswith("Kitchen"):
            for e, r in items:
                if e["type"] != "I-CASE":
                    continue
                w, rot = e["w"], math.radians(e.get("rot") or 0)
                u = (math.cos(rot), math.sin(rot))
                # along the wall side of the cabinets, clear of the range
                nr = min(((-u[1], u[0]), (u[1], -u[0])), key=lambda d: min(abs(e["p"][0] + d[0] * 1.05 - x) for x in (min(xs), max(xs))) if abs(d[0]) > .5 else min(abs(e["p"][1] + d[1] * 1.05 - y) for y in (min(ys), max(ys))))
                q = max(1, math.ceil(w / 4))
                for j in range(q):
                    t = -w / 2 + w * (j + .5) / q
                    p = (e["p"][0] + u[0] * t + nr[0] * .95, e["p"][1] + u[1] * t + nr[1] * .95)
                    if all(math.dist(p, x["p"]) > 1.4 for x, _ in items if x["type"] in ("DG-RANGE", "I-SINK")):
                        item("DG-GFCI", p, e.get("rot") or 0)
        for e, r in items:
            if e["type"] == "I-LAV" and bim.G.inside(e["p"], poly):
                d = -1 if e["p"][0] < (min(xs) + max(xs)) / 2 else 1
                into = lambda v, V: max(min(V) + .1, min(max(V) - .1, v))      # on the wall of this room, not through it
                item("DG-GFCI", (into(e["p"][0] + (d * 1.45 if abs((e.get("rot") or 0) % 180) < 1 else 0), xs), into(e["p"][1] + (0 if abs((e.get("rot") or 0) % 180) < 1 else 1.3), ys)), e.get("rot") or 0)
                item("DG-WLIGHT", e["p"], e.get("rot") or 0)
        # ceiling lights on a grid no wider than 10 ft, in the largest part of the room
        ctr = E[s["room"]]["p"]
        w, d = max(xs) - min(xs), max(ys) - min(ys)
        nx, ny = (max(1, round(w / 9)), max(1, round(d / 9))) if name in ("Living room", "Kitchen and dining", "Family room", "Garage", "Hall", "Stair hall", "Basement", "Recreation room", "Mechanical and storage", "Bonus room", "Study") else (1, 1)
        if name.startswith("Closet") and max(w, d) > 5.5:             # beside the name on the plan, not under it
            ctr = (ctr[0] + 1.9, ctr[1]) if w > d else (ctr[0], ctr[1] + 1.4)
        for i in range(nx):
            for j in range(ny):
                p = (min(xs) + w * (i + .5) / nx, min(ys) + d * (j + .5) / ny) if nx * ny > 1 else ctr
                if shut:                                              # over the walk, not over that wall
                    p = (ctr[0], p[1])
                p = under(s["level"], p, poly)
                if bim.G.inside(p, poly):
                    item("DG-LIGHT", p, **({"z": 7.7} if deep else {"z": 6.2} if name == "Basement stair" and turns else {}))       # under the flight above
        if wet:
            item("DG-FAN", (ctr[0] + 1.6, ctr[1]), **({"z": 7.6} if deep else {}))
        if name.startswith(("Bedroom", "Primary", "Basement bedroom")):
            item("DG-SMOKE", (ctr[0], ctr[1] + 2.4), **({"z": 7.8} if deep else {}))
        if hall or name in ("Basement", "Recreation room"):
            item("DG-SMCO", under(s["level"], (ctr[0], ctr[1] - 3.2) if shut else (ctr[0] + 1.8, ctr[1]), poly), **({"z": 7.8} if deep else {}))
        # a switch inside each door, on the latch side
        put = []
        for g, w, r in doors:
            if name.startswith("Closet") and doors[0][2] is not r:
                continue
            pl = r["plan"]
            u = pl["u"]
            inn = min(((-u[1], u[0]), (u[1], -u[0])), key=lambda v: 0 if bim.G.inside((g[0] + v[0] * .9, g[1] + v[1] * .9), poly) else 1)
            hinge = -1 if pl["flip"] & 2 == 0 else 1
            for side in (-hinge, hinge):
                p = (g[0] + u[0] * side * (w / 2 + .55) + inn[0] * (pl["t"] / 2 + .1), g[1] + u[1] * side * (w / 2 + .55) + inn[1] * (pl["t"] / 2 + .1))
                if bim.G.inside((p[0] + inn[0] * .1, p[1] + inn[1] * .1), poly):
                    if (not hall and pl["leaf"] or hall and pl["leaf"] == 0) and all(math.dist(p, q) > .8 for q in put):
                        put.append(p)
                        item("DG-SW", p, math.degrees(math.atan2(u[1], u[0])))
                    break
        # a room with none yet: by its widest opening, or beside the door on the other side where the room is too narrow
        for g, w, r in sorted(doors, key=lambda q: -q[1]) if not put else []:
            pl = r["plan"]
            u = pl["u"]
            inn = min(((-u[1], u[0]), (u[1], -u[0])), key=lambda v: 0 if bim.G.inside((g[0] + v[0] * .9, g[1] + v[1] * .9), poly) else 1)
            for v, rooms in ((inn, [poly]), ((-inn[0], -inn[1]), [t["poly"] for t in sol["spaces"] if t["level"] == s["level"]])):
                p = next((p for side in (1, -1) for p in [(g[0] + u[0] * side * (w / 2 + .55) + v[0] * (pl["t"] / 2 + .1), g[1] + u[1] * side * (w / 2 + .55) + v[1] * (pl["t"] / 2 + .1))] if any(bim.G.inside((p[0] + v[0] * .1, p[1] + v[1] * .1), q) for q in rooms)), None)
                if p:
                    put.append(p)
                    item("DG-SW", p, math.degrees(math.atan2(u[1], u[0])), **({} if v is inn else {"mark": drawmep.BESIDE}))
                    break
            if put:
                break
    here[0] = "L1"
    # outside: a weatherproof receptacle and a light at the front and back doors
    for e in c["els"]:
        if e["kind"] == "door" and e["type"] in ("DG-ENTRY", "DG-BACK", "D-AL-3070", "DG-PATIO"):
            pl = sol["els"][e["id"]]["plan"]
            u, g, side = pl["u"], pl["c"], pl["w"] / 2 + .6
            for v in ((-u[1], u[0]), (u[1], -u[0])):
                q = (g[0] + v[0] * 1.2, g[1] + v[1] * 1.2)
                here[0] = sol["els"][e["id"]]["level"]
                if not any(bim.G.inside(q, s["poly"]) for s in sol["spaces"]):
                    item("DG-WLIGHT", (g[0] + u[0] * side + v[0] * (pl["t"] / 2 + .2), g[1] + u[1] * side + v[1] * (pl["t"] / 2 + .2)), math.degrees(math.atan2(u[1], u[0])))
                    if e["type"] != "DG-ENTRY" or g[1] < 1:
                        item("DG-GFCI", (g[0] - u[0] * (side + .2) + v[0] * (pl["t"] / 2 + .1), g[1] - u[1] * (side + .2) + v[1] * (pl["t"] / 2 + .1)), math.degrees(math.atan2(u[1], u[0])))
                    break
    here[0] = "L1"


# ---------------------------------------------------------------- checks
def headroom(m, sol, stair):
    """The least height over the nosings of a straight stair, under the edge of the floor above; None when no floor stands over it."""
    r = sol["els"][stair]
    a, b = r["plan"]["arrow"][0], r["plan"]["arrow"][-1]
    d = math.dist(a, b)
    if d < 1:
        return None
    u = [(b[k] - a[k]) / d for k in (0, 1)]
    T, rise = r["q"]["tread_in"] / 12, r["q"]["riser_in"] / 12
    run = (r["q"]["risers"] - 1) * T
    foot = [a[k] - u[k] * min(.4, run / 2) for k in (0, 1)]           # the arrow starts a little past the first riser
    top, least = r["z"][0] + r["q"]["height"], None
    for i, f in sol["els"].items():
        if f["kind"] != "floor" or not r["z"][0] + 3 < f["z"][0] < top:
            continue
        for j in range(int(run / .05) + 1):
            x = j * .05
            q = [foot[k] + u[k] * x for k in (0, 1)]
            if bim.G.inside(q, f["plan"]["poly"]) and not any(bim.G.inside(q, h) for h in f["plan"]["holes"]):
                h = f["z"][0] - r["z"][0] - (x / T + 1) * rise
                if x < run - .1:
                    least = h if least is None else min(least, h)
    return least


def checks(m, sol=None, brief=None):
    """What the drawings are checked against before they are shown: [(ok, text)]. Common one-family code figures, not the
    code in force where the house will stand."""
    sol = sol or bim.solve(m, geometry=False)
    if fitout.is_fitout(m):
        return fitout.checks(m, sol, bool((brief or {}).get("sprinklers")))
    E, T = {e["id"]: e for e in m["els"]}, bim.types_of(m)
    out = []
    for w in sol["warnings"]:
        out.append([False, w["text"]])
    for s in sol["spaces"]:
        if not s["room"]:
            if s["area"] > 6:
                out.append([False, f"A closed space of {s['area']:.0f} SF has no room name."])
            continue
        nm = E[s["room"]]["name"]
        win = [E[o] for o in s["open"] if E[o]["kind"] == "window"]
        size = lambda e: (e.get("w") or T[e["type"]]["w"], e.get("h") or T[e["type"]]["h"], e["sill"] if e.get("sill") is not None else T[e["type"]].get("sill") or 0)
        live = re.search(r"bed|living|kitchen|den\b|family|bonus|study", nm, re.I)
        if live:
            if s["area"] < MIN_ROOM:
                out.append([False, f"{nm} is {s['area']:.0f} SF, under {MIN_ROOM} SF."])
            xs, ys = [p[0] for p in s["poly"]], [p[1] for p in s["poly"]]
            if min(max(xs) - min(xs), max(ys) - min(ys)) < MIN_SIDE:
                out.append([False, f"{nm} is narrower than 7 ft."])
            glass = sum(size(e)[0] * size(e)[1] * .8 for e in win) + sum(T[E[o]["type"]]["w"] * T[E[o]["type"]]["h"] * .62 for o in s["open"] if E[o]["kind"] == "door" and T[E[o]["type"]].get("glass"))
            if glass < LIGHT * s["area"]:
                out.append([False, f"{nm} has about {glass:.0f} SF of glass; 8% of its floor is {LIGHT * s['area']:.0f} SF."])
            else:
                out.append([True, f"{nm}: {s['area']:.0f} SF, about {glass:.0f} SF of glass against {LIGHT * s['area']:.0f} SF."])
        if re.search(r"bed", nm, re.I):
            good = [e for e in win if size(e)[2] <= EGRESS_SILL and (size(e)[0] - .3) * (size(e)[1] - .3 if "asement" in T[e["type"]]["name"] else size(e)[1] / 2 - .2) >= EGRESS_SF]
            out.append([bool(good), f"{nm} has {'a' if good else 'no'} window large and low enough to get out of ({EGRESS_SF} SF clear, sill 44 in at most)."])
        if nm == "Basement" or nm == "Recreation room" and not any(e.get("name") == "Basement bedroom" for e in m["els"]):
            good = [e for e in win if size(e)[2] <= EGRESS_SILL and (size(e)[0] - .3) * (size(e)[1] - .3) >= EGRESS_SF] + [o for o in s["open"] if E[o]["type"] == "DG-PATIO"]
            out.append([bool(good), f"The basement has {'a' if good else 'no'} window or outside door large and low enough to get out of ({EGRESS_SF} SF clear, sill 44 in at most)."])
        if not any(E[o]["kind"] == "door" for o in s["open"]) and nm != "Basement" or nm == "Basement" and not any(r["kind"] == "stair" and r["level"] == s["level"] for r in sol["els"].values()):
            out.append([False, f"{nm} has no {'stair' if nm == 'Basement' else 'door'}."])
    out += drawsite.checks(m, sol)
    import drawair
    import drawhomefire
    out += drawhomefire.checks(m, sol)
    if any(e["kind"] == "duct" for e in m["els"]):
        high = drawair.through_roof(m)
        out.append([not high, "Ducts and pipes in the attic stay under the roof." if not high else f"In the attic these reach the roof: {', '.join(high)}."])
    for i, r in sol["els"].items():                                   # the stair of a house
        if r["kind"] != "stair" or r["q"].get("winders") or not any(re.search("bedroom", e.get("name") or "", re.I) for e in m["els"]):
            continue
        q = r["q"]
        nm = "Stair" if r["type"] == "DG-S-HOUSE" else T[r["type"]]["name"].split(",")[0]
        out.append([q["riser_in"] <= 7.75 + 1e-6 and q["tread_in"] >= 10 - 1e-6 and q["width"] >= 3, f"{nm}: {q['risers']:g} risers of {q['riser_in']:.2f} in, treads {q['tread_in']:.1f} in, {q['width'] * 12:.0f} in wide (7.75 in at most, 10 in and 36 in at least)."])
        if r["q"]["flights"] > 1:                                     # one that turns: measured over every step and landing
            low = bim.bimstair.clearance(E[i], T[r["type"]], q["height"], r["z"][0], [(j, f["z"][0], f["plan"]["poly"], f["plan"].get("holes") or []) for j, f in sol["els"].items() if f["kind"] == "floor" and f["z"][0] > r["z"][0] + 3])
            clear = low and low[0]
        else:
            clear = headroom(m, sol, i)
        if clear is not None:
            out.append([clear >= 6.665, f"Headroom over the {nm.lower()} is {clear * 12:.0f} in where the floor above ends (80 in at least)."])
    # a way from the hall or living room to every bedroom and bath that does not pass through someone else's room
    by = {}
    for s in sol["spaces"]:
        for o in s["open"]:
            if E[o]["kind"] == "door":
                by.setdefault(o, []).append(s)
    name = lambda s: E[s["room"]]["name"] if s["room"] else ""
    through = lambda s: bool(re.search(r"hall|living|kitchen|family|den\b|foyer|entry|corridor|stair|lobby|passage|basement$|recreation|bonus", name(s), re.I))
    seen = [s for s in sol["spaces"] if through(s)][:1]
    joined = []                                                       # a stair joins the spaces at its foot and its head
    for i, r in sol["els"].items():
        if r["kind"] == "stair" and (r.get("plan") or {}).get("arrow"):
            lo_, hi_ = r["z"][0], r["z"][0] + r["q"]["height"]
            lv = {l["id"]: l["elev"] for l in m["levels"]}
            ends = []
            for z, a, b in ((lo_, r["plan"]["arrow"][0], r["plan"]["arrow"][1]), (hi_, r["plan"]["arrow"][-1], r["plan"]["arrow"][-2])):
                d = math.dist(a, b) or 1
                q = [a[k] + (a[k] - b[k]) / d * 1.4 for k in (0, 1)]
                ends.append(next((s for s in sol["spaces"] if abs(lv[s["level"]] - z) < 1 and bim.G.inside(q, s["poly"])), None))
            if None not in ends:
                joined.append(ends)
    if seen and any(re.search(r"bedroom", name(s), re.I) for s in sol["spaces"]):
        for s in seen:
            if through(s):
                seen += [t for t in [t for o in s["open"] for t in by.get(o, [])] + [t for q in joined if any(s is x for x in q) for t in q] if all(t is not q for q in seen)]
        for s in sol["spaces"]:
            if re.search(r"bedroom|^bath$|^bath 2|^bath 3|laundry|^basement|mechanical|recreation|bonus|study", name(s), re.I) and all(s is not q for q in seen):
                out.append([False, f"{name(s)} can only be reached through another bedroom, bath or closet."])
    return out
