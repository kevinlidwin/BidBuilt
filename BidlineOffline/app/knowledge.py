"""Bidline's shared construction knowledge library: one set of technical records that every application reads.

The library follows the master structure Bidline was given: the 47 modules in groups A to H, 15 knowledge categories, the
normalized tables (sources, records, their source references, application and CSI mappings, symbols, materials,
assemblies, formulas, productivity, methods, cost rates, schedule templates, value-engineering alternatives and
project-controls methods) and the record format (knowledge_id, category, subcategory, concept, definition, procedure,
formula, inputs, outputs, units, validation rules, limitations, confidence, verification status, version).

Where it lives:
  app/data/knowledge/seed.json      the records Bidline ships (built by the knowledge builder from Bidline's own catalogs,
                                    workbooks and method statements, in Bidline's own words); read-only
  <user folder>/knowledge.sqlite    the working library: the seed's tables, rebuilt when a newer seed arrives, plus what this
                                    computer adds to it - review status and reviewer, records the user writes or edits, and
                                    the revision history - which a new seed never overwrites

Governance kept from the master structure: every record carries its source references and whether each source was read for
it or is only a related, cataloged reference; seed records start as "AI-extracted" until a person reviews them; formulas
carry test cases that validate() runs; project legends, drawings and specifications take precedence over generic records;
textbook prices are never treated as current market prices.
"""
import ast, datetime as dt, io, json, math, os, re, sqlite3, threading

import store

SEED_PATH = os.path.join(store.DATA_DIR, "knowledge", "seed.json")
DB_PATH = os.path.join(store.USER_DIR, "knowledge.sqlite")
STATUSES = ["Unverified", "AI-extracted", "Human-reviewed", "Approved"]
# the kinds of knowledge the library keeps apart (the master structure's governance section): how far each can be relied on
KINDS = [("Textbook knowledge", "General construction principles and methods: check them against the project's documents."),
         ("Industry standards", "Published professional and technical standards: confirm the edition the contract names."),
         ("Engineering calculations", "Calculations that need review by a qualified engineer before anyone relies on them."),
         ("Project requirements", "The project's drawings, specifications, contracts and addenda: they govern over everything generic."),
         ("Market pricing", "Labor, material, equipment and subcontract rates: dated and regional, confirm them against current quotes."),
         ("Historical project data", "Actual quantities, productivity, costs and outcomes from your own jobs."),
         ("AI-generated recommendations", "Suggestions to review before they count as project information.")]
KIND_NAMES = [k for k, _ in KINDS]
_lock = threading.RLock()
_seed = None
_index = None          # (version, vectorizer, matrix, ids) for search

CATALOG_TABLES = ["knowledge_sources", "construction_symbols", "construction_materials", "construction_assemblies", "estimating_formulas",
                  "construction_productivity", "construction_methods", "construction_cost_rates", "construction_schedules",
                  "value_engineering_alternatives", "project_controls_methods", "csi_divisions", "csi_legacy", "modules", "categories",
                  "applications", "app_screens", "knowledge_source_references", "knowledge_application_mapping", "knowledge_csi_mapping"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS module_groups(letter TEXT PRIMARY KEY, title TEXT);
CREATE TABLE IF NOT EXISTS modules(n INTEGER PRIMARY KEY, letter TEXT, name TEXT, items TEXT);
CREATE TABLE IF NOT EXISTS categories(code TEXT PRIMARY KEY, n INTEGER, name TEXT, extract TEXT, modules TEXT);
CREATE TABLE IF NOT EXISTS applications(key TEXT PRIMARY KEY, name TEXT, focus TEXT, priorities TEXT, bidline TEXT);
CREATE TABLE IF NOT EXISTS app_screens(app TEXT, screen TEXT, label TEXT, module INTEGER);
CREATE TABLE IF NOT EXISTS knowledge_sources(source_id TEXT PRIMARY KEY, title TEXT, author TEXT, publisher TEXT, edition TEXT, year TEXT,
  isbn TEXT, license TEXT, source_type TEXT, read_status TEXT, categories TEXT, applications TEXT, priority TEXT, note TEXT,
  category_codes TEXT, csi_divisions TEXT, modules TEXT);
CREATE TABLE IF NOT EXISTS knowledge_records(knowledge_id TEXT PRIMARY KEY, category TEXT, subcategory TEXT, concept TEXT, definition TEXT,
  procedure TEXT, formula TEXT, expr TEXT, inputs TEXT, outputs TEXT, units TEXT, validation_rules TEXT, limitations TEXT, confidence TEXT,
  verification_status TEXT, version TEXT, trade TEXT, knowledge_class TEXT, used_in TEXT, tests TEXT, origin TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS knowledge_source_references(knowledge_id TEXT, source_id TEXT, chapter TEXT, page TEXT, section TEXT, figure TEXT,
  tbl TEXT, relation TEXT);
CREATE TABLE IF NOT EXISTS knowledge_application_mapping(knowledge_id TEXT, application TEXT, module INTEGER, submodule TEXT, relationship TEXT);
CREATE TABLE IF NOT EXISTS knowledge_csi_mapping(knowledge_id TEXT, csi_division TEXT, csi_section TEXT, trade TEXT, cost_code TEXT);
CREATE TABLE IF NOT EXISTS csi_divisions(division TEXT PRIMARY KEY, title TEXT, subgroup TEXT, legacy TEXT);
CREATE TABLE IF NOT EXISTS csi_legacy(division TEXT PRIMARY KEY, title TEXT, maps_to TEXT);
CREATE TABLE IF NOT EXISTS construction_symbols(symbol_id TEXT PRIMARY KEY, kind TEXT, symbol_text TEXT, meaning TEXT, discipline TEXT,
  drawing_type TEXT, source TEXT, context TEXT, verification_status TEXT, vector TEXT);
CREATE TABLE IF NOT EXISTS construction_materials(material_id TEXT PRIMARY KEY, category TEXT, specification TEXT, unit TEXT, properties TEXT,
  installation TEXT, csi_section TEXT, unit_cost REAL, pack TEXT, lead_p50 REAL, lead_p90 REAL, source TEXT, verification_status TEXT);
CREATE TABLE IF NOT EXISTS construction_assemblies(assembly_id TEXT PRIMARY KEY, description TEXT, components TEXT, material_quantities TEXT,
  labor TEXT, equipment TEXT, productivity TEXT, csi_section TEXT, unit TEXT, source TEXT, verification_status TEXT);
CREATE TABLE IF NOT EXISTS estimating_formulas(formula_id TEXT PRIMARY KEY, knowledge_id TEXT, name TEXT, description TEXT, inputs TEXT,
  units TEXT, logic TEXT, tests TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS construction_productivity(productivity_id TEXT PRIMARY KEY, activity TEXT, crew TEXT, equipment TEXT, output REAL,
  unit TEXT, time_basis TEXT, conditions TEXT, geography TEXT, source TEXT, verification_status TEXT, typical_range TEXT);
CREATE TABLE IF NOT EXISTS construction_methods(method_id TEXT PRIMARY KEY, knowledge_id TEXT, activity TEXT, materials TEXT, equipment TEXT,
  crew TEXT, sequence TEXT, productivity TEXT, safety TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS construction_cost_rates(rate_id TEXT PRIMARY KEY, category TEXT, kind TEXT, description TEXT, unit TEXT, rate REAL,
  region TEXT, effective TEXT, source TEXT, escalation TEXT, verification_status TEXT);
CREATE TABLE IF NOT EXISTS construction_schedules(activity_id TEXT PRIMARY KEY, template TEXT, wbs TEXT, description TEXT, duration REAL,
  duration_unit TEXT, predecessors TEXT, successors TEXT, calendar TEXT, resources TEXT, cost_loading TEXT, status TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS value_engineering_alternatives(ve_id TEXT PRIMARY KEY, original TEXT, alternative TEXT, initial_cost TEXT,
  lifecycle_cost TEXT, schedule_impact TEXT, performance_impact TEXT, risks TEXT, savings TEXT, approval TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS project_controls_methods(method_id TEXT PRIMARY KEY, knowledge_id TEXT, methodology TEXT, formula TEXT, inputs TEXT,
  outputs TEXT, validation TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS user_records(knowledge_id TEXT PRIMARY KEY, data TEXT, created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS user_state(knowledge_id TEXT PRIMARY KEY, verification_status TEXT, reviewer TEXT, reviewed TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS user_sources(source_id TEXT PRIMARY KEY, license TEXT, note TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS record_history(id INTEGER PRIMARY KEY AUTOINCREMENT, knowledge_id TEXT, at TEXT, who TEXT, field TEXT, old TEXT,
  new TEXT, note TEXT);
"""
SEED_TABLES = ["module_groups", "modules", "categories", "applications", "app_screens", "knowledge_sources", "knowledge_records",
               "knowledge_source_references", "knowledge_application_mapping", "knowledge_csi_mapping", "csi_divisions", "csi_legacy",
               "construction_symbols", "construction_materials", "construction_assemblies", "estimating_formulas", "construction_productivity",
               "construction_methods", "construction_cost_rates", "construction_schedules", "value_engineering_alternatives",
               "project_controls_methods"]
RECORD_FIELDS = ["knowledge_id", "category", "subcategory", "concept", "definition", "procedure", "formula", "expr", "inputs", "outputs",
                 "units", "validation_rules", "limitations", "confidence", "verification_status", "version", "trade", "knowledge_class",
                 "used_in", "tests", "origin", "updated"]
JSON_FIELDS = {"procedure", "inputs", "outputs", "validation_rules", "used_in", "tests"}


# ---------------------------------------------------------------- formulas: a small, safe evaluator
# Record formulas are arithmetic on named inputs. They are parsed and only numbers, the inputs, arithmetic, comparisons,
# conditional expressions and the functions below are allowed: never attribute access, subscripts, lambdas or other names.
FUNCS = {"min": min, "max": max, "abs": abs, "round": round, "sqrt": math.sqrt, "exp": math.exp, "ln": math.log, "log": math.log,
         "log10": math.log10, "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
         "radians": math.radians, "degrees": math.degrees, "ceil": math.ceil, "floor": math.floor, "sum": None}
CONSTS = {"pi": math.pi, "e_const": math.e}
_ALLOWED = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.Call, ast.Name, ast.Load, ast.Constant,
            ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.FloorDiv, ast.USub, ast.UAdd, ast.And, ast.Or, ast.Not,
            ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq, ast.Tuple, ast.List)


class _Floats(ast.NodeTransformer):
    def visit_Constant(self, node):   # 10**10**9 stays a float overflow, never a giant integer
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("only numbers may appear in a formula")
        return ast.copy_location(ast.Constant(float(node.value)), node)


def parse_expr(expr):
    if not isinstance(expr, str) or not expr.strip() or len(expr) > 2000:
        raise ValueError("empty or too long")
    tree = ast.parse(expr.strip(), mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED):
            raise ValueError(f"{type(node).__name__} is not allowed in a formula")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in FUNCS or node.keywords:
                raise ValueError("only min, max, abs, round, sqrt, exp, ln, log, log10, trig, radians, degrees, ceil, floor and sum")
    tree = _Floats().visit(tree)
    ast.fix_missing_locations(tree)
    return compile(tree, "<formula>", "eval")


def evaluate(expr, env):
    code = parse_expr(expr)
    names = {n.id for n in ast.walk(ast.parse(expr.strip(), mode="eval")) if isinstance(n, ast.Name)}
    funcs = {k: (v if v is not None else (lambda *a: math.fsum(a[0]) if len(a) == 1 and isinstance(a[0], (list, tuple)) else math.fsum(a)))
             for k, v in FUNCS.items()}
    scope = {**funcs, **CONSTS}
    for k, v in (env or {}).items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(k)):
            continue
        scope[k] = [float(x) for x in v] if isinstance(v, (list, tuple)) else float(v)
    missing = sorted(n for n in names if n not in scope)
    if missing:
        raise ValueError("missing inputs: " + ", ".join(missing))
    return eval(code, {"__builtins__": {}}, scope)   # noqa: S307 - checked above: arithmetic on numbers only


def run_tests(rec):
    """[{inputs, expected, got, ok}] for a record's test cases (relative tolerance 1e-6, or the test's own tol)."""
    out = []
    for t in rec.get("tests") or []:
        try:
            got = evaluate(rec["expr"], t.get("inputs") or {})
            exp = float(t["expected"])
            tol = float(t.get("tol") or 1e-6)
            ok = abs(got - exp) <= tol * max(1.0, abs(exp))
        except Exception as e:   # noqa: BLE001 - reported, not raised
            got, ok = f"error: {e}", False
        out.append({"inputs": t.get("inputs") or {}, "expected": t.get("expected"), "got": got, "ok": ok})
    return out


# ---------------------------------------------------------------- the database
def seed():
    global _seed
    if _seed is None:
        with open(SEED_PATH, encoding="utf-8") as f:
            _seed = json.load(f)
    return _seed


def _con():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    return con


def _cell(v):
    return json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v


def ensure():
    """Create the library, or rebuild its seed tables when the shipped seed is newer. The user's own tables are kept."""
    with _lock:
        s = seed()
        con = _con()
        try:
            con.executescript(SCHEMA)
            row = con.execute("SELECT value FROM meta WHERE key='seed_version'").fetchone()
            if row and row[0] == s["version"]:
                return
            with con:   # the seed tables hold nothing of the user's: drop them and make them again with this version's columns
                for t in SEED_TABLES:
                    con.execute(f"DROP TABLE IF EXISTS {t}")
            con.executescript(SCHEMA)
            with con:
                for t in SEED_TABLES:
                    rows = s["tables"].get(t) or []
                    if not rows:
                        continue
                    cols = [c[1] for c in con.execute(f"PRAGMA table_info({t})")]
                    q = f"INSERT OR REPLACE INTO {t}({','.join(cols)}) VALUES({','.join('?' * len(cols))})"
                    con.executemany(q, [[_cell(r.get(c)) for c in cols] for r in rows])
                con.execute("INSERT OR REPLACE INTO meta VALUES('seed_version', ?)", (s["version"],))
                con.execute("INSERT OR REPLACE INTO meta VALUES('seed_built', ?)", (s.get("built", ""),))
        finally:
            con.close()
        global _index
        _index = None


def _rec_from_row(r):
    d = dict(r)
    for k in JSON_FIELDS:
        if isinstance(d.get(k), str) and d[k][:1] in "[{":
            try:
                d[k] = json.loads(d[k])
            except ValueError:
                pass
    return d


def _all_records(con):
    """The working records: the seed's, with the user's edits and additions over them and the user's review status."""
    recs = {r["knowledge_id"]: _rec_from_row(r) for r in con.execute("SELECT * FROM knowledge_records")}
    for r in con.execute("SELECT knowledge_id, data FROM user_records"):
        try:
            d = json.loads(r["data"])
        except ValueError:
            continue
        base = recs.get(r["knowledge_id"], {})
        recs[r["knowledge_id"]] = {**base, **d, "origin": "user" if not base else "seed, edited here"}
    for r in con.execute("SELECT * FROM user_state"):
        if r["knowledge_id"] in recs:
            recs[r["knowledge_id"]].update({"verification_status": r["verification_status"], "reviewer": r["reviewer"],
                                            "reviewed": r["reviewed"], "review_note": r["note"]})
    return recs


def records():
    ensure()
    con = _con()
    try:
        return _all_records(con)
    finally:
        con.close()


def _maps(con):
    am, cm, sr = {}, {}, {}
    for r in con.execute("SELECT * FROM knowledge_application_mapping"):
        am.setdefault(r["knowledge_id"], []).append(dict(r))
    for r in con.execute("SELECT * FROM knowledge_csi_mapping"):
        cm.setdefault(r["knowledge_id"], []).append(dict(r))
    for r in con.execute("SELECT * FROM knowledge_source_references"):
        sr.setdefault(r["knowledge_id"], []).append(dict(r))
    return am, cm, sr


# ---------------------------------------------------------------- usage areas: where in Bidline a record or a source is used
# Ten areas of work, each defined by the standard modules it spans and the knowledge categories that belong to it. A record is
# filed by the modules it is mapped to (the seed's and any a user added) and by its category, so a new or edited record is filed
# with no extra step. A source is filed by the records read from it, with how many fall in each area; a cataloged source that no
# record was read from is filed by the modules and categories it was indexed under.
USES = [
    ("drawings", "Drawing reading", "Plans, sections and details, symbols, line types, abbreviations and sheet organization",
     [6, 8], ["DWG"]),
    ("specs", "Specs and technical review", "Specifications, MasterFormat and other classifications, scope sheets, constructability, structural and geotechnical review",
     [5, 7, 9, 10, 11], ["CSI", "GEO"]),
    ("takeoff", "Measurement and takeoff", "What to measure, units, measurement rules and quantity formulas", [12], []),
    ("estimating", "Estimating by trade", "Conceptual and detailed estimates by trade, assemblies, materials, allowances and value engineering",
     [13, 14, 15, 16, 17, 18], ["EST", "ASM", "MAT", "MEP", "VE"]),
    ("pricing", "Pricing, labor and crews", "Crew mixes, productivity, wage, rate and cost settings", [23, 24, 27], []),
    ("bidding", "Bidding and buyout", "Pipeline, bid packages, bid leveling, procurement, long-lead items and proposals", [3, 4, 19, 20, 21, 22, 35], ["PROC"]),
    ("contracts", "Contracts, changes and risk", "Contract terms, RFIs, change orders, claims, risk and contingency", [28, 29, 34, 37], ["CA", "RISK"]),
    ("schedule", "Planning and schedule", "Means and methods, sequencing, schedules, progress and forecasts", [25, 26, 30, 33], ["SCHED", "MTH"]),
    ("finance", "Job cost, billing and finance", "Job cost, cash flow, schedules of values, pay applications, WIP, pro formas and project finance",
     [2, 31, 32, 33, 35, 36, 38, 39, 41, 42, 43], ["PC", "FIN"]),
    ("operations", "Closeout, operations and life cycle", "Closeout, maintenance, renewal, energy and life cycle cost", [40, 44], []),
]
USE_KEYS = [u[0] for u in USES]
USE_LABEL = {u[0]: u[1] for u in USES}
_MOD_USE, _CAT_USE = {}, {}
for _k, _l, _a, _mods, _cats in USES:
    for _m in _mods:
        _MOD_USE.setdefault(_m, []).append(_k)
    for _c in _cats:
        _CAT_USE.setdefault(_c, []).append(_k)


def uses_for(modules=(), codes=()):
    """The usage areas of a set of standard modules and category codes, in USES order."""
    got = set()
    for m in modules or ():
        try:
            got.update(_MOD_USE.get(int(m), []))
        except (TypeError, ValueError):
            pass
    for c in codes or ():
        got.update(_CAT_USE.get(str(c).strip(), []))
    return [k for k in USE_KEYS if k in got]


def _cat_codes(con):
    return {r["name"]: r["code"] for r in con.execute("SELECT code, name FROM categories")}


def _rec_uses(kid, r, am, codes):
    mods = [m.get("module") for m in am.get(kid, []) + (r.get("user_maps") or [])]
    return uses_for(mods, [codes.get(r.get("category"), "")])


def _source_uses(con, recs, am, codes):
    """{source_id: {area: records}} from the records read from or implemented from each source; a source no record comes from
    gets its indexed modules and categories, with a count of 0."""
    out = {}
    for x in con.execute("SELECT DISTINCT knowledge_id, source_id FROM knowledge_source_references WHERE relation <> 'Related reference (not read)'"):
        r = recs.get(x["knowledge_id"])
        if r is None:
            continue
        d = out.setdefault(x["source_id"], {})
        for u in _rec_uses(x["knowledge_id"], r, am, codes):
            d[u] = d.get(u, 0) + 1
    for s in con.execute("SELECT source_id, modules, category_codes FROM knowledge_sources"):
        if s["source_id"] in out:
            continue
        try:
            mods = json.loads(s["modules"] or "[]")
        except ValueError:
            mods = []
        out[s["source_id"]] = {u: 0 for u in uses_for(mods, (s["category_codes"] or "").split(","))}
    return out


def _uses_text(d):
    keys = sorted(d, key=lambda k: (-d[k], USE_KEYS.index(k)))
    text = "; ".join(USE_LABEL[k] + (f" ({d[k]})" if d[k] else "") for k in keys)
    return text if any(d.values()) or not text else "not read; indexed under " + text


def _first_sentence(t, cap=240):
    """A read status up to its first full stop (not the one in 'pp. 12' or 'U.S. Army')."""
    t = re.split(r"(?<=[a-z0-9)]\.)\s+(?=[A-Z])", (t or "").strip())[0]
    return t if len(t) <= cap else t[:cap].rsplit(" ", 1)[0] + "…"


def usage_map():
    """The library by usage area: what each area covers, its modules and categories, how many records it holds, and the sources
    behind it (read sources first, by how many of their records fall in the area)."""
    ensure()
    con = _con()
    try:
        recs = _all_records(con)
        am, _, _ = _maps(con)
        codes = _cat_codes(con)
        su = _source_uses(con, recs, am, codes)
        srcs = {r["source_id"]: dict(r) for r in con.execute("SELECT source_id, title, author, edition, year, source_type, read_status, license FROM knowledge_sources")}
        for r in con.execute("SELECT source_id, license FROM user_sources"):
            if r["source_id"] in srcs and r["license"]:
                srcs[r["source_id"]]["license"] = r["license"]
        mods = {r["n"]: r["name"] for r in con.execute("SELECT n, name FROM modules")}
        cats = {r["code"]: r["name"] for r in con.execute("SELECT code, name FROM categories")}
    finally:
        con.close()
    per = {k: 0 for k in USE_KEYS}
    for kid, r in recs.items():
        for u in _rec_uses(kid, r, am, codes):
            per[u] += 1
    areas = []
    for key, label, about, ms, cs in USES:
        rows = []
        for sid, d in su.items():
            if key in d and sid in srcs:
                s = srcs[sid]
                rows.append({"source_id": sid, "title": s["title"], "author": s["author"], "edition": s["edition"], "year": s["year"],
                             "source_type": s["source_type"], "records": d[key], "read": d[key] > 0,
                             "read_status": _first_sentence(s["read_status"]), "license": s["license"]})
        rows.sort(key=lambda x: (-x["records"], x["title"] or ""))
        areas.append({"key": key, "label": label, "about": about, "modules": [{"n": m, "name": mods.get(m, "")} for m in ms],
                      "categories": [{"code": c, "name": cats.get(c, c)} for c in cs], "records": per[key], "sources": rows})
    return {"areas": areas, "sources": {sid: {"uses": [k for k in USE_KEYS if k in d], "counts": d} for sid, d in su.items()}}


def overview():
    """Counts and the lists the library page's filters need."""
    ensure()
    con = _con()
    try:
        recs = _all_records(con)
        am, cm, _ = _maps(con)
        by_cat, by_status, by_kind = {}, {}, {}
        codes = _cat_codes(con)
        by_use = {k: 0 for k in USE_KEYS}
        for kid, r in recs.items():
            for u in _rec_uses(kid, r, am, codes):
                by_use[u] += 1
        for r in recs.values():
            by_cat[r["category"]] = by_cat.get(r["category"], 0) + 1
            by_status[r.get("verification_status") or "Unverified"] = by_status.get(r.get("verification_status") or "Unverified", 0) + 1
            by_kind[r.get("knowledge_class") or ""] = by_kind.get(r.get("knowledge_class") or "", 0) + 1
        tables = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in CATALOG_TABLES}
        tables["knowledge_records"] = len(recs)
        tested = [r for r in recs.values() if r.get("expr") and r.get("tests")]
        meta = {k: v for k, v in con.execute("SELECT key, value FROM meta")}
        return {"version": meta.get("seed_version"), "built": meta.get("seed_built"), "records": len(recs), "by_category": by_cat,
                "by_status": by_status, "by_kind": by_kind, "by_use": by_use,
                "uses": [{"key": k, "label": l, "about": a, "records": by_use[k]} for k, l, a, _m, _c in USES], "kinds": [{"name": k, "rule": t} for k, t in KINDS], "tables": tables, "formulas_with_tests": len(tested), "statuses": STATUSES,
                "categories": [dict(r) for r in con.execute("SELECT code, n, name FROM categories ORDER BY n")],
                "groups": [dict(r) for r in con.execute("SELECT * FROM module_groups ORDER BY letter")],
                "modules": [dict(r, items=json.loads(r["items"] or "[]")) for r in con.execute("SELECT * FROM modules ORDER BY n")],
                "applications": [dict(r) for r in con.execute("SELECT key, name, focus FROM applications")],
                "divisions": [dict(r) for r in con.execute("SELECT division, title FROM csi_divisions ORDER BY division")],
                "user_records": con.execute("SELECT COUNT(*) FROM user_records").fetchone()[0],
                "reviewed": con.execute("SELECT COUNT(*) FROM user_state").fetchone()[0]}
    finally:
        con.close()


def _search_index(recs):
    global _index
    key = (len(recs), max((r.get("updated") or "") for r in recs.values()) if recs else "")
    if _index and _index[0] == key:
        return _index
    from sklearn.feature_extraction.text import TfidfVectorizer
    ids = list(recs)

    def text(r, k):
        v = r.get(k)
        return " ".join(map(str, v)) if isinstance(v, list) else str(v or "")
    # the concept counts double; procedure, checks and limits count too, so "what is usually missed in drywall" finds a scope
    docs = [" ".join(text(recs[i], k) for k in ("concept", "concept", "subcategory", "category", "definition", "formula", "trade", "procedure",
                                                 "validation_rules", "limitations")) + " " + i for i in ids]
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1, stop_words="english", token_pattern=r"(?u)\b[\w'%]+\b")
    mat = vec.fit_transform(docs) if docs else None
    _index = (key, vec, mat, ids)
    return _index


def search(q="", category="", app="", module="", division="", status="", limit=200, use=""):
    """Records matching the filters, ranked by how well they match q (TF-IDF over concept, definition and formula)."""
    ensure()
    con = _con()
    try:
        recs = _all_records(con)
        am, cm, sr = _maps(con)
        codes = _cat_codes(con)
    finally:
        con.close()
    keep, uses = [], {}
    for kid, r in recs.items():
        uses[kid] = _rec_uses(kid, r, am, codes)
        if use and use not in uses[kid]:
            continue
        if category and r["category"] != category:
            continue
        if status and (r.get("verification_status") or "") != status:
            continue
        maps = am.get(kid, []) + (r.get("user_maps") or [])
        if app and not any(m["application"] == app for m in maps):
            continue
        if module and not any(str(m["module"]) == str(module) and (not app or m["application"] == app) for m in maps):
            continue
        if division and not any(str(c["csi_division"]).startswith(str(division)) for c in cm.get(kid, [])):
            continue
        keep.append(kid)
    scores = {}
    q = (q or "").strip()
    if q:
        key, vec, mat, ids = _search_index(recs)
        if mat is not None:
            sims = (mat @ vec.transform([q]).T).toarray().ravel()
            pos = {k: i for i, k in enumerate(ids)}
            ql = q.lower()
            for kid in keep:
                s = float(sims[pos[kid]]) if kid in pos else 0.0
                if ql == kid.lower() or ql in (recs[kid].get("concept") or "").lower():
                    s += 1.0
                scores[kid] = s
            keep = [k for k in keep if scores[k] > 0.02]
    keep.sort(key=lambda k: (-scores.get(k, 0), k))
    out = []
    for kid in keep[:limit]:
        r = recs[kid]
        out.append({"knowledge_id": kid, "category": r["category"], "subcategory": r.get("subcategory"), "concept": r.get("concept"),
                    "formula": r.get("formula"), "verification_status": r.get("verification_status"), "origin": r.get("origin"),
                    "apps": sorted({m["application"] for m in am.get(kid, []) + (r.get("user_maps") or [])}), "uses": uses[kid],
                    "score": round(scores.get(kid, 0), 3)})
    return {"count": len(keep), "records": out}


def record(kid):
    ensure()
    con = _con()
    try:
        recs = _all_records(con)
        if kid not in recs:
            return None
        r = dict(recs[kid])
        r["references"] = [dict(x) for x in con.execute(
            "SELECT r.*, s.title, s.author, s.edition, s.year, s.read_status, s.license FROM knowledge_source_references r "
            "LEFT JOIN knowledge_sources s ON s.source_id = r.source_id WHERE r.knowledge_id=?", (kid,))]
        r["applications"] = [dict(x) for x in con.execute(
            "SELECT m.*, mo.name AS module_name, a.name AS app_name FROM knowledge_application_mapping m LEFT JOIN modules mo ON mo.n=m.module "
            "LEFT JOIN applications a ON a.key=m.application WHERE m.knowledge_id=? ORDER BY a.name, m.relationship <> 'primary', m.module", (kid,))]
        names = {x["n"]: x["name"] for x in con.execute("SELECT n, name FROM modules")}
        apps = {x["key"]: x["name"] for x in con.execute("SELECT key, name FROM applications")}
        for m in r.get("user_maps") or []:      # modules a user added the record to
            r["applications"].append({"knowledge_id": kid, "application": m.get("application"), "module": m.get("module"), "submodule": m.get("submodule", ""),
                                      "relationship": "added here", "module_name": names.get(int(m.get("module") or 0)), "app_name": apps.get(m.get("application"))})
        r["csi"] = [dict(x) for x in con.execute("SELECT * FROM knowledge_csi_mapping WHERE knowledge_id=?", (kid,))]
        r["history"] = [dict(x) for x in con.execute("SELECT at, who, field, old, new, note FROM record_history WHERE knowledge_id=? ORDER BY id DESC",
                                                     (kid,))]
        am, _, _ = _maps(con)
        r["uses"] = [{"key": k, "label": USE_LABEL[k]} for k in _rec_uses(kid, r, am, _cat_codes(con))]
        r["test_results"] = run_tests(r) if r.get("expr") else []
        return r
    finally:
        con.close()


def for_module(app, module, limit=60, screen=""):
    """The Methods panel of a screen: the module, the records the application uses in it (those Bidline uses on that very
    screen first, then the module's primary ones), and the application's modules with their record counts (module 0: a screen
    outside the standard modules)."""
    ensure()
    app = "" if app in ("", "all", None) else app
    con = _con()
    try:
        mod = con.execute("SELECT * FROM modules WHERE n=?", (int(module or 0),)).fetchone()
        apps = {r["key"]: r["name"] for r in con.execute("SELECT key, name FROM applications")}
        counts = [dict(r) for r in con.execute(
            "SELECT m.module AS n, mo.name, mo.letter, COUNT(DISTINCT m.knowledge_id) AS records FROM knowledge_application_mapping m "
            "JOIN modules mo ON mo.n = m.module WHERE (? = '' OR m.application = ?) GROUP BY m.module ORDER BY m.module", (app, app))]
        prim = {r["knowledge_id"] for r in con.execute(
            "SELECT knowledge_id FROM knowledge_application_mapping WHERE module=? AND relationship='primary' AND (? = '' OR application = ?)",
            (int(module or 0), app, app))}
        group = con.execute("SELECT title FROM module_groups WHERE letter=?", (mod["letter"],)).fetchone() if mod else None
    finally:
        con.close()
    recs = search(app=app, module=module, limit=100000)["records"] if mod else []   # all of them: the cut comes after the sort
    full = records()
    words = [w for w in re.split(r"[^a-z0-9]+", (screen or "").lower().replace("&", " and ")) if len(w) > 2 and w not in ("and", "the", "all", "tabs")]

    def here(r):   # Bidline uses the record on this screen: one of its "used in" places names the screen
        return bool(words) and any((not app or u.get("app") == app) and all(w in str(u.get("where", "")).lower() for w in words)
                                   for u in (r.get("used_in") or []))
    out = []
    for h in sorted(recs, key=lambda h: (not here(full.get(h["knowledge_id"], {})), h["knowledge_id"] not in prim, h["knowledge_id"]))[:limit]:
        r = full.get(h["knowledge_id"], {})
        out.append({**h, "definition": r.get("definition"), "primary": h["knowledge_id"] in prim, "units": r.get("units"), "here": here(r)})
    return {"app": app or "all", "app_name": apps.get(app, "All applications"), "module": dict(mod, items=json.loads(mod["items"] or "[]")) if mod else None,
            "group": group["title"] if group else "", "records": out, "modules": counts}


def set_status(kid, status, reviewer="", note=""):
    if status not in STATUSES:
        raise ValueError("status must be one of " + ", ".join(STATUSES))
    ensure()
    with _lock:
        con = _con()
        try:
            recs = _all_records(con)
            if kid not in recs:
                raise KeyError(kid)
            old = recs[kid].get("verification_status")
            now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
            with con:
                con.execute("INSERT OR REPLACE INTO user_state VALUES(?,?,?,?,?)", (kid, status, reviewer[:80], now, note[:2000]))
                con.execute("INSERT INTO record_history(knowledge_id, at, who, field, old, new, note) VALUES(?,?,?,?,?,?,?)",
                            (kid, now, reviewer[:80], "verification_status", old, status, note[:2000]))
        finally:
            con.close()
    return record(kid)


EDITABLE = ["category", "subcategory", "concept", "definition", "procedure", "formula", "expr", "inputs", "outputs", "units",
            "validation_rules", "limitations", "confidence", "trade", "knowledge_class", "tests", "used_in", "user_maps"]


def save_record(data, who=""):
    """Add a record, or edit one: the user's version is kept beside the seed's, and every changed field goes into the history.
    A record written or edited here is Unverified until someone reviews it."""
    ensure()
    data = dict(data or {})
    with _lock:
        con = _con()
        try:
            recs = _all_records(con)
            kid = (data.get("knowledge_id") or "").strip()
            if not kid:
                cat = data.get("category") or ""
                code = next((c["code"] for c in seed()["tables"]["categories"] if c["name"] == cat), "USR")
                n = 1 + max([int(m.group(1)) for k in recs for m in [re.match(rf"KNW-{code}-U(\d+)$", k)] if m] or [0])
                kid = f"KNW-{code}-U{n:05d}"
            base = recs.get(kid, {})
            new = {k: data[k] for k in EDITABLE if k in data}
            if not (new.get("concept") or base.get("concept")):
                raise ValueError("a record needs a concept name")
            if not (new.get("category") or base.get("category")):
                raise ValueError("a record needs a category")
            if "knowledge_class" in new and new["knowledge_class"] not in KIND_NAMES:
                raise ValueError("the kind of knowledge must be one of: " + ", ".join(KIND_NAMES))
            if not base and not new.get("knowledge_class"):
                new["knowledge_class"] = "Historical project data"   # your own entry: your data until you say otherwise
            if new.get("expr"):
                parse_expr(new["expr"])           # refuses anything but arithmetic on the inputs
            if "user_maps" in new:
                keys = {a["key"] for a in seed()["tables"]["applications"]}
                maps = []
                for m in new["user_maps"] or []:
                    a, mo = str((m or {}).get("application", "")), int((m or {}).get("module") or 0)
                    if a not in keys or not 1 <= mo <= 47:
                        raise ValueError("an application mapping needs an application and a module from 1 to 47")
                    maps.append({"application": a, "module": mo, "submodule": str(m.get("submodule", ""))[:200]})
                new["user_maps"] = maps
            now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
            row = con.execute("SELECT data FROM user_records WHERE knowledge_id=?", (kid,)).fetchone()
            mine = json.loads(row["data"]) if row else {}
            changes = [(k, base.get(k), v) for k, v in new.items() if json.dumps(base.get(k), sort_keys=True) != json.dumps(v, sort_keys=True)]
            mine.update(new)
            mine.update({"knowledge_id": kid, "updated": now, "version": str(round(float(str(base.get("version") or "0.0").split()[0] or 0) + 0.1, 1))
                         if changes else base.get("version", "1.0")})
            mine.setdefault("verification_status", "Unverified")
            with con:
                con.execute("INSERT OR REPLACE INTO user_records VALUES(?,?,COALESCE((SELECT created FROM user_records WHERE knowledge_id=?),?),?)",
                            (kid, json.dumps(mine, ensure_ascii=False), kid, now, now))
                for k, o, v in changes:
                    con.execute("INSERT INTO record_history(knowledge_id, at, who, field, old, new, note) VALUES(?,?,?,?,?,?,?)",
                                (kid, now, who[:80], k, json.dumps(o, ensure_ascii=False)[:4000] if o is not None else None,
                                 json.dumps(v, ensure_ascii=False)[:4000], "edited in Bidline" if base else "added in Bidline"))
                if changes and base:   # a changed record needs a fresh review
                    con.execute("INSERT OR REPLACE INTO user_state VALUES(?,?,?,?,?)", (kid, "Unverified", who[:80], now, "changed; review again"))
        finally:
            con.close()
    global _index
    _index = None
    return record(kid)


def set_source_license(source_id, license_text, note=""):
    ensure()
    con = _con()
    try:
        with con:
            con.execute("INSERT OR REPLACE INTO user_sources VALUES(?,?,?,?)", (source_id, license_text[:500], note[:1000],
                                                                                dt.datetime.now().strftime("%Y-%m-%d %H:%M")))
    finally:
        con.close()


def table(name, q="", limit=500, offset=0):
    """Rows of one catalog table, optionally filtered by text."""
    if name not in CATALOG_TABLES:
        raise KeyError(name)
    ensure()
    con = _con()
    try:
        cols = [c[1] for c in con.execute(f"PRAGMA table_info({name})")]
        rows = [dict(r) for r in con.execute(f"SELECT * FROM {name}")]
        if name == "knowledge_sources":
            mine = {r["source_id"]: dict(r) for r in con.execute("SELECT * FROM user_sources")}
            am, _, _ = _maps(con)
            su = _source_uses(con, _all_records(con), am, _cat_codes(con))
            cols += ["used_for", "use_keys"]
            for r in rows:
                d = su.get(r["source_id"], {})
                r["used_for"] = _uses_text(d)
                r["use_keys"] = ", ".join(k for k in USE_KEYS if k in d)
            for r in rows:
                if r["source_id"] in mine:
                    r["license"] = mine[r["source_id"]]["license"]
                    r["license_note"] = mine[r["source_id"]]["note"]
        if q:
            ql = q.lower()
            rows = [r for r in rows if ql in " ".join(str(v) for v in r.values()).lower()]
        return {"columns": cols, "count": len(rows), "rows": rows[offset:offset + limit]}
    finally:
        con.close()


def validate():
    """Run every record's formula tests. Returns {checked, passed, failed: [...]}."""
    recs = records()
    res = {"checked": 0, "passed": 0, "failed": []}
    for kid, r in sorted(recs.items()):
        if not (r.get("expr") and r.get("tests")):
            continue
        res["checked"] += 1
        rr = run_tests(r)
        if all(x["ok"] for x in rr):
            res["passed"] += 1
        else:
            res["failed"].append({"knowledge_id": kid, "concept": r.get("concept"), "results": rr})
    return res


def context_for(question, k=4):
    """Short method notes from the library for the assistant, each with its record id to cite."""
    if not (question or "").strip():
        return ""
    try:
        hits = search(q=question, limit=k)["records"]
    except Exception:   # noqa: BLE001 - the assistant answers without it
        return ""
    recs = records()
    lines = []
    for h in hits:
        if h["score"] < 0.12:
            continue
        r = recs[h["knowledge_id"]]
        lines.append(f"[{h['knowledge_id']}] {r.get('concept')} ({r.get('category')}): {r.get('definition') or ''}"
                     + (f" Formula: {r['formula']}." if r.get("formula") else "") + (f" Limits: {r['limitations']}" if r.get("limitations") else ""))
    return "\n".join(lines)


def disciplines():
    """Sheet-number discipline designators for the drawing reader (two-letter ones first), from the library's drawing
    conventions; None if the seed has none, so the reader keeps its own list."""
    try:
        rows = [r for r in seed()["tables"]["construction_symbols"] if r.get("kind") == "Discipline designator"]
    except (OSError, KeyError, ValueError):
        return None
    if not rows:
        return None
    rows.sort(key=lambda r: r.get("order", 0))
    return [(r["symbol_text"], r["meaning"]) for r in rows]


# ---------------------------------------------------------------- the project's legend beside the generic conventions
_STOP = {"of", "the", "a", "an", "and", "at", "to", "in", "on", "or", "for", "with", "by"}


def abbr_key(s):
    """An abbreviation compared without dots and spaces: O.C. and OC are the same."""
    return re.sub(r"[\s.]", "", (s or "").upper())


def _mtokens(s):
    s = re.sub(r"\([^)]*\)", " ", (s or "").lower())
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"[a-z0-9]+", s) if w not in _STOP}


def same_meaning(a, b):
    ta, tb = _mtokens(a), _mtokens(b)
    if not ta or not tb:
        return False
    return ta <= tb or tb <= ta or len(ta & tb) / len(ta | tb) >= 0.6


def abbreviation_index():
    idx = {}
    for r in seed()["tables"]["construction_symbols"]:
        if r.get("kind") == "Abbreviation":
            for v in re.split(r"\s+/\s+", r["symbol_text"]):
                if abbr_key(v):
                    idx.setdefault(abbr_key(v), []).append(r)
    return idx


def compare_abbrevs(rows):
    """Each abbreviation read from the project's drawings beside the library's generic meaning: "same", "differs" (the project's
    meaning governs, and Bidline uses it) or "project only"."""
    idx = abbreviation_index()
    for r in rows:
        lib = idx.get(abbr_key(r.get("abbr")), [])
        r["library"] = [{"symbol_id": x["symbol_id"], "text": x["symbol_text"], "meaning": x["meaning"]} for x in lib]
        if not lib:
            r["status"] = "project only"
            continue
        alts = [a for x in lib for a in re.split(r";\s*(?:or\s+)?|\s+/\s+", x["meaning"]) if a.strip()]
        r["status"] = "same" if any(same_meaning(r.get("meaning"), a) for a in alts) else "differs"
    return rows


# ---------------------------------------------------------------- Excel
def export_xlsx():
    """The whole library as a formatted workbook: a cover, the records, and one tab per table."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    ensure()
    ov = overview()
    con = _con()
    try:
        recs = _all_records(con)
        am, cm, sr = _maps(con)
        wb = Workbook()
        ws = wb.active
        ws.title = "Read me"
        head = Font(name="Arial", bold=True, color="FFFFFF")
        fill = PatternFill("solid", fgColor="1F3B57")
        body = Font(name="Arial", size=10)
        ws["A1"] = "Bidline construction knowledge library"
        ws["A1"].font = Font(name="Arial", bold=True, size=14)
        lines = [f"Seed version {ov['version']} (built {ov['built']}); exported {dt.datetime.now():%Y-%m-%d %H:%M}.",
                 f"{ov['records']} knowledge records; {ov['formulas_with_tests']} formulas carry test cases (Validation tab).",
                 "One shared library for FrameOps, the general contractor, data center, retaining wall and retail store models, organized",
                 "in the 47 modules (groups A to H) and 15 knowledge categories of the master structure.",
                 "Verification status: AI-extracted records were written by Bidline from the methods its models use and need a person's",
                 "review; Human-reviewed and Approved are set in Bidline (Knowledge library, a record, Review).",
                 "Sources: 'Read for this record' means the method was taken from that source and restated in Bidline's own words, with no",
                 "text, table or figure copied; 'Related reference (not read)' points to a cataloged book that covers the topic.",
                 "Used for: every record is filed under the areas of Bidline's work it serves (drawing reading, specs and technical review,",
                 "measurement and takeoff, estimating by trade, pricing, bidding, contracts, schedule, finance, life cycle); the Source map tab",
                 "lists the sources behind each area and how many of their records fall in it.",
                 "Project drawings, legends, specifications and addenda govern over any generic record. Prices and productivity here are",
                 "planning values, not current market prices: verify before use."]
        for i, t in enumerate(lines, start=3):
            ws.cell(row=i, column=1, value=t).font = body
        ws.column_dimensions["A"].width = 130

        def sheet(title, cols, rows, widths=None):
            s = wb.create_sheet(title[:31])
            for j, c in enumerate(cols, start=1):
                cell = s.cell(row=1, column=j, value=c)
                cell.font, cell.fill = head, fill
                cell.alignment = Alignment(vertical="top", wrap_text=True)
            for i, r in enumerate(rows, start=2):
                for j, v in enumerate(r, start=1):
                    cell = s.cell(row=i, column=j, value=_flat(v))
                    cell.font = body
                    cell.alignment = Alignment(vertical="top", wrap_text=True)
            for j in range(1, len(cols) + 1):
                s.column_dimensions[get_column_letter(j)].width = (widths or {}).get(j, 22)
            s.freeze_panes = "B2"
            s.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(1, len(rows) + 1)}"
            return s

        rc = ["knowledge_id", "category", "subcategory", "concept", "definition", "procedure", "formula", "inputs", "outputs", "units",
              "validation_rules", "limitations", "confidence", "verification_status", "version", "trade", "knowledge_class",
              "applications (module)", "csi", "sources", "used in Bidline", "used for (usage areas)"]
        codes = _cat_codes(con)
        rows = []
        for kid in sorted(recs):
            r = recs[kid]
            apps = "; ".join(f"{m['application']} ({m['module']}{' primary' if m['relationship'] == 'primary' else ''})" for m in am.get(kid, []))
            csi = "; ".join(f"{c['csi_division']} {c['csi_section'] or ''}".strip() for c in cm.get(kid, []))
            srcs = "; ".join(f"{s['source_id']} {s['chapter'] or ''} {s['section'] or ''} {s['page'] or ''} [{s['relation']}]".replace("  ", " ")
                             for s in sr.get(kid, []))
            rows.append([kid, r.get("category"), r.get("subcategory"), r.get("concept"), r.get("definition"), r.get("procedure"), r.get("formula"),
                         r.get("inputs"), r.get("outputs"), r.get("units"), r.get("validation_rules"), r.get("limitations"), r.get("confidence"),
                         r.get("verification_status"), r.get("version"), r.get("trade"), r.get("knowledge_class"), apps, csi, srcs, r.get("used_in"),
                         "; ".join(USE_LABEL[u] for u in _rec_uses(kid, r, am, codes))])
        sheet("Knowledge records", rc, rows, {1: 18, 4: 30, 5: 60, 6: 50, 7: 40, 8: 40, 9: 30, 11: 40, 12: 40, 18: 40, 20: 50, 21: 40, 22: 36})
        um = usage_map()
        urows = []
        for a in um["areas"]:
            for x in a["sources"]:
                urows.append([a["label"], x["title"], x["source_id"], x["source_type"], x["records"] if x["read"] else "indexed only",
                              x["read_status"], x["license"]])
        sheet("Source map", ["usage area", "source", "source_id", "type", "records in this area", "read", "license"], urows,
              {1: 30, 2: 60, 3: 28, 6: 50, 7: 60})
        val = validate()
        vrows = []
        for kid in sorted(recs):
            r = recs[kid]
            if r.get("expr") and r.get("tests"):
                for t in run_tests(r):
                    vrows.append([kid, r.get("concept"), r.get("expr"), json.dumps(t["inputs"]), t["expected"], t["got"], "pass" if t["ok"] else "FAIL"])
        sheet("Validation", ["knowledge_id", "concept", "formula as computed", "test inputs", "expected", "result", "status"], vrows,
              {2: 30, 3: 50, 4: 50})
        names = {"knowledge_sources": "Sources", "knowledge_source_references": "Source references",
                 "knowledge_application_mapping": "Application mapping", "knowledge_csi_mapping": "CSI mapping", "modules": "Modules A-H",
                 "categories": "Categories", "applications": "Applications", "app_screens": "Screens by module", "csi_divisions": "CSI divisions",
                 "csi_legacy": "CSI legacy 16 divisions", "construction_symbols": "Symbols & conventions", "construction_materials": "Materials",
                 "construction_assemblies": "Assemblies", "estimating_formulas": "Estimating formulas", "construction_productivity": "Productivity",
                 "construction_methods": "Methods", "construction_cost_rates": "Cost rates", "construction_schedules": "Schedule templates",
                 "value_engineering_alternatives": "VE alternatives", "project_controls_methods": "Project controls methods"}
        for t, title in names.items():
            data = table(t, limit=100000)
            sheet(title, data["columns"], [[r.get(c) for c in data["columns"]] for r in data["rows"]])
        hist = [list(r) for r in con.execute("SELECT knowledge_id, at, who, field, old, new, note FROM record_history ORDER BY id")]
        sheet("Revision history", ["knowledge_id", "at", "who", "field", "old", "new", "note"], hist)
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue(), val
    finally:
        con.close()


def _flat(v):
    if v is None:
        return None
    if isinstance(v, (list, tuple)):
        return "\n".join(_flat_item(x) for x in v)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, str) and v[:1] in "[{":
        try:
            return _flat(json.loads(v))
        except ValueError:
            return v
    return v


def _flat_item(x):
    if isinstance(x, dict):
        if "symbol" in x:
            return f"{x.get('symbol')}: {x.get('description', '')}" + (f" [{x['unit']}]" if x.get("unit") else "")
        return json.dumps(x, ensure_ascii=False)
    return str(x)
