// The optimal table's extras (what's left alone, and "Learn this game"), as the panel has them: the code (src/index.tsx) is run as it's written
// there, compiled on the spot (as in restore.test.ts), with made-up answers let go one by one, in any order. Nothing's learned nor saved.
// Run: node --experimental-strip-types tests/frontend/optimal.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { Another, readsOf } from "../../src/looks.ts";
import { ordersOn } from "../../src/orders.ts";

const ts = createRequire(realpathSync(new URL("../../node_modules/@decky/rollup/package.json", import.meta.url)))("typescript");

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
const settle = async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0)); };

const index = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
const [FROM, TO] = ["function OptimalExtras(props: {", "type ListItem = {"];
if (index.split(FROM).length !== 2 || index.split(TO).length !== 2) throw new Error("the panel's code moved");
const JS = ts.transpileModule(index.slice(index.indexOf(FROM), index.indexOf(TO)),
  { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" } }).outputText;

const table = (word: string, unknown = 1) => ({ ok: true, rows: [], unknown: Array(unknown).fill("x"), untouched: [{ label: word, group: "taste" }] });
const learning = (left: number) => ({ active: true, possible: true, steps: [{ word: "Low", state: "running" }], step: 0, phase: "loading", left });
const idle = { active: false, possible: true, result: null }, ended = { active: false, possible: true, result: "learned" };
type Ask = { name: string; appid: number; preset?: string; ok: (x: unknown) => void; no: () => void; other: () => void };

/** The extras of game 1 at Quality */
function extras() {
  const cells: any[] = [], asked: Ask[] = [], strays: unknown[] = [], tables: [number, string, string | null][] = [], counts: number[] = [], timers = new Map<number, () => void>();
  const learned = new Set<(a: number) => void>(), research = new Set<(a: number) => void>();
  let props: any, i = 0, dirty = false, effects: (() => void)[] = [], tree: any, ids = 0;
  const wait = (name: string, appid: number, preset?: string) => new Promise((ok, no) => asked.push({ name, appid, preset,
    ok: (out) => ok({ done: true, out }), no: () => no(new Error("no answer")), other: () => ok({ done: false, why: "changed" }) }));
  const env: Record<string, unknown> = {
    Another, readsOf, ordersOn, Fold: "fold", Notice: "notice", DialogButton: "button", Fragment: "fragment", learnedListeners: learned, researchListeners: research,
    t: (k: string, v?: any) => (v?.s !== undefined ? `${k} ${v.s}` : k), tx: (x: string) => x, sayRefused: () => {}, toaster: { toast: () => {} },
    h: (type: unknown, p: any, ...children: unknown[]) => ({ type, props: p ?? {}, children }),
    look: (id: number, _whose: string, name: string, [preset]: string[]) => wait(name, id, preset), order: (id: number, _whose: string, name: string) => wait(name, id),
    setInterval: (f: () => void) => (timers.set(++ids, f), ids), clearInterval: (n: number) => timers.delete(n),
    // React's, as much of it as this uses
    useState: (v: any) => { const n = i++; if (!(n in cells)) cells[n] = v; return [cells[n], (x: any) => { x = typeof x === "function" ? x(cells[n]) : x; if (x !== cells[n]) { cells[n] = x; dirty = true; } }]; },
    useRef: (v: any) => { const n = i++; return (cells[n] ??= { current: v }); },
    useEffect: (f: () => any, on: unknown[]) => { const n = i++, c = (cells[n] ??= {}); if (!c.on || on.some((x, k) => x !== c.on[k])) { c.on = on; effects.push(() => { c.off?.(); c.off = f(); if (typeof c.off !== "function") c.off = undefined; }); } },
  };
  const Extras = new Function(...Object.keys(env), `${JS}\nreturn OptimalExtras;`)(...Object.values(env));
  const list = (n: any): any[] => (Array.isArray(n) ? n.flatMap(list) : n && typeof n === "object" ? [n, ...list(n.children)] : typeof n === "string" ? [n] : []);
  const words = () => list(tree).filter((x) => typeof x === "string") as string[];
  const shows = () => { const f = list(tree).find((n) => n.type === "fold"); return f ? (list(f.children).filter((x) => typeof x === "string").find((x) => /^[A-Z]/.test(x)) ?? null) : null; };
  /** What's said of the learning: how long's left, or what's offered */
  const learn = () => words().find((x) => x.startsWith("learn.phase.loading "))?.slice(20) ?? (words().includes("learn.button") ? "offered" : null);
  const draw = () => {
    do {
      dirty = false, i = 0;
      tree = Extras(props);
      tables.push([props.appid, props.preset, shows()]); // each thing drawn, also before the effects
      effects.splice(0).forEach((f) => f());
    } while (dirty);
  };
  const at = (p: object) => { props = { ...props, ...p }; draw(); };
  at({ appid: 1, whose: "A", preset: "calidad", rev: "1", running: false, open: null, setOpen: () => {}, onDone: () => {}, onStray: (...a: unknown[]) => strays.push(a), onUnknown: (n: number) => counts.push(n) });
  const of = (name: string) => asked.filter((a) => a.name === name);
  return {
    at, shows, learn, tables, counts, strays, timers: () => timers.size,
    optimal: () => of("get_optimal"), status: () => of("presets_status"), orders: () => asked.filter((a) => a.name.startsWith("learn_") || a.name === "presets_cancel"),
    done: async (f: () => void) => { f(); await settle(); if (dirty) draw(); }, poll: () => timers.forEach((f) => f()),
    event: (kind: "learned" | "research") => (kind === "learned" ? learned : research).forEach((f) => f(props.appid)),
    press: (word: string) => void list(tree).find((n) => n.type === "button" && list(n.children).includes(word)).props.onClick(),
  };
}

await test("one load: the table and the learning's state are shown, and how many it doesn't know is told", async () => {
  const e = extras();
  await e.done(() => e.optimal()[0].ok(table("Quality")));
  await e.done(() => e.status()[0].ok(idle));
  eq([e.shows(), e.learn(), e.counts, e.strays], ["Quality", "offered", [1], []]);
});

await test("loaded again for the same game and priority: the older answer, come last, doesn't replace the newest; nor is it shown before", async () => {
  for (const why of ["rev", "learned", "research"] as const) for (const early of [true, false]) {
    const e = extras();
    if (why === "rev") e.at({ rev: "2" }); else e.event(why);
    const old = () => e.done(() => (e.optimal()[0].ok(table("Old", 5)), e.status()[0].ok(learning(9))));
    if (early) await old(), eq([e.shows(), e.learn(), e.counts], [null, null, []], `${why}: before the newest`);
    await e.done(() => (e.optimal()[1].ok(table("New", 2)), e.status()[1].ok(idle)));
    if (!early) await old();
    eq([e.shows(), e.learn(), e.counts], ["New", "offered", [2]], `${why} ${early}`);
  }
});

await test("loaded again with a table on screen: it stays till the newest comes, so the focus isn't lost", async () => {
  const e = extras();
  await e.done(() => (e.optimal()[0].ok(table("Before")), e.status()[0].ok(idle)));
  e.at({ rev: "2" });
  eq([e.shows(), e.learn()], ["Before", "offered"]);
  await e.done(() => e.optimal()[1].ok(table("After")));
  eq(e.shows(), "After");
});

await test("another priority: the table on screen isn't drawn once under it; how the learning's going, that's the game's, stays", async () => {
  const e = extras();
  await e.done(() => (e.optimal()[0].ok(table("Quality")), e.status()[0].ok(learning(9))));
  e.tables.length = 0;
  e.at({ preset: "bateria" });
  eq([[...new Set(e.tables.map((x) => x[2]))], e.learn()], [[null], "9"]);
  await e.done(() => e.optimal()[1].ok(table("Battery")));
  eq([e.shows(), e.learn()], ["Battery", "9"]);
});

await test("to another priority and back: the first visit's table is never shown, before or after the newest", async () => {
  for (const order of [[0, 1, 2], [1, 0, 2], [0, 2, 1], [2, 0, 1], [2, 1, 0], [1, 2, 0]]) {
    const e = extras();
    e.at({ preset: "bateria" });
    e.at({ preset: "calidad" });
    for (const n of order) {
      await e.done(() => e.optimal()[n].ok(table(["First", "Battery", "Back"][n])));
      eq(e.shows(), order.indexOf(2) <= order.indexOf(n) ? "Back" : null, `${order}: ${n}`);
    }
  }
});

await test("a table that was on screen, to another priority and back: it's not shown again as if it were today's", async () => {
  const e = extras();
  await e.done(() => e.optimal()[0].ok(table("First")));
  e.at({ preset: "bateria" });
  e.at({ preset: "calidad" });
  eq(e.shows(), null);
  await e.done(() => e.optimal()[2].ok(table("Back")));
  eq(e.shows(), "Back");
});

await test("to another game and back: neither its table nor its learning's state, before or after the newest", async () => {
  for (const seen of [true, false]) for (const early of [true, false]) {
    const e = extras(), first = () => e.done(() => (e.optimal()[0].ok(table("First")), e.status()[0].ok(learning(9))));
    if (seen) await first();
    e.at({ appid: 2 });
    eq([e.shows(), e.learn()], [null, null], "nothing of 1 under 2");
    e.at({ appid: 1 });
    if (!seen && early) await first();
    eq([e.shows(), e.learn(), e.timers()], [null, null, 0], `${seen} ${early}`);
    await e.done(() => (e.optimal()[2].ok(table("Back")), e.status()[2].ok(idle)));
    if (!seen && !early) await first();
    await e.done(() => (e.optimal()[1].ok(table("Two")), e.status()[1].ok(learning(5))));
    eq([e.shows(), e.learn()], ["Back", "offered"], `${seen} ${early}`);
  }
});

await test("the learning, looked at every so often: each answer that comes in turn is shown, though the next look has been asked for", async () => {
  const e = extras();
  await e.done(() => e.status()[0].ok(learning(9)));
  e.poll(), e.poll(), e.poll(); // slower to answer than it's asked
  await e.done(() => e.status()[1].ok(learning(8)));
  eq(e.learn(), "8");
  await e.done(() => e.status()[3].ok(learning(6)));
  await e.done(() => e.status()[2].ok(learning(7)));
  eq(e.learn(), "6", "the one before, late");
  e.poll();
  await e.done(() => e.status()[4].no());
  eq([e.learn(), e.timers()], ["6", 1], "one that fails takes nothing away");
});

await test("it ended, or it was stopped: a look from before doesn't bring the learning back", async () => {
  for (const early of [true, false]) for (const how of ["learned", "stop"] as const) {
    const e = extras();
    await e.done(() => (e.optimal()[0].ok(table("Quality")), e.status()[0].ok(learning(9))));
    e.poll(); // 1
    if (how === "learned") e.event("learned");
    else e.press("learn.cancel"), await settle(), await e.done(() => e.orders()[0].ok(true)); // 2, either way
    eq(e.status().length, 3, how);
    if (early) await e.done(() => e.status()[1].ok(learning(1))), eq(e.learn(), "9", `${how}: the one before the newest`);
    await e.done(() => e.status()[2].ok(ended));
    if (!early) await e.done(() => e.status()[1].ok(learning(1)));
    eq([e.learn(), e.timers()], ["offered", 0], `${how} ${early}`);
  }
});

await test("it's started: what's asked then counts, not what was asked before; and not for another game", async () => {
  const e = extras();
  await e.done(() => (e.optimal()[0].ok(table("Quality")), e.status()[0].ok(idle)));
  e.at({ rev: "2" }); // status 1
  e.press("learn.button");
  await settle();
  await e.done(() => e.orders()[0].ok({ ok: true })); // status 2
  await e.done(() => e.status()[2].ok(learning(9)));
  await e.done(() => e.status()[1].ok(idle));
  eq(e.learn(), "9");
  const f = extras();
  await f.done(() => (f.optimal()[0].ok(table("Quality")), f.status()[0].ok(idle)));
  f.press("learn.button");
  await settle();
  await f.done(() => f.orders()[0].ok({ ok: true }));
  await f.done(() => f.status()[1].no());
  eq(f.learn(), "offered", "the look after it fails: what was there stays");
  const o = extras();
  await o.done(() => (o.optimal()[0].ok(table("Quality")), o.status()[0].ok(idle)));
  o.press("learn.button");
  await settle();
  o.at({ appid: 2 });
  await o.done(() => o.orders()[0].ok({ ok: true }));
  for (const s of o.status()) if (s.appid === 1) await o.done(() => s.ok(learning(9)));
  eq(o.learn(), null, "1's learning isn't told under 2");
});

await test("the newest one fails: nothing's shown, nor the older one in its place; of another game's by now, it's loaded again, once and only by the newest", async () => {
  const e = extras();
  e.at({ rev: "2" });
  await e.done(() => (e.optimal()[1].no(), e.status()[1].no()));
  await e.done(() => (e.optimal()[0].ok(table("Old")), e.status()[0].ok(learning(9))));
  eq([e.shows(), e.learn(), e.strays], [null, null, []]);
  const o = extras();
  o.at({ rev: "2" });
  await o.done(() => (o.optimal()[0].other(), o.status()[0].other()));
  eq(o.strays, [], "the older one's");
  await o.done(() => o.optimal()[1].other());
  eq([o.shows(), o.strays], [null, [[1, "A"]]]);
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
