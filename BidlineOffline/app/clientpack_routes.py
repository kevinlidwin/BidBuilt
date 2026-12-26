"""Routes of the structural quantities (structqty.py), the marked plans (planmarks.py) and the client package (clientpack.py)."""
import io

from flask import Blueprint, jsonify, request, send_file

import clientpack
import engine
import finish
import modelmarks
import planmarks
import store
import structqty

bp = Blueprint("clientpack", __name__)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class Stop(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


@bp.errorhandler(Stop)
def _stop(e):
    return jsonify({"error": str(e)}), e.code


@bp.errorhandler(ValueError)
def _bad(e):
    return jsonify({"error": str(e)}), 400


def _project(pid, write=False):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        raise Stop("Project not found", 404)
    if write and engine.JOBS.get(pid, {}).get("status") == "running":      # the read saves the project when it ends, over anything saved meanwhile
        raise Stop("BidLine is still reading the drawings. Try again when it finishes.", 409)
    return p


def _body():
    d = request.get_json(force=True, silent=True)
    return d if isinstance(d, dict) else {}


def _struct(p):
    return {**structqty.totals(p), "types": structqty.TYPES, "sheets": [s.get("sheet_no") or s["id"] for s in p.get("sheets") or [] if structqty.is_structural(s)],
            "in_takeoff": {x["code"]: x["qty"] for x in p.get("takeoff") or [] if x.get("structural")}, "overlaps": structqty.overlaps(p)}


@bp.get("/api/projects/<pid>/structural")
def structural(pid):
    return jsonify(_struct(_project(pid)))


@bp.put("/api/projects/<pid>/structural")
def structural_save(pid):
    p, d = _project(pid, True), _body()
    structqty.save(p, d.get("members"), d.get("settings"))
    store.save_project(p)
    return jsonify(_struct(p))


@bp.post("/api/projects/<pid>/structural/read")
def structural_read(pid):
    p = _project(pid, True)
    new, sheets = structqty.read(p)
    store.save_project(p)
    return jsonify({**_struct(p), "added": len(new), "read": sheets})


@bp.post("/api/projects/<pid>/structural/takeoff")
def structural_takeoff(pid):
    p = _project(pid, True)
    n = len(structqty.to_takeoff(p))
    store.save_project(p)
    return jsonify({**_struct(p), "lines": n})


@bp.get("/api/projects/<pid>/client")
def client(pid):
    p = _project(pid)
    d = clientpack.data(p)
    rows, C = planmarks.rows_of(p), planmarks.drawn_model(p)
    return jsonify({"options": d["o"], "basis": d["basis"], "total": round(d["total"], 2), "items": len(d["rows"]), "checks": [{"level": a, "text": t} for a, t in clientpack.checks(p)],
                    "marked": {"lines": sum(1 for r in rows if r[2]), "sheets": len({s for r in rows for s in r[2]})}, "model_plans": len(modelmarks.sheets(p, C)) if C else 0, "drawings": clientpack.has_drawings(p), "structural": bool(clientpack._has_struct(d)),
                    "usual_out": finish.usual_out(p) if d["basis"] == "takeoff" and not d["exclusions"] else [],
                    "client": d["client"].get("name") or "", "company": d["company"].get("name") or ""})


@bp.put("/api/projects/<pid>/client")
def client_save(pid):
    p = _project(pid, True)
    clientpack.options(p, _body())
    store.save_project(p)
    return client(pid)


@bp.get("/api/projects/<pid>/client/<what>")
def client_file(pid, what):
    p = _project(pid)
    label = "Estimate" if clientpack.options(p)["prices"] else "Quantity takeoff"
    if what == "estimate.xlsx":
        data, name, mime = clientpack.workbook(p), label + ".xlsx", XLSX
    elif what == "estimate.pdf":
        data, name, mime = clientpack.report(p), label + ".pdf", "application/pdf"
    elif what == "plans.pdf":
        data, name, mime = clientpack.marked(p)[0], "Marked plans.pdf", "application/pdf"
    elif what == "drawings.pdf":
        data, name, mime = clientpack.drawings(p), "Drawings.pdf", "application/pdf"
    elif what == "package.zip":
        data, name, mime = clientpack.package(p)[0], "Client package.zip", "application/zip"
    else:
        raise Stop("Not found", 404)
    return send_file(io.BytesIO(data), mimetype=mime, as_attachment=mime != "application/pdf", download_name=clientpack.name(p, name))


# ---------------------------------------------------------------- finish the estimate (finish.py)
def _priced(p):
    """A project that nothing has priced yet has no unit prices to show: price it once, without saving."""
    if not p.get("unit_costs"):
        engine.compute(p)
    return p


@bp.get("/api/projects/<pid>/finish")
def finish_page(pid):
    return jsonify(finish.state(_priced(_project(pid))))


@bp.get("/api/projects/<pid>/finish/missing")
def finish_missing(pid):
    p = _project(pid)
    lack = finish.missing(p)
    return jsonify({"missing": lack, "kind": finish.kind_of(p) if lack else "", "twice": finish.twice(p), "unused": None if lack else finish.unused(p)})


@bp.post("/api/projects/<pid>/finish/preview")
def finish_preview(pid):
    d = _body()
    return jsonify(finish.state(_priced(_project(pid)), d.get("kind"), d.get("typed") or {}, d.get("base") if d.get("base") in finish.BASEMENTS else None))


@bp.put("/api/projects/<pid>/finish")
def finish_save(pid):
    p = _project(pid, True)
    if not finish.applies(p):
        raise Stop("This page is for a building read from its plans.")
    n = len(finish.apply(p, _body()))
    engine.compute(p)
    store.save_project(p)
    return jsonify({**finish.state(p), "saved": n})
