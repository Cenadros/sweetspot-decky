// Optional AI research (block U3): what Advanced settings and the game's card show, as plain data.
// No React and no Decky here, so it is tested on its own (tests/frontend/research.test.ts). The screens are the
// owner-validated design in docs/design/u3 (rev. 5); the backend is py_modules/advisor/aiprovider.py and main.py.

/** A text: an i18n key and its variables. */
export type T = { k: string; v?: Record<string, string | number> };
export type Tone = "info" | "warn" | "muted" | "ok" | "ai";
export type Button = { id: string; t: T; focus?: boolean; disabled?: boolean; primary?: boolean };
export type Card = {
  id: string; // the screen of the design it draws (tests and screenshots name it)
  tone: Tone;
  title: T;
  chips: { t: T; tone: Tone }[];
  lines: T[];
  kv: [T, T][];
  box?: { t: T; tone: Tone };
  buttons: Button[];
  note?: T;
};

/** get_research_settings */
export type Settings = {
  enabled: boolean; stale_consent: boolean; consent_version: number; provider: string | null;
  provider_name: string | null; provider_available: boolean; granted_at: number | null; runs: number; running: number;
  legacy_marker: boolean; legacy_notice: boolean; proposals: number;
};
/** get_game(...).research */
export type GameResearch = {
  available: boolean; enabled: boolean; provider: boolean | null; file: boolean; running: boolean;
  started: number | null; busy_other: number | null;
  checked?: boolean; // a checked bundled profile: a proposal would never be used, so none is offered
  used?: boolean; // the stored proposal feeds Optimize
  done: { at: string; valid?: number; suggested?: number; sent?: number } | null;
  confidence: string | null; sources: string[] | null;
};
/** The "research" event the backend sends when one ends */
export type Outcome = { ok: boolean; code?: string; error?: string; presets?: number; dropped?: number };
/** research_preview */
export type Preview = {
  ok: boolean; code?: string; error?: string; digest?: string; sent?: number; removed?: number; shortcut?: boolean;
  request?: { name: string | null; engine: string | null; format: string; device: string | null;
              settings: { label: string; value: string }[] };
};

const t = (k: string, v?: T["v"]): T => (v ? { k, v } : { k });
const EXP = { t: t("rs.chip.experimental"), tone: "muted" as Tone };

// ----- Advanced settings (screens 02, 03, 05, 07, 08, 20, 30)
export function settingsCard(s: Settings | null, date: (secs: number) => string): Card | null {
  if (!s) return null;
  const base = { title: t("rs.title"), kv: [] as [T, T][], lines: [] as T[] };
  // Saved proposals are counted and deletable in every state: off, revoked, without Claude Code
  const del: Button[] = s.proposals > 0
    ? [{ id: "delete", t: t("rs.delete"), disabled: s.running > 0 }] : [];
  const busyNote = s.proposals > 0 && s.running > 0 ? t("rs.deleteBusy") : undefined;
  const kept: [T, T][] = s.proposals > 0
    ? [[t("rs.k.proposals"), t(s.proposals === 1 ? "rs.v.games.one" : "rs.v.games", { n: s.proposals })]] : [];
  if (!s.enabled && !s.provider_available) {
    return { ...base, id: s.proposals > 0 ? "02k" : "02", tone: "muted", chips: [EXP, { t: t("rs.chip.off"), tone: "muted" }],
      kv: kept, lines: [t("rs.intro")], box: { t: t("rs.noProvider"), tone: "muted" },
      buttons: [{ id: "about", t: t("rs.about"), focus: true }, ...del], note: busyNote };
  }
  if (!s.enabled) {
    const legacy = s.legacy_notice;
    return { ...base, id: (legacy ? "07" : "03") + (s.proposals > 0 ? "k" : ""), tone: "muted",
      chips: [EXP, { t: t("rs.chip.off"), tone: "muted" }], kv: kept,
      lines: [t("rs.intro")],
      box: legacy ? { t: t("rs.legacy"), tone: "info" } : s.stale_consent ? { t: t("rs.stale"), tone: "info" } : undefined,
      buttons: [...(legacy
        ? [{ id: "closeNotice", t: t("rs.closeNotice"), focus: true }, { id: "turnOn", t: t("rs.turnOn") }]
        : [{ id: "turnOn", t: t("rs.turnOn"), focus: true }]), ...del],
      note: busyNote ?? t("rs.turnOnSendsNothing") };
  }
  if (!s.provider_available) {
    return { ...base, id: "08", tone: "warn", chips: [EXP, { t: t("rs.chip.noProvider"), tone: "warn" }],
      lines: [t(s.proposals > 0 ? "rs.missing.kept" : "rs.missing")],
      buttons: [{ id: "turnOff", t: t("rs.turnOff"), focus: true }, ...del], note: busyNote };
  }
  return { ...base, id: s.running > 0 && s.proposals > 0 ? "30" : "05", tone: "info",
    chips: [EXP, { t: t("rs.chip.on"), tone: "ok" }],
    kv: [[t("rs.k.since"), t("rs.raw", { s: s.granted_at ? date(s.granted_at) : "—" })],
         [t("rs.k.provider"), t("rs.v.provider", { name: s.provider_name || "—" })],
         [t("rs.k.proposals"), t(s.proposals === 1 ? "rs.v.games.one" : "rs.v.games", { n: s.proposals })]],
    lines: [t("rs.onlyWhenAsked")],
    buttons: [{ id: "turnOff", t: t("rs.turnOff"), focus: true }, ...del], note: busyNote };
}

/** Advanced settings: the settings-file index row (screen 09) */
export function indexRow(lu: { present: boolean; entries: number; licence: boolean } | null) {
  if (!lu) return null;
  return lu.present
    ? { name: t("rs.index"), detail: t("rs.index.present", { n: lu.entries }), chip: { t: t("rs.index.in"), tone: "ok" as Tone }, note: null }
    : { name: t("rs.index"), detail: t("rs.index.absent"), chip: { t: t("rs.index.out"), tone: "warn" as Tone },
        note: t("rs.index.absentNote") };
}

// ----- the game's card on Optimize (screens 10-13, 16-19, 21, 25, 29)
const ERROR_SCREEN: Record<string, [string, string]> = {
  // code → [screen, i18n stem]
  not_signed_in: ["16", "rs.err.signin"],
  quota: ["16q", "rs.err.quota"],
  offline: ["16o", "rs.err.offline"],
  provider_error: ["16e", "rs.err.provider"],
  timeout: ["17", "rs.err.timeout"],
  no_valid_changes: ["13", "rs.err.nothing"],
  changed: ["29", "rs.err.changed"],
};

export function gameCard(g: GameResearch | null, last: Outcome | null, now: number, applied: boolean,
                         busyName: string): Card | null {
  if (!g) return null;
  const empty = { kv: [] as [T, T][], lines: [] as T[], chips: [EXP] };
  const failed = last && !last.ok ? last : null; // the last attempt, kept apart from the proposal in force
  if (g.running) {
    const min = g.started ? Math.max(0, Math.floor((now - g.started) / 60)) : 0;
    return { ...empty, id: "11", tone: "info", title: t("rs.game.running"),
      kv: [[t("rs.k.startedAgo"), t(min === 1 ? "rs.v.min.one" : "rs.v.min", { n: min })]],
      lines: [t("rs.game.runningNote"), ...(g.done ? [t("rs.game.previousKept")] : [])],
      buttons: [{ id: "cancel", t: t("rs.cancel"), focus: true }] };
  }
  // A stored proposal is always shown and discardable: with the research off, revoked or without Claude Code too
  if (g.done) return proposalCard(g, failed, applied);
  if (!g.enabled || !g.file) return null; // off, or nothing to research: nothing about AI (14, 22)
  const title = t("rs.game.title");
  if (g.provider === false) {
    return { ...empty, id: "21", tone: "muted", title, lines: [t("rs.game.noProvider")], buttons: [] };
  }
  if (!g.available) {
    // A checked bundled profile wins: a proposal would never be used, so no quota is spent on one
    return g.checked ? { ...empty, id: "22c", tone: "muted", title, lines: [t("rs.game.checked")], buttons: [] } : null;
  }
  const preview: Button = { id: "preview", t: t("rs.preview") }; // never where focus lands (design 10)
  if (g.busy_other != null) {
    return { ...empty, id: "18", tone: "muted", title, lines: [t("rs.game.busy", { game: busyName })],
      buttons: [{ ...preview, disabled: true }] };
  }
  if (failed && (failed.code === "cancelled" || failed.code === "revoked")) {
    return { ...empty, id: "19", tone: "info", title, lines: [t("rs.game.cancelled"), t("rs.game.offer")],
      buttons: [preview] };
  }
  if (failed) {
    const [id, stem] = errorOf(failed);
    if (failed.code === "changed") {
      return { ...empty, id, tone: "warn", title: t(`${stem}.title`), lines: [t(`${stem}.body`)],
        buttons: [{ ...preview, focus: true }] };
    }
    const quiet = failed.code === "no_valid_changes";
    return { ...empty, id, tone: quiet ? "muted" : "warn", title: t(`${stem}.title`), lines: [t(`${stem}.body`)],
      box: id === "16e" || id === "16"
        ? { t: t("rs.err.answer", { s: (failed.error || "").slice(0, 160) }), tone: "muted" } : undefined,
      buttons: [{ id: "preview", t: t("rs.retry") }], note: t("rs.retryQuota") };
  }
  return { ...empty, id: "10", tone: "info", title, lines: [t("rs.game.offer")], buttons: [preview] };
}

/** [screen, i18n stem] of a failed attempt; an unknown code shows what the provider said (16e) */
const errorOf = (o: Outcome): [string, string] => ERROR_SCREEN[o.code || ""] ?? ERROR_SCREEN.provider_error;

/** The proposal in force (12, 25, kept after turning off, not used), with the last attempt's failure apart */
function proposalCard(g: GameResearch, failed: Outcome | null, applied: boolean): Card {
  const d = g.done!;
  const kv: [T, T][] = [];
  if (d.valid != null && d.suggested != null) kv.push([t("rs.k.valid"), t("rs.v.valid", { n: d.valid, of: d.suggested })]);
  if (g.confidence) kv.push([t("rs.k.certainty"), t(`rs.conf.${g.confidence}`)]);
  const hosts = (g.sources || []).map((u) => u.replace(/^https?:\/\/(www\.)?/, "").split("/")[0])
    .filter((v, i, a) => v && a.indexOf(v) === i);
  if (hosts.length) kv.push([t("rs.k.sources"), t("rs.raw", { s: hosts.slice(0, 3).join(", ") })]);
  const used = g.used !== false;
  const canAgain = g.enabled && g.available && g.provider !== false && g.busy_other == null;
  const id = !used ? "12u" : !g.enabled ? "12k" : applied ? "25" : "12";
  const lines = [t(!used ? "rs.game.unused" : !g.enabled ? "rs.game.keptOff" : applied ? "rs.game.overApplied" : "rs.game.readyNote")];
  let box: Card["box"];
  if (failed) {
    const cancelled = failed.code === "cancelled" || failed.code === "revoked";
    box = cancelled ? { t: t("rs.last.cancelled"), tone: "info" } : { t: t(`${errorOf(failed)[1]}.title`), tone: "warn" };
    lines.push(t("rs.game.previousKept"));
  }
  return { id, tone: used ? "info" : "muted", title: t(used ? "rs.game.ready" : "rs.game.readyUnused"),
    chips: [EXP], kv, lines, box, // the game's header names it (proposalChip, design 24)
    buttons: [...(used ? [{ id: "table", t: t("rs.table"), focus: true }] : []),
              { id: "discard", t: t("rs.discard"), focus: !used },
              ...(canAgain ? [{ id: "preview", t: t("rs.again") }] : [])],
    note: canAgain ? t("rs.againNote") : undefined };
}

/** The game's state chip while an AI proposal waits to be applied (12, 24) */
export const proposalChip = (g: GameResearch | null, applied: boolean): { t: T; tone: Tone } | null =>
  g?.done && g.used !== false && !applied ? { t: t("rs.chip.proposal"), tone: "ai" } : null;

// ----- keeping the screens current
/** A research event for `eventAppid`: does the game on screen need its data again? Its own research, the one that
 * blocked it (busy), or any while it shows one running. */
export const reloadOn = (viewAppid: number, g: GameResearch | null | undefined, eventAppid: number) =>
  eventAppid === viewAppid || g?.busy_other === eventAppid || !!g?.running || g?.busy_other != null;

/** Answers that arrive after a newer request was made are dropped: begin() before asking, fresh(n) on arrival. */
/** Advanced settings: how long its state may take before the section offers Retry instead of waiting forever */
export const LOAD_TIMEOUT_MS = 6000;
/** A promise that rejects after `ms` (a backend that never answers) */
export function withTimeout<T>(p: Promise<T>, ms: number): Promise<T> {
  return new Promise<T>((ok, no) => {
    const id = setTimeout(() => no(new Error("timeout")), ms);
    p.then((v) => { clearTimeout(id); ok(v); }, (e) => { clearTimeout(id); no(e); });
  });
}
/** The research state when an answer carries all of it (set_research returns it after a change), else null */
const SETTINGS_KEYS: (keyof Settings)[] = ["enabled", "stale_consent", "consent_version", "provider", "provider_name",
  "provider_available", "granted_at", "runs", "running", "legacy_marker", "legacy_notice", "proposals"];
export function asSettings(r: unknown): Settings | null {
  if (!r || typeof r !== "object" || (r as any).ok === false) return null;
  return SETTINGS_KEYS.every((k) => k in (r as object)) ? (Object.fromEntries(SETTINGS_KEYS.map((k) => [k, (r as any)[k]])) as Settings) : null;
}
/** A research change: from a write of this console that succeeded (`mutated`, with the new state when its answer
 * carried it) or an event (a research that ended). After a write the shown state is no longer valid. */
export type Change = { mutated?: boolean; state?: Settings | null };
/** What Advanced settings shows while open: its card only from this opening's own answer */
export type AdvPhase = "loading" | "ready" | "failed";

export function latest() {
  let n = 0;
  return { begin: () => ++n, fresh: (k: number) => k === n };
}

/** How often the running card's elapsed time is redrawn (ms), and whether it must be */
export const TICK_MS = 30_000;
export const ticks = (g: GameResearch | null | undefined, s?: Settings | null) => !!g?.running || (s?.running ?? 0) > 0;

// ----- 27: what is sent, all of it, before the research can start
export function previewView(p: Preview, deviceName: string) {
  if (!p.ok || !p.request) return { ok: false as const, error: t("rs.raw", { s: p.error || "" }) };
  const r = p.request;
  return {
    ok: true as const,
    game: t("rs.raw", { s: [r.name || "—", r.engine].filter(Boolean).join(" · ") }),
    device: t("rs.raw", { s: deviceName }),
    head: t(r.settings.length === 1 ? "rs.pv.all.one" : "rs.pv.all", { n: r.settings.length }),
    rows: r.settings.map((s) => [s.label, s.value] as [string, string]),
    note: t(p.removed ? (p.removed === 1 ? "rs.pv.note.one" : "rs.pv.note") : "rs.pv.noteNone", { n: p.removed || 0 }),
    canResearch: r.settings.length > 0 && !!r.name && !!p.digest,
    shortcut: !!p.shortcut,
  };
}

// ----- 04/15: the consent notice, section by section (each one focusable so the pad walks through all of it)
export const CONSENT_SECTIONS = ["who", "what", "notSent", "cost", "when", "result"] as const;
export const consentKeys = () => [
  "rs.consent.title", "rs.consent.lead", "rs.consent.foot", "rs.consent.notNow", "rs.consent.turnOn", "rs.consent.close",
  ...CONSENT_SECTIONS.flatMap((s) => [`rs.consent.${s}.k`, `rs.consent.${s}.v`]),
];

// ----- what a backend answer means for the panel
export const startError = (code: string | undefined) =>
  code === "changed" || code === "preview_required" ? "changed" : code || "provider_error";

/** Every key a card uses, for the tests (ES and EN must have them all) */
export function keysOf(c: Card | null): string[] {
  if (!c) return [];
  const all: T[] = [c.title, ...c.chips.map((x) => x.t), ...c.lines, ...c.kv.flat(), ...c.buttons.map((b) => b.t)];
  if (c.box) all.push(c.box.t);
  if (c.note) all.push(c.note);
  return all.map((x) => x.k);
}

// ----- 04/27: has the player really seen the end? (Steam mounts these dialogs in another document)
export type Rect = { top: number; bottom: number; height: number };
/** Steam's bottom bar (MENU / SELECT, BACK) is drawn over the main window: about 40 CSS px seen on the ROG Ally X
 * (V2). What is under it doesn't show, so the usable window ends above it. */
export const STEAM_BAR_PX = 44;
/** The scrolling must stand still this long, and the end show in two samples this far apart, before it counts:
 * a fling that passes the end and bounces back never unlocks anything (V2). */
export const SETTLE_MS = 180, SAMPLE_MS = 120;
/** Right after the end unlocks, Steam may scroll the box back to the element that holds the document's focus (after a
 * touch read that is still the first part: V3). For this long the box keeps the reader's position, unless the reader
 * moved it (touch, wheel, pointer, key) or the pad moved the focus. */
export const HOLD_MS = 800;
/** How long the box stands still after a touch or wheel scroll before the document's focus is moved onto what shows:
 * shorter than SETTLE_MS + SAMPLE_MS, so it is in place before unlocking re-renders the buttons */
export const FOCUS_IDLE_MS = 120;
/** A dialog hands its first focus to Cancel; Steam taking it back to where it opened within this is Steam, later the
 * player (who went back there) */
export const RETAKE_MS = 150;
/** Steady unless the reader acted: the scroll position to put back, or null to leave it alone */
export function holdPosition(h: { at: number; pos: number; focus: number }, now: { t: number; pos: number; focus: number; input: boolean }): number | null {
  if (now.input || now.t - h.at > HOLD_MS || now.focus !== h.focus) return null;
  return Math.abs(now.pos - h.pos) > 2 ? h.pos : null;
}
/** Less than this showing of the box is no window to read in: nothing counts as seen through it */
export const MIN_VISIBLE_PX = 60;
export type EndMetrics = { foot: Rect; box: Rect; viewport: { height: number; bottom?: number }; styled: boolean;
  /** what the containers around the box let show (their overflow clips it), if any clips */
  clip?: { top: number; bottom: number } };
/** True only when the dialog's own stylesheet is applied (styled), its scrolling box has a height and fits the
 * screen, and the last part is visible inside both. A box without height, without styles or taller than the screen
 * never counts: it would say "seen" for text that is off screen. */
export function endSeen(m: EndMetrics | null | undefined): boolean {
  if (!m || !boxBounded(m) || !(m.foot.height > 0)) return false;
  const { foot, box, viewport } = m;
  const top = Math.max(box.top, 0, m.clip?.top ?? 0);
  const bottom = Math.min(box.bottom, usable(viewport), m.clip?.bottom ?? Infinity);
  if (!(bottom - top >= MIN_VISIBLE_PX)) return false;
  // its bottom edge is on screen, and all of it too unless it is taller than what shows
  return foot.bottom <= bottom + 1 && foot.bottom >= top && (foot.top >= top - 1 || foot.height > bottom - top);
}
/** The scrolling box is styled, has a height and fits the usable window (not one that grows past it) */
export function boxBounded(m: EndMetrics | null | undefined): boolean {
  if (!m || !m.styled) return false;
  const { box, viewport } = m;
  return box.height > 0 && viewport.height > 0 && box.height <= usable(viewport) + 1;
}
/** Where the window stops showing: its height, or above Steam's bar when measured */
const usable = (v: { height: number; bottom?: number }) => Math.min(v.height, v.bottom ?? v.height);
/** Two samples SAMPLE_MS apart after the scrolling stopped: the same scroll position, the end on screen in both */
export function endSettled(a: EndMetrics | null, b: EndMetrics | null, scrollA: number, scrollB: number): boolean {
  return !!a && !!b && scrollA === scrollB && endSeen(a) && endSeen(b) && Math.abs(a.foot.top - b.foot.top) < 1;
}
