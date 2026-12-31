// What Optimize does, part by part (src/optimize.ts, plan block 02), with fakes: node --experimental-strip-types
// tests/frontend/optimize.test.ts. No Decky, no Steam, no game.
import { readFileSync } from "node:fs";
import * as O from "../../src/optimize.ts";

let passed = 0, failed = 0;
async function test(name: string, f: () => unknown) {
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
const boom = async () => { throw new Error("boom"); };
const ALL: O.Part[] = ["graphics", "power", "fps_limit"];
const plan = (o: Partial<O.Plan> = {}): O.Plan =>
  ({ appid: 7, goal: "bateria", seen: "p1", running: false, parts: ALL, graphics: true, power: { watts: 10, fps: null }, fps: 40, ...o });

/** A console where everything works; o changes a piece. log: what was asked, in order. */
function con(o: Partial<O.Deps> & { held?: (O.Held | "throw")[]; took?: boolean | "later" } = {}) {
  const log: string[] = [], rec: any[] = [];
  let reads = 0, slept = 0;
  const held = o.held ?? [{ watts: 10, fps: null }];
  const deps: O.Deps = {
    still: () => true,
    open: () => false,
    setGoal: async (a, g) => (log.push(`goal ${a} ${g}`), true),
    applyGraphics: async (a, g, s) => (log.push(`gfx ${a} ${g} ${s}`), { ok: true }),
    queueGraphics: async (a, g, s) => (log.push(`queue ${a} ${g} ${s}`), true),
    graphicsAsAsked: async (a, g, s) => (log.push(`as asked ${a} ${g} ${s}`), { ok: true }),
    power: {
      write: async (a, w, f) => (log.push(`power ${a} ${w} ${f}`), o.took ?? true),
      read: async () => { const h = held[Math.min(reads++, held.length - 1)]; if (h === "throw") throw new Error("read"); return h; },
      sleep: async (ms) => { slept += ms; },
    },
    limit: async (a, f) => (log.push(`fps ${a} ${f}`), "confirmed"),
    record: async (a, r) => { rec.push(r); },
    ...o,
  };
  return { deps, log, rec, reads: () => reads, slept: () => slept };
}
const states = (rs: O.Result[]) => Object.fromEntries(rs.map((r) => [r.part, r.when ? `${r.state}:${r.when}` : r.reason ? `${r.state}:${r.reason}` : r.state]));

await test("everything works: applied, in order, for the game and priority on screen", async () => {
  const c = con();
  const rs = await O.runOptimize(c.deps, plan());
  eq(states(rs), { graphics: "applied", power: "applied", fps_limit: "applied" });
  eq(c.log, ["goal 7 bateria", "gfx 7 bateria p1", "power 7 10 null", "fps 7 40"]);
  eq(c.rec, [{ fps_limit: { ok: true }, power: { ok: true } }]);
});

await test("each part failing, refused or with an error, leaves the others' results", async () => {
  const cases: [string, any, any, any][] = [
    ["graphics refused", { applyGraphics: async () => ({ ok: false, code: "write_failed", error: "disk" }) }, { graphics: "failed:write_failed" }, undefined],
    ["graphics error", { applyGraphics: boom }, { graphics: "failed:error" }, { ok: false, reason: "error" }],
    ["graphics no answer", { applyGraphics: async () => null }, { graphics: "failed:write_failed" }, undefined],
    ["power refused", { took: false }, { power: "failed:rejected" }, undefined],
    ["fps failed", { limit: async () => "failed" }, { fps_limit: "failed:rejected" }, undefined],
    ["fps error", { limit: boom }, { fps_limit: "failed:rejected" }, undefined],
    ["record fails", { record: boom }, {}, undefined],
  ];
  for (const [name, o, bad, gfx] of cases) {
    const c = con(o);
    const s = states(await O.runOptimize(c.deps, plan()));
    eq(s, { graphics: "applied", power: "applied", fps_limit: "applied", ...bad }, name);
    if (name !== "record fails") eq(c.rec[0]?.graphics, gfx, name + ": what's recorded");
  }
  const c = con();
  c.deps.power.write = boom; // the write threw: before, everything after it was lost and nothing was said
  eq(states(await O.runOptimize(c.deps, plan())), { graphics: "applied", power: "failed:error", fps_limit: "applied" });
  eq(c.rec, [{ fps_limit: { ok: true }, power: { ok: false, reason: "error" } }]);
});

await test("sent isn't applied: the power limit is read back", async () => {
  const P = async (o: any, fps: number | null = null) => { const c = con(o); return [await O.savePower(c.deps.power, 7, 10, fps), c.reads(), c.slept()] as const; };
  eq((await P({ held: [{ watts: 10, fps: null }] }))[0].state, "applied");
  let [r, n] = await P({ held: [{ watts: 15, fps: null }, null, "throw", { watts: 10, fps: null, waiting: true }, { watts: 10, fps: null }] });
  eq([r.state, n], ["applied", 5], "old value, no answer, error, on its way, there");
  let s;
  [r, n, s] = await P({ held: [{ watts: 10, fps: null, waiting: true }] });
  eq([r.state, r.when, s], ["pending", "confirm", O.CONFIRM_WAIT_MS], "still on its way: waiting, not applied, and it stops asking");
  eq((await P({ held: [{ watts: 25, fps: null }] }))[0], { part: "power", state: "failed", reason: "not_taken" }, "read, and it's another value");
  eq((await P({ held: [null] }))[0].when, "confirm", "it can't be read");
  eq((await P({ held: [{ watts: 10, fps: 40 }] }))[0].reason, "not_taken", "an Auto-TDP still on isn't a fixed limit");
  eq((await P({ held: [{ watts: 14, fps: 40 }] }, 40))[0].state, "applied", "Auto-TDP: its target is there, the watts move");
  eq((await P({ held: [{ watts: 10, fps: 60 }] }, 40))[0].reason, "not_taken", "Auto-TDP with another target");
  [r, n] = await P({ took: "later" });
  eq([r.state, r.when, n], ["pending", "open", 0], "saved for the launch");
  const c = con({ held: [null] });
  await O.runOptimize(c.deps, plan({ parts: ["power"] }));
  eq(c.rec, [], "a wait records nothing: an earlier failure stays");
});

await test("the game open, opened meanwhile, or its queue refused", async () => {
  const open = () => true;
  let c = con({ open });
  eq(states(await O.runOptimize(c.deps, plan({ running: true, parts: ["graphics"] }))), { graphics: "pending:close" });
  eq(c.log[1], "queue 7 bateria p1");
  c = con({ applyGraphics: async () => ({ ok: false, code: "running", error: "close it" }) });
  eq(states(await O.runOptimize(c.deps, plan({ parts: ["graphics"] }))), { graphics: "pending:close" }, "opened since the panel looked");
  for (const q of [async () => false, boom, async () => undefined] as any[]) {
    c = con({ open, queueGraphics: q });
    eq(states(await O.runOptimize(c.deps, plan({ running: true, parts: ["graphics"] }))), { graphics: "failed:queue_failed" });
    eq(c.rec, [{ graphics: { ok: false, reason: "queue_failed" } }]);
  }
  c = con({ limit: async () => "open" });
  eq(states(await O.runOptimize(c.deps, plan({ parts: ["fps_limit"] }))), { fps_limit: "pending:open" });
});

await test("what's on screen went out of date: nothing else is written, and nothing is recorded as broken", async () => {
  for (const [o, running] of [[{ applyGraphics: async () => ({ ok: false, code: "proposal_changed", error: "x" }) }, false],
    [{ queueGraphics: async () => "changed", open: () => true }, true]] as any[]) {
    const c = con(o);
    const rs = await O.runOptimize(c.deps, plan({ running }));
    eq(states(rs), { graphics: "failed:proposal_changed", power: "failed:proposal_changed", fps_limit: "failed:proposal_changed" });
    eq([c.log.filter((x) => /power|fps/.test(x)), c.rec], [[], []]);
    eq(O.say(rs), [{ key: "caps.result.none", parts: ALL, why: "result.changed" }]);
  }
});

await test("the player moves on while a part is being confirmed: what's left isn't written for what they left", async () => {
  let on = true;
  const c = con({ still: () => on });
  const read = c.deps.power.read;
  c.deps.power.read = async (a) => { on = false; return read(a); };
  const rs = await O.runOptimize(c.deps, plan());
  eq(states(rs), { graphics: "applied", power: "applied", fps_limit: "failed:proposal_changed" });
  eq([c.log.some((x) => x.startsWith("fps")), c.rec], [false, [{ power: { ok: true } }]], "and it isn't something that broke");
});

await test("dropped because the player moved on isn't a failure of the power limit", async () => {
  let on = true;
  const c = con({ still: () => on, held: [{ watts: 15, fps: null }] });
  c.deps.power.sleep = async () => { on = false; };
  eq(states(await O.runOptimize(c.deps, plan({ parts: ["power", "fps_limit"] }))), { power: "failed:proposal_changed", fps_limit: "failed:proposal_changed" });
  eq(c.rec, []);
});

await test("the FPS limit knows how the power went", async () => {
  const seen: any[] = [];
  for (const took of [true, "later", false] as const) {
    const c = con({ took, limit: async (_a, _f, _r, p) => (seen.push(p?.state), "confirmed") });
    await O.runOptimize(c.deps, plan());
  }
  const c = con({ limit: async (_a, _f, _r, p) => (seen.push(p), "confirmed") });
  await O.runOptimize(c.deps, plan({ parts: ["fps_limit"] }));
  eq(seen, ["applied", "pending", "failed", undefined]);
});

await test("the priority couldn't be saved: nothing is written for it", async () => {
  for (const g of [async () => false, boom, async () => undefined] as any[]) {
    const c = con({ setGoal: g });
    eq(states(await O.runOptimize(c.deps, plan())), { graphics: "failed:goal_not_saved", power: "failed:goal_not_saved", fps_limit: "failed:goal_not_saved" });
    eq(c.log.length, 0);
  }
});

await test("only what's left is tried again", async () => {
  const c = con({ took: false });
  const first = await O.runOptimize(c.deps, plan());
  const left = first.filter((r) => r.state === "failed").map((r) => r.part);
  eq(left, ["power"]);
  const d = con();
  eq(states(await O.runOptimize(d.deps, plan({ parts: left }))), { power: "applied" });
  eq(d.log, ["goal 7 bateria", "power 7 10 null"], "the graphics aren't written nor copied again");
});

await test("nothing to change, and what can't be changed here", async () => {
  const c = con();
  eq(states(await O.runOptimize(c.deps, plan({ graphics: false, power: null, fps: null }))), { graphics: "unchanged", power: "unchanged", fps_limit: "unsupported" });
  eq(c.log, ["goal 7 bateria"]);
  eq(await O.runOptimize(c.deps, plan({ parts: [] })), []);
});

await test("each part is said once, with what happened to it", () => {
  const R = (part: O.Part, state: O.State, o: Partial<O.Result> = {}): O.Result => ({ part, state, ...o });
  eq(O.say([R("graphics", "applied"), R("power", "failed", { reason: "rejected" }), R("fps_limit", "pending", { when: "open" })]),
    [{ key: "caps.result.applied", parts: ["graphics"] }, { key: "caps.line.notApplied", parts: ["power"] }, { key: "caps.result.later", parts: ["fps_limit"] }]);
  eq(O.say([R("graphics", "failed", { error: "disk full" })]), [{ key: "caps.result.none", parts: ["graphics"], why: "disk full" }]);
  eq(O.say([R("graphics", "pending", { when: "close" }), R("power", "pending", { when: "confirm" })]),
    [{ key: "caps.result.queued", parts: ["graphics"] }, { key: "result.unconfirmed", parts: ["power"] }]);
  eq([O.say([]), O.say([R("graphics", "unchanged")])], [[], []]);
  for (const l of ["es", "en"]) {
    const src = readFileSync(new URL(`../../src/i18n/${l}.ts`, import.meta.url), "utf8");
    for (const k of ["caps.result.applied", "caps.line.notApplied", "caps.result.none", "caps.result.queued", "caps.result.later", "result.unconfirmed", "result.changed"])
      if (!src.includes(`"${k}":`)) throw new Error(`missing ${k} in ${l}`);
  }
});

await test("two quick presses are one; another game isn't held; an error lets go", async () => {
  const run = O.once();
  let go: () => void = () => {}, n = 0;
  const slow = () => { n++; return new Promise<string>((r) => { go = () => r("done"); }); };
  const a = run(7, slow), b = run(7, slow), other = run(8, async () => "8");
  eq([await b, await other, n], [null, "8", 1]);
  eq([run.busy(7), run.busy(8)], [true, false], "said on screen, also if the panel is drawn again meanwhile");
  go();
  eq(await a, "done");
  await run(7, boom).catch(() => {});
  eq(await run(7, async () => "again"), "again");
});

/** Power Control with something waiting for it. w.q: what waits; w.held: what it's read holding. */
function pushed(o: { q: O.Waiting | null; held?: O.Held; take?: boolean; during?: (w: any, x: O.Waiting) => void; here?: (w: any) => boolean; closes?: number }) {
  const w: any = { q: o.q, held: o.held ?? { watts: 15, fps: null }, wrote: [], n: 0, slept: 0 };
  const deps: O.PushDeps = {
    waiting: async () => w.q && structuredClone(w.q), here: () => o.here?.(w) ?? true, running: () => w.slept < (o.closes ?? 999),
    write: async (x) => { w.wrote.push(x.fps ?? x.watts); if (o.take !== false) w.held = { watts: x.watts, fps: x.fps ?? null }; o.during?.(w, x); w.n++; return true; },
    read: async () => w.held,
    done: async (_a, x) => { const it = JSON.stringify(x) === JSON.stringify(w.q); if (it) w.q = null; return it; },
    tried: async (_a, x) => { if (JSON.stringify(x) === JSON.stringify(w.q)) w.q = { ...w.q, tried: true }; },
    sleep: async () => { w.slept++; },
  };
  return { w, go: (n = 5) => O.pushWaiting(deps, 7, n), deps };
}
const Q = (watts: number, fps: number | null = null, req = "a"): O.Waiting => ({ key: "k", watts, fps, req, for: { goal: "g", target: 40 } });
const end = (r: any) => r && [r.w.watts, r.result.state, r.result.reason ?? r.result.when ?? null];

await test("power saved for the launch: over only once Power Control is read holding it, fixed or Auto", async () => {
  for (const q of [Q(10), Q(12, 40)]) {
    let c = pushed({ q });
    eq([end(await c.go()), c.w.q], [[q.watts, "applied", null], null]);
    c = pushed({ q, take: false });
    eq([end(await c.go()), c.w.q], [[q.watts, "failed", "not_taken"], { ...q, tried: true }], "it said yes and holds 15: it stays");
    c = pushed({ q, during: (w) => { w.held = null; } });
    eq([end(await c.go()), c.w.q], [[q.watts, "pending", "confirm"], { ...q, tried: true }], "it can't be read: neither applied nor failed");
  }
  const c = pushed({ q: Q(12, 40), during: (w) => { w.held = { watts: 12, fps: 60 }; } });
  eq(end(await c.go()), [12, "failed", "not_taken"], "Auto for another target");
});

await test("replaced while it's written: the new one isn't removed, and it's the one that ends up written", async () => {
  let c = pushed({ q: Q(10), take: false, during: (w) => { if (!w.n) w.q = Q(18, null, "b"); } });
  eq([end(await c.go()), c.w.q, c.w.wrote], [[18, "failed", "not_taken"], { ...Q(18, null, "b"), tried: true }, [10, 18]]);
  c = pushed({ q: Q(10), during: (w) => { if (!w.n) w.q = Q(18, null, "b"); } });
  eq([end(await c.go()), c.w.q, c.w.wrote], [[18, "applied", null], null, [10, 18]]);
  c = pushed({ q: Q(10), during: (w) => { if (!w.n) w.q = Q(10, null, "b"); } });
  eq([end(await c.go()), c.w.wrote], [[10, "applied", null], [10, 10]], "the same watts, another order");
  c = pushed({ q: Q(10) });
  const done = c.deps.done;
  c.deps.done = async (a, x) => { if (x.watts === 10) c.w.q = Q(18, null, "b"); return done(a, x); };
  eq([end(await c.go()), c.w.q], [[18, "applied", null], null], "at the very last moment");
});

await test("changed, dropped, closed or without Power Control before it's written: it isn't", async () => {
  let c = pushed({ q: Q(10) });
  c.deps.sleep = async () => { if (c.w.slept++ === 0) c.w.q = Q(15, null, "b"); };
  eq([end(await c.go()), c.w.wrote], [[15, "applied", null], [15]]);
  c = pushed({ q: Q(10) });
  c.deps.sleep = async () => { c.w.q = null; };
  eq([await c.go(), c.w.wrote], [null, []]);
  c = pushed({ q: Q(10), closes: 1 });
  eq([await c.go(), c.w.wrote, c.w.q], [null, [], Q(10)], "it stays for the next launch");
  c = pushed({ q: Q(10), here: (w) => w.slept < 1 });
  eq([await c.go(), c.w.wrote, c.w.q], [null, [], Q(10)], "Power Control went away: it stays, and nobody else gets it");
  c = pushed({ q: Q(10) });
  let n = 0;
  const write = c.deps.write;
  c.deps.write = async (x) => (++n < 3 ? false : write(x));
  eq([end(await c.go()), n], [[10, "applied", null], 3], "it takes a while to know the game");
  c.deps.write = async () => { throw new Error("away"); };
  c.w.q = Q(10);
  eq([end(await c.go()), c.w.q], [[10, "failed", "not_taken"], { ...Q(10), tried: true }], "refused every time: said, it stays, and it can be asked for again");
});

await test("written at once: only the one that waited until then goes, and an older write can't land on top", async () => {
  const c = pushed({ q: Q(10) }), D = { entry: c.deps.waiting, done: c.deps.done };
  eq([await O.writeNow(D, 7, async () => { c.w.q = Q(18, null, "b"); return true; }), c.w.q], [true, Q(18, null, "b")], "accepted while it was written");
  eq([await O.writeNow(D, 7, async () => false), c.w.q], [false, null], "refused: what waited isn't what the player asks for any more");
  // the old one is under way (slowly) when a new one is written at once
  c.w.q = Q(10);
  const order: number[] = [];
  let free = () => {};
  c.deps.write = async () => { await new Promise<void>((r) => { free = r; }); order.push(10); return true; };
  const old = c.go();
  while (free.toString() === "() => {}") await new Promise((r) => setImmediate(r));
  const now = O.writeNow(D, 7, async () => { order.push(20); return true; });
  free();
  await Promise.all([now, old]);
  eq([order, c.w.q], [[10, 20], null]);
});

/** Timers in the test's hands: only the ones it fires go off. */
async function timers(f: (fire: (ms: number, n?: number) => void, tick: () => Promise<void>, on: (ms: number) => number) => Promise<void>) {
  const set = globalThis.setTimeout, clear = globalThis.clearTimeout;
  const on = new Map<number, [() => void, number]>();
  let id = 0;
  (globalThis as any).setTimeout = (g: () => void, ms: number) => { on.set(++id, [g, ms]); return id; };
  (globalThis as any).clearTimeout = (x: number) => { on.delete(x); };
  const tick = async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r)); };
  try {
    await f((ms, n = 0) => {
      const [k, [g]] = [...on].filter(([, x]) => x[1] === ms)[n];
      on.delete(k);
      g();
    }, tick, (ms) => [...on.values()].filter((x) => x[1] === ms).length);
  } finally { globalThis.setTimeout = set; globalThis.clearTimeout = clear; }
}
const later = <T,>() => { let go!: (v: T) => void; const p = new Promise<T>((r) => { go = r; }); return { p, go }; };
/** 18 W written at once, on the console of pushed(). */
const now18 = (c: ReturnType<typeof pushed>) => O.writeNow({ entry: c.deps.waiting, done: c.deps.done }, 7, async () => { c.w.wrote.push(18); return true; });

await test("a turn that's over sends nothing, whatever it was waiting for answers later", () => timers(async (fire, tick) => {
  // the owner's: the waiting order, held in its second look
  const c = pushed({ q: { key: "7", watts: 10, req: "old" } }), look = later<O.Waiting | null>(), waiting = c.deps.waiting;
  let n = 0;
  c.deps.waiting = async (a) => { if (++n !== 2) return waiting(a); const seen = await waiting(a); await look.p; return seen; };
  const tried: unknown[] = [], old_tried = c.deps.tried;
  c.deps.tried = async (a, x) => { tried.push(x); return old_tried(a, x); };
  const old = O.pushWaiting(c.deps, 7, 1);
  await tick();
  const now = now18(c);
  await tick();
  eq(c.w.wrote, [], "one at a time");
  fire(O.TURN_MS);
  eq(await now, true);
  eq([c.w.wrote, c.w.q], [[18], null]);
  look.go(null);
  await tick();
  eq([await old, c.w.wrote, tried], [null, [18], []], "never written, nor anything marked");
  // the same with an order accepted meanwhile: neither written over nor marked
  const d = pushed({ q: Q(10) }), look2 = later<void>(), w2 = d.deps.waiting;
  let m = 0;
  d.deps.waiting = async (a) => { const seen = await w2(a); if (++m === 2) await look2.p; return seen; };
  const old2 = O.pushWaiting(d.deps, 7, 1);
  await tick();
  d.w.q = Q(18, null, "b");
  fire(O.TURN_MS);
  look2.go();
  eq([await old2, d.w.wrote, d.w.q], [null, [], Q(18, null, "b")]);
}));

await test("noted as tried while another is written instead of it: it still goes", async () => {
  const c = pushed({ q: Q(10) });
  c.deps.done = async (_a, x) => { const flat = (y: any) => JSON.stringify({ ...y, tried: undefined }), it = flat(x) === flat(c.w.q); if (it) c.w.q = null; return it; };
  eq(await O.writeNow({ entry: c.deps.waiting, done: c.deps.done }, 7, async () => { await c.deps.tried(7, Q(10)); return true; }), true);
  eq(c.w.q, null);
  // and one noted while it's being confirmed isn't taken for another
  const d = pushed({ q: Q(10), during: (w) => { w.q = { ...w.q, tried: true }; } });
  d.deps.done = async () => { d.w.q = null; return true; };
  eq([end(await d.go()), d.w.wrote], [[10, "applied", null], [10]]);
});

await test("the same for one written at once, held while it looks at what waited", () => timers(async (fire, tick) => {
  const c = pushed({ q: Q(10) }), look = later<void>(), order: number[] = [];
  let done = 0;
  const D = { entry: async (a: number) => { const e = await c.deps.waiting(a); await look.p; return e; }, done: async (a: number, x: O.Waiting) => { done++; return c.deps.done(a, x); } };
  const old = O.writeNow(D, 7, async () => { order.push(10); return true; });
  const now = O.writeNow({ entry: c.deps.waiting, done: c.deps.done }, 7, async () => { order.push(18); return true; });
  await tick();
  fire(O.TURN_MS);
  eq([await old, await now], ["unsent", true], "whoever asked is told, without waiting for the answer");
  look.go();
  await tick();
  eq([order, done], [[18], 0]);
}));

await test("sent and never answered: said to be unknown, and nothing is written alongside", () => timers(async (fire, tick, on) => {
  const c = pushed({ q: null }), rpc = later<boolean>(), D = { entry: c.deps.waiting, done: c.deps.done }, order: string[] = [];
  let live!: () => boolean;
  const old = O.writeNow(D, 7, async (l) => { live = l; order.push("sent 10"); await rpc.p; order.push(l() ? "next step" : "stops"); return true; });
  const now = O.writeNow(D, 7, async () => { order.push("18"); return true; });
  await tick();
  eq(live(), true);
  fire(O.TURN_MS);
  eq([await old, live()], ["unknown", false]);
  await tick();
  eq(order, ["sent 10"], "it may still land: the next one waits for it");
  fire(O.TURN_MS);
  eq([await now, order], ["unsent", ["sent 10"]], "but not for ever");
  const after = O.writeNow(D, 7, async () => { order.push("20"); return true; });
  await tick();
  rpc.go(true);
  eq([await after, order], [true, ["sent 10", "stops", "20"]], "answered at last: the way is clear, one at a time");
  await tick();
  eq(on(O.TURN_MS), 0, "no timer left");
}));

await test("not answered, on each side: waiting to be confirmed, not a failure nor in force", () => timers(async (fire, tick) => {
  const c = pushed({ q: Q(10) }), rpc = later<boolean>();
  c.deps.write = () => rpc.p;
  const push = O.pushWaiting(c.deps, 7, 5);
  await tick();
  fire(O.TURN_MS);
  eq([end(await push), c.w.q], [[10, "pending", "confirm"], { ...Q(10), tried: true }], "sent once, not again on top");
  rpc.go(true);
  await tick();
  const P = (took: any) => O.savePower({ write: async () => took, read: async () => ({ watts: 10, fps: null }), sleep: async () => {} }, 7, 10, null);
  eq(await P("unknown"), { part: "power", state: "pending", when: "confirm" });
  eq(await P("unsent"), { part: "power", state: "failed", reason: "no_answer" });
}));

/** A backend that keeps what waits, as main.py does. bad: what each call does, in order: "no" fails before it's obeyed,
 * "obeyed" fails after, "never" isn't answered; anything else (or nothing left) works. disk: what a restart finds. */
function kept(q: O.Waiting | null, bad: { entry?: string[]; done?: string[] } = {}) {
  const b = { disk: q, held: 15, wrote: [] as number[], when: [] as (O.Waiting | null)[], calls: [] as string[] };
  const turn = async <T,>(k: "entry" | "done", f: () => T): Promise<T> => {
    const how = bad[k]?.shift();
    b.calls.push(k);
    if (how === "never") return new Promise<T>(() => {});
    if (how === "no") throw new Error("rpc");
    const r = f();
    if (how === "obeyed") throw new Error("rpc");
    return r;
  };
  const D = {
    entry: async (_a: number) => turn("entry", () => b.disk && structuredClone(b.disk)),
    done: async (_a: number, x: O.Waiting) => turn("done", () => { const it = !!b.disk && b.disk.req === x.req; if (it) b.disk = null; return it; }),
  };
  const put = async (n: number) => { b.wrote.push(n); b.when.push(b.disk); b.held = n; return true; };
  const read = async () => ({ watts: b.held, fps: null }), sleep = async () => {};
  return {
    b, D, put,
    now: (n: number) => O.savePower({ write: () => O.writeNow(D, 7, () => put(n)), read, sleep }, 7, n, null),
    /** The game opens again, with the panel loaded anew: only what's on the disk is left. */
    launch: () => O.pushWaiting({ waiting: async () => b.disk, here: () => true, running: () => true, write: (w) => put(w.watts), read, sleep,
      done: async (_a, x) => { const it = b.disk?.req === x.req; if (it) b.disk = null; return it; }, tried: async () => {} }, 7, 1),
  };
}
const OLD = { key: "7", watts: 10, req: "old" };

await test("the one that waited is out of the way before the new one is sent: it never lands on top, not after a restart either", async () => {
  // the owner's: an answer that fails once while it's removed
  for (const [name, bad] of [["none", {}], ["done", { done: ["no"] }], ["done, but obeyed", { done: ["obeyed"] }],
    ["done twice", { done: ["no", "no"] }], ["looked at after it", { entry: ["", "no", "no"], done: ["no"] }]] as [string, any][]) {
    const k = kept(OLD, structuredClone(bad)), r = await k.now(18);
    eq(k.b.when, [null], name + ": what was left on the disk as it was sent");
    await k.launch();
    eq([r.state, k.b.wrote, k.b.disk], ["applied", [18], null], name);
  }
});

await test("it can't be known or removed: the new one isn't sent, and says so", async () => {
  const no = ["no", "no", "no", "no", "no", "no", "no", "no", "no"];
  for (const bad of [{ entry: no }, { done: no }]) {
    const k = kept(OLD, structuredClone(bad));
    eq([await k.now(18), k.b.wrote, k.b.disk], [{ part: "power", state: "failed", reason: "no_answer" }, [], OLD]);
    await k.launch();
    eq(k.b.wrote, [10], "what the player was told is what there is: only the one that waited");
  }
  const k = kept(null, { entry: [...no] });
  eq([(await k.now(18)).reason, k.b.wrote], ["no_answer", []], "not known isn't nothing");
  // the look at the press failed once: what's found later may be from before or after it. Found nothing: nothing to retire
  const one = kept(OLD, { entry: ["no"] });
  eq([(await one.now(18)).reason, one.b.wrote, one.b.disk, one.b.calls.includes("done")], ["no_answer", [], OLD, false]);
  await one.launch();
  eq(one.b.wrote, [10], "the control: never [18, 10]");
  const none = kept(null, { entry: ["no"] });
  eq([(await none.now(18)).state, none.b.wrote], ["applied", [18]]);
});

await test("the look at the press fails and a newer order comes meanwhile: it's never the one removed", () => timers(async (fire, tick) => {
  // the owner's, rejected or never answered; with one before or not; another number of watts, or the very same ones
  for (const how of ["rejected", "never"]) for (const before of [OLD, null]) for (const watts of [22, 10, 18]) {
    const NEW = { key: "7", watts, req: "new" }, k = kept(before), first = later<never>(), entry = k.D.entry, tag = `${how} ${before?.watts} ${watts}`;
    let n = 0, fail!: () => void, r: any;
    const stuck = new Promise<never>((_, no) => { fail = () => no(new Error("rpc")); });
    k.D.entry = async (a) => (++n === 1 ? (how === "never" ? first.p : stuck) : entry(a));
    void k.now(18).then((x) => { r = x; });
    await tick();
    k.b.disk = NEW;
    if (how === "never") fire(O.READ_MS); else fail();
    await tick();
    eq([r?.reason, k.b.wrote, k.b.disk, k.b.calls.includes("done")], ["no_answer", [], NEW, false], tag);
    const end = k.launch(); // (loaded anew: only the disk is left)
    await tick();
    eq([(await end)?.result.state, k.b.wrote, k.b.disk], ["applied", [watts], null], tag + ": the last one accepted is the one written");
  }
}));

await test("its removal is never answered: not taken for done, and nothing is sent late", () => timers(async (fire, tick) => {
  let k = kept(OLD, { done: ["never"] }), r: any;
  void k.now(18).then((x) => { r = x; });
  await tick();
  eq(k.b.wrote, [], "not before it's known");
  fire(O.READ_MS);
  await tick();
  eq([r?.state, k.b.wrote, k.b.disk], ["applied", [18], null], "asked again, and removed");
  k = kept(OLD, { done: ["never", "never", "never"] });
  r = undefined;
  void k.now(18).then((x) => { r = x; });
  for (let i = 0; i < 3; i++) { await tick(); fire(O.READ_MS); }
  await tick();
  eq([r, k.b.wrote, k.b.disk], [{ part: "power", state: "failed", reason: "no_answer" }, [], OLD]);
  // its turn ends in the middle of it
  k = kept(OLD, { done: ["never"] });
  r = undefined;
  void k.now(18).then((x) => { r = x; });
  await tick();
  fire(O.TURN_MS);
  fire(O.READ_MS);
  await tick();
  eq([r?.reason, k.b.wrote, k.b.calls], ["no_answer", [], ["entry", "done"]], "nothing more is asked either");
}));

await test("one accepted after the button was pressed is kept, and is the one that ends up written", async () => {
  const NEW = { key: "7", watts: 20, req: "new" };
  // while the old one is being removed; and while waiting its turn, with nothing or the old one there before
  let k = kept(OLD, { done: ["no"] });
  const done = k.D.done;
  k.D.done = async (a, x) => { k.b.disk = NEW; return done(a, x); };
  eq([(await k.now(18)).state, k.b.disk], ["applied", NEW]);
  await k.launch();
  eq(k.b.wrote, [18, 20]);
  for (const before of [null, OLD]) {
    k = kept(before);
    const first = later<boolean>(), one = O.writeNow({ entry: async () => null, done: async () => false }, 7, () => first.p);
    const r = k.now(18);
    await new Promise((x) => setImmediate(x));
    k.b.disk = NEW;
    first.go(true);
    await one;
    eq([(await r).state, k.b.disk], ["applied", NEW]);
  }
});

await test("answered in time or not at all: whoever asked is told what it answered", async () => {
  for (const took of [true, false, "unknown"] as const) eq(await O.writeNow(kept(null).D, 7, async () => took), took);
});

await test("the player moves on while it waits its turn: not written, and nothing broke", () => timers(async (_fire, tick) => {
  const c = pushed({ q: null }), D = { entry: c.deps.waiting, done: c.deps.done }, rpc = later<boolean>(), wrote: number[] = [];
  let still = true;
  void O.writeNow(D, 7, () => rpc.p);
  const k = con({ still: () => still });
  k.deps.power.write = (_a, w) => O.writeNow(D, 7, async (live) => { if (!live() || !still) return false; wrote.push(w); return true; });
  const run = O.runOptimize(k.deps, plan({ parts: ["power"] }));
  await tick();
  still = false;
  rpc.go(true);
  eq([states(await run), wrote, k.rec], [{ power: "failed:proposal_changed" }, [], []]);
}));

await test("after one that never answers, what waits for another game isn't lost in silence", () => timers(async (fire, tick) => {
  const c = pushed({ q: null }), D = { entry: c.deps.waiting, done: c.deps.done }, rpc = later<boolean>();
  void O.writeNow(D, 7, () => rpc.p);
  await tick();
  fire(O.TURN_MS);
  const d = pushed({ q: Q(12) }), push = O.pushWaiting(d.deps, 8);
  for (let i = 0; i < 2; i++) { await tick(); fire(O.TURN_MS); }
  eq([end(await push), d.w.wrote, d.w.q], [[12, "failed", "no_answer"], [], { ...Q(12), tried: true }], "in two turns, not twenty");
  rpc.go(true);
  await tick();
}));

await test("looks that never answer don't hold whoever asked either", () => timers(async (fire, tick) => {
  const never = () => new Promise<any>(() => {});
  let r: O.Result | undefined;
  void O.savePower({ write: async () => true, read: never, sleep: async () => {} }, 7, 10, null).then((x) => { r = x; });
  for (let i = 0; i < 5 && !r; i++) { await tick(); if (!r) fire(O.READ_MS); await tick(); }
  eq(r, { part: "power", state: "pending", when: "confirm" });
  for (const k of ["waiting", "done", "tried"] as const) {
    const c = pushed({ q: Q(10), take: k !== "tried" });
    c.deps[k] = never;
    let over = false;
    void O.pushWaiting(c.deps, 7, 1).then(() => { over = true; });
    for (let i = 0; i < 5 && !over; i++) { await tick(); if (!over) fire(O.READ_MS); await tick(); }
    eq(over, true, k);
  }
}));

await test("another game opens while it's written: the steps left aren't sent", async () => {
  const c = pushed({ q: Q(10) }), seen: boolean[] = [];
  let on = true;
  c.deps.running = () => on;
  c.deps.write = async (_w, live) => { seen.push(live()); on = false; seen.push(live()); return false; };
  eq([await c.go(), seen, c.w.q], [null, [true, false], Q(10)], "it stays for its game's next launch");
});

await test("the FPS target without the console's data: the backend's own, or no limit at all, never a guess", async () => {
  const B = { goal: "bateria", fps: 40 };
  eq([O.fpsTarget(50, 30, "bateria", B), O.fpsTarget(50, null, "bateria", B)], [50, 50], "the player's number");
  eq(O.fpsTarget(null, 60, "calidad", B), 60, "with the data");
  eq(O.fpsTarget(null, null, "bateria", B), 40);
  eq([O.fpsTarget(null, null, "calidad", B), O.fpsTarget(null, null, "bateria", null), O.fpsTarget(null, null, "bateria", { goal: "bateria" })], [null, null, null],
    "for another priority, or it doesn't know either");
  const c = con(), rs = await O.runOptimize(c.deps, plan({ fps: null, target: null, parts: ["graphics", "fps_limit"] }));
  eq([states(rs), c.log.some((x) => x.startsWith("fps")), c.rec], [{ graphics: "applied", fps_limit: "unsupported" }, false, []], "and none is written");
});

await test("graphics already as asked, with an earlier Optimize still waiting: that one goes, and nothing's written", async () => {
  const none = { graphics: false, parts: ["graphics", "power"] as O.Part[] };
  // Quality's waits, and they pick Battery, whose values are there already, with the button naming the graphics all the same (the table and the evaluation were read at different moments)
  const c = con(), rs = await O.runOptimize(c.deps, plan({ ...none, waiting: true }));
  eq([states(rs), c.log], [{ graphics: "unchanged", power: "applied" }, ["goal 7 bateria", "as asked 7 bateria p1", "power 7 10 null"]]);
  for (const p of [{ waiting: false }, {}]) {
    const w = con(), r = await O.runOptimize(w.deps, plan({ ...none, ...p }));
    eq([states(r), w.log.some((x) => x.startsWith("as asked"))], [{ graphics: "unchanged", power: "applied" }, false], "none waits");
  }
  const only = con();
  await O.runOptimize(only.deps, plan({ graphics: false, waiting: true, parts: ["power"] }));
  eq(only.log.some((x) => /^(as asked|gfx|queue)/.test(x)), false, "the button named only the power: nobody asked for the graphics");
  const some = con();
  await O.runOptimize(some.deps, plan({ waiting: true, parts: ["graphics"] }));
  eq(some.log, ["goal 7 bateria", "gfx 7 bateria p1"], "there's something to write: as ever");
});

await test("it can't go: it's said, nothing else is written on what's out of date, and it's never written nor queued instead", async () => {
  for (const [answer, state, reason, power] of [
    [{ ok: false, code: "running", error: "close it" }, "failed", "running", "applied"],
    [{ ok: false, code: "moved_on" }, "failed", "proposal_changed", "failed"],
    [{ ok: false, code: "proposal_changed" }, "failed", "proposal_changed", "failed"],
    [{ ok: false, code: "busy", error: "e" }, "failed", "busy", "applied"],
    [{ ok: false }, "failed", "still_waiting", "applied"],
    [null, "failed", "still_waiting", "applied"],
    ["throw", "failed", "still_waiting", "applied"]] as any[]) {
    const c = con({ graphicsAsAsked: async () => { if (answer === "throw") throw new Error("boom"); return answer; } });
    const rs = await O.runOptimize(c.deps, plan({ graphics: false, waiting: true, parts: ["graphics", "power"] }));
    eq([rs[0].state, rs[0].reason, rs[1].state, c.log.some((x) => /^(gfx|queue)/.test(x)), c.rec.some((r) => r.graphics)], [state, reason, power, false, false], JSON.stringify(answer));
    if (answer?.code === "running") eq(O.say(rs), [{ key: "caps.result.applied", parts: ["power"] }, { key: "caps.line.notApplied", parts: ["graphics"], why: "close it" }], "opened since: the earlier one is still waiting, and it isn't passed over");
  }
});

await test("the panel asks for it with what's on screen", () => {
  const src = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
  for (const s of ["graphics: !!info.can_apply_graphics && nChanged > 0, waiting: !!info.can_apply_graphics && !!info.gfx_pending,",
    '("graphics_as_asked")(...a), { ok: false, code: "moved_on" }),',
    'const parts = ev?.state.actions.find((a) => a.id === "optimize")?.parts ??',
    "if (evStale || !begins() || !still(preset, recFps)()) return;", // (the parts are never another priority's: attempts.test.ts)
    "if (pdcLoaded === appid && (!quiet || evStale) &&"]) // (while one waits, only what's on screen with no evaluation of its own is asked about)
    eq(src.split(s).length, 2, s);
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
