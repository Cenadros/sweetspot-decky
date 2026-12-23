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
  seen: string | null;
  running: boolean;
  parts: Part[]; // what the backend says can be applied now
  graphics: boolean; // there are graphics to change
  power: { watts: number; fps: number | null } | null; // fps: Power Control's Auto-TDP, with that target
  fps: number | null; // null: no FPS limit can be set for this game
};

export type Held = { watts: number | null; fps: number | null; waiting?: boolean } | null;
export type PowerDeps = {
  /** true: taken by whoever sets it; "later": saved for the game's launch; false: refused. */
  write: (appid: number, watts: number, fps: number | null) => Promise<boolean | "later">;
  /** The game's own limit in force, read again. null: it can't be read. */
  read: (appid: number) => Promise<Held>;
  sleep: (ms: number) => Promise<void>;
};
/** The priority and FPS target something is accepted for: they go with each order, and it's refused if they changed. */
export type Asked = { goal: string; target: number | null };
export type Deps = {
  /** Still on screen as it was accepted. A part can take seconds to be confirmed, and the player may move on meanwhile. */
  still: () => boolean;
  setGoal: (appid: number, goal: string) => Promise<boolean>;
  applyGraphics: (appid: number, goal: string, seen: string | null) => Promise<{ ok: boolean; code?: string; error?: string }>;
  queueGraphics: (appid: number, goal: string, seen: string | null) => Promise<boolean | "changed">;
  power: PowerDeps;
  /** The FPS limit's own flow (src/fpscap.ts, applyFpsCap): confirmed, waiting or failed. power: how that part went. */
  limit: (appid: number, fps: number, running: boolean, power: Result | undefined) => Promise<FpsOutcome>;
  /** The parts whose outcome is known, for the game's incomplete application (record_apply). */
  record: (appid: number, r: Record<string, { ok: boolean; reason?: string }>) => Promise<unknown>;
};

const CHANGED = "proposal_changed";

export async function savePower(d: PowerDeps, appid: number, watts: number, fps: number | null): Promise<Result> {
  const part = "power" as const;
  let took: boolean | "later";
  try {
    took = await d.write(appid, watts, fps);
  } catch (e) {
    return { part, state: "failed", reason: "error", error: String(e) };
  }
  if (took === "later") return { part, state: "pending", when: "open" };
  if (took !== true) return { part, state: "failed", reason: "rejected" };
  for (let t = 0; ; t += CONFIRM_STEP_MS) {
    const h = await d.read(appid).catch(() => null);
    if (h && !h.waiting && h.watts === watts && (h.fps ?? null) === (fps ?? null)) return { part, state: "applied" };
    // with an Auto-TDP the watts move by themselves: its target is what was asked
    if (h && !h.waiting && fps != null && h.fps === fps) return { part, state: "applied" };
    // it can be read, nothing is on its way, and it's another value: not taken (or only in part)
    if (t >= CONFIRM_WAIT_MS) return h && !h.waiting ? { part, state: "failed", reason: "not_taken" } : { part, state: "pending", when: "confirm" };
    await d.sleep(CONFIRM_STEP_MS);
  }
}

async function graphics(d: Deps, p: Plan): Promise<Result> {
  const part = "graphics" as const;
  const queue = async (): Promise<Result> => {
    const q = await d.queueGraphics(p.appid, p.goal, p.seen);
    return q === true ? { part, state: "pending", when: "close" } : { part, state: "failed", reason: q === "changed" ? CHANGED : "queue_failed" };
  };
  try {
    if (p.running) return await queue();
    const r = await d.applyGraphics(p.appid, p.goal, p.seen);
    if (r?.ok) return { part, state: "applied" };
    if (r?.code === "running") return await queue(); // opened since the panel looked
    return { part, state: "failed", reason: r?.code ?? "write_failed", error: r?.error };
  } catch (e) {
    return { part, state: "failed", reason: p.running ? "queue_failed" : "error", error: String(e) };
  }
}

export async function runOptimize(d: Deps, p: Plan): Promise<Result[]> {
  const out: Result[] = [];
  const asked = (["graphics", "power", "fps_limit"] as Part[]).filter((x) => p.parts.includes(x));
  // the priority first: everything else is accepted for it, and what waits is only written while it's still this one
  const goal = await d.setGoal(p.appid, p.goal).catch(() => false);
  if (goal !== true) return asked.map((part) => ({ part, state: "failed", reason: "goal_not_saved" }));
  if (asked.includes("graphics")) out.push(p.graphics ? await graphics(d, p) : { part: "graphics", state: "unchanged" });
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

export type Waiting = { key: string; watts: number; fps?: number | null };
/** Power saved for the launch, handed to Power Control once it knows the game (a few seconds after it opens). Looked at
 * again before each try: changed or dropped meanwhile, the old one is never written. → what was written, or null. */
export async function pushWaiting(
  d: { waiting: (appid: number) => Promise<Waiting | null>; write: (w: Waiting) => Promise<boolean>; done: (appid: number) => Promise<unknown>;
    running: (appid: number) => boolean; sleep: (ms: number) => Promise<void> },
  appid: number, tries = 20,
): Promise<Waiting | null> {
  for (let i = 0; i < tries; i++) {
    const w = await d.waiting(appid).catch(() => null);
    if (!w) return null;
    await d.sleep(2000);
    if (!d.running(appid)) return null; // closed: it waits for the next launch
    const now = await d.waiting(appid).catch(() => null);
    if (!now) return null;
    if (now.watts !== w.watts || (now.fps ?? null) !== (w.fps ?? null)) continue;
    if (await d.write(now).catch(() => false)) {
      await d.done(appid).catch(() => {});
      return now;
    }
  }
  return null;
}
