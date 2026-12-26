"""Routes of the wall quotes priced with your own rates (wallquote.py)."""
import io

from flask import Blueprint, jsonify, request

import billing
import engine
import store
import bimretain
import wallquote

bp = Blueprint("wallquote", __name__)
MAX = 25 * 1024 * 1024


@bp.errorhandler(ValueError)
def _bad(e):
    return jsonify({"error": str(e)}), 400


@bp.errorhandler(KeyError)
def _missing(e):
    return jsonify({"error": str(e.args[0]) if e.args else "Not found"}), 404


@bp.errorhandler(FileNotFoundError)
def _no_project(e):
    return jsonify({"error": "Project not found"}), 404


def _body():
    d = request.get_json(force=True, silent=True)
    return d if isinstance(d, dict) else {}


def _open(pid):
    if engine.JOBS.get(pid, {}).get("status") == "running":
        raise ValueError("BidLine is still reading the drawings. Try again when it finishes.")
    return store.load_project(pid)


def _view(p):
    q = p.get("wall_quote")
    read = bimretain.handed(p) or {}
    walls, drawn = read.get("walls") or [], read.get("source") == "Building model"
    return jsonify({"quote": q, "result": wallquote.compute(q) if q else None, "sets": [{"id": s["id"], "name": s["name"], "walls": len(s["quote"])} for s in wallquote.sets()],
                    "drawn": drawn, "read": [{"name": str(w.get("id") or ""), "lf": wallquote.num(w.get("length")), "sf": wallquote.num(w["face"]) if drawn else round(wallquote.num(w.get("length")) * wallquote.num(w.get("avg_ht")), 1)} for w in walls[:30]]})


def _set(s):
    return {**{k: v for k, v in s.items() if k != "quote"}, "rates": {c["name"]: round(wallquote.rate(c), 2) for c in s["classes"]}}


@bp.get("/api/wallrates")
def rates():
    return jsonify([_set(s) for s in wallquote.sets()])


@bp.post("/api/wallrates")
def read():
    f = request.files.get("file")
    if not f or not (f.filename or "").lower().endswith((".xlsx", ".xlsm")):
        raise ValueError("Choose your quote as an Excel file (.xlsx).")
    data = f.read(MAX + 1)
    if len(data) > MAX:
        raise ValueError("That file is larger than 25 MB.")
    r = wallquote.read(io.BytesIO(data), f.filename)
    wallquote.put(r["set"])
    return jsonify({"set": _set(r["set"]), "checks": r["checks"], "total": r["total"]})


@bp.put("/api/wallrates/<sid>")
def change(sid):
    return jsonify(_set(wallquote.edit_set(sid, _body())))


@bp.delete("/api/wallrates/<sid>")
def remove(sid):
    wallquote.delete(sid)
    return jsonify({"ok": True})


@bp.get("/api/projects/<pid>/wallquote")
def quote(pid):
    return _view(store.load_project(pid))


@bp.post("/api/projects/<pid>/wallquote")
def start(pid):
    p, d = _open(pid), _body()
    wallquote.start(p, d.get("set"), "quote" if d.get("mode") == "quote" else "new", [w for w in d.get("walls") or [] if isinstance(w, dict)])
    store.save_project(p)
    return _view(p)


@bp.put("/api/projects/<pid>/wallquote")
def save(pid):
    p = _open(pid)
    wallquote.edit(p, _body())
    p["wall_quote"]["total"] = wallquote.compute(p["wall_quote"])["price"]     # the price in the page header
    store.save_project(p)
    return _view(p)


@bp.delete("/api/projects/<pid>/wallquote")
def drop(pid):
    p = _open(pid)
    p.pop("wall_quote", None)
    store.save_project(p)
    return _view(p)


@bp.get("/api/projects/<pid>/wallquote.pdf")
def pdf(pid):
    """The quote as the client would get it, whether or not the project's proposal uses it yet."""
    from flask import send_file
    p = store.load_project(pid)
    if not p.get("wall_quote"):
        raise KeyError("This project has no wall quote yet.")
    p["wall_quote"]["use"] = True      # for this page only: nothing is saved
    return send_file(io.BytesIO(billing.proposal(p)), mimetype="application/pdf", download_name="Wall quote.pdf")
