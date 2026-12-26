"""Trade estimators: a form per trade package that turns a few drivers (lengths, areas, counts, densities) into priced
takeoff lines.

Each trade's form is in app/data/trades.json (built by packaging/trades/build_trade_data.py). A form line is an assembly
code and a quantity expression on the form's drivers, or a knowledge-library formula fed from the drivers. Applying a form
adds its lines to the project's takeoff (method "manual", so a re-read of the drawings keeps them) and replaces the lines
the same form added before. The engine then prices them like every other line: materials from the catalog, labor from
the crew hours at the project's open-shop or prevailing rates. Starter assemblies carry assumption prices until you put
in your own (per line here, or by importing your price records).
"""
import datetime as dt
import math
import re
from collections import defaultdict

import knowledge
import store

MAX_INPUT = 1e9


def trades():
    return store.load_data("trades.json")


def trade(tid):
    return next((t for t in trades() if t["id"] == tid), None)


def _num(v, default=0.0):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return float(default)
    if not math.isfinite(x):
        return float(default)
    return max(-MAX_INPUT, min(MAX_INPUT, x))


def values(t, inputs=None):
    """The form's driver values: its defaults, with what was typed in their place."""
    inputs = inputs or {}
    return {d["key"]: _num(inputs.get(d["key"], d["default"]), d["default"]) for d in t["form"]["drivers"]}


def _basis(t, ln, env, A):
    if ln.get("formula"):
        args = ", ".join(f"{k} = {knowledge.evaluate(e, env):g}" for k, e in ln["args"].items())
        b = f"{ln['formula_name']} ({ln['formula']}: {ln['formula_expr']}; {args})"
        if ln.get("scale"):
            b += f", then {ln['scale']}"
    else:
        b = ln["qty"]
    return f"{t['name']} form: {b}"


def evaluate(t, inputs=None, A=None):
    """The form's lines for these inputs: [{asm, desc, unit, qty, basis, formula}], leaving out lines that come to zero.
    Raises ValueError naming the line when an expression cannot be worked out (a division by zero, say)."""
    import engine
    A = A or engine.assemblies()
    env = values(t, inputs)
    out = []
    for i, ln in enumerate(t["form"]["lines"]):
        try:
            if ln.get("when") and not knowledge.evaluate(ln["when"], env):
                continue
            if ln.get("formula"):
                q = knowledge.evaluate(ln["formula_expr"], {k: knowledge.evaluate(e, env) for k, e in ln["args"].items()})
                if ln.get("scale"):
                    q = knowledge.evaluate(ln["scale"], {**env, "q": q})
            else:
                q = knowledge.evaluate(ln["qty"], env)
        except ZeroDivisionError:
            raise ValueError(f"{A[ln['asm']]['desc']}: a value it divides by is zero")
        except (ValueError, OverflowError) as e:
            raise ValueError(f"{A[ln['asm']]['desc']}: {e}")
        q = float(q)
        if not math.isfinite(q) or q <= 0:
            continue
        a = A[ln["asm"]]
        out.append({"n": i, "asm": ln["asm"], "desc": a["desc"], "unit": a["unit"], "qty": round(q, 4), "starter": bool(a.get("starter")),
                    "formula": ln.get("formula"), "basis": _basis(t, ln, env, A)})
    return out


def _clean_prices(prices, codes):
    out = {}
    for code, v in (prices or {}).items():
        if code not in codes or not isinstance(v, dict):
            continue
        own = {k: max(0.0, _num(v.get(k))) for k in ("mat", "lab") if v.get(k) not in (None, "")}
        if own:
            out[code] = own
    return out


def apply(p, tid, inputs=None, prices=None):
    """Put the form's lines in the project's takeoff in place of the ones this form added before. prices: {code: {mat, lab}}
    your own $ per unit for a line's material or labor, or both (the side you leave out keeps the catalog price and crew hours)."""
    t = trade(tid)
    if not t:
        raise KeyError(tid)
    import engine
    A = engine.assemblies()
    keys = {d["key"] for d in t["form"]["drivers"]}
    typed = {k: _num(v) for k, v in (inputs or {}).items() if k in keys}
    rows = evaluate(t, typed, A)
    pr = _clean_prices(prices, {r["asm"] for r in rows} | {ln["asm"] for ln in t["form"]["lines"]})
    lines = []
    for r in rows:
        ln = {"id": f"TR-{tid}-{r['n']}", "code": r["asm"], "desc": r["desc"], "unit": r["unit"], "qty": r["qty"], "raw_qty": r["qty"],
              "method": "manual", "basis": r["basis"], "confidence": "high", "corr_factor": 1.0, "corr_n": 0, "alt": [],
              "mat_unit": 0.0, "lab_unit": 0.0, "trade": tid, "trade_form": tid}
        for side in ("mat", "lab"):
            if pr.get(r["asm"], {}).get(side) is not None:
                ln[side + "_own"] = pr[r["asm"]][side]
        lines.append(ln)
    p["takeoff"] = [x for x in p.get("takeoff") or [] if x.get("trade_form") != tid] + lines
    p.setdefault("trade_forms", {})[tid] = {"inputs": typed, "prices": pr, "lines": len(lines),
                                             "updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
    return lines


def remove(p, tid):
    n = len(p.get("takeoff") or [])
    p["takeoff"] = [x for x in p.get("takeoff") or [] if x.get("trade_form") != tid]
    (p.get("trade_forms") or {}).pop(tid, None)
    return n - len(p["takeoff"])


def csi_index(T=None):
    """A function giving the trade of a MasterFormat number: the trade whose number prefix is the longest match
    (the same rule as the scope sheets), with the trade list read once."""
    pres = sorted(((pre, t["id"]) for t in (T or trades()) for pre in t["csi"]), key=lambda x: -len(x[0]))

    def of(csi):
        c = re.sub(r"\s+", " ", csi or "").strip()
        return next((tid for pre, tid in pres if c.startswith(pre)), None)
    return of


def names():
    return {t["id"]: t["name"] for t in trades()}


def trade_of_line(it, A, csi_trade):
    """The trade a takeoff line belongs to: the form that added it, else its assembly's trade, else its MasterFormat number."""
    if it.get("trade"):
        return it["trade"]
    a = A.get(it.get("code")) or {}
    return a.get("trade") or csi_trade(a.get("csi", "")) or "other"


def line_trades(p, A=None):
    """{takeoff line id: trade id} for the project's takeoff."""
    import engine
    A = A or engine.assemblies()
    of = csi_index()
    return {it["id"]: trade_of_line(it, A, of) for it in p.get("takeoff") or [] if it.get("id")}


def summary(p):
    """Material, labor, hours and total by trade for the priced takeoff, with how much still sits at starter prices."""
    import engine
    A = engine.assemblies()
    T = trades()
    names = {t["id"]: t["name"] for t in T}
    order = {t["id"]: i for i, t in enumerate(T)}
    of = csi_index(T)
    agg = defaultdict(lambda: {"material": 0.0, "labor": 0.0, "hours": 0.0, "total": 0.0, "lines": 0, "starter_total": 0.0})
    for it in p.get("takeoff") or []:
        tid = trade_of_line(it, A, of)
        q = float(it.get("qty") or 0)
        g = agg[tid]
        g["material"] += q * float(it.get("mat_unit") or 0)
        g["labor"] += q * float(it.get("lab_unit") or 0)
        g["hours"] += q * float(it.get("lab_hours") or 0)
        g["total"] += float(it.get("total") or 0)
        g["lines"] += 1
        if (A.get(it.get("code")) or {}).get("starter") and not it.get("price_override") and not it.get("wb_rates"):
            g["starter_total"] += q * ((float(it.get("mat_unit") or 0) if it.get("mat_own") is None else 0)
                                       + (float(it.get("lab_unit") or 0) if it.get("lab_own") is None else 0))
    tot = sum(g["total"] for g in agg.values()) or 1.0
    rows = [{"id": tid, "name": names.get(tid, "Other scope"), **{k: round(v, 2) for k, v in g.items()},
             "share": round(g["total"] / tot * 100, 1), "form": tid in (p.get("trade_forms") or {})}
            for tid, g in agg.items()]
    rows.sort(key=lambda r: order.get(r["id"], 999))
    return rows


def _ufgs_for(prefixes, limit=15):
    """UFGS master sections filed under the trade's MasterFormat numbers (the spec library's own index)."""
    try:
        import ufgs
        if not ufgs.available():
            return []
        secs = ufgs._sections()[1]
    except Exception:
        return []
    out = [{"number": x["number"], "title": x["title"]} for x in secs if any(x["number"].startswith(pre) for pre in prefixes)]
    return sorted(out, key=lambda x: x["number"])[:limit]


def catalog_view():
    """The trades with their forms and checklists, for the Trades screen."""
    import engine
    A = engine.assemblies()
    out = []
    for t in trades():
        lines = []
        for ln in t["form"]["lines"]:
            a = A[ln["asm"]]
            lines.append({**ln, "desc": a["desc"], "unit": a["unit"], "csi": a["csi"], "starter": bool(a.get("starter"))})
        out.append({**t, "form": {"drivers": t["form"]["drivers"], "lines": lines}, "ufgs": _ufgs_for(t["csi"])})
    return out
