"""Visual takeoff: lengths, areas and counts measured on a sheet image, converted to the assembly's unit.

Points are stored in PDF points of the original page, so a measurement stays on the drawing at any zoom and is traceable to
the sheet, page and file it was taken from.
"""
import math
import re
import time
import uuid

BASE_UNIT = {"length": "LF", "area": "SF", "count": "EA"}

# (measured unit, assembly unit) -> (label for the value the estimator types, function value -> multiplier, example)
CONVERT = {
    ("SF", "CY"): ("Depth or thickness", lambda v: v / 27.0, "6\" or 1.5'"),
    ("LF", "CY"): ("Cross-section, width x depth (ft)", lambda v: v / 27.0, "2 x 1.5"),
    ("LF", "SF"): ("Height (ft)", lambda v: v, "12"),
    ("SF", "SY"): ("", lambda v: 1 / 9.0, ""),
    ("LF", "TON"): ("Weight (lb per ft)", lambda v: v / 2000.0, "53"),
    ("SF", "TON"): ("Weight (lb per SF)", lambda v: v / 2000.0, "2.5"),
    ("LF", "LB"): ("Weight (lb per ft)", lambda v: v, "3.4"),
    ("SF", "LB"): ("Weight (lb per SF)", lambda v: v, "1.1"),
    ("EA", "CY"): ("Volume of each (CY)", lambda v: v, "0.8"),
    ("EA", "LF"): ("Length of each (ft)", lambda v: v, "12"),
    ("EA", "SF"): ("Area of each (SF)", lambda v: v, "16"),
    ("EA", "LB"): ("Weight of each (lb)", lambda v: v, "40"),
}

def conversion(base, unit):
    if base == unit:
        return {"needs": False, "label": "", "example": ""}
    c = CONVERT.get((base, unit))
    if c:
        return {"needs": bool(c[0]), "label": c[0], "example": c[2]}
    return {"needs": True, "label": f"{unit} per {base}", "example": "1"}

def parse_value(text):
    """Feet from 6", 6 in, 1'-6", 1.5', 1.5; a product for '2 x 1.5'; plain numbers otherwise."""
    t = str(text or "").strip().lower().replace("×", "x")
    if not t:
        return None
    if "x" in t:
        parts = [parse_value(x) for x in t.split("x")]
        if all(p is not None for p in parts):
            out = 1.0
            for p in parts:
                out *= p
            return out
        return None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*'\s*-?\s*(\d+(?:\.\d+)?)\s*(?:\"|in)?", t)
    if m:
        return float(m.group(1)) + float(m.group(2)) / 12
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:\"|in|inch|inches)", t)
    if m:
        return float(m.group(1)) / 12
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:'|ft|feet)?", t)
    if m:
        return float(m.group(1))
    return None

def base_qty(kind, pts, ppf):
    if kind == "count":
        return float(len(pts))
    if not ppf or len(pts) < 2:
        return None
    if kind == "length":
        return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)) / ppf
    if kind == "area":
        if len(pts) < 3:
            return None
        a = 0.0
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            a += x1 * y2 - x2 * y1
        return abs(a) / 2 / (ppf * ppf)
    return None

def evaluate(m, sheet, asm):
    """Fill base, unit, multiplier and quantity of a measurement; 'problem' says why it cannot be priced yet."""
    base_u = BASE_UNIT[m["kind"]]
    # a measurement that came with its own scale (one sent by the Takeoff Workbench) keeps it, whatever the sheet's scale is here
    b = base_qty(m["kind"], m["points"], m.get("ppf") or (sheet or {}).get("ppf"))
    m["base"] = round(b, 2) if b is not None else None
    m["base_unit"] = base_u
    m["problem"] = ""
    if b is None:
        m["problem"] = "Set the sheet's scale first (pick a scale, or calibrate on a known dimension)."
    unit = (asm or {}).get("unit") or base_u
    m["unit"] = unit
    conv = conversion(base_u, unit)
    mult = 1.0
    if base_u != unit:
        c = CONVERT.get((base_u, unit))
        if c and not c[0]:
            mult = c[1](0)
        else:
            v = parse_value(m.get("conv"))
            if v is None:
                m["problem"] = m["problem"] or f"Enter the {conv['label'].lower()} to turn {base_u} into {unit}."
                mult = None
            else:
                mult = c[1](v) if c else v
    m["mult"] = mult
    # what the item it came from adds to the measured quantity: a rise and drop on each run, and the same work repeated
    adj = m.get("adj") if isinstance(m.get("adj"), dict) else {}
    times, extra, order_k = _pos(adj.get("times"), 1.0), _pos(adj.get("extra"), 0.0), _pos(adj.get("order_k"), 0.0)
    full = (b + extra) * times if b is not None else None
    m["qty"] = round(full * mult, 3) if (full is not None and mult is not None) else 0.0
    # the quantity to buy, where the item worked one out (waste, or cuts off a roll); None means the assembly's own waste applies
    m["order_qty"] = round(m["qty"] * order_k, 3) if order_k else None
    m["note"] = carried_note(m, base_u, unit)
    m["conv_label"] = conv["label"]
    return m

def _pos(v, default):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return v if (math.isfinite(v) and v > 0) else default

def carried_note(m, base_u, unit):
    """In words, what a measurement carries besides its points."""
    adj = m.get("adj") if isinstance(m.get("adj"), dict) else {}
    bits = []
    extra, times = _pos(adj.get("extra"), 0.0), _pos(adj.get("times"), 1.0)
    if extra:
        bits.append(f"+ {extra:,.1f} {base_u} rise and drop")
    if times != 1:
        bits.append(f"x {times:g} (multiplier)")
    if m.get("order_qty") is not None:
        bits.append(f"buy {m['order_qty']:,.2f} {unit} ({str(adj.get('why') or 'order quantity')[:60]})")
    if m.get("rate"):
        bits.append(("priced at the rates typed on the Takeoff tab" if m.get("rate_by") == "you" else "priced at its item's own rates")
                    + f" (${m['rate'][0]:,.2f} material, ${m['rate'][1]:,.2f} labor per {unit})")
    if m.get("ppf") and m["kind"] != "count":
        bits.append("measured at the Workbench's scale" + (f", {m['scale_text']}" if m.get("scale_text") else ""))
    return "; ".join(bits)

def new(sid, kind, points, code, conv="", label="", color=""):
    return {"id": "MS-" + uuid.uuid4().hex[:6], "sid": sid, "kind": kind, "points": [[round(float(x), 2), round(float(y), 2)] for x, y in points],
            "code": code, "conv": conv, "label": label[:80], "color": color, "created": time.strftime("%Y-%m-%d %H:%M")}

def calibrate(points, feet):
    """Points per foot from two clicked points and the real distance between them."""
    if len(points) != 2 or not feet or feet <= 0:
        return None
    d = math.dist(points[0], points[1])
    return d / feet if d > 0 else None
