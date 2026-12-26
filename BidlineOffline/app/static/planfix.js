/* Fix the walls: pick the floor plans, set the scale, trace the outside walls and mark walls as existing, new or not a wall, with
   the price beside it (app/planfix.py). Uses the helpers of index.html. */
"use strict";
const PF={sid:null,tool:"check",later:new Set(),pts:[],zoom:1,D:null,busy:false,pid:null,base:false,look:null};
const PF_TOOLS={
  check:["Check the walls","The walls in question stand out on the plan. Click one that is wrong to change it, or hold Shift and drag a box round several. Then answer for the rest. Drag to move, turn the wheel to zoom."],
  outline:["Trace the outside walls","Click each corner of the house in turn, on the outside walls only. Leave out decks, porches and roof edges. Click the first corner again to finish. Two plans on the sheet: trace one, then the other."],
  scale:["Measure a printed dimension","Click the two ends of a dimension that is printed on the plan, then type what it says."],
  new:["New","Click a wall, or drag a box round several, to say they are new and to be priced."],
  old:["Existing","Click a wall, or drag a box round several, to say they are there already and not priced."],
  none:["Not a wall","Click a line that is not a wall, or drag a box round several, to take them out."],
  wall:["Draw a missing inside wall","Click the two ends of the wall. It is priced as a new wall."],
  pan:["Move","Drag to move the sheet. Turn the wheel to zoom."]};
function pfCall(method,path,body){          // one after the other: a click made while the last one is still being priced is not lost
  const go=(PF.last||Promise.resolve()).then(()=>pfSend(method,path,body)); PF.last=go; return go;
}
async function pfSend(method,path,body){
  if(!P||P.id!==PF.pid) return false; PF.busy=true; pfBusy();
  const pid=P.id;
  try{ PF.D=await api(`/api/projects/${pid}/planfix${path}`,{method,...(body?{body:JSON.stringify(body)}:{})}); PF.dirty=true;
    if(P&&P.id===pid&&PF.D.sheet?.id!==PF.sid) PF.D=await api(`/api/projects/${pid}/planfix?sheet=${encodeURIComponent(PF.sid)}`);          // another sheet was opened meanwhile, or the answer has none
    return true }
  catch(e){ toast(e.message,8000); return false }
  finally{ PF.busy=false; pfBusy(); if(P&&P.id===pid&&parse().tab==="fix") pfDraw() }
}
const pfBusy=()=>{const b=$("#pfPrice");if(b)b.style.opacity=PF.busy?.45:1};
const pfSheet=()=>PF.D.sheets.find(s=>s.id===PF.sid);
const pfName=s=>[s.no,s.plans.filter(t=>/PLAN|FLOOR|LEVEL/i.test(t)).slice(0,2).join(", ")||s.title].filter(Boolean).join(" · ")||`Page ${s.page}`;
async function pfOpen(sid){if(PF.stay&&PF.stay.sheet!==sid)PF.stay=null;PF.sid=sid;PF.pts=[];PF.zoom=1;PF.look=null;try{PF.D=await api(`/api/projects/${P.id}/planfix?sheet=${encodeURIComponent(sid)}`)}catch(e){toast(e.message,8000);return}pfPage()}
async function vPlanFix(v){
  if(PF.pid!==P.id) Object.assign(PF,{pid:P.id,sid:null,pts:[],tool:"check",D:null,later:new Set()});
  if(!P.sheets?.length){v.innerHTML=`<div class="panel empty">No sheets read yet. Upload drawings on the Project page and press Read drawings.</div>`;return}
  try{PF.D=await api(`/api/projects/${P.id}/planfix`)}catch(e){v.innerHTML=`<div class="panel empty">${esc(e.message)}</div>`;return}
  const first=PF.D.sheets.find(s=>s.id===PF.sid)||PF.D.sheets.find(s=>s.id===pfAsk()?.sheet)||PF.D.sheets.find(s=>s.used)||PF.D.sheets.find(s=>s.drawing)||PF.D.sheets[0];
  await pfOpen(first.id);
}
function pfPage(){
  const v=$("#view");
  v.innerHTML=`<style>
   .pf{display:grid;grid-template-columns:330px minmax(0,1fr);gap:14px;align-items:start}@media(max-width:900px){.pf{grid-template-columns:minmax(0,1fr)}}.pf>*{min-width:0}
   .pf h3{margin:0 0 6px}.pf .st{padding:12px}.pf .pick{display:flex;gap:8px;align-items:flex-start;padding:5px 4px;border-radius:5px;font-size:13px}.pf .pick.on{background:color-mix(in srgb,var(--accent) 10%,transparent)}
   .pf .pick button{all:unset;cursor:pointer;flex:1;overflow-wrap:anywhere}.pf .pick button:focus-visible{outline:2px solid var(--accent)}.pf .list{max-height:210px;overflow:auto;margin:0 -4px}
   #pfView{position:relative;overflow:auto;height:calc(100vh - 250px);min-height:420px;border:1px solid var(--rule);background:#fff;touch-action:none}#pfSheet{position:relative;transform-origin:0 0}#pfSheet img{position:absolute;display:block;user-select:none;-webkit-user-drag:none}
   #pfSheet svg{position:absolute;inset:0;width:100%;height:100%}.pf .key i{display:inline-block;width:16px;height:5px;margin:0 5px 2px 0}.pf .tools{display:flex;flex-wrap:wrap;gap:6px}</style>
   <div class="panel row between" id="pfPrice" style="margin-bottom:12px"></div>
   <div class="panel" id="pfAsk" style="margin-bottom:12px;padding:12px" aria-live="polite"></div>
   <div class="pf"><aside class="stack" id="pfSide"></aside>
   <div><div class="row between small" style="margin-bottom:6px"><div class="key"><span><i style="background:#cf3420"></i>New, inside</span> &nbsp;<span><i style="background:#1d8a4f"></i>New, outside</span> &nbsp;<span><i style="background:#2f6fd0"></i>Existing, not priced</span> &nbsp;<span><i style="background:#8a96a3"></i>Not priced</span></div>
     <div class="row"><button class="btn ghost" id="pfOut" aria-label="Zoom out">−</button><button class="btn ghost" id="pfFit">Whole sheet</button><button class="btn ghost" id="pfIn" aria-label="Zoom in">+</button></div></div>
     <div id="pfHint" class="small" role="status" style="min-height:38px"></div>
     <div id="pfView" tabindex="0" aria-label="The sheet"><div id="pfSheet"><img id="pfImg" alt=""><img id="pfSharp" alt="" hidden><svg id="pfSvg"></svg></div></div></div></div>`;
  const s=PF.D.sheet, img=$("#pfImg"); img.src=`/api/projects/${P.id}/sheets/${s.id}.png`; img.alt="Sheet "+pfName(pfSheet());
  $("#pfIn").onclick=()=>pfZoom(1.5); $("#pfOut").onclick=()=>pfZoom(1/1.5); $("#pfFit").onclick=()=>{PF.zoom=1;pfSize();pfDraw()};
  pfBind(); pfSize(); pfDraw(); pfToPlan();
}
// the guided check: one question at a time, the one with the most money in it first (app/wallask.py)
const pfKey=q=>q.sheet+q.kind+(q.how||"");
const pfAsk=()=>{const L=(PF.D.ask?.list||[]).filter(q=>!PF.later.has(pfKey(q)));return L.find(q=>pfKey(q)===PF.cur)||L[0]};       // the one begun stays until it is answered
function pfAskDraw(){
  const e=$("#pfAsk"),A=PF.D.ask,q=pfAsk(); if(!e||!A) return; const left=A.list.length, busy=PF.busy?"disabled":"";
  if(PF.stay&&PF.stay.sheet===PF.sid){e.innerHTML=`<div class="row between"><div><b>${PF.stay.as==="old"?"All of them are existing now.":"All of them are new now."}</b><div class="small">Some of them are ${PF.stay.as==="old"?"new":"existing"} after all? Click those on the plan, or hold Shift and drag a box round them.</div></div><button class="btn primary" id="pfOn" ${busy}>Next</button></div>`;
    $("#pfOn").onclick=()=>pfNext(); return}
  const seen=Math.round((A.seen||0)*100), bar=`<div class="small muted">${seen}% of the money in the walls has been looked at${left?` · ${left} ${left===1?"question":"questions"} left`:""}</div>`;
  if(!q){e.innerHTML=`<div class="row between"><div><b>${left?"The rest was put off.":"Nothing more to ask about these walls."}</b> ${left?"":"The walls are done."}${bar}</div>${left?`<button class="btn" id="pfBack">Go through them</button>`:""}</div>`;
    const b=$("#pfBack"); if(b) b.onclick=()=>{PF.later.clear();pfNext()}; return}
  PF.cur=pfKey(q); const s=PF.D.sheets.find(x=>x.id===q.sheet), n=`<b>${esc(pfName(s))}</b>`, m=$0(q.dollars), ft=nf(q.ft||0);
  let say="",B=[];
  if(q.kind==="studs"){say=`This looks like a home, but the drawings do not settle what its studs are, and it is priced with <b>metal studs</b>. Nearly every house has wood ones.`;B=[["wood","They are wood"],["metal","They are metal"]]}
  else if(q.kind==="missing"){say=`Look over ${n} once: does every ${q.remodel?"new ":""}wall have a color on it? ${q.remodel?"On remodels, walls that were not found are often what is still wrong after these questions.":""} Draw the ones without.${q.more&&q.more[0]?` A second look sees about <b>${q.more[1]} ft of wall in ${q.more[0]} place${q.more[0]>1?"s":""}</b> that ${q.more[0]>1?"were":"was"} not read. ${q.more[0]>1?"They are":"It is"} boxed in orange on the plan: draw a wall there if there is one.`:""}`;B=[["whole","Yes, none is missing"],["draw","Draw a missing wall"]]}
  else if(q.kind==="floors"){const pid=esc(P.id), card=x=>`<button class="pfplan" data-flip="${x.id}" ${busy} aria-pressed="${x.used}" title="${x.used?"Priced. Click to leave it out":"Not priced. Click to price it"}" style="border:2px solid ${x.used?"var(--good)":"var(--line,#ccc)"};background:none;padding:3px;margin:0 6px 6px 0;width:128px;cursor:pointer;opacity:${x.used?1:.6};text-align:left"><img src="/api/projects/${pid}/sheets/${x.id}_t.png" alt="" loading="lazy" style="width:120px;height:86px;object-fit:contain;display:block;background:#fff"><span class="small"><b>${x.used?"Priced":x.aside?"Set aside as an older copy":"Not priced"}</b><br>${esc(pfName(x)).slice(0,34)}</span></button>`;
    const can=(q.plans||[]).map(i=>PF.D.sheets.find(x=>x.id===i)).filter(Boolean).concat((PF.D.older||[]).map(x=>({...x,aside:true})));
    say=`<b>Are these the floor plans of the finished house?</b> ${esc(q.what||"")} BidLine prices the walls on the sheets marked Priced. Click a picture to put a sheet in or take it out: one plan for each floor, no existing, framing or roof plans.<div style="display:flex;flex-wrap:wrap;margin-top:6px">${can.map(card).join("")}</div>`;B=[["floors","These are the floor plans"]]}
  else if(q.kind==="scale"&&q.how==="off"){const k=s.ppf/q.dims[0];say=`The scale of ${n} looks wrong. ${q.dims[1]} of ${q.dims[2]} printed dimensions say that every wall is ${k>1?"longer":"shorter"} than it was measured, ${nf(k,2)} times as long.`;B=[["printed","Use the printed dimensions"],["ok","The scale is right"]]}
  else if(q.kind==="scale"&&q.how==="doors"){const I=esc(q.doors[3]);say=`The scale of ${n} looks wrong. At ${esc(s.scale||"this scale")} its ${q.doors[0]} doors measure about ${nf(q.doors[1],1)} ft wide, and a house door is about 2 ft 6 in. At ${I} they would be the usual width.${q.doors[4]?"":" That is no usual scale, so the sheet is probably a reduced or enlarged print: measuring one printed dimension is more exact."}`;B=q.doors[4]?[["doors",`Use ${I}`],["measure","Measure a dimension"],["ok","The scale is right"]]:[["measure","Measure a dimension"],["doors",`Use ${I}`],["ok","The scale is right"]]}
  else if(q.kind==="scale"){say=`No printed dimension could be read to back up the scale of ${n}, and ${m} of walls hang on it. It says ${esc(s.scale||"nothing")}.`;B=[["ok","It is right"],["measure","Measure a dimension"]]}
  else if(q.kind==="old"){say=`${ft} ft of wall on ${n} are taken for existing and are not priced. As new walls they would be about ${m}.`;B=[["right","Yes, all existing"],["new","All of them are new"]]}
  else{const w={outside:"outside wall",inside:"inside wall",apart:"line standing away from the plan"}[q.kind];
    say=`${ft} ft of ${w} on ${n} ${q.kind==="apart"?"are":"are"} priced as new, about <b>${m}</b>.`;B=[["right",q.kind==="apart"?"They are new walls":"Yes, all new"],...(q.remodel?[["old","All of them are existing"]]:[]),["none","None of them are walls"]]}
  if(q.walls||q.ft) if(q.rest>1) B.push(["all","Everything on this floor is right"]);
  e.innerHTML=`<div class="row between" style="gap:12px;align-items:flex-start"><div style="flex:1;min-width:240px"><div class="small muted">Check this next: it can change the price the most</div><div style="font-size:15px;margin:2px 0 4px">${say}</div>${q.walls||q.ft?`<div class="small">Only some are wrong? Click those on the plan first, or hold Shift and drag a box round them. Then answer for the rest.</div>`:""}${bar}</div>
    <div class="row" style="flex-wrap:wrap;gap:6px">${B.map((b,i)=>`<button class="btn ${i?"":"primary"}" data-an="${b[0]}" ${busy}>${b[1]}</button>`).join("")}<button class="btn ghost" id="pfLater" ${busy}>Later</button></div></div>`;
  $("#pfLater").onclick=()=>{PF.later.add(pfKey(q));pfNext()};
  e.querySelectorAll("[data-flip]").forEach(b=>b.onclick=async()=>{const on=new Set(PF.D.sheets.filter(x=>x.used).map(x=>x.id)), i=b.dataset.flip; on.has(i)?on.delete(i):on.add(i);
    if(!on.size){toast("Keep at least one plan in the price.");return}
    PF.flipped=true; await pfCall("PUT","/sheets",{sheets:[...on],asking:true})});
  e.querySelectorAll("[data-an]").forEach(b=>b.onclick=async()=>{const a=b.dataset.an;
    if(a==="measure"){if(PF.sid!==q.sheet) await pfOpen(q.sheet);PF.tool="scale";PF.pts=[];pfDraw();return}
    if(a==="draw"){if(PF.sid!==q.sheet) await pfOpen(q.sheet);PF.tool="wall";PF.pts=[];pfDraw();return}
    const ok=a==="wood"||a==="metal"?await pfCall("PUT","/house",{studs:a}):a==="floors"?await pfCall("PUT","/sheets",{sheets:PF.D.sheets.filter(x=>x.used).map(x=>x.id)}):a==="ok"||a==="printed"||a==="doors"?await pfCall("PUT",`/${q.sheet}/scale`,{[a]:true}):await pfCall("POST",`/${q.sheet}/fix`,{do:"answer",kind:a==="all"?"all":q.kind,as:a==="all"?"right":a});
    if(ok&&(q.kind==="old"?a==="new":a==="old")){PF.stay={sheet:q.sheet,as:a};if(PF.sid!==q.sheet) await pfOpen(q.sheet);else pfDraw()}
    else if(ok) pfNext()});
}
async function pfNext(){PF.stay=null;PF.cur=null;const q=pfAsk();PF.tool="check";PF.pts=[];if(q&&q.sheet!==PF.sid) await pfOpen(q.sheet);else pfDraw()}
const pfK=()=>PF.k*PF.zoom;             // screen dots to a point of the sheet
function pfSize(){const b=$("#pfView"),s=PF.D.sheet;if(!b)return;PF.k=Math.min((b.clientWidth-4)/s.w,(b.clientHeight-4)/s.h);const e=$("#pfSheet");e.style.width=s.w*pfK()+"px";e.style.height=s.h*pfK()+"px";const i=$("#pfImg");i.style.width=e.style.width;i.style.height=e.style.height;pfSharp()}
function pfZoom(f,at){const b=$("#pfView"),r=b.getBoundingClientRect(),x=at?at.clientX-r.left:b.clientWidth/2,y=at?at.clientY-r.top:b.clientHeight/2,k=pfK(),px=(b.scrollLeft+x)/k,py=(b.scrollTop+y)/k;
  PF.zoom=Math.min(14,Math.max(1,PF.zoom*f));pfSize();b.scrollLeft=px*pfK()-x;b.scrollTop=py*pfK()-y;pfDraw()}
function pfToPlan(){            // start on the walls that were read, not on the whole sheet
  const w=PF.D.sheet.walls; if(w.length<4) return; const X=w.flatMap(q=>[q[0],q[2]]),Y=w.flatMap(q=>[q[1],q[3]]),b=$("#pfView");
  const x0=Math.min(...X),x1=Math.max(...X),y0=Math.min(...Y),y1=Math.max(...Y); PF.zoom=Math.min(8,Math.max(1,.86*Math.min(b.clientWidth/((x1-x0)*PF.k),b.clientHeight/((y1-y0)*PF.k))));
  pfSize();b.scrollLeft=(x0+x1)/2*pfK()-b.clientWidth/2;b.scrollTop=(y0+y1)/2*pfK()-b.clientHeight/2;pfDraw()}
function pfSharp(){             // the part in view, drawn sharp from the PDF once the view rests
  clearTimeout(PF.t); const i=$("#pfSharp"); if(!i) return; const pid=P.id,sid=PF.sid;
  PF.t=setTimeout(()=>{const b=$("#pfView");if(!b||PF.zoom<1.3||P?.id!==pid||PF.sid!==sid){if(i)i.hidden=true;return}
    const k=pfK(),s=PF.D.sheet,m=60/k,x0=Math.max(0,b.scrollLeft/k-m),y0=Math.max(0,b.scrollTop/k-m),x1=Math.min(s.w,(b.scrollLeft+b.clientWidth)/k+m),y1=Math.min(s.h,(b.scrollTop+b.clientHeight)/k+m);
    const n=new Image();n.onload=()=>{if(!i.isConnected||PF.sid!==sid||pfK()!==k)return;i.src=n.src;Object.assign(i.style,{left:x0*k+"px",top:y0*k+"px",width:(x1-x0)*k+"px",height:(y1-y0)*k+"px"});i.hidden=false};
    n.src=`/api/projects/${pid}/planfix/${sid}/view.png?x0=${x0.toFixed(1)}&y0=${y0.toFixed(1)}&x1=${x1.toFixed(1)}&y1=${y1.toFixed(1)}&w=${Math.round((x1-x0)*k*Math.min(2,devicePixelRatio||1))}`},220)}
function pfDraw(){
  const D=PF.D,s=D.sheet,c=pfSheet(),svg=$("#pfSvg"); if(!svg||!s) return; const k=pfK(),col={new:"#cf3420",old:"#2f6fd0",off:"#8a96a3",base:"#8a96a3"};
  svg.setAttribute("viewBox",`0 0 ${s.w} ${s.h}`);
  const aq=PF.tool==="check"&&!PF.stay?pfAsk():null, lit=aq&&aq.sheet===PF.sid&&aq.walls?new Set(aq.walls):null;
  let h=s.walls.map((w,i)=>`<line x1="${w[0]}" y1="${w[1]}" x2="${w[2]}" y2="${w[3]}" stroke="${w[5]==="new"&&w[6]?"#1d8a4f":col[w[5]]}" stroke-width="${Math.max(3.5/k,w[4]/12*(s.ppf||0))}" stroke-opacity="${lit?lit.has(i)?.85:.16:.5}"/>`).join("");
  if(lit) for(const [x,y,d] of aq.big||[]) h+=`<text x="${x}" y="${y}" font-size="${12/k}" text-anchor="middle" dominant-baseline="middle" fill="#111" stroke="#fff" stroke-width="${3.5/k}" paint-order="stroke" style="font-weight:600">${$0(d)}</text>`;
  for(const f of s.fix) if(f.do==="outline") h+=`<polygon points="${f.pts.map(q=>q.join(",")).join(" ")}" fill="#1d8a4f" fill-opacity=".05" stroke="#1d8a4f" stroke-width="${1.2/k}"/>`;
  if(["check","wall"].includes(PF.tool)) for(const b of s.more||[]) h+=`<rect x="${b[0]-3}" y="${b[1]-3}" width="${b[2]-b[0]+6}" height="${b[3]-b[1]+6}" fill="#c05800" fill-opacity=".07" stroke="#c05800" stroke-width="${1.6/k}" stroke-dasharray="${6/k} ${4/k}"/>`;
  const L=[...PF.pts,...(PF.look&&PF.pts.length?[PF.look]:[])];
  if(L.length>1) h+=`<polyline points="${L.map(q=>q.join(",")).join(" ")}" fill="none" stroke="#c05800" stroke-width="${2.2/k}"/>`;
  PF.pts.forEach((q,i)=>h+=`<circle cx="${q[0]}" cy="${q[1]}" r="${(i?4:7)/k}" fill="${i?"#c05800":"#fff"}" stroke="#c05800" stroke-width="${2/k}"/>`);
  if(PF.look&&["outline","scale","wall"].includes(PF.tool)) h+=`<circle cx="${PF.look[0]}" cy="${PF.look[1]}" r="${5/k}" fill="none" stroke="#c05800" stroke-width="${1.5/k}"/>`;
  if(PF.box) h+=`<rect x="${Math.min(PF.box[0],PF.box[2])}" y="${Math.min(PF.box[1],PF.box[3])}" width="${Math.abs(PF.box[2]-PF.box[0])}" height="${Math.abs(PF.box[3]-PF.box[1])}" fill="#c05800" fill-opacity=".1" stroke="#c05800" stroke-width="${1.5/k}"/>`;
  svg.innerHTML=h; if(PF.quiet) return; pfAskDraw();
  const d=D.before==null?0:D.total-D.before, bad=(D.surety.why||[]).filter(x=>x.bad), lvl={unsure:["Not sure of this price","var(--bad)"],check:["Check before you use this price","var(--warn)"],steady:["Walls read cleanly","var(--good)"]}[D.surety.level];
  $("#pfPrice").innerHTML=`<div><div class="small muted">Price of the whole takeoff now</div><b style="font-size:22px">${$0(D.total)}</b> ${D.before!=null&&Math.abs(d)>=1?`<span class="small muted">${$0(D.before)} before your changes</span>`:""}</div>
    <div class="small" style="max-width:640px">${lvl?`<b style="color:${lvl[1]}">${lvl[0]}</b>`:""}${bad.length?`<details><summary>${bad.length} ${bad.length===1?"point":"points"} still open</summary><ul style="margin:4px 0 0;padding-left:18px">${bad.map(x=>`<li>${esc(x.what)}</li>`).join("")}</ul></details>`:""}</div><a class="btn" href="#p/${esc(P.id)}/takeoff">Open the takeoff</a>`;
  const T=(k,l)=>`<button class="btn ${PF.tool===k?"primary":"ghost"}" data-pt="${k}" aria-pressed="${PF.tool===k}">${l||PF_TOOLS[k][0]}</button>`, busy=PF.busy?"disabled":"";
  const show=D.sheets.filter(x=>x.drawing||x.scan||x.used||PF.all), rest=D.sheets.length-show.length, side=$("#pfSide"), top=side.querySelector(".list")?.scrollTop||0;
  side.innerHTML=`<div class="panel st"><h3>1. Floor plans to price</h3><div class="small muted">Tick the plan of each floor of the finished house. Leave out existing, framing and roof plans.</div>
     <div class="list">${show.map(x=>`<div class="pick ${x.id===PF.sid?"on":""}"><input type="checkbox" data-pk="${x.id}" ${x.used?"checked":""} ${busy} aria-label="Price ${esc(pfName(x))}"><button data-go="${x.id}"><img src="/api/projects/${esc(P.id)}/sheets/${x.id}_t.png" alt="" loading="lazy" style="width:56px;height:40px;object-fit:contain;float:right;margin-left:6px;background:#fff;border:1px solid var(--line,#ccc)">${esc(pfName(x))}<br><span class="muted small">page ${x.page}${x.scan?" · picture":""}${x.ft?` · ${nf(x.ft)} ft of wall`:""}${x.dollars?` · about ${$0(x.dollars)}`:""}${x.fixes?` · ${x.fixes} fixed`:""}</span></button></div>`).join("")}</div>${rest&&!PF.all?`<a href="#" id="pfAll" class="small">Show ${rest} more pages</a>`:""}</div>
   <div class="panel st"><h3>2. Scale of this sheet</h3><div class="small" style="margin-bottom:6px">${c.ppf?esc(c.scale||`${nf(c.ppf,1)} points to the foot`):"No scale yet."} ${c.scale_ok?`<b style="color:var(--good)">Confirmed</b>`:c.dims?`<b style="color:var(--good)">${c.dims[1]} of ${c.dims[2]} printed dimensions agree</b>`:""}</div>
     <div class="tools">${c.ppf&&!c.scale_ok?`<button class="btn" id="pfOk" ${busy}>It is right</button>`:""}${T("scale")}</div>${PF.tool==="scale"&&PF.pts.length===2?`<form class="row" id="pfDist" style="margin-top:8px"><input id="pfFt" aria-label="What the dimension says" placeholder="12'-6&quot;" style="width:110px"><button class="btn primary">Set scale</button></form>`:""}</div>
   <div class="panel st"><h3>3. Outside walls</h3><div class="tools">${T("outline")}</div>${PF.tool==="outline"?`<label class="small" style="display:block;margin-top:6px"><input type="checkbox" id="pfBase" ${PF.base?"checked":""}> These are foundation walls (concrete or block), so don't price them as wood</label>${PF.pts.length>2?`<button class="btn primary" id="pfEnd" style="margin-top:6px">Finish (${PF.pts.length} corners)</button>`:""}`:""}</div>
   <div class="panel st"><h3>4. Existing or new</h3><div class="tools">${T("new")}${T("old")}${T("none")}</div>
     <div class="small" style="margin-top:8px">Whole sheet: <a href="#" data-every="old">all existing</a> · <a href="#" data-every="new">all new</a>. Then mark the exceptions.</div><div class="tools" style="margin-top:8px">${T("wall")}</div></div>
   <div class="panel st"><h3>5. The house</h3><form class="row" id="pfHouse"><label class="small">Walls are <select id="pfStud">${["wood","metal"].map(x=>`<option value="${x}" ${(D.studs==="both"?"metal":D.studs)===x?"selected":""}>${x} studs</option>`).join("")}</select></label><label class="small">Height, ft <input id="pfHt" value="${+(D.height).toFixed(2)}" style="width:64px"></label><button class="btn" ${busy}>Use</button></form></div>
   <div class="row"><button class="btn" id="pfUndo" ${c.fixes&&!PF.busy?"":"disabled"}>Take back the last fix</button><button class="btn ghost" id="pfReset" ${c.fixes&&!PF.busy?"":"disabled"}>Start this sheet over</button></div>`;
  side.querySelector(".list").scrollTop=top;
  $("#pfHint").innerHTML=!c.ppf&&PF.tool!=="scale"?"<b>This sheet has no scale.</b> Measure a printed dimension first.":`<b>${PF_TOOLS[PF.tool][0]}.</b> ${PF_TOOLS[PF.tool][1]}`;
  $("#pfView").style.cursor=PF.tool==="pan"?"grab":PF.tool==="check"?"pointer":"crosshair";
  side.querySelectorAll("[data-pt]").forEach(b=>b.onclick=()=>{PF.tool=PF.tool===b.dataset.pt?"check":b.dataset.pt;PF.pts=[];PF.look=null;if(PF.tool==="outline")PF.base=c.basement;pfDraw()});
  side.querySelectorAll("[data-go]").forEach(b=>b.onclick=()=>pfOpen(b.dataset.go));
  side.querySelectorAll("[data-pk]").forEach(b=>b.onchange=async()=>{const ids=[...side.querySelectorAll("[data-pk]")].filter(x=>x.checked).map(x=>x.dataset.pk);await pfCall("PUT","/sheets",{sheets:ids});pfOpen(b.dataset.pk)});
  side.querySelectorAll("[data-every]").forEach(a=>a.onclick=e=>{e.preventDefault();pfCall("POST",`/${PF.sid}/fix`,{do:"mark",as:a.dataset.every,all:true})});
  const on=(q,f)=>{const e=$(q);if(e)e.onclick=f};
  on("#pfAll",e=>{e.preventDefault();PF.all=true;pfDraw()}); on("#pfOk",()=>pfCall("PUT",`/${PF.sid}/scale`,{ok:true})); on("#pfEnd",pfFinish);
  on("#pfUndo",()=>pfCall("DELETE",`/${PF.sid}/fix`)); on("#pfReset",()=>pfCall("DELETE",`/${PF.sid}/fix?all=1`));
  const base=$("#pfBase"); if(base) base.onchange=()=>PF.base=base.checked;
  const f=$("#pfDist"); if(f){f.onsubmit=async e=>{e.preventDefault();if(await pfCall("PUT",`/${PF.sid}/scale`,{points:PF.pts,distance:$("#pfFt").value})){PF.pts=[];PF.tool="check";pfDraw();toast("Scale set, and the walls on this sheet measured again.")}};$("#pfFt").focus()}
  $("#pfHouse").onsubmit=e=>{e.preventDefault();pfCall("PUT","/house",{studs:$("#pfStud").value,height:$("#pfHt").value})};
  if(PF.dirty){PF.dirty=false;api("/api/projects/"+P.id).then(p=>{if(P&&P.id===p.id){P=p;header()}}).catch(()=>{})}
}
async function pfFinish(){const pts=PF.pts;if(pts.length<3)return;PF.pts=[];PF.look=null;pfDraw();if(!await pfCall("POST",`/${PF.sid}/fix`,{do:"outline",pts,base:PF.base})){if(!PF.pts.length)PF.pts=pts;pfDraw()}}
function pfSnap(x,y,free){       // to a corner of the walls that were read, else straight on from the last corner
  const s=PF.D.sheet,r=11/pfK(),first=PF.pts[0]; let best=r,at=null;
  if(PF.tool==="outline"&&PF.pts.length>2&&Math.hypot(first[0]-x,first[1]-y)<r*1.3) return first;
  if(free) return [x,y];
  const see=q=>{const d=Math.hypot(q[0]-x,q[1]-y);if(d<best){best=d;at=q}}, near=s.read.filter(w=>Math.min(w[0],w[2])-r*3<x&&Math.max(w[0],w[2])+r*3>x&&Math.min(w[1],w[3])-r*3<y&&Math.max(w[1],w[3])+r*3>y);
  const H=near.filter(w=>Math.abs(w[1]-w[3])<.5),V=near.filter(w=>Math.abs(w[0]-w[2])<.5);
  for(const a of H) for(const b of V) see([b[0],a[1]]); if(at) return at;
  let p=[x,y]; const last=PF.pts[PF.pts.length-1];
  if(last&&PF.tool!=="scale"||last&&PF.tool==="scale"){const dx=Math.abs(x-last[0]),dy=Math.abs(y-last[1]);if(dy<.06*dx)p=[x,last[1]];else if(dx<.06*dy)p=[last[0],y]}
  if(PF.tool!=="scale"){const v=V.find(w=>Math.abs(w[0]-x)<r*.8),h=H.find(w=>Math.abs(w[1]-y)<r*.8);if(v&&p[0]===x)p[0]=v[0];if(h&&p[1]===y)p[1]=h[1]}
  return p}
function pfBind(){
  const b=$("#pfView"); let down=null;
  const at=e=>{const r=$("#pfSheet").getBoundingClientRect(),k=pfK();return [(e.clientX-r.left)/k,(e.clientY-r.top)/k]};
  b.addEventListener("wheel",e=>{e.preventDefault();pfZoom(e.deltaY<0?1.2:1/1.2,e)},{passive:false});
  b.addEventListener("scroll",()=>pfSharp());
  b.addEventListener("pointerdown",e=>{if(e.button===2)return;const q=at(e);down={x:e.clientX,y:e.clientY,sl:b.scrollLeft,st:b.scrollTop,q,box:PF.tool==="check"&&e.shiftKey,pan:PF.tool==="pan"||e.button===1};b.setPointerCapture(e.pointerId)});
  b.addEventListener("pointermove",e=>{
    const q=at(e), far=down&&Math.hypot(e.clientX-down.x,e.clientY-down.y)>5;
    if(down&&(down.pan||far&&!down.box&&!["new","old","none"].includes(PF.tool))){down.moved=down.moved||far;b.scrollLeft=down.sl-(e.clientX-down.x);b.scrollTop=down.st-(e.clientY-down.y);return}
    if(down&&far){PF.box=[...down.q,...q]} else if(["outline","scale","wall"].includes(PF.tool)) PF.look=pfSnap(q[0],q[1],e.altKey); else return;
    PF.quiet=true;pfDraw();PF.quiet=false});
  b.addEventListener("pointerup",async e=>{
    const d=down; down=null; if(!d||d.moved||d.pan) return; const q=at(e);
    if(["new","old","none"].includes(PF.tool)){const box=PF.box;PF.box=null;await pfCall("POST",`/${PF.sid}/fix`,box?{do:"mark",as:PF.tool,box}:{do:"mark",as:PF.tool,at:q});return}
    const c=pfSnap(q[0],q[1],e.altKey);
    if(PF.tool==="outline"&&PF.pts.length>2&&c===PF.pts[0]){pfFinish();return}
    if(PF.tool!=="scale"&&!PF.D.sheet.ppf){toast("Set the scale of this sheet first.");return}
    if(PF.tool==="check"&&d.box&&PF.box){const box=PF.box,a=pfAsk();PF.box=null;await pfCall("POST",`/${PF.sid}/fix`,{do:"flip",box,kind:PF.stay?(PF.stay.as==="old"?"old":"inside"):a&&a.sheet===PF.sid&&a.ft?a.kind:null});return}
    if(PF.tool==="check"){await pfCall("POST",`/${PF.sid}/fix`,{do:"flip",at:q});return}
    if(PF.tool==="scale"&&PF.pts.length===2) PF.pts=[];
    PF.pts.push(c);
    if(PF.tool==="wall"&&PF.pts.length===2){const pts=PF.pts;PF.pts=[];await pfCall("POST",`/${PF.sid}/fix`,{do:"wall",pts,as:"new"});return}
    pfDraw()});
  b.addEventListener("pointercancel",()=>{down=null;PF.box=null});
  b.addEventListener("keydown",e=>{if(e.key==="Escape"){PF.pts=[];PF.look=null;pfDraw()}else if(e.key==="Backspace"&&PF.pts.length){e.preventDefault();PF.pts.pop();pfDraw()}else if(e.key==="Enter"&&PF.tool==="outline")pfFinish()});
}
window.addEventListener("resize",()=>{if(PF.D&&$("#pfView")){pfSize();pfDraw()}});
