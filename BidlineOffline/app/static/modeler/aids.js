/* What saves a contractor clicks while drawing: walls measured to a face, fixtures that back up to walls, foundations under the
   outside walls, and rooms finished by their names. Loaded before app.js, which owns the model and every helper used here. */
'use strict';
const RUNW = { pts: [], ids: [] };      // the walls of the run being drawn, and the corners as they were clicked
const FACES = { '': 'Middle', out: 'Outside face', in: 'Inside face' };
const faceNow = () => S.opt.line ?? (S.T[typeOf('wall')].ext ? 'out' : '');
const underground = e => e.kind === 'wall' && (e.base || 0) < 0 && (e.base || 0) + (e.height || 99) < 1;

// ---------------------------------------------------------------- walls measured to a face
function faceRun(a, p, id, closes) {      // moves the run's walls so that the clicked corners lie on the chosen face
  const last = RUNW.pts[RUNW.pts.length - 1]; if (!last || D(last, a) > .001 || RUNW.ids.some(i => !E[i])) { RUNW.pts = [a]; RUNW.ids = []; } RUNW.pts.push(p); RUNW.ids.push(id);
  const go = (i, j) => { const q = RUNW.pts[i], v = RUNW.pts[j]; return S.model.els.some(w => w.kind === 'wall' && w.level === S.level && !w.bulge && !RUNW.ids.includes(w.id) && [[w.a, w.b], [w.b, w.a]].some(([x, y]) => D(x, q) < .02 && Math.abs((q[0] - y[0]) * (v[1] - q[1]) - (q[1] - y[1]) * (v[0] - q[0])) < .02 * D(x, y) * D(q, v) && (q[0] - y[0]) * (v[0] - q[0]) + (q[1] - y[1]) * (v[1] - q[1]) > 0)); };      // the run goes straight on from a wall that stands: it keeps that wall's line
  const end = RUNW.pts.length - 1, on = !closes && (go(0, 1) || go(end, end - 1)), how = faceNow(), P = closes ? RUNW.pts.slice(0, -1) : RUNW.pts; if (!how || RUNW.pts.length < 3) return;
  const A = P.reduce((s, q, i) => { const r = P[(i + 1) % P.length]; return s + q[0] * r[1] - r[0] * q[1]; }, 0); if (Math.abs(A) < .1) return;
  const side = on ? 0 : Math.sign(A) * (how === 'out' ? 1 : -1), L = RUNW.ids.map((w, i) => { const u = RUNW.pts[i], v = RUNW.pts[i + 1], k = D(u, v), h = side * (S.T[E[w].type].thick / 24 - (how === 'out' && side ? traceFace(u, v, side) : 0)), n = [-(v[1] - u[1]) / k * h, (v[0] - u[0]) / k * h]; return [[u[0] + n[0], u[1] + n[1]], [v[0] + n[0], v[1] + n[1]]]; });      // the inside is on the left of a run that turns left
  const meet = (x, y) => { const q = cross(...[[x[0], x[1]], [y[0], y[1]]].flatMap(([s, e]) => { const d = [(e[0] - s[0]) * 50, (e[1] - s[1]) * 50]; return [[s[0] - d[0], s[1] - d[1]], [e[0] + d[0], e[1] + d[1]]]; })); return q && D(q, x[1]) < 3 ? q : x[1]; }, n = L.length;
  RUNW.ids.forEach((w, i) => { const e = E[w]; e.a = (i ? meet(L[i - 1], L[i]) : closes ? meet(L[n - 1], L[0]) : L[0][0]).map(r3); e.b = (i < n - 1 ? meet(L[i], L[i + 1]) : closes ? meet(L[n - 1], L[0]) : L[i][1]).map(r3); });
}

// The ends of an inside wall that stop a little short of a wall straight ahead go on to it, so the rooms close. A traced plan draws old
// walls thicker, or with a lining, than the type picked for them
function reachRun() {
  if (S.tool !== 'wall' || S.draft.length < 2) return; const I = RUNW.ids.filter(i => E[i]); if (!I.length) return; const goes = [], far = traces().some(t => !t.off) ? 1.6 : 1;
  for (const [id, end] of [[I[0], 'a'], [I[I.length - 1], 'b']]) { const w = E[id]; if (S.T[w.type].ext || S.T[w.type].retain || w.bulge) continue; const q = w[end], o = w[end === 'a' ? 'b' : 'a'], L = D(q, o); if (L < 1) continue; const u = [(q[0] - o[0]) / L, (q[1] - o[1]) / L], W = here().filter(x => x.kind === 'wall' && x.id !== id && x.phase !== 'demo' && !x.bulge); if (W.some(x => nearest(q, x.a, x.b).d < S.T[x.type].thick / 24 + .03)) continue;
    let best = null; for (const x of W) { const l = D(x.a, x.b) || 1, v = [(x.b[0] - x.a[0]) / l, (x.b[1] - x.a[1]) / l], k = u[0] * v[1] - u[1] * v[0]; if (Math.abs(k) < .7) continue; const s = ((x.a[0] - q[0]) * v[1] - (x.a[1] - q[1]) * v[0]) / k, h = S.T[x.type].thick / 24, to = [q[0] + u[0] * s, q[1] + u[1] * s]; if (s > 0 && s - h < far && nearest(to, x.a, x.b).d < h + .05 && (!best || s < best.s)) best = { s, h, to: to.map(r3) }; }
    if (best) goes.push([id, end, best]); }
  if (!goes.length) return; change(m => { for (const [id, end, b] of goes) m.els.find(e => e.id === id)[end] = b.to; }); toast(`This wall ended ${ft(Math.max(...goes.map(x => x[2].s - x[2].h)))} short of the wall ahead, so it goes on to it. Undo keeps the gap.`);
}
const oldShells = async l => { try { const r = await api('/api/modeler/solve', { json: { model: { ...S.model, els: S.model.els.filter(e => e.kind === 'wall' && e.level === l && e.phase === 'old' && !underground(e)) } } }); return (r.sol.shells || []).filter(s => s.level === l); } catch { return []; } };      // what the existing walls of a level close by themselves
// An addition: existing outside walls with new ones beside them. Going up or down a floor, BidLine has to know whether that floor stands already in the existing part
const isMixed = l => { const W = outerWalls(l), n = W.filter(w => w.phase === 'old').length; return n > 0 && n < W.length; };
function mixAsk(what, go, all) {
  dialog(`<h2>Does the existing part have ${what} already?</h2><p>The outside walls here are partly existing and partly new.</p><div class="ch"><button data-mx="stand"><b>Yes, it is there already</b><span>Its walls and floor come in as existing. Only the new part is priced.</span></button><button data-mx="part"><b>No, only the new part gets ${what}</b><span>The new walls are closed with one along the existing building.</span></button>${all ? `<button data-mx="all"><b>No, and it is built over all of it</b><span>Everything on the new floor is new.</span></button>` : ''}</div><div class="ft"><button class="sh-btn" data-x>Cancel</button></div>`);
  $$('#dlg [data-mx]').forEach(b => b.onclick = () => { $('#dlg').close(); go(b.dataset.mx); });
}
function stubs(l, W) {      // a wall that is outside for a part of its length only, because another wing meets it: its outside pieces
  const ends = W.flatMap(w => [w.a, w.b]), out = []; for (const s of (S.sol?.shells || []).filter(x => x.level === l)) s.poly.forEach((p, i) => { const q = s.poly[(i + 1) % s.poly.length], m = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2]; if (D(p, q) < 1) return;
    const w = S.model.els.find(e => e.kind === 'wall' && e.level === l && e.phase !== 'demo' && !e.bulge && !underground(e) && !W.includes(e) && nearest(m, e.a, e.b).d < S.T[e.type].thick / 24 + .15 && Math.abs((q[0] - p[0]) * (e.b[1] - e.a[1]) - (q[1] - p[1]) * (e.b[0] - e.a[0])) < .02 * D(p, q) * D(e.a, e.b)); if (!w) return;
    const on = c => { const z = nearest(c, w.a, w.b).q, k = [...ends, w.a, w.b].filter(e => nearest(e, w.a, w.b).d < .1 && D(e, z) < 1.2).sort((x, y) => D(x, z) - D(y, z))[0]; return [...(k || z)]; }, a = on(p), b = on(q); if (D(a, b) > .8) { const { id, ...o } = w; out.push({ ...o, id: '', a, b }); } });
  return out;
}
function wallsFor(l, how) {      // the walls of level l that go to the next floor up or down
  const W = outerWalls(l); if (how === 'stand') return [...W, ...S.model.els.filter(w => w.kind === 'wall' && w.level === l && w.phase === 'old' && (w.indoors || S.T[w.type]?.ext) && !underground(w) && !W.includes(w))]; if (how !== 'part') return [...W, ...stubs(l, W)];
  const N = W.filter(w => w.phase !== 'old'), ends = N.flatMap(w => [w.a, w.b]), loose = ends.filter((p, i) => !ends.some((q, j) => j !== i && D(p, q) < .1)); if (loose.length === 2 && D(...loose) > 1) N.push({ id: '', type: N[0].type, a: loose[0], b: loose[1] }); return N;
}
function floorsAfter(l, type, how, wells = [], last = null) {      // the floors inside walls that were just put up: first the existing part, then what is left
  S.afterSol = async () => { const old = how === 'stand' ? await oldShells(l) : [], holes = p => { const h = wells.filter(w => within(core(w), p)); return h.length ? { holes: clone(h) } : {}; }, rest = () => { const sh = (S.sol?.shells || []).filter(s => s.level === l).flatMap(s => bareParts(s, 'floor')); S.afterSol = last; if (!sh.length) { S.afterSol = null; last?.(); } else change(m => { for (const s of sh) add(m, { kind: 'floor', type, level: l, poly: clone(s.poly), follow: l, ...(s.part ? { part: true } : {}), ...holes(s.poly) }); }); };
    if (!old.length) return rest(); S.afterSol = rest; change(m => { for (const s of old) add(m, { kind: 'floor', type, level: l, poly: clone(s.poly), phase: 'old', ...holes(s.poly) }); }); };
}

// Existing walls with new ones beside them and nothing over or under them yet: their floor or roof goes in first, as existing, so only the new part is priced
async function oldFirst(kind, from) {
  const W = S.model.els.filter(e => e.kind === 'wall' && e.level === from && !underground(e)), old = W.filter(e => e.phase === 'old'), z = kind === 'floor' ? from : above(from)?.id; if (!old.length || old.length === W.length || S.model.els.some(e => e.kind === kind && e.phase === 'old' && (kind === 'floor' ? e.level === from : e.level === z))) return false;
  const sh = await oldShells(from); if (!sh.length) return false;
  change(m => { let up = z; if (!up) { up = freeLevel(m); m.levels.push({ id: up, name: 'Roof', elev: r3(lev(from).elev + 10) }); } for (const s of sh) add(m, { kind, type: kind === 'floor' ? typeOf('floor') : roofFor(from), level: up, poly: s.poly, phase: 'old', ...(kind === 'roof' ? roofOpt(roofFor(from)) : {}) }); }); S.afterSol = () => auto(true); return true;
}

// What the floor and roof buttons still have to cover inside an outline: all of it, or the part that has none yet, such as an addition
function bareParts(s, kind) {
  if (!s[kind]) return [s];
  const old = S.model.els.filter(e => e.kind === kind && e.phase !== 'demo' && e.poly && (kind === 'floor' ? e.level === s.level : lev(e.level) === above(s.level)));
  return s[kind].map(poly => { let by = null, side = -1; poly.forEach((p, i) => { const q = poly[(i + 1) % poly.length], m = p.map((v, k) => (v + q[k]) / 2); for (const e of old) if (D(p, q) > 3 && e.poly.some((a, j) => { const b = e.poly[(j + 1) % e.poly.length]; return nearest(m, a, b).d < .1 && Math.abs((q[0] - p[0]) * (b[1] - a[1]) - (q[1] - p[1]) * (b[0] - a[0])) < .02 * D(p, q) * D(a, b); }) && (!by || D(p, q) > D(poly[side], poly[(side + 1) % poly.length]))) { by = e; side = i; } }); return { level: s.level, poly, part: true, by, side }; });
}
// A roof over an addition goes on from the roof it touches: the same type, slope and overhang, its ridge square to the side they share. Against an
// eave it runs on over the old roof until its ridge meets the slope there, and the two are joined.
const slopesOn = r => { const L = r.poly.map((p, i) => D(p, r.poly[(i + 1) % r.poly.length])), k = (L[0] + L[2] >= L[1] + L[3] - 1e-6 ? 0 : 1) ^ (r.turn ? 1 : 0), t = r.shape || S.T[r.type].shape; return r.poly.length !== 4 || t !== 'gable' ? null : k; };
function flatType() {      // shingles need a slope: a flat roof is picked with a membrane, until a type is chosen by hand
  const now = typeOf('roof'), slopes = ['R-SHINGLE', 'R-SHINGLE-G', 'R-METAL', 'R-PORCH'].includes(now); if (S.chose?.roof) return; if (S.opt.shape === 'flat' && slopes) { S.sloped = now; S.pick.roof = isHouse() ? 'R-EPDM' : 'R-TPO'; options(); } else if (S.opt.shape !== 'flat' && S.sloped && !slopes) { S.pick.roof = S.sloped; S.sloped = null; options(); }
}
function roofOn({ poly, by, side }) {
  if (!by || poly.length !== 4) return {}; const shape = by.shape || S.T[by.type].shape || 'flat', pitch = by.pitch ?? S.T[by.type].pitch ?? 4, base = { type: S.chose?.roof ? typeOf('roof') : by.type, shape: S.opt.shape || ['kept', 'shaped', 'slope', 'vault'].includes(shape) ? roofOpt().shape : shape, overhang: by.overhang || 0, ...(by.pitch != null ? { pitch: by.pitch } : {}), ...(by.offset ? { offset: by.offset } : {}) };
  if (!['gable', 'hip'].includes(base.shape)) return base;
  const P = clone(poly), n = (side + 1) % 4, p = P[side], q = P[n], w = D(p, q), long = D(P[0], P[1]) + D(P[2], P[3]) >= D(P[1], P[2]) + D(P[3], P[0]) - 1e-6 ? 0 : 1, edges = P.map(() => ({})); base.shape = 'gable'; edges[side].over = 0; let turn = !!(long ^ ((side + 1) % 2));
  const m = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], j = by.poly.findIndex((a, i) => nearest(m, a, by.poly[(i + 1) % by.poly.length]).d < .1), k = slopesOn(by), eave = j >= 0 && (shape === 'hip' || k != null && j % 2 === k % 2);
  if (eave) { const u = [P[(side + 2) % 4], P[(side + 3) % 4]], back = Math.min(w / 2 * 1, D(by.poly[(j + 1) % by.poly.length], by.poly[(j + 2) % by.poly.length]) / 2), go = (a, b) => { const l = D(a, b); return [r3(a[0] + (a[0] - b[0]) / l * back), r3(a[1] + (a[1] - b[1]) / l * back)]; };
    P[side] = go(p, u[1]); P[n] = go(q, u[0]); const lg = D(P[0], P[1]) + D(P[2], P[3]) >= D(P[1], P[2]) + D(P[3], P[0]) - 1e-6 ? 0 : 1; turn = !!(lg ^ ((side + 1) % 2)); return { ...base, poly: P, turn, edges, join: [by.id], follow: undefined }; }
  return { ...base, turn, edges, part: true };
}

// The place a click would make once the length being typed is entered
function aim(m) {
  const a = S.draft[S.draft.length - 1]; if (!m || !S.typed || !Array.isArray(a) || S.bend) return m;
  const n = feet(S.typed), d = D(a, m.p); return n > 0 && d > 0 ? { ...m, kind: '', p: [r3(a[0] + (m.p[0] - a[0]) / d * n), r3(a[1] + (m.p[1] - a[1]) / d * n)] } : m;
}

// ---------------------------------------------------------------- fixtures against walls
const namedRoom = (m, s) => { const name = roomName(m, s); return { name, ...roomFinish(name) }; };      // a room with the finishes its name calls for
const isCab = t => t?.sys === 'Casework', isLong = t => isCab(t) || !!t?.long || t?.id === 'I-H-TRENCH', stout = t => isCab(t) || !!t?.line || (t?.cost || []).some(c => /^APPL-/.test(c[0]));      // cabinets and counters, and what stands in line with them
const cabLong = t => { const n = isLong(t) ? feet(S.opt.cab || '') : 0; return n >= .5 && n <= 60 ? r3(n) : 0; }, cabW = t => cabLong(t) ? { w: cabLong(t) } : {};
const cabBar = () => { const t = S.T[typeOf('item')]; return isLong(t) ? `<label title="How long this run is">Length <input type="text" data-o="cab" value="${esc(S.opt.cab || '')}" placeholder="${ft(t.w)}" style="width:62px"></label>` : ''; };
function carve(m, it) {      // a range set down on a run of cabinets takes its place in the run: what is left of the cabinets stays on each side
  const t = S.T[it.type], a = (it.rot || 0) * Math.PI / 180, u = [Math.cos(a), Math.sin(a)], h = (it.w || t.w) / 2, z = it.z ?? t.z ?? 0; let n = 0;
  for (const o of [...m.els]) { const y = S.T[o.type]; if (o.kind !== 'item' || o.id === it.id || o.level !== it.level || o.phase || !isCab(y) || y.fixed || (o.rot || 0) !== (it.rot || 0)) continue; const q = [o.p[0] - it.p[0], o.p[1] - it.p[1]], r = q[0] * u[0] + q[1] * u[1], w = (o.w || y.w) / 2, oz = o.z ?? y.z ?? 0; if (Math.abs(q[1] * u[0] - q[0] * u[1]) > 1.2 || oz >= z + (it.h || t.h) - .01 || z >= oz + (o.h || y.h) - .01 || Math.abs(r) >= w + h - .02) continue;
    const parts = [[r - w, Math.min(r + w, -h)], [Math.max(r - w, h), r + w]].filter(([a, b]) => b - a >= .5); n++; const put = (e, [a, b]) => { const c = (a + b) / 2 - r; e.p = [r3(o.p[0] + u[0] * c), r3(o.p[1] + u[1] * c)]; e.w = r3(b - a); }, was = { ...o, p: [...o.p] };
    if (!parts.length) { m.els = m.els.filter(e => e.id !== o.id); continue; } if (parts[1]) { const { id, mark, ...rest } = was, e = add(m, rest); put(e, parts[1]); } put(o, parts[0]); }
  return n;
}
function backUp(p, t) {      // {p, rot} for an item of type t whose back goes against the nearest wall, or nothing when no wall is near
  t = { ...t, ...cabW(t) }; const W = here().filter(e => e.kind === 'wall' && e.phase !== 'demo' && !e.bulge && !underground(e) && D(e.a, e.b) > .3); let b = null;
  for (const e of W) { const n = nearest(p, e.a, e.b), gap = n.d - S.T[e.type].thick / 24; if (n.t > 0 && n.t < 1 && gap < Math.max(1.6, t.d / 2 + .8) && (!b || gap < b.gap)) b = { e, n, gap }; } if (!b) return null;
  const { e, n } = b, L = D(e.a, e.b), u = [(e.b[0] - e.a[0]) / L, (e.b[1] - e.a[1]) / L], s = (p[0] - e.a[0]) * -u[1] + (p[1] - e.a[1]) * u[0] >= 0 ? 1 : -1, v = [-u[1] * s, u[0] * s], off = S.T[e.type].thick / 24 + boardOn(e, p) + t.d / 2;
  let k = Math.round(n.t * L * 4) / 4, wide = t.w; const spot = x => [e.a[0] + u[0] * x + v[0] * off, e.a[1] + u[1] * x + v[1] * off], turn = ((Math.round(Math.atan2(-v[1], -v[0]) * 1800 / Math.PI) / 10 - 90) % 360 + 360) % 360;
  // what is taken along the wall, in feet from its start: walls that come up to it, and for cabinets the ones that stand there
  const near0 = off - t.d / 2 + .06, near1 = off + t.d / 2 - .06, held = [];
  for (const o of W) { if (o === e) continue; const [A, B] = [o.a, o.b].map(q => [(q[0] - e.a[0]) * u[0] + (q[1] - e.a[1]) * u[1], (q[0] - e.a[0]) * v[0] + (q[1] - e.a[1]) * v[1]]), lo = Math.min(A[1], B[1]), hi = Math.max(A[1], B[1]), h = S.T[o.type].thick / 24, dy = B[1] - A[1], dx = B[0] - A[0], l = Math.hypot(dx, dy); if (Math.abs(dy) < l * .1 ? lo - h > near1 || hi + h < near0 : lo > near1 || hi < near0) continue;
    const at = y => A[0] + dx * (Math.abs(dy) < 1e-6 ? 0 : Math.max(0, Math.min(1, (y - A[1]) / dy))), X = Math.abs(dy) < l * .1 ? [A[0], B[0]] : [at(near0), at(near1)], pad = Math.abs(dy) < l * .1 ? 0 : h * l / Math.abs(dy), side = (Math.min(...X) + Math.max(...X)) / 2 < k ? 1 : -1, b = Math.abs(dy) < l * .1 ? 0 : boardOn(o, p); held.push([Math.min(...X) - pad - (side < 0 ? b : 0), Math.max(...X) + pad + (side > 0 ? b : 0), .25]); }
  if ((t.z || 0) < 6) for (const o of here()) if (o.kind === 'door' && o.host === e.id && o.phase !== 'demo') { const w = (o.w || S.T[o.type].w) / 2 + .1; held.push([o.at - w, o.at + w, 0]); }      // not in front of a door
  if (stout(t)) for (const o of here()) { const y = S.T[o.type]; if (o.kind !== 'item' || o.phase === 'demo' || !stout(y) || !isCab(t) && isCab(y) && !y.fixed && (o.rot || 0) === turn) continue; const a = Math.abs(((o.rot || 0) - turn + 540) % 360 - 180), side = Math.abs(a - 90) < 1; if (a > 1 && !side) continue;      // end to end with the cabinet beside it, or up to the front of the one round the corner
    const c = spot(0), q = [o.p[0] - c[0], o.p[1] - c[1]], r = q[0] * u[0] + q[1] * u[1], z = o.z ?? y.z ?? 0, tz = t.z || 0, half = (side ? o.d || y.d : o.w || y.w) / 2; if (Math.abs(q[0] * v[0] + q[1] * v[1]) > (side ? ((o.w || y.w) + t.d) / 2 - .1 : ((o.d || y.d) + t.d) / 2 - .1) || z >= tz + t.h || tz >= z + (o.h || y.h)) continue; held.push([r - half, r + half, .75]); }
  const gaps = []; let x0 = -1e3, s0 = 0; for (const [a, b, s] of held.sort((x, y) => x[0] - y[0])) { if (a > x0) gaps.push([x0, a, s0, s]); if (b > x0) { x0 = b; s0 = s; } } gaps.push([x0, 1e3, s0, 0]);
  let best = null; for (const [a, b, sa, sb] of gaps) { const trim = isCab(t) && !t.fixed && b - a >= 1 && b - a < wide - .01, w = trim ? b - a : wide; if (b - a < w - .01) continue; const lo = a + w / 2, hi = b - w / 2, x = k - lo < sa ? lo : hi - k < sb ? hi : k, far = Math.abs(x - k); if (x < -.01 && k >= 0 || x > L + .01 && k <= L || far > ((x === lo ? sa : x === hi ? sb : 0) === .75 ? t.w + 1 : t.w / 2 + 2)) continue; if (trim && far > w / 2 + .75) continue; if (!best || far < best.far) best = { x, far, w }; }
  if (best) { k = best.x; wide = best.w; }
  return { p: spot(k).map(r3), rot: turn, kind: 'on', ...(wide < t.w ? { w: r3(wide) } : {}), ...(!best && isCab(t) ? { full: true } : {}) };
}

// ---------------------------------------------------------------- foundation
function outerWalls(level) {      // walls on the outline that the walls of a level close
  const sh = (S.sol?.shells || []).filter(x => x.level === level); return S.model.els.filter(w => w.kind === 'wall' && w.level === level && !underground(w) && sh.some(s => s.poly.some((p, i) => { const q = s.poly[(i + 1) % s.poly.length], t = S.T[w.type].thick / 12 + .1; return nearest(w.a, p, q).d < t && nearest(w.b, p, q).d < t; })));
}
function foundation() {
  const deep = feet(S.opt.frost || "3'6"), T = S.T[typeOf('footing')], th = T.d / 12; if (!(deep > th)) return toast(`Type how far below the floor the footing's bottom is, more than ${ft(th)}.`, true);
  const all = outerWalls(S.level); if (!all.length) return toast('No walls on this level close an outline yet.', true);
  const W = all.filter(w => !w.phase), kept = all.length - W.length, keeps = kept ? ` ${kept} existing wall${kept > 1 ? 's keep' : ' keeps'} the foundation ${kept > 1 ? 'they have' : 'it has'}.` : ''; if (!W.length) return toast('Every outside wall here is existing, and an existing wall keeps the foundation it has. Draw a footing by hand where you need a new one.', true);      // a remodel: only new walls get a foundation
  const same = (e, w) => e.a && (D(e.a, w.a) < .1 && D(e.b, w.b) < .1 || D(e.a, w.b) < .1 && D(e.b, w.a) < .1), top = r3(th - deep), slab = Math.max(0, ...S.model.els.filter(e => e.kind === 'floor' && e.level === S.level && !e.offset).map(e => S.T[e.type].thick / 12)), wt = S.opt.fwall ?? 'W-CONC8'; let n = 0;
  const own = w => /^W-(CONC|CMU)/.test(w.type) && !w.base && lev(S.level).elev < -3; let stood = 0, mid = 0;      // a concrete or block wall of a basement is its own foundation wall: its footing goes right under it. One that starts at the ground goes down to frost depth as any other
  change(m => { for (const w of W) { if (S.model.els.some(e => e.kind === 'footing' && e.level === w.level && same(e, w))) continue; n++; const c = w.bulge ? { bulge: w.bulge } : {}; if (own(w)) { stood++; add(m, { kind: 'footing', type: T.id, level: w.level, a: [...w.a], b: [...w.b], offset: r3(-slab) }); continue; } add(m, { kind: 'footing', type: T.id, level: w.level, a: [...w.a], b: [...w.b], offset: top }); if (wt && -top - slab > .2) add(m, { kind: 'wall', type: wt, level: w.level, a: [...w.a], b: [...w.b], ...c, base: top, height: r3(-top - slab) }); }
    if (slab) for (const w of betweenUnits(S.level)) if (!S.model.els.some(e => e.kind === 'footing' && e.level === w.level && same(e, w))) { mid++; add(m, { kind: 'footing', type: T.strip ? T.id : 'G-STRIP24', level: w.level, a: [...w.a], b: [...w.b], offset: r3(-slab) }); } });
  toast((n ? (n > stood ? `Footings${wt ? ' and foundation walls' : ''} under ${n - stood} outside wall${n - stood > 1 ? 's' : ''}, ${ft(deep)} deep.` : '') + (stood ? `${n > stood ? ' ' : ''}${stood} concrete or block wall${stood > 1 ? 's stand' : ' stands'} right on ${stood > 1 ? 'their footings' : 'its footing'}, under the slab.` : '') : 'Every outside wall here already has a footing.') + (mid ? ` ${mid} wall${mid > 1 ? 's' : ''} between units ${mid > 1 ? 'stand' : 'stands'} on a footing right under the slab.` : '') + keeps);
}
const footBar = () => S.T[typeOf('footing')].strip ? `<button class="sh-btn sm" data-o="auto">Under the outside walls</button><label>Bottom below floor <input type="text" data-o="frost" value="${esc(S.opt.frost || "3'6")}" style="width:58px"></label><label>Foundation wall <select data-o="fwall">${[['W-CONC8', 'Concrete, 8 in'], ['W-CONC10', 'Concrete, 10 in, dampproofed'], ['W-CMU8', 'Block, 8 in'], ['', 'None']].map(([k, n]) => `<option value="${k}"${(S.opt.fwall ?? 'W-CONC8') === k ? ' selected' : ''}>${n}</option>`).join('')}</select></label>` : '';

// ---------------------------------------------------------------- rooms by their names
const FIN = ['floor', 'ceiling', 'base_f', 'walls'];
// An opened building is a house when its rooms are: a bedroom, and a kitchen, living room or bath beside it, and no rooms of a public building
const homely = els => { const n = els.filter(e => e.kind === 'room').map(e => (e.name || '').toLowerCase()), beds = n.filter(x => /\bbed ?room|\bmaster\b/.test(x)).length; return beds > 0 && beds < 9 && n.some(x => /kitchen|living|family|dining|\bbath|laundry/.test(x)) && !n.some(x => /office|class ?room|corridor|lobby|exam|patient|unit|apartment|conference|tenant|retail|guest ?room/.test(x)); };
const woodWall = /^W-(WOOD|H-|BRICK-WOOD)/, houseLike = () => isHouse() || S.model.els.some(e => e.kind === 'wall' && woodWall.test(e.type));
// a wood building with rooms for the public takes the finishes of such rooms, unless people live or sleep in it
const PUBLIC_ROOM = /sanctuary|nave|worship|chapel|fellowship|\b(wo)?men('?s)?\b|rest ?room|class ?room|conference|waiting|reception|lobby|exam|retail|sales|assembly|gym|infant|toddler|pre-?school|day ?care|multi-?purpose/i, publicRooms = name => !isHouse() && [name, ...S.model.els.filter(e => e.kind === 'room').map(e => e.name || '')].some(n => PUBLIC_ROOM.test(n)) && !S.model.els.some(e => e.kind === 'room' && /bed|guest|living|suite/i.test(e.name || ''));
function finishOf(name, kind) {      // what a room of that name starts with, in a house or in a building for the public. Board goes right on wood joists and trusses
  const f = { ...S.lib.rooms[kind].find(([re]) => !re || new RegExp(re, 'i').test(name || ''))[1] }; if (kind === 'other' && f.ceiling === 'CLG-GWB' && houseLike() && S.lib.finishes.ceiling.some(x => x[0] === 'DRY-WOOD')) f.ceiling = 'DRY-WOOD'; return f;
}
const roomFinish = (name = '') => finishOf(name, houseLike() && !publicRooms(name) ? 'house' : 'other'), sameFinish = (e, f) => FIN.every(k => (e[k] || '') === (f[k] || ''));
const setFinish = (e, f) => { for (const k of FIN) if (f[k]) e[k] = f[k]; else delete e[k]; };
function renameRoom(e, name) {      // a room that still has the finishes its old name gave it takes those of the new one
  const was = FIN.map(k => e[k] || '').join(), kept = ['house', 'other'].some(k => sameFinish(e, finishOf(e.name, k))), open = publicRooms(''); e.name = name; if (kept) setFinish(e, roomFinish(name));
  if (!open && houseLike() && publicRooms('')) for (const r of S.model.els) if (r !== e && r.kind === 'room' && !r.phase && sameFinish(r, finishOf(r.name, 'house'))) setFinish(r, roomFinish(r.name));      // now it is a building for the public, and its other rooms are too
  return kept && FIN.map(k => e[k] || '').join() !== was;
}

// ---------------------------------------------------------------- lights, alarms and receptacles for a whole level
const spreadKind = t => /-RECEP$/.test(t.id) ? 'wall' : !t.head && (t.cost || []).some(c => /^(LT-(?!EXIT|EM)|EL-SMOKE|FA-DEV)/.test(c[0])) ? 'ceil' : '';
const spreadEach = t => S.opt['sp' + t.id] || (spreadKind(t) === 'wall' ? '12' : /^LT-/.test(t.cost[0][0]) ? (t.w * t.d >= 4 ? '64' : '100') : '900');
const spreadBar = () => { const t = S.T[typeOf('item')], k = spreadKind(t); return k ? `<label>${k === 'wall' ? 'One each' : 'One for each'} <input type="text" data-o="sp${esc(t.id)}" value="${esc(spreadEach(t))}" style="width:46px"> ${k === 'wall' ? 'ft of wall' : 'SF'}</label><button class="sh-btn sm" data-o="auto">In every room</button>` : ''; };
const within = (p, P) => P.reduce((on, a, i) => { const b = P[(i + 1) % P.length]; return a[1] > p[1] !== b[1] > p[1] && p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0] ? !on : on; }, false);
function spreadIn(P, sf, t, each) {      // rows and columns as even as the room allows, kept off its walls
  const x = P.map(p => p[0]), y = P.map(p => p[1]), x0 = Math.min(...x), y0 = Math.min(...y), w = Math.max(...x) - x0, h = Math.max(...y) - y0, need = Math.max(1, Math.ceil(sf / each - .1)); let best = null;
  for (let c = 1; c <= 60; c++) for (let r = 1; r <= 60 && c * r <= need * 4; r++) { if (c > 1 && w / c < t.w + .5 || r > 1 && h / r < t.d + .5) continue; const at = []; for (let i = 0; i < c; i++) for (let j = 0; j < r; j++) { const p = [x0 + w * (i + .5) / c, y0 + h * (j + .5) / r]; if (within(p, P)) at.push(p.map(v => Math.round(v * 4) / 4)); } if (at.length < need) continue; const s = at.length * 4 + Math.abs(Math.log(w / c / (h / r))) * need; if (!best || s < best.s) best = { s, at }; }
  return best ? best.at : [];
}
function spreadWall(P, t, each) {      // round the room, turned with their backs to the wall and clear of doors
  const glass = here().filter(w => w.kind === 'wall' && S.T[w.type].glass), pane = (a, b) => { const m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; return glass.some(w => nearest(m, w.a, w.b).d < S.T[w.type].thick / 24 + .15 && nearest(a, w.a, w.b).d < 1.5 && nearest(b, w.a, w.b).d < 1.5); };      // nothing to mount a box on in a glass front
  const solid = P.some((a, i) => !pane(a, P[(i + 1) % P.length])), L = P.map((a, i) => solid && pane(a, P[(i + 1) % P.length]) ? 0 : D(a, P[(i + 1) % P.length])), all = L.reduce((a, b) => a + b, 0), n = Math.max(1, Math.ceil(all / each)), doors = Object.values(S.sol.els).filter(r => r.level === S.level && r.kind === 'door' && r.plan?.c), out = [];
  const ccw = P.reduce((s, a, i) => { const b = P[(i + 1) % P.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0) > 0 ? 1 : -1, put = s => { s = (s % all + all) % all; let i = 0; while ((s > L[i] || !L[i]) && i < P.length - 1) s -= L[i++]; const a = P[i], b = P[(i + 1) % P.length], k = Math.min(Math.max(s, .5), Math.max(.5, L[i] - .5)) / L[i], u = [(b[0] - a[0]) / L[i], (b[1] - a[1]) / L[i]], v = [-u[1] * ccw, u[0] * ccw]; return { p: [r3(a[0] + (b[0] - a[0]) * k + v[0] * t.d / 2), r3(a[1] + (b[1] - a[1]) * k + v[1] * t.d / 2)], rot: ((Math.round(Math.atan2(-v[1], -v[0]) * 180 / Math.PI) - 90) % 360 + 360) % 360 }; };
  for (let i = 0; i < n; i++) for (const go of [0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5]) { const q = put((i + .5) * all / n + go); if (doors.some(d => D(d.plan.c, q.p) < d.plan.w / 2 + .6)) continue; out.push(q); break; }
  return out;
}
// Beside new rooms the existing ones are left as they are; where every room is existing, the job is in those rooms
const roomsToDo = (list, room) => { const old = x => E[room(x)]?.phase === 'old', fresh = list.filter(x => !old(x)); return fresh.length ? fresh : list; };
function spreadSafe(r, t, each, one) {      // outlets where there is water: one beside the sink of a bathroom, or round the room in the others
  const at = spreadWall(r.plan.poly, t, one ? 4 : each).map(q => ({ ...q, type: t.id })); if (!one || at.length < 2) return at; const sink = S.model.els.find(e => e.kind === 'item' && /VANITY|LAV/.test(e.type) && within(e.p, r.plan.poly)); return [sink ? at.sort((x, y) => D(x.p, sink.p) - D(y.p, sink.p))[0] : at[0]];
}
function spreadFit(t, list) {      // the rooms of a home that want this item: outlets not in closets, alarms in bedrooms and in the hall outside them, or one for a floor without bedrooms
  if (forPublic()) return list; const name = x => E[x[0]]?.name || '', small = { test: n => /closet|pantry|stair|shaft|\bw\.?i\.?c\b|storage/i.test(n) && !/living|kitchen|dining|family|bed ?room|office|den\b/i.test(n.replace(/bed ?room closet/i, '')) }, alarm = (t.cost || []).some(c => c[0] === 'EL-SMOKE');
  if (!alarm) return spreadKind(t) === 'wall' && list.some(x => !small.test(name(x))) ? list.filter(x => !small.test(name(x))) : list;
  const bed = list.filter(x => /bed(?!.*(bath|closet))|nursery|guest room|sleep/i.test(name(x))), hall = list.filter(x => /hall|landing|corridor/i.test(name(x))); if (bed.length) return [...bed, ...hall];
  if (S.model.els.some(e => e.kind === 'item' && e.type === t.id && e.level === S.level)) return hall; return hall.length ? hall : [...list].sort((a, b) => b[1].q.area - a[1].q.area).filter(x => !/bath|kitchen|garage|laundry/i.test(name(x))).slice(0, 1);
}
function spreadItems() {
  const t = S.T[typeOf('item')], k = spreadKind(t), n = Number(spreadEach(t)); if (!k) return; if (!(n >= (k === 'wall' ? 2 : 10))) return toast(k === 'wall' ? 'Type a distance of 2 ft or more.' : 'Type a floor area of 10 SF or more.', true);
  const all = Object.entries(S.sol?.els || {}).filter(([, r]) => r.kind === 'room' && r.level === S.level && r.plan?.poly?.length > 2), fresh = roomsToDo(all, x => x[0]), use = spreadFit(t, fresh), R = use.map(x => x[1]), left = all.length - fresh.length, skip = fresh.length - use.length; if (!R.length) return toast('Name the rooms first: Room tool, Name every closed space.', true);
  const have = S.model.els.filter(e => e.kind === 'item' && (e.type === t.id || k === 'wall' && e.type === 'I-H-GFCI') && e.level === S.level), todo = R.filter(r => !have.some(e => within(e.p, r.plan.poly))), safe = S.T['I-H-GFCI'], said = r => E[use.find(x => x[1] === r)[0]]?.name || '', wet = r => k === 'wall' && !forPublic() && safe && /bath|powder|toilet|kitchen|laundry|garage/i.test(said(r)), at = todo.flatMap(r => wet(r) && /kitchen/i.test(said(r)) && /living|dining|family/i.test(said(r)) ? spreadWall(r.plan.poly, t, n).map(q => S.model.els.some(e => e.kind === 'item' && e.level === S.level && isCab(S.T[e.type]) && D(e.p, q.p) < (e.w || S.T[e.type].w) / 2 + 2) ? { ...q, type: safe.id } : q) : wet(r) ? spreadSafe(r, safe, n, /bath|powder|toilet/i.test(said(r))) : k === 'wall' ? spreadWall(r.plan.poly, t, n) : spreadIn(r.plan.poly, r.q.area, t, n).map(p => ({ p, rot: 0 })));
  if (at.length) change(m => at.forEach(q => add(m, { kind: 'item', type: t.id, level: S.level, ...atLid(q.type || t.id, q.p), ...q })));
  toast(at.length ? `${at.length} placed in ${todo.length} room${todo.length > 1 ? 's' : ''}.${todo.length < R.length ? ` ${R.length - todo.length} had some already.` : ''}${at.some(q => q.type) ? ` ${at.filter(q => q.type).length} of them with GFCI protection, where there is water.` : ''}${skip ? (t.cost || []).some(c => c[0] === 'EL-SMOKE') ? ' They go in bedrooms and the hall outside them, or one on a floor without bedrooms.' : ` ${skip} closet${skip > 1 ? 's' : ''} or the like left out.` : ''}${left ? ` The ${left > 1 ? `${left} existing rooms are` : 'existing room is'} left as ${left > 1 ? 'they are' : 'it is'}.` : ''}` : left ? 'Every new room here has some already. To add to an existing room, click in it.' : 'Every room here has some already.');
}

// ---------------------------------------------------------------- sprinkler pipe to a riser
async function joinHeads(at) {
  working('Joining the pipe and working out its price'); try { const r = await api('/api/modeler/heads/join', { json: { model: S.model, pid, level: S.level, start: at, hazard: S.opt.hazard || 'light' } }), q = r.report;
    change(m => { for (const e of r.put) m.els[m.els.findIndex(x => x.id === e.id)] = e; r.add.forEach(e => add(m, e)); });
    dialog(`<h2>Sprinkler pipe joined</h2><p>${q.pieces} piece${q.pieces > 1 ? 's' : ''} of pipe and ${q.heads} heads now run back to one riser.</p><table><thead><tr><th>Size</th><th>Length</th></tr></thead><tbody>${q.sizes.map(([n, f]) => `<tr><td>${esc(n)}</td><td>${num(f)} ft</td></tr>`).join('')}</tbody></table>${q.cost ? `<p style="margin-top:12px"><b>${usd(Math.round(q.cost.total))}</b> more at this project’s prices, ${num(q.cost.hours)} labor hours.</p>` : ''}<p class="note">Sizes come from a table of heads fed. The designer of the system has to calculate the real ones. The valves, the backflow preventer and the service from the street are not included.</p><div class="ft"><button class="sh-btn" id="lno">Take it out</button><button class="sh-btn primary" data-x autofocus>Keep it</button></div>`);
    $('#lno').onclick = () => { $('#dlg').close(); back(-1); };
  } catch (x) { toast(x.message, true); }
}

// ---------------------------------------------------------------- the next floor up
const framed = () => houseLike() ? S.model.units && !S.model.els.some(e => e.kind === 'stair' && e.u) && S.T['F-A-WOOD'] ? 'F-A-WOOD' : 'F-WOOD' : 'F-COMP';
const onGround = t => (t?.cost || []).some(c => /^CONC-SOG/.test(c[0]));
const isLift = e => e?.kind === 'item' && S.T[e.type]?.sys === 'Conveying';      // an elevator: the floors above are open over its car
const wellsOf = id => [...Object.entries(S.sol?.els || {}).filter(([i, r]) => r.kind === 'stair' && r.level === id && r.plan?.well && !E[i]?.deck && phOf(E[i]) !== 'demo').map(([, r]) => r.plan.well.map(p => p.map(r3))), ...Object.entries(S.sol?.els || {}).filter(([i, r]) => isLift(E[i]) && r.level === id && r.plan?.poly && phOf(E[i]) !== 'demo').map(([, r]) => r.plan.poly.map(p => p.map(r3)))];
// Opens the floors above an elevator that was just placed, where they are already there
function openShaft(e) {
  const w = S.sol?.els[e.id]?.plan?.poly; if (!w) return; const c = [w.reduce((a, p) => a + p[0], 0) / w.length, w.reduce((a, p) => a + p[1], 0) / w.length], z = lev(e.level).elev;
  const fl = S.model.els.filter(f => f.kind === 'floor' && lev(f.level).elev > z + 1 && inside(c, f.poly) && !(f.holes || []).some(h => inside(c, h)) && w.every(p => inside(p.map((v, k) => v + (c[k] - v) * .02), f.poly))); if (!fl.length) return;
  change(() => { for (const f of fl) (f.holes ||= []).push(w.map(p => p.map(r3))); }); toast(`Opened the floor on ${fl.map(f => lev(f.level).name).join(' and ')} over the elevator. Undo takes it back.`);
}
// Walls round an elevator on every floor it stops at, with its door in the side that faces the nearest door of the building. A side
// that has a wall already keeps it, and the new walls run up to it.
const lineX = (a, b, c, d) => { const u = [b[0] - a[0], b[1] - a[1]], v = [d[0] - c[0], d[1] - c[1]], m = u[0] * v[1] - u[1] * v[0], k = ((c[0] - a[0]) * v[1] - (c[1] - a[1]) * v[0]) / m; return Math.abs(m) < 1e-9 ? null : [r3(a[0] + u[0] * k), r3(a[1] + u[1] * k)]; };
function shaftWalls(e) {
  const P = S.sol?.els[e.id]?.plan?.poly; if (!P || P.length !== 4) return; const c = core(P), z = lev(e.level).elev, type = 'W-CMU8', half = S.T[type].thick / 24, mids = P.map((p, i) => [(p[0] + P[(i + 1) % 4][0]) / 2, (p[1] + P[(i + 1) % 4][1]) / 2]);
  const on = S.model.levels.filter(l => l.id === e.level || l.elev > z + 1 && S.model.els.some(f => f.kind === 'floor' && f.level === l.id && f.phase !== 'demo' && inside(c, f.poly))), out = mids.map(m => { const L = D(m, c); return [(m[0] - c[0]) / L, (m[1] - c[1]) / L]; });
  const beside = (l, i) => S.model.els.find(w => w.kind === 'wall' && !w.bulge && w.level === l && w.phase !== 'demo' && [.1, .5, .9].every(k => { const q = [P[i][0] + (P[(i + 1) % 4][0] - P[i][0]) * k, P[i][1] + (P[(i + 1) % 4][1] - P[i][1]) * k]; return nearest(q, w.a, w.b).d < S.T[w.type].thick / 24 + 1; }));
  const doors = S.model.els.filter(d => d.kind === 'door' && d.type !== 'D-LIFT' && E[d.host]?.level === e.level).map(d => S.sol?.els[d.id]?.plan?.c).filter(Boolean), far = i => { const q = mids[i].map((v, k) => v + out[i][k] * 3); return Math.min(1e6, ...doors.map(d => D(d, q))); }, free = [0, 1, 2, 3].filter(i => !beside(e.level, i));
  if (!free.length) return toast('Walls stand on every side of the elevator already.'); const front = free.reduce((a, b) => far(b) < far(a) - .01 ? b : a), ids = [];
  change(m => { for (const l of on) {
    const side = [0, 1, 2, 3].map(i => { const w = beside(l.id, i); return w ? { w, a: w.a, b: w.b } : { a: P[i].map((v, k) => v + out[i][k] * (half + .04)), b: P[(i + 1) % 4].map((v, k) => v + out[i][k] * (half + .04)) }; });
    side.forEach((s, i) => { if (s.w) return; const p = side[(i + 3) % 4], n = side[(i + 1) % 4], a = lineX(s.a, s.b, p.a, p.b), b = lineX(s.a, s.b, n.a, n.b); if (!a || !b) return; const id = add(m, { kind: 'wall', type, level: l.id, a, b }).id; ids.push(id); if (i === front) add(m, { kind: 'door', type: 'D-LIFT', host: id, at: r3(D(a, b) / 2) }); });
    for (const r of m.els) if (r.kind === 'room' && r.level === l.id && inside(r.p, P)) r.p = mids[front].map((v, k) => r3(v + out[front][k] * 2.5));      // a room named where the shaft stands keeps its name in front of it
  } });
  if (!ids.length) return; S.sel = new Set(ids); refresh(); toast(`${S.T[type].name}, round the elevator on ${on.map(l => l.name).join(', ')}, with a door on each. They are selected: pick another type on the right if you like.`);
}
const canRise = () => { const up = above(S.level); return (S.sol?.shells || []).some(s => s.level === S.level) && !S.model.els.some(e => e.level === up?.id && ['wall', 'floor'].includes(e.kind)); };
function upstairs(list, from, to, left) {      // what a copy leaves behind when it goes up a floor, and what it changes
  if (lev(to).elev <= lev(from).elev) return list; const no = (e, n) => { left.add(n); return null; }, wells = wellsOf(from), low = levNo(from) === 0;
  return list.map(e => {
    if (e.kind === 'stair' && !above(to) && !e.height) return no(e, 'the stair, which has no level to climb to'); if (e.stair && !above(to) && !E[e.stair]?.height) return null; if (!low) return e;
    if (e.kind === 'footing' || underground(e)) return no(e, 'the foundation'); if (e.kind === 'door' && S.T[E[e.host]?.type]?.ext) return no(e, 'outside doors');
    if (e.kind === 'floor' && onGround(S.T[e.type]) && !e.offset) return { ...e, type: framed(), holes: [...(e.holes || []), ...wells.filter(w => within(core(w), e.poly))] }; return e;
  }).filter(Boolean);
}
const forPublic = () => S.opt.lpub != null ? !!S.opt.lpub : !isHouse() && !((S.model.units || []).length && S.model.els.some(e => e.kind === 'room' && /bed|kitchen/i.test(e.name || '')));      // whose plumbing: a business, or a home or apartment
const isHall = x => x.per * x.per / x.area > 24 && 2 * x.area / x.per < 9;      // a closed space that is long and narrow
// a space with only existing walls round it is an existing room: its finishes stand already
const stoodRoom = s => { const W = S.model.els.filter(e => e.kind === 'wall' && e.a && e.level === s.level && e.phase !== 'demo'); if (!W.some(w => w.phase === 'old')) return false; return s.poly.every((p, i) => { const q = s.poly[(i + 1) % s.poly.length]; if (D(p, q) < 1.5) return true; const m = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], n = W.map(w => [w.bulge ? wNear(m, w).d : nearest(m, w.a, w.b).d - S.T[w.type].thick / 24, w]).sort((x, y) => x[0] - y[0])[0]; return n[0] < .4 && n[1].phase === 'old'; }); };
const roomName = (m, s) => { const w = isHouse() ? 'Hall' : 'Corridor', n = m.els.filter(e => e.kind === 'room'), told = s && traceName(s); if (told) { let k = 1; while (n.some(e => e.name === (k > 1 ? `${told} ${k}` : told))) k++; return k > 1 ? `${told} ${k}` : told; } if (!s || !isHall(s)) return `Room ${n.length + 1}`; const k = n.filter(e => (e.name || '').startsWith(w)).length; return k ? `${w} ${k + 1}` : w; };
// Which way a new door swings, as its flip: into the room and not into the hall, out of a closet too small to stand in, out of the
// building unless it is a house, out of a room for many people. It is hinged on the side of the nearer cross wall. Space turns it.
const dwells = s => /\b(guest|bed ?room|living|suite|studio|apartment|kitchenette)/i.test(E[s?.room]?.name || '');      // people live or sleep there: its own entrance swings in, as at home
function swingFor(host, at, type) {
  const w = E[host], t = S.T[type]; if (!w || w.bulge || !t || t.leaf === 0) return 0; const drawn = traceDoor(w, at); if (drawn && !!drawn.pair === (t.leaf === 2)) return drawn.flip; const { p: c, u } = wAt(w, at), h = S.T[w.type].thick / 24 + .4, n = [-u[1], u[0]], q = s => [c[0] + n[0] * h * s, c[1] + n[1] * h * s], sp = (S.sol?.spaces || []).filter(x => x.level === w.level);
  const of = s => sp.find(x => inside(q(s), x.poly) && !(x.inner || []).some(i => inside(q(s), i))), A = of(1), B = of(-1), house = isHouse(); let s = 1;
  if (!A && !B) return 0; if (!A || !B) { s = A ? 1 : -1; if (S.T[w.type].ext && !house && !dwells(A || B)) s = -s; }
  else { const pick = (x, y) => isHall(x) !== isHall(y) ? isHall(y) : Math.abs(x.area - y.area) > 1 ? x.area < y.area : true; s = pick(A, B) ? 1 : -1; const into = s > 0 ? A : B; if (into.area < 40 || !house && into.area > 750) s = -s; }
  const room = s > 0 ? A : B; let hand = 0; if (room) { const o = q(s), far = k => Math.min(1e6, ...room.poly.map((a, i) => { const x = cross(o, [o[0] + u[0] * k * 1e3, o[1] + u[1] * k * 1e3], a, room.poly[(i + 1) % room.poly.length]); return x ? D(o, x) : 1e6; })), a = far(-1), b = far(1); if (b < a - .5) hand = 2; }
  return (s < 0 ? 1 : 0) | hand;
}
// A door fits the wall it goes in until a door type is picked by hand: an inside door in a partition, an entrance in a glass front
// The wall type for a wall from a to b: until a type is picked by hand, a wall drawn inside a closed outside-wall space is a partition
function wallFor(a, b) {
  const now = typeOf('wall'); if (S.chose?.wall || !S.T[now].ext || /^W-(STOREFRONT|CURTAIN)/.test(now)) return now;
  const m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, n = [-(b[1] - a[1]) / L, (b[0] - a[0]) / L];
  const sp = (S.sol?.spaces || []).filter(s => s.level === S.level), within = q => sp.some(s => inside(q, s.poly));
  if (!within([m[0] + n[0] * 1.5, m[1] + n[1] * 1.5]) || !within([m[0] - n[0] * 1.5, m[1] - n[1] * 1.5])) return now;      // both sides are indoors
  const out = outerWalls(S.level), to = isHouse() && S.T['W-H-PART'] ? 'W-H-PART' : S.T['W-WOOD4'] && out.length && out.every(w => woodWall.test(w.type)) ? 'W-WOOD4' : S.T['W-STUD4'] ? 'W-STUD4' : null; if (!to) return now;
  if (!S.saidWall) { S.saidWall = true; toast(`This wall is inside the building, so it is drawn as a partition (${S.T[to].name}). Pick a type in the bar if you want another.`); }
  return to;
}
// Over garage walls alone the roof has no insulation, and metal building walls get a metal building roof, until a roof type is picked
const roofFor = level => { const now = typeOf('roof'), W = outerWalls(level); if (!S.chose?.roof && W.length && W.every(w => S.T[w.type]?.shell) && S.T['R-SHELL']) return 'R-SHELL'; return now === 'R-SHINGLE' && !S.chose?.roof && W.length && W.every(w => w.type === 'W-H-GARAGE') && S.T['R-SHINGLE-G'] ? 'R-SHINGLE-G' : now; };
// what a wall leaves free between the faces of the walls it meets at its ends, and a drawn opening kept inside it
const freeRun = w => { const L = D(w.a, w.b), end = q => Math.max(0, ...here().filter(x => x.kind === 'wall' && x.id !== w.id && x.phase !== 'demo' && !x.bulge).map(x => { const l = D(x.a, x.b) || 1, k = Math.abs((w.b[0] - w.a[0]) * (x.b[1] - x.a[1]) - (w.b[1] - w.a[1]) * (x.b[0] - x.a[0])) / (l * (L || 1)), h = S.T[x.type].thick / 24; return k > .3 && nearest(q, x.a, x.b).d < .05 ? h / k : 0; })); return [end(w.a), L - end(w.b)]; };
const gapIn = (w, gap, wide) => { if (w.bulge) return gap; const [a, b] = freeRun(w), h = wide / 2; if (b - a < wide) return gap; const at = Math.max(a + h, Math.min(b - h, gap.at)); return Math.abs(at - gap.at) < 1 ? { ...gap, at } : gap; };
const doorOff = (host, gap) => { const w = S.T[doorFor(host, false, gap.at)].w; return Math.abs(gap.w / w - 1) < .4 && Math.abs(gap.w - w) > .2; };      // a drawn door that is wider or narrower than the type it gets
// The room on the inner side of an outside wall is one that customers walk into, so it gets glass: an entrance door and storefront windows
const SHOP = /\b(sales|retail|store|shop|showroom|lobby|reception|vestibule|dining|waiting|entry|entrance|foyer|market|cafe|boutique)\b/i, NOSHOP = /storage|store ?room|stock|\bback\b|kitchen/i;
function shopSide(w, at) { if (!w || w.bulge) return null; const { p: c, u } = wAt(w, at), h = S.T[w.type].thick / 24 + .6; for (const s of [1, -1]) { const q = [c[0] - u[1] * h * s, c[1] + u[0] * h * s], sp = (S.sol?.spaces || []).find(x => x.level === w.level && inside(q, x.poly)), n = E[sp?.room]?.name || ''; if (SHOP.test(n) && !NOSHOP.test(n)) return sp; } return null; }
function windowFor(host, say, at) {
  const now = typeOf('window'), w = E[host], t = S.T[w?.type]; if (S.chose?.window || isHouse() || !t?.ext || t.glass || !S.T['N-SF-8070'] || at == null || !shopSide(w, at)) return now; const L = wLen(w), k = S.T['N-SF-8070'].w / 2; if (at < k || at > L - k) return now;
  if (say && !S.toldWin) { S.toldWin = true; setTimeout(() => toast('A storefront window here, because of the room behind it. To choose yourself, pick a window type in the bar.'), 0); } return 'N-SF-8070';
}
function doorFor(host, say, at) {
  const now = typeOf('door'); if (S.chose?.door) return now; const front = at != null && !isHouse() && S.T[E[host]?.type]?.ext && shopSide(E[host], at); const w = S.T[E[host]?.type] || {}, house = isHouse();
  const drawn = at != null && traceDoor(E[host], at), pair = drawn?.pair, want = pair && !w.glass && (!w.ext || !house) ? (house ? 'D-H-PAIR' : 'D-HM-6070') : !w.ext || at != null && E[host].phase === 'old' && bothSides(E[host])(at) ? (house ? drawn && drawn.w < 2.5 ? 'D-H-IN24' : 'D-H-IN28' : 'D-WD-3070') : w.glass || front ? 'D-AL-3070' : house ? 'D-H-ENTRY' : 'D-HM-3070'; if (!S.T[want] || want === now) return now;
  if (say && !S.toldDoor) { S.toldDoor = true; setTimeout(() => toast(`${S.T[want].name.split(',')[0]} here, because of the ${front ? 'room it opens into' : 'wall it is in'}. To choose yourself, pick a door type in the bar.`), 0); } return want;
}
// What "the same rooms" takes up a floor besides the shell: inside walls with their doors and windows, rooms and ceilings
// The stairs that arrive on this level, when none goes on from here: the next floor needs them again in the same place
function stairsUp(l) {
  const i = levNo(l), low = S.model.levels[i - 1]; if (!low || S.model.els.some(e => e.kind === 'stair' && e.level === l && e.phase !== 'demo')) return []; const st = S.model.els.filter(e => e.kind === 'stair' && e.level === low.id && !e.height && e.phase !== 'demo'), ids = new Set(st.map(e => e.id));
  return [...st, ...S.model.els.filter(e => ids.has(e.stair))];
}
const betweenUnits = l => S.model.els.filter(e => e.kind === 'wall' && e.level === l && e.a && !e.phase && /^W-A-PARTY/.test(e.type));      // they stand on each other from the footing to the roof
function riseSame() { const out = new Set(outerWalls(S.level).map(w => w.id)), W = S.model.els.filter(onHere).filter(e => e.kind === 'wall' && !out.has(e.id) && e.phase !== 'demo'), ids = new Set(W.map(w => w.id)); return [...W, ...S.model.els.filter(e => ids.has(e.host)), ...S.model.els.filter(onHere).filter(e => ['room', 'ceiling'].includes(e.kind) || e.kind === 'item' && e.phase !== 'demo' && !isLift(e) && e.type !== 'I-RTU' && !S.T[e.type].roofcut)]; }      // fixtures, lights and outlets go along; a lift, a rooftop unit and what cuts the roof do not
// A basement under the lowest floor: concrete walls under the outside walls, their footings and a slab, and the slab on the ground over it becomes a framed floor
const canSink = () => !S.model.els.some(e => ['wall', 'floor'].includes(e.kind) && lev(e.level).elev < lev(S.level).elev - 1) && (S.sol?.shells || []).some(s => s.level === S.level) && outerWalls(S.level).some(w => !/^W-(CONC|CMU)/.test(w.type));
function cellar(ev, how) {
  if (!how && isMixed(S.level)) return mixAsk('a basement', k => cellar(ev, k));
  const from = S.level, W = [...wallsFor(from, how), ...betweenUnits(from)], sh = how ? [] : (S.sol?.shells || []).filter(s => s.level === from), ph = W.every(w => w.phase === 'old') ? { phase: 'old' } : {}, over = S.T[framed()], rise = houseLike() ? 9 : 12, slab = S.T[houseLike() ? 'F-H-SLAB' : 'F-SLAB'] || kindTypes('floor').find(onGround), same = (e, w) => e.a && (D(e.a, w.a) < .1 && D(e.b, w.b) < .1 || D(e.a, w.b) < .1 && D(e.b, w.a) < .1); let to;
  const old = new Set(S.model.els.filter(e => e.level === from && (e.kind === 'footing' && e.a || underground(e)) && W.some(w => same(e, w))).map(e => e.id));
  change(m => {
    m.els = m.els.filter(e => !old.has(e.id)); to = freeLevel(m); m.levels.push({ id: to, name: 'Basement', elev: r3(lev(from).elev - rise) }); m.levels.sort((a, b) => a.elev - b.elev);
    for (const w of W) { const c = { level: to, a: [...w.a], b: [...w.b] }; add(m, { kind: 'wall', type: 'W-CONC10', ...c, ...(w.bulge ? { bulge: w.bulge } : {}), height: r3(rise - over.thick / 12), ...ph, ...(how && w.phase ? { phase: w.phase } : {}) }); add(m, { kind: 'footing', type: 'G-STRIP24', ...c, offset: r3(-slab.thick / 12), ...ph, ...(how && w.phase ? { phase: w.phase } : {}) }); }
    for (const s of sh) add(m, { kind: 'floor', type: slab.id, level: to, poly: clone(s.poly), follow: to, ...ph });
    for (const e of m.els) if (e.kind === 'floor' && e.level === from && !e.offset && onGround(S.T[e.type])) e.type = over.id;
  });
  if (how) floorsAfter(to, slab.id, how); setLevel(to); toast(`A basement ${ft(rise - over.thick / 12)} high, with ${W.length} concrete walls, their footings and a slab. The floor over it is framed now.${ph.phase ? ' It stands already, as the house does, so it is not priced.' : how === 'stand' ? ' Under the existing part it stands already, so only the new part is priced. Next: Dig the basement out, on the right.' : how === 'part' ? ' It is under the new part only. Digging beside the existing foundation can need shoring or underpinning, which is not priced.' : ' Next: Stair, windows, and Dig the basement out, on the right.'}`);
}
function nextFloor(same, how) {
  if (!how && isMixed(S.level)) return mixAsk('a next floor', k => nextFloor(same, k), true);
  const inner = (same ? riseSame() : betweenUnits(S.level).map(clone)).filter(e => how !== 'part' || e.phase !== 'old'), mine = new Set(wallsFor(S.level, how).map(w => w.id)); for (let i = inner.length; i--;) if (inner[i].kind === 'wall' && mine.has(inner[i].id)) inner.splice(i, 1);
  const from = S.level, W = wallsFor(from, how), sh = how === 'stand' || how === 'part' ? [] : (S.sol?.shells || []).filter(s => s.level === from), cars = S.model.els.filter(e => isLift(e) && e.phase !== 'demo' && lev(e.level).elev < lev(from).elev - 1 && S.sol?.els[e.id]?.plan?.poly), climbs = same ? stairsUp(from) : [], outer = new Set(outerWalls(from).map(w => w.id)), opened = [], walked = same ? unitsOutside(from, outer) : new Set(), wells = [...wellsOf(from), ...cars.map(e => S.sol.els[e.id].plan.poly.map(p => p.map(r3)))], had = above(from), rise = had ? had.elev - lev(from).elev : houseLike() ? 9 : 12; if (!W.length) return toast('No walls on this level close an outline yet.', true); let to, moved = false, tore = false;
  change(m => {
    let up = had; if (!up) { up = { id: freeLevel(m), name: `Level ${m.levels.length + 1}`, elev: r3(lev(from).elev + rise) }; m.levels.push(up); } to = up.id; const wasRoof = up.name === 'Roof'; if (wasRoof) { let n = m.levels.filter(l => l.elev >= -2 && l.elev <= up.elev).length; while (m.levels.some(l => l.name === `Level ${n}`)) n++; up.name = `Level ${n}`; }      // it was the roof's, and is a floor now
    let top = above(to); if (!top) { top = { id: freeLevel(m), name: wasRoof ? 'Roof' : `Level ${m.levels.length + 1}`, elev: r3(up.elev + rise) }; m.levels.push(top); }
    const roofs = m.els.filter(e => e.kind === 'roof' && e.level === to && e.phase !== 'demo').map(r => {      // an existing roof comes out, and one like it goes on top
      if (r.phase !== 'old') return r; const x = clone(r); delete x.id; delete x.mark; delete x.phase; r.phase = 'demo'; tore = true; return add(m, x); });
    for (const r of roofs) { r.level = top.id; if (r.follow === from) r.follow = to; moved = true; } for (const w of m.els) if (w.roof && roofs.some(r => r.id === w.roof)) delete w.roof; if (moved) for (const e of m.els) if (e.kind === 'item' && e.level === to) e.level = top.id;
    for (const w of W) { const { type, a, b, bulge, id } = w, n = add(m, { kind: 'wall', type, level: to, a: [...a], b: [...b], ...(bulge ? { bulge } : {}), ...(how === 'stand' && w.phase === 'old' ? { phase: 'old', ...(w.indoors ? { indoors: true } : {}) } : {}) }); for (const o of m.els.filter(x => (x.kind === 'window' || x.kind === 'door' && walked.has(x.u)) && x.host === id && !(n.phase && x.phase === 'demo'))) { const x = clone(o); delete x.id; delete x.mark; delete x.phase; delete x.u; delete x.uk; const y = add(m, { ...x, host: n.id, ...(n.phase ? { phase: 'old' } : {}) }); if (o.u) opened.push([y.id, o.u, o.uk]); } }
    for (const s of sh) add(m, { kind: 'floor', type: framed(), level: to, poly: clone(s.poly), follow: to, ...(wells.some(w => within(core(w), s.poly)) ? { holes: wells.filter(w => within(core(w), s.poly)) } : {}) });
    for (const r of roofs) if (!['flat', 'shaped'].includes(r.shape || S.T[r.type].shape || 'flat')) attach(r);
    index(); decksUnder(m, from);
  });
  if (inner.length) put(upstairs(inner, from, to, new Set()), to, [0, 0]);
  if (same && opened.length) change(m => { const R = m.els.filter(e => e.kind === 'room' && e.u), over = {}; for (const r of R) if (r.level === from) { const c = R.find(x => x.level === to && x.uk === r.uk && D(x.p, r.p) < .1); if (c) over[r.u] = c.u; } for (const [id, u, uk] of opened) { const e = m.els.find(x => x.id === id); if (e && over[u] && uk) { e.u = over[u]; e.uk = uk; } } }, true);      // what opens in the outside walls belongs to the rooms upstairs
  let last = null; if (climbs.length) { const n = new Set(S.model.els.map(e => e.id)); put(climbs, from, [0, 0]); last = () => { for (const e of S.model.els.filter(e => e.kind === 'stair' && !n.has(e.id))) openAbove(e, true); toast(said); }; }
  else if (wells.length) last = () => rimRails(S.model.els.filter(e => e.kind === 'stair' && !e.deck && e.level === from && phOf(e) !== 'demo'));
  if (how === 'stand' || how === 'part') floorsAfter(to, framed(), how, wells, last); else if (last) S.afterSol = last;
  setLevel(to); const said = `${lev(to).name} has the outside walls and windows of ${lev(from).name}${inner.length && !same ? ', the walls between units' : inner.length ? `, its inside walls, doors, rooms and ceilings${inner.some(e => e.kind === 'item') ? ', its fixtures and other items,' : ','}` : ''} and a framed floor${wells.length ? ' open at the stair' : ''}${climbs.length ? `. The stair goes on from ${lev(from).name}` : ''}${tore ? ', and a new roof on top. The existing roof is marked to be removed' : moved ? ', and the roof on top' : ''}. You are on it now.${walked.size ? ' The rooms open to the outside, so their entrance doors came along. Draw the walkway they lead to with Deck or porch.' : ''}`; toast(said);
}
// Units that are entered from outside, as in a motel: a door in an outside wall, none to a corridor and no stair of their own
function unitsOutside(level, outer) {
  const out = new Set(); for (const c of new Set(S.model.els.filter(onHere).map(e => e.u).filter(Boolean))) { const L = unitEls(c), D0 = L.filter(e => e.kind === 'door'); if (D0.some(e => outer.has(e.host)) && !L.some(e => e.kind === 'stair') && D0.every(e => outer.has(e.host) || E[e.host]?.u === c)) out.add(c); } return out;
}

/* One click: a dimension along a whole wall, from end to end, with each door and window in it and each wall that meets it. */
function dimWall(e) {
  const walls = (S.sel.size > 1 ? [...S.sel].map(i => E[i]) : [e]).filter(w => w?.kind === 'wall' && !w.bulge && w.level === S.level && S.sol?.els[w.id]?.plan?.poly);
  if (!walls.length) return toast('Select a straight wall on this level first.', true);
  const all = here().filter(w => w.kind === 'wall'), mid = [0, 1].map(i => all.reduce((a, w) => a + w.a[i] + w.b[i], 0) / (2 * all.length)), made = [];
  for (const w of walls) {
    const L = D(w.a, w.b), u = [(w.b[0] - w.a[0]) / L, (w.b[1] - w.a[1]) / L], n = [-u[1], u[0]], h = S.T[w.type].thick / 24, s = p => (p[0] - w.a[0]) * u[0] + (p[1] - w.a[1]) * u[1], y = p => (p[0] - w.a[0]) * n[0] + (p[1] - w.a[1]) * n[1];
    const side = y(mid) > 0 ? -1 : 1, poly = S.sol.els[w.id].plan.poly, face = poly.filter(p => y(p) * side > 0), ends = face.length > 1 ? face : poly, pts = [ends.reduce((a, p) => s(p) < s(a) ? p : a), ends.reduce((a, p) => s(p) > s(a) ? p : a)];
    for (const o of here()) if (o.host === w.id) { const c = hostPlan(o); if (c) pts.push([c.c[0] - c.u[0] * c.w / 2, c.c[1] - c.u[1] * c.w / 2], [c.c[0] + c.u[0] * c.w / 2, c.c[1] + c.u[1] * c.w / 2]); }
    for (const o of all) if (o !== w && !o.bulge) for (const q of [o.a, o.b]) if (Math.abs(y(q)) < h + .05 && s(q) > 1 && s(q) < L - 1 && !pts.some(p => Math.abs(s(p) - s(q)) < .25)) pts.push([q[0] - n[0] * y(q), q[1] - n[1] * y(q)]);      // a wall that ends on this one, at its center
    pts.sort((a, b) => s(a) - s(b)); const keep = pts.filter((p, i) => !i || s(p) - s(pts[i - 1]) > .02);
    const a = keep[0], off = side * (h + 3) - y(a);
    made.push(addMark({ kind: 'dim', level: S.level, pts: keep.map(p => ({ p: p.map(r3) })), u, off: r3(off), ...(keep.length > 2 ? { total: true } : {}) }));
  }
  S.sel = new Set(made); side(); draw(); toast(made.length === 1 ? 'The wall is dimensioned with its openings. Drag the line to move it.' : `${made.length} walls are dimensioned with their openings.`);
}

/* Single panels of a glass wall. Each bay between mullions and rails can be vision glass or a solid panel (spandrel glass or an
   insulated panel), which adds the panel price on top of the wall's own. */
function panelGrid(e) {
  const b = S.sol?.els[e.id]?.plan?.bays; if (!b || e.grid?.bars) return ''; const [n, m] = b, on = new Set((e.panels || []).map(c => c.join(','))), q = S.sol.els[e.id].q;
  if (n * m < 2) return row('Panels', '<span>Type a mullion or rail spacing above to get panels.</span>'); if (n * m > 600) return row('Panels', '<span>Too many to show here.</span>');
  const sz = Math.max(9, Math.min(22, Math.floor(232 / n))); let h = '';
  for (let k = m - 1; k >= 0; k--) { h += '<div style="display:flex;gap:2px;margin-bottom:2px">'; for (let i = 0; i < n; i++) { const s = on.has(i + ',' + k); h += `<button data-a="panel" data-i="${i},${k}" aria-pressed="${s}" aria-label="Panel ${i + 1} from the start, row ${k + 1} from the foot, ${s ? 'solid' : 'glass'}" title="Bay ${i + 1}, row ${k + 1}" style="width:${sz}px;height:${sz}px;padding:0;border:1px solid var(--line,#9aa4ad);border-radius:2px;cursor:pointer;background:${s ? '#5E676E' : '#CFE6F3'}"></button>`; } h += '</div>'; }
  return `<div style="margin:8px 0"><div style="font-weight:600;margin-bottom:4px">Panels, with the wall's start on the left</div>${h}<p>Light is glass, dark is a solid panel. Click a panel to change it.${q.solid ? ` ${num(q.solid)} SF solid. <button class="lnk" data-a="nopanels">All glass</button>` : ''}</p></div>`;
}
function panelFlip(e, at) { const c = at.split(',').map(Number); change(() => { const L = (e.panels || []).filter(x => x[0] !== c[0] || x[1] !== c[1]); if (L.length === (e.panels || []).length) L.push(c); if (L.length) e.panels = L; else delete e.panels; }); }
// The estimate's list of what the model lacks: a click on a line opens the tool that adds it, with the likely item picked
const LACKS = [[/fuel tank/i, 'I-FUELTANK', 'I-FUELTANK'], [/tank gauge/i, 'I-FUELGAUGE', 'I-FUELGAUGE'], [/exit signs/i, 'FT-EXIT', 'FT-EXIT'], [/electric (service|feed)/i, 'I-H-SERV', 'I-PANEL'], [/receptacle/i, 'I-RECEP', 'I-RECEP'], [/\blights?\b/i, 'I-H-LIGHT', 'I-TROFFER'], [/water heater/i, 'I-H-WH', 'I-WH'], [/toilet/i, 'I-H-WC', 'I-WC'], [/smoke/i, 'I-H-SMOKE', 'I-H-SMOKE'], [/makeup air/i, 'RS-MAU', 'RS-MAU'], [/exhaust fan/i, 'RS-EF', 'RS-EF'], [/grease interceptor/i, 'RS-GI', 'RS-GI'], [/three-compartment/i, 'RS-3C', 'RS-3C'], [/hand sink/i, 'RS-HAND', 'RS-HAND'], [/heating/i, 'I-H-FURN', 'I-RTU']];
const steep = r => { const p = r.pitch ?? S.T[r.type]?.pitch ?? 6; return ['flat', 'shaped'].includes(r.shape || S.T[r.type]?.shape || 'flat') || p <= 2 ? 0 : p; };      // a roof too steep for a rooftop unit
function lackGoes(what, at) {      // [the tool, or 'pick'; the item type or the object's id]
  const m = /^Select (?:the|its) (roof|stair|elevator)\b/.exec(at);
  if (m) { const a = S.model.els.filter(e => m[1] === 'elevator' ? e.kind === 'item' && isLift(e) : e.kind === m[1] && !(m[1] === 'roof' && (/^R-CANOPY/.test(e.type) || /drains/i.test(what) && (!membrane(S.T[e.type]) || drainsOn(e).length)))); return a.length === 1 ? ['pick', a[0].id] : null; }
  if (/toilet/i.test(what)) { const r = S.model.els.find(e => isRest(e) && !wetIn(e).length); if (r) return ['pick', r.id]; }      // a restroom's own button puts them in
  const t = TOOLS.flatMap(g => g[1]).find(x => at.startsWith(x[1] + ' tool')); if (!t) return null;
  return [t[0], t[0] === 'item' ? (k => k === 'I-RTU' && S.model.els.some(e => e.kind === 'roof' && steep(e)) ? 'I-H-HP' : k)((LACKS.find(x => x[0].test(what)) || [])[isHouse() ? 1 : 2]) : ''];
}
function lackGo(what, at) {
  const g = lackGoes(what, at); if (!g) return; tab('model');
  if (g[0] === 'pick') { const l = levelOf(E[g[1]]); if (l && l !== S.level) setLevel(l); setTool('select'); S.sel = new Set([g[1]]); return refresh(); }
  if (/fuel pipe/i.test(what)) S.pick.pipe = 'P-FUEL'; if (g[0] === 'footing') { const pad = /^pad/i.test(what), y = S.lib.types.find(t => t.kind === 'footing' && !!t.strip !== pad && !t.round); if (y && !!S.T[typeOf('footing')].strip === pad) S.pick.footing = y.id; }
  if (g[1] && S.T[g[1]]) S.pick.item = g[1]; setTool(g[0]);
}
// A fixture or a piece of furniture on the plan, with its own lines (app/bimlook.py): filled outlines first, then what is inside them
function figure(sym, color, on, high) {
  const draw = (r, fill) => { g.beginPath(); r.forEach((q, i) => { const c = X(q); i ? g.lineTo(...c) : g.moveTo(...c); }); if (fill && !high) { g.fillStyle = '#fff'; g.globalAlpha = .9; g.fill(); g.fillStyle = color; g.globalAlpha = .45; g.fill(); g.globalAlpha = 1; } g.stroke(); };
  g.strokeStyle = on ? P.sel : P.soft; if (high) g.setLineDash([4, 3]); for (const [f, r] of sym) { g.lineWidth = f ? on ? 1.8 : 1.1 : .8; draw(r, f); } g.setLineDash([]);
}
