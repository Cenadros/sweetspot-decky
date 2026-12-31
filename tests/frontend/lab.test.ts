// One FPS reading as the panel sends it to the backend (src/lab.ts), and which ones it sends (src/index.tsx, sampleSession, compiled on the spot as it's written there: a made-up
// Steam, clock and reader): node --experimental-strip-types tests/frontend/lab.test.ts
import assert from "node:assert/strict";
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { orIf, readFps, toReading, whileOn } from "../../src/lab.ts";

const w = [60, 58, 61, 40, 60, 61, 60, 60];
assert.deepEqual(toReading(w, "gamescope"), { avg: 57.5, low: 40, n: 8, source: "gamescope" });
assert.deepEqual(w, [60, 58, 61, 40, 60, 61, 60, 60], "the windows are left as they came");
assert.equal(toReading([60, 60, 60], "gamescope"), null, "too few");
assert.equal(toReading([60, 60, 60, 0, NaN, -1, Infinity], "panel"), null, "windows without FPS aren't windows at 0 FPS");
assert.deepEqual(toReading([9, 100, 100, 100], "panel")?.low, 9, "compared as numbers");

// gamescope's reader first; Power Control's only when it fails, and it says so
const calls: string[] = [];
let own: any = { windows: [60, 60, 60, 60] };
(globalThis as any).window = {
  DeckyBackend: { call: async (_r: string, who: string, m: string) => (calls.push(`${who}:${m}`), who === "SweetSpot" ? own : { fps: 30 }) },
};
assert.deepEqual(await readFps(1, 1), { avg: 60, low: 60, n: 4, source: "gamescope" });
own = { fps: null, windows: [] };
assert.equal(await readFps(1, 1), null, "it answered, with nothing on screen: nothing is made up from elsewhere");
assert.ok(calls.every((c) => c === "SweetSpot:sample_fps"), String(calls));
own = { error: "no protocol" };
assert.equal((await readFps(1, 2))?.source, "panel");

const ts = createRequire(realpathSync(new URL("../../node_modules/@decky/rollup/package.json", import.meta.url)))("typescript");
let passed = 0, failed = 0;
async function test(name: string, f: () => Promise<void> | void) {
  try { await f(); passed++; console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n${(e as Error).stack}`); }
}
function eq(a: unknown, b: unknown, msg = "") {
  if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${msg}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`);
}
const index = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
const from = "const sampling = new Set<number>();", i = index.indexOf(from), j = index.indexOf("\n}\n", i) + 3;
if (i < 0 || j < 3 || index.indexOf(from, i + 1) >= 0) throw new Error("sampleSession isn't where it was");
const js = ts.transpileModule(index.slice(i, j), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h" } }).outputText;
const settle = async () => { for (let k = 0; k < 40; k++) await Promise.resolve(); };
const GAME = 1, OTHER = 2;

/** A game open and on screen; read() says what a reading gives, in so many ms */
function session(read: { ms: number; fps?: number } = { ms: 4000 }) {
  let now = 0, id = 0;
  const timers = new Map<number, { at: number; f: () => void; every?: number }>();
  const steam: any = { RunningApps: [{ appid: GAME }], MainRunningApp: { appid: GAME } };
  const sent: number[][] = [], checked: unknown[] = [];
  let reads = 0;
  const env: Record<string, unknown> = {
    Router: steam,
    setTimeout: (f: () => void, ms: number) => (timers.set(++id, { at: now + ms, f }), id),
    setInterval: (f: () => void, ms: number) => (timers.set(++id, { at: now + ms, f, every: ms }), id),
    clearTimeout: (k: number) => void timers.delete(k), clearInterval: (k: number) => void timers.delete(k),
    orIf, whileOn: (on: () => boolean, f: () => Promise<any>) => whileOn(on, f, { set: env.setInterval as any, clear: env.clearInterval as any }),
    readFps: () => (reads++, new Promise((ok) => timers.set(++id, { at: now + read.ms, f: () => ok({ avg: read.fps ?? 60, low: 1, n: 8, source: "gamescope" }) }))),
    addFps: async (...a: number[]) => (sent.push(a), true), liveCheck: async (_: number, avg: unknown) => (checked.push(avg), []),
    toaster: { toast: () => {} }, appName: String, h: () => null, AllyIcon: "icon", openAllyTab: () => {}, lastTab: "",
  };
  const run = new Function(...Object.keys(env), `${js}\nreturn sampleSession;`)(...Object.values(env));
  const done = run(GAME) as Promise<void>;
  return {
    steam, sent, checked, timers, done, reads: () => reads, again: () => void run(GAME),
    pass: async (ms: number) => {
      const end = now + ms;
      await settle();
      for (;;) {
        const next = [...timers].filter(([, x]) => x.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
        if (!next) break;
        now = next[1].at;
        next[1].every ? (next[1].at += next[1].every) : timers.delete(next[0]);
        next[1].f();
        await settle();
      }
      now = end;
    },
  };
}
const away = (s: any, to: number | null) => { s.steam.MainRunningApp = to ? { appid: to } : undefined; };

await test("a game on screen all along: a reading every half a minute, after the first minute", async () => {
  const s = session();
  await s.pass(59999), eq([s.reads(), s.sent.length], [0, 0]);
  await s.pass(1 + 34000 * 3);
  eq([s.sent.length, s.sent[0], s.checked], [3, [GAME, 60, 1, 8, "gamescope"], [60, 60, 60]]);
});

await test("out of the game and back while it was being read: that reading isn't the game's, and the next one is", async () => {
  for (const to of [null, OTHER]) for (const [out, back] of [[100, 3900], [1000, 1600], [3000, 3999]]) {
    const s = session();
    await s.pass(60000 + out), away(s, to);
    await s.pass(back - out), away(s, GAME);
    await s.pass(4000 - back + 1);
    eq([s.sent, s.checked], [[], [null]], `${to}, from ${out} to ${back}`);
    await s.pass(34000);
    eq([s.sent.length, s.checked], [1, [null, 60]]);
  }
});

await test("closed and opened again while a slow reader was at it: nothing of the one before is the new session's", async () => {
  const s = session({ ms: 16000 });
  await s.pass(62000), (s.steam.RunningApps = []), away(s, null);
  await s.pass(9000), (s.steam.RunningApps = [{ appid: GAME }]), away(s, GAME);
  await s.pass(6000);
  eq(s.sent, []);
});

await test("a reader that fails: nothing's left looking", async () => {
  const set = new Set<number>(), clock = { set: () => (set.add(1), 1), clear: (h: number) => set.delete(h) };
  await assert.rejects(whileOn(() => true, () => Promise.reject(new Error("made up")), clock));
  eq([set.size, await whileOn(() => true, async () => null, clock), await whileOn(() => false, async () => 1, clock), set.size], [0, null, null, 0]);
});

await test("Steam can't say what's on screen for a moment, or the reader fails: nothing's sent nor left running, and the next reading is", async () => {
  for (const [out, back] of [[1000, 1600], [3700, 4100]]) {
    const s = session(), say = Object.getOwnPropertyDescriptor(s.steam, "MainRunningApp")!;
    await s.pass(60000 + out);
    Object.defineProperty(s.steam, "MainRunningApp", { configurable: true, get: () => { throw new Error("made up"); } });
    await s.pass(back - out), Object.defineProperty(s.steam, "MainRunningApp", say);
    await s.pass(6000 - back);
    eq([s.sent.length, s.checked, s.timers.size], [0, [null], 1], `from ${out} to ${back}: only the wait for the next one`);
    await s.pass(33000), eq([s.sent.length, s.checked], [1, [null, 60]]);
  }
});

await test("a reader that takes an hour, or never answers: nothing's left looking from the moment the game isn't there, and no second reading begins beside it", async () => {
  for (const to of [null, OTHER]) for (const closed of [true, false]) {
    const z = session({ ms: 3600000 });
    await z.pass(61000), eq(z.timers.size, 2, "the reader's own, and the looks");
    if (closed) z.steam.RunningApps = [];
    away(z, to), await z.pass(250), eq([z.timers.size, z.sent.length], [1, 0], `${to} ${closed}: only the reader's own`);
    if (!closed) away(z, GAME);
    z.again(), await z.pass(120000);
    eq([z.timers.size, z.reads(), z.sent.length], [1, 1, 0], `${to} ${closed}: back, or opened again`);
  }
  const z = session({ ms: 3600000 }); // (and once it does answer, it's as ever)
  await z.pass(61000), away(z, null), await z.pass(1000), away(z, GAME);
  await z.pass(3600000), eq([z.sent.length, z.checked, z.timers.size], [0, [null], 1]);
  z.steam.RunningApps = [], away(z, null), await z.pass(30000), await z.done, eq(z.timers.size, 0);
});

await test("Steam fails right as a reading would begin, or as it's asked whether the game's open: that one's left out, and the next one is read", async () => {
  for (const what of ["MainRunningApp", "RunningApps"]) for (const nth of [0, 1]) {
    const s = session(), say = Object.getOwnPropertyDescriptor(s.steam, what)!, at = 60000 + 34000 * nth;
    await s.pass(at - 1), Object.defineProperty(s.steam, what, { configurable: true, get: () => { throw new Error("made up"); } });
    await s.pass(1), Object.defineProperty(s.steam, what, say);
    let over = false;
    s.done.then(() => (over = true), () => (over = true));
    await s.pass(1), eq([over, s.reads() - nth], [false, 0], `${what} ${nth}`);
    await s.pass(90000), eq([over, s.reads() > nth + 1, s.sent.length > nth, s.checked.includes(null)], [false, true, true, false], `${what} ${nth}: it goes on`);
    s.steam.RunningApps = [], away(s, null), await s.pass(60000), await s.done, eq(s.timers.size, 0);
  }
});

/** Steam's list of what's open: missing, failing or as given */
const list = (s: any, x: unknown) => Object.defineProperty(s.steam, "RunningApps", { configurable: true, get: () => { if (x === "throws") throw new Error("made up"); return x; }, set: (v) => list(s, v) });
const HERE = [{ appid: GAME }];

await test("Steam's list isn't there, or fails: that's no close. Nothing's read nor counted meanwhile, and the next one is", async () => {
  for (const gone of [undefined, null, "throws"]) {
    const s = session();
    let over = false;
    s.done.then(() => (over = true), () => (over = true));
    list(s, gone), await s.pass(60001), eq([s.reads(), s.timers.size, over], [0, 1, false], `${gone} as it'd begin: only the wait for the next one`);
    list(s, HERE), await s.pass(90000), eq([s.reads() > 1, s.sent.length > 1, s.checked.includes(null), over], [true, true, false, false], `${gone}: it goes on`);
    const m = session();
    await m.pass(61000), list(m, gone), await m.pass(1000), list(m, HERE), await m.pass(2001);
    eq([m.reads(), m.sent.length, m.timers.size], [1, 0, 1], `${gone} as it's read`);
    await m.pass(34000), eq([m.reads(), m.sent.length], [2, 1], `${gone}: the next one`);
    list(m, gone), await m.pass(300000), eq([m.reads(), m.timers.size], [2, 1], `${gone} for long: no more than that wait`);
    list(m, []), await m.pass(30000), await m.done, eq(m.timers.size, 0, "and once it says it's closed, it's over");
  }
});

await test("the list says it was closed as it was read, though Steam goes on giving it as the one on screen: it doesn't count", async () => {
  for (const without of [[], [{ appid: OTHER }]]) {
    const s = session();
    await s.pass(61000), list(s, without), await s.pass(1000), list(s, HERE), await s.pass(2001);
    eq([s.reads(), s.sent.length], [1, 0]);
    await s.pass(34000), eq([s.reads(), s.sent.length], [2, 1], "opened again: its own");
    const z = session();
    list(z, without), await z.pass(60001), await z.done, eq([z.reads(), z.timers.size], [0, 0], "closed before the first one");
    const e = session({ ms: 3900 }); // (after the last look)
    await e.pass(63800), list(e, without), await e.pass(200), eq([e.reads(), e.sent.length], [1, 0]);
    await e.pass(30000), await e.done, eq(e.timers.size, 0);
  }
});

await test("closed as it's read, for good or till it's opened again: no time's left, and each session has only its own", async () => {
  const s = session();
  await s.pass(61000), (s.steam.RunningApps = []), away(s, null), await s.pass(3000);
  eq([s.sent.length, s.timers.size], [0, 1], "only the wait");
  await s.pass(30000), await s.done, eq([s.sent.length, s.timers.size], [0, 0]);
  const b = session();
  await b.pass(62000), (b.steam.RunningApps = []), away(b, null), await b.pass(500);
  (b.steam.RunningApps = [{ appid: GAME }]), away(b, GAME), b.again(), await b.pass(1500);
  eq([b.sent.length, b.reads()], [0, 1], "the one that was halfway is nobody's, and opening it again starts no second one");
  await b.pass(34000), eq([b.sent.length, b.reads()], [1, 2], "the new one's own");
  (b.steam.RunningApps = []), away(b, null), await b.pass(40000), await b.done;
  eq(b.timers.size, 0);
});

await test("away as it begins or as it ends: nothing's read, or it doesn't count; and nothing's left running once the game's closed", async () => {
  const s = session();
  away(s, OTHER), await s.pass(120000), eq([s.reads(), s.sent.length], [0, 0]);
  away(s, GAME), await s.pass(32000);
  const n = s.reads();
  eq(n > 0, true);
  away(s, null), await s.pass(40000), eq([s.reads(), s.sent.length], [n, 0]);
  const last = session({ ms: 3900 }); // (gone after the last look, and still so as it ends)
  await last.pass(63800), away(last, OTHER), await last.pass(200);
  eq([last.reads(), last.sent.length], [1, 0]);
  s.steam.RunningApps = [];
  await s.pass(60000), await s.done;
  eq(s.timers.size, 0);
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
