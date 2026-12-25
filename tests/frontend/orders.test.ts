// What the player asks for on a game's view (src/orders.ts), as src/index.tsx uses it: with the shortcut opening another game by the
// time it's pressed, or between any two steps of one press, nothing more is done and nothing's said to be.
// Run: node --experimental-strip-types tests/frontend/orders.test.ts (CI: frontend job).
import { readFileSync, readdirSync } from "node:fs";
import { applyFpsCap } from "../../src/fpscap.ts";
import * as O from "../../src/optimize.ts";
import { ordersOn, orElse, Refused, type Answer } from "../../src/orders.ts";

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

/** The backend, as Plugin.order: the shortcut opens `now`, and from its nth order on, `then` */
function backend(now: string, nth = Infinity, then = "B", answers: Record<string, unknown> = {}) {
  const did: string[] = [], asked: [string, string | null][] = [];
  const call = async (_id: number, whose: string | null, name: string, _args: unknown[]): Promise<Answer> => {
    asked.push([name, whose]);
    if (asked.length >= nth) now = then;
    if (whose !== now) return { done: false, error: then === "?" ? "it can't be told" : null };
    did.push(`${now} ${name}`);
    return { done: true, out: name in answers ? answers[name] : name === "apply_graphics" ? { ok: true } : true };
  };
  return { call, did, asked };
}

await test("each order says whose the view was, and gives what it answers", async () => {
  const b = backend("A", Infinity, "B", { restore_last: { ok: false, error: "none" } }), o = ordersOn(b.call, "A");
  eq([await o("set_game_goal")(7, "calidad"), await o("restore_last")(7), o.refused()], [true, { ok: false, error: "none" }, null]);
  eq(b.asked, [["set_game_goal", "A"], ["restore_last", "A"]]);
});

await test("another game's by now: refused, and nothing else of that press is even asked", async () => {
  for (const [whose, then, said] of [["A", "B", ""], [undefined, "B", ""], ["A", "?", "it can't be told"]] as const) {
    const b = backend("A", 1, then), o = ordersOn(b.call, whose);
    let e: unknown;
    await o("restore_last")(7).catch((x) => (e = x));
    eq([e instanceof Refused, o.refused(), (e as Error).message], [true, said, said]);
    await o("set_fps_cap")(7, null).catch((x) => (e = x));
    eq([e instanceof Refused, b.asked.length, b.did], [true, 1, []], "one asked, none done");
  }
});

await test("an answer that says nothing isn't a yes; an error on the way is an error, not a refusal", async () => {
  for (const odd of [undefined, null, {}, { done: "yes" }, { out: true }]) {
    const o = ordersOn(async () => odd as any, "A");
    eq(await orElse(o<boolean | string>("set_game_goal")(7, "x"), "changed"), "changed", JSON.stringify(odd));
  }
  const o = ordersOn(async () => { throw new Error("made up"); }, "A");
  let e: any;
  await orElse(o("x")(7), 0 as unknown).catch((x) => (e = x));
  eq([e.message, e instanceof Refused, o.refused()], ["made up", false, null]);
});

/** Optimize, as Content puts it together (index.tsx, doOptimize), with the power limit SweetSpot's own */
async function optimize(b: ReturnType<typeof backend>, running = false) {
  const o = ordersOn(b.call, "A"), asked = { goal: "calidad", target: 60, w: 13 };
  const rs = await O.runOptimize({
    setGoal: (id, g) => orElse<boolean | "changed">(o<boolean>("set_game_goal")(id, g), "changed"),
    applyGraphics: (...a) => orElse<{ ok: boolean; code?: string }>(o<{ ok: boolean }>("apply_graphics")(...a), { ok: false, code: "moved_on" }),
    queueGraphics: (...a) => orElse<boolean | "changed">(o<boolean | "changed">("queue_graphics")(...a), "changed"),
    record: (...a) => orElse(o("record_apply")(...a), false),
    still: () => true,
    power: {
      write: async (id, w) => {
        const stands = await orElse(o<boolean>("asked_stands")(id, asked, null), false).catch(() => null);
        if (stands !== true) return stands === false ? "changed" : "unsent";
        const took = await O.writeNow({ entry: async () => null, done: o<boolean>("tdp_pending_done") }, id, async () => {
          if ((await orElse(o<boolean>("view_stands")(id), false)) !== true) return false;
          return (await o<boolean>("set_native_tdp")(id, w, asked).catch(() => false)) === true;
        });
        return took;
      },
      read: async () => ({ watts: 13, fps: null }),
      sleep: async () => {},
    },
    limit: (id, fps) => applyFpsCap({ setFpsCap: (i, f) => o<boolean>("set_fps_cap")(i, f, asked), readConfig: async () => ({ applied: true, current: fps }), sleep: async () => {} }, id, fps, running),
  }, { appid: 7, goal: "calidad", target: 60, seen: "x", running, parts: ["graphics", "power", "fps_limit"], graphics: true, power: { watts: 13, fps: null }, fps: 60 });
  return { rs, o };
}
const ALL = ["set_game_goal", "apply_graphics", "asked_stands", "view_stands", "set_native_tdp", "set_fps_cap", "record_apply"];

await test("Optimize with nothing changed: every step, in its order, and all applied", async () => {
  const b = backend("A"), { rs, o } = await optimize(b);
  eq(b.did, ALL.map((x) => `A ${x}`));
  eq([rs.map((r) => r.state), o.refused()], [["applied", "applied", "applied"], null]);
});

await test("Optimize with the change before each of its steps: nothing's done in B, nor after; and only what was done is said to be", async () => {
  for (const running of [false, true])
    for (let n = 1; n <= ALL.length; n++) {
      const b = backend("A", n), { rs, o } = await optimize(b, running);
      const want = ALL.map((x) => (running && x === "apply_graphics" ? "queue_graphics" : x)).slice(0, n - 1).map((x) => `A ${x}`);
      eq(b.did, want, `before step ${n}`);
      eq(b.asked.length, n, `none asked after it, ${n}`);
      const is = (part: string) => rs.find((r) => r.part === part)!.state;
      eq([is("graphics") === (running ? "pending" : "applied"), is("power") === "applied", is("fps_limit") === "applied"], [n > 2, n > 5, n > 6], `said, ${n}`);
      eq(o.refused(), "", `${n}`);
    }
});

await test("the priority isn't B's to change: with the first one refused, all three say it's no longer what was seen", async () => {
  const b = backend("B"), { rs } = await optimize(b);
  eq([b.did, b.asked.length, rs.map((r) => [r.state, r.reason])], [[], 1, [["failed", "proposal_changed"], ["failed", "proposal_changed"], ["failed", "proposal_changed"]]]);
  eq(O.say(rs), [{ key: "caps.result.none", parts: ["graphics", "power", "fps_limit"], why: "result.changed" }]);
});

await test("a restore, and then its FPS limit: refused at first, neither; between the two, B's limit is left alone", async () => {
  for (const [nth, did, ok] of [[1, [], false], [2, ["A restore_last"], true]] as const) {
    const b = backend("A", nth, "B", { restore_last: { ok: true } }), o = ordersOn(b.call, "A");
    const r = await o<{ ok: boolean }>("restore_last")(7).catch(() => ({ ok: false }));
    if (o.refused() === null) eq(await applyFpsCap({ setFpsCap: (i, f) => o<boolean>("set_fps_cap")(i, f, null), readConfig: async () => null, sleep: async () => {} }, 7, null, false), "failed");
    eq([r.ok, b.did], [ok, did]);
  }
});

await test("the answer that comes late, with B's view on screen by then: it was A's order, and it's neither B's nor sent again as its", async () => {
  let let_go = (_: Answer) => {};
  const asked: (string | null)[] = [];
  const o = ordersOn((_i, whose) => (asked.push(whose), new Promise((r) => (let_go = r))), "A");
  const said = orElse(o<boolean | "changed">("set_game_goal")(7, "calidad"), "changed");
  const b = ordersOn(async (_i, whose) => (asked.push(whose), { done: true, out: true }), "B"); // (a press on the new view: its own)
  eq([await b("set_game_goal")(7, "bateria"), b.refused()], [true, null]);
  let_go({ done: false, error: null });
  eq([await said, o.refused(), b.refused(), asked], ["changed", "", null, ["A", "B"]]);
});

await test("the panel gives no order any other way, and each says the view it's given on; in a dialog, the one it was opened on", () => {
  const dir = new URL("../../src/", import.meta.url), src = (f: string) => readFileSync(new URL(f, dir), "utf8");
  const main = readFileSync(new URL("../../main.py", import.meta.url), "utf8");
  const block = main.slice(main.indexOf("ORDERS = {"), main.indexOf("class _AnothersGame"));
  const names = [...block.matchAll(/"([a-z_]+)"/g)].map((m) => m[1]).filter((x) => !["now", "held", "own"].includes(x));
  eq(names.length, 36);
  // what the launch of a game does by itself, with no view: what waited for it, by its own order
  const byItself = new Set(["tdp_pending_done", "panel_left", "panel_intent"]);
  for (const f of readdirSync(dir, { recursive: true }) as string[]) {
    if (!/\.tsx?$/.test(f)) continue;
    const t = src(f);
    for (const m of t.matchAll(/callable<[\s\S]*?>\(\s*"([a-z_]+)"/g)) if (names.includes(m[1]) && !byItself.has(m[1])) throw new Error(`${f} asks for ${m[1]} by itself`);
    if (/ally(<[^>]*>)?\("([a-z_]+)"/.test(t) && names.some((x) => new RegExp(`ally(<[^>]*>)?\\("${x}"`).test(t))) throw new Error(`${f} gives an order through ally()`);
  }
  const index = src("index.tsx"), trial = src("trialui.tsx"), research = src("researchui.tsx");
  for (const m of index.matchAll(/ordersOn\(order, ([^)]*)\)/g)) eq(["info.whose", "whose", "props.whose"].includes(m[1]), true, m[1]);
  for (const f of ["doRestoreMine", "doRestoreCopy", "doCapture"]) {
    const body = index.slice(index.indexOf(`const ${f} = `), index.indexOf("showModal(", index.indexOf(`const ${f} = `)));
    eq(/const o = ordersOn\(order, info\.whose\);/.test(body), true, `${f}: before it's opened`);
  }
  eq([(trial.match(/<PrepareModal appid=\{appid\} whose=\{tr\.whose\}/g) || []).length, (research.match(/<PreviewModal appid=\{appid\} whose=\{whose\}/g) || []).length], [2, 1]);
  // Steam's own, that the backend doesn't write: asked right before
  for (const m of index.matchAll(/SteamClient\.Apps\.(SpecifyCompatTool|SetAppLaunchOptions)\(/g)) {
    const before = index.slice(Math.max(0, m.index! - 700), m.index!);
    eq(/if \(!\(await stands\(\)\)\) return;\s*$|"save_launch_original"[^]*=== null\) return;\s*$|if \(orig === null\) return;\s*$/.test(before), true, index.slice(m.index!, m.index! + 60));
  }
  eq(/setBattery\(null\)/.test(index.slice(index.indexOf("const forgetGame = "), index.indexOf("const reloadPdc = "))), true, "nor the other one's battery");
  eq(/const data = d\?\.appid === appid && d\.whose === whose \? d\.d : null;/.test(trial) && /whose === cur\.current\.whose/.test(trial), true, "nor its trial, on screen or come late");
});

console.log(`${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
