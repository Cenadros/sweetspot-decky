// The optional AI research's screens (src/research.ts, block U3; docs/design/u3, rev. 5). Run: node
// --experimental-strip-types tests/frontend/research.test.ts (CI: the frontend job). Simulated backend answers only:
// every state gets its screen, turning on and sending stay apart, and every text exists in ES and EN with its values.
import { readFileSync } from "node:fs";
import * as RS from "../../src/research.ts";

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
const texts = (f: string) =>
  new Map([...readFileSync(new URL(f, import.meta.url), "utf8").matchAll(/^\s*"([^"]+)":\s*"((?:[^"\\]|\\.)*)"/gm)].map((m) => [m[1], m[2]]));
const ES = texts("../../src/i18n/es.ts"), EN = texts("../../src/i18n/en.ts");
const vars = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();

/** Every text exists in both languages, with the same {values}, and every value is given */
function bothLanguages(ts: RS.T[], where: string) {
  for (const x of ts) {
    const es = ES.get(x.k), en = EN.get(x.k);
    ok(es != null && en != null, `${where}: ${x.k} missing in ${es == null ? "es" : "en"}`);
    eq(vars(es!), vars(en!), `${where}: ${x.k} values differ between ES and EN`);
    for (const v of vars(es!)) ok(x.v && x.v[v] != null, `${where}: ${x.k} lacks {${v}}`);
  }
}
const cardTexts = (c: RS.Card): RS.T[] => [c.title, ...c.chips.map((x) => x.t), ...c.lines, ...c.kv.flat(),
  ...c.buttons.map((b) => b.t), ...(c.box ? [c.box.t] : []), ...(c.note ? [c.note] : [])];

const S0: RS.Settings = { enabled: false, stale_consent: false, consent_version: 1, provider: null, provider_name: "Claude Code",
  provider_available: true, granted_at: null, runs: 0, running: 0, legacy_marker: false, legacy_notice: false, proposals: 0 };
const G0: RS.GameResearch = { available: true, enabled: true, provider: true, file: true, running: false, started: null,
  busy_other: null, done: null, confidence: null, sources: null };
const date = () => "21 dic 18:05";
const card = (g: Partial<RS.GameResearch>, last: RS.Outcome | null = null, applied = false) =>
  RS.gameCard({ ...G0, ...g }, last, 1000, applied, "Otro juego");

test("advanced settings: every state is its own screen", () => {
  const cases: [Partial<RS.Settings>, string][] = [
    [{ provider_available: false }, "02"],
    [{}, "03"],
    [{ legacy_marker: true, legacy_notice: true }, "07"],
    [{ enabled: true, granted_at: 1 }, "05"],
    [{ enabled: true, provider_available: false }, "08"],
    [{ enabled: true, proposals: 2, running: 1 }, "30"],
  ];
  for (const [s, id] of cases) {
    const c = RS.settingsCard({ ...S0, ...s }, date)!;
    eq(c.id, id, JSON.stringify(s));
    bothLanguages(cardTexts(c), id);
    eq(c.buttons.filter((b) => b.focus).length, 1, `${id}: one button takes the focus`);
  }
  eq(RS.settingsCard(null, date), null);
});

test("turning on is not sending: off cards only open the notice, and say nothing is sent", () => {
  for (const s of [{}, { legacy_notice: true, legacy_marker: true }, { stale_consent: true }]) {
    const c = RS.settingsCard({ ...S0, ...s }, date)!;
    ok(c.buttons.every((b) => ["turnOn", "closeNotice"].includes(b.id)), JSON.stringify(c.buttons));
    eq(c.note?.k, "rs.turnOnSendsNothing");
  }
  // ia_local: the notice closes before turning on is even focused
  eq(RS.settingsCard({ ...S0, legacy_notice: true }, date)!.buttons[0], { id: "closeNotice", t: { k: "rs.closeNotice" }, focus: true });
  eq(RS.settingsCard({ ...S0, stale_consent: true }, date)!.box?.t.k, "rs.stale");
});

test("revocation and deletion: offered while on, deletion waits for a running research", () => {
  const on = RS.settingsCard({ ...S0, enabled: true, proposals: 3 }, date)!;
  eq(on.buttons.map((b) => [b.id, !!b.disabled]), [["turnOff", false], ["delete", false]]);
  const busy = RS.settingsCard({ ...S0, enabled: true, proposals: 3, running: 1 }, date)!;
  eq(busy.buttons.map((b) => [b.id, !!b.disabled]), [["turnOff", false], ["delete", true]]);
  eq(busy.note?.k, "rs.deleteBusy");
  eq(RS.settingsCard({ ...S0, enabled: true, proposals: 0 }, date)!.buttons.map((b) => b.id), ["turnOff"]);
  // without Claude Code: still revocable, proposals still deletable
  eq(RS.settingsCard({ ...S0, enabled: true, provider_available: false, proposals: 1 }, date)!.buttons.map((b) => b.id), ["turnOff", "delete"]);
});

test("without Claude or consent the game shows nothing about AI, the rest of the panel is untouched", () => {
  eq(card({ enabled: false }), null, "off");
  eq(card({ file: false }), null, "nothing to research");
  eq(RS.gameCard(null, null, 0, false, ""), null);
  const c = card({ provider: false })!;
  eq([c.id, c.buttons.length], ["21", 0]);
  eq(RS.proposalChip({ ...G0, enabled: false, done: { at: "x" } }, false)?.t.k, "rs.chip.proposal",
     "a kept proposal stays named with the research off");
});

test("the game's card: research starts only from what is sent (27), never from the card", () => {
  const states: [Partial<RS.GameResearch>, RS.Outcome | null, boolean, string][] = [
    [{}, null, false, "10"],
    [{ running: true, started: 1000 - 180 }, null, false, "11"],
    [{ done: { at: "x", valid: 9, suggested: 11 }, confidence: "media", sources: ["https://www.pcgw.example/a", "https://pcgw.example/b"] }, null, false, "12"],
    [{ done: { at: "x" } }, null, true, "25"],
    [{ busy_other: 7 }, null, false, "18"],
    [{}, { ok: false, code: "cancelled" }, false, "19"],
    [{}, { ok: false, code: "revoked" }, false, "19"],
    [{}, { ok: false, code: "not_signed_in", error: "Please run /login" }, false, "16"],
    [{}, { ok: false, code: "quota" }, false, "16q"],
    [{}, { ok: false, code: "offline" }, false, "16o"],
    [{}, { ok: false, code: "provider_error", error: "boom" }, false, "16e"],
    [{}, { ok: false, code: "timeout" }, false, "17"],
    [{}, { ok: false, code: "no_valid_changes" }, false, "13"],
    [{}, { ok: false, code: "changed" }, false, "29"],
    [{}, { ok: false, code: "something_new", error: "x" }, false, "16e"],
    [{}, { ok: false }, false, "16e"],
  ];
  for (const [g, last, applied, id] of states) {
    const c = card(g, last, applied)!;
    eq(c.id, id, JSON.stringify([g, last]));
    bothLanguages(cardTexts(c), id);
    ok(!c.buttons.some((b) => b.id === "start" || b.id === "research"), `${id}: no direct research button`);
    ok(!c.buttons.some((b) => b.id === "preview" && b.focus && id !== "29"), `${id}: focus never lands on research`);
  }
  eq(card({ busy_other: 7 })!.buttons[0].disabled, true, "one at a time");
  eq(card({ done: { at: "x", valid: 9, suggested: 11 }, confidence: "media", sources: ["https://www.pcgw.example/a", "https://pcgw.example/b"] })!.kv
    .map(([, v]) => v), [{ k: "rs.v.valid", v: { n: 9, of: 11 } }, { k: "rs.conf.media" }, { k: "rs.raw", v: { s: "pcgw.example" } }]);
  eq(card({ running: true, started: 1000 - 180 })!.kv[0][1], { k: "rs.v.min", v: { n: 3 } });
});

test("discarding: a ready proposal offers it; applied ones say they change nothing until Optimize", () => {
  const c = card({ done: { at: "x" } })!;
  eq(c.buttons.map((b) => b.id), ["table", "discard", "preview"]);
  eq(card({ done: { at: "x" } }, null, true)!.lines[0].k, "rs.game.overApplied");
  eq(RS.proposalChip({ ...G0, done: { at: "x" } }, false)?.t.k, "rs.chip.proposal");
  eq(RS.proposalChip({ ...G0, done: { at: "x" } }, true), null);
});

test("27 lists every value, the count is exact, and Research is only possible with a digest", () => {
  const settings = Array.from({ length: 30 }, (_, i) => ({ label: `sg.Setting${i}`, value: String(i) }));
  const p: RS.Preview = { ok: true, digest: "abc", removed: 2, request: { name: "Lumen Drift", engine: "Unreal Engine", format: "ini",
    device: "ROG Ally X", settings } };
  const v = RS.previewView(p, "ROG Ally X");
  ok(v.ok);
  if (!v.ok) return;
  eq(v.rows.length, 30, "no cut");
  eq(v.rows[29], ["sg.Setting29", "29"]);
  eq(v.head, { k: "rs.pv.all", v: { n: 30 } });
  eq(v.note, { k: "rs.pv.note", v: { n: 2 } });
  eq(v.game, { k: "rs.raw", v: { s: "Lumen Drift · Unreal Engine" } });
  ok(v.canResearch);
  bothLanguages([v.head, v.note, v.game], "27");
  const nodigest = RS.previewView({ ...p, digest: undefined }, "x");
  ok(nodigest.ok && !nodigest.canResearch, "without the preview's digest nothing can be sent");
  const empty = RS.previewView({ ...p, request: { ...p.request!, settings: [] } }, "x");
  ok(empty.ok && !empty.canResearch && empty.head.k === "rs.pv.all", "nothing to send");
  eq(RS.previewView({ ...p, removed: 1 }, "x").ok && (RS.previewView({ ...p, removed: 1 }, "x") as any).note.k, "rs.pv.note.one");
  eq(RS.previewView({ ...p, removed: 0 }, "x").ok && (RS.previewView({ ...p, removed: 0 }, "x") as any).note.k, "rs.pv.noteNone");
  eq(RS.previewView({ ok: false, error: "no file" }, "x").ok, false);
});

test("a stale preview goes back to the list, never straight to sending", () => {
  eq(RS.startError("changed"), "changed");
  eq(RS.startError("preview_required"), "changed");
  eq(RS.startError("no_consent"), "no_consent");
  eq(RS.startError(undefined), "provider_error");
});

test("the consent notice: every section in both languages, the cost and what is not sent included", () => {
  for (const k of RS.consentKeys()) bothLanguages([{ k }], "04");
  eq([...RS.CONSENT_SECTIONS], ["who", "what", "notSent", "cost", "when", "result"]);
  ok(ES.get("rs.consent.when.v")!.includes("Activarla no envía nada"));
  ok(EN.get("rs.consent.when.v")!.includes("Turning it on sends nothing"));
  for (const L of [ES, EN]) ok(!/ia_local/.test(L.get("rs.consent.lead")!), "the notice is not about the old marker");
});

test("every rs.* text has both languages and the same values", () => {
  const ks = [...ES.keys()].filter((k) => k.startsWith("rs."));
  ok(ks.length > 100, String(ks.length));
  for (const k of ks) {
    ok(EN.has(k), `${k} missing in en`);
    eq(vars(ES.get(k)!), vars(EN.get(k)!), k);
  }
});

// ----- Codex review of 82c9a37 (#79): what is used, what is kept, and keeping the screens current
test("a game whose proposal wouldn't be used offers nothing to spend quota on", () => {
  const unchecked = RS.gameCard({ available: false, enabled: true, file: true, provider: true, running: false } as any, null, 0, false, "");
  eq(unchecked, null, "available false: no preview, no start");
  const checked = card({ available: false, checked: true })!;
  eq([checked.id, checked.buttons.length], ["22c", 0]);
  bothLanguages(cardTexts(checked), "22c");
  // even after a failed attempt, nothing is offered
  eq(card({ available: false, checked: true }, { ok: false, code: "quota" })!.buttons.length, 0);
  // a stored proposal that isn't used: named as unused, discardable, no table, no new research
  const unused = card({ available: false, checked: true, used: false, done: { at: "x" } })!;
  eq(unused.id, "12u");
  eq(unused.buttons.map((b) => [b.id, !!b.focus]), [["discard", true]]);
  eq(RS.proposalChip({ ...G0, used: false, done: { at: "x" } }, false), null);
  bothLanguages(cardTexts(unused), "12u");
});

test("proposals kept after turning off: counted, deletable, named on the game, no new research", () => {
  for (const [s, id] of [[{ provider_available: false, proposals: 2 }, "02k"], [{ proposals: 2 }, "03k"],
                         [{ legacy_notice: true, legacy_marker: true, proposals: 1 }, "07k"]] as [Partial<RS.Settings>, string][]) {
    const c = RS.settingsCard({ ...S0, ...s }, date)!;
    eq(c.id, id);
    ok(c.buttons.some((b) => b.id === "delete" && !b.disabled), `${id}: delete without consent or Claude Code`);
    ok(c.kv.some(([k]) => k.k === "rs.k.proposals"), `${id}: the count`);
    eq(c.buttons.filter((b) => b.focus).length, 1, id);
    ok(!c.buttons.find((b) => b.id === "delete")!.focus, `${id}: deleting is never where focus lands`);
    bothLanguages(cardTexts(c), id);
  }
  for (const g of [{ enabled: false }, { enabled: false, provider: false }, { enabled: true, provider: false }]) {
    const c = card({ ...g, done: { at: "x", valid: 3, suggested: 4 } })!;
    ok(c, JSON.stringify(g));
    eq(c.buttons.map((b) => b.id), ["table", "discard"], `${JSON.stringify(g)}: no new research`);
    bothLanguages(cardTexts(c), c.id);
  }
  eq(card({ enabled: false, done: { at: "x" } })!.id, "12k");
});

test("a second research that fails or is cancelled keeps the proposal in force and its discard", () => {
  const done = { done: { at: "x", valid: 9, suggested: 11 } };
  for (const [o, box] of [[{ ok: false, code: "cancelled" }, "rs.last.cancelled"], [{ ok: false, code: "revoked" }, "rs.last.cancelled"],
                          [{ ok: false, code: "quota" }, "rs.err.quota.title"], [{ ok: false, code: "weird" }, "rs.err.provider.title"]] as [RS.Outcome, string][]) {
    const c = card(done, o)!;
    eq(c.id, "12", o.code);
    eq(c.box?.t.k, box, o.code);
    ok(c.buttons.some((b) => b.id === "discard"), `${o.code}: discard kept`);
    ok(c.lines.some((l) => l.k === "rs.game.previousKept"), o.code);
    bothLanguages(cardTexts(c), `12/${o.code}`);
  }
  // while the second one runs, the card says the previous one stays
  ok(card({ ...done, running: true, started: 1000 })!.lines.some((l) => l.k === "rs.game.previousKept"));
});

test("live: another game's research ending frees this one; answers that arrive late are dropped", () => {
  const B = 2, A = 1, C = 3;
  const busy = { ...G0, busy_other: A };
  eq(card({ busy_other: A })!.id, "18");
  ok(RS.reloadOn(B, busy, A), "A ended while B shows busy: B reloads");
  ok(RS.reloadOn(B, { ...G0 }, B), "its own");
  ok(RS.reloadOn(B, { ...G0, running: true }, C), "while running, any change");
  ok(!RS.reloadOn(B, { ...G0 }, C), "an unrelated game, nothing to do");
  eq(card({ busy_other: null })!.id, "10", "after the reload B can research");
  // the running card's minutes move with the clock it is given
  const run = { running: true, started: 1000 - 120 };
  eq(RS.gameCard({ ...G0, ...run }, null, 1000, false, "")!.kv[0][1], { k: "rs.v.min", v: { n: 2 } });
  eq(RS.gameCard({ ...G0, ...run }, null, 1000 + RS.TICK_MS / 1000 * 2, false, "")!.kv[0][1], { k: "rs.v.min", v: { n: 3 } });
  ok(RS.ticks({ ...G0, running: true }) && RS.ticks(null, { ...S0, running: 1 }) && !RS.ticks({ ...G0 }, S0));
  // settings: two loads, the older answer arrives last and is dropped
  const l = RS.latest();
  const first = l.begin(), second = l.begin();
  ok(!l.fresh(first) && l.fresh(second));
  // settings after a research ends: delete enabled again
  const during = RS.settingsCard({ ...S0, enabled: true, proposals: 1, running: 1 }, date)!;
  const after = RS.settingsCard({ ...S0, enabled: true, proposals: 2, running: 0 }, date)!;
  eq([during.buttons[1].disabled, after.buttons[1].disabled], [true, false]);
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
