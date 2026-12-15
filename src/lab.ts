// Laboratorio: busca, con el juego abierto, el TDP más bajo que mantiene el objetivo de FPS.
// FPS: lector propio (gamescope), Panel como respaldo. TDP: perfil del juego en Panel o, sin Panel, el ayudante propio.
// Siempre deja el TDP como estaba al terminar (o al cancelar); si el juego se cierra a medias, lo restaura al volver a abrirlo.

import { t } from "./i18n";

const PDC = "Panel de Control";
const call = <T = any>(m: string, ...a: any[]): Promise<T> =>
  (window as any).DeckyBackend.call("loader/call_plugin_method", PDC, m, ...a);
const ally = <T = any>(m: string, ...a: any[]): Promise<T> =>
  (window as any).DeckyBackend.call("loader/call_plugin_method", "SweetSpot", m, ...a);
let nativeMode = false; // sin Panel: el TDP lo cambia el ayudante propio de SweetSpot

// ¿Sigue abierto el juego? Panel: es su juego activo. Propio: SweetSpot tiene la partida abierta.
async function stillRunning(key: string, appid: number): Promise<boolean> {
  if (nativeMode) return !!(await ally<any>("native_tdp_state", appid).catch(() => null))?.running;
  const st = await call<any>("get_tdp_state").catch(() => null);
  return st?.appid === key;
}

export interface LabStep {
  watts: number;
  fps: number;
  low: number; // percentil 10 (tirones)
  ok: boolean;
}
export interface LabResult {
  target: number;
  best: number | null; // TDP mínimo que cumple
  steps: LabStep[];
  at: string;
  aborted?: string;
}
export interface LabState {
  running: boolean;
  appid: number | null;
  watts: number | null;
  progress: string;
}

let state: LabState = { running: false, appid: null, watts: null, progress: "" };
let cancelled = false;
const listeners = new Set<(s: LabState) => void>();
const set = (s: Partial<LabState>) => {
  state = { ...state, ...s };
  listeners.forEach((f) => f(state));
};
export const labState = () => state;
export const onLab = (f: (s: LabState) => void) => {
  listeners.add(f);
  return () => listeners.delete(f);
};
export const cancelLab = () => {
  cancelled = true;
};

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

// FPS: lector propio (gamescope). Si gamescope no responde, el de Panel de Control como respaldo.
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

/** FPS cada medio segundo durante `seconds`. */
export async function fpsWindows(appid: number, seconds: number): Promise<number[]> {
  const r = await probeFps(appid, seconds);
  if (r && !r.error) return r.windows ?? [];
  return panelFps(seconds);
}

async function sampleFps(seconds: number, key: string, appid: number): Promise<number[] | null> {
  if (cancelled) return null;
  if (!(await stillRunning(key, appid))) return null; // el juego se cerró o cambió
  const out = await fpsWindows(appid, seconds);
  return cancelled ? null : out;
}

const avg = (a: number[]) => a.reduce((x, y) => x + y, 0) / a.length;
const pct = (a: number[], p: number) => [...a].sort((x, y) => x - y)[Math.floor((a.length - 1) * p)];

/**
 * Baja el TDP desde `start` hasta `min` en pasos de `step` W. En cada nivel espera a que se estabilice y mide.
 * Para en cuanto no se cumple el objetivo (media < 97 % o percentil 10 < 85 %).
 */
export async function runTdpSearch(opts: {
  appid: number;
  key: string;
  target: number;
  start: number;
  min: number;
  step?: number;
  restore: { watts: number; auto: boolean; fps: number | null };
  onRestoreLater: (r: { watts: number; auto: boolean; fps: number | null }) => Promise<void>;
  delay?: number; // segundos para volver al juego (muchos juegos se pausan al abrir el menú de Steam)
  native?: boolean;
}): Promise<LabResult> {
  nativeMode = !!opts.native;
  const step = opts.step ?? 2;
  if (state.running) return { target: opts.target, best: null, steps: [], at: "", aborted: t("lab.busy") };
  cancelled = false;
  set({ running: true, appid: opts.appid, watts: null, progress: t("lab.preparing") });
  const steps: LabStep[] = [];
  let aborted: string | undefined;
  try {
    for (let sec = opts.delay ?? 0; sec > 0; sec--) {
      if (cancelled) {
        aborted = t("lab.cancelled");
        break;
      }
      set({ progress: t("lab.countdown", { s: sec }) });
      await sleep(1000);
    }
    if (aborted) throw new Error(aborted);
    if (!nativeMode) await call("set_auto_tdp", false, "game", opts.key, opts.key);
    const levels: number[] = [];
    for (let w = opts.start; w >= opts.min; w -= step) levels.push(w);
    if (levels[levels.length - 1] !== opts.min && opts.start > opts.min) levels.push(opts.min); // probar también el mínimo
    for (const w of levels) {
      set({ watts: w, progress: t("lab.testing", { w }) });
      const ok = nativeMode
        ? await ally<boolean>("try_native_tdp", opts.appid, w).catch(() => false)
        : (await call<any>("set_tdp_watts", w, "game", opts.key, opts.key))?.ok !== false;
      if (!ok) {
        aborted = nativeMode ? t("lab.tdpFailed") : t("lab.pdcRejected");
        break;
      }
      if ((await sampleFps(6, opts.key, opts.appid)) === null) {
        aborted = cancelled ? t("lab.cancelled") : t("lab.gameClosed");
        break;
      } // estabilizar
      const f = await sampleFps(12, opts.key, opts.appid);
      if (!f) {
        aborted = cancelled ? t("lab.cancelled") : t("lab.gameClosed");
        break;
      }
      if (f.length < 10) {
        aborted = t("lab.noFps");
        break;
      }
      const s: LabStep = {
        watts: w,
        fps: Math.round(avg(f) * 10) / 10,
        low: Math.round(pct(f, 0.1) * 10) / 10,
        ok: avg(f) >= opts.target * 0.97 && pct(f, 0.1) >= opts.target * 0.85,
      };
      steps.push(s);
      set({ progress: t(s.ok ? "lab.step" : "lab.stepShort", { w, fps: s.fps }) });
      if (!s.ok) break;
    }
  } catch (e) {
    if (!aborted) aborted = String(e);
  } finally {
    // Dejarlo como estaba (propio: el guardado del juego o el de antes; si el juego se cerró, ya lo restauró el backend)
    if (nativeMode) {
      await ally("try_native_tdp", opts.appid, null).catch(() => {});
    } else if (await stillRunning(opts.key, opts.appid)) {
      if (opts.restore.auto && opts.restore.fps) {
        await call("set_auto_tdp_config", opts.restore.fps, opts.restore.watts, "game", opts.key, opts.key).catch(() => {});
        await call("set_auto_tdp", true, "game", opts.key, opts.key).catch(() => {});
      } else {
        await call("set_tdp_watts", opts.restore.watts, "game", opts.key, opts.key).catch(() => {});
      }
    } else {
      await opts.onRestoreLater(opts.restore);
    }
    set({ running: false, watts: null, progress: "" });
  }
  const good = steps.filter((s) => s.ok);
  return {
    target: opts.target,
    best: good.length ? good[good.length - 1].watts : null,
    steps,
    at: stamp(), // "YYYY-MM-DD HH:MM", formatted for the UI language when shown
    aborted,
  };
}

function stamp(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
