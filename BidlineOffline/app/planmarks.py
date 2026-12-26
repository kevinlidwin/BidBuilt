"""Marked plans: the sheets behind the takeoff in one PDF, with everything that was measured or counted drawn in color,
a legend with that sheet's quantities beside each drawing, and an index in front.

Only the work a takeoff line traces to is drawn: walls measured from the linework, counted symbols and the lengths, areas
and counts drawn by hand (or sent by the Takeoff Workbench). Lines that came from a schedule, a trade form or typing have
nothing on the sheet to color; the index says so. A building drawn in BidLine brings its own colored plans (modelmarks.py). The marks are standard PDF annotations, so a PDF editor can select,
move or hide them, and the drawing underneath is untouched.
"""
import math

import billing
import store
import walls
import wallstrips

# strong colors that stay apart on a black-and-white drawing; past the end they repeat with a dashed outline
COLORS = [(0.84, 0.15, 0.16), (0.12, 0.40, 0.75), (0.13, 0.55, 0.25), (0.90, 0.50, 0.05), (0.48, 0.25, 0.68), (0.00, 0.58, 0.62),
          (0.76, 0.20, 0.52), (0.50, 0.36, 0.16), (0.42, 0.55, 0.05), (0.25, 0.28, 0.62), (0.70, 0.42, 0.40), (0.30, 0.42, 0.48)]
UNIT_OF = {"length": "LF", "area": "SF", "count": "EA"}
MAX_SHEET_MARKS = 4000


def fmt(v):
    v = float(v or 0)
    return f"{v:,.0f}" if abs(v) >= 100 or abs(v - round(v)) < 0.005 else f"{v:,.1f}"


def collect(p):
    """[(takeoff line, color number, {sheet id: [mark]})]; a mark is a kind with its points in the sheet's own points."""
    sheets = {s["id"]: s for s in p.get("sheets") or []}
    measures = {m["id"]: m for m in p.get("measures") or []}
    out = []
    for it in p.get("takeoff") or []:
        if not float(it.get("qty") or 0):
            continue
        by = {}
        for sid in dict.fromkeys(t.get("sid") for t in it.get("trace") or []):
            s = sheets.get(sid)
            if not s or s.get("superseded_by"):
                continue
            marks = []
            if it["method"] == "geometry":
                for w in s.get("walls") or []:
                    if w["code"] == it["code"]:
                        a, b = w["p"] if w["o"] == "x" else ((w["a"], w["c"]), (w["b"], w["c"])) if w["o"] == "h" else ((w["c"], w["a"]), (w["c"], w["b"]))
                        marks.append({"kind": "length", "pts": [a, b], "qty": w["len_ft"], "w": max(2.0, min(w["thick_in"] / 12 * (s.get("ppf") or 9), 9))})
            elif it["method"] == "symbol":
                for c in s.get("clusters") or []:
                    if c.get("code") == it["code"]:
                        marks += [{"kind": "box", "pts": [(b[0], b[1]), (b[2], b[3])], "qty": 1} for b in c.get("boxes") or []]
            elif it["method"] == "visual":
                for t in it["trace"]:
                    m = measures.get(t.get("mid"))
                    if m and m["sid"] == sid:
                        marks.append({"kind": m["kind"], "pts": [tuple(x) for x in m["points"]], "qty": m.get("base") or 0, "uq": m.get("qty") or 0, "w": 3})
            if marks:
                by[sid] = marks
        out.append([it, None, by])
    n = 0
    for row in out:
        if row[2]:
            row[1] = n
            n += 1
    return [tuple(r) for r in out]


def _priced(p):
    """{where the wall runs: (system, length, average height)} as the estimate has it now: the person may have changed the reading."""
    cells = {c[0]: c[1] for c in (p.get("walls_state") or {}).get("overrides") or [] if isinstance(c, (list, tuple)) and len(c) >= 2}
    out = {}
    for k, at in cells.items():
        if k.startswith("Wall Schedule!C") and at:
            r = k[len("Wall Schedule!C"):]
            out[str(at)] = [cells.get(f"Wall Schedule!{c}{r}") for c in "DEF"]
    return out


def _chained(segs):
    """Pieces that follow one another joined into one line, so that a wall is one mark."""
    out = []
    for x0, y0, x1, y1 in segs:
        if out and out[-1][-1] == (x0, y0):
            out[-1].append((x1, y1))
        else:
            out.append([(x0, y0), (x1, y1)])
    return out


def collect_walls(p):
    """The same for retaining walls: each wall is one color on every plan sheet its line was found on."""
    R, now, out, n = p.get("walls") or {}, _priced(p), [], 0
    num = lambda v, d: float(v) if isinstance(v, (int, float)) and v > 0 else float(d or 0)
    lengths = {w["id"]: w.get("length") for w in R.get("walls") or []}
    for w in R.get("walls") or []:
        kind, L, ht = now.get(str(w.get("location"))) or (None, None, None)
        L, ht = num(L, w.get("length")), num(ht, w.get("avg_ht"))
        by = {}
        for s in p.get("sheets") or []:
            rw = s.get("rw") or {}
            faces = [f for f in rw.get("faces") or [] if f["id"] == w["id"]]
            ends = any(x["id"] == w["id"] for x in rw.get("between") or [])
            if s.get("superseded_by") or not (s.get("ppf") or faces or ends):
                continue
            strip = wallstrips.assign(rw, lengths).get(w["id"]) if s.get("ppf") and not ends else None
            lines = _chained(strip["segs"] if strip else walls.wall_lines(rw, w["id"], w.get("length"), lengths))
            if lines:                                   # a shape was measured around its outline, a line along itself
                size = [sum(map(math.dist, g, g[1:])) for g in lines]
                k = strip["length"] / sum(size) if strip else L / sum(size) if ends else 1 / s["ppf"]        # from end to end: the length that was read
                size = [x * k for x in size]
                by[s["id"]] = [{"kind": "length", "pts": g, "qty": q, "uq": q * ht, "w": 5} for g, q in zip(lines, size)]
            if faces:                                   # the face on an elevation, down to the foundation where it is drawn so
                by.setdefault(s["id"], []).extend({"kind": "area", "pts": f["points"], "qty": 0 if lines else f["sf"], "buried": f["buried"]} for f in faces)
        what = ", ".join(x for x in (w["id"], kind or w.get("type"), f"{fmt(ht)} ft high on average" if ht else "") if x)
        out.append(({"id": w["id"], "desc": what, "qty": L, "unit": "LF", "face": L * ht, "method": "wall"}, n if by else None, by))
        n += bool(by)
    for v in R.get("pavers") or []:
        if v.get("area"):
            out.append(({"id": v["id"], "desc": f"{v['id']}, {v['desc']}, {v['system']}", "qty": v["area"], "unit": "SF", "method": "paver"}, None, {}))
    return out


def rows_of(p):
    """Everything the marked plans show: the takeoff, and the retaining walls of a wall project."""
    a = collect(p)
    if not store.is_geo((p.get("info") or {}).get("kind")):
        return a
    k = sum(1 for r in a if r[2])
    return a + [(it, None if c is None else c + k, by) for it, c, by in collect_walls(p)]


def drawn_model(p):
    """What the building model behind the price counts (modelmarks.count), or None. None too when the model is not what the
    price was sent from any more: its plans would show other quantities than the estimate."""
    import modelmarks
    C = modelmarks.count(p)
    return C if C and not C["changed"] else None


def _unit(marks):
    return {"box": "EA"}.get(marks[0]["kind"]) or UNIT_OF[marks[0]["kind"]]


def _annotate(page, marks, color, dash, title, text):
    import pymupdf
    P = pymupdf.Point
    for m in marks:
        pts = [P(*x) for x in m["pts"]]
        made = []
        if m["kind"] == "box":
            r = pymupdf.Rect(pts[0], pts[1]).normalize() + (-1.5, -1.5, 1.5, 1.5)
            a = page.add_rect_annot(r)
            a.set_colors(stroke=color, fill=color)
            made.append((a, 1.2, 0.45))
        elif m["kind"] == "count":
            for q in pts:
                a = page.add_circle_annot(pymupdf.Rect(q.x - 6, q.y - 6, q.x + 6, q.y + 6))
                a.set_colors(stroke=color, fill=color)
                made.append((a, 1.2, 0.5))
        elif m["kind"] == "area" and len(pts) >= 3:
            a = page.add_polygon_annot(pts)
            a.set_colors(stroke=color, fill=color)
            made.append((a, 1.5, 0.35))
        elif len(pts) >= 2:
            a = page.add_polyline_annot(pts)
            a.set_colors(stroke=color)
            made.append((a, m.get("w", 3), 0.55))
        for a, w, op in made:
            a.set_border(width=w, dashes=[6, 3] if dash else None)
            a.set_info(title=title, content=text)
            a.update(opacity=op)


def _panel(page, x, width, rows, sheet, k):
    """The legend, on paper added to the right of the drawing."""
    import pymupdf
    H = page.rect.height
    page.draw_rect(pymupdf.Rect(x, 0, x + width, H), color=None, fill=(0.975, 0.98, 0.985))
    page.draw_line((x, 0), (x, H), color=(0.1, 0.23, 0.3), width=1.2)
    pad = 12 * k
    y = 30 * k
    page.insert_textbox(pymupdf.Rect(x + pad, y - 14 * k, x + width - pad, y + 10 * k), "TAKEOFF LEGEND", fontsize=13 * k, fontname="hebo", color=(0.1, 0.23, 0.3))
    y += 14 * k
    name = " ".join(b for b in [sheet.get("sheet_no"), sheet.get("title")] if b)[:80] or f"Page {sheet['page']}"
    page.insert_textbox(pymupdf.Rect(x + pad, y, x + width - pad, y + 26 * k), name, fontsize=8.5 * k, color=(0.3, 0.36, 0.4))
    y += 32 * k
    for n, (color, dash, desc, qty) in enumerate(rows):
        if y > H - 60 * k:
            page.insert_text((x + pad, y + 8 * k), f"and {len(rows) - n} more: see the index", fontsize=8 * k)
            break
        page.draw_rect(pymupdf.Rect(x + pad, y, x + pad + 16 * k, y + 12 * k), color=color, fill=color, fill_opacity=0.5, width=1.2, dashes="[4 2] 0" if dash else None)
        tx = x + pad + 22 * k
        left = page.insert_textbox(pymupdf.Rect(tx, y - 2 * k, x + width - pad, y + 24 * k), desc, fontsize=8.5 * k)
        if left < 0:         # too long for two lines: shorten it
            page.insert_textbox(pymupdf.Rect(tx, y - 2 * k, x + width - pad, y + 24 * k), desc[:52] + "...", fontsize=8.5 * k)
        page.insert_text((tx, y + 32 * k), qty, fontsize=9 * k, fontname="hebo")
        y += 44 * k
    page.insert_textbox(pymupdf.Rect(x + pad, H - 44 * k, x + width - pad, H - 8 * k),
                        (f"Measured at {sheet.get('scale') or 'the scale set on this sheet'}." if sheet.get("ppf") else "This sheet is not to scale: the quantities are the ones read from its labels.") + " Quantities are for this sheet only.", fontsize=7 * k, color=(0.37, 0.42, 0.46))


def build(p, say=None):
    """(PDF bytes, {"sheets": n, "marks": n, "drawn": n lines, "undrawn": n lines}). ValueError when nothing can be marked.
    say: the name of a line of a building model for the client."""
    import pymupdf
    import geometry
    import modelmarks
    rows, C = rows_of(p), drawn_model(p)
    use = [s for s in p.get("sheets") or [] if any(s["id"] in by for _, _, by in rows)]
    if not use and not C and store.is_geo((p.get("info") or {}).get("kind")):
        raise ValueError("No wall line was found on the plans. If these plans were read by an older BidLine, press Re-read drawings. Otherwise the walls stay in the estimate without marks.")
    if not use and not C and any(x.get("bim") == "model" for x in p.get("takeoff") or []):
        raise ValueError("The building model has changed since its price was sent. Press Send to the project on its Estimate page again, so that the colored plans and the price agree.")
    if not use and not C:
        raise ValueError("Nothing in the takeoff is tied to a place on a drawing yet. Read the drawings, or measure on the sheets, and try again.")
    stored = {f["name"]: f["stored"] for f in p.get("files") or []}
    out, src, info, total = pymupdf.open(), {}, [], 0
    author = store.get_company().get("name") or "Estimator"
    try:
        for s in use:
            path = store.project_path(p["id"], "files", stored.get(s["file"], ""))
            if s["file"] not in stored:
                continue
            if path not in src:
                d = pymupdf.open(path)
                if not d.is_pdf:         # a picture: the marks need a PDF page under them
                    pic = d
                    d = pymupdf.open("pdf", pic.convert_to_pdf())
                    pic.close()
                src[path] = d
            pg = geometry.upright(src[path][s["page"] - 1])
            out.insert_pdf(pg.parent, from_page=pg.number, to_page=pg.number, annots=False, links=False)
            page = out[-1]
            W, H = page.rect.width, page.rect.height
            k = max(0.8, min(H / 900, 2.6))
            legend, n = [], 0
            for it, c, by in rows:
                marks = by.get(s["id"])
                if not marks:
                    continue
                color, dash = COLORS[c % len(COLORS)], c >= len(COLORS)
                q, u = sum(m["qty"] for m in marks), _unit(marks)
                show = marks[:max(0, MAX_SHEET_MARKS - n)]
                _annotate(page, show, color, dash, author, it["desc"][:120])
                n += len(show)
                priced = sum(m.get("uq", 0) for m in marks)
                if it["method"] == "geometry":       # a wall's length times the height it is priced at
                    priced = q * float(p["info"].get("wall_height") or 12)
                deep = it["method"] == "wall" and u == "SF" and (", buried part included" if any(m.get("buried") for m in marks) else " of face")
                legend.append((color, dash, it["desc"], f"{fmt(q)} {u}{deep or ''}" + ((f", {fmt(priced)} SF of face" if it["method"] == "wall" else f" = {fmt(priced)} {it['unit']}") if priced and (it["unit"] != u or it["method"] == "wall") else "")))
            total += n
            wide = 190 * k
            box = page.mediabox
            page.set_mediabox(pymupdf.Rect(box.x0, box.y0, box.x1 + wide, box.y1))
            _panel(page, W, wide, legend, s, k)
            info.append((s, len(legend)))
        plans, where, named = modelmarks.pages(p, say, C) if C else (None, {}, [])
        if not info and not where:
            raise ValueError("The drawing files behind the takeoff are missing from the project folder. Add them again.")
        drawn = [r for r in rows if r[2]]
        cover = _index(p, rows, info, where, say)
        out.insert_pdf(cover, start_at=0)
        if where:
            out.insert_pdf(plans)
        toc = [[1, "Index", 1]] + [[1, " ".join(b for b in [s.get("sheet_no"), s.get("title")] if b)[:80] or f"Page {s['page']}", cover.page_count + 1 + i] for i, (s, _) in enumerate(info)]
        toc += [[1, f"T-{n + 1} {t}"[:80], cover.page_count + len(info) + n + 1] for n, t in enumerate(named)]
        out.set_toc(toc)
        out.set_metadata({"title": f"{p['info'].get('name')} - marked plans"[:120], "author": author, "producer": "Bidline Offline", "creator": "Bidline Offline"})
        return out.tobytes(garbage=3, deflate=True), {"sheets": len(info) + (plans.page_count if where else 0), "marks": total, "drawn": len(drawn) + len(where), "undrawn": len(rows) - len(drawn) - len(where)}
    finally:
        for d in src.values():
            d.close()


WHY = {"geometry": "Worked out from the measured walls", "schedule": "Counted from a schedule", "vision": "Read from the sheet image", "manual": "Entered by the estimator", "model": "Entered by the estimator",
       "wall": "Read from the wall schedule or labels; its line was not found on a drawing", "paver": "Read from the paver schedule and dimensions"}
FORMS = {"finish": "Worked out from the size and rooms of the building", "schedule-finishes": "From the room finish schedule"}


def _index(p, rows, info, where=None, say=None):
    e, T = billing.e, billing._table
    co, i = store.get_company(), p["info"]
    names = {s["id"]: s.get("sheet_no") or f"p. {s['page']}" for s, _ in info}
    body = [billing._letterhead(co, "MARKED PLANS", billing._fmt_long(billing.dt.date.today())),
            f"<p><b>{e(i.get('name'))}</b><br/>{e(i.get('location') or '')}</p>",
            "<p>Each color is one item of the takeoff; on the plans of a drawn building (sheets T-1 and on) it is one kind of object, with its items listed under it. The legend beside every drawing gives that sheet's quantity; the table below gives the total in the estimate.</p>"]
    hexa = lambda c: "#" + "".join(f"{round(x * 255):02x}" for x in c)
    drawn = [[f'<span style="background-color:{hexa(COLORS[c % len(COLORS)])};color:{hexa(COLORS[c % len(COLORS)])}">&#160;&#160;&#160;&#160;&#160;</span>', e(it["desc"]) + (f"<br/>{fmt(it['face'])} SF of face" if it.get("face") else ""),
              fmt(it["qty"]), e(it["unit"]), e(", ".join(names[x] for x in by if x in names))] for it, c, by in rows if by]
    body += [] if not drawn and where else ["<h2>Items marked on the drawings</h2>", T(["", "Item", "Quantity", "Unit", "Sheets"], drawn, num_cols=(2,), widths=["7%", "48%", "14%", "8%", "23%"])]
    if where:                                           # the lines of a building model, the same item at one place
        got = {}
        for it, _, _ in rows:
            if it["id"] in where:
                g = got.setdefault((say(it) if say else it["desc"], it["unit"]), [0.0, {}])
                g[0] += float(it["qty"] or 0)
                g[1].update(dict.fromkeys(where[it["id"]]))
        body += ["<h2>Items measured on the building's plans</h2>", T(["Item", "Quantity", "Unit", "Sheets"], [[e(d), fmt(q), e(u), e(", ".join(sorted(s, key=lambda x: int(x[2:]))))] for (d, u), (q, s) in got.items()], num_cols=(1,), widths=["52%", "14%", "8%", "26%"])]
        rows = [r for r in rows if r[0]["id"] not in where]
    rest = [[e(it["desc"]), fmt(it["qty"]), e(it["unit"]), "Structural quantities" if it.get("structural") else "Measured on the building model" if it.get("bim") else FORMS.get(it.get("trade_form")) or WHY.get(it["method"], "Entered by the estimator")] for it, c, by in rows if not by]
    if rest:
        body += ["<h2>Items in the estimate with no mark on a drawing</h2>", T(["Item", "Quantity", "Unit", "Where it came from"], rest, num_cols=(1,), widths=["50%", "14%", "8%", "28%"])]
    d = billing._place("".join(body))
    return d
