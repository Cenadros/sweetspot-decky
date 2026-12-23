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
const tick = async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setImmediate(r)); };

/** A fresh copy of the module, on a made-up console. stands: what the backend answers right before each write. */
async function con(stands: (d: any) => any, o = { answers: true }) {
  const has: Record<number, number> = { 21002: 120, 22001: 0, 22002: 5 };
  let first = false;
  const offs: number[] = []; // times the game's own profile was turned off
  const vint = (x: number) => { const o: number[] = []; let v = x; do { let b = v % 128; v = Math.floor(v / 128); if (v) b |= 128; o.push(b); } while (v); return o; };
  const wrote: string[] = [], asked: any[] = [], told: any[] = [], timers: (() => void)[] = [];
  let onState: (b: Uint8Array) => void = () => {}, onSettings: (b: Uint8Array) => void = () => {};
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
    Settings: { SetSetting: (x: string) => { const [k, v] = ints(bytes(x)); wrote.push(`${k / 8}=${v}`); has[k / 8] = v; }, RegisterForSettingsArrayChanges: (f: any) => {
      // the first is the module's own; the others ask what they are right now. Steam sends them to whoever subscribes
      const all = () => new Uint8Array(Object.entries(has).flatMap(([k, v]) => [...vint(Number(k) * 8), ...vint(v)]));
      if (!first) { first = true; onSettings = f; } else if (o.answers) setImmediate(() => f(all()));
      return { unregister() {} };
    } },
    System: { Perf: { UpdateSettings: (b: string) => { wrote.push("profile"); if (bytes(b).slice(-2).join() === "112,0") offs.push(1); }, RegisterForStateChanges: (f: any) => { onState = f; return { unregister() {} }; } } },
  };
  const real = globalThis.setTimeout, realClear = globalThis.clearTimeout;
  let ids = 0;
  const gone = new Set<number>();
  g.setTimeout = (f: () => void) => { const id = ++ids; timers.push(() => { if (!gone.has(id)) f(); }); return id; };
  g.clearTimeout = (id: number) => { gone.add(id); };
  const f = join(dir, `m${n++}.ts`);
  writeFileSync(f, readFileSync(SRC + "steamperf.ts", "utf8").replace('import { callable } from "@decky/api";', "const callable: any = (globalThis as any).__callable;")
    .replace('"./trialqueue"', JSON.stringify(pathToFileURL(SRC + "trialqueue.ts").href)));
  const m = await import(pathToFileURL(f).href);
  m.steamPerfStart();
  const num = (key: number, x: number) => [...vint(key), ...vint(x)];
  /** The game on screen, and the one whose own profile is in use (0: everybody's). */
  const screen = (app: number, own = app) => onState(new Uint8Array([...num(24, app), ...num(32, own)]));
  /** What Steam says its settings are now. */
  const settings = (s: Record<number, number>, tell = true) => { Object.assign(has, s); if (tell) onSettings(new Uint8Array(Object.entries(s).flatMap(([k, v]) => [...num(Number(k) * 8, v)]))); };
  /** Steam's answer leaves the power limit out, and has this many others. */
  const only = (k: number) => { delete has[22001]; delete has[22002]; delete has[21002]; for (let i = 0; i < k; i++) has[1000 + i] = 1; };
  const loaded = async () => { await tick(); timers.splice(0).forEach((x) => x()); await tick(); await tick(); };
  return { m, o, only, offs, wrote, asked, told, screen, settings, loaded, done: () => { g.setTimeout = real; g.clearTimeout = realClear; } };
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
  eq(c.told, [{ watts: 15, fps: 60, req: 3 }]);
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

const own = (c: any) => c.asked.at(-1).there;

await test("a first write: turned on, and asked again once Steam says it's on and has loaded it", async () => {
  const answers = [true, false];
  const c = await con(() => answers.shift());
  c.m.steamPerfWant(7, { ...W, enable: true });
  c.screen(7, 0);
  await c.loaded();
  eq(c.wrote, ["profile"]);
  c.screen(7, 7);
  await c.loaded();
  eq([c.wrote, c.asked.length], [["profile"], 2], "the player changed their mind in the meantime");
  c.done();
});

await test("Steam never says it's on: nothing is written, it's said once and it goes on waiting", async () => {
  for (const other of [0, 99]) { // everybody's, or another game's
    const c = await con(() => true);
    c.m.steamPerfWant(7, { ...W, enable: true });
    c.screen(7, other);
    for (let i = 0; i < 12; i++) await c.loaded();
    eq([c.wrote, c.told], [["profile", "profile", "profile"], [{ failed: true, req: 3, watts: 15, fps: 60 }]], `other ${other}: asked three times`);
    c.screen(7, 7); // at last
    await c.loaded();
    eq([c.wrote.includes(TDP), c.wrote.includes(FPS), c.told.length], [true, true, 2], "it was still waiting");
    c.done();
  }
});

await test("late, at any of the tries: written after it, never before", async () => {
  for (let late = 0; late < 6; late++) {
    const c = await con(() => true);
    c.m.steamPerfWant(7, { ...W, enable: true });
    c.screen(7, 0);
    for (let i = 0; i <= late; i++) await c.loaded();
    eq(c.wrote.filter((x) => x !== "profile"), [], `late ${late}`);
    c.screen(7, 7);
    eq(c.wrote.filter((x) => x !== "profile"), [], "nor before Steam sends what's in it");
    await c.loaded();
    eq(c.wrote.includes(TDP), true, `late ${late}`);
    c.done();
  }
});

await test("what Steam really loaded is what the backend is asked about, the same watts as the general limit or not", async () => {
  for (const [shared, there] of [[20, 20], [20, 9], [0, 9], [0, 0]]) {
    const c = await con((d) => !(d.watts && d.there.own && d.there.watts)); // (the backend's rule)
    c.m.steamPerfWant(7, { ...W, enable: true });
    c.screen(7, 0);
    c.settings({ 22001: shared ? 1 : 0, 22002: shared || 15 });
    await c.loaded();
    eq(own(c), { own: false, watts: shared });
    c.screen(7, 7);
    c.settings({ 22001: there ? 1 : 0, 22002: there || 5 });
    await tick(); await tick();
    eq(own(c), { own: true, watts: there }, `${shared} ${there}`);
    eq(c.wrote.includes("22002=15"), there === 0, "a limit that SweetSpot didn't leave: not written over, whatever the general one is");
    if (there) { // what's left of it, handed over again by the backend
      c.m.steamPerfWant(7, { fps: 60, req: 4 });
      await c.loaded();
      eq([c.wrote.includes(FPS), c.wrote.includes("22002=15"), c.offs.length], [true, false, 0], "the FPS limit goes on, in the game's own profile");
    }
    eq(c.told.some((x) => x.player), false, "Steam loading it isn't the player moving it");
    c.done();
  }
});

await test("Steam's settings come late, or not at all: what's really there is asked for before writing, and not known isn't written over", async () => {
  // late: they come after Steam said it's on, and after the wait; what's asked for right then is what counts
  let c = await con((d) => !(d.watts && d.there.own && d.there.watts));
  c.m.steamPerfWant(7, { ...W, enable: true });
  c.screen(7, 0);
  c.settings({ 22001: 1, 22002: 20 });
  await c.loaded();
  c.screen(7, 7);
  c.settings({ 22001: 1, 22002: 9 }, false); // loaded, and not told yet
  await c.loaded();
  eq([own(c), c.wrote.includes(FPS)], [{ own: true, watts: 9 }, false]);
  c.settings({ 22001: 1, 22002: 9 }); // told at last
  await tick();
  eq(c.wrote.includes(TDP), false);
  c.done();
  // no answer at all
  c = await con(() => true, { answers: false });
  c.m.steamPerfWant(7, { ...W });
  c.screen(7, 7);
  for (let i = 0; i < 14; i++) await c.loaded();
  eq([c.wrote, c.asked, c.told], [[], [], [{ failed: true, req: 3, watts: 15, fps: 60 }]], "nothing written, said once, still waiting");
  c.o.answers = true;
  c.settings({ 21002: 90 });
  await c.loaded();
  eq(c.wrote.includes(TDP), true, "it answers again");
  c.done();
  c = await con(() => true, { answers: false });
  c.m.steamPerfWant(7, { fps: 60, req: 3 });
  c.screen(7, 7);
  for (let i = 0; i < 3; i++) await c.loaded();
  eq(c.wrote.includes(FPS), true, "an FPS limit doesn't touch the power one");
  c.done();
});

await test("a setting never used isn't in Steam's answer: no limit. A change of something else isn't an answer", async () => {
  for (const [n, writes] of [[20, true], [3, false]] as const) {
    const c = await con(() => true);
    c.only(n);
    c.m.steamPerfWant(7, { ...W });
    c.screen(7, 7);
    for (let i = 0; i < 3; i++) await c.loaded();
    eq(c.wrote.includes(TDP), writes, `${n} settings`);
    if (writes) eq(own(c), { own: true, watts: 0 });
    c.done();
  }
});

await test("the player moves the slider in it meanwhile: it isn't turned off", async () => {
  const c = await con((d) => !d.watts || !d.there.own);
  c.m.steamPerfWant(7, { watts: 15, req: 1, enable: true });
  c.screen(7, 0);
  await c.loaded();
  c.screen(7, 7);
  await c.loaded();
  await tick();
  c.settings({ 22001: 1, 22002: 13 });
  for (let i = 0; i < 3; i++) await c.loaded();
  eq([c.wrote, c.told], [["profile"], [{ watts: 13, player: true, own: true }]]);
  c.done();
});

await test("once the plugin stops, nothing of it goes on", async () => {
  for (const answers of [true, false]) {
    const c = await con((d) => !d.there.own, { answers });
    c.m.steamPerfWant(7, { watts: 15, req: 1, enable: true });
    c.screen(7, 0);
    await c.loaded();
    c.screen(7, 7);
    await c.loaded();
    const n = c.wrote.length;
    c.m.steamPerfStop();
    c.o.answers = true;
    for (let i = 0; i < 4; i++) await c.loaded();
    eq(c.wrote.length, n, `answers ${answers}`);
    c.done();
  }
});

await test("turned on and then nothing to write: back as the player had it; with something written, it stays", async () => {
  for (const later of [false, true]) {
    const c = await con((d) => !d.watts || !d.there.own);
    c.m.steamPerfWant(7, { watts: 15, req: 1, enable: true });
    c.screen(7, 0);
    await c.loaded();
    c.screen(7, 7);
    await c.loaded();
    if (later) c.m.steamPerfWant(7, { fps: 60, req: 2 }); // (what's left of it, handed over again by the backend)
    await tick();
    for (let i = 0; i < 3; i++) await c.loaded();
    eq(c.wrote.filter((x) => x === "profile").length, later ? 1 : 2, `later ${later}`);
    eq(c.told.some((x) => x.player), false, "nothing of it is the player's doing");
    c.done();
  }
});

await test("pressed just after turning it off: the order goes on, and isn't wiped by the news of it", async () => {
  const c = await con(() => true);
  c.screen(7, 7);
  await c.loaded();
  c.screen(7, 0);
  c.m.steamPerfWant(7, { watts: 12, req: 9 });
  for (let i = 0; i < 2; i++) await c.loaded();
  eq(c.told, []);
  c.screen(7, 7);
  await c.loaded();
  eq([c.wrote.includes("22002=12"), c.told.length], [true, 1]);
  c.done();
});

await test("another game comes on screen while it's being turned on: nothing for either, and asked anew", async () => {
  const c = await con(() => true);
  c.m.steamPerfWant(7, { ...W, enable: true });
  c.screen(7, 0);
  await c.loaded();
  c.screen(8, 0);
  c.screen(8, 7); // the one that was asked for, at last, with another game on screen
  for (let i = 0; i < 8; i++) await c.loaded();
  eq([c.wrote, c.told], [["profile"], []], "8 has nothing to write, and 7 isn't there");
  c.screen(7, 0);
  await c.loaded();
  eq(c.wrote, ["profile", "profile"]);
  c.screen(7, 7);
  await c.loaded();
  eq([c.wrote.includes(TDP), own(c).own], [true, true]);
  c.done();
});

await test("a comparison's temporary limit, and its return: the same rule", async () => {
  for (const restore of [false, true]) {
    const c = await con(() => true);
    c.screen(7, 0);
    await c.loaded();
    c.m.steamPerfTrial(7, { tid: "t", req: 1, watts: 13, restore });
    for (let i = 0; i < 8; i++) await c.loaded();
    eq(c.wrote, ["profile", "profile", "profile"], "never in everybody's");
    c.screen(7, 7);
    await c.loaded(); await c.loaded();
    eq(c.wrote.includes("22002=13"), true, "it went on waiting");
    c.done();
  }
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

await test("turned off by the player or by SweetSpot, a new write in the same session turns it on and waits for Steam to say so", async () => {
  for (const who of ["player", "sweetspot"]) {
    const c = await con(() => true);
    c.m.steamPerfWant(7, { ...W });
    c.screen(7, 7);
    await c.loaded();
    eq(c.wrote.includes(TDP), true);
    if (who === "sweetspot") c.m.steamPerfWant(7, { off: true });
    c.screen(7, 0);
    await c.loaded();
    c.wrote.length = 0;
    c.m.steamPerfWant(7, { watts: 12, req: 9 }); // (the backend may not know yet that it's off)
    for (let i = 0; i < 3; i++) await c.loaded();
    eq(c.wrote.filter((x) => x !== "profile"), [], who);
    c.screen(7, 7);
    await c.loaded();
    eq(c.wrote.includes("22002=12"), true, who);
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
