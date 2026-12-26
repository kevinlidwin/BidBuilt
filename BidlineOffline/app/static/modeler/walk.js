'use strict';
// Walking through the building: the 3D view from eye height. W A S D or the arrow keys move, dragging looks around, stairs are climbed and doors
// are walked through. What is under the feet and in the way is found on the shapes that are drawn, so an opened Revit or IFC building works too.
const WALK = { on: false, eye: 5.5, step: 1.9, fast: 13, slow: 5.5, body: .9 }, WALKKEY = { w: 'f', arrowup: 'f', s: 'b', arrowdown: 'b', a: 'l', d: 'r', arrowleft: 'tl', arrowright: 'tr', shift: 'run' };
const walkOver = p => /door|^room$|space/i.test(p.kind || '');      // not in the way: doors open, and the space of a room is air
// the nearest thing along a line {d: feet, part}, or nothing. skip(part) leaves parts out
function walkRay(o, d, far, skip) {
  let best = null; const lim = () => best ? best.d : far;
  for (const b of v3.batches) { if (b.name === 'ghost' || b.name === 'net' || b.name === 'lawn' || b.name === 'lining') continue; const P = b.pos;
    for (const p of b.parts) { if (p.hidden || p.far && !/site|ground|terrain/i.test(p.kind || '') || !p.tn || skip?.(p)) continue; if (!p.bb) v3.box({ parts: [p], pos: P }, () => true); const [lo, hi] = p.bb; let t0 = 0, t1 = lim(), out = false;
      for (let k = 0; k < 3 && !out; k++) { if (Math.abs(d[k]) < 1e-9) { out = o[k] < lo[k] || o[k] > hi[k]; continue; } const a = (lo[k] - o[k]) / d[k], c = (hi[k] - o[k]) / d[k]; t0 = Math.max(t0, Math.min(a, c)); t1 = Math.min(t1, Math.max(a, c)); out = t0 > t1 + 1e-6; } if (out) continue;
      for (let i = p.t0 * 9, e = i + p.tn * 9; i < e; i += 9) { const ux = P[i + 3] - P[i], uy = P[i + 4] - P[i + 1], uz = P[i + 5] - P[i + 2], vx = P[i + 6] - P[i], vy = P[i + 7] - P[i + 1], vz = P[i + 8] - P[i + 2], qx = d[1] * vz - d[2] * vy, qy = d[2] * vx - d[0] * vz, qz = d[0] * vy - d[1] * vx, k = ux * qx + uy * qy + uz * qz; if (k > -1e-9 && k < 1e-9) continue;
        const sx = o[0] - P[i], sy = o[1] - P[i + 1], sz = o[2] - P[i + 2], f = (sx * qx + sy * qy + sz * qz) / k; if (f < 0 || f > 1) continue; const wx = sy * uz - sz * uy, wy = sz * ux - sx * uz, wz = sx * uy - sy * ux, g = (d[0] * wx + d[1] * wy + d[2] * wz) / k; if (g < 0 || f + g > 1) continue; const t = (vx * wx + vy * wy + vz * wz) / k; if (t > 1e-6 && t < lim()) best = { d: t, part: p }; } } }
  return best;
}
// the floor under a point: the highest one that a step up reaches
function walkFloor(x, y, z) { const h = walkRay([x, y, z + WALK.step], [0, 0, -1], 400, p => /door|window|^room$|space|railing|footing|foundation|pile/i.test(p.kind || '')); return h ? z + WALK.step - h.d : WALK.low; }
const walkClear = (x, y, z, d, far) => [2.1, 4.4].every(h => !walkRay([x, y, z + h], d, far, walkOver));
// how far a place is from what stands around it, and the way with the longest view
function walkWide(p, z) { let near = 60, far = 0, way = [0, 1]; for (let i = 0; i < 16; i++) { const t = i * Math.PI / 8, d = [Math.cos(t), Math.sin(t), 0], k = Math.min(...[3, 5.5].map(h => walkRay([p[0], p[1], z + h], d, 60, walkOver)?.d ?? 60)); near = Math.min(near, k); if (k < 60 && k > far) { far = k; way = [d[0], d[1]]; } } return { near, far, way }; }
// a roomy place under a roof in an opened building: in its largest rooms, or anywhere over its floors when it names no rooms
function walkIndoors(a, b) {
  const L = [...S.shown].flatMap(i => (S.ref[i]?.levels || []).map(l => l.elev)).filter(z => z > -4).sort((p, q) => p - q), z = L.find(e => e > -.5) ?? L[0]; if (z == null) return null;
  const rooms = v3.batches.filter(q => S.shown.has(q.name)).flatMap(q => q.parts.filter(p => /^room$|space/i.test(p.kind || '') && p.tn).map(p => { if (!p.bb) v3.box({ parts: [p], pos: q.pos }, () => true); return p.bb; })).filter(q => q && Math.abs(q[0][2] - z) < 3).sort((p, q) => (q[1][0] - q[0][0]) * (q[1][1] - q[0][1]) - (p[1][0] - p[0][0]) * (p[1][1] - p[0][1])).slice(0, 4);
  let best = null; for (const [lo, hi] of rooms.length ? rooms : [[a, b]]) { const n = rooms.length ? 3 : 7, z0 = rooms.length ? lo[2] : z;
    for (let i = 1; i <= n; i++) for (let j = 1; j <= n; j++) { const p = [lo[0] + (hi[0] - lo[0]) * i / (n + 1), lo[1] + (hi[1] - lo[1]) * j / (n + 1)], f = walkFloor(p[0], p[1], z0); if (Math.abs(f - z0) > 1.2 || !walkRay([p[0], p[1], f + 5], [0, 0, 1], 40, walkOver)) continue; const w = walkWide(p, f), v = Math.min(w.near, 6) * 4 + w.far; if (w.near > 1.2 && (!best || v > best.v)) best = { v, p, z: f, way: w.way }; } }
  return best;
}
function walkStart() {      // outside the way in, or in the middle of what is drawn
  const E3 = S.sol?.els || {}, lv = S.model.levels, low = id => lv.findIndex(l => l.id === id), door = S.model.els.filter(e => e.kind === 'door' && e.phase !== 'demo' && S.T[E[e.host]?.type]?.ext && E3[e.id]?.plan?.c && lev(E3[e.id].level).elev > -4).sort((a, b) => low(E3[a.id].level) - low(E3[b.id].level) || (E3[b.id].plan.w || 0) - (E3[a.id].plan.w || 0))[0];
  if (door) { const q = E3[door.id].plan, dl = E3[door.id].level, n = [-q.u[1], q.u[0]], rooms = (S.sol.spaces || []).filter(s => s.level === dl), at = k => [q.c[0] + n[0] * k, q.c[1] + n[1] * k], inn = k => rooms.some(s => inside(at(k), s.poly)), out = inn(2) || !inn(-2) && (S.sol.shells || []).some(s => s.level === dl && inside(at(2), s.poly)) ? -1 : 1; return { p: at(9 * out), z: lev(dl).elev, way: [-n[0] * out, -n[1] * out] }; }
  const r = Object.values(E3).filter(x => x.kind === 'room' && x.level === S.level && x.plan?.poly).sort((a, b) => b.q.area - a.q.area)[0]; if (r) { const p = core(r.plan.poly), z = lev(S.level).elev; return { p, z, way: walkWide(p, z).way }; }
  v3.measure(); const [a, b] = v3.bounds, spot = walkIndoors(a, b); if (spot) return spot; return { p: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], z: S.model.els.length ? lev(S.level).elev : [...S.shown].map(i => S.ref[i]?.levels?.find(l => l.elev > -2)?.elev).find(z => z != null) ?? a[2], way: [0, 1] };
}
function walkOn() {
  if (v3.err || !v3.batches.some(b => b.name !== 'ghost' && b.name !== 'net' && b.parts.length)) return toast('Draw something first, then walk through it.', true);
  if (S.view === 'plan') setView('split'); if (S.tool !== 'select') setTool('select'); if (S.lv3 !== 'all') { S.lv3 = 'all'; v3.explode = 0; states(); }
  v3.measure(); const s = walkStart(), c = v3.cam; WALK.was = clone(c); WALK.low = Math.min(s.z, 0, v3.bounds[0][2] > 0 ? 0 : s.z); Object.assign(WALK, { on: true, x: s.p[0], y: s.p[1], z: walkFloor(s.p[0], s.p[1], s.z), keys: new Set(), t: 0, level: '', floor: '' });
  Object.assign(c, { yaw: Math.atan2(-s.way[1], -s.way[0]), pitch: .04, dist: .02, ortho: false, fov: .62 }); v3.walk = d => walkGo(d, 0); let h = $('#walkbar'); if (!h) { h = document.createElement('div'); h.id = 'walkbar'; $('.p3').append(h); h.onclick = e => { const b = e.target.closest('[data-wk]'); if (b) b.dataset.wk === 'off' ? walkOff() : walkLift(Number(b.dataset.wk)); }; }
  if (!S.model.levels.some(l => l.elev < -3) && !S.model.els.some(e => S.T[e.type]?.ground) && ![...S.shown].some(i => S.ref[i]?.levels?.some(l => l.elev < -3))) { const [a, b] = v3.bounds, m = 260, z = -.55, q = [[a[0] - m, a[1] - m, z], [b[0] + m, a[1] - m, z], [b[0] + m, b[1] + m, z], [a[0] - m, b[1] + m, z]]; v3.set('lawn', { parts: [{ c: '#A9B49A', tri: new Float32Array([0, 1, 2, 0, 2, 3].flatMap(i => q[i])), key: 'lawn', far: true }] }); }      // something to stand on outside, where no ground is drawn
  h.hidden = false; bar3(); walkSee(); $('#v3').focus(); walkLining();
}
// the paint, floors and ceilings of the rooms, as they look from inside (bimlook.lining); drawn again after a change made while walking
async function walkLining() {
  if (!WALK.on || S.lining || !S.model.els.some(e => e.kind === 'room')) return; S.lining = true; const was = S.sol;
  try { const j = await api('/api/modeler/lining', { method: 'POST', json: { model: S.model } }); if (WALK.on) v3.set('lining', { parts: j.parts.map((p, i) => ({ c: p.c, tri: unpack(p.tri), line: unpack(p.line), key: 'lining' + i })) }); } catch (e) { console.warn(e.message); }
  S.lining = false; v3.draw(); if (WALK.on && S.sol !== was) walkLining();
}
function walkOff() { if (!WALK.on) return; WALK.on = false; v3.walk = null; Object.assign(v3.cam, { fov: 0 }, WALK.was); v3.cam.fov = 0; $('#walkbar').hidden = true; v3.drop('lawn'); v3.drop('lining'); bar3(); v3.draw(); draw(); }
function walkSee() {
  const c = v3.cam; c.t = [WALK.x, WALK.y, WALK.z + WALK.eye]; v3.draw(); draw(); const l = [...S.model.levels].reverse().find(x => x.elev < WALK.z + 1.5) || S.model.levels[0], s = (S.sol?.spaces || []).filter(x => x.level === l?.id && inside([WALK.x, WALK.y], x.poly)).sort((a, b) => a.area - b.area)[0], here = [l?.name, s?.room && E[s.room]?.name].filter(Boolean).join(', ');
  if (l && !S.sec && S.model.els.length && S.level !== l.id && WALK.floor !== l.id) setLevel(l.id); WALK.floor = l?.id;
  if (WALK.level !== here) { WALK.level = here; $('#walkbar').innerHTML = `<b>${esc(here)}</b><span>W A S D or the arrow keys walk, Shift is faster, dragging looks around.</span><button data-wk="1" title="Go up one floor">Floor up</button><button data-wk="-1" title="Go down one floor">Floor down</button><button data-wk="off">Stop walking</button>`; }
}
function walkGo(f, side) {      // forward and to the right, in feet; along a wall when it is met at a slant
  const c = v3.cam, w = [-Math.cos(c.yaw), -Math.sin(c.yaw)], r = [-Math.sin(c.yaw), Math.cos(c.yaw)], m = [w[0] * f + r[0] * side, w[1] * f + r[1] * side], L = Math.hypot(...m); if (L < 1e-6) return;
  const n = Math.ceil(L / .5); for (let i = 0; i < n; i++) { const a = [m[0] / n, m[1] / n], go = v => { const l = Math.hypot(...v); if (l < 1e-6 || !walkClear(WALK.x, WALK.y, WALK.z, [v[0] / l, v[1] / l, 0], l + WALK.body)) return false; const z = walkFloor(WALK.x + v[0], WALK.y + v[1], WALK.z); WALK.x += v[0]; WALK.y += v[1]; WALK.z = z; return true; }; if (!go(a) && !go([a[0], 0]) && !go([0, a[1]])) break; }
  walkSee();
}
function walkLift(k) { const L = S.model.levels.map(l => l.elev), refs = [...S.shown].flatMap(i => (S.ref[i]?.levels || []).map(l => l.elev)), E1 = [...new Set([...L, ...refs])].sort((a, b) => a - b), to = k > 0 ? E1.find(z => z > WALK.z + 3) : [...E1].reverse().find(z => z < WALK.z - 3); if (to == null) return toast(k > 0 ? 'There is no floor above.' : 'There is no floor below.'); const z = walkFloor(WALK.x, WALK.y, to); if (Math.abs(z - to) > 2.5) return toast('There is no floor here at that level. Walk to a place that is under it or over it.', true); WALK.z = z; walkSee(); $('#v3').focus(); }
function walkTick(t) {
  if (!WALK.on || !WALK.keys.size) { WALK.t = 0; return; } const dt = WALK.t ? Math.min(.1, (t - WALK.t) / 1000) : .016; WALK.t = t; const k = WALK.keys, v = (k.has('run') ? WALK.fast : WALK.slow) * dt, turn = (k.has('tl') ? 1 : 0) - (k.has('tr') ? 1 : 0); if (turn) v3.cam.yaw += turn * 1.7 * dt;
  const f = (k.has('f') ? 1 : 0) - (k.has('b') ? 1 : 0), s = (k.has('r') ? 1 : 0) - (k.has('l') ? 1 : 0); if (f || s) walkGo(f * v, s * v); else if (turn) walkSee(); requestAnimationFrame(walkTick);
}
addEventListener('keydown', e => {
  if (!WALK.on || S.tab !== 'model' || /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) || e.ctrlKey || e.metaKey || $('#dlg')?.open) return; const k = WALKKEY[e.key.toLowerCase()]; if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); return walkOff(); } if (e.key === 'PageUp' || e.key === 'PageDown') { e.preventDefault(); e.stopImmediatePropagation(); return walkLift(e.key === 'PageUp' ? 1 : -1); }
  if (!k) return; e.preventDefault(); e.stopImmediatePropagation(); const idle = !WALK.keys.size; WALK.keys.add(k); if (idle) { WALK.t = 0; requestAnimationFrame(walkTick); }
}, true);
addEventListener('keyup', e => { const k = WALKKEY[e.key.toLowerCase()]; if (k && WALK.on) WALK.keys.delete(k); }, true);
addEventListener('blur', () => WALK.keys?.clear());
function walkMark() {      // where the walker stands and looks, on the plan
  if (!WALK.on || S.sec) return; const q = X([WALK.x, WALK.y]), a = v3.cam.yaw + Math.PI, u = [Math.cos(a), -Math.sin(a)]; g.save(); g.fillStyle = '#2563EB'; g.globalAlpha = .18; g.beginPath(); g.moveTo(...q); const t = Math.atan2(u[1], u[0]); g.arc(...q, 46, t - .6, t + .6); g.closePath(); g.fill(); g.globalAlpha = 1; g.beginPath(); g.arc(...q, 6, 0, 7); g.fill(); g.strokeStyle = '#fff'; g.lineWidth = 2; g.stroke(); g.restore();
}
