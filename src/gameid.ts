// The id Steam's client opens and closes a game by. Pure: tests/frontend/gameid.test.ts.
//
// A Steam game's is its app id. A non-Steam shortcut's app id (32 bits, the top one set: what SweetSpot keeps its data
// by) isn't enough: Steam takes its game id, 64 bits: the app id above, 0x02000000 (a shortcut) below. With the app id
// alone RunGame does nothing and says nothing (measured on the ROG Ally X, block U4). It doesn't fit in a number.

const SHORTCUT_MIN = 0x80000000;
const MAX = 0xffffffff;

/** Throws on anything that isn't an app id: a game is never opened or closed by a guess. */
export function steamGameId(appid: number): string {
  if (!Number.isInteger(appid) || appid <= 0 || appid > MAX) throw new Error(`not an app id: ${appid}`);
  if (appid < SHORTCUT_MIN) return String(appid);
  return (BigInt(appid) * BigInt(0x100000000) + BigInt(0x02000000)).toString();
}
