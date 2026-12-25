// What the player asks for on a game's view. A shortcut keeps its id when it's made to open another game, so every order says whose
// the view was (get_game's `whose`), as it was drawn or, in a dialog, as it was opened; and every step of one press says the same one.
// The backend looks at it before anything's done (Plugin.order). No React and no Decky here (tests/frontend/orders.test.ts).

export type Answer = { done: true; out: any } | { done: false; error?: string | null };
export type Call = (appid: number, whose: string | null, name: string, args: unknown[]) => Promise<Answer>;

/** The order wasn't for the game the shortcut opens now, or that isn't known. Its message is what there is to say of it. */
export class Refused extends Error {}

export type Orders = {
  /** The order, for whoever takes a function of its own. Throws Refused. */
  <R>(name: string): (appid: number, ...args: unknown[]) => Promise<R>;
  /** Why one of these was refused; "" with nothing particular to say; null: none was. After one, no other is even asked. */
  refused: () => string | null;
};

/** The orders of one press on the view of `whose`. */
export function ordersOn(call: Call, whose: string | undefined): Orders {
  let no: string | null = null;
  const f = <R,>(name: string) => async (appid: number, ...args: unknown[]): Promise<R> => {
    if (no !== null) throw new Refused(no);
    const r = await call(appid, whose ?? null, name, args);
    if (!r || r.done !== true) {
      no = (r && r.error) || "";
      throw new Refused(no);
    }
    return r.out as R;
  };
  return Object.assign(f, { refused: () => no });
}

/** What comes of a step that's refused, where a flow has its own word for "it's no longer what was seen". Anything else goes on. */
export const orElse = async <T,>(p: Promise<T>, changed: T): Promise<T> => {
  try {
    return await p;
  } catch (e) {
    if (e instanceof Refused) return changed;
    throw e;
  }
};
