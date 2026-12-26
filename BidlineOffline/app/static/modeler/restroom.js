// One click sets up a restroom: toilets, compartments, urinals, sinks and one set of accessories, placed so that a wheelchair
// has its place beside the toilet and room to turn. The distances come from the 2010 ADA Standards by section, as in app/bimaccess.py.
const REST = /\b(rest ?rooms?|toilets?|wash ?room|lavatory|(wo)?men('?s)?( room)?|unisex|all[- ]gender|family toilet)\b/i, MENS = /\b(men|gents|boys)('?s)?\b/i;
const NEED = { side: 1.5, clear: [5, 4.67], front: [2.5, 4], turn: 2.5, stall: 5.2, small: 3, deep: 5.1, aisle: 3.6, urinal: 2.5, lav: 2.75 };      // 604.2, 604.3.1, 606.2 with 305.3, 304.3.1, 604.8.1.1 and 604.8.2, feet
const isRest = e => e?.kind === 'room' && e.phase !== 'old' && !isHouse() && REST.test(e.name || '') && !!S.sol?.els[e.id]?.plan?.poly;
const wetIn = e => { const P = S.sol.els[e.id].plan.poly; return S.model.els.filter(x => x.kind === 'item' && x.level === e.level && x.phase !== 'demo' && ['Plumbing', 'Restroom'].includes(S.T[x.type].sys) && inside(x.p, P)); };
const restCount = e => { const a = S.sol.els[e.id].q.area; return a < 90 ? 1 : a < 140 ? 2 : a < 190 ? 3 : a < 250 ? 4 : a < 310 ? 5 : 6; };
const restBtn = e => { if (!isRest(e) || wetIn(e).length) return ''; const n = S.opt.wcs || restCount(e), men = MENS.test(e.name) && !/women/i.test(e.name);
  return `<div class="btns"><button class="sh-btn sm" data-a="restroom" title="Toilets, sinks and accessories, with room for a wheelchair">Put in the fixtures</button><label>${men ? 'Toilets and urinals' : 'Toilets'} <select data-a="wcs">${[1, 2, 3, 4, 5, 6].map(k => `<option value="${k}"${k === +n ? ' selected' : ''}>${k}</option>`).join('')}</select></label></div>`; };

// Where everything goes: {things: [[type, s, t, turn], ...]} in the room's own feet, or null. easy leaves the room for a wheelchair out
function restPlan(e, n, men, easy) {
  let P = S.sol.els[e.id].plan.poly.map(p => [...p]); if (P.reduce((a, p, i) => { const q = P[(i + 1) % P.length]; return a + p[0] * q[1] - q[0] * p[1]; }, 0) < 0) P.reverse();
  const N = P.length, side = P.map((a, i) => { const b = P[(i + 1) % N], L = D(a, b), u = [(b[0] - a[0]) / (L || 1), (b[1] - a[1]) / (L || 1)]; return { a, b, L, u, v: [-u[1], u[0]] }; }), at = (f, s, t) => [f.a[0] + f.u[0] * s + f.v[0] * t, f.a[1] + f.u[1] * s + f.v[1] * t];
  const box = (f, s0, s1, t0, t1) => [at(f, s0, t0), at(f, s1, t0), at(f, s1, t1), at(f, s0, t1)];
  const hit = (A, B) => { for (const Q of [A, B]) for (let i = 0; i < 4; i++) { const a = Q[i], b = Q[(i + 1) % 4], m = [b[1] - a[1], a[0] - b[0]], L = Math.hypot(...m) || 1, k = X => X.map(p => (p[0] * m[0] + p[1] * m[1]) / L), x = k(A), y = k(B); if (Math.min(Math.max(...x), Math.max(...y)) - Math.max(Math.min(...x), Math.min(...y)) < .02) return false; } return true; };
  const fits = Q => { const c = [(Q[0][0] + Q[2][0]) / 2, (Q[0][1] + Q[2][1]) / 2], S_ = Q.map(q => [q[0] + (c[0] - q[0]) * .01, q[1] + (c[1] - q[1]) * .01]); return S_.every(q => inside(q, P)) && !P.some(p => { const a = Q[0], x = [(Q[1][0] - a[0]), (Q[1][1] - a[1])], y = [(Q[3][0] - a[0]), (Q[3][1] - a[1])], X = Math.hypot(...x), Y = Math.hypot(...y), s = ((p[0] - a[0]) * x[0] + (p[1] - a[1]) * x[1]) / X, t = ((p[0] - a[0]) * y[0] + (p[1] - a[1]) * y[1]) / Y; return s > .05 && s < X - .05 && t > .05 && t < Y - .05; }); };
  const outer = new Set(outerWalls(e.level).map(w => w.id)), W = S.model.els.filter(w => w.kind === 'wall' && w.level === e.level && w.phase !== 'demo'), doors = [];
  for (const d of S.model.els) if (d.kind === 'door' && d.phase !== 'demo' && E[d.host]?.level === e.level && !E[d.host].bulge) {      // the floor a door needs: its swing, or the step in front of it
    const w = E[d.host], { p: c, u } = wAt(w, d.at), wide = d.w || S.T[d.type].w, f = side.findIndex(s => nearest(c, s.a, s.b).d < S.T[w.type].thick / 24 + .35 && Math.abs(s.u[0] * u[0] + s.u[1] * u[1]) > .98); if (f < 0) continue;
    const s = side[f], k = (c[0] - s.a[0]) * s.u[0] + (c[1] - s.a[1]) * s.u[1], into = (-u[1] * s.v[0] + u[0] * s.v[1] > 0) === !((d.flip || 0) & 1); if (k < 0 || k > s.L) continue; doors.push({ c: at(s, k, 0), f, k, wide, Q: box(s, k - wide / 2 - .1, k + wide / 2 + .1, 0, into ? Math.max(3, wide) : 3) }); }
  const windows = side.map((s, i) => S.model.els.filter(x => x.kind === 'window' && x.phase !== 'demo' && E[x.host]?.level === e.level).map(x => { const h = E[x.host]; if (h.bulge) return null; const c = wAt(h, x.at).p; return nearest(c, s.a, s.b).d < S.T[h.type].thick / 24 + .35 ? [(c[0] - s.a[0]) * s.u[0] + (c[1] - s.a[1]) * s.u[1], (x.w || S.T[x.type].w) / 2] : null; }).filter(Boolean));
  const wet = S.model.els.filter(x => x.kind === 'item' && x.level === e.level && S.T[x.type].sys === 'Plumbing' && !inside(x.p, P));
  const lavs = n < 3 ? 1 : n < 5 ? 2 : 3, uri = men && n > 1 ? Math.floor(n / 2) : 0, wcs = n - uri; let best = null;
  side.forEach((f, i) => { if (f.L < (n > 1 ? NEED.stall : 3)) return; const m = at(f, f.L / 2, -.3), w = W.map(x => [x.bulge ? 99 : nearest(m, x.a, x.b).d, x]).sort((a, b) => a[0] - b[0])[0]?.[1], out = w && outer.has(w.id);
    for (const dir of [1, -1]) {
      const S0 = s => dir > 0 ? s : f.L - s, B = (s0, s1, t0, t1) => dir > 0 ? box(f, s0, s1, t0, t1) : box(f, f.L - s1, f.L - s0, t0, t1), things = [], solid = [], keep = []; let s = 0;
      if (n === 1) { things.push(['I-WC', f, S0(NEED.side)], ['I-TOILACC', f, S0(1.8)]); solid.push(B(.75, 2.25, 0, 2.4)); keep.push(easy ? B(.25, 2.75, 0, 4.2) : B(0, ...[NEED.clear[0], 0, NEED.clear[1]])); if (!fits(keep[0])) continue; s = easy ? 2.75 : 5; }
      else {
        for (let k = 0; k < wcs; k++) { const wide = k ? NEED.small : easy ? NEED.small : NEED.stall; things.push([k || easy ? 'I-WCSTALL' : 'I-WCSTALL-ACC', f, S0(s + wide / 2)], ['I-WC', f, S0(s + (k || easy ? wide / 2 : NEED.side))]); if (!k) things.push(['I-TOILACC', f, S0(s + 1.8)]); s += wide; }
        solid.push(B(0, s, 0, NEED.deep)); const s1 = s; for (let k = 0; k < uri; k++) { things.push(['I-URINAL', f, S0(s + NEED.urinal / 2)]); s += NEED.urinal; } if (uri) solid.push(B(s1, s, 0, 1.3));
        if (s > f.L + .01 || !fits(B(0, s1, 0, NEED.deep + (easy ? 2.5 : NEED.aisle))) || uri && !fits(B(s1, s, 0, 4))) continue; keep.push(...solid);
        if (uri) keep.push(B(s1, s, 0, 4)); }
      if (n === 1 && doors.some(d => hit(solid[0], d.Q)) || n > 1 && solid.some(q => doors.some(d => hit(q, d.Q)))) continue;
      const spots = []; for (const [j, g] of side.entries()) { const run = (lavs - 1) * NEED.lav; for (let k = NEED.front[0] / 2; k + run <= g.L - NEED.front[0] / 2 + .001; k += .25) { const Q = box(g, k - .9, k + run + .9, 0, 1.55), F = box(g, k - 1.25, k + run + 1.25, 0, easy ? 3 : NEED.front[1]); if (!fits(F) || keep.some(q => hit(q, Q)) || solid.some(q => hit(q, F)) || doors.some(d => hit(Q, d.Q))) continue; spots.push({ j, g, k, Q, low: windows[j].some(([c, h]) => Math.abs(c - k - run / 2) < h + run / 2) }); } }
      if (!spots.length) continue;
      const body = solid, turns = q => { if (easy) return true; const L = [...body, box(q.g, q.k - .9, q.k + (lavs - 1) * NEED.lav + .9, 0, .6)], xs = P.map(p => p[0]), ys = P.map(p => p[1]);      // a wheelchair's front may pass under the sink
        for (let x = Math.min(...xs) + NEED.turn; x <= Math.max(...xs) - NEED.turn + .01; x += .25) for (let y = Math.min(...ys) + NEED.turn; y <= Math.max(...ys) - NEED.turn + .01; y += .25) { const c = [x, y]; if (inside(c, P) && side.every(z => nearest(c, z.a, z.b).d >= NEED.turn - .02) && L.every(z => !inside(c, z) && z.every((a, h) => nearest(c, a, z[(h + 1) % 4]).d >= NEED.turn - .02))) return true; } return false; };
      const wc = at(f, S0(n > 1 ? s / 2 : 1.5), 1), pipes = wet.some(x => { const r = [(x.p[0] - f.a[0]) * f.u[0] + (x.p[1] - f.a[1]) * f.u[1], (x.p[0] - f.a[0]) * f.v[0] + (x.p[1] - f.a[1]) * f.v[1]]; return r[1] < 0 && r[1] > -3 && r[0] > -2 && r[0] < f.L + 2; }), far = Math.min(12, ...doors.map(d => D(d.c, wc)));
      const cost = q => (q.j === i ? 0 : 2) + (q.low ? 4 : 0) + Math.min(12, ...doors.map(d => D(d.c, at(q.g, q.k, 1)))) * .15; spots.sort((x, y) => cost(x) - cost(y));
      const spot = spots.find(turns); if (!spot) continue; const total = cost(spot) - far * .6 + (out ? 2.5 : 0) - (pipes ? 3 : 0);
      if (!best || total < best.total - 1e-6) { for (let k = 0; k < lavs; k++) things.push(['I-LAV', spot.g, spot.k + k * NEED.lav]); best = { total, things }; }
    } });
  return best && best.things.map(([type, f, s]) => ({ type, p: at(f, s, S.T[type].d / 2 + .02).map(r3), rot: ((Math.round(Math.atan2(-f.v[1], -f.v[0]) * 1800 / Math.PI) / 10 - 90) % 360 + 360) % 360 }));
}
function putRestroom(e) {
  const want = +(S.opt.wcs || restCount(e)), men = MENS.test(e.name) && !/women/i.test(e.name); let n = want, L = null; while (n && !(L = restPlan(e, n, men))) n--;
  const tight = !L; if (!L) L = restPlan(e, 1, men, true);
  if (!L) return toast('A toilet and a sink with the floor they need do not fit in this room. Make it larger, or move its door.', true);
  change(m => { for (const x of L) add(m, { kind: 'item', level: e.level, ...x }); }); const c = t => L.filter(x => x.type === t).length, say = (k, one, many) => k ? [k > 1 ? `${k} ${many}` : `1 ${one}`] : [], uri = c('I-URINAL'), parts = [...say(c('I-WC'), 'toilet', 'toilets'), ...say(uri, 'urinal', 'urinals'), ...say(c('I-LAV'), 'sink', 'sinks'), ...say(c('I-WCSTALL') + c('I-WCSTALL-ACC'), 'compartment', 'compartments')];
  toast(`${parts.join(', ')} and a set of accessories are in.${tight ? ' The room is too small for a wheelchair to turn beside them: about 7 ft x 7 ft 6 in would do.' : ` A wheelchair has room at the toilet and to turn.${n < want ? ` ${want} do not fit with that room.` : ''}`}`, tight);
}
