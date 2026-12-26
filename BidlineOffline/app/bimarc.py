"""Curved walls. A wall may carry "bulge", the tangent of a quarter of the angle it turns through from a to b: positive when it
runs counter-clockwise, 1 for a half circle. The wall is worked out flat, as if it were rolled out straight along its center
line, and then bent into short straight bands, so openings, mullions and sloped tops need no code of their own."""
import math

BAND = math.radians(5)       # the most a band turns


class Arc:
    def __init__(self, a, b, bulge):
        self.turn = 4 * math.atan(bulge)
        c = math.dist(a, b)
        self.way = 1 if bulge > 0 else -1
        self.R = c / 2 / abs(math.sin(self.turn / 2))
        u = ((b[0] - a[0]) / c, (b[1] - a[1]) / c)
        up = self.R * math.cos(self.turn / 2) * self.way          # from the chord's middle to the center, to the left
        self.c = ((a[0] + b[0]) / 2 - u[1] * up, (a[1] + b[1]) / 2 + u[0] * up)
        self.L = self.R * abs(self.turn)
        self.n = max(3, min(math.ceil(abs(self.turn) / BAND - 1e-6), math.ceil(self.L / .4)))
        self.t0 = math.atan2(a[1] - self.c[1], a[0] - self.c[0])
        self.step = self.turn / self.n
        self.ds = self.L / self.n
        self.k = math.cos(self.step / 2)                          # a band's faces lie this much closer than on a true curve
        out = [(math.cos(self.t0 + self.step * i), math.sin(self.t0 + self.step * i)) for i in range(self.n + 1)]
        self.p = [tuple(a), *((self.c[0] + x * self.R, self.c[1] + y * self.R) for x, y in out[1:-1]), tuple(b)]
        self.l = [(-self.way * x, -self.way * y) for x, y in out]    # to the left of the way it runs

    def band(self, s):
        return min(self.n - 1, max(0, int(s // self.ds)))

    def way_at(self, s):
        """The direction the wall runs at s."""
        i = self.band(s)
        p, q = self.p[i], self.p[i + 1]
        d = math.dist(p, q)
        return (q[0] - p[0]) / d, (q[1] - p[1]) / d

    def at(self, s, y=0.0, i=None):
        """The place in plan of a point s along the center line and y to its left."""
        i = self.band(s) if i is None else i
        k = s / self.ds - i
        p, q, l, m = self.p[i], self.p[i + 1], self.l[i], self.l[i + 1]
        return tuple(p[j] + (q[j] - p[j]) * k + y * (l[j] + (m[j] - l[j]) * k) for j in (0, 1))

    def flat(self, x):
        """(s, y) of a point in plan."""
        t = (math.atan2(x[1] - self.c[1], x[0] - self.c[0]) - self.t0) * self.way % (2 * math.pi)
        if t > (abs(self.turn) + 2 * math.pi) / 2:                # nearer to the start than to the end
            t -= 2 * math.pi
        i = min(self.n - 1, max(0, int(t // abs(self.step))))
        p, q, u = self.p[i], self.p[i + 1], self.way_at((i + .5) * self.ds)
        y = ((x[1] - p[1]) * u[0] - (x[0] - p[0]) * u[1]) / self.k
        a, b = ([v[j] + w[j] * y for j in (0, 1)] for v, w in ((p, self.l[i]), (q, self.l[i + 1])))
        d = ((b[0] - a[0]) * u[0] + (b[1] - a[1]) * u[1]) or 1e-9
        return (i + ((x[0] - a[0]) * u[0] + (x[1] - a[1]) * u[1]) / d) * self.ds, y

    def cuts(self, a, b):
        return [i * self.ds for i in range(1, self.n) if a + 1e-7 < i * self.ds < b - 1e-7]

    def outline(self, ring):
        """A flat outline bent into plan."""
        out = []
        for p, q in zip(ring, [*ring[1:], ring[0]]):
            out.append(self.at(*p))
            c = self.cuts(*sorted((p[0], q[0])))
            for s in c if q[0] > p[0] else reversed(c):
                out.append(self.at(s, p[1] + (q[1] - p[1]) * (s - p[0]) / (q[0] - p[0])))
        return out

    def mesh(self, m):
        """Flat triangles, cut where the bands meet, and bent."""
        out = []
        for k in range(0, len(m), 9):
            t = [tuple(m[k:k + 3]), tuple(m[k + 3:k + 6]), tuple(m[k + 6:k + 9])]
            lo, hi = min(p[0] for p in t), max(p[0] for p in t)
            i0, i1 = self.band(lo + 1e-7), self.band(hi - 1e-7)
            for i in range(i0, i1 + 1):
                f = t
                if i > i0:
                    f = _keep(f, i * self.ds, 1)
                if i < i1:
                    f = _keep(f, (i + 1) * self.ds, -1)
                w = [(*self.at(p[0], p[1], i), p[2]) for p in f]
                for x in range(1, len(w) - 1):
                    out += [*w[0], *w[x], *w[x + 1]]
        return out

    def lines(self, e):
        out = []
        for k in range(0, len(e), 6):
            p, q = e[k:k + 3], e[k + 3:k + 6]
            c = self.cuts(*sorted((p[0], q[0])))
            P = [p, *([s, *(p[j] + (q[j] - p[j]) * (s - p[0]) / (q[0] - p[0]) for j in (1, 2))] for s in (c if q[0] > p[0] else reversed(c))), q]
            W = [(*self.at(x[0], x[1]), x[2]) for x in P]
            for a, b in zip(W, W[1:]):
                out += [*a, *b]
        return out


def _keep(f, s, side):
    out = []
    for i, p in enumerate(f):
        q = f[(i + 1) % len(f)]
        a, b = (p[0] - s) * side, (q[0] - s) * side
        if a >= 0:
            out.append(p)
        if a * b < 0:
            k = a / (a - b)
            out.append((s, p[1] + (q[1] - p[1]) * k, p[2] + (q[2] - p[2]) * k))
    return out


def of(w):
    """The curve of a wall, or None when it is straight."""
    return Arc(w["a"], w["b"], w["bulge"]) if w.get("bulge") else None


def bands(w):
    """A curved wall as its straight bands, for closing rooms and outlines."""
    c = of(w)
    return [w] if not c else [{**w, "a": p, "b": q, "_band": True} for p, q in zip(c.p, c.p[1:])]
