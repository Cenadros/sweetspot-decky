// The settings editor, as the panel has it: its code (src/index.tsx) is run as it's written there, compiled on the spot (as in
// restore.test.ts), with made-up settings and orders whose answers are let go one by one. Nothing's saved anywhere.
// Run: node --experimental-strip-types tests/frontend/editor.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { Another, readsOf } from "../../src/looks.ts";
import { ordersOn, Refused } from "../../src/orders.ts";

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
const [FROM, TO] = ["const same = (a: any, b: any) =>", "// ------------------------------------------------------------- UI pieces"];
if (index.split(FROM).length !== 2 || index.split(TO).length !== 2) throw new Error("the panel's code moved");
const JS = ts.transpileModule(index.slice(index.indexOf(FROM), index.indexOf(TO)),
  { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" } }).outputText;

type Held = { name: string; preset: string; args: unknown[]; go: () => void; fail: () => void };
/** The editor open on a game, at Quality. What it asks waits till the test lets it go; a read answers with what there was when it was asked. */
function editor() {
  const kept: Record<string, Record<string, string>> = { calidad: { shadows: "high" }, bateria: { shadows: "low" } }; // made up
  const cells: any[] = [], asked: Held[] = [], strays: unknown[] = [], shown: string[][] = [], unsaid: unknown[] = [];
  let props: any, i = 0, dirty = false, effects: (() => void)[] = [], tree: any, opens = "A", changes = 0;
  const toasts: string[] = [];
  const wait = (name: string, preset: string, args: unknown[], out: unknown) =>
    new Promise((ok, no) => asked.push({ name, preset, args, go: () => ok(out), fail: () => no(new Error("no answer")) }));
  const env: Record<string, unknown> = {
    Another, readsOf, ordersOn, Refused, Spinner: "spinner", Dropdown: "dropdown", DialogButton: "button", Fragment: "fragment",
    PRESET_LABEL: { calidad: "Quality", bateria: "Battery" }, t: (k: string) => k, tx: (x: string) => x, toaster: { toast: (x: any) => toasts.push(x.body) },
    sayRefused: (o: any) => unsaid.push(o.refused().why),
    h: (type: unknown, p: any, ...children: unknown[]) => ({ type, props: p ?? {}, children }),
    look: (_id: number, whose: string, name: string, [preset]: string[]) => wait(name, preset, [],
      whose !== opens ? { done: false } : { done: true, out: Object.entries(kept[preset]).map(([key, value]) => ({ key, label: key, value, changed: true, options: ["low", "high", "ultra"].map((v) => ({ value: v, text: v })) })) }),
    order: (_id: number, whose: string, name: string, [preset, ...args]: any[]) => {
      const mine = whose === opens;
      if (mine && name === "set_override") kept[preset] = { ...kept[preset], [args[0]]: args[1] };
      return wait(name, preset, args, mine ? { done: true, out: { ok: true } } : { done: false, why: "changed" });
    },
    // React's, as much of it as the editor uses
    useState: (v: any) => { const n = i++; if (!(n in cells)) cells[n] = v; return [cells[n], (x: any) => { x = typeof x === "function" ? x(cells[n]) : x; if (x !== cells[n]) { cells[n] = x; dirty = true; } }]; },
    useRef: (v: any) => { const n = i++; return (cells[n] ??= { current: v }); },
    useEffect: (f: () => any, on: unknown[]) => { const n = i++; if (!cells[n] || on.some((x, k) => x !== cells[n].on[k])) { const was = cells[n]; const me: any = (cells[n] = { on }); effects.push(() => { was?.off?.(); me.off = f(); }); } },
  };
  const Editor = new Function(...Object.keys(env), `${JS}\nreturn Editor;`)(...Object.values(env));
  const list = (n: any): any[] => (Array.isArray(n) ? n.flatMap(list) : n && typeof n === "object" ? [n, ...list(n.children)] : []);
  const again = () => list(tree).find((n) => n.type === "button" && (n.children.includes("m3.retry") || n.children.includes("common.retrying")));
  const drop = () => list(tree).find((n) => n.type === "dropdown");
  const value = () => { const d = drop(); return d ? d.props.rgOptions[d.props.selectedOption].label : null; };
  const draw = () => {
    do {
      dirty = false, i = 0;
      tree = Editor(props);
      shown.push([props.preset, value()]); // each thing drawn, also before the effects
      effects.splice(0).forEach((f) => f());
    } while (dirty);
  };
  const at = (p: object) => { props = { ...props, ...p }; draw(); };
  at({ appid: 3000000001, whose: "A", preset: "calidad", cameBack: 0, onStray: (...a: unknown[]) => strays.push(a), onChange: () => changes++ });
  return {
    asked, strays, shown, unsaid, toasts, value, at, changes: () => changes, opens: (x: string) => { opens = x; },
    let: async (n: number, how: "go" | "fail" = "go") => { asked[n][how](); await settle(); if (dirty) draw(); },
    /** The menu of the setting on screen, as it was opened: what choosing in it does */
    menu: () => { const d = drop(); return (v: string) => d.props.onChange({ data: d.props.rgOptions.findIndex((o: any) => o.label === v) }) as Promise<void>; },
    /** The button that takes back every change of the priority on screen, as it was drawn */
    reset: () => list(tree).find((n) => n.type === "button").props.onClick as () => Promise<void>,
    /** What there is instead of the settings: that they couldn't be read, with the button to try again or trying already; or that they're being read */
    instead: () => { const b = again(); return b ? (list(tree).some((n) => n.children?.includes("editor.failed")) ? (b.children.includes("m3.retry") ? "retry" : "retrying") : "a button and no reason") : list(tree).some((n) => n.type === "spinner") ? "reading" : null; },
    retry: () => again().props.onClick as () => void,
    /** Where that button is, and what it has: React keeps the same one while neither changes */
    place: () => [list(tree).indexOf(again()), Object.keys(again().props), again().props.disabled ?? false],
    /** It leaves the screen: the section is closed, or the game's another owner's (the panel has one for each) */
    close: () => cells.forEach((x) => x?.off?.()),
    orders: () => asked.filter((a) => a.name !== "get_editor").map((a) => [a.name, a.preset, ...a.args]),
    reads: () => asked.filter((a) => a.name === "get_editor").map((a) => a.preset),
  };
}
/** Whatever was ever drawn under a priority was its own (its made-up values), or nothing */
const own = (e: ReturnType<typeof editor>, m = "") => { for (const [p, v] of e.shown) if (v !== null) eq((p === "bateria" ? ["low", "ultra"] : ["high"]).includes(v), true, `${m} ${v} under ${p}`); };

await test("one priority: its settings are shown, and choosing one is saved in it and read again", async () => {
  const e = editor();
  eq(e.value(), null);
  await e.let(0);
  eq(e.value(), "high");
  const done = e.menu()("ultra");
  await settle();
  eq(e.orders(), [["set_override", "calidad", "shadows", "ultra"]]);
  await e.let(1);
  eq(e.value(), "high", "it stays there while it's read again: the pad's focus is on it");
  await e.let(2);
  await done;
  eq([e.value(), e.reads(), e.changes()], ["ultra", ["calidad", "calidad"], 1]);
});

await test("another priority with the first one's still being read: it comes last, and it's neither shown nor saved under the other", async () => {
  const e = editor();
  e.at({ preset: "bateria" });
  await e.let(1);
  eq(e.value(), "low");
  await e.let(0);
  eq(e.value(), "low", "Quality's came last");
  void e.menu()("ultra");
  await settle();
  eq(e.orders(), [["set_override", "bateria", "shadows", "ultra"]]);
  own(e);
});

await test("the first one's come while the other's are being read: nothing's shown till these do", async () => {
  const e = editor();
  e.at({ preset: "bateria" });
  await e.let(0);
  eq(e.value(), null);
  await e.let(1);
  eq(e.value(), "low");
  own(e);
});

await test("a priority already on screen, and another: not even drawn once under the other", async () => {
  const e = editor();
  await e.let(0);
  e.at({ preset: "bateria" });
  eq(e.value(), null);
  own(e);
});

await test("to another priority and back: what was read first doesn't replace the newest", async () => {
  for (const order of [[2, 0, 1], [2, 1, 0], [0, 1, 2], [1, 0, 2], [0, 2, 1], [1, 2, 0]]) {
    const e = editor();
    e.at({ preset: "bateria" });
    e.at({ preset: "calidad" });
    for (const n of order) {
      await e.let(n);
      if (n !== 2 && order.indexOf(2) > order.indexOf(n)) eq(e.value(), null, `${order}: ${n}`);
    }
    eq([e.value(), e.reads()], ["high", ["calidad", "bateria", "calidad"]], `${order}`);
    own(e, `${order}`);
  }
});

await test("a change still being saved as the priority's changed: it's kept in its own, and its settings don't come under the other", async () => {
  for (const first of [true, false]) { // the other's settings come before or after it's saved
    const e = editor();
    await e.let(0);
    const done = e.menu()("ultra");
    await settle();
    e.at({ preset: "bateria" }); // 2: Battery's
    if (first) await e.let(2);
    await e.let(1);
    if (!first) await e.let(2);
    for (let n = 3; n < e.asked.length; n++) await e.let(n);
    await done;
    eq([e.value(), e.orders(), e.reads(), e.changes()], ["low", [["set_override", "calidad", "shadows", "ultra"]], ["calidad", "bateria"], 1], `${first}`);
    own(e, `${first}`);
  }
});

await test("saved once you're back at its priority: it's read again, and the newest is what's shown", async () => {
  const e = editor();
  await e.let(0);
  const done = e.menu()("ultra");
  await settle();
  e.at({ preset: "bateria" });
  e.at({ preset: "calidad" }); // 2, 3
  await e.let(1); // saved: 4
  eq(e.reads(), ["calidad", "bateria", "calidad", "calidad"]);
  await e.let(4);
  await done;
  await e.let(3), await e.let(2);
  eq([e.value(), e.changes()], ["ultra", 1]);
});

await test("two changes in a row: the first one's read, late, doesn't replace the second's", async () => {
  const e = editor();
  await e.let(0);
  void e.menu()("low");
  await settle();
  await e.let(1); // read again: 2
  void e.menu()("ultra");
  await settle();
  await e.let(3); // and again: 4
  await e.let(4);
  eq(e.value(), "ultra");
  await e.let(2);
  eq(e.value(), "ultra");
});

await test("a menu opened before the priority was changed, also if you're back: nothing's saved from it", async () => {
  for (const back of [false, true]) {
    const e = editor();
    await e.let(0);
    const old = e.menu();
    e.at({ preset: "bateria" });
    await e.let(1);
    if (back) e.at({ preset: "calidad" }), await e.let(2);
    void old("ultra");
    await settle();
    eq([e.orders(), e.changes(), e.value()], [[], 0, back ? "high" : "low"], `${back}`);
  }
});

await test("taking back every change: the priority's on screen, and none from a button drawn before", async () => {
  const e = editor();
  await e.let(0);
  const old = e.reset();
  e.at({ preset: "bateria" });
  await e.let(1);
  void old();
  await settle();
  eq([e.orders(), e.changes()], [[], 0], "neither Quality's nor Battery's");
  void e.reset()();
  await settle();
  eq(e.orders(), [["clear_overrides", "bateria"]]);
  await e.let(2), await e.let(3);
  eq([e.reads(), e.changes()], [["calidad", "bateria", "bateria"], 1]);
});

await test("a menu opened before its own priority's settings were read again is as good: it's saved", async () => {
  const e = editor();
  await e.let(0);
  const menu = e.menu(), first = e.menu()("low");
  await settle();
  await e.let(1), await e.let(2);
  await first;
  void menu("ultra");
  await settle();
  eq(e.orders().at(-1), ["set_override", "calidad", "shadows", "ultra"]);
});

await test("the shortcut opens another game: nothing's shown and it's loaded again; it comes back, and it's read", async () => {
  const e = editor();
  e.opens("B");
  e.at({ preset: "bateria" }); // asked as B's
  await e.let(1);
  eq([e.value(), e.strays], [null, [[3000000001, "A"]]]);
  e.opens("A");
  e.at({ cameBack: 1 });
  await e.let(2);
  eq(e.value(), "low");
  // a change it's refused: said, and nothing read here
  e.opens("B");
  const done = e.menu()("ultra");
  await settle();
  await e.let(3);
  await done;
  eq([e.unsaid, e.reads().length, e.changes()], [["changed"], 3, 1]);
});

await test("its settings can't be read: it's said and can be asked for again, and it never asks by itself", async () => {
  const e = editor();
  eq(e.instead(), "reading");
  await e.let(0, "fail");
  for (const n of [1, 2]) { // (it fails again)
    e.at({});
    eq([e.instead(), e.value(), e.reads().length], ["retry", null, n], "said, and not asked for by itself");
    const was = e.place();
    e.retry()(), e.retry()();
    e.at({});
    eq([e.instead(), e.reads().length, e.place()], ["retrying", n + 1, was], "one at a time, said on the button, and it's the same one for the pad's focus");
    await e.let(n, n === 1 ? "fail" : "go");
  }
  eq([e.instead(), e.value(), e.toasts], [null, "high", []]);
});

await test("a change that fails as it's saved: it's said, and what's kept is read, whether it had got there or not", async () => {
  for (const back of [false, true]) {
    const e = editor();
    await e.let(0);
    const done = back ? e.reset()() : e.menu()("ultra");
    await settle();
    await e.let(1, "fail");
    eq([e.toasts, e.reads().length, e.value()], [["common.error"], 2, "high"], `${back}`);
    await e.let(2);
    await done;
    eq([e.value(), e.instead(), e.changes(), e.orders().length], [back ? "high" : "ultra", null, 1, 1], `${back}`); // (this backend had kept it before it failed)
  }
});

await test("a change is kept and its settings can't be read again: the old value isn't left there as if it were the one kept", async () => {
  const e = editor();
  await e.let(0);
  const done = e.menu()("ultra");
  await settle();
  await e.let(1), await e.let(2, "fail");
  await done;
  eq([e.value(), e.instead(), e.changes(), e.toasts], [null, "retry", 1, []]);
  e.retry()();
  await e.let(3);
  eq([e.value(), e.orders().length], ["ultra", 1], "read, and not saved again");
});

await test("a read that fails says nothing of another priority, of a later read or of another game; nor does a button from before", async () => {
  const e = editor();
  e.at({ preset: "bateria" });
  await e.let(0, "fail");
  eq(e.instead(), "reading", "Quality's failed: Battery's are still being read");
  await e.let(1, "fail");
  const old = e.retry();
  e.at({ preset: "calidad" });
  eq(e.instead(), "reading");
  old(), await settle();
  eq(e.reads(), ["calidad", "bateria", "calidad"], "nothing's asked by the other one's button");
  e.at({ preset: "bateria" });
  eq(e.instead(), "reading", "back at it: it's read anew");
  await e.let(3);
  await e.let(2, "fail");
  eq([e.value(), e.instead()], ["low", null], "an older one that fails late takes nothing away");
  // asked for again, and the shortcut opens another game: it's as ever
  const g = editor();
  await g.let(0, "fail");
  g.opens("B"), g.retry()();
  await g.let(1);
  eq([g.value(), g.strays, g.instead()], [null, [[3000000001, "A"]], "retry"], "and it isn't left trying for ever");
  g.opens("A"), g.at({ cameBack: 1 });
  eq(g.instead(), "reading");
  await g.let(2);
  eq(g.value(), "high");
});

await test("a save that fails once you're elsewhere isn't told there: another priority, another game, or back at the first one; and nothing's saved twice", async () => {
  const to: Record<string, object[]> = { priority: [{ preset: "bateria" }], game: [{ appid: 3000000002 }], "priority and back": [{ preset: "bateria" }, { preset: "calidad" }], "game and back": [{ appid: 3000000002 }, { appid: 3000000001 }] };
  for (const [what, steps] of Object.entries(to)) for (const way of ["choose", "take back"]) {
    const e = editor(), back = steps.length === 2, at = `${what}, ${way}`;
    await e.let(0);
    const done = way === "choose" ? e.menu()("ultra") : e.reset()();
    await settle(); // 1: the save
    for (const s of steps) e.at(s), await e.let(e.asked.length - 1);
    const n = e.reads().length;
    await e.let(1, "fail");
    eq(e.toasts, [], at);
    eq(e.reads().length, n + (back ? 1 : 0), `${at}: back at it, what's kept is read again`);
    if (back) await e.let(e.asked.length - 1);
    await done;
    eq([e.toasts, e.changes(), e.orders().length, e.instead()], [[], 1, 1, null], `${at}: the panel's told as ever, once`);
    eq(e.value(), what === "priority" ? "low" : way === "choose" ? "ultra" : "high", at);
  }
});

await test("a save that fails with the editor closed, or with another owner's in its place: nothing's told nor read by it, and the panel's data are still loaded again", async () => {
  if (index.split("<Editor key={info.whose} ").length !== 2) throw new Error("each owner has an editor of its own");
  for (const how of ["go", "fail"] as const) {
    const e = editor();
    await e.let(0);
    const done = e.menu()("ultra");
    await settle();
    const drawn = e.shown.length;
    e.close();
    await e.let(1, how);
    await done;
    eq([e.toasts, e.reads().length, e.changes(), e.orders().length, e.shown.length], [[], 1, 1, 1, drawn], how);
  }
  const f = editor(); // closed as it's read again: its button asks for nothing more
  await f.let(0, "fail");
  const old = f.retry();
  old(), f.at({}), f.close();
  await f.let(1, "fail");
  old(), await settle();
  eq([f.reads().length, f.toasts], [2, []]);
});

for (const [name, take] of [["choosing in a menu", (e) => { const f = e.menu(); return () => f("ultra"); }], ["taking back every change", (e) => e.reset()]] as [string, (e: ReturnType<typeof editor>) => () => Promise<void>][])
  await test(`${name}, kept from before the editor was closed: nothing's sent, read nor told; what had been sent before ends as ever`, async () => {
    const e = editor();
    await e.let(0);
    const late = take(e);
    e.close();
    void late(), void late(), await settle(); // (not waited for: what's sent has no answer here)
    eq([e.orders(), e.reads().length, e.changes(), e.toasts, e.unsaid], [[], 1, 0, [], []], "closed");
    const f = editor();
    await f.let(0);
    const press = take(f), sent = press();
    await settle();
    f.close();
    void press(), await settle();
    eq([f.orders().length, f.changes()], [1, 0], "only the one from before it was closed");
    await f.let(1);
    await sent;
    eq([f.orders().length, f.reads().length, f.changes(), f.toasts], [1, 1, 1, []], "and the panel's data are loaded again for that one");
  });

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
