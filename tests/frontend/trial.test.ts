// The controlled trial's screens (src/trial.ts, block U2.3; docs/design/u2 screens 10–23). Run: node
// --experimental-strip-types tests/frontend/trial.test.ts (CI: the frontend job). Every state of the engine
// (py_modules/advisor/trial.py) gets its screen; every text exists in both languages with all its values.
import { readFileSync } from "node:fs";
import * as TR from "../../src/trial.ts";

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
function ok(c: unknown, msg = "") {
  if (!c) throw new Error(msg || "expected true");
}

// both languages' texts, key → text
const texts = (f: string) =>
  new Map([...readFileSync(new URL(f, import.meta.url), "utf8").matchAll(/^\s*"([^"]+)":\s*"((?:[^"\\]|\\.)*)"/gm)].map((m) => [m[1], m[2]]));
const ES = texts("../../src/i18n/es.ts"), EN = texts("../../src/i18n/en.ts");

/** Every text of a screen exists in both languages and has each of its {values} (the game's name is always given). */
function complete(m: TR.Model | null) {
  if (!m) return;
  const all: TR.Txt[] = [];
  const add = (x: TR.Txt | null | undefined) => x && all.push(x);
  [m.title, m.chip, m.line, m.lead, ...m.body, ...m.small, ...m.actions.map((a) => a.label)].forEach(add);
  m.rows.forEach(([k, v]) => (add(k), add(v)));
  if (m.wait) (add(m.wait.title), add(m.wait.body));
  if (m.extra) (add(m.extra.title), add(m.extra.body));
  if (m.result) {
    m.result.tiles.forEach((x) => add(x.label));
    m.result.rows.forEach(([k]) => add(k));
    m.result.dates.forEach(add);
    add(m.result.conf);
    add(m.result.note);
  }
  for (const x of all) {
    for (const [lang, T] of [["es", ES], ["en", EN]] as const) {
      const s = T.get(x.k);
      if (s == null) throw new Error(`missing text ${x.k} (${lang})`);
      for (const [, v] of s.matchAll(/\{(\w+)\}/g)) {
        if (v === "game") continue;
        const val = x.v?.[v];
        if (val === undefined || val === null || val === "") throw new Error(`${x.k} (${lang}) without {${v}}`);
      }
    }
  }
}
const text = (m: TR.Model | null) => JSON.stringify(m);
const acts = (m: TR.Model | null) => (m?.actions ?? []).map((a) => a.id);

const offer: TR.Offer = { ok: true, why: null, note: null, mode: "auto", graphics: "opaque", owner: "steam", range: [3, 15], step: 1, current: 15 };
const restore0 = { result: null, value: null, refused: 0, auto_stopped: false, why: null };
function tv(o: Partial<TR.TrialView> = {}): TR.TrialView {
  return {
    id: "t1", state: "armed_1", mode: "auto", graphics: "opaque", confidence: "low", scene: "puente norte",
    next_session: 1, limit_a: null, limit_b: null, expires: 1, why: null, session_a: null, session_b: null,
    result: null, original: null, restore: { ...restore0 }, last_restore: null, remind: false, live: null, ...o,
  };
}
const sA = { at: "2026-12-20 18:05", sid: "a", limit: 15, win_min: 12, fps: 40, w: 14.2, ok: true };
const two = { limit_a: 15, limit_b: 12, session_a: sA, next_session: 2 as const };
const live = (o: Partial<TR.TrialLive> = {}): TR.TrialLive =>
  ({ n: 1, valid_s: 180, needed_s: 600, limit: 15, moved: false, cut: null, started: true, ...o });

// ---------- start
test("no trial: the entry, or why not (screen 22), or the manual variants (screen 23)", () => {
  const m = TR.model(null, offer);
  eq(m?.id, "entry");
  eq(acts(m), ["start"]);
  complete(m);
  for (const why of ["no_telemetry", "shortcut", "no_power_control", "no_read_back", "store", "weird"]) {
    const n = TR.model(null, { ok: false, why });
    eq(n?.id, "22", why);
    eq(acts(n), [], `${why}: nothing to start`);
    complete(n);
  }
  const pdc = TR.model(null, { ...offer, mode: "manual", note: "panel", owner: "panel" });
  eq(pdc?.id, "23");
  ok(text(pdc).includes("tr.man.who\""), "Panel de Control: the player sets the limit there");
  complete(pdc);
  const steam = TR.model(null, { ...offer, mode: "manual", note: "profile_not_ours" });
  eq(steam?.id, "23");
  ok(text(steam).includes("tr.man.whoSteam"), "a Steam profile SweetSpot doesn't keep: set in Steam, never written");
  complete(steam);
  eq(TR.model(null, null), null, "no answer yet: nothing");
});

test("session 1 prepared and being played (screen 12): valid time only from the confirmed window", () => {
  const armed = TR.model(tv(), offer);
  eq(armed?.id, "armed_1");
  eq(acts(armed), ["cancel"]);
  complete(armed);
  const warming = TR.model(tv({ state: "active_1", live: live({ valid_s: 0, started: false, limit: null }) }), offer);
  eq(warming?.id, "12");
  ok(text(warming).includes("tr.v.checking"), "the limit isn't called checked before it is read");
  ok(text(warming).includes("tr.s1.notYet"));
  eq(warming?.rows[1][1], { k: "tr.v.valid", v: { n: 0, m: 10 } });
  complete(warming);
  const three = TR.model(tv({ state: "active_1", live: live() }), offer);
  eq(three?.rows[0][1], { k: "tr.v.checked", v: { w: 15 } });
  eq(three?.rows[1][1], { k: "tr.v.valid", v: { n: 3, m: 10 } });
  eq(three?.chip?.k, "tr.chip.s1");
  eq(three?.line, { k: "tr.line.scene", v: { scene: "puente norte" } });
  complete(three);
  const ten = TR.model(tv({ state: "active_1", live: live({ valid_s: 640 }) }), offer);
  ok(text(ten).includes("tr.s1.enough"));
});

test("session 1 without enough evidence: it doesn't count, it can be prepared again (nothing changed)", () => {
  for (const why of ["window_short", "window_coverage", "no_window", "cut", "other_game", "short", "few_samples", "a:short", "invalid"]) {
    const m = TR.model(tv({ state: "ready_1", why }), offer);
    eq(m?.id, "ready_1", why);
    eq(acts(m), ["prepare1", "cancel"], why);
    ok(m!.body[0].k !== "tr.why.invalid" || why === "invalid", `${why} has its own reason`);
    complete(m);
  }
});

test("prepare session 2 (screen 13): limit, what arms it, the original kept; the picker below the first limit", () => {
  const m = TR.model(tv({ state: "ready_2", ...two }), offer);
  eq(m?.id, "13");
  eq(acts(m), ["prepare2", "cancel"]);
  eq(m?.line, { k: "tr.line.s1", v: { min: 12, fps: 40, w: 14.2 } });
  eq(m?.limitPick, { min: 3, max: 14, value: 12 });
  complete(m);
  const noLower = TR.model(tv({ state: "ready_2", ...two, limit_a: 3, limit_b: 3, why: "limit_b" }), offer);
  ok(text(noLower).includes("tr.s2.noLower"));
  complete(noLower);
  const man = TR.model(tv({ state: "ready_2", ...two, mode: "manual", limit_b: null }), { ...offer, mode: "manual" });
  eq(man?.limitPick, null, "manual: the player sets the second limit, nothing to pick");
  ok(text(man).includes("tr.s2.prepMan"));
  complete(man);
});

test("session 2: armed, applying (screen 14) and confirmed (screen 15)", () => {
  const armed = TR.model(tv({ state: "armed_2", ...two }), offer);
  eq(armed?.id, "armed_2");
  complete(armed);
  const ap = TR.model(tv({ state: "applying", ...two, original: 15 }), offer);
  eq(ap?.id, "14");
  eq(ap?.wait?.title, { k: "tr.ap.wait", v: { b: 12 } });
  eq(ap?.actions[0].label, { k: "tr.cancelBack", v: { a: 15 } }, "cancel says it asks for the original back");
  ok(!text(ap).includes("tr.v.confirmed"), "nothing confirmed while applying");
  complete(ap);
  const act = TR.model(tv({ state: "active_2", ...two, live: live({ n: 2, valid_s: 120, limit: 12 }) }), offer);
  eq(act?.id, "15");
  eq(act?.rows.map((r) => r[1]), [{ k: "tr.v.confirmed", v: { w: 12 } }, { k: "tr.v.end", v: { a: 15 } }, { k: "tr.v.valid", v: { n: 2, m: 10 } }]);
  eq(act?.line, { k: "tr.line.temp", v: { b: 12, a: 15 } });
  complete(act);
});

// ---------- recovery and restoration
test("restore pending (screen 16): never announced before it is read back; another controller: waits, way out", () => {
  const m = TR.model(tv({ state: "restore_pending", ...two }), offer);
  eq(m?.id, "16");
  eq(m?.wait?.title, { k: "tr.back.wait", v: { a: 15 } });
  ok(!/restored|okT|backOk|confirmed/.test(text(m)), "no 'restored' before Steam confirms");
  eq(acts(m), ["ack"]);
  complete(m);
  for (const why of ["panel", "owner"]) {
    const o = TR.model(tv({ state: "restore_pending", ...two, restore: { ...restore0, why } }), offer);
    eq(acts(o), ["ack", "keep"], why);
    eq(o?.tone, "warn");
    complete(o);
  }
  const folded = TR.model(tv({ state: "restore_pending", ...two }), offer, true);
  eq(folded?.id, "16", "'Entendido' folds the card, the notice stays until it is settled");
  eq(acts(folded), []);
  ok(folded?.wait != null);
  const foldedOwner = TR.model(tv({ state: "restore_pending", ...two, restore: { ...restore0, why: "panel" } }), offer, true);
  eq(acts(foldedOwner), ["keep"], "the manual way out stays");
});

test("restore when the game opens (screen 17): not a failure", () => {
  const m = TR.model(tv({ state: "restore_on_launch", ...two, restore: { ...restore0, why: "launch" } }), offer);
  eq(m?.id, "17");
  eq(m?.tone, "info");
  eq(m?.wait?.body, { k: "tr.launch.wait", v: { a: 15 } });
  complete(m);
});

test("restore refused (screen 18): original, current, retry, set it yourself; stopped after the automatic ones", () => {
  const m = TR.model(tv({ state: "restore_failed", ...two, restore: { ...restore0, value: 12, refused: 1 } }), offer);
  eq(m?.id, "18");
  eq(m?.tone, "bad");
  eq(m?.rows, [[{ k: "tr.k.orig" }, { k: "tr.v.w", v: { w: 15 } }], [{ k: "tr.k.nowRead" }, { k: "tr.v.w", v: { w: 12 } }]]);
  eq(acts(m), ["retry", "keep"]);
  eq(m?.small, [{ k: "tr.fail.manual", v: { a: 15 } }]);
  complete(m);
  const unread = TR.model(tv({ state: "restore_failed", ...two, restore: { ...restore0, value: null, refused: 3, auto_stopped: true } }), offer);
  ok(text(unread).includes("tr.v.unknown"), "the current value only when it is known");
  eq(unread?.body[0], { k: "tr.fail.stopped", v: { n: 3 } });
  complete(unread);
  // nothing was sent (it can't be put back safely): nobody refused it, and a limit the console doesn't take isn't advised
  for (const [why, body] of [["range", { k: "tr.fail.range", v: { a: 15 } }], ["value", { k: "tr.fail.value" }]] as const) {
    const held = TR.model(tv({ state: "restore_failed", ...two, restore: { ...restore0, value: 12, refused: 0, why } }), offer);
    eq(held?.body, [body]);
    eq(held?.small, []);
    eq(acts(held), ["retry", "keep"]);
    complete(held);
  }
  eq([TR.whyKey("range"), TR.offerKey("range")], ["tr.why.range", "tr.off.range"]);
  // the refused notice can't be folded away
  eq(TR.model(tv({ state: "restore_failed", ...two, restore: { ...restore0, value: 12 } }), offer, true)?.id, "18");
});

test("after a power-off (screen 19): checked on the way back; session 2 repeated or not now", () => {
  const cut = { state: "ready_2", ...two, why: "cut", session_b: { ok: false, why: "cut" } };
  const back = TR.model(tv({ ...cut, last_restore: { original: 15, result: "restored", value: 12, verified: 15 } }), offer);
  eq(back?.id, "19");
  eq(back?.chip, { k: "tr.chip.backOk", v: { a: 15 }, tone: "ok" });
  eq(back?.wait?.title, { k: "tr.off2.okT", v: { a: 15 } });
  eq(acts(back), ["prepare2", "ack"]);
  complete(back);
  // the player's own value since: kept, said so, never called restored
  const kept = TR.model(tv({ ...cut, last_restore: { original: 15, result: "changed", value: 10 } }), offer);
  eq(kept?.wait?.title.k, "tr.off2.keptT");
  ok(!text(kept).includes("tr.chip.backOk"));
  complete(kept);
  // "Ahora no": the repeat screen
  eq(TR.model(tv({ ...cut, last_restore: { result: "restored", verified: 15 } }), offer, true)?.id, "21");
});

// ---------- results and the states without enough evidence
test("session 2 discarded (screen 21): repeat only session 2; the reason from the engine", () => {
  const reasons: [string, string][] = [
    ["differs:plugged", "tr.why.differs.plugged"], ["refused", "tr.why.refused"], ["changed", "tr.why.changed"],
    ["not_applied", "tr.why.not_applied"], ["voided", "tr.why.voided"], ["window_short", "tr.why.window_short"],
    ["window_coverage", "tr.why.window_coverage"], ["not_lower", "tr.why.not_lower"], ["other_game", "tr.why.other_game"],
    ["session_1_missing", "tr.why.session_1_missing"], ["b:no_watts", "r.no_watts"], ["changed:build", "tr.why.differs.build"],
    ["changed:fps_limit", "tr.why.differs.fps_limit"], ["pending", "tr.why.pending"], ["context", "tr.why.context"],
    ["trial:a:not_valid", "tr.why.invalid"], ["differs:plugged,differs:goal", "tr.why.differs.plugged"],
  ];
  for (const [why, key] of reasons) {
    const m = TR.model(tv({ state: "ready_2", ...two, session_b: { ok: false, why }, last_restore: { result: "restored", verified: 15 } }), offer);
    eq(m?.id, "21", why);
    eq(m?.body[0].k, key, why);
    eq(acts(m), ["prepare2", "cancel"]);
    complete(m);
  }
  const kept = TR.model(tv({ state: "ready_2", ...two, session_b: { ok: false, why: "changed" }, last_restore: { result: "changed", value: 10 } }), offer);
  eq(kept?.line, { k: "tr.line.kept", v: { v: 10 } }, "the player's value is said as theirs");
});

const result: TR.TrialResult = {
  comparable: true, confidence: "low", limit: [15, 12], w: [14.2, 11.8], fps: [40, 39], low: [35, 33],
  delta_w: -2.4, delta_fps: -1, trace: { a: "2026-12-20 18:05", b: "2026-12-21 19:40", window_min: 10 },
};
test("result (screen 20): numbers first, both sessions, an observation; low confidence says what was confirmed", () => {
  const done = tv({ state: "done", ...two, session_b: { at: "2026-12-21 19:40", ok: true, limit: 12 }, result,
    restore: { ...restore0, result: "restored", value: 15 } });
  const m = TR.model(done, offer);
  eq(m?.id, "20");
  eq(m?.result?.tiles.map((t) => [t.big, t.label.k, t.sub]), [
    ["17\u00a0%", "tr.res.less", "14.2 → 11.8 W"], ["−1", "tr.res.fps", "40 → 39"], ["−2", "tr.res.low", "35 → 33"],
  ]);
  eq(m?.result?.rows.map((r) => r[0].k), ["tr.res.kLimit", "tr.res.kApu", "tr.res.kFps", "tr.res.kLow"]);
  eq(m?.result?.conf, { k: "tr.res.confLow", v: { scene: "puente norte", n: 10 } });
  eq(acts(m), ["close"]);
  ok(!/best|recom|apply/i.test(JSON.stringify(m?.actions)), "no advice, nothing to apply");
  complete(m);
  const es = TR.model(done, offer, false, (n) => n.toLocaleString("es", { maximumFractionDigits: 1 }));
  eq(es?.result?.tiles[0].sub, "14,2 → 11,8 W", "decimal comma in Spanish, numbers with their unit");
  const hi = TR.model({ ...done, scene: null, result: { ...result, confidence: "high", low: [null, null] } }, offer);
  eq(hi?.result?.conf.k, "tr.res.confHigh");
  eq(hi?.result?.tiles.length, 2, "no low FPS tile without low FPS");
  complete(hi);
  const lowNoScene = TR.model({ ...done, scene: null }, offer);
  eq(lowNoScene?.result?.conf.k, "tr.res.confLowNo", "no scene named: never an empty «»");
  complete(lowNoScene);
  const more = TR.model({ ...done, result: { ...result, w: [10, 11] } }, offer);
  eq(more?.result?.tiles[0].label.k, "tr.res.more", "more power is said as more, never hidden");
  // closed: the entry again (a new comparison can start)
  eq(TR.model(done, offer, true)?.id, "entry");
});

test("ended without a result: cancelled, expired, done without a comparable pair; manual reminder", () => {
  const c = TR.model(tv({ state: "cancelled" }), offer);
  eq(c?.id, "end");
  eq(c?.title.k, "tr.end.cancelled");
  complete(c);
  const x = TR.model(tv({ state: "expired", ...two, why: "changed:goal" }), offer);
  eq(x?.title.k, "tr.end.expired");
  eq(x?.body[0].k, "tr.why.differs.goal");
  complete(x);
  const d = TR.model(tv({ state: "done", ...two, result: { comparable: false } }), offer);
  eq(d?.id, "end", "a done trial with no comparable pair shows no numbers");
  complete(d);
  const man = TR.model(tv({ state: "done", mode: "manual", remind: true, ...two, result,
    session_b: { ok: true, at: "2026-12-21 19:40" }, restore: { ...restore0, result: "nothing_written" } }), offer);
  eq(man?.id, "20");
  ok(text(man).includes("tr.res.remind"), "manual: remind the player to put their own limit back");
  ok(!text(man).includes("tr.line.limitOk"), "nothing written: never 'your limit is back'");
  complete(man);
  const kept = TR.model(tv({ state: "cancelled", restore: { ...restore0, result: "kept" } }), offer);
  eq(kept?.line?.k, "tr.line.keptByYou");
});

test("every engine state has a screen, every screen is complete in both languages", () => {
  const states = ["armed_1", "active_1", "ready_1", "ready_2", "armed_2", "applying", "active_2", "restore_pending",
    "restore_on_launch", "restore_failed", "done", "cancelled", "expired"];
  for (const st of states) {
    for (const acked of [false, true]) {
      const m = TR.model(tv({ state: st, ...two, live: live() }), offer, acked);
      ok(m != null, `${st} has a screen`);
      complete(m);
      eq(TR.missing(m), [], st);
    }
  }
  eq(TR.model(tv({ state: "nonsense" }), offer), null, "an unknown state: nothing invented");
});

test("the second limit offered: below the first, in the device's range and step", () => {
  eq(TR.limitOptions({ ...offer, range: [8, 30], step: 2 }, 15), [13, 11, 9, 8], "off the step grid: the lowest still offered");
  eq(TR.limitOptions({ ...offer, range: [8, 30], step: 2 }, 16), [14, 12, 10, 8]);
  eq(TR.limitOptions({ ...offer, range: [3, 15], step: 1 }, 5), [4, 3]);
  eq(TR.limitOptions({ ...offer, range: [3, 15], step: 1 }, 3), [], "already the minimum: none");
});

test("every reason the engine and evidence.py can give has a text", () => {
  const all = [...TR.TRIAL_WHY, ...TR.DIFFERS.map((d) => `differs:${d}`), "changed:build", "changed:goal",
    "changed:target", "changed:fps_limit", "changed:source", "a:short", "b:few_samples", "trial:pair"];
  for (const w of all) {
    const k = TR.whyKey(w);
    ok(ES.has(k) && EN.has(k), `${w} → ${k}`);
  }
  for (const w of ["no_telemetry", "shortcut", "no_power_control", "no_read_back", "store", null])
    ok(ES.has(TR.offerKey(w)) && EN.has(TR.offerKey(w)), String(w));
});

test("both languages have the same trial texts with the same values", () => {
  const tr = (T: Map<string, string>) => [...T.keys()].filter((k) => k.startsWith("tr.")).sort();
  eq(tr(ES), tr(EN));
  for (const k of tr(ES)) {
    const v = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
    eq(v(ES.get(k)!), v(EN.get(k)!), k);
  }
});

// ---------- the independent review of the first version
test("manual session 2: nothing confirmed, nothing put back, only what was seen", () => {
  const man = (l: Partial<TR.TrialLive>) =>
    TR.model(tv({ state: "active_2", mode: "manual", ...two, live: live({ n: 2, ...l }) }), { ...offer, mode: "manual", note: "panel" });
  const seen = man({ limit: 11, valid_s: 120 });
  eq(seen?.id, "15m");
  eq(seen?.rows[0][1], { k: "tr.v.seen", v: { w: 11 } }, "the limit the player set, as seen");
  ok(!/tr\.v\.confirmed|tr\.v\.end|tr\.line\.temp|tr\.s2\.only|cancelBack/.test(text(seen)), "no write, no restore claimed");
  complete(seen);
  const notYet = man({ started: false, limit: null, valid_s: 0 });
  eq(notYet?.rows[0][1].k, "tr.v.notSeen");
  eq(notYet?.body[0].k, "tr.s2.setMan");
  complete(notYet);
  const steam = TR.model(tv({ state: "active_2", mode: "manual", ...two, live: live({ n: 2 }) }), { ...offer, mode: "manual", note: "profile_not_ours" });
  eq(steam?.small[0].k, "tr.res.remindSteam");
});

test("the limit put back is the original read before session 2, not session 1's", () => {
  const o = { ...two, original: 18 };
  for (const [st, extra] of [["applying", {}], ["active_2", { live: live({ n: 2, limit: 12 }) }], ["restore_pending", {}],
    ["restore_on_launch", {}], ["restore_failed", { restore: { ...restore0, value: 12 } }]] as const) {
    const m = TR.model(tv({ state: st, ...o, ...extra }), offer);
    ok(text(m).includes('"a":18') && !text(m).includes('"a":15'), `${st}: 18, never 15`);
  }
});

test("only a value read back is 'confirmed'; the player's choices are said as theirs", () => {
  const fail = (lr: TR.TrialView["last_restore"]) =>
    TR.model(tv({ state: "ready_2", ...two, session_b: { ok: false, why: "window_short" }, last_restore: lr }), offer);
  eq(fail(null)?.line, null, "nothing written (or manual): nothing claimed");
  eq(fail({ result: "nothing_written" })?.line, null);
  eq(fail({ result: "kept", value: 12 })?.line?.k, "tr.line.keptByYou", "'leave it as it is': never 'your limit is 15 W'");
  eq(fail({ result: "restored", value: 15, verified: 15 })?.line, { k: "tr.line.limitOk", v: { a: 15 } });
  const cut = (lr: TR.TrialView["last_restore"]) =>
    TR.model(tv({ state: "ready_2", ...two, why: "cut", session_b: { ok: false, why: "cut" }, last_restore: lr }), offer);
  eq(cut({ result: "kept", value: 12 })?.wait?.title.k, "tr.off2.leftT", "after a power-off: left as it was, not 'nothing needed'");
  eq(cut({ result: "kept", value: 12 })?.wait?.icon, "clock", "no check mark when nothing was confirmed");
  eq(cut(null)?.wait?.title.k, "tr.off2.noneT");
  // a finished trial: the value read back by its own restore
  const done = TR.model(tv({ state: "cancelled", ...two, restore: { ...restore0, result: "restored", value: 15 } }), offer);
  eq(done?.line, { k: "tr.line.limitOk", v: { a: 15 } });
  const kept = TR.model(tv({ state: "cancelled", ...two, restore: { ...restore0, result: "changed", value: 10 } }), offer);
  eq(kept?.line, { k: "tr.line.kept", v: { v: 10 } });
});

test("a session the engine already knows won't count says so while it is played", () => {
  for (const st of ["active_1", "active_2"]) {
    const moved = TR.model(tv({ state: st, ...two, live: live({ moved: true, valid_s: 700 }) }), offer);
    eq(moved?.body.map((b) => b.k), ["tr.live.lost", "tr.live.moved"], st);
    eq(moved?.rows[0][1].k, "tr.v.moved", `${st}: never 'confirmed' once it moved`);
    ok(!text(moved).includes("tr.v.end"), `${st}: no promise to put 15 W back once someone else moved it`);
    ok(!/enough/.test(text(moved)), `${st}: never 'you have 10 minutes'`);
    complete(moved);
    const other = TR.model(tv({ state: st, ...two, live: live({ cut: "other_game", valid_s: 700 }) }), offer);
    eq(other?.body.map((b) => b.k), ["tr.live.lost", "tr.why.other_game"], st);
    complete(other);
  }
});

test("a launch of session 2 skipped since: the current reason, not the old one", () => {
  for (const why of ["pending", "context"]) {
    const prep = TR.model(tv({ state: "ready_2", ...two, why }), offer);
    eq(prep?.id, "13");
    eq(prep?.body.slice(0, 2).map((b) => b.k), ["tr.s2.skipped", `tr.why.${why}`], why);
    complete(prep);
    const rep = TR.model(tv({ state: "ready_2", ...two, why, session_b: { ok: false, why: "window_short" } }), offer);
    eq(rep?.body.map((b) => b.k), ["tr.s2.skipped", `tr.why.${why}`], `${why}: over session 2's old reason`);
  }
  // the second limit: at the device's lowest, or the player's own limit lowered since session 1
  const lowest = TR.model(tv({ state: "ready_2", ...two, limit_a: 3, limit_b: 3, why: "limit_b" }), offer);
  ok(text(lowest).includes("tr.s2.noLower"));
  const player = TR.model(tv({ state: "ready_2", ...two, why: "limit_b" }), offer);
  eq(player?.body[1], { k: "tr.s2.playerLower", v: { b: 12 } }, "the player lowered theirs: not 'the console's minimum'");
  complete(player);
});

test("folding a restore waiting on another controller keeps how to set it by hand", () => {
  const m = TR.model(tv({ state: "restore_pending", ...two, original: 15, restore: { ...restore0, why: "panel" } }), offer, true);
  eq(m?.small.map((x) => x.k), ["tr.back.keepNote"]);
  eq(acts(m), ["keep"]);
});

test("expired says what ended session 1; reminders per manual variant", () => {
  const seven = TR.model(tv({ state: "expired", ...two, why: "cut", session_b: { ok: false, why: "cut" } }), offer);
  eq(seven?.body[0].k, "tr.why.expired", "7 days (the engine sets no reason): not session 2's");
  const build = TR.model(tv({ state: "expired", ...two, why: "changed:build" }), offer);
  eq(build?.body[0].k, "tr.why.differs.build");
  const done = (note: string) => TR.model(tv({ state: "done", mode: "manual", remind: true, ...two, result: { comparable: false } }),
    { ...offer, mode: "manual", note });
  eq(done("panel")?.small[0].k, "tr.res.remind");
  eq(done("profile_not_ours")?.small[0].k, "tr.res.remindSteam");
});

// ---------- Codex review of #77 at 8775899
/** A text as the player reads it, in one language (the game's name filled in). */
function said(x: TR.Txt, T: Map<string, string>) {
  return T.get(x.k)!.replace(/\{(\w+)\}/g, (_, v) => (v === "game" ? "Lumen Drift" : String(x.v?.[v])));
}

test("1. cancelling a manual session 2: no restore promised, the player reminded by the trial's controller", () => {
  for (const owner of ["panel", "steam"]) {
    const t = tv({ state: "active_2", mode: "manual", owner, ...two, live: live({ n: 2, limit: 11 }) });
    const q = TR.cancelText(t);
    eq(q.k, owner === "panel" ? "tr.cancelQ.man" : "tr.cancelQ.manSteam", owner);
    for (const [lang, T] of [["es", ES], ["en", EN]] as const) {
      const txt = said(q, T);
      ok(!/compruebo|check it|pido volver|ask for .* back/i.test(txt), `${owner} ${lang}: no restore promised: ${txt}`);
      ok(owner === "panel" ? /Panel de Control/.test(txt) && /Auto-TDP/.test(txt) : /Steam/.test(txt), `${owner} ${lang}`);
    }
    // the controller the trial was made with, even if the offer says otherwise now
    const m = TR.model(t, { ...offer, mode: "manual", note: owner === "panel" ? "profile_not_ours" : "panel" });
    eq(m?.small[0].k, owner === "panel" ? "tr.res.remind" : "tr.res.remindSteam", `${owner}: by the trial's owner`);
    eq(acts(m), ["cancel"]);
    eq(m?.actions[0].label.k, "tr.cancel");
    // cancelled or cut: the reminder stays on the ended screen and the repeat screen
    const end = TR.model(tv({ state: "cancelled", mode: "manual", owner, remind: true, ...two, restore: { ...restore0, result: "nothing_written" } }), offer);
    eq(end?.small.map((x) => x.k), [owner === "panel" ? "tr.res.remind" : "tr.res.remindSteam"], `${owner} cancelled`);
    eq(end?.line, null, "nothing written: nothing claimed about the limit");
    const cut = TR.model(tv({ state: "ready_2", mode: "manual", owner, remind: true, ...two, why: "cut", session_b: { ok: false, why: "cut" } }), offer);
    eq(cut?.wait?.title.k, "tr.off2.manT", `${owner}: after a power-off nothing was checked`);
    ok(cut!.small.some((x) => x.k.startsWith("tr.res.remind")), `${owner} cut: reminded`);
    complete(end);
    complete(cut);
  }
  // automatic: the dialog says what the engine will do
  eq(TR.cancelText(tv({ state: "active_2", ...two, original: 15, live: live({ n: 2 }) })), { k: "tr.cancelQ.back", v: { a: 15 } });
  eq(TR.cancelText(tv({ state: "armed_1" })).k, "tr.cancelQ.body");
});

test("2. a limit moved during automatic session 2: the player's setting respected, read before restoring", () => {
  const t = tv({ state: "active_2", ...two, original: 15, live: live({ n: 2, limit: 12, moved: true, valid_s: 300 }) });
  const m = TR.model(t, offer)!;
  eq(m.line?.k, "tr.line.moved");
  eq(m.title, { k: "tr.s2.titleMoved", v: { b: 12 } }, "12 W only as the limit it started with");
  eq(m.small, [{ k: "tr.s2.movedNote", v: { a: 15, b: 12 } }]);
  eq(m.actions[0].label.k, "tr.cancel", "no 'I'll ask for 15 W back' on the button");
  ok(!/tr\.line\.temp|tr\.s2\.only|cancelBack|tr\.v\.end/.test(text(m)));
  const q = TR.cancelText(t);
  eq(q, { k: "tr.cancelQ.moved", v: { a: 15, b: 12 } });
  for (const T of [ES, EN]) ok(/12\u00a0W/.test(said(q, T)) && /15\u00a0W/.test(said(q, T)), said(q, T));
  complete(m);
  // armed: prepared, nothing about playing without preparing, no value promised before the original is read
  const armed = TR.model(tv({ state: "armed_2", ...two }), offer)!;
  ok(!text(armed).includes("tr.s2.notArmedNote"), "armed: never 'if you open it without preparing'");
  eq(armed.body, [{ k: "tr.s2.armed", v: { b: 12 } }], "no {a} before the original is read");
  for (const T of [ES, EN]) ok(!/15/.test(said(armed.body[0], T)), said(armed.body[0], T));
  complete(armed);
});

test("3. a restore says session 2 was saved only when it counted", () => {
  const states: [string, Partial<TR.TrialView>][] = [["restore_pending", {}], ["restore_on_launch", { restore: { ...restore0, why: "launch" } }],
    ["restore_pending", { restore: { ...restore0, why: "panel" } }], ["restore_failed", { restore: { ...restore0, value: 12 } }]];
  for (const [st, x] of states) {
    for (const [b, key] of [[{ ok: true, at: "2026-12-21 19:40" }, "tr.line.s2saved"], [{ ok: false, why: "cut" }, "tr.line.s2notCounted"],
      [null, "tr.line.s2notCounted"]] as const) {
      const m = TR.model(tv({ state: st, ...two, original: 15, session_b: b as any, ...x }), offer);
      eq(m?.line?.k, key, `${st} ${JSON.stringify(b)}`);
      complete(m);
    }
  }
});

test("4. no lower second limit: no impossible action; a valid one near the minimum stays", () => {
  for (const [range, step, a] of [[[3, 15], 1, 3], [[8, 30], 2, 8]] as const) {
    const off = { ...offer, range: [...range] as [number, number], step };
    const t = tv({ state: "ready_2", ...two, limit_a: a, limit_b: a, why: "limit_b" });
    eq(TR.canB(t, off), false);
    const m = TR.model(t, off)!;
    eq(m.id, "13x");
    eq(acts(m), ["cancel"], `${range}: no 'prepare' the engine always refuses`);
    eq(m.body[0].k, "tr.s2.noLower");
    eq(m.small[0].k, "tr.s2.noLowerHow", "how to compare instead");
    complete(m);
    for (const [b, st] of [[{ ok: false, why: "window_short" }, "21"], [{ ok: false, why: "cut" }, "19"]] as const) {
      const r = TR.model(tv({ ...t, session_b: b, why: b.why === "cut" ? "cut" : "limit_b", last_restore: { result: "restored", verified: a } }), off)!;
      eq(r.id, st);
      ok(!acts(r).includes("prepare2"), `${range} ${st}: no repeat that can't start`);
      ok(text(r).includes("tr.s2.noLower"), `${range} ${st}: says why`);
    }
  }
  // near the minimum but valid: offered
  const deck = tv({ state: "ready_2", ...two, limit_a: 4, limit_b: 3 });
  eq(acts(TR.model(deck, offer)), ["prepare2", "cancel"]);
  const ally = tv({ state: "ready_2", ...two, limit_a: 10, limit_b: 8 });
  eq(acts(TR.model(ally, { ...offer, range: [8, 30], step: 2 })), ["prepare2", "cancel"]);
});

test("4b. manual at the controller's lowest: no session 2 that main would judge not lower; reminders kept", () => {
  for (const [dev, range, step] of [["deck", [3, 15], 1], ["ally", [8, 30], 2]] as const) {
    for (const owner of ["steam", "panel"]) {
      const lo = range[0];
      const off: TR.Offer = { ...offer, mode: "manual", note: owner === "panel" ? "panel" : "profile_not_ours", owner, range: [...range] as [number, number], step };
      const base = { state: "ready_2", mode: "manual" as const, owner, ...two, limit_a: lo, limit_b: lo, why: "limit_b", remind: true };
      const tag = `${dev} ${owner}`;
      eq(TR.canB(tv(base), off), false, tag);
      const m = TR.model(tv({ ...base, remind: false }), off)!;
      eq([m.id, acts(m)], ["13x", ["cancel"]], tag);
      complete(m);
      // retries: after a session 2 that didn't count, and after a power-off, with the reminder kept
      const rk = owner === "panel" ? "tr.res.remind" : "tr.res.remindSteam";
      const rep = TR.model(tv({ ...base, why: null, session_b: { ok: false, why: "not_lower" } }), off)!;
      eq(rep.id, "21", tag);
      ok(!acts(rep).includes("prepare2") && text(rep).includes("tr.s2.noLowerHow") && text(rep).includes(rk), `${tag} repeat`);
      complete(rep);
      const twice = TR.model(tv({ ...base, why: "limit_b", session_b: { ok: false, why: "not_lower" } }), off)!;
      eq(JSON.stringify(twice).split('"tr.s2.noLower"').length - 1, 1, `${tag}: said once`);
      const cut = TR.model(tv({ ...base, why: "cut", session_b: { ok: false, why: "cut" } }), off)!;
      eq(cut.id, "19", tag);
      ok(!acts(cut).includes("prepare2") && text(cut).includes("tr.s2.noLowerHow") && text(cut).includes(rk), `${tag} cut`);
      complete(cut);
      const x = TR.model(tv({ ...base }), off)!;
      ok(text(x).includes(rk), `${tag}: the reminder stays on the way-out screen`);
      for (const T of [ES, EN]) ok(said(x.body[0], T).length > 0 && said(x.small[0], T).length > 0, tag);
      // just above the lowest: a lower limit exists, offered (even if the suggested B isn't valid)
      const above = TR.model(tv({ ...base, limit_a: lo + step, limit_b: lo + step, why: null }), off)!;
      eq(acts(above), ["prepare2", "cancel"], `${tag} A just above the lowest`);
      // the lowest unknown (no range): offered
      eq(acts(TR.model(tv({ ...base, why: null }), { ...off, range: undefined })), ["prepare2", "cancel"], `${tag} lowest unknown`);
    }
  }
});

// ---------- the engine's own answers (tests/test_clean_install.py writes them from the simulated trial on both
// devices: start, both sessions, the restore, the result, a power-off, a cancel, a session 1 too short)
const FIX = JSON.parse(readFileSync(new URL("./fixtures/trial_views.json", import.meta.url), "utf8")) as Record<
  string, { step: string; trial: TR.TrialView | null; offer: TR.Offer; store_ok: boolean }[]>;
const SCREEN: Record<string, string> = {
  offer: "entry", offer_unmanaged: "23", armed_1: "armed_1", session_1_warmup: "12", session_1_valid_3min: "12",
  ready_2: "13", armed_2: "armed_2", applying: "14", session_2_valid: "15", restore_on_launch: "17", result: "20",
  after_power_off: "17", recovered: "19", cancelled: "end", session_1_short: "ready_1",
};
test("the simulated engine's answers, on both devices, give the expected screen, complete in both languages", () => {
  eq(Object.keys(FIX).sort(), ["rog_ally_x", "steam_deck_lcd"]);
  for (const [dev, views] of Object.entries(FIX)) {
    eq(views.map((v) => v.step), Object.keys(SCREEN), dev);
    for (const v of views) {
      const m = TR.model(v.trial, v.store_ok === false ? { ok: false, why: "store" } : v.offer);
      eq(m?.id, SCREEN[v.step], `${dev} ${v.step}`);
      complete(m);
      eq(TR.missing(m), [], `${dev} ${v.step}`);
    }
    const by = Object.fromEntries(views.map((v) => [v.step, v]));
    const step = dev === "rog_ally_x" ? 2 : 1;
    // the limit is called checked only once the window started
    const warm = TR.model(by.session_1_warmup.trial, by.session_1_warmup.offer);
    ok(text(warm).includes("tr.v.checking") && !text(warm).includes("tr.v.checked"), dev);
    const three = TR.model(by.session_1_valid_3min.trial, by.session_1_valid_3min.offer);
    eq(three?.rows[0][1], { k: "tr.v.checked", v: { w: 15 } }, dev);
    // session 2 one device step below, its picker below the first limit
    eq(TR.model(by.ready_2.trial, by.ready_2.offer)?.limitPick?.value, 15 - step, dev);
    // the result: both limits, numbers first
    const r = TR.model(by.result.trial, by.result.offer)!;
    eq(r.result!.rows[0].slice(1), ["15 W", `${15 - step} W`], dev);
    eq(r.line?.k, "tr.line.limitOk", `${dev}: the original said back only once read back`);
    // the power-off: checked on the way back, session 2 to repeat
    const back = TR.model(by.recovered.trial, by.recovered.offer)!;
    eq(back.chip, { k: "tr.chip.backOk", v: { a: 15 }, tone: "ok" }, dev);
    eq(TR.model(by.session_1_short.trial, by.session_1_short.offer)?.body[0].k, "tr.why.short", dev);
  }
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
