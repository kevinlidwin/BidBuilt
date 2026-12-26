"""A plan to trace: a drawing sheet, a PDF page or a photo laid under one level of the building model, true to scale.

model["trace"] holds one row for each: {"id", "level", "name", "w", "h": the picture's size in dots, "k": feet to a dot,
"at": [x, y] where its top left corner lies, "turn": degrees it is turned by, "fade": how strongly it shows, "box": the part of it
that shows, in dots, "off": hidden, "scaled": False until its scale is known}. The picture itself is a file beside the project
(bimserver._picture), and so are the ends of its lines, which the pointer catches. A trace is only looked at: it is never
counted, priced or printed.
"""
import io
import math
import re

LONG = 4200         # dots along the longer side of a kept picture
MOST = 24           # traces in one model


def clean(rows, levels, f, bad, ident):
    """The rows a model may keep. f checks a number, bad is the error to raise, ident is the pattern of an id."""
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not ident.match(str(r.get("id") or "")) or r.get("level") not in levels or any(x["id"] == r["id"] for x in out):
            continue
        w, h = int(f(r.get("w") or 0, "A traced plan's width", 8, 9000)), int(f(r.get("h") or 0, "A traced plan's height", 8, 9000))
        at = r.get("at") if isinstance(r.get("at"), (list, tuple)) and len(r["at"]) == 2 else [0, 0]
        q = {"id": str(r["id"]), "level": r["level"], "name": str(r.get("name") or "Plan").strip()[:80] or "Plan", "w": w, "h": h,
             "k": f(r.get("k") or 0, "A traced plan's scale", 1e-5, 100), "at": [round(f(v, "A traced plan's place", -1e6, 1e6), 4) for v in at],
             "turn": round(f(r.get("turn") or 0, "A traced plan's turn", -720, 720) % 360, 4), "fade": round(f(r.get("fade") or .6, "How strongly a traced plan shows", .05, 1), 2),
             "scaled": bool(r.get("scaled"))}
        b = r.get("box")
        if isinstance(b, (list, tuple)) and len(b) == 4:
            b = [f(v, "A traced plan's part", -9000, 9000) for v in b]
            b = [max(0, min(b[0], b[2])), max(0, min(b[1], b[3])), min(w, max(b[0], b[2])), min(h, max(b[1], b[3]))]
            if b[2] - b[0] > 4 and b[3] - b[1] > 4:
                q["box"] = [round(v, 1) for v in b]
        if r.get("off"):
            q["off"] = True
        out.append(q)
        if len(out) > MOST:
            raise bad(f"A model keeps up to {MOST} plans to trace. Remove one first.")
    return out


def ends(drawings, z, most=30000):
    """The straight lines of a page as [x0, y0, x1, y1, ...] in the picture's dots, longest first, without the specks of lettering.
    z is dots to a point of the page."""
    got = {}
    for d in drawings:
        for it in d.get("items") or []:
            if it[0] == "l":
                segs = [(it[1], it[2])]
            elif it[0] == "re":
                r = it[1]
                c = [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
                segs = [(c[i], c[(i + 1) % 4]) for i in range(4)]
            elif it[0] == "qu":
                q = it[1]
                c = [q.ul, q.ur, q.lr, q.ll]
                segs = [(c[i], c[(i + 1) % 4]) for i in range(4)]
            else:
                continue
            for a, b in segs:
                n = math.hypot(b[0] - a[0], b[1] - a[1])
                if n >= 3:
                    k = tuple(round(v * z, 1) for v in (*a, *b))
                    got[k] = n
    return [v for k in sorted(got, key=lambda k: -got[k])[:most] for v in k]


def arcs(drawings, z, most=4000):
    """The arcs that doors swing through on a page, as the two ends of each, [x0, y0, x1, y1, ...] in the picture's dots. An arc is a curve,
    or a chain of short straight pieces, that turns one way by 25 to 115 degrees."""
    out, run, turn, last = [], [], 0.0, None

    def wrap(t):
        return (t + math.pi) % (2 * math.pi) - math.pi

    def close():
        if run and .43 < abs(turn) < 2.01 and math.dist(run[0], run[-1]) * z >= 12:
            out.append((math.dist(run[0], run[-1]), [round(v * z, 1) for v in (*run[0], *run[-1])]))
    for d in drawings:
        for it in d.get("items") or []:
            P = [tuple(p) for p in it[1:5 if it[0] == "c" else 3]] if it[0] in "cl" and len(it[0]) == 1 else []
            P = [p for i, p in enumerate(P) if not i or math.dist(p, P[i - 1]) > 1e-3]
            if len(P) < 2:
                close()
                run, turn, last = [], 0.0, None
                continue
            way = [math.atan2(b[1] - a[1], b[0] - a[0]) for a, b in zip(P, P[1:])]
            bend = sum(wrap(b - a) for a, b in zip(way, way[1:]))
            join = wrap(way[0] - last) if last is not None else 0.0
            if not (run and math.dist(run[-1], P[0]) < .05 and abs(join) < .56 and (it[0] == "c" or abs(join) > 1e-4) and (turn == 0 or (join + bend) * turn >= 0)):
                close()
                run, turn, join = [P[0]], 0.0, 0.0
            run.append(P[-1])
            turn += join + bend
            last = way[-1]
    close()
    return [v for _, a in sorted(out, key=lambda x: -x[0])[:most] for v in a]


ROOM = re.compile(r"\b(?:(?:MASTER|MAIN|PRIMARY|GUEST)\s+(?:BED|BATH|SUITE)|M\.?\s?(?:BED|BATH|W\.?I\.?C)|BED\s?(?:ROOM|RM)?S?|BR|BATH\s?(?:ROOM|RM)?|POWDER|LAV(?:ATORY)?|TOILET|WC|W\.C|(?:MEN|WOMEN)(?:'?S)?|REST\s?ROOM|SHOWERS?|KIT(?:CHEN)?(?:ETTE)?|PANTRY|(?:DINING|LIVING|FAMILY)(?:\s?(?:ROOM|RM))?|GREAT\s?ROOM|DEN|STUDY|LIBRARY|LOFT|GUEST|"
                  r"FOYER|ENTRY|ENTRANCE|VESTIBULE|HALL(?:WAY)?|CORRIDOR|LANDING|MUD(?:\s?ROOM)?|LAUNDRY|LAUN|UTILITY|MECH(?:ANICAL)?|ELEC(?:TRICAL)?|IT|SERVER|DATA|JANITOR|JAN|STOR(?:AGE)?|CLOSET|CLO?S?|W\.?I\.?C|LINEN|GARAGE|PORCH|SUN\s?ROOM|PLAY\s?ROOM|OFFICE|RECEPTION|LOBBY|WAITING|CONF(?:ERENCE)?|MEETING|BREAK|LOUNGE|COPY|WORK\s?ROOM|EXAM|LAB|CLASS\s?ROOM|SALES|RETAIL|STOCK|SHOP|WAREHOUSE|GYM|ATTIC|BASEMENT)\b", re.I)
NOT_ROOM = re.compile(r"\b(?:PLANS?|ELEVATIONS?|SECTIONS?|SCALE|DETAILS?|SCHEDULE|NOTES?|EXISTING|EXG|EXIST|NEW|PROPOSED|ADDITION|OUTLINE|ABOVE|BELOW|SEE|TYP|PER|WALL|DOOR|WINDOW|STAIRS?|LINE|SET-?BACK|PROPERTY|REMOVE|REFER|FLOOR)\b", re.I)


def names(pg, z):
    """The names of rooms written on a page: [[name, x, y], ...] in the picture's dots, tidied the way BidLine writes them."""
    out = []
    for b in pg.get_text("dict").get("blocks") or []:
        rows = [("".join(s["text"] for s in ln["spans"]).strip(), ln["bbox"]) for ln in b.get("lines") or []]
        rows = [(t, r) for t, r in rows if t]
        for i, (t, r) in enumerate(rows):
            t = re.sub(r"\s*/\s*", "/", t).strip("/ ")
            if len(t) > 26 or not ROOM.search(t) or re.search(r"(?i)^to\s|^w/|\bt\.?o\.|\b(?:walls|slab|panels?|meters?|equipment|stoop|landing\s*&|bluestone|above|below|not finished)\b", t) or NOT_ROOM.search(t) or re.search(r"\d\s*['\"]", t) or len(t.split()) > 4:
                continue
            if i + 1 < len(rows) and re.fullmatch(r"(?:ROOM|RM\.?|AREA|SUITE|CLOSET|BATH|\d{1,2})", rows[i + 1][0], re.I):       # a name on two lines
                t += " " + rows[i + 1][0]
            t = re.sub(r"\s+", " ", re.sub(r"(?i)\b(living|dining|family|sun|play|mud|laundry|great|class|work)\s?(?:room|rm\b\.?)", r"\1 room", t)).strip(" .,:-")
            t = re.sub(r"(?i)\blaun\b", "laundry", re.sub(r"(?i)\bclo?s?\b\.?$", "closet", re.sub(r"(?i)\bbr\b", "bedroom", re.sub(r"(?i)\bw\.?i\.?c\b\.?", "walk-in closet", re.sub(r"(?i)^m\.?\s(?=bed|bath|w)", "main ", t)))))
            t = re.sub(r"(?i)\b(it|wc)\b", lambda m: m[0].upper(), t.lower())
            out.append([t[:1].upper() + t[1:], round((r[0] + r[2]) / 2 * z, 1), round((r[1] + r[3]) / 2 * z, 1)])
    return out[:300]


def page(pg, scale=None):
    """A PDF page as a picture to trace: (JPEG bytes, {"w", "h", "k", "scaled", "scale"}, line ends, room names, ends of arcs). scale = points to a foot when
    it is known; otherwise the scale printed on the page is used."""
    import geometry
    import planchecks
    import pymupdf
    pg = geometry.upright(pg)
    W, H = pg.rect.width, pg.rect.height
    if W < 1 or H < 1:
        raise ValueError("That page is empty.")
    z = LONG / max(W, H)
    pix = pg.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
    label = ""
    if not scale:
        text = pg.get_text()
        scale, label = geometry.detect_scale(text)
        try:
            scale, label, _ = planchecks.check(scale, label, text, pg)
        except Exception:       # a check that cannot read this page leaves the scale as printed
            pass
    lines, turns = [], []
    try:
        drawn = pg.get_drawings()
        lines = ends(drawn, z)
        turns = arcs(drawn, z)
    except Exception:           # a page whose lines cannot be read is still a picture
        pass
    try:
        said = names(pg, z)
    except Exception:           # the names are a help, not a need
        said = []
    return pix.tobytes("jpeg", jpg_quality=82), {"w": pix.width, "h": pix.height, "k": 1 / (scale * z) if scale else 100 / pix.width, "scaled": bool(scale), "scale": label if scale else ""}, lines, said, turns


def photo(data):
    """A photo or a scan as a picture to trace. Its scale is not known until two points of it are measured."""
    from PIL import Image, ImageOps
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        im.thumbnail((LONG, LONG))
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            white = Image.new("RGBA", im.size, (255, 255, 255, 255))
            im = Image.alpha_composite(white, im)
        im = im.convert("RGB")
    except Exception:
        raise ValueError("That picture could not be opened. Use a PDF, PNG or JPG file.") from None
    if min(im.size) < 8:
        raise ValueError("That picture is too small to trace.")
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85)
    return out.getvalue(), {"w": im.size[0], "h": im.size[1], "k": 100 / im.size[0], "scaled": False, "scale": ""}, [], [], []
