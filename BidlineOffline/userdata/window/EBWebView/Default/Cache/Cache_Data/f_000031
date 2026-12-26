'use strict';
// A deck, porch or patio cover in one step: the floor, its posts on piers, the railing where it is high, the steps down and a roof over
// it if wanted. All of it is ordinary objects that can be changed one by one. They share a key "deck", the id of the floor, and the
// floor keeps what was asked for in "made", so the whole of it can be built again another way.
const DK = { SPAN: 8, HIGH: 2.5, IN: .25, RAIL: .15, HEAD: 8 };      // posts at most 8 ft apart; a railing over 30 in; the roof frame 8 ft up at the front
const DKSTEPS = [['front', 'At the front'], ['left', 'On the left, from the house'], ['right', 'On the right, from the house'], ['', 'None']];
const DKRAIL = [['', 'Where it is over 30 in high'], ['all', 'All round'], ['none', 'None']];
const DKROOF = [['', 'No roof'], ['1', 'Shingled roof on posts']];
const DKFLOOR = [['F-DECK', 'Wood deck'], ['F-SOG6', 'Concrete slab on the ground']];
const dkSel = (k, list, v) => `<select data-o="${k}">${list.map(([x, n]) => `<option value="${x}"${x === (v || '') ? ' selected' : ''}>${n}</option>`).join('')}</select>`;
const dkAsk = () => ({ floor: S.opt.dkfloor || 'F-DECK', steps: S.opt.dksteps ?? 'front', rail: S.opt.dkrail || '', roof: !!S.opt.dkroof, w: 4, g: S.opt.dkg ? feet(S.opt.dkg) : null });
const dkSize = () => { const w = feet(S.opt.dkw ?? "16'"), d = feet(S.opt.dkd ?? "12'"); return w > 0 && d > 0 ? [w, d] : null; };
function deckBar() {
  const o = dkAsk(), i = (k, v, ph, w) => `<input type="text" data-o="${k}" value="${esc(v)}" placeholder="${ph}" style="width:${w}px">`;
  return `<label>Along the house ${i('dkw', S.opt.dkw ?? "16'", 'by clicks', 62)}</label><label>Out ${i('dkd', S.opt.dkd ?? "12'", 'by clicks', 62)}</label><label>Floor ${dkSel('dkfloor', DKFLOOR, o.floor)}</label>${o.floor === 'F-DECK' ? `<label title="How far the ground is under the deck">Ground is lower by ${i('dkg', S.opt.dkg || '', dkLow(null), 62)}</label><label>Steps ${dkSel('dksteps', DKSTEPS, o.steps)}</label><label>Railing ${dkSel('dkrail', DKRAIL, o.rail)}</label>` : ''}<label>Over it ${dkSel('dkroof', DKROOF, o.roof ? '1' : '')}</label>`;
}
// How far down the ground is: as the ground was drawn, or else 6 in under a slab on the ground and 2 ft under a framed floor, and a story more for an upper floor
const dkFall = p => { const z = p && groundAt(p), l = lev(S.level); if (z != null) return r3(Math.max(0, l.elev - z)); const low = Math.min(...S.model.levels.map(x => x.elev).filter(x => x > -2 && x <= l.elev), l.elev), slab = S.model.els.some(e => e.kind === 'floor' && !e.deck && !e.offset && e.phase !== 'demo' && Math.abs(lev(e.level).elev - low) < .1 && onGround(S.T[e.type])); return r3(l.elev - low + (slab ? .5 : 2)); };
const dkLow = p => ft(dkFall(p));
const dkWalls = () => S.model.els.filter(w => w.kind === 'wall' && w.level === S.level && w.phase !== 'demo' && !w.bulge && S.T[w.type].ext && !S.T[w.type].retain && !S.T[w.type].site);
const dkFace = (w, v) => Math.max(...(S.sol?.els[w.id]?.plan?.poly || [w.a, w.b]).map(p => p[0] * v[0] + p[1] * v[1]));      // how far out its outside face is, along v
const dkIn = p => S.model.els.some(e => e.kind === 'floor' && e.level === S.level && !e.deck && inside(p, e.poly)) || (S.sol?.spaces || []).some(s => s.level === S.level && inside(p, s.poly));
// Where it goes: { o a corner at the house, u along the house, v away from it, W, D, wall }. u, v turn left, so the outline runs counter-clockwise
function deckPlace(a, b) {
  const near = q => dkWalls().map(w => ({ w, d: nearest(q, w.a, w.b).d })).sort((x, y) => x.d - y.d)[0], size = !b && dkSize(), n = [a, b].filter(Boolean).map(q => ({ q, ...(near(q) || { d: 1e9 }) })).sort((x, y) => x.d - y.d)[0];
  let w = n.d < 2.5 ? n.w : null; if (size && !w) return { say: 'Click the wall of the house it goes against. For one that stands free, clear the two sizes and click two corners.' };
  const L = w && D(w.a, w.b); let v = w ? [-(w.b[1] - w.a[1]) / L, (w.b[0] - w.a[0]) / L] : [0, 1];
  if (size) { const q = nearest(a, w.a, w.b).q, t = S.T[w.type].thick / 12 + .6; if (dkIn([q[0] + v[0] * t, q[1] + v[1] * t]) && !dkIn([q[0] - v[0] * t, q[1] - v[1] * t])) v = [-v[0], -v[1]]; }
  else if (w && ((a[0] + b[0]) / 2 - w.a[0]) * v[0] + ((a[1] + b[1]) / 2 - w.a[1]) * v[1] < 0) v = [-v[0], -v[1]];
  const u = [v[1], -v[0]], U = p => p[0] * u[0] + p[1] * u[1], Q = p => p[0] * v[0] + p[1] * v[1]; let s0, s1, d0, d1;
  if (size) { const c = U(a); s0 = c - size[0] / 2; s1 = c + size[0] / 2; d0 = dkFace(w, v); d1 = d0 + size[1]; const lo = Math.min(U(w.a), U(w.b)), hi = Math.max(U(w.a), U(w.b)); if (hi - lo >= size[0] - .01) { const k = Math.max(lo - s0, 0) || Math.min(hi - s1, 0); s0 += k; s1 += k; } }
  else { [s0, s1] = [U(a), U(b)].sort((x, y) => x - y); [d0, d1] = [Q(a), Q(b)].sort((x, y) => x - y); if (w) d0 = dkFace(w, v); }
  if (s1 - s0 < 3 || d1 - d0 < 3) return { say: 'A deck or porch is at least 3 ft each way.' };
  return { o: [r4(u[0] * s0 + v[0] * d0), r4(u[1] * s0 + v[1] * d0)], u, v, W: r3(s1 - s0), D: r3(d1 - d0), wall: w?.id || '' };
}
const dkRailing = () => isHouse() || !S.T['H-WOOD42'] ? 'H-WOOD' : 'H-WOOD42';      // 42 in high everywhere but at a house
const dkAt = (P, s, d) => [r3(P.o[0] + P.u[0] * s + P.v[0] * d), r3(P.o[1] + P.u[1] * s + P.v[1] * d)];
const dkRing = (P, x = 0) => [[0, -x], [P.W, -x], [P.W, P.D], [0, P.D]].map(([s, d]) => dkAt(P, s, d));
const dkShut = (P, s) => dkWalls().some(w => w.id !== P.wall && [.35, .65].every(k => nearest(dkAt(P, s, P.D * k), w.a, w.b).d < S.T[w.type].thick / 24 + .5));      // a wall of the house stands along that side too
function deckGhost(m) {
  const Q = dkSize() ? deckPlace(m) : S.draft.length ? deckPlace(S.draft[0], m) : null; if (!Q) return; if (Q.say) { if (S.draft.length) { const a = X(S.draft[0]); g.strokeRect(a[0], a[1], (m[0] - S.draft[0][0]) * V.s, -(m[1] - S.draft[0][1]) * V.s); } return; }
  g.beginPath(); path(dkRing(Q)); g.globalAlpha = .14; g.fillStyle = P.sel; g.fill(); g.globalAlpha = 1; g.stroke(); const q = X(dkAt(Q, Q.W / 2, Q.D / 2)); text(`${ft(Q.W)} x ${ft(Q.D)}`, q, 12.5, P.sel, { b: 1 });
}
function deckClick(p) {
  if (!S.sol) return; const size = dkSize(); if (!size && !S.draft.length) { S.draft = [p]; return draw(); }
  const P = size ? deckPlace(p) : deckPlace(S.draft[0], p); S.draft = []; if (P.say) { draw(); return toast(P.say, true); }
  const o = dkAsk(); if (o.g != null && !(o.g >= 0 && o.g < 60)) return toast('Type how far the ground is under the deck, like 2\' or 30".', true); if (o.g == null) o.g = dkFall(dkAt(P, P.W / 2, P.D));
  const says = deckMake(P, o); setTool('select'); S.sel = new Set(dkEls(S.dk)); side(); draw(); toast(says);
}
const dkEls = id => S.model.els.filter(e => e.deck === id).map(e => e.id);
// The roof over it: a slope up to the house. Under a gable end or a wall that goes on up it stops at the wall; at an eave it goes on over the old eave until the two roofs meet
function deckRoof(P) {
  let pitch = 3, zf = DK.HEAD, back = 0, by = null; const w = E[P.wall], L = lev(S.level).elev;
  if (w) { const mid = dkAt(P, P.W / 2, -.5), m = dkAt(P, P.W / 2, 0);
    by = S.model.els.find(r => r.kind === 'roof' && r.phase !== 'demo' && !r.deck && r.poly.length > 2 && inside(mid, r.poly) && r.poly.some((a, i) => nearest(m, a, r.poly[(i + 1) % r.poly.length]).d < 1));
    if (by) { const j = by.poly.findIndex((a, i) => nearest(m, a, by.poly[(i + 1) % by.poly.length]).d < 1), k = slopesOn(by), sh = by.shape || S.T[by.type].shape, zw = lev(by.level).elev + (by.offset || 0) - L, steep = by.pitch ?? S.T[by.type].pitch ?? 0;
      if (zw < 13 && (sh === 'hip' || k != null && j % 2 === k % 2) && steep > 0) { if (steep <= pitch + .5) pitch = Math.max(1, steep / 2); const deep = Math.min(...by.poly.map((a, i) => [a, by.poly[(i + 1) % by.poly.length]]).filter((_, i) => i % 2 !== j % 2).map(([a, b]) => D(a, b))) / 2;
        zf = Math.max(DK.HEAD, zw + .15 - pitch / 12 * P.D); back = (zf + pitch / 12 * P.D - zw) / ((steep - pitch) / 12) + 1; if (back > deep) back = deep; } else { by = null; } } }
  return { pitch, zf: r3(zf), back: r3(back), by };
}
function deckMake(P, o, old) {
  const wood = o.floor === 'F-DECK', g0 = wood ? o.g : 0, thick = S.T[o.floor].thick / 12, shut = { left: dkShut(P, 0), right: dkShut(P, P.W) }, R = o.roof ? deckRoof(P) : null, free = !P.wall, u = P.u, v = P.v, seg = (len, k = DK.IN) => { const n = Math.max(1, Math.ceil((len - 2 * k) / DK.SPAN - 1e-6)); return Array.from({ length: n + 1 }, (_, i) => r3(k + (len - 2 * k) * i / n)); };
  const steps = wood && g0 > .4 && o.steps && !shut[o.steps] ? o.steps : '', rail = wood && (o.rail === 'all' || !o.rail && g0 > DK.HIGH), front = P.D - DK.IN, S0 = seg(P.W), rows = wood ? [...(free ? [DK.IN] : []), ...(P.D > 12.01 ? [r3(P.D / 2)] : []), front] : [...(free && R ? [DK.IN] : []), front];
  let posts = 0, piers = 0, risers = 0, long = 0, sid = null;
  change(m => {
    if (old) m.els = m.els.filter(e => e.deck !== old);
    const f = add(m, { kind: 'floor', type: o.floor, level: S.level, poly: dkRing(P), made: { floor: o.floor, g: r3(g0), w: o.w, steps: o.steps || '', rail: o.rail || '', roof: !!o.roof } }); f.deck = S.dk = f.id; const put = e => add(m, { level: S.level, deck: f.id, ...e });
    for (const d of rows) for (const s of S0) { const roofed = R && (d === front || free && d === DK.IN), up = roofed ? R.zf + (d === front ? R.pitch / 12 * DK.IN : R.pitch / 12 * (P.D - DK.IN)) - S.T['B-LVL'].d / 12 : -thick, low = wood ? -g0 : 0; if (!wood && !roofed) continue;
      put({ kind: 'footing', type: 'G-PIER12', p: dkAt(P, s, d), offset: r3(wood ? low : -thick) }); piers++; if (up - low > .3) { put({ kind: 'column', type: 'C-WOOD66', p: dkAt(P, s, d), offset: r3(low), height: r3(up - low), rot: r3(Math.atan2(u[1], u[0]) * 180 / Math.PI) }); posts++; } }
    if (R) { const line = d => put({ kind: 'beam', type: 'B-LVL', a: dkAt(P, 0, d), b: dkAt(P, P.W, d), offset: r3(R.zf + R.pitch / 12 * (P.D - d)) }); line(front); if (free) line(DK.IN);
      put({ kind: 'roof', type: 'R-PORCH', poly: dkRing(P, R.back), shape: 'slope', pitch: R.pitch, dir: r3(Math.atan2(-v[1], -v[0]) * 180 / Math.PI), offset: R.zf, overhang: 1, edges: [{ over: free ? 1 : 0 }, { over: shut.right ? 0 : 1 }, {}, { over: shut.left ? 0 : 1 }], ...(R.by ? { join: [R.by.id] } : {}) }); }
    const E0 = { left: [[DK.RAIL, 0], [DK.RAIL, P.D - DK.RAIL]], front: [[DK.RAIL, P.D - DK.RAIL], [P.W - DK.RAIL, P.D - DK.RAIL]], right: [[P.W - DK.RAIL, P.D - DK.RAIL], [P.W - DK.RAIL, 0]], house: [[P.W - DK.RAIL, DK.RAIL], [DK.RAIL, DK.RAIL]] }, open = [];
    if (free) { E0.left[0][1] = DK.RAIL; E0.right[1][1] = DK.RAIL; }
    const sw = steps ? Math.min(o.w, (steps === 'front' ? P.W : P.D) - 1) : 0; let cur = null;
    for (const k of ['left', 'front', 'right', ...(free ? ['house'] : [])]) { if (shut[k]) { cur = null; continue; } const [a, b] = E0[k]; cur ||= (open.push([a]), open[open.length - 1]);
      if (k === steps) { const n = D(a, b), t = [(b[0] - a[0]) / n, (b[1] - a[1]) / n], c = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; cur.push([c[0] - t[0] * sw / 2, c[1] - t[1] * sw / 2]); cur = [[c[0] + t[0] * sw / 2, c[1] + t[1] * sw / 2]]; open.push(cur); } cur.push(b); }
    if (rail) for (const q of open) { const pts = q.filter((x, i) => !i || D(x, q[i - 1]) > .2); if (pts.length > 1) { put({ kind: 'railing', type: dkRailing(), path: pts.map(([s, d]) => dkAt(P, s, d)) }); long += pts.reduce((t, x, i) => i ? t + D(x, pts[i - 1]) : 0, 0); } }
    if (steps) { const T = S.T['S-WOOD'], n = Math.ceil(g0 * 12 / (T.rmax || 7.5) - 1e-6), rest = g0 > 12 && n > 3, run = (n - 1 - (rest ? 1 : 0)) * T.tread / 12 + (rest ? sw : 0), c = steps === 'front' ? [P.W / 2, P.D] : [steps === 'left' ? 0 : P.W, P.D / 2], out = steps === 'front' ? [0, 1] : [steps === 'left' ? -1 : 1, 0], q = dkAt(P, c[0] + out[0] * run, c[1] + out[1] * run), top = dkAt(P, ...c); risers = n;
      const dir = n > 1 ? Math.atan2(top[1] - q[1], top[0] - q[0]) : Math.atan2(-(u[1] * out[0] + v[1] * out[1]), -(u[0] * out[0] + v[0] * out[1])), st = put({ kind: 'stair', type: 'S-WOOD', p: q, dir: r3(dir * 180 / Math.PI), offset: r3(-g0), height: r3(g0), w: r3(sw), risers: n, ...(rest ? { rest: true } : {}) }); sid = st.id; if (n > 3 || rail) for (const sd of ['left', 'right']) put({ kind: 'railing', type: dkRailing(), stair: st.id, side: sd }); }
  });
  const w = E[P.wall], us = w && w.level === S.level ? S.model.els.filter(e => e.kind === 'door' && e.host === w.id).some(e => { const L = D(w.a, w.b), q = [w.a[0] + (w.b[0] - w.a[0]) * e.at / L, w.a[1] + (w.b[1] - w.a[1]) * e.at / L], s = (q[0] - P.o[0]) * u[0] + (q[1] - P.o[1]) * u[1]; return s > 0 && s < P.W; }) : true;
  const bits = [posts ? `${posts} posts on concrete piers` : piers ? `${piers} concrete piers` : '', risers ? `${risers} step${risers > 1 ? 's' : ''}` : '', long ? `${num(long)} ft of railing` : '', R ? 'a shingled roof' : ''].filter(Boolean), no = wood && o.steps && !steps && shut[o.steps] ? ' A wall of the house stands on that side, so it has no steps.' : '';
  return `${ft(P.W)} x ${ft(P.D)}${bits.length ? `, with ${bits.join(', ')}` : ''}.${no}${us ? '' : ' No door leads out to it yet: Door tool, sliding glass door.'}${R?.back ? ' Its roof goes up over the eave and joins the roof of the house.' : ''}`;
}
// A floor was built on the one a porch stands against: its roof stops at the wall now, where it went up over the old eave
function decksUnder(m, level) {
  for (const f of m.els.filter(e => e.made?.roof && e.level === level)) { const P = dkWhere(f), r = m.els.find(e => e.kind === 'roof' && e.deck === f.id); if (!P?.wall || !r?.join || r.poly.length !== 4) continue; const R = deckRoof(P); r.poly = dkRing(P, R.back); if (R.by) r.join = [R.by.id]; else delete r.join; }
}
// Built again another way, from the bar's kind of questions, at its present place and size
const dkHead = e => e?.deck && E[e.deck]?.made ? E[e.deck] : null;
function deckProps(e) { return dkHead(e) ? '<div class="btns"><button class="sh-btn sm" data-a="deckall">Select the whole deck</button><button class="sh-btn sm" data-a="deckform">Build it another way</button></div>' : ''; }
const deckMany = ids => { const h = dkHead(E[ids[0]]); return h && ids.every(i => E[i]?.deck === h.id) ? `<div class="btns">${ids.length < dkEls(h.id).length ? '<button class="sh-btn sm" data-a="deckall">Select the whole deck</button>' : ''}<button class="sh-btn sm" data-a="deckform">Build it another way</button></div>` : ''; };
function deckAll(e) { S.sel = new Set(dkEls(e.deck)); side(); draw(); }
function dkWhere(f) {      // the place of a deck as it is drawn now, moved, turned or stretched or not
  const p = f.poly; if (p.length !== 4) return null; let v = [p[3][0] - p[0][0], p[3][1] - p[0][1]], dl = Math.hypot(...v), W = D(p[0], p[1]); if (!(dl >= 3 && W >= 3)) return null; v = [v[0] / dl, v[1] / dl]; const u = [(p[1][0] - p[0][0]) / W, (p[1][1] - p[0][1]) / W]; if (Math.abs(u[0] * v[0] + u[1] * v[1]) > .01 || D(p[2], p[1]) < 3) return null;
  const at = [(p[0][0] + p[1][0]) / 2, (p[0][1] + p[1][1]) / 2], w = dkWalls().find(x => nearest(at, x.a, x.b).d < S.T[x.type].thick / 12 + .3); return { o: p[0], u, v, W: r3(W), D: r3(dl), wall: w?.id || '' };
}
function deckForm(e) {
  const f = dkHead(e); if (!f) return; S.level = f.level; const P = dkWhere(f), m = f.made; if (!P) return toast('Its floor is not a rectangle any more, so change its parts one by one.', true); const sel = (id, l, v) => `<select id="${id}">${l.map(([x, n]) => `<option value="${x}"${x === (v || '') ? ' selected' : ''}>${n}</option>`).join('')}</select>`, inpt = (id, v) => `<input type="text" id="${id}" value="${esc(v)}" style="width:90px">`;
  dialog(`<form id="dkf"><h2>Build this deck another way</h2><p>Its posts, piers, railing, steps and roof are made again. What you changed on those parts by hand is lost.</p>${row('Along the house', inpt('dk1', ft(P.W)))}${row('Out from the house', inpt('dk2', ft(P.D)))}${row('Floor', sel('dk3', DKFLOOR, m.floor))}${row('Ground is lower by', inpt('dk4', ft(m.g || dkFall(dkAt(P, P.W / 2, P.D)))))}${row('Steps', sel('dk5', DKSTEPS, m.steps))}${row('Width of the steps', inpt('dk6', ft(m.w || 4)))}${row('Railing', sel('dk7', DKRAIL, m.rail))}${row('Over it', sel('dk8', DKROOF, m.roof ? '1' : ''))}<div class="btns"><button class="sh-btn primary">Build it</button><button type="button" class="sh-btn" id="dkx">Cancel</button></div></form>`);
  $('#dkx').onclick = () => $('#dlg').close();
  $('#dkf').onsubmit = ev => { ev.preventDefault(); const W = feet($('#dk1').value), dl = feet($('#dk2').value), g1 = feet($('#dk4').value), sw = feet($('#dk6').value); if (!(W >= 3 && dl >= 3)) return toast('A deck or porch is at least 3 ft each way.', true); if (!(g1 >= 0 && g1 < 60)) return toast('Type how far the ground is under the deck, like 2\' or 30".', true); if (!(sw >= 2)) return toast('Steps are at least 2 ft wide.', true);
    const k = (P.W - W) / 2, Q = { ...P, o: dkAt(P, k, 0), W: r3(W), D: r3(dl) }, says = deckMake(Q, { floor: $('#dk3').value, g: g1, steps: $('#dk5').value, w: sw, rail: $('#dk7').value, roof: !!$('#dk8').value }, f.id); $('#dlg').close(); S.sel = new Set(dkEls(S.dk)); side(); draw(); toast(says); };
}
