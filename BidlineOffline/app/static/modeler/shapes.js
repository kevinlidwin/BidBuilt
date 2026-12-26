/* Custom shapes made in place in the building modeler (app.js): an outline pulled up, a section run along a path, or a section
   turned around a center. app/bimshape.py builds and measures them. Points of a section are [across, up] in feet. */
'use strict';
const FORMS = [['pull', 'Pull up an outline'], ['sweep', 'Run a section along a path'], ['turn', 'Turn a section around a center'], ['ramp', 'A ramp from its foot to its top']];
// A ramp is saved as a pulled outline whose top falls by its whole height, marked "ramp" for the wheelchair access list.
function rampOf(a, b) {      // from the foot a to the top b
  const L = D(a, b), w = zNow('sw') > 0 ? zNow('sw') : 4, rise = zNow('sh') > 0 ? zNow('sh') : Math.min(2.5, L / 12), n = [(b[1] - a[1]) / L * w / 2, -(b[0] - a[0]) / L * w / 2];
  const poly = [[a[0] + n[0], a[1] + n[1]], [b[0] + n[0], b[1] + n[1]], [b[0] - n[0], b[1] - n[1]], [a[0] - n[0], a[1] - n[1]]].map(p => p.map(r4));
  return { poly, rise: r4(rise), dir: r4(Math.atan2(a[1] - b[1], a[0] - b[0]) * 180 / Math.PI), L };
}
const RAMP_RUN = 2.5, RAMP_LAND = 5;      // a run rises 30 in at most (ADA 405.6); a landing between runs is 60 in long (405.7)
function rampRuns(a, b) {      // a higher ramp in one line: runs of equal rise with level landings between them
  const R = rampOf(a, b), n = Math.ceil(R.rise / RAMP_RUN - 1e-6), run = (R.L - RAMP_LAND * (n - 1)) / n, z = zNow('sz') || 0, rt = S.opt.srail === 'none' ? null : typeOf('railing');
  if (run < 1) return toast(`A rise of ${ft(R.rise)} takes ${n} runs with ${n - 1} landing${n > 2 ? 's' : ''} of 5 ft between them. Click the top at least ${ft(RAMP_LAND * (n - 1) + n)} from the foot; at 1 in 12 it is ${ft(R.rise * 12 + RAMP_LAND * (n - 1))}.`, true);
  const u = [(b[0] - a[0]) / R.L, (b[1] - a[1]) / R.L], v = [u[1] * D(R.poly[0], R.poly[3]) / 2, -u[0] * D(R.poly[0], R.poly[3]) / 2], r = R.rise / n, at = s => [a[0] + u[0] * s, a[1] + u[1] * s], box = (s, e) => [[at(s), 1], [at(e), 1], [at(e), -1], [at(s), -1]].map(([p, k]) => [r4(p[0] + v[0] * k), r4(p[1] + v[1] * k)]);
  const stops = [[0, 0]]; for (let i = 0; i < n; i++) { const s = i * (run + RAMP_LAND); stops.push([s + run, (i + 1) * r]); if (i < n - 1) stops.push([s + run + RAMP_LAND, (i + 1) * r]); }
  change(m => {
    const ids = []; for (let i = 0; i < n; i++) { const s = i * (run + RAMP_LAND), top = r4((i + 1) * r);
      ids.push(add(m, { kind: 'shape', type: typeOf('shape'), level: S.level, form: 'pull', poly: box(s, s + run), h: top, fall: r4(r), dir: R.dir, ramp: true, ...(z ? { z } : {}) }).id);
      if (i < n - 1) ids.push(add(m, { kind: 'shape', type: typeOf('shape'), level: S.level, form: 'pull', poly: box(s + run, s + run + RAMP_LAND), h: top, ...(z ? { z } : {}) }).id); }
    if (rt) for (const k of [1, -1]) add(m, { kind: 'railing', type: rt, level: S.level, path: stops.map(([s]) => { const p = at(s); return [r4(p[0] + v[0] * k), r4(p[1] + v[1] * k)]; }), rise: stops.map(([, h]) => r4(z + h)) });
    S.sel = new Set(ids);
  });
  side(); const k = run / r;
  toast(`${n} runs of ${ft(run)} that rise ${ft(r)} each, with ${n - 1} level landing${n > 2 ? 's' : ''} of 5 ft between them. Each run slopes 1 in ${num(k, 1)}${k < 11.99 ? `, steeper than the 1 in 12 a wheelchair ramp may be. At 1 in 12 the whole ramp would be ${ft(R.rise * 12 + RAMP_LAND * (n - 1))} long` : ''}.`, k < 11.99);
}
function rampAdd(a, b) {
  if (D(a, b) < .5) return toast('Click the foot of the ramp, then its top.', true);
  const R = rampOf(a, b), z = zNow('sz') || 0, rt = S.opt.srail === 'none' ? null : typeOf('railing');
  if (R.rise > RAMP_RUN + .004) return rampRuns(a, b);
  change(m => {
    S.sel = new Set([add(m, { kind: 'shape', type: typeOf('shape'), level: S.level, form: 'pull', poly: R.poly, h: R.rise, fall: R.rise, dir: R.dir, ramp: true, ...(z ? { z } : {}) }).id]);
    if (rt) for (const [i, j] of [[0, 1], [3, 2]]) add(m, { kind: 'railing', type: rt, level: S.level, path: [R.poly[i], R.poly[j]], rise: [r4(z), r4(z + R.rise)] });
  });
  side(); const k = R.L / R.rise;
  toast(`The ramp slopes 1 in ${num(k, 1)}${k < 11.99 ? ', steeper than the 1 in 12 a wheelchair ramp may be. At 1 in 12 it would be ' + ft(R.rise * 12) + ' long' : ''}.`, k < 11.99);
}
const SECTIONS = {      // starting sections, from a width and a height
  sweep: { rect: ['Rectangle', .5, .5], slant: ['Curb, one side slanted', .5, .5], trap: ['Wider at the foot', 2, 1], ditch: ['Wider at the top', 4, 2], angle: ['L shape', .5, .5], channel: ['U shape', .5, .5], crown: ['Molding between wall and ceiling', .33, .33], round: ['Round', 1, 1] },
  turn: { rect: ['Cylinder', 1, 3], cone: ['Cone', 1, 3], dome: ['Dome', 3, 3], ring: ['Ring, 8 in thick', 4, 1.5], step: ['Round base with a smaller top', 3, 2] }
};
function sectionOf(form, k, w, h) {
  const arc = (n, a, b, f) => Array.from({ length: n + 1 }, (_, i) => f(a + (b - a) * i / n));
  const t = Math.min(w, h) / 4, P = form === 'turn'
    ? { rect: [[0, 0], [w, 0], [w, h], [0, h]], cone: [[0, 0], [w, 0], [0, h]], dome: [[0, 0], ...arc(12, 0, Math.PI / 2, a => [w * Math.cos(a), h * Math.sin(a)])], ring: [[Math.max(0, w - 2 / 3), 0], [w, 0], [w, h], [Math.max(0, w - 2 / 3), h]], step: [[0, 0], [w, 0], [w, h / 3], [w * .6, h / 3], [w * .6, h], [0, h]] }[k]
    : { rect: [[0, 0], [w, 0], [w, h], [0, h]], slant: [[0, 0], [w, 0], [w, h], [w / 3, h]], trap: [[0, 0], [w, 0], [w * .75, h], [w * .25, h]], ditch: [[w * .25, 0], [w * .75, 0], [w, h], [0, h]], angle: [[0, 0], [w, 0], [w, t], [t, t], [t, h], [0, h]], channel: [[0, 0], [w, 0], [w, h], [w - t, h], [w - t, t], [t, t], [t, h], [0, h]], crown: [[0, 0], [w * .15, 0], [w, h * .85], [w, h], [0, h]],
      round: (z => arc(15, 0, Math.PI * 2 * 15 / 16, a => [w / 2 + w / 2 * z * Math.cos(a), h / 2 + h / 2 * z * Math.sin(a)]))(Math.sqrt(Math.PI / 8 / Math.sin(Math.PI / 8))) }[k];      // flat sides that hold as much as a round one
  return P.map(p => p.map(r4));
}
const r4 = x => Math.round(x * 1e4) / 1e4, spanOf = (P, i) => { const a = P.map(p => p[i]); return [Math.min(...a), Math.max(...a)]; };
const groundNow = () => !!S.T[typeOf('shape')]?.ground, formNow = () => groundNow() || onSite() ? 'pull' : S.opt.sform || 'pull', zNow = k => { const n = feet(S.opt[k] || ''); return Number.isNaN(n) ? null : n; };
function sectionNow() {      // the section the tool draws with
  const f = formNow(), k = SECTIONS[f][S.opt['ssec' + f]] ? S.opt['ssec' + f] : 'rect', [, w0, h0] = SECTIONS[f][k], w = zNow('sw') > 0 ? zNow('sw') : w0, h = zNow('sh') > 0 ? zNow('sh') : h0;
  const P = sectionOf(f, k, w, h), [a, b] = spanOf(P, 0), d = f === 'turn' ? 0 : S.opt.sside === 'left' ? -b : S.opt.sside === 'mid' ? -(a + b) / 2 : -a; return P.map(p => [r4(p[0] + d), p[1]]);
}
function shapeBar() {
  if (S.spot || groundNow()) return siteBar(); if (onSite()) return padBar();
  const f = formNow(), pick = (o, a, v) => `<select data-o="${o}">${a.map(([x, n]) => `<option value="${x}"${x === (v ?? '') ? ' selected' : ''}>${n}</option>`).join('')}</select>`, box = (o, n, ph) => `<label>${n} <input type="text" data-o="${o}" value="${esc(S.opt[o] || '')}" placeholder="${esc(ph)}" style="width:74px"></label>`;
  let h = `<label>Make it by ${pick('sform', FORMS, f)}</label>`;
  if (f === 'ramp') return h + box('sw', 'Width', "4'-0\"") + box('sh', 'Rise', '1 in 12') + `<label>Railings ${pick('srail', [['', 'Both sides'], ['none', 'None']], S.opt.srail)}</label>` + box('sz', 'Foot above floor', '0');
  if (f === 'pull') h += box('sh', 'Height', "1'-0\"");
  else { const k = SECTIONS[f][S.opt['ssec' + f]] ? S.opt['ssec' + f] : 'rect', [, w, y] = SECTIONS[f][k]; h += `<label>Section ${pick('ssec' + f, Object.entries(SECTIONS[f]).map(([x, a]) => [x, a[0]]), k)}</label>${box('sw', f === 'turn' ? 'Radius' : 'Width', ft(w))}${box('sh', 'Height', ft(y))}` + (f === 'sweep' ? `<label>Stands ${pick('sside', [['', 'Right of the line'], ['mid', 'On the line'], ['left', 'Left of the line']], S.opt.sside)}</label>` : ''); }
  return h + box('sz', 'Foot above floor', '0');
}
function shapeBarSet(o) {      // a choice in the bar changed; a new section starts at its usual size
  if (o === 'type') { S.spot = null; S.draft = []; if (onSite()) ['sh', 'sz', 'slie'].forEach(k => delete S.opt[k]); } if (siteBarSet(o)) return true;
  if (o === 'sform' || o.startsWith('ssec')) { delete S.opt.sw; delete S.opt.sh; if (o === 'sform') S.draft = []; }
  if (['sw', 'sh', 'sz'].includes(o)) { const n = feet(S.opt[o] || ''); if (Number.isNaN(n) || o !== 'sz' && n != null && !(n > 0)) { delete S.opt[o]; toast('Type a size such as 2\'6 or 8".', true); } }
  if (!/^s(form|sec|w$|h$|z$|side|rail)/.test(o)) return false; options(); draw(); return true;
}
const SHAPE_HINT = { pull: 'Click the corners and close on the first one.', sweep: 'Click along the path. Enter ends it, or close it on the first point.', turn: 'Click where the center goes.', ramp: 'Click the foot of the ramp, then its top. With no rise typed it climbs 1 in 12, up to 30 in. A typed rise over 30 in is made in runs with level landings between them.' };
const shapeOpt = () => { if (onSite()) return padOpt(); const z = zNow('sz'); return { kind: 'shape', type: typeOf('shape'), level: S.level, form: formNow(), ...(z ? { z } : {}), ...(formNow() === 'pull' ? { h: zNow('sh') > 0 ? zNow('sh') : 1 } : { prof: sectionNow() }) }; };
function shapeAdd(x) { if (groundNow()) { const z = zNow('sz'); x = { kind: 'shape', type: typeOf('shape'), level: S.level, form: 'ground', poly: x.poly, edge: x.poly.map(() => r3(gzNow())), ...(z ? { z } : {}) }; return change(m => { S.sel = new Set([add(m, x).id]); }), S.pick.shape = 'Z-PAD', options(), side(), toast('The ground is in. Type each corner\'s height on the right, or add spot heights inside it. The next shape you draw is a pad on it.'); } change(m => { S.sel = new Set([add(m, { ...shapeOpt(), ...x }).id]); }); side(); }
function shapeClick(p) {
  if (S.spot) return siteSpot(p);
  const d = S.draft, f = formNow(); if (f === 'turn') return shapeAdd({ p });
  if (f === 'ramp') { if (!d.length) return void d.push(p); S.draft = []; return rampAdd(d[0], p); }
  if (d.length > 2 && D(p, d[0]) < .05) return shapeEnd(f === 'sweep'); if (!d.length || D(p, d[d.length - 1]) > .05) d.push(p);
}
function shapeEnd(loop) { const d = S.draft, f = formNow(); S.draft = []; S.typed = ''; if (f === 'ramp') return draw(); if (f === 'pull' ? d.length > 2 : d.length > 1) shapeAdd(f === 'pull' ? { poly: d } : { path: d, ...(loop ? { loop: true } : {}) }); draw(); }
function shapeGhost(p) {      // on the plan while it is drawn
  const f = formNow(); if (f === 'turn') { const [a, b] = spanOf(sectionNow(), 0), q = X(p); for (const r of [a, b]) if (r > .01) { g.beginPath(); g.arc(...q, r * V.s, 0, 7); g.stroke(); } return; }
  const pts = [...S.draft, p]; if (pts.length < 2) return;
  if (f === 'ramp') { if (D(pts[0], p) < .5) return; const R = rampOf(pts[0], p); g.beginPath(); path(R.poly); g.stroke(); g.globalAlpha = .14; g.fillStyle = P.sel; g.fill(); g.globalAlpha = 1; return; }
  g.beginPath(); path(pts, false); g.stroke(); g.globalAlpha = .14; g.fillStyle = P.sel;
  if (f === 'pull') { g.beginPath(); path(pts); g.fill(); } else { const [a, b] = spanOf(sectionNow(), 0); pts.forEach((q, i) => { if (!i) return; const o = pts[i - 1], L = D(o, q); if (L < .01) return; const n = [(q[1] - o[1]) / L, -(q[0] - o[0]) / L]; g.beginPath(); path([[o, a], [q, a], [q, b], [o, b]].map(([c, u]) => [c[0] + n[0] * u, c[1] + n[1] * u])); g.fill(); }); }
  g.globalAlpha = 1;
}
function shapeGhost3(m, d, Z, { run, solid }) {
  const f = formNow(), z = Z + (zNow('sz') || 0); if (f === 'ramp') { if (d.length && D(d[0], m.p) > .5) { const R = rampOf(d[0], m.p); run(R.poly, z, 1); run([R.poly[1], R.poly[2]], z + R.rise); } return; }
  if (f === 'pull') { const Q = [...d, m.p], h = zNow('sh') > 0 ? zNow('sh') : 1; if (Q.length > 2) { run(Q, z, 1); run(Q, z + h, 1); } else run(Q, z); return; }
  const P = sectionNow(), [a, b] = spanOf(P, 0), [lo, hi] = spanOf(P, 1); if (f === 'turn') return solid(Array.from({ length: 24 }, (_, i) => [m.p[0] + b * Math.cos(i * Math.PI / 12), m.p[1] + b * Math.sin(i * Math.PI / 12)]), z + lo, z + hi);
  [...d, m.p].forEach((q, i, A) => { if (!i) return; const o = A[i - 1], L = D(o, q); if (L < .02) return; const n = [(q[1] - o[1]) / L, -(q[0] - o[0]) / L]; solid([[o, a], [q, a], [q, b], [o, b]].map(([c, u]) => [c[0] + n[0] * u, c[1] + n[1] * u]), z + lo, z + hi); });
}
function shapeDraw(id, r, on) {
  if (r.plan.ground) return siteDraw(id, r, on);
  const e0 = E[id], p = r.plan, t = S.T[e0.type], high = r.z[0] - lev(r.level).elev > 6.5; g.beginPath(); path(p.poly); for (const h of p.holes || []) path(h); if (r.z[0] < lev(r.level).elev + 4 && r.z[1] > lev(r.level).elev + 4 && (e0.meets || t.meets || 'cut') === 'cut') { g.fillStyle = P.paper; g.fill('evenodd'); } g.fillStyle = t.color; g.globalAlpha = high ? .12 : .45; g.fill('evenodd'); g.globalAlpha = 1; for (const [a, b] of p.lines || []) { g.moveTo(...X(a)); g.lineTo(...X(b)); }
  if (high || r.z[1] <= lev(r.level).elev + .01) g.setLineDash([5, 4]); g.strokeStyle = on ? P.sel : P.ink; g.lineWidth = on ? 2 : 1.1; g.stroke(); g.setLineDash([]);
}
const inShape = (p, pl) => pl?.poly && inside(p, pl.poly) && !(pl.holes || []).some(h => inside(p, h));
function shapeProps(e) {
  if (isGround(e)) return siteProps(e);
  if (isPad(e) && (e.form || 'pull') === 'pull') return padForm(e);
  const f = e.form || 'pull', P = e.prof, w = P && spanOf(P, 0), h = P && spanOf(P, 1), foot = row('Foot above floor', inp('s.z', ft(e.z), '0'));
  if (f === 'pull' && e.ramp && e.fall) { const q = S.sol?.els[e.id]?.q || {}; return row('Rise', inp('s.ramprise', ft(e.fall))) + foot + (q.run ? row('Slope', `<span>1 in ${num(q.run / q.rise, 1)} over ${ft(q.run)}, ${ft(q.across)} wide</span>`) : ''); }
  if (f === 'pull') return row('Height', inp('s.h', ft(e.h))) + foot + (e.fall || isPad(e) ? '' : row('Each side leans in', inp('s.taper', ft(e.taper), 'straight up'))) + (e.taper ? '' : row('Top falls by', inp('s.fall', ft(e.fall), 'level')) + (e.fall ? row('Falls toward', `<select data-p="s.dir">${[...new Set([0, 90, 180, 270, ((e.dir || 0) % 360 + 360) % 360])].map(a => `<option value="${a}"${a === ((e.dir || 0) % 360 + 360) % 360 ? ' selected' : ''}>${{ 0: 'Right', 90: 'Up on the plan', 180: 'Left', 270: 'Down on the plan' }[a] || num(a, 1) + '°'}</option>`).join('')}</select>`) : '')) + (e.holes?.length ? row('Openings', `<span>${e.holes.length} <button class="lnk" data-a="noholes">Remove all</button></span>`) : '');
  return row(f === 'turn' ? 'Radius' : 'Section width', inp('s.pw', ft(f === 'turn' ? w[1] : w[1] - w[0]))) + row('Section height', inp('s.ph', ft(h[1] - h[0]))) + foot + (f === 'sweep' ? (e.path.length > 2 ? row('Ends', `<select data-p="s.loop"><option value="">Open</option><option value="1"${e.loop ? ' selected' : ''}>Joined into a loop</option></select>`) : '') : row('Turns, °', inp('s.deg', e.deg ?? 360)) + (e.deg && e.deg < 360 ? row('Starts at, °', inp('s.dir', e.dir ?? 0)) : ''))
    + `<div class="btns"><button class="sh-btn sm" data-a="section">Edit section</button>${f === 'sweep' ? '<button class="sh-btn sm" data-a="swapside">Other side of the line</button>' : ''}</div>`;
}
const meetRow = e => { const d = S.T[e.type]?.meets || 'cut', L = S.lib.meets; return row('Meets other objects', `<select data-p="s.meets"><option value="">${esc(L[d])}, as its type</option>${Object.entries(L).filter(([k]) => k !== d || e.meets === d).map(([k, n]) => `<option value="${k}"${e.meets === k ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select>`); };
function shapeField(e, k, v) {
  if (k.startsWith('gh:')) return siteField(e, k, v);
  if (k === 'curb') return change(() => { if (v) e.curb = v; else delete e.curb; });
  if (k === 'lies') return change(() => { if (v) { e.lies = true; delete e.taper; delete e.fall; } else delete e.lies; });
  if (k === 'grow') { const d = feet(v); if (!d) { if (v) toast('Type a length such as 6 or 2\'6.', true); return side(); } const poly = sideOut(e.poly, d); if (d < 0 && spread(poly) >= spread(e.poly)) return toast('The pad is too small for that.', true); return change(() => { e.poly = poly; }); }
  if (k === 'meets') return change(() => { if (v) e.meets = v; else delete e.meets; });
  if (k === 'ramprise') { const n = feet(v); if (!(n > 0)) { toast('Type a rise such as 2\'6 or 8".', true); return side(); } const z = e.z || 0, was = e.fall; return change(m => { e.h = r4(e.h - e.fall + n); e.fall = n; for (const x of m.els) if (x.kind === 'railing' && x.level === e.level && x.rise?.length === 2 && Math.abs(x.rise[1] - z - was) < .01 && x.path.every(p => e.poly.some(q => D(p, q) < .01))) x.rise = [x.rise[0], r4(z + n)]; }); }
  const deg = ['dir', 'deg'].includes(k), n = k === 'loop' ? 0 : deg ? (v === '' ? null : Number(v)) : feet(v); if (Number.isNaN(n)) { toast(deg ? 'Type an angle, such as 90.' : 'Type a size such as 2\'6 or 8".', true); return side(); }
  if (['h', 'pw', 'ph'].includes(k) && !(n > 0)) { toast('That has to be more than zero.', true); return side(); } if (k === 'deg' && n != null && !(n >= 1 && n <= 360)) { toast('Type an angle from 1 to 360.', true); return side(); }
  if (k === 'fall' && n > e.h + 1e-6) { toast(`The top can fall by ${ft(e.h)} at most, its height.`, true); return side(); }
  change(() => { if (k === 'loop') { if (v) e.loop = true; else delete e.loop; } else if (k === 'pw' || k === 'ph') { const i = k === 'pw' ? 0 : 1, [a, b] = spanOf(e.prof, i), z = e.form === 'turn' && !i ? 0 : a, s = n / (b - z); e.prof = e.prof.map(p => { const q = [...p]; q[i] = r4(z + (p[i] - z) * s); return q; }); } else if (n) e[k] = n; else delete e[k]; if (k === 'h' && e.fall > n) e.fall = n; });
}
function flipSection(e) { e.prof = e.prof.map(p => [r4(-p[0]), p[1]]).reverse(); }      // to the other side of its path
function sectionEditor(e) {
  let P = clone(e.prof); const turn = e.form === 'turn', nm = turn ? 'From center' : 'Across';
  const pic = () => { const [a, b] = spanOf(P, 0), [c, d] = spanOf(P, 1), x0 = Math.min(a, 0), x1 = Math.max(b, 0), y0 = Math.min(c, 0), y1 = Math.max(d, 0), s = Math.min(230 / (x1 - x0 || 1), 176 / (y1 - y0 || 1)), q = p => [20 + (p[0] - x0) * s, 200 - (p[1] - y0) * s]; return `<svg viewBox="0 0 270 220" width="270" height="220" role="img" aria-label="The section"><path d="M${q([0, 0])[0]} 4V216" stroke="currentColor" stroke-opacity=".35" stroke-dasharray="4 3"/><path d="M4 ${q([0, 0])[1]}H266" stroke="currentColor" stroke-opacity=".35" stroke-dasharray="4 3"/><path d="M${P.map(p => q(p).map(v => num(v, 1).replace(/,/g, '')).join(' ')).join('L')}Z" fill="#2563EB" fill-opacity=".18" stroke="#2563EB" stroke-width="1.6"/>${P.length < 16 ? P.map((p, i) => `<text x="${q(p)[0] + 5}" y="${q(p)[1] - 4}" font-size="11" fill="currentColor">${i + 1}</text>`).join('') : ''}</svg>`; };
  const read = () => { let ok = true; const Q = P.map((p, i) => [0, 1].map(j => { const x = $(`[data-sp="${i}:${j}"]`), n = feet(x.value.replace(/^-/, '')), v = n == null ? 0 : (x.value.trim().startsWith('-') ? -1 : 1) * n; if (Number.isNaN(v)) ok = false; return v; })); if (ok) P = Q; else toast('Type sizes such as 1\'6 or 4".', true); return ok; };
  const sgn = v => (v < -1e-6 ? '-' : '') + (ft(Math.abs(v)) || "0'-0\"");
  const go = () => {
    dialog(`<h2>Section</h2><p>${turn ? 'The dashed line up the middle is the center it turns around.' : 'The dashed line up the middle is the path, seen from its start. Points to the right of it have a plus, to the left a minus.'} Give the corners in order.</p><div style="display:flex;gap:18px;flex-wrap:wrap;align-items:flex-start"><div id="spic">${pic()}</div><div style="max-height:300px;overflow:auto"><table><thead><tr><th></th><th>${nm}</th><th>Up</th><th></th></tr></thead><tbody>${P.map((p, i) => `<tr><td>${i + 1}</td>${[0, 1].map(j => `<td><input type="text" data-sp="${i}:${j}" aria-label="Corner ${i + 1}, ${j ? 'up' : nm.toLowerCase()}" value="${esc(sgn(p[j]))}" style="width:92px"></td>`).join('')}<td><button class="x" data-sx="${i}" aria-label="Remove corner ${i + 1}">×</button></td></tr>`).join('')}</tbody></table><button class="lnk" id="sadd">Add a corner</button></div></div><div class="ft"><button class="sh-btn" data-x>Cancel</button><button class="sh-btn primary" id="sok">Use this section</button></div>`);
    $$('#dlg [data-sp]').forEach(x => { x.onchange = () => { if (read()) $('#spic').innerHTML = pic(); }; }); $$('#dlg [data-sx]').forEach(x => { x.onclick = () => { if (!read()) return; if (P.length < 4) return toast('A section needs three corners.', true); P.splice(+x.dataset.sx, 1); go(); }; });
    $('#sadd').onclick = () => { if (!read()) return; const a = P[P.length - 1], b = P[0]; P.push([r4((a[0] + b[0]) / 2), r4((a[1] + b[1]) / 2)]); go(); };
    $('#sok').onclick = () => { if (!read()) return; const why = badSection(P, turn); if (why) return toast(why, true); $('#dlg').close(); change(() => { e.prof = P.map(p => p.map(r4)); }); };
  }; go();
}
function badSection(P, turn) {
  if (turn && P.some(p => p[0] < 0)) return 'A section that is turned has to stay on one side of its center.'; let A = 0; const n = P.length; P.forEach((p, i) => { const q = P[(i + 1) % n]; A += p[0] * q[1] - q[0] * p[1]; }); if (Math.abs(A) < 1e-4) return 'This section has no area.';
  for (let i = 0; i < n; i++) for (let j = i + 2; j < n; j++) if ((i || j < n - 1) && cross(P[i], P[i + 1], P[j], P[(j + 1) % n])) return 'The sides of this section cross each other. Give the corners in order around it.'; return '';
}
