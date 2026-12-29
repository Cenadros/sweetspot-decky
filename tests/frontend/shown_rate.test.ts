// The refresh rate that the panel says suits a target is the one the backend would ask of Steam, and it's never said to be set (src/rate.ts; plan blocks 04 and 08). The backend's own answers, for every target of every
// console: fixtures/shown_rate.json, written by tests/test_shown_rate.py. Run: node --experimental-strip-types tests/frontend/shown_rate.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { en } from "../../src/i18n/en.ts";
import { es } from "../../src/i18n/es.ts";
import { rateNote, topFps, type Screen } from "../../src/rate.ts";

const ts = createRequire(realpathSync(new URL("../../node_modules/@decky/rollup/package.json", import.meta.url)))("typescript");
let passed = 0, failed = 0;
function test(name: string, f: () => void) {
  try { f(); passed++; console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n${(e as Error).stack}`); }
}
function eq(a: unknown, b: unknown, msg = "") {
  if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${msg}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`);
}
type One = { dev: Screen; rates: Record<string, number | null> | null };
const all: Record<string, One> = JSON.parse(readFileSync(new URL("./fixtures/shown_rate.json", import.meta.url), "utf8"));
const LCD = all.steam_deck_lcd.dev, OLED = all.steam_deck_oled.dev;

test("the one that suits is what Steam would be asked for, at every target", () => {
  let hz = 0, stutters: string[] = [];
  for (const [name, { dev, rates }] of Object.entries(all))
    for (const [f, asked] of Object.entries(rates ?? {})) {
      const n = rateNote(+f, dev, true, null), what = `${name}, ${f}`;
      // the backend asks for the screen's top when there's no multiple, or when that's the one: the panel only says the first
      if (n?.key === "v9.fps.deckHz") { hz++; eq(n.vars.n, asked, what); eq([asked! % +f, asked! < dev.max_hz], [0, true], what); }
      else eq(asked, dev.max_hz, what);
      if (n?.key === "v9.fps.deckStutter") {
        stutters.push(what);
        let some = false; // (what it says: no rate of this screen's is a multiple)
        for (let r = dev.refresh_min!; r <= dev.max_hz; r++) some ||= r % +f === 0;
        eq([some, n.vars], [false, {}], what);
      }
      if (!n) eq(asked! % +f, 0, what);
    }
  eq(hz > 60, true, "it looked at nothing");
  eq(stutters, [31, 32, 33, 34, 35, 36, 37, 38, 39].map((x) => `steam_deck_lcd, ${x}`));
});

test("a screen with variable refresh rate, or that isn't known, is promised nothing", () => {
  const vrr = Object.values(all).filter((x) => !x.rates);
  eq(vrr.length, 6);
  for (const { dev } of vrr) for (let f = 20; f <= dev.max_hz; f++) eq(rateNote(f, dev, true, null), null);
  eq(rateNote(25, null, true, null), null);
});

test("nor is a game whose rate SweetSpot doesn't set", () => {
  for (const f of [25, 35, 47]) eq([rateNote(f, LCD, true, null) !== null, rateNote(f, LCD, false, null)], [true, null], `added by hand, ${f}`);
});

test("a Power Control's Auto-TDP that stays above it has the limit at its own target", () => {
  eq(rateNote(25, LCD, true, 60), null);
  eq(rateNote(47, LCD, true, 47)?.vars, { n: 47 });
  eq(rateNote(47, LCD, true, 40)?.vars, { n: 47 });
});

test("the slider's top is the screen's, and never cuts the target while it isn't known", () => {
  eq([topFps(LCD, 40), topFps(OLED, 40), topFps(null, 40), topFps(null, 90)], [60, 90, 60, 90]);
});

const index = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
/** The panel's own slider and note, as they're drawn. If they move, this stops instead of testing something else */
const from = "            {fpsShown != null && (() => {", to = "\n            })()}";
const i = index.indexOf(from), j = index.indexOf(to, i);
if (i < 0 || j < 0 || index.indexOf(from, i + 1) >= 0) throw new Error("the slider isn't found in src/index.tsx, or it's there twice");
const made = ts.transpileModule(`const drawn = ${index.slice(i, j).trim().slice(1)}\n})();`, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "all" } }).outputText;
function draw(words: Record<string, string>, o: { fps: number; dev: Screen | null; capOk?: boolean; rec?: number | null; autoNow?: number | null; writable?: boolean; learned?: boolean }) {
  const moved: number[] = [], found: any[] = [];
  const h = (tag: any, props: any, ...kids: any[]) => { const x = { tag, props: props ?? {}, kids }; found.push(x); return x; };
  const t = (k: string, v: Record<string, unknown> = {}) => (words[k] ?? `no ${k}`).replace(/\{(\w+)\}/g, (_, x) => String(v[x]));
  const uses = { h, all: "all", t, rateNote, topFps, SliderField: "slider", fpsShown: o.fps, dev: o.dev, capOk: o.capOk ?? true, power: { rec: o.rec ?? null }, pdc: o.autoNow ? { writable: o.writable ?? true } : null, autoNow: o.autoNow ?? null,
    info: { tune: o.learned ? { calidad: { inherited: true, watts: 9 } } : {} }, preset: "calidad", fpsUser: o.fps, fpsDraft: undefined, doFpsTarget: (x: number) => moved.push(x) };
  new Function(...Object.keys(uses), made)(...Object.values(uses));
  const slider = found.find((x) => x.tag === "slider").props;
  return { value: slider.value, min: slider.min, max: slider.max, notes: found.filter((x) => x.props.className === "aa-note").map((x) => x.kids.join("")), moved };
}

test("drawn, in both languages: the note, the slider's ends, and nothing's kept by showing it", () => {
  eq(draw(en, { fps: 25, dev: LCD }), { value: 25, min: 20, max: 60, notes: ["At these FPS, the game can look smooth with the screen at 50 Hz."], moved: [] });
  eq(draw(es, { fps: 40, dev: OLED }), { value: 40, min: 20, max: 90, notes: ["Con estos FPS, el juego puede verse fluido con la pantalla a 80 Hz."], moved: [] });
  eq(draw(en, { fps: 35, dev: LCD }).notes, ["It may stutter on this screen: none of its refresh rates is a multiple of these FPS. 30 or 40 FPS can look smooth."]);
  eq(draw(es, { fps: 60, dev: LCD }).notes, []);
  eq(draw(en, { fps: 60, dev: LCD, learned: true }).notes, [en["v9.fps.inherit"]], "what was learned is told when there's nothing of the rate");
  eq([draw(en, { fps: 25, dev: LCD, capOk: false }).notes, draw(en, { fps: 25, dev: all.rog_ally_x.dev }).notes, draw(en, { fps: 25, dev: null }).notes], [[], [], []]);
  eq(draw(en, { fps: 90, dev: null }).max, 90);
  // an Auto-TDP the player has at 60: it stays unless Optimize has a limit to write
  eq([draw(en, { fps: 25, dev: LCD, autoNow: 60 }).notes, draw(en, { fps: 25, dev: LCD, autoNow: 60, rec: 9 }).notes.length], [[], 1]);
  eq(draw(en, { fps: 25, dev: LCD, autoNow: 60, rec: 9, writable: false }).notes, [], "nor can it be moved if Power Control can't be written");
});

test("however the limit is, what's said is a possibility, and the same", () => {
  const ways: Record<string, any> = JSON.parse(readFileSync(new URL("./fixtures/shown_rate_ways.json", import.meta.url), "utf8"));
  // one with the screen at another rate and nothing asked: the player's own limit
  eq(Object.values(ways).some((x) => x.available && x.matches && !x.applied && !x.asks && x.hz === 60), true);
  for (const [words, may, sure] of [[en, /\bcan\b/, /\bwill\b|\bruns?\b|\bis set\b|'ll\b/i], [es, /\bpuede\b/, /(^|\s)(irá|va|irán|van|queda|quedará|pone|pondrá)(\s|$)/i]] as [Record<string, string>, RegExp, RegExp][]) {
    for (const [name, x] of Object.entries(ways)) {
      const [note, ...more] = draw(words, { fps: x.shown, dev: LCD, capOk: x.available }).notes;
      eq([note.includes("50 Hz"), may.test(note), sure.test(note), more], [true, true, false, []], `${name}: ${note}`);
    }
    // the 30 or 40 FPS that it offers are at a rate too
    const last = draw(words, { fps: 35, dev: LCD }).notes[0].split(". ").at(-1)!;
    eq([last.includes("30") && last.includes("40"), may.test(last), sure.test(last)], [true, true, false], last);
  }
});

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
