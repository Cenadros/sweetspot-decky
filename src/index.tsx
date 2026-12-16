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
import { lang, locale, setDynamic, t, tx } from "./i18n";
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

// ------------------------------------------------------------------ types

type PresetKey = "bateria" | "equilibrado" | "rendimiento" | "calidad";
const PRESETS: PresetKey[] = ["bateria", "equilibrado", "rendimiento", "calidad"];
const PRESET_LABEL: Record<PresetKey, string> = {
  bateria: t("preset.bateria"),
  equilibrado: t("preset.equilibrado"),
  rendimiento: t("preset.rendimiento"),
  calidad: t("preset.calidad"),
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
  /** Device id the bundled profile was tuned for (e.g. "rog_ally_x"). */
  device?: string;
}

/** The handheld SweetSpot runs on (backend `get_device`). */
interface Device {
  id: string;
  name: string;
  vendor: string;
  screen: [number, number];
  max_hz: number;
  res_low: [number, number];
  res_native: [number, number];
  tdp_backend: "asus-armoury" | "steam" | "lenovo" | null;
  apu: "amd" | "intel";
  known: boolean;
}

// Display names of the devices bundled profiles can be made for
const DEVICE_NAMES: Record<string, string> = {
  rog_ally_x: "ROG Ally X",
  rog_ally: "ROG Ally",
  steam_deck_lcd: "Steam Deck LCD",
  steam_deck_oled: "Steam Deck OLED",
  legion_go: "Legion Go",
  legion_go_s: "Legion Go S",
};
/** Name for texts about this handheld (the Ally X, where the lab was built, until the device is known). */
const deviceName = () => deviceCache?.name ?? "ROG Ally X";
/** Steam owns the power limits here (Steam Deck): SweetSpot only recommends the watts. */
const steamTdp = (dev: Device | null) => dev?.tdp_backend === "steam";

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
  last_applied?: { preset: string; at: string; total: number; verified: number | null; confidence?: string } | null;
  diffs?: Record<string, { label: string; now: string; new: string; changed: boolean; manual?: boolean; game?: boolean }[]>;
  situation?: { situation: "bateria" | "enchufado" | "tv"; prefs: Record<string, string>; suggest: PresetKey | null };
  /** Spanish → UI-language map for this game's profile/setting text (empty in Spanish). */
  i18n?: Record<string, string>;
}

// --------------------------------------------------------------- backend

const getGame = callable<[appid: number], GameInfo>("get_game");
const setBackendLang = callable<[lang: string], string>("set_lang");
// FPS limit (gamescope): the backend sets it when the game opens and removes it when it closes
const setFpsCap = callable<[appid: number, fps: number | null], boolean>("set_fps_cap");
const setGoal = callable<[appid: number, fps: number | null, hours: number | null], boolean>("set_goal");
const setTarget = callable<[appid: number, preset: string, fps: number | null], boolean>("set_target");
// Decimals in the UI locale
const dec = (n: number | null | undefined) => (n == null ? "—" : n.toLocaleString(locale, { maximumFractionDigits: 1 }));
// Number as-is, with a decimal comma in Spanish
const decStr = (n: number) => (lang === "es" ? String(n).replace(".", ",") : String(n));
const TARGET_CHOICES = [30, 40, 45, 60, 90];
const getDevice = callable<[], Device>("get_device");
let deviceCache: Device | null = null;
/** FPS targets the screen can show (all of them until the device is known). */
const fpsChoices = (dev: Device | null) => TARGET_CHOICES.filter((f) => !dev || f <= dev.max_hz);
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

// ----- The Optimal column and "Learn this game" (the game writes its own presets; see main.py _learn_plan)
type OptimalRow = { key: string; label: string; yours_text: string; optimal_text: string; ok: boolean };
type Optimal = { ok: boolean; rows: OptimalRow[]; unknown: string[]; known?: number; total?: number };
type LearnStep = { word: string; state: "pending" | "running" | "learned" | "not_saved" };
type LearnState = {
  appid: number;
  active: boolean;
  possible?: boolean;
  reason?: string;
  steps?: LearnStep[];
  step?: number;
  phase?: string;
  left?: number;
  result?: string | null;
  restored?: boolean;
  known?: number;
};
const getOptimal = callable<[appid: number, goal: string], Optimal>("get_optimal");
const presetsStatus = callable<[appid: number], LearnState>("presets_status");
const learnPresets = callable<[appid: number], { ok: boolean; error?: string }>("learn_presets");
const presetsCancel = callable<[appid: number], { ok: boolean }>("presets_cancel");
const learnedListeners = new Set<(appid: number) => void>();
const getCrashes = callable<[appid: number], Crashes>("get_crashes");
const setLabActive = callable<[appid: number, on: boolean], boolean>("lab_active");
type LiveWarn = { kind: string; title: string; body: string };
const liveCheck = callable<[appid: number, fps: number | null], LiveWarn[]>("live_check");
const addFps = callable<[appid: number, avg: number, low: number, n: number], boolean>("add_fps");
const saveLab = callable<[appid: number, preset: string, result: LabResult], boolean>("save_lab");

const BASE_W = 6; // screen, RAM, SSD… when nothing has been measured yet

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

// ------------------------------------------------------------ Steam (internal)

declare const SteamClient: any;
declare const appStore: any;

/** Target game: the running one or, if none, the game page open in the library. */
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

/** Reads the game's current Proton and launch options. */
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
// What to do when not even the maximum TDP reaches the target: the real ceiling and the two possible ways out
function labFailText(preset: PresetKey, w: number, target: number, fps: number, low: number): string {
  const f = Math.round(fps);
  const v = { w, target, f, low: Math.round(low), preset: PRESET_LABEL[preset], battery: PRESET_LABEL.bateria, device: deviceName() };
  return preset === "bateria" ? t("lab.fail.battery", v) : t("lab.fail.other", v);
}

// "2026-12-14 17:54" → "14/12 17:54"
/** "DD/MM HH:MM" (how applies are stored) in the UI language. */
/** Lab result time: new results are "YYYY-MM-DD HH:MM", older ones "DD/MM, HH:MM". */
function labDate(s: string): string {
  return /^\d{4}-/.test(s ?? "") ? shortDate(s) : dmDate(s);
}

/** "6 of 8 kept" only when SweetSpot knows the game's settings (checked or learned); otherwise "file unchanged". */
function keptText(last: { verified: number | null; total: number; confidence?: string }): string {
  const sure = last.confidence === "checked" || last.confidence === "learned";
  return t(sure ? "status.verified" : "status.unchanged", { n: last.verified ?? 0, total: last.total });
}

function dmDate(s: string): string {
  const m = /^(\d{2})\/(\d{2})(,? .*)?$/.exec(s ?? "");
  return m && lang !== "es" ? `${m[2]}/${m[1]}${m[3] ?? ""}` : s;
}

function shortDate(s: string): string {
  const m = /^\d{4}-(\d{2})-(\d{2}) (\d{2}:\d{2})/.exec(s);
  if (!m) return s;
  return lang === "es" ? `${m[2]}/${m[1]} ${m[3]}` : `${m[1]}/${m[2]} ${m[3]}`;
}

function toolLabel(name: string): string {
  if (!name) return t("tool.steamDefault");
  if (name.startsWith("steamlinuxruntime")) return t("tool.native");
  if (OFFICIAL_TOOL_NAMES[name]) return OFFICIAL_TOOL_NAMES[name];
  const m = name.match(/^proton_(\d+)$/);
  return m ? `Proton ${m[1]}.0` : name;
}

const TIER_LABEL: Record<string, string> = {
  platinum: t("tier.platinum"),
  gold: t("tier.gold"),
  silver: t("tier.silver"),
  bronze: t("tier.bronze"),
  borked: t("tier.borked"),
  pending: t("tier.pending"),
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
  const [dev, setDev] = useState<Device | null>(deviceCache);
  useEffect(() => {
    if (deviceCache) return;
    getDevice()
      .then((d) => {
        deviceCache = d;
        setDev(d);
      })
      .catch(() => {});
  }, []);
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
    if (currentAppId() !== id) return; // arrived late: you are already on another game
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
    setDynamic(g.i18n);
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
  // Fallback: the menu visibility notification sometimes does not arrive (e.g. after Steam restarts) and the panel
  // was stuck on the previous game. If the current game changes, it reloads anyway.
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
      setUserPicked(false); // the profile choice belonged to the previous game
      // Panel, battery and measurement data belong to the previous game: clear them until the new ones arrive
      setPdc(null);
      setPdcPending(null);
      setMeasured(null);
      setLab({});
      setSes(null);
      setCrashes(null);
    }
    reload(id, id !== appid);
    // Listen live to Steam changes (Proton and launch options), wherever they come from
    let reg: { unregister: () => void } | undefined;
    try {
      reg = SteamClient.Apps.RegisterForAppDetails(id, (d: any) =>
        setDetails({ compat: d?.strCompatToolName ?? "", launch: d?.strLaunchOptions ?? "" })
      );
    } catch {
      /* no subscription: refreshes on reopen */
    }
    return () => reg?.unregister();
  }, [qamVisible, switchTick]);

  if (!appid) {
    return (
      <PanelSection title="SweetSpot">
        <PanelSectionRow>
          <div style={small}>{t("noGame")}</div>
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
  // Bundled profile tuned on another handheld (auto and research profiles are made on this one)
  const otherDevice = p?.device && dev && p.device !== dev.id ? DEVICE_NAMES[p.device] ?? p.device : null;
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

  // Lab result valid for each profile's current target
  const labFor = (k: PresetKey) => {
    const l = lab[k];
    return l && l.target === p?.presets?.[k]?.target_fps ? l : undefined;
  };
  // Recommended TDP: the one the lab measured; otherwise the profile's (or less if Panel saw it has power to spare)
  const tdpMeasuredApplies =
    !!measured?.suggest && !!pr?.tdp_w && measured.suggest < pr.tdp_w && (preset === "bateria" || preset === "equilibrado");
  // Your Panel TDP, measured while playing with this profile: it is respected (only lowered if Panel saw power to spare)
  const lastK = info?.last_applied?.preset;
  const keepMine =
    !labFor(preset)?.best && !!pdc?.own && !pdc.auto && measured?.pl1 === pdc.watts && (!lastK || lastK === preset);
  const recTdp: number | null =
    labFor(preset)?.best ??
    (keepMine ? measured!.suggest ?? pdc!.watts : pr?.tdp_w ? (tdpMeasuredApplies ? measured!.suggest! : pr.tdp_w) : null);
  // Battery life: total draw on battery per profile (measured if played unplugged ≥5 min; otherwise estimated)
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
    const cap = Math.min(t, pdc?.max ?? 25); // on battery Panel does not allow going above its maximum
    return measured?.suggest ? Math.min(cap, measured.watts) : cap; // if the game has power to spare, it draws what was measured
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
    const a = sp && sp.min >= 5 ? sp.w : apuUse(k); // actual APU watts in your sessions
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

  // ===== Game goal → single answer (is it possible? with what?) =====
  const goal = (info.last_applied as any)?.goal as { fps: number | null; hours: number | null } | undefined;
  const goalK = applied ?? (info.can_apply_graphics ? undefined : preset); // no settings file: the chosen profile
  const G = goal?.fps ?? (goalK ? p?.presets?.[goalK]?.target_fps : null) ?? null;
  const goalH = goal?.hours ?? null;
  // Without a settings file graphics are not changed: only the current profile counts (TDP + limit)
  const gfx = !!info.can_apply_graphics;
  const QUALITY_ORDER: PresetKey[] = gfx ? ["calidad", "equilibrado", "rendimiento", "bateria"] : [applied ?? preset];
  const hasK = (k: PresetKey) => !!p?.presets?.[k] && (!gfx || !!p.presets[k]!.files?.length);
  const gName = (k: PresetKey) => (gfx ? t("goal.gfx.preset", { preset: PRESET_LABEL[k] }) : t("goal.gfx.current"));
  // does profile k reach G FPS? using the lab steps (FPS at each TDP) and the play sessions
  const canDo = (k: PresetKey): { yes: boolean; w?: number; fps?: number; src: string } | null => {
    if (!G || !hasK(k)) return null;
    const L = lab[k];
    if (L?.steps?.length) {
      const good = L.steps.filter((st) => st.fps >= G * 0.97 && st.low >= G * 0.85).map((st) => st.watts);
      if (good.length) return { yes: true, w: Math.min(...good), src: t("goal.src.lab") };
      const top = L.steps.reduce((a, b) => (b.watts > a.watts ? b : a));
      if (top.watts >= (pdc?.max ?? 25) - 1) return { yes: false, fps: top.fps, src: t("goal.src.lab") };
    }
    const S = ses?.presets?.[k] ?? (gfx ? undefined : (ses?.presets as any)?.sin_perfil);
    const capT = p!.presets![k]!.target_fps ?? 999; // the profile had its own FPS limit
    if (S && S.min >= 5) {
      if (S.fps >= G * 0.95 && S.low >= G * 0.8) {
        // the APU usually draws a bit more than the set TDP: if it matches the profile's TDP, that is the TDP
        const tdp = p!.presets![k]!.tdp_w;
        const w = tdp && S.w <= tdp + 3 ? tdp : Math.ceil(S.w);
        return { yes: true, w, src: t("goal.src.played", { min: S.min }) };
      }
      if (S.fps < G * 0.9 && capT >= G && S.w >= (pdc?.max ?? 25) - 2)
        return { yes: false, fps: S.fps, src: t("goal.src.played", { min: S.min }) };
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
      // plugged in: the best image that reaches it; on battery/hours: the one that draws least (and fits the hours)
      const byW = [...yes].sort((a, b) => a.r.w - b.r.w);
      let pick = onBattery ? byW[0] : yes[0];
      if (goalH) {
        const fit = yes.find((y) => (hoursAt(y.r.w) ?? 0) >= goalH - 0.1); // 6 min margin: rounding
        pick = fit ?? byW[0];
      }
      const alt = onBattery ? yes[0] : byW[0];
      const better = onBattery ? undefined : unknown.find((u) => QUALITY_ORDER.indexOf(u.k) < QUALITY_ORDER.indexOf(pick.k));
      return { kind: "yes" as const, pick, alt: alt.k !== pick.k ? alt : null, better: better?.k };
    }
    if (unknown.length) {
      // first the one you already have applied; otherwise the lightest unmeasured one (best chance of reaching it)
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
  // Battery life per profile: battery + measured/estimated draw (does not need Panel)
  const autonUi = () => (battery?.full_wh && PRESETS.some((k) => drawFor(k)) && (
                <div className="aa-auton">
                  <div className="aa-sub">{t("energy.autonomy.title", { wh: Math.round(battery.full_wh) })}</div>
                  {PRESETS.map((k) => {
                    const d = drawFor(k);
                    return d ? (
                      <div key={k} className={"aa-auton-r" + (k === preset ? " aa-sel" : "")}>
                        <span>{PRESET_LABEL[k]}</span>
                        <span>{decStr(d.w)} W{d.measured ? ` · ${t("common.measured")}` : ""}</span>
                        <span>{fmtHours(battery.full_wh! / d.w)}</span>
                      </div>
                    ) : null;
                  })}
                  {pdc && PRESETS.some((k) => (tdpFor(k) ?? 0) > pdc.max) && (
                    <div className="aa-note">{t("energy.autonomy.capNote", { max: pdc.max })}</div>
                  )}
                </div>
              ));
  const goalUi = () => goalPick ? (
    <div className="aa-card aa-pane">
      <div className="aa-sub">{t("goal.title")}</div>
      <Focusable className="aa-goal" flow-children="row">
        <span className="aa-goal-k">FPS</span>
        {fpsChoices(dev).map((f) => (
          <Focusable key={f} className={"aa-chip" + (G === f ? " aa-chip-on" : "")}
            onActivate={() => doGoal(f, goalH)} onClick={() => doGoal(f, goalH)}>
            {f}
          </Focusable>
        ))}
      </Focusable>
      {battery?.full_wh && (
        <Focusable className="aa-goal" flow-children="row">
          <span className="aa-goal-k">{t("goal.onBattery")}</span>
          {[null, 2, 3, 4].map((h) => (
            <Focusable key={String(h)} className={"aa-chip" + (goalH === h ? " aa-chip-on" : "")}
              onActivate={() => doGoal(G, h)} onClick={() => doGoal(G, h)}>
              {h ? `${h} h` : t("goal.anyHours")}
            </Focusable>
          ))}
        </Focusable>
      )}
      <div className="aa-sub">{t("goal.canDo")}</div>
      {!G ? (
        <div className="aa-note aa-pad">{t("goal.pickFps")}</div>
      ) : goalAnswer?.kind === "yes" ? (() => {
        const { pick, alt, better } = goalAnswer;
        const h = hoursAt(pick.r.w);
        const isOn = (gfx ? applied === pick.k && matching === pick.k : true) && (!pdc || curW === pick.r.w) && p?.presets?.[pick.k]?.target_fps === G && (!capOk || (info as any).fps_cap?.value === G);
        return (
          <>
            <div className="aa-note aa-pad">
              <b>{t("goal.yes")}</b>{" "}
              {t(h ? "goal.yes.bodyHours" : "goal.yes.body", {
                fps: G, gfx: gName(pick.k), w: pick.r.w, h: h ? fmtHours(h) : null, src: pick.r.src,
              })}
              {goalH && h != null && h < goalH - 0.1 ? ` ${t("goal.yes.short", { h: goalH })}` : ""}
            </div>
            {capOk && (
              <div className="aa-note aa-pad aa-dim">
                {(info as any).fps_cap?.value === G
                  ? t("goal.cap.active", { fps: G })
                  : t("goal.cap.willApply", { fps: G })}
              </div>
            )}
            {isOn ? (
              <div className="aa-done"><FaCheckCircle size={16} /><span>{t("goal.alreadyApplied")}</span></div>
            ) : (
              <DialogButton className="aa-primary" disabled={busy} onClick={() => doApplyGoal(pick.k, pick.r.w)}>
                {gfx
                  ? t("goal.apply.preset", { preset: PRESET_LABEL[pick.k], w: pick.r.w })
                  : t("goal.apply.noGfx", { w: pick.r.w, fps: G })}
              </DialogButton>
            )}
            {alt && (
              <DialogButton className="aa-secondary" disabled={busy} onClick={() => doApplyGoal(alt.k, alt.r.w)}>
                {t(onBattery ? "goal.alt.betterImage" : "goal.alt.lessPower", { preset: PRESET_LABEL[alt.k], w: alt.r.w })}
              </DialogButton>
            )}
            {better && (
              <DialogButton className="aa-secondary" disabled={busy} onClick={() => doApplyGoal(better, pdc?.max ?? null)}>
                {t("goal.better", { preset: PRESET_LABEL[better], fps: G })}
              </DialogButton>
            )}
          </>
        );
      })() : goalAnswer?.kind === "unknown" ? (
        <>
          <div className="aa-note aa-pad">
            <b>{t("goal.unknown")}</b>{" "}
            {goalAnswer.no.length
              ? `${goalAnswer.no
                  .map((x) => t("goal.unknown.short", { preset: PRESET_LABEL[x.k], fps: Math.round((x.r as any).fps) }))
                  .join("; ")}. `
              : ""}
            {!gfx
              ? t("goal.unknown.noGfx")
              : t(goalAnswer.mine ? "goal.unknown.mine" : "goal.unknown.try", { preset: PRESET_LABEL[goalAnswer.tryK] })}
          </div>
          {goalAnswer.mine || !gfx ? (
            p?.presets?.[goalAnswer.tryK]?.target_fps !== G || (capOk && (info as any).fps_cap?.value !== G) ? (
              <DialogButton className="aa-primary" disabled={busy} onClick={() => doApplyGoal(goalAnswer.tryK, null)}>
                {gfx
                  ? t("goal.setToMeasure.preset", { preset: PRESET_LABEL[goalAnswer.tryK], fps: G })
                  : t("goal.setToMeasure.noGfx", { fps: G })}
              </DialogButton>
            ) : (
              <DialogButton className="aa-secondary" onClick={() => setTab("medir")}>
                {t("goal.goMeasure")}
              </DialogButton>
            )
          ) : (
            <DialogButton className="aa-primary" disabled={busy}
              onClick={() => doApplyGoal(goalAnswer.tryK, pdc?.max ?? null)}>
              {t("goal.tryPreset", { preset: PRESET_LABEL[goalAnswer.tryK], fps: G })}
            </DialogButton>
          )}
        </>
      ) : goalAnswer?.kind === "no" ? (() => {
        const lower = fpsChoices(dev).filter((x) => x <= goalAnswer.maxFps).pop();
        return (
          <>
            <div className="aa-note aa-pad">
              <b>{t("goal.no")}</b>{" "}
              {gfx
                ? t("goal.no.gfx", { fps: Math.round(goalAnswer.maxFps), preset: PRESET_LABEL[goalAnswer.best] })
                : t("goal.no.noGfx", { fps: Math.round(goalAnswer.maxFps) })}
            </div>
            {lower && (
              <DialogButton className="aa-secondary" disabled={busy} onClick={() => doGoal(lower, goalH)}>
                {t("goal.settle", { fps: lower })}
              </DialogButton>
            )}
          </>
        );
      })() : null}
    </div>
  ) : null;

  // Applies a profile's graphics (if the game is closed) and TDP in one step
  // The game's FPS limit = its target (null removes it)
  const capOk = !!(info as any)?.fps_cap?.available;
  const doFpsCap = async (fps: number | null) => {
    if (!capOk) return;
    // With Panel's Auto-TDP, never limit below its target: Panel would raise the watts needlessly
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
          toaster.toast({ title: "SweetSpot", body: t("toast.closeForGfx", { preset: PRESET_LABEL[k] }) });
        } else if (info.can_apply_graphics) {
          const r = await applyGraphics(appid, k);
          if (!r.ok) toaster.toast({ title: "SweetSpot", body: r.error ?? t("toast.gfxFailed") });
        }
      }
      if (w) await doSaveTdp(w, null, true);
      await doFpsCap(G ?? p?.presets?.[k]?.target_fps ?? null);
      toaster.toast({
        title: "SweetSpot",
        body:
          t(w && pdc ? "toast.appliedW" : "toast.applied", { preset: PRESET_LABEL[k], w, game: appName(appid) }) +
          (w && !pdc ? ` ${t(steamTdp(dev) ? "toast.applied.steamTdp" : "toast.applied.noPdc", { w })}` : ""),
      });
    } finally {
      setBusy(false);
      await reload(appid);
    }
  };

  // ----- actions

  const doProton = async () => {
    if (!p?.proton) return;
    const target = p.proton.use ? rec : "";
    SteamClient.Apps.SpecifyCompatTool(appid, target);
    toaster.toast({ title: "SweetSpot", body: t("toast.compat", { tool: toolLabel(target) }) });
    await reload(appid);
  };

  const doLaunch = async () => {
    const m = launchMerge.merge(details.launch, recLaunch, knownLaunch, pdcTokens);
    await saveLaunchOriginal(appid, details.launch);
    SteamClient.Apps.SetAppLaunchOptions(appid, m.value);
    toaster.toast({
      title: "SweetSpot",
      body:
        t("toast.launch.applied") +
        (m.kept.length ? ` · ${t("toast.launch.kept", { n: m.kept.length })}` : "") +
        (m.conflicts.length ? ` · ${t("toast.launch.conflicts", { vars: m.conflicts.join(", ") })}` : ""),
    });
    await reload(appid);
  };

  const doRestoreLaunch = async () => {
    const orig = await popLaunchOriginal(appid);
    if (orig === null) return;
    SteamClient.Apps.SetAppLaunchOptions(appid, launchMerge.restore(details.launch, orig, knownLaunch, pdcTokens));
    toaster.toast({ title: "SweetSpot", body: t("toast.launch.restored") });
    await reload(appid);
  };

  const doGraphics = async (): Promise<boolean> => {
    const r = await applyGraphics(appid, preset);
    toaster.toast({
      title: "SweetSpot",
      body: r.ok ? t("toast.gfx.applied", { preset: PRESET_LABEL[preset], n: r.files }) : r.error ?? t("common.error"),
    });
    return r.ok;
  };

  const doAll = () =>
    showModal(
      <ConfirmModal
        strTitle={t("modal.optimize.title", { game: appName(appid) })}
        strDescription={t("modal.optimize.desc", {
          preset: PRESET_LABEL[preset],
          items: [
            !protonOk && p?.proton && t("modal.optimize.compat", { tool: toolLabel(p.proton.use ? rec : "") }),
            !launchOk && t("modal.optimize.launch"),
            info.can_apply_graphics && t("modal.optimize.gfx"),
            tdpTodo &&
              t(pdc?.native ? "modal.optimize.tdp.native" : "modal.optimize.tdp.pdc", {
                val: useAuto ? `Auto-TDP ${recFps} FPS` : `${recTdp} W`,
              }) + (pdc!.running ? "" : ` ${t("modal.optimize.tdp.onOpen")}`),
            capTodo && t("modal.optimize.cap", { fps: recFps }),
          ]
            .filter(Boolean)
            .join(", "),
        })}
        strOKButtonText={t("common.optimize")}
        strCancelButtonText={t("common.cancel")}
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
        title: "SweetSpot",
        body: r.ok ? t("toast.capture.saved", { n: r.count, preset: PRESET_LABEL[preset] }) : r.error ?? t("common.error"),
      });
      await reload(appid);
    };
    showModal(
      <ConfirmModal
        strTitle={t("modal.capture.title", { preset: PRESET_LABEL[preset] })}
        strDescription={
          (pr?.captured_at ? `${t("modal.capture.replace", { at: shortDate(pr.captured_at) })} ` : "") + t("modal.capture.desc")
        }
        strOKButtonText={t("common.save")}
        strCancelButtonText={t("common.cancel")}
        onOK={run}
      />
    );
  };

  const doClearCapture = async () => {
    await clearCapture(appid, preset);
    toaster.toast({ title: "SweetSpot", body: t("toast.capture.cleared", { preset: PRESET_LABEL[preset] }) });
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
    if (!r.ok) toaster.toast({ title: "SweetSpot", body: r.error ?? t("common.error") });
    await reload(appid);
  };
  const doLearnFinish = async () => {
    setBusy(true);
    const r = await learnFinish(appid);
    setBusy(false);
    toaster.toast({
      title: "SweetSpot",
      body: r.ok ? t("toast.learn.found", { n: r.count }) : r.error ?? t("common.error"),
    });
    await reload(appid);
  };
  const doLearnCancel = async () => {
    await learnCancel(appid);
    await reload(appid);
  };

  const doRestoreGraphics = async () => {
    const r = await restoreBackup(appid, "");
    if (r.ok) await doFpsCap(null); // we also set the FPS limit
    toaster.toast({ title: "SweetSpot", body: r.ok ? t("toast.gfx.restored") : r.error ?? t("common.error") });
    await reload(appid);
  };

  const doSaveTdp = async (w: number, fps: number | null = null, quiet = false) => {
    if (!pdc) return;
    const what = fps ? t("tdp.what.auto", { fps }) : `${w} W`;
    if (pdc.running || pdc.native) {
      const ok = fps ? await pdcWriteAuto(pdc.key, fps, w) : await pdcWriteTdp(pdc.key, w);
      if (ok) await setTdpPending(appid, null, null);
      if (!quiet || !ok)
        toaster.toast({
          title: "SweetSpot",
          body: pdc.native
            ? ok ? t("toast.tdp.native", { what, game: appName(appid) }) : t("toast.tdp.saveFailed")
            : ok ? t("toast.tdp.savedPdc", { what, game: appName(appid) }) : t("toast.tdp.pdcRejected"),
        });
    } else {
      await setTdpPending(appid, pdc.key, w, fps);
      if (!quiet)
        toaster.toast({
          title: "SweetSpot",
          body: t("toast.tdp.pending", { what, game: appName(appid) }),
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
        strTitle={t("lab.find")}
        strDescription={t("lab.modal.desc", {
          start,
          min: pdc.min,
          mins: Math.ceil(((start - pdc.min) / 2 + 1) * 18 / 60),
          fps: target,
        })}
        strOKButtonText={t("common.start")}
        strCancelButtonText={t("common.cancel")}
        onOK={() => {
          // Close now and return to the game; the search continues on its own (waiting here would keep the window open for minutes)
          modal.Close();
          Navigation.CloseSideMenus();
          try {
            (Router as any).NavigateToRunningApp?.(true);
          } catch {}
          void (async () => {
          toaster.toast({
            title: t("lab.toastTitle"),
            body: t("lab.toast.start", { game: appName(appid) }),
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
            title: t("lab.toastTitle"),
            body: r.best
              ? t("lab.toast.best", { game: appName(appid), fps: target, w: r.best })
              : r.aborted
              ? t("lab.toast.aborted", { game: appName(appid), reason: r.aborted })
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
    ? [t("chip.gfx.detected"), "ok"]
    : binary
    ? [t("chip.gfx.binary"), "warn"]
    : pending
    ? [t("chip.gfx.playOnce"), "info"]
    : [t("chip.gfx.notFound"), "muted"];

  const diff = (pr && !pr.captured_at && info.diffs?.[preset]) || [];
  const last = info.last_applied;
  const nChanged = diff.filter((r) => r.changed).length;
  const nAuto = diff.filter((r) => !r.manual).length;
  // Profile the game already has applied (all its settings match)
  const matching = PRESETS.find((k) => {
    const d = info.diffs?.[k];
    return d && d.some((r) => !r.manual) && d.every((r) => r.manual || !r.changed);
  });
  const capTodo = capOk && recFps != null && (info as any).fps_cap?.value !== recFps;
  const optimized = !!pr && !pr.captured_at && nAuto > 0 && nChanged === 0 && protonOk && launchOk && !tdpTodo && !capTodo;
  const drifted = !!last && last.preset === preset && nChanged > 0 && nAuto > 0;

  const statusOld = info.running
    ? t("status.closeGame")
    : last?.preset
    ? t("status.applied", { preset: PRESET_LABEL[last.preset as PresetKey] ?? last.preset, at: dmDate(last.at) }) +
      (last.verified != null
        ? ` · ${keptText(last)}`
        : ` · ${t("status.willVerify")}`)
    : info.backups.length
    ? t("status.hasBackup")
    : t("status.backupFirst");

  const changesCount = !protonOk || !launchOk || info.can_apply_graphics || tdpTodo;
  const status = info.running
    ? t("status.closeGame")
    : optimized
    ? t("status.already", { preset: PRESET_LABEL[preset] }) +
      (last?.preset === preset && last.verified != null
        ? ` · ${keptText(last)}`
        : "")
    : drifted
    ? t(nChanged > 1 ? "status.drifted.other" : "status.drifted.one", { n: nChanged })
    : nChanged
    ? `${t(nChanged > 1 ? "status.willChange.other" : "status.willChange.one", { n: nChanged })} · ${t("status.withBackup")}`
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
      toaster.toast({ title: "SweetSpot", body: r.error ?? t("toast.research.failed") });
      return;
    }
    toaster.toast({ title: "SweetSpot", body: t("toast.research.started", { game: appName(appid), n: r.keys }) });
    await reload(appid);
  };
  const doTryTool = async (tool: string) => {
    SteamClient.Apps.SpecifyCompatTool(appid, tool);
    toaster.toast({
      title: "SweetSpot",
      body: t("toast.tryTool", { game: appName(appid), tool: toolLabel(tool) }),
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
            <Chip tone="ok">{t("chip.optimized", { preset: PRESET_LABEL[matching] })}</Chip>
          ) : (
            <Chip tone={gfxChip[1]}>{gfxChip[0]}</Chip>
          )}
          {pr?.engine_auto && !pr.captured_at && (
            <Chip tone="info">{pr.engine_auto === "Automático" ? t("chip.autoProfile") : tx(pr.engine_auto)}</Chip>
          )}
        </div>
      </div>

      <Tabs tab={tab} setTab={setTab} marks={tabMarks} />

      {tab === "perfil" && goalUi()}

      {tab === "perfil" && (<>
      {p?.presets || info.can_apply_graphics ? (
        <div className="aa-card">
          {goalPick && <div className="aa-sub aa-sub-in">{t("profile.pickManually")}</div>}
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
                <Stat k={t("profile.stat.resolution")} v={shortRes(tx(pr.resolution))} />
                <Stat k="FPS" v={pr.target_fps ? String(pr.target_fps) : "—"} />
                <Stat k={t("profile.stat.upscaling")} v={pr.upscaling ? tx(pr.upscaling).replace(/^AMD\s+/, "") : "—"} />
              </div>
              {hoursFor(preset) != null && (
                <div className="aa-batt">
                  <FaBatteryHalf size={14} />
                  <span>
                    <b>≈ {fmtHours(hoursFor(preset)!)}</b> {t("profile.battery.of")}
                    {battery?.status === "Discharging" && battery.now_wh && drawFor(preset)
                      ? ` · ${t("profile.battery.left", { h: fmtHours(battery.now_wh / drawFor(preset)!.w) })}`
                      : ""}
                  </span>
                  <span className="aa-batt-src">{drawFor(preset)!.measured ? t("common.measured") : t("common.estimated")}</span>
                </div>
              )}
              {otherDevice && !pr.captured_at && (
                <div className="aa-note">{t("profile.otherDevice", { device: otherDevice })}</div>
              )}
              {(pr.summary || pr.captured_at) && (
                <div className="aa-note">
                  {pr.captured_at
                    ? t("profile.captured", { n: pr.captured_count, at: shortDate(pr.captured_at) })
                    : tx(pr.summary)}
                </div>
              )}
            </>
          ) : (
            <div className="aa-note">
              {t("profile.noRec", { preset: PRESET_LABEL[preset] })}
              {info.can_capture && ` ${t("profile.noRec.capture")}`}
            </div>
          )}
          {!info.can_apply_graphics && (binary || pending) && (
            <Notice tone={binary ? "warn" : "info"}>
              {binary
                ? t("profile.binary")
                : t("profile.playOnce")}
            </Notice>
          )}
          {optimized ? (
            <div className="aa-done">
              <FaCheckCircle size={18} />
              <span>{t("chip.optimized", { preset: PRESET_LABEL[preset] })}</span>
            </div>
          ) : (
            <DialogButton
              className="aa-primary"
              disabled={busy || info.running || !changesCount}
              onClick={doAll}
            >
              {busy
                ? t("profile.applying")
                : t(drifted ? "profile.reapply" : "profile.optimize", { preset: PRESET_LABEL[preset] })}
            </DialogButton>
          )}
          <div className={"aa-status" + (drifted ? " aa-warn-t" : "")}>{status}</div>
        </div>
      ) : (
        <div className="aa-card">
          <Notice tone={binary ? "warn" : "info"}>
            {binary
              ? t("profile.binaryGame")
              : pending
              ? t("profile.playOnceAuto")
              : t("profile.none")}
          </Notice>
        </div>
      )}

      {diff.length > 0 && (
        <Section
          id="cambios"
          title={t("diff.title")}
          hint={nChanged ? t("diff.hint", { n: nChanged, total: nAuto }) : t("diff.allDone")}
          open={open}
          setOpen={setOpen}
        >
          <div className="aa-diff-head">
            <span />
            <span>{t("diff.now")}</span>
            <span>{t("diff.optimal", { preset: PRESET_LABEL[preset] })}</span>
          </div>
          {diff.filter((r) => !r.manual).map((r) => (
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
                {tx(r.label)}
              </span>
              <span className="aa-diff-now">{r.manual ? t("diff.setManually") : tx(r.now)}</span>
              <span className="aa-diff-new">{r.game ? t("diff.gameSets") : tx(r.new)}</span>
            </div>
          ))}
          {diff.some((r) => r.manual) && (
            <>
              {/* Not written by SweetSpot: advice from the profile, kept apart so the list above is exactly
                  what gets written and checked */}
              <div className="aa-diff-head aa-man-head">
                <span>
                  <FaHandPaper size={10} className="aa-l-man" /> {t("diff.manualTitle")}
                </span>
              </div>
              {diff.filter((r) => r.manual).map((r) => (
                <div key={r.label} className="aa-diff aa-man">
                  <span className="aa-diff-k">{tx(r.label)}</span>
                  <span className="aa-diff-now" />
                  <span className="aa-diff-new">{tx(r.new)}</span>
                </div>
              ))}
            </>
          )}
          <OptimalExtras appid={appid} preset={preset} running={!!info.running} onDone={() => reload(appid)} />
        </Section>
      )}
      {diff.length === 0 && info.capture_info && (
        <div className="aa-card aa-pane">
          <OptimalExtras appid={appid} preset={preset} running={!!info.running} onDone={() => reload(appid)} alone />
        </div>
      )}

      {info.can_apply_graphics && pr && !pr.captured_at && (
        <Section
          id="editor"
          title={t("editor.title")}
          hint={pr.overridden ? t("editor.changedByYou", { n: pr.overridden }) : PRESET_LABEL[preset]}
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
                k={pdc.native ? "TDP (SweetSpot)" : "Panel de Control"}
                v={
                  pdc.auto
                    ? `Auto-TDP${pdc.targetFps ? ` · ${pdc.targetFps} FPS` : ""}`
                    : `${pdc.watts} W${pdc.own ? "" : ` ${t(pdc.native ? "energy.tdp.system" : "energy.tdp.global")}`}`
                }
              />
              {recTdp != null && (
                <Row
                  k={t("energy.profileRow", { preset: PRESET_LABEL[preset] })}
                  v={
                    useAuto && recFps
                      ? `${recFps} FPS`
                      : `${recTdp} W${
                          keepMine && !measured?.suggest
                            ? ` ${t("energy.tdp.yours")}`
                            : tdpMeasuredApplies || keepMine
                            ? ` (${t("common.measured")})`
                            : ""
                        }`
                  }
                />
              )}
              {measured && (
                <Row
                  k={t("energy.measured.k")}
                  v={t("energy.measured.v", { w: decStr(measured.watts), pl1: measured.pl1, gpu: measured.gpu })}
                />
              )}
              {autonUi()}
              {measured?.suggest != null && (
                <div className="aa-note aa-pad">
                  {t("energy.suggest", {
                    min: measured.minutes,
                    pl1: measured.pl1,
                    w: decStr(measured.watts),
                    s: measured.suggest,
                  })}
                </div>
              )}
              {tdpOk && recTdp != null && (
                <div className="aa-done aa-done-s">
                  <FaCheckCircle size={14} />
                  <span>
                    {t(pdcPending ? "energy.pendingMatch" : "energy.matches", { preset: PRESET_LABEL[preset] })}
                  </span>
                </div>
              )}
              {pdcPending && (
                <Notice tone="info">
                  {t("energy.pendingNotice", {
                    what: pdcPending.fps ? t("tdp.what.auto", { fps: pdcPending.fps }) : `${pdcPending.watts} W`,
                  })}
                </Notice>
              )}
              {!pdc.native && <ToggleField
                label={t("energy.auto.label")}
                description={
                  useAuto
                    ? t("energy.auto.on", { fps: recFps ?? pdc.targetFps ?? 40 })
                    : t("energy.auto.off")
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
                        label={useAuto ? t("energy.slider.initial") : t("energy.slider.game")}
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
                      <div className="aa-note aa-pad">{t("energy.batteryCap", { max: pdc.max })}</div>
                    )}
                    {!pdc.writable ? (
                      <Notice tone="warn">{t("energy.pdcDisabled")}</Notice>
                    ) : (
                      !same && (
                        <DialogButton className="aa-secondary" disabled={pendSame} onClick={() => doSaveTdp(v, fps)}>
                          {t(pdc.native ? "energy.save" : pdc.running ? "energy.save.panel" : "energy.save.onOpen", {
                            what: useAuto ? `Auto-TDP ${fps} FPS` : `${v} W`,
                          })}
                        </DialogButton>
                      )
                    )}
                    {pdcPending && (
                      <DialogButton className="aa-secondary" onClick={doCancelTdp}>
                        {t("energy.cancelPending")}
                      </DialogButton>
                    )}
                  </>
                );
              })()}
            </>
          ) : (
            <>
              <Row k={t("energy.profileRow", { preset: PRESET_LABEL[preset] })} v={`${recTdp} W`} />
              {autonUi()}
              <div className="aa-note aa-pad">
                {pdcInstalled()
                  ? t("energy.pdcNoResponse")
                  : steamTdp(dev)
                    ? t("energy.steamTdp", { w: recTdp, device: dev!.name })
                    : t("energy.noPdc", { w: recTdp })}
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
                  // the best: the one with the most FPS per watt while meeting (≥95 %) its profile's target
                  const meets = done.filter((r) => r.d!.fps >= (p?.presets?.[r.k]?.target_fps ?? 0) * 0.95);
                  const best = (meets.length ? meets : done).reduce<typeof done[0] | null>(
                    (b, r) => (!b || eff(r.d!) > eff(b.d!) ? r : b), null);
                  const next = rows.find((r) => !r.d);
                  return (
                    <>
                      {done.length > 0 && (
                        <Focusable className="aa-cmp aa-read" onActivate={() => {}}>
                          <div className="aa-cmp-r aa-cmp-h">
                            <span>{t("measure.sessions")}</span><span>FPS</span><span>W</span><span>FPS/W</span>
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
                          {t(meets.length ? "measure.bestEffMeets" : "measure.bestEff", { preset: PRESET_LABEL[best.k] })}
                        </div>
                      )}
                      {ses?.live && (
                        <div className="aa-note aa-pad">
                          {t("measure.live", {
                            preset: PRESET_LABEL[ses.live.preset as PresetKey] ?? t("measure.noProfileLower"),
                            min: ses.live.min,
                          })}
                        </div>
                      )}
                      {!ses?.live && next && (
                        <div className="aa-note aa-pad">
                          {done.length
                            ? t("measure.compareNext", { preset: PRESET_LABEL[next.k] })
                            : t("measure.playFirst")}
                        </div>
                      )}
                    </>
                  );
                })()}
                {!pdc ? (
                  <div className="aa-note aa-pad">
                    {steamTdp(dev) ? t("measure.steamTdp", { device: dev!.name }) : t("measure.needPdc")}
                  </div>
                ) : labSt.running && labSt.appid === appid ? (
                  <>
                    <div className="aa-note aa-pad">{labSt.progress || t("measure.measuring")} {t("measure.playNormally")}</div>
                    <DialogButton className="aa-secondary" onClick={cancelLab}>
                      {t("measure.cancelTest")}
                    </DialogButton>
                  </>
                ) : (
                  <>
                    {lab[preset] && (
                      <>
                        <div className="aa-note aa-pad">
                          {lab[preset].best
                            ? t("lab.result.best", { at: labDate(lab[preset].at), fps: lab[preset].target, w: lab[preset].best })
                            : lab[preset].aborted
                            ? `${labDate(lab[preset].at)}: ${lab[preset].aborted}.`
                            : `${labDate(lab[preset].at)}: ` +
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
                            {t(pdc.native ? "energy.save" : pdc.running ? "energy.save.panel" : "energy.save.onOpen", {
                              what: `${lab[preset].best} W`,
                            })}
                          </DialogButton>
                        )}
                      </>
                    )}
                    {pdc.running ? (
                      <DialogButton className="aa-secondary" disabled={labSt.running} onClick={doLab}>
                        {lab[preset] ? t("lab.repeat") : t("lab.find")} · {recFps ?? 60} FPS
                      </DialogButton>
                    ) : (
                      !lab[preset] && (
                        <div className="aa-note aa-pad">
                          {t("measure.canFind", { fps: recFps ?? 60 })}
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
          <div className="aa-sub">{t("history.title")}</div>
          {ses?.regress && (
            <Notice tone="warn">
              {t(ses.regress.w_after !== ses.regress.w_before ? "history.regressW" : "history.regress", {
                preset: PRESET_LABEL[ses.regress.preset as PresetKey] ?? ses.regress.preset,
                after: ses.regress.fps_after,
                before: ses.regress.fps_before,
                wb: ses.regress.w_before,
                wa: ses.regress.w_after,
              })}{" "}
              {t("history.regressHint")}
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
                    <span>⚠ {t("history.crashed")}</span>
                  </div>
                  <div className="aa-hist-d">
                    {h.min < 2
                      ? t("history.atSec", { n: Math.round(h.min * 60) })
                      : t("history.atMin", { n: Math.round(h.min) })}
                    {h.tool ? ` ${t("history.withTool", { tool: toolLabel(h.tool) })}` : ""} · {(h.reasons ?? []).map((x) => tx(x)).join("; ")}
                  </div>
                </Focusable>
              ) : (
                <Focusable key={i} className="aa-hist-r aa-read" onActivate={() => {}}>
                  <div className="aa-hist-t">
                    <span>{shortDate(h.at)}</span>
                    <span>
                      {PRESET_LABEL[h.preset as PresetKey] ?? t("measure.noProfile")} · {h.min} min
                    </span>
                  </div>
                  <div className="aa-hist-d">
                    {t("history.fps", { fps: dec(h.fps), low: dec(h.low), w: dec(h.w) })}
                    {h.temp ? ` · ${t("history.temp", { t: h.temp, max: h.tmax })}` : ""}
                    {h.bat != null ? ` · ${t("history.battery", { pct: h.bat })}` : ` · ${t("history.pluggedIn")}`}
                    {updated ? ` · ${t("history.afterUpdate")}` : ""}
                  </div>
                </Focusable>
              );
            })}
          </div>
          <div className="aa-note">{t("history.note")}</div>
        </div>
      )}

      {tab === "juego" && (crashed || crashes?.works) && (
        <div className="aa-card aa-pane">
          <div className="aa-sub">{t("game.stability")}</div>
          {crashed && crashes?.last && (
            <>
              <Notice tone="warn">
                {t(crashes.last.dur < 120 ? "game.lastCrash.sec" : "game.lastCrash.min", {
                  date: shortDate(crashes.last.at),
                  n: crashes.last.dur < 120 ? crashes.last.dur : Math.round(crashes.last.dur / 60),
                  tool: toolLabel(crashes.last.tool ?? ""),
                  reasons: crashes.last.reasons.map((x) => tx(x)).join("; "),
                })}
              </Notice>
              {tryTools.length > 0 ? (
                <>
                  <div className="aa-note aa-pad">
                    {details.compat.startsWith("steamlinuxruntime") || (p?.proton && !p.proton.use)
                      ? t("game.tryWindows")
                      : t("game.tryOther")}{" "}
                    {t("game.remember")}
                  </div>
                  {tryTools.slice(0, 2).map((tool) => (
                    <DialogButton key={tool} className="aa-secondary" disabled={info.running} onClick={() => doTryTool(tool)}>
                      {t("game.tryWith", { tool: toolLabel(tool) })}
                    </DialogButton>
                  ))}
                </>
              ) : (
                <div className="aa-note aa-pad">
                  {t("game.allTried")}
                </div>
              )}
            </>
          )}
          {!crashed && crashes?.works && (
            <div className="aa-note aa-pad">
              {t("game.works", {
                tool: toolLabel(crashes.works.tool),
                min: crashes.works.min,
                date: shortDate(crashes.works.at),
              })}
            </div>
          )}
          {Object.keys(crashes?.bad_tools ?? {}).length > 0 && (
            <div className="aa-note aa-pad">
              {t("game.crashes", {
                list: Object.entries(crashes!.bad_tools)
                  .map(([tool, n]) => `${toolLabel(tool)} ×${n}`)
                  .join(" · "),
              })}
            </div>
          )}
        </div>
      )}

      {tab === "juego" && (p?.proton || recLaunch || launchSaved) && (
        <div className="aa-card aa-pane">
          {p?.proton && (
            <>
              <div className="aa-sub">Proton</div>
              <Row k={t("game.proton.current")} v={toolLabel(details.compat)} />
              <Row k={t("game.proton.recommended")} v={p.proton.use ? toolLabel(rec) : t("game.proton.none")} />
              {p.proton.reason && <div className="aa-note aa-pad">{tx(p.proton.reason)}</div>}
              {recMissing && <Notice tone="warn">{t("game.proton.missing", { tool: toolLabel(rec) })}</Notice>}
              {!protonOk && !recMissing && (
                <DialogButton className="aa-secondary" onClick={doProton}>
                  {p.proton.use ? t("game.proton.use", { tool: toolLabel(rec) }) : t("game.proton.useNative")}
                </DialogButton>
              )}
            </>
          )}
          {recLaunch && (
            <>
              <div className="aa-sub">{t("game.launch.title")}</div>
              <div className="aa-code">{recLaunch}</div>
              {pdcTokens.length > 0 && (
                <div className="aa-note aa-pad">
                  {t("game.launch.pdcKept", { tokens: pdcTokens.join(" ") })}
                </div>
              )}
              {p?.launch_options?.reason && <div className="aa-note aa-pad">{tx(p.launch_options.reason)}</div>}
              {!launchOk && (
                <DialogButton className="aa-secondary" onClick={doLaunch}>
                  {t("game.launch.apply")}
                </DialogButton>
              )}
            </>
          )}
          {launchSaved && (
            <DialogButton className="aa-secondary" onClick={doRestoreLaunch}>
              {t("game.launch.restore")}
            </DialogButton>
          )}
          {p?.proton?.known_issues && p.proton.known_issues.length > 0 && (
            <>
              <div className="aa-sub">{t("game.knownIssues")}</div>
              {p.proton.known_issues.map((issue, i) => (
                <div key={i} className="aa-note aa-pad">
                  · {tx(issue)}
                </div>
              ))}
            </>
          )}
        </div>
      )}

      {tab === "juego" && (
      <Section
        id="archivo"
        title={t("game.file.title")}
        hint={
          info.learning
            ? t("game.file.detecting")
            : info.capture_info
            ? t("game.file.keys", { n: info.capture_info.count })
            : gfxChip[0]
        }
        open={open}
        setOpen={setOpen}
      >
        {info.learning ? (
          <>
            <div className="aa-note aa-pad">
              {t("game.learn.steps")}
            </div>
            <DialogButton className="aa-secondary" disabled={busy || info.running} onClick={doLearnFinish}>
              {info.running ? t("game.learn.closeToFinish") : t("game.learn.done")}
            </DialogButton>
            <DialogButton className="aa-secondary" disabled={busy} onClick={doLearnCancel}>
              {t("common.cancel")}
            </DialogButton>
          </>
        ) : (
          <>
            {info.capture_info && (
              <>
                <Row k={t("game.file.engine")} v={tx(info.capture_info.engine ?? info.capture_info.format)} />
                <div className="aa-code">{info.capture_info.file.split("/").slice(-3).join("/")}</div>
              </>
            )}
            {!info.capture_info && (
              <div className="aa-note aa-pad">
                {binary
                  ? t("game.file.binary")
                  : pending
                  ? t("game.file.notYet")
                  : t("game.file.unknown")}
              </div>
            )}
            {!info.capture_info &&
              (loc?.files.length ? loc.files : loc?.expected.map((f) => ({ file: f, format: t("game.file.missingFormat") })) ?? [])
                .slice(0, 2)
                .map((f) => (
                  <div key={f.file} className="aa-code">
                    {f.file.split("/").slice(-3).join("/")} · {tx(f.format)}
                  </div>
                ))}
            {pr?.captured_at && (
              <DialogButton className="aa-secondary" disabled={busy} onClick={doClearCapture}>
                {t("game.file.clear", { preset: PRESET_LABEL[preset] })}
              </DialogButton>
            )}
            <DialogButton className="aa-secondary" disabled={busy || info.running} onClick={doRescan}>
              {busy ? t("game.file.searching") : t("game.file.search")}
            </DialogButton>
            {!info.capture_info && !binary && (
              <>
                <div className="aa-sub">{t("game.file.notFound")}</div>
                <div className="aa-note aa-pad">
                  {t("game.file.guidedHint")}
                </div>
                <DialogButton className="aa-secondary" disabled={busy} onClick={doLearnStart}>
                  {t("game.file.guidedStart")}
                </DialogButton>
              </>
            )}
          </>
        )}
      </Section>
      )}

      {tab === "perfil" && info.research?.available && (
        <div className="aa-card aa-pane">
          <div className="aa-sub">{t("research.title")}</div>
          {info.research.running ? (
            <div className="aa-note aa-pad">
              {t("research.running")}
            </div>
          ) : (
            <>
              <div className="aa-note aa-pad">
                {info.research.done
                  ? t("research.done", { date: shortDate(info.research.done.at), confidence: tx(info.research.confidence) }) +
                    (info.research.sources?.length
                      ? ` · ${t("research.sources", {
                          list: info.research.sources
                            .map((u) => u.replace(/^https?:\/\/(www\.)?/, "").split("/")[0])
                            .filter((v, i, a) => a.indexOf(v) === i)
                            .join(", "),
                        })}`
                      : "")
                  : t("research.intro", { device: deviceName() })}
              </div>
              <DialogButton className="aa-secondary" disabled={busy} onClick={doResearch}>
                {info.research.done ? t("research.again") : t("research.start")}
              </DialogButton>
            </>
          )}
        </div>
      )}

      {tab === "perfil" && (info.backups.length > 0 || info.can_capture) && (
        <Focusable className="aa-pair" flow-children="horizontal">
          {info.backups.length > 0 && (
            <DialogButton className="aa-secondary" disabled={busy || info.running} onClick={doRestoreGraphics}>
              {t("profile.restoreBackup")}
            </DialogButton>
          )}
          {info.can_capture && (
            <DialogButton className="aa-secondary" disabled={busy || info.running} onClick={doCapture}>
              {t("profile.saveMine")}
            </DialogButton>
          )}
        </Focusable>
      )}

      <div className="aa-foot">{t("footer.onlyThisGame")}</div>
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
  if (!rows.length) return <div className="aa-note">{t("editor.empty")}</div>;
  const anyChanged = rows.some((r) => r.changed);
  return (
    <>
      <div className="aa-note aa-pad">
        {t("editor.hint", { preset: PRESET_LABEL[preset] })}
      </div>
      {rows.map((r) => {
        const sel = r.options.findIndex((o) => same(o.value, r.value));
        return (
          <div key={r.key} className="aa-edit">
            <span className="aa-edit-k">
              {r.changed && <span className="aa-dot" />}
              {tx(r.label)}
            </span>
            <div className="aa-edit-v">
              <Dropdown
                rgOptions={r.options.map((o, i) => ({ data: i, label: tx(o.text) }))}
                selectedOption={sel}
                strDefaultLabel={sel < 0 ? String(r.value).replace(/"/g, "") : undefined}
                menuLabel={tx(r.label)}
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
          {t("editor.reset")}
        </DialogButton>
      )}
    </>
  );
}

// ------------------------------------------------------------- UI pieces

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

function OptimalExtras(props: { appid: number; preset: PresetKey; running: boolean; onDone: () => void; alone?: boolean }) {
  const { appid, preset } = props;
  const [opt, setOpt] = useState<Optimal | null>(null);
  const [ls, setLs] = useState<LearnState | null>(null);
  const [busy, setBusy] = useState(false);
  // Answers for a game or goal no longer shown are dropped (a slow reply must not show another game's table)
  const cur = useRef({ appid, preset });
  cur.current = { appid, preset };
  const load = () => {
    const key = { appid, preset };
    const fresh = () => cur.current.appid === key.appid && cur.current.preset === key.preset;
    getOptimal(appid, preset).then((r) => fresh() && setOpt(r)).catch(() => fresh() && setOpt(null));
    presetsStatus(appid).then((r) => fresh() && setLs(r)).catch(() => fresh() && setLs(null));
  };
  useEffect(load, [appid, preset]);
  useEffect(() => {
    const f = (a: number) => {
      if (a === appid) {
        load();
        props.onDone();
      }
    };
    learnedListeners.add(f);
    return () => {
      learnedListeners.delete(f);
    };
  }, [appid, preset]);
  useEffect(() => {
    if (!ls?.active) return;
    const id = setInterval(
      () => presetsStatus(appid).then((r) => cur.current.appid === appid && setLs(r)).catch(() => {}),
      2000
    );
    return () => clearInterval(id);
  }, [appid, ls?.active]);

  const unknown = opt?.unknown ?? [];
  const stepText = (s: LearnStep, i: number) =>
    s.state === "learned"
      ? t("learn.step.learned")
      : s.state === "not_saved"
      ? t("learn.step.notSaved")
      : i === ls?.step && ls?.active
      ? ls.phase === "loading"
        ? t("learn.phase.loading", { s: ls.left ?? 0 })
        : t(("learn.phase." + (ls.phase || "opening")) as any)
      : t("learn.step.pending");
  const start = async () => {
    setBusy(true);
    const r = await learnPresets(appid).catch(() => ({ ok: false, error: "error" }));
    setBusy(false);
    if (!r.ok) toaster.toast({ title: "SweetSpot", body: t(("learn.err." + (r.error || "error")) as any), duration: 6000 } as any);
    presetsStatus(appid).then(setLs).catch(() => {});
  };

  return (
    <>
      {unknown.length > 0 && (
        <div className={props.alone ? "" : "aa-unk"}>
          <div className="aa-unk-t">{t("optimal.unknownTitle", { n: unknown.length })}</div>
          <div className="aa-note">{unknown.map((u) => tx(u)).join(", ")}. {t("optimal.unknownKept")}</div>
        </div>
      )}
      {ls?.active ? (
        <>
          <div className="aa-sub">{t("learn.activeTitle")}</div>
          <Notice tone="info">{t("learn.dontTouch", { n: ls.steps?.length ?? 0 })}</Notice>
          {(ls.steps || []).map((s, i) => (
            <div key={s.word} className="aa-row">
              <span className="aa-row-k">{t("learn.quality", { q: tx(s.word) })}</span>
              <span className="aa-row-v">{stepText(s, i)}</span>
            </div>
          ))}
          <DialogButton className="aa-secondary" onClick={() => presetsCancel(appid).then(load)}>
            {t("learn.cancel")}
          </DialogButton>
        </>
      ) : ls?.result && ls.result !== "learned" && ls.result !== "cancelled" ? (
        <>
          <Notice tone="warn">{t("learn.failed")}</Notice>
          <div className="aa-note">{t("learn.manual")}</div>
          {ls.possible && (
            <DialogButton className="aa-secondary" disabled={busy || props.running} onClick={start}>
              {t("learn.retry")}
            </DialogButton>
          )}
        </>
      ) : ls?.possible && (unknown.length > 0 || props.alone) ? (
        <>
          <div className="aa-note">{t("learn.why")}</div>
          <Notice tone="info">{t("learn.opensCloses")}</Notice>
          <DialogButton className="aa-primary" disabled={busy || props.running} onClick={start}>
            {t("learn.button")}
          </DialogButton>
          <div className="aa-row"><span className="aa-row-k">{t("learn.saves")}</span><span className="aa-row-v">{t("learn.saves.v")}</span></div>
          <div className="aa-row"><span className="aa-row-k">{t("learn.settings")}</span><span className="aa-row-v">{t("learn.settings.v")}</span></div>
          <div className="aa-row"><span className="aa-row-k">{t("learn.cancelRow")}</span><span className="aa-row-v">{t("learn.cancelRow.v")}</span></div>
          {props.running && <div className="aa-status">{t("status.closeGame")}</div>}
        </>
      ) : null}
    </>
  );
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
let lastTab: TabKey = "perfil"; // remembered while Steam is running
const TABS: [TabKey, string][] = [
  ["perfil", t("tab.profile")],
  ["energia", t("tab.power")],
  ["medir", t("tab.measure")],
  ["juego", t("tab.game")],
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
.aa-diff-head,.aa-diff{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,.75fr) minmax(0,1.1fr);gap:6px;align-items:center}
.aa-diff-head{font-size:10.5px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:#8b929a;padding-bottom:2px;line-height:1.25}
.aa-diff-head span:last-child{text-align:right}
.aa-diff{padding:6px 0;border-top:1px solid #2f333c;font-size:12px;color:#8b929a}
.aa-diff-k{min-width:0}
.aa-unk{border-top:1px solid #2f333c;padding-top:6px;display:flex;flex-direction:column;gap:4px}
.aa-unk-t{font-size:12px;font-weight:600;color:#c7cbd1;margin-top:4px}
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
  if (!pdcInstalled()) return; // pending Panel writes: kept for when it comes back (native TDP does not use pending writes)
  const pend = (await getTdpPending().catch(() => ({}))) as Record<string, TdpPending>;
  const e = pend[String(appid)];
  if (!e) return;
  const key = pdcKey(appid) || e.key;
  for (let i = 0; i < 20; i++) {
    // Panel registers the active game a few seconds after launch
    await new Promise((r) => setTimeout(r, 2000));
    if (e.fps ? await pdcWriteAuto(key, e.fps, e.watts) : await pdcWriteTdp(key, e.watts)) {
      await setTdpPending(appid, null, null);
      toaster.toast({
        title: "SweetSpot",
        body: t("toast.tdp.pushed", {
          game: appName(appid),
          what: e.fps ? t("tdp.what.auto", { fps: e.fps }) : `${e.watts} W`,
        }),
        icon: <AllyIcon size={28} />,
      } as any);
      return;
    }
  }
}

// Samples 3 s of FPS every 30 s while the game is in the foreground and sends it to the backend (per-session log).
const sampling = new Set<number>();
async function sampleSession(appid: number) {
  if (sampling.has(appid)) return;
  sampling.add(appid);
  try {
    await new Promise((r) => setTimeout(r, 60000)); // let the initial loading pass
    while ((Router as any).RunningApps?.some((a: any) => Number(a.appid) === appid)) {
      if (!labState().running && Number((Router as any).MainRunningApp?.appid) === appid) {
        // 4 s of FPS with our own reader (Panel as fallback)
        const f = await fpsWindows(appid, 4);
        let avg: number | null = null;
        if (f.length >= 4) {
          f.sort((a, b) => a - b);
          avg = f.reduce((a, b) => a + b, 0) / f.length;
          await addFps(appid, avg, f[0], f.length).catch(() => {});
        }
        // In-game warnings: suggestions only, tapping opens SweetSpot on the game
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
  if (kind === "notice") {
    // At launch (first time: getting to know it; later: goal and state) and after the first close
    let d: any = {};
    try {
      d = JSON.parse(detail);
    } catch {}
    const open = () => {
      lastTab = "perfil";
      Navigation.Navigate(`/library/app/${appid}`);
      setTimeout(openAllyTab, 400);
    };
    const show = (title: string, body: string, duration = 5000) =>
      toaster.toast({ title, body, icon: <AllyIcon size={28} />, duration, onClick: open } as any);
    if (d.kind === "learning") show("SweetSpot", t("notice.learning", { game: name }), 7000);
    else if (d.kind === "first_close") show("SweetSpot", t("notice.firstClose", { game: name }), 8000);
    else if (d.kind === "status") {
      void (async () => {
        let w: number | null = d.watts ?? null;
        if (w == null) w = await pdcTdp(appid).then((p) => (p?.own ? p.watts : null)).catch(() => null);
        const goal = d.preset ? PRESET_LABEL[d.preset as PresetKey] ?? d.preset : null;
        const parts = [d.fps ? `${d.fps} FPS` : null, w ? `${w} W` : null].filter(Boolean).join(" · ");
        if (goal && d.ok) show(`${name} · ${goal} ✓`, parts || t("notice.optimized"));
        else show(name, goal ? t("notice.notOptimizedGoal", { goal }) : t("notice.notOptimized"));
      })();
    }
    return;
  }
  if (kind === "learn_cmd") {
    // "Learn this game": the backend asks Steam to open or close the game (closing through Steam lets it save)
    try {
      if (detail === "run") SteamClient.Apps.RunGame(String(appid), "", -1, 100);
      else SteamClient.Apps.TerminateApp(String(appid), false);
    } catch (e) {
      console.error("SweetSpot learn_cmd", e);
    }
    return;
  }
  if (kind === "learned") {
    let d: any = {};
    try {
      d = JSON.parse(detail);
    } catch {}
    learnedListeners.forEach((f) => f(appid));
    toaster.toast({
      title: "SweetSpot",
      body:
        d.result === "learned"
          ? t("learn.toast.ok", { game: name, n: d.known ?? 0 })
          : d.result === "cancelled"
          ? t("learn.toast.cancelled", { game: name })
          : t("learn.toast.fail", { game: name }),
      icon: <AllyIcon size={28} />,
      duration: 8000,
    } as any);
    return;
  }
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
      title: d.ok ? t("event.research.ok", { game: name }) : t("event.research.fail", { game: name }),
      body: d.ok
        ? t("event.research.body", { n: d.presets, confidence: d.confidence })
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
      title: t("event.crash.title", { game: name }),
      body:
        d.dur != null && d.dur < 120
          ? t("event.crash.bodySec", { n: d.dur, reasons: (d.reasons ?? []).join("; ") })
          : t("event.crash.bodyMin", { n: Math.round((d.dur ?? 0) / 60), reasons: (d.reasons ?? []).join("; ") }),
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
      title: "SweetSpot",
      body: t("event.detected", { game: name, detail }),
    });
  } else if (kind === "status") {
    let d: any = {};
    try {
      d = JSON.parse(detail);
    } catch {}
    const label = PRESET_LABEL[d.preset as PresetKey] ?? t("event.status.yourProfile");
    const ok = d.by === "ok" || d.by === "game";
    const open = () => {
      Navigation.Navigate(`/library/app/${appid}`);
      setTimeout(openAllyTab, 400);
    };
    const v = {
      label,
      kept: d.kept,
      total: d.total,
      n: d.total - d.kept,
      list: d.changed?.length ? ` (${d.changed.map((x: string) => tx(x)).join(", ")})` : "",
    };
    const listOf = (xs?: string[]) => (xs?.length ? ` (${xs.map((x) => tx(x)).join(", ")})` : "");
    // "kept" only when SweetSpot knows the game's settings; otherwise only the file is known to be unchanged
    const sure = d.confidence === "checked" || d.confidence === "learned";
    const one = (n: number) => (n > 1 ? "other" : "one");
    const body =
      d.by === "game"
        ? t(`event.status.byGame${d.game_dropped ? "Dropped" : ""}.${one(d.n_game)}`, { ...v, n: d.n_game, list: listOf(d.game) })
        : ok
        ? t(sure ? "event.status.ok" : "event.status.okUnchanged", v)
        : d.by === "user"
        ? t(`event.status.changed.${one(d.n_menu)}`, { ...v, n: d.n_menu })
        : t(`event.status.outside.${one(d.n_outside)}`, { ...v, n: d.n_outside, list: listOf(d.outside) });
    toaster.toast({
      title: `${ok ? "✓" : "⚠"} ${name}`,
      body,
      icon: <AllyIcon size={28} />,
      duration: ok ? 4000 : 8000,
      onClick: open,
    } as any);
  } else if (kind === "changed") {
    toaster.toast({
      title: "SweetSpot",
      body: t("event.changed", { game: name }),
    });
  }
}


// ------------------------------------------------------------- custom icon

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

// ------------------------------------------------- own tab in the Quick Access menu

const ALLY_TAB_ID = 7331;

// Only adds and removes its own tab. It does not touch the menu's render function: when it was replaced, two copies
// of the plugin (e.g. after a rename) chained unloaded code and Steam froze.
//
// Decky rebuilds the menu's plugin tabs only when their number changes, so after an update (tab removed and added
// again) Steam keeps the panel it built from the previous version until it restarts. The tab therefore mounts
// QamHost, which renders whichever version registered last in window[QAM_UI] and re-renders when a new one does.
const QAM_UI = "__sweetspotQamUi";

function QamHost() {
  const [, bump] = useState(0);
  useEffect(() => {
    const f = () => bump((n) => n + 1);
    window.addEventListener(QAM_UI, f);
    return () => window.removeEventListener(QAM_UI, f);
  }, []);
  const C: typeof Content = (window as any)[QAM_UI]?.Content ?? Content;
  return <C />;
}

function addQamTab(): boolean {
  const hook = (window as any).__TABS_HOOK_INSTANCE;
  if (!hook?.add) return false;
  (window as any)[QAM_UI] = { Content };
  window.dispatchEvent(new Event(QAM_UI)); // panels already on screen switch to this version
  hook.removeById?.(ALLY_TAB_ID);
  hook.add({
    id: ALLY_TAB_ID,
    title: <div className={staticClasses.Title}>SweetSpot</div>,
    icon: <AllyIcon size={24} />,
    content: (
      <div style={{ padding: "0 12px" }}>
        <QamHost />
      </div>
    ),
  });
  return true;
}

function removeQamTab() {
  if ((window as any)[QAM_UI]?.Content === Content) delete (window as any)[QAM_UI];
  (window as any).__TABS_HOOK_INSTANCE?.removeById?.(ALLY_TAB_ID);
}

function openAllyTab() {
  try {
    Navigation.OpenQuickAccessMenu(ALLY_TAB_ID as any);
  } catch {
    Navigation.OpenQuickAccessMenu();
  }
}

// ------------------------------------------------- button on the game page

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
    ? t("common.optimize")
    : "SweetSpot";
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
  setBackendLang(lang).catch(() => {});
  const listener = addEventListener<[kind: string, appid: number, detail: string]>("ally_event", onAllyEvent);
  const libraryPatch = patchLibraryApp();
  // The tab is added once Decky has mounted its Quick Access menu hook
  let tries = 0;
  const timer = setInterval(() => {
    if (addQamTab() || ++tries > 30) clearInterval(timer);
  }, 500);
  return {
  name: "SweetSpot",
  titleView: <div className={staticClasses.Title}>SweetSpot</div>,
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
