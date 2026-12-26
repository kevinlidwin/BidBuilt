'use strict';
// A restaurant's cook line: the hood over it, its fans, its ducts and the air that replaces what it takes.
// The air is the usual rule of thumb for a hood against a wall: CFM for each foot of hood, set by the heaviest thing under it (as in restaurant.py)
const DRAW = { 'RS-RANGE': 400, 'RS-CHAR': 400, 'RS-GRID': 300, 'RS-FRY': 300 }, FANMAX = 3000, BRINGBACK = .8;
const itemWay = e => { const a = (e.rot || 0) * Math.PI / 180; return { u: [Math.cos(a), Math.sin(a)], f: [Math.sin(a), -Math.cos(a)] }; };      // along its width, and toward its front
const isCook = e => e?.kind === 'item' && e.phase !== 'demo' && !!S.T[e.type]?.cook;
function cookLine(es) {      // the cooking equipment that stands in one line with what is selected, left to right; nothing when a hood hangs there
  const e = es.find(isCook); if (!e || es.some(x => !isCook(x))) return []; const { u, f } = itemWay(e), at = x => { const q = [x.p[0] - e.p[0], x.p[1] - e.p[1]]; return [q[0] * u[0] + q[1] * u[1], q[0] * f[0] + q[1] * f[1]]; }, half = x => (x.w || S.T[x.type].w) / 2;
  const all = S.model.els.filter(x => isCook(x) && x.level === e.level && (x.rot || 0) === (e.rot || 0) && Math.abs(at(x)[1]) < 1).sort((a, b) => at(a)[0] - at(b)[0]); let i = all.indexOf(e), j = i;
  while (i > 0 && at(all[i])[0] - half(all[i]) - at(all[i - 1])[0] - half(all[i - 1]) < 1.5) i--; while (j < all.length - 1 && at(all[j + 1])[0] - half(all[j + 1]) - at(all[j])[0] - half(all[j]) < 1.5) j++;
  const line = all.slice(i, j + 1), a = at(line[0])[0] - half(line[0]), b = Math.max(...line.map(x => at(x)[0] + half(x))); if (S.model.els.some(x => x.kind === 'item' && x.level === e.level && x.type === 'RS-HOOD' && x.phase !== 'demo' && Math.abs(at(x)[1]) < 3 && at(x)[0] > a - 1 && at(x)[0] < b + 1)) return [];
  return Object.assign(line, { a, b, u, f, from: e.p, level: e.level, rot: e.rot || 0 });
}
function putHood(es) {
  const L = cookLine(es); if (!L.length) return; const H = S.T['RS-HOOD'], w = Math.ceil((L.b - L.a + 1) * 2) / 2, per = Math.max(...L.map(x => DRAW[x.type] || 300)), cfm = Math.ceil(per * w / 50) * 50, back = Math.round(cfm * BRINGBACK / 50) * 50, fans = Math.max(1, Math.ceil(cfm / FANMAX - .02));
  const deep = Math.min(...L.map(x => { const q = [x.p[0] - L.from[0], x.p[1] - L.from[1]]; return q[0] * L.f[0] + q[1] * L.f[1] - (x.d || S.T[x.type].d) / 2; })), spot = (s, o) => [0, 1].map(i => r3(L.from[i] + L.u[i] * s + L.f[i] * o)); let mid = (L.a + L.b) / 2;
  // the hood stops at the walls beside the line
  for (const x of here()) if (x.kind === 'wall' && !x.bulge && x.phase !== 'demo') { const h = S.T[x.type].thick / 24, k = [x.a, x.b].map(q => [(q[0] - L.from[0]) * L.u[0] + (q[1] - L.from[1]) * L.u[1], (q[0] - L.from[0]) * L.f[0] + (q[1] - L.from[1]) * L.f[1]]); if (Math.abs(k[0][0] - k[1][0]) > .2 || Math.min(k[0][1], k[1][1]) > deep + H.d - .2 || Math.max(k[0][1], k[1][1]) < deep + .2) continue; const c = k[0][0]; if (c < L.a + .1 && c + h > mid - w / 2) mid = c + h + w / 2; else if (c > L.b - .1 && c - h < mid + w / 2) mid = c - h - w / 2; }
  const n = levNo(L.level), up = S.model.levels[n + 1], base = lev(L.level).elev, over = S.model.els.filter(x => x.kind === 'roof' && x.phase !== 'demo' && inside(spot(mid, deep + 2), S.sol?.els[x.id]?.plan?.poly || x.poly || [])).sort((a, b) => lev(b.level).elev - lev(a.level).elev)[0], roof = over ? over.level : up?.id || L.level, top = over || up ? lev(roof).elev - base : 12, z0 = roof === L.level ? top : 0;
  const fanAt = [...Array(fans)].map((_, i) => spot(mid - w / 2 + w * (i + .5) / fans, deep + 1.5)), ring = over && (S.sol?.els[over.id]?.plan?.poly || over.poly), ok = p => (!ring || inside(p, ring) && ring.every((q, i) => nearest(p, q, ring[(i + 1) % ring.length]).d > 4)) && fanAt.every(q => D(p, q) > 13);
  let mau = null; for (let r = 13; r < 60 && !mau; r += 1) for (const a of [0, 30, -30, 60, -60, 90, -90, 120, -120, 150, -150, 180]) { const g = a * Math.PI / 180, p = [0, 1].map(i => r3(fanAt[0][i] + r * (Math.cos(g) * L.f[i] + Math.sin(g) * L.u[i]))); if (ok(p)) { mau = p; break; } }
  let hood; change(m => {
    hood = add(m, { kind: 'item', type: 'RS-HOOD', level: L.level, p: spot(mid, deep + H.d / 2), rot: L.rot, w });
    for (const p of fanAt) { add(m, { kind: 'item', type: 'RS-EF', level: roof, p, rot: 0, z: r3(z0 + 1.2), set: hood.id }); add(m, { kind: 'duct', type: 'RS-GREASE', level: L.level, path: [p, [...p]], zs: [r3(H.z + H.h), r3(top + 1.2)], z: r3(H.z + H.h), set: hood.id }); }
    if (!mau) return; const id = `RS-MAU-${back}`; if (!S.T[id]) { const t = { ...S.T['RS-MAU'], id, name: `Makeup air unit on the roof, ${back.toLocaleString('en-US')} CFM`, cost: [['HV-MAU', 'count', back]], custom: true }; (m.types ||= []).push(t); S.T[id] = t; }
    add(m, { kind: 'item', type: id, level: roof, p: mau, rot: 0, z: r3(z0 + .8), set: hood.id });
    const t = S.T['RS-MADUCT'], size = t.sizes.find(s => s.w * s.d / 144 * 1300 >= back) || t.sizes[t.sizes.length - 1], F = spot(mid, deep + H.d - .75), run = r3(top - 1.15), lead = (F[0] - mau[0]) * L.f[0] + (F[1] - mau[1]) * L.f[1], turn = [0, 1].map(i => r3(mau[i] + L.f[i] * lead)), P = [mau, [...mau], ...(D(turn, mau) > .3 && D(turn, F) > .3 ? [turn] : []), F, [...F]];
    add(m, { kind: 'duct', type: 'RS-MADUCT', size: size.n, level: L.level, path: P, zs: P.map((_, i) => i === 0 ? r3(top + .8) : i === P.length - 1 ? r3(H.z + H.h) : run), z: run, set: hood.id });
  }); S.sel = new Set([hood.id]); side(); draw();
  toast(`${ft(w)} of hood over the line, drawing about ${cfm.toLocaleString('en-US')} CFM: ${fans > 1 ? `${fans} fans` : 'a fan'}${mau ? ` and a makeup air unit for ${back.toLocaleString('en-US')} CFM` : ''} on the roof, with the ducts.${mau ? '' : ' No place for the makeup air unit was found 10 ft from the fan: put it on the roof with the Item tool.'}`);
}
