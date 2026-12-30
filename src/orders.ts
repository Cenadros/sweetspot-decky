// What the player asks for on a game's view. A shortcut keeps its id when it's made to open another game, so every order says whose
// the view was (get_game's `whose`), as it was drawn or, in a dialog, as it was opened; and every step of one press says the same one.
// The backend looks at it before anything's done (Plugin.order). No React and no Decky here (tests/frontend/orders.test.ts).

/** "changed": it's been seen that the shortcut opens another game now. "unknown": which one it opens can't be told. */
export type Why = "changed" | "unknown";
/** maybe: it had begun, and may have left something in the game it was for */
export type Answer = { done: true; out: any } | { done: false; why?: Why; maybe?: boolean };
export type Call = (appid: number, whose: string | null, name: string, args: unknown[]) => Promise<Answer>;

export class Refused extends Error {}

/** What each order keeps in the game's, as the player knows it (i18n: caps.part.*, refused.part.*) */
const KEEPS: Record<string, string> = {
  set_game_goal: "goal", set_fps_target: "target", apply_graphics: "graphics", queue_graphics: "queued", restore_last: "graphics",
  restore_backup: "graphics", set_native_tdp: "power", set_tdp_pending: "waiting", set_fps_cap: "fps_limit", set_override: "edits",
  clear_overrides: "edits", capture_preset: "edits", clear_capture: "edits",
};
/** Those that leave nothing the player would have to look at if they're cut short */
const HARMLESS = new Set(["view_stands", "launch_original", "asked_stands", "record_apply", "dismiss_live"]);

/** Why the press stopped, and what had been done of it: what's known to be kept, or that something may be */
export type Stopped = { why: Why; kept: string[]; maybe: boolean };

export type Orders = {
  /** The order, for whoever takes a function of its own. Throws Refused. */
  <R>(name: string): (appid: number, ...args: unknown[]) => Promise<R>;
  /** One of these was refused; null: none was. After one, no other is even asked. */
  refused: () => Stopped | null;
  /** Something's about to be written by other means (Power Control): how it ends isn't known here. */
  perhaps: () => void;
};

/** The orders of one press on the view of `whose`. */
export function ordersOn(call: Call, whose: string | undefined): Orders {
  let no: Why | null = null, maybe = false, under = 0; // under: how many that may keep something haven't answered yet
  const kept = new Set<string>();
  const f = <R,>(name: string) => async (appid: number, ...args: unknown[]): Promise<R> => {
    if (no !== null) throw new Refused(no);
    const counts = !HARMLESS.has(name);
    let r: Answer;
    if (counts) under++;
    try {
      r = await call(appid, whose ?? null, name, args);
    } catch (e) {
      maybe = maybe || counts; // it may have got there
      throw e;
    } finally {
      if (counts) under--;
    }
    if (!r || r.done !== true) {
      no = r?.why === "changed" ? "changed" : "unknown";
      maybe = maybe || (counts && (!r || r.done !== false || !!r.maybe));
      throw new Refused(no);
    }
    const out = r.out;
    if (name === "tdp_pending_done") maybe = maybe || out !== false; // what waited for Power Control isn't there any more
    else if (name === "graphics_as_asked") maybe = maybe || out?.ok !== false || !out.rolled_back; // nor what waited to be written
    else if (KEEPS[name]) {
      const undone = (name === "queue_graphics" || name === "set_tdp_pending") && args[name === "queue_graphics" ? 0 : 1] == null; // taken back, not kept
      // (what waits for Power Control answers with all that's waiting, or "unknown": it's there, and may not last)
      if (undone) maybe = maybe || out !== false;
      else if (out === true || out?.ok === true || (out && typeof out === "object" && out.ok === undefined)) kept.add(KEEPS[name]);
      // (SweetSpot's own limit: "no" is that it couldn't be put now, and it may be kept for the next launch)
      else if ((out !== false || name === "set_native_tdp") && out !== "changed" && !(out?.ok === false && (out.rolled_back || out.code === "moved_on"))) maybe = true;
    }
    return out as R;
  };
  return Object.assign(f, {
    refused: () => (no === null ? null : { why: no, kept: [...kept], maybe: maybe || under > 0 }),
    perhaps: () => { maybe = true; },
  });
}

/** What's said of a press that stopped, as keys of i18n: why, and what had been done of it in the game it was for. Nothing's said of what
 * wasn't changed: only what's known. */
export const saidOf = (s: Stopped): { key: string; parts?: string[] }[] => [
  { key: s.why === "changed" ? "refused.changed" : "refused.unknown" },
  ...(s.kept.length ? [{ key: "refused.kept", parts: s.kept }] : []),
  ...(s.maybe ? [{ key: "refused.review" }] : []),
];

/** What comes of a step that's refused, where a flow has its own word for "it's no longer what was seen". Anything else goes on. */
export const orElse = async <T,>(p: Promise<T>, changed: T): Promise<T> => {
  try {
    return await p;
  } catch (e) {
    if (e instanceof Refused) return changed;
    throw e;
  }
};
