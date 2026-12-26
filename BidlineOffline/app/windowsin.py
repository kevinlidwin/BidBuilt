"""The trade windows in the project's own estimate.

A window (tradebid.py) prices one trade on its own and changes nothing else. When the estimator is done with it, its lines can go
into the project's takeoff, so the project's total and the client's files hold them:
  * a line the window took from the drawings is in the takeoff already and stays there as it is. One it took from Finish the
    estimate goes in, since that page then leaves the trade alone;
  * every other ticked line goes in, marked with "window": the trade. Putting the window in again replaces them, and taking it out
    removes them. Nothing else in the takeoff is touched;
  * the lines of Finish the estimate for that trade are guesses from the floor area, and give way to the window.
A window on BidLine's prices with the usual markups goes in as plain lines, so the project prices them itself and the client's files
keep crews and hours. A window with typed prices, other markups or a lump sum goes in at what its lines come to in the bid."""
import datetime as dt

import billing
import finish
import submarkup
import trades


def _windows(p):
    return [b for b in p.get("trade_bids") or [] if b.get("window")]


def held(p):
    """The trades whose window is in the project's estimate."""
    return {x["window"] for x in p.get("takeoff") or [] if x.get("window")}


def _ready(p, b):
    """The window's lines that the takeoff does not hold on its own."""
    import tradebid
    own = [x for x in p.get("takeoff") or [] if x.get("trade_form") != finish.FORM and not x.get("window")]
    drawn = {q["key"] for q in tradebid.quantities({**p, "takeoff": own}, b["trade"])} if any(x["src"] == "drawings" for x in b["lines"]) else set()
    return [x for x in b["lines"] if x["on"] and float(x.get("qty") or 0) and not (x["src"] == "drawings" and x["key"] in drawn)]


def _marks(b):
    return tuple(round(float(b["markups"].get(k) or 0), 4) for k in ("tax", "cont", "overhead", "profit", "bond"))


def _stamp(p, b):
    """What the estimate took from a window: another stamp means it changed since."""
    return [[x["code"], x["desc"], x["qty"], x["mat_unit"], x["lab_unit"], x["eq_unit"]] for x in _ready(p, b)] + [list(_marks(b)), b.get("lump"), b.get("prices"), b.get("labor")]


def state(p):
    """{"in": [...], "out": [...], "changed": [...], "total"} for the board, or None when there is nothing to offer. "out" holds windows with a
    price that the estimate does not have yet, and "other" says that it prices the trade from other lines."""
    if p["info"].get("bid_trade") or p["info"].get("kind") != "building":
        return None
    names, have, took = trades.names(), held(p), p.get("windows_in") or {}
    rest = set(trades.line_trades(p).values()) if _windows(p) else set()
    row = lambda b: {"id": b["trade"], "name": names.get(b["trade"], b["trade"]), "total": b["totals"].get("total") or 0, "other": b["trade"] in rest}
    W = [b for b in _windows(p) if b["trade"] in have or ((b["totals"].get("total") or 0) and (_ready(p, b) or b.get("lump")))]
    if not W:
        return None
    return {"in": [row(b) for b in W if b["trade"] in have], "out": [row(b) for b in W if b["trade"] not in have],
            "changed": [row(b) for b in W if b["trade"] in have and took.get(b["trade"]) != _stamp(p, b)]}


def _lines(p, b):
    import engine
    import tradebid
    A, info, tid = engine.assemblies(), p["info"], b["trade"]
    general = tid.startswith("01")                                    # our own general conditions carry no subcontractor's markup
    plain = b["prices"] == "catalog" and not b.get("lump") and _marks(b) == (round(float(info.get("markup_tax") or 0), 4), 0.0, 10.0, 10.0, 0.0) \
        and b["labor"] == (info.get("labor") or "Open shop") and (general or submarkup.percent(info) == submarkup.DEFAULT and submarkup.subbed(info, tid))
    km, kl = tradebid._markup(b)
    if general and not b.get("lump"):
        km, kl = 1 + b["markups"]["tax"] / 100, 1.0
    whole = b["totals"].get("computed") or 0
    share = b["lump"] / whole if b.get("lump") and whole else 1.0
    tax, out = 1 + float(info.get("markup_tax") or 0) / 100, []
    day = dt.date.today().isoformat()
    for n, x in enumerate(_ready(p, b)):
        ln = {"id": f"TW-{tid}-{n}", "code": x["code"], "desc": x["desc"], "unit": x["unit"], "qty": x["qty"], "raw_qty": x["qty"], "method": "manual",
              "basis": f"From the trade window, {day}", "confidence": "high", "corr_factor": 1.0, "corr_n": 0, "alt": [], "mat_unit": 0.0, "lab_unit": 0.0,
              "trade": tid, "trade_form": f"window-{tid}", "window": tid}
        if x["src"] == "drawings":                                    # tradebid.quantities still finds it, as the window first read it
            ln["window_qty"] = x["qty_src"]
        typed = any(x.get(k) is not None for k in ("mat", "lab", "eq"))
        if x["code"] not in A or typed or not plain:
            mat, lab = x["mat_unit"] * km * share / tax, (x["lab_unit"] + x["eq_unit"]) * kl * share
            if x["code"] in A:
                ln.update(mat_own=mat, lab_own=lab)
            else:
                ln.update(mat_unit=mat, lab_unit=lab, price_override=True)
        out.append(ln)
    if b.get("lump") and not out:                                     # a lump sum with no items under it
        out.append({"id": f"TW-{tid}-0", "code": "OTHER", "desc": f"{trades.names().get(tid, tid)}, lump sum", "unit": "LS", "qty": 1, "raw_qty": 1, "method": "manual",
                    "basis": f"From the trade window, {day}", "confidence": "high", "corr_factor": 1.0, "corr_n": 0, "alt": [], "mat_unit": 0.0, "lab_unit": float(b["lump"]),
                    "price_override": True, "trade": tid, "trade_form": f"window-{tid}", "window": tid})
    return out


def _again(p):
    """Finish the estimate's own lines, worked out again: it leaves out the trades that a window holds."""
    if any(x.get("trade_form") == finish.FORM for x in p.get("takeoff") or []):
        s = p.get("finish") or {}
        finish.apply(p, {"kind": s.get("kind"), "base": s.get("base"), "typed": s.get("typed"), "lines": s.get("lines"), "left_out": s.get("left_out")})


def put(p, ids=None):
    """Put the windows of these trades in the project's estimate, or every one that has a price. Returns what the page says afterwards."""
    if state(p) is None:
        raise ValueError("No trade window has a price yet")
    said, done, stamps = [], [], []
    for b in _windows(p):
        tid = b["trade"]
        if ids is not None and tid not in ids or not (b["totals"].get("total") or 0):
            continue
        new = _lines(p, b)
        if not new:
            continue
        p["takeoff"] = [x for x in p.get("takeoff") or [] if x.get("window") != tid] + new
        stamps.append((tid, b))
        done.append(trades.names().get(tid, tid))
        drawn = sum(1 for x in b["lines"] if x["src"] == "drawings" and x["on"] and float(x.get("qty") or 0)) - sum(1 for x in new if "window_qty" in x)
        if drawn:
            said.append(f"{done[-1]}: {drawn} quantit{'ies' if drawn != 1 else 'y'} from the drawings {'are' if drawn != 1 else 'is'} in the takeoff already and stay{'' if drawn != 1 else 's'} at the takeoff's price.")
        left = [a for a in b["alternates"] if a.get("amount")]
        if left:
            said.append(f"{done[-1]}: its alternates stay in the window.")
    if not done:
        raise ValueError("No trade window has a price yet")
    _again(p)
    p.setdefault("windows_in", {}).update({tid: _stamp(p, b) for tid, b in stamps})
    return {"put": done, "said": said}


def take(p, ids=None):
    """Take the windows of these trades, or all of them, out of the project's estimate again. The windows keep everything."""
    gone = held(p) if ids is None else held(p) & set(ids)
    p["takeoff"] = [x for x in p.get("takeoff") or [] if x.get("window") not in gone or not x.get("window")]
    p["windows_in"] = {k: v for k, v in (p.get("windows_in") or {}).items() if k not in gone}
    _again(p)
    return {"out": [trades.names().get(t, t) for t in sorted(gone)]}


def checks(p):
    """[(level, message)] of the client package about windows the estimate lacks or that changed since."""
    s, out = state(p), []
    if not s:
        return out
    say = lambda L: ", ".join(f"{x['name']} ({billing.money(x['total'], False)})" for x in L)
    lone, other = [x for x in s["out"] if not x["other"]], [x for x in s["out"] if x["other"]]
    if lone:
        out.append(("fix", f"Priced in a trade window, but not in this estimate: {say(lone)}. Put them in on the Trade windows page."))
    if s["changed"]:
        out.append(("fix", f"Changed in the trade window since it went into this estimate: {say(s['changed'])}. Bring the estimate up to date on the Trade windows page."))
    if other:
        out.append(("look", f"This estimate prices these trades from its own lines, not from their windows: {say(other)}. The Trade windows page can put the windows in instead."))
    return out
