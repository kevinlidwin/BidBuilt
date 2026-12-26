/* Revisions (app/bimrevs.py): the list of what changed after the sheets first went out, kept in model.revs, and the clouds drawn
   round the changes on a plan, kept in model.clouds. Every sheet prints the newest revisions in its title strip; a plan prints
   its clouds, each with its revision's number in a triangle. Loaded before app.js, which owns the model and helpers. */
'use strict';
const revId = () => 'r' + Date.now().toString(36) + Math.floor(Math.random() * 1296).toString(36);
const revToday = () => new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
const revNo = id => (S.model.revs || []).findIndex(r => r.id === id) + 1;
function revList() {      // on the right, with nothing selected
  const a = S.model.revs || [], n = id => (S.model.clouds || []).filter(c => c.rev === id).length;
  return `<section><h3>Revisions <button data-a="revnew">Add</button></h3>${a.map((r, i) => `<div class="rf" style="display:flex;gap:4px;align-items:center"><b style="min-width:16px">${i + 1}</b><input type="text" data-rv="date" data-i="${esc(r.id)}" value="${esc(r.date)}" placeholder="Date" style="width:92px" aria-label="Date of revision ${i + 1}"><input type="text" data-rv="name" data-i="${esc(r.id)}" value="${esc(r.name)}" style="flex:1;min-width:0" aria-label="What changed in revision ${i + 1}"><button class="x" data-a="revdel" data-i="${esc(r.id)}" aria-label="Delete revision ${i + 1}" title="${n(r.id) ? `Delete it and its ${n(r.id)} cloud${n(r.id) === 1 ? '' : 's'}` : 'Delete'}">×</button></div>`).join('')
    || '<p>When the drawings change after they went out, add a revision here. Every sheet then prints the list, and Revision cloud, under On the plan, marks what changed.</p>'}${a.length ? `<p class="note">${num((S.model.clouds || []).length)} cloud${(S.model.clouds || []).length === 1 ? '' : 's'} on the plans. The sheets print the newest three revisions.</p>` : ''}</section>`;
}
function revAdd() { const id = revId(); change(m => { (m.revs ||= []).push({ id, name: `Revision ${m.revs.length + 1}`, date: revToday() }); }); S.opt.rev = id; return id; }
const revActs = {
  revnew: () => { if ((S.model.revs || []).length >= 30) return toast('A model keeps 30 revisions.', true); revAdd(); side(); const x = [...document.querySelectorAll('#side [data-rv="name"]')].pop(); if (x) { x.focus(); x.select(); } },
  revdel: d => { change(m => { m.revs = (m.revs || []).filter(r => r.id !== d.i); m.clouds = (m.clouds || []).filter(c => c.rev !== d.i); if (!m.revs.length) delete m.revs; if (!m.clouds.length) delete m.clouds; }); side(); draw(); },
};
function revField(ev) {      // a date or a description typed on the right
  const d = ev.target.dataset; if (!d.rv) return false; const v = ev.target.value.trim();
  change(m => { const r = (m.revs || []).find(x => x.id === d.i); if (!r) return; if (d.rv === 'name') r.name = v || `Revision ${revNo(r.id)}`; else r.date = v; }); return true;
}
// the tool: two corners make a cloud for the revision chosen in the bar; a click on a cloud takes it away
const revNow = () => (S.model.revs || []).some(r => r.id === S.opt.rev) ? S.opt.rev : (S.model.revs || []).slice(-1)[0]?.id;
function revBar() {
  const a = S.model.revs || [], now = revNow();
  return (a.length ? `<label>Revision <select data-o="rev">${a.map((r, i) => `<option value="${esc(r.id)}"${r.id === now ? ' selected' : ''}>${i + 1}. ${esc(r.name)}</option>`).join('')}</select></label>` : '') + '<button class="sh-btn sm" data-o="revnew">New revision</button>';
}
function revBarSet(o) { if (o === 'revnew') { revAdd(); options(); side(); return true; } if (o === 'rev') { options(); return true; } return false; }
const revHit = p => [...(S.model.clouds || [])].reverse().find(c => c.level === S.level && p[0] > c.a[0] - 8 / V.s && p[0] < c.b[0] + 8 / V.s && p[1] > c.a[1] - 8 / V.s && p[1] < c.b[1] + 8 / V.s && (Math.min(p[0] - c.a[0], c.b[0] - p[0], p[1] - c.a[1], c.b[1] - p[1]) < 8 / V.s));
function revClick(p) {
  const d = S.draft[0];
  if (!d) { const c = revHit(p); if (c) { change(m => { m.clouds = m.clouds.filter(x => x.id !== c.id); if (!m.clouds.length) delete m.clouds; }); toast('That cloud is gone.'); return draw(); } S.draft = [p]; return draw(); }
  const a = [Math.min(d[0], p[0]), Math.min(d[1], p[1])].map(r3), b = [Math.max(d[0], p[0]), Math.max(d[1], p[1])].map(r3); if (b[0] - a[0] < .5 || b[1] - a[1] < .5) return toast('Click a corner farther away.', true);
  S.draft = []; const rev = revNow() || revAdd(); change(m => { (m.clouds ||= []).push({ id: revId(), level: S.level, a, b, rev }); }); options(); draw();
}
function revCloud(a, b, no, col) {      // on the plan, in feet
  const [x0, y1] = X(a), [x1, y0] = X(b), r = 7, c = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]; if (x1 - x0 < 4 || y1 - y0 < 4) return;
  g.setLineDash([]); g.strokeStyle = col; g.lineWidth = 1.4; g.beginPath();
  for (let i = 0; i < 4; i++) { const p = c[i], q = c[(i + 1) % 4], L = Math.hypot(q[0] - p[0], q[1] - p[1]), n = Math.max(1, Math.round(L / (2 * r))), h = L / n / 2, an = Math.atan2(q[1] - p[1], q[0] - p[0]); for (let j = 0; j < n; j++) { const m = [p[0] + (q[0] - p[0]) / L * h * (2 * j + 1), p[1] + (q[1] - p[1]) / L * h * (2 * j + 1)]; g.moveTo(m[0] - Math.cos(an) * h, m[1] - Math.sin(an) * h); g.arc(m[0], m[1], h, an + Math.PI, an, false); } }
  g.stroke(); if (!no) return;
  const s = 9, cx = x1 + s * .9, cy = y0 - s * .9; g.beginPath(); g.moveTo(cx, cy - s); g.lineTo(cx + s * .95, cy + s * .62); g.lineTo(cx - s * .95, cy + s * .62); g.closePath(); g.fillStyle = P.paper; g.fill(); g.lineWidth = 1.1; g.stroke(); text(String(no), [cx, cy + 1], 10, col, { b: 1, halo: false });
}
function revPaint() { for (const c of S.model.clouds || []) if (c.level === S.level) revCloud(c.a, c.b, revNo(c.rev), P.ink); }
function revGhost(d, p) { if (d) revCloud([Math.min(d[0], p[0]), Math.min(d[1], p[1])], [Math.max(d[0], p[0]), Math.max(d[1], p[1])], 0, P.sel); }
