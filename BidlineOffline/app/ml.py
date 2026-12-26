"""Machine-learning models.

* Unit-price model: gradient-boosted trees on log(unit cost) by material, group, CSI division, state, quantity and date.
* Lead-time models: gradient-boosted quantile regression (p50 and p90 weeks).
* Description matcher: TF-IDF character n-grams to map your own price/lead records onto the material catalog.
* Correction learner: learns how far each takeoff method (geometry, schedule, symbol, vision) is off for each
  assembly, from the quantities you correct, with Bayesian shrinkage so a few edits don't overreact.

Models start from seed data generated from the reference catalog, so they work on day one. Import your own
price history and supplier lead times (Models page) and retrain: your records are weighted 5x over the seed.
"""
import threading
import datetime as dt, json, math, os, re, time
import numpy as np
import joblib
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder
import store

CAT = ["material", "group", "div", "state"]
PRICE_NUM = ["log_qty", "t", "ref_lc"]
LEAD_NUM = ["log_qty", "t", "moy", "ref50", "ref90"]
EPOCH = dt.date(2024, 1, 1)
MODEL_FILE = os.path.join(store.MODEL_DIR, "models.joblib")
_cache = {"bundle": None, "mtime": None}

def catalog():
    return {m["key"]: m for m in store.load_data("materials.json")}

def model_catalog(cat=None):
    """The materials the learned price and lead models cover. The trade estimators' starter bundles (one per assembly,
    marked "starter") stay out of them: each is priced from its catalog price by the same rules the models learn from the
    seed data (state factor, escalation, volume), or from your own price records for it once you import some."""
    return {k: m for k, m in (cat or catalog()).items() if not m.get("starter")}

def _own_prices(keys):
    """Your latest price records (up to 5) for each of these materials, newest first."""
    out = {}
    if not keys:
        return out
    try:
        con = store.db()
        for r in con.execute("SELECT material_key, unit_cost FROM price_history WHERE material_key LIKE 'tr\\_%' ESCAPE '\\' "
                             "AND unit_cost > 0 ORDER BY date DESC, id DESC"):
            if r["material_key"] in keys and len(out.setdefault(r["material_key"], [])) < 5:
                out[r["material_key"]].append(float(r["unit_cost"]))
        con.close()
    except Exception:
        return {}
    return out

def starter_price(m, state, qty, date_str, own=None, old=False, mf=None):
    """(unit price, lead p50, lead p90) of a starter material: the median of your own latest records when there are any,
    otherwise the catalog's starter price (old: the one before BidLine changed it) x the state's material factor x escalation x the volume discount.
    mf: that factor when it is already known, for a long run of prices."""
    if own:
        return round(float(np.median(own)), 4), float(m.get("lead_p50", 0)), float(m.get("lead_p90", 0))
    mf = state_factor(state) if mf is None else mf
    esc = 1.04 ** (months(date_str) / 12 - 2.4)
    vol = 1 - 0.035 * math.log10(max(float(qty or 1), 1))
    return round(float((old and m.get("model_cost")) or m["unit_cost"]) * mf * esc * vol, 4), float(m.get("lead_p50", 0)), float(m.get("lead_p90", 0))

def state_factor(state):
    return regions()["states"].get(str(state or "").upper(), [1.0, 1.0])[0]

def regions():
    return store.load_data("regions.json")

def months(date_str):
    try:
        d = dt.date.fromisoformat(str(date_str)[:10])
    except ValueError:
        d = dt.date.today()
    return (d.year - EPOCH.year) * 12 + d.month - EPOCH.month

def _row(key, state, qty, date_str, cat=None):
    m = (cat if cat is not None else catalog()).get(key, {})      # cat: the catalog already read, for a long run of rows
    return {"material": key, "group": m.get("group", "custom"), "div": (m.get("csi") or "00")[:2], "state": state or "US",
            "log_qty": math.log10(max(qty or 1, 1)), "t": months(date_str), "moy": int(str(date_str)[5:7] or 1),
            "ref_lc": math.log(_model_cost(m)) if m.get("unit_cost") else float("nan"),
            "ref50": m.get("lead_p50", float("nan")), "ref90": m.get("lead_p90", float("nan"))}

def _lbase(row):
    """Lead models learn the residual against the catalog's reference p50 (log1p scale)."""
    r = row.get("ref50")
    return math.log1p(r) if r is not None and r == r else 0.0

# ---------------- seed data ----------------
def seed_rows(n_per=140, rng_seed=7):
    rng = np.random.default_rng(rng_seed)
    reg = regions()["states"]
    states = list(reg) + ["US"] * 6
    price, lead, cat = [], [], catalog()
    for key, m in model_catalog().items():
        for _ in range(n_per):
            st = states[rng.integers(len(states))]
            mf = reg.get(st, [1.0, 1.0])[0]
            t = int(rng.integers(0, 35))
            qty = float(10 ** rng.uniform(0, 4))
            esc = 1.04 ** (t / 12 - 2.4)                      # ~4%/yr escalation, centred on late 2026
            vol = 1 - 0.035 * math.log10(qty)               # volume discount
            p = _model_cost(m) * mf * esc * vol * rng.lognormal(0, 0.09)
            d = (EPOCH + dt.timedelta(days=30.4 * t)).isoformat()
            price.append({**_row(key, st, qty, d, cat), "y": math.log(p), "w": 1.0})
            p50, p90 = m["lead_p50"], m["lead_p90"]
            sigma = max(0.05, math.log(max(p90, 0.5) / max(p50, 0.5)) / 1.2816)
            season = 1.08 if (t % 12) in (2, 3, 4, 5) else 1.0   # spring construction season
            lw = max(0.0, max(p50, 0.3) * season * rng.lognormal(0, sigma)) if p90 > 0 else 0.0
            row = _row(key, st, qty, d, cat)
            lead.append({**row, "y": math.log1p(lw) - _lbase(row), "w": 1.0})
    return price, lead

# ---------------- description matcher ----------------
SYN = {"gwb_58x": "drywall sheetrock gyp board type x 5/8", "gwb_58mr": "greenboard mold resistant drywall",
       "stud_362": "metal framing stud 362 3 5/8 steel stud", "stud_600": "metal framing stud 600 6 inch steel stud",
       "track_362": "runner track 362", "troffer": "lay-in light fixture 2x4 2x2 panel", "downlight": "recessed can light",
       "act_tile": "ceiling tile lay-in acoustical", "act_grid": "ceiling grid t-bar", "lvt": "vinyl plank resilient",
       "panel_225": "electrical panel breaker panel", "rtu_5t": "rooftop unit hvac package unit", "mc_cable": "mc wire cable 12/2",
       "hm_door": "steel door metal door", "hm_frame": "door frame steel frame", "wd_door": "wood door solid core",
       "hardware": "lockset hinges closer door hardware", "batt_ins": "insulation fiberglass batt sound attenuation",
       "joint_comp": "mud compound", "paint": "paint latex gallon", "storefront": "glass storefront aluminum framing",
       # how supplier quotes and invoices commonly abbreviate things
       "gwb_58x_more": "", "conc_4000": "readymix ready mix 4k 4000 psi", "conc_3000": "readymix ready mix 3k 3000 psi",
       "rebar": "rebar black rebar reinf reinforcing steel gr60 grade 60 cut bent fab #4 #5 #6", "cmu_8": "cmu 8x8x16 8 in concrete block",
       "cmu_12": "cmu 12x8x16 12 in concrete block", "steel_deck": "roof deck b deck type b 1-1/2 metal deck",
       "geotextile": "filter fabric nonwoven nw geotextile", "hma": "hma hot mix asphalt surface course paving",
       "srw_unit": "srw block segmental wall block retaining wall block face unit", "wd_door": "scwd solid core wood door birch veneer",
       "act_tile_more": "", "em_light": "em emergency bug eye twin head battery unit", "transformer": "xfmr kva dry type 480 208/120",
       "data_cable": "cat6 cat 6 utp plenum data cable", "lav": "lav lavatory sink wall mount", "copper": "cu copper tube type l",
       "corner_bead": "cornerbead corner bead drywall trim"}
SYN["gwb_58x"] += " gwb fc firecode gypsum board gyp bd"
SYN["gwb_58mr"] += " mr gyp bd mold tough moisture resistant gypsum 5/8 type x"
SYN["batt_ins"] += " safb mineral wool sound attenuation fire batt"
SYN["act_tile"] += " act acoustical ceiling tile fissured 24x24 2x2"
SYN["hardware"] += " hdw set"
SYN["troffer"] += " led flat panel troffer"
for _k in ("gwb_58x_more", "act_tile_more"):
    SYN.pop(_k)
# supplier shorthand, spelled out before matching ("5/8 FC GWB" -> "... type x firecode gypsum board")
ABBREV = {"gwb": "gypsum board drywall", "gyp": "gypsum", "bd": "board", "fc": "type x firecode", "mr": "moisture resistant",
          "safb": "sound attenuation batt insulation", "act": "acoustic ceiling tile", "hdw": "door hardware set",
          "cmu": "concrete masonry unit block", "xfmr": "transformer", "nw": "nonwoven", "lav": "lavatory", "cu": "copper",
          "rtu": "rooftop unit", "hm": "hollow metal", "scwd": "solid core wood door", "dga": "dense graded aggregate base",
          "hma": "hot mix asphalt", "srw": "segmental retaining wall unit", "wwf": "welded wire reinforcement",
          "mtl": "metal", "galv": "galvanized", "ga": "gauge", "conc": "concrete", "reinf": "reinforcing", "insul": "insulation",
          "exh": "exhaust", "recept": "receptacle", "em": "emergency light", "perf": "perforated", "porc": "porcelain"}
QUALIFIERS = {"epoxy", "lean", "flowable"}   # words that make a catalog item a special variant of a common one
NOT_MATERIAL = re.compile(r"\b(rental|rent|allowance)\b|/\s*mo\b|per month", re.I)


def _sizes(text):
    """The sizes in a description: 5/8, 3-5/8, 12, 4000 (commas dropped)."""
    return set(re.findall(r"\d+(?:[./-]\d+)*", str(text).replace(",", "")))


def expand_abbrev(text):
    words = re.findall(r"[A-Za-z]+", text.lower())
    extra = [ABBREV[w] for w in words if w in ABBREV]
    return text + (" " + " ".join(extra) if extra else "")


def alias_norm(text):
    """How a description is compared with the ones you corrected: case, punctuation and spacing don't count."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9/#.\- ]+", " ", str(text or "").lower())).strip()


def aliases():
    """Descriptions you matched by hand (or that a practice run was taught): {normalised text: material key}; a blank
    key means "not a catalog item"."""
    con = store.db()
    out = {r["norm"]: r["material_key"] or "" for r in con.execute("SELECT norm, material_key FROM match_aliases")}
    con.close()
    return out


def add_alias(descr, key, source="correction"):
    """Remember that this description is that material (key) or no catalog item at all (key ''). Returns the stored norm."""
    n = alias_norm(descr)
    if not n:
        return None
    key = key if key in catalog() else ""
    con = store.db()
    con.execute("INSERT INTO match_aliases(norm, descr, material_key, uses, source, updated) VALUES(?,?,?,1,?,?) "
                "ON CONFLICT(norm) DO UPDATE SET material_key=excluded.material_key, uses=uses+1, source=excluded.source, updated=excluded.updated",
                (n, str(descr)[:200], key, source, time.strftime("%Y-%m-%d %H:%M")))
    con.commit()
    con.close()
    return n


def alias_rows():
    con = store.db()
    out = [dict(r) for r in con.execute("SELECT * FROM match_aliases ORDER BY updated DESC")]
    con.close()
    return out


def remove_alias(norm):
    con = store.db()
    con.execute("DELETE FROM match_aliases WHERE norm=?", (norm,))
    con.commit()
    con.close()


class Matcher:
    def __init__(self, use_aliases=True):
        # quotes, invoices and price files are matched to the program's own materials, as before the trade estimators;
        # a starter bundle (tr_*) is reached only by a description you matched to it by hand
        cat = model_catalog()
        self.keys = list(cat)
        self.alias = aliases() if use_aliases else {}
        self._anames = list(self.alias)
        if self._anames:     # near matches to a description you matched by hand (the same words with a typo)
            self._avec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True).fit(self._anames)
            self._aX = self._avec.transform(self._anames)
        docs = [f"{m['desc']} {m['group']} {k.replace('_', ' ')} {SYN.get(k, '')}" for k, m in cat.items()]
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True).fit(docs)
        self.X = self.vec.transform(docs)
        self._sizes = [_sizes(cat[k]["desc"]) for k in self.keys]
        self._quals = [set(re.findall(r"[a-z]+", cat[k]["desc"].lower())) & QUALIFIERS for k in self.keys]

    def match(self, text, min_score=0.35):
        n = alias_norm(text)
        if n in self.alias:                  # a description you matched by hand: exactly what you said
            return (self.alias[n] or None), 1.0
        if self._anames and n:      # the same words with a typo, and exactly the same sizes ("8 in" CMU is not "12 in")
            sim = cosine_similarity(self._avec.transform([n]), self._aX)[0]
            q = _sizes(n)
            for i in np.argsort(-sim)[:3]:
                if sim[i] >= 0.85 and _sizes(self._anames[i]) == q:
                    return (self.alias[self._anames[i]] or None), float(sim[i])
        if NOT_MATERIAL.search(text):        # rentals and allowances are not material prices
            return None, 0.0
        s = cosine_similarity(self.vec.transform([expand_abbrev(text)]), self.X)[0]
        # sizes decide between close candidates: '12" CMU' is the 12 in unit, not the 8 in one
        q, words = _sizes(text), set(re.findall(r"[a-z]+", expand_abbrev(text).lower()))
        best, best_s = None, -1.0
        for i in np.argsort(-s)[:6]:
            c = self._sizes[i]
            adj = float(s[i]) + (0.12 * len(q & c) - (0.12 if q and c and not q & c else 0.0) if q else 0.0)
            adj -= 0.15 * len(self._quals[i] - words)                           # an epoxy or lean variant needs saying so
            if adj > best_s:
                best, best_s = i, adj
        return (self.keys[best], best_s) if best_s >= min_score else (None, best_s)

# ---------------- user data ----------------
def user_rows(db_path=None):
    con = store.db(db_path)
    price, lead = [], []
    starter = {k for k, m in catalog().items() if m.get("starter")}     # priced from your records directly (starter_price)
    for r in con.execute("SELECT * FROM price_history WHERE material_key IS NOT NULL AND unit_cost > 0"):
        if r["material_key"] in starter:
            continue
        price.append({**_row(r["material_key"], r["state"], r["qty"] or 1, r["date"]), "y": math.log(r["unit_cost"]), "w": 5.0})
    for r in con.execute("SELECT * FROM lead_history WHERE material_key IS NOT NULL AND lead_weeks >= 0"):
        if r["material_key"] in starter:
            continue
        row = _row(r["material_key"], "US", r["qty"] or 1, r["date"])
        lead.append({**row, "y": math.log1p(r["lead_weeks"]) - _lbase(row), "w": 5.0})
    con.close()
    return price, lead

def _frame(rows, cols):
    X = np.empty((len(rows), len(cols)), dtype=object)
    for i, r in enumerate(rows):
        X[i] = [r[c] for c in cols]
    return X

def _pipe(num_cols, loss="squared_error", quantile=None):
    cols = CAT + num_cols
    pre = ColumnTransformer([("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1,
                                                     encoded_missing_value=-1), list(range(len(CAT))))],
                            remainder="passthrough")
    kw = dict(loss=loss, max_iter=300, learning_rate=0.06, max_leaf_nodes=31 if quantile is None else 15,
              min_samples_leaf=20 if quantile is None else 60, l2_regularization=0.5,
              categorical_features=list(range(len(CAT))), random_state=0)
    if quantile is not None:
        kw["quantile"] = quantile
    return Pipeline([("pre", pre), ("gb", HistGradientBoostingRegressor(**kw))]), cols

def train(db_path=None, model_file=None):
    """Fit the three models on the seed rows plus your records. db_path / model_file: a practice run's own store and
    model file, which never touch yours."""
    t0 = time.time()
    sp, sl = seed_rows()
    up, ul = user_rows(db_path)
    price, lead = sp + up, sl + ul
    rng = np.random.default_rng(1)

    def fit(rows, num_cols, **kw):
        pipe, cols = _pipe(num_cols, **kw)
        X, y, w = _frame(rows, cols), np.array([r["y"] for r in rows], float), np.array([r["w"] for r in rows], float)
        idx = rng.permutation(len(rows))
        cut = int(0.85 * len(rows))
        tr, te = idx[:cut], idx[cut:]
        pipe.fit(X[tr], y[tr], gb__sample_weight=w[tr])
        pred = pipe.predict(X[te])
        pipe.fit(X, y, gb__sample_weight=w)
        return pipe, y[te], pred

    price_m, yt, yp = fit(price, PRICE_NUM)
    mape = float(np.median(np.abs(np.exp(yp) / np.exp(yt) - 1)))
    lead50, lt, lp = fit(lead, LEAD_NUM, loss="quantile", quantile=0.5)
    lead90, lt9, lp9 = fit(lead, LEAD_NUM, loss="quantile", quantile=0.9)
    cover = float(np.mean(lt9 <= lp9))
    info = {"trained": time.strftime("%Y-%m-%d %H:%M"), "seconds": round(time.time() - t0, 1),
            "price_rows_seed": len(sp), "price_rows_user": len(up), "lead_rows_seed": len(sl), "lead_rows_user": len(ul),
            "price_median_abs_pct_error": round(mape * 100, 1), "lead_p50_median_abs_pct_error": round(float(np.median(np.abs(np.exp(lp - lt) - 1))) * 100, 1),
            "lead_p90_coverage_pct": round(cover * 100, 1), "catalog_keys": sorted(model_catalog())}
    # written beside it and moved into place, so a page asking for the models while they train never reads half a file
    target = model_file or MODEL_FILE
    tmp = target + f".{os.getpid()}.{threading.get_ident()}.tmp"
    joblib.dump({"price": price_m, "lead50": lead50, "lead90": lead90, "info": info}, tmp)
    os.replace(tmp, target)
    if target == MODEL_FILE:
        _cache["bundle"] = None
    return info

def bundle(model_file=None):
    if model_file and model_file != MODEL_FILE:        # a practice run's model: read as it is
        return joblib.load(model_file)
    if not os.path.exists(MODEL_FILE):
        train()
    mt = os.path.getmtime(MODEL_FILE)
    if _cache["bundle"] is None or _cache["mtime"] != mt:
        _cache["bundle"], _cache["mtime"] = joblib.load(MODEL_FILE), mt
        known = set(_cache["bundle"]["info"].get("catalog_keys") or [])
        if not known or set(model_catalog()) - known:     # materials added to the catalog since the models were trained
            train()
            return bundle()
    return _cache["bundle"]

def model_info():
    return bundle()["info"] if os.path.exists(MODEL_FILE) else None

def _model_cost(m):
    """The catalog price the models learn from. A starter price changed later keeps the one before here (pricefix.py), so the
    learned models, and every other price they give, stay as they are."""
    return m.get("model_cost") or m.get("unit_cost")

def _recorded(keys):
    """Which of these materials you have price records for."""
    if not keys:
        return set()
    con = store.db()
    try:
        return {r["material_key"] for r in con.execute("SELECT DISTINCT material_key FROM price_history WHERE material_key IS NOT NULL AND unit_cost > 0") if r["material_key"] in keys}
    finally:
        con.close()

def predict_materials(reqs, state, date_str, model_file=None, old=False):
    """reqs: list of (material_key, qty). Returns {key: (unit_price, lead_p50, lead_p90)}. old: starter prices from before BidLine changed them."""
    if not reqs:
        return {}
    cat = catalog()
    st_keys = {k for k, _ in reqs if (cat.get(k) or {}).get("starter")}
    own = _own_prices(st_keys)
    mf = state_factor(state)
    out = {k: starter_price(cat[k], state, q, date_str, own.get(k), old, mf) for k, q in reqs if k in st_keys}
    reqs = [(k, q) for k, q in reqs if k not in st_keys]
    if not reqs:
        return out
    b = bundle(model_file)
    rows = [_row(k, state, q, date_str, cat) for k, q in reqs]
    Xp = _frame(rows, CAT + PRICE_NUM)
    Xl = _frame(rows, CAT + LEAD_NUM)
    base = np.array([_lbase(r) for r in rows])
    pp = np.exp(b["price"].predict(Xp))
    l5, l9 = np.expm1(base + b["lead50"].predict(Xl)), np.expm1(base + b["lead90"].predict(Xl))
    changed = {k for k, _ in reqs if "model_cost" in (cat.get(k) or {})}
    changed = set() if old else changed - _recorded(changed)      # your own records are what the models already follow
    for (k, _), a, c, d in zip(reqs, pp, l5, l9):
        if k in changed:
            a = a * cat[k]["unit_cost"] / cat[k]["model_cost"]
        c = max(0.0, float(c))
        out[k] = (round(float(a), 4), round(c, 1), round(max(c, float(d)), 1))
    return out

# ---------------- importing your data ----------------
# column headings an import accepts: the exact names first, then headings that contain one of the words
# (so "Item Description", "Net Unit $", "Ship To State", "Invoice Date" and "Lead Time (weeks)" all work)
_COLS = {
    "desc": (("description", "desc", "item", "material"), ("desc", "item", "material_name", "product")),
    "key": (("material_key", "key"), ()),
    "cost": (("unit_cost", "unit_price", "price", "material", "mat", "cost"), ("unit_cost", "unit_price", "net_unit", "unit_", "price", "cost")),
    "date": (("date", "quote_date", "bid_date"), ("date",)),
    "qty": (("qty", "quantity"), ("qty", "quantity")),
    "state": (("state",), ("state",)),
    "unit": (("unit", "uom"), ("uom", "unit_of_measure")),
    "lead": (("lead_weeks", "lead_time", "lead", "weeks"), ("lead", "weeks")),
}
_NOT_COST = ("ext", "total", "amount", "qty", "quantity", "uom", "unit_of_measure", "line", "po")


def _norm(h):
    return re.sub(r"[^a-z0-9]+", "_", str(h or "").strip().lower()).strip("_")


def _columns(headers, kind):
    """Which heading holds each field. Exact names win; otherwise the first heading containing one of the words."""
    hs = [(h, _norm(h)) for h in headers if h is not None]
    out, used = {}, set()
    for field, (exact, contains) in _COLS.items():
        if field == "cost" and kind != "price" or field == "lead" and kind != "lead":
            continue
        pick = next((h for h, n in hs if n in exact and h not in used), None)
        if pick is None:
            for h, n in hs:
                if h in used or not any(w in n for w in contains):
                    continue
                if field == "cost" and any(w in n.split("_") or n.startswith(w) for w in _NOT_COST):
                    continue
                if field == "desc" and re.search(r"(^|_)(no|num|number|code|id|sku)$", n):
                    continue
                pick = h
                break
        if pick is not None:
            out[field] = pick
            used.add(pick)
    return out


def _iso_date(v):
    """A date as YYYY-MM-DD from ISO text, US month/day/year, or a spreadsheet date; None when it can't be read."""
    if v is None or v == "":
        return None
    if isinstance(v, (dt.date, dt.datetime)):
        return v.strftime("%Y-%m-%d")
    t = str(v).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%Y/%m/%d"):
        try:
            return dt.datetime.strptime(t[:10] if fmt == "%Y-%m-%d" else t, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _weeks(v):
    """A lead time in weeks from a number, "12-14 wks" (the middle), "35 days", "in stock" (0); None for TBD."""
    n = _f(v)
    if n is not None:
        return n
    t = str(v or "").strip().lower()
    if not t:
        return None
    if "stock" in t:
        return 0.0
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", t)]
    if not nums:
        return None
    w = sum(nums[:2]) / len(nums[:2])
    if "day" in t:
        w /= 7
    elif "month" in t or re.search(r"\bmo\b", t):
        w *= 4.345
    return round(w, 2)


OUTLIER = 4.0   # a price this many times above or below the reference is probably in another unit or off by a decimal


def expected_price(key, state):
    m = catalog().get(key) or {}
    if not m.get("unit_cost"):
        return None
    return m["unit_cost"] * regions()["states"].get(str(state or "").upper(), [1.0, 1.0])[0]


def import_records(rows, kind, default_state="US", db_path=None, skip_outliers=False, detail=False):
    """rows: list of dicts with flexible headers. kind: 'price' or 'lead'. db_path: a practice run's own store.
    A price in another unit is put in the catalog's (per MSF -> per SF, per ton -> per pound, and the conversions you
    taught); a price still 4x above or below the reference is flagged (a decimal slip, an unknown unit) and skip_outliers
    leaves it out. Rows repeated word for word in one file are counted once. detail: also return what happened to each row."""
    import readers
    mt = Matcher()
    con = store.db(db_path)
    added, unmatched, matched, skipped = 0, [], [], {"no price" if kind == "price" else "no lead time": 0, "date not read": 0}
    flags, outcome, seen, converted = [], [], set(), 0
    if kind == "price":
        skipped["price far off"] = 0
    skipped["duplicate"] = 0
    cols = _columns(list(rows[0]) if rows else [], kind)
    g = lambda r, field: r.get(cols[field]) if field in cols else None
    for i, r in enumerate(rows):
        o = {"row": i + 1, "key": None, "status": ""}
        outcome.append(o)
        desc = str(g(r, "desc") or "").strip()
        if not desc:
            o["status"] = "blank"
            continue
        sig = tuple(str(g(r, f) or "") for f in ("desc", "cost", "lead", "qty", "state", "date", "unit"))
        if sig in seen:
            skipped["duplicate"] += 1
            o["status"] = "duplicate"
            continue
        seen.add(sig)
        key = str(g(r, "key") or "").strip() or None
        score = 1.0
        if not key or key not in catalog():
            key, score = mt.match(desc)
            if key:
                matched.append({"desc": desc, "key": key, "material": catalog()[key]["desc"], "score": round(score, 2)})
        o["key"] = key
        if not key:
            unmatched.append(desc)
            o["status"] = "unmatched"
            continue
        raw_date = g(r, "date")
        date = _iso_date(raw_date)
        if date is None:
            if raw_date not in (None, ""):
                skipped["date not read"] += 1
            date = dt.date.today().isoformat()
        o["date"] = date
        qty = _f(g(r, "qty")) or 1
        if kind == "price":
            cost = _f(g(r, "cost"))
            if not cost:
                skipped["no price"] += 1
                o["status"] = "no price"
                continue
            unit = str(g(r, "unit") or "").strip().upper()
            cu = readers.catalog_units(key, unit, cost, qty)
            if cu.get("converted"):
                cost, qty, unit, o["converted"] = cu["catalog_price"], cu["catalog_qty"], cu["catalog_unit"], True
                converted += 1
            st = str(g(r, "state") or default_state).strip().upper()[:2] or default_state
            ref = expected_price(key, st)
            o["cost"] = cost
            if ref and (cost / ref > OUTLIER or cost / ref < 1 / OUTLIER):
                flags.append({"desc": desc, "key": key, "cost": round(cost, 4), "expected": round(ref, 4), "ratio": round(cost / ref, 2),
                              "unit": unit, "catalog_unit": catalog()[key]["unit"]})
                if skip_outliers:
                    skipped["price far off"] += 1
                    o["status"] = "price far off"
                    continue
            con.execute("INSERT INTO price_history(descr,material_key,unit,unit_cost,qty,state,date,source) VALUES(?,?,?,?,?,?,?,?)",
                        (desc, key, unit, cost, qty, st, date, "import"))
        else:
            wk = _weeks(g(r, "lead"))
            o["weeks"] = wk
            if wk is None:
                skipped["no lead time"] += 1
                o["status"] = "no lead time"
                continue
            con.execute("INSERT INTO lead_history(descr,material_key,lead_weeks,qty,date,source) VALUES(?,?,?,?,?,?)",
                        (desc, key, wk, qty, date, "import"))
        added += 1
        o["status"] = "added"
    con.commit()
    con.close()
    out = {"added": added, "unmatched": unmatched[:50], "unmatched_count": len(unmatched), "matched": matched[:300],
           "columns": cols, "skipped": skipped, "flags": flags[:200], "flag_count": len(flags), "converted": converted}
    if detail:
        out["rows"] = outcome
    return out


def rows_from_file(name, data, kind="price", default_state=""):
    """A file to import, as rows of {heading: value}: CSV, an Excel workbook (its largest sheet, from the heading row
    down) or a supplier quote PDF (read by the quote reader, one row per priced line)."""
    low = (name or "").lower()
    if low.endswith(".csv"):
        import csv, io
        return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig", errors="replace"))))
    if low.endswith(".pdf"):
        if kind != "price":
            raise ValueError("A quote PDF gives prices: import it as price history.")
        import readers
        q = readers.read_quote(readers.rows_from_pdf(data))
        st = q.get("state") or default_state
        rows = [{"Description": ln["desc"], "Unit": ln["unit"], "Unit Cost": ln["unit_price"], "Qty": ln["qty"], "State": st,
                 "Date": q.get("date") or ""} for ln in q["lines"] if ln["kind"] != "other"]
        if not rows:
            raise ValueError("No priced lines were found in that PDF. Is it a supplier quote with a line table?")
        return rows
    import io
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    ws = max(wb.worksheets, key=lambda w: w.max_row or 0)
    it = ws.iter_rows(values_only=True)
    head = None
    for r in it:   # the heading row: the first with a description-like column (title rows above it are fine)
        if r and "desc" in _columns([str(c).strip() for c in r if isinstance(c, str)], kind):
            head = [str(c or "").strip() for c in r]
            break
    if not head:
        raise ValueError("No heading row with a Description or Item column was found.")
    rows = []
    for r in it:
        rows.append({head[i]: r[i] for i in range(min(len(head), len(r)))})
    return rows

def _f(v):
    try:
        return float(str(v).replace("$", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return None

# ---------------- correction learner ----------------
PRIOR = 3.0   # pseudo-observations at factor 1.0

def log_correction(code, method, predicted, final, project):
    if not predicted or predicted <= 0 or final is None or final < 0 or method == "manual":
        return
    con = store.db()
    con.execute("INSERT INTO corrections(code,method,predicted,final,project,date) VALUES(?,?,?,?,?,?)",
                (code, method, predicted, final, project, dt.date.today().isoformat()))
    con.commit()
    con.close()

def correction_factors():
    """{(code, method): (factor, n)} using a shrunk geometric mean of final/predicted ratios."""
    con = store.db()
    acc = {}
    for r in con.execute("SELECT code, method, predicted, final FROM corrections WHERE predicted > 0 AND final > 0"):
        lr = math.log(min(5.0, max(0.2, r["final"] / r["predicted"])))
        s, n = acc.get((r["code"], r["method"]), (0.0, 0))
        acc[(r["code"], r["method"])] = (s + lr, n + 1)
    con.close()
    return {k: (round(math.exp(s / (n + PRIOR)), 4), n) for k, (s, n) in acc.items()}

def correction_table():
    return [{"code": k[0], "method": k[1], "factor": v[0], "n": v[1]} for k, v in sorted(correction_factors().items())]
