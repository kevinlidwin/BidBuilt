"""Public plan sources: a directory of public drawing sets, datasets and reference plans for takeoff practice.

Data: app/data/plan_sources.json is the catalog the user supplied (Takeoff_Plan_Sources.json, schema 1.0, checked
2026-12-22), kept exactly as given: 70 entries in seven groups (municipal, schools, state DOT, SAM.gov notices,
residential, retail, datasets), each with where to find the sheets, a practice exercise, links, a rights note and a
training clearance.

What Bidline does with it: a library page (#plans) to search and filter the entries and open their links. Bidline
does not download, store or ship any plan, and it does not train on them.

Rule kept from the catalog: reading a public plan to practice a takeoff is a different use from shipping the plan
inside Bidline or training a model on it. Public posting does not grant either. No entry is cleared for commercial
AI training, and Bidline records no license for any of them, so every entry reports ship = no and train = no until a
license for that exact use is recorded. Entries with written-permission, permit-only or controlled-access terms are
marked "ask first" even for reading.
"""
import functools
import json
import os
import re

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "plan_sources.json")

# training_clearance code -> (plain words, may Bidline's user open and read it for takeoff practice without asking?)
CLEARANCE = {
    "unverified": ("Not checked. Read it for practice under the site's own terms; confirm a license before shipping or training on it.", True),
    "noncommercial_terms": ("Noncommercial license (CC BY-NC). Fine to study; not for a commercial product or model without separate permission.", True),
    "noncommercial_annotations_separate_drawing_rights": ("Annotations are noncommercial (CC BY-NC) and the drawings' own rights are separate and unconfirmed.", True),
    "attribution_license_review_scope": ("Attribution license (CC BY) for the authors' part only; the underlying images are outside it. Check scope and credit before any reuse.", True),
    "permit_use_only_pending_permission": ("The plans say they are for permitting only. Ask the owner before using them for anything else.", False),
    "written_authorization_required": ("The design firm requires written permission for copying or reuse. Ask first.", False),
    "controlled_access": ("Controlled procurement: no open plan set. Apply for access; do not ingest without authorization.", False),
}
URL = re.compile(r"^https?://[^\s<>\"'`]+$")


def available():
    return os.path.exists(DATA)


@functools.lru_cache(maxsize=1)
def _data():
    with open(DATA, encoding="utf-8") as f:
        d = json.load(f)
    recs = []
    for r in d.get("records", []):
        r = dict(r)
        r["links"] = [l for l in (r.get("links") or []) if isinstance(l, dict) and URL.match(str(l.get("url", "")))]
        recs.append(r)
    d["records"] = recs
    return d


def _by_id():
    return {r["id"]: r for r in _data()["records"]}


def clearance(code):
    words, read_ok = CLEARANCE.get(code, (f"Unrecognised clearance '{code}': treat as not cleared.", False))
    return {"code": code, "words": words, "read_for_practice": "yes" if read_ok else "ask first",
            "ship_in_bidline": "no", "train_a_model": "no",
            "why": "No license for shipping or training is recorded in Bidline; public posting does not grant either."}


def _summary(r):
    return {"id": r["id"], "title": r.get("title", ""), "group": r.get("group", ""), "region": r.get("region", ""),
            "publisher": r.get("publisher", ""), "evidence": r.get("evidence", ""), "disciplines": r.get("disciplines") or [],
            "training_clearance": r.get("training_clearance", ""), "read_for_practice": clearance(r.get("training_clearance", ""))["read_for_practice"],
            "starter": bool(r.get("starter")), "review_order": r.get("review_order"), "links": len(r.get("links") or [])}


def meta():
    d = _data()
    recs = d["records"]
    odd = [r["id"] for r in recs if r.get("training_clearance") not in CLEARANCE]
    return {"title": d.get("title", ""), "checked_date": d.get("checked_date", ""), "schema_version": d.get("schema_version", ""),
            "scope": d.get("scope", ""), "entries": len(recs), "starters": sum(1 for r in recs if r.get("starter")),
            "unverified": sum(1 for r in recs if r.get("training_clearance") == "unverified"),
            "ask_first": sum(1 for r in recs if clearance(r.get("training_clearance", ""))["read_for_practice"] != "yes"),
            "cleared_for_training": 0, "unrecognised_clearance": odd,
            "reading_order": d.get("reading_order") or [], "evidence_key": d.get("evidence_key") or {},
            "use_policy": d.get("use_policy") or {}, "collection_plan": d.get("collection_plan") or {},
            "suggested_label_fields": d.get("suggested_label_fields") or [], "worked_example": d.get("worked_example") or {}}


def facets():
    out = {}
    for key in ("group", "region", "evidence", "training_clearance"):
        c = {}
        for r in _data()["records"]:
            c[r.get(key) or ""] = c.get(r.get(key) or "", 0) + 1
        out[key] = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))
    c = {}
    for r in _data()["records"]:
        for x in r.get("disciplines") or []:
            c[x] = c.get(x, 0) + 1
    out["discipline"] = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))
    return out


def search(q="", group="", discipline="", clearance_code="", evidence="", region="", starter=None, limit=200):
    words = [w for w in re.split(r"\W+", (q or "").lower()) if w]
    out = []
    for r in _data()["records"]:
        if group and r.get("group") != group: continue
        if discipline and discipline not in (r.get("disciplines") or []): continue
        if clearance_code and r.get("training_clearance") != clearance_code: continue
        if evidence and r.get("evidence") != evidence: continue
        if region and r.get("region") != region: continue
        if starter is not None and bool(r.get("starter")) != bool(starter): continue
        if words:
            hay = " ".join([r.get("id", ""), r.get("title", ""), r.get("publisher", ""), " ".join(r.get("design_firms") or []),
                            " ".join(r.get("disciplines") or []), r.get("locate", ""), r.get("exercise", ""), r.get("region", ""),
                            str(r.get("contract_or_project_id") or ""), r.get("group", "")]).lower()
            if not all(w in hay for w in words): continue
        out.append(_summary(r))
    order = {k: i for i, k in enumerate(_data().get("reading_order") or [])}
    out.sort(key=lambda s: (s["id"] not in order, order.get(s["id"], 0), s["id"]))
    return out[:max(1, int(limit))]


def get(sid):
    r = _by_id().get((sid or "").strip().upper())
    if not r:
        return None
    d = dict(r)
    d["clearance"] = clearance(r.get("training_clearance", ""))
    d["evidence_meaning"] = (_data().get("evidence_key") or {}).get(r.get("evidence", ""), "")
    d["in_reading_order"] = (_data().get("reading_order") or []).index(r["id"]) + 1 if r["id"] in (_data().get("reading_order") or []) else None
    return d
