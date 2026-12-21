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
  if (!s.enabled && !s.provider_available) {
    return { ...base, id: "02", tone: "muted", chips: [EXP, { t: t("rs.chip.off"), tone: "muted" }],
      lines: [t("rs.intro")], box: { t: t("rs.noProvider"), tone: "muted" },
      buttons: [{ id: "about", t: t("rs.about"), focus: true }] };
  }
  if (!s.enabled) {
    const legacy = s.legacy_notice;
    return { ...base, id: legacy ? "07" : "03", tone: "muted", chips: [EXP, { t: t("rs.chip.off"), tone: "muted" }],
      lines: [t("rs.intro")],
      box: legacy ? { t: t("rs.legacy"), tone: "info" } : s.stale_consent ? { t: t("rs.stale"), tone: "info" } : undefined,
      buttons: legacy
        ? [{ id: "closeNotice", t: t("rs.closeNotice"), focus: true }, { id: "turnOn", t: t("rs.turnOn") }]
        : [{ id: "turnOn", t: t("rs.turnOn"), focus: true }],
      note: t("rs.turnOnSendsNothing") };
  }
  const del: Button[] = s.proposals > 0
    ? [{ id: "delete", t: t("rs.delete"), disabled: s.running > 0 }] : [];
  const busyNote = s.proposals > 0 && s.running > 0 ? t("rs.deleteBusy") : undefined;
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
  if (!g || !g.enabled || !g.file) return null; // off, or nothing to research: nothing about AI (14, 22)
  const title = t("rs.game.title");
  const empty = { kv: [] as [T, T][], lines: [] as T[], chips: [EXP] };
  if (g.provider === false) {
    return { ...empty, id: "21", tone: "muted", title, lines: [t("rs.game.noProvider")], buttons: [] };
  }
  if (g.running) {
    const min = g.started ? Math.max(0, Math.floor((now - g.started) / 60)) : 0;
    return { ...empty, id: "11", tone: "info", title: t("rs.game.running"),
      kv: [[t("rs.k.startedAgo"), t(min === 1 ? "rs.v.min.one" : "rs.v.min", { n: min })]],
      lines: [t("rs.game.runningNote")], buttons: [{ id: "cancel", t: t("rs.cancel"), focus: true }] };
  }
  const preview: Button = { id: "preview", t: t("rs.preview") }; // never where focus lands (design 10)
  if (g.busy_other != null) {
    return { ...empty, id: "18", tone: "muted", title, lines: [t("rs.game.busy", { game: busyName })],
      buttons: [{ ...preview, disabled: true }] };
  }
  if (last && !last.ok && last.code !== "cancelled" && last.code !== "revoked") {
    const [id, stem] = ERROR_SCREEN[last.code || ""] ?? ERROR_SCREEN.provider_error; // unknown: what the provider said
    if (last.code === "changed") {
      return { ...empty, id, tone: "warn", title: t(`${stem}.title`), lines: [t(`${stem}.body`)],
        buttons: [{ ...preview, focus: true }] };
    }
    const quiet = last.code === "no_valid_changes";
    return { ...empty, id, tone: quiet ? "muted" : "warn", title: t(`${stem}.title`), lines: [t(`${stem}.body`)],
      box: id === "16e" || id === "16"
        ? { t: t("rs.err.answer", { s: (last.error || "").slice(0, 160) }), tone: "muted" } : undefined,
      buttons: [{ id: "preview", t: t("rs.retry") }], note: t("rs.retryQuota") };
  }
  if (last && !last.ok && (last.code === "cancelled" || last.code === "revoked")) {
    return { ...empty, id: "19", tone: "info", title, lines: [t("rs.game.cancelled"), t("rs.game.offer")],
      buttons: [preview] };
  }
  if (g.done) {
    const d = g.done;
    const kv: [T, T][] = [];
    if (d.valid != null && d.suggested != null) kv.push([t("rs.k.valid"), t("rs.v.valid", { n: d.valid, of: d.suggested })]);
    if (g.confidence) kv.push([t("rs.k.certainty"), t(`rs.conf.${g.confidence}`)]);
    const hosts = (g.sources || []).map((u) => u.replace(/^https?:\/\/(www\.)?/, "").split("/")[0])
      .filter((v, i, a) => v && a.indexOf(v) === i);
    if (hosts.length) kv.push([t("rs.k.sources"), t("rs.raw", { s: hosts.slice(0, 3).join(", ") })]);
    return { ...empty, id: applied ? "25" : "12", tone: "info", title: t("rs.game.ready"), kv,
      lines: [t(applied ? "rs.game.overApplied" : "rs.game.readyNote")],
      buttons: [{ id: "table", t: t("rs.table"), focus: true }, { id: "discard", t: t("rs.discard") },
                { id: "preview", t: t("rs.again") }],
      note: t("rs.againNote") };
  }
  return { ...empty, id: "10", tone: "info", title, lines: [t("rs.game.offer")], buttons: [preview] };
}

/** The game's state chip while an AI proposal waits to be applied (12, 24) */
export const proposalChip = (g: GameResearch | null, applied: boolean): { t: T; tone: Tone } | null =>
  g?.enabled && g.done && !applied ? { t: t("rs.chip.proposal"), tone: "ai" } : null;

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
