// The diagnosis' preview (src/diagnosisui.tsx) in a document of its own, in headless Chrome over CDP: its button opens it, and all of it can be read
// and left with the pad or a finger. Made-up documents: the repo's example, one with nothing, and one with everything at its longest.
// It's a model of Steam (stubs/, entry.js): not seen on a console. Usage: DRIVE=diagnosis.mjs sh run.sh [outdir]
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
const [port, out] = [process.argv[2], process.argv[3]];
mkdirSync(`${out}/png`, { recursive: true });
const DIR = new URL(".", import.meta.url).pathname;
const SIZES = [["small", 854, 508], ["800", 1280, 800], ["ally", 1920, 1080]];
const BAR = 40; // Steam's bottom bar, as the bench draws it
const MIN_PX = 11, MIN_CONTRAST = 4.5; // the least of the other dialogs; WCAG AA for small text
const T = { es: { copy: "Copiar diagnóstico", idle: "Al copiarlo se sustituye", ok: "Copiado.", no: "No se ha copiado: el portapapeles", none: "No se ha copiado: desde aquí", hang: "No se sabe si", refused: "No se ha copiado: este diagnóstico", waits: "Copiando…",
    open: "Ver diagnóstico", loading: "Preparando", close: "Cerrar", title: "Diagnóstico", raw: "Contenido exacto" },
  en: { copy: "Copy the diagnosis", idle: "Copying it replaces", ok: "Copied.", no: "Not copied: the clipboard didn't", none: "Not copied: the clipboard can't", hang: "It can't be told", refused: "Not copied: this diagnosis", waits: "Copying…",
    open: "See the diagnosis", loading: "Preparing", close: "Close", title: "Diagnosis", raw: "Exact content" } };

const EXAMPLE = JSON.parse(readFileSync(`${DIR}diagnosis.json`, "utf8")).text;
const filled = (f) => { const d = JSON.parse(EXAMPLE); f(d); return JSON.stringify(d); };
const each = (o, v) => { for (const k of Object.keys(o)) o[k] = v; };
const DOCS = {
  example: EXAMPLE,
  nothing: filled((d) => {
    d.device = null; d.games.total = 0; each(d.games.states, 0);
    for (const c of Object.values(d.games.can)) each(c.status, 0), each(c.reason, 0);
    d.sessions.total = 0; each(d.sessions.verdicts, 0);
    for (const m of Object.values(d.metrics)) Object.assign(m, { n: 0, p25: null, p50: null, p75: null });
  }),
  full: filled((d) => {
    d.device = "steam_deck_oled"; d.plugin = [10, 10, 10]; d.games.total = 12000; each(d.games.states, 1000);
    for (const c of Object.values(d.games.can)) each(c.status, 1714), each(c.reason, 1714);
    each(d.sessions.verdicts, 12345); d.sessions.total = 65000; each(d.left_out, 12345);
    each(d.sessions.no_proof, 12345); each(d.sessions.changed, 12345); each(d.sessions.verdict_reasons, 12345);
    for (const m of Object.values(d.metrics)) Object.assign(m, { n: 12345, p25: 1234.5, p50: 1235.5, p75: 1236.5 });
  }),
};

const tabs = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const ws = new WebSocket(tabs.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let id = 0;
const wait = new Map();
ws.addEventListener("message", (m) => { const d = JSON.parse(m.data); if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); } });
const send = (method, params = {}) => new Promise((r) => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => {
  const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400));
  return r.result?.result?.value;
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await send("Page.enable");
const results = [];
let fails = 0;
const check = (name, cond, info) => { results.push(`${cond ? "ok  " : "FAIL"} ${name}${info === undefined || cond ? "" : "  " + JSON.stringify(info).slice(0, 700)}`); if (!cond) fails++; };
const shot = async (name) => writeFileSync(`${out}/png/${name}.png`, Buffer.from((await send("Page.captureScreenshot", { format: "png" })).result.data, "base64"));

// What the checks look at, in the page
const LIB = `(() => { const d = __doc, w = d.defaultView, H = () => w.innerHeight - ${BAR};
  const box = () => d.querySelector('.aa-rs-scroll');
  const texts = () => { const o = [], it = d.createTreeWalker(d.querySelector('.aa-rs-modal'), 4); for (let n; (n = it.nextNode());) if (n.data.trim() && !n.parentElement.closest('style')) o.push(n); return o; };
  const lines = (n) => { const r = d.createRange(); r.selectNodeContents(n); return [...r.getClientRects()].filter((x) => x.width > 0); };
  const rgb = (s) => (s.match(/[\\d.]+/g) || []).map(Number);
  const lum = (c) => { const f = c.slice(0, 3).map((x) => (x /= 255) <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const back = (e) => { const up = []; for (; e; e = e.parentElement) up.push(rgb(w.getComputedStyle(e).backgroundColor)); let c = [14, 20, 27]; for (const b of up.reverse()) { const a = b.length > 3 ? b[3] : 1; if (b.length >= 3) c = c.map((x, i) => x * (1 - a) + b[i] * a); } return c; };
  window.L = {
    look: () => { const m = d.querySelector('.steam-modal').getBoundingClientRect(), b = box().getBoundingClientRect(), t = d.querySelector('.aa-rs-mt').getBoundingClientRect(), o = d.querySelector('.steam-modal');
      return { top: m.top, bottom: m.bottom, limit: H(), boxBottom: b.bottom, boxH: Math.round(b.height), titleTop: t.top, outer: o.scrollHeight - o.clientHeight, title: d.querySelector('.aa-rs-mt').textContent,
        panel: [...d.styleSheets].some((s) => [...s.cssRules].some((x) => /\\.aa-root|\\.aa-card\\b/.test(x.cssText))) }; },
    /** Text out of the box at the sides, over other text, or that its own element cuts */
    cut: () => { const b = box().getBoundingClientRect(), bad = [];
      for (const n of texts()) for (const r of lines(n)) if (r.left < b.left - .5 || r.right > b.right + .5) bad.push(['side', n.data.slice(0, 40), Math.round(r.right - b.right)]);
      for (const e of d.querySelectorAll('.aa-rs-modal *')) if (e.scrollWidth > e.clientWidth + 1 && e.clientWidth && w.getComputedStyle(e).display !== 'inline') bad.push(['wide', e.className, e.textContent.slice(0, 40)]);
      const all = texts().flatMap((n) => lines(n).map((r) => ({ r, s: n.data.slice(0, 30), n })));
      for (let i = 0; i < all.length; i++) for (let j = i + 1; j < Math.min(all.length, i + 40); j++) { const p = all[i].r, q = all[j].r; if (all[i].n !== all[j].n && Math.min(p.right, q.right) - Math.max(p.left, q.left) > 1 && Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > 4) bad.push(['over', all[i].s, all[j].s]); }
      return bad; },
    /** Letters too small, or too like what's behind them */
    faint: (least, within) => texts().filter((n) => !within || within.contains(n)).map((n) => { const c = w.getComputedStyle(n.parentElement), p = lum(rgb(c.color)), q = lum(back(n.parentElement)); return [parseFloat(c.fontSize), Math.round((Math.max(p, q) + .05) / (Math.min(p, q) + .05) * 10) / 10, n.data.slice(0, 30)]; })
      .filter(([px, k]) => px < ${MIN_PX} || k < least),
    /** The lines of text that are whole on screen now, by their number: what's been read */
    seen: () => { const b = box().getBoundingClientRect(), o = []; let i = 0; for (const n of texts()) { const inBox = box().contains(n); for (const r of lines(n)) { if (!inBox || (r.top >= b.top - 1 && r.bottom <= Math.min(b.bottom, H()) + 1)) o.push(i); i++; } } return { o, n: i }; },
    line: (k) => { let i = 0; for (const n of texts()) for (const r of lines(n)) if (i++ === k) return n.data.slice(0, 50) + ' (' + Math.round(r.top) + ')'; },
    focus: () => { const a = d.activeElement, all = [...d.querySelectorAll('.aa-rs-stop, .aa-rs-modal button')], b = box().getBoundingClientRect(), r = a.getBoundingClientRect(), c = w.getComputedStyle(a);
      return { i: all.indexOf(a), n: all.length, on: a.classList.contains('gpfocus'), whole: r.top >= b.top - 1 && r.bottom <= Math.min(b.bottom, H()) + 1, h: Math.round(r.height), button: a.tagName === 'BUTTON' ? a.textContent.trim() : null, ring: c.boxShadow !== 'none' || a.tagName === 'BUTTON', st: Math.round(box().scrollTop) }; },
    /** The rows drawn, with their two texts: as many as the document has, and none empty */
    rows: () => { const r = [...d.querySelectorAll('.aa-rs-stop > div')].filter((e) => e.children.length === 2 && [...e.children].every((x) => x.tagName === 'SPAN')); return { drawn: r.length, empty: r.filter((e) => [...e.children].some((x) => !x.textContent.trim())).length, has: __view.sections.reduce((n, s) => n + s.rows.length, 0), titles: d.querySelectorAll('.aa-rs-sk').length, sections: __view.sections.length }; },
    raw: () => { const s = [...d.querySelectorAll('.aa-rs-stop')].map((e) => e.textContent), i = s.findIndex((x) => x.startsWith(${JSON.stringify("@RAW")})); return s.slice(i + 1, -1).join(''); }, // (the last part is what's said of copying it)
    said: () => d.querySelector('[role=status]').textContent,
  }; })()`;

async function open(lang, w, h, text, cb = "ok") {
  await send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: `file://${DIR}page.html?kind=diagnosis&w=${w}&h=${h}&lang=${lang}&steam=1&cb=${cb}&dx=${encodeURIComponent(text)}` });
  let title = "";
  for (let i = 0; i < 50 && title !== "READY"; i++) { await sleep(100); title = await ev("document.title").catch(() => ""); }
  if (title !== "READY") throw new Error(`${lang} ${w}x${h}: the bench did not load (${title})`);
  await ev(LIB.replace("@RAW", T[lang].raw));
  const row = "__doc.getElementById('root').textContent";
  const a = await ev(row);
  await ev(`__press(${JSON.stringify(T[lang].open)})`); await sleep(40);
  await ev(`__press(${JSON.stringify(T[lang].loading)})`); await sleep(40); // pressed again as it waits
  const b = await ev(row), early = await ev("!!window.__lastModal");
  await ev("__answer()"); await sleep(60);
  const c = await ev(row), calls = await ev("__calls.filter((x) => x === 'diagnosis_preview').length"), what = await ev("__openLast()");
  await sleep(250);
  return { before: a.startsWith(T[lang].open), waits: b.startsWith(T[lang].loading) && !early, after: c.startsWith(T[lang].open), calls, what };
}
const closed = () => ev("__calls.filter((x) => x === 'closed').length");

for (const [doc, text] of Object.entries(DOCS)) for (const lang of ["es", "en"]) for (const [size, w, h] of SIZES) {
  const at = `${doc} ${lang} ${size}`;
  const o = await open(lang, w, h, text);
  check(`${at}: the button asks once, says it's being prepared, and opens the dialog`, o.before && o.waits && o.after && o.calls === 1 && o.what === "diagnosis", o);
  const m = await ev("L.look()");
  check(`${at}: the dialog and its box fit above Steam's bar, with one scroll and without the panel's CSS`, m.top >= 0 && m.bottom <= m.limit + 1 && m.boxBottom <= m.limit + 1 && m.titleTop >= m.top && m.outer <= 1 && !m.panel && m.title === T[lang].title, m);
  const cut = await ev("L.cut()"), faint = await ev(`L.faint(${MIN_CONTRAST})`), rows = await ev("L.rows()");
  check(`${at}: no text is cut at the sides nor over another`, cut.length === 0, cut.slice(0, 6));
  check(`${at}: every text is at least ${MIN_PX} px, with a contrast of ${MIN_CONTRAST} or more`, faint.length === 0, faint.slice(0, 6));
  check(`${at}: every row of the document is there, each section under its title`, rows.drawn === rows.has && rows.empty === 0 && rows.titles === rows.sections + 1 && (doc !== "full" || rows.drawn === 39), rows);
  check(`${at}: the exact content is the whole document`, (await ev("L.raw()")) === text);
  await shot(`${at.replaceAll(" ", "-")}-0-top`);

  // the pad, down to the end: each stop is shown with its mark, and every line of text gets to be on screen
  let f = await ev("L.focus()");
  check(`${at}: it opens on its first part, marked`, f.i === 0 && f.on && f.ring && f.st === 0, f);
  const read = new Set((await ev("L.seen()")).o), lost = [], tall = [], dim = [];
  let steps = 0;
  for (; f.i < f.n - 1 && steps < 200; steps++) {
    const was = f.i;
    await ev("__padDown()"); await sleep(20);
    f = await ev("L.focus()");
    if (f.i !== was + 1 || !f.on || !f.ring) lost.push([was, f.i]);
    if (!f.whole) tall.push([f.i, f.h, m.boxH]);
    (await ev("L.seen()")).o.forEach((x) => read.add(x));
    if (!f.button) dim.push(...await ev(`L.faint(${MIN_CONTRAST}, __doc.activeElement)`));
  }
  const all = (await ev("L.seen()")).n, unread = [];
  for (let k = 0; k < all; k++) if (!read.has(k)) unread.push(await ev(`L.line(${k})`));
  check(`${at}: down with the pad, one part at a time, none skipped and each with its mark`, lost.length === 0 && steps === f.n - 1, { lost, steps, n: f.n });
  check(`${at}: …each whole on screen as it's reached`, tall.length === 0, { "part, its height, the box's": tall });
  check(`${at}: …and with the pad on it, a contrast of ${MIN_CONTRAST} or more too`, dim.length === 0, dim.slice(0, 6));
  check(`${at}: …and no line of text is left without having been on screen`, unread.length === 0, { n: unread.length, of: all, unread: unread.slice(0, 5) });
  check(`${at}: the last one is Copy, on screen with what it replaces, and nothing's copied by getting there`, f.button === T[lang].copy && f.whole && (await ev("L.said()")).startsWith(T[lang].idle) && (await ev("__copied.length")) === 0, f);
  await sleep(700);
  const g = await ev("L.focus()");
  check(`${at}: once there, neither the focus nor the scroll moves by itself`, g.i === f.i && g.st === f.st, { f, g });
  await shot(`${at.replaceAll(" ", "-")}-1-end`);
  const none = await closed();
  await ev("__padUp()"); await sleep(20);
  check(`${at}: Close is before it: the pad gets there first`, (await ev("L.focus()")).button === T[lang].close);
  await ev("__padA()");
  check(`${at}: nothing closes it on the way, and A on Close does, once`, none === 0 && (await closed()) === 1);
  for (let k = 0; k < f.n; k++) { await ev("__padUp()"); await sleep(5); }
  const u = await ev("L.focus()");
  check(`${at}: back up to the first part, whole`, u.i === 0 && u.whole && u.st <= 8, u);
  await ev("__padB()");
  const b1 = await closed();
  for (let k = 0; k < f.n >> 1; k++) await ev("__padDown()");
  await ev("__padB()");
  check(`${at}: B closes it, from the first part and from the middle`, b1 === 2 && (await closed()) === 3);

  // a finger: to the end, and the pad goes on from what's on screen
  await open(lang, w, h, text);
  const r = await ev("(() => { const b = __doc.querySelector('.aa-rs-scroll').getBoundingClientRect(); return { top: b.top, h: b.height } })()"), x = Math.round(w / 2), y = Math.round(r.top + r.h - 14);
  const end = () => ev("(() => { const b = __doc.querySelector('.aa-rs-scroll'); return b.scrollTop + b.clientHeight >= b.scrollHeight - 2 })()");
  let drags = 0;
  for (; drags < 80 && !(await end()); drags++) {
    await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] });
    for (let i = 1; i <= 8; i++) { await send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x, y: y - i * Math.round(r.h / 10) }] }); await sleep(4); }
    await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await sleep(60);
  }
  await sleep(900);
  const seen = await ev("L.seen()"), stays = await end();
  check(`${at}: a finger gets to the end, and it stays there`, stays && seen.o.includes(seen.n - 1) && seen.o.includes(seen.n - 2), { drags, stays, last: seen.o.at(-1), n: seen.n });
  const top = (await ev("L.focus()")).st;
  await ev("__padDown()"); await sleep(60);
  const p = await ev("L.focus()");
  check(`${at}: …and then the pad goes on from there, not from the start`, p.whole && p.st >= top - r.h, { top, p });
}

// the copy, with a made-up clipboard that takes it, says no, isn't there or never answers: what's said, what it was given, and where the focus stays
for (const lang of ["es", "en"]) for (const [size, w, h] of SIZES) for (const cb of ["ok", "no", "none", "hang", "refused"]) {
  const at = `copy ${cb} ${lang} ${size}`, text = cb === "refused" ? filled((d) => { d.note = "ZQX"; }) : EXAMPLE;
  await open(lang, w, h, text, cb === "refused" ? "ok" : cb);
  for (let k = (await ev("L.focus()")).n; k > 0; k--) await ev("__padDown()");
  await sleep(700);
  const was = await ev("L.focus()");
  await ev("__padA()"); await ev("__padA()"); await sleep(60); // twice in a row
  if (cb === "hang") {
    check(`${at}: it says it's copying, with the focus on its button`, (await ev("L.said()")) === T[lang].waits && (await ev("L.focus()")).i === was.i);
    await sleep(5200);
  }
  const said = await ev("L.said()"), f = await ev("L.focus()"), got = await ev("__copied"), other = await ev("__calls.filter((x) => x !== 'diagnosis_preview')");
  const wrote = cb === "none" || cb === "refused" ? [] : [text];
  check(`${at}: it says what happened, and only a copy that was made is told as one`, said.startsWith(T[lang][cb]) && (cb === "ok") === said.startsWith(T[lang].ok), said);
  check(`${at}: the clipboard of the dialog's window gets the exact text, or nothing, and no more while it hasn't answered; and nothing else is asked for`, JSON.stringify([...new Set(got)]) === JSON.stringify(wrote) && got.length <= (cb === "hang" ? 1 : 2) && other.length === 0, { n: got.length, other });
  check(`${at}: neither the focus, the scroll nor the buttons move, and it can all be read`, was.button === T[lang].copy && f.button === was.button && f.i === was.i && f.on && f.whole && Math.abs(f.st - was.st) <= 1 && f.h === was.h && (await ev("L.cut()")).length === 0 && (await ev(`L.faint(${MIN_CONTRAST})`)).length === 0, { was, f });
  const seen = await ev("(() => { const r = __doc.querySelector('[role=status]').getBoundingClientRect(), b = __doc.querySelector('.aa-rs-scroll').getBoundingClientRect(); return r.top >= b.top - 1 && r.bottom <= b.bottom + 1 })()");
  check(`${at}: what's said is on screen with the button`, seen);
  await shot(at.replaceAll(" ", "-"));
}
writeFileSync(`${out}/results.txt`, results.join("\n") + `\n\n${results.length - fails}/${results.length} passed\n`);
console.log(results.filter((x) => x.startsWith("FAIL")).join("\n") + `\n\n${results.length - fails}/${results.length} passed`);
process.exit(fails ? 1 : 0);
