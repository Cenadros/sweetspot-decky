import {
  ConfirmModal,
  DialogButton,
  Dropdown,
  Focusable,
  Navigation,
  afterPatch,
  appDetailsClasses,
  createReactTreePatcher,
  findInReactTree,
  PanelSection,
  PanelSectionRow,
  Router,
  SliderField,
  ToggleField,
  Spinner,
  showModal,
  staticClasses,
} from "@decky/ui";
import {
  addEventListener,
  callable,
  definePlugin,
  removeEventListener,
  routerHook,
  toaster,
  useQuickAccessVisible,
} from "@decky/api";
import { useEffect, useRef, useState } from "react";
import {
  PdcMeasured,
  PdcTdp,
  pdcInstalled,
  pdcKey,
  pdcLaunchTokens,
  pdcMeasured,
  pdcTdp,
  pdcWriteAuto,
  pdcWriteTdp,
} from "./pdc";
import * as launchMerge from "./launch";
import { LabResult, LabState, cancelLab, labState, onLab, fpsWindows, runTdpSearch } from "./lab";
import {
  FaBalanceScale,
  FaBatteryHalf,
  FaBolt,
  FaCheck,
  FaCheckCircle,
  FaChevronDown,
  FaHandPaper,
  FaExclamationTriangle,
  FaInfoCircle,
  FaStar,
} from "react-icons/fa";

// ------------------------------------------------------------------ tipos

type PresetKey = "bateria" | "equilibrado" | "rendimiento" | "calidad";
const PRESETS: PresetKey[] = ["bateria", "equilibrado", "rendimiento", "calidad"];
const PRESET_LABEL: Record<PresetKey, string> = {
  bateria: "Batería",
  equilibrado: "Equilibrado",
  rendimiento: "Rendimiento",
  calidad: "Calidad",
};

interface Preset {
  target_fps?: number;
  target_user?: boolean;
  tdp_w?: number;
  resolution?: string;
  upscaling?: string;
  summary?: string;
  settings?: Record<string, string>;
  launch_options?: string;
  files?: { key: string; label?: string; setting?: string }[];
  captured_at?: string;
  captured_count?: number;
  engine_auto?: string;
  overridden?: number;
}

interface Profile {
  appid: number;
  name: string;
  proton?: {
    use: boolean;
    recommended?: string;
    alternatives?: string[];
    reason?: string;
    known_issues?: string[];
  };
  launch_options?: { recommended?: string; reason?: string };
  presets?: Partial<Record<PresetKey, Preset>>;
  confidence?: string;
  _source?: string;
}

interface GameInfo {
  appid: number;
  profile: Profile | null;
  protondb: { tier?: string; trendingTier?: string; total?: number; confidence?: string } | null;
  backups: string[];
  can_apply_graphics: boolean;
  can_capture: boolean;
  research?: {
    available: boolean;
    running: boolean;
    done: { at: string; by: string; notes?: string } | null;
    confidence: string | null;
    sources: string[] | null;
  };
  capture_info: { file: string; format: string; engine: string | null; method: string; count: number } | null;
  learning: boolean;
  running: boolean;
  known_locations?: { source: string; version: string; files: { file: string; format: string }[]; expected: string[]; registry: string[] };
  last_applied?: { preset: string; at: string; total: number; verified: number | null } | null;
  diffs?: Record<string, { label: string; now: string; new: string; changed: boolean; manual?: boolean }[]>;
  situation?: { situation: "bateria" | "enchufado" | "tv"; prefs: Record<string, string>; suggest: PresetKey | null };
}

// --------------------------------------------------------------- backend

const getGame = callable<[appid: number], GameInfo>("get_game");
// Límite de FPS (gamescope): el backend lo pone al abrir el juego y lo quita al cerrarlo
const setFpsCap = callable<[appid: number, fps: number | null], boolean>("set_fps_cap");
const setGoal = callable<[appid: number, fps: number | null, hours: number | null], boolean>("set_goal");
const setTarget = callable<[appid: number, preset: string, fps: number | null], boolean>("set_target");
// Decimales a la española
const dec = (n: number | null | undefined) => (n == null ? "—" : n.toLocaleString("es-ES", { maximumFractionDigits: 1 }));
const TARGET_CHOICES = [30, 40, 45, 60, 90];
const applyGraphics = callable<[appid: number, preset: string], { ok: boolean; error?: string; files?: number }>(
  "apply_graphics"
);
const restoreBackup = callable<[appid: number, stamp: string], { ok: boolean; error?: string }>("restore_backup");
const saveLaunchOriginal = callable<[appid: number, original: string], boolean>("save_launch_original");
const popLaunchOriginal = callable<[appid: number], string | null>("pop_launch_original");
type Battery = {
  full_wh: number | null;
  now_wh: number | null;
  pct: number | null;
  status: string;
  measured: Record<string, { w: number; min: number }>;
};
const getBattery = callable<[appid: number], Battery>("get_battery");
const getLab = callable<[appid: number], Record<string, LabResult>>("get_lab");
type SesAgg = { min: number; n: number; fps: number; low: number; w: number };
type HistItem = {
  kind: "ses" | "crash";
  at: string;
  min: number;
  preset?: string;
  fps?: number;
  low?: number;
  w?: number;
  temp?: number;
  tmax?: number;
  bat?: number;
  build?: string | null;
  tool?: string | null;
  reasons?: string[];
};
type Regress = { preset: string; fps_before: number; fps_after: number; w_before: number; w_after: number; build: string };
type Sessions = {
  presets: Record<string, SesAgg>;
  live: { preset: string; min: number; samples: number } | null;
  history?: HistItem[];
  regress?: Regress | null;
};
const getSessions = callable<[appid: number], Sessions>("get_sessions");
type CrashRec = { at: string; dur: number; tool: string | null; short: boolean; reasons: string[] };
type Crashes = {
  last: CrashRec | null;
  works: { tool: string; min: number; at: string } | null;
  bad_tools: Record<string, number>;
  history: CrashRec[];
};
const setSessionTool = callable<[appid: number, tool: string, launch: string], boolean>("set_session_tool");
const researchGame = callable<[appid: number, name: string], { ok: boolean; error?: string; keys?: number }>(
  "research_game"
);
const researchListeners = new Set<(appid: number) => void>();
const getCrashes = callable<[appid: number], Crashes>("get_crashes");
const setLabActive = callable<[appid: number, on: boolean], boolean>("lab_active");
type LiveWarn = { kind: string; title: string; body: string };
const liveCheck = callable<[appid: number, fps: number | null], LiveWarn[]>("live_check");
const addFps = callable<[appid: number, avg: number, low: number, n: number], boolean>("add_fps");
const saveLab = callable<[appid: number, preset: string, result: LabResult], boolean>("save_lab");

const BASE_W = 6; // pantalla, RAM, SSD… cuando aún no se ha medido nada

function fmtHours(h: number): string {
  if (!isFinite(h) || h <= 0) return "—";
  const m = Math.round((h * 60) / 10) * 10;
  const hh = Math.floor(m / 60);
  const mm = m % 60;
  return hh ? `${hh} h${mm ? ` ${mm} min` : ""}` : `${mm} min`;
}

type TdpPending = { key: string; watts: number; fps?: number | null };
const getTdpPending = callable<[], Record<string, TdpPending>>("get_tdp_pending");
const setTdpPending = callable<[appid: number, key: string | null, watts: number | null, fps?: number | null], any>(
  "set_tdp_pending"
);
const hasLaunchOriginal = callable<[appid: number], boolean>("has_launch_original");
const listCustomTools = callable<[], string[]>("list_custom_tools");
const capturePreset = callable<[appid: number, preset: string], { ok: boolean; error?: string; count?: number }>(
  "capture_preset"
);
const learnStart = callable<[appid: number], { ok: boolean; error?: string }>("learn_start");
const learnFinish = callable<[appid: number], { ok: boolean; error?: string; file?: string; count?: number }>(
  "learn_finish"
);
const learnCancel = callable<[appid: number], { ok: boolean }>("learn_cancel");
const gameStatus = callable<
  [appid: number],
  { has_profile: boolean; last_applied: { preset: string; at: string; verified: number | null; total: number } | null }
>("game_status");
interface EditorRow {
  key: string;
  label: string;
  value: any;
  options: { value: any; text: string }[];
  changed: boolean;
}
const getEditor = callable<[appid: number, preset: string], EditorRow[]>("get_editor");
const setOverride = callable<[appid: number, preset: string, key: string, value: any], { ok: boolean }>(
  "set_override"
);
const clearOverrides = callable<[appid: number, preset: string], { ok: boolean }>("clear_overrides");
const forgetDetection = callable<[appid: number], { ok: boolean }>("forget_detection");
const clearCapture = callable<[appid: number, preset: string], { ok: boolean }>("clear_capture");

// ------------------------------------------------------------ Steam (interno)

declare const SteamClient: any;
declare const appStore: any;

/** Juego objetivo: el que está en marcha o, si no, la ficha abierta en la biblioteca. */
function currentAppId(): number | null {
  const running = (Router as any)?.MainRunningApp?.appid;
  if (running) return Number(running);
  const path: string | undefined = (Router as any)?.WindowStore?.GamepadUIMainWindowInstance?.m_history?.location
    ?.pathname;
  const m = path?.match(/\/library\/app\/(\d+)/);
  return m ? Number(m[1]) : null;
}

function appName(appid: number): string {
  try {
    return appStore.GetAppOverviewByAppID(appid)?.display_name ?? `App ${appid}`;
  } catch {
    return `App ${appid}`;
  }
}

/** Lee proton y opciones de arranque actuales del juego. */
function getAppDetails(appid: number): Promise<{ compat: string; launch: string }> {
  return new Promise((resolve) => {
    let done = false;
    let reg: { unregister: () => void } | undefined;
    const finish = (v: { compat: string; launch: string }) => {
      if (done) return;
      done = true;
      setTimeout(() => reg?.unregister(), 0);
      resolve(v);
    };
    try {
      reg = SteamClient.Apps.RegisterForAppDetails(appid, (d: any) =>
        finish({ compat: d?.strCompatToolName ?? "", launch: d?.strLaunchOptions ?? "" })
      );
    } catch {
      finish({ compat: "", launch: "" });
    }
    setTimeout(() => finish({ compat: "", launch: "" }), 5000);
  });
}

const OFFICIAL_TOOL_NAMES: Record<string, string> = {
  proton_experimental: "Proton Experimental",
  proton_hotfix: "Proton Hotfix",
};
// Qué hacer cuando ni con el TDP máximo se llega al objetivo: el techo real y las dos salidas posibles
function labFailText(preset: PresetKey, w: number, target: number, fps: number, low: number): string {
  const f = Math.round(fps);
  const head = `ni con ${w} W (el máximo) llega a ${target} FPS: da ${f} (mínimos ${Math.round(low)}).`;
  return preset === "bateria"
    ? `${head} Con los gráficos más bajos, ese es el techo del juego en la Ally X: pon el objetivo en ${f} FPS o menos.`
    : `${head} Con los gráficos de «${PRESET_LABEL[preset]}» no da más: acepta unos ${f} FPS, ` +
        `o elige «Batería» (gráficos más bajos) y repite la prueba.`;
}

// "2026-12-14 17:54" → "14/12 17:54"
function shortDate(s: string): string {
  const m = /^\d{4}-(\d{2})-(\d{2}) (\d{2}:\d{2})/.exec(s);
  return m ? `${m[2]}/${m[1]} ${m[3]}` : s;
}

function toolLabel(name: string): string {
  if (!name) return "Por defecto de Steam";
  if (name.startsWith("steamlinuxruntime")) return "Nativo (Linux)";
  if (OFFICIAL_TOOL_NAMES[name]) return OFFICIAL_TOOL_NAMES[name];
  const m = name.match(/^proton_(\d+)$/);
  return m ? `Proton ${m[1]}.0` : name;
}

const TIER_LABEL: Record<string, string> = {
  platinum: "Platino",
  gold: "Oro",
  silver: "Plata",
  bronze: "Bronce",
  borked: "No funciona",
  pending: "Pendiente",
};

const small: React.CSSProperties = { fontSize: "12px", lineHeight: "16px", opacity: 0.85 };

// ------------------------------------------------------------------- UI

function Content() {
  const [appid, setAppid] = useState<number | null>(currentAppId());
  const [info, setInfo] = useState<GameInfo | null>(null);
  const [details, setDetails] = useState<{ compat: string; launch: string } | null>(null);
  const [customTools, setCustomTools] = useState<string[]>([]);
  const [launchSaved, setLaunchSaved] = useState(false);
  const [presetIdx, setPresetIdx] = useState(1);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<string | null>("cambios");
  const [userPicked, setUserPicked] = useState(false);
  const [pdc, setPdc] = useState<PdcTdp | null>(null);
  const [pdcPending, setPdcPending] = useState<TdpPending | null>(null);
  const [measured, setMeasured] = useState<PdcMeasured | null>(null);
  const [battery, setBattery] = useState<Battery | null>(null);
  const [lab, setLab] = useState<Record<string, LabResult>>({});
  const [ses, setSes] = useState<Sessions | null>(null);
  const [crashes, setCrashes] = useState<Crashes | null>(null);
  const [tab, setTabState] = useState<TabKey>(labState().running ? "medir" : lastTab);
  const setTab = (t: TabKey) => {
    lastTab = t;
    setTabState(t);
  };
  const [labSt, setLabSt] = useState<LabState>(labState());
  useEffect(() => {
    const off = onLab(setLabSt);
    return () => {
      off();
    };
  }, []);
  const [autoMode, setAutoMode] = useState<boolean | null>(null);
  const [pdcTokens, setPdcTokens] = useState<string[]>([]);
  const [tdpDraft, setTdpDraft] = useState<number | null>(null);

  const reloadPdc = async (id: number) => {
    const [t, pend, toks] = await Promise.all([pdcTdp(id), getTdpPending().catch(() => ({})), pdcLaunchTokens(id)]);
    const [m, b, l, se, cr] = await Promise.all([
      t ? pdcMeasured(id, t.min) : Promise.resolve(null),
      getBattery(id).catch(() => null),
      getLab(id).catch(() => ({})),
      getSessions(id).catch(() => null),
      getCrashes(id).catch(() => null),
    ]);
    if (currentAppId() !== id) return; // llegó tarde: ya estás en otro juego
    setPdc(t);
    setPdcPending((pend as any)?.[String(id)] ?? null);
    setPdcTokens(toks);
    setMeasured(m);
    setBattery(b);
    setLab(l as any);
    setSes(se);
    setCrashes(cr);
  };

  const reload = async (id: number, fresh = false) => {
    const [g, d, tools, saved] = await Promise.all([
      getGame(id),
      getAppDetails(id),
      listCustomTools(),
      hasLaunchOriginal(id),
    ]);
    setInfo(g);
    if (!userPicked || fresh) {
      const m = PRESETS.findIndex((k) => {
        const d = g.diffs?.[k];
        return d && d.some((r) => !r.manual) && d.every((r) => r.manual || !r.changed);
      });
      const l = g.last_applied ? PRESETS.indexOf(g.last_applied.preset as PresetKey) : -1;
      if (m >= 0) setPresetIdx(m);
      else if (l >= 0) setPresetIdx(l);
    }
    setDetails(d);
    setCustomTools(tools);
    setLaunchSaved(saved);
    reloadPdc(id);
  };

  const qamVisible = useQuickAccessVisible();
  // Respaldo: el aviso de visibilidad del menú a veces no llega (p. ej. tras reiniciarse Steam) y el panel se
  // quedaba con el juego anterior. Si cambia el juego actual, se recarga igual.
  const [switchTick, setSwitchTick] = useState(0);
  const appidRef = useRef<number | null>(null);
  appidRef.current = appid;
  useEffect(() => {
    const t = setInterval(() => {
      const id = currentAppId();
      if (id && id !== appidRef.current) setSwitchTick((x) => x + 1);
    }, 1500);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    const f = (id: number) => {
      if (id === appid) reload(id);
    };
    researchListeners.add(f);
    return () => {
      researchListeners.delete(f);
    };
  }, [appid]);
  useEffect(() => {
    if (!qamVisible && info) return;
    const id = currentAppId();
    setAppid(id);
    if (!id) return;
    if (id !== appid) {
      setInfo(null);
      setTdpDraft(null);
      setAutoMode(null);
      setUserPicked(false); // la elección de perfil era del juego anterior
      // los datos de Panel, batería y mediciones son del juego anterior: fuera hasta que lleguen los nuevos
      setPdc(null);
      setPdcPending(null);
      setMeasured(null);
      setLab({});
      setSes(null);
      setCrashes(null);
    }
    reload(id, id !== appid);
    // Escucha en directo los cambios de Steam (Proton y opciones de arranque), vengan de donde vengan
    let reg: { unregister: () => void } | undefined;
    try {
      reg = SteamClient.Apps.RegisterForAppDetails(id, (d: any) =>
        setDetails({ compat: d?.strCompatToolName ?? "", launch: d?.strLaunchOptions ?? "" })
      );
    } catch {
      /* sin suscripción: se actualiza al reabrir */
    }
    return () => reg?.unregister();
  }, [qamVisible, switchTick]);

  if (!appid) {
    return (
      <PanelSection title="Ally Advisor">
        <PanelSectionRow>
          <div style={small}>
            Abre la ficha de un juego en la biblioteca (o lánzalo) y vuelve a abrir este menú.
          </div>
        </PanelSectionRow>
      </PanelSection>
    );
  }

  if (!info || !details) {
    return (
      <PanelSection title={appName(appid)}>
        <PanelSectionRow>
          <Spinner style={{ width: "32px", margin: "auto" }} />
        </PanelSectionRow>
      </PanelSection>
    );
  }

  const p = info.profile;
  const preset: PresetKey = PRESETS[presetIdx];
  const pr = p?.presets?.[preset];
  const rec = p?.proton?.recommended ?? "";
  const recIsCustom = rec && !rec.startsWith("proton_") && !OFFICIAL_TOOL_NAMES[rec];
  const recMissing = recIsCustom && !customTools.includes(rec);
  const protonOk = p?.proton ? (p.proton.use ? details.compat === rec : details.compat === "") : true;
  const recLaunch = (pr?.launch_options ?? p?.launch_options?.recommended ?? "").trim();
  const knownLaunch = [
    p?.launch_options?.recommended ?? "",
    ...PRESETS.map((k) => p?.presets?.[k]?.launch_options ?? ""),
  ].filter((x) => x.trim());
  const launchOk = launchMerge.contains(details.launch, recLaunch);

  // Resultado del laboratorio válido para el objetivo actual de cada perfil
  const labFor = (k: PresetKey) => {
    const l = lab[k];
    return l && l.target === p?.presets?.[k]?.target_fps ? l : undefined;
  };
  // TDP recomendado: el que midió el laboratorio; si no, el del perfil (o menos si Panel vio que le sobra potencia)
  const tdpMeasuredApplies =
    !!measured?.suggest && !!pr?.tdp_w && measured.suggest < pr.tdp_w && (preset === "bateria" || preset === "equilibrado");
  // Tu TDP de Panel, medido jugando con este perfil: se respeta (solo se baja si Panel vio que sobra potencia)
  const lastK = info?.last_applied?.preset;
  const keepMine =
    !labFor(preset)?.best && !!pdc?.own && !pdc.auto && measured?.pl1 === pdc.watts && (!lastK || lastK === preset);
  const recTdp: number | null =
    labFor(preset)?.best ??
    (keepMine ? measured!.suggest ?? pdc!.watts : pr?.tdp_w ? (tdpMeasuredApplies ? measured!.suggest! : pr.tdp_w) : null);
  // Autonomía: consumo total con batería por perfil (medido si se jugó sin enchufar ≥5 min; si no, estimado)
  const tdpFor = (k: PresetKey): number | null => {
    const lb = labFor(k)?.best;
    if (lb) return lb;
    const t = p?.presets?.[k]?.tdp_w;
    if (!t) return null;
    return measured?.suggest && measured.suggest < t && (k === "bateria" || k === "equilibrado") ? measured.suggest : t;
  };
  const apuUse = (k: PresetKey): number | null => {
    const t = tdpFor(k);
    if (t == null) return null;
    const cap = Math.min(t, pdc?.max ?? 25); // con batería Panel no deja pasar de su máximo
    return measured?.suggest ? Math.min(cap, measured.watts) : cap; // si al juego le sobra potencia, gasta lo medido
  };
  const baseW = (() => {
    for (const k of PRESETS) {
      const m = battery?.measured?.[k];
      const a = apuUse(k);
      if (m && m.min >= 5 && a != null) return Math.max(3, Math.min(12, m.w - a));
    }
    return BASE_W;
  })();
  const drawFor = (k: PresetKey): { w: number; measured: boolean } | null => {
    const m = battery?.measured?.[k];
    if (m && m.min >= 5) return { w: m.w, measured: true };
    const sp = ses?.presets?.[k];
    const a = sp && sp.min >= 5 ? sp.w : apuUse(k); // vatios reales del APU en tus partidas
    return a == null ? null : { w: Math.round((baseW + a) * 10) / 10, measured: false };
  };
  const hoursFor = (k: PresetKey) => {
    const d = drawFor(k);
    return d && battery?.full_wh ? battery.full_wh / d.w : null;
  };
  const useAuto = !pdc?.native && (autoMode ?? !!pdc?.auto);
  const recFps = pr?.target_fps ?? null;
  const tdpOk =
    !pdc ||
    !recTdp ||
    (pdcPending
      ? pdcPending.watts === recTdp && (useAuto ? pdcPending.fps === recFps : !pdcPending.fps)
      : pdc.own && (useAuto ? pdc.auto && pdc.targetFps === recFps : !pdc.auto && pdc.watts === recTdp));
  const tdpTodo = !!pdc && pdc.writable && !!recTdp && !tdpOk && (!useAuto || !!recFps);

  const applied = info.last_applied?.preset as PresetKey | undefined;
  const curW = pdcPending?.watts ?? (pdc?.own ? pdc.watts : null);

  // ===== Objetivo del juego → respuesta única (¿se puede?, ¿con qué?) =====
  const goal = (info.last_applied as any)?.goal as { fps: number | null; hours: number | null } | undefined;
  const goalK = applied ?? (info.can_apply_graphics ? undefined : preset); // sin archivo: el perfil elegido
  const G = goal?.fps ?? (goalK ? p?.presets?.[goalK]?.target_fps : null) ?? null;
  const goalH = goal?.hours ?? null;
  // Sin archivo de ajustes no se cambian los gráficos: solo cuentan los del perfil actual (TDP + límite)
  const gfx = !!info.can_apply_graphics;
  const QUALITY_ORDER: PresetKey[] = gfx ? ["calidad", "equilibrado", "rendimiento", "bateria"] : [applied ?? preset];
  const hasK = (k: PresetKey) => !!p?.presets?.[k] && (!gfx || !!p.presets[k]!.files?.length);
  const gName = (k: PresetKey) => (gfx ? `gráficos de «${PRESET_LABEL[k]}»` : "tus gráficos de ahora");
  // ¿llega el perfil k a G FPS? con los pasos del laboratorio (FPS a cada TDP) y las partidas
  const canDo = (k: PresetKey): { yes: boolean; w?: number; fps?: number; src: string } | null => {
    if (!G || !hasK(k)) return null;
    const L = lab[k];
    if (L?.steps?.length) {
      const good = L.steps.filter((st) => st.fps >= G * 0.97 && st.low >= G * 0.85).map((st) => st.watts);
      if (good.length) return { yes: true, w: Math.min(...good), src: "laboratorio" };
      const top = L.steps.reduce((a, b) => (b.watts > a.watts ? b : a));
      if (top.watts >= (pdc?.max ?? 25) - 1) return { yes: false, fps: top.fps, src: "laboratorio" };
    }
    const S = ses?.presets?.[k] ?? (gfx ? undefined : (ses?.presets as any)?.sin_perfil);
    const capT = p!.presets![k]!.target_fps ?? 999; // el perfil tenía su propio límite de FPS
    if (S && S.min >= 5) {
      if (S.fps >= G * 0.95 && S.low >= G * 0.8) {
        // el APU suele gastar algo más que el TDP fijado: si cuadra con el TDP del perfil, ese es el TDP
        const t = p!.presets![k]!.tdp_w;
        const w = t && S.w <= t + 3 ? t : Math.ceil(S.w);
        return { yes: true, w, src: `${S.min} min jugados` };
      }
      if (S.fps < G * 0.9 && capT >= G && S.w >= (pdc?.max ?? 25) - 2)
        return { yes: false, fps: S.fps, src: `${S.min} min jugados` };
    }
    return null;
  };
  const hoursAt = (w: number) => (battery?.full_wh ? battery.full_wh / (baseW + w) : null);
  const onBattery = info.situation?.situation === "bateria" || !!goalH;
  const goalAnswer = (() => {
    if (!G) return null;
    const res = QUALITY_ORDER.map((k) => ({ k, r: canDo(k) })).filter((x) => hasK(x.k));
    const yes = res.filter((x) => x.r?.yes) as { k: PresetKey; r: { yes: true; w: number; src: string } }[];
    const no = res.filter((x) => x.r && !x.r.yes);
    const unknown = res.filter((x) => !x.r);
    if (yes.length) {
      // enchufada: la mejor imagen que llega; con batería/horas: la que menos gasta (y cabe en las horas)
      const byW = [...yes].sort((a, b) => a.r.w - b.r.w);
      let pick = onBattery ? byW[0] : yes[0];
      if (goalH) {
        const fit = yes.find((y) => (hoursAt(y.r.w) ?? 0) >= goalH - 0.1); // 6 min de margen: el redondeo
        pick = fit ?? byW[0];
      }
      const alt = onBattery ? yes[0] : byW[0];
      const better = onBattery ? undefined : unknown.find((u) => QUALITY_ORDER.indexOf(u.k) < QUALITY_ORDER.indexOf(pick.k));
      return { kind: "yes" as const, pick, alt: alt.k !== pick.k ? alt : null, better: better?.k };
    }
    if (unknown.length) {
      // probar primero el más ligero que no se ha medido (más opciones de llegar)
      // primero el que ya tienes aplicado; si no, el más ligero sin medir (más opciones de llegar)
      const mine = unknown.find((u) => u.k === applied);
      const tryK = mine ?? [...unknown].reverse()[0];
      return { kind: "unknown" as const, tryK: tryK.k, no, mine: !!mine };
    }
    const best = no.reduce((a, b) => ((b.r as any).fps > (a.r as any).fps ? b : a));
    return { kind: "no" as const, best: best.k, maxFps: (best.r as any).fps as number };
  })();
  const doGoal = async (fps: number | null, hours: number | null) => {
    await setGoal(appid, fps, hours);
    await reload(appid);
  };
  const doApplyGoal = async (k: PresetKey, w: number | null) => {
    if (G) await setTarget(appid, k, G);
    await doApplyPreset(k, w);
  };
  const goalPick = !!p?.presets;
  // Autonomía por perfil: batería + consumo medido/estimado (no necesita Panel)
  const autonUi = () => (battery?.full_wh && PRESETS.some((k) => drawFor(k)) && (
                <div className="aa-auton">
                  <div className="aa-sub">Autonomía · carga completa ({Math.round(battery.full_wh)} Wh)</div>
                  {PRESETS.map((k) => {
                    const d = drawFor(k);
                    return d ? (
                      <div key={k} className={"aa-auton-r" + (k === preset ? " aa-sel" : "")}>
                        <span>{PRESET_LABEL[k]}</span>
                        <span>{String(d.w).replace(".", ",")} W{d.measured ? " · medido" : ""}</span>
                        <span>{fmtHours(battery.full_wh! / d.w)}</span>
                      </div>
                    ) : null;
                  })}
                  {pdc && PRESETS.some((k) => (tdpFor(k) ?? 0) > pdc.max) && (
                    <div className="aa-note">Con batería no pasa de {pdc.max} W: los perfiles que piden más gastan lo mismo.</div>
                  )}
                </div>
              ));
  const goalUi = () => goalPick ? (
    <div className="aa-card aa-pane">
      <div className="aa-sub">¿Qué quieres?</div>
      <Focusable className="aa-goal" flow-children="row">
        <span className="aa-goal-k">FPS</span>
        {TARGET_CHOICES.map((f) => (
          <Focusable key={f} className={"aa-chip" + (G === f ? " aa-chip-on" : "")}
            onActivate={() => doGoal(f, goalH)} onClick={() => doGoal(f, goalH)}>
            {f}
          </Focusable>
        ))}
      </Focusable>
      {battery?.full_wh && (
        <Focusable className="aa-goal" flow-children="row">
          <span className="aa-goal-k">Con batería</span>
          {[null, 2, 3, 4].map((h) => (
            <Focusable key={String(h)} className={"aa-chip" + (goalH === h ? " aa-chip-on" : "")}
              onActivate={() => doGoal(G, h)} onClick={() => doGoal(G, h)}>
              {h ? `${h} h` : "Da igual"}
            </Focusable>
          ))}
        </Focusable>
      )}
      <div className="aa-sub">¿Se puede?</div>
      {!G ? (
        <div className="aa-note aa-pad">Elige cuántos FPS quieres.</div>
      ) : goalAnswer?.kind === "yes" ? (() => {
        const { pick, alt, better } = goalAnswer;
        const h = hoursAt(pick.r.w);
        const isOn = (gfx ? applied === pick.k && matching === pick.k : true) && (!pdc || curW === pick.r.w) && p?.presets?.[pick.k]?.target_fps === G && (!capOk || (info as any).fps_cap?.value === G);
        return (
          <>
            <div className="aa-note aa-pad">
              <b>Sí.</b> {G} FPS con {gName(pick.k)} a {pick.r.w} W
              {h ? ` (≈ ${fmtHours(h)} de batería)` : ""}. Medido: {pick.r.src}.
              {goalH && h != null && h < goalH - 0.1 ? ` No llega a ${goalH} h: es lo que menos gasta de lo medido.` : ""}
            </div>
            {capOk && (
              <div className="aa-note aa-pad aa-dim">
                {(info as any).fps_cap?.value === G
                  ? `Limitado a ${G} FPS mientras juegas: fotogramas más regulares y menos consumo.`
                  : `Al aplicar, también limito a ${G} FPS mientras juegas (fotogramas más regulares y menos consumo).`}
              </div>
            )}
            {isOn ? (
              <div className="aa-done"><FaCheckCircle size={16} /><span>Ya lo tienes aplicado</span></div>
            ) : (
              <DialogButton className="aa-primary" disabled={busy} onClick={() => doApplyGoal(pick.k, pick.r.w)}>
                {gfx ? `Aplicar «${PRESET_LABEL[pick.k]}» a ${pick.r.w} W` : `Aplicar ${pick.r.w} W y límite de ${G} FPS`}
              </DialogButton>
            )}
            {alt && (
              <DialogButton className="aa-secondary" disabled={busy} onClick={() => doApplyGoal(alt.k, alt.r.w)}>
                {onBattery ? "Mejor imagen" : "Menos consumo"}: «{PRESET_LABEL[alt.k]}» a {alt.r.w} W
              </DialogButton>
            )}
            {better && (
              <DialogButton className="aa-secondary" disabled={busy} onClick={() => doApplyGoal(better, pdc?.max ?? null)}>
                ¿Mejor imagen? Probar «{PRESET_LABEL[better]}» a {G} FPS (sin medir)
              </DialogButton>
            )}
          </>
        );
      })() : goalAnswer?.kind === "unknown" ? (
        <>
          <div className="aa-note aa-pad">
            <b>Aún no lo sé.</b>{" "}
            {goalAnswer.no.length
              ? `${goalAnswer.no.map((x) => `«${PRESET_LABEL[x.k]}» no llega (da ${Math.round((x.r as any).fps)})`).join("; ")}. `
              : ""}
            {!gfx
              ? "Juega 5 min o, con el juego abierto, busca el TDP mínimo en Medir: te diré cuántos W necesita."
              : goalAnswer.mine
              ? `Mide «${PRESET_LABEL[goalAnswer.tryK]}», el que tienes: juega 5 min, o abre el juego y busca el TDP mínimo en Medir.`
              : `Prueba con gráficos de «${PRESET_LABEL[goalAnswer.tryK]}» y mide: juega 5 min o busca el TDP mínimo en Medir.`}
          </div>
          {goalAnswer.mine || !gfx ? (
            p?.presets?.[goalAnswer.tryK]?.target_fps !== G || (capOk && (info as any).fps_cap?.value !== G) ? (
              <DialogButton className="aa-primary" disabled={busy} onClick={() => doApplyGoal(goalAnswer.tryK, null)}>
                {gfx ? `Poner «${PRESET_LABEL[goalAnswer.tryK]}» a ${G} FPS para medirlo` : `Poner objetivo de ${G} FPS para medirlo`}
              </DialogButton>
            ) : (
              <DialogButton className="aa-secondary" onClick={() => setTab("medir")}>
                Ir a Medir
              </DialogButton>
            )
          ) : (
            <DialogButton className="aa-primary" disabled={busy}
              onClick={() => doApplyGoal(goalAnswer.tryK, pdc?.max ?? null)}>
              Probar «{PRESET_LABEL[goalAnswer.tryK]}» a {G} FPS
            </DialogButton>
          )}
        </>
      ) : goalAnswer?.kind === "no" ? (() => {
        const lower = TARGET_CHOICES.filter((x) => x <= goalAnswer.maxFps).pop();
        return (
          <>
            <div className="aa-note aa-pad">
              <b>No.</b> {gfx ? "Con todos los gráficos probados, lo" : "Lo"} máximo medido es {Math.round(goalAnswer.maxFps)} FPS
              ({gfx ? `«${PRESET_LABEL[goalAnswer.best]}» ` : ""}al TDP máximo).{gfx ? "" : " Baja los gráficos en el menú del juego o elige menos FPS."}
            </div>
            {lower && (
              <DialogButton className="aa-secondary" disabled={busy} onClick={() => doGoal(lower, goalH)}>
                Quedarme con {lower} FPS
              </DialogButton>
            )}
          </>
        );
      })() : null}
    </div>
  ) : null;

  // Aplica gráficos (si el juego está cerrado) y TDP de un perfil en un paso
  // Límite de FPS del juego = su objetivo (null lo quita)
  const capOk = !!(info as any)?.fps_cap?.available;
  const doFpsCap = async (fps: number | null) => {
    if (!capOk) return;
    // Con Auto-TDP de Panel, nunca limitar por debajo de su objetivo: Panel subiría los vatios sin necesidad
    const pt = pdc?.own && pdc.auto ? pdc.targetFps : null;
    await setFpsCap(appid, fps != null && pt && fps < pt ? pt : fps);
  };
  const doApplyPreset = async (k: PresetKey, w: number | null) => {
    setBusy(true);
    try {
      setUserPicked(true);
      setPresetIdx(PRESETS.indexOf(k));
      if (info.can_apply_graphics && (k !== applied || matching !== k)) {
        if (info.running) {
          toaster.toast({ title: "Ally Advisor", body: `Cierra el juego para cambiar los gráficos a «${PRESET_LABEL[k]}»; el TDP lo aplico ya.` });
        } else if (info.can_apply_graphics) {
          const r = await applyGraphics(appid, k);
          if (!r.ok) toaster.toast({ title: "Ally Advisor", body: r.error ?? "No se pudieron aplicar los gráficos" });
        }
      }
      if (w) await doSaveTdp(w, null, true);
      await doFpsCap(G ?? p?.presets?.[k]?.target_fps ?? null);
      toaster.toast({
        title: "Ally Advisor",
        body:
          `«${PRESET_LABEL[k]}»${w && pdc ? ` a ${w} W` : ""} aplicado a ${appName(appid)}.` +
          (w && !pdc ? ` Pon ${w} W en tu herramienta de energía (sin Panel de Control no cambio los vatios).` : ""),
      });
    } finally {
      setBusy(false);
      await reload(appid);
    }
  };

  // ----- acciones

  const doProton = async () => {
    if (!p?.proton) return;
    const target = p.proton.use ? rec : "";
    SteamClient.Apps.SpecifyCompatTool(appid, target);
    toaster.toast({ title: "Ally Advisor", body: `Compatibilidad: ${toolLabel(target)}` });
    await reload(appid);
  };

  const doLaunch = async () => {
    const m = launchMerge.merge(details.launch, recLaunch, knownLaunch, pdcTokens);
    await saveLaunchOriginal(appid, details.launch);
    SteamClient.Apps.SetAppLaunchOptions(appid, m.value);
    toaster.toast({
      title: "Ally Advisor",
      body:
        "Opciones de arranque aplicadas" +
        (m.kept.length ? ` · se conservan ${m.kept.length} tuyas o de otros plugins` : "") +
        (m.conflicts.length ? ` · ${m.conflicts.join(", ")} ya tenía otro valor: no se toca` : ""),
    });
    await reload(appid);
  };

  const doRestoreLaunch = async () => {
    const orig = await popLaunchOriginal(appid);
    if (orig === null) return;
    SteamClient.Apps.SetAppLaunchOptions(appid, launchMerge.restore(details.launch, orig, knownLaunch, pdcTokens));
    toaster.toast({ title: "Ally Advisor", body: "Opciones de arranque originales restauradas" });
    await reload(appid);
  };

  const doGraphics = async (): Promise<boolean> => {
    const r = await applyGraphics(appid, preset);
    toaster.toast({
      title: "Ally Advisor",
      body: r.ok ? `Ajustes «${PRESET_LABEL[preset]}» aplicados (${r.files} archivo/s)` : r.error ?? "Error",
    });
    return r.ok;
  };

  const doAll = () =>
    showModal(
      <ConfirmModal
        strTitle={`Optimizar ${appName(appid)}`}
        strDescription={
          `Se aplicará el perfil «${PRESET_LABEL[preset]}»: ` +
          [
            !protonOk && p?.proton && `compatibilidad → ${toolLabel(p.proton.use ? rec : "")}`,
            !launchOk && "opciones de arranque",
            info.can_apply_graphics && "ajustes gráficos del juego",
            tdpTodo &&
              `TDP → ${useAuto ? `Auto-TDP ${recFps} FPS` : `${recTdp} W`}${pdc?.native ? " mientras juegas" : " en Panel de Control"}` +
                (pdc!.running ? "" : " (al abrir el juego)"),
            capTodo && `límite de ${recFps} FPS mientras juegas`,
          ]
            .filter(Boolean)
            .join(", ") +
          ". Se guarda una copia de lo que tienes ahora para poder volver atrás."
        }
        strOKButtonText="Optimizar"
        strCancelButtonText="Cancelar"
        onOK={async () => {
          setBusy(true);
          try {
            if (!protonOk && !recMissing) await doProton();
            if (!launchOk) await doLaunch();
            if (info.can_apply_graphics) await doGraphics();
            if (tdpTodo) await doSaveTdp(recTdp!, useAuto ? recFps : null, true);
            await doFpsCap(recFps ?? null);
          } finally {
            setBusy(false);
            await reload(appid);
          }
        }}
      />
    );

  const doCapture = () => {
    const run = async () => {
      const r = await capturePreset(appid, preset);
      toaster.toast({
        title: "Ally Advisor",
        body: r.ok ? `Guardados ${r.count} ajustes como «${PRESET_LABEL[preset]}»` : r.error ?? "Error",
      });
      await reload(appid);
    };
    showModal(
      <ConfirmModal
        strTitle={`Guardar como «${PRESET_LABEL[preset]}»`}
        strDescription={
          (pr?.captured_at ? `Sustituirá los ajustes que guardaste el ${pr.captured_at}. ` : "") +
          "Se leerán los ajustes gráficos que tiene ahora el juego y, desde entonces, «Optimizar» los aplicará tal cual en este perfil."
        }
        strOKButtonText="Guardar"
        strCancelButtonText="Cancelar"
        onOK={run}
      />
    );
  };

  const doClearCapture = async () => {
    await clearCapture(appid, preset);
    toaster.toast({ title: "Ally Advisor", body: `Borrados tus ajustes de «${PRESET_LABEL[preset]}»` });
    await reload(appid);
  };

  const doRescan = async () => {
    setBusy(true);
    await forgetDetection(appid);
    await reload(appid);
    setBusy(false);
  };

  const doLearnStart = async () => {
    const r = await learnStart(appid);
    if (!r.ok) toaster.toast({ title: "Ally Advisor", body: r.error ?? "Error" });
    await reload(appid);
  };
  const doLearnFinish = async () => {
    setBusy(true);
    const r = await learnFinish(appid);
    setBusy(false);
    toaster.toast({
      title: "Ally Advisor",
      body: r.ok ? `Encontrados ${r.count} ajustes gráficos` : r.error ?? "Error",
    });
    await reload(appid);
  };
  const doLearnCancel = async () => {
    await learnCancel(appid);
    await reload(appid);
  };

  const doRestoreGraphics = async () => {
    const r = await restoreBackup(appid, "");
    if (r.ok) await doFpsCap(null); // el límite de FPS también lo pusimos nosotros
    toaster.toast({ title: "Ally Advisor", body: r.ok ? "Ajustes originales restaurados" : r.error ?? "Error" });
    await reload(appid);
  };

  const doSaveTdp = async (w: number, fps: number | null = null, quiet = false) => {
    if (!pdc) return;
    const what = fps ? `Auto-TDP a ${fps} FPS` : `${w} W`;
    if (pdc.running || pdc.native) {
      const ok = fps ? await pdcWriteAuto(pdc.key, fps, w) : await pdcWriteTdp(pdc.key, w);
      if (ok) await setTdpPending(appid, null, null);
      if (!quiet || !ok)
        toaster.toast({
          title: "Ally Advisor",
          body: pdc.native
            ? ok ? `${what} para ${appName(appid)}: lo aplico mientras juegas y lo devuelvo al cerrar` : "No se pudo guardar el TDP"
            : ok ? `${what} guardado en Panel de Control para ${appName(appid)}` : "Panel de Control no ha aceptado el cambio",
        });
    } else {
      await setTdpPending(appid, pdc.key, w, fps);
      if (!quiet)
        toaster.toast({
          title: "Ally Advisor",
          body: `${what}: se guardará en Panel de Control en cuanto abras ${appName(appid)}`,
        });
    }
    setTdpDraft(null);
    await reloadPdc(appid);
  };
  const doLab = () => {
    if (!pdc || !pdc.running || labState().running) return;
    const target = recFps ?? 60;
    const start = Math.min(pdc.max, Math.max(pdc.watts, recTdp ?? 0));
    const restore = { watts: pdc.watts, auto: pdc.auto, fps: pdc.targetFps };
    const presetNow = preset;
    const modal = showModal(
      <ConfirmModal
        strTitle="Buscar el TDP mínimo"
        strDescription={
          `Bajaré el TDP de ${start} W a ${pdc.min} W poco a poco y mediré los FPS en cada paso (unos 20 s por paso, ` +
          `máximo ${Math.ceil(((start - pdc.min) / 2 + 1) * 18 / 60)} min). Objetivo: ${target} FPS. ` +
          "Tendrás 15 s para volver al juego y quitar la pausa; después juega con normalidad en una zona típica. Al terminar dejo el TDP como estaba y te digo el resultado."
        }
        strOKButtonText="Empezar"
        strCancelButtonText="Cancelar"
        onOK={() => {
          // Cerrar ya y volver al juego; la búsqueda sigue sola (si se esperase aquí, la ventana quedaría abierta minutos)
          modal.Close();
          Navigation.CloseSideMenus();
          try {
            (Router as any).NavigateToRunningApp?.(true);
          } catch {}
          void (async () => {
          toaster.toast({
            title: "Laboratorio",
            body: `Vuelve a ${appName(appid)}, quita la pausa y juega con normalidad: empiezo a medir en 15 s.`,
            duration: 8000,
          } as any);
          await setLabActive(appid, true).catch(() => {});
          const r = await runTdpSearch({
            delay: 15,
            appid,
            key: pdc.key,
            target,
            start,
            min: pdc.min,
            restore,
            native: !!pdc.native,
            onRestoreLater: (x) => setTdpPending(appid, pdc.key, x.watts, x.auto ? x.fps : null),
          });
          await setLabActive(appid, false).catch(() => {});
          if (r.steps.length) await saveLab(appid, presetNow, r);
          toaster.toast({
            title: "Laboratorio",
            body: r.best
              ? `${appName(appid)}: ${target} FPS se mantienen hasta ${r.best} W. Ábreme para guardarlo.`
              : r.aborted
              ? `${appName(appid)}: prueba interrumpida (${r.aborted}).`
              : `${appName(appid)}: ${labFailText(presetNow, start, target, r.steps[0]?.fps ?? 0, r.steps[0]?.low ?? 0)}`,
            duration: 10000,
          } as any);
          await reloadPdc(appid);
          })();
        }}
      />
    );
  };

  const doCancelTdp = async () => {
    await setTdpPending(appid, null, null);
    setTdpDraft(null);
    await reloadPdc(appid);
  };

  // ----- render

  const tier = info.protondb?.tier;
  const loc = info.known_locations;
  const binary = !info.capture_info && !!loc?.files.length && loc.files.every((f) => f.format === "binario");
  const pending = !info.capture_info && !binary && !!loc?.expected.length;
  const gfxChip: [string, Tone] = info.capture_info
    ? ["Ajustes detectados", "ok"]
    : binary
    ? ["Ajustes no editables", "warn"]
    : pending
    ? ["Juega una vez", "info"]
    : ["Ajustes sin localizar", "muted"];

  const diff = (pr && !pr.captured_at && info.diffs?.[preset]) || [];
  const last = info.last_applied;
  const nChanged = diff.filter((r) => r.changed).length;
  const nAuto = diff.filter((r) => !r.manual).length;
  // Perfil que el juego ya tiene aplicado (todos sus ajustes coinciden)
  const matching = PRESETS.find((k) => {
    const d = info.diffs?.[k];
    return d && d.some((r) => !r.manual) && d.every((r) => r.manual || !r.changed);
  });
  const capTodo = capOk && recFps != null && (info as any).fps_cap?.value !== recFps;
  const optimized = !!pr && !pr.captured_at && nAuto > 0 && nChanged === 0 && protonOk && launchOk && !tdpTodo && !capTodo;
  const drifted = !!last && last.preset === preset && nChanged > 0 && nAuto > 0;

  const statusOld = info.running
    ? "Cierra el juego para aplicar"
    : last?.preset
    ? `Aplicado «${PRESET_LABEL[last.preset as PresetKey] ?? last.preset}» el ${last.at}` +
      (last.verified != null ? ` · verificado ${last.verified}/${last.total}` : " · se verificará al jugar")
    : info.backups.length
    ? "Hay una copia de tus ajustes anteriores"
    : "Se guarda una copia antes de cambiar nada";

  const changesCount = !protonOk || !launchOk || info.can_apply_graphics || tdpTodo;
  const status = info.running
    ? "Cierra el juego para aplicar"
    : optimized
    ? `El juego ya tiene «${PRESET_LABEL[preset]}»` +
      (last?.preset === preset && last.verified != null ? ` · verificado ${last.verified}/${last.total}` : "")
    : drifted
    ? `El juego cambió ${nChanged} ajuste${nChanged > 1 ? "s" : ""} desde que lo aplicaste`
    : nChanged
    ? `${nChanged > 1 ? `Se cambiarán ${nChanged} ajustes` : "Se cambiará 1 ajuste"} · con copia de seguridad`
    : statusOld;

  const crashed = !!crashes?.last?.reasons?.length;
  const toolOk = (t: string) => !t || t.startsWith("proton_") || !!OFFICIAL_TOOL_NAMES[t] || customTools.includes(t);
  const newestGE = [...customTools].filter((t) => /^GE-Proton/i.test(t)).sort().reverse()[0];
  const tryTools = Array.from(
    new Set(
      [
        crashes?.works?.tool,
        p?.proton?.use ? rec : undefined,
        ...(p?.proton?.alternatives ?? []),
        "proton_experimental",
        newestGE,
      ].filter((t): t is string => t != null && t !== "")
    )
  ).filter((t) => t !== details.compat && toolOk(t) && !crashes?.bad_tools?.[t]);
  const doResearch = async () => {
    const r = await researchGame(appid, appName(appid));
    if (!r.ok) {
      toaster.toast({ title: "Ally Advisor", body: r.error ?? "No se pudo empezar" });
      return;
    }
    toaster.toast({ title: "Ally Advisor", body: `Investigando ${appName(appid)} (${r.keys} ajustes)… te aviso al terminar.` });
    await reload(appid);
  };
  const doTryTool = async (t: string) => {
    SteamClient.Apps.SpecifyCompatTool(appid, t);
    toaster.toast({
      title: "Ally Advisor",
      body: `${appName(appid)}: ahora con ${toolLabel(t)}. Si aguanta 10 min sin cerrarse, lo recordaré como la buena.`,
    });
    await reload(appid);
  };
  const tabMarks: Partial<Record<TabKey, boolean>> = {
    perfil: !!pr && !!info.can_apply_graphics && matching !== preset,
    energia: !!tdpTodo,
    medir: (labSt.running && labSt.appid === appid) || !!ses?.regress,
    juego: crashed || !!((p?.proton && !protonOk && !recMissing) || (recLaunch && !launchOk)),
  };

  return (
    <div className="aa-root">
      <style>{CSS}</style>

      <div className="aa-head">
        <div className="aa-title">{appName(appid)}</div>
        <div className="aa-chips">
          <Chip tone="muted">{toolLabel(details.compat)}</Chip>
          {tier && <Chip tone="gold">ProtonDB {TIER_LABEL[tier] ?? tier}</Chip>}
          {matching ? (
            <Chip tone="ok">Optimizado · {PRESET_LABEL[matching]}</Chip>
          ) : (
            <Chip tone={gfxChip[1]}>{gfxChip[0]}</Chip>
          )}
          {pr?.engine_auto && !pr.captured_at && (
            <Chip tone="info">{pr.engine_auto === "Automático" ? "Perfil automático" : pr.engine_auto}</Chip>
          )}
        </div>
      </div>

      <Tabs tab={tab} setTab={setTab} marks={tabMarks} />

      {tab === "perfil" && goalUi()}

      {tab === "perfil" && (<>
      {p?.presets || info.can_apply_graphics ? (
        <div className="aa-card">
          {goalPick && <div className="aa-sub aa-sub-in">O elige a mano</div>}
          <Focusable className="aa-presets" flow-children="column">
            {[0, 2].map((start) => (
            <Focusable key={start} className="aa-preset-row" flow-children="row">
            {PRESETS.slice(start, start + 2).map((k, j) => {
              const i = start + j;
              const Icon = PRESET_ICON[k];
              return (
                <Focusable
                  key={k}
                  className={"aa-tile" + (i === presetIdx ? " aa-on" : "")}
                  onActivate={() => {
                    setUserPicked(true);
                    setPresetIdx(i);
                  }}
                  onClick={() => {
                    setUserPicked(true);
                    setPresetIdx(i);
                  }}
                >
                  {matching === k && <FaCheckCircle size={11} className="aa-tile-ok" />}
                  <Icon size={18} />
                  <span>{PRESET_LABEL[k]}</span>
                </Focusable>
              );
            })}
            </Focusable>
            ))}
          </Focusable>
          {pr ? (
            <>
              <div className="aa-stats">
                <Stat k="Resolución" v={shortRes(pr.resolution)} />
                <Stat k="FPS" v={pr.target_fps ? String(pr.target_fps) : "—"} />
                <Stat k="Escalado" v={pr.upscaling ? pr.upscaling.replace(/^AMD\s+/, "") : "—"} />
              </div>
              {hoursFor(preset) != null && (
                <div className="aa-batt">
                  <FaBatteryHalf size={14} />
                  <span>
                    <b>≈ {fmtHours(hoursFor(preset)!)}</b> de batería
                    {battery?.status === "Discharging" && battery.now_wh && drawFor(preset)
                      ? ` · ${fmtHours(battery.now_wh / drawFor(preset)!.w)} con lo que queda`
                      : ""}
                  </span>
                  <span className="aa-batt-src">{drawFor(preset)!.measured ? "medido" : "estimado"}</span>
                </div>
              )}
              {(pr.summary || pr.captured_at) && (
                <div className="aa-note">
                  {pr.captured_at
                    ? `Tus ${pr.captured_count} ajustes guardados el ${pr.captured_at}.`
                    : pr.summary}
                </div>
              )}
            </>
          ) : (
            <div className="aa-note">
              Aún no hay recomendación para «{PRESET_LABEL[preset]}».
              {info.can_capture && " Pon los gráficos a tu gusto en el juego y guárdalos aquí."}
            </div>
          )}
          {!info.can_apply_graphics && (binary || pending) && (
            <Notice tone={binary ? "warn" : "info"}>
              {binary
                ? "Ajustes en formato binario: el juego no deja cambiarlos desde fuera. Pon a mano lo de «Hazlo tú en el juego»."
                : "Juega una vez: al cerrar el juego detectaré sus ajustes y «Optimizar» también cambiará los gráficos."}
            </Notice>
          )}
          {optimized ? (
            <div className="aa-done">
              <FaCheckCircle size={18} />
              <span>Optimizado · {PRESET_LABEL[preset]}</span>
            </div>
          ) : (
            <DialogButton
              className="aa-primary"
              disabled={busy || info.running || !changesCount}
              onClick={doAll}
            >
              {busy ? "Aplicando…" : drifted ? `Volver a aplicar · ${PRESET_LABEL[preset]}` : `Optimizar · ${PRESET_LABEL[preset]}`}
            </DialogButton>
          )}
          <div className={"aa-status" + (drifted ? " aa-warn-t" : "")}>{status}</div>
        </div>
      ) : (
        <div className="aa-card">
          <Notice tone={binary ? "warn" : "info"}>
            {binary
              ? "Este juego guarda sus ajustes en formato binario: no se pueden cambiar desde fuera."
              : pending
              ? "Juega una vez: al cerrar el juego detectaré sus ajustes y prepararé los perfiles automáticamente."
              : "Aún no hay perfil para este juego. Lo detectaré cuando cambies algún ajuste gráfico."}
          </Notice>
        </div>
      )}

      {diff.length > 0 && (
        <Section
          id="cambios"
          title="Qué cambia"
          hint={nChanged ? `${nChanged} de ${nAuto} por cambiar` : "Todo optimizado"}
          open={open}
          setOpen={setOpen}
        >
          <div className="aa-diff-head">
            <span />
            <span>Ahora</span>
            <span>{PRESET_LABEL[preset]}</span>
          </div>
          {diff.map((r) => (
            <div
              key={r.label}
              className={"aa-diff" + (r.manual ? " aa-man" : r.changed ? " aa-chg" : " aa-ok")}
            >
              <span className="aa-diff-k">
                {r.manual ? (
                  <FaHandPaper size={11} className="aa-ico" />
                ) : r.changed ? (
                  <span className="aa-ico aa-ico-bad" />
                ) : (
                  <FaCheck size={11} className="aa-ico" />
                )}
                {r.label}
              </span>
              <span className="aa-diff-now">{r.manual ? "ponlo tú" : r.now}</span>
              <span className="aa-diff-new">{r.new}</span>
            </div>
          ))}
          <div className="aa-legend">
            <span><FaCheck size={10} className="aa-l-ok" /> Optimizado</span>
            <span><span className="aa-ico-bad aa-l-dot" /> Se cambiará</span>
            {diff.some((r) => r.manual) && (
              <span><FaHandPaper size={10} className="aa-l-man" /> En el juego</span>
            )}
          </div>
        </Section>
      )}

      {info.can_apply_graphics && pr && !pr.captured_at && (
        <Section
          id="editor"
          title="Editar ajustes"
          hint={pr.overridden ? `${pr.overridden} cambiados por ti` : PRESET_LABEL[preset]}
          open={open}
          setOpen={setOpen}
        >
          <Editor appid={appid} preset={preset} onChange={() => reload(appid)} />
        </Section>
      )}
      </>)}

      {tab === "energia" && (
        <div className="aa-card aa-pane">
          {pdc ? (
            <>
              <Row
                k={pdc.native ? "TDP (Ally Advisor)" : "Panel de Control"}
                v={
                  pdc.auto
                    ? `Auto-TDP${pdc.targetFps ? ` · ${pdc.targetFps} FPS` : ""}`
                    : `${pdc.watts} W${pdc.own ? "" : pdc.native ? " (el del sistema)" : " (sigue el global)"}`
                }
              />
              {recTdp != null && (
                <Row
                  k={`Perfil «${PRESET_LABEL[preset]}»`}
                  v={useAuto && recFps ? `${recFps} FPS` : `${recTdp} W${keepMine && !measured?.suggest ? " (el tuyo)" : tdpMeasuredApplies || keepMine ? " (medido)" : ""}`}
                />
              )}
              {measured && (
                <Row k="Medido" v={`${String(measured.watts).replace(".", ",")} de ${measured.pl1} W · GPU ${measured.gpu}\u00a0%`} />
              )}
              {autonUi()}
              {measured?.suggest != null && (
                <div className="aa-note aa-pad">
                  En {measured.minutes} min a {measured.pl1} W solo gastó {String(measured.watts).replace(".", ",")} W y la
                  GPU apenas trabajó: con {measured.suggest} W debería ir igual y gastar menos batería.
                </div>
              )}
              {tdpOk && recTdp != null && (
                <div className="aa-done aa-done-s">
                  <FaCheckCircle size={14} />
                  <span>
                    {pdcPending ? "Pendiente: " : "Coincide con "}«{PRESET_LABEL[preset]}»
                  </span>
                </div>
              )}
              {pdcPending && (
                <Notice tone="info">
                  {`${pdcPending.fps ? `Auto-TDP a ${pdcPending.fps} FPS` : `${pdcPending.watts} W`} pendiente: se guardará en Panel de Control en cuanto abras el juego (Panel solo deja cambiar el TDP de un juego mientras está abierto).`}
                </Notice>
              )}
              {!pdc.native && <ToggleField
                label="Auto-TDP de Panel"
                description={
                  useAuto
                    ? `Panel ajusta los vatios solo para mantener ${recFps ?? pdc.targetFps ?? 40} FPS.`
                    : "Desactivado: TDP fijo."
                }
                checked={useAuto}
                onChange={(v) => setAutoMode(v)}
              />}
              {(() => {
                const v = Math.max(pdc.min, Math.min(pdc.maxAc, tdpDraft ?? pdcPending?.watts ?? recTdp ?? pdc.watts));
                const fps = useAuto ? recFps ?? pdc.targetFps ?? 40 : null;
                const same = useAuto
                  ? pdc.own && pdc.auto && pdc.targetFps === fps && !pdcPending
                  : pdc.own && !pdc.auto && v === pdc.watts && !pdcPending;
                const pendSame = !!pdcPending && pdcPending.watts === v && (pdcPending.fps ?? null) === fps;
                return (
                  <>
                    <div className="aa-slider">
                      <SliderField
                        label={useAuto ? "TDP inicial" : "TDP para este juego"}
                        value={v}
                        min={pdc.min}
                        max={pdc.maxAc}
                        step={1}
                        showValue
                        valueSuffix=" W"
                        resetValue={recTdp ?? undefined}
                        onChange={(x) => setTdpDraft(x)}
                      />
                    </div>
                    {v > pdc.max && (
                      <div className="aa-note aa-pad">Con batería se limitará a {pdc.max} W.</div>
                    )}
                    {!pdc.writable ? (
                      <Notice tone="warn">El control de TDP de Panel de Control está desactivado.</Notice>
                    ) : (
                      !same && (
                        <DialogButton className="aa-secondary" disabled={pendSame} onClick={() => doSaveTdp(v, fps)}>
                          {(useAuto ? `Guardar Auto-TDP ${fps} FPS` : `Guardar ${v} W`) +
                            (pdc.native ? "" : pdc.running ? " en Panel" : " al abrir el juego")}
                        </DialogButton>
                      )
                    )}
                    {pdcPending && (
                      <DialogButton className="aa-secondary" onClick={doCancelTdp}>
                        Cancelar el cambio pendiente
                      </DialogButton>
                    )}
                  </>
                );
              })()}
            </>
          ) : (
            <>
              <Row k={`Perfil «${PRESET_LABEL[preset]}»`} v={`${recTdp} W`} />
              {autonUi()}
              <div className="aa-note aa-pad">
                {pdcInstalled()
                  ? "Panel de Control no responde ahora mismo."
                  : `Sin Panel de Control no cambio los vatios: pon ${recTdp} W en tu herramienta de energía. Con Panel instalado lo guardaría para este juego y lo mediría.`}
              </div>
            </>
          )}
        </div>
      )}

      {tab === "medir" && (
        <div className="aa-card aa-pane">
              <div className="aa-lab">
                
                {(() => {
                  const rows = PRESETS.filter((k) => p?.presets?.[k]).map((k) => ({ k, d: ses?.presets?.[k] }));
                  const done = rows.filter((r) => r.d);
                  const eff = (d: SesAgg) => d.fps / Math.max(1, d.w);
                  // el mejor: el que más FPS por vatio da cumpliendo (≥95 %) el objetivo de su perfil
                  const meets = done.filter((r) => r.d!.fps >= (p?.presets?.[r.k]?.target_fps ?? 0) * 0.95);
                  const best = (meets.length ? meets : done).reduce<typeof done[0] | null>(
                    (b, r) => (!b || eff(r.d!) > eff(b.d!) ? r : b), null);
                  const next = rows.find((r) => !r.d);
                  return (
                    <>
                      {done.length > 0 && (
                        <Focusable className="aa-cmp aa-read" onActivate={() => {}}>
                          <div className="aa-cmp-r aa-cmp-h">
                            <span>Tus partidas</span><span>FPS</span><span>W</span><span>FPS/W</span>
                          </div>
                          {done.map(({ k, d }) => (
                            <div key={k} className={"aa-cmp-r" + (best?.k === k && done.length > 1 ? " aa-sel" : "")}>
                              <span>{PRESET_LABEL[k]} <i>{d!.min} min</i></span>
                              <span>{Math.round(d!.fps)}<i> / {Math.round(d!.low)}</i></span>
                              <span>{Math.round(d!.w)}</span>
                              <span>{dec(eff(d!))}</span>
                            </div>
                          ))}
                        </Focusable>
                      )}
                      {done.length > 1 && best && (
                        <div className="aa-note aa-pad">
                          Con tus datos, «{PRESET_LABEL[best.k]}» es el que más rinde por vatio
                          {meets.length ? " y cumple su objetivo de FPS" : ""}.
                        </div>
                      )}
                      {ses?.live && (
                        <div className="aa-note aa-pad">
                          Midiendo esta partida con «{PRESET_LABEL[ses.live.preset as PresetKey] ?? "sin perfil"}»
                          ({ses.live.min} min). Cuenta a partir de 5 min.
                        </div>
                      )}
                      {!ses?.live && next && (
                        <div className="aa-note aa-pad">
                          {done.length ? `Para comparar, juega una partida de 5 min o más con «${PRESET_LABEL[next.k]}».`
                            : "Juega al menos 5 min con un perfil aplicado y aquí verás sus FPS reales y su consumo."}
                        </div>
                      )}
                    </>
                  );
                })()}
                {!pdc ? (
                  <div className="aa-note aa-pad">
                    Para buscar el TDP mínimo hace falta Panel de Control: es quien cambia los vatios. Tus partidas se miden igual sin él.
                  </div>
                ) : labSt.running && labSt.appid === appid ? (
                  <>
                    <div className="aa-note aa-pad">{labSt.progress || "Midiendo…"} Juega con normalidad.</div>
                    <DialogButton className="aa-secondary" onClick={cancelLab}>
                      Cancelar la prueba
                    </DialogButton>
                  </>
                ) : (
                  <>
                    {lab[preset] && (
                      <>
                        <div className="aa-note aa-pad">
                          {lab[preset].best
                            ? `${lab[preset].at}: ${lab[preset].target} FPS se mantienen hasta ${lab[preset].best} W.`
                            : lab[preset].aborted
                            ? `${lab[preset].at}: ${lab[preset].aborted}.`
                            : `${lab[preset].at}: ` +
                              labFailText(preset, lab[preset].steps[0]?.watts ?? 0, lab[preset].target,
                                lab[preset].steps[0]?.fps ?? 0, lab[preset].steps[0]?.low ?? 0)}
                        </div>
                        <div className="aa-lab-steps">
                          {lab[preset].steps.map((st) => (
                            <span key={st.watts} className={st.ok ? "aa-lab-ok" : "aa-lab-bad"}>
                              {st.watts} W · {Math.round(st.fps)}
                            </span>
                          ))}
                        </div>
                        {lab[preset].best != null && !(pdc.own && !pdc.auto && pdc.watts === lab[preset].best) && (
                          <DialogButton className="aa-secondary" onClick={() => doSaveTdp(lab[preset].best!, null)}>
                            Guardar {lab[preset].best} W{pdc.native ? "" : pdc.running ? " en Panel" : " al abrir el juego"}
                          </DialogButton>
                        )}
                      </>
                    )}
                    {pdc.running ? (
                      <DialogButton className="aa-secondary" disabled={labSt.running} onClick={doLab}>
                        {lab[preset] ? "Repetir" : "Buscar el TDP mínimo"} · {recFps ?? 60} FPS
                      </DialogButton>
                    ) : (
                      !lab[preset] && (
                        <div className="aa-note aa-pad">
                          Con el juego abierto puedo buscar el TDP más bajo que mantiene {recFps ?? 60} FPS.
                        </div>
                      )
                    )}
                  </>
                )}
              </div>
        </div>
      )}

      {tab === "medir" && (ses?.history?.length || ses?.regress) && (
        <div className="aa-card aa-pane">
          <div className="aa-sub">Historial</div>
          {ses?.regress && (
            <Notice tone="warn">
              Desde la última actualización, «{PRESET_LABEL[ses.regress.preset as PresetKey] ?? ses.regress.preset}» da{" "}
              {ses.regress.fps_after} FPS (antes {ses.regress.fps_before}
              {ses.regress.w_after !== ses.regress.w_before ? `, ${ses.regress.w_before} → ${ses.regress.w_after} W` : ""}).
              Puede ser la actualización: prueba otro perfil u otra versión de Proton.
            </Notice>
          )}
          <div className="aa-hist">
            {(ses?.history ?? []).slice(0, 8).map((h, i, arr) => {
              const older = arr.slice(i + 1).find((x) => x.kind === "ses");
              const updated = h.kind === "ses" && h.build && older?.build && older.build !== h.build;
              return h.kind === "crash" ? (
                <Focusable key={i} className="aa-hist-r aa-hist-bad aa-read" onActivate={() => {}}>
                  <div className="aa-hist-t">
                    <span>{shortDate(h.at)}</span>
                    <span>⚠ Se cerró</span>
                  </div>
                  <div className="aa-hist-d">
                    {h.min < 2 ? `A los ${Math.round(h.min * 60)} s` : `A los ${Math.round(h.min)} min`}
                    {h.tool ? ` con ${toolLabel(h.tool)}` : ""} · {(h.reasons ?? []).join("; ")}
                  </div>
                </Focusable>
              ) : (
                <Focusable key={i} className="aa-hist-r aa-read" onActivate={() => {}}>
                  <div className="aa-hist-t">
                    <span>{shortDate(h.at)}</span>
                    <span>
                      {PRESET_LABEL[h.preset as PresetKey] ?? "Sin perfil"} · {h.min} min
                    </span>
                  </div>
                  <div className="aa-hist-d">
                    {dec(h.fps)} FPS (mín. {dec(h.low)}) · {dec(h.w)} W
                    {h.temp ? ` · ${h.temp} °C (máx. ${h.tmax})` : ""}
                    {h.bat != null ? ` · ${h.bat} % batería` : " · enchufada"}
                    {updated ? " · tras actualizar" : ""}
                  </div>
                </Focusable>
              );
            })}
          </div>
          <div className="aa-note">Se registran las partidas de 5 min o más.</div>
        </div>
      )}

      {tab === "juego" && (crashed || crashes?.works) && (
        <div className="aa-card aa-pane">
          <div className="aa-sub">Estabilidad</div>
          {crashed && crashes?.last && (
            <>
              <Notice tone="warn">
                La última vez ({shortDate(crashes.last.at)}) se cerró{" "}
                {crashes.last.dur < 120 ? `a los ${crashes.last.dur} s` : `a los ${Math.round(crashes.last.dur / 60)} min`} con{" "}
                {toolLabel(crashes.last.tool ?? "")}: {crashes.last.reasons.join("; ")}.
              </Notice>
              {tryTools.length > 0 ? (
                <>
                  <div className="aa-note aa-pad">
                    {details.compat.startsWith("steamlinuxruntime") || (p?.proton && !p.proton.use)
                      ? "Prueba la versión de Windows con Proton."
                      : "Prueba otra versión de Proton."}{" "}
                    Cuando una aguante 10 min, la recordaré.
                  </div>
                  {tryTools.slice(0, 2).map((t) => (
                    <DialogButton key={t} className="aa-secondary" disabled={info.running} onClick={() => doTryTool(t)}>
                      Probar con {toolLabel(t)}
                    </DialogButton>
                  ))}
                </>
              ) : (
                <div className="aa-note aa-pad">
                  Ya se han probado las versiones disponibles. Instala la última GE-Proton con Wine Cellar (menú de Decky) y vuelve aquí.
                </div>
              )}
            </>
          )}
          {!crashed && crashes?.works && (
            <div className="aa-note aa-pad">
              ✓ Funciona bien con {toolLabel(crashes.works.tool)} ({crashes.works.min} min seguidos, {shortDate(crashes.works.at)}).
            </div>
          )}
          {Object.keys(crashes?.bad_tools ?? {}).length > 0 && (
            <div className="aa-note aa-pad">
              Cierres registrados:{" "}
              {Object.entries(crashes!.bad_tools)
                .map(([t, n]) => `${toolLabel(t)} ×${n}`)
                .join(" · ")}
            </div>
          )}
        </div>
      )}

      {tab === "juego" && (p?.proton || recLaunch || launchSaved) && (
        <div className="aa-card aa-pane">
          {p?.proton && (
            <>
              <div className="aa-sub">Proton</div>
              <Row k="Actual" v={toolLabel(details.compat)} />
              <Row k="Recomendado" v={p.proton.use ? toolLabel(rec) : "Sin Proton (nativo)"} />
              {p.proton.reason && <div className="aa-note aa-pad">{p.proton.reason}</div>}
              {recMissing && <Notice tone="warn">{toolLabel(rec)} no está instalado. Instálalo con Wine Cellar (en el menú de Decky) y vuelve aquí.</Notice>}
              {!protonOk && !recMissing && (
                <DialogButton className="aa-secondary" onClick={doProton}>
                  Usar {p.proton.use ? toolLabel(rec) : "versión nativa"}
                </DialogButton>
              )}
            </>
          )}
          {recLaunch && (
            <>
              <div className="aa-sub">Opciones de arranque</div>
              <div className="aa-code">{recLaunch}</div>
              {pdcTokens.length > 0 && (
                <div className="aa-note aa-pad">
                  Se conservan las de Panel de Control: {pdcTokens.join(" ")}
                </div>
              )}
              {p?.launch_options?.reason && <div className="aa-note aa-pad">{p.launch_options.reason}</div>}
              {!launchOk && (
                <DialogButton className="aa-secondary" onClick={doLaunch}>
                  Aplicar opciones de arranque
                </DialogButton>
              )}
            </>
          )}
          {launchSaved && (
            <DialogButton className="aa-secondary" onClick={doRestoreLaunch}>
              Restaurar mis opciones originales
            </DialogButton>
          )}
          {p?.proton?.known_issues && p.proton.known_issues.length > 0 && (
            <>
              <div className="aa-sub">Problemas conocidos</div>
              {p.proton.known_issues.map((t, i) => (
                <div key={i} className="aa-note aa-pad">
                  · {t}
                </div>
              ))}
            </>
          )}
        </div>
      )}

      {tab === "juego" && (
      <Section
        id="archivo"
        title="Archivo de ajustes"
        hint={info.learning ? "Detectando…" : info.capture_info ? `${info.capture_info.count} claves` : gfxChip[0]}
        open={open}
        setOpen={setOpen}
      >
        {info.learning ? (
          <>
            <div className="aa-note aa-pad">
              Abre el juego, cambia cualquier ajuste gráfico (por ejemplo las sombras), aplícalo, sal y pulsa «He
              terminado».
            </div>
            <DialogButton className="aa-secondary" disabled={busy || info.running} onClick={doLearnFinish}>
              {info.running ? "Cierra el juego para terminar" : "He terminado"}
            </DialogButton>
            <DialogButton className="aa-secondary" disabled={busy} onClick={doLearnCancel}>
              Cancelar
            </DialogButton>
          </>
        ) : (
          <>
            {info.capture_info && (
              <>
                <Row k="Motor" v={info.capture_info.engine ?? info.capture_info.format} />
                <div className="aa-code">{info.capture_info.file.split("/").slice(-3).join("/")}</div>
              </>
            )}
            {!info.capture_info && (
              <div className="aa-note aa-pad">
                {binary
                  ? "Este juego guarda sus ajustes en un formato que no se puede editar."
                  : pending
                  ? "Aún no existe: juega una vez y, al cerrar el juego, lo detectaré solo y prepararé los perfiles."
                  : "No sé dónde guarda sus ajustes. Juega y cambia algún ajuste gráfico: al cerrar el juego lo detectaré solo."}
              </div>
            )}
            {!info.capture_info &&
              (loc?.files.length ? loc.files : loc?.expected.map((f) => ({ file: f, format: "aún no existe" })) ?? [])
                .slice(0, 2)
                .map((f) => (
                  <div key={f.file} className="aa-code">
                    {f.file.split("/").slice(-3).join("/")} · {f.format}
                  </div>
                ))}
            {pr?.captured_at && (
              <DialogButton className="aa-secondary" disabled={busy} onClick={doClearCapture}>
                Borrar mis ajustes de «{PRESET_LABEL[preset]}»
              </DialogButton>
            )}
            <DialogButton className="aa-secondary" disabled={busy || info.running} onClick={doRescan}>
              {busy ? "Buscando…" : "Buscar ahora"}
            </DialogButton>
            {!info.capture_info && !binary && (
              <>
                <div className="aa-sub">¿No lo encuentra?</div>
                <div className="aa-note aa-pad">
                  Detección guiada: pulsa el botón, abre el juego, cambia un ajuste gráfico, ciérralo y vuelve aquí.
                </div>
                <DialogButton className="aa-secondary" disabled={busy} onClick={doLearnStart}>
                  Empezar detección guiada
                </DialogButton>
              </>
            )}
          </>
        )}
      </Section>
      )}

      {tab === "perfil" && info.research?.available && (
        <div className="aa-card aa-pane">
          <div className="aa-sub">Perfil a medida</div>
          {info.research.running ? (
            <div className="aa-note aa-pad">
              Investigando en la web qué hace cada ajuste… Tarda unos minutos; te aviso al terminar. Puedes cerrar el menú.
            </div>
          ) : (
            <>
              <div className="aa-note aa-pad">
                {info.research.done
                  ? `Perfiles creados con IA el ${shortDate(info.research.done.at)} · confianza ${info.research.confidence}` +
                    (info.research.sources?.length
                      ? ` · fuentes: ${info.research.sources
                          .map((u) => u.replace(/^https?:\/\/(www\.)?/, "").split("/")[0])
                          .filter((v, i, a) => a.indexOf(v) === i)
                          .join(", ")}`
                      : "")
                  : "Claude busca en guías y wikis qué hace cada ajuste de este juego y crea los 4 perfiles para la Ally X. Nada se aplica hasta que pulses «Optimizar»."}
              </div>
              <DialogButton className="aa-secondary" disabled={busy} onClick={doResearch}>
                {info.research.done ? "Volver a investigar" : "Investigar este juego"}
              </DialogButton>
            </>
          )}
        </div>
      )}

      {tab === "perfil" && (info.backups.length > 0 || info.can_capture) && (
        <Focusable className="aa-pair" flow-children="horizontal">
          {info.backups.length > 0 && (
            <DialogButton className="aa-secondary" disabled={busy || info.running} onClick={doRestoreGraphics}>
              Restaurar copia
            </DialogButton>
          )}
          {info.can_capture && (
            <DialogButton className="aa-secondary" disabled={busy || info.running} onClick={doCapture}>
              Guardar mis ajustes
            </DialogButton>
          )}
        </Focusable>
      )}

      <div className="aa-foot">
        Solo afecta a este juego
      </div>
    </div>
  );
}

// ------------------------------------------------------------- editor

const same = (a: any, b: any) => JSON.stringify(a) === JSON.stringify(b);

function Editor({ appid, preset, onChange }: { appid: number; preset: PresetKey; onChange: () => void }) {
  const [rows, setRows] = useState<EditorRow[] | null>(null);
  const load = () => getEditor(appid, preset).then(setRows);
  useEffect(() => {
    setRows(null);
    load();
  }, [appid, preset]);
  if (!rows) return <Spinner style={{ width: "24px", margin: "8px auto" }} />;
  if (!rows.length) return <div className="aa-note">Este perfil no tiene ajustes editables.</div>;
  const anyChanged = rows.some((r) => r.changed);
  return (
    <>
      <div className="aa-note aa-pad">
        Cambia lo que quieras: se guarda en «{PRESET_LABEL[preset]}» y se aplica al pulsar «Optimizar».
      </div>
      {rows.map((r) => {
        const sel = r.options.findIndex((o) => same(o.value, r.value));
        return (
          <div key={r.key} className="aa-edit">
            <span className="aa-edit-k">
              {r.changed && <span className="aa-dot" />}
              {r.label}
            </span>
            <div className="aa-edit-v">
              <Dropdown
                rgOptions={r.options.map((o, i) => ({ data: i, label: o.text }))}
                selectedOption={sel}
                strDefaultLabel={sel < 0 ? String(r.value).replace(/"/g, "") : undefined}
                menuLabel={r.label}
                onChange={async (o: any) => {
                  await setOverride(appid, preset, r.key, r.options[o.data].value);
                  await load();
                  onChange();
                }}
              />
            </div>
          </div>
        );
      })}
      {anyChanged && (
        <DialogButton
          className="aa-secondary"
          onClick={async () => {
            await clearOverrides(appid, preset);
            await load();
            onChange();
          }}
        >
          Volver a la recomendación
        </DialogButton>
      )}
    </>
  );
}

// ------------------------------------------------------------- piezas UI

type Tone = "ok" | "warn" | "info" | "muted" | "gold";

const PRESET_ICON: Record<PresetKey, React.ComponentType<{ size?: number }>> = {
  bateria: FaBatteryHalf,
  equilibrado: FaBalanceScale,
  rendimiento: FaBolt,
  calidad: FaStar,
};

function shortRes(r?: string): string {
  if (!r) return "—";
  const m = r.match(/(\d+)\s*[x×]\s*(\d+)/);
  return m ? `${m[2]}p` : r;
}

function Chip({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return <span className={`aa-chip aa-${tone}`}>{children}</span>;
}

function Stat({ k, v }: { k: string; v: string }) {
  return (
    <div className="aa-stat">
      <div className="aa-stat-k">{k}</div>
      <div className={"aa-stat-v" + (v.length > 9 ? " aa-long" : "")}>{v}</div>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="aa-row">
      <span className="aa-row-k">{k}</span>
      {v && <span className="aa-row-v">{v}</span>}
    </div>
  );
}

function Notice({ tone, children }: { tone: "warn" | "info"; children: React.ReactNode }) {
  const Icon = tone === "warn" ? FaExclamationTriangle : FaInfoCircle;
  return (
    <div className={`aa-notice aa-n-${tone}`}>
      <Icon size={16} />
      <div>{children}</div>
    </div>
  );
}

type TabKey = "perfil" | "energia" | "medir" | "juego";
let lastTab: TabKey = "perfil"; // se recuerda mientras Steam esté abierto
const TABS: [TabKey, string][] = [
  ["perfil", "Perfil"],
  ["energia", "Energía"],
  ["medir", "Medir"],
  ["juego", "Juego"],
];

function Tabs(props: { tab: TabKey; setTab: (t: TabKey) => void; marks: Partial<Record<TabKey, boolean>> }) {
  return (
    <Focusable className="aa-tabs" flow-children="row">
      {TABS.map(([k, label]) => (
        <Focusable
          key={k}
          className={"aa-tab" + (props.tab === k ? " aa-tab-on" : "")}
          onActivate={() => props.setTab(k)}
          onClick={() => props.setTab(k)}
          onGamepadFocus={() => props.setTab(k)}
        >
          {label}
          {props.marks[k] && <span className="aa-tab-dot" />}
        </Focusable>
      ))}
    </Focusable>
  );
}

function Section(props: {
  id: string;
  title: string;
  hint?: string;
  open: string | null;
  setOpen: (v: string | null) => void;
  children: React.ReactNode;
}) {
  const isOpen = props.open === props.id;
  return (
    <div className="aa-card aa-sec">
      <Focusable
        className="aa-sec-head"
        onActivate={() => props.setOpen(isOpen ? null : props.id)}
        onClick={() => props.setOpen(isOpen ? null : props.id)}
      >
        <span className="aa-sec-title">{props.title}</span>
        <span className="aa-sec-hint">
          {props.hint}
          <FaChevronDown size={12} style={{ transform: isOpen ? "rotate(180deg)" : undefined }} />
        </span>
      </Focusable>
      {isOpen && <div className="aa-sec-body">{props.children}</div>}
    </div>
  );
}

const CSS = `
.aa-root{display:flex;flex-direction:column;gap:10px;padding:4px 2px 16px;color:#dcdedf}
.aa-head{display:flex;flex-direction:column;gap:6px;padding:0 2px}
.aa-title{font-size:17px;font-weight:700;color:#fff;line-height:1.2}
.aa-chips{display:flex;flex-wrap:wrap;gap:5px}
.aa-chip{font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;background:#2a2f38;color:#c7cbd1}
.aa-chip.aa-gold{background:#3a3120;color:#f0c674}
.aa-chip.aa-ok{background:#17322a;color:#6fdcae}
.aa-chip.aa-warn{background:#3a2a18;color:#f0b35a}
.aa-chip.aa-info{background:#16334d;color:#8cc8ff}
.aa-card{background:#23262e;border-radius:10px;padding:12px;display:flex;flex-direction:column;gap:10px}
.aa-label{font-size:11px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:#8b929a}
.aa-presets{display:flex;flex-direction:column;gap:6px}
.aa-preset-row{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}
.aa-tile{height:44px;border-radius:8px;display:flex;flex-direction:row;align-items:center;justify-content:flex-start;gap:8px;
  padding:0 10px;background:#1a1d23;color:#a9b0b8;border:1px solid transparent;font-size:13px;font-weight:600;white-space:nowrap}
.aa-tile.aa-on{background:#16334d;border-color:#1a9fff;color:#fff}
.aa-tile.gpfocus{background:#3d4450;color:#fff}
.aa-tile.aa-on.gpfocus{background:#1f4a70}
.aa-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:5px}
.aa-slider{min-width:0}
.aa-lab{display:flex;flex-direction:column;gap:6px;padding:6px 0;border-top:1px solid #2f333c}
.aa-cmp{display:flex;flex-direction:column;font-size:12px}
.aa-dim{font-size:12px;color:#8b93a1}
.aa-sub-in{margin:0 0 8px}
.aa-goal{display:flex;align-items:center;gap:5px;flex-wrap:wrap}
.aa-goal-k{font-size:11px;color:#9aa3b2;margin-right:2px;text-transform:uppercase;letter-spacing:.04em}
.aa-chip{padding:3px 9px;border-radius:12px;background:rgba(255,255,255,.07);font-size:12px;color:#dfe3ea}
.aa-chip-on{background:#1a9fff;color:#fff;font-weight:600}
.aa-chip.gpfocus{outline:2px solid #fff}
.aa-read.gpfocus{outline:2px solid rgba(255,255,255,.55);outline-offset:1px}
.aa-hist{display:flex;flex-direction:column;gap:6px}
.aa-hist-r{padding:6px 8px;border-radius:8px;background:rgba(255,255,255,.04)}
.aa-hist-bad{background:rgba(255,170,60,.10)}
.aa-hist-t{display:flex;justify-content:space-between;font-size:12px;color:#dfe3ea;font-weight:600}
.aa-hist-d{font-size:11px;color:#9aa3b2;margin-top:2px}
.aa-cmp-r{display:grid;grid-template-columns:1fr 52px 30px 44px;gap:4px;padding:3px 6px;border-radius:6px;align-items:baseline}
.aa-cmp-r>span:not(:first-child){text-align:right}
.aa-cmp-r i{font-style:normal;color:#8b929a;font-size:10.5px}
.aa-cmp-h{color:#8b929a;font-size:10.5px;text-transform:uppercase;letter-spacing:.04em}
.aa-lab-steps{display:flex;flex-wrap:wrap;gap:4px}
.aa-lab-steps span{font-size:11px;font-weight:600;padding:2px 7px;border-radius:999px}
.aa-lab-ok{background:#17322a;color:#6fdcae}
.aa-lab-bad{background:#3a2a18;color:#f0b35a}
.aa-batt{display:flex;align-items:center;gap:8px;font-size:12.5px;color:#c7cbd1;background:#1a1d23;border-radius:8px;padding:7px 10px}
.aa-batt b{color:#fff}
.aa-batt-src{margin-left:auto;font-size:10.5px;color:#8b929a;text-transform:uppercase;letter-spacing:.04em}
.aa-auton{display:flex;flex-direction:column;padding:4px 0 6px;border-top:1px solid #2f333c}
.aa-auton-r{display:grid;grid-template-columns:1fr auto 74px;gap:8px;font-size:12.5px;padding:4px 6px;border-radius:6px;color:#c7cbd1}
.aa-auton-r span:last-child{text-align:right;color:#fff;font-weight:600}
.aa-auton-r.aa-sel{background:#1a2a3a}
.aa-slider *{max-width:100%;min-width:0 !important;box-sizing:border-box}
.aa-done.aa-done-s{font-size:12px;padding:6px 8px;min-height:0}
.aa-stat{background:#1a1d23;border-radius:8px;padding:6px 8px;min-width:0}
.aa-stat-k{font-size:10.5px;color:#8b929a}
.aa-stat-v{font-size:13px;font-weight:600;color:#fff;line-height:1.2}
.aa-stat-v.aa-long{font-size:11px}
.aa-note{font-size:12px;line-height:1.45;color:#a9b0b8}
.aa-pad{padding:2px 0}
.aa-primary.DialogButton,.aa-primary{background:#1a9fff !important;color:#fff !important;font-weight:700;min-height:44px}
.aa-primary.gpfocus{background:#4cb4ff !important}
.aa-primary:disabled,.aa-primary[disabled]{background:#2a2f38 !important;color:#8b929a !important}
.aa-secondary{min-height:40px;font-size:13px}
.aa-status{font-size:11.5px;color:#8b929a;text-align:center}
.aa-sec{padding:0;gap:0;overflow:hidden}
.aa-tabs{display:flex;gap:2px;background:#1a1d23;border-radius:8px;padding:3px}
.aa-tab{flex:1 1 0;position:relative;text-align:center;font-size:13px;font-weight:600;color:#8b929a;padding:7px 0;border-radius:6px}
.aa-tab.gpfocus{background:#2f343e;color:#fff}
.aa-tab-on{background:#3d4450;color:#fff}
.aa-tab-dot{position:absolute;top:4px;right:6px;width:6px;height:6px;border-radius:50%;background:#f0b35a}
.aa-pane{display:flex;flex-direction:column;gap:8px;padding:12px}
.aa-pane>.aa-row:first-child,.aa-pane>.aa-lab:first-child{border-top:0;padding-top:0}
.aa-sec-head{display:flex;align-items:center;justify-content:space-between;min-height:44px;padding:0 12px}
.aa-sec-head.gpfocus{background:#2f343e}
.aa-sec-title{font-size:14px;font-weight:600}
.aa-sec-hint{display:flex;align-items:center;gap:8px;font-size:11.5px;color:#8b929a}
.aa-sec-body{padding:0 12px 12px;display:flex;flex-direction:column;gap:6px}
.aa-row{display:flex;justify-content:space-between;gap:10px;padding:6px 0;border-top:1px solid #2f333c;font-size:12.5px}
.aa-row-k{color:#a9b0b8}
.aa-row-v{color:#fff;font-weight:500;text-align:right}
.aa-sub{font-size:11px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:#8b929a;margin-top:6px}
.aa-code{font-family:monospace;font-size:11px;color:#c7cbd1;background:#1a1d23;border-radius:6px;padding:6px 8px;word-break:break-all}
.aa-notice{display:flex;gap:10px;align-items:flex-start;font-size:13px;line-height:1.45;border-radius:8px;padding:10px}
.aa-n-warn{background:#2e2718;color:#f3dcb0}
.aa-n-warn svg{color:#f0c674;flex:none;margin-top:2px}
.aa-n-info{background:#1a2a3a;color:#d4e6f7}
.aa-n-info svg{color:#1a9fff;flex:none;margin-top:2px}
.aa-edit{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:4px 0;border-top:1px solid #2f333c}
.aa-edit-k{font-size:12px;line-height:1.25;color:#c7cbd1;display:flex;align-items:center;gap:6px;min-width:0;flex:1}
.aa-edit-v{flex:0 0 52%;min-width:0}
.aa-edit-v .DialogDropDown,.aa-edit-v button{min-width:0 !important;width:100%;padding:4px 8px !important;min-height:34px}
.aa-edit-v .DialogDropDown *,.aa-edit-v button *{font-size:12px !important}
.aa-dot{width:7px;height:7px;border-radius:50%;background:#1a9fff;flex:none}
.aa-diff-head,.aa-diff{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,.8fr) minmax(0,.8fr);gap:6px;align-items:center}
.aa-diff-head{font-size:10.5px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:#8b929a;padding-bottom:2px}
.aa-diff{padding:6px 0;border-top:1px solid #2f333c;font-size:12px;color:#8b929a}
.aa-diff-k{min-width:0}
.aa-diff-now,.aa-diff-new{text-align:right;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.aa-diff.aa-chg .aa-diff-k{color:#dcdedf}
.aa-diff.aa-chg .aa-diff-now{color:#a9b0b8}
.aa-diff.aa-chg .aa-diff-new{color:#4cb4ff;font-weight:700}
.aa-diff-k{display:flex;align-items:center;gap:6px}
.aa-ico{flex:none}
.aa-diff.aa-ok .aa-ico{color:#59bf40}
.aa-diff.aa-ok .aa-diff-new{color:#7fd96a}
.aa-ico-bad{width:8px;height:8px;border-radius:50%;background:#f0a030;display:inline-block;flex:none}
.aa-diff.aa-chg .aa-diff-now{color:#f0a030}
.aa-diff.aa-man .aa-ico{color:#8cc8ff}
.aa-diff.aa-man .aa-diff-now{color:#8cc8ff;font-style:italic}
.aa-diff.aa-man .aa-diff-new{color:#dcdedf}
.aa-legend{display:flex;flex-wrap:wrap;gap:12px;font-size:10.5px;color:#8b929a;padding-top:6px}
.aa-legend span{display:flex;align-items:center;gap:5px}
.aa-l-ok{color:#59bf40}.aa-l-man{color:#8cc8ff}.aa-l-dot{width:7px;height:7px}
.aa-done{display:flex;align-items:center;justify-content:center;gap:8px;min-height:44px;border-radius:8px;
  background:#1d3a1a;color:#7fd96a;font-size:15px;font-weight:700}
.aa-tile{position:relative}
.aa-tile-ok{position:absolute;top:4px;right:4px;color:#59bf40}
.aa-warn-t{color:#f0b35a}
.aa-pair{display:flex;gap:6px}
.aa-pair>*{flex:1 1 0}
.aa-pair .DialogButton{min-width:0 !important;padding:0 6px !important;font-size:13px !important;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.aa-foot{font-size:10.5px;color:#8b929a;text-align:center;padding:0 4px}
`;

async function pushPendingTdp(appid: number) {
  if (!pdcInstalled()) return; // pendientes de Panel: se quedan para cuando vuelva (el TDP propio no usa pendientes)
  const pend = (await getTdpPending().catch(() => ({}))) as Record<string, TdpPending>;
  const e = pend[String(appid)];
  if (!e) return;
  const key = pdcKey(appid) || e.key;
  for (let i = 0; i < 20; i++) {
    // Panel registra el juego activo unos segundos después de arrancar
    await new Promise((r) => setTimeout(r, 2000));
    if (e.fps ? await pdcWriteAuto(key, e.fps, e.watts) : await pdcWriteTdp(key, e.watts)) {
      await setTdpPending(appid, null, null);
      toaster.toast({
        title: "Ally Advisor",
        body: `${appName(appid)}: ${e.fps ? `Auto-TDP a ${e.fps} FPS` : `${e.watts} W`} guardado en Panel de Control`,
        icon: <AllyIcon size={28} />,
      } as any);
      return;
    }
  }
}

// Toma 3 s de FPS cada 30 s mientras el juego está en primer plano y lo envía al backend (registro por partida).
const sampling = new Set<number>();
async function sampleSession(appid: number) {
  if (sampling.has(appid)) return;
  sampling.add(appid);
  try {
    await new Promise((r) => setTimeout(r, 60000)); // dejar pasar la carga inicial
    while ((Router as any).RunningApps?.some((a: any) => Number(a.appid) === appid)) {
      if (!labState().running && Number((Router as any).MainRunningApp?.appid) === appid) {
        // FPS de 4 s con el lector propio (Panel como respaldo)
        const f = await fpsWindows(appid, 4);
        let avg: number | null = null;
        if (f.length >= 4) {
          f.sort((a, b) => a - b);
          avg = f.reduce((a, b) => a + b, 0) / f.length;
          await addFps(appid, avg, f[0], f.length).catch(() => {});
        }
        // Avisos durante la partida: solo sugerencias, pulsar abre Ally Advisor en el juego
        const warns = await liveCheck(appid, avg).catch(() => [] as LiveWarn[]);
        for (const w of warns) {
          toaster.toast({
            title: `${w.kind === "temp" ? "🌡" : w.kind === "fps" ? "⚠" : "🔋"} ${appName(appid)}: ${w.title}`,
            body: w.body,
            icon: <AllyIcon size={28} />,
            duration: 10000,
            onClick: () => {
              lastTab = w.kind === "temp" ? "energia" : "perfil";
              openAllyTab();
            },
          } as any);
        }
      }
      await new Promise((r) => setTimeout(r, 30000));
    }
  } finally {
    sampling.delete(appid);
  }
}

function onAllyEvent(kind: string, appid: number, detail: string) {
  const name = appName(appid);
  if (kind === "started") {
    pushPendingTdp(appid);
    sampleSession(appid);
    getAppDetails(appid)
      .then((d) => setSessionTool(appid, d.compat, d.launch))
      .catch(() => {});
    return;
  }
  if (kind === "research") {
    let d: any = {};
    try {
      d = JSON.parse(detail);
    } catch {}
    researchListeners.forEach((f) => f(appid));
    toaster.toast({
      title: d.ok ? `✓ ${name}: perfil investigado` : `⚠ ${name}: no pude investigarlo`,
      body: d.ok
        ? `${d.presets} perfiles creados (confianza ${d.confidence}). Pulsa para revisarlos antes de aplicar.`
        : d.error,
      icon: <AllyIcon size={28} />,
      duration: 8000,
      onClick: () => {
        lastTab = "perfil";
        Navigation.Navigate(`/library/app/${appid}`);
        setTimeout(openAllyTab, 400);
      },
    } as any);
    return;
  }
  if (kind === "crash") {
    let d: Partial<CrashRec> = {};
    try {
      d = JSON.parse(detail);
    } catch {}
    toaster.toast({
      title: `⚠ ${name} se cerró`,
      body:
        `${d.dur != null && d.dur < 120 ? `A los ${d.dur} s` : `A los ${Math.round((d.dur ?? 0) / 60)} min`}: ` +
        `${(d.reasons ?? []).join("; ")}. Pulsa para ver qué probar.`,
      icon: <AllyIcon size={28} />,
      duration: 10000,
      onClick: () => {
        lastTab = "juego";
        Navigation.Navigate(`/library/app/${appid}`);
        setTimeout(openAllyTab, 400);
      },
    } as any);
    return;
  }
  if (kind === "detected") {
    toaster.toast({
      title: "Ally Advisor",
      body: `He encontrado los ajustes gráficos de ${name} (${detail}). Ya puedes guardarlos como perfil.`,
    });
  } else if (kind === "status") {
    let d: any = {};
    try {
      d = JSON.parse(detail);
    } catch {}
    const label = PRESET_LABEL[d.preset as PresetKey] ?? "tu perfil";
    const ok = d.kept === d.total;
    const open = () => {
      Navigation.Navigate(`/library/app/${appid}`);
      setTimeout(openAllyTab, 400);
    };
    const body = ok
      ? `«${label}» respetado · ${d.kept}/${d.total} ajustes`
      : d.by === "game"
      ? `El juego ignoró ${d.total - d.kept} de ${d.total} ajustes de «${label}»` +
        (d.changed?.length ? ` (${d.changed.join(", ")})` : "") +
        (d.learned ? ". Los quito del perfil automático para la próxima vez." : ".")
      : `Cambiaste ${d.total - d.kept} ajuste${d.total - d.kept > 1 ? "s" : ""} de «${label}» en el juego` +
        (d.changed?.length ? ` (${d.changed.join(", ")})` : "") +
        ". Pulsa para volver a aplicarlo o guardarlo.";
    toaster.toast({
      title: `${ok ? "✓" : "⚠"} ${name}`,
      body,
      icon: <AllyIcon size={28} />,
      duration: ok ? 4000 : 8000,
      onClick: open,
    } as any);
  } else if (kind === "changed") {
    toaster.toast({
      title: "Ally Advisor",
      body: `Has cambiado los gráficos de ${name}. Ábreme si quieres guardarlos como perfil.`,
    });
  }
}


// ------------------------------------------------------------- icono propio

function AllyIcon({ size = 20 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="6" y="6" width="12" height="12" rx="2.5" />
      <path d="M9.5 3v3M14.5 3v3M9.5 18v3M14.5 18v3M3 9.5h3M3 14.5h3M18 9.5h3M18 14.5h3" />
      <path d="M9.5 12.3l1.8 1.8 3.4-3.6" />
    </svg>
  );
}

// ------------------------------------------------- pestaña propia en el menú rápido

const ALLY_TAB_ID = 7331;

let origRender: any = null;

function addQamTab(): boolean {
  const hook = (window as any).__TABS_HOOK_INSTANCE;
  if (!hook?.add || !hook?.render) return false;
  hook.removeById?.(ALLY_TAB_ID);
  // Si Steam reutiliza la lista de pestañas, Decky podría duplicar las suyas: quitamos repetidas
  if (!origRender) {
    origRender = hook.render;
    hook.render = function (tabs: any[], visible: boolean) {
      origRender.call(this, tabs, visible);
      const seen = new Set();
      for (let i = 0; i < tabs.length; i++) {
        const k = tabs[i]?.key;
        if (tabs[i]?.decky && seen.has(k)) tabs.splice(i--, 1);
        else seen.add(k);
      }
    };
  }
  hook.add({
    id: ALLY_TAB_ID,
    title: <div className={staticClasses.Title}>Ally Advisor</div>,
    icon: <AllyIcon size={24} />,
    content: (
      <div style={{ padding: "0 12px" }}>
        <Content />
      </div>
    ),
  });
  return true;
}

function removeQamTab() {
  const hook = (window as any).__TABS_HOOK_INSTANCE;
  hook?.removeById?.(ALLY_TAB_ID);
  if (hook && origRender) hook.render = origRender;
  origRender = null;
}

function openAllyTab() {
  try {
    Navigation.OpenQuickAccessMenu(ALLY_TAB_ID as any);
  } catch {
    Navigation.OpenQuickAccessMenu();
  }
}

// ------------------------------------------------- botón en la ficha del juego

function LibraryButton({ appid }: { appid: number }) {
  const [st, setSt] = useState<Awaited<ReturnType<typeof gameStatus>> | null>(null);
  useEffect(() => {
    let alive = true;
    gameStatus(appid)
      .then((r) => alive && setSt(r))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [appid]);
  const last = st?.last_applied;
  const label = last?.preset
    ? `${PRESET_LABEL[last.preset as PresetKey] ?? last.preset}` + (last.verified != null ? " ✓" : "")
    : st?.has_profile
    ? "Optimizar"
    : "Ally Advisor";
  return (
    <div style={{ position: "absolute", top: "60px", right: "20px", zIndex: 7 }}>
      <DialogButton
        onClick={openAllyTab}
        style={{
          display: "flex",
          alignItems: "center",
          gap: "8px",
          minWidth: 0,
          width: "auto",
          height: "36px",
          padding: "0 14px",
          borderRadius: "18px",
          background: last ? "rgba(23,50,42,.92)" : "rgba(26,159,255,.92)",
          color: last ? "#6fdcae" : "#fff",
          fontSize: "13px",
          fontWeight: 700,
        }}
      >
        <AllyIcon size={15} />
        {label}
      </DialogButton>
    </div>
  );
}

function patchLibraryApp() {
  return routerHook.addPatch("/library/app/:appid", (tree: any) => {
    const routeProps = findInReactTree(tree, (x: any) => x?.renderFunc);
    if (routeProps) {
      const handler = createReactTreePatcher(
        [(t: any) => findInReactTree(t, (x: any) => x?.props?.children?.props?.overview)?.props?.children],
        (args: any[], ret?: any) => {
          const appid = Number(args?.[0]?.overview?.appid);
          const container = findInReactTree(
            ret,
            (x: any) =>
              Array.isArray(x?.props?.children) && x?.props?.className?.includes(appDetailsClasses.InnerContainer)
          );
          if (appid && typeof container === "object" && !container.props.children.some((c: any) => c?.key === "ally-btn"))
            container.props.children.splice(1, 0, <LibraryButton key="ally-btn" appid={appid} />);
          return ret;
        }
      );
      afterPatch(routeProps, "renderFunc", handler);
    }
    return tree;
  });
}

export default definePlugin(() => {
  const listener = addEventListener<[kind: string, appid: number, detail: string]>("ally_event", onAllyEvent);
  const libraryPatch = patchLibraryApp();
  // La pestaña se añade cuando Decky ya ha montado su gancho del menú rápido
  let tries = 0;
  const timer = setInterval(() => {
    if (addQamTab() || ++tries > 30) clearInterval(timer);
  }, 500);
  return {
  name: "Ally Advisor",
  titleView: <div className={staticClasses.Title}>Ally Advisor</div>,
  content: <Content />,
  icon: <AllyIcon />,
  onDismount() {
    clearInterval(timer);
    removeQamTab();
    routerHook.removePatch("/library/app/:appid", libraryPatch);
    removeEventListener("ally_event", listener);
  },
  };
});
