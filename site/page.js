(() => {
'use strict';
const root = document.documentElement, still = matchMedia('(prefers-reduced-motion: reduce)').matches;
root.classList.add('js'); if (!still) root.classList.add('motion');
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const on = (els, yes = true, c = 'on') => [].concat(els).forEach(e => e && e.classList.toggle(c, yes));
const STOP = Symbol('stop');
const I18N = Object.assign({
  pause: 'Pause',
  play: 'Play',
  running_progress: 'Running, {done} of {total} papers done',
  shuttle_prompt: 'your prompt',
  shuttle_schema: 'schema.json',
  sending: 'Sending…',
  copy: 'Copy',
  copied: 'Copied',
  selected: 'Selected',
}, JSON.parse($('#i18n')?.textContent || '{}'));
/* In one column a demo is taller than the screen, so its beginning and its end are never seen together. There every demo rests in its finished state, except the opening one, which fits and starts when the reader sends the prompt. */
const column = matchMedia('(max-width: 1000px)');

/* Calls back once the reader has stopped with an area in view: soon when they can see nearly all that fits, later when they can see part of it. */
let movedAt = performance.now(); addEventListener('scroll', () => { movedAt = performance.now(); }, { passive: true });
function whenRead(area, begin, tell) {
  let share = 0, timer, done = false;
  const check = () => {
    clearTimeout(timer); if (done || share < .25) return;
    const left = movedAt + (share >= .8 ? 350 : 1600) - performance.now();
    if (left <= 0) { done = true; begin(); } else timer = setTimeout(check, left + 10);
  };
  new IntersectionObserver(es => { const e = es.at(-1); share = e.intersectionRect.height / Math.min(e.boundingClientRect.height, innerHeight - 118); if (tell) tell(share); check(); }, { threshold: Array.from({ length: 21 }, (_, i) => i / 20) }).observe(area);
}

/* Plays one scene at a time. A scene is set at its first moment as it comes on screen, and its clock starts once the reader has stopped to look. It waits while paused, off screen or in a hidden tab. */
class Player {
  constructor(area, button, scene, pace = 1.27, asks = false) {
    Object.assign(this, { area, button, scene, pace, asks, gen: 0, held: false, seen: false, begun: false, state: 'idle' });
    if (still) return;
    const again = button.nextElementSibling; button.hidden = again.hidden = false;
    button.addEventListener('click', () => { this.held = !this.held; this.label(); }); again.addEventListener('click', () => this.play());
    whenRead(area, () => { this.begun = true; }, share => { this.seen = share >= .25; if (!asks && !column.matches && share > 0 && this.state === 'idle') { this.play(); this.begun = false; } });
  }
  label() {
    const now = this.held ? 'play' : 'pause', b = this.button, text = now === 'play' ? I18N.play : I18N.pause;
    on(this.area, this.state === 'done', 'ended'); b.dataset.now = now; b.title = text; b.setAttribute('aria-label', text);
  }
  finish() { this.gen++; this.state = 'done'; this.label(); }
  hold() { if (this.state === 'playing') { this.held = true; this.label(); } }
  async play(scene = this.scene, from) {
    this.scene = scene; if (still || (column.matches && !this.asks)) return;
    const gen = ++this.gen; this.state = 'playing'; this.held = false; this.begun = true; on(this.area, false, 'waiting'); this.label();
    let last = performance.now();
    const wait = async (ms, tick) => {
      let spent = 0; last = performance.now();
      while (spent < ms) {
        await new Promise(requestAnimationFrame);
        if (this.gen !== gen) throw STOP;
        const now = performance.now(), step = Math.min(now - last, 100); last = now;
        if (this.begun && !this.held && this.seen && !document.hidden) { spent += step * this.pace; if (tick) tick(Math.min(1, spent / ms)); }
      }
    };
    await this.running; if (this.gen !== gen) return; // an interrupted scene tidies up before the next one starts
    this.running = (async () => { try { await scene(wait, from); this.state = 'done'; this.label(); } catch (e) { if (e !== STOP) throw e; } })();
    await this.running;
  }
}
/* A window keeps its frame throughout, and its contents appear inside it. Everything else shows only once it exists, in room held for it, so the page below stays still. */
const hold = els => { els.forEach(e => { e.style.minHeight = ''; }); els.forEach(e => { e.style.minHeight = `${e.getBoundingClientRect().height}px`; }); return () => els.forEach(e => { e.style.minHeight = ''; }); };
const rise = els => [].concat(els).forEach(e => { if (e && e.offsetHeight) e.animate([{ height: 0, overflow: 'hidden' }, { height: `${e.offsetHeight}px`, overflow: 'hidden' }], { duration: 240, easing: 'cubic-bezier(.3, .7, .2, 1)' }); });
/* A panel with more than it can show moves to the line that matters, as an editor does. Says whether it moved. */
const see = (el, behavior = 'smooth') => {
  const box = el && el.closest('.folder, .request'); if (!box || box.scrollHeight <= box.clientHeight + 1) return false;
  const b = box.getBoundingClientRect(), r = el.getBoundingClientRect(); if (r.top >= b.top + 40 && r.bottom <= b.bottom - 10) return false;
  box.scrollTo({ top: box.scrollTop + r.top - b.top - Math.max(44, (b.height - r.height) / 2), behavior }); return true;
};
const toEnd = box => { box.scrollTop = box.scrollHeight; };

/* Both demos run through the same five steps. */
const stepsOf = scene => { const list = $('.acts', scene), acts = $$('button', list), name = n => { list.dataset.now = acts[n].textContent; }; name(0); return { acts, show: n => { name(n); acts.forEach((b, i) => { b.toggleAttribute('aria-current', i === n); b.style.setProperty('--done', i < n ? 1 : 0); }); }, end: () => { name(acts.length - 1); acts.forEach(b => { b.toggleAttribute('aria-current', false); b.style.setProperty('--done', 1); }); } }; };

/* The chat. Agent text streams word by word; commands show that they are running. */
const talk = $('.talk'), items = $$('.item', talk), entry = $('.entry', talk), chat = stepsOf($('#s-agent')), acts = chat.acts;
const bits = el => $$(':scope > :not(.dot)', el), WORD = 55, HOLD = 60;
const splitTokens = text => {
  if (!/[\u4e00-\u9fff]/.test(text)) return text.match(/\S*\s|\S+/g) || [];
  if (typeof Intl !== 'undefined' && Intl.Segmenter) {
    return [...new Intl.Segmenter(root.lang || 'zh', { granularity: 'word' }).segment(text)].map(s => s.segment);
  }
  return text.match(/[\u4e00-\u9fff]{1,2}|[^\u4e00-\u9fff\s]+\s*|\s+/g) || [];
};
if (!still) $$('.agent-says > p, .agent-says dl, .agent-says .file, .agent-says table', talk).forEach(el => {
  const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), nodes = []; while (walk.nextNode()) nodes.push(walk.currentNode);
  nodes.forEach(n => n.replaceWith(...splitTokens(n.data).map(w => Object.assign(document.createElement('span'), { className: 'w', textContent: w }))));
});
const cost = it => it.matches('.you') ? $('.said', it).textContent.length * 26 + 450 : it.matches('.tool') ? +it.dataset.busy + 450 : $$('.w', it).length * (WORD + HOLD) + 900;
const spent = acts.map((_, a) => items.filter(i => +i.dataset.a === a).reduce((n, i) => n + cost(i), 0));
let sent = false; // the reader has pressed Send, so the prompt is already typed
async function agentScene(wait, from = 0) {
  let act = -1, used = 0, typed = sent; const total = [...spent]; if (typed) total[0] -= cost(items[0]); sent = false;
  const go = async ms => { const start = used; await wait(ms, t => { acts[act].style.setProperty('--done', Math.min(1, (start + ms * t) / total[act])); }); used = start + ms; };
  items.forEach(i => { const before = +i.dataset.a < from; on(i, before); on(i, false, 'busy'); if (i.matches('.agent-says')) { on(bits(i), before); on($$('.w', i), before); } $$('details', i).forEach(d => { d.open = false; }); });
  entry.textContent = ''; toEnd(talk);
  for (const it of items) {
    if (+it.dataset.a < from) continue;
    if (+it.dataset.a !== act) { act = +it.dataset.a; used = 0; chat.show(act); }
    if (it.matches('.you')) {
      if (typed) { typed = false; entry.textContent = ''; on(it); toEnd(talk); await wait(450); continue; }
      const text = $('.said', it).textContent;
      for (let n = 1; n <= text.length; n += 2) { entry.textContent = text.slice(0, n + 1); await go(52); }
      await go(250); entry.textContent = ''; on(it); toEnd(talk); await go(200);
    } else if (it.matches('.tool')) {
      const total = +it.dataset.count, note = $('.wait span', it), ms = +it.dataset.busy;
      on(it); on(it, true, 'busy'); toEnd(talk);
      if (total) for (let n = 0; n < total; n++) { note.textContent = I18N.running_progress.replace('{done}', n).replace('{total}', total); await go(ms / total); } else await go(ms);
      on(it, false, 'busy'); toEnd(talk); await go(450);
    } else {
      on(it);
      for (const bit of bits(it)) { on(bit); toEnd(talk); const words = $$('.w', bit); for (const w of words) { on(w); await go(WORD); } await go(words.length * HOLD); }
      await go(900);
    }
  }
  chat.end(); requestAnimationFrame(() => toEnd(talk));
}
$$('summary', talk).forEach(s => s.addEventListener('click', () => { if (!s.parentElement.open) hero.hold(); }));

/* The terminal */
const cli = $('#s-cli'), screen = $('.screen', cli), parts = $$('.part', screen), shell = stepsOf(cli);
const count = (l, n) => { $('.pbar i', l).style.width = `${100 * n / l.dataset.n}%`; $('.n', l).textContent = n; $('.done', l.nextElementSibling).textContent = `✓ ${n} succeeded`; };
async function type(l, from, wait, pace) {
  const walk = document.createTreeWalker(l, NodeFilter.SHOW_TEXT), nodes = []; while (walk.nextNode()) nodes.push([walk.currentNode, walk.currentNode.data]);
  nodes.slice(from).forEach(([n]) => { n.data = ''; }); on(l); toEnd(screen);
  try { for (const [n, t] of nodes.slice(from)) for (let i = 1; i <= t.length; i++) { n.data = t.slice(0, i); await wait(pace); } } finally { nodes.forEach(([n, t]) => { n.data = t; }); }
}
async function cliScene(wait, from = 0) {
  parts.forEach((p, i) => on($$('.ln', p), i < from)); toEnd(screen); await wait(300);
  for (const [a, part] of parts.entries()) {
    if (a < from) continue;
    shell.show(a); const lines = $$('.ln', part);
    const fill = n => shell.acts[a].style.setProperty('--done', n / lines.length);
    for (const [k, l] of lines.entries()) {
      fill(k);
      if (l.matches('.typed')) { await type(l, 1, wait, 36); await wait(400); continue; }
      if (l.matches('.ask')) { await type(l, 2, wait, 40); await wait(300); continue; }
      if (l.matches('.jobs-line')) count(l, 0);
      on(l); toEnd(screen);
      if (l.matches('.note')) await wait(1000);
      else if (l.matches('.asked')) { const y = $('.yes', l); y.textContent = ''; try { await wait(1800); } finally { y.textContent = 'y'; } await wait(400); }
      else if (l.matches('.jobs-line')) { on(l.nextElementSibling); toEnd(screen); const n = +l.dataset.n; try { for (let i = 1; i <= n; i++) { await wait(i % 5 === 1 ? 700 : 170); count(l, i); } } finally { count(l, n); } }
      else if (l.matches('.sheeted')) await wait(2600);
      else await wait(420);
    }
    await wait(900); fill(lines.length);
  }
  shell.end(); requestAnimationFrame(() => toEnd(screen));
}

/* Sends a labelled copy of one element to another, inside a positioned box. */
function shuttle(box, from, to, cls, text, delay = 0) {
  const c = box.getBoundingClientRect(), a = from.getBoundingClientRect(), b = to.getBoundingClientRect(), f = document.createElement('span');
  f.className = cls; f.textContent = text; f.setAttribute('aria-hidden', 'true'); f.style.left = `${a.left - c.left}px`; f.style.top = `${a.top - c.top}px`; box.append(f);
  f.animate([{ transform: 'none', opacity: 1 }, { opacity: 1, offset: .8 }, { transform: `translate(${b.left - a.left}px, ${b.top - a.top}px)`, opacity: 0 }], { duration: 650, delay, easing: 'cubic-bezier(.3,.7,.2,1)', fill: 'both' }).onfinish = () => f.remove();
}

/* The run: twelve papers, four problems, one resume */
const track = $('#s-track');
async function trackScene(wait) {
  const cells = $$('li', track), cues = $$('.cue', track), only = $('.n-only', track); on([...cells, ...cues], false); on(track, true, 'playing');
  try {
    await wait(500);
    for (const [i, c] of cells.entries()) {
      if (i === 12) await wait(1200);
      const note = i < 12 && $(`[data-at="${i + 1}"]`, track);
      on(c); if (i < 12 && c.matches('.again, .bad, .gone')) openPaper($('button', c).dataset.paper); if (c.matches('.kept')) continue;
      if (note) { on(note); await wait(1500); } else await wait(230);
    }
    openPaper('6'); on(only); await wait(900);
  } finally { on(track, false, 'playing'); on([...cells, ...cues]); }
}

/* Two prompts on the same papers: the first recipe's responses, then the stricter recipe, then what it changes. */
const pair = $('.compare .body');
async function pairScene(wait) {
  const table = $('.versus', pair), rows = $$('tbody tr', table), heads = $$('th', table), later = $('.later', pair), added = $('mark', later), said = $$('.second', pair), parts = $$('.d, .why, .versus .hand', pair);
  const sizes = [...heads.map(e => [e, 'width', e.offsetWidth]), ...rows.map(e => [e, 'height', e.offsetHeight])]; // bold text must not move the table
  table.style.tableLayout = 'fixed'; sizes.forEach(([e, k, v]) => { e.style[k] = `${v}px`; });
  on([...rows, ...parts, ...said, later], false); on(added, false, 'in'); on(pair, true, 'playing');
  try {
    await wait(500);
    for (const r of rows) { on($('.d', r)); await wait(90); }
    await wait(900); on(later); await wait(500); on(added, true, 'in'); await wait(1500);
    on(said.slice(0, 2)); await wait(350);
    for (const r of rows) { on($$('.d, .why, .hand', r)); const turned = r.matches('.diff'); on(r); await wait(turned ? 520 : 200); }
    await wait(300); on(said); await wait(500);
  } finally { sizes.forEach(([e, k]) => { e.style[k] = ''; }); table.style.tableLayout = ''; on([...rows, ...parts, ...said, later]); on(added, true, 'in'); on(pair, false, 'playing'); }
}
new Player(pair, $('.play', pair), pairScene);

/* Two ways to make a recipe. The conversation or the questions come first; saving then puts each value in its place in the files. */
const make = { area: $('#s-make'), chosen: false }, wayTabs = $$('[role="tab"]', make.area), wayIn = $$('.way-in', make.area);
async function makeScene(wait) {
  const pane = $('.way-in.show', make.area), bits = $$('.bit', pane), lines = $$('[data-part]', make.area), notes = $$('.cue', make.area);
  const box = $('.folder', make.area), free = hold([make.area, $('.win', make.area), box]);
  $$('.shuttle', make.area).forEach(f => f.remove()); on([...bits, ...lines, ...notes, box], false); on(lines, false, 'due'); on(make.area, true, 'playing');
  try {
    await wait(400);
    for (const bit of bits) { on(bit); rise(bit); await wait(bit.matches('.ln') ? 480 : 350 + bit.textContent.length * 9); }
    on(box);
    for (const name of ['prompt', 'name', 'data', 'file', 'model', 'run']) {
      const from = $(`[data-put="${name}"]`, pane), to = lines.filter(l => l.dataset.part === name);
      on(to, true, 'due'); rise(to);
      if (from) { on(from, true, 'lit'); shuttle(make.area, from, to.at(-1), 'shuttle', name === 'prompt' ? I18N.shuttle_prompt : from.textContent); await wait(560); on(from, false, 'lit'); }
      on(to); await wait(130);
    }
    for (const note of notes) { on(note); await wait(420); }
  } finally { free(); on(make.area, false, 'playing'); on([...bits, ...lines, ...notes, box]); $$('.lit', make.area).forEach(l => on(l, false, 'lit')); }
}
const maker = new Player(make.area, $('.play', make.area), makeScene);
function pickWay(n) { wayTabs.forEach((b, i) => { b.setAttribute('aria-selected', String(i === n)); b.tabIndex = i === n ? 0 : -1; on(wayIn[i], i === n, 'show'); }); }
wayTabs.forEach((b, i) => {
  const go = n => { make.chosen = true; pickWay(n); maker.play(); };
  b.addEventListener('click', () => go(i)); b.addEventListener('keydown', e => { if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); go(1 - i); wayTabs[1 - i].focus(); } });
});

const tabs = $$('#show [role="tab"]'), scenes = { 't-agent': [$('#s-agent'), agentScene, chat], 't-cli': [cli, cliScene, shell] };
const hero = new Player($('#show'), $('#show .play'), agentScene, 1.21, true);
if (!still) { entry.textContent = $('.said', items[0]).textContent; on(hero.area, true, 'waiting'); }
$('.send', talk).addEventListener('click', () => { sent = true; hero.play(agentScene); hero.button.focus({ preventScroll: true }); });
for (const [, scene, { acts }] of Object.values(scenes)) acts.forEach((b, i) => { b.disabled = still; b.addEventListener('click', () => hero.play(scene, i)); });
new Player(track, $('.play', track), trackScene);
function choose(tab, focus) {
  const now = Object.values(scenes).find(s => s[0].matches('.show')), at = hero.state === 'playing' ? Math.max(0, now[2].acts.findIndex(b => b.hasAttribute('aria-current'))) : 0;
  tabs.forEach(t => { const yes = t === tab; t.setAttribute('aria-selected', String(yes)); t.tabIndex = yes ? 0 : -1; on(scenes[t.id][0], yes, 'show'); });
  if (focus) tab.focus();
  if (!make.chosen) pickWay(tabs.indexOf(tab));
  if (hero.state !== 'idle' || tab.id === 't-cli') hero.play(scenes[tab.id][1], at);
}
tabs.forEach((t, i) => { t.addEventListener('click', () => choose(t)); t.addEventListener('keydown', e => { if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); choose(tabs[1 - i], true); } }); });
if (location.hash === '#terminal') choose(tabs[1]);

/* Adding to a recipe. Each value travels from the spreadsheet or the setup into the request, then the responses come back as columns. */
const desk = $('#s-build'), picks = $$('[data-pick]', desk), status = $('.status', desk), LABELS = { prompt: I18N.shuttle_prompt, schema: I18N.shuttle_schema, model: '', thinking: '', setting: '' };
const pane = $('.win', desk), views = $$('[data-view-of]', desk);
let wanted = '';
function view(name) { pane.dataset.view = name; views.forEach(b => { const yes = b.dataset.viewOf === name; b.setAttribute('aria-selected', String(yes)); b.tabIndex = yes ? 0 : -1; }); }
function show(n) {
  desk.dataset.at = n;
  picks.forEach((b, i) => { b.setAttribute('aria-pressed', String(i === n)); });
  $$('.state', desk).forEach(s => on(s, +s.dataset.state === n, 'show'));
  if (still) ['.folder .new-text', '.request .fresh'].forEach(q => see($(`.state.show ${q}, .state.show${q}`, desk), 'instant'));
}
async function buildScene(wait) {
  const now = s => $$(`.state.show ${s}`, desk), entries = now('.fresh'), values = now('.fresh [data-to]'), notes = now('.cue'), answers = now('.added span'), gains = now('.new-text'), pens = now('.folder .cue'), came = now('.answer'), sheet = now('.export'), ends = now('.last'), table = $('.sheets', desk), flown = new Set();
  wanted = ''; view('request'); const free = hold([$('.files', desk), table]);
  $$('.shuttle', desk).forEach(f => f.remove()); on([...entries, ...values, ...notes, ...answers, ...gains, ...came, ...sheet, ...ends], false); on([...values, ...answers], false, 'due'); on(table, false, 'out'); on(pane, false, 'answered'); on(pane, false, 'leaving'); on(desk, true, 'playing'); status.textContent = '';
  try {
    await wait(500);
    for (const g of gains) { on(g); if (g.closest('.folder')) rise(g.closest('.l, .top, p')); await wait(260); if (see(g)) await wait(300); }
    for (const p of pens) { on(p); await wait(500); }
    for (const e of entries) {
      on(e); rise(e); await wait(300); if (see(e)) await wait(300);
      for (const to of $$('[data-to]', e)) {
        on(to, true, 'due'); const name = to.dataset.to, from = $(`.state.show [data-from="${name}"]`, desk);
        if (from && !flown.has(name)) { flown.add(name); if ([see(from), see(to)].some(Boolean)) await wait(320); shuttle(desk, from, to, 'shuttle', LABELS[name] || from.textContent.replace(/^[a-z_]+: (?=\S)/, '')); on(from, true, 'lit'); await wait(640); on(from, false, 'lit'); on(to); await wait(260); } else { on(to); await wait(60); }
      }
      const note = $('.cue', e); if (note) { on(note); await wait(900); }
    }
    on(ends); rise(ends); await wait(300); if (see(ends[0])) await wait(300);
    status.textContent = I18N.sending; await wait(700); on(pane, true, 'leaving'); await wait(700); status.textContent = ''; await wait(1300);
    on(pane, true, 'answered'); view('answer'); on(pane, false, 'leaving'); on(came);
    const reply = $('.state.show .answer code', desk), words = reply.textContent, room = hold([reply.parentElement]);
    try { for (let n = 0; n <= words.length; n += 2) { reply.textContent = words.slice(0, n); await wait(34); } } finally { reply.textContent = words; room(); }
    await wait(250); on(now('.answer .cue')); await wait(1500);
    on(sheet); rise(sheet); await wait(400); on(now('.export .cue')); await wait(1100);
    on(table, true, 'out'); await wait(560);
    const first = now('.follow .added span');
    on(now('th.added span')); on(first, true, 'due'); shuttle(desk, $('.state.show .answer code', desk), first[0], 'shuttle', first[0].textContent); await wait(660);
    on(first); await wait(300); on($('.sheets .state.show .cue', desk)); await wait(400);
    for (const a of answers) { on(a); await wait(110); }
    await wait(1600);
  } finally { on(desk, false, 'playing'); on(pane, false, 'leaving'); on([...entries, ...values, ...notes, ...answers, ...gains, ...came, ...sheet, ...ends]); $$('.lit', desk).forEach(l => on(l, false, 'lit')); status.textContent = ''; view(wanted || 'request'); free(); }
}
const builder = new Player(desk, $('.play', desk), buildScene);
picks.forEach((b, i) => b.addEventListener('click', () => {
  show(i); builder.play();
  const marks = $$('.about.show mark', desk); on(marks, false, 'in'); void desk.offsetWidth; on(marks, true, 'in'); // drawn afresh for each tab
}));
/* Choosing a tab ends the animation and shows what was asked for. */
views.forEach((b, i) => {
  const go = to => { wanted = to.dataset.viewOf; if (builder.state === 'playing') builder.finish(); view(wanted); };
  b.addEventListener('click', () => go(b)); b.addEventListener('keydown', e => { if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); go(views[1 - i]); views[1 - i].focus(); } });
});
show(0);

/* Handwriting is written on as it comes into view. */
if (!still) {
  const once = new IntersectionObserver(es => es.forEach(({ target, isIntersecting }) => {
    const cue = target.matches('.cue'); if (!isIntersecting || ((cue || target.closest('.later')) && !column.matches)) return; // in a demo that plays, the scene writes them
    once.unobserve(target); on(target, true, cue ? 'on' : 'in');
  }), { rootMargin: '0px 0px -2% 0px' });
  $$('.hand[data-in], mark, .cue').forEach(e => once.observe(e));
}

/* Any paper in the run opens its own record. */
const papers = $$('[data-paper]');
const openPaper = n => { $$('.paper-record').forEach(r => on(r, r.dataset.record === n)); papers.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.paper === n))); };
/* In one column the record is below the papers, often off screen, so choosing a paper goes to it. */
papers.forEach(b => { b.addEventListener('click', () => { openPaper(b.dataset.paper); if (column.matches) $('.ledger').scrollIntoView(); }); });
openPaper('6');

/* The navigation marks the section being read */
const links = $$('.nav nav a'), places = links.map(a => $(a.getAttribute('href')));
const mark = () => { let at = -1; places.forEach((p, i) => { if (p.getBoundingClientRect().top < innerHeight * .4) at = i; }); links.forEach((a, i) => a.toggleAttribute('aria-current', i === at)); };
addEventListener('scroll', mark, { passive: true }); mark();

/* Section headings: large on the page, or one line under the bar. One short animation joins the two, so a heading never rests halfway. */
const wide = matchMedia('(min-width: 1161px)'), SHRINK = 325, BAR = 56, LINE = 62, REST = BAR + 11; // REST: where a heading's top meets the bar
const smooth = t => t * t * (3 - 2 * t), part = (v, a, b) => Math.min(1, Math.max(0, (v - a) / (b - a)));
const heads = [['agent', 'dl'], ['recipe', '#s-make'], ['build', '#s-build']].map(([id, demo]) => {
  const section = document.getElementById(id), ground = getComputedStyle(section).backgroundColor, line = document.createElement('div'), small = document.createElement('span');
  line.className = 'held'; small.className = 'small'; line.setAttribute('aria-hidden', 'true'); line.style.setProperty('--ground', ground === 'rgba(0, 0, 0, 0)' ? 'var(--paper)' : ground);
  line.append(small); section.prepend(line); return { section, h: $('h2', section), line, small, demo: $(demo, section), lines: [], down: false, firm: id === 'build' };
});
/* Where the browser broke a heading, so its lines can come together as one */
function broken(h) {
  const cjk = /[\u4e00-\u9fff]/.test(h.textContent);
  const pattern = cjk ? /[\u3000-\u303f\uff00-\uffef\u4e00-\u9fff]|[^\s\u3000-\u303f\uff00-\uffef\u4e00-\u9fff]+/g : /\S+/g;
  const walk = document.createTreeWalker(h, NodeFilter.SHOW_TEXT), out = [];
  while (walk.nextNode()) {
    const node = walk.currentNode;
    for (const m of node.data.matchAll(pattern)) {
      const r = document.createRange(); r.setStart(node, m.index); r.setEnd(node, m.index + m[0].length);
      const top = r.getBoundingClientRect().top;
      if (!out.length || Math.abs(top - out.at(-1).top) > 8) out.push({ words: [], top });
      const line = out.at(-1);
      if (cjk && line.words.length && m.index > 0 && /\s/.test(node.data[m.index - 1])) line.words.push(' ');
      line.words.push(m[0]);
    }
  }
  return out.map(l => ({ words: l.words.join(cjk ? '' : ' '), top: l.top - out[0].top }));
}
let docks = false, due = 0;
function measure() {
  heads.forEach(p => { halt(p); p.h.classList.remove('away'); on(p.line, false); p.down = false; }); docks = wide.matches; root.classList.toggle('docks', docks); if (!docks) return;
  heads.forEach(p => {
    const cjk = /[\u4e00-\u9fff]/.test(p.h.textContent), sep = cjk ? '' : ' ';
    const said = broken(p.h), size = getComputedStyle(p.h).fontSize, from = p.line.getBoundingClientRect().left + parseFloat(getComputedStyle(p.line).paddingLeft); let i = 0;
    p.small.textContent = said.map(l => l.words).join(sep); p.line.replaceChildren(p.small); p.x = p.h.getBoundingClientRect().left - from;
    // Each line is matched to its own words in the small heading, so the swap at the end cannot be seen.
    p.lines = said.map(l => {
      const r = document.createRange(); r.setStart(p.small.firstChild, i); r.setEnd(p.small.firstChild, i + l.words.length); i += l.words.length + sep.length;
      const b = r.getBoundingClientRect(), el = document.createElement('span'); el.className = 'big'; el.textContent = l.words; el.style.fontSize = size; p.line.append(el);
      return { el, top: l.top, left: b.left - from, scale: b.width / el.offsetWidth };
    });
  });
  where(); look(true);
}
/* The heading shrinks towards its own top left corner. Its second line slides along its own row, then up beside the first. */
function path(p, off) {
  const frames = p.lines.map(() => []);
  for (let n = 0; n <= 24; n++) {
    const t = n / 24, e = 1 - (1 - t) ** 2.6, along = smooth(part(t, .02, .56)), up = smooth(part(t, .4, .96));
    p.lines.forEach((l, i) => {
      const s = 1 + (l.scale - 1) * e, x = i ? p.x * (1 - along) + l.left * (s / l.scale) * along : p.x + (l.left - p.x) * e, y = off * (1 - e) + l.top * s * (1 - up);
      frames[i].push({ transform: `translate(${x}px, ${y}px) scale(${s})` });
    });
  }
  return frames;
}
function halt(p) { if (!p.runs) return 0; const runs = p.runs, t = runs[0].effect.getComputedTiming().progress ?? 1; p.runs = null; runs.forEach(r => r.cancel()); on(p.line, false, 'moving'); return t; }
function dock(p, down, jump) {
  // A mouse wheel moves the page in big clicks. The further one overshoots, the further along the heading starts, so it never covers the demo.
  const midway = Boolean(p.runs), done = midway ? 1 - halt(p) : down ? Math.min(.55, Math.max(0, REST - 30 - p.y + scrollY) / 300) : 0, off = midway || !down ? 0 : Math.max(-60, Math.min(0, p.y - scrollY - REST)); p.down = down; on(p.line, down);
  if (jump || still) return on(p.h, down, 'away');
  on(p.h, true, 'away'); on(p.line, true, 'moving');
  const runs = p.runs = path(p, off).map((f, i) => p.lines[i].el.animate(down ? f : f.reverse(), { duration: SHRINK, fill: 'both' })); runs.forEach(r => { r.currentTime = done * SHRINK; });
  runs.at(-1).finished.then(() => { if (p.runs !== runs) return; halt(p); on(p.h, p.down, 'away'); }, () => {});
}

/* The arrows step through the page's views: each section's heading and introduction, then its demo, then whatever is left below. */
const hops = $$('.hop button'); let stops = [], aim = null, aimed;
/* Positions are read when the page changes size, never while it scrolls. */
function where() {
  const at = scrollY, H = innerHeight, box = e => { const r = e.getBoundingClientRect(); return [r.top + at, r.bottom + at]; }, end = root.scrollHeight - H, figure = box($('#show')), list = [0];
  if (figure[1] > H) list.push(figure[0] - BAR - 16);
  for (const p of heads) {
    p.y = box(p.h)[0]; const open = p.open = p.y - BAR - 40, work = p.work = Math.min(end, box(p.demo)[0] - BAR - LINE - 14), foot = box(p.section.lastElementChild)[1]; list.push(open);
    if (foot > open + H) { list.push(work); if (foot > work + H) list.push(foot + 40 - H); }
  }
  for (const id of ['compare', 'record', 'key', 'close']) { const h = document.getElementById(`${id}-h`), open = box(h)[0] - BAR - (h.closest('.one') ? 24 : 40), foot = box(h.closest('section').lastElementChild)[1]; list.push(open); if (h.closest('.one') && foot > open + H) list.push(foot + 40 - H); }
  stops = []; [...list, end].map(y => Math.round(Math.min(y, end))).sort((a, b) => a - b).forEach(y => { if (!stops.length || y - stops.at(-1) > 40) stops.push(y); }); if (end - stops.at(-1) > 4) stops[stops.length - 1] = end;
}
const next = way => { const at = aim ?? scrollY; return way > 0 ? stops.find(y => y > at + 8) : stops.findLast(y => y < at - 8); };
hops.forEach(b => b.addEventListener('click', () => { const to = next(+b.dataset.way); if (to === undefined) return; aim = to; clearTimeout(aimed); aimed = setTimeout(() => { aim = null; look(); }, 1200); scrollTo({ top: to }); }));
['wheel', 'touchmove', 'keydown'].forEach(e => addEventListener(e, () => { aim = null; }, { passive: true }));

/* Between a section's two views, its heading has shrunk and the space it left is still on screen. Nobody should be left there, so once the hand has stopped the page carries on the way it was going. Everywhere else it stays where it is put. */
let lastY = scrollY, way = 1, asked = 0, quiet = 130, resting, pressed = false;
function settle() {
  if (!docks || still || pressed || aim !== null || performance.now() - asked > 1500) return;
  const at = scrollY, p = heads.find(q => at > q.open + 26 && at < q.work - (way > 0 ? 3 : 40)), firm = heads.find(q => q.firm);
  if (p) scrollTo({ top: Math.round(way > 0 ? p.work : p.open) }); else if (way < 0 && at > firm.work + 3 && at < firm.work + 180) scrollTo({ top: Math.round(firm.work) });
}
/* The walkthrough fills the screen exactly, so a wheel that would carry the reader past that place stops on it, and a moment later scrolls on as usual. */
let passed = scrollY, stopped = false;
function stopHere() {
  const at = scrollY, from = passed, firm = heads.find(q => q.firm), y = Math.round(firm.work || 0); passed = at;
  if (!docks || still || stopped || pressed || aim !== null || performance.now() - asked > 400 || !(from < y - 2 && at >= y - 2 || from > y + 2 && at <= y + 2)) return;
  stopped = true; on(root, true, 'stopped'); scrollTo({ top: y, behavior: 'instant' }); passed = y; const since = performance.now();
  const free = () => { const now = performance.now(); if (now - since > 900 || now - asked > 90) { stopped = false; on(root, false, 'stopped'); passed = scrollY; } else setTimeout(free, 40); };
  setTimeout(free, 450);
}
const later = () => { clearTimeout(resting); resting = setTimeout(settle, quiet); };
// A mouse wheel comes in separate clicks, so it gets longer to finish than a trackpad.
addEventListener('wheel', e => { asked = performance.now(); quiet = Math.abs(e.deltaY) >= 40 || e.deltaMode ? 300 : 130; later(); }, { passive: true });
['keydown', 'touchmove'].forEach(e => addEventListener(e, () => { asked = performance.now(); quiet = 300; }, { passive: true }));
addEventListener('pointerdown', () => { pressed = true; }); ['pointerup', 'pointercancel'].forEach(e => addEventListener(e, () => { pressed = false; }));

function look(first) {
  due = 0; if (!docks) return; const at = scrollY; if (at !== lastY) way = Math.sign(at - lastY); lastY = at;
  for (const p of heads) { const y = p.y - at, down = p.down ? y < REST + 3 : y < REST - 1; if (down !== p.down) dock(p, down, first || y < -700 || y > innerHeight); }
  hops.forEach(b => { b.disabled = next(+b.dataset.way) === undefined; });
}
const ask = () => { if (!due) due = requestAnimationFrame(() => look()); };
addEventListener('scroll', () => { stopHere(); ask(); later(); }, { passive: true });
document.fonts.ready.then(() => { measure(); let w = innerWidth; addEventListener('resize', () => { if (innerWidth !== w) { w = innerWidth; measure(); } else if (docks) { where(); look(true); } }); new ResizeObserver(() => { if (docks) { where(); ask(); } }).observe($('main')); });

$$('button[data-copy]').forEach(b => b.addEventListener('click', async () => {
  const el = document.getElementById(b.dataset.copy);
  try { await navigator.clipboard.writeText(el.textContent); b.textContent = I18N.copied; } catch { getSelection().selectAllChildren(el); b.textContent = I18N.selected; }
  setTimeout(() => { b.textContent = I18N.copy; }, 1800);
}));
})();
