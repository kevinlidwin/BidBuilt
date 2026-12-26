"""Heating and cooling systems the HVAC window can be started with, next to the rooftop units its calculator begins with.

The counts come from published estimates of public buildings (app/data/hvac_systems.json, built by
packaging/trades/build_hvac_systems.py): per square foot of floor, and for boilers, chillers and heat pumps also by the
window's area per ton of cooling. Each system is shown with what it makes of this bid's price; nothing changes until the
estimator picks one.
"""
import math
import statistics

import publiccost
import store
import usualparts

TRADE, SHARE = "23-hvac", "other_pct"      # SHARE: the calculator's field that takes the rooftop units and split systems out


def _parts(D, s, ty, sf, ton, own_ton):
    """[(key, quantity, where it comes from, {job: count}, [jobs])] of one system for this building."""
    out, qty = [], {}
    for r in s["parts"]:
        ks = []
        if "flat" in r:
            q, why = r["flat"], "about the same in a building of any size"
        elif "each" in r:
            q, why = math.ceil(qty[r["of"]] / r["each"] - 0.2 if r["of"] else sf / r["each"] - 1e-9), r["why"]      # rounded like the part it follows
        else:
            own = [k for k in r["counts"] if ty in D["jobs"][k]["types"]]
            ks = own or list(r["counts"])
            # the jobs' own load stands for this type where one is of the type, else the load moves with the type's area per ton
            load = (own_ton if own else D["load"]) / ton if r.get("load") else 1
            q = usualparts.counted(D["jobs"], r["counts"], ks, sf) * load
            why = usualparts.source(D["jobs"], ks) + (", by the cooling load" if r.get("load") else "")
        key = r["key"]
        if "sizes" in r:
            key, q, why = _sized(r["sizes"], q, why)
        qty[key] = q
        out.append((key, q, why, r.get("counts", {}), ks))
    return out


def _sized(sizes, total, why):
    """Units of one size, the largest that still makes two, so one can fail or rest."""
    key = max((k for k in sizes if sizes[k] * 1.8 <= total), key=sizes.get, default=min(sizes, key=sizes.get))
    return key, max(2, math.ceil(total / sizes[key] - 0.2)), f"for about {round(total, -2):,.0f} MBH of heat, {why}"


def _keys(s):
    """Every field of the calculator that picking this system can fill."""
    return {k for r in s["parts"] for k in r.get("sizes", [r["key"]])}


def current(D, form):
    """The system this bid's calculator holds now."""
    for s in D["systems"]:
        if s["mark"] and all(form.get(k) for k in s["mark"]) and bool(form.get(SHARE)) != bool(s.get("keep")):
            return s["id"]
    return "rooftop"


def offered(p, ty, t, b):
    """{current: the system's name} when this window offers the choice, else None."""
    D = store.load_data("hvac_systems.json") if t["id"] == TRADE and publiccost.area(p) else None
    if not D or ty not in D["types"]:
        return None
    now = current(D, b["form"])
    return {"current": next(s["label"] for s in D["systems"] if s["id"] == now)}


def choices(p, ty, t, b, start, fill, prices):
    """{current, systems: [{id, label, what, total, psf, parts, share}], held, share} for the HVAC window, or None. fill(form) fills this bid's
    calculator in on a copy; prices() is then what those copies come to, in the same order."""
    if not offered(p, ty, t, b):
        return None
    D, sf = store.load_data("hvac_systems.json"), publiccost.area(p)
    drivers = {d["key"]: d for d in t["form"]["drivers"]}
    form, now = b["form"], current(D, b["form"])
    sf = form.get("area_sf") or sf
    own_ton = start.get("sf_per_ton") or drivers["sf_per_ton"]["default"]
    ton = form.get("sf_per_ton") or own_ton
    held = {k for s in D["systems"] if s["id"] == now for k in _keys(s)}
    rest = {k: v for k, v in form.items() if k not in held and k != SHARE}      # what the estimator typed apart from the system
    out = []
    for s in D["systems"]:
        parts, out_rooftop = [], bool(s["parts"]) and not s.get("keep")
        for key, q, why, counts, ks in _parts(D, s, ty, sf, ton, own_ton):
            if rest.get(key):
                continue
            unit = drivers[key].get("unit") or "EA"
            q = form.get(key) or 0 if s["id"] == now else usualparts.rounded(q, unit)
            parts.append({"key": key, "label": drivers[key]["label"], "unit": unit, "qty": q, "why": why, "jobs": usualparts.shown(D["jobs"], counts, ks)})
        fill({**rest, **{x["key"]: x["qty"] for x in parts}, **({SHARE: 100} if out_rooftop else {})})
        out.append({"id": s["id"], "label": s["label"], "what": s["what"], "parts": parts, "share": 100 if out_rooftop else 0})
    for x, total in zip(out, prices()):
        if x["id"] == now and form:
            total = b["totals"]["computed"]      # the bid itself; the others are priced side by side and can be a little off
        x.update(total=total, psf=round(total / sf, 2))
    return {"current": now, "held": sorted(held), "share": SHARE, "systems": out}
