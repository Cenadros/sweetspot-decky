// What Content does with the answers to what it sends of a game (src/looks.ts, used as is by src/index.tsx): with one id and two games,
// the ones that come late, or are of the game the shortcut opened before, show and announce nothing.
// Run: node --experimental-strip-types tests/frontend/looks.test.ts (CI: frontend job).
import { readFileSync } from "node:fs";
import { Another, looks, another, readsOf, steady, STEADY_TRIES, strays, orUnsteady, QUIET_MS, Unsteady, type Answered } from "../../src/looks.ts";

let passed = 0, failed = 0;
async function test(name: string, f: () => Promise<void> | void) {
  try {
    await f();
    passed++;
    console.log(`ok    ${name}`);
  } catch (e) {
    failed++;
    console.log(`FAIL  ${name}\n${(e as Error).stack}`);
  }
}
function eq(a: unknown, b: unknown, msg = "") {
  if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${msg}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`);
}

type Ev = Answered & { of: string };
type Held = { save: { ok: (v: boolean) => void; no: () => void }; look: { ok: (v: Ev | null) => void; no: () => void }; done: Promise<void> };

/** The panel on one id, with each answer held until the test lets it go; `did` is all that's shown, announced or loaded */
function panel(whose: string | undefined, id = 7) {
  const send = looks();
  const now = { id: id as number | null, whose };
  const did: string[] = [];
  const loads: (() => Promise<boolean>)[] = []; // what each load comes to; with none said, it's loaded
  const p = {
    current: () => now.id,
    shown: () => now.whose,
    ev: (e: Ev) => did.push(`ev ${e.of}`),
    saved: (a: number) => did.push(`saved ${a}`),
    again: (a: number) => (did.push(`again ${a}`), (loads.shift() ?? (async () => true))()),
  };
  const sent = (of = now.whose, a = id): Held => {
    const h = {} as Held;
    const held = <T,>(k: "save" | "look") => () => new Promise<T>((ok, no) => ((h as any)[k] = { ok, no: () => no(new Error("made up")) }));
    h.done = send<Ev>({ appid: a, whose: of }, held<boolean>("save"), held<Ev | null>("look"), p);
    return h;
  };
  return { now, did, loads, sent };
}
const ev = (of: string, whose: string | null = of): Ev => ({ of, whose });

await test("as ever: both kept, the state's shown and the library looks again", async () => {
  for (const whose of ["A", ""]) { // ("": a Steam game's)
    const p = panel(whose), a = p.sent();
    a.look.ok(ev(whose));
    a.save.ok(true);
    await a.done;
    eq(p.did, [`ev ${whose}`, "saved 7"], whose);
  }
});

await test("with nothing to keep, only something to ask: the state's shown and nothing's announced, and another game's is loaded again", async () => {
  let p = panel("A"), a = p.sent();
  a.save.ok(null as any), a.look.ok(ev("A"));
  await a.done;
  eq(p.did, ["ev A"]);
  p = panel("A"), a = p.sent();
  a.save.ok(null as any), a.look.ok(ev("B"));
  await a.done;
  eq(p.did, ["again 7"]);
});

await test("A → B with the answers the other way round: B's stay, and A's late ones do nothing, whatever they say", async () => {
  for (const [kept, late] of [[true, ev("A")], [false, ev("B")], [true, null]] as [boolean, Ev | null][]) {
    const p = panel("A"), a = p.sent();
    p.now.whose = "B"; // the panel loaded B's data meanwhile
    const b = p.sent();
    b.save.ok(true);
    b.look.ok(ev("B"));
    await b.done;
    eq(p.did, ["ev B", "saved 7"]);
    a.look.ok(late);
    a.save.ok(kept);
    await a.done;
    eq(p.did, ["ev B", "saved 7"], `late: ${kept} ${late?.of}`);
  }
});

await test("B's data are on screen and nothing's been sent of them yet: A's late answer, that was good, isn't B's", async () => {
  const p = panel("A"), a = p.sent();
  p.now.whose = "B";
  a.save.ok(true);
  a.look.ok(ev("A"));
  await a.done;
  eq(p.did, []);
});

await test("two looks at the same game: the older one, answered last, changes nothing", async () => {
  const p = panel("A"), one = p.sent(), two = p.sent();
  two.save.ok(true);
  two.look.ok({ of: "new", whose: "A" });
  await two.done;
  one.save.ok(true);
  one.look.ok({ of: "old", whose: "A" });
  await one.done;
  eq(p.did, ["ev new", "saved 7"]);
});

await test("one of the two is refused, for it was of another game: nothing's shown nor announced, and the data are loaded again", async () => {
  for (const [kept, e, why] of [[false, ev("B"), "both"], [false, ev("A"), "only the state"], [true, ev("B"), "only what was seen"], [true, ev("A", null), "it changed as it was looked at"], [false, null, "and no answer"]] as [boolean, Ev | null, string][]) {
    const p = panel("A"), a = p.sent();
    a.save.ok(kept);
    a.look.ok(e);
    await a.done;
    eq(p.did, ["again 7"], why);
  }
});

await test("one of the two fails: the other's stands by itself, and neither for both", async () => {
  let p = panel("A"), a = p.sent();
  a.save.no();
  a.look.ok(ev("A"));
  await a.done;
  eq(p.did, ["ev A"], "the state wasn't kept: it isn't announced");
  p = panel("A");
  a = p.sent();
  a.save.ok(true);
  a.look.no();
  await a.done;
  eq(p.did, ["saved 7"]);
  p = panel("A");
  a = p.sent();
  a.save.no();
  a.look.ok(ev("B"));
  await a.done;
  eq(p.did, ["again 7"], "and the one that answers may be of another game");
  p = panel("A");
  a = p.sent();
  a.save.no();
  a.look.no();
  await a.done;
  eq(p.did, []);
});

await test("not known whose it is: refused again with the same one, it isn't loaded round and round", async () => {
  const p = panel("A");
  for (let i = 0; i < 5; i++) {
    const a = p.sent(); // (loaded again, and it comes back with the same)
    a.save.ok(false);
    a.look.ok(ev("A", null));
    await a.done;
  }
  eq(p.did, ["again 7"], "once");
  const good = p.sent();
  good.save.ok(true);
  good.look.ok(ev("A"));
  await good.done;
  const later = p.sent();
  later.save.ok(false);
  later.look.ok(ev("B"));
  await later.done;
  eq(p.did, ["again 7", "ev A", "saved 7", "again 7"], "and once it's known, a real change is loaded");
});

await test("the load fails, or a newer one took its place: it isn't given up for good, and nothing's left unhandled", async () => {
  const p = panel("A");
  p.loads.push(() => Promise.reject(new Error("made up")), async () => false);
  for (let i = 0; i < 4; i++) {
    const a = p.sent();
    a.save.ok(false);
    a.look.ok(ev("B"));
    await a.done;
  }
  eq(p.did, ["again 7", "again 7", "again 7"], "each look tries again until it's loaded, and then no more");
});

await test("the newer look fails whole: the older one, that was good, is still the last thing known", async () => {
  const p = panel("A"), one = p.sent(), two = p.sent();
  two.save.no();
  two.look.no();
  await two.done;
  one.save.ok(true);
  one.look.ok(ev("A"));
  await one.done;
  eq(p.did, ["ev A", "saved 7"]);
});

await test("the data that come are of another game: only with some on screen, and not by the id", () => {
  eq([another(undefined, "A"), another("A", "A"), another("A", "B"), another("A", undefined), another("", "")], [false, false, true, true, false]);
  const src = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
  const apply = src.slice(src.indexOf("const applyGame = "), src.indexOf("const infoRef = "));
  eq(/const other = another\(shownWhose\.current, g\.whose\);[^]*if \(other\) \{\s*forgetGame\(\);\s*dropFpsDraft\(\);\s*forgetOutcome\(id\);\s*\}[^]*setInfo\(g\);[^]*if \(other \|\| \(\(!userPicked \|\| fresh\) && tries\.mayTell\(id, goals\)\)\) \{/.test(apply), true, "what was chosen, shown or half saved was the other one's, before its data are put");
  eq((src.match(/forgetGame\(\);/g) || []).length, 2, "the same as with another id");
  const forget = src.slice(src.indexOf("const forgetGame = "), src.indexOf("const reloadPdc = "));
  for (const x of ["setNUnknown(0)", "setTdpDraft(null)", "setUserPicked(false)", "setPdc(null)", "setPdcLoaded(null)", "setPdcPending(null)", "setMeasured(null)", "setBattery(null)", "setSes(null)", "setCrashes(null)"]) eq(forget.includes(x), true, x);
  for (const x of ["<Editor", "<OptimalExtras", "<MeasureTab"]) for (const at of src.split(new RegExp(`${x}(?=\\s)`)).slice(1)) eq(/^\s+key=\{info\.whose\}/.test(at), true, `${x} starts over with another game`);
  eq(/const whose = shownWhose\.current;[^]*currentAppId\(\) !== id \|\| shownWhose\.current !== whose\) return;/.test(src), true, "nor its sessions or its watts, come late");
});

await test("another game on screen by then: what was kept is announced, nothing is shown nor loaded; and each id by itself", async () => {
  let p = panel("A"), a = p.sent();
  p.now.id = 8;
  a.save.ok(true);
  a.look.ok(ev("A"));
  await a.done;
  eq(p.did, ["saved 7"]);
  p = panel("A");
  a = p.sent();
  p.now.id = 8;
  a.save.ok(false);
  a.look.ok(ev("B"));
  await a.done;
  eq(p.did, []);
  p = panel("A");
  a = p.sent();
  const other = p.sent("X", 8);
  other.save.ok(true);
  other.look.ok(ev("X"));
  await other.done;
  a.save.ok(true);
  a.look.ok(ev("A"));
  await a.done;
  eq(p.did, ["saved 8", "ev A", "saved 7"], "a look of another id doesn't make this one old");
});

await test("Content uses it, and nothing else shows or announces those answers", () => {
  const src = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
  eq((src.match(/setPanelState\(/g) || []).length, 1);
  eq((src.match(/gameStateCall\(/g) || []).length, 1);
  const i = src.indexOf("void sendLook({ appid: id, whose }");
  eq(i > 0 && src.slice(i, i + 700).includes("{ ...panelToSend.s, whose }") && src.slice(i, i + 700).includes("{ ...panelToSend.obs, whose }"), true, "both say whose");
  eq((src.match(/new CustomEvent\(PANEL_SAVED/g) || []).length, 1);
  eq(/setInfo\(g\);\s*shownWhose\.current = g\.whose;/.test(src), true, "whose is on screen goes with what is");
});

await test("get_game that won't stay the same game: asked again, a few times and no more; what came of it is never shown", async () => {
  for (const [bad, asked, ends] of [[0, 1, "B"], [1, 2, "B"], [2, 3, "B"], [9, STEADY_TRIES, "failed"]] as const) {
    let n = 0, pauses = 0;
    const got = await steady(async () => (n++ < bad ? { unsteady: true, whose: null } : { whose: "B" }) as { unsteady?: boolean; whose: string | null }, async () => void pauses++)
      .then((g) => g.whose, () => "failed");
    eq([got, n, pauses], [ends, asked, asked - 1], `${bad}`);
  }
  const e = await steady(async () => ({ unsteady: true, error: "it can't be told" }), async () => {}).catch((x) => x);
  eq([e instanceof Unsteady, e.message], [true, "it can't be told"], "said as the backend says it");
  const said: string[] = [];
  let busy = true;
  eq(await Promise.reject(e).catch(orUnsteady((x) => void said.push(x))), false, "whoever waits for the load goes on: no button's left off");
  busy = false;
  eq([said, busy], [["it can't be told"], false]);
  eq(await Promise.reject(new Error("no")).catch(orUnsteady((x) => void said.push(x))).catch((x) => x.message), "no", "another failure isn't hidden");
  eq(said.length, 1);
  let n = 0;
  eq(await steady(async () => { n++; throw new Error("no"); }, async () => {}).catch((e) => e.message), "no");
  eq(n, 1, "an error of another kind is as ever: not asked again");
});

await test("what else a view shows says whose it's for, and another's is never given", async () => {
  const asked: unknown[] = [];
  const read = readsOf(async (...x) => (asked.push(x), x[1] === "A" ? { done: true, out: null } : { done: false }), "A");
  eq([await read("get_crashes")(7), asked], [null, [[7, "A", "get_crashes", []]]]);
  for (const [whose, says] of [["B", { done: false }], [undefined, { done: false }], ["A", null], ["A", {}]] as const) {
    let e: unknown;
    await readsOf(async () => says as any, whose)("get_editor")(7, "calidad").catch((x) => (e = x));
    eq(e instanceof Another, true, `${whose} ${JSON.stringify(says)}`);
  }
});

await test("a view that turns out to be another's: loaded again one at a time, a few times and no more, and only if it's still there; what was missing is read again though it's the same game", async () => {
  const again: number[] = [];
  let here = true, how = async () => {}, done = 0, clock = 0;
  const s = strays((id) => { again.push(id); return how(); }, () => here, () => void done++, () => clock);
  const settled = () => new Promise((r) => setTimeout(r));
  s.came(7);
  eq(done, 0, "nothing was missing");
  s.met(7, "A"); s.met(7, "A"); s.met(7, "A");
  eq(again, [7], "three of its reads, one load");
  s.came(7); s.came(7); await settled();
  eq(done, 1, "back at the same one: the rest is read again, once");
  // one read that's another's each time, with the data coming well in between
  for (let i = 0; i < 9; i++) { clock += 1000; s.met(7, "A"); s.came(7); await settled(); }
  eq(again.length, STEADY_TRIES, "not round and round");
  s.met(7, "B"); await settled();
  eq(again.length, STEADY_TRIES + 1, "another view of the same id");
  clock += QUIET_MS; s.met(7, "B"); await settled();
  eq(again.length, STEADY_TRIES + 2, "a good while after");
  here = false; s.met(8, "A"); s.came(8);
  eq(again.length, STEADY_TRIES + 2, "nobody's looking at it");
  // its own load fails, or a newer one overtakes it: whichever brings the data, what's missing is read again
  here = true; done = 0; how = async () => { throw new Error("no"); };
  s.met(9, "A"); await settled();
  eq(done, 0);
  s.came(9);
  eq(done, 1);
});

await test("the panel reads nothing of a game's any other way", () => {
  const src = (f: string) => readFileSync(new URL(`../../src/${f}`, import.meta.url), "utf8");
  const main = readFileSync(new URL("../../main.py", import.meta.url), "utf8");
  const names = [...main.slice(main.indexOf("LOOKS = ("), main.indexOf("class Plugin:")).matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
  eq(names.length, 10);
  const all = ["index.tsx", "trialui.tsx", "researchui.tsx"].map(src).join("\n");
  for (const x of [...names, "get_tdp_pending"]) eq(new RegExp(`callable<[^;]*>\\(\\s*"${x}"`).test(all), false, x);
  for (const x of names) eq(all.includes(`("${x}")`), true, `${x} is read with whose view it's for`);
  eq(/steady\(\(\) => getGame\(a, f\), \(\) => pause\(1000\)\)/.test(all), true);
  eq((all.match(/\bgetGame\(/g) || []).length, 1, "and get_game once, there");
  eq(/if \(stray\) return strayed\.met\(id, whose\);[^]*setPdc\(t\);/.test(all), true, "nothing's put of a view that isn't it");
  eq(/if \(!info && unsteady !== null\) \{[^]*?\{unsteady\}[^]*?reload\(appid, true\)[^]*?m3\.retry[^]*?if \(!info \|\| !details\)/.test(all), true, "nor does it wait for ever: it's said, with a way to try again");
  for (const x of ["<Editor", "<MeasureTab", "<OptimalExtras"]) for (const at of all.split(new RegExp(`${x}(?=\\s)`)).slice(1)) eq(/onStray=\{strayed\.met\}[^]*?(cameBack=\{cameBack\}|rev=\{rev\})/.test(at.slice(0, 500)), true, x);
  eq((all.match(/, cameBack\]\)/g) || []).length, 3, "read again once it's loaded again");
  eq(/const reload = [^]*?applyGame\(id, fresh, g, d, tools, saved, attempt, goals\)\)[^]{0,300}?\.catch\(orUnsteady\(/.test(all), true, "every load, whoever asks for it");
  eq(/strayed\.came\(id\);\s*setDynamic\(g\.i18n\);\s*setInfo\(g\);/.test(all), true, "whichever load brings them");
  eq(/const data = d\?\.appid === appid && d\.whose === whose \? d\.d : null;/.test(all), true, "nor another's trial");
});

console.log(`${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
