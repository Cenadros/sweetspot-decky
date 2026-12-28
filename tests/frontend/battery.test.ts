// The hours of a full battery (src/battery.ts, plan block 07, point 3), with made-up figures: node --experimental-strip-types tests/frontend/battery.test.ts
import { readFileSync } from "node:fs";
import { fullCharge, hoursText, type Battery } from "../../src/battery.ts";

let passed = 0, failed = 0;
const eq = (a: unknown, b: unknown, m = "") => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${m}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`); };
function test(name: string, f: () => void) {
  try { f(); passed++; console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n${(e as Error).stack}`); }
}
const bat = (over: object = {}, m: object = {}): Battery =>
  ({ full_wh: 80, now_wh: 20, pct: 25, status: "Discharging", power_w: 31, measured: { calidad: { w: 20, min: 90, ...m }, bateria: { w: 10, min: 40 } }, ...over }) as Battery;

test("a full charge over the mean draw of that priority, and what it's from", () => {
  eq(fullCharge(bat(), "calidad"), { hours: 4, wh: 80, w: 20, min: 90 });
  eq(fullCharge(bat(), "bateria"), { hours: 8, wh: 80, w: 10, min: 40 }, "each priority's own");
});

test("it isn't what's left, nor what's drawn right now", () => {
  for (const over of [{ now_wh: 1, pct: 1 }, { now_wh: null, pct: null }, { power_w: 5 }, { power_w: null }, { status: "Charging" }, { status: "Unknown" }])
    eq(fullCharge(bat(over), "calidad"), fullCharge(bat(), "calidad"), JSON.stringify(over));
});

test("no figures if any of what it needs is missing or isn't one", () => {
  const bad = [null, undefined, 0, -80, NaN, Infinity, "80", true];
  for (const x of bad) {
    eq(fullCharge(bat({ full_wh: x }), "calidad"), null, `full ${x}`);
    eq(fullCharge(bat({}, { w: x }), "calidad"), null, `w ${x}`);
    eq(fullCharge(bat({}, { min: x }), "calidad"), null, `min ${x}`);
  }
  eq([fullCharge(bat({}, { w: 0.4 }), "calidad"), fullCharge(bat({}, { min: 4 }), "calidad")], [null, null], "a reading that isn't one; too short");
  eq([fullCharge(null, "calidad"), fullCharge(undefined, "calidad"), fullCharge(bat(), "equilibrado"), fullCharge(bat({ measured: {} }), "calidad"), fullCharge(bat({ measured: undefined }), "calidad")], Array(5).fill(null));
});

test("from about five minutes, as the backend rounds them (tests/test_power_log.py, its_minutes_are_rounded)", () => {
  // 265 s, 275 s and 295 s
  eq([4, 5, 5].map((min) => fullCharge(bat({}, { min }), "calidad")?.hours ?? null), [null, 4, 4]);
});

test("neither the APU's watts nor the limit stand for it", () => {
  eq(fullCharge(bat({ measured: {}, apu_w: 12, limit: 15, design_wh: 80 }), "calidad"), null);
  eq(fullCharge(bat({ full_wh: null, design_wh: 90 }), "calidad"), null, "nor the factory's capacity");
});

test("the hours, to the nearest ten minutes", () => {
  eq([4, 4.33, 0.5, 1, 0.01, 7.99].map(hoursText), ["4 h", "4 h 20 min", "30 min", "1 h", "10 min", "8 h"]);
});

test("the texts say what it is and what it isn't, in both languages", () => {
  const text = (l: string) => Object.fromEntries([...readFileSync(new URL(`../../src/i18n/${l}.ts`, import.meta.url), "utf8").matchAll(/^\s*("v8\.stat\.[^"]+"): (".*"),$/gm)].map((m) => [JSON.parse(m[1]), JSON.parse(m[2])]));
  const f = fullCharge(bat(), "calidad")!;
  for (const [l, has, never] of [["es", ["Estimación", "batería llena (80 Wh)", "toda la consola", "20 W", "90 min", "sin enchufar", "menús y pausas", "los últimos gráficos que apliqué eran los de Calidad", "Junta todas las partidas", "No es lo que te queda"], /medido/i], ["en", ["Estimate", "full battery (80 Wh)", "whole console", "20 W", "90 min", "unplugged", "menus and pauses", "Quality's graphics were the last ones I applied", "all sessions together", "isn't what you have left"], /measured/i]] as [string, string[], RegExp][]) {
    const t = text(l), note = t["v8.stat.hoursNote"].replace(/\{(\w+)\}/g, (_: string, k: string) => String({ wh: f.wh, w: f.w, min: f.min, goal: l === "es" ? "Calidad" : "Quality" }[k] ?? `{${k}}`));
    for (const x of has) if (!note.includes(x)) throw new Error(`${l}: "${x}" isn't in: ${note}`);
    if (note.includes("{")) throw new Error(note);
    if (never.test(t["v8.stat.hours"])) throw new Error(`${l}: told as measured: ${t["v8.stat.hours"]}`);
    if (!t["v8.stat.w"].includes("APU")) throw new Error(`${l}: whose watts those are isn't said`);
  }
});

test("the panel shows that, and works nothing out by itself", () => {
  const src = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
  for (const x of ["const charge = fullCharge(battery, preset);", 'v={`≈ ${hoursText(charge.hours)}`}', 'optimizedNow && sesNow && charge && (', 't("v8.stat.hoursNote", { wh: dec(charge.wh), w: dec(charge.w), min: charge.min, goal: PRESET_LABEL[preset] })'])
    if (src.split(x).length !== 2) throw new Error(`it isn't there, or not once: ${x}`);
  eq([/full_wh|now_wh/.test(src), src.split("hoursText(").length], [false, 2], "no other hours in it");
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
