// What the panel worked out of a game, sent to the backend, and what's done with its two answers. A shortcut keeps its id when it's
// made to open another game, so the id alone doesn't tell whose an answer is: `whose` does (get_game, set_panel_state, game_state).
// No React and no Decky here, so the very path the panel uses is tested on its own (tests/frontend/looks.test.ts).

export type Sent = { appid: number; whose?: string };
export type Answered = { whose?: string | null };

/** What Content gives it: who's on screen, whose data it's showing, and what to do */
export type Panel<E> = {
  current: () => number | null;
  shown: () => string | undefined;
  ev: (e: E) => void; // the game's state, for the one on screen
  saved: (id: number) => void; // the library and the list look again
  again: (id: number) => Promise<boolean>; // the game's data are another one's now: load them. Whether they were
};

/** The data that come are of another game than the ones on screen, under the same id: nothing the player chose there, or was in the
 * middle of, is this one's. (undefined: nothing was on screen) */
export const another = (shown: string | undefined, came: string | undefined): boolean => shown !== undefined && shown !== came;

/** One for each panel: remembers the newest look answered of each id, and the game each was last loaded again for. */
export function looks() {
  const answered = new Map<number, number>();
  const refused = new Map<number, string | undefined>();
  let n = 0;
  return async function send<E extends Answered>(s: Sent, save: () => Promise<boolean | null>, look: () => Promise<E | null>, p: Panel<E>): Promise<void> {
    const k = ++n;
    // (save: null, there's nothing to keep, only something to ask)
    // each by itself: one that fails takes nothing from the other, nor stands for it
    const [kept, ev] = await Promise.all([save().catch(() => null), look().catch(() => null)]);
    if ((kept === null && !ev) || k < (answered.get(s.appid) ?? 0)) return; // it says nothing, or a newer look of this id already did
    answered.set(s.appid, k);
    const here = p.current() === s.appid;
    if (here && p.shown() !== s.whose) return; // the panel already shows another game's data under the same id
    if (kept === false || (ev && ev.whose !== s.whose)) {
      // it was of the game it opened before. Loaded again once for each: if it comes back with the same one, asking once more changes nothing
      const asked = refused.has(s.appid) && refused.get(s.appid) === s.whose;
      if (!here || asked) return;
      refused.set(s.appid, s.whose);
      if (!(await p.again(s.appid).catch(() => false))) refused.delete(s.appid); // not loaded: the next look tries again
      return;
    }
    if (kept) refused.delete(s.appid);
    if (ev && here) p.ev(ev);
    if (kept) p.saved(s.appid);
  };
}

/** What a view shows besides get_game's was of another game: the shortcut opens another one by now. */
export class Another extends Error {}

export type Look = (appid: number, whose: string | null, name: string, args: unknown[]) => Promise<{ done: boolean; out?: any }>;

/** Reads for the view of `whose` (Plugin.look): each gives that game's, or throws Another. */
export const readsOf = (look: Look, whose: string | undefined) => <R,>(name: string) => async (appid: number, ...args: unknown[]): Promise<R> => {
  const r = await look(appid, whose ?? null, name, args);
  if (r?.done !== true) throw new Another(name);
  return r.out as R;
};

/** The shortcut wouldn't stay the same game while it was read. Its message is the backend's, for the player. */
export class Unsteady extends Error {}

/** get_game, asked again a few times if the shortcut wouldn't stay the same game while it was read. Then it fails as any load does: what
 * was on screen stays, and nothing's shown of what came. */
export const STEADY_TRIES = 3;
export async function steady<G extends { unsteady?: boolean; error?: string }>(ask: () => Promise<G>, pause: () => Promise<void>): Promise<G> {
  for (let i = 1; ; i++) {
    const g = await ask();
    if (!g?.unsteady) return g;
    if (i >= STEADY_TRIES) throw new Unsteady(g.error ?? "");
    await pause();
  }
}

/** For a load that fails that way: said, and not loaded (false), so that whoever waits for it goes on. Any other failure is as ever. */
export const orUnsteady = (say: (why: string) => void) => (e: unknown): boolean => {
  if (!(e instanceof Unsteady)) throw e;
  say(e.message);
  return false;
};

/** Something of the view turns out to be another game's: its data are loaded again, one load at a time, and STEADY_TRIES at most for the
 * same `whose` until QUIET_MS go by with none. done: some data of its came, by this load or by any other; so what was missing is to be
 * read again, though it's the same game. */
export const QUIET_MS = 30000;
export function strays(again: (id: number) => Promise<unknown>, here: (id: number, whose: string | undefined) => boolean, done: () => void,
  now: () => number = Date.now) {
  const asked = new Map<number, { whose: string | undefined; n: number; at: number }>();
  const loading = new Set<number>(), missing = new Set<number>();
  return {
    met: (id: number, whose: string | undefined) => {
      if (!here(id, whose)) return;
      missing.add(id);
      const was = asked.get(id), n = was && was.whose === whose && now() - was.at < QUIET_MS ? was.n : 0;
      if (loading.has(id) || n >= STEADY_TRIES) return;
      asked.set(id, { whose, n: n + 1, at: now() });
      loading.add(id);
      void again(id).catch(() => {}).then(() => loading.delete(id));
    },
    /** get_game's data of this id are being put on screen */
    came: (id: number) => {
      if (missing.delete(id)) done();
    },
  };
}
