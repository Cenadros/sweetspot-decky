// Picking a priority and waiting for its answer, as the panel does it (src/attempts.ts), with a clock of the test's own: nothing here waits for real.
// reload, applyGame, doPickGoal, doFpsTarget, doLowerNow, doFpsCap, doOptimize, and Optimize's button and its tab's mark, are src/index.tsx's, compiled on the spot as it's written there; the looks, the loads and the summary are the panel's own modules.
// Made-up games. Run: node --experimental-strip-types tests/frontend/attempts.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { attempts, LATE_MS } from "../../src/attempts.ts";
import { firstScreen, ofThis } from "../../src/firstscreen.ts";
import { applyFpsCap } from "../../src/fpscap.ts";
import { loadGame, perGame } from "../../src/loads.ts";
import { lowerTo } from "../../src/lower.ts";
import { another, looks } from "../../src/looks.ts";
import * as O from "../../src/optimize.ts";
import { ordersOn } from "../../src/orders.ts";
import { en } from "../../src/i18n/en.ts";
import { es } from "../../src/i18n/es.ts";

const ts = createRequire(realpathSync(new URL("../../node_modules/@decky/rollup/package.json", import.meta.url)))("typescript");
let passed = 0, failed = 0;
async function test(name: string, f: () => Promise<void> | void) {
  try { await f(); passed++; console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n${(e as Error).stack}`); }
}
function eq(a: unknown, b: unknown, msg = "") {
  if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${msg}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`);
}
const index = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
function piece(from: string, to: string) {
  const i = index.indexOf(from), j = index.indexOf(to, i);
  if (i < 0 || j < 0 || index.indexOf(from, i + 1) >= 0) throw new Error(`not found, or twice: ${from}`);
  return index.slice(i, j);
}
const compiled = (code: string): string => ts.transpileModule(code, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None } }).outputText;
const BEGINS = compiled(piece("  /** Whether something pressed on this drawing", "  const doFpsCap = async"));
const PICK = compiled(piece("  const doPickGoal = async", "  // \"Lower to N FPS\" from a card"));
const LOAD = compiled(piece("  const reload = (id: number", "  const reloadRef = useRef(") + piece("  const applyGame = ", "  const infoRef = useRef("));
const LOWER = compiled(piece("  const doFpsCap = async", "  // Optimize: graphics (now") + piece("  const doLowerNow = ", "  // After a restore the FPS limit"));
const BUTTON = ts.transpileModule([
  piece("  const still = (goal: PresetKey", "  // mine: what's written becomes"), piece("  const doOptimize = ", "  const doPickGoal = async"), piece("  const evStale = ", "  const stateChip: "),
  piece("  const tabMarks: ", "    // only a regression for"), "};",
  `const card = <>${piece("          {(ev ? !!optimizeLabel(ev) : !optimizedNow) && (", "          {info.can_apply_graphics && pr && !pr.captured_at && (")}</>;`,
].join("\n"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" } }).outputText;
const caps = readFileSync(new URL("../../src/caps.tsx", import.meta.url), "utf8"), from = caps.indexOf("const PARTS: Part[]"), to = caps.indexOf("function word(");
if (from < 0 || to < from) throw new Error("caps.tsx has moved");
const CAPS = compiled(caps.slice(from, to).replace(/^export /gm, ""));
/** The panel's own lines that ask the backend: what they send, or null */
const ASK = new Function("pdcLoaded", "appid", "info", "evStale", "tries", "panelToSend", "panelState", "obs", "epoch", "attempt", "setTimeout",
  `let sent = null; const setPanelToSend = (x) => { sent = x; };\n${compiled(piece("  const quiet = ", "  return (\n    <div className=\"aa-root\">"))}\nreturn sent;`) as (...a: any[]) => any;
const REAL = JSON.parse(readFileSync(new URL("./fixtures/first_screen.json", import.meta.url), "utf8")).meets;

const PRESETS = ["bateria", "equilibrado", "calidad"];
const settle = async () => { for (let i = 0; i < 40; i++) await Promise.resolve(); };
/** Which game the panel is on: src/index.tsx's own line. (steam: what Steam shows; appidRef: what the panel draws, null for the list) */
const VIEW = compiled(piece("  const currentAppId = ", "\n"));
type Held<T> = { of: string; ok: (x: T) => void; no: () => void };

/** The panel on a game: answers are held until the test lets them go, and time passes when it says so */
function panel() {
  let now = 0, id = 0;
  const timers = new Map<number, [number, () => void]>();
  const clock = { set: (f: () => void, ms: number) => (timers.set(++id, [now + ms, f]), id), clear: (h: number) => void timers.delete(h) };
  const pass = async (ms: number) => {
    for (const end = now + ms; ;) {
      const next = [...timers].filter(([, [at]]) => at <= end).sort((a, b) => a[1][0] - b[1][0])[0];
      if (!next) { now = end; break; }
      now = next[1][0];
      timers.delete(next[0]);
      next[1][1]();
      await settle();
    }
    await settle();
  };
  const saves: Held<unknown>[] = [], asked: Held<any>[] = [], gets: Held<any>[] = [], toasts: string[] = [], told: string[] = [];
  const kept: Record<number, string> = { 1: "equilibrado", 2: "equilibrado" };
  const s = { steam: 1, appid: 1, whose: "A", idx: 1, picked: false, ev: null as any, sent: -1, target: 60, draft: undefined as number | null | undefined, busy: false, waiting: false, unloaded: false };
  Object.assign(globalThis, { setTimeout: clock.set, clearTimeout: clock.clear }); // (the modules' own waits go by it too)
  const answer = (appid: number, goal: string, target = 60) => { const e = structuredClone(REAL); return { ...e, goal, whose: appid === 1 ? "A" : "B", perf: { ...e.perf, target } }; };
  let again = false, drawing = false, together = false;
  const tries = attempts(() => { again = true; if (!drawing) draw(); }, clock);
  const once = O.once(), did: string[] = [];
  const send = looks(), loads = perGame();
  const onView = () => [s.appid, s.whose, PRESETS[s.idx], s.target, s.draft].join("|");
  const unloaded = () => s.unloaded;
  const stale = () => !!s.ev && (s.draft !== undefined || unloaded() || !ofThis(s.ev, s.whose, PRESETS[s.idx], s.target)); // (evStale: with no answer at all there's no summary)
  const screen = () => firstScreen({ ev: unloaded() ? null : s.ev, whose: s.whose, goal: PRESETS[s.idx], fps: s.target, saving: s.draft !== undefined, live: null, button: null, only: "", lower: null, copies: false, running: false, working: s.busy || once.busy(s.appid),
    late: stale() && tries.late(onView()), dec: String }).why.at(-1)!.key;
  /** Several changes at once, as React does them: drawn when all are in */
  const batch = (f: () => void) => { together = true; try { f(); } finally { together = false; } draw(); };
  function draw() { // what Content does after each change: src/index.tsx, "unanswered" and "panelToSend"
    if (together) return;
    drawing = true;
    do {
      again = false;
      const x = screen();
      if (told.at(-1) !== x) told.push(x); // all that's been on screen, not only what's left
      tries.see(stale() ? onView() : null);
      if ((!s.waiting || stale()) && !tries.saving() && s.sent !== tries.now()) {
        const n = (s.sent = tries.now()), of = s.appid;
        void send({ appid: of, whose: s.whose }, async () => true, () => new Promise<any>((ok, no) => asked.push({ of: PRESETS[s.idx], ok, no: () => no(new Error("made up")) })), {
          current: () => onGame(), shown: () => s.whose, saved: () => {}, again: async () => true, ev: (e) => { if (tries.is(n)) { s.ev = e; draw(); } } });
      }
    } while (again);
    drawing = false;
    view = render();
  }
  const order = (_a: number, _w: string | null, _n: string, args: unknown[]) => new Promise<any>((ok, no) => saves.push({ of: String(args[0]), ok: (out) => ok({ done: true, out }), no: () => no(new Error("made up")) }));
  const fps = { timer: { current: undefined }, seq: { current: 0 }, hold: { current: 0 }, kept: { current: 0 } };
  const setInfo = (x: any) => { // (60: the priority's own target)
    const i = typeof x === "function" ? x({ whose: s.whose, fps_target: s.target, unloaded: s.unloaded }) : x;
    if (i.fps_target !== undefined) s.target = i.fps_target ?? 60;
    s.unloaded = !!i.unloaded;
    draw();
  };
  const dropFpsDraft = () => { clock.clear(fps.timer.current as any); fps.seq.current++; s.draft = undefined; };
  const nothing = () => {};
  // What each drawing leaves in the handlers and in the loads they begin: what they read of the state (userPicked, presetIdx, info, appid) is that drawing's for ever
  const names = { tries, PRESETS, GOALS: PRESETS, ordersOn, order, another, loads, reloadPdc: nothing, forgetOutcome: nothing, setDynamic: nothing, setDetails: nothing, setCustomTools: nothing, setLaunchSaved: nothing,
    strayed: { came: nothing }, panelSent: { current: "" }, dropFpsDraft, setInfo, t: (k: string) => k, setTimeout: clock.set, clearTimeout: clock.clear, fpsTimer: fps.timer, fpsSeq: fps.seq, fpsHold: fps.hold, fpsKept: fps.kept,
    onScreen: { get appid() { return s.appid; }, get whose() { return s.whose; } }, currentAppId: () => onGame(), shownWhose: { get current() { return s.whose; }, set current(w: string) { s.whose = w; } },
    setUserPicked: (x: boolean) => { s.picked = x; }, setPresetIdx: (i: number) => { s.idx = i; }, setEv: (e: any) => { s.ev = e; }, setFpsDraft: (x: any) => { s.draft = x; draw(); },
    forgetGame: () => { s.picked = false; tries.game(); }, sayRefused: () => toasts.push("refused"), toaster: { toast: () => toasts.push("error") },
    loadGame: (l: any, f: any, c: any, i: number, fresh: boolean, apply: (x: any) => void) => loadGame(l, { ...f, late: undefined }, c, i, fresh, (x) => batch(() => apply(x))),
    steady: (f: () => unknown) => f(), pause: nothing, orUnsteady: () => (e: unknown) => { throw e; }, setUnsteady: nothing, Unsteady: class {},
    getGame: (a: number) => new Promise((ok, no) => gets.push({ of: String(a), ok: (g) => ok({ whose: a === 1 ? "A" : "B", fps_target: g.target, ...g }), no: () => no(new Error("made up")) })),
    getAppDetails: async () => null, listCustomTools: async () => [], hasLaunchOriginal: async () => false };
  const content = new Function(...Object.keys(names), "presetIdx", "userPicked", "info", "appid", `${LOAD}${BEGINS}${PICK}; return { reload, doPickGoal, doFpsTarget };`);
  const render = () => content(...Object.values(names), s.idx, s.picked, { whose: s.whose }, s.appid) as { reload: (id: number, fresh?: boolean) => Promise<unknown>; doPickGoal: (k: string) => Promise<void>; doFpsTarget: (n: number) => void };
  const onGame = new Function("steamAppId", "appidRef", `${VIEW}; return currentAppId;`)(() => s.steam, { get current() { return s.appid; } }) as () => number | null;
  let view = render();
  const reload = (a: number, fresh = false) => view.reload(a, fresh);
  const pick = async (goal: string) => {
    const done = view.doPickGoal(goal);
    draw();
    await settle();
    return done as Promise<void>;
  };
  const wait = (ms: number) => new Promise<void>((ok) => void clock.set(ok, ms));
  /** "Lower to N FPS", all it applies made up, on a game that's open and has an Auto-TDP. ms: how long each order takes; seen: when the watts and the limit
   * are read in place (8 s are waited for each) */
  const lower = (n: number, o: { ms: number; seen: number; kept?: boolean }) => lowerer(o)(n);
  /** The button as it's drawn now: it can be pressed later */
  const lowerer = (o: { ms: number; seen: number; kept?: boolean }) => {
    let at = now, asks = 0;
    const id = s.appid, whose = s.whose, there = () => now - at > o.seen;
    const said = async (_a: number, _w: string | null, name: string) => (did.push(name), await wait(o.ms), { done: true, out: o.kept !== false || name !== "set_fps_target" });
    const env: Record<string, unknown> = { oneAtATime: once, ordersOn, order: said, info: { whose, running: true }, appid: id, fpsTimer: fps.timer, fpsSeq: fps.seq, fpsHold: fps.hold, fpsKept: fps.kept, tries, preset: PRESETS[s.idx], lowerTo, O, reload, applyFpsCap,
      onScreen: { get appid() { return s.appid; }, get whose() { return s.whose; }, get preset() { return PRESETS[s.idx]; } },
      currentAppId: () => onGame(), setFpsDraft: (x: any) => { s.draft = x; draw(); }, setBusy: (x: boolean) => { s.busy = x; draw(); },
      pdc: { own: true, auto: true, watts: 15 }, power: { known: true, mine: true }, liveLimit: () => null, capOk: true, autoNow: null, autoTarget: (_p: unknown, f: number) => f,
      powerDeps: () => ({ write: async () => (did.push("watts"), await wait(o.ms), true), read: async () => (there() ? { watts: 15, fps: asks } : { watts: 15, fps: 60, waiting: true }), sleep: wait }),
      gameStatus: async () => ({ eval: { config: { fps_limit: there() ? { current: asks, applied: true } : { current: 60, applied: true, wait: "confirm" } } } }),
      sayRefused: () => toasts.push("refused"), sayResult: () => toasts.push("failed part"), appName: String, toaster: { toast: () => toasts.push("error") }, t: (k: string) => k };
    const doLowerNow = new Function(...Object.keys(env), `${BEGINS}${LOWER}; return doLowerNow;`)(...Object.values(env));
    return async (n: number, card = false) => {
      at = now, asks = n;
      void doLowerNow(n, card);
      draw();
      await settle();
    };
  };
  /** Optimize's button as it's drawn now, with what's worked out here when there's no evaluation (left: what would be left to change), and what pressing it asks for */
  const button = (lang: "es" | "en" = "en", left = 1, at: { open: boolean; apps?: unknown; queued?: string; says?: Record<string, unknown>; as?: (name: string) => void } = { open: false }) => {
    const words = (lang === "es" ? es : en) as Record<string, string>, orders: string[] = [], said_: string[] = [], held: ((x: unknown) => void)[] = [];
    const t = (k: string, v: Record<string, unknown> = {}) => (words[k] ?? `no ${k}`).replace(/\{(\w+)\}/g, (_, x) => String(v[x]));
    const h = (type: any, props: any, ...kids: any[]) => ({ type, props: props ?? {}, kids });
    const optimizeLabel = new Function("t", "tx", `${CAPS}; return optimizeLabel;`)(t, String);
    const said = async (_a: number, _w: string | null, name: string, args: unknown[]) => { orders.push(`${name} ${args[0] ?? ""}`.trim()); at.as?.(name); if (name === "set_game_goal") await new Promise((ok) => held.push(ok)); return { done: true, out: at.says?.[name] ?? (name === "graphics_as_asked" || name === "apply_graphics" ? { ok: true } : true) }; };
    const env: Record<string, unknown> = { h, Fragment: "all", t, optimizeLabel, O, oneAtATime: once, ordersOn, order: said, tries, ofThis, firstScreen, DialogButton: "button", unanswered: { current: null },
      info: { whose: s.whose, can_apply_graphics: true, running: at.open, proposals: null, gfx_pending: at.queued ?? null }, Router: { get RunningApps() { if (at.apps === "throws") throw new Error("made up"); return at.apps; } }, appid: s.appid, preset: PRESETS[s.idx], recFps: s.target, recTdp: 15, fpsDraft: s.draft, unloaded: unloaded(), ev: s.ev,
      working: s.busy || once.busy(s.appid), busy: s.busy, optimizedNow: left === 0, nTodo: left, nChanged: left, tdpTodo: left > 0, capTodo: false, capOk: true, useAuto: false, improve: false, gState: "rows", gTodo: [], gfxQueued: false, gManualOnly: false,
      power: { rec: 15, todo: true }, powerOrder: () => ({ watts: 15, fps: null }), autoTarget: () => null,
      powerDeps: () => ({ write: async (_i: number, w: number) => (orders.push(`watts ${w}`), true), read: async () => ({ watts: 15, fps: null }), sleep: async () => {} }), doFpsCap: async (n: number) => (orders.push(`limit ${n}`), "confirmed"),
      orElse: async (x: Promise<unknown>) => x, onScreen: { get appid() { return s.appid; }, get whose() { return s.whose; }, get preset() { return PRESETS[s.idx]; }, get fps() { return s.target; }, get draft() { return s.draft !== undefined; } },
      currentAppId: () => onGame(), sayRefused: () => toasts.push("refused"), sayResult: (rs: any[]) => { said_.push(...rs.filter((r) => r.part === "graphics").map((r) => [r.state, r.when ?? r.reason].filter(Boolean).join(":"))); }, appName: String, setBusy: (x: boolean) => { s.busy = x; draw(); }, setTdpDraft: nothing, reload: async () => {}, toaster: { toast: () => toasts.push("error") } };
    const { card, mark, doOptimize } = new Function(...Object.keys(env), `${BEGINS}${BUTTON}; return { card, mark: tabMarks.perfil, doOptimize };`)(...Object.values(env));
    const all = (n: any, out: any[] = []): any[] => (Array.isArray(n) ? n.forEach((x) => all(x, out)) : n && typeof n === "object" && (out.push(n), all(n.kids, out)), out);
    const nodes = all(card), b = nodes.find((n) => n.type === "button"), text = (n: any) => n?.kids.flat().filter((x: any) => typeof x === "string").join("");
    return { shown: b ? text(b) : null, on: !!b && !b.props.disabled, note: text(nodes.find((n) => n.props.className === "aa-status")), mark, orders, said: said_,
      /** (called as it is, whether it's disabled or not: the order has to stop by itself) */
      press: async () => { void (b?.props.onClick ?? doOptimize)(); await settle(); }, goalKept: async () => { held.shift()?.(true); await settle(); } };
  };
  /** Till it has applied it all, and the game's data are being loaded again */
  const applied = async () => {
    for (let i = 0; i < 400 && s.busy; i++) await pass(100);
    if (s.busy) throw new Error("it never ended");
  };
  const comes = async (a: number, waiting = false) => {
    s.steam = a;
    Object.assign(s, { appid: a, whose: undefined, picked: false, idx: 1, ev: null, target: 60, draft: undefined, waiting, unloaded: false });
    fps.seq.current++;
    clock.clear(fps.timer.current as any);
    tries.game();
    void reload(a, true);
    draw();
    await settle();
  };
  return {
    /** Optimize can be pressed */
    ready: () => !s.busy && !once.busy(s.appid) && s.draft === undefined && !unloaded(),
    goal: () => PRESETS[s.idx],
    shown: () => (s.draft !== undefined ? s.draft : s.target),
    lower, applied, did, button, draw, time: () => now,
    /** The second game as Content comes to it: nothing of it is there till its data are loaded. waiting: it's closed and has graphics to be applied, so it isn't asked about */
    comes: (waiting = false) => comes(2, waiting),
    /** And back to the first one */
    back: () => comes(1),
    settle, s, saves, asked, gets, toasts, told, kept, tries, pass, answer, screen, timers, reload,
    /** The slider moves */
    slide: (n: number) => { view.doFpsTarget(n); draw(); return settle(); },
    pick: (g: string) => { void pick(g); return settle(); },
    /** The shortcut opens another game by now, and the panel has its data */
    changesHands: async () => { Object.assign(s, { whose: "B", ev: answer(2, "equilibrado") }); draw(); await settle(); },
    /** The controls as they're drawn now, to be used later */
    drawn: () => {
      const v = view, low = lowerer(SLOW), used = (f: () => unknown) => async () => { void f(); draw(); await settle(); };
      return { lower: () => low(40), card: () => low(40, true), pick: used(() => v.doPickGoal("calidad")), slide: used(() => v.doFpsTarget(40)) };
    },
    save: async (i: number, x: unknown) => { saves[i].ok(x); await settle(); },
    say: async (i: number, e: any) => { asked[i].ok(e); await settle(); },
    load: async (i: number, appid: number, goal: string, target = 60) => { gets[i].ok({ goal, target, eval: answer(appid, goal, target) }); await settle(); },
    /** Steam shows the second game; the panel, once it notices */
    other: async () => { s.steam = 2; },
    noticed: async () => {
      Object.assign(s, { appid: 2, whose: "B", picked: false, idx: 1, ev: answer(2, "equilibrado"), target: 60, draft: undefined, unloaded: false });
      fps.seq.current++;
      clock.clear(fps.timer.current as any);
      tries.game();
      draw();
      await settle();
    },
    /** Steam shows no game (this one was closed, back at Home): the panel stays on it. list: it was opened again there, and shows the list */
    home: async (list = false) => { Object.assign(s, { steam: null }, list ? { appid: null } : {}); },
    /** The game's own data, whichever game it is by now (whose) */
    loadAs: async (i: number, whose: string, goal: string, target: number) => { gets[i].ok({ goal, target, whose, eval: { ...answer(1, goal, target), whose } }); await settle(); },
    start: async () => { draw(); await settle(); asked[0].ok(answer(1, "equilibrado")); await settle(); },
  };
}
const HOLDS = "fs.why.meets", WAITING = "fs.why.checking", LATE = "fs.why.failed";

await test("A → B → A in under 15 s: B's time isn't A's, and neither is what was answered for the first A", async () => {
  const p = panel();
  await p.start();
  await p.pick("bateria"); // (what's on screen is of a third one: neither has an answer yet)
  await p.save(0, true);
  await p.pass(9000);
  await p.pick("calidad");
  await p.save(1, true);
  await p.pass(9000);
  await p.pick("bateria");
  await p.save(2, true);
  const early = p.asked.length - 1;
  await p.pass(LATE_MS - 1);
  eq([p.screen(), p.told.includes(LATE)], [WAITING, false], "each attempt has its whole time");
  await p.say(early - 2, p.answer(1, "bateria")); // the same priority, asked two picks ago
  eq(p.s.ev.goal, "equilibrado", "an answer of another attempt isn't this one's");
  await p.pass(1);
  eq(p.screen(), LATE, "nor does it give it more time");
});

await test("the time that ran out for B isn't said of A when it's picked again, not even in passing", async () => {
  const p = panel();
  await p.start();
  await p.pick("bateria"), await p.save(0, true), await p.pass(LATE_MS);
  eq(p.screen(), LATE);
  const at = p.told.length;
  await p.pick("calidad"), await p.save(1, true), await p.pass(1000);
  await p.pick("bateria"), await p.save(2, true), await p.pass(1000);
  eq([p.told.slice(at), p.screen()], [[WAITING], WAITING]);
});

await test("the same priority picked again is another attempt, though nothing else was on screen in between", async () => {
  const p = panel();
  await p.start();
  await p.pick("calidad"), await p.save(0, true), await p.pass(9000);
  await p.pick("calidad"), await p.save(1, true);
  await p.say(p.asked.length - 2, p.answer(1, "calidad"));
  eq(p.s.ev.goal, "equilibrado", "the first one's answer");
  await p.pass(LATE_MS - 1);
  eq([p.screen(), p.told.includes(LATE)], [WAITING, false]);
  await p.pass(1);
  eq([p.screen(), p.told.filter((x) => x === LATE).length], [LATE, 1]);
});

await test("it runs out for real, once, and an answer puts it right", async () => {
  const p = panel();
  await p.start();
  eq(p.screen(), HOLDS);
  await p.pick("calidad"), await p.save(0, true);
  await p.pass(LATE_MS - 1);
  eq(p.screen(), WAITING);
  await p.pass(1);
  eq([p.screen(), p.timers.size], [LATE, 0]);
  await p.say(p.asked.length - 1, p.answer(1, "calidad"));
  eq(p.screen(), HOLDS, "late, but its own");
  await p.pass(LATE_MS * 3);
  eq([p.screen(), p.timers.size], [HOLDS, 0], "and nothing's left running");
});

await test("nothing is asked until the priority is kept, and only once", async () => {
  const p = panel();
  await p.start();
  const n = p.asked.length;
  await p.pick("calidad");
  eq(p.asked.length, n, "it would answer for the one before");
  await p.save(0, true);
  eq([p.asked.length, p.asked.at(-1)!.of], [n + 1, "calidad"]);
  await p.say(n, p.answer(1, "calidad"));
  eq([p.screen(), p.asked.length], [HOLDS, n + 1]);
});

await test("what was being loaded before the pick doesn't take its answer away", async () => {
  const p = panel();
  await p.start();
  for (const saving of [false, true]) { // (or while it was being kept)
    const [i, back] = [p.saves.length, saving ? "bateria" : "calidad"];
    if (!saving) void p.reload(1);
    await p.pick(back);
    if (saving) void p.reload(1);
    await settle();
    await p.save(i, true);
    await p.say(p.asked.length - 1, p.answer(1, back));
    await p.load(i, 1, "equilibrado");
    eq([p.screen(), p.s.ev.goal], [HOLDS, back]);
  }
});

await test("a load begun before the pick was kept, asked anew or not, never takes the selector back, whenever it answers", async () => {
  for (const fresh of [false, true]) for (const saving of [false, true]) for (const first of [false, true]) {
    const p = panel(), how = JSON.stringify({ fresh, saving, first });
    await p.start();
    if (!saving) void p.reload(1, fresh);
    await p.pick("calidad");
    if (saving) void p.reload(1, fresh); // ("Check again", while it's being kept)
    await settle();
    if (first) await p.load(0, 1, "equilibrado");
    eq(p.goal(), "calidad", how);
    await p.save(0, true);
    if (!first) await p.load(0, 1, "equilibrado");
    eq([p.goal(), p.saves.length], ["calidad", 1], how);
    await p.say(p.asked.length - 1, p.answer(1, "calidad"));
    eq([p.goal(), p.screen()], ["calidad", HOLDS], how);
    void p.reload(1, true); // and one asked anew since is believed
    await settle(), await p.load(1, 1, "bateria");
    eq([p.goal(), p.screen()], ["bateria", HOLDS], how);
  }
});

await test("the first pick after the panel or the game is loaded, with that load still on its way or in", async () => {
  for (const game of [1, 2]) for (const again of [false, true]) {
    const p = panel(), how = JSON.stringify({ game, again });
    if (game === 1) void p.reload(1, true), await settle(); // (the panel, just opened: no attempt yet)
    else await p.start(), await p.comes();
    await p.load(0, game, "bateria");
    eq([p.goal(), p.screen()], ["bateria", HOLDS], `${how}: the game's own, as nothing's been picked`);
    void p.reload(game, again);
    await p.pick("calidad"), await p.save(0, true);
    await p.load(1, game, "bateria");
    eq([p.goal(), p.screen()], ["calidad", WAITING], how);
    await p.say(p.asked.length - 1, p.answer(game, "calidad"));
    eq([p.goal(), p.screen()], ["calidad", HOLDS], how);
  }
});

await test("a pick that can't be kept goes back, and what was being loaded before it doesn't matter", async () => {
  for (const fresh of [false, true]) for (const first of [false, true]) {
    const p = panel(), how = JSON.stringify({ fresh, first });
    await p.start();
    void p.reload(1, fresh);
    await p.pick("calidad");
    if (first) await p.load(0, 1, "equilibrado");
    await p.save(0, false);
    eq([p.goal(), p.s.picked, p.toasts, p.gets.length], ["equilibrado", false, ["error"], 2], how);
    if (!first) await p.load(0, 1, "calidad");
    eq(p.goal(), "equilibrado", how);
    await p.load(1, 1, "bateria"); // the game's own, by the load that goes with it
    eq([p.goal(), p.screen()], ["bateria", HOLDS], how);
  }
});

await test("a pick says nothing of another game's priority: neither the one you go to, nor another with the same id", async () => {
  const p = panel();
  await p.start();
  await p.pick("calidad"), await p.comes();
  await p.load(0, 2, "bateria");
  eq(p.goal(), "bateria", "with the other's still being kept");
  await p.save(0, true);
  eq([p.goal(), p.s.picked], ["bateria", false], "and once it is");
  const q = panel();
  await q.start();
  void q.reload(1);
  await q.pick("calidad"), await q.save(0, true);
  q.gets[0].ok({ whose: "C", goal: "bateria", target: 60, eval: { ...q.answer(1, "bateria"), whose: "C" } }), await settle();
  eq([q.goal(), q.s.whose, q.s.picked, q.screen()], ["bateria", "C", false, HOLDS]);
});

await test("told to be kept once its time was over: the game's asked which it has, as the one before may have been loaded meanwhile, or another kept since", async () => {
  const p = panel();
  await p.start();
  await p.pick("calidad"), await p.pass(LATE_MS);
  void p.reload(1, true);
  await settle(), await p.load(0, 1, "equilibrado");
  eq([p.goal(), p.screen()], ["equilibrado", HOLDS], "all that's known by then");
  await p.save(0, true);
  eq([p.goal(), p.gets.length], ["equilibrado", 2], "not taken for granted");
  await p.load(1, 1, "calidad");
  eq([p.goal(), p.screen(), p.saves.length, p.toasts], ["calidad", HOLDS, 1, []]);
  const o = panel(); // Optimize saved the one on screen meanwhile
  await o.start();
  await o.pick("calidad"), await o.pass(LATE_MS);
  void o.reload(1, true);
  await settle(), await o.load(0, 1, "equilibrado"), await o.save(0, true), await o.load(1, 1, "equilibrado");
  eq([o.goal(), o.screen()], ["equilibrado", HOLDS]);
  const n = panel(); // two picks: the first one, told late, says nothing
  await n.start();
  await n.pick("calidad"), await n.pass(LATE_MS), await n.pick("bateria"), await n.save(0, true);
  eq([n.goal(), n.gets.length], ["bateria", 0]);
  await n.save(1, true);
  eq([n.goal(), n.gets.length], ["bateria", 0], "nor is it asked for when it's told in time");
  const q = panel();
  await q.start();
  await q.pick("calidad"), await q.pass(LATE_MS);
  void q.reload(1, true);
  await settle(), await q.load(0, 1, "equilibrado");
  await q.other(), await q.save(0, true);
  eq([q.goal(), q.gets.length], ["equilibrado", 1], "nothing's asked nor moved once Steam is on another game");
});

await test("to another game and back before the pick is told to be kept: it's asked again, and never the other game's", async () => {
  for (const kept of [true, false]) {
    const p = panel();
    await p.start();
    await p.pick("calidad"), await p.comes(), await p.load(0, 2, "bateria"), await p.back();
    await p.load(1, 1, "equilibrado");
    eq([p.goal(), p.screen()], ["equilibrado", HOLDS]);
    await p.save(0, kept);
    eq(p.gets.length, kept ? 3 : 2, "if it wasn't kept, what's been loaded stands");
    if (kept) await p.load(2, 1, "calidad");
    eq([p.goal(), p.screen()], [kept ? "calidad" : "equilibrado", HOLDS]);
  }
  const q = panel(); // told with the first one's data still on their way, read before it was kept
  await q.start();
  await q.pick("calidad"), await q.comes(), await q.load(0, 2, "bateria"), await q.back(), await q.save(0, true);
  await q.load(1, 1, "equilibrado"), await q.load(2, 1, "calidad");
  eq([q.goal(), q.screen(), q.gets.length], ["calidad", HOLDS, 3]);
  const o = panel(); // and with another pick in the other game, that isn't of this one
  await o.start();
  await o.pick("calidad"), await o.comes(), await o.load(0, 2, "equilibrado"), await o.pick("bateria"), await o.back();
  await o.load(1, 1, "equilibrado"), await o.save(1, true);
  eq([o.goal(), o.gets.length], ["equilibrado", 2], "the other's says nothing here");
  await o.save(0, true), await o.load(2, 1, "calidad");
  eq([o.goal(), o.screen()], ["calidad", HOLDS]);
});

await test("whose priority a load may tell goes by game, and by what's being kept there", async () => {
  const clock = { set: () => 0, clear: () => {} }, a = attempts(() => {}, clock);
  const never = { save: () => new Promise<boolean>(() => {}), refused: () => false, here: () => true, say: () => {}, undo: async () => {}, back: () => false, look: async () => {} };
  const [one, two] = [a.telling(1), a.telling(2)];
  void a.pick({ ...never, game: 1 });
  eq([a.mayTell(1, one), a.mayTell(1, a.telling(1)), a.mayTell(2, two), a.mayTell(2, a.telling(2))], [false, false, true, true]);
  a.game(); // another one, and back to it, with that save still on its way
  eq([a.mayTell(1, one), a.mayTell(1, a.telling(1))], [false, true], "the game's own is told: there's none on screen to be kept");
});

await test("one that's never told whether it was kept is asked about anyway once its time is over", async () => {
  const p = panel();
  await p.start();
  const n = p.asked.length;
  await p.pick("calidad"), await p.pass(LATE_MS);
  eq([p.screen(), p.asked.length], [LATE, n + 1]);
  await p.say(n, p.answer(1, "calidad"));
  eq(p.screen(), HOLDS, "it had been kept");
  await p.save(0, true), await p.say(n + 1, p.answer(1, "calidad"));
  eq([p.screen(), p.toasts], [HOLDS, []], "and when it's told at last, all's as it was");
});

await test("back to one whose answer is still there, with a save that never answers: it's asked again all the same", async () => {
  const p = panel();
  await p.start();
  await p.pick("bateria"), await p.pick("equilibrado");
  const n = p.asked.length;
  eq([p.screen(), p.tries.saving()], [HOLDS, true]);
  await p.pass(LATE_MS);
  eq([p.screen(), p.tries.saving(), p.asked.length, p.timers.size], [HOLDS, false, n + 1, 0]);
});

await test("a target being saved: asked once it's kept, and not for each move of the slider", async () => {
  const p = panel();
  await p.start();
  const n = p.asked.length;
  await p.slide(50), await p.pass(300), await p.slide(45), await p.pass(300), await p.slide(40);
  await p.pass(600);
  eq([p.saves.map((x) => x.of), p.asked.length, p.screen()], [["40"], n, WAITING]);
  await p.save(0, true);
  await p.load(0, 1, "equilibrado", 40);
  eq([p.screen(), p.asked.length, p.tries.saving(), p.timers.size], [HOLDS, n + 1, false, 0]);
});

await test("a target that's never told whether it was kept: the one that is, once its time is over", async () => {
  for (const kept of [60, 40]) {
    const p = panel();
    await p.start();
    const n = p.asked.length;
    await p.slide(40), await p.pass(LATE_MS - 1);
    eq([p.screen(), p.asked.length, p.s.draft], [WAITING, n, 40]);
    await p.pass(1);
    eq([p.s.draft, p.tries.saving(), p.toasts, p.gets.length], [undefined, false, ["error"], 1], "nothing's being saved any more, and it's said");
    await p.load(0, 1, "equilibrado", kept);
    eq([p.screen(), p.s.target], [HOLDS, kept]);
    await p.save(0, true), await p.load(1, 1, "equilibrado", 40); // told at last
    eq([p.screen(), p.s.target, p.toasts.length], [HOLDS, 40, 1]);
  }
});

/** The slider's at 40 and the backend has kept it; its data are being loaded */
const kept = async () => {
  const p = panel();
  await p.start();
  await p.slide(40), await p.pass(600);
  eq([p.shown(), p.s.target, p.ready()], [40, 60, false], "a draft: it may not be kept");
  await p.save(0, true);
  eq([p.s.draft, p.s.target, p.shown()], [undefined, 40, 40], "kept: no longer a draft");
  return p;
};

await test("a kept target whose data take over 15 s: it stands, nothing old's applied meanwhile, and its load isn't asked for twice", async () => {
  const p = await kept(), at = p.told.length - 1;
  eq([p.screen(), p.ready()], [WAITING, false], "what there was is of the one before");
  await p.pass(16000);
  eq([p.shown(), p.screen(), p.ready(), p.gets.length], [40, LATE, false, 1]);
  await p.load(0, 1, "equilibrado", 40);
  eq([p.shown(), p.ready(), p.told.slice(at), p.toasts, p.saves.length], [40, true, [WAITING, LATE, HOLDS], [], 1], "and it's saved once");
});

await test("a kept target whose data never come: no answer alone is enough, since the graphics on screen are of the one before; and it's told", async () => {
  for (const target of [60, 40]) for (const parts of [["graphics", "power"], ["power"]]) {
    const p = await kept(), at = p.told.length - 1, e = p.answer(1, "equilibrado", target);
    e.state.actions = [{ id: "optimize", parts }];
    await p.say(p.asked.length - 1, e);
    eq([p.shown(), p.ready(), p.told.slice(at)], [40, false, [WAITING]]);
    await p.pass(LATE_MS * 4);
    eq([p.shown(), p.ready(), p.told.slice(at), p.toasts, p.timers.size], [40, false, [WAITING, LATE], [], 0]);
    void p.reload(1); // (the menu, opened again)
    await settle(), await p.load(p.gets.length - 1, 1, "equilibrado", 40);
    eq([p.shown(), p.ready(), p.screen(), p.saves.length], [40, true, HOLDS, 1]);
  }
});

await test("a kept target that nothing answers for: opening the menu again does put it right", async () => {
  const p = await kept();
  await p.pass(LATE_MS * 4);
  eq([p.shown(), p.screen(), p.ready()], [40, LATE, false]);
  void p.reload(1);
  await settle(), await p.load(1, 1, "equilibrado", 40);
  eq([p.shown(), p.screen(), p.ready(), p.saves.length], [40, HOLDS, true, 1]);
  await p.load(0, 1, "equilibrado", 60); // the lost one, at last
  eq([p.shown(), p.ready()], [40, true]);
});

await test("a kept target and a newer move: the newer one's the draft, and the kept one's what it goes back to", async () => {
  const p = panel();
  await p.start();
  await p.slide(50), await p.pass(600), await p.slide(40); // the first is being saved
  await p.save(0, true);
  eq([p.shown(), p.s.draft, p.s.target, p.ready()], [40, 40, 50, false]);
  await p.pass(600), await p.save(1, false);
  await p.load(p.gets.length - 1, 1, "equilibrado", 50);
  eq([p.shown(), p.s.draft, p.toasts, p.screen(), p.ready()], [50, undefined, ["error"], HOLDS, true]);
});

await test("two moves whose saves are told the other way round: the last one stands", async () => {
  const p = panel();
  await p.start();
  await p.slide(50), await p.pass(600), await p.slide(40), await p.pass(600);
  await p.save(1, true), await p.save(0, true);
  eq([p.shown(), p.s.draft, p.saves.map((x) => x.of)], [40, undefined, ["50", "40"]]);
});

await test("kept, and told late, with another game on screen: that one's target and draft aren't touched", async () => {
  for (const seen of [true, false]) {
    const p = panel();
    await p.start();
    await p.slide(40), await p.pass(600), await p.other();
    if (seen) await p.noticed(), await p.slide(50);
    await p.save(0, true);
    eq([p.shown(), p.s.unloaded], [seen ? 50 : p.s.draft ?? 60, false], String(seen));
    if (!seen) await p.noticed(), eq([p.shown(), p.ready(), p.screen()], [60, true, HOLDS]);
  }
});

await test("told to be kept once its time was over: it's the target all the same, without saving it again", async () => {
  const p = panel();
  await p.start();
  await p.slide(40), await p.pass(LATE_MS);
  eq([p.shown(), p.toasts], [60, ["error"]]);
  const n = p.asked.length;
  await p.save(0, true);
  eq(p.asked.length, n + 1, "what was asked meanwhile may be of the one before");
  eq([p.shown(), p.ready(), p.saves.length], [40, false, 1]);
  await p.load(p.gets.length - 1, 1, "equilibrado", 40);
  eq([p.shown(), p.ready(), p.screen()], [40, true, HOLDS]);
});

await test("back to Automatic FPS, kept: it's the priority's, not a draft for ever", async () => {
  const p = await kept();
  await p.load(0, 1, "equilibrado", 40);
  await p.slide(null as any), await p.pass(0), await p.save(1, true);
  eq([p.s.draft, p.shown(), p.ready()], [undefined, 60, false]);
  await p.load(p.gets.length - 1, 1, "equilibrado", 60);
  eq([p.ready(), p.screen()], [true, HOLDS]);
});

await test("one that ran out doesn't touch a newer move, nor another game", async () => {
  const p = panel();
  await p.start();
  await p.slide(50), await p.pass(LATE_MS - 1000), await p.slide(40), await p.pass(2000);
  eq([p.s.draft, p.toasts], [40, []]);
  await p.other(), await p.noticed(), await p.pass(LATE_MS * 2);
  eq([p.toasts, p.gets.length], [[], 0]);
});

await test("a target whose data can't be loaded isn't being saved for ever", async () => {
  const p = panel();
  await p.start();
  await p.slide(40), await p.pass(600), await p.save(0, true);
  const lost = new Promise<void>((ok) => process.once("unhandledRejection", () => ok())); // (as ever: nobody waits for the slider)
  p.gets[0].no();
  await lost, await settle();
  eq([p.s.draft, p.tries.saving()], [undefined, false]);
});

const SLOW = { ms: 1000, seen: Infinity }; // each order a second, and neither the watts nor the limit are read in place

await test("\"Lower to N FPS\" that takes over 15 s: it waits, and its answer comes within the 15 s after", async () => {
  const p = panel();
  await p.start();
  const at = p.told.length;
  await p.lower(40, SLOW), await p.applied();
  eq([p.time() > LATE_MS, p.did], [true, ["set_game_goal", "set_fps_target", "watts", "set_fps_cap"]]);
  await p.pass(LATE_MS - 1000);
  eq([p.told.slice(at), p.s.draft, p.tries.saving()], [[WAITING], 40, false]);
  await p.load(0, 1, "equilibrado", 40);
  eq([p.told.slice(at), p.s.target, p.s.draft, p.toasts], [[WAITING, HOLDS], 40, undefined, []]);
  await p.pass(LATE_MS * 3);
  eq([p.screen(), p.timers.size], [HOLDS, 0]);
});

await test("\"Lower to N FPS\": loaded with no answer for the new target, it runs out for real, and the answer puts it right", async () => {
  const p = panel();
  await p.start();
  const at = p.told.length;
  await p.lower(40, SLOW), await p.applied(), await p.pass(LATE_MS * 2);
  eq(p.told.slice(at), [WAITING], "it's still at it while its data are loaded");
  p.gets[0].ok({ goal: "equilibrado", target: 40, eval: p.answer(1, "equilibrado", 60) }); // (looked at with the target before)
  await settle(), await p.pass(LATE_MS - 1);
  eq(p.told.slice(at), [WAITING]);
  await p.pass(1);
  await p.say(p.asked.length - 1, p.answer(1, "equilibrado", 40));
  eq([p.told.slice(at), p.toasts], [[WAITING, LATE, HOLDS], []]);
});

await test("\"Lower to N FPS\", a quick one, and one whose target isn't kept: the limits stay as they were", async () => {
  for (const kept of [true, false]) {
    const p = panel();
    await p.start();
    await p.lower(40, { ms: 50, seen: 100, kept }), await p.applied(), await p.load(0, 1, "equilibrado", kept ? 40 : 60);
    eq([p.screen(), p.s.target, p.s.draft, p.toasts, p.did.length, p.told.includes(LATE)], [HOLDS, kept ? 40 : 60, undefined, kept ? [] : ["error"], kept ? 4 : 2, false]);
  }
});

for (const [when, done] of [["while it's applied", false], ["once applied, with its load on the way", true]] as const)
  await test(`"Lower to N FPS" and another game ${when}: nothing of the first one's gets there`, async () => {
    const p = panel();
    await p.start();
    await p.lower(40, SLOW);
    if (done) await p.applied(); else await p.pass(5000);
    await p.comes();
    const at = p.told.length;
    await p.load(p.gets.length - 1, 2, "equilibrado");
    await p.applied();
    await p.load(p.gets.findIndex((x) => x.of === "1"), 1, "calidad", 40); // the first game's, last
    await p.say(p.asked.length - 1, p.answer(2, "equilibrado"));
    await p.pass(LATE_MS * 2);
    eq([p.s.whose, PRESETS[p.s.idx], p.s.target, p.s.draft, p.s.ev.whose, p.screen(), p.told.slice(at).includes(LATE), p.toasts], ["B", "equilibrado", 60, undefined, "B", HOLDS, false, []]);
  });

for (const waiting of [false, true])
  await test(`"Lower to N FPS" ends while the second game${waiting ? ", closed and with graphics waiting," : ""} is being loaded: what's loaded of it stands`, async () => {
    const p = panel();
    await p.start();
    await p.lower(40, SLOW), await p.pass(5000);
    await p.comes(waiting);
    const second = p.gets.length - 1, n = p.asked.length;
    await p.applied();
    await p.load(second, 2, "equilibrado");
    eq([p.s.ev?.whose, p.screen()], ["B", HOLDS]);
    if (waiting) eq(p.asked.length, n, "(nobody else would tell)");
  });

await test("not kept, in its own game: back to the one there was, with its answer", async () => {
  for (const how of ["no", "lost"]) {
    const p = panel();
    await p.start();
    await p.pick("calidad");
    if (how === "no") await p.save(0, false); else p.saves[0].no(), await settle();
    eq([PRESETS[p.s.idx], p.s.picked, p.toasts, p.gets.length], ["equilibrado", false, ["error"], 1], how);
    await p.load(0, 1, "equilibrado");
    eq([p.screen(), p.asked.some((x) => x.of === "calidad")], [HOLDS, false], how);
  }
});

await test("not kept, late, with another game on screen: that one's is untouched", async () => {
  for (const seen of [true, false]) { // (or Steam already shows it, and the panel hasn't noticed yet)
    const p = panel();
    await p.start();
    await p.pick("bateria"), await p.save(0, true);
    await p.pick("calidad");
    await p.other();
    if (seen) await p.noticed();
    if (seen) eq(p.asked.at(-1)!.of, "equilibrado", "it's asked about at once: the pick still being saved isn't its own");
    const at = p.told.length, idx = p.s.idx, n = p.asked.length;
    await p.pass(5000);
    await p.save(1, false);
    eq([p.toasts, p.gets.length, p.s.idx], [["error"], 0, idx], "said, and nothing undone nor loaded");
    if (seen) eq(p.asked.length, n, "nor is it asked again for it");
    if (!seen) await p.noticed();
    await p.pass(LATE_MS * 2);
    eq([PRESETS[p.s.idx], p.screen(), p.told.slice(at).includes(LATE)], ["equilibrado", HOLDS, false]);
  }
});

await test("at Home, with the panel still on the game: its data are shown when they come", async () => {
  const p = panel();
  await p.start(), await p.home();
  const done = p.reload(1, true);
  await p.load(0, 1, "calidad", 40);
  eq([await done, p.goal(), p.shown()], [true, "calidad", 40]);
  const old = p.reload(1), now = p.reload(1); // and only the newest
  await p.load(2, 1, "calidad", 50), await p.load(1, 1, "calidad", 30);
  eq([await old, await now, p.shown()], [false, true, 50]);
});

await test("at Home, after an action: what was kept is what's shown, and it's answered for it", async () => {
  const p = panel();
  await p.start(), await p.home();
  await p.slide(40), await p.pass(600), await p.save(0, true);
  eq([p.shown(), p.s.unloaded], [40, true], "it doesn't go back to the one before");
  await p.load(0, 1, "equilibrado", 40);
  eq([p.shown(), p.ready(), p.screen()], [40, true, HOLDS]);
  await p.pick("bateria"), await p.save(1, true);
  await p.say(p.asked.length - 1, p.answer(1, "bateria", 40));
  eq([p.goal(), p.screen()], ["bateria", HOLDS], "the answer for the new priority is shown too");
  await p.pick("calidad"), await p.save(2, false); // one that isn't kept is undone
  await p.load(p.gets.length - 1, 1, "bateria", 40);
  eq([p.goal(), p.toasts], ["bateria", ["error"]]);
  const q = panel(); // and "Lower to N FPS", with what it writes as ever
  await q.start(), await q.home();
  await q.lower(40, SLOW), await q.applied(), await q.settle();
  const wrote = [...q.did];
  await q.load(q.gets.length - 1, 1, "equilibrado", 40), await q.pass(1000);
  eq([q.shown(), q.did], [40, wrote], "nothing's written for its data having come");
});

await test("an answer that comes late, with no game in Steam, is only shown if the panel's still on that game", async () => {
  // what's on screen when game 1's data come, that were asked for with it at Home
  const p = panel(); // the list
  await p.start(), await p.home();
  let done = p.reload(1);
  await p.home(true);
  await p.load(0, 1, "calidad", 40);
  eq([await done, p.s.idx, p.s.target], [false, 1, 60], "the list");
  for (const home of [false, true]) { // another game, and that one closed too
    const q = panel();
    await q.start(), await q.home();
    done = q.reload(1);
    await q.other(), await q.noticed();
    if (home) await q.home();
    await q.load(0, 1, "calidad", 40);
    eq([await done, q.s.appid, q.goal(), q.shown()], [false, 2, "equilibrado", 60], `another game, ${home}`);
    if (!home) continue;
    done = q.reload(2); // (and its own are shown)
    await q.load(1, 2, "bateria", 30);
    eq([await done, q.goal(), q.shown()], [true, "bateria", 30]);
  }
  const u = panel(); // Steam's on another one and the panel hasn't noticed
  await u.start(), await u.home();
  done = u.reload(1);
  await u.other(), await u.load(0, 1, "calidad", 40);
  eq([await done, u.goal(), u.shown()], [false, "equilibrado", 60], "not noticed");
});

await test("to another game and back, and closed: only the last visit's data are shown", async () => {
  const p = panel();
  await p.start(), await p.home();
  const first = p.reload(1);
  await p.comes(); // 2
  await p.back(); // 1 again, and closed before its data come
  await p.home();
  await p.load(0, 1, "calidad", 40);
  eq([await first, p.s.whose, p.s.target], [false, undefined, 60], "the first visit's");
  await p.load(1, 2, "calidad", 50);
  eq([p.s.whose, p.s.target], [undefined, 60], "the other one's");
  await p.load(2, 1, "bateria", 30);
  eq([p.s.whose, p.goal(), p.shown()], ["A", "bateria", 30], "it isn't left waiting for ever");
});

await test("at Home, a shortcut that opens another game by now: that one's data, and nothing left of the one before", async () => {
  const p = panel();
  await p.start(), await p.pick("bateria"), await p.save(0, true), await p.home();
  await p.slide(40); // not saved yet
  const done = p.reload(1);
  await p.loadAs(p.gets.length - 1, "B", "calidad", 50);
  eq([await done, p.s.whose, p.goal(), p.shown(), p.s.draft], [true, "B", "calidad", 50, undefined]);
  const n = p.saves.length;
  await p.pass(1000);
  eq(p.saves.length, n, "nor is the move saved for it");
});

await test("the panel is on Steam's game, or with none there on the one it draws; which one to draw is Steam's word", () => {
  for (const x of ["const [appid, setAppid] = useState<number | null>(steamAppId());", "  appidRef.current = appid;\n", "      const id = steamAppId();\n      if (id && id !== appidRef.current) setSwitchTick(",
    "    const id = steamAppId();\n    setAppid((appidRef.current = id));\n    if (!id) return;", "      currentAppId, id, fresh,"])
    if (index.split(x).length !== 2) throw new Error(`not there, or twice: ${x}`);
});

await test("not kept, late, after another pick: the last one stands", async () => {
  const p = panel();
  await p.start();
  await p.pick("calidad"), await p.pick("bateria");
  await p.save(1, true), await p.save(0, false);
  eq([PRESETS[p.s.idx], p.toasts, p.gets.length], ["bateria", ["error"], 0]);
  await p.say(p.asked.length - 1, p.answer(1, "bateria"));
  eq(p.screen(), HOLDS);
});

/** What each one asks for when it's its game's */
const BEGUN = { lower: ["set_game_goal", "set_fps_target", "watts", "set_fps_cap"], pick: ["calidad"], slide: ["40"] };
const USES = Object.keys(BEGUN) as (keyof typeof BEGUN)[];
const sent = (p: ReturnType<typeof panel>) => [...p.did, ...p.saves.map((x) => x.of)];
const looks_ = (p: ReturnType<typeof panel>) => [p.s.idx, p.s.picked, p.s.draft, p.s.target, p.s.busy, p.tries.saving(), p.screen(), p.toasts, p.gets.length];

await test("\"Lower to N FPS\", a priority or the slider, of a game that isn't the one there: nothing's sent, nor is the one there touched", async () => {
  // Steam's on another one and the panel hasn't noticed; it has, and it's a drawing of before; or the shortcut opens another game by now
  const LEFT: Record<string, (p: ReturnType<typeof panel>) => Promise<void>> = {
    unnoticed: (p) => p.other(), noticed: async (p) => { await p.other(), await p.noticed(); },
    "of another by now": (p) => p.changesHands(),
    "noticed, and with none in Steam by now": async (p) => { await p.other(), await p.noticed(), Object.assign(p.s, { steam: null, whose: "A" }); }, // (nothing else tells them apart)
  };
  for (const use of USES) for (const [how, leave] of Object.entries(LEFT)) for (const old of how === "unnoticed" ? [true, false] : [true]) {
    const p = panel(), what = `${use}, ${how}, ${old ? "a drawing of before" : "this one"}`;
    await p.start();
    const before = p.drawn();
    await leave(p);
    const was = looks_(p);
    await (old ? before : p.drawn())[use]();
    eq(looks_(p), was, `${what}: at once`);
    await p.pass(5000);
    eq([sent(p), looks_(p)], [[], was], what);
  }
});

await test("each one still begins for its own game: also with none in Steam, or back at it before the panel noticed", async () => {
  const AT: Record<string, (p: ReturnType<typeof panel>) => Promise<void>> = {
    there: async () => {}, "at Home, with it closed": async (p) => { (p.s as { steam: number | null }).steam = null; },
    back: async (p) => { await p.other(), p.s.steam = 1; },
  };
  for (const use of USES) for (const [how, go] of Object.entries(AT)) {
    const p = panel();
    await p.start(), await go(p);
    await p.drawn()[use](), await p.pass(12000);
    eq(sent(p).slice(0, BEGUN[use].length), BEGUN[use], `${use}, ${how}`);
  }
});

await test("one that had begun before Steam went to another game goes on, for its own", async () => {
  for (const use of USES) {
    const p = panel();
    await p.start();
    await p.drawn()[use](), await p.other(), await p.pass(12000);
    eq(sent(p).slice(0, BEGUN[use].length), BEGUN[use], use);
  }
  const p = panel(); // (and "Lower to N FPS" once the panel has noticed too)
  await p.start();
  await p.drawn().lower(), await p.other(), await p.noticed(), await p.pass(12000);
  eq([p.did.slice(0, 4), p.shown()], [BEGUN.lower, 60], "and the one there keeps its target");
});

await test("\"Lower to N FPS\" from the in-game card, and the panel goes to another game while the card's being taken off: that one's slider isn't touched", async () => {
  const p = panel();
  await p.start();
  await p.drawn().card();
  eq([p.did, p.s.draft, p.s.busy], [["dismiss_live"], 40, true]);
  await p.other(), await p.noticed();
  await p.slide(50); // the other one's own
  await p.pass(700);
  eq([p.s.draft, p.saves.map((x) => x.of)], [50, ["50"]], "its move is kept, and saved");
  await p.pass(12000);
  eq([p.did.slice(0, 5), p.s.draft], [["dismiss_live", ...BEGUN.lower], 50], "and what had begun ends");
});

await test("the panel closes: no time is left running", async () => {
  const p = panel();
  await p.start(), await p.pick("calidad");
  eq(p.timers.size, 2, "the answer's and the save's");
  p.tries.stop();
  eq(p.timers.size, 0);
});

/** An evaluation that offers those parts */
const offering = (e: any, ...parts: string[]) => ({ ...e, state: { ...e.state, code: "not_optimized", actions: parts.length ? [{ id: "optimize", parts }] : [] } });
const LANGS = ["es", "en"] as const, DICT = { es, en } as Record<string, Record<string, string>>;
const ALL3 = ["graphics", "power", "fps_limit"];
const CHECKING = (l: string) => [DICT[l]["caps.state.analysing"], false, DICT[l]["fs.why.checking"], false];
const seenBy = (b: any) => [b.shown, b.on, b.note, b.mark];

await test("Optimize with the evaluation of another priority, target or game: it waits, it has no mark, and pressing it asks for nothing", async () => {
  for (const l of LANGS) for (const [what, change] of [["priority", (s: any) => { s.idx = 2; }], ["target", (s: any) => { s.target = 40; }], ["game", (s: any) => { s.whose = "C"; }]] as const) {
    const p = panel();
    await p.start();
    p.s.ev = offering(p.s.ev, ...ALL3);
    const now = p.button(l);
    eq([now.shown, now.on, now.mark], [DICT[l]["caps.optimize.all"], true, true], `${l}, before`);
    change(p.s);
    for (const left of [0, 1]) { // (whatever's left by what's worked out here)
      const b = p.button(l, left);
      eq(seenBy(b), CHECKING(l), `${l}, ${what}, ${left}`);
      await b.press();
      eq([b.orders, p.s.busy, p.toasts], [[], false, []], `${l}, ${what}, ${left}`);
      eq((await (async () => { const x = p.button(l, left); p.s.ev = offering(p.s.ev); const y = p.button(l, left); await y.press(); return [x.shown !== null, y.shown, y.mark, y.orders]; })()), [true, null, false, []],
        "one that offered nothing doesn't bring back what's worked out here");
      p.s.ev = offering(p.s.ev, ...ALL3);
    }
  }
});

await test("with no evaluation at all it's what's worked out here, as before", async () => {
  for (const l of LANGS) {
    const p = panel();
    await p.start();
    p.s.ev = null;
    let b = p.button(l);
    eq([b.shown, b.on, b.mark], [DICT[l]["v8.optimize"], true, true], l);
    await b.press(), await b.goalKept();
    eq(b.orders.filter((x) => /goal|graphics|watts|limit/.test(x)), ["set_game_goal equilibrado", "apply_graphics equilibrado", "watts 15"], "only the parts that are left by it");
    await p.pass(1000);
    b = p.button(l, 0);
    eq([b.shown, b.mark], [null, false], l);
  }
});

await test("picking a priority: Optimize waits from the pick till its own answer, also once it's kept and its data are in, and then does that one's parts", async () => {
  for (const l of LANGS) {
    const p = panel();
    await p.start();
    p.s.ev = offering(p.s.ev, ...ALL3);
    const old = p.button(l);
    await p.pick("calidad");
    eq(seenBy(p.button(l)), CHECKING(l), "being kept");
    await p.save(0, true);
    eq([p.ready(), p.goal(), p.s.ev.goal], [true, "calidad", "equilibrado"], "nothing else stops it: no draft, its data in, nothing being applied");
    eq(seenBy(p.button(l)), CHECKING(l), "kept, its answer on the way");
    await old.press();
    eq([old.orders, p.goal()], [[], "calidad"], "nor from a drawing of before: it would have put the other priority back");
    await p.pass(LATE_MS);
    eq(seenBy(p.button(l)), [DICT[l]["fs.unchecked"], false, DICT[l]["fs.next.reopen"], false], "it's late");
    await p.say(p.asked.length - 1, offering(p.answer(1, "calidad"), "power"));
    const b = p.button(l);
    eq([b.shown, b.on, b.mark], [DICT[l]["caps.optimize.some"].replace("{parts}", DICT[l]["caps.short.power"]), true, true], "its own");
    await b.press(), await b.goalKept();
    eq(b.orders.filter((x) => /goal|graphics|watts|limit/.test(x)), ["set_game_goal calidad", "watts 15"]);
  }
});

await test("with the game closed and graphics waiting, nothing's asked but what's missing: once a priority's kept, its own evaluation, and never by a load, that would try to write them", async () => {
  for (const waiting of [true, false]) {
    const p = panel();
    await p.start();
    Object.assign(p.s, { waiting, ev: offering(p.s.ev, ...ALL3) }), p.draw();
    const asked = p.asked.length;
    await p.pick("calidad");
    eq(p.asked.length, asked, "not while it's being kept: it would be the one before's");
    await p.save(0, true);
    eq([p.asked.length - asked, p.gets.length], [1, 0]);
    eq(seenBy(p.button()), CHECKING("en"));
    p.draw(), await p.pass(1000);
    eq(p.asked.length - asked, 1, "once");
    await p.say(asked, offering(p.answer(1, "calidad"), "power"));
    const b = p.button();
    eq([p.goal(), b.shown, b.on, b.mark, p.asked.length - asked], ["calidad", "Apply power", true, true, 1]);
  }
  const p = panel(); // the graphics begin to wait while it's being kept; and with an evaluation of what's on screen, or none, nothing's asked
  await p.start();
  const asked = p.asked.length;
  await p.pick("calidad");
  p.s.waiting = true, p.draw();
  await p.save(0, true);
  eq(p.asked.length - asked, 1);
  for (const none of [false, true]) {
    const q = panel();
    await q.start();
    q.s.waiting = true;
    if (none) q.s.ev = null;
    const n = q.asked.length;
    q.tries.begin();
    await q.pass(1000);
    eq(q.asked.length, n, `no evaluation: ${none}`);
  }
});

await test("what the panel's own lines ask: with graphics waiting, only for what has no evaluation of its own, and with nothing told of the game", () => {
  const ask = (o: { waits?: boolean; running?: boolean; stale?: boolean; saving?: boolean; loaded?: number; was?: any } = {}) =>
    ASK(o.loaded ?? 1, 1, { whose: "A", gfx_pending: o.waits ? "calidad" : null, running: !!o.running }, !!o.stale, { saving: () => !!o.saving }, o.was ?? null, { state: "improve" }, { power: 1 }, 3, 4, (f: () => void) => f());
  const all = { appid: 1, whose: "A", s: { state: "improve" }, obs: { power: 1 }, epoch: 3, attempt: 4 }, only = { ...all, s: null };
  eq([ask(), ask({ stale: true }), ask({ waits: true, running: true })], [all, all, all], "as ever");
  eq([ask({ waits: true }), ask({ waits: true, stale: true })], [null, only]);
  for (const o of [{ saving: true }, { loaded: 2 }, { was: only }]) eq(ask({ waits: true, stale: true, ...o }), null, JSON.stringify(o));
});

await test("a target that's kept: the same, and back once it's answered with nothing left", async () => {
  const p = panel();
  await p.start();
  p.s.ev = offering(p.s.ev, ...ALL3);
  await p.slide(40);
  eq(seenBy(p.button()), CHECKING("en"), "the slider's still saving");
  Object.assign(p.s, { draft: undefined, target: 40 });
  eq([p.ready(), p.s.ev.perf.target], [true, 60]);
  eq(seenBy(p.button()), CHECKING("en"));
  p.s.ev = offering(p.answer(1, "equilibrado", 40));
  const b = p.button();
  eq([b.shown, b.mark], [null, false]);
});

await test("the priority changes while Optimize is on its way: what's left of it isn't written", async () => {
  for (const goes of [false, true]) {
    const p = panel();
    await p.start();
    p.s.ev = offering(p.s.ev, "power", "fps_limit");
    const b = p.button();
    await b.press();
    eq([b.orders, p.s.busy], [["set_game_goal equilibrado"], true]);
    const again = p.button();
    await again.press();
    eq([again.on, again.orders], [false, []], "one at a time");
    if (goes) p.s.idx = 2;
    eq([p.button().shown, p.button().note], [en["profile.applying"], en["v8.optimize.note"]], "it's applying: not that it's being checked");
    await b.goalKept();
    eq(b.orders.filter((x) => /watts|limit/.test(x)), goes ? [] : ["watts 15", "limit 60"]);
    eq(p.s.busy, false, "and it can be pressed again once there's an answer");
  }
});

await test("Optimize pressed on the drawing of what the shortcut opened before: nothing's asked, with an evaluation or with none", async () => {
  for (const lang of ["es", "en"] as const) for (const evaluated of [true, false]) {
    const p = panel();
    await p.start();
    p.s.ev = evaluated ? offering(p.s.ev, "power", "fps_limit") : null;
    const left = p.button(lang);
    await p.changesHands();
    await left.press();
    eq([left.orders, p.s.busy, p.toasts], [[], false, []], `${lang}, ${evaluated}`);
  }
});

await test("the priority, the target or a move of the slider since that drawing: Optimize asks for nothing from it; and once it has begun, it writes no limits", async () => {
  for (const lang of ["es", "en"] as const) for (const [what, x] of Object.entries({ priority: { idx: 2 }, target: { target: 40 }, draft: { draft: 40 } })) for (const begun of [false, true]) {
    const p = panel(), was = { idx: 1, target: 60, draft: undefined };
    await p.start();
    p.s.ev = offering(p.s.ev, "power", "fps_limit");
    const b = p.button(lang);
    if (begun) await b.press();
    Object.assign(p.s, x);
    if (begun) await b.goalKept();
    else await b.press();
    eq([b.orders.filter((o) => /goal|watts|limit/.test(o)), p.toasts], [begun ? ["set_game_goal equilibrado"] : [], []], `${lang}, ${what}, begun: ${begun}`);
    if (begun) continue;
    Object.assign(p.s, was); // back as it was drawn: it can be pressed
    await b.press();
    eq(b.orders, ["set_game_goal equilibrado"], `${lang}, ${what}, back`);
  }
});

await test("Optimize pressed on the drawing of a game that isn't on screen any more: nothing's asked; begun before leaving it, it goes on for its own", async () => {
  for (const evaluated of [true, false]) {
    const p = panel();
    await p.start();
    p.s.ev = evaluated ? offering(p.s.ev, "power", "fps_limit") : null;
    const left = p.button();
    p.s.appid = 222;
    await left.press();
    eq([left.orders, p.s.busy, p.toasts], [[], false, []], `evaluated: ${evaluated}`);
    p.s.appid = 1; // and back at it, it can be pressed
    const b = p.button();
    await b.press();
    eq(b.orders, ["set_game_goal equilibrado"]);
    p.s.appid = 222; // (already on its way: `still` lets it end)
    await b.goalKept();
    eq(b.orders.filter((x) => /watts|limit/.test(x)), evaluated ? ["watts 15", "limit 60"] : ["watts 15"], "what had begun is that game's");
  }
});

await test("Steam is on another game and the panel hasn't noticed yet: Optimize begins nothing for the one before, and nothing's lost by it", async () => {
  for (const lang of ["es", "en"] as const) for (const evaluated of [true, false]) for (const first of [true, false]) {
    const p = panel(), what = `${lang}, evaluated: ${evaluated}, on the drawing ${first ? "of before" : "of now"}`;
    await p.start();
    p.s.ev = evaluated ? offering(p.s.ev, "power", "fps_limit") : null;
    const before = p.button(lang);
    await p.other();
    const b = first ? before : p.button(lang);
    eq([p.s.appid, p.s.steam], [1, 2], what);
    await b.press();
    eq([b.orders, p.s.busy, p.toasts], [[], false, []], what);
    p.s.steam = 1; // back at it before the panel noticed: it can be pressed
    const again = p.button(lang);
    await again.press();
    eq(again.orders, ["set_game_goal equilibrado"], what);
    p.s.steam = 2; // (what's on its way ends, for its own game)
    await again.goalKept();
    eq(again.orders.filter((x) => /watts|limit/.test(x)), evaluated ? ["watts 15", "limit 60"] : ["watts 15"], what);
  }
});

await test("closed since the panel looked: its close is over and nothing's left for it; open, or if Steam doesn't say, they wait for the close", async () => {
  const gone: unknown[] = [[], [{ appid: 2 }]], there: unknown[] = [[{ appid: 1 }], [{ appid: 2 }, { appid: "1" }], undefined, null, "throws"];
  for (const [open, apps, want] of [...gone.map((x) => [true, x, "apply_graphics"]), ...there.map((x) => [true, x, "queue_graphics"]), [false, undefined, "apply_graphics"], [false, "throws", "apply_graphics"], [false, [{ appid: 1 }], "queue_graphics"]] as [boolean, unknown, string][]) {
    const p = panel();
    await p.start();
    p.s.ev = offering(p.s.ev, "graphics");
    const b = p.button("en", 1, { open, apps });
    await b.press(), await b.goalKept();
    eq([b.orders.filter((x) => /graphics/.test(x)), b.said, p.s.busy], [[`${want} equilibrado`], [want === "queue_graphics" ? "pending:close" : "applied"], false], `${open} ${JSON.stringify(apps)}`);
  }
});

/** Optimize pressed with the game open (or not), and what happens to it as each order is on its way. */
const midway = async (at: { open: boolean; apps?: unknown; queued?: string; says?: Record<string, unknown>; as?: (name: string) => void }, left: number, meanwhile: () => void) => {
  const p = panel();
  await p.start();
  p.s.ev = offering(p.s.ev, "graphics");
  const b = p.button("en", left, at);
  await b.press();
  meanwhile();
  await b.goalKept();
  return [b.orders.filter((x) => /graphics/.test(x)), b.said, p.s.busy];
};

await test("closed or opened while the priority was being kept: it goes by how it is then", async () => {
  for (const says of [undefined, { queue_graphics: "closed" }]) {
    const at = { open: true, apps: [{ appid: 1 }] as unknown, says };
    eq(await midway(at, 1, () => { at.apps = []; }), [["apply_graphics equilibrado"], ["applied"], false]);
  }
  for (const open of [false, true]) {
    const at = { open, apps: [] as unknown };
    eq(await midway(at, 1, () => { at.apps = [{ appid: 1 }]; }), [["queue_graphics equilibrado"], ["pending:close"], false], "opened");
  }
  const at = { open: true, apps: [{ appid: 1 }] as unknown, queued: "calidad" };
  eq(await midway(at, 0, () => { at.apps = []; }), [["graphics_as_asked equilibrado"], ["unchanged"], false], "with an earlier one's still kept and nothing to change");
});

await test("closed as it was being queued, with nobody left in the backend to see it: it's asked to be written, and only said if it was", async () => {
  const go = (q: unknown, r: unknown, then: unknown = []) => {
    const at = { open: true, apps: [{ appid: 1 }] as unknown, says: { queue_graphics: q, ...(r ? { apply_graphics: r } : {}) }, as: (n: string) => { if (n === "queue_graphics") at.apps = then; } };
    return midway(at, 1, () => {});
  };
  const queued = "queue_graphics equilibrado", written = "apply_graphics equilibrado";
  eq(await go("closed", null), [[queued, written], ["applied"], false]);
  eq(await go(true, null), [[queued], ["pending:close"], false], "the backend saw it open, or follows its close: it's the one that writes it, once");
  for (const there of [[{ appid: 1 }], null, "throws"]) eq(await go("closed", null, there), [[queued], ["pending:close"], false], `Steam has it open, or doesn't say: ${JSON.stringify(there)}`);
  eq(await go("closed", { ok: false, code: "running" }), [[queued, written, queued], ["pending:close"], false], "opened again: left for its close, and no more tries");
  eq(await go("closed", { ok: false, code: "busy" }), [[queued, written], ["pending:close"], false], "it's being written, or can't be now: it goes on queued");
  eq(await go("closed", { ok: false, code: "moved_on" }), [[queued, written], ["failed:proposal_changed"], false]);
  eq(await go("closed", { ok: false, code: "outside" }), [[queued, written], ["failed:outside"], false]);
});

await test("not known to be closed for sure, or opened again before it is: nothing's said to be applied, and it's left for its close", async () => {
  for (const [open, apps] of [[true, []], [false, undefined], [false, "throws"], [false, []]] as [boolean, unknown][]) for (const [queue, want] of [[true, "pending:close"], [false, "failed:queue_failed"], ["changed", "failed:proposal_changed"]] as const) {
    const p = panel();
    await p.start();
    p.s.ev = offering(p.s.ev, "graphics");
    const b = p.button("en", 1, { open, apps, says: { apply_graphics: { ok: false, code: "running" }, queue_graphics: queue } });
    await b.press(), await b.goalKept();
    eq([b.orders.filter((x) => /graphics/.test(x)), b.said, p.s.busy], [["apply_graphics equilibrado", "queue_graphics equilibrado"], [want], false], `${open} ${JSON.stringify(apps)} ${queue}`);
  }
});

await test("opened since the panel looked, with an earlier Optimize's graphics still waiting and nothing to change: it's said that they're still there", async () => {
  const p = panel();
  await p.start();
  p.s.ev = offering(p.s.ev, "graphics");
  const b = p.button("en", 0, { open: false, apps: [{ appid: 1 }], queued: "calidad", says: { graphics_as_asked: { ok: false, code: "running" } } });
  await b.press(), await b.goalKept();
  eq([b.orders.filter((x) => /graphics/.test(x)), b.said], [["graphics_as_asked equilibrado"], ["failed:running"]]);
});

await test("closed since the panel looked, with an earlier Optimize's graphics still kept and nothing to change: that one goes", async () => {
  for (const [apps, want] of [[[], ["graphics_as_asked equilibrado"]], [[{ appid: 1 }], []]] as [unknown, string[]][]) {
    const p = panel();
    await p.start();
    p.s.ev = offering(p.s.ev, "graphics");
    const b = p.button("en", 0, { open: true, apps, queued: "calidad" });
    await b.press(), await b.goalKept();
    eq(b.orders.filter((x) => /graphics/.test(x)), want, JSON.stringify(apps));
  }
});

await test("Steam shows no game (this one was closed, back at Home): the panel stays on it and Optimize still works", async () => {
  for (const lang of ["es", "en"] as const) {
    const p = panel();
    await p.start();
    p.s.ev = offering(p.s.ev, "power", "fps_limit");
    (p.s as { steam: number | null }).steam = null;
    const b = p.button(lang);
    await b.press(), await b.goalKept();
    eq(b.orders.filter((x) => /goal|watts|limit/.test(x)), ["set_game_goal equilibrado", "watts 15", "limit 60"], lang);
  }
});

await test("the panel is wired to it", () => { // (what this file's own panel stands for)
  for (const x of ["useEffect(() => tries.see(unanswered.current));", "useEffect(() => tries.stop, []);", "if (tries.is(attempt)) setEv(e);", "if (other || tries.is(attempt)) setEv(g.eval ?? null);",
    "unanswered.current = onView;", "const late = evStale && tries.late(onView);", "const quiet = !!info.gfx_pending && !info.running;", "s: quiet ? null : panelState,", "async () => (panelToSend.s ? setPanelState(id, { ...panelToSend.s, whose }) : null),", "(!quiet || evStale) && !tries.saving() &&", "    const hold = tries.hold();\n",
    "if (fpsDraft !== undefined || unloaded) return;", "const working = busy || (!!appid && oneAtATime.busy(appid));", "disabled={working || fpsDraft !== undefined || unloaded || (!ev",
    "const unloaded = !!(info as any).unloaded;", "const note = unloaded ? undefined :", "{improve && !unloaded && (",
    "const evStale = !!ev && (fpsDraft !== undefined || unloaded ||", "const evNow = fpsDraft === undefined && !unloaded ?", "ev: unloaded ? null : ev, whose", "    tries.game();\n"])
    if (index.split(x).length !== 2) throw new Error(`not there, or twice: ${x}`);
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
