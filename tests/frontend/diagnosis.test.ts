// The diagnosis' preview (src/diagnosis.ts), with a document the backend makes (tests/test_diagnosis_preview.py keeps the example up to date).
// Usage: node --experimental-strip-types tests/frontend/diagnosis.test.ts
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { asker, steps, view, CONSOLES, FIGURES, PARTS, STATUSES, VERDICTS, type Answer } from "../../src/diagnosis.ts";
import { withTimeout } from "../../src/research.ts";
import { es } from "../../src/i18n/es.ts";
import { en } from "../../src/i18n/en.ts";

const X = JSON.parse(readFileSync(new URL("./fixtures/diagnosis.json", import.meta.url), "utf8"));
let n = 0;
const test = async (name: string, f: () => unknown) => { await f(); n++; console.log(`ok    ${name}`); };
const langs = { es: [es, "es-ES"], en: [en, "en-US"] } as unknown as Record<string, [Record<string, string>, string]>;
const shown = (text: string, l: string) => {
  const [dict, loc] = langs[l];
  const t = (k: string) => { assert.ok(dict[k], `${l}: ${k}`); return dict[k]; };
  const say = (x: any) => (typeof x === "string" ? x : t(x.k).replace(/\{(\w+)\}/g, (_, k) => { assert.ok(k in x.v, `${x.k}: ${k}`); return String(x.v[k]); }));
  const v = view(text, t, (x) => x.toLocaleString(loc));
  assert.ok(v);
  return { v, lines: v.sections.flatMap((s) => [t(s.title), ...s.rows.map(([k, x]) => `${say(k)} | ${say(x)}`)]) };
};

await test("every code the backend may send has its text, in both languages", () => {
  assert.deepEqual([[...STATUSES].sort(), [...VERDICTS].sort(), Object.keys(PARTS), Object.keys(FIGURES), CONSOLES], [[...X.statuses].sort(), [...X.verdicts].sort(), X.parts, X.figures, X.consoles].map((x, i) => (i === 4 ? { ...x } : x)));
  for (const [dict] of Object.values(langs))
    for (const k of [...X.states.map((s: string) => `caps.state.${s}`), ...STATUSES.map((s) => `diag.s.${s}`), ...VERDICTS.map((s) => `diag.v.${s}`), ...Object.values(PARTS), ...Object.keys(FIGURES).map((s) => `diag.f.${s}`)])
      assert.ok(dict[k], k);
});

await test("what's told, in Spanish and in English", () => {
  const a = shown(X.text, "es").lines, b = shown(X.text, "en").lines;
  for (const l of ["Versión | 0.1.6", "Modelo de consola | ROG Ally X", "Total | 2", "Optimizado | 1", "Límite de potencia | lo lleva otro: 2", "Objetivo cumplido | 6", "FPS respecto al objetivo | 103 % (de 103 a 104) · 6 partidas", "Batería por hora | Sin datos"]) assert.ok(a.includes(l), `${l}\n${a.join("\n")}`);
  for (const l of ["Version | 0.1.6", "Optimized | 1", "Target met | 6", "FPS against the target | 103 % (103 to 104) · 6 sessions", "Battery an hour | No data"]) assert.ok(b.includes(l), `${l}\n${b.join("\n")}`);
  assert.equal(a.length, b.length);
  const o = JSON.parse(X.text);
  o.left_out.unsure_owner = 7; // a shortcut that may be another game's by now, and its 6 sessions
  assert.deepEqual(["es", "en"].map((l) => shown(JSON.stringify(o), l).lines.slice(-2)), [["Datos desconocidos o apartados", "Total | 7"], ["Unknown data, or left aside", "Total | 7"]]);
  const d = JSON.parse(X.text);
  d.sessions.total += 2;
  assert.ok(shown(JSON.stringify(d), "es").lines.includes("Con dudas, no se usan | 2") && !a.some((l) => l.startsWith("Con dudas")), "they add up");
});

await test("a section with many rows is gone through in short steps, with all of them and in order", () => {
  for (const n of [1, 4, 5, 6, 9, 13]) {
    const rows = Array.from({ length: n }, (_, i) => i), s = steps(rows);
    assert.deepEqual([s.flat(), s.every((x) => x.length > 0 && x.length <= 5)], [rows, true], String(n));
  }
});

await test("the exact content is the whole document, and nothing else", () => {
  assert.equal(shown(X.text, "es").v.raw.join(""), X.text);
});

await test("a new console: nothing made up, and few sessions have no middle value", () => {
  const a = shown(X.empty, "es").lines;
  assert.deepEqual(a, ["SweetSpot y consola", "Versión | 0.1.6", "Modelo de consola | Otra", "Juegos", "Total | 0", "Partidas", "Total | 0"]);
  const d = JSON.parse(X.text);
  d.metrics.apu_w = { n: 3, p25: null, p50: null, p75: null };
  assert.ok(shown(JSON.stringify(d), "es").lines.includes("Consumo de la APU | Pocas partidas: 3"));
});

await test("another version's, or one that's damaged, isn't told", () => {
  const d = JSON.parse(X.text);
  for (const x of ["", "null", "[]", "{", JSON.stringify({ ...d, v: 1 }), JSON.stringify({ ...d, v: 3 }), JSON.stringify({ ...d, schema: "x" }), JSON.stringify({ ...d, games: null })]) assert.equal(view(x, (k) => k, String), null, x.slice(0, 30));
});

await test("the button: asks only when pressed, once at a time; it fails, and it can be pressed again", async () => {
  const said: string[] = [], held: ((a: Answer) => void)[] = [];
  let good = true;
  const a = asker(() => new Promise((r) => held.push(r)), { phase: (p) => said.push(p), show: (t) => (said.push(`shows ${t}`), good) }, (p) => withTimeout(p, 40));
  assert.equal(held.length, 0);
  const one = a.press();
  await a.press();
  assert.equal(held.length, 1, "once");
  held[0]({ ok: true, text: "x" });
  await one;
  assert.deepEqual(said.splice(0), ["loading", "shows x", "idle"]);
  const next = async (r?: Answer) => { const p = a.press(); await new Promise((f) => setTimeout(f)); if (r) held.at(-1)!(r); await p; return said.splice(0); };
  assert.deepEqual(await next({ ok: false }), ["loading", "failed"]);
  assert.deepEqual(await next(), ["loading", "failed"], "it doesn't answer");
  good = false;
  assert.deepEqual(await next({ ok: true, text: "y" }), ["loading", "shows y", "failed"], "it can't be told");
  good = true;
  const p = a.press();
  await new Promise((f) => setTimeout(f));
  a.gone();
  held.at(-1)!({ ok: true, text: "z" });
  await p;
  assert.deepEqual(said.splice(0), ["loading", "idle"], "the panel's gone: no dialog opens on its own");
  a.back();
  const old = a.press();
  await new Promise((f) => setTimeout(f));
  a.gone(); a.back();
  const now = a.press();
  await new Promise((f) => setTimeout(f));
  held.at(-2)!({ ok: true, text: "old" });
  await old;
  assert.deepEqual(said.splice(0), ["loading", "idle", "loading"], "left and back: the one from before isn't shown, and it can be pressed");
  held.at(-1)!({ ok: true, text: "new" });
  await now;
  assert.deepEqual(said.splice(0), ["shows new", "idle"]);
  const ui = readFileSync(new URL("../../src/diagnosisui.tsx", import.meta.url), "utf8");
  assert.match(ui, /useQuickAccessVisible\(\)[^]*if \(!open\) return; a\.current\.back\(\); return \(\) => a\.current\.gone\(\); \}, \[open\]\)/, "closing the menu is leaving");
});

console.log(`${n} passed`);
