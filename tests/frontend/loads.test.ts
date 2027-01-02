// Content.reload's load path (src/loads.ts, used as is by src/index.tsx): answers resolved in reverse order never
// bring back an older state. Run: node --experimental-strip-types tests/frontend/loads.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import * as TR from "../../src/trial.ts";
import { loadGame, perGame, WAIT_MS } from "../../src/loads.ts";
import { another, Another, looks, orUnsteady, readsOf, steady, strays, Unsteady } from "../../src/looks.ts";
import { attempts } from "../../src/attempts.ts";
import * as M from "../../src/measure.ts";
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
  const told: string[] = [], lost = (e: unknown) => void told.push((e as Error).message);
  for (const game of [f.game, () => { throw new Error("at once"); }]) await loadGame(perGame(), { ...f, game, lost } as any, () => 1, 1, false, () => applied++).catch(() => {});
  await loadGame(perGame(), { ...f, lost } as any, () => 2, 1, false, () => applied++).catch(() => {});
  eq([told, applied], [["no", "at once"], 0], "told once each, and not of a game that isn't on screen");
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
  const env: Record<string, unknown> = { shownWhose, Another, readsOf, useRef: (current: unknown) => ({ current }), currentAppId: () => on, steamAppId: () => on, strayed: { met: (...a: unknown[]) => told.push(a) }, tries: { game: () => { games++; } } };
  env.readAnew = { current: false }, env.homes = { current: 0 }, env.visit = { current: {} };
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

// With no game in Steam (it was closed, back at Home) what comes is shown, and nothing's kept for its having come: the first part of Content as it's written in
// src/index.tsx, with hooks of the test's own, and a made-up backend that keeps what set_panel_state and game_state keep (main.py): the panel's state, what it saw, and the mark "new"
const PART = (from: string, to: string) => {
  const i = INDEX.indexOf(from), j = INDEX.indexOf(to, i);
  if (i < 0 || j < 0 || INDEX.indexOf(from, i + 1) >= 0) throw new Error(`the panel's code moved: ${from}`);
  return INDEX.slice(i, j);
};
const JSX = { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" } };
const CONTENT = ts.transpileModule(PART("  const [appid, setAppid] = useState", "  if (!appid) return <GameList />;") + `
  api.now = { reload, tries, setEv, setPresetIdx, shown: () => [appid, info && [info.whose, info.word], ev && ev.word] };
  if (!appid) return "list";
` + PART("  if (!info && unsteady !== null) {", "  const p = info.profile;") + `
  const preset = PRESETS[presetIdx], evStale = !!ev && ev.goal !== preset;
  const panelState = { state: info.left ? "not_optimized" : "optimized", goal: preset }, obs = { power: { current: pdc ? pdc.watts : null } };
` + PART("  const epoch = ev?.obs_epoch ?? 0;", "\n  return (\n    <div className=\"aa-root\">") + `\n  return "panel";`, JSX).outputText;

type Drawn = { type: unknown; props: any; children: any[] };
const h = (type: unknown, props: any, ...children: any[]): Drawn => ({ type, props: props ?? {}, children });
/** What's on screen for the pad: each button by its place, that React keeps the same one while neither it nor what it's in changes. The one the pad is on is
 * lost as soon as one drawing goes without it, though another like it is drawn later. */
function pad() {
  let on: string | null = null, tree: any = null;
  const spots = (n: any, at = "", out = new Map<string, Drawn>()) => {
    if (Array.isArray(n)) n.forEach((x, i) => spots(x, `${at}/${x?.props?.key ?? i}`, out));
    else if (n && typeof n === "object") {
      const here = `${at}<${String(n.type)}>`;
      if (n.type === "DialogButton") out.set(here, n);
      spots(n.children, here, out);
    }
    return out;
  };
  const text = (n: any): string => (Array.isArray(n) ? n.map(text).join("|") : n && typeof n === "object" ? text(n.children) : typeof n === "string" ? n : "");
  return {
    drawn: (x: any) => { tree = x; if (on !== null && !spots(x).has(on)) on = null; },
    /** Down to the first button there is */
    down: () => { on = [...spots(tree).keys()][0] ?? null; return on !== null; },
    button: () => (on === null ? null : text(spots(tree).get(on))),
    press: () => { if (on === null) throw new Error("the pad has nothing to press"); spots(tree).get(on)!.props.onClick(); },
    held: () => spots(tree).get(on!)!.props.onClick as () => void,
    screen: () => text(tree),
  };
}

function content() {
  const cells: any[] = [], effects = new Map<number, { deps: unknown[]; end?: () => void }>();
  let at = 0, due = true, polls: (() => void)[] = [], api: any;
  const same = (a?: unknown[], b?: unknown[]) => !!a && !!b && a.length === b.length && a.every((x, i) => Object.is(x, b[i]));
  const steam = { id: 1 as number | null }, kept: any = { 1: { goal: "equilibrado", isNew: true } }, orders: string[] = [], gets: { id: number; go: (g: any) => void; no: () => void }[] = [], on = pad();
  const timers = new Map<number, [number, () => void]>();
  let now = 0, last = 0; // the loads' time, that goes by only as the test says
  const clock = { set: (f: () => void, ms: number) => (timers.set(++last, [now + ms, f]), last), clear: (h: any) => void timers.delete(h) };
  const powers: (() => void)[] = [], seen: (number | null)[] = [], o = { holdPower: false, watts: 15, epoch: 0, visible: true };
  const answer = (id: number, word: string) => ({ word, goal: kept[id].goal, whose: kept[id].whose ?? "A", obs_epoch: o.epoch });
  let run: any[] = [];
  const env: Record<string, any> = {
    useState: (x: any) => { const i = at++; if (!(i in cells)) cells[i] = typeof x === "function" ? x() : x; return [cells[i], (v: any) => { const n = typeof v === "function" ? v(cells[i]) : v; if (!Object.is(n, cells[i])) cells[i] = n, due = true; }]; },
    useRef: (x: any) => { const i = at++; return (cells[i] ??= { current: x }); },
    useEffect: (f: any, deps?: unknown[]) => { const i = at++, was = effects.get(i); if (deps && same(was?.deps, deps)) return; run.push(() => { was?.end?.(); effects.set(i, { deps: deps!, end: f() }); }); },
    steamAppId: () => steam.id,
    setInterval: (f: () => void) => (polls.push(f), 0), clearInterval: () => { polls = []; }, setTimeout: (f: () => void, ms: number) => setTimeout(f, ms), clearTimeout: (h: any) => clearTimeout(h),
    window: { dispatchEvent: () => {} }, CustomEvent: class {}, console: { error: () => {} }, SteamClient: { Apps: { RegisterForAppDetails: () => ({ unregister: () => {} }) } },
    // what's kept
    setPanelState: async (id: number, x: any) => { if (x.whose !== (kept[id].whose ?? "A")) return false; orders.push(`panel ${id}`); kept[id].panel = x; if (x.state === "optimized") kept[id].isNew = false; return true; },
    gameStateCall: async (id: number, x: any) => { if (x.whose !== (kept[id].whose ?? "A")) return answer(id, "looked"); orders.push(`obs ${id}`); seen.push(x.power.current); kept[id].obs = x.power; return answer(id, "looked"); },
    getGame: (id: number) => new Promise((ok, no) => gets.push({ id, no: () => no(new Error("made up")), go: (g) => ok({ i18n: {}, ...g, goal: kept[id].goal, whose: kept[id].whose ?? "A", eval: answer(id, g.word) }) })),
    pdcTdp: (id: number) => (o.holdPower ? ((w) => new Promise((ok) => powers.push(() => ok({ watts: w, min: 5, id }))))(o.watts) : Promise.resolve({ watts: o.watts, min: 5, id })),
    pdcLaunchTokens: async () => [], pdcMeasured: async () => null, look: async () => ({ done: true, out: {} }), readsOf, Another,
    getAppDetails: async () => ({ compat: "", launch: "" }), listCustomTools: async () => [], hasLaunchOriginal: async () => false, getDevice: async () => ({}), deviceCache: {}, lastTab: "perfil",
    useQuickAccessVisible: () => o.visible, useTrial: () => ({}), oneAtATime: { busy: () => false }, researchListeners: new Set(), reloadOn: () => false, forgetOutcome: () => {}, setDynamic: () => {}, t: String, PANEL_SAVED: "",
    PRESETS: ["bateria", "equilibrado", "calidad"], GOALS: ["bateria", "equilibrado", "calidad"], looks, another, steady, orUnsteady, Unsteady, strays, pause: async () => {}, perGame: () => perGame(clock), loadGame, attempts,
    h, Fragment: "fragment", PanelSection: "PanelSection", PanelSectionRow: "PanelSectionRow", DialogButton: "DialogButton", Spinner: "Spinner", appName: (id: number) => `Game ${id}`,
  };
  const body = new Function(...Object.keys(env), "api", `{ ${CONTENT} }`) as (...a: any[]) => any;
  const box: any = {};
  const settled = async () => {
    for (let i = 0; i < 12; i++) {
      for (let n = 0; due; n++) {
        if (n > 50) throw new Error("it never stops drawing");
        due = false, at = 0, run = [];
        on.drawn(body(...Object.values(env), box));
        run.forEach((f) => f());
      }
      await tick();
    }
  };
  api = () => box.now;
  return {
    steam, kept, orders, gets, powers, seen, o, on, settled, api, shown: () => box.now.shown(),
    draw: async () => { due = true; await settled(); },
    poll: async () => { polls.forEach((f) => f()); await settled(); },
    answer: async (i: number, word: string, left = 0) => { gets[i].go({ word, left }); await settled(); },
    /** That time goes by, with the poll going on */
    pass: async (ms: number) => {
      now += ms;
      for (const [i, [at, f]] of [...timers]) if (at <= now && timers.delete(i)) f();
      polls.forEach((f) => f()), await settled();
    },
    timers, close: () => effects.forEach((x) => x.end?.()),
    /** The menu is closed and opened again */
    reopen: async () => { o.visible = false, due = true; await settled(); o.visible = true, due = true; await settled(); },
    /** Picks a priority, as doPickGoal does */
    pick: async (goal: string) => {
      box.now.setPresetIdx(env.PRESETS.indexOf(goal));
      await box.now.tries.pick({ game: 1, save: async () => { orders.push(`goal ${goal}`); kept[1].goal = goal; return true; }, refused: () => false, here: () => true, say: () => {}, undo: async () => {}, back: () => false, look: async () => {} });
      due = true, await settled();
    },
  };
}
/** On game 1, its data in, with something left to change; and all that's kept of it so far, and its mark there */
async function onGame() {
  const p = content();
  await p.settled();
  await p.answer(0, "first", 1);
  eq([p.shown(), p.orders], [[1, ["A", "first"], "looked"], ["panel 1", "obs 1"]]);
  p.orders.length = 0;
  return { p, was: JSON.stringify(p.kept) };
}

await test("on the game's page: what comes is shown, and the panel's state and what it sees are kept, as ever", async () => {
  const { p } = await onGame();
  p.o.watts = 9;
  void p.api().reload(1);
  await p.answer(1, "second");
  eq([p.shown(), p.orders, p.kept[1].isNew, p.kept[1].obs], [[1, ["A", "second"], "looked"], ["panel 1", "obs 1"], false, { current: 9 }]);
});

await test("at Home: what comes is shown, and nor the panel's state, nor what it sees, nor the mark are kept for it", async () => {
  const { p, was } = await onGame();
  p.steam.id = null, p.o.watts = 9, p.o.epoch = 1;
  void p.api().reload(1);
  await p.answer(1, "second");
  eq([p.shown(), p.orders, JSON.stringify(p.kept)], [[1, ["A", "second"], "second"], [], was]);
  await p.draw(), await p.poll();
  eq(p.orders, [], "nor later");
});

await test("held back at Home, and its page or the game open again: it's read anew, and what was read at Home is never kept", async () => {
  for (const how of ["the menu open all along", "closed and opened again"]) for (const watts of [15, 9]) for (const slow of [false, true]) {
    const { p } = await onGame(), what = `${how}, ${watts} W by now, ${slow}`;
    p.seen.length = 0;
    p.steam.id = null, p.o.watts = 9;
    void p.api().reload(1);
    await p.answer(1, "second");
    if (slow) p.o.holdPower = true, void p.api().reload(1), await p.answer(2, "third"); // and another reading of Home's still on its way
    if (how !== "the menu open all along") p.o.visible = false, await p.draw();
    p.steam.id = 1, p.o.watts = watts, p.o.holdPower = false, p.o.visible = true; // (its limit may be another one: a launch puts one in place)
    await p.draw();
    p.powers.forEach((f) => f()), await p.settled();
    eq(p.orders, [], `${what}: nothing till it's read`);
    for (let i = 2; i < p.gets.length; i++) await p.answer(i, "now");
    eq([p.shown(), p.orders, p.seen, p.kept[1].isNew], [[1, ["A", "now"], "looked"], ["panel 1", "obs 1"], [watts], false], `${what}: once, with what there is`);
    const n = p.gets.length;
    p.steam.id = null, await p.draw(), p.steam.id = 1, await p.draw();
    eq([p.orders.length, p.gets.length], [2, n], `${what}: nor again for going and coming back`);
  }
});

await test("the watts began to be read at Home and come once the game's open: they're read again", async () => {
  for (const reopened of [false, true]) {
    const { p } = await onGame();
    p.seen.length = 0;
    p.steam.id = null, p.o.watts = 9, p.o.holdPower = true;
    void p.api().reload(1);
    await p.answer(1, "second");
    if (reopened) p.o.visible = false, await p.draw();
    p.steam.id = 1, p.o.watts = 15, p.o.holdPower = false, p.o.visible = true;
    if (reopened) await p.draw();
    p.powers[0](), await p.settled();
    eq(p.orders, [], `${reopened}`);
    for (let i = 2; i < p.gets.length; i++) await p.answer(i, "now");
    eq([p.shown(), p.orders, p.seen], [[1, ["A", "now"], "looked"], ["panel 1", "obs 1"], [15]], `${reopened}`);
  }
});

await test("read at Home, with something else changing as you come back: nothing goes with what was read there", async () => {
  /** On the game again with the menu open or opened again, its watts another ones by now; what's still to be answered is; and only today's was seen */
  const back = async (p: ReturnType<typeof content>, what: string, reopened: boolean, first: () => Promise<void> = async () => {}) => {
    p.seen.length = 0;
    if (reopened) p.o.visible = false, await p.draw();
    p.steam.id = 1, p.o.watts = 15, p.o.visible = true;
    await first();
    await p.draw();
    for (let i = 2; i < p.gets.length; i++) await p.answer(i, "now");
    eq([p.seen, p.shown().slice(0, 2)], [[15], [1, ["A", "now"]]], `${what}, ${reopened}`);
  };
  for (const reopened of [false, true]) {
    for (const what of ["another epoch", "a pick"]) {
      const { p } = await onGame();
      p.steam.id = null, p.o.watts = 9;
      void p.api().reload(1);
      await p.answer(1, "second");
      await p.pick("calidad"); // looked at there: nothing's held back
      await back(p, what, reopened, async () => {
        if (what === "a pick") await p.pick("bateria");
        else p.api().setEv((e: any) => ({ ...e, obs_epoch: 7 }));
      });
    }
    const { p } = await onGame(); // on another game that the panel hasn't noticed, and back
    p.steam.id = null, p.o.watts = 9;
    void p.api().reload(1);
    await p.answer(1, "second");
    p.steam.id = 2, await p.draw();
    await back(p, "another game between", reopened, async () => p.api().setEv((e: any) => ({ ...e, obs_epoch: 7 })));
  }
});

await test("read on its page, and held back at Home for something else that changed: it's read anew too", async () => {
  const { p } = await onGame();
  p.seen.length = 0;
  p.steam.id = null;
  p.api().setEv((e: any) => ({ ...e, obs_epoch: 7 }));
  await p.draw();
  eq(p.orders, []);
  p.steam.id = 1, p.o.watts = 9, await p.draw();
  eq([p.orders, p.gets.length], [[], 2], "not with the watts of before it was closed");
  await p.answer(1, "now");
  eq([p.seen, p.orders.length], [[9], 2]);
});

/** Back from Home with 9 W read there, and it's being read anew: its data, or the watts (with its data in), are still to come. */
async function readingAnew(at: "data" | "watts") {
  const { p } = await onGame();
  p.seen.length = 0;
  p.steam.id = null, p.o.watts = 9;
  void p.api().reload(1);
  await p.answer(1, "second");
  p.steam.id = 1, p.o.watts = 15, p.o.holdPower = at === "watts", await p.draw();
  if (at === "watts") await p.answer(2, "anew");
  eq([p.orders, p.gets.length, p.powers.length], [[], 3, at === "watts" ? 1 : 0], `${at}: it's being read`);
  return p;
}

await test("at Home again while it's being read anew: nothing's kept there, and only the last reading is once it's back", async () => {
  for (const at of ["data", "watts"] as const) for (const reopened of [false, true]) for (const late of [false, true]) { // late: what was being read comes once it's back again
    const p = await readingAnew(at), was = JSON.stringify(p.kept), what = `${at}, reopened: ${reopened}, late: ${late}`;
    const comes = async () => (at === "watts" ? (p.powers[0](), await p.settled()) : await p.answer(2, "anew"));
    p.steam.id = null, p.o.watts = 9, p.o.holdPower = false, await p.draw();
    if (!late) await comes();
    eq([p.orders, JSON.stringify(p.kept)], [[], was], `${what}: at Home`);
    if (reopened) p.o.visible = false, await p.draw();
    p.steam.id = 1, p.o.watts = 21, p.o.visible = true, await p.draw();
    if (late) await comes();
    for (let i = 3; i < p.gets.length; i++) await p.answer(i, "last");
    await p.draw();
    eq([p.seen, p.orders, p.kept[1].obs, p.shown()], [[21], ["panel 1", "obs 1"], { current: 21 }, [1, ["A", late && at === "data" && !reopened ? "anew" : "last"], "looked"]], what);
  }
});

await test("the watts go by Home with nothing drawn there, or end there: they're read anew too", async () => {
  for (const ends of [false, true]) {
    const { p } = await onGame();
    p.seen.length = 0;
    p.o.watts = 15, p.o.holdPower = true;
    void p.api().reload(1);
    await p.answer(1, "second");
    p.steam.id = null, p.o.holdPower = false;
    if (ends) p.powers[0](), await tick(), await tick(); // (it's drawn only once it's back)
    else await p.poll();
    p.steam.id = 1, p.o.watts = 21;
    if (!ends) p.powers[0]();
    await p.draw();
    for (let i = 2; i < p.gets.length; i++) await p.answer(i, "last");
    eq([p.seen, p.shown()], [[21], [1, ["A", "last"], "looked"]], `ends there: ${ends}`);
  }
});

await test("back at the same game with nothing but the poll to tell: it's read anew, once, and what was read at Home never goes out", async () => {
  /** Its data and watts read at Home, with the poll there; and the game's open again, with other watts */
  const back = async () => {
    const { p } = await onGame();
    p.seen.length = 0, p.steam.id = null, p.o.watts = 9;
    void p.api().reload(1);
    await p.answer(1, "home");
    await p.poll();
    eq([p.gets.length, p.orders], [2, []], "at Home");
    p.steam.id = 1, p.o.watts = 18;
    return p;
  };
  const polls = async (p: ReturnType<typeof content>) => { for (let i = 0; i < 5; i++) await p.poll(); };
  { // it comes after some polls more, or fails and it isn't insisted on
    for (const fails of [false, true]) {
      const p = await back();
      await polls(p);
      eq([p.gets.length, p.orders, p.seen], [3, [], []], `asked for once, ${fails}`);
      if (fails) for (let i = 2; i < 5; i++) p.gets[i].go({ unsteady: true }), await p.settled();
      else await p.answer(2, "now");
      const n = p.gets.length;
      await polls(p);
      eq([p.gets.length, p.seen, p.orders, p.shown()[1]], [n, ...(fails ? [[], [], ["A", "home"]] : [[18], ["panel 1", "obs 1"], ["A", "now"]])], `and no more, ${fails}`);
    }
  }
  { // another game, and the first one again: each one's own, once, and never what was read at Home. eager: something of the first one changes as it's left
    for (const eager of [false, true]) {
      const p = await back();
      p.kept[2] = { goal: "bateria", isNew: true };
      p.steam.id = 2, p.o.watts = 12;
      if (eager) p.api().setEv((e: any) => ({ ...e, obs_epoch: 7 }));
      await p.poll(), await polls(p);
      eq([p.gets.slice(2).map((x) => x.id), p.seen], [[2], []], `the second one, ${eager}`);
      await p.answer(2, "its own"), await polls(p);
      eq([p.gets.length, p.seen, p.orders], [3, [12], ["panel 2", "obs 2"]], `looked at as ever, ${eager}`);
      p.steam.id = 1, p.o.watts = 18, await polls(p);
      eq([p.gets.length, p.gets[3].id], [4, 1], `the first one again, ${eager}`);
      await p.answer(3, "now"), await polls(p);
      eq([p.gets.length, p.seen, p.orders, p.shown().slice(0, 2)], [4, [12, 18], ["panel 2", "obs 2", "panel 1", "obs 1"], [1, ["A", "now"]]], `${eager}`);
    }
  }
  { // the other game's data can't be loaded: nothing's looked at, till they can
    const p = await back();
    p.kept[2] = { goal: "bateria", isNew: true };
    p.steam.id = 2, p.o.watts = 12, await polls(p);
    for (let i = 2; i < 5; i++) p.gets[i].go({ unsteady: true }), await p.settled();
    await polls(p);
    eq([p.gets.length, p.orders], [5, []], "it fails");
    await p.reopen(); // (with none in, it's asked for as it's closed too, and the last one is what counts)
    for (let i = 5; i < p.gets.length; i++) await p.answer(i, "its own");
    const n = p.gets.length;
    await polls(p);
    eq([p.gets.length, p.gets.slice(5).every((x) => x.id === 2), p.seen, p.orders], [n, true, [12], ["panel 2", "obs 2"]], "opened again");
  }
  { // another owner of the same one by then, and the list in between
    const p = await back();
    p.kept[1] = { goal: "bateria", isNew: true, whose: "B" };
    await polls(p), await p.answer(2, "B's"), await polls(p);
    eq([p.gets.length, p.seen, p.orders, p.shown().slice(0, 2)], [3, [18], ["panel 1", "obs 1"], [1, ["B", "B's"]]], "another owner");
    const q = await back();
    q.steam.id = null, await q.reopen(), eq(q.shown()[0], null, "the list");
    q.steam.id = 1, await polls(q);
    eq([q.gets.length, q.orders], [3, []], "from the list, once");
    await q.answer(2, "now"), await polls(q);
    eq([q.gets.length, q.seen, q.shown()[1]], [3, [18], ["A", "now"]]);
  }
  { // with the menu closed nothing's asked for: it is as it's opened
    const p = await back();
    p.steam.id = null, p.o.visible = false, await p.draw(), p.steam.id = 1;
    await polls(p);
    eq([p.gets.length, p.orders], [2, []], "closed");
    p.o.visible = true, await p.draw();
    for (let i = 2; i < p.gets.length; i++) await p.answer(i, "now");
    await polls(p);
    eq([p.seen, p.orders, p.shown()[1]], [[18], ["panel 1", "obs 1"], ["A", "now"]], "opened");
  }
  { // nothing read at Home, or at another game: the poll asks for nothing of this one
    const { p } = await onGame();
    p.steam.id = null, await p.poll(), p.steam.id = 1, await polls(p);
    eq([p.gets.length, p.orders], [1, []], "nothing read there");
    const q = await back();
    q.steam.id = 2, q.kept[2] = { goal: "bateria", isNew: true };
    await polls(q);
    eq([q.gets.slice(2).map((x) => x.id), q.orders], [[2], []], "another game");
    const r = await back(); // on another one that's drawn over before the poll notices, and back
    r.steam.id = 2, await r.draw(), r.steam.id = 1;
    await polls(r), await r.answer(2, "now"), await polls(r);
    eq([r.gets.length, r.seen, r.orders], [3, [18], ["panel 1", "obs 1"]], "another game, not noticed");
  }
});

/** Its data and watts read at Home, the menu closed there, and the game's open again with other watts: it's opened after some polls */
async function closedAtHome(polls = 2, watts = 18, before = (_: ReturnType<typeof content>) => {}) {
  const { p } = await onGame();
  p.seen.length = 0, p.steam.id = null, p.o.watts = 9;
  void p.api().reload(1);
  await p.answer(1, "home");
  p.o.visible = false, await p.draw();
  p.steam.id = 1, p.o.watts = watts, before(p);
  for (let i = 0; i < polls; i++) await p.poll();
  eq([p.gets.length, p.orders], [2, []], "closed: nothing's asked for");
  p.o.visible = true, await p.draw();
  return p;
}
const more = async (p: ReturnType<typeof content>) => { for (let i = 0; i < 5; i++) await p.poll(); };
/** A load that fails: the panel's own three tries, one after another */
const fails = async (p: ReturnType<typeof content>) => { for (let i = 0; i < 3; i++) p.gets.at(-1)!.go({ unsteady: true }), await p.settled(); };

await test("the menu closed at Home and opened on the game again: its data are asked for once, and nothing of what was read at Home goes out", async () => {
  for (const watts of [9, 18]) for (const polls of [0, 1, 2, 5]) {
    const p = await closedAtHome(polls, watts), what = `${watts} W, ${polls} polls`;
    eq([p.gets.slice(2).map((x) => x.id), p.orders, p.seen], [[1], [], []], what);
    await more(p), eq([p.gets.length, p.orders], [3, []], `${what}, on its way`);
    await p.answer(2, "now"), await more(p);
    eq([p.gets.length, p.shown()[1], p.orders, p.seen], [3, ["A", "now"], ["panel 1", "obs 1"], [watts]], what);
    await p.reopen(); // and as ever from then on
    eq(p.gets.length, 4, `${what}, opened once more`);
  }
});

await test("that one load fails: nothing's sent nor asked for again by itself, and opening the menu again asks once and puts it right", async () => {
  const p = await closedAtHome();
  for (const n of [5, 8]) { // (it fails twice in a row too)
    await fails(p), await more(p), await p.draw();
    eq([p.gets.length, p.shown()[1], p.orders, p.seen], [n, ["A", "home"], [], []], "it fails");
    await p.reopen(), await more(p);
    eq([p.gets.length, p.orders], [n + 1, []], "once");
  }
  await p.answer(8, "now"), await more(p);
  eq([p.gets.length, p.shown()[1], p.orders, p.seen], [9, ["A", "now"], ["panel 1", "obs 1"], [18]]);
});

await test("another game, or another owner, by the time the menu's opened or while its data come: each one's own, once, and nothing of the one before", async () => {
  const second = (p: ReturnType<typeof content>) => { p.kept[2] = { goal: "bateria", isNew: true }, p.steam.id = 2, p.o.watts = 12; };
  { // another one as it's opened, and the first one again
    const p = await closedAtHome(2, 18, second);
    eq([p.gets.slice(2).map((x) => x.id), p.orders], [[2], []], "the second one");
    await p.answer(2, "its own"), await more(p);
    eq([p.gets.length, p.orders, p.seen], [3, ["panel 2", "obs 2"], [12]], "looked at");
    p.steam.id = 1, p.o.watts = 18, await more(p);
    eq(p.gets.slice(3).map((x) => x.id), [1], "the first one again");
    await p.answer(3, "now"), await more(p);
    eq([p.gets.length, p.shown().slice(0, 2), p.orders.slice(2), p.seen], [4, [1, ["A", "now"]], ["panel 1", "obs 1"], [12, 18]]);
  }
  { // another one while the first one's are on their way: they come late
    const p = await closedAtHome();
    second(p), await more(p);
    eq(p.gets.slice(2).map((x) => x.id), [1, 2]);
    await p.answer(3, "its own"), await p.answer(2, "late"), await more(p);
    eq([p.gets.length, p.shown().slice(0, 2), p.orders, p.seen], [4, [2, ["A", "its own"]], ["panel 2", "obs 2"], [12]]);
  }
  for (const late of [false, true]) { // the same number, and another game: as it's opened, or by the time its data come
    const theirs = (p: ReturnType<typeof content>) => { p.kept[1] = { goal: "bateria", isNew: true, whose: "B" }; };
    const p = await closedAtHome(2, 18, late ? undefined : theirs);
    if (late) theirs(p);
    eq([p.gets.length, p.orders], [3, []], `another owner, ${late}`);
    await p.answer(2, "B's"), await more(p);
    eq([p.gets.length, p.shown().slice(0, 2), p.orders, p.seen, p.kept[1].panel.goal], [3, [1, ["B", "B's"]], ["panel 1", "obs 1"], [18], "bateria"], `another owner, ${late}`);
  }
});

await test("a priority still being kept as the menu's opened: it's kept once, it stands, and it's what's looked at", async () => {
  let keep = () => {};
  const p = await closedAtHome(0, 18, (q) => {
    void q.api().tries.pick({ game: 1, save: () => new Promise<boolean>((ok) => { q.orders.push("goal calidad"); keep = () => { q.kept[1].goal = "calidad"; ok(true); }; }), refused: () => false, here: () => true, say: () => {}, undo: async () => {}, back: () => false, look: async () => {} });
    q.api().setPresetIdx(2), q.orders.length = 0; // (it had gone out already)
  });
  eq(p.gets.length, 3);
  await p.answer(2, "now"); // it began before the priority was kept: it doesn't move the selector
  eq(p.orders, [], "not while it's being kept");
  keep(), await p.draw(), await more(p);
  eq([p.gets.length, p.orders, p.seen, p.kept[1].goal, p.kept[1].panel.goal], [3, ["panel 1", "obs 1"], [18], "calidad", "calidad"]);
});


await test("at Home with graphics waiting: a pick is asked for with nothing told of the game, and what isn't of a pick is held, and dropped once it's read anew", async () => {
  for (const pick of [true, false]) {
    const { p } = await onGame();
    p.seen.length = 0;
    p.steam.id = null;
    void p.api().reload(1);
    p.gets[1].go({ word: "waiting", left: 1, gfx_pending: "calidad" }), await p.settled();
    eq(p.orders, [], "its evaluation is what's on screen's");
    if (pick) await p.pick("calidad");
    else p.api().setPresetIdx(2), await p.draw();
    eq(p.orders, pick ? ["goal calidad", "obs 1"] : [], `pick: ${pick}`);
    p.orders.length = 0;
    p.steam.id = 1, p.o.watts = 9, await p.draw();
    p.gets.slice(2).forEach((g) => g.go({ word: "now", left: 1, gfx_pending: "calidad" })), await p.settled();
    eq([p.orders, p.shown()[1], p.kept[1].panel.state], [[], ["A", "now"], "not_optimized"], `pick: ${pick}, back`);
  }
  const { p } = await onGame(); // the same change that was held, on its page: it's asked for
  void p.api().reload(1);
  p.gets[1].go({ word: "waiting", left: 1, gfx_pending: "calidad" }), await p.settled();
  p.orders.length = 0;
  p.api().setPresetIdx(2), await p.draw();
  eq(p.orders, ["obs 1"], "on its page");
});

await test("another owner as it's being read anew: its own is what's shown and kept, and nothing of the one before", async () => {
  for (const at of ["data", "watts"] as const) for (const home of [false, true]) { // home: and at Home again in between
    const p = await readingAnew(at), what = `${at}, ${home}`;
    if (home) p.steam.id = null, await p.draw();
    p.kept[1] = { goal: "bateria", isNew: true, whose: "B" };
    p.o.holdPower = false, p.o.watts = 21;
    p.steam.id = 1, await p.draw();
    if (at === "watts") p.powers[0](), await p.settled();
    for (let i = at === "data" ? 2 : 3; i < p.gets.length; i++) await p.answer(i, "B's");
    eq([p.seen, p.orders, p.shown()], [[21], ["panel 1", "obs 1"], [1, ["B", "B's"], "looked"]], what);
    eq([p.kept[1].panel.whose, p.kept[1].panel.goal], ["B", "bateria"], what);
  }
});

await test("back from Home and its data can't be loaded: nothing's kept of what was read there, and the next load puts it right", async () => {
  const { p } = await onGame();
  p.seen.length = 0;
  p.steam.id = null, p.o.watts = 9;
  void p.api().reload(1);
  await p.answer(1, "second");
  p.steam.id = 1, p.o.watts = 15, await p.draw();
  p.gets[2].go({ unsteady: true, error: "made up" }), await p.settled();
  p.gets[3].go({ unsteady: true }), await p.settled(), p.gets[4].go({ unsteady: true }), await p.settled();
  await p.pick("calidad");
  eq([p.seen, p.gets.length, p.shown()[1]], [[], 5, ["A", "second"]], "what was on screen stays");
  await p.reopen(), await p.answer(5, "now");
  eq([p.seen, p.shown()[1]], [[15], ["A", "now"]]);
});

await test("loaded again on its page with nothing changed, then Home and back: it isn't looked at again", async () => {
  const { p, was } = await onGame();
  void p.api().reload(1);
  await p.answer(1, "same", 1);
  p.steam.id = null, await p.draw(), p.steam.id = 1, await p.draw();
  eq([p.orders, JSON.stringify(p.kept)], [[], was]);
});

await test("closed while its data, or its watts, were on their way: they're shown, and nothing's kept", async () => {
  for (const which of ["data", "watts"]) {
    const p = content();
    p.o.holdPower = which === "watts";
    await p.settled();
    if (which === "watts") await p.answer(0, "first");
    p.steam.id = null;
    const was = JSON.stringify(p.kept);
    if (which === "watts") p.powers[0](), await p.settled();
    else await p.answer(0, "first");
    eq([p.shown(), p.orders, JSON.stringify(p.kept)], [[1, ["A", "first"], "first"], [], was], which);
  }
});

await test("at Home, a priority that's picked is looked at once, as before; and its data coming, or its answer, keep nothing more", async () => {
  const { p } = await onGame();
  p.steam.id = null, p.o.epoch = 1; // (its answer brings another epoch, that on the game's page makes the panel look again)
  await p.pick("calidad");
  eq([p.orders, p.shown()[2]], [["goal calidad", "panel 1", "obs 1"], "looked"]);
  const was = JSON.stringify(p.kept);
  p.o.watts = 9;
  void p.api().reload(1);
  await p.answer(1, "second");
  eq([p.orders.length, p.shown(), JSON.stringify(p.kept)], [3, [1, ["A", "second"], "second"], was]);
});

await test("at Home, late: with the list there, another game, or another owner, nothing's kept of the one before, nor once a page is open again", async () => {
  { // the list
    const { p, was } = await onGame();
    p.steam.id = null;
    void p.api().reload(1);
    await p.answer(1, "held"); // shown, and not kept
    void p.api().reload(1);
    await p.reopen();
    eq(p.shown()[0], null, "the list");
    await p.answer(2, "late");
    eq([p.orders, JSON.stringify(p.kept)], [[], was]);
    p.kept[2] = { goal: "bateria", isNew: true };
    const n = p.gets.length;
    p.steam.id = 2, await p.poll();
    eq([p.shown()[0], p.orders, p.gets.slice(n).map((x) => x.id)], [2, [], [2]], "another game's page: nothing's told of the first one, nor asked");
    p.steam.id = null, await p.reopen(), p.steam.id = 1, await p.poll();
    eq([p.shown().slice(0, 2), p.orders], [[1, null], []], "and at its own again, not what was held back: its data are asked for");
  }
  { // another game, that's loaded and looked at as ever: once
    const { p } = await onGame();
    p.kept[2] = { goal: "bateria", isNew: true };
    p.steam.id = null;
    void p.api().reload(1);
    await p.answer(1, "held");
    p.steam.id = 2, await p.poll(), await p.answer(2, "its own");
    eq([p.orders, p.gets.length, p.shown().slice(0, 2)], [["panel 2", "obs 2"], 3, [2, ["A", "its own"]]]);
  }
  { // another game, and that one's closed too
    const { p, was } = await onGame();
    p.kept[2] = { goal: "bateria", isNew: true };
    p.steam.id = null;
    void p.api().reload(1);
    p.steam.id = 2, await p.poll(), p.steam.id = null;
    await p.answer(1, "late");
    eq([p.shown().slice(0, 2), p.orders], [[2, null], []]);
    await p.answer(2, "its own");
    eq([p.shown(), p.orders, JSON.stringify(p.kept[1])], [[2, ["A", "its own"], "its own"], [], JSON.stringify(JSON.parse(was)[1])]);
    eq([p.kept[2].isNew, p.kept[2].obs, p.kept[2].panel], [true, undefined, undefined]);
  }
  { // the shortcut opens another one by now
    const { p } = await onGame();
    p.steam.id = null, p.kept[1] = { goal: "bateria", isNew: true, whose: "B" };
    const was = JSON.stringify(p.kept);
    void p.api().reload(1);
    await p.answer(1, "B's");
    eq([p.shown(), p.orders, JSON.stringify(p.kept)], [[1, ["B", "B's"], "B's"], [], was]);
  }
});

// The pad's focus while the panel is loaded again
const RETRY = "m3.retry", AGAIN = "common.retrying";
/** A game's first load can't tell which game it is: said, with a button to try again, and the pad on it */
async function stuck() {
  const p = content();
  p.kept[2] = { goal: "equilibrado", isNew: true, whose: "B" };
  await p.settled();
  for (let i = 0; i < 3; i++) p.gets.at(-1)!.go({ unsteady: true, error: "can't be told" }), await p.settled();
  eq([p.on.screen(), p.on.down(), p.on.button()], ["can't be told|" + RETRY, true, RETRY]);
  return p;
}

await test("tried again and it fails again, one way or another: the pad stays on the same button all along, and it asks once at a time", async () => {
  const p = await stuck();
  for (const how of ["unsteady", "failed", "unsteady"]) {
    const n = p.gets.length;
    p.on.press(), p.on.press(), await p.settled();
    eq([p.on.button(), p.gets.length], [AGAIN, n + 1], `${how}: being asked for, once`);
    p.on.press(), await p.settled();
    eq(p.gets.length, n + 1, `${how}: nor pressed again meanwhile`);
    if (how === "failed") p.gets.at(-1)!.no(), await p.settled();
    else for (let i = 0; i < 3; i++) p.gets.at(-1)!.go({ unsteady: true, error: "can't be told" }), await p.settled();
    eq([p.on.screen(), p.on.button()], [(how === "failed" ? "panel.failed|" : "can't be told|") + RETRY, RETRY], `${how}: and it can be pressed again`);
  }
});

await test("tried again and it comes: the panel takes the button's place, and loaded again with the game the same it never goes away", async () => {
  const p = await stuck();
  p.on.press(), await p.settled();
  await p.answer(p.gets.length - 1, "now");
  eq([p.on.screen(), p.on.button(), p.shown()[1]], ["panel", null, ["A", "now"]]);
  const n = p.gets.length, seen: string[] = [], drawn = p.on.drawn;
  p.on.drawn = (x) => { drawn(x), seen.push(p.on.screen()); };
  void p.api().reload(1), await p.settled(), await p.answer(n, "later");
  await p.reopen(), await p.answer(n + 1, "opened again");
  eq([[...new Set(seen)], p.shown()[1]], [["panel"], ["A", "opened again"]], "the panel, in every drawing");
});

await test("another game while it's tried again: its button isn't the one before's, what comes late changes nothing, and one kept from before asks for nothing", async () => {
  for (const how of ["comes", "fails"]) for (const back of [false, true]) for (const last of [false, true]) {
    const p = await stuck(), what = `${how}, ${back}, ${last}`, old = p.on.held();
    p.on.press(), await p.settled();
    const first = p.gets.at(-1)!;
    p.steam.id = 2, await p.poll();
    eq([p.on.button(), p.on.screen(), p.gets.at(-1)!.id], [null, "", 2], `${what}: the pad isn't left on a button of another game`);
    if (back) p.steam.id = 1, await p.poll();
    const n = p.gets.length, id = back ? 1 : 2;
    if (!back) old(), await p.settled(), eq(p.gets.length, n, `${what}: one kept from before`);
    const late = async () => { how === "comes" ? first.go({ word: "late" }) : first.no(); await p.settled(); };
    if (!last) await late(), eq([p.on.screen(), p.shown()], ["", [id, null, null]], `${what}: late`);
    for (let i = 0; i < 3; i++) p.gets.at(-1)!.go({ unsteady: true, error: "nor this one" }), await p.settled();
    eq([p.on.screen(), p.on.button()], ["nor this one|" + RETRY, null], `${what}: its own, to be pressed anew`);
    p.on.down(), p.on.press(), await p.settled();
    eq([p.gets.at(-1)!.id, p.gets.length, p.on.button()], [id, n + 3, AGAIN], what);
    if (last) await late(), eq([p.on.button(), p.shown()], [AGAIN, [id, null, null]], `${what}: this one's still being asked for`);
  }
});

/** That load's get_game fails: the call itself, or as the shortcut won't stay the same game (asked three times) */
const FAILS = {
  call: async (p: ReturnType<typeof content>, g: { no: () => void }) => { g.no(), await p.settled(); },
  unsteady: async (p: ReturnType<typeof content>, g: any) => { for (let i = 0; i < 3; i++) g.go({ unsteady: true, error: "can't be told" }), await p.settled(), g = p.gets.at(-1)!; },
};
const FAILED = "panel.failed|" + RETRY, SAID = { call: FAILED, unsteady: "can't be told|" + RETRY };
const unheard: unknown[] = [];
process.on("unhandledRejection", (e) => void unheard.push(String(e)));

await test("a game's first load fails: it's said, in the plugin's own words, instead of waiting for ever; it isn't asked for by itself, and tried again it comes", async () => {
  const p = content();
  unheard.length = 0;
  await p.settled();
  eq(p.on.screen(), "");
  await FAILS.call(p, p.gets[0]);
  for (let i = 0; i < 4; i++) eq([p.on.screen(), p.shown(), p.gets.length], [FAILED, [1, null, null], 1], `${i} polls later`), await p.poll();
  p.on.down(), p.on.press(), await p.settled();
  eq([p.on.screen(), p.on.button(), p.gets.length], ["panel.failed|" + AGAIN, AGAIN, 2]);
  await FAILS.call(p, p.gets[1]);
  eq([p.on.screen(), p.on.button(), p.orders], [FAILED, RETRY, []], "it fails again, and nothing's kept of the game");
  p.on.press(), await p.settled(), await p.answer(2, "now");
  eq([p.on.screen(), p.shown()], ["panel", [1, ["A", "now"], "looked"]]);
  await p.reopen();
  await FAILS.call(p, p.gets[3]);
  eq([p.on.screen(), p.shown()[1]], ["panel", ["A", "now"]], "with its data on screen, one that fails takes nothing away");
  eq(unheard, [], "and no failure's left for nobody");
});

await test("asked for again before the first load ends: only the newest one says whether it came, whichever ends last", async () => {
  for (const how of ["call", "unsteady"] as const) for (const then of ["comes", "call", "unsteady"] as const) for (const oldLast of [false, true]) {
    const p = content(), what = `${how}, ${then}, ${oldLast}`;
    await p.settled(), void p.api().reload(1).catch(() => {}), await p.settled(); // (a research of its own ended)
    const [old, now] = p.gets;
    const newest = async () => { then === "comes" ? now.go({ word: "now" }) : await FAILS[then](p, now); await p.settled(); };
    const ends = then === "comes" ? "panel" : SAID[then];
    if (!oldLast) await FAILS[how](p, old), eq(p.on.screen(), "", `${what}: still on its way`);
    await newest();
    eq(p.on.screen(), ends, what);
    if (oldLast) await FAILS[how](p, old), eq(p.on.screen(), ends, `${what}: nothing's changed by the old one`);
  }
  const p = content(); // the newest fails, and an older one comes after it: it isn't shown, as ever
  await p.settled(), void p.api().reload(1).catch(() => {}), await p.settled();
  await FAILS.call(p, p.gets[1]), await p.answer(0, "old");
  eq([p.on.screen(), p.shown()[1]], [FAILED, null]);
});

await test("another game and back before the first load ends: neither game's old failure is said of the one there is, and each one's own is", async () => {
  for (const how of ["call", "unsteady"] as const) for (const comes of [false, true]) {
    const p = content(), what = `${how}, ${comes}`;
    p.kept[2] = { goal: "equilibrado", isNew: true, whose: "B" };
    await p.settled();
    p.steam.id = 2, await p.poll();
    const [a, b] = p.gets;
    await FAILS[how](p, a);
    eq([p.on.screen(), p.shown()], ["", [2, null, null]], `${what}: A's, on B`);
    p.steam.id = 1, await p.poll();
    const again = p.gets.at(-1)!;
    eq(again.id, 1);
    await FAILS[how](p, b);
    eq([p.on.screen(), p.shown()], ["", [1, null, null]], `${what}: B's, back on A`);
    comes ? again.go({ word: "now" }) : again.no();
    await p.settled();
    eq(p.on.screen(), comes ? "panel" : FAILED, what);
  }
  for (const how of ["call", "unsteady"] as const) { // A's first one, once back on A
    const p = content();
    p.kept[2] = { goal: "equilibrado", isNew: true, whose: "B" };
    await p.settled(), p.steam.id = 2, await p.poll(), p.steam.id = 1, await p.poll();
    const again = p.gets.at(-1)!;
    await FAILS[how](p, p.gets[0]);
    eq(p.on.screen(), "", how);
    again.go({ word: "now" }), await p.settled();
    eq(p.on.screen(), "panel", how);
  }
});

await test("whoever waits for a load: true only if it's the one shown; false if a newer one took its place or it can't be told which game it is; and one that fails fails for them, though it isn't said", async () => {
  const ends = (x: Promise<unknown>) => x.then(String, (e) => `failed: ${e.message}`);
  for (const shown of [false, true]) {
    const p = content();
    await p.settled();
    if (shown) await p.answer(0, "first");
    const screen = p.on.screen(), n = p.gets.length;
    const old = ends(p.api().reload(1)), late = ends(p.api().reload(1)), now = ends(p.api().reload(1));
    await p.settled();
    p.gets[n].no(), p.gets[n + 1].go({ word: "late" }), await p.settled();
    eq([await old, await late, p.on.screen()], ["failed: made up", "false", screen], `${shown}`);
    p.gets[n + 2].no(), await p.settled();
    eq([await now, p.on.screen()], ["failed: made up", shown ? "panel" : FAILED], `${shown}: never as if it had come`);
    const lost = ends(p.api().reload(1));
    await p.settled(), await FAILS.unsteady(p, p.gets.at(-1)!);
    eq([await lost, p.on.screen()], ["false", shown ? "panel" : SAID.unsteady], `${shown}`);
    const good = ends(p.api().reload(1));
    await p.settled(), await p.answer(p.gets.length - 1, "now");
    eq([await good, p.shown()[1]], ["true", ["A", "now"]], `${shown}`);
  }
  eq(unheard, []);
});

await test("no answer to a game's first load: said after a while, with a way to try again; nothing's asked for by itself, nor by closing and opening the menu, and a slow answer is still shown", async () => {
  for (const opened of [false, true]) {
    const p = content();
    await p.settled(), await p.pass(WAIT_MS - 1);
    eq([p.on.screen(), p.gets.length], ["", 1], "not yet");
    if (opened) await p.reopen(), eq([p.on.screen(), p.gets.length], ["", 1], "opened again: that one's still on its way");
    await p.pass(1), p.on.down();
    for (let i = 0; i < 5; i++) await p.pass(WAIT_MS);
    if (opened) await p.reopen();
    eq([p.on.screen(), p.on.button(), p.gets.length, p.orders, p.timers.size], [FAILED, RETRY, 1, [], 0], `${opened}`);
    await p.answer(0, "slow");
    eq([p.on.screen(), p.shown()[1]], ["panel", ["A", "slow"]], `${opened}: slow, and it's the only one asked for`);
    eq(p.gets.length, opened ? 2 : 1, `${opened}: read again once it's in, if the menu was opened since`);
    if (opened) await p.answer(1, "now"), eq([p.shown()[1], p.gets.length, p.timers.size], [["A", "now"], 2, 0], "and once");
  }
});

await test("tried again with no answer either: once at a time, the pad stays on it and it can be pressed again; and only the newest one's answer is shown", async () => {
  for (const ends of ["comes", "call", "unsteady"] as const) {
    const p = content();
    await p.settled(), await p.pass(WAIT_MS), p.on.down();
    p.on.press(), p.on.press(), await p.settled(), await p.pass(WAIT_MS - 1), await p.reopen();
    eq([p.on.button(), p.gets.length, p.timers.size], [AGAIN, 2, 1], `${ends}: being asked for, also as the menu's opened again`);
    await p.answer(0, "the first one's");
    eq([p.on.button(), p.shown()[1]], [AGAIN, null], `${ends}: nobody waits for that one any more`);
    await p.pass(1);
    eq([p.on.button(), p.gets.length, p.timers.size], [RETRY, 2, 0], `${ends}: nor this one answers`);
    p.on.press(), await p.settled();
    eq([p.on.button(), p.gets.length], [AGAIN, 3], ends);
    p.gets[1].no(), await p.settled();
    eq([p.on.button(), p.on.screen()], [AGAIN, "panel.failed|" + AGAIN], `${ends}: the second one's failure isn't of the third`);
    await p.pass(1000);
    if (ends === "comes") await p.answer(2, "now");
    else await FAILS[ends](p, p.gets[2]);
    eq([p.on.screen(), p.timers.size, p.gets.length], [ends === "comes" ? "panel" : SAID[ends], 0, ends === "unsteady" ? 5 : 3], `${ends}: asked for since the menu was opened, it isn't read again`);
  }
});

await test("a slow answer in time, and one that fails in time: nothing's said later of them", async () => {
  const p = content();
  await p.settled(), await p.pass(WAIT_MS - 1), await p.answer(0, "in time");
  eq([p.on.screen(), p.timers.size], ["panel", 0]);
  void p.api().reload(1), await p.settled(), await p.pass(WAIT_MS);
  eq([p.on.screen(), p.shown()[1], p.gets.length], ["panel", ["A", "in time"], 2], "with its data on screen, one that doesn't come takes nothing away");
  await p.answer(1, "later"), eq(p.shown()[1], ["A", "later"]);
  const q = content();
  await q.settled(), await FAILS.unsteady(q, q.gets[0]), await q.pass(WAIT_MS);
  eq([q.on.screen(), q.timers.size], [SAID.unsteady, 0], "it keeps why");
});

await test("another game, and back, with no answer: each visit has its own time, and what's late of another one says nothing", async () => {
  const p = content();
  p.kept[2] = { goal: "equilibrado", isNew: true, whose: "B" };
  await p.settled(), await p.pass(WAIT_MS - 1000);
  p.steam.id = 2, await p.poll(), await p.pass(1000);
  eq([p.on.screen(), p.gets.length], ["", 2], "the first game's time isn't this one's");
  p.steam.id = 1, await p.poll(), await p.pass(WAIT_MS - 1000);
  eq([p.on.screen(), p.gets.map((x) => x.id)], ["", [1, 2, 1]], "nor is the second one's, nor the first visit's");
  await p.answer(0, "first visit"), await p.answer(1, "B's");
  eq([p.on.screen(), p.shown()], ["", [1, null, null]]);
  await p.pass(1000);
  eq([p.on.screen(), p.timers.size], [FAILED, 0], "its own");
  p.on.down(), p.on.press(), await p.settled(), p.steam.id = 2, await p.poll();
  eq([p.on.screen(), p.gets.length], ["", 5], "tried again, and another game by then: none of it's left");
  await p.pass(WAIT_MS), eq(p.on.screen(), FAILED), await p.answer(3, "A's"), await p.answer(4, "B's own");
  eq([p.on.screen(), p.shown().slice(0, 2)], ["panel", [2, ["B", "B's own"]]]);
});

await test("the panel closes with a load on its way: no time's left running, nor runs for one that begins later", async () => {
  const p = content();
  await p.settled();
  void p.api().reload(1).catch(() => {}), await p.settled();
  eq([p.gets.length, p.timers.size], [2, 1], "only the newest one's");
  p.close();
  eq(p.timers.size, 0);
  void p.api().reload(1).catch(() => {}), await p.settled();
  eq(p.timers.size, 0);
  p.gets.forEach((x) => x.no()), await p.settled();
  eq(unheard, []);
});

const MEASURE = ts.transpileModule(PART("const POLL_MS = 30000;", "  const d = s.d;\n  const hist = ") + `  api.ev = e, api.evd = evd;
  api.card = ((t: any) => {
    const sessions = [1], diff = false;
` + PART("  const limits = M.limitsView(", "  const goBack = ") + "return <>" + PART("{sessions.length > 0 && fps && e && !limits && (", "      {d.regress &&") + `</>;
  })(api.t);
  return s.stale ? h("div", null, "data " + s.d.word, h(DialogButton, { onClick: () => { ses.retry(); evd.poll(); } }, t(ses.again ? "common.retrying" : "m3.retry"))) : "data " + s.d.word;\n}`, JSX).outputText;
/** Measure as it's written in src/index.tsx up to its data, with what it asks for held by the test */
function measure(takes: { ses?: number; ev?: number } = {}) { // seconds each one takes; 0: the test answers
  const cells: any[] = [], on = pad(), polls = new Set<() => void>(), asked: { fps: number; ok: (word?: unknown) => void; no: (e?: unknown) => void }[] = [], evs: typeof asked = [];
  let at = 0, due = true, run: (() => void)[] = [], props: any = { appid: 1, whose: "A", onStray: () => {}, cameBack: 0, goal: "equilibrado", fps: 60, active: true };
  const useState = (x: any) => { const i = at++; if (!(i in cells)) cells[i] = x; return [cells[i], (v: any) => { const n = typeof v === "function" ? v(cells[i]) : v; if (!Object.is(n, cells[i])) cells[i] = n, due = true; }]; };
  const useRef = (x: any) => { const i = at++; return (cells[i] ??= { current: x }); };
  const useEffect = (f: any, deps: unknown[]) => { const i = at++, was = cells[i]; if (was && was.deps.every((x: any, k: number) => Object.is(x, deps[k]))) return; run.push(() => { was?.end?.(); cells[i] = { deps, end: f() }; }); };
  const read = (name: string) => (appid: number, goal: string, fps: number) => new Promise((ok, no) => {
    (name === "get_sessions" ? asked : evs).push({ fps, ok: (word: unknown = fps) => ok({ appid, goal, fps, ...(word && typeof word === "object" ? word : { word }) }), no: (e: unknown = new Error("made up")) => no(e) });
    if (name === "get_sessions" ? takes.ses : takes.ev) timer(() => ok({ appid, goal, fps, word: `at ${now / 1000}` }), (name === "get_sessions" ? takes.ses! : takes.ev!) * 1000);
    else if (name !== "get_sessions" && takes.ev === undefined) ok({ appid, goal, fps });
  });
  const timers = new Map<number, [number, () => void, number]>(), api: any = { t: String }; // the time goes by only as the test says; the poll's too
  let now = 0, last = 0;
  const timer = (f: () => void, ms: number, each = 0) => (timers.set(++last, [now + ms, f, each]), last), off = (i: any) => void timers.delete(i);
  const env: Record<string, unknown> = { useState, useRef, useEffect, M, h, api, WAIT_MS, perGame: () => perGame<string>({ set: timer, clear: off }), Fragment: "fragment", readsOf: () => read, look: null, Another, t: String, appName: String, TrialCard: "TrialCard", DialogButton: "DialogButton", Spinner: "Spinner", Verdict: "Verdict", KV: "KV", watts: String, locale: "en",
    setInterval: (f: () => void, ms: number) => (polls.add(f), timers.set(++last, [now + ms, f, ms]), { f, i: last }), clearInterval: (x: any) => (polls.delete(x.f), off(x.i)) };
  const Tab = new Function(...Object.keys(env), `${MEASURE}\nreturn MeasureTab;`)(...Object.values(env));
  const settled = async () => { for (let i = 0; i < 12; i++) { while (due) due = false, at = 0, run = [], on.drawn(Tab(props)), run.forEach((f) => f()); await tick(); } };
  /** So many seconds go by; each: what's looked at whenever something happens */
  const pass = async (s: number, each = () => {}) => {
    for (const end = now + s * 1000; now < end; each()) {
      now += 1000;
      if (![...timers.values()].some((x) => x[0] <= now)) continue; // (nothing to do till then)
      for (const [i, x] of [...timers]) if (x[0] <= now && timers.has(i)) x[2] ? (x[0] += x[2]) : timers.delete(i), x[1]();
      await settled();
    }
  };
  return { on, asked, evs, api, timers, pass, close: () => cells.forEach((x) => x?.end?.()), settled, goes: async (more: any) => { props = { ...props, ...more }, due = true; await settled(); }, poll: async () => { polls.forEach((f) => f()); await settled(); } };
}

await test("Measure can't be loaded and it's tried again: the pad stays on the same button till it comes, and another target doesn't take it for its own", async () => {
  const m = measure();
  await m.settled(), m.asked[0].no(), await m.settled();
  m.on.down();
  for (const n of [1, 2]) {
    eq(m.on.button(), RETRY);
    m.on.press(), await m.settled(), m.on.press(), await m.settled();
    eq([m.on.button(), m.asked.length], [AGAIN, n + 1], "once at a time");
    m.asked[n].no(), await m.settled();
  }
  m.on.press(), await m.settled(), await m.poll(); // its own every 30 s, with that one still to answer: nothing more
  eq([m.on.button(), m.asked.length], [AGAIN, 4]);
  m.asked[3].no(), await m.settled();
  eq(m.on.button(), RETRY);
  m.on.press(), await m.settled(), await m.goes({ fps: 40 });
  eq([m.on.button(), m.asked.at(-1)!.fps], [null, 40], "another target: not the button of the one before");
  m.asked[4].no(), await m.settled();
  eq(m.on.screen().includes(RETRY), false, "nor what came late");
  m.asked[5].no(), await m.settled();
  m.on.down(), eq(m.on.button(), RETRY);
  m.on.press(), await m.settled(), m.asked[6].ok(), await m.settled();
  eq([m.on.screen(), m.on.button()], ["data 40", null]);
});

await test("Measure for 300 s with reads that always take 29, 31 or 61 s: one at a time of each, and what comes is shown", async () => {
  for (const [s, asks] of [[29, 11], [31, 6], [61, 4]]) {
    const m = measure({ ses: s, ev: s }), seen = { ses: new Set(), ev: new Set() };
    let stale = 0;
    await m.settled();
    await m.pass(300, () => {
      const [, w] = /data at (\d+)/.exec(m.on.screen()) ?? [];
      if (w) seen.ses.add(w), stale += +m.on.screen().includes(RETRY);
      if (m.api.ev?.d) seen.ev.add(m.api.ev.d.word);
    });
    const came = Array.from({ length: asks }, (_, i) => i * Math.ceil(s / 30) * 30 + s).filter((x) => x <= 300).length;
    eq([m.asked.length, m.evs.length, seen.ses.size, seen.ev.size], [asks, asks, came, came], `${s} s`);
    eq(stale > 0, s > 60, `${s} s: only what's more than 60 s late is said as not updated`);
  }
});

await test("Measure with no answer at all: asked for once, said after 15 s with a way to try again, and once more only as it's pressed; a slow answer is shown, the old one isn't", async () => {
  const m = measure({ ses: 0, ev: 0 });
  await m.settled(), await m.pass(14);
  eq([m.on.screen().includes(RETRY), m.asked.length, m.evs.length], [false, 1, 1]);
  await m.pass(1), m.on.down();
  eq(m.on.button(), RETRY);
  await m.pass(285), await m.goes({ active: false }), await m.goes({ active: true });
  eq([m.on.button(), m.asked.length, m.evs.length, m.api.ev], [RETRY, 1, 1, undefined], "nor as the menu's opened again");
  m.on.press(), m.on.press(), await m.settled();
  eq([m.on.button(), m.asked.length, m.evs.length], [AGAIN, 2, 1], "the sessions': the evidence is still on its way on its own");
  m.asked[0].ok("old"), await m.settled(), eq(m.on.button(), AGAIN, "the old one's dropped");
  await m.pass(15), eq([m.on.button(), m.asked.length], [RETRY, 2], "nor this one");
  await m.pass(60), m.asked[1].ok("slow"), await m.settled();
  eq([m.on.screen(), m.api.ev.err], ["data slow", true], "slow, and nobody asked for another: shown; the evidence has its own mark");
  m.evs[0].ok("slow too"), await m.settled(), eq([m.api.ev.d.word, m.asked.length], ["slow too", 2]);
  await m.pass(30), eq([m.asked.length, m.evs.length], [3, 3 - 1], "and the poll goes on");
});

await test("Measure's last reading stays while the next one doesn't come: marked after 60 s, tried again with the pad on the same button, each of the two on its own", async () => {
  const m = measure({ ses: 0, ev: 0 });
  await m.settled(), m.asked[0].ok("good"), m.evs[0].ok("good"), await m.settled(), await m.pass(30);
  m.evs[1].ok("newer"), await m.settled(), await m.pass(59);
  eq([m.on.screen(), m.asked.length, m.evs.length], ["data good", 2, 3], "the evidence goes on");
  await m.pass(1), m.on.down();
  eq([m.on.screen(), m.on.button(), m.api.ev.d.word, !!m.api.ev.stale], ["data good|" + RETRY, RETRY, "newer", false]);
  m.on.press(), await m.settled(), eq([m.on.screen(), m.asked.length], ["data good|" + AGAIN, 3]);
  await m.pass(15), eq([m.on.screen(), m.on.button()], ["data good|" + RETRY, RETRY], "no answer either");
  m.on.press(), await m.settled(), m.asked[1].ok("old"), m.asked[2].no(), await m.settled();
  eq([m.on.screen(), m.on.button(), m.asked.length], ["data good|" + AGAIN, AGAIN, 4], "nothing of the ones before");
  m.asked[3].no(), await m.settled(), eq([m.on.screen(), m.on.button()], ["data good|" + RETRY, RETRY]);
  m.on.press(), await m.settled(), m.asked[4].ok("now"), await m.settled(), eq(m.on.screen(), "data now");
  const n = m.evs.length; // the evidence, tried again on its own
  m.api.evd.retry(), m.api.evd.retry(), await m.settled();
  eq([m.api.evd.again, m.evs.length, m.asked.length], [true, n + 1, 5]);
  m.evs[n - 1].ok("old"), await m.settled(), eq(m.api.ev.d.word, "newer");
  m.evs[n].ok("its own"), await m.settled(), eq([m.api.evd.again, m.api.ev.d.word, m.on.screen()], [false, "its own", "data now"]);
});

await test("Measure on another target and back, read again as it was another's, or closed: nothing's shown of what was asked for before, and no time's left", async () => {
  const m = measure({ ses: 0, ev: 0 });
  await m.settled(), await m.pass(10), await m.goes({ fps: 40 });
  await m.pass(10), eq([m.on.screen().includes(RETRY), m.asked.map((x) => x.fps)], [false, [60, 40]], "each one's own time");
  m.asked[0].ok("60's"), await m.settled(), eq(m.on.screen().includes("data"), false);
  await m.goes({ fps: 60 }), eq(m.asked.length, 3, "back: asked for anew");
  m.asked[1].ok("40's"), await m.settled(), eq(m.on.screen().includes("data"), false);
  await m.goes({ cameBack: 1 }), eq([m.asked.length, m.evs.length], [4, 4], "read again as it was another's");
  m.asked[2].ok("another's"), await m.settled(), eq(m.on.screen().includes("data"), false);
  m.asked[3].ok("now"), m.evs[3].ok("now"), await m.settled(), eq([m.on.screen(), m.api.ev.d.word], ["data now", "now"]);
  let strayed = 0;
  await m.goes({ onStray: () => strayed++, fps: 30 });
  eq([m.asked.length, m.timers.size], [5, 4], "the poll, one each, and the evidence's of 40, that nobody answered");
  m.close(), eq(m.timers.size, 0);
  m.asked[4].no(new Another()), m.evs[4].ok("late"), await m.settled();
  eq([strayed, m.on.screen().includes("data"), m.timers.size], [0, false, 0], "closed");
  eq(unheard, []);
});

/** The power limits' card as it's drawn, told in a language, with what the backend really gives (tests/test_power_view.py) */
const LIM = JSON.parse(readFileSync(new URL("./fixtures/power_limits.json", import.meta.url), "utf8")) as Record<string, M.Limits>;
const TEXTS = Object.fromEntries(["es", "en"].map((l) => [l, Object.fromEntries([...readFileSync(new URL(`../../src/i18n/${l}.ts`, import.meta.url), "utf8").matchAll(/^\s*("[^"]+"): (".*"),$/gm)].map((m) => [JSON.parse(m[1]), JSON.parse(m[2])]))]));
async function limitsCard(lang = "en") {
  const m = measure({ ses: 0, ev: 0 });
  m.api.t = (k: string, vars: any = {}) => (TEXTS[lang][k] as string).replace(/\{(\w+)\}/g, (_, v) => String(vars[v]));
  await m.settled(), m.asked[0].ok("sessions"), await m.settled();
  const says = () => { const out: string[] = [], go = (n: any): void => { if (Array.isArray(n)) n.forEach(go); else if (typeof n === "string") out.push(n); else if (n && typeof n === "object") { if (n.type === "KV") out.push(...n.props.rows.map((r: string[]) => r.join(" "))); go(n.children); } }; go(m.api.card); return out; };
  /** The last one asked for is answered, with the sessions' own */
  const tells = async (k: string | M.Limits, i = m.evs.length - 1) => { m.asked.at(-1)!.ok("sessions"), m.evs[i].ok({ limits: typeof k === "string" ? LIM[k] : k }), await m.settled(); };
  return { m, says, tells, stable: () => says().some((x) => /stable/i.test(x)) };
}

await test("Measure's power limits: \"proven stable\" goes as soon as the next answer doesn't say so, for another step, another way of playing or none at all", async () => {
  for (const [k, head] of [["smaller_step", "Lowest limit measured: 17 W"], ["changed", TEXTS.en["m3.pl.nothing"]], ["unknown", TEXTS.en["m3.pl.context_unknown"]], ["external", TEXTS.en["m3.pl.nothing"]]]) {
    const c = await limitsCard();
    await c.tells("stable"), eq([c.stable(), c.says()[1]], [true, "Lowest limit proven stable: 17 W"]);
    await c.m.pass(30), await c.tells(k);
    eq([c.m.evs.length, c.stable(), c.says()[1]], [2, false, head], k);
    await c.m.pass(30), await c.tells("stable"), eq(c.stable(), true, `${k}, and back`);
    await c.m.pass(30), await c.tells(null as any), eq(c.says(), ["Power limit for 60 FPS", TEXTS.en["m3.pl.err"]], "couldn't be worked out");
  }
});

await test("Measure's power limits: with no newer answer they're told as of when they were read, and one from before the change never comes back", async () => {
  const c = await limitsCard(), old = /^I couldn't refresh this: it's what there was at \d/;
  await c.tells("stable"), eq(c.says().some((x) => old.test(x)), false);
  await c.m.pass(30), c.m.evs[1].no(), await c.m.settled();
  eq([old.test(c.says()[1]), c.says()[3]], [true, "Lowest limit proven stable: 17 W"], "said before anything else");
  await c.m.pass(30), c.m.api.evd.retry(), await c.m.settled(); // the poll's is still on its way
  await c.tells("changed", 3), eq([c.stable(), c.says().some((x) => old.test(x))], [false, false]);
  await c.tells("stable", 2), eq(c.stable(), false, "what was asked for before");
});

await test("Measure's power limits on another game, priority or target: nothing's told of the one before, whatever comes, fails or is late", async () => {
  for (const to of [{ appid: 2 }, { goal: "bateria" }, { fps: 40 }]) {
    const c = await limitsCard(), what = JSON.stringify(to);
    await c.tells("stable"), await c.m.pass(30); // and another one on its way
    await c.m.goes(to), c.m.asked.at(-1)!.ok("sessions"), await c.m.settled();
    eq([c.m.evs.length, c.says()], [3, []], `${what}: not read yet`);
    await c.tells("stable", 1), eq(c.says(), [], `${what}: the one before's, late`);
    c.m.evs[2].no(), await c.m.settled(), eq([c.says().length, c.says()[1]], [3, TEXTS.en["m3.pl.err"]], `${what}: it fails`);
    await c.m.pass(30), await c.tells("measured"), eq([c.stable(), c.says()[1]], [false, "Lowest limit measured: 17 W"], what);
  }
});

await test("Measure's power limits in Power Control's hands: it's said whose they are, and never that anything was applied", async () => {
  for (const lang of ["es", "en"]) for (const l of [LIM.stable, LIM.measured, LIM.nothing, LIM.short]) for (const control of ["external", "auto_unknown", "auto_tdp"]) {
    const c = await limitsCard(lang);
    await c.tells({ ...l, control });
    const said = c.says(), hands = TEXTS[lang][`m3.pl.c.${control === "auto_tdp" ? control : "external"}`];
    eq([said.filter((x) => x === hands).length, said.at(-1)], [1, TEXTS[lang]["m3.pl.foot"]], `${lang}, ${l.state}, ${control}`);
    eq(said.filter((x) => /aplicad|aplicó|he puesto|applied|I('ve)? set\b/i.test(x)), [], `${lang}, ${l.state}, ${control}`);
  }
});

await test("Measure's evidence doesn't come: there's one button to try it again, also with no comparisons to show it in", async () => {
  const cards = ts.transpileModule(PART("  const diff = !!grp", "  const inGroup = ") + "return <>" + PART("{diff && (", "          {!e ? (") + "</div>)}" + PART("{sessions.length > 0 && fps && e && !limits && (", "      {d.regress &&") + "</>;", JSX).outputText;
  const shown = (e: any, grp: any, limits: any) => {
    const env: Record<string, unknown> = { h, Fragment: "fragment", t: String, e, grp, limits, sessions: [1], fps: 60, observed: [], since: String, said: String, watts: String, Verdict: "Verdict", KV: "KV", FaExclamationTriangle: "icon", evAgain: "AGAIN" };
    return (JSON.stringify(new Function(...Object.keys(env), cards)(...Object.values(env))).match(/"AGAIN"/g) ?? []).length;
  };
  const limits = { head: "", why: null, rows: [], control: null };
  for (const grp of [null, { n: 0 }, { n: 2, n_w: 0 }]) {
    eq([shown({ err: true }, grp, null), shown({ d: {}, stale: true }, grp, limits)], [1, 1]);
    eq([shown({ d: {} }, grp, limits), shown({ d: {} }, grp, null), shown(null, grp, null)], [0, 0, 0], "nothing to try again");
  }
  eq([shown({ d: {}, stale: true }, { n: 2, n_w: 2 }, limits), shown({ err: true }, { n: 2, n_w: 2 }, null)], [1, 0], "the comparisons' card has it (its own error is drawn further down)");
});

const TRIAL_SRC = readFileSync(new URL("../../src/trialui.tsx", import.meta.url), "utf8");
const trialCode = (cardEnd: string, rest: string) => ts.transpileModule([["const listeners = new Set", "// ----- \"Entendido\""], [TRIAL_SRC.includes("const SLOW_MS") ? "const SLOW_MS" : "export function useTrial(", "export type Trial = "], ["export function TrialNotice(", "export const TRIAL_CSS"], ["const ICON = {", cardEnd]]
  .map(([from, to]) => { const i = TRIAL_SRC.indexOf(from), j = TRIAL_SRC.indexOf(to, i); if (i < 0 || j < 0) throw new Error(`the trial's code moved: ${from}`); return TRIAL_SRC.slice(i, j).replaceAll("export function", "function"); })
  .join("\n") + rest, JSX).outputText;
const TRIAL = trialCode("  if (!m || (tr.err", `  return failed ?? "card " + tr.data?.trial;\n}`), TRIAL_WHOLE = trialCode("// ----- screen 20", "");
/** The guided trial's reading as it's written in src/trialui.tsx, with its card when it can't be read and its notices. takes: seconds each one takes; with none, the test answers */
function guided(takes?: number, more: any = {}, whole = false) { // whole: the two places of the card, as they're drawn
  const cells: any[] = [], on = pad(), asked: { appid: number; ok: (word: unknown) => void; no: (e?: unknown) => void }[] = [], strayed: unknown[] = [];
  const timers = new Map<number, [number, () => void, number]>();
  let at = 0, due = true, now = 0, last = 0, run: (() => void)[] = [], tr: any = null, placed: any = {};
  let props: any = { appid: 1, active: true, running: true, whose: "A", onStray: (...x: unknown[]) => strayed.push(x), cameBack: 0, ...more };
  const timer = (f: () => void, ms: number, each = 0) => (timers.set(++last, [now + ms, f, each]), last), off = (i: any) => void timers.delete(i);
  const useState = (x: any) => { const i = at++; if (!(i in cells)) cells[i] = x; return [cells[i], (v: any) => { if (!Object.is(v, cells[i])) cells[i] = v, due = true; }]; };
  const useRef = (x: any) => { const i = at++; return (cells[i] ??= { current: x }); };
  const useEffect = (f: any, deps: unknown[]) => { const i = at++, was = cells[i]; if (was && was.deps.every((x: any, k: number) => Object.is(x, deps[k]))) return; run.push(() => { was?.end?.(); cells[i] = { deps, end: f() }; }); };
  const read = () => (appid: number) => new Promise((ok, no) => {
    asked.push({ appid, ok: (word: any) => ok(whole ? { trial: null, offer: null, store_ok: true, ...word } : { trial: word, offer: null, store_ok: true }), no: (e: unknown = new Error("made up")) => no(e) });
    if (takes) { const x = asked.at(-1)!; timer(() => x.ok(`at ${now / 1000}`), takes * 1000); }
  });
  const acted: string[] = [], told: string[] = [], dialogs: any[] = [];
  const env: Record<string, unknown> = { useState, useRef, useEffect, h, WAIT_MS, Dropdown: "Dropdown", Result: "Result", act: (_: unknown, name: string) => acted.push(name), setTimeout: (f: () => void) => f(), showModal: (x: any) => (dialogs.push(x.props), acted.push("dialog")), PrepareModal: "dialog", IntroModal: "dialog", ConfirmModal: "dialog", perGame: () => perGame<string>({ set: timer, clear: off }), readsOf: () => read, look: null, Another, t: String, num: String, toaster: { toast: (x: any) => told.push(x.body) },
    TR: whole ? TR : { model: (x: any) => x, standing: () => "" }, tt: (x: any) => x?.k ?? "", FaFlask: "icon", FaUndo: "icon", FaCheck: "icon", FaInfoCircle: "icon", Focusable: "Focusable", Fragment: "fragment", FOLDABLE: new Set(), acks: () => ({}), ackKey: String, setAck: () => {}, DialogButton: "DialogButton", FaExclamationTriangle: "icon", setInterval: (f: () => void, ms: number) => timer(f, ms, ms), clearInterval: off };
  const made = new Function(...Object.keys(env), `${whole ? TRIAL_WHOLE : TRIAL}\nreturn { useTrial, TrialCard, TrialNotice, trialEvent };`)(...Object.values(env));
  const draw = () => { tr = made.useTrial(props.appid, props.active, props.running, props.whose, props.onStray, props.cameBack); const card = (place: string) => made.TrialCard({ appid: props.appid, game: "", tr, running: props.running, place }); placed = { top: card("top"), bottom: card("bottom"), notice: whole && made.TrialNotice({ tr, game: "", onOpen: () => {} }) }; on.drawn(whole ? [placed.top, placed.bottom] : placed.top); };
  const settled = async () => { for (let i = 0; i < 12; i++) { while (due) due = false, at = 0, run = [], draw(), run.forEach((f) => f()); await tick(); } };
  return { on, asked, timers, strayed, settled, api: () => tr, at: (place: string) => JSON.stringify(placed[place]), acted, told, dialogs, buttons: (place: string) => { const out: any[] = [], go = (n: any): void => { if (Array.isArray(n)) n.forEach(go); else if (n && typeof n === "object") { if (n.type === "DialogButton" || n.type === "Dropdown") out.push(n.props); go(n.children); } }; go(placed[place]); return out; }, close: () => cells.forEach((x) => x?.end?.()), notice: async (id = 1) => { made.trialEvent(id, { kind: "made up" }); await settled(); },
    goes: async (x: any) => { props = { ...props, ...x }, due = true; await settled(); },
    pass: async (s: number, each = () => {}) => {
      for (const end = now + s * 1000; now < end; each()) {
        now += 1000;
        if (![...timers.values()].some((x) => x[0] <= now)) continue;
        for (const [i, x] of [...timers]) if (x[0] <= now && timers.has(i)) x[2] ? (x[0] += x[2]) : timers.delete(i), x[1]();
        await settled();
      }
    } };
}
const TRIAL_ERR = "|tr.loadErr|" + RETRY;

await test("the guided trial for 300 s with reads that always take 9, 11, 29 or 31 s, played (10 s poll) or not (30 s): one at a time, and what comes is shown", async () => {
  for (const [running, s, asks] of [[true, 9, 31], [true, 11, 16], [true, 29, 11], [true, 31, 8], [false, 9, 11], [false, 11, 11], [false, 29, 11], [false, 31, 6]] as const) {
    const m = guided(s, { running }), seen = new Set<string>(), what = `${running ? 10 : 30} s poll, ${s} s`;
    let errs = 0, most = 0;
    await m.settled();
    await m.pass(300, () => { const x = m.on.screen(); if (x.startsWith("card at")) seen.add(x); if (seen.size && x === TRIAL_ERR) errs++; most = Math.max(most, m.asked.length - seen.size); });
    const every = Math.ceil(s / (running ? 10 : 30)) * (running ? 10 : 30), came = Array.from({ length: asks }, (_, i) => i * every + s).filter((x) => x <= 300).length;
    eq([m.asked.length, seen.size, errs, most], [asks, came, 0, 1], what);
  }
});

await test("the guided trial with no answer: asked for once, said after 15 s, or 60 with a card on screen; tried again once at a time with the pad on it, and a slow answer is shown", async () => {
  const m = guided();
  await m.settled(), await m.pass(14), eq([m.on.screen(), m.asked.length], ["card undefined", 1]);
  await m.pass(1), m.on.down(), eq([m.on.screen(), m.on.button()], [TRIAL_ERR, RETRY]);
  await m.pass(285), await m.goes({ active: false }), await m.goes({ active: true }), eq([m.on.button(), m.asked.length], [RETRY, 1], "nor as the menu's opened again");
  m.on.press(), m.on.press(), await m.settled(), eq([m.on.button(), m.asked.length], [AGAIN, 2]);
  m.asked[0].ok("old"), await m.settled(), eq(m.on.button(), AGAIN, "the old one's dropped");
  await m.pass(15), eq([m.on.button(), m.asked.length], [RETRY, 2], "nor this one");
  m.on.press(), await m.settled(), m.asked[2].no(), await m.settled(), eq([m.on.button(), m.asked.length], [RETRY, 3], "it fails");
  await m.pass(10), eq(m.asked.length, 4, "the poll goes on after a failure");
  m.asked[3].ok("now"), await m.settled(), eq(m.on.screen(), "card now");
  await m.pass(5), eq(m.asked.length, 5), await m.pass(59), eq([m.on.screen(), m.asked.length], ["card now", 5], "the last one stays");
  await m.pass(1), eq([m.on.screen(), m.api().data.trial], [TRIAL_ERR, "now"]);
  m.asked[4].ok("slow"), await m.settled(), eq([m.on.screen(), m.asked.length], ["card slow", 5], "slow, and nobody asked for another");
  eq(unheard, []);
});

await test("a notice, or something done with the trial, goes before what was being read: it's asked for at once, and what's from before is dropped, also with the menu closed", async () => {
  for (const how of ["notice", "reload"] as const) {
    const m = guided(), does = async () => { how === "notice" ? await m.notice() : m.api().reload(); await m.settled(); };
    await m.settled(), m.asked[0].ok("first"), await m.settled(), await m.pass(10);
    await does(), eq(m.asked.length, 3, `${how}: at once, though one's on its way`);
    await m.pass(14), eq(m.asked.length, 3, `${how}: and the poll waits for it`);
    m.asked[1].ok("before"), await m.settled(), eq(m.on.screen(), "card first", `${how}: from before it`);
    await does(), m.asked[2].no(), await m.settled(), eq(m.on.screen(), "card first", `${how}: nor a failure of before`);
    m.asked[3].ok("after"), await m.settled(), eq([m.on.screen(), m.asked.length], ["card after", 4], how);
  }
  const m = guided();
  await m.settled(), m.asked[0].ok("first"), await m.settled(), await m.pass(10), await m.goes({ active: false });
  await m.notice(2), await m.goes({ active: true }), eq(m.asked.length, 2, "another game's notice: nothing for this one");
  await m.goes({ active: false }), await m.notice(), eq(m.asked.length, 2, "closed: nothing's asked for");
  await m.goes({ active: true }), eq(m.asked.length, 3, "and as it's opened, it is");
  m.asked[1].ok("before"), await m.settled(), eq([m.on.screen(), m.api().old], ["card first", true]);
  m.asked[2].ok("after"), await m.settled(), eq(m.on.screen(), "card after");
});

await test("the guided trial of another game, another owner, a game that's started, read again as it was another's, or the panel closed: only the newest one of what's on screen counts", async () => {
  const m = guided(), old = m.api;
  await m.settled();
  const { reload } = old(); // a dialog of the first game's
  await m.pass(10), await m.goes({ appid: 2, whose: "B" }), eq(m.asked.map((x) => x.appid), [1, 2]);
  await m.pass(10), eq(m.on.screen(), "card undefined", "each one's own time");
  reload(), await m.settled(), eq(m.asked.at(-1)!.appid, 1);
  m.asked[0].ok("A"), m.asked[2].no(), await m.settled(), eq(m.on.screen(), "card undefined", "nothing of the first one's");
  m.asked[1].ok("B"), await m.settled(), eq(m.on.screen(), "card B", "and that dialog doesn't take this one's away");
  await m.goes({ appid: 1, whose: "A" }), eq([m.on.screen(), m.asked.length], ["card undefined", 4], "back: asked for anew");
  await m.goes({ whose: "C" }), eq(m.asked.length, 5, "the same id, another game");
  m.asked[3].ok("A again"), await m.settled(), eq(m.on.screen(), "card undefined");
  await m.goes({ cameBack: 1 }), await m.goes({ running: false }), eq(m.asked.length, 7, "read again, and as it's closed or started");
  m.asked[4].ok("before"), m.asked[5].no(new Another()), await m.settled(), eq([m.on.screen(), m.strayed], ["card undefined", []]);
  m.asked[6].no(new Another()), await m.settled(), eq(m.strayed, [[1, "C"]], "the newest one says it's another's");
  await m.pass(30), eq(m.asked.length, 8);
  m.close(), eq(m.timers.size, 0, "closed: no time's left");
  await m.notice(), m.asked[7].no(new Another()), await m.settled();
  eq([m.asked.length, m.strayed.length, m.on.screen(), m.timers.size], [8, 1, "card undefined", 0]);
  eq(unheard, []);
});

await test("the guided trial can't be read, or takes too long, with something offered before: it's said once, at the top, and nothing's offered below till it's read again", async () => {
  const offers = { manual: [{ ok: true, mode: "manual" }, "tr.continue"], steam: [{ ok: true, mode: "manual", note: "profile_not_ours" }, "tr.continue"], auto: [{ ok: true, mode: "auto" }, "tr.entry.btn"] } as const;
  for (const [mode, [offer, start]] of Object.entries(offers)) for (const how of ["fails", "late"] as const) for (const then of ["offered", "no longer", "under way"] as const) {
    const m = guided(undefined, { running: false }, true), what = `${mode}, ${how}, ${then}`;
    await m.settled();
    if (how === "late") await m.pass(15), eq([m.on.screen().includes("tr.loadErr"), m.at("bottom")], [true, "null"], `${what}: nor the first time`);
    m.asked[0].ok({ offer }), await m.settled();
    eq([m.at("top"), m.at("bottom").includes(start)], ["null", true], `${what}: offered below`);
    await m.pass(how === "late" ? 15 : 30); // (the poll)
    if (how === "late") await m.pass(59), eq([m.at("top"), m.at("bottom").includes(start)], ["null", true], `${what}: in time`), await m.pass(1);
    else m.asked[1].no(), await m.settled();
    eq([m.at("top").includes("tr.loadErr"), m.at("top").includes(RETRY), m.at("bottom"), m.on.screen().split("tr.loadErr").length], [true, true, "null", 2], `${what}: only the error`);
    m.on.down(), eq(m.on.button(), RETRY, what), m.on.press(), await m.settled();
    eq([m.on.button(), m.at("bottom")], [AGAIN, "null"], `${what}: nor while it's tried again`);
    m.asked.at(-1)!.ok(then === "offered" ? { offer } : then === "no longer" ? { offer: { ok: false, why: "running" } } : { offer, trial: { id: "x", state: "ready_1", limit_a: 15 } }), await m.settled();
    eq([m.on.screen().includes("tr.loadErr"), m.at("bottom").includes(start), m.at("top") === "null", m.at("bottom") === "null"], [false, then === "offered", then !== "under way", then === "under way"], `${what}: as it's read`);
    if (then === "no longer") eq(m.at("bottom").includes("DialogButton"), false, `${what}: why, and nothing to press`);
  }
});

await test("a notice with the menu closed: nothing of before it is offered, whether its read ends before the menu's opened, after or never; it's read again as it's opened, not till then", async () => {
  const offer = { ok: true, mode: "auto" }, gone = { ok: false, why: "running" };
  for (const had of [false, true]) for (const how of ["ok", "no", "another"] as const) for (const when of ["before", "after", "never"] as const) for (const then of ["gone", "offered", "fails", "nothing"] as const) {
    const m = guided(undefined, { running: false }, true), what = `${had ? "offered" : "first"}, ${how} ${when}, ${then}`;
    await m.settled();
    if (had) m.asked[0].ok({ offer }), await m.settled(), eq(m.at("bottom").includes("tr.entry.btn"), true, what), await m.pass(30);
    const old = m.asked.at(-1)!, n = m.asked.length, ends = async () => { how === "ok" ? old.ok({ offer }) : old.no(how === "no" ? undefined : new Another()); await m.settled(); };
    const none = (x: string) => eq([m.at("top"), m.at("bottom"), m.strayed], ["null", "null", []], `${what}: ${x}`);
    await m.goes({ active: false }), await m.notice(), await m.notice(), eq(m.timers.size, 0, `${what}: nor any time of it left`);
    if (when === "before") await ends();
    await m.pass(60), eq([m.asked.length, m.timers.size], [n, 0], `${what}: closed, nothing's asked for`);
    await m.goes({ active: true }), eq(m.asked.length, n + 1, `${what}: opened, once`), none("still to be read");
    if (when === "after") await ends(), none("nor as the old one ends");
    if (then === "nothing") await m.pass(15);
    else then === "fails" ? m.asked[n].no() : m.asked[n].ok({ offer: then === "gone" ? gone : offer }), await m.settled();
    const bad = then === "fails" || then === "nothing";
    eq([m.at("top").includes("tr.loadErr"), m.at("bottom").includes("tr.entry.btn"), m.at("bottom") === "null"], [bad, then === "offered", bad], what);
    if (!bad) continue;
    m.on.down(), m.on.press(), await m.settled(), eq([m.on.button(), m.asked.length], [AGAIN, n + 2], what);
    m.asked[n + 1].ok({ offer }), await m.settled(), eq([m.at("top"), m.at("bottom").includes("tr.entry.btn")], ["null", true], `${what}: and it's put right`);
  }
  { // it was being tried again as the menu closed, and that one never ends: it can be pressed again
    const m = guided(undefined, { running: false }, true);
    await m.settled(), m.asked[0].no(), await m.settled(), m.on.down(), m.on.press(), await m.settled();
    await m.goes({ active: false }), await m.notice(), await m.goes({ active: true });
    eq([m.asked.length, m.at("bottom"), m.on.screen().includes(AGAIN), m.on.screen().includes(RETRY)], [3, "null", false, true]);
    m.asked[2].no(), await m.settled(), m.on.down(), eq(m.on.button(), RETRY);
    m.on.press(), await m.settled(), eq([m.on.button(), m.asked.length], [AGAIN, 4]);
  }
  { // another game's notice takes nothing away
    const m = guided(undefined, { running: false }, true);
    await m.settled(), m.asked[0].ok({ offer }), await m.settled(), await m.pass(30), await m.goes({ active: false }), await m.notice(2);
    eq(m.at("bottom").includes("tr.entry.btn"), true), m.asked[1].ok({ offer: gone }), await m.settled();
    eq([m.at("bottom").includes("tr.off.title"), m.asked.length], [true, 2], "its own read is still good");
  }
  { // and one of the game it was on before, closed, doesn't touch the one there is
    const m = guided(undefined, { running: false }, true);
    await m.settled(), await m.goes({ appid: 2, whose: "B" }), m.asked[1].ok({ offer }), await m.settled(), await m.goes({ active: false }), await m.notice(1);
    m.asked[0].ok({ offer: gone }), await m.settled(), eq(m.at("bottom").includes("tr.entry.btn"), true);
    await m.goes({ appid: 1, whose: "A" }), eq(m.at("bottom"), "null"), await m.goes({ active: true }), eq([m.asked.at(-1)!.appid, m.at("bottom")], [1, "null"]);
  }
  eq(unheard, []);
});

/** The game's trial with a limit still to be put back */
const trialAt = (state: string, more: any = {}) => ({ id: "x", state, mode: "auto", limit_a: 15, limit_b: 12, original: 15, why: null, session_a: null, session_b: null, result: null, last_restore: null, remind: false, live: null, restore: { result: null, value: 12, refused: 2, auto_stopped: false, why: null }, ...more });

await test("a notice with the menu open, closed and opened again or not: what was offered before isn't any more, till it's read again", async () => {
  const gone = { ok: false, why: "running" };
  for (const [mode, start] of [["auto", "tr.entry.btn"], ["manual", "tr.continue"]]) for (const reopened of [false, true]) for (const pending of [false, true]) for (const then of ["gone", "offered", "fails", "nothing"] as const) {
    const m = guided(undefined, { running: false }, true), offer = { ok: true, mode }, what = `${mode}, ${reopened}, ${pending}, ${then}`;
    await m.settled(), m.asked[0].ok({ offer }), await m.settled();
    if (pending) await m.pass(30);
    const n = m.asked.length, held = m.buttons("bottom")[0].onClick;
    await m.notice(), eq([m.asked.length, m.at("bottom"), m.at("top")], [n + 1, "null", "null"], `${what}: asked for at once, and nothing's offered`);
    held(), eq([m.acted, m.told], [[], ["tr.err"]], `${what}: nor from a button kept from before, and it says so`);
    if (reopened) await m.goes({ active: false }), eq(m.at("bottom"), "null"), await m.goes({ active: true });
    if (pending) m.asked[n - 1].ok({ offer }), await m.settled();
    await m.pass(14), eq([m.asked.length, m.at("bottom"), m.at("top")], [n + 1, "null", "null"], `${what}: nor while it's awaited, nor from an older one`);
    if (then === "nothing") await m.pass(45);
    else then === "fails" ? m.asked[n].no() : m.asked[n].ok({ offer: then === "gone" ? gone : offer }), await m.settled();
    const bad = then === "fails" || then === "nothing";
    eq([m.at("top").includes("tr.loadErr"), m.at("bottom").includes(start), m.at("bottom") === "null"], [bad, then === "offered", bad], what);
    if (!bad) continue;
    m.on.down(), m.on.press(), await m.settled(), m.asked[n + 1].ok({ offer }), await m.settled();
    eq([m.at("top"), m.at("bottom").includes(start), m.api().old], ["null", true, false], `${what}: and it's put right`);
  }
  const m = guided(undefined, { running: false }, true);
  await m.settled(), m.asked[0].ok({ offer: { ok: true, mode: "auto" } }), await m.settled(), await m.notice(2);
  eq([m.asked.length, m.at("bottom").includes("tr.entry.btn")], [1, true], "another game's notice takes nothing away");
  await m.notice(1), await m.goes({ appid: 2, whose: "B" }), m.asked.at(-1)!.ok({ offer: { ok: true, mode: "auto" } }), await m.settled();
  eq([m.api().old, m.at("bottom").includes("tr.entry.btn")], [false, true], "nor does the one before's, of this one");
  eq(unheard, []);
});

await test("a limit still to be put back is said all along, after a notice, with the menu open or closed, and with an error too: only what can be done waits to be read again", async () => {
  for (const [state, title] of [["restore_failed", "tr.fail.title"], ["restore_pending", "tr.back.title"], ["restore_on_launch", "tr.launch.title"]]) for (const closed of [false, true]) {
    const m = guided(undefined, { running: false }, true), what = `${state}, ${closed}`;
    const trial = trialAt(state, state === "restore_pending" ? { restore: { result: null, value: 12, refused: 0, auto_stopped: false, why: "panel" } } : {});
    const said = (x: string) => eq([m.at("top").includes(title), !m.at("notice").includes("tr.fail.title")], [true, state !== "restore_failed"], `${what}: ${x}`);
    const does = () => m.buttons("top").filter((b) => !["tr.ok", "tr.loadErr"].includes(b.key));
    await m.settled(), m.asked[0].ok({ trial }), await m.settled(), said("read");
    const could = does().filter((b) => ["retry", "keep"].includes(b.key));
    eq([could.length, could.some((b) => b.disabled)], [state === "restore_failed" ? 2 : state === "restore_pending" ? 1 : 0, false], what);
    if (closed) await m.goes({ active: false }), await m.notice(), said("closed"), await m.goes({ active: true });
    else await m.notice();
    const waits = async (x: string) => { said(x); const now = does().filter((b) => ["retry", "keep"].includes(b.key)); eq([now.length, now.every((b) => b.disabled)], [could.length, true], `${what}: ${x}`); for (const b of now) await b.onClick(); eq(m.acted, [], `${what}: ${x}`); };
    await waits("still to be read"), await m.pass(15), eq(m.at("top").includes("tr.loadErr"), true), await waits("it isn't");
    eq(m.buttons("top").filter((b) => b.key === "ack").some((b) => b.disabled), false, `${what}: it can still be folded`);
    m.on.down(), eq(m.on.button(), RETRY), m.on.press(), await m.settled(), await waits("tried again");
    m.asked.at(-1)!.no(), await m.settled(), await waits("it fails"), m.on.press(), await m.settled();
    m.asked.at(-1)!.ok({ trial }), await m.settled(), said("read again");
    eq([m.at("top").includes("tr.loadErr"), does().some((b) => b.disabled)], [false, false], what);
    if (could.length) await does().find((b) => b.key === could[0].key)!.onClick(), eq(m.acted.length, 1, `${what}: and it can be done`);
    await m.notice(), m.asked.at(-1)!.ok({ offer: { ok: true, mode: "auto" } }), await m.settled(), eq([m.at("top"), m.at("notice"), m.at("bottom").includes("tr.entry.btn")], ["null", "null", true], `${what}: once it's put back, it isn't said`);
  }
  { // no notice, and the poll's fails: the same
    const m = guided(undefined, { running: false }, true);
    await m.settled(), m.asked[0].ok({ trial: trialAt("restore_failed") }), await m.settled(), await m.pass(30), m.asked[1].no(), await m.settled();
    eq([m.at("top").includes("tr.loadErr"), m.at("top").includes("tr.fail.title"), m.buttons("top").filter((b) => ["retry", "keep"].includes(b.key)).map((b) => !!b.disabled)], [true, true, [true, true]]);
  }
  const m = guided(undefined, { running: false }, true); // the second session's limit is something to do too
  await m.settled(), m.asked[0].ok({ trial: trialAt("ready_2"), offer: { ok: true, mode: "auto", range: [5, 25], step: 1 } }), await m.settled();
  eq(m.buttons("top").filter((b) => "rgOptions" in b).map((b) => !!b.disabled), [false]), await m.notice();
  eq(m.buttons("top").filter((b) => "rgOptions" in b || b.key === "prepare2").map((b) => !!b.disabled), [true, true]);
});

await test("an order from the guided trial's card is given only if what it was drawn from still stands right then: a button, a list or a dialog kept from before a notice, an error or another game gives none, and says so", async () => {
  const offer = { ok: true, mode: "auto", range: [5, 25], step: 1 };
  const kinds: [string, any, string, (m: any) => () => unknown][] = [
    ["list", { trial: trialAt("ready_2"), offer }, "trial_set_limit", (m) => { const f = m.buttons("top").find((b: any) => "rgOptions" in b).onChange; return () => f({ data: 13 }); }],
    ["retry", { trial: trialAt("restore_failed") }, "trial_retry", (m) => m.buttons("top").find((b: any) => b.key === "retry").onClick],
    ["keep", { trial: trialAt("restore_failed") }, "trial_keep", (m) => { m.buttons("top").find((b: any) => b.key === "keep").onClick(); return m.dialogs.pop().onOK; }],
    ["cancel", { trial: trialAt("armed_1") }, "trial_cancel", (m) => { m.buttons("top").find((b: any) => b.key === "cancel").onClick(); return m.dialogs.pop().onOK; }],
    ["start", { offer }, "dialog", (m) => { m.buttons("bottom").find((b: any) => b.key === "start").onClick(); return m.dialogs.pop().onNext; }],
  ];
  for (const [kind, answer, order, take] of kinds) for (const then of ["poll", "notice", "closed", "fails", "late", "other", "same id", "there and back", "gone", "gone, notice"] as const) {
    const m = guided(undefined, { running: false }, true), what = `${kind}, ${then}`;
    await m.settled(), m.asked[0].ok(answer), await m.settled();
    const kept = take(m);
    const gives = async (f: () => unknown, yes: boolean, x: string) => { m.acted.length = m.told.length = 0; await f(); eq([m.acted, m.told], yes ? [[order], []] : [[], ["tr.err"]], `${what}: ${x}`); };
    const read = async () => { m.asked.at(-1)!.ok(answer), await m.settled(); };
    if (then === "poll") { // nothing's changed: the list that's open is still good
      await m.pass(30), await gives(kept, true, "one on its way"), await read(), await gives(kept, true, "read again");
      continue;
    }
    if (then === "gone" || then === "gone, notice") { // the panel's closed with the dialog open: it's still answered, if there's been no notice
      m.close();
      if (then !== "gone") await m.notice(2), await gives(kept, true, "another game's"), await m.notice();
      await gives(kept, then === "gone", "closed");
      continue;
    }
    if (then === "notice") await m.notice();
    if (then === "closed") await m.goes({ active: false }), await gives(kept, true, "just closed"), await m.notice(), await gives(kept, false, "closed"), await m.goes({ active: true });
    if (then === "fails") await m.pass(30), m.asked[1].no(), await m.settled();
    if (then === "late") await m.pass(89), await gives(kept, true, "in time"), await m.pass(1);
    if (then === "other") await m.goes({ appid: 2, whose: "B" });
    if (then === "same id") await m.goes({ whose: "B" });
    if (then === "there and back") await m.goes({ appid: 2, whose: "B" }), await m.goes({ appid: 1, whose: "A" });
    await gives(kept, false, "right then");
    const now = kind === "start" ? [] : m.buttons("top").filter((b: any) => ["retry", "keep", "cancel"].includes(b.key) || "rgOptions" in b);
    for (const b of now) await gives(() => ("rgOptions" in b ? b.onChange({ data: 13 }) : b.onClick()), false, "nor what's drawn, though it's disabled");
    if (then === "fails" || then === "late") m.on.down(), m.on.press(), await m.settled();
    await read(), await gives(kept, false, "nor once it's read again");
    await gives(take(m), true, "a new one is");
  }
  { // in the very moment of the notice, before anything's drawn again
    const m = guided(undefined, { running: false }, true);
    await m.settled(), m.asked[0].ok(kinds[1][1]), await m.settled();
    const f = kinds[1][3](m), p = m.notice();
    f(), eq([m.acted, m.told], [[], ["tr.err"]]), await p;
  }
  eq(unheard, []);
});

await test("with no notice, the poll reads another trial, or the same one elsewhere: an order kept from before isn't given for it; one read the same again still is", async () => {
  const offer = { ok: true, mode: "auto", owner: "steam", graphics: "readable", range: [5, 25], step: 1, current: 15 }, live = { started: true, limit: 15, valid_s: 60, moved: false, cut: null };
  const press = (key: string) => (m: any) => m.buttons("top").find((b: any) => b.key === key).onClick, asks = (key: string) => (m: any) => { press(key)(m)(); return m.dialogs.pop().onOK; };
  const list = (m: any) => { const f = m.buttons("top").find((b: any) => "rgOptions" in b).onChange; return () => f({ data: 13 }); };
  const start = (m: any) => { m.buttons("bottom").find((b: any) => b.key === "start").onClick(); return m.dialogs.pop().onNext; };
  const kinds: [string, any, string, (m: any) => () => unknown][] = [["cancel", trialAt("armed_1"), "trial_cancel", asks("cancel")], ["keep", trialAt("restore_failed"), "trial_keep", asks("keep")],
    ["retry", trialAt("restore_failed"), "trial_retry", press("retry")], ["list", trialAt("ready_2"), "trial_set_limit", list], ["start", null, "dialog", start]];
  /** first read, the ones the poll reads after it, and whether what was drawn from the first is still answered */
  const tried = async (what: string, take: (m: any) => () => unknown, order: string, first: any, then: any[], yes: boolean, again = false) => {
    const m = guided(undefined, { running: false }, true);
    await m.settled(), m.asked[0].ok(first), await m.settled();
    const kept = take(m);
    if (again) await m.goes({ active: false }), await m.goes({ active: true }), m.asked.at(-1)!.ok(first), await m.settled();
    for (const x of then) await m.pass(30), m.asked.at(-1)!.ok(x), await m.settled();
    m.acted.length = m.told.length = 0, await kept();
    eq([m.acted, m.told], yes ? [[order], []] : [[], ["tr.err"]], what);
    if (yes || !then.length) return;
    let now: any = null; // and what's drawn from the last one, if there's the same to do in it, is
    try { now = take(m); } catch { return; }
    if (!now) return; // (by hand, it's prepared with no introduction)
    m.acted.length = m.told.length = 0, await now(), eq([m.acted, m.told], [[order], []], `${what}: drawn again`);
  };
  const same = (x: any) => JSON.parse(JSON.stringify(x));
  for (const [kind, trial, order, take] of kinds) {
    const x = { trial, offer }, t = (more: any, o: any = offer) => ({ trial: { ...trial, ...more }, offer: o });
    await tried(`${kind}: the same`, take, order, x, [same(x), same(x)], true);
    await tried(`${kind}: the menu closed and opened, the same`, take, order, x, [same(x)], true, true);
    if (!trial) {
      await tried("start: a trial appears", take, order, x, [{ trial: trialAt("armed_1"), offer }], false);
      await tried("start: one appears and goes", take, order, x, [{ trial: trialAt("armed_1"), offer }, x], false);
      for (const o of [{ ok: false, why: "range" }, { ...offer, mode: "manual", owner: "panel" }, { ...offer, range: [5, 20] }, { ...offer, current: 12 }, { ...offer, graphics: "opaque" }]) await tried(`start: ${JSON.stringify(o)}`, take, order, x, [{ trial: null, offer: o }], false);
      continue;
    }
    await tried(`${kind}: another trial`, take, order, x, [t({ id: "second" })], false);
    await tried(`${kind}: another one and back`, take, order, x, [t({ id: "second" }), x], false);
    await tried(`${kind}: it's gone`, take, order, x, [{ trial: null, offer }], false);
    await tried(`${kind}: it's gone and back`, take, order, x, [{ trial: null, offer }, x], false);
    for (const state of ["armed_2", "restore_pending", "cancelled"]) await tried(`${kind}: ${state}`, take, order, x, [t({ state })], false);
    await tried(`${kind}: another limit`, take, order, x, [t({ limit_b: 11 })], false);
    await tried(`${kind}: another one to put back`, take, order, x, [t({ original: 17 })], false);
    await tried(`${kind}: only what's told`, take, order, x, [t({ scene: "made up", session_a: { min: 9 }, restore: { ...trial.restore, refused: 3 } })], true);
    await tried(`${kind}: another range`, take, order, x, [t({}, { ...offer, range: [5, 13] })], kind !== "list");
  }
  const active = trialAt("active_2", { live }); // being played: its progress doesn't take the question away; what it would put back does
  await tried("played on", asks("cancel"), "trial_cancel", { trial: active, offer }, [{ trial: { ...active, live: { ...live, valid_s: 300 } }, offer: { ok: false, why: "other" } }], true);
  await tried("the limit's been moved", asks("cancel"), "trial_cancel", { trial: active, offer }, [{ trial: { ...active, live: { ...live, moved: true } }, offer }], false);
  const m = guided(undefined, { running: false }, true); // closed with the question open, and nothing's changed
  await m.settled(), m.asked[0].ok({ trial: trialAt("armed_1"), offer }), await m.settled();
  const kept = asks("cancel")(m);
  m.close(), m.acted.length = 0, await kept(), eq([m.acted, m.told], [["trial_cancel"], []]);
  eq(unheard, []);
});

// What a research would send, asked for from the game's card and shown in a dialog once it comes: the card and what opens it are src/researchui.tsx's, and how the panel puts it
// on screen and leaves a game, src/index.tsx's. The answers are made up, and let go by hand
const UI = readFileSync(new URL("../../src/researchui.tsx", import.meta.url), "utf8");
const cut = (text: string, from: string, to: string) => {
  const i = text.indexOf(from), j = text.indexOf(to, i);
  if (i < 0 || j < 0 || text.indexOf(from, i + 1) >= 0) throw new Error(`not found, or twice: ${from}`);
  return text.slice(i, j);
};
const CARD = ts.transpileModule([
  cut(UI, "async function openPreview(", "// ----- Advanced settings").replace("export function", "function"), "function Panel(info, appid) {", cut(INDEX, "  const currentAppId = ", "\n"),
  cut(INDEX, "  useEffect(dropFpsDraft, [appid]);", "  // Only the newest read shows"), cut(INDEX, "  const qamVisible = ", "  // the controlled trial (block U2.3)"), "forget = forgetGame;",
  "return (", cut(INDEX, "        <ResearchCard key=", "      )}\n\n      {tab === \"perfil\" && info.can_capture"), ");}",
].join("\n"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h" } }).outputText;

/** open: whether the menu's told as open as it's first drawn */
function research(open = true) {
  const at = { steam: 1 as number | null, whose: "A", open }, drawn = { current: 1 as number | null }, shownWhose = { current: "A" as string | undefined };
  const opened: unknown[] = [], loaded: number[] = [], asked: { ok: (r: unknown) => void; no: () => void }[] = [], cells: any[] = [];
  let n = 0, ran: (() => void)[] = [];
  const env: Record<string, unknown> = {
    forget: null, useQuickAccessVisible: () => at.open, steamAppId: () => at.steam, appidRef: drawn, shownWhose, tries: { game: () => {} }, pdcSeq: { current: 0 }, reload: (id: number) => loaded.push(id),
    useRef: (v: unknown) => (cells[n++] ??= { current: v }), useState: (v: unknown) => [v, () => {}], dropFpsDraft: () => {},
    useEffect: (f: () => any, on: unknown[]) => { const k = n++, was = cells[k]; if (!was || on.some((x, i) => x !== was.on[i])) { const me: any = (cells[k] = { on }); ran.push(() => { was?.off?.(), (me.off = f()); }); } }, useResearchChanges: () => {}, useNow: () => 0, RS: { gameCard: () => ({}), ticks: () => false }, outcomes: new Map(),
    Another, readsOf, look: (id: number, whose: string, name: string) => new Promise((ok, no) => asked.push({ ok: (r) => ok(r ?? { done: true, out: { ok: true, of: [id, whose, name] } }), no: () => no(new Error("made up")) })),
    CardView: "card", PreviewModal: "preview", showModal: (x: any) => opened.push(x.props.appid), appName: (a: number) => `Game ${a}`, deviceName: () => "made up",
    h: (type: any, props: any): any => (typeof type === "function" ? type(props) : { type, props }),
  };
  for (const m of CARD.matchAll(/\bset[A-Z]\w*/g)) env[m[0]] ??= () => {};
  const made = new Function(...Object.keys(env), `${CARD}\nreturn { draw: (i, a) => Panel(i, a), forget: () => forget() };`)(...Object.values(env));
  let card: any;
  const draw = () => { n = 0; card = made.draw({ whose: shownWhose.current }, drawn.current), ran.splice(0).forEach((f) => f()); };
  draw();
  return {
    at, drawn, opened, loaded, asked,
    press: () => { void card.props.on("preview"); },
    /** The menu's told as open or closed, and the panel's drawn: it stays there, closed too */
    menu: (x: boolean) => { at.open = x, draw(); },
    redraw: () => draw(),
    /** The panel goes for good */
    gone: () => cells.forEach((x) => x?.off?.()),
    /** The panel goes to that game, as it does: its data come, and it's drawn */
    to: (id: number, whose: string) => { at.steam = drawn.current = id, made.forget(), (shownWhose.current = whose), draw(); },
  };
}
type Research = ReturnType<typeof research>;
const ENDS: [string, (r: Research) => void][] = [["it comes", (r) => r.asked[0].ok(undefined)], ["it can't be put together", (r) => r.asked[0].ok({ done: true, out: { ok: false } })], ["it fails", (r) => r.asked[0].no()]];

await test("what a research would send is shown once it comes, with its game still there", async () => {
  for (const [how, end] of ENDS) for (const [what, then] of [["still there", () => {}], ["closed, and the panel still on it", (r) => (r.at.steam = null)]] as [string, (r: Research) => void][]) {
    const r = research();
    r.press(), then(r), await settle(), eq(r.opened, []), end(r), await settle(), eq(r.opened, [1], `${how}, ${what}`);
  }
});

await test("what a research would send that comes late isn't shown over another game, nor over the list, nor on another visit", async () => {
  for (const [how, end] of ENDS) for (const [what, then] of [
    ["another game on the panel", (r) => r.to(2, "B")], ["another one that the panel hasn't noticed yet", (r) => (r.at.steam = 2)], ["another one under the same id", (r) => r.to(1, "B")],
    ["another one, and back", (r) => (r.to(2, "B"), r.to(1, "A"))], ["the list", (r) => (r.at.steam = r.drawn.current = null)],
  ] as [string, (r: Research) => void][]) {
    const r = research();
    r.press(), await settle(), then(r), end(r), await settle(), eq(r.opened, [], `${how}, ${what}`);
  }
  const r = research(); // and the one it's on now has its own
  r.press(), r.to(2, "B"), r.press(), r.asked[1].ok(undefined), await settle(), r.asked[0].ok(undefined), await settle(), eq(r.opened, [2]);
});

await test("what a research would send turns out to be another game's: nothing's shown, and it's loaded again", async () => {
  const r = research();
  r.press(), r.asked[0].ok({ done: false }), await settle(), eq([r.opened, r.loaded], [[], [1]]);
});

await test("what a research would send that comes once the menu's been closed, or the panel's gone, isn't shown, though it's been opened again by then", async () => {
  for (const [how, end] of ENDS) for (const [what, then] of [
    ["closed", (r) => r.menu(false)], ["closed and opened again", (r) => (r.menu(false), r.menu(true))], ["closed and opened again twice", (r) => (r.menu(false), r.menu(true), r.menu(false), r.menu(true))],
    ["gone", (r) => r.gone()], ["closed, and gone", (r) => (r.menu(false), r.gone())],
  ] as [string, (r: Research) => void][]) {
    const r = research();
    r.press(), await settle(), then(r), end(r), await settle(), eq(r.opened, [], `${how}, ${what}`);
  }
  const told = research(false); // gone, with the menu never told as open
  told.press(), told.gone(), told.asked[0].ok(undefined), await settle(), eq(told.opened, []);
});

await test("what a research would send, asked for again once the menu's open again: that one's shown, once, whichever comes first", async () => {
  for (const [how, end] of ENDS) for (const last of [0, 1]) {
    const r = research(), old = () => end(r), now = () => r.asked[1].ok(undefined);
    r.press(), r.menu(false), r.menu(true), r.press();
    for (const f of last ? [old, now] : [now, old]) f(), await settle();
    eq(r.opened, [1], `${how}, ${last ? "the old one first" : "the new one first"}`);
  }
});

await test("what a research would send, with the menu open and not told so, or told late, or the panel only drawn again: it's shown", async () => {
  for (const [how, end] of ENDS) {
    const never = research(false); // it's being pressed: it's open, whatever's told
    never.press(), never.redraw(), end(never), await settle(), eq(never.opened, [1], `${how}, never told as open`);
    const late = research(false);
    late.press(), late.menu(true), end(late), await settle(), eq(late.opened, [1], `${how}, told as it's waited for`);
    const back = research(); // told as closed, and not as open again
    back.menu(false), back.press(), end(back), await settle(), eq(back.opened, [1], `${how}, told as closed and no more`);
    const drawn = research();
    drawn.press(), drawn.redraw(), end(drawn), await settle(), eq(drawn.opened, [1], `${how}, drawn again`);
  }
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
