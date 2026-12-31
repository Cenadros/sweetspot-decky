// Loading a game's data for the panel (Content.reload) without an old answer overwriting a newer one. No React and
// no Decky here, so the very path the panel uses is tested on its own (tests/frontend/loads.test.ts).

/** Per game, only the newest load may show: an answer to an older load of the same game is dropped, and so is any
 * answer once another game is on screen. A load of another game never invalidates this one's.
 * One that fails fails for whoever waits for it, whichever it is; lost is told only if it would have been shown. */
export function perGame() {
  const last = new Map<number, number>();
  let n = 0;
  return async function run<T>(id: number, ask: () => Promise<T>, current: () => number | null, lost?: (e: unknown) => void): Promise<T | null> {
    const k = ++n;
    last.set(id, k);
    const shows = () => last.get(id) === k && current() === id;
    try {
      const r = await ask();
      return shows() ? r : null;
    } catch (e) {
      if (shows()) lost?.(e);
      throw e;
    }
  };
}
export type Loads = ReturnType<typeof perGame>;

/** What Content.reload asks the backend and Steam for a game, all at once */
export type GameFetch<G, D, T, S> = {
  game: (id: number, fresh: boolean) => Promise<G>;
  details: (id: number) => Promise<D>;
  tools: () => Promise<T>;
  saved: (id: number) => Promise<S>;
  /** They didn't come, and nothing newer was asked for of the game that's still on screen */
  lost?: (e: unknown) => void;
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
    orElse(f.tools, [] as T[], ms), orElse(() => f.saved(id), false, ms)]), current, f.lost);
  if (!got) return false; // a newer load of this game answered or will, or you are on another game
  const [g, d, tools, saved] = got;
  apply({ g, d, tools, saved });
  return true;
}
