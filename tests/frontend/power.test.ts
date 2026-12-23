// The power limit as it's shown and as it's written (src/power.ts, plan block 04), from what the backend proposes
// (fixtures/power_parts.json, made by tests/test_recommendation.py): node --experimental-strip-types tests/frontend/power.test.ts
import { readFileSync } from "node:fs";
import * as O from "../../src/optimize.ts";
import { claimed, liveLimit, powerOrder, powerView } from "../../src/power.ts";

let passed = 0, failed = 0;
const eq = (a: unknown, b: unknown, m = "") => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${m}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`); };
async function test(name: string, f: () => unknown) {
  try { await f(); passed++; console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n${(e as Error).stack}`); }
}
const cases: any[] = JSON.parse(readFileSync(new URL("./fixtures/power_parts.json", import.meta.url), "utf8"));
const of = (name: string) => { const c = cases.find((x) => x.name === name); return powerView(c.part, c.live, c.pending); };

await test("what's shown is what's written, or nothing is and it says why", () => {
  for (const c of cases) {
    const v = powerView(c.part, c.live, c.pending), order = powerOrder(v);
    if (order) eq([order.watts, order.fps], [v.rec, v.auto ? v.fps : null], c.name);
    if (order) eq([order.watts, order.fps, c.part.blocked], [c.part.value, c.part.fps, null], c.name + ": as proposed");
    if (c.part.blocked) eq([v.rec, order], [null, null], c.name);
    eq(v.theirs, c.part.blocked === "player_limit", c.name);
    if (!c.live?.writable) eq(order, null, c.name);
  }
});

await test("each way of having the power", () => {
  const O_ = (n: string) => { const o = powerOrder(of(n)); return o && [o.watts, o.fps]; };
  const want: Record<string, unknown> = {
    "no limit of its own": [15, null], "SweetSpot's, another": [15, null], "SweetSpot's, in place": null, "the player's": null, "the player's, the same": null,
    "everybody's Auto-TDP": [15, 40], "SweetSpot's Auto-TDP, another target": [15, 40], "SweetSpot's Auto-TDP, in place": null, "the player's Auto-TDP": null,
    "waiting for the launch": null, "waiting, another": [15, null], "tried with it open": [15, null], "Auto-TDP waiting": null,
    "fixed waiting, Auto-TDP wanted": [15, 40], "nothing may be written": null, "no power control": null, "nothing known": null,
  };
  eq(cases.map((c) => c.name).sort(), Object.keys(want).sort());
  for (const [n, w] of Object.entries(want)) eq(O_(n), w, n);
  eq([of("the player's").now, of("the player's").rec], [18, null], "theirs is shown, and it's the one there");
  eq(powerView(null, null, null), { rec: null, auto: false, fps: null, now: null, todo: false, theirs: false, known: false, mine: false }, "nothing arrived yet");
});

await test("written, it's in place: pressing again writes nothing", () => {
  for (const c of cases) {
    const o = powerOrder(powerView(c.part, c.live, c.pending));
    if (!o) continue;
    const after = { ...c.live, own: true, watts: o.watts, auto: o.fps != null, targetFps: o.fps };
    eq(powerOrder(powerView(c.part, after, null)), null, c.name);
  }
  eq(liveLimit({ own: true, watts: 15, auto: true, targetFps: 40, writable: true, running: true }), { own: true, current: 15, auto: true, fps: 40 });
});

await test("the panel decides nothing about the watts on its own", () => {
  const src = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
  for (const x of ["tdp_tuned &&", "labFor", "keepMine", "measured.suggest <", "tdpMeasuredApplies"]) eq(src.includes(x), false, x);
});

await test("whose what's written will be: SweetSpot's, unless the one there is the player's, matching or not", () => {
  const mine = Object.fromEntries(cases.map((c) => [c.name, powerView(c.part, c.live, c.pending).mine]));
  for (const c of cases) eq(mine[c.name], !c.part.own || c.part.by === "sweetspot", c.name);
  eq([mine["the player's"], mine["the player's, the same"], mine["the player's Auto-TDP"], mine["SweetSpot's, another"], mine["everybody's Auto-TDP"]],
    [false, false, false, true, true]);
});

/** Power Control, and the backend's rule for whose a limit is. answers: what each write does ("no", "late": refused; a number: that's
 * what it makes of it). */
function control(answers: (string | number)[], o: { reads?: boolean[]; start?: any } = {}) {
  const w: any = { pc: o.start ?? { own: true, watts: 12, auto: false, targetFps: null }, left: [{ watts: 12, fps: null }], wrote: [] as number[], said: [] as string[] };
  const read = async () => ((o.reads?.shift() ?? true) ? { ...w.pc } : null);
  const ours = () => !w.pc.own || w.left.some((x: any) => (w.pc.auto ? x.fps === w.pc.targetFps : x.fps == null && x.watts === w.pc.watts));
  const write = (watts: number, fps: number | null, live = () => true) => claimed({
    note: async (l, sure) => { w.left = sure ? l : [...w.left, ...l]; return true; }, read, live, sleep: async () => {},
    write: async () => {
      const a = answers.shift() ?? watts;
      if (a === "auto_off") { w.pc = { ...w.pc, own: true, auto: false, targetFps: null }; return false; } // only its first step went through
      if (typeof a === "string") return a === "unknown" ? "unknown" : false;
      w.wrote.push(a); w.pc = { own: true, watts: a, auto: fps != null, targetFps: fps };
      return true;
    },
  }, watts, fps);
  return { w, write, ours };
}

await test("refused, or answered late: what SweetSpot had left there goes on being its own, and the order goes on", async () => {
  for (const no of [["no"], ["no", "no", "no"], ["unknown"]]) {
    const c = control([...no]);
    let q: any = { key: "7", watts: 22, fps: null, req: "a" };
    const r = await O.pushWaiting({
      waiting: async () => { if (!q) return null; if (!c.ours()) { q = null; return null; } return q; }, // as tdp_pending_now
      here: () => true, running: () => true, write: (x, live) => c.write(x.watts, x.fps ?? null, live), sleep: async () => {},
      read: async () => ({ watts: c.w.pc.watts, fps: c.w.pc.targetFps }), done: async () => { q = null; return true; }, tried: async () => {},
    }, 7, 20);
    if (no[0] === "unknown") eq([r?.result.state, c.ours(), q?.watts], ["pending", true, 22], "not answered: it may land, and it's not lost");
    else eq([r?.result.state, c.w.wrote, c.ours(), q, c.w.left], ["applied", [22], true, null, [{ watts: 22, fps: null }, { watts: 22, fps: null }]], no.join());
  }
});

await test("only half written, taken in part, or not read back: still SweetSpot's", async () => {
  let c = control(["auto_off"], { start: { own: true, watts: 9, auto: true, targetFps: 40 } });
  c.w.left = [{ watts: 15, fps: 40 }];
  eq([await c.write(15, null), c.w.pc.auto, c.ours()], [false, false, true], "its Auto-TDP off, and then refused");
  c = control([25]);
  eq([await c.write(30, null), c.ours(), c.w.left], [true, true, [{ watts: 30, fps: null }, { watts: 25, fps: null }]]);
  c = control([25], { reads: [true, false, false, true] });
  eq([await c.write(30, null), c.ours()], [true, true], "read back at the third look");
  c = control([], { reads: [false] });
  eq([await c.write(22, null), c.w.wrote], [false, []], "what's there can't be read: not written");
  c = control([]);
  eq([await c.write(22, null, () => false), c.w.wrote, c.ours()], [false, [], true], "its turn was over");
});

/** Power Control with an order waiting, that can't be told where it's played until `at` (the number of looks). */
function late(at: number) {
  let looks = 0;
  const w: any = { q: { key: "7", watts: 13, fps: null, req: "a" }, held: 15, wrote: [] as number[], told: 0, ends: [] as unknown[] };
  let push: (a: number) => Promise<void>;
  const deps: O.PushDeps = {
    waiting: async () => {
      if (++looks === at) { w.told++; void push(7); } // the backend says so as soon as it's known, once
      if (looks < at) throw new Error("the screen or the charger can't be read");
      return w.q;
    },
    here: () => true, running: () => true, sleep: async () => {},
    write: async (x) => { w.wrote.push(x.watts); w.held = x.watts; return true; },
    read: async () => ({ watts: w.held, fps: null }),
    done: async (_a, x) => { const it = w.q?.req === x.req; if (it) w.q = null; return it; },
    tried: async () => {},
  };
  push = O.oneMore(async (a) => { w.ends.push((await O.pushWaiting(deps, a, 20))?.result.state ?? null); });
  return { w, push };
}

await test("it can be read again just as the wait ends: the order is taken up, and written once", async () => {
  // (twenty tries, one look each while it isn't known: the last ones are where it was lost. 21: known once it had given up)
  for (let at = 1; at <= 21; at++) {
    const { w, push } = late(at);
    await push(7);
    if (at === 21) { eq([w.wrote, w.told], [[], 0], "given up"); await push(7); }
    for (let i = 0; i < 20; i++) await new Promise((r) => setImmediate(r));
    eq([w.wrote, w.q, w.held], [[13], null, 13], `look ${at}`);
  }
});

await test("asked for many times while it runs: once more, never two at once nor twice the same order", async () => {
  let on = 0, most = 0, n = 0;
  const run = O.oneMore(async () => { n++; most = Math.max(most, ++on); await new Promise((r) => setImmediate(r)); on--; });
  await Promise.all([run(7), run(7), run(7), run(7)]);
  eq([n, most], [2, 1]);
  await Promise.all([run(7), run(8)]);
  eq(n, 4, "each game has its own");
  let k = 0;
  const bad = O.oneMore(async () => { k++; throw new Error("x"); });
  await bad(7); await bad(7);
  eq(k, 2, "an error lets go");
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
