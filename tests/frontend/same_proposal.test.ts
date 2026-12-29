// What the backend proposes and what the panel makes of it are one thing (plan blocks 04 and 08). The backend's answers are its own, written by
// tests/test_same_proposal.py (fixtures/same_proposal.json): with a graphics value the player edited, automatic ones and learned ones, by Steam's power, SweetSpot's helper, and a
// Power Control with a fixed limit and with an Auto-TDP. They're read here with the panel's code as it is: src/pdc.ts, src/power.ts, src/optimize.ts and the
// lines of src/index.tsx that put them together. Run: node --experimental-strip-types tests/frontend/same_proposal.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import * as O from "../../src/optimize.ts";
import { pdcInstalled, pdcTdp } from "../../src/pdc.ts";
import { powerOrder, powerView } from "../../src/power.ts";

const ts = createRequire(realpathSync(new URL("../../node_modules/@decky/rollup/package.json", import.meta.url)))("typescript");
let passed = 0, failed = 0;
async function test(name: string, f: () => Promise<void> | void) {
  try { await f(); passed++; console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n${(e as Error).stack}`); }
}
/** Two values with the same fields say the same, whatever order they come in */
const flat = (x: any): any => (x && typeof x === "object" && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map((k) => [k, flat(x[k])])) : Array.isArray(x) ? x.map(flat) : x);
function eq(a: unknown, b: unknown, msg = "") {
  if (JSON.stringify(flat(a)) !== JSON.stringify(flat(b))) throw new Error(`${msg}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`);
}
const index = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
/** What's between those two, once: if the panel's code moves, this stops instead of testing something else */
function piece(from: string, to: string) {
  const i = index.indexOf(from), j = index.indexOf(to, i);
  if (i < 0 || j < 0 || index.indexOf(from, i + 1) >= 0) throw new Error(`not found, or twice: ${from}`);
  return index.slice(i, j);
}
/** Those lines of the panel as a function of what they use */
const lines = (code: string, uses: string[], gives: string) =>
  new Function(...uses, ts.transpileModule(code, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None } }).outputText + `\nreturn ${gives};`) as (...a: any[]) => any;
const observed = lines(piece("  const obs: Obs = {", "  // sent again when the backend's epoch moves"), ["pdc", "pdcInstalled", "measured"], "obs");
const target = lines(piece("  const fpsUser: number | null", "  Object.assign(onScreen"), ["O", "info", "preset", "ev"], "recFps");

const limit = lines(piece("  const capOk = ", "  // Accepted is not applied") + piece("  const capTodo = ", "\n"), ["info", "recFps"], "capTodo");

const all = JSON.parse(readFileSync(new URL("./fixtures/same_proposal.json", import.meta.url), "utf8"));
const GOAL = "equilibrado", GAME = 1000000;

/** Decky as those answers were given: whether Power Control's there, and what each one says */
function console_(x: any) {
  const g = globalThis as any;
  Object.defineProperty(g, "localStorage", { value: { getItem: () => null }, configurable: true, writable: true });
  g.window = {
    DeckyPluginLoader: { deckyState: { publicState: () => ({ plugins: x.panel ? [{ name: "Panel de Control" }] : [], disabledPlugins: [] }) } },
    DeckyBackend: { call: async (_: string, plugin: string, method: string) => {
      const said = plugin === "SweetSpot" ? { native_tdp_state: x.native } : x.panel;
      if (!said || !(method in said)) throw new Error(`nobody answers ${plugin}.${method}`);
      return said[method];
    } },
  };
}
const each = async (f: (x: any, what: string, live: any) => void) => {
  let n = 0;
  for (const [source, xs] of Object.entries<any[]>(all.answers))
    for (const x of xs) {
      console_(x);
      const live = await pdcTdp(GAME);
      if (!live) throw new Error(`${source}, ${x.name}: nothing read`);
      f(x, `${source}, ${x.name}`, live);
      n++;
    }
  return n;
};

await test("every source, by every way of having the power", async () => {
  const seen = Object.entries<any[]>(all.answers).map(([k, xs]) => [k, [...new Set(xs.map((x) => x.name.split(",")[0]))]]);
  eq(seen, ["manual", "automatic", "learned"].map((k) => [k, ["steamos-manager", "helper", "fixed", "auto"]]));
});

await test("what the backend was told is what the panel tells it", async () => {
  await each((x, what, live) => { if (x.panel) eq(observed(live, pdcInstalled, null), { power: x.saw }, what); });
});

await test("the watts shown are the ones proposed, compared and written", async () => {
  await each((x, what, live) => {
    const v = powerView(x.part, live, x.pending), order = powerOrder(v);
    if (x.part.blocked) return eq([v.rec, v.theirs, order], [null, x.part.blocked === "player_limit", null], what);
    eq([v.rec, v.auto ? v.fps : null], [x.part.value, x.part.fps], what);
    eq([v.rec, v.auto ? v.fps : null], [x.config.recommended, x.config.fps ?? null], what + ": compared");
    if (order) eq([order.watts, order.fps], [x.part.value, x.part.fps], what + ": written");
  });
});

await test("the panel has something to write when the backend offers it, and only then", async () => {
  let yes = 0;
  const n = await each((x, what, live) => { const { todo } = powerView(x.part, live, x.pending); eq(todo, x.offered, what); yes += +todo; });
  if (!yes || yes === n) throw new Error(`${yes} of ${n}: it proves nothing`);
});

await test("the limit there is the one the backend says there is", async () => {
  let n = 0;
  await each((x, what, live) => { if (live.own && !x.pending && x.config?.current != null) { n++; eq(powerView(x.part, live, null).now, x.config.current, what); } });
  if (!n) throw new Error("none looked at");
});

await test("the FPS limit is still to be written for both or for neither", () => {
  const said = all.limits.map((x: any) => {
    const info = { fps_target: x.user, auto_fps: x.auto, fps_cap: x.cap }, todo = limit(info, target(O, info, GOAL, null));
    eq(todo, x.offered, x.name);
    return todo;
  });
  eq([said.includes(true), said.includes(false)], [true, true], "it proves nothing");
});

await test("the FPS on screen are the ones proposed, on every console and wherever they come from", () => {
  for (const x of all.ladders)
    for (const goal of Object.keys(x.auto)) {
      const info = { fps_target: x.user, auto_fps: x.auto }, what = `${x.device}, ${x.kind}, ${goal}`;
      eq(target(O, info, goal, null), x.proposed[goal], what);
    }
  for (const [source, xs] of Object.entries<any[]>(all.answers))
    for (const x of xs) {
      const f = x.fps, said = target(O, { fps_target: f.user, auto_fps: { [GOAL]: f.auto } }, GOAL, null);
      eq([said, said], [f.proposed, f.compared], `${source}, ${x.name}`);
    }
});

await test("the backend says the Automatic FPS of every priority, and the panel has none of its own", () => {
  for (const x of all.ladders) eq(Object.keys(x.auto).sort(), ["bateria", "calidad", "equilibrado"], `${x.device}, ${x.kind}`);
  eq(index.includes("goalFps"), false);
  eq(target(O, { fps_target: null }, GOAL, null), null, "not said: nobody knows, and none is made up");
  eq(target(O, { fps_target: null }, GOAL, { goal: GOAL, config: { fps_limit: { recommended: 45 } } }), 45, "or as it's compared");
});

console.log(`${passed} passed, ${failed} failed`);
if (failed) process.exit(1);
