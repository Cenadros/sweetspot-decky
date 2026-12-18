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

/** FPS every half second for `seconds`. */
export async function fpsWindows(appid: number, seconds: number): Promise<number[]> {
  const r = await probeFps(appid, seconds);
  if (r && !r.error) return r.windows ?? [];
  return panelFps(seconds);
}
