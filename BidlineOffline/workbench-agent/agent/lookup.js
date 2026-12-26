'use strict';
/* Questions to Bidline's knowledge library, for the agent server.
 * Bidline writes its library to library_notes.json in its data folder (app/lookup.py, export). This file ranks and quotes
 * it the way app/lookup.py does; tests/test_lookup.py asks both the same questions and compares the answers.
 */
const fs = require('fs'), path = require('path');
const TOKEN = /[A-Za-z][A-Za-z'’]*[A-Za-z]|[A-Za-z]\d+[A-Za-z\d]*|\d+(?:[.,]\d+)*(?:'?-?\d*"?)?|[A-Za-z]/g;
const SUFFIXES = ['ations', 'ation', 'ments', 'ment', 'ings', 'ing', 'ions', 'ion', 'ed'];
const SAME = {'curing': 'cure', 'cured': 'cure', 'tiling': 'tile', 'tiled': 'tile', 'wiring': 'wire', 'wired': 'wire', 'piping': 'pipe', 'framing': 'frame', 'framed': 'frame', 'glazed': 'glazing', 'glaze': 'glazing', 'grading': 'grade', 'graded': 'grade', 'paved': 'paving', 'pave': 'paving', 'punched': 'punched', 'footing': 'footing', 'footings': 'footing', 'thickness': 'thick'};      // docqa.SAME
const words = (t) => String(t || '').match(TOKEN) || [];
const r6 = (v) => Math.round(v * 1e6) / 1e6;

/** docqa._stem */
function stem(w) {
  w = w.toLowerCase().replace(/^['’.,;:()[\]{}"]+|['’.,;:()[\]{}"]+$/g, '');
  if (/['’]s$/.test(w)) w = w.slice(0, -2);
  if (!w) return '';
  if (Object.prototype.hasOwnProperty.call(SAME, w)) return SAME[w];
  if (/^[\d.,/'-]+$/.test(w)) return w.replace(/,/g, '');
  if (w.length > 4 && w.endsWith('ies')) w = w.slice(0, -3) + 'y';
  else if (w.length > 4 && /(?:s|x|z|ch|sh)es$/.test(w)) w = w.slice(0, -2);
  else if (w.length > 3 && w.endsWith('s') && !w.endsWith('ss')) w = w.slice(0, -1);
  for (const suf of SUFFIXES) if (w.length > suf.length + 3 && w.endsWith(suf)) {
    w = suf === 'ed' && 'cgsuvz'.includes(w[w.length - 3]) ? w.slice(0, -1) : w.slice(0, -suf.length); break;
  }
  return w.slice(0, 7);
}

class Library {
  constructor(data) { this.ix = data; this.stop = new Set(data.stop); this.aside = new Set(data.aside); this.syn = new Map(Object.entries(data.syn)); this.post = new Map(Object.entries(data.post)); }
  tokens(text) { return words(text).map(stem).filter((t) => t && !this.stop.has(t)); }
  idf(t) { const n = this.ix.notes.length, df = (this.post.get(t) || []).length / 2; return Math.log(1 + (n - df + 0.5) / (df + 0.5)); }
  terms(q) {
    const own = [], also = new Map();
    for (const w of words(q)) {
      const st = stem(w); if (!st || this.stop.has(st)) continue;
      if (!own.includes(st)) own.push(st);
      for (const s of [...(this.syn.get(w.toLowerCase()) || []), ...(this.syn.get(st) || [])]) for (const t of this.tokens(s)) if (!also.has(t)) also.set(t, st);
    }
    let asked = own.filter((t) => !this.aside.has(t));
    for (const [t, of] of also) if (this.aside.has(of) && !asked.includes(t) && own[0] !== of) asked.push(t);
    if (!asked.length) asked = own;
    return { asked, also: new Map([...also].filter(([t, of]) => !asked.includes(t) && asked.includes(of))) };
  }
  /** lookup._kind: the kind of answer a question for a quantity, a size or a time wants */
  kind(q) {
    for (const [name, asks, says, ids, named] of this.ix.kinds) if (new RegExp(asks, 'i').test(q)) return { says: new RegExp(says, 'i'), ids: ids ? new RegExp(ids) : null, thing: name !== 'time', named: named ? new RegExp(named, 'i') : null };
    return null;
  }
  /** lookup._head: what is measured, and the words that only narrow it */
  head(q, asked) {
    const seq = words(q).map(stem);
    if (/\bhow many\b/i.test(q)) return [seq.find((t) => asked.includes(t)), new Set()];
    let n = -1; seq.forEach((t, i) => { if (asked.includes(t) && !/^\d/.test(t)) n = i; });
    if (n < 0) return [undefined, new Set()];
    let j = n; while (j && asked.includes(seq[j - 1])) j--;
    return [seq[n], new Set(n - j > 1 ? seq.slice(j, n).filter((t) => t !== seq[n]) : [])];
  }
  read(note, weight, also, pairs, kind) {
    const whole = [...weight.values()].reduce((a, b) => a + b, 0) || 1, W = (t) => weight.get(t) || 0;
    const both = pairs.map((p) => 0.25 * (W(p[0]) + W(p[1])));
    const holds = (toks) => { let s = 0; pairs.forEach((p, k) => { if (toks.some((t, i) => t === p[0] && toks[i + 1] === p[1])) s += both[k]; }); return s; };
    const title = this.tokens(note.title + ' . ' + note.about), titled = new Set(title), got = [], seen = [], gives = [];
    note.said.forEach((text, n) => {
      const toks = this.tokens(text), have = new Set(toks), hit = new Map();
      for (const t of weight.keys()) if (have.has(t)) hit.set(t, 1);
      for (const [t, of] of also) if (have.has(t) && weight.has(of)) hit.set(of, Math.max(hit.get(of) || 0, 0.7));
      seen.push(hit); gives.push(!!(kind && kind.says.test(text)));
      let w = 0; for (const [t, v] of hit) w += W(t) * v;
      if (w) got.push([Math.round((w + holds(toks) + (gives[n] ? 0.35 * whole : 0)) / whole * 1e4) / 1e4, n]);
    });
    let best = 0, fit = kind ? 0 : 1;
    seen.forEach((hit, n) => {
      const near = new Map(hit);
      for (const [t, v] of seen[n + 1] || []) near.set(t, Math.max(near.get(t) || 0, v));
      if (hit.size) for (const t of weight.keys()) if (titled.has(t)) near.set(t, Math.max(near.get(t) || 0, 0.85));
      let s = 0; for (const [t, v] of near) s += W(t) * v;
      best = Math.max(best, s / whole);
      if (kind && hit.size && (gives[n] || gives[n + 1])) fit = Math.max(fit, s / whole * (gives[n] ? 1 : 0.7));
    });
    let inTitle = 0; for (const [t, w] of weight) if (titled.has(t)) inTitle += w;
    inTitle /= whole;
    if (kind && (kind.says.test(note.title) || (kind.named && note.formula && kind.named.test(note.title)))) fit = Math.max(fit, 0.9 * inTitle);
    if (kind && kind.ids) fit = kind.ids.test(note.id) ? 0.7 * fit + 0.3 * Math.max(inTitle, note.formula ? best : 0) : fit * (inTitle >= 0.5 ? 0.65 : 0.3);
    const close = holds(title) / whole + title.filter((t) => weight.has(t)).length / Math.max(3, title.length);
    got.sort((a, b) => b[0] - a[0] || a[1] - b[1]);
    const top = got.length ? got[0][0] : 0;
    return { keep: got.slice(0, 3).filter((g) => g[0] >= 0.6 * top).map((g) => g[1]).sort((a, b) => a - b), best, inTitle, close, top, fit };
  }
  rank(q, k = 5) {
    const { asked, also } = this.terms(q); if (!asked.length) return [];
    const weight = new Map(asked.map((t) => [t, this.idf(t) * (/^\d/.test(t) ? 0.4 : 1)])), kind = this.kind(q), seq = this.tokens(q), pairs = [], by = new Map(), score = new Map();
    if (kind && kind.thing) { const [head, narrows] = this.head(q, asked); for (const t of asked) weight.set(t, weight.get(t) * (t === head ? 1.5 : narrows.has(t) ? 0.15 : 1)); }
    seq.forEach((a, i) => { const b = seq[i + 1]; if (b && a !== b && (asked.includes(a) || asked.includes(b)) && !pairs.some((p) => p[0] === a && p[1] === b)) pairs.push([a, b]); });
    for (const t of [...asked, ...also.keys()]) {
      const idf = weight.has(t) ? weight.get(t) : this.idf(t) * 0.45, p = this.post.get(t) || [], of = also.get(t) || t;
      if (!by.has(of)) by.set(of, new Map());
      const add = by.get(of);
      for (let j = 0; j < p.length; j += 2) { const i = p[j], f = p[j + 1]; add.set(i, Math.max(add.get(i) || 0, idf * f * 2.2 / (f + 1.2 * (0.4 + 0.6 * this.ix.size[i] / this.ix.mean)))); }
    }
    for (const add of by.values()) for (const [i, v] of add) score.set(i, (score.get(i) || 0) + v);
    return [...score].sort((a, b) => r6(b[1]) - r6(a[1]) || a[0] - b[0]).slice(0, 160).map(([i, s]) => {
      const r = this.read(this.ix.notes[i], weight, also, pairs, kind), cover = Math.max(r.best, r.inTitle);
      return { i, score: Math.round(s * (0.25 + 0.75 * cover) * (0.6 + 0.4 * Math.min(1, Math.max(r.top, r.inTitle))) * (1 + 0.5 * r.inTitle + r.close + 0.5 * Math.max(0, r.top - 1)) * (0.4 + 0.6 * r.fit) * 1e5) / 1e5, fit: r.fit, named: r.inTitle, cover: Math.round(cover * 1e4) / 1e4, keep: r.keep };
    }).sort((a, b) => b.score - a.score || a.i - b.i).slice(0, k);
  }
  notesFor(q, k = 4, floor = 0.77) {
    const out = [];
    for (const h of this.rank(q, k)) {
      if (h.cover < floor || (h.fit < 0.35 && (out.length || h.named < 0.95)) || (out.length && h.score < 0.55 * out[0].score)) continue;
      const n = this.ix.notes[h.i];
      out.push(Object.assign({}, n, { said: undefined, text: h.keep.length ? h.keep.map((j) => n.said[j]) : n.said.slice(0, 2), score: h.score, cover: h.cover }));
    }
    return out;
  }
  abbreviations(q) {
    const out = [];
    for (const w of q.match(/\b[A-Z](?:[A-Z0-9&/]|\.(?=[A-Z])){1,6}\b/g) || []) {
      const key = w.replace(/[\s.]/g, ''), m = Object.prototype.hasOwnProperty.call(this.ix.abbr, key) ? this.ix.abbr[key] : null;
      if (m && !out.some((x) => x.abbr === w)) out.push({ abbr: w, meanings: m });
    }
    return out.slice(0, 4);
  }
  ask(q, k = 4) {
    q = String(q || '').replace(/\s+/g, ' ').trim().slice(0, 400);
    if (q.length < 3) throw new Error('Type a question for the library.');
    const own = new RegExp(this.ix.about_job, 'i').test(q), abbr = own ? [] : this.abbreviations(q);
    let notes = own ? [] : this.notesFor(q, k);
    if (abbr.length && /\b(?:mean|means|stand|stands|abbreviat\w*)\b/i.test(q)) notes = notes.filter((n) => abbr.some((a) => n.title.split(/[^A-Za-z0-9&/.]+/).includes(a.abbr)));
    const found = !!(notes.length || abbr.length);
    return { q, found, answer: found ? this.ix.governs : own ? this.ix.own : this.ix.nothing, notes, abbr };
  }
}

let kept = null;
/** The library beside a Bidline project folder (<data folder>/projects/<id>), read again when Bidline has written it anew. */
function open(projectDir) {
  const file = process.env.BIDLINE_LIBRARY || path.join(projectDir, '..', '..', 'library_notes.json');
  let m; try { m = fs.statSync(file).mtimeMs; } catch (e) { return null; }
  if (!kept || kept.file !== file || kept.m !== m) { const d = JSON.parse(fs.readFileSync(file, 'utf8')); if (d.v !== 2) return null; kept = { file, m, lib: new Library(d) }; }
  return kept.lib;
}
module.exports = { open, Library };
if (require.main === module) {      // node lookup.js <library_notes.json>: questions in as a JSON list, answers out
  const lib = new Library(JSON.parse(fs.readFileSync(process.argv[2], 'utf8')));
  process.stdout.write(JSON.stringify(JSON.parse(fs.readFileSync(0, 'utf8')).map((q) => lib.ask(q))));
}
