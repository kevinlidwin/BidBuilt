"""The Drawings window's routes, at /drawings/: describe a building, get a sheet set, correct it, and see or take out what
BidLine has learned. server.py calls register(app). A generated building is a draft kept with the project (p["drawings"]);
it becomes the project's own building model only when the person asks for that."""
import datetime as dt
import hashlib
import io
import json
import os
import re
import tempfile
import threading
import uuid

from flask import jsonify, redirect, request, send_file, send_from_directory

import bim
import bimserver
import drawgen
import drawlearn
import drawsheets
import fitsheets
import fitout
import store

DIR = os.path.join(store.STATIC_DIR, "drawings")
JOBS = {}
_PDF = {}           # the last few sets drawn: {hash: (pdf, info)}
_LOCK = threading.Lock()
BUSY = (ValueError, KeyError, ZeroDivisionError, IndexError, RuntimeError, TypeError)


def err(msg, code=400):
    return jsonify({"error": msg}), code


def _own(p):
    return ((p.get("bim") or {}).get("model")) or None


def _source(p, which=None):
    """The model the sheets are drawn from: the draft, or the project's own building model."""
    d = p.get("drawings") or {}
    which = which or d.get("source") or ("draft" if d.get("model") else "model")
    if which == "draft" and d.get("model"):
        return "draft", bim.clean(d["model"])
    m = _own(p)
    return ("model", bim.clean(m)) if m and m.get("els") else (None, None)


def _areas(m):
    sol = bim.solve(m, geometry=False)
    E = {e["id"]: e for e in m["els"]}
    return {i: (round(r["q"]["area"], 1), E[i].get("name") or "Room") for i, r in sol["els"].items() if r["kind"] == "room" and r["q"].get("area")}, sol


def _options(p):
    H = drawlearn.habits()
    o = (p.get("drawings") or {}).get("options") or {}
    return H, {"size": o.get("size") or H.get("size"), "off": sorted(set(H["off"]) - set(o.get("on") or []) | set(o.get("off") or [])), "notes_off": sorted(set(H["notes_off"]) - set(o.get("notes_on") or []) | set(o.get("notes_off") or [])),
               "own_notes": H["own_notes"] + (o.get("own_notes") or [])}


def draw(p, which=None):
    """(pdf bytes, what is on it, which model, the model), from memory when nothing has changed."""
    which, m = _source(p, which)
    if not m:
        raise drawgen.DrawError("Describe a building first, or draw one in the building model window.")
    H, opts = _options(p)
    i = p["info"]
    info = {"draft": which == "draft" or any(e.get("type") == "DG-BIFOLD" for e in m["els"]), "project": (m["name"] if which == "draft" and m["name"] not in ("House", *fitout.KINDS.values()) else "") or i.get("name") or "Project", "lines": [x for x in (i.get("location"), i.get("state") if i.get("location") else "") if x], "file": p["id"], "sprinklers": bool(((p.get("drawings") or {}).get("brief") or {}).get("sprinklers")), "date": dt.date.today().isoformat()}
    if fitout.is_fitout(m):
        info["building"] = ((p.get("drawings") or {}).get("made") or {}).get("building")
    k = hashlib.md5(json.dumps([m, H, opts, info], sort_keys=True).encode()).hexdigest()
    if k not in _PDF:
        out = drawsheets.pdf(m, H, info, opts)
        with _LOCK:
            while len(_PDF) >= 6:
                _PDF.pop(next(iter(_PDF)))
            _PDF[k] = out
    return (*_PDF[k], which, m, k)


def _state(p):
    d = p.get("drawings") or {}
    out = {"id": p["id"], "name": p["info"].get("name"), "brief": d.get("brief"), "made": d.get("made"), "options": d.get("options") or {}, "source": None, "has_model": bool((_own(p) or {}).get("els")), "learned": learned()}
    which, m = _source(p)
    if not m:
        return out
    pdf, r, which, m, k = draw(p)
    areas, sol = _areas(m)
    keys = (d.get("made") or {}).get("keys") or {}
    out.update(source=which, key=k[:12], sheets=r["sheets"], size=r["size"], views=r["views"], notes=r["notes"], rooms=[{"id": i, "name": n, "sf": a, "key": keys.get(i)} for i, (a, n) in areas.items()], checks=drawgen.checks(m, sol, d.get("brief") if which == "draft" else None),
               changes=[{"key": q, "from": a, "to": b, "name": n} for q, a, b, n in drawlearn.room_changes((d.get("made") or {}).get("areas") or {}, areas, keys)] if which == "model" else [])
    return out


def learned():
    """Everything the generator goes by, in words and numbers, for the Learned panel."""
    H, U, B = drawlearn.habits(), drawlearn.mine(), drawlearn.base()
    row = lambda s: {"id": s.get("id"), "name": s["name"], "sheets": s["sheets"], "size": s["size"], "added": s.get("added"), "rooms": s.get("rooms") or {}}
    return {"sizes": drawlearn.sizes(), "start_sets": [row(s) for s in B["sets"]], "my_sets": [row(s) for s in U["sets"]], "lessons": U["lessons"][::-1], "taste": [{"text": drawgen.FEATURES[k], "value": v} for k, v in U["taste"].items() if k in drawgen.FEATURES and abs(v) >= .5],
            "habits": {k: H[k] for k in ("note_pt", "head_pt", "strip_share", "pen", "plan_scale", "sets")}}


def register(app):
    def load(pid):
        try:
            return store.load_project(pid)
        except (FileNotFoundError, OSError):
            return None

    def answer(p):
        try:
            return jsonify(_state(p))
        except BUSY as e:
            return err(str(e) if isinstance(e, (drawgen.DrawError, bim.ModelError, ValueError)) else f"The sheets could not be drawn from this model ({type(e).__name__}).")

    @app.get("/drawings")
    def drawings_root():
        return redirect("/drawings/" + ("?" + request.query_string.decode() if request.query_string else ""))

    @app.get("/drawings/")
    def drawings_app():
        return send_from_directory(DIR, "index.html")

    @app.get("/drawings/<path:fname>")
    def drawings_files(fname):
        return send_from_directory(DIR, fname)

    @app.get("/api/projects/<pid>/drawings")
    def drawings_get(pid):
        p = load(pid)
        return answer(p) if p else err("Project not found", 404)

    @app.post("/api/drawings/read")
    def drawings_read():
        """What a typed description asks for."""
        got, cannot = drawgen.read_brief(str((request.get_json(force=True) or {}).get("text") or "")[:600])
        return jsonify({"brief": got, "cannot": cannot})

    @app.post("/api/projects/<pid>/drawings/make")
    def drawings_make(pid):
        """A new draft from a brief: {"brief": {...}}. Room sizes in it are for this job; everything else comes from what was learned."""
        d = request.get_json(force=True) or {}
        try:
            brief = drawgen.clean_brief(d.get("brief"))
            m, info = drawgen.build(brief, drawlearn.sizes(brief["rooms"]), drawlearn.mine()["taste"])
            areas, _ = _areas(m)
        except (drawgen.DrawError, bim.ModelError, TypeError) as e:
            return err(str(e))
        with bimserver._LOCK:
            p = load(pid)
            if not p:
                return err("Project not found", 404)
            old = p.get("drawings") or {}
            p["drawings"] = {"brief": brief, "model": m, "source": "draft", "options": old.get("options") or {}, "made": {**info, "at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "areas": {i: a for i, (a, _) in areas.items()}}}
            store.save_project(p)
        return answer(p)

    @app.post("/api/projects/<pid>/drawings/source")
    def drawings_source(pid):
        """Draw from the draft or from the project's building model. {"use": "draft"|"model", "copy": true} also puts the draft in the
        building model window; that never replaces a model the person already has unless "replace" says so."""
        d = request.get_json(force=True) or {}
        with bimserver._LOCK:
            p = load(pid)
            if not p:
                return err("Project not found", 404)
            g = p.setdefault("drawings", {})
            if d.get("copy"):
                if not g.get("model"):
                    return err("There is no draft to copy.")
                if (_own(p) or {}).get("els") and not d.get("replace"):
                    return jsonify({"error": "This project already has a building model.", "has_model": True}), 409
                p.setdefault("bim", {})["model"] = g["model"]
                g["source"] = "model"
            elif d.get("use") in ("draft", "model"):
                g["source"] = d["use"]
            store.save_project(p)
        return answer(p)

    @app.put("/api/projects/<pid>/drawings/options")
    def drawings_options(pid):
        """Sheets and notes left out of this set, the sheet size and the person's own notes. "learn" keeps the change for later sets."""
        d = request.get_json(force=True) or {}
        keys = {k for _, _, k in drawsheets.SHEETS + fitsheets.SHEETS + drawsheets.drawmodel.SHEETS + drawsheets.MORE} - {"cover"}
        note_keys = {k for k, _ in drawsheets.NOTES + fitsheets.EXTRA} | {"garage"}
        titles = {k: t for _, t, k in drawsheets.MORE + drawsheets.drawmodel.SHEETS + fitsheets.SHEETS + drawsheets.SHEETS}
        o = {"size": d.get("size") if d.get("size") in drawsheets.SIZES else None, "off": [k for k in d.get("off") or [] if k in keys], "notes_off": [k for k in d.get("notes_off") or [] if k in note_keys], "own_notes": [str(t).strip()[:400] for t in (d.get("own_notes") or [])[:20] if str(t).strip()]}
        if d.get("learn"):
            for k in o["off"]:
                drawlearn.teach("sheet_off", k, True, f"Leave out the {titles[k].lower()} sheet")
            for k in o["notes_off"]:
                t = dict(drawsheets.NOTES + fitsheets.EXTRA).get(k, drawsheets.GARAGE_NOTE)
                drawlearn.teach("note_off", k, True, f"Leave out the note: {t[:120]}")
            for t in o["own_notes"]:
                drawlearn.teach("own_note", hashlib.md5(t.encode()).hexdigest()[:8], t, f"Add the note: {t}")
            if o["size"]:
                drawlearn.teach("set", "size", o["size"], f"Draw on {o['size']} in sheets")
            o = {"size": o["size"], "off": [], "notes_off": [], "own_notes": []}
        else:                                                         # a learned choice can be turned back on for one set
            H = drawlearn.habits()
            o["on"] = [k for k in H["off"] if k in (d.get("on") or [])]
            o["notes_on"] = [k for k in H["notes_off"] if k in (d.get("notes_on") or [])]
        with bimserver._LOCK:
            p = load(pid)
            if not p:
                return err("Project not found", 404)
            p.setdefault("drawings", {})["options"] = o
            store.save_project(p)
        return answer(p)

    @app.post("/api/projects/<pid>/drawings/teach")
    def drawings_teach(pid):
        """Corrections the person asks BidLine to keep: {"what": "keep"|"pass"|"rooms"|"changes"|"defaults"}."""
        p = load(pid)
        if not p:
            return err("Project not found", 404)
        d = request.get_json(force=True) or {}
        made = (p.get("drawings") or {}).get("made") or {}
        brief = (p.get("drawings") or {}).get("brief") or {}
        w = d.get("what")
        n = 0
        if w in ("keep", "pass") and made.get("features"):
            like = [drawgen.FEATURES[k] for k, v in made["features"].items() if v >= .5]
            drawlearn.judge(made["features"], w == "keep", ("Kept" if w == "keep" else "Passed over") + (f" a {brief['use']} plan" if brief.get("use") in fitout.KINDS else f" a {brief.get('beds')}-bedroom plan") + f", {made.get('heated'):,} SF" + (", with " + "; ".join(like) if like else ""))
            n = 1
        elif w == "rooms":
            for k, v in (brief.get("rooms") or {}).items():
                drawlearn.teach("room", k, v, f"{drawgen.LABEL[k]}: {v:g} SF")
                n += 1
        elif w == "changes":
            which, m = _source(p, "model")
            if m:
                for k, a, b, nm in drawlearn.room_changes(made.get("areas") or {}, _areas(m)[0], made.get("keys") or {}):
                    drawlearn.teach("room", k, b, f"{nm} changed from {a:,.0f} to {b:,.0f} SF in the building model")
                    n += 1
        elif w == "defaults":
            for k, nm in (("walls", "walls"), ("roof", "roof shape"), ("cover", "roof covering"), ("pitch", "roof slope")):
                if brief.get(k):
                    drawlearn.teach("default", k, brief[k], f"Start with {nm}: {brief[k]}" + (" in 12" if k == "pitch" else ""))
                    n += 1
        else:
            return err("Nothing to learn from yet.")
        return jsonify({"taught": n, "learned": learned()})

    @app.get("/api/drawings/learned")
    def drawings_learned():
        return jsonify({**learned(), "defaults": drawlearn.habits()["defaults"]})

    @app.delete("/api/drawings/learned/<ident>")
    def drawings_forget(ident):
        return jsonify({"removed": drawlearn.forget(ident), "learned": learned()})

    @app.post("/api/drawings/sets")
    def drawings_add_set():
        """Measure one of the person's own plan sets. The PDF is read and then deleted; only the numbers stay."""
        f = request.files.get("file")
        if not f or not f.filename.lower().endswith(".pdf"):
            return err("Choose a PDF plan set.")
        if any(j["state"] == "running" for j in JOBS.values()):
            return err("Another set is still being measured. Wait for it to finish.")
        name = re.sub(r"[\x00-\x1f<>]", "", os.path.splitext(os.path.basename(f.filename.replace("\\", "/")))[0])[:80] or "Plan set"
        fd, path = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        f.save(path)
        jid = uuid.uuid4().hex[:8]
        J = JOBS[jid] = {"state": "running", "step": "Opening", "name": name}

        def work():
            try:
                s = drawlearn.add_set(path, name, lambda i, n: J.__setitem__("step", f"Sheet {i} of {n}"))
                J.update(state="done", set={"name": s["name"], "sheets": s["sheets"], "rooms": s.get("rooms") or {}})
            except Exception as e:   # noqa: BLE001 - whatever a strange file does, the window has to hear about it
                J.update(state="failed", error=str(e) if isinstance(e, ValueError) else f"This file could not be measured ({type(e).__name__}).")
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
        threading.Thread(target=work, daemon=True).start()
        while len(JOBS) > 20:
            JOBS.pop(next(iter(JOBS)))
        return jsonify({"job": jid})

    @app.get("/api/drawings/sets/<jid>")
    def drawings_job(jid):
        J = JOBS.get(jid)
        return jsonify({**J, **({"learned": learned()} if J["state"] == "done" else {})}) if J else err("Not found", 404)

    def drawn(pid):
        p = load(pid)
        if not p:
            raise drawgen.DrawError("Project not found")
        return p, draw(p)

    @app.get("/api/projects/<pid>/drawings/sheets.pdf")
    def drawings_pdf(pid):
        try:
            p, (pdf, r, which, m, k) = drawn(pid)
        except BUSY as e:
            return err(str(e))
        nm = re.sub(r"[^\w .()-]", "_", p["info"].get("name") or "Project").strip()
        return send_file(io.BytesIO(pdf), mimetype="application/pdf", as_attachment=request.args.get("dl") == "1", download_name=f"{nm} drawings.pdf")

    @app.get("/api/projects/<pid>/drawings/sheet/<int:n>.png")
    def drawings_png(pid, n):
        import pymupdf
        try:
            p, (pdf, r, which, m, k) = drawn(pid)
            doc = pymupdf.open("pdf", pdf)
            if not 0 <= n < len(doc):
                return err("Not found", 404)
            w = max(200, min(5200, int(request.args.get("w") or 1600)))
            pix = doc[n].get_pixmap(matrix=pymupdf.Matrix(w / doc[n].rect.width, w / doc[n].rect.width))
        except BUSY as e:
            return err(str(e))
        return send_file(io.BytesIO(pix.tobytes("png")), mimetype="image/png", max_age=86400 if request.args.get("k") else 0)
