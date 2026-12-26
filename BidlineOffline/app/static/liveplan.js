/* The plan on screen while Bidline reads it. The original sheet stays up and can be zoomed, moved and changed at any
   time; what the read finds is drawn over it as it is found, and can be switched off to see the sheet alone. By default
   the view follows the read from sheet to sheet. Picking a sheet, zooming or moving stops the following, so the sheet
   never changes under someone who is looking at it. */
const LivePlan = (() => {
  const esc = t => String(t ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const MARKS = [["rooms", "Rooms", "#0f6948"], ["walls", "Walls", "#cf3420"], ["symbols", "Repeated symbols", "#1d5c99"], ["recognized", "Doors, windows, fixtures", "#9646aa"], ["schedules", "Schedules", "#b26a00"]];
  let V = null;          // the view of one read: { pid, run, sid, follow, marks, zoom, found, el, job }

  const css = document.createElement("style");
  css.textContent = `
  .lp{background:var(--sheet);border:1px solid var(--rule);padding:12px 14px;margin-bottom:16px}
  .lp-top{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;justify-content:space-between;margin-bottom:8px}
  .lp-now{min-width:0;flex:1 1 320px}.lp-now b{display:block}.lp-tools{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
  .lp-tools .btn[aria-pressed=true]{background:var(--ink);color:var(--sheet)}
  .lp-view{position:relative;overflow:auto;height:min(66vh,760px);min-height:260px;background:#fff;border:1px solid var(--rule);cursor:grab;overscroll-behavior:contain}
  .lp-view.drag{cursor:grabbing}.lp-page{position:relative;transform-origin:0 0}
  .lp-page img{display:block;width:100%;user-select:none;-webkit-user-drag:none}.lp-page canvas{position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none}
  .lp-wait{position:absolute;inset:0;display:grid;place-items:center;color:#4f6275}
  .lp-strip{display:flex;gap:6px;overflow-x:auto;padding:8px 0 2px}
  .lp-strip button{flex:0 0 auto;width:104px;border:1px solid var(--rule);background:var(--sheet);color:inherit;padding:3px;cursor:pointer;text-align:left;font-size:11.5px}
  .lp-strip button[aria-pressed=true]{outline:2px solid var(--accent)}.lp-strip img{display:block;width:100%;height:58px;object-fit:contain;background:#fff}
  .lp-strip span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.lp-strip .on{color:var(--accent)}
  .lp-key{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;margin-top:6px}.lp-key i{display:inline-block;width:14px;height:3px;margin-right:5px;vertical-align:middle}`;
  document.head.appendChild(css);

  const sheets = () => V.job.live?.sheets || [];
  const shown = () => sheets().find(s => s.id === V.sid);
  const label = s => s.name || `Page ${s.page}`;
  const running = () => V.job.status === "running";
  const url = (sid, small) => `/api/projects/${V.pid}/sheets/${sid}${small ? "_t" : ""}.png?r=${V.run}`;

  function build(host) {
    const el = document.createElement("section");
    el.className = "lp"; el.id = "liveplan"; el.setAttribute("aria-label", "The plan being read");
    el.innerHTML = `<div class="lp-top"><div class="lp-now" role="status"><b></b><span class="muted small"></span></div>
      <div class="lp-tools"><button class="btn" data-a="follow">Follow the reading</button><button class="btn" data-a="marks">Show what it found</button>
      <button class="btn" data-a="out" aria-label="Zoom out">−</button><button class="btn" data-a="fit">Fit</button><button class="btn" data-a="in" aria-label="Zoom in">+</button>
      <button class="btn ghost" data-a="open">Open in Sheets</button><button class="btn ghost" data-a="close">Close</button></div></div>
      <div class="lp-view" tabindex="0" aria-label="Sheet"><div class="lp-wait">Opening the first sheet…</div><div class="lp-page" hidden><img alt=""><canvas></canvas></div></div>
      <div class="lp-key"></div><div class="lp-strip" aria-label="Sheets read so far"></div>`;
    host.prepend(el);
    V.el = el; V.thumbs = {};
    const view = el.querySelector(".lp-view"), img = el.querySelector("img");
    el.querySelector(".lp-tools").onclick = e => { const a = e.target.dataset?.a; if (a) act[a](); };
    img.onload = () => { V.el.querySelector(".lp-wait").hidden = true; V.el.querySelector(".lp-page").hidden = false; size(); restore(); draw(); };
    view.addEventListener("wheel", e => { if (!e.ctrlKey && !e.metaKey) return; e.preventDefault(); const r = view.getBoundingClientRect(); zoom(e.deltaY < 0 ? 1.2 : 1 / 1.2, e.clientX - r.left, e.clientY - r.top); }, { passive: false });
    let d = null;
    view.onpointerdown = e => { if (e.button) return; d = [e.clientX, e.clientY, view.scrollLeft, view.scrollTop]; view.setPointerCapture(e.pointerId); view.classList.add("drag"); };
    view.onpointermove = e => { if (!d) return; view.scrollLeft = d[2] - e.clientX + d[0]; view.scrollTop = d[3] - e.clientY + d[1]; if (Math.hypot(e.clientX - d[0], e.clientY - d[1]) > 5) hold(); };
    view.onpointerup = view.onpointercancel = () => { d = null; view.classList.remove("drag"); };
    view.onscroll = () => { V.at = [view.scrollLeft, view.scrollTop]; };
    view.onkeydown = e => { const k = { "+": "in", "=": "in", "-": "out", "0": "fit" }[e.key]; if (k) { e.preventDefault(); act[k](); } };
    if (window.ResizeObserver) new ResizeObserver(() => { if (V && V.el === el) { size(); draw(); } }).observe(view);
  }
  const act = {
    follow() { V.follow = !V.follow; if (V.follow) { V.zoom = 1; V.at = [0, 0]; show(V.job.live?.now); } paint(); },
    marks() { V.marks = !V.marks; draw(); paint(); },
    in() { zoom(1.4); }, out() { zoom(1 / 1.4); }, fit() { V.zoom = 1; V.at = [0, 0]; size(); restore(); draw(); },
    open() { if (typeof goSheet === "function" && V.sid) goSheet(V.sid); },
    close() { V.closed = true; V.el.remove(); V.el = null; }
  };
  function hold() { if (V.follow) { V.follow = false; paint(); } }
  function zoom(f, x, y) {
    const view = V.el.querySelector(".lp-view"), was = V.zoom; V.zoom = Math.max(1, Math.min(12, was * f)); const k = V.zoom / was;
    if (x == null) { x = view.clientWidth / 2; y = view.clientHeight / 2; }
    const at = [(view.scrollLeft + x) * k - x, (view.scrollTop + y) * k - y]; size(); view.scrollLeft = at[0]; view.scrollTop = at[1]; if (V.zoom > 1) hold(); draw();
  }
  function size() {        // at 1 the whole sheet shows
    const s = shown(), view = V.el?.querySelector(".lp-view"); if (!s || !view || !view.clientWidth) return;
    view.style.height = `min(66vh, 760px, ${Math.ceil(view.clientWidth * s.h / s.w) + 4}px)`;      // no empty band under a wide sheet
    const w = Math.min(view.clientWidth - 2, (view.clientHeight - 2) * s.w / s.h) * V.zoom, page = V.el.querySelector(".lp-page");
    page.style.width = w + "px"; page.style.height = w * s.h / s.w + "px"; page.style.margin = V.zoom > 1 ? "0" : "0 auto";
  }
  function restore() { const view = V.el.querySelector(".lp-view"); [view.scrollLeft, view.scrollTop] = V.at || [0, 0]; }
  function show(sid) {
    if (!sid) return;
    if (sid !== V.sid) { V.sid = sid; V.found = null; V.stamp = ""; }
    const s = shown(), img = V.el.querySelector("img"); if (!s) return;
    const want = url(sid); if (img.getAttribute("src") !== want) { img.src = want; img.alt = `Sheet ${label(s)}`; }   // the sheet on show stays up until the next one has loaded
    look();
  }
  async function look() {          // the marks of the sheet on show, again whenever the read has got further with it
    const s = shown(); if (!s) return;
    const stamp = [s.id, s.done, V.job.live.now === s.id ? V.job.live.step : ""].join("|"); if (stamp === V.stamp) return;
    V.stamp = stamp; const v = V;
    try { const r = await fetch(`/api/projects/${V.pid}/job/found/${s.id}`), f = await r.json(); if (V === v && V.sid === s.id) { V.found = f; draw(); } } catch (e) { if (V === v) V.stamp = ""; }
  }
  function draw() {
    const s = V?.el && shown(); if (!s) return;
    const c = V.el.querySelector("canvas"), page = V.el.querySelector(".lp-page"), w = page.clientWidth, h = page.clientHeight; if (!w) return;
    const q = Math.min(1.5, 5000 / Math.max(w, h)); c.width = w * q; c.height = h * q;
    const g = c.getContext("2d"), k = c.width / s.w, F = V.marks && V.found || {}, box = (b, col, lw) => { g.strokeStyle = col; g.lineWidth = lw; g.strokeRect(b[0] * k - 2, b[1] * k - 2, (b[2] - b[0]) * k + 4, (b[3] - b[1]) * k + 4); };
    for (const r of F.rooms || []) { g.beginPath(); r.ring.forEach((p, i) => i ? g.lineTo(p[0] * k, p[1] * k) : g.moveTo(p[0] * k, p[1] * k)); g.closePath(); g.fillStyle = "rgba(20,130,90,.13)"; g.fill(); g.strokeStyle = "rgba(15,105,72,.7)"; g.lineWidth = 1; g.stroke(); }
    for (const l of F.walls || []) { g.strokeStyle = l.code === "EXISTING" ? "rgba(110,122,136,.85)" : "rgba(207,52,32,.85)"; g.lineWidth = Math.max(2, 5 * k); g.beginPath(); if (l.p) { g.moveTo(l.p[0][0] * k, l.p[0][1] * k); g.lineTo(l.p[1][0] * k, l.p[1][1] * k); } else if (l.o === "h") { g.moveTo(l.a * k, l.c * k); g.lineTo(l.b * k, l.c * k); } else { g.moveTo(l.c * k, l.a * k); g.lineTo(l.c * k, l.b * k); } g.stroke(); }
    for (const b of F.symbols || []) box(b, "rgba(29,92,153,.75)", 1.2);
    for (const b of F.recognized || []) box(b, "rgba(150,70,170,.85)", 1.4);
    for (const b of F.schedules || []) box(b, "rgba(178,106,0,.9)", 2.5);
    V.el.querySelector(".lp-key").innerHTML = MARKS.filter(m => (V.found?.[m[0]] || []).length).map(m => `<span><i style="background:${m[2]}"></i>${m[1]} ${V.found[m[0]].length}</span>`).join("") || `<span class="muted">${s.done ? "Nothing to draw was found on this sheet." : "Marks appear here as they are found."}</span>`;
  }
  function paint() {
    const el = V.el, L = V.job.live, all = sheets(), now = all.find(s => s.id === L.now), done = all.filter(s => s.done).length, s = shown();
    const top = el.querySelector(".lp-now b"), sub = el.querySelector(".lp-now span");
    top.textContent = running() ? (now && !(now.done && done === L.total) ? `Reading ${label(now)}${now.title ? " " + now.title : ""}` : done ? "All sheets read. Building the takeoff" : "Opening the drawings") : V.job.status === "error" ? "The read stopped" : `${done} ${done === 1 ? "sheet" : "sheets"} read`;
    sub.textContent = (running() ? `${done} of ${L.total || "?"} done. ${now && done < L.total || /AI model/.test(L.step) ? L.step + "." : ""}` : "") + (s && now && s.id !== now.id && running() ? ` You are looking at ${label(s)}.` : "");
    const f = el.querySelector("[data-a=follow]"); f.hidden = !running(); f.setAttribute("aria-pressed", V.follow);
    el.querySelector("[data-a=marks]").setAttribute("aria-pressed", V.marks);
    el.querySelector("[data-a=open]").hidden = running(); el.querySelector("[data-a=close]").hidden = running();
    const strip = el.querySelector(".lp-strip");
    for (const x of all) {
      let b = V.thumbs[x.id];
      if (!b) { b = V.thumbs[x.id] = document.createElement("button"); b.innerHTML = `<img alt="" loading="lazy" src="${url(x.id, 1)}"><span></span><span class="muted"></span>`; b.onclick = () => { V.follow = false; V.zoom = 1; V.at = [0, 0]; show(x.id); paint(); }; strip.appendChild(b); }
      const spans = b.querySelectorAll("span"); spans[0].textContent = label(x); spans[1].textContent = x.done ? [x.rooms && `${x.rooms} rooms`, x.schedules && `${x.schedules} schedules`].filter(Boolean).join(", ") || "Read" : "Reading…"; spans[1].className = x.done ? "muted" : "on";
      b.setAttribute("aria-pressed", x.id === V.sid);
    }
    if (V.follow && V.scrolled !== L.now && V.thumbs[L.now]) { V.scrolled = L.now; strip.scrollLeft = V.thumbs[L.now].offsetLeft - strip.clientWidth / 2; }
  }
  /** Called with every report of the read. host: the page the plan goes on top of. */
  function update(host, pid, job) {
    if (!host || !job.live) return;
    const run = Math.round(job.started || 0);
    if (!V || V.pid !== pid || V.run !== run) { V?.el?.remove(); V = { pid, run, sid: null, follow: true, marks: true, zoom: 1, at: [0, 0], found: null }; }
    V.job = job; if (V.closed) return;
    if (!V.el || !host.contains(V.el)) build(host);
    if (V.follow || !V.sid) show(V.job.live.now); else show(V.sid);
    paint();
  }
  return { update };
})();
