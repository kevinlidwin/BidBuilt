"""Routes of the single-trade bids (tradebid.py)."""
import functools
import io
import threading

from flask import Blueprint, jsonify, request, send_file

import clientpack
import engine
import hourfix
import pricefix
import store
import tradebid
import windowsin

bp = Blueprint("tradebid", __name__)
MAX_RETURN = 4 * 1024 * 1024


_WRITE = threading.Lock()


def _alone(f):
    """One change at a time: each request reads the project, changes it and saves it, so two at once would lose one of the changes
    (a price still being saved while another trade's window is opened)."""
    @functools.wraps(f)
    def g(*a, **k):
        with _WRITE:
            return f(*a, **k)
    return g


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


@bp.errorhandler(KeyError)
def _missing(e):
    return jsonify({"error": str(e.args[0]) if e.args else "Not found"}), 404


def _project(pid, write=False):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        raise Stop("Project not found", 404)
    if write and engine.JOBS.get(pid, {}).get("status") == "running":   # the read saves the project when it ends, over anything saved meanwhile
        raise Stop("BidLine is still reading the drawings. Try again when it finishes.", 409)
    return p


def _body():
    d = request.get_json(force=True, silent=True)
    return d if isinstance(d, dict) else {}


def _name(p, what):
    return "".join(c if c.isalnum() or c in " -_" else "_" for c in f"{p['info'].get('name') or 'project'} - {what}").strip()


@bp.get("/api/subcontractors")
def subcontractors():
    return jsonify(tradebid.choices())


@bp.get("/api/projects/<pid>/tradebids")
def bids(pid):
    return jsonify(tradebid.view(_project(pid)))


@bp.get("/api/projects/<pid>/tradewindows")
def board(pid):
    return jsonify(tradebid.board(_project(pid)))


@bp.put("/api/projects/<pid>/tradewindows")
@_alone
def set_type(pid):
    p, d = _project(pid, True), _body()
    if "gsf" in d:
        tradebid.set_area(p, d["gsf"])
    if "type" in d or "gsf" not in d:
        tradebid.set_type(p, d.get("type"))
    store.save_project(p)
    return jsonify(tradebid.board(p))


@bp.post("/api/projects/<pid>/windowsin")
@_alone
def windows_in(pid):
    """Put the trade windows in the project's own estimate ({"trades": [...]}, or all that have a price), or take them out ({"out": true})."""
    p, d = _project(pid, True), _body()
    ids = d.get("trades") if isinstance(d.get("trades"), list) else None
    did = windowsin.take(p, ids) if d.get("out") else windowsin.put(p, ids)
    engine.compute(p)
    store.save_project(p)
    return jsonify({**did, "board": tradebid.board(p), "total": (p.get("totals") or {}).get("total") or 0})


@bp.post("/api/projects/<pid>/tradewindows/<tid>")
@_alone
def open_window(pid, tid):
    p = _project(pid, True)
    b = tradebid.window(p, tid)
    store.save_project(p)
    return jsonify({"id": b["id"]})


@bp.get("/api/projects/<pid>/tradebids/<bid>/estimate.<ext>")
def estimate(pid, bid, ext):
    p = _project(pid)
    if ext not in ("xlsx", "pdf"):
        raise Stop("No such file", 404)
    b = tradebid.find(p, bid)
    d = tradebid.estimate(p, b)
    data = clientpack.workbook(p, d) if ext == "xlsx" else clientpack.report(p, d)
    return send_file(io.BytesIO(data), as_attachment=True, download_name=_name(p, tradebid.trades.names()[b["trade"]] + " estimate") + "." + ext)


@bp.post("/api/projects/<pid>/tradebids")
@_alone
def new(pid):
    p, d = _project(pid, True), _body()
    b = tradebid.new_bid(p, d.get("trade"), d.get("bidder") if isinstance(d.get("bidder"), dict) else None, d.get("prices"))
    store.save_project(p)
    return jsonify(tradebid.detail(p, b))


@bp.get("/api/projects/<pid>/tradebids/<bid>")
@_alone
def one(pid, bid):
    p = _project(pid)
    b = tradebid.find(p, bid)
    if not b["pulled"] and p.get("sheets") and engine.JOBS.get(pid, {}).get("status") != "running":
        tradebid.pull(p, b)                     # the first read of the drawings after the bid was started
        tradebid.reprice(p, b)
        store.save_project(p)
    return jsonify(tradebid.detail(p, b))


@bp.get("/api/projects/<pid>/tradebids/<bid>/heating")
@_alone
def heating(pid, bid):
    """The heating and cooling systems the HVAC window can start with, priced for this bid."""
    p = _project(pid)
    d = tradebid.heating(p, tradebid.find(p, bid))
    if not d:
        raise Stop("Type the building's area first")
    return jsonify(d)


@bp.put("/api/projects/<pid>/tradebids/<bid>")
@_alone
def save(pid, bid):
    p, d = _project(pid, True), _body()
    b = tradebid.find(p, bid)
    hourfix.remember(b)
    pricefix.remember(b)
    tradebid.update(p, b, d)
    if d.get("pull"):
        tradebid.pull(p, b)
    if "form" in d:
        tradebid.apply_form(p, b, d["form"] if isinstance(d["form"], dict) else None)
    tradebid.reprice(p, b)
    store.save_project(p)
    return jsonify(tradebid.detail(p, b))


@bp.put("/api/projects/<pid>/labor_hours")
@_alone
def labor_hours(pid):
    """Price this project with the hours BidLine uses now, or with the ones from before it changed them; or put the notice away."""
    p, d = _project(pid, True), _body()
    if d.get("seen"):
        for x in [p, *(p.get("trade_bids") or [])]:
            x.pop("hour_notice", None)
    if d.get("use") in ("old", "new"):
        hourfix.switch(p["info"], d["use"])
        for b in p.get("trade_bids") or []:
            if not b["submitted"]:              # a bid that went out keeps its price until it is edited
                tradebid.reprice(p, b)
        if p.get("takeoff"):
            engine.compute(p)
    store.save_project(p)
    return jsonify(p)


@bp.put("/api/projects/<pid>/starter_prices")
@_alone
def starter_prices(pid):
    """Price this project with BidLine's starter prices of now, or with the ones from before it changed them; or put the notice away."""
    p, d = _project(pid, True), _body()
    if d.get("seen"):
        for x in [p, *(p.get("trade_bids") or [])]:
            x.pop("price_notice", None)
    if d.get("use") in ("old", "new"):
        p["info"]["starter_prices"] = d["use"]
        for b in p.get("trade_bids") or []:
            if not b["submitted"]:              # a bid that went out keeps its price until it is edited
                tradebid.reprice(p, b)
        if p.get("takeoff"):
            engine.compute(p)
        for x in [p, *(p.get("trade_bids") or [])]:
            x.pop("price_notice", None)         # the switch itself says what the total did
    store.save_project(p)
    return jsonify(p)


@bp.delete("/api/projects/<pid>/tradebids/<bid>")
@_alone
def delete(pid, bid):
    p = _project(pid, True)
    tradebid.remove(p, tradebid.find(p, bid))
    store.save_project(p)
    return jsonify(tradebid.view(p))


@bp.post("/api/projects/<pid>/tradebids/<bid>/submit")
@_alone
def submit(pid, bid):
    p = _project(pid, True)
    b = tradebid.submit(p, tradebid.find(p, bid))
    store.save_project(p)
    return jsonify(tradebid.detail(p, b))


@bp.get("/api/projects/<pid>/tradebids/<bid>/proposal.pdf")
def proposal(pid, bid):
    p = _project(pid)
    b = tradebid.find(p, bid)
    return send_file(io.BytesIO(tradebid.proposal(p, b)), mimetype="application/pdf", as_attachment=request.args.get("dl") == "1", download_name=_name(p, "Trade bid") + ".pdf")


@bp.get("/api/projects/<pid>/tradepackages/for/<tid>")
def contents(pid, tid):
    p = _project(pid)
    if not tradebid.trades.trade(tid):
        raise Stop("No such trade", 404)
    q = tradebid.quantities(p, tid)
    return jsonify({**tradebid.documents(p, tid), "quantities": q, "company": {k: store.get_company().get(k) for k in ("name", "contact", "email")}})


@bp.post("/api/projects/<pid>/tradepackages")
@_alone
def new_package(pid):
    p, d = _project(pid, True), _body()
    k = tradebid.new_package(p, d.get("trade"), d)
    store.save_project(p)
    return jsonify({"id": k["id"], **tradebid.view(p)})


@bp.get("/api/projects/<pid>/tradepackages/<kid>.zip")
def package_zip(pid, kid):
    p = _project(pid)
    k = tradebid.find_package(p, kid)
    return send_file(io.BytesIO(tradebid.package_zip(p, k)), mimetype="application/zip", as_attachment=True, download_name=_name(p, tradebid.trades.names()[k["trade"]] + " bid package") + ".zip")


@bp.delete("/api/projects/<pid>/tradepackages/<kid>")
@_alone
def delete_package(pid, kid):
    p = _project(pid, True)
    tradebid.find_package(p, kid)
    p["trade_packages"] = [x for x in p["trade_packages"] if x["id"] != kid]
    store.save_project(p)
    return jsonify(tradebid.view(p))


@bp.post("/api/projects/<pid>/tradepackages/return")
@_alone
def returned(pid):
    """A bid file that came back from a subcontractor."""
    p = _project(pid, True)
    f = request.files.get("file")
    raw = f.read(MAX_RETURN + 1) if f else request.get_data()[:MAX_RETURN + 1]
    if len(raw) > MAX_RETURN:
        raise Stop("That file is too large to be a BidLine bid file")
    k, r = tradebid.read_return(p, raw.decode("utf-8-sig", "replace"))
    store.save_project(p)
    return jsonify({**tradebid.view(p), "read": {"bidder": r["bidder"]["name"], "amount": r["amount"], "notes": r["notes"], "trade": tradebid.trades.names()[k["trade"]]}})
