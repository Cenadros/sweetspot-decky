// Reading the game's FPS: our own reader (gamescope), Power Control as fallback.
// The lab that lived here (lowest watts for the target) was removed with the Measure tab v11; its stored results stay readable.

const PDC = "Panel de Control";
const call = <T = any>(m: string, ...a: any[]): Promise<T> =>
  (window as any).DeckyBackend.call("loader/call_plugin_method", PDC, m, ...a);
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export interface LabStep {
  watts: number;
  fps: number;
  low: number; // 10th percentile (stutters)
  ok: boolean;
}
export interface LabResult {
  target: number;
  best: number | null; // lowest TDP that meets the target
  steps: LabStep[];
  at: string;
  aborted?: string;
}
// FPS: our own reader (gamescope). If gamescope does not respond, Panel de Control's as fallback.
type Probe = { fps?: number | null; low?: number | null; frames?: number; windows?: number[]; error?: string };
export const probeFps = (appid: number, seconds: number): Promise<Probe | null> =>
  (window as any).DeckyBackend.call("loader/call_plugin_method", "SweetSpot", "sample_fps", appid, seconds).catch(() => null);

async function panelFps(seconds: number): Promise<number[]> {
  const out: number[] = [];
  for (let i = 0; i < seconds * 2; i++) {
    const r = await call<any>("get_kiosk_live").catch(() => null);
    if (r?.fps != null) out.push(r.fps);
    await sleep(500);
  }
  return out;
}

/** One FPS reading: the average and the slowest of its half-second windows, how many it had, and whose they are. The
 * slowest half-second isn't a "1 % low", and Power Control's come at another grain: the backend only judges the
 * smoothness of gamescope's own (py_modules/advisor/performance.py). */
export type Reading = { avg: number; low: number; n: number; source: "gamescope" | "panel" };
/** null with fewer than four windows: too little to stand for the moment. */
export function toReading(windows: number[], source: Reading["source"]): Reading | null {
  const f = windows.filter((x) => Number.isFinite(x) && x > 0);
  if (f.length < 4) return null;
  return { avg: f.reduce((a, b) => a + b, 0) / f.length, low: Math.min(...f), n: f.length, source };
}
/** What Steam says, or this if it fails as it's asked */
export const orIf = <T, F>(ask: () => T, fails: F) => (): T | F => { try { return ask(); } catch { return fails; } };
/** What was read, if on() was so all along: null if it wasn't at some look (every LOOK_MS), though it is again by the end, or if a look failed.
 * It's looked at now and then: gone and back between two looks isn't seen. Once it's known not to count nobody looks any more, but the reader is still waited for,
 * however long it takes: another reading isn't to begin beside it. */
export const LOOK_MS = 250; // half of one of the reader's windows
export async function whileOn<T>(on: () => boolean, read: () => Promise<T | null>, clock = { set: (f: () => void, ms: number): any => setInterval(f, ms), clear: (h: any) => clearInterval(h) }): Promise<T | null> {
  const look = orIf(on, false);
  if (!look()) return null;
  let all = true;
  const h = clock.set(() => { if (all && !look()) all = false, clock.clear(h); }, LOOK_MS);
  try {
    const r = await read();
    return all && look() ? r : null;
  } finally {
    clock.clear(h);
  }
}
export async function readFps(appid: number, seconds: number): Promise<Reading | null> {
  const r = await probeFps(appid, seconds);
  if (r && r.error == null && Array.isArray(r.windows)) return toReading(r.windows, "gamescope"); // none, or too few: an answer too. Without them it isn't one
  return toReading(await panelFps(seconds), "panel");
}
