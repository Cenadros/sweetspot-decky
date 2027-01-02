// The first screen's summary (plan block 08): the goal, the state, what the player can do next and why, from what the backend decided and
// measured for the game on screen. Pure: no Decky, no calls, no translations (tests/frontend/firstscreen.test.ts). It decides nothing and does
// nothing: it says which of the panel's own buttons comes next, and never says that the target is held without the backend's verdict.
import type { Eval } from "./caps";

/** What the verdict goes by (main.py, _seen): the FPS each of its last sessions, two at most, was judged by, the oldest first. as_now: known to be played as
 * the game is set up now. */
export type Seen = { fps: (number | null)[]; min: number; n: number; at: string | null; as_now: boolean };
export type Said = { key: string; vars?: Record<string, string | number> };

export type Facts = {
  ev: Eval | null;
  whose: string | undefined; goal: string; fps: number | null; // what's on screen
  saving: boolean; // the target is being changed
  live: { avg: number; target: number; fps: number | null; near?: number | null } | null; // this very session falls short
  button: string | null; // the main button's own words, if it's there
  only: string; // with one thing to change, which: "15 W → 17 W"
  lower: number | null; // the lower target a button on screen offers
  copies: boolean; // there's a copy to go back to
  running: boolean; // the game's open: nothing is put back till it's closed
  working: boolean; // something's being applied: the button waits
  late: boolean; // the answer for what's on screen hasn't come in a good while
  dec: (n: number) => string;
};
export type First = { checking: boolean; next: Said; why: Said[]; measured: Said | null; seen: Seen | null };

const num = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);

/** The backend's answer, only if it's of the game, the priority and the target on screen: any other one says nothing of what's shown. */
export function ofThis(ev: Eval | null, whose: string | undefined, goal: string, fps: number | null): Eval | null {
  if (!ev || (ev.goal === "rendimiento" ? "bateria" : ev.goal) !== goal || // (an old "Performance" is Battery now, as in the panel)
      (ev.whose != null && whose !== undefined && ev.whose !== whose)) return null;
  return ev.perf?.target != null && ev.perf.target !== fps ? null : ev;
}

/** "55 and 56 FPS of 60 in the last two sessions played like this", or null: there's no figure to tell */
export function figures(s: Seen | null | undefined, target: number | null, dec: Facts["dec"]): Said | null {
  if (!s || !target || !s.fps.length || !s.fps.every(num)) return null;
  const [a, b] = (s.fps as number[]).map(dec);
  if (b === undefined) return { key: "fs.fps.one", vars: { a, t: target } };
  const how = s.as_now ? "now" : "goal"; // (not "your last two": there may be later ones, played another way)
  return a === b ? { key: `fs.fps.same.${how}`, vars: { a, t: target } } : { key: `fs.fps.two.${how}`, vars: { a, b, t: target } };
}

// Playing more wouldn't tell: why, and what would, if anything
const CANT: Record<string, [string, string]> = {
  graphics_unknown: ["fs.why.graphics", "fs.next.cant"], resolution_unknown: ["fs.why.resolution", "fs.next.cant"],
  power_unknown: ["fs.why.power", "fs.next.look"], fg_on: ["fs.why.fg_on", "fs.next.fg"], fg_ambiguous: ["fs.why.fg_ambiguous", "fs.next.fg"],
};

/** What's known of the target, and the figures it's from */
function proof(ev: Eval, target: number | null, dec: Facts["dec"]): { said: Said[]; again: Said } {
  const p = ev.perf, seen = p.seen ?? null, f = figures(seen, target, dec), lead = f ? [f] : [];
  const play: Said = { key: "fs.next.play" }, more: Said = { key: "fs.next.playAgain" };
  if (ev.caps.measure.fps?.status === "unavailable") return { said: [{ key: "fs.why.noFps" }], again: { key: "fs.next.cant" } };
  if (p.verdict === "meets") return { said: [...lead, { key: "fs.why.meets" }], again: { key: "fs.next.none" } };
  if (p.verdict === "misses") return { said: [...lead, { key: "fs.why.misses" }], again: { key: "fs.next.playOn" } };
  if (!p.evidence) return { said: [{ key: "fs.why.failed" }], again: { key: "fs.next.reopen" } }; // it couldn't be worked out
  const cant = CANT[p.evidence ?? ""];
  if (cant) return { said: [...lead, { key: cant[0] }], again: { key: cant[1] } };
  if (p.evidence === "unstable") return { said: [...lead, { key: "fs.why.unstable" }], again: more };
  if (p.evidence === "stability_unknown") return { said: [...lead, { key: "fs.why.stability" }], again: more };
  if (f) return { said: [f, { key: seen!.n > 1 ? "fs.why.disagree" : "fs.why.one" }], again: more };
  // (none judged as it's set up now: there may be others, played another way or too short)
  return { said: [{ key: p.sessions ? "fs.why.others" : target ? "fs.why.none" : "fs.why.noneAny", vars: { t: target ?? "" } }], again: play };
}

/** The average a game fell short with is kept as the very stop it was under (44.97, as 45): how far under isn't known, so it's told without a figure */
export const justUnder = (x: { avg: number; near?: number | null }): boolean => !!x.near && x.avg >= x.near;

/** What's on the first screen. `why` never says that something works beyond the backend's own verdict. */
export function firstScreen(x: Facts): First {
  const ev = x.saving ? null : ofThis(x.ev, x.whose, x.goal, x.fps);
  if (!ev) // still looking (or it couldn't): nothing's said of a game or a target that aren't these
    return x.late && !x.working
      ? { checking: true, next: { key: "fs.next.reopen" }, why: [{ key: "fs.why.failed" }], measured: null, seen: null }
      : { checking: true, next: { key: "fs.next.wait" }, why: [{ key: "fs.why.checking" }], measured: null, seen: null };
  const seen = ev.perf.seen ?? null, measured = figures(seen, x.fps, x.dec);
  const out = (next: Said, ...why: Said[]): First => ({ checking: false, next, why, measured, seen });
  const { said, again } = proof(ev, x.fps, x.dec);
  const has = (id: string) => ev.state.actions.some((a) => a.id === id);
  const press: Said | null = x.working ? { key: "fs.next.wait" } : x.button && has("optimize") ? (x.only ? { key: "fs.next.pressOne", vars: { b: x.button, what: x.only } } : { key: "fs.next.press", vars: { b: x.button } }) : null;
  const line = (code: string) => ev.state.lines.find((l) => l.code === code);
  const code = ev.state.code;

  if (code === "incomplete")
    return out(press ?? (x.copies ? { key: x.running ? "fs.next.closeRestore" : "fs.next.restore" } : { key: "fs.next.cant" }), { key: "fs.why.incomplete" });
  if (x.live)
    return out(x.working ? { key: "fs.next.wait" } : x.live.fps ? { key: "fs.next.live", vars: { fps: x.live.fps } } : { key: "fs.next.leave" },
      !x.live.near ? { key: "fs.why.live", vars: { a: Math.round(x.live.avg), t: x.live.target } }
        : justUnder(x.live) ? { key: "fs.why.liveUnder", vars: { n: x.live.near, t: x.live.target } }
        : { key: "fs.why.liveNear", vars: { a: x.dec(x.live.avg), n: x.live.near, t: x.live.target } });
  if (code === "no_functions") return out(has("recheck") ? { key: "fs.next.recheck" } : { key: "fs.next.cant" }, { key: "fs.why.noFunctions" });
  if (code === "analysing") return out({ key: "fs.next.wait" }, { key: "fs.why.checking" });
  if (code === "apply_pending") {
    const when = line("waiting")?.when ?? "confirm";
    return out({ key: `fs.next.waiting.${when}` }, { key: "fs.why.waiting" }, ...(measured ? said : []));
  }
  if (press) return out(press, ...said, ...(code === "improve" ? [{ key: "fs.why.improve" }] : []));
  if (code === "goal_missed" && x.lower) return out({ key: "fs.next.lower", vars: { fps: x.lower } }, ...said);
  if (has("open_once")) return out({ key: "fs.next.open" }, { key: ev.caps.graphics.reason === "file_missing" ? "fs.why.openGone" : "fs.why.open" });
  if (has("recheck")) return out({ key: "fs.next.recheck" }, ...said);
  return out(again, ...said);
}

/** Where the watts recommended come from, as the backend says it: never as measured if they aren't */
export function wattsFrom(part: { value: number | null; auto?: boolean; blocked?: string | null; source?: string | null; confidence?: string | null } | null | undefined): Said | null {
  if (!part || part.blocked || part.auto || !num(part.value)) return null;
  const from = part.confidence === "proven" ? "proven" : part.source === "local" ? "learned" : part.source === "profile" ? "profile" : "estimate";
  return { key: `fs.from.${from}`, vars: { w: part.value } };
}
