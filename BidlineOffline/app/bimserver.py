"""The building modeler's web routes: its window at /modeler/, the project's model, opened IFC and .rvt files, the estimate
link and the files it writes. server.py calls register(app); everything else about the modeler stays in its own files."""
import datetime as dt
import gzip
import io
import json
import math
import os
import re
import struct
import tempfile
import threading
import time
import uuid
import zipfile

import numpy as np
from flask import Response, jsonify, redirect, request, send_file, send_from_directory

import bim
import bimadopt
import bimcolor
import bimcut
import bimflow
import bimgeom
import bimjoin
import bimaccess
import bimjoist
import bimlook
import bimlot
import bimlayout
import bimifc
import bimmep
import bimnotes
import bimdetail
import bimpaper
import bimsite
import bimphase
import bimmetal
import bimretain
import bimroof
import bimstair
import bimtrace
import bimsheets
import rvtfile
import store

DIR = os.path.join(store.STATIC_DIR, "modeler")
JOBS = {}          # one opening job for each project: {"state", "step", "name", "ref", "error"}
_REFS = {}         # the last few opened models kept in memory
_LOCK = threading.Lock()
_RID = re.compile(r"^r[0-9a-f]{8}$")


def err(msg, code=400):
    return jsonify({"error": msg}), code


def _load(pid):
    try:
        return store.load_project(pid)
    except (FileNotFoundError, OSError):
        return None


def _folder(pid):
    d = store.project_path(pid, "models")
    os.makedirs(d, exist_ok=True)
    return d


def _ref(pid, rid):
    if not _RID.match(rid):
        raise KeyError(rid)
    k = (pid, rid)
    if k not in _REFS:
        with gzip.open(os.path.join(_folder(pid), rid + ".json.gz"), "rt", encoding="utf-8") as f:
            r = json.load(f)
        while len(_REFS) >= 4:
            _REFS.pop(next(iter(_REFS)))
        _REFS[k] = r
    return _REFS[k]


def _taken(p, rid):
    """Objects of an opened model that are part of the project's own model now, so nothing is counted twice."""
    return (((p or {}).get("bim") or {}).get("model") or {}).get("taken", {}).get(rid) or []


def _state(p):
    st = p.get("bim") or {}
    return {"model": st.get("model") or None, "refs": st.get("refs") or [], "sent": p.get("bim_sent") or {}}


def _opened(pid, path, name, keep):
    """The background job: read the file, keep the result with the project."""
    J = JOBS[pid]
    try:
        d = _folder(pid)
        rid = "r" + uuid.uuid4().hex[:8]
        ext = os.path.splitext(name)[1].lower()
        meta = {"file": name, "from": ext.strip(".")}
        src = path
        if ext == ".rvt":
            J["step"] = "Reading the Revit file"
            meta["rvt"] = rvtfile.info(path)
            src = os.path.join(d, rid + ".ifc")
            meta["notes"] = rvtfile.to_ifc(path, src)
        if ext == ".ifczip":
            with zipfile.ZipFile(path) as z:
                inner = next((i for i in z.infolist() if i.filename.lower().endswith(".ifc")), None)
                if not inner or inner.file_size > bimifc.MAX_BYTES:
                    raise ValueError("There is no IFC file of a usable size in this zip.")
                data = z.read(inner)
        else:
            if os.path.getsize(src) > bimifc.MAX_BYTES:
                raise ValueError("This model is larger than BidLine can open (700 MB as IFC).")
            with open(src, "rb") as f:
                data = f.read()
        r = bimifc.read(data, lambda s: J.__setitem__("step", s))
        del data
        J["step"] = "Saving"
        r["pos"].astype("<f4").tofile(os.path.join(d, rid + ".pos"))
        r["lines"].astype("<f4").tofile(os.path.join(d, rid + ".lin"))
        out = {"id": rid, "name": os.path.splitext(name)[0], "meta": {**r["meta"], **meta}, "levels": r["levels"], "els": r["els"]}
        with gzip.open(os.path.join(d, rid + ".json.gz"), "wt", encoding="utf-8", compresslevel=4) as f:
            json.dump(out, f)
        if ext == ".rvt":   # kept so that it can be saved out as IFC for other programs
            with open(src, "rb") as f, gzip.open(src + ".gz", "wb", compresslevel=4) as g:
                while True:
                    b = f.read(1 << 20)
                    if not b:
                        break
                    g.write(b)
            os.remove(src)
        with _LOCK:
            p = store.load_project(pid)
            st = p.setdefault("bim", {})
            st.setdefault("refs", []).append({"id": rid, "name": out["name"], "from": meta["from"], "objects": len(r["els"]), "triangles": r["meta"]["triangles"], "added": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "picks": {}})
            store.save_project(p)
        J.update(state="done", ref=rid, step="Open")
    except (ValueError, KeyError, OSError, zipfile.BadZipFile) as e:
        J.update(state="failed", error=str(e))
    except Exception as e:   # noqa: BLE001 - whatever a strange file does, the window has to hear about it
        J.update(state="failed", error=f"This file could not be opened ({type(e).__name__}: {str(e)[:200]}).")
    finally:
        if not keep:
            try:
                os.remove(path)
            except OSError:
                pass


def register(app):
    @app.get("/modeler")
    def bim_root():
        return redirect("/modeler/" + ("?" + request.query_string.decode() if request.query_string else ""))

    @app.get("/modeler/")
    def bim_app():
        return send_from_directory(DIR, "index.html")

    @app.get("/modeler/<path:fname>")
    def bim_files(fname):
        return send_from_directory(DIR, fname)

    @app.get("/api/modeler/library")
    def bim_library():
        """The starter types, room finishes, measures and the assemblies a type can be priced with."""
        import engine
        L = bim.library()
        return jsonify({**L, "removal": {t["id"]: bimphase.removal(t) for t in L["types"]}, "measures": bim.MEASURES, "meets": bimjoin.MEETS, "starts": bim.STARTS, "roofs": bimroof.NAMES, "stairs": bimstair.SHAPES, "builds": bimstair.BUILDS, "fills": bimstair.FILLS, "hazards": [[k, v[0]] for k, v in bimmep.HAZARDS.items()], "assemblies": [{"code": c, "desc": a["desc"], "unit": a["unit"]} for c, a in engine.assemblies().items()]})

    @app.get("/api/modeler/rvt")
    def bim_rvt():
        return jsonify(rvtfile.status())

    @app.post("/api/modeler/rvt/setup")
    def bim_rvt_setup():
        try:
            rvtfile.setup()
        except ValueError as e:
            return err(str(e))
        return jsonify(rvtfile.status())

    @app.post("/api/modeler/family")
    def bim_family():
        """The types and sizes in a Revit family file, for the window to add to its own types. Nothing is kept."""
        f = request.files.get("file")
        if not f or not f.filename.lower().endswith(".rfa"):
            return err("Choose a .rfa family file.")
        fd, path = tempfile.mkstemp(suffix=".rfa")
        os.close(fd)
        try:
            f.save(path)
            r = rvtfile.family(path)
        except (ValueError, OSError, StopIteration, IndexError, struct.error) as e:
            return err(str(e) or "This family file could not be read.")
        finally:
            os.remove(path)
        r["file"] = os.path.basename(f.filename.replace("\\", "/"))[-120:]
        return jsonify(r)

    @app.get("/api/projects/<pid>/model")
    def bim_get(pid):
        p = _load(pid)
        if not p:
            return err("Project not found", 404)
        sheets = [{"id": s["id"], "name": f"{s.get('sheet_no') or s['id']} {s.get('title') or ''}".strip(), "walls": len(s.get("walls") or [])} for s in p.get("sheets") or [] if s.get("ppf") and s.get("walls")]
        pages = [{"id": s["id"], "name": f"{s.get('sheet_no') or ''} {s.get('title') or ''}".strip() or f"Page {s.get('page')} of {s.get('file')}"} for s in p.get("sheets") or [] if s.get("page")]
        return jsonify({"id": p["id"], "info": p["info"], **_state(p), "sheets": sheets, "pages": pages, "job": JOBS.get(pid)})

    def _solved(m, have=None):
        s = bim.solve(m, have)
        bimnotes.tie_cuts(m, s)
        s["schedules"] = bim.schedules(m, s)
        if m.get("lists"):
            import bimlists
            s["lists"] = bimlists.tables(m, s["schedules"])
        s["marks"] = bim.marks(m)
        s["units"] = bim.bimunits.tags(m, s)
        if m.get("access"):
            s["access"] = bimaccess.check(m, s, bim.types_of(m))
        return s

    @app.post("/api/modeler/solve")
    def bim_solve():
        """Solids, rooms, schedules and checks for a model, without saving it."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            bim.settle(m)
        except (bim.ModelError, AttributeError, TypeError) as e:
            return err(str(e))
        sol = _solved(m, d.get("have"))
        return jsonify({"model": m, "sol": sol})

    @app.post("/api/modeler/heads")
    def bim_heads():
        """Sprinkler heads for closed spaces, with their branch pipes and main: {"model", "level", "at": [x, y] or null for every
        space of the level, "head", "pipe" or null, "z", "hazard"}. Answers with the objects to add; nothing is saved."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            T = bim.types_of(m)
            head, pipe = T.get(d.get("head")), T.get(d.get("pipe")) if d.get("pipe") else None
            if not head or not head.get("head"):
                raise bim.ModelError("Pick a sprinkler head type first.")
            sp = [x for x in bim.solve(m, geometry=False)["spaces"] if x["level"] == d.get("level")]
            if d.get("at"):
                at = bim._pt(d["at"], "That place")
                sp = [x for x in sp if bimgeom.inside(at, x["poly"])][:1]
                if not sp:
                    raise bim.ModelError("Click inside a space that walls close all around.")
            z = bim._f(d.get("z") or 9.5, "The pipe's height", 1, 200)
            table = d.get("hazard") if d.get("hazard") in bimmep.HAZARDS else "light"
            cover, space = min(head.get("cover") or 225, 1e9 if table == "light" else bimmep.HAZARDS[table][1]), min(head.get("space") or 15, bimmep.HAZARDS[table][2] if table != "light" else 99)
            full = [e["p"] for e in m["els"] if e["kind"] == "item" and T[e["type"]].get("head") and e["level"] == d.get("level")]
            out, done, skipped = [], [], 0
            for x in sp:
                if any(bimgeom.inside(q, x["poly"]) for q in full):
                    skipped += 1
                    continue
                els, dx, dy = bimmep.fill(x["poly"], head, pipe, d["level"], z, "light" if table == "light" else "ordinary", cover, space)
                out += els
                done.append({"heads": sum(e["kind"] == "item" for e in els), "sf": x["area"], "dx": round(dx, 2), "dy": round(dy, 2)})
        except (bim.ModelError, AttributeError, TypeError, KeyError) as e:
            return err(str(e) if isinstance(e, bim.ModelError) else "That could not be laid out.")
        return jsonify({"els": out, "spaces": done, "skipped": skipped})

    @app.post("/api/modeler/shell")
    def bim_shell():
        """The steel frames under a metal building's roof (bimmetal.py): {"model", "id": the roof, "bay": ft between frames at most}
        answers with the columns, rafters and piers to add and the ones they replace. Nothing is saved."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            T = bim.types_of(m)
            roof = next((e for e in m["els"] if e["id"] == str(d.get("id") or "") and e["kind"] == "roof" and T[e["type"]].get("shell")), None)
            if not roof:
                raise bim.ModelError("Pick a metal building roof.")
            add = bimmetal.frames(m, T, roof, bim._f(d.get("bay") or bimmetal.BAY, "The distance between frames", 8, 60))
        except (ValueError, AttributeError, TypeError, KeyError) as e:
            return err(str(e) if isinstance(e, ValueError) else "The frames could not be placed.")
        return jsonify({"add": add, "drop": [e["id"] for e in m["els"] if e.get("set") == roof["id"]]})

    @app.post("/api/modeler/wallrun")
    def bim_wallrun():
        """Heights along a line of retaining wall and the work behind it (bimretain): {"model", "id": a wall of the line, "pid"} answers
        with what the line has now; with "rows" [[distance, top, ground in front]], "path", "zero", "bury", "type", "rail", "work", "slope",
        "drain" and "design" it answers with the walls to put in its place and what they come to. Nothing is saved."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            T, one = bim.types_of(m), str(d.get("id") or "")
            s = bim.solve(m, geometry=False)
            line = next((c for c in bimretain.chains(m["els"], T, s["els"]) if one in c["ids"]), None)
            if not line:
                raise bim.ModelError("Pick a straight retaining wall that is not marked as existing or for removal.")
            levels = {l["id"]: l for l in m["levels"]}
            if any(e.get("bulge") for e in m["els"] if e["id"] in line["ids"]):
                raise bim.ModelError("Heights along a wall need straight pieces, and this line has a curve. Draw the curve as short straight walls.")
            typ = str(d.get("type") or line["type"])
            if not T.get(typ, {}).get("retain"):
                raise bim.ModelError("Pick a type of retaining wall.")
            now = bimretain.start(line, m["els"], s["els"], bimlot.ground(m["els"], levels, T, set()))
            if now["zero"] is None:
                now["zero"] = levels[line["level"]]["elev"]
            if now["bury"] is None:
                now["bury"] = bimretain.least(T[typ])
            if "rows" not in d:
                return jsonify({**now, "type": typ, "level": levels[line["level"]]["name"], "length": round(sum(math.dist(a, b) for a, b in zip(line["path"], line["path"][1:])), 2), "least": {t["id"]: bimretain.least(t) for t in T.values() if t.get("retain")}})
            rail = str(d.get("rail") or "")
            if rail and T.get(rail, {}).get("kind") != "railing":
                raise bim.ModelError("Pick a railing or a fence.")
            rows = bimretain.rows_of(d["rows"], bim._f, bim.ModelError)
            if not rows:
                raise bim.ModelError("Type the heights at one place on the wall at least.")
            work = d.get("work") if d.get("work") in bimretain.WORK else None
            path = [bim._pt(p, "The wall") for p in (d.get("path") or line["path"])]
            els, drop, rep = bimretain.build(line, m["els"], T, typ, rows, path, bim._f(d.get("zero") or 0, "The floor's height", -20000, 40000), bim._f(d.get("bury") or 0, "The depth in the ground", 0, 30), rail, work,
                                             bim._f(d.get("slope") if d.get("slope") not in (None, "") else 1, "How far the bank is cut back", 0, 4), bool(d.get("drain")), bool(d.get("design")), bim.ModelError)
            used = {x["id"] for x in m["els"]}
            for n, x in enumerate(els):
                x["id"] = f"wr{n}"
                while x["id"] in used:
                    x["id"] += "x"
            new = bim.clean({**m, "els": [e for e in m["els"] if e["id"] not in drop] + els})
            after = bim.solve(new, geometry=False)
            mine = {x["id"] for x in els}
            for k in ("dig", "refill"):
                rep[k] = round(sum(after["els"][i]["q"].get(k, 0) for i in mine if after["els"][i]["kind"] == "wall") / 27, 1)
            p = _load(str(d["pid"])) if d.get("pid") else None
            if p:
                c = bim.part(p, new, list(mine))
                rep["cost"] = {"total": c["total"], "hours": c["hours"]}
            for x in els:
                x.pop("id")
        except bim.ModelError as x:
            return err(str(x))
        except (AttributeError, TypeError, KeyError, ValueError, StopIteration, ZeroDivisionError):
            return err("The heights along that wall could not be worked out.")
        return jsonify({"els": els, "drop": drop, "report": rep})

    @app.post("/api/modeler/retain")
    def bim_retain():
        """Retaining walls round a pad on the ground (bimsite.retain): {"model", "pad", "type", "over" (feet), "rail" (true for a railing on top where it holds over 30 in), "pid"}. Answers with
        the walls to add, the ones to take out and what they come to at the project's prices. Nothing is saved."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            T, pad = bim.types_of(m), str(d.get("pad") or "")
            old = [e["id"] for e in m["els"] if e.get("holds") == pad]
            m["els"] = [e for e in m["els"] if e["id"] not in old]
            e = next((x for x in m["els"] if x["id"] == pad and T[x["type"]].get("pad")), None)
            typ = str(d.get("type") or "W-RET-SRW")
            if e and e.get("lies"):
                raise bim.ModelError("This piece lies on the ground as it slopes, so there is no bank to hold. Make it flat first.")
            if not e or not T.get(typ, {}).get("retain"):
                raise bim.ModelError("Pick a pad, and a type of retaining wall.")
            s = bim.solve(m, geometry=False)
            if not any(T[x["type"]].get("ground") for x in m["els"] if x["kind"] == "shape"):
                raise bim.ModelError("Draw the ground first: the walls go where it stands above or below the pad.")
            els, rep = bimsite.retain(m["els"], s, T, {l["id"]: l for l in m["levels"]}, pad, typ, bim._f(d.get("over") if d.get("over") not in (None, "") else 2, "The height that needs a wall", .5, 50), "H-PICKET" if d.get("rail") else None)
            used, n = {x["id"] for x in m["els"]}, 0
            for x in els:
                n += 1
                while f"h{n}" in used:
                    n += 1
                x["id"] = f"h{n}"
            p = _load(str(d["pid"])) if d.get("pid") else None
            if els and p:
                c = bim.part(p, bim.clean({**m, "els": m["els"] + els}), [x["id"] for x in els])
                rep["cost"] = {"total": c["total"], "hours": c["hours"]}
            for x in els:
                x.pop("id")
        except bim.ModelError as x:
            return err(str(x))
        except (AttributeError, TypeError, KeyError, ValueError, StopIteration, ZeroDivisionError):
            return err("Walls could not be laid out round that pad.")
        return jsonify({"els": els, "drop": old, "report": rep})

    @app.post("/api/modeler/layout")
    def bim_layout():
        """A whole duct or pipe system for one level (bimlayout.py): {"model", "level", "system", "start": [x, y], "comes", "only",
        "place", "z", "deep" (inches), "rate" (CFM a square foot), "public", "replace", "pid"}. Answers with what to add, take
        out and set, what it comes to at the project's prices and a report. Nothing is saved."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            if d.get("system") not in bimlayout.SYSTEMS or d.get("level") not in {x["id"] for x in m["levels"]}:
                raise bim.ModelError("Pick a system and a level first.")
            T = bim.types_of(m)
            only = {str(x) for x in d["only"]} if d.get("only") else None
            before = bim.solve(m)
            r = bimlayout.lay(m, before, T, d["level"], d["system"], bim._pt(d.get("start"), "The start"), only, bool(d.get("place")),
                              bim._f(d["z"], "The height", -30, 200) if d.get("z") is not None else None, bim._f(d.get("deep") or 14, "The deepest duct", 6, 60),
                              rate=bim._f(d.get("rate") or 1, "The airflow", .1, 20), public=bool(d.get("public")), comes=str(d.get("comes") or ""), replace=bool(d.get("replace")))
            used, n = {e["id"] for e in m["els"]}, 0
            for e in r["els"]:
                n += 1
                while f"y{n}" in used:
                    n += 1
                e["id"] = f"y{n}"
            new = bim.clean({**m, "els": [{**e, **({"cfm": r["set"][e["id"]]} if e["id"] in r["set"] else {})} for e in m["els"] if e["id"] not in set(r["drop"])] + r["els"]})
            after = bim.solve(new)
            p = store.load_project(d["pid"]) if d.get("pid") else None
            if p:
                a, b = ({x["id"]: x for x in bim.price(p, bim.lines(*x))} for x in ((m, before), (new, after)))
                of = lambda s, k: sum(x[k] for x in s.values())
                r["report"]["cost"] = {"total": round(of(b, "total") - of(a, "total"), 2), "hours": round(of(b, "hours") - of(a, "hours"), 1)}
            fresh = [after["els"][e["id"]] for e in r["els"] if e["id"] in after["els"] and e["kind"] in ("duct", "pipe")]
            r["report"]["lb"] = round(sum(x["q"].get("lb") or 0 for x in fresh))
            r["report"]["fittings"] = round(sum(x["q"].get("fittings") or 0 for x in fresh))
            for e in r["els"]:
                e.pop("id")
        except (bim.ModelError, bimlayout.LayoutError) as e:
            return err(str(e))
        except (AttributeError, TypeError, KeyError) as e:
            return err("That could not be laid out.")
        return jsonify(r)

    @app.post("/api/modeler/framing")
    def bim_framing():
        """Joists, beams, columns and pads under one floor or flat roof (bimjoist.py): {"model", "target", "across": true, false or null
        for the way that costs less, "oc" (ft), "span", "reach", "live", "dead", "edge", "inside", "pads", "posts", "pid"}. Without a
        target it answers only with what can be framed. Nothing is saved."""
        d = request.get_json(force=True) or {}
        num = lambda k, what, lo, hi: bim._f(d[k], what, lo, hi) if d.get(k) not in (None, "") else None
        try:
            m = bim.clean(d.get("model"))
            T, before = bim.types_of(m), bim.solve(m, geometry=False)
            can = bimjoist.targets(m, before, T)
            if not d.get("target"):
                return jsonify({"targets": can})
            if d.get("edge") not in ("auto", "walls", "frame", None):
                raise bim.ModelError("Pick what carries the outside edge.")
            p = store.load_project(d["pid"]) if d.get("pid") else None
            was = bim.price(p, bim.lines(m, before)) if p else []
            used, tries = {e["id"] for e in m["els"]}, []
            for way in (False, True) if d.get("across") is None else (bool(d["across"]),):
                r = bimjoist.lay(m, before, T, str(d["target"]), way, num("oc", "The spacing", .5, 40), num("span", "The longest joist", 4, 150), num("reach", "The longest beam", 4, 120),
                                 num("live", "The live load", 1, 1000), num("dead", "The dead load", 0, 1000), d.get("edge") or "auto", d.get("inside"), d.get("pads") is not False, d.get("posts") is not False)
                n = 0
                for e in r["add"]:
                    n += 1
                    while f"y{n}" in used:
                        n += 1
                    e["id"] = f"y{n}"
                gone = set(r["drop"])
                kept = [dict(e) for e in m["els"] if e["id"] not in gone]
                was_type = {e["id"]: e["type"] for e in kept if "type" in e}
                more, grew, pads = bimjoist.stack(kept + r["add"], m["levels"], {**T, **{t["id"]: t for t in r["types"]}})      # columns below carry this floor too
                r["types"] = [*r["types"], *(t for t in more if t["id"] not in {x["id"] for x in r["types"]})]
                r["retype"] = [[e["id"], e["type"]] for e in kept if was_type.get(e["id"], e.get("type")) != e.get("type")]
                r["report"]["stacked"] = [grew, pads]
                new = bim.clean({**m, "types": [*(m.get("types") or []), *r["types"]], "els": [{**{k: v for k, v in e.items() if k != "frame"}, **({"frame": r["frame"]} if r["frame"] else {})} if e["id"] == d["target"] else e for e in kept] + r["add"]})
                rank = r["report"]["lb"] + 10 * r["report"]["feet"]
                if p:
                    now = bim.price(p, bim.lines(new, bim.solve(new, geometry=False)))
                    r["report"]["cost"] = {k: round(sum(x[k] for x in now) - sum(x[k] for x in was), 2) for k in ("total", "hours")}
                    rank = r["report"]["cost"]["total"]
                tries.append((rank, r))
            r = min(tries, key=lambda x: x[0])[1]
            if len(tries) > 1 and p:
                r["report"]["other"] = max(x[1]["report"]["cost"]["total"] for x in tries)
            for e in r["add"]:
                e.pop("id")
        except (bim.ModelError, bimjoist.FrameError) as e:
            return err(str(e))
        except (AttributeError, TypeError, KeyError, StopIteration):
            return err("That could not be laid out.")
        return jsonify({**r, "targets": can})

    @app.post("/api/modeler/flow")
    def bim_flow():
        """New sizes for the drawn runs joined to one of them, by the flow each stretch carries (bimflow.py): {"model", "run", "start":
        [x, y] or null, "rate", "deep", "public", "hazard", "pid"}. Answers with the runs to replace and to add, the airflow of
        each outlet, a report and what it changes in price. Nothing is saved."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            T, before = bim.types_of(m), bim.solve(m, geometry=False)
            r = bimflow.size(m, before, T, str(d.get("run")), bim._pt(d["start"], "The start") if d.get("start") else None, bool(d.get("public")), bim._f(d.get("rate") or 1, "The airflow", .1, 20),
                             bim._f(d.get("deep") or 14, "The deepest duct", 6, 60), table="ordinary" if d.get("hazard") == "ordinary" else "light")
            put, used, n = {e["id"]: e for e in r["put"]}, {e["id"] for e in m["els"]}, 0
            extra = []
            for e in r["add"]:
                n += 1
                while f"y{n}" in used:
                    n += 1
                extra.append({**e, "id": f"y{n}"})
            new = bim.clean({**m, "els": [{**put.get(e["id"], e), **({"cfm": r["cfm"][e["id"]]} if e["id"] in r["cfm"] else {})} for e in m["els"]] + extra})
            after = bim.solve(new, geometry=False)
            p = store.load_project(d["pid"]) if d.get("pid") else None
            if p:
                a, b = (bim.price(p, bim.lines(*x)) for x in ((m, before), (new, after)))
                r["report"]["cost"] = {k: round(sum(x[k] for x in b) - sum(x[k] for x in a), 2) for k in ("total", "hours")}
            pounds = lambda s: sum(x["lb"] for x in s["mep"]["systems"])
            r["report"]["lb"] = [round(pounds(before)), round(pounds(after))]
        except (bim.ModelError, bimflow.FlowError) as e:
            return err(str(e))
        except (AttributeError, TypeError, KeyError):
            return err("Those runs could not be sized.")
        return jsonify(r)

    @app.post("/api/modeler/heads/join")
    def bim_join():
        """The sprinkler pipe of a level joined to a riser at "start", and all of it sized by the heads it feeds (bimflow.gather):
        {"model", "level", "start": [x, y], "hazard", "pid"}. Answers with runs to put in place and to add. Nothing is saved."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            T, before = bim.types_of(m), bim.solve(m, geometry=False)
            at = bim._pt(d.get("start"), "The riser")
            new, pieces = bimflow.gather(m, T, d.get("level"), at)
            joined = bim.clean({**m, "els": m["els"] + [{**e, "id": f"join{i}"} for i, e in enumerate(new)]})
            r = bimflow.size(joined, bim.solve(joined, geometry=False), T, "join0", at, table="ordinary" if d.get("hazard") == "ordinary" else "light")
            put = {e["id"]: e for e in r["put"]}
            whole = [put.get(e["id"], e) for e in joined["els"]] + [{**e, "id": f"more{i}"} for i, e in enumerate(r["add"])]
            after = bim.solve(bim.clean({**m, "els": whole}), geometry=False)
            add = [{k: v for k, v in e.items() if k != "id"} for e in whole if e["id"].startswith(("join", "more")) and e["id"] not in {x["id"] for x in m["els"]}]
            rep = {"pieces": pieces, "heads": r["report"]["outlets"], "sizes": [[n, b] for n, _, b in r["report"]["sizes"] if b]}
            p = store.load_project(d["pid"]) if d.get("pid") else None
            if p:
                a, b = (bim.price(p, bim.lines(*x)) for x in ((m, before), (bim.clean({**m, "els": whole}), after)))
                rep["cost"] = {k: round(sum(x[k] for x in b) - sum(x[k] for x in a), 2) for k in ("total", "hours")}
        except (bim.ModelError, bimflow.FlowError) as e:
            return err(str(e))
        except (AttributeError, TypeError, KeyError):
            return err("That pipe could not be joined.")
        return jsonify({"put": [e for i, e in put.items() if not i.startswith("join")], "add": add, "report": rep})

    def _colors(p, m, s, by, refs):
        """bimcolor.sort() with the opened models that are on screen."""
        out = []
        for rid in refs[:8] if p else []:
            r = _ref(p["id"], str(rid))
            row = next((x for x in _state(p)["refs"] if x["id"] == r["id"]), {})
            out.append((r, row.get("picks") or {}, (m.get("taken") or {}).get(r["id"], [])))
        return bimcolor.sort(m, s, by, out, p)

    @app.post("/api/modeler/colors")
    def bim_colors():
        """Every object's group and color (bimcolor.py): {"model", "by", "pid", "refs": [ids on screen]}. With "png", a picture of
        the 3D view as a data address, and "shown", the objects in it, the answer is a sheet with that picture and its legend."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            s = bim.solve(m, geometry=False)
            p = _load(str(d["pid"])) if d.get("pid") else None
            by = d.get("by") or ""
            c = _colors(p, m, s, by, d.get("refs") or []) if by or not d.get("png") else None
            if not d.get("png"):
                return jsonify(c)
            if c and isinstance(d.get("shown"), list):
                c["groups"] = bimcolor.shown(c, {tuple(k) if isinstance(k, list) else k for k in d["shown"]})
            name = f"{(p or {}).get('info', {}).get('name') or 'Project'}: {m['name']}"
            b = bimsheets.picture_pdf(str(d["png"]), str(d.get("title") or "3D view")[:60], name, c)
        except (bim.ModelError, AttributeError, TypeError, ValueError) as e:
            return err(str(e) if isinstance(e, bim.ModelError) else "The colors could not be worked out.")
        except (KeyError, OSError):
            return err("That opened model is gone.", 404)
        return send_file(io.BytesIO(b), mimetype="application/pdf", as_attachment=True, download_name="view.pdf")

    @app.post("/api/modeler/cut")
    def bim_cut():
        """A section or elevation (bimcut.py): {"model", "id" of its line, "hid": own objects not to show, "pid" and "refs":
        [{"id", "move", "hid"}] for opened models that are on screen, "hide": their kinds not to show, "by": what to color by
        (bimcolor.py), "pdf": true for a sheet}."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            c = next((x for x in m.get("cuts") or [] if x["id"] == d.get("id")), None)
            if not c:
                raise bim.ModelError("That section line is gone.")
            s = bim.solve(m)
            p = _load(str(d["pid"])) if d.get("pid") else None
            by = d.get("by") if d.get("by") in bimcolor.WAYS else None
            bodies, levels, hide = bimcut.own(s, {str(x) for x in d.get("hid") or []}), m["levels"], {str(x) for x in d.get("hide") or []}
            for q in (d.get("refs") or [])[:8] if p else []:
                r, move = _ref(d["pid"], str(q.get("id"))), [bim._f(x, "A move", -1e6, 1e6) for x in (q.get("move") or [0, 0, 0])[:3]]
                path = os.path.join(_folder(d["pid"]), r["id"])
                pos, lin = (np.memmap(f"{path}.{k}", "<f4", "r") for k in ("pos", "lin"))
                bodies += bimcut.opened(r, pos.reshape(-1, 3, 3), lin.reshape(-1, 2, 3), move, [*(m.get("taken") or {}).get(r["id"], []), *(q.get("hid") or [])], hide, bimsheets.PLANTS)
                if not m["els"] and levels is m["levels"]:           # nothing drawn yet: the opened building's own levels
                    levels = [{"name": l["name"], "elev": l["elev"] + move[2]} for l in r["levels"]]
            if by:
                colors = _colors(p, m, s, by, [q.get("id") for q in d.get("refs") or []])
                bimcolor.paint(bodies, colors)
            v = bimcut.view(bodies, c, levels, m["grids"], bim.cut_rooms(m, s), picture=not d.get("pdf") or bool(by))
            if by:
                there = {tuple(k) if isinstance(k, list) else k for k, _ in v["els"]}
                v["groups"] = bimcolor.shown(colors, there)
            if d.get("pdf"):
                bimnotes.tie_cuts(m, s)
                bimsheets.dress(m, s, v, c)
        except (bim.ModelError, AttributeError, TypeError) as e:
            return err(str(e) if isinstance(e, bim.ModelError) else "That view could not be drawn.")
        except (KeyError, OSError, ValueError):
            return err("That opened model is gone.", 404)
        if d.get("pdf"):
            name = f"{(p or {}).get('info', {}).get('name') or 'Project'}: {m['name']}"
            return send_file(io.BytesIO(bimsheets.cut_pdf(c, v, name)), mimetype="application/pdf", as_attachment=True, download_name="section.pdf")
        return jsonify(v)

    @app.post("/api/modeler/lining")
    def bim_lining():
        """The finishes seen from inside the rooms, for walking through (bimlook.lining): {"model"}. Nothing is saved."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            return jsonify({"parts": [{"c": c, "tri": bimgeom.packed(t), "line": bimgeom.packed(l)} for c, t, l in bimlook.lining(m, bim.solve(m, geometry=False), bim.types_of(m))]})
        except bim.ModelError as e:
            return err(str(e))

    @app.post("/api/modeler/part")
    def bim_part():
        """What the selected objects add to the estimate (bim.part): {"model", "pid", "ids"}. Nothing is saved."""
        d = request.get_json(force=True) or {}
        p = _load(str(d.get("pid") or ""))
        if not p:
            return err("Open a project first.")
        try:
            return jsonify(bim.part(p, bim.clean(d.get("model")), d.get("ids") if isinstance(d.get("ids"), list) else []))
        except bim.ModelError as e:
            return err(str(e))
        except (AttributeError, TypeError, KeyError, ValueError, StopIteration):
            return err("That part could not be priced.")

    def _picture(pid, i, data=None):
        """A kept 3D picture of the model: a JPEG beside the project, named by the picture's id. With data it is written."""
        if not bim._ID.match(str(i)):
            return None
        path = store.project_path(pid, "model_pictures", f"{i}.jpg")
        if data is not None:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            return data
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            return None

    @app.post("/api/projects/<pid>/model/picture")
    def bim_picture(pid):
        """Keeps a 3D picture for the sheets: {"id", "jpeg": the picture as a data URL}. Only a JPEG of up to 4 MB is taken."""
        import base64
        import binascii
        d = request.get_json(force=True) or {}
        try:
            p = store.load_project(pid)
        except (OSError, ValueError):
            return jsonify({"error": "That project is not here any more."}), 404
        head, _, body = str(d.get("jpeg") or "").partition(",")
        try:
            data = base64.b64decode(body, validate=True) if head == "data:image/jpeg;base64" else b""
        except (binascii.Error, ValueError):
            data = b""
        if not bim._ID.match(str(d.get("id") or "")) or data[:3] != b"\xff\xd8\xff" or len(data) > 4 * 1024 * 1024:
            return jsonify({"error": "The picture could not be kept. Try again with a smaller window."}), 400
        _picture(p["id"], str(d["id"]), data)
        return jsonify({"ok": True, "bytes": len(data)})

    @app.get("/api/projects/<pid>/model/picture/<i>")
    def bim_picture_get(pid, i):
        data = _picture("".join(c for c in pid if c.isalnum() or c == "-"), i)
        if not data:
            return jsonify({"error": "That picture is not here."}), 404
        return send_file(io.BytesIO(data), mimetype="image/jpeg")

    @app.post("/api/modeler/layouts")
    def bim_layouts():
        """The views that can be put on a sheet by hand (bimpaper.py), with their sizes: {"model"}."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            cuts = m.get("cuts") or []
            s = bim.solve(m, geometry=bool(cuts))
            bimnotes.tie_cuts(m, s)
            seen = {}
            if cuts:
                bodies, rooms = bimcut.own(s), bim.cut_rooms(m, s)
                for c in cuts:
                    v = bimcut.view(bodies, c, m["levels"], m["grids"], rooms, picture=False)
                    if v["els"]:
                        bimsheets.dress(m, s, v, c)
                    seen[c["id"]] = (c, v)
            dets = []
            for x in m.get("details") or []:
                if x.get("cut") and x["cut"] not in seen:
                    continue
                p, _ = bimdetail.size(x, 1, 1)
                w, h = (x["box"][2] - x["box"][0]) * p, (x["box"][3] - x["box"][1]) * p
                dets.append((x, w + bimdetail.LIST + 26, max(h, 60) + 46))
            views = bimpaper.choices(m, s, seen, bimsite.on_site(s, bim.types_of(m)), bimsheets.schedule_tables(m, s, True), dets)
        except (bim.ModelError, AttributeError, TypeError, KeyError, ValueError) as e:
            return err(str(e) if isinstance(e, bim.ModelError) else "The views could not be measured.")
        return jsonify({"views": views, "area": list(bimpaper.AREA), "scales": [[x, n] for x, n in bimsheets.SCALES], "sizes": list(bimpaper.SIZES)})

    @app.post("/api/modeler/details")
    def bim_details():
        """Enlarged details as a PDF: {"model", "ids", "pid", "refs": as for a section}."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            p = _load(str(d["pid"])) if d.get("pid") else None
            beside = []
            for q in (d.get("refs") or [])[:8] if p else []:
                r = _ref(d["pid"], str(q.get("id")))
                path = os.path.join(_folder(d["pid"]), r["id"])
                pos, lin = (np.memmap(f"{path}.{k}", "<f4", "r") for k in ("pos", "lin"))
                beside.append((r, pos.reshape(-1, 3, 3), lin.reshape(-1, 2, 3), [bim._f(x, "A move", -1e6, 1e6) for x in (q.get("move") or [0, 0, 0])[:3]], [*(m.get("taken") or {}).get(r["id"], []), *(q.get("hid") or [])]))
            b = bimsheets.pdf(m, (p or {}).get("info") or {}, "tabloid", {str(i) for i in d.get("ids") or []}, beside)
        except (bim.ModelError, AttributeError, TypeError) as e:
            return err(str(e) if isinstance(e, bim.ModelError) else "Those details could not be drawn.")
        except (KeyError, OSError, ValueError):
            return err("That opened model is gone.", 404)
        return send_file(io.BytesIO(b), mimetype="application/pdf", as_attachment=True, download_name="details.pdf")

    @app.put("/api/projects/<pid>/model")
    def bim_put(pid):
        """Saves the model and answers with everything to draw: {"model": {...}, "have": {id: signature}}."""
        d = request.get_json(force=True) or {}
        try:
            m = bim.clean(d.get("model"))
            bim.settle(m)
        except (bim.ModelError, AttributeError, TypeError) as e:
            return err(str(e))
        sol = _solved(m, d.get("have"))
        with _LOCK:
            p = _load(pid)
            if not p:
                return err("Project not found", 404)
            b = p.setdefault("bim", {})
            b["model"] = m
            new, was = bimretain.reading(m, sol, bim.types_of(m), time.strftime("%Y-%m-%d %H:%M")), b.pop("walls", None)
            if new:                             # the wall window and the wall quote start from these; the time is that of their last change
                b["walls"] = was if was and {**was, "read_at": ""} == json.loads(json.dumps({**new, "read_at": ""})) else new
            store.save_project(p)
        return jsonify({"model": m, "sol": sol, "saved": time.strftime("%H:%M")})

    @app.post("/api/modeler/start")
    def bim_start():
        d = request.get_json(force=True) or {}
        try:
            return jsonify(bim.start_building(d.get("use") or "house", d.get("w") or 40, d.get("d") or 28, d.get("floors") or 1, d.get("fh")))
        except bim.ModelError as e:
            return err(str(e))

    @app.post("/api/projects/<pid>/model/from-sheet")
    def bim_from_sheet(pid):
        """Walls, openings and rooms of a drawing sheet as model objects (not saved: the window adds them to its model)."""
        p = _load(pid)
        d = request.get_json(force=True) or {}
        s = next((s for s in (p or {}).get("sheets") or [] if s["id"] == d.get("sheet")), None)
        if not s:
            return err("Sheet not found", 404)
        try:
            at = []
            return jsonify({"els": bim.from_sheet(s, str(d.get("level") or "L1"), place=at), "at": at})
        except bim.ModelError as e:
            return err(str(e))

    @app.post("/api/projects/<pid>/model/trace")
    def bim_trace(pid):
        """A plan to lay under a level (bimtrace.py): {"sheet": id of a sheet of the project}, or a form with a PDF, PNG or JPG
        "file" and the "page" of a PDF. Answers the picture's id, size and scale; a PDF of several pages with no page chosen
        answers {"pages"}. The window adds it to its model."""
        import base64
        import pymupdf
        p = _load(pid)
        if not p:
            return err("Project not found", 404)
        f = request.files.get("file")
        try:
            if f and f.filename:
                name = os.path.basename(f.filename.replace("\\", "/"))[-80:]
                data = f.read()
                if data[:1024].find(b"%PDF") >= 0:
                    with pymupdf.open("pdf", data) as doc:
                        if doc.needs_pass:
                            return err("That PDF needs a password. Save a copy without one first.")
                        n = doc.page_count
                        want = str(request.form.get("page") or "").strip()
                        if n > 1 and not want:
                            return jsonify({"pages": n, "small": [base64.b64encode(q.get_pixmap(matrix=pymupdf.Matrix(*[190 / max(q.rect.width, q.rect.height, 1)] * 2), alpha=False).tobytes("jpeg", jpg_quality=60)).decode() for q in doc.pages(0, min(n, 60))]})
                        no = int(want) if want.isdigit() else 1
                        if not 1 <= no <= n:
                            return err(f"That PDF has {n} page{'' if n == 1 else 's'}.")
                        jpeg, q, lines, said, turns = bimtrace.page(doc[no - 1])
                        name = os.path.splitext(name)[0] + (f", page {no}" if n > 1 else "")
                else:
                    jpeg, q, lines, said, turns = bimtrace.photo(data)
                    name = os.path.splitext(name)[0]
            else:
                want = (request.get_json(silent=True) or {}).get("sheet")
                s = next((s for s in p.get("sheets") or [] if s["id"] == want), None)
                if not s:
                    return err("Choose a drawing sheet, or a PDF, PNG or JPG file.")
                name = f"{s.get('sheet_no') or ''} {s.get('title') or ''}".strip() or f"Page {s.get('page')}"
                with pymupdf.open(store.project_path(p["id"], "files", p["files"][int(s["id"].split("-")[0]) - 1]["stored"])) as doc:
                    if doc.is_pdf:
                        jpeg, q, lines, said, turns = bimtrace.page(doc[s["page"] - 1], float(s.get("ppf") or 0) or None)
                    else:
                        r = doc[s["page"] - 1].rect
                        jpeg, q, lines, said, turns = bimtrace.photo(doc[s["page"] - 1].get_pixmap(matrix=pymupdf.Matrix(*[bimtrace.LONG / max(r.width, r.height)] * 2), alpha=False).tobytes("png"))
                        if s.get("ppf"):
                            q |= {"k": r.width / q["w"] / float(s["ppf"]), "scaled": True}
        except (OSError, RuntimeError, IndexError, KeyError) as e:
            print("trace:", e)
            return err("That file could not be opened. It may be damaged. Try saving it as a PDF again.")
        except ValueError as e:
            return err(str(e))
        i = "t" + uuid.uuid4().hex[:10]
        _picture(p["id"], i, jpeg)
        with open(store.project_path(p["id"], "model_pictures", f"{i}.json"), "w", encoding="utf-8") as out:
            json.dump({"lines": lines, "names": said, "arcs": turns}, out)
        return jsonify({"id": i, "name": name[:80], **q, "lines": len(lines) // 4})

    @app.get("/api/projects/<pid>/model/trace/<i>")
    def bim_trace_lines(pid, i):
        """The straight lines of a traced plan, for the pointer to catch, and the rooms named on it, in dots of its picture."""
        path = store.project_path("".join(c for c in pid if c.isalnum() or c == "-"), "model_pictures", f"{i}.json") if bim._ID.match(i) else ""
        if not path or not os.path.exists(path):
            return jsonify({"lines": [], "names": []})
        with open(path, encoding="utf-8") as f:
            j = json.load(f)
        return jsonify(j if isinstance(j, dict) else {"lines": j, "names": []})

    # ---------------- opened models
    @app.post("/api/projects/<pid>/model/open")
    def bim_open(pid):
        p = _load(pid)
        if not p:
            return err("Project not found", 404)
        if (JOBS.get(pid) or {}).get("state") == "running":
            return err("Another model is still opening. Wait for it to finish.")
        f = request.files.get("file")
        if not f or not f.filename:
            return err("Choose a .rvt or .ifc file.")
        name = re.sub(r"[^\w .()+-]", "_", os.path.basename(f.filename.replace("\\", "/")))[-120:]
        ext = os.path.splitext(name)[1].lower()
        if ext not in (".rvt", ".ifc", ".ifczip"):
            return err("BidLine opens .rvt, .ifc and .ifczip models. For another format, save the model as IFC in the program that made it.")
        path = os.path.join(_folder(pid), "in-" + uuid.uuid4().hex[:8] + ext)
        f.save(path)
        if ext == ".rvt" and not rvtfile.installed():
            try:
                i = rvtfile.info(path)
            except (ValueError, OSError, StopIteration) as e:
                return err(str(e))
            finally:
                os.remove(path)
            return jsonify({"error": "The .rvt reader is not set up yet.", "need_reader": True, "rvt": i}), 409
        JOBS[pid] = {"state": "running", "step": "Reading the file", "name": name, "at": time.time()}
        threading.Thread(target=_opened, args=(pid, path, name, False), daemon=True).start()
        return jsonify(JOBS[pid])

    @app.get("/api/projects/<pid>/model/open")
    def bim_open_state(pid):
        return jsonify(JOBS.get(pid) or {"state": "none"})

    @app.get("/api/projects/<pid>/model/ref/<rid>")
    def bim_ref(pid, rid):
        try:
            r = _ref(pid, rid)
        except (KeyError, OSError, ValueError):
            return err("That opened model is gone.", 404)
        p = _load(pid)
        row = next((x for x in _state(p or {})["refs"] if x["id"] == rid), {})
        import bimlists
        rows, picks = bim.groups(r, _taken(p, rid)), dict(row.get("picks") or {})
        for g in rows:                          # a pick made before slabs above the ground had a row of their own
            if g.get("was") in picks:
                picks.setdefault(g["key"], picks[g["was"]])
        return jsonify({**r, "groups": rows, "picks": picks, "asks": row.get("lists") or [], "lists": bimlists.ref_tables(r, row.get("lists") or [], _taken(p, rid))})

    @app.put("/api/projects/<pid>/model/ref/<rid>/lists")
    def bim_ref_lists(pid, rid):
        """Keeps an opened file's schedules of your own, {"lists": [...]} (bimlists.ref_clean), and answers them as tables."""
        import bimlists
        try:
            r = _ref(pid, rid)
        except (KeyError, OSError, ValueError):
            return err("That opened model is gone.", 404)
        with _LOCK:
            p = _load(pid)
            row = next((x for x in ((p or {}).get("bim") or {}).get("refs") or [] if x["id"] == rid), None)
            if not row:
                return err("That opened model is gone.", 404)
            row["lists"] = bimlists.ref_clean((request.get_json(force=True) or {}).get("lists"), r)
            if not row["lists"]:
                del row["lists"]
            store.save_project(p)
        asks = row.get("lists") or []
        return jsonify({"asks": asks, "lists": bimlists.ref_tables(r, asks, _taken(p, rid))})

    @app.get("/api/projects/<pid>/model/ref/<rid>/groups")
    def bim_ref_groups(pid, rid):
        try:
            import bimlists
            p = _load(pid)
            row = next((x for x in _state(p or {})["refs"] if x["id"] == rid), {})
            return jsonify({"groups": bim.groups(_ref(pid, rid), _taken(p, rid)), "lists": bimlists.ref_tables(_ref(pid, rid), row.get("lists") or [], _taken(p, rid))})
        except (KeyError, OSError, ValueError):
            return err("That opened model is gone.", 404)

    @app.get("/api/projects/<pid>/model/ref/<rid>.<part>")
    def bim_ref_data(pid, rid, part):
        if not _RID.match(rid) or part not in ("pos", "lin"):
            return err("Not found", 404)
        path = os.path.join(_folder(pid), f"{rid}.{part}")
        if not os.path.exists(path):
            return err("Not found", 404)
        return send_file(path, mimetype="application/octet-stream")

    @app.get("/api/projects/<pid>/model/ref/<rid>/plan")
    def bim_ref_plan(pid, rid):
        """The opened building cut at ?z= feet, as lines to draw under the plan and snap to."""
        try:
            r = _ref(pid, rid)
            z = float(request.args.get("z") or 4)
        except (KeyError, OSError, ValueError):
            return err("That opened model is gone.", 404)
        pos = np.memmap(os.path.join(_folder(pid), rid + ".pos"), "<f4", "r").reshape(-1, 3, 3)
        cut = bimsheets.plan_lines(r, pos, z, _taken(_load(pid), rid))
        return jsonify({"z": z, "lines": {k: bimgeom.packed(v[:80000].reshape(-1).tolist()) for k, v in cut.items()}})

    @app.post("/api/projects/<pid>/model/ref/<rid>/adopt")
    def bim_ref_adopt(pid, rid):
        """The walls, glass walls, floors and roofs of an opened building, with its doors, windows and rooms, added to the model as editable objects. Not saved:
        the window shows what it would do, and keeps the result only when the person says so."""
        d = request.get_json(force=True) or {}
        try:
            r = _ref(pid, rid)
            pos = np.fromfile(os.path.join(_folder(pid), rid + ".pos"), "<f4").reshape(-1, 3, 3)
        except (KeyError, OSError, ValueError):
            return err("That opened model is gone.", 404)
        row = next((x for x in _state(_load(pid) or {})["refs"] if x["id"] == rid), {})
        only = d.get("only")
        try:
            move = [float(x) for x in (d.get("move") or [0, 0, 0])[:3]]
            parts = [x for x in bimadopt.PARTS if x in d["parts"]] if isinstance(d.get("parts"), list) else bimadopt.PARTS
            out = bimadopt.adopt(r, pos, bim.clean(d.get("model")), move, None if only is None else {int(i) for i in only}, row.get("picks") or {}, parts)
        except (bim.ModelError, AttributeError, TypeError, ValueError) as e:
            return err(str(e))
        return jsonify(out)

    @app.get("/api/projects/<pid>/model/ref/<rid>/export.ifc")
    def bim_ref_ifc(pid, rid):
        path = os.path.join(_folder(pid), f"{rid}.ifc.gz")
        if not _RID.match(rid) or not os.path.exists(path):
            return err("This model was opened from an IFC file, so there is nothing to convert.", 404)
        r = _ref(pid, rid)

        def body():
            with gzip.open(path, "rb") as f:
                while True:
                    b = f.read(1 << 20)
                    if not b:
                        return
                    yield b
        nm = re.sub(r'[^\w .()-]', "_", r["name"])
        return Response(body(), mimetype="application/x-step", headers={"Content-Disposition": f'attachment; filename="{nm}.ifc"'})

    @app.delete("/api/projects/<pid>/model/ref/<rid>")
    def bim_ref_delete(pid, rid):
        if not _RID.match(rid):
            return err("Not found", 404)
        import engine
        with _LOCK:
            p = _load(pid)
            if not p:
                return err("Project not found", 404)
            st = p.setdefault("bim", {})
            st["refs"] = [x for x in st.get("refs") or [] if x["id"] != rid]
            if (p.get("bim_sent") or {}).pop(rid, None):
                p["takeoff"] = [x for x in p.get("takeoff") or [] if x.get("bim") != rid]
                engine.compute(p)
            store.save_project(p)
        _REFS.pop((pid, rid), None)
        for f in os.listdir(_folder(pid)):
            if f.startswith(rid + "."):
                os.remove(os.path.join(_folder(pid), f))
        return jsonify(_state(p))

    # ---------------- the estimate
    def _rows(p, tag, picks=None):
        if tag == "model":
            m = _state(p)["model"]
            m = bim.base(m) if m else m          # objects of alternates that add to the bid are not in the base bid
            return bim.lines(m, bim.solve(m, geometry=False)) if m else []
        return bim.ref_lines(_ref(p["id"], tag), picks if picks is not None else next((x.get("picks") or {} for x in _state(p)["refs"] if x["id"] == tag), {}), skip=_taken(p, tag))

    def _alts(p, engine):
        """The model's alternates at the project's selling price, kept with the estimate: p["bim_alts"] = {"print", "rows":
        [{"desc", "amount"}]}. Each is the project priced with its objects less the project priced without them, markups and all."""
        import copy
        m = _state(p)["model"]
        p.pop("bim_alts", None)
        if not m or not m.get("alts"):
            return
        others = [x for x in p.get("takeoff") or [] if x.get("bim") != "model"]

        def total(v):
            q = copy.deepcopy(p)
            q["takeoff"] = copy.deepcopy(others) + bim.takeoff_lines(bim.lines(v, bim.solve(v, geometry=False)))
            engine.compute(q)
            return float(q["totals"]["total"])
        rows = []
        for a in m["alts"]:
            try:
                w, wo = bim.alt_models(m, a)
                d = total(w) - total(wo)
            except (bim.ModelError, KeyError, TypeError, ValueError):
                continue
            rows.append({"id": a["id"], "desc": a["name"], "amount": round(d if a["kind"] == "add" else -d, 2)})
        p["bim_alts"] = {"print": bool(m.get("alts_print")), "rows": rows}

    def _floors(p, tag):
        """The floors and rooms Finish the estimate starts from. An opened file can name rooms that did not close in the editable copy."""
        m = _state(p)["model"]
        if tag != "model":
            return bim.ref_storeys(_ref(p["id"], tag), np.fromfile(os.path.join(_folder(p["id"]), tag + ".pos"), "<f4").reshape(-1, 3, 3))
        if bim.phased(m):
            return bim.touched(m, bim.solve(m, geometry=False))
        best = bim.storeys(m, bim.solve(m, geometry=False))
        for rid in m.get("taken") or {}:
            try:
                r = bim.ref_storeys(_ref(p["id"], rid))
            except (KeyError, OSError):
                continue
            if sum(len(x["rooms"]) for x in r) > sum(len(x["rooms"]) for x in best):
                at = {x["name"]: x for x in best}
                best = [{**x, "edge": at.get(x["name"], {}).get("edge") or x["edge"]} for x in r]
        return best

    @app.get("/api/projects/<pid>/model/estimate/<tag>")
    def bim_estimate(pid, tag):
        p = _load(pid)
        if not p:
            return err("Project not found", 404)
        try:
            rows = bim.price(p, _rows(p, tag))
        except (KeyError, OSError):
            return err("That opened model is gone.", 404)
        m = _state(p)["model"] if tag == "model" else None
        try:
            alts = bim.alternates(p, m) if m and m.get("alts") else []
        except (bim.ModelError, KeyError, TypeError, ValueError):
            alts = []
        try:
            s = bim.solve(m, geometry=False) if m and rows and any(e["kind"] == "room" for e in m["els"]) else None
            lit = bim.shut(m, s) + bim.unlit(m, s) if s else []
        except (bim.ModelError, KeyError, TypeError, ValueError):
            lit = []
        held = {x["id"]: x.get("raw_qty", x.get("qty")) or 0 for x in p.get("takeoff") or [] if x.get("bim") == tag}      # what the project holds from the last send
        now = {r["id"]: r.get("qty") or 0 for r in rows}
        differ = sum(1 for i in set(held) | set(now) if i not in held or i not in now or abs(held[i] - now[i]) > .005) if (p.get("bim_sent") or {}).get(tag) else 0
        return jsonify({"rows": rows, "total": round(sum(r["total"] for r in rows), 2), "hours": round(sum(r["hours"] for r in rows), 1), "sent": (p.get("bim_sent") or {}).get(tag), "differ": differ,
                        "alts": alts, "alts_print": bool(m and m.get("alts_print")), "alts_sent": (p.get("bim_alts") or {}).get("rows") or [],
                        "missing": bim.missing(m, rows) + lit if tag == "model" and rows else []})

    @app.put("/api/projects/<pid>/model/picks/<rid>")
    def bim_picks(pid, rid):
        """Which price line each type of an opened model uses: {group key: [assembly, measure, factor] or null}."""
        d = (request.get_json(force=True) or {}).get("picks") or {}
        out = {}
        for k, v in list(d.items())[:5000]:
            if not re.match(r"^[0-9a-f]{10}$", str(k)):
                continue
            if v is None:
                out[k] = None
            elif isinstance(v, list) and len(v) == 3 and isinstance(v[0], str) and v[1] in ("count", "length", "area", "area_gross", "volume", "skin", "risers") and isinstance(v[2], (int, float)) and 0 < v[2] < 1e5:
                out[k] = v
        with _LOCK:
            p = _load(pid)
            row = next((x for x in _state(p or {})["refs"] if x["id"] == rid), None)
            if not row:
                return err("That opened model is gone.", 404)
            row["picks"] = out
            store.save_project(p)
        return jsonify({"ok": True})

    @app.post("/api/projects/<pid>/model/send/<tag>")
    def bim_send(pid, tag):
        import engine
        with _LOCK:
            p = _load(pid)
            if not p:
                return err("Project not found", 404)
            try:
                rows = _rows(p, tag)
            except (KeyError, OSError):
                return err("That opened model is gone.", 404)
            if not rows:
                return err("There is nothing to send yet: no object has a price line.")
            E = _state(p)["model"]["els"] if tag == "model" else _ref(pid, tag)["els"]
            bim.apply(p, rows, tag, _floors(p, tag), sum(1 for e in E if e["kind"].lower() == "window" and not e.get("phase")),
                      tag == "model" and bim.phased(_state(p)["model"]), "house" if tag == "model" and bim.home(_state(p)["model"]) else "")
            engine.compute(p)
            if tag == "model":
                _alts(p, engine)
            store.save_project(p)
        return jsonify({"sent": p["bim_sent"], "lines": len(rows), "total": p["totals"]["total"]})

    @app.delete("/api/projects/<pid>/model/send/<tag>")
    def bim_unsend(pid, tag):
        import engine
        with _LOCK:
            p = _load(pid)
            if not p:
                return err("Project not found", 404)
            n = len(p.get("takeoff") or [])
            p["takeoff"] = [x for x in p.get("takeoff") or [] if x.get("bim") != tag]
            (p.get("bim_sent") or {}).pop(tag, None)
            if tag == "model":
                p.pop("bim_alts", None)
            engine.compute(p)
            store.save_project(p)
        return jsonify({"sent": p.get("bim_sent") or {}, "removed": n - len(p["takeoff"])})

    # ---------------- files
    def _model(pid):
        p = _load(pid)
        m = _state(p or {})["model"]
        return p, m

    def _name(m, ext):
        return re.sub(r'[^\w .()-]', "_", m["name"]).strip() + ext

    @app.get("/api/projects/<pid>/model/export.ifc")
    def bim_ifc(pid):
        p, m = _model(pid)
        if not m:
            return err("Draw something first.", 404)
        text = bimifc.write(m, bim.solve(m), bim.types_of(m), bim.marks(m), dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
        return send_file(io.BytesIO(text.encode()), mimetype="application/x-step", as_attachment=True, download_name=_name(m, ".ifc"))

    @app.get("/api/projects/<pid>/model/sheets.pdf")
    def bim_pdf(pid):
        p, m = _model(pid)
        if not m:
            return err("Draw something first.", 404)
        return send_file(io.BytesIO(bimsheets.pdf(m, p["info"], request.args.get("size") or "tabloid", picture=lambda i: _picture(p["id"], i))), mimetype="application/pdf", download_name=_name(m, " plans.pdf"), as_attachment=request.args.get("dl") == "1")

    @app.get("/api/projects/<pid>/model/schedules.xlsx")
    def bim_xlsx(pid):
        p, m = _model(pid)
        if not m:
            return err("Draw something first.", 404)
        return send_file(io.BytesIO(bimsheets.xlsx(m)), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name=_name(m, " schedules.xlsx"))

    @app.get("/api/projects/<pid>/model/ref/<rid>/schedules.xlsx")
    def bim_ref_xlsx(pid, rid):
        try:
            r = _ref(pid, rid)
        except (KeyError, OSError, ValueError):
            return err("That opened model is gone.", 404)
        import bimlists
        p = _load(pid)
        row = next((x for x in _state(p or {})["refs"] if x["id"] == rid), {})
        own = [(t["title"], t["head"], [x["cells"] for x in t["rows"]] + [t["total"]]) for t in bimlists.ref_tables(r, row.get("lists") or [], _taken(p, rid))]
        return send_file(io.BytesIO(bimsheets.ref_xlsx(r, own)), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name=re.sub(r'[^\w .()-]', "_", r["name"]) + " objects.xlsx")

    @app.get("/api/projects/<pid>/model/ref/<rid>/plans.pdf")
    def bim_ref_pdf(pid, rid):
        """The opened building's floor plans, cut 4 ft above each level, as PDF sheets to scale."""
        try:
            r = _ref(pid, rid)
        except (KeyError, OSError, ValueError):
            return err("That opened model is gone.", 404)
        pos = np.fromfile(os.path.join(_folder(pid), rid + ".pos"), "<f4").reshape(-1, 3, 3)
        own = ((_load(pid) or {}).get("bim") or {}).get("model")
        try:
            move = [float(x) for x in (request.args.get("move") or "0,0,0").split(",")]
            move = move if len(move) == 3 and all(abs(x) < 1e7 for x in move) else [0, 0, 0]
        except ValueError:
            move = [0, 0, 0]
        return send_file(io.BytesIO(bimsheets.ref_pdf(r, pos, request.args.get("size") or "tabloid", bim.clean(own) if own else None, move)), mimetype="application/pdf", download_name=re.sub(r'[^\w .()-]', "_", r["name"]) + " plans.pdf", as_attachment=request.args.get("dl") == "1")
