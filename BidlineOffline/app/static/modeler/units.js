/* Units: rooms that repeat, such as an apartment, a hotel room or an exam room. One is drawn and named, then it is placed in other
   empty spaces of the same size by a click, turned and mirrored as the space asks for, and a change in one can be carried to the
   others. Loaded before app.js, which owns the model and the helpers used here.
   In the model: units = [{ id, name, copies: [{ id, no }] }]; an object carries u (its copy) and uk (which piece of the unit it is). */
'use strict';
const unitOf = c => (S.model.units || []).find(u => u.copies.some(x => x.id === c)), copyOf = c => unitOf(c)?.copies.find(x => x.id === c), unitEls = c => S.model.els.filter(e => e.u === c);
const unitWord = u => u.name || 'Unit', oneUnit = () => { const c = new Set(editSel().map(e => e.u || '')); return c.size === 1 ? [...c][0] : ''; };
const SKIPROOM = /corridor|hall(way)?$|lobby|stair|vestibule|elevator|shaft/i;
const spaceOf = room => (S.sol?.spaces || []).find(s => s.room === room), uBox = P => { const x = P.map(p => p[0]), y = P.map(p => p[1]); return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)]; };
const dist2 = (p, poly) => Math.min(...poly.map((q, i) => nearest(p, q, poly[(i + 1) % poly.length]).d));

// ---- turning and moving: a matrix [a, b, c, d, x, y] with only quarter turns and mirrors
const TURNS = [[1, 0, 0, 1], [0, -1, 1, 0], [-1, 0, 0, -1], [0, 1, -1, 0], [-1, 0, 0, 1], [0, -1, -1, 0], [1, 0, 0, -1], [0, 1, 1, 0]];      // the last four are mirrored
const uAt = (M, p) => [M[0] * p[0] + M[1] * p[1] + (M[4] || 0), M[2] * p[0] + M[3] * p[1] + (M[5] || 0)], uDir = (M, v) => [M[0] * v[0] + M[1] * v[1], M[2] * v[0] + M[3] * v[1]], uFlip = M => M[0] * M[3] - M[1] * M[2] < 0;
const uInv = M => { const R = [M[0], M[2], M[1], M[3]], t = uDir(R, [M[4], M[5]]); return [...R, -t[0], -t[1]]; };
function uTurn(e, M) {      // one object that is not in a wall, turned and moved
  if (uFlip(M)) turnOne(e, 'mirror', p => { p[0] = -p[0]; });
  const R = uFlip(M) ? [-M[0], M[1], -M[2], M[3]] : M, q = ((Math.round(Math.atan2(R[2], R[0]) * 2 / Math.PI) % 4) + 4) % 4;
  for (let i = 0; i < q; i++) turnOne(e, 'turn', p => { const x = p[0]; p[0] = -p[1]; p[1] = x; });
  for (const p of editPts(e)) { p[0] = r3(p[0] + M[4]); p[1] = r3(p[1] + M[5]); }
}

// ---- what belongs to a unit: its rooms, the walls between them, and what stands or opens in them
function hostSpot(o) { const w = E[o.host]; if (!w?.a || w.bulge) return null; const L = D(w.a, w.b), u = [(w.b[0] - w.a[0]) / L, (w.b[1] - w.a[1]) / L]; return { w, u, c: [w.a[0] + u[0] * o.at, w.a[1] + u[1] * o.at] }; }
function unitGather(rooms) {      // rooms: ids. Answers { els, polys, box, level, solo } or { error }
  const R = rooms.map(i => E[i]).filter(Boolean), level = R[0]?.level, sp = R.map(r => spaceOf(r.id)); if (!R.length || sp.some(s => !s)) return { error: 'Every room of a unit has to be closed in by walls.' };
  if (R.some(r => r.level !== level)) return { error: 'A unit lies on one level. Take the rooms of one level.' };
  const polys = sp.map(s => s.poly), ours = new Set(sp), others = (S.sol?.spaces || []).filter(s => s.level === level && !ours.has(s)), box = uBox(polys.flat()), within = p => polys.some(y => inside(p, y)), near = (p, d) => within(p) || polys.some(y => dist2(p, y) < d);
  const mine = new Set(), out = [], T = e => S.T[e.type] || {}, live = S.model.els.filter(e => e.level === level && e.phase !== 'demo');
  for (const w of live) if (w.kind === 'wall') {
    if (!w.a || w.bulge) { const m = S.sol?.els[w.id]?.plan?.poly; if (m && m.every(p => near(p, .5))) mine.add(w.id); continue; }
    const L = D(w.a, w.b), u = [(w.b[0] - w.a[0]) / L, (w.b[1] - w.a[1]) / L], off = (T(w).thick || 4) / 24 + .25; let good = 0, bad = 0, sides = [0, 0];
    for (const f of [.08, .25, .42, .58, .75, .92]) for (const s of [1, -1]) { const p = [w.a[0] + (w.b[0] - w.a[0]) * f - u[1] * off * s, w.a[1] + (w.b[1] - w.a[1]) * f + u[0] * off * s]; if (within(p)) { good++; sides[s > 0 ? 0 : 1]++; } else if (!T(w).ext && others.some(o => inside(p, o.poly))) bad++; }
    if (!T(w).ext && !bad && good && (sides[0] && sides[1])) mine.add(w.id);
  }
  for (const e of live) {
    if (e.kind === 'wall') { if (mine.has(e.id)) out.push(e); } else if (e.kind === 'room') { if (rooms.includes(e.id)) out.push(e); }
    else if (e.kind === 'item') { if (!isLift(e) && e.type !== 'I-RTU' && !T(e).roofcut && !T(e).site && near(e.p, .8) && !others.some(o => inside(e.p, o.poly))) out.push(e); }
    else if (e.kind === 'ceiling') { if (within(e.p || core(e.poly))) out.push(e); }
    else if (e.kind === 'stair') { const P = S.sol?.els[e.id]?.plan?.poly; if (P && !e.deck && P.every(p => near(p, .5))) out.push(e); }      // the stair of a row house: one in a hall of its own is not in these rooms
    else if (['duct', 'pipe'].includes(e.kind) || e.kind === 'railing' && !e.stair && !e.rim && !e.holds || e.kind === 'shape' && !T(e).pad && !T(e).ground) { const P = pts0(e).length ? pts0(e) : []; if (P.length && P.every(p => p[0] > box[0] - .5 && p[0] < box[2] + .5 && p[1] > box[1] - .5 && p[1] < box[3] + .5 && !others.some(o => inside(p, o.poly)))) out.push(e); }
  }
  for (const o of S.model.els) if (o.host && o.phase !== 'demo' && E[o.host]?.level === level) {
    const h = hostSpot(o); if (!h) { if (mine.has(o.host)) out.push(o); continue; } if (mine.has(o.host)) { out.push(o); continue; }
    const off = (T(h.w).thick || 4) / 24 + .3; if ([1, -1].some(s => within([h.c[0] - h.u[1] * off * s, h.c[1] + h.u[0] * off * s]))) out.push(o);
  }
  const climbs = new Set(out.filter(e => e.kind === 'stair').map(e => e.id)); out.push(...S.model.els.filter(e => e.kind === 'railing' && climbs.has(e.stair) && e.phase !== 'demo'));
  return { els: out, polys, box, level, rooms: R.map(r => r.id), area: sp.reduce((a, s) => a + s.area, 0) };
}
function unitPieces(g) {      // the same as pieces that no longer lean on the model: doors and windows by where they are
  return g.els.map(e => { const x = clone(e); if (e.host) { const h = hostSpot(e); if (!h) return null; const n = [-h.u[1], h.u[0]], s = (e.flip || 0) & 1 ? -1 : 1, d = (e.flip || 0) & 2 ? -1 : 1; x.spot = { c: h.c, side: [n[0] * s, n[1] * s], hand: [h.u[0] * d, h.u[1] * d], ext: !!S.T[h.w.type]?.ext, inner: g.els.includes(h.w), w: S.T[e.type]?.w || 3 }; delete x.host; delete x.at; } if (e.stair) { x.rail = E[e.stair]?.uk || '?'; delete x.stair; } if (e.kind === 'stair') { const P = S.sol?.els[e.id]?.plan?.poly; if (P) x.foot = uBox(P); } return x; }).filter(Boolean);
}

// ---- where it fits
function unitGrow(M, box, to) {      // how far each side of the unit's box lies from the same side of its new place, measured in the unit's own frame: [left, bottom, right, top]
  const V = uInv(M), b = uBox([uAt(V, [to[0], to[1]]), uAt(V, [to[2], to[3]])]); return b.map((v, i) => r3(v - box[i]));
}
const sideFix = (p, box, G) => { const q = [...p]; for (const k of [0, 1]) for (const i of [k, k + 2]) if (G[i] && Math.abs(p[k] - box[i]) < 1.1) { q[k] = p[k] + G[i]; break; } return q; };      // what touches a side goes with it
function unitHost(spot, M, box, G, level, walls) {      // the wall that takes a door or a window in the new place
  const p = uAt(M, spot.inner ? spot.c : sideFix2(spot, box, G)), hand = uDir(M, spot.hand); let best = null;
  for (const w of walls) { if (!w.a || w.bulge || w.level !== level || w.phase === 'demo') continue; const L = D(w.a, w.b), u = [(w.b[0] - w.a[0]) / L, (w.b[1] - w.a[1]) / L]; if (Math.abs(u[0] * hand[0] + u[1] * hand[1]) < .99) continue;
    const at = (p[0] - w.a[0]) * u[0] + (p[1] - w.a[1]) * u[1], off = Math.abs(-(p[0] - w.a[0]) * u[1] + (p[1] - w.a[1]) * u[0]); if (off > .8 || at < spot.w / 2 - .1 || at > L - spot.w / 2 + .1) continue;
    const ext = !!S.T[w.type]?.ext, score = off + (ext === spot.ext ? 0 : 5); if (!best || score < best.score) best = { w, at, u, score, ext }; }
  return best;
}
const sideFix2 = (spot, box, G) => { const k = Math.abs(spot.hand[0]) > .5 ? 1 : 0, q = [...spot.c]; for (const i of [k, k + 2]) if (G[i] && Math.abs(q[k] - box[i]) < 1.5) { q[k] += G[i]; break; } return q; };      // only across its wall: along it, a window stays where it was
function unitFits(g, pieces, space) {      // every way the unit goes into this space, best first: [{ M, G, flip }], or why it does not
  const to = uBox(space.poly), w = to[2] - to[0], d = to[3] - to[1], bw = g.box[2] - g.box[0], bd = g.box[3] - g.box[1], out = [], walls = S.model.els.filter(e => e.kind === 'wall'), size = (a, b) => `${ft(Math.round(a * 12) / 12)} x ${ft(Math.round(b * 12) / 12)}`; let sized = false, why = '';
  const outer = pieces.filter(x => x.spot && !x.spot.inner), door = outer.find(x => x.kind === 'door') || outer[0];
  for (const R of TURNS) {
    const turned = Math.abs(R[0]) < .5, mw = turned ? bd : bw, md = turned ? bw : bd; if (Math.abs(mw - w) > 1 || Math.abs(md - d) > 1) continue;
    const c = door ? door.spot.c : [g.box[0], g.box[1]], near = [Math.abs(c[0] - g.box[0]) <= Math.abs(c[0] - g.box[2]) ? g.box[0] : g.box[2], Math.abs(c[1] - g.box[1]) <= Math.abs(c[1] - g.box[3]) ? g.box[1] : g.box[3]];      // the corner by the entrance stays in its corner
    const b = uBox([uDir(R, [g.box[0], g.box[1]]), uDir(R, [g.box[2], g.box[3]])]), n = uDir(R, near), M = [...R, Math.abs(n[0] - b[0]) < 1e-6 ? to[0] - n[0] : to[2] - n[0], Math.abs(n[1] - b[1]) < 1e-6 ? to[1] - n[1] : to[3] - n[1]];
    const mid = P => { const c = core(P); return P.map(p => [p[0] + (c[0] - p[0]) * .15, p[1] + (c[1] - p[1]) * .15]); };
    if (!g.polys.every(P => mid(P).every(p => inside(uAt(M, p), space.poly))) || space.area > g.area * 1.35 + 20) continue; sized = true;
    const G = unitGrow(M, g.box, to); let miss = 0, wrong = 0; for (const x of outer) { const h = unitHost(x.spot, M, g.box, G, space.level, walls); if (!h) miss++; else if (h.ext !== x.spot.ext) wrong++; }
    if (miss || wrong) { why ||= `The size fits, but ${miss ? 'a door or a window would stand where no straight wall is' : 'an outside window or door would open to the inside, or the entrance to the outside'}.`; continue; }
    out.push({ M, G, flip: uFlip(M) });
  }
  return { ways: out, why: out.length ? '' : why && sized ? why : `This space is ${size(w, d)} and the unit is ${size(bw, bd)}${sized || Math.abs(bw - w) > 1 || Math.abs(bd - d) > 1 ? '' : ', with another shape'}. The two may differ by up to 1 ft.` };
}
const wetSide = (g, pieces) => { const P = pieces.filter(x => x.kind === 'item' && /Plumb|Sanit|water/i.test((S.T[x.type]?.sys || '') + (S.T[x.type]?.name || '')) || x.kind === 'room' && /bath|toilet|kitchen|laundry/i.test(x.name || '')).map(x => x.p), M = [(g.box[0] + g.box[2]) / 2, (g.box[1] + g.box[3]) / 2]; return P.length ? [P.reduce((a, p) => a + p[0], 0) / P.length - M[0], P.reduce((a, p) => a + p[1], 0) / P.length - M[1]] : [1, .001]; };

// ---- placing
function unitPut(m, g, pieces, way, level, cid, keep = {}) {      // keep: { piece: object it was before }, so ids, marks and numbers stay. Answers what was left out
  const map = {}, out = { made: [], left: 0 }, free = m.els.filter(e => e.host && !e.u);
  const put = (x, key) => { const was = keep[key]; x.id = was?.id && !m.els.some(e => e.id === was.id) ? was.id : null; if (was?.mark) x.mark = was.mark; if (x.kind === 'room' && was?.number) x.number = was.number; if (!x.id) delete x.id; const n = x.id ? (m.els.push(x), E[x.id] = x) : add(m, x); map[key] = n.id; out.made.push(n.id); return n; };
  for (const p of [...pieces.filter(p => !p.rail), ...pieces.filter(p => p.rail)]) if (!p.spot) {
    if (p.rail) { if (map[p.rail]) { const x = clone(p), key = p.uk; delete x.rail; delete x.mark; Object.assign(x, { u: cid, uk: key, level, stair: map[p.rail] }); if (uFlip(way.M)) x.side = x.side === 'right' ? 'left' : 'right'; put(x, key); } continue; }
    const x = clone(p), key = p.uk; delete x.id; delete x.mark; delete x.spot; delete x.foot; if (x.kind === 'room') delete x.number; delete x.follow; delete x.join; x.u = cid; x.uk = key;
    if (['wall', 'item', 'duct', 'pipe', 'railing', 'shape', 'ceiling'].includes(x.kind)) for (const q of editPts(x)) { const f = x.kind === 'item' ? itemFix(x, q, g.box, way.G) : sideFix(q, g.box, way.G); q[0] = f[0]; q[1] = f[1]; }
    if (p.foot) for (const k of [0, 1]) for (const i of [k, k + 2]) if (way.G[i] && Math.abs(p.foot[i] - g.box[i]) < .5) { for (const q of editPts(x)) q[k] += way.G[i]; break; }      // a stair along a wall stays along it
    uTurn(x, way.M); if (x.top) { const a = levNo(x.top) + levNo(level) - levNo(g.level), u = S.model.levels[a]; if (u) x.top = u.id; else delete x.top; } x.level = level; if (x.kind === 'wall' && !x.bulge) uMeet(x, m.els.filter(e => e.kind === 'wall' && e.level === level && !e.u && !e.bulge && e.phase !== 'demo')); put(x, key);
  }
  for (const p of pieces) if (p.spot) {
    const inner = p.spot.inner && m.els.filter(e => e.u === cid && e.kind === 'wall'), h = unitHost(p.spot, way.M, g.box, way.G, level, inner || m.els.filter(e => e.kind === 'wall')); if (!h) { out.left++; continue; }
    const side = uDir(way.M, p.spot.side), hand = uDir(way.M, p.spot.hand), flip = (side[0] * -h.u[1] + side[1] * h.u[0] < 0 ? 1 : 0) | (hand[0] * h.u[0] + hand[1] * h.u[1] < 0 ? 2 : 0), at = r3(h.at);
    const by = free.find(o => o.host === h.w.id && !o.u && Math.abs(o.at - at) < ((S.T[o.type]?.w || 3) + p.spot.w) / 2 - .05);
    if (by) { if (by.kind === p.kind && Math.abs(by.at - at) < .6) { by.u = cid; by.uk = p.uk; map[p.uk] = by.id; } else out.left++; continue; }      // a window that is there already joins the unit
    const x = clone(p); delete x.id; delete x.mark; delete x.spot; Object.assign(x, { u: cid, uk: p.uk, host: h.w.id, at, flip }); put(x, p.uk);
  }
  return out;
}
function uMeet(w, round) {      // a wall that ends at the wall round the space ends on its middle line, whatever its thickness
  for (const k of ['a', 'b']) { const o = w[k === 'a' ? 'b' : 'a'], L = D(w.a, w.b), u = [(w[k][0] - o[0]) / L, (w[k][1] - o[1]) / L]; let best = null;
    for (const r of round) { const M = D(r.a, r.b), v = [(r.b[0] - r.a[0]) / M, (r.b[1] - r.a[1]) / M], det = u[0] * v[1] - u[1] * v[0]; if (Math.abs(det) < .5 || nearest(w[k], r.a, r.b).d > .7) continue; const t = ((r.a[0] - w[k][0]) * v[1] - (r.a[1] - w[k][1]) * v[0]) / det; if (Math.abs(t) < .9 && (!best || Math.abs(t) < Math.abs(best))) best = t; }
    if (best) w[k] = [r3(w[k][0] + u[0] * best), r3(w[k][1] + u[1] * best)]; }
}
function itemFix(e, p, box, G) {      // a tub against a side goes with that side; what stands free stays
  const t = S.T[e.type] || {}, turned = Math.round((e.rot || 0) / 90) % 2, half = turned ? [(t.d || 1) / 2, (t.w || 1) / 2] : [(t.w || 1) / 2, (t.d || 1) / 2], q = [...p];
  for (const k of [0, 1]) for (const i of [k, k + 2]) if (G[i] && Math.abs(Math.abs(p[k] - box[i]) - half[k]) < .4) { q[k] = p[k] + G[i]; break; } return q;
}
const freeCopy = m => { const had = new Set((m.units || []).flatMap(u => u.copies.map(c => c.id))); let n = had.size + 1; while (had.has('c' + n)) n++; return 'c' + n; };
function freeNo(m, level, like) { const had = new Set(m.units.flatMap(u => u.copies.map(c => c.no))), base = (levNo(level) + 1) * 100; let n = 1; const over = /^\d{3}$/.test(like || '') ? String(base + like % 100) : ''; if (over && !had.has(over)) return over; while (had.has(String(base + n))) n++; return String(base + n); }

// ---- making one
function unitRooms(first) {      // the rooms reached from here through doors, without going into a corridor or outside
  const lv = E[first].level, sp = (S.sol?.spaces || []).filter(s => s.level === lv && s.room), at = p => sp.find(s => inside(p, s.poly))?.room, link = {};
  for (const o of S.model.els) if (o.kind === 'door' && E[o.host]?.level === lv) { const h = hostSpot(o); if (!h) continue; const off = (S.T[h.w.type]?.thick || 4) / 24 + .4, [a, b] = [1, -1].map(s => at([h.c[0] - h.u[1] * off * s, h.c[1] + h.u[0] * off * s])); if (a && b && a !== b) { (link[a] ||= new Set()).add(b); (link[b] ||= new Set()).add(a); } }
  const ownHall = (r, to) => /hall(way)?$/i.test(E[r].name) && to.size < 7 && (sp.find(s => s.room === r)?.area || 999) < 250 && [...to].filter(i => /living|kitchen/i.test(E[i].name || '')).length < 3 && ![...to].some(i => E[i].u || spareRoom(E[i]) || /unit|apartment|guest|suite|exam|office|class/i.test(E[i].name || ''));      // the hall between the bedrooms of one home, and not the one that homes open to
  const got = new Set([first]), go = [first], seen = new Set([first]); while (go.length) for (const r of link[go.pop()] || []) if (!seen.has(r)) { seen.add(r); if (SKIPROOM.test(E[r]?.name || '') && !ownHall(r, link[r]) || E[r]?.u) continue; got.add(r); go.push(r); }
  const all = uBox([...got].flatMap(r => spaceOf(r)?.poly || [])); for (const s of sp) if (!link[s.room] && !got.has(s.room) && !E[s.room]?.u && !SKIPROOM.test(E[s.room]?.name || '') && !spareRoom(E[s.room]) && s.poly.every(p => p[0] > all[0] - .6 && p[0] < all[2] + .6 && p[1] > all[1] - .6 && p[1] < all[3] + .6)) got.add(s.room);      // a closet whose door is not drawn yet lies among them
  return [[...got], [...seen].filter(r => !got.has(r))];
}
function unitAsk() {
  const rooms = editSel().filter(e => e.kind === 'room'), pick0 = rooms.length > 1 ? rooms.map(e => e.id) : null; if (!rooms.length) return toast('Select a room of the apartment first, or drag a box around all of its rooms.', true);
  const [on, near] = pick0 ? [pick0, unitRooms(pick0[0])[0].concat(unitRooms(pick0[0])[1]).filter(r => !pick0.includes(r))] : unitRooms(rooms[0].id), n = (S.model.units || []).length;
  dialog(`<form id="uf"><h2>Make a unit</h2><p>A unit is a set of rooms that repeats, like an apartment or a hotel room. Its inside walls, doors, windows, finishes and what stands in it go along. The walls round it stay as they are.</p>${row('Name', `<input type="text" id="un" value="Type ${String.fromCharCode(65 + n % 26)}" maxlength="60" required>`)}<p style="margin:12px 0 4px"><b>Its rooms</b></p>${[...on, ...near].map(r => `<label style="display:block;margin:6px 0"><input type="checkbox" value="${esc(r)}"${on.includes(r) ? ' checked' : ''}> ${esc(E[r].name || 'Room')} <small>${num(spaceOf(r)?.area)} SF</small></label>`).join('')}<div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Make the unit</button></div></form>`);
  $('#uf').onsubmit = ev => { ev.preventDefault(); const ids = $$('#uf input:checked').map(x => x.value), name = $('#un').value.trim(); if (!ids.length) return; if (ids.some(i => E[i].u)) return toast('One of these rooms is already in a unit. Take that unit apart first.', true); const g = unitGather(ids); if (g.error) return toast(g.error, true); $('#dlg').close(); let cid;
    change(m => { m.units ||= []; let k = m.units.length + 1; while (m.units.some(u => u.id === 'u' + k)) k++; cid = freeCopy(m); m.units.push({ id: 'u' + k, name, copies: [{ id: cid, no: freeNo(m, g.level) }] }); g.els.forEach((e, i) => { e.u = cid; e.uk = 'p' + (i + 1); }); for (const e of g.els) if (e.kind === 'door' && S.T[E[e.host]?.type]?.ext) { const h = hostSpot(e), k = (S.T[h?.w.type]?.thick || 6) / 24 + .4; if (h && [1, -1].some(s => dwells((S.sol?.spaces || []).find(x => x.level === levelOf(E[e.host]) && inside([h.c[0] - h.u[1] * k * s, h.c[1] + h.u[0] * k * s], x.poly))))) e.flip = swingFor(e.host, e.at, e.type); } S.unit = 'u' + k; });
    S.sel = new Set(unitEls(cid).map(e => e.id)); tools(); side(); toast(`${name} is a unit of ${ids.length} room${ids.length > 1 ? 's' : ''}. Pick Repeating unit in the toolbar and click the empty spaces it goes into.`); };
}

// ---- the tool
const unitNow = () => (S.model.units || []).find(u => u.id === S.unit) || (S.model.units || [])[0];
const unitSrc = u => { for (const c of u.copies) { const rooms = unitEls(c.id).filter(e => e.kind === 'room').map(e => e.id); if (!rooms.length) continue; const g = unitGather(rooms); if (!g.error) return { ...g, els: g.els.filter(e => e.u === c.id), cid: c.id }; } return null; };
let unitKept = null;
function unitReady() { const u = unitNow(); if (!u) return null; if (unitKept?.sol === S.sol && unitKept.id === u.id) return unitKept; const g = unitSrc(u); return unitKept = { sol: S.sol, id: u.id, u, g, pieces: g ? unitPieces(g) : [], fits: new Map() }; }
const unitWays = (k, s) => { if (!k.fits.has(s)) k.fits.set(s, unitFits(k.g, k.pieces, s)); return k.fits.get(s); };
const emptySpaces = l => (S.sol?.spaces || []).filter(s => s.level === l && (!s.room || spareRoom(E[s.room])) && s.area > 30);
const spareRoom = r => r && !r.u && /^(room|space|unit|apartment)( ?\d+)?$/i.test((r.name || '').trim());      // a name that only says there is a space
const spareOut = (m, s) => { if (s.room) m.els = m.els.filter(e => e.id !== s.room); };
const openWells = ids => { S.afterSol = () => { options(); for (const i of ids) if (E[i]?.kind === 'stair') openAbove(E[i], true); rimRails([...new Set(S.model.els.filter(e => e.rim && e.level === S.level).map(e => e.rim))].map(i => E[i]).filter(Boolean)); }; };      // the floor over the stairs that came with a unit
function unitBar() {
  const us = S.model.units || []; if (!us.length) return ''; const k = unitReady(), n = k?.g ? emptySpaces(S.level).filter(s => unitWays(k, s).ways.length).length : 0;
  return `<label>Unit <select data-o="unit">${us.map(u => `<option value="${esc(u.id)}"${u === k?.u ? ' selected' : ''}>${esc(unitWord(u))}, ${u.copies.length} placed</option>`).join('')}</select></label><label>Neighbors <select data-o="uback"><option value="">Baths back to back</option><option value="same"${S.opt.uback === 'same' ? ' selected' : ''}>All the same way round</option></select></label><button class="sh-btn sm${n ? ' primary' : ''}" data-o="unitall"${n ? '' : ' disabled'}>${n ? `Place in ${n === 1 ? 'the 1 space' : `all ${n} spaces`} that fit${n === 1 ? 's' : ''}` : 'No empty space fits here'}</button>`;
}
const unitHint = () => (S.model.units || []).length ? 'Click an empty space closed in by walls. Space turns or mirrors the unit where it fits more than one way.' : 'First draw one apartment, store or office and name its rooms. Then select one of its rooms and press Make a unit on the right.';
// Where the way in lies from the middle of a unit, along the side it is in
const doorSide = (box, at) => { const m = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]; let b = null; for (const c of at) { const e = Math.min(...[0, 1, 2, 3].map(i => Math.abs(c[i % 2] - box[i]))); if (!b || e < b.e) b = { e, c }; } if (!b || b.e > 1.5) return null; const i = [0, 1, 2, 3].reduce((x, y) => Math.abs(b.c[y % 2] - box[y]) < Math.abs(b.c[x % 2] - box[x]) ? y : x, 0); return i % 2 ? [0, Math.sign(box[i] - m[1])] : [Math.sign(box[i] - m[0]), 0]; };
const wayIn = (g, pieces) => doorSide(g.box, pieces.filter(x => x.kind === 'door' && x.spot && !x.spot.inner).map(x => x.spot.c));
function unitBest(k, s) {      // which way round: into the same corridor as the unit beside it, and baths of neighbors against the same wall
  const f = unitWays(k, s); if (f.ways.length < 2) return 0; const wet = wetSide(k.g, k.pieces), T = to => [(to[0] + to[2]) / 2, (to[1] + to[3]) / 2], mid = T(uBox(s.poly)), src = [(k.g.box[0] + k.g.box[2]) / 2, (k.g.box[1] + k.g.box[3]) / 2];
  const wells = (l, P) => S.model.els.filter(e => e.kind === 'floor' && e.level === l && e.phase !== 'demo').flatMap(e => e.holes || []).map(h => core(h)).filter(c => P.some(y => inside(c, y))), had = wells(k.g.level, k.g.polys), has = wells(s.level, [s.poly]);      // the stair comes up in the same spot of each
  const inn = wayIn(k.g, k.pieces), near = [{ c: src, w: wet, d: inn }, ...(S.unitSeen || []).filter(x => x.level === s.level && x.unit === k.id)].filter(x => x.w), w = uBox(s.poly), size = [w[2] - w[0], w[3] - w[1]]; let best = 0, top = -1e9;
  f.ways.forEach((y, i) => { const v = uDir(y.M, wet); let score = y.flip ? -.1 : 0; if (had.length && has.length) score += had.every(c => has.some(h => D(uAt(y.M, c), h) < 2)) ? 20 : -20; const di = inn && uDir(y.M, inn); if (di) for (const o of near) if (o.d) for (const a of [0, 1]) if (Math.abs(o.c[1 - a] - mid[1 - a]) < 3 && Math.abs(Math.abs(o.c[a] - mid[a]) - size[a]) < 2.5 && Math.abs(o.d[1 - a]) > .5) score += di[1 - a] * o.d[1 - a] > .5 ? 5 : -5; if (S.opt.uback === 'same') score += y.flip ? -1 : 0; else for (const o of near) for (const a of [0, 1]) if (Math.abs(o.c[1 - a] - mid[1 - a]) < 3 && Math.abs(Math.abs(o.c[a] - mid[a]) - size[a]) < 2.5) { const toward = Math.sign(o.c[a] - mid[a]); if (Math.abs(o.w[a]) > .8) score += Math.sign(o.w[a]) === -toward ? (Math.sign(v[a]) === toward ? 2 : -2) : (Math.sign(v[a]) === toward ? -1 : 1); } if (score > top + 1e-6) { top = score; best = i; } });
  return best;
}
function unitSeen() { S.unitSeen = []; for (const u of S.model.units || []) for (const c of u.copies) { const E1 = unitEls(c.id), P = E1.filter(e => e.kind === 'room').map(e => spaceOf(e.id)?.poly).filter(Boolean).flat(); if (!P.length) continue; const box = uBox(P); S.unitSeen.push({ unit: u.id, level: E1.find(e => e.kind === 'room').level, c: [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2], w: wetSide({ box }, E1), d: doorSide(box, E1.filter(e => e.kind === 'door').map(e => S.sol?.els[e.id]?.plan?.c).filter(Boolean)) }); } }
function unitTarget(p) { const k = unitReady(); if (!k?.g) return null; const s = emptySpaces(S.level).filter(s => inside(p, s.poly)).sort((a, b) => a.area - b.area)[0]; if (!s) return { k }; const f = unitWays(k, s); if (!f.ways.length) return { k, s, why: f.why }; unitSeen(); const i = (unitBest(k, s) + (S.unitTurn || 0)) % f.ways.length; return { k, s, way: f.ways[i], many: f.ways.length }; }
// A space inside the building, where the unit would fit but for its outside windows: it becomes a unit of its own, without them
function unitInner(k, s) {
  const less = k.pieces.filter(x => !(x.kind === 'window' && x.spot && !x.spot.inner && x.spot.ext)); if (less.length === k.pieces.length || !k.pieces.some(x => x.kind === 'door')) return false; const f = unitFits(k.g, less, s); if (!f.ways.length) return false;
  const name = `${unitWord(k.u)}, no window`; let u, cid; change(m => { let n = m.units.length + 1; while (m.units.some(x => x.id === 'u' + n)) n++; cid = freeCopy(m); u = { id: 'u' + n, name, copies: [{ id: cid, no: freeNo(m, S.level) }] }; m.units.push(u); spareOut(m, s); unitPut(m, k.g, less, f.ways[(S.unitTurn || 0) % f.ways.length], S.level, cid); S.unit = u.id; });
  S.unitTurn = 0; S.sel = new Set(unitEls(cid).map(e => e.id)); side(); openWells([...S.sel]); toast(`No outside wall here for the window, so this is a unit of its own: ${name}. It is picked in the bar now, for the other spaces like it.`); return true;
}
function unitClick(p) {
  if (!(S.model.units || []).length) return toast(unitHint(), true); const t = unitTarget(p); if (!t?.k.g) return toast('The rooms of this unit are not closed in by walls any more. Close them first.', true);
  if (!t.s) return toast((S.sol?.spaces || []).some(s => s.level === S.level && inside(p, s.poly)) ? 'There is a room here already. A unit goes into an empty space: delete the room name and the walls in it first.' : 'Click inside a space that walls close in.', true); if (!t.way) return unitInner(t.k, t.s) || toast(t.why, true);
  let cid, r; change(m => { const u = m.units.find(x => x.id === t.k.id); cid = freeCopy(m); u.copies.push({ id: cid, no: freeNo(m, S.level) }); spareOut(m, t.s); r = unitPut(m, t.k.g, t.k.pieces, t.way, S.level, cid); }); S.unitTurn = 0; S.sel = new Set(unitEls(cid).map(e => e.id)); side(); openWells(r.made); if (r.left) toast(`${r.left} door${r.left > 1 ? 's or windows' : ' or window'} of the unit found no place here.`, true); else toast(`${unitWord(t.k.u)}, number ${copyOf(cid).no}, is in.`);
}
function unitAll() {
  const k = unitReady(); if (!k?.g) return; const list = emptySpaces(S.level).filter(s => unitWays(k, s).ways.length).map(s => ({ s, c: (b => [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2])(uBox(s.poly)) })); if (!list.length) return; let left = 0; const ids = []; unitSeen(); const wet = wetSide(k.g, k.pieces), order = [];
  const go = [...list]; let at = [(k.g.box[0] + k.g.box[2]) / 2, (k.g.box[1] + k.g.box[3]) / 2]; while (go.length) { go.sort((a, b) => D(a.c, at) - D(b.c, at)); const x = go.shift(); order.push(x); at = x.c; }      // from the unit outward, so each has a neighbor to turn to
  change(m => { const u = m.units.find(x => x.id === k.id), made = []; for (const x of order) { const way = unitWays(k, x.s).ways[unitBest(k, x.s)], cid = freeCopy(m); u.copies.push({ id: cid, no: '' }); spareOut(m, x.s); const r = unitPut(m, k.g, k.pieces, way, S.level, cid); left += r.left; ids.push(...r.made); made.push([cid, x.c]); S.unitSeen.push({ unit: k.id, level: S.level, c: x.c, w: uDir(way.M, wet), d: wayIn(k.g, k.pieces) && uDir(way.M, wayIn(k.g, k.pieces)) }); }
    const row = c => Math.round(Math.abs(c[1] - (k.g.box[1] + k.g.box[3]) / 2) / 8); made.sort((a, b) => row(a[1]) - row(b[1]) || a[1][0] - b[1][0]).forEach(([c]) => { u.copies.find(x => x.id === c).no = freeNo(m, S.level); }); });
  side(); openWells(ids); toast(`${unitWord(k.u)} is in ${order.length} more space${order.length > 1 ? 's' : ''}.${left ? ` ${left === 1 ? '1 door or window' : `${left} doors or windows`} found no place.` : ''}`, !!left);
}
function unitGhost() {      // what a click would put here
  if (S.tool !== 'unit' || !S.mouse) return; const t = unitTarget(S.mouse); if (!t?.s) return; g.save(); g.beginPath(); path(t.s.poly); g.globalAlpha = .14; g.fillStyle = t.way ? P.sel : '#B3261E'; g.fill(); g.globalAlpha = .75;
  if (t.way) for (const x of t.k.pieces) { g.beginPath(); g.strokeStyle = P.sel; g.lineWidth = 1.5;
    if (x.kind === 'wall') { g.lineWidth = Math.max(2, (S.T[x.type]?.thick || 4) / 12 * V.s); [x.a, x.b].forEach((p, i) => { const q = X(uAt(t.way.M, sideFix(p, t.k.g.box, t.way.G))); i ? g.lineTo(...q) : g.moveTo(...q); }); g.stroke(); }
    else if (x.spot) { const c = X(uAt(t.way.M, sideFix2(x.spot, t.k.g.box, t.way.G))), h = uDir(t.way.M, x.spot.hand), s = uDir(t.way.M, x.spot.side), w = x.spot.w * V.s; g.strokeStyle = P.paper; g.lineWidth = 4; g.moveTo(c[0] - h[0] * w / 2, c[1] + h[1] * w / 2); g.lineTo(c[0] + h[0] * w / 2, c[1] - h[1] * w / 2); g.stroke(); if (x.kind === 'door') { g.beginPath(); g.strokeStyle = P.sel; g.lineWidth = 1.2; g.moveTo(c[0] - h[0] * w / 2, c[1] + h[1] * w / 2); g.lineTo(c[0] - h[0] * w / 2 + s[0] * w, c[1] + h[1] * w / 2 - s[1] * w); g.stroke(); } }
    else if (x.foot) { const f = x.foot; path([[f[0], f[1]], [f[2], f[1]], [f[2], f[3]], [f[0], f[3]]].map(p => uAt(t.way.M, sideFix(p, t.k.g.box, t.way.G)))); g.closePath(); g.stroke(); }
    else if (x.kind === 'item') { const c = X(uAt(t.way.M, x.p)); g.arc(c[0], c[1], 2.5, 0, 7); g.stroke(); } }
  g.restore();
}

// ---- keeping them the same
function unitMatch(A, B) {      // how the pieces of one copy lie against those of another: the turn and move most of them agree on
  const by = {}; for (const e of B) if (e.uk) by[e.uk] = e; const pairs = []; for (const e of A) { const o = by[e.uk]; if (!o || e.host || o.kind !== e.kind) continue; const p = editPts(e), q = editPts(o); if (p.length === q.length) p.forEach((v, i) => pairs.push([v, q[i]])); }
  let best = null; for (const R of TURNS) { const votes = {}; for (const [p, q] of pairs) { const r = uDir(R, p), t = [q[0] - r[0], q[1] - r[1]], key = `${Math.round(t[0] * 10)},${Math.round(t[1] * 10)}`; (votes[key] ||= []).push(t); } for (const v of Object.values(votes)) if (!best || v.length > best.n) best = { n: v.length, M: [...R, ...v[0]] }; }
  return best && best.n >= Math.max(2, pairs.length * .3) ? best.M : null;
}
const unitBoxNow = c => { const P = unitEls(c).filter(e => e.kind === 'room').map(e => spaceOf(e.id)?.poly).filter(Boolean).flat(); return P.length ? uBox(P) : null; };
function unitNow2(cid) {      // a copy as it stands today, with rooms that were made inside it since
  const own = unitEls(cid), rooms = own.filter(e => e.kind === 'room').map(e => e.id), box = unitBoxNow(cid), level = E[rooms[0]]?.level; if (!box) return { error: 'The rooms of this unit are not closed in by walls any more.' };
  const more = S.model.els.filter(e => e.kind === 'room' && !e.u && e.level === level && e.p[0] > box[0] && e.p[0] < box[2] && e.p[1] > box[1] && e.p[1] < box[3] && !SKIPROOM.test(e.name || '')).map(e => e.id);
  return unitGather([...rooms, ...more]);
}
const toSide = (p, box, both = [0, 1]) => { const q = [...p]; for (const k of both) for (const i of [k, k + 2]) if (Math.abs(p[k] - box[i]) < 1.2) q[k] = box[i]; return q; };      // what ends at a side counts as being there, however thick the wall
function unitSig(x, M, g0, G, box) {      // one piece as words and numbers, seen in the frame of the copy it is compared with
  const back = G && G.map(v => -v); if (x.rail) return { w: ['rail', x.type, x.rail].join('|'), n: [] }; if (x.spot) { const h = uDir(M, x.spot.hand), s = uDir(M, x.spot.side); return { w: [x.kind, x.type, x.sill ?? '', x.height ?? '', ...h, ...(x.kind === 'door' ? s : [])].map(v => typeof v === 'number' ? Math.round(v) || 0 : v).join('|'), n: toSide(uAt(M, x.spot.c), box, x.spot.inner ? [] : [Math.abs(h[0]) > .5 ? 1 : 0]) }; }
  const y = clone(x); uTurn(y, M); let P = editPts(y); if (y.kind === 'item') P = back ? P.map(p => itemFix(y, p, g0, back)) : P; else P = P.map(p => toSide(p, box));
  if (y.kind === 'ceiling' && y.p) return { w: ['ceiling', y.type, y.z ?? ''].join('|'), n: [...y.p] };      // it fills its room, whose size may differ a little
  return { w: [y.kind, y.type || '', ...(y.kind === 'room' ? [y.name, y.floor, y.base_f, y.walls, y.ceiling] : []), y.height ?? '', P.length].join('|'), n: y.kind === 'room' ? [] : P.flat() };
}
function unitAlike(a, b) { if (a.length !== b.length) return false; const left = [...b]; for (const x of a) { const i = left.findIndex(y => y.w === x.w && x.n.every((v, k) => Math.abs(v - y.n[k]) < .3)); if (i < 0) return false; left.splice(i, 1); } return true; }
const unitSpot = e => e.host ? hostSpot(e)?.c : e.p || (e.a ? [(e.a[0] + e.b[0]) / 2, (e.a[1] + e.b[1]) / 2] : e.poly ? core(e.poly) : null);
function unitWith(A, c) { if (A.els.every(e => e.u === A.cid)) return unitEls(c); const g = unitNow2(c); return g.error ? unitEls(c) : g.els; }      // with what was put in every room at once, such as ceilings or lights, if this copy has any
function unitDiffer(cid) {      // how many of the other copies are not like this one
  const u = unitOf(cid), A = unitNow2(cid); if (A.error) return 0; A.cid = cid; const flight = x => x.rail || x.kind === 'stair', lvA = A.level, mineOf = up => unitPieces(A).filter(x => !up || !flight(x)).map(x => unitSig(x, [1, 0, 0, 1, 0, 0], A.box, null, A.box)); let n = 0;      // on another floor the stair may differ
  for (const c of u.copies) if (c.id !== cid) { const els = unitEls(c.id), M = unitMatch(els, A.els), now = unitBoxNow(c.id); if (!M || !now) { n++; continue; } const b = uBox([uAt(M, [now[0], now[1]]), uAt(M, [now[2], now[3]])]), up = els.find(e => e.kind === 'room').level !== lvA; n += !unitAlike(mineOf(up), unitPieces({ els: unitWith(A, c.id) }).filter(x => !up || !flight(x)).map(x => { const s = unitSig(x, M, b, b.map((v, i) => v - A.box[i]), b); if (x.kind !== 'item' && x.kind !== 'room') for (let k = 0; k < s.n.length; k++) for (const i of [k % 2, k % 2 + 2]) if (Math.abs(s.n[k] - b[i]) < 1e-6) { s.n[k] = A.box[i]; break; } return s; })); }
  return n;
}
function unitSame(cid) {
  const A = unitNow2(cid), u0 = unitOf(cid); if (A.error) return toast(A.error, true); const todo = [], bad = [], news = A.els.filter(e => e.u !== cid), twins = (c, M) => { if (!news.length) return []; const g = unitNow2(c), at = news.map(e => [e, unitSpot(e)]).filter(x => x[1]).map(([e, p]) => [e, uAt(M, p)]); return (g.els || []).filter(o => { const p = o.u !== c && unitSpot(o); return p && at.some(([e, q]) => e.kind === o.kind && e.type === o.type && D(p, q) < 2); }).map(o => o.id); };      // what stands there already, put in all rooms at once
  for (const c of u0.copies) if (c.id !== cid) { const els = unitEls(c.id), M = unitMatch(A.els.filter(e => e.u === cid), els), box = unitBoxNow(c.id), lv = els.find(e => e.kind === 'room')?.level; if (!M || !box) bad.push(c.no || c.id); else todo.push({ c, M, had: twins(c.id, M), G: unitGrow(M, A.box, box).map(v => Math.abs(v) > 1.05 ? 0 : v), level: lv }); }
  let left = 0; const ids = []; change(m => {
    let n = Math.max(0, ...m.els.filter(e => u0.copies.some(c => c.id === e.u)).map(e => +String(e.uk).slice(1) || 0)); for (const e of m.els) if (e.u === cid && !A.els.includes(e)) { delete e.u; delete e.uk; } for (const e of A.els) if (e.u !== cid) { e.u = cid; e.uk = 'p' + ++n; }
    const pieces = unitPieces(A); for (const t of todo) { const keep = {}, gone = new Set(); for (const e of m.els) if (e.u === t.c.id && (t.level === A.level || !(e.stair || e.kind === 'stair'))) { keep[e.uk] = clone(e); gone.add(e.id); } t.had.forEach(i => gone.add(i)); m.els = m.els.filter(e => !gone.has(e.id) && !(owner(e) && gone.has(owner(e)))); const r = unitPut(m, A, t.level === A.level ? pieces : pieces.filter(x => !x.rail && x.kind !== 'stair'), t, t.level, t.c.id, keep); left += r.left; ids.push(...r.made); }
  });
  side(); openWells(ids); const n = todo.length; toast(`${n} other${n === 1 ? '' : 's'} now ${n === 1 ? 'is' : 'are'} like number ${copyOf(cid).no}.${left ? ` ${left === 1 ? '1 door or window' : `${left} doors or windows`} found no place.` : ''}${bad.length ? ` Not changed, because too little of them is left to go by: ${bad.join(', ')}.` : ''}`, !!(left || bad.length));
}

// ---- on the right
function unitSide() {
  const c = oneUnit(); if (!c) return editSel().some(e => e.kind === 'room' && !e.u) && editSel().every(e => !e.u) ? `<section><h3>Rooms that repeat</h3><p>An apartment, a store in a row, a hotel room or an exam room can be drawn once and placed again in every space of the same size.</p><div class="btns"><button class="sh-btn sm" data-a="unitmake">Make a unit</button></div></section>` : '';
  const u = unitOf(c), k = copyOf(c); if (!u) return ''; const n = u.copies.length, els = unitEls(c), R = els.filter(e => e.kind === 'room'), sf = R.reduce((a, r) => a + (spaceOf(r.id)?.area || 0), 0), diff = n > 1 ? unitDiffer(c) : 0, all = els.every(e => S.sel.has(e.id));
  return `<section><h3>Unit, ${u.copies.indexOf(k) + 1} of ${n}</h3>${row('Name', `<input type="text" data-un="name" value="${esc(u.name)}">`)}${row('Number', `<input type="text" data-un="no" value="${esc(k.no || '')}">`)}<div class="qs"><span>Rooms</span><b>${R.length}</b><span>Area</span><b>${num(sf)} SF</b></div>${diff ? `<p style="margin-top:10px">${diff === 1 ? 'One of the others is' : `${diff} of the others are`} not like this one.</p>` : ''}<div class="btns">${diff ? `<button class="sh-btn sm primary" data-a="unitsame">Make the other${n > 2 ? ` ${n - 1}` : ''} the same as this one</button>` : ''}${all ? '' : '<button class="sh-btn sm" data-a="unitpick">Select all of it</button>'}<button class="sh-btn sm" data-a="unitgo">Place another</button><button class="sh-btn sm" data-a="unitfree">Take it out of the unit</button><button class="sh-btn sm danger" data-a="unitdel">Delete this one</button></div></section>`;
}
const unitActs = {
  unitmake: unitAsk, unitsame: () => unitSame(oneUnit()), unitpick: () => { S.sel = new Set(unitEls(oneUnit()).map(e => e.id)); draw(); side(); }, unitgo: () => { S.unit = unitOf(oneUnit()).id; setTool('unit'); },
  unitfree: () => { const c = oneUnit(); change(m => { for (const e of m.els) if (e.u === c) { delete e.u; delete e.uk; } }); toast('These rooms stand on their own now. Changes to the unit no longer reach them.'); side(); },
  unitdel: () => { const c = oneUnit(), no = copyOf(c)?.no; change(m => { const gone = new Set(m.els.filter(e => e.u === c).map(e => e.id)); m.els = m.els.filter(e => !gone.has(e.id) && !(owner(e) && gone.has(owner(e)))); }); S.sel.clear(); side(); toast(`Number ${no} is out. The space is empty again.`); },
};
function unitField(k, v) { const c = oneUnit(); if (c) change(m => { const u = m.units.find(u => u.copies.some(x => x.id === c)); if (k === 'name') u.name = v.trim().slice(0, 60) || u.name; else u.copies.find(x => x.id === c).no = v.trim().slice(0, 12); }); side(); }

// ---- copies made with the ordinary tools, and copies that are gone
function unitTidy(m) {      // runs after every change of a model with units
  if (!m.units) return; const E0 = {}; for (const e of m.els) E0[e.id] = e; const lvOf = e => e.level || E0[e.host || e.stair]?.level, rooms = {}; for (const e of m.els) if (e.u && e.kind === 'room') (rooms[e.u] ||= []).push(e);
  for (const e of m.els) if (e.u) { const R = rooms[e.u], lv = lvOf(e); if (!R || lv === R[0].level) continue;      // a window that went up a floor with its wall
    const r = R[0], to = Object.entries(rooms).find(([c, L]) => L[0].level === lv && unitHas(m, e.u, c) && L.some(x => x.uk === r.uk && D(x.p, r.p) < .05))?.[0]; if (to && !m.els.some(x => x !== e && x.u === to && x.uk === e.uk)) e.u = to; else { delete e.u; delete e.uk; } }
  for (const u of m.units) u.copies = u.copies.filter(c => rooms[c.id]); m.units = m.units.filter(u => u.copies.length); const ok = new Set(m.units.flatMap(u => u.copies.map(c => c.id))); for (const e of m.els) if (e.u && !ok.has(e.u)) { delete e.u; delete e.uk; } if (!m.units.length) delete m.units;
}
const unitHas = (m, a, b) => m.units.some(u => u.copies.some(c => c.id === a) && u.copies.some(c => c.id === b));
function unitCopied(m, x, map, level) {      // an object copied with Duplicate, Copy to levels or the next floor: it belongs to a new copy of its unit
  if (!x.u || !m.units) return; const u = m.units.find(u => u.copies.some(c => c.id === x.u)); if (!u) { delete x.u; delete x.uk; return; }
  if (!map[x.u]) { const id = freeCopy(m); u.copies.push({ id, no: freeNo(m, level || S.level, u.copies.find(c => c.id === x.u).no) }); map[x.u] = id; } x.u = map[x.u];
}
function downTags() {      // the stairs that arrive here from the level below
  if (V.s < 5 || S.cutz != null) return; const z = lev(S.level)?.elev, all = Object.values(S.sol?.els || {}), over = all.filter(f => f.kind === 'floor' && f.level === S.level && f.plan?.poly && Math.abs(f.z[1] - z) < 2); for (const r of all) { const a = r.kind === 'stair' && r.level !== S.level && r.plan?.legs && r.plan.arrow; if (!a || a.length < 2 || Math.abs(r.z[1] - z) > .6) continue; if (over.length) { g.beginPath(); for (const [u, v] of r.plan.lines) { const c = [(u[0] + v[0]) / 2, (u[1] + v[1]) / 2]; if (!over.some(f => inside(c, f.plan.poly) && !(f.plan.holes || []).some(h => inside(c, h)))) { g.moveTo(...X(u)); g.lineTo(...X(v)); } } g.strokeStyle = P.soft; g.lineWidth = 1; g.setLineDash([]); g.stroke(); } const e = X(a[a.length - 1]), b = X(a[a.length - 2]), L = Math.hypot(e[0] - b[0], e[1] - b[1]) || 1; text(`DN ${r.q.risers}R`, [e[0] + (e[0] - b[0]) / L * 20, e[1] + (e[1] - b[1]) / L * 10], 10, P.mut || P.soft); }
}
function unitTags() {      // the number of each copy beside its entrance
  if (V.s < 3) return; g.save(); g.setLineDash([]); g.textAlign = 'center'; g.textBaseline = 'middle'; const z = Math.max(9, Math.min(13, V.s * 1.2)); g.font = `600 ${z}px "Segoe UI",system-ui,sans-serif`;
  for (const t of S.sol?.units || []) if (t.level === S.level && S.model.units) { const q = X(t.p), w = g.measureText(t.no).width + z * .8, h = z * 1.5; g.beginPath(); g.rect(q[0] - w / 2, q[1] - h / 2, w, h); g.fillStyle = P.paper; g.fill(); g.strokeStyle = P.ink; g.lineWidth = 1; g.stroke(); g.fillStyle = P.ink; g.fillText(t.no, q[0], q[1] + .5); }
  g.restore();
}
