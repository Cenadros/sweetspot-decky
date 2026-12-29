// Content.reload's load path (src/loads.ts, used as is by src/index.tsx): answers resolved in reverse order never
// bring back an older state. Run: node --experimental-strip-types tests/frontend/loads.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { loadGame, perGame } from "../../src/loads.ts";
import { Another, readsOf } from "../../src/looks.ts";
import { reloadOn, gameCard, type GameResearch } from "../../src/research.ts";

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
function ok(c: unknown, msg = "") {
  if (!c) throw new Error(msg || "expected true");
}

type G = { appid: number; research: GameResearch };
const R0: GameResearch = { available: true, enabled: true, provider: true, file: true, running: false, started: null,
  busy_other: null, done: null, confidence: null, sources: null, used: true };

/** The panel as Content runs it: one loader, the same four fetches, held answers released by the test */
function panel(start: number) {
  let current: number | null = start;
  const held: { id: number; release: (g: G) => void }[] = [];
  const info: { now: G | null; applied: number } = { now: null, applied: 0 };
  const loads = perGame();
  const fetch = {
    game: (id: number) => new Promise<G>((r) => held.push({ id, release: r })),
    details: async () => ({ compat: "", launch: "" }),
    tools: async () => [] as string[],
    saved: async () => false,
  };
  const reload = (id: number, fresh = false) => loadGame(loads, fetch, () => current, id, fresh, ({ g }) => {
    info.now = g;
    info.applied++;
  });
  // index.tsx's research listener: the only reload for an event
  const onResearch = (id: number) => (current != null && reloadOn(current, info.now?.research, id) ? reload(current) : null);
  return { reload, onResearch, held, info, go: (id: number | null) => (current = id) };
}
const tick = () => new Promise((r) => setTimeout(r, 0));

await test("Codex's case: the old 'running' answer arrives last and is dropped", async () => {
  const p = panel(1);
  const first = p.reload(1); // before the research ended
  await tick();
  const second = p.onResearch(1)!; // the end event: one reload
  await tick();
  eq(p.held.length, 2);
  p.held[1].release({ appid: 1, research: { ...R0, running: false, done: { at: "latest" } } });
  eq(await second, true, "the newest is applied");
  p.held[0].release({ appid: 1, research: { ...R0, running: true, done: null } });
  eq(await first, false, "the older one is dropped");
  eq(p.info.now!.research.done, { at: "latest" });
  eq(p.info.now!.research.running, false);
  eq(gameCard(p.info.now!.research, null, 0, false, "")!.id, "12", "the panel shows the proposal, not 'researching'");
  eq(p.info.applied, 1);
});

await test("switching to another game and back: the first visit's answer never shows", async () => {
  const p = panel(1);
  const a1 = p.reload(1);
  p.go(2);
  const b = p.reload(2);
  p.go(1);
  const a2 = p.reload(1);
  await tick();
  p.held[2].release({ appid: 1, research: { ...R0, done: { at: "new" } } });
  p.held[1].release({ appid: 2, research: R0 });
  p.held[0].release({ appid: 1, research: { ...R0, running: true } });
  eq([await a2, await b, await a1], [true, false, false], "game 2 is not on screen; the first load of 1 is older");
  eq(p.info.now!.research.done, { at: "new" });
});

await test("a load of another game never invalidates the current one's", async () => {
  const p = panel(1);
  const a = p.reload(1);
  const other = p.reload(2); // e.g. a callback for another game
  await tick();
  p.held[1].release({ appid: 2, research: R0 });
  p.held[0].release({ appid: 1, research: { ...R0, done: { at: "x" } } });
  eq([await a, await other], [true, false]);
  eq(p.info.now!.appid, 1);
});

await test("discarding: the reload after it wins over one still pending from before", async () => {
  const p = panel(1);
  const before = p.reload(1); // a proposal on screen
  const afterDiscard = p.reload(1);
  await tick();
  p.held[1].release({ appid: 1, research: { ...R0, done: null } });
  p.held[0].release({ appid: 1, research: { ...R0, done: { at: "discarded" } } });
  eq([await afterDiscard, await before], [true, false]);
  eq(p.info.now!.research.done, null, "the discarded proposal doesn't come back");
});

await test("one reload per event; unrelated events reload nothing; a busy game reloads when the other ends", async () => {
  const p = panel(2);
  const l = p.reload(2);
  await tick();
  p.held[0].release({ appid: 2, research: { ...R0, busy_other: 1 } });
  await l;
  const n = p.held.length;
  ok(p.onResearch(1), "the research that blocked it ended: reload");
  eq(p.held.length, n + 1, "exactly one");
  p.held[n].release({ appid: 2, research: R0 });
  await tick();
  eq(p.onResearch(7), null, "another game's event: nothing");
});

await test("the panel uses this path, and the research card does not reload on events", () => {
  const index = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
  const ui = readFileSync(new URL("../../src/researchui.tsx", import.meta.url), "utf8");
  ok(/const reload = \(id: number, fresh = false, attempt = tries\.now\(\), goals = tries\.telling\(id\)\) =>\s*loadGame\(loads,/.test(index), "Content.reload is loadGame");
  ok(/useRef\(perGame\(\)\)/.test(index), "one loader for the panel's life");
  eq((index.match(/researchListeners\.add\(f\)/g) || []).length, 1, "one research listener in Content");
  ok(!/useResearchChanges\(\(a\)[^)]*reload/.test(ui) && /useResearchChanges\(\(\) => \{\}, \[appid\]\)/.test(ui),
    "the card only redraws");
  ok(!/getGame\(id, fresh\)/.test(index.split("const reload = ")[1].slice(0, 300)), "no second fetch path");
});

await test("F2: a secondary read that fails, throws at once or never answers never leaves the panel waiting", async () => {
  const errors: unknown[] = [], real = console.error;
  console.error = (...a: unknown[]) => errors.push(a);
  try {
    for (const bad of [async () => { throw new Error("refused"); }, () => { throw new Error("at once"); }, () => new Promise(() => {})]) {
      for (const which of ["tools", "saved", "both"]) {
        const f = {
          game: async (id: number) => ({ appid: id }), details: async () => ({ compat: "x", launch: "y" }),
          tools: which === "saved" ? async () => ["GE"] : (bad as () => Promise<string[]>),
          saved: which === "tools" ? async () => true : (bad as () => Promise<boolean>),
        };
        let got: any = null;
        eq(await loadGame(perGame(), f, () => 1, 1, false, (r) => (got = r), 20), true, which);
        eq([got.g, got.d], [{ appid: 1 }, { compat: "x", launch: "y" }]);
        eq([got.tools, got.saved], [which === "saved" ? ["GE"] : [], which === "tools"], "without what failed, and nothing made up");
      }
    }
    ok(errors.length >= 6, "said in the log");
  } finally {
    console.error = real;
  }
});

await test("the game's own data failing is still a failure: nothing is shown as if it were known", async () => {
  let applied = 0;
  const f = { game: async () => { throw new Error("no"); }, details: async () => ({}), tools: async () => [], saved: async () => false };
  const r = await loadGame(perGame(), f as any, () => 1, 1, false, () => applied++).then(() => "ok", () => "failed");
  eq([r, applied], ["failed", 0]);
});

// The rest of the game's data (power, battery, sessions), that's read once get_game's is on screen: the panel's own forgetGame and reloadPdc,
// run as they're written in src/index.tsx, with a made-up backend whose answers are let go one by one (compiled as in restore.test.ts)
const ts = createRequire(realpathSync(new URL("../../node_modules/@decky/rollup/package.json", import.meta.url)))("typescript");
const INDEX = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
const [FROM, TO] = ["  const forgetGame = () => {", "  // Only the newest load of the game on screen is shown"];
if (INDEX.split(FROM).length !== 2 || INDEX.split(TO).length !== 2) throw new Error("the panel's code moved");
const REST = ts.transpileModule(INDEX.slice(INDEX.indexOf(FROM), INDEX.indexOf(TO)), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None } }).outputText;

function rest(whose?: string) {
  let on = 1;
  const seen: Record<string, any> = {}, told: unknown[] = [], shownWhose = { current: whose };
  const asked: { id: number; say: string; other: boolean; at: string | null; go: () => void }[] = [];
  let next = { say: "", other: false, at: null as string | null }; // what the reads of the next load answer, and which of them waits
  const env: Record<string, unknown> = { shownWhose, Another, readsOf, useRef: (current: unknown) => ({ current }), currentAppId: () => on, strayed: { met: (...a: unknown[]) => told.push(a) }, tries: { game: () => { games++; } } };
  let games = 0;
  for (const m of REST.matchAll(/\bset[A-Z]\w*/g)) env[m[0]] = (v: any) => { const k = m[0].slice(3); seen[k] = typeof v === "function" ? v(seen[k]) : v; };
  let mine: any;
  const held = (name: string, v: unknown) => { const a = mine; return a.at === name ? new Promise((ok) => (a.go = () => ok(v))) : Promise.resolve(v); };
  // each load's reads answer with its own word (they're asked in two rounds, so whose they are goes by the word, not by the order)
  env.pdcTdp = (id: number) => { mine = { id, ...next, go: () => {} }; asked.push(mine); const a = mine; return held("power", { min: 5, of: a.say }).then((x) => { mine = a; return x; }); };
  env.pdcLaunchTokens = async () => [mine.say];
  env.pdcMeasured = async (_id: number) => ({ of: mine.say });
  env.look = async (_id: number, _whose: unknown, name: string) => (mine.other ? { done: false } : { done: true, out: await held(name, { of: mine.say }) });
  const made = new Function(...Object.keys(env), `${REST}\nreturn { forgetGame, reloadPdc };`)(...Object.values(env));
  return {
    seen, told, asked, games: () => games, forget: made.forgetGame as () => void, on: (id: number, w?: string) => { on = id; shownWhose.current = w; },
    load: (id: number, say: string, at: string | null = null, other = false) => { next = { say, other, at }; return made.reloadPdc(id) as Promise<void>; },
    shows: () => [seen.PdcLoaded, seen.Pdc?.of, seen.PdcPending?.of, seen.PdcTokens?.[0], seen.Measured?.of, seen.Battery?.of, seen.Ses?.of, seen.Crashes?.of],
  };
}
const all = (id: number, w: string) => [id, w, w, w, w, w, w, w];
const settle = async () => { for (let i = 0; i < 5; i++) await tick(); };
const READS = ["power", "tdp_pending_shown", "get_battery", "get_sessions", "get_crashes"]; // whichever of them is the slow one

await test("the rest, one load: all of it is shown", async () => {
  const p = rest();
  await p.load(1, "only");
  eq(p.shows(), all(1, "only"));
});

await test("the rest, two loads of a game: the older one's answer comes last, and what's shown is the newest's", async () => {
  for (const at of READS) {
    const p = rest(), older = p.load(1, "old", at);
    await settle();
    await p.load(1, "new");
    eq(p.shows(), all(1, "new"), at);
    p.asked[0].go();
    await older;
    eq(p.shows(), all(1, "new"), `${at}, and the older one's came`);
  }
});

await test("the rest: an older answer isn't shown either while the newest is on its way, and the newest is", async () => {
  for (const at of READS) {
    const p = rest(), older = p.load(1, "old", at);
    await settle();
    const newest = p.load(1, "new", at);
    await settle();
    p.asked[0].go();
    await older;
    eq([p.seen.PdcLoaded, p.seen.Battery], [null, undefined], `${at}: nothing's told to the backend from an old look`);
    p.asked[1].go();
    await newest;
    eq(p.shows(), all(1, "new"), at);
  }
});

await test("the rest, from a game to another and back: the first visit's never shows, before or after the last one's", async () => {
  for (const at of READS) for (const early of [true, false]) {
    const p = rest(), first = p.load(1, "first", at);
    await settle();
    p.on(2), p.forget();
    const between = p.load(2, "other", at);
    await settle();
    p.on(1), p.forget();
    if (early) { // get_game's of the way back hasn't come yet
      p.asked[0].go();
      await first;
      eq([p.seen.PdcLoaded, p.seen.Pdc, p.seen.Battery, p.seen.Ses], [null, null, null, null], `${at}: forgotten, and nothing yet`);
    }
    await p.load(1, "back");
    p.asked[0].go(), p.asked[1].go();
    await Promise.all([first, between]);
    eq(p.shows(), all(1, "back"), `${at} ${early}`);
    eq(p.games(), 2, "and each change of game is told to attempts.ts");
  }
});

await test("the rest: another game's is shown as ever once you're on it, whatever was being read of the first", async () => {
  const p = rest(), first = p.load(1, "first", "get_battery");
  await settle();
  p.on(2), p.forget();
  await p.load(2, "other");
  p.asked[0].go();
  await first;
  eq(p.shows(), all(2, "other"));
});

await test("the rest, of a shortcut that opens another game: none of it is shown and it's loaded again; and an older load doesn't ask for it", async () => {
  const p = rest("A");
  await p.load(1, "x", null, true);
  eq([p.told, p.seen.PdcLoaded, p.seen.Battery], [[[1, "A"]], null, undefined]);
  // the other game's data are on screen, under the same id, before the first one's come
  const q = rest("A"), old = q.load(1, "A's", "power");
  await settle();
  q.forget(), q.on(1, "B");
  await q.load(1, "B's");
  q.asked[0].go();
  await old;
  eq([q.shows(), q.told], [all(1, "B's"), []]);
  // read as another's, and answered once a newer load is already on screen: there's nothing missing
  const r = rest("A"), late = r.load(1, "x", "power", true);
  await settle();
  await r.load(1, "A's");
  r.asked[0].go();
  await late;
  eq([r.shows(), r.told], [all(1, "A's"), []]);
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
