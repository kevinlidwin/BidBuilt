"""Revisions of a building model's sheets: what changed after the drawings first went out.

model["revs"] is the list of revisions in the order they were issued, [{"id", "name" (what changed), "date" (as typed)}]; a
revision's number is its place in the list, from 1. model["clouds"] are the clouds drawn round what changed on a plan,
[{"id", "level", "a", "b" (two opposite corners, feet), "rev" (a revision's id)}]. Every sheet prints the newest revisions in
its title strip, and a plan prints its clouds, each with its revision's number in a triangle."""
import math
import re

import bim

_ID = re.compile(r"^[\w.:-]{1,60}$")
MOST = 30               # revisions kept
CLOUDS = 500
SHOWN = 3               # rows of the table in a title strip: the newest ones
SMALL = .5              # ft: a cloud is at least this wide and deep


def clean(revs, clouds, levels):
    """(revisions, clouds), every field checked. A cloud whose level or revision is gone goes with it."""
    out, ids = [], set()
    for r in revs[:MOST] if isinstance(revs, list) else []:
        if not isinstance(r, dict):
            continue
        i = str(r.get("id") or "")
        if not _ID.match(i) or i in ids:
            raise bim.ModelError("A revision repeats an id.")
        ids.add(i)
        name = " ".join(str(r.get("name") or "").split())[:80]
        out.append({"id": i, "name": name or f"Revision {len(out) + 1}", "date": " ".join(str(r.get("date") or "").split())[:20]})
    cl, seen = [], set()
    for c in clouds[:CLOUDS] if isinstance(clouds, list) else []:
        if not isinstance(c, dict) or c.get("level") not in levels or c.get("rev") not in ids:
            continue
        i = str(c.get("id") or "")
        if not _ID.match(i) or i in seen:
            raise bim.ModelError("A revision cloud repeats an id.")
        a, b = bim._pt(c.get("a"), "A revision cloud"), bim._pt(c.get("b"), "A revision cloud")
        lo, hi = [min(a[0], b[0]), min(a[1], b[1])], [max(a[0], b[0]), max(a[1], b[1])]
        if hi[0] - lo[0] < SMALL or hi[1] - lo[1] < SMALL:
            continue
        seen.add(i)
        cl.append({"id": i, "level": c["level"], "a": lo, "b": hi, "rev": c["rev"]})
    return out, cl


def rows(model):
    """The revisions as a table reads them: [{"no", "date", "name", "clouds"}], oldest first."""
    n = {}
    for c in model.get("clouds") or []:
        n[c["rev"]] = n.get(c["rev"], 0) + 1
    return [{"no": k, "date": r["date"], "name": r["name"], "clouds": n.get(r["id"], 0)} for k, r in enumerate(model.get("revs") or [], 1)]


def drawn(model, level):
    """One level's clouds: [{"id", "a", "b", "no"}]."""
    no = {r["id"]: k for k, r in enumerate(model.get("revs") or [], 1)}
    return [{"id": c["id"], "a": c["a"], "b": c["b"], "no": no[c["rev"]]} for c in model.get("clouds") or [] if c["level"] == level and c["rev"] in no]


class Named(str):
    """A project's name that carries the model's revisions to every sheet's title strip."""
    revs = ()


def named(project, model):
    p = Named(project)
    p.revs = rows(model)
    return p


def outline(x0, y0, x1, y1, r):
    """The points of a cloud round a box on paper: arcs of about r across that bulge outward, clockwise from the top left."""
    pts = []
    c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for i in range(4):
        a, b = c[i], c[(i + 1) % 4]
        L = math.dist(a, b)
        n = max(1, round(L / (2 * r)))
        d, h = ((b[0] - a[0]) / L, (b[1] - a[1]) / L), L / n / 2
        out = (d[1], -d[0])                     # to the left of the way round, which is outward on paper (y runs down)
        for j in range(n):
            m = (a[0] + d[0] * h * (2 * j + 1), a[1] + d[1] * h * (2 * j + 1))
            for s in range(8):
                t = math.pi * s / 8
                pts.append((m[0] - d[0] * h * math.cos(t) + out[0] * h * .8 * math.sin(t), m[1] - d[1] * h * math.cos(t) + out[1] * h * .8 * math.sin(t)))
    return pts + pts[:1]


def paint(pg, clouds, X, k, ink=(0, 0, 0)):
    """Draws a plan's clouds. X: feet on the plan to points on the page; k: the sheet's size against a tabloid sheet."""
    for c in clouds:
        (ax, ay), (bx, by) = X(c["a"]), X(c["b"])
        x0, x1, y0, y1 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
        pg.draw_polyline(outline(x0, y0, x1, y1, 5 * k), color=ink, width=.9 * k)
        s = 8 * k                               # the triangle sits on the top right corner
        cx, cy = x1 + s * .9, y0 - s * .9
        pg.draw_polyline([(cx, cy - s), (cx + s * .95, cy + s * .62), (cx - s * .95, cy + s * .62), (cx, cy - s)], color=ink, fill=(1, 1, 1), width=.8 * k)
        t = str(c["no"])
        pg.insert_text((cx - (2.1 if len(t) == 1 else 4.1) * k, cy + 3.2 * k), t, fontsize=7.5 * k, fontname="hebo", color=ink)


def title(pg, revs, x0, y0, x1, k, ink=(0, 0, 0), soft=(.35, .35, .35)):
    """The newest revisions in a sheet's title strip, between x0 and x1, from y0 down."""
    if not revs:
        return
    import pymupdf
    shown = revs[-SHOWN:]
    fs = 6.8 * k
    head = "Revisions" if len(revs) <= SHOWN else f"Revisions (the newest {SHOWN} of {len(revs)})"
    pg.insert_text((x0, y0 + 8 * k), head, fontsize=fs, fontname="hebo", color=soft)
    pg.draw_line((x0, y0 + 11 * k), (x1, y0 + 11 * k), color=soft, width=.4 * k)
    for n, r in enumerate(shown):
        y = y0 + (20.5 + 10.5 * n) * k
        pg.insert_text((x0, y), str(r["no"]), fontsize=fs, fontname="hebo", color=ink)
        pg.insert_text((x0 + 14 * k, y), r["date"].encode("latin-1", "replace").decode("latin-1"), fontsize=fs, fontname="helv", color=ink)
        t = r["name"].encode("latin-1", "replace").decode("latin-1")
        room = x1 - (x0 + 66 * k)
        while len(t) > 4 and pymupdf.get_text_length(t, fontname="helv", fontsize=fs) > room:
            t = t[:-4].rstrip() + "..."
        pg.insert_text((x0 + 66 * k, y), t, fontsize=fs, fontname="helv", color=ink)
