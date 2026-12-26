/* Structural quantities (app/structqty.py) and the client package (app/clientpack.py). Uses the helpers of index.html.
   #p/<project>/structural   members, their concrete, forms, bars and steel, and the button that prices them
   #p/<project>/client       what goes to the client: options, what to check first, the files */
"use strict";
let CPQ=Promise.resolve();
const cpUrl=x=>`/api/projects/${P.id}/${x}`;
const ftIn=v=>{if(!v)return"";const t=Math.round(v*192)/16;let f=Math.floor(t/12),i=t-12*f;const w=Math.floor(i),s=Math.round((i-w)*16);const g=(a,b)=>b?g(b,a%b):a;
  const fr=s?` ${s/g(s,16)}/${16/g(s,16)}`:"";return `${f}'-${w}${fr}"`};

async function vStructural(v){
  let D=await api(cpUrl("structural")); const pid=P.id, alive=()=>P?.id===pid&&parse().tab==="structural";
  const blank=ty=>({type:ty,mark:"",count:1,length:0,width:0,depth:0,height:0,bars:{},faces:1,section:"",plf:0,sheet:"",note:"",source:"typed",ok:true});
  const strip=()=>D.members.map(({q,...m})=>m);
  const save=(members,settings)=>CPQ=CPQ.then(async()=>{try{D=await put(cpUrl("structural"),{members,settings});if(alive())draw()}catch(e){toast(e.message,8000)}});
  const dimName=(m,k)=>({length:"Length",width:m.type==="round"?"Diameter":"Width",depth:m.type==="pad"||m.type==="strip"||m.type.endsWith("slab")||m.type==="wall"?"Thickness":"Depth",height:"Height"}[k]);
  function row(m,i){
    const t=D.types[m.type], q=m.q, inp=(k,val,w,lab)=>`<label class="cp-f" style="width:${w}px"><span>${lab}</span><input data-m="${i}|${k}" value="${esc(val)}"></label>`;
    return `<div class="cp-m${m.ok?"":" wait"}"><div class="row" style="gap:8px;align-items:flex-end;flex-wrap:wrap">
      <label class="cp-f" style="width:190px"><span>Member</span><select data-m="${i}|type">${Object.entries(D.types).map(([k,x])=>`<option value="${k}" ${k===m.type?"selected":""}>${esc(x.label)}</option>`).join("")}</select></label>
      ${inp("mark",m.mark,70,"Mark")}${inp("count",m.count||"",60,"Count")}
      ${m.type==="steel"?inp("section",m.section,110,"Shape")+inp("plf",m.plf||"",80,"lb per ft"):""}
      ${t.dims.map(k=>inp(k,ftIn(m[k]),86,dimName(m,k))).join("")}
      ${Object.entries(t.bars).map(([k,l])=>inp("bars."+k,m.bars[k]||"",130,l)).join("")}
      ${m.type==="wall"?`<label class="cp-f" style="width:110px"><span>Bars on</span><select data-m="${i}|faces"><option value="1">One face</option><option value="2" ${m.faces===2?"selected":""}>Both faces</option></select></label>`:""}
      ${inp("sheet",m.sheet,70,"Sheet")}
      <span style="flex:1"></span>${m.ok?"":`<button class="btn primary" data-ok="${i}">Confirm</button>`}<button class="btn ghost" data-rm="${i}" aria-label="Remove ${esc(m.mark||t.label)}">×</button></div>
      <div class="small muted" style="margin-top:4px">${[q.cy&&`${nf(q.cy)} CY concrete`,q.forms_sf&&`${nf(q.forms_sf)} SF forms`,q.rebar_lb&&`${nf(Math.round(q.rebar_lb))} lb rebar`,q.steel_lb&&`${nf(Math.round(q.steel_lb))} lb steel`].filter(Boolean).join(" · ")}${m.note?` <span>${esc(m.note)}.</span>`:""}
      ${q.problems.map(x=>`<b style="color:var(--bad)"> ${esc(x)}</b>`).join("")}</div></div>`}
  function draw(){
    const T=D.totals, has=T.cy||T.steel_lb, added=Object.keys(D.in_takeoff).length;
    v.innerHTML=`<style>.cp-f{display:grid;gap:2px}.cp-f span{font-size:11.5px;color:var(--ink-2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cp-f input,.cp-f select{width:100%;padding:4px 6px;border:1px solid var(--rule);background:var(--paper);color:inherit}
      .cp-m{padding:10px 0;border-top:1px solid var(--line)}.cp-m.wait{background:color-mix(in srgb,var(--warn) 8%,var(--sheet));padding:10px}</style>
     <div class="row between" style="margin-bottom:10px"><div><h2>Structural quantities</h2><div class="muted small">Concrete, formwork, rebar by size and structural steel, member by member. Type sizes like 8'-0", 18" or 1.5 (feet), and bars like 7-#5 or #5@12.</div></div>
      <div class="row"><button class="btn" id="cpRead">Read from the drawings</button><button class="btn primary" id="cpTake" ${has?"":"disabled"}>${added?"Update the takeoff":"Add to the takeoff"}</button></div></div>
     ${D.overlaps.length?`<div class="warnbox">The takeoff also has ${esc(D.overlaps.join(", "))} from another page. Check that the same concrete or steel is not priced twice.</div>`:""}
     <div class="panel"><div class="row between"><h3 style="margin:0">Members</h3><div class="row">${D.unconfirmed?`<button class="btn" id="cpAll">Confirm the ${D.unconfirmed} read</button>`:""}
       <select id="cpNew" aria-label="Kind of member">${Object.entries(D.types).map(([k,x])=>`<option value="${k}">${esc(x.label)}</option>`).join("")}</select><button class="btn" id="cpAdd">Add</button></div></div>
       <div style="margin-top:10px">${D.members.length?D.members.map(row).join(""):`<div class="empty">No members yet. Add one, or read the footing and column schedules from the structural sheets.</div>`}</div></div>
     <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;align-items:start;margin-top:16px"><div class="panel"><h3>Totals</h3><table class="t"><tbody>
        ${[["Concrete, net",T.cy,"CY"],[`To order, ${nf(D.settings.waste_pct)}% waste`,T.order_cy,"CY"],["Formwork",T.forms_sf,"SF"],["Rebar",T.rebar_tons,"TON"],["Structural steel",T.steel_tons,"TON"]].map(([a,b,c])=>`<tr><td>${a}</td><td class="n">${nf(b)}</td><td>${c}</td></tr>`).join("")}</tbody></table>
        ${D.by_bar.length?`<h3 style="margin-top:14px">Rebar by size</h3><table class="t"><thead><tr><th>Bar</th><th class="n">Pieces</th><th class="n">Feet</th><th class="n">lb</th></tr></thead><tbody>${D.by_bar.map(b=>`<tr><td>#${b.size}</td><td class="n">${nf(b.pieces)}</td><td class="n">${nf(Math.round(b.lf))}</td><td class="n">${nf(Math.round(b.lb))}</td></tr>`).join("")}</tbody></table>`:""}
        ${D.by_shape.length?`<h3 style="margin-top:14px">Steel by shape</h3><table class="t"><thead><tr><th>Shape</th><th class="n">Pieces</th><th class="n">Feet</th><th class="n">lb</th></tr></thead><tbody>${D.by_shape.map(b=>`<tr><td>${esc(b.section)}</td><td class="n">${nf(b.pieces)}</td><td class="n">${nf(Math.round(b.lf))}</td><td class="n">${nf(Math.round(b.lb))}</td></tr>`).join("")}</tbody></table>`:""}</div>
       <div class="panel"><h3>Settings</h3><div class="form">${[["waste_pct","Concrete waste (%)"],["lap_db","Lap length (bar diameters)"],["stock_ft","Longest bar (ft)"]].map(([k,l])=>`<div class="field"><label for="cs-${k}">${l}</label><input id="cs-${k}" data-set="${k}" type="number" min="0" step="any" value="${D.settings[k]}"></div>`).join("")}</div>
        <p class="small muted">Good for pricing, not for fabrication: hooks and dowels are left out unless you list them, and laps are added only to bars longer than the longest bar. Use the lap length from the structural notes.</p></div></div>`;
    v.querySelectorAll("[data-m]").forEach(el=>el.onchange=()=>{const [i,k]=el.dataset.m.split("|"),M=strip(),m=M[+i];
      if(k.startsWith("bars.")) m.bars={...m.bars,[k.slice(5)]:el.value}; else m[k]=el.value; save(M)});
    v.querySelectorAll("[data-ok]").forEach(b=>b.onclick=()=>{const M=strip();M[+b.dataset.ok].ok=true;save(M)});
    v.querySelectorAll("[data-rm]").forEach(b=>b.onclick=()=>save(strip().filter((_,i)=>i!==+b.dataset.rm)));
    v.querySelectorAll("[data-set]").forEach(el=>el.onchange=()=>save(undefined,{[el.dataset.set]:el.value}));
    if($("#cpAll")) $("#cpAll").onclick=()=>save(strip().map(m=>({...m,ok:true})));
    $("#cpAdd").onclick=()=>save([...strip(),blank($("#cpNew").value)]);
    $("#cpRead").onclick=e=>{e.target.disabled=true;e.target.textContent="Reading…";CPQ=CPQ.then(async()=>{try{D=await post(cpUrl("structural/read"));
      toast(!D.read?"No structural sheets were found. They are the ones numbered S, or titled foundation or framing plan.":D.added?`Read ${D.added} members from ${D.read} sheets. Check each one and confirm it.`:`Nothing new on ${D.read} structural sheets. Add the members by hand.`,8000)}catch(x){toast(x.message,8000)}if(alive())draw()})};
    $("#cpTake").onclick=()=>CPQ=CPQ.then(async()=>{try{D=await post(cpUrl("structural/takeoff"));P=await api("/api/projects/"+pid);header();if(alive())draw();toast(`${D.lines} priced lines are in the takeoff.`)}catch(x){toast(x.message,8000)}});
  }
  draw();
}

async function vClient(v){
  let D=await api(cpUrl("client")); const pid=P.id, alive=()=>P?.id===pid&&parse().tab==="client";
  const set=o=>CPQ=CPQ.then(async()=>{try{D=await put(cpUrl("client"),o);if(alive())draw()}catch(e){toast(e.message,8000)}});
  function draw(){
    const o=D.options, fix=D.checks.filter(c=>c.level==="fix"), look=D.checks.filter(c=>c.level!=="fix"), box=(k,l,dis)=>`<label class="row" style="gap:8px;flex-wrap:nowrap;align-items:flex-start"><input type="checkbox" data-o="${k}" ${o[k]?"checked":""} ${dis?"disabled":""}> <span>${l}</span></label>`;
    const what=o.prices?"Estimate":"Quantity takeoff";
    v.innerHTML=`<div class="row between" style="margin-bottom:10px"><div><h2>Client package</h2><div class="muted small">The finished files for a client${D.client?`, for ${esc(D.client)}`:""}. BidLine's own notes stay out of them.</div></div>
       <a class="btn primary" href="${cpUrl("client/package.zip")}">Download everything (.zip)</a></div>
     <div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start"><div class="stack" style="flex:2 1 440px;min-width:0;grid-template-columns:minmax(0,1fr)">
      ${fix.length?`<div class="warnbox"><b>Fix before you send it</b><ul class="notes" style="color:inherit;margin:6px 0 0;padding-left:18px">${fix.map(c=>`<li>${esc(c.text)}</li>`).join("")}</ul></div>`:""}
      ${look.length?`<div class="panel"><h3>Worth checking</h3><ul class="small" style="margin:0;padding-left:18px">${look.map(c=>`<li>${esc(c.text)}</li>`).join("")}</ul></div>`:""}
      ${D.usual_out?.length?`<div class="panel" id="cpOut"><h3>What is not in the price</h3><p class="small muted" style="margin:0 0 8px">Nothing in this takeoff covers these. Keep the ones that are true for this job: they print as Not included in the client's files.</p>
       <div class="stack" style="gap:6px">${D.usual_out.map((x,i)=>`<label class="row small" style="gap:8px;align-items:flex-start"><input type="checkbox" data-x="${i}" checked> <span>${esc(x)}</span></label>`).join("")}</div>
       <button class="btn" id="cpOutAdd" style="margin-top:10px">Add the ticked ones</button></div>`:""}
      <div class="panel"><h3>Files</h3><table class="t"><tbody>
       <tr><td><b>${what} workbook</b><div class="small muted">Summary by division, takeoff${o.detail&&o.prices&&o.split&&o.markups==="lines"&&D.basis!=="model"?" with crews and unit costs":""}${D.structural&&o.structural?", structural quantities, bar list":""}${o.materials?", material list":""}, scope and drawings, with working formulas</div></td><td style="width:110px"><a class="btn" href="${cpUrl("client/estimate.xlsx")}">Excel</a></td></tr>
       <tr><td><b>${what} report</b><div class="small muted">The same numbers to read or print</div></td><td><a class="btn" href="${cpUrl("client/estimate.pdf")}" target="_blank">PDF</a></td></tr>
       <tr><td><b>Marked plans</b><div class="small muted">${D.marked.sheets?`${D.marked.lines} ${P.info.kind==="walls"?"wall":"takeoff item"}${D.marked.lines===1?"":"s"} in color on ${D.marked.sheets} sheet${D.marked.sheets===1?"":"s"}, with a legend beside each drawing${D.model_plans?`, and ${D.model_plans} colored plans of your building model`:""}`:D.model_plans?`${D.model_plans} colored plans of your building model: walls and doors, finishes, pipes, ducts, lights, each with its quantities`:D.drawings?"The building model changed since its price was sent. Send it to the project again.":"Nothing in the takeoff is tied to a place on a drawing yet. Read the drawings, or measure on the sheets."}</div></td><td>${D.marked.sheets||D.model_plans?`<a class="btn" href="${cpUrl("client/plans.pdf")}" target="_blank">PDF</a>`:""}</td></tr>${D.drawings?`
       <tr><td><b>Drawings</b><div class="small muted">The sheets of the building you drew, or the floor plans of the one you opened, marked not for construction</div></td><td><a class="btn" href="${cpUrl("client/drawings.pdf")}" target="_blank">PDF</a></td></tr>`:""}</tbody></table></div></div>
      <div class="panel stack" style="flex:1 1 320px;min-width:0"><h3 style="margin:0">What the client sees</h3>
       ${o.prices?`<div><div class="small muted">Total</div><b style="font-size:20px">${$0(D.total)}</b><div class="small muted">${D.basis==="model"?"From this project's own model":"From the takeoff"}</div></div>`:""}
       ${box("prices","Prices (off gives quantities only)")}${box("split","Material and labor shown apart",!o.prices)}${box("detail","Crew, daily output, labor-hours and equipment columns",!o.prices||!o.split||o.markups==="spread")}
       <div class="field"><label for="cp-mk">Tax, contingency, overhead and profit</label><select id="cp-mk" data-s="markups" ${o.prices?"":"disabled"}><option value="lines">Shown as their own lines</option><option value="spread" ${o.markups==="spread"?"selected":""}>Spread into the unit prices</option></select></div>
       ${isModel()?`<div class="field"><label for="cp-b">Price comes from</label><select id="cp-b" data-s="basis">${[["auto",isGC()||isRS()?"The takeoff when it has prices":"The model when it has a price"],["model","The model"],["takeoff","The takeoff"]].map(([k,l])=>`<option value="${k}" ${o.basis===k?"selected":""}>${l}</option>`).join("")}</select></div>`:""}
       ${box("structural","Structural quantities and bar list")}${box("materials","Material list")}${box("plans","Marked plans in the zip")}${D.drawings?box("drawings","Drawings in the zip"):""}
       <a class="btn" href="#p/${P.id}/bill">Edit client, scope and exclusions</a></div></div>`;
    v.querySelectorAll("[data-o]").forEach(x=>x.onchange=()=>set({[x.dataset.o]:x.checked}));
    if($("#cpOutAdd")) $("#cpOutAdd").onclick=()=>{const L=D.usual_out.filter((_,i)=>v.querySelector(`[data-x="${i}"]`).checked);if(!L.length) return toast("Tick at least one line.");
      CPQ=CPQ.then(async()=>{try{await put(cpUrl("billing"),{proposal:{exclusions:L.join("\n")}});D=await api(cpUrl("client"));if(alive())draw();toast("Added. Change the wording on Proposals & billing.")}catch(e){toast(e.message,8000)}})};
    v.querySelectorAll("[data-s]").forEach(x=>x.onchange=()=>set({[x.dataset.s]:x.value}));
  }
  draw();
}
