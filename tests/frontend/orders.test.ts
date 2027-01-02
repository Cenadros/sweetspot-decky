// What the player asks for on a game's view (src/orders.ts), as src/index.tsx uses it: with the shortcut opening another game by the
// time it's pressed, or between any two steps of one press, nothing more is done and nothing's said to be.
// Run: node --experimental-strip-types tests/frontend/orders.test.ts (CI: frontend job).
import { readFileSync, readdirSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { applyFpsCap } from "../../src/fpscap.ts";
import * as O from "../../src/optimize.ts";
import { loadGame, perGame } from "../../src/loads.ts";
import { lowerTo } from "../../src/lower.ts";
import { en } from "../../src/i18n/en.ts";
import { es } from "../../src/i18n/es.ts";
import { ordersOn, orElse, Refused, saidOf, type Answer, type Stopped } from "../../src/orders.ts";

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
    if (whose !== now) return { done: false, why: then === "?" ? "unknown" : "changed", maybe: false };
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
  for (const [whose, then, said] of [["A", "B", "changed"], [undefined, "B", "changed"], ["A", "?", "unknown"]] as const) {
    const b = backend("A", 1, then), o = ordersOn(b.call, whose);
    let e: unknown;
    await o("restore_last")(7).catch((x) => (e = x));
    eq([e instanceof Refused, o.refused()], [true, { why: said, kept: [], maybe: false }]);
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
    open: () => running,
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
      const gfx = running ? "queued" : "graphics", kept = ["goal", gfx, gfx, gfx, "power", "fps_limit"].slice(0, n - 1);
      eq(o.refused(), { why: "changed", kept: [...new Set(kept)], maybe: false }, `${n}`);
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
  let_go({ done: false, why: "changed" });
  eq([await said, o.refused(), b.refused(), asked], ["changed", { why: "changed", kept: [], maybe: false }, null, ["A", "B"]]);
});

/** As src/refused.ts, that needs the interface's language */
const text = (words: Record<string, string>, s: Stopped) => saidOf(s).map((x) => {
  if (!words[x.key]) throw new Error(`no text for ${x.key}`);
  const w = (x.parts ?? []).map((p) => { if (!words[`refused.part.${p}`]) throw new Error(`no text for ${p}`); return words[`refused.part.${p}`]; });
  return words[x.key].replace("{parts}", w.length < 2 ? w.join("") : `${w.slice(0, -1).join(", ")} ${words["caps.and"]} ${w[w.length - 1]}`);
}).join(" ");

await test("what's said: whether it's known to be another game, and what had been kept; never that nothing changed", () => {
  const none = { kept: [], maybe: false };
  eq(text(es, { why: "changed", ...none }), "Este acceso directo ahora abre otro juego. Se detuvo la operación.");
  eq(text(es, { why: "unknown", ...none }), "No se pudo confirmar qué juego abre este acceso directo. Se detuvo la operación.");
  eq(text(en, { why: "changed", ...none }), "This shortcut opens another game now. The operation was stopped.");
  eq(text(en, { why: "unknown", ...none }), "It couldn't be confirmed which game this shortcut opens. The operation was stopped.");
  eq(text(es, { why: "changed", kept: ["goal", "target"], maybe: false }), "Este acceso directo ahora abre otro juego. Se detuvo la operación. Ya se había guardado en el juego anterior: prioridad y FPS objetivo.");
  eq(text(es, { why: "unknown", kept: [], maybe: true }), "No se pudo confirmar qué juego abre este acceso directo. Se detuvo la operación. Revisa los ajustes del juego anterior.");
  eq(text(en, { why: "changed", kept: ["goal"], maybe: true }), "This shortcut opens another game now. The operation was stopped. Already saved in the previous game: priority. Check the previous game's settings.");
  for (const p of ["goal", "target", "graphics", "queued", "power", "waiting", "fps_limit", "edits"]) for (const w of [es, en]) text(w, { why: "changed", kept: [p], maybe: false });
  const said = Object.entries({ ...es }).concat(Object.entries({ ...en })).filter(([k]) => /^refused\.(changed|unknown|kept|review)$/.test(k)).map(([, v]) => v).join(" ");
  eq(/no modific|nada|nothing|isn't changed|not changed/i.test(said), false);
});

await test("Lower to N FPS, with the change before each of its steps: what's said is what had been kept by then", async () => {
  const steps = ["set_game_goal", "set_fps_target", "asked_stands", "set_tdp_pending", "set_fps_cap"];
  const lower = async (b: ReturnType<typeof backend>) => {
    const o = ordersOn(b.call, "A");
    const rs = await lowerTo(o, 7, "calidad", 40, async () => {
      if ((await orElse(o<boolean>("asked_stands")(7), false)) !== true) return { part: "power", state: "failed" };
      const ok = await orElse<any>(o("set_tdp_pending")(7, "k", 9, 40), "changed");
      return ok === "changed" ? { part: "power", state: "failed", reason: "proposal_changed" } : { part: "power", state: "pending" };
    }, () => applyFpsCap({ setFpsCap: (i, f) => o<boolean>("set_fps_cap")(i, f), readConfig: async () => ({ applied: true, current: 40 }), sleep: async () => {} }, 7, 40, false));
    return { rs, o };
  };
  const all = await lower(backend("A", Infinity, "B", { set_tdp_pending: { 7: { watts: 9 } } }));
  eq([all.rs!.map((r) => r.state), all.o.refused()], [["pending"], null]);
  for (const then of ["B", "?"] as const)
    for (let n = 1; n <= steps.length; n++) {
      const b = backend("A", n, then, { set_tdp_pending: { 7: { watts: 9 } } }), { rs, o } = await lower(b);
      const kept = ["goal", "target", "target", "waiting"].slice(0, n - 1).filter((x, i, a) => a.indexOf(x) === i);
      eq([b.did, b.asked.length], [steps.slice(0, n - 1).map((x) => `A ${x}`), n], `${then} ${n}`);
      eq(o.refused(), { why: then === "B" ? "changed" : "unknown", kept, maybe: false }, `${then} ${n}`);
      eq(rs === null, n <= 2, "the limits don't go without the target");
      const said = text(es, o.refused()!);
      eq([said.includes("Ya se había guardado"), said.includes("prioridad"), said.includes("FPS objetivo"), said.includes("límite de potencia")], [n > 1, n > 1, n > 2, n > 4], said);
    }
  // a step that isn't kept for another reason: it's not a refusal, and the limits are left alone
  const b = backend("A", Infinity, "B", { set_fps_target: false }), r = await lower(b);
  eq([r.rs, r.o.refused(), b.did.length], [null, null, 2]);
});

await test("when it can't be told whether a step was kept, it's said to look", async () => {
  const one = async (first: () => Promise<Answer>, name = "set_fps_target") => {
    let n = 0;
    const o = ordersOn(async () => (n++ ? { done: false, why: "changed" } : first()), "A");
    await o(name)(7).catch(() => {});
    await o("set_fps_cap")(7).catch(() => {});
    return o.refused();
  };
  const see = (kept: string[], maybe: boolean) => ({ why: "changed", kept, maybe });
  eq(await one(async () => { throw new Error("no answer"); }), see([], true), "its answer was lost");
  eq(await one(async () => ({ done: true, out: undefined })), see([], true), "or says nothing");
  eq(await one(async () => ({ done: true, out: "unknown" }), "set_tdp_pending"), see([], true));
  eq(await one(async () => ({ done: true, out: false })), see([], false), "it said no");
  eq(await one(async () => ({ done: true, out: false }), "set_native_tdp"), see([], true), "not put now, but it may be kept for the next launch");
  eq([await one(async () => ({ done: true, out: true }), "tdp_pending_done"), await one(async () => ({ done: true, out: false }), "tdp_pending_done")], [see([], true), see([], false)], "what waited isn't there any more");
  eq([await one(async () => ({ done: true, out: true }), "queue_graphics")], [see([], true)], "(with nothing to queue: taken back)");
  eq(await one(async () => ({ done: true, out: { ok: false, code: "x", rolled_back: true } }), "apply_graphics"), see([], false), "put back");
  eq(await one(async () => ({ done: true, out: { ok: false, code: "x" } }), "apply_graphics"), see([], true));
  eq([await one(async () => ({ done: true, out: { ok: true } }), "graphics_as_asked"), await one(async () => ({ done: true, out: { ok: false, rolled_back: true } }), "graphics_as_asked"),
    await one(async () => ({ done: true, out: { ok: false, code: "interrupted", rolled_back: false } }), "graphics_as_asked")], [see([], true), see([], false), see([], true)], "what waited isn't there any more, or a write that had been cut short");
  eq(await one(async () => { throw new Error("no answer"); }, "asked_stands"), see([], false), "it only asked");
  const half = ordersOn(async () => ({ done: false, why: "changed", maybe: true }), "A");
  await half("restore_last")(7).catch(() => {});
  eq(half.refused(), see([], true), "the backend says it had begun");
  // one still on its way, given up on
  const o = ordersOn((_i, _w, name) => (name === "set_tdp_pending" ? new Promise(() => {}) : Promise.resolve({ done: false, why: "changed" } as Answer)), "A");
  void o("set_tdp_pending")(7);
  await o("set_fps_cap")(7).catch(() => {});
  eq(o.refused(), see([], true));
  const p = ordersOn(async () => ({ done: false, why: "unknown" }), "A");
  p.perhaps();
  await p("panel_left")(7).catch(() => {});
  eq(p.refused(), { why: "unknown", kept: [], maybe: true }, "Power Control's");
});

await test("the panel gives no order any other way, and each says the view it's given on; in a dialog, the one it was opened on", () => {
  const dir = new URL("../../src/", import.meta.url), src = (f: string) => readFileSync(new URL(f, dir), "utf8");
  const main = readFileSync(new URL("../../main.py", import.meta.url), "utf8");
  const block = main.slice(main.indexOf("ORDERS = {"), main.indexOf("class _AnothersGame"));
  const names = [...block.matchAll(/"([a-z_]+)"/g)].map((m) => m[1]).filter((x) => !["now", "held", "own"].includes(x));
  eq([names.length, names.includes("graphics_as_asked")], [38, true]);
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
  // Steam's own, that the backend doesn't write: asked right before (launchBack asks for the copy again, an order: restore.test.ts)
  for (const m of index.matchAll(/SteamClient\.Apps\.(SpecifyCompatTool|SetAppLaunchOptions)\(/g)) {
    const before = index.slice(Math.max(0, m.index! - 700), m.index!);
    eq(/if \(!\(await stands\(\)\)\) return;\s*$|"save_launch_original"[^\n]*!== true\) return[^\n]*\n\s*if \(steam\.now\(\) !== now\) \{[^}]*return[^}]*\}\s*if \(!\(await launchAsked\.put\([^\n]*$|copy: \(\) => o<[^]*"launch_original"[^]*put: \(to\) => [^\n]*$/.test(before), true, index.slice(m.index!, m.index! + 60));
  }
  eq(/doFpsCap\(null, o\)[^]{0,120}?if \(o\.refused\(\) !== null\) return sayRefused\(o\);[^]{0,80}?toaster\.toast/.test(index), true, "a restore stopped before its FPS limit says it was");
  eq(/setBattery\(null\)/.test(index.slice(index.indexOf("const forgetGame = "), index.indexOf("const reloadPdc = "))), true, "nor the other one's battery");
  eq(/const data = d\?\.appid === appid && d\.whose === whose \? d\.d : null;/.test(trial) && /const key = `\$\{appid\}\|\$\{whose \?\? ""\}`;/.test(trial) && /loads\(key, [^\n]*"trial_get"\)\(appid\), \(\) => cur\.current\.key,/.test(trial), true, "nor its trial, on screen or come late");
});

// Looking for a game's settings again and ending its learning: the panel's own buttons and press (src/index.tsx), with every answer let go by hand
const ts = createRequire(realpathSync(new URL("../../node_modules/@decky/rollup/package.json", import.meta.url)))("typescript");
const INDEX = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
const cut = (from: string, to: string) => {
  const i = INDEX.indexOf(from), j = INDEX.indexOf(to, i);
  if (i < 0 || j < 0 || INDEX.indexOf(from, i + 1) >= 0) throw new Error(`not found, or twice: ${from}`);
  return INDEX.slice(i, j);
};
const BUTTONS = ts.transpileModule(cut("  const press = async <T,>(", "  /** The game's launch options, one press") +
  cut("  const doRescan = async", "  const doLearnStart = async") + cut("  const doLearnFinish = async", "  const doLearnCancel = async"),
  { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None } }).outputText;
type Let = { ok: (r?: unknown) => void; no: () => void };
function buttons() {
  const s = { busy: false, lost: 0 }, toasts: string[] = [], orders: (Let & { name: string; whose: unknown })[] = [], loads: (Let & { of: number })[] = [];
  const reload = (of: number) => new Promise((ok, no) => loads.push({ of, ok, no: () => no(new Error("offline")) }));
  const env: Record<string, unknown> = {
    Refused, ordersOn, order: (_: number, whose: unknown, name: string) => new Promise((ok, no) => orders.push({ name, whose, ok, no: () => no(new Error("offline")) })), info: { whose: "A" }, appid: 7,
    setBusy: (x: boolean) => { s.busy = x; }, reload, loadAlone: (a: number) => void reload(a).catch(() => {}), sayRefused: (o: any) => toasts.push(`refused: ${o.refused().why}`),
    toaster: { toast: (x: any) => toasts.push(x.body) }, appName: (a: number) => `Game ${a}`, t: (k: string, v?: any) => (v ? `${k} ${v.n}` : k), console: { error: () => {} },
  };
  const made = new Function(...Object.keys(env), `${BUTTONS}\nreturn { rescan: doRescan, finish: doLearnFinish };`)(...Object.values(env)) as Record<"rescan" | "finish", () => Promise<void>>;
  return { s, toasts, orders, loads, press: (b: "rescan" | "finish") => void made[b]().catch(() => { s.lost++; }) };
}
const settle = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };
const NAME = { rescan: "forget_detection", finish: "learn_finish" } as const, BOTH = ["rescan", "finish"] as const;

await test("looking for the settings again, or ending the learning, that fails: it's said as its game's, never as done; the order isn't given again, what there is is read, and the buttons are back", async () => {
  for (const b of BOTH) for (const load of ["ok", "no"] as const) {
    const p = buttons();
    p.press(b), await settle(), eq([p.s.busy, p.toasts, p.orders.map((o) => [o.name, o.whose])], [true, [], [[NAME[b], "A"]]], `${b}: on its way`);
    p.orders[0].no(), await settle(), eq([p.toasts, p.loads.map((l) => l.of)], [["Game 7: common.error"], [7]], b);
    p.loads[0][load](true), await settle();
    eq([p.s.busy, p.toasts.length, p.orders.length, p.loads.length, p.s.lost], [false, 1, 1, 1, 0], `${b}, then ${load}`);
    p.press(b), await settle(), p.orders[1].ok({ done: true, out: { ok: true, count: 3 } }), await settle();
    eq([p.orders.length, p.loads.length, p.toasts.slice(1)], [2, 2, b === "finish" ? ["toast.learn.found 3"] : []], `${b}: pressed again, it's as ever`);
    p.loads[1].ok(true), await settle(), eq(p.s.busy, false);
  }
});

await test("looking for the settings again, or ending the learning, that fails once the panel's on another game: it's said as the first one's, and nothing of it is shown on the other", async () => {
  for (const b of BOTH) {
    const p = buttons(), applied: unknown[] = [];
    p.press(b), await settle(), p.orders[0].no(), await settle();
    const over = loadGame(perGame(), { game: async () => "first", details: async () => null, tools: async () => [], saved: async () => false }, () => 8, p.loads[0].of, false, (x) => void applied.push(x));
    eq([await over, applied, p.toasts], [false, [], ["Game 7: common.error"]], b), p.loads[0].ok(false), await settle(), eq(p.s.busy, false, b);
  }
});

await test("looking for the settings again, or ending the learning, that goes well: nothing's said to have failed, and it's read once", async () => {
  const r = buttons();
  r.press("rescan"), await settle(), r.orders[0].ok({ done: true, out: { ok: true } }), await settle(), eq([r.s.busy, r.loads.length], [true, 1], "till it's read");
  r.loads[0].ok(true), await settle(), eq([r.s.busy, r.toasts, r.loads.length, r.s.lost], [false, [], 1, 0]);
  const q = buttons(); // (and with its data not coming, the order was done)
  q.press("rescan"), await settle(), q.orders[0].ok({ done: true, out: { ok: true } }), await settle(), q.loads[0].no(), await settle(), eq([q.s.busy, q.toasts, q.loads.length, q.s.lost], [false, [], 1, 0]);
  for (const [out, said] of [[{ ok: true, count: 3 }, "toast.learn.found 3"], [{ ok: false, error: "made up" }, "made up"], [{ ok: false }, "common.error"]] as const) {
    const f = buttons();
    f.press("finish"), await settle(), f.orders[0].ok({ done: true, out }), await settle(), eq([f.s.busy, f.toasts, f.loads.length], [false, [said], 1]);
  }
});

await test("looking for the settings again, or ending the learning, that's refused: said once as such, also if its data don't come, and the buttons are back", async () => {
  for (const b of BOTH) for (const why of ["changed", "unknown"] as const) for (const load of ["ok", "no"] as const) {
    const p = buttons();
    p.press(b), await settle(), p.orders[0].ok({ done: false, why });
    for (let k = 0; k < 3; k++) await settle(), p.loads[k]?.[load](true);
    await settle(), eq([p.s.busy, p.toasts, p.orders.length, p.loads.length, p.s.lost], [false, [`refused: ${why}`], 1, b === "rescan" ? 2 : 1, 0], `${b}, ${why}, ${load}`);
  }
});

console.log(`${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
