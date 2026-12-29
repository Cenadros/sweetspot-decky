// The player picks a priority or a target, and the backend answers for the one it has kept. Each pick is an attempt of its own, though it goes
// back to what there was: what was asked, being loaded or being waited for in an earlier one says nothing of this one. No React and no Decky here, so
// the very path the panel uses is tested with a clock of the test's own (tests/frontend/attempts.test.ts).

/** With no answer for what's on screen in this long, it's said that it couldn't be checked */
export const LATE_MS = 15000;

export type Clock = { set: (f: () => void, ms: number) => unknown; clear: (h: any) => void };
const REAL: Clock = { set: (f, ms) => setTimeout(f, ms), clear: (h) => clearTimeout(h) };

export type Pick = {
  save: () => Promise<boolean>; // whether it was kept
  refused: () => boolean; // it wasn't even asked: it's another game's view
  here: () => boolean; // its game is still the one on screen
  say: () => void; // that it wasn't kept
  undo: () => Promise<unknown>; // back to the one there was
};

/** One for each panel. redraw: what's told by late() or saving() may have changed. */
export function attempts(redraw: () => void, clock: Clock = REAL) {
  let n = 0, picks = 0, last = 0, ids = 0;
  const held = new Map<number, unknown>(); // what's being saved, each with its own time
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
      free();
      begin();
    },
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
    /** One that can't be kept is undone in its own game, and only if nothing was picked since */
    pick: async (p: Pick): Promise<void> => {
      const mine = ++picks, before = last, id = (last = hold());
      release(before); // (only the last pick is waited for)
      begin();
      const kept = (await p.save().catch(() => false)) && !p.refused();
      if (!kept) p.say();
      if (picks !== mine) return;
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
