/* Correcting the schedules on the sheet itself (app/schedfix.py): draw a box round a table that was missed or misread, say what it lists and
   which column holds the marks, and fix, add or remove rows beside the picture. Opened from the Schedules page; uses the helpers of index.html. */
"use strict";
const SF={pid:null,sid:null,at:null,D:null,box:null,busy:0,zoom:1,tool:"box",kind:"",last:Promise.resolve(),wait:null,rows:{}};
const sfUrl=x=>`/api/projects/${SF.pid}/schedules${x||""}`;
const sfTable=()=>SF.D?.tables.find(t=>t.id===SF.at);
const sfOn=()=>P?.id===SF.pid&&parse().tab==="schedules"&&!!$("#sfView");
async function sfOpen(sheets,sid,at,done,box,kind){
  Object.assign(SF,{pid:P.id,sheets,sid,at:at||null,done,zoom:1,tool:"box",box:null,rows:{}});
  try{SF.D=await api(sfUrl("/sheet/"+encodeURIComponent(sid)))}catch(e){toast(e.message,8000);return}
  sfPage(); const t=sfTable(); if(t) sfTo(t.bbox); else if(box){SF.box=[...box];SF.kind=kind||"";sfTo(box);sfForm()}
}
/* one after the other: a change made while the last one is still being priced is not lost */
function sfSend(method,body,say){
  const pid=SF.pid, go=SF.last.then(async()=>{
    SF.busy++;sfBusy(); const slow=setTimeout(()=>toast("Counting the marks on the plans and working out the prices. The first change takes longest.",9000),2500);
    try{const n=await api(sfUrl("/table"),{method,body:JSON.stringify(body())});if(SF.pid!==pid||n.id!==SF.sid)return false;SF.D=n;SF.at=n.at;SF.dirty=true;SF.total=n.total;if(say)toast(say(n),5000);return true}
    catch(e){toast(e.message,9000);return false}
    finally{clearTimeout(slow);SF.busy--;if(sfOn()){sfDraw();sfForm()}}
  });
  SF.last=go.catch(()=>false); return go;
}
const sfBusy=()=>{const b=$("#sfSay");if(b)b.textContent=SF.busy?"Saving and pricing…":SF.total!=null?`The estimate is now ${$0(SF.total)}.`:""};
/* cells typed one after the other go in one change */
function sfType(n,k,v){
  (SF.rows[n]=SF.rows[n]||{n})[k]=v; clearTimeout(SF.wait); SF.wait=setTimeout(sfFlush,700);
}
function sfFlush(){
  clearTimeout(SF.wait); const rows=Object.values(SF.rows); SF.rows={}; if(!rows.length) return SF.last;
  const id=SF.at; return sfSend("PUT",()=>({id:SF.moved?.[id]||id,sid:SF.sid,rows})).then(ok=>{if(ok)(SF.moved=SF.moved||{})[id]=SF.at;return ok});
}
async function sfDo(body,say){await sfFlush();const id=SF.at;return sfSend("PUT",()=>({id,sid:SF.sid,...body}),say)}
async function sfLeave(){await sfFlush();await SF.last;if(SF.dirty){SF.dirty=false;try{P=await api("/api/projects/"+SF.pid);header()}catch(e){}}SF.done()}
function sfPage(){
  const v=$("#view"), s=SF.D;
  v.innerHTML=`<style>#sfView{position:relative;overflow:auto;height:min(52vh,560px);min-height:300px;border:1px solid var(--rule);background:#fff;touch-action:none}#sfSheet{position:relative}#sfSheet img{position:absolute;display:block;user-select:none;-webkit-user-drag:none}
    #sfSheet svg{position:absolute;inset:0;width:100%;height:100%}#sfGrid input{width:100%;min-width:60px;box-sizing:border-box}#sfGrid td{vertical-align:top;padding:4px 6px}#sfGrid tr.at td{background:color-mix(in srgb,var(--accent) 9%,transparent)}</style>
    <div class="row between" style="margin-bottom:8px"><div class="row"><button class="btn" id="sfBack">Back to the schedules</button><h2 style="margin:0">Correct a schedule</h2></div><span id="sfSay" class="small muted" role="status"></span></div>
    <div class="row between small" style="margin-bottom:6px"><div class="row"><label>Sheet <select id="sfSid" style="max-width:340px">${SF.sheets.map(x=>`<option value="${esc(x.id)}" ${x.id===SF.sid?"selected":""}>${esc([x.no||"page "+x.page,x.title].filter(Boolean).join(" · "))}${x.tables?` (${x.tables} table${x.tables===1?"":"s"})`:""}</option>`).join("")}</select></label>
      <button class="btn small" data-tool="box">Draw a box round a table</button><button class="btn small" data-tool="pan">Move the sheet</button></div>
      <div class="row"><button class="btn small ghost" id="sfOut" aria-label="Zoom out">−</button><button class="btn small ghost" id="sfFit">Whole sheet</button><button class="btn small ghost" id="sfIn" aria-label="Zoom in">+</button></div></div>
    <div id="sfView" tabindex="0" aria-label="The sheet"><div id="sfSheet"><img id="sfImg" alt="The sheet"><img id="sfSharp" alt="" hidden><svg id="sfSvg"></svg></div></div>
    <div id="sfForm" style="margin-top:12px"></div>`;
  $("#sfImg").src=`/api/projects/${SF.pid}/sheets/${s.id}.png`;
  $("#sfBack").onclick=sfLeave; $("#sfSid").onchange=async e=>{const sid=e.target.value;await sfFlush();await SF.last;sfOpen(SF.sheets,sid,null,SF.done)};
  $("#sfIn").onclick=()=>sfZoom(1.5); $("#sfOut").onclick=()=>sfZoom(1/1.5); $("#sfFit").onclick=()=>{SF.zoom=1;sfSize();sfDraw()};
  $("#view").querySelectorAll("[data-tool]").forEach(b=>b.onclick=()=>{SF.tool=b.dataset.tool;sfTools()});
  sfTools(); sfBind(); sfSize(); sfDraw(); sfForm();
}
function sfTools(){$("#view").querySelectorAll("[data-tool]").forEach(b=>{const on=b.dataset.tool===SF.tool;b.classList.toggle("primary",on);b.setAttribute("aria-pressed",on)});$("#sfView").style.cursor=SF.tool==="pan"?"grab":"crosshair"}
const sfK=()=>SF.k*SF.zoom;          // screen dots to a point of the sheet
function sfSize(){const b=$("#sfView"),s=SF.D;if(!b)return;SF.k=Math.min((b.clientWidth-4)/s.w,(b.clientHeight-4)/s.h);const e=$("#sfSheet"),i=$("#sfImg");e.style.width=i.style.width=s.w*sfK()+"px";e.style.height=i.style.height=s.h*sfK()+"px";sfSharp()}
function sfZoom(f,at){const b=$("#sfView"),r=b.getBoundingClientRect(),x=at?at.clientX-r.left:b.clientWidth/2,y=at?at.clientY-r.top:b.clientHeight/2,k=sfK(),px=(b.scrollLeft+x)/k,py=(b.scrollTop+y)/k;
  SF.zoom=Math.min(14,Math.max(1,SF.zoom*f));sfSize();b.scrollLeft=px*sfK()-x;b.scrollTop=py*sfK()-y;sfDraw()}
function sfTo(q){const b=$("#sfView");SF.zoom=Math.min(10,Math.max(1,.92*Math.min(b.clientWidth/((q[2]-q[0])*SF.k||1),b.clientHeight/((q[3]-q[1])*SF.k||1))));sfSize();b.scrollLeft=(q[0]+q[2])/2*sfK()-b.clientWidth/2;b.scrollTop=(q[1]+q[3])/2*sfK()-b.clientHeight/2;sfDraw()}
function sfSharp(){             // the part in view, drawn sharp from the PDF once the view rests
  clearTimeout(SF.t);const i=$("#sfSharp"),sid=SF.sid;if(!i)return;
  SF.t=setTimeout(()=>{const b=$("#sfView");if(!b||SF.zoom<1.3||SF.sid!==sid){i.hidden=true;return}
    const k=sfK(),s=SF.D,m=60/k,x0=Math.max(0,b.scrollLeft/k-m),y0=Math.max(0,b.scrollTop/k-m),x1=Math.min(s.w,(b.scrollLeft+b.clientWidth)/k+m),y1=Math.min(s.h,(b.scrollTop+b.clientHeight)/k+m);
    const n=new Image();n.onload=()=>{if(!i.isConnected||SF.sid!==sid||sfK()!==k)return;i.src=n.src;Object.assign(i.style,{left:x0*k+"px",top:y0*k+"px",width:(x1-x0)*k+"px",height:(y1-y0)*k+"px"});i.hidden=false};
    n.src=`/api/projects/${SF.pid}/planfix/${sid}/view.png?x0=${x0.toFixed(1)}&y0=${y0.toFixed(1)}&x1=${x1.toFixed(1)}&y1=${y1.toFixed(1)}&w=${Math.round((x1-x0)*k*Math.min(2,devicePixelRatio||1))}`},220)}
function sfDraw(){
  const s=SF.D,g=$("#sfSvg");if(!g)return;const k=sfK();g.setAttribute("viewBox",`0 0 ${s.w} ${s.h}`);
  const r=(b,c,w,f,x)=>`<rect x="${Math.min(b[0],b[2])}" y="${Math.min(b[1],b[3])}" width="${Math.abs(b[2]-b[0])}" height="${Math.abs(b[3]-b[1])}" fill="${c}" fill-opacity="${f}" stroke="${c}" stroke-width="${w/k}" ${x||""}/>`;
  let h=s.tables.map(t=>r(t.bbox,t.id===SF.at?"#c05800":"#1d8a4f",t.id===SF.at?2.5:1.5,t.id===SF.at?0:.05)).join("")+s.off.map(t=>r(t.bbox,"#8a96a3",1.2,.03,`stroke-dasharray="${5/k}"`)).join("");
  const t=sfTable();if(t&&SF.row!=null&&t.rows[SF.row]){const a=t.rows[SF.row].at;if(a[1]-a[0]<.9*(t.bbox[3]-t.bbox[1])||t.rows.length===1)h+=r([t.bbox[0],a[0],t.bbox[2],a[1]],"#c05800",0,.16)}
  if(SF.box)h+=r(SF.box,"#c05800",1.8,.1); g.innerHTML=h; sfBusy();
}
function sfForm(){
  const e=$("#sfForm");if(!e)return;
  const f=document.activeElement?.closest?.("#sfGrid input");      // what is being typed while an earlier change is saved stays as it is
  if(f&&!SF.focus) SF.focus=[+f.closest("tr").dataset.n,f.dataset.k,f.value,f.selectionStart];
  SF.redo=true;sfFill(e);SF.redo=false;
}
function sfFill(e){
  const D=SF.D,t=sfTable(),K=(sel,first)=>`${first?`<option value="">${first}</option>`:""}${Object.entries(D.kinds).map(([k,l])=>`<option value="${k}" ${k===sel?"selected":""}>${esc(l)}</option>`).join("")}`;
  if(SF.box&&!SF.drag){
    e.innerHTML=`<div class="panel row" style="flex-wrap:wrap"><b>Read the table in this box.</b><label class="small">It lists <select id="sfKind">${K(SF.kind,"what its title says")}</select></label><button class="btn primary" id="sfRead" ${SF.busy?"disabled":""}>Read it</button><button class="btn ghost" id="sfEmpty">Type the rows myself</button><button class="btn ghost" id="sfNo">Cancel</button></div>`;
    $("#sfKind").onchange=x=>SF.kind=x.target.value;
    const go=empty=>{const box=SF.box,kind=$("#sfKind").value;if(empty&&!kind){toast("Pick what the table lists first.");$("#sfKind").focus();return}
      SF.last=SF.last.then(()=>{});sfFlush();$("#sfRead").disabled=true;$("#sfRead").textContent="Reading…";
      sfSend("POST",()=>({sid:SF.sid,box,kind,empty}),n=>{const q=n.tables.find(x=>x.id===n.at);return empty?"Type the rows below.":`${q.rows.length} row${q.rows.length===1?"":"s"} read. Check them against the sheet.`}).then(ok=>{if(ok){SF.box=null;SF.kind="";SF.row=null;if(sfOn()){sfDraw();sfForm();if(empty)sfAddRow()}}})};
    $("#sfRead").onclick=()=>go(false); $("#sfEmpty").onclick=()=>go(true); $("#sfNo").onclick=()=>{SF.box=null;sfDraw();sfForm()}; return}
  if(!t){
    e.innerHTML=`<div class="panel"><b>${D.tables.length?`${D.tables.length} table${D.tables.length===1?" was":"s were"} read on this sheet, outlined in green.`:"No table was read on this sheet."}</b> Drag a box round a table that was missed, with its title and headings${D.tables.length?", or click a green one to correct it":""}.${D.off.map(x=>`<div class="small" style="margin-top:6px">${esc(x.title||"A table")} was taken off the list. <button class="btn ghost small" data-un="${esc(x.id)}">Put it back</button></div>`).join("")}</div>`;
    e.querySelectorAll("[data-un]").forEach(b=>b.onclick=()=>{SF.at=b.dataset.un;sfDo({back:true})}); return}
  const S=D.shapes[t.kind]||[], fin=t.kind==="finish", H={w:"Width",h:"Height",room:"Room",floor:"Floor",base:"Base",walls:"Walls",ceiling:"Ceiling"};
  const col=(k,l)=>t.columns.length?`<label class="small">${l} <select data-col="${k}" style="max-width:190px"><option value="">none</option>${t.columns.map((c,i)=>`<option value="${i}" ${t.cols[k]===i?"selected":""}>${esc(c||"column "+(i+1))}</option>`).join("")}</select></label>`:"";
  const inp=(r,k,v,l,w)=>`<td${w?` style="width:${w}px"`:""}><input data-k="${k}" value="${esc(v??"")}" aria-label="${l} of row ${r.n+1}" ${k==="qty"?`inputmode="numeric" placeholder="${r.tags?r.tags+" on plans":"count"}"`:""}></td>`;
  e.innerHTML=`<div class="panel"><div class="row between" style="flex-wrap:wrap"><div class="row" style="flex-wrap:wrap"><label class="small">Title <input id="sfTitle" value="${esc(t.title)}" style="width:260px"></label><label class="small">It lists <select id="sfType">${K(t.kind)}</select></label>${fin?"":col("mark","Marks are in")+col("desc","Descriptions in")+col("qty","Quantities in")}</div>
      <div class="row">${t.fixed?`<button class="btn small" id="sfUndo">Take back the last change</button>${t.steps?`<button class="btn small ghost" id="sfAll">Back to what was read</button>`:""}`:""}<button class="btn small ghost" id="sfGone">Not a schedule</button></div></div>
    ${t.repeat_of?`<div class="small muted" style="margin-top:6px">The same as on ${esc(t.repeat_of)}, so it is not counted again.</div>`:""}
    <div class="tw" style="max-height:48vh;margin-top:8px"><table class="t" id="sfGrid"><thead><tr><th style="width:110px">Mark</th>${fin?"":"<th>Description</th>"}${S.map(k=>`<th>${H[k]}</th>`).join("")}${fin?"":`<th class="n" style="width:90px">Quantity</th>`}<th></th></tr></thead>
      <tbody>${t.rows.map(r=>`<tr data-n="${r.n}">${inp(r,"mark",r.mark,"Mark",110)}${fin?"":inp(r,"desc",r.desc,"Description")}${S.map(k=>inp(r,k,r[k],H[k])).join("")}${fin?"":inp(r,"qty",r.qty,"Quantity",90)}<td style="white-space:nowrap"><button class="btn ghost small" data-del aria-label="Remove row ${r.n+1}">Remove</button>${r.typed?` <span class="chip c-high">yours</span>`:r.flags.length?` <span class="chip" title="${esc(r.flags.join(" "))}">check</span>`:""}</td></tr>`).join("")}</tbody></table></div>
    <div class="row between" style="margin-top:8px"><button class="btn small" id="sfAdd">Add a row</button><span class="small muted">${fin?"":"Leave a quantity empty and the marks are counted on the plans."}</span></div></div>`;
  $("#sfTitle").onchange=x=>sfDo({title:x.target.value}); $("#sfType").onchange=x=>sfDo({kind:x.target.value});
  e.querySelectorAll("[data-col]").forEach(c=>c.onchange=()=>sfDo({cols:{[c.dataset.col]:c.value===""?"":+c.value}}));
  const on=(q,f)=>{const b=$(q);if(b)b.onclick=f};
  on("#sfUndo",()=>sfDo({back:true})); on("#sfAll",()=>sfDo({back:"all"})); on("#sfGone",()=>sfDo({gone:true},()=>"Taken off the list. It is not counted any more.")); on("#sfAdd",sfAddRow);
  e.querySelectorAll("tr[data-n]").forEach(tr=>{const n=+tr.dataset.n;
    tr.addEventListener("focusin",()=>{SF.row=n;e.querySelectorAll("tr.at").forEach(x=>x.classList.remove("at"));tr.classList.add("at");sfDraw()});
    tr.querySelectorAll("input").forEach(i=>{const k=i.dataset.k,wait=SF.rows[n]?.[k];if(wait!==undefined)i.value=wait;
      i.onblur=()=>{if(!SF.redo&&i.isConnected&&i.value!==(SF.rows[n]?.[k]??i.defaultValue))sfType(n,k,i.value)};
      i.onkeydown=x=>{if(x.key==="Enter"){x.preventDefault();const o=e.querySelector(`tr[data-n="${n+(x.shiftKey?-1:1)}"] [data-k="${k}"]`);if(o){o.focus();o.select()}else i.blur()}}});
    tr.querySelector("[data-del]").onclick=()=>{sfType(n,"gone",true);tr.style.display="none";sfFlush()}});
  if(SF.focus){const [n,k,v,at]=SF.focus;SF.focus=null;const i=e.querySelector(`tr[data-n="${n}"] [data-k="${k}"]`);if(i){if(v!==undefined)i.value=v;i.focus({preventScroll:v!==undefined});if(at!=null)try{i.setSelectionRange(at,at)}catch(x){}}}
}
function sfAddRow(){sfDo({add:[{}]}).then(ok=>{if(ok&&sfOn()){const t=sfTable();if(t){SF.focus=[t.rows.length-1,"mark"];sfForm()}}})}
function sfBind(){
  const b=$("#sfView");let down=null;
  const at=e=>{const r=$("#sfSheet").getBoundingClientRect(),k=sfK();return [(e.clientX-r.left)/k,(e.clientY-r.top)/k]};
  b.addEventListener("wheel",e=>{e.preventDefault();sfZoom(e.deltaY<0?1.2:1/1.2,e)},{passive:false});
  b.addEventListener("scroll",()=>sfSharp());
  b.addEventListener("pointerdown",e=>{if(e.button===2)return;down={x:e.clientX,y:e.clientY,sl:b.scrollLeft,st:b.scrollTop,q:at(e),pan:SF.tool==="pan"||e.button===1};b.setPointerCapture(e.pointerId)});
  b.addEventListener("pointermove",e=>{if(!down)return;const far=Math.hypot(e.clientX-down.x,e.clientY-down.y)>5;
    if(down.pan){down.moved=down.moved||far;b.scrollLeft=down.sl-(e.clientX-down.x);b.scrollTop=down.st-(e.clientY-down.y)}else if(far||SF.drag){SF.drag=true;SF.box=[...down.q,...at(e)];sfDraw()}});
  b.addEventListener("pointerup",async e=>{const d=down,q=at(e);down=null;if(!d||d.moved)return;
    if(SF.drag){SF.drag=false;const x=SF.box;SF.box=[Math.min(x[0],x[2]),Math.min(x[1],x[3]),Math.max(x[0],x[2]),Math.max(x[1],x[3])];await sfFlush();SF.at=null;sfDraw();sfForm();return}
    const hit=SF.D.tables.find(t=>t.bbox[0]<q[0]&&q[0]<t.bbox[2]&&t.bbox[1]<q[1]&&q[1]<t.bbox[3]); await sfFlush(); SF.box=null; SF.row=null; SF.at=hit?hit.id:null; if(hit)sfTo(hit.bbox);sfDraw();sfForm()});
  b.addEventListener("pointercancel",()=>{down=null;SF.drag=false;SF.box=null;sfDraw()});
  b.addEventListener("keydown",e=>{if(e.key==="Escape"){SF.box=null;SF.drag=false;sfDraw();sfForm()}});
}
window.addEventListener("resize",()=>{if(SF.D&&$("#sfView")){sfSize();sfDraw()}});
