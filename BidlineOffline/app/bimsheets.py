"""What the building modeler prints: plan sheets to scale as PDF, schedules as Excel. Plans of BidLine's own model are
drafted from the model; plans of an opened building (IFC or .rvt) are cut from its solids 4 ft above each level."""
import base64
import datetime as dt
import io
import math
import re
import sys

import numpy as np

import bim
import bimceil
import bimcolor
import bimcut
import bimdetail
import bimjoist
import bimnotes
import bimpaper
import bimsite
import bimtags
import bimgeom as G

SIZES = {"letter": (792, 612), "tabloid": (1224, 792), "archd": (2592, 1728)}
SCALES = [(1 / 4, '1/4" = 1\'-0"'), (3 / 16, '3/16" = 1\'-0"'), (1 / 8, '1/8" = 1\'-0"'), (3 / 32, '3/32" = 1\'-0"'), (1 / 16, '1/16" = 1\'-0"'), (1 / 32, '1/32" = 1\'-0"'), (1 / 64, '1/64" = 1\'-0"')]
LOTS = [(1 / n, f"1\" = {n}'") for n in (10, 20, 30, 40, 50, 60, 100, 200)]      # a site plan is measured with an engineer's scale
INK, SOFT, LINE = (.07, .11, .14), (.42, .48, .53), (.75, .79, .82)
CUT = 4.0      # ft above the level


def feet(x):
    """12.5 -> 12'-6\" to the nearest half inch."""
    h = round(abs(x) * 24)
    f, i = divmod(h, 24)
    t = f"{i // 2}" + (" 1/2" if i % 2 else "")
    return ("-" if x < 0 else "") + f"{f}'-{t}\""


def _sheet(doc, size, title, no, total, project, scale):
    W, H = SIZES.get(size, SIZES["tabloid"])
    pg = doc.new_page(width=W, height=H)
    k = W / 1224
    m = 24 * k
    pg.draw_rect((m, m, W - m, H - m), color=INK, width=1.2 * k)
    y = H - m - 54 * k
    pg.draw_line((m, y), (W - m, y), color=INK, width=1.2 * k)
    pg.insert_text((m + 12 * k, y + 22 * k), title[:80], fontsize=15 * k, fontname="hebo", color=INK)
    pg.insert_text((m + 12 * k, y + 41 * k), f"Scale {scale}" if scale else "Not to scale", fontsize=9.5 * k, fontname="helv", color=SOFT)
    pg.insert_text((W * .45, y + 22 * k), project[:70], fontsize=11 * k, fontname="helv", color=INK)
    pg.insert_text((W * .45, y + 41 * k), f"BidLine building model, {dt.date.today().isoformat()}. Estimating drawing, not for construction.", fontsize=8.5 * k, fontname="helv", color=SOFT)
    pg.insert_text((W - m - 74 * k, y + 34 * k), f"M-{no:02d}", fontsize=22 * k, fontname="hebo", color=INK)
    if getattr(project, "revs", None):           # the model's revisions ride along with the project's name (bimrevs.named)
        import bimrevs
        bimrevs.title(pg, project.revs, W * .72, y + 1 * k, W - m - 90 * k, k, INK, SOFT)
    return pg, (m + 20 * k, m + 20 * k, W - m - 20 * k, y - 26 * k), k


def _within(a, b, box):
    """The part of a line inside the drawing area of a sheet, from the same end, or None when it misses it."""
    lo, hi = 0.0, 1.0
    for i in (0, 1):
        d = b[i] - a[i]
        if abs(d) < 1e-9:
            if not box[i] <= a[i] <= box[i + 2]:
                return None
            continue
        s, t = sorted(((box[i] - a[i]) / d, (box[i + 2] - a[i]) / d))
        lo, hi = max(lo, s), min(hi, t)
    at = lambda s: (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)
    return (at(lo), at(hi)) if hi - lo > 1e-6 else None


def _fit(box, area, scales=SCALES):
    """(scale, label, function from feet to page points) for a plan centered in a sheet area."""
    x0, y0, x1, y1 = box
    w, h = area[2] - area[0], area[3] - area[1]
    for s, label in scales:
        if (x1 - x0) * s * 72 <= w and (y1 - y0) * s * 72 <= h:
            break
    else:
        s, label = min(w / (x1 - x0), h / (y1 - y0)) / 72, ""
    p = s * 72
    ox, oy = (area[0] + area[2]) / 2 - (x0 + x1) / 2 * p, (area[1] + area[3]) / 2 + (y0 + y1) / 2 * p
    return p, label, lambda q: (ox + q[0] * p, oy - q[1] * p)


def _bar(pg, area, p, k):
    n = next(x for x in (5, 10, 20, 40, 80, 160, 1e9) if x * p > 90 * k or x == 160)
    x, y = area[0], area[3] + 14 * k
    pg.draw_line((x, y), (x + n * p, y), color=INK, width=1.4 * k)
    for i in (0, .5, 1):
        pg.draw_line((x + n * p * i, y - 3 * k), (x + n * p * i, y + 3 * k), color=INK, width=1 * k)
    pg.insert_text((x + n * p + 5 * k, y + 3 * k), f"{n:g} ft", fontsize=8 * k, fontname="helv", color=SOFT)


def _text_mid(pg, at, text, size, color=INK, font="helv"):
    import pymupdf
    w = pymupdf.get_text_length(text, fontname=font, fontsize=size)
    pg.insert_text((at[0] - w / 2, at[1] + size * .35), text, fontsize=size, fontname=font, color=color)


def _dim(sh, pg, a, b, off, X, k):
    """A dimension line from a to b (feet), standing off by `off` feet to the left of a->b."""
    L = math.dist(a, b)
    n = (-(b[1] - a[1]) / L * off, (b[0] - a[0]) / L * off)
    p, q = X((a[0] + n[0], a[1] + n[1])), X((b[0] + n[0], b[1] + n[1]))
    pg.draw_line(p, q, color=SOFT, width=.5 * k)
    for e, f in ((a, p), (b, q)):
        pg.draw_line(X((e[0] + n[0] * .25, e[1] + n[1] * .25)), f, color=LINE, width=.4 * k)
        pg.draw_line((f[0] - 3 * k, f[1] + 3 * k), (f[0] + 3 * k, f[1] - 3 * k), color=INK, width=.9 * k)
    t = feet(L)
    mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
    if abs(q[0] - p[0]) > abs(q[1] - p[1]):
        _text_mid(pg, (mid[0], mid[1] - 6 * k), t, 7.5 * k)
    else:
        import pymupdf
        w = pymupdf.get_text_length(t, fontname="helv", fontsize=7.5 * k)
        pg.insert_text((mid[0] - 4 * k, mid[1] + w / 2), t, fontsize=7.5 * k, fontname="helv", color=INK, rotate=90)


NOTE_PT = {"small": 6.5, "normal": 8.5, "large": 12}


def _marks(pg, notes, X, p, k):
    """The notes and dimensions placed by hand on a plan."""
    import pymupdf
    wide = lambda t, fs: pymupdf.get_text_length(t, fontname="helv", fontsize=fs)
    for a in notes:
        if a["kind"] == "dim":
            for q, f in a["feet"]:
                q, f = X(q), X(f)
                L = math.dist(q, f)
                if L > 5 * k:
                    d = ((f[0] - q[0]) / L, (f[1] - q[1]) / L)
                    pg.draw_line((q[0] + d[0] * 3 * k, q[1] + d[1] * 3 * k), (f[0] + d[0] * 4 * k, f[1] + d[1] * 4 * k), color=SOFT, width=.4 * k)
            for r in a["rows"]:
                pg.draw_line(X(r["a"]), X(r["b"]), color=INK, width=.5 * k)
                up = 0
                for t in r["parts"]:
                    q, f = X(t["a"]), X(t["b"])
                    for e in (q, f):
                        pg.draw_line((e[0] - 3 * k, e[1] + 3 * k), (e[0] + 3 * k, e[1] - 3 * k), color=INK, width=.9 * k)
                    fs = 7.5 * k
                    L = math.dist(q, f)
                    ang = math.degrees(math.atan2(-(f[1] - q[1]), f[0] - q[0]))        # read from the bottom or the right
                    ang = ang - 180 if ang > 90.5 else ang + 180 if ang <= -89.5 else ang
                    w = wide(t["text"], fs)
                    up = up % 2 + 1 if w > L - 4 * k else 0       # too short for its words: they step up, by turns
                    c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
                    m, h = ((q[0] + f[0]) / 2, (q[1] + f[1]) / 2), (3 + up * 8) * k
                    o = (m[0] - c * w / 2 - s * h, m[1] + s * w / 2 - c * h)
                    pg.insert_text(o, t["text"], fontsize=fs, fontname="helv", color=INK, morph=(pymupdf.Point(o), pymupdf.Matrix(ang)))
            continue
        fs = NOTE_PT[a["size"]] * k
        x, y = X(a["p"])
        rows = [t.encode("latin-1", "replace").decode("latin-1") for t in a["lines"]]
        w, h = max(wide(t, fs) for t in rows), len(rows) * fs * 1.25
        x = min(x, pg.rect.width - 30 * k - w) if w < pg.rect.width * .8 else x
        if a["tip"]:
            q = X(a["tip"])
            s = (x - 3 * k, y) if q[0] < x + w / 2 else (x + w + 3 * k, y)
            L = math.dist(q, s)
            if L > 6 * k:
                d = ((s[0] - q[0]) / L, (s[1] - q[1]) / L)
                pg.draw_line(q, s, color=INK, width=.6 * k)
                pg.draw_polyline([q, (q[0] + (d[0] * 7 - d[1] * 2.2) * k, q[1] + (d[1] * 7 + d[0] * 2.2) * k), (q[0] + (d[0] * 7 + d[1] * 2.2) * k, q[1] + (d[1] * 7 - d[0] * 2.2) * k), q], color=INK, fill=INK, width=.3 * k)
        pg.draw_rect((x - 2 * k, y - fs * .75, x + w + 2 * k, y - fs * .75 + h), color=None, fill=(1, 1, 1), fill_opacity=.8)
        for i, t in enumerate(rows):
            pg.insert_text((x, y + fs * (.35 + 1.25 * i)), t, fontsize=fs, fontname="helv", color=INK)


def _tables(doc, size, tabs, project, no):
    """Schedule sheets: each table is (title, columns, rows of text)."""
    pg = None
    for title, cols, rows in tabs:
        i = 0
        while i < max(1, len(rows)):
            if pg is None or y > area[3] - 70 * k:
                no += 1
                pg, area, k = _sheet(doc, size, "Schedules", no, 0, project, "")
                y = area[1] + 4 * k
            fs = 8 * k
            wide = [max([len(str(c))] + [len(str(r[j])) for r in rows]) for j, c in enumerate(cols)]
            wide = [min(46, max(6, w)) for w in wide]
            tot = sum(wide)
            W = min(area[2] - area[0], tot * 5.4 * k)
            X = [area[0]]
            for w in wide:
                X.append(X[-1] + W * w / tot)
            pg.insert_text((area[0], y + 12 * k), title + (" (continued)" if i else ""), fontsize=11 * k, fontname="hebo", color=INK)
            y += 22 * k
            room = lambda j: max(4, int((X[j + 1] - X[j]) / (4.35 * k)))
            pg.draw_rect((area[0], y - 1 * k, X[-1], y + 13 * k), fill=(.93, .95, .96), color=None)
            for j, c in enumerate(cols):
                pg.insert_text((X[j] + 3 * k, y + 9 * k), str(c)[:room(j)], fontsize=fs, fontname="hebo", color=INK)
            y += 14 * k
            while i < len(rows) and y < area[3] - 12 * k:
                last = str(rows[i][0]) == "Total"
                for j, v in enumerate(rows[i]):
                    pg.insert_text((X[j] + 3 * k, y + 9 * k), str(v)[:room(j)], fontsize=fs, fontname="hebo" if last else "helv", color=INK)
                pg.draw_line((area[0], y + 12.5 * k), (X[-1], y + 12.5 * k), color=LINE, width=.4 * k)
                y += 13 * k
                i += 1
            y += 18 * k
            if i >= len(rows):
                break
            y = 1e9
    return no


def _num(v, d=1):
    return "" if v is None else f"{v:,.{0 if abs(v - round(v)) < 1e-6 else d}f}"


def _alike(s):
    """The rows of a printed schedule of runs or placed items: everything alike is one row with a count, as an order list has it."""
    c, got = s["cols"], {}
    add = [j for j, x in enumerate(c) if s["total"][j] is not None]
    for r in s["rows"]:
        g = got.setdefault((r["type"], r["level"], r.get("ph"), tuple(v for j, v in enumerate(r["vals"]) if j not in add)), [])
        g.append(r)
    return [{**g[0], "mark": f"{len(g)}", "vals": [(round(sum(r["vals"][j] or 0 for r in g), 2) if any(r["vals"][j] is not None for r in g) else None) if j in add else v for j, v in enumerate(g[0]["vals"])]} for g in got.values()]


def schedule_tables(m, sol, short=False):
    """short: ducts, pipes and placed items counted by type, for paper."""
    out = []
    for s in bim.schedules(m, sol):
        few = short and s["kind"] in ("duct", "pipe", "item", "beam", "column", "footing") and len(s["rows"]) > 12
        room = s["kind"] == "room"
        ph, names = s.get("phases"), bim.bimphase.NAMES
        cell = lambda r: [names[r.get("ph") or "new"]] if ph else []
        rows = [[r["mark"], r["type"], r["level"], *cell(r), *[_num(v) for v in r["vals"]], *(r.get("fin") or [])] for r in (_alike(s) if few else s["rows"])]
        for p, tot in ph or [(None, s["total"])]:       # a remodel is added up phase by phase
            got = [r for r in s["rows"] if p is None or (r.get("ph") or "new") == p]
            rows.append(["Total", f"{len(got)}", "", *([names[p]] if p else []), *[_num(v) for v in tot], *([""] * len(s["fin"]))])
        out.append((s["title"], ["Count" if few else "Mark", "Room" if room else "Type", "Level", *(["Phase"] if ph else []), *s["cols"], *s["fin"]], rows))
    if m.get("lists"):                          # schedules of your own come first
        import bimlists
        out = bimlists.paper(m, bim.schedules(m, sol), _num) + out
    return out


def _away(R):
    """Placed items that stand more than 6 ft outside everything else on a plan."""
    base = [p for _, r in R if r["kind"] != "item" for p in r["plan"].get("poly") or r["plan"].get("path") or []]
    if not base:
        return set()
    lo, hi = [min(p[j] for p in base) - 6 for j in (0, 1)], [max(p[j] for p in base) + 6 for j in (0, 1)]
    return {i for i, r in R if r["kind"] == "item" and any(min(p[j] for p in r["plan"]["poly"]) < lo[j] or max(p[j] for p in r["plan"]["poly"]) > hi[j] for j in (0, 1))}


def pdf(m, info, size="tabloid", only=None, beside=(), picture=None):
    """Every sheet of the model. only: the ids of enlarged details, to print just those; beside: opened buildings that are on
    screen, [(opened model, its triangles, its lines, how far it was moved, objects not to draw)], drawn in the details with it."""
    import pymupdf
    cuts, details = m.get("cuts") or [], [d for d in m.get("details") or [] if only is None or d["id"] in only]
    if only is not None and not details:
        raise bim.ModelError("That detail is gone.")
    sol = bim.solve(m, geometry=bool(cuts))
    bimnotes.tie_cuts(m, sol)
    T, marks = bim.types_of(m), bim.marks(m)
    E = {e["id"]: e for e in m["els"]}
    doc = pymupdf.open()
    project = info.get("name") or "Project"
    project = project if m["name"] in (project, "Model") else f"{project}: {m['name']}"
    if m.get("revs"):
        import bimrevs
        project = bimrevs.named(project, m)
    no, B = 0, sys.modules[__name__]
    sol["els"] = {i: r for i, r in sol["els"].items() if not str(r.get("type") or "").startswith("DG-SITE-")}      # a drawn house's lot is on its site plan and would shrink these
    site = bimsite.on_site(sol, T)         # the ground and what is cut into it have a sheet of their own
    if site and only is None and (any(T[sol["els"][i]["type"]].get("ground") for i in site) or bimsite.lot(sol, T)):
        no += 1
        bimsite.site_page(B, doc, size, no, project, m, sol, T, sorted(site))
    else:
        site = {i for i in site if T[sol["els"][i]["type"]].get("ground")}
    if only is None and any(e.get("hold") and e["id"] in sol["els"] for e in m["els"]):
        import bimretain
        no += bimretain.pages(B, doc, size, no + 1, project, m, sol, T)
    allp = [p for i, r in sol["els"].items() if i not in site for p in (r.get("plan") or {}).get("poly") or (r.get("plan") or {}).get("path") or []]
    served = lambda r: r["kind"] in ("duct", "pipe") or r["kind"] == "item" and (T[r["type"]].get("head") or r["plan"].get("feed"))
    def plan(lv, svc, det=None):
        """One plan sheet: the building's, or its ducts, pipes and heads. det: (page, points a foot, X) to draw an enlarged part."""
        nonlocal no
        R = [(i, r) for i, r in sol["els"].items() if lv["id"] in (r.get("on") or [r["level"]]) and r.get("plan") and i not in site]
        if det:                         # everything on the level together, as it will stand
            pass
        elif not svc and any(r.get("ph") == "demo" or E[i].get("skin") for i, r in R) or not svc and any(E[i].get("strip") for i, r in R if r["kind"] == "room"):
            no += 1
            bimceil.removal_page(B, doc, size, no, project, m, T, lv, R, E, marks)
        R = [(i, r) for i, r in R if r.get("ph") != "demo"]
        if not svc and not det and bimjoist.on_level(m, R):
            no += 1
            bimjoist.framing_page(B, bimceil, doc, size, no, project, m, sol, T, lv, R)
            R = [(i, r) for i, r in R if r["kind"] != "beam"]
        if svc and any(r["kind"] == "ceiling" for _, r in R):
            no += 1
            bimceil.ceiling_page(B, doc, size, no, project, m, T, lv, (lambda gone: [(i, r) for i, r in R if i not in gone])(_away(R)), E)
        R = [(i, r) for i, r in R if r["kind"] != "ceiling"]
        split = not det and any(served(r) for _, r in R) and any(r["kind"] == "wall" for _, r in R)
        if svc and not split:
            return
        if split:
            R = [(i, r) for i, r in R if (served(r) or r["kind"] in ("wall", "door", "window", "column", "stair", "room") if svc else r["kind"] not in ("duct", "pipe") and not (r["kind"] == "item" and T[r["type"]].get("head")))]
        if not R and not det:
            return
        if not det and bim.phased(m) and all(r["kind"] == "roof" and r.get("ph") == "old" for _, r in R):        # a roof the job leaves alone
            return
        away = _away(R)                 # trees, cars and yard pieces would shrink the building to nothing
        R = [(i, r) for i, r in R if i not in away]
        pts = [p for _, r in R for p in r["plan"].get("poly") or r["plan"].get("path") or []] or allp
        if not pts:
            pts = [(0, 0), (1, 1)]
        x0, y0, x1, y1 = min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)
        notes = [] if svc else bim.annotations(m, sol, lv["id"])
        more = [q for a in notes for q in ([a["p"]] if a["kind"] == "note" else [q for r in a["rows"] for q in (r["a"], r["b"])])] + ([] if svc else [q for c in cuts for q in bimcut.way(c)])
        X0, Y0, X1, Y1 = min([x0 - 10] + [q[0] - 2 for q in more]), min([y0 - 10] + [q[1] - 2 for q in more]), max([x1 + 5] + [q[0] + 2 for q in more]), max([y1 + 5] + [q[1] + 2 for q in more])
        no += not det
        W, H = SIZES.get(size, SIZES["tabloid"])
        k = W / 1224
        guess = (44 * k, 44 * k, W - 44 * k, H - 104 * k)
        p, label, X = _fit((X0, Y0, X1, Y1), guess)
        roof = any(r["kind"] == "roof" for _, r in R)
        walls = any(r["kind"] == "wall" for _, r in R)
        if det:
            pg, p, X = det
            R = [(i, r) for i, r in R if r["kind"] != "roof"] if walls else R
        else:
            pg, area, k = _sheet(doc, size, f"{lv['name']} {'services plan' if svc else 'roof plan' if roof and not walls and lv['name'].lower() != 'roof' else 'plan'}", no, 0, project, label)
        if not svc and not det and any(r.get("ph") == "old" for _, r in R):
            pg.insert_text((area[0], area[3] + 3 * k), "Dark walls are new. Light walls are existing and stay.", fontsize=8.5 * k, fontname="helv", color=SOFT)
        if away and not svc and not det:
            pg.insert_text((area[0], area[3] - 9 * k), f"{len(away)} object{'s' if len(away) > 1 else ''} away from the building {'are' if len(away) > 1 else 'is'} not drawn.", fontsize=8.5 * k, fontname="helv", color=SOFT)
        sh = pg.new_shape()

        def poly(ps, fill=None, color=INK, width=.7, dash=None):
            q = [X(a) for a in ps]
            sh.draw_polyline(q + [q[0]])
            sh.finish(color=color, fill=fill, width=width * k, dashes=dash)

        def through(r):                 # it stands where the plan is cut, and takes the place of what it runs into
            return not r["plan"].get("holes") and r["z"][0] < lv["elev"] + 4 < r["z"][1] and r.get("meets") == "cut"

        def shape(r, fill=None):
            pl, high = r["plan"], r["z"][0] > lv["elev"] + 6.5
            for q in [pl["poly"], *(pl.get("holes") or [])]:
                poly(q, fill=fill, color=SOFT if high else INK, width=.5, dash=f"[{3 * k} {2 * k}] 0" if high else None)
            for a, b in pl.get("lines") or []:
                sh.draw_line(X(a), X(b))
                sh.finish(color=SOFT, width=.4 * k)

        lines = [(*q, g["name"]) for g in m["grids"] if (q := _within(X(g["a"]), X(g["b"]), area))] if not det else [(X(g["a"]), X(g["b"]), g["name"]) for g in m["grids"]]
        for a, b, _ in lines:
            sh.draw_line(a, b)
            sh.finish(color=LINE, width=.6 * k, dashes=f"[{9 * k} {3 * k} {2 * k} {3 * k}] 0")
            sh.draw_circle(a, 8 * k)
            sh.finish(color=SOFT, fill=(1, 1, 1), width=.7 * k)
        heads = []
        for i, r in R:
            pl = r["plan"]
            if r["kind"] == "footing":
                poly(pl["poly"], color=SOFT, width=.5, dash=f"[{4 * k} {3 * k}] 0")
            elif r["kind"] in ("floor",):
                poly(pl["poly"], color=LINE, width=.5)
                for h in pl.get("holes") or []:
                    poly(h, color=SOFT, width=.6)
            elif r["kind"] == "shape" and not through(r):
                shape(r)
            elif r["kind"] == "roof":
                poly(pl["poly"], color=INK, width=.8 if not walls else .5, dash=None if not walls else f"[{5 * k} {3 * k}] 0")
                for a, b in pl.get("ridges") or []:
                    sh.draw_line(X(a), X(b))
                    sh.finish(color=SOFT, width=.6 * k)
            elif r["kind"] == "stair":
                poly(pl["poly"], width=.6)
                for a, b in pl["lines"]:
                    sh.draw_line(X(a), X(b))
                ar = [X(q) for q in pl["arrow"]]
                sh.draw_polyline(ar)
                an = math.atan2(ar[-1][1] - ar[-2][1], ar[-1][0] - ar[-2][0])
                for d in (-.4, .4):
                    sh.draw_line(ar[-1], (ar[-1][0] - 5 * k * math.cos(an + d), ar[-1][1] - 5 * k * math.sin(an + d)))
                sh.finish(color=INK, width=.45 * k, closePath=False)
            elif r["kind"] == "item" and T[r["type"]].get("head"):
                c = X([sum(q[j] for q in pl["poly"]) / len(pl["poly"]) for j in (0, 1)])
                heads.append(c)
            elif r["kind"] == "item":
                if svc and pl.get("feed"):
                    sh.draw_polyline([X(q[:2]) for q in pl["feed"]])
                    sh.finish(color=(.2, .45, .62), width=.7 * k, dashes=f"[{3 * k} {2 * k}] 0", closePath=False)
                high = r["z"][0] > lv["elev"] + 6.5     # on the ceiling: dashed
                dash = f"[{3 * k} {2 * k}] 0" if high else None
                for full, ring in pl.get("sym") or ():      # its own figure: a bowl, a basin, chairs
                    if full:
                        poly(ring[:-1], fill=None if high else (1, 1, 1), color=SOFT if high else INK, width=.5, dash=dash)
                    else:
                        sh.draw_polyline([X(q) for q in ring])
                        sh.finish(color=SOFT if high else INK, width=.35 * k, dashes=dash, closePath=False)
                if not pl.get("sym"):
                    poly(pl.get("look") or pl["poly"], fill=None if high else (1, 1, 1), color=SOFT if high else INK, width=.5, dash=dash)
        up = min((l for l in m["levels"] if l["elev"] > lv["elev"] + .1), key=lambda l: l["elev"], default={}).get("id")
        for r in sol["els"].values():               # a canopy over this level
            if walls and r["kind"] == "roof" and r["type"].startswith("R-CANOPY") and r["level"] == up and all(X0 <= a[0] <= X1 and Y0 <= a[1] <= Y1 for a in r["plan"]["poly"]):
                poly(r["plan"]["poly"], color=SOFT, width=.6, dash=f"[{6 * k} {3 * k}] 0")
        for i, r in R:
            if r["kind"] == "wall" and (r["z"][0] >= lv["elev"] - .6 or r["z"][1] >= lv["elev"] + 3):
                poly(r["plan"]["poly"], fill=(.82, .85, .87) if svc or r.get("ph") else (.24, .29, .33), color=SOFT if svc or r.get("ph") else INK, width=.4)
                for q in (r["plan"].get("liner") or ()) if r["level"] == lv["id"] else ():         # studs and board on its room side
                    poly(q, fill=(1, 1, 1), color=SOFT if svc else INK, width=.35)
            elif r["kind"] == "column":
                poly(r["plan"]["poly"], fill=(.55, .35, .27), color=INK, width=.4)
            elif r["kind"] == "shape" and through(r):
                shape(r, (.93, .93, .92))
        sizes = []
        for i, r in R:
            pl = r["plan"]
            if r["kind"] in ("door", "window"):
                c, u, w, t = pl["c"], pl["u"], pl["w"], pl["t"]
                n = (-u[1], u[0])
                at = lambda s, y: (c[0] + u[0] * s + n[0] * y, c[1] + u[1] * s + n[1] * y)
                poly([at(-w / 2, -t / 2), at(w / 2, -t / 2), at(w / 2, t / 2), at(-w / 2, t / 2)], fill=(1, 1, 1), width=.5)
                if r["kind"] == "window":
                    sh.draw_line(X(at(-w / 2, 0)), X(at(w / 2, 0)))
                    sh.finish(color=INK, width=.6 * k)
                elif not pl["leaf"] and T[r["type"]].get("glass"):             # two sliding panels
                    for a, b, y in ((-w / 2, w * .03, -t * .2), (-w * .03, w / 2, t * .2)):
                        poly([at(a, y - t * .1), at(b, y - t * .1), at(b, y + t * .1), at(a, y + t * .1)], width=.5)
                elif not pl["leaf"] and re.search("overhead|garage door", T[r["type"]]["name"], re.I):
                    sh.draw_line(X(at(-w / 2, 0)), X(at(w / 2, 0)))
                    sh.finish(color=INK, width=.6 * k, dashes=f"[{3 * k:.2f} {2 * k:.2f}] 0")
                elif pl["leaf"]:
                    sy, sx = (1 if pl["flip"] & 1 == 0 else -1), (1 if pl["flip"] & 2 == 0 else -1)
                    for h, d in ([(-w / 2 * sx, w * sx)] if pl["leaf"] == 1 else [(-w / 2, w / 2), (w / 2, -w / 2)]):
                        L = abs(d)
                        arc = [at(h + d * math.cos(a), sy * (L * math.sin(a))) for a in np.linspace(0, math.pi / 2, 12)]
                        sh.draw_polyline([X(q) for q in arc])
                        sh.draw_line(X(at(h, 0)), X(arc[-1]))
                        sh.finish(color=INK, width=.5 * k)
            elif r["kind"] in ("duct", "pipe"):
                col = tuple(int(T[r["type"]]["color"][j:j + 2], 16) / 255 for j in (1, 3, 5))
                own = r["level"] == lv["id"]
                if own and len(pl["path"]) > 1:
                    sh.draw_polyline([X(a) for a in pl["path"]])
                    sh.finish(color=col, width=max(1 * k, pl["w"] * p if r["kind"] == "duct" else 1.2 * k), stroke_opacity=.45 if r["kind"] == "duct" else 1, closePath=False)
                    if r["kind"] == "pipe":
                        for f in pl.get("fit") or []:
                            sh.draw_circle(X(f["p"]), 1.5 * k)
                            sh.finish(color=col, fill=col, width=.4 * k)
                    a, b = max(zip(pl["path"], pl["path"][1:]), key=lambda s: math.dist(*s))
                    if pl.get("size") and math.dist(a, b) * p > 45 * k:
                        sizes.append((((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), pl["size"].replace(" in", '"') if pl["size"].endswith(" in") else pl["size"]))
                for x in pl.get("rise") or []:
                    if not own and (x[3] < lv["elev"] + .1 or x[2] > min([u["elev"] for u in m["levels"] if u["elev"] > lv["elev"]], default=1e9) - .1):
                        continue
                    sh.draw_circle(X(x[:2]), max(3 * k, pl["w"] * p / 2))
                    sh.finish(color=col, fill=(1, 1, 1), width=1 * k)
                    sh.draw_circle(X(x[:2]), .9 * k)
                    sh.finish(color=col, fill=col, width=.3 * k)
            elif r["kind"] == "railing":
                sh.draw_polyline([X(a) for a in pl["path"]])
                sh.finish(color=INK, width=max(.9 * k, pl["w"] * p), closePath=False)
            elif r["kind"] == "beam":
                sh.draw_line(X(pl["a"]), X(pl["b"]))
                sh.finish(color=(.55, .35, .27), width=1.2 * k, dashes=f"[{8 * k} {3 * k}] 0")
        for c in heads:
            sh.draw_circle(c, 2.6 * k)
            sh.finish(color=(.75, .12, .1), fill=(1, 1, 1), width=.8 * k)
            sh.draw_circle(c, .7 * k)
            sh.finish(color=(.75, .12, .1), fill=(.75, .12, .1), width=.2 * k)
        if not svc:
            _cut_lines(sh, cuts, X, k)
            if not det:
                _detail_boxes(pg, sh, [d for d in m.get("details") or [] if d.get("level") == lv["id"]], X, k)
        sh.commit()
        for c in cuts if not svc else ():
            for q in (lambda w: (w[0], w[-1]))(bimcut.way(c)):
                _text_mid(pg, X(q), c["name"], 8 * k, font="hebo")
        for at, t in sizes:
            q = X(at)
            pg.draw_rect((q[0] - len(t) * 1.6 * k, q[1] - 3.4 * k, q[0] + len(t) * 1.6 * k, q[1] + 3.4 * k), color=None, fill=(1, 1, 1), fill_opacity=.8)
            _text_mid(pg, q, t, 5.5 * k)
        for a, _, name in lines:
            _text_mid(pg, a, name, 8 * k, font="hebo")
        tagged = m.get("tags") or {}
        for i, r in sol["els"].items():         # a stair that arrives here from below, seen through its opening
            a = r["plan"].get("arrow") if r["kind"] == "stair" and r["level"] != lv["id"] and not svc and p else None
            if a and len(a) > 1 and abs(r["z"][1] - lv["elev"]) < .6 and r["plan"].get("legs"):
                dn = pg.new_shape()
                over = [(f["plan"]["poly"], f["plan"].get("holes") or []) for _, f in R if f["kind"] == "floor" and abs(f["z"][1] - lv["elev"]) < 2]
                for u, v in r["plan"]["lines"]:
                    c = ((u[0] + v[0]) / 2, (u[1] + v[1]) / 2)
                    if over and not any(G.inside(c, q) and not any(G.inside(c, h) for h in hs) for q, hs in over):      # through an opening, or beside a floor that stops short of it
                        dn.draw_line(X(u), X(v))
                if dn.draw_cont:
                    dn.finish(color=SOFT, width=.45 * k)
                    dn.commit()
                e, b = X(a[-1]), X(a[-2])
                L = math.dist(e, b) or 1
                _text_mid(pg, (e[0] + (e[0] - b[0]) / L * 17 * k, e[1] + (e[1] - b[1]) / L * 7 * k), f"DN {r['q']['risers']:.0f}R", 5.5 * k, INK)
        for t in bim.bimunits.tags(m, sol):     # the numbers of rooms that repeat, beside their doors
            if t["level"] == lv["id"] and p:
                q, s = X(t["p"]), min(9, max(5.5, 1.1 * p)) * k
                w = s * (.32 * len(t["no"]) + .5)
                pg.draw_rect((q[0] - w, q[1] - s * .8, q[0] + w, q[1] + s * .8), color=INK, fill=(1, 1, 1), width=.7 * k)
                _text_mid(pg, q, t["no"], s, INK, font="hebo")
        for i, r in R:
            if r["kind"] == "room" and r["plan"].get("poly") and not (tagged.get("room") and not svc):
                e = E[i]
                small = min(10, max(5.5, math.sqrt(r["q"]["area"]) * p / 14)) * k if p else 8
                wide = max(len((e.get("name") or "Room")[:28]) * small * .3, 0 if svc else len(f"{marks[i]}  {r['q']['area']:,.0f} SF") * small * .24) + 1.5 * k      # lights over the words stay out of them
                q = X(e["p"])
                ring = [X(a) for a in r["plan"]["poly"]]
                if det:                     # an enlarged part names a room only where its words fit in what shows of it
                    ring = bimdetail.clip(ring, (0, 0, pg.rect.width, pg.rect.height))
                    fits = lambda c: all(G.inside((c[0] + x, c[1] + y), ring) for x in (-wide, wide) for y in (-1.2 * small, 1.2 * small))
                    if len(ring) < 3:
                        continue
                    q = next((c for c in (q, bimceil.middle(ring)) if fits(c)), None)
                    if q is None:
                        continue
                elif not (fits := lambda c: all(G.inside((c[0] + x, c[1] + y), ring) for x in (-wide, 0, wide) for y in (-1.2 * small, 1.2 * small)))(q):      # a wall drawn later, or a corner of the room, runs through the words
                    c, box = X(bimceil.middle(r["plan"]["poly"])), [f(a[j] for a in ring) for j in (0, 1) for f in (min, max)]
                    spots = [(box[0] + (box[1] - box[0]) * a / 24, box[2] + (box[3] - box[2]) * b / 24) for a in range(1, 24) for b in range(1, 24)]
                    q = c if fits(c) else min((s for s in spots if fits(s)), key=lambda s: math.dist(s, q), default=c if all(G.inside((c[0] + d, c[1]), ring) for d in (-wide, wide)) else q)
                    while small > 5.5 * k and not all(G.inside((q[0] + d, q[1]), ring) for d in (-wide, wide)):      # a long name in a narrow room
                        small, wide = small * .92, wide * .92
                pg.draw_rect((q[0] - wide, q[1] - small * 1.2, q[0] + wide, q[1] + small * (.1 if svc else 1.2)), color=None, fill=(1, 1, 1), fill_opacity=.85)
                _text_mid(pg, (q[0], q[1] - small * .6), (e.get("name") or "Room")[:28], small, SOFT if svc else INK, font="helv" if svc else "hebo")
                if svc:
                    continue
                _text_mid(pg, (q[0], q[1] + small * .7), f"{marks[i]}  {r['q']['area']:,.0f} SF", small * .85, SOFT)
            elif r["kind"] == "stair" and len(r["plan"]["arrow"]) > 1:      # which way is up, and how many risers
                a, b = (X(q) for q in r["plan"]["arrow"][:2])
                L = math.dist(a, b) or 1
                if not r["plan"]["legs"]:       # around a spiral the words go outside
                    c = X(r["plan"]["p"])
                    d = math.dist(a, c) or 1
                    a = [a[i] + (a[i] - c[i]) / d * (r["q"]["width"] / 2 * p + 13 * k) for i in (0, 1)]
                    b, L = a, 1
                _text_mid(pg, (a[0] - (b[0] - a[0]) / L * 17 * k, a[1] - (b[1] - a[1]) / L * 7 * k), f"UP {r['q']['risers']:.0f}R", 5.5 * k, INK)
        if tagged and not svc:
            taken = [(*X(q), 9 * k, 9 * k) for c in cuts for q in (lambda w: (w[0], w[-1]))(bimcut.way(c))]
            for a in notes:
                q = [X(a["p"])] if a["kind"] == "note" else [X(r[j]) for r in a["rows"] for j in "ab"]
                if a["kind"] == "note":
                    fs = NOTE_PT[a["size"]] * k
                    w, h = max(map(len, a["lines"])) * fs * .5, len(a["lines"]) * fs * 1.25
                    taken.append((q[0][0] + w / 2, q[0][1] - fs * .75 + h / 2, w / 2, h / 2))
                elif abs(a["u"][0] * a["u"][1]) < .02:
                    b = bimtags.bounds(q)
                    taken.append((b[0], b[1], b[2] + 3 * k, b[3] + 9 * k) if abs(a["u"][0]) > .5 else (b[0], b[1], b[2] + 9 * k, b[3] + 3 * k))
            if walls and not det:                      # the dimensions BidLine adds on two sides
                (ax, ay), (bx, by) = X((x0, y0)), X((x1, y1))
                taken += [((ax + bx) / 2, ay + d * p, (bx - ax) / 2, 9 * k) for d in (3, 6)] + [(ax - d * p, (ay + by) / 2, 9 * k, (ay - by) / 2) for d in (3, 6)]
            _tags(pg, m, R, E, marks, X, p, k, taken, part=bool(det))
        _marks(pg, notes, X, p, k)
        if m.get("clouds"):
            import bimrevs
            bimrevs.paint(pg, bimrevs.drawn(m, lv["id"]), X, k, INK)
        if det:
            return R
        if walls and not svc:   # overall and wall-to-wall dimensions on two sides
            wl = [E[i] for i, r in R if r["kind"] == "wall" and not E[i].get("bulge") and (r["z"][0] >= lv["elev"] - .6 or r["z"][1] >= lv["elev"] + 3)]
            xs = sorted({round(w["a"][0], 2) for w in wl if abs(w["a"][0] - w["b"][0]) < .01 and min(w["a"][1], w["b"][1]) < y0 + (y1 - y0) * .4})
            ys = sorted({round(w["a"][1], 2) for w in wl if abs(w["a"][1] - w["b"][1]) < .01 and min(w["a"][0], w["b"][0]) < x0 + (x1 - x0) * .4})
            for S, i in ((xs, 0), (ys, 1)):       # outside walls are dimensioned to their outside faces, the way a house is laid out
                for at, way in ((0, -1), (-1, 1)):
                    S[at:at + 1 or None] = [S[at] + way * max((T[w["type"]]["thick"] / 24 for w in wl if T[w["type"]].get("ext") and abs(w["a"][i] - w["b"][i]) < .01 and abs(w["a"][i] - S[at]) < .02), default=0)] if len(S) > 1 else S[at:]
            line = [(a["u"], a["rows"][0]["a"]) for a in notes if a["kind"] == "dim"]        # a side dimensioned by hand is left to that
            if any(abs(u[0]) > .99 and q[1] < y0 for u, q in line):
                xs = []
            if any(abs(u[1]) > .99 and q[0] < x0 for u, q in line):
                ys = []
            for a, b in zip(xs, xs[1:]):
                if b - a > 1.5:
                    _dim(sh, pg, (b, y0), (a, y0), 3, X, k)
            for a, b in zip(ys, ys[1:]):
                if b - a > 1.5:
                    _dim(sh, pg, (x0, a), (x0, b), 3, X, k)
            if len(xs) > 2:
                _dim(sh, pg, (xs[-1], y0), (xs[0], y0), 6, X, k)
            if len(ys) > 2:
                _dim(sh, pg, (x0, ys[0]), (x0, ys[-1]), 6, X, k)
        _bar(pg, area, p, k)
    if only is None:
        for lv in m["levels"]:              # ducts, pipes and heads get a sheet of their own over a light plan
            plan(lv, False)
            plan(lv, True)
    seen = {}
    if cuts:
        bodies, rooms = bimcut.own(sol), bim.cut_rooms(m, sol)
        for r, pos, lin, move, skip in beside if only is not None else ():
            bodies += bimcut.opened(r, pos, lin, move, skip, (), PLANTS)
        for c in cuts:
            if only is not None and not any(d.get("cut") == c["id"] for d in details):
                continue
            v = bimcut.view(bodies, c, m["levels"], m["grids"], rooms, picture=False)
            seen[c["id"]] = (c, v)
            if v["els"]:
                dress(m, sol, v, c)
                if only is None:
                    no += 1
                    cut_page(doc, size, no, project, c, v, [d for d in details if d.get("cut") == c["id"]])
    if details:
        no = _details(doc, size, no, project, m, details, plan, seen, beside)
    if only is None and m.get("layouts"):
        no = bimpaper.pages(B, doc, size, no, project, m, sol, plan, seen, site, lambda d: _detail_part(d, SIZES.get(size, SIZES["tabloid"])[0] / 1224, m, plan, seen, beside), picture)
    if only is not None:
        b = doc.tobytes(deflate=True, garbage=3)
        doc.close()
        return b
    _tables(doc, size, schedule_tables(m, sol, True), project, no)
    if not len(doc):
        _sheet(doc, size, "Empty model", 1, 1, project, "")
    b = doc.tobytes(deflate=True, garbage=3)
    doc.close()
    return b


# ---------------------------------------------------------------- tags
def _tag(pg, kind, x, y, mark, more, k, color=INK, bold=True):
    """One tag with its middle at x, y (page points): a framed mark with its lines under it, a room's name above."""
    import pymupdf
    w, h, fw, fh = tag_size(kind, mark, more, k)
    wide = lambda t, fs, b=0: pymupdf.get_text_length(t, fontname="hebo" if b else "helv", fontsize=fs)
    rows = [t.encode("latin-1", "replace").decode("latin-1") for t in more]
    top = y - h / 2
    if more:
        pg.draw_rect((x - w / 2, top, x + w / 2, top + h), color=None, fill=(1, 1, 1), fill_opacity=.8)
    if kind == "room":
        pg.insert_text((x - wide(rows[0], 8 * k, 1) / 2, top + 7.5 * k), rows[0], fontsize=8 * k, fontname="hebo", color=color)
        top, rows = top + 10.5 * k, rows[1:]
    if mark:
        q = bimtags.shape(kind, x, top + fh / 2, fw, fh)
        pg.draw_polyline(q + q[:1], color=color, fill=(1, 1, 1), width=.6 * k)
        _text_mid(pg, (x, top + fh / 2), mark, 7 * k, color, "hebo")
        top += fh
    for t in rows:
        top += 7.6 * k
        pg.insert_text((x - wide(t, 6.5 * k) / 2, top), t, fontsize=6.5 * k, fontname="helv", color=SOFT)


def tag_size(kind, mark, more, k):
    """A tag's width and height, and those of its frame, in page points."""
    import pymupdf
    fh = 10.5 * k if mark else 0
    fw = max(pymupdf.get_text_length(mark, fontname="hebo", fontsize=7 * k) + (9 if kind == "window" else 6) * k, 14 * k) if mark else 0
    wide = [pymupdf.get_text_length(t, fontname="hebo" if kind == "room" and not i else "helv", fontsize=(8 if kind == "room" and not i else 6.5) * k) for i, t in enumerate(more)]
    named = 10.5 * k if kind == "room" and more else 0
    return max([fw, *wide]), named + fh + 7.6 * k * (len(more) - bool(named)) + (1.5 * k if len(more) > bool(named) else 0), fw, fh


def _tags(pg, m, R, E, marks, X, p, k, taken, part=False):
    """Every tag of one level's plan. taken: boxes on the page to keep clear of."""
    t = m.get("tags") or {}
    off, moved = set(t.get("off") or []), t.get("moved") or {}
    todo, walls, taken = [], [], list(taken)
    rooms = [[X(q) for q in r["plan"]["poly"]] for _, r in R if r["kind"] == "room" and r["plan"].get("poly")]
    for i, r in R:
        pl = r["plan"]
        if r["kind"] == "wall":
            walls.append([X(q) for q in pl["poly"]])
        elif r["kind"] in ("column", "item", "stair") and pl.get("poly"):
            taken.append(bimtags.bounds([X(q) for q in pl["poly"]]))
        if r["kind"] in ("door", "window"):
            c, u, hw, ht = X(pl["c"]), (pl["u"][0], -pl["u"][1]), pl["w"] * p / 2, pl["t"] * p / 2
            leaf = 0 if r["kind"] == "window" or not pl["leaf"] else pl["w"] * p / pl["leaf"]
            swing = -1 if pl["flip"] & 1 else 1
            n = (u[1] * swing, -u[0] * swing)
            if leaf:
                taken.append((c[0] + n[0] * (ht + leaf / 2), c[1] + n[1] * (ht + leaf / 2), abs(u[0]) * hw + abs(n[0]) * leaf / 2, abs(u[1]) * hw + abs(n[1]) * leaf / 2))
            if not t.get(r["kind"]) or i in off:
                continue
            first = -swing if leaf else 1
            if r["kind"] == "window":                  # outside the building when one side is
                first = next((s for s in (1, -1) if not any(bim.G.inside((c[0] + u[1] * s * (ht + p), c[1] - u[0] * s * (ht + p)), q) for q in rooms)), 1)
            mark, more = bimtags.words(r["kind"], t[r["kind"]], marks[i], r["q"], feet)
            todo.append({"id": i, "c": c, "u": u, "hw": hw, "ht": ht, "leaf": leaf, "swing": swing, "first": first, "kind": r["kind"], "mark": mark, "more": more})
    for i, r in R:
        if r["kind"] == "room" and r["plan"].get("poly") and t.get("room") and i not in off:
            mark, more = bimtags.words("room", t["room"], marks[i], r["q"], feet, (E[i].get("name") or "Room")[:28])
            w, h, _, _ = tag_size("room", mark, [], k)
            at, ring = X(E[i]["p"]), [X(q) for q in r["plan"]["poly"]]
            if part:                                   # only what shows of the room, and its tag in the middle of that
                ring = bimdetail.clip(ring, (0, 0, pg.rect.width, pg.rect.height))
                if len(ring) < 3:
                    continue
                at = at if bim.G.inside(at, ring) else bimceil.middle(ring)
            todo.append({"id": i, "p": at, "poly": ring, "kind": "room", "mark": mark, "more": more, "small": (w, h)})
    for q in todo:
        q["w"], q["h"], _, _ = tag_size(q["kind"], q["mark"], q["more"], k)
        a, d = q.get("c") or q["p"], moved.get(q["id"])
        q["fixed"] = (a[0] + d[0] * p, a[1] - d[1] * p) if d else None
    at = bimtags.lay(todo, walls, taken, 2 * k)
    for q in todo:
        x, y, less = at[q["id"]]
        w, h = q["small"] if less else (q["w"], q["h"])
        a = q.get("c") or q["p"]
        if bim.G.inside((x, y), q["poly"]) if "poly" in q else math.dist((x, y), a) < q["ht"] + q["leaf"] + w + h:
            pass
        else:                                          # a line back to what it belongs to
            L = math.dist((x, y), a)
            s = min((w / 2) / max(1e-9, abs(a[0] - x)), (h / 2) / max(1e-9, abs(a[1] - y)), 1) * L
            pg.draw_line((x + (a[0] - x) / L * s, y + (a[1] - y) / L * s), a, color=SOFT, width=.5 * k)
        _tag(pg, q["kind"], x, y, q["mark"], [] if less else q["more"], k)


def dress(m, sol, v, c):
    """Adds the tags, notes and dimensions of a section's own to its view."""
    v["tags"] = bimtags.in_view(m, sol, v, c, bim.marks(m), feet)
    v["notes"] = bimnotes.drawn(m, c["id"])


# ---------------------------------------------------------------- sections and elevations
def cut_page(doc, size, no, project, c, v, details=()):
    """A section or elevation (bimcut.view) to scale on a sheet of its own."""
    import pymupdf
    W, H = SIZES.get(size, SIZES["tabloid"])
    k = W / 1224
    u0, z0, u1, z1 = v["box"]
    lv = [l for l in v["levels"] if z0 - 1.5 < l["z"] < z1 + 1.5]
    more = [q for a in v.get("notes") or [] for q in ([a["p"]] if a["kind"] == "note" else [q for r in a["rows"] for q in (r["a"], r["b"])])]      # the sheet holds what is written beside the building
    if more:
        u0, z0, u1, z1 = min([u0] + [q[0] - 1 for q in more]), min([z0] + [q[1] - 1 for q in more]), max([u1] + [q[0] + 1 for q in more]), max([z1] + [q[1] + 1 for q in more])
    guess = (44 * k + 24 * k, 44 * k + 34 * k, W - 44 * k - (278 if v.get("groups") else 128) * k, H - 104 * k)      # room for level names, grid bubbles and a legend
    p, label, X = _fit((u0, min([z0] + [l["z"] for l in lv]), u1, max([z1] + [l["z"] for l in lv])), guess)
    pg, area, k = _sheet(doc, size, bimcut.title(c, v), no, 0, project, label)
    if v.get("groups") and v.get("img"):
        (ax, ay), (bx, by) = X((v["ibox"][0], v["ibox"][3])), X((v["ibox"][2], v["ibox"][1]))
        pg.insert_image((ax, ay, bx, by), stream=base64.b64decode(v["img"]), keep_proportion=False)
        _legend(pg, v["groups"], "Colors", area[2] - 130 * k, area[1], k, area[3])
    _cut_draw(pg, v, X, p, k, lv, u0, z0, u1, z1, details)
    _bar(pg, area, p, k)


def _cut_draw(pg, v, X, p, k, lv, u0, z0, u1, z1, details=(), box=False):
    """The view on a page. u0 to z1: what the page shows; box: an enlarged part, with nothing written beside it."""
    import pymupdf
    sh = pg.new_shape()
    top, right = X((u0, max([z1] + [l["z"] for l in lv])))[1], X((u1, 0))[0]
    for g in v["grids"]:
        x = X((g["u"], 0))[0]
        sh.draw_line((x, top - 14 * k), (x, X((0, z0))[1] + 6 * k))
        sh.finish(color=LINE, width=.5 * k, dashes=f"[{9 * k} {3 * k} {2 * k} {3 * k}] 0")
        if not box:
            sh.draw_circle((x, top - 22 * k), 8 * k)
            sh.finish(color=SOFT, fill=(1, 1, 1), width=.7 * k)
    for l in lv:
        y = X((0, l["z"]))[1]
        sh.draw_line((X((u0, 0))[0] - 16 * k, y), (right + 22 * k, y))
        sh.finish(color=LINE, width=.5 * k, dashes=f"[{12 * k} {4 * k} {3 * k} {4 * k}] 0")
    small = {"duct", "pipe", "railing", "stair", "item"}
    groups = {}
    for n, *q in v["lines"]:
        groups.setdefault(v["els"][n][1] in small, []).append(q)
    for thin, rows in groups.items():
        for a, b, d, e in rows:
            if math.hypot(d - a, e - b) * p > .3:
                sh.draw_line(X((a, b)), X((d, e)))
        sh.finish(color=SOFT if thin else (.25, .31, .36), width=(.3 if thin else .45) * k, lineCap=1)
    edge = []
    for q in v["cut"]:
        col = [int(q["c"][j:j + 2], 16) / 255 for j in (1, 3, 5)]
        for r in q["rings"]:
            if v.get("jogs"):
                for a, b in zip(r, r[1:] + r[:1]):
                    if not (abs(a[0] - b[0]) < .002 and any(abs(a[0] - u) < .002 for u in v["jogs"])):
                        edge.append((a, b))
            sh.draw_polyline([X(a) for a in r + r[:1]])
        sh.finish(color=None if v.get("jogs") else INK, fill=col if v.get("groups") else [.45 * x + .5 for x in col], width=.7 * k, even_odd=True)
    for n, a, b, d, e in v["loose"]:
        sh.draw_line(X((a, b)), X((d, e)))
    for a, b in edge:
        sh.draw_line(X(a), X(b))
    if v["loose"] or edge:
        sh.finish(color=INK, width=.7 * k, lineCap=1)
    for u in v.get("jogs") or []:               # where the cut steps: a mark above and below the drawing
        for y, s in ((X((0, v["box"][3]))[1], -1), (X((0, v["box"][1]))[1], 1)):
            sh.draw_line((X((u, 0))[0], y + s * 4 * k), (X((u, 0))[0], y + s * 13 * k))
        sh.finish(color=INK, width=1 * k)
    _detail_boxes(pg, sh, details, X, k)
    sh.commit()
    if box:
        for l in lv:
            y = X((0, l["z"]))[1]
            if 12 * k < y < X((0, z0))[1] - 4 * k:
                w = pymupdf.get_text_length(l["name"][:22], fontname="hebo", fontsize=6.5 * k)
                pg.draw_rect((right - w - 7 * k, y - 9 * k, right - 3 * k, y - .8 * k), color=None, fill=(1, 1, 1), fill_opacity=.85)
                pg.insert_text((right - w - 5 * k, y - 2.5 * k), l["name"][:22], fontsize=6.5 * k, fontname="hebo", color=SOFT)
    for g in v["grids"] if not box else ():
        _text_mid(pg, (X((g["u"], 0))[0], top - 22 * k), g["name"], 8 * k, font="hebo")
    last = None
    for l in [] if box else sorted(lv, key=lambda l: -l["z"]):
        y = X((0, l["z"]))[1]
        if last is not None and y - last < 17 * k:
            continue
        last = y
        pg.insert_text((right + 26 * k, y - 1.5 * k), l["name"][:22], fontsize=7.5 * k, fontname="hebo", color=INK)
        pg.insert_text((right + 26 * k, y + 7.5 * k), feet(l["z"]), fontsize=7 * k, fontname="helv", color=SOFT)
    taken = []
    for t in v.get("tags") or []:
        w, h, _, _ = tag_size(t["kind"], t["mark"], t["more"], k)
        s = k if w < t["w"] * p * 1.6 else .7 * k
        x, y = X((t["u"], t["z"]))
        w, h, _, _ = tag_size(t["kind"], t["mark"], t["more"] if s == k else [], s)
        taken.append((x, y, w / 2, h / 2))
        _tag(pg, t["kind"], x, y, t["mark"], t["more"] if s == k else [], s)
    for r in v["rooms"]:
        fs = min(8 * k, r["w"] * p / max(6, len(r["name"])) * 1.6)
        if fs < 3.5 * k:
            continue
        x, y = X((r["u"], r["z"]))
        w = pymupdf.get_text_length(r["name"], fontname="hebo", fontsize=fs)
        x, y = bimtags.beside((x, y), w / 2 + 2 * k, fs * .8, r["w"] * p, p, taken)
        pg.draw_rect((x - w / 2 - 2 * k, y - fs * .8, x + w / 2 + 2 * k, y + fs * .8), color=None, fill=(1, 1, 1), fill_opacity=.8)
        _text_mid(pg, (x, y), r["name"], fs, font="hebo")
    _marks(pg, v.get("notes") or [], X, p, k)


def _detail_boxes(pg, sh, rows, X, k):
    """The boxes of enlarged details on the drawing they are taken from, each with its number."""
    for d in rows:
        (ax, ay), (bx, by) = X((d["box"][0], d["box"][3])), X((d["box"][2], d["box"][1]))
        r = min(8 * k, (bx - ax) / 4, (by - ay) / 4)
        sh.draw_rect((ax, ay, bx, by), radius=min(.5, r / max(1e-6, min(bx - ax, by - ay))))
        sh.finish(color=INK, width=1 * k, dashes=f"[{6 * k} {3 * k}] 0")
        c = (bx + 13 * k, ay - 5 * k)
        sh.draw_line((bx - r * .3, ay + r * .3), c)
        sh.finish(color=INK, width=.7 * k)
        sh.draw_circle(c, 8.5 * k)
        sh.finish(color=INK, fill=(1, 1, 1), width=.9 * k)
        w = len(d["no"]) * 2.3 * k
        sh.insert_text((c[0] - w, c[1] + 2.8 * k), d["no"], fontsize=8 * k, fontname="hebo", color=INK)


def _detail_part(d, k, m, plan, seen, beside=(), n=1):
    """One enlarged detail with its number, title and the list of what is in it, as a page of its own: (the page's document,
    the room it asks for on a detail sheet, its own size)."""
    import pymupdf
    LV = {l["id"]: l for l in m["levels"]}
    refs = {r["id"]: r for r, *_ in beside}
    if True:
        b = d["box"]
        p, label = bimdetail.size(d, k, n)
        w, h = (b[2] - b[0]) * p, (b[3] - b[1]) * p
        part = pymupdf.open()                       # drawn on a page of its own size, whose edges cut off the rest
        one = part.new_page(width=w, height=h)
        X = lambda q, b=b, p=p: ((q[0] - b[0]) * p, (b[3] - q[1]) * p)
        if d.get("cut"):
            c, v = seen[d["cut"]]
            _cut_draw(one, v, X, p, k, [l for l in v["levels"] if b[1] < l["z"] < b[3]], b[0], b[1], b[2], b[3], box=True)
            hits, where = bimdetail.on_cut(v, b), bimcut.title(c, v)
        else:
            lv, hits = LV[d["level"]], []
            sh = one.new_shape()
            for r, pos, _, move, skip in beside:
                z = lv["elev"] + CUT - move[2]
                for kind, S in plan_lines(r, pos, z, skip).items():
                    ink, wd = _PEN[kind]
                    S = S + np.asarray(move[:2])
                    S = S[(S.max(axis=1) > b[:2]).all(axis=1) & (S.min(axis=1) < b[2:]).all(axis=1)][:MAX_SEGS]
                    for q in S:
                        sh.draw_line(X(q[0]), X(q[1]))
                    if len(S):
                        sh.finish(color=ink, width=wd * k, lineCap=1)
                gone = set(skip)
                for n, e in enumerate(r["els"]):
                    x = e.get("box")
                    if x and n not in gone and e["kind"] in _PEN and x[0][2] < z < x[1][2] and not PLANTS.search(e["type"]):
                        o = [max(x[0][j] + move[j], b[j]) for j in (0, 1)] + [min(x[1][j] + move[j], b[j + 2]) for j in (0, 1)]
                        if o[2] - o[0] > .02 and o[3] - o[1] > .02:
                            hits.append(((r["id"], n), (o[2] - o[0]) * (o[3] - o[1]), [(o[0] + o[2]) / 2, (o[1] + o[3]) / 2]))
            sh.commit()
            hits += bimdetail.on_plan(plan(lv, False, (one, p, X)) or [], b, lv["elev"])
            where = f"{lv['name']} plan"
        rows = bimdetail.names(hits, m, refs)
        for r, (at, c) in zip(rows, bimdetail.flags(rows, X, w, h, k)):
            one.draw_line(at, c, color=INK, width=.6 * k)
            one.draw_circle(at, 1.3 * k, color=INK, fill=INK, width=.2 * k)
            one.draw_circle(c, 7 * k, color=INK, fill=(1, 1, 1), width=.8 * k)
            _text_mid(one, c, str(r["n"]), 7 * k, font="hebo")
        full = (w + (bimdetail.LIST + 26) * k, h + 46 * k)
        whole = (full[0], max(h, 60 * k) + 46 * k)
        out = pymupdf.open()
        pg = out.new_page(width=whole[0], height=whole[1])
        x0 = y0 = 0
        pg.show_pdf_page(pymupdf.Rect(x0, y0, x0 + w, y0 + h), part, 0)
        part.close()
        pg.draw_rect((x0, y0, x0 + w, y0 + h), color=INK, width=.9 * k)
        c = (x0 + 11 * k, y0 + h + 17 * k)
        pg.draw_circle(c, 10 * k, color=INK, width=1.1 * k)
        _text_mid(pg, c, d["no"], 9 * k, font="hebo")
        pg.insert_text((x0 + 27 * k, y0 + h + 14 * k), d.get("title") or f"Part of {where}", fontsize=9.5 * k, fontname="hebo", color=INK)
        pg.insert_text((x0 + 27 * k, y0 + h + 25 * k), f"{label}" + (f"    from {where}" if d.get("title") else ""), fontsize=7.5 * k, fontname="helv", color=SOFT)
        y, xt = y0 + 7 * k, x0 + w + 9 * k
        for r in rows:
            lines = [(t, "hebo", 7) for t in _wrap(r["name"], (bimdetail.LIST - 14) * k, 7 * k, "hebo")[:2]] + [(t, "helv", 6.2) for q in r["lines"][:4] for t in _wrap(q, (bimdetail.LIST - 14) * k, 6.2 * k)[:2]]
            if y + len(lines) * 7.6 * k > y0 + max(h, 60 * k) + 34 * k:
                pg.insert_text((xt, y), "and more", fontsize=6.2 * k, fontname="helv", color=SOFT)
                break
            pg.insert_text((xt, y), str(r["n"]), fontsize=7 * k, fontname="hebo", color=INK)
            for t, f, s in lines:
                pg.insert_text((xt + 13 * k, y), t, fontsize=s * k, fontname=f, color=INK if f == "hebo" else SOFT)
                y += 7.6 * k
            y += 3 * k
        return out, full, whole


def _details(doc, size, no, project, m, details, plan, seen, beside=()):
    """The enlarged details, as many to a sheet as fit at their scales. Returns the number of the last sheet."""
    import pymupdf
    W, _ = SIZES.get(size, SIZES["tabloid"])
    k = W / 1224
    pg = None
    for d in details:
        part, full, whole = _detail_part(d, k, m, plan, seen, beside, len(details))
        if pg is not None and x0 + full[0] > area[2] + 20 * k:      # the next row
            x0, y0, tall = area[0], y0 + tall, 0
        if pg is None or y0 + full[1] > area[3] + 40 * k:
            no += 1
            pg, area, _ = _sheet(doc, size, "Enlarged details", no, 0, project, "as noted")
            x0, y0, tall = area[0], area[1], 0
        pg.show_pdf_page(pymupdf.Rect(x0, y0, x0 + whole[0], y0 + whole[1]), part, 0)
        part.close()
        x0, tall = x0 + full[0], max(tall, full[1])
    return no


def _wrap(text, wide, size, font="helv"):
    import pymupdf
    out, now = [], ""
    for w in text.split():
        t = f"{now} {w}".strip()
        if now and pymupdf.get_text_length(t, fontname=font, fontsize=size) > wide:
            out.append(now)
            now = w
        else:
            now = t
    return out + [now] if now else out


def cut_pdf(c, v, project, size="tabloid"):
    """One view as a PDF of one sheet."""
    import pymupdf
    doc = pymupdf.open()
    cut_page(doc, size, 1, project, c, v)
    b = doc.tobytes(deflate=True, garbage=3)
    doc.close()
    return b


def _legend(pg, groups, head, x, y, k, low):
    """The colors and what they stand for, from the top left corner x, y down to low."""
    pg.insert_text((x, y + 8 * k), head, fontsize=9 * k, fontname="hebo", color=INK)
    y += 18 * k
    for n, g in enumerate(groups):
        if y > low - 14 * k and n < len(groups) - 1:
            pg.insert_text((x, y + 7 * k), f"and {len(groups) - n} more", fontsize=7.5 * k, fontname="helv", color=SOFT)
            break
        pg.draw_rect((x, y, x + 9 * k, y + 9 * k), color=SOFT, fill=[int(g["color"][j:j + 2], 16) / 255 for j in (1, 3, 5)], width=.4 * k)
        pg.insert_text((x + 14 * k, y + 5 * k), g["name"][:34] + ("..." if len(g["name"]) > 34 else ""), fontsize=7.5 * k, fontname="helv", color=INK)
        pg.insert_text((x + 14 * k, y + 13 * k), f"{g['n']:,} object{'s' if g['n'] != 1 else ''}" + (f", ${g['cost']:,.0f}" if g.get("cost") else ""), fontsize=6.5 * k, fontname="helv", color=SOFT)
        y += 19 * k


def picture_pdf(png, title, project, colors=None, size="tabloid"):
    """A picture of the 3D view on a sheet, with the legend of its colors."""
    import pymupdf
    from PIL import Image, ImageChops
    head, _, data = png.partition(",")
    if not re.match(r"^data:image/(png|jpeg);base64$", head) or len(data) > 40_000_000:
        raise bim.ModelError("That picture could not be read.")
    doc = pymupdf.open()
    pg, a, k = _sheet(doc, size, title, 1, 1, project, "")
    side = 150 * k if colors else 0
    try:
        img = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
        box = ImageChops.difference(img, Image.new("RGB", img.size, (255, 255, 255))).getbbox()      # the empty edges off, so the building fills the sheet
        f = io.BytesIO()
        (img.crop(box) if box else img).save(f, "PNG", compress_level=3)
        pg.insert_image((a[0], a[1], a[2] - side, a[3] + 14 * k), stream=f.getvalue(), keep_proportion=True)
    except Exception:           # a broken picture: PIL and pymupdf raise their own kinds
        raise bim.ModelError("That picture could not be read.") from None
    if colors:
        _legend(pg, colors["groups"], bimcolor.WAYS[colors["by"]], a[2] - side + 12 * k, a[1], k, a[3])
    b = doc.tobytes(deflate=True, garbage=3)
    doc.close()
    return b


def _cut_lines(sh, cuts, X, k):
    """The section and elevation lines on a plan, each with its letter and the way it looks."""
    for c in cuts:
        line = [X(q) for q in bimcut.way(c)]
        a, b = X(c["a"]), X(c["b"])
        L = math.dist(a, b)
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        n = (u[1], -u[0])                       # the way the eye looks, on the page
        sh.draw_polyline(line)
        sh.finish(color=INK, width=.8 * k, dashes=f"[{14 * k} {4 * k} {3 * k} {4 * k}] 0", closePath=False)
        for j, q in enumerate(line[1:-1]):
            for o in (line[j], line[j + 2]):       # its corners in full
                d = math.dist(q, o) or 1
                sh.draw_line(q, [q[i] + (o[i] - q[i]) / d * min(d, 7 * k) for i in (0, 1)])
            sh.finish(color=INK, width=1.6 * k, lineCap=1)
        for e in (line[0], line[-1]):
            sh.draw_polyline([(e[0] + s * u[0] * 11 * k + t * n[0] * k, e[1] + s * u[1] * 11 * k + t * n[1] * k) for s, t in ((-1, 0), (0, 17), (1, 0))])
            sh.finish(color=INK, fill=INK, width=.4 * k)
            sh.draw_circle(e, 8.5 * k)
            sh.finish(color=INK, fill=(1, 1, 1), width=.8 * k)


# ---------------------------------------------------------------- opened buildings
def section(tris, z):
    """The lines where a level cut at height z passes through triangles: (n, 2, 2), and the triangle each came from."""
    d = tris[:, :, 2] - z
    d = np.where(np.abs(d) < 1e-5, 1e-5, d)
    up = d > 0
    n = up.sum(axis=1)
    k = np.nonzero((n == 1) | (n == 2))[0]
    if not len(k):
        return np.zeros((0, 2, 2)), k
    t, dd, u = tris[k], d[k], up[k]
    lone = np.where(n[k] == 1, u.argmax(axis=1), (~u).argmax(axis=1))
    r = np.arange(len(k))
    a, da = t[r, lone], dd[r, lone]
    out = []
    for s in (1, 2):
        j = (lone + s) % 3
        b, db = t[r, j], dd[r, j]
        f = (da / (da - db))[:, None]
        out.append((a + (b - a) * f)[:, :2])
    return np.stack(out, axis=1), k


# how each kind is drawn when cut: (ink, width). Kinds left out are not drawn on a plan.
_PEN = {"Wall": (INK, 1.1), "Column": (INK, 1.1), "Curtain wall": (INK, .7), "Panel or plate": ((.2, .45, .62), .6), "Mullion or member": (INK, .5), "Door": (SOFT, .5), "Window": ((.2, .45, .62), .6), "Stair": (SOFT, .4), "Stair flight": (SOFT, .4),
        "Railing": (SOFT, .4), "Furniture": (LINE, .4), "Fixture or outlet": (SOFT, .4), "Plumbing fixture": (SOFT, .4), "Pipe": ((.31, .54, .29), .5), "Duct": ((.3, .61, .84), .6), "Other object": (LINE, .4), "Equipment": (SOFT, .4), "Systemfurnitureelement": (LINE, .4), "Part": (INK, .6),
        "Duct or pipe run": ((.3, .61, .84), .6), "Duct or pipe fitting": ((.3, .61, .84), .5)}
MAX_SEGS = 60000
PLANTS = re.compile(r"\brpc\b|\btree\b|shrub|planting|\bmass\b", re.I)     # people, plants and massing boxes only clutter a plan


def plan_lines(r, pos, z, skip=()):
    """An opened building cut at height z: {kind: array of lines (n, 2, 2)}."""
    out, skip = {}, set(skip)
    for n, e in enumerate(r["els"]):
        if n not in skip and e["tn"] and e["kind"] in _PEN and e["box"][0][2] < z < e["box"][1][2] and not PLANTS.search(e["type"]):
            s, _ = section(pos[e["t0"]:e["t0"] + e["tn"]].astype(np.float64), z)
            if len(s):
                out.setdefault(e["kind"], []).append(s)
    return {k: np.concatenate(v) for k, v in out.items()}


def ref_pdf(r, pos, size="tabloid", model=None, move=(0, 0, 0)):
    """model: the project's own model, whose notes and dimensions print on the plan of the same elevation; move: how far the
    opened building was moved to line up with it."""
    import pymupdf
    doc = pymupdf.open()
    project = r["name"]
    kinds = [e for e in r["els"] if e["tn"] and e["kind"] in _PEN and not PLANTS.search(e["type"])]
    body = [e["box"] for e in kinds if e["kind"] in ("Wall", "Column", "Curtain wall", "Panel or plate")] or [e["box"] for e in kinds] or [e["box"] for e in r["els"] if "box" in e]
    x0, y0, x1, y1 = min(b[0][0] for b in body), min(b[0][1] for b in body), max(b[1][0] for b in body), max(b[1][1] for b in body)
    no = 0
    lv = r["levels"]
    for n, l in enumerate(lv):
        nxt = lv[n + 1]["elev"] if n + 1 < len(lv) else l["elev"] + 12
        if nxt - l["elev"] < 5.5 and n + 1 < len(lv):   # a half level or a reference line: its plan would repeat the next one
            continue
        z = l["elev"] + CUT
        hit = [e for e in kinds if e["box"][0][2] < z < e["box"][1][2]]
        if sum(e["kind"] in ("Wall", "Column", "Curtain wall", "Panel or plate", "Duct", "Pipe", "Duct or pipe run") for e in hit) < 2:
            continue
        no += 1
        W, H = SIZES.get(size, SIZES["tabloid"])
        k = W / 1224
        own = next((q for q in (model or {}).get("levels", []) if abs(q["elev"] - l["elev"] - move[2]) < .5), None)
        notes = bim.annotations(model, None, own["id"]) if own and model.get("marks_on") else []
        more = [(q[0] - move[0], q[1] - move[1]) for a in notes for q in ([a["p"]] if a["kind"] == "note" else [q for w in a["rows"] for q in (w["a"], w["b"])])]
        p, label, X = _fit((min([x0 - 4] + [q[0] - 2 for q in more]), min([y0 - 4] + [q[1] - 2 for q in more]), max([x1 + 4] + [q[0] + 2 for q in more]), max([y1 + 4] + [q[1] + 2 for q in more])), (44 * k, 44 * k, W - 44 * k, H - 104 * k))
        pg, area, k = _sheet(doc, size, f"{l['name']} plan", no, 0, project, label)
        sh = pg.new_shape()
        left = MAX_SEGS
        cut = plan_lines(r, pos, z)
        lo, hi = np.array([x0 - 3, y0 - 3]), np.array([x1 + 3, y1 + 3])
        for kind, (ink, wd) in _PEN.items():
            S = cut.get(kind, np.zeros((0, 2, 2)))
            S = S[((S >= lo) & (S <= hi)).all(axis=(1, 2))]
            S = S[np.linalg.norm(S[:, 1] - S[:, 0], axis=1) * p > .25][:left]
            left -= len(S)
            if not len(S):
                continue
            for a, b in S:
                sh.draw_line(X(a), X(b))
            sh.finish(color=ink, width=wd * k, lineCap=1)
        sh.commit()
        taken = []      # numbered rooms are named first; an area drawn over them only where its name has room
        for e in sorted(r["els"], key=lambda e: -len(e.get("no") or "")):
            if e["kind"] == "Room" and e.get("box") and e["level"] == l["id"]:
                b = e["box"]
                q = X(((b[0][0] + b[1][0]) / 2, (b[0][1] + b[1][1]) / 2))
                w = (b[1][0] - b[0][0]) * p
                fs = max(3.2 * k, min(8 * k, w / 9))
                half = max(len(e["name"][:30]), 12) * fs * .3
                if any(abs(q[0] - x) < half + a and abs(q[1] - y) < (fs + b) * 1.05 for x, y, a, b in taken):
                    continue
                taken.append((q[0], q[1], half, fs))
                _text_mid(pg, (q[0], q[1] - fs * .6), e["name"][:30], fs, font="hebo")
                _text_mid(pg, (q[0], q[1] + fs * .7), f"{e.get('no', '').replace(e['name'], '').strip()[:12]}  {e['q'].get('area', 0):,.0f} SF".strip(), fs * .85, SOFT)
        _marks(pg, notes, lambda q, X=X: X((q[0] - move[0], q[1] - move[1])), p, k)
        _bar(pg, area, p, k)
    G = bim.groups(r)
    rows = [[g["kind"], g["type"], g["count"], _num(g["q"].get("length"), 0), _num(g["q"].get("area"), 0), _num(g["q"].get("volume"), 0)] for g in G]
    _tables(doc, size, [("Objects by type", ["Kind", "Type", "Count", "Length, ft", "Area, SF", "Volume, CF"], rows)], project, no)
    b = doc.tobytes(deflate=True, garbage=3)
    doc.close()
    return b


# ---------------------------------------------------------------- Excel
def _book(tabs):
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, cols, rows in tabs:
        title = re.sub(r"[\\/?*\[\]:]", " ", str(title))[:31].strip() or "Sheet"       # a schedule of your own can be named anything
        n = 1
        while title.lower() in {x.lower() for x in wb.sheetnames}:
            n += 1
            title = f"{title[:26]} ({n})"
        ws = wb.create_sheet(title)
        ws.append(cols)
        for r in rows:
            # text that starts like a formula stays text: type names come from files other people made
            ws.append([("'" + v if isinstance(v, str) and v[:1] in "=+-@" and len(v) > 1 else v) for v in r])
        for c in ws[1]:
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor="E8EEF3")
            c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "A2"
        if rows:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
        for i, c in enumerate(cols):
            ws.column_dimensions[get_column_letter(i + 1)].width = min(48, max(10, len(str(c)) + 2, *(len(str(r[i])) + 2 for r in rows[:300]))) if rows else 12
            for row in ws.iter_rows(min_row=2, min_col=i + 1, max_col=i + 1):
                if isinstance(row[0].value, float):
                    row[0].number_format = "#,##0.00"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def xlsx(m):
    sol = bim.solve(m, geometry=False)
    tabs = []
    for s in bim.schedules(m, sol):
        ph, names = s.get("phases"), bim.bimphase.NAMES
        tabs.append((s["title"], ["Mark", "Room" if s["kind"] == "room" else "Type", "Level", *(["Phase"] if ph else []), *s["cols"], *s["fin"]],
                     [[r["mark"], r["type"], r["level"], *([names[r.get("ph") or "new"]] if ph else []), *r["vals"], *(r.get("fin") or [])] for r in s["rows"]]))
    if m.get("lists"):
        import bimlists
        tabs = [(t["title"], t["head"], [r["cells"] for r in t["rows"]] + [t["total"]]) for t in bimlists.tables(m, bim.schedules(m, sol))] + tabs
    L = bim.lines(m, sol)
    tabs.append(("Quantities", ["Assembly", "Description", "Quantity", "Unit", "How it was reached"], [[r["code"], r["desc"], r["qty"], r["unit"], r["basis"]] for r in L]))
    return _book(tabs)


def ref_xlsx(r, own=()):
    lv = {l["id"]: l["name"] for l in r["levels"]}
    g = [[x["kind"], x["type"], x["count"], x["q"].get("length"), x["q"].get("area"), x["q"].get("volume"), x["check"]] for x in bim.groups(r)]
    o = [[e["kind"], e["name"], e["type"], lv.get(e["level"], ""), e.get("mat", ""), e["q"].get("length"), e["q"].get("width"), e["q"].get("height"), e["q"].get("area"), e["q"].get("volume"), "file" if e["src"] == "file" else "measured from its solid", "check" if e.get("check") else ""] for e in r["els"]]
    return _book([*own, ("By type", ["Kind", "Type", "Count", "Length, ft", "Area, SF", "Volume, CF", "To check"], g),
                  ("Objects", ["Kind", "Name", "Type", "Level", "Material", "Length, ft", "Width, ft", "Height, ft", "Area, SF", "Volume, CF", "Quantities from", "Note"], o)])
