// Restore, as the panel does it: the code of its two dialogs (src/index.tsx) is run as it's written there, compiled on the spot, with a
// made-up backend, panel and Steam. A shortcut may be made to open another game with the dialog open, or between a step and the next.
// Run: node --experimental-strip-types tests/frontend/restore.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { applyFpsCap } from "../../src/fpscap.ts";
import { en } from "../../src/i18n/en.ts";
import { es } from "../../src/i18n/es.ts";
import * as O from "../../src/optimize.ts";
import { ordersOn, Refused, saidOf } from "../../src/orders.ts";
import * as launchMerge from "../../src/launch.ts";
import { once, within } from "../../src/optimize.ts";

// the compiler that builds the panel, @decky/rollup's own (the "typescript" of package.json only checks types from version 7 on)
const ts = createRequire(realpathSync(new URL("../../node_modules/@decky/rollup/package.json", import.meta.url)))("typescript");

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

const src = (f: string) => readFileSync(new URL(`../../src/${f}`, import.meta.url), "utf8");
/** What's between those two (or to the end), once each: if the panel's code moves, this stops instead of testing something else */
function piece(text: string, from: string, to?: string) {
  const i = text.indexOf(from), j = to === undefined ? text.length : text.indexOf(to, i);
  if (i < 0 || j < 0 || text.indexOf(from, i + 1) >= 0) throw new Error(`not found, or twice: ${from}`);
  return text.slice(i, j);
}
const index = src("index.tsx");
const CODE = [
  piece(src("i18n/index.ts"), "export function t(", "// Spanish display text"),
  piece(src("caps.tsx"), "export function partList(", "/** The lines under the state"),
  piece(src("refused.ts"), "export const refusedText"),
  piece(index, "const sayRefused = ", "const oneAtATime = "),
  piece(index, "  const doFpsCap = async", "  // Optimize: graphics (now"),
  piece(index, "  const restoring = async", "  // ----- actions"),
].join("\n").replace(/^export /gm, "");
const js = ts.transpileModule(CODE, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" } }).outputText;

type Step = { answer?: unknown; opens?: string | null; lost?: boolean };
/** The panel with A on screen. steps: before each order that gets there, what the shortcut opens from then on (null: it can't be told) and what's answered. */
function panel(words: Record<string, string>, steps: Record<string, Step>, capOk: boolean) {
  const did: string[] = [], asked: [string, string | null, unknown[]][] = [], log: string[] = [], toasts: string[] = [];
  let opens: string | null = "A", modal: any = null;
  const order = async (_id: number, whose: string | null, name: string, args: unknown[]): Promise<any> => {
    asked.push([name, whose, args]);
    const s = steps[name] ?? {};
    if ("opens" in s) opens = s.opens!;
    if (whose !== opens) return { done: false, why: opens === null ? "unknown" : "changed", maybe: false };
    did.push(`${opens} ${name}`);
    if (s.lost) throw new Error("no answer");
    if (s.answer && typeof s.answer === "object" && "done" in s.answer) return s.answer;
    return { done: true, out: s.answer ?? (name === "set_fps_cap" ? true : { ok: true }) };
  };
  const info: any = { whose: "A", running: false };
  const env: Record<string, unknown> = {
    dict: words, es, saidOf, ordersOn, order, applyFpsCap, capOk, autoNow: null, info, appid: 3000000001, ConfirmModal: "modal", Fragment: "fragment",
    toaster: { toast: (x: any) => { toasts.push(x.body); log.push("said"); } }, oneAtATime: O.once(), appName: () => "Made up", copyDate: () => "Hoy 10:00",
    gameStatus: async () => ({ eval: null }), h: (type: unknown, props: any, ...children: unknown[]) => ({ type, props, children }),
    showModal: (x: any) => { modal = x; }, reload: async () => { log.push("loaded again"); return true; },
  };
  const made = new Function(...Object.keys(env), `${js}\nreturn { doRestoreMine, doRestoreCopy };`)(...Object.values(env));
  return {
    did, asked, log, toasts, info,
    open: (which: "last" | "copy") => (which === "last" ? made.doRestoreMine() : made.doRestoreCopy({ stamp: "20260101-100000-00", at: 1, kind: "optimize", preset: null, original: false }), modal.props),
    now: (x: string | null) => { opens = x; },
  };
}
const DIALOGS = [["last", "restore_last", []], ["copy", "restore_backup", ["20260101-100000-00"]]] as const;
const LANGS = [["es", es], ["en", en]] as [string, Record<string, string>][];
const SAID = {
  es: { changed: "Este acceso directo ahora abre otro juego. Se detuvo la operación.", unknown: "No se pudo confirmar qué juego abre este acceso directo. Se detuvo la operación.",
    kept: "Ya se había guardado en el juego anterior: gráficos.", review: "Revisa los ajustes del juego anterior." },
  en: { changed: "This shortcut opens another game now. The operation was stopped.", unknown: "It couldn't be confirmed which game this shortcut opens. The operation was stopped.",
    kept: "Already saved in the previous game: graphics.", review: "Check the previous game's settings." },
} as any;
/** Each dialog, in each language */
async function each(f: (which: "last" | "copy", name: string, args: readonly unknown[], words: Record<string, string>, said: any, at: string) => Promise<void>) {
  for (const [l, words] of LANGS) for (const [which, name, args] of DIALOGS) await f(which, name, args, words, SAID[l], `${l} ${which}`);
}

await test("refused before anything's done: with the dialog open it's made to open another game, or it can't be told which; nothing else is asked, and it isn't said to be restored", async () => {
  await each(async (which, name, args, words, said, at) => {
    for (const [now, why] of [["B", "changed"], [null, "unknown"]] as const) for (const capOk of [true, false]) {
      const p = panel(words, {}, capOk), d = p.open(which);
      p.now(now);
      p.info.whose = "B"; // (the panel has already loaded the other one's behind the dialog: the order is still for A's)
      await d.onOK();
      eq([p.did, p.asked], [[], [[name, "A", args]]], at);
      eq([p.toasts, p.log], [[said[why]], ["said", "loaded again"]], at);
    }
  });
});

await test("stopped once the settings are back: it's said that it stopped and that they were kept, not that all of it was restored; and the other game's limit isn't touched", async () => {
  await each(async (which, name, _args, words, said, at) => {
    for (const [now, why] of [["B", "changed"], [null, "unknown"]] as const) {
      const p = panel(words, { set_fps_cap: { opens: now } }, true);
      await p.open(which).onOK();
      eq([p.did, p.asked.map((x) => x.slice(0, 2))], [[`A ${name}`], [[name, "A"], ["set_fps_cap", "A"]]], at);
      eq([p.toasts, p.log], [[`${said[why]} ${said.kept}`], ["said", "loaded again"]], at);
      eq(p.toasts[0].includes(words["toast.gfx.restored"]), false, at);
    }
  });
});

await test("stopped halfway through putting them back: it's said to look at the previous game's settings", async () => {
  await each(async (which, name, _args, words, said, at) => {
    const p = panel(words, { [name]: { answer: { done: false, why: "changed", maybe: true } } }, true);
    await p.open(which).onOK();
    eq([p.toasts, p.asked.length], [[`${said.changed} ${said.review}`], 1], at);
  });
});

await test("all of it done: said once, as ever, with the limit asked for where there's one (Steam's games) and without it (a shortcut)", async () => {
  await each(async (which, name, _args, words, _said, at) => {
    for (const capOk of [true, false]) {
      const p = panel(words, {}, capOk);
      await p.open(which).onOK();
      eq(p.did, [`A ${name}`, ...(capOk ? ["A set_fps_cap"] : [])], at);
      eq([p.toasts, p.log], [[words["toast.gfx.restored"]], ["said", "loaded again"]], at);
    }
  });
});

await test("what isn't a change of game is said as ever: a copy that can't be put back, an answer that's lost, or only its limit left", async () => {
  await each(async (which, name, _args, words, said, at) => {
    const no = panel(words, { [name]: { answer: { ok: false, error: "made up" } } }, true);
    await no.open(which).onOK();
    eq([no.toasts, no.asked.length], [["made up"], 1], at);
    const lost = panel(words, { [name]: { lost: true } }, true);
    await lost.open(which).onOK();
    eq([lost.toasts, lost.asked.length], [["Error: no answer"], 1], at);
    const left = panel(words, { set_fps_cap: { answer: false } }, true);
    await left.open(which).onOK();
    eq(left.toasts, [`${words["toast.gfx.restored"]}. ${words["caps.line.notApplied"].replace("{parts}", words["caps.part.fps_limit"])}`], at);
    for (const p of [no, lost, left]) eq([p.log, Object.values(said).some((x) => p.toasts[0].includes(x as string))], [["said", "loaded again"], false], at);
  });
});

// The game's launch options in Steam, that no copy has: the player's are kept as SweetSpot adds its own, and put back when they ask.
const LAUNCH = ts.transpileModule([
  piece(src("i18n/index.ts"), "export function t(", "// Spanish display text"),
  piece(src("refused.ts"), "export const refusedText"),
  piece(src("caps.tsx"), "export function partList(", "/** The lines under the state"),
  piece(index, "const sayRefused = ", "const launchAsked = "),
  piece(index, "  const onLaunch = async", "  const doProton = async"),
  piece(index, "  const doLaunch = ", "  const doCapture = "),
].join("\n").replace(/^export /gm, ""), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" } }).outputText;
/** Steam with those options for the game, and a backend that keeps the first ones it's given until it's told which to drop (main.py; tests/test_late_clicks.py) */
function steam(words: Record<string, string>, first: string, known: string[], tokens: string[] = []) {
  const kept: { is: string | null } = { is: null }, set: string[] = [], toasts: string[] = [];
  let now = first, opens: string | null = "A", loads = 0, copies = 0, subs = 0, hook = (_name: string): unknown => undefined;
  const said = new Set<(d: any) => void>(), busy: boolean[] = [], O = { once, within };
  let deaf = false;
  let lagging = false, shown = first; // what Steam says: what there is, but for when it lags
  const tell = () => { if (!lagging) shown = now; if (!deaf && !lagging) for (const f of [...said]) f({ strLaunchOptions: shown }); };
  const order = async (_id: number, whose: string | null, name: string, [x]: unknown[]): Promise<any> => {
    asks.push(name);
    if (whose !== opens) return { done: false, why: opens === null ? "unknown" : "changed", maybe: false };
    await hook(name);
    if (whose !== opens) return { done: false, why: opens === null ? "unknown" : "changed", maybe: false };
    if (name === "save_launch_original") return kept.is === null && (kept.is = x as string, copies++), { done: true, out: true };
    if (name === "launch_original") return { done: true, out: kept.is === null ? null : { text: kept.is, id: `${copies}` } };
    if (name !== "drop_launch_original") throw new Error(name);
    if (kept.is === null || x !== `${copies}`) return { done: true, out: false };
    kept.is = null;
    return { done: true, out: true };
  };
  let silent = false, again = async () => {};
  let launchAsked = launchMerge.asking(), regs = 0;
  const asks: string[] = [];
  const at = (ours: string, names = known) => {
    const env: Record<string, unknown> = { O, launchAsked, setBusy: (x: boolean) => busy.push(x),  dict: words, es, saidOf, ordersOn, Refused, order, launchMerge, info: { whose: "A" }, appid: 3000000001, recLaunch: ours, knownLaunch: names, pdcTokens: tokens,
      SteamClient: { Apps: { SetAppLaunchOptions: (_id: number, x: string) => { hook("Steam"); set.push(x); now = x; tell(); },
        RegisterForAppDetails: (_id: number, f: (d: any) => void) => { subs++, regs++; said.add(f); if (!silent) f({ strLaunchOptions: shown }); return { unregister: () => { subs--; said.delete(f); } }; } } }, toaster: { toast: (x: any) => toasts.push(x.body) }, reload: async () => { loads++; await again(); } };
    return new Function(...Object.keys(env), `${LAUNCH}\nreturn { doLaunch, doRestoreLaunch };`)(...Object.values(env));
  };
  return { asks, asked: launchAsked, again: () => { launchAsked = launchMerge.asking(); }, did: () => [regs, asks.length, set.length, toasts.length, loads, busy.length], hears: (who: "watcher" | "press", x: string) => { const l = [...said]; (who === "press" ? l[l.length - 1] : l[0])?.({ strLaunchOptions: x }); }, kept, set, toasts, busy, lag: (x: boolean) => { lagging = x; tell(); }, seen: () => shown, deaf: (x: boolean) => { deaf = x; }, silent: (x: boolean) => { silent = x; }, reloads: (f: () => Promise<void>) => { again = f; }, subs: () => subs, at, on: (f: (name: string) => unknown) => { hook = f; }, now: () => now, write: (x: string) => { now = x; tell(); }, opens: (x: string | null) => { opens = x; }, loads: () => loads,
    apply: (ours: string) => at(ours).doLaunch() as Promise<void>, back: () => at(known[0]).doRestoreLaunch() as Promise<void> };
}
const OURS = 'MADE=1 WINEDLLOVERRIDES="made=n" wrapmade %command% -made', OTHER = "MADE=2 %command% -other";
/** What Steam would run with them: variables, what goes before and what goes after, each in its order */
const means = (x: string) => launchMerge.serialize(launchMerge.parse(x));
const THEIRS = ["", "-novid", "FOO=1 %command%", 'FOO="a b" wraptheirs %command% -novid -w 1280', 'WINEDLLOVERRIDES="theirs=n,b" %command%', "MADE=1 %command%", "MADE=0 %command%", "wrapmade %command% -made"];

await test("the player's launch options, whatever they were: they stay as SweetSpot's are added, and are the ones there are again once put back; said once each", async () => {
  for (const [l, words] of LANGS) for (const theirs of THEIRS) {
    const p = steam(words, theirs, [OURS, OTHER]), at = `${l}: ${theirs}`;
    await p.apply(OURS);
    eq([p.kept.is, p.set.length, p.toasts.length, p.toasts[0].startsWith(words[theirs === "MADE=0 %command%" ? "toast.launch.applied_partly" : "toast.launch.applied"]), p.loads()], [theirs, 1, 1, true, 1], at);
    eq(launchMerge.contains(p.now(), theirs), true, `${at}: theirs are still there: ${p.now()}`);
    eq(launchMerge.contains(p.now(), OURS), theirs !== "MADE=0 %command%", `${at}: and SweetSpot's, but for one of theirs with another value`);
    await p.back();
    eq([means(p.now()), p.kept.is, p.toasts[1], p.set.length], [means(theirs), null, words["toast.launch.restored"], 2], at);
    await p.back(); // pressed again on a panel that hadn't been drawn anew: there's nothing kept, and Steam's isn't touched
    eq([p.set.length, p.toasts.length], [2, 2], at);
  }
});

await test("SweetSpot's changed for another priority's: what's put back is what the player had before the first ones, and nothing of either is left", async () => {
  for (const [l, words] of LANGS) for (const theirs of THEIRS) {
    const p = steam(words, theirs, [OURS, OTHER]);
    for (const x of [OURS, OTHER, OURS, OTHER]) await p.apply(x);
    eq([p.kept.is, p.now().includes("wrapmade"), launchMerge.contains(p.now(), "%command% -other")], [theirs, false, true], `${l}: ${theirs}`);
    await p.back();
    eq(means(p.now()), means(theirs), `${l}: ${theirs}`);
  }
});

await test("what somebody else added since stays as they're put back: the player's own, and Power Control's though it's the same as SweetSpot's", async () => {
  const p = steam(es, "FOO=1 %command%", [OURS], ["MADE=1"]);
  await p.apply(OURS);
  p.write(p.now().replace("%command%", "wrapsince %command% -since"));
  await p.back();
  eq(means(p.now()), "FOO=1 MADE=1 wrapsince %command% -since");
});

await test("the shortcut opens another game by then, or it can't be told which: its options aren't touched, nor are the ones kept given away; back at it, they're put back", async () => {
  for (const [l, words] of LANGS) for (const [now, why] of [["B", "changed"], [null, "unknown"]] as const) {
    const p = steam(words, "-novid", [OURS]);
    p.opens(now);
    await p.apply(OURS);
    eq([p.set, p.kept.is, p.toasts, p.loads()], [[], null, [SAID[l][why]], 1], l);
    p.opens("A"), await p.apply(OURS), p.opens(now);
    await p.back();
    eq([p.set.length, p.kept.is, p.toasts.at(-1), p.loads()], [1, "-novid", SAID[l][why], 3], l);
    p.opens("A"), await p.back();
    eq([means(p.now()), p.kept.is], [means("-novid"), null], l);
  }
});

/** One press by itself: Steam with `now`, that takes what it's given (`as`: as what; undefined: nothing's heard of it), and a copy of `text` */
async function press(o: { now?: string | null; text?: string | null; known?: string[]; protect?: string[]; as?: (x: string) => string | null | undefined; looks?: (n: number) => any; drop?: () => any; at?: (n: number, tell: (x: any) => void) => void }) {
  const did: string[] = [], reads: ((d: any) => void)[] = [];
  let n = 0;
  const asked = launchMerge.asking();
  const steam = asked.listen(1, (f) => { reads.push(f); if (o.now !== null) f({ strLaunchOptions: o.now ?? "" }); return { unregister: () => {} }; });
  const tell = (x: any) => { for (const f of [...reads]) f({ strLaunchOptions: x }); };
  const out = await launchMerge.launchBack({
    copy: async () => { n++; o.at?.(n, tell); return o.looks ? o.looks(n) : o.text == null ? null : { text: o.text, id: "1" }; },
    drop: async (id) => { did.push(`drop ${id}`); return o.drop ? o.drop() : true; }, refused: (e) => e instanceof Refused, clear: () => asked.clear(1, steam, 15),
    put: (to) => { did.push("written"); return asked.put(1, to, steam, (x) => { did.push(x); const y = o.as ? o.as(x) : x; if (y !== undefined) tell(y); }, 15); }, steam, known: o.known ?? ["-w 1080"], protect: o.protect ?? [], ms: 15,
  }).catch((e) => (e instanceof Refused ? "refused" : Promise.reject(e)));
  return [out, ...did];
}
const NOW = "%command% -novid -w 1080", ITS = { now: NOW, text: "-novid" };

await test("the copy goes only once Steam is seen with the player's options, and it's that very one", async () => {
  eq(await press(ITS), ["done", "written", "-novid", "drop 1"]);
  eq(await press({ now: "%command% -w 1080", text: "" }), ["done", "written", "", "drop 1"], "having had none is something to put back");
  eq(await press({ now: "", text: "" }), ["done", "drop 1"], "there already: nothing's written");
  eq(await press({ ...ITS, as: (x) => `%command%  ${x}` }), ["done", "written", "-novid", "drop 1"], "the same written another way");
  eq(await press({ now: NOW, text: null }), ["none"]);
  eq(await press({ ...ITS, now: 'P="a b" WINEDLLOVERRIDES="dxgi=n" pw %command% -novid -w 1080 -q', protect: ["P=a b", "WINEDLLOVERRIDES=dxgi=n", "pw", "-q"] }),
    ["done", "written", 'P="a b" WINEDLLOVERRIDES="dxgi=n" pw %command% -novid -q', "drop 1"], "what's more is what another plugin says is its own");
  for (const as of [() => undefined, () => null, () => NOW, () => ""]) eq(await press({ ...ITS, as }), ["unconfirmed", "written", "-novid"], `${as}: not confirmed`);
  eq(await press({ ...ITS, as: () => { throw new Error("made up"); } }), ["unconfirmed", "written", "-novid"], "Steam's call throws");
  eq(await press({ ...ITS, drop: () => false }), ["left", "written", "-novid", "drop 1"], "another copy took its place");
  for (const drop of [() => { throw new Error("made up"); }, () => new Promise(() => {}), () => undefined]) eq(await press({ ...ITS, drop }), ["left", "written", "-novid", "drop 1"], "no word of the copy");
  eq(await press({ ...ITS, drop: () => { throw new Refused("changed"); } }), ["refused", "written", "-novid", "drop 1"]);
});

await test("not known, or not the same as was looked at: nothing's written and the copy isn't touched", async () => {
  const c = { text: "-novid", id: "1" };
  eq(await press({ ...ITS, now: null }), ["not_now"], "Steam doesn't say: it isn't having none");
  for (const d of [undefined, null, {}, { strLaunchOptions: null }]) eq(launchMerge.live((f) => (f(d), undefined)).now(), null, JSON.stringify(d));
  eq(launchMerge.live(() => { throw new Error("made up"); }).now(), null);
  for (const looks of [() => { throw new Error("made up"); }, () => new Promise(() => {}), () => undefined, () => ({}), () => "-novid", (n: number) => (n > 1 ? null : c), (n: number) => (n > 1 ? { ...c, id: "2" } : c)])
    eq(await press({ ...ITS, looks }), ["not_now"], `${looks}`);
  for (const looks of [() => { throw new Refused("changed"); }, (n: number) => { if (n > 1) throw new Refused("unknown"); return c; }]) eq(await press({ ...ITS, looks }), ["refused"], `${looks}`);
  eq(await press({ ...ITS, at: (n, tell) => { if (n === 2) tell(`${NOW} -since`); } }), ["not_now"], "changed meanwhile");
  eq(await press({ ...ITS, at: (n, tell) => { if (n === 2) tell(undefined); } }), ["not_now"], "not said any more");
});

await test("whose is what can't be told: nothing's written, mixed nor taken for put back", async () => {
  for (const bad of ['-t "a', "-a; b", "X=$(cat f) %command%", 'sh -c "%command%"']) for (const x of [{ now: bad, text: "-novid" }, { now: NOW, text: bad }, { now: bad, text: bad }, { now: "", text: bad }]) eq(await press(x), ["unclear"], JSON.stringify(x));
  eq(await press({ now: "X=1 %command% -w 1080", text: "X=$(cat f) %command%" }), ["unclear"], "the copy, though nothing of it would go back");
  for (const known of [[], ["-w 900"]]) {
    eq(await press({ ...ITS, known }), ["unclear"], "SweetSpot's of before, that the profile no longer says");
    eq(await press({ now: "-novid", text: "-novid", known }), ["done", "drop 1"], "none of it is left");
    eq(await press({ now: "", text: "-novid", known }), ["done", "written", "-novid", "drop 1"]);
  }
  eq(await press({ ...ITS, now: `${NOW} -since` }), ["partial", "written", "%command% -novid -since"], "what's been added since stays, and so does the copy");
  eq(await press({ now: "%command% -w 1080 -z", text: "-w 1080" }), ["partial"], "nothing to take away nor put back");
  eq(await press({ now: "%command% -w 1080 -x", text: "", known: ["-x"] }), ["partial", "written", "%command% -w 1080"], "SweetSpot's of before, only half of it recognised");
  eq(await press({ now: "%command% -w 1080 -x", text: "-w 720", known: ["-w 720", "-x"] }), ["partial", "written", "%command% -w 1080"], "and the player's isn't back");
});

await test("the button: what's said is what's happened, without anything of the options in it, and only the game's watcher goes on listening", async () => {
  const SECRET = "made-up-secret";
  for (const [l, words] of LANGS) {
    const say = async (key: string, f: (p: ReturnType<typeof steam>) => void, names = [OURS], kept: string | null = `-${SECRET}`) => {
      const p = steam(words, `-${SECRET}`, [OURS]);
      await p.apply(OURS);
      f(p);
      await p.at("", names).doRestoreLaunch();
      await new Promise((r) => setTimeout(r, 1));
      eq([p.toasts.slice(1), p.kept.is, p.busy, p.subs(), p.loads()], [[words[key]], kept, [true, false, true, false], 1, 2], `${l}: ${key}`);
      eq(p.toasts.join().includes(SECRET), false);
      return p;
    };
    await say("toast.launch.restored", () => {}, [OURS], null);
    eq((await say("toast.launch.unclear", (p) => p.write(`${p.now()} -t "a`))).set.length, 1);
    eq((await say("toast.launch.unclear", () => {}, [])).set.length, 1, "with nothing recommended any more");
    let n = 0;
    await say("toast.launch.partial", (p) => p.write(`${p.now()} -since`));
    await say("toast.launch.back_not_now", (p) => p.on((x) => { if (x === "launch_original") throw new Error(SECRET); }));
    eq((await say("toast.launch.back_not_now", (p) => p.on((x) => { if (x === "launch_original" && ++n === 2) p.write(`${p.now()} -since`); }))).set.length, 1);
    await say("toast.launch.unconfirmed", (p) => p.on((x) => { if (x === "Steam") throw new Error(SECRET); }));
    await say("toast.launch.left", (p) => p.on((x) => { if (x === "drop_launch_original") throw new Error(SECRET); }));
  }
});

await test("another game's once they've been asked for in Steam: it isn't said to be done, the copy stays and it's said to look", async () => {
  for (const [l, words] of LANGS) {
    const p = steam(words, "-novid", [OURS]);
    await p.apply(OURS);
    p.on((x) => { if (x === "drop_launch_original") p.opens("B"); });
    await p.back();
    eq([p.toasts[1], p.kept.is], [`${SAID[l].changed} ${words["refused.review"]}`, "-novid"], l);
  }
});

await test("applying says what's happened: there already, none added, only some, or all; where nothing changes no copy's made and nothing's asked for", async () => {
  const SECRET = "made-up-secret", W = "%command% -w 1080", TWO = "%command% -w 1080 -x", LOOSE = `%command% ${SECRET} -x`;
  for (const [l, words] of LANGS) {
    const say = async (theirs: string, ours: string, known = [ours]) => {
      const p = steam(words, theirs, known);
      await p.apply(ours);
      eq([p.toasts.length, p.toasts.join().includes(SECRET), /\{|-w|1080/.test(p.toasts.join())], [1, false, false], `${l}: ${theirs}: nothing of the options in it`);
      return [Object.keys(words).find((k) => k.startsWith("toast.launch.") && p.toasts[0].split(" · ")[0] === words[k]), p.set.length, p.kept.is, p.asks.includes("save_launch_original")];
    };
    const still = (k: string) => [`toast.launch.${k}`, 0, null, false], done = (k: string, theirs: string) => [`toast.launch.${k}`, 1, theirs, true];
    eq(await say(`-${SECRET} -w 1080`, W), still("already"), l);
    for (const theirs of [`-${SECRET} -w 720`, `-${SECRET}; b`, `-t "${SECRET}`, `sh -c "%command% ${SECRET}"`, `%command% -w 1080 ; ${SECRET}`]) eq(await say(theirs, W), still("not_added"), `${l}: ${theirs}`);
    eq(await say("-w 720 -x", TWO), still("not_added"), `${l}: one's there and the other can't be put`);
    eq(await say("map", LOOSE), done("applied_partly", "map"), `${l}: a value of the recommendation isn't said either`);
    eq(await say("-w 720", TWO), done("applied_partly", "-w 720"), l);
    // another priority's go only as some of this one's come: with none that can be put, everything's left as it was
    const OLD = "%command% -old", D = (x: string) => `WINEDLLOVERRIDES="${x}" %command%`;
    for (const [theirs, ours, known] of [["%command% -old -w 720", W, [OLD, W]], ["-old -w 720", W, [OLD, W]], ["OLD=1 A=2 %command%", "A=1 %command%", ["OLD=1 %command%", "A=1 %command%"]],
      [`${D("d=b")} -old`, D("d=n"), [OLD, D("d=n")]], ["-old -x -w 720", TWO, [OLD, TWO]]] as [string, string, string[]][]) {
      eq(await say(theirs, ours, known), still("not_added"), `${l}: ${theirs}: none can be put`);
      const m = launchMerge.merge(theirs, ours, known);
      eq([m.value, m.conflicts.length], [theirs, 1], `${theirs}: to the letter`);
      const p = steam(words, theirs, known);
      await p.apply(ours);
      eq(p.now(), theirs, l);
    }
    const goes = async (theirs: string, ours: string, known: string[]) => { const p = steam(words, theirs, known); await p.apply(ours); return [p.toasts[0].split(" · ")[0], p.now(), p.kept.is]; };
    eq(await goes("-old -w 720", TWO, [OLD, TWO]), [words["toast.launch.applied_partly"], "%command% -w 720 -x", "-old -w 720"], `${l}: one can be put`);
    eq(await goes("-old -mine", W, [OLD, W]), [words["toast.launch.applied"], "%command% -mine -w 1080", "-old -mine"], `${l}: from a priority to another`);
    eq(await goes("-w 720 -mine", W, ["%command% -w 720", W]), [words["toast.launch.applied"], "%command% -mine -w 1080", "-w 720 -mine"], `${l}: with the same option at another value`);
    eq(await goes("-old -w 1080", W, [OLD, W]), [words["toast.launch.applied"], "%command% -w 1080", "-old -w 1080"], `${l}: this one's were there already, and the other's go`);
    eq(await say(`-${SECRET}`, TWO), done("applied", `-${SECRET}`), l);
    eq(await say("", TWO), done("applied", ""), l);
    // with a copy from before, that stays as it is
    const p = steam(words, "-novid", [W]);
    await p.apply(W), await p.apply(W);
    eq([p.toasts.at(-1), p.set.length, p.kept.is], [words["toast.launch.already"], 1, "-novid"], l);
  }
});

await test("the same words in both languages, with nothing to fill in but how many", () => {
  const of = (w: Record<string, string>) => Object.keys(w).filter((k) => k.startsWith("toast.launch.")).sort();
  eq(of(es as any), of(en as any));
  for (const [l, words] of LANGS) for (const k of of(words)) eq((words[k].match(/\{\w+\}/g) || []), /kept/.test(k) ? ["{n}"] : [], `${l}: ${k}`);
  for (const k of of(es as any)) if (!k.includes("kept")) eq(new RegExp(`"${k.replaceAll(".", "\\.")}"`).test(index) || /\.(unclear|unconfirmed|partial|left|restored|back_not_now)$/.test(k), true, `${k} is used`);
});

await test("applied only over what Steam says there is: not said isn't having none, and it's said to be done once Steam has them", async (t = globalThis.setTimeout) => {
  // (what's waited for, without waiting for it)
  globalThis.setTimeout = ((f: () => void, ms = 0) => t(f, Math.min(ms, 20))) as any;
  try {
    for (const [l, words] of LANGS) {
      const p = steam(words, "-novid", [OURS]);
      p.silent(true), await p.apply(OURS);
      eq([p.set, p.kept.is, p.toasts], [[], null, [words["toast.launch.not_now"]]], `${l}: nothing kept as theirs`);
      p.silent(false), p.on((x) => (x === "save_launch_original" ? new Promise(() => {}) : 0)), await p.apply(OURS);
      eq([p.set, p.toasts[1], p.busy.at(-1)], [[], words["common.error"], false], `${l}: the backend doesn't answer`);
      p.on((x) => { if (x === "save_launch_original") p.write("-since"); }), await p.apply(OURS);
      eq([p.set, p.toasts[2], p.now(), p.kept.is], [[], words["toast.launch.not_now"], "-since", null], `${l}: changed meanwhile, and no copy of what's no longer there`);
      p.on(() => 0), await p.apply(OURS), await p.back();
      eq([p.now(), p.toasts.at(-1)], ["-since", words["toast.launch.restored"]], l);
      await p.apply(OURS), p.write("-z"), p.on((x) => { if (x === "save_launch_original") p.write(`${p.now()} -more`); }), await p.apply(OURS);
      eq([p.toasts.at(-1), p.kept.is], [words["toast.launch.not_now"], "-since"], `${l}: the one from before is still good`);
      p.write("-since"), await p.apply(OURS);
      eq([p.toasts.at(-1), p.kept.is], [words["toast.launch.not_now"], "-since"], `${l}: also if it says what there was`);
      const q = steam(words, "-novid", [OURS]);
      q.on((x) => { if (x === "Steam") q.silent(true), q.deaf(true); }), await q.apply(OURS);
      eq([q.kept.is, q.toasts, q.busy], ["-novid", [words["toast.launch.unconfirmed"]], [true, false]], `${l}: Steam says nothing of it`);
    }
  } finally {
    globalThis.setTimeout = t;
  }
});

/** Time that only goes by when it's told: every timer set meanwhile */
async function clocked(f: (pass: (ms: number) => Promise<void>) => Promise<void>) {
  const real = [globalThis.setTimeout, globalThis.clearTimeout] as const;
  let now = 0, n = 0;
  const due = new Map<number, [number, () => void]>(), rest = () => new Promise<void>((r) => setImmediate(r));
  globalThis.setTimeout = ((g: () => void, ms = 0) => (due.set(++n, [now + ms, g]), n)) as any;
  globalThis.clearTimeout = ((x: number) => void due.delete(x)) as any;
  try {
    await f(async (ms) => {
      const end = now + ms;
      for (await rest(); ; await rest()) {
        const next = [...due].filter(([, [at]]) => at <= end).sort((a, b) => a[1][0] - b[1][0])[0];
        if (!next) break;
        due.delete(next[0]), now = next[1][0], next[1][1]();
      }
      now = end;
    });
  } finally {
    [globalThis.setTimeout, globalThis.clearTimeout] = real;
  }
}
/** A panel whose Steam takes what it's asked for, and says it only when it's told to */
async function slow(words: Record<string, string>, pass: (ms: number) => Promise<void>) {
  const p = steam(words, "-novid", [OURS]);
  p.lag(true);
  void p.apply(OURS), await pass(6000);
  eq([p.toasts, p.kept.is, p.set.length, p.seen()], [[words["toast.launch.unconfirmed"]], "-novid", 1, "-novid"]);
  return p;
}

await test("Steam takes over 5 s to show what was applied, and says the old ones, the same as the copy, as they're put back: that isn't having put them back", async () => {
  for (const [l, words] of LANGS) await clocked(async (pass) => {
    const p = await slow(words, pass);
    void p.back(), await pass(6000);
    eq([p.toasts.slice(1), p.kept.is, p.set.length, p.busy.at(-1)], [[words["toast.launch.unconfirmed"]], "-novid", 1, false], `${l}: not known, and the copy's there`);
    p.lag(false); // now it says it
    eq(launchMerge.contains(p.seen(), OURS), true);
    void p.back(), await pass(6000);
    eq([p.toasts.at(-1), p.kept.is, p.now(), p.subs()], [words["toast.launch.restored"], null, "-novid", 1], `${l}: put back once it's known`);
  });
});

await test("shown while it's being put back, or after the panel was closed: gone by from then on, and only the watcher's left listening", async () => {
  for (const [l, words] of LANGS) await clocked(async (pass) => {
    const p = await slow(words, pass);
    void p.back(), await pass(2000), p.lag(false), await pass(6000);
    eq([p.toasts.at(-1), p.kept.is, p.now(), p.set.length, p.subs()], [words["toast.launch.restored"], null, "-novid", 2, 1], `${l}: within its 5 s`);
    const q = await slow(words, pass);
    q.lag(false), await pass(1), q.write("-novid"); // seen, and then the player takes them off by hand
    void q.back(), await pass(6000);
    eq([q.toasts.at(-1), q.kept.is, q.set.length, q.subs()], [words["toast.launch.restored"], null, 1, 1], `${l}: that one is a new reading`);
  });
});

await test("Steam never shows it, or shows something else first: never taken for done, nor asked for twice", async () => {
  for (const [l, words] of LANGS) await clocked(async (pass) => {
    const p = await slow(words, pass), un = words["toast.launch.unconfirmed"];
    void p.apply(OTHER), await pass(6000);
    eq([p.toasts.slice(1), p.set.length], [[un], 1], `${l}: another recommendation isn't put over what's not known`);
    void p.apply(OURS), await pass(6000);
    eq([p.toasts.slice(2), p.set.length, p.kept.is], [[un], 1, "-novid"], `${l}: nor the same again: it's still to be seen`);
    void p.apply(OURS), await pass(1000), p.lag(false), await pass(6000);
    eq([p.toasts.at(-1), p.set.length, p.kept.is, p.subs()], [words["toast.launch.already"], 1, "-novid", 1], `${l}: seen at last: there's nothing left to ask for`);
    // the other way round: put back, not seen, and applied over what was there before
    p.lag(true), void p.back(), await pass(6000);
    void p.apply(OURS), await pass(6000);
    eq([p.toasts.slice(-2), p.kept.is, p.now()], [[un, un], "-novid", "-novid"], `${l}: what's seen as applied is from before`);
    p.lag(false), void p.back(), await pass(6000);
    eq([p.toasts.at(-1), p.kept.is, p.subs()], [words["toast.launch.restored"], null, 1], l);
    // the player's own by hand, and Steam goes from the old ones to those without a word of what was asked for
    const q = await slow(words, pass);
    q.write("-theirs"), q.lag(false);
    for (const f of [q.back, () => q.apply(OURS)]) void f(), await pass(6000);
    eq([q.toasts.slice(1), q.kept.is, q.set.length, q.now()], [[un, un], "-novid", 1, "-theirs"], `${l}: it isn't written over`);
  });
});

await test("each one that listens to Steam hears it in its own time: what one has seen doesn't make true what another still says from before", async () => {
  for (const [l, words] of LANGS) for (const [name, during] of [
    ["the watcher hears of it as Restore waits, and then Restore hears the old ones again", async (p: any, pass: any) => { void p.back(), await pass(1000), p.hears("watcher", p.now()), await pass(1000), p.hears("press", "-novid"); }],
    ["right before Restore looks at what's pending", async (p: any, pass: any) => { p.on((x: string) => { if (x === "launch_original") p.on(() => 0), p.hears("watcher", p.now()); }), void p.back(), await pass(100); }],
    ["before Restore is pressed, that still begins with the old ones", async (p: any, pass: any) => { p.hears("watcher", p.now()), await pass(1000), void p.back(), await pass(100); }],
    ["the old ones over and over", async (p: any, pass: any) => { void p.back(), await pass(100), p.hears("watcher", p.now()); for (let i = 0; i < 4; i++) p.hears("press", "-novid"), await pass(1000); }],
  ] as const) await clocked(async (pass) => {
    const p = await slow(words, pass);
    await during(p, pass), await pass(12000);
    eq([p.toasts.length, p.toasts.includes(words["toast.launch.restored"]), p.kept.is, p.set.length], [2, false, "-novid", 1], `${l}: ${name}`);
    p.lag(false), void p.back(), await pass(6000); // all of them know by now
    eq([p.toasts.at(-1), p.kept.is, p.now(), p.set.length], [words["toast.launch.restored"], null, "-novid", 2], `${l}: ${name}, and then put back`);
  });
});

await test("applied again before it's seen, with the player's own put by hand in between: neither written over nor taken for put back", async () => {
  for (const [l, words] of LANGS) for (const own of ["-novid", "-theirs"]) await clocked(async (pass) => {
    const p = await slow(words, pass), first = p.set[0], said = (x: string) => (p.hears("watcher", x), p.hears("press", x));
    p.write(own);
    void p.apply(OURS), await pass(12000);
    eq([p.set.length, p.now(), p.toasts.at(-1)], [1, own, words["toast.launch.unconfirmed"]], `${l}: ${own}`);
    said(first), said(own), p.lag(false); // each thing in its order
    void p.back(), await pass(12000);
    eq([p.now(), p.set.length, p.kept.is, p.toasts.at(-1)], own === "-novid" ? [own, 1, null, words["toast.launch.restored"]] : [own, 1, "-novid", words["toast.launch.unclear"]], `${l}: ${own}, as Steam has it by now`);
  });
});

await test("the watcher left behind: what the player has changed since isn't written over, though it's what the watcher last heard", async () => {
  for (const [l, words] of LANGS) await clocked(async (pass) => {
    const p = steam(words, "-novid", [OURS]);
    void p.apply(OURS), await pass(100);
    const ours = p.now();
    p.write("-theirs"), p.hears("watcher", ours);
    for (const f of [p.back, () => p.apply(OTHER)]) {
      void f(), await pass(100), p.hears("watcher", ours), await pass(12000);
      eq([p.toasts.at(-1), p.kept.is, p.set.length, p.now()], [words[f === p.back ? "toast.launch.back_not_now" : "toast.launch.not_now"], "-novid", 1, "-theirs"], l);
    }
  });
});

await test("the other way round: put back and not seen, and Apply still hears what was applied before", async () => {
  for (const [l, words] of LANGS) await clocked(async (pass) => {
    const p = steam(words, "-novid", [OURS]);
    void p.apply(OURS), await pass(100);
    const ours = p.now();
    p.lag(true), void p.back(), await pass(6000);
    void p.apply(OURS), await pass(100), p.hears("watcher", "-novid"), await pass(100), p.hears("press", ours), await pass(12000);
    eq([p.toasts.filter((x) => x.startsWith(words["toast.launch.applied"])).length, p.kept.is, p.now()], [1, "-novid", "-novid"], l);
  });
});

await test("the plugin goes with a press halfway: nothing's written after that, and nothing's left listening", async () => {
  const p = steam(es, "-novid", [OURS]);
  p.on((x) => { if (x === "save_launch_original") p.asked.end(); });
  await p.apply(OURS), await new Promise((r) => setTimeout(r, 1));
  eq([p.set, p.subs(), p.now()], [[], 0, "-novid"]);
  eq(/onDismount\(\) \{[^}]*launchAsked\.end\(\);/.test(index), true);
});

await test("buttons kept from before the plugin went, pressed after: nothing's listened for, ordered, written nor said; loaded again, it works as ever", async () => {
  for (const [l, words] of LANGS) {
    const p = steam(words, "-novid", [OURS]), rest = () => new Promise((r) => setTimeout(r, 1));
    await p.apply(OURS);
    const kept = p.at(OURS);
    p.asked.end(), await rest();
    const did = p.did();
    for (let i = 0; i < 3; i++) await kept.doLaunch(), await kept.doRestoreLaunch();
    await Promise.all([kept.doLaunch(), kept.doRestoreLaunch()]), await rest();
    eq([p.did(), p.subs(), p.kept.is], [did, 0, "-novid"], l);
    p.again();
    await p.back(), await rest();
    eq([p.now(), p.kept.is, p.toasts.at(-1), p.subs()], ["-novid", null, words["toast.launch.restored"], 1], `${l}: loaded again, put back`);
    await p.apply(OURS), await kept.doRestoreLaunch(), await rest();
    eq([p.toasts.at(-1)!.startsWith(words["toast.launch.applied"]), p.kept.is, p.subs()], [true, "-novid", 1], `${l}: applied, and the old button still does nothing`);
  }
});

await test("the plugin gone, nobody's listened for in any game, whoever asks; a new one has its own", async () => {
  let regs = 0;
  const on = new Set<unknown>(), reg = (f: (d: any) => void) => (regs++, on.add(f), f({ strLaunchOptions: "-a" }), { unregister: () => void on.delete(f) });
  const old = launchMerge.asking(), next = launchMerge.asking(), rest = () => new Promise((r) => setTimeout(r, 1));
  old.listen(1, reg).stop(), old.end(), await rest();
  eq([regs, on.size, old.ended(), next.ended()], [2, 0, true, false]);
  for (const id of [1, 2, 3]) {
    const s = old.listen(id, reg);
    eq([s.now(), await s.until(() => true, 1), await old.put(id, "-b", s, () => { throw new Error("written"); }, 1)], [null, false, false]);
    s.stop();
  }
  await rest(), eq([regs, on.size], [2, 0]);
  for (const id of [1, 2, 3]) { const s = next.listen(id, reg); eq(s.now(), "-a"); s.stop(); }
  await rest(), eq([regs, on.size], [8, 3]);
});

await test("the buttons are free again once it's over, whether or not the game's loaded again", async () => {
  const p = steam(es, "-novid", [OURS]);
  p.reloads(() => new Promise(() => {}));
  const one = p.at(OURS);
  void one.doLaunch(), await new Promise((r) => setTimeout(r, 5));
  void one.doRestoreLaunch(), await new Promise((r) => setTimeout(r, 5));
  eq([p.set.length, p.toasts, p.busy, p.kept.is], [2, [p.toasts[0], es["toast.launch.restored"]], [true, false, true, false], null]);
});

await test("pressed twice, or with the other button meanwhile: one at a time, written once", async () => {
  const p = steam(es, "-novid", [OURS]);
  await p.apply(OURS);
  const one = p.at(OURS);
  await Promise.all([one.doRestoreLaunch(), one.doRestoreLaunch(), one.doLaunch()]);
  eq([p.set.length, p.toasts.length, means(p.now()), p.kept.is], [2, 2, means("-novid"), null]);
  eq((index.match(/disabled=\{working\} onClick=\{do(Restore)?Launch\}/g) || []).length, 2, "and neither can be pressed");
});

// src/launch.ts by itself: an option and its value, a program and its own options, and each DLL are looked at whole
const DLLS = (x: string) => `WINEDLLOVERRIDES="${x}" %command%`;
/** ours on theirs, what somebody does to it since, and theirs put back */
const trip = (theirs: string, ours: string, since: (x: string) => string = (x) => x, protect: string[] = []) => {
  const m = launchMerge.merge(theirs, ours, [ours], protect), now = since(m.value);
  return [m.value, m.conflicts, launchMerge.restore(now, theirs, [ours], protect)];
};

await test("an option goes with its value: the same value on another one is neither ours nor taken away with it", () => {
  for (const [there, ours, is] of [["-h 1080 -w 720", "-w 1080", false], ["-p 1 -q 1", "-r 1", false], ["-w 1080 -h 720", "-w 1080", true], ["-h 720 -w 1080", "%command% -h 720", true], ["-w 1080", "-w", true], ["-w", "-w 1080", false], ["-x -1", "-x -1", true], ["-x 1", "-x -1", false],
    ["ga -w 1 -- gb -w 2 -- %command%", "ga -w 2 -- %command%", false], ["A=1 A=2 %command%", "A=1 %command%", false], ['A="b c" %command%', "A='b c' %command%", true]] as const) eq(launchMerge.contains(there, ours), is, `${there} | ${ours}`);
  eq(trip("-h 1080 -novid", "%command% -w 1080"), ["%command% -h 1080 -novid -w 1080", [], "-h 1080 -novid"]);
  eq(trip("-p 1 -q 1", "-r 1"), ["%command% -p 1 -q 1 -r 1", [], "-p 1 -q 1"]);
  eq(trip("-x -1", "-z -1"), ["%command% -x -1 -z -1", [], "-x -1"], "a negative number is a value");
  eq(trip('-name "a b"  -x', "-w 1080"), ['%command% -name "a b" -x -w 1080', [], '-name "a b"  -x'], "as it was written");
  eq(trip("-r 1 -a -r 1", "-r 1"), ["-r 1 -a -r 1", [], "-r 1 -a -r 1"], "repeated by the player");
  eq(trip("-w 720 -a", "-w 1080"), ["-w 720 -a", ["-w"], "-w 720 -a"], "theirs with another value wins");
});

await test("what's added or changed since stays, with its value, though it's like ours", () => {
  eq(trip("-novid", "-w 1080", (x) => `${x} -late 1080`)[2], "%command% -novid -late 1080");
  eq(trip("-novid", "-w 1080", (x) => x.replace("-w 1080", "-w 900"))[2], "%command% -novid -w 900");
  eq(trip("-w 1080 -a", "-w 1080", (x) => x.replace("-w 1080", "-w 900"))[2], "%command% -w 900 -a", "the player's own, changed: not back beside it");
  eq(trip("-w 1080", "-w 1080", (x) => `${x} -w 900`)[2], "%command% -w 1080 -w 900", "both are there");
  eq(trip("-novid", "-w 1080", (x) => `${x} -w 1080`)[2], "%command% -novid -w 1080 -w 1080", "twice: whose is each can't be told");
  eq(trip("-novid", "-w 1080", (x) => x, ["-w"])[2], "%command% -novid -w 1080", "Power Control's");
});

await test("WINEDLLOVERRIDES, DLL by DLL: the player's come back though they're the same as ours, and a later change isn't overwritten", () => {
  const back = (theirs: string, ours: string, since?: (x: string) => string) => trip(DLLS(theirs), DLLS(ours), since)[2];
  for (const theirs of ["made=n;dxgi=n,b", "dxgi=n,b;made=n", "made,dxgi=n", "made=n", "MADE.dll=N;dxgi=b"]) eq(back(theirs, "made=n"), DLLS(theirs), theirs);
  eq(trip(DLLS("a,b=n"), DLLS("b=n;c=n")).slice(0, 2), [DLLS("a,b=n;c=n"), []], "only what's missing is added");
  eq(trip(DLLS("made=b"), DLLS("made=n")), [DLLS("made=b"), ["WINEDLLOVERRIDES"], DLLS("made=b")]);
  eq(back("made=n;dxgi=n", "made=n", (x) => x.replace("made=n", "made=b")), DLLS("made=b;dxgi=n"), "changed since");
  eq(back("dxgi=n", "made=n", (x) => x.replace("dxgi=n", "dxgi=b")), DLLS("dxgi=b"));
  eq(back("dxgi=n", "made=n", (x) => x.replace("made=n", "made=n;late=n")), DLLS("dxgi=n;late=n"), "added since");
  eq(trip("WINEDLLOVERRIDES='a=n' %command%", DLLS("made=n")), ["WINEDLLOVERRIDES='a=n;made=n' %command%", [], "WINEDLLOVERRIDES='a=n' %command%"], "its quotes");
});

await test("what another plugin says is its own stays, in whatever order it says it, and SweetSpot's goes though a word of it is the same", () => {
  const back = (now: string, ours: string, protect: string[]) => launchMerge.restore(now, "", [ours], protect);
  eq(back("UP=1 MADE=1 upwrap %command%", "MADE=1 %command%", ["UP=1", "upwrap", "MADE=1"]), "UP=1 MADE=1 upwrap %command%", "a variable after a program");
  eq(back('OPT="a b" MADE=1 %command%', 'OPT="a b" MADE=1 %command%', ["-x", "OPT=a b"]), 'OPT="a b" %command%', "with spaces");
  eq(back(DLLS("dxgi=n,b;made=n"), DLLS("dxgi=n,b;made=n"), ["upwrap", "WINEDLLOVERRIDES=dxgi=n,b"]), DLLS("dxgi=n,b"), "a DLL");
  eq(back("%command% -late 5 -w 1080", "-late 5 -w 1080", ["-late 5"]), "%command% -late 5", "an option and its value in one");
  eq(back("gs -w 1 -- pw -f -- %command%", "gs -w 1 -- %command%", ["pw", "-f", "--"]), "pw -f -- %command%");
  eq(back("%command% -w 1080 -late 1080", "-w 1080", ["-late", "1080"]), "%command% -late 1080");
});

await test("where it can't be told what's what, nothing's touched and it's said that ours isn't set", () => {
  for (const x of ['sh -c "a %command%"', "%command% -a; b", "a | b %command%", "%command% -a && b", "X=$(cat f) %command%", "A=a\\ b %command%", '%command% -name "a']) eq(trip(x, "-w 1080"), [x, ["-w"], x], x);
  eq(trip("+set a 1", "+set b 2"), ["+set a 1", ["+set"], "+set a 1"], "it may be the same option twice, or two");
  eq(trip("/h 1080 /w 720", "/w 1080"), ["/h 1080 /w 720", ["/w 1080"], "/h 1080 /w 720"], "which value goes with which isn't known");
  eq([launchMerge.contains("/h 1080 /w 720", "/w 1080"), launchMerge.contains("-w 1080 map", "-w 1080")], [false, true]);
  for (const [x, ours, says] of [["wa 60 %command%", "wa 30 %command%", "wa"], ["env A=1 wb %command%", "env B=1 %command%", "env"]]) eq(trip(x, ours), [x, [says], x], "a program with what's given to it");
  eq(trip("ga -w 1 %command%", "gb %command%"), ["gb ga -w 1 %command%", [], "ga -w 1 %command%"], "its options have no end: ours doesn't go among them");
});

await test("edited since into something only a shell can read: it's left as it is, letter by letter, with nothing taken away or put in", () => {
  const ours = "%command% -w 1080";
  for (const x of ['%command% -w 1080 -title "texto', "%command%  -w 1080 -title 'texto", "%command% -w 1080; b", "%command% -w 1080 | b", "%command% -w 1080 && b", "X=$(cat f) %command% -w 1080", "X=`cat f` %command% -w 1080", "%command% -w 1080 -d a\\ b", 'sh -c "%command% -w 1080"'])
    for (const theirs of ["-h 720", "", "-w 1080"]) eq([launchMerge.restore(x, theirs, [ours]), launchMerge.restore(x, theirs, [ours], ["-w"])], [x, x], `${x} | ${theirs}`);
  eq(launchMerge.restore('%command% -w 1080 -title "texto"', "-h 720", [ours]), '%command% -h 720 -title "texto"', "closed, it's read as ever");
});

// (only ever looked at as text: nothing here runs any of them)
const SHELL = ["-x;echo ok", "-x;", "-x&&echo ok", "-x&echo ok", "-x &", "-x ||echo", "-x||echo ok", "-x |cat", "-x|cat", "-x>log", "-x >>log", "-x 2>log", "-x<in", "-x\necho ok", "-x\r\necho ok", "-x\n", "-x # note", "#note", "-x\t#note",
  "-x (echo)", "-x(1)", "-x\\", "-x\\|y", "-x\\&y", "-x\\ y", "-x\u00a0y", "-x\u2028y", "-x ${A:-a b}", '-x "${A:-"a b"}"', "-x %command%", "-x %command%;echo", "-x `a`", "-x $(a)", "-x 'a", '-x "a', "-x 'a'|cat", '-x "a";echo'];
const LITERAL = ['WINEDLLOVERRIDES="dxgi=n,b;d3d11=n" %command%', "WINEDLLOVERRIDES='dxgi=n;b=n' %command% -x", 'A="a & b | c > d # e (f)" %command%', "A='(a) && b;' wx %command%", "%command% -t 'x;y' -u a#b", "A=${HOME}/x %command%", '%command% -m "a\nb"',
  "%command% -p C:\\a\\b.cfg", "%command% -x=!a -y [1] ~/z *.cfg $A", "-x '#1' \"#2\""];

await test("what only a shell can tell apart, stuck to a word too: nothing goes in nor out, it isn't taken for there already nor for the same; in quotes it's only text", () => {
  const ours = "B=2 %command% -novid", known = [ours, "%command% -x"];
  for (const x of ["! %command%", "{ %command% }", ...SHELL.map((b) => `%command% ${b}`), ...SHELL.filter((b) => !b.includes("%command%")), ...SHELL.map((b) => `B=2 %command% -novid ${b}`)]) {
    const m = launchMerge.merge(x, ours, known);
    eq([m.value, m.unreadable, m.conflicts.length > 0], [x, true, true], x);
    for (const theirs of ["", "-novid", x]) eq([launchMerge.restore(x, theirs, known), launchMerge.wanted(x, theirs, known, [])], [x, null], `${x} | ${theirs}`);
    eq([launchMerge.wanted("", x, known, []), launchMerge.wanted("-novid", x, known, [])], [null, null], `${x}: as the copy`);
    eq([launchMerge.contains(x, ours), launchMerge.alike(x, ` ${x}`), launchMerge.alike(x, x)], [false, false, true], x);
  }
  eq(launchMerge.alike("-a\n-b", "-a -b"), false);
  for (const x of LITERAL) {
    const m = launchMerge.merge(x, ours, known);
    eq([m.unreadable, m.conflicts, launchMerge.contains(m.value, ours), launchMerge.wanted(m.value, x, [ours], [])], [undefined, [], true, x], x);
  }
});

await test("the same from the panel: Apply and Restore write nothing, keep the copy there was and make none, and never say it's done", async () => {
  const ours = "B=2 %command% -novid";
  for (const [l, words] of LANGS) for (const b of SHELL) {
    const x = `B=2 %command% ${b}`, p = steam(words, x, [ours]);
    await p.apply(ours);
    eq([p.set, p.now(), p.kept.is, p.toasts, p.asks.includes("save_launch_original")], [[], x, null, [words["toast.launch.not_added"]], false], `${l}: ${x}`);
    for (const [now, copy] of [[x, ""], [x, x], ["", x]]) {
      const q = steam(words, now, [ours]);
      q.kept.is = copy;
      await q.back();
      eq([q.set, q.now(), q.kept.is, q.toasts, q.asks.includes("drop_launch_original")], [[], now, copy, [words["toast.launch.unclear"]], false], `${l}: ${now} | ${copy}`);
    }
  }
  // what Steam says once it's written: the same words on two lines aren't the same
  eq(await press({ now: "%command% -a -b -w 1080", text: "-a -b", as: () => "%command% -a\n-b" }), ["unconfirmed", "written", "-a -b"]);
  // and what's recommended, if it's only for a shell: it couldn't be taken away afterwards
  for (const b of SHELL) { const p = steam(es, "-novid", [`%command% ${b}`]); await p.apply(`%command% ${b}`); eq([p.set, p.kept.is, p.toasts], [[], null, [es["toast.launch.not_added"]]], b); }
});

await test("a program counts where it's run, not where its name is given to another one", () => {
  const G = "gamescope %command%", W = "gamescope -w 1 -- %command%";
  for (const [x, ours, is] of [["env -u gamescope %command%", G, false], ["env -u gamescope -- wb %command%", G, false], ["wa -x gamescope -w 1 -- %command%", W, false],
    ["gamescope %command%", G, true], ["gamescope -w 1 -- wb %command%", G, true], ["env A=1 gamescope %command%", G, true], ["env -u B -- gamescope %command%", G, true], ["wb gamescope -w 1 -- %command%", W, true]] as const) {
    eq(launchMerge.contains(x, ours), is, `${x} | ${ours}`);
    eq(trip(x, ours), [x, is ? [] : ["gamescope"], x], `${x} | ${ours}: neither run twice nor taken away`);
  }
  eq(trip("env -u B %command%", G), ["gamescope env -u B %command%", [], "env -u B %command%"]);
});

await test("one of ours that's in both priorities doesn't stop the other one that's repeated", () => {
  const one = "%command% +set a 1 +set b 2", two = "%command% +set a 2 +set b 2", m = launchMerge.merge(one, two, [one, two]);
  eq([launchMerge.contains(m.value, two), launchMerge.contains(m.value, "+set a 1"), m.conflicts, launchMerge.restore(m.value, "-x", [one, two])], [true, false, [], "-x"]);
});

await test("any options, and any two of ours one after the other: put back they're the player's, in their order; nothing of anybody else's goes, and doing it twice is the same", () => {
  let seed = 7;
  const rnd = (n: number) => (seed = (seed * 1103515245 + 12345) & 0x7fffffff, (seed >> 8) % n), pick = <T,>(a: T[]) => a[rnd(a.length)];
  const whole = (x: string) => (x.includes("%command%") ? x : `%command% ${x}`);
  const some = (n: number, f: () => string) => Array.from({ length: rnd(n) }, f);
  const line = (dlls: number) => [...some(3, () => pick(["A=1", "A=2", 'B="q r"'])), ...some(dlls, () => `WINEDLLOVERRIDES="${pick(["d=n", "d=n;e=b", "d,f=n", "e=b"])}"`), ...some(3, () => pick(["wa", "wb", "gs -w 1 --", "gs -w 2 --"])),
    "%command%", ...some(2, () => "map"), ...some(4, () => pick(["-w", "-h", "-novid", "+s"]) + pick(["", " 1", " 1080", " -1", ' "a b"']))].join(" ");
  for (let i = 0; i < 6000; i++) {
    const theirs = line(3), one = line(2), two = line(2), known = [one, two], at = `${theirs} | ${one} | ${two}`;
    const a = launchMerge.merge(theirs, one, known), b = launchMerge.merge(a.value, two, known);
    for (const [m, ours] of [[a, one], [b, two]] as const) eq([launchMerge.merge(m.value, ours, known).value, !m.conflicts.length], [m.value, launchMerge.contains(m.value, ours)], at);
    const its = ["LATE=1", "A=1", "pw", "-late", "1080"].sort(() => rnd(3) - 1), held = launchMerge.restore(`LATE=1 A=1 ${whole(b.value).replace("%command%", "pw %command%")} -late 1080`, theirs, known, its);
    eq(launchMerge.contains(held, "LATE=1 pw %command% -late 1080") && / A=1 /.test(held), true, `${at} | ${its} | ${held}`);
    for (const x of [a.value, b.value]) {
      const back = launchMerge.restore(x, theirs, known);
      eq([means(back), launchMerge.restore(back, theirs, known)], [means(theirs), back], at);
      eq(means(launchMerge.restore(`${x} -late 1080`, theirs, known)), means(`${theirs} -late 1080`), at);
      eq(launchMerge.contains(launchMerge.restore(`LATE=1 ${whole(x)} -w 2`, theirs, known), "LATE=1 %command% -w 2"), true, at);
    }
  }
});

console.log(`${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
