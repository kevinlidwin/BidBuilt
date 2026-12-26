"""The Schedules page: what the door, window, finish and fixture schedules say, the rows to settle, and the finishes put in the takeoff."""
import io

import pymupdf
from flask import Blueprint, jsonify, request, send_file

import engine
import geometry
import schedfix
import schedules
import store
from clientpack_routes import Stop, _body, _project

bp = Blueprint("schedules", __name__)


@bp.errorhandler(Stop)
def _stop(e):
    return jsonify({"error": str(e)}), e.code


@bp.errorhandler(ValueError)
def _bad(e):
    return jsonify({"error": str(e)}), 400


def _again(p):
    """The takeoff and the price after a row changed."""
    p["takeoff"] = engine.build_takeoff(p)
    engine.compute(p)
    store.save_project(p)


@bp.get("/api/projects/<pid>/schedules")
def page(pid):
    return jsonify(schedules.state(_project(pid), engine.assemblies()))


@bp.put("/api/projects/<pid>/schedules/row")
def settle(pid):
    """{key, qty?, status?, sf?, lf?} settles a row; {key, back: true} goes back to what was read."""
    d, p = _body(), _project(pid, True)
    schedules.say(p, str(d.get("key") or ""), None if d.get("back") else d)
    _again(p)
    return jsonify({**schedules.state(p, engine.assemblies()), "total": p["totals"]["total"]})


@bp.get("/api/projects/<pid>/schedules/sheet/<sid>")
def sheet(pid, sid):
    """One sheet with its tables, row by row, to correct them."""
    return jsonify(schedfix.tables(_project(pid), sid))


@bp.post("/api/projects/<pid>/schedules/table")
def add_table(pid):
    """{sid, box, kind?} reads the table inside a box; with empty: true it starts a table to type in."""
    d, p = _body(), _project(pid, True)
    sid = str(d.get("sid") or "")
    t = schedfix.blank(p, pid, sid, d.get("box"), d.get("kind")) if d.get("empty") else schedfix.add(p, pid, sid, d.get("box"), d.get("kind") or "")
    _again(p)
    return jsonify({**schedfix.tables(p, sid), "at": t, "total": p["totals"]["total"]})


@bp.put("/api/projects/<pid>/schedules/table")
def change_table(pid):
    """{id, sid, ...} corrects a table (schedfix.change); {id, sid, back: true | "all"} takes the last change or all of them back; {id, use: true} uses one that was set aside; {id, seen: true | false} says a doubtful
    table is right, or that an unread one does not matter."""
    d, p = _body(), _project(pid, True)
    t = str(d.get("id") or "")
    if "seen" in d:             # held against the sheet: no figure changes
        schedfix.seen(p, t, not d["seen"])
        store.save_project(p)
        return jsonify({**schedules.state(p, engine.assemblies()), "total": p["totals"]["total"]})
    if d.get("use"):
        schedfix.use(p, pid, t)
    elif d.get("back"):
        t = schedfix.back(p, pid, t, d["back"] == "all")
    else:
        t = schedfix.change(p, pid, t, d)
    _again(p)
    return jsonify({**(schedfix.tables(p, str(d["sid"])) if d.get("sid") else schedules.state(p, engine.assemblies())), "at": t, "total": p["totals"]["total"]})


@bp.put("/api/projects/<pid>/schedules/finishes")
def finishes(pid):
    d, p = _body(), _project(pid, True)
    n = len(schedules.price_finishes(p, d.get("lines"), engine.assemblies()))
    engine.compute(p)
    store.save_project(p)
    return jsonify({**schedules.state(p, engine.assemblies()), "saved": n, "total": p["totals"]["total"]})


@bp.get("/api/projects/<pid>/schedules/row.png")
def row_picture(pid):
    """The row as it is printed on the sheet."""
    p = _project(pid)
    hit = schedules.where(p, request.args.get("key") or "")
    if not hit:
        raise Stop("That row is not on the schedules any more.", 404)
    s, (x0, y0, x1, y1) = hit
    stored = {f["name"]: f["stored"] for f in p.get("files") or []}.get(s["file"])
    if not stored:
        raise Stop("The drawing file is missing from the project folder. Add it again.", 404)
    try:
        doc = pymupdf.open(store.project_path(pid, "files", stored))
        sheet = geometry.upright(doc[s["page"] - 1])
    except Exception:   # noqa: BLE001 - an unreadable or missing file is one plain answer
        raise Stop("The drawing file could not be opened.", 404) from None
    clip = pymupdf.Rect(x0 - 4, y0 - 3, x1 + 4, y1 + 3) & sheet.rect
    z = max(1.0, min(4.0, 1500 / max(1, clip.width)))
    png = sheet.get_pixmap(matrix=pymupdf.Matrix(z, z), clip=clip, alpha=False).tobytes("png")
    doc.close()
    return send_file(io.BytesIO(png), mimetype="image/png")
