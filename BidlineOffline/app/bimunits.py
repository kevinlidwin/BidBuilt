"""Rooms that repeat: a unit is a set of rooms, such as an apartment, that stands in the model more than once.

The model holds "units": [{"id", "name", "copies": [{"id", "no"}]}]. Every object of a copy carries "u" (the copy's id) and "uk"
(which piece of the unit it is, the same in every copy). The objects themselves are ordinary objects, so quantities, prices and
drawings need to know nothing of units; the window (static/modeler/units.js) places copies and carries a change to the others."""
import re

import bimgeom as G

_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,40}$")


def clean(units, els):
    """The units with every field checked. A copy that has no room left is dropped, and objects forget a copy that is gone."""
    rooms = {e["u"] for e in els if e.get("u") and e["kind"] == "room"}
    out, had = [], set()
    for u in units[:200] if isinstance(units, list) else []:
        if not isinstance(u, dict) or not _ID.match(str(u.get("id") or "")) or any(x["id"] == u["id"] for x in out):
            continue
        copies = []
        for c in u.get("copies") or []:
            i = str(c.get("id") or "") if isinstance(c, dict) else ""
            if i in rooms and i not in had:
                had.add(i)
                copies.append({"id": i, "no": str(c.get("no") or "")[:12]})
        if copies:
            out.append({"id": str(u["id"]), "name": str(u.get("name") or "Unit")[:60].strip() or "Unit", "copies": copies})
    for e in els:
        if "u" in e and e["u"] not in had:
            e.pop("u"), e.pop("uk", None)
    return out


def mark(e, o):
    """Which copy of a unit an object belongs to, taken over from a model being cleaned."""
    if e.get("u") and e.get("uk") and _ID.match(str(e["u"])) and _ID.match(str(e["uk"])):
        o["u"], o["uk"] = str(e["u"]), str(e["uk"])


def rooms(model):
    """{room id: its number inside its copy}: the same room has the same last figure in every copy."""
    no = {c["id"]: c["no"] for u in model.get("units") or [] for c in u["copies"] if c["no"]}
    if not no:
        return {}
    of, keys = {c["id"]: u["id"] for u in model["units"] for c in u["copies"]}, {}
    mine = [e for e in model["els"] if e["kind"] == "room" and e.get("u") in no]
    for e in mine:
        keys.setdefault(of[e["u"]], set()).add(e["uk"])
    order = {u: {k: n for n, k in enumerate(sorted(ks, key=lambda k: (len(k), k)), 1)} for u, ks in keys.items()}
    return {e["id"]: no[e["u"]] if len(order[of[e["u"]]]) == 1 else f"{no[e['u']]}-{order[of[e['u']]][e['uk']]}" for e in mine}      # a unit of one room is that room


def schedule(model, sol):
    """One row per copy, sorted by its number: [number, unit, level, rooms, doors, net SF]. None without units."""
    if not model.get("units"):
        return None
    lv = {l["id"]: l["name"] for l in model["levels"]}
    rows = []
    for u in model["units"]:
        for c in u["copies"]:
            mine = [e for e in model["els"] if e.get("u") == c["id"] and e["id"] in sol["els"]]
            rooms = [e for e in mine if e["kind"] == "room"]
            if rooms:
                rows.append({"id": rooms[0]["id"], "mark": c["no"], "type": u["name"], "level": lv.get(rooms[0]["level"], ""),
                             "vals": [len(rooms), sum(e["kind"] == "door" for e in mine), round(sum(sol["els"][e["id"]]["q"].get("area") or 0 for e in rooms), 2)]})
    rows.sort(key=lambda r: (int(re.sub(r"\D", "", r["mark"]) or 0), r["mark"]))
    return {"kind": "unit", "title": "Units", "cols": ["Rooms", "Doors", "Net SF"], "fin": [], "rows": rows, "total": [round(sum(r["vals"][j] for r in rows), 2) for j in range(3)]} if rows else None


def tags(model, sol):
    """Where each copy's number stands on the plan: beside its entrance on the outside, or in the middle when nothing leads out.
    [{"u", "no", "name", "level", "p"}]"""
    if not model.get("units"):
        return []
    out = []
    of = {}
    walls = [(r["level"], r["plan"]["poly"]) for r in sol["els"].values() if r["kind"] == "wall" and (r.get("plan") or {}).get("poly")]

    def free(p, level):                         # nothing under the number: no other one, no wall
        return not any(t["level"] == level and abs(t["p"][0] - p[0]) < 2.8 and abs(t["p"][1] - p[1]) < 1.6 for t in out) and not any(
            l == level and G.inside((p[0] + a, p[1] + b), P) for l, P in walls for a in (-1.2, -.6, 0, .6, 1.2) for b in (-.5, 0, .5))
    for e in model["els"]:
        if e.get("u") and e["id"] in sol["els"]:
            of.setdefault(e["u"], []).append((e, sol["els"][e["id"]]))
    for u in model["units"]:
        for c in u["copies"]:
            mine = of.get(c["id"], [])
            rooms = [r["plan"]["poly"] for e, r in mine if e["kind"] == "room" and (r.get("plan") or {}).get("poly")]
            if not rooms or not c["no"] or len(rooms) == 1:              # the number of a single room stands in the room
                continue
            at, level = None, next(r["level"] for e, r in mine if e["kind"] == "room")
            for e, r in mine:
                if e["kind"] != "door":
                    continue
                (x, y), (ux, uy), w, off = r["plan"]["c"], r["plan"]["u"], r["plan"]["w"], r["plan"]["t"] / 2
                inn = [any(G.inside((x - s * uy * (off + .5), y + s * ux * (off + .5)), P) for P in rooms) for s in (1, -1)]
                if inn[0] != inn[1]:
                    s = -1 if inn[0] else 1
                    # past the jamb the leaf does not swing over
                    side = -1 if e.get("flip", 0) & 2 else 1
                    spots = [[x + k * ux * (w / 2 + 1.4) - s * uy * (off + d), y + k * uy * (w / 2 + 1.4) + s * ux * (off + d)] for d in (1.1, 2.8) for k in (side, -side)]
                    at = next((p for p in spots if free(p, level)), spots[0])
                    break
            if at is None:
                xs, ys = [p[0] for P in rooms for p in P], [p[1] for P in rooms for p in P]
                at = [(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2]
            out.append({"u": c["id"], "no": c["no"], "name": u["name"], "level": level, "p": [round(v, 3) for v in at]})
    return out
