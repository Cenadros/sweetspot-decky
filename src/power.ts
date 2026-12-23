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
type Read = { native?: boolean; own: boolean; watts: number; auto: boolean; targetFps: number | null } | null;
/** Writes a limit that will be SweetSpot's. Noted first, on top of what it had left before: refused, or not answered, that one is still
 * there and still its own; so is what Power Control keeps when only its Auto-TDP was turned off. Once it's read back, only what's
 * really there (25 of 30 W, unplugged, too). false: not noted, so not written; or refused. */
export async function claimed(d: {
  note: (l: Left[], sure: boolean) => Promise<boolean>; read: () => Promise<Read>; write: () => Promise<boolean | "unknown">; live: () => boolean;
  sleep: (ms: number) => Promise<void>;
}, watts: number, fps: number | null): Promise<boolean | "unknown"> {
  const was = await d.read(), asked = { watts, fps };
  if (!was || (await d.note([...(was.own && !was.auto ? [] : [{ watts: was.watts, fps: null }]), asked], false)) !== true || !d.live()) return false;
  const took = await d.write();
  if (took !== true) return took;
  for (let i = 0; i < 4; i++) {
    const h = await d.read();
    if (h && !h.native && h.own) {
      const there = { watts: h.watts, fps: h.auto ? h.targetFps : null };
      await d.note([asked, there], true);
      return true;
    }
    await d.sleep(500);
  }
  return true; // taken and not read back: what was noted before stands
}
