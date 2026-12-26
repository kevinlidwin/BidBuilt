/* How sure BidLine is of the walls it measured (app/surety.py), on the project and takeoff pages. Uses the helpers of index.html. */
"use strict";
async function suretyNotice(v){
  const pid=P.id; if(!P.sheets?.length) return;
  let D; try{D=await api(`/api/projects/${pid}/surety`)}catch(e){return}
  if(P?.id!==pid||!D.level||!v.isConnected||v.querySelector(".sr-notice")||!["overview","takeoff"].includes(parse().tab||"overview")) return;
  const head={unsure:"Not sure of this price",check:"Check before you use this price",steady:"Walls read cleanly"}[D.level], color={unsure:"var(--bad)",check:"var(--warn)",steady:"var(--good)"}[D.level];
  const row=x=>`<li style="margin:4px 0">${esc(x.what)} <span class="muted">${esc(x.do)}</span></li>`, bad=D.why.filter(x=>x.bad), rest=D.why.filter(x=>!x.bad);
  v.insertAdjacentHTML("afterbegin",`<div class="warnbox sr-notice" role="status" style="margin-bottom:12px;border-color:${color};background:color-mix(in srgb,${color} 8%,var(--sheet))">
    <b style="color:${color}">${head}</b><div style="margin:4px 0">${esc(D.says)}</div>
    ${bad.length?`<ul class="notes" style="color:inherit;margin:6px 0 0;padding-left:20px">${bad.map(row).join("")}</ul>`:""}
    ${rest.length?`<details ${bad.length?"":"open"} style="margin-top:6px"><summary>${bad.length?"Also assumed":"What to look at"} (${rest.length})</summary><ul class="notes" style="color:inherit;margin:6px 0 0;padding-left:20px">${rest.map(row).join("")}</ul></details>`:""}
    ${D.sheets.length?`<div class="small muted" style="margin-top:6px">Walls priced from ${esc(D.sheets.join(", "))}.</div>`:""}
    <div style="margin-top:8px"><a class="btn ${D.level==="unsure"?"primary":""}" href="#p/${esc(pid)}/fix">Fix the walls on the plan</a></div>
    ${D.remodel&&D.old_ft||D.price_existing?`<label class="small" style="display:block;margin-top:6px"><input type="checkbox" id="srOld" ${D.price_existing?"checked":""}> Price the existing walls too, as if they were new</label>`:""}</div>`);
  const c=v.querySelector("#srOld"); if(c) c.onchange=async()=>{c.disabled=true;try{P=await put(`/api/projects/${pid}/info`,{price_existing:c.checked});route()}catch(e){toast(e.message,8000);c.disabled=false}};
}
