// Loading a game's data for the panel (Content.reload) without an old answer overwriting a newer one. No React and
// no Decky here, so the very path the panel uses is tested on its own (tests/frontend/loads.test.ts).

/** With no answer in this long it's said, with a way to try again: a call to the backend has no time of its own, and may never end. It isn't
 * given up: if it comes and nothing newer was asked for, it's shown. */
export const WAIT_MS = 15000;
type Clock = { set: (f: () => void, ms: number) => unknown; clear: (h: any) => void };
const REAL: Clock = { set: (f, ms) => setTimeout(f, ms), clear: (h) => clearTimeout(h) };

/** Per game (or per view, by its own name), only the newest load may show: an answer to an older load of the same game is dropped, and so is any
 * answer once another game is on screen. A load of another game never invalidates this one's.
 * One that fails fails for whoever waits for it, whichever it is; lost is told only if it would have been shown. So is late, once, when it takes that long. */
export function perGame<K extends number | string = number>(clock: Clock = REAL) {
  const last = new Map<K, number>(), going = new Map<K, unknown>(); // going: the newest of each that hasn't ended, with its time
  let n = 0, stopped = false;
  const end = (id: K) => {
    clock.clear(going.get(id));
    going.delete(id);
  };
  async function run<T>(id: K, ask: () => Promise<T>, current: () => K | null, lost?: (e: unknown) => void, late?: () => void, wait = WAIT_MS): Promise<T | null> {
    const k = ++n;
    end(id);
    last.set(id, k);
    const shows = () => last.get(id) === k && current() === id;
    going.set(id, late && !stopped ? clock.set(() => { if (shows()) late(); }, wait) : undefined);
    try {
      const r = await ask();
      return shows() ? r : null;
    } catch (e) {
      if (shows()) lost?.(e);
      throw e;
    } finally {
      if (last.get(id) === k) end(id);
    }
  }
  return Object.assign(run, {
    /** The newest load of that game is still to end */
    pending: (id: K) => going.has(id),
    /** Whatever's on its way of that game is from before something that changed it: it won't show, however it ends */
    drop: (id: K) => {
      end(id);
      last.delete(id);
    },
    /** The panel closes: no time runs any more */
    stop: () => {
      stopped = true;
      going.forEach((h) => clock.clear(h));
    },
  });
}
export type Loads = ReturnType<typeof perGame<number>>;

/** What Content.reload asks the backend and Steam for a game, all at once */
export type GameFetch<G, D, T, S> = {
  game: (id: number, fresh: boolean) => Promise<G>;
  details: (id: number) => Promise<D>;
  tools: () => Promise<T>;
  saved: (id: number) => Promise<S>;
  /** They didn't come, and nothing newer was asked for of the game that's still on screen */
  lost?: (e: unknown) => void;
  /** Nor have they in WAIT_MS */
  late?: () => void;
};

/** What the panel can do without: one of these failing, or not answering in SECONDARY_MS, never leaves it waiting
 * forever with nothing to focus. */
export const SECONDARY_MS = 5000;
const orElse = <T>(ask: () => Promise<T>, without: T, ms: number): Promise<T> => {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const late = new Promise<never>((_, no) => (timer = setTimeout(() => no(new Error("no answer")), ms)));
  return Promise.race([Promise.resolve().then(ask), late])
    .catch((e) => {
      console.error("SweetSpot: a secondary read failed", e);
      return without;
    })
    .finally(() => clearTimeout(timer));
};

/** Content.reload: ask everything, and apply it only if it is still the newest load of the game on screen. The game's
 * own data must come; without the list of installed Proton tools or whether the game's launch options were saved, the
 * panel shows neither those tools nor the button to put the options back, until the next load.
 * Returns whether it was applied. */
export async function loadGame<G, D, T>(loads: Loads, f: GameFetch<G, D, T[], boolean>, current: () => number | null,
                                          id: number, fresh: boolean,
                                          apply: (r: { g: G; d: D; tools: T[]; saved: boolean }) => void,
                                          ms = SECONDARY_MS): Promise<boolean> {
  const got = await loads(id, () => Promise.all([f.game(id, fresh), f.details(id),
    orElse(f.tools, [] as T[], ms), orElse(() => f.saved(id), false, ms)]), current, f.lost, f.late);
  if (!got) return false; // a newer load of this game answered or will, or you are on another game
  const [g, d, tools, saved] = got;
  apply({ g, d, tools, saved });
  return true;
}
