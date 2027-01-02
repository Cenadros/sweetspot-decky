// The Measure tab's presentation rules (block U2.1). Pure: no Decky, no backend calls, no translations, so it can be
// tested with node (tests/frontend/measure.test.ts). The evidence itself (what each session is good for, the target
// margin, which sessions are compared) is decided by the backend (py_modules/advisor/evidence.py): this module only
// picks which of the backend's reasons the player sees, and where.

/** One use of a session, as evidence.assess returns it. */
export type Use = { ok: boolean; why: string | null; confidence?: string | null; attributed?: boolean };
export type Ev = { observation: boolean; fps: Use; power: Use; graphics: Use };

/** performance.py's verdict on a session. */
export type PerfState = "met" | "reached" | "unstable" | "below" | "unknown";

/** A history item from get_sessions (a recorded session or an unexpected close). */
export type MeasureItem = {
  kind: "ses" | "crash";
  at: string;
  sid?: string; // a session's identity (evidence.sid): the at is only to the minute
  min: number;
  fps?: number | null;
  low?: number | null;
  w?: number | null;
  bat?: number | null;
  fps_n?: number;
  apu_n?: number;
  tgt?: number | null;
  reached?: boolean | null; // held, smoothness included; null: can't be said
  perf?: { state: PerfState; reasons?: string[] } | null;
  legacy?: boolean;
  mixed?: boolean;
  ev?: Ev;
  tool?: string | null;
  reasons?: string[];
  ctx0?: { plugged?: boolean } | null;
  gk?: string | null;
};

/** A comparison Measure shows (evidence.observed). a is the older session. */
export type Observed = {
  comparable: true;
  confidence: "high" | "low";
  limit: [number, number];
  w: [number, number];
  fps: [number, number];
  low: [number | null, number | null];
  min: [number | null, number | null];
  delta_w: number;
  delta_fps: number;
  pct_w: number | null;
  target: number | null;
  sids: [string, string];
  trace: { a: string; b: string; context: { graphics?: unknown } };
};

/** What's known of the power limits played as the game is set up now (powersearch.told). Told, never proposed. */
export type Limits = {
  state: string;
  lowest_measured: number | null;
  lowest_stable: number | null;
  highest_failed: number | null;
  tried: { limit: number; state: string; met: number; missed: number }[];
  floor: boolean; // the lowest measured is the least the console takes
  control: string | null; // whose the limit is, when it's in other hands
};
export type Line = { key: string; vars?: Record<string, string | number> };
export type LimitsView = { tone: Tone; head: Line; why: Line | null; rows: { w: number; line: Line }[]; control: Line | null };

const LIMIT_STATES = new Set(["unconfirmed", "short", "contradiction", "unverified", "nothing", "context_unknown", "generated", "fps_pending"]);
const LIMIT_ROWS = new Set(["holds", "fails", "held_once", "failed_once", "mixed", "smoothness_unknown"]);
const LIMIT_HANDS = new Set(["auto_tdp", "external", "manual", "limit_pending", "no_control"]);

/** What Measure says of them. "Proven stable" only of the backend's lowest_stable; the lowest measured is told as that, and no more. A state
 * this version doesn't know concludes nothing. */
export function limitsView(l: Limits | null | undefined): LimitsView | null {
  if (!l) return null;
  const rows = l.tried.flatMap((x) => {
    const s = x.state === "unclear" ? "mixed" : x.state;
    return LIMIT_ROWS.has(s) ? [{ w: x.limit, line: { key: `m3.pl.r.${s}`, vars: { m: s === "fails" ? x.missed : x.met, n: x.met + x.missed } } }] : [];
  });
  const hands = l.control === "auto_unknown" ? "external" : l.control;
  const rest = { rows, control: hands && LIMIT_HANDS.has(hands) ? { key: `m3.pl.c.${hands}` } : null };
  if (l.state === "stable" && l.lowest_stable != null && l.highest_failed != null)
    return { tone: "ok", head: { key: "m3.pl.stable", vars: { w: l.lowest_stable } }, why: { key: "m3.pl.stable.why", vars: { b: l.highest_failed } }, ...rest };
  // one under it held too, with another in between that fell short: it isn't the lowest one that did
  const under = l.state === "measured" && l.tried.some((x) => x.state === "holds" && l.lowest_measured != null && x.limit < l.lowest_measured);
  if (!under && (l.state === "measured" || l.state === "stable") && l.lowest_measured != null)
    return { tone: "no", head: { key: "m3.pl.measured", vars: { w: l.lowest_measured } }, why: { key: l.floor ? "m3.pl.measured.floor" : "m3.pl.measured.why" }, ...rest };
  const none = l.tried.every((x) => x.state === "fails" || x.state === "failed_once"); // (with one in doubt, it can't be said that all of them do)
  const s = under ? "contradiction" : l.state === "short" || l.state === "out_of_reach" ? (none ? "short" : "unconfirmed") : LIMIT_STATES.has(l.state) ? l.state : "nothing";
  return { tone: s === "short" || s === "contradiction" ? "warn" : "no", head: { key: `m3.pl.${s}` }, why: null, ...rest };
}

/** The view a response belongs to: the game, its priority and its FPS target. */
export const viewKey = (appid: number, goal: string, fps: number | null) => `${appid}|${goal}|${fps ?? ""}`;

/** A response still belongs to what is on screen: the backend's echo matches the view, and no newer request left. */
export function current(
  view: string,
  echo: { appid?: number; goal?: string | null; fps?: number | null } | null | undefined,
  seq: number,
  latest: number
): boolean {
  if (!echo || seq !== latest) return false;
  return viewKey(echo.appid ?? -1, echo.goal ?? "", echo.fps ?? null) === view;
}

/** A comparison's identity: its two sessions. */
export const cmpId = (c: Observed) => c.sids.join("~");

/** A history row's identity: the session's own (evidence.sid), or for an unexpected close its kind and time. */
export const rowId = (h: MeasureItem) => (h.kind === "ses" && h.sid ? `ses:${h.sid}` : `${h.kind}:${h.at}`);

// The context keys a "changed:" reason may list, most telling first (evidence.SAME_KEYS and "unknown").
const CHANGED_ORDER = ["unknown", "plugged", "power", "fps_limit", "goal", "target", "gfx", "version", "where"];

/** The translation key for a backend reason ("changed:plugged,power" → "r.changed.plugged"). */
export function reasonKey(why: string | null | undefined, legacy = false): string | null {
  if (!why) return null;
  if (why.startsWith("changed:")) {
    const keys = why.slice(8).split(",");
    const k = CHANGED_ORDER.find((x) => keys.includes(x)) ?? keys[0];
    if (k === "unknown" && legacy) return "r.legacy";
    return `r.changed.${k}`;
  }
  return `r.${why}`;
}

// Reasons that belong to the game or the device, not to one session: never a warning on each row (the summary
// says them once).
const GAME_WIDE = new Set(["no_watts", "graphics_unknown", "limit_unknown", "auto_unknown", "graphics_unconfirmed", "fg_on", "fg_ambiguous"]);

export type RowWarn = { key: string; vars?: Record<string, string | number> } | null;

/** The one warning a history row shows, if any: why it is only history, a missed target, or why its power use
 * isn't compared (only reasons of that session). */
export function rowWarn(h: MeasureItem): RowWarn {
  if (h.kind === "crash") return { key: "m3.d.crash", vars: { n: Math.max(1, Math.round(h.min)) } };
  const ev = h.ev;
  if (!ev) return null;
  if (!ev.fps.ok) return { key: "m3.row.history", vars: { why: reasonKey(ev.fps.why, h.legacy) ?? "" } };
  if (h.reached === false && h.tgt) return { key: "m3.row.miss", vars: { fps: h.fps ?? 0, tgt: h.tgt } }; // the reading, unrounded: the margin is exact
  if (h.perf?.state === "unstable" && h.tgt) return { key: "m3.row.unstable", vars: { fps: h.fps ?? 0, tgt: h.tgt } };
  const pw = ev.power.why;
  if (!ev.power.ok && h.w != null && pw && !GAME_WIDE.has(pw) && !(pw === "changed:unknown" && h.legacy))
    return { key: "m3.row.power", vars: { why: reasonKey(pw, h.legacy) ?? "" } };
  return null;
}

export type UseLine = { use: "fps" | "power" | "graphics"; ok: boolean; why: string | null; next: string | null };

/** The three uses of a session for its detail, each with the reason and next step keys to show. */
export function useLines(h: MeasureItem): UseLine[] {
  const ev = h.ev;
  if (!ev) return [];
  const line = (use: UseLine["use"], u: Use, okKey: string): UseLine => {
    if (u.ok) return { use, ok: true, why: u.attributed ? "m3.ok.fps.attributed" : okKey, next: null };
    const k = reasonKey(u.why, h.legacy);
    return { use, ok: false, why: k, next: k ? `${k}.next` : null };
  };
  return [
    line("fps", ev.fps, "m3.ok.fps"),
    line("power", ev.power, ev.power.confidence === "low" ? "m3.ok.power.low" : "m3.ok.power"),
    line("graphics", ev.graphics, "m3.ok.graphics"),
  ];
}

export type Tone = "ok" | "warn" | "no";

/** A session's verdict on the target, for its detail. "Reached" is only said of one that held it smoothly; a median at
 * the target with drops, or with nothing to tell how smooth it was, says that. */
export function heldLine(h: MeasureItem): { tone: Tone; key: string } | null {
  if (!h.tgt || h.fps == null) return null;
  switch (h.perf?.state) {
    case "met": return { tone: "ok", key: "m3.v.reached" };
    case "below": return { tone: "warn", key: "m3.v.missed" };
    case "unstable": return { tone: "warn", key: "m3.v.unstable" };
    case "reached": return { tone: "no", key: "m3.v.median" };
    default: return { tone: "no", key: "m3.v.unsure" };
  }
}

export type Held = { tone: Tone; key: string; parts: { key: string; k: number }[] };
/** The summary's verdict: all of them held it, none reached it, or how many of each. Sessions nothing can be said of are
 * counted as such, never as reached nor as missed. */
export function heldSummary(states: Partial<Record<PerfState, number>> | null | undefined, n: number): Held {
  const c = (s: PerfState) => states?.[s] ?? 0;
  if (n > 0 && c("met") >= n) return { tone: "ok", key: "m3.reach.ok", parts: [] };
  if (n > 0 && c("below") >= n) return { tone: "warn", key: "m3.reach.none", parts: [] };
  const known = c("met") + c("below") + c("unstable");
  const parts = [
    { key: "m3.reach.p.met", k: c("met") },
    { key: "m3.reach.p.below", k: c("below") },
    { key: "m3.reach.p.unstable", k: c("unstable") },
    { key: "m3.reach.p.unsure", k: Math.max(0, n - known) },
  ].filter((p) => p.k > 0);
  return { tone: c("below") + c("unstable") > 0 ? "warn" : "no", key: "m3.reach.mix", parts };
}

/** Why there is no comparison to show, from the sessions of the group (history items at this target): no watts,
 * graphics unreadable, fewer than two sessions fit to compare, or fit ones but no pair sharing its context at two
 * different power limits. */
export function noComparison(rows: MeasureItem[]): "no_watts" | "graphics" | "few" | "no_pair" {
  const withW = rows.filter((r) => r.kind === "ses" && r.w != null && r.ev?.fps.ok);
  if (!withW.length) return "no_watts";
  if (withW.every((r) => r.ev?.power.why === "graphics_unknown")) return "graphics";
  return withW.filter((r) => r.ev?.power.ok).length >= 2 ? "no_pair" : "few";
}

/** One answer of the backend for the view on screen: the data, whether the last refresh failed (stale: the data
 * shown is the last good one) or there is none (err), and when it was loaded. */
export type Slot<T> = { key: string; d?: T; err?: boolean; stale?: boolean; at?: number };

/** The slot after a request for `key` settled. A failure keeps the last good data of the same view, marked stale;
 * with none (or another view's) it is an error. A success replaces it and clears the mark. */
export function settle<T>(prev: Slot<T> | null, key: string, r: { ok: true; d: T; at: number } | { ok: false }): Slot<T> {
  if (r.ok) return { key, d: r.d, at: r.at };
  return prev?.key === key && prev.d !== undefined ? { ...prev, stale: true } : { key, err: true };
}

/** The comparisons whose two sessions are in the history shown: after one of the two answers failed to refresh,
 * a comparison from another version of the history is never shown against it. */
export function linked(obs: Observed[], hist: MeasureItem[], all?: string[] | null): Observed[] {
  // every session's identity in that answer (get_sessions "sids"); the history shown is only the latest 12
  const ids = new Set(all ?? hist.filter((h) => h.kind === "ses" && h.sid).map((h) => h.sid as string));
  return obs.filter((c) => Array.isArray(c.sids) && c.sids.every((x) => ids.has(x)));
}
