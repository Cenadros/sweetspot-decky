// Integration with the "Panel de Control" plugin (Hooandee): per-game TDP and launch option records.
// Only its public Decky API is used; if the plugin is missing, everything returns null and the UI hides it.

const PDC = "Panel de Control";
const SHORTCUT = 1073741824; // EAppType.Shortcut
const NONSTEAM_MIN = 2147483648;

export interface PdcTdp {
  key: string; // the game's key in Panel de Control
  own: boolean; // the game has its own profile (otherwise it follows the global one)
  watts: number;
  auto: boolean;
  targetFps: number | null;
  globalWatts: number;
  min: number;
  max: number; // on battery
  maxAc: number; // plugged in
  running: boolean; // it is Panel's active game (can be written now)
  writable: boolean;
  native?: boolean; // without Panel: SweetSpot's own TDP (ROG Ally helper)
  backend?: string; // native only: who writes it ("steamos-manager" or "helper")
  held?: number | null; // native only: the game's own limit once really written (Steam said so, or the helper did)
  waiting?: boolean; // native only: one is on its way
}

const ally = <T = any>(m: string, ...a: any[]): Promise<T> =>
  (window as any).DeckyBackend.call("loader/call_plugin_method", "SweetSpot", m, ...a);

/** Native TDP (without Panel): same shape as Panel's so the UI does not change. */
async function nativeTdp(appid: number): Promise<PdcTdp | null> {
  const st = await ally<any>("native_tdp_state", appid).catch(() => null);
  if (!st?.available) return null;
  const own = st.watts != null;
  return {
    key: String(appid),
    own,
    watts: own ? st.watts : st.current,
    auto: false,
    targetFps: null,
    globalWatts: st.current,
    min: st.min ?? 7,
    max: st.max ?? 25,
    maxAc: st.max ?? 25,
    running: !!st.running, // game running (saving is always possible: it applies when the game opens)
    writable: true,
    native: true,
    backend: st.backend ?? undefined,
    held: st.held ?? null,
    waiting: !!st.waiting,
  };
}

function call<T = any>(method: string, ...args: any[]): Promise<T> {
  return (window as any).DeckyBackend.call("loader/call_plugin_method", PDC, method, ...args);
}

export function pdcInstalled(): boolean {
  try {
    if (localStorage.getItem("sweetspot:sin-panel") === "1") return false; // testing: behave as if Panel were not installed
    const st = (window as any).DeckyPluginLoader?.deckyState?.publicState?.();
    return !!st?.plugins?.some((p: any) => p.name === PDC) && !st?.disabledPlugins?.includes?.(PDC);
  } catch {
    return false;
  }
}

/** Same key Panel uses: appid for Steam, "ns:<normalized name>" for non-Steam shortcuts. */
export function pdcKey(appid: number): string {
  let ov: any = null;
  try {
    ov = (window as any).appStore?.GetAppOverviewByAppID?.(appid);
  } catch {}
  const nonSteam = ov?.app_type === SHORTCUT || appid >= NONSTEAM_MIN;
  const name = (ov?.display_name ?? "").trim().toLowerCase().replace(/\s+/g, " ");
  return nonSteam && name ? "ns:" + name : String(appid);
}

export async function pdcTdp(appid: number): Promise<PdcTdp | null> {
  if (!pdcInstalled()) return nativeTdp(appid);
  try {
    const key = pdcKey(appid);
    const [rows, st] = await Promise.all([call<any[]>("list_game_profiles"), call<any>("get_tdp_state")]);
    if (!st?.supported) return null;
    const row = rows?.find((r) => r.appid === key) ?? rows?.find((r) => r.appid === String(appid));
    const t = row?.tdp;
    // not listed: Panel leaves out a game's own profile when it's equal to the global one. For its active game it says so
    const same = !t && st.appid === key && !!st.has_game_profile && st.follows_global === false;
    const own = same || (!!t && !t.follows_global);
    return {
      key,
      own,
      watts: own && t ? t.pl1 : st.global_watts,
      auto: own && t ? !!t.auto : !!(own ? st.auto_config : st.global_auto_config)?.enabled,
      targetFps: !own ? null : t ? t.target_fps ?? null : st.auto_config?.target_fps ?? null,
      globalWatts: st.global_watts,
      min: st.limits?.min ?? 5,
      max: st.limits?.max ?? 25,
      maxAc: st.manual_max_ac ?? st.limits?.max_ac ?? st.limits?.max ?? 30,
      running: st.appid === key,
      writable: !!st.tdp_control_enabled && st.game_power_owner?.write_allowed !== false,
    };
  } catch (e) {
    console.warn("SweetSpot: Panel de Control is not responding", e);
    return null;
  }
}

/** SweetSpot's own limit (Steam's profile or the helper), never Panel's. asked: what it's accepted for. */
export async function nativeWriteTdp(appid: number, watts: number, asked?: { goal: string; target: number | null }): Promise<boolean> {
  return (await ally<boolean>("set_native_tdp", appid, watts, asked ?? null).catch(() => false)) === true;
}

/** Panel didn't do it: it answered false, {ok: false} or nothing. (It answers with its state, and may ignore an order
 * without an error: when that state says otherwise, `is` tells.) */
const refused = (r: any, is?: (r: any) => boolean) => r == null || r === false || r?.ok === false || (is ? !is(r) : false);

/** As within (src/optimize.ts), which a module with no imports of its own can't take from there. */
const LOOK_MS = 5000;
const within = <T,>(look: Promise<T>, late: null): Promise<T | null> =>
  new Promise((res, rej) => {
    const limit = setTimeout(() => res(late), LOOK_MS);
    look.then(res, rej).finally(() => clearTimeout(limit));
  });

/** Panel's steps in order; the first refused stops the rest. Before each one, Panel is there with this game as its active
 * one and live() (whoever asked still has their turn): any of it can change while the one before is answered. "unknown":
 * all were taken, but the game was another one by the end, and Panel may have answered about that one. */
async function panelSteps(key: string, live: () => boolean, steps: (() => Promise<boolean>)[], accepted = () => {}): Promise<boolean | "unknown"> {
  const ours = async () => pdcInstalled() && (await within(call<any>("get_tdp_state"), null))?.appid === key;
  try {
    for (const s of steps) {
      if (!live() || !(await ours()) || !live() || !(await s())) return false;
      accepted();
    }
  } catch {
    return false;
  }
  return (await ours().catch(() => false)) ? true : "unknown";
}

/** Panel's Auto-TDP on or off for a game: its answer says how it's left. */
const setAuto = (key: string, on: boolean) => async () =>
  !refused(await call<any>("set_auto_tdp", on, "game", key, key), (r) => typeof r?.auto_tdp !== "boolean" || r.auto_tdp === on);

/** A fixed limit in the game's Panel profile. Only works with the game running (Panel requires it), and only with Panel:
 * without it nothing else is written instead. true: Panel took it, which isn't yet that it's in force. */
export const pdcWriteTdp = (key: string, watts: number, live = () => true, accepted = () => {}): Promise<boolean | "unknown"> =>
  panelSteps(key, live, [
    setAuto(key, false), // a fixed TDP excludes Auto-TDP (same as Panel does)
    async () => !refused(await call<any>("set_tdp_watts", watts, "game", key, key)),
  ], accepted);

/** Auto-TDP with an FPS target for the running game (Panel adjusts the watts by itself). true: as pdcWriteTdp. */
export const pdcWriteAuto = (key: string, fps: number, initial: number, live = () => true, accepted = () => {}): Promise<boolean | "unknown"> =>
  panelSteps(key, live, [
    async () => !refused(await call<any>("set_auto_tdp_config", fps, initial, "game", key, key), (r) => r?.appid === undefined || r.appid === key),
    setAuto(key, true),
  ], accepted);

/** Launch options added by Panel (upscalers, Mako): to keep and show them. */
export async function pdcLaunchTokens(appid: number): Promise<string[]> {
  if (!pdcInstalled()) return [];
  const key = pdcKey(appid);
  const out: string[] = [];
  for (const owner of ["upscaler", "mako"]) {
    try {
      const r = await call<any>("get_upscaler_launch_receipt", key, owner);
      for (const e of r?.env ?? []) if (e?.name && e.applied != null) out.push(`${e.name}=${e.applied}`);
      for (const w of r?.wrappers?.added ?? []) out.push(String(w));
      for (const a of r?.args?.added ?? []) out.push(String(a));
    } catch {}
  }
  return out;
}

export interface PdcMeasured {
  pl1: number; // TDP used for the most playtime
  watts: number; // actual average power draw
  gpu: number; // average GPU load (%)
  minutes: number;
  suggest: number | null; // suggested TDP if it has power to spare
}

/** What Panel measured while playing: if the game does not use the whole TDP, suggests lowering it. */
export async function pdcMeasured(appid: number, min = 5): Promise<PdcMeasured | null> {
  if (!pdcInstalled()) return null;
  for (const key of [pdcKey(appid), String(appid)]) {
    try {
      const t = await call<any>("get_telemetry", key);
      const rows = Object.entries<any>(t?.by_pl1 ?? {})
        .map(([p, v]) => ({ pl1: Number(p), secs: v.seconds ?? 0, watts: v.watts_avg ?? 0, gpu: v.gpu_avg ?? 0 }))
        .filter((r) => r.secs >= 120);
      if (!rows.length) continue;
      const r = rows.reduce((a, b) => (b.secs > a.secs ? b : a));
      // Power to spare: draws clearly less than allowed and the GPU is not maxed out
      const spare = r.watts < r.pl1 - 1.5 && r.gpu < 70;
      const suggest = spare ? Math.max(min, Math.ceil(r.watts) + 1) : null;
      return {
        pl1: r.pl1,
        watts: Math.round(r.watts * 10) / 10,
        gpu: Math.round(r.gpu),
        minutes: Math.round(r.secs / 60),
        suggest: suggest != null && suggest < r.pl1 ? suggest : null,
      };
    } catch {}
  }
  return null;
}
