// The real Power Control adapter (src/pdc.ts) on a made-up DeckyBackend: node --experimental-strip-types tests/frontend/pdc.test.ts
import { nativeWriteTdp, pdcWriteAuto, pdcWriteTdp } from "../../src/pdc.ts";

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
  eq([await pdcWriteTdp("7", 10), c], [true, [STATE, AUTO, WATTS]]);
  c = backend(good);
  eq([await pdcWriteAuto("7", 40, 10), c], [true, [STATE, CONF, AUTO]]);
});

await test("refused at any step: false, and the next one isn't tried", async () => {
  const no: any[] = [false, { ok: false, detail: "stale-context" }, null, undefined, () => { throw new Error("away"); }];
  for (const x of no) {
    for (const [write, steps] of [[() => pdcWriteTdp("7", 10), [AUTO, WATTS]], [() => pdcWriteAuto("7", 40, 10), [CONF, AUTO]]] as const)
      for (let i = 0; i < steps.length; i++) {
        const c = backend({ ...good, [steps[i]]: x });
        eq([await write(), c], [false, [STATE, ...steps.slice(0, i + 1)]], `${steps[i]} ${String(x)}`);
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

await test("without Panel, or gone halfway: never SweetSpot's own limit instead", async () => {
  let c = backend(good, () => false);
  eq([await pdcWriteTdp("7", 10), await pdcWriteAuto("7", 40, 10), c], [false, false, []]);
  let there = true;
  c = backend({ ...good, [AUTO]: () => { there = false; return { auto_tdp: false }; } }, () => there);
  eq([await pdcWriteTdp("7", 10), c], [false, [STATE, AUTO]]);
});

await test("SweetSpot's own limit: only a plain yes counts", async () => {
  for (const [x, r] of [[true, true], [false, false], [null, false], [{ ok: false }, false]] as const) {
    const c = backend({ set_native_tdp: x });
    eq([await nativeWriteTdp(7, 10), c], [r, ["SweetSpot:set_native_tdp"]]);
  }
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
