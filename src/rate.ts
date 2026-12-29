/** What the panel says of the screen's refresh rate beside the FPS target: which one suits it, never that it's set or will be. The limit may be waiting, or be the
 * player's own, with the rate they have: then nothing's asked of Steam. Only a screen without variable refresh rate (refresh_min) has it set by SweetSpot, along with
 * Steam's FPS limit, to a whole multiple of it: the same one the backend asks for (main.py, _even_refresh; tests/test_shown_rate.py). */
export type Screen = { max_hz: number; refresh_min?: number | null };

/** The top of the FPS slider. The screen isn't known at first: meanwhile, never under the target that's there */
export const topFps = (dev: Screen | null, fps: number) => dev?.max_hz ?? Math.max(60, fps);

/** limited: Steam has an FPS limit for the game (one added by hand hasn't, and its screen's rate isn't set). stays: the target of a Power Control's Auto-TDP that Optimize
 * won't touch: the limit isn't put under it. null: there's nothing to say, or it can't be told */
export function rateNote(fps: number, dev: Screen | null, limited: boolean, stays: number | null): { key: "v9.fps.deckHz" | "v9.fps.deckStutter"; vars: Record<string, number> } | null {
  const min = dev?.refresh_min;
  if (!dev || !min || !limited || (stays != null && stays > fps)) return null;
  const hz = [1, 2, 3, 4, 5, 6].map((k) => fps * k).find((x) => x >= min && x <= dev.max_hz);
  if (hz === undefined) return { key: "v9.fps.deckStutter", vars: { min } };
  return hz < dev.max_hz ? { key: "v9.fps.deckHz", vars: { n: hz } } : null;
}
