"""A second look for walls the reader missed.

BidLine reads walls from the lines of a drawing. This looks at a picture of the plan instead, with a model that says for every
dot how likely it is wall, and marks the places where it sees a run of wall and the reader has none. Those places are only
shown and asked about on the Fix the walls page: nothing here adds a wall or changes a price.

The model is not BidLine's work and is for noncommercial use only (data/secondlook/README.txt). It is kept apart: delete
data/secondlook/walls_cubicasa.onnx, or leave out the onnxruntime package, and BidLine works as before without it."""
import os

import numpy as np

MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "secondlook", "walls_cubicasa.onnx")
SIDE = 512                      # the picture the model was taught on: longest side 512 dots
LEAST = 4.0                     # ft: shorter runs are not worth a question
SURE = 0.5
_NET = []


def ready():
    if not os.path.exists(MODEL):
        return False
    try:
        import onnxruntime  # noqa: F401
    except Exception:           # noqa: BLE001 - not installed: the second look is off
        return False
    return True


def _net():
    if not _NET:
        import onnxruntime as ort
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 2
        opt.log_severity_level = 3
        _NET.append(ort.InferenceSession(MODEL, opt, providers=["CPUExecutionProvider"]))
    return _NET[0]


def wall_dots(img, turns=(0, 1, 2, 3)):
    """How likely each dot of a picture (h x w x 3, longest side SIDE at most) is wall, averaged over the picture turned four ways."""
    h, w = img.shape[:2]
    x = np.zeros((SIDE, SIDE, 3), np.float32)
    x[:h, :w] = img[:, :, :3]
    x = (x / 255.0).transpose(2, 0, 1)
    out = np.zeros((SIDE, SIDE), np.float32)
    for k in turns:
        y = _net().run(None, {"plan": np.ascontiguousarray(np.rot90(x, k, (1, 2)))[None]})[0][0, 0]
        out += np.rot90(y, -k)
    return (out / len(turns))[:h, :w]


def _ends(w):
    return ((w["p"][0][0], w["p"][0][1]), (w["p"][1][0], w["p"][1][1])) if w["o"] == "x" else ((w["a"], w["c"]), (w["b"], w["c"])) if w["o"] == "h" else ((w["c"], w["a"]), (w["c"], w["b"]))


def _parts(s):
    """The walls of each plan on the sheet, so that every plan gets a picture of its own."""
    walls = s.get("walls") or []
    try:
        import oldwalls
        parts = [[walls[i] for i in q[3]] for q in oldwalls.drawings_of(s) if len(q[3]) >= 8]
    except Exception:           # noqa: BLE001
        parts = []
    return (parts or [walls])[:3]


def look(page, s):
    """[{"box": [x0, y0, x1, y1] on the page, "ft": how long the run is}] where the model sees wall and the sheet has none,
    longest first; None when the second look is off or the sheet has no plan to look at."""
    walls, ppf = s.get("walls") or [], s.get("ppf")
    if len(walls) < 8 or not ppf or not ready():
        return None
    import pymupdf
    from PIL import Image, ImageDraw
    from scipy.ndimage import binary_dilation, binary_opening, label
    have = walls + list(s.get("before") or [])
    found = []
    for part in _parts(s):
        E = np.array([e for w in part for e in _ends(w)], float)
        x0, y0 = E.min(0) - 3 * ppf
        x1, y1 = E.max(0) + 3 * ppf
        f = SIDE / max(x1 - x0, y1 - y0)
        ft = f * ppf                    # dots to a foot
        if ft < 5:                      # too small a picture to tell a wall from a line
            continue
        pm = page.get_pixmap(matrix=pymupdf.Matrix(f, f), clip=pymupdf.Rect(x0, y0, x1, y1), colorspace=pymupdf.csRGB, alpha=False)
        img = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w, pm.n)[:SIDE, :SIDE, :3]
        wall = wall_dots(img) > SURE
        im = Image.new("L", (wall.shape[1], wall.shape[0]), 0)
        d = ImageDraw.Draw(im)
        for w in have:                  # what the sheet has already, a foot to either side
            a, b = _ends(w)
            d.line([((a[0] - x0) * f, (a[1] - y0) * f), ((b[0] - x0) * f, (b[1] - y0) * f)], fill=255, width=int(round(2 * ft)) + 1)
        e = int(round(1.5 * ft))        # nothing counts beyond the plan itself: the model sees walls in empty margins
        wall[:e], wall[-e:], wall[:, :e], wall[:, -e:] = False, False, False, False
        own = np.array(im) > 0
        own = binary_dilation(own, iterations=max(1, int(round(0.7 * ft))))     # a known wall seen fat leaves a sliver beside it
        lab, n = label(binary_opening(wall & ~own, iterations=1))
        for i in range(1, n + 1):
            ys, xs = np.nonzero(lab == i)
            tall, wide = (np.ptp(ys) + 1) / ft, (np.ptp(xs) + 1) / ft
            long, thin = max(tall, wide), min(tall, wide)
            if long < LEAST or len(ys) < 0.25 * (np.ptp(ys) + 1) * (np.ptp(xs) + 1) and thin > 2.5:          # a scatter of dots is no wall
                continue
            found.append({"box": [round(float(v), 1) for v in (x0 + xs.min() / f, y0 + ys.min() / f, x0 + (xs.max() + 1) / f, y0 + (ys.max() + 1) / f)], "ft": round(float(long), 1)})
    return sorted(found, key=lambda q: -q["ft"])[:20]


def left(s):
    """The places still open on a sheet: those no wall drawn or marked by hand runs through."""
    out = []
    for q in s.get("more") or []:
        x0, y0, x1, y1 = q["box"]
        hit = False
        for w in s.get("walls") or []:
            if w.get("hand"):
                (ax, ay), (bx, by) = _ends(w)
                hit = hit or (min(ax, bx) <= x1 + 4 and max(ax, bx) >= x0 - 4 and min(ay, by) <= y1 + 4 and max(ay, by) >= y0 - 4)
        if not hit:
            out.append(q)
    return out
