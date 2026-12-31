/**
 * Optimize's FPS limit, as a flow with no Decky dependencies (tests/frontend_flow.test.ts drives it with fakes).
 *
 * set_fps_cap only accepts the request: Steam's per-game profile is written when the game is on screen, and the
 * backend learns it from steam_written. So the outcome is one of
 *   "confirmed": Steam's profile holds the value requested (the backend's eval says so);
 *   "open":      accepted, written when the game next opens (also if it was closed since the panel looked);
 *   "confirm":   accepted with the game open, Steam hasn't confirmed it yet;
 *   "failed":    refused (false), an exception, or the backend's answer missing.
 * Only "confirmed" and "failed" are recorded with record_apply: a request still waiting never clears an earlier
 * failure of the FPS limit (the backend clears it itself when Steam confirms that same request).
 */

/** The backend's fps_limit configuration (eval.config.fps_limit). */
export type FpsConfig = {
  recommended?: number | null;
  current?: number | null;
  matches?: boolean | null;
  applied?: boolean;
  wait?: "open" | "close" | "confirm" | null;
} | null | undefined;

export type FpsOutcome = "confirmed" | "open" | "confirm" | "failed";

export type FpsDeps = {
  setFpsCap: (appid: number, fps: number | null) => Promise<boolean>;
  /** The backend's fps_limit configuration for the game, read again (game_status' eval). */
  readConfig: (appid: number) => Promise<FpsConfig>;
  sleep: (ms: number) => Promise<void>;
};

export const CONFIRM_WAIT_MS = 8000; // a first write turns the game's profile on and waits 5 s for Steam to load it
export const CONFIRM_STEP_MS = 500;

/** Steam's profile holds exactly this value, written by SweetSpot, with nothing else waiting. */
export function confirmed(c: FpsConfig, fps: number | null): boolean {
  return !!c && !c.wait && !!c.applied && (c.current ?? null) === (fps || null);
}

export async function applyFpsCap(deps: FpsDeps, appid: number, fps: number | null, running: boolean): Promise<FpsOutcome> {
  let accepted = false;
  try {
    accepted = (await deps.setFpsCap(appid, fps)) === true;
  } catch {
    return "failed";
  }
  if (!accepted) return "failed";
  // Removing the limit (Restore): nothing recommended to confirm against, so it isn't waited for
  if (fps == null) return running ? "confirm" : "open";
  let c: FpsConfig = null;
  try {
    c = await deps.readConfig(appid);
  } catch {
    c = null;
  }
  if (confirmed(c, fps)) return "confirmed";
  // closed: Steam writes it at the launch. (Opened since the panel looked: the backend says it waits for Steam)
  if (!running && c?.wait !== "confirm") return "open";
  // Open: wait for Steam to confirm this very value; an earlier confirmation of another value doesn't count
  for (let t = 0; t < CONFIRM_WAIT_MS; t += CONFIRM_STEP_MS) {
    await deps.sleep(CONFIRM_STEP_MS);
    try {
      c = await deps.readConfig(appid);
    } catch {
      continue;
    }
    if (confirmed(c, fps)) return "confirmed";
  }
  return c?.wait === "open" ? "open" : "confirm"; // (closed since the panel looked: Steam writes it at the next launch)
}

/** What Optimize records for the FPS limit: only a confirmed write or a failure; a wait records nothing. */
export function fpsRecord(o: FpsOutcome): { ok: boolean; reason?: string } | null {
  return o === "confirmed" ? { ok: true } : o === "failed" ? { ok: false, reason: "rejected" } : null;
}
