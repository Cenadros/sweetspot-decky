// Drives the separate-document bench (run.sh) in headless Chrome over CDP and asserts what V1 found broken on the Ally.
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
const SIZES = [["800", 1280, 800], ["ally", 1920, 1080], ["v1", 854, 508]];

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
  await sleep(250); // the mount check (80 ms) and fonts
}
const S = {
  btn: (t) => `[...__doc.querySelectorAll('button')].find(b=>b.textContent.trim().startsWith(${JSON.stringify(t)}))`,
};
const disabled = (t) => ev(`(()=>{const b=${S.btn(t)}; return b? b.hasAttribute('disabled') : 'missing'})()`);
const metrics = () => ev(`(()=>{const d=__doc, w=d.defaultView, box=d.querySelector('.aa-rs-scroll'), r=box&&box.getBoundingClientRect();
  const panel=[...d.styleSheets].some(s=>[...s.cssRules].some(x=>/\\.aa-root|\\.aa-card\\b/.test(x.cssText)));
  return {vh:w.innerHeight, box:r&&{top:r.top,h:r.height,sh:box.scrollHeight}, more:!!d.querySelector('.aa-rs-more'),
    hint:(d.querySelector('.aa-rs-more')||{}).textContent||'', panelCss:panel, own:!!d.querySelector('.aa-rs-modal > style'),
    title:w.getComputedStyle(d.querySelector('.aa-rs-mt')).fontSize}})()`);
const walk = async (n) => { const seen = []; for (let i = 0; i < n; i++) { seen.push(await ev("__padDown()")); await sleep(140); } return seen; };
const shot = async (name) => {
  const r = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${out}/png/${name}.png`, Buffer.from(r.result.data, "base64"));
};
const T = {
  es: { on: "Activar", notNow: "Ahora no", research: "Investigar", back: "Volver", cancel: "Cancelar" },
  en: { on: "Turn on", notNow: "Not now", research: "Research", back: "Back", cancel: "Cancel" },
};

for (const lang of ["es", "en"]) {
  const L = T[lang];
  for (const [sz, w, h] of SIZES) {
    const tag = `${sz}-${lang}`;
    // ---- 04 consent
    await open("consent", lang, w, h);
    let m = await metrics();
    check(`04 ${tag}: own stylesheet, no panel CSS in the dialog's document`, m.own && !m.panelCss && m.title === "18px", JSON.stringify({ own: m.own, panelCss: m.panelCss, title: m.title }));
    check(`04 ${tag}: the box is bounded by the screen`, m.box.h > 0 && m.box.h <= m.vh, `box ${Math.round(m.box.h)} / vh ${m.vh}`);
    const fits = m.box.sh <= m.box.h + 1;
    // at 800 px and in the window V1 measured the notice must scroll: the checks below may not be skipped there
    if (sz !== "ally") check(`04 ${tag}: the notice scrolls at this size (the full set of checks runs)`, !fits, `sh ${m.box.sh} / box ${Math.round(m.box.h)}`);
    results.push(`     04 ${tag}: branch ${fits ? "fits" : "scrolls"}`);
    if (!fits) {
      // the disabled look comes from the dialog's own stylesheet (the bench's Steam stand-in has none)
      const look = await ev(`(()=>{const b=${S.btn(L.on)}; return __doc.defaultView.getComputedStyle(b).backgroundColor})()`);
      check(`04 ${tag}: Activar looks disabled by the dialog's own styles`, look === "rgb(42, 47, 56)", look);
      check(`04 ${tag}: start — Activar disabled, hint shown`, (await disabled(L.on)) === true && m.more, m.hint.slice(0, 50));
      if (sz === "800") await shot(`04-consent-start-${tag}`);
      await ev(`__press(${JSON.stringify(L.on)})`); await sleep(100);
      check(`04 ${tag}: Activar's handler refuses before the end`, !(await ev("__calls")).includes("set_research"));
      // the pad, stop by stop: disabled until the last part was on screen
      const n = await ev("__doc.querySelectorAll('[data-stop]').length");
      await walk(n - 2);
      check(`04 ${tag}: pad, one stop before the end — still disabled`, (await disabled(L.on)) === true);
      await walk(1);
      await sleep(200);
      check(`04 ${tag}: pad reaches the last part — enabled, hint gone`, (await disabled(L.on)) === false && !(await metrics()).more);
      const look2 = await ev(`(()=>{const b=${S.btn(L.on)}; return __doc.defaultView.getComputedStyle(b).backgroundColor})()`);
      check(`04 ${tag}: enabled Activar has the primary look`, look2 === "rgb(26, 159, 255)", look2);
      if (sz === "800") await shot(`04-consent-end-${tag}`);
      // buttons side by side
      const row = await ev(`(()=>{const a=${S.btn(L.notNow)}, b=${S.btn(L.on)}; const x=a.getBoundingClientRect(), y=b.getBoundingClientRect(); return {same:Math.abs(x.top-y.top)<2, w:[x.width,y.width]}})()`);
      check(`04 ${tag}: Ahora no / Activar on one row`, row.same, JSON.stringify(row.w.map(Math.round)));
      await ev(`__press(${JSON.stringify(L.on)})`); await sleep(150);
      check(`04 ${tag}: Activar after the end calls set_research once`, (await ev("__calls")).filter((c) => c === "set_research").length === 1);
      // touch: a real touch scroll gesture on a fresh dialog
      await send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 1 });
      await open("consent", lang, w, h);
      const r = (await metrics()).box;
      const tx = Math.round(w / 2);
      let y = Math.round(r.top + r.h - 12);
      // finger drags up until the box is at its end (real touch events, the browser scrolls), then it settles
      const atEnd = () => ev("(()=>{const b=__doc.querySelector('.aa-rs-scroll'); return b.scrollTop + b.clientHeight >= b.scrollHeight - 2})()");
      for (let k = 0; k < 15 && !(await atEnd()); k++) {
        y = Math.round(r.top + r.h - 12);
        await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: tx, y }] });
        for (let i = 1; i <= 16; i++) { await send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: tx, y: y - i * Math.round(r.h / 20) }] }); await sleep(16); }
        await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
        await sleep(350);
      }
      let last = -1;
      for (let k = 0; k < 20; k++) { const st = await ev("__doc.querySelector('.aa-rs-scroll').scrollTop"); if (st === last) break; last = st; await sleep(150); }
      await sleep(200);
      const moved = await ev("__doc.querySelector('.aa-rs-scroll').scrollTop");
      check(`04 ${tag}: touch scroll to the end enables Activar`, moved > 0 && (await disabled(L.on)) === false, `scrollTop ${Math.round(moved)}`);
      await send("Emulation.setTouchEmulationEnabled", { enabled: false });
      // broken layouts: no styles, unbounded, no height — never enabled, handler refuses
      for (const [what, js] of [
        ["without styles", "b.removeAttribute('style'); __doc.querySelectorAll('style').forEach(s=>s.remove());"],
        ["unbounded (runs off the screen)", "b.style.maxHeight='none';"],
        ["without height", "b.style.height='0px'; b.style.minHeight='0';"],
        ["clipped by Steam's modal around it", "__doc.getElementById('root').style.maxHeight='260px'; __doc.getElementById('root').style.overflow='clip';"],
      ]) {
        await open("consent", lang, w, h);
        await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll'); ${js} b.dispatchEvent(new Event('scroll'))})()`);
        await walk(n + 3);
        await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll'); b.scrollTop=1e6; b.dispatchEvent(new Event('scroll'))})()`);
        await sleep(250);
        await ev(`__press(${JSON.stringify(L.on)})`); await sleep(100);
        check(`04 ${tag}: ${what} — Activar stays disabled and its handler refuses`, (await disabled(L.on)) === true && !(await ev("__calls")).includes("set_research"));
      }
    } else {
      check(`04 ${tag}: everything fits — Activar enabled from the start, no hint`, (await disabled(L.on)) === false && !m.more, `sh ${m.box.sh}`);
      await shot(`04-consent-${tag}`);
    }
    // ---- 15 read-only notice: same box, no Activar
    await open("consent", lang, w, h, "&ro=1");
    m = await metrics();
    check(`15 ${tag}: read-only notice bounded, styled`, m.own && m.box.h <= m.vh && (await disabled(L.on)) === "missing");

    // ---- 27 preview
    await open("preview", lang, w, h);
    m = await metrics();
    check(`27 ${tag}: own stylesheet, bounded box`, m.own && !m.panelCss && m.box.h > 0 && m.box.h <= m.vh, `box ${Math.round(m.box.h)} / vh ${m.vh}`);
    const rows = await ev(`[...__doc.querySelectorAll('.aa-rs-row')].map(r=>{const k=r.querySelector('span').getBoundingClientRect(), v=r.querySelector('b').getBoundingClientRect(); return {gap:v.left-k.right, text:r.textContent}})`);
    check(`27 ${tag}: 12 rows, name and value apart (≥ 8 px, a space in the text)`, rows.length === 12 && rows.every((r) => r.gap >= 8 && / /.test(r.text)), `min gap ${Math.round(Math.min(...rows.map((r) => r.gap)))}`);
    const kv = await ev(`(()=>{const k=__doc.querySelectorAll('.aa-rs-mkv span'), v=__doc.querySelectorAll('.aa-rs-mkv b'); return [0,1].map(i=>v[i]&&k[i]? v[i].getBoundingClientRect().left-k[i].getBoundingClientRect().right : -1)})()`);
    check(`27 ${tag}: Game/Console name and value apart`, kv.every((g) => g >= 8), JSON.stringify(kv.map(Math.round)));
    const pfits = m.box.sh <= m.box.h + 1;
    if (sz !== "ally") check(`27 ${tag}: the list scrolls at this size (the full set of checks runs)`, !pfits, `sh ${m.box.sh} / box ${Math.round(m.box.h)}`);
    results.push(`     27 ${tag}: branch ${pfits ? "fits" : "scrolls"}`);
    if (!pfits) {
      check(`27 ${tag}: start shows the first values, Investigar disabled, hint`, (await disabled(L.research)) === true && m.more);
      const firstVisible = await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll').getBoundingClientRect(), r=__doc.querySelector('.aa-rs-row').getBoundingClientRect(); return r.top>=b.top && r.bottom<=b.bottom})()`);
      check(`27 ${tag}: the first value is on screen at the start`, firstVisible);
      if (sz === "800") await shot(`27-preview-start-${tag}`);
      await ev(`__press(${JSON.stringify(L.research)})`); await sleep(100);
      check(`27 ${tag}: Investigar's handler refuses before the end`, !(await ev("__calls")).includes("research_game"));
      // pad: every row passes through the screen before Investigar enables
      const vis = [];
      for (let i = 0; i < 13; i++) {
        await walk(1); await sleep(60);
        vis.push(await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll').getBoundingClientRect(), f=__doc.querySelector('.gpfocus').getBoundingClientRect(); return f.top>=b.top-1 && f.bottom<=b.bottom+1})()`));
      }
      await sleep(200);
      check(`27 ${tag}: pad shows each value on screen in turn`, vis.every(Boolean));
      check(`27 ${tag}: at the note — Investigar enabled, hint gone`, (await disabled(L.research)) === false && !(await metrics()).more);
      if (sz === "800") await shot(`27-preview-end-${tag}`);
      await ev(`__press(${JSON.stringify(L.research)})`); await sleep(150);
      check(`27 ${tag}: Investigar after the end sends once`, (await ev("__calls")).filter((c) => c === "research_game").length === 1);
      await open("preview", lang, w, h);
      await ev(`(()=>{const b=__doc.querySelector('.aa-rs-scroll'); b.style.maxHeight='none'; b.scrollTop=1e6; b.dispatchEvent(new Event('scroll'))})()`);
      await walk(16); await sleep(250);
      await ev(`__press(${JSON.stringify(L.research)})`); await sleep(100);
      check(`27 ${tag}: unbounded box — Investigar never enabled nor sent`, (await disabled(L.research)) === true && !(await ev("__calls")).includes("research_game"));
    } else {
      check(`27 ${tag}: all values fit — Investigar enabled, no hint`, (await disabled(L.research)) === false && !m.more);
      await shot(`27-preview-${tag}`);
    }

    // ---- 06 revoke and 23 delete: styled in their own document, buttons on one row, Cancel first
    for (const k of ["revoke", "delete"]) {
      await open(k, lang, w, h);
      const r = await ev(`(()=>{const d=__doc, bs=[...d.querySelectorAll('.aa-rs-btns button')].map(b=>b.getBoundingClientRect()); return {own:!!d.querySelector('.aa-rs-modal > style'), title:d.defaultView.getComputedStyle(d.querySelector('.aa-rs-mt')).fontSize, n:bs.length, row:bs.length===2&&Math.abs(bs[0].top-bs[1].top)<2, first:d.querySelector('.aa-rs-btns button').textContent.trim()}})()`);
      check(`${k === "revoke" ? "06" : "23"} ${tag}: own styles, two buttons on one row, Cancel first`, r.own && r.title === "18px" && r.row && r.first === L.cancel, JSON.stringify(r));
      if (sz === "800") await shot(`${k === "revoke" ? "06-revoke" : "23-delete"}-${tag}`);
    }
  }
}
writeFileSync(`${out}/results.txt`, results.join("\n") + `\n\n${results.length - fails}/${results.length} passed\n`);
console.log(results.join("\n") + `\n\n${results.length - fails}/${results.length} passed`);
process.exit(fails ? 1 : 0);
