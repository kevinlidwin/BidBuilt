"""The Takeoff Workbench inside Bidline.

The Workbench (app/static/takeoff, opened as /takeoff/?project=ID) is the measuring page: areas, lengths, counts, rooms,
walls, stitched sheets, layers. This module is what joins it to a Bidline project:

  - the project's own plan files are what the Workbench opens, so nothing is uploaded twice (a TIFF, which a browser
    cannot draw, is handed over as a PDF of the same pages);
  - the Workbench's takeoff is kept in the project's folder (workbench.json), next to project.json, so it travels with
    the project and never depends on what one browser remembers. The Workbench's agent server works on the same file,
    so every save says which copy it started from and a save over a newer copy is refused instead of losing work;
  - approved measurements can be sent to Bidline's takeoff, where each becomes an ordinary measured line (measure.py)
    on its sheet. Each carries the scale it was measured at and what its item adds to it: a multiplier, a rise and
    drop, a quantity to buy (waste, or cuts off a roll) and, if asked, the item's own rates. Sending again replaces
    what the Workbench sent before and touches nothing else.

Only measurements a person approved in the Workbench are ever sent; that check is made in the Workbench. The quantities
Bidline works out are compared here with the ones the Workbench showed, line by line.
"""
import json
import math
import os
import time

import engine
import measure
import planchecks
import store

STATE_FILE = "workbench.json"
MAX_STATE = 60 * 1024 * 1024      # a takeoff with tens of thousands of shapes is a few MB; this only stops runaway writes
MAX_POINTS = 20000
KINDS = ("length", "area", "count")
SRC = "workbench"


def state_path(pid):
    return store.project_path(pid, STATE_FILE)


def load_state(pid):
    """The Workbench takeoff saved with the project, or None."""
    try:
        with open(state_path(pid), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def check_state(d):
    """Why this is not a Workbench takeoff, or None when it is."""
    if not isinstance(d, dict) or d.get("v") != 1:
        return "That is not a takeoff from the Takeoff Workbench."
    if not isinstance(d.get("shapes"), list) or not isinstance(d.get("conditions"), list) or not isinstance(d.get("sheets"), dict):
        return "That takeoff is missing its items, measurements or sheets."
    return None


class Newer(Exception):
    """The copy kept with the project changed since the one being saved was read."""
    def __init__(self, state):
        super().__init__("The takeoff kept with the project changed in the meantime.")
        self.state = state


def stamp_of(pid):
    d = load_state(pid)
    return (d or {}).get("stamp")


def doing(pid):
    """The agent server's last word on what it is doing: {tool, sheet, done, ago (seconds)}, or None."""
    try:
        path = store.project_path(pid, "workbench_doing.json")
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return {"tool": str(d.get("tool") or ""), "sheet": d.get("sheet"), "done": bool(d.get("done")), "ago": max(0, round(time.time() - os.path.getmtime(path), 1))}
    except (OSError, ValueError, AttributeError):
        return None


def save_state(pid, d, base=None):
    """Keep this takeoff with the project. `base` is the stamp of the copy it started from: when the kept copy has since
    been changed by something else (the agent server, another window), nothing is written and Newer carries that copy."""
    why = check_state(d)
    if why:
        raise ValueError(why)
    raw = json.dumps(d)
    if len(raw) > MAX_STATE:
        raise ValueError("That takeoff is too large to keep with the project.")
    if base is not None:
        have = load_state(pid)
        if have and have.get("stamp") is not None and str(have.get("stamp")) != str(base):
            raise Newer(have)
    path = state_path(pid)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(raw)
    os.replace(tmp, path)
    return {"ok": True, "saved": time.strftime("%Y-%m-%d %H:%M"), "shapes": len(d["shapes"]), "items": len(d["conditions"]), "stamp": d.get("stamp")}


def summary(pid):
    """A few figures about the saved takeoff for Bidline's own pages, without sending the whole file."""
    d = load_state(pid)
    if not d:
        return None
    shapes = d.get("shapes") or []
    return {"items": len(d.get("conditions") or []), "measurements": len(shapes), "approved": sum(1 for s in shapes if s.get("approved")),
            "pending": sum(1 for s in shapes if not s.get("approved")), "stitched": len(d.get("stitches") or []),
            "saved": time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(state_path(pid))))}


AS_PDF = (".tif", ".tiff")       # plan files a browser cannot draw: the Workbench is given a PDF of the same pages
CACHE_DIR = "workbench_cache"


def info(p, with_state=True):
    """What the Workbench needs to open a project: its plan files, how Bidline numbered and sized their pages, and the saved
    takeoff (left out when only the sheets are being asked for again)."""
    pid = p["id"]
    files = []
    for f in p.get("files") or []:
        if os.path.isfile(store.project_path(pid, "files", f["stored"])):
            files.append({"name": f["name"], "stored": f["stored"], "size": f.get("size"), "set": f.get("set", ""),
                          "as_pdf": os.path.splitext(f["name"])[1].lower() in AS_PDF})
    sent = [m for m in p.get("measures") or [] if m.get("src") == SRC]
    return {"id": pid, "name": (p.get("info") or {}).get("name") or "Project", "kind": (p.get("info") or {}).get("kind"),
            "files": files, "read": bool(p.get("sheets")),
            "sheets": [{"id": s["id"], "file": s.get("file"), "page": s.get("page"), "sheet_no": s.get("sheet_no"), "ppf": s.get("ppf"), "w": s.get("w"), "h": s.get("h")}
                       for s in p.get("sheets") or []],
            "state": load_state(pid) if with_state else None, "sent": {"measures": len(sent), "at": (p.get("workbench_sent") or {}).get("at")}}


def file_path(p, stored):
    """The path of one of the project's own plan files, or None: only names the project lists are ever opened."""
    if not any(f.get("stored") == stored for f in p.get("files") or []):
        return None
    path = store.project_path(p["id"], "files", stored)
    return path if os.path.isfile(path) else None


def pdf_copy(p, stored):
    """A PDF of the same pages as one of the project's plan files, made once and kept beside the project (for a TIFF, which
    neither a browser nor the agent server can draw). Its pages are the size Bidline itself gives them. None if it cannot be made."""
    src = file_path(p, stored)
    if not src:
        return None
    out = store.project_path(p["id"], CACHE_DIR, stored + ".pdf")
    try:
        if os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(src):
            return out
        os.makedirs(os.path.dirname(out), exist_ok=True)
        doc = engine.pymupdf.open(src)
        data = doc.tobytes() if doc.is_pdf else doc.convert_to_pdf()
        doc.close()
        with open(out + ".tmp", "wb") as f:
            f.write(data)
        os.replace(out + ".tmp", out)
        return out
    except Exception:           # noqa: BLE001 - a file that cannot be converted is reported by the caller
        return None


def pdf_copies(p):
    """Make the PDF copies of every plan file that needs one (the agent server reads them from the project's folder)."""
    return [f["stored"] for f in p.get("files") or [] if os.path.splitext(f["name"])[1].lower() in AS_PDF and pdf_copy(p, f["stored"])]


LISTED = "Listed for the Takeoff Workbench: Bidline has not read this page itself yet. Press Read the plans for its own reading (schedules, walls, text)."


def list_sheets(p, names):
    """Give Bidline a sheet for every page of these plan files it has no sheet for, so a measurement has somewhere to sit
    before the plans are read. Each gets the id, size and picture Bidline's own reading gives it, so reading the plans later
    replaces these in place and the measurements stay on their sheets. Returns the sheets added."""
    import geometry
    pid = p["id"]
    have = {(s.get("file"), s.get("page")) for s in p.get("sheets") or []}
    settings = store.get_settings()
    added = []
    for fi, f in enumerate(p.get("files") or []):
        if f["name"] not in names:
            continue
        path = store.project_path(pid, "files", f["stored"])
        try:
            doc = engine.pymupdf.open(path)
        except Exception:       # noqa: BLE001
            continue
        for pno in range(doc.page_count):
            if (f["name"], pno + 1) in have:
                continue
            page = doc[pno]
            sid = f"{fi + 1}-{pno + 1}"
            W, H = page.rect.width, page.rect.height
            zoom = settings["render_px"] / max(W, H)
            os.makedirs(store.project_path(pid, "sheets"), exist_ok=True)
            page.get_pixmap(matrix=engine.pymupdf.Matrix(zoom, zoom), alpha=False).save(store.project_path(pid, "sheets", f"{sid}.png"))
            tz = 420 / max(W, H)
            page.get_pixmap(matrix=engine.pymupdf.Matrix(tz, tz), alpha=False).save(store.project_path(pid, "sheets", f"{sid}_t.png"))
            text = page.get_text()
            ppf, scale_label = geometry.detect_scale(text)
            ppf, scale_label, size_note = planchecks.check(ppf, scale_label, text, page)
            try:
                sheet_no = engine.guess_sheet_no(page)
            except Exception:   # noqa: BLE001
                sheet_no = ""
            s = {"id": sid, "file": f["name"], "page": pno + 1, "w": W, "h": H, "zoom": zoom, "kind": "drawing", "sheet_no": sheet_no, "title": "",
                 "discipline": "", "scale": scale_label, "ppf": ppf, "walls": [], "clusters": [], "rooms": [], "gross_sf": None, "schedules": [],
                 "vision": None, "notes": [LISTED] + ([size_note] if size_note else []), "vector": False, "text_len": len(text), "text_method": "pdf", "listed_only": True,
                 "set": f.get("set") or "Bid set", "set_seq": engine.docintel.set_seq(f.get("set") or "Bid set")}
            added.append(s)
        doc.close()
    if added:
        def order(s):
            try:
                a, b = s["id"].split("-")[:2]
                return (int(a), int(b))
            except (ValueError, IndexError):
                return (10 ** 6, 0)
        p["sheets"] = sorted((p.get("sheets") or []) + added, key=order)
    return added


CAPTURE_FILE = "workbench_capture.jsonl"
CAPTURE_MAX = 20 * 1024 * 1024


def capture(pid, rows):
    """Keep what a person decided about machine-made measurements (approved or rejected), one line each, in the project's
    folder: the examples a detector is later trained on. Nothing leaves this computer. Returns how many lines were kept."""
    if not isinstance(rows, list):
        raise ValueError("Send a list of decisions.")
    path = store.project_path(pid, CAPTURE_FILE)
    if os.path.isfile(path) and os.path.getsize(path) > CAPTURE_MAX:
        return {"kept": 0, "full": True}
    out = []
    for r in rows[:500]:
        if not isinstance(r, dict) or r.get("kind") not in ("area", "linear", "count", "deduct") or not isinstance(r.get("good"), bool):
            continue
        pts = _points(r.get("pts"))
        if pts is None or not pts:
            continue
        out.append(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "good": r["good"], "kind": r["kind"], "item": str(r.get("item") or "")[:80],
                               "how": str(r.get("how") or "")[:60], "file": str(r.get("file") or "")[:160], "page": r.get("page") if isinstance(r.get("page"), int) else None,
                               "sheet": str(r.get("sheet") or "")[:40], "upp": _num(r.get("upp")), "pts": [[round(x, 1), round(y, 1)] for x, y in pts[:2000]]}))
    if out:
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")
    return {"kept": len(out), "full": False}


def capture_count(pid):
    path = store.project_path(pid, CAPTURE_FILE)
    if not os.path.isfile(path):
        return {"lines": 0, "file": path}
    with open(path, "rb") as f:
        return {"lines": sum(1 for _ in f), "file": path}


def suggest(names):
    """The assembly whose description best matches each item name, or None when nothing is close."""
    mt = engine.AsmMatcher()
    return {"codes": {str(n): mt.match(str(n)) for n in (names or [])[:500]}}


def _points(raw):
    if not isinstance(raw, list) or not raw or len(raw) > MAX_POINTS:
        return None
    out = []
    for pt in raw:
        if not isinstance(pt, (list, tuple)) or len(pt) != 2:
            return None
        try:
            x, y = float(pt[0]), float(pt[1])
        except (TypeError, ValueError):
            return None
        if not (math.isfinite(x) and math.isfinite(y)):
            return None
        out.append([x, y])
    return out


def _num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def send(p, body):
    """Replace the measurements the Workbench sent before with these. Changes p; the caller reprices and saves.

    body: {measures: [{stored, page, kind, points, code, conv, label, color, item, upp, scale_text, adj: {times, extra, order_k, why}}],
           items: [{id, name, measured, unit, qty, order, material, labour, use_rates}],
           scales: [{stored, page, upp, text}], use_scale: bool}
    Raises ValueError with a message for the estimator when nothing can be sent.
    """
    A = engine.assemblies()
    name_of = {f["stored"]: f["name"] for f in p.get("files") or []}
    incoming = body.get("measures") if isinstance(body.get("measures"), list) else []
    if not incoming:
        raise ValueError("There is nothing approved to send.")
    # sheets Bidline has not read yet are listed now, so nothing has to be read first
    listed = list_sheets(p, {name_of.get(m.get("stored")) for m in incoming if isinstance(m, dict)} - {None})
    sheets = {(s.get("file"), s.get("page")): s for s in p.get("sheets") or []}
    old_rates = {(m.get("wb_item"), m.get("code")): m["rate"] for m in p.get("measures") or []
                 if m.get("src") == SRC and m.get("rate") and m.get("rate_by") == "you"}

    made, unplaced, used = [], {}, set()

    def skip(why):
        unplaced[why] = unplaced.get(why, 0) + 1

    for m in incoming:
        if not isinstance(m, dict) or m.get("kind") not in KINDS:
            raise ValueError("A measurement arrived without a kind Bidline knows (length, area or count).")
        pts = _points(m.get("points"))
        need = {"length": 2, "area": 3, "count": 1}[m["kind"]]
        if pts is None or len(pts) < need:
            raise ValueError("A measurement arrived with points Bidline cannot use.")
        code = str(m.get("code") or "OTHER")
        if code != "OTHER" and code not in A:
            raise ValueError(f"Bidline has no assembly with the code {code}.")
        fname = name_of.get(m.get("stored"))
        if not fname:
            skip("their plan file is no longer in this project")
            continue
        s = sheets.get((fname, m.get("page")))
        if not s:
            skip(f"{fname} could not be opened by Bidline")
            continue
        mm = measure.new(s["id"], m["kind"], pts, code, str(m.get("conv") or "")[:80], str(m.get("label") or ""), str(m.get("color") or "")[:20])
        mm["src"] = SRC
        mm["wb_item"] = str(m.get("item") or "")[:40]
        upp = _num(m.get("upp"))
        if upp and upp > 0:                                  # the scale it was measured at goes with it
            mm["ppf"] = round(1.0 / upp, 6)
            mm["scale_text"] = str(m.get("scale_text") or "")[:60]
        adj = m.get("adj") if isinstance(m.get("adj"), dict) else {}
        keep = {}
        for k in ("times", "extra", "order_k"):
            v = _num(adj.get(k))
            if v and v > 0 and not (k == "times" and v == 1):
                keep[k] = round(v, 6)
        if keep:
            if keep.get("order_k"):
                keep["why"] = str(adj.get("why") or "")[:60]
            mm["adj"] = keep
        made.append(mm)
        used.add(s["id"])

    if not made:
        raise ValueError("None of those measurements could be placed on a sheet: " + "; ".join(unplaced) + ".")

    # scales: every measurement keeps the scale it was measured at. A sheet Bidline has no scale for takes the Workbench's;
    # one where they differ is reported, and Bidline's own scale for the sheet is changed only if asked
    use_scale = bool(body.get("use_scale"))
    scale_set, scale_differs = [], []
    for sc in body.get("scales") if isinstance(body.get("scales"), list) else []:
        upp = _num(sc.get("upp")) if isinstance(sc, dict) else None
        if not upp or upp <= 0:
            continue
        s = sheets.get((name_of.get(sc.get("stored")), sc.get("page")))
        if not s or s["id"] not in used:
            continue
        ppf, label, text = 1.0 / upp, s.get("sheet_no") or s["id"], str(sc.get("text") or "")[:60] or f"{1.0 / upp:.3f} pt per ft"
        have = s.get("ppf")
        if not have:
            _set_scale(s, ppf, text)
            scale_set.append({"sheet": label, "text": text})
        elif abs(have / ppf - 1) > 0.01:
            scale_differs.append({"sheet": label, "bidline": s.get("scale") or f"{have:.3f} pt per ft", "workbench": text})
            if use_scale:
                _set_scale(s, ppf, text)

    before = [m for m in p.get("measures") or [] if m.get("src") == SRC]
    p["measures"] = [m for m in p.get("measures") or [] if m.get("src") != SRC] + made

    # what Bidline makes of them, item by item, beside what the Workbench showed
    by_sid = {s["id"]: s for s in p["sheets"]}
    lines = []
    for it in body.get("items") if isinstance(body.get("items"), list) else []:
        if not isinstance(it, dict):
            continue
        mine = [m for m in made if m["wb_item"] == str(it.get("id") or "")]
        if not mine:
            continue
        for m in mine:
            measure.evaluate(m, by_sid.get(m["sid"]), A.get(m["code"]))
        qty = sum(m["qty"] or 0.0 for m in mine)
        # the item's own rates, if asked for: what it costs here, spread over the quantity Bidline holds for it
        rates = None
        mat, lab = _num(it.get("material")), _num(it.get("labour"))
        if it.get("use_rates") and qty > 0 and mat is not None and lab is not None and (mat or lab):
            rates = [round(max(0.0, mat) / qty, 6), round(max(0.0, lab) / qty, 6)]
            for m in mine:
                m["rate"], m["rate_by"] = rates, "workbench"
        elif (str(it.get("id") or ""), mine[0]["code"]) in old_rates:       # rates typed for this line on Bidline's Takeoff tab stay
            for m in mine:
                m["rate"], m["rate_by"] = old_rates[(str(it.get("id") or ""), mine[0]["code"])], "you"
        base = 0.0
        problem = ""
        for m in mine:
            measure.evaluate(m, by_sid.get(m["sid"]), A.get(m["code"]))
            base += m["base"] or 0.0
            problem = problem or m.get("problem") or ""
        order = sum(m["order_qty"] for m in mine if m.get("order_qty") is not None) if any(m.get("order_qty") is not None for m in mine) else None
        shown = _num(it.get("measured"))
        agrees = shown is not None and abs(base - shown) <= max(0.05, 0.005 * abs(shown))
        lines.append({"id": it.get("id"), "name": str(it.get("name") or "")[:80], "code": mine[0]["code"], "measurements": len(mine),
                      "measured": shown, "base_unit": mine[0]["base_unit"], "bidline_base": round(base, 2), "unit": mine[0]["unit"],
                      "qty": round(qty, 3), "order": round(order, 3) if order is not None else None, "qty_here": _num(it.get("qty")),
                      "order_here": _num(it.get("order")), "unit_here": str(it.get("unit_here") or "")[:6], "rates": rates,
                      "cost_here": round((mat or 0) + (lab or 0), 2) if rates else None,
                      "line_id": engine.visual_line_id(mine[0]["code"], mine[0].get("label") or ""),
                      "sheets": len({m["sid"] for m in mine}), "problem": problem, "agrees": bool(agrees)})

    sent_at = time.strftime("%Y-%m-%d %H:%M")
    p["workbench_sent"] = {"at": sent_at, "measures": len(made), "lines": len(lines)}
    return {"added": len(made), "replaced": len(before), "lines": lines, "scale_set": scale_set, "scale_differs": scale_differs,
            "use_scale": use_scale, "unplaced": [{"why": k, "count": v} for k, v in unplaced.items()], "sent_at": sent_at,
            "listed": [{"sheet": s.get("sheet_no") or s["id"], "file": s["file"], "page": s["page"]} for s in listed]}


def priced(p, out):
    """After the caller has repriced the project: what each sent line now costs in Bidline."""
    by_id = {t["id"]: t for t in p.get("takeoff") or [] if t.get("method") == "visual"}
    for ln in out.get("lines") or []:
        t = by_id.get(ln.get("line_id"))
        ln["total"] = t.get("total") if t else None
        ln["mat_unit"], ln["lab_unit"] = (t.get("mat_unit"), t.get("lab_unit")) if t else (None, None)
    return out


def _set_scale(s, ppf, text):
    s["ppf"] = round(ppf, 4)
    s["scale"] = f"{text} (from the Takeoff Workbench)"
    s["notes"] = [n for n in s.get("notes") or [] if not n.startswith("No scale note")]


def withdraw(p):
    """Take back everything the Workbench sent. Returns how many measurements were removed."""
    before = len(p.get("measures") or [])
    p["measures"] = [m for m in p.get("measures") or [] if m.get("src") != SRC]
    p.pop("workbench_sent", None)
    return before - len(p["measures"])
