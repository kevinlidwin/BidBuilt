/* A plan to trace (app/bimtrace.py): a drawing sheet, a PDF page or a photo laid under one level, true to scale, to draw over.
   Its rows are kept in model.trace; the picture and the lines the pointer catches come from the server. Loaded before app.js,
   which owns the model and helpers. A trace is never counted or printed. */
'use strict';
const TRACE = { img: {}, seg: {}, say: {}, arc: {} };      // by id: the picture in up to three sizes, its lines, the names of its rooms and the arcs of its doors, in dots
const TRACEDO = { scale: 'Set the scale', move: 'Move it', level: 'Straighten', part: 'Show only a part' };
const traces = () => (S.model?.trace || []).filter(t => t.level === S.level);
const traceNow = () => { const a = traces(); return a.find(t => t.id === S.opt.trace) || a[a.length - 1]; };
const traceDo = () => TRACEDO[S.opt.tracedo] ? S.opt.tracedo : traceNow()?.scaled ? 'move' : 'scale';
const traceBox = t => t.box || [0, 0, t.w, t.h];
const traceOut = (t, u, v) => { const a = t.turn * Math.PI / 180, c = Math.cos(a), s = Math.sin(a); return [t.at[0] + (u * c + v * s) * t.k, t.at[1] + (u * s - v * c) * t.k]; };      // a dot of the picture in the model
const traceIn = (t, p) => { const a = t.turn * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), x = (p[0] - t.at[0]) / t.k, y = (p[1] - t.at[1]) / t.k; return [x * c + y * s, x * s - y * c]; };
const traceCorners = t => { const [a, b, c, d] = traceBox(t); return [[a, b], [c, b], [c, d], [a, d]].map(q => traceOut(t, ...q)); };

function traceGet(t) {      // the picture, at full, half and quarter size so thin lines stay when it is small; light on dark at night
  const key = t.id + (dark() ? 'd' : ''), have = TRACE.img[key]; if (have) return have.length ? have : null; const out = TRACE.img[key] = [], im = new Image();
  im.onload = () => { let from = im, w = im.naturalWidth, h = im.naturalHeight; for (let i = 0; i < 3; i++) { const c = document.createElement('canvas'); c.width = Math.max(1, w); c.height = Math.max(1, h); const x = c.getContext('2d'); if (!i && dark()) x.filter = 'invert(1)'; x.drawImage(from, 0, 0, c.width, c.height); out.push(c); from = c; w = Math.round(w / 2); h = Math.round(h / 2); } draw(); };
  im.onerror = () => { toast(`The picture of ${t.name} is not in this project any more. Remove it and add it again.`, true); }; im.src = `/api/projects/${pid}/model/picture/${t.id}`; return null;
}
function traceLines(t) {
  if (TRACE.seg[t.id]) return TRACE.seg[t.id]; TRACE.seg[t.id] = [];
  api(`/api/projects/${pid}/model/trace/${t.id}`).then(j => { TRACE.seg[t.id] = Float32Array.from(j.lines); TRACE.say[t.id] = j.names || []; TRACE.arc[t.id] = j.arcs || []; }).catch(() => { /* a picture without lines is drawn over by eye */ }); return TRACE.seg[t.id];
}
function tracePaint() {
  for (const t of traces()) {
    if (t.off) continue; traceLines(t); const im = traceGet(t); if (!im) continue; const z = t.k * V.s * Math.min(2, devicePixelRatio || 1), n = z < .3 ? 2 : z < .6 ? 1 : 0, c = im[n], f = c.width / t.w, [x0, y0, x1, y1] = traceBox(t), q = X(t.at);
    g.save(); g.globalAlpha = t.fade; g.globalCompositeOperation = dark() ? 'screen' : 'multiply'; g.translate(q[0], q[1]); g.rotate(-t.turn * Math.PI / 180); g.scale(t.k * V.s, t.k * V.s); g.imageSmoothingQuality = 'medium'; g.drawImage(c, x0 * f, y0 * f, (x1 - x0) * f, (y1 - y0) * f, x0, y0, x1 - x0, y1 - y0); g.restore();
  }
}
function traceNear(p, r) {      // what the pointer can catch on the plans laid here: points as {p, w} (a corner counts nearer than the lone end of a dimension line), and the lines that pass by
  const segs = [], pts = [];
  for (const t of traces()) { if (t.off) continue; const L = traceLines(t), q = traceIn(t, p), d = r / t.k, [x0, y0, x1, y1] = traceBox(t); if (q[0] < x0 - d || q[0] > x1 + d || q[1] < y0 - d || q[1] > y1 + d) continue;
    for (let i = 0; i < L.length; i += 4) { const a = L[i], b = L[i + 1], c = L[i + 2], e = L[i + 3]; if (Math.min(a, c) > q[0] + d || Math.max(a, c) < q[0] - d || Math.min(b, e) > q[1] + d || Math.max(b, e) < q[1] - d || Math.abs(a - c) + Math.abs(b - e) < 9) continue; if (nearest(q, [a, b], [c, e]).d <= d) segs.push([traceOut(t, a, b), traceOut(t, c, e)]); } }
  if (segs.length > 90) { segs.sort((a, b) => D(...b) - D(...a)); segs.length = 90; }
  const way = s => { const l = D(...s) || 1; return [(s[1][0] - s[0][0]) / l, (s[1][1] - s[0][1]) / l]; }, put = (q, w) => { if (D(p, q) < r) pts.push({ p: q, w }); };
  if (S.tool === 'wall' && !faceNow()) {      // a wall measured to its middle: the middle of two lines a wall's thickness apart
    const mid = []; for (let i = 0; i < segs.length; i++) for (let j = i + 1; j < segs.length; j++) { const u = way(segs[i]), v = way(segs[j]); if (Math.abs(u[0] * v[1] - u[1] * v[0]) > .01) continue; const o = segs[i][0], on = q => (q[0] - o[0]) * u[0] + (q[1] - o[1]) * u[1], off = q => (q[1] - o[1]) * u[0] - (q[0] - o[0]) * u[1], h = off(segs[j][0]); if (Math.abs(h) < .2 || Math.abs(h) > 1.4) continue;
      const A = [on(segs[i][0]), on(segs[i][1])], C = [on(segs[j][0]), on(segs[j][1])].sort((x, y) => x - y), lo = Math.max(A[0], C[0]), hi = Math.min(A[1], C[1]), at = on(p), k = Math.abs(off(p) - h / 2); if (hi - lo < 1 || at < lo - 1.5 || at > hi + 1.5 || k > Math.abs(h) / 2 + .3) continue; const m = x => [o[0] + u[0] * x - u[1] * h / 2, o[1] + u[1] * x + u[0] * h / 2]; mid.push([m(lo), m(hi)]); }
    if (mid.length) { const met = []; mid.forEach((s, i) => { mid.slice(i + 1).forEach(z => { const a = way(s), b = way(z); if (Math.abs(a[0] * b[1] - a[1] * b[0]) < .3) return; const q = cross([s[0][0] - a[0], s[0][1] - a[1]], [s[1][0] + a[0], s[1][1] + a[1]], [z[0][0] - b[0], z[0][1] - b[1]], [z[1][0] + b[0], z[1][1] + b[1]]); if (q) { met.push(q); put(q, .4); } }); }); for (const s of mid) for (const q of s) if (!met.some(m => D(m, q) < 1)) put(q, .5); return { pts, segs: mid }; }
  }
  for (let i = 0; i < segs.length; i++) { const u = way(segs[i]); let met = [0, 0]; for (let j = 0; j < segs.length; j++) if (j !== i) { const v = way(segs[j]); if (Math.abs(u[0] * v[1] - u[1] * v[0]) < .3) continue; [0, 1].forEach(k => { if (nearest(segs[i][k], ...segs[j]).d < .03) met[k] = 1; }); if (j > i) { const q = cross(...segs[i], ...segs[j]); if (q) put(q, .5); } } [0, 1].forEach(k => put(segs[i][k], met[k] ? .5 : 1.3)); }
  return { pts, segs };
}
function traceGap(e, p, s) {      // the opening drawn in wall e at p, s along it: where its middle is and how wide it is, from the short lines at its sides
  const w = wAt(e, s), u = w.u, th = S.T[e.type].thick / 12, L = wLen(e), at = []; if (e.bulge) return null;
  for (const t of traces()) { if (t.off) continue; const Q = traceLines(t), c = traceIn(t, w.p), d = 11 / t.k; for (let i = 0; i < Q.length; i += 4) { if (Math.abs(Q[i] - c[0]) > d || Math.abs(Q[i + 1] - c[1]) > d) continue; const a = traceOut(t, Q[i], Q[i + 1]), b = traceOut(t, Q[i + 2], Q[i + 3]), l = D(a, b); if (l < th * .45 || l > th * 2.6 || Math.abs((b[0] - a[0]) * u[0] + (b[1] - a[1]) * u[1]) > l * .1) continue; const m = [(a[0] + b[0]) / 2 - e.a[0], (a[1] + b[1]) / 2 - e.a[1]], x = m[0] * u[0] + m[1] * u[1]; if (Math.abs(m[1] * u[0] - m[0] * u[1]) < th * .8 && x > .1 && x < L - .1) at.push(x); } }
  const lo = Math.max(...at.filter(x => x <= s)), hi = Math.min(...at.filter(x => x > s)), g = hi - lo; return g >= 1.4 && g <= 20 ? { at: r3((lo + hi) / 2), w: Math.round(g * 24) / 24 } : null;
}
function traceDoor(e, at) {      // which way the door drawn at a place in wall e opens, as its flip: its arc runs from the far side of the opening to the tip of the open leaf. The arcs of a pair meet in the middle
  const gap = e && !e.bulge && traces().some(t => !t.off && TRACE.arc[t.id]?.length) ? traceGap(e, wAt(e, at).p, at) : null; if (!gap || Math.abs(gap.at - at) > .3) return null; const c = wAt(e, gap.at), u = c.u, n = [-u[1], u[0]], W = gap.w, th = S.T[e.type].thick / 24, own = q => [(q[0] - c.p[0]) * u[0] + (q[1] - c.p[1]) * u[1], (q[0] - c.p[0]) * n[0] + (q[1] - c.p[1]) * n[1]]; let best = null; const two = [];
  for (const t of traces()) { if (t.off) continue; const A = TRACE.arc[t.id] || []; for (let i = 0; i < A.length; i += 4) { const p = own(traceOut(t, A[i], A[i + 1])), q = own(traceOut(t, A[i + 2], A[i + 3])); if (Math.abs(p[0]) > W * 1.7) continue; for (const [mid, tip] of [[p, q], [q, p]]) if (Math.abs(mid[0]) < W * .1 && Math.abs(mid[1]) < th + .4 && Math.abs(tip[0]) < W * .7 && Math.abs(tip[1]) > W * .15 && Math.abs(Math.hypot(Math.abs(tip[0]) - W / 2, Math.max(0, Math.abs(tip[1]) - th)) - W / 2) < W * .16) two.push([Math.sign(tip[0]), Math.sign(tip[1])]);
    for (const [far, tip] of [[p, q], [q, p]]) for (const h of [-1, 1]) { const s = Math.sign(tip[1]), hinge = [h * W / 2, Math.abs(far[1]) < .1 ? 0 : s * th]; if (Math.abs(tip[1]) < W * .3) continue; const miss = Math.abs(far[0] + h * W / 2) + Math.max(0, Math.abs(far[1]) - th - .1) + Math.min(...[hinge[1], s * th, 0].map(y => Math.abs(Math.hypot(tip[0] - hinge[0], tip[1] - y) - W))); if (miss < W * .32 && (!best || miss < best.miss)) best = { miss, flip: (s < 0 ? 1 : 0) | (h > 0 ? 2 : 0) }; } } }
  const pair = [1, -1].find(s => two.some(x => x[0] > 0 && x[1] === s) && two.some(x => x[0] < 0 && x[1] === s)); if (W > 3.4 && pair) return { flip: pair < 0 ? 1 : 0, pair: true, w: W };
  return best && { flip: best.flip, w: W };
}
function traceFace(a, b, side) {      // a wall measured to its outside face was clicked on the inside line of the drawn wall: how far out the outside line lies. side = 1 with the inside on the left
  const L = D(a, b), u = [(b[0] - a[0]) / L, (b[1] - a[1]) / L], got = new Map(), across = []; if (L < 2) return 0;
  for (const t of traces()) { if (t.off) continue; const Q = traceLines(t); for (let i = 0; i < Q.length; i += 4) {
    const [p, q] = [traceOut(t, Q[i], Q[i + 1]), traceOut(t, Q[i + 2], Q[i + 3])].map(x => [(x[0] - a[0]) * u[0] + (x[1] - a[1]) * u[1], side * ((x[0] - a[0]) * u[1] - (x[1] - a[1]) * u[0])]).sort((x, y) => x[0] - y[0]); if (Math.abs(p[1]) > .95 || Math.abs(q[1]) > .95 || q[0] < 0 || p[0] > L) continue;
    if (Math.abs(p[0] - q[0]) < .05 && Math.abs(p[1] - q[1]) > .2) across.push([p[1], q[1]]); else if (Math.abs(p[1] - q[1]) < .05 && q[0] - p[0] > .3) { const k = Math.round((p[1] + q[1]) * 10) / 20; got.has(k) ? got.get(k).push([p[0], q[0]]) : got.set(k, [[p[0], q[0]]]); } } }
  const long = r => { let n = 0, to = 0; for (const [x, y] of r.sort((m, n) => m[0] - n[0])) { n += Math.max(0, Math.min(L, y) - Math.max(to, x)); to = Math.max(to, y); } return n > L * .45; }, ties = k => across.filter(([x, y]) => Math.min(Math.abs(x) + Math.abs(y - k), Math.abs(y) + Math.abs(x - k)) < .12).length;
  const far = [...got].filter(([k, r]) => Math.abs(k) >= .2 && Math.abs(k) <= .9 && long(r)).map(x => x[0]), out = far.filter(k => k > 0).sort((x, y) => ties(y) - ties(x) || x - y)[0]; if (!out) return 0;
  const back = Math.max(0, ...far.filter(k => k < 0).map(ties)); return far.every(k => k > 0) || ties(out) > back ? out : 0;      // with lines on both sides, the sides of the drawn openings tell which two make the wall
}
function traceTrue(b, ev) {      // a caught point that lies nearly straight across or up from the last one, or from the first of the run, is brought into line
  const run = S.tool === 'wall' && RUNW?.pts?.length && S.draft.length ? RUNW.pts : S.draft, last = S.draft[S.draft.length - 1]; if (!b.tr || !last?.length || ev?.shiftKey) return b;
  for (const q of [last, run[0]]) for (const k of [0, 1]) { const a = Math.abs(b.p[k] - q[k]), l = Math.abs(b.p[1 - k] - q[1 - k]); if (a > 0 && a < .62 && l > a * 8) b.p[k] = q[k]; } return b;
}
function traceSnap(p, ev) {      // the pointer while a trace is being placed
  const r = 10 / V.s, how = traceDo(), first = S.draft[0]; let b = null; const put = (q, w = 1) => { const d = D(p, q) * w; if (d < r && (!b || d < b.d)) b = { p: q, kind: 'end', d }; };
  if (ev?.altKey || how === 'part') return { p, kind: '' };
  if (how === 'move' && first) { put([0, 0], .9); for (const e of S.model.els) if (e.a && (e.kind === 'wall' || e.kind === 'beam')) { put(e.a); put(e.b); for (const q of S.sol?.els[e.id]?.plan?.poly || []) put(q, 1.1); } else if (e.kind === 'column' && e.p) put(e.p); S.model.grids.forEach((x, i) => S.model.grids.slice(i + 1).forEach(y => { const q = cross(x.a, x.b, y.a, y.b); if (q) put(q); })); return b || { p, kind: '' }; }
  for (const q of traceNear(p, r).pts) put(q.p, q.w); if (b) return b;
  return { p, kind: '' };
}
const traceOver = p => traces().some(t => { if (t.off) return false; const q = traceIn(t, p), b = traceBox(t); return q[0] > b[0] && q[0] < b[2] && q[1] > b[1] && q[1] < b[3]; });      // over a plan the pointer goes by the inch, not by the half foot
function traceName(s) {      // what a traced plan calls the space s: one name, or up to three of an open plan
  let n = []; for (const t of traces()) if (!t.off) for (const [w, u, v] of TRACE.say[t.id] || []) { const p = traceOut(t, u, v); if (inside(p, s.poly) && !(s.inner || []).some(i => inside(p, i)) && !n.includes(w)) n.push(w); }
  if (n.length > 1) n = n.filter(w => !/^(showers?|landing|linen|elec|closet|entry|pantry)$/i.test(w)).concat(n).slice(0, Math.max(1, n.filter(w => !/^(showers?|landing|linen|elec|closet|entry|pantry)$/i.test(w)).length)); if (!n.length || n.length > 3) return ''; const low = w => w[0].toLowerCase() + w.slice(1); return n.length === 1 ? n[0] : `${[n[0], ...n.slice(1, -1).map(low)].join(', ')} and ${low(n[n.length - 1])}`;
}
// a room that took the names of an open plan off the sheet drops the ones that a new wall has shut out
function splitNames(m) { for (const e of m.els) if (e.kind === 'room' && e.level === S.level && / and /.test(e.name || '')) { const s = (S.sol?.spaces || []).find(x => x.level === e.level && inside(e.p, x.poly)), n = s && traceName(s); if (!n || n === e.name) continue; const words = x => x.toLowerCase().split(/, | and /); if (words(n).every(w => words(e.name).includes(w)) && !m.els.some(x => x.kind === 'room' && x.name === n)) e.name = n; } }
const traceSet = (id, fn) => change(m => { const t = (m.trace || []).find(x => x.id === id); if (t) fn(t); });
const traceSpin = (t, c, deg) => { const a = deg * Math.PI / 180, x = t.at[0] - c[0], y = t.at[1] - c[1]; t.at = [c[0] + x * Math.cos(a) - y * Math.sin(a), c[1] + x * Math.sin(a) + y * Math.cos(a)]; t.turn = ((t.turn + deg) % 360 + 360) % 360; };
function traceClick(p) {
  const t = traceNow(), a = S.draft[0], how = traceDo(); if (!t) return setTool('select'); if (t.off) traceSet(t.id, x => { delete x.off; });
  if (!a) { S.draft = [p]; return draw(); } if (D(a, p) * V.s < 6) return toast('Click a second point farther away.', true); S.draft = [];
  if (how === 'scale') return traceLength(t, a, p);
  if (how === 'move') { traceSet(t.id, x => { x.at = [x.at[0] + p[0] - a[0], x.at[1] + p[1] - a[1]]; }); setTool('select'); return toast(`${t.name} is moved.`); }
  if (how === 'level') { const now = Math.atan2(p[1] - a[1], p[0] - a[0]) * 180 / Math.PI, by = Math.round(now / 90) * 90 - now; traceSet(t.id, x => traceSpin(x, a, by)); setTool('select'); return toast(Math.abs(by) < .01 ? 'That line is straight already.' : `Turned ${num(Math.abs(by), 2)}° ${by > 0 ? 'to the left' : 'to the right'}, so that line is straight.`); }
  const u = traceIn(t, a), v = traceIn(t, p), b = [Math.max(0, Math.min(u[0], v[0])), Math.max(0, Math.min(u[1], v[1])), Math.min(t.w, Math.max(u[0], v[0])), Math.min(t.h, Math.max(u[1], v[1]))]; if (b[2] - b[0] < 20 || b[3] - b[1] < 20) return toast('Click two corners on the plan itself.', true);
  traceSet(t.id, x => { x.box = b; }); setTool('select'); fitPlan();
}
function traceLength(t, a, b) {      // the two clicked points and how far apart they really are; a photo taken a little crooked is turned so that a written length runs straight across or up
  dialog(`<form id="trl"><h2>How long is that?</h2><p>${t.scaled ? `It measures ${ft(D(a, b))} now. Type the length written on the plan.` : 'Type the length written on the plan between the two points.'}</p>${row('Length', '<input type="text" name="n" placeholder="24\'6" autocomplete="off">')}<div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Set the scale</button></div></form>`);
  const f = $('#trl'); setTimeout(() => f.n.focus(), 0);
  f.onsubmit = e => { e.preventDefault(); const L = feet(f.n.value); if (!(L > 0)) return toast('Type a length such as 24\'6 or 24.5.', true); const m = L / D(a, b); $('#dlg').close(); const was = t.scaled, home = !S.model.els.length, now = Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI, off = Math.round(now / 90) * 90 - now, crook = home && Math.abs(off) > .12 && Math.abs(off) < 6; traceSet(t.id, x => { x.k *= m; x.at = [a[0] + (x.at[0] - a[0]) * m, a[1] + (x.at[1] - a[1]) * m]; if (crook) traceSpin(x, a, off); x.scaled = true; if (home) traceHome(x); }); delete S.opt.tracedo; setTool('select'); fitPlan(); draw(); toast(was && Math.abs(m - 1) < .005 ? 'The scale was right.' : `${t.name} is to scale now${crook ? ` and turned ${num(Math.abs(off), 1)}° to run straight` : ''}. Draw your walls over it.`); };
}
function traceHome(t) { const c = traceCorners(t), x = Math.min(...c.map(q => q[0])), y = Math.min(...c.map(q => q[1])); t.at = [t.at[0] - x, t.at[1] - y]; }      // with nothing drawn yet its lower left corner is the start of the model
function traceBar() {
  const a = traces(), t = traceNow(), now = traceDo(); if (!t) return '';
  return `${a.length > 1 ? `<label>Plan <select data-o="trace">${a.map(x => `<option value="${esc(x.id)}"${x === t ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label>` : ''}<label>Do <select data-o="tracedo">${Object.entries(TRACEDO).map(([k, n]) => `<option value="${k}"${k === now ? ' selected' : ''}>${n}</option>`).join('')}</select></label>`;
}
const traceHint = () => ({ scale: S.draft.length ? 'Now click the other end.' : 'Click both ends of something with its length written on the plan. The longer, the better.', move: S.draft.length ? 'Now click where that point belongs.' : 'Click a point on the traced plan, then where it belongs, such as the corner of a wall below.', level: 'Click both ends of a line that should run straight across or straight up.', part: 'Click two opposite corners round the part to keep.' })[traceDo()];
function traceGhost(p) {
  const a = S.draft[0], t = traceNow(); if (!a || !t) return; g.beginPath();
  if (traceDo() === 'part') { const u = traceIn(t, a), v = traceIn(t, p); path([[u[0], u[1]], [v[0], u[1]], [v[0], v[1]], [u[0], v[1]]].map(q => traceOut(t, ...q))); g.stroke(); return; }
  g.moveTo(...X(a)); g.lineTo(...X(p)); g.stroke(); if (traceDo() === 'scale' && t.scaled) text(ft(D(a, p)), [X(p)[0] + 14, X(p)[1] + 20], 12.5, P.sel, { b: 1, a: 'left' });
}
function traceSide() {      // on the right, for the level that is open
  const a = traces(), b = (i, k, n) => `<button class="sh-btn sm" data-a="${k}" data-i="${esc(i)}">${n}</button>`;
  return `<section><h3>Plan to trace <button data-a="tracenew">Add</button></h3>${a.map(t => `<div class="rf"><div style="display:flex;gap:4px;align-items:center"><label style="flex:1;min-width:0"><input type="checkbox" data-tr="on" data-i="${esc(t.id)}"${t.off ? '' : ' checked'}>${esc(t.name)}</label><button class="x" data-a="tracedel" data-i="${esc(t.id)}" aria-label="Remove ${esc(t.name)}">×</button></div>${t.scaled ? '' : '<small>Not to scale yet. Set the scale before you draw.</small>'}<div class="btns" style="margin:6px 0">${b(t.id, 'tracescale', 'Set the scale')}${b(t.id, 'tracemove', 'Move it')}${b(t.id, 'tracelevel', 'Straighten')}${b(t.id, 'traceturn', 'Turn 90°')}${t.box ? b(t.id, 'traceall', 'Show all of it') : b(t.id, 'tracepart', 'Show only a part')}</div><label class="fr"><span>Strength</span><input type="range" min=".1" max="1" step=".05" value="${t.fade}" data-tr="fade" data-i="${esc(t.id)}" aria-label="How strongly ${esc(t.name)} shows"></label></div>`).join('') || `<p>Lay a drawing sheet, a PDF page or a photo of a plan under ${esc(lev(S.level).name)} and draw your walls over it.</p>`}</section>`;
}
const traceStart = how => d => { S.opt.trace = d.i; S.opt.tracedo = how; setTool('trace'); };
const traceActs = {
  tracenew: () => traceAsk(), tracescale: traceStart('scale'), tracemove: traceStart('move'), tracelevel: traceStart('level'), tracepart: traceStart('part'),
  tracedel: d => { change(m => { m.trace = (m.trace || []).filter(t => t.id !== d.i); if (!m.trace.length) delete m.trace; }); if (S.tool === 'trace') setTool('select'); side(); draw(); },
  traceturn: d => { const t = S.model.trace.find(x => x.id === d.i), c = traceCorners(t), o = [(c[0][0] + c[2][0]) / 2, (c[0][1] + c[2][1]) / 2]; traceSet(d.i, x => traceSpin(x, o, 90)); if (!S.model.els.length) fitPlan(); draw(); },
  traceall: d => { traceSet(d.i, x => { delete x.box; }); side(); if (!S.model.els.length) fitPlan(); draw(); },
};
function traceField(ev) { const d = ev.target.dataset; if (!d.tr) return false; traceSet(d.i, t => { if (d.tr === 'fade') t.fade = Number(ev.target.value); else if (ev.target.checked) delete t.off; else t.off = true; }); draw(); return true; }
function traceFit(t) {      // how far a plan laid down has to move so that its lines run along the outside walls that are drawn: tried over every pair of a wall face and a line, for the largest length that falls together
  const F = [[], []], K = [[], []], Q = traceLines(t), i = levNo(t.level), W = [...outerWalls(t.level), ...(i > 0 ? outerWalls(S.model.levels[i - 1].id) : [])].filter(w => !w.bulge);
  for (const w of W) for (const k of [0, 1]) if (Math.abs(w.a[k] - w.b[k]) < .02 && D(w.a, w.b) > 3) for (const s of [-1, 1]) { const f = [w.a[k] + s * S.T[w.type].thick / 24, ...[w.a[1 - k], w.b[1 - k]].sort((x, y) => x - y)]; if (!F[k].some(o => Math.abs(o[0] - f[0]) < .02 && Math.abs(o[1] - f[1]) < .1)) F[k].push(f); }
  for (let j = 0; j < Q.length; j += 4) { const p = traceOut(t, Q[j], Q[j + 1]), q = traceOut(t, Q[j + 2], Q[j + 3]); for (const k of [0, 1]) if (Math.abs(p[k] - q[k]) < .03 && Math.abs(p[1 - k] - q[1 - k]) > 1.5 && K[k].length < 700) K[k].push([(p[k] + q[k]) / 2, ...[p[1 - k], q[1 - k]].sort((x, y) => x - y)]); }
  if (F[0].length < 2 || F[1].length < 2 || !K[0].length || !K[1].length) return null; for (const k of [0, 1]) K[k].sort((a, b) => a[0] - b[0]);
  const from = (L, v) => { let a = 0, b = L.length; while (a < b) { const m = a + b >> 1; if (L[m][0] < v) a = m + 1; else b = m; } return a; };
  const near = k => { const h = new Map(); for (const f of F[k]) for (const l of K[k]) { const d = Math.round((l[0] - f[0]) * 10); h.set(d, (h.get(d) || 0) + Math.min(f[2] - f[1], l[2] - l[1])); } return [...new Set([0, ...[...h].map(([d, n]) => [d, n + ((h.get(d - 1) || 0) + (h.get(d + 1) || 0)) / 2]).sort((a, b) => b[1] - a[1]).slice(0, 40).map(x => x[0])])].map(d => d / 10); };
  const all = F.flat().reduce((s, f) => s + f[2] - f[1], 0), score = (m, fine) => { let n = 0; const off = [[], []]; for (const k of [0, 1]) for (const f of F[k]) { const v = f[0] + m[k], a = f[1] + m[1 - k], b = f[2] + m[1 - k], L = K[k], got = []; for (let j = from(L, v - .09); j < L.length && L[j][0] <= v + .09; j++) { const x = Math.max(a, L[j][1]), y = Math.min(b, L[j][2]); if (y > x) { got.push([x, y]); if (fine) off[k].push([L[j][0] - f[0], y - x]); } } let to = a; for (const [x, y] of got.sort((p, q) => p[0] - q[0])) { n += Math.max(0, y - Math.max(to, x)); to = Math.max(to, y); } } return fine ? off.map((o, k) => o.length ? o.reduce((s, x) => s + x[0] * x[1], 0) / o.reduce((s, x) => s + x[1], 0) : m[k]) : n / all; };
  let best = [0, 0], top = score(best); const now = top; for (const dx of near(0)) for (const dy of near(1)) { const n = score([dx, dy]); if (n > top + .01) { top = n; best = [dx, dy]; } }
  return { now, top, move: score(best, true).map(v => -v) };
}
async function traceAlong(t) {      // a plan laid over walls that stand is moved onto them when they clearly belong together
  for (let i = 0; i < 40 && !TRACE.say[t.id]; i++) { traceLines(t); await new Promise(r => setTimeout(r, 100)); } const f = traceFit(t); if (!f || f.top < .4 || f.top < f.now * 1.25 && f.top - f.now < .15 || Math.hypot(...f.move) < .02) return f && f.now >= .4 ? 'there' : '';
  traceSet(t.id, x => { x.at = [x.at[0] + f.move[0], x.at[1] + f.move[1]]; }); draw(); return 'moved';
}
function traceAdd(r, at) {      // the picture is kept: where it lies, and what comes next
  const t = { id: r.id, level: S.level, name: r.name, w: r.w, h: r.h, k: r.k, at: at || [0, r.h * r.k], turn: 0, fade: at ? .45 : .6, scaled: r.scaled }; let twin = null;
  if (!at) { twin = (S.model.trace || []).find(x => x.level !== S.level && x.scaled && r.scaled && x.w === r.w && x.h === r.h && Math.abs(x.k / r.k - 1) < .01); const pts = S.model.els.flatMap(e => e.a ? [e.a, e.b] : e.poly || []);
    if (twin) { t.at = [...twin.at]; t.turn = twin.turn; if (twin.box) t.box = [...twin.box]; } else if (pts.length) { const c = [0, 1].map(k => (Math.min(...pts.map(p => p[k])) + Math.max(...pts.map(p => p[k]))) / 2); t.at = [c[0] - r.w * r.k / 2, c[1] + r.h * r.k / 2]; } }
  change(m => { (m.trace ||= []).push(t); }); S.opt.trace = t.id; delete S.opt.tracedo; return twin;
}
function traceAsk(fresh) {
  const L = S.pages || []; if ((S.model.trace || []).length >= 24 && !fresh) return toast('A model keeps up to 24 plans to trace. Remove one first.', true);
  dialog(`<form id="trf"><h2>Trace over a plan</h2><p>BidLine lays the plan under ${fresh ? 'the first floor' : esc(lev(S.level).name)}. You draw over it, and the pointer catches the ends of its lines when the plan is a PDF made on a computer.</p>${fresh ? row('Building', '<select name="use"><option value="house">A house</option><option value="">A store, an office or anything else</option></select>') : ''}${L.length ? row('Plan', `<select name="s"><option value="">A file on this computer</option>${L.map(s => `<option value="${esc(s.id)}">${esc(s.name)}</option>`).join('')}</select>`) : ''}<div id="trw">${row('File', '<input type="file" name="f" accept=".pdf,.png,.jpg,.jpeg">')}</div><div id="trp" hidden></div><input type="hidden" name="p"><p class="note" id="trn">A PDF, or a photo or scan saved as PNG or JPG. It stays on this computer.</p><div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Lay it down</button></div></form>`);
  const f = $('#trf'), say = t => { $('#trn').textContent = t; }, src = () => { $('#trw').hidden = !!f.s?.value; $('#trp').hidden = !!f.s?.value || !$('#trp').childElementCount; }; if (f.s) f.s.onchange = src; f.f.onchange = () => { f.p.value = $('#trp').innerHTML = ''; src(); };
  $('#trp').onclick = e => { const b = e.target.closest('[data-pg]'); if (b) { f.p.value = b.dataset.pg; f.requestSubmit(); } };
  f.onsubmit = async e => {
    e.preventDefault(); const go = f.querySelector('.primary'), file = f.f.files[0], sid = f.s?.value; if (!sid && !file) return say('Choose a file first.'); let o = { json: { sheet: sid } }; if (!sid) { const fd = new FormData(); fd.append('file', file); if (f.p.value) fd.append('page', f.p.value); o = { method: 'POST', body: fd }; }
    go.disabled = true; say('Reading the plan. A large sheet can take half a minute.');
    try { const r = await api(`/api/projects/${pid}/model/trace`, o); if (r.pages) { $('#trp').innerHTML = `<p><b>Click the page with the floor plan.</b></p><div class="trpg">${Array.from({ length: r.pages }, (_, i) => `<button type="button" data-pg="${i + 1}" aria-label="Page ${i + 1}">${r.small[i] ? `<img src="data:image/jpeg;base64,${r.small[i]}" alt="">` : ''}<span>${i + 1}</span></button>`).join('')}</div>`; src(); go.disabled = false; $('#trp button').focus(); return say(`${file.name} has ${r.pages} pages.`); }
      if (fresh) { S.pick = {}; replace(emptyModel(f.use.value)); } $('#dlg').close(); if (!S.model.els.length) setView('plan'); const twin = traceAdd(r), lies = r.scaled && S.model.els.some(e => e.kind === 'wall') ? await traceAlong(traceNow()) : ''; if (r.scaled) setTool('select'); else setTool('trace'); if (!twin && !lies) fitPlan(); side(); draw();
      toast(!r.scaled ? 'It has no scale BidLine can read. Click both ends of something with its length written on the plan.' : lies ? `Its walls lie along the ones you have drawn. If a corner is off, click Move it on the right.` : twin ? `It lies where the plan of ${lev(twin.level).name} lies. If a corner is off, click Move it on the right.` : `${r.scale ? `The sheet says ${r.scale}.` : 'It is to scale.'} Measure one length to check it, then draw your walls over it.`);
    } catch (x) { go.disabled = false; say(x.message); }
  };
}
async function traceUnder(sheet, at) { try { const r = await api(`/api/projects/${pid}/model/trace`, { json: { sheet } }); if (r.scaled) { traceAdd(r, at); side(); draw(); } } catch { /* the walls are there without it */ } }      // a sheet whose walls were just added, laid under them
