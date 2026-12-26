"""Schedules of your own for the building modeler.

BidLine makes one schedule per kind of object by itself, a row for every object. A schedule of your own starts from one of
those and says what to show: only one level, only types whose name holds some words, which columns, and whether every object
gets a row or the objects are counted together by type, by level or by both. It is kept in the model:

    model["lists"] = [{"id", "name", "kind": the kind of object,
                       "by": [] for a row per object, or ["type"], ["level"] or ["type", "level"],
                       "level": a level's id (only that level), "find": words the type has to hold,
                       "cols": the columns to show, by their headings (none = all of them)}]

tables() turns them into tables from the schedules that bim.schedules() already made, so the numbers are the same numbers."""
import re

MOST = 20
BY = ("type", "level")
_ID = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")


def clean(rows, kinds, levels, taken=()):
    """The schedules with every field checked. kinds: the kinds of object there are; levels: the level ids; taken: titles
    that BidLine's own schedules use, which a schedule of your own may not repeat."""
    out, names = [], {str(t).lower() for t in taken}
    for r in rows[:MOST] if isinstance(rows, list) else []:
        if not isinstance(r, dict) or r.get("kind") not in kinds or not _ID.match(str(r.get("id") or "")) or any(x["id"] == r["id"] for x in out):
            continue
        name = base = str(r.get("name") or "Schedule")[:60].strip() or "Schedule"
        n = 1
        while name.lower() in names:             # sheets find a schedule by its title, so every title is used once
            n += 1
            name = f"{base[:54]} ({n})"
        names.add(name.lower())
        o = {"id": str(r["id"]), "name": name, "kind": r["kind"], "by": [b for b in BY if b in (r.get("by") or [])]}
        if r.get("level") in levels:
            o["level"] = r["level"]
        if str(r.get("find") or "").strip():
            o["find"] = str(r["find"]).strip()[:40]
        cols = [str(c)[:40] for c in r.get("cols") or [] if isinstance(c, str)][:30] if isinstance(r.get("cols"), list) else []
        if cols:
            o["cols"] = list(dict.fromkeys(cols))
        out.append(o)
    return out


def _same(vals):
    got = {v for v in vals if v is not None}
    return next(iter(got)) if len(got) == 1 else None


def tables(model, scheds):
    """Every schedule of your own as a table: [{"id", "title", "kind", "head": the headings, "rows": [{"cells", "ids": the
    objects in the row}], "total": the cells of the last line, "note": what it leaves out}]. Lengths and areas are added up; a
    column that cannot be added up (a height, a width) shows its value where all the objects in a row share it."""
    lv = {l["id"]: l["name"] for l in model["levels"]}
    base = {s["kind"]: s for s in scheds}
    out = []
    for L in model.get("lists") or []:
        s = base.get(L["kind"])
        cols = s["cols"] if s else []
        pick = [j for j, c in enumerate(cols) if not L.get("cols") or c in L["cols"]]
        adds = [s["total"][j] is not None or all(r["vals"][j] is None for r in s["rows"]) for j in pick] if s else []
        rows = list(s["rows"]) if s else []
        said = []
        if L.get("level"):
            rows = [r for r in rows if r["level"] == lv.get(L["level"])]
            said.append(f"{lv.get(L['level'], 'one level')} only")
        if L.get("find"):
            words = L["find"].lower().split()
            rows = [r for r in rows if all(w in f"{r['type']} {r['mark']}".lower() for w in words)]
            said.append(f"types with \"{L['find']}\"")
        add = lambda got, j, yes: (round(sum(r["vals"][j] or 0 for r in got), 2) if any(r["vals"][j] is not None for r in got) else None) if yes else _same([r["vals"][j] for r in got])
        what = "Room" if L["kind"] == "room" else "Type"
        if L["by"]:
            head = [*([what] if "type" in L["by"] else []), *(["Level"] if "level" in L["by"] else []), "Count", *[cols[j] for j in pick]]
            groups = {}
            for r in rows:
                groups.setdefault(tuple(r[b] for b in L["by"]), []).append(r)
            order = {n: i for i, n in enumerate(lv.values())}
            rank = lambda key: tuple((0, order.get(x, 0), "") if b == "level" else (1, 0, str(x).lower()) for b, x in zip(L["by"], key))
            body = [{"cells": [*key, len(got), *[add(got, j, yes) for j, yes in zip(pick, adds)]], "ids": [r["id"] for r in got]} for key, got in sorted(groups.items(), key=lambda kv: rank(kv[0]))]
            total = ["Total", *([""] * (len(L["by"]) - 1)), len(rows), *[add(rows, j, True) if yes else None for j, yes in zip(pick, adds)]]
        else:
            head = ["Mark", what, "Level", *[cols[j] for j in pick]]
            body = [{"cells": [r["mark"], r["type"], r["level"], *[r["vals"][j] for j in pick]], "ids": [r["id"]]} for r in rows]
            total = ["Total", len(rows), "", *[add(rows, j, True) if yes else None for j, yes in zip(pick, adds)]]
        out.append({"id": L["id"], "title": L["name"], "kind": L["kind"], "head": head, "rows": body, "total": total, "note": ", ".join(said)})
    return out


def paper(model, scheds, num):
    """The same tables as (title, headings, rows) for the printed sheets, each closed by its total line. num: how a number prints."""
    show = lambda v: num(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else "" if v is None else str(v)
    return [(t["title"], t["head"], [[show(c) for c in r["cells"]] for r in t["rows"]] + [[show(c) for c in t["total"]]]) for t in tables(model, scheds)]


# ---------------------------------------------------------------- schedules of your own for an opened Revit or IFC file
REF_COLS = (("Length, ft", "length", True), ("Width, ft", "width", False), ("Height, ft", "height", False), ("Area, SF", "area", True), ("Volume, CF", "volume", True))


def ref_clean(rows, ref):
    """An opened file's schedules, every field checked: [{"id", "name", "kind": one of the file's kinds of object, "by",
    "level": one of the file's levels, "find"}]. They are kept beside the file in the project, not in the model."""
    kinds, levels = {e["kind"] for e in ref["els"]}, {l["id"] for l in ref["levels"]}
    out, names = [], set()
    for r in rows[:MOST] if isinstance(rows, list) else []:
        if not isinstance(r, dict) or r.get("kind") not in kinds or not _ID.match(str(r.get("id") or "")) or any(x["id"] == r["id"] for x in out):
            continue
        name = base = str(r.get("name") or "Schedule")[:60].strip() or "Schedule"
        n = 1
        while name.lower() in names:
            n += 1
            name = f"{base[:54]} ({n})"
        names.add(name.lower())
        o = {"id": str(r["id"]), "name": name, "kind": r["kind"], "by": [b for b in BY if b in (r.get("by") or [])]}
        if r.get("level") in levels:
            o["level"] = r["level"]
        if str(r.get("find") or "").strip():
            o["find"] = str(r["find"]).strip()[:40]
        out.append(o)
    return out


def ref_tables(ref, lists, skip=()):
    """An opened file's schedules of your own as tables, shaped like tables(). skip: the positions of objects that are part
    of the project's own model now. A column with nothing in it is left out; a row's "ids" are the objects' positions."""
    lv = {l["id"]: l["name"] for l in ref["levels"]}
    order = {n: i for i, n in enumerate(lv.values())}
    skip = set(skip)
    out = []
    for L in lists or []:
        rows = [(n, e) for n, e in enumerate(ref["els"]) if n not in skip and e["kind"] == L["kind"]]
        said = []
        if L.get("level"):
            rows = [(n, e) for n, e in rows if e.get("level") == L["level"]]
            said.append(f"{lv.get(L['level'], 'one level')} only")
        if L.get("find"):
            words = L["find"].lower().split()
            rows = [(n, e) for n, e in rows if all(w in f"{e.get('type') or ''} {e.get('name') or ''} {e.get('mat') or ''}".lower() for w in words)]
            said.append(f"types with \"{L['find']}\"")
        cols = [c for c in REF_COLS if any(e["q"].get(c[1]) for _, e in rows)]
        val = lambda e, k: round(e["q"][k], 2) if e["q"].get(k) else None
        add = lambda got, c: (round(sum(e["q"].get(c[1]) or 0 for _, e in got), 2) if any(e["q"].get(c[1]) for _, e in got) else None) if c[2] else _same([val(e, c[1]) for _, e in got])
        if L["by"]:
            head = [*(["Type"] if "type" in L["by"] else []), *(["Level"] if "level" in L["by"] else []), "Count", *[c[0] for c in cols]]
            key = lambda e: tuple((e.get("type") or "") if b == "type" else lv.get(e.get("level"), "") for b in L["by"])
            groups = {}
            for n, e in rows:
                groups.setdefault(key(e), []).append((n, e))
            rank = lambda k: tuple((0, order.get(x, len(order)), "") if b == "level" else (1, 0, str(x).lower()) for b, x in zip(L["by"], k))
            body = [{"cells": [*k, len(got), *[add(got, c) for c in cols]], "ids": [n for n, _ in got]} for k, got in sorted(groups.items(), key=lambda kv: rank(kv[0]))]
            total = ["Total", *([""] * (len(L["by"]) - 1)), len(rows), *[add(rows, c) if c[2] else None for c in cols]]
        else:
            mats = any(e.get("mat") for _, e in rows)
            head = ["Name", "Type", "Level", *(["Material"] if mats else []), *[c[0] for c in cols]]
            body = [{"cells": [e.get("name") or "", e.get("type") or "", lv.get(e.get("level"), ""), *([e.get("mat") or ""] if mats else []), *[val(e, c[1]) for c in cols]], "ids": [n]} for n, e in rows]
            total = ["Total", len(rows), "", *([""] if mats else []), *[add(rows, c) if c[2] else None for c in cols]]
        out.append({"id": L["id"], "title": L["name"], "kind": L["kind"], "head": head, "rows": body, "total": total, "note": ", ".join(said)})
    return out
