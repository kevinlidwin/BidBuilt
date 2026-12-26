/* Wall quotes priced with your own rates (app/wallquote.py). Uses the helpers of index.html.
   #wallrates               the sets of rates read from your own quote workbooks
   #p/<project>/wallquote   a wall quote on a project, priced with one of them */
"use strict";
const WQ={checks:null,saving:null};
const wqN=(v,d=2)=>(+v||0).toLocaleString("en-US",{maximumFractionDigits:d});
const wqIn=(path,v,w,label)=>`<input class="wq" data-p="${path}" value="${esc(v)}" aria-label="${esc(label)}" ${typeof v==="number"?'inputmode="decimal"':""} style="width:${w};padding:5px 7px;border:1px solid var(--rule);border-radius:6px;background:var(--sheet);${typeof v==="number"?"text-align:right":""}">`;
/* a table of editable rows. cols: [key, heading, width]; calc: text of a last column */
function wqTable(path,rows,cols,blank,calc,head){
  return `<div class="tw" style="max-height:none"><table class="t"><thead><tr>${cols.map(c=>`<th class="${typeof blank[c[0]]==="number"?"n":""}">${c[1]}</th>`).join("")}${calc?`<th class="n">${head}</th>`:""}<th></th></tr></thead><tbody>
    ${rows.map((x,i)=>`<tr>${cols.map(c=>`<td class="${typeof blank[c[0]]==="number"?"n":""}">${c[3]?`<select class="wq" data-p="${path}.${i}.${c[0]}" aria-label="${c[1]}">${c[3].map(([k,l])=>`<option value="${k}" ${k===x[c[0]]?"selected":""}>${l}</option>`).join("")}</select>`:wqIn(`${path}.${i}.${c[0]}`,x[c[0]]??"",c[2],`${c[1]}, row ${i+1}`)}</td>`).join("")}${calc?`<td class="n">${calc(x)}</td>`:""}<td><button class="btn ghost" data-wqdel="${path}.${i}" aria-label="Remove row ${i+1}">×</button></td></tr>`).join("")}</tbody></table></div>
    <button class="btn ghost" data-wqadd="${path}" data-blank="${esc(JSON.stringify(blank))}">Add a line</button>`;
}
const wqAt=(o,path)=>path.split(".").reduce((a,k)=>a[k],o);
function wqBind(v,obj,save){
  const put1=(path,val)=>{const k=path.split("."),last=k.pop(),t=k.length?wqAt(obj,k.join(".")):obj;t[last]=val};
  v.querySelectorAll(".wq").forEach(el=>el.onchange=()=>{
    let val=el.value; const old=wqAt(obj,el.dataset.p);
    if(typeof old==="number"){val=parseFloat(String(val).replace(/[$,%\s]/g,""));if(!Number.isFinite(val)||val<0){el.value=old;toast("Enter a number of zero or more.");return}}
    put1(el.dataset.p,val); save();
  });
  v.querySelectorAll("[data-wqdel]").forEach(b=>b.onclick=()=>{const k=b.dataset.wqdel.split("."),i=k.pop();wqAt(obj,k.join(".")).splice(+i,1);save()});
  v.querySelectorAll("[data-wqadd]").forEach(b=>b.onclick=()=>{wqAt(obj,b.dataset.wqadd).push(JSON.parse(b.dataset.blank));save()});
  v.querySelectorAll("[data-wqlist]").forEach(t=>t.onchange=()=>{put1(t.dataset.wqlist,t.value.split(/\n\s*\n/).map(x=>x.trim()).filter(Boolean));save()});
}
const wqRate=c=>c.wage*(1+(c.wc+c.tax)/100)+c.fringe;
const wqWages=o=>wqTable("classes",o.classes,[["name","Class","120px",[["Journeyman","Journeyman"],["Foreman","Foreman"]]],["wage","Wage $/h","90px"],["fringe","Fringe $/h","90px"],["wc","Workers' comp %","80px"],["tax","Payroll tax %","80px"]],{name:"Journeyman",wage:0,fringe:0,wc:0,tax:0},c=>$2(wqRate(c)),"Costs per hour");
const wqMarkups=o=>`<div class="row" style="gap:16px">${[["cont","Contingency %"],["overhead","Overhead %"],["profit","Profit %"]].map(([k,l])=>`<label class="small">${l}<br>${wqIn("markups."+k,o.markups[k]??0,"90px",l)}</label>`).join("")}</div><p class="small muted">Each is a percent of cost, and the three are added together.</p>`;
const wqWords=o=>[["notes","Notes under the price",5],["terms","Terms and conditions",16]].map(([k,l,n])=>`<div class="field"><label for="wq-${k}">${l}</label><textarea id="wq-${k}" data-wqlist="${k}" rows="${n}">${esc((o[k]||[]).join("\n\n"))}</textarea></div>`).join("")+`<p class="small muted">Leave an empty line between one term and the next; BidLine numbers them. {company}, {customer} and {address} are filled in from the company profile and each project.</p>`;
const wqCrew=(path,o)=>`<h4>Crew</h4>${wqTable(path+".crew",o.crew,[["phase","Stage","170px"],["days","Days","70px"],["Foreman","Foremen","70px"],["Journeyman","Journeymen","70px"]],{phase:"",days:0,Foreman:0,Journeyman:0},x=>wqN(x.days*8*(x.Foreman+x.Journeyman)),"Hours")}
  <h4>Equipment</h4>${wqTable(path+".equip",o.equip,[["scope","Activity","210px"],["desc","Equipment","230px"],["n","How many","70px"],["months","Months","70px"],["price","$ a month","90px"]],{scope:"",desc:"",n:1,months:0,price:0},x=>$2(x.n*x.months*x.price),"Cost")}
  <h4>Other charges</h4>${wqTable(path+".other",o.other,[["desc","Charge","320px"],["amount","Amount $","110px"]],{desc:"",amount:0})}
  <details><summary>Share of the crew's time by activity</summary><p class="small muted">These hours only split the crew's cost between activities. They don't change the price.</p>${wqTable(path+".activities",o.activities,[["scope","Activity","320px"],["hours","Hours","90px"]],{scope:"",hours:0})}</details>`;
const wqTwice=(b,fn)=>b.onclick=async()=>{if(!b.dataset.armed){b.dataset.armed=1;b.textContent="Click again to delete";return}try{await fn()}catch(e){toast(e.message,8000)}};

/* ---------- the sets of rates ---------- */
async function vWallRates(v,r){
  const S=await api("/api/wallrates"), s=S.find(x=>x.id===(r||parse()).sub?.[0])||S.find(x=>x.id===WQ.open)||S[0], ck=WQ.checks;
  v.innerHTML=`<div class="stack"><div class="panel"><h2 style="margin-top:0">Rates from your own quotes</h2>
    <p class="muted" style="max-width:75ch">Choose a quote you made in Excel. BidLine reads its material prices, wages, crew schedule, equipment, markups, notes and terms into a set you can edit. The set stays on this computer, your workbook is not changed, and no project uses it until you start a wall quote with it.</p>
    <input type="file" id="wqFile" accept=".xlsx,.xlsm" hidden><button class="btn primary" id="wqPick">Read a quote workbook</button>
    <p class="small muted" style="margin-bottom:0">It reads block wall quotes laid out with a sheet for each wall: materials, labor, equipment, other charges, a wage build-up and a crew schedule. Prices are read as the workbook has them, so check their dates.</p></div>
   ${ck?`<div class="panel"><h3 style="margin-top:0">Read: ${esc(ck.name)}</h3><p>Priced again from what was read, the workbook comes to <b>${$2(ck.total)}</b>. If that is not the total in your workbook, don't use this set until you find out why.</p>${ck.list.length?`<h4>Things to check in the workbook</h4><ul>${ck.list.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`:""}</div>`:""}
   ${S.length>1?`<div class="row">${S.map(x=>`<button class="btn ${x.id===s.id?"primary":""}" data-open="${x.id}">${esc(x.name)}</button>`).join("")}</div>`:""}
   ${s?`<div class="panel" id="wqSet"><div class="row between"><div class="field" style="flex:1;max-width:460px"><label for="wqName">Name of this set</label><input id="wqName" class="wq" data-p="name" value="${esc(s.name)}"></div><span class="small muted">Read ${esc(s.added)} <button class="btn ghost" id="wqDel">Delete</button></span></div>
     <h3>Materials</h3><p class="small muted">The amount per SF of wall face, per LF of wall, or once per wall sizes a new wall. Check any amount that came from a wall of a different height.</p>
     ${wqTable("materials",s.materials,[["scope","Activity","200px"],["desc","Material","190px"],["per","Amount","90px"],["by","For each","80px",[["SF","SF of face"],["LF","LF of wall"],["LS","wall"]]],["unit","Unit","60px"],["price","Price $","90px"],["lab","Labor $ each","80px"]],{scope:"",desc:"",spec:"",unit:"EA",price:0,lab:0,by:"SF",per:0})}
     <h3>Wages</h3>${wqWages(s)}<h3>Markups</h3>${wqMarkups(s)}
     <h3>Crew setups</h3><p class="small muted">A new wall takes the setup nearest to its size. Its longest stage grows with the wall, at the SF a day below. These come from quotes, not from finished jobs.</p>
     ${s.crews.map((c,i)=>`<details ${i?"":"open"}><summary><b>${esc(c.name)}</b>, ${wqN(c.sf,0)} SF</summary><label class="small">SF a day in the longest stage<br>${wqIn(`crews.${i}.sf_day`,c.sf_day,"100px","SF a day")}</label>${wqCrew("crews."+i,c)}</details>`).join("")}
     <h3>Proposal wording</h3>${wqWords(s)}</div>`:`<div class="panel empty">No rates yet.</div>`}</div>`;
  $("#wqPick").onclick=()=>$("#wqFile").click();
  $("#wqFile").onchange=async e=>{const f=e.target.files[0];if(!f)return;const fd=new FormData();fd.append("file",f);
    try{const d=await post("/api/wallrates",fd);WQ.open=d.set.id;WQ.checks={name:d.set.name,total:d.total,list:d.checks};route()}catch(err){toast(err.message,9000)}};
  v.querySelectorAll("[data-open]").forEach(b=>b.onclick=()=>{WQ.open=b.dataset.open;WQ.checks=null;route()});
  if(!s) return;
  wqBind($("#wqSet"),s,async()=>{try{await put(`/api/wallrates/${s.id}`,s);WQ.open=s.id;wqKeep(()=>vWallRates(v,r))}catch(e){toast(e.message,8000)}});
  wqTwice($("#wqDel"),async()=>{await api(`/api/wallrates/${s.id}`,{method:"DELETE"});WQ.open=WQ.checks=null;route()});
}
/* redraw without losing the open sections, the scroll or the field that has the cursor */
async function wqKeep(draw){
  const open=[...document.querySelectorAll("#view details")].map(d=>d.open), y=scrollY, at=document.activeElement?.dataset?.p;
  await draw();
  document.querySelectorAll("#view details").forEach((d,i)=>{if(i in open)d.open=open[i]});
  scrollTo(0,y); if(at) document.querySelector(`#view [data-p="${CSS.escape(at)}"]`)?.focus({preventScroll:true});
}

/* ---------- a wall quote on a project ---------- */
async function vWallQuote(v){
  const url=`/api/projects/${P.id}/wallquote`, D=await api(url), q=D.quote, R=D.result;
  if(!q){
    if(!D.sets.length){v.innerHTML=`<div class="panel"><h2 style="margin-top:0">Price walls with your own rates</h2><p>First read one of your own quote workbooks. BidLine takes the rates, crews, markups and terms from it.</p><a class="btn primary" href="#wallrates">Read a quote workbook</a></div>`;return}
    const start=D.read.filter(w=>w.lf), W=start.length?start:[{name:"Retaining Wall 1",sf:0,lf:0}];
    const draw=()=>{v.innerHTML=`<div class="panel"><h2 style="margin-top:0">Price walls with your own rates</h2><div class="field" style="max-width:460px"><label for="wqSetSel">Rates</label><select id="wqSetSel">${D.sets.map(s=>`<option value="${s.id}">${esc(s.name)}</option>`).join("")}</select></div>
      <h3>Walls</h3>${start.length?`<p class="small muted">${D.drawn?"From the building model: length, and the whole face with the courses in the ground.":"Read from the drawings: length, and length times average exposed height. Buried courses are not in it, so check each wall."}</p>`:""}${wqTable("w",W,[["name","Wall","220px"],["sf","Face area, SF","110px"],["lf","Length, LF","110px"]],{name:"",sf:0,lf:0})}
      <div class="row" style="margin-top:12px"><button class="btn primary" id="wqGo">Price these walls</button><button class="btn" id="wqSame">Use the walls of the workbook</button></div></div>`;
      wqBind(v,{w:W},()=>wqKeep(async()=>draw()));
      const go=async b=>{try{await post(url,{set:$("#wqSetSel").value,...b});route()}catch(e){toast(e.message,8000)}};
      $("#wqGo").onclick=()=>go({walls:W}); $("#wqSame").onclick=()=>go({mode:"quote"});};
    return draw();
  }
  v.innerHTML=`<div class="stack"><div class="panel"><div class="row between"><div><h2 style="margin:0">${$2(R.price)}</h2><span class="muted">${wqN(R.hours,0)} crew hours. Rates from ${esc(q.set)}.</span></div>
     <div class="row"><a class="btn" href="${url}.pdf" target="_blank">See the quote as a PDF</a><button class="btn ghost" id="wqDrop">Delete</button></div></div>
     <label class="row" style="margin:12px 0;gap:8px"><input type="checkbox" id="wqUse" ${q.use?"checked":""}><span>Use this price and these terms for the project's proposal, invoices and client files. When it is off, the project keeps the price of its own estimate.</span></label>
     <div class="tw" style="max-height:none"><table class="t"><thead><tr><th>Wall</th><th class="n">SF</th><th class="n">Material</th><th class="n">Labor</th><th class="n">Equipment</th><th class="n">Other</th><th class="n">Cost</th><th class="n">Price</th><th class="n">Price per SF</th></tr></thead><tbody>${R.walls.map(w=>`<tr><td>${esc(w.name)}</td><td class="n">${wqN(w.sf,1)}</td>${["material","labor","equipment","other","cost","price","per_sf"].map(k=>`<td class="n">${$2(w[k])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
     ${q.markups.profit?"":`<p class="small" style="color:var(--warn)">Profit is 0%. Contingency and overhead are the only markups in this price.</p>`}</div>
    ${q.walls.map((w,i)=>`<details class="panel" ${i?"":"open"}><summary><b>${esc(w.name)}</b>, ${$2(R.walls[i].price)}</summary>
      <div class="row" style="gap:16px;margin:10px 0">${[["name","Name","220px"],["sf","Face area, SF","110px"],["lf","Length, LF","110px"]].map(([k,l,s])=>`<label class="small">${l}<br>${wqIn(`walls.${i}.${k}`,w[k],s,l)}</label>`).join("")}</div>
      <label class="small">Description on the quote<br>${wqIn(`walls.${i}.work`,w.work||"","100%","Description on the quote")}</label>
      <p class="small muted">Changing the size here doesn't change the quantities below. To size a wall again, delete this quote and start a new one.</p>
      <h4>Materials</h4>${wqTable(`walls.${i}.lines`,w.lines,[["scope","Activity","210px"],["desc","Material","210px"],["qty","Quantity","90px"],["unit","Unit","60px"],["price","Price $","90px"],["lab","Labor $ each","80px"]],{scope:"",desc:"",spec:"",qty:0,unit:"EA",price:0,lab:0},x=>$2(x.qty*(x.price+x.lab)),"Cost")}
      ${wqCrew("walls."+i,w)}
      <details><summary>Price of each activity</summary><table class="t"><thead><tr><th>Activity</th><th class="n">Price with markup</th><th class="n">Per SF</th></tr></thead><tbody>${R.walls[i].activities.map(a=>`<tr><td>${esc(a.scope)}</td><td class="n">${$2(a.price)}</td><td class="n">${w.sf?$2(a.price/w.sf):""}</td></tr>`).join("")}</tbody></table></details></details>`).join("")}
    <div class="panel"><h3 style="margin-top:0">Wages</h3>${wqWages(q)}<h3>Markups</h3>${wqMarkups(q)}</div>
    <details class="panel"><summary><b>Notes and terms on the quote</b></summary>${wqWords(q)}</details></div>`;
  const save=async()=>{try{await put(url,q);if(q.use)await tbReload();await wqKeep(()=>vWallQuote(v))}catch(e){toast(e.message,8000)}};
  wqBind(v,q,save);
  $("#wqUse").onchange=async e=>{q.use=e.target.checked;await save();await tbReload()};
  wqTwice($("#wqDrop"),async()=>{await api(url,{method:"DELETE"});route()});
}
