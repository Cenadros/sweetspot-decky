// Drives the separate-document bench (run.sh) in headless Chrome over CDP and asserts what V1 and V2 found on the Ally:
// dialogs without the panel's CSS (V1); Steam's DialogButton disabled by its class `Disabled` without the attribute,
// Steam's 40 px bottom bar over the window, and a touch fling that passes the end and bounces back (V2).
// Usage: node drive.mjs <port> <outdir>
import { writeFileSync, mkdirSync } from "node:fs";
const [port, out] = [process.argv[2], process.argv[3]];
mkdirSync(`${out}/png`, { recursive: true });
const DIR = new URL(".", import.meta.url).pathname;
const ROWS = [["bUseVSync", "True"], ["r.ViewDistance", "2"], ["sg.AntiAliasingQuality", "3"], ["sg.EffectsQuality", "3"],
  ["sg.FoliageQuality", "3"], ["sg.GlobalIlluminationQuality", "3"], ["sg.PostProcessQuality", "3"], ["sg.ReflectionQuality", "3"],
  ["sg.ShadowQuality", "3"], ["sg.ShadingQuality", "3"], ["sg.TextureQuality", "3"], ["ResolutionSizeX", "1280"]];
const PV = { ok: true, digest: "d41d8cd98f00b204", sent: 12, removed: 2, request: { name: "Lumen Drift", engine: "Unreal Engine",
  format: "ini", device: "ROG Ally X", settings: ROWS.map(([label, value]) => ({ label, value })) } };
// Every research asked for, whichever way: the right one is just "research_game" (entry.js, RESEARCH)
const asked = async () => (await ev("__calls")).filter((c) => /^order |research_game/.test(c));
const SIZES = [["800", 1280, 800], ["ally", 1920, 1080], ["v1", 854, 508]];
const BAR = 40; // Steam's bottom bar, as the bench draws it
const LOCKED = "rgb(42, 47, 56)", PRIMARY = "rgb(26, 159, 255)";
const SETTLED_MS = 650; // > SETTLE_MS + SAMPLE_MS (research.ts) with room for the bench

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
const check = (name, cond, info = "") => { results.push(`${cond ? "ok  " : "FAIL"} ${name}${info ? "  " + info : ""}`); if (!cond) fails++; };

async function open(kind, lang, w, h, extra = "") {
  await send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  const q = `kind=${kind}&w=${w}&h=${h}&lang=${lang}${extra}&pv=${encodeURIComponent(JSON.stringify(PV))}`;
  await send("Page.navigate", { url: `file://${DIR}page.html?${q}` });
  let title = "";
  for (let i = 0; i < 50 && title !== "READY"; i++) { await sleep(100); title = await ev("document.title").catch(() => ""); }
  if (title !== "READY") throw new Error(`${kind} ${lang} ${w}x${h}: the bench did not load (${title})`);
  await sleep(250); // fonts and the first layout
}
const btn = (t) => `[...__doc.querySelectorAll('button')].find(b=>b.textContent.trim().replace(/^🔒\\s*/,'').startsWith(${JSON.stringify(t)}))`;
// disabled the way either DialogButton does it: Steam's class or the native attribute
const disabled = (t) => ev(`(()=>{const b=${btn(t)}; return b? (b.hasAttribute('disabled')||b.classList.contains('Disabled')) : 'missing'})()`);
const look = (t, focus = false) => ev(`(()=>{const b=${btn(t)}; __doc.querySelectorAll('.gpfocus').forEach(e=>e.classList.remove('gpfocus')); if(${focus}) b.classList.add('gpfocus');
  const c=__doc.defaultView.getComputedStyle(b), i=b.querySelector('.aa-rs-lock svg'), r=i&&i.getBoundingClientRect();
  return {bg:c.backgroundColor, color:c.color, lock:!!(r&&r.width>=8&&r.height>=8&&__doc.defaultView.getComputedStyle(i).display!=='none'), before:c&&__doc.defaultView.getComputedStyle(b,'::before').content}})()`);
const metrics = () => ev(`(()=>{const d=__doc, w=d.defaultView, box=d.querySelector('.aa-rs-scroll'), r=box&&box.getBoundingClientRect();
  const panel=[...d.styleSheets].some(s=>[...s.cssRules].some(x=>/\\.aa-root|\\.aa-card\\b/.test(x.cssText)));
  const hint=d.querySelector('.aa-rs-more'), hr=hint&&hint.getBoundingClientRect();
  const atHint=hr&&[hr.top+2, hr.bottom-2].every(y=>{const e=d.elementFromPoint(hr.left+hr.width/2,y); return !!(e&&hint.contains(e))});
  return {vh:w.innerHeight, box:r&&{top:r.top,bottom:r.bottom,h:r.height,sh:box.scrollHeight}, more:!!hint, hintBottom:hr&&hr.bottom, hintShown:!!atHint,
    hint:(hint||{}).textContent||'', panelCss:panel, own:!!d.querySelector('.aa-rs-modal > style'),
    title:w.getComputedStyle(d.querySelector('.aa-rs-mt')).fontSize}})()`);
// the last part on screen: inside the box and above Steam's bar
const ENDVIS = `(()=>{const d=__doc, b=d.querySelector('.aa-rs-scroll'), f=d.querySelector('.aa-rs-end'); if(!b||!f) return false; const r=b.getBoundingClientRect(), e=f.getBoundingClientRect();
  return e.bottom<=Math.min(r.bottom, d.defaultView.innerHeight-${BAR})+1 && e.top>=r.top-1})()`;
const walk = async (n) => { for (let i = 0; i < n; i++) { await ev("__padDown()"); await sleep(140); } };
const scrollTo = (y) => ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll'); b.scrollTop=${y}; b.dispatchEvent(new Event('scroll')); return b.scrollTop})()`);
const shot = async (name) => {
  const r = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${out}/png/${name}.png`, Buffer.from(r.result.data, "base64"));
};
const T = {
  es: { on: "Activar", notNow: "Ahora no", research: "Investigar", back: "Volver", cancel: "Cancelar" },
  en: { on: "Turn on", notNow: "Not now", research: "Research", back: "Back", cancel: "Cancel" },
};
// a finger drag up over the box while sampling scroll, end and button every ~30 ms, during and after the fling
async function touchSampled(w, label, drags) {
  const r = (await metrics()).box;
  const tx = Math.round(w / 2), y0 = Math.round(Math.min(r.bottom, (await ev("__doc.defaultView.innerHeight")) - BAR) - 12);
  const samples = [];
  let sampling = true;
  const t0 = Date.now();
  const sampler = (async () => {
    while (sampling) {
      const s = await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll'), x=${btn(label)}; return {st:b.scrollTop, end:${ENDVIS}, dis:x.hasAttribute('disabled')||x.classList.contains('Disabled')}})()`);
      samples.push({ t: Date.now() - t0, ...s });
      await sleep(30);
    }
  })();
  for (let k = 0; k < drags; k++) {
    await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: tx, y: y0 }] });
    for (let i = 1; i <= 12; i++) { await send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: tx, y: y0 - i * Math.round(r.h / 14) }] }); await sleep(12); }
    await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await sleep(120);
  }
  // after the fling: keep sampling until the scroll stood still and past the settle time
  let still = 0, last = -1;
  for (let k = 0; k < 60 && still < 4; k++) { await sleep(150); const st = await ev("__doc.querySelector('.aa-rs-scroll').scrollTop"); still = st === last ? still + 1 : 0; last = st; }
  await sleep(SETTLED_MS);
  sampling = false;
  await sampler;
  return samples;
}
// V3: after a touch read, the document's focus is still on the first part; unlocking re-renders the buttons and Steam
// scrolls that element back into view (the bench's Steam mode does the same). The box must keep the reader's position
// without moving the focus to the button; a touch or a pad move right after must still move freely.
const ACTIVE = `(()=>{const a=__doc.activeElement; const all=[...__doc.querySelectorAll('.aa-rs-stop,button')]; return all.indexOf(a&&a.closest&&a.closest('.aa-rs-stop,button'))})()`;
// fingers up the box until it is at its end, then hands off: nothing else moves it
async function touchToEnd(w) {
  const atEnd = () => ev("(()=>{const b=__doc.querySelector('.aa-rs-scroll'); return b.scrollTop + b.clientHeight >= b.scrollHeight - 2})()");
  for (let k = 0; k < 12 && !(await atEnd()); k++) { await flick(w, 1); await sleep(150); }
  await sleep(SETTLED_MS);
}
async function afterTouchUnlock(id, tag, w, h, steam, kind, label) {
  await open(kind, lang0, w, h, steam);
  await touchToEnd(w);
  await sleep(500);
  const s = await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll'), x=${btn(label)}; return {st:Math.round(b.scrollTop), max:b.scrollHeight-b.clientHeight, end:${ENDVIS}, on:!(x.hasAttribute('disabled')||x.classList.contains('Disabled')), btnFocus:x.classList.contains('gpfocus')||__doc.activeElement===x, jumps:window.__jumps||0}})()`);
  check(`${id} ${tag}: after a touch read unlocks, the box stays where the reader was (no jump to the start)`, s.on && s.end && s.st >= s.max - 3 && (!steam || s.jumps >= 1), JSON.stringify(s));
  check(`${id} ${tag}: …and the focus was not moved to the button that acts`, !s.btnFocus && (await ev(ACTIVE)) !== (await ev(`[...__doc.querySelectorAll('.aa-rs-stop,button')].indexOf(${btn(label)})`)));
  // a finger that was already down when it unlocked: its moves alone (no new touchstart) count as the reader's
  await open(kind, lang0, w, h, steam);
  await touchToEnd(w);
  const held = await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll'); const top=b.scrollTop, to=Math.round(top/2); __doc.dispatchEvent(new Event('touchmove')); b.scrollTop=to; return {top, to}})()`);
  await sleep(300);
  const moved = await ev("__doc.querySelector('.aa-rs-scroll').scrollTop");
  check(`${id} ${tag}: a finger kept down through the unlock still scrolls (its moves count)`, held.top > 40 && Math.abs(moved - held.to) <= 2, `${Math.round(held.top)} → ${Math.round(moved)} (to ${held.to})`);
  // a touch right after unlocking moves freely (the hold yields to the reader)
  await open(kind, lang0, w, h, steam);
  await touchToEnd(w);
  const before = await ev("__doc.querySelector('.aa-rs-scroll').scrollTop");
  await flick(w, -1);
  await sleep(400);
  const after = await ev("__doc.querySelector('.aa-rs-scroll').scrollTop");
  check(`${id} ${tag}: a touch right after unlocking scrolls back up freely`, after < before - 40, `${Math.round(before)} → ${Math.round(after)}`);
  // V4: from touch to pad. Steam's pad continues from the document's focus; the first press must not take the reader
  // back to the start, nor onto the button that acts; pressing on reaches the safe button first
  await open(kind, lang0, w, h, steam);
  await touchToEnd(w);
  const e0 = await ev("__doc.querySelector('.aa-rs-scroll').scrollTop");
  const act = await ev(`[...__doc.querySelectorAll('.aa-rs-stop,button')].indexOf(${btn(label)})`);
  await ev("__padDown()"); await sleep(300);
  const p = await ev(`(()=>({st:Math.round(__doc.querySelector('.aa-rs-scroll').scrollTop), active:${ACTIVE}}))()`);
  check(`${id} ${tag}: from touch to pad, the first press stays where the reader was (not back to the start)`, p.st >= e0 - 30 && p.active >= 0, JSON.stringify({ e0: Math.round(e0), ...p }));
  check(`${id} ${tag}: …and it is not on the button that acts`, p.active !== act, JSON.stringify({ act, ...p }));
  let firstBtn = null;
  for (let k = 0; k < 20 && firstBtn == null; k++) {
    const t = await ev(`(()=>{const a=__doc.activeElement; return a&&a.tagName==='BUTTON'? a.textContent.trim() : null})()`);
    if (t != null) firstBtn = t; else { await ev("__padDown()"); await sleep(160); }
  }
  check(`${id} ${tag}: pressing on from there, the first button is the safe one`, firstBtn != null && firstBtn.startsWith(kind === "consent" ? T[lang0].notNow : T[lang0].back), String(firstBtn));
  // and from touch to pad up: no jump to the start either
  await open(kind, lang0, w, h, steam);
  await touchToEnd(w);
  const u0 = await ev("__doc.querySelector('.aa-rs-scroll').scrollTop");
  await ev("__padUp()"); await sleep(300);
  const u = await ev("Math.round(__doc.querySelector('.aa-rs-scroll').scrollTop)");
  const boxH = (await metrics()).box.h;
  check(`${id} ${tag}: from touch to pad, pad up moves one part, not to the start`, u > 0 && u >= u0 - boxH, `${Math.round(u0)} → ${u}`);
}
// one quick finger stroke over the box's text: dir 1 scrolls down, -1 scrolls up
async function flick(w, dir) {
  const r = (await metrics()).box;
  const vh = await ev("__doc.defaultView.innerHeight");
  const top = Math.round(r.top + 14), bot = Math.round(Math.min(r.bottom, vh - BAR) - 14), tx = Math.round(w / 2);
  const [a, b] = dir > 0 ? [bot, top] : [top, bot];
  await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: tx, y: a }] });
  for (let i = 1; i <= 8; i++) { await send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: tx, y: Math.round(a + (b - a) * i / 8) }] }); await sleep(12); }
  await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
}
let lang0 = "es";
// the first enabled sample must follow ≥ 120 ms where the end showed at one unchanged scroll position
function unlockedOnlyWhenSettled(samples) {
  const i = samples.findIndex((s) => !s.dis);
  if (i < 0) return { ok: true, unlocked: false };
  for (let j = i - 1; j >= 0; j--) {
    if (!samples[j].end || samples[j].st !== samples[i - 1].st) return { ok: samples[i - 1].t - samples[j + 1].t >= 100, unlocked: true, stable: samples[i - 1].t - samples[j + 1].t };
  }
  return { ok: samples[i - 1]?.end === true, unlocked: true };
}

// MODALDOC_ONLY=advanced runs only the Advanced settings block (a local shortcut; CI runs everything)
const ONLY = process.env.MODALDOC_ONLY || "";
for (const mode of ONLY === "advanced" ? [] : ["steam", "native"]) {
  const steam = mode === "steam" ? "&steam=1" : "";
  for (const lang of ["es", "en"]) {
    const L = T[lang];
    lang0 = lang;
    for (const [sz, w, h] of SIZES) {
      const tag = `${mode} ${sz}-${lang}`;
      // ---- 04 consent
      await open("consent", lang, w, h, steam);
      let m = await metrics();
      check(`04 ${tag}: own stylesheet, no panel CSS in the dialog's document`, m.own && !m.panelCss && m.title === "18px", JSON.stringify({ own: m.own, panelCss: m.panelCss, title: m.title }));
      check(`04 ${tag}: the box fits above Steam's bar`, m.box.h > 0 && m.box.bottom <= m.vh - BAR, `box ${Math.round(m.box.top)}–${Math.round(m.box.bottom)} / bar at ${m.vh - BAR}`);
      const fits = m.box.sh <= m.box.h + 1;
      if (sz !== "ally") check(`04 ${tag}: the notice scrolls at this size (the full set of checks runs)`, !fits, `sh ${m.box.sh} / box ${Math.round(m.box.h)}`);
      results.push(`     04 ${tag}: branch ${fits ? "fits" : "scrolls"}`);
      if (!fits) {
        check(`04 ${tag}: start — Activar disabled (${mode === "steam" ? "class Disabled, no attribute" : "attribute"}), hint shown`, (await disabled(L.on)) === true && m.more, m.hint.slice(0, 50));
        if (mode === "steam") check(`04 ${tag}: Steam's way — no disabled attribute on Activar`, (await ev(`${btn(L.on)}.hasAttribute('disabled')`)) === false);
        check(`04 ${tag}: the hint is on screen, not under Steam's bar`, m.hintShown && m.hintBottom <= m.vh - BAR, `hint bottom ${Math.round(m.hintBottom)} / bar ${m.vh - BAR}`);
        const lk = await look(L.on), lkf = await look(L.on, true);
        check(`04 ${tag}: locked look with a visible lock drawn in the button, also with the pad's focus on it`, lk.bg === LOCKED && lkf.bg === LOCKED && lkf.bg !== PRIMARY && lk.lock && lkf.lock, JSON.stringify([lk.bg, lkf.bg, lk.lock, lk.before]));
        await ev("__doc.querySelectorAll('.gpfocus').forEach(e=>e.classList.remove('gpfocus')); __doc.querySelector(\"[data-pf='1']\").classList.add('gpfocus')");
        if (sz === "800") await shot(`04-consent-start-${tag.replace(" ", "-")}`);
        await ev(`__press(${JSON.stringify(L.on)})`); await sleep(100);
        check(`04 ${tag}: Activar's handler refuses before the end`, !(await ev("__calls")).includes("set_research"));
        // the pad, stop by stop: disabled until the last part was on screen and the scroll stood still
        const n = await ev("__doc.querySelectorAll('[data-stop]').length");
        await walk(n - 2); await sleep(SETTLED_MS);
        check(`04 ${tag}: pad, one stop before the end — still disabled`, (await disabled(L.on)) === true);
        await walk(1); await sleep(SETTLED_MS);
        check(`04 ${tag}: pad reaches the last part — enabled, hint gone`, (await disabled(L.on)) === false && !(await metrics()).more);
        const en = await look(L.on), enf = await look(L.on, true);
        check(`04 ${tag}: enabled Activar has the primary look, focused too, no lock`, en.bg === PRIMARY && enf.bg !== LOCKED && !en.lock, JSON.stringify([en.bg, enf.bg]));
        if (sz === "800") await shot(`04-consent-end-${tag.replace(" ", "-")}`);
        const row = await ev(`(()=>{const a=${btn(L.notNow)}, b=${btn(L.on)}; const x=a.getBoundingClientRect(), y=b.getBoundingClientRect(); return {same:Math.abs(x.top-y.top)<2, w:[x.width,y.width]}})()`);
        check(`04 ${tag}: Ahora no / Activar on one row`, row.same, JSON.stringify(row.w.map(Math.round)));
        // once seen it stays: scrolling back up keeps the button, the pad still moves
        await scrollTo(0); await sleep(SETTLED_MS);
        const moved = await ev("__padDown()");
        check(`04 ${tag}: after scrolling back up Activar stays enabled, the pad still moves`, (await disabled(L.on)) === false && !!moved);
        await ev(`__press(${JSON.stringify(L.on)})`); await sleep(150);
        check(`04 ${tag}: Activar after the end calls set_research once`, (await ev("__calls")).filter((c) => c === "set_research").length === 1);

        // a fling that passes the end and bounces back: never unlocks
        await open("consent", lang, w, h, steam);
        const max = await ev("(()=>{const b=__doc.querySelector('.aa-rs-scroll'); return b.scrollHeight-b.clientHeight})()");
        for (const y of [40, 120, max, max, Math.max(0, max - 30), Math.max(0, max - 90), Math.max(0, max - 140)]) { await scrollTo(y); await sleep(16); }
        const bounce = [];
        for (let k = 0; k < 14; k++) { bounce.push(await disabled(L.on)); await sleep(60); }
        check(`04 ${tag}: fling past the end and back — stays disabled (sampled ${bounce.length}× over 840 ms)`, bounce.every((d) => d === true));
        // a brief stop at the end, shorter than the settle time, then away
        await scrollTo(max); await sleep(90); await scrollTo(Math.max(0, max - 120)); await sleep(SETTLED_MS);
        check(`04 ${tag}: a stop at the end shorter than the settle time — stays disabled`, (await disabled(L.on)) === true);
        await scrollTo(max); await sleep(SETTLED_MS);
        check(`04 ${tag}: resting at the end — enabled`, (await disabled(L.on)) === false);

        // touch: real touch events, sampled during and after the fling
        await send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 1 });
        await open("consent", lang, w, h, steam);
        const smp = await touchSampled(w, L.on, 1);
        const u1 = unlockedOnlyWhenSettled(smp);
        check(`04 ${tag}: touch, one fling — never unlocked before the scroll settled at the end`, u1.ok, `${smp.length} samples, ${JSON.stringify(u1)}`);
        const smp2 = await touchSampled(w, L.on, 4);
        const u2 = unlockedOnlyWhenSettled([...smp, ...smp2.map((s) => ({ ...s, t: s.t + 1e5 }))]);
        const lastS = smp2[smp2.length - 1];
        check(`04 ${tag}: touch to the end and rest — enabled, only after it settled`, !lastS.dis && lastS.end && u2.ok, `st ${Math.round(lastS.st)}, ${JSON.stringify(u2)}`);
        await afterTouchUnlock("04", tag, w, h, steam, "consent", L.on);
        await send("Emulation.setTouchEmulationEnabled", { enabled: false });

        // broken layouts: never enabled, handler refuses
        for (const [what, js] of [
          ["without styles", "b.removeAttribute('style'); __doc.querySelectorAll('style').forEach(s=>s.remove());"],
          ["unbounded (runs off the screen)", "b.style.maxHeight='none';"],
          ["without height", "b.style.height='0px'; b.style.minHeight='0';"],
          ["clipped by Steam's modal to 40 px of the box", "const r=__doc.getElementById('root'); r.style.maxHeight=(b.getBoundingClientRect().top-r.getBoundingClientRect().top+40)+'px'; r.style.overflow='clip';"],
          ["its end under Steam's bar", "const r=__doc.getElementById('root'); r.style.maxHeight='none'; r.style.overflow='visible'; b.scrollTop=1e6; const fb=__doc.querySelector('.aa-rs-end').getBoundingClientRect().bottom; b.scrollTop=0; const dy=(__doc.defaultView.innerHeight-40)-fb+24; r.style.position='fixed'; r.style.top='calc(50% + '+dy+'px)';"],
        ]) {
          await open("consent", lang, w, h, steam);
          await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll'); ${js} b.dispatchEvent(new Event('scroll'))})()`);
          await walk(n + 3);
          await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll'); b.scrollTop=1e6; b.dispatchEvent(new Event('scroll'))})()`);
          await sleep(SETTLED_MS);
          const underBar = what.includes("bar") ? await ev(`(()=>{const f=__doc.querySelector('.aa-rs-end').getBoundingClientRect(); return f.bottom > __doc.defaultView.innerHeight-${BAR}})()`) : true;
          await ev(`__press(${JSON.stringify(L.on)})`); await sleep(100);
          check(`04 ${tag}: ${what} — Activar stays disabled and its handler refuses`, underBar && (await disabled(L.on)) === true && !(await ev("__calls")).includes("set_research"), underBar ? "" : "(setup: end not under the bar)");
        }
      } else {
        check(`04 ${tag}: everything fits — Activar enabled once settled, no hint`, (await sleep(SETTLED_MS), (await disabled(L.on)) === false) && !(await metrics()).more, `sh ${m.box.sh}`);
      }
      // ---- 15 read-only notice: same box, no Activar
      await open("consent", lang, w, h, "&ro=1" + steam);
      m = await metrics();
      check(`15 ${tag}: read-only notice bounded above the bar, styled, hint on screen`, m.own && m.box.bottom <= m.vh - BAR && (await disabled(L.on)) === "missing" && (!m.more || m.hintShown));

      // ---- 27 preview
      await open("preview", lang, w, h, steam);
      m = await metrics();
      check(`27 ${tag}: own stylesheet, box above Steam's bar`, m.own && !m.panelCss && m.box.h > 0 && m.box.bottom <= m.vh - BAR, `box ${Math.round(m.box.top)}–${Math.round(m.box.bottom)} / bar ${m.vh - BAR}`);
      const rows = await ev(`[...__doc.querySelectorAll('.aa-rs-row')].map(r=>{const k=r.querySelector('span').getBoundingClientRect(), v=r.querySelector('b').getBoundingClientRect(); return {gap:v.left-k.right, text:r.textContent}})`);
      check(`27 ${tag}: 12 rows, name and value apart (≥ 8 px, a space in the text)`, rows.length === 12 && rows.every((r) => r.gap >= 8 && / /.test(r.text)), `min gap ${Math.round(Math.min(...rows.map((r) => r.gap)))}`);
      const kv = await ev(`(()=>{const k=__doc.querySelectorAll('.aa-rs-mkv span'), v=__doc.querySelectorAll('.aa-rs-mkv b'); return [0,1].map(i=>v[i]&&k[i]? v[i].getBoundingClientRect().left-k[i].getBoundingClientRect().right : -1)})()`);
      check(`27 ${tag}: Game/Console name and value apart`, kv.every((g) => g >= 8), JSON.stringify(kv.map(Math.round)));
      const pfits = m.box.sh <= m.box.h + 1;
      if (sz !== "ally") check(`27 ${tag}: the list scrolls at this size (the full set of checks runs)`, !pfits, `sh ${m.box.sh} / box ${Math.round(m.box.h)}`);
      results.push(`     27 ${tag}: branch ${pfits ? "fits" : "scrolls"}`);
      if (!pfits) {
        check(`27 ${tag}: start — first values, Investigar disabled, hint on screen above the bar`, (await disabled(L.research)) === true && m.more && m.hintShown && m.hintBottom <= m.vh - BAR);
        const lk = await look(L.research), lkf = await look(L.research, true);
        check(`27 ${tag}: Investigar's locked look with a visible lock, also focused`, lk.bg === LOCKED && lkf.bg === LOCKED && lk.lock && lkf.lock, JSON.stringify([lk.bg, lkf.bg, lk.lock]));
        await ev("__doc.querySelectorAll('.gpfocus').forEach(e=>e.classList.remove('gpfocus')); __doc.querySelector(\"[data-pf='1']\").classList.add('gpfocus')");
        const firstVisible = await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll').getBoundingClientRect(), r=__doc.querySelector('.aa-rs-row').getBoundingClientRect(); return r.top>=b.top && r.bottom<=b.bottom})()`);
        check(`27 ${tag}: the first value is on screen at the start`, firstVisible);
        if (sz === "800") await shot(`27-preview-start-${tag.replace(" ", "-")}`);
        await ev(`__press(${JSON.stringify(L.research)})`); await sleep(100);
        check(`27 ${tag}: Investigar's handler refuses before the end`, (await asked()).length === 0, JSON.stringify(await asked()));
        const vis = [];
        for (let i = 0; i < 13; i++) {
          await walk(1); await sleep(60);
          vis.push(await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll').getBoundingClientRect(), f=__doc.querySelector('.gpfocus').getBoundingClientRect(); return f.top>=b.top-1 && f.bottom<=Math.min(b.bottom, __doc.defaultView.innerHeight-${BAR})+1})()`));
        }
        await sleep(SETTLED_MS);
        check(`27 ${tag}: pad shows each value on screen, above the bar, in turn`, vis.every(Boolean));
        check(`27 ${tag}: at the note — Investigar enabled, hint gone`, (await disabled(L.research)) === false && !(await metrics()).more);
        if (sz === "800") await shot(`27-preview-end-${tag.replace(" ", "-")}`);
        await ev(`__press(${JSON.stringify(L.research)})`); await sleep(150);
        check(`27 ${tag}: Investigar after the end sends once`, JSON.stringify(await asked()) === '["research_game"]', JSON.stringify(await asked()));
        // bounce on 27 too
        await open("preview", lang, w, h, steam);
        const pmax = await ev("(()=>{const b=__doc.querySelector('.aa-rs-scroll'); return b.scrollHeight-b.clientHeight})()");
        for (const y of [80, pmax, pmax, Math.max(0, pmax - 60), Math.max(0, pmax - 160)]) { await scrollTo(y); await sleep(16); }
        await sleep(SETTLED_MS);
        check(`27 ${tag}: fling past the end and back — Investigar stays disabled`, (await disabled(L.research)) === true);
        await send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 1 });
        await open("preview", lang, w, h, steam);
        await touchSampled(w, L.research, 4);
        const ok27 = await ev(`(()=>!(${btn(L.research)}.hasAttribute('disabled')||${btn(L.research)}.classList.contains('Disabled')))()`);
        check(`27 ${tag}: touch to the note and rest — Investigar enabled`, ok27 === true);
        await afterTouchUnlock("27", tag, w, h, steam, "preview", L.research);
        await send("Emulation.setTouchEmulationEnabled", { enabled: false });
        await open("preview", lang, w, h, steam);
        await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll'); b.style.maxHeight='none'; b.scrollTop=1e6; b.dispatchEvent(new Event('scroll'))})()`);
        await walk(16); await sleep(SETTLED_MS);
        await ev(`__press(${JSON.stringify(L.research)})`); await sleep(100);
        check(`27 ${tag}: unbounded box — Investigar never enabled nor sent`, (await disabled(L.research)) === true && (await asked()).length === 0, JSON.stringify(await asked()));
      } else {
        await sleep(SETTLED_MS);
        check(`27 ${tag}: all values fit — Investigar enabled once settled, no hint`, (await disabled(L.research)) === false && !(await metrics()).more);
      }

      // ---- 06 revoke (with its toggle, and without: no proposals) and 23 delete: own styles, one row, Cancel focused —
      // pad and document focus — although Steam opens on the first focusable (V4: the toggle in 06)
      for (const [k, extra] of [["revoke", ""], ["revoke", "&props=0"], ["delete", ""]]) {
        await open(k, lang, w, h, steam + extra);
        await sleep(500);
        const r = await ev(`(()=>{const d=__doc, toggle=!!d.querySelector('.bm-toggle'), bs=[...d.querySelectorAll('.aa-rs-btns button')].map(b=>b.getBoundingClientRect()); const f=d.querySelector('.gpfocus'); return {own:!!d.querySelector('.aa-rs-modal > style'), title:d.defaultView.getComputedStyle(d.querySelector('.aa-rs-mt')).fontSize, n:bs.length, row:bs.length===2&&Math.abs(bs[0].top-bs[1].top)<2, first:d.querySelector('.aa-rs-btns button').textContent.trim(), focus:f&&f.textContent.trim(), active:d.activeElement&&d.activeElement.textContent.trim(), toggle, aboveBar:bs.every(b=>b.bottom<=d.defaultView.innerHeight-${BAR})}})()`);
        const name = k === "revoke" ? (extra ? "06 (no toggle)" : "06") : "23";
        check(`${name} ${tag}: own styles, one row above the bar, Cancel first and focused (document focus; the pad's is modelled to follow it)`, r.own && r.title === "18px" && r.row && r.first === L.cancel && r.focus === L.cancel && r.active === L.cancel && (k !== "revoke" || !!extra !== r.toggle) && r.aboveBar, JSON.stringify(r));
        if (sz === "800" && mode === "steam" && !extra) await shot(`${k === "revoke" ? "06-revoke" : "23-delete"}-${tag.replace(" ", "-")}`);
      }
      // 06: a player who goes back up to the toggle after the hand-over keeps it — with Steam's pad event, and without
      // it (then only the time tells the player from Steam)
      for (const ev0 of ["", "&noev=1"]) {
        await open("revoke", lang, w, h, steam + "&back=400" + ev0);
        await sleep(900);
        const r = await ev(`(()=>{const a=__doc.activeElement; return {toggle:!!(a&&a.classList.contains('bm-toggle')), active:a&&a.textContent.trim().slice(0,30)}})()`);
        check(`06 ${tag}: a player who goes back to the toggle keeps it${ev0 ? " (no pad event)" : ""}`, r.toggle, JSON.stringify(r));
      }
      // a player who already moved (the pad pressed at once, twice): the dialog never takes the focus back
      for (const k of ["revoke", "delete"]) {
        await open(k, lang, w, h, steam + "&pad0=2");
        await sleep(500);
        const r = await ev(`(()=>{const d=__doc, a=d.activeElement, f=d.querySelector('.gpfocus'); return {active:a&&a.textContent.trim().slice(0,30), focus:f&&f.textContent.trim().slice(0,30), same:a===f}})()`);
        check(`${k === "revoke" ? "06" : "23"} ${tag}: a player who already moved keeps the focus (not taken back to Cancel)`, r.active && r.active !== L.cancel && r.same, JSON.stringify(r));
      }
    }
  }
}
// ---- Advanced settings (V5 on the Ally, EN): pressing DOWN at once after opening the section went past its options to
// the next control, because the section drew nothing until the backend answered and the card then appeared above the
// focus. The research state is answered fast, slowly, with an error, never, or late after closing and opening again;
// with and without the old test setting's notice. The player's first DOWN must reach the section's first option, a
// player who moved on keeps the focus, nothing from an earlier answer can be pressed, and an error ends in Retry.
const ADV_T = { es: { off: "Desactivar…", next: "Check now", close: "Cerrar este aviso", on: "Activar…", del: "Borrar las propuestas de IA…", retry: "Reintentar", wait: "Leyendo" },
  en: { off: "Turn off…", next: "Check now", close: "Close this notice", on: "Turn on…", del: "Delete AI proposals…", retry: "Retry", wait: "Reading" } };
const advState = () => ev(`(()=>{const d=__doc, a=d.activeElement, f=d.querySelector('.gpfocus'), x=(e)=>e&&e!==d.body?e.textContent.trim().slice(0,30):null;
  return {active:x(a), pad:x(f), same:a===f, buttons:[...d.querySelectorAll('.aa-rs button')].map(b=>b.textContent.trim()), wait:!!d.querySelector('.aa-rs-wait'),
    retry:!!d.querySelector('.aa-rs-fail button'), open:d.querySelector('.aa-rs-fold span').textContent}})()`);
// A on the fold, then DOWN on the next event-loop turn (a real press arrives as its own event, after React drew)
const openThenDown = (k = 1) => ev(`(async()=>{__padA(); await new Promise(r=>setTimeout(r,0)); const s=[]; for(let i=0;i<${k};i++) s.push(__padDown()); return s})()`);
const downTrace = (n) => ev(`(()=>{const s=[]; for(let i=0;i<${n};i++) s.push(__padDown()); return s})()`);
// The page holds the system's focus here, as Steam's panel does, so focus events fire and the pad's mark follows the
// document's focus (the dialogs above run without it, as they were validated)
if (!ONLY || ONLY === "advanced") await send("Emulation.setFocusEmulationEnabled", { enabled: true });
for (const lang of ONLY && ONLY !== "advanced" ? [] : ["es", "en"]) {
  const A = ADV_T[lang];
  for (const legacy of [true, false]) {
    const tag = `advanced ${lang}${legacy ? " notice" : ""}`;
    const first = legacy ? A.close : A.on;
    const order = legacy ? [A.close, A.on, A.del, A.next] : [A.on, A.del, A.next];
    for (const [adv, ms] of [["fast", 200], ["slow", 2000]]) {
      await open("advanced", lang, 1280, 800, `&steam=1&adv=${adv}&legacy=${legacy ? 1 : 0}`);
      const s0 = await advState();
      check(`${tag} ${adv}: closed, the focus starts on the section's header`, /^Ajustes|^Advanced/.test(s0.active) && s0.same, JSON.stringify(s0));
      const d1 = await openThenDown(); await sleep(ms);
      const s1 = await advState();
      check(`${tag} ${adv}: open + DOWN at once — the first option holds the focus once drawn (pad and document)`, s1.active === first && s1.same, JSON.stringify({ d1, s1 }));
      const tr = await downTrace(order.length - 1);
      check(`${tag} ${adv}: DOWN goes on through every option before the next control`, JSON.stringify(tr) === JSON.stringify(order.slice(1)), JSON.stringify(tr));
      // the player who opens and waits: the focus stays on the header, nothing is focused for them
      await open("advanced", lang, 1280, 800, `&steam=1&adv=${adv}&legacy=${legacy ? 1 : 0}`);
      await ev("__padA()"); await sleep(ms);
      const s2 = await advState();
      check(`${tag} ${adv}: open and wait — the focus stays on the header, no option taken`, /^Ajustes|^Advanced/.test(s2.active) && s2.same && s2.buttons[0] === first, JSON.stringify(s2));
      const tr2 = await downTrace(1);
      check(`${tag} ${adv}: then DOWN reaches the first option`, tr2[0] === first, JSON.stringify(tr2));
    }
    // a player who moved on while it loads keeps the focus: past the section (DOWN twice), or back up to the header
    for (const [k, up, want] of [[2, false, A.next], [1, true, "header"]]) {
      await open("advanced", lang, 1280, 800, `&steam=1&adv=slow&legacy=${legacy ? 1 : 0}`);
      await openThenDown(k); if (up) await ev("__padUp()");
      await sleep(2000);
      const s = await advState();
      const ok = want === "header" ? /^Ajustes|^Advanced/.test(s.active) : s.active === want;
      check(`${tag}: a player who moved on during the load keeps the focus (${want})`, ok && s.same && s.buttons[0] === first, JSON.stringify(s));
    }
  }
  // an error: Retry, reached by the waiting pad; Retry loads again (then answers) and hands the focus to the first option
  await open("advanced", lang, 1280, 800, "&steam=1&adv=failonce&legacy=1");
  await openThenDown(); await sleep(800);
  let s = await advState();
  check(`advanced ${lang} error: Retry shown and focused, no option from no state`, s.retry && s.active === A.retry && s.same && s.buttons.length === 0 && !s.wait, JSON.stringify(s));
  await ev("__padA()"); await sleep(400);
  s = await advState();
  check(`advanced ${lang} error: Retry loads again and the first option takes the focus`, s.active === A.close && s.same && !s.retry, JSON.stringify(s));
  // always failing: Retry again, never a card
  await open("advanced", lang, 1280, 800, "&steam=1&adv=fail&legacy=1");
  await openThenDown(); await sleep(800); await ev("__padA()"); await sleep(800);
  s = await advState();
  check(`advanced ${lang} error twice: still Retry, focused, nothing else`, s.retry && s.active === A.retry && s.buttons.length === 0, JSON.stringify(s));
  // a backend that never answers: the wait ends in Retry (LOAD_TIMEOUT_MS), not an endless wait
  await open("advanced", lang, 1280, 800, "&steam=1&adv=hang&legacy=1");
  await openThenDown(); await sleep(1000);
  const sh = await advState();
  await sleep(6000);
  s = await advState();
  check(`advanced ${lang} no answer: waiting row first, then Retry with the focus`, sh.wait && sh.active?.startsWith(A.wait) && s.retry && !s.wait && s.active === A.retry, JSON.stringify({ sh, s }));
  // closed and opened again before the first (slow) answer: that answer, with the notice, is dropped
  await open("advanced", lang, 1280, 800, "&steam=1&adv=late");
  await ev("__padA()"); await sleep(200); await ev("__padA()"); await sleep(200);
  await openThenDown(); await sleep(3200);
  s = await advState();
  check(`advanced ${lang} close and reopen: the late answer from the first opening is dropped (no notice)`, s.buttons[0] === A.on && !s.buttons.includes(A.close) && s.active === A.on, JSON.stringify(s));
  // the notice is gone after the next opening's answer: while that answer is on its way, nothing from before can be pressed
  await open("advanced", lang, 1280, 800, "&steam=1&adv=stale");
  await ev("__padA()"); await sleep(300);
  const s3 = await advState();
  await ev("__padA()"); await sleep(200);
  // the very first drawing of the new opening, before any effect ran
  const s4a = await ev(`(async()=>{__padA(); await new Promise(r=>setTimeout(r,0)); return [...__doc.querySelectorAll('.aa-rs button')].map(b=>b.textContent.trim())})()`);
  await sleep(300);
  const s4 = await advState(), pressed = await ev(`__press(${JSON.stringify(A.close)})`);
  await sleep(1800);
  const s5 = await advState();
  check(`advanced ${lang} reopened: the earlier notice is not drawn nor pressable until the new state arrives`, s3.buttons[0] === A.close && s4a.length === 0 && s4.wait && s4.buttons.length === 0 && pressed === "missing" && !(await ev("__calls")).includes("close_research_notice") && s5.buttons[0] === A.on, JSON.stringify({ s3: s3.buttons, s4a, s4, pressed, s5: s5.buttons }));
  // "Close this notice" goes away under the pad: the focus goes on to the section's first option, not past it
  await open("advanced", lang, 1280, 800, "&steam=1&adv=fast&legacy=1");
  await openThenDown(); await sleep(300); await ev("__padA()"); await sleep(600);
  s = await advState();
  check(`advanced ${lang} close the notice: the focus goes to the first option left`, s.active === A.on && s.same && !s.buttons.includes(A.close), JSON.stringify(s));
  // closing it fails and the reload fails too: the card it had stays, with the player's focus, no Retry
  await open("advanced", lang, 1280, 800, "&steam=1&adv=closefail&legacy=1");
  await openThenDown(); await sleep(300); await ev("__padA()"); await sleep(900);
  s = await advState();
  check(`advanced ${lang} a refresh that fails keeps the card and the focus`, s.buttons[0] === A.close && !s.retry && s.active === A.close && s.same, JSON.stringify(s));
}
// ---- After a write of this console succeeded (turned on, turned off, proposals deleted), reading the state fails or
// never answers: the card from before (saying "off" after turning on, offering to delete what is gone) must not stay.
// The write's own answer is the new state when it carries it; otherwise a waiting row with the pad, then Retry.
for (const lang of ONLY && ONLY !== "advanced" ? [] : ["es", "en"]) {
  const A = ADV_T[lang];
  // turned on / off: the dialog's answer is the new state, whatever the reads do; the pad goes to its first option
  for (const [aft, from, want] of [["on", A.on, A.off], ["off", A.off, A.on]]) {
    for (const adv of ["mut-fail", "mut-hang"]) {
      await open("advanced", lang, 1280, 800, `&steam=1&adv=${adv}&after=${aft}`);
      await openThenDown(); await sleep(300);
      const pre = await advState(), a = await ev("__padA()"), w = await ev("__afterWrite()");
      await sleep(900);
      const s = await advState();
      check(`advanced ${lang} turned ${aft}, then the read ${adv === "mut-fail" ? "fails" : "never answers"}: the card says the new state, focus on its first option`,
        pre.active === from && s.buttons[0] === want && !s.buttons.includes(from) && s.active === want && s.same && !s.retry, JSON.stringify({ pre: pre.active, a, w, s }));
    }
  }
  // proposals deleted: nothing carries the new state; the old card (with "Delete…") goes, the pad waits, then Retry
  for (const [adv, ms] of [["mut-fail", 900], ["mut-hang", 7000]]) {
    await open("advanced", lang, 1280, 800, `&steam=1&adv=${adv}&after=del`);
    await openThenDown(); await sleep(300); await downTrace(1);
    const pre = await advState(), a = await ev("__padA()"), w = await ev("__afterWrite()");
    await ev("__event()"); // a research event right after: a harmless refresh must not bring the old card back
    await sleep(150);
    const mid = await advState();
    await sleep(ms);
    const s = await advState();
    check(`advanced ${lang} deleted, then the read ${adv === "mut-fail" ? "fails" : "never answers"}: no action from before, the pad waits, then Retry with it`,
      pre.active === A.del && mid.buttons.length === 0 && mid.wait && mid.active?.startsWith(A.wait) && s.retry && s.buttons.length === 0 && s.active === A.retry && s.same,
      JSON.stringify({ pre: pre.active, a, w, mid, s }));
  }
  // recovery: the first read fails, Retry reads the new state (no proposals left), its first option takes the pad
  await open("advanced", lang, 1280, 800, "&steam=1&adv=mut-recover&after=del");
  await openThenDown(); await sleep(300); await downTrace(1);
  await ev("__padA()"); await ev("__afterWrite()"); await sleep(900);
  const r1 = await advState();
  await ev("window.__readsOk = true; __padA()"); await sleep(500);
  const r2 = await advState();
  check(`advanced ${lang} deleted, read failed, Retry: the new state, without "Delete…", first option focused`,
    r1.retry && r1.active === A.retry && r2.buttons.length > 0 && !r2.buttons.includes(A.del) && r2.active === A.on && r2.same && !r2.retry, JSON.stringify({ r1, r2 }));
}
writeFileSync(`${out}/results.txt`, results.join("\n") + `\n\n${results.length - fails}/${results.length} passed\n`);
console.log(results.join("\n") + `\n\n${results.length - fails}/${results.length} passed`);
process.exit(fails ? 1 : 0);
