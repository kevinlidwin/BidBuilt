"""Routes of the Fix the walls page (planfix.py): pick the floor plans, set the scale, trace the outside walls, mark walls."""
import io
import math
import threading

import pymupdf
from flask import Blueprint, jsonify, request, send_file

import doorscale
import engine
import forecast
import geometry
import measure
import oldwalls
import planfix
import proof
import secondlook
import store
import surety
import wallask
import woodwalls

bp = Blueprint("planfix", __name__)
_WRITE = threading.Lock()
_DIMS = {}
SCALES = (4.5, 6.75, 9, 13.5, 18, 27, 36, 54, 72)          # points to a foot of the usual drawing scales


@bp.errorhandler(ValueError)
def _bad(e):
    return jsonify({"error": str(e)}), 400


@bp.errorhandler(FileNotFoundError)
def _gone(e):
    return jsonify({"error": "Project not found"}), 404


def _sheet(p, sid):
    s = next((s for s in p.get("sheets") or [] if s["id"] == sid), None)
    if not s:
        raise ValueError("That sheet is not in this project any more.")
    return s


def _page(p, pid, s):
    f = p["files"][int(s["id"].split("-")[0]) - 1]
    doc = pymupdf.open(store.project_path(pid, "files", f["stored"]))
    return doc, geometry.upright(doc[s["page"] - 1])


def _place(q):
    x, y = float(q[0]), float(q[1])
    if not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError("That place is not on the sheet.")
    return [round(x, 2), round(y, 2)]


def _built(p, pid):
    if "fix_before" not in p["info"]:
        p["info"]["fix_before"] = round((p.get("totals") or {}).get("total") or 0, 2)
    p["takeoff"] = engine.build_takeoff(p)
    engine.compute(p)
    forecast.build(p)
    store.save_project(p)


def _price(p):
    p["takeoff"] = engine.build_takeoff(p)
    engine.compute(p)
    return (p.get("totals") or {}).get("total") or 0


def _dims(p, pid, s):
    """What the printed dimensions of a sheet say its scale is (proof.printed_scale), read once."""
    key = (pid, s["id"], p["files"][int(s["id"].split("-")[0]) - 1]["stored"])
    if key not in _DIMS:
        try:
            doc, page = _page(p, pid, s)
            with doc:
                _DIMS[key] = proof.printed_scale(page.get_drawings(), page.get_text("words")) if s.get("vector") else None
        except Exception:   # noqa: BLE001 - it only backs up the scale
            _DIMS[key] = None
    return _DIMS[key]


def _state(p, pid, sid=None):
    use = set(woodwalls.counted(p))
    sure = surety.judge(p) or {}
    dims = {s["id"]: _dims(p, pid, s) for s in p["sheets"] if s["id"] in use and s.get("ppf")}
    todo = wallask.ask(p, _price, dims, sure.get("why") or [])
    for q in todo["list"]:
        if q["sheet"] != sid:
            q.pop("walls", None), q.pop("big", None)
    out = {"total": round((p.get("totals") or {}).get("total") or 0, 2), "before": p["info"].get("fix_before"), "studs": woodwalls.framing(p), "studs_set": bool(p["info"].get("studs")),
           "height": float(p["info"].get("wall_height") or 12), "chosen": bool(planfix.picked(p)), "surety": sure, "ask": todo,
           "remodel": any(s.get("remodel") for s in p["sheets"]), "sheets": []}
    offered = set(wallask.older(p))
    out["older"] = [{"id": s["id"], "no": s.get("sheet_no") or "", "title": s.get("title") or "", "plans": s.get("plans") or [], "used": False} for s in p["sheets"] if s["id"] in offered]
    for s in p["sheets"]:
        if s.get("superseded_by"):
            continue
        walls = s.get("walls") or []
        out["sheets"].append({"id": s["id"], "no": s.get("sheet_no") or "", "title": s.get("title") or "", "plans": s.get("plans") or [], "file": s.get("file"), "page": s["page"],
                              "drawing": s.get("kind") == "drawing", "scan": not s.get("vector"), "scale": s.get("scale") or "", "ppf": s.get("ppf"), "scale_ok": bool(s.get("scale_ok")),
                              "used": s["id"] in use and (bool(walls) or bool(planfix.picked(p))), "basement": woodwalls.stories(s) == {"basement"}, "traced": planfix.traced(s), "dollars": todo["sheets"].get(s["id"]) if s["id"] in use else None,
                              "dims": list(dims[s["id"]]) if wallask.agrees(s, dims.get(s["id"])) == "ok" else None, "fixes": len(s.get("fix") or []),
                              "ft": round(sum(w["len_ft"] for w in walls)), "old": round(sum(w["len_ft"] for w in walls if w.get("stays")))})
    if sid:
        s = _sheet(p, sid)
        seen = (s.get("read") or {}).get("walls") or s.get("walls") or []
        out["sheet"] = {"id": sid, "w": s["w"], "h": s["h"], "ppf": s.get("ppf"), "fix": s.get("fix") or [],
                        "walls": [[*map(lambda v: round(v, 1), sum(map(list, planfix.ends(w)), [])), w["thick_in"], "base" if w.get("base") else "old" if oldwalls.there(w, p) or w.get("stays") else "new" if w["code"] != "EXISTING" else "off",
                                   bool(w.get("outside"))] for w in s.get("walls") or []],
                        "read": [[round(v, 1) for e in planfix.ends(w) for v in e] for w in seen],
                        "more": [] if s.get("whole") else [q["box"] for q in secondlook.left(s)]}
    return jsonify(out)


def _change(f):
    """One change at a time: the project is read, changed, priced again and saved."""
    def g(pid, **k):
        with _WRITE:
            p = store.load_project(pid)
            f(p, pid, request.get_json(silent=True) or {}, **k)
            _built(p, pid)
            return _state(p, pid, k.get("sid"))
    g.__name__ = f.__name__
    return g


@bp.get("/api/projects/<pid>/planfix")
def state(pid):
    return _state(store.load_project(pid), pid, request.args.get("sheet"))


def _look(p, pid, s, on=True):
    """A scan you price from whose walls were never looked for, because it had no scale or passed for a page of text."""
    if on and s.get("ppf") and not s.get("vector") and not s.get("walls") and not s.get("fix") and "pictured" not in s:
        engine.walls_again(p, pid, s)
        s.setdefault("pictured", False)


@bp.put("/api/projects/<pid>/planfix/sheets")
@_change
def pick(p, pid, d):
    """The sheets the walls are priced from; none gives the choice back to Bidline."""
    ids = [s["id"] for s in p["sheets"] if s["id"] in (d.get("sheets") or [])]
    p["info"]["house_sheets"] = ids or None
    p["info"]["house_asking"] = True if ids and d.get("asking") else None        # still going through the pictures: the question stays
    for s in p["sheets"]:
        if s["id"] in ids and s.get("superseded_by"):               # set aside as an older issue, and you say it is a floor plan
            s["kept"] = s.pop("superseded_by")
        elif s["id"] not in ids and s.get("kept"):                  # taken out again: set aside as it was
            s["superseded_by"] = s.pop("kept")
        if s["id"] in ids and s.get("kind") != "drawing":           # a scanned plan can look like a page of text
            s["kind"] = "drawing"
        _look(p, pid, s, s["id"] in ids)


@bp.put("/api/projects/<pid>/planfix/house")
@_change
def house(p, pid, d):
    if d.get("studs") in ("wood", "metal"):
        p["info"]["studs"] = d["studs"]
    if d.get("height") not in (None, ""):
        h = measure.parse_value(d["height"])
        if not h or not 6 <= h <= 40:
            raise ValueError("Type the wall height in feet, from 6 to 40.")
        p["info"]["wall_height"], p["info"]["height_set"] = round(h, 3), True


@bp.put("/api/projects/<pid>/planfix/<sid>/scale")
@_change
def scale(p, pid, d, sid):
    """The scale from a printed dimension you clicked along, or your word that the one it has is right."""
    s = _sheet(p, sid)
    if d.get("ok"):
        if not s.get("ppf"):
            raise ValueError("This sheet has no scale yet. Click the two ends of a printed dimension and type what it says.")
        s["scale_ok"] = True
        _look(p, pid, s)
        return
    if d.get("doors"):
        doors = s.get("doors") or {}
        if doors.get("fits") is not False:
            raise ValueError("The doors on this sheet do not say another scale. Click the two ends of a printed dimension and type what it says.")
        s["ppf"], s["scale_ok"] = float(doors["ppf"]), True
        s["scale"] = f"{doorscale.label(doors)}, by the width of {doors['n']} doors"
        engine.walls_again(p, pid, s)
        return
    if d.get("printed"):
        fits = _dims(p, pid, s)
        if wallask.agrees(s, fits) is None:
            raise ValueError("Too few printed dimensions could be read. Click the two ends of one and type what it says.")
        near = min(SCALES, key=lambda v: abs(v / fits[0] - 1))
        s["ppf"], s["scale_ok"] = float(near) if abs(near / fits[0] - 1) < 0.02 else fits[0], True
        s["scale"] = f"{s['ppf']:g} points to the foot, by {fits[1]} printed dimensions"
        engine.walls_again(p, pid, s)
        return
    pts = [_place(q) for q in d.get("points") or []]
    feet = measure.parse_value(d.get("distance"))
    ppf = measure.calibrate(pts, feet)
    if not ppf:
        raise ValueError("Click the two ends of a printed dimension and type what it says, for example 25 or 12'-6\".")
    was = s.get("ppf")
    s["scale_ok"] = True
    if was and abs(ppf / was - 1) < 0.015:           # the same scale, give or take the clicks: the printed one is exact
        return
    s["ppf"], s["scale"] = round(ppf, 4), f"{feet:g} ft measured on the sheet (set by you)"
    if s.get("kind") != "drawing":
        s["kind"] = "drawing"
    engine.walls_again(p, pid, s)


@bp.post("/api/projects/<pid>/planfix/<sid>/fix")
@_change
def add(p, pid, d, sid):
    s = _sheet(p, sid)
    if not s.get("ppf"):
        raise ValueError("Set the scale of this sheet first.")
    do, as_ = d.get("do"), d.get("as")
    if do == "answer" and d.get("kind") == "missing":           # nothing to correct: you looked, and every new wall has its color
        s["whole"] = True
        return
    if do == "answer":
        op = wallask.answer(p, s, d.get("kind"), as_)
    elif do == "flip" and d.get("box"):
        op = wallask.swap(p, s, _place(d["box"][:2]) + _place(d["box"][2:4]), d.get("kind"))
    elif do == "flip":
        op = wallask.flip(p, s, _place(d.get("at") or [None]))
    elif do == "outline":
        pts = [_place(q) for q in d.get("pts") or []][:200]
        if len(pts) < 3 or planfix.area(pts) < 16 * s["ppf"] ** 2:
            raise ValueError("Click at least three corners of the outside walls.")
        op = {"do": do, "pts": pts, "base": bool(d.get("base")), "as": as_ if as_ in ("old", "new") else None}
    elif do == "mark" and as_ in ("old", "new", "none"):
        if d.get("all"):
            op = {"do": do, "as": as_, "box": [0, 0, s["w"], s["h"]]}
        elif d.get("box"):
            op = {"do": do, "as": as_, "box": _place(d["box"][:2]) + _place(d["box"][2:4])}
        else:
            op = {"do": do, "as": as_, "at": _place(d.get("at") or [None])}
            if planfix.nearest(s.get("walls") or [], op["at"], s["ppf"]) is None:
                raise ValueError("No wall is close to that place. Click on a wall, or draw a box round some.")
    elif do == "wall":
        op = {"do": do, "pts": [_place(q) for q in d.get("pts") or []][:200], "as": "old" if as_ == "old" else "new", "outside": bool(d.get("outside"))}
        if len(op["pts"]) < 2:
            raise ValueError("Click the two ends of the wall.")
    else:
        raise ValueError("Bidline does not know that correction.")
    s.setdefault("fix", []).append(op)


@bp.delete("/api/projects/<pid>/planfix/<sid>/fix")
@_change
def undo(p, pid, d, sid):
    """Takes the last correction back, or with ?all=1 every one on the sheet."""
    s = _sheet(p, sid)
    s.pop("whole", None)
    s["fix"] = [] if request.args.get("all") else (s.get("fix") or [])[:-1]


@bp.get("/api/projects/<pid>/planfix/<sid>/view.png")
def view(pid, sid):
    """A sharp picture of one part of a sheet: x0, y0, x1, y1 in its own points, w dots wide."""
    p = store.load_project(pid)
    s = _sheet(p, sid)
    try:
        x0, y0, x1, y1 = (float(request.args[k]) for k in ("x0", "y0", "x1", "y1"))
        w = min(2400, max(50, int(float(request.args.get("w", 1600)))))
    except (KeyError, ValueError):
        raise ValueError("Which part of the sheet?") from None
    doc, page = _page(p, pid, s)
    with doc:
        r = pymupdf.Rect(x0, y0, x1, y1) & page.rect
        if r.is_empty or r.height / r.width > 6:
            raise ValueError("That part is off the sheet.")
        png = page.get_pixmap(matrix=pymupdf.Matrix(w / r.width, w / r.width), clip=r, alpha=False).tobytes("png")
    return send_file(io.BytesIO(png), mimetype="image/png", max_age=600)
