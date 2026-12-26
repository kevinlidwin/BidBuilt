"""Bidline Offline local server. Runs on http://127.0.0.1:8765 and is reachable only from this computer."""
import csv, io, json, os, re, statistics, sys, threading, time, uuid, webbrowser
import requests
from flask import Flask, Response, jsonify, redirect, request, send_file, send_from_directory
import agentserver, billing, bimretain, bimserver, biditems, clientpack_routes, schedules_routes, controls, devfinance, devmodel, docqa, docexport, docintel, drawserver, engine, export, finmodules, forecast, framing, gc_tools, geometry, knowledge, labor, learnlab, measure, ml, names, planfix_routes, plansources, readers, scope, sourcezip, speech, store, tradebid_routes, trades, ufgs, vision, wallquote_routes, walls, workbench

# Windows reads file types from the registry, where .js can be text/plain: the model windows load JavaScript files,
# which browsers refuse under the wrong type, so name the types here.
import mimetypes
for _ext, _mt in ((".js", "text/javascript"), (".mjs", "text/javascript"), (".css", "text/css"), (".wasm", "application/wasm"),
                  (".json", "application/json"), (".svg", "image/svg+xml"), (".ico", "image/x-icon"), (".bcmap", "application/octet-stream"),
                  (".pfb", "application/octet-stream"), (".ttf", "font/ttf"), (".woff2", "font/woff2")):
    mimetypes.add_type(_mt, _ext)
app = Flask(__name__, static_folder=store.STATIC_DIR)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024   # 1 GB uploads (large plan sets)
app.register_blueprint(tradebid_routes.bp)               # single-trade bids for subcontractors
app.register_blueprint(schedules_routes.bp)              # door, window, finish and fixture schedules
app.register_blueprint(clientpack_routes.bp)             # structural quantities, marked plans, client package
app.register_blueprint(wallquote_routes.bp)              # wall quotes priced with your own rates
app.register_blueprint(planfix_routes.bp)                # Fix the walls: your corrections on the plans

def err(msg, code=400):
    return jsonify({"error": msg}), code

@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")

# ---------------- status & settings ----------------
@app.get("/api/status")
def status():
    st = store.get_settings()
    o = vision.status(st["ollama_url"])
    has_model = any(m.split(":")[0] == st["vision_model"].split(":")[0] for m in o["models"])
    return jsonify({"ollama": o, "vision_model": st["vision_model"], "vision_ready": o["ok"] and has_model,
                    "ml": ml.model_info(), "settings": st})

@app.get("/api/kinds")
def kinds():
    """Project types offered for new projects, grouped by build (geotechnical & site, data center; retail fit-out only when
    store.SHOW_RETAIL is on), and every label."""
    return jsonify({"offered": list(store.kinds_offered().items()), "labels": store.all_kind_labels(),
                    "geo": list(store.GEO_KINDS), "dc": list(store.DC_KINDS), "gc": list(store.GC_KINDS), "framing": list(store.FRAMING_KINDS), "store": list(store.STORE_KINDS), "show_retail": store.SHOW_RETAIL,
                    "builds": [{"key": k, "label": l, "kinds": ks} for k, l, ks in store.builds_offered()]})

@app.put("/api/settings")
def put_settings():
    return jsonify(store.put_settings(request.get_json(force=True) or {}))

@app.get("/api/catalog")
def catalog():
    return jsonify({"assemblies": list(engine.assemblies().values()), "scales": list(geometry.SCALE_CHOICES)})

# ---------------- labor rates (crews x wages; prevailing-wage determinations) ----------------
@app.get("/api/labor")
def labor_get():
    d = labor.data()
    A = engine.assemblies()
    asm = [{"code": c, "desc": A[c]["desc"], "unit": A[c]["unit"], "reference": A[c]["labor"], **v}
           for c, v in d["assemblies"].items() if c in A]
    s = labor.settings()
    return jsonify({"crafts": labor.crafts(), "open_shop_burden": s["open_shop_burden"], "statutory_burden": s["statutory_burden"],
                    "notes": {"open_shop_burden": d["open_shop_burden_note"], "statutory_burden": d["statutory_burden_note"]},
                    "reference": d["reference"], "determinations": labor.determinations(), "assemblies": asm,
                    "union_multiplier": ml.regions()["union_labor_multiplier"], "states": labor.STATES})


@app.put("/api/labor/settings")
def labor_settings():
    try:
        labor.put_settings(request.get_json(force=True) or {})
    except (TypeError, ValueError) as e:
        return err(str(e))
    return labor_get()


@app.post("/api/labor/determinations/import")
def labor_import():
    body = request.get_json(silent=True) or {}
    text = body.get("text") or ""
    f = request.files.get("file")
    if f:
        text = f.read().decode("utf-8", "replace")
    if len(text) > 2_000_000:
        return err("That text is too long for one wage determination.")
    try:
        w = labor.import_wd(text, body.get("counties") or request.form.get("counties"))
    except ValueError as e:
        return err(str(e))
    return jsonify(w)


@app.put("/api/labor/determinations/<wid>")
def labor_edit(wid):
    body = request.get_json(force=True) or {}
    try:
        return jsonify(labor.edit_wd(wid, body.get("counties"), body.get("picks")))
    except KeyError:
        return err("Wage determination not found", 404)
    except (TypeError, ValueError) as e:
        return err(str(e))


@app.delete("/api/labor/determinations/<wid>")
def labor_delete(wid):
    try:
        labor.delete_wd(wid)
    except KeyError:
        return err("Only an imported determination can be deleted, and this one was not found.", 404)
    return jsonify({"ok": True})


@app.get("/api/projects/<pid>/labor")
def project_labor(pid):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    if p.get("takeoff"):
        engine.compute(p)
        store.save_project(p)
        return jsonify(p["labor"])
    reg = ml.regions()
    lab_f = reg["states"].get((p["info"].get("state") or "US").upper()[:2], [1.0, 1.0])[1]
    return jsonify(labor.Pricer(p["info"], lab_f, reg["union_labor_multiplier"]).summary())

# ---------------- projects ----------------
@app.get("/api/projects")
def projects():
    return jsonify(store.list_projects())

@app.post("/api/projects")
def create_project():
    return jsonify(store.new_project(request.get_json(force=True) or {}))

@app.get("/api/projects/<pid>")
def get_project(pid):
    try:
        return jsonify(store.load_project(pid))
    except FileNotFoundError:
        return err("Project not found", 404)

@app.delete("/api/projects/<pid>")
def delete_project(pid):
    import shutil
    shutil.rmtree(store.project_path(pid), ignore_errors=True)
    return jsonify({"ok": True})

@app.put("/api/projects/<pid>/info")
def put_info(pid):
    p = store.load_project(pid)
    upd = request.get_json(force=True) or {}
    if "kind" in upd and upd["kind"] not in store.kinds_offered() and upd["kind"] != p["info"].get("kind"):
        upd.pop("kind")   # retail is not offered while it is hidden; an existing retail project keeps its type
    old_h = float(p["info"].get("wall_height") or 12)
    before = dict(p["info"])
    p["info"].update(upd)
    if "start_date" in upd and str(upd["start_date"] or "")[:10] != str(before.get("start_date") or "")[:10]:
        p["info"]["start_set"] = True       # from now on a passed order-by date is late (engine.start_guessed)
    store.follow_location(p["info"], upd, before)
    new_h = float(p["info"].get("wall_height") or 12)
    if new_h > 0 and abs(new_h - old_h) > 1e-9:
        p["info"]["height_set"] = True      # a height you typed is not replaced by one read from the drawings
        for t in p["takeoff"]:   # partitions measured as LF x height: rescale to the new height
            if t["method"] == "geometry":
                t["qty"] = round(float(t["qty"]) * new_h / old_h, 2)
                t["raw_qty"] = round(float(t.get("raw_qty") or 0) * new_h / old_h, 2)
        if p.get("board_out"):   # the openings left out of the board went with it (openings.py)
            p["board_out"] = round(p["board_out"] * new_h / old_h, 1)
    if p["takeoff"]:
        if "price_existing" in upd and bool(upd["price_existing"]) != bool(before.get("price_existing")):
            p["takeoff"] = engine.build_takeoff(p)      # the walls that are there already go in or out of the price
        engine.compute(p)
    store.save_project(p)
    return jsonify(p)

@app.get("/api/projects/<pid>/surety")
def get_surety(pid):
    """How sure the wall quantities are, with the reasons in words; {} when no walls were priced from plans."""
    import surety
    p = store.load_project(pid)
    return jsonify((surety.judge(p) if finish_applies(p) else None) or {})


def finish_applies(p):
    import finish
    return finish.applies(p)


UPLOAD_EXT = (".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff")
ZIP_HINT = "If it came out of a .zip, extract the zip first (right-click it, Extract All) and add the file from the extracted folder."


def unreadable(path, ext):
    """Why a saved upload cannot be read, or None when it opens and has pages."""
    if os.path.getsize(path) == 0:
        return "it arrived empty (0 bytes). " + ZIP_HINT
    try:
        import pymupdf
        with pymupdf.open(path) as d:
            if d.needs_pass:
                return "it is password-protected. Save an unprotected copy and add that"
            if d.page_count < 1:
                return "it has no pages"
    except Exception:
        return f"it could not be opened: the file is damaged or is not really a {ext[1:].upper()}. " + ZIP_HINT
    return None


@app.post("/api/projects/<pid>/files")
def upload(pid):
    """Adds drawings to a project. Each file is checked: not empty, opens, has pages, and is not already in the project
    (same content). Returns {files, added, rejected: [{name, why}]} so the page can say what happened to each one."""
    p = store.load_project(pid)
    have = {}
    for f in p["files"]:
        if not f.get("sha1"):
            try:
                f["sha1"] = engine.file_sha1(store.project_path(pid, "files", f["stored"]))
            except OSError:
                continue
        have[f["sha1"]] = f["name"]
    added, rejected = [], []
    set_label = (request.form.get("set") or "").strip()[:40]
    for f in request.files.getlist("files"):
        name = os.path.basename((f.filename or "").replace("\\", "/")) or "file"
        ext = os.path.splitext(name)[1].lower()
        if ext not in UPLOAD_EXT:
            rejected.append({"name": name, "why": "it is a .zip file. Extract it first (right-click it, Extract All) and add the PDFs inside"
                             if ext == ".zip" else f"Bidline reads PDF, PNG, JPG and TIFF files, not {ext or 'files without an extension'}"})
            continue
        stored = uuid.uuid4().hex[:10] + ext
        path = store.project_path(pid, "files", stored)
        f.save(path)
        why = unreadable(path, ext)
        digest = None if why else engine.file_sha1(path)
        if digest and digest in have:
            why = f"it is the same file as {have[digest]}, which is already in this project"
        if why:
            try:
                os.remove(path)
            except OSError:
                pass
            rejected.append({"name": name, "why": why})
            continue
        have[digest] = name
        p["files"].append({"name": name, "stored": stored, "size": os.path.getsize(path), "sha1": digest,
                           "set": set_label if set_label and set_label != "auto" else docintel.guess_set(name),
                           "added": time.strftime("%Y-%m-%d %H:%M")})
        added.append(name)
    store.save_project(p)
    return jsonify({"files": p["files"], "added": added, "rejected": rejected})

# ---------------- About & licenses: Bidline is free software (GNU AGPL v3 or later); its source goes with it ----------------
LICENSE_DOCS = ("LICENSE.txt", "NOTICE.txt", "THIRD-PARTY-NOTICES.txt")
_SRC_CACHE = {}


def _source_files():
    """The source downloads: Bidline's own (made from this folder when it runs from source, else the copy the .exe
    build put in source/) and the zips in source/."""
    sdir = os.path.join(store.ROOT, "source")
    have = sorted(f for f in (os.listdir(sdir) if os.path.isdir(sdir) else []) if f.lower().endswith(".zip"))
    out = []
    if not getattr(sys, "frozen", False) or sourcezip.NAME in have:
        out.append({"name": sourcezip.NAME, "what": "Bidline itself: the server, every page and the packaging scripts", "size": None})
    what = {"bidline-model-builders-source.zip": "The workbook compiler and the builders of the data center, contractor, project controls and retail store models",
            "takeoff-workbench-source.zip": "The Takeoff Workbench: its modules, build script, tests, the trainer of its wall model and its agent server"}
    for f in have:
        if f == sourcezip.NAME:
            continue
        out.append({"name": f, "what": next((v for k, v in what.items() if f.startswith(k)), "Source code"),
                    "size": os.path.getsize(os.path.join(sdir, f))})
    return out


@app.get("/api/about")
def about_info():
    return jsonify({"license": "GNU AGPL v3 or later", "copyright": "Copyright (C) 2026 Bidline",
                    "docs": [d for d in LICENSE_DOCS if os.path.exists(os.path.join(store.ROOT, d))],
                    "source": _source_files()})


@app.get("/about/<name>")
def about_doc(name):
    if name not in LICENSE_DOCS or not os.path.exists(os.path.join(store.ROOT, name)):
        return err("No such file", 404)
    return send_file(os.path.join(store.ROOT, name), mimetype="text/plain; charset=utf-8")


@app.get("/source/<name>")
def source_download(name):
    sdir = os.path.join(store.ROOT, "source")
    if name == sourcezip.NAME and not getattr(sys, "frozen", False):
        key = "own"
        if key not in _SRC_CACHE or time.time() - _SRC_CACHE[key][0] > 60:
            _SRC_CACHE[key] = (time.time(), sourcezip.build(store.ROOT, store.USER_DIR))
        return send_file(io.BytesIO(_SRC_CACHE[key][1]), mimetype="application/zip", as_attachment=True, download_name=name)
    if not any(f["name"] == name for f in _source_files()) or not os.path.isfile(os.path.join(sdir, name)):
        return err("No such file", 404)
    return send_from_directory(sdir, name, as_attachment=True)


# ---------------- Knowledge library: the methods, formulas and conventions every model reads (knowledge.py) ----------------
def _kl(fn, *a, **kw):
    try:
        return jsonify(fn(*a, **kw))
    except KeyError as e:
        return err(f"Not in the library: {e}", 404)
    except ValueError as e:
        return err(str(e))


# ---------------------------------------------------------------- UFGS / UMRL library (ufgs.py)
def _ufgs_ready():
    if not ufgs.available():
        return jsonify({"error": "The UFGS library is not installed (app/data/ufgs is missing)."}), 404
    return None


@app.get("/api/ufgs")
def ufgs_overview():
    return _ufgs_ready() or jsonify({"meta": ufgs.meta(), "divisions": ufgs.divisions(), "changes": ufgs.changes()})


@app.get("/api/ufgs/search")
def ufgs_search():
    a = request.args
    q = a.get("q", "")
    out = {"sections": ufgs.search(q, limit=min(int(a.get("limit", 40) or 40), 200))}
    if a.get("text") in ("1", "true"):
        out["articles"] = ufgs.search_text(q, limit=40)
    return _ufgs_ready() or jsonify(out)


@app.get("/api/ufgs/section/<path:num>")
def ufgs_section(num):
    bad = _ufgs_ready()
    if bad:
        return bad
    s = ufgs.section(num, text=request.args.get("text", "1") != "0")
    return jsonify(s) if s else (jsonify({"error": f"No UFGS section {num}"}), 404)


@app.get("/api/ufgs/umrl")
def ufgs_umrl():
    return _ufgs_ready() or jsonify(ufgs.umrl_search(request.args.get("q", ""), limit=min(int(request.args.get("limit", 60) or 60), 300)))


@app.post("/api/ufgs/standards")
def ufgs_standards():
    """The publications the UMRL lists that a pasted text cites."""
    return _ufgs_ready() or jsonify(ufgs.find_standards((request.get_json(silent=True) or {}).get("text", "")))


@app.get("/api/plan-sources")
def plan_sources_list():
    """The user's directory of public plan sources (plansources.py): search and filters, with each entry's use limits."""
    if not plansources.available():
        return jsonify({"error": "The plan sources directory is not installed (app/data/plan_sources.json)."}), 404
    a = request.args
    st = a.get("starter", "")
    recs = plansources.search(q=a.get("q", ""), group=a.get("group", ""), discipline=a.get("discipline", ""),
                              clearance_code=a.get("clearance", ""), evidence=a.get("evidence", ""), region=a.get("region", ""),
                              starter=True if st in ("1", "true") else False if st in ("0", "false") else None,
                              limit=min(int(a.get("limit", 200) or 200), 500))
    return jsonify({"meta": plansources.meta(), "facets": plansources.facets(), "records": recs})


@app.get("/api/plan-sources/<sid>")
def plan_source(sid):
    if not plansources.available():
        return jsonify({"error": "The plan sources directory is not installed (app/data/plan_sources.json)."}), 404
    r = plansources.get(sid)
    return jsonify(r) if r else (jsonify({"error": f"No plan source {sid}"}), 404)


@app.get("/api/knowledge")
def kl_overview():
    return _kl(knowledge.overview)


@app.get("/api/knowledge/search")
def kl_search():
    a = request.args
    return _kl(knowledge.search, q=a.get("q", ""), category=a.get("category", ""), app=a.get("app", ""), module=a.get("module", ""),
               division=a.get("division", ""), status=a.get("status", ""), limit=min(int(a.get("limit", 200) or 200), 1000),
               use=a.get("use", ""))


@app.get("/api/plan-collection")
def plan_collection():
    """The plan sets BidLine was tested on, against the collection rules: teams, shares and the groups kept apart."""
    import plancollection
    return jsonify(plancollection.report())


@app.get("/api/knowledge/ask")
def kl_ask():
    """A question to the library: the sentences of its notes that answer, each note with its sources (lookup.py)."""
    import lookup
    try:
        return jsonify(lookup.ask(request.args.get("q", "")))
    except ValueError as e:
        return err(str(e))


@app.get("/api/knowledge/uses")
def kl_uses():
    """The library by usage area: the records and the sources behind each area of Bidline's work."""
    return _kl(knowledge.usage_map)


@app.get("/api/knowledge/for/<appkey>/<int:module>")
def kl_for(appkey, module):
    return _kl(knowledge.for_module, appkey, module, screen=request.args.get("screen", ""))


@app.get("/api/knowledge/records/<kid>")
def kl_record(kid):
    r = knowledge.record(kid)
    return jsonify(r) if r else err("Not in the library", 404)


@app.post("/api/knowledge/records")
def kl_add():
    d = request.get_json(force=True) or {}
    d.pop("knowledge_id", None)
    return _kl(knowledge.save_record, d, str(d.get("who", "")))


@app.put("/api/knowledge/records/<kid>")
def kl_edit(kid):
    d = request.get_json(force=True) or {}
    if not knowledge.record(kid):
        return err("Not in the library", 404)
    d["knowledge_id"] = kid
    return _kl(knowledge.save_record, d, str(d.get("who", "")))


@app.put("/api/knowledge/records/<kid>/status")
def kl_status(kid):
    d = request.get_json(force=True) or {}
    return _kl(knowledge.set_status, kid, str(d.get("status", "")), str(d.get("reviewer", "")), str(d.get("note", "")))


@app.post("/api/knowledge/records/<kid>/evaluate")
def kl_evaluate(kid):
    r = knowledge.record(kid)
    if not r or not r.get("expr"):
        return err("This record has no formula to calculate", 404)
    vals = (request.get_json(force=True) or {}).get("inputs") or {}
    try:
        return jsonify({"value": knowledge.evaluate(r["expr"], {k: float(v) for k, v in vals.items() if str(v).strip() != ""})})
    except (ValueError, TypeError, ZeroDivisionError, OverflowError) as e:
        return err(f"Could not calculate: {e}")


@app.get("/api/knowledge/tables/<name>")
def kl_table(name):
    a = request.args
    return _kl(knowledge.table, name, q=a.get("q", ""), limit=min(int(a.get("limit", 500) or 500), 5000), offset=int(a.get("offset", 0) or 0))


@app.put("/api/knowledge/sources/<sid>/license")
def kl_license(sid):
    d = request.get_json(force=True) or {}
    knowledge.set_source_license(sid, str(d.get("license", "")), str(d.get("note", "")))
    return jsonify({"ok": True})


@app.get("/api/knowledge/validate")
def kl_validate():
    return _kl(knowledge.validate)


# ---------------- Development finance: a monthly development, loan and partnership model (devfinance.py) ----------------
@app.get("/api/devfinance/case")
def df_case():
    """The assumptions of the built-in example (the finance kit's invented retail deal) and its scenario table."""
    return jsonify({"assumptions": devfinance.KIT_RETAIL_CASE, "scenarios": devfinance.KIT_SCENARIOS})


@app.post("/api/devfinance/model")
def df_model():
    """Run the model: {"assumptions": {name: value, ...}} changes the example's inputs; "rows": false leaves out the ledger."""
    d = request.get_json(silent=True) or {}
    try:
        summary, rows = devfinance.development_model(devfinance.case(d.get("assumptions") or {}))
    except KeyError as e:
        return err(f"Unknown assumption: {e}")
    except (ValueError, ArithmeticError, TypeError) as e:
        return err(str(e))
    return jsonify({"summary": summary, "rows": rows if d.get("rows", True) else None})


def _dm_err(e):
    return err(e.args[0] if isinstance(e, KeyError) and e.args else str(e))


@app.get("/api/devmodel/schema")
def dm_schema():
    """The full development model screen's inputs: groups of fields with labels, formats, limits and defaults."""
    return jsonify(devmodel.schema())


@app.post("/api/devmodel/run")
def dm_run():
    """One run: {"inputs": {name: value} (the changed ones), "brief": true for the headline numbers only}."""
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(devmodel.run(d.get("inputs") or {}, brief=bool(d.get("brief"))))
    except (KeyError, ValueError, ArithmeticError, TypeError) as e:
        return _dm_err(e)


@app.post("/api/devmodel/simulate")
def dm_simulate():
    """Monte Carlo around the case: {"inputs": {...}}; the trials and seed are inputs too (mc_trials, mc_seed)."""
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(devmodel.simulate_case(d.get("inputs") or {}))
    except (KeyError, ValueError, ArithmeticError, TypeError, statistics.StatisticsError) as e:
        return _dm_err(e)


# ---------------- Building modeler: walls to services as objects, opened IFC and .rvt files (bimserver.py), at /modeler/ ----------------
bimserver.register(app)

# ---------------- Generated drawing sets and what they learn from (drawserver.py), at /drawings/ ----------------
drawserver.register(app)


# ---------------- Finance: the twelve finance modules (finmodules.py), in their own window at /finance/ ----------------
FIN_DIR = os.path.join(store.STATIC_DIR, "finance")


@app.get("/finance")
def fin_root():
    return redirect("/finance/" + ("?" + request.query_string.decode() if request.query_string else ""))


@app.get("/finance/")
def fin_app():
    return send_from_directory(FIN_DIR, "index.html")


@app.get("/finance/<path:fname>")
def fin_files(fname):
    return send_from_directory(FIN_DIR, fname)


@app.get("/api/finance/modules")
def fin_modules():
    """The modules, their inputs with defaults and formats, and the knowledge records each one uses."""
    mods = finmodules.schema()
    try:   # the records' names, for the Methods links; the library is optional here
        names = {k: r.get("concept") or "" for k, r in knowledge.records().items()}
    except Exception:   # noqa: BLE001 - a library that cannot open still leaves the calculators working
        names = {}
    for m in mods:
        m["ref_names"] = {r: names.get(r, "") for r in m["refs"]}
    return jsonify({"modules": mods})


@app.post("/api/finance/run/<key>")
def fin_run(key):
    """Run one module: {"inputs": {name: value}} over its defaults."""
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(finmodules.run(key, d.get("inputs") or {}))
    except KeyError:
        return err("Unknown finance module", 404)
    except (ValueError, ArithmeticError, TypeError) as e:
        return err(str(e))


@app.post("/api/finance/overview")
def fin_overview():
    """Every module's headline number: {"inputs": {module: {name: value}}}. A module whose inputs fail shows its error."""
    d = request.get_json(silent=True) or {}
    ins = d.get("inputs") or {}
    out = {}
    for key in finmodules.MODULES:
        try:
            out[key] = finmodules.headline(key, ins.get(key) or {})
        except (ValueError, ArithmeticError, TypeError) as e:
            out[key] = {"error": str(e)}
    return jsonify(out)


@app.get("/api/projects/<pid>/finance")
def get_fin(pid):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    return jsonify({"id": p["id"], "info": p["info"], "state": p.get("fin_state"),
                    "bid_total": (p.get("totals") or {}).get("total") or 0})


@app.put("/api/projects/<pid>/finance/state")
def put_fin_state(pid):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    d = request.get_json(force=True) or {}
    ins = {}
    for key, vals in (d.get("inputs") or {}).items():
        if key in finmodules.MODULES and isinstance(vals, dict):
            spec = finmodules.MODULES[key]["inputs"]
            ins[key] = {k: v for k, v in vals.items() if k in spec and (isinstance(v, (int, float)) and not isinstance(v, bool) or isinstance(v, str) and len(v) <= 20)}
    dm = (d.get("inputs") or {}).get("devmodel")
    if isinstance(dm, dict):   # the full development model's changed inputs: each one checked, a bad one dropped
        ins["devmodel"] = devmodel.clean(dm, strict=False)
    p["fin_state"] = {"inputs": ins, "saved": time.strftime("%Y-%m-%d %H:%M")}
    store.save_project(p)
    return jsonify({"ok": True, "saved": p["fin_state"]["saved"]})


@app.get("/api/knowledge/export.xlsx")
def kl_export():
    data, _ = knowledge.export_xlsx()
    return send_file(io.BytesIO(data), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True,
                     download_name="Bidline knowledge library.xlsx")


@app.delete("/api/projects/<pid>/files/<stored>")
def delete_file(pid, stored):
    p = store.load_project(pid)
    p["files"] = [f for f in p["files"] if f["stored"] != stored]
    try:
        os.remove(store.project_path(pid, "files", stored))
    except OSError:
        pass
    store.save_project(p)
    return jsonify(p["files"])

@app.post("/api/projects/<pid>/process")
def process(pid):
    if not store.load_project(pid)["files"]:
        return err("Upload at least one drawing first.")
    started = engine.start(pid)
    return jsonify({"started": started, "queued": not started})

@app.get("/api/projects/<pid>/job")
def job(pid):
    j = engine.JOBS.get(pid) or {"status": "idle", "log": [], "progress": 0}
    return jsonify({k: v for k, v in list(j.items()) if k not in ("error", "found")} | {"error": (j.get("error") or "")[-1500:]})

@app.get("/api/projects/<pid>/job/found/<sid>")
def job_found(pid, sid):
    """What the read under way (or the last one since Bidline started) has found on a sheet: marks in the sheet's own points."""
    return jsonify(((engine.JOBS.get(pid) or {}).get("found") or {}).get(sid) or {})

@app.get("/api/projects/<pid>/sheets/<sid>.png")
def sheet_png(pid, sid):
    return send_file(store.project_path(pid, "sheets", f"{sid}.png"))

@app.get("/api/projects/<pid>/sheets/<sid>_t.png")
def sheet_thumb(pid, sid):
    return send_file(store.project_path(pid, "sheets", f"{sid}_t.png"))

@app.put("/api/projects/<pid>/sheets/<sid>/scale")
def set_scale(pid, sid):
    """Manual scale override: re-measure that sheet's walls and symbols."""
    import pymupdf
    label = (request.get_json(force=True) or {}).get("scale")
    ppf = geometry.SCALE_CHOICES.get(label)
    if not ppf:
        return err("Unknown scale")
    p = store.load_project(pid)
    s = next(s for s in p["sheets"] if s["id"] == sid)
    f = p["files"][int(sid.split("-")[0]) - 1]
    doc = pymupdf.open(store.project_path(pid, "files", f["stored"]))
    page = geometry.upright(doc[s["page"] - 1])
    drawings = page.get_drawings()
    s["ppf"], s["scale"] = ppf, label + " (set by you)"
    if store.is_geo(p["info"].get("kind")) or s.get("rw"):
        vis = (s.get("rw") or {}).get("vision")
        s["rw"] = walls.read_drawing(page, s["sheet_no"] or sid, ppf, store.is_geo(p["info"].get("kind"))) or s.get("rw")
        if s["rw"] is not None:
            s["rw"]["vision"] = vis
        p["walls"] = engine.combine_walls(p)
        if store.is_geo(p["info"].get("kind")):
            s["notes"] = [n for n in s["notes"] if not n.startswith("No scale note")]
            store.save_project(p)
            return jsonify(p)
    scan = engine.scan_again(p, pid, s)
    if not scan:
        engine.read_walls(s, drawings, page.rect, page.get_text("words"), keep_scale=True, page=page)
    lib = {r["signature"]: dict(r) for r in store.db().execute("SELECT * FROM symbol_library")}
    s["clusters"] = geometry.symbol_clusters(drawings, ppf)
    for c in s["clusters"]:
        hit = lib.get(c["signature"])
        c["code"], c["source"] = (hit["code"], "library") if hit else (None, "")
    if not scan:
        engine.read_spaces(s, drawings, page.rect, page.get_text("words"), page.get_text())
    s["notes"] = [n for n in s["notes"] if not n.startswith("No scale note")]
    p["takeoff"] = engine.build_takeoff(p)
    engine.compute(p)
    store.save_project(p)
    return jsonify(p)

@app.put("/api/projects/<pid>/sheets/<sid>/symbols/<cid>")
def label_symbol(pid, sid, cid):
    """Label a repeated symbol. Saved to the symbol library so it is recognised on future drawings."""
    code = (request.get_json(force=True) or {}).get("code") or None
    p = store.load_project(pid)
    s = next(s for s in p["sheets"] if s["id"] == sid)
    c = next(c for c in s["clusters"] if c["id"] == cid)
    c["code"], c["source"] = code, "library" if code else ""
    con = store.db()
    if code:
        con.execute("INSERT INTO symbol_library(signature,code,label,uses,updated) VALUES(?,?,?,1,?) "
                    "ON CONFLICT(signature) DO UPDATE SET code=excluded.code, uses=uses+1, updated=excluded.updated",
                    (c["signature"], code, code, time.strftime("%Y-%m-%d")))
    else:
        con.execute("DELETE FROM symbol_library WHERE signature=?", (c["signature"],))
    con.commit()
    con.close()
    p["takeoff"] = engine.build_takeoff(p)
    engine.compute(p)
    store.save_project(p)
    return jsonify(p)

@app.put("/api/projects/<pid>/takeoff")
def put_takeoff(pid):
    """Save edited takeoff lines; quantity changes to machine-read lines are logged for the correction learner."""
    p = store.load_project(pid)
    new = (request.get_json(force=True) or {}).get("items", [])
    old = {t["id"]: t for t in p["takeoff"]}
    A = engine.assemblies()
    out = []
    for t in new:
        o = old.get(t.get("id"))
        try:
            q = float(t.get("qty") or 0)
        except (TypeError, ValueError):
            q = 0.0
        if o:
            if abs(q - float(o["qty"])) > 1e-6 and o["method"] not in ("manual", "model"):
                ml.log_correction(o["code"], o["method"], o.get("raw_qty") or o["qty"], q, pid)
                t["confidence"] = "high"
                t["basis"] = (o.get("basis", "") + " · edited by you").strip(" ·")
            t = {**o, **t, "qty": q}
        else:
            code = t.get("code") or "OTHER"
            t = {"id": "M-" + uuid.uuid4().hex[:6], "code": code, "desc": t.get("desc") or A.get(code, {}).get("desc", "Manual item"),
                 "unit": A.get(code, {}).get("unit", t.get("unit") or "EA"), "qty": q, "raw_qty": q, "method": "manual",
                 "basis": "added by you", "confidence": "high", "corr_factor": 1.0, "corr_n": 0, "alt": [],
                 "mat_unit": float(t.get("mat_unit") or 0), "lab_unit": float(t.get("lab_unit") or 0)}
        if t["code"] == "OTHER" or t.get("price_override"):
            t["mat_unit"], t["lab_unit"] = float(t.get("mat_unit") or 0), float(t.get("lab_unit") or 0)
        out.append(t)
    # rates typed for a measured line with no assembly are kept on its measurements, so they survive the rebuild below
    for t in new:
        o = old.get(t.get("id"))
        if not o or o.get("method") != "visual" or o.get("code") != "OTHER":
            continue
        try:
            mu, lu = float(t.get("mat_unit") or 0), float(t.get("lab_unit") or 0)
        except (TypeError, ValueError):
            continue
        if abs(mu - float(o.get("mat_unit") or 0)) > 1e-9 or abs(lu - float(o.get("lab_unit") or 0)) > 1e-9:
            mids = {x.get("mid") for x in o.get("trace") or []}
            for m in p.get("measures") or []:
                if m["id"] in mids:
                    m["rate"], m["rate_by"] = [mu, lu], "you"
    # a visual line deleted here deletes the measurements behind it; visual lines are always rebuilt from the measurements
    kept = {t.get("id") for t in new}
    gone = {x.get("mid") for t in p["takeoff"] if t.get("method") == "visual" and t["id"] not in kept for x in t.get("trace") or []}
    if gone:
        p["measures"] = [m for m in p.get("measures") or [] if m["id"] not in gone]
    p["takeoff"] = [t for t in out if t.get("method") != "visual"] + engine.visual_lines(p)
    engine.compute(p)
    store.save_project(p)
    return jsonify(p)

@app.put("/api/projects/<pid>/ve/<path:vid>")
def accept_ve(pid, vid):
    p = store.load_project(pid)
    p.setdefault("ve_accept", {})[vid] = bool((request.get_json(force=True) or {}).get("accepted"))
    engine.compute(p)
    store.save_project(p)
    return jsonify(p)

@app.post("/api/projects/<pid>/ve_ai")
def more_ve(pid):
    p = store.load_project(pid)
    try:
        p["ve_ai"] = engine.ai_ve(p)
    except Exception as e:
        return err(f"The local model could not answer: {e}", 503)
    store.save_project(p)
    return jsonify(p)

@app.get("/api/projects/<pid>/export.xlsx")
def export_xlsx(pid):
    p = store.load_project(pid)
    data = export.build(p)
    name = "".join(c if c.isalnum() or c in " -_" else "_" for c in p["info"].get("name") or "estimate").strip() or "estimate"
    return send_file(io.BytesIO(data), as_attachment=True, download_name=f"{name} - BOM and estimate.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# ---------------- retaining walls ----------------
WALLS_DIR = os.path.join(store.STATIC_DIR, "walls")

@app.get("/walls")
def walls_root():
    return redirect("/walls/" + ("?" + request.query_string.decode() if request.query_string else ""))

@app.get("/walls/")
def walls_app():
    return send_from_directory(WALLS_DIR, "index.html")

@app.get("/walls/<path:fname>")
def walls_files(fname):
    return send_from_directory(WALLS_DIR, fname)

@app.get("/api/projects/<pid>/walls")
def get_walls(pid):
    """The retaining-wall reading of this project's drawings, and the estimate saved from the wall estimator."""
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    return jsonify({"id": p["id"], "info": p["info"], "reading": bimretain.handed(p), "state": p.get("walls_state")})

@app.put("/api/projects/<pid>/walls/state")
def put_walls_state(pid):
    p = store.load_project(pid)
    d = request.get_json(force=True) or {}
    p["walls_state"] = {"model": d.get("model") or "1.2", "overrides": d.get("overrides") or [], "bid": d.get("bid"),
                        "staff": d.get("staff"), "summary": d.get("summary") or {}, "saved": time.strftime("%Y-%m-%d %H:%M")}
    store.save_project(p)
    return jsonify({"ok": True, "saved": p["walls_state"]["saved"]})

# ---------------- data center estimator (the 89-tab workbook, live in the browser) ----------------
DC_DIR = os.path.join(store.STATIC_DIR, "datacenter")

@app.get("/datacenter")
def dc_root():
    return redirect("/datacenter/" + ("?" + request.query_string.decode() if request.query_string else ""))

@app.get("/datacenter/")
def dc_app():
    return send_from_directory(DC_DIR, "index.html")

@app.get("/datacenter/<path:fname>")
def dc_files(fname):
    return send_from_directory(DC_DIR, fname)

@app.get("/api/projects/<pid>/datacenter")
def get_dc(pid):
    """The data center estimate saved with this project, the project details and the company profile (for the proposal tabs)."""
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    return jsonify({"id": p["id"], "info": p["info"], "state": p.get("dc_state"), "company": store.get_company()})

@app.put("/api/projects/<pid>/datacenter/state")
def put_dc_state(pid):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    d = request.get_json(force=True) or {}
    p["dc_state"] = {"model": str(d.get("model") or "dc-1.0")[:20], "overrides": d.get("overrides") or [],
                     "total": d.get("total"), "summary": d.get("summary") or {}, "saved": time.strftime("%Y-%m-%d %H:%M")}
    if isinstance(d.get("ops"), dict):
        p["dc_state"]["ops"] = {k: v for k, v in d["ops"].items() if isinstance(v, (int, float)) or v is None}   # the energy & operations assumptions
    if isinstance(d.get("site"), dict):     # the site-selection scorecard: three names, category weights, 1-5 scores
        sd = d["site"]
        names = [str(x)[:60] for x in (sd.get("names") or [])][:3]
        weights = {str(k)[:20]: float(v) for k, v in (sd.get("weights") or {}).items() if isinstance(v, (int, float)) and 0 <= v <= 1}
        scores = {str(k)[:20]: [x if isinstance(x, (int, float)) and 1 <= x <= 5 else None for x in (v or [])][:3]
                  for k, v in (sd.get("scores") or {}).items() if isinstance(v, list)}
        p["dc_state"]["site"] = {"names": names or ["Site A", "Site B", "Site C"], "weights": weights, "scores": scores}
    store.save_project(p)
    return jsonify({"ok": True, "saved": p["dc_state"]["saved"]})

# ---------------- residential & commercial development model (the 29-tab workbook, live in the browser) ----------------
GC_DIR = os.path.join(store.STATIC_DIR, "gc")

@app.get("/gc")
def gc_root():
    return redirect("/gc/" + ("?" + request.query_string.decode() if request.query_string else ""))

@app.get("/gc/")
def gc_app():
    return send_from_directory(GC_DIR, "index.html")

@app.get("/gc/<path:fname>")
def gc_files(fname):
    return send_from_directory(GC_DIR, fname)

@app.get("/api/projects/<pid>/gc")
def get_gc(pid):
    """The development model saved with this project, the project details and the company profile (for the decks)."""
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    info = dict(p["info"])
    info["client"] = ((p.get("billing") or {}).get("client") or {}).get("name") or ""
    return jsonify({"id": p["id"], "info": info, "state": p.get("gc_state"), "company": store.get_company()})

@app.put("/api/projects/<pid>/gc/state")
def put_gc_state(pid):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    d = request.get_json(force=True) or {}
    try:
        focus = int(d.get("focus") or 13)
    except (TypeError, ValueError):
        focus = 13
    p["gc_state"] = {"model": str(d.get("model") or "gc-1.0")[:20], "overrides": d.get("overrides") or [], "total": d.get("total"),
                     "focus": focus if 12 <= focus <= 20 else 13, "summary": d.get("summary") or {}, "saved": time.strftime("%Y-%m-%d %H:%M")}
    store.save_project(p)
    return jsonify({"ok": True, "saved": p["gc_state"]["saved"]})


# ---------------- retail store: the owner's store model (the six retail workbooks, live in the browser) ----------------
RS_DIR = os.path.join(store.STATIC_DIR, "retail")

@app.get("/retail")
def rs_root():
    return redirect("/retail/" + ("?" + request.query_string.decode() if request.query_string else ""))

@app.get("/retail/")
def rs_app():
    return send_from_directory(RS_DIR, "index.html")

@app.get("/retail/<path:fname>")
def rs_files(fname):
    return send_from_directory(RS_DIR, fname)

@app.get("/api/projects/<pid>/retail")
def get_rs(pid):
    """The store model saved with this project, the project details and the company profile."""
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    info = dict(p["info"])
    info["client"] = ((p.get("billing") or {}).get("client") or {}).get("name") or ""
    return jsonify({"id": p["id"], "info": info, "state": p.get("rs_state"), "company": store.get_company()})

@app.put("/api/projects/<pid>/retail/state")
def put_rs_state(pid):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    d = request.get_json(force=True) or {}
    total = d.get("total")
    p["rs_state"] = {"model": str(d.get("model") or "rs-1.0")[:20], "overrides": d.get("overrides") or [],
                     "total": total if isinstance(total, (int, float)) else 0, "summary": d.get("summary") or {},
                     "saved": time.strftime("%Y-%m-%d %H:%M")}
    store.save_project(p)
    return jsonify({"ok": True, "saved": p["rs_state"]["saved"]})

# ---------------- project controls: the logs and reports every project type shares (the twelve templates, live) ----------------
CTL_DIR = os.path.join(store.STATIC_DIR, "controls")

@app.get("/controls")
def ctl_root():
    return redirect("/controls/" + ("?" + request.query_string.decode() if request.query_string else ""))

@app.get("/controls/")
def ctl_app():
    return send_from_directory(CTL_DIR, "index.html")

@app.get("/controls/<path:fname>")
def ctl_files(fname):
    return send_from_directory(CTL_DIR, fname)

@app.get("/api/projects/<pid>/controls")
def get_controls(pid):
    """The project's logs as saved, or — the first time — the entries a new project starts with (controls.seed)."""
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    info = dict(p["info"])
    info["client"] = ((p.get("billing") or {}).get("client") or {}).get("name") or ""
    st = p.get("ctl_state")
    out = {"id": p["id"], "info": info, "state": st, "company": store.get_company(), "kind": info.get("kind") or "retail",
           "kind_label": controls.kind_label(info.get("kind")), "model_url": controls.model_url(p)}
    if not st:
        out["seed"] = controls.seed(p)
    return jsonify(out)

@app.put("/api/projects/<pid>/controls/state")
def put_controls_state(pid):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    d = request.get_json(force=True) or {}
    p["ctl_state"] = {"model": str(d.get("model") or "ctl-1.0")[:20], "overrides": d.get("overrides") or [], "summary": d.get("summary") or {},
                      "saved": time.strftime("%Y-%m-%d %H:%M")}
    store.save_project(p)
    return jsonify({"ok": True, "saved": p["ctl_state"]["saved"]})

@app.get("/api/projects/<pid>/controls/estimate_lines")
def controls_estimate_lines(pid):
    """the model's schedule of values as the setup tab's cost lines and the pay application's scheduled values"""
    p, e = _proj(pid)
    if e:
        return e
    return jsonify({"entries": controls.estimate_lines(p)})

@app.post("/api/projects/<pid>/rfis/<rid>/log")
def log_rfi(pid, rid):
    """put one of the RFI drafts on the project's RFI log"""
    p, e = _proj(pid)
    if e:
        return e
    r = next((x for x in p.get("rfis") or [] if x["id"] == rid), None)
    if not r:
        return err("RFI not found", 404)
    if r.get("logged"):
        return jsonify({"no": r["logged"], "project": p, "already": True})
    try:
        no, _row = controls.log_rfi(p, r)
    except ValueError as x:
        return err(str(x))
    r["logged"] = no
    if r.get("status") == "draft":
        r["status"] = "open"
    store.save_project(p)
    return jsonify({"no": no, "project": p})

# ---------------- FrameOps: framing subcontract bids, the register, the crew bench and the business models ----------------
FR_DIR = os.path.join(store.STATIC_DIR, "framing")

@app.get("/framing")
def framing_root():
    return redirect("/framing/" + ("?" + request.query_string.decode() if request.query_string else ""))

@app.get("/framing/")
def framing_app():
    return send_from_directory(FR_DIR, "index.html")

@app.get("/framing/<path:fname>")
def framing_files(fname):
    return send_from_directory(FR_DIR, fname)

@app.get("/api/projects/<pid>/framing")
def get_framing(pid):
    """This framing bid, the project, the company profile, the FrameOps business record and the pick lists."""
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    return jsonify({"id": p["id"], "info": p["info"], "state": p.get("fr_state"), "company": store.get_company(), "business": framing.get_business(),
                    "client": ((p.get("billing") or {}).get("client") or {}).get("name") or "",
                    "options": {"markets": framing.MARKETS, "systems": framing.SYSTEMS, "bases": framing.BASES, "methods": framing.METHODS,
                                "statuses": framing.STATUSES, "scenarios": framing.SCENARIOS}})

@app.put("/api/projects/<pid>/framing/state")
def put_framing_state(pid):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    d = request.get_json(force=True) or {}
    est = d.get("est") if isinstance(d.get("est"), dict) else {}
    gc_changed = str(est.get("client") or "") != str(((p.get("fr_state") or {}).get("est") or {}).get("client") or "")
    p["fr_state"] = {"est": est, "proposal": d.get("proposal") if isinstance(d.get("proposal"), dict) else {}, "total": d.get("total"),
                     "summary": d.get("summary") or {}, "saved": time.strftime("%Y-%m-%d %H:%M")}
    store.save_project(p)
    if gc_changed:
        names.bump()           # FrameOps' GC / client is the project's general contractor
    return jsonify({"ok": True, "saved": p["fr_state"]["saved"]})

@app.put("/api/projects/<pid>/framing/status")
def put_framing_status(pid):
    """The bid register's status for one bid."""
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    status = str((request.get_json(force=True) or {}).get("status") or "")
    if status not in framing.STATUSES:
        return err("Unknown status")
    st = p.setdefault("fr_state", {})
    st.setdefault("est", {})["status"] = status
    (st.setdefault("summary", {}))["status"] = status
    store.save_project(p)
    return jsonify({"ok": True})

@app.get("/api/framing/business")
def get_framing_business():
    return jsonify(framing.get_business())

@app.put("/api/framing/business")
def put_framing_business():
    return jsonify(framing.put_business(request.get_json(force=True) or {}))

@app.get("/api/framing/register")
def get_framing_register():
    return jsonify(framing.register())

@app.get("/api/projects/<pid>/framing/export.xlsx")
def framing_export(pid):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    name = re.sub(r"[^\w\- ]+", " ", p["info"].get("name") or "Framing bid").strip()[:60] or "Framing bid"
    return send_file(io.BytesIO(framing.workbook(p)), as_attachment=True, download_name=f"{name} - FrameOps.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# ---------------- company profile, proposals, billing and QuickBooks (every build) ----------------
@app.get("/api/company")
def get_company():
    """Your own profile (the Company profile page edits it even while demo mode shows a prospect's company)."""
    c = store.get_company(real=True)
    c["demo"] = names.demo()["company"]
    return jsonify(c)

@app.put("/api/company")
def put_company():
    c = store.put_company(request.get_json(force=True) or {})
    c["demo"] = names.demo()["company"]
    return jsonify(c)

# ---------------- contractor names: one list of every company name the projects show (names.py) ----------------
@app.before_request
def _names_watch():
    names.start_watcher()      # once: reads the linked workbook when it is saved in Excel, writes it when a name changes

def _names_global():
    return {"version": names.version(), "company": {f: store.get_company(real=True).get(f) or "" for f in names.COMPANY_FIELDS},
            "labels": names.COMPANY_LABELS, "fields": list(names.COMPANY_FIELDS), "demo": names.demo(), "workbook": names.workbook_status(),
            "projects": [{"id": x["id"], "name": x["name"], "kind": x["kind"]} for x in store.list_projects()]}

@app.get("/api/names")
def names_get():
    return jsonify(_names_global())

@app.get("/api/names/version")
def names_version():
    d = names.demo()
    return jsonify({"v": names.version(), "demo": d["company"]["name"] if d["on"] else ""})

@app.put("/api/names/company")
def names_company():
    d = request.get_json(force=True) or {}
    upd = {k: v for k, v in d.items() if k in names.COMPANY_FIELDS}
    old = store.get_company(real=True).get("name") or ""
    if "name" in upd and old and names._clean(upd["name"]) != old:
        names.put_company_field("name", upd.pop("name"))
    if upd:
        store.put_company(upd)
    return jsonify(_names_global())

@app.put("/api/names/demo")
def names_demo():
    d = request.get_json(force=True) or {}
    act = d.get("active", "keep")
    if act is not None and act != "keep":
        try:
            act = int(act)
        except (TypeError, ValueError):
            act = None
    names.set_demo(d.get("companies") if isinstance(d.get("companies"), list) else None, act)
    return jsonify(_names_global())

@app.get("/api/projects/<pid>/names")
def names_project(pid):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    out = names.project_view(p)
    out["project"] = {"id": p["id"], "name": p["info"].get("name"), "kind": p["info"].get("kind"), "build": store.build_of(p["info"].get("kind"))}
    return jsonify(out)

@app.put("/api/projects/<pid>/names")
def names_project_put(pid):
    try:
        p = store.load_project(pid)
    except FileNotFoundError:
        return err("Project not found", 404)
    d = request.get_json(force=True) or {}
    names.update(p, d.get("changes") if isinstance(d.get("changes"), dict) else d)
    return names_project(pid)

@app.get("/api/names/workbook")
def names_workbook_status():
    return jsonify(names.workbook_status())

@app.put("/api/names/workbook")
def names_workbook_path():
    path = (request.get_json(force=True) or {}).get("path") or ""
    if not path.strip():
        return err("Enter a folder or a file name ending in .xlsx")
    names.set_workbook_path(path)
    names.write_workbook()
    return jsonify(names.workbook_status())

@app.post("/api/names/workbook/open")
def names_workbook_open():
    return jsonify(names.open_workbook())

@app.post("/api/names/workbook/reload")
def names_workbook_reload():
    if not os.path.exists(names.workbook_path()):
        names.write_workbook()
        return jsonify({"notes": [], "status": names.workbook_status()})
    try:
        notes = names.read_workbook()
    except Exception as e:
        return err(f"The workbook could not be read: {e}")
    return jsonify({"notes": notes, "status": names.workbook_status()})

@app.get("/api/names/workbook.xlsx")
def names_workbook_download():
    wb = names.build_workbook()
    buf = io.BytesIO()
    wb.save(buf)
    return send_file(io.BytesIO(buf.getvalue()), as_attachment=True, download_name=names.WORKBOOK_FILE,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

def _safe(name):
    return "".join(c if c.isalnum() or c in " -_" else "_" for c in (name or "project")).strip() or "project"

def _billing_view(p):
    b = billing.billing(p)
    apps = []
    for a in sorted(b["apps"], key=lambda x: int(x["no"])):
        try:
            apps.append(dict(a, summary=billing.calc_app(p, a["no"])["summary"]))
        except Exception as ex:
            apps.append(dict(a, error=str(ex)))
    basis = billing.estimate_basis(p)
    return {"billing": b, "basis": basis, "sov": billing.sov_lines(p), "lines": billing.billing_lines(p), "apps": apps,
            "defaults": billing.proposal_defaults(p), "checks": billing.check(p), "company": store.get_company(),
            "cos": p.get("cos") or [], "build": basis["build"]}

@app.get("/api/projects/<pid>/billing")
def get_billing(pid):
    p, e = _proj(pid)
    if e:
        return e
    gc_tools.refresh(p)
    return jsonify(_billing_view(p))

@app.put("/api/projects/<pid>/billing")
def put_billing(pid):
    """Partial update of client, contract and proposal fields."""
    p, e = _proj(pid)
    if e:
        return e
    b = billing.billing(p)
    d = request.get_json(force=True) or {}
    for part in ("client", "contract", "proposal"):
        if isinstance(d.get(part), dict):
            for k, v in d[part].items():
                if part == "contract" and k in ("retainage_pct", "retainage_stored_pct"):
                    v = min(100.0, max(0.0, billing._num(v, 10.0)))
                elif part == "contract" and k == "terms_days":
                    v = max(0, int(billing._num(v, 30)))
                elif part == "proposal" and k == "valid_days":
                    v = max(1, int(billing._num(v, 30)))
                elif part == "proposal" and k in ("alternates", "unit_prices", "allowances"):
                    if v is not None and not isinstance(v, list):
                        continue
                    if isinstance(v, list):
                        v = [{kk: (billing._num(vv) if kk in ("amount", "price") else str(vv or "")[:160]) for kk, vv in x.items()} for x in v if isinstance(x, dict)][:60]
                elif part == "proposal" and k == "show_breakdown":
                    v = bool(v)
                elif isinstance(v, str):
                    v = v[:6000]
                b[part][k] = v
    store.save_project(p)
    if isinstance(d.get("client"), dict):     # the owner / client is a contractor name too
        names.bump()
    return jsonify(_billing_view(p))

@app.put("/api/projects/<pid>/billing/sov")
def put_sov(pid):
    p, e = _proj(pid)
    if e:
        return e
    billing.set_sov(p, (request.get_json(force=True) or {}).get("rows") or [])
    store.save_project(p)
    return jsonify(_billing_view(p))

@app.post("/api/projects/<pid>/billing/sov/reset")
def reset_sov(pid):
    p, e = _proj(pid)
    if e:
        return e
    billing.billing(p)["sov"] = None
    store.save_project(p)
    return jsonify(_billing_view(p))

@app.post("/api/projects/<pid>/billing/apps")
def add_pay_app(pid):
    p, e = _proj(pid)
    if e:
        return e
    if not billing.billing(p).get("sov"):          # the first application fixes the schedule of values it bills against
        billing.set_sov(p, billing.sov_lines(p))
    billing.add_app(p, (request.get_json(force=True) or {}).get("period_to"))
    store.save_project(p)
    return jsonify(_billing_view(p))

@app.put("/api/projects/<pid>/billing/apps/<int:n>")
def put_pay_app(pid, n):
    p, e = _proj(pid)
    if e:
        return e
    try:
        billing.update_app(p, n, request.get_json(force=True) or {})
    except KeyError as ex:
        return err(str(ex), 404)
    store.save_project(p)
    return jsonify(_billing_view(p))

@app.delete("/api/projects/<pid>/billing/apps/<int:n>")
def del_pay_app(pid, n):
    p, e = _proj(pid)
    if e:
        return e
    try:
        billing.delete_app(p, n)
    except ValueError as ex:
        return err(str(ex))
    store.save_project(p)
    return jsonify(_billing_view(p))

@app.post("/api/projects/<pid>/billing/co")
def add_simple_co(pid):
    """A change order priced as a lump sum (any build): title, description, reason, amount, schedule days."""
    p, e = _proj(pid)
    if e:
        return e
    d = request.get_json(force=True) or {}
    if not str(d.get("title") or "").strip():
        return err("A change order needs a title")
    gc_tools.add_co(p, {"title": str(d["title"])[:120], "description": str(d.get("description") or "")[:2000], "reason": str(d.get("reason") or "")[:60],
                        "lines": [], "lump": billing._num(d.get("amount")), "lump_note": "", "days": billing._num(d.get("days")), "markup_pct": 0.0}, "manual")
    gc_tools.refresh(p)
    store.save_project(p)
    return jsonify(_billing_view(p))

def _pdf(data, fname):
    return send_file(io.BytesIO(data), mimetype="application/pdf", as_attachment=request.args.get("dl") == "1", download_name=fname)

@app.get("/api/projects/<pid>/billing/proposal.pdf")
def proposal_pdf(pid):
    p, e = _proj(pid)
    if e:
        return e
    b = billing.billing(p)
    return _pdf(billing.proposal(p), f"{_safe(p['info'].get('name'))} - Proposal {_safe(b['proposal'].get('number'))}.pdf")

@app.get("/api/projects/<pid>/billing/bid_package.pdf")
def bid_package_pdf(pid):
    """The bid submission package: cover sheet, bid form, proposal letter and estimate summary in one PDF."""
    p, e = _proj(pid)
    if e:
        return e
    return _pdf(billing.bid_package(p), f"{_safe(p['info'].get('name'))} - Bid submission.pdf")

@app.get("/api/projects/<pid>/billing/bid_form.pdf")
def bid_form_pdf(pid):
    p, e = _proj(pid)
    if e:
        return e
    return _pdf(billing.bid_form(p), f"{_safe(p['info'].get('name'))} - Bid form.pdf")

@app.get("/api/projects/<pid>/billing/estimate.pdf")
def estimate_pdf(pid):
    p, e = _proj(pid)
    if e:
        return e
    return _pdf(billing.estimate_summary(p), f"{_safe(p['info'].get('name'))} - Estimate summary.pdf")

@app.get("/api/projects/<pid>/billing/invoice/<int:n>.pdf")
def invoice_pdf(pid, n):
    p, e = _proj(pid)
    if e:
        return e
    try:
        data = billing.invoice(p, n)
    except KeyError as ex:
        return err(str(ex), 404)
    return _pdf(data, f"{_safe(p['info'].get('name'))} - Invoice {billing.invoice_no(p, n)}.pdf")

@app.get("/api/projects/<pid>/billing/co/<cid>.pdf")
def co_pdf(pid, cid):
    p, e = _proj(pid)
    if e:
        return e
    gc_tools.refresh(p)
    try:
        data = billing.change_order(p, cid)
    except KeyError as ex:
        return err(str(ex), 404)
    no = next((c["no"] for c in p.get("cos", []) if c["id"] == cid), "")
    return _pdf(data, f"{_safe(p['info'].get('name'))} - Change order {no}.pdf")

def _apps_arg():
    a = request.args.get("apps")
    return {int(x) for x in a.split(",") if x.strip().isdigit()} if a else None

@app.get("/api/projects/<pid>/qb/<kind>")
def quickbooks(pid, kind):
    """QuickBooks Online CSVs (customers.csv, items.csv, invoices.csv) and the QuickBooks Desktop IIF (quickbooks.iif)."""
    p, e = _proj(pid)
    if e:
        return e
    gc_tools.refresh(p)
    name = _safe(p["info"].get("name"))
    try:
        if kind == "customers.csv":
            data, fn, mt = billing.qbo_customers(p), f"{name} - QBO customer.csv", "text/csv"
        elif kind == "items.csv":
            data, fn, mt = billing.qbo_items(p), f"{name} - QBO products and services.csv", "text/csv"
        elif kind == "invoices.csv":
            data, fn, mt = billing.qbo_invoices(p, _apps_arg()), f"{name} - QBO invoices.csv", "text/csv"
        elif kind == "quickbooks.iif":
            data = billing.qbd_iif(p, include_accounts=request.args.get("accounts", "1") == "1",
                                   include_estimate=request.args.get("estimate", "1") == "1", nos=_apps_arg())
            fn, mt = f"{name} - QuickBooks Desktop.iif", "application/octet-stream"
        else:
            return err("Unknown QuickBooks file", 404)
    except ValueError as ex:
        return err(str(ex))
    return send_file(io.BytesIO(data), mimetype=mt, as_attachment=True, download_name=fn)

# ---------------- documents: register, search, references, specs, revisions, conflicts ----------------
def _proj(pid):
    try:
        return store.load_project(pid), None
    except FileNotFoundError:
        return None, err("Project not found", 404)

@app.put("/api/projects/<pid>/files/<stored>/set")
def put_file_set(pid, stored):
    """Which issue a file belongs to (Bid set, Addendum 1, Revision 2...). Re-runs the comparisons, not the read."""
    p, e = _proj(pid)
    if e:
        return e
    label = ((request.get_json(force=True) or {}).get("set") or "Bid set").strip()[:40]
    f = next((f for f in p["files"] if f["stored"] == stored), None)
    if not f:
        return err("File not found", 404)
    f["set"] = label
    for s in p.get("sheets", []):
        if s["file"] == f["name"]:
            s["set"], s["set_seq"] = label, docintel.set_seq(label)
    if p.get("sheets"):
        engine.refresh_docs(p, pid, reanalyze=True)
    store.save_project(p)
    return jsonify(p)

@app.post("/api/projects/<pid>/docs/rebuild")
def docs_rebuild(pid):
    p, e = _proj(pid)
    if e:
        return e
    if not p.get("sheets"):
        return err("Read the documents first.")
    engine.refresh_docs(p, pid, reanalyze=True)
    store.save_project(p)
    return jsonify(p)

@app.get("/api/projects/<pid>/search")
def search(pid):
    p, e = _proj(pid)
    if e:
        return e
    return jsonify(docintel.search(p, pid, request.args.get("q", "")))

@app.post("/api/projects/<pid>/ask")
def ask_docs(pid):
    """A question to the documents: the answer, cited to the pages it came from, kept with the project."""
    p, e = _proj(pid)
    if e:
        return e
    d = request.get_json(force=True) or {}
    try:
        r = docqa.ask(p, pid, d.get("q", ""), use_ai=bool(d.get("ai", True)))
    except ValueError as ex:
        return err(str(ex))
    store.save_project(p)
    return jsonify({"result": r, "qa": p.get("qa") or []})

@app.get("/api/projects/<pid>/ask")
def ask_history(pid):
    p, e = _proj(pid)
    if e:
        return e
    return jsonify({"qa": p.get("qa") or []})

@app.delete("/api/projects/<pid>/ask/<qid>")
def ask_delete(pid, qid):
    p, e = _proj(pid)
    if e:
        return e
    p["qa"] = [x for x in p.get("qa") or [] if x.get("id") != qid]
    store.save_project(p)
    return jsonify({"qa": p["qa"]})

@app.post("/api/projects/<pid>/ask/<qid>/rfi")
def ask_rfi(pid, qid):
    p, e = _proj(pid)
    if e:
        return e
    x = next((x for x in p.get("qa") or [] if x.get("id") == qid), None)
    if not x:
        return err("Question not found", 404)
    where = ", ".join(dict.fromkeys(c["label"] for c in x.get("cites", [])[:4]))
    body = x.get("follow_up") or x["q"]
    if not body.endswith("?"):
        body = body.rstrip(".") + "?"
    q = (f"{body} The documents reviewed{' (' + where + ')' if where else ''} do not settle this. Please confirm, "
         "and name the drawing or specification that governs.")
    n = gc_tools.add_rfis(p, [{"subject": x["q"][:80], "sheet": where, "question": q}], "document question")
    x["rfi"] = True
    gc_tools.refresh(p)
    store.save_project(p)
    return jsonify({"added": n, "project": p})

@app.get("/api/projects/<pid>/sheets/<sid>/find")
def sheet_find(pid, sid):
    """Where words sit on a page, to highlight them on the sheet image (page coordinates, like the sheet's own w and h)."""
    p, e = _proj(pid)
    if e:
        return e
    s = next((x for x in p.get("sheets") or [] if x["id"] == sid), None)
    if not s:
        return err("Sheet not found", 404)
    terms = [t for t in request.args.get("q", "").split("|") if t.strip()]
    return jsonify({"rects": docqa.find_rects(p, pid, s, terms)})

@app.get("/api/projects/<pid>/docs/divisions")
def docs_divisions(pid):
    p, e = _proj(pid)
    if e:
        return e
    if p.get("sheets") and not p.get("scope"):
        scope.build(p, pid)
    return jsonify(docqa.divisions(p))

@app.get("/api/projects/<pid>/sheets/<sid>.txt")
def sheet_text(pid, sid):
    return Response(docintel.page_text(pid, sid), mimetype="text/plain; charset=utf-8")

@app.post("/api/projects/<pid>/ai/interpret")
def ai_interpret(pid):
    p, e = _proj(pid)
    if e:
        return e
    target = (request.get_json(force=True) or {}).get("target", "")
    try:
        if target.startswith("trade:"):
            r = _ai_trade(p, pid, target)
        else:
            r = docintel.ai_interpret(p, pid, target)
    except Exception as ex:
        return err(str(ex))
    if target.startswith("trade:"):
        scope.build(p, pid)
    store.save_project(p)
    return jsonify({"result": r, "project": p})

def _ai_trade(p, pid, target):
    st = store.get_settings()
    if not vision.status(st["ollama_url"])["ok"]:
        raise RuntimeError("The local AI (Ollama) is not running. Start it on the Local AI setup page.")
    tid = target.split(":", 1)[1]
    tr = next((t for t in (p.get("scope") or {}).get("trades", []) if t["id"] == tid), None)
    if not tr:
        raise RuntimeError("Trade not found")
    body = "\n".join([f"Spec {x['section']} {x['title']}" for x in tr["specs"]] + [f"[{n['where']}] {n['text']}" for n in tr["notes"]]
                     + [f"Requirement: {r}" for k in ("product", "execution", "testing") for r in tr["requirements"][k]]
                     + [f"Quantity: {q['desc']} {q['qty']} {q['unit']}" for q in tr["quantities"]])[:12000]
    prompt = (f"You are a general contractor's estimator writing the scope of work for the {tr['name']} subcontract on {p['info'].get('name')}.\n"
              f"From these document extracts:\n{body}\n\nReturn JSON: {{\"scope_narrative\": \"one paragraph\", \"include\": [\"specific inclusions\"], "
              "\"exclude\": [\"specific exclusions or clarifications\"], \"questions\": [\"questions to ask before buying out\"]}. Use only the extracts.")
    r = vision.chat_json(st["ollama_url"], st["vision_model"], prompt, timeout=st["vision_timeout_s"])
    r["at"] = time.strftime("%Y-%m-%d %H:%M")
    p.setdefault("ai_notes", {})[target] = r
    return r

# ---------------------------------------------------------------- trade estimators
@app.get("/api/trades/catalog")
def trades_catalog():
    return jsonify({"trades": trades.catalog_view(), "crafts": {k: v["name"] for k, v in labor.data()["crafts"].items()}})

def _trade_state(p):
    return {"forms": p.get("trade_forms") or {}, "totals": p.get("trade_totals") or trades.summary(p),
            "totals_all": (p.get("totals") or {}).get("direct", 0), "labor": p.get("labor") or {}}

@app.get("/api/projects/<pid>/trades")
def project_trades(pid):
    p, e = _proj(pid)
    if e:
        return e
    return jsonify(_trade_state(p))

@app.post("/api/projects/<pid>/trades/<tid>/preview")
def trade_preview(pid, tid):
    """The lines a form would add, priced the way the estimate would price them, without saving anything."""
    p, e = _proj(pid)
    if e:
        return e
    if not trades.trade(tid):
        return jsonify({"error": "No such trade"}), 404
    d = request.get_json(force=True) or {}
    try:
        trades.apply(p, tid, d.get("inputs") or {}, d.get("prices") or {})
    except ValueError as ex:
        return jsonify({"error": str(ex)}), 400
    engine.compute(p)
    lines = [x for x in p["takeoff"] if x.get("trade_form") == tid]
    row = next((r for r in p["trade_totals"] if r["id"] == tid), None)
    return jsonify({"lines": lines, "total": row})

@app.post("/api/projects/<pid>/trades/<tid>")
def trade_apply(pid, tid):
    p, e = _proj(pid)
    if e:
        return e
    if not trades.trade(tid):
        return jsonify({"error": "No such trade"}), 404
    d = request.get_json(force=True) or {}
    try:
        lines = trades.apply(p, tid, d.get("inputs") or {}, d.get("prices") or {})
    except ValueError as ex:
        return jsonify({"error": str(ex)}), 400
    engine.compute(p)
    store.save_project(p)
    return jsonify({**_trade_state(p), "added": len(lines)})

@app.delete("/api/projects/<pid>/trades/<tid>")
def trade_remove(pid, tid):
    p, e = _proj(pid)
    if e:
        return e
    n = trades.remove(p, tid)
    engine.compute(p)
    store.save_project(p)
    return jsonify({**_trade_state(p), "removed": n})

@app.get("/api/projects/<pid>/scope")
def get_scope(pid):
    p, e = _proj(pid)
    if e:
        return e
    if p.get("sheets"):
        scope.build(p, pid)
        store.save_project(p)
    return jsonify({"scope": p.get("scope"), "gaps": p.get("gaps") or []})

@app.put("/api/projects/<pid>/gaps/<gid>")
def put_gap(pid, gid):
    p, e = _proj(pid)
    if e:
        return e
    d = request.get_json(force=True) or {}
    st = p.setdefault("gap_state", {}).setdefault(gid, {})
    for k in ("allowance", "carry", "resolved", "note"):
        if k in d:
            st[k] = d[k]
    scope.build(p, pid)
    forecast.build(p)
    store.save_project(p)
    return jsonify({"gaps": p["gaps"], "forecast": p["forecast"]})

@app.get("/api/projects/<pid>/bid_items")
def get_bid_items(pid):
    p, e = _proj(pid)
    if e:
        return e
    return jsonify(biditems.state(p))


@app.put("/api/projects/<pid>/bid_items/<iid>")
def put_bid_item(pid, iid):
    """An allowance: carry (bool), qty, amount (the total carried, overrides qty x rate), note. An alternate: price, include, note."""
    p, e = _proj(pid)
    if e:
        return e
    B = (p.get("docs") or {}).get("bid_items") or {}
    if not any(x["id"] == iid for x in B.get("allowances", []) + B.get("alternates", [])):
        return err("Item not found", 404)
    d = request.get_json(force=True) or {}
    st = p.setdefault("bid_items_state", {}).setdefault(iid, {})
    for k in ("carry", "include"):
        if k in d:
            st[k] = bool(d[k])
    for k in ("qty", "amount", "price"):
        if k in d:
            if d[k] in (None, ""):
                st.pop(k, None)
            else:
                try:
                    st[k] = float(str(d[k]).replace(",", "").replace("$", ""))
                except ValueError:
                    return err(f"{k} must be a number")
    if "note" in d:
        st["note"] = str(d["note"])[:500]
    forecast.build(p)
    store.save_project(p)
    return jsonify({"items": biditems.state(p), "forecast": p["forecast"]})


@app.post("/api/projects/<pid>/gaps/<gid>/rfi")
def gap_rfi(pid, gid):
    p, e = _proj(pid)
    if e:
        return e
    g = next((g for g in p.get("gaps") or [] if g["id"] == gid), None)
    if not g:
        return err("Gap not found", 404)
    where = ", ".join(x["where"] for x in g.get("evidence", [])[:3])
    n = gc_tools.add_rfis(p, [{"subject": f"Scope: {g['item']}"[:80], "sheet": where,
                               "question": f"{g['item']} ({g['trade']}): {g['status'].lower()}{' (' + where + ')' if where else ''}. "
                                           "Please confirm whether this work is in the contract scope, and the drawing or specification that defines it."}], "scope gap")
    p.setdefault("gap_state", {}).setdefault(gid, {})["rfi"] = True
    scope.build(p, pid)
    gc_tools.refresh(p)
    store.save_project(p)
    return jsonify({"added": n, "project": p})

@app.post("/api/projects/<pid>/conflicts/<cid>/rfi")
def conflict_rfi(pid, cid):
    p, e = _proj(pid)
    if e:
        return e
    c = next((c for c in (p.get("docs") or {}).get("conflicts", []) if c["id"] == cid), None)
    if not c:
        return err("Conflict not found", 404)
    where = sorted({w for v in c.get("values", []) for w in v.get("where", [])})[:4]
    if c["type"] == "unreadable page":
        question = (f"{', '.join(where) or 'A page'} of the documents received cannot be read (a scan without legible text, or a "
                    "blank page). Please issue a legible, text-searchable copy, or confirm that the page is intentionally blank.")
    else:
        question = c["summary"] + (" Please confirm which governs." if c["type"] == "value" else " Please clarify.")
    n = gc_tools.add_rfis(p, [{"subject": c["topic"][:80], "sheet": ", ".join(where), "question": question}], "conflict check")
    gc_tools.refresh(p)
    store.save_project(p)
    return jsonify({"added": n, "project": p})

# ---------------- Takeoff Workbench: the measuring page, joined to the project (workbench.py) ----------------
TKW_DIR = os.path.join(store.STATIC_DIR, "takeoff")

@app.get("/takeoff")
def takeoff_root():
    return redirect("/takeoff/" + ("?" + request.query_string.decode() if request.query_string else ""))

@app.get("/takeoff/")
def takeoff_app():
    return send_from_directory(TKW_DIR, "index.html")

@app.get("/takeoff/<path:fname>")
def takeoff_files(fname):
    return send_from_directory(TKW_DIR, fname)

@app.get("/api/projects/<pid>/workbench")
def get_workbench(pid):
    """What the Workbench opens for this project: its plan files, Bidline's sheets and the takeoff saved with the project."""
    p, e = _proj(pid)
    if e:
        return e
    return jsonify(workbench.info(p, with_state=request.args.get("brief") != "1"))

@app.get("/api/projects/<pid>/workbench/summary")
def get_workbench_summary(pid):
    p, e = _proj(pid)
    if e:
        return e
    sent = [m for m in p.get("measures") or [] if m.get("src") == workbench.SRC]
    return jsonify({"takeoff": workbench.summary(pid), "sent": {"measures": len(sent), "at": (p.get("workbench_sent") or {}).get("at")},
                    "files": len(p.get("files") or []), "read": bool(p.get("sheets"))})

@app.get("/api/projects/<pid>/workbench/files/<stored>")
def get_workbench_file(pid, stored):
    """One of the project's own plan files, as uploaded, or with ?pdf=1 a PDF of the same pages (a browser cannot draw a TIFF).
    Only files the project lists are served."""
    p, e = _proj(pid)
    if e:
        return e
    path = workbench.pdf_copy(p, stored) if request.args.get("pdf") == "1" else workbench.file_path(p, stored)
    if not path:
        return err("That file is not one of this project's plans" if not workbench.file_path(p, stored) else "That plan could not be turned into a PDF", 404)
    return send_file(path, max_age=0)

@app.get("/api/projects/<pid>/workbench/stamp")
def get_workbench_stamp(pid):
    """Which copy of the takeoff is kept with the project, so an open Workbench can tell when the agent server changed it."""
    p, e = _proj(pid)
    if e:
        return e
    return jsonify({"stamp": workbench.stamp_of(pid)})

@app.get("/api/projects/<pid>/workbench/doing")
def get_workbench_doing(pid):
    """What the agent server is doing on this project's plans and on which sheet, for the window that has them open."""
    p, e = _proj(pid)
    if e:
        return e
    return jsonify({"doing": workbench.doing(pid)})

@app.route("/api/projects/<pid>/workbench/state", methods=["PUT", "POST"])   # POST too: a closing window can only send a beacon
def put_workbench_state(pid):
    p, e = _proj(pid)
    if e:
        return e
    try:
        return jsonify(workbench.save_state(pid, request.get_json(force=True, silent=True), request.args.get("base")))
    except workbench.Newer as ex:
        return jsonify({"error": str(ex), "newer": True, "state": ex.state}), 409
    except ValueError as ex:
        return err(str(ex))

@app.route("/api/projects/<pid>/workbench/capture", methods=["GET", "POST"])
def workbench_capture(pid):
    """Decisions about machine-made measurements, kept in the project's folder for training a detector later."""
    p, e = _proj(pid)
    if e:
        return e
    if request.method == "GET":
        return jsonify(workbench.capture_count(pid))
    try:
        return jsonify(workbench.capture(pid, (request.get_json(force=True, silent=True) or {}).get("rows")))
    except ValueError as ex:
        return err(str(ex))

@app.post("/api/projects/<pid>/workbench/suggest")
def workbench_suggest(pid):
    d = request.get_json(force=True, silent=True) or {}
    return jsonify(workbench.suggest(d.get("names") if isinstance(d.get("names"), list) else []))

@app.post("/api/projects/<pid>/workbench/send")
def workbench_send(pid):
    """Approved Workbench measurements become measured lines of Bidline's takeoff, replacing what was sent before."""
    p, e = _proj(pid)
    if e:
        return e
    if (engine.JOBS.get(pid) or {}).get("status") == "running":
        # the read works on its own copy of the project and saves it when it ends, which would drop what is sent meanwhile
        return err("Bidline is reading this project's plans right now. Send again when it has finished (the bar on Plans & uploads).", 409)
    try:
        out = workbench.send(p, request.get_json(force=True, silent=True) or {})
    except ValueError as ex:
        return err(str(ex), 409)
    p["takeoff"] = engine.build_takeoff(p)
    engine.compute(p)
    forecast.build(p)
    store.save_project(p)
    return jsonify(workbench.priced(p, out))

@app.delete("/api/projects/<pid>/workbench/send")
def workbench_withdraw(pid):
    """Takes back everything the Workbench sent to the takeoff. The Workbench's own takeoff is not touched."""
    p, e = _proj(pid)
    if e:
        return e
    if (engine.JOBS.get(pid) or {}).get("status") == "running":
        return err("Bidline is reading this project's plans right now. Take it back when the read has finished.", 409)
    n = workbench.withdraw(p)
    p["takeoff"] = engine.build_takeoff(p)
    engine.compute(p)
    forecast.build(p)
    store.save_project(p)
    return jsonify({"removed": n})

# ---------------- the Workbench's agent server, run from Bidline (agentserver.py) ----------------
def _own_json():
    """A request that changes or runs something must be JSON sent by one of Bidline's own pages or a program on this
    computer: a web page from anywhere else cannot send JSON here without asking first, and is refused if it names itself."""
    origin = request.headers.get("Origin")
    if origin and origin.split("://", 1)[-1] != request.host:
        return err("Only Bidline's own pages and programs on this computer may use the agent server.", 403)
    if not request.is_json:
        return err("Send JSON (Content-Type: application/json).", 415)
    return None

# ---------------- the local model Bidline already uses, offered to the Takeoff Workbench's assistant ----------------
@app.get("/api/assistant")
def assistant_status():
    """Is the local model (Ollama, on this computer) running, and is the model Bidline is set to use installed."""
    st = store.get_settings()
    o = vision.status(st["ollama_url"])
    model = st["vision_model"]
    has = any(m == model or m.split(":")[0] == model.split(":")[0] for m in o["models"])
    why = ""
    if not o["ok"]:
        why = "Bidline's local model is not running. setup.bat offers to install it (step 4); once it is installed Bidline starts it."
    elif not has:
        why = f"The local model service is running but {model} is not installed in it. Run setup.bat again to add it."
    return jsonify({"bidline_assistant": True, "ok": bool(o["ok"] and has), "model": model, "models": o["models"], "why": why})

@app.post("/api/assistant/v1/chat/completions")
def assistant_chat():
    """One question to the local model, in the request and answer shape the Workbench already speaks (OpenAI chat).
    It goes to the model service at the address in Bidline's settings and nowhere else."""
    bad = _own_json()
    if bad:
        return bad
    b = request.get_json(silent=True) or {}
    msgs = [{"role": m.get("role"), "content": str(m.get("content") or "")[:60000]} for m in (b.get("messages") or [])
            if isinstance(m, dict) and m.get("role") in ("system", "user", "assistant")][-12:]
    if not msgs:
        return err("Send messages.", 400)
    st = store.get_settings()
    o = vision.status(st["ollama_url"])
    if not o["ok"]:
        return jsonify({"error": {"message": "Bidline's local model is not running."}}), 503
    model = b.get("model") if b.get("model") in o["models"] else st["vision_model"]
    try:
        r = requests.post(st["ollama_url"].rstrip("/") + "/api/chat", timeout=min(int(st.get("vision_timeout_s") or 300), 600),
                          json={"model": model, "messages": msgs, "stream": False,
                                "options": {"temperature": 0, "num_ctx": 8192, "num_predict": max(16, min(int(b.get("max_tokens") or 700), 4000))}})
        r.raise_for_status()
        text = (r.json().get("message") or {}).get("content") or ""
    except Exception as ex:  # noqa: BLE001
        return jsonify({"error": {"message": f"The local model did not answer: {ex}"}}), 502
    return jsonify({"model": model, "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}]})

# ---------------- spoken commands: the speech recogniser inside Bidline (speech.py) ----------------
def _own_page():
    """Sound is only taken from one of Bidline's own pages or a program on this computer."""
    origin = request.headers.get("Origin")
    if origin and origin.split("://", 1)[-1] != request.host:
        return err("Only Bidline's own pages and programs on this computer may use the speech recogniser.", 403)
    return None

@app.get("/api/speech")
def speech_status():
    return jsonify(speech.status())

@app.post("/api/speech/setup")
def speech_setup():
    bad = _own_json()
    if bad:
        return bad
    try:
        return jsonify(speech.setup())
    except ValueError as ex:
        return err(str(ex), 409)

@app.post("/api/speech/inference")
def speech_inference():
    """A short WAV recording in, the words out: the same request and answer as a whisper.cpp server's /inference."""
    bad = _own_page()
    if bad:
        return bad
    if (request.content_length or 0) > speech.MAX_BYTES + 65536:
        return err("That recording is too long for a spoken command.", 413)
    f = request.files.get("file")
    if not f:
        return err("Send the recording as a WAV file in a form field named file.", 400)
    try:
        return jsonify({"text": speech.recognise(f.read(speech.MAX_BYTES + 1))})
    except ValueError as ex:
        return err(str(ex), 409 if "not set up" in str(ex) else 400)

@app.get("/api/workbench/agent")
def agent_status():
    return jsonify(agentserver.status())

@app.post("/api/workbench/agent/setup")
def agent_setup():
    bad = _own_json()
    if bad:
        return bad
    try:
        return jsonify(agentserver.setup())
    except ValueError as ex:
        return err(str(ex), 409)

# ---------------- the message thread between an agent on this project and the person in the Workbench ----------------
def _thread_read(pid):
    try:
        with open(store.project_path(pid, "workbench_thread.json"), encoding="utf-8") as f:
            t = json.load(f)
        if isinstance(t, dict) and isinstance(t.get("messages"), list):
            return t
    except (OSError, ValueError):
        pass
    return {"open": False, "messages": []}

@app.get("/api/projects/<pid>/workbench/thread")
def thread_get(pid):
    """The thread an agent opened from the agent server (its assistant_open, assistant_say, assistant_listen)."""
    p, e = _proj(pid)
    if e:
        return e
    t = _thread_read(pid)
    return jsonify({"open": bool(t.get("open")), "title": t.get("title") or "", "messages": t["messages"][-200:]})

@app.post("/api/projects/<pid>/workbench/thread")
def thread_post(pid):
    """The person's reply. It is only kept: the agent reads it when it next listens."""
    bad = _own_json()
    if bad:
        return bad
    p, e = _proj(pid)
    if e:
        return e
    words = str((request.get_json(silent=True) or {}).get("text") or "").strip()[:4000]
    if not words:
        return err("Write the message first.", 400)
    t = _thread_read(pid)
    if not t.get("open"):
        return err("No agent has opened a thread on this project.", 409)
    t["messages"].append({"id": uuid.uuid4().hex[:8], "from": "person", "text": words, "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    t["messages"] = t["messages"][-200:]
    path = store.project_path(pid, "workbench_thread.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(t, f)
    os.replace(path + ".tmp", path)
    return jsonify({"open": True, "title": t.get("title") or "", "messages": t["messages"]})

@app.get("/api/projects/<pid>/workbench/agent")
def agent_for_project(pid):
    p, e = _proj(pid)
    if e:
        return e
    s = agentserver.running(pid)
    return jsonify({"status": agentserver.status(), "connection": agentserver.connection(pid), "running": bool(s), "staged": bool(s and s.staged),
                    "tools": [t["name"] for t in s.tools] if s else [], "out_folder": store.project_path(pid, "workbench_out")})

@app.post("/api/projects/<pid>/workbench/agent/start")
def agent_start(pid):
    """Start the agent server on this project (or start it again) and say what it opened."""
    bad = _own_json()
    if bad:
        return bad
    p, e = _proj(pid)
    if e:
        return e
    d = request.get_json(silent=True) or {}
    try:
        s = agentserver.session(p, staged=bool(d.get("staged")), fresh=True)
        opened = s.call("open_plans", {})
    except agentserver.AgentError as ex:
        return err(str(ex), 409)
    if not opened["ok"]:
        agentserver.stop(pid)
        return err(opened["text"], 409)
    return jsonify({"tools": s.tools, "staged": s.staged, "opened": opened["json"]})

@app.post("/api/projects/<pid>/workbench/agent/call")
def agent_call(pid):
    """Call one tool of the agent server on this project: {"name": ..., "arguments": {...}}. It is started if it is not running."""
    bad = _own_json()
    if bad:
        return bad
    p, e = _proj(pid)
    if e:
        return e
    d = request.get_json(silent=True) or {}
    if not isinstance(d.get("name"), str) or not d["name"]:
        return err("Name the tool to call: {\"name\": \"open_plans\", \"arguments\": {}}")
    try:
        s = agentserver.running(pid) or agentserver.session(p)
        return jsonify(s.call(d["name"], d.get("arguments")))
    except agentserver.AgentError as ex:
        return err(str(ex), 409)

@app.post("/api/projects/<pid>/workbench/agent/stop")
def agent_stop(pid):
    bad = _own_json()
    if bad:
        return bad
    agentserver.stop(pid)
    return jsonify({"stopped": True})

# ---------------- visual takeoff ----------------
def _remeasure(p, pid):
    p["takeoff"] = engine.build_takeoff(p)
    engine.compute(p)
    forecast.build(p)
    store.save_project(p)
    return jsonify(p)

@app.post("/api/projects/<pid>/measures")
def add_measure(pid):
    p, e = _proj(pid)
    if e:
        return e
    d = request.get_json(force=True) or {}
    if d.get("kind") not in measure.BASE_UNIT or not d.get("points") or not any(s["id"] == d.get("sid") for s in p["sheets"]):
        return err("A measurement needs a sheet, a kind (length, area or count) and points")
    m = measure.new(d["sid"], d["kind"], d["points"], d.get("code") or "OTHER", d.get("conv", ""), d.get("label", ""), d.get("color", ""))
    p.setdefault("measures", []).append(m)
    return _remeasure(p, pid)

@app.put("/api/projects/<pid>/measures/<mid>")
def put_measure(pid, mid):
    p, e = _proj(pid)
    if e:
        return e
    m = next((m for m in p.get("measures") or [] if m["id"] == mid), None)
    if not m:
        return err("Measurement not found", 404)
    d = request.get_json(force=True) or {}
    for k in ("code", "conv", "label", "color"):
        if k in d:
            m[k] = str(d[k] or "")[:80]
    if d.get("points"):
        m["points"] = [[round(float(x), 2), round(float(y), 2)] for x, y in d["points"]]
    return _remeasure(p, pid)

@app.delete("/api/projects/<pid>/measures/<mid>")
def del_measure(pid, mid):
    p, e = _proj(pid)
    if e:
        return e
    p["measures"] = [m for m in p.get("measures") or [] if m["id"] != mid]
    return _remeasure(p, pid)

@app.get("/api/measure/conversion")
def measure_conversion():
    return jsonify(measure.conversion(request.args.get("base", "LF"), request.args.get("unit", "LF")))

@app.put("/api/projects/<pid>/sheets/<sid>/calibrate")
def calibrate(pid, sid):
    """Scale from two points on the sheet and the real distance between them."""
    p, e = _proj(pid)
    if e:
        return e
    d = request.get_json(force=True) or {}
    feet = measure.parse_value(d.get("distance"))
    ppf = measure.calibrate(d.get("points") or [], feet)
    if not ppf:
        return err("Click two points and enter the real distance between them (for example 25 or 12'-6\").")
    s = next(s for s in p["sheets"] if s["id"] == sid)
    s["ppf"], s["scale"] = round(ppf, 4), f"calibrated: {feet:g} ft = {measure.math.dist(*d['points']):.0f} pt (set by you)"
    s["notes"] = [n for n in s["notes"] if not n.startswith("No scale note")]
    if engine.scan_again(p, pid, s):            # a scan has no walls until it has a scale
        p["takeoff"] = engine.build_takeoff(p)
    return _remeasure(p, pid)

# ---------------- forecast ----------------
@app.get("/api/projects/<pid>/forecast")
def get_forecast(pid):
    p, e = _proj(pid)
    if e:
        return e
    f = forecast.build(p)
    store.save_project(p)
    return jsonify(f)

@app.put("/api/projects/<pid>/forecast")
def put_forecast(pid):
    p, e = _proj(pid)
    if e:
        return e
    d = request.get_json(force=True) or {}
    cfg = p.setdefault("forecast_cfg", {})
    for k in ("baseline", "retainage_pct", "pay_lag_months"):
        if k in d:
            cfg[k] = d[k]
    f = forecast.build(p)
    store.save_project(p)
    return jsonify(f)

@app.get("/api/projects/<pid>/forecast/pcos")
def forecast_pcos(pid):
    p, e = _proj(pid)
    if e:
        return e
    forecast.build(p)
    return jsonify(forecast.estimator_pcos(p))

# ---------------- Excel: register and review, scope sheets, estimate ----------------
def _xlsx(data, name):
    return send_file(io.BytesIO(data), as_attachment=True, download_name=name,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

def _fname(p, what):
    base = "".join(c for c in p["info"].get("name", "project") if c.isalnum() or c in " -_").strip() or "project"
    return f"{base} - {what}.xlsx"

@app.get("/api/projects/<pid>/register.xlsx")
def register_xlsx(pid):
    p, e = _proj(pid)
    if e:
        return e
    if not p.get("docs"):
        return err("Read the documents first.")
    scope.build(p, pid)
    return _xlsx(docexport.register(p), _fname(p, "Document register and review"))

@app.get("/api/projects/<pid>/scope.xlsx")
def scope_xlsx(pid):
    p, e = _proj(pid)
    if e:
        return e
    scope.build(p, pid)
    return _xlsx(docexport.scope_sheets(p), _fname(p, "Trade scope sheets"))

@app.get("/api/projects/<pid>/estimate.xlsx")
def estimate_xlsx(pid):
    p, e = _proj(pid)
    if e:
        return e
    forecast.build(p)
    return _xlsx(docexport.estimate(p), _fname(p, "Estimate"))

@app.get("/api/ocr")
def ocr_info():
    return jsonify(docintel.ocr_status())

# ---------------- GC modules ----------------
def _done(p):
    gc_tools.refresh(p)
    store.save_project(p)
    return jsonify(p)

def _ai_ready():
    st = store.get_settings()
    o = vision.status(st["ollama_url"])
    return o["ok"] and any(m.split(":")[0] == st["vision_model"].split(":")[0] for m in o["models"])

@app.get("/api/projects/<pid>/leveling")
def leveling(pid):
    p = store.load_project(pid)
    return jsonify({"packages": gc_tools.level(p), "summary": gc_tools.bid_summary(p),
                    "names": {**{k: n for k, n, _ in gc_tools.PACKAGES}, **trades.names()}})

@app.post("/api/projects/<pid>/bids")
def add_bid(pid):
    p = store.load_project(pid)
    gc_tools.add_bid(p, request.get_json(force=True) or {})
    return _done(p)

@app.post("/api/projects/<pid>/bids/extract")
def extract_bid(pid):
    """Read a pasted proposal: the local AI when it is running (with the proposals you corrected as worked examples),
    otherwise Bidline's own proposal reader. What it read goes with the bid, so a correction later teaches the reader."""
    b = request.get_json(force=True) or {}
    text, p = b.get("text", ""), store.load_project(pid)
    if not text.strip():
        return err("Paste the proposal text first.")
    if _ai_ready():
        try:
            out = gc_tools.extract_bid(p, text, b.get("package"))
            out["reader"] = "ai"
        except Exception:
            out = gc_tools.read_bid(p, text, b.get("package"))
    else:
        out = gc_tools.read_bid(p, text, b.get("package"))
    out["source_text"] = text[:12000]
    out["read"] = {"bidder": out["bidder"], "amount": out["amount"], "exclusions": out["exclusions_text"]}
    return jsonify(out)

@app.put("/api/projects/<pid>/bids/<bid>")
def put_bid(pid, bid):
    p = store.load_project(pid)
    upd = request.get_json(force=True) or {}
    b = next(x for x in p.get("bids", []) if x["id"] == bid)
    if upd.get("selected"):
        for x in p["bids"]:
            if x["package"] == b["package"]:
                x["selected"] = False
    for k in ("bidder", "amount", "includes", "excludes", "exclusions_text", "notes", "selected", "alternates"):
        if k in upd:
            b[k] = gc_tools._num(upd[k]) if k == "amount" else upd[k]
    if b.get("source_text") and b.get("read") and any(k in upd for k in ("bidder", "amount", "exclusions_text")):
        # a reading corrected by hand: the proposal reader learns the words it missed, the local AI a worked example
        right = {"bidder": b["bidder"], "amount": b["amount"], "exclusions": b.get("exclusions_text") or [], "alternates": [], "valid_days": None}
        wrong = {"bidder": b["read"].get("bidder"), "amount": b["read"].get("amount"), "exclusions": b["read"].get("exclusions") or [], "alternates": []}
        if (right["bidder"], right["amount"]) != (wrong["bidder"], wrong["amount"]) or right["exclusions"] != wrong["exclusions"]:
            try:
                readers.learn_from("proposal", b["source_text"], wrong, right, "correction")
                b["read"] = {"bidder": b["bidder"], "amount": b["amount"], "exclusions": right["exclusions"]}
            except Exception:
                pass
    return _done(p)

@app.delete("/api/projects/<pid>/bids/<bid>")
def del_bid(pid, bid):
    p = store.load_project(pid)
    p["bids"] = [x for x in p.get("bids", []) if x["id"] != bid]
    return _done(p)

@app.post("/api/projects/<pid>/rfis/draft")
def draft_rfis(pid):
    p = store.load_project(pid)
    used_ai = False
    drafts = gc_tools.rfi_candidates(p)
    if _ai_ready() and drafts:
        try:
            drafts = gc_tools.ai_rfis(p) or drafts
            used_ai = True
        except Exception:
            pass
    n = gc_tools.add_rfis(p, drafts, "AI draft" if used_ai else "drawing flag")
    gc_tools.refresh(p)
    store.save_project(p)
    return jsonify({"added": n, "ai": used_ai, "project": p})

@app.post("/api/projects/<pid>/rfis")
def add_rfi(pid):
    p = store.load_project(pid)
    d = request.get_json(force=True) or {}
    gc_tools.add_rfis(p, [d], "manual")
    return _done(p)

@app.put("/api/projects/<pid>/rfis/<rid>")
def put_rfi(pid, rid):
    p = store.load_project(pid)
    r = next(x for x in p.get("rfis", []) if x["id"] == rid)
    for k in ("subject", "question", "sheet", "status", "due", "answer", "cost_impact"):
        if k in (request.json or {}):
            r[k] = request.json[k]
    return _done(p)

@app.delete("/api/projects/<pid>/rfis/<rid>")
def del_rfi(pid, rid):
    p = store.load_project(pid)
    p["rfis"] = [x for x in p.get("rfis", []) if x["id"] != rid]
    return _done(p)

@app.post("/api/projects/<pid>/cos")
def add_co(pid):
    p = store.load_project(pid)
    gc_tools.add_co(p, request.get_json(force=True) or {}, "manual")
    return _done(p)

@app.post("/api/projects/<pid>/cos/draft")
def draft_co(pid):
    if not _ai_ready():
        return err("The local AI is not running. Build the change order line by line instead.", 503)
    p = store.load_project(pid)
    try:
        d = gc_tools.ai_co(p, (request.get_json(force=True) or {}).get("description", ""))
    except Exception as e:
        return err(f"The local AI could not price that change: {e}", 503)
    gc_tools.add_co(p, d, "AI draft")
    return _done(p)

@app.put("/api/projects/<pid>/cos/<cid>")
def put_co(pid, cid):
    p = store.load_project(pid)
    c = next(x for x in p.get("cos", []) if x["id"] == cid)
    for k in ("title", "description", "reason", "status", "lines", "lump", "lump_note", "days", "markup_pct"):
        if k in (request.json or {}):
            c[k] = request.json[k]
    return _done(p)

@app.delete("/api/projects/<pid>/cos/<cid>")
def del_co(pid, cid):
    p = store.load_project(pid)
    p["cos"] = [x for x in p.get("cos", []) if x["id"] != cid]
    return _done(p)

@app.put("/api/projects/<pid>/submittals/<path:csi>")
def put_submittal(pid, csi):
    p = store.load_project(pid)
    p.setdefault("submittal_status", {})[csi] = {"status": (request.get_json(force=True) or {}).get("status", "not submitted"),
                                                  "date": time.strftime("%Y-%m-%d")}
    return _done(p)

@app.post("/api/projects/<pid>/assistant")
def assistant(pid):
    if not _ai_ready():
        return err("The local AI is not running. Start Ollama (see Local AI setup) to chat.", 503)
    p = store.load_project(pid)
    try:
        reply = gc_tools.chat(p, (request.get_json(force=True) or {}).get("messages", []))
    except Exception as e:
        return err(f"The local AI did not answer: {e}", 503)
    return jsonify({"reply": reply})

# ---------------- machine learning ----------------
@app.get("/api/ml")
def ml_status():
    con = store.db()
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("price_history", "lead_history", "corrections", "symbol_library")}
    lib = [dict(r) for r in con.execute("SELECT signature, code, uses, updated FROM symbol_library ORDER BY updated DESC LIMIT 200")]
    con.close()
    return jsonify({"info": ml.model_info(), "counts": counts, "corrections": ml.correction_table(), "library": lib,
                    "materials": sorted(({"key": k, "desc": m["desc"], "unit": m["unit"]} for k, m in ml.catalog().items()), key=lambda x: x["desc"])})

@app.post("/api/ml/train")
def ml_train():
    return jsonify(ml.train())

@app.post("/api/ml/import")
def ml_import():
    kind = request.form.get("kind", "price")
    f = request.files.get("file")
    if not f:
        return err("Choose a file")
    try:
        rows = ml.rows_from_file(f.filename, f.read(), kind, request.form.get("state", ""))
    except ValueError as e:
        return err(str(e))
    except Exception:
        return err("That file could not be read: use a CSV, an Excel workbook (.xlsx) or a supplier quote PDF.")
    skip = ("skip_far" in request.form) if "skip_far_sent" in request.form else True
    res = ml.import_records(rows, kind, request.form.get("state", "US"), skip_outliers=skip)
    return jsonify(res)

@app.post("/api/ml/alias")
def ml_alias():
    """A match corrected on the Models page: this description is that material (or no catalog item)."""
    d = request.get_json(force=True) or {}
    if not str(d.get("desc") or "").strip():
        return err("No description")
    n = ml.add_alias(d["desc"], d.get("key") or "", "correction")
    return jsonify({"ok": True, "norm": n})

# ---------------- AI learning: practice sets scored against their answer keys, and teaching from the key (learnlab.py) ----------------
@app.get("/api/learn")
def learn_overview():
    out = learnlab.overview()
    out["ai_ready"] = readers.ai_ready()
    return jsonify(out)

@app.post("/api/learn/sets")
def learn_new_set():
    d = request.get_json(force=True) or {}
    try:
        return jsonify(learnlab.new_set(d.get("track"), d.get("level"), d.get("seed")))
    except ValueError as e:
        return err(str(e))

@app.get("/api/learn/sets/<sid>")
def learn_get_set(sid):
    try:
        return jsonify(learnlab.get_set(sid))
    except FileNotFoundError:
        return err("Practice set not found", 404)

@app.delete("/api/learn/sets/<sid>")
def learn_delete_set(sid):
    learnlab.delete_set(sid)
    return jsonify({"ok": True})

@app.get("/api/learn/sets/<sid>/download")
def learn_download(sid):
    try:
        data, name = learnlab.set_zip(sid)
    except FileNotFoundError:
        return err("Practice set not found", 404)
    return send_file(io.BytesIO(data), as_attachment=True, download_name=name, mimetype="application/zip")

@app.get("/api/learn/sets/<sid>/files/<path:name>")
def learn_file(sid, name):
    try:
        m = learnlab.get_set(sid)
    except FileNotFoundError:
        return err("Practice set not found", 404)
    if name not in m["files"]:
        return err("No such file", 404)
    return send_from_directory(os.path.join(learnlab._set_dir(sid), "files"), name)

@app.post("/api/learn/sets/<sid>/run")
def learn_run(sid):
    d = request.get_json(force=True) or {}
    try:
        return jsonify(learnlab.start_run(sid, bool(d.get("ai"))))
    except FileNotFoundError:
        return err("Practice set not found", 404)

@app.get("/api/learn/jobs/<jid>")
def learn_job(jid):
    j = learnlab.JOBS.get(jid)
    if not j:
        return err("No such run", 404)
    return jsonify({k: v for k, v in j.items() if k != "started"} | {"elapsed": round(time.time() - j["started"], 1)})

@app.post("/api/learn/sets/<sid>/teach")
def learn_teach(sid):
    try:
        return jsonify(learnlab.teach(sid))
    except FileNotFoundError:
        return err("Practice set not found", 404)
    except ValueError as e:
        return err(str(e))

@app.get("/api/learn/memory")
def learn_memory():
    return jsonify(learnlab.memory())

@app.delete("/api/learn/memory/<kind>/<path:ident>")
def learn_forget(kind, ident):
    try:
        learnlab.forget(kind, ident)
    except ValueError as e:
        return err(str(e))
    return jsonify({"ok": True})

@app.post("/api/learn/memory/forget-practice")
def learn_forget_practice():
    return jsonify({"removed": learnlab.forget_practice()})

@app.get("/api/ml/template/<kind>.csv")
def template(kind):
    if kind == "lead":
        body = "Description,Lead Weeks,Qty,Date\nPanelboard 225A,22,1,2026-10-01\nLED downlight,9,40,2026-09-15\n"
    else:
        body = "Description,Unit,Unit Cost,Qty,State,Date\n5/8 Type X drywall,SF,0.52,8000,NJ,2026-10-01\n3-5/8 20ga stud,LF,0.81,1500,NJ,2026-10-01\n"
    return Response(body, mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={kind}_history_template.csv"})

# ---------------- desktop app (desktop.py) ----------------
# Pages get the Bidline icon. When desktop.py shows Bidline in an Edge app window rather than its own native window, it sets
# AUTOSTOP: each page then reports while it is open, and the server stops a few seconds after the last one closes.
AUTOSTOP = False
_SESSIONS = {}
_SEEN = [False]
_ICON = b'<link rel="icon" href="/static/bidline.ico">'
_BEAT = (b'<script>(()=>{const s=Math.random().toString(36).slice(2),a=()=>fetch("/api/alive?sid="+s,{method:"POST",keepalive:true}).catch(()=>{});'
         b'a();setInterval(a,30000);addEventListener("pageshow",a);document.addEventListener("visibilitychange",()=>{if(!document.hidden)a()});'
         b'addEventListener("pagehide",()=>navigator.sendBeacon("/api/bye?sid="+s));})();</script>')

@app.post("/api/alive")
def page_alive():
    sid = request.args.get("sid", "")[:40]
    if sid:
        _SESSIONS[sid] = time.time()
        _SEEN[0] = True
    return ("", 204)

@app.post("/api/bye")
def page_bye():
    _SESSIONS.pop(request.args.get("sid", "")[:40], None)
    return ("", 204)

@app.after_request
def _page_extras(resp):
    if request.path in ("/", "/walls/", "/datacenter/", "/gc/", "/framing/", "/controls/", "/retail/", "/finance/", "/modeler/", "/drawings/") and resp.status_code == 200 and resp.mimetype == "text/html":
        resp.direct_passthrough = False
        body = resp.get_data()
        if b'rel="icon"' not in body:
            body = body.replace(b"</head>", _ICON + b"</head>", 1)
        if AUTOSTOP:
            body = body.replace(b"</body>", _BEAT + b"</body>", 1)
            resp.headers["Cache-Control"] = "no-store"
        resp.set_data(body)
    return resp

def start_watchdog():
    def run():
        last, empty = time.time(), None
        while True:
            time.sleep(2)
            now = time.time()
            if now - last > 30:   # the computer slept: give every open window time to report again
                for k in list(_SESSIONS):
                    _SESSIONS[k] = now
            last = now
            for k, t in list(_SESSIONS.items()):
                if now - t > 180:   # a window that stopped reporting
                    _SESSIONS.pop(k, None)
            busy = any(j.get("status") == "running" for j in engine.JOBS.values())
            if _SEEN[0] and not _SESSIONS and not busy:
                empty = empty or now
                if now - empty > 10:
                    os._exit(0)
            else:
                empty = None
    threading.Thread(target=run, daemon=True).start()

def main():
    port = int(os.environ.get("BIDLINE_PORT", "8765"))
    if "--no-browser" not in sys.argv:
        threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    threading.Thread(target=lambda: ml.bundle(), daemon=True).start()   # trains the seed models on first run
    print(f"Bidline Offline running at http://127.0.0.1:{port}  (close this window to stop)")
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)

if __name__ == "__main__":
    main()
