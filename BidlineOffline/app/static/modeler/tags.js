/* Tags of doors, windows and rooms on the plans, sections and elevations of the building modeler. model.tags says what is tagged;
   where each tag stands is worked out here for the screen as app/bimtags.py does for the page: keep the two alike.
   Loaded before app.js, which owns the model, the tools and every helper used here. */
'use strict';
const TAG = { key: null, sol: null, list: [] };
const TAGGED = ['door', 'window', 'room'], tagId = i => i?.startsWith('tag:') ? i.slice(4) : null, tagSet = () => S.model.tags || {};
const tagWords = (k, how, q, name) => k === 'room' ? [name, `${num(q.area)} SF`, ...(how === 'full' && q.height ? [`Ceiling ${ft(q.height)}`] : [])] : how === 'size' ? [`${ft(q.width)} x ${ft(q.height)}`] : [];

// ---------------------------------------------------------------- where the tags stand
const over = (a, b) => { const w = Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0] - a[2], b[0] - b[2]), h = Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1] - a[3], b[1] - b[3]); return w > 0 && h > 0 ? w * h : 0; };      // boxes: middle, half sizes
const boxOf = pts => { const x = pts.map(p => p[0]), y = pts.map(p => p[1]), a = Math.min(...x), b = Math.max(...x), c = Math.min(...y), d = Math.max(...y); return [(a + b) / 2, (c + d) / 2, (b - a) / 2, (d - c) / 2]; };
function onWalls(b, walls) { let n = 0; const near = walls.filter(w => over(b, w[0])); if (near.length) for (const i of [-1, -.5, 0, .5, 1]) for (const j of [-1, 0, 1]) if (near.some(w => inside([b[0] + i * b[2], b[1] + j * b[3]], w[1]))) n++; return n / 15; }
function tagSpots(t, w, h, gap) {      // where a tag may stand, the best place first
  if (t.poly) { const [x, y, a, b] = boxOf(t.poly), c = []; for (let i = -4; i < 5; i++) for (let j = -4; j < 5; j++) { const q = [x + a * i / 5, y + b * j / 5]; if (inside(q, t.poly)) c.push(q); } return [t.p, ...c.sort((q, r) => D(q, t.p) - D(r, t.p))]; }
  const [x, y] = t.c, [ux, uy] = t.u, nx = uy, ny = -ux, out = Math.abs(nx) * w / 2 + Math.abs(ny) * h / 2, along = Math.abs(ux) * w / 2 + Math.abs(uy) * h / 2, near = t.ht + gap + out, side = t.hw + gap + along;
  const at = (s, d, m = 0) => [x + nx * s * d + ux * m, y + ny * s * d + uy * m], s = t.first, past = k => near + (k === t.swing ? t.leaf : 0), r = [at(s, past(s)), at(-s, past(-s))];
  for (const k of [s, -s]) r.push(at(k, near, side), at(k, near, -side)); for (const k of [s, -s]) r.push(at(k, past(k) + 2 * out + gap), at(k, past(k) + 4 * out + gap)); return r;
}
function layTags(tags, walls, taken, gap) {
  const W = walls.map(w => [boxOf(w), w]), full = [...taken]; for (const t of tags) if (t.fixed) { t.at = t.fixed; full.push([...t.at, t.w / 2, t.h / 2]); }
  for (const t of tags) {
    if (t.at) continue; let best = null;
    [[t.w, t.h], ...(t.small ? [t.small] : [])].some(([w, h], less) => {
      tagSpots(t, w, h, gap).some((q, i) => { const b = [...q, w / 2, h / 2]; let c = 2 * onWalls(b, W); for (const o of full) c += over(b, o) / (w * h); if (t.poly) for (const a of [-1, 1]) for (const e of [-1, 1]) if (!inside([q[0] + a * w / 2, q[1] + e * h / 2], t.poly)) c += .5; const all = c + i * .001 + less * .4; if (!best || all < best.c) best = { c: all, q, less: !!less, b }; return c < 1e-9; });
      return best.c < .3;
    });
    t.at = best.q; t.less = best.less; full.push(best.b);
  }
  return tags;
}
function tagSize(t) {
  const wide = (s, px, b) => { g.font = `${b ? 600 : 400} ${px}px "Segoe UI",system-ui,sans-serif`; return g.measureText(s).width; }, room = t.kind === 'room', fh = t.mark ? 16 : 0, fw = t.mark ? Math.max(wide(t.mark, 11, 1) + (t.kind === 'window' ? 14 : 10), 22) : 0;
  const size = more => { const nm = room && more.length ? 16 : 0, rest = more.length - (nm ? 1 : 0); return [Math.max(fw, ...more.map((s, i) => wide(s, room && !i ? 11.5 : 10, room && !i))), nm + fh + rest * 12 + (rest ? 2 : 0)]; };
  Object.assign(t, { fw, fh }); [t.w, t.h] = size(t.more); if (room) t.small = size([]);
}
function tagList() {      // the tags of the level on screen, placed for this zoom; kept until something changes
  const T = tagSet(), key = JSON.stringify([V.s, S.level, T, S.model.marks_on, S.model.cuts, [...S.hid]]); if (TAG.key === key && TAG.sol === S.sol) return TAG.list; TAG.key = key; TAG.sol = S.sol; TAG.list = []; if (!S.sol) return [];
  const s = V.s, P2 = p => [p[0] * s, -p[1] * s], off = new Set(T.off), todo = [], walls = [], taken = [], rooms = [], rs = [];
  for (const e of here()) {
    const r = S.sol.els[e.id], pl = r?.plan; if (!pl) continue; if (r.kind === 'wall') { if (pl.poly) walls.push(pl.poly.map(P2)); continue; } if (['column', 'item', 'stair', 'shape'].includes(r.kind)) { if (pl.poly) taken.push(boxOf(pl.poly.map(P2))); continue; }
    if (r.kind === 'room' && pl.poly) { const poly = pl.poly.map(P2); rooms.push(poly); if (T.room && !off.has(e.id)) rs.push({ id: e.id, kind: 'room', p: P2(e.p), poly, mark: S.sol.marks?.[e.id] || '', more: tagWords('room', T.room, r.q, (e.name || 'Room').slice(0, 28)) }); else if (s > 3.2) taken.push([P2(e.p)[0], P2(e.p)[1], (e.name || 'Room').length * 3.6, 16]); }
  }
  for (const e of here()) {
    const r = S.sol.els[e.id], pl = r?.plan; if (!e.host || !pl?.c) continue; const c = P2(pl.c), u = [pl.u[0], -pl.u[1]], hw = pl.w * s / 2, ht = pl.t * s / 2, leaf = r.kind === 'window' || !pl.leaf ? 0 : pl.w * s / pl.leaf, swing = pl.flip & 1 ? -1 : 1, n = [u[1] * swing, -u[0] * swing];
    if (leaf) taken.push([c[0] + n[0] * (ht + leaf / 2), c[1] + n[1] * (ht + leaf / 2), Math.abs(u[0]) * hw + Math.abs(n[0]) * leaf / 2, Math.abs(u[1]) * hw + Math.abs(n[1]) * leaf / 2]); if (!T[r.kind] || off.has(e.id)) continue;
    let first = leaf ? -swing : 1; if (r.kind === 'window') first = [1, -1].find(k => !rooms.some(q => inside([c[0] + u[1] * k * (ht + s), c[1] - u[0] * k * (ht + s)], q))) || 1;      // outside the building when one side is
    todo.push({ id: e.id, kind: r.kind, c, u, hw, ht, leaf, swing, first, mark: S.sol.marks?.[e.id] || '', more: s > 6 ? tagWords(r.kind, T[r.kind], r.q) : [] });
  }
  for (const c of S.model.cuts || []) for (const q of [c.a, cutWay(c).at(-1)]) taken.push([...P2(q), 14, 14]);
  for (const m of S.model.marks_on || []) if (m.level === S.level) { if (m.kind === 'note') { const b = noteBox(m), q = P2(m.p); taken.push([q[0] + b.w / 2, q[1] - b.px * .8 + b.h / 2, b.w / 2, b.h / 2]); } else if (Math.abs(m.u[0] * m.u[1]) < .02) for (const r of dimRows(m).rows) { const b = boxOf(r.map(x => P2(x[1]))), k = Math.abs(m.u[0]) > .5; taken.push([b[0], b[1], b[2] + (k ? 4 : 14), b[3] + (k ? 14 : 4)]); } }
  const all = [...todo, ...rs]; for (const t of all) { tagSize(t); const d = T.moved?.[t.id], a = t.c || t.p; if (d) t.fixed = [a[0] + d[0] * s, a[1] - d[1] * s]; } return TAG.list = layTags(all, walls, taken, 4);
}

// ---------------------------------------------------------------- drawing and finding them
function tagShape(kind, x, y, w, h) { const a = w / 2, b = h / 2; g.beginPath(); if (kind === 'window') { g.moveTo(x - a, y); g.lineTo(x - a + b, y - b); g.lineTo(x + a - b, y - b); g.lineTo(x + a, y); g.lineTo(x + a - b, y + b); g.lineTo(x - a + b, y + b); g.closePath(); } else if (kind === 'door') { g.arc(x + a - b, y, b, -Math.PI / 2, Math.PI / 2); g.arc(x - a + b, y, b, Math.PI / 2, 1.5 * Math.PI); g.closePath(); } else g.rect(x - a, y - b, w, h); }
function drawTag(t, x, y, on) {
  const [w, h] = t.less ? t.small : [t.w, t.h], more = t.less ? [] : t.more, room = t.kind === 'room', col = on ? P.sel : P.ink; let top = y - h / 2, rows = more;
  if (more.length) { g.globalAlpha = room ? .7 : .85; g.fillStyle = room ? P.room : P.paper; g.fillRect(x - w / 2 - 2, top, w + 4, h); g.globalAlpha = 1; }
  if (room && more.length) { text(more[0], [x, top + 7], 11.5, col, { b: 1, halo: false }); top += 16; rows = more.slice(1); }
  if (t.mark) { tagShape(t.kind, x, top + t.fh / 2, t.fw, t.fh); g.fillStyle = P.paper; g.fill(); g.strokeStyle = col; g.lineWidth = on ? 1.8 : 1.1; g.stroke(); text(t.mark, [x, top + t.fh / 2 + .5], 11, col, { b: 1, halo: false }); top += t.fh; }
  rows.forEach((s, i) => text(s, [x, top + 8 + i * 12], 10, on ? P.sel : P.soft, { halo: false }));
}
const tagsShow = () => S.marks && S.model.tags && S.sol && V.s > 3.2;
function planTags() {
  if (!tagsShow()) return; g.setLineDash([]);
  for (const t of tagList()) {
    const q = [t.at[0] + V.ox, t.at[1] + V.oy], a0 = t.c || t.p, a = [a0[0] + V.ox, a0[1] + V.oy], on = S.sel.has('tag:' + t.id), [w, h] = t.less ? t.small : [t.w, t.h]; if (q[0] < -200 || q[1] < -100 || q[0] > cv.clientWidth + 200 || q[1] > cv.clientHeight + 100) continue;
    if (t.poly ? !inside(t.at, t.poly) : D(q, a) > t.ht + t.leaf + w + h) { const L = D(q, a), k = Math.min(w / 2 / Math.max(1e-9, Math.abs(a[0] - q[0])), h / 2 / Math.max(1e-9, Math.abs(a[1] - q[1])), 1); if (L > 1) { g.beginPath(); g.moveTo(q[0] + (a[0] - q[0]) * k, q[1] + (a[1] - q[1]) * k); g.lineTo(...a); g.strokeStyle = on ? P.sel : P.soft; g.lineWidth = 1; g.stroke(); } }      // a line back to what it belongs to
    drawTag(t, ...q, on);
  }
}
function hitTag(p) { if (!tagsShow()) return null; const s = [p[0] * V.s, -p[1] * V.s]; for (const t of [...tagList()].reverse()) { const [w, h] = t.less ? t.small : [t.w, t.h]; if (Math.abs(s[0] - t.at[0]) < w / 2 + 2 && Math.abs(s[1] - t.at[1]) < h / 2 + 2) return 'tag:' + t.id; } return null; }
const tagged = i => !!tagId(i) && !!E[tagId(i)];
function moveTag(id, d) { const t = TAG.list.find(x => x.id === id), hold = drag?.move ? drag.base ||= {} : {}; if (!hold[id]) { if (!t) return; const a = t.c || t.p; hold[id] = [(t.at[0] - a[0]) / V.s, (a[1] - t.at[1]) / V.s]; } if (S.model.tags) (S.model.tags.moved ||= {})[id] = [r3(hold[id][0] + d[0]), r3(hold[id][1] + d[1])]; }

// ---------------------------------------------------------------- turning them on, off and back
const tagAll = () => TAGGED.every(k => tagSet()[k]) && !tagSet().off?.length;
function tagBar() {
  const T = tagSet(), sel = (k, n, o) => `<label>${n} <select data-tk="${k}"><option value="">No tag</option>${o.map(([v, s]) => `<option value="${v}"${T[k] === v ? ' selected' : ''}>${s}</option>`).join('')}</select></label>`, how = [['mark', 'Mark'], ['size', 'Mark and size']];
  return `<button class="sh-btn sm${tagAll() ? '' : ' primary'}" data-tk="all">${tagAll() ? 'Remove all tags' : 'Tag every door, window and room'}</button>${sel('door', 'Doors', how)}${sel('window', 'Windows', how)}${sel('room', 'Rooms', [['name', 'Name, number, area'], ['full', 'With ceiling height']])}`;
}
function tagKind(k, v) {
  change(m => { const T = m.tags ||= {}; if (k === 'all') { if (tagAll()) delete m.tags; else { T.door ||= 'mark'; T.window ||= 'mark'; T.room ||= 'name'; delete T.off; } } else if (v) T[k] = v; else delete T[k]; if (m.tags && !TAGGED.some(x => T[x])) delete m.tags; });
  S.marks = true; if (S.model.tags && V.s <= 3.2) toast('The tags show when you zoom in.'); options(); bar2();
}
function tagClick(p) {      // the Tags tool on one object: its tag goes, or comes back
  const id = hitTag(p)?.slice(4) || hit(p)?.replace(/^tag:/, ''), k = E[id]?.kind; if (!TAGGED.includes(k)) return toast('Click a door, a window, a room or its tag.'); if (!tagSet()[k]) return toast(`Turn on the tags of ${KN[k].toLowerCase()} above first.`);
  change(m => { const o = new Set(m.tags.off); if (o.has(id)) o.delete(id); else { o.add(id); if (m.tags.moved) delete m.tags.moved[id]; } m.tags.off = [...o]; }); options();
}
function tagProps(id) { const e = E[id], n = { door: 'door', window: 'window', room: 'room' }[e.kind]; return `<section><h3>Tag of ${n} ${esc(S.sol?.marks?.[id] || '')}</h3>${row(e.kind === 'room' ? 'Number' : 'Mark', `<input type="text" data-tm="${e.kind === 'room' ? 'number' : 'mark'}" value="${esc((e.kind === 'room' ? e.number : e.mark) || '')}" placeholder="${esc(S.sol?.marks?.[id] || '')}">`)}<p style="margin-top:10px">Drag the tag to move it. It keeps its place beside the ${n}.</p><div class="btns"><button class="sh-btn sm" data-tb="own">Select the ${n}</button>${tagSet().moved?.[id] ? '<button class="sh-btn sm" data-tb="back">Place it for me</button>' : ''}<button class="sh-btn sm danger" data-a="del">Hide this tag</button></div></section>`; }
function dropTags(m, gone) { const ids = [...gone].map(tagId).filter(Boolean); if (ids.length && m.tags) { m.tags.off = [...new Set([...(m.tags.off || []), ...ids])]; for (const i of ids) if (m.tags.moved) delete m.tags.moved[i]; } }
document.querySelector('#opts').addEventListener('change', e => { const k = e.target.dataset.tk; if (k) tagKind(k, e.target.value); });
document.querySelector('#opts').addEventListener('click', e => { if (e.target.dataset.tk === 'all') tagKind('all'); });
document.querySelector('#side').addEventListener('change', e => { const k = e.target.dataset.tm, id = tagId([...S.sel][0]); if (k && E[id]) { e.stopImmediatePropagation(); const v = e.target.value.trim(); document.activeElement?.blur?.(); change(() => { if (v) E[id][k] = v.slice(0, 20); else delete E[id][k]; }); } });
document.querySelector('#side').addEventListener('click', e => { const b = e.target.dataset.tb, id = tagId([...S.sel][0]); if (!b || !id) return; if (b === 'own') { S.sel = new Set([id]); refresh(); } else change(m => { delete m.tags.moved[id]; }); });

// ---------------------------------------------------------------- on a section or elevation
function roomSpot(q, hw, hh, wide, s, taken) {      // a room's name beside the tags, not on them: the same as bimtags.beside()
  for (const dy of [0, -2, 2, -3.5, 3.5]) for (const dx of [0, .12, -.12, .24, -.24, .36, -.36]) { const x = q[0] + dx * wide, y = q[1] + dy * s; if (Math.abs(dx) * wide + hw <= wide / 2 && !taken.some(b => over([x, y, hw, hh], b))) return [x, y]; } return q;
}
function secTags() {      // the doors and windows that face the view and are not hidden, as bimtags.in_view() has them
  const boxes = [], T = tagSet(), v = VIEW.v, c = S.model.cuts.find(x => x.id === S.sec); if (!S.marks || !S.model.tags || !S.sol || !c) return; const W = D(c.a, c.b), r = [(c.b[0] - c.a[0]) / W, (c.b[1] - c.a[1]) / W], off = new Set(T.off);
  if (VIEW.longOf !== v) { VIEW.longOf = v; VIEW.long = {}; for (const [n, a, b, x, d] of v.lines) VIEW.long[n] = (VIEW.long[n] || 0) + Math.hypot(x - a, d - b); }
  v.els.forEach(([id, kind], n) => {
    const s = typeof id === 'string' && ['door', 'window'].includes(kind) && T[kind] && !off.has(id) && S.sol.els[id], pl = s?.plan; if (!pl?.c) return; const face = Math.abs(pl.u[0] * r[0] + pl.u[1] * r[1]), u = (pl.c[0] - c.a[0]) * r[0] + (pl.c[1] - c.a[1]) * r[1], w = s.q.width * face, h = s.q.height;
    if (face < .35 || u <= 0 || u >= W || (VIEW.long[n] || 0) < w + h) return; const t = { id, kind, mark: S.sol.marks?.[id] || '', more: tagWords(kind, T[kind], s.q) }; tagSize(t); if (t.w > w * Q.s * 1.6) { t.more = []; tagSize(t); } if (t.w > w * Q.s * 2) return; const q = X([u, s.z[0] + h * (kind === 'window' ? .5 : .6)]); drawTag(t, ...q, false); boxes.push([...q, t.w / 2, t.h / 2]);
  }); return boxes;
}
