"""What a plan sheet says about itself: whether it is printed at the size its scale note was written for, and the sheet
number in a highway title block. The same checks as src/plans.js in the Takeoff Workbench, for the sheets Bidline reads."""
import re

try:
    import geometry
except ImportError:
    from app import geometry

SIZES = [(2, "half size"), (4 / 3, "three-quarter size"), (1.5, "two-thirds size"), (3, "one-third size"), (4, "quarter size")]
STATION = re.compile(r"^(\d{1,4})\+(\d{2}(?:\.\d{1,3})?)$")


def words_of(page):
    """The page's words as (text, left, baseline-ish bottom, width, height), upright whatever the page's rotation."""
    m, out = page.rotation_matrix, []
    for w in page.get_text("words"):
        r = page.rect.__class__(w[:4]) * m
        r.normalize()
        out.append((w[4].strip(), r.x0, r.y1, r.width, r.height))
    return [t for t in out if t[0]]


def _fit(pts):
    """Feet per point from (x, value) pairs that lie on one straight line, else None."""
    n = len(pts)
    mx, mv = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    svv = sum((p[1] - mv) ** 2 for p in pts)
    sxv = sum((p[0] - mx) * (p[1] - mv) for p in pts)
    if sxx < 1 or svv <= 0 or sxv * sxv / (sxx * svv) < 0.9995:
        return None
    return abs(sxv / sxx)


def _rows(items, tol=3):
    rows = []
    for it in sorted(items, key=lambda t: t[1]):
        if rows and it[1] - rows[-1][0][1] <= tol:
            rows[-1].append(it)
        else:
            rows.append([it])
    return rows


def yardsticks(words):
    """What the sheet can be measured by: stations along it, offsets either side of a centreline, a graphic scale bar.
    Returns [(feet per point, what it is, rough)]."""
    out, st, num = [], [], []
    for t, x, y, w, h in words:
        m = STATION.match(t)
        if m:
            st.append((x + w / 2, y, int(m.group(1)) * 100 + float(m.group(2))))
        m = re.match(r"^(\d{1,4})('|FT\.?|FEET)?$", t, re.I)
        if m:
            num.append((x + w / 2, y, int(m.group(1)), h, bool(m.group(2))))
    for row in _rows(st):
        f = _fit([(p[0], p[2]) for p in row]) if len(row) >= 4 else None
        if f:
            out.append((f, "the stations along the sheet", False))
    cues = [(x, y, w) for t, x, y, w, h in words if re.search(r"\b(SCALE|FEET|FT)\b", t, re.I)]
    for row in _rows(num):
        row.sort()
        v = [p[2] for p in row]
        z = v.index(0) if 0 in v else -1
        if len(row) >= 9 and z >= 3 and len(row) - z >= 4 and all(v[i] < v[i - 1] if i <= z else v[i] > v[i - 1] for i in range(1, len(v))):
            f = _fit([(p[0], -p[2] if i < z else p[2]) for i, p in enumerate(row)])
            if f:
                out.append((f, "the offsets across the cross section", False))
        for i, p in enumerate(row):
            if p[2] != 0:
                continue
            run = [p]
            for q in row[i + 1:]:
                if q[2] <= run[-1][2]:
                    break
                run.append(q)
            if len(run) < 3:
                continue
            a, b = run[0], run[-1]
            if not (len(run) >= 5 or any(q[4] for q in run) or any(abs(c[1] - p[1]) < 90 and c[0] < b[0] + 120 and c[0] + c[2] > a[0] - 120 for c in cues)):
                continue
            per = b[2] / (b[0] - a[0])
            if all(abs(q[0] - (a[0] + q[2] / per)) < max(4, q[3] * 0.9) for q in run):
                out.append((per, "the graphic scale bar", b[0] - a[0] < 200))
    return out


def bar_scale(page):
    """(points per foot, label, note) from the graphic scale bar of a sheet that carries no scale note, or (None, None, "")."""
    try:
        bars = [1 / u for u, what, _ in yardsticks(words_of(page)) if "bar" in what]
    except Exception:   # noqa: BLE001
        bars = []
    if not bars or max(bars) > 1.04 * min(bars):              # none, or views at different scales
        return None, None, ""
    ppf = sum(bars) / len(bars)
    for n in (1, 2, 4, 5, 8, 10, 15, 16, 20, 25, 30, 40, 50, 60, 80, 100, 120, 200):         # the even scale it is, when it is one
        if abs(ppf * n / 72 - 1) < 0.02:
            ppf = 72 / n
            break
    return ppf, f"about 1 in = {72 / ppf:.3g} ft, from the scale bar", "No scale note was found, so the scale was read from the graphic scale bar. Check one printed dimension before relying on lengths."


def check(ppf, label, text, page):
    """(points per foot, label, note) once the scale note has been set against the sheet's own yardsticks. The scale is
    corrected only when the sheet has one scale note and is plainly printed at a standard reduction; otherwise the note
    is kept and the third value says what does not fit."""
    if not ppf:
        return ppf, label, ""
    try:
        sticks = yardsticks(words_of(page))
    except Exception:   # noqa: BLE001
        return ppf, label, ""
    if not sticks:
        return ppf, label, ""
    fpp = 1 / ppf
    others = [1 / p for p, _ in geometry.scale_notes(text) if abs(p / ppf - 1) > 0.002]
    if others:      # several notes: a yardstick that fits another one belongs to that view, and a short bar cannot say whose it is
        if any(abs(u / o - 1) < (0.06 if rough else 0.03) for u, _, rough in sticks for o in others):
            return ppf, label, ""
        sticks = [s for s in sticks if not s[2] or abs(s[0] / fpp - 1) < 0.06]
        if not sticks:
            return ppf, label, ""
    if any(abs(u / fpp - 1) < (0.06 if rough else 0.03) for u, _, rough in sticks):
        return ppf, label, ""
    for u, what, rough in sticks:
        for k, size in SIZES[:1] if rough else SIZES:
            if abs(u / fpp / k - 1) < (0.05 if rough else 0.03):
                says = f"The scale note {label} does not fit {what}: this sheet is printed at {size}."
                if others:
                    return ppf, label, says + " It has more than one scale note, so check the scale of each view before measuring."
                return ppf / k, f"{label} printed at {size}", says + f" Lengths at the note would come out {k:g} times too short, so the scale was corrected."
    exact = [s for s in sticks if not s[2]]
    return ppf, label, f"The scale note {label} does not fit {exact[0][1]}. Check one printed dimension before measuring on this sheet." if exact else ""


def boxed_sheet_no(words, W, H):
    """A number such as W-1 or S2.1 right under the words SHEET NO. in the lower right corner, or ''. Only letters that the
    larger lettering would not give: a plain number may be a count of sheets."""
    low = [t for t in words if t[2] > H * 0.8 and t[1] > W * 0.75]
    for t, x, y, w, h in low:
        if not re.fullmatch(r"SHEET", t, re.I):
            continue
        no = [q for q in low if re.fullmatch(r"NO\.?:?|NUMBER:?", q[0], re.I) and abs(q[1] + q[3] / 2 - x - w / 2) < 3 * w and -0.5 * h <= q[2] - y < 2.5 * h]
        for n in no:
            under = [q for q in low if re.fullmatch(r"[A-Z]{1,3}-?\d{1,3}(?:\.\d{1,2})?[A-Z]?", q[0]) and 0 < q[2] - n[2] < 6 * h and abs(q[1] + q[3] / 2 - (x + w / 2)) < 2 * w]
            if under:
                return min(under, key=lambda q: q[2])[0]
    return ""


def road_sheet_no(words, W, H):
    """The number under SHEET NO. beside TOTAL SHEETS in a highway title block, or ''."""
    low = [t for t in words if t[2] > H * 0.82 and t[1] > W * 0.6]
    for t, x, y, w, h in low:
        if not re.fullmatch(r"TOTAL", t, re.I):
            continue
        heads = [q for q in low if re.fullmatch(r"SHEET|NO\.?", q[0], re.I) and q[1] > x + w * 0.5 and q[1] - x < 90 and abs(q[2] - y) < 30]
        if not heads:
            continue
        xs = sorted(q[1] + q[3] / 2 for q in heads)
        hx, hy = xs[len(xs) // 2], max(q[2] for q in heads)
        under = sorted((q for q in low if re.fullmatch(r"\d{1,4}[A-Z]?", q[0]) and abs(q[1] + q[3] / 2 - hx) < 16 and 0 < q[2] - hy < 40), key=lambda q: q[2])
        if under:
            return under[0][0]
    return _labelled_sheet_no(words, W, H)


def _labelled_sheet_no(words, W, H):
    """The number under SHEET NO. at the right edge (2C-5, TMP-2A), or a large 4.2 over SHEET in the corner, or ''."""
    side = [t for t in words if t[1] > W * 0.8 and (t[2] < H * 0.1 or t[2] > H * 0.82)]
    for t, x, y, w, h in side:
        if t.upper() != "SHEET":
            continue
        no = next((q for q in side if re.fullmatch(r"NO\.?:?", q[0], re.I) and abs(q[2] - y) < h and 0 < q[1] - x < w + 3 * h), None)
        if not no:
            continue
        lo, hi = x - h, no[1] + no[3] + h
        under = sorted((q for q in side if re.fullmatch(r"(?:[A-Z]{1,3}-?)?\d{0,2}[A-Z]{0,2}-?\d{1,3}(?:\.\d{1,2})?[A-Z]?", q[0])
                        and 0 < q[2] - y < max(h, 6) * 5 and lo < q[1] + q[3] / 2 < hi), key=lambda q: q[2])
        if under:
            return under[0][0]
    corner = [t for t in side if t[1] > W * 0.88 and t[2] > H * 0.88]
    big = max(corner, key=lambda q: q[4], default=None)
    if big and big[4] >= 20 and re.fullmatch(r"\d{1,2}\.\d{1,2}", big[0]):
        mid = big[1] + big[3] / 2
        if any(re.fullmatch(r"SHEETS?", q[0], re.I) and abs(q[1] + q[3] / 2 - mid) < big[4] * 3 and abs(q[2] - big[2]) < big[4] * 2 for q in side):
            return big[0]
    return ""
