"""What placed things look like: a toilet has a bowl, a sink its basin, a desk its chair. One drawing gives both the plan and
the 3D view. Every figure is BidLine's own, made of boxes and round pieces from the width, depth and height of the type.
Its back is at +depth / 2, as when an item backs up to a wall."""
import functools
import math

import bimgeom as G

WHITE, METAL, DARK, WOOD, GLASS = "#F4F6F7", "#B9C0C4", "#5C666C", "#B98F62", "#BFD9EA"


class _Pen:
    """Collects the solids, the edges and the plan lines of one figure, in feet from its middle and its foot."""

    def __init__(self, w, d, h, c):
        self.w, self.d, self.h, self.c, self.parts, self.edges, self.plan = w, d, h, c, {}, [], []

    def ring(self, ring, z0, z1, c=None, holes=(), a=1, posts=True):
        self.parts.setdefault((c or self.c, a), []).extend(G.prism(ring, z0, z1, holes)[0])
        if posts:
            self.edges += G.prism_edges(ring, z0, z1)
            for h in holes:
                self.edges += G.ring_edges(h, z1)
        else:
            for r in (ring, *holes):
                self.edges += G.ring_edges(r, z1)
            self.edges += G.ring_edges(ring, z0)

    def box(self, x0, y0, x1, y1, z0, z1, c=None, holes=(), a=1):
        self.ring(_rect(x0, y0, x1, y1), z0, z1, c, holes, a)

    def oval(self, x, y, rx, ry, z0, z1, c=None, holes=(), n=12):
        r = _oval(x, y, rx, ry, n)
        self.ring(r, z0, z1, c, holes, posts=False)
        for i in range(0, n, n // 4):                  # its sides, as seen from the front and from an end
            self.edges += [*r[i], z0, *r[i], z1]

    def line(self, pts, fill=False, close=True):
        self.plan.append([1 if fill else 0, [list(p) for p in pts] + ([list(pts[0])] if close else [])])

    def rect(self, x0, y0, x1, y1, fill=False):
        self.line(_rect(x0, y0, x1, y1), fill)

    def round(self, x, y, rx, ry=None, fill=False):
        self.line(_oval(x, y, rx, ry or rx, 20), fill)

    def outline(self):
        self.rect(-self.w / 2, -self.d / 2, self.w / 2, self.d / 2, True)


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _oval(x, y, rx, ry, n=12):
    return [(x + rx * math.cos(2 * math.pi * i / n), y + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _faucet(k, x, y, z):
    k.box(x - .05, y - .05, x + .05, y + .05, z, z + .45, METAL)
    k.box(x - .04, y - .42, x + .04, y - .05, z + .38, z + .45, METAL)


# ---------------------------------------------------------------- plumbing
def _wc(k, tank):
    w, d, y = k.w, k.d, -k.d / 2 + .85
    k.oval(0, y + .1, .32, .6, 0, .95)
    k.oval(0, y, min(.62, w * .42), .82, .95, 1.3, holes=[_oval(0, y - .05, .4, .55)])
    k.oval(0, y - .05, .41, .56, .95, 1.0, "#DCE4E8")
    if tank:
        k.box(-.35, y + .5, .35, d / 2 - .6, 0, 1.3)
        k.box(-w / 2, d / 2 - .65, w / 2, d / 2, 1.3, k.h)
        k.rect(-w / 2, d / 2 - .65, w / 2, d / 2, True)
    else:
        k.box(-.4, y + .5, .4, d / 2, .75, 1.3)
        k.box(-.07, d / 2 - .3, .07, d / 2 - .12, 1.3, k.h, METAL)
        k.rect(-.4, y + .5, .4, d / 2, True)
    k.round(0, y, min(.62, w * .42), .82, True)
    k.round(0, y - .05, .4, .55)


def _sink(k, n=1, oval=False, legs=False):
    """A sink hung on the wall or set in a counter, with n bowls; with legs it stands on the floor, a drainboard at each end."""
    w, d, h, side = k.w, k.d, k.h, .12
    top, foot = h, 0
    if n == 2:                                          # set in a counter, so the bowls are drawn on top of it
        foot = h
        top = h + .04
    if legs:
        top, side = min(3, h - .3), .35 if n == 1 else (k.w - 1.4 * n) / 2
        foot = top - 1.1
        for x in (-w / 2 + .12, w / 2 - .12):
            for y in (-d / 2 + .12, d / 2 - .12):
                k.box(x - .06, y - .06, x + .06, y + .06, 0, top - .12, METAL)
        k.box(-w / 2, d / 2 - .08, w / 2, d / 2, top - .12, h)
    each, holes = (w - 2 * side) / n, []
    y0, y1 = -d / 2 + min(.3, .16 * d), d / 2 - min(.5, .28 * d)
    for i in range(n):
        x0 = -w / 2 + side + each * i
        holes.append(_oval(x0 + each / 2, (y0 + y1) / 2, each / 2 - .04, (y1 - y0) / 2) if oval else _rect(x0 + .06, y0, x0 + each - .06, y1))
    if legs:
        k.box(-w / 2, -d / 2, w / 2, d / 2, top - .12, top, holes=holes)
        k.box(-w / 2 + side, y0 - .06, w / 2 - side, y1 + .06, foot, top - .12, holes=holes)
    else:
        k.box(-w / 2, -d / 2, w / 2, d / 2, 0 if n == 1 else h - .5, h if n == 1 else top, holes=holes)
    for r in holes:
        k.ring(r, foot, foot + (.06 if n != 2 else .015), "#D5DDE1" if n != 2 else "#8E999F", posts=False)
    k.outline()
    for r in holes:
        k.line(r)
    if legs and n > 1:
        for s in (-1, 1):
            for j in (1, 2, 3):
                x = s * (w / 2 - side * j / 4)
                k.line([(x, y0), (x, y1)], close=False)
    for i in range(max(1, n - 1)):
        x = 0 if n < 3 else (i - .5) * each
        _faucet(k, x, d / 2 - .16, top)
        k.round(x, d / 2 - .16, .07)


def _vanity(k):
    w, d, h = k.w, k.d, k.h
    hole = _oval(0, -.08, min(.75, w * .3), .5)
    k.box(-w / 2 + .04, -d / 2 + .3, w / 2 - .04, d / 2, 0, .33, DARK)
    k.box(-w / 2 + .04, -d / 2 + .1, w / 2 - .04, d / 2, .33, h - .12)
    k.box(-w / 2, -d / 2, w / 2, d / 2, h - .12, h, WHITE, holes=[hole])
    k.edges += [0, -d / 2 + .1, .45, 0, -d / 2 + .1, h - .25]
    _faucet(k, 0, d / 2 - .2, h)
    k.outline()
    k.line(hole)
    k.round(0, d / 2 - .2, .07)


def _tub(k):
    w, d, h = k.w, k.d, k.h
    hole = [(x * (w / 2 - .25), y * (d / 2 - .25)) for x, y in ((-.9, -1), (.9, -1), (1, -.75), (1, .75), (.9, 1), (-.9, 1), (-1, .75), (-1, -.75))]
    k.box(-w / 2, -d / 2, w / 2, d / 2, 0, h, holes=[hole])
    k.ring(hole, 0, .35, "#E3EAED", posts=False)
    k.outline()
    k.line(hole)
    k.round(-w / 2 + .6, 0, .1)


def _shower(k, glass=False):
    w, d, h, t = k.w, k.d, k.h, .08
    k.box(-w / 2, -d / 2, w / 2, d / 2, 0, .3)
    k.box(-w / 2, d / 2 - t, w / 2, d / 2, .3, h)
    for s in (-1, 1):
        k.box(*sorted((s * w / 2, s * (w / 2 - t)))[:1], -d / 2, sorted((s * w / 2, s * (w / 2 - t)))[1], d / 2 - t, .3, h)
    if glass:
        k.box(-w / 2 + t, -d / 2, w / 2 - t, -d / 2 + .04, .3, h - .5, GLASS, a=.35)
    k.box(-.04, d / 2 - .5, .04, d / 2 - t, h - .5, h - .42, METAL)
    k.outline()
    k.line([(-w / 2, -d / 2), (w / 2, d / 2)], close=False)
    k.line([(-w / 2, d / 2), (w / 2, -d / 2)], close=False)
    k.round(0, 0, .12, fill=True)


def _mop(k):
    w, d = k.w, k.d
    hole = _rect(-w / 2 + .18, -d / 2 + .18, w / 2 - .18, d / 2 - .18)
    k.box(-w / 2, -d / 2, w / 2, d / 2, 0, k.h, holes=[hole])
    k.ring(hole, 0, .3, "#D5DDE1", posts=False)
    k.outline()
    k.line(hole)
    k.round(0, 0, .14)


def _tank(k):
    r = min(k.w, k.d) / 2
    k.oval(0, 0, r, r, .15, k.h - .1, n=16)
    k.oval(0, 0, r * .9, r * .9, 0, .15, DARK, n=8)
    for s in (-.5, .5):
        k.oval(s * r, 0, .05, .05, k.h - .1, k.h, "#B8733A", n=4)
        k.round(s * r, 0, .06)
    k.plan.insert(0, [1, [list(p) for p in _oval(0, 0, r, r, 24)] + [list(_oval(0, 0, r, r, 24)[0])]])


def _drain(k):
    r = min(k.w, k.d) / 2
    k.oval(0, 0, r, r, 0, k.h)
    k.round(0, 0, r, fill=True)
    k.round(0, 0, r * .5)


def _fountain(k):
    w, d, h = k.w, k.d, k.h
    for x0, x1, up in ((-w / 2, -.04, 0), (.04, w / 2, .25)):
        k.box(x0, -d / 2, x1, d / 2, up, h - .25 + up)
        x = (x0 + x1) / 2
        k.oval(x, -.12, (x1 - x0) * .36, d * .28, h - .25 + up, h - .22 + up, METAL)
        k.rect(x0, -d / 2, x1, d / 2, True)
        k.round(x, -.12, (x1 - x0) * .36, d * .28)


# ---------------------------------------------------------------- cabinets and appliances
def _counter(k):
    w, d, h = k.w, k.d, k.h
    k.box(-w / 2, -d / 2 + .35, w / 2, d / 2, 0, .33, DARK)
    k.box(-w / 2, -d / 2 + .1, w / 2, d / 2, .33, h - .12)
    k.box(-w / 2, -d / 2, w / 2, d / 2, h - .12, h, "#D9D6CF")
    n, y = max(1, round(w / 1.5)), -d / 2 + .1
    for i in range(1, n):
        x = -w / 2 + w * i / n
        k.edges += [x, y, .33, x, y, h - .12]
    k.edges += [-w / 2, y, h - .7, w / 2, y, h - .7]
    k.outline()


def _wallcab(k):
    w, d, h = k.w, k.d, k.h
    k.box(-w / 2, -d / 2, w / 2, d / 2, 0, h)
    n = max(1, round(w / 1.5))
    for i in range(1, n):
        x = -w / 2 + w * i / n
        k.edges += [x, -d / 2, 0, x, -d / 2, h]
    k.outline()


def _range(k, across=2):
    w, d, h = k.w, k.d, k.h
    k.box(-w / 2, -d / 2 + .08, w / 2, d / 2, 0, h - .1)
    k.box(-w / 2, d / 2 - .15, w / 2, d / 2, h - .1, h + .35)
    k.box(-w / 2 + .15, -d / 2, w / 2 - .15, -d / 2 + .08, h - .75, h - .68, METAL)
    k.outline()
    for i in range(across):
        x = -w / 2 + w * (i + .5) / across
        for y in (-.48, .45):
            k.oval(x, y, .3, .3, h - .1, h - .02, "#3B4246", n=8)
            k.round(x, y, .3)
    k.line([(-w / 2, d / 2 - .15), (w / 2, d / 2 - .15)], close=False)


def _cook(k, kind):
    w, d, h = k.w, k.d, k.h
    top = min(h, 3)
    k.box(-w / 2, -d / 2, w / 2, d / 2, .5, top - .1)
    for x in (-w / 2 + .1, w / 2 - .1):
        for y in (-d / 2 + .1, d / 2 - .1):
            k.box(x - .06, y - .06, x + .06, y + .06, 0, .5, DARK)
    k.box(-w / 2, d / 2 - .15, w / 2, d / 2, top - .1, max(h, top + .3))
    k.outline()
    if kind == "fry":
        for s in (-1, 1):
            r = (s * w / 4 - .22, -d / 2 + .45, s * w / 4 + .22, d / 2 - .5)
            k.box(*r, top - .1, top, DARK)
            k.rect(*r)
    else:
        r = (-w / 2 + .15, -d / 2 + .45, w / 2 - .15, d / 2 - .2)
        k.box(*r, top - .1, top, DARK)
        k.rect(*r)
        for j in range(1, 9 if kind == "char" else 0):
            x = r[0] + (r[2] - r[0]) * j / 9
            k.line([(x, r[1]), (x, r[3])], close=False)


def _fridge(k, doors=1):
    w, d, h = k.w, k.d, k.h
    y = -d / 2 + .2
    k.box(-w / 2, y, w / 2, d / 2, 0, h)
    for i in range(doors):
        x0, x1 = -w / 2 + w * i / doors + .02, -w / 2 + w * (i + 1) / doors - .02
        k.box(x0, y - .15, x1, y, .3, h - .1)
        x = x1 - .15 if i == 0 and doors > 1 else x0 + .1
        k.box(x, y - .2, x + .05, y - .15, h * .4, h * .7, METAL)
    k.outline()
    k.line([(-w / 2, y), (w / 2, y)], close=False)


def _washer(k):
    w, d, h = k.w, k.d, k.h
    k.box(-w / 2, -d / 2, w / 2, d / 2, 0, h)
    k.edges += [c for a, b in zip(_oval(0, 0, .6, .6), _oval(0, 0, .6, .6)[1:] + _oval(0, 0, .6, .6)[:1]) for c in (a[0], -d / 2 - .01, h * .5 + a[1], b[0], -d / 2 - .01, h * .5 + b[1])]
    k.outline()
    k.round(0, 0, .7)


def _worktable(k):
    w, d, h = k.w, k.d, k.h
    k.box(-w / 2, -d / 2, w / 2, d / 2, h - .12, h)
    k.box(-w / 2 + .1, -d / 2 + .1, w / 2 - .1, d / 2 - .1, .8, .86)
    for x in (-w / 2 + .12, w / 2 - .12):
        for y in (-d / 2 + .12, d / 2 - .12):
            k.box(x - .06, y - .06, x + .06, y + .06, 0, h - .12, METAL)
    k.outline()
    k.rect(-w / 2 + .14, -d / 2 + .14, w / 2 - .14, d / 2 - .14)


# ---------------------------------------------------------------- furniture
def _chair(k, x, y, to, r=.7, c="#7C8A92"):
    """A chair whose sitter faces the way `to`: a unit step (dx, dy)."""
    dx, dy = to
    k.box(x - r, y - r, x + r, y + r, 1.35, 1.5, c)
    k.box(x - .12, y - .12, x + .12, y + .12, .1, 1.35, DARK)
    k.box(x - .5, y - .5, x + .5, y + .5, 0, .1, DARK)
    if dx:
        k.box(*sorted((x - dx * r, x - dx * (r - .12)))[:1], y - r, sorted((x - dx * r, x - dx * (r - .12)))[1], y + r, 1.5, 2.85, c)
        k.line([(x - dx * (r - .14), y - r), (x - dx * (r - .14), y + r)], close=False)
    else:
        a, b = sorted((y - dy * r, y - dy * (r - .12)))
        k.box(x - r, a, x + r, b, 1.5, 2.85, c)
        k.line([(x - r, y - dy * (r - .14)), (x + r, y - dy * (r - .14))], close=False)
    k.plan.insert(len(k.plan) - 1, [1, [list(p) for p in _rect(x - r, y - r, x + r, y + r)] + [[x - r, y - r]]])


def _top(k, x0, y0, x1, y1, h, c=None):
    k.box(x0, y0, x1, y1, h - .12, h, c)
    k.rect(x0, y0, x1, y1, True)


def _seats(k, four):
    w, d = k.w, k.d
    for s in (-1, 1):
        for y in ((-d / 4, d / 4) if four else (0,)):
            _chair(k, s * (w / 2 - .78), y, (-s, 0))
    _top(k, -w / 2 + 1.65, -d / 2 + .1, w / 2 - 1.65, d / 2 - .1, k.h)
    k.box(-.15, -.15, .15, .15, .1, k.h - .12, DARK)
    k.box(-.8, -.8, .8, .8, 0, .1, DARK)


def _booth(k):
    w, d, h = k.w, k.d, k.h
    for s in (-1, 1):
        a, b = sorted((s * w / 2, s * (w / 2 - 1.75)))
        k.box(a, -d / 2, b, d / 2, 0, 1.5, "#8A5A44")
        k.rect(a, -d / 2, b, d / 2, True)
        a, b = sorted((s * w / 2, s * (w / 2 - .4)))
        k.box(a, -d / 2, b, d / 2, 1.5, h, "#8A5A44")
        k.rect(a, -d / 2, b, d / 2)
    _top(k, -w / 2 + 1.95, -d / 2 + .15, w / 2 - 1.95, d / 2, 2.5)
    k.box(-.12, -.5, .12, .5, 0, 2.38, DARK)


def _desk(k):
    w, d, h = k.w, k.d, k.h
    for x in (-w / 2, w / 2 - .12):
        k.box(x, -d / 2 + .1, x + .12, d / 2 - .1, 0, h - .12)
    k.box(-w / 2 + .12, -d / 2 + .1, w / 2 - .12, -d / 2 + .2, .5, h - .12)
    k.box(w / 2 - 1.5, -d / 2 + .3, w / 2 - .12, d / 2 - .1, .3, h - .12)
    _chair(k, 0, d / 2 + .75, (0, -1))
    _top(k, -w / 2, -d / 2, w / 2, d / 2, h)


def _stations(k):
    w, d, h = k.w, k.d, k.h
    for s in (-1, 1):
        a, b = sorted((s * .08, s * d / 2))
        _top(k, -w / 2, a, w / 2, b, 2.5)
        _chair(k, 0, s * (d / 2 + .8), (0, -s))
        for x in (-w / 2, w / 2 - .1):
            k.box(x, a, x + .1, b, 0, 2.38)
    k.box(-w / 2, -.08, w / 2, .08, 0, h, "#8FA0A8")


def _table(k):
    w, d, h = k.w, k.d, k.h
    n = max(1, int(w / 2.6))
    for i in range(n):
        for s in (-1, 1):
            _chair(k, -w / 2 + w * (i + .5) / n, s * (d / 2 + .7), (0, -s))
    _top(k, -w / 2, -d / 2, w / 2, d / 2, h)
    for x in ((-w / 4, w / 4) if w > 5 else (0,)):
        k.box(x - .3, -d / 4, x + .3, d / 4, 0, h - .12, DARK)


def _waiting(k):
    w, d, h = k.w, k.d, k.h
    n = max(1, round(w / 2.5))
    for i in range(n):
        a, b = -w / 2 + w * i / n + .08, -w / 2 + w * (i + 1) / n - .08
        k.box(a, -d / 2, b, d / 2, .5, 1.45)
        k.box(a, d / 2 - .3, b, d / 2, 1.45, h)
        for x in (a, b - .15):
            k.box(x, -d / 2, x + .15, d / 2 - .3, 1.45, 2.05)
        k.rect(a, -d / 2, b, d / 2, True)
        k.line([(a, d / 2 - .3), (b, d / 2 - .3)], close=False)


def _shelves(k, two):
    w, d, h = k.w, k.d, k.h
    k.box(-w / 2, -d / 2, w / 2, d / 2, 0, .5)
    if two:
        k.box(-w / 2, -.08, w / 2, .08, .5, h)
    else:
        k.box(-w / 2, d / 2 - .08, w / 2, d / 2, .5, h)
    n = max(2, round((h - .5) / 1.4))
    k.outline()
    for i in range(1, n):
        z = .5 + (h - .5) * i / n
        k.box(-w / 2, -d / 2 + .3, w / 2, d / 2 - (.3 if two else .08), z, z + .08)
    if two:
        k.line([(-w / 2, 0), (w / 2, 0)], close=False)
    for j in range(1, int(w / 4 + .5)):
        k.line([(-w / 2 + 4 * j, -d / 2), (-w / 2 + 4 * j, d / 2)], close=False)


def _checkout(k):
    w, d, h = k.w, k.d, k.h
    m = w / 2 - min(3, w * .4)
    k.box(-w / 2, -d / 2, m, d / 2, 0, h)
    k.box(m, -d / 2, w / 2, d / 2, 0, h - .3)
    k.outline()
    k.line([(m, -d / 2), (m, d / 2)], close=False)


# ---------------------------------------------------------------- heating, lights, the elevator, an awning
def _rooftop(k):
    w, d, h = k.w, k.d, k.h
    k.box(-w / 2 + .3, -d / 2 + .3, w / 2 - .3, d / 2 - .3, 0, .4, DARK)
    k.box(-w / 2, -d / 2, w / 2, d / 2, .4, h - .15)
    r, n = min(d * .36, w / 5), 2 if w > 1.6 * d else 1
    k.outline()
    for i in range(n):
        x = w / 2 - r * 1.3 - i * 2.3 * r
        k.oval(x, 0, r, r, h - .15, h, DARK)
        k.round(x, 0, r)
        k.round(x, 0, r * .25)
    x = w / 2 - r * 1.3 - n * 2.3 * r + r
    if x > -w / 2 + .5:
        for z in (1.2, 1.6, 2.0, 2.4):
            if z < h - .5:
                k.edges += [-w / 2 + .3, -d / 2 - .01, z, x - .2, -d / 2 - .01, z]


def _condenser(k):
    w, d, h = k.w, k.d, k.h
    k.box(-w / 2, -d / 2, w / 2, d / 2, 0, h - .08)
    r = min(w, d) * .38
    k.oval(0, 0, r, r, h - .08, h, DARK)
    k.outline()
    k.round(0, 0, r)


def _furnace(k):
    w, d, h = k.w, k.d, k.h
    k.box(-w / 2, -d / 2, w / 2, d / 2, 0, h)
    k.edges += [-w / 2, -d / 2 - .01, h * .5, w / 2, -d / 2 - .01, h * .5]
    k.outline()
    k.line([(-w / 2, -d / 2), (w / 2, d / 2)], close=False)


def _roundlight(k):
    r = min(k.w, k.d) / 2
    k.oval(0, 0, r, r, 0, k.h, n=12)
    k.round(0, 0, r, fill=True)


def _fan(k):
    r = min(k.w, k.d) / 2
    k.box(-r * .7, -r * .7, r * .7, r * .7, 0, k.h * .45)
    k.oval(0, 0, r, r, k.h * .45, k.h * .8)
    k.oval(0, 0, r * .6, r * .6, k.h * .8, k.h, DARK, n=8)
    k.rect(-r * .7, -r * .7, r * .7, r * .7, True)
    k.round(0, 0, r)


def _lift(k):
    w, d = k.w, k.d
    k.box(-w / 2, -d / 2, w / 2, d / 2, 0, k.h)
    k.outline()
    k.line([(-w / 2, -d / 2), (w / 2, d / 2)], close=False)
    k.line([(-w / 2, d / 2), (w / 2, -d / 2)], close=False)


def _awning(k):
    w, d, h = k.w, k.d, k.h
    top = lambda p: .25 + (h - .25) * (p[1] + d / 2) / d
    r = _rect(-w / 2, -d / 2, w / 2, d / 2)
    k.parts.setdefault((k.c, 1), []).extend(G.prism(r, lambda p: max(0, top(p) - .08) if p[1] > 0 else 0, top)[0])
    k.edges += G.prism_edges(r, lambda p: max(0, top(p) - .08) if p[1] > 0 else 0, top)
    k.outline()
    for i in range(1, max(2, round(w / 2))):
        x = -w / 2 + w * i / max(2, round(w / 2))
        k.line([(x, -d / 2), (x, d / 2)], close=False)


def _bar(k):
    """A grab bar on the wall behind a toilet, with its two brackets."""
    w, d, h = k.w, k.d, k.h
    k.box(-w / 2, -d / 2, w / 2, d / 2 - .04, h / 2 - .06, h / 2 + .06, METAL)
    for s in (-1, 1):
        k.box(s * w / 2 - .1, d / 2 - .05, s * w / 2 + .1, d / 2, h / 2 - .1, h / 2 + .1, METAL)
    k.rect(-w / 2, -d / 2, w / 2, d / 2, True)


def _urinal(k):
    w, d, h = k.w, k.d, k.h
    hole = _oval(0, -.08, w * .3, d * .3)
    k.box(-w / 2, -.12, w / 2, d / 2, .35, h)
    k.oval(0, -.08, w * .46, d / 2 - .1, 0, .75, holes=[hole])
    k.oval(0, -.08, w * .3, d * .3, 0, .3, "#DCE4E8")
    k.box(-.07, d / 2 - .3, .07, d / 2 - .1, h, h + .45, METAL)
    k.rect(-w / 2, -.12, w / 2, d / 2, True)
    k.round(0, -.08, w * .46, d / 2 - .1, fill=True)
    k.round(0, -.08, w * .3, d * .3)


def _stall(k):
    """A toilet compartment: a panel on each side, and a front with its door near one end, all a foot off the floor."""
    w, d, h, t, up = k.w, k.d, k.h, .09, 1.0
    door = 2.75 if w > 4 else 2.1
    x1 = w / 2 - .3
    x0 = x1 - door
    for a, b in ((-w / 2, -w / 2 + t), (w / 2 - t, w / 2)):
        k.box(a, -d / 2, b, d / 2, up, h)
        k.rect(a, -d / 2, b, d / 2, True)
    for a, b in ((-w / 2 + t, x0), (x1, w / 2 - t)):
        k.box(a, -d / 2, b, -d / 2 + t, up, h)
        k.rect(a, -d / 2, b, -d / 2 + t, True)
        k.box(a if a > 0 else b - .2, -d / 2, b if a > 0 else b, -d / 2 + t, 0, up, METAL)
    k.box(x0 + .02, -d / 2 + .02, x1 - .02, -d / 2 + t - .02, up, h - .1)
    out = -1 if w > 4 else 1                                # the wide one's door opens out, the others' in
    k.line([(x0, -d / 2 + t / 2), (x0, -d / 2 + t / 2 + out * door)], close=False)
    k.line([(x0 + door * math.sin(math.pi * i / 16), -d / 2 + t / 2 + out * door * math.cos(math.pi * i / 16)) for i in range(9)], close=False)


def _pump(k):
    """A fuel pump on its raised island: a hose with its nozzle and a screen on each side."""
    w, d, h = k.w, k.d, k.h
    k.box(-w / 2, -d / 2, w / 2, d / 2, 0, .5, "#B9BBB6")
    a, b = min(w * .3, 1.4), min(d * .3, .8)
    k.box(-a, -b, a, b, .5, h - 1.2)
    k.box(-a, -b * .7, a, b * .7, h - 1.2, h, "#E8ECEE")
    for s in (-1, 1):
        k.box(-a * .5, *sorted((s * b, s * (b + .04)))[:1], a * .5, sorted((s * b, s * (b + .04)))[1], h - 2.6, h - 1.7, DARK)
        k.box(s * a - (.12 if s > 0 else 0), -.1, s * a + (0 if s > 0 else .12), .1, 1.6, 3.2, DARK)
    k.outline()
    k.rect(-a, -b, a, b, True)
    k.rect(-a * .5, -b, a * .5, b)


def _fueltank(k):
    """A round tank lying on two saddles."""
    w, d, h = k.w, k.d, k.h
    r = min(d, h - .8) / 2
    ring = _oval(0, h - r, r, r, 16)                        # (y, z) of its end
    m = k.parts.setdefault((k.c, 1), [])
    for i in range(16):
        (y0, z0), (y1, z1) = ring[i - 1], ring[i]
        m += G.quad((-w / 2, y0, z0), (-w / 2, y1, z1), (w / 2, y1, z1), (w / 2, y0, z0))
        m += [-w / 2, 0, h - r, -w / 2, y1, z1, -w / 2, y0, z0, w / 2, 0, h - r, w / 2, y0, z0, w / 2, y1, z1]
        k.edges += [-w / 2, y0, z0, -w / 2, y1, z1, w / 2, y0, z0, w / 2, y1, z1]
        if i % 4 == 0:
            k.edges += [-w / 2, y1, z1, w / 2, y1, z1]
    for s in (-1, 1):
        x = s * w * .3
        k.box(x - .4, -r * .8, x + .4, r * .8, 0, h - r - r * .55, "#B9BBB6")
    k.oval(0, 0, .7, .7, h - .15, h + .3, DARK, n=8)
    k.rect(-w / 2, -r, w / 2, r, True)
    k.line([(-w / 2, 0), (w / 2, 0)], close=False)
    k.round(0, 0, .7)


FIGS = {"bar": _bar, "urinal": _urinal, "stall": _stall, "pump": _pump, "fueltank": _fueltank, "wc": lambda k: _wc(k, False), "wctank": lambda k: _wc(k, True), "lav": lambda k: _sink(k, 1, True), "sink": _sink, "sink2": lambda k: _sink(k, 2), "sink1leg": lambda k: _sink(k, 1, legs=True),
        "sink3leg": lambda k: _sink(k, 3, legs=True), "vanity": _vanity, "tub": _tub, "shower": _shower, "showerglass": lambda k: _shower(k, True), "mop": _mop, "tank": _tank, "drain": _drain,
        "fountain": _fountain, "counter": _counter, "wallcab": _wallcab, "range": _range, "range6": lambda k: _range(k, 3), "griddle": lambda k: _cook(k, "griddle"), "char": lambda k: _cook(k, "char"),
        "fry": lambda k: _cook(k, "fry"), "fridge": _fridge, "fridge2": lambda k: _fridge(k, 2), "washer": _washer, "worktable": _worktable, "table2": lambda k: _seats(k, False), "table4": lambda k: _seats(k, True),
        "booth": _booth, "desk": _desk, "stations": _stations, "table": _table, "waiting": _waiting, "gondola": lambda k: _shelves(k, True), "shelves": lambda k: _shelves(k, False), "checkout": _checkout,
        "rooftop": _rooftop, "condenser": _condenser, "furnace": _furnace, "round": _roundlight, "fan": _fan, "lift": _lift, "awning": _awning}
LEAST = .55      # a thing narrower than this stays a box: its pieces would not fit in it
SMALL = {"round", "drain", "bar"}


@functools.lru_cache(maxsize=512)
def _drawn(fig, w, d, h, c):
    k = _Pen(w, d, h, c)
    FIGS[fig](k)
    return tuple((q, tuple(m)) for q, m in k.parts.items()), tuple(k.edges), tuple((f, tuple(map(tuple, p))) for f, p in k.plan)


def place(fig, p, w, d, h, rot, z, color):
    """(parts, edges, plan lines) of a figure at its place, or None where the size leaves no room for it."""
    if fig not in FIGS or fig not in SMALL and min(w, d) < LEAST or min(w, d, h) <= 0:
        return None
    parts, edges, plan = _drawn(fig, round(w, 4), round(d, 4), round(h, 4), color)
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))

    def put(v):
        out = [0.0] * len(v)
        out[0::3] = [p[0] + x * c - y * s for x, y in zip(v[0::3], v[1::3])]
        out[1::3] = [p[1] + x * s + y * c for x, y in zip(v[0::3], v[1::3])]
        out[2::3] = [z + q for q in v[2::3]]
        return out
    return ([{"c": q, **({"a": a} if a != 1 else {}), "m": put(m)} for (q, a), m in parts], put(edges),
            [[f, [[round(p[0] + x * c - y * s, 3), round(p[1] + x * s + y * c, 3)] for x, y in r]] for f, r in plan])


# ---------------------------------------------------------------- rooms from inside
FLOORS = {"FLR-LVT": "#B9A78E", "FLR-PT": "#CBC8C0", "FLR-CPT": "#75828D", "FLR-WOOD": "#B5834F", "FLR-VCT": "#D3CFC3", "FLR-SEAL": "#AEAEA8", "FLR-EPOXY": "#9FA9AE", "FLR-LAM": "#BC9468",
          "FLR-BROADLOOM": "#A79E92", "FLR-QUARRY": "#9A5B46", "FLR-SHEET": "#C4C6BE"}
WALLS = {"PNT-WALL": "#ECE9E0", "PNT-WALL-RES": "#EDE9DE", "WT-CER": "#DCE7E9", "WALLCOVER": "#D9CDB6", "FRP": "#EFF1F1"}
BASES = {"BASE-RB": "#565D62", "WD-BASE": "#F7F5F0", "BASE-TILE": "#B4BCBE"}
LIDS = {"CLG-ACT": "#F1F1EC", "CLG-VINYL": "#F3F4F2", "CLG-GWB": "#F4F2EC", "DRY-WOOD": "#F4F2EC"}
TILED = {"CLG-ACT", "CLG-VINYL"}


def _across(poly, axis, step):
    """Lines a step apart across an outline: along y when axis is 0, along x when it is 1."""
    lo, hi = min(p[axis] for p in poly), max(p[axis] for p in poly)
    at, out = lo + ((hi - lo) % step) / 2 or lo + step, []
    if at - lo < .05:
        at += step
    while at < hi - .05:
        hit = sorted(p[1 - axis] + (at - p[axis]) * (q[1 - axis] - p[1 - axis]) / (q[axis] - p[axis]) for p, q in zip(poly, [*poly[1:], poly[0]]) if (p[axis] > at) != (q[axis] > at))
        out += [((at, a), (at, b)) if axis == 0 else ((a, at), (b, at)) for a, b in zip(hit[0::2], hit[1::2])]
        at += step
    return out


def lining(model, sol, T):
    """[(color, triangles, lines)] of the finishes a person sees standing in each room: the floor, the paint or tile on its walls
    with the doors and windows left open, the base, and the ceiling. Drawn while walking through the model."""
    els, E = sol["els"], {e["id"]: e for e in model["els"]}
    elev = {l["id"]: l["elev"] for l in model["levels"]}
    live = [(i, r) for i, r in els.items() if r.get("ph") != "demo" and r.get("plan")]
    walls = [(r, T[r["type"]]) for i, r in live if r["kind"] == "wall" and r["plan"].get("poly")]
    openings = [r for i, r in live if r["kind"] in ("door", "window") and r["plan"].get("c") and r.get("z")]
    floors = [r for i, r in live if r["kind"] == "floor" and r.get("z")]
    lids = [r for i, r in live if r["kind"] == "ceiling" and r["plan"].get("poly")]
    out = {}

    def add(c, m, e=()):
        got = out.setdefault(c, ([], []))
        got[0].extend(m)
        got[1].extend(e)

    def flat(poly, z, holes, c):
        for ring in G.minus(poly, holes, .5) if holes else [poly]:
            m = []
            for t in G.triangles(ring):
                for p in t:
                    m += [p[0], p[1], z]
            add(c, m)

    for i, r in live:
        if r["kind"] != "room" or not r["plan"].get("poly"):
            continue
        e, z, poly = E[i], elev[r["level"]], G.ccw([tuple(p) for p in r["plan"]["poly"]])
        h = r["q"].get("height") or 9
        well = lambda at: [w for f in floors if abs(f["z"][1] - at) < 1.2 for w in f["plan"].get("holes") or []]
        if e.get("floor"):
            flat(poly, z + .05, well(z), FLOORS.get(e["floor"], "#C2BDB2"))
        mine = [c for c in lids if c["level"] == r["level"] and G.shared(poly, c["plan"]["poly"]) > .5 * abs(G.area(poly))]
        tilt = next((c["plan"]["tilt"] for c in mine if c["plan"].get("tilt")), None)
        if e.get("ceiling") and not mine and r["q"].get("ceiling", 1) > 0:
            up = min((f["z"][1] for f in floors if f["z"][1] > z + 5), default=z + 1e3)
            gone, c = well(up), LIDS.get(e["ceiling"], "#F1F1EC")
            flat(poly, z + h, gone, c)
            if e["ceiling"] in TILED and not gone:
                wide = max(p[0] for p in poly) - min(p[0] for p in poly) > max(p[1] for p in poly) - min(p[1] for p in poly)
                add(c, [], [v for ax, step in ((0, 4 if wide else 2), (1, 2 if wide else 4)) for a, b in _across(poly, ax, step) for v in (*a, z + h - .02, *b, z + h - .02)])

        def top(p):
            if not tilt:
                return z + h
            return z + next((k[0] * p[0] + k[1] * p[1] + k[2] for ring, k in tilt if G.inside(p, ring)), min(abs(k[0] * p[0] + k[1] * p[1] + k[2]) for _, k in tilt))
        poly = G.straight(poly)
        for a, b in zip(poly, [*poly[1:], poly[0]]):
            L = math.dist(a, b)
            if L < .2:
                continue
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            n = (-u[1], u[0])                                   # into the room
            at = lambda s, k=.06: (a[0] + u[0] * s + n[0] * k, a[1] + u[1] * s + n[1] * k)
            cuts, stops = [], {0.0, L}
            for o in openings:
                c, w = o["plan"]["c"], o["plan"]["w"]
                s, k = (c[0] - a[0]) * u[0] + (c[1] - a[1]) * u[1], (c[0] - a[0]) * n[0] + (c[1] - a[1]) * n[1]
                if -o["plan"]["t"] / 2 - .3 < k < .1 and abs(o["plan"]["u"][0] * u[0] + o["plan"]["u"][1] * u[1]) > .97 and s + w / 2 > 0 and s - w / 2 < L and o["z"][1] > z + .1 and o["z"][0] < z + h:
                    cuts.append((s - w / 2 - .12, s + w / 2 + .12, max(z, o["z"][0] - .12) if o["kind"] == "window" else z, o["z"][1] + .12, o["kind"]))
                    stops |= {min(L, max(0.0, x)) for x in cuts[-1][:2]}
            if tilt:
                stops |= {s * 1.0 for s in range(1, int(L))}
            ps = sorted(stops)
            for s0, s1 in zip(ps, ps[1:]):
                if s1 - s0 < .02:
                    continue
                mid = (s0 + s1) / 2
                w = next(((x, t) for x, t in walls if x["z"][1] > z + .5 and x["z"][0] < z + 3 and G.inside(at(mid, -.12), x["plan"]["poly"])), None)
                if not w or w[1].get("glass"):
                    continue
                board = w[1].get("layers") and "gypsum" in w[1]["layers"][-1]["name"].lower()
                c = WALLS.get(e.get("walls")) or ("#D6D2C8" if e.get("walls") or board and w[1].get("ext") else None)
                here = sorted((q for q in cuts if q[0] <= mid <= q[1]), key=lambda q: q[2])
                high = w[0]["z"][1] if w[0]["z"][1] < z + min(h - .5, 7.9) else 1e9      # a low wall ends below the ceiling
                t0, t1 = (min(high, top(at(s, .3))) for s in (s0 + .01, s1 - .01))
                p, q = at(max(0, s0 - .012)), at(min(L, s1 + .012))     # a hair over each other, so no line shows between them
                foot = z
                for o in [*here, None]:
                    hi0, hi1 = (min(t0, o[2]), min(t1, o[2])) if o else (t0, t1)
                    if c and min(hi0, hi1) > foot + .02:
                        add(c, G.quad((*p, foot), (*q, foot), (*q, hi1), (*p, hi0)))
                    foot = max(foot, o[3]) if o else foot
                if e.get("base_f") and not any(o[4] == "door" for o in here):
                    p, q = at(s0, .1), at(s1, .1)
                    add(BASES.get(e["base_f"], "#8A8F92"), G.quad((*p, z), (*q, z), (*q, z + .34), (*p, z + .34)), [*p, z + .34, *q, z + .34])
                if e.get("ceiling") or mine:
                    add("#F1F1EC", [], [*at(s0), t0 - .01, *at(s1), t1 - .01])
            add("#F1F1EC", [], [*at(0), z, *at(0), min(z + h, top(at(.05, .3)))])
    return [(c, m, l) for c, (m, l) in out.items() if m or l]
