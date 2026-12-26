"""Sheets laid out by hand in the building model. BidLine makes a sheet for every plan and section by itself; these are extra
sheets on which the user puts the views they choose, where they choose, each at its own scale. They live in model["layouts"]:
  {"id", "name", "views": [{"kind": "plan", "ref": level id}, {"kind": "cut", "ref": id of a section line},
                           {"kind": "detail", "ref": id of an enlarged detail} or {"kind": "table", "ref": title of a schedule},
                           "x", "y": where its top left corner stands, 0 to 1 across and down the sheet's drawing area,
                           "scale": inches on paper for one foot (plans and sections; a detail keeps its own scale),
                           "size": the lettering of a schedule, 1 for the usual size}]}
"""
import re

import bim

_ID = re.compile(r"^[\w.:-]{1,60}$")
SCALES = (1 / 4, 3 / 16, 1 / 8, 3 / 32, 1 / 16, 1 / 32, 1 / 64)
MOST, EACH = 40, 12
SIZES = (1.0, .8, .65)       # lettering of a schedule on a sheet, against the usual size
ROWS = 60           # a schedule on a sheet of your own shows this many rows; a longer one goes on in parts ("part": 2, 3, ...)
PARTS = 20          # at most this many parts of one schedule
EDGE = 5.0          # ft of room kept around a plan
AREA = (1136, 618)  # the drawing area of a tabloid sheet in points, which the window lays views out on


PICTURE = 454.0     # a 3D picture at size 1 is this wide on the sheet, in points (0.4 of the drawing area)
PIC_SIZES = (.5, .75, 1.0, 1.5, 2.0, 2.5)


def clean(rows, levels, cuts, details=(), pictures=()):
    """The sheets with every field checked. A view whose level, section line, detail or picture is gone goes with it."""
    known = {"plan": levels, "cut": cuts, "detail": details, "picture": pictures}
    out, ids = [], set()
    for r in rows[:MOST] if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        i = str(r.get("id") or "")
        if not _ID.match(i) or i in ids:
            raise bim.ModelError("A sheet repeats an id.")
        ids.add(i)
        views = []
        for v in (r.get("views") or [])[:EACH] if isinstance(r.get("views"), list) else []:
            if not isinstance(v, dict) or v.get("kind") not in ("plan", "cut", "detail", "table", "picture") or (str(v.get("ref")) not in known[v["kind"]] if v["kind"] != "table" else not 0 < len(str(v.get("ref") or "")) <= 80):
                continue
            s = v.get("scale")
            if v["kind"] == "picture":
                z = v.get("size")
                views.append({"kind": "picture", "ref": str(v["ref"]), "x": min(1.0, max(0.0, bim._f(v.get("x") or 0, "A view's place", -10, 10))), "y": min(1.0, max(0.0, bim._f(v.get("y") or 0, "A view's place", -10, 10))),
                              "size": min(PIC_SIZES, key=lambda x: abs(x - z)) if isinstance(z, (int, float)) and z > 0 else 1.0})
                continue
            if v["kind"] in ("detail", "table"):
                z = v.get("size")
                views.append({"kind": v["kind"], "ref": str(v["ref"]), "x": min(1.0, max(0.0, bim._f(v.get("x") or 0, "A view's place", -10, 10))), "y": min(1.0, max(0.0, bim._f(v.get("y") or 0, "A view's place", -10, 10))),
                              **({"size": min(SIZES, key=lambda x: abs(x - z)) if isinstance(z, (int, float)) and z > 0 else 1.0} if v["kind"] == "table" else {}),
                              **({"part": int(v["part"])} if v["kind"] == "table" and isinstance(v.get("part"), int) and not isinstance(v.get("part"), bool) and 1 < v["part"] <= PARTS else {})})
                continue
            views.append({"kind": v["kind"], "ref": str(v["ref"]), "x": min(1.0, max(0.0, bim._f(v.get("x") or 0, "A view's place", -10, 10))),
                          "y": min(1.0, max(0.0, bim._f(v.get("y") or 0, "A view's place", -10, 10))),
                          "scale": min(SCALES, key=lambda x: abs(x - s)) if isinstance(s, (int, float)) and s > 0 else 1 / 8})
        out.append({"id": i, "name": str(r.get("name") or "Sheet")[:60].strip() or "Sheet", "views": views})
    return out


def plan_box(m, sol, lv, skip=()):
    """The part of the plan a level's objects and marks take up, in feet: (x0, y0, x1, y1), or None for an empty level."""
    pts = [p for i, r in sol["els"].items() if i not in skip and r.get("plan") and lv["id"] in (r.get("on") or [r["level"]]) and r.get("ph") != "demo" and r["kind"] != "item"
           for p in r["plan"].get("poly") or r["plan"].get("path") or []]
    if not pts:
        return None
    for a in bim.annotations(m, sol, lv["id"]):
        pts += [a["p"]] if a["kind"] == "note" else [q for r in a["rows"] for q in (r["a"], r["b"])]
    return (min(p[0] for p in pts) - EDGE, min(p[1] for p in pts) - EDGE, max(p[0] for p in pts) + EDGE, max(p[1] for p in pts) + EDGE)


def cut_box(v):
    """The part of a section or elevation that is drawn, in feet along it and up."""
    u0, z0, u1, z1 = v["box"]
    more = [q for a in v.get("notes") or [] for q in ([a["p"]] if a["kind"] == "note" else [q for r in a["rows"] for q in (r["a"], r["b"])])]
    return (min([u0] + [q[0] for q in more]) - 3, min([z0] + [q[1] for q in more]) - 2, max([u1] + [q[0] for q in more]) + 3, max([z1] + [q[1] for q in more]) + 3)


def table_parts(tab):
    """A schedule longer than a sheet holds goes on in parts: [(first row, rows, whether the total closes it)] with rows counted
    from 0 and the total line left out of the count."""
    rows = tab[2]
    total = bool(rows) and str(rows[-1][0]) == "Total"
    body = len(rows) - total
    if len(rows) <= ROWS:
        return [(0, body, total)]
    cuts = list(range(0, body, ROWS))[:PARTS]
    if total and body - cuts[-1] == ROWS and len(cuts) < PARTS:       # no room left for the total: it goes on a part of its own
        cuts.append(body)
    return [(a, min(ROWS, body - a), total and i == len(cuts) - 1 and a + ROWS - 1 >= body) for i, a in enumerate(cuts)]


def table_size(tab, k=1.0, part=1):
    """How wide each column of a schedule is and the size of one part of it, in points at lettering k: (column edges, width,
    height, rows shown). The columns are as wide in every part, so the parts line up."""
    title, cols, rows = tab
    wide = [min(46, max(6, max([len(str(c))] + [len(str(r[j])) for r in rows]))) for j, c in enumerate(cols)]
    W = min(AREA[0], sum(wide) * 5.4) * k
    X = [0.0]
    for w in wide:
        X.append(X[-1] + W * w / sum(wide))
    P = table_parts(tab)
    a, n, total = P[min(max(part, 1), len(P)) - 1]
    n += total
    return X, W, (22 + 14 + 13 * n + (12 if len(P) > 1 else 0) + 4) * k, n


def table_draw(pg, tab, k, ink, line, soft, part=1):
    """One schedule, or one part of a long one, drawn from the top left corner of pg."""
    title, cols, rows = tab
    X, W, H, n = table_size(tab, k, part)
    P = table_parts(tab)
    part = min(max(part, 1), len(P))
    a, b, total = P[part - 1]
    room = lambda j: max(4, int((X[j + 1] - X[j]) / (4.35 * k)))
    pg.insert_text((0, 12 * k), title + (f", part {part} of {len(P)}" if len(P) > 1 else ""), fontsize=11 * k, fontname="hebo", color=ink)
    y = 22 * k
    pg.draw_rect((0, y - 1 * k, W, y + 13 * k), fill=(.93, .95, .96), color=None)
    for j, c in enumerate(cols):
        pg.insert_text((X[j] + 3 * k, y + 9 * k), str(c)[:room(j)], fontsize=8 * k, fontname="hebo", color=ink)
    y += 14 * k
    for r in rows[a:a + b] + (rows[-1:] if total else []):
        for j, v in enumerate(r):
            pg.insert_text((X[j] + 3 * k, y + 9 * k), str(v)[:room(j)], fontsize=8 * k, fontname="hebo" if str(r[0]) == "Total" else "helv", color=ink)
        pg.draw_line((0, y + 12.5 * k), (W, y + 12.5 * k), color=line, width=.4 * k)
        y += 13 * k
    if len(P) > 1:
        body = len(rows) - (str(rows[-1][0]) == "Total")
        last = "This is the last part." if part == len(P) else f"Rows {a + b + 1} to {body}" + (" and the total are" if str(rows[-1][0]) == "Total" else " are") + (f" in part {part + 1}." if part + 1 == len(P) else f" in parts {part + 1} to {len(P)}.")
        pg.insert_text((0, y + 9 * k), f"Rows {a + 1} to {a + b} of {body}. {last}", fontsize=7 * k, fontname="helv", color=soft)


def picture_size(x, size=1.0, k=1.0):
    """A kept 3D picture's width and height on the sheet in points, with the line of its name under it."""
    return PICTURE * size * k, (PICTURE * size * x["h"] / x["w"] + 14) * k


def choices(m, sol, seen, skip=(), tables=(), details=()):
    """The views that can go on a sheet: [{"kind", "ref", "name", "w", "h"}] with the size in feet for plans and sections, and
    "pw", "ph" in points on the sheet for details (given as (detail, width, height)) and schedules (title, columns, rows)."""
    import bimcut
    out = []
    for d, w, h in details:
        out.append({"kind": "detail", "ref": d["id"], "name": f"Detail {d['no']}" + (f": {d['title']}" if d.get("title") else ""), "pw": round(w, 1), "ph": round(h, 1)})
    for t in tables:
        _, w, h, _ = table_size(t)
        P = table_parts(t)
        out.append({"kind": "table", "ref": t[0], "name": t[0], "pw": round(w, 1), "ph": round(h, 1),
                    **({"parts": [{"rows": [a + 1, a + b], "ph": round(table_size(t, 1.0, i)[2], 1)} for i, (a, b, _) in enumerate(P, 1)]} if len(P) > 1 else {})})
    for x in m.get("pictures") or []:
        w, h = picture_size(x)
        out.append({"kind": "picture", "ref": x["id"], "name": x["name"], "pw": round(w, 1), "ph": round(h, 1), "foot": 14})
    for lv in m["levels"]:
        b = plan_box(m, sol, lv, skip)
        if b:
            out.append({"kind": "plan", "ref": lv["id"], "name": f"{lv['name']} plan", "w": round(b[2] - b[0], 2), "h": round(b[3] - b[1], 2)})
    for c in m.get("cuts") or []:
        if c["id"] in seen and seen[c["id"]][1]["els"]:
            b = cut_box(seen[c["id"]][1])
            out.append({"kind": "cut", "ref": c["id"], "name": bimcut.title(c, seen[c["id"]][1]), "w": round(b[2] - b[0], 2), "h": round(b[3] - b[1], 2)})
    return out


def pages(B, doc, size, no, project, m, sol, plan, seen, skip=(), detail=None, picture=None):
    """Draws the sheets laid out by hand. plan: the function that draws one level's plan onto a page; seen: {id of a section
    line: (line, its view)}; detail: the function that draws one enlarged detail as a page of its own. Returns the number of
    the last sheet."""
    import pymupdf
    import bimcut
    LV = {l["id"]: l for l in m["levels"]}
    label = dict(B.SCALES)
    for s in m.get("layouts") or []:
        no += 1
        scales = {v["scale"] for v in s["views"] if "scale" in v}
        tabs = {t[0]: t for t in B.schedule_tables(m, sol, True)} if any(v["kind"] == "table" for v in s["views"]) else {}
        dets = {d["id"]: d for d in m.get("details") or []}
        pg, area, k = B._sheet(doc, size, s["name"], no, 0, project, "as noted" if len(scales) > 1 or any(v["kind"] == "detail" for v in s["views"]) else label.get(next(iter(scales))) if scales else "")
        for n, v in enumerate(s["views"], 1):
            x0, y0 = area[0] + v["x"] * (area[2] - area[0]), area[1] + v["y"] * (area[3] - area[1])
            if v["kind"] == "picture":           # a 3D picture kept from the window: picture(id) gives its bytes
                x = next((x for x in m.get("pictures") or [] if x["id"] == v["ref"]), None)
                if not x:
                    continue
                w, h = picture_size(x, v.get("size", 1.0), k)
                box = pymupdf.Rect(x0, y0, x0 + w, y0 + h - 14 * k)
                data = picture(x["id"]) if picture else None
                try:
                    if not data:
                        raise ValueError("no picture")
                    pg.insert_image(box, stream=data, keep_proportion=True)
                except Exception:
                    pg.draw_rect(box, color=B.LINE, width=.5 * k)
                    B._text_mid(pg, ((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2), "The picture's file is missing. Keep the picture again.", 8 * k, B.SOFT)
                pg.insert_text((x0, y0 + h - 3 * k), f"{n}  {x['name']}", fontsize=9 * k, fontname="hebo", color=B.INK)
                continue
            if v["kind"] == "table":
                if v["ref"] not in tabs:
                    continue
                kk = v.get("size", 1.0) * k
                if v.get("part", 1) > len(table_parts(tabs[v["ref"]])):      # the schedule got shorter: this part is gone
                    continue
                _, w, h, _ = table_size(tabs[v["ref"]], kk, v.get("part", 1))
                w = max(w, 290 * kk if len(table_parts(tabs[v["ref"]])) > 1 else 0, pymupdf.get_text_length(v["ref"] + ", part 10 of 10", "hebo", 11 * kk))   # a narrow schedule keeps its whole title and note
                part = pymupdf.open()
                table_draw(part.new_page(width=w + 2, height=h + 2), tabs[v["ref"]], kk, B.INK, B.LINE, B.SOFT, v.get("part", 1))
                pg.show_pdf_page(pymupdf.Rect(x0, y0, x0 + w + 2, y0 + h + 2), part, 0)
                part.close()
                continue
            if v["kind"] == "detail":
                d = dets.get(v["ref"])
                if not d or not detail or d.get("cut") and d["cut"] not in seen:
                    continue
                part, _, (w, h) = detail(d)
                pg.show_pdf_page(pymupdf.Rect(x0, y0, x0 + w, y0 + h), part, 0)
                part.close()
                continue
            p = v["scale"] * 72
            if v["kind"] == "plan":
                lv = LV[v["ref"]]
                b = plan_box(m, sol, lv, skip)
                name = f"{lv['name']} plan"
            else:
                if v["ref"] not in seen or not seen[v["ref"]][1]["els"]:
                    continue
                c, view = seen[v["ref"]]
                b = cut_box(view)
                name = bimcut.title(c, view)
            if not b:
                continue
            w, h = (b[2] - b[0]) * p, (b[3] - b[1]) * p
            part = pymupdf.open()               # drawn on a page of its own size, then set on the sheet
            one = part.new_page(width=w, height=h)
            X = lambda q, b=b, p=p: ((q[0] - b[0]) * p, (b[3] - q[1]) * p)
            if v["kind"] == "plan":
                plan(lv, False, (one, p, X))
            else:
                B._cut_draw(one, view, X, p, k, [l for l in view["levels"] if b[1] < l["z"] < b[3]], b[0], b[1], b[2], b[3], box=True)
            pg.show_pdf_page(pymupdf.Rect(x0, y0, x0 + w, y0 + h), part, 0)
            part.close()
            c0 = (x0 + 11 * k, y0 + h + 15 * k)
            pg.draw_circle(c0, 9 * k, color=B.INK, width=1 * k)
            B._text_mid(pg, c0, str(n), 8.5 * k, font="hebo")
            pg.insert_text((x0 + 25 * k, y0 + h + 13 * k), name[:70], fontsize=9.5 * k, fontname="hebo", color=B.INK)
            pg.insert_text((x0 + 25 * k, y0 + h + 23 * k), label[v["scale"]], fontsize=7.5 * k, fontname="helv", color=B.SOFT)
    return no
