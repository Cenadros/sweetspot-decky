// The diagnosis' preview (src/diagnosis.ts), with a document the backend makes (tests/test_diagnosis_preview.py keeps the example up to date).
// Usage: node --experimental-strip-types tests/frontend/diagnosis.test.ts
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as DG from "../../src/diagnosis.ts";
import { asker, copier, sound, steps, view, CONSOLES, FIGURES, PARTS, STATUSES, VERDICTS, type Answer, type Copy } from "../../src/diagnosis.ts";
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

await test("what may be copied has the very lists and bounds of the backend's", () => {
  assert.deepEqual([DG.STATES, DG.CAP_REASONS, DG.VERDICT_REASONS, DG.SESSION_REASONS, DG.CHANGES, DG.LEFT, DG.BOUNDS, [DG.MAX_BYTES, DG.MAX_COUNT, DG.ENOUGH, DG.V]],
    [X.states, X.cap_reasons, X.verdict_reasons, X.session_reasons, X.changes, X.left, X.bounds, X.limits]);
});

/** The example with something changed, written as the backend writes it */
const but = (f: (d: any) => unknown) => { const d = JSON.parse(X.text); f(d); return JSON.stringify(d); };
const PRIVATE = "/home/someone/ZQXgame";
await test("only the closed schema may be copied: nothing private fits in it", () => {
  assert.deepEqual([X.text, X.empty, but((d) => { d.metrics.apu_w.p75 = 15.5; d.plugin = d.device = null; })].map(sound), [true, true, true]);
  // every place that holds something: another key in it, one less, and a text instead of a figure
  let places = 0;
  const go = (path: string[], v: any) => {
    const at = (d: any) => path.reduce((x, k) => x[k], d);
    if (v && typeof v === "object") {
      if (!Array.isArray(v)) {
        assert.equal(sound(but((d) => { at(d).launch_options = PRIVATE; })), false, `one more in ${path}`);
        assert.equal(sound(but((d) => { delete at(d)[Object.keys(v)[0]]; })), false, `one less in ${path}`);
      }
      Object.entries(v).forEach(([k, x]) => go([...path, k], x));
    } else for (const x of [PRIVATE, -1, 0.3, 1e9, true, {}, [PRIVATE]]) {
      places++;
      assert.equal(sound(but((d) => { path.slice(0, -1).reduce((y, k) => y[k], d)[path.at(-1)!] = x; })), false, `${path}: ${x}`);
    }
  };
  go([], JSON.parse(X.text));
  assert.ok(places > 1000, String(places));
  const one = X.text.replace('{"device"', `{"device":"${PRIVATE}","device"`);
  assert.equal(JSON.parse(one).device, "rog_ally_x");
  for (const [why, x] of Object.entries({ "said twice": one, "spaces": JSON.stringify(JSON.parse(X.text), null, 1), "after it": `${X.text}\n`, "another version": but((d) => { d.v = 1; }), "few sessions with a middle value": but((d) => { d.metrics.apu_w.n = 4; }),
    "the quarters the other way": but((d) => { d.metrics.apu_w.p25 = 16; }), "a name every object has": but((d) => { d.device = "constructor"; }), "not JSON": "{", "no text": undefined, "nothing": "", "null": "null" })) assert.equal(sound(x), false, why);
});

await test("never over 16 KiB, and one at its fullest does fit", () => {
  const each = (o: any, v: number) => { for (const k of Object.keys(o)) typeof o[k] === "object" && o[k] ? each(o[k], v) : (o[k] = v); };
  const full = but((d) => { each(d.games, 9999); each(d.sessions, 9999); each(d.left_out, 9999); d.plugin = [999, 999, 999]; for (const m of Object.values<any>(d.metrics)) Object.assign(m, { n: 9999, p25: 100, p50: 100, p75: 100 }); });
  assert.ok(sound(full) && Buffer.byteLength(full) < 16 * 1024, String(full.length));
  assert.equal(sound(`${" ".repeat(16 * 1024 + 1 - X.text.length)}${X.text}`), false);
  assert.equal(sound(X.text.replace("rog_ally_x", "rog_ally_\u00e9")), false);
});

/** A copy button with a made-up clipboard: what it was given, what was said, and its answers when the test says so */
const board = (text = X.text, ms = 10_000) => {
  const said: Copy[] = [], given: string[] = [], answers: { ok: () => void; no: () => void }[] = [];
  const write = (x: string) => new Promise<void>((ok, no) => { given.push(x); answers.push({ ok, no: () => no(new Error("NotAllowedError")) }); });
  const c = { clip: (() => write) as () => any };
  const b = copier(text, () => c.clip(), (x) => said.push(x), (p) => withTimeout(p, ms));
  return { b, c, said, given, answers };
};
await test("the copy: only when pressed, that very text, once at a time, and copied only when the clipboard says so", async () => {
  const { b, said, given, answers } = board();
  await new Promise((f) => setTimeout(f, 5));
  assert.deepEqual([said, given], [[], []], "nothing on its own");
  const p = b.press();
  assert.deepEqual([said, given], [["copying"], [X.text]], "at once, as the press is what allows it");
  await b.press();
  assert.equal(given.length, 1, "once");
  answers[0].ok();
  await p;
  assert.deepEqual(said, ["copying", "copied"]);
  const again = b.press();
  assert.equal(said.at(-1), "copying", "what was said before isn't left there");
  answers[1].no();
  await again;
  assert.deepEqual(said.splice(0), ["copying", "copied", "copying", "denied"]);
});

await test("no clipboard, one that can't be got to or that fails at once: never copied, and it can be pressed again", async () => {
  for (const [clip, what] of [[() => undefined, "missing"], [() => null, "missing"], [() => { throw new Error("SecurityError"); }, "missing"], [() => () => { throw new Error("x"); }, "denied"], [() => () => Promise.reject(new Error("x")), "denied"],
    [() => () => undefined, "unsure"], [() => () => true, "unsure"]] as [() => any, Copy][]) {
    const { b, c, said, given, answers } = board(), good = c.clip;
    c.clip = clip;
    await b.press();
    assert.equal(said.at(-1), what);
    assert.ok(!said.includes("copied"));
    c.clip = good;
    const p = b.press();
    answers[0].ok();
    await p;
    assert.deepEqual([said.at(-1), given], ["copied", [X.text]]);
  }
});

await test("one that isn't as it should be doesn't get to the clipboard", async () => {
  const { b, said, given } = board(but((d) => { d.note = PRIVATE; }));
  await b.press();
  assert.deepEqual([said, given], [["refused"], []]);
});

await test("a late answer isn't told as copied, nor changes what's been said since", async () => {
  const { b, said, answers } = board(X.text, 20);
  await b.press();
  assert.deepEqual(said, ["copying", "unsure"], "it hasn't answered");
  answers[0].ok();
  await new Promise((f) => setTimeout(f));
  assert.deepEqual(said, ["copying", "unsure"]);
  await b.press();
  const p = b.press();
  answers[1].no();
  await new Promise((f) => setTimeout(f));
  assert.equal(said.at(-1), "copying", "the one before said no: not this one");
  answers[2].ok();
  await p;
  assert.equal(said.at(-1), "copied");
});

await test("closed before it answers: nothing's told, and an older text still on its way may land over the next", async () => {
  const old = board(X.text), p = old.b.press();
  old.b.gone();
  const { b, said, answers } = board(X.empty), q = b.press();
  answers[0].ok();
  await q;
  assert.deepEqual(said, ["copying", "unsure"], "the older one may be what's there in the end");
  old.answers[0].ok();
  await p;
  assert.deepEqual(old.said, ["copying"]);
  await old.b.press();
  assert.equal(old.given.length, 1, "gone: it copies no more");
  const r = b.press();
  answers[1].ok();
  await r;
  assert.equal(said.at(-1), "copied");
});

/** Two dialogs, one after the other, with a clipboard that keeps what lands last, in the order the test says, all in one turn */
const crossed = async (first: string, second: string, order: ("a" | "b")[]) => {
  const x = board(first), y = board(second), got: string[] = [];
  const p = x.b.press();
  x.b.gone();
  const q = y.b.press();
  for (const k of order) { const o = k === "a" ? x : y; got.push(o.given[0]); o.answers[0].ok(); }
  await Promise.all([p, q]);
  return { left: got.at(-1), said: y.said, before: x.said };
};
await test("an older copy that lands in the same turn as this one: it can't be told, whichever was last", async () => {
  const a = await crossed(X.text, X.empty, ["b", "a"]);
  assert.deepEqual([a.left === X.text, a.said, a.before], [true, ["copying", "unsure"], ["copying"]], "the older one is what's there");
  assert.deepEqual((await crossed(X.text, X.empty, ["a", "b"])).said, ["copying", "unsure"]);
  assert.deepEqual((await crossed(X.text, X.text, ["b", "a"])).said, ["copying", "copied"], "the same text: it's there either way");
  const { b, said, answers } = board(X.empty), p = b.press();
  answers[0].ok();
  await p;
  assert.deepEqual(said, ["copying", "copied"], "and with nothing on its way, as ever");
});

await test("another that starts and ends while this one's on its way puts it in doubt too; once it's answered, no more", async () => {
  const x = board(X.text), y = board(X.empty), p = x.b.press(), q = y.b.press();
  y.answers[0].ok();
  await q;
  x.answers[0].ok();
  await p;
  assert.deepEqual([x.said, y.said], [["copying", "unsure"], ["copying", "unsure"]]);
  // the other one has been answered, this one's first copy never is: the same text again is told
  const z = board(X.text), w = board(X.empty, 20), r = z.b.press();
  const first = w.b.press();
  z.answers[0].no();
  await r;
  await first;
  const again = w.b.press();
  w.answers[1].ok();
  await again;
  assert.deepEqual(w.said, ["copying", "unsure", "copying", "copied"]);
  w.answers[0].ok();
});

await test("copies that are never answered aren't kept without an end, and are still in doubt", async () => {
  const docs = Array.from({ length: 40 }, (_, i) => but((d) => { d.games.total = 100 + i; }));
  const all = docs.map((x) => board(x, 5));
  await Promise.all(all.map((x) => x.b.press()));
  assert.ok(DG.unanswered().kept <= 8, JSON.stringify(DG.unanswered()));
  assert.equal(DG.unanswered().all, 40);
  const last = board(docs[39]), p = last.b.press();
  last.answers[0].ok();
  await p;
  assert.equal(last.said.at(-1), "unsure");
  all.slice(0, 8).forEach((x) => x.answers[0].ok()); // the ones whose text is kept
  await new Promise((f) => setTimeout(f));
  assert.deepEqual(DG.unanswered(), { kept: 0, all: 32 });
  const o = last.b.press();
  last.answers[1].ok();
  await o;
  assert.equal(last.said.at(-1), "unsure", "the others are still on their way");
  all.slice(8).forEach((x, i) => (i % 2 ? x.answers[0].ok() : x.answers[0].no()));
  await new Promise((f) => setTimeout(f));
  assert.deepEqual(DG.unanswered(), { kept: 0, all: 0 });
  const q = last.b.press();
  last.answers[2].ok();
  await q;
  assert.equal(last.said.at(-1), "copied");
  const twice = board(X.text, 5); // the same text twice, and one of them answered: there's still one
  await twice.b.press();
  await twice.b.press();
  twice.answers[0].ok();
  await new Promise((f) => setTimeout(f));
  const v = last.b.press();
  last.answers[3].ok();
  await v;
  assert.equal(last.said.at(-1), "unsure");
  twice.answers[1].ok();
});

await test("every answer of the copy has its text, in both languages, and it's said what it replaces before pressing", () => {
  for (const [dict] of Object.values(langs)) for (const k of ["idle", "copying", "copied", "missing", "denied", "unsure", "refused"]) assert.ok(dict[`diag.copy.${k}`], k);
  assert.match(es["diag.copy.idle"], /sustituye.*portapapeles/);
  assert.match(en["diag.copy.idle"], /replaces.*clipboard/);
});

console.log(`${n} passed`);
