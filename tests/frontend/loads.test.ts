// Content.reload's load path (src/loads.ts, used as is by src/index.tsx): answers resolved in reverse order never
// bring back an older state. Run: node --experimental-strip-types tests/frontend/loads.test.ts (CI: frontend job).
import { readFileSync } from "node:fs";
import { loadGame, perGame } from "../../src/loads.ts";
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
  ok(/const reload = \(id: number, fresh = false\) =>\s*loadGame\(loads,/.test(index), "Content.reload is loadGame");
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

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
