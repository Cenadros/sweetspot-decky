// What the panel says of a game's state, next to what the backend's evaluation says of it (plan blocks 04 and 08): with that evaluation, without it, and with another target's
// or game's. No game's told as applied or held, nor a limit as there, without the evaluation of what's on screen (the graphics are compared with the game's own file). The answers are the backend's own (fixtures/panel_state.json, written by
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
const LIMITS = piece(index, "            {(recTdp != null || power.theirs) && (", "          </div>\n\n          {ev?.state.actions.some((a) => a.id === \"recheck\")");
const js = ts.transpileModule(`${STATE}
const drawn = { chip: <Chip tone={stateChip[1]}>{stateChip[0]}</Chip>, head: <>${HEAD}</>, stats: <>${STATS}</>, gfx: <>${GFX}</>, fold: <>${FOLD}</>, limits: <>${LIMITS}</> };`,
  { reportDiagnostics: true, compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" } });
if (js.diagnostics.length) throw new Error(ts.formatDiagnostics(js.diagnostics, { getCanonicalFileName: (f: string) => f, getCurrentDirectory: () => "", getNewLine: () => "\n" }));

const all: Record<string, any> = JSON.parse(readFileSync(new URL("./fixtures/panel_state.json", import.meta.url), "utf8"));
const GOAL = "equilibrado", LANGS = ["es", "en"] as const, dict = { es, en } as Record<string, Record<string, string>>;
const NAMES = { es: "Equilibrado", en: "Balanced" };
type Over = { ev?: any; info?: object; fpsDraft?: number | null; tab?: string; late?: boolean; by?: any };
type Node = { type: any; props: any; kids: any[] };

async function panel(lang: "es" | "en", name: string, over: Over = {}) {
  const g = globalThis as any, x = all[name];
  Object.defineProperty(g, "localStorage", { value: { getItem: () => null }, configurable: true, writable: true });
  g.window = { DeckyPluginLoader: { deckyState: { publicState: () => ({ plugins: over.by?.panel ? [{ name: "Panel de Control" }] : [], disabledPlugins: [] }) } },
    DeckyBackend: { call: async (_: string, _p: string, method: string) => {
      const said = { native_tdp_state: over.by ? over.by.native : x.native, ...over.by?.panel };
      if (!said[method]) throw new Error(`nobody answers ${method}`);
      return said[method];
    } } };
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
    info, pr: info.presets?.[GOAL], loc: null, preset: GOAL, ev: over.ev === undefined ? { ...x.eval, whose: "one" } : over.ev, pdc, pdcPending: over.by?.pending ?? null, fpsDraft: over.fpsDraft,
    ses: { presets: info.sessions }, battery: null, cameBack: 0, nUnknown: 0, unanswered: { current: "" }, tries: { late: () => !!over.late }, working: false, dev: null, pdcInstalled: () => !!over.by?.panel, steamTdp: () => false, open: null, setOpen: () => {},
    tab: over.tab ?? "medir",
  };
  const out = new Function(...Object.keys(uses), `${js.outputText}\nreturn { drawn, panelState, evNow };`)(...Object.values(uses));
  const d = out.drawn, stats = all_(d.stats).filter((n) => n.props.className === "aa-stat").map((n) => n.kids.map(text).join(": "));
  return {
    chip: text(d.chip), head: text(d.head).trim(), stats, gfx: all_(d.gfx).filter((n) => n.props.className === "aa-goal-hint").map(text).join(""), fold: text(d.fold).trim(),
    /** Each limit's row: whether it's ticked, and what it says */
    limits: all_(d.limits).filter((n) => /^aa-diff\b(?!-)/.test(n.props.className ?? "")).map((n) => [all_(n).some((k) => k.type === "tick"), / aa-ok/.test(n.props.className), n.kids.slice(1).map(text).join(" → ")]),
    notes: all_(d.limits).filter((n) => n.props.className === "aa-note").map(text), sent: out.panelState,
  };
}

const chips = async (over: Over) => Object.fromEntries(await Promise.all(Object.keys(all).map(async (n) => [n, await Promise.all(LANGS.map(async (l) => (await panel(l, n, over)).chip))])));
const words = (k: string) => LANGS.map((l) => dict[l][k]);
const APPLIED = /Aplicado|Applied|Optimi[zs]a?do|Optimized/;
const FORTY = { info: { fps_target: 40 } }; // another target's been picked: the answer there is still the one for 60

await test("with the evaluation of what's on screen, the state is the backend's", async () => {
  eq(await chips({}), {
    applied: words("caps.state.applied"), missed: words("caps.state.goal_missed"), mixed: words("caps.state.goal_missed"), "only measured": words("caps.state.measure_only"), "something left": words("caps.state.not_optimized"),
    verified: [`${es["caps.state.optimized"]} · Equilibrado 60`, `${en["caps.state.optimized"]} · Balanced 60`], waiting: words("caps.state.apply_pending"),
  });
});

await test("without any, nothing's told as applied: not what was never written, what waits, nor where there's nothing to write", async () => {
  const none = await chips({ ev: null });
  eq(none, { applied: words("fs.unchecked"), missed: words("caps.state.improve"), mixed: words("caps.state.improve"), "only measured": words("fs.unchecked"), "something left": words("fs.unchecked"),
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
    const one = { ...all.verified.eval, whose: "one", perf: { target: 60, verdict: null, seen: { fps: [61] } } };
    eq((await panel(l, "verified", { ev: one })).stats, [w], "nor by a single session");
    eq((await panel(l, "verified", { ...at40, ev })).stats, [w], "nor with its own evaluation, while it has judged nothing");
    eq((await panel(l, "verified", { ev: null, info: { sessions: { [GOAL]: { ...all.verified.sessions[GOAL], w: null } } } })).stats, [], "and no empty card");
  }
});

await test("the FPS told are of the sessions judged at this target, not of the priority's at any", async () => {
  const s = all.mixed.sessions[GOAL], v = all.mixed.eval.perf;
  eq([v.verdict, v.seen.fps, s.fps > 60], ["misses", [48, 48], true], "the average of all of them would look held");
  const nothingLeft = { info: { diffs: { [GOAL]: all.verified.diffs[GOAL] } } };
  for (const l of LANGS) {
    eq((await panel(l, "mixed", nothingLeft)).stats[0], `${dict[l]["v8.stat.fps"].replace("{t}", "60")}: 48`);
    eq((await panel(l, "mixed")).head.includes(dict[l]["v9.reaches"].replace("{n}", "48")), true);
    const two = { ev: { ...all.applied.eval, whose: "one", perf: { target: 60, verdict: null, seen: { fps: [40, 61] } } } };
    eq((await panel(l, "applied", two)).head.includes(dict[l]["v9.reaches"].split(" ")[0]), false, "one of them got there");
    // nor does it fall short by sessions of a lower one
    const low = { info: { sessions: { [GOAL]: { ...s, fps: 40 } } } };
    for (const over of [low, { ...low, ev: null }]) eq((await panel(l, "applied", over)).head.includes("40"), false);
  }
});

await test("the power limit's row, by every way of having it: ticked if it's there or it's the player's, and never by what's still waiting", async () => {
  const PARTS = JSON.parse(readFileSync(new URL("./fixtures/same_proposal.json", import.meta.url), "utf8")).answers, seen: Record<string, number> = {};
  for (const l of LANGS) for (const [source, xs] of Object.entries<any[]>(PARTS)) for (const x of xs) {
    const ev = { ...all.applied.eval, whose: "one", config: { ...all.applied.eval.config, power: x.config }, proposal: { [GOAL]: { parts: { power: x.part } } } };
    const [[tick, ok, said]] = (await panel(l, "applied", { ev, by: x })).limits, theirs = x.part.blocked === "player_limit", where = `${l}, ${source}, ${x.name}: ${said}`;
    eq([tick, ok], Array(2).fill(theirs || x.config?.matches === true), where);
    eq(said.endsWith(dict[l]["caps.st.pending"]), x.config?.wait === "open", where);
    eq(said.includes(dict[l]["caps.st.yours"]), theirs, where);
    const none = (await panel(l, "applied", { ev: null, by: x })).limits;
    eq(none.some((r) => r[0]), false, where);
    for (const k of [theirs ? "theirs" : x.config?.wait ?? (tick ? "there" : "not there"), x.part.auto ? "auto" : "fixed"]) seen[k] = (seen[k] ?? 0) + 1;
  }
  eq(["theirs", "open", "confirm", "there", "not there", "auto", "fixed"].filter((k) => !seen[k]), [], "all of them were looked at");
});

await test("without the evaluation, it isn't said that the power limit isn't known yet", async () => {
  for (const l of LANGS) {
    eq((await panel(l, "verified", { ev: null })).notes, [`${dict[l]["fs.unchecked"]}.`]);
    eq((await panel(l, "only measured")).notes, [dict[l]["v8.power.unknown"]], "it is, by the evaluation");
  }
});

await test("what's sent to the backend isn't touched by how it's shown", async () => {
  const sent = async (over: Over) => Promise.all(Object.keys(all).map(async (n) => { const s = (await panel("en", n, over)).sent; return `${n}: ${s.state} ${s.todo}`; }));
  eq(await sent({}), ["applied: optimized 0", "missed: improve 1", "mixed: improve 1", "only measured: optimized 0", "something left: not_optimized 1", "verified: optimized 0", "waiting: optimized 0"]);
  eq(await sent({ ev: null }), ["applied: optimized 0", "missed: improve 1", "mixed: improve 1", "only measured: optimized 0", "something left: optimized 0", "verified: optimized 0", "waiting: optimized 0"]);
});

/** The cards of a target that isn't reached, as the panel draws them: all they say */
const CARDS = ts.transpileModule(`return (${piece(index, "          {!live && optimizedNow && note && pendingCause && (", `          <div className="aa-card aa-pane" id="aa-gfx-card">`).replace(/^/, "<>")}</>);`,
  { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" } }).outputText;
function card(l: "es" | "en", note: any): string {
  const t = (k: string, vars: any = {}) => dict[l][k].replace(/\{(\w+)\}/g, (_, v) => String(vars[v])), out: string[] = [];
  const h = (_: any, _p: any, ...kids: any[]) => { for (const k of kids) if (typeof k === "string") out.push(k); return null; };
  const uses = { h, Fragment: "all", DialogButton: "button", t, note, live: null, optimizedNow: true, pendingCause: note.kind === "cause_pending", dec: String, dev: { name: "made up" }, working: false };
  new Function(...Object.keys(uses), CARDS)(...Object.values(uses));
  return out.join(" ").replace(/\s+/g, " ");
}

// The next target down is only the next stop of the slider: nobody has played at it. Below, as tests/test_game_writes.py gets them: 24 FPS of 60 in both, and 45 on offer
await test("a lower FPS target on offer is never told to be held, reached nor steady, nor to use less power: it hasn't been played", async () => {
  const notes = [{ kind: "cant_reach", avg: 24, target: 60, fps: 45 }, { kind: "cause_pending", via: "check", label: "Shadows", base: 24, after: 24, avg: 24, target: 60, fps: 45 }];
  for (const l of LANGS) for (const note of notes) {
    const said = card(l, note);
    eq(said.includes(dict[l]["v9.lower"].replace("{fps}", "45")), true, "it's still on offer");
    eq(/irá estable|sí alcanza|run steady|does reach|gasta|consum|bater|less power|battery/i.test(said), false, `${l}, ${note.kind}: ${said}`);
    eq(said.includes({ es: "No está comprobado que mantenga 45 FPS", en: "It isn't proven to hold 45 FPS" }[l]), true, `${l}, ${note.kind}: ${said}`);
  }
});

// Two sessions at 24 and 36 FPS, either way round: what's kept is the later one's, also once another's been played (tests/test_game_writes.py)
await test("the FPS a target wasn't reached with are told as the later of the two sessions', not as both's", async () => {
  for (const avg of [36, 24]) {
    const other = avg === 36 ? 24 : 36, one = { avg, target: 60 };
    const said: Record<string, [any, string, string]> = {
      "with a lower one": [{ ...one, kind: "cant_reach", fps: 45 }, `no llegó al objetivo en dos partidas medidas. En la última de ellas se quedó en ${avg} FPS.`, `it missed the target in two measured sessions. In the latest of those it stayed at ${avg} FPS.`],
      "with none lower": [{ ...one, kind: "cant_reach" }, `no llegó al objetivo en dos partidas medidas. En la última de ellas se quedó en ${avg} FPS.`, `it missed the target in two measured sessions. In the latest of those it stayed at ${avg} FPS.`],
      "its cause not known": [{ ...one, kind: "cause_pending" }, `En dos partidas medidas no llegó a 60 FPS (en la última de ellas, ${avg} FPS)`, `In two measured sessions it didn't reach 60 FPS (${avg} FPS in the latest of those)`],
    };
    for (const [what, [note, ...texts]] of Object.entries(said)) for (const [i, l] of LANGS.entries()) {
      const x = card(l, note);
      eq([x.includes(texts[i]), /de media|on average/.test(x), new RegExp(`\\b(${other}|30)\\b`).test(x)], [true, false, false], `${what}, ${l}: ${x}`);
    }
  }
  // a step that was looked at: those are averages of two sessions, and are told as such
  const step = { kind: "cause_pending", via: "check", label: "Shadows", base: 30, after: 31, avg: 36, target: 60 };
  eq(LANGS.map((l) => [card(l, step).includes({ es: "(30 → 31 de media)", en: "(30 → 31 on average)" }[l]), /última de ellas|latest of those|36/.test(card(l, step))]), [[true, false], [true, false]]);
});

console.log(`\n${passed}/${passed + failed} passed`);
process.exit(failed ? 1 : 0);
