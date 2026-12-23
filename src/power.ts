/**
 * The power limit as the panel shows it and as Optimize writes it, from the backend's proposal (plan block 04): one place, so what's
 * seen is what's written. It decides nothing: the watts, the Auto-TDP and whose the limit is come decided. No Decky here
 * (tests/frontend/power.test.ts).
 */
export type PowerPart = {
  value: number | null; // the watts proposed (with an Auto-TDP, where it starts); the player's own, when it's theirs
  auto: boolean;
  fps: number | null; // the Auto-TDP's target
  now: number | null;
  own: boolean;
  by: string | null; // whose the one there is: "sweetspot", or anything else
  source: "player" | "local" | "estimate" | "profile" | null;
  confidence: string | null;
  blocked: "player_limit" | "no_recommendation" | null;
  differs: boolean | null;
  disagree: { source: string; value: number; why: string }[];
};
export type Proposal = { id: string; parts: { power: PowerPart; graphics: { value: string | null }; fps_limit: { value: number } } };
type Limit = { writable: boolean; running: boolean; own: boolean; watts: number; auto: boolean; targetFps: number | null };
type Pending = { watts: number; fps?: number | null; tried?: boolean } | null;

export type PowerView = {
  rec: number | null; // what Optimize would write; null: nothing
  auto: boolean;
  fps: number | null;
  now: number | null;
  todo: boolean;
  theirs: boolean; // the player's: shown, never written
  known: boolean; // there's a proposal
  mine: boolean; // what's written is SweetSpot's to claim: there's none there, or it's its own. Not known: no
};

/** live: the limit as it was last read here (fresher than what the proposal saw); pending: what waits for the game to open. */
export function powerView(part: PowerPart | null | undefined, live: Limit | null, pending: Pending): PowerView {
  const now = pending?.watts ?? (live?.own ? live.watts : null);
  const theirs = part?.blocked === "player_limit", mine = !!part && (!part.own || part.by === "sweetspot");
  if (!part || part.blocked || part.value == null) return { rec: null, auto: !!part?.auto, fps: part?.fps ?? null, now, todo: false, theirs, known: !!part, mine };
  const waits = pending && !(pending.tried && live?.running) ? pending : null; // tried with the game open: what's in force counts
  const same = waits
    ? waits.watts === part.value && (waits.fps ?? null) === part.fps
    : !!live?.own && live.auto === part.auto && (part.auto ? live.targetFps === part.fps : live.watts === part.value);
  return { rec: part.value, auto: part.auto, fps: part.fps, now, todo: !!live?.writable && !same, theirs: false, known: true, mine };
}

/** The exact order for what's shown: what goes to Power Control, Steam or the helper. null: nothing to write. */
export const powerOrder = (v: PowerView) => (v.todo && v.rec != null ? { watts: v.rec, fps: v.auto ? v.fps : null } : null);

/** What's read right before writing, for the backend to say whether the limit there is the player's. */
export const liveLimit = (p: Limit) => ({ own: p.own, current: p.watts, auto: p.auto, fps: p.targetFps });

type Left = { watts: number; fps: number | null };
type Read = { native?: boolean; own: boolean; watts: number; auto: boolean; targetFps: number | null; min?: number; max?: number; maxAc?: number } | null;
const whole = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x) && x > 0;
const kind = (h: NonNullable<Read>): Left => ({ watts: h.watts, fps: h.auto ? h.targetFps : null });
const alike = (a: NonNullable<Read>, b: NonNullable<Read>) =>
  a.own === b.own && a.auto === b.auto && (a.auto ? a.targetFps === b.targetFps : a.watts === b.watts);

/** What's there now is what this write left, and nothing else explains it: it changed from what was there, and it's what was asked
 * (Power Control keeps the watts within its limits: 25 of 30, unplugged), or only its first step (steps: how many it accepted),
 * that leaves a fixed limit at the watts it already had. Anything else may be the player's. */
export function proves(was: NonNullable<Read>, now: Read, watts: number, fps: number | null, took: boolean, steps: number): Left | null {
  if (!now || now.native || !now.own || alike(was, now)) return null;
  if (!took && !steps) return null; // refused before anything was accepted
  const within = (top?: number) => (whole(top) ? Math.max(now.min ?? 0, Math.min(watts, top)) : watts);
  // (Power Control keeps the value and only then applies it: "no" to applying it may leave it there all the same)
  if (fps != null ? now.auto && now.targetFps === fps : !now.auto && [watts, within(now.max), within(now.maxAc)].includes(now.watts)) return kind(now);
  return !took && !now.auto && now.watts === was.watts ? kind(now) : null;
}

/** Writes a limit that will be SweetSpot's, and claims it only once it's read there (`own`, kept for good by the backend). Until
 * then it's no more than an intention (`intend`, that gives no right over it): cancelled, refused or never seen, what was
 * SweetSpot's before goes on being so, and nothing else is. seen: a later look of the same operation may be the one that proves it. */
export function claim(d: {
  intend: (l: Left | null) => Promise<boolean>; own: (l: Left) => Promise<boolean>; read: () => Promise<Read>;
  write: (accepted: () => void) => Promise<boolean | "unknown">; live: () => boolean; sleep: (ms: number) => Promise<void>;
}, watts: number, fps: number | null) {
  let was: Read = null, took: boolean | "unknown" | null = null, steps = 0, over = false, writing: Promise<unknown> | null = null;
  const finish = async () => { if (!over) { over = true; await d.intend(null); } };
  /** Whoever asked is done with it. A write still under way ends it by itself, once it has looked at what it left. */
  const end = async () => { if (writing) void writing.then(finish, finish); else await finish(); };
  const seen = async (h: Read): Promise<boolean> => {
    if (over || !was || took === null) return false;
    const left = proves(was, h, watts, fps, took !== false, steps);
    if (!left || (await d.own(left)) !== true) return false;
    await finish();
    return true;
  };
  const go = async (): Promise<boolean | "unknown"> => {
    was = await d.read();
    if (!was || !d.live()) return false;
    if ((await d.intend({ watts, fps })) !== true) return false;
    if (!d.live()) { await finish(); return false; }
    took = await d.write(() => { steps++; });
    // refused before anything was accepted: nothing was written. Else, what it left: Power Control may take a moment to say it
    for (let i = 0; took !== false || steps; i++) {
      if ((await seen(await d.read())) || i >= (took === false ? 1 : 3)) break;
      await d.sleep(500);
    }
    if (took === false) await finish();
    return took;
  };
  const write = () => {
    const w = go();
    writing = w.finally(() => { writing = null; }).catch(() => {});
    return w;
  };
  return { write, seen, end };
}
