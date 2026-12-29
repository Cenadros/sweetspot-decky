// The diagnosis' preview (docs/design/b08/DIAGNOSTICS.md): what's told of the document the backend made, and how it's asked for. No React
// nor Decky here: tests/frontend/diagnosis.test.ts. All that's shown comes from the document's own text, that's shown whole at the end; and that
// text, checked again, is all that's copied when the player asks for it.

export type Answer = { ok: boolean; text?: string };
/** A text (its key and what goes in it), or what's said as it is */
export type Said = { k: string; v?: Record<string, string | number> } | string;
export type Section = { title: string; rows: [Said, Said][] };
export type View = { sections: Section[]; raw: string[] };

export const SCHEMA = "sweetspot.diagnostics", V = 2;
/** It looks at every game: longer than other reads */
export const WAIT_MS = 30_000;
const PIECE = 600; // characters of the document that the pad goes through at each step
const ROWS = 5; // and rows of a section: more of them, at their longest, don't fit in a small window, and the pad would pass over what's in the middle

/** A section's rows, in the steps the pad goes through them */
export const steps = <T,>(rows: T[]): T[][] => Array.from({ length: Math.ceil(rows.length / ROWS) }, (_, i) => rows.slice(i * ROWS, (i + 1) * ROWS));

export const PARTS: Record<string, string> = { graphics: "caps.name.graphics", power: "caps.name.power", fps_limit: "caps.name.fps_limit",
  fps: "diag.m.fps", stability: "diag.m.stability", apu_w: "diag.m.apu_w", battery: "diag.m.battery", temp: "diag.m.temp", gpu: "diag.m.gpu" };
export const STATUSES = ["ready", "pending", "read_only", "external", "unavailable", "unknown", "failed"];
export const VERDICTS = ["met", "reached", "unstable", "below", "unknown"];
export const FIGURES: Record<string, string> = { fps_of_target_pct: "%", low_of_target_pct: "%", apu_w: "W", temp_c: "°C", gpu_pct: "%", battery_pct_h: "%/h", minutes: "min" };
export const CONSOLES: Record<string, string> = { rog_ally_x: "ROG Ally X", steam_deck_lcd: "Steam Deck LCD", steam_deck_oled: "Steam Deck OLED",
  rog_ally: "ROG Ally", legion_go: "Legion Go", legion_go_s: "Legion Go S", msi_claw: "MSI Claw" };

const some = (d: Record<string, number>) => Object.entries(d).filter(([, n]) => n > 0);

/** null: it isn't a document this version knows how to tell. t: a text by its key; num: a number as it's written in that language */
export function view(text: string, t: (k: string) => string, num: (n: number) => string): View | null {
  try {
    const d = JSON.parse(text);
    if (d.schema !== SCHEMA || d.v !== V) return null;
    const list = (d_: Record<string, number>, at: string) => some(d_).map(([k, n]) => `${t(at + k)}: ${num(n)}`).join(" · ") || "—";
    const figure = (k: string): Said => {
      const m = d.metrics[k], u = FIGURES[k];
      return m.p50 === null ? { k: m.n ? "diag.few" : "diag.none", v: { n: m.n } }
        : { k: "diag.spread", v: { mid: `${num(m.p50)} ${u}`, lo: num(m.p25), hi: num(m.p75), n: m.n } };
    };
    const all = (x: Record<string, number>) => Object.values(x).reduce((a, b) => a + b, 0);
    const left = all(d.left_out), doubt = d.sessions.total - all(d.sessions.verdicts); // (those with no verdict: it can't be told which session it is)
    const sections: Section[] = [
      { title: "diag.about", rows: [[{ k: "diag.version" }, d.plugin ? d.plugin.join(".") : "—"], [{ k: "diag.console" }, d.device ? CONSOLES[d.device] ?? { k: "diag.generic" } : "—"]] },
      { title: "diag.games", rows: [[{ k: "diag.total" }, num(d.games.total)], ...some(d.games.states).map(([k, n]): [Said, Said] => [{ k: `caps.state.${k}` }, num(n)])] },
      { title: "diag.can", rows: d.games.total ? Object.keys(PARTS).map((p): [Said, Said] => [{ k: PARTS[p] }, list(d.games.can[p].status, "diag.s.")]) : [] },
      { title: "diag.sessions", rows: [[{ k: "diag.total" }, num(d.sessions.total)], ...VERDICTS.filter((k) => d.sessions.verdicts[k]).map((k): [Said, Said] => [{ k: `diag.v.${k}` }, num(d.sessions.verdicts[k])]),
        ...(doubt > 0 ? [[{ k: "diag.doubt" }, num(doubt)] as [Said, Said]] : [])] },
      { title: "diag.metrics", rows: d.sessions.total ? Object.keys(FIGURES).map((k): [Said, Said] => [{ k: `diag.f.${k}` }, figure(k)]) : [] },
      { title: "diag.left", rows: left ? [[{ k: "diag.total" }, num(left)]] : [] },
    ];
    return {
      sections: sections.filter((s) => s.rows.length),
      raw: text.match(new RegExp(`.{1,${PIECE}}`, "gs")) ?? [],
    };
  } catch {
    return null; // it isn't what it should be
  }
}

// Every code there may be, as py_modules/advisor/diagnostics.py has them (the example in tests/frontend/fixtures keeps both the same)
export const STATES = ["incomplete", "analysing", "no_functions", "goal_missed", "improve", "not_optimized", "apply_pending", "measure_only", "measure_pending", "applied", "configured", "optimized"];
export const CAP_REASONS = ["no_file_yet", "file_missing", "binary", "not_found", "cloud", "template", "ambiguous", "unknown_scale", "profile_unchecked", "write_failed", "manual", "no_backend",
  "shortcut", "panel_owns", "panel_no_answer", "player_owns", "has_limit", "in_profile", "no_sensor", "plugged_in", "no_session_yet"];
export const VERDICT_REASONS = ["median", "readings", "lows", "one_dip", "fps_limit", "lows_unknown", "few_readings", "short_span", "sources_disagree", "no_target", "mixed", "changed", "fg_on", "fg_ambiguous"];
export const SESSION_REASONS = ["mixed", "short", "few_samples", "no_fps", "no_target", "fg_on", "fg_ambiguous", "no_watts", "coverage", "charger_unknown", "fps_limit_pending", "limit_pending",
  "auto_tdp", "auto_unknown", "limit_unknown", "player_changed", "graphics_unknown", "changed", "same_name_two_stories", "in_doubt"];
export const CHANGES = ["goal", "target", "fps_limit", "plugged", "power", "gfx", "where", "version", "unknown"];
export const LEFT = ["unknown_codes", "damaged", "too_many", "out_of_range", "unsure_owner"];
/** Each figure: the least and the most it can be, and how finely it's told */
export const BOUNDS: Record<string, [number, number, number]> = { fps_of_target_pct: [0, 1000, 1], low_of_target_pct: [0, 1000, 1], apu_w: [0, 200, 0.5], temp_c: [0, 150, 1], gpu_pct: [0, 100, 1],
  battery_pct_h: [0, 600, 1], minutes: [0, 1440, 1] };
export const MAX_BYTES = 16 * 1024, MAX_COUNT = 9999, ENOUGH = 5;

const has = (d: any, keys: string[]) => !!d && typeof d === "object" && !Array.isArray(d) && Object.keys(d).length === keys.length && keys.every((k) => Object.keys(d).includes(k));
const count = (n: unknown, most = MAX_COUNT) => Number.isInteger(n) && (n as number) >= 0 && (n as number) <= most;
const counts = (d: any, keys: string[]) => has(d, keys) && keys.every((k) => count(d[k]));
const spread = (m: any, [lo, hi, grain]: [number, number, number]) => {
  if (!has(m, ["n", "p25", "p50", "p75"]) || !count(m.n)) return false;
  const ps = [m.p25, m.p50, m.p75];
  return m.n < ENOUGH ? ps.every((x) => x === null)
    : ps.every((x) => typeof x === "number" && x >= lo && x <= hi && Number.isInteger(x / grain)) && ps[0] <= ps[1] && ps[1] <= ps[2];
};
/** It can be handed over: exactly this schema, with nothing else in it, written the way the backend does and no bigger than it may be.
 * Whatever has a name, a code or a text that isn't one of ours isn't, nor one that says a thing twice (what's read of it wouldn't be all it has) */
export function sound(text: unknown): text is string {
  if (typeof text !== "string" || text.length > MAX_BYTES || !/^[\x20-\x7e]+$/.test(text)) return false; // (ASCII: as many bytes as characters)
  try {
    const d = JSON.parse(text), g = d.games, s = d.sessions;
    return JSON.stringify(d) === text && has(d, ["schema", "v", "plugin", "device", "games", "sessions", "metrics", "left_out"]) && d.schema === SCHEMA && d.v === V
      && (d.plugin === null || (Array.isArray(d.plugin) && d.plugin.length === 3 && d.plugin.every((x: unknown) => count(x, 999))))
      && (d.device === null || (typeof d.device === "string" && (d.device === "generic" || Object.keys(CONSOLES).includes(d.device))))
      && has(g, ["total", "states", "can"]) && count(g.total) && counts(g.states, STATES)
      && has(g.can, Object.keys(PARTS)) && Object.values<any>(g.can).every((c) => has(c, ["status", "reason"]) && counts(c.status, STATUSES) && counts(c.reason, CAP_REASONS))
      && has(s, ["total", "verdicts", "verdict_reasons", "no_proof", "changed"]) && count(s.total) && counts(s.verdicts, VERDICTS)
      && counts(s.verdict_reasons, VERDICT_REASONS) && counts(s.no_proof, SESSION_REASONS) && counts(s.changed, CHANGES)
      && has(d.metrics, Object.keys(BOUNDS)) && Object.entries(BOUNDS).every(([k, b]) => spread(d.metrics[k], b)) && counts(d.left_out, LEFT);
  } catch {
    return false;
  }
}

/** missing: there's no clipboard to write to. denied: it said no. unsure: it hasn't said, or an older copy may still land over this one. refused: it isn't one to be copied */
export type Copy = "idle" | "copying" | "copied" | "missing" | "denied" | "unsure" | "refused";
/** How long the clipboard has to answer */
export const COPY_MS = 5_000;
type Write = (text: string) => Promise<void>;
// What the clipboard hasn't answered yet, of any dialog, as it can't be called back: how many copies of each text. It may never answer, so only
// a few texts are kept; the copies of any other are only counted, and taken for different ones
const MOST = 8;
const flying = new Map<string, number>();
let more = 0;
let crossings = 0; // how many times a copy has started with one of another text on its way
export const unanswered = () => ({ kept: flying.size, all: more + [...flying.values()].reduce((a, b) => a + b, 0) });
/** A copy that starts → done, to be called once it's answered: whether one of another text has been on its way at the same time. Then it can't be told which is there,
 * though that one's been answered too by now */
function starts(text: string): () => boolean {
  const alone = !more && [...flying.keys()].every((x) => x === text), kept = flying.has(text) || flying.size < MOST;
  if (!alone) crossings++;
  const then = crossings;
  if (kept) flying.set(text, (flying.get(text) ?? 0) + 1); else more++;
  return () => {
    const n = flying.get(text)! - 1;
    if (!kept) more--; else if (n) flying.set(text, n); else flying.delete(text);
    return !alone || crossings !== then;
  };
}
/** The copy button. It writes only when it's pressed, once at a time, that very text and nothing else. "copied" is only what the clipboard has said in time:
 * what it says later, or once the dialog's closed, isn't told. clip: the way to write there is at that moment, if any */
export function copier(text: string, clip: () => Write | null | undefined, on: (c: Copy) => void, within: (p: Promise<void>) => Promise<void>) {
  let busy = false, here = true;
  const say = (c: Copy) => { if (here) on(c); };
  return {
    press: async () => {
      if (busy || !here) return;
      if (!sound(text)) return say("refused");
      let write: Write | null | undefined;
      try { write = clip(); } catch { /* there's none it can get to */ }
      if (typeof write !== "function") return say("missing");
      busy = true;
      say("copying");
      let no = false, crossed = false;
      const answered = starts(text), done = () => { crossed = answered(); };
      let p: Promise<void>;
      const refused = (e: unknown) => { done(); no = true; throw e; };
      try {
        const r: any = write(text); // (at once: the press is what allows it)
        p = typeof r?.then === "function" ? Promise.resolve(r).then(done, refused) : Promise.reject(done()); // (with no answer to wait for, it can't be told)
      } catch (e) {
        p = Promise.reject(e).catch(refused);
      }
      try {
        await within(p);
        say(crossed ? "unsure" : "copied");
      } catch {
        say(no ? "denied" : "unsure");
      }
      busy = false;
    },
    gone: () => { here = false; },
  };
}

export type Phase = "idle" | "loading" | "failed";
/** The button (within: gives up when it takes too long): it asks only when it's pressed, once at a time. What comes once the panel has been left isn't shown, though it's open again */
export function asker(ask: () => Promise<Answer>, on: { phase: (p: Phase) => void; show: (text: string) => boolean },
  within: (p: Promise<Answer>) => Promise<Answer>) {
  let busy = 0, last = 0, here = true; // busy: the press that's being waited for
  return {
    press: async () => {
      if (busy || !here) return;
      const mine = (busy = ++last);
      on.phase("loading");
      const r = await within(Promise.resolve().then(ask)).catch(() => ({ ok: false }) as Answer);
      if (busy !== mine) return;
      busy = 0;
      on.phase(r.ok && r.text && on.show(r.text) ? "idle" : "failed");
    },
    gone: () => { here = false; busy = 0; on.phase("idle"); },
    back: () => { here = true; },
  };
}
