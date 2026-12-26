"""Structural quantities: concrete, formwork, reinforcing by bar size and structural steel, worked out member by member.

A member is one row of the structural list: what it is, how many, its sizes in feet, its bars and the sheet it is on. The
sizes are typed, or read from the footing and column schedules and the steel callouts of the structural sheets (read(p));
what was read waits for a person to confirm it before it counts.

p["structural"] = {"members": [...], "settings": {...}}

How the numbers are made:
  concrete   net volume of the member; the waste percentage only raises the quantity to order
  formwork   contact area: the sides of footings, both faces of walls, the sides and soffit of beams, the edge of slabs
  bars       "7-#5" is a count; "#5@12" is a spacing: clear width / spacing, rounded up, plus one. A bar is as long as
             its member less the cover at each end. A bar longer than the stock length gets one lap per joint.
  steel      nominal weight from the shape's name (W12x26 is 26 lb per ft); angles, plates and tubes from their section
             area at 490 lb per cubic foot, square corners, so tubes come out a little heavy
"""
import math
import re
import uuid

import store

BAR_LB = {3: 0.376, 4: 0.668, 5: 1.043, 6: 1.502, 7: 2.044, 8: 2.670, 9: 3.400, 10: 4.303, 11: 5.313, 14: 7.650, 18: 13.600}
BAR_IN = {3: 0.375, 4: 0.5, 5: 0.625, 6: 0.75, 7: 0.875, 8: 1.0, 9: 1.128, 10: 1.27, 11: 1.41, 14: 1.693, 18: 2.257}
STEEL_LB_IN2_FT = 490 / 144          # one square inch of steel, one foot long, in pounds
SETTINGS = {"waste_pct": 5.0, "lap_db": 48.0, "stock_ft": 60.0}
# type: label, the sizes it needs, the bar fields it takes
TYPES = {
    "pad": {"label": "Spread footing", "dims": ["length", "width", "depth"], "bars": {"bottom": "Bottom bars, each way", "top": "Top bars, each way", "short": "Bars along the width", "long": "Bars along the length"}},
    "strip": {"label": "Strip footing", "dims": ["length", "width", "depth"], "bars": {"long": "Lengthwise bars", "cross": "Cross bars"}},
    "gradebeam": {"label": "Grade beam", "dims": ["length", "width", "depth"], "bars": {"top": "Top bars", "bottom": "Bottom bars", "ties": "Stirrups"}},
    "wall": {"label": "Concrete wall", "dims": ["length", "height", "depth"], "bars": {"vert": "Vertical bars", "horiz": "Horizontal bars"}},
    "column": {"label": "Concrete column or pier", "dims": ["width", "depth", "height"], "bars": {"vert": "Vertical bars", "ties": "Ties"}},
    "round": {"label": "Round column or pier", "dims": ["width", "height"], "bars": {"vert": "Vertical bars", "ties": "Ties"}},
    "beam": {"label": "Concrete beam", "dims": ["length", "width", "depth"], "bars": {"top": "Top bars", "bottom": "Bottom bars", "ties": "Stirrups"}},
    "slab": {"label": "Slab on grade", "dims": ["length", "width", "depth"], "bars": {"bottom": "Bars, each way"}},
    "deckslab": {"label": "Elevated slab, formed", "dims": ["length", "width", "depth"], "bars": {"bottom": "Bottom bars, each way", "top": "Top bars, each way"}},
    "steel": {"label": "Structural steel", "dims": ["length"], "bars": {}},
}
COVER_IN = {"pad": 3, "strip": 3, "gradebeam": 3, "wall": 2, "column": 1.5, "round": 1.5, "beam": 1.5, "slab": 2, "deckslab": 0.75}
MAX_MEMBERS = 2000


def num(v, default=0.0):
    try:
        v = float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return default
    return v if math.isfinite(v) and v >= 0 else default


def _frac(t):
    """12, 1/2, 1-1/2 or 1 1/2 as a number."""
    m = re.fullmatch(r"\s*(?:(\d+(?:\.\d+)?)[\s-]+)?(\d+)\s*/\s*(\d+)\s*|\s*(\d*\.?\d+)\s*", str(t))
    if not m:
        return None
    if m.group(4):
        return float(m.group(4))
    return float(m.group(1) or 0) + float(m.group(2)) / float(m.group(3)) if float(m.group(3)) else None


FT_IN = re.compile(r"(\d+(?:\.\d+)?)\s*'\s*(?:-?\s*(\d+(?:\.\d+)?(?:[\s-]+\d+/\d+)?|\d+/\d+)\s*(?:\"|''|”)?)?")
INCH = re.compile(r"(\d+(?:\.\d+)?(?:[\s-]+\d+/\d+)?|\d+/\d+)\s*(?:\"|''|”|in\b)", re.I)


def feet(text):
    """Feet from 8'-0", 1'-6 1/2", 18", 2.5' or a plain number (feet). None when it is not a size."""
    t = str(text if text is not None else "").replace("’", "'").replace("”", '"').replace("“", '"').strip()
    if not t:
        return None
    m = FT_IN.fullmatch(t)
    if m:
        return float(m.group(1)) + (_frac(m.group(2)) or 0) / 12 if m.group(2) else float(m.group(1))
    m = INCH.fullmatch(t)
    if m:
        return (_frac(m.group(1)) or 0) / 12
    return float(t) if re.fullmatch(r"\d+(?:\.\d+)?", t) else None


def bars(text):
    """[{size, n or sp (inches)}] from "7-#5", "(4) #6", "#5@12 E.W.", "#4 @ 1'-0\" O.C."; empty when nothing was understood."""
    out = []
    t = str(text or "").upper().replace("”", '"').replace("’", "'")
    twice = {"layers": 2} if re.search(r"\bT\s*&\s*B\b|\bTOP (?:AND|&) BOT", t) else {}      # the same bars in the top and in the bottom
    rx = re.compile(r"(?:\(?\s*(\d{1,3})\s*\)?\s*-?\s*)?#\s*(\d{1,2})(?!\d)(?:\s*BARS?)?(?:\s*(?:@|AT)\s*(\d+'\s*-?\s*\d*\"?|\d+(?:\.\d+)?\"?))?")
    for m in rx.finditer(t):
        size = int(m.group(2))
        if size not in BAR_LB:
            continue
        if m.group(3):
            raw = m.group(3).strip()
            sp = (feet(raw) or 0) * 12 if "'" in raw else float(raw.strip('" ') or 0)
            if sp > 0:
                out.append({"size": size, "sp": sp, **twice})
        elif m.group(1) and int(m.group(1)) > 0:
            out.append({"size": size, "n": int(m.group(1)), **twice})
    return out


def steel_weight(section):
    """Pounds per foot from the shape's name, or None when the name does not say it."""
    s = str(section or "").upper().replace("×", "X").replace('"', "").strip()
    m = re.fullmatch(r"(?:W|M|S|HP|C|MC|WT|MT|ST)\s*\d+(?:\.\d+)?\s*X\s*(\d+(?:\.\d+)?)", s)
    if m:
        return float(m.group(1))
    parts = re.sub(r"^(HSS|TS|PL|BAR|2L|L)\s*", "", s).split("X")
    vals = [_frac(x) for x in parts]
    if any(v is None or v <= 0 for v in vals):
        return None
    if re.match(r"(HSS|TS)", s) and len(vals) == 3 and 2 * vals[2] < min(vals[:2]):
        a, b, t = vals
        return 2 * t * (a + b - 2 * t) * STEEL_LB_IN2_FT
    if re.match(r"(HSS|TS)", s) and len(vals) == 2 and 2 * vals[1] < vals[0]:
        return math.pi * vals[1] * (vals[0] - vals[1]) * STEEL_LB_IN2_FT
    if re.match(r"2?L", s) and len(vals) == 3 and vals[2] < min(vals[:2]):
        return (2 if s.startswith("2L") else 1) * vals[2] * (vals[0] + vals[1] - vals[2]) * STEEL_LB_IN2_FT
    if re.match(r"(PL|BAR)", s) and len(vals) == 2:
        return vals[0] * vals[1] * STEEL_LB_IN2_FT
    return None


# ---------------------------------------------------------------- one member
def _count(spec, clear_ft):
    return spec["n"] if "n" in spec else (math.ceil(round(clear_ft * 12 / spec["sp"], 6)) + 1 if clear_ft > 0 else 0)


def _run(size, length, st):
    """A straight bar over a run: its length with one lap at every joint beyond the stock length."""
    stock, lap = st["stock_ft"], st["lap_db"] * BAR_IN[size] / 12
    if length <= stock or stock <= lap:
        return length, 0
    joints = math.ceil((length - stock) / (stock - lap))
    return length + joints * lap, joints


def calc(m, st=None):
    """Quantities of one member (all of its count): concrete CY, forms SF, bar rows, steel LB, and what is missing."""
    st = {**SETTINGS, **(st or {})}
    t = TYPES.get(m.get("type"))
    out = {"cy": 0.0, "forms_sf": 0.0, "area_sf": 0.0, "rebar_lb": 0.0, "steel_lb": 0.0, "bars": [], "problems": []}
    if not t:
        out["problems"].append("Pick what kind of member this is.")
        return out
    n = num(m.get("count"))
    d = {k: num(m.get(k)) for k in ("length", "width", "depth", "height")}
    names = {"length": "length", "width": "diameter" if m["type"] == "round" else "width", "depth": "thickness or depth", "height": "height"}
    miss = [names[k] for k in t["dims"] if d[k] <= 0]
    if n <= 0:
        miss.insert(0, "count")
    if miss:
        out["problems"].append("Type the " + ", ".join(miss) + ".")
        return out
    L, W, D, H = d["length"], d["width"], d["depth"], d["height"]
    ty = m["type"]
    if ty == "steel":
        w = num(m.get("plf")) or steel_weight(m.get("section"))
        if not w:
            out["problems"].append("Type the shape (such as W12x26) or its weight per foot.")
            return out
        out["plf"], out["steel_lb"] = round(w, 2), n * L * w
        return out
    c = COVER_IN[ty] / 12
    vol, forms, area = {
        "pad": lambda: (L * W * D, 2 * (L + W) * D, 0), "strip": lambda: (L * W * D, 2 * L * D, 0),
        "gradebeam": lambda: (L * W * D, 2 * L * D, 0), "wall": lambda: (L * H * D, 2 * L * H, 0),
        "column": lambda: (W * D * H, 2 * (W + D) * H, 0), "round": lambda: (math.pi * W * W / 4 * H, math.pi * W * H, 0),
        "beam": lambda: (L * W * D, (2 * D + W) * L, 0), "slab": lambda: (L * W * D, 2 * (L + W) * D, L * W),
        "deckslab": lambda: (L * W * D, L * W + 2 * (L + W) * D, L * W)}[ty]()
    out["cy"], out["forms_sf"], out["area_sf"] = n * vol / 27, n * forms, n * area
    b = m.get("bars") if isinstance(m.get("bars"), dict) else {}
    clr = lambda x: max(x - 2 * c, 0)

    def add(key, spec, across, length, layers=1, shape="Straight"):
        """bars spread over `across`, each `length` long"""
        qty = _count(spec, across) * layers * spec.get("layers", 1)
        ln, joints = _run(spec["size"], length, st) if shape == "Straight" else (length, 0)
        if qty and ln > 0:
            q = qty * n
            out["bars"].append({"where": t["bars"][key], "size": spec["size"], "shape": shape, "qty": round(q), "length": round(ln, 2),
                                "laps": joints * round(q), "lb": q * ln * BAR_LB[spec["size"]]})

    def closed(spec, a, bb, run):
        """closed ties around a x bb, along a run; two hooks of six bar diameters (3 in at least)"""
        around = 2 * (clr(a) + clr(bb)) if bb else math.pi * clr(a)
        add("ties", spec, run, around + 2 * max(6 * BAR_IN[spec["size"]], 3) / 12, shape="Closed tie")

    for key in t["bars"]:
        text = str(b.get(key) or "").strip()
        if not text:
            continue
        specs = bars(text)
        if not specs:
            out["problems"].append(f"Could not read \"{text[:40]}\". Write bars like 7-#5 or #5@12.")
        for sp in specs:
            if ty == "pad" and key in ("short", "long"):
                add(key, sp, *((clr(L), clr(W)) if key == "short" else (clr(W), clr(L))))
            elif ty in ("pad", "slab", "deckslab"):
                add(key, sp, clr(W), clr(L))
                add(key, sp, clr(L), clr(W))
            elif ty == "strip":
                add(key, sp, *((clr(W), clr(L)) if key == "long" else (clr(L), clr(W))))
            elif ty == "wall":
                faces = 2 if num(m.get("faces"), 1) >= 2 else 1
                add(key, sp, *((clr(L), clr(H)) if key == "vert" else (clr(H), clr(L))), layers=faces)
            elif key == "ties":
                if ty == "round":
                    closed(sp, W, 0, clr(H))
                else:
                    closed(sp, W, D, clr(H if ty == "column" else L))
            elif key == "vert":
                if "sp" in sp:
                    out["problems"].append("Type column bars as a count, such as 8-#8.")
                else:
                    add(key, sp, 0, H)
            else:
                add(key, sp, clr(W), clr(L))
    out["rebar_lb"] = sum(x["lb"] for x in out["bars"])
    return out


# ---------------------------------------------------------------- the project's list
def state(p):
    s = p.setdefault("structural", {})
    s.setdefault("members", [])
    s["settings"] = {**SETTINGS, **(s.get("settings") or {})}
    return s


def clean(m):
    """A member as it is stored: known fields only."""
    ty = m.get("type") if m.get("type") in TYPES else "pad"
    dim = lambda k: round(feet(m.get(k)) or 0, 4) if m.get(k) not in (None, "") else 0
    b = m.get("bars") if isinstance(m.get("bars"), dict) else {}
    return {"id": str(m.get("id") or "SM-" + uuid.uuid4().hex[:8])[:24], "type": ty, "mark": str(m.get("mark") or "")[:24],
            "count": num(m.get("count")), "length": dim("length"), "width": dim("width"), "depth": dim("depth"), "height": dim("height"),
            "bars": {k: str(b.get(k) or "")[:60] for k in TYPES[ty]["bars"]}, "faces": 2 if num(m.get("faces"), 1) >= 2 else 1,
            "section": str(m.get("section") or "")[:30].upper(), "plf": num(m.get("plf")), "sheet": str(m.get("sheet") or "")[:24],
            "note": str(m.get("note") or "")[:200], "source": "read" if m.get("source") == "read" else "typed", "ok": bool(m.get("ok", True))}


def save(p, members=None, settings=None):
    s = state(p)
    if members is not None:
        if not isinstance(members, list) or len(members) > MAX_MEMBERS:
            raise ValueError(f"Send a list of up to {MAX_MEMBERS} members.")
        s["members"] = [clean(m) for m in members if isinstance(m, dict)]
    if isinstance(settings, dict):
        for k in SETTINGS:
            if k in settings:
                s["settings"][k] = min(num(settings[k], SETTINGS[k]), 200.0)
    return s


def totals(p):
    """Every confirmed member's quantities and the totals. Members read from the drawings and not yet confirmed are left out."""
    s = state(p)
    st = s["settings"]
    rows, by_type, by_bar, by_shape = [], {}, {}, {}
    T = {"cy": 0.0, "forms_sf": 0.0, "rebar_lb": 0.0, "steel_lb": 0.0, "area_sf": 0.0, "sog_sf": 0.0}
    open_, bad = 0, 0
    for m in s["members"]:
        q = calc(m, st)
        rows.append({**m, "q": q})
        if not m["ok"]:
            open_ += 1
            continue
        bad += bool(q["problems"])
        for k in ("cy", "forms_sf", "rebar_lb", "steel_lb", "area_sf"):
            T[k] += q[k]
        if m["type"] == "slab":
            T["sog_sf"] += q["area_sf"]
        g = by_type.setdefault(m["type"], {"type": m["type"], "label": TYPES[m["type"]]["label"], "count": 0, "cy": 0.0, "forms_sf": 0.0, "rebar_lb": 0.0, "steel_lb": 0.0})
        g["count"] += m["count"] if not q["problems"] or q["cy"] or q["steel_lb"] else 0
        for k in ("cy", "forms_sf", "rebar_lb", "steel_lb"):
            g[k] += q[k]
        for x in q["bars"]:
            r = by_bar.setdefault(x["size"], {"size": x["size"], "pieces": 0, "lf": 0.0, "lb": 0.0})
            r["pieces"] += x["qty"]; r["lf"] += x["qty"] * x["length"]; r["lb"] += x["lb"]
        if q["steel_lb"]:
            r = by_shape.setdefault(m["section"] or "Steel", {"section": m["section"] or "Steel", "plf": q["plf"], "pieces": 0, "lf": 0.0, "lb": 0.0})
            r["pieces"] += m["count"]; r["lf"] += m["count"] * m["length"]; r["lb"] += q["steel_lb"]
    T["order_cy"] = T["cy"] * (1 + st["waste_pct"] / 100)
    T["rebar_tons"], T["steel_tons"] = T["rebar_lb"] / 2000, T["steel_lb"] / 2000
    return {"members": rows, "settings": st, "totals": {k: round(v, 3) for k, v in T.items()}, "by_type": list(by_type.values()),
            "by_bar": [by_bar[k] for k in sorted(by_bar)], "by_shape": sorted(by_shape.values(), key=lambda r: -r["lb"]),
            "unconfirmed": open_, "incomplete": bad}


# which takeoff assembly carries each total: concrete, forms and bars are separate lines, so nothing is priced twice
LINES = (("CONC-PLACE", "cy"), ("FORM-SFCA", "forms_sf"), ("REBAR", "rebar_lb"), ("CONC-FINISH", "area_sf"), ("SLAB-BASE", "sog_sf"), ("STL-STRUCT", "steel_tons"))


def to_takeoff(p):
    """Put the totals in the takeoff as priced lines, in place of the lines an earlier press added."""
    import engine
    A, r = engine.assemblies(), totals(p)
    T, lines = r["totals"], []
    n = sum(1 for m in r["members"] if m["ok"] and (m["q"]["cy"] or m["q"]["steel_lb"]))
    for code, key in LINES:
        if T[key] > 0:
            lines.append({"id": "ST-" + code, "code": code, "desc": A[code]["desc"], "unit": A[code]["unit"], "qty": round(T[key], 2), "raw_qty": round(T[key], 2),
                          "method": "manual", "basis": f"Structural quantities: {n} members", "confidence": "high", "corr_factor": 1.0, "corr_n": 0,
                          "alt": [], "mat_unit": 0.0, "lab_unit": 0.0, "structural": True})
    p["takeoff"] = [x for x in p.get("takeoff") or [] if not x.get("structural")] + lines
    engine.compute(p)
    return lines


def overlaps(p):
    """Takeoff lines from elsewhere that price the same concrete or steel as the structural list."""
    mine = {x["code"] for x in p.get("takeoff") or [] if x.get("structural")}
    if not mine:
        return []
    conc = {"CONC-FTG", "CONC-WALL", "CONC-SOG", "CONC-COL", "CONC-GRBEAM", "CONC-PIER"} if "CONC-PLACE" in mine else set()
    return sorted({x["code"] for x in p["takeoff"] if not x.get("structural") and float(x.get("qty") or 0) > 0 and (x["code"] in conc or x["code"] in mine)})


# ---------------------------------------------------------------- reading schedules and callouts
SCHEDULE = [("pad", re.compile(r"(footing|\bftg)[^\n]{0,30}schedule", re.I)), ("column", re.compile(r"(concrete\s+)?(column|pier|pedestal)[^\n]{0,30}schedule", re.I)),
            ("gradebeam", re.compile(r"grade\s*beam[^\n]{0,30}schedule", re.I)), ("beam", re.compile(r"(concrete\s+)?beam[^\n]{0,30}schedule", re.I))]
STEEL_RX = re.compile(r"^\(?((?:W|HP|MC|C)\d{1,2}(?:\.\d+)?[Xx×]\d{1,3}(?:\.\d+)?)\)?$")
DIM_TOKEN = r"(?:\d+(?:\.\d+)?\s*'\s*(?:-?\s*\d+(?:\s*-?\s*\d+/\d+)?\s*\")?|\d+(?:\s*-?\s*\d+/\d+)?\s*\")"
_COL = {"mark": r"^(mark|type|no\.?|tag|footing|ftg\.?|column|col\.?|pier|symbol)\b", "short": r"short\s+(bars?|way|dir)|^w\s*\(short|^short$", "long": r"long\s+(bars?|way|dir)|^l\s*\(long|^long$",
        "size": r"^size|^dimensions?$|^footing size", "width": r"width|^w$", "length": r"length|^l$", "depth": r"depth|thick|^t$|^d$",
        "member": r"^member|^section|^shape|^column size|^size", "ties": r"\bties?\b|stirrup", "top": r"\btop\b(?!.*\bel)", "bars": r"^(?!.*\bel(ev)?\b).*(reinf|bars?\b|bottom|vert|steel)"}
_ORDER = ("mark", "short", "long", "size", "width", "length", "depth", "ties", "top", "bars")


def parse_table(rows, title=""):
    """Members from one schedule's rows of cells, or [] when the table is not a footing, column or beam schedule."""
    rows = [[re.sub(r"\s+", " ", str(c or "")).strip() for c in r] for r in rows]
    head_text = title + "\n" + "\n".join(" ".join(r) for r in rows[:2])
    ty = next((k for k, rx in SCHEDULE if rx.search(head_text)), None)
    if not ty:
        return []
    hi = next((i for i, r in enumerate(rows[:6]) if sum(bool(c) for c in r) >= 2 and any(re.match(_COL["mark"], c, re.I) for c in r)), None)
    if hi is None and ty in ("pad", "column"):
        return _shafts(rows)
    if hi is None:
        return []
    mi = next(i for i, c in enumerate(rows[hi]) if re.match(_COL["mark"], c, re.I))
    first = next((i for i in range(hi + 1, len(rows)) if mi < len(rows[i]) and rows[i][mi]), len(rows))
    # a heading can take two rows, with a group name (DIMENSIONS, REINFORCING) over WIDTH, LENGTH ...: the lowest text wins
    head = [next((rows[k][i] for k in range(first - 1, -1, -1) if i < len(rows[k]) and rows[k][i] and (k >= hi or hi - k == 1)), "") for i in range(len(rows[hi]))]
    head[mi], col = rows[hi][mi], {"mark": mi}
    head = [c.strip("\"'“” ") for c in head]
    if re.search(r"\bpier\b", " ".join(head), re.I) and ty == "pad":      # D can then be the pier on the footing, not the footing
        head = ["" if re.fullmatch(r"d", c, re.I) else c for c in head]
    for k in _ORDER[1:]:
        i = next((i for i, c in enumerate(head) if i not in col.values() and re.search(_COL[k], c, re.I)), None)
        if i is not None:
            col[k] = i
    member = next((i for i, c in enumerate(head) if i != mi and re.search(_COL["member"], c, re.I)), None)
    running = ty == "pad" and bool(re.search(r"(continuous|\bcont\b\.?|strip|wall)\s+(footing|ftg)", head_text, re.I))
    out = []
    for r in rows[first:]:
        cell = lambda k: r[col[k]] if k in col and col[k] < len(r) else ""
        mark = cell("mark")
        if not mark or len(mark) > 12 or not re.search(r"\d|[A-Z]", mark):
            continue
        m = {"type": ty, "mark": mark, "source": "read", "ok": False, "count": 0, "bars": {}}
        shape = re.sub(r"\s+", "", r[member]).upper().replace("×", "X") if member is not None and member < len(r) else ""
        if ty in ("column", "beam") and re.match(r"(W|HSS|TS|HP|C|MC|S)\d", shape) and steel_weight(shape):
            out.append({**m, "type": "steel", "section": shape})
            continue
        strip = running or (ty == "pad" and bool(re.match(r"cont", cell("length"), re.I)))      # its length is on the plan, not in the table
        if strip:
            m["type"] = "strip"
        size = [feet(re.sub(r"\s+", "", x) if "/" not in x else x) for x in re.findall(DIM_TOKEN, cell("size"))]
        size = [x for x in size if x]
        if ty == "column":
            keys = ["width", "depth"]
        else:
            keys = ["length", "width", "depth"] if ty == "pad" and not strip else ["width", "depth"]
        for k, v in zip(keys, size):
            m[k] = v
        for k in ("width", "length", "depth"):
            v = feet(cell(k))
            if v and k in col:
                m[k] = v
        pair = [feet(x) for x in re.findall(DIM_TOKEN, cell("width"))]
        if ty == "pad" and not size and len(pair) == 2 and all(pair):      # both plan sizes in one column
            m["width"], m["length"] = pair
        if ty == "column" and m.get("length") and not m.get("depth"):      # a pier is given as width by length; its height is not in the table
            m["depth"] = m.pop("length")
        if ty == "pad" and not strip and len(size) == 0 and m.get("width") and not m.get("length"):
            m["length"] = m["width"]
        for k in ("short", "long", "top", "ties"):
            to = "cross" if strip and k == "short" else k
            if bars(cell(k)) and to in TYPES[m["type"]]["bars"]:
                m["bars"][to] = cell(k)
        if bars(cell("bars")):
            m["bars"]["vert" if ty == "column" else "long" if strip else "bottom"] = cell("bars")
        if any(m.get(k) for k in ("width", "length", "depth")):
            out.append(m)
    return out


def _shafts(rows):
    """Drilled shafts listed by diameter, with no marks: SHAFT DIA., VERT. BARS, TIES."""
    hi = next((i for i, r in enumerate(rows[:6]) if any(re.search(r"\bdia(m|\b)", c, re.I) for c in r) and any(re.search(r"bar|vert|reinf", c, re.I) for c in r)), None)
    if hi is None:
        return []
    at = lambda rx: next((i for i, c in enumerate(rows[hi]) if re.search(rx, c, re.I)), None)
    d, v, t = at(r"\bdia(m|\b)"), at(r"vert|bar|reinf"), at(r"\bties?\b|spiral")
    out = []
    for r in rows[hi + 1:]:
        w = feet(r[d])
        if w and bars(r[v]):
            out.append({"type": "round", "mark": f"{r[d]} shaft"[:12], "source": "read", "ok": False, "count": 0, "width": w,
                        "bars": {"vert": r[v], **({"ties": r[t]} if t is not None and bars(r[t]) else {})}})
    return out


def schedule_titles(words):
    """[(text, box)] of the headings that name a footing, pier, column or beam schedule. A note that only mentions one is not a heading."""
    out = []
    for w in words:
        if not re.fullmatch(r"SCHEDULES?:?", w[4], re.I):
            continue
        h, line = w[3] - w[1], [w]
        for o in sorted((o for o in words if abs(o[1] - w[1]) < h * .4 and o[2] <= w[0] + 1), key=lambda o: -o[2]):
            if line[0][0] - o[2] > h * 1.2:
                break
            line.insert(0, o)
        text = " ".join(o[4] for o in line)
        if any(rx.search(text) for _, rx in SCHEDULE) and len(line) <= 7 and not re.search(r"\b(see|refer|per|in|to|and\s+see)\b", text, re.I):
            out.append((text, (line[0][0], min(o[1] for o in line), w[2], max(o[3] for o in line))))
    return out


def ruled_lines(page):
    """The page's level and upright line pieces as (y, x0, x1) and (x, y0, y1)."""
    hs, vs = [], []

    def seg(a, b):
        if abs(a[1] - b[1]) < .6 and abs(a[0] - b[0]) > 8:
            hs.append(((a[1] + b[1]) / 2, min(a[0], b[0]), max(a[0], b[0])))
        elif abs(a[0] - b[0]) < .6 and abs(a[1] - b[1]) > 4:
            vs.append(((a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1])))
    for d in page.get_drawings():
        for it in d["items"]:
            if it[0] == "l":
                seg(it[1], it[2])
            elif it[0] == "re":
                q = it[1]
                for a, b in ((q.tl, q.tr), (q.bl, q.br), (q.tl, q.bl), (q.tr, q.br)):
                    seg(a, b)
    return hs, vs


def ruled_tables(title, words, hs, vs):
    """The ruled tables this heading could belong to, nearest line first: (box, rows of cells) each."""
    x0, y0, x1, y1 = title
    top = [h for h in hs if h[1] <= x0 + 25 and h[2] >= x1 - 60 and y0 - 45 <= h[0] <= y1 + 45 and h[2] - h[1] > 60]
    # grow a table from a line at the heading: whatever touches a line that is already in it
    near = [h for h in hs if h[0] > y0 - 60 and h[0] < y1 + 1500 and h[2] > x0 - 700 and h[1] < x1 + 1400]
    up = [v for v in vs if v[2] > y0 - 60 and v[1] < y1 + 1500 and x0 - 700 < v[0] < x1 + 1400]
    seen = set()
    for start in sorted(top, key=lambda h: min(abs(h[0] - y0), abs(h[0] - y1)))[:12]:
        if start in seen:
            continue
        H = _touching(start, near, up)
        if H is None:
            continue
        seen |= H[0]
        t = _cells(H[0], H[1], title, words)
        if t:
            yield t


def _touching(start, near, up, tol=2.5, limit=6000):
    """The level and upright lines that hang together with this one, or None when that is half the drawing."""
    H, V, queue = {start}, set(), [("h", start)]
    while queue:
        k, a = queue.pop()
        if k == "h":
            for v in up:
                if v not in V and a[1] - tol <= v[0] <= a[2] + tol and v[1] - tol <= a[0] <= v[2] + tol:
                    V.add(v)
                    queue.append(("v", v))
        else:
            for h in near:
                if h not in H and h[1] - tol <= a[0] <= h[2] + tol and a[1] - tol <= h[0] <= a[2] + tol:
                    H.add(h)
                    queue.append(("h", h))
        if len(H) + len(V) > limit:
            return None
    return H, V


def _cells(H, V, title, words):
    """The words of a ruled table, row by row and column by column."""
    x0, y0, x1, y1 = title
    def levels(vals):
        out = []
        for v in sorted(vals):
            if not out or v - out[-1] > 4:
                out.append(v)
        return out
    ys, xs = levels([h[0] for h in H]), levels([v[0] for v in V])
    if len(ys) < 3 or len(xs) < 2:
        return None
    tall = ys[-1] - ys[0]      # a column line runs down a good part of the table; a tick, a letter or a detail's line does not
    xs = [x for x in xs if sum(v[2] - v[1] for v in V if abs(v[0] - x) <= 4) >= .3 * tall]
    if len(ys) < 3 or len(xs) < 3 or len(ys) > 150 or len(xs) > 60:
        return None
    rows = [[[] for _ in xs[:-1]] for _ in ys[:-1]]
    for w in words:
        if x0 - 1 <= w[0] and w[2] <= x1 + 1 and y0 - 1 <= w[1] and w[3] <= y1 + 1:
            continue                              # the heading itself, which runs over several columns
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        if xs[0] < cx < xs[-1] and ys[0] < cy < ys[-1]:
            i, j = max(k for k, y in enumerate(ys) if y < cy), max(k for k, x in enumerate(xs) if x < cx)
            rows[i][j].append(w)
    txt = lambda ws: " ".join(w[4] for w in sorted(ws, key=lambda w: (round(w[1] / 4), w[0])))
    cells = [[txt(c) for c in r] for r in rows]
    keep = [j for j in range(len(xs) - 1) if xs[j + 1] - xs[j] > 7 or any(r[j] for r in cells)]      # a heavy line is drawn as two
    return (xs[0], ys[0], xs[-1], ys[-1]), [[r[j] for j in keep] for r in cells if any(r)]


def sheet_schedules(page, words):
    """[(box, members)] of one sheet. Only a sheet with a schedule heading is searched for tables."""
    import geometry
    heads = schedule_titles(words)
    if not heads:
        return []
    out, (hs, vs) = [], ruled_lines(page)
    for text, box in heads:
        for bb, rows in ruled_tables(box, words, hs, vs):
            got = parse_table(rows, text)
            if got:
                if not any(abs(bb[0] - b[0]) < 3 and abs(bb[1] - b[1]) < 3 for b, _ in out):
                    out.append((bb, got))
                break
    if not out:
        import pymupdf
        for bb, rows in geometry._find_tables(page):
            above = page.get_textbox(pymupdf.Rect(bb.x0, max(0, bb.y0 - 40), bb.x1, bb.y0)) or ""
            got = parse_table(rows, above)
            if got:
                out.append((tuple(bb), got))
    return out


PART_RX = re.compile(r"\b(ZONE|AREA|PART|SECTOR|UNIT|SEGMENT|QUADRANT)\s+['\"‘’“”]?([A-Z]|\d{1,2})\b['\"‘’“”]?", re.I)


def plan_part(words):
    """("FOUNDATION PLAN", "A") for a sheet headed FOUNDATION PLAN - ZONE 'A'; ("", "") when the sheet is a whole plan."""
    lines = {}
    for w in words:
        lines.setdefault((w[5], w[6]), []).append(w)
    best = None
    for ws in lines.values():
        t = " ".join(w[4] for w in sorted(ws, key=lambda w: w[7]))
        m = PART_RX.search(t) if len(t) < 80 else None
        if m and re.search(r"\bPLAN\b", t[:m.start()], re.I):
            h = max(w[3] - w[1] for w in ws)
            if best is None or h > best[0]:
                best = (h, re.sub(r"[^A-Z0-9]+", " ", t[:m.start()].upper()).strip(), m.group(2).upper())
    return best[1:] if best else ("", "")


def is_structural(s):
    return s.get("kind") == "drawing" and not s.get("superseded_by") and bool(
        re.match(r"S\d|S-|S\.", str(s.get("sheet_no") or ""), re.I) or re.search(r"struct", str(s.get("discipline") or ""), re.I)
        or re.search(r"foundation|footing|framing plan", str(s.get("title") or ""), re.I))


def read(p):
    """Read the structural sheets: footing, column and beam schedules, how often each mark is tagged on the plans, and the
    steel shapes named on the framing plans. Adds members to confirm; returns (added, sheets read)."""
    import pymupdf
    import geometry
    sheets = [s for s in p.get("sheets") or [] if is_structural(s)]
    paths = {f["name"]: store.project_path(p["id"], "files", f["stored"]) for f in p.get("files") or []}
    found, words_by, steel, boxes = [], {}, {}, {}
    docs = {}
    try:
        for s in sheets:
            path = paths.get(s["file"])
            if not path:
                continue
            doc = docs.get(path) or docs.setdefault(path, pymupdf.open(path))
            if not doc.is_pdf or s["page"] > doc.page_count:
                continue
            page = geometry.upright(doc[s["page"] - 1])
            lab = s.get("sheet_no") or s["id"]
            words = page.get_text("words")
            words_by[s["id"]] = words
            boxes[s["id"]] = []
            for bb, got in sheet_schedules(page, words):
                boxes[s["id"]].append(bb)
                found += [{**m, "sheet": lab} for m in got]
            for w in words:
                m = STEEL_RX.match(w[4].strip(".,;:"))
                if m and not any(b[0] <= w[0] <= b[2] and b[1] <= w[1] <= b[3] for b in boxes[s["id"]]):
                    k = (m.group(1).upper().replace("×", "X"), lab)
                    steel[k] = steel.get(k, 0) + 1
    finally:
        for d in docs.values():
            d.close()
    marks = {m["mark"] for m in found}
    plans = {}      # one floor can be drawn as several sheets, zone by zone: those add up. Different plans of the same thing do not
    for sid, words in words_by.items():
        base, part = plan_part(words)
        got = geometry.count_marks(words, marks, boxes[sid])
        g = plans.setdefault(base if part else sid, {})
        if got and not (part and part in g):
            g[part] = got
    tags, parts = {}, {}
    for g in plans.values():
        for k in marks:
            v, n = sum(x.get(k, 0) for x in g.values()), sum(1 for x in g.values() if x.get(k))
            if v > tags.get(k, 0):
                tags[k], parts[k] = v, n
    st = state(p)
    have = {(m["type"], m["mark"].upper(), m["section"], m["sheet"]) for m in st["members"]}
    add = []
    for m in found:
        if m["type"] == "strip":
            m["count"], m["note"] = 1, f"Tagged {tags.get(m['mark'], 0)} times on the plans: type its total length"
            add.append(m)
            continue
        m["count"] = tags.get(m["mark"], 0)
        n = parts.get(m["mark"], 1)
        m["note"] = (f"{m['count']} tags on the plans" + (f", over {n} part plans: check the match lines for ones shown twice" if n > 1 else "")) if m["count"] else "No tags found on the plans: type the count"
        add.append(m)
    for (sec, lab), k in sorted(steel.items()):
        add.append({"type": "steel", "mark": "", "section": sec, "count": k, "length": 0, "sheet": lab, "source": "read", "ok": False,
                    "note": f"Named {k} times on {lab}: type the length of each"})
    new = [clean(m) for m in add if (m["type"], str(m.get("mark") or "").upper(), m.get("section", ""), m.get("sheet", "")) not in have]
    st["members"] += new
    return new, len(words_by)
