// Integración con el plugin «Panel de Control» (Hooandee): TDP por juego y registros de opciones de arranque.
// Solo se usa su API pública de Decky; si el plugin no está, todo devuelve null y la UI lo oculta.

const PDC = "Panel de Control";
const SHORTCUT = 1073741824; // EAppType.Shortcut
const NONSTEAM_MIN = 2147483648;

export interface PdcTdp {
  key: string; // clave del juego en Panel de Control
  own: boolean; // el juego tiene perfil propio (si no, sigue el global)
  watts: number;
  auto: boolean;
  targetFps: number | null;
  globalWatts: number;
  min: number;
  max: number; // con batería
  maxAc: number; // enchufado
  running: boolean; // es el juego activo en Panel (se puede escribir ya)
  writable: boolean;
  native?: boolean; // sin Panel: TDP propio de Ally Advisor (ayudante de la ROG Ally)
}

const ally = <T = any>(m: string, ...a: any[]): Promise<T> =>
  (window as any).DeckyBackend.call("loader/call_plugin_method", "Ally Advisor", m, ...a);

/** TDP propio (sin Panel): mismo formato que el de Panel para que la interfaz no cambie. */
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
    running: !!st.running, // juego abierto (guardar se puede siempre: se aplica al abrirlo)
    writable: true,
    native: true,
  };
}

function call<T = any>(method: string, ...args: any[]): Promise<T> {
  return (window as any).DeckyBackend.call("loader/call_plugin_method", PDC, method, ...args);
}

export function pdcInstalled(): boolean {
  try {
    if (localStorage.getItem("ally-advisor:sin-panel") === "1") return false; // pruebas: como si no estuviera
    const st = (window as any).DeckyPluginLoader?.deckyState?.publicState?.();
    return !!st?.plugins?.some((p: any) => p.name === PDC) && !st?.disabledPlugins?.includes?.(PDC);
  } catch {
    return false;
  }
}

/** Misma clave que usa Panel: appid para Steam, «ns:<nombre normalizado>» para accesos no-Steam. */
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
    const own = !!t && !t.follows_global;
    return {
      key,
      own,
      watts: own ? t.pl1 : st.global_watts,
      auto: own ? !!t.auto : !!st.auto_tdp,
      targetFps: own ? t.target_fps ?? null : null,
      globalWatts: st.global_watts,
      min: st.limits?.min ?? 5,
      max: st.limits?.max ?? 25,
      maxAc: st.manual_max_ac ?? st.limits?.max_ac ?? st.limits?.max ?? 30,
      running: st.appid === key,
      writable: !!st.tdp_control_enabled && st.game_power_owner?.write_allowed !== false,
    };
  } catch (e) {
    console.warn("Ally Advisor: Panel de Control no responde", e);
    return null;
  }
}

/** Guarda el TDP en el perfil del juego de Panel. Solo funciona con el juego abierto (así lo exige Panel). */
export async function pdcWriteTdp(key: string, watts: number): Promise<boolean> {
  if (!pdcInstalled()) return !!(await ally<boolean>("set_native_tdp", Number(key), watts).catch(() => false));
  try {
    const st = await call<any>("get_tdp_state");
    if (st?.appid !== key) return false;
    await call("set_auto_tdp", false, "game", key, key); // un TDP fijo excluye el Auto-TDP (igual que hace Panel)
    const r = await call<any>("set_tdp_watts", watts, "game", key, key);
    return r?.ok !== false;
  } catch {
    return false;
  }
}

/** Opciones de arranque que añadió Panel (escaladores, Mako): para conservarlas y mostrarlas. */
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
  pl1: number; // TDP con el que más se ha jugado
  watts: number; // consumo real medio
  gpu: number; // carga media de la GPU (%)
  minutes: number;
  suggest: number | null; // TDP sugerido si le sobra potencia
}

/** Lo que Panel ha medido jugando: si el juego no usa todo el TDP, sugiere bajarlo. */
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
      // Le sobra potencia: consume claramente menos de lo permitido y la GPU no va al límite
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

/** Auto-TDP con objetivo de FPS para el juego abierto (Panel ajusta los vatios solo). */
export async function pdcWriteAuto(key: string, fps: number, initial: number): Promise<boolean> {
  if (!pdcInstalled()) return false; // el TDP propio no tiene Auto-TDP
  try {
    const st = await call<any>("get_tdp_state");
    if (st?.appid !== key) return false;
    await call("set_auto_tdp_config", fps, initial, "game", key, key);
    await call("set_auto_tdp", true, "game", key, key);
    return true;
  } catch {
    return false;
  }
}
