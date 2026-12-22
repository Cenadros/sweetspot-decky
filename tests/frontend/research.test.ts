// The optional AI research's screens (src/research.ts, block U3; docs/design/u3, rev. 5). Run: node
// --experimental-strip-types tests/frontend/research.test.ts (CI: the frontend job). Simulated backend answers only:
// every state gets its screen, turning on and sending stay apart, and every text exists in ES and EN with its values.
import { readFileSync } from "node:fs";
import * as RS from "../../src/research.ts";

let passed = 0, failed = 0;
// a test may return a promise: the run waits for it (in order) before counting
const queue: [string, () => unknown][] = [];
function test(name: string, f: () => unknown) {
  queue.push([name, f]);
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

test("04/27 end: only a styled, bounded box whose last part shows counts (V1: Steam mounts them in another document)", () => {
  const vp = { height: 508 };
  const box = { top: 90, bottom: 405, height: 315 };
  const at = (top: number, h = 60) => ({ top, bottom: top + h, height: h });
  const m = (o: Partial<RS.EndMetrics>): RS.EndMetrics => ({ foot: at(330), box, viewport: vp, styled: true, ...o });
  ok(RS.endSeen(m({})), "last part inside the box and the screen");
  ok(!RS.endSeen(m({ foot: at(420) })), "last part below the box: still to scroll");
  ok(!RS.endSeen(m({ foot: at(380) })), "last part cut by the box's bottom");
  ok(!RS.endSeen(m({ styled: false })), "without the dialog's own styles nothing counts");
  // what V1 measured on the Ally: no max-height, a 770 px box in a 508 px window, its foot inside the box
  ok(!RS.endSeen(m({ box: { top: 0, bottom: 770, height: 770 }, foot: at(700) })), "a box taller than the screen");
  ok(!RS.endSeen(m({ box: { top: 0, bottom: 770, height: 770 }, foot: at(300) })), "even with the foot in view");
  ok(!RS.endSeen(m({ box: { top: 0, bottom: 0, height: 0 }, foot: { top: 0, bottom: 0, height: 0 } })), "no height");
  ok(!RS.endSeen(m({ foot: { top: 330, bottom: 330, height: 0 } })), "a last part that is not laid out");
  ok(!RS.endSeen(m({ viewport: { height: 0 } })), "no viewport");
  ok(!RS.endSeen(null) && !RS.boxBounded(null), "nothing measured");
  // a box pushed partly off screen: only what is on screen counts
  ok(!RS.endSeen(m({ box: { top: 300, bottom: 615, height: 315 }, foot: at(520) })), "foot inside the box but off screen");
  // a last part taller than the visible box: its bottom edge on screen is the end
  ok(RS.endSeen(m({ foot: { top: 50, bottom: 400, height: 350 } })), "tall last part scrolled to its bottom");
  ok(!RS.endSeen(m({ foot: { top: 200, bottom: 550, height: 350 } })), "tall last part not at its bottom yet");
  ok(RS.boxBounded(m({})) && !RS.boxBounded(m({ box: { top: 0, bottom: 600, height: 600 } })));
  // Steam's modal around the box clips it: what the container hides is not seen
  ok(!RS.endSeen(m({ clip: { top: 0, bottom: 360 } })), "foot inside the box and the screen, clipped by the modal");
  ok(RS.endSeen(m({ clip: { top: 0, bottom: 480 } })), "a container that shows it");
  ok(!RS.endSeen(m({ clip: { top: 500, bottom: 480 } })), "a container that shows nothing");
  // V2: Steam's bottom bar covers the window's last ~40 px; less than MIN_VISIBLE_PX of the box is no window to read in
  const vb = { height: 508, bottom: 508 - RS.STEAM_BAR_PX };
  ok(RS.endSeen(m({ viewport: vb })), "above the bar");
  ok(!RS.endSeen(m({ viewport: vb, box: { top: 200, bottom: 480, height: 280 }, foot: at(420) })), "foot under the bar");
  ok(!RS.boxBounded(m({ viewport: vb, box: { top: 0, bottom: 480, height: 480 } })), "a box taller than the usable window");
  ok(!RS.endSeen(m({ clip: { top: 0, bottom: 130 }, foot: { top: 60, bottom: 129, height: 69 } })), "40 px of box showing");
  ok(!RS.endSeen(m({ clip: { top: 0, bottom: 130 }, foot: { top: 100, bottom: 125, height: 25 } })), "even a short foot inside it");
});

test("04/27 end only counts once the scrolling stood still (V2: a fling that passes the end and bounces back)", () => {
  const vp = { height: 508, bottom: 464 };
  const box = { top: 90, bottom: 348, height: 258 };
  const at = (top: number, h = 48) => ({ top, bottom: top + h, height: h });
  const m = (foot: RS.Rect): RS.EndMetrics => ({ foot, box, viewport: vp, styled: true });
  ok(RS.endSettled(m(at(290)), m(at(290)), 371, 371), "end shown twice at the same scroll");
  ok(!RS.endSettled(m(at(290)), m(at(380)), 371, 280), "bounced back between the samples");
  ok(!RS.endSettled(m(at(290)), m(at(291.5)), 371, 371), "still moving by a pixel and a half");
  ok(!RS.endSettled(m(at(290)), m(at(400)), 371, 371), "end gone in the second sample");
  ok(!RS.endSettled(null, m(at(290)), 0, 0) && !RS.endSettled(m(at(400)), m(at(400)), 1, 1), "nothing or not seen");
  ok(RS.SETTLE_MS >= 150 && RS.SAMPLE_MS >= 100, "long enough to outlast a fling's last frames");
});

test("04/27 V3: after unlocking, the reader's position holds unless the reader acts", () => {
  const h = { at: 1000, pos: 372, focus: 0 };
  ok(RS.holdPosition(h, { t: 1010, pos: 2, focus: 0, input: false }) === 372, "Steam's jump to the first part is undone");
  ok(RS.holdPosition(h, { t: 1010, pos: 371, focus: 0, input: false }) === null, "a pixel is no jump");
  ok(RS.holdPosition(h, { t: 1010, pos: 2, focus: 0, input: true }) === null, "a touch, wheel, pointer or key yields");
  ok(RS.holdPosition(h, { t: 1010, pos: 2, focus: 1, input: false }) === null, "the pad moved the focus: its scroll stays");
  ok(RS.holdPosition(h, { t: 1000 + RS.HOLD_MS + 1, pos: 2, focus: 0, input: false }) === null, "only right after unlocking");
});

test("U3 dialogs carry their own styles and guard their handlers (static check of researchui.tsx)", () => {
  const src = readFileSync(new URL("../../src/researchui.tsx", import.meta.url), "utf8");
  const panelCss = src.slice(src.indexOf("export const RS_CSS"));
  for (const c of [".aa-rs-modal", ".aa-rs-scroll", ".aa-rs-btns", ".aa-rs-row", ".aa-rs-more", ".aa-rs-stop"])
    ok(!panelCss.includes(c + "{"), `${c} must not live only in the panel's CSS`);
  const modals = ["ConsentModal", "RevokeModal", "ConfirmDelete", "PreviewModal"];
  for (const name of modals) {
    const body = src.slice(src.indexOf(`function ${name}(`));
    const own = body.slice(0, body.indexOf("\n}\n"));
    ok(/<ModalBody( root=\{root\})?>/.test(own) && !own.includes('<div className="aa-rs-modal">'), `${name} renders its own stylesheet`);
    ok(!own.includes('<Focusable className="aa-rs-btns"'), `${name}: its buttons row is the inline-styled Btns`);
  }
  ok(/<style>\{MODAL_CSS\}<\/style>/.test(src), "ModalBody puts MODAL_CSS in the dialog's document");
  ok(src.includes("maxHeight:") && src.includes('overflowY: "auto"') && src.includes("style={S_SCROLL}"), "inline bounds");
  ok(/const turnOn = \(\) => e\.once\(/.test(src), "Activar's handler goes through the end check");
  ok(/const go = \(\) => e\.once\(/.test(src), "Investigar's handler goes through the end check");
  ok(/if \(acting\.current \|\| !seen\(\)\) return;/.test(src), "once(): checks the end again, one action at a time");
  ok(src.includes("disabled={!e.end || busy}") && src.includes("disabled={busy || !e.end}"), "both buttons gated by the end");
  ok(!src.includes("onFocus={() => setEnd(true)}"), "focus alone never counts as seen");
  // V2: Steam's DialogButton shows disabled with its class Disabled, no attribute: our own locked look and class
  ok(src.includes('className={"aa-primary" + (e.end ? "" : " aa-rs-locked")}'), "Activar carries the locked class until the end");
  ok(src.includes('className={"aa-secondary" + (e.end ? "" : " aa-rs-locked")}'), "Investigar too");
  const css = src.slice(src.indexOf("export const MODAL_CSS"), src.indexOf("`;", src.indexOf("export const MODAL_CSS")));
  for (const sel of [".aa-rs-modal .aa-rs-locked.gpfocus", ".aa-rs-modal .aa-primary.Disabled", ".aa-rs-modal .aa-primary.Disabled.gpfocus", ".aa-rs-modal .aa-primary:disabled"])
    ok(css.includes(sel), `locked look covers ${sel}`);
  ok(css.indexOf(".aa-rs-locked") > css.indexOf(".aa-primary.gpfocus"), "the locked look comes after the focused primary (wins at equal specificity)");
  ok(/const seen = \(\) => latched\.current &&/.test(src), "a handler never unlocks by itself: it only reads what settled");
  // V3: Steam's button rules hide ::before; the lock is content of the button
  ok(!/aa-rs-locked::before/.test(css) && src.includes('{!e.end && <Lock />}'), "the lock is drawn inside the button, not by ::before");
  ok((src.match(/\{!e\.end && <Lock \/>\}/g) || []).length === 2, "both Turn on and Research carry it");
  ok(/latched\.current = true;\n\s+hold\(el\.scrollTop\);/.test(src), "unlocking holds the reader's position");
  ok(!/\.focus\(/.test(src.slice(src.indexOf("const hold ="), src.indexOf("// every scroll, focus move"))), "the hold never moves the focus");
  for (const k of ["touchmove", "pointermove", "vgp_onbuttondown"]) ok(src.includes(`"${k}"`), `the hold yields to ${k}`);
  for (const name of ["RevokeModal", "ConfirmDelete"]) {
    const body = src.slice(src.indexOf(`function ${name}(`));
    ok(body.slice(0, body.indexOf("\n}\n")).includes("<Btns first>"), `${name}: the buttons' row asks for the focus (not only a nested button)`);
  }
  ok(src.includes("calc(100vh - 250px)"), "the box leaves room for the hint and Steam's bar");
  ok(/gen\.current !== g\) return;/.test(src) && /return true;\n    gen\.current\+\+;/.test(src), "a movement after the first sample voids the second");
  const tick = Number((src.match(/id = w\.setTimeout\(tick, (\d+)\)/) || [])[1]);
  ok(tick > RS.SETTLE_MS + RS.SAMPLE_MS, `the mount re-check (${tick} ms) never keeps the settle wait from ending`);
  for (const name of ["RevokeModal", "ConfirmDelete"]) {
    const body = src.slice(src.indexOf(`function ${name}(`));
    const own = body.slice(0, body.indexOf("\n}\n"));
    ok(own.includes('className="aa-secondary aa-rs-safe" preferredFocus onClick={closeModal}>{t("common.cancel")}'), `${name}: Cancel is the safe button`);
    // V4: Steam opened 06 on its toggle; the dialog hands the first focus to Cancel itself
    ok(own.includes("const root = useFirstFocus();") && own.includes("<ModalBody root={root}>"), `${name}: hands its first focus to Cancel`);
  }
  const ff = src.slice(src.indexOf("function useFirstFocus("), src.indexOf("\n}\n", src.indexOf("function useFirstFocus(")));
  ok(/input \|\| moved \|\| a !== initial/.test(ff) && /gaveTo >= 2/.test(ff) && /else if \(x !== initial\) moved = true/.test(ff) && /if \(isSafe\(x\)\) \{ if \(!initial\) done = true; return; \}/.test(ff), "the first focus is never taken once the player moved or pressed");
  // V4: from touch to pad, the pad continues from what shows, never from the start, never onto a button
  const kf = src.slice(src.indexOf("function keepFocusOnScreen("), src.indexOf("\n}\n", src.indexOf("function keepFocusOnScreen(")));
  ok(kf.includes('querySelectorAll(".aa-rs-stop")') && kf.includes("preventScroll: true") && !/button|DialogButton/.test(kf.replace(/\/\/.*$/gm, "")), "after a touch the focus goes to a part on screen, never a button");
  ok(RS.FOCUS_IDLE_MS < RS.SETTLE_MS + RS.SAMPLE_MS, "it is in place before the unlock re-renders");
  const pv = src.slice(src.indexOf("function PreviewModal("));
  ok(pv.indexOf('t("rs.pv.back"') < pv.indexOf('t("rs.pv.research"') && /<Btns>\s*\{\/\*|<Btns>\n/.test(pv.slice(0, pv.indexOf('t("rs.pv.back"'))), "27: Back comes before Research, in one row");
  ok(src.includes("<Pair k={k} v={val} />") && src.includes('<span>{k}</span>{" "}<b>{v}</b>'), "name and value apart");
  for (const k of ["rs.consent.readAll", "rs.consent.readAllRo", "rs.pv.more"]) ok(ES.has(k) && EN.has(k), k);
});

test("advanced settings (V5): a waiting row while loading, the card only from this opening, Retry on error", async () => {
  const src = readFileSync(new URL("../../src/researchui.tsx", import.meta.url), "utf8");
  const adv = src.slice(src.indexOf("export function AdvancedSettings("), src.indexOf("export const RS_CSS"));
  ok(/open && phase === "ready" && c && <CardView/.test(adv), "the card only once this opening's state is in");
  ok(/open && phase === "loading" && \(\s*<Focusable className="aa-rs-wait"/.test(adv), "a focusable row holds the place while loading");
  ok(/phase === "failed"[\s\S]*aa-rs-first" onClick=\{retry\}/.test(adv), "an error ends in Retry");
  ok(/if \(fresh\) \{ setS\(null\); setPhase\("loading"\); \}/.test(adv) && /if \(open\) load\(true\)/.test(adv) && /else \{ seq\.current\.begin\(\); stale\.current = false;/.test(adv), "opening never shows a state from before; closing drops what is on its way");
  ok(/RS\.withTimeout\(getSettings\(\), RS\.LOAD_TIMEOUT_MS\)/.test(adv), "a backend that never answers ends in Retry");
  ok(/if \(onLeaving\(\)\) handOver\.current = true/.test(adv) && !/handOver\.current = true;\s*load/.test(adv) && /\.aa-rs-wait, \.aa-rs-fail, \.aa-rs-leaves/.test(adv), "the focus is handed over only if the pad was on a row that goes away");
  ok(/if \(!fresh && shown\.current && !stale\.current\) return;/.test(adv), "a harmless refresh that fails keeps the card");
  ok(/if \(!open\) \{ setS\(null\); setPhase\("loading"\); \}\s*setOpen\(!open\)/.test(adv), "opening starts empty in the same press");
  ok(/!m\.getClientRects\(\)\.length\) return false/.test(adv), "no hand-over while the panel is hidden");
  ok(/PLAYER_INPUT\.forEach\(\(e\) => d\.addEventListener\(e, act, true\)\)/.test(adv) && /!acted && first\.isConnected/.test(adv), "kept for a moment, never against a press");
  ok(/closeNotice\(\)\s*\.then\(\(r\) => \{ if \(!seq\.current\.fresh\(k\)\) return;/.test(adv), "closing the notice never overwrites a newer state");
  ok(RS.LOAD_TIMEOUT_MS >= 3000 && RS.LOAD_TIMEOUT_MS <= 15000, "bounded wait");
  for (const k of ["rs.loading", "rs.loadFailed", "rs.loadRetry"]) ok(ES.has(k) && EN.has(k), k);
});
test("after a write: its answer is the state only when it carries all of it; every write says it changed something", () => {
  const full = { enabled: true, stale_consent: false, consent_version: 1, provider: "claude", provider_name: "Claude Code",
    provider_available: true, granted_at: 1, runs: 0, running: 0, legacy_marker: false, legacy_notice: false, proposals: 0 };
  eq(RS.asSettings({ ok: true, ...full }), full, "set_research's answer");
  eq(RS.asSettings({ ok: true, enabled: true }), null, "a partial answer is not the state");
  eq(RS.asSettings({ ok: false, ...full }), null, "a failed write is not the state");
  eq(RS.asSettings(null), null);
  const src = readFileSync(new URL("../../src/researchui.tsx", import.meta.url), "utf8");
  ok(src.includes("changed(null, { mutated: true, state: RS.asSettings(r) })"), "turning on gives its state");
  ok(src.includes("changed(null, { mutated: true, state: r.ok && !also ? RS.asSettings(r) : null })"), "turning off gives its state unless proposals were deleted after it");
  eq((src.match(/changed\((null|appid), \{ mutated: true \}\)/g) || []).length, 4, "delete, start, cancel and discard void the state");
  eq((src.match(/changed\(appid\);/g) || []).length, 1, "only a research event is a plain refresh");
  const adv = src.slice(src.indexOf("export function AdvancedSettings("), src.indexOf("export const RS_CSS"));
  ok(/if \(!fresh && shown\.current && !stale\.current\) return;/.test(adv), "a failed refresh never keeps a card voided by a write");
  ok(/stale\.current = true;\s*if \(onCard\(\)\) toWait\.current = true;\s*load\(true\);/.test(adv), "voided: the waiting row, with the pad");
  ok(!/onDone=\{\(\) => load\(false\)\}/.test(adv) && (adv.match(/invalidate\(\)/g) || []).length >= 3, "the dialogs void it too");
});
test("withTimeout: rejects a promise that never settles, passes one that does", async () => {
  let r = "";
  await RS.withTimeout(new Promise(() => {}), 20).catch((e) => (r = (e as Error).message));
  eq(r, "timeout");
  eq(await RS.withTimeout(Promise.resolve(7), 1000), 7);
  await RS.withTimeout(Promise.reject(new Error("x")), 1000).catch((e) => (r = (e as Error).message));
  eq(r, "x");
});

for (const [name, f] of queue) {
  try {
    await f();
    passed++;
    console.log(`ok    ${name}`);
  } catch (e) {
    failed++;
    console.log(`FAIL  ${name}\n${(e as Error).stack}`);
  }
}
console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
