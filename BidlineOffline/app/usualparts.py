"""Usual parts of a building trade that a bid does not have yet, each with a suggested count.

The counts come from published estimates of public buildings (app/data/usual_parts.json, built by
packaging/trades/build_usual_parts.py). Buildings of the same type of construction and a quarter to four times the size are
used where there are any, else the middle of all of them, scaled by floor area (parts along the outside walls by its square root; the size of the electrical
service from the building nearest in size). Nothing is added by itself: the window lists the parts and the estimator adds
the ones that belong to the job.
"""
import math
import statistics

import publiccost
import store


def rounded(x, unit):
    """A count is at least 1; a length goes to the next 10 ft, a current to the next 100 A, air to the next 100 CFM."""
    step = {"LF": 10, "SF": 10, "KW": 10, "AMP": 100, "CFM": 100, "MBH": 100}.get(unit, 1)
    return int(max(step, math.ceil(x / step - 0.2) * step))


def counted(jobs, counts, ks, sf, power=1):
    """The middle of what these jobs had, brought to a building of sf square feet."""
    return statistics.median(counts[k] * (sf / jobs[k]["sf"]) ** power for k in ks)


def shown(jobs, counts, ks):
    return [{"name": jobs[k]["name"], "place": jobs[k]["place"], "sf": jobs[k]["sf"], "count": counts[k], "url": jobs[k]["url"]} for k in ks]


def source(jobs, ks):
    names = [f"the {jobs[k]['name']} in {jobs[k]['place']}" for k in ks]
    return "counted in " + (names[0] if len(names) == 1 else f"{len(names)} public buildings")


def missing(p, ty, t, b):
    """[{key, code, label, unit, qty, why, jobs}] for one trade's window."""
    D, sf = store.load_data("usual_parts.json"), publiccost.area(p)
    if not sf or ty not in D["types"]:
        return []
    drivers = {d["key"]: d for d in t["form"]["drivers"]}
    asm = {ln["qty"]: ln["asm"] for ln in t["form"]["lines"]}
    have = {}
    for x in b["lines"]:
        if x["on"]:
            have[x["code"]] = have.get(x["code"], 0) + x["qty"]
    out = []
    for r in D["parts"]:
        d = drivers.get(r["key"]) if r["trade"] == t["id"] else None
        if not d or (r.get("types") and ty not in r["types"]) or b["form"].get(r["key"]):
            continue
        code = d.get("asm") or next((a for q, a in asm.items() if r["key"] in q.replace("(", " ").replace(")", " ").split()), "")
        if have.get(code):
            continue
        ks = []
        if r.get("one"):
            qty, why = 1, "one for the building"
        elif r.get("same"):
            qty, why = math.ceil(have.get(r["same"], 0)), r["why"]
        else:
            near = [k for k in r["counts"] if ty in D["jobs"][k]["types"] and 0.25 <= sf / D["jobs"][k]["sf"] <= 4]
            ks = near or list(r["counts"])
            if d.get("unit") == "AMP":
                ks = [min(ks, key=lambda k: abs(math.log(D["jobs"][k]["sf"] / sf)))]
            n = counted(D["jobs"], r["counts"], ks, sf, 0.5 if r.get("edge") else 1)
            qty, why = (rounded(n, d.get("unit")) if n else 0), source(D["jobs"], ks)
        if qty:
            out.append({"key": r["key"], "code": code, "label": d["label"], "unit": d.get("unit") or "EA", "qty": qty, "why": why,
                        "jobs": shown(D["jobs"], r.get("counts"), ks)})
    return out
