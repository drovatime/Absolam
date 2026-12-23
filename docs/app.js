'use strict';
{
/* ---------- small helpers ---------- */
const $ = s => document.querySelector(s);
const view = $('#view');
// el('p.soft', 'text', child, {onclick}) builds nodes; dictionary text is never parsed as markup
const el = (sel, ...kids) => {
  const [tag, ...cls] = sel.split('.');
  const n = document.createElement(tag || 'div');
  if (cls.length) n.className = cls.join(' ');
  for (const k of kids.flat(9)) {
    if (k == null || k === false) continue;
    if (k instanceof Node || typeof k !== 'object') n.append(k);
    else for (const [a, v] of Object.entries(k)) a.startsWith('on') ? n.addEventListener(a.slice(2), v) : a in n && a !== 'list' ? n[a] = v : n.setAttribute(a, v);
  }
  return n;
};
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem('absolam.' + k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem('absolam.' + k, JSON.stringify(v)); return true; } catch { return false; } },
};
let toastT;
const toast = t => { const e = $('#toast'); e.textContent = t; e.className = 'on'; clearTimeout(toastT); toastT = setTimeout(() => e.className = '', 2600); };
const copy = async (t, said) => { try { await navigator.clipboard.writeText(t); toast(said); } catch { toast('Copying was blocked here'); } };
const norm = s => s.replace(/[’‘]/g, "'").replace(/\s+/g, ' ').trim().toLowerCase().replace(/^[^\p{L}\d']+|[^\p{L}\d'.]+$/gu, '');
const POS = {n: 'noun', v: 'verb', a: 'adjective', s: 'adjective', r: 'adverb'};
const AUTHOR = {M: 'McCarthy', F: 'Faulkner', J: 'Joyce', H: 'Melville', K: 'King James Bible'};
const day = (d = new Date()) => Math.floor((d - d.getTimezoneOffset() * 6e4) / 864e5);

/* ---------- dictionary files ---------- */
let index, shelves;
const cache = new Map();
const load = path => {
  if (!cache.has(path)) cache.set(path, fetch('data/' + path).then(r => { if (!r.ok) throw Error(r.status); return r.json(); }).catch(e => { cache.delete(path); throw e; }));
  return cache.get(path);
};
const slot = (firsts, k) => { let a = 0, b = firsts.length - 1; while (a < b) { const m = (a + b + 1) >> 1; firsts[m] <= k ? a = m : b = m - 1; } return a; };
const file = (kind, i) => load(`${kind}/${String(i).padStart(3, '0')}.json`);
const own = (o, k) => Object.hasOwn(o, k) ? o[k] : undefined;
const fetchKey = async (kind, k) => own(await file(kind, slot(index[kind], k)), k);

/* ---------- finding the dictionary form ---------- */
const IRR = {};
`be:am,is,are,was,were,been,being|have:has,had|do:does,did,done|go:goes,went,gone|see:saw,seen|say:said|take:took,taken|come:came|give:gave,given|get:got,gotten|make:made|know:knew,known|think:thought|tell:told|find:found|leave:left|feel:felt|bring:brought|begin:began,begun|keep:kept|hold:held|write:wrote,written|stand:stood|hear:heard|run:ran|sit:sat|speak:spoke,spake,spoken|lie:lay,lain|lead:led|grow:grew,grown|lose:lost|fall:fell,fallen|send:sent|build:built|draw:drew,drawn|break:broke,brake,broken|rise:rose,risen|drive:drove,driven|buy:bought|wear:wore,worn|choose:chose,chosen|seek:sought|throw:threw,thrown|catch:caught|deal:dealt|win:won|forget:forgot,forgotten|sleep:slept|sing:sang,sung|drink:drank,drunk|ride:rode,ridden|fly:flew,flown|swim:swam,swum|bear:bore,borne|strike:struck,stricken|smite:smote,smitten|slay:slew,slain|weep:wept|creep:crept|cling:clung|fling:flung|swing:swung|sling:slung|wring:wrung|sting:stung|stride:strode,stridden|strive:strove,striven|thrive:throve,thriven|tread:trod,trodden|weave:wove,woven|steal:stole,stolen|freeze:froze,frozen|shrink:shrank,shrunk|sink:sank,sunk|stink:stank,stunk|spring:sprang,sprung|swear:swore,sworn|tear:tore,torn|hide:hid,hidden|bite:bit,bitten|blow:blew,blown|shake:shook,shaken|forsake:forsook,forsaken|bind:bound|grind:ground|wind:wound|bend:bent|flee:fled|kneel:knelt|dwell:dwelt|teach:taught|fight:fought|beget:begot,begotten|bid:bidden|cleave:clove,cleft,cloven|abide:abode|hang:hung|dig:dug|slink:slunk|spin:span,spun|gird:girt|begird:begirt|cast:casted|swell:swollen|shear:shorn|hew:hewn|rive:riven|shrive:shriven,shrove|man:men|woman:women|child:children|foot:feet|tooth:teeth|goose:geese|mouse:mice|ox:oxen|brother:brethren|cow:kine|louse:lice|die:dice|good:better,best|bad:worse,worst|far:farther,further`
  .split('|').forEach(r => { const [b, f] = r.split(':'); f.split(',').forEach(x => IRR[x] = b); });
function* forms(w) {
  yield w;
  if (IRR[w]) yield IRR[w];
  if (w.endsWith("'s")) yield w.slice(0, -2);
  if (w.startsWith('a-')) yield* forms(w.slice(2));                       // a-hunting
  if (w.includes('-')) { yield w.replace(/-/g, ''); yield w.replace(/-/g, ' '); }
  w = w.replace(/'d$/, 'ed').replace(/'st$/, 'est').replace(/in'$/, 'ing');
  const base = function* (s) { yield s; yield s + 'e'; if (/([^aeiou])\1$/.test(s)) yield s.slice(0, -1); if (s.endsWith('i')) yield s.slice(0, -1) + 'y'; };
  for (const x of ['ed', 'eth', 'est', 'ing', 'es', 's', 'er', 'edst', 'th', 'st', 'ly', 'ness', 'd'])
    if (w.endsWith(x) && w.length > x.length + 1) yield* base(w.slice(0, -x.length));
  for (const [a, b] of [['our', 'or'], ['ise', 'ize'], ['re', 'er'], ['ae', 'e'], ['oe', 'e'], ['y', 'ie'], ['ie', 'y'], ['ck', 'c'], ['c', 'ck']])
    if (w.endsWith(a)) yield w.slice(0, -a.length) + b;
  if (w.startsWith("o'er")) yield 'over' + w.slice(4);
}
async function find(raw, kind = 'd') {
  const w = norm(raw), seen = new Set();
  let first;
  for (const f of forms(w)) {
    if (f.length < 2 && f !== w || seen.has(f)) continue;
    seen.add(f);
    const e = await fetchKey(kind, f);
    if (!e) continue;
    if (!first) { first = {w: f, asked: w, e}; if (f !== w || !(IRR[w] || /(ed|ing|eth|est|s)$/.test(w))) return first; continue; }
    // an inflected form with its own entry (slew, wearied) also points to its root
    if (kind === 'w') {
      const ready = first.e.filter(r => r[4] === 2 && !e.some(x => x[0] === r[0]));    // struck: smote
      return e.length > first.e.length ? {w: f, asked: w, e: [...ready, ...e]} : first;
    }
    if (f.length > 2 && (IRR[w] === f || e.z >= 2.8)) { first.root = f; return first; }
  }
  return first;
}
// McCarthy welds words together: try the unknown word as two known ones
async function weld(w) {
  let best;
  for (let i = 3; i <= w.length - 3; i++) {
    const a = await fetchKey('d', w.slice(0, i));
    if (!a || a.z < 2.5) continue;
    const b = await find(w.slice(i));
    if (b && b.e.z >= 1.2 && (!best || Math.min(a.z, b.e.z) > best.s)) best = {s: Math.min(a.z, b.e.z), parts: [w.slice(0, i), w.slice(i)]};
  }
  return best?.parts;
}
const dist = (a, b) => {
  let p = [...Array(b.length + 1).keys()];
  for (let i = 1; i <= a.length; i++) { const c = [i]; for (let j = 1; j <= b.length; j++) c[j] = Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] !== b[j - 1])); p = c; }
  return p[b.length];
};
async function near(w) {
  const a = slot(index.d, w.slice(0, 2)), b = Math.min(slot(index.d, w.slice(0, 2) + '\uffff'), a + 5);
  const got = await Promise.all(Array.from({length: b - a + 1}, (_, i) => file('d', a + i)));
  const out = [];
  for (const o of got) for (const k in o) if (Math.abs(k.length - w.length) < 3 && k.slice(0, 2) === w.slice(0, 2)) { const d = dist(w, k); if (d < 3) out.push([d - o[k].z / 10, k]); }
  return out.sort((x, y) => x[0] - y[0]).slice(0, 6).map(x => x[1]);
}
async function complete(p) {
  const a = slot(index.d, p), b = Math.min(slot(index.d, p + '\uffff'), a + 3);
  const got = await Promise.all(Array.from({length: b - a + 1}, (_, i) => file('d', a + i)));
  const out = [];
  for (const o of got) for (const k in o) if (k.startsWith(p)) out.push([k === p ? 99 : o[k].z + (o[k].c ? 5 : 0) - (k.includes(' ') ? 3 : 0), k, o[k]]);
  return out.sort((x, y) => y[0] - x[0]).slice(0, 8);
}
const brief = e => e.c?.d ?? (e.z < 3.2 && e.w ? e.w[0][0].d : e.n?.[0].d ?? e.w?.[0][0].d ?? '');

/* ---------- saved words ---------- */
let saved = store.get('saved', []);
const isSaved = w => saved.find(s => s.w === w);
const keep = () => { if (!store.set('saved', saved)) toast('This browser will not keep saved words'); };
function toggle(w, d, book = store.get('book', '')) {
  if (isSaved(w)) { saved = saved.filter(s => s.w !== w); toast(`Removed ${w}`); }
  else { saved.unshift({w, d, book, note: '', at: Date.now(), box: 0, due: day()}); toast(book ? `Saved ${w} from ${book}` : `Saved ${w}`); }
  keep();
}
const saveBtn = (w, d, book) => {
  const b = el('button', {onclick() { toggle(w, d, book); draw(); }});
  const draw = () => { const on = !!isSaved(w); b.textContent = on ? 'Saved' : 'Save'; b.setAttribute('aria-pressed', on); b.setAttribute('aria-label', (on ? 'Remove ' : 'Save ') + w); };
  draw(); return b;
};

/* ---------- navigation ---------- */
const toHash = w => '#word-' + encodeURIComponent(w.replace(/ /g, '_'));
const open = w => { location.hash = toHash(w); };
const link = (w, label = w) => el('button', label, {type: 'button', onclick: () => open(w)});
const item = (w, d, tag, q, who) => el('button.item', {type: 'button', onclick: () => open(w)}, el('b', w), tag && el('em', tag), el('span', d), q && el('q', q), who && el('small', who));
let turn = 0;
const show = (...kids) => view.replaceChildren(...kids.flat().filter(Boolean));

/* ---------- Read ---------- */
function searchBox(value = '') {
  const list = el('ul.list');
  let n = 0;
  const input = el('input', {id: 'q', type: 'search', value, placeholder: 'A word from the page', autocomplete: 'off', autocapitalize: 'none', spellcheck: false, enterkeyhint: 'search', 'aria-label': 'Look up a word',
    async oninput() {
      const p = norm(input.value), me = ++n;
      if (p.length < 2) return list.replaceChildren();
      try {
        const got = await complete(p);
        if (me === n) list.replaceChildren(...got.map(([, k, e]) => el('li', item(k, brief(e)))));
      } catch { if (me === n) list.replaceChildren(el('li', 'The dictionary could not be reached. Check your connection.')); }
    }});
  return el('form', {onsubmit(e) { e.preventDefault(); n++; const w = norm(input.value); if (w) { input.blur(); location.hash === toHash(w) ? route() : open(w); } }}, input, list);
}
function read() {
  const rows = shelves.filter(s => ['mccarthy', 'faulkner', 'melville', 'joyce'].includes(s.id)).flatMap(s => s.rows.map(r => [r[0], r[1], s.kind === 'c' ? r[2] : r[3], s.name]));
  const t = rows[(day() * 7919) % rows.length], recent = store.get('recent', []);
  show(el('h1', 'Absolam'), el('p.soft', 'What word stopped you?'), searchBox(),
    el('h2', 'Word for tonight'), el('ul.list', el('li', item(t[0], t[1], t[2] || `${t[3]} shelf`))),
    recent.length > 0 && [el('h2', 'Lately looked up'), el('div.row', recent.slice(0, 10).map(w => link(w)))]);
}
const rarity = z => z >= 4.5 ? 'an everyday word' : z >= 3.5 ? 'a familiar word' : z >= 2.5 ? 'seldom met today' : z >= 1.2 ? 'rare today' : 'almost never met today';
// Tapping any word inside a definition looks it up
function tapWord(e) {
  if (e.target.closest('button,a') || String(getSelection())) return;
  const r = document.caretRangeFromPoint?.(e.clientX, e.clientY) ?? document.caretPositionFromPoint?.(e.clientX, e.clientY);
  const node = r?.startContainer ?? r?.offsetNode, at = r?.startOffset ?? r?.offset;
  if (node?.nodeType !== 3) return;
  const l = node.data.slice(0, at).match(/[\p{L}'-]*$/u)[0], m = node.data.slice(at).match(/^[\p{L}'-]*/u)[0], w = norm(l + m);
  if (w.length > 1) open(w);
}
const pointer = d => d.match(/^(?:See(?: under)?|Same as|(?:Obs\. )?(?:imp|p\. p|p\. pr|pl|pr|3d|2d|contr|form|sing)[^A-Z]*of|of|A variant of|An? (?:old|obsolete) (?:form|spelling) of) ([A-Z][\w-]+)\.?/)?.[1];
async function word(raw) {
  const me = ++turn, asked = norm(raw);
  const back = el('div.row', el('button.bare', 'Back', {type: 'button', onclick: () => history.length > 1 ? history.back() : location.hash = '#read'}));
  const hit = await find(asked);
  if (me !== turn) return;
  if (!hit) {
    show(back, searchBox(asked), el('h2', `“${asked}” is not in the dictionary`), el('p.soft', 'Looking for something close…'));
    const [parts, like] = await Promise.all([weld(asked), near(asked)]);
    if (me !== turn) return;
    view.lastChild.remove();
    return view.append(
      parts ? el('div', el('p', 'It may be two words welded together, as Joyce, Faulkner and McCarthy like to do:'), el('div.row', parts.map(p => link(p)))) : '',
      like.length ? el('div', el('p', 'Or did you mean'), el('div.row', like.map(p => link(p)))) : '',
      el('p', el('a', 'Try Wiktionary', {href: 'https://en.wiktionary.org/wiki/' + encodeURIComponent(asked), target: '_blank', rel: 'noopener'}), ', which covers Spanish and slang too.'));
  }
  const {w, e} = hit;
  store.set('recent', [w, ...store.get('recent', []).filter(x => x !== w)].slice(0, 30));
  const c = e.c, s = isSaved(w);
  const note = c && el('div.shelfnote.def', {onclick: tapWord}, el('p', c.d), el('p', c.pos, c.b ? `. Found in ${AUTHOR[c.a]}’s ${c.b}` : c.a === 'O' ? '. One of the old small words' : c.a === 'K' ? '. As the King James Bible uses it' : `. On the ${AUTHOR[c.a]} shelf as kindred vocabulary`));
  const syns = l => l?.length > 0 && el('div.syn', l.map(x => link(x)));
  const now = e.n && [el('h2', 'In modern use'), Object.entries(Object.groupBy ? Object.groupBy(e.n, r => POS[r.p]) : e.n.reduce((o, r) => ((o[POS[r.p]] ??= []).push(r), o), {})).map(([p, rs]) =>
    [el('h3', p), el('ol', rs.map(r => el('li', el('span.def', r.d, {onclick: tapWord}), r.x && el('blockquote', `“${r.x}”`), syns(r.s), r.a && el('div.syn', el('small', 'Opposite: '), r.a.map(x => link(x))))))])];
  const old = e.w && [el('h2', 'In Webster’s, 1913'), e.w.map((h, i) => [i > 0 && el('hr', {style: 'border:0;border-top:1px solid var(--line);margin:18px 0'}), el('ol', h.map(s => {
    const to = pointer(s.d);
    return el('li', el('span.def', {onclick: tapWord}, s.g && el('span.tag', s.g.join(', ') + '. '), s.d), to && el('div.syn', link(to.toLowerCase(), `Go to ${to.toLowerCase()}`)),
      (s.q || []).map(([q, who]) => el('blockquote.def', {onclick: tapWord}, `“${q}”`, el('cite', who))), s.m && el('div', el('small.def', s.m, {onclick: tapWord})));
  }))])];
  const seen = e.b && [el('h2', e.b.every(b => b[2] === 'K') ? 'In the King James Bible' : 'In the books'), e.b.map(([q, title, a]) => el('blockquote.def', {onclick: tapWord}, `“${q}”`, el('cite', `${AUTHOR[a]}, ${title}`)))];
  // For a seldom-met word the older dictionary usually has the sense a reader needs
  const body = e.z < 3.2 ? [old, now] : [now, old];
  show(back, el('h1.headword', w),
    el('p.soft', (hit.asked !== w ? `You looked up “${hit.asked}.” ` : '') + (/[ -]/.test(w) ? '' : `This is ${rarity(e.z)}.`)),
    el('div.row', saveBtn(w, brief(e)), 'speechSynthesis' in window && el('button', 'Say it', {type: 'button', onclick() { const u = new SpeechSynthesisUtterance(w); u.lang = 'en-US'; u.rate = .85; speechSynthesis.cancel(); speechSynthesis.speak(u); }}),
      e.z >= 3 && !/[ -]/.test(w) && el('button', 'Stranger words for this', {type: 'button', onclick() { store.set('plain', w); location.hash = '#write'; }})),
    hit.root && el('p.soft', 'Also a form of ', el('button.bare', hit.root, {type: 'button', onclick: () => open(hit.root)}), '.'),
    s?.book && el('p.soft', `Saved from ${s.book}.`), note, seen?.flat(), body.flat(9),
    e.t && [el('h2', 'Kindred words'), el('div.syn', e.t.map(x => link(x)))],
    el('p', el('small', 'Tap any word in a definition to look it up.')));
  view.focus({preventScroll: true}); scrollTo(0, 0);
}

/* ---------- Write ---------- */
const REG = {shelf: 'on your shelves', archaic: 'archaic', obsolete: 'obsolete', poetic: 'poetic', dialect: 'dialect', rare: 'rare', literary: 'literary'};
const GROUPS = {All: null, 'From the shelves': ['shelf'], 'Archaic and obsolete': ['archaic', 'obsolete'], Poetic: ['poetic'], 'King James Bible': [], 'Country and dialect': ['dialect'], 'Rare and literary': ['rare', 'literary']};
// A row's fifth value marks a King James word; 2 means it already has the asked word's tense or number.
const inGroup = (r, g) => !GROUPS[g] || (g === 'King James Bible' ? r[4] > 0 : GROUPS[g].includes(r[1]));
const label = r => `${REG[r[1]]} ${r[3]}${r[4] ? ', King James' : ''}`;
function results(rows, pick) {
  let group = 'All', pos = '';
  const kinds = [...new Set(rows.map(r => r[3]))], box = el('div');
  const draw = () => {
    const got = rows.filter(r => inGroup(r, group) && (!pos || r[3] === pos));
    const chip = (label, on, f) => el('button', label, {type: 'button', 'aria-pressed': String(on), onclick() { f(); draw(); }});
    box.replaceChildren(
      el('div.scroll', Object.keys(GROUPS).filter(g => rows.some(r => inGroup(r, g))).map(g => chip(g, g === group, () => group = g))),
      kinds.length > 1 ? el('div.scroll', chip('Any part of speech', !pos, () => pos = ''), kinds.map(k => chip(k, k === pos, () => pos = k))) : '',
      got.length ? el('ul.list', got.map(r => [r, ...r]).map(([r, w, , d, p, k]) => el('li.pair',
        pick ? el('button.item', {type: 'button', onclick: () => pick(w, p, k === 2)}, el('b', w), el('em', label(r)), el('span', d)) : item(w, d, label(r)), saveBtn(w, d, 'My own writing')))) : el('p.soft', 'Nothing with both of those. Loosen one.'));
  };
  draw(); return box;
}
const STOP = new Set('the a an and or but if of to in on at by for from with as is are was were be been being am it its he she they we you i him her them us me his their our your my that this these those there here not no so do does did had has have will would could should can may might must shall than then when where who whom which what why how all any some one two up out into over under again very just also only'.split(' '));
const lineHits = async t => {
  const words = [...new Set((t.match(/[\p{L}']+/gu) || []).map(w => w.toLowerCase()).filter(w => w.length > 2 && !STOP.has(w)))].slice(0, 120), out = new Map();
  await Promise.all(words.map(async w => { const h = await find(w, 'w'); if (h) out.set(w, h); }));
  return out;
};
// Give the older word the ending the plain one wore
const dress = (neu, was, base, pos) => {
  const last = neu.length < 6 && /[^aeiou][aeiou][^aeiouwxy]$/.test(neu) ? neu + neu.at(-1) : neu;
  let w = neu;
  if (was !== base && !neu.includes(' ')) {
    if (pos === 'verb' && was.endsWith('ing')) w = (neu.endsWith('e') && !/[eo]e$/.test(neu) ? neu.slice(0, -1) : last) + 'ing';
    else if (pos === 'verb' && (was.endsWith('ed') || IRR[was] === base)) w = neu.endsWith('e') ? neu + 'd' : /[^aeiou]y$/.test(neu) ? neu.slice(0, -1) + 'ied' : last + 'ed';
    else if ((pos === 'verb' || pos === 'noun') && was.endsWith('s')) w = /(s|x|z|ch|sh)$/.test(neu) ? neu + 'es' : /[^aeiou]y$/.test(neu) ? neu.slice(0, -1) + 'ies' : neu + 's';
  }
  return w;
};
function write() {
  const mode = store.get('wmode', 'word');
  const tab = (id, label) => el('button', label, {type: 'button', 'aria-pressed': String(mode === id), onclick() { store.set('wmode', id); write(); }});
  const top = [el('h1', 'Write'), el('p.soft', mode === 'word' ? 'Give it a plain word. It gives back stranger, older ones.' : 'Set down a line, then tap an underlined word to trade it.'), el('div.row', tab('word', 'One word'), tab('line', 'A line of prose'))];
  const out = el('div'); let n = 0;
  if (mode === 'word') {
    const run = async () => {
      const p = norm(input.value), me = ++n; store.set('plain', p);
      if (!p) return out.replaceChildren(el('div.row', ['dark', 'walk', 'ghost', 'sad', 'old', 'whisper', 'dirty', 'grave', 'angry'].map(w => el('button', w, {type: 'button', onclick() { input.value = w; run(); }}))));
      if (p.length < 3) return;
      try {
        const h = await find(p, 'w'); if (me !== n) return;
        if (h) return out.replaceChildren(results(h.e));
        const d = await find(p); if (me !== n) return;
        const syn = d ? [...new Set([...(d.e.n || []).flatMap(r => r.s || []), ...(d.e.t || [])])].slice(0, 24) : [];
        out.replaceChildren(el('p', syn.length ? `No strange kin for “${p}.” Its ordinary synonyms:` : `Nothing for “${p}” yet. Try a plainer word for the same thing.`), el('div.syn', syn.map(w => link(w))));
      } catch { if (me === n) out.replaceChildren(el('p', 'The thesaurus could not be reached. Check your connection.')); }
    };
    let t;
    const input = el('input', {id: 'plain', type: 'search', value: store.get('plain', 'dark'), placeholder: 'A plain word', autocapitalize: 'none', autocomplete: 'off', 'aria-label': 'A plain word', oninput() { clearTimeout(t); t = setTimeout(run, 220); }});
    show(top, el('form', input, {onsubmit(e) { e.preventDefault(); run(); input.blur(); }}), out); run();
  } else {
    const area = el('textarea', {id: 'draft', rows: 4, value: store.get('draft', 'The old man walked across the dark field and heard the horses whisper.'), 'aria-label': 'Your line', oninput() { store.set('draft', area.value); clearTimeout(area.t); area.t = setTimeout(mark, 500); }});
    const undo = [], line = el('div', {id: 'line'}), opts = el('div');
    const set = v => { area.value = v; store.set('draft', v); mark(); };
    const mark = async () => {
      const me = ++n, text = area.value;
      let hits; try { hits = await lineHits(text); } catch { return toast('The thesaurus could not be reached'); }
      if (me !== n) return;
      opts.replaceChildren(); let at = 0; line.hidden = !text.trim();
      line.replaceChildren(...text.split(/([\p{L}']+)/u).map(tok => {
        const start = at; at += tok.length;
        const h = hits.get(tok.toLowerCase());
        if (!h) return tok;
        const b = el('button', tok, {type: 'button', onclick() {
          line.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b));
          opts.replaceChildren(el('h2', `For “${tok}”`), results(h.e, (w, p, ready) => {
            let v = ready ? w : dress(w, tok.toLowerCase(), h.w, p);
            if (/^\p{Lu}/u.test(tok)) v = v[0].toUpperCase() + v.slice(1);
            undo.push(area.value); set(text.slice(0, start) + v + text.slice(start + tok.length)); toast(`${tok} became ${v}`); line.scrollIntoView({block: 'center'});
          }));
        }});
        return b;
      }));
    };
    show(top, area, line, el('div.row', el('button.main', 'Copy the line', {type: 'button', onclick: () => copy(area.value, 'Line copied')}), el('button', 'Undo', {type: 'button', onclick: () => undo.length ? set(undo.pop()) : toast('Nothing to undo')})), opts); mark();
  }
}

/* ---------- Shelves ---------- */
const SPINES = ['#b5502e', '#d7a659', '#4d6a6b', '#8c3324', '#7d8a5a', '#e6c790', '#6a3b52'];
function shelfList() {
  show(el('h1', 'Shelves'), el('p.soft', 'Vocabulary to browse before or after a chapter.'),
    shelves.map((s, i) => el('button.shelf', {type: 'button', onclick: () => location.hash = '#shelf-' + s.id},
      el('span.spines', Array.from({length: 7}, (_, j) => el('i', {style: `height:${62 + (i * 13 + j * 29) % 38}%;background:${SPINES[(i * 3 + j) % 7]}`}))),
      el('div', el('b', s.name), el('small', `${s.rows.length} words`)))),
    el('h2', 'Where the words come from'),
    el('p', 'Where a McCarthy or Faulkner word names a book, a published reader’s word list or study places it in that book. The others are kindred vocabulary, chosen to suit the shelf and not checked against the novels.'),
    el('p', 'The Melville shelf, and Joyce’s Dubliners, Portrait, Chamber Music and Exiles, were gathered from the books themselves. A program picked out the rare words and the sentence around each, so the meaning shown is the first in the dictionary and may not be the one the author wants. Open the word to see the rest. Ulysses and Finnegans Wake words come from published word lists and studies.'),
    el('p', 'The King James shelf mixes hand-written notes on words whose meaning has shifted with rare words picked out by program. Every one is shown in a verse; for the program’s picks, the meaning is the first in the dictionary.'),
    el('p', 'The Shakespeare, Romantic, Milton, Chaucer and Spenser shelves hold words that Webster’s 1913 dictionary illustrates with a line from those poets. The matching was done by program, so a few quotations are clipped.'),
    el('p', 'Modern meanings: Open English WordNet, 2026 (CC BY 4.0), with names from WordNet 3.1, Princeton University. Older meanings: Webster’s Revised Unabridged Dictionary, 1913. Synonyms: Roget’s Thesaurus, 1911 edition, the Moby Thesaurus and WordNet. Verses: the King James Bible, 1769 text. Word frequency: wordfreq by Robyn Speer (CC BY-SA 4.0). Typefaces: IM Fell English and Alegreya.'));
}
function shelf(id) {
  const s = shelves.find(x => x.id === id); if (!s) return shelfList();
  const books = s.kind === 'c' ? [...new Set(s.rows.flatMap(r => r[2] ? r[2].split('; ') : []))] : [...new Set(s.rows.map(r => r[3]))];
  let only = '', max = 60;
  const list = el('ul.list'), chips = el('div.scroll'), more = el('button', 'Show more', {type: 'button', onclick() { max += 100; draw(); }});
  const f = el('input', {id: 'filter', type: 'search', placeholder: 'Search this shelf', 'aria-label': 'Search this shelf', autocapitalize: 'none', oninput() { max = 60; draw(); }});
  const draw = () => {
    const q = norm(f.value), got = s.rows.filter(r => (!q || r[0].startsWith(q) || r[1].toLowerCase().includes(q)) && (!only || (s.kind === 'c' ? r[2].split('; ').includes(only) : r[3] === only)));
    chips.replaceChildren(...(books.length > 1 ? ['', ...books].map(b => el('button', b || 'All', {type: 'button', 'aria-pressed': String(b === only), onclick() { only = b; max = 60; draw(); }})) : []));
    list.replaceChildren(...got.slice(0, max).map(r => el('li', s.kind === 'c' ? item(r[0], r[1], r[2]) : item(r[0], r[1], '', r[2], r[4] ?? r[3]))));
    if (!got.length) list.append(el('li', el('p.soft', 'No word here matches that.')));
    more.hidden = got.length <= max;
  };
  draw();
  show(el('div.row', el('button.bare', 'All shelves', {type: 'button', onclick: () => location.hash = '#shelves'})), el('h1', s.name), el('div.row', f), chips, list, el('div.row', more));
}

/* ---------- Saved ---------- */
const STEP = [0, 1, 3, 7, 21, 60];
function savedView() {
  const due = saved.filter(s => s.due <= day()), books = [...new Set(saved.map(s => s.book).filter(Boolean))];
  let only = '';
  const list = el('ul.list'), chips = el('div.scroll');
  const draw = () => {
    chips.replaceChildren(...(books.length > 1 ? ['', ...books].map(b => el('button', b || 'All', {type: 'button', 'aria-pressed': String(b === only), onclick() { only = b; draw(); }})) : []));
    list.replaceChildren(...saved.filter(s => !only || s.book === only).map(s => el('li', el('div.pair', item(s.w, s.d, s.book), el('button', 'Remove', {type: 'button', 'aria-label': 'Remove ' + s.w, onclick() { toggle(s.w); savedView(); }})),
      el('input', {value: s.note || '', placeholder: 'Note or page number', 'aria-label': 'Note for ' + s.w, style: 'margin-bottom:12px', oninput() { s.note = this.value; keep(); }}))));
  };
  draw();
  const paste = el('textarea', {id: 'restore', rows: 3, placeholder: 'Paste a backup here', 'aria-label': 'Paste a backup'});
  show(el('h1', 'Saved words'),
    el('label', 'Now reading', {htmlFor: 'book', style: 'margin-top:18px'}), el('input', {id: 'book', value: store.get('book', ''), placeholder: 'Blood Meridian', oninput() { store.set('book', this.value.trim()); }}),
    el('p', el('small', 'Words you save while reading are filed under this title.')),
    saved.length ? [el('div.row', el('button.main', due.length ? `Review ${due.length} ${due.length === 1 ? 'word' : 'words'}` : 'Review them all again', {type: 'button', onclick: () => review(due.length ? due : saved)}),
      el('button', 'Copy as a list', {type: 'button', onclick: () => copy(saved.map(s => `${s.w}: ${s.d}${s.book ? ` (${s.book})` : ''}${s.note ? ` [${s.note}]` : ''}`).join('\n'), 'List copied')})), chips, list]
      : el('p', 'Nothing saved yet. Look up a word, press Save, and it waits here for review.'),
    el('details', el('summary', 'Back up or move to another phone'), el('p.soft', 'Saved words live only in this browser. Copy a backup now and then, and paste it below to bring the words back.'),
      el('div.row', el('button', 'Copy backup', {type: 'button', onclick: () => copy(JSON.stringify(saved), 'Backup copied')})), paste,
      el('div.row', el('button', 'Restore', {type: 'button', onclick() {
        let got; try { got = JSON.parse(paste.value); } catch { /* handled below */ }
        if (!Array.isArray(got)) return toast('That is not an Absolam backup');
        const add = got.filter(s => s && typeof s.w === 'string' && !isSaved(s.w)).map(s => ({w: s.w, d: String(s.d || ''), book: String(s.book || ''), note: String(s.note || ''), at: +s.at || Date.now(), box: Math.min(5, Math.max(0, +s.box | 0)), due: +s.due || 0}));
        saved.push(...add); keep(); savedView(); toast(`${add.length} words restored`);
      }}))),
    offlineBox());
}
function review(queue) {
  queue = queue.slice(); let done = 0; const total = queue.length, me = ++turn;
  const next = () => {
    if (me !== turn) return;
    const s = queue[0];
    const quit = el('div.row', el('button.bare', 'Stop reviewing', {type: 'button', onclick: savedView}));
    if (!s) return show(quit, el('div.card', el('p.headword.word', 'Done'), el('p', `${total} ${total === 1 ? 'word' : 'words'} reviewed.`)), el('button.main', 'Back to saved words', {type: 'button', onclick: savedView}));
    const answer = el('div', {hidden: true}, el('p', s.d), s.note && el('p.soft', s.note)), acts = el('div.row', {style: 'justify-content:center'});
    const grade = ok => { s.box = ok ? Math.min(5, s.box + 1) : 0; s.due = day() + STEP[s.box]; keep(); queue.shift(); ok ? done++ : queue.push(s); next(); };
    acts.append(el('button.main', 'Show the meaning', {type: 'button', onclick() { answer.hidden = false; acts.replaceChildren(el('button', 'Not yet', {type: 'button', onclick: () => grade(false)}), el('button.main', 'I knew it', {type: 'button', onclick: () => grade(true)})); }}));
    show(quit, el('p.soft', `${done} of ${total} known`), el('div.card', el('p.headword.word', s.w), s.book && el('p.soft', s.book), answer), acts);
  };
  next();
}

/* ---------- offline (home-screen app only) ---------- */
let canOffline = false;
function offlineBox() {
  if (!canOffline) return null;
  const files = ['shelves.json', ...index.d.map((_, i) => `d/${String(i).padStart(3, '0')}.json`), ...index.w.map((_, i) => `w/${String(i).padStart(3, '0')}.json`)].map(f => 'data/' + f);
  const bar = el('progress', {max: files.length, value: 0, hidden: true}), msg = el('p.soft', store.get('offline') === index.v ? 'The whole dictionary is on this phone.' : 'Words you have looked up already work without a signal. Download the rest, about 20 MB, to read anywhere.');
  const b = el('button', store.get('offline') === index.v ? 'Download again' : 'Keep it all on this phone', {type: 'button', async onclick() {
    b.disabled = true; bar.hidden = false; bar.value = 0; const todo = files.slice();
    try {
      const c = await caches.open('absolam-data');
      await Promise.all(Array.from({length: 5}, async () => { for (let f; f = todo.pop();) { if (!await c.match(f)) await c.add(f); bar.value++; } }));
      store.set('offline', index.v); navigator.storage?.persist?.(); msg.textContent = 'The whole dictionary is on this phone.';
    } catch { msg.textContent = 'The download stopped. Press the button to pick up where it left off.'; }
    b.disabled = false;
  }});
  return el('div', el('h2', 'Reading without a signal'), msg, bar, el('div.row', b));
}

/* ---------- start ---------- */
function route() {
  turn++;
  let h = location.hash.slice(1); try { h = decodeURIComponent(h); } catch { /* use as is */ }
  const w = h.startsWith('word-') && h.slice(5).replace(/_/g, ' ');
  const tab = h.startsWith('shel') ? 'shelves' : w || !['write', 'saved'].includes(h) ? 'read' : h;
  document.body.classList.toggle('home', !w && tab === 'read');
  document.querySelectorAll('nav a').forEach(a => a.hash === '#' + tab ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  scrollTo(0, 0);
  if (w) return word(w).catch(() => show(el('h1', w), el('p', 'The dictionary could not be reached. Check your connection, then try again.'), el('button', 'Try again', {type: 'button', onclick: route})));
  if (tab === 'write') return write();
  if (tab === 'shelves') return h.startsWith('shelf-') ? shelf(h.slice(6)) : shelfList();
  if (tab === 'saved') return savedView();
  read();
}
async function start() {
  try {
    if ('serviceWorker' in navigator && location.hostname.match(/github\.io$|^localhost$|^127\./)) { await navigator.serviceWorker.register('sw.js'); canOffline = 'caches' in window; }
  } catch { /* the app works without it */ }
  try {
    index = await load('index.json');
    if (canOffline && store.get('data') !== index.v) { await caches.delete('absolam-data'); store.set('data', index.v); }
    shelves = await load('shelves.json');
  } catch { return show(el('h1', 'Absolam'), el('p', 'The dictionary could not be reached. Check your connection.'), el('button.main', 'Try again', {type: 'button', onclick: start})); }
  addEventListener('hashchange', route); route();
}
start();
}
