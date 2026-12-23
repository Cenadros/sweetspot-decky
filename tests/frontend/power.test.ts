// The power limit as it's shown and as it's written (src/power.ts, plan block 04), from what the backend proposes
// (fixtures/power_parts.json, made by tests/test_recommendation.py): node --experimental-strip-types tests/frontend/power.test.ts
import { readFileSync } from "node:fs";
import * as O from "../../src/optimize.ts";
import { claim, liveLimit, powerOrder, powerView } from "../../src/power.ts";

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

/** Power Control, and the backend's rule for whose a limit is (main.py, _same_limit). answers: what each write does: "no", refused at
 * once; "half", its first step taken and then refused; "never", not answered; "late", answered true and not to be read for a while;
 * a number, taken and left at that. reads: whether each look is answered. */
function control(answers: (string | number)[], o: { start?: any; left?: any; reads?: boolean[]; lateFor?: number } = {}) {
  const w: any = {
    pc: { own: true, watts: 15, auto: false, targetFps: null, min: 7, max: 25, maxAc: 30, ...o.start },
    left: o.left === undefined ? { watts: 15, fps: null } : o.left, intent: null, wrote: [] as number[], noted: [] as any[], then: null as any, in: 0,
  };
  const read = async () => {
    if (w.then && w.in-- <= 0) { w.pc = w.then; w.then = null; }
    return (o.reads?.shift() ?? true) ? { ...w.pc } : null;
  };
  const same = (l: any, h: any) => !!l && (h.auto ? l.fps > 0 && l.fps === h.targetFps : l.fps == null && l.watts === h.watts);
  const ours = () => w.pc.own && same(w.left, w.pc);
  const make = (watts: number, fps: number | null, live = () => true) => claim({
    intend: async (l) => { w.intent = l; return true; }, own: async (l) => { w.left = l; w.noted.push(l); return true; }, read, live, sleep: async () => {},
    write: async (accepted) => {
      const a = answers.shift() ?? watts, was = w.pc;
      if (a === "never") return new Promise<boolean>(() => {});
      if (a === "no") return false;
      if (a === "half") { accepted(); w.pc = { ...was, own: true, auto: false, targetFps: null }; return false; }
      const to = { ...was, own: true, watts: a === "late" ? watts : a, auto: fps != null, targetFps: fps };
      accepted(); accepted();
      w.wrote.push(to.watts);
      if (a === "late") { w.then = to; w.in = o.lateFor ?? 2; } else w.pc = to;
      return true;
    },
  }, watts, fps);
  /** The player sets a limit of their own afterwards. */
  const player = (watts: number, fps: number | null = null) => { w.pc = { ...w.pc, own: true, watts, auto: fps != null, targetFps: fps }; return ours(); };
  return { w, make, ours, player, same };
}
const L = (watts: number, fps: number | null = null) => ({ watts, fps });

await test("never written: what was asked for isn't SweetSpot's, and what it had left still is", async () => {
  let looks = 0;
  const cases: [string, any, () => boolean][] = [
    ["cancelled before", control([]), () => false], ["cancelled once noted", control([]), () => ++looks < 2], ["refused", control(["no"]), () => true],
  ];
  for (const [name, c, live] of cases) {
    eq([await c.make(22, null, live).write(), c.w.wrote, c.w.left, c.w.intent, c.ours()], [false, [], L(15), null, true], name);
    eq([c.player(22), c.player(18), c.player(15)], [false, false, true], name + ": the player's own 22 afterwards is theirs");
  }
  const c = control([], { reads: [false] });
  eq([await c.make(22, null).write(), c.w.left], [false, L(15)], "what's there can't be read: not written");
  const none = control(["no"], { start: { own: false, watts: 20 }, left: null });
  eq([await none.make(22, null).write(), none.w.left, none.player(22)], [false, null, false]);
});

await test("written and read there: that one and no other", async () => {
  const c = control([]);
  eq([await c.make(22, null).write(), c.w.noted, c.ours(), c.w.intent], [true, [L(22)], true, null]);
  eq([c.player(15), c.player(22)], [false, true], "the one from before isn't its own any more");
  const part = control([25]);
  eq([await part.make(30, null).write(), part.w.noted, part.ours()], [true, [L(25)], true], "25 of 30, unplugged: what Power Control keeps");
  const auto = control([9], { left: L(15), start: {} });
  eq([await auto.make(9, 40).write(), auto.w.noted, auto.player(12, 40), auto.player(12, 60)], [true, [L(9, 40)], true, false], "by its target");
});

await test("an old look after it's taken proves nothing, and doesn't keep both", async () => {
  const c = control(["late"], { lateFor: 3 }), op = c.make(22, null);
  eq([await op.write(), c.w.noted, c.ours()], [true, [L(22)], true], "read a moment later");
  const d = control(["late"], { lateFor: 99 }), late = d.make(22, null);
  eq([await late.write(), d.w.left, d.w.intent], [true, L(15), L(22)], "not seen: still only an intention");
  d.w.pc = { ...d.w.pc, watts: 22 };
  eq([await late.seen({ ...d.w.pc }), d.w.left, d.w.intent], [true, L(22), null], "seen while it's being confirmed");
  const e = control(["late"], { lateFor: 99 }), over = e.make(22, null);
  await over.write();
  await over.end();
  e.w.then = null;
  eq([e.player(22), await over.seen({ ...e.w.pc }), e.w.left], [false, false, L(15)], "over: a 22 from then on is the player's");
});

await test("half written: only what its first step leaves; something else there is the player's", async () => {
  const c = control(["half"], { start: { auto: true, watts: 9, targetFps: 40 }, left: L(9, 40) });
  eq([await c.make(15, null).write(), c.w.noted, c.ours()], [false, [L(9)], true], "its Auto-TDP off, at the watts it had");
  const none = control(["half"], { start: { own: false, watts: 20 }, left: null });
  eq([await none.make(22, null).write(), none.w.noted, none.ours()], [false, [L(20)], true], "a profile of its own, just made with everybody's watts");
  // Power Control keeps it and then can't apply it: "no", and it's there all the same
  const k = control([]);
  const op_ = (c_: any, watts: number, fps: number | null, to: any) => claim({ ...deps(c_), write: async (accepted: () => void) => { accepted(); c_.w.pc = { ...c_.w.pc, own: true, ...to }; return false; } }, watts, fps);
  const deps = (c_: any) => ({ intend: async () => true, own: async (l: any) => { c_.w.left = l; return true; }, read: async () => ({ ...c_.w.pc }), live: () => true, sleep: async () => {} });
  eq([await op_(k, 22, null, { watts: 22 }).write(), k.w.left, k.ours()], [false, L(22), true]);
  const a40 = control([], { start: { auto: true, watts: 9, targetFps: 60 }, left: L(9, 60) });
  eq([await op_(a40, 15, 40, { targetFps: 40 }).write(), a40.w.left, a40.ours()], [false, L(9, 40), true], "its Auto-TDP, already at the new target");
  const odd = control([]);
  eq([await op_(odd, 22, null, { watts: 18 }).write(), odd.ours()], [false, false], "anything else is the player's");
  const h = { own: true, auto: false, targetFps: null, min: 7, max: 25, maxAc: 30 };
  for (const watts of [18, 21, 29]) { // the player moves it just then
    const p = control([watts]);
    eq([await p.make(22, null).write(), p.w.left, p.ours()], [true, L(15), false], `${watts}`);
  }
  const m = control([22]), op = m.make(22, null);
  eq(await op.seen({ ...h, watts: 22 }), false, "nothing proves anything before it's written");
});

await test("whoever asked leaves while it's still being looked at: what it proves counts", async () => {
  let go = () => {};
  const c = control([]), slow = new Promise<void>((x) => { go = x; });
  let n = 0;
  const op = claim({
    intend: async (l) => { c.w.intent = l; return true; }, own: async (l) => { c.w.left = l; return true; }, live: () => true, sleep: async () => {},
    read: async () => { if (++n === 2) await slow; return { ...c.w.pc }; }, write: async (accepted) => { accepted(); c.w.pc = { ...c.w.pc, watts: 22 }; return true; },
  }, 22, null);
  const w = op.write();
  for (let i = 0; i < 5; i++) await new Promise((x) => setImmediate(x));
  await op.end();
  eq(c.w.intent, L(22), "not over yet");
  go();
  eq([await w, c.w.left, c.ours()], [true, L(22), true]);
  await new Promise((x) => setImmediate(x));
  eq(c.w.intent, null);
});

await test("never answered: no right over anything; what was there goes on being whose it was", async () => {
  const c = control(["never"]), op = c.make(22, null);
  let r: any = "waiting";
  void op.write().then((x) => { r = x; });
  for (let i = 0; i < 10; i++) await new Promise((x) => setImmediate(x));
  eq([r, c.w.left, c.ours()], ["waiting", L(15), true]);
  eq([await op.seen({ ...c.w.pc, watts: 22 }), c.player(22)], [false, false], "a 22 there may be the player's");
});

await test("refused and then taken, with an order waiting: written once, its own all along", async () => {
  for (const no of [["no"], ["no", "no", "no"], ["late"]]) {
    const c = control([...no], { lateFor: 5 });
    let q: any = { key: "7", watts: 22, fps: null, req: "a" }, op: any;
    const r = await O.pushWaiting({
      // as tdp_pending_now: the player's limit ends it, unless it's this very order being written
      waiting: async () => { const h = c.w.pc; if (q && h.own && !c.ours() && !(c.same(c.w.intent, h) && h.watts === q.watts)) q = null; return q; },
      here: () => true, running: () => true, write: (x, live) => (op = c.make(x.watts, x.fps ?? null, live)).write(), sleep: async () => {},
      read: async () => { const h = c.w.then && c.w.in-- <= 0 ? (c.w.pc = c.w.then, c.w.then = null, c.w.pc) : c.w.pc; await op?.seen({ ...h }); return { watts: h.watts, fps: h.targetFps }; },
      done: async () => { q = null; return true; }, tried: async () => {},
    }, 7, 20);
    eq([r?.result.state, c.w.wrote, c.ours(), q, c.w.left], ["applied", [22], true, null, L(22)], no.join());
  }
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
