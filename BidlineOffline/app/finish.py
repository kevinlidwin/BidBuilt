"""Finish the estimate: what a set of plans leaves unpriced, and starting quantities for it.

Reading a small set of plans prices what is drawn to measure: walls, siding, doors, counted symbols. The foundation, the
framing of the floors and the roof, the finishes and the mechanical trades are on the plans too, but as notes and room
names, so a total made of the measured lines alone looks like the price of the building and is not.

  missing(p)            the trades usual for this kind of building that have no priced line, so the total says what it lacks
  measured(p, kind)     the figures the rest is worked out from (floor area, outside wall, rooms...), each with where it came from
  lines(p, ...)         a line for each usual item: quantity, how it was worked out, today's price, and whether to tick it
  apply(p, ...)         puts the ticked lines in the takeoff, in place of the ones this page added before

Every rule here is an ordinary conceptual-estimating allowance written for BidLine, shown on the page in words, and every
figure can be typed over. A line whose item, or a stand-in for it, is already in the takeoff starts unticked."""
import datetime as dt
import math
import re

import docintel
import openings
import planfix
import trades
import woodwalls

KINDS = {"house": "House", "building": "Office, store or other small building", "shed": "Warehouse, shop or metal building", "fitout": "Fit-out inside an existing building"}
FORM = "finish"                       # trade_form of the lines this page adds, so it can replace them
BASEMENTS = {"slab": "Slab on grade", "crawl": "Crawl space", "basement": "Full basement"}

# The figures of the page: key, label, unit, the kinds that use it
FIGURES = [
    ("floor_sf", "Finished floor area, all floors", "SF", "house building shed fitout"),
    ("office_sf", "Offices, restrooms and break rooms inside it", "SF", "shed"),
    ("garage_sf", "Garage", "SF", "house"),
    ("ground_sf", "Building footprint, with the garage", "SF", "house building shed"),
    ("out_lf", "Outside wall at the ground", "LF", "house building shed"),
    ("floors", "Floors above ground", "", "house building shed"),
    ("rooms", "Rooms", "", "house building shed fitout"),
    ("room_lf", "Wall length round the rooms, both sides of inside walls", "LF", "house building shed fitout"),
    ("bedrooms", "Bedrooms", "", "house"),
    ("baths", "Full baths", "", "house"),
    ("half_baths", "Half baths", "", "house"),
    ("restrooms", "Restrooms", "", "building shed fitout"),
    ("wet_sf", "Floor area of baths, restrooms and laundry", "SF", "house building shed fitout"),
    ("soft_sf", "Floor area of bedrooms and closets", "SF", "house"),
    ("kitchens", "Kitchens or break rooms", "", "house building shed fitout"),
    ("windows", "Windows", "", "house building"),
    ("inside_doors", "Inside doors", "", "house building shed fitout"),
    ("pitch", "Roof rise in 12", "in", "house"),
    ("weeks", "Construction time", "weeks", "house building shed fitout"),
]
_LOT = {"GRADE-FINE", "TRENCH-UTIL", "WATER-SVC", "SAN-LATERAL", "PAVE-HMA", "CONC-WALK", "TOPSOIL-SEED"}
_GAS = ("HV-FURNACE", "PL-GAS", "PL-GASCONN")
_ALSO = {"HV-DIFF": ("HV-RESREG",), "PNT-WALL": ("PNT-HP", "PNT-CMU"), "PNT-WALL-RES": ("PNT-WALL", "PNT-HP", "PNT-CMU"), "WIN-VINYL": ("WIN-ALUM",), "WD-TRUSS": ("WD-RAFTER", "CFMF-TRUSS"), "ROOF-SHINGLE": ("ROOF-METAL", "ROOF-TPO", "ROOF-EPDM"),
         "ROOF-TPO": ("ROOF-PVC", "ROOF-EPDM", "ROOF-MODBIT", "ROOF-SHINGLE", "ROOF-METAL"), "CONC-SOG4": ("CONC-SOG",), "CONC-SOG": ("CONC-SOG4",), "CONC-FTG": ("CONC-PLACE",), "CONC-WALL": ("CONC-PLACE", "CMU-8", "CMU-12"),
         "FLR-LVT": ("FLR-WOOD", "FLR-LAM", "FLR-VCT"), "FLR-LAM": ("FLR-LVT", "FLR-WOOD", "FLR-VCT"), "FLR-BROADLOOM": ("FLR-CPT",), "FLR-CPT": ("FLR-BROADLOOM", "FLR-LVT", "FLR-VCT", "FLR-SHEET"), "CLG-ACT": ("CLG-ACT-HI", "CLG-GWB"),
         "HV-FURNACE": ("HV-HEATPUMP", "HV-RESBOILER", "HV-GSHP"), "HV-SPLIT": ("HV-HEATPUMP", "HV-MINISPLIT", "HV-RTU"), **{u: ("HV-RTU", "HV-RTU3", "HV-RTU10", "HV-RTU25", "HV-SPLIT", "HV-VRF", "HV-AHU", "HV-HEATPUMP", "HV-GSHP", "HV-WSHP", "HV-FCU", "HV-CHILLER") for u in ("HV-RTU", "HV-RTU3", "HV-RTU10", "HV-RTU25")},
         "RF-GUT-K6": ("GUTTER",), "HV-EF-CEIL": ("HV-EF", "HV-EF-INLINE"), "HV-EF": ("HV-EF-CEIL", "HV-EF-INLINE"), "PL-WC-TANK": ("PL-WC", "PL-WC-WALL"), "PL-WC": ("PL-WC-TANK", "PL-WC-WALL"), "WD-STAIR": ("STL-STAIR", "PC-STAIR", "CONC-PLACE"), "WD-RAIL": ("STL-GUARD", "RAIL-PIPE"), "PAVE-HMA": ("PAVE-CONC", "PAVERS", "PAVE-PERV"), "CONC-WALK": ("PAVERS",), "TOPSOIL-SEED": ("SOD", "LAND-HYDRO"),
         "WATER-SVC": ("WATER-PVC", "WATER-DI"), "SAN-LATERAL": ("SAN-PVC",),
         "LT-RES": ("LT-DOWN",), "LT-TROFFER": ("LT-LINEAR", "LT-DOWN", "LT-STRIP"), "EL-SERV-RES": ("EL-PANEL",), "EL-PANEL": ("EL-PANEL100", "EL-PANEL400", "EL-SWBD"), "PL-PEX": ("PL-DW", "PL-CU12", "PL-CU34"), "PL-DW": ("PL-PEX", "PL-CU12", "PL-CU34", "PL-CU1"),
         "PL-PVC3": ("PL-SAN", "PL-CI3", "PL-PVC4"), "PL-PVC2": ("PL-SAN", "PL-CI2"), "PL-SAN": ("PL-PVC3", "PL-CI3", "PL-PVC2", "PL-PVC4"), "PL-WH": ("PL-TANKLESS", "PL-HPWH", "PL-ELWH", "PL-WH-COMM"), "PL-LAV-RES": ("PL-LAV",),
         "STL-JOIST": ("STL-STRUCT", "WD-TRUSS", "CFMF-TRUSS"), "SF-ALUM": ("WIN-ALUM", "WIN-VINYL", "CURTAIN-WALL"), "FP-HEAD": ("FP-PEND-QR", "FP-CONCEAL", "FP-UPRIGHT", "FP-RESHEAD"),
         "DOOR-WD": ("DOOR-HM",), "DOOR-GARAGE": ("DOOR-OH-SECT",), "DOOR-RES": ("DOOR-WD", "DOOR-HM"), "DOOR-RES-EXT": ("DOOR-PATIO", "DOOR-HM", "DOOR-ALUM"), "PL-KSINK": ("PL-SINK", "PL-SINK2"), "CTOP-QUARTZ": ("CW-CTOP", "CTOP-GRANITE", "CTOP-LAM"), "WD-CAB": ("CW-PLAM",), "CW-PLAM": ("WD-CAB",), "WT-CER": (), "SP-TA": ("SP-GRAB",),
         "STL-DECK": ("PC-HOLLOWCORE", "CONC-SLAB-DECK", "WD-IJOIST")}
_ALSO.update({"HV-UH-GAS": ("HV-UH", "HV-INFRARED", "EL-UNITHTR", "HV-RTU", "HV-RTU3", "HV-RTU10", "HV-RTU25"), "LT-HIGHBAY": ("LT-STRIP", "LT-LINEAR"), "DOOR-OH-SECT": ("DOOR-OH-COIL",), "FLR-SEAL": ("FLR-EPOXY",),
              "STL-STAIR": ("CONC-PLACE", "PC-STAIR", "WD-STAIR"), **{c: ("ELEV-HYD", "ELEV-TRACTION", "ELEV-FREIGHT", "ELEV-RES") for c in ("ELEV-HYD", "ELEV-TRACTION", "ELEV-STOP")}})
for _c in ("STL-STRUCT", "STL-DECK", "ROOF-TPO", "ROOF-INS", "ROOF-COVER", "COPING"):      # a metal building's price holds its frame, roof and trim
    _ALSO[_c] = (*_ALSO.get(_c, ()), "PEMB")
for _c in ("CONC-FTG", "CONC-WALL"):
    _ALSO[_c] = (*_ALSO.get(_c, ()), "PEMB-FDN")


# What an existing building already has: on a remodel these start unticked and are not asked for
_THERE = {"31-earthwork", "03-concrete", "07-roofing", "32-paving", "32-landscape", "33-utilities", "05-metals"}
_THERE_ITEMS = {"WD-SILL", "WD-IJOIST", "WD-SUBFLOOR", "WD-TRUSS", "WD-SHEATH-ROOF", "WD-HARDWARE", "WD-STAIR", "WD-RAIL", "INS-BLOWN", "INS-FDN", "DAMPPROOF",
                "WIN-VINYL", "WD-WINTRIM", "SF-ALUM", "EL-SERV-RES", "DOOR-RES-EXT", "DOOR-GARAGE"}


# A remodel drawn in the building model says itself what is new, so there only the cost of running the job and what new work
# always brings along start ticked
_BRINGS = {"MISC-BLOCK", "PNT-DOOR"}
CREW_WEEK = 80          # labor hours: two people, 40 hours each. BidLine's assumption


def drawn_remodel(p):
    return not floor_sheets(p) and any(x.get("remodel") for x in (p.get("bim_sent") or {}).values())


def remodel(p):
    """The plans show walls that are already there (app/oldwalls.py marks the sheets)."""
    return any(s.get("remodel") for s in _live(p)) or drawn_remodel(p)


def kind_of(p):
    """The kind of building the page starts on: what was chosen, else a guess from the rooms and the framing."""
    k = (p.get("finish") or {}).get("kind")
    if k in KINDS:
        return k
    if drawn_remodel(p) and any(x.get("use") == "house" for x in p["bim_sent"].values()):       # new roofing on a house names no new room
        return "house"
    S = floor_sheets(p)
    names = " ".join(r.get("name") or "" for r in ([r for s in S for r in _rooms(s)] if S else [r for q in _model_parts(p) for r in q["rooms"]])).upper()
    if woodwalls.framing(p) == "wood" and not re.search(r"OFFICE|SALES|RECEPTION|CONFERENCE|WAITING|EXAM", names) or re.search(r"\bBEDROOM|\bBED\s*\d|PRIMARY|MASTER", names):
        return "house"
    if _shed_rooms([r for s in S for r in _rooms(s)] if S else [r for q in _model_parts(p) for r in q["rooms"]], p):
        return "shed"
    said = " ".join(re.sub(r"(?:BATH\w*|TOILET|RESTROOM|INTERIOR|CASEWORK|KITCHEN)\b[^/]*?(?:/\s*)?ELEVATIONS?", "", (s.get("title") or "").upper()) for s in _live(p))
    whole = any(x.get("bim") and str(x["code"]).startswith("ROOF-") for x in p.get("takeoff") or [])           # a model with a roof
    whole = whole or any(x.get("bim") not in (None, "", "model") and x["code"] in ("CONC-SOG", "CONC-SOG4", "CONC-SOG8", "CONC-ELEV", "CONC-FTG", "CONC-GRBEAM", "PC-HOLLOWCORE") for x in p.get("takeoff") or [])      # an opened building with floors or footings of its own
    if not S and not names and not said.strip():                        # nothing to read: the type picked for the project says it
        ty = (p.get("info") or {}).get("sub_type")
        return {"house": "house", "interior": "fitout", "industrial": "shed"}.get(ty, "building" if ty else "fitout")
    return "building" if whole or re.search(r"FOUNDATION|ROOF PLAN|ELEVATION|FOOTING", said) else "fitout"


_WORK = r"WAREHOUSE|HANGAR|\bSTORAGE\b|WORKSHOP|^(?:MACHINE |WOOD |METAL |REPAIR |AUTO |WELDING |PAINT |MAINTENANCE )?SHOP(?: FLOOR| AREA)?$|PRODUCTION|MANUFACTUR|\bBAYS?\b|\bBARN\b"
_DESK = r"OFFICE|RECEPTION|LOBBY|CONFERENCE|MEETING|BREAK|LUNCH|KITCHEN|TOILET|REST\s*ROOM|\bMEN\b|WOMEN|LOCKER|BATH|\bHALL|CORRIDOR|SHOWROOM|ENTRY|VESTIBULE|CLOSET|JANITOR"


def _shed_rooms(rooms, p):
    """Whether most of the floor is one place of work or storage; with no rooms named, whether the building model is a metal
    building or stands on tilt-up walls."""
    sf = [((r.get("name") or "").upper().strip(), float(r.get("sf") or 0)) for r in rooms]
    if sum(a for _, a in sf) > 0:
        return sum(a for n, a in sf if re.search(_WORK, n) and a > 0.2 * sum(b for _, b in sf)) > 0.6 * sum(a for _, a in sf)
    return any(x.get("bim") and x["code"] in ("PEMB", "PC-TILTUP") and float(x.get("qty") or 0) for x in p.get("takeoff") or [])


def _live(p):
    return [s for s in p.get("sheets") or [] if s.get("kind") == "drawing" and not s.get("superseded_by")]


def _rooms(s):
    return [r for r in (s.get("spaces") or {}).get("rooms") or [] if not r.get("repeat_of")]


def floor_sheets(p):
    """One sheet for each floor: the ones the walls were priced from, else the floor plan with the most rooms."""
    live = {s["id"]: s for s in _live(p)}
    ids = [t["sid"] for x in p.get("takeoff") or [] if x.get("method") == "geometry" for t in x.get("trace") or []]
    ids = [i for i in dict.fromkeys(ids) if i in live and _rooms(live[i])]      # siding is also measured on the elevations, which are not floors
    if not ids:
        ids = [i for i in woodwalls.counted(p) if i in live]
    if not ids:
        plans = [s for s in live.values() if re.search(r"FLOOR\s*PLAN", f"{s.get('title')} {' '.join(s.get('plans') or [])}", re.I) and _rooms(s)]
        ids = [max(plans, key=lambda s: sum(r["sf"] for r in _rooms(s)))["id"]] if plans else []
    return [live[i] for i in ids]


_LEVELS = ("basement", "ground", "first", "second", "third", "fourth", "attic")


def _level(t):
    """The floor a title names, or "" when it names none or several."""
    got = woodwalls.stories({"title": t}) & set(_LEVELS)
    return got.pop() if len(got) == 1 else ""


def _parts(S):
    """The floors shown, lowest first: [{"sheet", "level", "rooms", "walls", "traced": SF or None, "of": how many share the part}].
    A small set often puts the plans of two floors on one sheet, each over its own title: the rooms and walls then go to the
    title they stand over."""
    out = []
    for s in S:
        rings = [op["pts"] for op in s.get("fix") or [] if op["do"] == "outline" and not op.get("base")] if s.get("ppf") else []
        names, at = s.get("plans") or [], s.get("plan_at") or []
        plans = [(_level(t), i) for i, t in enumerate(names) if _level(t)]
        many = {lv for lv, _ in plans}
        split = len(many) > 1 and len(at) == len(names)

        def under(pts):                 # a title stands at the lower left of its plan
            x, y = (sum(q[k] for q in pts) / len(pts) for k in (0, 1))
            return min(plans, key=lambda q: (0 if at[q[1]][1] >= y else 1e5) + abs(at[q[1]][1] - y) + max(x - at[q[1]][0], 3 * (at[q[1]][0] - x)))[0]
        one = _level(s.get("title") or "") or (many.pop() if len(many) == 1 else "")
        got = {}
        for key, things, pts in (("rooms", _rooms(s), lambda r: [r["bbox"][:2], r["bbox"][2:4]]), ("walls", s.get("walls") or [], planfix.ends), ("rings", rings, lambda q: q)):
            for q in things:
                got.setdefault(under(pts(q)) if split else one, {"rooms": [], "walls": [], "rings": []})[key].append(q)
        for lv, g in (got or {one: {"rooms": [], "walls": [], "rings": []}}).items():
            out.append({"sheet": s, "level": lv, "rooms": g["rooms"], "walls": g["walls"], "split": split, "of": 1 if split else max(1, len(many - {"basement"})),
                        "traced": sum(map(planfix.area, g["rings"])) / s["ppf"] ** 2 if g["rings"] else None})
    return sorted(out, key=lambda q: _LEVELS.index(q["level"] or "first"))


def _model_parts(p):
    """The same from the building model whose prices are in the project (bim.storeys), when no floor plan was read."""
    sent = [x for x in (p.get("bim_sent") or {}).values() if x.get("floors")]
    F = max(sent, key=lambda x: sum(f["area"] for f in x["floors"]))["floors"] if sent else []
    return [{"sheet": {"id": "", "title": f["name"]}, "level": _level(f["name"]) or "", "rooms": [{"name": n, "sf": a, "perimeter_ft": q} for n, a, q in f["rooms"]],
             "walls": [{"len_ft": f["edge"], "outside": True}] if f.get("edge") else [], "split": True, "of": 1, "traced": f["area"]} for f in F]


def _spread(parts):
    """The area the walls of each plan spread over, in SF, or 0 when several plans cannot be told apart."""
    sf = 0.0
    for q in parts:
        s = q["sheet"]
        if not s.get("ppf") or not q["walls"] or q["of"] > 1 or not q["split"] and len(s.get("plans") or []) > 1:
            return 0.0
        xy = [e for w in q["walls"] for e in planfix.ends(w)]
        sf += (max(x for x, _ in xy) - min(x for x, _ in xy)) * (max(y for _, y in xy) - min(y for _, y in xy)) / s["ppf"] ** 2
    return sf


def _windows(p):
    """(new windows counted by a window schedule, the sheets) or (0, ""). None windows: the schedule only lists ones that are there already."""
    import schedules
    got = schedules.counts(p).get("window")
    if got and (got["new"] or got["existing"]):
        return got["new"] or None, ", ".join(got["sheets"][:3])
    for s in _live(p):
        text = docintel.page_text(p["id"], s["id"]) or ""
        m = re.search(r"WINDOW SCHEDULE(.*?)(?:\n[^\n]{0,30}SCHEDULE|\Z)", text, re.S | re.I)
        if not m or not re.search(r"\b(?:COUNT|QTY|QUANTITY|NO\. REQ)", m.group(1), re.I):
            continue
        rows = re.findall(r"(?:^|\n)\s*(\d{1,3})\s*\n?\s*\d+'\s*-?\s*\d*[^\n]{0,8}?\s*[xX×]\s*\d+'", m.group(1))
        n = sum(int(x) for x in rows if int(x) <= 400)
        if n:
            return n, s.get("sheet_no") or s["id"]
    return 0, ""


def measured(p, kind=None, typed=None):
    """{key: {"value", "from"}} for the figures of the page. typed: {key: number}, what the person typed over them."""
    typed = typed or {}
    kind = kind or kind_of(p)
    S = floor_sheets(p)
    parts = _parts(S) if S else _model_parts(p)
    model = not S and bool(parts)
    redone = drawn_remodel(p)
    drew = "the rooms with work in them in your building model" if redone else "the floors in your building model" if model else "the outside walls you traced"
    low = next((i for i, q in enumerate(parts) if q["level"] != "basement"), 0)         # the floor the footprint is taken from
    lab = ", ".join(s.get("sheet_no") or s.get("title") or s["id"] for s in S) or "your building model"
    room = [(i, (r.get("name") or "").upper(), float(r["sf"]), float(r.get("perimeter_ft") or 0)) for i, q in enumerate(parts) for r in q["rooms"]]
    is_ = lambda pat, n: bool(re.search(pat, n))
    closed, spread = sum(q[2] for q in room), _spread(parts)
    old = kind != "house" and any(w.get("code") == "EXISTING" for q in parts for w in q["walls"])        # the plan of a remodel also shows the neighbors' space
    if room and closed < (0.2 if old else 0.4) * spread and not any(q["traced"] for q in parts):          # most rooms stand open on the plan
        room = []
    else:
        spread = 0
    garage = sum(q[2] for q in room if is_(r"GARAGE|CARPORT", q[1]))
    # the part of a drawn basement that stays bare concrete is not finished floor
    bare = [q for q in room if model and parts[q[0]]["level"] == "basement" and is_(r"^(?:UNFINISHED\b.*|BASEMENT|MECHANICAL.*|STORAGE.*|UTILITY.*)$", q[1])]
    rough = sum(parts[i]["traced"] * sum(q[2] for q in bare if q[0] == i) / sum(q[2] for q in room if q[0] == i) for i in {q[0] for q in bare})
    room = [q for q in room if q not in bare]
    inside = [q for q in room if not is_(r"GARAGE|CARPORT|PORCH|DECK|PATIO|TERRACE|BALCONY", q[1])]
    net = sum(q[2] for q in inside)
    M = {}

    def put(k, v, how):
        v = round(v, 1) if v < 20 else round(v)
        M[k] = {"value": v, "from": how} if typed.get(k, v) == v else {"value": typed[k], "from": "typed by you", "read": v}     # what follows from a typed figure follows it
    rooms_from = f"rooms measured on {lab}" if room else "not read from the plans: type it"
    # walls take up part of the floor: about 8 percent between the rooms' faces and the outside of the building
    gsf = float((p.get("info") or {}).get("gsf") or 0)
    drawn = sum(q["traced"] or 0 for q in parts) if parts and all(q["traced"] for q in parts) else 0
    if drawn and not garage and any(re.search(r"GARAGE", docintel.page_text(p["id"], s["id"]) or "", re.I) for s in S):
        said = next((float(s["gross_sf"]) for s in S if s.get("gross_sf") and len(S) == 1), 0)
        garage = drawn - said if 0.7 * drawn < said < 0.98 * drawn else 0                # the plan prints the floor area without the garage
        garage_from = "what you traced, less the floor area printed on the plan"
    else:
        garage_from = rooms_from
    if spread:
        put("floor_sf", spread, f"the area the walls on {lab} spread over, because only {closed:,.0f} SF of rooms could be closed: check it")
    elif drawn:
        put("floor_sf", drawn - garage - rough, (drew if model else f"{drew} on {lab}") + (", without the garage and the unfinished basement" if garage and rough else ", without the unfinished basement" if rough else ", without the garage" if garage else ""))
    elif room:
        put("floor_sf", net * 1.08, rooms_from + ", plus 8% for the walls" + (". The plan shows more than these rooms: check that it is the area being worked on" if old and closed < 0.4 * _spread(parts) else ""))
    else:
        put("floor_sf", gsf, "gross area on the Project page" if gsf else "not read from the plans: type it")
    put("garage_sf", garage, garage_from)
    n = max(1, sum(q["of"] for q in parts if not (q["split"] and q["level"] == "basement")))
    put("floors", n, f"floor plans read: {lab}" if S else "floors in your building model" if model else "one, until you say otherwise")
    n = max(1, M["floors"]["value"])
    G = parts[low] if parts else None
    where = G and (f"the {G['level']} floor plan on " if G["split"] and not model else "") + (G["sheet"].get("sheet_no") or G["sheet"].get("title") or G["sheet"]["id"]) + (" in your building model" if model else "")
    alone = G and G["of"] == 1                                          # False: two floors on the sheet that could not be told apart
    first = sum(q[2] for q in room if q[0] == low and not is_(r"PORCH|DECK|PATIO|TERRACE|BALCONY", q[1])) * 1.08 if alone else 0
    if G and alone and G["traced"]:
        put("ground_sf", G["traced"], where if model else f"{drew} on {where}")
    else:
        put("ground_sf", first or (M["floor_sf"]["value"] + garage) / n, f"rooms measured on {where}, plus 8% for the walls" if first else "floor area over the number of floors")
    out = sum(w["len_ft"] for w in G["walls"] if w.get("outside")) if alone else 0
    if out:
        put("out_lf", out, f"the edge of {where}" if model else f"outside walls measured on {where}")
    else:
        put("out_lf", 4.2 * math.sqrt(M["ground_sf"]["value"] or 0), "worked out from the footprint, as a near-square building")
    beds = sum(1 for q in inside if is_(r"BED\s*ROOM|\bBED\b|\bBR\b", q[1]))
    half = sum(1 for q in inside if is_(r"HALF|POWDER|\bPW?DR\b", q[1]))
    baths = sum(1 for q in inside if is_(r"BATH|\bWC\b|TOILET|SHOWER", q[1])) - sum(1 for q in inside if is_(r"HALF BATH", q[1]))
    rest = sum(1 for q in inside if is_(r"REST\s*ROOM|TOILET|\bWC\b|\bMEN'?S?\b|WOMEN|BATH|LAVATORY", q[1]))
    if kind != "house" and rest:                                         # small restrooms are often named beside the plan, with a line to them
        rest = max(rest, sum(len(re.findall(r"(?m)^\s*(?:(?:MEN|WOMEN)'?S?(?:\s*(?:TOILET|REST)?\s*(?:ROOM|RM\.?|RR))?|(?:UNISEX\s+|STAFF\s+|PUBLIC\s+|ADA\s+)?(?:TOILET|REST)\s*(?:ROOM|RM\.?)?)\s*$", (docintel.page_text(p["id"], s["id"]) or "").upper())) for s in S))
    size = M["floor_sf"]["value"]
    named = f"room names on {lab}"
    real = [q for q in inside if not is_(r"CLOSET|\bCLO?\b|SHAFT|CHASE", q[1])]
    desk = 0
    if kind == "shed":
        desk = sum(q[2] for q in inside if is_(_DESK, q[1]))
        put("office_sf", desk * 1.08 if desk else min(size, max(300, 0.05 * size)) if size and not room else 0, named if desk or room else "5% of the floor and at least 300 SF, until you say otherwise")
        desk = M["office_sf"]["value"]
    each = 150 if kind == "shed" else 400 if (p.get("info") or {}).get("sub_type") == "school" and not real and kind != "house" else 180      # classrooms are larger than offices
    put("rooms", len(real) or math.ceil((desk if kind == "shed" else size) / each), f"counted on {lab}" if real else f"one for each {each} SF" + (" of offices" if kind == "shed" else ""))
    if room:                                                            # a room whose outline was not kept is taken as near square
        put("room_lf", sum(q[3] or 4.2 * math.sqrt(q[2]) for q in inside), rooms_from)
    else:
        side = 4 * math.sqrt(400 if each == 400 else 180)
        put("room_lf", side * M["rooms"]["value"], f"{side:.0f} ft for each room")
    put("bedrooms", beds or (0 if room else max(1, round(size / 650))), named if beds else "none named" if room else "one for each 650 SF")
    put("baths", max(0, baths) or (0 if room and half else 1), named if baths > 0 else "one, until you say otherwise")
    put("half_baths", half, named if half else "none named")
    per = 10000 if kind == "shed" else 2500
    put("restrooms", rest or max(1, round(size / per)), named if rest else f"one for each {per:,} SF")
    wets = [q for q in inside if is_(r"BATH|TOILET|REST\s*ROOM|POWDER|\bPW?DR\b|LAUNDRY|\bWC\b|\bMEN'?S?\b|WOMEN|MUD|JANITOR", q[1])]
    if kind != "house":
        far = [q for q in wets if q[2] > max(400, 0.03 * net)]           # the open room that a restroom's name was written in
        if far:
            wets = [q for q in wets if q not in far]
            wets += [(0, "", 60.0, 0.0)] * max(0, rest - len(wets))
    wet = sum(q[2] for q in wets)
    put("wet_sf", wet or 60 * (M["baths"]["value"] + M["half_baths"]["value"] if kind == "house" else M["restrooms"]["value"]), named if wet else "60 SF each")
    put("soft_sf", sum(q[2] for q in inside if is_(r"BED\s*ROOM|\bBED\b|CLOSET|\bCLO?\b|DEN\b", q[1])), named)
    kit = sum(1 for q in inside if is_(r"KITCHEN|BREAK|PANTRY|KITCHENETTE|COFFEE", q[1]) and not is_(r"^PANTRY$", q[1]))
    put("kitchens", kit or 1, named if kit else "one, until you say otherwise")
    w, where = _windows(p)
    if model:
        put("windows", max(x.get("windows") or 0 for x in p["bim_sent"].values()), "counted in your building model")
    else:
        put("windows", 0 if w is None else w or math.ceil(size / 130), f"window schedule on {where}" + ("; all of them are there already" if w is None else "") if where else "one for each 130 SF of floor")
    T = p.get("takeoff") or []
    doors = sum(float(x["qty"]) for x in T if x["code"] in ("DOOR-RES", "DOOR-WD", "DOOR-HM") and x.get("trade_form") != FORM)
    put("inside_doors", doors or math.ceil(M["rooms"]["value"] * 1.2), "doors in the takeoff" if doors else "about one for each room")
    pit = 0
    for s in _live(p):
        m = re.search(r"\b(\d{1,2})\s*(?::|/|IN(?:CHES)?\s+IN)\s*12\b", docintel.page_text(p["id"], s["id"]) or "", re.I) if re.search(r"ROOF|ELEV|SECTION", s.get("title") or "", re.I) else None
        if m and 1 <= int(m.group(1)) <= 18:
            pit, at = int(m.group(1)), s.get("sheet_no") or s["id"]
            break
    put("pitch", pit or 6, f"roof slope on {at}" if pit else "6 in 12, until you say otherwise")
    wk = float((p.get("info") or {}).get("duration_weeks") or 0)
    hours = sum(float(x.get("lab_hours") or 0) * float(x.get("qty") or 0) for x in p.get("takeoff") or [] if x.get("bim")) if redone else 0
    if hours and wk in (0, 12):
        put("weeks", max(1, math.ceil(hours / CREW_WEEK)), f"{hours:,.0f} labor hours in your building model, for a crew of two")
    elif wk in (0, 12):                                                   # 12 weeks is only what a new project starts with
        put("weeks", {"house": 22 + size / 250, "building": 20 + min(size, 1e4) / 500 + max(0, size - 1e4) / 1500, "shed": 14 + min(size, 2e4) / 1000 + max(0, size - 2e4) / 4000, "fitout": 10 + size / 2000}[kind], "worked out from the floor area; the Project page still says the starting 12 weeks")
    else:
        put("weeks", wk or 12, "duration on the Project page")
    return {k: v for k, v in M.items() if any(f[0] == k and kind in f[3].split() for f in FIGURES)}


def weeks_of(p):
    """Construction time in whole weeks: what was typed, else what the building's size asks for."""
    s = p.get("finish") or {}
    w = figures(p, s.get("kind") or kind_of(p), s.get("typed")).get("weeks") or {}
    return math.ceil(w["value"]) if w.get("value") else None


def base_of(p):
    """The foundation the drawings call for: slab, crawl or basement."""
    if not floor_sheets(p) and any(q["level"] == "basement" for q in _model_parts(p)):
        return "basement"
    t = " ".join((docintel.page_text(p["id"], s["id"]) or "")[:6000] for s in _live(p) if re.search(r"FOUND|BASEMENT|SECTION|STRUCT|FOOTING", s.get("title") or "", re.I)).upper()
    if re.search(r"\bBASEMENT (?:FLOOR|SLAB|WALL|PLAN)|FULL BASEMENT", t):
        return "basement"
    return "crawl" if re.search(r"CRAWL", t) else "slab"


def _house(f, base):
    sf, g, gr, lf, n, wk = f["floor_sf"], f["garage_sf"], f["ground_sf"], f["out_lf"], max(1, f["floors"]), f["weeks"]
    house_foot = max(0.0, gr - g * 1.08)
    slope = math.sqrt(1 + (f["pitch"] / 12) ** 2)
    roof = gr * 1.12                                                    # a foot or so of overhang all round
    deep = {"slab": 3.0, "crawl": 4.0, "basement": 8.5}[base]
    dig = gr * 8.5 / 27 * 1.15 if base == "basement" else lf * 3.5 * (deep + 0.5) / 27
    conc = lf * 2 * 1 / 27 + lf * deep * 8 / 12 / 27
    slab = gr if base != "crawl" else g * 1.08
    framed = sf if base != "slab" else max(0.0, sf - house_foot)
    baths, half, kit = f["baths"], f["half_baths"], f["kitchens"]
    fx = baths * 3 + half * 2 + kit * 2 + 2
    drained = fx - 1                                                    # the ice maker has water and no drain
    hard = max(0.0, sf / 1.08 - f["wet_sf"] - f["soft_sf"])
    doors = f["inside_doors"]
    base_lf = max(0.0, f["room_lf"] - doors * 6)
    units = max(1, math.ceil(sf / 3000)) if sf else 0
    air = max(math.ceil(sf / 200), f["rooms"])
    drive = 40 * max(10, g / 22)
    return [
        ("01-general", "GEN-SUPER", wk * 0.2, f"a fifth of a superintendent's time for {wk:g} weeks"),
        ("01-general", "GEN-TOILET", wk / 4.33, f"one, for {wk:g} weeks"),
        ("01-general", "GEN-TEMP-UTIL", wk / 4.33 / 4, f"a quarter of what a commercial site uses, for {wk:g} weeks"),
        ("01-general", "GEN-DUMPSTER", math.ceil((sf + g) / 600), "one for each 600 SF"),
        ("01-general", "GEN-PERMIT", 1, "one building permit; check the town's fee"),
        ("01-general", "GEN-FINAL", sf, "finished floor area"),
        ("31-earthwork", "EXC-STRUC", dig, "the footprint dug 8.5 ft deep, plus 15%" if base == "basement" else f"a trench 3.5 ft wide and {deep + 0.5:g} ft deep along the outside wall"),
        ("31-earthwork", "FILL-ONSITE", dig * (0.2 if base == "basement" else 0.55), "20% of the digging" if base == "basement" else "55% of the digging"),
        ("31-earthwork", "EXPORT", dig * (0.8 if base == "basement" else 0.45), "what is not put back"),
        ("31-earthwork", "GRADE-FINE", gr * 1.5, "one and a half times the footprint"),
        ("03-concrete", "CONC-FTG", lf * 2 / 27, "a footing 2 ft wide and 1 ft deep under the outside wall"),
        ("03-concrete", "CONC-WALL", conc - lf * 2 / 27, f"a wall 8 in thick and {deep:g} ft high on that footing"),
        ("03-concrete", "CONC-SOG4", slab, "the garage" if base == "crawl" else "the footprint"),
        ("07-waterproofing", "DAMPPROOF", lf * 8.5 if base == "basement" else 0, "the basement wall below ground"),
        ("07-insulation", "INS-FDN", lf * min(deep, 4), f"the foundation wall, {min(deep, 4):g} ft down"),
        ("06-wood", "WD-SILL", lf, "the outside wall"),
        ("06-wood", "WD-IJOIST", framed, "the floors not on the ground"),
        ("06-wood", "WD-SUBFLOOR", framed, "the floors not on the ground"),
        ("06-wood", "WD-TRUSS", roof, "the footprint plus 12% for overhangs"),
        ("06-wood", "WD-SHEATH-ROOF", roof * slope, f"that area on a {f['pitch']:g} in 12 slope"),
        ("06-wood", "WD-HEADER", f["windows"] + doors + 3, "each window and door"),
        ("06-wood", "WD-HARDWARE", sf + g, "floor area"),
        ("06-wood", "WD-STAIR", 15 * (n - 1 + (base == "basement")), "15 risers for each flight"),
        ("06-wood", "WD-RAIL", 14 * (n - 1 + (base == "basement")), "14 ft for each flight"),
        ("06-wood", "WD-BASE", base_lf, "the walls round the rooms, less the doors"),
        ("06-wood", "WD-CASING", doors * 34, "34 ft for each inside door, both sides"),
        ("06-wood", "WD-WINTRIM", f["windows"], "each window"),
        ("06-wood", "WD-CAB", kit * 32 + (baths + half) * 4, "32 ft for each kitchen, base and wall, and 4 ft for each bath"),
        ("12-furnishings", "CTOP-QUARTZ", kit * 45 + (baths + half) * 8, "45 SF for each kitchen and 8 SF for each bath"),
        ("11-equipment", "APPL-RES", kit, "one set for each kitchen"),
        ("07-roofing", "ROOF-SHINGLE", roof * slope * 1.1 / 100, "the sloped roof plus 10% waste"),
        ("07-roofing", "ROOF-UNDERLAY", roof * slope * 1.1 / 100, "the same area"),
        ("07-roofing", "ROOF-ICE", lf * 0.55 * 6 / 100, "6 ft up from the eaves"),
        ("07-roofing", "ROOF-DRIP", lf * 1.1, "the edge of the roof"),
        ("07-roofing", "ROOF-RIDGE", math.sqrt(gr) * 1.1, "one ridge along the building"),
        ("07-roofing", "RF-GUT-K6", lf * 0.55, "the eaves, a little over half the outside wall"),
        ("07-roofing", "RF-DS-RECT", 4 * 10 * n, "four, 10 ft for each floor"),
        ("07-insulation", "INS-BLOWN", house_foot, "the ceiling under the roof, without the garage"),
        ("08-glazing", "WIN-VINYL", f["windows"], "each window, priced as 3 x 5 ft"),
        ("08-openings", "DOOR-RES", doors, "each inside door, hung in its frame"),
        ("08-openings", "DOOR-RES-EXT", 2, "a front and a back door"),
        ("08-openings", "DOOR-GARAGE", math.ceil(g / 400) if g else 0, "one 9 x 7 ft door for a garage up to 400 SF, two up to 800 SF"),
        ("09-drywall", "DRY-WOOD", (sf + g) / 1.08, "the ceilings; the walls are measured separately", True),
        ("09-flooring", "FLR-PT", f["wet_sf"], "baths and laundry"),
        ("09-flooring", "FLR-LAM", hard, "the rooms that are not bedrooms, closets or baths"),
        ("09-flooring", "FLR-BROADLOOM", f["soft_sf"] / 9, "bedrooms and closets"),
        ("09-flooring", "WT-CER", baths * 80, "80 SF round each tub or shower"),
        ("09-flooring", "DRY-BACKER", baths * 80, "behind that tile"),
        ("09-painting", "PNT-WALL-RES", 0, "the wall board in the takeoff, without the garage, the tile, and the doors, windows and openings"),
        ("09-painting", "PNT-CLG", sf / 1.08, "the ceilings, without the garage"),
        ("09-painting", "PNT-DOOR", doors, "each inside door"),
        ("09-painting", "PNT-TRIM", base_lf + doors * 34, "base and casing"),
        ("22-plumbing", "PL-WC-TANK", baths + half, "one for each bath and half bath"),
        ("22-plumbing", "PL-LAV-RES", baths + half, "one for each bath and half bath"),
        ("22-plumbing", "PL-TUB", baths, "one for each full bath"),
        ("22-plumbing", "PL-KSINK", kit, "one for each kitchen"),
        ("22-plumbing", "PL-WASHBOX", 2, "washer and ice maker"),
        ("22-plumbing", "PL-HB", 2, "front and back"),
        ("22-plumbing", "PL-WH", 1, "one"),
        ("22-plumbing", "PL-PEX", fx * 50, f"50 ft, hot and cold, for each of {fx:g} fixtures"),
        ("22-plumbing", "PL-PVC2", drained * 17, f"17 ft of waste and vent for each of {drained:g} fixtures"),
        ("22-plumbing", "PL-PVC3", drained * 8, f"8 ft of larger drain and stack for each of {drained:g} fixtures"),
        ("22-plumbing", "PL-GAS", 60, "furnace, water heater and range"),
        ("22-plumbing", "PL-GASCONN", units + 2, "furnace, water heater and range"),
        ("22-plumbing", "PL-PERMIT", 1, "one"),
        ("23-hvac", "HV-FURNACE", units, "one for each 3,000 SF"),
        ("23-hvac", "HV-SPLIT", math.ceil(sf / 1000 * 2) / 2, "a ton for each 1,000 SF; a cooling load calculation decides it"),
        ("23-hvac", "HV-DUCT", sf * 0.3, "0.3 lb for each SF"),
        ("23-hvac", "HV-DIFF", air, "one for each room, at least one for each 200 SF"),
        ("23-hvac", "HV-GRILLE", math.ceil(sf / 700), "one for each 700 SF"),
        ("23-hvac", "HV-TSTAT", units, "one for each system"),
        ("23-hvac", "HV-EF-CEIL", baths + half, "one for each bath"),
        ("23-hvac", "HV-DRYERVENT", 1, "one"),
        ("23-hvac", "HV-PERMIT", 1, "one"),
        ("26-electrical", "EL-SERV-RES", 1, "200 amp"),
        ("26-electrical", "EL-RECEP", math.ceil(f["room_lf"] / 12), "one for each 12 ft of wall round the rooms"),
        ("26-electrical", "EL-GFCI", baths + half + kit * 5 + 3, "baths, kitchen counter, garage and outside"),
        ("26-electrical", "EL-SWITCH", math.ceil(f["rooms"] * 1.6), "about three for each two rooms"),
        ("26-electrical", "LT-RES", math.ceil(f["rooms"] * 2 + sf / 400), "two for each room, and the halls"),
        ("26-electrical", "EL-SMOKE", f["bedrooms"] + n + 1, "each bedroom and each floor"),
        ("26-electrical", "EL-240", 2, "range and dryer"),
        ("26-electrical", "EL-RES-APPL", kit * 4 + units, "refrigerator, dishwasher, disposer, microwave and furnace"),
        ("26-electrical", "EL-AFCI", math.ceil(sf / 500) + 2, "a breaker for each 500 SF, and two more"),
        ("26-electrical", "EL-DOORBELL", 1, "one"),
        ("26-electrical", "EL-PERMIT", 1, "one"),
        ("27-communications", "DATA-DROP", f["bedrooms"] + 2, "each bedroom, the living room and a desk"),
        ("31-earthwork", "TRENCH-UTIL", 50, "one trench 50 ft to the street; measure it on the site plan"),
        ("33-utilities", "WATER-SVC", 50, "50 ft to the street; untick it for a well"),
        ("33-utilities", "SAN-LATERAL", 50, "50 ft to the street; untick it for a septic system"),
        ("33-utilities", "UNDERDRAIN-6", lf if base != "slab" else 0, "a footing drain along the outside wall"),
        ("32-paving", "PAVE-HMA", drive, f"a driveway 40 ft long and {max(10, g / 22):.0f} ft wide"),
        ("32-paving", "CONC-WALK", 90, "a front walk and a small patio"),
        ("32-landscape", "TOPSOIL-SEED", gr * 3, "a lawn three times the footprint, where the ground was disturbed"),
    ]


def _rooftop(tons):
    """{item: how many} rooftop units that carry this many tons, from the sizes the program prices."""
    out = {}
    if tons >= 50:
        out["HV-RTU25"] = int(tons // 25)
        tons -= out["HV-RTU25"] * 25
    tens, tons = int(tons // 10), tons % 10
    if tons > 8:
        tens, tons = tens + 1, 0
    for most, fit in ((0, {}), (3, {"HV-RTU3": 1}), (5, {"HV-RTU": 1}), (6, {"HV-RTU3": 2}), (8, {"HV-RTU": 1, "HV-RTU3": 1})):
        if tons <= most:
            return {**out, **({"HV-RTU10": tens} if tens else {}), **fit}


def _commercial(f, shell):
    sf, wk, rest, kit = f["floor_sf"], f["weeks"], f["restrooms"], f["kitchens"]
    wc = max(rest, round(f["wet_sf"] / 60))                             # a restroom with several stalls holds more than one
    each = "one for each restroom" if wc == rest else "one for each 60 SF of restrooms"
    fx = wc * 2 + kit + 1
    doors, rooms = f["inside_doors"], f["rooms"]
    dry = max(0.0, sf / 1.08 - f["wet_sf"])
    roofs = _rooftop(sf / 500)
    units = sum(roofs.values())
    out = []
    if shell:
        gr, lf, n = f["ground_sf"], f["out_lf"], max(1, f["floors"])
        dig = lf * 3.5 * 4 / 27
        out = [
            ("31-earthwork", "EXC-STRUC", dig, "a trench 3.5 ft wide and 4 ft deep along the outside wall"),
            ("31-earthwork", "FILL-ONSITE", dig * 0.55, "55% of the digging"),
            ("31-earthwork", "EXPORT", dig * 0.45, "what is not put back"),
            ("31-earthwork", "GRADE-FINE", gr * 1.5, "one and a half times the footprint"),
            ("03-concrete", "CONC-FTG", lf * 2 / 27, "a footing 2 ft wide and 1 ft deep under the outside wall"),
            ("03-concrete", "CONC-WALL", lf * 3 * 8 / 12 / 27, "a wall 8 in thick and 3 ft high on that footing"),
            ("03-concrete", "CONC-SOG", gr, "the footprint"),
            ("07-insulation", "INS-FDN", lf * 3, "the foundation wall, 3 ft down"),
            ("05-metals", "STL-STRUCT", gr * n * 6 / 2000, "6 lb for each SF of floor and roof; use the structural drawings when there are any"),
            ("05-metals", "STL-DECK", gr * n, "roof and upper floors"),
            ("07-roofing", "ROOF-TPO", gr * 1.05, "the footprint plus 5%"),
            ("07-roofing", "ROOF-INS", gr, "the footprint"),
            ("07-roofing", "ROOF-COVER", gr, "the footprint"),
            ("07-roofing", "COPING", lf, "the edge of the roof"),
            ("08-glazing", "SF-ALUM", lf * 12 * n * 0.25, "a quarter of the outside wall, 12 ft high"),
            ("05-metals", "STL-STAIR", 2 * 24 * (n - 1), "two stairs, 24 risers for each floor up"),
            *(_lifts(n, gr, sf)),
        ]
    out += [
        ("01-general", "GEN-SUPER", wk, f"full time for {wk:g} weeks"),
        ("01-general", "GEN-PM", wk * 0.25, "a quarter of a project manager's time"),
        ("01-general", "GEN-TOILET", wk / 4.33, f"one, for {wk:g} weeks"),
        ("01-general", "GEN-TEMP-UTIL", wk / 4.33, f"for {wk:g} weeks"),
        ("01-general", "GEN-DUMPSTER", math.ceil(sf / 700), "one for each 700 SF"),
        ("01-general", "GEN-PERMIT", 1, "one building permit; check the town's fee"),
        ("01-general", "GEN-FINAL", sf, "floor area"),
        ("06-wood", "MISC-BLOCK", rest * 30 + kit * 20, "30 ft for each restroom and 20 ft for each break room"),
        ("06-wood", "CW-PLAM", kit * 16, "16 ft for each break room"),
        ("06-wood", "CW-CTOP", kit * 10, "10 ft for each break room"),
        ("09-ceilings", "CLG-ACT", dry, "every room but the restrooms"),
        ("09-drywall", "CLG-GWB", f["wet_sf"], "restroom ceilings"),
        ("09-flooring", "FLR-CPT", dry * 0.7, "70% of the dry rooms"),
        ("09-flooring", "FLR-LVT", dry * 0.3, "the other 30%", True),
        ("09-flooring", "FLR-PT", f["wet_sf"], "restrooms"),
        ("09-flooring", "WT-CER", rest * 90, "90 SF for each restroom"),
        ("09-flooring", "BASE-RB", max(0.0, f["room_lf"] - doors * 6), "the walls round the rooms, less the doors"),
        ("09-painting", "PNT-WALL", 0, "the walls round the rooms, 9 ft up to the ceiling, without the tile"),
        ("09-painting", "PNT-CMU", 0, "both faces of the block partitions, no more than the walls round the rooms", True),
        ("09-painting", "PNT-CLG", 0, "the gypsum board ceilings of the opened building"),
        ("09-painting", "PNT-DOOR", doors, "each inside door"),
        ("08-openings", "DOOR-WD", 0 if not doors else doors, "about one for each room"),
        ("10-specialties", "SP-TA", rest, "one set for each restroom"),
        ("10-specialties", "SP-FE", max(1, math.ceil(sf / 3000)), "one for each 3,000 SF"),
        ("10-specialties", "SIGN-ROOM", rooms, "one for each room"),
        ("21-fire", "FP-HEAD", math.ceil(sf / 120), "one for each 120 SF; leave out if the building has no sprinklers"),
        ("21-fire", "FP-DESIGN", sf, "floor area"),
        ("22-plumbing", "PL-WC", wc, each),
        ("22-plumbing", "PL-LAV", wc, each),
        ("22-plumbing", "PL-SINK", kit, "one for each break room"),
        ("22-plumbing", "PL-MOP", 1, "one"),
        ("22-plumbing", "PL-WH", 1, "one"),
        ("22-plumbing", "PL-DW", fx * 40, f"40 ft for each of {fx:g} fixtures"),
        ("22-plumbing", "PL-SAN", fx * 25, f"25 ft for each of {fx:g} fixtures"),
        *(("23-hvac", u, n, f"{sf / 500:.1f} tons in all, a ton for each 500 SF; a cooling load calculation decides it") for u, n in roofs.items()),
        ("23-hvac", "HV-DUCT", sf * 0.6, "0.6 lb for each SF"),
        ("23-hvac", "HV-DIFF", math.ceil(sf / 150), "one for each 150 SF"),
        ("23-hvac", "HV-GRILLE", math.ceil(sf / 400), "one for each 400 SF"),
        ("23-hvac", "HV-TSTAT", units, "one for each unit"),
        ("23-hvac", "HV-EF", rest, "one for each restroom"),
        ("23-hvac", "HV-TAB", math.ceil(sf / 150) + math.ceil(sf / 400), "each diffuser and grille"),
        ("26-electrical", "LT-TROFFER", math.ceil(sf / 75), "one for each 75 SF"),
        ("26-electrical", "LT-EXIT", max(2, math.ceil(sf / 1500)), "one for each 1,500 SF, at least two"),
        ("26-electrical", "LT-EM", max(2, math.ceil(sf / 1200)), "one for each 1,200 SF, at least two"),
        ("26-electrical", "EL-RECEP", math.ceil(sf / 90), "one for each 90 SF"),
        ("26-electrical", "EL-OCC", rooms, "one for each room"),
        ("26-electrical", "EL-PANEL", max(1, math.ceil(sf / 6000)), "one for each 6,000 SF"),
        ("26-electrical", "EL-FEEDER", 80, "80 ft to the service"),
        ("26-electrical", "EL-EQUIP-CONN", units + 1, "each rooftop unit and the water heater"),
        ("27-communications", "DATA-DROP", math.ceil(sf / 130), "one for each 130 SF"),
        ("28-security", "FA-DEV", max(3, math.ceil(sf / 450)), "one for each 450 SF, at least three"),
    ]
    return out


def _lifts(n, gr, sf):
    """The elevators of an office or store. The federal access rules ask for one from three floors of 3,000 SF up; two floors, or
    a small third one, can do without in most uses."""
    if n < 3 or gr < 3000:
        return []
    cars = max(1, round(sf / 45000))
    code, has = ("ELEV-HYD", 2) if n <= 5 else ("ELEV-TRACTION", 4)
    return [("14-conveying", code, cars, "one for each 45,000 SF; from three floors of 3,000 SF up the federal access rules ask for one"),
            ("14-conveying", "ELEV-STOP", cars * (n - has), f"each floor past the {has} stops in the elevator's price")]


def _shed(f):
    """A warehouse, a shop or a metal building: a shell with a slab, heaters and high lights, and a few rooms with ceilings in it."""
    sf, wk, rest, n, gr, lf = f["floor_sf"], f["weeks"], f["restrooms"], max(1, f["floors"]), f["ground_sf"], f["out_lf"]
    o = min(f["office_sf"], sf)
    dry, work, kit = max(0.0, o / 1.08 - f["wet_sf"]), sf - o, f["kitchens"] if o else 0
    wc = max(rest, round(f["wet_sf"] / 60))
    fx, units = wc * 2 + kit + 1, _rooftop(o / 400) if dry else {}
    heat, fans, doors = math.ceil(work / 2500), math.ceil(work / 5000), math.ceil(work / 5000)
    dig = lf * 3.5 * 4 / 27
    return [
        ("31-earthwork", "EXC-STRUC", dig, "a trench 3.5 ft wide and 4 ft deep along the outside wall"),
        ("31-earthwork", "FILL-ONSITE", dig * 0.55, "55% of the digging"),
        ("31-earthwork", "EXPORT", dig * 0.45, "what is not put back"),
        ("31-earthwork", "GRADE-FINE", gr * 1.5, "one and a half times the footprint"),
        ("03-concrete", "CONC-FTG", lf * 2 / 27, "a footing 2 ft wide and 1 ft deep under the outside wall"),
        ("03-concrete", "CONC-WALL", lf * 3 * 8 / 12 / 27, "a wall 8 in thick and 3 ft high on that footing"),
        ("03-concrete", "CONC-SOG", gr, "the footprint"),
        ("07-insulation", "INS-FDN", lf * 3, "the foundation wall, 3 ft down"),
        ("05-metals", "STL-STRUCT", gr * n * 6 / 2000, "6 lb for each SF of floor and roof; use the structural drawings when there are any"),
        ("05-metals", "STL-DECK", gr * n, "roof and upper floors"),
        ("07-roofing", "ROOF-TPO", gr * 1.05, "the footprint plus 5%"),
        ("07-roofing", "ROOF-INS", gr, "the footprint"),
        ("07-roofing", "ROOF-COVER", gr, "the footprint"),
        ("07-roofing", "COPING", lf, "the edge of the roof"),
        ("08-glazing", "SF-ALUM", math.sqrt(o) * 10 * 0.4, "windows and an entrance at the offices, 40% of one side of them"),
        ("08-openings", "DOOR-OH-SECT", doors, "one for each 5,000 SF of work space; count them on the drawings"),
        ("08-openings", "DOOR-HM", max(2, math.ceil(lf / 150)), "a way out for each 150 ft of outside wall, at least two"),
        ("01-general", "GEN-SUPER", wk, f"full time for {wk:g} weeks"),
        ("01-general", "GEN-PM", wk * 0.25, "a quarter of a project manager's time"),
        ("01-general", "GEN-TOILET", wk / 4.33, f"one, for {wk:g} weeks"),
        ("01-general", "GEN-TEMP-UTIL", wk / 4.33, f"for {wk:g} weeks"),
        ("01-general", "GEN-DUMPSTER", math.ceil(o / 700 + work / 2500), "one for each 700 SF of offices and 2,500 SF of the rest"),
        ("01-general", "GEN-PERMIT", 1, "one building permit; check the town's fee"),
        ("01-general", "GEN-FINAL", sf, "floor area"),
        ("06-wood", "MISC-BLOCK", rest * 30 + kit * 20, "30 ft for each restroom and 20 ft for each break room"),
        ("06-wood", "CW-PLAM", kit * 10, "10 ft for each break room"),
        ("06-wood", "CW-CTOP", kit * 10, "10 ft for each break room"),
        ("08-openings", "DOOR-WD", f["inside_doors"], "about one for each room"),
        ("09-ceilings", "CLG-ACT", dry, "the offices but not the restrooms; the work space has none"),
        ("09-drywall", "CLG-GWB", f["wet_sf"], "restroom ceilings"),
        ("09-flooring", "FLR-LVT", dry, "the offices"),
        ("09-flooring", "FLR-SEAL", work, "the slab of the work space, sealed"),
        ("09-flooring", "FLR-PT", f["wet_sf"], "restrooms"),
        ("09-flooring", "BASE-RB", max(0.0, f["room_lf"] - f["inside_doors"] * 6) if o else 0, "the walls round the offices, less the doors"),
        ("09-painting", "PNT-WALL", 0, "the walls round the rooms, 9 ft up to the ceiling, without the tile"),
        ("09-painting", "PNT-DOOR", f["inside_doors"], "each inside door"),
        ("10-specialties", "SP-TA", rest, "one set for each restroom"),
        ("10-specialties", "SP-FE", max(1, math.ceil(sf / 3000)), "one for each 3,000 SF"),
        ("10-specialties", "SIGN-ROOM", f["rooms"], "one for each room"),
        ("21-fire", "FP-HEAD", math.ceil(sf / 120), "one for each 120 SF; stored goods over 12 ft high need more"),
        ("21-fire", "FP-DESIGN", sf, "floor area"),
        ("22-plumbing", "PL-WC", wc, "one for each restroom"),
        ("22-plumbing", "PL-LAV", wc, "one for each restroom"),
        ("22-plumbing", "PL-SINK", kit, "one for each break room"),
        ("22-plumbing", "PL-MOP", 1, "one"),
        ("22-plumbing", "PL-HB", max(2, math.ceil(lf / 200)), "one for each 200 ft of outside wall, at least two"),
        ("22-plumbing", "PL-WH", 1, "one"),
        ("22-plumbing", "PL-DW", fx * 40, f"40 ft for each of {fx:g} fixtures"),
        ("22-plumbing", "PL-SAN", fx * 25, f"25 ft for each of {fx:g} fixtures"),
        ("22-plumbing", "PL-GAS", heat * 40, "40 ft for each heater"),
        ("23-hvac", "HV-UH-GAS", heat, "one for each 2,500 SF of work space; a heat loss calculation decides it"),
        ("23-hvac", "HV-EF", rest + fans, "one for each restroom and each 5,000 SF of work space"),
        *(("23-hvac", u, k, f"{o / 400:.1f} tons for the offices, a ton for each 400 SF; a cooling load calculation decides it") for u, k in units.items()),
        ("23-hvac", "HV-DUCT", dry * 0.6, "0.6 lb for each SF of offices"),
        ("23-hvac", "HV-DIFF", math.ceil(dry / 150), "one for each 150 SF of offices"),
        ("23-hvac", "HV-GRILLE", math.ceil(dry / 400), "one for each 400 SF of offices"),
        ("23-hvac", "HV-TSTAT", sum(units.values()) + heat, "one for each unit and heater"),
        ("26-electrical", "LT-HIGHBAY", math.ceil(work / 400), "one for each 400 SF of work space"),
        ("26-electrical", "LT-TROFFER", math.ceil(o / 75), "one for each 75 SF of offices", True),
        ("26-electrical", "LT-EXIT", max(2, math.ceil(sf / 2500)), "one for each 2,500 SF, at least two"),
        ("26-electrical", "LT-EM", max(2, math.ceil(sf / 2000)), "one for each 2,000 SF, at least two"),
        ("26-electrical", "EL-RECEP", math.ceil(o / 90 + work / 600), "one for each 90 SF of offices and 600 SF of work space"),
        ("26-electrical", "EL-OCC", f["rooms"], "one for each room"),
        ("26-electrical", "EL-PANEL", max(1, math.ceil(sf / 10000)), "one for each 10,000 SF; machines and chargers need more"),
        ("26-electrical", "EL-FEEDER", 80, "80 ft to the service"),
        ("26-electrical", "EL-EQUIP-CONN", sum(units.values()) + heat + fans + 1, "each heater, fan, rooftop unit and the water heater"),
        ("27-communications", "DATA-DROP", math.ceil(o / 130 + work / 5000), "one for each 130 SF of offices and 5,000 SF of work space"),
        ("28-security", "FA-DEV", max(3, math.ceil(sf / 1500)), "one for each 1,500 SF, at least three"),
    ]


def bare(p):
    """Nothing drawn: no plans, no building model and no walls typed in, only the project's type and area. Then the walls go by rule too."""
    return not _live(p) and not (p.get("info") or {}).get("bid_trade") and not any(
        x.get("bim") or x["code"] in _WALLS for x in p.get("takeoff") or [] if x.get("trade_form") != FORM and not x.get("window"))


_WALLS = ("PART-362-2S", "PART-600-2S", "PART-362-1S", "WD-WALL-2X4", "WD-WALL-2X6", "CMU-8", "CMU-10", "CMU-12", "CFMF-WALL", "PC-TILTUP", "CURTAIN-WALL")


def _bare_walls(p, f, kind):
    """The walls of a building that nobody has drawn yet. Plans or a model give them exactly and take over."""
    n, lf = max(1, f.get("floors") or 1), f.get("out_lf") or 0       # a fit-out has no outside wall of its own
    inside, note = max(0.0, f["room_lf"] - lf * n) / 2, "nothing is drawn yet"
    if kind == "house":
        out = lf * 9 * n
        say = f"{note}: the outside wall, 9 ft high on each floor"
        return [("06-wood", "WD-WALL-2X6", out, say), ("06-wood", "WD-SHEATH-WALL", out, say), ("07-insulation", "WRB", out, say), ("07-insulation", "INS-BATT", out, say),
                ("07-cladding", "VINYL-SIDING", out * 0.85, say + ", less 15% for windows and doors; change it if the house gets another finish"),
                ("06-wood", "WD-WALL-2X4", inside * 9, f"{note}: the walls between the rooms, 9 ft high")]
    h = float((p.get("info") or {}).get("wall_height") or 12)
    out = [("09-drywall", "PART-362-2S", inside * h, f"{note}: the walls between the rooms, {h:g} ft high")]
    if kind == "building":
        q, say = lf * 12 * n * 0.75, f"{note}: three quarters of the outside wall, 12 ft high on each floor"
        out += [("05-metals", "CFMF-WALL", q, say), ("09-drywall", "DRY-SHEATH", q, say), ("07-insulation", "WRB", q, say), ("07-insulation", "INS-BATT", q, say), ("09-drywall", "PART-FURR", q, say + ", inside face"),
                ("04-masonry", "BRICK-VEN", q, say + "; change it if the building gets another finish")]
    return out


def _inner(p, f):
    """SF of the inside face of an opened house's outside walls, whose own objects bring no wall board: the edge of the floor on
    each floor, 8.5 ft high, less its glass walls. 0 for any other project, where the board is measured or drawn."""
    T = [x for x in p.get("takeoff") or [] if x.get("trade_form") != FORM and float(x.get("qty") or 0)]
    if not any(x.get("bim") not in (None, "", "model") for x in T) or any(x["code"] == "DRY-WOOD" for x in T):
        return 0.0
    return max(0.0, f["out_lf"] * max(1, f["floors"]) * 8.5 - sum(float(x["qty"]) for x in T if x["code"] == "CURTAIN-WALL"))


def _painted(p, f, kind, block=False):
    """SF of wall to paint. A house: the measured wall board, less the garage, the tile, and its doors, windows and openings (openings.py). Elsewhere: the walls round the rooms up to a
    9 ft ceiling, and never more than both faces of the partitions, which run above the ceiling. block: the block partitions
    instead, which take a filler coat."""
    T = [x for x in p.get("takeoff") or [] if x.get("trade_form") != FORM]
    q = lambda *codes: sum(float(x["qty"]) for x in T if x["code"] in codes)
    if kind == "house":
        whole = q("DRY-WOOD") + (float(p.get("board_out") or 0) if any(x["code"] == "DRY-WOOD" and x.get("method") == "geometry" for x in T) else 0)
        if not whole and bare(p):
            whole = f["room_lf"] * 8.5
        if _inner(p, f):
            whole = min(_inner(p, f) + 2 * q("PART-362-2S", "PART-600-2S"), f["room_lf"] * 8.5)
        return max(0.0, whole - openings.from_paint(p, f) - 4 * math.sqrt(f["garage_sf"]) * 9 - f["baths"] * 80)
    faces = 2 * q("PART-362-2S", "PART-600-2S") + q("PART-362-1S", "PART-FURR", "PART-SHAFT")
    seen = max(0.0, f["room_lf"] * 9 - f["restrooms"] * 90)
    if block:
        faces = max(0.0, min(2 * q("CMU-4", "CMU-6"), seen - faces))
    return min(faces, seen) if faces else seen if bare(p) and not block else 0.0


def figures(p, kind, typed=None):
    own = {}
    for k, v in (typed or {}).items():
        try:
            x = max(0.0, min(5e6, float(str(v).replace(",", ""))))
        except ValueError:
            continue
        if math.isfinite(x):
            own[k] = x
    return measured(p, kind, own)


def _concrete_frame(have):
    """The floor line of a building model that stands on concrete or block, or None: such a building has no steel frame to add."""
    if any(have.get(c, {}).get("bim") for c in ("CONC-COL", "PC-COL", "PC-BEAM", "CONC-WALL", "CMU-8", "CMU-10", "CMU-12")):
        return next((c for c in ("CONC-ELEV", "PC-HOLLOWCORE", "PC-DT") if have.get(c, {}).get("bim")), None)
    return None


def lines(p, kind=None, typed=None, base=None):
    """[{trade, trade_name, code, desc, unit, qty, how, unit_price, total, on, have}], in the order of the trades."""
    import engine
    A = engine.assemblies()
    kind = kind if kind in KINDS else kind_of(p)
    f = {k: v["value"] for k, v in figures(p, kind, typed).items()}
    if not f["floor_sf"] and not drawn_remodel(p):                      # nothing to work the rest out from: ask for it, don't guess a building
        return []
    base = base if base in BASEMENTS else base_of(p)
    raw = _house(f, base) if kind == "house" else _shed(f) if kind == "shed" else _commercial(f, kind == "building")
    if not f["floor_sf"]:                                               # new roofing or siding on a building that stands: what running the job takes
        raw = [("01-general", "GEN-DUMPSTER", 1, "one, until you say otherwise") if r[1] == "GEN-DUMPSTER" else r for r in raw if r[0] == "01-general"]
    drawn = not bare(p) or kind == "shed"                                # a shed's price holds its walls
    raw = raw if drawn or not f["floor_sf"] else raw + _bare_walls(p, f, kind)
    names, cost = trades.names(), p.get("unit_costs") or {}
    have = {}
    lot = lambda x: str(x.get("id") or "").startswith(("BM-DG-SITE-SHAPE-", "BM-DG-SITE-WALL-EXPORT-"))      # soil moved to shape the lot is not the backfill of the house
    for x in p.get("takeoff") or []:
        if x.get("trade_form") != FORM and float(x.get("qty") or 0) and not lot(x):
            have.setdefault(x["code"], x)
    saved = (p.get("finish") or {}).get("lines") or {}
    old, redone = remodel(p), drawn_remodel(p)
    bought = old and bool(_windows(p)[0])                               # a remodel's schedule that lists new windows: those are bought
    heat_pump = not any(c in have for c in _GAS) and any(x.get("bim") and x["code"] == "HV-SPLIT" and "heat pump" in f"{x.get('source') or ''} {x.get('basis') or ''} {x.get('desc') or ''}".lower() for x in p.get("takeoff") or [])      # a drawn house that burns no gas
    laid = [x for x in p.get("takeoff") or [] if x.get("bim") and x["code"].startswith("FLR-") and "floor area inside" in (x.get("basis") or "")]      # rooms of a model that name their floors
    if not laid:                                                        # an opened building whose floor finishes are objects of their own
        laid = sorted((x for x in p.get("takeoff") or [] if x.get("bim") not in (None, "", "model") and x["code"].startswith("FLR-")), key=lambda x: -float(x.get("qty") or 0))
    laid = laid[0]["code"] if laid and sum(float(x["qty"]) * (9 if x.get("unit") == "SY" else 1) for x in laid) >= f["floor_sf"] / 2 else None
    food = kind != "house" and any(x.get("bim") and x["code"] == "FS-HOODFIRE" for x in p.get("takeoff") or [])      # a restaurant drawn with its kitchen: no break room, and few computers
    shop = drawn_as(p) == "store"
    dry = kind != "house" and drawn_as(p) and not p["drawings"]["brief"].get("sprinklers") and not any(c.startswith("FP-") for c in have)
    row_home = any(str(x.get("id") or "").startswith("BM-DG-PARTY-") for x in p.get("takeoff") or [])      # a drawn townhouse: its lot, paving and pipes to the street serve the whole row
    part = next((x for m in (p.get("bim_sent") or {}).values() for x in m.get("floors") or [] if x.get("shared") and x.get("edge")), None) if row_home else None
    free = max(0.0, 1 - part["shared"] / part["edge"]) if part else 1      # how much of the outside edge is not shared with the next homes
    windows = {x["window"] for x in p.get("takeoff") or [] if x.get("window")}      # trades priced in their own window (windowsin.py)
    low = kind == "shed" and f["floor_sf"] <= 12000                      # storage and factory floors need them past 12,000 SF (building code, 903.2.4 and 903.2.9)
    out = []
    for row in raw:
        trade, code, q, how = row[:4]
        if low and code.startswith("FP-"):
            how += "; off, because the model building code asks for sprinklers in a warehouse or shop past 12,000 SF"
        if row_home and code in _LOT:
            how = "off, because the homes of a row share this work. Tick it if this job pays for it: " + how
        if row_home and code in ("INS-FDN", "UNDERDRAIN-6", "ROOF-ICE"):       # the ground and the eaves are only at the walls that face outside
            q, how = q * free / (.55 if code == "ROOF-ICE" else 1), how + ", without the walls shared with the next homes"
        if dry and code.startswith("FP-"):
            how = "off, because the drawings were made for a building without sprinklers. Tick it if the building has them"
        if food and code in ("CW-PLAM", "CW-CTOP", "PL-SINK") and code not in saved:
            continue
        if food and code == "DATA-DROP":
            q, how = 6, "register, kitchen printer, card reader, office, cameras and wireless"
        if shop and code == "DATA-DROP":                               # its counter's drops are drawn, and nobody sits at a desk on the sales floor
            q, how, row = 6, "wireless, cameras, phone, music and the back room; those of the sales counter are in your building model", (*row[:4], True)
        if code in ("PNT-WALL", "PNT-WALL-RES"):
            q = _painted(p, f, kind)
            if kind == "house" and _inner(p, f):
                how = "the walls round the rooms 8.5 ft high, without the tile and the doors and windows"
        elif kind == "house" and code in ("DRY-WOOD", "PNT-CLG") and _inner(p, f):
            lid = sum(float(x["qty"]) for x in p["takeoff"] if x.get("bim") and x["code"] in ("CLG-ACT", "CLG-WOOD", "CLG-ACT-HI"))
            q = max(0.0, q - lid) + (_inner(p, f) if code == "DRY-WOOD" else 0)
            how = ("the ceilings, and the inside of the outside walls 8.5 ft high" if code == "DRY-WOOD" else "the ceilings") + (f"; less {lid:,.0f} SF of tile or wood ceiling in your building model" if lid else "")
        elif kind == "house" and code == "DRY-WOOD" and not drawn:
            q, how = q + f["room_lf"] * 8.5, "nothing is drawn yet: the ceilings, and the walls round the rooms 8.5 ft high"
        elif kind != "house" and code == "PNT-CMU":
            q = 0 if have.keys() & {"PNT-CMU", "PNT-WALL", "PNT-HP"} else _painted(p, f, kind, True)
        elif kind != "house" and code == "PNT-CLG":
            q = sum(float(x["qty"]) for x in p.get("takeoff") or [] if x["code"] == "CLG-GWB" and x.get("bim") not in (None, "", "model"))
        q = math.ceil(q - 1e-9) if A.get(code, {}).get("unit") in ("EA", "SF", "LF", "LB", "CY") else round(q, 1)
        if code not in A or q <= 0 or code in _GAS and heat_pump and code not in saved:
            continue
        near = [x for x in p.get("takeoff") or [] if x["code"] in (code, *_ALSO.get(code, ())) and x.get("trade_form") != FORM and not lot(x)]
        some = sum(float(x.get("qty") or 0) for x in near) if near and all(x.get("bim") and A.get(x["code"], {}).get("unit") == A[code]["unit"] for x in near) else 0
        if 0 < some < 0.2 * q:                                         # a model with seven wall lights is not a lit building
            q, how, row = math.ceil(q - some), f"{how}; less {some:,.0f} in your building model", (*row[:4], True)
        lids = code == "DRY-WOOD" and any(x.get("bim") and (x["code"] == "CLG-GWB" or x["code"] == code and "ceiling area" in (x.get("basis") or "")) for x in near + [y for y in p.get("takeoff") or [] if y["code"] == "CLG-GWB"])
        also = len(row) > 4 and not lids                                            # another part of an item that is measured already
        dup = None if also else ("DRY-WOOD" if "DRY-WOOD" in have else "CLG-GWB") if lids else next((c for c in (code, *_ALSO.get(code, ())) if c in have), None)
        dup = dup or (laid if code.startswith("FLR-") else None)
        if code in ("STL-STRUCT", "STL-JOIST", "STL-DECK") and _concrete_frame(have):
            dup = _concrete_frame(have)
            how = f"{row[3]}; off, because the floors of your building model are concrete" if code == "STL-STRUCT" else how
        u = cost.get(code) or [0, 0]
        s = saved.get(code) or {}
        if s.get("qty") is not None:
            q, how = s["qty"], how + "; the quantity is yours"
        if trade in windows:
            how = "off, because this trade's window is in the estimate"
        there = old and (trade in _THERE or code in _THERE_ITEMS) and not (bought and code in ("WIN-VINYL", "WD-WINTRIM")) or redone and trade != "01-general" and code not in _BRINGS
        out.append({"trade": trade, "trade_name": names.get(trade, trade), "code": code, "desc": A[code]["desc"], "unit": A[code]["unit"], "qty": q, "how": how,
                    "unit_price": round(u[0] + u[1], 2), "total": round(q * (u[0] + u[1]), 2), "on": False if trade in windows else bool(s["on"]) if "on" in s else not dup and not there and not ((dry or low) and code.startswith("FP-")) and not (row_home and code in _LOT),
                    "have": have[dup]["desc"] if dup else "", "there": there})
    order = list(dict.fromkeys(r["trade"] for r in out))
    order.sort()
    return sorted(out, key=lambda r: order.index(r["trade"]))


# ---------------------------------------------------------------- what the total lacks
_USUAL = {"house": ["31-earthwork", "03-concrete", "06-wood", "07-roofing", "07-insulation", "08-glazing", "08-openings", "09-drywall", "09-flooring", "09-painting", "22-plumbing", "23-hvac", "26-electrical"],
          "building": ["31-earthwork", "03-concrete", "05-metals", "07-roofing", "08-glazing", "08-openings", "09-drywall", "09-ceilings", "09-flooring", "09-painting", "22-plumbing", "23-hvac", "26-electrical"],
          "shed": ["31-earthwork", "03-concrete", "05-metals", "07-roofing", "08-openings", "22-plumbing", "23-hvac", "26-electrical"],
          "fitout": ["09-drywall", "08-openings", "09-ceilings", "09-flooring", "09-painting", "22-plumbing", "23-hvac", "26-electrical"]}


# A trade can have a line and still lack its main part: (the kinds, id, name, any of these items settles it)
_PARTS = [("house", "06-wood", "Floor and roof framing", ("WD-TRUSS", "WD-RAFTER", "WD-IJOIST", "CFMF-TRUSS", "STL-JOIST")),
          ("house building", "08-glazing", "Windows and storefront", ("WIN-VINYL", "WIN-ALUM", "SF-ALUM", "CURTAIN-WALL"))]


def applies(p):
    """This page is for a building read from its plans, not for site work, one trade's bid or a project priced in a model window."""
    import store
    i = p.get("info") or {}
    return not i.get("bid_trade") and store.build_of(i.get("kind")) in ("retail", "gc", "store")


def missing(p):
    """[{id, name}]: trades a building like this one needs that have no priced line and were not marked as left out."""
    if not applies(p) or not (p.get("takeoff") or _live(p)):
        return []
    import engine
    p = {**p, "takeoff": p.get("takeoff") or []}
    A, csi = engine.assemblies(), trades.csi_index()
    got = {trades.trade_of_line(x, A, csi) for x in p["takeoff"] if float(x.get("qty") or 0)}
    codes = {x["code"] for x in p["takeoff"] if float(x.get("qty") or 0)}
    got |= {"09-ceilings"} if codes & {"CLG-GWB", "CLG-ACT"} else set()                   # a gypsum board ceiling is the drywaller's, and a ceiling
    got |= {"05-metals", "07-roofing"} if "PEMB" in codes else set()                      # a metal building comes with its frame and roof
    names, left, kind = trades.names(), set((p.get("finish") or {}).get("left_out") or []), kind_of(p)
    part = {t: n for ks, t, n, any_of in _PARTS if kind in ks.split() and not codes & set(any_of)}
    there = _THERE | {"08-glazing", "07-insulation"} if remodel(p) else set()
    if there:
        part = {}
    if drawn_remodel(p):
        return []
    return [{"id": t, "name": part.get(t) or names.get(t, t)} for t in _USUAL[kind] if t not in left and t not in there and (t not in got or t in part)]


def unused(p):
    """{"lines": n, "amount": $, "names": [the largest]} when a building job never went through this page and has no general
    requirements: no superintendent, permit, dumpster or cleaning is in its price. None once the page was used, or when that
    trade is marked as not in the price."""
    if not applies(p) or not p.get("takeoff") or p.get("finish"):
        return None
    import engine
    A, csi = engine.assemblies(), trades.csi_index()
    if any(trades.trade_of_line(x, A, csi) == "01-general" for x in p["takeoff"] if float(x.get("qty") or 0)):
        return None
    L = sorted((r for r in lines(p) if r["on"] and r["total"] > 0), key=lambda r: -r["total"])
    if not any(r["trade"] == "01-general" for r in L):
        return None
    return {"lines": len(L), "amount": round(sum(r["total"] for r in L)), "names": [r["desc"].split(",")[0].split(" (")[0] for r in L[:4]]}


# What a building price usually leaves out: (the wording for the client, item codes and trades that mean it is in the price,
# the kinds it is offered for). Offered when nothing in the takeoff covers it; the person keeps or drops each one.
_OUT = [("Architect's and engineer's fees", (), (), "house building fitout"),
        ("Building permit and plan review fees", ("GEN-PERMIT",), (), "house building fitout"),
        ("Utility company charges and connection fees", ("UTIL-FEES",), (), "new"),
        ("Testing for and removal of asbestos, lead paint, mold and other hazardous material", ("ABATE-", "HAZ-"), ("02-abatement",), "remodel fitout"),
        ("Special inspections and material testing", ("GEN-TESTING",), (), "building fitout"),
        ("Rock removal, pumping of ground water and replacement of poor or contaminated soil", ("ROCK-", "DEWATER"), ("31-dewater",), "ground"),
        ("Repair of hidden damage found once walls, floors or ceilings are opened", (), (), "remodel"),
        ("Changes to the building's structure, roof and outside walls", ("STL-", "ROOF-"), (), "fitout"),
        ("Fire sprinklers", ("FP-",), ("21-fire",), "building fitout"),
        ("Fire alarm", ("FA-",), (), "building fitout"),
        ("Phone, data, security and sound systems", ("DATA-", "SEC-", "AV-"), ("27-communications", "28-security"), "house building fitout"),
        ("Kitchen and laundry appliances", ("APPL-", "FS-", "EQ-LAUNDRY"), (), "house"),
        ("Furniture, window coverings and loose equipment", ("BLINDS", "ROLLER-", "SHADE-"), ("12-furnishings",), "house building fitout"),
        ("Signs on the outside of the building", ("SIGN-EXT", "SIGN-LETTER"), (), "building fitout"),
        ("Driveway, walks, landscaping, fences and other work outside the building", (), ("32-paving", "32-landscape", "32-fence", "32-walls"), "house building"),
        ("Exam tables, medical and lab equipment, medical gas and shielding for x-rays", (), (), "clinic"),
        ("Overtime, night and weekend work", (), (), "house building fitout")]


def drawn_as(p):
    """"store", "office", "restaurant" or "clinic" when the price holds a fit-out laid out in Make drawings, else ""."""
    d = p.get("drawings") or {}
    use = str((d.get("brief") or {}).get("use") or "")
    return use if use in ("store", "office", "restaurant", "clinic") and (d.get("made") or {}) and any(x.get("bim") for x in p.get("takeoff") or []) else ""


def usual_out(p):
    """[wording]: what this building's price does not cover, to start the client's list of exclusions from."""
    if not applies(p) or not p.get("takeoff"):
        return []
    import engine
    A, csi, kind = engine.assemblies(), trades.csi_index(), {kind_of(p)} | ({"remodel"} if remodel(p) else set()) | {drawn_as(p)}
    kind |= {"building"} if "shed" in kind else set()
    T = [x for x in p["takeoff"] if float(x.get("qty") or 0)]
    codes, got = [str(x.get("code") or "") for x in T], {trades.trade_of_line(x, A, csi) for x in T}
    if kind & {"house", "building"} and ("remodel" not in kind or "31-earthwork" in got):         # new roofing digs no hole
        kind.add("ground")
    if kind & {"house", "building"} and "remodel" not in kind:
        kind.add("new")
    return [say for say, starts, ids, kinds in _OUT
            if kind & set(kinds.split()) and not got & set(ids) and not (starts and any(c.startswith(starts) for c in codes))]


def twice(p):
    """{"lines": n, "amount": $} when the building model and the other takeoff lines price the same work: the same line
    codes come from both, so the total holds that work two times. Fewer than three shared codes is taken as meant, and so is a
    quantity of this page that is what the model leaves ("less 7 in your building model")."""
    bim, rest = {}, {}
    for x in p.get("takeoff") or []:
        if float(x.get("qty") or 0) and x.get("code") and not re.search(r"; less [\d,]+ in your building model", str(x.get("basis") or "")):
            d = bim if x.get("bim") else rest
            d[x["code"]] = d.get(x["code"], 0.0) + float(x.get("total") or 0)
    both = [c for c in bim if c in rest]
    if len(both) < 3:
        return None
    return {"lines": len(both), "amount": round(sum(min(bim[c], rest[c]) for c in both), 2)}


def left_out(p):
    names = trades.names()
    return [names.get(t, t) for t in (p.get("finish") or {}).get("left_out") or []]


def state(p, kind=None, typed=None, base=None):
    s = p.get("finish") or {}
    kind = kind if kind in KINDS else kind_of(p)
    typed = s.get("typed") if typed is None else typed
    base = base or s.get("base") or base_of(p)
    M = figures(p, kind, typed)
    L = lines(p, kind, typed, base)
    now = {}
    for x in p.get("takeoff") or []:
        if x.get("trade_form") == FORM:
            now[x["code"]] = now.get(x["code"], 0) + 1
    usual = _USUAL[kind]
    names = trades.names()
    return {"applies": applies(p), "remodel": remodel(p), "drawn_remodel": drawn_remodel(p), "kind": kind, "kinds": KINDS, "base": base, "bases": BASEMENTS, "figures": [{"key": k, "label": l, "unit": u, **M[k]} for k, l, u, ks in FIGURES if k in M],
            "lines": L, "missing": missing(p), "left_out": s.get("left_out") or [], "usual": [{"id": t, "name": names.get(t, t)} for t in usual], "added": len(now),
            "total": (p.get("totals") or {}).get("total") or 0, "direct": (p.get("totals") or {}).get("direct") or 0}


def apply(p, d):
    """d: {kind, base, typed: {figure: value}, lines: {code: {on, qty}}, left_out: [trade]}. Replaces this page's own lines."""
    kind = d.get("kind") if d.get("kind") in KINDS else kind_of(p)
    base = d.get("base") if d.get("base") in BASEMENTS else base_of(p)
    typed = {k: v for k, v in (d.get("typed") or {}).items() if any(k == f[0] for f in FIGURES) and v not in (None, "")}
    names = trades.names()
    windows = {x["window"] for x in p.get("takeoff") or [] if x.get("window")}
    was = (p.get("finish") or {}).get("lines") or {}
    of = {r["code"]: r["trade"] for r in lines(p, kind, typed, base)} if windows else {}
    keep = {}
    for code, x in (d.get("lines") or {}).items():
        if not isinstance(x, dict):
            continue
        if of.get(str(code)) in windows:                               # switched off by the trade's window: what was chosen before stays
            if str(code) in was:
                keep[str(code)] = was[str(code)]
            continue
        keep[str(code)] = {"on": bool(x.get("on"))}
        if x.get("qty") not in (None, ""):
            q = trades._num(x["qty"])
            if q > 0:
                keep[str(code)]["qty"] = q
    p["finish"] = {"kind": kind, "base": base, "typed": typed, "lines": keep, "left_out": [t for t in d.get("left_out") or [] if t in names],
                   "updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
    new = [{"id": f"FN-{r['code']}", "code": r["code"], "desc": r["desc"], "unit": r["unit"], "qty": r["qty"], "raw_qty": r["qty"], "method": "manual",
            "basis": f"Starting quantity from Finish the estimate: {r['how']}"[:240], "confidence": "medium", "corr_factor": 1.0, "corr_n": 0, "alt": [],
            "mat_unit": 0.0, "lab_unit": 0.0, "trade": r["trade"], "trade_form": FORM} for r in lines(p, kind, typed, base) if r["on"]]
    p["takeoff"] = [x for x in p.get("takeoff") or [] if x.get("trade_form") != FORM] + new
    if not float((p.get("info") or {}).get("gsf") or 0) and new:       # so the page can show a price per SF
        p["info"]["gsf"] = figures(p, kind, typed)["floor_sf"]["value"]
    return new
