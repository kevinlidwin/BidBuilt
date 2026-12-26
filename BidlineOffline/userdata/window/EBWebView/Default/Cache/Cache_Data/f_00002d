/* Sections and elevations of the building modeler: a line on the plan and the view it opens (app/bimcut.py draws it).
   Loaded before app.js, which owns the model, the tools and every helper used here. */
'use strict';
const secCv = document.querySelector('#sec'), sg = secCv.getContext('2d');
const Q = { s: 10, ox: 60, oy: 400 };      // the view: pixels per foot and where 0,0 sits
const VIEW = { id: null, v: null, img: null, ids: null, pts: [], from: null, line: null, snap: null, mouse: null, wait: false, again: false, colors: true };
const XQ = p => [p[0] * Q.s + Q.ox, Q.oy - p[1] * Q.s], UQ = p => [(p[0] - Q.ox) / Q.s, (Q.oy - p[1]) / Q.s];
const cutOne = i => i?.startsWith('cut:') ? S.model.cuts?.find(c => 'cut:' + c.id === i) : null;      // a section line, by its place in the selection
// A section can step sideways: jogs are [feet from a, feet away from the eye], each from there on (bimcut.py)
const cutU = c => { const L = D(c.a, c.b) || 1; return [(c.b[0] - c.a[0]) / L, (c.b[1] - c.a[1]) / L]; }, cutAt2 = (c, u, w) => { const d = cutU(c); return [c.a[0] + d[0] * u - d[1] * w, c.a[1] + d[1] * u + d[0] * w]; };
const cutWay = c => { const out = [c.a], L = D(c.a, c.b); let w = 0; for (const [u, d] of c.jogs || []) { out.push(cutAt2(c, u, w), cutAt2(c, u, d)); w = d; } out.push(w ? cutAt2(c, L, w) : c.b); return out; };
function cutHandles(c) { const L = D(c.a, c.b), W = cutWay(c), out = [['a', c.a], ['b', W[W.length - 1]]]; let w = 0; (c.jogs || []).forEach(([u, d], i) => { const n = c.jogs[i + 1]?.[0] ?? L; out.push(['ju' + i, cutAt2(c, u, (w + d) / 2)], ['jw' + i, cutAt2(c, (u + n) / 2, d)]); w = d; }); return out; }
function cutDrag(c, k, p) {      // a corner handle slides the step along the line, the other one moves that part of the cut in or out
  if (k === 'a') { if (D(p, c.b) >= 1) c.a = p; return; }
  if (k === 'b') { const w = c.jogs?.length ? c.jogs[c.jogs.length - 1][1] : 0; for (let i = 0; i < (w ? 4 : 1); i++) { const d = cutU(c), q = [r3(p[0] + d[1] * w), r3(p[1] - d[0] * w)]; if (D(q, c.a) < 1) return; c.b = q; } return; }
  const i = +k.slice(2), J = c.jogs, d = cutU(c), v = [p[0] - c.a[0], p[1] - c.a[1]], L = D(c.a, c.b);
  if (k[1] === 'u') J[i][0] = r3(Math.max((J[i - 1]?.[0] ?? 0) + .5, Math.min((J[i + 1]?.[0] ?? L) - .5, v[0] * d[0] + v[1] * d[1]))); else J[i][1] = r3(v[1] * d[0] - v[0] * d[1]);
}
function cutStep(c) {      // one more step, in the middle of the longest part
  const L = D(c.a, c.b), P = [0, ...(c.jogs || []).map(j => j[0]), L]; let b = 1; P.forEach((u, i) => { if (i && u - P[i - 1] > P[b] - P[b - 1]) b = i; }); if (P[b] - P[b - 1] < 2) return toast('This line is too short for another step.', true);
  const w = b > 1 ? c.jogs[b - 2][1] : 0, off = Math.max(2, Math.round(L / 10)), next = c.jogs?.[b - 1]?.[1]; change(() => { (c.jogs ||= []).splice(b - 1, 0, [r3((P[b] + P[b - 1]) / 2), r3(w + off === next ? w - off : w + off)]); }); if (S.sec !== c.id) toast('Drag the square handles to put the step where you want it.');
}
function cutTurn(c) { if (c.jogs?.length) { const L = D(c.a, c.b), J = c.jogs, z = J[J.length - 1][1], a = cutAt2(c, L, z), b = cutAt2(c, 0, z), off = [0, ...J.map(j => j[1])]; c.jogs = J.map((j, i) => [r3(L - j[0]), r3(z - off[i])]).reverse(); c.a = a.map(r3); c.b = b.map(r3); } else [c.a, c.b] = [c.b, c.a]; }
const throughIt = c => VIEW.id === c.id && VIEW.v ? VIEW.v.sees : S.model.els.some(e => e.kind === 'wall' && cross(c.a, c.b, e.a, e.b)) || [...S.shown].some(id => { const m = S.ref[id]?.move || [0, 0]; return S.ref[id]?.els.some(e => e.kind === 'Wall' && e.box && [[0, 0, 1, 1], [0, 1, 1, 0]].some(([p, q, r, s]) => cross(c.a, c.b, [e.box[p][0] + m[0], e.box[q][1] + m[1]], [e.box[r][0] + m[0], e.box[s][1] + m[1]]))); });
const secTitle = c => c.title || `${throughIt(c) ? 'Section' : 'Elevation'} ${c.name}`;

const SECTOOLS = ['select', 'measure', 'dim', 'note', 'detail'];      // tools that work in a section too

// ---------------------------------------------------------------- notes and dimensions on a view (bimnotes.py keeps them tied)
// They are kept as places in the building, [x, y, height], so a line that is moved or turned around takes them along
const inCut = (c, p) => { const L = D(c.a, c.b); return [((p[0] - c.a[0]) * (c.b[0] - c.a[0]) + (p[1] - c.a[1]) * (c.b[1] - c.a[1])) / L, p[2]]; };
const fromCut = (c, q) => { const L = D(c.a, c.b), t = q[0] / L; return [r3(c.a[0] + (c.b[0] - c.a[0]) * t), r3(c.a[1] + (c.b[1] - c.a[1]) * t), r3(q[1])]; };
function flat(m) {      // a mark of a section as it lies in the view, ready for the functions that draw marks of a plan
  const c = m.cut && S.model.cuts?.find(x => x.id === m.cut); if (!c) return m; const pt = q => ({ p: inCut(c, q.p), el: q.el || q.lev }); if (m.kind === 'note') return { ...m, p: inCut(c, m.p), ...(m.tip ? { tip: pt(m.tip) } : {}) };
  const pts = m.pts.map(pt), a = pts[0].p, b = pts[pts.length - 1].p, L = D(a, b); return { ...m, pts, u: m.way === 'z' ? [0, 1] : m.way === 'p' && L > .01 ? [(b[0] - a[0]) / L, (b[1] - a[1]) / L] : [1, 0] };
}
const secMarks = () => (S.model.marks_on || []).filter(m => m.cut === S.sec).map(flat);
function onSection(fn) { const a = g, b = X; g = sg; X = XQ; try { return fn(); } finally { g = a; X = b; } }
function moveSecMark(m, d) { const f = flat(m), c = S.model.cuts.find(x => x.id === m.cut); if (m.kind === 'note') m.p = fromCut(c, [f.p[0] + d[0], f.p[1] + d[1]]); else m.off = r3(m.off - d[0] * f.u[1] + d[1] * f.u[0]); }
function secSpot(s, ev) {      // the corner, level, grid line or edge nearest the pointer, with what it belongs to
  const p = UQ(s), v = VIEW.v, r = 10 / Q.s, key = n => { const k = v.els[n]?.[0]; return typeof k === 'string' ? k : undefined; }; let b = null; if (ev?.altKey) return { p, ref: true };
  const put = (q, w, k) => { const d = D(p, q) * w; if (d < r && (!b || d < b.d)) b = { p: [q[0], q[1]], ref: true, d, ...k }; };
  for (const q of VIEW.pts) put(q, .6, { el: key(q[2]) }); for (const l of v.levels) if (p[0] > -40 / Q.s && p[0] < v.wide + 40 / Q.s) put([Math.max(0, Math.min(v.wide, p[0])), l.z], Math.abs(l.z - p[1]) < r && (p[0] < 0 || p[0] > v.wide) ? .01 : 1, { lev: l.id }); for (const x of v.grids) if (p[1] > v.box[1] && p[1] < v.box[3] + 40 / Q.s) put([x.u, p[1]], 1.1, { el: x.id && 'grid:' + x.id });
  for (const [n, x, y, z, w] of v.lines) put(nearest(p, [x, y], [z, w]).q, 1.2, { el: key(n) }); for (const c of v.cut) for (const o of c.rings) o.forEach((q, i) => put(nearest(p, o[(i || o.length) - 1], q).q, 1.2, { el: key(c.n) })); return b || { p };
}
const secPin = (c, q) => ({ p: fromCut(c, q.p), ...(q.el ? { el: q.el } : {}), ...(q.lev ? { lev: q.lev } : {}) });
function secDimFrom(d, p) { const o = dimFrom(d, p); if (!o) return null; const c = S.model.cuts.find(x => x.id === S.sec), way = o.along ? 'p' : Math.abs(o.u[0]) > .5 ? 'x' : 'z'; return { kind: 'dim', cut: S.sec, way, pts: d.map(q => secPin(c, q)), off: o.off }; }
function secClick(s, ev) {
  if (S.tool === 'detail') { const q = secSnap(s, ev); return detClick(q.p); }
  const t = S.tool, d = S.draft, c = S.model.cuts.find(x => x.id === S.sec), m = t === 'dim' ? secSpot(s, ev) : { p: UQ(s) };
  if (t === 'dim') { if (m.ref) { if (!d.some(x => D(x.p, m.p) < .01)) d.push(m); return secDraw(); } if (d.length < 2) return toast(d.length ? 'Click a second corner, edge, level or grid line.' : 'Click a corner, edge, level or grid line first. Alt+click takes any point.'); const o = secDimFrom(d, m.p); if (!o) return toast('Those points are at the same place in that direction.', true); S.draft = []; addMark(o); return secDraw(); }
  if (!d.length && S.opt.arrow !== 'n') { const q = secSpot(s, ev), n = q.ref ? null : secHit(s), k = n == null ? null : VIEW.v.els[n][0]; S.draft = [{ ...q, ...(typeof k === 'string' ? { el: k } : {}) }]; return secDraw(); }
  const tip = d[0]; S.draft = []; const id = addMark({ kind: 'note', cut: S.sec, p: fromCut(c, m.p), text: 'Note', ...(tip ? { tip: secPin(c, tip) } : {}) }); setTool('select'); S.sel = new Set([id]); refresh(); const x = document.querySelector('#side textarea'); if (x) { ev.preventDefault(); setTimeout(() => { x.focus(); x.select(); }, 0); }
}
const secRight = () => Math.max(VIEW.v.wide, ...(S.marks ? secMarks() : []).filter(m => m.kind === 'dim').flatMap(m => dimRows(m).rows.flatMap(r => r.map(x => x[1][0]))));      // level names stand clear of the dimensions
function levelDim() {      // one string of dimensions through every level of the view
  const v = VIEW.v, c = S.model.cuts?.find(x => x.id === S.sec), L = v?.levels.filter(l => l.id) || []; if (!c || L.length < 2) return toast('This view needs two levels to measure between.', true);
  S.sel = new Set([addMark({ kind: 'dim', cut: S.sec, way: 'z', off: r3(46 / Q.s), ...(L.length > 2 ? { total: true } : {}), pts: L.map(l => ({ p: fromCut(c, [0, l.z]), lev: l.id })) })]); setTool('select'); refresh(); fitCut();
}
function secNotes() {      // the marks, and the one being placed
  onSection(() => {
    detPaint(); if (S.marks) for (const m of secMarks()) mark(m, S.sel.has('mk:' + m.id)); const one = S.sel.size === 1 && markOf([...S.sel][0]); if (one?.cut === S.sec && one.tip && S.marks) { const q = X(flat(one).tip.p); g.beginPath(); g.rect(q[0] - 4, q[1] - 4, 8, 8); g.fillStyle = P.paper; g.fill(); g.strokeStyle = P.sel; g.lineWidth = 1.6; g.stroke(); }
    const d = S.draft, m = VIEW.snap; if (!m || !['dim', 'note'].includes(S.tool)) return; g.strokeStyle = P.sel; g.lineWidth = 1.5; const q = X(m.p); g.beginPath(); if (m.ref) g.rect(q[0] - 5, q[1] - 5, 10, 10); else { g.moveTo(q[0] - 6, q[1]); g.lineTo(q[0] + 6, q[1]); g.moveTo(q[0], q[1] - 6); g.lineTo(q[0], q[1] + 6); } g.stroke();
    if (S.tool === 'note') { if (d[0]) { g.beginPath(); g.moveTo(...X(d[0].p)); g.lineTo(...q); g.stroke(); } return; }
    for (const x of d) { g.beginPath(); g.arc(...X(x.p), 4, 0, 7); g.fillStyle = P.sel; g.fill(); } const pts = m.ref && !d.some(x => D(x.p, m.p) < .01) ? [...d, m] : d, o = pts.length > 1 && dimFrom(pts, m.ref ? [m.p[0] - 24 / Q.s, m.p[1] + 24 / Q.s] : m.p); if (o) mark(o, true);
  });
}

// ---------------------------------------------------------------- the line on the plan
function cutLine(c, on, col = on ? P.sel : P.ink) {
  const W = cutWay(c).map(X), a = W[0], b = W[W.length - 1], a0 = X(c.a), b0 = X(c.b), L = Math.hypot(b0[0] - a0[0], b0[1] - a0[1]) || 1, u = [(b0[0] - a0[0]) / L, (b0[1] - a0[1]) / L], n = [u[1], -u[0]], e = Math.min(46, D(W[0], W[1]) / (W.length > 2 ? 1 : 2)), f = Math.min(46, D(b, W[W.length - 2]) / (W.length > 2 ? 1 : 2));
  g.strokeStyle = col; g.lineWidth = 1.6; g.setLineDash([]); g.beginPath(); g.moveTo(...a); g.lineTo(a[0] + u[0] * e, a[1] + u[1] * e); g.moveTo(...b); g.lineTo(b[0] - u[0] * f, b[1] - u[1] * f); W.slice(1, -1).forEach((q, i) => { for (const o of [W[i], W[i + 2]]) { const d = D(q, o) || 1, k = Math.min(9, d); g.moveTo(...q); g.lineTo(q[0] + (o[0] - q[0]) / d * k, q[1] + (o[1] - q[1]) / d * k); } }); g.stroke();
  g.lineWidth = 1; g.globalAlpha = .55; g.setLineDash([14, 5, 3, 5]); g.beginPath(); W.forEach((q, i) => i ? g.lineTo(...q) : g.moveTo(...q)); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
  if (c.depth && on) { const d = c.depth * V.s; g.globalAlpha = .1; g.fillStyle = P.sel; g.beginPath(); W.forEach((q, i) => i ? g.lineTo(...q) : g.moveTo(...q)); [...W].reverse().forEach(q => g.lineTo(q[0] + n[0] * d, q[1] + n[1] * d)); g.fill(); g.globalAlpha = 1; }
  for (const q of [a, b]) {
    g.beginPath(); g.moveTo(q[0] - u[0] * 14, q[1] - u[1] * 14); g.lineTo(q[0] + n[0] * 21, q[1] + n[1] * 21); g.lineTo(q[0] + u[0] * 14, q[1] + u[1] * 14); g.closePath(); g.fillStyle = col; g.fill();
    g.beginPath(); g.arc(...q, 11, 0, 7); g.fillStyle = P.paper; g.fill(); g.lineWidth = 1.6; g.stroke(); text(c.name, q, 11, col, { b: 1, halo: false });
  }
}
function cutLines() { for (const c of S.model.cuts || []) cutLine(c, S.sel.has('cut:' + c.id)); }
function hitCut(p, ends) { const q = X(p); for (const c of S.model.cuts || []) { const W = cutWay(c); if (ends ? [W[0], W[W.length - 1]].some(e => D(X(e), q) < 13) : W.some((e, i) => i && nearest(p, W[i - 1], e).d * V.s < 5)) return 'cut:' + c.id; } return null; }
function newCut(a, b) {
  const had = new Set((S.model.cuts || []).map(c => c.name)); let n = 0, name; do { name = (n > 25 ? String.fromCharCode(64 + Math.floor(n / 26)) : '') + String.fromCharCode(65 + n % 26); n++; } while (had.has(name));
  // it looks to the left of the way it was drawn, unless the whole building is on the other side
  const pts = S.model.els.flatMap(e => e.host || e.stair ? [] : pts0(e)); for (const id of S.shown) { const l = S.under[id]?.lines || {}, m = S.ref[id]?.move || [0, 0]; if (!pts.length) for (const e of S.ref[id]?.els || []) if (e.kind === 'Wall' && e.box) pts.push([e.box[0][0] + m[0], e.box[0][1] + m[1]]); void l; }
  const side = pts.map(p => (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])), L = D(a, b); if (pts.length && side.every(x => x < L * .5)) [a, b] = [b, a];
  const id = 'c' + Date.now().toString(36); change(m => { (m.cuts ||= []).push({ id, name, a, b }); }); setTool('select'); S.sel = new Set(['cut:' + id]); if (S.view === '3d') setView('split'); openCut(id);
}
const cutProps = c => `<section><h3>${esc(secTitle(c))}</h3>${row('Letter', inp('cname', c.name))}${row('Title', inp('ctitle', c.title || '', VIEW.id === c.id && VIEW.v ? secTitle({ ...c, title: '' }) : 'Section or elevation'))}${row('Sees as far as', inp('cdepth', c.depth ? ft(c.depth) : '', 'everything behind'))}${(c.jogs || []).map((j, i) => `<div class="fr"><span>Step ${i + 1}</span><span style="display:grid;grid-template-columns:1fr 1fr 22px;gap:4px;align-items:center"><input type="text" data-p="cj${i}u" value="${esc(ft(j[0]))}" aria-label="Step ${i + 1}, distance along the line" title="Distance along the line"><input type="text" data-p="cj${i}w" value="${esc(ft(j[1]))}" aria-label="Step ${i + 1}, distance away from the viewer" title="How far the cut moves away from the viewer"><button class="x" data-rx="cj${i}" aria-label="Remove step ${i + 1}">×</button></span></div>`).join('')}<div class="btns">${S.sec === c.id ? '<button class="sh-btn sm" data-a="cutplan">Back to the plan</button>' : '<button class="sh-btn sm primary" data-a="cutopen">Open view</button>'}<button class="sh-btn sm" data-a="cutturn">Look the other way</button><button class="sh-btn sm" data-a="cutstep">Add a step</button><button class="sh-btn sm" data-a="cutprint">Print to PDF</button><button class="sh-btn sm danger" data-a="del">Delete</button></div></section>`;
const cutList = () => `<section><h3>Sections and elevations <button data-a="cutnew">Add</button></h3>${!(S.model.cuts || []).some(c => /^(South|East|North|West) elevation$/.test(c.title || '')) && S.model.els.some(e => e.kind === 'wall') ? '<button class="sh-btn sm" data-a="cutfour" style="margin-bottom:8px">Add all four elevations</button>' : ''}${(S.model.cuts || []).map(c => `<div class="rf" style="display:flex"><button class="lnk" style="flex:1;text-align:left" data-cv="${esc(c.id)}"${S.sec === c.id ? ' aria-current="true"' : ''}>${esc(secTitle(c))}</button><button class="x" data-cx="${esc(c.id)}" aria-label="Delete ${esc(secTitle(c))}">×</button></div>`).join('') || '<p>Draw a line on the plan to see the building cut there, or from outside.</p>'}</section>`;
function cutField(k, v) {
  const c = cutOne([...S.sel][0]); if (!c) return; if (k === 'cname') { if (!v.trim()) return side(); return change(() => { c.name = v.trim().slice(0, 4); }); }
  if (k === 'ctitle') return change(() => { if (v.trim()) c.title = v.trim().slice(0, 60); else delete c.title; });
  if (k.startsWith('cj')) { const n = feet(v), i = +k.slice(2, -1), L = D(c.a, c.b), u = k.endsWith('u'); if (n == null || Number.isNaN(n) || u && !(n > (c.jogs[i - 1]?.[0] ?? 0) && n < (c.jogs[i + 1]?.[0] ?? L))) { toast(u ? 'A step lies between the ones beside it, inside the line.' : 'Type a length such as 4\'6. A minus sign moves the cut toward you.', true); return side(); } return change(() => { c.jogs[i][u ? 0 : 1] = r3(n); }); }
  const n = v.trim() ? feet(v) : null; if (n !== null && !(n >= .5)) { toast('Type a length such as 12\'6, or leave it empty to see everything behind.', true); return side(); } change(() => { if (n) c.depth = n; else delete c.depth; });
}
const cutActs = {
  cutfour: () => {
    const P = S.model.els.filter(e => ['wall', 'roof', 'floor'].includes(e.kind)).flatMap(e => e.a ? [e.a, e.b] : e.poly || []), k = i => P.map(p => p[i]), g = 4, o = 9, x = Math.min(...k(0)), y = Math.min(...k(1)), X1 = Math.max(...k(0)), Y1 = Math.max(...k(1)), t = Date.now().toString(36);
    const used = new Set((S.model.cuts || []).map(c => c.name)), free = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('').filter(n => !used.has(n)); change(m => { m.cuts = [...(m.cuts || []), ...[[[x - g, y - o], [X1 + g, y - o]], [[X1 + o, y - g], [X1 + o, Y1 + g]], [[X1 + g, Y1 + o], [x - g, Y1 + o]], [[x - o, Y1 + g], [x - o, y - g]]].map(([a, b], i) => ({ id: `c${t}${i}`, name: free[i] || String(i + 1), title: `${['South', 'East', 'North', 'West'][i]} elevation`, a: a.map(r3), b: b.map(r3) }))]; }); toast('South, east, north and west elevations are in the list, and print with the sheets.');
  },
  cutstep: () => cutStep(cutOne([...S.sel][0])),
  cutopen: () => openCut(cutOne([...S.sel][0]).id), cutplan: () => closeCut(), cutnew: () => { closeCut(); setTool('cut'); }, cutprint: () => printCut(cutOne([...S.sel][0]).id),
  cutturn: () => { const c = cutOne([...S.sel][0]); change(m => { cutTurn(c); for (const x of m.marks_on || []) if (x.cut === c.id && x.kind === 'dim' && x.way !== 'x') x.off = -x.off; }); VIEW.refit = true; },
};

// ---------------------------------------------------------------- the view
function openCut(id) { if (S.view === '3d') setView('split'); S.sec = id; Object.assign(VIEW, { id: null, v: null, img: null, ids: null, pts: [], from: null, line: null, snap: null, colors: VIEW.colors }); S.draft = []; if (!SECTOOLS.includes(S.tool)) setTool('select'); cv.hidden = true; secCv.hidden = false; S.rsel = null; S.sel = new Set(['cut:' + id]); refresh(); secLoad(true); }
function closeCut() { if (!S.sec) return; S.sec = null; S.draft = []; cv.hidden = false; secCv.hidden = true; refresh(); }
const cutAsk = (id, more) => ({ pid, model: S.model, id, ...(S.by ? { by: S.by } : {}), hid: [...S.hid].filter(i => !i.includes(':')).concat(Object.values(E).filter(e => S.hideKinds.has(KN[e.kind])).map(e => e.id)), hide: [...S.hideKinds], refs: [...S.shown].map(r => ({ id: r, move: S.ref[r]?.move || [0, 0, 0], hid: [...S.hid].filter(i => i.startsWith(r + ':')).map(i => Number(i.split(':')[1])) })), ...more });
async function secLoad(fit) {      // asks for the view again; while one is on its way the next waits
  if (!S.sec) return; if (!S.model.cuts?.some(c => c.id === S.sec)) return closeCut(); const ask = JSON.stringify({ ...cutAsk(S.sec), model: { ...S.model, marks_on: undefined, tags: undefined, views: undefined, details: undefined } }); if (!fit && VIEW.id === S.sec && VIEW.ask === ask && !VIEW.wait) return secDraw(); if (VIEW.wait) { VIEW.again = true; return; } VIEW.wait = true; VIEW.ask = ask; secDraw();
  const id = S.sec; try {
    const v = await api('/api/modeler/cut', { json: cutAsk(id) }), pic = s => s ? new Promise(ok => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = 'data:image/png;base64,' + s; }) : null, [img, ids] = await Promise.all([pic(v.img), pic(v.ids)]);
    if (S.sec === id) {
      const first = VIEW.id !== id; Object.assign(VIEW, { id, v, img, ids: null }); if (ids) { const c = document.createElement('canvas'); c.width = ids.width; c.height = ids.height; const k = c.getContext('2d', { willReadFrequently: true }); k.imageSmoothingEnabled = false; k.drawImage(ids, 0, 0); VIEW.ids = k; }
      const p = {}; for (const [n, a, b, c, d] of v.lines) { p[a + ',' + b] ||= [a, b, n]; p[c + ',' + d] ||= [c, d, n]; } for (const c of v.cut) for (const r of c.rings) for (const q of r) p[q] = [...q, c.n]; VIEW.pts = Object.values(p); if (fit || first || VIEW.refit) { VIEW.refit = false; fitCut(); } if (!/INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName) || !document.querySelector('#side').contains(document.activeElement)) side(); bar2(); bottom();
    }
  } catch (x) { VIEW.ask = null; if (S.sec === id) toast(x.message, true); }
  VIEW.wait = false; if (VIEW.again) { VIEW.again = false; secLoad(); } secDraw();
}
function fitCut() { const v = VIEW.v; if (!v) return; const w = secCv.clientWidth || 600, h = secCv.clientHeight || 500, ms = S.marks ? secMarks() : [], ds = ms.flatMap(m => m.kind === 'dim' ? dimRows(m).rows.flatMap(r => r.map(x => x[1])) : [m.p]), zs = [...v.levels.map(l => l.z), ...ds.map(p => p[1])], lo = Math.min(v.box[1], ...zs), hi = Math.max(v.box[3], ...zs), x0 = Math.min(0, ...ds.map(p => p[0])), wide = Math.max(v.wide, ...ds.map(p => p[0])) - x0; Q.s = Math.max(.2, Math.min(80, Math.min((w - 170) / wide, (h - 150) / Math.max(4, hi - lo)))); Q.ox = 40 + (w - 170 - wide * Q.s) / 2 - x0 * Q.s; Q.oy = h / 2 + 24 + (lo + hi) / 2 * Q.s; secDraw(); }
let secNeed = false; function secDraw() { if (!secNeed && S.sec) { secNeed = true; requestAnimationFrame(() => { secNeed = false; if (S.sec) secPaint(); }); } }
function secText(t, p, size, color, o = {}) { sg.font = `${o.b ? 600 : 400} ${size}px "Segoe UI",system-ui,sans-serif`; sg.textAlign = o.a || 'center'; sg.textBaseline = 'middle'; sg.lineWidth = 3.500; sg.strokeStyle = P.paper; sg.lineJoin = 'round'; if (o.halo !== false) sg.strokeText(t, ...p); sg.fillStyle = color; sg.fillText(t, ...p); }
const secKey = n => { const k = VIEW.v.els[n]?.[0]; return Array.isArray(k) ? k.join(':') : k; };
function secOn(n) { const k = secKey(n); return S.sel.has(k) || !!S.rsel && S.rsel.join(':') === k; }
function secPaint() {
  const w = secCv.clientWidth, h = secCv.clientHeight, k = Math.min(2, devicePixelRatio || 1), v = VIEW.v; if (w < 2) return; if (secCv.width !== Math.round(w * k) || secCv.height !== Math.round(h * k)) { secCv.width = Math.round(w * k); secCv.height = Math.round(h * k); }
  pens(); sg.setTransform(k, 0, 0, k, 0, 0); sg.fillStyle = P.paper; sg.fillRect(0, 0, w, h); if (!v || VIEW.id !== S.sec) return secText('Drawing the view', [w / 2, h / 2], 13, P.soft);
  const zs = v.levels.map(l => l.z), top = XQ([0, Math.max(v.box[3], ...zs)])[1] - 26, bot = XQ([0, v.box[1]])[1] + 10, right = XQ([secRight(), 0])[0];
  const seg = (a, b) => { sg.moveTo(...a); sg.lineTo(...b); };
  if (VIEW.colors && VIEW.img) { const a = XQ([v.ibox[0], v.ibox[3]]), b = XQ([v.ibox[2], v.ibox[1]]); sg.globalAlpha = dark() ? .75 : .8; sg.imageSmoothingEnabled = true; sg.drawImage(VIEW.img, a[0], a[1], b[0] - a[0], b[1] - a[1]); sg.globalAlpha = 1; }
  sg.lineCap = 'round'; const line = (on) => { sg.beginPath(); for (const [n, a, b, c, d] of v.lines) if (secOn(n) === on) seg(XQ([a, b]), XQ([c, d])); sg.strokeStyle = on ? P.sel : VIEW.colors ? dark() ? '#0B1318' : '#1D2A33' : P.ink; sg.lineWidth = on ? 2 : Math.max(.45, Math.min(1, Q.s / 14)); sg.stroke(); }; line(false);
  for (const c of v.cut) { const on = secOn(c.n); sg.beginPath(); for (const r of c.rings) { r.forEach((p, i) => { const q = XQ(p); if (i) sg.lineTo(...q); else sg.moveTo(...q); }); sg.closePath(); } sg.fillStyle = P.paper; sg.fill('evenodd'); sg.fillStyle = on ? P.sel : c.c; sg.globalAlpha = on ? .6 : VIEW.colors ? 1 : .55; sg.fill('evenodd'); sg.globalAlpha = 1; sg.strokeStyle = on ? P.sel : P.ink; sg.lineWidth = Math.max(1, Math.min(2, Q.s / 9)); sg.lineJoin = 'miter'; if (v.jogs) { const J = v.jogs, flat = (a, b) => Math.abs(a[0] - b[0]) < .002 && J.some(u => Math.abs(u - a[0]) < .002); sg.beginPath(); for (const r of c.rings) r.forEach((p, i) => { const q = r[(i || r.length) - 1]; if (!flat(p, q)) seg(XQ(q), XQ(p)); }); } sg.stroke(); }
  if (v.jogs) { sg.beginPath(); for (const u of v.jogs) for (const [z, s] of [[v.box[3], -1], [v.box[1], 1]]) { const q = XQ([u, z]); seg([q[0], q[1] + s * 5], [q[0], q[1] + s * 17]); } sg.strokeStyle = P.ink; sg.lineWidth = 1.6; sg.stroke(); }      // where the cut steps
  if (v.loose.length) { sg.beginPath(); for (const [, a, b, c, d] of v.loose) seg(XQ([a, b]), XQ([c, d])); sg.strokeStyle = P.ink; sg.lineWidth = 1.4; sg.stroke(); } line(true);
  for (const x of v.grids) { const q = XQ([x.u, 0])[0]; sg.beginPath(); seg([q, top], [q, bot]); sg.setLineDash([16, 4, 3, 4]); sg.strokeStyle = P.gl; sg.lineWidth = 1; sg.stroke(); sg.setLineDash([]); sg.beginPath(); sg.arc(q, top - 12, 12, 0, 7); sg.fillStyle = P.paper; sg.fill(); sg.stroke(); secText(x.name, [q, top - 12], 11, P.gl, { b: 1, halo: false }); }
  let had = []; for (const l of [...v.levels].sort((x, y) => (y.id ? 1 : 0) - (x.id ? 1 : 0))) { const z = VIEW.drag?.id === l.id ? VIEW.drag.z : l.z, y = XQ([0, z])[1], on = VIEW.drag?.id === l.id; sg.beginPath(); seg([XQ([0, 0])[0] - 24, y], [right + 34, y]); sg.setLineDash([12, 4, 3, 4]); sg.strokeStyle = on ? P.sel : P.soft; sg.lineWidth = on ? 1.8 : 1; sg.stroke(); sg.setLineDash([]); if (had.some(q => Math.abs(q - y) < 27)) continue; had.push(y); secText(l.name, [right + 40, y - 7], 11.5, on ? P.sel : P.ink, { b: 1, a: 'left' }); secText(ft(z), [right + 40, y + 7], 11, on ? P.sel : P.soft, { a: 'left' }); }
  VIEW.taken = onSection(secTags) || []; for (const r of v.rooms) { const hw = r.name.length * 3.4 + 3; if (r.w * Q.s > hw * 2) secText(r.name, roomSpot(XQ([r.u, r.z]), hw, 8, r.w * Q.s, Q.s, VIEW.taken), 12, P.ink, { b: 1 }); }
  secNotes(); const m = VIEW.snap, tape = VIEW.from && m ? [VIEW.from, m.p] : VIEW.line; if (tape) { const [a, b] = tape.map(XQ); sg.beginPath(); seg(a, b); sg.strokeStyle = P.sel; sg.lineWidth = 2; sg.stroke(); for (const q of [a, b]) { sg.beginPath(); sg.arc(...q, 3.500, 0, 7); sg.fillStyle = P.sel; sg.fill(); } secText(ft(D(...tape)), [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 12], 13, P.sel, { b: 1 }); }
  if (m && (S.tool === 'measure' || S.tool === 'detail')) { const q = XQ(m.p); sg.beginPath(); if (m.on) sg.rect(q[0] - 5, q[1] - 5, 10, 10); else { seg([q[0] - 6, q[1]], [q[0] + 6, q[1]]); seg([q[0], q[1] - 6], [q[0], q[1] + 6]); } sg.strokeStyle = P.sel; sg.lineWidth = 1.5; sg.stroke(); }
  let s = 1; for (const x of [1, 2, 5, 10, 20, 50, 100, 200, 500]) { s = x; if (x * Q.s > 60) break; } sg.beginPath(); sg.moveTo(14, h - 19); sg.lineTo(14, h - 14); sg.lineTo(14 + s * Q.s, h - 14); sg.lineTo(14 + s * Q.s, h - 19); sg.strokeStyle = P.soft; sg.lineWidth = 1.5; sg.stroke(); secText(`${s} ft`, [14 + s * Q.s + 18, h - 17], 11, P.soft); if (VIEW.wait) secText('Updating', [w - 40, h - 17], 11, P.soft);
}
function secHit(s) {      // what is under the pointer: something cut first, then what shows behind
  const v = VIEW.v, p = UQ(s); if (!v) return null; for (const c of [...v.cut].reverse()) { let c2 = false; for (const r of c.rings) if (inside(p, r)) c2 = !c2; if (c2) return c.n; }
  if (VIEW.ids) { const b = v.ibox, cw = VIEW.ids.canvas.width, ch = VIEW.ids.canvas.height, x = Math.floor((p[0] - b[0]) / (b[2] - b[0]) * cw), y = Math.floor((b[3] - p[1]) / (b[3] - b[1]) * ch); if (x >= 0 && y >= 0 && x < cw && y < ch) { const d = VIEW.ids.getImageData(x, y, 1, 1).data, n = d[0] + d[1] * 256 + d[2] * 65536; if (n) return n - 1; } } return null;
}
function secSnap(s, ev) { const p = UQ(s); let b = null, r = 11 / Q.s; if (!ev?.altKey) for (const q of VIEW.pts) { const d = D(p, q); if (d < r) { r = d; b = q; } } if (b) return { p: [b[0], b[1]], on: true }; const f = VIEW.from; if (f && !ev?.shiftKey) { if (Math.abs(p[0] - f[0]) * Q.s < 7) p[0] = f[0]; else if (Math.abs(p[1] - f[1]) * Q.s < 7) p[1] = f[1]; } return { p }; }
const secLevel = s => { const v = VIEW.v; if (!v) return null; const x = XQ([secRight(), 0])[0]; return s[0] > x + 24 && s[0] < x + 150 ? v.levels.find(l => l.id && Math.abs(XQ([0, l.z])[1] - s[1]) < 12) : null; };      // a level's name can be dragged
let secGrab = null; const secAt = ev => { const r = secCv.getBoundingClientRect(); return [ev.clientX - r.left, ev.clientY - r.top]; };
secCv.addEventListener('contextmenu', e => e.preventDefault());
secCv.addEventListener('pointerdown', ev => {
  secCv.focus({ preventScroll: true }); const s = secAt(ev); secCv.setPointerCapture(ev.pointerId); if (ev.button) { secGrab = { pan: s, ox: Q.ox, oy: Q.oy }; return; } if (!VIEW.v) return;
  if (S.tool === 'measure') { const m = secSnap(s, ev); if (!VIEW.from) { VIEW.from = m.p; VIEW.line = null; } else { const a = VIEW.from, b = m.p; VIEW.from = null; VIEW.line = [a, b]; toast(`${ft(D(a, b))}, ${ft(Math.abs(b[0] - a[0]))} across and ${ft(Math.abs(b[1] - a[1]))} up`); } return secDraw(); }
  if (S.tool !== 'select') return secClick(s, ev);
  const one = S.sel.size === 1 && markOf([...S.sel][0]), tip = S.marks && one?.cut === S.sec && one.tip && D(XQ(flat(one).tip.p), s) < 9, mk = tip ? 'mk:' + one.id : onSection(() => hitMark(UQ(s), secMarks(), Q.s));
  if (mk) { S.rsel = null; S.sel = new Set([mk]); VIEW.hold = { tip, id: mk, s0: s, before: JSON.stringify(S.model) }; return refresh(); }
  const now = S.sel.size === 1 && detOne([...S.sel][0]), hd = now?.cut === S.sec && detPts(now).find(([, p]) => D(XQ(p), s) < 9), dt = hd ? 'dt:' + now.id : onSection(() => detHit(UQ(s), Q.s));
  if (dt) { S.rsel = null; S.sel = new Set([dt]); VIEW.hold = { det: hd ? hd[0] : 'all', id: dt, s0: s, before: JSON.stringify(S.model) }; return refresh(); }
  const l = secLevel(s); if (l && S.model.levels.some(x => x.id === l.id)) { VIEW.drag = { id: l.id, z: l.z, z0: l.z, s0: s }; return secDraw(); }
  const n = secHit(s), k = n == null ? null : VIEW.v.els[n][0]; if (Array.isArray(k)) { S.sel.clear(); S.rsel = [...k]; } else { S.rsel = null; if (!k) { S.sel = new Set(['cut:' + S.sec]); secGrab = { pan: s, ox: Q.ox, oy: Q.oy }; } else if (ev.shiftKey || ev.ctrlKey) { S.sel.delete('cut:' + S.sec); S.sel.has(k) ? S.sel.delete(k) : S.sel.add(k); } else S.sel = new Set([k]); } refresh();
});
secCv.addEventListener('pointermove', ev => {
  const s = secAt(ev); VIEW.mouse = UQ(s); if (secGrab) { Q.ox = secGrab.ox + s[0] - secGrab.pan[0]; Q.oy = secGrab.oy + s[1] - secGrab.pan[1]; return secDraw(); }
  if (VIEW.drag) { const z = VIEW.drag.z0 - (s[1] - VIEW.drag.s0[1]) / Q.s; VIEW.drag.z = Math.round(z * (ev.shiftKey ? 1 : 12)) / (ev.shiftKey ? 1 : 12); return secDraw(); }
  const hd = VIEW.hold; if (hd) { if (!hd.live && D(s, hd.s0) < 5) return; hd.live = true; S.model = JSON.parse(hd.before); index(); if (hd.det) { const o = detOne(hd.id), q = secSnap(s, ev).p; if (hd.det === 'all') detMove(o, [(s[0] - hd.s0[0]) / Q.s, (hd.s0[1] - s[1]) / Q.s]); else detDrag(o, hd.det, q); return secDraw(); } const m = markOf(hd.id); if (hd.tip) { const c = S.model.cuts.find(x => x.id === S.sec), q = secSpot(s, ev), n = q.ref ? null : secHit(s), k = n == null ? null : VIEW.v.els[n][0]; m.tip = secPin(c, { ...q, ...(typeof k === 'string' ? { el: k } : {}) }); } else moveSecMark(m, [(s[0] - hd.s0[0]) / Q.s, (hd.s0[1] - s[1]) / Q.s]); return secDraw(); }
  if (['dim', 'note'].includes(S.tool)) { VIEW.snap = VIEW.v && (S.tool === 'dim' ? secSpot(s, ev) : { p: UQ(s) }); secCv.style.cursor = 'crosshair'; secDraw(); return bottom(); }
  if (S.tool === 'measure' || S.tool === 'detail') { VIEW.snap = VIEW.v && secSnap(s, ev); secCv.style.cursor = 'crosshair'; secDraw(); } else secCv.style.cursor = secLevel(s) ? 'ns-resize' : secHit(s) != null ? 'pointer' : 'default'; bottom();
});
secCv.addEventListener('pointerup', () => { const hd = VIEW.hold; VIEW.hold = null; if (hd?.live) { detTidy(); const now = S.model; S.model = JSON.parse(hd.before); change(m => { Object.assign(m, now); }); } secGrab = null; const d = VIEW.drag; VIEW.drag = null; if (d && Math.abs(d.z - d.z0) > .01) change(m => { m.levels.find(l => l.id === d.id).elev = r3(d.z); m.levels.sort((a, b) => a.elev - b.elev); }); secDraw(); });
secCv.addEventListener('pointerleave', () => { VIEW.snap = null; secDraw(); });
secCv.addEventListener('wheel', ev => { ev.preventDefault(); const s = secAt(ev), p = UQ(s); Q.s = Math.max(.15, Math.min(240, Q.s * Math.exp(-ev.deltaY * .0014))); Q.ox = s[0] - p[0] * Q.s; Q.oy = s[1] + p[1] * Q.s; secDraw(); }, { passive: false });
new ResizeObserver(() => { if (typeof S !== 'undefined') secDraw(); }).observe(secCv);
async function printCut(id) {
  const c = S.model.cuts.find(x => x.id === id); toast('Making the PDF'); try { const r = await fetch('/api/modeler/cut', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cutAsk(id, { pdf: true })) }); if (!r.ok) throw new Error((await r.json()).error); const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = `${secTitle(c)}.pdf`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 20000); } catch (x) { toast(x.message || 'The PDF could not be made.', true); }
}
