/* Single-trade bids for subcontractors (app/tradebid.py). Uses the helpers of index.html.
   #p/<project>/tradebid                 a window for every trade, laid out by type of construction, then the subcontractors' bids and packages
                                         (a subcontractor's own project opens its bid)
   #p/<project>/tradebid/<bid>           one bid: quantities, prices, documents, terms
   #p/<project>/tradebid/package/<trade> choose what goes in a package for a subcontractor to fill out alone
   /?sub=<bid>#p/<project>/tradebid/<bid> the same bid with every other page of the project left out, to hand to a subcontractor */
"use strict";
const SUB_ONLY=new URLSearchParams(location.search).get("sub")||"";
const isSub=()=>!!P?.info?.bid_trade;
let SUBS=null;
const projLabel=()=>isSub()&&SUBS?`${subLabel(P.info.bid_trade)}, ${subType(P.info.sub_type)?.label.toLowerCase()||"one trade"}`:kindLabel(P?.info?.kind);
async function loadSubs(){SUBS=SUBS||await api("/api/subcontractors");return SUBS}
const subLabel=tid=>SUBS?.trades.find(t=>t.id===tid)?.label||tid;
const subType=id=>SUBS.types.find(t=>t.id===id);
const subTypeOptions=sel=>SUBS.types.map(t=>`<option value="${t.id}" ${t.id===sel?"selected":""}>${esc(t.label)}</option>`).join("");
/* the subcontractors usual on this type of construction first, every other trade below them */
function subOptions(type,sel){
  const ty=subType(type), usual=ty?ty.trades:[], opt=id=>`<option value="${id}" ${id===sel?"selected":""}>${esc(subLabel(id))}</option>`;
  return `<optgroup label="Usual on: ${esc(ty?.label||"this project")}">${usual.map(opt).join("")}</optgroup><optgroup label="All other trades">${SUBS.trades.filter(t=>!usual.includes(t.id)).map(t=>opt(t.id)).join("")}</optgroup>`;
}

/* ---------- the new-project form: who is bidding ---------- */
async function wireNewSub(form){
  try{await loadSubs()}catch(e){return}
  const who=form.querySelector("#f-who"), box=form.querySelector("#subBox"), ty=form.querySelector("#f-sub_type"), tr=form.querySelector("#f-bid_trade");
  let t0="house"; try{t0=localStorage.getItem("bl.subType")||t0}catch(e){}
  ty.innerHTML=subTypeOptions(subType(t0)?t0:"house");
  const fill=()=>{const keep=tr.value;tr.innerHTML=subOptions(ty.value,subType(ty.value)?.trades.includes(keep)?keep:"")};
  const show=()=>{const sub=who.value==="sub",on=sub||who.value==="every";box.hidden=!on;tr.closest(".field").hidden=!sub;form.querySelectorAll("[data-whole]").forEach(x=>x.hidden=on);form.querySelector(".create").textContent=sub?"Create and open my trade bid":on?"Create and open the trade windows":"Create the project"};
  ty.onchange=fill; who.onchange=show; fill(); show();
}
async function createSubProject(f){
  const ty=subType(f.sub_type); f.kind=ty.kind; f.labor=f.sub_labor; delete f.who; delete f.sub_labor;
  try{localStorage.setItem("bl.subType",f.sub_type)}catch(e){}
  const p=await post("/api/projects",f);
  await post(`/api/projects/${p.id}/tradebids`,{trade:f.bid_trade});
  P=null; location.hash=`p/${p.id}/tradebid`;
}

/* a whole project estimated trade by trade: its type of construction decides which trades come first */
async function createTradesProject(f){
  f.kind=subType(f.sub_type).kind; f.labor=f.sub_labor; delete f.who; delete f.sub_labor; delete f.bid_trade;
  try{localStorage.setItem("bl.subType",f.sub_type)}catch(e){}
  const p=await post("/api/projects",f); P=null; location.hash=`p/${p.id}/tradebid`;
}

/* ---------- navigation ---------- */
function subTabs(){
  if(SUB_ONLY) return [["tradebid","Trade bid"]];
  return [["overview","Plans & uploads"],["docs","Documents"],["sheets","Drawing sheets"],["legend","Legend & abbreviations"],["workbench","Takeoff Workbench"],["bill","Proposals & billing"]];
}

/* ---------- plans & uploads of a subcontractor's own project ---------- */
async function vOverviewSub(v){
  await loadSubs(); const i=P.info, has=P.sheets?.length;
  v.innerHTML=`<div class="grid2"><div class="stack"><div class="panel"><h3>Drawings and specifications</h3>
     <label class="drop" id="drop" for="fin"><strong>Drop the bid documents here</strong><span class="muted small">PDF, PNG, JPG, TIFF. Add the whole set: BidLine picks out the pages for your trade.</span><span class="btn">Choose files</span></label>
     <input type="file" id="fin" multiple accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff" hidden>${upSetPicker()}
     <table class="t" style="margin-top:10px"><tbody>${P.files.map(f=>`<tr><td>${esc(f.name)}</td><td class="n small">${fsize(f.size)}</td><td style="width:40px"><button class="btn ghost" data-rmf="${f.stored}" aria-label="Remove ${esc(f.name)}">×</button></td></tr>`).join("")||`<tr><td class="muted">No documents yet.</td></tr>`}</tbody></table>
     <div class="row" style="margin-top:12px"><button class="btn primary" id="go" ${P.files.length?"":"disabled"}>${has?"Read them again":"Read the documents"}</button>${has?`<a class="btn" href="#p/${P.id}/tradebid">Open my trade bid</a>`:""}</div><div id="job"></div></div></div>
   <form class="panel stack" id="info"><h3>Project</h3>${fld("name","Project name","text",i.name)}${fld("location","City, state","text",i.location)}
     <div class="form">${fld("state","State","text",i.state)}${fld("wall_height","Partition height (ft)","number",i.wall_height)}</div>
     <div class="field"><label for="f-sub_type">Type of construction</label><select id="f-sub_type" name="sub_type">${subTypeOptions(i.sub_type)}</select></div>
     <div class="field"><label for="f-bid_trade">Your trade</label><select id="f-bid_trade" name="bid_trade">${subOptions(i.sub_type,i.bid_trade)}</select></div>
     <div class="form">${fld("start_date","Construction start","date",i.start_date)}${fld("duration_weeks","Duration (weeks)","number",i.duration_weeks)}</div>
     <button class="btn">Save</button></form></div>`;
  $("#fin").onchange=e=>upload(e.target.files);
  const d=$("#drop"); d.ondragover=e=>{e.preventDefault();d.classList.add("over")}; d.ondragleave=()=>d.classList.remove("over"); d.ondrop=e=>{e.preventDefault();d.classList.remove("over");upload(e.dataTransfer.files)};
  v.querySelectorAll("[data-rmf]").forEach(b=>b.onclick=async()=>{P.files=await api(`/api/projects/${P.id}/files/${b.dataset.rmf}`,{method:"DELETE"});route()});
  $("#go").onclick=()=>readNow();
  $("#f-sub_type").onchange=e=>{$("#f-bid_trade").innerHTML=subOptions(e.target.value,$("#f-bid_trade").value)};
  $("#info").onsubmit=async e=>{e.preventDefault();const f=Object.fromEntries(new FormData(e.target));
    ["duration_weeks","wall_height"].forEach(k=>f[k]=parseFloat(f[k])||0); f.state=f.state.toUpperCase().slice(0,2);
    P=await put(`/api/projects/${P.id}/info`,f); toast("Saved."); route()};
  const j=await api(`/api/projects/${P.id}/job`); if(j.status==="running") watch(); else if(j.log?.length) showJob(j); else lastRun();
}

/* ---------- the page ---------- */
const tbUrl=(x="")=>`/api/projects/${P.id}/tradebids${x}`;
const tpUrl=(x="")=>`/api/projects/${P.id}/tradepackages${x}`;
async function tbReload(){P=await api("/api/projects/"+P.id);header();renderNav(parse())}
async function vTradeBid(v,r){
  await loadSubs();
  const [a,b]=(r||parse()).sub;
  if(a==="package"&&!SUB_ONLY&&!isSub()) return tbBuilder(v,b);
  if(a) return tbBid(v,a);
  if(SUB_ONLY) return tbBid(v,SUB_ONLY);
  const [D,W]=await Promise.all([api(tbUrl()),api(`/api/projects/${P.id}/tradewindows`)]);
  if(D.own){
    let mine=D.bids.find(x=>x.trade===D.own);
    if(!mine) mine=(await post(tbUrl(),{trade:D.own})).bid;
    return tbBid(v,mine.id);
  }
  tbHome(v,D,W);
}
/* what public estimates carried for a trade, per square foot of building (publiccost.py) */
const pcSpan=c=>c.low===c.high?$2(c.low):`${$2(c.low)} to ${$2(c.high)}`;
const pcCard=c=>c?`<span class="small muted" style="display:block;font-weight:400">Public: ${pcSpan(c)} a SF${c.with.length?`, <span title="${esc(pcList(c.with.map(w=>w.name)))}">with ${c.with.length} other trade${c.with.length===1?"":"s"}</span>`:""}${c.flag?` <b class="${c.flag==="low"?"c-low":"c-medium"}">Yours is ${c.flag==="low"?"far below":"far above"}: ${$2(c.ours)}</b>`:""}</span>`:"";
const pcLow=s=>/^[A-Z][a-z]/.test(s)?s[0].toLowerCase()+s.slice(1):s;      // a trade's name inside a sentence; HVAC stays as it is
const pcList=a=>a.length<2?a.join(""):a.slice(0,-1).join(", ")+" and "+a[a.length-1];
function pcPanel(c,name,label,win){
  const all=[name,...c.with.map(w=>w.name)], off=win?c.with.filter(w=>!w.started).map(w=>w.name):[], one=c.jobs[0].survey;
  return `<p class="small" style="margin:8px 0">${one?`Builders across the country reported`:c.jobs.length===1?`One public estimate for this type of construction (${esc(label.toLowerCase())}) carried`:`${c.jobs.length} public estimates for this type of construction (${esc(label.toLowerCase())}) carried`} <b>${pcSpan(c)}</b> a square foot of building for ${esc(pcList(all.map(pcLow)))}${c.with.length?" together":""}.${c.sf?` On ${nf(Math.round(c.sf))} SF that is ${c.low_cost===c.high_cost?$0(c.low_cost):`${$0(c.low_cost)} to ${$0(c.high_cost)}`}.`:""}
     ${c.ours!=null?`${c.with.length&&win?"Your windows for these trades come":"This bid comes"} to <b class="${c.flag?(c.flag==="low"?"c-low":"c-medium"):""}">${$2(c.ours)}</b> a square foot${off.length?`; nothing is priced yet for ${esc(pcList(off.map(pcLow)))}`:c.with.length&&!win?`, for ${esc(pcLow(name))} alone`:""}.`:""}</p>
    ${c.sf?"":`<div class="row" style="align-items:flex-end;margin-bottom:8px"><div class="field"><label for="pcArea">Building area (SF)</label><input id="pcArea" type="number" min="0" step="any" style="width:150px"></div><span class="small muted">Type the gross area to see this bid per square foot.</span></div>`}
    <div class="tw"><table class="t"><thead><tr><th>Job</th><th>Place</th><th class="n">Size</th><th>Estimated</th><th>Stage</th><th class="n">$ per SF</th></tr></thead><tbody>${c.jobs.map(j=>`<tr><td><a href="${esc(j.url)}" target="_blank" rel="noopener" title="${esc(j.source)}">${esc(j.name)}</a></td><td>${esc(j.place)}</td><td class="n">${nf(j.sf)} SF</td><td>${esc(j.date)}</td><td>${esc(j.stage)}</td><td class="n"><b>${$2(j.psf)}</b></td></tr>`).join("")}</tbody></table></div>
    <p class="small muted" style="margin-bottom:0">As the estimates gave them, before the general contractor's own costs, fee and contingency, and not moved to today's prices or to your area. Use them to spot a missing part, not as a price.</p>`;
}
/* usual parts this bid does not have yet: tick, change the count, add; what is unticked or retyped is kept in "keep" while the window is open */
function upPanel(list,keep,first){
  const n=list.filter(x=>keep[x.key]?.on!==false).length;
  return `<p class="small" style="margin:8px 0">Buildings of this kind usually have these parts, and this bid has none of them yet. The counts are suggestions for your building's area, from parts counted in published estimates of public buildings. Untick what the job does not have, correct the counts, then add the rest.${first?" The calculator's own items are worked out at the same time.":""}</p>
    <div class="tw"><table class="t"><thead><tr><th></th><th>Part</th><th class="n">Suggested</th><th>Unit</th><th>Where the count comes from</th></tr></thead><tbody>${list.map(x=>{const k=keep[x.key]||{};return `<tr><td style="width:34px"><input type="checkbox" style="width:auto" data-up="${x.key}" ${k.on===false?"":"checked"} aria-label="Add ${esc(x.label)}"></td><td>${esc(x.label)}</td><td class="n"><input class="n" data-upq="${x.key}" type="number" min="0" step="any" style="width:88px;border-color:var(--rule)" value="${esc(k.qty??x.qty)}" aria-label="Quantity of ${esc(x.label)}"></td><td class="small">${esc(x.unit)}</td><td class="small muted" ${x.jobs.length?`title="${esc(x.jobs.map(j=>`${j.name}, ${j.place}: ${j.count} on ${nf(j.sf)} SF`).join("\n"))}"`:""}>${x.jobs.length===1?`<a href="${esc(x.jobs[0].url)}" target="_blank" rel="noopener">${esc(x.why)}</a>`:esc(x.why)}</td></tr>`}).join("")}</tbody></table></div>
    <div class="row" style="margin-top:8px"><button class="btn primary" id="upAdd" ${n?"":"disabled"}>Add ${n===1?"this part":`these ${n} parts`}</button><button class="btn" id="upAll">${n===list.length?"Untick all":"Tick all"}</button></div>`;
}
/* heating and cooling systems the HVAC window can start with: H is what the server priced, pick the one looked at, keep the counts typed over */
function hsPanel(H,pick,keep){
  if(!H) return `<p class="small muted" style="margin:8px 0">Pricing the systems…</p>`;
  const s=H.systems.find(x=>x.id===pick)||H.systems.find(x=>x.id===H.current), k=keep[s.id]||{};
  return `<p class="small" style="margin:8px 0">The calculator starts with rooftop units. Schools, stations, libraries and clinics often have another system. Pick one to see its parts for this building's area; the price is this whole bid with that system in it. Nothing changes until you use it.</p>
    <div class="tw"><table class="t"><thead><tr><th></th><th>System</th><th class="n">This bid</th><th class="n">$ per SF</th></tr></thead><tbody>${H.systems.map(x=>`<tr><td style="width:34px"><input type="radio" name="hsPick" style="width:auto" id="hs-${x.id}" value="${x.id}" ${x.id===s.id?"checked":""}></td><td><label for="hs-${x.id}"><b>${esc(x.label)}</b>${x.id===H.current?' <span class="chip">in this bid</span>':""}<div class="small muted">${esc(x.what)}</div></label></td><td class="n">${$0(x.total)}</td><td class="n"><b>${$2(x.psf)}</b></td></tr>`).join("")}</tbody></table></div>
    ${s.parts.length?`<h4 style="margin:12px 0 4px">${esc(s.label)}: parts for this building</h4><div class="tw"><table class="t"><thead><tr><th>Part</th><th class="n">Quantity</th><th>Unit</th><th>Where the count comes from</th></tr></thead><tbody>${s.parts.map(x=>`<tr><td>${esc(x.label)}</td><td class="n"><input class="n" data-hsq="${x.key}" type="number" min="0" step="any" style="width:88px;border-color:var(--rule)" value="${esc(k[x.key]??x.qty)}" aria-label="Quantity of ${esc(x.label)}"></td><td class="small">${esc(x.unit)}</td><td class="small muted" ${x.jobs.length?`title="${esc(x.jobs.map(j=>`${j.name}, ${j.place}: ${nf(j.count)} on ${nf(j.sf)} SF`).join("\n"))}"`:""}>${x.jobs.length===1?`<a href="${esc(x.jobs[0].url)}" target="_blank" rel="noopener">${esc(x.why)}</a>`:esc(x.why)}</td></tr>`).join("")}</tbody></table></div>`:""}
    <div class="row" style="margin-top:8px"><button class="btn primary" id="hsUse">${s.id===H.current?(s.parts.length?"Use these counts":"Work the items out"):`Use ${esc(s.label.charAt(0).toLowerCase()+s.label.slice(1))}`}</button></div>
    <p class="small muted" style="margin-bottom:0">Ducts, diffusers and balancing stay as the calculator has them. Boiler flues, gas pipe, tanks and power to the units are not in the list. Check the sizes against a load calculation.</p>`;
}
const twOpen=async tid=>{try{await TBQ;const d=await post(`/api/projects/${P.id}/tradewindows/${tid}`,{});location.hash=`p/${P.id}/tradebid/${d.id}`}catch(e){toast(e.message,8000)}};
function twBoard(W){
  const card=t=>{const b=t.bid;return `<button class="btn" data-tw="${t.id}" style="display:block;text-align:left;height:auto;white-space:normal;padding:10px 12px;line-height:1.35${b&&b.lines?";border-color:var(--accent)":""}"><span style="display:flex;justify-content:space-between;gap:8px"><b>${esc(t.name)}</b><b>${b&&b.total?$0(b.total):""}</b></span>
     <span class="small muted" style="display:block;font-weight:400">${b&&b.lines?`${b.final?"Final":"In progress"}: ${b.lines} item${b.lines===1?"":"s"}${b.unpriced?`, ${b.unpriced} without a price`:""}`:t.found?`${t.found} quantit${t.found===1?"y":"ies"} in the takeoff`:`${t.items} items ready, not started`}</span>${pcCard(t.public)}</button>`};
  const grid=a=>`<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(235px,1fr));gap:8px">${a.map(card).join("")}</div>`, usual=W.trades.filter(t=>t.usual), rest=W.trades.filter(t=>!t.usual);
  return `<div class="panel"><div class="row between"><div><h2 style="margin:0">Trade windows</h2><p class="small muted" style="margin:4px 0 0">Every trade has its own bidding window, with its own quantities, items, prices, scope and total. Pick a trade to open it.</p></div>
     <div class="row" style="align-items:flex-end"><div class="field"><label for="twType">Type of construction</label><select id="twType">${subTypeOptions(W.type)}</select></div><div class="field"><label for="twArea">Building area (SF)</label><input id="twArea" type="number" min="0" step="any" value="${W.gsf||""}" style="width:130px"></div>${W.gsf_read?`<div class="small muted" style="max-width:250px;padding-bottom:4px">${W.gsf_read.sf.toLocaleString("en-US")} SF by ${esc(W.gsf_read.from)}. <button class="btn sm" id="twAreaUse">Use it</button></div>`:""}<div style="text-align:right" class="small">${W.started} window${W.started===1?"":"s"} opened<br><b style="font-size:18px">${$0(W.total)}</b></div></div></div>
    ${twEstimate(W.estimate)}
    <h4 style="margin:14px 0 6px">Usual on this type of project</h4>${grid(usual)}
    <h4 style="margin:16px 0 6px">All other trades</h4>${grid(rest)}
    <p class="small muted" style="margin-bottom:0">The total adds up the bid prices of the windows, markups included.${W.public_jobs?` "Public" is what published estimates of this type of construction carried for the trade per square foot of building; open a window to see the jobs.`:""}</p></div>`;
}
/* which windows the project's own estimate holds, and the buttons that put them in or take them out (windowsin.py) */
function twEstimate(E){
  if(!E) return "";
  const say=a=>a.map(x=>esc(x.name)).join(", "), lone=E.out.filter(x=>!x.other), other=E.out.filter(x=>x.other), todo=E.out.length||E.changed.length;
  return `<div class="${lone.length||E.changed.length?"warnbox":"panel"}" style="margin-top:12px"><div class="row between"><div class="small">${E.in.length?`<div><b>In the project's estimate:</b> ${say(E.in)}</div>`:""}
     ${lone.length?`<div><b>Not in the project's estimate yet:</b> ${say(lone)}. The project's total and the client's files leave ${lone.length>1?"them":"it"} out.</div>`:""}
     ${other.length?`<div><b>Priced in the estimate from its own lines:</b> ${say(other)}. The ${other.length>1?"windows":"window"} can take over; quantities read from the drawings stay.</div>`:""}
     ${E.changed.length?`<div><b>Changed since it went in:</b> ${say(E.changed)}</div>`:""}</div>
     <div class="row">${todo?`<button class="btn${lone.length||E.changed.length?" primary":""}" id="twIn">${E.in.length?"Bring the estimate up to date":"Put in the project's estimate"}</button>`:""}${E.in.length?`<button class="btn" id="twOut">Take out of the estimate</button>`:""}</div></div></div>`;
}
function tbHome(v,D,W){
  const returns=D.packages.flatMap(k=>k.returns.map(x=>({...x,pk:k})));
  v.innerHTML=`<div class="stack">${twBoard(W)}
   <div class="panel"><h2 style="margin-top:0">Bids from subcontractors</h2><p class="small muted" style="margin-top:0">A subcontractor bids one trade of this project. They see only that trade's sheets, specification sections, quantities and prices.</p>
    <div class="form" style="grid-template-columns:repeat(auto-fill,minmax(290px,1fr))"><div class="field"><label for="tbType">Type of construction</label><select id="tbType">${subTypeOptions(D.type)}</select></div>
     <div class="field"><label for="tbTrade">Subcontractor</label><select id="tbTrade">${subOptions(D.type)}</select></div>
     <div class="field"><label for="tbWho">Company (optional)</label><input id="tbWho" maxlength="120"></div>
     <div class="field"><label for="tbPr">Prices in the bid start</label><select id="tbPr"><option value="blank">Blank, for the subcontractor to fill in</option><option value="catalog">At BidLine's prices (they include your own cost history)</option></select></div></div>
    <div class="row" style="margin-top:12px"><button class="btn primary" id="tbNew">Bid it on this computer</button><button class="btn" id="tbPkg">Make a package to send</button></div></div>
   <div class="panel"><div class="row between"><h3 style="margin:0">Bids made here</h3>${P.bids?.length?`<a class="btn" href="#p/${P.id}/level">Compare in bid leveling</a>`:""}</div>
    ${D.bids.length?`<table class="t" style="margin-top:8px"><thead><tr><th>Trade</th><th>Subcontractor</th><th class="n">Bid</th><th>Status</th><th></th></tr></thead><tbody>${D.bids.map(b=>`<tr><td><a href="#p/${P.id}/tradebid/${b.id}">${esc(b.name)}</a></td><td>${esc(b.bidder)||'<span class="muted">not named</span>'}</td><td class="n">${b.total?$2(b.total):"—"}</td>
      <td class="small">${b.submitted?`Submitted ${esc(b.submitted.date)}${Math.abs(b.submitted.amount-b.total)>.005?`, changed since`:""}`:"Draft"}</td><td class="n"><a class="btn" target="_blank" href="/?sub=${b.id}#p/${P.id}/tradebid/${b.id}">Open for the subcontractor</a> <button class="btn ghost" data-delb="${b.id}" aria-label="Delete ${esc(b.name)} bid">Delete</button></td></tr>`).join("")}</tbody></table>`:`<p class="small muted">None yet.</p>`}</div>
   <div class="panel"><div class="row between"><h3 style="margin:0">Packages sent out</h3><span><input type="file" id="tbRet" accept=".json,application/json" multiple hidden><button class="btn" id="tbRetB">Add a returned bid file</button></span></div>
    ${D.packages.length?`<table class="t" style="margin-top:8px"><thead><tr><th>Trade</th><th>Made</th><th>Due</th><th>Holds</th><th>Bids back</th><th></th></tr></thead><tbody>${D.packages.map(k=>`<tr><td>${esc(k.name)}</td><td class="small">${esc(k.created)}</td><td class="small">${esc(k.due)||"—"}</td><td class="small">${k.sheets} pages, ${k.specs} spec sections, ${k.lines} items</td><td>${k.returns.length}</td>
      <td class="n"><a class="btn" href="${tpUrl(`/${k.id}.zip`)}" download>Download</a> <button class="btn ghost" data-delp="${k.id}">Delete</button></td></tr>`).join("")}</tbody></table>`:`<p class="small muted">None yet. A package is a zip you email yourself. BidLine sends nothing.</p>`}
    ${returns.map(x=>`<details style="margin-top:10px"><summary><b>${esc(x.bidder.name)}</b> · ${esc(x.pk.name)} · ${$2(x.amount)}${x.mode==="lump"?" lump sum":""} <span class="small muted">${esc(x.received)}</span></summary>
      ${x.notes.map(n=>`<div class="small" style="color:var(--bad)">${esc(n)}</div>`).join("")}<div class="small">${esc([x.bidder.contact,x.bidder.phone,x.bidder.email,x.bidder.license&&"License "+x.bidder.license,x.signed&&"Signed by "+x.signed,`Valid ${x.valid_days} days`].filter(Boolean).join(" · "))}</div>
      <div class="tw"><table class="t"><thead><tr><th>Item</th><th class="n">Yours</th><th class="n">Theirs</th><th>Unit</th><th class="n">Unit price</th><th class="n">Total</th></tr></thead><tbody>${x.lines.map(l=>`<tr><td>${esc(l.desc)} ${l.on?"":'<span class="chip c-low">not included</span>'}${l.sent_qty==null?'<span class="chip">added by them</span>':""}</td><td class="n">${l.sent_qty==null?"—":nf(l.sent_qty)}</td><td class="n">${nf(l.qty)}</td><td>${esc(l.unit)}</td><td class="n">${l.price?$2(l.price):"—"}</td><td class="n">${l.total?$2(l.total):"—"}</td></tr>`).join("")}</tbody></table></div>
      ${x.alternates.length?`<div class="small"><b>Alternates:</b> ${x.alternates.map(a=>`${esc(a.desc)} ${$0(a.amount)}`).join("; ")}</div>`:""}${["exclusions","clarifications","schedule"].filter(k=>x[k]).map(k=>`<div class="small" style="white-space:pre-line"><b>${k[0].toUpperCase()+k.slice(1)}:</b> ${esc(x[k])}</div>`).join("")}</details>`).join("")}</div></div>`;
  v.querySelectorAll("[data-tw]").forEach(b=>b.onclick=()=>twOpen(b.dataset.tw));
  if($("#twAreaUse")) $("#twAreaUse").onclick=()=>{$("#twArea").value=W.gsf_read.sf;$("#twArea").onchange({target:$("#twArea")})};
  const into=async d=>{try{const x=await post(`/api/projects/${P.id}/windowsin`,d);await tbReload();toast(d.out?"The windows are out of the estimate. They keep everything typed in them.":`In the estimate: ${x.put.join(", ")}. The project comes to ${$0(x.total)}.${x.said.length?" "+x.said.join(" "):""}`,9000);route()}catch(e){toast(e.message,8000)}};
  if($("#twIn")) $("#twIn").onclick=()=>into({}); if($("#twOut")) $("#twOut").onclick=()=>into({out:true});
  $("#twArea").onchange=async e=>{try{await put(`/api/projects/${P.id}/tradewindows`,{gsf:e.target.value});await tbReload();route()}catch(err){toast(err.message,8000)}};
  $("#twType").onchange=async e=>{try{await put(`/api/projects/${P.id}/tradewindows`,{type:e.target.value});await tbReload();route()}catch(err){toast(err.message,8000)}};
  $("#tbType").onchange=e=>{$("#tbTrade").innerHTML=subOptions(e.target.value)};
  $("#tbNew").onclick=async()=>{try{const d=await post(tbUrl(),{trade:$("#tbTrade").value,bidder:{name:$("#tbWho").value},prices:$("#tbPr").value});location.hash=`p/${P.id}/tradebid/${d.bid.id}`}catch(e){toast(e.message,8000)}};
  $("#tbPkg").onclick=()=>{location.hash=`p/${P.id}/tradebid/package/${$("#tbTrade").value}`};
  $("#tbRetB").onclick=()=>$("#tbRet").click();
  $("#tbRet").onchange=async e=>{const msg=[];for(const f of e.target.files){const fd=new FormData();fd.append("file",f);try{const x=await post(tpUrl("/return"),fd);msg.push(`${x.read.bidder}: ${$2(x.read.amount)} for ${x.read.trade}, now in bid leveling.`)}catch(err){msg.push(`${f.name}: ${err.message}.`)}}
    await tbReload();toast(msg.join(" "),10000);route()};
  const twice=(b,fn)=>b.onclick=async()=>{if(!b.dataset.armed){b.dataset.armed=1;b.textContent="Click again to delete";return}try{await fn();await tbReload();route()}catch(e){toast(e.message,8000)}};
  v.querySelectorAll("[data-delb]").forEach(b=>twice(b,()=>api(tbUrl("/"+b.dataset.delb),{method:"DELETE"})));
  v.querySelectorAll("[data-delp]").forEach(b=>twice(b,()=>api(tpUrl("/"+b.dataset.delp),{method:"DELETE"})));
}

/* ---------- a package to send ---------- */
async function tbBuilder(v,tid){
  let D; try{D=await api(tpUrl("/for/"+encodeURIComponent(tid)))}catch(e){v.innerHTML=`<div class="panel empty">${esc(e.message)}</div>`;return}
  const row=s=>`<tr><td style="width:34px"><input type="checkbox" style="width:auto" data-sh="${s.sid}" ${s.suggested?"checked":""} aria-label="Include ${esc(s.sheet_no||s.title||"page "+s.page)}"></td><td><a target="_blank" href="/api/projects/${P.id}/sheets/${s.sid}.png">${esc([s.sheet_no,s.title].filter(Boolean).join(" ")||"Page "+s.page)}</a></td><td class="small muted">${esc(s.why)}</td></tr>`;
  const no=D.sheets.filter(s=>!s.suggested), yes=D.sheets.filter(s=>s.suggested), none=!D.sheets.length&&!D.specs.length&&!D.other.length;
  v.innerHTML=`<div class="row between" style="margin-bottom:10px"><div><h2 style="margin:0">Package for: ${esc(subLabel(tid))}</h2><a class="small" href="#p/${P.id}/tradebid">Back to trade bids</a></div><button class="btn primary" id="tpGo">Make the package</button></div>
   <div class="grid2"><div class="stack">
    <div class="panel"><h3>Pages that go in it</h3>${none?`<p class="small">No drawings or specifications have been read in this project, so the package would hold only the bid form.</p>`:""}
     ${yes.length||D.other.length?`<table class="t"><tbody>${yes.map(row).join("")}${D.other.map(row).join("")}</tbody></table>`:""}
     ${no.length?`<details style="margin-top:8px"><summary class="small">${no.length} other sheet${no.length>1?"s":""} that do not mention this trade</summary><table class="t"><tbody>${no.map(row).join("")}</tbody></table></details>`:""}
     ${D.specs.length?`<h4>Specification sections</h4><table class="t"><tbody>${D.specs.map(x=>`<tr><td style="width:34px"><input type="checkbox" style="width:auto" data-sp="${esc(x.section)}" checked aria-label="Include section ${esc(x.section)}"></td><td>${esc(x.section)} ${esc(x.title)}</td><td class="small muted">${x.sids.length} pages</td></tr>`).join("")}</tbody></table>`:""}</div>
    <div class="panel"><h3>Items they price</h3>${D.quantities.length?`<table class="t"><thead><tr><th>Item</th><th class="n">Quantity</th><th>Unit</th></tr></thead><tbody>${D.quantities.map(q=>`<tr><td>${esc(q.desc)}</td><td class="n">${nf(q.qty)}</td><td>${esc(q.unit)}</td></tr>`).join("")}</tbody></table>`:`<p class="small">The takeoff has no quantities for this trade. The subcontractor lists their own items or gives a lump sum.</p>`}
     <label class="small" style="display:flex;gap:6px;align-items:center;margin-top:8px"><input type="checkbox" id="tpQ" checked> Show them these quantities</label></div></div>
   <div class="panel stack"><h3>Details</h3><div class="field"><label for="tpDue">Bid due</label><input id="tpDue" type="datetime-local"></div>
    <div class="field"><label for="tpC">Return it to</label><input id="tpC" value="${esc(D.company.contact||"")}" placeholder="Name"></div><div class="field"><label for="tpE">Email</label><input id="tpE" type="email" value="${esc(D.company.email||"")}"></div>
    <div class="field"><label for="tpN">Note to the subcontractor</label><textarea id="tpN" maxlength="2000"></textarea></div>
    <p class="small muted">Left out of the package: your costs, markups and estimate total, other subcontractors' bids, and other trades' items. A drawing sheet goes in whole, so it can also show other trades' work.</p></div></div>`;
  $("#tpGo").onclick=async e=>{e.target.disabled=true;
    const pick=(a)=>[...v.querySelectorAll(`[data-${a}]:checked`)].map(x=>x.dataset[a]);
    try{const k=await post(tpUrl(),{trade:tid,sheets:pick("sh"),specs:pick("sp"),show_qty:$("#tpQ").checked,due:$("#tpDue").value.replace("T"," "),contact:$("#tpC").value,email:$("#tpE").value,note:$("#tpN").value});
      const a=document.createElement("a");a.href=tpUrl(`/${k.id}.zip`);a.download="";document.body.append(a);a.click();a.remove();
      toast("Package made. Email the zip to the subcontractor, then add the file they send back.",9000);location.hash=`p/${P.id}/tradebid`}catch(err){toast(err.message,8000);e.target.disabled=false}};
}

/* ---------- one bid ---------- */
/* "LAB1-OPE1" in words, from the craft codes of the labor page */
const CRAFT={LAB:"laborer",CAR:"carpenter",DRY:"drywall installer",CEM:"cement mason",BRK:"bricklayer",IRW:"reinforcing ironworker",IRS:"structural ironworker",OPE:"equipment operator",OPC:"crane operator",PDR:"pile driver",TMS:"truck driver",ELE:"electrician",PLU:"plumber or pipefitter",SHM:"sheet metal worker",PNT:"painter",GLZ:"glazier",FLR:"floor or tile setter",ROF:"roofer",INS:"insulation worker",ELV:"elevator mechanic",HAZ:"abatement worker",MGR:"manager",SUP:"superintendent"};
const crewText=c=>(c||"").split("-").filter(Boolean).map(x=>`${x.slice(3)} ${CRAFT[x.slice(0,3)]||x.slice(0,3)}`).join(", ");
let TBQ=Promise.resolve();      // saves go one after another, so a slow one cannot undo a later one
async function tbBid(v,id){
  let D; try{D=await api(tbUrl("/"+id))}catch(e){v.innerHTML=`<div class="panel empty">${esc(e.message)}</div>`;return}
  const open=new Set(["form"]); let formIn={...D.bid.form}; const upKeep={}; let HS=null,hsPick=null,hsKeep={},hsAsk=0,hsBusy=false;
  const alive=()=>{const r=parse();return P&&r.tab==="tradebid"&&(!r.sub[0]||r.sub[0]===id)&&v.isConnected};
  const hsLoad=()=>{if(hsBusy)return;hsBusy=true;const n=++hsAsk;TBQ.then(()=>api(tbUrl(`/${id}/heating`))).then(h=>{if(n!==hsAsk)return;hsBusy=false;HS=h;if(alive())draw()}).catch(e=>{hsBusy=false;toast(e.message,8000)})};
  const save=(body,after)=>TBQ=TBQ.then(async()=>{try{D=await put(tbUrl("/"+id),body);HS=null;hsBusy=false;hsAsk++;if(after)after();if((D.bid.hour_notice&&!$("#hourNote").innerHTML)||(D.bid.price_notice&&!$("#pnOk")))await tbReload();if(alive())draw()}catch(e){toast(e.message,9000);if(alive())draw()}});
  const saveForm=()=>save({form:formIn},()=>{const a=D.bid.form.area_sf;if(a!=null&&formIn.area_sf==null)formIn.area_sf=a});      // the building's area that filled in stays in its box
  const sheetLink=s=>`<a href="${SUB_ONLY?`/api/projects/${P.id}/sheets/${s.sid}.png`:"#"}" ${SUB_ONLY?'target="_blank"':`data-go="${s.sid}"`}>${esc([s.sheet_no,s.title].filter(Boolean).join(" ")||"Page "+s.page)}</a>`;
  function draw(){
    const b=D.bid,t=D.trade,T=b.totals,act=document.activeElement,key=act&&v.contains(act)?act.dataset.k:null,typed=key&&"value" in act&&act.type!=="checkbox"?act.value:null,was=key&&act.defaultValue!==undefined&&act.value!==act.defaultValue;
    v.querySelectorAll("details[data-d]").forEach(d=>d.open?open.add(d.dataset.d):open.delete(d.dataset.d));
    const det=(k,title,body,cls="panel")=>`<details class="${cls}" data-d="${k}" ${open.has(k)?"open":""}><summary>${title}</summary>${body}</details>`;
    const f=(k,l,val,type="text",ex="")=>`<div class="field"><label for="tb-${k}">${l}</label><input id="tb-${k}" data-k="${k}" type="${type}" value="${esc(val)}" ${ex}></div>`;
    const area=(k,l)=>`<div class="field"><label for="tb-${k}">${l}</label><textarea id="tb-${k}" data-k="${k}">${esc(b[k])}</textarea></div>`;
    const unit=(x,s)=>`<input class="n" data-k="L|${x.id}|${s}" inputmode="decimal" style="width:88px;border-color:var(--rule)" value="${x[s]??""}" placeholder="${x[s]==null&&x[s+"_unit"]?x[s+"_unit"].toFixed(2):""}" aria-label="${{mat:"Material",lab:"Labor",eq:"Equipment"}[s]} price per unit for ${esc(x.desc)}">`;
    const unitW=x=>x>=100?nf(x):String(+(+x).toPrecision(3));
    const nm=c=>{const n=D.names[c];return n?`${esc(n.parent)}${n.variation?`<div class="small" style="padding-left:12px">${esc(n.variation)}</div>`:""}`:null};
    const secs=[...t.sections,"Other items"], secOf=x=>D.names[x.code]?.section||"Other items", groups=secs.map(s=>[s,b.lines.filter(x=>secOf(x)===s)]).filter(g=>g[1].length);
    const inp=d=>`<div class="field"><label for="tf-${d.key}"${d.help?` title="${esc(d.help)}"`:""}>${esc(d.label)}${d.unit?` (${esc(d.unit)})`:""}</label><input id="tf-${d.key}" data-form="${d.key}" data-k="F|${d.key}" type="number" step="any" min="0" value="${esc(formIn[d.key]??d.default)}">${d.help&&!d.asm?`<div class="small muted">${esc(d.help)}</div>`:""}</div>`;
    const calc=t.sections.map(s=>{const a=t.drivers.filter(d=>d.section===s),size=a.filter(d=>!d.asm),cnt=a.filter(d=>d.asm),used=cnt.some(d=>formIn[d.key]);
      return a.length?`<div style="border-top:1px solid var(--rule);padding:10px 0 12px"><h4 style="margin:0 0 6px">${esc(s)}</h4>${size.length?`<div class="form" style="align-items:start">${size.map(inp).join("")}</div>`:""}${cnt.length?(size.length?`<details data-d="c-${esc(s)}" ${used||open.has("c-"+s)?"open":""} style="margin-top:8px"><summary class="small">Type a count or quantity yourself (${cnt.length} items)</summary><div class="form" style="margin-top:6px;align-items:start">${cnt.map(inp).join("")}</div></details>`:`<div class="form" style="align-items:start">${cnt.map(inp).join("")}</div>`):""}</div>`:""}).join("");
    const shown=D.docs.sheets.filter(s=>s.suggested), rest=D.docs.sheets.filter(s=>!s.suggested);
    v.innerHTML=`<div class="row between" style="margin-bottom:10px"><div><h2 style="margin:0">${esc(b.window?t.name:t.sub)}</h2><div class="small muted">${esc(P.info.name)}${P.info.location?" · "+esc(P.info.location):""} · ${b.window?"":esc(t.name)+" only, "}CSI ${esc(t.csi.join(", "))}</div>${D.own||SUB_ONLY?"":`<a class="small" href="#p/${P.id}/tradebid">${b.window?"All trade windows":"All trade bids"}</a>`}</div>
      <div class="row">${b.window&&!SUB_ONLY?`<select id="twGo" aria-label="Go to another trade" style="max-width:230px;padding:6px;border:1px solid var(--rule);border-radius:7px;background:var(--sheet)">${subOptions(D.type,b.trade)}</select><a class="btn" target="_blank" href="/?sub=${id}#p/${P.id}/tradebid/${id}">Open in its own window</a>`:""}<a class="btn" href="${tbUrl(`/${id}/estimate.xlsx`)}">Excel</a><a class="btn" href="${tbUrl(`/${id}/estimate.pdf`)}">Estimate (PDF)</a><a class="btn" target="_blank" href="${tbUrl(`/${id}/proposal.pdf`)}">Proposal (PDF)</a><button class="btn primary" id="tbSubmit">${b.submitted?"Submit again":D.own?"Mark as final":b.window?"Send to bid leveling":"Submit this bid"}</button></div></div>
     <section class="tiles"><div class="tile"><div class="lbl">Bid price</div><div class="v">${$0(T.total)}</div>${b.lump?`<div class="small muted">lump sum typed; lines add up to ${$0(T.computed)}</div>`:""}</div><div class="tile"><div class="lbl">Material</div><div class="v">${$0(T.material)}</div></div><div class="tile"><div class="lbl">Labor</div><div class="v">${$0(T.labor)}</div></div><div class="tile"><div class="lbl">Equipment</div><div class="v">${$0(T.equipment||0)}</div></div><div class="tile"><div class="lbl">Crew hours</div><div class="v">${nf(Math.round(T.hours))}</div></div></section>
     ${b.submitted?`<p class="small">Submitted ${esc(b.submitted.date)} at ${$2(b.submitted.amount)}.${Math.abs(b.submitted.amount-T.total)>.005?" It has changed since; submit again to send the new price.":""}</p>`:""}
     <div class="stack" style="grid-template-columns:minmax(0,1fr)">
     ${D.checks.length?`<div class="panel"><h3>Settle before you submit</h3><ul class="small" style="margin:0;padding-left:18px">${D.checks.map(c=>`<li>${esc(c)}</li>`).join("")}</ul>${D.stale?`<button class="btn" id="tbPull" style="margin-top:8px">Update the drawing quantities</button>`:""}</div>`:""}
     ${D.public?det("public",`What public estimates carried: ${pcSpan(D.public)} a SF`,pcPanel(D.public,t.name,subType(D.type)?.label||"office building",b.window)):""}
     ${D.heating?det("heating",`Heating and cooling system: ${esc(D.heating.current.charAt(0).toLowerCase()+D.heating.current.slice(1))}`,hsPanel(HS,hsPick,hsKeep)):""}
     ${D.usual?.length?det("usual",`Usual parts not in this bid yet: ${D.usual.length}`,upPanel(D.usual,upKeep,!b.lines.some(x=>x.src==="form"))):""}
     ${det("form",`${esc(t.name)} calculator`,`<p class="small muted">Type the sizes and counts for this trade. BidLine works out its items below as you go. The starting values are for this type of construction: ${esc((subType(D.type)?.label||"office building").toLowerCase())}.</p>${calc}
       <div class="row" style="margin-top:4px"><button class="btn primary" id="tbForm">${b.lines.some(x=>x.src==="form")?"Work the items out again":"Work out the items"}</button>${b.lines.some(x=>x.src==="form")?`<button class="btn" id="tbFormX">Remove them</button>`:""}</div>`)}
     <div class="panel" style="min-width:0"><div class="row between"><h3 style="margin:0">Line items</h3><div class="row"><select id="tbAddC" aria-label="Item to add" style="max-width:300px;padding:6px;border:1px solid var(--rule);border-radius:7px;background:var(--sheet)"><option value="">Your own item</option>${D.items.map(a=>`<option value="${a.code}">${esc(a.desc)} (${esc(a.unit)})</option>`).join("")}</select><button class="btn" id="tbAdd">Add item</button></div></div>
      ${b.lines.length?`<style>table.t.twt th,table.t.twt td{padding:6px 4px}table.t.twt thead th{letter-spacing:0;font-size:11px;white-space:normal;vertical-align:bottom;text-transform:none}table.t.twt td{font-size:12.5px}table.t.twt td.n,table.t.twt td.small{font-size:12px}table.t.twt input.n{width:72px!important;min-width:0;padding:5px 5px;font-size:12px}</style><div class="tw" style="margin-top:10px"><table class="t twt"><thead><tr><th>In bid</th><th>Line</th><th>Description</th><th>Crew</th><th class="n">Daily output</th><th class="n">Labor-hours</th><th>Unit</th><th class="n">Quantity</th><th class="n">Material</th><th class="n">Labor</th><th class="n">Equipment</th><th class="n">Total</th><th class="n">Total with O&amp;P</th><th class="n">Amount</th><th>From</th><th></th></tr></thead><tbody>${groups.map(([s,g])=>`<tr><td colspan="13" style="background:var(--rule-2,transparent)"><b>${esc(s)}</b></td><td class="n"><b>${$0(g.reduce((a,x)=>a+(x.on?x.total:0),0))}</b></td><td colspan="2"></td></tr>`+g.map(x=>{const n=D.names[x.code];const own=x.src==="manual"&&x.code==="OTHER";return `<tr style="${x.on?"":"opacity:.55"}"><td><input type="checkbox" style="width:auto" data-k="L|${x.id}|on" ${x.on?"checked":""} aria-label="Include ${esc(x.desc)}"></td>
        <td class="small" style="white-space:nowrap">${n?.line||""}</td><td style="min-width:180px">${own?`<input data-k="L|${x.id}|desc" value="${esc(x.desc)}" style="border-color:var(--rule)" aria-label="Item description">`:nm(x.code)||esc(x.desc)}${x.starter?' <span class="chip c-medium" title="BidLine\'s assumption price">starter</span>':""}${x.on&&x.unpriced&&!b.lump?' <span class="chip c-low">no price</span>':""}${x.confidence==="low"?' <span class="chip c-low">check quantity</span>':""}</td>
        <td class="small" title="${esc(crewText(n?.crew))}">${esc(n?.crew||"").replaceAll("-","-<wbr>")}</td><td class="n small">${n?.output?unitW(n.output):""}</td><td class="n small">${n?.hours?unitW(n.hours):""}</td>
        <td class="small">${own?`<input data-k="L|${x.id}|unit" value="${esc(x.unit)}" style="width:52px;border-color:var(--rule)" aria-label="Unit">`:esc(x.unit)}</td>
        <td class="n"><input class="n" data-k="L|${x.id}|qty" inputmode="decimal" style="border-color:var(--rule)" value="${x.qty}" aria-label="Quantity of ${esc(x.desc)}">${Math.abs(x.qty-x.qty_src)>1e-9?`<div class="small muted">${x.src==="drawings"?"drawings":"was"}: ${nf(x.qty_src)}</div>`:""}</td>
        <td class="n">${unit(x,"mat")}</td><td class="n">${unit(x,"lab")}</td><td class="n">${unit(x,"eq")}</td><td class="n">${$2(x.bare??x.mat_unit+x.lab_unit)}</td><td class="n">${x.op_unit!=null?$2(x.op_unit):""}</td><td class="n"><b>${$2(x.total)}</b></td><td class="small muted">${esc(x.where)}</td><td>${x.src==="manual"?`<button class="btn ghost" data-rml="${x.id}" aria-label="Delete ${esc(x.desc)}">×</button>`:""}</td></tr>`}).join("")).join("")}</tbody></table></div>`
       :`<p class="small">No quantities for this trade yet. ${P.sheets?.length?"Measure them on the drawing sheets, use the calculator above, or add your own items.":D.own?`<a href="#p/${P.id}/overview">Add the drawings</a>, use the calculator above, or add your own items.`:"Use the calculator above, or add your own items."}</p>`}
      ${b.prices==="catalog"?`<p class="small muted">Material, labor, equipment and total are per unit. Grey prices are BidLine's: type over one to use your own, clear it to go back. Total with O&amp;P adds this bid's tax, contingency, overhead, profit and bond. Amount is the quantity at the total before markups. Crew and daily output are for an 8 hour day.</p>`:`<p class="small muted">Prices start blank. Type your own material, labor and equipment price for each unit.</p>`}</div>
     ${b.window&&t.needs?.length?`<div class="panel"><h3>What these numbers rest on</h3><p class="small" style="margin:0">Prices marked starter are BidLine's assumptions, not quotes or published costs. What would make this trade's numbers better: ${esc(t.needs.join(" "))}</p></div>`:""}
     ${det("docs",`Documents for this trade (${shown.length} sheets, ${D.docs.specs.length} spec sections)`,`${shown.length?`<table class="t"><tbody>${shown.map(s=>`<tr><td>${sheetLink(s)}</td><td class="small muted">${esc(s.why)}</td></tr>`).join("")}</tbody></table>`:`<p class="small muted">No sheets for this trade have been read.</p>`}
       ${D.docs.specs.length?`<h4>Specifications</h4>${D.docs.specs.map(x=>`<div class="small">${esc(x.section)} ${esc(x.title)}: ${x.sids.map((s,i)=>sheetLink({sid:s,sheet_no:"page "+(i+1)})).join(", ")}</div>`).join("")}`:""}
       ${D.docs.other.length?`<h4>Addenda and other pages</h4>${D.docs.other.map(s=>`<div class="small">${sheetLink(s)} <span class="muted">${esc(s.why)}</span></div>`).join("")}`:""}
       ${D.docs.notes.length?`<h4>Notes on the drawings</h4>${D.docs.notes.map(n=>`<div class="small"><b>${esc(n.where)}</b> ${esc(n.text)}</div>`).join("")}`:""}
       ${rest.length?`<details style="margin-top:8px"><summary class="small">${rest.length} other sheets in the set</summary>${rest.map(s=>`<div class="small">${sheetLink(s)}</div>`).join("")}</details>`:""}`)}
     ${det("tips","What to check for this trade",[["How it is measured",t.quantify],["Where bids lose money",t.watch],["Also check in other divisions",t.also_check]].map(([h,a])=>`<h4>${h}</h4><ul class="small" style="margin:0;padding-left:18px">${a.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`).join(""))}
     <div class="panel"><h3>Markups and price</h3><div class="form">${[["tax","Sales tax on material %"],["cont","Contingency %"],["overhead","Overhead %"],["profit","Profit %"],["bond","Bond %"]].map(([k,l])=>f("m-"+k,l,b.markups[k],"number",'step="any" min="0" max="100"')).join("")}
       <div class="field"><label for="tb-labor">Labor basis</label><select id="tb-labor" data-k="labor">${["Union / prevailing wage","Open shop"].map(o=>`<option ${o===b.labor?"selected":""}>${o}</option>`).join("")}</select></div>
       ${f("lump","Lump sum instead of the lines",b.lump??"","text",'inputmode="decimal"')}</div>
      <p class="small muted" style="margin-bottom:0">Direct ${$2(T.direct)} · tax ${$2(T.tax)} · contingency ${$2(T.cont)} · overhead ${$2(T.overhead)} · profit ${$2(T.profit)} · bond ${$2(T.bond)}. Overhead and profit start at 10% each; change them to yours.</p></div>
     <div class="panel"><h3>${b.window?"Bidder":"Subcontractor"}</h3><div class="form">${[["name","Company"],["contact","Contact"],["phone","Phone"],["email","Email"],["license","License"],["street","Street"],["city","City"],["state","State"],["zip","ZIP"]].map(([k,l])=>f("b-"+k,l,b.bidder[k]||"")).join("")}</div></div>
     <div class="panel stack"><h3>Terms</h3><div class="grid2" style="grid-template-columns:repeat(auto-fit,minmax(280px,1fr))">${area("inclusions","Inclusions, one per line")}${area("exclusions","Exclusions, one per line")}${area("clarifications","Clarifications, one per line")}${area("schedule","Schedule")}</div>
      <div class="form">${f("valid_days","Bid valid (days)",b.valid_days,"number",'min="1" max="365"')}</div>
      <label class="small" style="display:flex;gap:6px;align-items:center"><input type="checkbox" data-k="show_lines" ${b.show_lines?"checked":""}> List the quantities in the proposal (never your unit costs or markups)</label>
      ${D.docs.addenda.length?`<div class="small"><b>Addenda received:</b> ${D.docs.addenda.map(a=>`<label><input type="checkbox" data-k="add|${esc(a)}" ${b.addenda.includes(a)?"checked":""}> ${esc(a)}</label>`).join(" ")}</div>`:""}
      <div><h4 style="margin:4px 0">Alternates</h4>${b.alternates.map((a,i)=>`<div class="row" style="margin-bottom:6px"><div class="field" style="flex:1"><input data-k="alt|${i}|desc" value="${esc(a.desc)}" aria-label="Alternate ${i+1}"></div><div class="field" style="width:140px"><input data-k="alt|${i}|amount" inputmode="decimal" value="${a.amount}" aria-label="Alternate ${i+1} amount, minus to deduct"></div><button class="btn ghost" data-rma="${i}" aria-label="Delete alternate ${i+1}">×</button></div>`).join("")}<button class="btn" id="tbAlt">Add an alternate</button></div></div></div>`;
    bind();
    if(key){const el=[...v.querySelectorAll("[data-k]")].find(x=>x.dataset.k===key);if(el){el.focus();if(was&&typed!=null&&el.value!==typed)el.value=typed}}
    if(isSub()){const c=$("#tbTotal");if(c)c.textContent=T.total?$0(T.total):"—"}
  }
  function change(el){
    const [a,i,k]=el.dataset.k.split("|"), val=el.type==="checkbox"?el.checked:el.value, b=D.bid;
    if(a==="F") return saveForm();
    if(a==="L") return save({lines:[{id:i,[k]:val}]});
    if(a==="add") return save({addenda:val?[...b.addenda,i]:b.addenda.filter(x=>x!==i)});
    if(a==="alt") return save({alternates:b.alternates.map((x,n)=>n===+i?{...x,[k]:val}:x)});
    if(a.startsWith("m-")) return save({markups:{[a.slice(2)]:val}});
    if(a.startsWith("b-")) return save({bidder:{[a.slice(2)]:val}});
    save({[a]:val});
  }
  function bind(){
    v.querySelectorAll("[data-k]").forEach(el=>el.onchange=()=>{el.defaultValue=el.value;change(el)});
    v.querySelectorAll("[data-form]").forEach(el=>el.oninput=()=>{if(el.value==="")delete formIn[el.dataset.form];else formIn[el.dataset.form]=+el.value});
    if($("#pcArea")) $("#pcArea").onchange=e=>{const sf=e.target.value;TBQ=TBQ.then(()=>put(`/api/projects/${P.id}/tradewindows`,{gsf:sf})).then(()=>{P.info.gsf=+sf||0}).catch(x=>toast(x.message,8000));save({})};
    v.querySelectorAll("[data-up]").forEach(el=>el.onchange=()=>{(upKeep[el.dataset.up]??={}).on=el.checked;draw()});
    v.querySelectorAll("[data-upq]").forEach(el=>el.onchange=()=>{const k=upKeep[el.dataset.upq]??={};if(el.value==="")delete k.qty;else k.qty=+el.value});
    if($("#upAll")) $("#upAll").onclick=()=>{const all=D.usual.every(x=>upKeep[x.key]?.on!==false);D.usual.forEach(x=>(upKeep[x.key]??={}).on=!all);draw()};
    if($("#upAdd")) $("#upAdd").onclick=()=>{D.usual.forEach(x=>{const k=upKeep[x.key]||{},q=k.qty??x.qty;if(k.on!==false&&q>0)formIn[x.key]=q});saveForm()};
    const hd=v.querySelector('details[data-d="heating"]');
    if(hd){if(hd.open&&!HS)hsLoad();hd.ontoggle=()=>{if(hd.open&&!HS)hsLoad()}}
    v.querySelectorAll("[name=hsPick]").forEach(el=>el.onchange=()=>{hsPick=el.value;draw()});
    v.querySelectorAll("[data-hsq]").forEach(el=>el.onchange=()=>{const k=hsKeep[hsPick||HS.current]??={};if(el.value==="")delete k[el.dataset.hsq];else k[el.dataset.hsq]=+el.value});
    if($("#hsUse")) $("#hsUse").onclick=()=>{const s=HS.systems.find(x=>x.id===(hsPick||HS.current)),k=hsKeep[s.id]||{};
      [...HS.held,HS.share].forEach(x=>delete formIn[x]); s.parts.forEach(x=>{const q=k[x.key]??x.qty;if(q>0)formIn[x.key]=q}); if(s.share)formIn[HS.share]=s.share;
      hsPick=null;hsKeep={};saveForm()};
    if($("#tbPull")) $("#tbPull").onclick=()=>save({pull:true});
    if($("#twGo")) $("#twGo").onchange=e=>twOpen(e.target.value);
    $("#tbForm").onclick=()=>saveForm(); if($("#tbFormX")) $("#tbFormX").onclick=()=>save({form:null});
    $("#tbAdd").onclick=()=>{const c=$("#tbAddC").value;save({add:c?{code:c,qty:1}:{desc:"New item",unit:"LS",qty:1}})};
    $("#tbAlt").onclick=()=>save({alternates:[...D.bid.alternates,{desc:"New alternate",amount:0}]});
    v.querySelectorAll("[data-rml]").forEach(x=>x.onclick=()=>save({remove:x.dataset.rml}));
    v.querySelectorAll("[data-rma]").forEach(x=>x.onclick=()=>save({alternates:D.bid.alternates.filter((_,i)=>i!==+x.dataset.rma)}));
    $("#tbSubmit").onclick=()=>TBQ=TBQ.then(async()=>{try{D=await post(tbUrl(`/${id}/submit`));toast(D.own?"Marked as final.":"Submitted.");if(!SUB_ONLY)await tbReload();if(alive())draw()}catch(e){toast(e.message,8000)}});
    if(!SUB_ONLY) bindGo(v);
  }
  draw();
}
