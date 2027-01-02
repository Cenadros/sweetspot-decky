// The Measure tab's presentation rules (src/measure.ts, block U2.1). Run: node --experimental-strip-types
// tests/frontend/measure.test.ts (CI: the frontend job). Every key the module returns must exist in both languages.
import { readFileSync } from "node:fs";
import * as M from "../../src/measure.ts";

let passed = 0, failed = 0;
function test(name: string, f: () => void) {
  try {
    f();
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

const keys = (f: string) => new Set([...readFileSync(new URL(f, import.meta.url), "utf8").matchAll(/^\s*"([^"]+)":/gm)].map((m) => m[1]));
const ES = keys("../../src/i18n/es.ts"), EN = keys("../../src/i18n/en.ts");
function known(k: string | null | undefined) {
  if (!k) return;
  if (!ES.has(k) || !EN.has(k)) throw new Error(`missing text ${k}`);
}

const ok = { ok: true, why: null };
const ev = (fps: M.Use = ok, power: M.Use = { ok: true, why: null, confidence: "high" }, graphics: M.Use = ok): M.Ev =>
  ({ observation: true, fps, power, graphics });
const ses = (o: Partial<M.MeasureItem> = {}): M.MeasureItem =>
  ({ kind: "ses", at: "2026-12-21 19:40", min: 18, fps: 59, w: 13.9, tgt: 60, reached: true, gk: "equilibrado", ev: ev(), ...o });

// every reason evidence.py can give (docs/design/u2 screen 24), as the backend spells it
const REASONS = ["short", "few_samples", "no_fps", "no_target", "mixed", "no_watts", "coverage", "changed:plugged",
  "changed:power", "changed:unknown", "changed:fps_limit", "changed:goal", "changed:target", "changed:gfx",
  "changed:goal,target,gfx", "limit_pending", "fps_limit_pending", "auto_tdp", "auto_unknown", "limit_unknown",
  "player_changed", "graphics_unknown", "graphics_unconfirmed", "not_at_goal", "unreadable"];

test("every backend reason has a text and a next step in both languages", () => {
  for (const r of REASONS) {
    const k = M.reasonKey(r)!;
    known(k);
    known(`${k}.next`);
  }
  known(M.reasonKey("changed:unknown", true));
  known(`${M.reasonKey("changed:unknown", true)}.next`);
});

test("a changed reason shows the most telling key", () => {
  eq(M.reasonKey("changed:power,plugged"), "r.changed.plugged");
  eq(M.reasonKey("changed:gfx,goal"), "r.changed.goal");
  eq(M.reasonKey("changed:unknown"), "r.changed.unknown");
  eq(M.reasonKey("changed:unknown", true), "r.legacy", "an older session: no context was saved");
});

test("a valid session that reached its target has no warning", () => {
  eq(M.rowWarn(ses()), null);
});

test("history only, missed target and a session's own power reason are row warnings", () => {
  const h = M.rowWarn(ses({ ev: ev({ ok: false, why: "mixed" }), reached: null, tgt: null }));
  eq(h, { key: "m3.row.history", vars: { why: "r.mixed" } });
  eq(M.rowWarn(ses({ fps: 36, tgt: 40, reached: false })), { key: "m3.row.miss", vars: { fps: 36, tgt: 40 } });
  const p = M.rowWarn(ses({ ev: ev(ok, { ok: false, why: "changed:plugged" }) }));
  eq(p, { key: "m3.row.power", vars: { why: "r.changed.plugged" } });
  for (const w of [h, p]) known(w!.key);
  known("m3.row.miss");
});

test("valid and reached are apart: a valid session below the margin warns, it isn't history", () => {
  const w = M.rowWarn(ses({ fps: 58, tgt: 60, reached: false }));
  eq(w?.key, "m3.row.miss");
});

test("game-wide reasons are said once in the summary, never on each row", () => {
  for (const why of ["no_watts", "graphics_unknown", "limit_unknown", "auto_unknown"])
    eq(M.rowWarn(ses({ ev: ev(ok, { ok: false, why }) })), null, why);
  eq(M.rowWarn(ses({ w: null, ev: ev(ok, { ok: false, why: "coverage" }) })), null, "no watts measured: nothing to compare");
  eq(M.rowWarn(ses({ legacy: true, ev: ev(ok, { ok: false, why: "changed:unknown" }) })), null, "older session");
});

test("an unexpected close is a row warning with its minute", () => {
  const w = M.rowWarn({ kind: "crash", at: "2026-12-21 19:40", min: 0.4 });
  eq(w, { key: "m3.d.crash", vars: { n: 1 } });
  known(w!.key);
});

test("each use of a session gives its reason and next step, or why it serves", () => {
  const l = M.useLines(ses({ ev: ev(ok, { ok: false, why: "changed:plugged" }) }));
  eq(l.map((x) => [x.use, x.ok, x.why, x.next]), [
    ["fps", true, "m3.ok.fps", null],
    ["power", false, "r.changed.plugged", "r.changed.plugged.next"],
    ["graphics", true, "m3.ok.graphics", null],
  ]);
  const low = M.useLines(ses({ ev: ev(ok, { ok: true, why: null, confidence: "low" }) }));
  eq(low[1].why, "m3.ok.power.low");
  const old = M.useLines(ses({ legacy: true, ev: ev({ ok: true, why: null, attributed: true }) }));
  eq(old[0].why, "m3.ok.fps.attributed");
  for (const x of [...l, ...low, ...old]) {
    known(x.why);
    known(x.next);
  }
});

test("reached is only said of a session that held its target smoothly", () => {
  const of = (state?: M.PerfState, o = {}) => M.heldLine(ses({ perf: state ? { state } : undefined, ...o }));
  eq(of("met"), { tone: "ok", key: "m3.v.reached" });
  eq(of("below"), { tone: "warn", key: "m3.v.missed" });
  eq(of("unstable"), { tone: "warn", key: "m3.v.unstable" });
  eq(of("reached"), { tone: "no", key: "m3.v.median" }, "an older session: its smoothness wasn't measured");
  for (const s of ["unknown", undefined] as const) eq(of(s), { tone: "no", key: "m3.v.unsure" });
  eq([of("met", { tgt: null }), of("met", { fps: null })], [null, null]);
  for (const s of ["met", "below", "unstable", "reached", "unknown"] as const) known(of(s)!.key);
  eq(M.rowWarn(ses({ reached: null, perf: { state: "unstable" } }))?.key, "m3.row.unstable");
  known("m3.row.unstable");
});

test("the summary counts what can't be said apart from what was reached or missed", () => {
  eq(M.heldSummary({ met: 3 }, 3), { tone: "ok", key: "m3.reach.ok", parts: [] });
  eq(M.heldSummary({ below: 2 }, 2), { tone: "warn", key: "m3.reach.none", parts: [] });
  const P = (o: any, n: number) => { const v = M.heldSummary(o, n); return [v.tone, v.key, v.parts.map((p) => [p.key.slice(11), p.k])]; };
  eq(P({ met: 2, unstable: 1 }, 3), ["warn", "m3.reach.mix", [["met", 2], ["unstable", 1]]]);
  eq(P({ reached: 3 }, 3), ["no", "m3.reach.mix", [["unsure", 3]]], "all from before: never green, never a miss");
  eq(P({ met: 1, below: 1, unstable: 1, reached: 1, unknown: 1 }, 5), ["warn", "m3.reach.mix", [["met", 1], ["below", 1], ["unstable", 1], ["unsure", 2]]]);
  eq([P(undefined, 2), P({}, 0)], [["no", "m3.reach.mix", [["unsure", 2]]], ["no", "m3.reach.mix", []]]);
  for (const k of ["m3.reach.ok", "m3.reach.none", "m3.reach.mix", "m3.reach.p.met", "m3.reach.p.below", "m3.reach.p.unstable", "m3.reach.p.unsure"]) known(k);
});

test("why there's no comparison", () => {
  eq(M.noComparison([ses({ w: null })]), "no_watts");
  eq(M.noComparison([ses({ ev: ev(ok, { ok: false, why: "graphics_unknown" }) })]), "graphics");
  eq(M.noComparison([ses({ ev: ev(ok, { ok: false, why: "graphics_unknown" }) }), ses()]), "few");
});

test("a late answer for another game, priority or target is never shown", () => {
  const view = M.viewKey(570, "equilibrado", 60);
  eq(M.current(view, { appid: 570, goal: "equilibrado", fps: 60 }, 3, 3), true);
  eq(M.current(view, { appid: 730, goal: "equilibrado", fps: 60 }, 3, 3), false, "another game");
  eq(M.current(view, { appid: 570, goal: "bateria", fps: 60 }, 3, 3), false, "another priority");
  eq(M.current(view, { appid: 570, goal: "equilibrado", fps: 40 }, 3, 3), false, "another target");
  eq(M.current(view, { appid: 570, goal: "equilibrado", fps: 60 }, 2, 3), false, "a newer request is pending");
  eq(M.current(view, null, 3, 3), false, "no echo from an older backend");
});

test("comparisons and rows are identified by their sessions, not by the minute", () => {
  const c = { sids: ["s1", "s2"], trace: { a: "2026-12-21 13:39", b: "2026-12-21 13:39", context: {} } } as unknown as M.Observed;
  eq(M.cmpId(c), "s1~s2");
  const a = ses({ at: "2026-12-21 13:39", sid: "x1" }), b = ses({ at: "2026-12-21 13:39", sid: "x2" });
  eq([M.rowId(a), M.rowId(b)], ["ses:x1", "ses:x2"], "two sessions saved in the same minute stay apart");
  eq(M.rowId({ kind: "crash", at: "2026-12-21 13:39", min: 1 }), "crash:2026-12-21 13:39");
});

test("every Measure text exists in both languages", () => {
  for (const k of ES) if (k.startsWith("m3.") || k.startsWith("r.")) known(k);
  for (const k of EN) if (k.startsWith("m3.") || k.startsWith("r.")) if (!ES.has(k)) throw new Error(`only in en: ${k}`);
});

test("a failed refresh keeps the last good data of the view, marked, and recovering clears the mark", () => {
  const k = M.viewKey(570, "equilibrado", 60), other = M.viewKey(730, "equilibrado", 60);
  let s: M.Slot<string> | null = null;
  s = M.settle(s, k, { ok: false });
  eq(s, { key: k, err: true }, "nothing loaded yet: an error");
  s = M.settle(s, k, { ok: true, d: "v1", at: 1 });
  eq(s, { key: k, d: "v1", at: 1 });
  s = M.settle(s, k, { ok: false });
  eq(s, { key: k, d: "v1", at: 1, stale: true }, "kept and marked as not updated");
  s = M.settle(s, k, { ok: false });
  eq(s.stale && s.d, "v1", "still the last good one");
  s = M.settle(s, k, { ok: true, d: "v2", at: 2 });
  eq(s, { key: k, d: "v2", at: 2 }, "recovered: the mark is gone");
  eq(M.settle(s, other, { ok: false }), { key: other, err: true }, "another game's data is never kept");
});

test("comparisons are shown only against the history they come from", () => {
  const c = (a: string, b: string) => ({ sids: [a, b], trace: { a, b, context: {} } }) as unknown as M.Observed;
  const hist = [ses({ sid: "s1" }), ses({ sid: "s2" })];
  eq(M.linked([c("s1", "s2"), c("s2", "s3")], hist).map(M.cmpId), ["s1~s2"], "s3 isn't in this history");
  eq(M.linked([c("s0", "s2")], hist, ["s0", "s1", "s2"]).map(M.cmpId), ["s0~s2"], "older than the 12 shown");
  eq(M.linked([c("s1", "s2")], []), [], "no history: none");
});

test("fit to compare isn't a pair: the no-pair case is told apart", () => {
  const fit = ses({ ev: ev() });
  eq(M.noComparison([fit, { ...fit, sid: "b" }]), "no_pair");
  eq(M.noComparison([fit]), "few");
  known("m3.diff.none.noPair");
  known("m3.stale.ses");
  known("m3.stale.ev");
});

test("a missed target shows the exact reading, not a rounded one", () => {
  eq(M.rowWarn(ses({ fps: 58.1, tgt: 60, reached: false }))?.vars?.fps, 58.1);
});

// What the backend really gives (tests/test_power_view.py), told in both languages
const LIM = JSON.parse(readFileSync(new URL("./fixtures/power_limits.json", import.meta.url), "utf8")) as Record<string, M.Limits>;
const text = (f: string) => Object.fromEntries([...readFileSync(new URL(f, import.meta.url), "utf8").matchAll(/^\s*("[^"]+"): (".*"),$/gm)].map((m) => [JSON.parse(m[1]), JSON.parse(m[2])]));
const DICT = { es: text("../../src/i18n/es.ts"), en: text("../../src/i18n/en.ts") };
const say = (lang: "es" | "en", l: M.Line | null) => {
  if (!l) return null;
  const s = (DICT[lang][l.key] as string).replace(/\{(\w+)\}/g, (_, k) => String(l.vars?.[k] ?? `{${k}}`));
  if (s.includes("{")) throw new Error(`something's missing in ${l.key}: ${s}`);
  return s;
};

test("15 W isn't enough and 17 W is: proven stable, and nowhere else", () => {
  const v = M.limitsView(LIM.stable)!;
  eq([v.tone, say("es", v.head), say("en", v.head)], ["ok", "Menor límite estable probado: 17 W", "Lowest limit proven stable: 17 W"]);
  eq([say("es", v.why)!.includes("(15 W) se quedó corto"), say("en", v.why)!.includes("(15 W) fell short"), v.control], [true, true, null]);
  eq(say("en", v.rows[0].line), "fell short (2 of 2)");
  eq(v.rows.map((r) => [r.w, say("es", r.line)]), [[15, "se quedó corto (2 de 2)"], [17, "mantuvo el objetivo (2 de 2)"]]);
  eq(Object.keys(LIM).filter((k) => M.limitsView(LIM[k])!.tone === "ok"), ["external_known", "manual", "stable"]);
});

test("with nothing that fell short below, or only once, it's the lowest measured and no more", () => {
  for (const k of ["measured", "once"]) {
    const v = M.limitsView(LIM[k])!;
    eq([v.tone, say("es", v.head), say("en", v.head)], ["no", "Menor límite medido: 17 W", "Lowest limit measured: 17 W"], k);
    eq(v.why!.key, "m3.pl.measured.why");
  }
  eq(M.limitsView({ ...LIM.measured, floor: true })!.why!.key, "m3.pl.measured.floor");
  // "stable" without what proves it is never told as such
  eq(M.limitsView({ ...LIM.stable, highest_failed: null })!.head.key, "m3.pl.measured");
});

test("the one that fell short is told as such, and isn't what proves it when there's a step in between", () => {
  const v = M.limitsView(LIM.smaller_step)!;
  eq([LIM.smaller_step.highest_failed, v.tone, say("es", v.head), say("en", v.head)], [15, "no", "Menor límite medido: 17 W", "Lowest limit measured: 17 W"]);
  eq([v.why!.key, v.rows], ["m3.pl.measured.why", M.limitsView(LIM.stable)!.rows]);
});

test("without evidence, or in another context, no limit is named", () => {
  for (const k of ["nothing", "changed", "unknown", "unconfirmed", "short", "external"]) {
    const v = M.limitsView(LIM[k])!;
    eq([v.head.vars, v.why], [undefined, null], k);
  }
  eq(["nothing", "changed", "unknown", "short"].map((k) => M.limitsView(LIM[k])!.head.key), ["m3.pl.nothing", "m3.pl.nothing", "m3.pl.context_unknown", "m3.pl.short"]);
  eq([M.limitsView(null), M.limitsView(undefined)], [null, null], "an older backend, or it couldn't be worked out");
  eq(M.limitsView({ ...LIM.nothing, state: "newer" })!.head.key, "m3.pl.nothing", "a state it doesn't know");
});

test("a lower limit that held too: the one over it isn't told as the lowest measured, but that they contradict each other", () => {
  eq([LIM.held_under.state, LIM.held_under.lowest_measured], ["measured", 17]); // (the backend's: 13 held, 15 fell short, 17 held)
  for (const l of [LIM.held_under, { ...LIM.held_under, floor: true }, LIM.contradiction]) {
    const v = M.limitsView(l)!;
    eq([v.tone, v.why, say("es", v.head), say("en", v.head)], ["warn", null, "Tus partidas se contradicen: con menos vatios bastó y con más no. Todavía no concluyo nada.",
      "Your sessions contradict each other: fewer watts were enough and more weren't. I'm not concluding anything yet."]);
  }
  eq(M.limitsView(LIM.held_under)!.rows.map((r) => [r.w, say("es", r.line), say("en", r.line)]), [[13, "mantuvo el objetivo (2 de 2)", "held the target (2 of 2)"],
    [15, "se quedó corto (2 de 2)", "fell short (2 of 2)"], [17, "mantuvo el objetivo (2 de 2)", "held the target (2 of 2)"]], "what was played is told as it was");
  // once isn't held, nor is one over it a lower one
  for (const other of [{ limit: 13, state: "held_once", met: 1, missed: 0 }, { limit: 19, state: "holds", met: 2, missed: 0 }])
    eq(M.limitsView({ ...LIM.held_under, tried: [other, ...LIM.stable.tried] })!.head, { key: "m3.pl.measured", vars: { w: 17 } }, other.state);
});

test("all of them fall short is only told when each one does, as it stands: with one in doubt, it's not confirmed", () => {
  for (const k of ["doubt_under", "doubt_over"]) for (const state of ["short", "out_of_reach"]) {
    const v = M.limitsView({ ...LIM[k], state })!;
    eq([v.tone, v.why, say("es", v.head), say("en", v.head)], ["no", null, "Sin confirmar: aún no hay pruebas suficientes para asegurar que un límite mantiene el objetivo.",
      "Not confirmed: there is not enough evidence yet to say that a power limit holds the target."], `${k}, ${state}`);
  }
  // two in a row did agree, and its row says how many held: what's above doesn't deny it
  eq([LIM.doubt_under.tried[0], LIM.doubt_over.tried[1]].map((x) => [x.limit, x.met, x.missed]), [[15, 2, 1], [17, 3, 2]]);
  eq([M.limitsView(LIM.doubt_under)!.rows[0], M.limitsView(LIM.doubt_over)!.rows[1]].map((r) => [say("es", r.line), say("en", r.line)]),
    [["las partidas no coinciden: lo mantuvo en 2 de 3", "sessions don't agree: 2 of 3 held it"], ["las partidas no coinciden: lo mantuvo en 3 de 5", "sessions don't agree: 3 of 5 held it"]]);
  // the same text where the search itself says so: held once
  eq([M.limitsView(LIM.unconfirmed)!.head, M.limitsView(LIM.unconfirmed)!.tone], [M.limitsView(LIM.doubt_under)!.head, "no"]);
  const blind = { limit: 17, state: "smoothness_unknown", met: 0, missed: 0 };
  eq(M.limitsView({ ...LIM.short, tried: [...LIM.short.tried, blind] })!.head.key, "m3.pl.unconfirmed", "nobody could see whether it held");
  const once = { limit: 13, state: "failed_once", met: 0, missed: 1 };
  for (const state of ["short", "out_of_reach"]) {
    const v = M.limitsView({ ...LIM.short, state, tried: [once, ...LIM.short.tried] })!;
    eq([v.tone, v.head.key], ["warn", "m3.pl.short"], state);
    // five that held and then two that didn't: it falls short by now, and its row says how many, which what's above doesn't deny
    const five = M.limitsView({ ...LIM.short, state, tried: [{ limit: 15, state: "fails", met: 5, missed: 2 }] })!;
    eq([five.tone, five.why, say("es", five.head), say("en", five.head)], ["warn", null, "Según los resultados actuales, todos los límites probados se quedan cortos.",
      "Based on current results, all tested power limits fall short."], state);
    eq([five.rows.length, say("es", five.rows[0].line), say("en", five.rows[0].line)], [1, "se quedó corto (2 de 7)", "fell short (2 of 7)"]);
  }
});

test("in other hands it says whose, and what's known stays", () => {
  eq(["manual", "external", "external_known", "auto_tdp"].map((k) => M.limitsView(LIM[k])!.control!.key), ["m3.pl.c.manual", "m3.pl.c.external", "m3.pl.c.external", "m3.pl.c.auto_tdp"]);
  eq(M.limitsView(LIM.manual)!.head, M.limitsView(LIM.stable)!.head);
});

test("a row's watts are never told apart from their unit, however long what's beside them", () => {
  for (const lang of ["es", "en"] as const) eq(say(lang, { key: "m3.pl.row", vars: { w: 17 } }), "17\u00a0W", lang);
});

test("every text it can give is in both languages", () => {
  const t0 = { limit: 9, met: 1, missed: 1 };
  for (const state of ["stable", "measured", "unconfirmed", "short", "out_of_reach", "contradiction", "unverified", "nothing", "context_unknown", "generated", "fps_pending"])
    for (const control of [null, "auto_tdp", "external", "auto_unknown", "manual", "limit_pending", "no_control"]) {
      const tried = ["holds", "fails", "held_once", "failed_once", "mixed", "unclear", "smoothness_unknown", "newer"].map((s) => ({ ...t0, state: s }));
      const v = M.limitsView({ ...LIM.stable, state, control, tried })!;
      eq([v.rows.length, !v.control], [7, !control]);
      for (const l of [v.head, v.why, v.control, ...v.rows.map((r) => r.line)]) for (const lang of ["es", "en"] as const) say(lang, l);
    }
  for (const k of ["title", "row", "foot", "stale", "err", "measured.floor"]) known(`m3.pl.${k}`);
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
