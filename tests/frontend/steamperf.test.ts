// What reaches Steam's profile from the panel (src/steamperf.ts), with a made-up SteamClient and backend: node
// --experimental-strip-types tests/frontend/steamperf.test.ts. Its imports are replaced in a temporary copy; no Steam.
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const SRC = fileURLToPath(new URL("../../src/", import.meta.url));
const dir = mkdtempSync(join(tmpdir(), "sweetspot-steamperf-"));
process.on("exit", () => rmSync(dir, { recursive: true, force: true }));
let n = 0, passed = 0, failed = 0;
function eq(a: unknown, b: unknown, msg = "") {
  if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${msg}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`);
}
const tick = () => new Promise((r) => setImmediate(r));

/** A fresh copy of the module, on a made-up console. stands: what the backend answers right before each write. */
async function con(stands: (d: any) => any) {
  const wrote: string[] = [], asked: any[] = [], told: any[] = [], timers: (() => void)[] = [];
  let onState: (b: Uint8Array) => void = () => {};
  const g = globalThis as any;
  g.__callable = (m: string) => async (_a: number, d: string) => {
    if (m === "steam_perf_check") { asked.push(JSON.parse(d)); return stands(JSON.parse(d)); }
    if (m === "steam_written") told.push(JSON.parse(d));
    return true;
  };
  g.window = {};
  const bytes = (b64: string) => [...atob(b64)].map((c) => c.charCodeAt(0));
  const ints = (b: number[]) => { const o: number[] = []; let i = 0; while (i < b.length) { let r = 0, s = 1, c; do { c = b[i++]; r += (c & 127) * s; s *= 128; } while (c & 128); o.push(r); } return o; };
  g.SteamClient = {
    Settings: { SetSetting: (x: string) => { const [k, v] = ints(bytes(x)); wrote.push(`${k / 8}=${v}`); }, RegisterForSettingsArrayChanges: () => ({ unregister() {} }) },
    System: { Perf: { UpdateSettings: () => wrote.push("profile"), RegisterForStateChanges: (f: any) => { onState = f; return { unregister() {} }; } } },
  };
  const real = globalThis.setTimeout;
  g.setTimeout = (f: () => void) => { timers.push(f); return timers.length; };
  const f = join(dir, `m${n++}.ts`);
  writeFileSync(f, readFileSync(SRC + "steamperf.ts", "utf8").replace('import { callable } from "@decky/api";', "const callable: any = (globalThis as any).__callable;")
    .replace('"./trialqueue"', JSON.stringify(pathToFileURL(SRC + "trialqueue.ts").href)));
  const m = await import(pathToFileURL(f).href);
  m.steamPerfStart();
  const num = (key: number, x: number) => { const o = [key]; let v = x; do { let b = v % 128; v = Math.floor(v / 128); if (v) b |= 128; o.push(b); } while (v); return o; };
  /** The game on screen, and the one whose own profile is in use (0: everybody's). */
  const screen = (app: number, own = app) => onState(new Uint8Array([...num(24, app), ...num(32, own)]));
  const loaded = async () => { timers.splice(0).forEach((x) => x()); await tick(); await tick(); };
  return { m, wrote, asked, told, screen, loaded, done: () => { g.setTimeout = real; } };
}
async function test(name: string, f: () => Promise<void>) {
  try { await f(); passed++; console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n${(e as Error).stack}`); }
}
const W = { watts: 15, fps: 60, req: 3 };
const FPS = "21002=60", TDP = "22002=15";

await test("handed over with the game closed: written when it's on screen, once asked and standing", async () => {
  const c = await con(() => true);
  c.m.steamPerfWant(7, { ...W });
  await c.loaded();
  eq([c.wrote, c.asked], [[], []], "nothing with no game on screen");
  c.screen(7);
  await c.loaded();
  eq([c.wrote.includes(FPS), c.wrote.includes(TDP), c.asked.length], [true, true, 1]);
  eq(c.told, [{ watts: 15, fps: 60, made: false, there: 15, req: 3 }]);
  c.done();
});

await test("the player no longer wants it: what the panel kept is never written, nor the game's profile turned on", async () => {
  const c = await con(() => false);
  c.m.steamPerfWant(7, { ...W, enable: true });
  c.screen(7);
  await c.loaded();
  await c.loaded();
  eq([c.wrote, c.told, c.asked.length], [[], [], 1]);
  c.screen(8);
  await c.loaded();
  c.screen(7);
  await c.loaded();
  eq([c.wrote, c.asked.length], [[], 1], "nor the next time it opens");
  c.done();
});

await test("a first write: asked again once Steam has loaded the profile it turned on", async () => {
  const answers = [true, false];
  const c = await con(() => answers.shift());
  c.m.steamPerfWant(7, { ...W, enable: true });
  c.screen(7);
  await c.loaded();
  eq(c.wrote, ["profile"]);
  await c.loaded();
  eq([c.wrote, c.asked.length], [["profile"], 2], "the player changed their mind in those 5 s");
  c.done();
});

await test("left the screen, replaced or no answer while asking: not written on that answer", async () => {
  const waits: ((v: boolean) => void)[] = [];
  const free = (v: boolean) => waits.shift()!(v);
  let c = await con(() => new Promise((r) => { waits.push(r); }));
  c.m.steamPerfWant(7, { ...W });
  c.screen(7);
  await c.loaded();
  c.screen(8);
  free(true);
  await c.loaded();
  eq(c.wrote, [], "another game is on screen");
  c.screen(7);
  await c.loaded();
  eq([c.wrote, c.asked.length], [[], 2], "asked again when it's back");
  c.m.steamPerfWant(7, { fps: 40, req: 4 });
  free(true);
  await tick(); await tick();
  eq([c.asked[2], c.wrote], [{ fps: 40, req: 4, there: { own: true, watts: 0 } }, []], "the newer one is asked for itself");
  free(true);
  await tick(); await tick();
  eq([c.wrote.includes("21002=40"), c.wrote.includes(FPS)], [true, false]);
  c.done();
  c = await con(() => { throw new Error("backend away"); });
  c.m.steamPerfWant(7, { ...W });
  c.screen(7);
  await c.loaded();
  eq(c.wrote, [], "it can't say it stands");
  c.done();
});

await test("the game's own profile turned off with it on screen: said, once", async () => {
  const c = await con(() => true);
  const state = (own: number) => c.screen(7, own);
  state(7);
  await c.loaded();
  state(7); state(0); state(0);
  await tick();
  eq(c.told, [], "not at once: it may be on its way to something else");
  await c.loaded();
  eq(c.told, [{ player: true, off: true, own: false, profile: true }]);
  state(7); state(0); state(7);
  await c.loaded();
  eq(c.told.length, 1, "off and on again: nothing happened");
  c.screen(8, 0);
  await tick();
  eq(c.told.length, 1, "another game coming on screen isn't that");
  c.done();
});

await test("turned off by the player or by SweetSpot, a new write in the same session turns it on and waits: never in everybody's", async () => {
  for (const who of ["player", "sweetspot"]) {
    const c = await con(() => true);
    c.m.steamPerfWant(7, { ...W, enable: true });
    c.screen(7, 0);
    await c.loaded();
    c.screen(7, 7);
    await c.loaded();
    if (who === "player") c.screen(7, 0); else c.m.steamPerfWant(7, { off: true });
    await tick();
    c.wrote.length = 0;
    c.m.steamPerfWant(7, { watts: 12, req: 9, enable: true });
    await tick(); await tick();
    eq(c.wrote, ["profile"], who + ": only turned on, for now");
    await c.loaded();
    eq([c.wrote.includes("22002=12"), c.told.at(-1).made], [true, true], who);
    c.done();
  }
});

await test("its profile is off and the backend doesn't know: turned on and waited for all the same, once", async () => {
  const c = await con(() => true);
  c.m.steamPerfWant(7, { watts: 18, req: 4 });
  c.screen(7, 0); // turned off while SweetSpot wasn't running
  await c.loaded();
  eq(c.wrote, ["profile"], "nothing of the game's goes in everybody's");
  await c.loaded();
  eq([c.wrote.includes("22002=18"), c.told.map((x) => [x.watts, x.made])], [true, [[18, false]]]);
  c.wrote.length = 0;
  c.m.steamPerfWant(7, { watts: 12, req: 5 });
  await tick(); await tick();
  eq(c.wrote.includes("22002=12"), true, "Steam not saying it's on doesn't hold the next ones");
  c.done();
});

await test("what's in a profile SweetSpot has just turned on is Steam's copy; in one that was on, it isn't", async () => {
  for (const own of [0, 7]) {
    const c = await con(() => true);
    c.m.steamPerfWant(7, { fps: 40, req: 1, enable: true });
    c.screen(7, own);
    await c.loaded();
    await c.loaded();
    eq(c.told.map((x) => x.made), [own === 0], `own ${own}`);
    c.done();
  }
});

await test("going back to the shared profile (a Restore) isn't asked", async () => {
  const c = await con(() => false);
  c.m.steamPerfWant(7, { off: true });
  c.screen(7);
  await c.loaded();
  eq([c.wrote, c.told, c.asked], [["profile"], [{ off: true }], []]);
  c.done();
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
