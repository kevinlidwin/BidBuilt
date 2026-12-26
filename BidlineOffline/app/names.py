"""Contractor names: every company name a project shows, kept in one place.

Your company, each project's owner / client, general contractor and architect, the bidders on the bid comparison, and the
subcontractors, vendors and consultants each project type starts with. The model windows show them wherever their
placeholders sit ([GC Company Name], [Excavation Sub], Contractor A...), the exports carry them on a Names tab that every
name cell links to, and one workbook in your folder lists them all: change a name there, here, or in any model window and
every place that shows it follows.

  resolve(p)          the names a project shows: {slot: text}, slot like "company.name", "owner.phone", "electrician.name"
  parties(p)          the rows of the project's Contractor names page
  tokens(p)           placeholder text -> slot (what a model window replaces)
  update(p, changes)  change names from a page or a model window
  Demo mode: Bidline shows a prospect's company in place of yours everywhere until it is switched off (get_company()).
  The linked workbook: written whenever a name changes, read back whenever it is saved in Excel (a watcher thread).
"""
import copy, json, os, re, sys, threading, time
import store

NAMES_PATH = os.path.join(store.USER_DIR, "names.json")
WORKBOOK_FILE = "Bidline contractor names.xlsx"
_lock = threading.RLock()
_state = {"v": 0}

COMPANY_FIELDS = ("name", "contact", "title", "phone", "email", "license", "street", "city", "state", "zip", "website")
COMPANY_LABELS = {"name": "Company name", "contact": "Contact", "title": "Contact's title", "phone": "Phone", "email": "Email",
                  "license": "License / registration", "street": "Street", "city": "City", "state": "State", "zip": "ZIP",
                  "website": "Website"}
PARTY_FIELDS = ("name", "contact", "phone", "email")

FIXED = [("owner", "owner", "Owner / client"), ("gc", "gc", "General contractor"), ("architect", "architect", "Architect / engineer")]
BIDDERS = [("bidder-a", "Bidder A", "Contractor A"), ("bidder-b", "Bidder B", "Contractor B"),
           ("bidder-c", "Bidder C", "Contractor C"), ("bidder-d", "Bidder D", "Contractor D")]
# placeholders that mean one of the fixed parties, whatever the project type
FIXED_TOKENS = {"[Owner]": "owner", "[Owner or GC]": "owner", "[GC Company Name]": "gc", "[GC]": "gc",
                "[Architect Name]": "architect", "[Architect]": "architect"}

# The retail store's own project controls name each party a little differently on each tab; one party, all its names.
STORE_PARTIES = [
    ("electrician", "sub", "Electrical", ["[Electrician]", "[Electrician Name]"]),
    ("plumber", "sub", "Plumbing", ["[Plumber]", "[Plumber Name]"]),
    ("hvac-contractor", "sub", "HVAC", ["[HVAC Contractor]", "[HVAC]", "[HVAC Contractor Name]"]),
    ("fire-protection", "sub", "Fire protection", ["[Fire Protection]", "[Fire Protection Name]"]),
    ("flooring", "sub", "Flooring", ["[Flooring Installer]", "[Flooring]", "[Flooring Vendor Name]"]),
    ("drywall-framing", "sub", "Drywall / framing", ["[Drywall / Framing Sub]", "[Drywall/Framing]"]),
    ("ceiling", "sub", "Ceilings", ["[Ceiling Sub]", "[Ceiling / Drywall Sub]"]),
    ("painter", "sub", "Painting", ["[Painter]", "[Painter Name]"]),
    ("glazier", "sub", "Glazing / storefront", ["[Glazier / Storefront]", "[Glazier]", "[Storefront / Glazier]"]),
    ("demolition", "sub", "Demolition", ["[Demolition Sub]"]),
    ("other-sub", "sub", "Other subcontractor", ["[Other Sub]"]),
    ("millwork", "vendor", "Millwork", ["[Millwork Vendor]", "[Millwork]"]),
    ("signage", "vendor", "Signage", ["[Signage Vendor]"]),
    ("fixtures", "vendor", "Store fixtures", ["[Fixture Vendor]"]),
    ("pos", "vendor", "POS", ["[POS Vendor]"]),
    ("security", "vendor", "Security / EAS", ["[Security / EAS Vendor]", "[Security Vendor]"]),
    ("av-music", "vendor", "AV / music", ["[AV / Music Vendor]"]),
    ("mep-engineer", "vendor", "MEP engineer", ["[MEP Engineer]"]),
]
ROLE_LABEL = {"owner": "Owner / client", "gc": "General contractor", "architect": "Architect / engineer", "bidder": "Bidder",
              "sub": "Subcontractor", "vendor": "Vendor / consultant", "other": "Other"}
WHERE = {
    "company": "Proposals, pay applications, invoices and change orders; the wall estimate's Company Profile and every tab "
               "header; the decks and FrameOps proposals; the general contractor line when you are the GC",
    "owner": "Proposals & billing (the client); project controls Setup and the log headers; the wall estimate's Bid to; "
             "the data center's Owner / Client",
    "gc": "Project controls Setup, pay application, change orders and lessons learned; the store's Key Contacts; FrameOps",
    "architect": "Project controls Setup and the RFI and submittal logs; the data center's Architect / Engineer; Key Contacts",
    "bidder": "The bid comparison in project controls; the data center's bid leveling",
    "sub": "Project controls: COI tracker, vendor scorecard and lien waivers",
    "vendor": "Project controls: COI tracker and vendor scorecard",
    "other": "The Names tab of every export",
}


def _slug(token):
    return re.sub(r"[^a-z0-9]+", "-", token.strip("[] ").lower()).strip("-")


def build_parties(build):
    """The subcontractors and vendors a project type starts with: [{id, role, label, tokens}] (fixed parties left out)."""
    if build == "store":
        return [{"id": i, "role": r, "label": l, "tokens": list(t)} for i, r, l, t in STORE_PARTIES]
    import controls_seed as CS
    S = CS.SEEDS.get(build)
    if not S:
        return []
    out = []
    for role, key in (("sub", "subs"), ("vendor", "vendors")):
        for token, trade in S["parties"][key]:
            if token in FIXED_TOKENS:
                continue
            out.append({"id": _slug(token), "role": role, "label": trade, "tokens": [token]})
    return out


def _all_party_tokens():
    """Every project type's placeholders -> party id (a project's controls can hold an earlier type's placeholders)."""
    out = {}
    import controls_seed as CS
    for b in list(CS.SEEDS) + ["store"]:
        for x in build_parties(b):
            for t in x["tokens"]:
                out.setdefault(t, x["id"])
    return out


# ------------------------------------------------------------------ the shared file: demo companies, the workbook, the counter
def _load():
    try:
        with open(NAMES_PATH, encoding="utf-8") as f:
            d = json.load(f)
    except (FileNotFoundError, ValueError):
        d = {}
    d.setdefault("demo", {"active": None, "companies": []})
    d.setdefault("workbook", {})
    d.setdefault("company_history", [])
    d.setdefault("v", 0)
    return d


def _save(d):
    with _lock:
        tmp = NAMES_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, NAMES_PATH)


def version():
    return max(_state["v"], _load().get("v", 0))


def bump(write=True):
    """Something a name depends on changed: windows that poll pick it up; the linked workbook is rewritten."""
    with _lock:
        d = _load()
        d["v"] = max(d.get("v", 0), _state["v"]) + 1
        _state["v"] = d["v"]
        _save(d)
    if write:
        _state["dirty"] = True
        _kick()
    return _state["v"]


def _clean(v, n=120):
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()[:n]


# ------------------------------------------------------------------ demo mode
def demo():
    d = _load()["demo"]
    comps = [c for c in d.get("companies") or [] if isinstance(c, dict) and _clean(c.get("name"))]
    act = d.get("active")
    act = act if isinstance(act, int) and 0 <= act < len(comps) else None
    return {"active": act, "companies": comps, "on": act is not None, "company": comps[act] if act is not None else None}


def set_demo(companies=None, active="keep"):
    with _lock:
        d = _load()
        cur = demo()
        comps = cur["companies"] if companies is None else [
            {f: _clean(c.get(f)) for f in COMPANY_FIELDS} for c in companies if isinstance(c, dict) and _clean(c.get("name"))][:40]
        if active == "keep":
            name = cur["company"]["name"] if cur["company"] else None
            act = next((i for i, c in enumerate(comps) if name and c["name"] == name), None)
        else:
            act = active if isinstance(active, int) and 0 <= active < len(comps) else None
        d["demo"] = {"active": act, "companies": comps}
        _save(d)
    bump()
    return demo()


def effective_company(real=None):
    """Your company profile, or the prospect's in its place while demo mode is on (blank fields fall back to yours only
    for the business terms, never for the identity: a prospect's proposal must not carry your phone or license)."""
    c = dict(real if real is not None else store.get_company(real=True))
    dm = demo()
    if dm["on"]:
        for f in COMPANY_FIELDS:
            c[f] = dm["company"].get(f) or ""
        c["demo"] = True
    return c


def put_company_field(field, value):
    """A company name typed in a model window or on the Names page: the demo company while demo mode is on, else yours."""
    if field not in COMPANY_FIELDS:
        return
    dm = demo()
    if dm["on"]:
        comps = [dict(c) for c in dm["companies"]]
        comps[dm["active"]][field] = _clean(value)
        if field == "name" and not comps[dm["active"]]["name"]:
            return
        set_demo(comps, dm["active"])
        return
    old = store.get_company(real=True).get(field) or ""
    if field == "name" and old and old != _clean(value):
        with _lock:
            d = _load()
            d["company_history"] = ([old] + [x for x in d["company_history"] if x != old])[:10]
            _save(d)
    store.put_company({field: value}, real=True)       # notifies the windows and the workbook


# ------------------------------------------------------------------ a project's names
def _names(p):
    n = p.setdefault("names", {})
    n.setdefault("parties", {})
    n.setdefault("custom", [])
    n.setdefault("history", {})
    return n


def _owner(p):
    return ((p.get("billing") or {}).get("client") or {})


def _build(p):
    return store.build_of(p["info"].get("kind"))


def resolve(p, company=None):
    """{slot: text} for every name the project shows. Blank where nothing has been entered: the placeholder stays."""
    co = company if company is not None else effective_company()
    b = _build(p)
    n = _names(p)
    out = {f"company.{f}": co.get(f) or "" for f in COMPANY_FIELDS}
    out["company.prepared_by"] = ", ".join(x for x in (co.get("contact") or "", co.get("title") or "") if x)
    ow = _owner(p)
    for f in PARTY_FIELDS:
        out[f"owner.{f}"] = _clean(ow.get(f))
    if b == "store" and not out["owner.name"]:
        out["owner.name"] = co.get("name") or ""          # the owner's own store: the owner is this company
    gc = n["parties"].get("gc") or {}
    for f in PARTY_FIELDS:
        out[f"gc.{f}"] = _clean(gc.get(f))
    if b == "framing":                                     # FrameOps keeps the GC it bids to on its own Project screen
        out["gc.name"] = _clean(((p.get("fr_state") or {}).get("est") or {}).get("client")) or out["gc.name"]
    elif not out["gc.name"] and b != "store":
        out["gc.name"] = co.get("name") or ""             # you are the general contractor unless a GC is named
    pids = ["architect"] + [i for i, _, _ in BIDDERS] + [x["id"] for x in build_parties(b)]
    pids += [x for x in n["parties"] if x not in pids and x != "gc"]
    for pid in pids:
        d = n["parties"].get(pid) or {}
        for f in PARTY_FIELDS:
            out[f"{pid}.{f}"] = _clean(d.get(f))
    for c in n["custom"]:
        for f in PARTY_FIELDS:
            out[f"{c['id']}.{f}"] = _clean(c.get(f))
    return out


def tokens(p):
    """Placeholder text -> slot. Any project type's placeholders are known (a type changed later keeps its old ones)."""
    t = {tok: f"{pid}.name" for tok, pid in FIXED_TOKENS.items()}
    for i, _, tok in BIDDERS:
        t[tok] = f"{i}.name"
    for tok, pid in _all_party_tokens().items():
        t.setdefault(tok, f"{pid}.name")
    return t


def history(p):
    """Earlier names of each slot: a cell that still shows an old name is the same name, renamed."""
    h = {k: list(v) for k, v in _names(p)["history"].items()}
    h.setdefault("company.name", [])
    h["company.name"] = list(dict.fromkeys(h["company.name"] + _load()["company_history"] + [store.get_company(real=True).get("name") or ""]))
    return {k: [x for x in v if x] for k, v in h.items()}


def parties(p):
    """The rows of the project's Contractor names page."""
    b = _build(p)
    n = _names(p)
    r = resolve(p)
    co = effective_company()
    rows = []

    def row(pid, role, label, placeholder, fields=PARTY_FIELDS, default=""):
        d = {"id": pid, "role": role, "role_label": ROLE_LABEL[role], "label": label, "placeholder": placeholder,
             "where": WHERE[role], "fields": list(fields), "default": default}
        for f in PARTY_FIELDS:
            d[f] = r.get(f"{pid}.{f}", "")
        rows.append(d)
        return d

    ow = row("owner", "owner", "Owner / client", "[Owner]", default=(co.get("name") or "") if b == "store" else "")
    ow["name"] = _clean(_owner(p).get("name"))
    g = row("gc", "gc", "General contractor", "[GC Company Name]",
            default=("" if b in ("store", "framing") else (co.get("name") or "")))
    g["name"] = _clean(((p.get("fr_state") or {}).get("est") or {}).get("client")) if b == "framing" else _clean((n["parties"].get("gc") or {}).get("name"))
    row("architect", "architect", "Architect / engineer", "[Architect Name]")
    for i, lab, tok in BIDDERS:
        row(i, "bidder", lab, tok, fields=("name",))
    for x in build_parties(b):
        row(x["id"], x["role"], x["label"], x["tokens"][0])
    shown = {x["id"] for x in rows}
    for pid, d in n["parties"].items():     # names kept from an earlier project type
        if pid not in shown and any(d.get(f) for f in PARTY_FIELDS):
            row(pid, "other", pid.replace("-", " ").capitalize(), "")
    for c in n["custom"]:
        x = row(c["id"], c.get("role") if c.get("role") in ROLE_LABEL else "other", c.get("label") or "Other party", "")
        x["custom"] = True
    return rows


def _remember(n, slot, old, new):
    if old and old != new:
        h = n["history"].setdefault(slot, [])
        if old not in h:
            h.insert(0, old)
            del h[10:]


def update(p, changes, write=True):
    """changes: {"gc.name": "...", "electrician.phone": "...", "company.name": "..."} and optionally
    {"add": {"label", "role"}} / {"remove": "<custom id>"}. Saves the project when it changes. Returns True if anything did.
    write=False: the change came from the linked workbook, which already says it."""
    n = _names(p)
    b = _build(p)
    changed = False
    for slot, val in (changes or {}).items():
        if slot in ("add", "remove"):
            continue
        if "." not in slot:
            continue
        pid, f = slot.rsplit(".", 1)
        val = _clean(val)
        if pid == "company":
            if f in COMPANY_FIELDS:
                put_company_field(f, val)
            elif f == "prepared_by" and val:       # "Jane Smith, Chief Estimator": the contact and the title
                who, _, title = val.partition(",")
                put_company_field("contact", who)
                if title.strip():
                    put_company_field("title", title)
            continue
        if f not in PARTY_FIELDS:
            continue
        if pid == "owner":
            cl = p.setdefault("billing", {}).setdefault("client", {"name": "", "contact": "", "street": "", "city": "", "state": "",
                                                                    "zip": "", "email": "", "phone": ""})
            if _clean(cl.get(f)) != val:
                _remember(n, slot, _clean(cl.get(f)), val)
                cl[f] = val
                changed = True
            continue
        if pid == "gc" and f == "name" and b == "framing":
            est = p.setdefault("fr_state", {}).setdefault("est", {})
            if _clean(est.get("client")) != val:
                _remember(n, slot, _clean(est.get("client")), val)
                est["client"] = val
                changed = True
            continue
        cust = next((c for c in n["custom"] if c["id"] == pid), None)
        d = cust if cust is not None else n["parties"].setdefault(pid, {})
        if _clean(d.get(f)) != val:
            _remember(n, slot, _clean(d.get(f)), val)
            d[f] = val
            changed = True
    add = (changes or {}).get("add")
    if isinstance(add, dict):
        cid = "custom-" + "%06x" % (int(time.time() * 1000) & 0xFFFFFF)
        n["custom"].append({"id": cid, "role": add.get("role") if add.get("role") in ROLE_LABEL else "other",
                            "label": _clean(add.get("label"), 60) or "Other party", **{f: _clean(add.get(f)) for f in PARTY_FIELDS}})
        changed = True
    rem = (changes or {}).get("remove")
    if rem:
        before = len(n["custom"])
        n["custom"] = [c for c in n["custom"] if c["id"] != rem]
        changed = changed or len(n["custom"]) != before
    if changed:
        store.save_project(p)
        bump(write=write)
    return changed


def project_view(p):
    """Everything a model window or the Names page needs for one project."""
    return {"version": version(), "parties": parties(p), "resolved": resolve(p), "tokens": tokens(p), "history": history(p),
            "demo": demo(), "where": WHERE}


# ------------------------------------------------------------------ the Names tab of a workbook Bidline writes (openpyxl)
def names_sheet(wb, p, title="Names"):
    """Adds the Names tab and returns {slot: absolute reference} for formulas: ='Names'!$C$7. One row per party."""
    from openpyxl.styles import Alignment, Font, PatternFill
    ws = wb.create_sheet(title)
    r = resolve(p)
    F = "Arial"
    ws["A1"] = "Contractor names"
    ws["A1"].font = Font(name=F, size=14, bold=True)
    ws["A2"] = ("Type a name in the yellow cells: every cell in this workbook that shows it reads it from here. "
                "Bidline's Contractor names page and its linked workbook keep the master copy.")
    ws["A2"].font = Font(name=F, size=9, italic=True, color="475467")
    heads = ["Role", "Trade / scope", "Company / name", "Contact", "Phone", "Email", "Title", "License", "Street", "City", "State", "ZIP", "Website"]
    for i, h in enumerate(heads, 1):
        c = ws.cell(row=4, column=i, value=h)
        c.font = Font(name=F, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1E3A5F")
    yellow = PatternFill("solid", fgColor="FFF2CC")
    col = {"name": 3, "contact": 4, "phone": 5, "email": 6, "title": 7, "license": 8, "street": 9, "city": 10, "state": 11, "zip": 12, "website": 13}
    refs = {}
    rows = [("company", "Your company", "", list(COMPANY_FIELDS))]
    for x in parties(p):
        rows.append((x["id"], x["role_label"], x["label"] if x["role"] not in ("owner", "gc", "architect") else "", x["fields"]))
    rr = 5
    from openpyxl.utils import get_column_letter
    for pid, role, trade, fields in rows:
        ws.cell(row=rr, column=1, value=role).font = Font(name=F)
        ws.cell(row=rr, column=2, value=trade).font = Font(name=F, color="475467")
        for f in fields:
            if f not in col:
                continue
            v = r.get(f"{pid}.{f}", "")
            c = ws.cell(row=rr, column=col[f], value=v or None)
            c.font = Font(name=F, color="0000FF")
            c.fill = yellow
            refs[f"{pid}.{f}"] = f"'{title}'!${get_column_letter(col[f])}${rr}"
        rr += 1
    refs["company.prepared_by"] = None   # built from contact and title where it is used
    for i, w in enumerate([22, 24, 32, 22, 16, 28, 18, 26, 26, 14, 7, 8, 22], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "C5"
    for row in ws.iter_rows(min_row=5, max_row=rr - 1):
        for c in row:
            c.alignment = Alignment(vertical="center")
    return refs


def stamp(wb, p, ws=None, cell="A3"):
    """A workbook Bidline exports: add the Names tab, and a line on its first tab that reads who prepared it for whom
    from there (only where that cell is free). Returns the Names tab's references."""
    from openpyxl.styles import Font
    refs = names_sheet(wb, p)
    ws = ws or wb.worksheets[0]
    if ws[cell].value in (None, ""):
        co, ow = refs.get("company.name"), refs.get("owner.name")
        if co and ow:
            ws[cell] = f'="Prepared by "&IF({co}="","your company",{co})&IF({ow}="",""," for "&{ow})'
            ws[cell].font = Font(name="Arial", italic=True, color="4F6275")
    return refs


def link_formula(refs, slot, fallback=""):
    """An Excel formula that shows the Names tab's entry, or the fallback text while it is blank."""
    if slot == "company.prepared_by":
        a, b = refs.get("company.contact"), refs.get("company.title")
        if not a:
            return None
        return f'=IF({a}="","{_xq(fallback)}",{a}&IF({b}="","",", "&{b}))'
    ref = refs.get(slot)
    if not ref:
        return None
    return f'=IF({ref}="","{_xq(fallback)}",{ref})'


def _xq(s):
    return str(s or "").replace('"', '""')


# ------------------------------------------------------------------ the linked workbook in your folder
def workbook_path():
    d = _load()["workbook"]
    if d.get("path"):
        return d["path"]
    if os.environ.get("BIDLINE_HOME"):
        base = store.USER_DIR
    elif getattr(sys, "frozen", False) or os.name == "nt":
        docs = os.path.join(os.path.expanduser("~"), "Documents")
        base = os.path.join(docs, "Bidline") if os.path.isdir(docs) else store.USER_DIR
    else:
        base = store.USER_DIR
    return os.path.join(base, WORKBOOK_FILE)


def set_workbook_path(path):
    path = os.path.abspath(os.path.expanduser(str(path or "").strip()))
    if not path.lower().endswith(".xlsx"):
        path = os.path.join(path, WORKBOOK_FILE)
    with _lock:
        d = _load()
        d["workbook"] = {"path": path}
        _save(d)
    _state["dirty"] = True
    _kick()
    return path


def workbook_status():
    d = _load()["workbook"]
    path = workbook_path()
    return {"path": path, "exists": os.path.exists(path), "folder": os.path.dirname(path), "last_written": d.get("written_at"),
            "last_read": d.get("read_at"), "pending": bool(_state.get("pending")), "error": _state.get("error") or "",
            "read_note": d.get("read_note") or ""}


READ_ME = [
    "Contractor names: the master list of every company name your Bidline projects show.",
    "",
    "How it works",
    "1. Type a name in a yellow cell: Your company, a demo company, or a project's party.",
    "2. Save this workbook (Ctrl+S). Bidline reads it within a few seconds; open model windows update on their own.",
    "3. Names you change in Bidline (the Contractor names page or a linked cell in a model window) are written back here.",
    "   If this workbook is open in Excel then, Bidline writes them as soon as you close it.",
    "",
    "Demo companies",
    "Put Yes in the Show as column of one row to show Bidline as that company everywhere (proposals, decks, model windows).",
    "Clear it to switch back to your own company.",
    "",
    "Project parties",
    "One row per party per project. Change Company / name, Contact, Phone and Email. Keep the Project ID and Key columns as",
    "they are: they tell Bidline which project and party a row belongs to. To add a party, copy a project's row, clear its Key,",
    "set Role to Subcontractor, Vendor / consultant or Other and type the trade.",
    "",
    "Example: Role Subcontractor, Trade Excavation, Company / name ABC Excavating LLC, Contact Pat Rivera, Phone (201) 555-0187.",
]
PARTY_HEADS = ["Project", "Project ID", "Role", "Trade / scope", "Placeholder", "Company / name", "Contact", "Phone", "Email", "Key"]
DEMO_HEADS = ["Show as", "Company name", "Contact", "Contact's title", "Phone", "Email", "License / registration", "Street", "City", "State", "ZIP", "Website"]


def build_workbook():
    """The linked workbook as it should read now: Read me, Your company, Demo companies, Project parties."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    F = "Arial"
    head_fill, yellow = PatternFill("solid", fgColor="1E3A5F"), PatternFill("solid", fgColor="FFF2CC")
    blue = Font(name=F, color="0000FF")
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    for i, t in enumerate(READ_ME, 1):
        c = ws.cell(row=i, column=1, value=t or None)
        c.font = Font(name=F, size=13 if i == 1 else 10, bold=(i == 1 or t in ("How it works", "Demo companies", "Project parties")))
    ws.column_dimensions["A"].width = 120

    co = store.get_company(real=True)
    wc = wb.create_sheet("Your company")
    wc["A1"], wc["B1"] = "Field", "Your company"
    for c in (wc["A1"], wc["B1"]):
        c.font, c.fill = Font(name=F, bold=True, color="FFFFFF"), head_fill
    for i, f in enumerate(COMPANY_FIELDS, 2):
        wc.cell(row=i, column=1, value=COMPANY_LABELS[f]).font = Font(name=F)
        c = wc.cell(row=i, column=2, value=co.get(f) or None)
        c.font, c.fill = blue, yellow
    wc.column_dimensions["A"].width, wc.column_dimensions["B"].width = 26, 48

    dm = demo()
    wd = wb.create_sheet("Demo companies")
    for j, h in enumerate(DEMO_HEADS, 1):
        c = wd.cell(row=1, column=j, value=h)
        c.font, c.fill = Font(name=F, bold=True, color="FFFFFF"), head_fill
    for i, comp in enumerate(dm["companies"], 2):
        wd.cell(row=i, column=1, value="Yes" if dm["active"] == i - 2 else None).font = blue
        for j, f in enumerate(COMPANY_FIELDS, 2):
            c = wd.cell(row=i, column=j, value=comp.get(f) or None)
            c.font = blue
    for i in range(2, max(len(dm["companies"]) + 2, 12)):
        for j in range(1, len(DEMO_HEADS) + 1):
            wd.cell(row=i, column=j).fill = yellow
    for j, w in enumerate([9, 32, 22, 18, 16, 28, 24, 26, 14, 7, 8, 22], 1):
        wd.column_dimensions[get_column_letter(j)].width = w
    wd.freeze_panes = "B2"

    wp = wb.create_sheet("Project parties")
    for j, h in enumerate(PARTY_HEADS, 1):
        c = wp.cell(row=1, column=j, value=h)
        c.font, c.fill = Font(name=F, bold=True, color="FFFFFF"), head_fill
    r = 2
    for pr in store.list_projects():
        try:
            p = store.load_project(pr["id"])
        except Exception:
            continue
        for x in parties(p):
            trade = "" if x["role"] in ("owner", "gc", "architect") else x["label"]
            vals = [p["info"].get("name") or "", p["id"], x["role_label"], trade, x["placeholder"], x["name"] or None,
                    x["contact"] or None, x["phone"] or None, x["email"] or None, x["id"]]
            for j, v in enumerate(vals, 1):
                c = wp.cell(row=r, column=j, value=v)
                if 6 <= j <= 9:
                    c.font, c.fill = blue, yellow
                else:
                    c.font = Font(name=F, color="475467" if j in (2, 5, 10) else "000000")
            r += 1
    for j, w in enumerate([30, 18, 20, 24, 24, 32, 22, 16, 28, 18], 1):
        wp.column_dimensions[get_column_letter(j)].width = w
    wp.freeze_panes = "F2"
    if r > 2:
        wp.auto_filter.ref = f"A1:J{r - 1}"
    for wsx in (wc, wd, wp):
        for row in wsx.iter_rows():
            for c in row:
                if c.font is None or c.font.name != F:
                    c.font = Font(name=F, bold=c.font.bold if c.font else False, color=c.font.color if c.font else None)
                c.alignment = Alignment(vertical="center")
    return wb


def write_workbook():
    """Write the linked workbook now. Returns True when written; False when Excel holds it open (tried again later)."""
    path = workbook_path()
    with _lock:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            wb = build_workbook()
            tmp = path + ".bidline.tmp"
            wb.save(tmp)
            os.replace(tmp, path)
        except PermissionError:
            _state["pending"] = True
            _state["error"] = "The workbook is open in Excel: Bidline will update it when it is closed."
            try:
                os.remove(path + ".bidline.tmp")
            except OSError:
                pass
            return False
        except OSError as e:
            _state["pending"] = True
            _state["error"] = f"The workbook could not be written: {e}"
            return False
        st = os.stat(path)
        _state["seen"] = (st.st_mtime_ns, st.st_size)
        _state["pending"] = False
        _state["error"] = ""
        d = _load()
        d["workbook"]["written_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        d["workbook"]["seen"] = list(_state["seen"])
        _save(d)
        return True


def _yes(v):
    return str(v or "").strip().lower() in ("yes", "y", "x", "true", "1", "on", "show")


def read_workbook(path=None):
    """Take the names a person saved in the linked workbook. Returns a short note of what changed."""
    from openpyxl import load_workbook
    path = path or workbook_path()
    wb = load_workbook(path, data_only=True, read_only=True)
    notes = []
    with _lock:
        if "Your company" in wb.sheetnames:
            by_label = {v: k for k, v in COMPANY_LABELS.items()}
            upd = {}
            for row in wb["Your company"].iter_rows(min_row=2, values_only=True):
                if not row or row[0] is None:
                    continue
                f = by_label.get(str(row[0]).strip())
                if f:
                    upd[f] = _clean(row[1] if len(row) > 1 else "")
            cur = store.get_company(real=True)
            diff = {f: v for f, v in upd.items() if (cur.get(f) or "") != v}
            if diff:
                if "name" in diff and cur.get("name") and diff["name"] != cur.get("name"):
                    d = _load()
                    d["company_history"] = ([cur["name"]] + [x for x in d["company_history"] if x != cur["name"]])[:10]
                    _save(d)
                store.put_company(diff, real=True, notify=False)
                notes.append("your company")
        if "Demo companies" in wb.sheetnames:
            comps, act = [], None
            for row in wb["Demo companies"].iter_rows(min_row=2, values_only=True):
                row = list(row or []) + [None] * len(DEMO_HEADS)
                if not _clean(row[1]):
                    continue
                if _yes(row[0]) and act is None:
                    act = len(comps)
                comps.append({f: _clean(row[j]) for j, f in enumerate(COMPANY_FIELDS, 1)})
            cur = demo()
            if comps != cur["companies"] or act != cur["active"]:
                d = _load()
                d["demo"] = {"active": act, "companies": comps[:40]}
                _save(d)
                notes.append("demo companies" + (f" (showing {comps[act]['name']})" if act is not None else ""))
        if "Project parties" in wb.sheetnames:
            rows = list(wb["Project parties"].iter_rows(min_row=1, values_only=True))
            head = [str(x or "").strip() for x in rows[0]] if rows else []
            ix = {h: head.index(h) for h in PARTY_HEADS if h in head}
            by_proj = {}
            for row in rows[1:]:
                row = list(row or [])
                g = lambda h: row[ix[h]] if h in ix and ix[h] < len(row) else None
                pid_ = _clean(g("Project ID"))
                if not pid_:
                    continue
                by_proj.setdefault(pid_, []).append({h: g(h) for h in PARTY_HEADS})
            n_proj = 0
            role_of = {v: k for k, v in ROLE_LABEL.items()}
            for pid_, items in by_proj.items():
                try:
                    p = store.load_project(pid_)
                except (FileNotFoundError, ValueError):
                    continue
                known = {x["id"]: x for x in parties(p)}
                changes, seen_custom, touched = {}, set(), False
                for it in items:
                    key = _clean(it.get("Key"))
                    if key and key in known:
                        if known[key].get("custom"):
                            seen_custom.add(key)
                        for f, h in (("name", "Company / name"), ("contact", "Contact"), ("phone", "Phone"), ("email", "Email")):
                            if f not in known[key]["fields"]:
                                continue
                            v = _clean(it.get(h))
                            if v != (known[key].get(f) or ""):
                                changes[f"{key}.{f}"] = v
                    elif not key and (_clean(it.get("Company / name")) or _clean(it.get("Trade / scope"))):
                        role = role_of.get(_clean(it.get("Role")), "other")
                        role = role if role in ("sub", "vendor", "other") else "other"
                        # a new row: written back with its Key so the next save finds it
                        touched |= update(p, {"add": {"label": _clean(it.get("Trade / scope"), 60), "role": role, "name": it.get("Company / name"),
                                                      "contact": it.get("Contact"), "phone": it.get("Phone"), "email": it.get("Email")}}, write=True)
                for g_ in [x["id"] for x in known.values() if x.get("custom") and x["id"] not in seen_custom]:
                    touched |= update(p, {"remove": g_}, write=False)
                if changes:
                    touched |= update(p, changes, write=False)
                n_proj += 1 if touched else 0
            if n_proj:
                notes.append(f"{n_proj} project{'s' if n_proj != 1 else ''}")
        st = os.stat(path)
        _state["seen"] = (st.st_mtime_ns, st.st_size)
        d = _load()
        d["workbook"]["read_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        d["workbook"]["seen"] = list(_state["seen"])
        d["workbook"]["read_note"] = ("Read " + ", ".join(notes)) if notes else "No changes"
        _save(d)
    if notes:
        bump(write=False)
    return notes


# ------------------------------------------------------------------ the watcher
_wake = threading.Event()


def _kick():
    _wake.set()


def _tick():
    path = workbook_path()
    if not _state.get("seen"):
        s = _load()["workbook"].get("seen")
        _state["seen"] = tuple(s) if s else None
    if os.path.exists(path):
        try:
            st = os.stat(path)
        except OSError:
            st = None
        if st and _state.get("seen") != (st.st_mtime_ns, st.st_size):
            try:
                read_workbook(path)
                _state["error"] = ""
            except Exception as e:                 # Excel mid-save, or a file that is not the names workbook: try again
                _state["error"] = f"Bidline could not read the workbook yet ({type(e).__name__}); it tries again in a moment."
                return
        if _state.get("dirty") or _state.get("pending"):
            _state["dirty"] = False
            write_workbook()
    else:
        _state["dirty"] = False
        write_workbook()


def start_watcher(interval=2.0):
    if _state.get("thread"):
        return
    def run():
        while True:
            _wake.wait(interval)
            _wake.clear()
            try:
                _tick()
            except Exception as e:  # never let the watcher die
                _state["error"] = f"{type(e).__name__}: {e}"
            time.sleep(0.3)
    t = threading.Thread(target=run, daemon=True, name="bidline-names")
    _state["thread"] = t
    t.start()


def open_workbook():
    """Open the linked workbook in Excel (the computer's program for .xlsx)."""
    path = workbook_path()
    if not os.path.exists(path):
        write_workbook()
    if os.environ.get("BIDLINE_NO_LAUNCH"):
        return {"ok": False, "path": path, "error": "Opening files is switched off on this computer."}
    try:
        if os.name == "nt":
            os.startfile(path)  # noqa: S606 (a file this program wrote)
        elif sys.platform == "darwin":
            import subprocess
            subprocess.Popen(["open", path])
        else:
            import subprocess
            subprocess.Popen(["xdg-open", path])
        return {"ok": True, "path": path}
    except Exception as e:
        return {"ok": False, "path": path, "error": str(e)}
