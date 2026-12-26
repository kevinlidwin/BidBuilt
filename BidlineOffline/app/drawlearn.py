"""How BidLine's drawing generator learns. It measures how a finished set is laid out (sheet size, title strip, lettering,
line weights, scales, sheet order, which subjects the notes cover, room sizes) and keeps those numbers. It never keeps a
drawing, a detail or a sentence from a set, and nothing here is a trained picture model: a lesson is a number or a choice
that can be read, traced to where it came from, and taken out again.

Three things teach it:
  the starting habits     app/data/drawing_habits.json, measured from the plan sets named in it
  the user's own sets     measured on this computer when they are added in the Drawings window
  the user's corrections  a changed room size, a note switched off, a sheet dropped, a plan kept or passed over
Everything the user teaches is in one file, drawing_habits.json in BidLine's own data folder."""
import collections
import datetime as dt
import json
import math
import os
import re
import statistics as st
import threading
import uuid

import docintel
import geometry
import store

PATH = os.path.join(store.USER_DIR, "drawing_habits.json")
_LOCK = threading.RLock()
OWN_WEIGHT = 2      # one of the user's own sets counts as much as this many starting sets
MAX_PAGES = 60      # sheets measured in one set; more add time and change little

# what a sheet is, from its title. The first that fits wins.
SHEET_KINDS = [("cover", r"COVER|TITLE SHEET|INDEX|GENERAL NOTES|ABBREVIATION|SYMBOL"), ("code", r"CODE|LIFE SAFETY|EGRESS|SAFETY PLAN|ACCESSIB"), ("demo", r"DEMO"), ("site", r"\bSITE\b"),
               ("foundation", r"FOUNDATION"), ("framing", r"FRAMING"), ("roof", r"ROOF"), ("ceiling", r"CEILING|\bRCP\b"), ("finish", r"FINISH"), ("elevation", r"ELEVATION"), ("section", r"SECTION"),
               ("schedule", r"SCHEDULE|DOOR TYPES|WINDOW TYPES"), ("detail", r"DETAIL"), ("lighting", r"LIGHTING"), ("power", r"POWER|ELECTRICAL"), ("plumbing", r"PLUMBING"), ("mechanical", r"MECHANICAL|HVAC|DUCT"),
               ("fire", r"FIRE|SPRINKLER"), ("plan", r"PLAN")]
VIEW_KINDS = [("ceiling", r"CEILING|\bRCP\b"), ("roof", r"ROOF"), ("site", r"\bSITE\b"), ("foundation", r"FOUNDATION"), ("enlarged", r"ENLARGED"), ("elevation", r"ELEVATION"), ("detail", r"DETAIL|JAMB|HEAD\b|SILL"), ("section", r"SECTION"), ("plan", r"PLAN")]
# subjects a note can cover. Only the subject is counted; BidLine writes its own notes.
NOTE_SUBJECTS = {
    "do_not_scale": r"DO NOT SCALE|NOT BE SCALED|SCAL(?:E|ING) (?:THE )?DRAWINGS", "field_verify": r"VERIFY .{0,60}(?:FIELD|SITE|DIMENSION|CONDITION)|FIELD VERIFY|V\.?I\.?F", "codes": r"BUILDING CODE|APPLICABLE CODES?|LOCAL CODES?|AUTHORIT(?:Y|IES) HAVING",
    "permits": r"PERMITS?\b", "discrepancy": r"DISCREPANC|CONFLICT", "dim_basis": r"DIMENSIONS? (?:ARE|IS|SHOWN).{0,50}(?:FACE|FINISH|STUD|CENTER)|FACE OF (?:STUD|FINISH)", "blocking": r"BLOCKING", "patch": r"\bPATCH", "protect": r"PROTECT",
    "clean": r"DEBRIS|CLEAN(?: |-)?UP|BROOM", "manufacturer": r"MANUFACTURER'?S?'? (?:WRITTEN )?(?:INSTRUCTION|RECOMMEND|REQUIRE)", "coordinate": r"COORDINATE", "firestop": r"FIRE ?-?(?:STOP|SAF|CAULK)|PENETRATION", "smoke_alarm": r"SMOKE (?:ALARM|DETECTOR)|CARBON MONOXIDE",
    "safety_glass": r"TEMPERED|SAFETY GLA", "moisture_gyp": r"MOISTURE[- ]RESIST|GREEN ?BOARD|CEMENT BOARD|TILE BACKER", "insulation": r"INSULATION", "gfci": r"GFCI|G\.F\.C\.I|GFI\b", "egress_window": r"EGRESS WINDOW|EMERGENCY ESCAPE", "submittals": r"SHOP DRAWING|SUBMITTAL",
    "hazard": r"ASBESTOS|LEAD[- ]BASED|HAZARDOUS", "accessible": r"\bADA\b|ACCESSIB|A117", "exit_signs": r"EXIT SIGN|EMERGENCY LIGHT", "door_clear": r"(?:CLEAR|MANEUVER).{0,30}DOOR|DOOR.{0,40}(?:4\"|HINGE)", "warranty": r"WARRANT|GUARANTEE", "schedule": r"PHAS(?:E|ING)|WORKING HOURS|OCCUPIED"}
_SUBJ = {k: re.compile(v, re.S) for k, v in NOTE_SUBJECTS.items()}
_FTIN = re.compile(r"\d+\s?'\s?-?\s?\d+(?:\s?\d/\d+)?\s?\"")


def kind_of(title, table=SHEET_KINDS):
    t = (title or "").upper()
    return next((k for k, rx in table if re.search(rx, t)), "")


# ---------------------------------------------------------------- measuring a set
def _strip(drawings, W, H):
    """Width in inches of a title strip down the right side, 0 when the sheet has none there: the long upright rule that
    stands furthest right without being the border."""
    xs = []
    for d in drawings:
        for it in d["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                if abs(a.x - b.x) < 1 and abs(a.y - b.y) > .8 * H:
                    xs.append(a.x)
            elif it[0] == "re" and it[1].height > .8 * H:
                xs += [it[1].x0, it[1].x1]
    edge = max((x for x in xs if x > .95 * W), default=W)
    inner = [x for x in xs if .8 * W < x < edge - .03 * W]
    return round((edge - min(inner)) / 72, 2) if inner else 0


ROOMS = [("bed1", r"^(?:PRIMARY|MASTER|OWNER).{0,4}BED|BEDROOM #?1$"), ("bed", r"^BED ?R"), ("bath", r"^BATH"), ("kitchen", r"^KITCHEN|^KIT\.?\b"), ("living", r"^LIVING|^GREAT ROOM|^FAMILY"), ("laundry", r"^LAUNDRY|^UTILITY"), ("den", r"^DEN\b|^STUDY|^OFFICE")]
FAIR = {"living": (110, 700), "kitchen": (55, 500), "bed1": (90, 500), "bed": (65, 320), "bath": (28, 160), "laundry": (15, 160), "den": (60, 320)}     # a room outside these was read wrong


def _rooms(page, dr, text):
    """Named rooms and their floor areas on a dwelling's plan, read by roomsense."""
    import roomsense
    ppf, _ = geometry.detect_scale(text)
    if not ppf or not roomsense.DWELLING.search(text):
        return []
    try:
        found = roomsense.read_sheet(dr, page.rect, ppf, (), page.get_text("words"), text)
    except (ValueError, IndexError, KeyError, ZeroDivisionError, TypeError):
        return []
    out = []
    for r in found["rooms"]:
        k = next((k for k, rx in ROOMS if re.search(rx, (r.get("name") or "").upper().strip())), None)
        if k and FAIR[k][0] <= r["sf"] <= FAIR[k][1]:
            out.append([k, round(r["sf"], 1)])
    return out


def measure_page(page, rooms=False):
    """The measurable facts of one drawing sheet, or None for a page that is not one."""
    page = geometry.upright(page)
    W, H = page.rect.width, page.rect.height
    if min(W, H) < 700:
        return None
    spans = docintel._spans(page)
    if len(spans) < 15:
        return None
    text = "\n".join(t for _, _, t in spans).upper()
    no = docintel.sheet_no_from(spans)
    title = docintel.title_block(spans, W, H, no)
    size = collections.Counter()
    for s, bb, t in spans:
        if len(t) > 12 and bb[0] < .88 * W:
            size[round(s, 1)] += len(t)
    note = size.most_common(1)[0][0] if size else None
    heads = [round(s, 1) for s, bb, t in spans if note and 1.25 * note < s < 3.2 * note and len(t) > 5 and bb[0] < .88 * W]
    num = next((s for s, bb, t in sorted(spans, key=lambda x: -x[0]) if t.upper() == no), None)
    # scales, each with the view title it sits under
    views = []
    for s, bb, t in spans:
        f = geometry.scale_notes(t.upper())
        if len(f) != 1:
            continue
        (_, label), = f
        near = [(abs((b[1] + b[3]) / 2 - (bb[1] + bb[3]) / 2) + max(0, abs(b[0] - bb[0]) - 100) * .5, x) for z, b, x in spans if z >= s * 1.15 and len(x) > 3 and abs(b[1] - bb[1]) < 110 and abs(b[0] - bb[0]) < 420]
        k = kind_of(min(near)[1], VIEW_KINDS) if near else ""
        views.append((k or kind_of(title, VIEW_KINDS), label))
    dims = _FTIN.findall(text)
    lines, strip, found = {}, 0, []
    try:
        dr = page.get_drawings()
        strip = _strip(dr, W, H)
        if rooms and re.search(r"PLAN|FLOOR", title.upper() + " ".join(k for k, _ in views).upper()):
            found = _rooms(page, dr, text)
        ink = collections.Counter()
        for d in dr:
            if d.get("color") is None or not d.get("width") or sum(d["color"][:3]) > 2.4:
                continue
            L = sum(math.dist(it[1], it[2]) for it in d["items"] if it[0] == "l") + sum(2 * (it[1].width + it[1].height) for it in d["items"] if it[0] == "re")
            ink[round(d["width"], 2)] += L
        tot, run = sum(ink.values()), 0
        if tot:
            for w in sorted(ink):
                for q in (.2, .5, .8, .95):
                    if run < q * tot <= run + ink[w]:
                        lines[str(q)] = w
                run += ink[w]
    except (ValueError, RuntimeError, KeyError):
        pass
    return {"no": no, "title": title, "kind": kind_of(title), "size": [round(W / 72, 1), round(H / 72, 1)], "strip": strip, "note_pt": note, "head_pt": st.median(heads) if heads else None, "number_pt": num, "views": views,
            "dims": len(dims), "dims_spaced": sum(1 for d in dims if re.search(r"'\s?-\s\d|' -", d)), "caps": sum(len(t) for _, _, t in spans if t.upper() == t), "chars": sum(len(t) for _, _, t in spans),
            "subjects": [k for k, rx in _SUBJ.items() if rx.search(text)], "lines": lines, "rooms": found}


def _mode(v):
    return collections.Counter(v).most_common(1)[0][0] if v else None


def _med(v):
    v = [x for x in v if x]
    return round(st.median(v), 3) if v else None


def summarize(pages, name=""):
    """One set's habits from its measured sheets."""
    pages = [p for p in pages if p]
    if not pages:
        raise ValueError("No drawing sheets with readable lettering were found in this file.")
    scales = {}
    for p in pages:
        for k, label in p["views"]:
            if k:
                scales.setdefault(k, collections.Counter())[label] += 1
    order = []
    for p in pages:
        if p["kind"] and p["kind"] not in order:
            order.append(p["kind"])
    pre = collections.Counter(re.match(r"[A-Z]*", p["no"]).group() for p in pages if p["no"])
    dash = sum("-" in p["no"] for p in pages)
    rm = {}
    for p in pages:
        for k, a in p.get("rooms") or []:
            rm.setdefault(k, []).append(a)
    return {"name": name, "sheets": len(pages), "rooms": {k: [round(st.median(v), 1), len(v)] for k, v in rm.items()}, "size": _mode([tuple(p["size"]) for p in pages]), "strip": _med([p["strip"] for p in pages]) or 0, "note_pt": _med([p["note_pt"] for p in pages]), "head_pt": _med([p["head_pt"] for p in pages]),
            "number_pt": _med([p["number_pt"] for p in pages]), "caps": round(sum(p["caps"] for p in pages) / max(1, sum(p["chars"] for p in pages)), 3), "dims_spaced": round(sum(p["dims_spaced"] for p in pages) / max(1, sum(p["dims"] for p in pages)), 3),
            "lines": {q: _med([p["lines"].get(q) for p in pages]) for q in ("0.2", "0.5", "0.8", "0.95")}, "scales": {k: dict(c.most_common(5)) for k, c in scales.items()}, "order": order, "prefixes": dict(pre.most_common(12)),
            "dash": round(dash / len(pages), 2), "subjects": {k: round(sum(k in p["subjects"] for p in pages) / len(pages), 3) for k in NOTE_SUBJECTS if any(k in p["subjects"] for p in pages)}}


def measure_pdf(path, name="", first=0, last=None, step=None, rooms=True):
    import pymupdf
    doc = pymupdf.open(path)
    try:
        n = range(first, min(len(doc), last if last is not None else first + MAX_PAGES))
        out = []
        for i in n:
            if step:
                step(i - n.start + 1, len(n))
            try:
                out.append(measure_page(doc[i], rooms))
            except (RuntimeError, ValueError):      # one damaged page does not lose the set
                continue
        return summarize(out, name)
    finally:
        doc.close()


# ---------------------------------------------------------------- what has been learned, put together
def base():
    return store.load_data("drawing_habits.json")


def _blank():
    return {"v": 1, "sets": [], "lessons": [], "taste": {}}


def mine():
    """What this user has taught."""
    try:
        with open(PATH, encoding="utf-8") as f:
            d = json.load(f)
        return {**_blank(), **d}
    except (OSError, ValueError):
        return _blank()


def _save(d):
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, PATH)


def _wmed(rows):
    """The weighted middle of [(value, weight)]."""
    rows = sorted((v, w) for v, w in rows if v)
    if not rows:
        return None
    half, run = sum(w for _, w in rows) / 2, 0
    for i, (v, w) in enumerate(rows):
        run += w
        if run > half:
            return v
        if run == half and i + 1 < len(rows):
            return (v + rows[i + 1][0]) / 2
    return rows[-1][0]


def _scale(label):
    m = re.match(r'(?:(\d+)/)?(\d+)" = 1\'', label or "")
    return (int(m.group(1)) / int(m.group(2)) if m.group(1) else float(m.group(2))) if m else None


def habits():
    """The numbers the sheets are drawn with, each with how many sets stand behind it."""
    b, u = base(), mine()
    sets = [(s, 1) for s in b["sets"]] + [(s, OWN_WEIGHT) for s in u["sets"]]
    of = lambda f: _wmed([(f(s), w) for s, w in sets])
    note = of(lambda s: s["note_pt"]) or 9.6
    ratio = of(lambda s: s["head_pt"] / s["note_pt"] if s["head_pt"] and s["note_pt"] else None) or 1.5
    clamp = lambda v, lo, hi: max(lo, min(hi, v))
    votes, used = collections.Counter(), collections.Counter()
    for s, w in sets:
        c = collections.Counter(s["scales"].get("plan") or {})
        n = sum(c.values())
        for label, k in c.items():
            if _scale(label) in (.25, .1875, .125):         # the largest floor plan scale that at least two sets use
                used[_scale(label)] += w
                votes[_scale(label)] += w * k / n
    tw = sum(w for _, w in sets) or 1
    subj = {k: round(sum(s["subjects"].get(k, 0) * w for s, w in sets) / tw, 3) for k in NOTE_SUBJECTS}
    out = {"note_pt": round(clamp(note, 8, 13), 1), "head_pt": round(clamp(note, 8, 13) * clamp(ratio, 1.25, 1.8), 1), "number_pt": round(clamp(of(lambda s: s["number_pt"]) or 50, 34, 64)), "strip_share": round(clamp(of(lambda s: s["strip"] / s["size"][0]) or .095, .07, .13), 4),
           "pen": {"thin": round(clamp(of(lambda s: s["lines"].get("0.2")) or .4, .25, .5), 2), "medium": round(clamp(of(lambda s: s["lines"].get("0.8")) or .75, .55, 1.0), 2), "heavy": round(clamp(of(lambda s: s["lines"].get("0.95")) or 1.3, 1.1, 1.8), 2)},
           "spaced": sum(w for s, w in sets if s["dims_spaced"] > .5) > tw / 2, "plan_scale": max((v for v in votes if used[v] >= 2), default=.25), "subjects": subj, "sets": len(sets)}
    for x in u["lessons"]:
        if x["kind"] == "set" and x["key"] in ("size",):
            out[x["key"]] = x["value"]
    out["notes_off"] = sorted({x["key"] for x in u["lessons"] if x["kind"] == "note_off"})
    out["off"] = sorted({x["key"] for x in u["lessons"] if x["kind"] == "sheet_off"})
    out["own_notes"] = [x["value"] for x in u["lessons"] if x["kind"] == "own_note"]
    out["defaults"] = {x["key"]: x["value"] for x in u["lessons"] if x["kind"] == "default"}
    return out


def sizes(asked=None):
    """The floor area wanted for each room, SF: BidLine's starting sizes, the plan collection's, the user's own sets' and the
    user's corrections, averaged by weight on a ratio scale. asked: sizes typed for this one job, which win."""
    b, u = base(), mine()
    out = {}
    for k, v0 in b["rooms"].items():
        rows = [(v0, 1.0)]
        if b.get("rooms_collection", {}).get(k):
            rows.append((b["rooms_collection"][k], .5))
        rows += [(s["rooms"][k][0], 1.0) for s in u["sets"] if (s.get("rooms") or {}).get(k)]
        rows += [(x["value"], 2.0) for x in u["lessons"] if x["kind"] == "room" and x["key"] == k]
        out[k] = round(math.exp(sum(w * math.log(v) for v, w in rows) / sum(w for _, w in rows)), 1)
    out.update(asked or {})
    return out


def teach(kind, key, value, text):
    """Keeps one correction. The same note, sheet or setting is kept once; room sizes add up."""
    with _LOCK:
        d = mine()
        if kind != "room":
            d["lessons"] = [x for x in d["lessons"] if not (x["kind"] == kind and x["key"] == key)]
        x = {"id": uuid.uuid4().hex[:8], "at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "kind": kind, "key": key, "value": value, "text": text[:300]}
        d["lessons"] = (d["lessons"] + [x])[-400:]
        _save(d)
    return x


def judge(features, kept, words):
    """Keeping or passing over a plan moves BidLine's taste a step toward or away from what that plan was like."""
    with _LOCK:
        d = mine()
        for k, v in features.items():
            d["taste"][k] = round(max(-3.0, min(3.0, d["taste"].get(k, 0) + (1 if kept else -1) * v)), 3)
        x = {"id": uuid.uuid4().hex[:8], "at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "kind": "kept" if kept else "passed", "key": "plan", "value": features, "text": words[:300]}
        d["lessons"] = (d["lessons"] + [x])[-400:]
        _save(d)
    return x


def forget(ident):
    """Takes a lesson or a set out, with what it changed."""
    with _LOCK:
        d = mine()
        for x in d["lessons"]:
            if x["id"] == ident and x["kind"] in ("kept", "passed"):
                for k, v in x["value"].items():
                    d["taste"][k] = round(d["taste"].get(k, 0) - (1 if x["kind"] == "kept" else -1) * v, 3)
        n = len(d["lessons"]) + len(d["sets"])
        d["lessons"] = [x for x in d["lessons"] if x["id"] != ident]
        d["sets"] = [x for x in d["sets"] if x.get("id") != ident]
        _save(d)
        return n > len(d["lessons"]) + len(d["sets"])


def add_set(path, name, step=None):
    s = measure_pdf(path, name, step=step)
    s.update(id=uuid.uuid4().hex[:8], added=dt.datetime.now().strftime("%Y-%m-%d %H:%M"))
    with _LOCK:
        d = mine()
        d["sets"].append(s)
        _save(d)
    return s


def room_changes(made, now, keys):
    """[(room key, old SF, new SF, name)] for rooms the user made at least 8% larger or smaller in the building model."""
    out = []
    for i, a in made.items():
        b = now.get(i)
        if b and a and keys.get(i) in base()["rooms"] and abs(b[0] / a - 1) >= .08:
            out.append((keys[i], a, b[0], b[1]))
    return out
