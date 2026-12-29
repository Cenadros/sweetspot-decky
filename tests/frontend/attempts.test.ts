// Picking a priority and waiting for its answer, as the panel does it (src/attempts.ts), with a clock of the test's own: nothing here waits for real.
// doPickGoal and doFpsTarget are src/index.tsx's, compiled on the spot as it's written there; the looks, the loads and the summary are the panel's own modules.
// Made-up games. Run: node --experimental-strip-types tests/frontend/attempts.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { attempts, LATE_MS } from "../../src/attempts.ts";
import { firstScreen, ofThis } from "../../src/firstscreen.ts";
import { loadGame, perGame } from "../../src/loads.ts";
import { looks } from "../../src/looks.ts";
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
const PICK = ts.transpileModule(piece("  const doPickGoal = async", "  // \"Lower to N FPS\" from a card"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None } }).outputText;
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
  const s = { steam: 1, appid: 1, whose: "A", idx: 1, picked: false, ev: null as any, sent: -1, target: 60, draft: undefined as number | null | undefined };
  const answer = (appid: number, goal: string, target = 60) => { const e = structuredClone(REAL); return { ...e, goal, whose: appid === 1 ? "A" : "B", perf: { ...e.perf, target } }; };
  let again = false, drawing = false;
  const tries = attempts(() => { again = true; if (!drawing) draw(); }, clock);
  const send = looks(), loads = perGame();
  const onView = () => [s.appid, s.whose, PRESETS[s.idx], s.target, s.draft].join("|");
  const stale = () => !!s.ev && (s.draft !== undefined || !ofThis(s.ev, s.whose, PRESETS[s.idx], s.target)); // (evStale: with no answer at all there's no summary)
  const screen = () => firstScreen({ ev: s.ev, whose: s.whose, goal: PRESETS[s.idx], fps: s.target, saving: s.draft !== undefined, live: null, button: null, only: "", lower: null, copies: false, running: false, working: false,
    late: stale() && tries.late(onView()), dec: String }).why.at(-1)!.key;
  function draw() { // what Content does after each change: src/index.tsx, "unanswered" and "panelToSend"
    drawing = true;
    do {
      again = false;
      const x = screen();
      if (told.at(-1) !== x) told.push(x); // all that's been on screen, not only what's left
      tries.see(stale() ? onView() : null);
      if (!tries.saving() && s.sent !== tries.now()) {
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
      if (!s.picked || fresh) s.idx = PRESETS.indexOf(g.goal);
      draw();
    });
  const order = (_a: number, _w: string | null, _n: string, args: unknown[]) => new Promise<any>((ok, no) => saves.push({ of: String(args[0]), ok: (out) => ok({ done: true, out }), no: () => no(new Error("made up")) }));
  const fps = { timer: { current: undefined }, seq: { current: 0 }, hold: { current: 0 } };
  const acts = () => new Function("tries", "presetIdx", "userPicked", "setUserPicked", "setPresetIdx", "PRESETS", "ordersOn", "order", "info", "appid", "currentAppId", "shownWhose", "sayRefused", "toaster", "t", "reload", "setFpsDraft", "fpsTimer", "fpsSeq", "fpsHold", "setTimeout", "clearTimeout", `${PICK}; return { doPickGoal, doFpsTarget };`)(
      tries, s.idx, s.picked, (x: boolean) => { s.picked = x; }, (i: number) => { s.idx = i; }, PRESETS, ordersOn, order, { whose: s.whose }, s.appid, () => s.steam, { get current() { return s.whose; } },
      () => toasts.push("refused"), { toast: () => toasts.push("error") }, (k: string) => k, reload, (x: any) => { s.draft = x; draw(); }, fps.timer, fps.seq, fps.hold, clock.set, clock.clear);
  const pick = async (goal: string) => {
    const done = acts().doPickGoal(goal);
    draw();
    await settle();
    return done as Promise<void>;
  };
  return {
    s, saves, asked, gets, toasts, told, kept, tries, pass, answer, screen, timers, reload,
    /** The slider moves */
    slide: (n: number) => { acts().doFpsTarget(n); draw(); return settle(); },
    pick: (g: string) => { void pick(g); return settle(); },
    save: async (i: number, x: unknown) => { saves[i].ok(x); await settle(); },
    say: async (i: number, e: any) => { asked[i].ok(e); await settle(); },
    load: async (i: number, appid: number, goal: string, target = 60) => { gets[i].ok({ goal, target, eval: answer(appid, goal, target) }); await settle(); },
    /** Steam shows the second game; the panel, once it notices */
    other: async () => { s.steam = 2; },
    noticed: async () => { Object.assign(s, { appid: 2, whose: "B", picked: false, idx: 1, ev: answer(2, "equilibrado") }); tries.game(); draw(); await settle(); },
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

await test("a target that was kept, and whose data take long: no error's said, and it stays", async () => {
  const p = panel();
  await p.start();
  await p.slide(40), await p.pass(600), await p.save(0, true), await p.pass(LATE_MS);
  eq([p.s.draft, p.toasts, p.gets.length, p.screen()], [40, [], 2, LATE]);
  await p.load(1, 1, "equilibrado", 40);
  eq([p.s.draft, p.s.target, p.screen()], [undefined, 40, HOLDS], "the first load may never end");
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
    "unanswered.current = onView;", "const late = evStale && tries.late(onView);", "!(info.gfx_pending && !info.running) && !tries.saving() &&", "    const hold = tries.hold();\n", "      tries.begin(); // (its time is its answer's: applying it may have taken longer)\n      setBusy(false);\n", "    tries.game();\n"])
    if (index.split(x).length !== 2) throw new Error(`not there, or twice: ${x}`);
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
