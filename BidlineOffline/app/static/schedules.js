/* The Schedules page (app/schedules.py): doors, windows, room finishes and fixtures read from the plans' own schedules, with the rows BidLine
   isn't sure of on top. Uses the helpers of index.html. #p/<project>/schedules */
"use strict";
async function vSchedules(v){
  const pid=P.id, url=x=>`/api/projects/${pid}/schedules${x||""}`, alive=()=>P?.id===pid&&parse().tab==="schedules";
  let D=await api(url()), show=D.unsure?"check":"all", pick={};
  const ft=x=>{if(x==null)return "";const s=Math.round(x*16),f=Math.floor(s/192),i=Math.floor(s%192/16);let a=s%16,b=16;while(a&&a%2===0){a/=2;b/=2}return `${f}'-${i}${a?` ${a}/${b}`:""}"`};
  const KIND=k=>D.kinds[k]||k, STAT={new:"New",existing:"Existing, stays",salvaged:"Salvaged",opening:"Opening, no door"};
  const about=r=>r.kind==="door"||r.kind==="window"?[[ft(r.w),ft(r.h)].filter(Boolean).join(" x "),r.leaves>1?r.leaves+" leaves":"",r.material||r.type,r.frame_mat?r.frame_mat+" frame":"",r.rating&&!/^[-–—\s]*$/.test(r.rating)?r.rating+" rated":"",r.room].filter(Boolean).join(" · "):r.desc.slice(0,160);
  const cells=r=>`<div class="tw" style="max-height:none;margin-top:6px"><table class="t small"><thead><tr>${r.columns.map(c=>`<th>${esc(c||"")}</th>`).join("")}</tr></thead><tbody><tr>${r.columns.map((c,i)=>`<td>${esc(r.cells[i]||"")}</td>`).join("")}</tr></tbody></table></div>`;
  const why=f=>f.length?`<ul class="small" style="margin:4px 0 0;padding-left:16px;color:var(--warn,#b26a00)">${f.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`:"";
  async function send(path,body,say){const slow=setTimeout(()=>toast("Working out the prices. The first time after BidLine starts takes longer.",8000),1200);try{const n=await put(url(path),body);clearTimeout(slow);P=await api("/api/projects/"+pid);header();D=n;if(alive()){draw();if(say)toast(say(n),7000)}}catch(e){clearTimeout(slow);toast(e.message,8000);if(alive())draw()}}
  const num=x=>parseFloat(String(x).replace(/,/g,""));
  function row(r){
    return `<tr data-row="${esc(r.key)}"><td><b class="mono">${esc(r.mark||"no mark")}</b><div class="small muted">${esc(r.sheet)}</div></td><td>${esc(about(r))}${why(r.flags)}</td>
      <td class="n"><input class="n" data-qty inputmode="decimal" value="${r.qty}" style="width:70px" aria-label="Quantity of ${esc(r.mark)}"><div class="small muted">${esc(r.how)}</div></td>
      <td><select data-stat aria-label="Status of ${esc(r.mark)}">${Object.entries(STAT).filter(([k])=>k!=="opening"||r.kind==="door").map(([k,l])=>`<option value="${k}" ${k===r.status?"selected":""}>${l}</option>`).join("")}</select></td>
      <td style="white-space:nowrap">${r.checked?`<button class="btn ghost small" data-back title="Goes back to what was read">Undo</button>`:r.sure?`<span class="chip c-high">read</span>`:`<button class="btn small" data-ok>It is right</button>`} <button class="btn ghost small" data-see>See it</button></td></tr>`;
  }
  function room(r){
    const c=[["Floor",r.floor],["Base",r.base],["Walls",[...new Set(r.walls)].join(", ")],["Wainscot",r.wainscot],["Ceiling",r.ceiling]].filter(x=>x[1]);
    return `<tr data-row="${esc(r.key)}"><td><b class="mono">${esc(r.mark)}</b> ${esc(r.room)}<div class="small muted">${esc(r.sheet)}</div></td><td class="small">${c.map(([a,b])=>`${a}: <b>${esc(b)}</b>`).join(" · ")}${why(r.flags)}</td>
      <td class="n"><input class="n" data-sf inputmode="decimal" value="${r.sf??""}" placeholder="type it" style="width:80px" aria-label="Floor area of ${esc(r.mark||r.room)}"><div class="small muted">${esc(r.from)}</div></td>
      <td class="n"><input class="n" data-lf inputmode="decimal" value="${r.lf??""}" style="width:70px" aria-label="Length round the walls of ${esc(r.mark||r.room)}"></td>
      <td style="white-space:nowrap">${r.sure&&!r.from.startsWith("typed")?`<span class="chip c-high">read</span>`:r.from.startsWith("typed")?`<button class="btn ghost small" data-back>Undo</button>`:r.sf!=null?`<button class="btn small" data-ok>It is right</button>`:""} <button class="btn ghost small" data-see>See it</button></td></tr>`;
  }
  function fix(){          // to the sheet itself, and back here with what changed
    const home=()=>{if(alive())vSchedules(v)};
    v.querySelectorAll("[data-fix]").forEach(b=>b.onclick=()=>sfOpen(D.sheets,b.dataset.on,b.dataset.fix,home));
    v.querySelectorAll("[data-miss]").forEach(b=>b.onclick=()=>sfOpen(D.sheets,(D.sheets.find(s=>s.named&&!s.tables)||D.sheets[0]).id,null,home));
    v.querySelectorAll("[data-unread]").forEach(b=>b.onclick=()=>{const u=D.unread.find(x=>x.id===b.dataset.unread);sfOpen(D.sheets,u.sid,null,home,(u.why==="struck"||(u.why||"").startsWith("rows:"))?undefined:u.box)});
    v.querySelectorAll("[data-seen]").forEach(b=>b.onclick=()=>send("/table",{id:b.dataset.seen,seen:true}));
    v.querySelectorAll("[data-unseen]").forEach(b=>b.onclick=()=>send("/table",{id:b.dataset.unseen,seen:false}));
    v.querySelectorAll("[data-use]").forEach(b=>b.onclick=()=>send("/table",{id:b.dataset.use,use:true}));
    v.querySelectorAll("[data-drop]").forEach(b=>b.onclick=()=>send("/table",{id:b.dataset.drop,back:"all"}));
  }
  // tables whose reading looks wrong, and tables that were seen and not read: these come first
  function hold(){
    const B=D.tables.filter(t=>t.doubt.length), U=D.unread; if(!B.length&&!U.length) return "";
    const N=U.filter(u=>!u.part&&!u.why).length, M=B.length+U.length-N;
    const said=[N?`${N} schedule${N===1?" was":"s were"} seen on the sheets but not read`:"",M?`${M} may be read wrong`:""].filter(Boolean).join(", and ");
    const what=u=>(u.why||"").startsWith("rows:")?`shows ${u.why.split(":")[1]} ruled rows with a mark on the sheet, but ${u.why.split(":")[2]} rows were read. Count them against the sheet.`
      :u.why==="struck"?"is crossed out on the sheet, in whole or in part, but its rows are counted. Take out what is struck."
      :u.why==="inside"?"was not read as a table of its own, so its rows may be missing or stand under another name."
      :u.part?"seems to go on below the last row that was read, so some of its rows may not be counted."
      :"was not read, so nothing on it is counted.";
    return `<div class="warnbox" id="scHold" style="margin-bottom:12px"><b>Check these against the sheets: ${said}.</b>
      ${U.map(u=>`<div class="small" style="margin-top:8px"><b>${esc(u.title||(u.kind?KIND(u.kind):"A table"))}</b> on ${esc(u.sheet)} ${what(u)} <button class="btn small" data-unread="${esc(u.id)}">${u.part||u.why?"Check it on the sheet":"Read it now"}</button> <button class="btn ghost small" data-seen="${esc(u.id)}">${u.part||u.why?"It is right":"Leave it out"}</button></div>`).join("")}
      ${B.map(t=>`<div class="small" style="margin-top:8px"><b>${esc(t.title||t.name)}</b> on ${esc(t.sheet)}: ${t.doubt.map(esc).join(" ")} <button class="btn small" data-fix="${esc(t.id)}" data-on="${esc(t.sid)}">Check it on the sheet</button> <button class="btn ghost small" data-seen="${esc(t.id)}">It is right</button></div>`).join("")}</div>`;
  }
  function draw(){
    if(!D.tables.length){v.innerHTML=`${hold()}<div class="panel empty">No door, window, finish or fixture schedule was found on these plans. ${P.sheets?.length?"If the drawings were read by an earlier version of BidLine, read them again on the first page.":"Add the plans first."}${D.sheets.length?`<div style="margin-top:10px"><button class="btn primary" data-miss>Show BidLine where a table is</button></div>`:""}</div>`;fix();return}
    const R=D.rows.filter(r=>show==="all"||!r.sure), F=D.finishes.rooms.filter(r=>show==="all"||!r.sure), K=[...new Set(R.map(r=>r.kind))], T=D.finishes.totals;
    const G=D.groups, gk=[...new Set(G.map(g=>g.kind))];
    v.innerHTML=`<h2>Schedules</h2><p class="lede">Doors, windows, room finishes and fixtures, read row by row from the schedules on the plans. A row BidLine isn't sure of says why. Change a figure, or say it is right, and the takeoff follows.</p>
      ${D.unsure?`<div class="warnbox" style="margin-bottom:12px"><b>${D.unsure} row${D.unsure===1?"":"s"} to check.</b> Rows with no count or no measured size add nothing until you type one.</div>`:""}
      ${hold()}<div class="panel"><h3>Schedules found</h3>${D.tables.map(t=>`<div class="small" style="margin:3px 0"><b>${esc(t.name)}</b>${t.title?` (${esc(t.title)})`:""} on <a href="#p/${esc(pid)}/sheets" data-sheet="${esc(t.sid)}">${esc(t.sheet)}</a>: ${t.rows} row${t.rows===1?"":"s"}${t.unsure?`, ${t.unsure} to check`:""}${t.picture?", read from a picture":""}${t.repeat_of?`. The same as on ${esc(t.repeat_of)}, so it is not counted again`:""}${t.fixed?` <span class="chip c-high">corrected by you</span>`:t.seen?` <span class="chip c-high">checked by you</span> <button class="btn ghost small" data-unseen="${esc(t.id)}">Undo</button>`:t.doubt.length?` <span class="chip">check it</span>`:""} <button class="btn ghost small" data-fix="${esc(t.id)}" data-on="${esc(t.sid)}">Fix this table</button></div>`).join("")}
        ${D.aside.map(a=>`<div class="small" style="color:var(--warn,#b26a00)">Your correction${a.title?` of ${esc(a.title)}`:""} on ${esc(a.sheet)} was set aside, because the sheet has changed there. <button class="btn ghost small" data-use="${esc(a.id)}">Use it anyway</button> <button class="btn ghost small" data-drop="${esc(a.id)}">Remove it</button></div>`).join("")}
        ${D.sheets.length?`<div style="margin-top:8px"><button class="btn small" data-miss>A table is missing</button></div>`:""}</div>
      ${G.length?`<div class="panel" style="margin-top:14px"><h3>What the plans call for (new work)</h3><div class="tw" style="max-height:none"><table class="t"><thead><tr><th>Item</th><th class="n">Quantity</th><th>Marks</th><th>Sheet</th></tr></thead><tbody>${gk.map(k=>{const g=G.filter(x=>x.kind===k);return `<tr style="background:var(--sheet-2,rgba(128,128,128,.08))"><td><b>${esc(KIND(k))}</b></td><td class="n"><b>${nf(g.reduce((a,x)=>a+x.qty,0))}</b></td><td colspan="2" class="small muted">${D.counts[k]?.existing?`${nf(D.counts[k].existing)} more stay as they are`:""}</td></tr>`+g.map(x=>`<tr><td>${esc(x.name)}${x.desc?` <span class="muted small">${esc(x.desc)}</span>`:""}</td><td class="n">${nf(x.qty)}${x.unsure?`<div class="small" style="color:var(--warn,#b26a00)">${nf(x.unsure)} to check</div>`:""}</td><td class="small mono">${esc([...new Set(x.marks)].slice(0,14).join(", "))}${x.marks.length>14?" …":""}</td><td class="small">${esc(x.sheets.join(", "))}</td></tr>`).join("")}).join("")}</tbody></table></div></div>`:""}
      ${T.length?`<div class="panel" style="margin-top:14px"><div class="row between"><h3>Finishes by room</h3><button class="btn primary" id="scPut">${D.put.length?"Update":"Put"} the picked finishes in the takeoff</button></div><p class="small muted" style="margin-top:0">Floors and ceilings by the room's area, base by the length round its walls, before door openings and waste. Pick what each finish is priced as, or leave it out.</p>
        <div class="tw" style="max-height:none"><table class="t"><thead><tr><th>Surface</th><th>Finish</th><th class="n">Quantity</th><th>Unit</th><th>Rooms</th><th>Priced as</th></tr></thead><tbody>${T.map((t,i)=>`<tr><td>${t.surface}</td><td><b class="mono">${esc(t.code)}</b> <span class="small muted">${esc(t.desc)}</span>${why(t.flags)}</td><td class="n">${nf(t.qty)}</td><td>${t.unit}</td><td class="small">${t.rooms.length}${t.open.length?` of ${t.rooms.length+t.open.length}`:""}</td>
        <td><select data-asm="${i}" aria-label="Price ${esc(t.code)} as"><option value="">Leave out</option>${t.choices.map(([c,l])=>`<option value="${c}" ${(pick[t.surface+t.code]??t.asm)===c?"selected":""}>${esc(l)}</option>`).join("")}</select></td></tr>`).join("")}</tbody></table></div></div>`:""}
      <div class="row between" style="margin:18px 0 8px"><h3 style="margin:0">Row by row</h3><div class="row"><button class="btn small ${show==="check"?"primary":"ghost"}" data-show="check">To check (${D.unsure})</button><button class="btn small ${show==="all"?"primary":"ghost"}" data-show="all">All rows</button></div></div>
      ${K.map(k=>`<div class="tw" style="max-height:none;margin-bottom:14px"><table class="t"><thead><tr><th style="width:110px">${esc(KIND(k))}</th><th>What it says</th><th class="n">Quantity</th><th>Work</th><th></th></tr></thead><tbody>${R.filter(r=>r.kind===k).map(row).join("")}</tbody></table></div>`).join("")}
      ${F.length?`<div class="tw" style="max-height:none"><table class="t"><thead><tr><th>Room</th><th>Finishes</th><th class="n">Floor SF</th><th class="n">Walls LF</th><th></th></tr></thead><tbody>${F.map(room).join("")}</tbody></table></div>`:""}
      ${R.length||F.length?"":`<div class="panel empty">Every row is settled.</div>`}`;
    fix();
    const all=new Map([...D.rows,...D.finishes.rooms].map(r=>[r.key,r]));
    v.querySelectorAll("[data-show]").forEach(b=>b.onclick=()=>{show=b.dataset.show;draw()});
    v.querySelectorAll("[data-sheet]").forEach(a=>a.onclick=()=>{sel.sheet=a.dataset.sheet});
    v.querySelectorAll("[data-asm]").forEach(x=>x.onchange=()=>{const t=T[x.dataset.asm];pick[t.surface+t.code]=x.value});
    const go=v.querySelector("#scPut");
    if(go) go.onclick=()=>{go.disabled=true;send("/finishes",{lines:T.map(t=>({surface:t.surface,code:t.code,asm:pick[t.surface+t.code]??t.asm})).filter(x=>x.asm)},n=>`${n.saved} finish line${n.saved===1?" is":"s are"} in the takeoff. The estimate is now ${$0(n.total)}.`)};
    v.querySelectorAll("tr[data-row]").forEach(tr=>{
      const key=tr.dataset.row, q=s=>tr.querySelector(s), typed=(s,k)=>{const x=q(s);if(x)x.onchange=()=>{const n=num(x.value);if(!(n>=0)){toast("Type a number.");return draw()}send("/row",{key,[k]:n})}};
      typed("[data-qty]","qty");typed("[data-sf]","sf");typed("[data-lf]","lf");
      if(q("[data-stat]")) q("[data-stat]").onchange=e=>send("/row",{key,status:e.target.value});
      if(q("[data-ok]")) q("[data-ok]").onclick=()=>send("/row",{key});
      if(q("[data-back]")) q("[data-back]").onclick=()=>send("/row",{key,back:true});
      q("[data-see]").onclick=()=>{const n=tr.nextElementSibling;if(n?.classList.contains("sc-see"))return n.remove();
        tr.insertAdjacentHTML("afterend",`<tr class="sc-see"><td colspan="5"><img alt="The row as printed on the sheet" src="${url("/row.png?key="+encodeURIComponent(key))}" style="max-width:100%;border:1px solid var(--rule);background:#fff">${cells(all.get(key))}</td></tr>`)};
    });
  }
  draw();
}
