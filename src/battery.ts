// How long a full battery would last, told as what it is: an estimate, from the mean draw kept for a game and priority. Pure: no Decky, no
// backend calls, no translations (tests/frontend/battery.test.ts).

/** get_battery's answer. measured: the whole console's mean draw (the battery's own reading, never the APU's nor the limit) and the minutes
 * it's from, by the priority whose graphics were last applied (not always the one played at). All the time unplugged with the game open, together:
 * menus and pauses too, whatever the FPS target, limit, brightness or settings. */
export type Battery = {
  full_wh: number | null;
  now_wh: number | null;
  pct: number | null;
  status: string;
  power_w?: number | null;
  measured: Record<string, { w: number; min: number }>;
};

/** hours: of a full charge, never the ones left. wh, w and min: what they're worked out from, to be told with them. */
export type FullCharge = { hours: number; wh: number; w: number; min: number };

const MIN_MINUTES = 5; // about five: get_battery gives them rounded, so 275 s are 5
const MIN_W = 0.5; // no console being played drains less (as drain.MIN_W): it's a reading that isn't one
const figure = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x) && x > 0;

/** null: something it needs is missing or isn't a figure, and nothing else stands for it. */
export function fullCharge(b: Battery | null | undefined, priority: string): FullCharge | null {
  const m = b?.measured?.[priority], wh = b?.full_wh;
  if (!figure(wh) || !m || !figure(m.w) || m.w < MIN_W || !figure(m.min) || m.min < MIN_MINUTES) return null;
  return { hours: wh / m.w, wh, w: m.w, min: m.min };
}

/** To the nearest ten minutes: an estimate isn't known any closer. */
export function hoursText(h: number): string {
  const m = Math.max(10, Math.round((h * 60) / 10) * 10);
  const hh = Math.floor(m / 60), mm = m % 60;
  return hh ? `${hh} h${mm ? ` ${mm} min` : ""}` : `${mm} min`;
}
