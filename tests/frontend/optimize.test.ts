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
    setGoal: async (a, g) => (log.push(`goal ${a} ${g}`), true),
    applyGraphics: async (a, g, s) => (log.push(`gfx ${a} ${g} ${s}`), { ok: true }),
    queueGraphics: async (a, g, s) => (log.push(`queue ${a} ${g} ${s}`), true),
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
  let c = con();
  eq(states(await O.runOptimize(c.deps, plan({ running: true, parts: ["graphics"] }))), { graphics: "pending:close" });
  eq(c.log[1], "queue 7 bateria p1");
  c = con({ applyGraphics: async () => ({ ok: false, code: "running", error: "close it" }) });
  eq(states(await O.runOptimize(c.deps, plan({ parts: ["graphics"] }))), { graphics: "pending:close" }, "opened since the panel looked");
  for (const q of [async () => false, boom, async () => undefined] as any[]) {
    c = con({ queueGraphics: q });
    eq(states(await O.runOptimize(c.deps, plan({ running: true, parts: ["graphics"] }))), { graphics: "failed:queue_failed" });
    eq(c.rec, [{ graphics: { ok: false, reason: "queue_failed" } }]);
  }
  c = con({ limit: async () => "open" });
  eq(states(await O.runOptimize(c.deps, plan({ parts: ["fps_limit"] }))), { fps_limit: "pending:open" });
});

await test("what's on screen went out of date: nothing else is written, and nothing is recorded as broken", async () => {
  for (const [o, running] of [[{ applyGraphics: async () => ({ ok: false, code: "proposal_changed", error: "x" }) }, false],
    [{ queueGraphics: async () => "changed" }, true]] as any[]) {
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

await test("power saved for the launch: looked at again before each try", async () => {
  const W = (watts: number, fps: number | null = null) => ({ key: "k", watts, fps });
  const go = async (waiting: (O.Waiting | null)[], o: { write?: boolean[]; closes?: number } = {}) => {
    let i = 0, tries = 0, ran = 0;
    const wrote: number[] = [], done: number[] = [];
    const r = await O.pushWaiting({
      waiting: async () => waiting[Math.min(i++, waiting.length - 1)], done: async (a) => done.push(a), sleep: async () => {},
      running: () => ran++ < (o.closes ?? 99), write: async (w) => { const ok = o.write ? o.write[tries] ?? false : true; tries++; if (ok) wrote.push(w.watts); return ok; },
    }, 7, 5);
    return [r?.watts ?? null, wrote, done, tries];
  };
  eq(await go([W(10)]), [10, [10], [7], 1]);
  eq(await go([W(10)], { write: [false, false, true] }), [10, [10], [7], 3], "Power Control takes a while to know the game");
  eq(await go([W(10), W(15), W(15)]), [15, [15], [7], 1], "changed while waiting: the old one is never written");
  eq(await go([W(10), null]), [null, [], [], 0], "dropped while waiting");
  eq(await go([null]), [null, [], [], 0]);
  eq(await go([W(10)], { closes: 0 }), [null, [], [], 0], "closed: it stays for the next launch");
  eq(await go([W(10)], { write: [] }), [null, [], [], 5], "never taken: it stays, not forever");
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
