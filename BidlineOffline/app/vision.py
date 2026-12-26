"""Local vision model through Ollama (runs on your GPU, no internet needed after the model is pulled)."""
import base64, json, re
import requests

def status(url):
    try:
        r = requests.get(url.rstrip("/") + "/api/tags", timeout=3)
        r.raise_for_status()
        return {"ok": True, "models": [m["name"] for m in r.json().get("models", [])]}
    except Exception as e:
        return {"ok": False, "models": [], "error": str(e)}

def _parse_json(text):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    for opener, closer in (("{", "}"), ("[", "]")):
        a, b = text.find(opener), text.rfind(closer)
        if a != -1 and b > a:
            try:
                return json.loads(text[a:b + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("Model reply was not JSON")

def chat_json(url, model, prompt, images=None, timeout=900, num_ctx=16384):
    msg = {"role": "user", "content": prompt}
    if images:
        msg["images"] = [base64.b64encode(b).decode() for b in images]
    body = {"model": model, "messages": [msg], "stream": False, "format": "json",
            "options": {"temperature": 0.1, "num_ctx": num_ctx}, "keep_alive": "10m"}
    r = requests.post(url.rstrip("/") + "/api/chat", json=body, timeout=timeout)
    r.raise_for_status()
    return _parse_json(r.json()["message"]["content"])

def takeoff_prompt(assemblies, sheet_label, measured, clusters, n_tiles):
    asm = "\n".join(f"{a['code']}: {a['desc']} [{a['unit']}]" for a in assemblies)
    cl = "\n".join(f"{c['id']}: {c['count']} identical {c['shape']} symbols, {c['dims_ft'].replace('x', ' ft x ')} ft"
                   for c in clusters[:8]) or "(none)"
    tiles = (f"Image 1 is the whole sheet. Images 2-{1 + n_tiles} are zoomed quarters of it (top-left, top-right, "
             f"bottom-left, bottom-right) for reading small text. " if n_tiles else "Image 1 is the whole sheet. ")
    k = 2 + n_tiles
    crops = "".join(f"Image {k + i} is a close-up of one instance of symbol {c['id']}. " for i, c in enumerate(clusters[:8]))
    return f"""You are a senior construction estimator doing a quantity takeoff for a retail interior fit-out.
{tiles}{crops}
Sheet: {sheet_label}

Quantities already MEASURED EXACTLY from the PDF geometry (trust these, do not re-measure):
{measured or '(none: this sheet has no usable vector geometry or no scale)'}

Repeated symbols found on the sheet (counted exactly):
{cl}

Use ONLY these assembly codes:
{asm}
OTHER: anything that fits none of the codes

Tasks:
1. Identify the sheet number, title and discipline.
2. For each repeated symbol id, say which assembly code it represents (use the legend, schedules and the close-ups), or null if it is not a priced item (furniture, column, annotation).
3. List every other priced scope item visible on this sheet that is NOT already covered by the measured quantities or the symbol counts, with a quantity read from dimensions, area tags, schedules or by counting. Do not list the same scope twice.

Reply with JSON only:
{{"sheet":"A-101","title":"Floor plan","discipline":"Architectural",
 "symbols":[{{"id":"S1","code":"LT-DOWN"}}],
 "items":[{{"code":"FLR-LVT","desc":"LVT at sales floor","qty":3200,"unit":"SF","basis":"area tag 3,200 SF, finish plan","confidence":"high|medium|low"}}],
 "notes":["scope by others, conflicts, missing information"]}}"""

def ve_prompt(info, takeoff_lines, bom_lines, rule_titles):
    return f"""You are a value-engineering consultant for retail store construction. Project: {info.get('name')} in {info.get('location') or info.get('state')}, {info.get('gsf') or '?'} SF, labor basis {info.get('labor')}, construction start {info.get('start_date')}, {info.get('duration_weeks')} weeks.

Takeoff (assembly, quantity, direct cost):
{takeoff_lines}

Longest-lead materials (material, p90 lead weeks, order-by status):
{bom_lines}

Suggestions already made by the rules engine (do not repeat these):
{rule_titles}

Give up to 8 further value-engineering or schedule ideas specific to this scope that reduce cost or lead time without breaking code or the tenant's brand standards. Reply with JSON only:
{{"ideas":[{{"title":"short action","applies_to":"assembly code(s)","rationale":"one or two sentences","est_savings_pct":5,"lead_time_effect":"e.g. -4 weeks or none","risk":"low|medium|high"}}]}}"""
