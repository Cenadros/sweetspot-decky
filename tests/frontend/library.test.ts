// The game list, the label on a game's page and the notice as a game opens: they say what the backend said of that very game, and nothing's
// told as optimized or applied without it. GameList, LibraryButton and onAllyEvent are src/index.tsx's, compiled on the spot as they're written there,
// drawn by a React of the test's own (state, effects and what each drawing keeps) with made-up games, in both languages.
// Run: node --experimental-strip-types tests/frontend/library.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { orIf } from "../../src/lab.ts";
import { en } from "../../src/i18n/en.ts";
import { es } from "../../src/i18n/es.ts";

const ts = createRequire(realpathSync(new URL("../../node_modules/@decky/rollup/package.json", import.meta.url)))("typescript");
let passed = 0, failed = 0;
async function test(name: string, f: () => Promise<void> | void) {
  try { await f(); passed++; console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n${(e as Error).stack}`); }
}
function eq(a: unknown, b: unknown, msg = "") {
  if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${msg}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`);
}
const src = (f: string) => readFileSync(new URL(`../../src/${f}`, import.meta.url), "utf8");
/** What's between those two, once: if the panel's code moves, this stops instead of testing something else */
function piece(text: string, from: string, to: string) {
  const i = text.indexOf(from), j = text.indexOf(to, i);
  if (i < 0 || j < 0 || text.indexOf(from, i + 1) >= 0) throw new Error(`not found, or twice: ${from}`);
  return text.slice(i, j);
}
const index = src("index.tsx");
const CODE = [
  piece(src("i18n/index.ts"), "export function t(", "// Spanish display text"),
  piece(src("caps.tsx"), "const PARTS: Part[]", "/** What Optimize would apply now"),
  piece(index, "const PANEL_SAVED = ", "const steamPerfReady"),
  piece(index, "function GameList() {", "/** A collapsed list inside a card"),
  piece(index, "function Chip({", "function Row({"),
  piece(index, "function LibraryButton({", "function patchLibraryApp("),
  piece(index, "function steamAppId()", "function appName("),
  piece(index, "const sampling = new Set<number>();", "let opening: "),
  piece(index, "let opening: ", "\n// ------------------------------------------------------------- custom icon"),
].join("\n").replace(/^export /gm, "");
const ms = (text: string, name: string) => Number(piece(text, `const ${name} = `, ";").split("= ")[1]);
const js = ts.transpileModule(CODE, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" } }).outputText;
const settle = async () => { for (let i = 0; i < 40; i++) await Promise.resolve(); };
type Held = { of: number; ok: (x: any) => void; no: () => void };
type Node = { type: any; props: any; children: any[] };

const PRESET = { es: { bateria: "Batería", equilibrado: "Equilibrado", calidad: "Calidad" }, en: { bateria: "Battery", equilibrado: "Balanced", calidad: "Quality" } } as Record<string, Record<string, string>>;
/** The backend's answer about a game (get_game's "eval"), of what these places read */
const evalOf = (code: string, tone: string, goal = "equilibrado", target = 60) => ({ goal, state: { code, tone, lines: [], actions: [] }, perf: { sessions: 2, verdict: code === "optimized" ? "meets" : null, target } });

function console_(lang: "es" | "en") {
  let now = 0, id = 0;
  const timers = new Map<number, [number, () => void]>();
  const pass = async (ms: number) => {
    now += ms;
    for (const [k, [at, f]] of [...timers].sort((a, b) => a[1][0] - b[1][0])) if (at <= now && timers.delete(k)) { f(); await settle(); }
    await settle();
  };
  const status: Held[] = [], lists: Held[] = [], watts: Held[] = [], toasts: any[] = [], went: string[] = [], events = new Map<string, Set<(e: any) => void>>();
  const page = { pathname: "/library/home" as string | undefined, takes: 0 }, steam: any = { RunningApps: [], MainRunningApp: undefined, WindowStore: { GamepadUIMainWindowInstance: { m_history: { location: page } } } };
  const ask = (to: Held[]) => (of = 0) => new Promise<any>((ok, no) => to.push({ of, ok, no: () => no(new Error("made up")) }));
  let hooks: any[] = [], at = 0, dirty = false;
  const useState = (first: any) => {
    const me = hooks, k = at++;
    if (!(k in me)) me[k] = { v: typeof first === "function" ? first() : first };
    return [me[k].v, (x: any) => { me[k].v = typeof x === "function" ? x(me[k].v) : x; dirty = true; }];
  };
  const useRef = (v: any) => useState(() => ({ current: v }))[0];
  const useEffect = (f: () => any, deps?: any[]) => {
    const k = at++, was = hooks[k];
    if (was && deps && was.deps.every((x: any, i: number) => Object.is(x, deps[i]))) return;
    hooks[k] = { deps, f, off: was?.off, go: true };
  };
  const none = () => null;
  const env: Record<string, unknown> = {
    dict: lang === "es" ? es : en, es, useState, useRef, useEffect, h: (type: any, props: any, ...children: any[]): Node => ({ type, props: props ?? {}, children }), Fragment: "fragment",
    listGames: ask(lists), gameStatus: ask(status), pdcTdp: ask(watts), PRESET_LABEL: PRESET[lang], appName: (a: number) => `Game ${a}`, openAllyTab: () => went.push("panel"),
    Navigation: { Navigate: (x: string) => { went.push(x), page.takes ? page.takes < Infinity && timers.set(++id, [now + page.takes, () => (page.pathname = x)]) : (page.pathname = x); } }, toaster: { toast: (x: any) => toasts.push(x) }, CSS: "", RS_CSS: "", WAIT_MS: ms(src("loads.ts"), "WAIT_MS"), LIST_LONG_MS: ms(index, "LIST_LONG_MS"), LISTS_MAX: ms(index, "LISTS_MAX"), Focusable: "Focusable", DialogButton: "DialogButton", Spinner: "Spinner", AllyIcon: "icon",
    UpdateCard: none, AdvancedSettings: none, DiagnosisRow: none, UpdateFooter: none, UpdateToggle: none, lastTab: "medir", Router: steam, orIf, tx: String, researchEvent: none, researchListeners: new Set(), readFps: async () => null, whileOn: (_: unknown, f: () => unknown) => f(), addFps: none, liveCheck: async () => ["temp", "bat"].map((kind) => ({ kind, title: kind, body: "" })), steamPerfWant: none, steamPerfTrial: none, trialEvent: none,
    window: { appStore: { GetAppOverviewByAppID: () => ({ installed: true }) }, addEventListener: (n: string, f: any) => void (events.get(n) ?? events.set(n, new Set()).get(n)!).add(f), removeEventListener: (n: string, f: any) => void events.get(n)?.delete(f) },
    setTimeout: (f: () => void, ms: number) => (timers.set(++id, [now + ms, f]), id), clearTimeout: (k: number) => void timers.delete(k),
  };
  const made = new Function(...Object.keys(env), `${js}\nreturn { GameList, LibraryButton, onAllyEvent, sampleSession, PANEL_SAVED, tab: () => lastTab };`)(...Object.values(env));
  /** One of them on screen, drawn again as its state changes */
  const show = (C: (p: any) => Node, first: any = {}) => {
    const mine: any[] = [];
    const drawings: string[] = [];
    let props = first, tree!: Node;
    const draw = () => {
      do {
        dirty = false, hooks = mine, at = 0;
        tree = C(props);
        drawings.push(text(tree)); // (what's seen before the effects run)
        for (const x of mine) if (x?.go) { x.go = false; x.off?.(); x.off = x.f(); }
      } while (dirty);
    };
    const all = (n: any, out: Node[] = []): Node[] => {
      if (Array.isArray(n)) n.forEach((x) => all(x, out));
      else if (n && typeof n === "object") typeof n.type === "function" ? all(n.type({ ...n.props, children: n.children }), out) : (out.push(n), all(n.children, out));
      return out;
    };
    const text = (n: any): string => (Array.isArray(n) ? n.map(text).join("") : n && typeof n === "object" ? (typeof n.type === "function" ? text(n.type({ ...n.props, children: n.children })) : text(n.children)) : n == null || typeof n === "boolean" ? "" : String(n));
    draw();
    /** The effects cleaned up and run again with all that's kept as it was, as React may do (StrictMode as it's opened) */
    const again = () => {
      const them = mine.filter((x) => x?.f);
      them.forEach((x) => { x.off?.(); x.off = undefined; });
      return () => { them.forEach((x) => (x.off = x.f())); if (dirty) draw(); };
    };
    return {
      drawings, again,
      /** What has arrived is drawn */
      drawn: async () => { await settle(); if (dirty) draw(); return tree; },
      goes: async (next: any) => { props = next; draw(); await settle(); },
      text: () => text(tree), nodes: (pick: (n: Node) => boolean) => all(tree).filter(pick), textOf: text,
      close: () => mine.forEach((x) => x?.off?.()),
    };
  };
  return { made, steam, page, show, status, lists, watts, toasts, went, pass, timers, fire: (n: string, detail: unknown) => events.get(n)?.forEach((f) => f({ detail })) };
}
const LANGS = ["es", "en"] as const;
const dict = { es, en } as Record<string, Record<string, string>>;

/** The list with those games on it: its counters by name, its rows' chips, and the rows */
async function listed(lang: "es" | "en", games: any[]) {
  const c = console_(lang), v = c.show(c.made.GameList);
  c.lists[0].ok(games.map((g, i) => ({ appid: i + 1, panel: null, gfx_optimized: null, has_goals: true, goal: null, ...g })));
  await v.drawn();
  const at = (cls: string) => v.nodes((n) => typeof n.props.className === "string" && n.props.className.split(" ").includes(cls));
  const counts = Object.fromEntries(at("aa-stat").map((n) => [v.textOf(n.children[0]), Number(v.textOf(n.children[1]))]));
  return { c, v, counts, chips: at("aa-chip").map((n) => [v.textOf(n), n.props.className]), rows: v.nodes((n) => n.props.className === "aa-game") };
}

await test("the counter of optimized games has only the ones the backend says are", async () => {
  for (const lang of LANGS) {
    const d = dict[lang], old = { state: "optimized", goal: "equilibrado", fps: 60, todo: 0, known: 3, total: 3 };
    const { counts, chips } = await listed(lang, [{ eval: evalOf("optimized", "ok") }, { eval: null, panel: old }, { eval: evalOf("applied", "info"), panel: old }, { eval: evalOf("goal_missed", "bad"), panel: old }]);
    eq(counts, { [d["list.optimized"]]: 1, [d["list.attention"]]: 1, [d["list.notOptimized"]]: 0, [d["list.notChecked"]]: 2 }, lang);
    eq(chips.filter(([x]) => x === d["caps.state.optimized"]).length, 1, "as many as say so");
  }
});

await test("a game that says it isn't checked is among the ones not checked", async () => {
  for (const lang of LANGS) {
    const d = dict[lang];
    const { counts, chips } = await listed(lang, [{ gfx_optimized: "bateria" }, { eval: null }, { has_goals: false, unsettled: true }, { has_goals: false }]); // (the last one has nothing to be told)
    eq([chips.map(([x]) => x), counts[d["list.notChecked"]]], [[d["list.unchecked"], d["list.unchecked"], d["list.unchecked"]], 3], lang);
  }
});

/** What the backend tells of made-up games whose panel's last look left nothing to change, with the evaluation and with it failed (tests/test_library_state.py) */
const TOLD: Record<string, Record<"evaluated" | "failed", { row: any; page: any }>> = JSON.parse(readFileSync(new URL("./fixtures/library_state.json", import.meta.url), "utf8"));
const page = async (lang: "es" | "en", r: any) => {
  const c = console_(lang), v = c.show(c.made.LibraryButton, { appid: 1 });
  c.status[0].ok(r), await v.drawn();
  return { c, v };
};
const SUCCESS = { es: /Aplicado|Optimizado|Ya configurado/, en: /Applied|Optimized|Already configured/ };

await test("the panel's last look, with no evaluation, isn't told as applied: only measured, waiting, or the power limit another's by now", async () => {
  for (const lang of LANGS) {
    const d = dict[lang], names = Object.keys(TOLD).filter((n) => n !== "setting changed");
    for (const n of names) {
      const { row, page: at } = TOLD[n].failed, { chips, counts, v, rows } = await listed(lang, [row]), what = `${lang}, ${n}`;
      eq([row.eval, row.panel.state], [null, "optimized"], what);
      eq(chips, [[d["list.unchecked"], "aa-chip aa-muted"]], what);
      eq(v.textOf(rows[0].children[0].children[1]), n === "only measured" ? d["list.open"] : d["list.gfxOnly"].replace("{goal}", PRESET[lang].equilibrado), `${what}: what's known now, and what to do; not a target that reads as a result`);
      eq(counts, { [d["list.optimized"]]: 0, [d["list.attention"]]: 0, [d["list.notOptimized"]]: 0, [d["list.notChecked"]]: 1 }, what);
      const { v: b } = await page(lang, at);
      eq(b.text(), d["list.unchecked"], what);
      eq([SUCCESS[lang].test(v.textOf(rows[0])), SUCCESS[lang].test(b.text())], [false, false], what);
    }
    const { counts } = await listed(lang, names.map((n) => TOLD[n].failed.row));
    eq(counts[d["list.notChecked"]], names.length, "each one is counted once, where it says");
  }
});

await test("with the evaluation, the list and the label say the backend's state, and each one's counted by it", async () => {
  for (const lang of LANGS) {
    const d = dict[lang], states = { verified: "optimized", applied: "applied", waiting: "apply_pending", "another owner": "applied", "only measured": "measure_only", "setting changed": "not_optimized" } as Record<string, string>;
    eq(Object.keys(TOLD).sort(), Object.keys(states).sort());
    for (const [n, code] of Object.entries(states)) {
      const { row, page: at } = TOLD[n].evaluated, { chips, counts } = await listed(lang, [row]), what = `${lang}, ${n}`;
      eq(chips.map(([x]) => x), [d[`caps.state.${code}`]], what);
      eq([counts[d["list.optimized"]], counts[d["list.notChecked"]]], [+(code === "optimized"), +(code === "applied")], what);
      eq((await page(lang, at)).v.text(), d[`caps.state.${code}`] + (code === "optimized" ? " · 60 FPS" : ""), what);
    }
  }
});

await test("a setting changed since the panel's last look, and no evaluation: not optimized, and never with \"0 settings to change\"", async () => {
  for (const lang of LANGS) {
    const d = dict[lang], { row, page: at } = TOLD["setting changed"].failed, { chips, counts, v, rows } = await listed(lang, [row, { ...row, panel: { ...row.panel, todo: 2 } }]);
    eq([row.panel.state, row.panel.todo], ["not_optimized", 0]);
    eq(chips.map(([x]) => x), Array(2).fill(d["v8.state.notOptimized"]), lang);
    eq(rows.map((x) => v.textOf(x.children[0].children[1])), [d["list.open"], d["v8.line.todo.other"].replace("{n}", "2")].map((x) => `${PRESET[lang].equilibrado} · ${x}`), lang);
    eq([counts[d["list.notOptimized"]], counts[d["list.notChecked"]]], [2, 0], lang);
    eq(SUCCESS[lang].test((await page(lang, at)).v.text()), false, lang);
  }
});

await test("the evaluation fails and comes back: the label goes with it, and what was applied isn't kept as said", async () => {
  for (const lang of LANGS) {
    const d = dict[lang], { c, v } = await page(lang, TOLD.verified.evaluated.page);
    eq(v.text(), `${d["caps.state.optimized"]} · 60 FPS`);
    c.fire(c.made.PANEL_SAVED, 1), c.status[1].ok(TOLD.verified.failed.page), await v.drawn();
    eq(v.text(), d["list.unchecked"]);
    c.fire(c.made.PANEL_SAVED, 1), c.status[2].ok(TOLD["another owner"].evaluated.page), await v.drawn();
    eq(v.text(), d["caps.state.applied"]);
  }
});

await test("a shortcut that opens another game by now, with the panel's last look of the one before: nothing's told as applied", async () => {
  for (const lang of LANGS) {
    const d = dict[lang], { chips, rows, v } = await listed(lang, [{ ...TOLD.verified.evaluated.row, eval: null, panel: null, gfx_optimized: null, has_goals: false, unsettled: true }, TOLD.verified.failed.row]);
    eq(chips.map(([x]) => x), Array(2).fill(d["list.unchecked"]), lang);
    eq(rows.some((x) => SUCCESS[lang].test(v.textOf(x))), false, lang);
  }
});

await test("a game's label is never the one of the game before", async () => {
  for (const lang of LANGS) for (const how of ["waiting", "failed", "late"]) {
    const d = dict[lang], c = console_(lang), v = c.show(c.made.LibraryButton, { appid: 1 });
    c.status[0].ok({ eval: evalOf("optimized", "ok"), panel: { state: "optimized", goal: "equilibrado", fps: 60 } });
    await v.drawn();
    eq(v.text(), `${d["caps.state.optimized"]} · 60 FPS`);
    await v.goes({ appid: 2 });
    if (how === "failed") c.status[1].no();
    await v.drawn();
    eq(v.text(), "SweetSpot", `${lang} ${how}: nothing's known of this one yet`);
    if (how === "late") {
      c.status[1].ok({ eval: evalOf("not_optimized", "muted"), panel: null });
      await v.drawn();
      eq(v.text(), d["caps.state.not_optimized"]);
    }
  }
});

await test("back at a shortcut, its label isn't the one of the visit before: it may be another game's by now", async () => {
  const A = 3000000001, B = 2;
  for (const lang of LANGS) for (const how of ["waiting", "failed", "late", "answered"]) {
    const d = dict[lang], c = console_(lang), v = c.show(c.made.LibraryButton, { appid: A }), what = `${lang} ${how}`;
    c.status[0].ok({ eval: evalOf("optimized", "ok"), panel: { state: "optimized", goal: "equilibrado", fps: 60 } });
    await v.drawn();
    eq(v.text(), `${d["caps.state.optimized"]} · 60 FPS`);
    c.fire(c.made.PANEL_SAVED, A); // a look of the first visit that's still on its way when it ends
    const button = () => v.nodes((n) => n.type === "DialogButton").map((n) => [n.props.key ?? null, n.props.disabled ?? false]);
    const first = button(), from = v.drawings.length;
    await v.goes({ appid: B });
    await v.goes({ appid: A });
    eq(c.status.map((x) => x.of), [A, A, B, A], what);
    if (how === "failed") c.status[3].no();
    if (how === "late") c.status[2].ok({ eval: evalOf("incomplete", "warn"), panel: null }); // B's, once at A
    c.status[1].ok({ eval: evalOf("optimized", "ok"), panel: null }); // and the first visit's
    await v.drawn();
    eq([...new Set(v.drawings.slice(from))], ["SweetSpot"], `${what}: not for a moment`);
    eq(button(), first, `${what}: the same button, with the focus it had`);
    if (how !== "answered") continue;
    c.status[3].ok({ eval: evalOf("applied", "info"), panel: null });
    await v.drawn();
    eq(v.text(), d["caps.state.applied"], what);
    const then = v.drawings.length;
    c.fire(c.made.PANEL_SAVED, A), await v.goes({ appid: A }); // the same visit, asked again and drawn again
    c.status[4].no(), await v.drawn();
    c.fire(c.made.PANEL_SAVED, A), await v.drawn();
    eq([c.status.length, v.text(), [...new Set(v.drawings.slice(then))]], [6, d["caps.state.applied"], [d["caps.state.applied"]]], `${what}: what's known of it stays meanwhile, and if that fails`);
    c.status[5].ok({ eval: evalOf("optimized", "ok", "bateria", 40), panel: null }), await v.drawn();
    eq(v.text(), `${d["caps.state.optimized"]} · 40 FPS`, what);
  }
});

await test("the label stays at the newest answer, whichever comes last", async () => {
  for (const lang of LANGS) for (const lost of [false, true]) {
    const d = dict[lang], c = console_(lang), v = c.show(c.made.LibraryButton, { appid: 1 });
    c.fire(c.made.PANEL_SAVED, 1); // (Optimize's, with the first look still on its way)
    c.fire(c.made.PANEL_SAVED, 2); // another game's
    eq(c.status.map((x) => x.of), [1, 1]);
    if (lost) c.status[1].no();
    else c.status[1].ok({ eval: evalOf("applied", "info"), panel: null });
    await v.drawn();
    c.status[0].ok({ eval: evalOf("not_optimized", "muted"), panel: null });
    await v.drawn();
    eq(v.text(), d[`caps.state.${lost ? "not_optimized" : "applied"}`], `${lang}: ${lost ? "the only one there is" : "the newest"}`);
    v.close();
    c.fire(c.made.PANEL_SAVED, 1);
    eq(c.status.length, 2, "nor is it asked once it's gone");
  }
});

await test("the FPS on the label are the ones it was judged at", async () => {
  for (const lang of LANGS) {
    const d = dict[lang], c = console_(lang), v = c.show(c.made.LibraryButton, { appid: 1 });
    c.status[0].ok({ eval: evalOf("optimized", "ok", "bateria", 40), panel: { state: "optimized", goal: "equilibrado", fps: 60 } }); // the panel's last look was at another target
    await v.drawn();
    eq(v.text(), `${d["caps.state.optimized"]} · 40 FPS`, lang);
  }
});

await test("with the gamepad: every game of the list can be gone to, and the label stays the same button as it's told something else", async () => {
  for (const lang of LANGS) {
    const { c, v, rows } = await listed(lang, [{ eval: null, panel: { state: "optimized", goal: "calidad", fps: 60, todo: 0, known: 1, total: 1 } }, { eval: evalOf("incomplete", "warn") }, { gfx_optimized: "bateria" }]);
    eq(rows.map((n) => [n.type, v.textOf(n.children[0].children[0]), typeof n.props.onActivate, n.props.onActivate.toString() === n.props.onClick.toString()]),
      [["Focusable", "Game 2", "function", true], ["Focusable", "Game 1", "function", true], ["Focusable", "Game 3", "function", true]], "what needs attention first, and the ones not checked together, by name");
    rows[1].props.onActivate(), await c.pass(400);
    eq(c.went, ["/library/app/1", "panel"]);
    const b = console_(lang), l = b.show(b.made.LibraryButton, { appid: 1 });
    const button = () => l.nodes((n) => n.type === "DialogButton").map((n) => [n.props.key ?? null, n.props.disabled ?? false, typeof n.props.onClick]);
    const first = button();
    eq(first, [[null, false, "function"]], "it's there before anything's known");
    b.status[0].ok({ eval: evalOf("optimized", "ok"), panel: null }), await l.drawn();
    eq(button(), first);
    await l.goes({ appid: 2 });
    eq(button(), first);
  }
});

await test("a shortcut nothing can be told of now says nothing of the game it opened before", async () => {
  for (const lang of LANGS) {
    const c = console_(lang), v = c.show(c.made.LibraryButton, { appid: 3000000001 });
    c.status[0].ok({ eval: evalOf("optimized", "ok"), panel: null }), await v.drawn();
    c.fire(c.made.PANEL_SAVED, 3000000001);
    c.status[1].ok({ has_profile: false, last_applied: {}, panel: null, gfx_optimized: null, eval: null }), await v.drawn(); // (game_status, when it won't stay the same one)
    eq(v.text(), "SweetSpot");
  }
});

await test("the notice as a game opens doesn't wait for its watts till it's another moment", async () => {
  for (const lang of LANGS) {
    const d = dict[lang], c = console_(lang), told = JSON.stringify({ kind: "status", preset: "bateria", state: "applied", fps: 40, watts: null });
    c.made.onAllyEvent("notice", 1, told);
    await c.pass(500), c.watts[0].ok({ own: true, watts: 12 }), await settle();
    eq(c.toasts.map((x) => [x.title, x.body]), [[`Game 1 · ${d["caps.state.applied"]}`, `${PRESET[lang].bateria} · 40 FPS · 12 W`]], "in time");
    c.made.onAllyEvent("notice", 1, told);
    await c.pass(3000);
    eq(c.toasts.map((x) => x.body).slice(1), [`${PRESET[lang].bateria} · 40 FPS`], `${lang}: told without them`);
    c.watts[1].ok({ own: true, watts: 12 }), await c.pass(60000);
    eq(c.toasts.length, 2, "and once");
  }
});

/** The list on screen, with what it says, whether it's still being read, and its button to read it again */
function asked(lang: "es" | "en") {
  const c = console_(lang), v = c.show(c.made.GameList), d = dict[lang];
  const button = () => v.nodes((n) => n.type === "DialogButton" && [d["m3.retry"], d["common.retrying"]].includes(v.textOf(n)));
  /** Where the button is among all that's drawn, and what else it has: React keeps the same one while neither changes */
  const place = () => v.nodes(() => true).map((n, i) => [i, n] as const).filter(([, n]) => n === button()[0]).map(([i, n]) => [i, Object.keys(n.props), n.props.className, n.props.disabled ?? false]);
  const says = () => ({ none: v.text().includes(d.noGame), failed: v.text().includes(d["list.failed"]), waits: v.nodes((n) => n.type === "Spinner").length, retry: button().map((n) => (v.textOf(n) === d["m3.retry"] ? "try" : "trying")).join(), rows: v.nodes((n) => n.props.className === "aa-game").length });
  return { c, v, says, place, press: () => button()[0].props.onClick() };
}
const NO = { none: false, failed: false, waits: 0, retry: "", rows: 0 }, WAITS = { ...NO, waits: 1 }, FAILED = { ...NO, failed: true, retry: "try" }, AGAIN = { ...FAILED, retry: "trying" }, NONE = { ...NO, none: true };
const GAME = { appid: 1, panel: null, gfx_optimized: null, has_goals: true, goal: null, eval: evalOf("optimized", "ok") };

await test("the games can't be read: it's said and can be asked for again, and it isn't told as having none; with none, there's nothing to try again", async () => {
  for (const lang of LANGS) {
    const a = asked(lang), b = asked(lang);
    eq([a.says(), b.says()], [WAITS, WAITS], lang);
    a.c.lists[0].no(), await a.v.drawn();
    b.c.lists[0].ok([]), await b.v.drawn();
    for (const ms of [0, 60000]) {
      await a.c.pass(ms), await a.v.drawn(), await b.c.pass(ms), await b.v.drawn();
      eq([a.says(), b.says()], [FAILED, NONE], `${lang}, ${ms} ms later`);
    }
    eq([a.c.lists.length, b.c.lists.length], [1, 1], "nor is it asked for by itself");
  }
});

await test("asked for again: one at a time, as many times as it fails, and what comes is what's shown", async () => {
  for (const lang of LANGS) for (const [games, then] of [[[GAME], { ...NO, rows: 1 }], [[], NONE]] as const) {
    const { c, v, says, place, press } = asked(lang);
    c.lists[0].no(), await v.drawn();
    const was = place();
    eq(was.length, 1);
    for (const n of [2, 3]) {
      press(), press(), await v.drawn(), press();
      eq([c.lists.length, says(), place()], [n, AGAIN, was], `${lang}: once, said on the button, and it's the same one for the pad's focus`);
      if (n === 2) c.lists[1].no(), await v.drawn(), eq([says(), place()], [FAILED, was], "it fails again");
    }
    const old = v.nodes((n) => n.type === "DialogButton" && v.textOf(n) === dict[lang]["common.retrying"])[0].props.onClick;
    c.lists[2].ok([...games]), await v.drawn();
    eq([says(), c.lists.length], [then, 3], lang);
    if (games.length) eq(v.text().includes("Game 1"), true);
    v.close(), old(), await settle();
    eq(c.lists.length, 3, "nothing's asked by a button of a list that's gone");
  }
});

await test("the list is closed with an answer on its way, the first one or one asked for again: nothing's changed by it, and opened again it asks for its own", async () => {
  for (const lang of LANGS) for (const again of [false, true]) for (const how of ["ok", "no"] as const) {
    const { c, v, says, press } = asked(lang), what = `${lang}, ${again}, ${how}`;
    if (again) c.lists[0].no(), await v.drawn(), press(), await v.drawn();
    const n = c.lists.length, before = says(), drawn = v.drawings.length;
    v.close();
    how === "ok" ? c.lists[n - 1].ok([GAME]) : c.lists[n - 1].no();
    await v.drawn();
    eq([says(), v.drawings.length, c.lists.length], [before, drawn, n], what);
    const w = c.show(c.made.GameList);
    eq(c.lists.length, n + 1, what);
    c.lists[n].ok([GAME]), await w.drawn();
    eq(w.text().includes("Game 1"), true, what);
  }
});

/** What it says while it takes long: SLOW still waits by itself, OFFER can also be asked for again, BOTH has been and there's nothing to press */
const SLOW = { ...NO, slow: true, waits: 1 }, OFFER = { ...NO, slow: true, retry: "try" }, BOTH = { ...NO, both: true, waits: 1 }, ONE = { ...NO, rows: 1 }, TWO = { ...NO, rows: 2 };
const NEWER = [GAME, { ...GAME, appid: 2 }];
function waited(lang: "es" | "en") {
  const a = asked(lang), has = (k: string) => a.v.text().includes(dict[lang][k]);
  const says = () => ({ ...a.says(), ...(has("list.slow") && { slow: true }), ...(has("list.both") && { both: true }) });
  const same = (x: any, what: string) => eq(Object.entries(says()).sort(), Object.entries(x).sort(), `${lang}: ${what}`);
  const pass = async (ms: number) => { await a.c.pass(ms), await a.v.drawn(); };
  /** Nothing in all that time, and asked for again */
  const twice = async () => { await pass(60000), a.press(), await pass(0), same(BOTH, "asked for again"); };
  return { ...a, says, same, pass, twice, end: async (i: number, how: any[] | "no") => { how === "no" ? a.c.lists[i].no() : a.c.lists[i].ok(how); await pass(0); } };
}

await test("no answer: it's said, later it can be asked for again once, and nothing's asked for by itself", async () => {
  for (const lang of LANGS) {
    const { c, v, same, pass, end } = waited(lang);
    await pass(14999), same(WAITS, "as ever till then");
    await pass(1), same(SLOW, "said, and still waiting");
    await pass(44999), same(SLOW, "a long one that's as it should be isn't offered to be asked for twice");
    await pass(1), same(OFFER, "a way out");
    await pass(3600000), same(OFFER, "an hour later");
    eq([c.lists.length, c.timers.size], [1, 0], "only what was asked for, and no time running");
    const old = v.nodes((n) => n.type === "DialogButton")[0].props.onClick;
    old(), old(), await pass(0), old(), await pass(0), same(BOTH, "it's explained, with no button that does nothing");
    for (let i = 0; i < 60; i++) await pass(60000), old();
    await pass(0), same(BOTH, "an hour pressing it");
    eq([c.lists.length, c.timers.size], [2, 0], "never more than two");
    await end(1, [GAME]), same(ONE, "it came after all");
    eq([c.lists.length, c.timers.size], [2, 0]);
  }
});

await test("one that takes long is shown when it comes, whenever it is", async () => {
  for (const lang of LANGS) for (const ms of [31800, 61000, 600000]) {
    const { c, same, pass, end } = waited(lang);
    await pass(ms), await end(0, [GAME]), same(ONE, `${ms}`);
    eq([c.lists.length, c.timers.size], [1, 0]);
  }
});

await test("the button of before, pressed once the list has come: there's nothing to ask for again", async () => {
  const press = (v: any) => v.nodes((n: Node) => n.type === "DialogButton")[0].props.onClick;
  for (const lang of LANGS) for (const games of [[], [GAME]]) {
    const then = games.length ? ONE : NONE, a = waited(lang), b = waited(lang);
    await a.end(0, "no");
    const failed = press(a.v);
    failed(), await a.pass(0);
    const trying = press(a.v);
    await a.end(1, games), a.same(then, "it came");
    await b.pass(60000);
    const slow = press(b.v);
    await b.end(0, games), b.same(then, "it came by itself");
    for (const old of [failed, trying]) old(), await a.pass(60000);
    slow(), await b.pass(60000);
    a.same(then, "as it was"), b.same(then, "as it was");
    eq([a.c.lists.length, a.c.timers.size, b.c.lists.length, b.c.timers.size], [2, 0, 1, 0], `${lang}, ${games.length}`);
  }
});

await test("two on their way: either is shown as it comes, and the older never takes the place of the newer", async () => {
  for (const lang of LANGS) for (const ms of [0, 1000, 120000]) {
    const a = waited(lang), b = waited(lang);
    await a.twice(), await a.pass(ms), await a.end(0, [GAME]), a.same(ONE, "the older one first: it's a good one");
    await a.pass(120000), a.same(ONE, "with the other still on its way");
    await a.end(1, NEWER), a.same(TWO, "the newer one takes its place");
    await b.twice(), await b.pass(ms), await b.end(1, NEWER), b.same(TWO, "the newer one first");
    await b.end(0, [GAME]), b.same(TWO, "and the older one comes to nothing");
    eq([a.c.lists.length, b.c.lists.length, a.c.timers.size, b.c.timers.size], [2, 2, 0, 0]);
  }
});

await test("two on their way and one fails: there's a way to go on, and the other is still good", async () => {
  for (const lang of LANGS) for (const ms of [0, 120000]) {
    const a = waited(lang), b = waited(lang), d = waited(lang);
    await a.twice(), await a.pass(ms), await a.end(1, "no"), a.same(FAILED, "the newer one fails: it can be asked for again");
    await a.pass(120000), a.same(FAILED, "it stays said");
    await a.end(0, [GAME]), a.same(ONE, "the older one comes");
    eq([a.c.lists.length, a.c.timers.size], [2, 0]);
    await b.twice(), await b.pass(ms), await b.end(1, "no"), b.press(), await b.pass(0), b.same(BOTH, "asked for again with the first still on its way");
    await b.pass(60000), b.same(BOTH, "two again, and no more");
    await b.end(2, NEWER), await b.end(0, [GAME]), b.same(TWO, "the newest stays");
    eq([b.c.lists.length, b.c.timers.size], [3, 0]);
    await d.twice(), await d.pass(ms), await d.end(0, "no"), d.same(ms ? OFFER : SLOW, "the older one fails: the newer one's waited for as any other");
    await d.pass(60000), d.same(OFFER, "and it can be asked for again in its time");
    await d.end(1, "no"), d.same(FAILED, "neither came");
    d.press(), await d.pass(0), d.same(AGAIN, "one on its way");
    await d.end(2, NEWER), d.same(TWO, "it's fine in the end");
    eq([d.c.lists.length, d.c.timers.size], [3, 0]);
  }
});

await test("its effects run again with all that's kept: the time it's waited for runs again, and nothing's asked for twice", async () => {
  for (const lang of LANGS) {
    const a = waited(lang);
    a.v.again()(), await a.pass(0), a.same(WAITS, "as it's opened");
    eq([a.c.lists.length, a.c.timers.size], [1, 2]);
    await a.pass(15000), a.same(SLOW, "it's said"), await a.pass(45000), a.same(OFFER, "a way out");
    a.v.again()(), await a.pass(120000), a.same(OFFER, "it isn't asked for by itself, with one on its way");
    eq([a.c.lists.length, a.c.timers.size], [1, 0]);
    a.press(), await a.pass(0), a.v.again()(), await a.pass(120000), a.same(BOTH, "nor with two");
    await a.end(0, "no"), a.same(OFFER, "and the newer one had its time");
    a.v.close(), eq([a.c.lists.length, a.c.timers.size], [2, 0]);

    const b = waited(lang);
    await b.end(0, "no"), b.v.again()(), await b.pass(120000), b.same(FAILED, "one that failed waits for the player");
    b.press(), await b.pass(0), b.v.again()(), await b.pass(0);
    eq([b.c.lists.length, b.c.timers.size], [2, 2]);
    b.v.close(), eq(b.c.timers.size, 0, "closed");

    for (const how of [[GAME], "no"] as const) { // (it came in between, and nobody was there: it's lost)
      const d = waited(lang), back = d.v.again();
      await d.end(0, how as any), back(), await d.pass(0), d.same(WAITS, "asked for as if it had just been opened");
      eq([d.c.lists.length, d.c.timers.size], [2, 2]);
      await d.end(1, [GAME]), d.same(ONE, "it came"), d.v.again()(), await d.pass(0), d.same(ONE, "and stays");
      eq([d.c.lists.length, d.c.timers.size], [2, 0]);
    }
    const e = waited(lang);
    await e.twice();
    const back = e.v.again();
    await e.end(0, "no"), back(), await e.pass(0), e.same(SLOW, "one of two ended in between"), await e.pass(60000), e.same(OFFER, "the other has its time");
    eq([e.c.lists.length, e.c.timers.size], [2, 0]);
  }
});

await test("the newer one fails, it's asked for again and then the older one fails: the last one's waited for, and nothing's said to have failed", async () => {
  for (const lang of LANGS) for (const then of ["late", "no", "ok"] as const) {
    const { c, same, pass, press, twice, end } = waited(lang);
    await twice(), await end(1, "no"), same(FAILED, "the newer one"), press(), await pass(0), same(BOTH, "asked for again");
    await end(0, "no"), same(SLOW, "the last one's still on its way");
    await pass(14000), same(SLOW, "all along");
    if (then === "late") await pass(45999), same(SLOW, "till its time"), await pass(1), same(OFFER, "it takes long too");
    else await end(2, then === "no" ? "no" : [GAME]), same(then === "no" ? FAILED : ONE, then);
    eq([c.lists.length, c.timers.size], [3, 0]);
  }
});

await test("closed while it takes long: no time's left running, nothing's changed nor asked for, and opened again it has its own two", async () => {
  for (const lang of LANGS) for (const ms of [0, 20000, 61000]) for (const again of ms > 60000 ? [false, true] : [false]) for (const order of [[0, 1], [1, 0]]) {
    const { c, v, says, pass, press } = waited(lang);
    await pass(ms);
    if (again) press(), await pass(0);
    const n = c.lists.length, before = says();
    v.close();
    eq(c.timers.size, 0, `${ms}`);
    const w = c.show(c.made.GameList), button = () => w.nodes((x) => x.type === "DialogButton");
    await c.pass(60000), await w.drawn(), button()[0].props.onClick(), await w.drawn();
    eq([c.lists.length, button().length], [n + 2, 0], "whatever was left of the one before");
    for (const i of order) if (i < n) i ? c.lists[i].no() : c.lists[i].ok([GAME]);
    await pass(120000), await w.drawn();
    eq([says(), c.lists.length, w.text().includes("Game 1"), button().length], [before, n + 2, false, 0], `${lang}, ${ms}, ${again}`);
    w.close();
    eq(c.timers.size, 0);
  }
});

/** The notices that can be pressed, and the tab each one goes to (null: the one there was) */
const PRESSED: [string, string, string | null][] = [
  ...["learning", "first_close", "gfx_applied", "gfx_failed", "improve"].map((k): [string, string, string] => ["notice", JSON.stringify({ kind: k }), "perfil"]),
  ["notice", JSON.stringify({ kind: "status", watts: 12 }), "perfil"],
  ["research", JSON.stringify({ ok: true, presets: 3 }), "perfil"], ["research", JSON.stringify({ ok: false, error: "made up" }), "perfil"],
  ["crash", JSON.stringify({ dur: 30, reasons: [] }), "juego"], ["crash", JSON.stringify({ dur: 900, reasons: ["made up"] }), "juego"],
  ["status", JSON.stringify({ by: "ok", kept: 3, total: 3 }), null], ["status", JSON.stringify({ by: "user", kept: 2, total: 3, n_menu: 1 }), null],
];
const PAGE = "/library/app/1", on = (c: any, ...open: number[]) => { c.steam.RunningApps = open.map((appid) => ({ appid })), c.steam.MainRunningApp = open.length ? { appid: open[0] } : undefined; };
/** That notice about game 1, there to be pressed */
async function told(kind: string, detail: string, ...open: number[]) {
  const c = console_("en");
  on(c, ...open), c.made.onAllyEvent(kind, 1, detail), await c.pass(0);
  eq([c.toasts.length, typeof c.toasts[0]?.onClick], [1, "function"], `${kind} ${detail}`);
  return { c, press: () => c.toasts[0].onClick(), is: (went: string[], tab: string | null, what: string) => eq([c.went, c.made.tab()], [went, tab ?? "medir"], `${kind} ${detail}, ${what}`) };
}

await test("a game's notice, pressed with it closed or on screen: to its page, and the panel there on its tab. Right after a crash too", async () => {
  for (const [kind, detail, tab] of PRESSED) for (const [what, before, after] of [
    ["closed", [], []], ["on screen", [1], [1]], ["it has just crashed, and Steam still gives it", [1], []], ["it's opened again meanwhile", [], [1]], ["another one open behind it", [1, 2], [1, 2]],
    ["another one closed meanwhile", [2], []],
  ] as [string, number[], number[]][]) {
    const { c, press, is } = await told(kind, detail, ...before);
    press(), is([PAGE], null, `${what}: first its page`);
    await c.pass(200), on(c, ...after), await c.pass(199), is([PAGE], null, what);
    await c.pass(1), is([PAGE, "panel"], tab, what);
    eq(c.timers.size, 0);
  }
});

await test("pressed with another game on screen, or one that comes before the panel does: to its page, but the panel isn't opened on the other, and the tab stays", async () => {
  for (const [kind, detail] of PRESSED) for (const first of [[], [1], [2], [2, 1]]) for (const then of [[2], [2, 1]]) {
    const { c, press, is } = await told(kind, detail, 1);
    on(c, ...first), press(), await c.pass(399), on(c, ...then), await c.pass(1);
    is([PAGE], null, `${first} → ${then}`), await c.pass(5000), is([PAGE], null, `${first} → ${then}, later`);
    on(c), press(), await c.pass(400), eq(c.went, [PAGE, PAGE, "panel"], "and once the other's closed, pressing it again does");
  }
});

await test("no game on screen, and another page by the time the panel would open, or none that's known: the panel isn't opened, and the tab stays", async () => {
  for (const [kind, detail, tab] of PRESSED) for (const to of ["/library/app/2", "/library/app/11", "/library/home", "/library/app/", "", undefined]) {
    const { c, press, is } = await told(kind, detail);
    press(), await c.pass(399), (c.page.pathname = to), await c.pass(1), is([PAGE], null, `${to}`);
    await c.pass(5000), is([PAGE], null, `${to}, later`);
    press(), await c.pass(400), is([PAGE, PAGE, "panel"], tab, "pressed again");
  }
  for (const gone of ["WindowStore", "GamepadUIMainWindowInstance", "m_history", "location"]) {
    const { c, press, is } = await told("crash", "{}");
    let x = c.steam;
    for (const k of ["WindowStore", "GamepadUIMainWindowInstance", "m_history", "location"]) { if (k === gone) { x[k] = undefined; break; } x = x[k]; }
    press(), await c.pass(400), is([PAGE], null, `without ${gone}`);
  }
});

await test("the game on screen goes before the page: on its own, the panel opens whatever page is behind it", async () => {
  for (const [kind, detail, tab] of PRESSED) {
    const { c, press, is } = await told(kind, detail, 1);
    press(), await c.pass(100), (c.page.pathname = "/library/app/2"), await c.pass(300), is([PAGE, "panel"], tab, "another page behind");
  }
});

await test("a game that has just crashed, with its page already there: the panel opens on it, on its tab", async () => {
  for (const d of [{ dur: 30, reasons: [] }, { dur: 900, reasons: ["made up"] }]) {
    const { c, press, is } = await told("crash", JSON.stringify(d), 1);
    on(c), (c.page.pathname = PAGE), await c.pass(3000);
    press(), await c.pass(399), is([PAGE], null, "not yet"), await c.pass(1), is([PAGE, "panel"], "juego", "its own");
  }
});

await test("two games' notices pressed one right after the other: the panel opens once, on the last one and its tab", async () => {
  for (const [first, second, tab] of [[1, 2, "juego"], [2, 1, "perfil"]] as const) for (const ms of [0, 100, 399]) {
    const c = console_("en");
    c.made.onAllyEvent("notice", 1, JSON.stringify({ kind: "improve" })), c.made.onAllyEvent("crash", 2, "{}");
    const press = (a: number) => c.toasts[a - 1].onClick(), pages = [`/library/app/${first}`, `/library/app/${second}`];
    press(first), await c.pass(ms), press(second), await c.pass(400 - ms);
    eq([c.went, c.made.tab()], ms ? [pages, "medir"] : [[...pages, "panel"], tab], `${first}, ${second} after ${ms}: the first one's time`);
    await c.pass(ms), eq([c.went, c.made.tab(), c.timers.size], [[...pages, "panel"], tab, 0], `${first}, ${second} after ${ms}`);
  }
});

await test("Steam fails as it's asked what's on screen: to its page, and nothing's opened without knowing on which game", async () => {
  for (const [kind, detail, tab] of PRESSED) {
    const { c, press, is } = await told(kind, detail);
    Object.defineProperty(c.steam, "MainRunningApp", { configurable: true, get: () => { throw new Error("made up"); } });
    press(), await c.pass(400), is([PAGE], null, "it fails");
    Object.defineProperty(c.steam, "MainRunningApp", { configurable: true, value: undefined });
    press(), await c.pass(400), is([PAGE, PAGE, "panel"], tab, "and once it answers");
  }
});

/** The notices of both games, each with its tab, and game 1's page there; a page takes that long to come */
function both(takes: number) {
  const c = console_("en");
  c.made.onAllyEvent("notice", 1, JSON.stringify({ kind: "improve" })), c.made.onAllyEvent("crash", 2, "{}");
  c.page.pathname = PAGE, c.page.takes = takes;
  return { c, press: (a: number) => c.toasts[a - 1].onClick(), is: (went: unknown[], tab: string, what: string) => eq([c.went, c.made.tab()], [went, tab], what) };
}
const OTHER_PAGE = "/library/app/2";

await test("two games' notices pressed, and the second one's page takes a while: the panel doesn't open on the first one meanwhile, and once it does it's on the second", async () => {
  for (const at of [1, 300, 399]) {
    const { c, press, is } = both(200);
    press(1), await c.pass(at), press(2), await c.pass(199);
    is([PAGE, OTHER_PAGE], "medir", `${at}: its page isn't there yet`);
    for (let k = 0; k < 200; k++) await c.pass(1), is([PAGE, OTHER_PAGE], "medir", `${at}: nor once it is, before its time`);
    await c.pass(1), is([PAGE, OTHER_PAGE, "panel"], "juego", `${at}: its own`);
    await c.pass(5000), eq([c.went.length, c.timers.size], [3, 0], "once");
  }
});

await test("the second one's page never comes, or comes too late: the panel isn't opened on either, and the tab stays", async () => {
  for (const takes of [401, Infinity]) for (const at of [1, 300, 399]) {
    const { c, press, is } = both(takes);
    press(1), await c.pass(at), press(2);
    for (let k = 0; k < 50; k++) await c.pass(20);
    is([PAGE, OTHER_PAGE], "medir", `${takes}, ${at}`), eq(c.timers.size, 0);
    c.page.takes = 0, press(1), await c.pass(400), is([PAGE, OTHER_PAGE, PAGE, "panel"], "perfil", "and pressed again once it does");
  }
});

await test("the same game's notice pressed twice: the panel opens once, 400 ms after the last one; pressed after it has opened, it opens again", async () => {
  for (const at of [0, 1, 300, 399]) {
    const { c, press, is } = both(0);
    press(1), await c.pass(at), press(1), await c.pass(399), is([PAGE, PAGE], "medir", `${at}`);
    await c.pass(1), is([PAGE, PAGE, "panel"], "perfil", `${at}`);
    await c.pass(5000), eq([c.went.length, c.timers.size], [3, 0]);
    press(1), await c.pass(400), is([PAGE, PAGE, "panel", PAGE, "panel"], "perfil", "a later one");
  }
});

/** The list with games 1 and 2 on it, and a notice of each: list(1) presses its row, notice(1) its notice. A page takes that long to come */
async function library(takes = 0) {
  const { c, v } = await listed("en", [{ eval: evalOf("incomplete", "warn") }, { eval: evalOf("incomplete", "warn") }]);
  c.made.onAllyEvent("notice", 1, JSON.stringify({ kind: "improve" })), c.made.onAllyEvent("crash", 2, "{}");
  c.page.takes = takes;
  const row = (a: number) => v.nodes((n) => n.props.className === "aa-game" && v.textOf(n.children[0].children[0]) === `Game ${a}`)[0].props;
  return { c, list: (a: number, by: "onActivate" | "onClick" = "onActivate") => row(a)[by](), notice: (a: number) => c.toasts[a - 1].onClick(),
    is: (went: unknown[], tab: string, what: string) => eq([c.went, c.made.tab()], [went, tab], what) };
}

await test("a game picked on the list, with none on screen or that one: to its page, and the panel there on the tab there was", async () => {
  for (const by of ["onActivate", "onClick"] as const) for (const a of [1, 2]) for (const open of [[], [a]]) for (const takes of [0, 300]) {
    const { c, list, is } = await library(takes), page = `/library/app/${a}`, what = `${by}, ${a}, ${open}, ${takes}`;
    list(a, by), is([page], "medir", what), on(c, ...open);
    await c.pass(takes), await c.pass(399 - takes), is([page], "medir", what);
    await c.pass(1), is([page, "panel"], "medir", what), await c.pass(5000), eq([c.went.length, c.timers.size], [2, 0], what);
  }
});

await test("a game picked on the list, and by the time the panel would open there's another on screen, another page or none that's known: it isn't opened", async () => {
  for (const [what, then] of [["another game", (c) => on(c, 2)], ["another game over it", (c) => on(c, 2, 1)], ["another page", (c) => (c.page.pathname = OTHER_PAGE)], ["home", (c) => (c.page.pathname = "/library/home")],
    ["no page", (c) => (c.page.pathname = undefined)], ["Steam fails", (c) => Object.defineProperty(c.steam, "MainRunningApp", { get: () => { throw new Error("made up"); } })]] as [string, (c: any) => unknown][])
    for (const ms of [0, 399]) {
      const { c, list, is } = await library();
      list(1), await c.pass(ms), then(c), await c.pass(400 - ms), await c.pass(5000), is([PAGE], "medir", `${what}, after ${ms}`);
    }
  const { c, list, is } = await library(Infinity);
  list(1), await c.pass(5000), is([PAGE], "medir", "its page never comes");
});

await test("two presses in a row, on the list, on notices or one on each: the panel opens once, on the last one, and only its notice changes the tab", async () => {
  for (const [how1, how2] of [["list", "list"], ["list", "notice"], ["notice", "list"]] as const) for (const [a, b] of [[1, 2], [2, 1], [1, 1]]) for (const takes of [0, 200]) for (const ms of [1, 300, 399]) {
    const m = await library(takes), what = `${how1} ${a}, ${how2} ${b}, ${takes}, ${ms}`, pages = [`/library/app/${a}`, `/library/app/${b}`];
    m.c.page.pathname = pages[0];
    m[how1](a), await m.c.pass(ms), m[how2](b);
    await m.c.pass(200), await m.c.pass(199), m.is(pages, "medir", `${what}: not yet`);
    await m.c.pass(1), m.is([...pages, "panel"], how2 === "list" ? "medir" : b === 1 ? "perfil" : "juego", what);
    await m.c.pass(5000), eq([m.c.went.length, m.c.timers.size], [3, 0], what);
  }
  for (const [how1, how2] of [["list", "list"], ["list", "notice"], ["notice", "list"]] as const) { // (the second one's never comes)
    const m = await library(Infinity);
    m.c.page.pathname = PAGE, m[how1](1), await m.c.pass(300), m[how2](2), await m.c.pass(5000), m.is([PAGE, OTHER_PAGE], "medir", `${how1}, ${how2}`);
  }
});

/** Game 1 on screen with its in-game warnings there to be pressed (heat and battery), a notice of its page for each tab, and its row on the list */
async function playing() {
  const { c, v } = await listed("en", [{ eval: evalOf("incomplete", "warn") }]);
  on(c, 1), void c.made.sampleSession(1), await c.pass(60000), eq(c.toasts.length, 2);
  for (const [kind, detail] of [["crash", "{}"], ["notice", JSON.stringify({ kind: "improve" })], ["status", JSON.stringify({ by: "ok", kept: 3, total: 3 })]]) c.made.onAllyEvent(kind, 1, detail);
  const wait = c.timers.size; // (until the next reading)
  const row = v.nodes((n) => n.props.className === "aa-game")[0].props;
  const press = { heat: c.toasts[0].onClick, battery: c.toasts[1].onClick, crash: c.toasts[2].onClick, improve: c.toasts[3].onClick, status: c.toasts[4].onClick, list: row.onActivate } as Record<string, () => void>;
  return { c, press, is: (went: unknown[], tab: string, what: string) => eq([c.went, c.made.tab()], [went, tab], what), idle: (what: string) => eq(c.timers.size, wait, what) };
}
const LIVE = ["heat", "battery"], TO_PAGE: [string, string][] = [["crash", "juego"], ["improve", "perfil"], ["status", "medir"], ["list", "medir"]];

await test("in-game warnings pressed one right after the other, the same one or not: the panel opens once, 300 ms after the last, and no page is opened", async () => {
  for (const a of LIVE) for (const b of LIVE) for (const ms of [0, 1, 150, 299]) {
    const { c, press, is, idle } = await playing(), what = `${a}, ${b} after ${ms}`;
    press[a](), await c.pass(ms), press[b](), await c.pass(299), is([], "medir", `${what}: not yet`);
    await c.pass(1), is(["panel"], "perfil", what), await c.pass(5000), is(["panel"], "perfil", `${what}: once`), idle(what);
    press[a](), await c.pass(300), is(["panel", "panel"], "perfil", `${what}: a later one`);
  }
});

await test("an in-game warning and a notice of that game's page or its row on the list, pressed in a row in either order: the panel opens once, at the last one's time and on its tab", async () => {
  for (const live of LIVE) for (const [other, tab] of TO_PAGE) for (const ms of [0, 1, 99, 100, 101, 299, 300, 399]) {
    if (ms < 300) {
      const { c, press, is, idle } = await playing(), what = `${live}, ${other} after ${ms}`;
      press[live](), await c.pass(ms), press[other](), await c.pass(300 - ms), is([PAGE], "medir", `${what}: the first one's time`);
      await c.pass(99 + ms), is([PAGE], "medir", `${what}: not yet`), await c.pass(1), is([PAGE, "panel"], tab, what);
      await c.pass(5000), is([PAGE, "panel"], tab, `${what}: once`), idle(what);
    }
    const { c, press, is, idle } = await playing(), what = `${other}, ${live} after ${ms}`;
    press[other](), await c.pass(ms), press[live](), await c.pass(299), is([PAGE], "medir", `${what}: not yet`);
    await c.pass(1), is([PAGE, "panel"], "perfil", what), await c.pass(5000), is([PAGE, "panel"], "perfil", `${what}: once`), idle(what);
  }
});

await test("an in-game warning pressed with its game not on screen does nothing: what was pressed before it still opens, at its time", async () => {
  for (const live of LIVE) for (const [other, tab] of TO_PAGE) {
    const { c, press, is, idle } = await playing();
    press[other](), await c.pass(100), on(c), press[live](), await c.pass(299), is([PAGE], "medir", other);
    await c.pass(1), is([PAGE, "panel"], tab, other), await c.pass(5000), is([PAGE, "panel"], tab, other), idle(other);
  }
});

await test("pressed in a row, and another game's on screen by the time the panel would open: it isn't opened, and the tab stays", async () => {
  for (const live of LIVE) for (const [other] of [...TO_PAGE, ["heat"], ["battery"]]) for (const [a, b] of [[live, other], [other, live]]) {
    const { c, press, is, idle } = await playing(), pages = LIVE.includes(other) ? [] : [PAGE];
    press[a](), await c.pass(100), press[b](), await c.pass(100), on(c, 2, 1), await c.pass(5000), is(pages, "medir", `${a}, ${b}`), idle(`${a}, ${b}`);
  }
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
