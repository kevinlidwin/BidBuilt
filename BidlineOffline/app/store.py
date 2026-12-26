"""Paths, settings, project files and the SQLite learning store."""
import json, os, re, sqlite3, sys, threading, time, uuid


def _res_root():
    """Where the program's own read-only files live (the data catalogs, the web pages, the Excel template). Frozen into a
    single .exe by PyInstaller they are unpacked beside the program at run time (sys._MEIPASS); from source they are the
    app/ folder next to this file."""
    if getattr(sys, "frozen", False):
        return os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)), "app")
    return os.path.dirname(os.path.abspath(__file__))


def _user_root():
    """Where this computer's own data is written: projects, trained models, settings and the log. This is kept out of the
    install folder (which may be read-only, e.g. Program Files), so the installed .exe writes to the user's AppData. Set
    BIDLINE_HOME to override."""
    env = os.environ.get("BIDLINE_HOME")
    if env:
        return env
    if getattr(sys, "frozen", False):
        if os.name == "nt":
            return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Bidline Offline")
        return os.path.join(os.path.expanduser("~"), ".bidline-offline")
    return os.path.join(os.path.dirname(_res_root()), "userdata")


APP_DIR = _res_root()
ROOT = os.path.dirname(APP_DIR)
DATA_DIR = os.path.join(APP_DIR, "data")
STATIC_DIR = os.path.join(APP_DIR, "static")
USER_DIR = _user_root()
PROJ_DIR = os.path.join(USER_DIR, "projects")
MODEL_DIR = os.path.join(USER_DIR, "models")
DB_PATH = os.path.join(USER_DIR, "learning.sqlite")
SETTINGS_PATH = os.path.join(USER_DIR, "settings.json")
for d in (USER_DIR, PROJ_DIR, MODEL_DIR):
    os.makedirs(d, exist_ok=True)

DEFAULT_SETTINGS = {
    "ollama_url": "http://127.0.0.1:11434",
    "vision_model": "qwen2.5vl:7b",
    "use_vision": True,
    "use_ocr": True,               # read scanned pages with OCR (Tesseract inside PyMuPDF)
    "detail_tiles": True,          # also send 2x2 zoomed tiles of each sheet to the vision model
    "render_px": 2200,             # long side of rendered sheet images
    "combine_sheets": "max",       # "max" for single-floor sets, "sum" for multi-floor sets
    "vision_timeout_s": 900,
}

def load_data(name):
    with open(os.path.join(DATA_DIR, name), encoding="utf-8") as f:
        return json.load(f)

def get_settings():
    s = dict(DEFAULT_SETTINGS)
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            s.update(json.load(f))
    except FileNotFoundError:
        pass
    return s

def put_settings(upd):
    s = get_settings()
    s.update({k: v for k, v in upd.items() if k in DEFAULT_SETTINGS})
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    return s

# ---------- projects (one folder each) ----------
_lock = threading.RLock()

# Project types, grouped by build. Each build has its own estimator:
#   geotechnical & site  -> the retaining-wall and geotechnical workbook (/walls/); drawings and the soil report are read for walls
#   data center          -> the data center workbook, all 89 tabs live (/datacenter/); drawings feed documents, review and takeoff
#   residential & commercial -> the builder-developer development workbook, all 29 tabs live (/gc/): pipeline, conceptual and
#                           detailed estimates, GMP, bids, buyout, change orders, risk, cash flow, pro forma and project finance
#   carpentry & framing  -> FrameOps (/framing/): a framing subcontract bid priced from a crew quote or unit rates at four margin
#                           scenarios, the bid register, the crew bench and the side-business model (framing.py)
#   retail store         -> the owner's store model (/retail/): site selection, pro forma, timeline and build-out budget, staffing
#                           and training, opening day and post-opening performance, from the owner's own retail workbooks
#   retail fit-out       -> Bidline's own takeoff, BOM and value engineering
#   building             -> the same takeoff and estimate for a house, an office or any small building read from its plans. It has
#                           no model window and no sample figures: the price is what is on the Takeoff page. Always offered.
# Retail fit-out is kept in the code - existing retail projects still open and work - but is not offered for new projects.
# Set SHOW_RETAIL = True to offer it again.
SHOW_RETAIL = False
GEO_KINDS = {"walls": "Retaining walls", "shoring": "Shoring & excavation support", "foundations": "Foundations",
             "slopes": "Slopes & embankments", "earthwork": "Earthwork & dewatering"}
DC_KINDS = {"datacenter": "Data center"}
GC_KINDS = {"gc": "Residential & commercial"}
FRAMING_KINDS = {"framing": "Framing subcontract (FrameOps)"}
STORE_KINDS = {"store": "Retail store"}
RETAIL = {"retail": "Retail fit-out"}
PLAN_KINDS = {"building": "House, office or other building, from plans"}
BUILDS = [("plans", "From your plans", PLAN_KINDS), ("geo", "Geotechnical & site", GEO_KINDS), ("datacenter", "Data center", DC_KINDS), ("gc", "Residential & commercial", GC_KINDS),
          ("framing", "Carpentry & framing", FRAMING_KINDS), ("store", "Retail stores", STORE_KINDS), ("retail", "Retail fit-out", RETAIL)]


def is_geo(kind):
    return (kind or "retail") in GEO_KINDS


def is_dc(kind):
    return kind in DC_KINDS


def is_gc(kind):
    return kind in GC_KINDS


def is_framing(kind):
    return kind in FRAMING_KINDS


def is_store(kind):
    return kind in STORE_KINDS


def build_of(kind):
    for key, _label, kinds in BUILDS:
        if (kind or "retail") in kinds:
            return "retail" if key == "plans" else key      # the same takeoff and estimate
    return "retail"


def kinds_offered():
    return dict(PLAN_KINDS, **GEO_KINDS, **DC_KINDS, **GC_KINDS, **FRAMING_KINDS, **STORE_KINDS, **(RETAIL if SHOW_RETAIL else {}))


def all_kind_labels():
    return dict(PLAN_KINDS, **GEO_KINDS, **DC_KINDS, **GC_KINDS, **FRAMING_KINDS, **STORE_KINDS, **RETAIL)


def builds_offered():
    """[(build key, label, [(kind, label), ...]), ...] for the new-project form, retail only while it is offered."""
    return [(k, label, list(kinds.items())) for k, label, kinds in BUILDS if k != "retail" or SHOW_RETAIL]


def estimate_total(p):
    """The project's current price, from the estimator of its build."""
    if p["info"].get("bid_trade"):      # a subcontractor's own project: the price of the one trade it bids (tradebid.py)
        b = next((x for x in p.get("trade_bids") or [] if x["trade"] == p["info"]["bid_trade"]), None)
        return ((b or {}).get("totals") or {}).get("total", 0)
    import wallquote
    if wallquote.in_use(p):             # the wall quote priced with your own rates (wallquote.py)
        return wallquote.basis(p)["total"]
    kind = p["info"].get("kind") or "retail"
    if is_geo(kind):
        return (p.get("walls_state") or {}).get("bid") or 0
    if is_dc(kind):
        return (p.get("dc_state") or {}).get("total") or 0
    if is_gc(kind):
        return (p.get("gc_state") or {}).get("total") or 0
    if is_framing(kind):
        return (p.get("fr_state") or {}).get("total") or 0
    if is_store(kind):
        return (p.get("rs_state") or {}).get("total") or 0
    return (p.get("totals") or {}).get("total", 0)


# ---------- company profile (one per computer; used on proposals, invoices, change orders and the QuickBooks files) ----------
COMPANY_PATH = os.path.join(USER_DIR, "company.json")
COMPANY_FIELDS = ("name", "street", "city", "state", "zip", "phone", "email", "website", "license", "contact", "title",
                  "terms_days", "retainage_pct", "validity_days", "qb_income_account", "qb_ar_account", "qb_retainage_account",
                  "qb_item_prefix", "qb_terms", "co_markup_note", "proposal_intro", "payment_terms")
COMPANY_DEFAULTS = {"name": "", "street": "", "city": "", "state": "", "zip": "", "phone": "", "email": "", "website": "",
                    "license": "", "contact": "", "title": "", "terms_days": 30, "retainage_pct": 10.0, "validity_days": 30,
                    "qb_income_account": "Construction Income", "qb_ar_account": "Accounts Receivable",
                    "qb_retainage_account": "Retainage Receivable", "qb_item_prefix": "", "qb_terms": "Net 30",
                    "co_markup_note": "", "proposal_intro": "", "payment_terms": ""}


def get_company(real=False):
    """The company profile. While demo mode is on (names.py) every page, proposal and model shows a prospect's company in
    its place; real=True reads your own profile (the Company profile page, the names workbook)."""
    c = dict(COMPANY_DEFAULTS)
    try:
        with open(COMPANY_PATH, encoding="utf-8") as f:
            c.update({k: v for k, v in json.load(f).items() if k in COMPANY_FIELDS})
    except (FileNotFoundError, ValueError):
        pass
    if not real:
        try:
            import names
            c = names.effective_company(c)
        except Exception:     # names.py missing or its file unreadable: your own profile
            pass
    return c


def put_company(upd, real=True, notify=True):
    """Change your own company profile (never the demo company). notify: tell the contractor names (their workbook and
    the open model windows) that a name may have changed."""
    c = get_company(real=True)
    for k, v in (upd or {}).items():
        if k not in COMPANY_FIELDS:
            continue
        if k in ("terms_days", "validity_days"):
            try:
                v = max(0, int(float(v)))
            except (TypeError, ValueError):
                continue
        elif k == "retainage_pct":
            try:
                v = min(100.0, max(0.0, float(v)))
            except (TypeError, ValueError):
                continue
        else:
            v = str(v or "").strip()[:400 if k in ("proposal_intro", "payment_terms", "co_markup_note") else 120]
        c[k] = v
    with _lock:
        tmp = COMPANY_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(c, f, indent=1)
        os.replace(tmp, COMPANY_PATH)
    if notify:
        try:
            import names
            names.bump()
        except Exception:
            pass
    return c

# Statewide sales tax rates on materials, July 2026 (Tax Foundation, 2026 midyear table; California, Utah and Virginia include
# the add-on every county there charges). County and city tax comes on top and is typed by the estimator.
SALES_TAX = {"AL": 4, "AK": 0, "AZ": 5.6, "AR": 6.5, "CA": 7.25, "CO": 2.9, "CT": 6.35, "DE": 0, "DC": 6, "FL": 6, "GA": 4, "HI": 4,
             "ID": 6, "IL": 6.25, "IN": 7, "IA": 6, "KS": 6.5, "KY": 6, "LA": 5, "ME": 5.5, "MD": 6, "MA": 6.25, "MI": 6, "MN": 6.875,
             "MS": 7, "MO": 4.225, "MT": 0, "NE": 5.5, "NV": 6.85, "NH": 0, "NJ": 6.625, "NM": 4.875, "NY": 4, "NC": 4.75, "ND": 5,
             "OH": 5.75, "OK": 4.5, "OR": 0, "PA": 6, "RI": 7, "SC": 6, "SD": 4.2, "TN": 7, "TX": 6.25, "UT": 6.1, "VT": 6, "VA": 5.3,
             "WA": 6.5, "WV": 6, "WI": 5, "WY": 4}


def state_in(location):
    """The state a "City, ST" location ends with, or ""."""
    m = re.search(r",\s*([A-Za-z]{2})\.?(?:\s+\d{5}(?:-\d{4})?)?\s*$", str(location or ""))
    return m.group(1).upper() if m and m.group(1).upper() in SALES_TAX else ""


def follow_location(info, sent, before=None):
    """The state follows a location that names one, and the sales tax follows the state, unless the person typed their own.
    info: the project's details with the new values in; sent: what was sent; before: the details as they were."""
    st = state_in(info.get("location"))
    if st and (before is None or info.get("location") != before.get("location")) and info.get("state") in ("", None, (before or {}).get("state", "NJ")):
        info["state"] = st
    st, old = info.get("state"), (before or {}).get("state", "NJ")
    if st == old or st not in SALES_TAX:
        return
    try:
        tax = float(info.get("markup_tax") or 0)
    except (TypeError, ValueError):
        return
    if abs(tax - (SALES_TAX.get(old, 6.625))) < 1e-9 and not (before is None and "markup_tax" in sent):
        info["markup_tax"] = SALES_TAX[st]


def new_project(fields):
    pid = time.strftime("%Y%m%d-") + uuid.uuid4().hex[:6]
    os.makedirs(os.path.join(PROJ_DIR, pid, "files"), exist_ok=True)
    os.makedirs(os.path.join(PROJ_DIR, pid, "sheets"), exist_ok=True)
    p = {"id": pid, "created": time.strftime("%Y-%m-%d %H:%M"),
         "info": {"name": "Untitled project", "kind": "walls", "location": "", "state": "NJ", "gsf": 0, "labor": "Union / prevailing wage",
                  "wall_height": 12.0, "start_date": time.strftime("%Y-%m-%d"), "duration_weeks": 12,
                  "markup_tax": 6.625, "markup_cont": 5.0, "markup_ohp": 12.0},
         "files": [], "sheets": [], "takeoff": [], "bom": [], "ve": [], "ve_ai": [], "log": [], "totals": {}}
    p["info"].update(fields or {})
    follow_location(p["info"], fields or {})
    if p["info"].get("kind") not in kinds_offered():   # a type not offered (retail while it is hidden) starts as retaining walls
        p["info"]["kind"] = "walls"
    save_project(p)
    return p

def project_path(pid, *parts):
    safe = "".join(c for c in pid if c.isalnum() or c == "-")
    return os.path.join(PROJ_DIR, safe, *parts)

def load_project(pid):
    with _lock, open(project_path(pid, "project.json"), encoding="utf-8") as f:
        return json.load(f)

def save_project(p):
    with _lock:
        tmp = project_path(p["id"], "project.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(p, f)
        os.replace(tmp, project_path(p["id"], "project.json"))

def list_projects():
    out = []
    for pid in sorted(os.listdir(PROJ_DIR), reverse=True):
        try:
            p = load_project(pid)
            kind = p["info"].get("kind") or "retail"
            out.append({"id": pid, "name": p["info"].get("name"), "created": p["created"], "kind": kind, "build": build_of(kind),
                        "total": estimate_total(p) or (0 if p["info"].get("bid_trade") else (p.get("totals") or {}).get("total") or 0), "sheets": len(p["sheets"]),
                        "bid_trade": p["info"].get("bid_trade") or "", "sub_type": p["info"].get("sub_type") or ""})
        except Exception:
            pass
    return out

# ---------- learning store ----------
SCHEMA = """
CREATE TABLE IF NOT EXISTS price_history(id INTEGER PRIMARY KEY, descr TEXT, material_key TEXT, unit TEXT,
  unit_cost REAL, qty REAL, state TEXT, date TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS lead_history(id INTEGER PRIMARY KEY, descr TEXT, material_key TEXT, lead_weeks REAL,
  qty REAL, date TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS corrections(id INTEGER PRIMARY KEY, code TEXT, method TEXT, predicted REAL, final REAL,
  project TEXT, date TEXT);
CREATE TABLE IF NOT EXISTS symbol_library(signature TEXT PRIMARY KEY, code TEXT, label TEXT, uses INTEGER DEFAULT 0,
  updated TEXT);
CREATE TABLE IF NOT EXISTS match_aliases(norm TEXT PRIMARY KEY, descr TEXT, material_key TEXT, uses INTEGER DEFAULT 0,
  source TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS learned_cues(id INTEGER PRIMARY KEY, task TEXT, field TEXT, cue TEXT, uses INTEGER DEFAULT 1,
  source TEXT, updated TEXT, UNIQUE(task, field, cue));
CREATE TABLE IF NOT EXISTS ai_examples(id INTEGER PRIMARY KEY, task TEXT, input TEXT, output TEXT, source TEXT, created TEXT);
"""

def db(path=None):
    """The learning store (path: a practice run's own copy, so practice data never mixes with yours)."""
    con = sqlite3.connect(path or DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con
