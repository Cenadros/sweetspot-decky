// What the panel says of a game's state, next to what the backend's evaluation says of it (plan blocks 04 and 08): with that evaluation, without it, and with another target's
// or game's. Nothing's told as applied, optimal or held without the evaluation of what's on screen. The answers are the backend's own (fixtures/panel_state.json, written by
// tests/test_panel_state.py); the state, the header and the cards are the lines of src/index.tsx, compiled on the spot and drawn in both languages.
// Run: node --experimental-strip-types tests/frontend/panel_state.test.ts (CI: frontend job).
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { fullCharge, hoursText } from "../../src/battery.ts";
import { ofThis } from "../../src/firstscreen.ts";
import { en } from "../../src/i18n/en.ts";
import { es } from "../../src/i18n/es.ts";
import { improveCard } from "../../src/improve.ts";
import * as O from "../../src/optimize.ts";
import { pdcTdp } from "../../src/pdc.ts";
import { powerView } from "../../src/power.ts";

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
const STATE = [
  piece(src("i18n/index.ts"), "export function t(", "// Spanish display text"),
  piece(src("caps.tsx"), "const PARTS: Part[]", "function word("),
  piece(index, "function Chip({", "function Row({"),
  piece(index, "  const fpsUser: number | null", "  Object.assign(onScreen"),
  piece(index, "  const power = powerView(", "  // Applies a profile's graphics"),
  piece(index, "  const capOk = ", "  // Accepted is not applied"),
  piece(index, "  const binary = ", "  const gfxChip:"),
  piece(index, "  const diff = (pr && ", "  const lower = "),
  piece(index, "  const panelState: PanelState = {", "  const crashed = "),
].join("\n").replace(/^export /gm, "");
const HEAD = piece(index, `        {tab === "medir" && tr.m?.line ? (`, "      </div>\n\n      <Tabs");
const STATS = piece(index, "            {optimizedNow && sesNow && (", "            {optimizedNow && sesNow && charge && (");
const GFX = piece(index, `              <span className="aa-sub">{t("v8.gfx.title")}</span>`, `            {gState === "learning" && `).replace(/<\/div>\s*$/, "");
const FOLD = piece(index, "                {gOk.length > 0 &&", "                {gRows.some((r) => r.ai)");
const LIMITS = piece(index, "            {(recTdp != null || power.theirs) && (", "            {recTdp != null && !pdc && (");
const js = ts.transpileModule(`${STATE}
const drawn = { chip: <Chip tone={stateChip[1]}>{stateChip[0]}</Chip>, head: <>${HEAD}</>, stats: <>${STATS}</>, gfx: <>${GFX}</>, fold: <>${FOLD}</>, limits: <>${LIMITS}</> };`,
  { reportDiagnostics: true, compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" } });
if (js.diagnostics.length) throw new Error(ts.formatDiagnostics(js.diagnostics, { getCanonicalFileName: (f: string) => f, getCurrentDirectory: () => "", getNewLine: () => "\n" }));

const all: Record<string, any> = JSON.parse(readFileSync(new URL("./fixtures/panel_state.json", import.meta.url), "utf8"));
const GOAL = "equilibrado", LANGS = ["es", "en"] as const, dict = { es, en } as Record<string, Record<string, string>>;
const NAMES = { es: "Equilibrado", en: "Balanced" };
type Over = { ev?: any; info?: object; fpsDraft?: number | null; tab?: string; late?: boolean };
type Node = { type: any; props: any; kids: any[] };

async function panel(lang: "es" | "en", name: string, over: Over = {}) {
  const g = globalThis as any, x = all[name];
  g.window = { DeckyPluginLoader: { deckyState: { publicState: () => ({ plugins: [], disabledPlugins: [] }) } },
    DeckyBackend: { call: async (_: string, _p: string, method: string) => { if (method !== "native_tdp_state") throw new Error(`nobody answers ${method}`); return x.native; } } };
  const pdc = await pdcTdp(1000000);
  const h = (type: any, props: any, ...kids: any[]): Node => ({ type, props: props ?? {}, kids });
  const all_ = (n: any, out: Node[] = []): Node[] => {
    if (Array.isArray(n)) n.forEach((k) => all_(k, out));
    else if (n && typeof n === "object") typeof n.type === "function" ? all_(n.type({ ...n.props, children: n.kids }), out) : (out.push(n), all_(n.kids, out));
    return out;
  };
  const text = (n: any): string => (Array.isArray(n) ? n.map(text).join("") : n && typeof n === "object" ? (typeof n.type === "function" ? text(n.type({ ...n.props, children: n.kids })) : text(n.kids)) : n == null || typeof n === "boolean" ? "" : String(n));
  const info = { whose: "one", tune: null, backups: [], ...x, ...over.info };
  const Fold = ({ title, ok }: any) => h("fold", {}, `${ok ? "✓ " : ""}${title}`);
  const uses: Record<string, unknown> = {
    dict: dict[lang], es, h, Fragment: "all", Fold, FaCheck: "tick", AiMark: () => null, O, powerView, fullCharge, hoursText, ofThis, improveCard, tx: (s: any) => String(s),
    dec: (n: number | null) => (n == null ? "—" : String(n)), PRESET_LABEL: { [GOAL]: NAMES[lang] }, appName: () => "Game 1", tt: () => "", tr: { m: null }, appid: 1000000,
    info, pr: info.presets?.[GOAL], loc: null, preset: GOAL, ev: over.ev === undefined ? { ...x.eval, whose: "one" } : over.ev, pdc, pdcPending: null, fpsDraft: over.fpsDraft,
    ses: { presets: info.sessions }, battery: null, cameBack: 0, nUnknown: 0, unanswered: { current: "" }, tries: { late: () => !!over.late }, working: false, dev: null, open: null, setOpen: () => {},
    tab: over.tab ?? "medir",
  };
  const out = new Function(...Object.keys(uses), `${js.outputText}\nreturn { drawn, panelState, evNow };`)(...Object.values(uses));
  const d = out.drawn, stats = all_(d.stats).filter((n) => n.props.className === "aa-stat").map((n) => n.kids.map(text).join(": "));
  return {
    chip: text(d.chip), head: text(d.head).trim(), stats, gfx: all_(d.gfx).filter((n) => n.props.className === "aa-goal-hint").map(text).join(""), fold: text(d.fold).trim(),
    /** Each limit's row: whether it's ticked, and what it says */
    limits: all_(d.limits).filter((n) => /^aa-diff\b(?!-)/.test(n.props.className ?? "")).map((n) => [all_(n).some((k) => k.type === "tick"), / aa-ok/.test(n.props.className), n.kids.slice(1).map(text).join(" → ")]),
    sent: out.panelState,
  };
}

const chips = async (over: Over) => Object.fromEntries(await Promise.all(Object.keys(all).map(async (n) => [n, await Promise.all(LANGS.map(async (l) => (await panel(l, n, over)).chip))])));
const words = (k: string) => LANGS.map((l) => dict[l][k]);
const APPLIED = /Aplicado|Applied|Optimi[zs]a?do|Optimized/;
const FORTY = { info: { fps_target: 40 } }; // another target's been picked: the answer there is still the one for 60

await test("with the evaluation of what's on screen, the state is the backend's", async () => {
  eq(await chips({}), {
    applied: words("caps.state.applied"), missed: words("caps.state.goal_missed"), "only measured": words("caps.state.measure_only"), "something left": words("caps.state.not_optimized"),
    verified: [`${es["caps.state.optimized"]} · Equilibrado 60`, `${en["caps.state.optimized"]} · Balanced 60`], waiting: words("caps.state.apply_pending"),
  });
});

await test("without any, nothing's told as applied: not what was never written, what waits, nor where there's nothing to write", async () => {
  const none = await chips({ ev: null });
  eq(none, { applied: words("fs.unchecked"), missed: words("caps.state.improve"), "only measured": words("fs.unchecked"), "something left": words("fs.unchecked"),
    verified: words("fs.unchecked"), waiting: words("fs.unchecked") });
  for (const n of Object.keys(all)) for (const l of LANGS) for (const tab of ["perfil", "medir", "juego"]) {
    const p = await panel(l, n, { ev: null, tab });
    eq([APPLIED.test(p.chip + p.head), p.limits.some((r) => r[0] || r[1])], [false, false], `${n}, ${l}, ${tab}`);
  }
});

await test("another target's, priority's or game's says nothing of this one, in the state, the header or the limits", async () => {
  const other: Record<string, (n: string) => Over> = {
    "another target": () => FORTY, "being kept": () => ({ fpsDraft: 40 }), "kept, its data on their way": () => ({ info: { unloaded: true } }),
    "another priority": (n) => ({ ev: { ...all[n].eval, whose: "one", goal: "calidad" } }), "another game": (n) => ({ ev: { ...all[n].eval, whose: "two" } }),
  };
  for (const [what, over] of Object.entries(other)) for (const n of Object.keys(all)) for (const l of LANGS) {
    const where = `${what}, ${n}, ${l}`, p = await panel(l, n, over(n)), fps = over(n).info && "fps_target" in over(n).info! ? 40 : 60;
    eq([p.chip, p.head], [dict[l]["caps.state.analysing"], `${NAMES[l]} · ${fps} FPS`], where);
    eq([p.limits.some((r) => r[0] || r[1]), p.stats.some((s) => /FPS/.test(s))], [false, false], where);
    eq((await panel(l, n, { ...over(n), late: true })).chip, dict[l]["fs.unchecked"], where);
  }
});

await test("the graphics are only called optimal by the table of the target on screen", async () => {
  for (const l of LANGS) {
    const ok = [dict[l]["v8.gfx.allOk"], `✓ ${dict[l]["v8.okCount.other"].replace("{n}", "2")}`];
    for (const over of [{}, { ev: null }] as Over[]) { const p = await panel(l, "verified", over); eq([p.gfx, p.fold], ok, l); } // (they were compared with what's in the game's file)
    for (const over of [{ info: { unloaded: true } }, { fpsDraft: 40 }] as Over[]) { const p = await panel(l, "verified", over); eq([p.gfx, p.fold], ["", ""], l); }
    eq((await panel(l, "missed")).gfx, dict[l]["v8.gfx.todo"].replace("{n}", "1"));
  }
});

await test("a limit's ticked when the backend says it's there, and one that waits for the game says so", async () => {
  for (const l of LANGS) {
    const later = ` · ${dict[l]["caps.st.pending"]}`;
    for (const n of ["verified", "missed", "applied"]) eq((await panel(l, n)).limits, [[true, true, "15 W → 15 W"], [true, true, "60 → 60"]], n);
    eq((await panel(l, "waiting")).limits, [[false, false, `15 W → 15 W${later}`], [false, false, `60 → 60${later}`]], l);
    eq((await panel(l, "something left")).limits, [[false, false, "— → 15 W"], [true, true, "60 → 60"]], l);
    eq((await panel(l, "only measured")).limits, [], l);
  }
});

await test("the average FPS are only put next to a target the backend has judged", async () => {
  for (const l of LANGS) {
    const fps = `${dict[l]["v8.stat.fps"].replace("{t}", "60")}: 61`, w = `${dict[l]["v8.stat.w"]}: 10 W`;
    eq((await panel(l, "verified")).stats, [fps, w]);
    eq((await panel(l, "verified", { ev: null })).stats, [w], "the watts are what was measured, and are of no target");
    // sessions of another target, with nothing left to change: 61 FPS next to a target of 40 would look like one that's held
    const at40 = { info: { fps_target: 40, fps_cap: { available: true, value: 40 } } };
    eq((await panel(l, "verified", at40)).stats, [w]);
    const ev = { ...all.verified.eval, whose: "one", perf: { target: 40, verdict: null }, state: all.applied.eval.state };
    eq((await panel(l, "verified", { ...at40, ev })).stats, [w], "nor with its own evaluation, while it has judged nothing");
    eq((await panel(l, "verified", { ev: null, info: { sessions: { [GOAL]: { ...all.verified.sessions[GOAL], w: null } } } })).stats, [], "and no empty card");
  }
});

await test("what's sent to the backend isn't touched by how it's shown", async () => {
  const sent = async (over: Over) => Promise.all(Object.keys(all).map(async (n) => { const s = (await panel("en", n, over)).sent; return `${n}: ${s.state} ${s.todo}`; }));
  eq(await sent({}), ["applied: optimized 0", "missed: improve 1", "only measured: optimized 0", "something left: not_optimized 1", "verified: optimized 0", "waiting: optimized 0"]);
  eq(await sent({ ev: null }), ["applied: optimized 0", "missed: improve 1", "only measured: optimized 0", "something left: optimized 0", "verified: optimized 0", "waiting: optimized 0"]);
});

console.log(`\n${passed}/${passed + failed} passed`);
process.exit(failed ? 1 : 0);
