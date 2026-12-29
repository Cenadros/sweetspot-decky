// The first screen's summary (src/firstscreen.ts, plan block 08), with the backend's own answers for made-up games (fixtures/first_screen.json, made by
// tests/test_first_screen.py): node --experimental-strip-types tests/frontend/firstscreen.test.ts
import { readFileSync } from "node:fs";
import * as F from "../../src/firstscreen.ts";

let passed = 0, failed = 0;
const eq = (a: unknown, b: unknown, m = "") => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${m}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`); };
function test(name: string, f: () => void) {
  try { f(); passed++; console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n${(e as Error).stack}`); }
}
const read = (f: string) => readFileSync(new URL(f, import.meta.url), "utf8");
const REAL = JSON.parse(read("./fixtures/first_screen.json"));
const DICT = Object.fromEntries(["es", "en"].map((l) => [l, Object.fromEntries([...read(`../../src/i18n/${l}.ts`).matchAll(/^\s*("fs\.[^"]+"): (".*"),$/gm)].map((m) => [JSON.parse(m[1]), JSON.parse(m[2])]))]));
const say = (l: string, x: F.Said) => {
  const s = DICT[l][x.key];
  if (!s) throw new Error(`no text for ${x.key} in ${l}`);
  const out = s.replace(/\{(\w+)\}/g, (_: string, k: string) => String(x.vars?.[k] ?? `{${k}}`));
  if (/[{}]|undefined|null|NaN/.test(out)) throw new Error(`${x.key}: ${out}`);
  return out;
};
const facts = (ev: any, over: Partial<F.Facts> = {}): F.Facts => ({ ev, whose: undefined, goal: ev?.goal ?? "equilibrado", fps: 60, saving: false, live: null, button: "Aplicar potencia", only: "", lower: null, copies: false, running: false, working: false, late: false, dec: (n) => String(n), ...over });
const said = (x: F.Facts, l = "es") => { const r = F.firstScreen(x); return [say(l, r.next), r.why.map((w) => say(l, w)).join(" ")]; };
/** A real answer with something else in it */
const but = (name: string, state: object = {}, perf: object = {}, caps: object = {}) => { const d = structuredClone(REAL[name]); return { ...d, state: { ...d.state, ...state }, perf: { ...d.perf, ...perf }, caps: { ...d.caps, ...caps } }; };
const HELD = /Se mantiene estable|It holds steady/;

test("the backend's answers, as they're told", () => {
  eq(said(facts(REAL.nothing)), ["Pulsa «Aplicar potencia», más abajo.", "Aún no hay partidas medidas con esta prioridad a 60 FPS."]);
  eq(said(facts(REAL.one)), ["Juega otra partida igual, de 10 minutos o más.", "54 FPS de 60 en una partida. Con una sola no lo doy por comprobado."]);
  eq(said(facts(REAL.misses)), ["Sigue jugando: aún no tengo un cambio que proponerte.", "54 y 55 FPS de 60 en las dos últimas partidas medidas con esta configuración. No llega al objetivo."]);
  eq(said(facts(REAL.meets)), ["Nada: puedes jugar así.", "61 FPS de 60 en cada una de las dos últimas partidas medidas con esta configuración. Se mantiene estable."]);
  eq(said(facts(REAL.meets), "en"), ["Nothing: you can play like this.", "61 FPS of 60 in each of the last two sessions measured with this setup. It holds steady."]);
  eq(said(facts(REAL.other_graphics))[1], "Las partidas que hay no me sirven para comprobar esta configuración: fueron cortas, irregulares o jugadas de otra forma.");
  eq(said(facts(REAL.unknown)), ["Abre el juego una vez y ciérralo.", "Su archivo de ajustes ya no está: lo vuelve a crear al abrirse."]);
  eq(F.figures({ ...REAL.meets.perf.seen, as_now: false }, 60, String)!.key, "fs.fps.same.goal", "not known to be played as now: not said");
  eq(said(facts(but("meets", {}, { verdict: null, evidence: "not_enough_sessions" })))[1].endsWith("No dieron el mismo resultado, así que no lo doy por comprobado."), true, "the same FPS, one of them unsteady");
  eq(said(facts(but("one", {}, { evidence: null, seen: null }))), ["Cierra este menú y vuelve a abrirlo.", "No he podido comprobarlo."], "it failed: not that they were short");
});

test("it's never said to hold without the backend's verdict", () => {
  for (const name of Object.keys(REAL)) for (const evidence of [null, "no_session_yet", "not_enough_sessions", "unstable", "stability_unknown", "graphics_unknown", "resolution_unknown", "power_unknown", "fg_on", "fg_ambiguous", "newer"])
    for (const code of ["incomplete", "analysing", "no_functions", "improve", "not_optimized", "apply_pending", "measure_only", "measure_pending", "applied", "configured"]) for (const l of ["es", "en"]) {
      const r = said(facts(but(name, { code }, { verdict: null, evidence })), l);
      if (HELD.test(r[1]) || r[0] === say(l, { key: "fs.next.none" })) throw new Error(`${name} ${evidence} ${code}: ${r}`);
    }
});

test("no figure where there's none", () => {
  for (const seen of [null, undefined, { fps: [], min: 0, n: 0, at: null, as_now: true }, { fps: [null, 60], min: 10, n: 2, at: null, as_now: true }, { fps: ["x"], min: 1, n: 1, at: null, as_now: true }]) {
    const r = F.firstScreen(facts(but("one", {}, { seen })));
    eq([r.measured, /\d/.test(say("es", r.why[0]).replace("60 FPS", ""))], [null, false], JSON.stringify(seen));
  }
  eq(F.figures({ fps: [60], min: 1, n: 1, at: null, as_now: true }, null, String), null, "nor without a target");
  eq(said(facts(but("one", {}, {}, { measure: { fps: { status: "unavailable" } } })))[1], "Esta consola no informa de los FPS: no puedo comprobar el objetivo.");
});

test("another game's, priority's or target's answer says nothing of this one", () => {
  const wait = ["Nada: espera un momento.", "Aún lo estoy comprobando."], ev = { ...REAL.meets, whose: "a" };
  eq(said(facts(ev, { whose: "a" }))[0], "Nada: puedes jugar así.");
  for (const over of [{ whose: "b" }, { whose: "a", goal: "calidad" }, { whose: "a", fps: 40 }, { whose: "a", saving: true }, { ev: null }]) {
    const r = F.firstScreen(facts(ev, over));
    eq([said(facts(ev, over)), r.checking, r.measured, r.seen], [wait, true, null, null], JSON.stringify(over));
  }
  eq(said(facts(ev, { whose: "a", fps: 40, late: true })), ["Cierra este menú y vuelve a abrirlo.", "No he podido comprobarlo."], "not for ever");
  eq(said(facts(ev, { whose: "a", fps: 40, late: true, working: true })), wait, "nor while something's being applied");
  eq(said(facts(ev, { whose: "a", late: true }))[0], "Nada: puedes jugar así.", "late only counts with no answer for this");
  eq(F.ofThis({ ...ev, goal: "rendimiento" }, "a", "bateria", 60)?.whose, "a", "an old Performance is Battery");
});

test("what comes next is a button that's there", () => {
  const one = { only: "15 W → 17 W" }, act = { actions: [{ id: "optimize", parts: ["power"] }] };
  eq(said(facts(but("misses", { code: "goal_missed", ...act }), one))[0], "Pulsa «Aplicar potencia», más abajo (15 W → 17 W).");
  eq(said(facts(but("misses", { code: "goal_missed", ...act }), { button: null }))[0], "Sigue jugando: aún no tengo un cambio que proponerte.");
  eq(said(facts(REAL.misses, { lower: 50 }))[0], "Prueba a bajar el objetivo a 50 FPS, más abajo.");
  eq(said(facts(but("nothing", { code: "incomplete", actions: [] }), { copies: true }))[0], "Puedes volver a lo de antes con «Restaurar mis ajustes», más abajo.");
  eq(said(facts(but("nothing", { code: "incomplete", actions: [] })))[0], "Nada: no depende de ti.");
  eq(said(facts(but("nothing", { code: "incomplete", actions: [] }), { copies: true, running: true }))[0], "Cierra el juego: así podrás volver a lo de antes.");
  eq(said(facts(REAL.nothing, { working: true }))[0], "Nada: espera un momento.", "its button says Applying… and can't be pressed");
  eq(said(facts(but("meets", { code: "improve", ...act })))[1].endsWith("Hay una propuesta nueva."), true);
  for (const [when, has] of [["open", "Abre el juego"], ["close", "Cierra el juego"], ["confirm", "espero a que Steam"]])
    if (!said(facts(but("nothing", { code: "apply_pending", actions: [], lines: [{ code: "waiting", when, parts: ["power"] }] })))[0].includes(has)) throw new Error(when);
  const live = { avg: 48.6, target: 60, fps: 50 };
  eq(said(facts(REAL.meets, { live })), ["Elige más abajo: bajar a 50 FPS o dejarlo así.", "Esta partida va a unos 49 FPS de 60."], "what's happening now comes before what was proven");
  eq(said(facts(REAL.meets, { live, working: true }))[0], "Nada: espera un momento.", "its buttons wait too");
});

test("the watts are said to be proven only when they are", () => {
  const p = (o: object) => F.wattsFrom({ value: 17, ...o });
  eq([p({ source: "local", confidence: "proven" }), p({ source: "local", confidence: "learned" }), p({ source: "profile", confidence: "estimated" }), p({ source: "estimate" })].map((x) => x!.key),
    ["proven", "learned", "profile", "estimate"].map((k) => `fs.from.${k}`));
  eq([p({ blocked: "player_limit" }), p({ auto: true }), F.wattsFrom(null), F.wattsFrom({ value: null })], [null, null, null, null]);
});

test("every text is in both languages, and the buttons it names are called that", () => {
  eq(Object.keys(DICT.es), Object.keys(DICT.en));
  const holes = (s: string) => [...s.matchAll(/\{\w+\}/g)].map(String).sort();
  for (const k of Object.keys(DICT.es)) eq(holes(DICT.es[k]), holes(DICT.en[k]), k);
  for (const l of ["es", "en"]) for (const [k, b] of [["fs.next.restore", "v8.restore"], ["fs.next.recheck", "caps.recheck"]]) {
    const name = new RegExp(`"${b.replace(".", "\\.")}": "([^"]+)"`).exec(read(`../../src/i18n/${l}.ts`))![1];
    if (!DICT[l][k].includes(name)) throw new Error(`${l} ${k}: ${name}`);
  }
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
