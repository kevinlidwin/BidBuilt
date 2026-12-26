"""Single-trade bidding: a subcontractor bids one trade of a project, and only that trade.

Four ways in, one bid record:
  a trade window                         the estimator's own bid for one trade. Every trade of the project has its own, opened from the
                                         board that a type of construction lays out (board()); it starts at BidLine's prices
  a project of the subcontractor's own   info["bid_trade"] names the trade; the project's pages, total, proposal and billing
                                         follow that one bid
  a trade bid inside a whole project     a subcontractor bids a trade here; it goes to bid leveling when it is submitted
  a trade package                        a zip the general contractor sends: a bid form that opens in any browser and a PDF of the
                                         trade's sheets and specification pages. The file the form saves is read back in as a bid

A bid keeps its own lines, prices and markups in p["trade_bids"]. It takes quantities from the project's takeoff but is
priced on its own, so it never changes the project's estimate, and the estimate's markups, prices typed by the general
contractor and other bids never go into it. A package is built only from the fields named in package_data().
"""
import copy
import datetime as dt
import io
import json
import math
import os
import re
import uuid
import zipfile

import billing
import docintel
import engine
import gc_tools
import hourfix
import hvacsystem
import pricefix
import publiccost
import scope
import store
import trades
import usualparts
import windowsin

FORMAT = "bidline-trade-bid/1"
MAX = 1e10

# What each trade is called when a subcontractor is chosen from the drop-down
SUB_NAMES = {
    "01-general": "General requirements & site services", "02-demo": "Demolition & site clearing contractor", "02-abatement": "Abatement contractor (asbestos, lead)",
    "03-concrete": "Concrete contractor", "03-precast": "Precast concrete contractor", "04-masonry": "Masonry contractor",
    "05-metals": "Structural & miscellaneous steel contractor", "06-wood": "Carpentry, framing & millwork contractor",
    "07-waterproofing": "Waterproofing contractor", "07-insulation": "Insulation & EIFS contractor", "07-cladding": "Siding & cladding contractor",
    "07-roofing": "Roofing contractor", "07-fireproofing": "Fireproofing & firestopping contractor", "07-sealants": "Caulking & sealant contractor",
    "08-openings": "Doors, frames & hardware contractor", "08-glazing": "Glass, storefront & window contractor", "09-drywall": "Drywall & metal framing contractor",
    "09-ceilings": "Acoustical ceiling contractor", "09-flooring": "Flooring & tile contractor", "09-painting": "Painting contractor",
    "09-finishes": "Specialty finishes contractor", "10-specialties": "Specialties contractor (partitions, signs, accessories)",
    "11-equipment": "Equipment contractor (kitchen, dock, lab)", "12-furnishings": "Furnishings & FF&E contractor",
    "13-special": "Special construction contractor (pools, metal buildings)", "14-conveying": "Elevator & conveying contractor",
    "21-fire": "Fire sprinkler contractor", "22-plumbing": "Plumbing contractor", "23-hvac": "HVAC & mechanical contractor",
    "25-automation": "Building controls contractor", "26-electrical": "Electrical contractor", "27-communications": "Data & communications contractor",
    "28-security": "Fire alarm & security contractor", "31-earthwork": "Excavation & grading contractor", "31-dewater": "Dewatering contractor",
    "31-support": "Shoring & excavation support contractor", "31-foundations": "Pile & deep foundation contractor", "31-erosion": "Erosion control contractor",
    "32-paving": "Paving & flatwork contractor", "32-fence": "Fence, railing & site improvements contractor", "32-landscape": "Landscape contractor",
    "32-walls": "Retaining wall contractor", "33-utilities": "Site utility contractor", "34-transportation": "Rail, bridge & traffic contractor",
    "35-marine": "Marine & waterway contractor",
}

_SITE = ["31-earthwork", "33-utilities", "31-erosion", "32-paving", "32-landscape", "32-fence"]
_MEP = ["26-electrical", "22-plumbing", "23-hvac", "21-fire"]
_INT = ["09-drywall", "09-ceilings", "09-flooring", "09-painting", "08-openings", "06-wood"]
# Types of construction: (id, label, the project kind whose drawing reader fits it, the subcontractors usually on it, most typical first)
PROJECT_TYPES = [
    ("house", "House or addition", "gc", ["06-wood", "03-concrete", "07-roofing", "09-drywall", "22-plumbing", "26-electrical", "23-hvac", "07-insulation", "07-cladding",
                                          "08-glazing", "08-openings", "09-flooring", "09-painting", "04-masonry", "07-waterproofing", "31-earthwork", "32-paving", "32-landscape", "32-fence", "02-demo"]),
    ("multifamily", "Apartments & multifamily", "gc", ["06-wood", "03-concrete", "05-metals", *_MEP, "09-drywall", "07-roofing", "07-cladding", "08-glazing", "08-openings", "09-flooring", "09-painting",
                                                      "07-insulation", "07-waterproofing", "07-fireproofing", "14-conveying", "28-security", "27-communications", "10-specialties", "11-equipment", "04-masonry", *_SITE]),
    ("hotel", "Hotel", "gc", ["06-wood", "03-concrete", "05-metals", *_MEP, "09-drywall", "09-flooring", "09-painting", "08-openings", "08-glazing", "10-specialties", "11-equipment", "12-furnishings",
                              "14-conveying", "27-communications", "28-security", "25-automation", "07-roofing", "07-cladding", "07-insulation", "07-fireproofing", "09-finishes", "13-special", "04-masonry", *_SITE]),
    ("office", "Office building", "gc", ["05-metals", "03-concrete", "08-glazing", *_MEP, *_INT, "07-roofing", "07-fireproofing", "07-waterproofing", "07-sealants", "14-conveying", "27-communications",
                                        "28-security", "25-automation", "10-specialties", "12-furnishings", "04-masonry", *_SITE]),
    ("interior", "Interior fit-out or tenant improvement", "gc", ["02-demo", *_INT, *_MEP, "08-glazing", "27-communications", "28-security", "10-specialties", "09-finishes", "12-furnishings",
                                                                  "07-fireproofing", "07-sealants", "02-abatement"]),
    ("retail", "Retail store", "gc", ["09-drywall", "08-glazing", *_MEP, "09-flooring", "09-ceilings", "09-painting", "06-wood", "08-openings", "10-specialties", "28-security", "27-communications",
                                     "02-demo", "07-roofing", "04-masonry", "03-concrete", "05-metals", "32-paving"]),
    ("restaurant", "Restaurant", "gc", ["11-equipment", "22-plumbing", "23-hvac", "26-electrical", "21-fire", "09-flooring", "09-finishes", "09-drywall", "09-ceilings", "09-painting", "06-wood",
                                       "08-glazing", "08-openings", "02-demo", "10-specialties", "28-security", "12-furnishings"]),
    ("industrial", "Warehouse & industrial", "gc", ["03-concrete", "03-precast", "05-metals", "07-roofing", "13-special", "11-equipment", *_MEP, "08-openings", "07-insulation", "07-cladding", "07-sealants",
                                                   "09-painting", "28-security", *_SITE, "31-foundations"]),
    ("datacenter", "Data center", "datacenter", ["26-electrical", "23-hvac", "25-automation", "27-communications", "28-security", "21-fire", "22-plumbing", "05-metals", "03-concrete", "03-precast", "07-roofing",
                                                "07-fireproofing", "07-insulation", "09-drywall", "09-flooring", "08-openings", "11-equipment", *_SITE, "31-foundations"]),
    ("health", "Hospital & medical", "gc", ["23-hvac", "22-plumbing", "26-electrical", "21-fire", "25-automation", "27-communications", "28-security", *_INT, "09-finishes", "11-equipment", "10-specialties",
                                           "05-metals", "03-concrete", "08-glazing", "07-fireproofing", "07-roofing", "14-conveying", "02-abatement", "02-demo", "12-furnishings"]),
    ("school", "School & public building", "gc", ["04-masonry", "03-concrete", "05-metals", "07-roofing", *_MEP, "25-automation", *_INT, "08-glazing", "10-specialties", "11-equipment", "12-furnishings",
                                                 "27-communications", "28-security", "07-waterproofing", "02-abatement", "02-demo", "14-conveying", *_SITE]),
    ("lab", "Laboratory", "gc", ["23-hvac", "22-plumbing", "26-electrical", "21-fire", "25-automation", "12-furnishings", "11-equipment", "13-special", *_INT, "09-finishes", "27-communications", "28-security",
                                 "05-metals", "03-concrete", "08-glazing", "07-fireproofing", "07-roofing", "14-conveying", "02-demo", *_SITE]),
    ("safety", "Police or fire station", "gc", ["04-masonry", "03-concrete", "05-metals", "07-roofing", *_MEP, "11-equipment", "10-specialties", "28-security", "27-communications", *_INT, "08-glazing", "09-finishes",
                                                "25-automation", "07-cladding", "07-waterproofing", "12-furnishings", "02-abatement", "02-demo", *_SITE]),
    ("recreation", "Gym, pool or community center", "gc", ["04-masonry", "03-concrete", "05-metals", "13-special", "11-equipment", "07-roofing", *_MEP, *_INT, "08-glazing", "10-specialties", "09-finishes", "12-furnishings",
                                                          "25-automation", "27-communications", "28-security", "07-waterproofing", *_SITE]),
    ("garage", "Vehicle garage or public works building", "gc", ["11-equipment", "03-concrete", "13-special", "05-metals", "07-roofing", *_MEP, "08-openings", "07-insulation", "07-cladding", "09-painting", "09-drywall",
                                                                "04-masonry", "10-specialties", "28-security", "27-communications", "02-demo", *_SITE]),
    ("parking", "Parking garage", "gc", ["03-precast", "03-concrete", "05-metals", "31-foundations", "07-waterproofing", "07-sealants", "26-electrical", "21-fire", "22-plumbing", "14-conveying", "28-security", "09-painting",
                                         "04-masonry", "34-transportation", "02-demo", *_SITE]),
    ("road", "Road, bridge & transportation", "earthwork", ["31-earthwork", "32-paving", "34-transportation", "33-utilities", "03-concrete", "03-precast", "05-metals", "31-foundations", "31-erosion", "32-walls",
                                                           "32-fence", "32-landscape", "26-electrical", "31-support", "31-dewater", "02-demo"]),
    ("utilities", "Water, sewer & site utilities", "earthwork", ["33-utilities", "31-earthwork", "31-dewater", "31-support", "31-erosion", "32-paving", "03-concrete", "03-precast", "26-electrical", "32-landscape",
                                                                "02-demo"]),
    ("sitework", "Site development & earthwork", "earthwork", [*_SITE, "31-dewater", "02-demo", "03-concrete", "32-walls", "31-support", "26-electrical"]),
    ("walls", "Retaining walls", "walls", ["32-walls", "03-concrete", "31-earthwork", "31-support", "31-foundations", "31-dewater", "33-utilities", "04-masonry", "03-precast", "31-erosion", "32-fence", "32-paving",
                                          "32-landscape", "02-demo"]),
    ("shoring", "Shoring & deep foundations", "shoring", ["31-support", "31-foundations", "31-dewater", "31-earthwork", "03-concrete", "05-metals", "02-demo", "31-erosion", "33-utilities"]),
    ("marine", "Waterfront & marine", "earthwork", ["35-marine", "31-foundations", "03-concrete", "03-precast", "05-metals", "31-support", "31-dewater", "31-earthwork", "31-erosion", "33-utilities", "02-demo"]),
    ("demolition", "Demolition & abatement", "gc", ["02-demo", "02-abatement", "31-earthwork", "31-erosion", "33-utilities", "26-electrical", "22-plumbing", "31-support"]),
]
TYPE = {t[0]: t for t in PROJECT_TYPES}
# the parts of a trade's window that fit a type of construction best: they come first there, the rest keep their order below
FIRST = {
    "house": {"08-openings": ["Residential doors", "Wood, replacement and storm windows"], "07-roofing": ["Pitched roof", "Pitched roof flashing and vents", "Gutters, downspouts and scuppers"],
              "08-glazing": ["Windows"], "23-hvac": ["Split, heat pump and residential"], "11-equipment": ["Residential, laundry and athletic"], "33-utilities": ["Fees"]},
    "multifamily": {"08-openings": ["Doors and frames", "Residential doors"], "11-equipment": ["Residential, laundry and athletic"], "23-hvac": ["Split, heat pump and residential"], "08-glazing": ["Windows"]},
    "hotel": {"11-equipment": ["Foodservice", "Residential, laundry and athletic"], "23-hvac": ["Split, heat pump and residential"]},
    "restaurant": {"11-equipment": ["Foodservice", "Setting, connection and startup"]},
    "industrial": {"11-equipment": ["Loading dock and warehouse", "Shop cranes and hoists", "Shop booths and vacuum"], "08-openings": ["Overhead and specialty doors"], "22-plumbing": ["Compressed air", "Fixtures"]},
    "health": {"11-equipment": ["Laboratory and medical"], "22-plumbing": ["Fixtures", "Gas and medical gas"]},
    "lab": {"11-equipment": ["Laboratory and medical"], "22-plumbing": ["Fixtures", "Gas and medical gas"], "12-furnishings": ["Casework and laboratory"]},
    "school": {"11-equipment": ["Gymnasium", "Stage and art room", "Foodservice", "Playground surfaces, shade and fitness"], "10-specialties": ["Restrooms", "Lockers, shelving and storage", "Library"]},
    "recreation": {"11-equipment": ["Gymnasium", "Residential, laundry and athletic", "Playground surfaces, shade and fitness", "Stage and art room"], "13-special": ["Pool and spa"],
                   "10-specialties": ["Restrooms", "Lockers, shelving and storage"]},
    "safety": {"11-equipment": ["Fire station", "Detention equipment"], "10-specialties": ["Lockers, shelving and storage"], "08-openings": ["Doors and frames", "Overhead and specialty doors", "Detention doors"],
               "28-security": ["Access control", "Video"]},
    "garage": {"11-equipment": ["Vehicle lifts", "Shop cranes and hoists", "Shop fluids", "Wash bay", "Shop furniture", "Fuel island", "Shop booths and vacuum"], "13-special": ["Metal building"],
               "08-openings": ["Overhead and specialty doors"], "22-plumbing": ["Fixtures", "Compressed air"], "23-hvac": ["Air equipment", "Shop exhaust and dust duct"]},
    "parking": {"11-equipment": ["Parking equipment"], "07-waterproofing": ["Decks"], "07-sealants": ["Floors and paving"], "26-electrical": ["Lighting", "Vehicle charging"], "34-transportation": ["Guarded vehicle entrance"]},
    "road": {"32-paving": ["Asphalt", "Concrete paving, machine laid", "Pavement recycling", "Asphalt surface treatments"]},
}
# a whole project (made from BidLine's own list of kinds) uses the type nearest to it
KIND_TYPE = {"building": "office", "datacenter": "datacenter", "gc": "office", "store": "retail", "retail": "interior", "framing": "house", "walls": "walls", "shoring": "shoring",
             "foundations": "shoring", "slopes": "sitework", "earthwork": "sitework"}
# drawing disciplines whose sheets belong to a trade whatever words they carry
DISCIPLINE = {
    "Electrical": ("26-electrical", "27-communications", "28-security"), "Telecom": ("27-communications", "28-security"), "Plumbing": ("22-plumbing",),
    "Mechanical": ("23-hvac", "25-automation"), "Fire protection": ("21-fire",), "Structural": ("03-concrete", "05-metals", "03-precast", "31-foundations"),
    "Landscape": ("32-landscape", "32-fence"), "Demolition": ("02-demo", "02-abatement"), "Interiors": ("09-flooring", "09-painting", "09-ceilings", "09-finishes", "12-furnishings"),
    "Civil": ("31-earthwork", "31-dewater", "31-support", "31-erosion", "32-paving", "32-walls", "33-utilities", "34-transportation", "35-marine"),
}
MARKUPS = ("tax", "cont", "overhead", "profit", "bond")
BIDDER = ("name", "contact", "phone", "email", "license", "street", "city", "state", "zip")
TEXTS = ("inclusions", "exclusions", "clarifications", "schedule")


# ------------------------------------------------------------------ small helpers
def _id():
    return uuid.uuid4().hex[:10]


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def _n(v, lo=0.0, hi=MAX):
    """A number from a form or a returned file, or None when it is blank or not a finite number."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(str(v).replace(",", "").replace("$", "").strip())
    except ValueError:
        return None
    return max(lo, min(hi, x)) if math.isfinite(x) else None


def _s(v, n=200):
    return re.sub(r"[\x00-\x08\x0b-\x1f]", " ", str(v if v is not None else "")).strip()[:n]


def _alts(v):
    out = []
    for a in (v if isinstance(v, list) else [])[:40]:
        if isinstance(a, dict) and _s(a.get("desc")):
            out.append({"desc": _s(a.get("desc")), "amount": _n(a.get("amount"), -MAX) or 0.0})
    return out


def sections(t, ty):
    """The parts of a trade's window in the order that suits the type of construction."""
    have = t["form"]["sections"]
    first = [x for x in FIRST.get(ty, {}).get(t["id"], ()) if x in have]
    return first + [x for x in have if x not in first]


def sub_name(tid):
    return SUB_NAMES.get(tid) or trades.names().get(tid, tid)


def type_of(p):
    i = p["info"]
    if i.get("sub_type") in TYPE:
        return i["sub_type"]
    if i.get("kind") == "building":                      # a building read from plans: a house starts on house values, not an office's
        try:
            import finish
            return {"house": "house", "fitout": "interior", "shed": "industrial"}.get(finish.kind_of(p), "office")
        except Exception:
            pass
    return KIND_TYPE.get(i.get("kind") or "retail", "office")


def choices():
    """The drop-downs: types of construction, each with the subcontractors usual on it. Every other trade stays reachable."""
    T = trades.trades()
    return {"types": [{"id": i, "label": label, "kind": kind, "trades": list(dict.fromkeys(ts))} for i, label, kind, ts in PROJECT_TYPES],
            "trades": [{"id": t["id"], "label": sub_name(t["id"]), "name": t["name"], "family": t["family"]} for t in T], "kind_types": KIND_TYPE}


# ------------------------------------------------------------------ what the documents hold for one trade
def documents(p, tid):
    """The trade's pages: drawings (its own discipline first, then sheets that mention it), specification sections, addenda
    and other pages. suggested marks the ones that go in a package unless they are unticked."""
    t = trades.trade(tid)
    rx = scope._kw_rx(t["keywords"])
    cur = [s for s in p.get("sheets") or [] if not s.get("superseded_by")]
    text = lambda s: docintel.page_text(p["id"], s["id"])
    row = lambda s, k, why, sug: {"sid": s["id"], "sheet_no": s.get("sheet_no") or "", "title": _s(s.get("title"), 90), "page": s.get("page"), "set": s.get("set") or "Bid set",
                                  "mentions": k, "why": why, "suggested": sug}
    draw, other = [], []
    ground = tid.startswith("31-") or tid in ("32-walls", "33-utilities", "35-marine")
    for s in cur:
        dtp, k = s.get("doc_type"), len(rx.findall(text(s)))
        own = tid in DISCIPLINE.get(s.get("discipline"), ())
        if dtp == "drawing":
            if own:
                draw.append((0, -k, row(s, k, f"{s['discipline']} sheet", True)))
            elif k:
                draw.append((1, -k, row(s, k, f"mentions this trade {k} time{'s' if k != 1 else ''}", True)))
            elif s.get("discipline") == "General":
                draw.append((2, 0, row(s, 0, "general sheet", True)))
            elif not s.get("sheet_no") and len(set(re.findall(r"[A-Za-z]{4,}", text(s)))) < 15:      # lettering drawn as lines or scanned: silence is not a no
                draw.append((2, 1, row(s, 0, "BidLine can't read the lettering on this sheet, so look at it", True)))
            else:
                draw.append((3, 0, row(s, 0, "does not mention this trade", False)))
        elif dtp == "addendum":
            other.append(row(s, k, "addendum", True))
        elif dtp == "report":
            other.append(row(s, k, "soil or site report", ground))
        elif dtp == "bid document":
            other.append(row(s, k, "bid document", False))
    draw.sort(key=lambda x: x[:2])
    specs = [{"section": x["section"], "title": x["title"], "sids": x["pages"], "submittals": x.get("submittals", [])[:20]}
             for x in (p.get("docs") or {}).get("specs", []) if scope.trade_of_csi(x.get("csi") or x["section"]) == tid]
    sc = next((x for x in (p.get("scope") or {}).get("trades", []) if x["id"] == tid), None) or {}
    ok = {s["id"] for s in cur if s.get("doc_type") in ("drawing", "addendum")}
    return {"sheets": [r for *_, r in draw], "specs": specs, "other": other,
            "notes": [{"sid": n["sid"], "where": n["where"], "text": n["text"]} for n in sc.get("notes", []) if n["sid"] in ok][:30],
            "addenda": documents_addenda(p)}


def quantities(p, tid):
    """The trade's quantities in the project, with no price on them: takeoff lines, and wall readings that have no assembly."""
    who = trades.line_trades(p)
    out, seen = [], {}
    def add(code, desc, unit, qty, where, conf):
        q = _n(qty)
        if not q:
            return
        k = f"{code}|{desc}|{unit}"
        if k in seen:                       # the same item read two ways, or on two forms: one line
            seen[k]["qty"] = round(seen[k]["qty"] + q, 4)
            return
        seen[k] = {"key": k, "code": code, "desc": desc, "unit": unit, "qty": round(q, 4), "where": where, "confidence": conf}
        out.append(seen[k])
    for it in p.get("takeoff") or []:
        if who.get(it.get("id")) == tid and (not it.get("window") or it.get("window_qty") is not None):      # what a window added to the estimate itself is not read back (windowsin.py)
            sh = ", ".join(dict.fromkeys(str(x.get("sheet_no") or "") for x in it.get("trace") or []))
            add(it["code"], _s(it.get("desc")), it.get("unit") or "EA", it["window_qty"] if it.get("window") else it.get("qty"), _s(sh or {"manual": "typed quantity"}.get(it.get("method"), it.get("method")), 120), it.get("confidence") or "medium")
    for w in scope._wall_quantities(p).get(tid, []):
        add("OTHER", _s(w["desc"]), w["unit"], w["qty"], _s(w.get("source"), 120), "medium")
    return out


# ------------------------------------------------------------------ the bid
def find(p, bid):
    b = next((x for x in p.get("trade_bids") or [] if x["id"] == bid), None)
    if not b:
        raise KeyError("Trade bid not found")
    return b


def main_bid(p):
    """The bid that a subcontractor's own project is about."""
    tid = p["info"].get("bid_trade")
    return next((b for b in p.get("trade_bids") or [] if b["trade"] == tid), None) if tid else None


def _line(src, code, desc, unit, qty, **kw):
    return {"id": _id(), "src": src, "code": code, "desc": desc, "unit": unit, "qty_src": qty, "qty": qty, "mat": None, "lab": None, "eq": None, "on": True, "where": "", "confidence": "high", **kw}


def new_bid(p, tid, bidder=None, prices=None, window=False):
    t = trades.trade(tid)
    if not t:
        raise ValueError("Choose a trade from the list")
    own = bool(p["info"].get("bid_trade"))
    who = {k: _s((bidder or {}).get(k), 120) for k in BIDDER}
    if (own or window) and not who["name"]:
        co = store.get_company()
        who = {k: _s(co.get(k), 120) for k in BIDDER}
    sc = next((x for x in (p.get("scope") or {}).get("trades", []) if x["id"] == tid), None) or t
    # in a general contractor's project the catalog holds the contractor's own costs, so prices start blank unless asked for
    b = {"id": _id(), "trade": tid, "created": _now(), "updated": _now(), "bidder": who, "prices": prices if prices in ("catalog", "blank") else ("catalog" if own or window else "blank"),
         "labor": p["info"].get("labor") or "Open shop", "lines": [], "form": {}, "pulled": False,
         "markups": {"tax": _n(p["info"].get("markup_tax")) or 0.0, "cont": 0.0, "overhead": 10.0, "profit": 10.0, "bond": 0.0}, "lump": None, "alternates": [],
         "inclusions": "\n".join(sc.get("inclusions") or []), "exclusions": "\n".join(sc.get("exclusions") or []), "clarifications": "", "schedule": "",
         "valid_days": 30, "addenda": [], "show_lines": True, "submitted": None, "window": bool(window)}
    p.setdefault("trade_bids", []).append(b)
    pull(p, b)
    reprice(p, b)
    return b


def window(p, tid):
    """The estimator's own bidding window for a trade: the one there is, or a new one."""
    if p["info"].get("bid_trade"):
        raise ValueError("This project is for one trade only")
    return next((b for b in p.get("trade_bids") or [] if b.get("window") and b["trade"] == tid), None) or new_bid(p, tid, window=True)


def starts(p, t, b=None):
    """The calculator's starting values on this type of construction, where they differ from the form's own. The building's area
    fills in the floor area of the trades that work from it, until the window's calculator has been used (b)."""
    out = dict((t["form"].get("types") or {}).get(type_of(p), {}))
    weeks = _n(p["info"].get("duration_weeks"))
    if t["id"] == "01-general" and weeks == 12 and p["info"].get("kind") == "building" and _n(p["info"].get("gsf")):     # 12 is only what a new project starts with
        import finish
        weeks = finish.weeks_of(p) or weeks
    if t["id"] == "01-general" and weeks:
        out["weeks"] = weeks
    if t["id"] in publiccost.AREA_TRADES and publiccost.area(p) and b is not None and not b["form"]:
        out["area_sf"] = publiccost.area(p)
    return out


def pull(p, b):
    """Bring in the trade's quantities as they stand. What was typed on a line (its quantity, prices, tick) is kept."""
    old = {x["key"]: x for x in b["lines"] if x["src"] == "drawings"}
    fresh = []
    for q in quantities(p, b["trade"]):
        o = old.get(q["key"])
        if o:
            edited = abs(o["qty"] - o["qty_src"]) > 1e-9
            fresh.append({**o, "qty_src": q["qty"], "qty": o["qty"] if edited else q["qty"], "where": q["where"], "confidence": q["confidence"]})
        else:
            fresh.append(_line("drawings", q["code"], q["desc"], q["unit"], q["qty"], key=q["key"], where=q["where"], confidence=q["confidence"]))
    b["lines"] = fresh + [x for x in b["lines"] if x["src"] != "drawings"]
    b["pulled"] = bool(p.get("takeoff") or p.get("sheets"))
    return b


def stale(p, b):
    """The project's quantities for this trade are not the ones the bid was built on."""
    return {q["key"]: q["qty"] for q in quantities(p, b["trade"])} != {x["key"]: x["qty_src"] for x in b["lines"] if x["src"] == "drawings"}


def apply_form(p, b, inputs):
    """The trade's estimating form adds its lines to this bid (not to the project's estimate), in place of its last ones."""
    t = trades.trade(b["trade"])
    keys = {d["key"] for d in t["form"]["drivers"]}
    typed = {k: _n(v) for k, v in (inputs or {}).items() if k in keys and _n(v) is not None}
    old = {x["code"]: x for x in b["lines"] if x["src"] == "form"}
    start = starts(p, t, b)
    if inputs is not None and "area_sf" in start and "area_sf" not in typed:      # kept with the bid: a new building area later on does not move it
        typed["area_sf"] = start["area_sf"]
    rows = [] if inputs is None else trades.evaluate(t, {**start, **typed})
    lines, by = [], {}
    for r in rows:
        if r["asm"] in by:
            by[r["asm"]]["qty"] = by[r["asm"]]["qty_src"] = round(by[r["asm"]]["qty"] + r["qty"], 4)
            continue
        o = old.get(r["asm"], {})
        by[r["asm"]] = _line("form", r["asm"], r["desc"], r["unit"], r["qty"], where="calculator", mat=o.get("mat"), lab=o.get("lab"), eq=o.get("eq") if o else None, on=o.get("on", True))
        lines.append(by[r["asm"]])
    b["lines"] = [x for x in b["lines"] if x["src"] != "form"] + lines
    b["form"] = {} if inputs is None else typed
    return b


def update(p, b, d):
    """Save what was typed. Only the fields named here change."""
    A = engine.assemblies()
    for k in BIDDER:
        if isinstance(d.get("bidder"), dict) and k in d["bidder"]:
            b["bidder"][k] = _s(d["bidder"][k], 120)
    for k in MARKUPS:
        if isinstance(d.get("markups"), dict) and k in d["markups"]:
            b["markups"][k] = _n(d["markups"][k], 0, 100) or 0.0
    for k in TEXTS:
        if k in d:
            b[k] = str(d[k] or "").replace("\r", "")[:6000]
    if d.get("prices") in ("catalog", "blank"):
        b["prices"] = d["prices"]
    if d.get("labor") in ("Union / prevailing wage", "Open shop"):
        b["labor"] = d["labor"]
    if "lump" in d:
        b["lump"] = _n(d["lump"]) or None
    if "alternates" in d:
        b["alternates"] = _alts(d["alternates"])
    if "valid_days" in d:
        b["valid_days"] = int(_n(d["valid_days"], 1, 365) or 30)
    if "show_lines" in d:
        b["show_lines"] = bool(d["show_lines"])
    if isinstance(d.get("addenda"), list):
        b["addenda"] = [_s(x, 60) for x in d["addenda"][:30]]
    by = {x["id"]: x for x in b["lines"]}
    for u in d.get("lines") or []:
        x = by.get(u.get("id")) if isinstance(u, dict) else None
        if not x:
            continue
        if "qty" in u:
            q = _n(u["qty"])
            x["qty"] = x["qty_src"] if q is None else q
        for k in ("mat", "lab", "eq"):
            if k in u:
                x[k] = _n(u[k])
        if "on" in u:
            x["on"] = bool(u["on"])
        if x["src"] == "manual" and x["code"] == "OTHER":
            for k, n in (("desc", 200), ("unit", 12)):
                if k in u:
                    x[k] = _s(u[k], n)
    a = d.get("add")
    if isinstance(a, dict):
        c = A.get(a.get("code"))
        b["lines"].append(_line("manual", c["code"] if c else "OTHER", c["desc"] if c else (_s(a.get("desc")) or "New item"), c["unit"] if c else (_s(a.get("unit"), 12) or "LS"),
                                _n(a.get("qty")) or 1.0, where="typed"))
    if d.get("remove"):
        b["lines"] = [x for x in b["lines"] if not (x["id"] == d["remove"] and x["src"] == "manual")]
    b["updated"] = _now()
    return b


def _markup(b):
    """What the markups make of $1 of material, and of $1 of labor or equipment (sales tax is on material only)."""
    m = b["markups"]
    k = (1 + m["cont"] / 100) * (1 + m["overhead"] / 100) * (1 + m["profit"] / 100) * (1 + m["bond"] / 100)
    return (1 + m["tax"] / 100) * k, k


def _calc(b, mat, wages, equip):
    m, lab = b["markups"], wages + equip
    tax = mat * m["tax"] / 100
    cont = (mat + lab + tax) * m["cont"] / 100
    oh = (mat + lab + tax + cont) * m["overhead"] / 100
    profit = (mat + lab + tax + cont + oh) * m["profit"] / 100
    bond = (mat + lab + tax + cont + oh + profit) * m["bond"] / 100
    parts = {"material": mat, "labor": wages, "equipment": equip, "direct": mat + lab, "tax": tax, "cont": cont, "overhead": oh, "profit": profit, "bond": bond}
    out = {k: round(v, 2) for k, v in parts.items()}
    out["computed"] = round(sum(out[k] for k in ("material", "labor", "equipment", "tax", "cont", "overhead", "profit", "bond")), 2)
    out["total"] = round(b["lump"], 2) if b.get("lump") else out["computed"]
    return out


def reprice(p, b):
    """Price the bid's lines the way BidLine prices a takeoff, on a copy that holds nothing but this bid."""
    A = engine.assemblies()
    rows = []
    for x in b["lines"]:
        ln = {"id": x["id"], "code": x["code"], "desc": x["desc"], "unit": x["unit"], "qty": x["qty"], "raw_qty": x["qty"], "method": "manual", "basis": "", "confidence": "high",
              "mat_unit": 0.0, "lab_unit": 0.0}
        rows.append(ln)
    q = {"id": p["id"], "info": {**copy.deepcopy(p["info"]), "labor": b["labor"]}, "takeoff": rows, "sheets": [], "files": [], "docs": {}}
    if rows:
        engine.compute(q)
    moved = hourfix.bid_rows(b, q["takeoff"], p["info"])
    repriced = pricefix.bid_rows(b, q["takeoff"], p["info"])
    mat = lab = equip = hours = starter = 0.0
    km, kl = _markup(b)
    for x, r in zip(b["lines"], q["takeoff"]):
        # BidLine's price on each side unless one is typed or the bid starts blank. A labor price typed before there was an
        # equipment column (no "eq" on the line) covered both, so nothing is added to it
        eq = r.get("equip_unit") or 0.0
        ours = {"mat": r["mat_unit"], "lab": round(r["lab_unit"] - eq, 2), "eq": eq} if x["code"] in A and b["prices"] == "catalog" else {"mat": 0.0, "lab": 0.0, "eq": 0.0}
        if x["lab"] is not None and "eq" not in x:
            ours["eq"] = 0.0
        for side in ("mat", "lab", "eq"):
            x[side + "_unit"] = ours[side] if x.get(side) is None else x[side]
        x["bare"] = round(x["mat_unit"] + x["lab_unit"] + x["eq_unit"], 2)
        x["op_unit"] = round(x["mat_unit"] * km + (x["lab_unit"] + x["eq_unit"]) * kl, 2)
        x["total"] = round(x["qty"] * (x["mat_unit"] + x["lab_unit"] + x["eq_unit"]), 2)
        x["hours"] = round(x["qty"] * (r.get("lab_hours") or 0), 2) if x["lab"] is None and b["prices"] == "catalog" else 0.0
        x["unpriced"] = not (x["mat_unit"] or x["lab_unit"] or x["eq_unit"])
        x["starter"] = bool((A.get(x["code"]) or {}).get("starter")) and b["prices"] == "catalog" and (x["mat"] is None or x["lab"] is None)
        if x["on"]:
            mat += x["qty"] * x["mat_unit"]
            lab += x["qty"] * x["lab_unit"]
            equip += x["qty"] * x["eq_unit"]
            hours += x["hours"]
            starter += x["total"] if x["starter"] else 0
    b["totals"] = {**_calc(b, mat, lab, equip), "hours": round(hours, 1), "starter": round(starter, 2)}
    if moved:
        b["hour_notice"] = {**hourfix.notice(moved, b["totals"]["computed"], kl), "name": trades.names().get(b["trade"], b["trade"])}
    if repriced:
        b["price_notice"] = {**pricefix.notice(repriced, b["totals"]["computed"], sum(r["mat"] * km + r["lab"] * kl for r in repriced)), "name": trades.names().get(b["trade"], b["trade"])}
    return b


def public(p, b):
    """What public estimates of this type of construction carried for the trade. A window is compared together with the other
    windows of its group, a subcontractor's bid on its own."""
    mine = [x for x in p.get("trade_bids") or [] if x.get("window")] if b.get("window") else []
    return publiccost.compare(p, type_of(p), b["trade"], {**{x["trade"]: x["totals"]["total"] for x in mine}, b["trade"]: b["totals"]["total"]})


def checks(p, b):
    """What to settle before this bid goes out."""
    out = []
    on = [x for x in b["lines"] if x["on"]]
    if not b["bidder"].get("name"):
        out.append("Enter the subcontractor's company name.")
    if stale(p, b):
        out.append("The takeoff's quantities have changed since this bid took them. Update them, or keep yours.")
    n = [x for x in on if x["unpriced"]]
    if n and not b.get("lump"):
        out.append(f"{len(n)} included line{'s have' if len(n) != 1 else ' has'} no price yet.")
    a, f = {x["code"] for x in on if x["src"] == "drawings"}, {x["code"] for x in on if x["src"] != "drawings"}
    dup = sorted((a & f) - {"OTHER"})
    if dup:
        out.append("Counted twice? These are in the drawing quantities and were also added by the calculator or by hand: " + ", ".join(dup[:8]) + ". Untick one.")
    low = [x for x in on if x["confidence"] == "low"]
    if low:
        out.append(f"{len(low)} quantit{'ies were' if len(low) != 1 else 'y was'} read with low confidence. Check them on the sheets.")
    if b["totals"].get("starter") and not b.get("lump"):
        out.append(f"{billing.money(b['totals']['starter'], False)} of the direct cost is at BidLine's starter prices, which are assumptions. Type your own.")
    miss = [x for x in documents_addenda(p) if x not in b["addenda"]]
    if miss:
        out.append("Addenda not acknowledged: " + ", ".join(miss) + ".")
    name = trades.names().get(b["trade"])
    gaps = [g["item"] for g in p.get("gaps") or [] if g["trade"] == name and not g["resolved"] and g["severity"] in ("high", "medium")]
    if gaps:
        out.append("The documents show these for this trade. Price them or exclude them: " + "; ".join(gaps[:6]) + ".")
    said = publiccost.note(public(p, b), name)
    if said:
        out.append(said)
    return out


def documents_addenda(p):
    """The addenda received, each once (the reading lists one entry per page)."""
    out = []
    for a in (p.get("docs") or {}).get("addenda", []):
        name = a.get("set") or ""
        if not name or name == "Bid set":        # bound in with the bid set: its own number, from its title
            m = re.search(r"ADDENDUM\s+(?:NO\.?|NUMBER|#)?\s*(\d+)", str(a.get("title") or ""), re.I)
            name = f"Addendum {m.group(1)}" if m else "Addendum in the bid set"
        out.append(name)
    return list(dict.fromkeys(out))


# ------------------------------------------------------------------ into bid leveling
def package_key(p, tid):
    """The leveling package this trade's bids go to: the one its other bids are in, else the one holding most of its lines."""
    for x in p.get("bids") or []:
        if x.get("trade") == tid:
            return x["package"]
    who, cost = trades.line_trades(p), {}
    for k, pk in gc_tools.packages(p).items():
        ids = pk.get("ids") or []
        hits = sum(1 for i in ids if who.get(i) == tid)
        if hits:
            cost[k] = hits
    return max(cost, key=cost.get) if cost else tid


def _to_level(p, tid, bidder, amount, lines, exclusions, alternates, notes, link):
    """Add or replace the bid in p["bids"]. lines: [{code, qty, on}] the bidder's own list."""
    key = package_key(p, tid)
    inc = sorted({x["code"] for x in lines if x["on"]})
    exc = sorted({x["code"] for x in lines if not x["on"]} - set(inc))
    ours, theirs = {}, {}
    for q in quantities(p, tid):
        ours[q["code"]] = ours.get(q["code"], 0) + q["qty"]
    for x in lines:
        if x["on"]:
            theirs[x["code"]] = theirs.get(x["code"], 0) + (x["qty"] or 0)
    diff = [f"{c}: their quantity {theirs[c]:,.0f}, yours {ours[c]:,.0f}" for c in inc if c != "OTHER" and ours.get(c) and abs(theirs[c] / ours[c] - 1) > 0.10]
    alt = "; ".join(f"{a['desc']}: {'add' if a['amount'] >= 0 else 'deduct'} {billing.money(abs(a['amount']), False)}" for a in alternates)
    rec = next((x for x in p.get("bids") or [] if x.get("trade_link") == link), None)
    if not rec:
        rec = gc_tools.add_bid(p, {"bidder": bidder, "package": key, "amount": amount, "includes": inc, "excludes": exc})
    rec.update({"bidder": bidder, "package": key, "amount": round(amount, 2), "includes": inc, "excludes": exc, "exclusions_text": exclusions[:20], "alternates": alt,
                "notes": notes, "trade": tid, "trade_link": link, "qty_flags": diff[:6], "received": dt.date.today().isoformat()})
    gc_tools.refresh(p)
    return rec


def submit(p, b):
    if not b["bidder"].get("name"):
        raise ValueError("Enter the subcontractor's company name first")
    if not b["totals"].get("total"):
        raise ValueError("This bid has no price yet")
    b["submitted"] = {"amount": b["totals"]["total"], "date": _now()}
    if not p["info"].get("bid_trade"):          # a subcontractor's own project has no other bids to compare with
        _to_level(p, b["trade"], b["bidder"]["name"], b["totals"]["total"], b["lines"], billing._lines_text(b["exclusions"]), b["alternates"], "Trade bid made in BidLine.", "bid:" + b["id"])
    return b


def remove(p, b):
    p["trade_bids"] = [x for x in p["trade_bids"] if x["id"] != b["id"]]
    p["bids"] = [x for x in p.get("bids") or [] if x.get("trade_link") != "bid:" + b["id"]]
    gc_tools.refresh(p)


# ------------------------------------------------------------------ the proposal
def _client(p):
    if p["info"].get("bid_trade"):
        return billing.billing(p)["client"]
    return store.get_company()


def work_of(name):
    """A trade's name inside a sentence: small letters, but HVAC and FF&E stay as they are."""
    return " ".join(w if sum(c.isupper() for c in w) > 1 else w.lower() for w in name.split(" "))


def proposal(p, b):
    e, i, T = billing.e, p["info"], b["totals"]
    t = trades.trade(b["trade"])
    today = dt.date.today()
    on = [x for x in b["lines"] if x["on"]]
    specs = [f"{x['section']} {x['title']}" for x in (p.get("docs") or {}).get("specs", []) if scope.trade_of_csi(x.get("csi") or x["section"]) == b["trade"]]
    body = [billing._letterhead(b["bidder"], "TRADE BID", f"{t['name']} · {billing._fmt_long(today)}"),
            f'<table class="kv"><tr><td width="50%" style="border:none"><b>To</b><br/>{billing._client_block(_client(p))}</td>'
            f'<td width="50%" style="border:none"><b>Project</b><br/>{e(i.get("name"))}<br/>{e(i.get("location") or "")}<br/>'
            f'<span class="muted">Valid until {billing._fmt_long(today + dt.timedelta(days=b["valid_days"]))}</span></td></tr></table>',
            f"<p>{e(b['bidder']['name']) + ' proposes' if b['bidder'].get('name') else 'We propose'} to furnish the labor, materials, equipment and supervision for the {e(work_of(t['name']))} work only, as described below.</p>",
            "<h2>Bid price</h2>", f'<div class="box"><div class="big">{billing.money(T["total"])}</div><div>{e(billing.money_words(T["total"]))}</div></div>']
    if specs:
        body += ["<h2>Specification sections</h2>", billing._ul(specs[:30])]
    if b["show_lines"] and on:
        body += ["<h2>Quantities included</h2>", billing._table(["Item", "Quantity", "Unit"], [[e(billing.client_words(x["desc"])), f"{x['qty']:,.2f}".rstrip("0").rstrip("."), e(x["unit"])] for x in on], num_cols=(1,))]
    if b["alternates"]:
        body += ["<h2>Alternates (not in the bid price)</h2>",
                 billing._table(["Alternate", "Price"], [[e(a["desc"]), ("Add " if a["amount"] >= 0 else "Deduct ") + billing.money(abs(a["amount"]), False)] for a in b["alternates"]], num_cols=(1,))]
    off = [f"{billing.client_words(x['desc'])} ({x['qty']:,.0f} {x['unit']})" for x in b["lines"] if not x["on"]]
    for title, items in (("Inclusions", billing._lines_text(b["inclusions"])), ("Exclusions", billing._lines_text(b["exclusions"]) + off), ("Clarifications", billing._lines_text(b["clarifications"]))):
        if items:
            body += [f"<h2>{title}</h2>", billing._ul(items)]
    if b["schedule"]:
        body += ["<h2>Schedule</h2>", f"<p>{e(b['schedule'])}</p>"]
    if b["addenda"]:
        body += ["<h2>Addenda acknowledged</h2>", billing._ul(b["addenda"])]
    body.append(f'<table class="sig"><tr><td width="50%"><b>{e(b["bidder"].get("name") or "Subcontractor")}</b><br/><br/>By: ______________________________<br/>Name: '
                f'{e(b["bidder"].get("contact") or "__________________________")}<br/>Date: ___________________________</td><td width="50%"><b>Accepted by</b><br/><br/>'
                "By: ______________________________<br/>Name: ___________________________<br/>Date: ___________________________</td></tr></table>")
    return billing._render("".join(body), f"{b['bidder'].get('name') or 'Trade bid'} · {t['name']} · {i.get('name')}")


def basis(p):
    """The proposal, schedule of values and invoices of a subcontractor's own project (billing.estimate_basis reads this)."""
    b = main_bid(p)
    t = trades.trade(p["info"]["bid_trade"]) or {"name": "Trade"}
    out = {"total": 0.0, "lines": [], "scope": f"{t['name']} work only, per the drawings and specifications.", "inclusions": [], "exclusions": [], "assumptions": [], "alternates": []}
    if not b:
        return out
    T = b["totals"]
    on = [x for x in b["lines"] if x["on"] and x["total"]]
    d = sum(x["total"] for x in on)
    # each line carries its share of the markups, so the schedule of values adds up to the bid
    lines = [{"code": f"{n + 1:02d}", "desc": billing.client_words(x["desc"]), "amount": round(x["total"] * T["total"] / d, 2)} for n, x in enumerate(on)] if d else []
    if lines:
        lines[-1]["amount"] = round(lines[-1]["amount"] + T["total"] - sum(x["amount"] for x in lines), 2)
    elif T["total"]:
        lines = [{"code": "01", "desc": f"{t['name']} (lump sum)", "amount": T["total"]}]
    out.update(total=T["total"], lines=lines, inclusions=billing._lines_text(b["inclusions"]), alternates=[dict(a) for a in b["alternates"]], assumptions=billing._lines_text(b["clarifications"]),
               exclusions=billing._lines_text(b["exclusions"]) + [x["desc"] for x in b["lines"] if not x["on"]])
    if b["schedule"]:
        out["schedule_text"] = b["schedule"]
    return out


# ------------------------------------------------------------------ the trade package a subcontractor fills out alone
def new_package(p, tid, d):
    """Fix what goes in the package. The lines are kept here, so what comes back is read against what was sent."""
    t = trades.trade(tid)
    if not t:
        raise ValueError("Choose a trade from the list")
    D = documents(p, tid)
    allowed = [r["sid"] for r in D["sheets"] + D["other"]]
    want = d.get("sheets") if isinstance(d.get("sheets"), list) else [r["sid"] for r in D["sheets"] + D["other"] if r["suggested"]]
    secs = d.get("specs") if isinstance(d.get("specs"), list) else [x["section"] for x in D["specs"]]
    co = store.get_company()
    pk = {"id": _id(), "trade": tid, "created": _now(), "due": _s(d.get("due"), 40), "note": _s(d.get("note"), 2000), "show_qty": bool(d.get("show_qty", True)),
          "reply_to": {"company": _s(co.get("name"), 120), "contact": _s(d.get("contact") or co.get("contact"), 120), "email": _s(d.get("email") or co.get("email"), 120), "phone": _s(co.get("phone"), 40)},
          "sheets": [s for s in allowed if s in set(want)], "specs": [x["section"] for x in D["specs"] if x["section"] in set(secs)],
          "lines": [{"id": _id(), "code": q["code"], "desc": q["desc"], "unit": q["unit"], "qty": q["qty"], "where": q["where"]} for q in quantities(p, tid)], "returns": []}
    p.setdefault("trade_packages", []).append(pk)
    return pk


def find_package(p, kid):
    k = next((x for x in p.get("trade_packages") or [] if x["id"] == kid), None)
    if not k:
        raise KeyError("Package not found")
    return k


def package_data(p, k):
    """Everything the subcontractor receives in the form. Nothing else of the project goes out: no prices, no markups, no
    estimate total, no other bids, no other trades, no assembly codes, no file names."""
    t, i, D = trades.trade(k["trade"]), p["info"], documents(p, k["trade"])
    sh = {r["sid"]: r for r in D["sheets"] + D["other"]}
    sc = next((x for x in (p.get("scope") or {}).get("trades", []) if x["id"] == k["trade"]), None) or {}
    return {"format": FORMAT, "package": k["id"], "project": {"name": _s(i.get("name")), "location": _s(i.get("location"))},
            "trade": {"id": t["id"], "name": t["name"], "sub": sub_name(t["id"])}, "due": k["due"], "note": k["note"], "reply_to": k["reply_to"],
            "lines": [{"id": x["id"], "desc": x["desc"], "unit": x["unit"], "qty": x["qty"] if k["show_qty"] else None, "where": x["where"] if x["where"] != "typed quantity" else ""} for x in k["lines"]],
            "sheets": [{"no": sh[s]["sheet_no"], "title": sh[s]["title"]} for s in k["sheets"] if s in sh],
            "specs": [{"section": x["section"], "title": x["title"], "submittals": x["submittals"]} for x in D["specs"] if x["section"] in k["specs"]],
            "notes": [{"where": n["where"], "text": n["text"]} for n in D["notes"] if n["sid"] in k["sheets"]],
            "addenda": D["addenda"], "inclusions": (sc or t).get("inclusions") or t["inclusions"], "exclusions": t["exclusions"], "watch": t["also_check"]}


def package_form(p, k):
    with open(os.path.join(store.STATIC_DIR, "tradebid_form.html"), encoding="utf-8") as f:
        page = f.read()
    data = json.dumps(package_data(p, k), ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    title = billing.e(f"{trades.trade(k['trade'])['name']} bid: {p['info'].get('name')}")
    return page.replace("__TITLE__", title).replace('"__PACKAGE__"', data)


def package_pdf(p, k):
    """The chosen sheets, then the pages of the chosen specification sections, as one PDF. None when there are none."""
    import pymupdf
    by = {s["id"]: s for s in p.get("sheets") or []}
    sids = list(k["sheets"])
    for x in (p.get("docs") or {}).get("specs", []):
        if x["section"] in k["specs"]:
            sids += x["pages"]
    out, toc, src = pymupdf.open(), [], {}
    for sid in dict.fromkeys(sids):
        s = by.get(sid)
        if not s:
            continue
        fi = int(sid.split("-")[0]) - 1        # a sheet's id is its file's place in the project and the page
        if not 0 <= fi < len(p["files"]):
            continue
        if fi not in src:
            d = pymupdf.open(store.project_path(p["id"], "files", p["files"][fi]["stored"]))
            src[fi] = d if d.is_pdf else pymupdf.open("pdf", d.convert_to_pdf())
        out.insert_pdf(src[fi], from_page=s["page"] - 1, to_page=s["page"] - 1, links=False, annots=False)
        toc.append([1, " ".join(x for x in [s.get("sheet_no"), s.get("title")] if x)[:90] or f"Page {len(toc) + 1}", out.page_count])
    if not out.page_count:
        return None
    out.set_toc(toc)
    out.set_metadata({"title": f"{trades.trade(k['trade'])['name']} drawings and specifications"})
    return out.tobytes(garbage=3, deflate=True)


def package_zip(p, k):
    name = trades.trade(k["trade"])["name"]
    safe = re.sub(r"[^A-Za-z0-9 _-]+", "", name).strip()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"1 Bid form - {safe}.html", package_form(p, k))
        pdf = package_pdf(p, k)
        if pdf:
            z.writestr(f"2 Drawings and specs - {safe}.pdf", pdf)
        z.writestr("Read me first.txt", (
            f"{name} bid for {p['info'].get('name')}\r\n\r\n"
            "1. Extract this zip (right-click it, Extract All).\r\n2. Open the bid form. It opens in your web browser and works without the internet.\r\n"
            "3. Enter your company, check the quantities against the drawings and enter your prices.\r\n"
            "4. Press Save bid file, then email the saved file (it ends in .bidline.json) back"
            + (f" to {k['reply_to']['email']}" if k["reply_to"]["email"] else "") + ".\r\n"))
    return buf.getvalue()


def read_return(p, raw):
    """Read a bid file a subcontractor sent back. It is someone else's file: every value is checked and the price is added
    up again here. Returns (package, return record). The same form sent again replaces its earlier version."""
    try:
        d = json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError("This is not a BidLine bid file. The subcontractor should send the file that the form's Save bid file button makes")
    if not isinstance(d, dict) or d.get("format") != FORMAT:
        raise ValueError("This is not a BidLine bid file. The subcontractor should send the file that the form's Save bid file button makes")
    k = next((x for x in p.get("trade_packages") or [] if x["id"] == d.get("package")), None)
    if not k:
        raise ValueError("This bid answers a package that is not in this project. Open the project it was sent from and add it there")
    who = d.get("bidder") if isinstance(d.get("bidder"), dict) else {}
    bidder = {x: _s(who.get(x), 120) for x in BIDDER}
    if not bidder["name"]:
        raise ValueError("The bid file has no company name")
    sent = {x["id"]: x for x in (d.get("lines") if isinstance(d.get("lines"), list) else []) if isinstance(x, dict) and isinstance(x.get("id"), str)}
    lines = []
    for x in k["lines"]:
        u = sent.get(x["id"]) or {}
        q = _n(u.get("qty"))
        on = u.get("on") is True
        pr = _n(u.get("price")) or 0.0
        lines.append({"code": x["code"], "desc": x["desc"], "unit": x["unit"], "sent_qty": x["qty"], "qty": x["qty"] if q is None else q, "price": pr, "on": on})
    for u in (d.get("extra") if isinstance(d.get("extra"), list) else [])[:200]:
        if isinstance(u, dict) and _s(u.get("desc")):
            lines.append({"code": "EXTRA", "desc": _s(u["desc"]), "unit": _s(u.get("unit"), 12), "sent_qty": None, "qty": _n(u.get("qty")) or 0.0, "price": _n(u.get("price")) or 0.0, "on": True})
    for x in lines:
        x["total"] = round(x["qty"] * x["price"], 2) if x["on"] else 0.0
    lump = _n(d.get("lump")) if d.get("mode") == "lump" else None
    amount = round((lump or 0.0) if d.get("mode") == "lump" else sum(x["total"] for x in lines), 2)
    if not amount:
        raise ValueError("The bid file has no price in it")
    notes = []
    if d.get("mode") != "lump":
        z = sum(1 for x in lines if x["on"] and not x["price"])
        if z:
            notes.append(f"{z} included item{'s have' if z != 1 else ' has'} no price: confirm")
    said = _n(d.get("total"))
    if said is not None and abs(said - amount) > 1:
        notes.append(f"The file states {billing.money(said)}; its lines add up to {billing.money(amount)}")
    miss = [a for a in documents_addenda(p) if a not in (d.get("addenda") if isinstance(d.get("addenda"), list) else [])]
    if miss:
        notes.append("Addenda not acknowledged: " + ", ".join(miss))
    uid = re.sub(r"[^A-Za-z0-9-]", "", str(d.get("uid") or ""))[:40] or bidder["name"].lower()
    r = {"uid": uid, "received": _now(), "bidder": bidder, "mode": "lump" if d.get("mode") == "lump" else "lines", "amount": amount, "lines": lines, "alternates": _alts(d.get("alternates")),
         "exclusions": _s(d.get("exclusions"), 6000), "clarifications": _s(d.get("clarifications"), 6000),
         "schedule": _s(d.get("schedule"), 600), "signed": _s(d.get("signed"), 120), "valid_days": int(_n(d.get("valid_days"), 1, 365) or 30), "notes": notes}
    k["returns"] = [x for x in k["returns"] if x["uid"] != uid] + [r]
    _to_level(p, k["trade"], bidder["name"], amount, lines, billing._lines_text(r["exclusions"]), r["alternates"],
              "; ".join(["Returned trade package."] + notes), f"pkg:{k['id']}:{uid}")
    return k, r


# ------------------------------------------------------------------ what the page shows
def view(p):
    """The bids and packages of the project. Lines and prices of a bid come with its own page."""
    names = trades.names()
    L = {x.get("trade_link") for x in p.get("bids") or []}
    return {"own": p["info"].get("bid_trade") or None, "type": type_of(p),
            "bids": [{"id": b["id"], "trade": b["trade"], "name": names.get(b["trade"], b["trade"]), "bidder": b["bidder"]["name"], "total": b["totals"]["total"], "lines": len(b["lines"]),
                      "updated": b["updated"], "submitted": b["submitted"], "in_level": "bid:" + b["id"] in L} for b in p.get("trade_bids") or [] if not b.get("window")],
            "packages": [{**{x: k[x] for x in ("id", "trade", "created", "due", "returns")}, "name": names.get(k["trade"], k["trade"]), "sheets": len(k["sheets"]), "specs": len(k["specs"]),
                          "lines": len(k["lines"])} for k in p.get("trade_packages") or []]}


def board(p):
    """Every trade with its own bidding window, the ones usual on this type of construction first. Opening one makes it."""
    ty, who, count = type_of(p), trades.line_trades(p), {}
    for tid in who.values():
        count[tid] = count.get(tid, 0) + 1
    mine = {b["trade"]: b for b in p.get("trade_bids") or [] if b.get("window")}
    usual, rows, totals = list(dict.fromkeys(TYPE[ty][3])), [], {k: b["totals"]["total"] for k, b in mine.items()}
    T = trades.trades()
    for t in T:
        b = mine.get(t["id"])
        rows.append({"id": t["id"], "name": t["name"], "family": t["family"], "csi": t["csi"], "usual": t["id"] in usual, "items": len({x["asm"] for x in t["form"]["lines"]}),
                     "sections": sections(t, ty), "found": count.get(t["id"], 0),
                     "bid": {"id": b["id"], "total": b["totals"]["total"], "lines": sum(1 for x in b["lines"] if x["on"]), "unpriced": 0 if b.get("lump") else sum(1 for x in b["lines"] if x["on"] and x["unpriced"]),
                             "starter": b["totals"].get("starter", 0), "final": bool(b["submitted"]), "updated": b["updated"]} if b else None,
                     "public": {k: c[k] for k in ("low", "high", "low_cost", "high_cost", "ours", "flag", "with")} if (c := publiccost.compare(p, ty, t["id"], totals, T)) else None})
    rows.sort(key=lambda r: usual.index(r["id"]) if r["usual"] else len(usual))
    return {"type": ty, "gsf": publiccost.area(p), "gsf_read": read_area(p), "public_jobs": len(publiccost.jobs(ty)), "trades": rows, "total": round(sum(r["bid"]["total"] for r in rows if r["bid"]), 2), "started": sum(1 for r in rows if r["bid"]), "estimate": windowsin.state(p)}


def read_area(p):
    """The floor area the plans or the building model give, as Finish the estimate reads it, for a project without one: {"sf", "from"}, or None."""
    if publiccost.area(p) or p["info"].get("kind") != "building":
        return None
    import finish
    try:
        x = finish.measured(p).get("floor_sf") or {}
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        return None
    return {"sf": round(x["value"]), "from": x["from"]} if (x.get("value") or 0) >= 50 else None


def set_type(p, ty):
    if ty not in TYPE:
        raise ValueError("Choose a type of construction from the list")
    p["info"]["sub_type"] = ty
    return p


def set_area(p, sf):
    p["info"]["gsf"] = _n(sf, 0, 1e8) or 0
    if p.get("takeoff"):
        engine.compute(p)            # the project's own cost per SF follows
    return p


def estimate(p, b):
    """This trade's bid as an estimate to hand over: the rows and terms the client package's workbook and PDF are made from."""
    import clientpack
    A, m = engine.assemblies(), b["markups"]
    rows = [{"csi": (A.get(x["code"]) or {}).get("csi", ""), **clientpack.names(A.get(x["code"]) or {}, x["desc"]), "qty": x["qty"], "unit": x["unit"], "mat": x["mat_unit"], "lab": round(x["lab_unit"] + x["eq_unit"], 2),
             "eq": x["eq_unit"], **({"crew": A[x["code"]].get("crew") or "", **hourfix.shown(A[x["code"]], p["info"])} if x["code"] in A and x["lab"] is None and b["prices"] == "catalog" else {}),
             "sheets": x["where"] if x["src"] == "drawings" else ""} for x in b["lines"] if x["on"]]
    marks = [(label, m[k] / 100, on) for k, label, on in (("tax", "Sales tax on material", "material"), ("cont", "Contingency", "all"), ("overhead", "Overhead", "all"), ("profit", "Profit", "all"), ("bond", "Bond", "all")) if m[k]]
    t = trades.trade(b["trade"])
    return clientpack.from_lines(p, rows, marks, total=b["totals"]["total"], scope=f"{t['name']} work only, per the drawings and specifications.", inclusions=billing._lines_text(b["inclusions"]),
                                 exclusions=billing._lines_text(b["exclusions"]) + [x["desc"] for x in b["lines"] if not x["on"]], clarifications=billing._lines_text(b["clarifications"]),
                                 alternates=[dict(a) for a in b["alternates"]], company={**store.get_company(), **{k: v for k, v in b["bidder"].items() if v}}, title=f"{t['name']} estimate")


def _names_of(t, A, info):
    """How each item of the trade is named and measured in its window: line number, parent text and variation, crew, daily output,
    labor-hours, and the section of the window it sits in."""
    sec = {}
    for ln in t["form"]["lines"]:
        sec.setdefault(ln["asm"], ln["section"])
    return lambda c: {"line": A[c]["line"], "parent": A[c]["parent"], "variation": A[c]["variation"], "crew": A[c]["crew"], **hourfix.shown(A[c], info),
                      "section": sec.get(c, "Other items")}


def heating(p, b):
    """The heating and cooling systems the HVAC window can start with, each with what it would make of this bid."""
    t, bids = trades.trade(b["trade"]), []

    def fill(form):
        x = copy.deepcopy({k: v for k, v in b.items() if k not in ("hour_notice", "price_notice")})
        bids.append(apply_form(p, x, form))
        return len(bids) - 1

    def prices():
        """What each filled-in bid comes to. Every item is priced once, for all of them together."""
        seen = {}
        for x in bids:
            for ln in x["lines"]:
                seen.setdefault((ln["src"], ln["id"] if ln["src"] != "form" else ln["code"]), ln)
        reprice(p, {**bids[0], "lines": list(seen.values())})
        out = []
        for x in bids:
            rows = [(ln["qty"], seen[ln["src"], ln["id"] if ln["src"] != "form" else ln["code"]]) for ln in x["lines"] if ln["on"]]
            out.append(_calc(x, *(sum(q * r[side + "_unit"] for q, r in rows) for side in ("mat", "lab", "eq")))["computed"])
        return out
    return hvacsystem.choices(p, type_of(p), t, b, starts(p, t), fill, prices)


def detail(p, b):
    t = trades.trade(b["trade"])
    A = engine.assemblies()
    of = trades.csi_index()
    start, name = starts(p, t, b), _names_of(t, A, p["info"])
    drivers = [{**d, "default": start.get(d["key"], d["default"])} for d in t["form"]["drivers"]]
    items = list(dict.fromkeys([ln["asm"] for ln in t["form"]["lines"]] + [a["code"] for a in A.values() if (a.get("trade") or of(a["csi"])) == b["trade"]]))
    codes = {x["code"] for x in b["lines"] if x["code"] in A} | set(items)
    return {"bid": b, "trade": {**{x: t[x] for x in ("id", "name", "csi", "quantify", "watch", "also_check", "needs")}, "sub": sub_name(t["id"]), "drivers": drivers, "sections": sections(t, type_of(p))},
            "type": type_of(p), "names": {c: name(c) for c in codes},
            "docs": documents(p, b["trade"]), "checks": checks(p, b), "public": public(p, b), "usual": usualparts.missing(p, type_of(p), t, b), "heating": hvacsystem.offered(p, type_of(p), t, b), "stale": stale(p, b), "own": p["info"].get("bid_trade") == b["trade"],
            "items": [{"code": c, "desc": A[c]["desc"], "unit": A[c]["unit"]} for c in items]}
