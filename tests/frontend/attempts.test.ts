// Picking a priority and waiting for its answer, as the panel does it (src/attempts.ts), with a clock of the test's own: nothing here waits for real.
// doPickGoal, doFpsTarget, doLowerNow and doFpsCap are src/index.tsx's, compiled on the spot as it's written there; the looks, the loads and the summary are the panel's own modules.
// Made-up games. Run: node --experimental-strip-types tests/frontend/attempts.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { attempts, LATE_MS } from "../../src/attempts.ts";
import { firstScreen, ofThis } from "../../src/firstscreen.ts";
import { applyFpsCap } from "../../src/fpscap.ts";
import { loadGame, perGame } from "../../src/loads.ts";
import { lowerTo } from "../../src/lower.ts";
import { looks } from "../../src/looks.ts";
import * as O from "../../src/optimize.ts";
import { ordersOn } from "../../src/orders.ts";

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
const PICK = compiled(piece("  const doPickGoal = async", "  // \"Lower to N FPS\" from a card"));
const LOWER = compiled(piece("  const doFpsCap = async", "  // Optimize: graphics (now") + piece("  const doLowerNow = ", "  // After a restore the FPS limit"));
const REAL = JSON.parse(readFileSync(new URL("./fixtures/first_screen.json", import.meta.url), "utf8")).meets;

const PRESETS = ["bateria", "equilibrado", "calidad"];
const settle = async () => { for (let i = 0; i < 40; i++) await Promise.resolve(); };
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
  let again = false, drawing = false;
  const tries = attempts(() => { again = true; if (!drawing) draw(); }, clock);
  const once = O.once(), did: string[] = [];
  const send = looks(), loads = perGame();
  const onView = () => [s.appid, s.whose, PRESETS[s.idx], s.target, s.draft].join("|");
  const unloaded = () => s.unloaded && (!ofThis(s.ev, s.whose, PRESETS[s.idx], s.target) || s.ev.state.actions.some((a: any) => a.parts?.includes("graphics")));
  const stale = () => !!s.ev && (s.draft !== undefined || unloaded() || !ofThis(s.ev, s.whose, PRESETS[s.idx], s.target)); // (evStale: with no answer at all there's no summary)
  const screen = () => firstScreen({ ev: unloaded() ? null : s.ev, whose: s.whose, goal: PRESETS[s.idx], fps: s.target, saving: s.draft !== undefined, live: null, button: null, only: "", lower: null, copies: false, running: false, working: s.busy || once.busy(s.appid),
    late: stale() && tries.late(onView()), dec: String }).why.at(-1)!.key;
  function draw() { // what Content does after each change: src/index.tsx, "unanswered" and "panelToSend"
    drawing = true;
    do {
      again = false;
      const x = screen();
      if (told.at(-1) !== x) told.push(x); // all that's been on screen, not only what's left
      tries.see(stale() ? onView() : null);
      if (!s.waiting && !tries.saving() && s.sent !== tries.now()) {
        const n = (s.sent = tries.now()), of = s.appid;
        void send({ appid: of, whose: s.whose }, async () => true, () => new Promise<any>((ok, no) => asked.push({ of: PRESETS[s.idx], ok, no: () => no(new Error("made up")) })), {
          current: () => s.steam, shown: () => s.whose, saved: () => {}, again: async () => true, ev: (e) => { if (tries.is(n)) { s.ev = e; draw(); } } });
      }
    } while (again);
    drawing = false;
  }
  const reload = (appid: number, fresh = false, n = tries.now()) => loadGame<any, any, any>(loads, {
    game: () => new Promise((ok, no) => gets.push({ of: String(appid), ok, no: () => no(new Error("made up")) })), details: async () => null, tools: async () => [], saved: async () => false }, () => s.steam, appid, fresh, ({ g }) => {
      if (tries.is(n)) s.ev = g.eval;
      if (g.target) s.target = g.target;
      s.unloaded = false;
      if (!s.picked || fresh) s.idx = PRESETS.indexOf(g.goal);
      draw();
    });
  const order = (_a: number, _w: string | null, _n: string, args: unknown[]) => new Promise<any>((ok, no) => saves.push({ of: String(args[0]), ok: (out) => ok({ done: true, out }), no: () => no(new Error("made up")) }));
  const fps = { timer: { current: undefined }, seq: { current: 0 }, hold: { current: 0 }, kept: { current: 0 } };
  const setInfo = (f: (i: any) => any) => { const i = f({ whose: s.whose, fps_target: s.target, unloaded: s.unloaded }); s.target = i.fps_target ?? 60; s.unloaded = !!i.unloaded; draw(); }; // (60: the priority's own)
  const acts = () => new Function("tries", "presetIdx", "userPicked", "setUserPicked", "setPresetIdx", "PRESETS", "ordersOn", "order", "info", "appid", "currentAppId", "shownWhose", "sayRefused", "toaster", "t", "reload", "setFpsDraft", "fpsTimer", "fpsSeq", "fpsHold", "fpsKept", "setInfo", "setTimeout", "clearTimeout", `${PICK}; return { doPickGoal, doFpsTarget };`)(
      tries, s.idx, s.picked, (x: boolean) => { s.picked = x; }, (i: number) => { s.idx = i; }, PRESETS, ordersOn, order, { whose: s.whose }, s.appid, () => s.steam, { get current() { return s.whose; } },
      () => toasts.push("refused"), { toast: () => toasts.push("error") }, (k: string) => k, reload, (x: any) => { s.draft = x; draw(); }, fps.timer, fps.seq, fps.hold, fps.kept, setInfo, clock.set, clock.clear);
  const pick = async (goal: string) => {
    const done = acts().doPickGoal(goal);
    draw();
    await settle();
    return done as Promise<void>;
  };
  const wait = (ms: number) => new Promise<void>((ok) => void clock.set(ok, ms));
  /** "Lower to N FPS", all it applies made up, on a game that's open and has an Auto-TDP. ms: how long each order takes; seen: when the watts and the limit
   * are read in place (8 s are waited for each) */
  const lower = async (n: number, o: { ms: number; seen: number; kept?: boolean }) => {
    const at = now, id = s.appid, whose = s.whose, there = () => now - at > o.seen;
    const said = async (_a: number, _w: string | null, name: string) => (did.push(name), await wait(o.ms), { done: true, out: o.kept !== false || name !== "set_fps_target" });
    const env: Record<string, unknown> = { oneAtATime: once, ordersOn, order: said, info: { whose, running: true }, appid: id, fpsTimer: fps.timer, fpsSeq: fps.seq, fpsHold: fps.hold, fpsKept: fps.kept, tries, preset: PRESETS[s.idx], lowerTo, O, reload, applyFpsCap,
      onScreen: { get appid() { return s.appid; }, get whose() { return s.whose; }, get preset() { return PRESETS[s.idx]; } },
      setFpsDraft: (x: any) => { s.draft = x; draw(); }, setBusy: (x: boolean) => { s.busy = x; draw(); },
      pdc: { own: true, auto: true, watts: 15 }, power: { known: true, mine: true }, liveLimit: () => null, capOk: true, autoNow: null, autoTarget: (_p: unknown, f: number) => f,
      powerDeps: () => ({ write: async () => (did.push("watts"), await wait(o.ms), true), read: async () => (there() ? { watts: 15, fps: n } : { watts: 15, fps: 60, waiting: true }), sleep: wait }),
      gameStatus: async () => ({ eval: { config: { fps_limit: there() ? { current: n, applied: true } : { current: 60, applied: true, wait: "confirm" } } } }),
      sayRefused: () => toasts.push("refused"), sayResult: () => toasts.push("failed part"), appName: String, toaster: { toast: () => toasts.push("error") }, t: (k: string) => k };
    void new Function(...Object.keys(env), `${LOWER}; return doLowerNow;`)(...Object.values(env))(n);
    draw();
    await settle();
  };
  /** Till it has applied it all, and the game's data are being loaded again */
  const applied = async () => {
    for (let i = 0; i < 400 && s.busy; i++) await pass(100);
    if (s.busy) throw new Error("it never ended");
  };
  return {
    /** Optimize can be pressed */
    ready: () => !s.busy && !once.busy(s.appid) && s.draft === undefined && !unloaded(),
    shown: () => (s.draft !== undefined ? s.draft : s.target),
    lower, applied, did, time: () => now,
    /** The second game as Content comes to it: nothing of it is there till its data are loaded. waiting: it's closed and has graphics to be applied, so it isn't asked about */
    comes: async (waiting = false) => {
      s.steam = 2;
      Object.assign(s, { appid: 2, whose: "B", picked: false, idx: 1, ev: null, target: 60, draft: undefined, waiting, unloaded: false });
      fps.seq.current++;
      clock.clear(fps.timer.current as any);
      tries.game();
      void reload(2, true);
      draw();
      await settle();
    },
    s, saves, asked, gets, toasts, told, kept, tries, pass, answer, screen, timers, reload,
    /** The slider moves */
    slide: (n: number) => { acts().doFpsTarget(n); draw(); return settle(); },
    pick: (g: string) => { void pick(g); return settle(); },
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

await test("a kept target whose data never come: its own answer is enough for the limits, and one for the target before isn't", async () => {
  const p = await kept(), n = p.asked.length - 1;
  await p.say(n, p.answer(1, "equilibrado", 60));
  eq([p.shown(), p.ready(), p.told.at(-1)], [40, false, WAITING]);
  const q = await kept();
  await q.say(q.asked.length - 1, q.answer(1, "equilibrado", 40));
  eq([q.shown(), q.ready(), q.screen()], [40, true, HOLDS], "nothing there comes from the game's data");
  await q.pass(LATE_MS * 4);
  eq([q.shown(), q.ready(), q.screen(), q.saves.length, q.toasts, q.timers.size], [40, true, HOLDS, 1, [], 0]);
});

await test("a kept target with graphics to be applied: those on screen are of the one before, so it waits for its data", async () => {
  const p = await kept(), at = p.told.length - 1;
  const e = p.answer(1, "equilibrado", 40), g = { ...e, state: { ...e.state, code: "not_optimized", actions: [{ id: "optimize", parts: ["graphics", "power"] }] }, perf: { ...e.perf, verdict: null, evidence: "no_session_yet", seen: null } };
  await p.say(p.asked.length - 1, g);
  eq([p.shown(), p.ready(), p.told.slice(at)], [40, false, [WAITING]], "nor is its button said to be next");
  await p.pass(LATE_MS);
  eq([p.ready(), p.screen()], [false, LATE], "and it isn't waited for in silence");
  void p.reload(1); // (the menu, opened again)
  await settle();
  p.gets.at(-1)!.ok({ goal: "equilibrado", target: 40, eval: g });
  await settle();
  eq([p.shown(), p.ready(), p.screen() === LATE, p.saves.length], [40, true, false, 1]);
  const q = await kept();
  await q.say(q.asked.length - 1, { ...g, state: { ...g.state, actions: [{ id: "optimize", parts: ["power", "fps_limit"] }] } });
  eq([q.shown(), q.ready()], [40, true], "the watts and the FPS limit do come with the answer");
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
  await p.say(p.asked.length - 1, p.answer(1, "equilibrado", 60));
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

await test("not kept, late, after another pick: the last one stands", async () => {
  const p = panel();
  await p.start();
  await p.pick("calidad"), await p.pick("bateria");
  await p.save(1, true), await p.save(0, false);
  eq([PRESETS[p.s.idx], p.toasts, p.gets.length], ["bateria", ["error"], 0]);
  await p.say(p.asked.length - 1, p.answer(1, "bateria"));
  eq(p.screen(), HOLDS);
});

await test("the panel closes: no time is left running", async () => {
  const p = panel();
  await p.start(), await p.pick("calidad");
  eq(p.timers.size, 2, "the answer's and the save's");
  p.tries.stop();
  eq(p.timers.size, 0);
});

await test("the panel is wired to it", () => { // (what this file's own panel stands for)
  for (const x of ["useEffect(() => tries.see(unanswered.current));", "useEffect(() => tries.stop, []);", "if (tries.is(attempt)) setEv(e);", "if (other || tries.is(attempt)) setEv(g.eval ?? null);",
    "unanswered.current = onView;", "const late = evStale && tries.late(onView);", "!(info.gfx_pending && !info.running) && !tries.saving() &&", "    const hold = tries.hold();\n",
    "if (fpsDraft !== undefined || unloaded) return;", "const working = busy || (!!appid && oneAtATime.busy(appid));", "disabled={working || fpsDraft !== undefined || unloaded || (!ev",
    "const unloaded = !!(info as any).unloaded && (!ofThis(ev, info.whose, preset, recFps) || ev!.state.actions.some((a) => !!a.parts?.includes(\"graphics\")));",
    "const evStale = !!ev && (fpsDraft !== undefined || unloaded ||", "const evNow = fpsDraft === undefined && !unloaded ?", "ev: unloaded ? null : ev, whose", "    tries.game();\n"])
    if (index.split(x).length !== 2) throw new Error(`not there, or twice: ${x}`);
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
