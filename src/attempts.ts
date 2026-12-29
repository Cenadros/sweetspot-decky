// The player picks a priority or a target, and the backend answers for the one it has kept. Each pick is an attempt of its own, though it goes
// back to what there was: what was asked, being loaded or being waited for in an earlier one says nothing of this one. No React and no Decky here, so
// the very path the panel uses is tested with a clock of the test's own (tests/frontend/attempts.test.ts).

/** With no answer for what's on screen in this long, it's said that it couldn't be checked */
export const LATE_MS = 15000;

export type Clock = { set: (f: () => void, ms: number) => unknown; clear: (h: any) => void };
const REAL: Clock = { set: (f, ms) => setTimeout(f, ms), clear: (h) => clearTimeout(h) };

export type Pick = {
  game: number;
  save: () => Promise<boolean>; // whether it was kept
  refused: () => boolean; // it wasn't even asked: it's another game's view
  here: () => boolean; // its game is still the one on screen
  say: () => void; // that it wasn't kept
  undo: () => Promise<unknown>; // back to the one there was
  back: () => boolean; // or it's the one that's coming to it: its data aren't in yet
  look: () => Promise<unknown>; // they're asked for anew
};

/** One for each panel. redraw: what's told by late() or saving() may have changed. */
export function attempts(redraw: () => void, clock: Clock = REAL) {
  let n = 0, picks = 0, last = 0, ids = 0, came = 0; // came: the attempt the game on screen came with
  const held = new Map<number, unknown>(); // what's being saved, each with its own time
  const picked = new Map<number, number>(); // {game: how many times its priority was picked}
  let keeping: number | null = null; // the game whose last pick is being kept
  let waits: string | null = null, late: string | null = null, h: unknown = null;
  const its = (key: string) => `${n}|${key}`;
  const drop = () => {
    if (h !== null) clock.clear(h);
    h = null;
  };
  /** Something else is on screen from now on: nothing asked before counts, nor its time */
  const begin = (): number => {
    drop();
    waits = late = null;
    n++;
    redraw();
    return n;
  };
  const release = (id: number) => {
    if (!held.has(id)) return;
    clock.clear(held.get(id));
    held.delete(id);
    if (!held.size) redraw();
  };
  /** Something is being saved: nothing's asked till it's released, or till its time is over (it may never be told, and the answer says what's kept).
   * over: what to do then, before anything's asked */
  const hold = (over?: () => void): number => {
    const id = ++ids;
    held.set(id, clock.set(() => (over?.(), release(id)), LATE_MS));
    return id;
  };
  const free = () => {
    held.forEach((t) => clock.clear(t));
    held.clear();
  };
  return {
    now: () => n,
    is: (k: number) => k === n,
    begin,
    /** Another game: a pick still being saved was the previous one's */
    game: () => {
      picks++;
      keeping = null;
      free();
      came = begin();
    },
    /** Whether that attempt is of something the player picked in this game, and not of having come to it */
    picked: (k: number) => k > came,
    /** A priority or a target is being kept: the backend would still answer for the one before, so it isn't asked yet */
    saving: () => held.size > 0,
    hold,
    release,
    /** After each drawing. key: what's on screen with no answer of its own; null: it has it. The time runs from the first drawing that lacks it. */
    see: (key: string | null) => {
      const k = key === null ? null : its(key);
      if (k === waits) return;
      drop();
      const told = late !== null;
      waits = k;
      late = null;
      if (k !== null)
        h = clock.set(() => {
          h = null;
          late = k;
          redraw();
        }, LATE_MS);
      if (told) redraw();
    },
    late: (key: string) => late === its(key),
    /** For a load of that game that begins now: whether it may say its priority, once it's in (mayTell). The backend tells the one it had: not if
     * another is being kept, nor if one is picked since */
    telling: (game: number): number => (keeping === game ? -1 : picked.get(game) ?? 0),
    mayTell: (game: number, k: number): boolean => k === (picked.get(game) ?? 0),
    /** One that can't be kept is undone in its own game, and only if nothing was picked since */
    pick: async (p: Pick): Promise<void> => {
      const mine = ++picks, before = last, id = (last = hold(() => { if (picks === mine) keeping = null; }));
      keeping = p.game;
      const turn = (picked.get(p.game) ?? 0) + 1;
      picked.set(p.game, turn);
      release(before); // (only the last pick is waited for)
      begin();
      const kept = (await p.save().catch(() => false)) && !p.refused();
      if (!kept) p.say();
      // Told once its time was over, or after going to another game and back: what's on screen may be from before it, and another may have been kept since. It's asked
      const late = !held.has(id);
      if (kept && late && picked.get(p.game) === turn && (p.here() || p.back())) {
        if (picks === mine) begin();
        return void (await p.look());
      }
      if (picks !== mine) return;
      keeping = null;
      begin(); // (what was loaded while it was being kept may be of the one before)
      const undone = !kept && p.here() ? p.undo() : null;
      release(id); // (once it's back to the one there was: nothing's asked of the other)
      await undone;
    },
    /** The panel closes */
    stop: () => {
      drop();
      free();
    },
  };
}
