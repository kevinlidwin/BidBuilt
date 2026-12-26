"""Labor hours that BidLine changed after estimates may already have used them (data/labor_revisions.json).

An estimate keeps its numbers until it is priced again. When that happens, the lines that moved because of the new hours
are listed on the project (or on the trade bid), old and new, so the change is never silent. A project can go back to the
old hours: info["labor_hours"] = "old". A price typed by the user is never touched.

Retaining wall and other geotechnical projects start on the old hours, so their bids do not drop unless the user asks for
the new ones (info["labor_hours"] = "new"). A subcontractor's own trade bid always starts on the new hours."""
import pricefix, store


def revision():
    return store.load_data("labor_revisions.json")


def items(info):
    """The changed items, with the hours this project would use as the new ones."""
    h = pricefix.hours(info)
    return {c: {**x, "new": h.get(c, x["new"])} for c, x in revision()["items"].items()}


def uses_old(info):
    v = info.get("labor_hours")
    if v in ("old", "new"):
        return v == "old"
    return store.is_geo(info.get("kind")) and not info.get("bid_trade")


def switch(info, use):
    """Put a project on the old or the new hours. The subcontractors' percent the user typed goes with the new ones: it is put
    aside while the project is on the old hours, which come with the old price, and is back when the project returns."""
    if use == "old" and not uses_old(info) and "markup_sub" in info:
        info["markup_sub_new"] = info.pop("markup_sub")
    if use == "new" and uses_old(info):
        kept = info.pop("markup_sub_new", None)
        if kept is not None and "markup_sub" not in info:
            info["markup_sub"] = kept
    info["labor_hours"] = use


def crews(assemblies, info):
    """The crews and hours a project prices with: the current ones, or the old hours (or old starter prices) where it asked for them."""
    assemblies = {**assemblies, **{c: {**assemblies[c], "hours": h} for c, h in pricefix.hours(info).items() if c in assemblies}}
    assemblies = {**assemblies, **{c: {**assemblies[c], "crew": w} for c, w in pricefix.crews(info).items() if c in assemblies}}
    if not uses_old(info):
        return assemblies
    return {**assemblies, **{c: {**assemblies[c], "hours": x["old"], "other": x.get("old_other", assemblies[c]["other"])} for c, x in revision()["items"].items() if c in assemblies}}


def old_unit(x, wages, equip):
    """What a unit's labor price was, from today's: wages follow the hours, equipment stays unless it changed as well."""
    return wages * x["old"] / x["new"] + (equip * x["old_other"] / x["other"] if "old_other" in x else equip)


def _was_old(code, was, now_old, now_new):
    """Whether a stored figure came from the old hours: it sits nearer to what they give."""
    return was is not None and abs(was - now_old) < abs(was - now_new)


class Watch:
    """Follows one pricing run of a project's takeoff and notes the lines that the new hours moved."""

    def __init__(self, p, pricer):
        self.p, self.rev, self.pricer = p, revision(), pricer
        t = p.get("totals") or {}       # unmarked: last priced before subcontractors' markup was carried, or on the old hours without it
        self.unmarked = bool(t) and ("sub" not in t or ("labor_rev" not in p and not t["sub"]))
        self.on = bool(p.get("totals")) and p.get("labor_rev") != self.rev["id"] and not uses_old(p["info"])
        self.units = p.get("unit_costs") or {}
        self.items = items(p["info"])
        self.rows, self.hit = [], None

    def before(self, it):
        x = self.items.get(it["code"]) if self.on else None
        self.hit = None
        if not x:
            return
        pf, was = self.pricer.pf, it.get("lab_hours")
        if was is None and it.get("lab_unit") is None and it["code"] in self.units:   # a line just rebuilt from the drawings
            new, eq = self.pricer.unit(it["code"], 0), self.pricer.equipment(it["code"])
            if _was_old(it["code"], self.units[it["code"]][1], old_unit(x, new - eq, eq), new):
                self.hit = x
        elif _was_old(it["code"], was, x["old"] * pf, x["new"] * pf):
            self.hit = x

    def after(self, it):
        if self.hit and it.get("lab_hours") is not None and float(it["qty"]):     # no hours: the user's own price stands
            self.rows.append(row(it["code"], it["desc"], it["unit"], float(it["qty"]), self.hit, self.pricer.unit(it["code"], 0), self.pricer.equipment(it["code"]), self.pricer.pf))

    def done(self, total, markup, subs=0.0, sub_pct=0.0):
        """total has the subcontractors' markup in it: subs, which contingency and the contractor's own markup go on too."""
        if uses_old(self.p["info"]):
            self.p.pop("labor_rev", None)       # going to the new hours later says what moved
            return
        self.p["labor_rev"] = self.rev["id"]
        added = subs if self.unmarked else 0.0
        if self.rows or added > 0.5:
            n = notice(self.rows, total, markup if self.unmarked else markup * (1 + sub_pct / 100))
            n["old_total"] = round(n["old_total"] - added * markup, 2)
            if added:
                n["sub"], n["sub_pct"] = round(added, 2), sub_pct
            self.p["hour_notice"] = n


def row(code, desc, unit, qty, x, new_unit, equip, pf):
    """One line that moved, old and new. Labor here includes its equipment."""
    return {"code": code, "desc": desc, "unit": unit, "qty": qty, "old_hours": float(f"{x['old'] * pf:.3g}"), "new_hours": float(f"{x['new'] * pf:.3g}"),
            "old_labor": round(qty * old_unit(x, new_unit - equip, equip), 2), "new_labor": round(qty * new_unit, 2)}


def notice(rows, total, markup):
    old, new = sum(r["old_labor"] for r in rows), sum(r["new_labor"] for r in rows)
    return {"rev": revision()["id"], "why": revision()["why"], "lines": rows, "old_labor": round(old, 2), "new_labor": round(new, 2),
            "old_total": round(total + (old - new) * markup, 2), "new_total": round(total, 2)}


# ------------------------------------------------------------------ trade bids
def remember(b):
    """Keep what a trade bid charged for these items before an edit rebuilds its lines."""
    if b.get("totals") and b.get("labor_rev") != revision()["id"]:
        b["labor_was"] = {x["code"]: x["lab_unit"] for x in b["lines"] if x["code"] in revision()["items"] and x.get("lab") is None and x.get("lab_unit")}


def bid_rows(b, priced, info):
    """The bid's lines that the new hours moved. priced: the same lines out of engine.compute."""
    was, changed, out = b.pop("labor_was", None) or {}, items(info), []
    fresh = b.get("labor_rev") == revision()["id"]
    b["labor_rev"] = revision()["id"]
    if fresh or uses_old(info) or b["prices"] != "catalog":
        return out
    for x, r in zip(b["lines"], priced):
        i, eq = changed.get(x["code"]), r.get("equip_unit") or 0.0
        wages = r["lab_unit"] - eq
        if i and x["on"] and x["qty"] and x["lab"] is None and r.get("lab_hours") and _was_old(x["code"], was.get(x["code"]), wages * i["old"] / i["new"], wages):
            out.append(row(x["code"], x["desc"], x["unit"], float(x["qty"]), i, r["lab_unit"], eq, r["lab_hours"] / i["new"]))
    return out


def shown(a, info):
    """An item's daily output and labor-hours as this project prices it."""
    x = revision()["items"].get(a["code"]) if uses_old(info) else None
    h = x["old"] if x else pricefix.hours(info).get(a["code"])
    return {"hours": round(h, 5), "output": round(a["daily_output"] * a["lab_hours"] / h, 4)} if h else {"hours": a.get("lab_hours"), "output": a.get("daily_output")}
