# Run this instead of Ollama to demo or test the program without a GPU: python tests/mock_ollama.py
# Stand-in for Ollama so the GC flow can be exercised without a GPU. Returns canned but schema-correct answers.
import json
from flask import Flask, request, jsonify
app = Flask(__name__)
@app.get("/api/tags")
def tags(): return jsonify({"models":[{"name":"qwen2.5vl:7b"}]})
@app.post("/api/chat")
def chat():
    b = request.get_json(); msgs = b["messages"]; prompt = msgs[-1]["content"]; allp = " ".join(m["content"] for m in msgs)
    if b.get("format") != "json":
        txt = ("Bid-day risk check, Paramus retail suite 140:\n1. Electrical package has no bids yet: you're carrying the in-house number. Get two numbers today.\n"
               "2. Panelboard 225A is past its order-by date (p90 ~31 weeks). Ask the owner to release it at award, or confirm a stock panel.\n"
               "3. Drywall low bid leaves out GWB ceilings: it's plugged at in-house cost. Confirm before you carry it.\n"
               "4. EL-PANEL and HV-RTU quantities are low-confidence vision reads: RFI #3 covers the panel.\n"
               "5. Fire alarm is noted as by the landlord's vendor: exclude it in writing.")
        return jsonify({"message":{"content":txt}})
    if "retaining-wall subcontractor" in prompt:
        out={"sheet":"C-301","title":"Retaining wall plan","walls":[
                {"id":"RW-1","system":"cast-in-place cantilever","location":"bus loop","length_ft":420,"avg_exposed_height_ft":12,"max_exposed_height_ft":16,"condition":"cut","lagging":None,"railroad":False,"basis":"stations and TW/BW labels","confidence":"high"},
                {"id":"RW-2","system":"segmental block with geogrid","location":"east parking","length_ft":650,"avg_exposed_height_ft":8.5,"max_exposed_height_ft":11,"condition":"fill","lagging":None,"railroad":False,"basis":"L = 640' callout, read as 650","confidence":"medium"},
                {"id":"RW-3","system":"soldier pile and lagging","length_ft":260,"avg_exposed_height_ft":14,"max_exposed_height_ft":17,"condition":"cut","lagging":"precast","railroad":True,"basis":"stations","confidence":"high"},
                {"id":"RW-4","system":"large block gravity","length_ft":300,"avg_exposed_height_ft":7,"max_exposed_height_ft":8,"condition":"fill","lagging":None,"railroad":False,"basis":"callout","confidence":"medium"}],
             "notes":["Guardrail at top of RW-1 by others","Chain link fence on top of RW-2"]}
        return jsonify({"message":{"content":json.dumps(out)}})
    if "Rewrite these open items as clear, professional RFIs" in prompt and ("Retaining wall" in prompt or "RW-" in prompt or "geotechnical" in prompt):
        import re as _re
        items = _re.findall(r"^- \[(.*?)\] (.+)$", prompt, _re.M)
        out={"rfis":[{"subject":q.split(":")[0][:60] if ":" in q[:70] else q[:60],"question":q,"sheet":sh} for sh, q in items]}
        return jsonify({"message":{"content":json.dumps(out)}})
    if "Rewrite these open items as clear, professional RFIs" in prompt:
        out={"rfis":[{"subject":"Fire alarm scope responsibility","question":"Sheet A-101 note 12 states fire alarm work is by the landlord's vendor. Please confirm the tenant contractor carries no fire alarm devices, programming or connection to the base building panel.","sheet":"A-101"},
                     {"subject":"Rolling security grille at storefront","question":"Keynote 7 on A-101 shows a rolling security grille at the storefront without a specification. Please provide the make, size, finish and operation (manual or motorized) and confirm it is in the GC's scope.","sheet":"A-101"},
                     {"subject":"New panelboard requirement","question":"Please confirm whether a new 225A panelboard is required or the existing tenant panel is to be reused. Current lead time for a new panel is about 30 weeks, which affects the schedule.","sheet":"E-series"}]}
    elif "pricing a change" in prompt:
        out={"title":"Add two fitting rooms in stockroom","reason":"owner request","lines":[{"code":"PART-362-2S","qty":288,"note":"24 LF x 12 ft"},{"code":"DOOR-WD","qty":2,"note":"fitting room doors"},{"code":"LT-DOWN","qty":2,"note":""},{"code":"FLR-LVT","qty":120,"note":"in lieu of sealed concrete"},{"code":"FLR-SEAL","qty":-120,"note":"deduct"},{"code":"PNT-WALL","qty":576,"note":"both sides"}],"lump_sum":450,"lump_note":"mirrors and hooks allowance","schedule_days":3}
    elif "leveling subcontractor bids" in prompt:
        out={"bidder":"Garden State Interiors LLC","package":"drywall","amount":22900,"includes":["PART-362-2S","PART-600-2S","MISC-BLOCK"],"excludes":["CLG-GWB"],"exclusions_text":["Excludes GWB ceilings and soffits","Excludes overtime / night work","Price valid 30 days"],"alternates":""}
    elif "value-engineering consultant" in prompt:
        out={"ideas":[{"title":"Combine RR-1 and RR-2 into one single-user restroom if the occupant load allows","applies_to":"PL-WC, PL-LAV","rationale":"Fixture count for a 4,200 SF mercantile space may allow one restroom.","est_savings_pct":4,"lead_time_effect":"none","risk":"medium"}]}
    else:
        out={"sheet":"A-101","title":"Floor plan","discipline":"Architectural","symbols":[{"id":"S1","code":"LT-DOWN"},{"id":"S2","code":"LT-TROFFER"},{"id":"S3","code":"EL-RECEP"}],
             "items":[{"code":"FLR-LVT","desc":"LVT sales","qty":3050,"unit":"SF","basis":"area tag SALES AREA 3,050 SF","confidence":"high"},
                      {"code":"FLR-PT","desc":"Porcelain restrooms","qty":180,"unit":"SF","basis":"RR-1 + RR-2 tags","confidence":"high"},
                      {"code":"CLG-ACT","desc":"ACT","qty":3830,"unit":"SF","basis":"sales + stock + office tags","confidence":"medium"},
                      {"code":"CLG-GWB","desc":"GWB ceilings at restrooms","qty":180,"unit":"SF","basis":"RR tags","confidence":"medium"},
                      {"code":"FLR-SEAL","desc":"Sealed concrete stockroom","qty":600,"unit":"SF","basis":"STOCKROOM 600 SF","confidence":"medium"},
                      {"code":"PNT-WALL","desc":"Paint","qty":3900,"unit":"SF","basis":"partitions both sides","confidence":"medium"},
                      {"code":"EL-PANEL","desc":"Panel","qty":1,"unit":"EA","basis":"general note","confidence":"low"},
                      {"code":"OTHER","desc":"Rolling security grille at storefront","qty":1,"unit":"EA","basis":"keynote 7","confidence":"low"}],
             "notes":["Fire alarm by landlord's vendor per note 12"]}
    return jsonify({"message":{"content":json.dumps(out)}})
app.run(port=11434)
