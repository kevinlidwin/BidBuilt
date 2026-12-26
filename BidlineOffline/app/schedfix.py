"""Corrections to the schedules read from the plans: a table that was missed is read inside a box drawn round it, and one that was misread gets
the right kind, columns and rows.

A correction is kept in the project by file and page as the whole table the way the estimator left it, with the ten versions before it. It takes
the place of what was read there, now and after the drawings are read again. When the sheet under it has changed it is set aside and shown, not
used. What was read stays in the sheet beside it, so every correction can be taken back."""
import copy
import hashlib
import re
import uuid

import pymupdf

import docintel
import docqa
import geometry
import schedpic
import schedtable
import schedules
import store

STEPS = 10
SHAPES = {"door": ("w", "h"), "window": ("w", "h"), "finish": ("room", "floor", "base", "walls", "ceiling")}
_SEEN = {}          # (project, sheet, file) -> its words: opening a set again for every change would take seconds


# ---------------------------------------------------------------- the sheet
def sheet(p, sid):
    s = next((s for s in schedules.live(p) if s["id"] == sid), None)
    if not s:
        raise ValueError("That sheet is not in this project any more.")
    return s


def _stored(p, pid, s):
    name = {f["name"]: f["stored"] for f in p.get("files") or []}.get(s.get("file"))
    if not name:
        raise ValueError("The drawing file is missing from the project folder. Add it again.")
    return store.project_path(pid, "files", name)


def _open(p, pid, s):
    try:
        doc = pymupdf.open(_stored(p, pid, s))
        return doc, geometry.upright(doc[s["page"] - 1])
    except (RuntimeError, OSError, IndexError):       # pymupdf's own errors are RuntimeErrors
        raise ValueError("The drawing file could not be opened.") from None


def words(p, pid, s):
    """The words of a sheet as they were when its schedules were read."""
    if s.get("text_method") in ("ocr", "lines"):
        return docqa.saved_words(pid, s["id"])
    k = (pid, s["id"], s.get("file"), s.get("page"))
    if k not in _SEEN:
        doc, page = _open(p, pid, s)
        with doc:
            _SEEN[k] = schedpic.showing(page, page.get_text("words"))
        while len(_SEEN) > 600:
            _SEEN.pop(next(iter(_SEEN)))
    return _SEEN[k]


def forget(pid):
    for k in [k for k in _SEEN if k[0] == pid]:
        del _SEEN[k]


def _in(ws, b):
    return [w for w in ws if b[0] <= (w[0] + w[2]) / 2 <= b[2] and b[1] <= (w[1] + w[3]) / 2 <= b[3]]


def _print(p, pid, s, box):
    """What the sheet says inside a box, short enough to keep: it tells later whether the sheet has changed there."""
    ws = _in(words(p, pid, s), box)
    if len(ws) > 4:
        return "w" + hashlib.sha1(" ".join(sorted(w[4] for w in ws)).encode()).hexdigest()
    h = hashlib.sha1()
    with open(_stored(p, pid, s), "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return "f" + h.hexdigest()


# ---------------------------------------------------------------- reading inside a box
def _held(segs, b):
    """The ruled lines cut off at the box."""
    out = []
    for x0, y0, x1, y1 in segs:
        a, c = max(min(x0, x1), b[0]), min(max(x0, x1), b[2])
        d, e = max(min(y0, y1), b[1]), min(max(y0, y1), b[3])
        if a <= c and d <= e and (c - a > 2 or e - d > 2):
            out.append((a, d, c, e))
    return out


def _title(lines, kind):
    """(line, kind) of the table's own title in the box, or (None, kind)."""
    named = schedtable.titles(lines)
    if named:
        box, text, k = min(named, key=lambda t: t[0][1])
        return (*box, text), k
    top = sorted(lines, key=lambda ln: ln[1])[:3]
    for ln in top:
        level = [o for o in lines if o is not ln and abs(o[1] + o[3] - ln[1] - ln[3]) < ln[3] - ln[1]]
        if not level and 3 < len(ln[4]) < 80 and re.search(r"[A-Za-z]{3}", ln[4]):
            return ln, schedtable.kind_of(ln[4]) or kind
    return None, kind


def _grid(ws, segs, box, title):
    """A ruled table by its lines alone, whatever its headings are called: {columns, rows, bbox} or None."""
    rules = schedtable.Rules(segs, None, ws)
    ws = [w for w in ws if not title or (w[1] + w[3]) / 2 > title[3]]
    if not ws:
        return None
    x0, x1 = box[0], box[2]
    ys = [y for y in rules.level(x0, x1, title[1] if title else box[1], box[3] + 1, .4)]
    for lines in (ys, sorted({title[3] if title else box[1], *ys, box[3]})):        # the box may leave the outer lines out
        bands = [(a, b, rules.upright(x0, x1, (a + b) / 2)) for a, b in zip(lines, lines[1:]) if b - a > 4]
        bands = [b for b in bands if len(b[2]) >= 3]
        if len(bands) > 1:
            break
    if len(bands) < 2:
        return None
    many = max(len(b[2]) for b in bands)
    edges = max((b for b in bands if len(b[2]) >= .8 * many), key=lambda b: sum(1 for o in bands if len(o[2]) == len(b[2])))[2]
    low = [w for w in ws if w[1] > bands[0][0] - 1 and w[3] < bands[-1][1] + 1]
    if sum(1 for w in low if w[2] <= edges[0] + 1) > 1:         # no line at the outer sides
        edges = [box[0] - 1, *edges]
    if sum(1 for w in low if w[0] >= edges[-1] - 1) > 1:
        edges = [*edges, box[2] + 1]
    cells = lambda a, b: [schedtable._text([w for w in ws if p <= (w[0] + w[2]) / 2 < q and a <= (w[1] + w[3]) / 2 < b]) for p, q in zip(edges, edges[1:])]
    got = [(a, b, cells(a, b)) for i, (a, b, u) in enumerate(bands) if i < 4 or len(u) >= .5 * len(edges)]       # notes under the table have few lines or none
    heads = 0
    for i, (_, _, c) in enumerate(got[:4]):       # the headings can stand in two or three rows
        full = [x for x in c if x]
        if full and sum(1 for x in full if schedtable._headword(x)) >= .5 * len(full) and not any(re.fullmatch(r"[A-Z]{1,4}-?\d{1,3}[A-Z]?", x) for x in c[:2]):
            heads = i + 1
        elif full:
            break
    heads = heads or 1
    names = [" ".join(x for x in col if x) for col in zip(*[c for _, _, c in got[:heads]])]
    rows = [{"y0": a, "y1": b, "cells": c, "spill": [], "guessed": False} for a, b, c in got[heads:] if any(c) and not re.match(r"NOTES?\b", " ".join(c).strip(), re.I)]
    if not rows:
        return None
    return {"columns": [{"name": n, "over": []} for n in names], "rows": rows, "bbox": [round(v, 1) for v in (edges[0], title[1] if title else got[0][0], edges[-1], rows[-1]["y1"])]}


def _spread(ws, box, title):
    """A table with no lines: the columns by the empty strips between them, and a row for each line that starts in the first column."""
    ws = [w for w in ws if not title or (w[1] + w[3]) / 2 > title[3]]
    lines = schedtable._lines(ws)
    if len(lines) < 4:
        return None
    by = []
    for ln in sorted(lines, key=lambda ln: (ln[1] + ln[3]) / 2):
        if by and abs((by[-1][0][1] + by[-1][0][3]) - (ln[1] + ln[3])) < .9 * (ln[3] - ln[1]):
            by[-1].append(ln)
        else:
            by.append([ln])
    tall = sorted(ln[3] - ln[1] for ln in lines)[len(lines) // 2]
    x, free, cuts = box[0], [], [box[0]]
    step = 1.5
    while x < box[2]:
        free.append(sum(1 for r in by if any(ln[0] < x < ln[2] for ln in r)) <= .06 * len(by))
        x += step
    run = 0
    began = False
    for i, f in enumerate([*free, False]):
        if f:
            run += 1
            continue
        if run * step > .8 * tall and began and i < len(free):
            cuts.append(box[0] + (i - run / 2) * step)
        run, began = 0, True
    cuts.append(box[2] + 1)
    if len(cuts) < 3:
        return None
    cell = lambda r, a, b: " ".join(ln[4] for ln in sorted(r) if a <= (ln[0] + ln[2]) / 2 < b)
    rows = [(min(ln[1] for ln in r), max(ln[3] for ln in r), [cell(r, a, b) for a, b in zip(cuts, cuts[1:])]) for r in by]
    heads = 1
    while heads < min(3, len(rows) - 1) and sum(1 for c in rows[heads][2] if c and schedtable._headword(c)) >= .6 * max(1, sum(1 for c in rows[heads][2] if c)):
        heads += 1
    names, body = [" ".join(x for x in col if x) for col in zip(*[c for _, _, c in rows[:heads]])], []
    for a, b, c in rows[heads:]:
        if body and not c[0]:           # the text of the row above goes on
            body[-1]["cells"] = [" ".join(x for x in q if x) for q in zip(body[-1]["cells"], c)]
            body[-1]["y1"] = b
        else:
            body.append({"y0": a, "y1": b, "cells": c, "spill": [], "guessed": True})
    return {"columns": [{"name": n, "over": []} for n in names], "rows": body, "bbox": [round(v, 1) for v in box]} if body else None


def _whole(sch):
    """How much of a table makes sense: the rows with a mark, and a little for the columns."""
    marks = [e["mark"] for e in sch["entries"] if e["mark"]]
    good = sum(1 for m in marks if re.fullmatch(r"(?=.*[A-Z0-9])[A-Z0-9][A-Z0-9 ./-]{0,11}", m, re.I))
    return good + .5 * (len(marks) - good) + .02 * len(sch["columns"])


def inside(page, ws, box, kind="", how="pdf", td=None):
    """The schedules in a box on a sheet, as schedules.read gives them. kind: what the estimator says it lists, "" when that is left to the title."""
    box = [max(0, box[0]), max(0, box[1]), min(page.rect.width, box[2]), min(page.rect.height, box[3])]
    got, picture = schedtable.tidied(_in(ws, box)), how == "ocr"
    segs = _held(schedtable.segments(page.get_drawings())[0], box)
    if len(got) < 6 or how == "lines":
        seen, lines = schedpic.look(page, (box[0], box[1], box[2], box[1]), td, clip=pymupdf.Rect(box), whole=True)
        if len(seen) > len(got) or how == "lines" and seen:
            got, picture = seen, True
        segs = segs if len(segs) > len(lines) else lines
    elif picture and len(segs) < 6:         # a scan: its ruled lines are in the picture too
        segs = schedpic.look(page, (box[0], box[1], box[2], box[1]), td, clip=pymupdf.Rect(box), whole=True)[1]
    if len(got) < 4:
        return []
    lines = schedtable._lines(got)
    title, guess = _title(lines, "")
    found = []
    drawn = [{"rect": None, "items": [("l", a[:2], a[2:]) for a in segs]}]
    for t in schedtable.read(got, drawn, page.rect.width, page.rect.height):
        found.append(t)
    way = [found] if found else []
    for one in (_grid(got, segs, box, title), _spread(got, box, title) if len(segs) < 8 else None):
        if one:
            named = guess if guess not in ("", "unsure", "other", "untitled") else ""
            way.append([{**one, "title": title[4] if title else "", "ruled": True, "top": one["bbox"][1],
                         "kind": kind or named or schedtable.kind_by_heads([c["name"] for c in one["columns"]]) or "equipment"}])
    best, top = [], 0
    for ts in way:
        out = []
        for t in ts:
            m = schedules.meaning({**copy.deepcopy(t), "kind": kind or t["kind"], "picture": picture})
            if m:
                out.append(m)
        n = sum(_whole(m) for m in out)
        if n > 1.15 * top:
            best, top = out, n
    return best


# ---------------------------------------------------------------- corrections
def _over(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def _area(b):
    return max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))


def _covers(f, b):
    """Whether a correction stands in the place of a table read at b."""
    if f.get("drawn"):
        return _over(f["box"], b) > .5 * _area(b)
    return _over(f["box"], b) > .5 * max(_area(b), _area(f["box"]))


def tid(s, x):
    """What a table goes by on the page: its correction, or its place on the sheet."""
    return x.get("fix") or f"{s['id']}:{round(x['bbox'][0])}:{round(x['bbox'][1])}:{round(x['bbox'][3])}"


def _mine(p, s):
    return [f for f in p.get("schedule_fixes") or [] if (f["file"], f["page"]) == (s.get("file"), s.get("page")) and not f.get("stale")]


def lay(p, s):
    """The corrections of a sheet put over what was read."""
    mine = _mine(p, s)
    read = s.pop("schedules_read", None)
    read = s.get("schedules") or [] if read is None else read
    if mine:
        s["schedules_read"] = read
        s["schedules"] = [x for x in read if not any(_covers(f, x["bbox"]) for f in mine)] + [{**copy.deepcopy(t), "fix": f["id"]} for f in mine for t in ([f["table"]] if f["table"] else [])]
    else:
        s["schedules"] = read


def recount(p, pid):
    """The marks counted on the plans once more, with the tables as they are now."""
    use = [s for s in p.get("sheets") or [] if s.get("kind") == "drawing"]
    ws = {}
    for s in use:
        try:
            ws[s["id"]] = words(p, pid, s)
        except ValueError:
            ws[s["id"]] = []
    schedules.settle(use, ws)
    schedules.number_rooms(use, ws)


def _keep(p, pid, s, box, table, drawn=False, fix=None, typed=False):
    if fix is None:
        fix = {"id": "c" + uuid.uuid4().hex[:8], "file": s.get("file"), "page": s.get("page"), "sheet": s.get("sheet_no") or s["id"], "box": [round(v, 1) for v in box], "drawn": drawn, "steps": [], "sum": "" if typed else _print(p, pid, s, box)}
        p.setdefault("schedule_fixes", []).append(fix)
    else:
        fix["steps"] = (fix["steps"] + [fix["table"]])[-STEPS:]
    if table:
        table = {k: v for k, v in table.items() if k not in ("repeat_of", "fix")}
    fix["table"] = table
    lay(p, s)
    recount(p, pid)
    return fix["id"]


def add(p, pid, sid, box, kind=""):
    """Reads the table inside a box drawn on a sheet, in place of what was read there. Returns what the new table goes by."""
    s = sheet(p, sid)
    try:
        x0, y0, x1, y1 = (float(v) for v in box)
    except (TypeError, ValueError):
        raise ValueError("Draw a box round the table.") from None
    box = [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
    if not (box[2] - box[0] > 20 and box[3] - box[1] > 12) or box[2] <= 0 or box[3] <= 0 or box[0] >= s["w"] or box[1] >= s["h"]:
        raise ValueError("Draw a box round the whole table, with its title and headings.")
    if kind and kind not in schedules.KINDS:
        raise ValueError("Pick what the table lists.")
    doc, page = _open(p, pid, s)
    with doc:
        got = inside(page, words(p, pid, s), box, kind, s.get("text_method") or "pdf", docintel.tessdata())
    if not got:
        raise ValueError("No rows could be read in that box. Draw it round the whole table, with its headings, or start an empty table and type the rows.")
    p["schedule_fixes"] = [f for f in p.get("schedule_fixes") or [] if not (f in _mine(p, s) and _over(box, f["box"]) > .5 * _area(f["box"]))]
    out = [_keep(p, pid, s, m["bbox"] if len(got) > 1 else box, m, True) for m in got]
    return out[0]


def blank(p, pid, sid, box, kind):
    """An empty table at a place on the sheet, for rows typed by hand."""
    s = sheet(p, sid)
    if kind not in schedules.KINDS:
        raise ValueError("Pick what the table lists.")
    try:
        box = [float(v) for v in box]
    except (TypeError, ValueError):
        box = [0, 0, 1, 1]
    box = [min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])] if len(box) == 4 else [0, 0, 1, 1]
    return _keep(p, pid, s, box, {"kind": kind, "title": "", "bbox": [round(v, 1) for v in box], "picture": False, "entries": [], "columns": [], "has_qty": True}, True, typed=True)


def _find(p, t):
    """(sheet, table, correction) of the table that goes by t."""
    for s in schedules.live(p):
        for x in s.get("schedules") or []:
            if tid(s, x) == t:
                return s, x, next((f for f in p.get("schedule_fixes") or [] if f["id"] == x.get("fix")), None)
    raise ValueError("That table has changed. Open the page again.")


def _raw(x):
    """A kept table in the form schedtable gives, so its meaning can be worked out again."""
    cut = [c.rsplit("/", 1) if re.search(r"\w/\w", c) else ["", c] for c in x["columns"]]
    return {"kind": x["kind"], "title": x["title"], "bbox": x["bbox"], "picture": x["picture"], "ruled": True, "columns": [{"name": b, "over": [a] if a else []} for a, b in cut],
            "rows": [{"y0": e["at"][0], "y1": e["at"][1], "cells": list(e["cells"]), "spill": [], "guessed": False} for e in x["entries"] if e.get("cells")]}


def _text(v, n):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _row(e, d, kind):
    """What was typed in a row goes in it, and the row counts as checked."""
    if "mark" in d:
        e["mark"] = _text(d["mark"], 24).replace("|", "/")          # the bar parts the pieces of a row's key
    if "desc" in d:
        e["desc"] = _text(d["desc"], 200)
        if kind == "finish":
            e["room"] = e["desc"]
    if "qty" in d:
        q = str(d["qty"] if d["qty"] is not None else "").replace(",", "").strip()
        if q and not re.fullmatch(r"\d{1,5}", q):
            raise ValueError("Type the quantity as a whole number, or leave it empty to count the marks on the plans.")
        e["qty"] = int(q) if q else None
    for k in SHAPES.get(kind, ()):
        if k not in d:
            continue
        if k in ("w", "h"):
            n = schedules.length(_text(d[k], 30)) if _text(d[k], 30) else None
            if _text(d[k], 30) and not n:
                raise ValueError("Type the size like 3'-0\" or 36\".")
            e[k] = n
        elif k == "walls":
            e.pop("sides", None)
            e["walls"] = [x.strip() for x in _text(d[k], 200).split(",") if x.strip()]
        else:
            e[k] = _text(d[k], 80)
            if k == "base":
                e.pop("bases", None)
            if k == "room":
                e["desc"] = e["room"]
    e["flags"], e["typed"] = [], True


def _empty(kind, at):
    e = {"mark": "", "desc": "", "qty": None, "cells": [], "at": at, "flags": [], "material": "", "group": "", "status": "new", "typed": True}
    if kind == "finish":
        e.update(room="", floor="", base="", wainscot="", ceiling="", ceiling_ht="", remarks="", walls=[])
    if kind in ("door", "window"):
        e.update(leaves=1, w=None, h=None, thick=None, room="", remarks="", type="", frame="", frame_mat="", rating="", hardware="")
    return e


def change(p, pid, t, d):
    """One correction to a table: {gone}, {kind}, {title}, {cols: {mark, desc, qty}}, {rows: [{n, mark, desc, qty, w, h, ..., gone}]} and {add: [{mark, desc, qty, ...}]}."""
    s, x, fix = _find(p, t)
    if d.get("gone"):
        _keep(p, pid, s, x["bbox"], None, fix=fix)
        return None
    x = copy.deepcopy(x)
    kind = d.get("kind") or x["kind"]
    if kind not in schedules.KINDS:
        raise ValueError("Pick what the table lists.")
    if "title" in d:
        x["title"] = _text(d["title"], 90)
    if kind != x["kind"] or d.get("cols"):
        cols = {}
        for k, i in (d.get("cols") or {}).items():
            if k not in ("mark", "desc", "qty") or i not in ("", None) and not (isinstance(i, int) and 0 <= i < len(x["columns"])):
                raise ValueError("Pick one of the table's columns.")
            cols[k] = None if i == "" else i
        cols = {**(x.get("set") or {}), **cols}
        typed = {tuple(e["at"]): e for e in x["entries"] if e.get("typed")}
        if any(e.get("cells") for e in x["entries"]):
            m = schedules.meaning({**_raw(x), "kind": kind, "set": cols, "said": True})
            if not m:
                raise ValueError(f"No row of this table reads like {schedules.KINDS[kind].lower()} that way.")
            m["entries"] = [e for e in m["entries"] if tuple(e["at"]) not in typed]
            keep = [{**_empty(kind, e["at"]), **{k: v for k, v in e.items() if v not in (None, "", [])}} for e in typed.values()]
            m["entries"] = sorted(m["entries"] + keep, key=lambda e: e["at"])
            x = {**m, "title": x["title"], "bbox": x["bbox"], "set": cols}
        else:
            x["entries"] = [{**_empty(kind, e["at"]), **{k: v for k, v in e.items() if v not in (None, "", [])}} for e in x["entries"]]
        x["kind"] = kind
    out = []
    want = {}
    for r in d.get("rows") or []:
        if not isinstance(r, dict) or not isinstance(r.get("n"), int) or not 0 <= r["n"] < len(x["entries"]):
            raise ValueError("That row is not in the table any more. Open the page again.")
        want[r["n"]] = r
    for i, e in enumerate(x["entries"]):
        r = want.get(i)
        if r and r.get("gone"):
            continue
        if r:
            _row(e, r, x["kind"])
        out.append(e)
    for r in (d.get("add") or [])[:300]:
        e = _empty(x["kind"], [x["bbox"][1], x["bbox"][3]])
        _row(e, r if isinstance(r, dict) else {}, x["kind"])
        out.append(e)
    x["entries"] = out
    return _keep(p, pid, s, x["bbox"], x, fix=fix)


def back(p, pid, t, every=False):
    """Takes the last change to a table back, or all of them. Returns what the table goes by now, None when it is back as read."""
    F = p.get("schedule_fixes") or []
    f = next((f for f in F if f["id"] == t), None)
    if not f:
        raise ValueError("There is nothing to take back.")
    if f["steps"] and not every:
        f["table"] = f["steps"].pop()
    else:
        F.remove(f)
    s = next((s for s in schedules.live(p) if (s.get("file"), s.get("page")) == (f["file"], f["page"])), None)
    if s:
        lay(p, s)
        recount(p, pid)
    return f["id"] if f in F else None


def restore(p, pid):
    """After the drawings are read again: the corrections go back on their sheets, except where a sheet has changed under them. Returns how many are in use."""
    F, n = p.get("schedule_fixes") or [], 0
    forget(pid)
    at = {(s.get("file"), s.get("page")): s for s in schedules.live(p)}
    for f in F:
        s = at.get((f["file"], f["page"]))
        try:
            f["stale"] = not s or bool(f["sum"]) and _print(p, pid, s, f["box"]) != f["sum"]
        except (ValueError, OSError):
            f["stale"] = True
        n += not f["stale"]
    if n:
        for s in at.values():
            if _mine(p, s):
                lay(p, s)
        recount(p, pid)
    return n


def use(p, pid, t):
    """A correction that was set aside is used after all."""
    f = next((f for f in p.get("schedule_fixes") or [] if f["id"] == t), None)
    s = f and next((s for s in schedules.live(p) if (s.get("file"), s.get("page")) == (f["file"], f["page"])), None)
    if not s:
        raise ValueError("The sheet of that correction is not in this project any more.")
    f["sum"], f["stale"] = _print(p, pid, s, f["box"]), False
    lay(p, s)
    recount(p, pid)


# ---------------------------------------------------------------- what the page shows
def tables(p, sid):
    """A sheet with its tables, row by row, for the correction page."""
    s = sheet(p, sid)
    out = []
    for x in s.get("schedules") or []:
        cols = schedules.roles(_raw(x)["columns"], x["kind"]) if x["columns"] else []
        for k, i in (x.get("set") or {}).items():
            cols = [None if c == k else c for c in cols]
            if i is not None:
                cols[i] = k
        f = next((f for f in p.get("schedule_fixes") or [] if f["id"] == x.get("fix")), None)
        rows = []
        for n, e in enumerate(x["entries"]):
            r = {"n": n, "mark": e["mark"], "desc": e.get("desc", ""), "qty": e.get("qty"), "tags": e.get("count_on_plans", 0), "at": e["at"], "flags": e.get("flags") or [], "typed": bool(e.get("typed"))}
            for k in SHAPES.get(x["kind"], ()):
                r[k] = schedules.feet(e.get(k)) if k in ("w", "h") else ", ".join(dict.fromkeys(e.get(k) or [])) if k == "walls" else e.get(k, "")
            rows.append(r)
        out.append({"id": tid(s, x), "kind": x["kind"], "title": x.get("title", ""), "bbox": x["bbox"], "picture": bool(x.get("picture")), "repeat_of": x.get("repeat_of", ""), "columns": x["columns"],
                    "cols": {k: cols.index(k) if k in cols else None for k in ("mark", "desc", "qty")}, "rows": rows, "fixed": bool(f), "steps": len(f["steps"]) if f else 0})
    off = [{"id": f["id"], "title": (f["steps"][-1] or {}).get("title", "") if f["steps"] else "", "bbox": f["box"]} for f in _mine(p, s) if not f["table"]]
    return {"id": s["id"], "no": s.get("sheet_no") or "", "w": s["w"], "h": s["h"], "tables": out, "off": off, "shapes": SHAPES, "kinds": schedules.KINDS}


def sheets(p):
    """The drawing sheets to look for a missed table on, those that name a schedule first."""
    out = [{"id": s["id"], "no": s.get("sheet_no") or "", "title": s.get("title") or "", "page": s.get("page"), "tables": len(s.get("schedules") or []), "named": bool(re.search(r"SCHED", s.get("title") or "", re.I))} for s in schedules.live(p) if s.get("file")]
    return sorted(out, key=lambda x: (not x["tables"] and not x["named"]))


def _left(s, u):
    """What a table that was seen and not read goes by."""
    return f"{s['id']}:unread:{round(u['box'][0])}:{round(u['box'][1])}"


def unread(p):
    """The tables that can be seen on the sheets and were not read, without those read or typed since, or set aside by the estimator."""
    seen, out = set(p.get("schedules_seen") or []), []
    for s in schedules.live(p):
        mine = [f["box"] for f in _mine(p, s)]
        done = [x["bbox"] for x in s.get("schedules") or []] + mine
        for u in s.get("schedules_unread") or []:   # one that lies in a table that was read (why) is only met by the estimator's own correction
            if _left(s, u) not in seen and not any(_over(b, u["box"]) > .3 * min(_area(b), _area(u["box"])) for b in (mine if u.get("why") else done)):
                out.append({**u, "id": _left(s, u), "sid": s["id"], "sheet": s.get("sheet_no") or s["id"]})
    return out


def seen(p, t, undo=False):
    """The estimator held a doubtful table against the sheet and it is right, or an unread one is of no use to them."""
    known = {tid(s, x) for s in schedules.live(p) for x in s.get("schedules") or []} | {_left(s, u) for s in schedules.live(p) for u in s.get("schedules_unread") or []}
    if t not in known:
        raise ValueError("That table is not on the sheet any more.")
    kept = [k for k in p.get("schedules_seen") or [] if k in known and k != t]
    p["schedules_seen"] = kept if undo else [*kept, t]


def aside(p):
    return [{"id": f["id"], "sheet": f["sheet"], "title": (f["table"] or {}).get("title", "")} for f in p.get("schedule_fixes") or [] if f.get("stale")]
