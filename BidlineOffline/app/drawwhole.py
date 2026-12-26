"""The building a store or an office suite stands in: where the suite is, the whole front, and the suite's own rear. The suite is drawn
from the model. The rest of the building is only as wide as the person said, so it is an outline with nothing drawn in it."""

NOTES = ["Only the suite is drawn from the model. The rest of the building is an outline from the width typed for it, at the same height and depth as the suite. Measure it before use.",
         "Doors, windows and signs of the other tenants are not drawn.",
         "The landlord or the town usually sets the size and place of the sign by the width of the suite's front. No sign is drawn or priced.",
         "Keep the other tenants' doors, walks and services clear and working during the job.",
         "New work on the outside is only what the storefront sheet shows. Match the building's metal color and joints."]


def place(brief, W):
    """{"w": width of the building, "left": feet from its left end to the suite, seen from the street, "sure": the place was given}, or None."""
    w = brief.get("bldg") or 0
    if not w:
        return None
    left, at = brief.get("bldg_left"), brief.get("bldg_at") or ""
    sure = left not in (None, "") or bool(at)
    if left in (None, ""):
        left = {"left": 0, "right": w - W}.get(at, (w - W) / 2)
    if w < W - .01:
        return {"error": f"The building is {w:g} ft wide, but this suite takes {W:g} ft. Type a wider building, or a narrower front."}
    if left + W > w + .01:
        return {"error": f"A suite {W:g} ft wide that starts {left:g} ft from the left end does not fit in a building {w:g} ft wide."}
    return {"w": w, "left": round(max(0, left), 2), "sure": sure}


def of(B, info):
    """The place of this model's suite in its building, or None."""
    q = info.get("building")
    return q if q and not q.get("error") and q["left"] + B.box[2] - B.box[0] <= q["w"] + .5 else None


def sheet(sh, B, S, info, l):
    import drawsheets as D
    k, q = sh.k, of(B, info)
    x0, y0, x1, y1 = sh.area
    nw = 270 * k
    xe = x1 - nw - 16 * k                                             # the notes stand to the right of this
    W, dp = B.box[2] - B.box[0], B.box[3] - B.box[1]
    a, b = B.box[0] - q["left"], B.box[0] - q["left"] + q["w"]        # the ends of the building, in the model's feet
    h = B.top - B.grade + 1
    f = lambda v: D.feet(v, sh.S["spaced"])
    wide = xe - x0 - 150 * k                                          # sizes at the left, heights at the right
    room = y1 - y0 - 240 * k
    s, label = min((D.fit(q["w"], h, wide, room * .28, .25), D.fit(q["w"], dp + 14, wide, room * .55, .25)), key=lambda t: t[0])
    p = s * 72
    mid = x0 + 44 * k + wide / 2
    # the front, all of it
    hp = h * p
    used = hp + dp * p + 178 * k                                      # both views with their sizes and titles
    se = D.fit(W + 6, h, (xe - x0) * .8, y1 - y0 - used - 96 * k, .25)
    rear = y1 - y0 - used > 96 * k + h * 72 / 16                      # the rear of the suite, where there is room for it
    gap = max(0, y1 - y0 - used - (h * se[0] * 72 + 96 * k if rear else 0)) / (3 if rear else 2)
    top = y0 + 40 * k + gap * .4
    box = lambda c: (c - 10, top, c + 10, top + hp + 62 * k)
    at = lambda u: mid + (u - (a + b) / 2) * p
    X, V = D.elevation(sh, B, "+y", "", 0, box(at((B.box[0] + B.box[2]) / 2) + 30 * k), (s, label), plain=True)
    for u0, u1 in ((a, B.box[0]), (B.box[2], b)):
        if u1 - u0 < .1:
            continue
        sh.path([X((u0, B.grade)), X((u0, B.top)), X((u1, B.top)), X((u1, B.grade))], "medium", D.MID)
        _name(sh, X((u0, 0))[0], X((u1, 0))[0], (X((0, B.top))[1] + X((0, B.grade))[1]) / 2, "OTHER TENANTS")
    sh.line(X((a - 3, B.grade)), X((b + 3, B.grade)), "heavy")
    cuts = [a, *(v for v in (B.box[0], B.box[2]) if a + .1 < v < b - .1), b]
    for u, v in zip(cuts, cuts[1:]):
        D.dim(sh, X, (u, B.top), (v, B.top), 16 * k / p)
    if len(cuts) > 2:
        D.dim(sh, X, (a, B.top), (b, B.top), 34 * k / p)
    D.flag(sh, X((b, 0))[0] + 14 * k, X((0, B.top))[1], "Top of front", B.top - B.base)
    D.flag(sh, X((b, 0))[0] + 14 * k, X((0, B.base))[1], "Floor", 0)
    y = X((0, B.grade))[1] + 34 * k
    sh.view_title(X((a, 0))[0], y, 1, "Whole front, from the street", label)
    # where the suite is
    top = y + 44 * k + gap
    K = D.View(sh, s, at(0), top + dp * p + B.box[1] * p)
    rect = lambda u, v, **kw: sh.path([K((u, B.box[1])), K((v, B.box[1])), K((v, B.box[3])), K((u, B.box[3]))], close=True, **kw)
    rect(a, b, w="medium", color=D.MID)
    rect(B.box[0], B.box[2], w="heavy", fill=D.PALE)
    c = K(((B.box[0] + B.box[2]) / 2, (B.box[1] + B.box[3]) / 2))
    n = f"{W * dp:,.0f} SF"
    if W * p > sh.len("THIS SUITE", sh.S["note"], True) + 8 * k:
        sh.text(c[0], c[1] - 6 * k, "THIS SUITE", sh.S["note"], True, anchor="m")
        sh.text(c[0], c[1] + 8 * k, n, sh.S["small"], anchor="m")
    else:
        t = f"THIS SUITE, {n}"
        sh.text(*c, t if sh.len(t, sh.S["small"], True) < dp * p - 12 * k else "THIS SUITE", sh.S["small"], True, anchor="m", rot=90)
    for u0, u1 in ((a, B.box[0]), (B.box[2], b)):
        if u1 - u0 > .1:
            _name(sh, K((u0, 0))[0], K((u1, 0))[0], c[1], "OTHER TENANTS")
    for i, r in B.R.items():                                          # the ways in from the street and at the back
        if r["kind"] == "door" and B.T[B.E[B.E[i]["host"]]["type"]].get("ext"):
            u, v = r["plan"]["c"]
            out = -1 if v < (B.box[1] + B.box[3]) / 2 else 1
            e = B.box[1] if out < 0 else B.box[3]
            t, g = K((u, e)), 13 * k
            sh.path([(t[0], t[1]), (t[0] - 4 * k, t[1] - out * g * .6), (t[0] + 4 * k, t[1] - out * g * .6)], "thin", fill=D.BLACK, close=True)
    street = K((0, B.box[1]))[1] + 26 * k
    sh.text((K((a, 0))[0] + K((b, 0))[0]) / 2, street, "STREET SIDE", sh.S["note"], anchor="m")
    D.dim(sh, K, (a, B.box[1]), (a, B.box[3]), 14 * k / p)
    y = street + 34 * k
    sh.view_title(K((a, 0))[0], y, 2, "Where the suite is", label)
    if rear:
        D.elevation(sh, B, "-y", "Rear of the suite", 3, (x0, y + 30 * k + gap, xe, min(y1, y + 96 * k + gap + h * se[0] * 72)), se)
    nx = x1 - nw
    rows = [["Building, along the street", f(q["w"])], ["Front of this suite", f(W)], ["From the left end to the suite", f(q["left"])], ["From the suite to the right end", f(max(0, b - B.box[2]))], ["Share of the whole front", f"{W / q['w'] * 100:.0f}%"]]
    y, _ = D.table(sh, nx, y0, nw, "The building", ["Seen from the street", ""], rows, [2.2, 1], y1, sh.S["small"])
    more = [] if q["sure"] else ["The suite's place in the building was not given, so it is drawn in the middle."]
    sh.notes(nx, y + 16 * k, nw, "Building notes", more + NOTES, bottom=y1)


def _name(sh, u, v, y, t):
    """A gray name between two lines of the page, if it has room there."""
    import drawsheets as D
    k = sh.k
    if v - u > sh.len(t, sh.S["small"]) + 10 * k:
        sh.text((u + v) / 2, y, t, sh.S["small"], color=D.MID, anchor="m")
    elif v - u > 14 * k:
        sh.text((u + v) / 2, y, t, sh.S["small"], color=D.MID, anchor="m", rot=90)
