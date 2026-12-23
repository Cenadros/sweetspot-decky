// The real Power Control adapter (src/pdc.ts) on a made-up DeckyBackend: node --experimental-strip-types tests/frontend/pdc.test.ts
import { nativeWriteTdp, pdcTdp, pdcWriteAuto, pdcWriteTdp } from "../../src/pdc.ts";

let passed = 0, failed = 0;
const eq = (a: unknown, b: unknown, m = "") => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${m}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`); };
async function test(name: string, f: () => Promise<void>) {
  try { await f(); passed++; console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n${(e as Error).stack}`); }
}
/** What each of Panel's methods answers (a function: called); calls: what was asked, by plugin. */
function backend(answers: Record<string, any>, installed: () => boolean = () => true) {
  const calls: string[] = [];
  const g = globalThis as any;
  g.localStorage = { getItem: () => null };
  g.window = {
    DeckyPluginLoader: { deckyState: { publicState: () => ({ plugins: installed() ? [{ name: "Panel de Control" }] : [] }) } },
    DeckyBackend: { call: async (_r: string, plugin: string, m: string, ...a: any[]) => {
      calls.push(plugin === "Panel de Control" ? m : `${plugin}:${m}`);
      const x = m in answers ? answers[m] : { appid: "7" };
      return typeof x === "function" ? x(...a) : x;
    } },
  };
  return calls;
}
const AUTO = "set_auto_tdp", CONF = "set_auto_tdp_config", WATTS = "set_tdp_watts", STATE = "get_tdp_state";
const good = { [AUTO]: (on: boolean) => ({ auto_tdp: on }), [CONF]: { appid: "7" }, [WATTS]: { ok: true, applied_w: 10 } };

await test("taken: every step, in Panel's order", async () => {
  let c = backend(good);
  eq([await pdcWriteTdp("7", 10), c], [true, [STATE, AUTO, STATE, WATTS, STATE]]);
  c = backend(good);
  eq([await pdcWriteAuto("7", 40, 10), c], [true, [STATE, CONF, STATE, AUTO, STATE]]);
});

await test("refused at any step: false, and the next one isn't tried", async () => {
  const no: any[] = [false, { ok: false, detail: "stale-context" }, null, undefined, () => { throw new Error("away"); }];
  for (const x of no) {
    for (const [write, steps] of [[() => pdcWriteTdp("7", 10), [AUTO, WATTS]], [() => pdcWriteAuto("7", 40, 10), [CONF, AUTO]]] as const)
      for (let i = 0; i < steps.length; i++) {
        const c = backend({ ...good, [steps[i]]: x });
        eq([await write(), c], [false, [STATE, steps[0], STATE, steps[1]].slice(0, 2 * i + 2)], `${steps[i]} ${String(x)}`);
      }
  }
});

await test("ignored without an error: Panel's own answer says Auto-TDP is as it was", async () => {
  let c = backend({ ...good, [AUTO]: { auto_tdp: true } });
  eq([await pdcWriteTdp("7", 10), c], [false, [STATE, AUTO]]);
  c = backend({ ...good, [AUTO]: { auto_tdp: false } });
  eq(await pdcWriteAuto("7", 40, 10), false);
});

await test("another game in Panel, or no state: nothing is written", async () => {
  for (const x of [{ appid: "8" }, { appid: null }, false, null]) {
    const c = backend({ ...good, [STATE]: x });
    eq([await pdcWriteTdp("7", 10), await pdcWriteAuto("7", 40, 10), c], [false, false, [STATE, STATE]]);
  }
});

await test("the game changes between steps: what's left isn't sent, and it isn't called done", async () => {
  // at: how many times Panel still says it's this game
  const run = async (at: number, write: () => Promise<any>) => {
    let n = 0;
    const c = backend({ ...good, [STATE]: () => ({ appid: n++ < at ? "7" : "8" }) });
    return [await write(), c.filter((x) => x !== STATE)];
  };
  const fixed = () => pdcWriteTdp("7", 10), auto = () => pdcWriteAuto("7", 40, 10);
  eq([await run(0, fixed), await run(1, fixed), await run(2, fixed)], [[false, []], [false, [AUTO]], ["unknown", [AUTO, WATTS]]]);
  eq([await run(0, auto), await run(1, auto), await run(2, auto)], [[false, []], [false, [CONF]], ["unknown", [CONF, AUTO]]]);
  // it ignored the order because the game had just changed: it answers with the other one's state
  const c = backend({ ...good, [CONF]: { appid: "8" } });
  eq([await auto(), c], [false, [STATE, CONF]]);
});

await test("the turn of whoever asked ends between steps: what's left isn't sent", async () => {
  for (const [write, first] of [[(l: any) => pdcWriteTdp("7", 10, l), AUTO], [(l: any) => pdcWriteAuto("7", 40, 10, l), CONF]] as const) {
    let live = true;
    const over = (r: any) => () => { live = false; return r; };
    let c = backend({ ...good, [first]: over({ appid: "7", auto_tdp: false }) });
    eq([await write(() => live), c.filter((x) => x !== STATE)], [false, [first]]);
    live = true;
    c = backend({ ...good, [STATE]: over({ appid: "7" }) });
    eq([await write(() => live), c], [false, [STATE]], "while it was asked which game it is");
  }
});

await test("without Panel, or gone halfway: never SweetSpot's own limit instead", async () => {
  let c = backend(good, () => false);
  eq([await pdcWriteTdp("7", 10), await pdcWriteAuto("7", 40, 10), c], [false, false, []]);
  let there = true;
  c = backend({ ...good, [AUTO]: () => { there = false; return { auto_tdp: false }; } }, () => there);
  eq([await pdcWriteTdp("7", 10), c], [false, [STATE, AUTO]]);
});

await test("read: a game's own profile equal to the global one isn't listed, and is still its own", async () => {
  const st = { supported: true, appid: "7", has_game_profile: true, follows_global: false, global_watts: 15,
    auto_config: { enabled: false, target_fps: 40 }, global_auto_config: { enabled: false, target_fps: 40 } }; // (its real answer has no auto_tdp)
  const read = async (s: any, rows: any[] = []) => { backend({ [STATE]: s, list_game_profiles: rows }); const r = await pdcTdp(7); return r && [r.own, r.watts, r.auto, r.targetFps]; };
  eq(await read(st), [true, 15, false, 40]);
  eq(await read({ ...st, auto_config: { enabled: true, target_fps: 40 } }), [true, 15, true, 40]);
  eq((await read({ ...st, follows_global: true }))![0], false, "it follows the global one");
  eq(await read({ ...st, has_game_profile: false, follows_global: true, global_auto_config: { enabled: true } }), [false, 15, true, null], "the global one's Auto-TDP");
  eq((await read({ ...st, has_game_profile: false }))![0], false);
  eq((await read({ ...st, appid: "8" }))![0], false, "that's said of another game");
  eq(await read(st, [{ appid: "7", tdp: { pl1: 10, auto: false, target_fps: 60, follows_global: false } }]), [true, 10, false, 60]);
});

await test("SweetSpot's own limit: only a plain yes counts", async () => {
  for (const [x, r] of [[true, true], [false, false], [null, false], [{ ok: false }, false]] as const) {
    const c = backend({ set_native_tdp: x });
    eq([await nativeWriteTdp(7, 10), c], [r, ["SweetSpot:set_native_tdp"]]);
  }
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
