"""Starter prices that BidLine changed after estimates may already have used them (data/price_revisions.json).

An estimate keeps its numbers until it is priced again. The lines that moved are then listed on the project or the trade bid,
old and new, and the project can go back: info["starter_prices"] = "old". A price typed by the user, or a material the user
has price records for, is never touched. The labor hours corrected the same day have their own switch (hourfix.py)."""
import store


def revision():
    return store.load_data("price_revisions.json")


def uses_old(info):
    return info.get("starter_prices") == "old"


def hours(info):
    """The labor hours to use in place of the current ones: none, unless the project went back to the old prices."""
    return {c: x["old_hours"] for c, x in revision()["items"].items() if "hours" in x} if uses_old(info) else {}


def crews(info):
    """The crews to use in place of the current ones, for an item whose wage changed and not its hours."""
    return {c: x["old_crew"] for c, x in revision()["items"].items() if "old_crew" in x} if uses_old(info) else {}


def _nearer(was, old, new):
    return was is not None and abs(was - old) < abs(was - new)


def moved(code, was, now, hours_now=None, hours_was=None):
    """Whether a line priced at was = (material, labor) came from the old price, now being (material, labor)."""
    x = revision()["items"].get(code)
    if not x:
        return False
    if "old_crew" in x:
        return _nearer(was[1], now[1] * x["old_wages"], now[1])
    if "hours" in x:
        if hours_was is not None and hours_now:
            return _nearer(hours_was, hours_now * x["old_hours"] / x["hours"], hours_now)
        return _nearer(was[1], now[1] * x["old_hours"] / x["hours"], now[1])
    m = next(m for m in store.load_data("materials.json") if m["key"] == x["material"])
    return _nearer(was[0], now[0] * m["model_cost"] / m["unit_cost"], now[0])


def row(x, was, now):
    """One line that moved: its price per unit, material and labor together, before and now."""
    old, new = round(was[0] + was[1], 2), round(now[0] + now[1], 2)
    q = float(x["qty"])
    return {"code": x["code"], "desc": x["desc"], "unit": x["unit"], "qty": q, "old_unit": old, "new_unit": new, "old": round(q * old, 2), "new": round(q * new, 2),
            "mat": round(q * (now[0] - was[0]), 2), "lab": round(q * (now[1] - was[1]), 2)}


def notice(rows, total, added):
    """added: what the change put on the total, markups included."""
    return {"rev": revision()["id"], "why": revision()["why"], "lines": rows, "old_total": round(total - added, 2), "new_total": round(total, 2)}


class Watch:
    """Follows one pricing run of a project's takeoff and notes the lines that the new prices moved."""

    def __init__(self, p):
        self.p, self.rows = p, []
        self.on = bool(p.get("totals")) and p.get("price_rev") != revision()["id"] and not uses_old(p["info"])
        self.was = {id(t): (t.get("mat_unit"), t.get("lab_unit"), t.get("lab_hours")) for t in p.get("takeoff") or []} if self.on else {}
        self.units = p.get("unit_costs") or {}

    def after(self, it):
        if not self.on or it["code"] not in revision()["items"] or it.get("lab_hours") is None or it.get("mat_own") is not None or not float(it["qty"]):
            return                                          # no hours: the user's own price stands
        m, l, h = self.was.get(id(it)) or (None, None, None)
        if m is None or l is None:                          # a line just rebuilt from the drawings
            m, l = (self.units.get(it["code"]) or [None, None])[:2]
        now = (it["mat_unit"], it["lab_unit"])
        if m is not None and l is not None and moved(it["code"], (m, l), now, it["lab_hours"], h):
            self.rows.append({**row(it, (m, l), now), "_sub": it.get("subbed") or [0, 0]})

    def done(self, total, markup, tax=0.0, sub_pct=0.0):
        """markup: what a dollar of direct cost becomes in the total. tax: sales tax on materials, as a share."""
        if uses_old(self.p["info"]):
            self.p.pop("price_rev", None)
            return
        self.p["price_rev"] = revision()["id"]
        if self.rows:
            added = 0.0
            for r in self.rows:
                s = r.pop("_sub")
                added += r["mat"] * (1 + tax) * (1 + s[0] * sub_pct / 100) + r["lab"] * (1 + s[1] * sub_pct / 100)
            self.p["price_notice"] = notice(self.rows, total, added * markup)


# ------------------------------------------------------------------ trade bids
def remember(b):
    """Keep what a trade bid charged for these items before an edit rebuilds its lines."""
    if b.get("totals") and b.get("price_rev") != revision()["id"]:
        b["price_was"] = {x["code"]: [x["mat_unit"], round(x["lab_unit"] + (x.get("eq_unit") or 0), 2)] for x in b["lines"]
                          if x["code"] in revision()["items"] and x.get("mat") is None and x.get("lab") is None and x.get("lab_unit")}


def bid_rows(b, priced, info):
    """The bid's lines that the new prices moved. priced: the same lines out of engine.compute."""
    was, out = b.pop("price_was", None) or {}, []
    fresh = b.get("price_rev") == revision()["id"]
    if uses_old(info):
        b.pop("price_rev", None)
        return out
    b["price_rev"] = revision()["id"]
    if fresh or b["prices"] != "catalog":
        return out
    for x, r in zip(b["lines"], priced):
        w, now = was.get(x["code"]), (r["mat_unit"], r["lab_unit"])
        if w and x["on"] and x["qty"] and x["mat"] is None and x["lab"] is None and moved(x["code"], w, now):
            out.append(row(x, w, now))
    return out
