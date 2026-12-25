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
  return async function send<E extends Answered>(s: Sent, save: () => Promise<boolean>, look: () => Promise<E | null>, p: Panel<E>): Promise<void> {
    const k = ++n;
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
