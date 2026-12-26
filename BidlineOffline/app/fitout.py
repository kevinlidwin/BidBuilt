"""Lays out a tenant fit-out, a store or an office suite inside an existing one-story shell, as ordinary objects of the building
modeler. drawgen.py calls it for briefs whose use is not a house; fitsheets.py draws the sheets. restaurant.py and
clinic.py hold what a restaurant and a clinic have of their own.

Store: a sales floor behind the storefront, then a back hall to the rear exit with the stock room on one side and restrooms on the
other. Office: conference and reception at the front, private offices along the side walls, open desks between them, and a rear
band with break room, storage, restrooms and the hall to the rear exit. Many sizes and arrangements are tried and scored on the
room sizes BidLine has learned, on their shape and on what the user has kept or passed over. Nothing is copied from a plan.

Lengths are feet. x runs along the storefront, y from the storefront to the back, both from the outside corner of the suite."""
import heapq
import math
import re
import sys

import numpy as np

import bim
import clinic
import restaurant

TP = 4.875 / 12         # new partition
TD = 7.25 / 12          # existing side wall
TF = 8 / 12             # existing front and rear wall
TOP = 14.0              # underside of the roof deck
CEIL = 9.0
PART = 9.5              # new partitions stop above the ceiling
WR = 7.75               # clear width of a restroom
HALL = 5.0              # clear width of the back hall
WIDE_HALL = 5.6         # the same past 50 people, so 44 in stay clear beside the drinking fountain
MOST = 100              # people in an office suite with four single restrooms
OFF = 11.5              # clear depth of a private office
PRIVATE = "Conference room", "Break room"
# common model-code figures, to be confirmed for the place: floor area for each person, and what one exit or toilet may serve
LOAD = {"sales": 60, "business": 150, "back": 300, "assembly": 15, "dining": 15, "kitchen": 200}
ONE_EXIT, TRAVEL = 49, {"store": (200, 250), "office": (200, 300), "restaurant": (200, 250), "clinic": (200, 300)}
SHARED_TOILET = {"store": 100, "office": 25, "restaurant": 15, "clinic": 25}
WC_PER = {"store": 500, "office": 25, "restaurant": 75, "clinic": 25}
CLEAR = 34 / 12         # what a 3 ft leaf leaves open

_t = lambda id_, kind, name, color, cost, **k: {"id": id_, "kind": kind, "name": name, "color": color, "cost": cost, **k}
TYPES = [
    _t("FT-DEMISE", "wall", "Existing side wall", "#C4C2BA", [], thick=7.25, ext=True, layers=[{"name": "Existing wall, left in place", "t": 7.25}]),
    _t("FT-FRONT", "wall", "Existing front wall", "#B9A596", [], thick=8, ext=True, layers=[{"name": "Existing masonry, cleaned", "t": 8}]),
    _t("FT-REAR", "wall", "Existing rear wall", "#C4C2BA", [], thick=8, ext=True, layers=[{"name": "Existing masonry, left in place", "t": 8}]),
    _t("FT-SLAB", "floor", "Existing concrete slab", "#CFCFCB", [], thick=6, layers=[{"name": "Existing concrete", "t": 6}]),
    _t("FT-AL-6070", "door", "Aluminum entrance doors, pair 6'-0\" x 7'-0\"", "#6EA6C8", [["DOOR-ALUM", "count", 2]], w=6, h=7, leaf=2, glass=True),
    _t("FT-OPEN6", "door", "Cased opening, 6'-0\" x 8'-0\"", "#E9E4DA", [], w=6, h=8, leaf=0),
    _t("FT-OPEN5", "door", "Cased opening, 4'-6\" x 8'-0\"", "#E9E4DA", [], w=4.5, h=8, leaf=0),
    _t("FT-CURTAIN", "door", "Fitting room opening with curtain, 3'-0\" x 7'-0\"", "#E9E4DA", [], w=3, h=7, leaf=0),
    _t("FT-SFW", "window", "Storefront glass, tempered", "#7FB2CF", [["SF-ALUM", "area", 1], ["SEAL-EXT", "trim", 1]], w=8, h=8.5, sill=.5, glass=True),
    _t("FT-GLASS", "window", "Interior glass panel, tempered", "#A9D0E0", [["SF-ALUM", "area", 1]], w=4, h=6.5, sill=.5, glass=True),
    _t("FT-GONDOLA", "item", "Floor shelving, two sided", "#D8CDB8", [], w=12, d=3, h=4.5, z=0),
    _t("FT-WALLSH", "item", "Wall shelving", "#D8CDB8", [], w=12, d=1.5, h=7, z=0),
    _t("FT-TABLE", "item", "Display table", "#D8CDB8", [], w=5, d=3, h=2.8, z=0),
    _t("FT-CASH", "item", "Checkout counter with 36 in low section", "#B98F62", [["CW-PLAM", "width", 1], ["CW-CTOP", "width", 1]], w=8, d=2.5, h=3, z=0),
    _t("FT-BACK", "item", "Back counter", "#B98F62", [["CW-PLAM", "width", 1], ["CW-CTOP", "width", 1]], w=8, d=1.75, h=3, z=0),
    _t("FT-STOCK", "item", "Stock shelving", "#C9CED1", [], w=8, d=1.5, h=7, z=0),
    _t("FT-SEAT", "item", "Fitting room bench", "#B98F62", [], w=3.5, d=1.75, h=1.5, z=0),
    _t("FT-DESK", "item", "Desk and chair", "#CDB89A", [], w=5.5, d=2.5, h=2.5, z=0),
    _t("FT-WS", "item", "Workstations, two people", "#CDB89A", [], w=6, d=5, h=3.5, z=0),
    _t("FT-RECEPT", "item", "Reception desk with 36 in low section", "#B98F62", [["CW-PLAM", "width", 1], ["CW-CTOP", "width", 1]], w=7, d=2.5, h=3.5, z=0),
    _t("FT-CONF", "item", "Conference table", "#CDB89A", [], w=8, d=4, h=2.5, z=0),
    _t("FT-LUNCH", "item", "Lunch table", "#CDB89A", [], w=3, d=3, h=2.5, z=0),
    _t("FT-SOFA", "item", "Waiting chairs", "#9FB4C0", [], w=6, d=2.3, h=2.7, z=0),
    _t("FT-REF", "item", "Refrigerator, 36 in", "#DDE1E3", [], w=3, d=2.6, h=5.8, z=0),
    _t("FT-MOP", "item", "Service sink, 24 x 24 in", "#F4F6F7", [["PL-MOP", "count", 1]], w=2, d=2, h=1, z=0, sys="Plumbing"),
    _t("FT-DF", "item", "Drinking fountain, high and low", "#F4F6F7", [["PL-DF", "count", 1]], w=3, d=1.5, h=1, z=2.3, sys="Plumbing"),
    _t("FT-BAR", "item", "Grab bars, one set", "#C9CED1", [], w=3.5, d=.15, h=.12, z=2.8),
    _t("FT-EXIT", "item", "Exit sign with battery", "#E98A8A", [["LT-EXIT", "count", 1]], w=1, d=.2, h=.7, z=7.6, sys="Life safety"),
    _t("FT-EM", "item", "Emergency light with battery", "#E98A8A", [["LT-EM", "count", 1]], w=1, d=.35, h=.5, z=7.6, sys="Life safety"),
    _t("FT-FE", "item", "Fire extinguisher on a bracket", "#D65745", [], w=.5, d=.5, h=1.6, z=2.4, sys="Life safety"),
    _t("FT-DATA", "item", "Data outlet, two jacks", "#7FA7D8", [["DATA-DROP", "count", 1]], w=.3, d=.2, h=.4, z=1.3, sys="Power"),
    _t("FT-JBOX", "item", "Junction box for a sign, furniture or equipment", "#F0B95B", [["EL-EQUIP-CONN", "count", 1]], w=.4, d=.4, h=.4, z=0, sys="Power"),
]
KINDS = {"store": "Store", "office": "Office suite", "restaurant": "Restaurant", "clinic": "Clinic"}
MANY = {"store": "stores", "office": "office suites", "restaurant": "restaurants", "clinic": "clinics"}
ROOM_KEYS = {"office": "Private offices", "conference": "Conference room", "reception": "Reception", "breakroom": "Break room"}
FEATURES = {"s_deep": "a narrow, deep store", "s_cash": "the checkout by the front door", "s_center": "the entrance in the middle of the storefront", "s_stock": "a large stock room",
            "o_deep": "a narrow, deep office suite", "o_two": "private offices on both sides", "o_front": "a deep front band with reception and conference", "o_offices": "roomy private offices", **restaurant.FEATURES, **clinic.FEATURES}
LIMIT = {"store": (900, 6000, 2000), "office": (1500, 6500, 2400), "restaurant": restaurant.LIMIT, "clinic": clinic.LIMIT}
half = lambda x: round(x * 2) / 2
OTHER = r"\b(?:warehouse|salon|gym|daycare|fit[\s-]*out)\b"
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "a": 1, "an": 1}
_NUM = r"\b(\d+|" + "|".join(sorted(_WORDS, key=len, reverse=True)) + r")\b[\s-]*"


_KIND = r"(?:building|strip(?:\s+(?:mall|center))?|plaza|shopping\s+center|center|mall)\b"
WHOLE = r"\b(\d{2,3}(?:\.\d+)?)\s*[\s-]?(?:ft|feet|foot|')[\s-]*(?:wide|long)?\s+(?:\w+\s+)?" + _KIND + "|" + _KIND + r"\s+(?:that is|which is|of|,)?\s*(\d{2,3}(?:\.\d+)?)\s*(?:ft|feet|foot|')\s*(?:wide|long)"
FORMER = r"\b(?:former|old|previous|existing|vacated|closed)\s+(?:retail\s+)?(store|shop|boutique|showroom|offices?|restaurant|diner|caf(?:e|\u00e9)|clinic|(?:doctor(?:'?s)?|dental|medical) office)\b(?:\s+(?:space|suite))?"


FOOD = r"\b(?:restaurants?|diners?|bistros?|eater(?:y|ies)|pizzerias?|taquerias?|steak\s?house|grill|caf(?:e|\u00e9)s?|coffee\s*(?:shop|house|bar)|burger|sandwich shop|deli|bakery|(?:ice cream|donut|doughnut|bagel|juice) (?:shop|parlor|bar|place)|(?:sports )?bar (?:and|&) grill|pizza (?:shop|place)|fast[\s-]*(?:food|casual)|dining room for|(?:table|counter)[\s-]*service)\b"


CARE = r"\b(?:clinics?|urgent care|primary care|health (?:center|centre)|(?:doctor|physician|dentist|pediatrician|dermatologist)(?:'?s'?)? (?:office|suite|practice)s?|(?:medical|dental|pediatric|family|doctors'?) (?:office|suite|practice)s?|pediatrics|dentist|exam(?:ination)? rooms?)\b"


def kind_of(t):
    """What kind of building a sentence is about. A store in a former office is a store."""
    new = re.sub(FORMER, " ", t)
    if new != t and re.search(r"\b(?:store|shop|retail|boutique|storefront|showroom|offices?|coworking|workspace)\b|" + FOOD + "|" + CARE, new):
        t = new
    head = re.split(r"\bwith\b", t)[0]                                  # what a building has comes after what it is: a store with a cafe is a store
    if head != t and not re.search(FOOD, head) and re.search(FOOD, t) and re.search(r"\b(?:store|shop|retail|boutique|showroom|offices?|coworking|workspace|house|home|bed(?:room)?s?)\b", head):
        return kind_of(head)
    if re.search(CARE, t) and not re.search(r"\b(?:house|home|bed(?:room)?s?|store|shop|retail|boutique)\b|" + FOOD, head):
        return "clinic"
    house = re.search(r"\b(?:house|home|bed(?:room)?s?|garage)\b", t) and not re.search(r"\bhome (?:goods|decor|improvement)\b", t)
    if house and not re.search(FOOD, t):
        return "house"
    if re.search(FOOD, t):
        return "restaurant"
    if re.search(r"\b(?:store|shop|retail|boutique|storefront|fitting rooms?|sales floor|showroom)\b", t):
        return "store"
    return "office" if re.search(r"\b(?:offices?|suite|conference rooms?|coworking|workspace)\b", t) else "house"


EXTRAS = {"clinic": ((r"\b(?:x[\s-]?ray|radiology|imaging|mri|ct scan\w*|mammogra\w+)\b", "an x-ray or imaging room, with the lead in its walls"), (r"\b(?:operating room|surgery (?:center|suite|room)|surgical|recovery room)\b", "operating and recovery rooms"), (r"\b(?:dental|dentists?)\b", "dental chairs and their plumbing (BidLine draws exam rooms with tables in their place)"),
                     (r"\bpharmacy\b", "a pharmacy"), (r"\b(?:medical gas(?:es)?|oxygen)\b", "medical gas"), (r"\b(?:vet|veterinar\w+|animal|pet)\b", "kennels and rooms for animals"), (r"\b(?:physical therapy|rehab\w*|dialysis|infusion)\b", "treatment floors for therapy, dialysis or infusion")),
          "store": ((r"\bkitchen\b|" + FOOD, "a kitchen or cafe"),), "office": ((r"\bserver room\b", "a server room"), (FOOD, "a cafe")),
          "restaurant": ((r"\b(?:liquor|cocktail|wine|full|sushi|sports)\s+bar\b|\bbar (?:and|&) grill\b|\bbar seat|\bpub\b|\btavern\b", "a bar"), (r"\bdrive[\s-]*(?:thru|through)\b", "a drive-through"), (r"\b(?:patio|outdoor|sidewalk)\b", "outdoor seating"), (r"\bpizza oven|wood[\s-]*fired", "a pizza or wood-fired oven"),
                         (r"\bcoffee\b|\bcaf(?:e|\u00e9)\b|\bbakery\b|\b(?:ice cream|donut|doughnut|bagel|juice) (?:shop|parlor|bar|place)\b", "a counter with little or no cooking (BidLine draws a full kitchen with a hood)"))}


def read_brief(t, use):
    """({field: value}, [what is not drawn]) from a sentence about a store, an office suite, a restaurant or a clinic."""
    out, cannot = {"use": use}, []
    num = lambda s: _WORDS.get(s) or int(s)
    m = re.search(r"(\d{3,5})\s*(?:sf|sq\.?\s*f(?:ee|oo)?t\.?|square[\s-]*f(?:ee|oo)t|s\.f\.)", t)
    if m:
        out["sf"] = int(m.group(1))
    m = re.search(r"\b(\d{2,3}(?:\.\d+)?)\s*(?:ft|feet|foot|')?\s*(?:x|by)\s*(\d{2,3}(?:\.\d+)?)\b", t)
    if m:
        out["width"], out["depth"] = float(m.group(1)), float(m.group(2))
        out.pop("sf", None)
    pairs = [("baths", r"(?:restrooms?|toilet rooms?|bathrooms?)")] + ([("fitting", r"(?:fitting|dressing|changing) rooms?")] if use == "store" else [("seats", r"(?:\w+\s+)?(?:seats?\b|seating|people|persons|guests|diners\b|covers\b)")] if use == "restaurant" else [("exams", r"(?:exam(?:ination)?|treatment|patient) rooms?"), ("offices", r"(?:provider |private |doctor(?:'?s'?)? |physician(?:'?s'?)? )?offices?\b(?! (?:suite|with))")] if use == "clinic" else [("offices", r"(?:private |closed |enclosed )?offices\b(?! suite)|\b(?:private|closed|enclosed) office\b"), ("confs", r"(?:conference|meeting) rooms?")])
    if use == "restaurant":
        m = re.search(r"\b(?:seats?|seating(?: for)?|room for|serves)\s+(\d{2,3})\b", t)
        if m:
            out["seats"] = int(m.group(1))
            pairs.pop()
    for k, rx in pairs:
        m = re.search(_NUM + "(?:" + rx + ")", t)
        if m:
            out[k] = num(m.group(1))
        elif re.search(r"\b(?:no|without)\s+(?:a\s+)?(?:" + rx + ")", t):
            out[k] = 0
        elif k == "fitting" and re.search(rx, t):
            out[k] = 2
    if use == "restaurant":
        m = re.search(r"\b(counter|quick|table|full|wait(?:er|ress)?|fast)[\s-]*(?:service|casual|food)\b|\border at (?:the|a) counter\b|\b(?:sandwich shop|deli|coffee|caf(?:e|\u00e9)|burger|taqueria|bakery|(?:ice cream|donut|doughnut|bagel|juice) (?:shop|parlor|bar|place))\b", t)
        if m:
            out["service"] = "table" if m.group(1) and m.group(1)[0] in "tw" or m.group(1) == "full" else "counter"
    if use == "clinic":
        if re.search(r"\bprocedure rooms?\b", t):
            out["procedure"] = not re.search(r"\b(?:no|without)\s+(?:a\s+)?procedure", t)
        for k, (a, z) in (("exams", clinic.EXAMS), ("offices", clinic.OFFICES)):
            if out.get(k, a) > z:
                cannot.append(f"more than {z} {'exam rooms' if k == 'exams' else 'provider offices'}")
    if re.search(r"\bsprinkler", t):
        out["sprinklers"] = not re.search(r"\b(?:no|without|not)\s+(?:\w+\s+)?sprinkler", t)
    was = re.search(FORMER, t)
    if was and re.sub(FORMER, " ", t) != t and kind_of(t) == use and re.search(r"\b(?:store|shop|retail|boutique|storefront|showroom|offices?|suite)\b|" + FOOD + "|" + CARE, re.sub(FORMER, " ", t)):
        out["old"] = "office" if was.group(1).startswith(("office", "clinic")) or was.group(1).endswith("office") else "store"
    elif re.search(r"\b(?:demolition|demolish|demo|gut(?:ted)?|tear[\s-]*out|strip[\s-]*out)\b", t):
        out["old"] = {"restaurant": "store", "clinic": "office"}.get(use, use)
    if re.search(r"\b(?:no|without)\s+(?:any\s+)?(?:demolition|demo)\b|\b(?:empty|vanilla|bare|white[\s-]*box)\s+(?:shell|space|box)", t):
        out["old"] = ""
    m = re.search(WHOLE, t)
    if m:                                                             # the building around the suite, and where in it
        out["bldg"] = float(next(v for v in m.groups() if v))
        at = re.search(r"\b(\d{1,3}(?:\.\d+)?)\s*(?:ft|feet|foot|')\s*from\s+(?:the|its)\s+left(?:\s+end)?\b", t)
        if at:
            out["bldg_left"] = float(at.group(1))
        end = re.search(r"\b(left|right)(?:[\s-]*hand)?\s+end\b", t) if not at else None
        if end or re.search(r"\bin the (?:middle|center)\b", t):
            out["bldg_at"] = end.group(1) if end else "middle"
    if "mirror" in t:
        out["mirror"] = True
    for rx, what in ((OTHER, "salons and warehouses"), (r"\b(?:two|2|three|3)[\s-]*(?:story|storey|stories|floors?|level)|mezzanine", "more than one floor"), *EXTRAS[use]):
        if re.search(rx, re.sub(FORMER, " ", t)):
            cannot.append(what)
    if was and was.group(1).startswith(("restaurant", "diner", "caf")):
        cannot.append("the old kitchen that comes out (an old store is taken out in its place)")
    return out, cannot


def clean_brief(b, n, err):
    """The fields of a fit-out brief. n reads one number with its limits; err is the exception to raise."""
    use = b["use"]
    lo, hi, usual = LIMIT[use]
    out = {"use": use, "name": str(b.get("name") or "").strip()[:80], "text": str(b.get("text") or "")[:600], "sf": 0, "width": 0, "depth": 0, "baths": int(n("baths", 0, 4 if use == "office" else 2, 0)), "sprinklers": bool(b.get("sprinklers")),
           "mirror": bool(b.get("mirror")), "old": b["old"] if b.get("old") in ("store", "office") else "", "seed": int(n("seed", 0, 9999, 0))}
    if b.get("sf") not in (None, "", 0):
        out["sf"] = round(n("sf", lo, hi, usual))
    for k, a, z in (("width", 22, 80), ("depth", 36, 130)):
        if b.get(k) not in (None, "", 0):
            out[k] = half(n(k, a, z, a))
    if out["width"] and out["depth"]:
        out["sf"] = round(out["width"] * out["depth"])
        if not lo <= out["sf"] <= hi:
            raise err(f"{out['width']:g} x {out['depth']:g} ft is {out['sf']:,} SF. BidLine lays out {MANY[use]} of {lo:,} to {hi:,} SF.")
    if b.get("bldg") not in (None, "", 0):                            # the building around the suite, for its own sheet
        out["bldg"] = half(n("bldg", 22, 1000, 0))
        out["bldg_at"] = b["bldg_at"] if b.get("bldg_at") in ("left", "middle", "right") else ""
        if b.get("bldg_left") not in (None, ""):
            out["bldg_left"] = half(n("bldg_left", 0, 978, 0))
    if use == "store":
        out["fitting"] = int(n("fitting", 0, 4, 0))
    elif use == "restaurant":
        out["seats"] = int(n("seats", *restaurant.SEATS, restaurant.SEATS[0])) if b.get("seats") not in (None, "", 0) else 0
        out["service"] = b["service"] if b.get("service") in restaurant.SERVICE else "table"
    elif use == "clinic":
        out["exams"] = int(n("exams", *clinic.EXAMS, 4)) if b.get("exams") not in (None, "", 0) else 0
        out["offices"] = int(n("offices", *clinic.OFFICES, 1))
        out["procedure"] = 1 if b.get("procedure") else 0
    else:
        out["offices"] = int(n("offices", 0, 10, 3))
        out["confs"] = int(n("confs", 0, 2, 1))
        out["baths"] += out["baths"] == 3                             # two on each side of the back hall
    out["rooms"] = {k: round(min(900, max(60, float(v))), 1) for k, v in (b.get("rooms") or {}).items() if k in ROOM_KEYS and use == "office" and isinstance(v, (int, float)) and math.isfinite(v)}
    return out


# ---------------------------------------------------------------- how many people, and what that asks for
def persons(use, gross, own):
    """[(area, SF, SF for each person, people)]. own: {room name: SF}."""
    out, rest = [], gross
    for nm, a in own.items():
        if nm.startswith(PRIVATE) or use == "clinic" and nm.startswith("Waiting"):
            out.append([nm, a, LOAD["assembly"], math.ceil(a / LOAD["assembly"])])
            rest -= a
    if use == "restaurant":
        for nm, f in (("Dining room", "dining"), ("Kitchen", "kitchen")):
            a = sum(v for k, v in own.items() if k.startswith(nm))
            out.append([nm, a, LOAD[f], math.ceil(a / LOAD[f])])
            rest -= a
        out.append(["Storage, restrooms, hall and walls", rest, LOAD["back"], math.ceil(rest / LOAD["back"])])
    elif use == "store":
        s = sum(a for nm, a in own.items() if nm.startswith(("Sales", "Fitting")))
        out.insert(0, ["Sales floor and fitting rooms" if any(k.startswith("Fitting") for k in own) else "Sales floor", s, LOAD["sales"], math.ceil(s / LOAD["sales"])])
        out.append(["Stock, back rooms, halls and walls", rest - s, LOAD["back"], math.ceil((rest - s) / LOAD["back"])])
    else:
        out.insert(0, ["Exam rooms, offices, halls and walls" if use == "clinic" else "Offices, open desks, halls and walls", rest, LOAD["business"], math.ceil(rest / LOAD["business"])])
    return out


def toilets(use, people):
    """How many single toilet rooms this layout needs, by the count of people."""
    if people <= max(15, SHARED_TOILET[use]):
        return max(1, math.ceil(people / WC_PER[use]))
    return 2 * math.ceil(people / 2 / WC_PER[use])


# ---------------------------------------------------------------- arrangements
def _shapes(brief):
    lo, hi, usual = LIMIT[brief["use"]]
    sf, W, D = brief["sf"] or usual, brief["width"], brief["depth"]
    if W and D:
        return [(W, D)]
    if W or D:
        o = half(sf / (W or D))
        return [(W, o)] if W else [(o, D)]
    return [(float(w), half(sf / w)) for w in range(22, 72, 2) if .95 <= sf / w / w <= 3.4]


def candidates(brief, want, short=False):
    """Every arrangement that fits. short: a row of private offices may stop before the back wall and leave open desks behind it."""
    use, out = brief["use"], []
    if use == "restaurant":
        return restaurant.candidates(brief, sys.modules[__name__])
    if use == "clinic":
        return clinic.candidates(brief, want, sys.modules[__name__])
    for W, D in _shapes(brief):
        if W < 22 or D < 36 or D > 130:
            continue
        xr = W - TD - WR - TP / 2                                     # wall between the hall and the restrooms
        xh = xr - HALL - TP                                           # wall between the hall and the stock or break room
        for baths in ((1, 2, 4) if use == "office" and not brief["baths"] else (1, 2) if not brief["baths"] else (brief["baths"],)):
            four = baths == 4                                         # two restrooms on each side of a wider hall
            if four:
                xh = xr - WIDE_HALL - TP
            low = min(baths, 2) * (WR + TP) + 4 + TF
            for extra in (0, 1.5, 3, 5.5, 8, 11):
                bh = half(low + extra)                                # depth of the rear band
                yb = D - bh
                c = {"W": W, "D": D, "xr": xr, "xh": xh, "yb": yb, "bh": bh, "baths": baths}
                if use == "store":
                    fit = brief["fitting"]
                    fw = 7.5 + 4.5 * (fit - 1) if fit else 0
                    deep = yb - (7.6 if fit else 0)
                    if yb < 24 or fw > W - 13 or deep < 22:
                        continue
                    stock = (xh - TD) * (bh - TF)
                    sales = (W - 2 * TD) * (yb - TF) - fw * 7.6
                    people = persons(use, W * D, {"Sales floor": sales})
                    share = stock / (W * D)
                    for cash in (1, 0):
                        for center in (1, 0):
                            out.append({**c, "cash": cash, "center": center, "fw": fw, "people": sum(p[3] for p in people),
                                        "cost": 9 * max(0, abs(share - .15) - .03) ** 2 * 10 + .5 * abs(math.log(D / W / 2)) + (.0 if cash else .12) + (0 if center else .08) + (0 if deep >= 30 else .3),
                                        "f": {"s_deep": _c((D / W - 1.9) * 1.6), "s_cash": 1.0 if cash else -1.0, "s_center": 1.0 if center else -1.0, "s_stock": _c((share - .15) * 14)}})
                    continue
                for fb2 in range(26, 37, 2):
                    fb = fb2 / 2
                    Z = yb - fb                                       # length of the working area
                    if Z < 17:
                        continue
                    n = brief["offices"]
                    for left in range(min(n, 8), -1, -1):
                        right = n - left
                        if right > left or n and not left:
                            continue
                        Ll, Lr = Z / left if left else 0, (Z - 6) / right if right else 0
                        if (four or short) and Ll > 15:
                            Ll = min(12, (Z - 6) / left)
                        if (four or short) and Lr > 15:
                            Lr = min(12, (Z - 12) / right)
                        off, most = OFF, (xh + xr) / 2 - 2.35 - TD - TP      # how deep the offices may be to leave the opening to the hall free
                        if left and left * Ll > Z - 4.5 and most < OFF:
                            if most >= 9.2:
                                off = math.floor(most * 12) / 12
                            elif short:                                   # else the row stops short of the hall
                                Ll = (Z - 5) / left
                            else:
                                continue
                        if left and not 9.4 <= Ll <= 15 or right and not 9.4 <= Lr <= 15:
                            continue
                        Wz = W - (off + TD + TP) * bool(left) - (OFF + TD + TP) * bool(right)
                        if Wz < 11:
                            continue
                        cw = min(20, max(12, (W - 13) / brief["confs"]), max(12, want["conference"] * (.7 if brief["confs"] > 1 else 1) / (fb - TF))) if brief["confs"] else 0
                        rw = W - cw * brief["confs"] - (2 * TD if not cw else TD)
                        if rw < 10.8:
                            continue
                        deep = bh > 18                                # storage behind the break room, or beside it where the band is shallow
                        two = not deep and xh - TD > 21
                        kd = min(bh - 7.5, max(10, want["breakroom"] / (xh - TD))) if deep else bh - TF
                        xb = half(max(xh * .58, OFF + TD + 4.6 if left else 12)) if two else xh
                        copy = 0
                        if four:                                      # break room, a copy room if there is width for one, then the restrooms
                            deep, two, kd, xl = True, False, 2 * (WR + TP) - TP, xh - WR - TP
                            xb = half(TD + max(OFF + 5.4 if left else 13, 1.5 * want["breakroom"] / kd))
                            if xl < TD + (OFF + 5 if left else 12):       # no way into the break room beside the private offices
                                continue
                            if xl - xb < 7.5:
                                xb = xl
                            copy = (xl - xb) * kd
                            c = {**c, "xl": xl}
                        brk = (xb - TD) * kd
                        own = {"Break room": brk, **{f"Conference room {i}": (cw - TD) * (fb - TF) for i in range(brief["confs"])}}
                        people = sum(p[3] for p in persons(use, W * D, own))
                        if not brief["baths"] and toilets(use, people) != baths or four and people > MOST:
                            continue
                        err = [("reception", rw * (fb - TF)), ("breakroom", brk)] + ([("conference", own["Conference room 0"])] if cw else []) + [("office", o * (x - TP)) for x, q, o in ((Ll, left, off), (Lr, right, OFF)) if q]
                        e = sum(math.log(a / want[k]) ** 2 for k, a in err) / len(err)
                        out.append({**c, "fb": fb, "left": left, "right": right, "off": off, "Ll": Ll, "Lr": Lr, "cw": cw, "xb": xb, "two": two, "kd": kd, "deep": deep, "people": people,
                                    "cost": 5 * e + .35 * abs(math.log(D / W / 1.7)) + .004 * max(0, copy - 170) + (.3 if left and Z - left * Ll > 1 else 0) + (.06 * max(0, 3 - (bh - low)) if four else 0) + .4 * max(0, toilets(use, people) - baths) + (.15 if Wz < 16 else 0) + .02 * max(0, bh - low),
                                    "f": {"o_deep": _c((D / W - 1.7) * 1.6), "o_two": 1.0 if right else -1.0, "o_front": _c((fb - 15.5) / 2), "o_offices": _c(((Ll or 11) - 11) / 2)}})
    return out


_c = lambda x: round(max(-1.0, min(1.0, x)), 3)


def choose(brief, want, taste, err):
    C = candidates(brief, want)
    if not C and brief["use"] == "office":
        C = candidates(brief, want, True)
    if not C and brief["use"] == "office" and not brief["baths"] and candidates({**brief, "baths": 2}, want, True):
        n = min(c["people"] for c in candidates({**brief, "baths": 2}, want, True))
        raise err(f"These rooms come to about {n} people by floor area. " + (f"BidLine lays out offices for up to {MOST}." if n > MOST else "More than 50 need four toilet rooms, and those do not fit in this shape: they take a front of about 40 ft.") + " Ask for fewer conference rooms or another size, or choose 2 restrooms yourself.")
    if not C:
        if brief["use"] == "restaurant":
            raise err("No arrangement fits. A restaurant needs about 26 ft of width and 46 ft of depth, and up to 150 people by floor area. Try another size or number of seats, or leave the width and depth empty and let BidLine set them.")
        if brief["use"] == "clinic":
            raise err(clinic.why_not(brief, want, sys.modules[__name__]))
        raise err("No arrangement fits. Try a larger area, fewer rooms, or leave the width and depth empty and let BidLine set them.")
    for c in C:
        c["score"] = c["cost"] - .06 * sum((taste or {}).get(k, 0) * v for k, v in c["f"].items())
    C.sort(key=lambda c: c["score"])
    keys, picks = ("cash", "center", "left", "right"), []      # a restaurant differs by its entrance and its size
    for c in C:
        if all(any(c.get(k) != p.get(k) for k in keys) or abs(c["W"] - p["W"]) >= 4 or abs(c["bh"] - p["bh"]) >= 4 for p in picks):
            picks.append(c)
            if len(picks) >= 12 or c["score"] > C[0]["score"] + 1.5:
                break
    return picks[brief["seed"] % len(picks)], len(picks), len(C)


# ---------------------------------------------------------------- the suite as model objects
class Kit:
    """Puts objects in the model, mirrored when asked."""

    def __init__(self, W, mirror):
        self.els, self.rooms, self.W, self.m = [], [], W, mirror

    def mx(self, x):
        return self.W - x if self.m else x

    def add(self, kind, typ=None, **kw):
        r = lambda p: [round(float(self.mx(p[0])), 4), round(float(p[1]), 4)]
        e = {"id": f"g{len(self.els) + 1}", "kind": kind, **({"type": typ} if typ else {})}
        for k, v in kw.items():
            if v is None:
                continue
            e[k] = r(v) if k in ("a", "b", "p") else [r(p) for p in v] if k == "poly" else -v % 360 if k == "rot" and self.m else v
        self.els.append(e)
        return e

    def wall(self, x0, y0, x1, y1, typ="W-STUD4", h=PART):
        return self.add("wall", typ, level="L1", a=[x0, y0], b=[x1, y1], height=h)

    def opening(self, host, x, y, typ, kind="door", swing=None, toward=None, **kw):
        """An opening at a place on a wall. swing: a point the door opens toward; toward: a point its hinge stands nearest to."""
        a, b, q = host["a"], host["b"], (self.mx(x), y)
        L = math.dist(a, b)
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        f = 0
        if swing:
            f |= 0 if (self.mx(swing[0]) - q[0]) * -u[1] + (swing[1] - q[1]) * u[0] > 0 else 1
        if toward:
            f |= 2 if (self.mx(toward[0]) - q[0]) * u[0] + (toward[1] - q[1]) * u[1] > 0 else 0
        return self.add(kind, typ, host=host["id"], at=round((q[0] - a[0]) * u[0] + (q[1] - a[1]) * u[1], 4), flip=f, **kw)

    def room(self, name, x, y, fin, key=None, h=CEIL):
        fl, cl, ba, wa = FIN[fin]
        self.rooms.append(key)
        return self.add("room", level="L1", p=[x, y], name=name, floor=fl, ceiling=cl, base_f=ba, walls=wa, height=h)

    def item(self, typ, x, y, rot=0, **kw):
        return self.add("item", typ, level="L1", p=[x, y], rot=rot, **{k: round(v, 3) for k, v in kw.items()})


GRID = ("CLG-ACT", "CLG-VINYL")                                        # ceilings of 2 x 4 tiles
FIN = {"sales": ("FLR-LVT", "CLG-ACT", "BASE-RB", "PNT-WALL"), "office": ("FLR-CPT", "CLG-ACT", "BASE-RB", "PNT-WALL"), "hard": ("FLR-LVT", "CLG-ACT", "BASE-RB", "PNT-WALL"),
       "wet": ("FLR-PT", "CLG-GWB", "BASE-TILE", "WT-CER"), "back": ("FLR-VCT", "CLG-ACT", "BASE-RB", "PNT-WALL"), "exam": ("FLR-SHEET", "CLG-ACT", "BASE-RB", "PNT-WALL"), "clinic": ("FLR-SHEET", "CLG-ACT", "BASE-RB", "PNT-WALL"), **restaurant.FIN}


def _restroom(K, c, side, y0, name, hall, left=False):
    """One toilet room off the hall, y0 to y0 + 7'-9" clear. The toilet and basin stand on the far wall; the door opens into the
    room along the wall it is hinged on, clear of the toilet's floor space."""
    W, xr = c["W"], c["xr"]
    far = W - TD                                                      # face of the side wall
    if left:                                                          # across the hall, its back to the copy room or the break room
        far, xh, yt = c["xl"] + TP / 2, c["xh"], y0 + 1.5
        K.room(name, (xh + far) / 2 + .4, y0 + WR / 2, "wet", "toilet", 8.5)
        K.item("I-WC", far + 1.2, yt, 90)
        K.item("I-LAV", far + .75, y0 + WR - 1.3, 90)
        K.item("FT-BAR", far + 2.75, y0 + .1, 0)
        K.opening(hall, xh, y0 + 1.95, "D-WD-3070", swing=(xh - 3, y0 + 1.95), toward=(xh, y0))
        return
    K.room(name, (xr + far) / 2 - .4, y0 + WR / 2, "wet", "toilet", 8.5)
    yt = y0 + 1.5                                                     # toilet center, 18 in from the side wall
    K.item("I-WC", far - 1.2, yt, 270)
    K.item("I-LAV", far - .75, y0 + WR - 1.3, 270)
    K.item("FT-BAR", far - 2.75, y0 + .1, 0)
    K.opening(hall, xr, y0 + 1.95, "D-WD-3070", swing=(xr + 3, y0 + 1.95), toward=(xr, y0))


def _support(K, c, use, hall_r, y):
    """What is left behind the restrooms: a manager's room in a store with room for one, else the janitor's closet."""
    W, D, xr, xh = c["W"], c["D"], c["xr"], c["xh"]
    left = D - TF - y
    ym = y + left / 2
    big = left >= 8.5
    K.room("Manager" if big and use == "store" else "Janitor and supplies", (xr + W - TD) / 2, ym, "office" if big and use == "store" else "back", "support")
    K.opening(hall_r, xr, ym if left < 5 else y + 2.1, "D-WD-3070", swing=(xr - 3, ym) if left < 5 else (xr + 3, ym), toward=(xr, y))
    if big and use == "store":
        K.item("FT-DESK", W - TD - 1.3, ym + 1, 90)
    else:
        K.item("FT-MOP", W - TD - 1.05, D - TF - 1.05)
    if c["people"] > 15:
        K.item("FT-DF", xh + TP / 2 + .75, D - TF - 5.2, 90)


def _fountain(K, c, hall_l, hall_r):
    """Moves the drinking fountain along the back hall to where no door is."""
    e = next((e for e in K.els if e.get("type") == "FT-DF"), None)
    if not e:
        return
    doors = {h["id"]: [h["a"][1] + (1 if h["b"][1] > h["a"][1] else -1) * d["at"] for d in K.els if d["kind"] == "door" and d["host"] == h["id"]] for h in (hall_l, hall_r)}
    lo, hi = c["yb"] + 2.2, c["D"] - TF - 1.8
    spots = [(abs(y - e["p"][1]) + (8 if h is hall_r else 0), y, h) for h in (hall_l, hall_r) for y in (lo + .25 * i for i in range(int((hi - lo) * 4) + 1)) if all(abs(y - d) >= 3.2 for d in doors[h["id"]])]
    if spots:
        _, y, h = min(spots, key=lambda q: q[:2])
        x = c["xh"] + TP / 2 + .75 if h is hall_l else c["xr"] - TP / 2 - .75
        e["p"], e["rot"] = [round(K.mx(x), 4), round(y, 4)], (90 if h is hall_l else 270) if not K.m else (270 if h is hall_l else 90)


def build(brief, want, taste, err, base_types):
    if brief["use"] == "clinic" and not brief["exams"]:
        brief = clinic.filled(brief, want, sys.modules[__name__])
    c, options, tried = choose(brief, want, taste, err)
    W, D, xr, xh, yb = c["W"], c["D"], c["xr"], c["xh"], c["yb"]
    use = brief["use"]
    import drawwhole
    spot = drawwhole.place(brief, W)
    if spot and spot.get("error"):
        most = brief["bldg"] - (brief.get("bldg_left") or 0)
        if brief["width"] or most < 22:
            raise err(spot["error"])
        try:                                                          # as wide as the building leaves room for
            return build({**brief, "width": min(80, most)}, want, taste, err, base_types)
        except err:
            raise err(f"No arrangement of this size fits in the {most:g} ft of front the building leaves for it. Try a smaller area or a wider building.") from None
    K = Kit(W, brief["mirror"])
    m = bim.new_model(brief["name"] or KINDS[use])
    m["levels"] = [{"id": "L1", "name": "Floor", "elev": 0.0}, {"id": "L2", "name": "Existing roof deck", "elev": TOP}]
    m["types"] = [dict(t) for t in TYPES] + [dict(t) for t in base_types]
    if use == "restaurant":
        m["types"] = [{**t, "name": t["name"].replace("Checkout", "Order")} if t["id"] == "FT-CASH" else t for t in m["types"]] + [dict(t) for t in restaurant.TYPES]
    if use == "clinic":
        m["types"] += [dict(t) for t in clinic.TYPES]
    sx, sy = TD / 2, TF / 2
    front = K.wall(sx, sy, W - sx, sy, "FT-FRONT", TOP)
    side_r = K.wall(W - sx, sy, W - sx, D - sy, "FT-DEMISE", TOP)
    rear = K.wall(W - sx, D - sy, sx, D - sy, "FT-REAR", TOP)
    side_l = K.wall(sx, D - sy, sx, sy, "FT-DEMISE", TOP)
    K.add("floor", "FT-SLAB", level="L1", poly=[[0, 0], [W, 0], [W, D], [0, D]], follow="L1")
    # rear band: hall with the rear exit, restrooms on its right
    back = K.wall(sx, yb, W - sx, yb)
    hall_r = K.wall(xr, yb, xr, D - sy)
    hall_l = K.wall(xh, yb, xh, D - sy)
    xc = (xr + xh) / 2
    K.room("Back hall", xc, (yb + D) / 2, "back", "hall")
    K.opening(rear, xc + .6, D - sy, "RS-EXIT" if use == "restaurant" and c["people"] >= 50 else "D-HM-3070", swing=(xc, D + 3), toward=(xr, D))
    y = yb + TP / 2
    if c["baths"] == 4:
        side = K.wall(c["xl"], yb, c["xl"], yb + 2 * (WR + TP))
        for i in (0, 1):
            _restroom(K, c, side, y + i * (WR + TP), f"Restroom {i + 3}", hall_l, True)
        K.wall(c["xl"], yb + WR + TP, xh, yb + WR + TP)
    for i in range(min(2, c["baths"])):
        _restroom(K, c, side_r, y, f"Restroom {i + 1}" if c["baths"] > 1 else "Restroom", hall_r)
        y += WR + TP
        K.wall(xr, y - TP / 2, W - sx, y - TP / 2)
    if use == "restaurant":
        restaurant.rear(K, c, sys.modules[__name__], hall_r, y)
        restaurant.rooms(K, c, brief, sys.modules[__name__], front, back, hall_l)
    else:
        _support(K, c, use, hall_r, y)
        if use == "clinic":
            clinic.rooms(K, c, brief, sys.modules[__name__], front, back, hall_l)
        else:
            (_store if use == "store" else _office)(K, c, brief, front, back, hall_l, hall_r)
    _fountain(K, c, hall_l, hall_r)
    m["els"] = K.els
    _services(m, K, c, brief)
    import drawmep                                                    # it reads this file
    drawmep.add(m, False, use if brief["sprinklers"] else None)
    _number(m)
    if brief["old"]:                                                  # what stood there comes out; nothing new is laid out around it
        import drawold
        drawold.add(m, brief, (W, D), (TP / 2, TD, TF))
    m = bim.clean(m)
    bim.follow(m)
    rooms = [e for e in m["els"] if e["kind"] == "room"]
    info = {"brief": brief, "options": options, "tried": tried, "features": c["f"], "size": [W, D], "building": spot, "heated": round(W * D), "garage": 0, "keys": {e["id"]: k for e, k in zip(rooms, K.rooms)}, "want": {k: round(want[k], 1) for k in ROOM_KEYS if k in want}}
    return m, info


def _front(K, c, front, xd, pair):
    """The entrance and the glass beside it."""
    W, w = c["W"], 6 if pair else 3
    K.opening(front, xd, TF / 2, "FT-AL-6070" if pair else "D-AL-3070", swing=(xd, -4), toward=(0, 0))
    for a, b in ((TD + 1.3, xd - w / 2 - .5), (xd + w / 2 + .5, W - TD - 1.3)):
        n = max(1, math.ceil((b - a) / 10))
        g = (b - a - .5 * (n - 1)) / n
        if g >= 2:
            for i in range(n):
                K.opening(front, a + g / 2 + i * (g + .5), TF / 2, "FT-SFW", "window", w=round(g, 3))


def _store(K, c, brief, front, back, hall_l, hall_r):
    W, D, yb, xh, xr = c["W"], c["D"], c["yb"], c["xh"], c["xr"]
    x0, x1 = TD, W - TD
    pair = c["people"] >= 50
    xd = W / 2 if c["center"] else max(TD + 6.2, W * .3)
    _front(K, c, front, xd, pair)
    K.room("Sales floor", W / 2, 6, "sales", "sales")
    K.opening(back, (xh + xr) / 2, yb, "D-WD-3070", swing=((xh + xr) / 2, yb + 3), toward=(xr, yb))
    K.room("Stock room", (TD + xh) / 2, (yb + D) / 2, "back", "stock")
    bh = D - TF - yb
    K.opening(hall_l, xh, yb + 2.6, "D-WD-3070", swing=(xh - 3, yb + 2.6), toward=(xh, yb))
    K.item("FT-STOCK", x0 + .8, yb + TP / 2 + bh / 2, 90, w=min(16, bh - 1))
    x = x0 + 5.8
    while x < xh - 6.2:                                               # double rows with 3'-6" between them
        K.item("FT-STOCK", x, yb + bh / 2 + 1.4, 90, w=max(3, bh - 7.5), d=3)
        x += 6.5
    end = yb - TP / 2
    if brief["fitting"]:
        yf = yb - 7.6
        n, x = brief["fitting"], TD
        K_f = K.wall(TD / 2, yf, c["fw"] + TD, yf)
        for i in range(n):
            w = 7.5 if i == 0 else 4.5
            K.opening(K_f, x + (w / 2 if i else 2.2), yf, "FT-CURTAIN")
            K.room(f"Fitting room {i + 1}", x + w / 2, yb - 3.8, "sales", "fitting")
            K.item("FT-SEAT" if i == 0 else "FT-SEAT", x + w / 2, yb - TP / 2 - .9, 0, w=3.5)
            x += w
            K.wall(x, yf, x, yb)
        end = yf - TP / 2
    # checkout on the right wall, by the door or by the back
    yc = 13.0 if c["cash"] else yb - 11.0
    xq = x1 - 6.05                                                   # 36 in clear for the clerk between the two counters
    K.item("FT-CASH", xq, yc, 90)
    K.item("FT-BACK", x1 - .9, yc, 90)
    # shelving around the walls
    for x, a, b in ((x0 + .77, 4.5, end - 1.2), (x1 - .77, yc + 5.5 if c["cash"] else 4.5, (yb - 4.5) if c["cash"] else yc - 5.5)):
        if b - a > 4:
            K.item("FT-WALLSH", x, (a + b) / 2, 90, w=math.floor((b - a) / 4) * 4)
    # floor shelving with aisles of 5 ft or more
    a, b = x0 + 1.55, x1 - 1.55
    n = int((b - a - 5) // 8)
    aisle = (b - a - 3 * n) / (n + 1)
    for i in range(n):
        x = a + aisle + 1.5 + i * (3 + aisle)
        s, e = 14.0, end - 6
        if x + 1.5 > xq - 1.25 - 5:                                   # keep a line clear in front of the checkout
            if c["cash"]:
                s = yc + 9
            else:
                e = yc - 9
        L = math.floor((e - s) / 4) * 4
        if L >= 32:                                                   # a cross aisle in long runs
            p = math.floor((L - 6) / 8) * 4
            for q in (s + p / 2, e - p / 2):
                K.item("FT-GONDOLA", x, q, 90, w=p)
        elif L >= 4:
            K.item("FT-GONDOLA", x, (s + e) / 2, 90, w=L)
    for dx in (-1, 1):                                                # tables that greet at the door
        x = xd + dx * (6 if pair else 5.5)
        if x0 + 7.8 < x < (xq - 7.6 if c["cash"] else x1 - 7.8):
            K.item("FT-TABLE", x, 8.2)


def _office(K, c, brief, front, back, hall_l, hall_r):
    W, D, yb, xh, xr, fb, cw = c["W"], c["D"], c["yb"], c["xh"], c["xr"], c["fb"], c["cw"]
    x0, x1 = TD, W - TD
    nl, nr = c["left"], c["right"]
    band = K.wall(TD / 2, fb, W - TD / 2, fb)
    rx0, rx1 = x0, x1
    if brief["confs"]:
        w = K.wall(cw, TF / 2, cw, fb)
        rx0 = cw + TP / 2
        _conf(K, w, cw, TD, cw - TP / 2, fb, "Conference room" if brief["confs"] == 1 else "Conference room 1", 1)
    if brief["confs"] == 2:
        w = K.wall(W - cw, TF / 2, W - cw, fb)
        rx1 = W - cw - TP / 2
        _conf(K, w, W - cw, W - cw + TP / 2, x1, fb, "Conference room 2", -1)
    xd = rx0 + 3.4 if rx1 - rx0 < 17 else (rx0 + rx1) / 2
    _front(K, c, front, xd, c["people"] >= 50)
    K.room("Reception", (rx0 + rx1) / 2, fb / 2, "hard", "reception")
    zx0, zx1 = (x0 + c["off"] + TP if nl else x0), (x1 - OFF - TP if nr else x1)     # the working area between the offices
    ox = min(max(zx0 + 3.3, rx0 + 3.3), rx1 - 3.3)
    K.opening(band, ox, fb, "FT-OPEN6")
    # desk facing the door, chairs along the free wall
    dx = min(rx1 - 3.4, max(ox + 3.4 + 3.6, xd + 1))
    K.item("FT-RECEPT", dx, fb - 5.2, 0, w=6)                          # its chair on the far side of the desk from the door
    if rx1 - xd > 7.5 and fb > 12.9:
        K.item("FT-SOFA", rx1 - 1.4, 3.6, 270, w=4)
    # private offices
    k = 1
    for n, L, xw, xs, s in ((nl, c["Ll"], zx0 - TP / 2, x0, 1), (nr, c["Lr"], zx1 + TP / 2, x1, -1)):
        if not n:
            continue
        w = K.wall(xw, fb, xw, fb + n * L)
        for i in range(n):
            a, b = fb + i * L, fb + (i + 1) * L
            if i < n - 1 or fb + n * L < yb - .5:
                K.wall(xs - s * TD / 2, b, xw, b)
            K.room(f"Office {k}", (xs + xw) / 2, (a + b) / 2 - 1.2, "office", "office")
            K.opening(w, xw, a + 2.1, "D-WD-3070", swing=(xw - s * 3, a + 2.1), toward=(xw, a))
            K.opening(w, xw, a + 6.2, "FT-GLASS", "window", w=3.5) if L > 9.8 else None
            K.item("FT-DESK", xs + s * 3.6, b - 2.9, 0)
            k += 1
        free = yb - 7 - (fb + n * L + 4)                              # open floor behind a short row of offices
        for i in range(int((free + 5) // 10) if free > 5 else 0):
            K.item("FT-WS", xs + s * 4.2, fb + n * L + 6.5 + i * 10)
    # open desks
    ye = yb - (6 if nr else 0)
    cx = (zx0 + zx1) / 2
    K.room("Open office", cx, fb + 2.2, "office", "open")
    wide, tall = zx1 - zx0 - 8, yb - fb - 9
    cols, rows = max(0, int(wide // 6)), int((tall + 5) // 10)
    groups = [min(cols, 4)] if cols <= 4 else [cols // 2 - (1 if cols % 2 == 0 and wide < cols * 6 + 4 else 0), cols // 2]
    span = sum(groups) * 6 + 4.5 * (len(groups) - 1)
    pitch = (tall - 5) / (rows - 1) if rows > 1 else 0
    pitch = min(pitch, 12)
    y0 = fb + 4.5 + (tall - pitch * (rows - 1) - 5) / 2 + 2.5
    for j in range(rows):
        x = cx - span / 2
        for g in groups:
            for i in range(g):
                K.item("FT-WS", x + 3, y0 + j * pitch)
                x += 6
            x += 4.5
    # rear band
    K.opening(back, (xh + xr) / 2, yb, "FT-OPEN5")
    _staff(K, c, back, hall_l, zx0)


def _staff(K, c, back, hall_l, zx0):
    """The staff's side of the rear band of an office or a clinic: break room and storage. zx0: where the open middle in front of it begins."""
    D, yb, xh = c["D"], c["yb"], c["xh"]
    xb = c["xb"]
    yk = D - TF                                                       # back face of the break room
    if c["deep"]:
        yk = yb + TP / 2 + c["kd"]
        K.wall(TD / 2, yk + TP / 2, xh, yk + TP / 2)
        back_ = D - TF - yk - TP                                      # how deep the storage room is
        K.room("Storage and IT", (TD + xh) / 2, (yk + D) / 2 - (1 if back_ > 5 else .3), "back", "storage")
        K.opening(hall_l, xh, yk + TP + (2.1 if back_ > 5 or not c.get("xl") else back_ / 2), "D-WD-3070", swing=(xh - 3, yk + 3), toward=(xh, yk))
        K.item("FT-STOCK", TD + (xh - TD - 6) / 2 + .3, D - TF - .85, 0, w=min(16, xh - TD - 6))
    K.room("Break room", (TD + xb) / 2, (yb + yk) / 2 - 1, "hard", "breakroom")
    if c["two"]:
        K.wall(xb, yb, xb, D - TF / 2)
        K.room("Storage and IT", (xb + xh) / 2, (yb + D) / 2, "back", "storage")
        K.opening(hall_l, xh, yb + 2.6, "D-WD-3070", swing=(xh - 3, yb + 2.6), toward=(xh, yb))
        K.item("FT-STOCK", (xb + xh) / 2, D - TF - .85, 0, w=max(3, xh - xb - 1.5))
    xl = c.get("xl")
    if xl and xb < xl:
        K.wall(xb, yb, xb, yk + TP / 2)
        K.room("Copy and supplies", (xb + xl) / 2, (yb + yk) / 2, "hard", "storage")
        K.opening(back, xb + 2.5, yb, "D-WD-3070", swing=(xb + 2.5, yb + 3), toward=(xb, yb))
        K.item("I-CASE", (xb + xl) / 2, yk - 1.05, 0, w=min(12, xl - xb - TP - .4))
        K.item("FT-STOCK", xl - TP / 2 - .85, (yb + yk) / 2 - .5, 90, w=min(10, yk - yb - 6))
    if not xl and c["deep"] and xb < xh - 1:                          # a clinic's supply room
        K.wall(xb, yb, xb, yk + TP / 2)
        K.room("Supply room", (xb + xh) / 2, (yb + yk) / 2, "back", "storage")
        K.opening(hall_l, xh, yb + 2.6, "D-WD-3070", swing=(xh - 3, yb + 2.6), toward=(xh, yb))
        K.item("FT-STOCK", xb + TP / 2 + .85, (yb + yk) / 2, 90, w=min(12, yk - yb - 1))
    door = (xb - 2.4) if c["two"] or zx0 < xb - 4.4 else None
    if door:
        K.opening(back, door, yb, "D-WD-3070", swing=(door, yb + 3), toward=(xb, yb))
    else:
        K.opening(hall_l, xh, yb + 2.6, "D-WD-3070", swing=(xh - 3, yb + 2.6), toward=(xh, yb))
    run = min(xb - TD - 3.6, 10)
    K.item("I-CASE", TD + run / 2, yk - 1.05, 0, w=run)
    K.item("I-SINK", TD + run * .6, yk - 1.0)
    K.item("FT-REF", TD + run + 1.6, yk - 1.35)
    bh = yk - yb
    for i in range(max(1, int((xb - TD - 5) // 7.5)) if bh > 9 else 0):
        K.item("FT-LUNCH", TD + 3.6 + i * 7.5, yb + (3.6 if xl else max(3.6, (bh - 2.1) * .45)))
        if xl and TD + 7.35 + i * 7.5 < xb - 2.2:                     # a second row in the deeper room, between the tables of the first
            K.item("FT-LUNCH", TD + 7.35 + i * 7.5, yb + 9.2)


def _conf(K, w, xw, a, b, fb, name, s):
    K.room(name, (a + b) / 2, fb / 2 + 4, "office", "conference")
    y = fb - 2.2
    K.opening(w, xw, y, "D-WD-3070", swing=(xw - s * 3, y), toward=(xw, fb))
    K.opening(w, xw, y - 4.9, "FT-GLASS", "window", w=5)
    K.item("FT-CONF", (a + b) / 2, TF + (fb - TF) / 2 - .4, 0 if b - a > fb - TF else 90, w=max(6, min(12, max(b - a, fb - TF) - 7.5)))


# ---------------------------------------------------------------- ceiling, power and safety devices, by rule
def tiles(poly):
    """Where the 2 x 4 ceiling grid starts in a room, so the cut tiles at opposite walls match: (x, y). Tiles run 2 ft in x, 4 ft in y."""
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]

    def start(a, b, n):
        L = b - a
        k = math.floor(L / n)
        e = (L - k * n) / 2
        return a + (e if e >= n * .25 or k < 1 else e + n / 2) - n
    return start(min(xs), max(xs), 2), start(min(ys), max(ys), 4)


def _services(m, K, c, brief):
    q = bim.clean(m)
    sol = bim.solve(q, geometry=False)
    E = {e["id"]: e for e in q["els"]}
    out = []
    add = lambda typ, p, rot=0, **kw: out.append({"id": f"q{len(out) + 1}", "kind": "item", "type": typ, "level": "L1", "p": [round(p[0], 3), round(p[1], 3)], "rot": round(rot % 360, 1), **kw})
    foot = [(e, sol["els"][e["id"]]["plan"]["poly"]) for e in q["els"] if e["kind"] == "item"]
    inside = bim.G.inside
    care = brief["use"] == "clinic"
    tall = [_bb(f) for e, f in foot if e["type"].startswith(("RS-WALK", "RS-HOOD"))]      # what reaches the ceiling
    for s in sol["spaces"]:
        if not s["room"]:
            continue
        r, poly = E[s["room"]], s["poly"]
        nm = r["name"]
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        w, d = max(xs) - min(xs), max(ys) - min(ys)
        act = r.get("ceiling") in GRID
        # lights on the ceiling grid, then supply and return between them
        if act:
            gx, gy = tiles(poly)
            cells = [(gx + 2 * i + 1, gy + 4 * j + 2) for i in range(int(w / 2) + 3) for j in range(int(d / 4) + 3)]
            ok = lambda p, hx=1, hy=2: all(inside((p[0] + a * hx * .97, p[1] + b * hy * .97), poly) for a in (-1, 1) for b in (-1, 1))
            cells = [p for p in cells if ok(p) and not any(b[0] - 1 < p[0] < b[2] + 1 and b[1] - 2 < p[1] < b[3] + 2 for b in tall)]
            cx, cy = sorted({round(p[0], 3) for p in cells}), sorted({round(p[1], 3) for p in cells})

            def spread(v, L, pitch):
                n = max(1, round(L / pitch))
                got = [min(v, key=lambda x: abs(x - (v[0] + v[-1]) / 2 - (i - (n - 1) / 2) * L / n)) for i in range(n)] if v else []
                return sorted(set(got))
            pub = nm in ("Sales floor", "Open office", "Dining room", "Waiting room")
            X, Y = spread(cx, w, 8 if pub else 5 if clinic.is_exam(nm) else 7.5), spread(cy, d, 8 if pub else 9)
            used = {(x, y) for x in X for y in Y if (x, y) in {(round(p[0], 3), round(p[1], 3)) for p in cells}}
            if nm == "Exam hall":                                     # one row down the hall, and on across the way to the back
                a, b = sorted((K.mx(c["zx0"]), K.mx(c["zx1"])))
                hall = [p for p in cells if a < p[0] < b]
                arm = [p for p in cells if not a < p[0] < b]
                used = {(round(x, 3), round(y, 3)) for x in spread(sorted({p[0] for p in hall}), b - a, 7.5) for y in spread(sorted({p[1] for p in hall}), d, 9) if any(math.dist(p, (x, y)) < .01 for p in hall)}
                if arm:
                    n = max(1, round((w - b + a) / 9))
                    far = sorted(arm, key=lambda p: abs(p[0] - (a + b) / 2))
                    used |= {tuple(round(v, 3) for v in far[int(len(far) * (j + .5) / n)]) for j in range(n)}
                else:                                                 # no whole tile fits there
                    past = [p[0] for p in poly if not a - .5 < p[0] < b + .5]
                    if past:
                        x0, x1 = (b, max(past)) if max(past) > b else (min(past), a)
                        for t in (.3, .75):
                            add("I-DOWN", (x0 + (x1 - x0) * t, max(ys) - (max(ys) - max(p[1] for p in poly if p[1] < max(ys) - 1)) / 2), z=8.6)
            for x, y in sorted(used):
                add("I-TROFFER", (x, y))
            if not used:                                              # no whole tile fits: one round light
                add("I-DOWN", (sum(xs) / len(xs), sum(ys) / len(ys)), z=8.6)
            free = [p for p in cells if (round(p[0], 3), round(p[1], 3)) not in used and all(abs(p[0] - x) > 1.9 or abs(p[1] - y) > 3 for x, y in used)]
            n = max(1, math.ceil(s["area"] / 260)) if s["area"] > 45 else 1
            spots = []
            back_ = max(1, math.ceil(s["area"] / (450 if nm == "Dining room" else 900))) if s["area"] > 60 and nm not in ("Kitchen", "Soiled holding") else 0           # returns, after the supplies
            for k in range(n + back_):
                if not free:
                    break
                if not spots:
                    ctr = (min(xs) + w * (.5 if n < 3 else .15), min(ys) + d * (.35 if n < 3 else .1))
                    p = min(free, key=lambda p: math.dist(p, ctr))
                else:
                    p = max(free, key=lambda p: min(math.dist(p, t) for t in spots))
                spots.append(p)
                free = [t for t in free if t != p]
                add("I-GRILLE" if k >= n else "I-DIFF", (p[0], p[1] - 1))
            if nm == "Soiled holding" and free:                       # its air goes outside
                p = max(free, key=lambda p: min(math.dist(p, t) for t in spots) if spots else 0)
                add("DG-FAN", (p[0], p[1]), z=8.6)
        else:
            mid = (sum(xs) / len(xs), sum(ys) / len(ys))
            for t in (-1.7, 1.7):
                add("I-DOWN", (mid[0] + t, mid[1]), z=8.1)
            add("DG-FAN", (mid[0], mid[1] - 1.6), z=8.1)
        # outlets along the walls
        doors = [(sol["els"][o]["plan"], E[o]) for o in s["open"] if E[o]["kind"] == "door"]
        glass = [sol["els"][o]["plan"] for o in s["open"] if E[o]["kind"] == "window"]
        step = {"Sales floor": 20, "Back hall": 30, "Stock room": 20, "Dining room": 20, "Storage room": 20, "Kitchen": 9, "Exam hall": 30, "Waiting room": 16}.get(nm, 12)
        here = []
        if not nm.startswith(("Restroom", "Fitting", "Janitor")):
            for a, b in zip(poly, poly[1:] + poly[:1]):
                L = math.dist(a, b)
                if L < 3:
                    continue
                u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
                nr = (-u[1], u[0])
                cut = []
                for pl in [x for x, _ in doors] + glass:
                    t, off = (pl["c"][0] - a[0]) * u[0] + (pl["c"][1] - a[1]) * u[1], abs((pl["c"][0] - a[0]) * nr[0] + (pl["c"][1] - a[1]) * nr[1])
                    if off < .7:
                        cut.append((t - pl["w"] / 2 - .3, t + pl["w"] / 2 + .3))
                x = 0.0
                runs = []
                for s0, s1 in sorted(cut) + [(L, L)]:
                    if s0 - x > 2.5:
                        runs.append((x, s0))
                    x = max(x, s1)
                for s0, s1 in runs:
                    n = max(1, math.ceil((s1 - s0) / step))
                    for j in range(n):
                        t = s0 + (s1 - s0) * (j + .5) / n
                        p = (a[0] + u[0] * t + nr[0] * .1, a[1] + u[1] * t + nr[1] * .1)
                        wet = any(e["type"] == "I-CASE" and inside((p[0] + nr[0], p[1] + nr[1]), f) for e, f in foot)
                        if any(b[0] - .5 < p[0] < b[2] + .5 and b[1] - .5 < p[1] < b[3] + .5 for b in tall):
                            continue
                        if care and nm in clinic.MIDDLE and any(x["type"] == "DG-RECEP" and x.get("hall") and math.dist(x["p"], p) < 14 for x in out):
                            continue
                        if any(math.dist(p, q) < 1.5 for q in here):  # where two pieces of wall meet, one is enough
                            continue
                        here.append(p)
                        if care and any(e["type"] == "I-SINK" and inside(e["p"], poly) and math.dist(e["p"], p) < 6 for e, _ in foot):
                            wet = True
                        add("DG-GFCI" if wet or nm == "Kitchen" else "DG-RECEP", p, math.degrees(math.atan2(u[1], u[0])), **({"hall": 1} if care and nm in clinic.MIDDLE else {}))
        # a switch inside each door on the latch side
        for pl, e in doors:
            if care and nm in clinic.MIDDLE and pl["leaf"] and abs(pl["c"][1] - c["fb"]) > .3:      # the exam rooms' own switches are inside them
                continue
            if not pl["leaf"] and nm not in ("Open office", "Dining room") or nm in ("Back hall",) and e["type"] not in ("D-HM-3070", "RS-EXIT") or nm == "Sales floor" and e["type"] != "D-WD-3070" or nm == "Dining room" and e["type"] != "FT-OPEN5":
                continue
            u, g = pl["u"], pl["c"]
            inn = next((v for v in ((-u[1], u[0]), (u[1], -u[0])) if inside((g[0] + v[0] * .9, g[1] + v[1] * .9), poly)), None)
            if not inn:
                continue
            hinge = -1 if pl["flip"] & 2 == 0 else 1
            for side in (-hinge, hinge):
                p = (g[0] + u[0] * side * (pl["w"] / 2 + .6) + inn[0] * (pl["t"] / 2 + .1), g[1] + u[1] * side * (pl["w"] / 2 + .6) + inn[1] * (pl["t"] / 2 + .1))
                if inside((p[0] + inn[0] * .15, p[1] + inn[1] * .15), poly):
                    add("DG-SW", p, math.degrees(math.atan2(u[1], u[0])))
                    break
            else:                                                     # no wall for it inside a small room: beside the door in the hall
                out_ = (-inn[0], -inn[1])
                for side in (-hinge, hinge):
                    p = (g[0] + u[0] * side * (pl["w"] / 2 + .6) + out_[0] * (pl["t"] / 2 + .1), g[1] + u[1] * side * (pl["w"] / 2 + .6) + out_[1] * (pl["t"] / 2 + .1))
                    if any(inside((p[0] + out_[0] * .15, p[1] + out_[1] * .15), t["poly"]) for t in sol["spaces"]):
                        add("DG-SW", p, math.degrees(math.atan2(u[1], u[0])), mark="Outside the door")
                        break
            if nm == "Open office":
                break
        if s["area"] > 250 or nm == "Back hall" or care and nm in (*clinic.MIDDLE, "Waiting room"):
            n = max(1, math.ceil(max(w, d) / 32))
            for i in range(n):
                t = (i + .5) / n
                p = (min(xs) + .3, min(ys) + d * t) if d >= w else (min(xs) + w * t, max(ys) - .3)
                add("FT-EM", p, 90 if d >= w else 0)
    # what stands on the floor and needs power
    for e, f in foot:
        p, rot = e["p"], math.radians(e.get("rot") or 0)
        at = lambda x, y: (p[0] + x * math.cos(rot) - y * math.sin(rot), p[1] + x * math.sin(rot) + y * math.cos(rot))
        if e["type"] == "FT-WS":
            add("FT-JBOX", at(0, 0))
            add("FT-DATA", at(1, 0))
        elif care and e["type"] == "I-SINK" and not any(x["type"] == "DG-GFCI" and math.dist(x["p"], at(1.3, .8)) < 2.2 for x in out):       # one over the counter
            add("DG-GFCI", at(1.3, .8), e.get("rot") or 0)
        elif e["type"] == "CL-TABLE":                                 # the computer by the exam table, and power for the table
            side = next((v for v in (-1.5, 1.5) if all(x["type"] != "DG-RECEP" or math.dist(x["p"], at(v, 2.85)) > .8 for x in out)), -2.6)
            add("DG-RECEP", at(side, 2.85), e.get("rot") or 0)
            add("FT-DATA", at(-2.0 if side > 0 or side < -2 else -2.1, 2.85), e.get("rot") or 0)
        elif e["type"] == "CL-WORK":
            for t in (-1.5, 1.5):
                add("FT-DATA", at(t, .95))
        elif e["type"] == "CL-NURSE":
            for t in (-1.2, 1.2):
                add("DG-RECEP", at(t, .3))
                add("FT-DATA", at(t, -.3))
        elif e["type"] in ("FT-DESK", "FT-RECEPT", "FT-CONF"):
            add("FT-DATA", at(.8, .6))
            if e["type"] != "FT-DESK":
                add("DG-RECEP", at(-.8, .6))
        elif e["type"] == "FT-CASH":
            for t in (-2.2, 2.2):
                add("DG-RECEP", at(t, -.5))
                add("FT-DATA", at(t + .9, -.5))
        elif e["type"] == "I-LAV":
            add("DG-GFCI", at(1.35 if e["p"][1] < c["yb"] + 3 else -1.35, .65), e.get("rot") or 0)
        elif e["type"] == "FT-DF":
            x = next((x for x in out if x["type"] == "DG-RECEP" and math.dist(x["p"], at(1.8, .6)) < 1.5), None)
            if x:                                                     # the hall's own outlet stands there already: it is the protected one
                x["type"] = "DG-GFCI"
            else:
                add("DG-GFCI", at(1.8, .6), e.get("rot") or 0)
    # exits: a sign over each, an extinguisher near each; the sign and show window outlets at the front
    T = bim.types_of(q)
    for e in q["els"]:
        if e["kind"] != "door":
            continue
        pl = sol["els"][e["id"]]["plan"]
        g, u = pl["c"], pl["u"]
        host = E[e["host"]]["type"]
        n = next((v for v in ((-u[1], u[0]), (u[1], -u[0])) if any(inside((g[0] + v[0] * 1.2, g[1] + v[1] * 1.2), s["poly"]) for s in sol["spaces"])), (0, 1))
        rot = math.degrees(math.atan2(u[1], u[0]))
        if host in ("FT-FRONT", "FT-REAR"):
            add("FT-EXIT", (g[0] + n[0] * (pl["t"] / 2 + .25), g[1] + n[1] * (pl["t"] / 2 + .25)), rot)
            side = max((-1, 1), key=lambda v: min(math.dist((g[0] + u[0] * v * (pl["w"] / 2 + 1.2), g[1]), x["p"]) for x in out if x["type"] == "DG-SW") if any(x["type"] == "DG-SW" for x in out) else 0)
            add("FT-FE", (g[0] + u[0] * side * (pl["w"] / 2 + .9) + n[0] * (pl["t"] / 2 + .3), g[1] + n[1] * (pl["t"] / 2 + .3)))
    for e in q["els"]:                                                # a sign over the way into the back hall
        if e["kind"] == "door" and abs(sol["els"][e["id"]]["plan"]["c"][1] - c["yb"]) < .1 and abs(sol["els"][e["id"]]["plan"]["c"][0] - K.mx((c["xh"] + c["xr"]) / 2)) < .2:
            add("FT-EXIT", (sol["els"][e["id"]]["plan"]["c"][0], c["yb"] - TP / 2 - .25))
        elif care and e["kind"] == "door" and abs(sol["els"][e["id"]]["plan"]["c"][1] - c["fb"]) < .1:       # and over the way out through the waiting room
            add("FT-EXIT", (sol["els"][e["id"]]["plan"]["c"][0], c["fb"] + TP / 2 + .25))
    for i in range(max(1, math.ceil((c["W"] - 4) / 12))):
        add("FT-JBOX" if i == 0 else "DG-RECEP", (c["W"] * (i + .5) / max(1, math.ceil((c["W"] - 4) / 12)), TF + .15), z=9.5)
    add("I-PANEL", (K.mx(c["xh"] - TP / 2 - .27), c["D"] - TF - (1.3 if use_of(m) == "restaurant" else 2.4)), 90)
    for e in out:
        e.pop("hall", None)
    m["els"] += out


def _number(m):
    """Room and door numbers from the front to the back, and one letter for each size of glass."""
    T, E = bim.types_of(m), {e["id"]: e for e in m["els"]}

    def at(e):
        w = E[e["host"]]
        L = math.dist(w["a"], w["b"])
        return [w["a"][i] + (w["b"][i] - w["a"][i]) * e["at"] / L for i in (0, 1)]
    doors = [e for e in m["els"] if e["kind"] == "door"]
    for i, e in enumerate(sorted(doors, key=lambda e: (not T[e["type"]].get("leaf"), round(at(e)[1]), at(e)[0]))):
        e["mark"] = f"{i + 1:02d}"
    kinds = {}
    for e in m["els"]:
        if e["kind"] == "window":
            kinds.setdefault((e["type"], round(e.get("w") or T[e["type"]]["w"], 2)), []).append(e)
    for i, t in enumerate(sorted(kinds, key=lambda t: (t[0] != "FT-SFW", -t[1]))):
        for e in kinds[t]:
            e["mark"] = "ABCDEFGHJKLMNP"[min(i, 13)]
    for i, e in enumerate(sorted((x for x in m["els"] if x["kind"] == "room"), key=lambda e: (round(e["p"][1] / 6), e["p"][0]))):
        e["number"] = str(101 + i)


# ---------------------------------------------------------------- the way out
def is_fitout(m):
    return any(e.get("type") in ("FT-DEMISE", "FT-FRONT") for e in m["els"])


def use_of(m):
    names = [e.get("name") or "" for e in m["els"] if e["kind"] == "room"]
    return "store" if any(n.startswith("Sales") for n in names) else "restaurant" if any(n.startswith("Dining") for n in names) and "Kitchen" in names else "clinic" if any(n.startswith("Exam room") for n in names) else "office"


def egress(m, sol=None, ways=None, holes=(), ask=(), more=()):
    """Walks the floor on a 6 in grid from every open spot to the nearest outside door, around walls and furniture.
    Returns the people, the exits, the farthest walk and the line it takes. On a floor that is left by stairs, `ways` are the stairs'
    ends there [{"c", "more": what is left to walk after it, ...}], `holes` the openings nobody walks over. `ask` are points
    whose own walk is wanted: it comes back as "asked", None where a point has no way out.
    `more` are outlines of floor outside the walls that people walk on, such as a gallery."""
    import drawold
    if drawold.gone(m):                                               # people walk through the finished space
        m = drawold.after(m)
        sol = None
    sol = sol or bim.solve(m, geometry=False)
    E, T = {e["id"]: e for e in m["els"]}, bim.types_of(m)
    S = [s for s in sol["spaces"] if s["room"]]
    if not S:
        return None
    pts = np.array([p for s in S for p in s["poly"]] + [p for q in more for p in q])
    lo, hi, r = pts.min(0) - 2, pts.max(0) + 2, .5
    nx, ny = (np.ceil((hi - lo) / r)).astype(int)
    gx, gy = np.meshgrid(lo[0] + (np.arange(nx) + .5) * r, lo[1] + (np.arange(ny) + .5) * r, indexing="ij")

    def fill(poly, grow=0.0):
        P = np.array(poly, float)
        if grow:
            c = P.mean(0)
            P = P + np.sign(P - c) * grow
        a = np.zeros_like(gx, bool)
        for (x0, y0), (x1, y1) in zip(P, np.roll(P, -1, 0)):
            hit = (y0 > gy) != (y1 > gy)
            a ^= hit & (gx < (x1 - x0) * (gy - y0) / ((y1 - y0) or 1e-9) + x0)
        return a
    free = np.zeros_like(gx, bool)
    for s in S:
        free |= fill(s["poly"])
    for q in more:
        free |= fill(q)
    for i, q in sol["els"].items():
        if q["kind"] == "item" and (T[E[i]["type"]].get("z") or 0) < 3 and T[E[i]["type"]]["h"] > .5 and T[E[i]["type"]].get("sys") not in ("Power", "Life safety") and not E[i]["type"].startswith(("FT-RTU", "RS-EF", "RS-MAU")):
            free &= ~fill(q["plan"]["poly"])
    for q in sol["els"].values():                                     # walls, and the hand's breadth people keep from them
        if q["kind"] == "wall":
            free &= ~fill(q["plan"]["poly"], .3)
    exits = []
    for i, q in sol["els"].items():
        if q["kind"] != "door":
            continue
        pl = q["plan"]
        u, t = pl["u"], pl["t"] / 2 + .8
        w = pl["w"] / 2 - .2
        free |= fill([(pl["c"][0] + u[0] * a - u[1] * b, pl["c"][1] + u[1] * a + u[0] * b) for a, b in ((-w, -t), (w, -t), (w, t), (-w, t))])
        near = [s for s in S if i in s["open"]]
        if len(near) == 1 and T[E[i]["type"]].get("leaf") and T[E[E[i]["host"]]["type"]].get("ext"):
            exits.append({"id": i, "c": tuple(pl["c"]), "w": pl["w"], "clear": round((2 * CLEAR if T[E[i]["type"]]["leaf"] == 2 else CLEAR) * 12), "room": E[near[0]["room"]]["name"]})
    if ways is not None:
        exits = [dict(w) for w in ways]
        for h in holes:
            free &= ~fill(h)
    if not exits:
        return {"exits": [], "people": [], "total": 0}
    exits.sort(key=lambda e: e["c"][1])
    dist, prev, heap = np.full(free.shape, np.inf), {}, []
    for k, e in enumerate(exits):
        a = tuple(np.clip(((np.array(e["c"]) - lo) / r).astype(int), 0, [nx - 1, ny - 1]))
        if ways is not None:                                          # step off the opening's edge onto open floor
            o = np.argwhere(free)
            if not len(o):
                continue
            n = o[np.argmin(((o - a) ** 2).sum(1))]
            if math.dist(n, a) * r > 2.5:
                continue
            a = tuple(n)
        dist[a] = e.get("more", 0)
        free[a] = True
        heapq.heappush(heap, (float(dist[a]), a))
    st = [(a, b, math.hypot(a, b) * r) for a in (-2, -1, 0, 1, 2) for b in (-2, -1, 0, 1, 2) if math.gcd(a, b) == 1]
    while heap:
        d, a = heapq.heappop(heap)
        if d > dist[a] + 1e-9:
            continue
        for i, j, w in st:
            b = (a[0] + i, a[1] + j)
            if not (0 <= b[0] < nx and 0 <= b[1] < ny) or not free[b] or d + w >= dist[b] - 1e-9:
                continue
            if (abs(i) + abs(j) > 1) and not (free[a[0] + (i > 0) - (i < 0), a[1]] and free[a[0], a[1] + (j > 0) - (j < 0)] and free[b[0] - ((i > 0) - (i < 0)), b[1]] and free[b[0], b[1] - ((j > 0) - (j < 0))]):
                continue
            dist[b] = d + w
            prev[b] = a
            heapq.heappush(heap, (d + w, b))
    # spots a person can stand on: away from pockets the grid leaves behind furniture
    reach = np.isfinite(dist)
    if not reach.any():
        return {"exits": [], "people": [], "total": 0}

    def at(p):
        o = np.argwhere(reach)
        n = o[np.argmin((((o + .5) * r + lo - np.array(p)) ** 2).sum(1))]
        return float(dist[tuple(n)]) if math.dist((n + .5) * r + lo, p) < 3 else None
    asked = [at(p) for p in ask]
    lost = [E[s["room"]]["name"] for s in S if not (reach & fill(s["poly"])).any()]
    far = np.unravel_index(np.argmax(np.where(reach, dist, -1)), dist.shape)
    line, a = [], far
    while a in prev:
        line.append(a)
        a = prev[a]
    line.append(a)
    P = [(float(lo[0] + (i + .5) * r), float(lo[1] + (j + .5) * r)) for i, j in line]
    keep = [P[0]] + [b for a_, b, c_ in zip(P, P[1:], P[2:]) if abs((b[0] - a_[0]) * (c_[1] - b[1]) - (b[1] - a_[1]) * (c_[0] - b[0])) > 1e-6] + [P[-1]]
    use = use_of(m)
    walls = [p for i, q in sol["els"].items() if q["kind"] == "wall" for p in q["plan"]["poly"]]
    W, D = (max(p[k] for p in walls) - min(p[k] for p in walls) for k in (0, 1))
    own = {}
    for s in S:
        nm = E[s["room"]]["name"]
        own[nm if nm not in own else f"{nm} {s['room']}"] = s["area"]
    people = persons(use, W * D, own)
    return {"use": use, "exits": exits, "people": people, "total": sum(p[3] for p in people), "far": round(float(dist[far]), 1), "path": keep, "lost": lost, "asked": asked, "end": round(float(dist[line[-1]]), 1), "diag": math.hypot(W, D), "apart": max((math.dist(a["c"], b["c"]) for a in exits for b in exits), default=0),
            "toilets": sum(nm.startswith("Restroom") for nm in own), "sf": W * D}


def checks(m, sol=None, sprinklers=False):
    """What a fit-out is checked against: common model-code figures, not the code in force at the building."""
    sol = sol or bim.solve(m, geometry=False)
    said = [w["text"] for w in sol["warnings"]]
    import drawfire
    import drawold
    if drawold.gone(m):                                               # the rest looks at the finished space
        m = drawold.after(m)
        sol = bim.solve(m, geometry=False)
    E = {e["id"]: e for e in m["els"]}
    T = bim.types_of(m)
    out = [[False, t] for t in said] + drawfire.checks(m, sol)
    out += [[False, f"A closed space of {s['area']:.0f} SF has no room name."] for s in sol["spaces"] if not s["room"] and s["area"] > 6]
    g = egress(m, sol)
    if not g or not g["exits"]:
        return out + [[False, "The suite has no door to the outside."]]
    use, n, k = g["use"], g["total"], len(g["exits"])
    need = 1 if n <= ONE_EXIT else 2 if n <= 500 else 3
    out.append([k >= need, f"About {n} people by floor area. That asks for {need} exit{'s' * (need > 1)}; {k} drawn."])
    if k > 1:
        far = g["diag"] / (3 if sprinklers else 2)
        out.append([g["apart"] >= far, f"The exits are {g['apart']:.0f} ft apart; {far:.0f} ft is the least for this suite {'with' if sprinklers else 'without'} sprinklers."])
    lim = TRAVEL[use][1 if sprinklers else 0]
    out.append([g["far"] <= lim, f"The farthest walk to an exit is {g['far']:.0f} ft; {lim} ft is the usual limit."])
    wide = sum(e["clear"] for e in g["exits"])
    out.append([wide >= .2 * n, f"The exits are {wide} in wide in the clear; {n} people need {math.ceil(.2 * n)} in."])
    out += [[False, f"{nm} cannot be reached around the walls and furniture."] for nm in g["lost"]]
    t = toilets(use, n)
    out.append([g["toilets"] >= t, f"{t} toilet room{'s' * (t > 1)} for {n} people; {g['toilets']} drawn."])
    for e in m["els"]:
        if e["kind"] == "door" and T[e["type"]].get("leaf") and (e.get("w") or T[e["type"]]["w"]) < 3 and not e["type"].startswith("DG-"):
            out.append([False, f"Door {e.get('mark') or ''} is narrower than 3 ft."])
    for s in sol["spaces"]:
        nm = E[s["room"]]["name"] if s["room"] else ""
        if nm.startswith("Restroom"):
            xs, ys = [p[0] for p in s["poly"]], [p[1] for p in s["poly"]]
            w, d = max(xs) - min(xs), max(ys) - min(ys)
            out.append([min(w, d) >= 7.4, f"{nm} is {w:.1f} x {d:.1f} ft, {'enough' if min(w, d) >= 7.4 else 'too small'} for a 5 ft turning circle beside the toilet's floor space."])
    if use == "restaurant":
        out += restaurant.checks(m, sol, T, n, sprinklers)
    if use == "clinic":
        out += clinic.checks(m, sol)
    # the narrowest way between shelves, desks and walls
    f = [(e, sol["els"][e["id"]]["plan"]["poly"]) for e in m["els"] if e["kind"] == "item" and e["type"] in ("FT-GONDOLA", "FT-WALLSH", "FT-TABLE", "FT-CASH")]
    gap = min((d for i, (a, p) in enumerate(f) for b, q in f[i + 1:] for d in [_apart(p, q)] if d > .3 and {a["type"], b["type"]} != {"FT-CASH", "FT-WALLSH"}), default=None) if use != "restaurant" else None
    if gap is not None:
        out.append([gap >= 3.66, f"The narrowest aisle between fixtures is {gap:.1f} ft; 3.7 ft is the usual least where goods stand on both sides."])
    # nothing on top of anything else
    solid = [(e, sol["els"][e["id"]]["plan"]["poly"]) for e in m["els"] if e["kind"] == "item" and (T[e["type"]].get("z") or 0) < 1 and T[e["type"]].get("sys") not in ("Power", "Life safety") and e["type"] not in ("I-SINK", "DG-CO", "RS-GI", "RS-FS", "RS-EF", "RS-MAU") and not e["type"].startswith("FT-RTU")]
    for i, (a, p) in enumerate(solid):
        for b, q in solid[i + 1:]:
            if _over(p, q) > .05:
                out.append([False, f"{T[a['type']]['name'].split(',')[0]} and {T[b['type']]['name'].split(',')[0].lower()} overlap."])
        ctr = a["p"]
        rm = next((s["poly"] for s in sol["spaces"] if bim.G.inside(ctr, s["poly"])), None)
        if rm is None or any(not bim.G.inside((ctr[0] + (v[0] - ctr[0]) * .97, ctr[1] + (v[1] - ctr[1]) * .97), rm) for v in p):
            out.append([False, f"{T[a['type']]['name'].split(',')[0]} runs into a wall."])
    # door swings kept clear
    for e in m["els"]:
        if e["kind"] == "door" and T[e["type"]].get("leaf"):
            pl = sol["els"][e["id"]]["plan"]
            s, u = 1 if pl["flip"] & 1 == 0 else -1, pl["u"]
            w = pl["w"] / 2
            box = [(pl["c"][0] + u[0] * a - u[1] * b * s, pl["c"][1] + u[1] * a + u[0] * b * s) for a, b in ((-w, .1), (w, .1), (w, pl["w"] / pl["leaf"]), (-w, pl["w"] / pl["leaf"]))]
            back = [(pl["c"][0] + u[0] * a - u[1] * b * s, pl["c"][1] + u[1] * a + u[0] * b * s) for a, b in ((-w, -1.5), (w, -1.5), (w, -.1), (-w, -.1))]
            for a, p in solid:
                if _over(p, box) > .1:
                    out.append([False, f"Door {e.get('mark') or ''} hits the {T[a['type']]['name'].split(',')[0].lower()}."])
                elif _over(p, back) > .1:
                    out.append([False, f"{T[a['type']]['name'].split(',')[0]} stands in front of door {e.get('mark') or ''}."])
            for a in m["els"]:                                        # it hangs on the wall, off the floor
                if a.get("type") == "FT-DF" and _over(sol["els"][a["id"]]["plan"]["poly"], back) > .1:
                    out.append([False, f"The drinking fountain stands in front of door {e.get('mark') or ''}."])
    return out


def _bb(p):
    return min(q[0] for q in p), min(q[1] for q in p), max(q[0] for q in p), max(q[1] for q in p)


def _apart(p, q):
    a, b = _bb(p), _bb(q)
    return math.hypot(max(0, a[0] - b[2], b[0] - a[2]), max(0, a[1] - b[3], b[1] - a[3]))


def _over(p, q):
    a, b = _bb(p), _bb(q)
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
