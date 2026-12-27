// The card of an improvement on offer (src/improve.ts): its title and what it says together, with the real words of both languages. Usage: node --experimental-strip-types tests/frontend/improve.test.ts
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { compared, improveCard, type Card } from "../../src/improve.ts";

const words = (f: string): Record<string, string> =>
  Object.fromEntries([...readFileSync(new URL(`../../src/i18n/${f}.ts`, import.meta.url), "utf8").matchAll(/^  ("v8\.improve\.[^"]+"): (".*"),$/gm)].map((m) => [JSON.parse(m[1]), JSON.parse(m[2])]));
const LANGS: Record<string, Record<string, string>> = { es: words("es"), en: words("en") };
const put = (s: string, vars: any) => (vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k] ?? "") : m)) : s); // as i18n's t()
const read = (c: Card, l: string) => [c.title, c.body].map((w) => (assert(LANGS[l][w.key], w.key), put(LANGS[l][w.key], w.vars)));
const dec = (n: number) => String(Math.round(n * 10) / 10);
const NOTE = { kind: "cause_pending", label: "Sombras", base: 48, after: 47.5 };
const at = { only: false, dir: "undo", fps: 60, watts: 15, now: 15, dec };
const NEUTRAL = {
  es: ["Volver a los valores anteriores", "Pulsa «Aplicar mejora» para recuperar los valores anteriores de los ajustes gráficos marcados como nuevos."],
  en: ["Restore previous values", "Select “Apply improvement” to restore the previous values of the graphics settings marked as new."],
};
let n = 0;
const test = (name: string, f: () => void) => { f(); n++; console.log(`ok    ${name}`); };

test("a whole comparison is told as it was", () => {
  assert.deepEqual(read(improveCard({ ...at, note: NOTE }), "es"),
    ["Bajarlo no ayudó", "En tus dos últimas partidas, Sombras un paso más bajo no subió los FPS (48 → 47.5 de media). Al pulsar «Aplicar mejora», vuelve a como estaba."]);
  assert.deepEqual(read(improveCard({ ...at, note: NOTE }), "en"),
    ["Lowering it didn't help", "In your last two sessions, Sombras one step lower didn't raise the FPS (48 → 47.5 on average). Press «Apply improvement» and it goes back to how it was."]);
  assert(compared({ ...NOTE, after: 0 }), "0 is a number");
});

test("with any part of it missing, title and text are the neutral ones, and nothing of the rest is told", () => {
  const { label: _l, ...noLabel } = NOTE, { base: _b, ...noBase } = NOTE, { after: _a, ...noAfter } = NOTE;
  const parts: any[] = [undefined, null, {}, noLabel, noBase, noAfter, { ...NOTE, label: " " }, { ...NOTE, label: null }, { ...NOTE, base: null }, { ...NOTE, after: null }, { ...NOTE, after: NaN }, { ...NOTE, base: "48" },
    { kind: "cant_reach", avg: 41, target: 60, fps: 45 }, { kind: "cause_pending", avg: 41, target: 60 }];
  for (const note of parts)
    for (const l of ["es", "en"] as const) {
      const got = read(improveCard({ ...at, note }), l);
      assert.deepEqual(got, NEUTRAL[l], JSON.stringify(note));
      assert(!/[{}—→\d]|FPS|Sombras/.test(got.join(" ")), got.join(" "));
      assert(!/actualiz|updat|versi/i.test(got.join(" ")), "it isn't guessed why");
    }
});

test("the power alone keeps its own card, whatever is said of the graphics", () => {
  for (const note of [NOTE, undefined])
    for (const [dir, watts, key] of [["undo", 17, "powerUp"], ["undo", 13, "powerDown"], ["up", 17, "powerUp"], ["down", 13, "powerDown"], ["back", 17, "powerBack"]] as const) {
      const c = improveCard({ ...at, only: true, dir, watts, note });
      assert.deepEqual([c.title.key, c.body.key], ["v8.improve.powerTitle", `v8.improve.${key}`]);
    }
});

test("all the rest is as it was", () => {
  const before = (x: any): string[] => [ // what index.tsx chose by itself
    x.only ? "powerTitle" : x.dir === "undo" ? "titleUndo" : x.dir === "down" || x.dir === "back" ? "titleDown" : "title",
    x.only ? (x.dir === "back" ? "powerBack" : (x.watts ?? 0) > (x.now ?? 0) ? "powerUp" : "powerDown") : x.dir === "undo" ? "undo" : x.dir === "back" ? "gfxBack" : x.dir === "down" ? "gfxDown" : "gfx"];
  for (const only of [true, false])
    for (const dir of ["undo", "back", "down", "up", undefined])
      for (const [watts, now] of [[17, 15], [13, 15], [null, null], [15, null]]) {
        const x = { ...at, only, dir, watts, now, note: NOTE }, c = improveCard(x);
        assert.deepEqual([c.title.key, c.body.key], before(x).map((k) => `v8.improve.${k}`));
        for (const l of ["es", "en"]) assert(!/[{}]/.test(read(c, l).join(" ")), "no hole");
      }
});

test("the panel goes by it for both, and for nothing else", () => {
  const src = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
  assert.equal(src.split("improveCard({").length - 1, 1);
  assert(src.includes("{t(improving.title.key, improving.title.vars)}") && src.includes("{t(improving.body.key, improving.body.vars)}"));
  assert(!/v8\.improve\.(title|undo|restore|power(Title|Up|Down|Back)|gfx)/.test(src));
});
console.log(`improve: ${n} passed`);
