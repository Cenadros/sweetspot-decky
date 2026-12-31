/**
 * What Optimize does, part by part, with no Decky dependencies (tests/frontend/optimize.test.ts drives it with fakes).
 * Plan block 02: sent isn't applied. Each part ends in one of
 *   "applied"      read back with the value asked;
 *   "pending"      accepted, written later: when the game opens or closes, or not confirmed yet ("confirm");
 *   "unchanged"    there was nothing to change;
 *   "unsupported"  it can't be changed here;
 *   "failed"       refused, an error, or no longer what the player saw. Why goes with it.
 * One part failing never hides what happened to the others, and nothing else is touched to make up for it.
 */
import type { FpsOutcome } from "./fpscap";

export const CONFIRM_WAIT_MS = 8000; // as the FPS limit's (src/fpscap.ts): Steam may load the game's profile first
export const CONFIRM_STEP_MS = 500;

export type Part = "graphics" | "power" | "fps_limit";
export type State = "applied" | "pending" | "unchanged" | "unsupported" | "failed";
export type Result = { part: Part; state: State; when?: "open" | "close" | "confirm"; reason?: string; error?: string };

/** What the player accepted, as it was on screen when the button was pressed. seen: the proposal's fingerprint. */
export type Plan = {
  appid: number;
  goal: string;
  target: number | null; // the FPS target it's for
  seen: string | null;
  running: boolean; // as the panel had it when it was pressed: how it is now, Deps.open
  parts: Part[]; // what the backend says can be applied now
  graphics: boolean; // there are graphics to change
  waiting?: boolean; // an earlier Optimize's graphics are still to be written
  power: { watts: number; fps: number | null } | null; // fps: Power Control's Auto-TDP, with that target
  fps: number | null; // null: no FPS limit can be set for this game
};

export type Held = { watts: number | null; fps: number | null; waiting?: boolean } | null;
export type PowerDeps = {
  /** As Sent, or "later": saved for the game's launch. */
  write: (appid: number, watts: number, fps: number | null) => Promise<Sent | "later" | "changed">;
  /** The game's own limit in force, read again. null: it can't be read. */
  read: (appid: number) => Promise<Held>;
  sleep: (ms: number) => Promise<void>;
};
/** The priority and FPS target something is accepted for: they go with each order, and it's refused if they changed. */
/** w: the watts proposed on screen. Docked, unplugged or with a limit of the player's since, they may be others. over: the player's
 * own Auto-TDP, whose target they asked to move: it's written while it's still that one. */
export type Asked = { goal: string; target: number | null; w?: number | null; over?: { own: boolean; current: number; auto: boolean; fps: number | null } };
export type Deps = {
  /** Still on screen as it was accepted. A part can take seconds to be confirmed, and the player may move on meanwhile. */
  still: () => boolean;
  /** The game is open right now, by what Steam says: keeping the priority or queueing takes a moment, and it may be closed or opened meanwhile. */
  open: () => boolean;
  /** "changed": what's on screen isn't of the game the shortcut opens now. */
  setGoal: (appid: number, goal: string) => Promise<boolean | "changed">;
  applyGraphics: (appid: number, goal: string, seen: string | null, asked: Asked) => Promise<{ ok: boolean; code?: string; error?: string }>;
  /** "closed": kept, but the backend doesn't see it open either, so nobody's looking for its close. */
  queueGraphics: (appid: number, goal: string, seen: string | null, asked: Asked) => Promise<boolean | "changed" | "closed">;
  /** The graphics are already as asked: an earlier Optimize that still waits goes, with nothing written. Refused if they aren't after all. */
  graphicsAsAsked: (appid: number, goal: string, seen: string | null, asked: Asked) => Promise<{ ok: boolean; code?: string; error?: string }>;
  power: PowerDeps;
  /** The FPS limit's own flow (src/fpscap.ts, applyFpsCap): confirmed, waiting or failed. power: how that part went. */
  limit: (appid: number, fps: number, running: boolean, power: Result | undefined) => Promise<FpsOutcome>;
  /** The parts whose outcome is known, for the game's incomplete application (record_apply). */
  record: (appid: number, r: Record<string, { ok: boolean; reason?: string }>) => Promise<unknown>;
};

const CHANGED = "proposal_changed", NO_ANSWER = "no_answer";

export async function savePower(d: PowerDeps, appid: number, watts: number, fps: number | null): Promise<Result> {
  const part = "power" as const;
  let took: Sent | "later" | "changed";
  try {
    took = await d.write(appid, watts, fps);
  } catch (e) {
    return { part, state: "failed", reason: "error", error: String(e) };
  }
  if (took === "later") return { part, state: "pending", when: "open" };
  if (took === "changed") return { part, state: "failed", reason: CHANGED }; // the recommendation is another one by now
  if (took === "unknown") return { part, state: "pending", when: "confirm" }; // sent and not answered: it may be there or not
  if (took !== true) return { part, state: "failed", reason: took === "unsent" ? NO_ANSWER : "rejected" };
  return (await confirmPower(d, appid, watts, fps))!;
}

/** Reads until the limit asked is there, up to CONFIRM_WAIT_MS. still: whether it's worth going on (null when it isn't). */
async function confirmPower(d: Pick<PowerDeps, "read" | "sleep">, appid: number, watts: number, fps: number | null,
  still?: () => Promise<boolean>): Promise<Result | null> {
  const part = "power" as const;
  for (let t = 0; ; t += CONFIRM_STEP_MS) {
    const h = await within(d.read(appid), LATE).catch(() => null);
    if (still && !(await still())) return null;
    // with an Auto-TDP the watts move by themselves: its target is what was asked
    if (h === LATE) t += READ_MS;
    else if (h && !h.waiting && (h.fps ?? null) === (fps ?? null) && (fps != null || h.watts === watts)) return { part, state: "applied" };
    // it can be read, nothing is on its way, and it's another value: not taken (or only in part)
    if (t >= CONFIRM_WAIT_MS) return h && h !== LATE && !h.waiting ? { part, state: "failed", reason: "not_taken" } : { part, state: "pending", when: "confirm" };
    await d.sleep(CONFIRM_STEP_MS);
  }
}

async function graphics(d: Deps, p: Plan): Promise<Result> {
  const part = "graphics" as const, asked: Asked = { goal: p.goal, target: p.target };
  let queueing = false;
  const queue = async (last: boolean): Promise<Result> => {
    queueing = true;
    const q = await d.queueGraphics(p.appid, p.goal, p.seen, asked);
    if (q === "closed" && !last && !d.open()) return await write(true); // closed as it was queued: that close is over
    return q === true || q === "closed" ? { part, state: "pending", when: "close" } : { part, state: "failed", reason: q === "changed" ? CHANGED : "queue_failed" };
  };
  /** The backend only writes it once it has seen it closed for a while. queued: this very one is, and what's written takes its place */
  const write = async (queued: boolean): Promise<Result> => {
    queueing = false;
    const r = await d.applyGraphics(p.appid, p.goal, p.seen, asked);
    if (r?.ok) return { part, state: "applied" };
    if (r?.code === "running") return await queue(true); // opened since
    if (queued && r?.code === "busy") return { part, state: "pending", when: "close" };
    if (r?.code === "moved_on") return { part, state: "failed", reason: CHANGED };
    return { part, state: "failed", reason: r?.code ?? "write_failed", error: r?.error };
  };
  try {
    return await (d.open() ? queue(false) : write(false));
  } catch (e) {
    return { part, state: "failed", reason: queueing ? "queue_failed" : "error", error: String(e) };
  }
}

/** Nothing to change, and an earlier Optimize still waiting, for this priority or for another: it'd be written later over whatever is changed since. */
async function asAsked(d: Deps, p: Plan): Promise<Result> {
  const part = "graphics" as const;
  if (!p.waiting || (p.running && d.open())) return { part, state: "unchanged" }; // (open all along: it's for its close)
  try {
    const r = await d.graphicsAsAsked(p.appid, p.goal, p.seen, { goal: p.goal, target: p.target });
    if (r?.ok) return { part, state: "unchanged" };
    // (also if it was opened since: the earlier one is still there, and it's said)
    return { part, state: "failed", reason: r?.code === "moved_on" ? CHANGED : r?.code ?? "still_waiting", error: r?.error };
  } catch (e) {
    return { part, state: "failed", reason: "still_waiting", error: String(e) };
  }
}

export async function runOptimize(d: Deps, p: Plan): Promise<Result[]> {
  const out: Result[] = [];
  const asked = (["graphics", "power", "fps_limit"] as Part[]).filter((x) => p.parts.includes(x));
  // the priority first: everything else is accepted for it, and what waits is only written while it's still this one
  const goal = await d.setGoal(p.appid, p.goal).catch(() => false);
  if (goal !== true) return asked.map((part) => ({ part, state: "failed", reason: goal === "changed" ? CHANGED : "goal_not_saved" }));
  if (asked.includes("graphics")) out.push(p.graphics ? await graphics(d, p) : await asAsked(d, p));
  if (out.some((r) => r.reason === CHANGED)) {
    // what's on screen is out of date: the limits it shows may be too. Nothing else is written until it's seen again
    return [...out, ...asked.filter((x) => x !== "graphics").map((part): Result => ({ part, state: "failed", reason: CHANGED }))];
  }
  const moved = (part: Part): Result => ({ part, state: "failed", reason: CHANGED });
  if (asked.includes("power")) {
    if (!d.still()) out.push(moved("power"));
    else if (!p.power) out.push({ part: "power", state: "unchanged" });
    else {
      const r = await savePower(d.power, p.appid, p.power.watts, p.power.fps);
      // not there, and the player moved on while it was looked for: it was dropped for that, not refused
      out.push(r.state === "failed" && !d.still() ? moved("power") : r);
    }
  }
  const rec: Record<string, { ok: boolean; reason?: string }> = {};
  if (asked.includes("fps_limit")) {
    if (p.fps == null) out.push({ part: "fps_limit", state: "unsupported" });
    else if (!d.still()) out.push(moved("fps_limit"));
    else {
      const o = await d.limit(p.appid, p.fps, p.running, out.find((r) => r.part === "power")).catch((): FpsOutcome => "failed");
      out.push(o === "confirmed" ? { part: "fps_limit", state: "applied" }
        : o === "failed" ? { part: "fps_limit", state: "failed", reason: "rejected" }
        : { part: "fps_limit", state: "pending", when: o });
      if (o === "confirmed" || o === "failed") rec.fps_limit = o === "confirmed" ? { ok: true } : { ok: false, reason: "rejected" };
    }
  }
  // A wait records nothing: an earlier failure stays until it's really over. The backend keeps the graphics' own
  for (const r of out) {
    if (r.reason === CHANGED) continue; // nothing broke
    if (r.part === "power" && (r.state === "applied" || r.state === "failed")) rec.power = r.state === "applied" ? { ok: true } : { ok: false, reason: r.reason };
    if (r.part === "graphics" && r.state === "failed" && (r.reason === "queue_failed" || r.reason === "error")) rec.graphics = { ok: false, reason: r.reason };
  }
  if (Object.keys(rec).length) await Promise.resolve(d.record(p.appid, rec)).catch(() => {});
  return out;
}

/** The result in words, each part once: what was applied, what wasn't, what waits. [text key, its parts, why] */
export type Said = { key: string; parts: Part[]; why?: string };
export function say(rs: Result[]): Said[] {
  const of = (f: (r: Result) => boolean) => rs.filter(f).map((r) => r.part);
  const ok = of((r) => r.state === "applied"), bad = rs.filter((r) => r.state === "failed" || r.state === "unsupported");
  const out: Said[] = [];
  if (ok.length) out.push({ key: "caps.result.applied", parts: ok });
  if (bad.length) {
    const why = bad.some((r) => r.reason === CHANGED) ? "result.changed" : bad.find((r) => r.error)?.error;
    out.push({ key: ok.length ? "caps.line.notApplied" : "caps.result.none", parts: bad.map((r) => r.part), why });
  }
  for (const [when, key] of [["close", "caps.result.queued"], ["open", "caps.result.later"], ["confirm", "result.unconfirmed"]] as const) {
    const w = of((r) => r.state === "pending" && r.when === when);
    if (w.length) out.push({ key, parts: w });
  }
  return out;
}

/** One operation at a time for each game: a second press while the first runs does nothing (null). React's own "busy" is
 * only on screen at the next draw, too late for two quick presses. */
export function once() {
  const on = new Set<number>();
  const run = async <T>(appid: number, f: () => Promise<T>): Promise<T | null> => {
    if (on.has(appid)) return null;
    on.add(appid);
    try {
      return await f();
    } finally {
      on.delete(appid);
    }
  };
  return Object.assign(run, { busy: (appid: number) => on.has(appid) });
}

/** One run at a time for each game. Asked for while one is under way it isn't lost: that one may have given up a moment before
 * there was something to do, so it runs once more after it, however many times it was asked. */
export function oneMore(run: (appid: number) => Promise<unknown>) {
  const on = new Map<number, boolean>(); // whether to run again
  return async (appid: number): Promise<void> => {
    if (on.has(appid)) return void on.set(appid, true);
    try {
      do {
        on.set(appid, false);
        await run(appid).catch(() => {});
      } while (on.get(appid));
    } finally {
      on.delete(appid);
    }
  };
}

/** What waits for Power Control, as the backend keeps it. Compared whole: two orders for the same watts are two. */
export type Waiting = { key: string; watts: number; fps?: number | null; req?: string; for?: unknown; tried?: boolean };
export type PushDeps = {
  waiting: (appid: number) => Promise<Waiting | null>;
  /** Power Control is there. Gone, what waits for it stays as it is: it's never anyone else's to write. */
  here: () => boolean;
  running: (appid: number) => boolean;
  /** live: asked before each step; false, its time is over and nothing more may be sent. */
  write: (w: Waiting, live: () => boolean) => Promise<boolean | "unknown">;
  read: (appid: number) => Promise<Held>;
  /** Over, only if it's still that very one (the backend compares and removes it in one go). */
  done: (appid: number, w: Waiting) => Promise<boolean>;
  /** Handed over and not seen in force, only if it's still that very one: it stays for the next launch, but no longer
   * counts as on its way while the game is open. */
  tried: (appid: number, w: Waiting) => Promise<unknown>;
  sleep: (ms: number) => Promise<void>;
};
const same = (a: Waiting | null, b: Waiting | null) => {
  const flat = (x: unknown): string => JSON.stringify(x, (_k, v) => (v && typeof v === "object" && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).sort()) : v));
  const order = (x: Waiting | null) => x && { ...x, tried: undefined }; // a note on it, not another order
  return flat(order(a)) === flat(order(b));
};
export const TURN_MS = 15000;
/** How a write ended for whoever asked: true, taken; false, refused; "unsent", surely never sent (its turn didn't come or
 * was over first); "unknown", sent and never answered: it may still land. */
export type Sent = boolean | "unsent" | "unknown";
type Turn = { live: () => boolean; send: (write: () => Promise<boolean | "unknown">) => Promise<Sent> };
let busy = false;
const line: (() => void)[] = [];
/** Power writes one at a time. A turn lasts TURN_MS and then it's over for good: whatever it was waiting for may still
 * answer, but it can't send any more. If something was already sent, nobody can say it was cancelled: whoever asked is
 * told so, and the next write waits for that answer, never alongside. None waits its turn longer than TURN_MS either, so
 * an answer that never comes leaves writes unsent (and said so) instead of someone waiting for ever. */
async function inTurn(f: (t: Turn) => Promise<Sent>): Promise<Sent> {
  if (busy) {
    const mine = await new Promise<boolean>((res) => {
      const go = () => { clearTimeout(limit); res(true); };
      const limit = setTimeout(() => {
        const i = line.indexOf(go);
        if (i >= 0) { line.splice(i, 1); res(false); }
      }, TURN_MS);
      line.push(go);
    });
    if (!mine) return "unsent";
  }
  busy = true;
  return new Promise<Sent>((res, rej) => {
    let live = true, flying = false, left = false, answer: Sent = "unsent";
    const leave = () => {
      if (left) return;
      left = true;
      const next = line.shift();
      if (next) next(); // (still busy: it's theirs now)
      else busy = false;
    };
    const limit = setTimeout(() => {
      if (!live) return;
      live = false;
      res(flying ? "unknown" : answer); // (answered, and what was left was only tidying up)
      if (!flying) leave();
    }, TURN_MS);
    const send: Turn["send"] = async (write) => {
      if (!live) return "unsent";
      flying = true;
      try {
        answer = "unknown"; // (an error on the way isn't an answer)
        return (answer = await write());
      } finally {
        flying = false;
        if (!live) leave();
      }
    };
    f({ live: () => live, send }).then(res, rej).finally(() => {
      clearTimeout(limit);
      live = false;
      leave();
    });
  });
}
export const READ_MS = 5000;
const LATE = "late";
/** A look that may never be answered, up to READ_MS. */
export function within<T, const L>(look: Promise<T>, late: L): Promise<T | L> {
  return new Promise((res, rej) => {
    const limit = setTimeout(() => res(late), READ_MS);
    look.then(res, rej).finally(() => clearTimeout(limit));
  });
}
type Retire = Pick<PushDeps, "done"> & { entry: (appid: number) => Promise<Waiting | null> };
/** What waits now; LATE when it can't be known: that isn't "nothing". */
const look = (d: Retire, appid: number) => within(d.entry(appid), LATE).catch((): typeof LATE => LATE);
async function whatWaits(d: Retire, appid: number): Promise<Waiting | null | typeof LATE> {
  let w = await look(d, appid);
  for (let i = 0; i < 2 && w === LATE; i++) w = await look(d, appid);
  return w;
}
/** What waited when the button was pressed: only what the look asked for right then says (the backend answers in order, so
 * before anything accepted later). Without it, one found afterwards may be older or newer than the press, and nobody can
 * tell: LATE. Finding none afterwards does serve: there's nothing to retire. */
async function whatWaited(d: Retire, appid: number): Promise<Waiting | null | typeof LATE> {
  const w = await look(d, appid);
  return w === LATE && (await whatWaits(d, appid)) === null ? null : w;
}
/** That order is out of the way for good (removed where it's kept, so a restart doesn't bring it back): true only once it's
 * known. Any other there was accepted later: it isn't touched, nor does it stand in the way. An answer that fails or
 * doesn't come may have been obeyed or not, so it's looked at again. */
async function retire(d: Retire, appid: number, old: Waiting, live: () => boolean): Promise<boolean> {
  for (let i = 0; i < 3 && live(); i++) {
    if ((await within(d.done(appid, old), false).catch(() => false)) === true) return true;
    if (!live()) return false;
    const w = await whatWaits(d, appid);
    if (w !== LATE && !same(old, w)) return true;
  }
  return false;
}
/** A limit written at once, instead of the one that waited when it was asked for. That one goes first: written and then not
 * removed, it would land on top at the next launch. If it can't be made sure of, the new one isn't sent. Refused
 * afterwards, the old one doesn't come back: it's no longer what the player asked for. */
export function writeNow(d: Retire, appid: number, write: (live: () => boolean) => Promise<boolean | "unknown">): Promise<Sent> {
  const waited = whatWaited(d, appid); // (now, not when its turn comes: one accepted meanwhile is a later one)
  return inTurn(async (turn) => {
    const old = await waited;
    if (old === LATE || !turn.live() || (old && !(await retire(d, appid, old, turn.live)))) return "unsent";
    return turn.send(() => write(turn.live));
  });
}
/** Power saved for the launch, handed to Power Control once it knows the game (a few seconds after it opens). It's over
 * only when Power Control is read holding it; taken and not seen, it stays for the next launch. Looked at again all along:
 * changed or dropped meanwhile, the old one is neither written nor said to be, and the new one isn't touched by it.
 * → how the last one written ended, or null (nothing was). */
export async function pushWaiting(d: PushDeps, appid: number, tries = 20): Promise<{ w: Waiting; result: Result } | null> {
  const now = () => within(d.waiting(appid), LATE).catch((): typeof LATE => LATE); // (an error isn't "nothing waits")
  const is = async (w: Waiting, unread = false) => { const x = await now(); return x === LATE ? unread : same(w, x); };
  const gone = () => !d.here() || !d.running(appid);
  const tried = (w: Waiting) => within(d.tried(appid, w), null).catch(() => {});
  let last: { w: Waiting; result: Result } | null = null, no: Waiting | null = null, why = "";
  for (let i = 0; i < tries; i++) {
    const w = await now();
    if (!w) return last;
    await d.sleep(2000);
    if (gone()) return last;
    if (w === LATE) continue;
    const took = await inTurn(async (turn) =>
      !gone() && (await is(w)) && !gone() ? turn.send(() => d.write(w, () => turn.live() && !gone())) : false).catch(() => false);
    if (took === "unknown") { // it may still land: neither tried again on top of it nor said to be there
      await tried(w);
      return { w, result: { part: "power", state: "pending", when: "confirm" } };
    }
    if (took !== true) {
      [no, why] = [w, took === "unsent" ? NO_ANSWER : "not_taken"];
      if (took === "unsent" && (await is(w))) break; // Power Control isn't answering: said now, not after twenty turns
      continue;
    }
    no = null;
    const result = await confirmPower({ read: d.read, sleep: d.sleep }, appid, w.watts, w.fps ?? null, async () => !gone() && (await is(w, true)));
    if (result === null) {
      if (gone()) return { w, result: { part: "power", state: "pending", when: "confirm" } };
      continue; // another one took its place while this was being confirmed: that's the one that counts
    }
    if (result.state !== "applied") {
      await tried(w);
      return { w, result };
    }
    last = { w, result };
    for (let k = 0; k < 3; k++) { // left there, it would be written again at the next launch, over what's chosen meanwhile
      if (await within(d.done(appid, w), false).catch(() => false)) return last;
      if (!(await is(w, true))) break;
    }
    const left = await now();
    if (!left || left === LATE || same(w, left)) return last;
    last = null; // replaced at the very last moment
  }
  // Refused every time or not answered: said, and no longer on its way. In its turn if there's one to be had: a write
  // under way may be replacing it. Noting it touches nothing but itself, so without a turn it's noted too
  const w = no, note = async () => !gone() && !!w && (await is(w)) && (await tried(w), true);
  let said = w ? await inTurn(note).catch(() => false) : false;
  if (said === "unsent") said = await note();
  if (w && said === true) {
    return { w, result: { part: "power", state: "failed", reason: why } };
  }
  return last;
}

/** The FPS target on screen: the player's number; else the priority's Automatic FPS (auto, as the backend says it; null: it doesn't);
 * else the backend's own for this priority. null: nobody knows, and no FPS limit is asked for. */
export const fpsTarget = (user: number | null, auto: number | null, goal: string, backend: { goal?: string; fps?: number | null } | null): number | null =>
  user ?? auto ?? (backend?.goal === goal ? backend.fps ?? null : null);
