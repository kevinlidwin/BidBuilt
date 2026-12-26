"""Reads IFC building models (the open exchange format) for the building modeler, and writes BidLine's own models as IFC.

The reader takes the STEP text apart itself and turns every building element into triangles in feet, with its class, type,
storey, layers and the quantities the file carries (or ones measured from its solid when it carries none). It covers the
shapes that exporters write in practice: extrusions of any profile, triangulated and polygonal face sets, faceted breps,
surface models, mapped (repeated) items and openings. Shapes it cannot draw are counted and reported, never dropped in
silence. Files made from .rvt files by rvt.py come in the same way."""
import io
import math
import re
import uuid

import numpy as np

import bimgeom as G
import bimsteps

FT = 1 / 0.3048
MAX_BYTES = 700_000_000
MAX_TRIS = 6_000_000
_ENT = re.compile(rb"#(\d+)\s*=\s*([A-Za-z0-9_]+)\s*\(")
_REST = re.compile(rb"[^';]*(?:'[^']*'[^';]*)*;")
_TOK = re.compile(rb"'((?:[^']|'')*)'|#(\d+)|(\$|\*)|\.([A-Za-z0-9_]+)\.|([-+]?\d[\d.]*(?:[Ee][-+]?\d+)?)|([A-Za-z_][A-Za-z0-9_]*)\s*\(|(\()|(\))|\"([0-9A-Fa-f]*)\"")
# IFC class -> the name shown, the schedule group and a color for elements that have none
CLASSES = {
    "IFCWALL": ("Wall", "#CFC9BD"), "IFCWALLSTANDARDCASE": ("Wall", "#CFC9BD"), "IFCWALLELEMENTEDCASE": ("Wall", "#CFC9BD"), "IFCCURTAINWALL": ("Curtain wall", "#7FB2CF"), "IFCSLAB": ("Floor or slab", "#B9BCB9"), "IFCROOF": ("Roof", "#7A6A62"),
    "IFCCOVERING": ("Ceiling or covering", "#E4E2DC"), "IFCDOOR": ("Door", "#A97C50"), "IFCWINDOW": ("Window", "#8FC1DD"), "IFCCOLUMN": ("Column", "#9A8478"), "IFCBEAM": ("Beam", "#8A5A44"),
    "IFCMEMBER": ("Mullion or member", "#6C757B"), "IFCPLATE": ("Panel or plate", "#9CCBE3"), "IFCFOOTING": ("Footing", "#A6A9A7"), "IFCPILE": ("Pile", "#A6A9A7"), "IFCSTAIR": ("Stair", "#B9AE9A"), "IFCSTAIRFLIGHT": ("Stair flight", "#B9AE9A"),
    "IFCRAMP": ("Ramp", "#B9BCB9"), "IFCRAMPFLIGHT": ("Ramp", "#B9BCB9"), "IFCRAILING": ("Railing", "#6C757B"), "IFCREINFORCINGBAR": ("Reinforcing", "#8A4B3A"), "IFCSPACE": ("Room", "#BFD9C8"),
    "IFCDUCTSEGMENT": ("Duct", "#4C9BD6"), "IFCDUCTFITTING": ("Duct fitting", "#4C9BD6"), "IFCPIPESEGMENT": ("Pipe", "#4F8A4B"), "IFCPIPEFITTING": ("Pipe fitting", "#4F8A4B"), "IFCFLOWSEGMENT": ("Duct or pipe run", "#4C9BD6"),
    "IFCFLOWFITTING": ("Duct or pipe fitting", "#4C9BD6"), "IFCFLOWTERMINAL": ("Fixture or outlet", "#E8ECEE"), "IFCAIRTERMINAL": ("Air outlet", "#4C9BD6"), "IFCAIRTERMINALBOX": ("Air terminal box", "#4C9BD6"),
    "IFCSANITARYTERMINAL": ("Plumbing fixture", "#F4F6F7"), "IFCLIGHTFIXTURE": ("Light fixture", "#FFE58A"), "IFCCABLECARRIERSEGMENT": ("Cable tray", "#B9A24A"), "IFCCABLECARRIERFITTING": ("Cable tray fitting", "#B9A24A"),
    "IFCCABLESEGMENT": ("Cable", "#8E8E93"), "IFCFIRESUPPRESSIONTERMINAL": ("Sprinkler", "#D0342C"), "IFCUNITARYEQUIPMENT": ("Equipment", "#AEB7BD"), "IFCENERGYCONVERSIONDEVICE": ("Equipment", "#AEB7BD"), "IFCFLOWMOVINGDEVICE": ("Fan or pump", "#AEB7BD"),
    "IFCFLOWCONTROLLER": ("Valve or damper", "#AEB7BD"), "IFCELECTRICDISTRIBUTIONBOARD": ("Electrical panel", "#7F868B"), "IFCFURNITURE": ("Furniture", "#C7A878"), "IFCFURNISHINGELEMENT": ("Furniture", "#C7A878"),
    "IFCBUILDINGELEMENTPROXY": ("Other object", "#B7BCC0"), "IFCTRANSPORTELEMENT": ("Elevator or lift", "#9AA3AA"), "IFCGEOGRAPHICELEMENT": ("Site object", "#7FA06A"), "IFCSITE": ("Site", "#9DB386"), "IFCBUILDINGELEMENTPART": ("Part", "#B7BCC0")}
SKIP = {"IFCOPENINGELEMENT", "IFCOPENINGSTANDARDCASE", "IFCGRID", "IFCPROJECT", "IFCBUILDING", "IFCBUILDINGSTOREY", "IFCANNOTATION", "IFCVIRTUALELEMENT", "IFCDISTRIBUTIONPORT", "IFCPORT"}


class Ref(int):
    pass


class Typed(tuple):
    """A value with its type, such as IFCLABEL('x')."""


def _text(b):
    s = b.replace(b"''", b"'").decode("utf-8", "replace")
    s = re.sub(r"\\X2\\([0-9A-Fa-f]+)\\X0\\", lambda m: bytes.fromhex(m.group(1)).decode("utf-16-be", "replace"), s)
    s = re.sub(r"\\X4\\([0-9A-Fa-f]+)\\X0\\", lambda m: bytes.fromhex(m.group(1)).decode("utf-32-be", "replace"), s)
    s = re.sub(r"\\X\\([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), s)
    return re.sub(r"\\S\\(.)", lambda m: chr(ord(m.group(1)) + 128), s)


class Ifc:
    def __init__(self, data):
        if b"ISO-10303-21" not in data[:4000]:
            raise ValueError("This is not an IFC file (its first lines should say ISO-10303-21).")
        m = re.search(rb"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'", data[:200000])
        self.schema = m.group(1).decode() if m else ""
        m = re.search(rb"FILE_NAME\s*\(\s*'[^']*'\s*,\s*'[^']*'\s*,\s*\([^)]*\)\s*,\s*\([^)]*\)\s*,\s*'([^']*)'\s*,\s*'([^']*)'", data[:200000])
        self.made_by = _text(m.group(1)) if m else ""
        self.data, self.at, self.by = data, {}, {}
        pos = max(0, data.find(b"DATA;"))
        while True:
            m = _ENT.search(data, pos)
            if not m:
                break
            e = _REST.match(data, m.end())
            if not e:
                break
            i = int(m.group(1))
            k = m.group(2).upper().decode()
            self.at[i] = (k, m.end(), e.end())
            self.by.setdefault(k, []).append(i)
            pos = e.end()
        self.memo = {}

    def cls(self, i):
        r = self.at.get(i)
        return r[0] if r else ""

    def raw(self, i):
        k, a, b = self.at[i]
        return self.data[a:b]

    def args(self, i):
        """The values of entity i as Python: Ref for #n, None for $, tuples for lists, ('.X.') as text."""
        if i in self.memo:
            return self.memo[i]
        if i not in self.at:
            return []
        stack = [[]]
        for m in _TOK.finditer(self.raw(i)):
            s, ref, nul, enum, num, typ, op, cl, hx = m.groups()
            top = stack[-1]
            if ref is not None:
                top.append(Ref(ref))
            elif num is not None:
                try:
                    top.append(int(num) if num.lstrip(b"+-").isdigit() else float(num))
                except ValueError:
                    top.append(0.0)
            elif s is not None:
                top.append(_text(s))
            elif nul is not None:
                top.append(None)
            elif enum is not None:
                top.append("." + enum.decode() + ".")
            elif typ is not None:
                stack.append([("T", typ.decode().upper())])
            elif op is not None:
                stack.append([])
            elif cl is not None:
                if len(stack) == 1:
                    break
                x = stack.pop()
                stack[-1].append(Typed((x[0][1], x[1] if len(x) > 1 else None)) if x and isinstance(x[0], tuple) and x[0][:1] == ("T",) and len(x[0]) == 2 else x)
            elif hx is not None:
                top.append(hx.decode())
        self.memo[i] = stack[0]
        return stack[0]

    def numbers(self, i):
        """Every number in an entity's lists, quickly: for point and triangle lists. A leading reference is left out."""
        s = re.sub(rb"#\d+", b"", self.raw(i)).translate(None, b"();$").replace(b".T.", b"").replace(b".F.", b"").replace(b".U.", b"")
        return np.array([x for x in s.replace(b"\n", b"").replace(b"\r", b"").replace(b" ", b"").split(b",") if x], dtype=np.float64)


def _val(v):
    return v[1] if isinstance(v, Typed) else v


# ---------------------------------------------------------------- shapes
class Shapes:
    def __init__(self, f, scale, angle=1.0):
        self.f, self.s, self.angle = f, scale, angle
        self.place, self.items, self.unread = {}, {}, {}

    def pt(self, i, n=3):
        a = self.f.args(i)
        c = [float(x) for x in a[0]]
        return np.array((c + [0, 0, 0])[:n])

    def dir(self, i, d):
        if i is None:
            return np.array(d, float)
        c = [float(x) for x in self.f.args(i)[0]]
        v = np.array((c + [0, 0])[:3])
        n = np.linalg.norm(v)
        return v / n if n > 1e-12 else np.array(d, float)

    def axis3(self, i):
        m = np.eye(4)
        if i is None:
            return m
        k, a = self.f.cls(i), self.f.args(i)
        if k == "IFCAXIS2PLACEMENT2D":
            x = self.dir(a[1] if len(a) > 1 else None, (1, 0, 0))
            z = np.array([0, 0, 1.0])
        else:
            z = self.dir(a[1] if len(a) > 1 else None, (0, 0, 1))
            x = self.dir(a[2] if len(a) > 2 else None, (1, 0, 0))
            x = x - z * x.dot(z)
            n = np.linalg.norm(x)
            if n < 1e-9:
                x = np.array([0, 1.0, 0]) if abs(z[1]) < .9 else np.array([1.0, 0, 0])
                x = x - z * x.dot(z)
                n = np.linalg.norm(x)
            x = x / n
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, np.cross(z, x), z, self.pt(a[0])
        return m

    def placement(self, i):
        chain, seen = [], set()
        while i is not None and i not in self.place and i not in seen and self.f.cls(i) == "IFCLOCALPLACEMENT":
            seen.add(i)
            chain.append(i)
            i = self.f.args(i)[0]
        m = self.place.get(i, np.eye(4))
        for j in reversed(chain):
            m = m @ self.axis3(self.f.args(j)[1])
            self.place[j] = m
        return m

    def operator(self, i):
        """A cartesian transformation (a mapped item's position, with its scale)."""
        a = self.f.args(i)
        k = self.f.cls(i)
        s = float(a[3]) if len(a) > 3 and isinstance(a[3], (int, float)) else 1.0
        x = self.dir(a[0], (1, 0, 0))
        z = self.dir(a[4], (0, 0, 1)) if len(a) > 4 and isinstance(a[4], Ref) else np.array([0, 0, 1.0])
        y = self.dir(a[1], (0, 1, 0)) if a[1] is not None else np.cross(z, x)
        sy, sz = s, s
        if k.endswith("NONUNIFORM") and k.startswith("IFCCARTESIANTRANSFORMATIONOPERATOR3D"):
            sy = float(a[5]) if len(a) > 5 and a[5] is not None else s
            sz = float(a[6]) if len(a) > 6 and a[6] is not None else s
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x * s, y * sy, z * sz, self.pt(a[2])
        return m

    # ---- profiles and curves, as lists of (x, y)
    def curve(self, i, n=3):
        f = self.f
        k, a = f.cls(i), f.args(i)
        if k == "IFCPOLYLINE":
            return [tuple(self.pt(p, n)) for p in a[0]]
        if k == "IFCINDEXEDPOLYCURVE":
            dim = 2 if f.cls(a[0]) == "IFCCARTESIANPOINTLIST2D" else 3
            P = f.numbers(a[0]).reshape(-1, dim)
            P = np.hstack([P, np.zeros((len(P), 3 - dim))])[:, :n]
            if not a[1]:
                return [tuple(p) for p in P]
            out = []
            for seg in a[1]:
                ix = [int(x) - 1 for x in seg[1]]
                pts = [P[j] for j in ix]
                if seg[0] == "IFCARCINDEX" and len(pts) == 3:
                    pts = _arc3(*pts)
                for p in pts:
                    if not out or np.linalg.norm(np.array(out[-1]) - p) > 1e-9:
                        out.append(tuple(p))
            return out
        if k in ("IFCCOMPOSITECURVE", "IFCCOMPOSITECURVEONSURFACE", "IFCBOUNDARYCURVE", "IFCOUTERBOUNDARYCURVE"):
            out = []
            for s in a[0]:
                q = f.args(s)
                pts = self.curve(q[2], n)
                if q[1] == ".F.":
                    pts = pts[::-1]
                out += [p for p in pts if not out or math.dist(p, out[-1]) > 1e-9]
            return out
        if k in ("IFCCIRCLE", "IFCELLIPSE"):
            m = self.axis3(a[0])
            r1, r2 = float(a[1]), float(a[2] if k == "IFCELLIPSE" else a[1])
            return [tuple((m @ [r1 * math.cos(t), r2 * math.sin(t), 0, 1])[:n]) for t in np.linspace(0, 2 * math.pi, 28, endpoint=False)]
        if k == "IFCTRIMMEDCURVE":
            b = f.args(a[0])
            bk = f.cls(a[0])
            ends = []
            for side in (a[1], a[2]):
                v = next((x for x in side if isinstance(x, Typed)), None)
                p = next((x for x in side if isinstance(x, Ref)), None)
                ends.append((float(v[1]) if v is not None else None, self.pt(p) if p is not None else None))
            if bk in ("IFCCIRCLE", "IFCELLIPSE"):
                m = self.axis3(b[0])
                r1, r2 = float(b[1]), float(b[2] if bk == "IFCELLIPSE" else b[1])
                inv = np.linalg.inv(m)
                ang = []
                for v, p in ends:
                    if v is not None:
                        ang.append(v * self.angle)
                    else:
                        q = inv @ [*p, 1]
                        ang.append(math.atan2(q[1] / r2, q[0] / r1))
                t0, t1 = ang
                if a[3] == ".F.":
                    t0, t1 = t1, t0
                while t1 <= t0:
                    t1 += 2 * math.pi
                ts = np.linspace(t0, t1, max(3, int((t1 - t0) / .22) + 2))
                pts = [tuple((m @ [r1 * math.cos(t), r2 * math.sin(t), 0, 1])[:n]) for t in ts]
                return pts[::-1] if a[3] == ".F." else pts
            if bk == "IFCLINE":
                o = self.pt(b[0])
                vv = f.args(b[1])
                d = self.dir(vv[0], (1, 0, 0)) * float(vv[1])
                return [tuple((p if p is not None else o + d * v)[:n]) for v, p in ends]
        if k == "IFCLINE":
            return []
        raise NotImplementedError(k)

    def profile(self, i):
        """(outline, holes) of a profile."""
        f = self.f
        k, a = f.cls(i), f.args(i)
        if k in ("IFCARBITRARYCLOSEDPROFILEDEF", "IFCARBITRARYPROFILEDEFWITHVOIDS"):
            return self.curve(a[2], 2), [self.curve(h, 2) for h in (a[3] if k.endswith("VOIDS") else [])]
        if k == "IFCDERIVEDPROFILEDEF":
            o, h = self.profile(a[2])
            m = self.operator(a[3])
            t = lambda ps: [tuple((m @ [p[0], p[1], 0, 1])[:2]) for p in ps]
            return t(o), [t(x) for x in h]
        m = self.axis3(a[2]) if len(a) > 2 else np.eye(4)
        t = lambda ps: [tuple((m @ [p[0], p[1], 0, 1])[:2]) for p in ps]
        v = [float(x) if isinstance(x, (int, float)) else None for x in a]
        if k in ("IFCRECTANGLEPROFILEDEF", "IFCROUNDEDRECTANGLEPROFILEDEF"):
            return t(G.rect(0, 0, v[3], v[4])), []
        if k == "IFCRECTANGLEHOLLOWPROFILEDEF":
            return t(G.rect(0, 0, v[3], v[4])), [t(G.rect(0, 0, v[3] - 2 * v[5], v[4] - 2 * v[5]))]
        if k == "IFCCIRCLEPROFILEDEF":
            return t(G.circle(0, 0, v[3], 16)), []
        if k == "IFCCIRCLEHOLLOWPROFILEDEF":
            return t(G.circle(0, 0, v[3], 16)), [t(G.circle(0, 0, v[3] - v[4], 16))]
        if k == "IFCELLIPSEPROFILEDEF":
            return t([(v[3] * math.cos(x), v[4] * math.sin(x)) for x in np.linspace(0, 2 * math.pi, 20, endpoint=False)]), []
        if k in ("IFCISHAPEPROFILEDEF", "IFCASYMMETRICISHAPEPROFILEDEF"):
            w, d, tw, tf = v[3:7]
            w2, tf2 = (v[8], v[9] or tf) if k.startswith("IFCASYM") else (w, tf)
            return t([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, -d / 2 + tf), (tw / 2, -d / 2 + tf), (tw / 2, d / 2 - tf2), (w2 / 2, d / 2 - tf2), (w2 / 2, d / 2), (-w2 / 2, d / 2), (-w2 / 2, d / 2 - tf2),
                      (-tw / 2, d / 2 - tf2), (-tw / 2, -d / 2 + tf), (-w / 2, -d / 2 + tf)]), []
        if k == "IFCLSHAPEPROFILEDEF":
            d, w, th = v[3], v[4] or v[3], v[5]
            return t([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, -d / 2 + th), (-w / 2 + th, -d / 2 + th), (-w / 2 + th, d / 2), (-w / 2, d / 2)]), []
        if k == "IFCUSHAPEPROFILEDEF":
            d, w, tw, tf = v[3:7]
            return t([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, -d / 2 + tf), (-w / 2 + tw, -d / 2 + tf), (-w / 2 + tw, d / 2 - tf), (w / 2, d / 2 - tf), (w / 2, d / 2), (-w / 2, d / 2)]), []
        if k == "IFCTSHAPEPROFILEDEF":
            d, w, tw, tf = v[3:7]
            return t([(-tw / 2, -d / 2), (tw / 2, -d / 2), (tw / 2, d / 2 - tf), (w / 2, d / 2 - tf), (w / 2, d / 2), (-w / 2, d / 2), (-w / 2, d / 2 - tf), (-tw / 2, d / 2 - tf)]), []
        raise NotImplementedError(k)

    # ---- items: an array of triangles, (n, 3, 3), in file units
    def item(self, i):
        if i in self.items:
            return self.items[i]
        k = self.f.cls(i)
        try:
            r = self._item(i, k)
        except (NotImplementedError, ValueError, IndexError, TypeError, ZeroDivisionError, KeyError, AttributeError) as e:
            why = str(e) if isinstance(e, NotImplementedError) else k
            self.unread[why] = self.unread.get(why, 0) + 1
            r = np.zeros((0, 3, 3))
        self.items[i] = r
        return r

    def _extrude(self, prof, m, d):
        o, holes = prof
        o = G.clean([(float(x), float(y)) for x, y in o], 1e-9)
        holes = [G.clean([(float(x), float(y)) for x, y in h], 1e-9) for h in holes]
        if len(o) < 3 or abs(G.area(o)) < 1e-12:
            return np.zeros((0, 3, 3))
        try:
            tr = np.array(G.triangles(o, holes))
        except ValueError:
            tr = np.array(G.triangles(o))
            holes = []
        if not len(tr):
            return np.zeros((0, 3, 3))
        bot = np.concatenate([tr[:, ::-1], np.zeros((len(tr), 3, 1))], axis=2)
        top = np.concatenate([tr, np.zeros((len(tr), 3, 1))], axis=2) + d
        sides = []
        for ring in [G.ccw(o)] + [list(reversed(G.ccw(h))) for h in holes]:
            r = np.concatenate([np.array(ring), np.zeros((len(ring), 1))], axis=1)
            q = np.roll(r, -1, axis=0)
            sides += [np.stack([r, q, q + d], axis=1), np.stack([r, q + d, r + d], axis=1)]
        t = np.concatenate([bot, top] + sides)
        if d[2] < 0:
            t = t[:, ::-1]
        return _move(t, m)

    def _item(self, i, k):
        f = self.f
        if k in ("IFCTRIANGULATEDFACESET", "IFCTRIANGULATEDIRREGULARNETWORK"):
            raw = f.raw(i)
            P = f.numbers(int(re.search(rb"#(\d+)", raw).group(1))).reshape(-1, 3)
            lists = re.findall(rb"\((?:\([^()]*\)[,\s]*)+\)", raw)
            pick = next(x for x in lists if b"." not in x)     # corner numbers are whole; a list with decimals holds normals
            idx = np.array(pick.translate(None, b"()\r\n ").split(b","), dtype=np.int64).reshape(-1, 3) - 1
            return P[idx]
        if k == "IFCPOLYGONALFACESET":
            a = f.args(i)
            P = f.numbers(a[0]).reshape(-1, 3)
            out = []
            for face in a[2]:
                q = f.args(face)
                out.append(_face([P[int(x) - 1] for x in q[0]], [[P[int(x) - 1] for x in h] for h in (q[1] if len(q) > 1 and q[1] else [])]))
            return np.concatenate(out) if out else np.zeros((0, 3, 3))
        if k == "IFCEXTRUDEDAREASOLID":
            a = f.args(i)
            return self._extrude(self.profile(a[0]), self.axis3(a[1]), self.dir(a[2], (0, 0, 1)) * float(a[3]))
        if k in ("IFCFACETEDBREP", "IFCFACETEDBREPWITHVOIDS", "IFCSHELLBASEDSURFACEMODEL", "IFCFACEBASEDSURFACEMODEL", "IFCCLOSEDSHELL", "IFCOPENSHELL", "IFCCONNECTEDFACESET", "IFCGEOMETRICSET"):
            a = f.args(i)
            parts = a[0] if isinstance(a[0], list) else [a[0]]
            if k in ("IFCCLOSEDSHELL", "IFCOPENSHELL", "IFCCONNECTEDFACESET"):
                out = []
                for face in parts:
                    outer, inner = None, []
                    for b in f.args(face)[0]:
                        q = f.args(b)
                        if f.cls(q[0]) != "IFCPOLYLOOP":
                            raise NotImplementedError("curved brep faces")
                        r = [self.pt(p) for p in f.args(q[0])[0]]
                        if q[1] == ".F.":
                            r = r[::-1]
                        if outer is None or f.cls(b) == "IFCFACEOUTERBOUND":
                            if outer is not None:
                                inner.append(outer)
                            outer = r
                        else:
                            inner.append(r)
                    out.append(_face(outer, inner))
                return np.concatenate(out) if out else np.zeros((0, 3, 3))
            r = [self.item(p) for p in parts]
            return np.concatenate(r) if r else np.zeros((0, 3, 3))
        if k == "IFCMAPPEDITEM":
            a = f.args(i)
            src = f.args(a[0])
            t = self.rep(src[1])
            m = self.operator(a[1]) @ np.linalg.inv(self.axis3(src[0]))
            t = _move(t, m)
            return t[:, ::-1] if np.linalg.det(m[:3, :3]) < 0 else t
        if k in ("IFCBOOLEANCLIPPINGRESULT", "IFCBOOLEANRESULT"):
            a = f.args(i)
            base = self.item(a[1])
            if a[0] == ".DIFFERENCE." and self.f.cls(a[2]) in ("IFCHALFSPACESOLID", "IFCPOLYGONALBOUNDEDHALFSPACE"):
                b = f.args(a[2])
                m = self.axis3(f.args(b[0])[0])
                n, p = m[:3, 2], m[:3, 3]
                if b[1] == ".F.":
                    n = -n
                if self.f.cls(a[2]) == "IFCHALFSPACESOLID" or _covers(self, b, base):
                    return _cut_plane(base, p, n)
            self.unread["a cut shape (drawn uncut)"] = self.unread.get("a cut shape (drawn uncut)", 0) + 1
            return base
        if k == "IFCSWEPTDISKSOLID":
            a = f.args(i)
            path = self.curve(a[0])
            sec = G.circle(0, 0, float(a[1]), 8)
            t = []
            for p, q in zip(path, path[1:]):
                if math.dist(p, q) > 1e-9:
                    t += G.bar(p, q, sec)[0]
            return np.array(t, float).reshape(-1, 3, 3)
        if k == "IFCREVOLVEDAREASOLID":
            a = f.args(i)
            o, holes = self.profile(a[0])
            ax = f.args(a[2])
            p, d = self.pt(ax[0]), self.dir(ax[1], (0, 0, 1))
            ang = float(a[3]) * self.angle
            n = max(3, int(abs(ang) / .2) + 1)
            r = np.array([[x, y, 0] for x, y in G.ccw(o)])
            ring = [_spin(r, p, d, ang * s / n) for s in range(n + 1)]
            t = []
            for A, B in zip(ring, ring[1:]):
                A2, B2 = np.roll(A, -1, axis=0), np.roll(B, -1, axis=0)
                t += [np.stack([A, A2, B2], axis=1), np.stack([A, B2, B], axis=1)]
            cap = np.array(G.triangles([tuple(x[:2]) for x in r]))
            if len(cap) and abs(ang) < 2 * math.pi - 1e-3:
                c = np.concatenate([cap, np.zeros((len(cap), 3, 1))], axis=2)
                t += [c[:, ::-1], _spin(c.reshape(-1, 3), p, d, ang).reshape(-1, 3, 3)]
            return _move(np.concatenate(t), self.axis3(a[1]))
        if k in ("IFCBOUNDINGBOX",):
            a = f.args(i)
            p = self.pt(a[0])
            m = np.eye(4)
            m[:3, 3] = p
            return self._extrude((G.rect(float(a[1]) / 2, float(a[2]) / 2, float(a[1]), float(a[2])), []), m, np.array([0, 0, float(a[3])]))
        raise NotImplementedError(k)

    def rep(self, i):
        out = [self.item(x) for x in self.f.args(i)[3]]
        out = [x for x in out if len(x)]
        return np.concatenate(out) if out else np.zeros((0, 3, 3))

    def body(self, prod):
        """An element's triangles in feet, in the model's own axes."""
        a = self.f.args(prod)
        if len(a) < 7 or a[6] is None:
            return np.zeros((0, 3, 3))
        reps = self.f.args(a[6])[2]
        best = None
        for r in reps:
            q = self.f.args(r)
            name, kind = (q[1] or "").lower(), (q[2] or "").lower()
            rank = 0 if name in ("body", "facetation", "") else 1 if name in ("tessellation", "mesh") else 3
            if kind in ("curve2d", "curve3d", "geometriccurveset", "annotation2d", "footprint", "axis") or name in ("axis", "footprint", "plan", "annotation", "clearance", "cog"):
                continue
            if kind == "boundingbox":
                rank = 5
            if best is None or rank < best[0]:
                best = (rank, r)
        if not best:
            return np.zeros((0, 3, 3))
        m = self.placement(a[5]) if a[5] is not None else np.eye(4)
        return _move(self.rep(best[1]), m) * (self.s * FT)


def _covers(sh, b, base):
    """True when a bounded cutting plane's outline takes in the whole shape across, so it cuts like an endless one."""
    if not len(base):
        return False
    m = np.linalg.inv(sh.axis3(b[2]))
    ring = sh.curve(b[3], 2)
    P = _move(base, m).reshape(-1, 3)
    r = np.array(ring)
    return bool((P[:, 0].min() >= r[:, 0].min() - 1e-6) and (P[:, 0].max() <= r[:, 0].max() + 1e-6) and (P[:, 1].min() >= r[:, 1].min() - 1e-6) and (P[:, 1].max() <= r[:, 1].max() + 1e-6))


def _spin(P, o, d, ang):
    v = P - o
    c, s = math.cos(ang), math.sin(ang)
    return o + v * c + np.cross(d, v) * s + np.outer(v @ d, d) * (1 - c)


def _arc3(a, b, c):
    """Points along the arc from a through b to c, in the plane or in space."""
    P = [np.array(p, float) for p in (a, b, c)]
    u, v = P[1] - P[0], P[2] - P[0]
    uu, vv, uv = u @ u, v @ v, u @ v
    D = 2 * (uu * vv - uv * uv)
    if uu < 1e-18 or vv < 1e-18 or D < 1e-12 * uu * vv:     # on a line
        return [a, b, c]
    mid = P[0] + (vv * (uu - uv) * u + uu * (vv - uv) * v) / D
    e = P[0] - mid
    r = float(np.linalg.norm(e))
    e /= r
    f = u - (u @ e) * e                                     # square to e, toward b
    f /= np.linalg.norm(f)
    ang = lambda p: math.atan2(float((p - mid) @ f), float((p - mid) @ e)) % (2 * math.pi)
    tm, t1 = ang(P[1]), ang(P[2])
    span = t1 if tm <= t1 else t1 - 2 * math.pi
    n = max(2, int(abs(span) / .22) + 1)
    return [tuple(mid + r * (math.cos(span * i / n) * e + math.sin(span * i / n) * f)) for i in range(n + 1)]


def _move(t, m):
    return t @ m[:3, :3].T + m[:3, 3] if len(t) else t


def _face(outer, holes=()):
    """A flat face in space as triangles."""
    P = np.array(outer, float)
    if len(P) < 3:
        return np.zeros((0, 3, 3))
    if len(P) == 3 and not holes:
        return P[None]
    q = np.roll(P, -1, axis=0)
    n = np.cross(P, q).sum(axis=0)
    L = np.linalg.norm(n)
    if L < 1e-14:
        return np.zeros((0, 3, 3))
    n /= L
    if len(P) == 4 and not holes:
        c = np.cross(P[1] - P[0], P[2] - P[0]) @ n
        d = np.cross(P[2] - P[0], P[3] - P[0]) @ n
        if c > 0 and d > 0:
            return np.array([[P[0], P[1], P[2]], [P[0], P[2], P[3]]])
    x = np.cross([0, 0, 1.0] if abs(n[2]) < .9 else [1.0, 0, 0], n)
    x /= np.linalg.norm(x)
    y = np.cross(n, x)
    o = P[0]
    flat = lambda R: G.clean([(float((p - o) @ x), float((p - o) @ y)) for p in np.array(R, float)], 1e-9)
    try:
        t = G.triangles(flat(P), [flat(h) for h in holes if len(h) > 2])
    except ValueError:
        t = G.triangles(flat(P))
    if not t:
        return np.zeros((0, 3, 3))
    t = np.array(t)
    return o + t[..., :1] * x + t[..., 1:] * y


def _cut_plane(t, p, n):
    """What stays of a mesh after everything on the -n side of a plane is taken away (n points into the kept part)."""
    out = []
    for tri in t:
        d = (tri - p) @ n
        if (d >= -1e-9).all():
            out.append(tri)
        elif (d > 1e-9).any():
            r = _split(tri, d)[0]
            out += [np.array([r[0], r[j], r[j + 1]]) for j in range(1, len(r) - 1)]
    return np.array(out) if out else np.zeros((0, 3, 3))


def _split(poly, d):
    """A flat polygon parted by signed distances: (the part where d >= 0, the part where d <= 0)."""
    hi, lo = [], []
    for i in range(len(poly)):
        p, q, a, b = poly[i - 1], poly[i], d[i - 1], d[i]
        if a * b < 0:
            x = p + (q - p) * (a / (a - b))
            hi.append(x)
            lo.append(x)
        if b >= 0:
            hi.append(q)
        if b <= 0:
            lo.append(q)
    return hi, lo


SKIN = .05          # ft


def cut_box(t, box):
    """A mesh with a box-shaped opening taken out of it, and the opening's own sides added back where the mesh is a plain
    convex solid. box: (origin, 3 unit axes, half sizes)."""
    o, ax, hs = box
    # files often draw an opening a hair thinner than its wall: carry it through instead of leaving a skin over the hole
    q = t.reshape(-1, 3) @ ax.T
    lo, hi, c = q.min(axis=0), q.max(axis=0), ax @ o
    b0, b1 = c - hs, c + hs
    b0, b1 = np.where((b0 > lo - 1e-6) & (b0 < lo + SKIN), lo - SKIN, b0), np.where((b1 < hi + 1e-6) & (b1 > hi - SKIN), hi + SKIN, b1)
    o, hs = ((b0 + b1) / 2) @ ax, (b1 - b0) / 2
    planes = [(o + ax[i] * hs[i] * s, ax[i] * s) for i in range(3) for s in (1, -1)]   # normals point out of the box
    D = np.stack([(t - p) @ n for p, n in planes])     # (6, tris, 3)
    apart = (D >= -1e-6).all(axis=2).any(axis=0)
    out = [t[apart]]
    for tri in t[~apart]:
        rest = [x for x in tri]
        for p, n in planes:
            if len(rest) < 3:
                break
            d = (np.array(rest) - p) @ n
            hi, rest = _split(rest, d)
            if len(hi) >= 3 and (d > 1e-9).any():
                out.append(np.array([[hi[0], hi[j], hi[j + 1]] for j in range(1, len(hi) - 1)]))
    nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    L = np.linalg.norm(nrm, axis=1)
    good = L > 1e-9
    N, P0 = nrm[good] / L[good][:, None], t[good][:, 0]
    V = t.reshape(-1, 3)
    if len(N) <= 60 and ((V[None] - P0[:, None]) * N[:, None]).sum(axis=2).max() < 1e-3:
        for i in range(3):
            j, k = (i + 1) % 3, (i + 2) % 3
            for s in (1, -1):
                c = o + ax[i] * hs[i] * s
                r = [c + ax[j] * hs[j] * u + ax[k] * hs[k] * v for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                if ((np.array(r).mean(axis=0) - P0) * N).sum(axis=1).max() > -1e-4:
                    continue
                for p, n in zip(P0, N):
                    if len(r) < 3:
                        break
                    r = _split(r, -((np.array(r) - p) @ n))[0]
                if len(r) >= 3:
                    r = np.array(r)
                    if np.cross(r[1] - r[0], r[2] - r[0]) @ (ax[i] * s) > 0:
                        r = r[::-1]
                    out.append(np.array([[r[0], r[j2], r[j2 + 1]] for j2 in range(1, len(r) - 1)]))
    out = [x for x in out if len(x)]
    return np.concatenate(out) if out else np.zeros((0, 3, 3))


def _as_box(t):
    """(origin, axes, half sizes) when a mesh is a box, by its first corner's three directions; otherwise its tight box
    along those directions."""
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    L = np.linalg.norm(n, axis=1)
    n = n[L > 1e-9] / L[L > 1e-9][:, None]
    if not len(n):
        return None
    a = n[0]
    b = next((x for x in n if abs(x @ a) < .02), None)
    if b is None:
        return None
    b = b - a * (a @ b)
    b /= np.linalg.norm(b)
    ax = np.array([a, b, np.cross(a, b)])
    q = t.reshape(-1, 3) @ ax.T
    lo, hi = q.min(axis=0), q.max(axis=0)
    return ((lo + hi) / 2) @ ax, ax, (hi - lo) / 2


def volume(t):
    """Volume a mesh encloses (meaningful for closed ones)."""
    if not len(t):
        return 0.0
    q = t - t[0, 0]
    return abs(float(np.einsum("ij,ij->", q[:, 0], np.cross(q[:, 1], q[:, 2])))) / 6


def edges_of(t, limit=20000):
    """The lines worth drawing on a mesh: where two faces meet at an angle, and open borders."""
    if not len(t) or len(t) > limit:
        return np.zeros((0, 2, 3), np.float32)
    V, inv = np.unique(np.round(t.reshape(-1, 3), 3), axis=0, return_inverse=True)
    F = inv.reshape(-1, 3)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    L = np.linalg.norm(n, axis=1)
    n = n / np.where(L > 1e-12, L, 1)[:, None]
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    own = np.tile(np.arange(len(F)), 3)
    keep = (e[:, 0] != e[:, 1]) & (L[own] > 1e-12)
    e, own = e[keep], own[keep]
    e.sort(axis=1)
    key = e[:, 0].astype(np.int64) * len(V) + e[:, 1]
    o = np.argsort(key, kind="stable")
    key, e, own = key[o], e[o], own[o]
    first = np.r_[True, key[1:] != key[:-1]] if len(key) else np.zeros(0, bool)
    st = np.nonzero(first)[0]
    cnt = np.diff(np.r_[st, len(key)])
    nx = np.minimum(st + 1, len(key) - 1)
    sharp = (cnt == 1) | (np.abs(np.einsum("ij,ij->i", n[own[st]], n[own[nx]])) < .9)
    return V[e[st[sharp]]].astype(np.float32)


# ---------------------------------------------------------------- the whole file
_QTY = {"length": "length", "netsidearea": "area", "grosssidearea": "area_gross", "netarea": "area", "grossarea": "area_gross", "netfloorarea": "area", "grossfloorarea": "area_gross", "netvolume": "volume", "grossvolume": "volume_gross",
        "width": "width", "height": "height", "depth": "depth", "area": "area", "perimeter": "perimeter", "grossperimeter": "perimeter", "outersurfacearea": "surface", "netweight": "weight_kg", "grossweight": "weight_kg", "netfootprintarea": "plan", "grossfootprintarea": "plan",
        "numberofriser": "risers", "numberofrisers": "risers", "projectedarea": "plan", "grosssurfacearea": "surface", "netsurfacearea": "surface"}


def read(data, progress=lambda s: None):
    """Everything in an IFC file: {"meta", "levels", "els": [...], "pos": float32 triangles, "lines": float32 edges}. Each
    element has its triangle and line ranges in the two arrays. Lengths are in feet."""
    if len(data) > MAX_BYTES:
        raise ValueError("This model is larger than BidLine can open (700 MB as IFC).")
    progress("Reading the file")
    f = Ifc(data)
    if not f.at:
        raise ValueError("No model data was found in this file.")
    scale, angle, fa, fv = 1.0, 1.0, 1.0, 1.0
    pre = {".MILLI.": 1e-3, ".CENTI.": 1e-2, ".DECI.": .1, ".KILO.": 1e3, None: 1.0}
    unit = {}
    for ua in f.by.get("IFCUNITASSIGNMENT", [])[:1]:
        for u in f.args(ua)[0]:
            a, k = f.args(u), f.cls(u)
            if k == "IFCSIUNIT":
                p = 1 if a[1] == ".AREAUNIT." else 1
                unit[a[1]] = pre.get(a[2], 1.0) ** ({".AREAUNIT.": 2, ".VOLUMEUNIT.": 3}.get(a[1], 1)) * p
            elif k in ("IFCCONVERSIONBASEDUNIT", "IFCCONVERSIONBASEDUNITWITHOFFSET"):
                q = f.args(a[3])
                b = f.args(q[1]) if isinstance(q[1], Ref) else []
                sub = pre.get(b[2], 1.0) ** ({".AREAUNIT.": 2, ".VOLUMEUNIT.": 3}.get(a[1], 1)) if b and f.cls(q[1]) == "IFCSIUNIT" else 1.0
                unit[a[1]] = float(_val(q[0])) * sub
    scale = unit.get(".LENGTHUNIT.", 1.0)
    angle = unit.get(".PLANEANGLEUNIT.", 1.0)
    fa, fv = unit.get(".AREAUNIT.", 1.0) * FT ** 2, unit.get(".VOLUMEUNIT.", 1.0) * FT ** 3
    fl = scale * FT
    sh = Shapes(f, scale, angle)

    levels = []
    for i in f.by.get("IFCBUILDINGSTOREY", []):
        a = f.args(i)
        z = float(a[9]) if len(a) > 9 and isinstance(a[9], (int, float)) else float(sh.placement(a[5])[2, 3]) if a[5] is not None else 0.0
        levels.append({"id": i, "name": a[2] or "Level", "elev": round(z * fl, 4)})
    levels.sort(key=lambda l: l["elev"])
    where, parent, kids = {}, {}, {}
    for i in f.by.get("IFCRELCONTAINEDINSPATIALSTRUCTURE", []):
        a = f.args(i)
        for x in a[4]:
            where[x] = a[5]
    for i in f.by.get("IFCRELAGGREGATES", []):
        a = f.args(i)
        for x in a[5]:
            parent[x] = a[4]
            kids.setdefault(a[4], []).append(x)
    lv_ids = {l["id"] for l in levels}

    def level_of(i):
        n = 0
        while i is not None and n < 12:
            if i in lv_ids:
                return i
            i = where.get(i, parent.get(i))
            n += 1
        return None
    typ, voids, mats, color = {}, {}, {}, {}
    for i in f.by.get("IFCRELDEFINESBYTYPE", []):
        a = f.args(i)
        for x in a[4]:
            typ[x] = a[5]
    for i in f.by.get("IFCRELVOIDSELEMENT", []):
        a = f.args(i)
        voids.setdefault(a[4], []).append(a[5])
    fills = {}
    for i in f.by.get("IFCRELFILLSELEMENT", []):
        a = f.args(i)
        fills[a[5]] = a[4]
    for i in f.by.get("IFCRELASSOCIATESMATERIAL", []):
        a = f.args(i)
        for x in a[4]:
            mats[x] = a[5]
    qty = {}
    has_q = set(f.by.get("IFCELEMENTQUANTITY", []))
    for i in f.by.get("IFCRELDEFINESBYPROPERTIES", []):
        a = f.args(i)
        if a[5] in has_q:
            for x in a[4]:
                qty.setdefault(x, []).append(a[5])

    def rgb(style, depth=0):
        """The first surface color under a style."""
        if style is None or depth > 6:
            return None
        k, a = f.cls(style), f.args(style)
        if k == "IFCCOLOURRGB":
            return "#%02X%02X%02X" % tuple(max(0, min(255, round(float(x) * 255))) for x in a[1:4])
        if k in ("IFCSURFACESTYLERENDERING", "IFCSURFACESTYLESHADING"):
            c = rgb(a[0], depth + 1)
            tr = a[1] if len(a) > 1 and isinstance(a[1], (int, float)) else 0
            return (c, 1 - float(tr)) if c else None
        for x in a:
            for y in (x if isinstance(x, list) else [x]):
                if isinstance(y, Ref) and f.cls(y) in ("IFCSURFACESTYLE", "IFCPRESENTATIONSTYLEASSIGNMENT", "IFCSURFACESTYLERENDERING", "IFCSURFACESTYLESHADING"):
                    c = rgb(y, depth + 1)
                    if c:
                        return c
        return None
    item_style = {}
    for i in f.by.get("IFCSTYLEDITEM", []):
        a = f.args(i)
        c = None
        for s in a[1] if isinstance(a[1], list) else [a[1]]:
            c = c or rgb(s)
        if a[0] is not None and c:
            item_style[a[0]] = c
        elif c:
            item_style[("s", i)] = c
    for i in f.by.get("IFCMATERIALDEFINITIONREPRESENTATION", []):
        a = f.args(i)
        for r in a[2]:
            for s in f.args(r)[3]:
                if ("s", s) in item_style:
                    color[a[3]] = item_style[("s", s)]
    memo_mat = {}

    def material(m, depth=0):
        """(layers [{name, t in}], first color) of a material definition."""
        if m in memo_mat:
            return memo_mat[m]
        if m is None or depth > 5:
            return [], None
        k, a = f.cls(m), f.args(m)
        lay, col = [], color.get(m)
        if k == "IFCMATERIAL":
            lay = [{"name": a[0] or "Material", "t": None}]
        elif k == "IFCMATERIALLAYERSETUSAGE":
            lay, col = material(a[0], depth + 1)
        elif k == "IFCMATERIALLAYERSET":
            for x in a[0]:
                q = f.args(x)
                nm, c = material(q[0], depth + 1) if q[0] is not None else ([{"name": "Air", "t": None}], None)
                lay.append({"name": nm[0]["name"] if nm else "Layer", "t": round(float(q[1]) * fl * 12, 3)})
                col = col or c
        else:
            for x in a:
                for y in (x if isinstance(x, list) else [x]):
                    if isinstance(y, Ref) and f.cls(y).startswith("IFCMATERIAL") and y != m:
                        n2, c = material(y, depth + 1)
                        lay += n2
                        col = col or c
        memo_mat[m] = (lay[:12], col)
        return memo_mat[m]

    def style_of(i):
        """A color set on the element's own shape items."""
        a = f.args(i)
        if len(a) > 6 and a[6] is not None:
            for r in f.args(a[6])[2]:
                for x in f.args(r)[3]:
                    if x in item_style:
                        return item_style[x]
                    if f.cls(x) == "IFCMAPPEDITEM":
                        for y in f.args(f.args(f.args(x)[0])[1])[3]:
                            if y in item_style:
                                return item_style[y]
        return None
    products = [i for k, ids in f.by.items() if k not in SKIP and (k in CLASSES) for i in ids]
    # any other physical class a file may use: it has a placement and a shape, so it can be drawn
    for k, ids in f.by.items():
        if k in CLASSES or k in SKIP or k.startswith("IFCREL") or k.endswith("TYPE") or not ids:
            continue
        a = f.args(ids[0])
        if len(a) >= 7 and isinstance(a[5], Ref) and f.cls(a[5]) == "IFCLOCALPLACEMENT" and isinstance(a[6], Ref) and f.cls(a[6]) == "IFCPRODUCTDEFINITIONSHAPE":
            products += ids
    els, pos, lin = [], [], []
    nt = nl = 0
    empty = 0
    products.sort()
    for n, i in enumerate(products):
        if n % 200 == 0:
            progress(f"Drawing {n:,} of {len(products):,} objects")
        k = f.cls(i)
        a = f.args(i)
        t = sh.body(i)
        holes = 0.0
        for v in voids.get(i, []):
            b = sh.body(v)
            if len(b) and len(t):
                box = _as_box(b)
                if box:
                    before = volume(t)
                    t = cut_box(t, box)
                    holes += max(0.0, before - volume(t))
        if not len(t):
            if not kids.get(i):
                empty += 1
            if k in ("IFCSITE",) or not kids.get(i):
                if k != "IFCSPACE":
                    continue
        if nt + len(t) > MAX_TRIS:
            raise ValueError("This model has more detail than BidLine can draw (over 6 million triangles).")
        ti = typ.get(i)
        tn = (f.args(ti)[2] if ti is not None else None) or None
        lay, mc = material(mats.get(i, mats.get(ti)))
        if not lay and ti is not None:
            lay, mc = material(mats.get(ti))
        sty = style_of(i) or mc
        c, al = (sty if isinstance(sty, tuple) else (sty, 1.0)) if sty else (None, 1.0)
        label, dc = CLASSES.get(k, (k[3:].capitalize(), "#B7BCC0"))
        if k in ("IFCPLATE", "IFCWINDOW") and al > .9 and not c:
            al = .45
        if k == "IFCSPACE":
            al = .18
        q = {}
        for s in qty.get(i, []):
            for x in f.args(s)[5]:
                b = f.args(x)
                key = _QTY.get(re.sub(r"[^a-z]", "", str(b[0]).lower()))
                num = next((float(_val(y)) for y in b[2:] if isinstance(_val(y), (int, float))), None)
                if key and num is not None:
                    g = {"IFCQUANTITYLENGTH": fl, "IFCQUANTITYAREA": fa, "IFCQUANTITYVOLUME": fv}.get(f.cls(x), 1.0)
                    q.setdefault(key, round(num * g, 4))
        src = "file" if q else "shape"
        off, ve = False, 0.0
        if len(t):
            P = t.reshape(-1, 3)
            lo, hi = P.min(axis=0), P.max(axis=0)
            size = np.sort(hi - lo)[::-1]
            ve = volume(t)
            # the solid drawn and the volume the file states should agree; where they do not, the object is marked for a look
            off = q.get("volume", 0) > .5 and k in ("IFCWALL", "IFCSLAB", "IFCBEAM", "IFCCOLUMN", "IFCROOF", "IFCFOOTING") and abs(ve / q["volume"] - 1) > .1
            if "volume" not in q:
                q["volume"] = round(ve, 4)
            if "length" not in q and k in ("IFCBEAM", "IFCMEMBER", "IFCCOLUMN", "IFCPIPESEGMENT", "IFCDUCTSEGMENT", "IFCFLOWSEGMENT", "IFCWALL", "IFCWALLSTANDARDCASE", "IFCCABLECARRIERSEGMENT", "IFCRAILING", "IFCFOOTING", "IFCPILE"):
                C = P - P.mean(axis=0)
                U = np.linalg.eigh(C.T @ C)[1][:, -1] if k not in ("IFCWALL", "IFCWALLSTANDARDCASE") else None
                if U is None:
                    U = np.zeros(3)
                    w = np.linalg.eigh(C[:, :2].T @ C[:, :2])[1][:, -1]
                    U[:2] = w
                s = P @ U
                q["length"] = round(float(s.max() - s.min()), 4)
                if k == "IFCRAILING":           # along its top rail, around corners and up slopes
                    r = bimsteps.fit_rail(t)
                    if not isinstance(r, str):
                        q["length"] = round(sum(x["length"] for x in r["paths"]), 4)
            if "area" not in q:
                if k in ("IFCWALL", "IFCWALLSTANDARDCASE", "IFCSLAB", "IFCROOF", "IFCCOVERING", "IFCPLATE", "IFCCURTAINWALL"):
                    # half of the surface that faces the thin way: one side of a flat object
                    nr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
                    if k in ("IFCWALL", "IFCWALLSTANDARDCASE", "IFCPLATE", "IFCCURTAINWALL"):
                        U = np.linalg.eigh(nr.T @ nr)[1][:, -1]
                        q["area"] = round(float(np.abs(nr @ U).sum() / 2), 4)
                        # layers drawn as separate solids show the same face once each: take what the thickness gives
                        th = q.get("width") or sum(x["t"] or 0 for x in lay) / 12
                        if k in ("IFCWALL", "IFCWALLSTANDARDCASE") and th > .02 and ve > 0 and (q["area"] > 1.5 * ve / th or q["area"] > 1.02 * q.get("length", 1e9) * float(hi[2] - lo[2]) and q["area"] > 1.05 * ve / th):
                            q["area"] = round(ve / th, 4)
                    else:
                        up = nr[nr[:, 2] > 1e-9]
                        q["area"] = round(float(np.linalg.norm(up, axis=1).sum()), 4)
                elif k in ("IFCWINDOW", "IFCDOOR"):
                    q["area"] = round(float(size[0] * size[1]), 4)
            if "height" not in q:
                q["height"] = round(float(hi[2] - lo[2]), 4)
            if k in ("IFCDUCTSEGMENT", "IFCDUCTFITTING", "IFCFLOWSEGMENT", "IFCFLOWFITTING"):
                q["skin"] = round(float(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2), 4)
        # an opening's own size comes with doors and windows
        if k in ("IFCDOOR", "IFCWINDOW") and len(a) > 9 and isinstance(a[8], (int, float)) and isinstance(a[9], (int, float)):
            q["height"], q["width"] = round(a[8] * fl, 4), round(a[9] * fl, 4)
            q["area"] = round(q["height"] * q["width"], 4)
        if k == "IFCSPACE" and len(t) and "area" not in q:
            nr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
            q["area"] = round(float(-nr[nr[:, 2] < 0][:, 2].sum()), 4)
        ln = edges_of(t)
        nm = (a[7] if k == "IFCSPACE" and len(a) > 7 and a[7] else a[2]) or label
        els.append({"i": i, "cls": k, "kind": label, "name": str(nm), "type": tn or (str(a[4]) if a[4] and len(a) > 7 and a[2] == f"{a[4]} {a[7]}" else _short(str(a[2] or a[4] or label))), "level": level_of(i), "c": c or dc, "a": round(al, 2), "q": q, "src": src, "lay": lay if len(lay) > 1 or lay and lay[0]["t"] else [],
                    "mat": lay[0]["name"] if lay else "", "t0": nt, "tn": len(t), "l0": nl, "ln": len(ln), "holes": round(holes, 3), **({"check": round(ve, 2)} if off else {}), "guid": a[0], **({"no": str(a[2] or "")} if k == "IFCSPACE" else {}),
                    **({"box": [[round(float(x), 2) for x in lo], [round(float(x), 2) for x in hi]]} if len(t) else {})})
        if len(t):
            pos.append(t.astype(np.float32).reshape(-1))
            lin.append(ln.reshape(-1))
        nt += len(t)
        nl += len(ln)
    at = {e["i"]: n for n, e in enumerate(els)}      # parts know the object they belong to: panels and mullions their glass wall
    for e in els:
        up = parent.get(e["i"])
        if up in at:
            e["of"] = at[up]
    _network(f, sh, els, fl)
    whole = {}
    for n, e in enumerate(els):                      # risers, counted from the steps of a stair and its flights
        if e["kind"] == "Stair" or e["kind"] in ("Stair flight", "Floor or slab") and "of" in e and els[e["of"]]["kind"] == "Stair":
            whole.setdefault(n if e["kind"] == "Stair" else e["of"], []).append(n)
    T = np.concatenate(pos).reshape(-1, 3, 3) if pos else np.zeros((0, 3, 3))
    for n, ks in whole.items():
        q = els[n]["q"]
        ks = [k for k in ks if els[k]["tn"]]
        if ks and "risers" not in q:
            r = bimsteps.fit_stairs(np.concatenate([T[els[k]["t0"]:els[k]["t0"] + els[k]["tn"]] for k in ks]).astype(np.float64))
            if not isinstance(r, str):
                q["risers"] = sum(x["n"] for x in r)
    if not els:
        raise ValueError("This file holds no building objects that BidLine can draw.")
    P = np.concatenate(pos) if pos else np.zeros(0, np.float32)
    Q = np.concatenate(lin) if lin else np.zeros(0, np.float32)
    # a model placed far from its origin (survey coordinates) is brought back near it
    shift = np.zeros(3)
    drawn = np.array([e["box"] for e in els if "box" in e and e["cls"] != "IFCSITE"])
    if len(drawn):
        mid = np.median(drawn.mean(axis=1), axis=0)
        if np.abs(mid[:2]).max() > 3000:
            shift[:2] = np.round(mid[:2])
            P = (P.reshape(-1, 3).astype(np.float64) - shift).astype(np.float32).reshape(-1)
            Q = (Q.reshape(-1, 3).astype(np.float64) - shift).astype(np.float32).reshape(-1)
            for e in els:
                if "box" in e:
                    e["box"] = [[round(c - s, 2) for c, s in zip(p, shift)] for p in e["box"]]
                if "ends" in e:
                    e["ends"] = [[round(c - s, 4) for c, s in zip(p, shift)] + [p[3]] for p in e["ends"]]
    pj = f.by.get("IFCPROJECT", [])
    return {"meta": {"schema": f.schema, "made_by": f.made_by, "project": (f.args(pj[0])[2] or "") if pj else "", "objects": len(els), "triangles": nt, "unread": sh.unread, "empty": empty, "shift": [float(x) for x in shift]},
            "levels": levels or [{"id": 0, "name": "Whole model", "elev": round(float(min((e["box"][0][2] for e in els if "box" in e), default=0)), 2)}], "els": els, "pos": P, "lines": Q}


def _network(f, sh, els, fl):
    """Where ducts, pipes and what they serve connect: each gets "ends" [[x, y, z, the object it connects to there or None]] and
    "sys" {name, kind}, the system the file puts it in. Files without connection points leave these out."""
    at = {e["i"]: n for n, e in enumerate(els)}
    owner = {}
    for i in f.by.get("IFCRELNESTS", []):
        a = f.args(i)
        if a[4] in at:
            for x in a[5]:
                if f.cls(x) == "IFCDISTRIBUTIONPORT":
                    owner[x] = at[a[4]]
    for i in f.by.get("IFCRELCONNECTSPORTTOELEMENT", []):
        a = f.args(i)
        if a[5] in at:
            owner[a[4]] = at[a[5]]
    mate = {}
    for i in f.by.get("IFCRELCONNECTSPORTS", []):
        a = f.args(i)
        mate[a[4]], mate[a[5]] = a[5], a[4]
    for x, n in owner.items():
        a = f.args(x)
        if a[5] is None:
            continue
        p = sh.placement(a[5])[:3, 3] * fl
        q = owner.get(mate.get(x))
        els[n].setdefault("ends", []).append([round(float(c), 4) for c in p] + [q if q != n else None])
    for e in els:                    # one connection can be listed under two points
        if "ends" in e:
            keep = {}
            for x in e["ends"]:
                k = tuple(round(c, 2) for c in x[:3])
                if keep.get(k, [0, 0, 0, None])[3] is None:
                    keep[k] = x
            e["ends"] = list(keep.values())
    for i in f.by.get("IFCRELASSIGNSTOGROUP", []):
        a = f.args(i)
        if a[6] is None or f.cls(a[6]) not in ("IFCDISTRIBUTIONSYSTEM", "IFCSYSTEM", "IFCDISTRIBUTIONCIRCUIT"):
            continue
        s = f.args(a[6])
        kind = str(s[6]).strip(".").lower() if len(s) > 6 and s[6] else ""
        if kind == "electrical":
            continue
        for x in a[4]:
            if x in at:
                els[at[x]].setdefault("sys", {"name": str(s[2] or s[4] or "")[:80], "type": str(s[4] or "")[:80], "kind": kind})


def _short(name):
    """'Basic Wall:Wall - Timber Clad:198749' -> 'Basic Wall: Wall - Timber Clad' (the last part is the object's own number)."""
    p = [x.strip() for x in name.split(":")]
    if len(p) > 1 and p[-1].isdigit():
        p = p[:-1]
    return ": ".join(p)


# ---------------------------------------------------------------- writing
_OUT = {"wall": "IFCWALL", "floor": "IFCSLAB", "ceiling": "IFCCOVERING", "roof": "IFCROOF", "door": "IFCDOOR", "window": "IFCWINDOW", "column": "IFCCOLUMN", "beam": "IFCBEAM", "footing": "IFCFOOTING", "stair": "IFCSTAIR", "railing": "IFCRAILING", "duct": "IFCDUCTSEGMENT", "pipe": "IFCPIPESEGMENT", "item": "IFCBUILDINGELEMENTPROXY", "shape": "IFCBUILDINGELEMENTPROXY", "room": "IFCSPACE"}
_B64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


def _guid(seed):
    n = uuid.uuid5(uuid.NAMESPACE_URL, "bidline:" + seed).int
    s = ""
    for _ in range(22):
        s = _B64[n & 63] + s
        n >>= 6
    return s


def _q(s):
    out = ""
    for ch in str(s):
        out += "''" if ch == "'" else "\\\\" if ch == "\\" else ch if 32 <= ord(ch) < 127 else "\\X2\\" + ch.encode("utf-16-be").hex().upper() + "\\X0\\"
    return f"'{out}'"


def write(model, sol, types, marks, now):
    """BidLine's model as an IFC4 file (text): every object as triangles in feet with its type, level, layers and quantities."""
    import base64
    L = []
    n = [0]

    def add(s):
        n[0] += 1
        L.append(f"#{n[0]}={s};")
        return f"#{n[0]}"
    g = lambda x: _q(_guid(model["name"] + "/" + x))
    fl = lambda x: f"{x:.5f}".rstrip("0") if x == x else "0."
    m_ = add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
    a_ = add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    v_ = add("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    d1, d2, d3 = (add(f"IFCDIMENSIONALEXPONENTS({k},0,0,0,0,0,0)") for k in (1, 2, 3))
    ft = add(f"IFCCONVERSIONBASEDUNIT({d1},.LENGTHUNIT.,'FOOT',{add(f'IFCMEASUREWITHUNIT(IFCLENGTHMEASURE(0.3048),{m_})')})")
    sf = add(f"IFCCONVERSIONBASEDUNIT({d2},.AREAUNIT.,'SQUARE FOOT',{add(f'IFCMEASUREWITHUNIT(IFCAREAMEASURE(0.09290304),{a_})')})")
    cf = add(f"IFCCONVERSIONBASEDUNIT({d3},.VOLUMEUNIT.,'CUBIC FOOT',{add(f'IFCMEASUREWITHUNIT(IFCVOLUMEMEASURE(0.028316846592),{v_})')})")
    un = add(f"IFCUNITASSIGNMENT(({ft},{sf},{cf},{add('IFCSIUNIT(*,.PLANEANGLEUNIT.,$,.RADIAN.)')}))")
    o = add("IFCCARTESIANPOINT((0.,0.,0.))")
    ax = add(f"IFCAXIS2PLACEMENT3D({o},$,$)")
    ctx = add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,{ax},$)")
    body = add(f"IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,{ctx},$,.MODEL_VIEW.,$)")
    proj = add(f"IFCPROJECT({g('project')},$,{_q(model['name'])},$,$,$,$,({ctx}),{un})")

    def pl(rel, z):
        at = add(f"IFCCARTESIANPOINT((0.,0.,{fl(z)}))")
        at = add(f"IFCAXIS2PLACEMENT3D({at},$,$)")
        return add(f"IFCLOCALPLACEMENT({rel},{at})")
    p0 = pl("$", 0)
    bld = add(f"IFCBUILDING({g('building')},$,{_q(model['name'])},$,$,{p0},$,$,.ELEMENT.,$,$,$)")
    add(f"IFCRELAGGREGATES({g('agg-project')},$,$,$,{proj},({bld}))")
    lev = {}
    for l in model["levels"]:
        p = pl(p0, l["elev"])
        lev[l["id"]] = (add(f"IFCBUILDINGSTOREY({g('level/' + l['id'])},$,{_q(l['name'])},$,$,{p},$,$,.ELEMENT.,{fl(l['elev'])})"), p, l["elev"], [], [])
    add(f"IFCRELAGGREGATES({g('agg-building')},$,$,$,{bld},({','.join(x[0] for x in lev.values())}))")
    styles = {}

    def style(c, al):
        if (c, al) not in styles:
            r, gg, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
            s = add(f"IFCCOLOURRGB($,{fl(r)},{fl(gg)},{fl(b)})")
            s = add(f"IFCSURFACESTYLESHADING({s},{fl(1 - al)})")
            styles[(c, al)] = add(f"IFCSURFACESTYLE($,.BOTH.,({s}))")
        return styles[(c, al)]
    by_type, by_mat = {}, {}
    for i, r in sol["els"].items():
        if r.get("ph") == "demo":               # the file holds the building as it will stand
            continue
        t = types.get(r.get("type") or "")
        cls = _OUT[r["kind"]]
        if r["kind"] == "item" and t:
            cls = {"Plumbing": "IFCSANITARYTERMINAL", "Electrical": "IFCFLOWTERMINAL", "HVAC": "IFCFLOWTERMINAL", "Fire protection": "IFCFLOWTERMINAL", "Conveying": "IFCTRANSPORTELEMENT", "Casework": "IFCFURNITURE"}.get(t.get("sys"), cls)
        lid = r.get("level")
        if lid not in lev:
            continue
        storey, place, z0, members, rooms = lev[lid]
        items = []
        tris = []
        if r["kind"] == "room":
            if r.get("plan"):
                h = r["q"].get("height", 8)
                tris = [("#BFD9C8", .2, G.prism(r["plan"]["poly"], z0, z0 + h)[0])]
        else:
            tris = [(p["c"], p["a"], np.frombuffer(base64.b64decode(p["m"]), "<f4").tolist()) for p in r.get("parts", [])]
        for c, al, m in tris:
            P = np.array(m, float).reshape(-1, 3) - [0, 0, z0]
            V, ix = np.unique(np.round(P, 5), axis=0, return_inverse=True)
            ix = ix.reshape(-1, 3) + 1
            ix = ix[(ix[:, 0] != ix[:, 1]) & (ix[:, 1] != ix[:, 2]) & (ix[:, 0] != ix[:, 2])]
            if not len(ix):
                continue
            pts = add("IFCCARTESIANPOINTLIST3D((" + ",".join("(" + ",".join(fl(x) for x in p) + ")" for p in V) + "))")
            fs = add(f"IFCTRIANGULATEDFACESET({pts},$,$,(" + ",".join(f"({x},{y},{z})" for x, y, z in ix) + "),$)")
            add(f"IFCSTYLEDITEM({fs},({style(c, al)}),$)")
            items.append(fs)
        if not items:
            continue
        shape = ",".join(items)
        shape = add(f"IFCSHAPEREPRESENTATION({body},'Body','Tessellation',({shape}))")
        shape = add(f"IFCPRODUCTDEFINITIONSHAPE($,$,({shape}))")
        name = f"{t['name'] if t else 'Room'} {marks.get(i, '')}".strip()
        pp = add(f"IFCLOCALPLACEMENT({place},{ax})")
        q = r["q"]
        tail = {"IFCDOOR": f",{fl(q.get('height', 0))},{fl(q.get('width', 0))},.NOTDEFINED.,.NOTDEFINED.,$", "IFCWINDOW": f",{fl(q.get('height', 0))},{fl(q.get('width', 0))},.NOTDEFINED.,.NOTDEFINED.,$", "IFCFLOWTERMINAL": "", "IFCCOVERING": ",.CEILING."}.get(cls, ",.NOTDEFINED.")
        if cls == "IFCSPACE":
            nm = next((e.get("name") for e in model["els"] if e["id"] == i), None) or "Room"
            ent = add(f"IFCSPACE({g(i)},$,{_q(marks.get(i, ''))},$,$,{pp},{shape},{_q(nm)},.ELEMENT.,.INTERNAL.,$)")
            rooms.append(ent)
        else:
            ent = add(f"{cls}({g(i)},$,{_q(name)},$,{_q(t['name'])},{pp},{shape},{_q(marks.get(i, ''))}{tail})")
            members.append(ent)
        if t and t.get("layers"):
            by_mat.setdefault(t["id"], []).append(ent)
        names = {"length": ("LENGTH", "Length"), "area": ("AREA", "NetSideArea" if r["kind"] == "wall" else "NetArea"), "area_gross": ("AREA", "GrossSideArea" if r["kind"] == "wall" else "GrossArea"), "volume": ("VOLUME", "NetVolume"), "perimeter": ("LENGTH", "Perimeter"), "width": ("LENGTH", "Width"), "height": ("LENGTH", "Height")}
        if r["kind"] == "room":
            names["area"] = ("AREA", "NetFloorArea")
        qs = [add(f"IFCQUANTITY{k}({_q(nm)},$,$,{fl(q[x])},$)") for x, (k, nm) in names.items() if q.get(x)]
        if qs:
            e = add(f"IFCELEMENTQUANTITY({g(i + '/q')},$,'BaseQuantities',$,$,({','.join(qs)}))")
            add(f"IFCRELDEFINESBYPROPERTIES({g(i + '/rq')},$,$,$,({ent}),{e})")
    for tid, ents in by_mat.items():
        t = types[tid]
        lay = []
        for x in t["layers"]:
            mat = add(f"IFCMATERIAL({_q(x['name'])},$,$)")
            lay.append(add(f"IFCMATERIALLAYER({mat},{fl(x['t'] / 12)},$,$,$,$,$)"))
        ms = add(f"IFCMATERIALLAYERSET(({','.join(lay)}),{_q(t['name'])},$)")
        add(f"IFCRELASSOCIATESMATERIAL({g('mat/' + tid)},$,$,$,({','.join(ents)}),{ms})")
    for k, (s, _, _, members, rooms) in lev.items():
        if members:
            add(f"IFCRELCONTAINEDINSPATIALSTRUCTURE({g('in/' + k)},$,$,$,({','.join(members)}),{s})")
        if rooms:
            add(f"IFCRELAGGREGATES({g('rooms/' + k)},$,$,$,{s},({','.join(rooms)}))")
    out = io.StringIO()
    out.write("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('ViewDefinition [ReferenceView_V1.2]'),'2;1');\n")
    out.write(f"FILE_NAME({_q(model['name'] + '.ifc')},{_q(now)},(''),(''),'BidLine building modeler','BidLine','');\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n")
    out.write("\n".join(L))
    out.write("\nENDSEC;\nEND-ISO-10303-21;\n")
    return out.getvalue()
