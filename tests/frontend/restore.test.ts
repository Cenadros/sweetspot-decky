// Restore, as the panel does it: the code of its two dialogs (src/index.tsx) is run as it's written there, compiled on the spot, with a
// made-up backend, panel and Steam. A shortcut may be made to open another game with the dialog open, or between a step and the next.
// Run: node --experimental-strip-types tests/frontend/restore.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { applyFpsCap } from "../../src/fpscap.ts";
import { en } from "../../src/i18n/en.ts";
import { es } from "../../src/i18n/es.ts";
import * as O from "../../src/optimize.ts";
import { ordersOn, saidOf } from "../../src/orders.ts";

// the compiler that builds the panel, @decky/rollup's own (the "typescript" of package.json only checks types from version 7 on)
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

const src = (f: string) => readFileSync(new URL(`../../src/${f}`, import.meta.url), "utf8");
/** What's between those two (or to the end), once each: if the panel's code moves, this stops instead of testing something else */
function piece(text: string, from: string, to?: string) {
  const i = text.indexOf(from), j = to === undefined ? text.length : text.indexOf(to, i);
  if (i < 0 || j < 0 || text.indexOf(from, i + 1) >= 0) throw new Error(`not found, or twice: ${from}`);
  return text.slice(i, j);
}
const index = src("index.tsx");
const CODE = [
  piece(src("i18n/index.ts"), "export function t(", "// Spanish display text"),
  piece(src("caps.tsx"), "export function partList(", "/** The lines under the state"),
  piece(src("refused.ts"), "export const refusedText"),
  piece(index, "const sayRefused = ", "const oneAtATime = "),
  piece(index, "  const doFpsCap = async", "  // Optimize: graphics (now"),
  piece(index, "  const restoring = async", "  // ----- actions"),
].join("\n").replace(/^export /gm, "");
const js = ts.transpileModule(CODE, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" } }).outputText;

type Step = { answer?: unknown; opens?: string | null; lost?: boolean };
/** The panel with A on screen. steps: before each order that gets there, what the shortcut opens from then on (null: it can't be told) and what's answered. */
function panel(words: Record<string, string>, steps: Record<string, Step>, capOk: boolean) {
  const did: string[] = [], asked: [string, string | null, unknown[]][] = [], log: string[] = [], toasts: string[] = [];
  let opens: string | null = "A", modal: any = null;
  const order = async (_id: number, whose: string | null, name: string, args: unknown[]): Promise<any> => {
    asked.push([name, whose, args]);
    const s = steps[name] ?? {};
    if ("opens" in s) opens = s.opens!;
    if (whose !== opens) return { done: false, why: opens === null ? "unknown" : "changed", maybe: false };
    did.push(`${opens} ${name}`);
    if (s.lost) throw new Error("no answer");
    if (s.answer && typeof s.answer === "object" && "done" in s.answer) return s.answer;
    return { done: true, out: s.answer ?? (name === "set_fps_cap" ? true : { ok: true }) };
  };
  const info: any = { whose: "A", running: false };
  const env: Record<string, unknown> = {
    dict: words, es, saidOf, ordersOn, order, applyFpsCap, capOk, autoNow: null, info, appid: 3000000001, ConfirmModal: "modal", Fragment: "fragment",
    toaster: { toast: (x: any) => { toasts.push(x.body); log.push("said"); } }, oneAtATime: O.once(), appName: () => "Made up", copyDate: () => "Hoy 10:00",
    gameStatus: async () => ({ eval: null }), h: (type: unknown, props: any, ...children: unknown[]) => ({ type, props, children }),
    showModal: (x: any) => { modal = x; }, reload: async () => { log.push("loaded again"); return true; },
  };
  const made = new Function(...Object.keys(env), `${js}\nreturn { doRestoreMine, doRestoreCopy };`)(...Object.values(env));
  return {
    did, asked, log, toasts, info,
    open: (which: "last" | "copy") => (which === "last" ? made.doRestoreMine() : made.doRestoreCopy({ stamp: "20260101-100000-00", at: 1, kind: "optimize", preset: null, original: false }), modal.props),
    now: (x: string | null) => { opens = x; },
  };
}
const DIALOGS = [["last", "restore_last", []], ["copy", "restore_backup", ["20260101-100000-00"]]] as const;
const LANGS = [["es", es], ["en", en]] as [string, Record<string, string>][];
const SAID = {
  es: { changed: "Este acceso directo ahora abre otro juego. Se detuvo la operación.", unknown: "No se pudo confirmar qué juego abre este acceso directo. Se detuvo la operación.",
    kept: "Ya se había guardado en el juego anterior: gráficos.", review: "Revisa los ajustes del juego anterior." },
  en: { changed: "This shortcut opens another game now. The operation was stopped.", unknown: "It couldn't be confirmed which game this shortcut opens. The operation was stopped.",
    kept: "Already saved in the previous game: graphics.", review: "Check the previous game's settings." },
} as any;
/** Each dialog, in each language */
async function each(f: (which: "last" | "copy", name: string, args: readonly unknown[], words: Record<string, string>, said: any, at: string) => Promise<void>) {
  for (const [l, words] of LANGS) for (const [which, name, args] of DIALOGS) await f(which, name, args, words, SAID[l], `${l} ${which}`);
}

await test("refused before anything's done: with the dialog open it's made to open another game, or it can't be told which; nothing else is asked, and it isn't said to be restored", async () => {
  await each(async (which, name, args, words, said, at) => {
    for (const [now, why] of [["B", "changed"], [null, "unknown"]] as const) for (const capOk of [true, false]) {
      const p = panel(words, {}, capOk), d = p.open(which);
      p.now(now);
      p.info.whose = "B"; // (the panel has already loaded the other one's behind the dialog: the order is still for A's)
      await d.onOK();
      eq([p.did, p.asked], [[], [[name, "A", args]]], at);
      eq([p.toasts, p.log], [[said[why]], ["said", "loaded again"]], at);
    }
  });
});

await test("stopped once the settings are back: it's said that it stopped and that they were kept, not that all of it was restored; and the other game's limit isn't touched", async () => {
  await each(async (which, name, _args, words, said, at) => {
    for (const [now, why] of [["B", "changed"], [null, "unknown"]] as const) {
      const p = panel(words, { set_fps_cap: { opens: now } }, true);
      await p.open(which).onOK();
      eq([p.did, p.asked.map((x) => x.slice(0, 2))], [[`A ${name}`], [[name, "A"], ["set_fps_cap", "A"]]], at);
      eq([p.toasts, p.log], [[`${said[why]} ${said.kept}`], ["said", "loaded again"]], at);
      eq(p.toasts[0].includes(words["toast.gfx.restored"]), false, at);
    }
  });
});

await test("stopped halfway through putting them back: it's said to look at the previous game's settings", async () => {
  await each(async (which, name, _args, words, said, at) => {
    const p = panel(words, { [name]: { answer: { done: false, why: "changed", maybe: true } } }, true);
    await p.open(which).onOK();
    eq([p.toasts, p.asked.length], [[`${said.changed} ${said.review}`], 1], at);
  });
});

await test("all of it done: said once, as ever, with the limit asked for where there's one (Steam's games) and without it (a shortcut)", async () => {
  await each(async (which, name, _args, words, _said, at) => {
    for (const capOk of [true, false]) {
      const p = panel(words, {}, capOk);
      await p.open(which).onOK();
      eq(p.did, [`A ${name}`, ...(capOk ? ["A set_fps_cap"] : [])], at);
      eq([p.toasts, p.log], [[words["toast.gfx.restored"]], ["said", "loaded again"]], at);
    }
  });
});

await test("what isn't a change of game is said as ever: a copy that can't be put back, an answer that's lost, or only its limit left", async () => {
  await each(async (which, name, _args, words, said, at) => {
    const no = panel(words, { [name]: { answer: { ok: false, error: "made up" } } }, true);
    await no.open(which).onOK();
    eq([no.toasts, no.asked.length], [["made up"], 1], at);
    const lost = panel(words, { [name]: { lost: true } }, true);
    await lost.open(which).onOK();
    eq([lost.toasts, lost.asked.length], [["Error: no answer"], 1], at);
    const left = panel(words, { set_fps_cap: { answer: false } }, true);
    await left.open(which).onOK();
    eq(left.toasts, [`${words["toast.gfx.restored"]}. ${words["caps.line.notApplied"].replace("{parts}", words["caps.part.fps_limit"])}`], at);
    for (const p of [no, lost, left]) eq([p.log, Object.values(said).some((x) => p.toasts[0].includes(x as string))], [["said", "loaded again"], false], at);
  });
});

console.log(`${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
