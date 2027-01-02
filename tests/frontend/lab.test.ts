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
/** What the reader gives, and whose the reading is: null, nobody's, and the other reader wasn't asked */
const reading = async (r: unknown) => {
  own = r, calls.length = 0;
  const f = await readFps(1, 2), asked = calls.some((c) => c.endsWith(":get_kiosk_live"));
  assert.equal(asked, f?.source === "panel", JSON.stringify(r));
  return f && [f.source, f.avg, f.n];
};
// It answered, though there's too little: no reading, and nobody else is asked
for (const windows of [[], [60, 60, 60], [60, 60, 60, 0, null], ["60", "60", "60", "60"]]) assert.equal(await reading({ fps: null, windows }), null, JSON.stringify(windows));
assert.deepEqual(await reading({ windows: [60, 60, 60, 60, null] }), ["gamescope", 60, 4]);
// It failed, or what came isn't an answer: the other one's
const realWait = globalThis.setTimeout;
(globalThis as any).setTimeout = (f: () => void) => (queueMicrotask(f), 0);
const NO_ANSWER: unknown[] = [null, undefined, {}, [], "60", 60, { fps: 60 }, { error: "" }, { error: "made up", windows: w }, { error: "", windows: w }, { error: "made up", windows: [] }, ...[null, "60,60,60,60", "", 60, {}, { length: 8 }, true].map((windows) => ({ windows }))];
try {
  for (const r of NO_ANSWER) assert.deepEqual(await reading(r), ["panel", 30, 4], JSON.stringify(r));
} finally { globalThis.setTimeout = realWait; }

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
function session(read: { ms: number; fps?: number; by?: () => Promise<any> } = { ms: 4000 }) {
  let now = 0, id = 0;
  const timers = new Map<number, { at: number; f: () => void; every?: number }>();
  const steam: any = { RunningApps: [{ appid: GAME }], MainRunningApp: { appid: GAME } };
  const sent: number[][] = [], checked: unknown[] = [], unsaid: unknown[] = [], toasts: any[] = [], went: number[] = [];
  const live = { ms: 0, warns: [] as string[], fails: false, adds: 0 }; // what the backend's look gives, and how long it and taking a reading in take
  let reads = 0;
  const env: Record<string, unknown> = {
    Router: steam,
    setTimeout: (f: () => void, ms: number) => (timers.set(++id, { at: now + ms, f }), id),
    setInterval: (f: () => void, ms: number) => (timers.set(++id, { at: now + ms, f, every: ms }), id),
    clearTimeout: (k: number) => void timers.delete(k), clearInterval: (k: number) => void timers.delete(k),
    orIf, whileOn: (on: () => boolean, f: () => Promise<any>) => whileOn(on, f, { set: env.setInterval as any, clear: env.clearInterval as any }),
    readFps: () => (reads++, read.by ? read.by() : new Promise((ok) => timers.set(++id, { at: now + read.ms, f: () => ok({ avg: read.fps ?? 60, low: 1, n: 8, source: "gamescope" }) }))),
    addFps: async (...a: number[]) => (sent.push(a), live.adds && (await new Promise<void>((ok) => timers.set(++id, { at: now + live.adds, f: ok }))), true),
    liveCheck: async (_: number, avg: unknown, back: unknown) => {
      checked.push(avg), unsaid.push(back);
      const { ms, warns, fails } = live;
      if (ms) await new Promise<void>((ok) => timers.set(++id, { at: now + ms, f: ok }));
      if (fails) throw new Error("made up");
      return warns.map((kind) => ({ kind, title: kind, body: "" }));
    },
    toaster: { toast: (x: any) => void toasts.push(x) }, appName: (a: number) => `Game ${a}`, h: () => null, AllyIcon: "icon", openAllyTab: () => void went.push(steam.MainRunningApp?.appid ?? 0), lastTab: "juego", opening: undefined,
  };
  const made = new Function(...Object.keys(env), `${js}\nreturn { run: sampleSession, tab: () => lastTab };`)(...Object.values(env));
  const run = made.run, done = run(GAME) as Promise<void>;
  return {
    wait: env.setTimeout as typeof setTimeout, steam, sent, checked, unsaid, toasts, went, live, tab: made.tab as () => string, timers, done, reads: () => reads, again: () => void run(GAME),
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

const shut = (s: any, to: number | null = null) => { s.steam.RunningApps = to ? [{ appid: to }] : []; away(s, to); };

await test("a reading that fails or comes malformed doesn't end the session's: it's the other reader's, or nobody's if that one can't either, and the next one is its own", async () => {
  const win = (globalThis as any).window, was = win.DeckyBackend;
  for (const r of ["throws", ...NO_ANSWER]) for (const other of [30, null, "throws"]) {
    let given: unknown = r;
    win.DeckyBackend = { call: async (_r: string, who: string) => {
      const x = who === "SweetSpot" ? given : other;
      if (x === "throws") throw new Error("made up");
      return who === "SweetSpot" ? x : { fps: x };
    } };
    const s = session({ ms: 0, by: () => readFps(GAME, 4) }), what = `${JSON.stringify(r)}, ${other}`;
    globalThis.setTimeout = s.wait;
    try {
      await s.pass(64000), eq(s.sent, other === 30 ? [[GAME, 30, 30, 8, "panel"]] : [], what), eq(s.checked, [other === 30 ? 30 : null], what);
      given = { windows: [60, 60, 60, 50] }, await s.pass(30000);
      eq([s.sent.at(-1), s.checked.at(-1), s.reads()], [[GAME, 57.5, 50, 4, "gamescope"], 57.5, 2], `${what}: the next one`);
      shut(s), await s.pass(30000), await s.done, eq(s.timers.size, 0, what);
    } finally { globalThis.setTimeout = realWait, (win.DeckyBackend = was); }
  }
});

const over = (s: any) => { s.steam.RunningApps = [{ appid: OTHER }, { appid: GAME }]; away(s, OTHER); };
const KINDS = ["fps", "temp", "bat"];
/** Left that way while the backend's look was on its way */
const LEFT: [string, (s: any) => void][] = [["another game over it", over], ["closed, another one open", (s) => shut(s, OTHER)], ["closed", (s) => shut(s)], ["closed, though Steam goes on giving it", (s) => (s.steam.RunningApps = [])]];

await test("a warning that arrives with its game on screen is shown, and opens the panel where it was going", async () => {
  for (const kind of KINDS) {
    const s = session();
    Object.assign(s.live, { ms: 1500, warns: [kind] });
    await s.pass(65499), eq(s.toasts.length, 0);
    await s.pass(1), eq(s.toasts.map((x) => x.title.endsWith(`Game 1: ${kind}`)), [true], kind);
    s.toasts[0].onClick(), await s.pass(299), eq(s.went, []);
    await s.pass(1), eq([s.went, s.tab()], [[GAME], "perfil"], kind);
  }
});

await test("a warning that arrives once its game is closed, or with another one on screen, isn't shown", async () => {
  for (const kind of KINDS) for (const [how, leave] of LEFT) {
    const s = session();
    Object.assign(s.live, { ms: 1500, warns: [kind] });
    await s.pass(65000), leave(s), await s.pass(1000);
    eq([s.checked.length, s.toasts.length, s.tab()], [1, 0, "juego"], `${kind}, ${how}`);
  }
});

await test("the notice of a game that was pressed later, once it's closed or with another one on screen, opens nothing and the tab stays", async () => {
  for (const kind of KINDS) for (const [how, leave] of LEFT) for (const late of [false, true]) {
    const s = session();
    s.live.warns = [kind];
    await s.pass(64000), eq(s.toasts.length, 1);
    if (!late) leave(s);
    s.toasts[0].onClick(), await s.pass(100);
    if (late) leave(s); // (between the press and the panel)
    await s.pass(300), eq([s.went, s.tab()], [[], "juego"], `${kind}, ${how}, ${late}`);
  }
  const b = session(); // back in it: the same notice is good again
  b.live.warns = ["fps"], await b.pass(64000), over(b), away(b, GAME);
  b.toasts[0].onClick(), await b.pass(300), eq([b.went, b.tab()], [[GAME], "perfil"]);
});

await test("Steam can't say what's on screen: that's no other game and the warning is shown, but pressing it opens the panel only once it does say", async () => {
  for (const what of ["MainRunningApp", "RunningApps"]) for (const gone of [undefined, null, "throws"]) {
    const s = session();
    Object.assign(s.live, { ms: 1500, warns: ["temp"] });
    const say = Object.getOwnPropertyDescriptor(s.steam, what)!, dumb = () => Object.defineProperty(s.steam, what, { configurable: true, get: () => { if (gone === "throws") throw new Error("made up"); return gone; } });
    const says = () => Object.defineProperty(s.steam, what, say), press = () => s.toasts[0].onClick();
    await s.pass(65000), dumb();
    s.live.warns = [], await s.pass(1000), eq(s.toasts.length, 1, `${what} ${gone}`);
    press(), await s.pass(300), eq([s.went, s.tab()], [[], "juego"], `${what} ${gone}, all along`);
    press(), await s.pass(100), says(), await s.pass(300), eq([s.went, s.tab()], [[], "juego"], `${what} ${gone}, as it's pressed`);
    press(), await s.pass(100), dumb(), await s.pass(300), eq([s.went, s.tab()], [[], "juego"], `${what} ${gone}, before the panel`);
    says(), press(), await s.pass(300), eq([s.went, s.tab()], [[GAME], "perfil"], `${what} ${gone}, once it says`);
  }
});

await test("heat and battery that weren't shown are for the backend to look at again once it's back; the FPS, that the panel keeps, aren't", async () => {
  const s = session();
  Object.assign(s.live, { ms: 1500, warns: KINDS });
  await s.pass(65000), over(s), await s.pass(60000), eq([s.toasts.length, s.unsaid], [0, [[]]], "nothing's asked while it's away");
  Object.assign(s.live, { ms: 0, warns: [], fails: true }), away(s, GAME), await s.pass(34000);
  eq(s.unsaid, [[], ["temp", "bat"]]);
  Object.assign(s.live, { warns: ["temp"], fails: false }), await s.pass(34000);
  eq([s.unsaid[2], s.toasts.map((x) => x.title)], [["temp", "bat"], ["🌡 Game 1: temp"]], "that look failed: still to be told");
  s.live.warns = [], await s.pass(34000), eq(s.unsaid[3], [], "and told once");
});

await test("closed and opened again meanwhile: the answer about the session before isn't shown, nor asked about again in the new one", async () => {
  const back = (s: any) => { s.steam.RunningApps = [{ appid: GAME }], away(s, GAME); };
  const s = session(); // opened again before it answers
  Object.assign(s.live, { ms: 1500, warns: KINDS });
  await s.pass(65000), shut(s), back(s), s.again(), await s.pass(1000);
  eq(s.toasts.length, 0);
  s.live.warns = ["temp"], await s.pass(36000), eq([s.unsaid, s.toasts.length], [[[], []], 1], "the new one's own is");
  const z = session(); // and after
  Object.assign(z.live, { ms: 1500, warns: KINDS });
  await z.pass(65000), shut(z), await z.pass(1000), back(z), z.again(), (z.live.warns = []), await z.pass(36000);
  eq([z.unsaid, z.toasts.length], [[[], []], 0]);
  const two = session(); // opened again with the one before still to be told, as a second look was on its way
  Object.assign(two.live, { ms: 1500, warns: ["temp"] });
  await two.pass(65000), over(two), await two.pass(2000), away(two, GAME), await two.pass(33000);
  eq(two.unsaid, [[], ["temp"]]), shut(two), back(two), two.again(), (two.live.warns = []), await two.pass(36000);
  eq([two.unsaid, two.toasts.length], [[[], ["temp"], []], 0]);
});

await test("opened again as it's read, with Steam giving it as on screen all along: that reading isn't the new session's, and the next one is", async () => {
  for (const at of [60000, 62000, 63999]) {
    const s = session();
    await s.pass(at), s.again(), await s.pass(64001 - at);
    eq([s.sent, s.checked, s.reads()], [[], [null], 1], `${at}`);
    await s.pass(29998), eq(s.reads(), 1, "no second one beside it, nor before its time");
    await s.pass(4002), eq([s.sent, s.checked, s.reads()], [[[GAME, 60, 1, 8, "gamescope"]], [null, 60], 2], `${at}: its own`);
  }
  const slow = session({ ms: 16000 }); // (twice, with a slow reader)
  await slow.pass(61000), slow.again(), await slow.pass(5000), slow.again(), await slow.pass(10001);
  eq([slow.sent, slow.checked, slow.reads(), slow.timers.size], [[], [null], 1, 1]);
  await slow.pass(46000), eq([slow.sent.length, slow.checked, slow.reads()], [1, [null, 60], 2]);
});

await test("opened again between two readings: the next one is the new session's, whole", async () => {
  const s = session();
  await s.pass(70000), s.again(), await s.pass(28001);
  eq([s.sent.length, s.checked, s.reads()], [2, [60, 60], 2]);
});

await test("opened again as a reading is taken in: the new session's warnings don't go by it, nor by what the one before had to tell", async () => {
  const s = session();
  Object.assign(s.live, { ms: 1500, warns: ["temp"] });
  await s.pass(65000), over(s), await s.pass(2000), away(s, GAME);
  Object.assign(s.live, { ms: 0, warns: ["bat"], adds: 2000 }), await s.pass(33000);
  eq([s.sent.length, s.checked.length], [2, 1], "being taken in");
  s.again(), await s.pass(2000);
  eq([s.checked, s.unsaid, s.reads(), s.toasts.length], [[60, null], [[], []], 2, 1], "without it; and what's said is the new one's");
  Object.assign(s.live, { adds: 0, warns: [] }), await s.pass(34000);
  eq([s.sent.length, s.checked, s.reads(), s.timers.size], [3, [60, null, 60], 3, 1], "the next one is its own");
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
