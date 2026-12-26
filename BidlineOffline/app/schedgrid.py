"""Tables found by their boxes: the second look at a sheet.

schedtable.py starts at a title and works down to the headings under it. That misses a table whose title is worded some other way, stands
somewhere else, or names two tables at once. Here the search goes the other way round: rows of closed boxes that hold headings are found first,
wherever they stand, and the columns are the boxes of that row. What the first reading already has is left as it is."""
import re
from collections import Counter, defaultdict

import schedtable
from schedtable import FIRST, _clean, _headword, _text, kind_by_heads, kind_of

CODE = re.compile(r"(?=.*[A-Z])[A-Z]{0,5}[ .#-]*\d{1,4}[A-Z]?(?:[ -]+\d{1,3}[A-Z]?)?|[A-Z]{1,3}", re.I)
OTHER = ("other", "hardware")
HIGH = 320          # a row of headings with lettering set upright can be this high


def _names(t):
    if len(t) > 70 or re.search(r"[:;]$", t):
        return False
    if t.strip().upper() in ("N/A", "N.A.", "NA"):
        return False
    return bool(_headword(t)) or (" " in t and len(t) <= 12 and bool(_headword(t.replace(" ", ""))))      # REMA / RKS: a heading broken over two lines in a narrow column


def _row(sh, cell, bottom):
    """The boxes side by side that stand on the line at bottom, out from one of them: [(x0, y0, x1, y1)]."""
    y, out = bottom - 2.2, [cell]

    def beside(x):
        c = sh.rules.cell(x, y)
        if c[0] is None or c[2] is None or c[1] is None or c[3] is None or abs(c[3] - bottom) > 2 or c[2] - c[0] > 1100 or c[3] - c[1] > HIGH:
            return None
        return c
    while len(out) < 70:
        c = beside(out[0][0] - 2)
        if not c or abs(c[2] - out[0][0]) > 3:
            break
        out.insert(0, c)
    while len(out) < 70:
        c = beside(out[-1][2] + 2)
        if not c or abs(c[0] - out[-1][2]) > 3:
            break
        out.append(c)
    return [c for c in out if c[2] - c[0] > 2.5]


def _stack(sh, c, x0, x1):
    """(heading, headings above it, top) of a column: the box on the line and the boxes over it, up to the title."""
    name, over, top = _text(sh.within(*c)), [], c[1]
    for _ in range(4):
        u = sh.rules.cell((c[0] + c[2]) / 2, top - 2)
        if None in u or u[0] < x0 - 3 or u[2] > x1 + 3 or u[2] - u[0] > .8 * (x1 - x0) or top - u[1] > 140 or u[2] - u[0] < c[2] - c[0] - 1:
            break
        t = _text(sh.within(u[0], u[1], u[2], top))
        if len(t) > 60 or CODE.fullmatch(t) and not _headword(t) and re.search(r"\d", t):
            break
        if t and not name:
            name = t
        elif t:
            over.insert(0, t)
        top = u[1]
    return name, over, top


def _title(sh, x0, x1, top, high):
    """(what stands over a table, its top): the lettering in the long box on it, or the nearest line above that is larger than its headings."""
    c = sh.rules.cell((x0 + x1) / 2, top - 2)
    if None not in c and top - c[1] < 90 and c[2] - c[0] > .5 * (x1 - x0):
        inside = [ln for ln in sh.lines if c[0] - 2 < (ln[0] + ln[2]) / 2 < c[2] + 2 and c[1] < (ln[1] + ln[3]) / 2 < top]
        inside = [ln for ln in inside if len(ln[4]) > 3 and re.search(r"[A-Za-z]{3}", ln[4]) and "=" not in ln[4]]
        if inside:
            ln = max(inside, key=lambda q: (kind_of(q[4]) is not None, q[3] - q[1]))
            return ln[4], ln[1]
    near = [ln for ln in sh.lines if -2 < top - ln[3] < 5 * high and x0 - 40 < ln[0] < x1 and 3 < len(ln[4]) < 90 and re.search(r"[A-Za-z]{3}", ln[4])
            and (ln[3] - ln[1] > 1.15 * high or kind_of(ln[4])) and not re.search(r"[:;,.]$", ln[4]) and not re.match(r"\d+\.|NOTES?\b", ln[4], re.I)]
    if near:
        ln = min(near, key=lambda q: (kind_of(q[4]) is None, top - q[3]))
        return ln[4], ln[1]
    return "", top


def rows_of_heads(sh):
    """Every row of headings on a sheet that stands in closed boxes: [{cols, top, bottom, x0, x1, title, high}]."""
    at, seen = defaultdict(set), {}
    for w in sh.words:
        if not _headword(w[4]):
            continue
        c = sh.rules.cell((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
        if None in c or c[3] - c[1] > HIGH or c[2] - c[0] > 1100 or c[3] - c[1] < 4:
            continue
        at[round(c[3] / 2)].add(tuple(round(v, 1) for v in c))
    out = []
    for k in sorted(at):
        for c in sorted(at[k]):
            if any(abs(o["bottom"] - c[3]) < 3 and o["x0"] - 2 < c[0] < o["x1"] for o in out) or c in seen:
                continue
            row = _row(sh, c, c[3])
            for r in row:
                seen[tuple(round(v, 1) for v in r)] = 1
            if len(row) < 4 or row[-1][2] - row[0][0] < 60:
                continue
            x0, x1, bottom = row[0][0], row[-1][2], c[3]
            cols = []
            for r in row:
                name, over, top = _stack(sh, r, x0, x1)
                cols.append((r[0], r[1], r[2], bottom, name, over, top))
            full = [q for q in cols if q[4]]
            good = [q for q in full if _names(q[4])]
            first = any(set(re.split(r"[\s/.]+", q[4].upper())) & FIRST for q in cols[:4])
            top = Counter(round(q[6]) for q in cols).most_common(1)[0][0]
            title, over = _title(sh, x0, x1, top, 8)
            told = first and kind_of(title) in ("equipment", "plumbing", "lighting", "accessory") and sum(1 for q in cols[:5] if _names(q[4])) >= 2      # KRUEGER, TITUS, PRICE: the makers head the columns
            if any(o["first"] and len(o["cols"]) == len(cols) and abs(o["x0"] - x0) < 3 and abs(o["x1"] - x1) < 3 and abs(o["bottom"] - min(q[1] for q in cols)) < 3 for o in out) \
                    and any(re.fullmatch(r"[A-Z#-]*\d[\w./'\" -]*", q[4]) for q in full):
                continue            # the first row of the table, right under its headings box for box: words in it, and a figure
            if len(good) < (2 if told else 4) or len(good) < (.25 if told else .55 if not first else .4) * len(full) or sum(1 for q in full if len(q[4]) > 70) > 1:
                continue
            if sum(1 for q in full if re.fullmatch(r"[A-Z#-]*\d[\w./\" -]*", q[4])) > .3 * len(full):
                continue            # a row of figures with a few headwords in it
            ws = sorted(w[3] - w[1] for q in good for w in sh.within(q[0], q[1], q[2], bottom) if w[2] - w[0] > w[3] - w[1])
            high = ws[len(ws) // 2] if ws else 8
            if not title:
                title, over = _title(sh, x0, x1, min(q[6] for q in cols), high)
            out.append({"cols": cols, "top": min(top, *(q[6] for q in cols)), "bottom": bottom, "x0": x0, "x1": x1, "title": title, "over": over, "high": high, "first": first})
    keep = []
    for h in out:           # headings over headings: only the lowest row has a column for each figure
        if not any(o is not h and h["bottom"] < o["bottom"] and o["top"] <= h["bottom"] - 2 and o["x0"] - 3 <= h["x0"] and h["x1"] <= o["x1"] + 3 for o in out):
            keep.append(h)
    return keep


LABEL = re.compile(r"(?:[A-Z/-]+ ){0,3}(?:MARK|TAG|DESIGNATION|SYMBOL|I\.?D|UNIT|NO|NUMBER)(?: ?(?:NO|NUMBER|#))?\.?", re.I)
OWN = re.compile(r"(?=.*\d)#?[A-Z]{1,6}[A-Z0-9]*(?:[ .#/-]{0,3}[A-Z0-9]+){0,3}(?: ?[,&-] ?[A-Z0-9-]+)*,?|[A-Z]{1,5}-[A-Z]{1,2}|[A-Z]{1,2}|\d{1,2}", re.I)


def on_side(sh):
    """The tables that stand on their side in ruled boxes: TAG and then the marks along the top, and under TAG a line for each thing said of
    them. Given back upright, a row for each mark. A second line of marks further down (the outdoor units under the indoor ones) starts another."""
    out = []
    for ln in sorted(sh.lines, key=lambda q: (q[1], q[0])):
        if not LABEL.fullmatch(ln[4].strip(" :")):
            continue
        c = sh.rules.cell((ln[0] + ln[2]) / 2, (ln[1] + ln[3]) / 2)
        if None in c or c[3] - c[1] > 60 or c[2] - c[0] > 700:
            continue
        units, x, y = [], c[2], (c[1] + c[3]) / 2
        while len(units) < 60:
            u = sh.rules.cell(x + 2, y)
            if None in u or abs(u[0] - x) > 3 or abs(u[1] - c[1]) > 2 or abs(u[3] - c[3]) > 2 or u[2] - u[0] > 700:
                break
            if LABEL.fullmatch(_text(sh.within(*u)).strip(" :")):
                break               # the next table along
            units.append((u, _text(sh.within(*u))))
            x = u[2]
        while units and not units[-1][1]:
            units.pop()
        said = [t for _, t in units if t]
        if not said or sum(1 for t in said if OWN.fullmatch(t) and not _headword(t)) < .8 * len(said) or len(said) < .7 * len(units):
            continue
        right, y, lines, group, gaps = units[-1][0][2], c[3], [], "", 0
        while len(lines) < 80:          # the lines under it, as long as the boxes stand under the marks
            f = sh.rules.cell(c[0] + 3, y + 3)
            if None in f or f[3] <= y + 1 or f[3] - f[1] > 90 or abs(f[0] - c[0]) > 3:
                break
            mid = (max(f[1], y) + f[3]) / 2
            cells = [_text(sh.within(u[0], y, u[2], f[3])) for u, _ in units]
            name = _text(sh.within(c[0], y, min(f[2], c[2]), f[3])) if f[2] < right - 3 or len(units) == 1 else _text(sh.within(f[0], y, f[2], f[3]))
            stands = sum(1 for u, _ in units if any(abs(v - u[0]) < 2.5 for v in sh.rules.upright(u[0] - 3, u[0] + 3, mid)))
            if re.match(r"(?:GENERAL )?(?:NOTES?|REMARKS?)\s*:|\d{1,2}[.)] ", name, re.I) or lines and LABEL.fullmatch(name.strip(" :")) and sum(1 for t in cells if t and OWN.fullmatch(t)) >= .8 * len(units):
                break
            if stands >= .6 * len(units):
                if name and any(cells):
                    lines.append((name, [group] if group else [], cells))
                elif name:
                    group = name
                gaps = 0
            elif name and len(name) < 60 and not re.match(r"NOTES?\b", name, re.I):
                group = name            # FAN DATA, over the lines below it
            else:
                break
            y = f[3]
        if len(lines) < 4 or sum(1 for n, _, _ in lines if _headword(n)) < .4 * len(lines):
            continue
        title, over = _title(sh, c[0], right, c[1], ln[3] - ln[1])
        out.append({"title": title, "over": min(over, c[1]), "box": (c[0], c[1], right, y), "bottom": c[3],
                    "columns": [{"name": ln[4].strip(" :"), "over": []}, *({"name": n, "over": g} for n, g, _ in lines)],
                    "rows": [{"y0": c[1], "y1": y, "cells": [t, *(q[i] for _, _, q in lines)], "spill": [], "guessed": False} for i, (_, t) in enumerate(units) if t]})
    for a, b in zip(out, out[1:]):      # the second line of marks goes by the same title
        if not kind_of(b["title"]) and abs(a["box"][0] - b["box"][0]) < 3 and 0 <= b["box"][1] - a["box"][3] < 60:
            b["title"], b["over"] = a["title"], b["box"][1]
    return out


def _across(a, b, share):
    """Whether two boxes cover each other to a share of the smaller one."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return w > 0 and h > 0 and w * h > share * min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))


def again(marks, others):
    """Whether a block of rows only repeats the marks of a table that was read: its further columns, drawn as a block of their own."""
    mine = {re.sub(r"\W+", "", m.upper()) for m in marks if m and re.search(r"\d", m)}
    return len(mine) >= 2 and any(len(mine & {re.sub(r"\W+", "", m.upper()) for m in o if m}) >= .8 * len(mine) for o in others)


def more(words, segs, dots, W, H, out, hollow=None):
    """The tables the first reading left out. A table read on past a second row of headings is cut off there. hollow: takes the boxes of the ones
    whose headings are words and whose rows hold none, because their lettering was drawn: [(box, title, kind)]."""
    sh = schedtable._Sheet(words, schedtable.Rules(segs, None, words), dots, W, H)
    made = []
    for s in on_side(sh):
        names = [c["name"] for c in s["columns"]]
        kind = kind_of(s["title"]) if s["title"] else None
        if kind in (None, "unsure"):
            kind = kind_by_heads(names)
        if kind not in ("equipment", "plumbing", "lighting", "accessory"):
            continue
        b = [round(v, 1) for v in (s["box"][0], s["over"], s["box"][2], s["box"][3])]
        marks = {r["cells"][0] for r in s["rows"]}
        held = [o for o in out if _across(b, o["bbox"], .3)]
        if any(sum(1 for r in o["rows"] if "cells" in r and marks & set(r["cells"][:1])) >= .8 * len(marks) for o in held):
            continue                    # already read, mark by mark
        for o in held:                  # read as if it stood upright: every line of it a row
            out.remove(o)
        made.append({"title": s["title"], "kind": kind, "bbox": b, "top": s["bottom"], "ruled": True, "columns": s["columns"], "rows": s["rows"], "boxed": True})
    out, first = [*out, *made], out
    found = rows_of_heads(sh)
    if not found:
        return made
    for t in first:
        for h in found:
            b = t["bbox"]
            kept = [r for r in t["rows"] if r["y1"] <= h["over"] + 3 or r["y1"] <= h["top"] + 3]
            at = [round(c[0]) for c in h["cols"]]
            alike = sum(1 for x in at if any(abs(x - e[0]) < 4 for e in t.get("edges") or ()))
            if alike > .7 * len(at) or not kind_by_heads(["/".join([*c[5], c[4]]) for c in h["cols"]]) or not any(set(re.split(r"[\s/.]+", c[4].upper())) & FIRST for c in h["cols"][:2]):
                continue            # a row of the table itself that happens to read like headings
            if t.get("ruled") and t.get("edges") and h["bottom"] > t["top"] + 12 and h["x0"] > b[0] - 8 and h["x1"] < b[2] + 8 and h["top"] < b[3] - 3 and kept:
                t["rows"] = kept
                b[3] = round(max((r["y1"] for r in t["rows"]), default=t["top"]), 1)
    for h in found:                 # a table read without its lines that took in lettering beside it: its own ruled headings are narrower
        head, wide = (h["x0"], h["top"], h["x1"], h["bottom"]), h["x1"] - h["x0"]
        for o in [o for o in first if not o.get("ruled") and not o.get("boxed")]:
            b = o["bbox"]
            if _across(head, (b[0], min(b[1], o["top"] - 1), b[2], b[3]), .5) and abs(h["bottom"] - o["top"]) < 6 and (b[2] > h["x1"] + .1 * wide or b[0] < h["x0"] - .1 * wide) \
                    and len(h["cols"]) >= 4 and len(o["columns"]) > len([c for c in h["cols"] if c[4]]):
                first.remove(o)
                out.remove(o)
    for h in found:                 # a table read from the top band of its headings only (DOOR | FRAME), the names below it lettered up the sheet
        names = [c[4] for c in h["cols"] if c[4]]
        if len(names) < 6 or not any(set(re.split(r"[\s/.]+", n.upper())) & FIRST for n in names[:2]):
            continue
        for o in [o for o in first if o in out and o.get("ruled")]:
            b = o["bbox"]
            if h["x0"] - 8 < b[0] and b[2] < h["x1"] + 8 and h["top"] - 3 <= o["top"] < h["bottom"] - 6 and 2 * len(o["columns"]) <= len(names):
                first.remove(o)
                out.remove(o)
    for h in sorted(found, key=lambda h: (h["bottom"], h["x0"])):
        head = (h["x0"], h["top"], h["x1"], h["bottom"])
        if any(_across(head, (o["bbox"][0], min(o["bbox"][1], o["top"] - 1), o["bbox"][2], o["bbox"][3]), .5) for o in out):
            continue
        named = kind_of(h["title"]) if h["title"] else None
        if named in OTHER and not schedtable.TITLE.search(h["title"]):
            named, h = None, dict(h, title="")      # a line of a list above, taken for the name: the headings say what the table is
        if re.search(r"\bCOUNT\b|\bCALCULATIONS?\b|\bLOADS?\b", h["title"], re.I) or schedtable.MENTION.search(h["title"]) and not schedtable.TITLE.search(h["title"]):
            continue                # figures worked out for a permit, not things to buy
        names = ["/".join([*c[5], c[4]]) for c in h["cols"]]
        kind = named if named and named != "unsure" else kind_by_heads(names)
        if not kind or kind in OTHER or re.search(r"\bWIRING\b|\bRESPONSIB|\bLEGEND\b|\bSYMBOLS?\b|\bABBREV", h["title"], re.I) and kind not in ("material", "finish", "lighting", "accessory") or any(re.match(r"ABBREV", n, re.I) for n in names):
            continue
        if kind in ("door", "window", "finish", "material") and kind_by_heads(names) not in (kind, "finish", "material"):
            continue
        cols = [(c[0], c[1], c[2], c[3], c[4], c[5]) for c in h["cols"]]
        while len(cols) > 4 and not cols[-1][4] and not sh.within(cols[-1][0], h["bottom"], cols[-1][2], h["bottom"] + 60):
            cols.pop()
        while len(cols) > 4 and not cols[0][4] and not any(_clean(w[4]) for w in sh.within(cols[0][0], h["bottom"], cols[0][2], h["bottom"] + 60)):
            cols.pop(0)
        stop = min((o["over"] - 1 for o in found if o["over"] > h["bottom"] + 3 and o["x0"] < h["x1"] - 5 and o["x1"] > h["x0"] + 5), default=None)
        every = sh.rows(cols, h["bottom"], stop)
        rows = [r for r in every if "group" in r or any(r["cells"])]
        body = [r for r in rows if "cells" in r and sum(1 for c in r["cells"] if c) >= min(3, len(cols) - 1)]
        if not body and hollow is not None and any("cells" in r for r in every):
            hollow.append(((h["x0"] - 2, h["over"] - 2, h["x1"] + 2, max(r["y1"] for r in every if "cells" in r) + 2), h["title"], kind))
        if not body or not set(re.split(r"[\s/.]+", " ".join(c[4] for c in cols[:4]).upper())) & FIRST and not (kind == "material" and re.fullmatch(r"FINISH(?:ES)?|MATERIALS?|ABBR\w*\.?", cols[0][4].strip(), re.I)):
            continue                # a list of finish materials may head its codes FINISH or MATERIAL
        cols, rows = schedtable._folded(cols, rows)
        if not schedtable.TITLE.search(h["title"] or "") and again([r["cells"][0] for r in rows if "cells" in r and r["cells"]], [[r["cells"][0] for r in o["rows"] if "cells" in r and r["cells"]] for o in out
                                                if o["bbox"][3] < h["bottom"] and o["bbox"][0] < h["x1"] - 5 and o["bbox"][2] > h["x0"] + 5]):
            continue                # more columns of a table further up, set under it mark by mark: the same things, not more of them
        made.append({"title": h["title"], "kind": kind, "bbox": [round(v, 1) for v in (cols[0][0], h["over"], cols[-1][2], max(r["y1"] for r in rows))], "top": h["bottom"], "ruled": True,
                     "columns": [{"name": c[4], "over": c[5]} for c in cols], "rows": rows, "boxed": True})
    return made
