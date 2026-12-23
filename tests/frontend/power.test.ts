// The power limit as it's shown and as it's written (src/power.ts, plan block 04), from what the backend proposes
// (fixtures/power_parts.json, made by tests/test_recommendation.py): node --experimental-strip-types tests/frontend/power.test.ts
import { readFileSync } from "node:fs";
import * as O from "../../src/optimize.ts";
import { liveLimit, powerOrder, powerView } from "../../src/power.ts";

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
  eq(powerView(null, null, null), { rec: null, auto: false, fps: null, now: null, todo: false, theirs: false }, "nothing arrived yet");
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
