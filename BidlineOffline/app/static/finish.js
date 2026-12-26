/* Finish the estimate (app/finish.py): the trades the plans did not price, and starting quantities for them. Uses the helpers of index.html.
   #p/<project>/finish */
"use strict";
const fnUrl=x=>`/api/projects/${P.id}/finish${x||""}`;

// The notice on the project and takeoff pages when a trade the building needs has no price.
async function finishNotice(v){
  const pid=P.id, none=!P.takeoff?.length; if(none&&!P.sheets?.length) return;
  let D; try{D=await api(fnUrl("/missing"))}catch(e){return}
  if(P?.id===pid&&D.twice&&v.isConnected&&!v.querySelector(".fn-twice")&&["overview","takeoff"].includes(parse().tab||"overview"))
    v.insertAdjacentHTML("afterbegin",`<div class="warnbox fn-twice" style="margin-bottom:12px"><div class="row between"><span><b>Part of this total is counted two times.</b> ${D.twice.lines} kinds of work, about $${Math.round(D.twice.amount).toLocaleString("en-US")}, are priced once from the building model and once from the plans or Finish the estimate. Keep one: take the model out of the project on its Estimate tab, or untick the same lines on Finish the estimate.</span><a class="btn" href="/modeler/?pid=${encodeURIComponent(pid)}">Building model</a></div></div>`);
  const U=D.unused; if(P?.id!==pid||!(D.missing.length||U)||!v.isConnected||v.querySelector(".fn-notice")||!["overview","takeoff"].includes(parse().tab||"overview")) return;
  v.insertAdjacentHTML("afterbegin",`<div class="warnbox fn-notice" style="margin-bottom:12px"><div class="row between"><span>${none?`<b>Nothing could be measured on these plans by itself.</b> Measure them in the Takeoff Workbench, or type the floor area on Finish the estimate to start from ordinary quantities.`:U?`<b>This total has no supervision, permit or cleanup in it.</b> Finish the estimate offers ${U.lines} more items, about $${Math.round(U.amount).toLocaleString("en-US")} before overhead and profit.`:`<b>This total is not the whole ${D.kind==="house"?"house":"job"} yet.</b> Nothing is priced for: ${esc(D.missing.map(x=>x.name).join(", "))}.`}</span><a class="btn primary" href="#p/${esc(pid)}/finish">Finish the estimate</a></div></div>`);
}

async function vFinish(v){
  const pid=P.id, alive=()=>P?.id===pid&&parse().tab==="finish";
  let D=await api(fnUrl());
  if(!D.applies){v.innerHTML=`<div class="panel empty">This page is for a building read from its plans. This project is priced in its own window.</div>`;return}
  const own={}, pick={};                       // figures typed here, and the lines changed here: {code: {on, qty}}
  D.figures.forEach(f=>{if(f.from==="typed by you") own[f.key]=f.value});
  Object.entries(P.finish?.lines||{}).forEach(([c,x])=>pick[c]={...x});
  const left=new Set(D.left_out);
  let busy=Promise.resolve();
  const again=()=>busy=busy.then(async()=>{try{const n=await post(fnUrl("/preview"),{kind:D.kind,base:D.base,typed:own});D={...n,left_out:[...left]};if(alive())draw()}catch(e){toast(e.message,8000)}});
  const state=r=>({on:pick[r.code]?.on??r.on,qty:pick[r.code]?.qty??r.qty});
  function draw(){
    const rows=D.lines.filter(r=>!left.has(r.trade)), groups=[...new Set(rows.map(r=>r.trade))];
    const sum=rows.reduce((a,r)=>{const s=state(r);return a+(s.on?s.qty*r.unit_price:0)},0);
    const sel=(id,l,opts,cur)=>`<div class="field"><label for="${id}">${l}</label><select id="${id}">${Object.entries(opts).map(([k,x])=>`<option value="${k}" ${k===cur?"selected":""}>${esc(x)}</option>`).join("")}</select></div>`;
    v.innerHTML=`<div class="row between" style="margin-bottom:12px;flex-wrap:nowrap;align-items:flex-start"><div style="max-width:820px"><h2>Finish the estimate</h2><div class="muted small">Plans give exact quantities for what is drawn to scale. The rest starts from the figures below, each with a plain rule. Change any figure or quantity, untick what you don't want, then add the lines. They stay marked as starting quantities until you check them.</div></div>
        <button class="btn primary" id="fnGo" style="white-space:nowrap" ${D.lines.length?"":"disabled"}>${D.added?"Update":"Add"} the ticked lines</button></div>
      ${D.missing.length?`<div class="warnbox" style="margin-bottom:12px"><b>Not priced yet:</b> ${esc(D.missing.map(x=>x.name).join(", "))}</div>`:""}
      ${D.drawn_remodel?`<div class="warnbox" style="margin-bottom:12px"><b>Your building model is a remodel.</b> New work you drew and what comes out are priced from the model. Only the cost of running the job starts ticked here, for the rooms with work in them. Tick anything else the job needs that is not in the model.</div>`:D.remodel?`<div class="warnbox" style="margin-bottom:12px"><b>These plans are for a remodel.</b> The foundation, frame, roof, windows and outside work are there already, so those lines start unticked. The other quantities are for the whole floor area: type the area being worked on instead.</div>`:""}
      <div class="panel"><h3>The building</h3><div class="form" style="grid-template-columns:repeat(auto-fill,minmax(230px,1fr));align-items:start">${sel("fnKind","Kind of building",D.kinds,D.kind)}${D.kind==="house"?sel("fnBase","Foundation",D.bases,D.base):""}
        ${D.figures.map(f=>`<div class="field"><label for="fn-${f.key}">${esc(f.label)}${f.unit?` (${f.unit})`:""}</label><input id="fn-${f.key}" data-fig="${f.key}" inputmode="decimal" value="${f.value}"><span class="small muted">${esc(f.from)}${f.from==="typed by you"?` · <a href="#" data-undo="${f.key}">use ${nf(f.read)}</a>`:""}</span></div>`).join("")}</div></div>
      ${D.lines.length?"":`<div class="warnbox" style="margin-top:14px"><b>Type the floor area to start.</b> It could not be read from these plans, and every starting quantity is worked out from it.</div>`}
      <div class="tw" style="margin-top:14px;max-height:none" ${D.lines.length?"":"hidden"}><table class="t"><thead><tr><th style="width:34px"></th><th>Item</th><th class="n">Quantity</th><th>Unit</th><th class="n">Price</th><th class="n">Amount</th><th>How it was worked out</th></tr></thead><tbody>
      ${groups.map(t=>{const g=rows.filter(r=>r.trade===t), on=g.some(r=>state(r).on);
        return `<tr style="background:var(--sheet-2,rgba(128,128,128,.08))"><td><input type="checkbox" data-all="${t}" ${on?"checked":""} aria-label="All of ${esc(g[0].trade_name)}"></td><td colspan="4"><b>${esc(g[0].trade_name)}</b></td><td class="n"><b>${$0(g.reduce((a,r)=>{const s=state(r);return a+(s.on?s.qty*r.unit_price:0)},0))}</b></td><td class="n"><button class="btn ghost small" data-left="${t}">Not in my price</button></td></tr>`+
        g.map(r=>{const s=state(r);return `<tr ${s.on?"":'style="opacity:.6"'}><td><input type="checkbox" data-on="${r.code}" ${s.on?"checked":""} aria-label="${esc(r.desc)}"></td><td>${esc(r.desc)}</td><td class="n"><input class="n" data-qty="${r.code}" inputmode="decimal" value="${s.qty}" style="width:90px" aria-label="Quantity"></td><td class="small">${esc(r.unit)}</td><td class="n">${$2(r.unit_price)}</td><td class="n">${$0(s.on?s.qty*r.unit_price:0)}</td><td class="small muted">${esc(r.how)}${r.have?`<br>Already in the takeoff: ${esc(r.have)}`:""}</td></tr>`}).join("")}).join("")}
      </tbody></table></div>
      ${left.size?`<div class="panel" style="margin-top:14px"><h3>Not in your price</h3><p class="small muted">These go on the client's list of what is not included, as by others.</p><div class="row">${[...left].map(t=>`<button class="btn" data-back="${t}">${esc(D.usual.find(u=>u.id===t)?.name||D.lines.find(r=>r.trade===t)?.trade_name||t)} · put back</button>`).join("")}</div></div>`:""}
      <div class="row between" style="margin-top:14px"><span class="muted small">Ticked lines before tax, subcontractors' markup, contingency, overhead and profit: <b>${$0(sum)}</b>. Prices are BidLine's, for ${esc(P.info.state||"the US")}; type your own on the Takeoff page or in Trade estimates.</span></div>`;
    v.querySelector("#fnKind").onchange=e=>{D.kind=e.target.value;again()};
    const b=v.querySelector("#fnBase"); if(b) b.onchange=e=>{D.base=e.target.value;again()};
    const num=x=>parseFloat(String(x).replace(/,/g,""));
    v.querySelectorAll("[data-fig]").forEach(x=>x.onchange=()=>{const n=num(x.value);if(!(n>=0)){toast("Type a number.");return draw()}own[x.dataset.fig]=n;again()});
    v.querySelectorAll("[data-undo]").forEach(a=>a.onclick=e=>{e.preventDefault();delete own[a.dataset.undo];again()});
    v.querySelectorAll("[data-on]").forEach(x=>x.onchange=()=>{pick[x.dataset.on]={...pick[x.dataset.on],on:x.checked};draw()});
    v.querySelectorAll("[data-all]").forEach(x=>x.onchange=()=>{D.lines.filter(r=>r.trade===x.dataset.all).forEach(r=>pick[r.code]={...pick[r.code],on:x.checked&&!r.have});draw()});
    v.querySelectorAll("[data-qty]").forEach(x=>x.onchange=()=>{const n=num(x.value);if(!(n>0)){toast("Type a quantity above zero, or untick the line.");return draw()}pick[x.dataset.qty]={on:true,...pick[x.dataset.qty],qty:n};draw()});
    v.querySelectorAll("[data-left]").forEach(x=>x.onclick=()=>{left.add(x.dataset.left);draw()});
    v.querySelectorAll("[data-back]").forEach(x=>x.onclick=()=>{left.delete(x.dataset.back);draw()});
    v.querySelector("#fnGo").onclick=e=>{e.target.disabled=true;busy=busy.then(async()=>{try{
        const lines={};D.lines.forEach(r=>{const s=state(r);lines[r.code]={on:s.on&&!left.has(r.trade),...(pick[r.code]?.qty?{qty:pick[r.code].qty}:{})}});
        const n=await put(fnUrl(),{kind:D.kind,base:D.base,typed:own,lines,left_out:[...left]});P=await api("/api/projects/"+pid);header();D=n;if(alive())draw();
        toast(`${n.saved} lines are in the takeoff. The estimate is now ${$0(n.total)}.`,8000)}catch(x){toast(x.message,8000);if(alive())draw()}})};
  }
  draw();
}
