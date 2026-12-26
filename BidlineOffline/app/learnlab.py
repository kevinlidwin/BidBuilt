"""The AI learning page: practice sets, runs scored against their answer keys, and teaching from the key.

  new_set(track, level)   generate a practice set (learngen) into learning/sets/<id>/
  start_run(set_id, ai)   score the set in the background: the ML tracks import it into a run's own learning store and
                          train a run's own models (your records and models are never touched); the document tracks read
                          every document with the rule-based reader, and with the local AI when asked and it is running
  teach(set_id)           correct what the latest run got wrong from the answer key: matches, unit conversions, cues and
                          worked examples (readers.py). Run the set again, or a new set, to see the difference.
  memory()                everything Bidline has learned from corrections, to review or forget
"""
import datetime as dt, io, json, math, os, random, shutil, threading, time, uuid, zipfile
import store

ROOT = os.path.join(store.USER_DIR, "learning")
SETS = os.path.join(ROOT, "sets")
RUNS = os.path.join(ROOT, "runs")
HISTORY = os.path.join(ROOT, "history.json")
JOBS = {}
_lock = threading.RLock()
TASK = {"quotes": "quote", "proposals": "proposal", "specs": "spec"}


def _j(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return default


def _w(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, default=str)
    os.replace(tmp, path)


def _set_dir(sid):
    safe = "".join(c for c in str(sid) if c.isalnum() or c in "-_")
    return os.path.join(SETS, safe)


# ------------------------------------------------------------------ practice sets
def new_set(track, level, seed=None):
    import learngen
    seed = int(seed) if seed not in (None, "") else random.randrange(1, 10 ** 6)
    out = learngen.generate(track, level, seed)
    sid = f"{track}-{level}-{time.strftime('%Y%m%d-%H%M%S')}-{seed % 1000:03d}"
    d = _set_dir(sid)
    os.makedirs(os.path.join(d, "files"), exist_ok=True)
    names = []
    for name, data in out["files"]:
        if name == "Answer key.json":
            continue
        with open(os.path.join(d, "files", name), "wb") as f:
            f.write(data)
        names.append(name)
    _w(os.path.join(d, "key.json"), out["key"])
    meta = {"id": sid, "track": track, "level": level, "seed": seed, "created": time.strftime("%Y-%m-%d %H:%M"), "files": names,
            "items": len(out["key"].get("rows") or out["key"].get("docs") or [])}
    _w(os.path.join(d, "meta.json"), meta)
    return meta


def get_set(sid):
    d = _set_dir(sid)
    meta = _j(os.path.join(d, "meta.json"))
    if not meta:
        raise FileNotFoundError(sid)
    meta["runs"] = _j(os.path.join(d, "runs.json"), [])
    return meta


def list_sets():
    out = []
    if os.path.isdir(SETS):
        for sid in sorted(os.listdir(SETS), reverse=True):
            try:
                m = get_set(sid)
            except FileNotFoundError:
                continue
            last = m["runs"][-1] if m["runs"] else None
            m["last"] = {k: last.get(k) for k in ("when", "score", "ai_score", "summary", "taught")} if last else None
            m.pop("runs")
            out.append(m)
    return out


def delete_set(sid):
    d = _set_dir(sid)
    if os.path.isdir(d) and os.path.dirname(d) == SETS:
        shutil.rmtree(d)


def set_zip(sid):
    """The set's files, its answer key as a workbook, and a short read-me."""
    m = get_set(sid)
    d = _set_dir(sid)
    key = _j(os.path.join(d, "key.json"), {})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n in m["files"]:
            z.write(os.path.join(d, "files", n), n)
        z.writestr("Answer key.xlsx", key_workbook(m, key))
        import learngen
        t = learngen.TRACKS[m["track"]]
        z.writestr("Read me.txt", f"{t['label']} — {m['level']}\r\n{t['levels'][m['level']]}\r\n\r\nIt practises: {t['reads']}.\r\n"
                                  f"Run it on Bidline's AI learning page, or import the data files on ML models / read the documents in a project.\r\n\r\n{learngen.NOTE}\r\n")
    return buf.getvalue(), f"{t['label']} - {m['level']} ({m['id'][-10:]}).zip"


def key_workbook(meta, key):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Answer key"
    H = Font(name="Arial", bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1E3A5F")
    rows = []
    if key.get("kind") in ("price", "lead"):
        heads = ["Line", "Material key", "True value", "State", "Date", "Qty", "Problem"]
        for r in key["rows"]:
            rows.append([r.get("line"), r.get("key") or "(not in catalog)", r.get("cost", r.get("weeks")), r.get("state", ""), r.get("date", ""),
                         r.get("qty", ""), r.get("trap", "")])
    elif key.get("kind") == "quotes":
        heads = ["Document", "Vendor", "Date", "Valid (days)", "Ship-to state", "Line", "Material key", "Qty", "Unit", "Unit price", "Note"]
        for d in key["docs"]:
            k = d["key"]
            for i, ln in enumerate(k["lines"], 1):
                rows.append([d["file"], k["vendor"], k["date"], k["valid_days"], k["state"], ln["desc"], ln.get("key") or "", ln["qty"], ln["unit"],
                             ln["unit_price"], ln.get("trap") or ln.get("kind")])
    elif key.get("kind") == "proposals":
        heads = ["Document", "Bidder", "Base bid", "Alternates", "Exclusions", "Valid (days)"]
        for d in key["docs"]:
            k = d["key"]
            rows.append([d["file"], k["bidder"], k["amount"], "; ".join(f"{a['desc']}: {a['amount']:+,.0f}" for a in k["alternates"]),
                         "; ".join(k["exclusions"]), k["valid_days"]])
    else:
        heads = ["Document", "Section", "Standards", "Facts", "Submittals"]
        for d in key["docs"]:
            k = d["key"]
            rows.append([d["file"], k["section"], ", ".join(k["standards"]), "; ".join(f"{a} = {b}" for a, b in k["facts"].items()), "; ".join(k["submittals"])])
    for j, h in enumerate(heads, 1):
        c = ws.cell(1, j, h)
        c.font, c.fill = H, fill
        ws.column_dimensions[c.column_letter].width = 16 if j > 2 else 34
    for i, r in enumerate(rows, 2):
        for j, v in enumerate(r, 1):
            ws.cell(i, j, v).font = Font(name="Arial")
    ws.freeze_panes = "B2"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


# ------------------------------------------------------------------ runs (in the background)
def start_run(sid, use_ai=False):
    get_set(sid)
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = {"id": jid, "set": sid, "status": "running", "step": "Starting", "started": time.time()}

    def go():
        try:
            res = run(sid, use_ai, lambda m: JOBS[jid].update(step=m))
            JOBS[jid].update(status="done", result=res, step="Done")
        except Exception as e:  # report it on the page
            JOBS[jid].update(status="error", error=f"{type(e).__name__}: {e}")
    threading.Thread(target=go, daemon=True).start()
    return JOBS[jid]


def run(sid, use_ai=False, step=lambda m: None):
    m = get_set(sid)
    d = _set_dir(sid)
    key = _j(os.path.join(d, "key.json"))
    t0 = time.time()
    if m["track"] in ("prices", "leads"):
        res = _run_ml(m, d, key, step)
    else:
        res = _run_docs(m, d, key, use_ai, step)
    res.update({"when": time.strftime("%Y-%m-%d %H:%M"), "seconds": round(time.time() - t0, 1), "taught": len(m["runs"]) > 0 and any(r.get("taught_after") for r in m["runs"])})
    runs = m["runs"] + [res]
    _w(os.path.join(d, "runs.json"), runs[-12:])
    with _lock:
        h = _j(HISTORY, [])
        h.append({"set": sid, "track": m["track"], "level": m["level"], "when": res["when"], "score": res["score"], "ai_score": res.get("ai_score"),
                  "after_teaching": res["taught"]})
        _w(HISTORY, h[-400:])
    return res


def _pct(a, b):
    return round(100.0 * a / b, 1) if b else None


def _run_ml(m, d, key, step):
    import learngen, ml
    kind = "price" if m["track"] == "prices" else "lead"
    fname = m["files"][0]
    with open(os.path.join(d, "files", fname), "rb") as f:
        data = f.read()
    rows = ml.rows_from_file(fname, data, kind)
    rid = uuid.uuid4().hex[:8]
    rdir = os.path.join(RUNS, rid)
    os.makedirs(rdir, exist_ok=True)
    try:
        step("Importing into a practice copy of the learning store")
        db = os.path.join(rdir, "learning.sqlite")
        imp = ml.import_records(rows, kind, key.get("default_state") or "US", db_path=db, skip_outliers=True, detail=True)
        truth = {t["line"]: t for t in key["rows"]}
        items, match_ok, match_n, clean_ok, clean_n = [], 0, 0, 0, 0
        for i, o in enumerate(imp["rows"]):
            t = key["rows"][i] if i < len(key["rows"]) else {}
            trap = t.get("trap") or ""
            want = t.get("key")
            got = o.get("key")
            ok_match = True if o["status"] in ("duplicate", "blank") else ((got == want) if want else (got is None))
            if o["status"] not in ("duplicate", "blank") or not want:
                match_n += 1
                match_ok += ok_match
            handled = None
            if kind == "price":
                if trap == "unit":
                    handled = bool(o.get("converted")) and o.get("cost") and abs(o["cost"] / t["cost"] - 1) < 0.25 or o["status"] == "price far off"
                elif trap == "decimal":
                    handled = o["status"] == "price far off"
                elif trap == "duplicate":
                    handled = o["status"] == "duplicate"
                elif trap == "no price":
                    handled = o["status"] == "no price"
                elif trap == "us date":
                    handled = o.get("date") == t.get("date")
            else:
                if trap in ("range", "stock", "days", "tbd"):
                    handled = (o.get("weeks") is None and t.get("weeks") is None) or (o.get("weeks") is not None and t.get("weeks") is not None and abs(o["weeks"] - t["weeks"]) < 0.15)
            if handled is not None:
                clean_n += 1
                clean_ok += bool(handled)
            if not ok_match or handled is False:
                items.append({"line": t.get("line", i + 1), "desc": str(rows[i].get(imp["columns"].get("desc"), ""))[:60], "want": want or "not in catalog",
                              "got": got or ("left out" if o["status"] == "unmatched" else "—"), "problem": trap or "match", "status": o["status"],
                              "handled": handled, "match_ok": ok_match})
        step("Training practice models (about 20 seconds)")
        model = os.path.join(rdir, "models.joblib")
        ml.train(db_path=db, model_file=model)
        base = baseline_model(step)
        step("Comparing the models with the practice world's true values")
        before, after, cover = _probe(kind, key, base, model)
        model_score = max(0.0, 100.0 - after) if after is not None else None
        parts = [x for x in (_pct(match_ok, match_n), _pct(clean_ok, clean_n) if clean_n else None, model_score) if x is not None]
        res = {"score": round(sum(parts) / len(parts), 1) if parts else 0, "matching": _pct(match_ok, match_n), "cleanup": _pct(clean_ok, clean_n),
               "cleanup_n": clean_n, "model_before": before, "model_after": after, "p90_coverage": cover, "added": imp["added"],
               "skipped": imp["skipped"], "converted": imp["converted"], "items": items[:300], "wrong": len(items),
               "summary": (f"Matched {_pct(match_ok, match_n)}% of the rows to the right material"
                           + (f"; handled {clean_ok} of {clean_n} problem rows" if clean_n else "")
                           + (f"; the {'price' if kind == 'price' else 'lead-time'} model went from {before}% to {after}% off the true values" if before is not None else ""))}
        return res
    finally:
        shutil.rmtree(rdir, ignore_errors=True)


BASELINE = os.path.join(ROOT, "baseline.joblib")


def baseline_model(step=lambda m: None):
    """The models trained on the reference catalog alone: what a practice run is compared with."""
    import ml
    if os.path.exists(BASELINE):
        try:
            b = ml.bundle(BASELINE)
            if set(b["info"].get("catalog_keys") or []) == set(ml.model_catalog()):
                return BASELINE
        except Exception:
            pass
    step("Training the reference models once (about 20 seconds)")
    os.makedirs(ROOT, exist_ok=True)
    tmpdb = os.path.join(ROOT, f"baseline-{uuid.uuid4().hex[:6]}.sqlite")
    try:
        ml.train(db_path=tmpdb, model_file=BASELINE)
    finally:
        try:
            os.remove(tmpdb)
        except OSError:
            pass
    return BASELINE


def _probe(kind, key, base, model):
    """Median % error at the practice world's true values: each material in the set, in its most common states, at the
    set's latest date and a typical quantity. Leads: p50 error, and the share of the set's own leads at or under p90."""
    import learngen, ml
    cat = ml.catalog()
    good = [t for t in key["rows"] if t.get("key") and t.get("trap") not in ("decimal", "no price")]
    if not good:
        return None, None, None
    keys = sorted({t["key"] for t in good})
    if kind == "price":
        states = [s for s, _ in sorted(((s, sum(1 for t in good if t.get("state") == s)) for s in {t.get("state") for t in good if t.get("state")}), key=lambda x: -x[1])][:4]
        date = max(t["date"] for t in good)
        d = dt.date.fromisoformat(date)
        errs = {"base": [], "run": []}
        for st in states:
            reqs = [(k, learngen.typical_qty(cat[k])) for k in keys]
            pb = ml.predict_materials(reqs, st, date, model_file=base)
            pr = ml.predict_materials(reqs, st, date, model_file=model)
            for k, q in reqs:
                tv = learngen.true_price(cat[k], st, q, d)
                errs["base"].append(abs(pb[k][0] / tv - 1))
                errs["run"].append(abs(pr[k][0] / tv - 1))
        med = lambda a: round(100 * sorted(a)[len(a) // 2], 1)
        return med(errs["base"]), med(errs["run"]), None
    date = max(t["date"] for t in good)
    d = dt.date.fromisoformat(date)
    reqs = [(k, learngen.typical_qty(cat[k])) for k in keys]
    pb = ml.predict_materials(reqs, "US", date, model_file=base)
    pr = ml.predict_materials(reqs, "US", date, model_file=model)
    eb, er = [], []
    for k, q in reqs:
        tv = max(0.3, learngen.true_lead(cat[k], d, q))
        eb.append(abs(pb[k][1] / tv - 1))
        er.append(abs(pr[k][1] / tv - 1))
    inside = tot = 0
    for t in good:
        if t.get("weeks") is None:
            continue
        p = ml.predict_materials([(t["key"], t.get("qty") or 1)], "US", t["date"], model_file=model)[t["key"]]
        tot += 1
        inside += t["weeks"] <= p[2] + 1e-9
    med = lambda a: round(100 * sorted(a)[len(a) // 2], 1)
    return med(eb), med(er), _pct(inside, tot)


def _docs(m, d, key):
    import readers
    for doc in key["docs"]:
        with open(os.path.join(d, "files", doc["file"]), "rb") as f:
            rows = readers.rows_from_pdf(f.read())
        yield doc, rows, readers.text_of(rows)


def _n(s):
    return " ".join(str(s or "").lower().split())


def check_doc(track, got, k):
    """[(field, expected, got, ok)] for one document."""
    out = []
    if track == "quotes":
        for f in ("vendor", "date", "valid_days", "state"):
            out.append((f, k[f], got.get(f), got.get(f) == k[f]))
        for x in k["lines"]:
            hit = next((g for g in got.get("lines") or [] if g.get("unit_price") is not None and abs(g["unit_price"] - x["unit_price"]) < 0.01
                        and g.get("qty") is not None and abs(g["qty"] - x["qty"]) < 1e-6), None)
            label = f"line: {x['desc'][:40]}"
            if x["kind"] == "freight":
                out.append((label, "left out (freight)", hit and hit.get("kind"), bool(hit) and hit.get("kind") != "material"))
            elif x["kind"] == "not in catalog":
                out.append((label, "not a catalog item", hit and (hit.get("key") or "not a catalog item"), bool(hit) and not hit.get("key")))
            else:
                out.append((label, x["key"], hit and hit.get("key"), bool(hit) and hit.get("key") == x["key"]))
                if x.get("trap") == "unit" and hit and hit.get("key") == x["key"]:
                    out.append((f"unit: {x['desc'][:30]} per {x['unit']}", f"per {x.get('catalog_unit')}", "converted" if hit.get("converted") else "not converted",
                                bool(hit.get("converted"))))
    elif track == "proposals":
        out.append(("bidder", k["bidder"], got.get("bidder"), _n(got.get("bidder")) == _n(k["bidder"])))
        out.append(("base bid", k["amount"], got.get("amount"), bool(got.get("amount")) and abs(got["amount"] - k["amount"]) < 1))
        out.append(("valid days", k["valid_days"], got.get("valid_days"), got.get("valid_days") == k["valid_days"]))
        for a in k["alternates"]:
            hit = next((x for x in got.get("alternates") or [] if abs((x.get("amount") or 0) - a["amount"]) < 1), None)
            out.append((f"alternate: {a['desc'][:40]}", a["amount"], hit and hit["amount"], bool(hit)))
        extra = len(got.get("alternates") or []) - len(k["alternates"])
        if extra > 0:
            out.append(("no extra alternates", 0, extra, False))
        for x in k["exclusions"]:
            ok = any(_n(x)[:16] in _n(y) or _n(y)[:16] in _n(x) for y in got.get("exclusions") or [])
            out.append((f"exclusion: {x[:40]}", x, "found" if ok else "missed", ok))
    else:
        out.append(("section", k["section"], got.get("section"), got.get("section") == k["section"]))
        for s in k["standards"]:
            out.append((f"standard: {s}", s, "found" if s in (got.get("standards") or []) else "missed", s in (got.get("standards") or [])))
        for f, v in k["facts"].items():
            g = (got.get("facts") or {}).get(f)
            out.append((f.replace("_", " "), v, g, g == v))
        for sb in k["submittals"]:
            ok = any(sb.lower()[:20] in x.lower() for x in got.get("submittals") or [])
            out.append((f"submittal: {sb[:40]}", sb, "found" if ok else "missed", ok))
    return out


def _ai_as(track, r):
    """The local AI's JSON, in the rule-based reader's shape."""
    if not isinstance(r, dict):
        return {}
    if track == "proposals":
        try:
            amt = float(str(r.get("amount") or 0).replace("$", "").replace(",", ""))
        except ValueError:
            amt = None
        return {"bidder": r.get("bidder") or "", "amount": amt, "valid_days": r.get("valid_days"),
                "alternates": [{"desc": a.get("desc", ""), "amount": float(a.get("amount") or 0)} for a in r.get("alternates") or [] if isinstance(a, dict)],
                "exclusions": [str(x) for x in r.get("exclusions") or []]}
    if track == "quotes":
        import ml
        mt = ml.Matcher()
        lines = []
        for x in r.get("lines") or []:
            if not isinstance(x, dict):
                continue
            k, _ = mt.match(str(x.get("desc", "")))
            lines.append({"desc": x.get("desc", ""), "qty": float(x.get("qty") or 0), "unit": x.get("unit", ""), "unit_price": float(x.get("unit_price") or 0),
                          "key": k, "kind": "material" if k else "not in catalog"})
        return {"vendor": r.get("vendor", ""), "date": r.get("date"), "valid_days": r.get("valid_days"), "state": r.get("state", ""), "lines": lines}
    return {"section": r.get("section", ""), "standards": [str(s).upper() for s in r.get("standards") or []],
            "facts": {k: v for k, v in (r.get("facts") or {}).items() if v not in (None, 0, "")}, "submittals": []}


def _run_docs(m, d, key, use_ai, step):
    import readers
    track, task = m["track"], TASK[m["track"]]
    ai = use_ai and readers.ai_ready()
    docs, ok, tot, aok, atot = [], 0, 0, 0, 0
    for i, (doc, rows, text) in enumerate(_docs(m, d, key)):
        step(f"Reading {doc['file']} ({i + 1} of {len(key['docs'])})")
        got = readers.read_quote(rows) if track == "quotes" else readers.read_proposal(text) if track == "proposals" else readers.read_spec(text)
        checks = check_doc(track, got, doc["key"])
        ok += sum(1 for c in checks if c[3])
        tot += len(checks)
        rec = {"id": doc["id"], "file": doc["file"], "score": _pct(sum(1 for c in checks if c[3]), len(checks)),
               "checks": [{"field": c[0], "want": c[1], "got": c[2], "ok": bool(c[3])} for c in checks], "reading": _slim(got)}
        if ai:
            step(f"The local AI is reading {doc['file']}")
            ar = readers.ai_read(task, text)
            achecks = check_doc(track, _ai_as(track, ar), doc["key"]) if ar else []
            aok += sum(1 for c in achecks if c[3])
            atot += len(achecks)
            rec["ai_score"] = _pct(sum(1 for c in achecks if c[3]), len(achecks)) if achecks else None
            rec["ai_examples"] = (ar or {}).get("_examples", 0)
        docs.append(rec)
    wrong = sum(1 for dd in docs for c in dd["checks"] if not c["ok"])
    return {"score": _pct(ok, tot), "ai_score": _pct(aok, atot) if ai else None, "ai_used": bool(ai), "ai_asked": bool(use_ai), "docs": docs,
            "wrong": wrong, "summary": f"Read {ok} of {tot} answers right ({_pct(ok, tot)}%)" + (f"; the local AI {aok} of {atot}" if ai else "")}


def _slim(got):
    g = dict(got)
    if "lines" in g:
        g["lines"] = [{k: v for k, v in ln.items() if k in ("desc", "qty", "unit", "unit_price", "key", "kind", "converted")} for ln in g["lines"]][:40]
    return g


# ------------------------------------------------------------------ teaching from the answer key
def teach(sid):
    """Correct what the latest run of this set got wrong, as a person would: the learned matches, unit conversions,
    cues and worked examples are kept in your learning store (AI learning page: What Bidline has learned)."""
    import readers, ml
    m = get_set(sid)
    if not m["runs"]:
        raise ValueError("Run the set first: Bidline learns from what it got wrong.")
    d = _set_dir(sid)
    key = _j(os.path.join(d, "key.json"))
    last = m["runs"][-1]
    learned = []
    if m["track"] in ("prices", "leads"):
        kind = "price" if m["track"] == "prices" else "lead"
        fname = m["files"][0]
        with open(os.path.join(d, "files", fname), "rb") as f:
            rows = ml.rows_from_file(fname, f.read(), kind)
        cols = ml._columns(list(rows[0]) if rows else [], kind)
        cat = ml.catalog()
        for it in last.get("items") or []:
            i = it["line"] - 1                      # the files list their rows in the answer key's order
            if i < 0 or i >= len(rows):
                continue
            t = key["rows"][i]
            desc = str(rows[i].get(cols.get("desc"), "") or "")
            if not it.get("match_ok"):
                ml.add_alias(desc, t.get("key") or "", "practice")
                learned.append({"what": "match", "detail": f"{desc} → {cat[t['key']]['desc'] if t.get('key') else 'not a catalog item'}"})
            if kind == "price" and t.get("trap") == "unit" and t.get("factor") and it.get("handled") is not True:
                u = t.get("quoted_unit", "").upper()
                if (u, cat[t["key"]]["unit"]) not in readers.STD_UNITS and readers.add_cue("unit", "factor", f"{t['key']}|{u.lower()}={int(t['factor'])}", "practice"):
                    learned.append({"what": "unit", "detail": f"{cat[t['key']]['desc']}: priced per {u} = {int(t['factor'])} {cat[t['key']]['unit']}"})
    else:
        task = TASK[m["track"]]
        by = {doc["id"]: doc for doc in key["docs"]}
        for rec in last.get("docs") or []:
            if all(c["ok"] for c in rec["checks"]):
                continue
            doc = by[rec["id"]]
            with open(os.path.join(d, "files", doc["file"]), "rb") as f:
                rows = readers.rows_from_pdf(f.read())
            text = readers.text_of(rows)
            got = readers.read_quote(rows) if task == "quote" else readers.read_proposal(text) if task == "proposal" else readers.read_spec(text)
            for x in readers.learn_from(task, text, got, doc["key"], "practice"):
                learned.append({"what": x["field"], "detail": f"{doc['file']}: {x['cue']}"})
            learned.append({"what": "example", "detail": f"{doc['file']}: kept as a worked example for the local AI"})
    runs = m["runs"]
    runs[-1]["taught_after"] = True
    runs[-1]["learned"] = len(learned)
    _w(os.path.join(d, "runs.json"), runs)
    return {"learned": learned, "count": len(learned)}


# ------------------------------------------------------------------ what Bidline has learned
def memory():
    import ml, readers
    cat = ml.catalog()
    al = [dict(a, material=(cat.get(a["material_key"]) or {}).get("desc") or "not a catalog item") for a in ml.alias_rows()]
    return {"aliases": al, "cues": readers.all_cues(), "examples": readers.example_rows()}


def forget(kind, ident):
    import ml, readers
    if kind == "alias":
        ml.remove_alias(ident)
    elif kind == "cue":
        readers.remove_cue(ident)
    elif kind == "example":
        readers.remove_example(ident)
    else:
        raise ValueError("Unknown kind")


def forget_practice():
    """Forget everything learned from practice sets (keeps what you taught it from your own documents and imports)."""
    con = store.db()
    n = 0
    for t in ("match_aliases", "learned_cues", "ai_examples"):
        n += con.execute(f"DELETE FROM {t} WHERE source='practice'").rowcount
    con.commit()
    con.close()
    return n


def overview():
    import learngen
    m = memory()
    return {"tracks": learngen.TRACKS, "order": list(learngen.TRACKS), "levels": list(learngen.LEVELS), "sets": list_sets(), "history": _j(HISTORY, [])[-120:],
            "memory": {"aliases": len(m["aliases"]), "cues": len(m["cues"]), "examples": len(m["examples"]),
                       "practice": sum(1 for x in m["aliases"] + m["cues"] + m["examples"] if x.get("source") == "practice")}}
