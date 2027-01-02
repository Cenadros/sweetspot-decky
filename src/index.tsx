import { steamPerfStart, steamPerfStop, steamPerfTrial, steamPerfWant } from "./steamperf";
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
import { Fragment, useEffect, useRef, useState } from "react";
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
import { orIf, readFps, whileOn } from "./lab";
import { fullCharge, hoursText, type Battery } from "./battery";
import { claim, liveLimit, powerOrder, powerView } from "./power";
import { lang, locale, setDynamic, t, tx } from "./i18n";
import { CAPS_CSS, CapsCard, Eval, heldParts, optimizeLabel, partList, stateLabel, stateLines } from "./caps";
import { applyFpsCap, FpsOutcome } from "./fpscap";
import * as O from "./optimize";
import { rateNote, topFps } from "./rate";
import { UPDATE_CSS, UpdateCard, UpdateFooter, UpdateToggle, checkUpdates } from "./updates";
import { resetSteamTabs } from "./qamTabs";
import * as M from "./measure";
// The AI proposal in force is named on the game and its values marked, even with the research turned off (design 24)
import { DiagnosisRow } from "./diagnosisui";
import { AdvancedSettings, AiLegend, AiMark, ProposalChip, RS_CSS, ResearchCard, forgetOutcome, researchEvent } from "./researchui";
import { reloadOn } from "./research";
import { loadGame, perGame, WAIT_MS } from "./loads";
import { look } from "./look";
import { Another, another, looks, readsOf, orUnsteady, Unsteady, steady, strays } from "./looks";
import { order } from "./order";
import { refusedText } from "./refused";
import { improveCard } from "./improve";
import { attempts } from "./attempts";
import { firstScreen, justUnder, ofThis, wattsFrom, type Said } from "./firstscreen";
import { lowerTo } from "./lower";
import { ordersOn, orElse, Refused, type Orders } from "./orders";
import { steamGameId } from "./gameid";
import { TRIAL_CSS, TrialCard, TrialNotice, Trial, trialEvent, tt, useTrial } from "./trialui";
import {
  FaCheck,
  FaChevronDown,
  FaExclamationTriangle,
  FaInfoCircle,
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
  tdp_tuned?: boolean; // the power limit learned from sessions
  tdp_new?: boolean; // ... just learned, not applied yet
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
  refresh_min?: number | null; // the least Steam can set it to, on a screen without variable refresh rate
  res_low: [number, number];
  res_native: [number, number];
  tdp_backend: "asus-armoury" | "steam" | "lenovo" | null;
  apu: "amd" | "intel";
  known: boolean;
}

// Display names of the devices bundled profiles can be made for
/** Name for texts about this handheld (the Ally X, where the lab was built, until the device is known). */
const deviceName = () => deviceCache?.name ?? "ROG Ally X";
/** Steam owns the power limits here (Steam Deck): SweetSpot only recommends the watts. */
const steamTdp = (dev: Device | null) => dev?.tdp_backend === "steam";

interface GameInfo {
  appid: number;
  error?: string;
  unsteady?: boolean; // it wouldn't stay the same game while it was read: nothing else comes (src/looks.ts, steady)
  whose?: string; // which game a shortcut opened when these data were read: sent back with what's worked out from them
  eval?: Eval | null; // what SweetSpot can do here and the game's state, decided by the backend
  goal?: string;
  gfx_pending?: string | null;
  gfx_stale?: boolean; // what waits for the close isn't what would be written now: it won't be, and today's is offered
  proposals?: Record<string, string>; // what Optimize would write for each goal, by fingerprint: sent back with the order
  profile: Profile | null;
  protondb: { tier?: string; trendingTier?: string; total?: number; confidence?: string } | null;
  backups: Backup[];
  backups_keep?: number;
  can_apply_graphics: boolean;
  gfx_manual?: boolean;
  gfx_gave_up?: boolean;
  can_capture: boolean;
  research?: import("./research").GameResearch;
  capture_info: { file: string; format: string; engine: string | null; method: string; count: number } | null;
  learning: boolean;
  running: boolean;
  known_locations?: { source: string; version: string; files: { file: string; format: string }[]; expected: string[]; registry: string[] };
  last_applied?: { preset: string; at: string; total: number; verified: number | null; confidence?: string } | null;
  diffs?: Record<
    string,
    { label: string; now: string; new: string; changed: boolean; manual?: boolean; game?: boolean; tuned?: boolean;
      ai?: boolean }[]
  >;
  /** Learned from sessions, per goal (docs/USER_JOURNEY.md, "Learning from sessions") */
  tune?: Record<string, { watts?: number; inherited?: "context" | "before" | "fps"; dir?: "up" | "down" | "undo" | "back"; note?: { kind: "cause_pending" | "cpu_limited" | "cant_reach"; via?: "check"; label?: string; base?: number; after?: number; avg?: number; target?: number; fps?: number; goal?: string } }>;
  /** The in-game FPS warning of the session still open (main.py, _live_warnings) */
  live?: { kind: "fps"; avg: number; target: number; fps: number | null; near?: number | null; nolimit: boolean } | null;
  situation?: { situation: "bateria" | "enchufado" | "tv"; prefs: Record<string, string>; suggest: PresetKey | null };
  /** Spanish → UI-language map for this game's profile/setting text (empty in Spanish). */
  i18n?: Record<string, string>;
}

// --------------------------------------------------------------- backend

const getGame = callable<[appid: number, fresh?: boolean], GameInfo>("get_game");
const setBackendLang = callable<[lang: string], string>("set_lang");
// FPS limit (gamescope): the backend sets it when the game opens and removes it when it closes
type PanelState = { state: "optimized" | "improve" | "not_optimized" | "learning" | "to_learn"; goal: string; fps?: number | null; auto?: boolean; todo: number; known: number; total: number };
const setPanelState = callable<[appid: number, state: PanelState & { whose?: string }], boolean>("set_panel_state"); // false: it was of the game the shortcut opened before
// What only the panel can see (Panel de Control's power limit) in; the game's state, decided by the backend, out
// Values, never conclusions: the backend compares them and stamps them with the goal and FPS target they belong to
type Obs = { power?: { backend: string | null; writable?: boolean; owner?: string | null;
  current?: number | null; own?: boolean; auto?: boolean; fps?: number | null; suggest?: number | null } };
const gameStateCall = callable<[appid: number, obs: Obs & { whose?: string }], Eval | null>("game_state");
// Decimals in the UI locale
const dec = (n: number | null | undefined) => (n == null ? "—" : n.toLocaleString(locale, { maximumFractionDigits: 1 }));
// Number as-is, with a decimal comma in Spanish
const getDevice = callable<[], Device>("get_device");
let deviceCache: Device | null = null;
/** The player's goals (docs/USER_JOURNEY.md, "Words"). */
const GOALS: PresetKey[] = ["bateria", "equilibrado", "calidad"];
type Backup = { stamp: string; at: number | null; kind: "optimize" | "restore"; preset: string | null; original: boolean };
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
  target?: number | null;
};
type Regress = { preset: string; fps_before: number; fps_after: number; w_before: number; w_after: number; build: string };
type SesGroup = { n: number; min: number; fps: number | null; w: number | null; pct_h?: number | null; rows: { at: string; fps: number }[] };
type Sessions = {
  presets: Record<string, SesAgg>;
  live: {
    preset: string; min: number; samples: number; target?: number | null;
    fps?: number | null; low?: number | null; w?: number | null; temp?: number | null; tmax?: number | null;
  } | null;
  group?: SesGroup | null;
  history?: HistItem[];
  regress?: Regress | null;
};
type CrashRec = { at: string; dur: number; tool: string | null; short: boolean; reasons: string[] };
type Crashes = {
  last: CrashRec | null;
  works: { tool: string; min: number; at: string } | null;
  bad_tools: Record<string, number>;
  history: CrashRec[];
};
const setSessionTool = callable<[appid: number, tool: string, launch: string], boolean>("set_session_tool");
const researchListeners = new Set<(appid: number) => void>();

// ----- The Optimal column and "Learn this game" (the game writes its own presets; see main.py _learn_plan)
type OptimalRow = { key: string; label: string; yours_text: string; optimal_text: string; ok: boolean };
/** A setting without a known optimal and why it is left alone (advisor/optimal.py, why_untouched) */
type Untouched = { label: string; group: "inactive" | "taste" | "unclear"; off: boolean };
type Optimal = { ok: boolean; rows: OptimalRow[]; unknown: string[]; untouched?: Untouched[]; known?: number; total?: number };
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
const learnedListeners = new Set<(appid: number) => void>();
type LiveWarn = { kind: string; title: string; body: string };
const liveCheck = callable<[appid: number, fps: number | null, unsaid: string[]], LiveWarn[]>("live_check");
const addFps = callable<[appid: number, avg: number, low: number, n: number, source: string], boolean>("add_fps");


type TdpPending = { key: string; watts: number; fps?: number | null; tried?: boolean; undecided?: boolean; for?: Partial<O.Asked> };
/** What waits for Power Control for a game, whatever it was accepted for; and its end, only if it's still that very one. */
const tdpPendingEntry = callable<[appid: number], O.Waiting | null>("tdp_pending_entry");
const tdpPendingTried = callable<[appid: number, entry: O.Waiting], boolean>("tdp_pending_tried");
const panelLeft = callable<[appid: number, limit: { watts: number; fps: number | null }], boolean>("panel_left");
const panelIntent = callable<[appid: number, limit: { watts: number; fps: number | null } | null], boolean>("panel_intent");
/** What waits, to be written now over the limit that's there; decided whole by the backend, with one look. */
const tdpPendingNow = callable<[appid: number, live: ReturnType<typeof liveLimit>], { order: O.Waiting | null; why?: "unknown" | "theirs" }>("tdp_pending_now");
const tdpPendingDone = callable<[appid: number, entry: O.Waiting], boolean>("tdp_pending_done");
const hasLaunchOriginal = callable<[appid: number], boolean>("has_launch_original");
const listCustomTools = callable<[], string[]>("list_custom_tools");
const gameStatus = callable<
  [appid: number],
  { has_profile: boolean; last_applied: { preset: string; at: string; verified: number | null; total: number } | null;
    eval?: Eval | null }
>("game_status");
interface EditorRow {
  key: string;
  label: string;
  value: any;
  options: { value: any; text: string }[];
  changed: boolean;
}

const pause = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
/** What's on screen right now, for an operation that began earlier (its own values are the ones it was pressed with). */
const onScreen: { appid: number | null; whose?: string; preset: string; fps: number | null; draft: boolean } = { appid: null, preset: "", fps: null, draft: false };
/** An order wasn't for the game the shortcut opens now, or that isn't known: said as what it is, and never as done. */
const sayRefused = (o: Orders) =>
  void toaster.toast({ title: "SweetSpot", body: refusedText(o.refused() ?? { why: "unknown", kept: [], maybe: true }) });
const oneAtATime = O.once(); // Optimize, Restore and "Lower to N FPS" of a game, never two at once
const launchAsked = launchMerge.asking(); // the launch options asked for that Steam hasn't been seen with yet

// ------------------------------------------------------------ Steam (internal)

declare const SteamClient: any;
const PANEL_SAVED = "sweetspot:panel-saved";
const steamPerfReady = callable<[], boolean>("steam_perf_ready");
declare const appStore: any;

/** Target game: the running one or, if none, the game page open in the library. */
function steamAppId(): number | null {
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

// "2026-12-14 17:54" → "14/12 17:54"
/** "DD/MM HH:MM" (how applies are stored) in the UI language. */

/** "6 of 8 kept" only when SweetSpot knows the game's settings (checked or learned); otherwise "file unchanged". */

function shortDate(s: string): string {
  const m = /^\d{4}-(\d{2})-(\d{2}) (\d{2}:\d{2})/.exec(s);
  if (!m) return s;
  return lang === "es" ? `${m[2]}/${m[1]} ${m[3]}` : `${m[1]}/${m[2]} ${m[3]}`;
}

// "Today, 18:52" / "Yesterday, 21:10" / "14 Dec, 20:54"
function copyDate(at: number | null): string {
  if (at == null) return "";
  const d = new Date(at * 1000);
  const hm = d.toLocaleTimeString(lang === "es" ? "es-ES" : "en-GB", { hour: "2-digit", minute: "2-digit" });
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(new Date()) - day(d)) / 86400000);
  if (diff === 0) return t("copies.today", { time: hm });
  if (diff === 1) return t("copies.yesterday", { time: hm });
  const date = d.toLocaleDateString(lang === "es" ? "es-ES" : "en-GB", { day: "numeric", month: "short" }).replace(".", "");
  return t("copies.date", { date, time: hm });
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

// ------------------------------------------------------------------- UI

function Content() {
  const [appid, setAppid] = useState<number | null>(steamAppId());
  const appidRef = useRef<number | null>(null); // the game that's drawn; null: the list
  appidRef.current = appid;
  // The game the panel is on: Steam's, or with none there (it was closed, back at Home) the one that's still drawn. What's loaded or answered is for it
  const currentAppId = () => steamAppId() ?? appidRef.current;
  const [info, setInfo] = useState<GameInfo | null>(null);
  const [details, setDetails] = useState<{ compat: string; launch: string } | null>(null);
  const [customTools, setCustomTools] = useState<string[]>([]);
  const [launchSaved, setLaunchSaved] = useState(false);
  const [presetIdx, setPresetIdx] = useState(1);
  const [busy, setBusy] = useState(false);
  const working = busy || (!!appid && oneAtATime.busy(appid)); // also one started before the panel was drawn again
  const [nUnknown, setNUnknown] = useState(0);
  // The panel's state, sent to the backend for the library label, the game list and the launch notice
  const panelSent = useRef("");
  const sendLook = useRef(looks()).current;
  const shownWhose = useRef<string | undefined>(undefined); // whose data are on screen
  const [panelToSend, setPanelToSend] = useState<{ appid: number; whose?: string; s: PanelState | null; obs: Obs; epoch: number; attempt: number } | null>(null);
  // Each pick of a priority or a target is an attempt: what's asked or loaded in an earlier one isn't shown (attempts.ts)
  const [, redraw] = useState(0);
  const tries = useRef(attempts(() => redraw((x) => x + 1))).current;
  const unanswered = useRef<string | null>(null); // what this drawing has on screen with no answer of its own
  unanswered.current = null;
  useEffect(() => tries.see(unanswered.current));
  useEffect(() => tries.stop, []);
  const [ev, setEv] = useState<Eval | null>(null); // the backend's answer for the game on screen
  // Each look keeps something: the panel's state, what it sees, and that an improvement is in place. With no game in Steam, what comes of the one still drawn
  // is shown, but only the player's own picks are looked at there, once each. Once its page is open again (or the game is, that may have changed its limit),
  // nothing's looked at with what was read or held back at Home: it's all read anew (readAnew, till it is)
  const atHome = steamAppId() === null;
  const lookedAt = useRef<typeof panelToSend>(null);
  const readAnew = useRef<boolean | "asked">(false);
  const [backTick, setBackTick] = useState(0); // the poll sees the game's back, with that still to be read
  const homes = useRef(0); // moves while it's at Home: a reading that began before then may be of another moment, though it ends with a route
  let askedAnew = false; // by this very drawing: the menu opened, or its page back, in the same one doesn't ask for the same again
  useEffect(() => {
    if (atHome) homes.current++;
    if (!atHome && readAnew.current) {
      if (appid === null || currentAppId() !== appid) return; // you're elsewhere by now
      setPanelToSend(null);
      if (readAnew.current === "asked") return;
      readAnew.current = "asked";
      setPdcLoaded(null);
      askedAnew = true;
      return loadAlone(appid);
    }
    if (!panelToSend || panelToSend === lookedAt.current) return;
    if (atHome && (!tries.picked(panelToSend.attempt) || lookedAt.current?.attempt === panelToSend.attempt)) return void (readAnew.current = true);
    lookedAt.current = panelToSend;
    const k = JSON.stringify(panelToSend);
    if (k === panelSent.current) return;
    panelSent.current = k;
    const id = panelToSend.appid;
    const whose = panelToSend.whose;
    const attempt = panelToSend.attempt;
    // (an answer that comes late, or that's of the game the shortcut opened before, shows and announces nothing: looks.ts)
    void sendLook({ appid: id, whose }, async () => (panelToSend.s ? setPanelState(id, { ...panelToSend.s, whose }) : null), () => gameStateCall(id, { ...panelToSend.obs, whose }), {
      current: currentAppId,
      shown: () => shownWhose.current,
      ev: (e) => { if (tries.is(attempt)) setEv(e); },
      saved: (a) => window.dispatchEvent(new CustomEvent(PANEL_SAVED, { detail: a })),
      again: (a) => reload(a),
    });
  }, [panelToSend, atHome, backTick]); // settings SweetSpot doesn't know how to optimize yet (OptimalExtras)
  const [open, setOpen] = useState<string | null>("cambios");
  const [userPicked, setUserPicked] = useState(false);
  const [pdc, setPdc] = useState<PdcTdp | null>(null);
  const [pdcLoaded, setPdcLoaded] = useState<number | null>(null); // the game whose power data have arrived
  const [pdcPending, setPdcPending] = useState<TdpPending | null>(null);
  const [measured, setMeasured] = useState<PdcMeasured | null>(null);
  const [battery, setBattery] = useState<Battery | null>(null);
  const [ses, setSes] = useState<Sessions | null>(null);
  const [crashes, setCrashes] = useState<Crashes | null>(null);
  const [tab, setTabState] = useState<TabKey>(lastTab);
  const setTab = (t: TabKey) => {
    lastTab = t;
    setTabState(t);
  };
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
  const [, setTdpDraft] = useState<number | null>(null);
  // The FPS target while it is being saved: a number, null (Automatic FPS) or undefined (nothing pending)
  const [fpsDraft, setFpsDraft] = useState<number | null | undefined>(undefined);
  const fpsTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const fpsSeq = useRef(0);
  const fpsHold = useRef(0); // the slider's, in attempts.ts
  const fpsKept = useRef(0); // the last move known to be kept, or that no older one may undo
  const dropFpsDraft = () => {
    clearTimeout(fpsTimer.current); // another game: a draft of the previous one is dropped
    fpsSeq.current++;
    setFpsDraft(undefined);
  };
  useEffect(dropFpsDraft, [appid]);
  const visit = useRef({}); // another one each time the panel comes to a game, also on coming back to it, and each time it's seen to be closed
  /** For what opens something by itself once it's answered, called as it's asked for: gives whether the panel is still on this drawing's game, and hasn't left it nor been closed since */
  const onVisit = (mine = visit.current) => () => visit.current === mine && currentAppId() === appid;
  // Another game, by its id or because the shortcut opens another one: what was chosen and shown belonged to the previous one
  const forgetGame = () => {
    visit.current = {};
    pdcSeq.current++; // and what's still being read of it is dropped, though you come back to it
    setNUnknown(0);
    setTdpDraft(null);
    setUserPicked(false); // the profile choice belonged to the previous game
    tries.game();
    // Panel, battery and measurement data belong to the previous game: clear them until the new ones arrive
    setPdc(null);
    setPdcLoaded(null);
    setPdcPending(null);
    setMeasured(null);
    setBattery(null);
    setSes(null);
    setCrashes(null);
  };

  // Only the newest read shows: an older one of the same game may answer later, and it's dropped. (One that fails still
  // answers, with nothing. If Power Control never answers the newest, there's nothing new till the next load)
  const pdcSeq = useRef(0);
  const reloadPdc = async (id: number) => {
    const seq = ++pdcSeq.current, began = steamAppId() === null ? -1 : homes.current;
    setPdcLoaded(null); // nothing is told to the backend from an old look while a new one is on its way
    const whose = shownWhose.current;
    // everything of the game's says whose view it's for: of another one by now, none of it is shown, and get_game's is asked for again
    let stray = false;
    const read = readsOf(look, whose);
    const none = (e: unknown) => { stray = stray || e instanceof Another; return null; };
    const [t, pend, toks] = await Promise.all([pdcTdp(id), read<TdpPending | null>("tdp_pending_shown")(id).catch(none), pdcLaunchTokens(id)]);
    const [m, b, se, cr] = await Promise.all([
      t ? pdcMeasured(id, t.min) : Promise.resolve(null),
      read<Battery>("get_battery")(id).catch(none),
      read<Sessions>("get_sessions")(id).catch(none),
      read<Crashes>("get_crashes")(id).catch(none),
    ]);
    if (seq !== pdcSeq.current || currentAppId() !== id || shownWhose.current !== whose) return; // arrived late: read again since, or you are already on another game
    if (stray) return strayed.met(id, whose);
    readAnew.current = began !== homes.current || steamAppId() === null;
    setPdc(t);
    setPdcLoaded(id);
    setPdcPending(pend ?? null);
    setPdcTokens(toks);
    setMeasured(m);
    setBattery(b);
    setSes((prev) => (se && !se.group && prev?.group ? { ...se, group: prev.group } : se));
    setCrashes(cr);
  };

  // Only the newest load of the game on screen is shown: an older answer arriving late (a research that ended, a
  // proposal discarded, switching games and back) never brings back what was there before
  const loads = useRef(perGame()).current;
  useEffect(() => loads.stop, []);
  const [unsteady, setUnsteady] = useState<string | null>(null); // it couldn't be loaded, or it can't be told which game it is: why
  const reload = (id: number, fresh = false, attempt = tries.now(), goals = tries.telling(id)) =>
    loadGame(loads, { game: (a, f) => steady(() => getGame(a, f), () => pause(1000)), details: getAppDetails, tools: listCustomTools, saved: hasLaunchOriginal,
      // (what was on screen stays; with nothing on it, it's said instead of waiting for ever: the backend's own words only if they're for the player)
      lost: (e) => setUnsteady((e instanceof Unsteady && e.message) || t("panel.failed")),
      late: () => { setUnsteady(t("panel.failed")); asked.current = null; setAgain(false); } },
      currentAppId, id, fresh, // fresh ("Check again"): no look reused
      ({ g, d, tools, saved }) => applyGame(id, fresh, g, d, tools, saved, attempt, goals))
      .catch(orUnsteady(() => {})); // (whoever asked goes on; any other failure is one for them too)
  /** For those that wait for nothing: what fails is already said */
  const loadAlone = (id: number, fresh?: boolean) => void reload(id, fresh).catch((e) => console.error("SweetSpot: it couldn't be loaded", e));
  const reloadRef = useRef(reload);
  reloadRef.current = reload;
  // "Try again", with nothing else on screen: its button stays till that load ends or takes too long, so that the pad's focus has where to be; pressed again meanwhile, it
  // asks for nothing more. However it fails, it can be pressed again; on another game it's another one's (asked.current is dropped)
  const [again, setAgain] = useState(false);
  const asked = useRef<object | null>(null);
  const retry = (load: () => Promise<unknown>) => {
    if (asked.current || appidRef.current !== appid) return;
    const mine = (asked.current = {});
    openedSince.current = false;
    setAgain(true);
    void load().catch((e) => console.error("SweetSpot: it couldn't be loaded", e)).then(() => { if (asked.current === mine) asked.current = null, setAgain(false); });
  };
  const [cameBack, setCameBack] = useState(0); // loaded again because something was another game's: the rest is read again too
  const strayed = useRef(strays((a) => reloadRef.current(a), (a, whose) => currentAppId() === a && shownWhose.current === whose,
    () => setCameBack((n) => n + 1))).current;
  const applyGame = (id: number, fresh: boolean, g: GameInfo, d: Awaited<ReturnType<typeof getAppDetails>>, tools: string[], saved: boolean, attempt: number, goals: number) => {
    const other = another(shownWhose.current, g.whose); // the same id, and another game since
    if (other) {
      forgetGame();
      dropFpsDraft();
      forgetOutcome(id);
    }
    strayed.came(id);
    setDynamic(g.i18n);
    setInfo(g);
    shownWhose.current = g.whose;
    if (other || tries.is(attempt)) setEv(g.eval ?? null); // (looked at before the last pick: that one's own answer is on its way)
    panelSent.current = ""; // the backend looks again with the panel's next observation
    // (userPicked is the one there was when the load began: a pick since then is told by tries, and no load from before it moves the selector, asked anew or not)
    if (other || ((!userPicked || fresh) && tries.mayTell(id, goals))) {
      // The game's priority (remembered; the first time from the situation). An old "Performance" is Battery now.
      const gk = (GOALS.includes(g.goal as PresetKey) ? g.goal : g.goal === "rendimiento" ? "bateria" : "equilibrado") as PresetKey;
      setPresetIdx(PRESETS.indexOf(gk));
    }
    setDetails(d);
    setCustomTools(tools);
    setLaunchSaved(saved);
    reloadPdc(id);
  };
  const infoRef = useRef(info);
  infoRef.current = info;
  const openedSince = useRef(false); // the menu was opened after its first load began

  const qamVisible = useQuickAccessVisible();
  const visibleNow = useRef(qamVisible);
  visibleNow.current = qamVisible;
  // Closed, the panel is still there: what it opened by itself would be over the game. Only being told so counts, as it may not be told that it's open
  useEffect(() => { if (!qamVisible) visit.current = {}; }, [qamVisible]);
  useEffect(() => () => { visit.current = {}; }, []);
  // the controlled trial (block U2.3): its header chip, the Measure card and a refused restore's notice
  const tr = useTrial(appid ?? 0, qamVisible && !!appid && info?.appid === appid, !!info?.running, info?.whose, strayed.met, cameBack);
  // Fallback: the menu visibility notification sometimes does not arrive (e.g. after Steam restarts) and the panel
  // was stuck on the previous game. If the current game changes, it reloads anyway.
  const [switchTick, setSwitchTick] = useState(0);
  useEffect(() => {
    const t = setInterval(() => {
      const id = steamAppId();
      if (id && id !== appidRef.current) setSwitchTick((x) => x + 1);
      if (id === null) homes.current++; // (nothing may be drawn there)
      // (nor as it's back at the same one: only what's drawn asks for it. With the menu closed, it's loaded as it's opened)
      else if (id === appidRef.current && readAnew.current === true && visibleNow.current) setBackTick((x) => x + 1);
    }, 1500);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    // The only reload for a research event (the research card only redraws): its own game, or the one that was
    // blocked by it (busy) or showing one running
    const f = (id: number) => {
      if (appid != null && reloadOn(appid, infoRef.current?.research, id)) loadAlone(appid);
    };
    researchListeners.add(f);
    return () => {
      researchListeners.delete(f);
    };
  }, [appid]);
  useEffect(() => {
    if (!qamVisible && info) return;
    const id = steamAppId();
    setAppid((appidRef.current = id));
    if (!id) return;
    if (id !== appid) {
      setInfo(null);
      shownWhose.current = undefined;
      if (readAnew.current) readAnew.current = "asked"; // (this one's data are asked for right here; till they're in, nothing of the other one's goes out)
      forgetGame();
    }
    // (its first load is still on its way: another isn't asked for beside it, and what's said of it stays. As the menu's opened, it's read again once it's in)
    if (id === appid && !info && loads.pending(id)) openedSince.current = qamVisible || openedSince.current;
    else {
      openedSince.current = false;
      setUnsteady(null);
      asked.current = null;
      setAgain(false);
      if (id !== appid || !askedAnew) loadAlone(id, id !== appid); // (two at once of the same: only the last one counts, and if it failed the other's was lost)
    }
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
  useEffect(() => {
    if (!appid || !info || !openedSince.current) return;
    openedSince.current = false;
    loadAlone(appid);
  }, [info]);

  if (!appid) return <GameList />;

  if (!info && unsteady !== null) {
    return (
      <PanelSection title={appName(appid)}>
        <PanelSectionRow><div className="aa-note">{unsteady}</div></PanelSectionRow>
        <PanelSectionRow><DialogButton onClick={() => retry(() => reload(appid, true))}>{t(again ? "common.retrying" : "m3.retry")}</DialogButton></PanelSectionRow>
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
  // The game's FPS target: the player's number, or with Automatic FPS the priority's
  const fpsUser: number | null = (info as any).fps_target ?? null;
  // Automatic FPS, from the backend and nowhere else: the one in use, the game's reference or the priority's
  const autoOf = (info as any).auto_fps?.[preset] as { fps: number; from: string } | undefined;
  const autoFps = autoOf?.fps ?? null;
  const recFps = O.fpsTarget(fpsUser, autoFps, preset, ev && { goal: (ev as any).goal, fps: (ev as any).config?.fps_limit?.recommended });
  Object.assign(onScreen, { appid, whose: info.whose, preset, fps: recFps, draft: fpsDraft !== undefined });
  const fpsShown: number | null = fpsDraft !== undefined ? fpsDraft : fpsUser; // the switch and slider while saving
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

  // The power limit: decided by the backend (one proposal), shown and written from here on as it comes (src/power.ts)
  const power = powerView(((ev as any)?.proposal ?? (info as any).proposal)?.[preset]?.parts.power, pdc, pdcPending);
  const { rec: recTdp, auto: useAuto, now: curW, todo: tdpTodo } = power;

  // Applies a profile's graphics (if the game is closed) and TDP in one step
  // The game's FPS limit = its target (null removes it)
  const capOk = !!(info as any)?.fps_cap?.available;
  // Accepted is not applied: the outcome says whether Steam confirmed this value, will write it when the game opens,
  // hasn't confirmed it yet with the game open, or refused (src/fpscap.ts)
  const autoNow = pdc?.own && pdc.auto ? pdc.targetFps : null;
  /** Power Control's Auto-TDP target once the power part is done: the new one if it went through, else what it had. */
  const autoTarget = (pw: O.Result | undefined, asked: number | null) =>
    pw && (pw.state === "applied" || pw.state === "pending") ? asked : autoNow;
  /** Whether something pressed on this drawing can begin: its game is still the one on screen, and Steam isn't on another one that the panel hasn't
   * noticed yet (with none, the panel stays on this one). Only asked at the start: what has begun ends, for its own game */
  const begins = () => onScreen.appid === appid && onScreen.whose === info.whose && (currentAppId() ?? appid) === appid;
  /** Open now, by what Steam says: closed since the panel looked, no close is left to come that would write what's queued for it; opened since, nothing's to be written yet.
   * If Steam doesn't say, or fails, as the panel looked. Being wrong writes nothing early: apply_graphics waits till the backend sees it closed */
  const openNow = (): boolean => {
    try {
      return (Router as any).RunningApps?.some((a: any) => Number(a.appid) === appid) ?? !!info.running;
    } catch {
      return !!info.running;
    }
  };
  const doFpsCap = async (fps: number | null, o: Orders, asked: O.Asked | null = null, pt: number | null = autoNow): Promise<FpsOutcome> => {
    if (!capOk) return "failed";
    // With Panel's Auto-TDP, never limit below its target: Panel would raise the watts needlessly
    const want = fps != null && pt && fps < pt ? pt : fps;
    return applyFpsCap({
      setFpsCap: (id, f) => o<boolean>("set_fps_cap")(id, f, asked),
      readConfig: async (id) => ((await gameStatus(id)).eval?.config as any)?.fps_limit,
      sleep: (ms) => new Promise((r) => setTimeout(r, ms)),
    }, appid, want, !!info.running);
  };
  // Optimize: graphics (now if the game is closed, at its close if it's open), power limit and FPS limit, at once.
  // apply_graphics keeps a copy of the game's settings first.
  // Only what the backend says can run now; the result names what was applied, what waits for the close and what failed
  // Power: written, then read back; saved for the launch when the game isn't open (src/optimize.ts)
  // still: the game's page may have changed (the order is still for its own game), but not its priority or FPS target
  const still = (goal: PresetKey, fps: number | null) => () =>
    onScreen.appid !== appid || (onScreen.whose === info.whose && onScreen.preset === goal && onScreen.fps === fps && !onScreen.draft);
  // mine: what's written becomes SweetSpot's. Not when the player only moves the target of an Auto-TDP of theirs
  const powerDeps = (o: Orders, asked: O.Asked, on: () => boolean, mine = true): O.PowerDeps => {
    let native = false, op: ReturnType<typeof panelWrite> | null = null; // whose it was written to: read back from the same, never from whoever is there afterwards
    return {
    write: async (id, w, fps) => {
      const now = await O.within(pdcTdp(id), null); // as it is now: the game may have opened or closed since the panel looked
      if (!now) return false;
      {
        const stands = await O.within(orElse(o<boolean | "unknown">("asked_stands")(id, asked, now.native ? null : liveLimit(now)), false), null).catch(() => null);
        if (stands !== true) return stands === false ? "changed" : "unsent"; // not known isn't "yes"
      }
      native = !!now.native;
      if (!now.running && !now.native) {
        const kept = await O.within(orElse<any>(o("set_tdp_pending")(id, now.key, w, fps, asked), "changed"), "unknown" as const);
        if (kept === "changed") return "changed";
        return kept === "unknown" ? "unknown" : kept === false ? false : "later";
      }
      const took = await O.writeNow({ entry: tdpPendingEntry, done: o<boolean>("tdp_pending_done") }, id, async (turn) => {
        // its turn may have taken a while to come: what the player left since isn't written
        const live = () => turn() && on();
        if (!live() || (await orElse(o<boolean>("view_stands")(id), false)) !== true || !live()) return false;
        return native ? !fps && (await o<boolean>("set_native_tdp")(id, w, asked).catch(() => false)) === true : (op = panelWrite(id, now.key, w, fps, live, mine, o)).write();
      });
      if (took !== true) return took;
      return now.native && !now.running ? "later" : true; // SweetSpot's own limit with the game closed is only saved
    },
    read: async (id) => {
      const now = await pdcTdp(id);
      if (!now || !!now.native !== native) return null;
      await op?.seen(now);
      if (now.native) return { watts: now.held ?? null, fps: null, waiting: !!now.waiting };
      return now.own ? { watts: now.watts, fps: now.auto ? now.targetFps : null } : { watts: null, fps: null };
    },
    sleep: pause,
    };
  };
  const sayResult = (rs: O.Result[], game: string) => {
    const said = O.say(rs).map((s) =>
      t(s.key as any, { game, parts: partList(s.parts), why: s.why === "result.changed" ? t("result.changed") : s.why || partList(s.parts) }) +
      (s.why === "result.changed" && s.key !== "caps.result.none" ? ` ${cap1(t("result.changed"))}.` : ""));
    if (said.length) toaster.toast({ title: "SweetSpot", body: said.join(" ") });
  };
  // Optimize: graphics (now if the game is closed, at its close if it's open), power limit and FPS limit, at once.
  // apply_graphics keeps a copy of the game's settings first.
  // Only what the backend says can run now; the result names what was applied, what waits and what failed
  const doOptimize = () => oneAtATime(appid, async () => {
    if (fpsDraft !== undefined || unloaded) return; // a new FPS target is being saved, or its data are on their way: what's on screen isn't for it yet
    // the evaluation is of another game, priority or target, or this was pressed on a drawing that isn't there any more: its parts aren't this one's
    if (evStale || !begins() || !still(preset, recFps)()) return;
    setBusy(true);
    const parts = ev?.state.actions.find((a) => a.id === "optimize")?.parts ??
      ([...(info.can_apply_graphics && nChanged > 0 ? ["graphics"] : []), ...(tdpTodo ? ["power"] : []),
        ...(capTodo ? ["fps_limit"] : [])] as O.Part[]);
    const asked: O.Asked = { goal: preset, target: recFps, w: recTdp };
    const o = ordersOn(order, info.whose);
    try {
      const rs = await O.runOptimize({
        setGoal: (id, g) => orElse<boolean | "changed">(o<boolean>("set_game_goal")(id, g), "changed"),
        applyGraphics: (...a) => orElse<{ ok: boolean; code?: string; error?: string }>(o<{ ok: boolean; code?: string; error?: string }>("apply_graphics")(...a), { ok: false, code: "moved_on" }),
        queueGraphics: (...a) => orElse<boolean | "changed" | "closed">(o<boolean | "changed" | "closed">("queue_graphics")(...a, true), "changed"),
        graphicsAsAsked: (...a) => orElse<{ ok: boolean; code?: string; error?: string }>(o<{ ok: boolean; code?: string; error?: string }>("graphics_as_asked")(...a), { ok: false, code: "moved_on" }),
        record: (...a) => orElse(o("record_apply")(...a), false),
        power: powerDeps(o, asked, still(preset, recFps)), still: still(preset, recFps), open: openNow,
        limit: (_id, fps, _running, pw) => doFpsCap(fps, o, { goal: preset, target: recFps }, autoTarget(pw, useAuto ? recFps : null)),
      }, {
        appid, goal: preset, target: recFps, seen: info.proposals?.[preset] ?? null, running: !!info.running, parts,
        graphics: !!info.can_apply_graphics && nChanged > 0, waiting: !!info.can_apply_graphics && !!info.gfx_pending,
        power: powerOrder(power),
        fps: capOk ? recFps : null,
      });
      if (o.refused() !== null) sayRefused(o); // (with what had been kept by then)
      else sayResult(rs, appName(appid));
    } catch (e) {
      console.error("SweetSpot optimize", e);
      toaster.toast({ title: "SweetSpot", body: t("common.error") });
    } finally {
      setBusy(false);
      setTdpDraft(null);
      await reload(appid);
    }
  });
  const doPickGoal = async (k: PresetKey) => {
    if (!begins()) return;
    const was = { idx: presetIdx, picked: userPicked };
    setUserPicked(true);
    setPresetIdx(PRESETS.indexOf(k));
    const o = ordersOn(order, info.whose);
    await tries.pick({
      game: appid,
      save: () => o<boolean>("set_game_goal")(appid, k),
      refused: () => o.refused() !== null,
      here: () => currentAppId() === appid && shownWhose.current === info.whose,
      say: () => (o.refused() !== null ? sayRefused(o) : void toaster.toast({ title: "SweetSpot", body: t("common.error") })),
      undo: () => {
        setPresetIdx(was.idx); // it wasn't kept: the one there was, or the game's own once its data come
        setUserPicked(was.picked);
        return reload(appid, true);
      },
      back: () => currentAppId() === appid && shownWhose.current === undefined,
      look: () => reload(appid, true),
    });
    // Graphics or limits accepted for the previous priority are only written if the player goes back to it before then
    // (the backend checks it when it writes them); Optimize accepts this one's
  };
  const doFpsTarget = (fps: number | null) => {
    if (!begins()) return;
    setFpsDraft(fps);
    clearTimeout(fpsTimer.current);
    const seq = ++fpsSeq.current;
    const id = appid;
    const was = fpsHold.current;
    const whose = info.whose;
    const settled = () => { if (fpsSeq.current === seq) setFpsDraft(undefined); }; // a newer move keeps its own draft
    const hold = (fpsHold.current = tries.hold(() => {
      if (fpsSeq.current !== seq) return;
      settled(); // it was never told whether it was kept: the one that is, once it's loaded
      toaster.toast({ title: "SweetSpot", body: t("common.error") });
      loadAlone(id);
    }));
    tries.release(was); // (a newer move is the one waited for)
    tries.begin();
    const o = ordersOn(order, info.whose);
    // the slider moves one FPS at a time: saved once it stops
    fpsTimer.current = setTimeout(async () => {
      const saved = await o<boolean>("set_fps_target")(id, fps).catch(() => false);
      if (o.refused() !== null) sayRefused(o);
      else if (!saved) toaster.toast({ title: "SweetSpot", body: t("common.error") }); // the control goes back to the one kept
      else if (seq > fpsKept.current) {
        // Kept: it's the game's target from now on, and no longer a draft, however long its data take. What was known is of the one before (unloaded)
        fpsKept.current = seq;
        setInfo((i) => (i && currentAppId() === id && shownWhose.current === whose && i.whose === whose ? { ...i, fps_target: fps, unloaded: true } as GameInfo : i));
        if (fpsSeq.current === seq) {
          settled();
          tries.begin();
          tries.release(hold);
        }
      }
      try {
        await reload(id);
      } finally {
        settled();
        tries.release(hold);
      }
    }, fps == null ? 0 : 600);
  };
  // "Lower to N FPS" from a card: target and the game's FPS limit at once, no debounce (no window where they differ).
  // With Power Control's Auto-TDP its FPS target moves too, or it would hold the limit at the old one.
  const doLowerNow = (fps: number, card = false) => oneAtATime(appid, async () => {
    if (!begins()) return;
    const o = ordersOn(order, info.whose);
    clearTimeout(fpsTimer.current);
    const seq = ++fpsSeq.current;
    setFpsDraft(fps);
    fpsKept.current = seq;
    const hold = tries.hold();
    tries.release(fpsHold.current); // (the slider's, dropped)
    tries.begin();
    setBusy(true);
    try {
      // the in-game card goes once this is really on its way (after the rest: the panel may be on another game when it's answered)
      if (card) await o("dismiss_live")(appid).catch(() => {});
      // (the priority too: it's the one on screen the limits are accepted for, and an old game may have none saved)
      const asked: O.Asked = { goal: preset, target: fps };
      // the target on screen is this one's own, still being saved: it stands until the slider or the priority move again
      const on = () => onScreen.appid !== appid || (onScreen.whose === info.whose && onScreen.preset === preset && fpsSeq.current === seq);
      const rs = await lowerTo(o, appid, preset, fps,
        !(pdc?.own && pdc.auto) ? null
          : !power.known ? async () => ({ part: "power", state: "failed", reason: "no_answer" }) // whose it is isn't known
          : () => O.savePower(powerDeps(o, power.mine ? asked : { ...asked, over: liveLimit(pdc) }, on, power.mine), appid, pdc.watts, fps),
        capOk ? (pw) => doFpsCap(fps, o, asked, autoTarget(pw, fps)) : null);
      if (!rs) {
        if (o.refused() !== null) sayRefused(o);
        else toaster.toast({ title: "SweetSpot", body: t("common.error") });
        return; // the limits go with the target: without it, they stay as they were
      }
      const bad = rs.filter((x) => x.state === "failed");
      if (o.refused() !== null) sayRefused(o);
      else if (bad.length) sayResult(bad, appName(appid)); // what works shows by itself in the card
    } finally {
      setBusy(false);
      try {
        await reload(appid);
      } finally {
        if (fpsSeq.current === seq) setFpsDraft(undefined);
        tries.release(hold);
      }
    }
  });
  // After a restore the FPS limit of SweetSpot's goes too: said if it couldn't be asked
  const restoring = async (o: Orders, what: Promise<{ ok: boolean; error?: string }>) => {
    const r = await what.catch((e) => ({ ok: false, error: String(e) }));
    if (o.refused() !== null) return sayRefused(o); // another game's by now: nothing was put back
    const left = r.ok && capOk && (await doFpsCap(null, o).catch((): FpsOutcome => "failed")) === "failed";
    if (o.refused() !== null) return sayRefused(o); // since then: with what was put back
    toaster.toast({
      title: "SweetSpot",
      body: r.ok ? [t("toast.gfx.restored"), left ? t("caps.line.notApplied", { parts: partList(["fps_limit"]) }) : ""].filter(Boolean).join(". ")
        : r.error ?? t("common.error"),
    });
  };
  const doRestoreMine = () => {
    const o = ordersOn(order, info.whose); // (whose the dialog is, whatever's on screen as it's accepted)
    showModal(
      <ConfirmModal
        strTitle={t("v8.restore")}
        strDescription={t("v8.restore.desc", { game: appName(appid) })}
        strOKButtonText={t("v8.restore")}
        strCancelButtonText={t("common.cancel")}
        bDestructiveWarning
        onOK={() => oneAtATime(appid, async () => {
          await restoring(o, o<{ ok: boolean; error?: string }>("restore_last")(appid));
          await reload(appid);
        })}
      />
    );
  };

  const doRestoreCopy = (b: Backup) => {
    const when = copyDate(b.at);
    const o = ordersOn(order, info.whose);
    showModal(
      <ConfirmModal
        strTitle={t(b.original ? "copies.confirm.titleOriginal" : "copies.confirm.title", { when: when.charAt(0).toLowerCase() + when.slice(1) })}
        strDescription={
          <>
            <div>{t(b.original ? "copies.confirm.bodyOriginal" : "copies.confirm.body", { game: appName(appid), when: when.charAt(0).toLowerCase() + when.slice(1) })}</div>
            <div style={{ marginTop: 8 }}>{t("copies.confirm.what")}</div>
          </>
        }
        strOKButtonText={t("copies.restore")}
        strCancelButtonText={t("common.cancel")}
        bDestructiveWarning
        onOK={() => oneAtATime(appid, async () => {
          await restoring(o, o<{ ok: boolean; error?: string }>("restore_backup")(appid, b.stamp));
          await reload(appid);
        })}
      />
    );
  };

  // ----- actions

  /** Right before something the panel does itself in Steam: the view's game is still the one there. If not, it's said and loaded again. */
  const stands = async (): Promise<boolean> => {
    const o = ordersOn(order, info.whose);
    if ((await o<boolean>("view_stands")(appid).catch(() => false)) === true) return true;
    if (o.refused() !== null) sayRefused(o);
    else toaster.toast({ title: "SweetSpot", body: t("common.error") });
    await reload(appid);
    return false;
  };
  /** One order by itself: what it answers, or null when it wasn't for the game there is now (said, and loaded again). */
  const press = async <T,>(o: Orders, name: string, ...args: unknown[]): Promise<T | null> => {
    try {
      return await o<T>(name)(appid, ...args);
    } catch (e) {
      if (!(e instanceof Refused)) throw e;
      sayRefused(o);
      await reload(appid);
      return null;
    }
  };
  /** An order that failed, not that it was refused (that's said by press): said as its game's, as the panel may be on another by now, and never as done. It isn't given again */
  const sayFailed = (o: Orders) => (e: unknown): null => {
    console.error("SweetSpot: an order failed", e);
    if (o.refused() === null) toaster.toast({ title: "SweetSpot", body: `${appName(appid)}: ${t("common.error")}` });
    return null;
  };
  /** The game's launch options, one press at a time and with the buttons off; said if it wasn't for the game there is now. Loaded again once it's over. */
  const onLaunch = async (f: (o: Orders, steam: launchMerge.Live) => Promise<string | null>) => {
    if (launchAsked.ended() || oneAtATime.busy(appid)) return; // (a button of a plugin that has gone does nothing)
    const o = ordersOn(order, info.whose);
    setBusy(true);
    try {
      await oneAtATime(appid, async () => {
        const steam = launchAsked.listen(appid, (said) => SteamClient.Apps.RegisterForAppDetails(appid, said));
        try {
          const body = await f(o, steam);
          if (body) toaster.toast({ title: "SweetSpot", body });
        } catch (e) {
          if (o.refused() !== null) sayRefused(o);
          else toaster.toast({ title: "SweetSpot", body: t("common.error") });
        } finally {
          steam.stop();
        }
      });
    } finally {
      setBusy(false);
    }
    await reload(appid);
  };

  const doProton = async () => {
    if (!p?.proton) return;
    const target = p.proton.use ? rec : "";
    if (!(await stands())) return;
    SteamClient.Apps.SpecifyCompatTool(appid, target);
    toaster.toast({ title: "SweetSpot", body: t("toast.compat", { tool: toolLabel(target) }) });
    await reload(appid);
  };

  const doLaunch = () => onLaunch(async (o, steam) => {
    if (!(await launchAsked.clear(appid, steam))) return t("toast.launch.unconfirmed");
    if (!(await steam.until(() => true, 5000))) return t("toast.launch.not_now"); // (not said isn't having none: that would be kept as the player's)
    const now = steam.now();
    if (now === null) return t("toast.launch.not_now");
    const m = launchMerge.merge(now, recLaunch, knownLaunch, pdcTokens);
    if (launchMerge.alike(m.value, now)) return t(m.unreadable || m.conflicts.length ? "toast.launch.not_added" : "toast.launch.already"); // nothing to keep nor write
    const copy = () => O.within(o<launchMerge.Copy | null>("launch_original")(appid), undefined);
    const before = await copy();
    if (before === undefined || (await O.within(o<boolean>("save_launch_original")(appid, now), null)) !== true) return t("common.error");
    if (steam.now() !== now) {
      const mine = before === null ? await copy() : null; // nothing's written: a copy made just now would say later what they no longer had
      if (mine?.text === now) await O.within(o<boolean>("drop_launch_original")(appid, mine.id), null);
      return t("toast.launch.not_now");
    }
    if (!(await launchAsked.put(appid, m.value, steam, (x) => SteamClient.Apps.SetAppLaunchOptions(appid, x)))) return t("toast.launch.unconfirmed");
    return t(m.conflicts.length ? "toast.launch.applied_partly" : "toast.launch.applied") + (m.kept.length ? ` · ${t("toast.launch.kept", { n: m.kept.length })}` : "");
  });

  const doRestoreLaunch = () => onLaunch(async (o, steam) => {
    const r = await launchMerge.launchBack({
      copy: () => o<launchMerge.Copy | null>("launch_original")(appid), drop: (id) => o<boolean>("drop_launch_original")(appid, id), refused: (e) => e instanceof Refused,
      steam, known: knownLaunch, protect: pdcTokens, clear: () => launchAsked.clear(appid, steam),
      put: (to) => { o.perhaps(); return launchAsked.put(appid, to, steam, (x) => SteamClient.Apps.SetAppLaunchOptions(appid, x)); },
    });
    return r === "none" ? null : t(`toast.launch.${r === "done" ? "restored" : r === "not_now" ? "back_not_now" : r}`);
  });

  const doCapture = () => {
    const o = ordersOn(order, info.whose);
    const run = async () => {
      const r = await press<{ ok: boolean; error?: string; count?: number }>(o, "capture_preset", preset);
      if (!r) return;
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
    if (!(await press(ordersOn(order, info.whose), "clear_capture", preset))) return;
    toaster.toast({ title: "SweetSpot", body: t("toast.capture.cleared", { preset: PRESET_LABEL[preset] }) });
    await reload(appid);
  };

  const doRescan = async () => {
    const o = ordersOn(order, info.whose);
    setBusy(true);
    try {
      await press(o, "forget_detection").catch(sayFailed(o));
      await reload(appid); // (failed too: it may have been done, and only its answer lost)
    } catch (e) {
      console.error("SweetSpot: it couldn't be loaded", e);
    } finally {
      setBusy(false);
    }
  };

  const doLearnStart = async () => {
    const r = await press<{ ok: boolean; error?: string }>(ordersOn(order, info.whose), "learn_start");
    if (!r) return;
    if (!r.ok) toaster.toast({ title: "SweetSpot", body: r.error ?? t("common.error") });
    await reload(appid);
  };
  const doLearnFinish = async () => {
    const o = ordersOn(order, info.whose);
    setBusy(true);
    const r = await press<{ ok: boolean; error?: string; count?: number }>(o, "learn_finish").catch(sayFailed(o)).finally(() => setBusy(false));
    if (!r) return void (o.refused() === null && loadAlone(appid)); // (failed: it may have been done, and only its answer lost)
    toaster.toast({
      title: "SweetSpot",
      body: r.ok ? t("toast.learn.found", { n: r.count }) : r.error ?? t("common.error"),
    });
    await reload(appid);
  };
  const doLearnCancel = async () => {
    if (await press(ordersOn(order, info.whose), "learn_cancel")) await reload(appid);
  };

  // ----- render

  const tier = info.protondb?.tier;
  const loc = info.known_locations;
  const binary = !info.capture_info && !!loc?.files.length && loc.files.every((f) => f.format === "binario");
  const pending = !info.capture_info && !binary && !info.gfx_gave_up && !!loc?.expected.length;
  const gfxChip: [string, Tone] = info.capture_info
    ? [t("chip.gfx.detected"), "ok"]
    : binary
    ? [t("chip.gfx.binary"), "warn"]
    : pending
    ? [t("chip.gfx.playOnce"), "info"]
    : [t("chip.gfx.notFound"), "muted"];

  const diff = (pr && info.diffs?.[preset]) || []; // a captured preset (the player's saved settings) too
  const nChanged = diff.filter((r) => r.changed).length;
  const capTodo = capOk && recFps != null && (info as any).fps_cap?.value !== recFps;

  // ===== The v8 panel: state of the game for its goal (docs/USER_JOURNEY.md, "States")
  const gRows = diff.filter((r) => !r.manual);
  const gTodo = gRows.filter((r) => r.changed);
  const gOk = gRows.filter((r) => !r.changed);
  const gManual = diff.filter((r) => r.manual);
  // rows: a table to show; learn: settings found but their values not known yet; learning: file not found yet;
  // none: graphics SweetSpot can't change
  const gState: "rows" | "learn" | "learning" | "none" =
    gRows.length > 0 ? "rows" : info.capture_info ? "learn" : pending ? "learning" : "none";
  const gManualOnly = gState === "learn" && !!info.gfx_manual;
  const rev = `${info.last_applied?.at ?? ""} ${gTodo.length} ${cameBack}`;
  const gfxQueued = !!info.running && info.gfx_pending === preset && !info.gfx_stale;
  const nTodo = (gfxQueued ? 0 : gTodo.length) + (tdpTodo ? 1 : 0) + (capTodo ? 1 : 0);
  const optimizedNow = nTodo === 0 && !gfxQueued && (gState === "rows" || gState === "none" || gManualOnly);
  const nKnown = gRows.length;
  const sesNow = ses?.presets?.[preset] && ses.presets[preset].min >= 5 ? ses.presets[preset] : null;
  const charge = fullCharge(battery, preset); // an estimate; null: not known, and no figure's shown
  // Everything left to change was just learned from the player's sessions: an improvement, not a fault
  const improve =
    !optimizedNow && nTodo > 0 && !gfxQueued && !capTodo && gTodo.every((r) => r.tuned) && (!tdpTodo || !!pr?.tdp_new);
  // The target's kept, but the game's data (its graphics, what was learned) are still of the one before, though the backend's answer may not be: nothing's
  // applied nor offered by them till they're loaded, now or as the menu is opened again
  const unloaded = !!(info as any).unloaded;
  const note = unloaded ? undefined : info.tune?.[preset]?.note;
  // it missed its target and why isn't known ("cpu_limited": the same note as kept by earlier versions)
  const pendingCause = note?.kind === "cause_pending" || note?.kind === "cpu_limited";
  const tuneDir = info.tune?.[preset]?.dir;
  const improving = improveCard({ only: tdpTodo && !gTodo.length, dir: tuneDir, note, fps: recFps, watts: recTdp, now: curW, dec });
  const live = info.live?.kind === "fps" ? info.live : null;
  const liveHere = live && live.target === recFps ? live : null; // (the session may be of another priority)
  // what the backend said of another priority or target isn't said of this one while its own answer comes
  const evNow = fpsDraft === undefined && !unloaded ? ofThis(ev, info.whose, preset, recFps) : null; // of what's on screen: another priority's or target's isn't
  const evStale = !!ev && (fpsDraft !== undefined || unloaded || !ofThis(ev, info.whose, preset, recFps));
  /** A limit's row is ticked only if the backend says it's there: the figure here is of what was asked for, that may still be waiting */
  const there = (part: "power" | "fps_limit") => evNow?.config?.[part]?.matches === true;
  const waitsOpen = (part: "power" | "fps_limit") => evNow?.config?.[part]?.wait === "open" && <span className="aa-later"> · {t("caps.st.pending")}</span>;
  const gfxOfThis = fpsDraft === undefined && !unloaded; // else the graphics' table is still another target's
  const onView = [appid, info.whose, preset, recFps, fpsDraft].join("|");
  if (evStale) unanswered.current = onView;
  const late = evStale && tries.late(onView);
  const stateChip: [string, Tone] = evStale
    ? [t(late && !working ? "fs.unchecked" : "caps.state.analysing"), "muted"]
    : liveHere && optimizedNow
    ? [t("v10.live.chip", { fps: liveHere.target }), "warn"]
    : ev
    ? [stateLabel(ev.state.code) + (ev.state.code === "optimized" ? ` · ${PRESET_LABEL[preset]} ${recFps ?? ""}`.trimEnd() : ""),
       ev.state.tone as Tone]
    : gManualOnly && !improve
    ? [t("v13.manual.chip"), "muted"] // never "Optimized": its graphics are up to the player
    : optimizedNow
    ? [t("fs.unchecked"), "muted"] // the backend didn't answer: nothing left to change by what's known here isn't "Applied" (the power limit may be missing or waiting, or there may be nothing to apply)
    : improve
    ? [t("v8.state.improve"), "info"]
    : gState === "learning"
    ? [t("v8.state.learning"), "info"]
    : gState === "learn"
    ? [t("v8.state.toLearn"), "info"]
    : [t("v8.state.notOptimized"), "muted"];
  const knownText = nUnknown > 0 && nKnown > 0 ? t("v8.line.known", { k: nKnown, t: nKnown + nUnknown }) : "";
  // With one setting left, which one: easier than finding it in the table
  const oneTodo =
    nTodo !== 1
      ? ""
      : !gfxQueued && gTodo.length === 1
      ? `${tx(gTodo[0].label)}: ${tx(gTodo[0].now)} → ${tx(gTodo[0].new)}`
      : tdpTodo
      ? `${t("v8.power.limit")}: ${curW != null ? `${curW} W` : "—"} → ${recTdp} W`
      : capTodo
      ? `${t("v8.fps.limit")}: ${(info as any).fps_cap?.value ?? "—"} → ${recFps}`
      : "";
  // The FPS of the sessions the backend judged at this target, the last two at most: a priority's average (sesNow) mixes every target it was played at
  const seenFps = evNow?.perf?.seen?.fps;
  const judged = seenFps?.length && seenFps.every((x) => typeof x === "number") ? (seenFps as number[]).reduce((a, b) => a + b, 0) / seenFps.length : null;
  // The target missed: what it does reach (the learning note's average, else those sessions')
  const reachAvg = live
    ? live.near ? Math.min(live.avg, live.near - 1) : live.avg // 59.8 isn't "reaches 60": the card says it doesn't hold it
    : note && (pendingCause || note.kind === "cant_reach") && note.avg
      ? note.avg
      : judged != null && recFps && seenFps!.every((x) => x! < recFps * 0.98) // (one that got there: it isn't said to fall short) performance.MEDIAN_PCT: what "Goal not reached" goes by
      ? judged
      : null;
  const reachText = reachAvg != null ? t("v9.reaches", { n: Math.round(reachAvg) }) : "";
  const stateLine = evStale
    ? [PRESET_LABEL[preset], recFps ? `${recFps} FPS` : ""].filter(Boolean).join(" · ") // (what was applied or reached was said of another one)
    : ev
    ? [[PRESET_LABEL[preset], recFps ? `${recFps} FPS` : "", reachText].filter(Boolean).join(" · "), ...stateLines(ev)]
        .filter(Boolean).join(" · ")
    : optimizedNow
    ? [PRESET_LABEL[preset], recFps ? `${recFps} FPS` : "", reachText, gManualOnly ? t("v13.manual.line") : "", knownText].filter(Boolean).join(" · ")
    : [
        oneTodo || (nTodo ? t(nTodo === 1 ? "v8.line.todo.one" : "v8.line.todo.other", { n: nTodo }) : ""),
        gfxQueued ? t("v8.line.atClose") : "",
        gManualOnly ? t("v13.manual.line") : "",
        knownText,
      ]
        .filter(Boolean)
        .join(" · ");

  // ===== The first screen's summary (src/firstscreen.ts, plan block 08): the goal, the state, what's next and why
  const lower = !live && optimizedNow && (pendingCause || note?.kind === "cant_reach") ? note?.fps ?? null : null;
  const first = firstScreen({
    ev: unloaded ? null : ev, whose: info.whose, goal: preset, fps: recFps, saving: fpsDraft !== undefined, live: liveHere, only: oneTodo, lower, dec, late, working,
    button: evNow && optimizeLabel(evNow), copies: info.backups.length > 0, running: !!info.running,
  });
  const saidOf = (x: Said) => t(x.key as any, x.vars);
  // the details' second part: what isn't changed here, what's the player's own, and the rest of what's known
  const held = evNow ? heldParts(evNow) : [];
  const yours = [pr?.overridden ? t("editor.changedByYou", { n: pr.overridden }) : "", gManual.length ? t("fs.yours.manual", { list: gManual.map((r) => tx(r.label)).join(", ") }) : ""].filter(Boolean);
  const rest = [...(evNow ? stateLines(evNow, ["external", "read_only", "pending", "not_checked"]) : []), knownText ? `${cap1(knownText)}.` : ""].filter(Boolean);
  const from = wattsFrom(((evNow as any)?.proposal)?.[preset]?.parts.power);

  const panelState: PanelState = {
    state: optimizedNow ? "optimized" : improve ? "improve" : gState === "learning" ? "learning" : gState === "learn" && !gManualOnly ? "to_learn" : "not_optimized",
    goal: preset,
    fps: recFps,
    auto: fpsUser == null,
    todo: nTodo,
    known: nKnown,
    total: nKnown + nUnknown,
  };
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
  const doTryTool = async (tool: string) => {
    if (!(await stands())) return;
    SteamClient.Apps.SpecifyCompatTool(appid, tool);
    toaster.toast({
      title: "SweetSpot",
      body: t("toast.tryTool", { game: appName(appid), tool: toolLabel(tool) }),
    });
    await reload(appid);
  };
  const tabMarks: Partial<Record<TabKey, boolean>> = {
    perfil: evStale ? false : ev ? !!optimizeLabel(ev) || ev.state.code === "incomplete" : !optimizedNow && nTodo > 0,
    // only a regression for the priority and FPS target shown in Measure (the backend abstains when unsure)
    medir: !!ses?.regress && (ses.regress as any).goal === preset && (ses.regress as any).target === recFps,
    juego: crashed || !!((p?.proton && !protonOk && !recMissing) || (recLaunch && !launchOk)),
  };

  // pdc data arrive after the game's: send once they're in (a stale value is replaced at the next look)
  // What only the panel sees about the power limit; the backend decides the rest
  const obs: Obs = {
    // Panel de Control installed but not answering: say nothing (unknown), never "no power control"
    ...(!pdc && pdcInstalled()
      ? {}
      : { power: !pdc
          ? { backend: null }
          : { backend: pdc.native ? pdc.backend ?? "helper" : "panel", writable: pdc.writable,
              owner: !pdc.native && !pdc.writable ? "panel" : null,
              current: pdc.watts ?? null, own: !!pdc.own, auto: !!pdc.auto, fps: pdc.auto ? pdc.targetFps : null,
              suggest: measured?.suggest ?? null } }),
  };
  // sent again when the backend's epoch moves: what the panel saw before is old (the power limit may have changed)
  const epoch = ev?.obs_epoch ?? 0;
  // (not while a pick is being saved: it would still answer for the one before)
  const attempt = tries.now();
  // With graphics waiting and the game closed nothing's told of the game, but what's on screen still needs an evaluation of its own
  const quiet = !!info.gfx_pending && !info.running;
  const toSend = { appid, whose: info.whose, s: quiet ? null : panelState, obs, epoch, attempt };
  if (pdcLoaded === appid && (!quiet || evStale) && !tries.saving() && (!panelToSend || JSON.stringify(panelToSend) !== JSON.stringify(toSend)))
    setTimeout(() => setPanelToSend(toSend), 0);

  return (
    <div className="aa-root">
      <style>{CSS + CAPS_CSS + TRIAL_CSS + RS_CSS}</style>

      <div className="aa-head">
        <div className="aa-title">{appName(appid)}</div>
        <div className="aa-chips">
          <Chip tone="muted">{toolLabel(details.compat)}</Chip>
          {tier && <Chip tone="gold">ProtonDB {TIER_LABEL[tier] ?? tier}</Chip>}
          {tab === "medir" && tr.m?.chip ? (
            <Chip tone={tr.m.chip.tone}>{tt(tr.m.chip, appName(appid))}</Chip>
          ) : (
            <Chip tone={stateChip[1]}>{stateChip[0]}</Chip>
          )}
          <ProposalChip research={info.research} applied={!!info.last_applied} />
        </div>
        {tab === "medir" && tr.m?.line ? (
          <div className="aa-state-line">{tt(tr.m.line, appName(appid))}</div>
        ) : (
          // (in Optimize, the summary says it)
          stateLine && !(tab === "perfil" && ev) && <div className="aa-state-line">{stateLine}</div>
        )}
      </div>

      <Tabs tab={tab} setTab={setTab} marks={tabMarks} />
      <UpdateCard />
      {tab !== "medir" && <TrialNotice tr={tr} game={appName(appid)} onOpen={() => setTab("medir")} />}

      {tab === "perfil" && (
        <>
          {ev && (
            <div className="aa-card aa-pane aa-first">
              <div className="aa-sub">{t("fs.title")}</div>
              <div className="aa-first-kv">
                <span>{t("fs.goal")}</span>
                <span>{[PRESET_LABEL[preset], recFps ? t(fpsUser == null ? "fs.goal.auto" : "fs.goal.fps", { fps: recFps }) : ""].filter(Boolean).join(" · ")}</span>
                <span>{t("fs.state")}</span>
                <span>{stateChip[0]}</span>
                <span>{t("fs.next")}</span>
                <b>{saidOf(first.next)}</b>
                <span>{t("fs.why")}</span>
                <span>{first.why.map(saidOf).join(" ")}</span>
              </div>
              <Fold id="datos" title={t("fs.details")} open={open} setOpen={setOpen}>
                {first.checking || !evNow ? (
                  <div className="aa-note">{first.why.map(saidOf).join(" ")}</div>
                ) : (
                  <>
                  {/* (two stops for the pad: a tall one would be passed over in a small window) */}
                  <Focusable className="aa-first-kv aa-first-stop" onActivate={() => {}}>
                    <span>{t("fs.measured")}</span>
                    <span>{first.measured ? `${saidOf(first.measured)} ${t("fs.measured.how", { min: first.seen!.min })}` : t("fs.measured.none")}</span>
                    {first.measured && (
                      <>
                        <span>{t("fs.source")}</span>
                        <span>{t(first.seen!.as_now ? "fs.source.now" : "fs.source.unsure")}</span>
                        <span>{t("fs.age")}</span>
                        <span>{first.seen!.at ? sesDate(first.seen!.at) : t("fs.age.unknown")}</span>
                      </>
                    )}
                    {from && (
                      <>
                        <span>{t("fs.watts")}</span>
                        <span>{saidOf(from)}</span>
                      </>
                    )}
                  </Focusable>
                  {(held.length > 0 || yours.length > 0 || rest.length > 0) && (
                  <Focusable className="aa-first-kv aa-first-stop" onActivate={() => {}}>
                    {held.map(([k, v]) => (
                      <Fragment key={k}>
                        <span>{t("fs.held", { part: k })}</span>
                        <span>{v}</span>
                      </Fragment>
                    ))}
                    {yours.length > 0 && (
                      <>
                        <span>{t("fs.yours")}</span>
                        <span>{yours.join(". ")}</span>
                      </>
                    )}
                    {rest.map((s) => (
                      <span key={s} className="aa-first-all">{s}</span>
                    ))}
                  </Focusable>
                  )}
                  </>
                )}
              </Fold>
            </div>
          )}
          {ev && <CapsCard e={ev} open={open} setOpen={setOpen} />}
          <div className="aa-card aa-pane">
            <div className="aa-goal-h">
              <span className="aa-sub">{t("v8.goal.title")}</span>
              <span className="aa-goal-hint">{t("v8.goal.hint")}</span>
            </div>
            <span className="aa-cap">{t("v9.priority")}</span>
            <Focusable className="aa-goals" flow-children="row">
              {GOALS.map((k) => (
                <Focusable
                  key={k}
                  className={"aa-goalbtn" + (k === preset ? " aa-on" : "")}
                  onActivate={() => doPickGoal(k)}
                  onClick={() => doPickGoal(k)}
                >
                  <b>{PRESET_LABEL[k]}</b>
                  <span>{t(("v9.prio.sub." + k) as any)}</span>
                </Focusable>
              ))}
            </Focusable>
            <div className="aa-note">{t("v9.prio.explain")}</div>
            <ToggleField
              label={t("v9.fps.auto")}
              description={
                fpsShown == null ? t(autoOf?.from === "reference" ? "v9.fps.autoRef" : autoOf?.from === "held" ? "v9.fps.autoHeld" : "v9.fps.autoOn", { fps: autoFps ?? "—" }) : t("v9.fps.autoOff")
              }
              checked={fpsShown == null}
              onChange={(v) => doFpsTarget(v ? null : recFps)}
            />
            {fpsShown != null && (() => {
              const v = fpsShown;
              const rate = rateNote(v, dev, capOk, power.rec == null || !pdc?.writable ? autoNow : null); // (else Optimize writes the target there too)
              const tn = (info.tune as any)?.[preset];
              const learnedAbove = fpsUser != null && !!tn?.inherited && !!(tn?.gfx || tn?.watts); // learning it starts from
              return (
                <>
                  <div className="aa-slider">
                    <SliderField
                      label={t("v9.fps.target")}
                      value={v}
                      min={20}
                      max={topFps(dev, v)}
                      step={1}
                      showValue
                      valueSuffix=" FPS"
                      onChange={(x: number) => doFpsTarget(x)}
                    />
                  </div>
                  {rate ? (
                    <div className="aa-note">{t(rate.key, rate.vars)}</div>
                  ) : learnedAbove && fpsDraft === undefined ? (
                    <div className="aa-note">{t("v9.fps.inherit")}</div>
                  ) : null}
                </>
              );
            })()}
            {optimizedNow && sesNow && ((evNow?.perf?.verdict && judged != null) || sesNow.w != null || charge) && (
              <div className="aa-stats">
                {/* (next to the target only once the backend has judged it) */}
                {evNow?.perf?.verdict && judged != null && <Stat k={t("v8.stat.fps", { t: recFps })} v={dec(judged)} />}
                <Stat k={t("v8.stat.w")} v={sesNow.w != null ? `${dec(sesNow.w)} W` : "—"} />
                {charge && <Stat k={t("v8.stat.hours")} v={`≈ ${hoursText(charge.hours)}`} />}
              </div>
            )}
            {optimizedNow && sesNow && charge && (
              <div className="aa-note">
                {t("v8.stat.hoursNote", { wh: dec(charge.wh), w: dec(charge.w), min: charge.min, goal: PRESET_LABEL[preset] })}
              </div>
            )}
          </div>

          {improve && !unloaded && (
            <div className="aa-card aa-pane aa-improve">
              <span className="aa-sub">{t(improving.title.key, improving.title.vars)}</span>
              <div className="aa-note">
                {t(improving.body.key, improving.body.vars)}
              </div>
            </div>
          )}
          {live && (
            <div className="aa-card aa-pane aa-live">
              <span className="aa-sub">{t("v10.live.title", { fps: live.target })}</span>
              <div className="aa-note">
                {live.fps && live.near
                  ? justUnder(live)
                    ? t("v10.live.bodyUnder", { near: live.near, lower: live.fps })
                    : t("v10.live.bodyNear", { avg: dec(live.avg), near: live.near, lower: live.fps })
                  : live.fps
                  ? t("v10.live.body", { avg: Math.round(live.avg), lower: live.fps })
                  : t("v10.live.bodyNoLower", { avg: Math.round(live.avg) })}
                {live.nolimit ? ` ${t("v10.live.noPower")}` : ""}
              </div>
              {live.fps ? (
                <>
                  <DialogButton
                    disabled={working}
                    onClick={async () => {
                      await doLowerNow(live.fps!, true);
                    }}
                  >
                    {t("v9.lower", { fps: live.fps })}
                  </DialogButton>
                  <div className="aa-note">{t("v10.live.hint")}</div>
                </>
              ) : null}
              <DialogButton
                onClick={async () => {
                  if ((await press(ordersOn(order, info.whose), "dismiss_live").catch(() => false)) !== null) await reload(appid);
                }}
              >
                {t("v10.live.leave")}
              </DialogButton>
              <div className="aa-note">{t("v10.live.leaveHint", { fps: live.target })}</div>
            </div>
          )}
          {!live && optimizedNow && note && pendingCause && (
            <div className="aa-card aa-pane">
              <span className="aa-sub">{t("v8.note.cpu.title")}</span>
              <div className="aa-note">
                {note.via === "check"
                  ? t("v8.note.cpu.bodyCheck", { setting: note.label ?? "", base: dec(note.base), after: dec(note.after), fps: note.target })
                  : t("v8.note.cpu.body", { fps: note.target, avg: Math.round(note.avg ?? 0) })}
              </div>
              {note.fps ? (
                <>
                  <DialogButton disabled={working} onClick={async () => {
                    await doLowerNow(note.fps!);
                  }}>{t("v9.lower", { fps: note.fps })}</DialogButton>
                  <div className="aa-note">{t("v9.lower.hint", { fps: note.fps })}</div>
                </>
              ) : null}
            </div>
          )}
          {!live && optimizedNow && note?.kind === "cant_reach" && (
            <div className="aa-card aa-pane">
              <span className="aa-sub">{t("v8.note.reach.title", { fps: note.target, device: dev?.name ?? "" })}</span>
              <div className="aa-note">
                {note.fps ? t("v9.reach.body", { avg: Math.round(note.avg ?? 0), fps: note.fps }) : t("v9.reach.bodyMin", { avg: Math.round(note.avg ?? 0) })}
              </div>
              {note.fps ? (
                <DialogButton className="aa-primary" disabled={working} onClick={async () => {
                    await doLowerNow(note.fps!);
                  }}>
                  {t("v9.lower", { fps: note.fps })}
                </DialogButton>
              ) : null}
            </div>
          )}

          <div className="aa-card aa-pane" id="aa-gfx-card">
            <div className="aa-goal-h">
              <span className="aa-sub">{t("v8.gfx.title")}</span>
              <span className="aa-goal-hint">
                {gState === "rows"
                  ? gTodo.length
                    ? t("v8.gfx.todo", { n: gTodo.length })
                    : gfxOfThis ? t("v8.gfx.allOk") : ""
                  : gState === "learn" && !gManualOnly
                  ? t("v8.gfx.known", { k: 0, t: nUnknown })
                  : ""}
              </span>
            </div>
            {gState === "learning" && <Notice tone="info">{t("v8.learning.note")}</Notice>}
            {gState === "none" && <Notice tone="warn">{t("v8.noGfx")}</Notice>}
            {gState === "learn" && (
              <OptimalExtras key={info.whose} appid={appid} whose={info.whose} onStray={strayed.met} preset={preset} running={!!info.running} onDone={() => reload(appid)}
                onUnknown={setNUnknown} manual={gManualOnly} rev={rev} open={open} setOpen={setOpen} alone />
            )}
            {gState === "rows" && (
              <>
                {gTodo.length > 0 && (
                  <>
                    <div className="aa-diff-head">
                      <span>{t("v8.col.setting")}</span>
                      <span>{t("diff.now")}</span>
                      <span>{t("v8.col.optimal")}</span>
                    </div>
                    {gTodo.map((r) => (
                      <div key={r.label} className="aa-diff aa-chg">
                        <span className="aa-diff-k">
                          <span className="aa-ico aa-ico-bad" />
                          {tx(r.label)}
                          {r.ai && <AiMark />}
                        </span>
                        <span className="aa-diff-now">{tx(r.now)}</span>
                        <span className="aa-diff-new">
                          {r.game ? t("diff.gameSets") : tx(r.new)}
                          {r.tuned && <span className="aa-later"> · {t("v8.new")}</span>}
                          {gfxQueued && <span className="aa-later"> · {t("v8.atClose")}</span>}
                        </span>
                      </div>
                    ))}
                  </>
                )}
                {gOk.length > 0 && gfxOfThis && (
                  <Fold id="okrows" open={open} setOpen={setOpen}
                    title={t(gOk.length === 1 ? "v8.okCount.one" : "v8.okCount.other", { n: gOk.length })} ok>
                    {gOk.map((r) => (
                      <div key={r.label} className="aa-row">
                        <span className="aa-row-k">
                          {tx(r.label)}
                          {r.ai && <AiMark />}
                        </span>
                        <span className="aa-row-v">{r.game ? t("diff.gameSets") : tx(r.new)}</span>
                      </div>
                    ))}
                  </Fold>
                )}
                {gRows.some((r) => r.ai) && <AiLegend />}
                <OptimalExtras key={info.whose} appid={appid} whose={info.whose} onStray={strayed.met} preset={preset} running={!!info.running} onDone={() => reload(appid)}
                  onUnknown={setNUnknown} rev={rev} open={open} setOpen={setOpen} />
                {gManual.length > 0 && (
                  <Fold id="manual" open={open} setOpen={setOpen} title={t("diff.manualTitle")}>
                    {gManual.map((r) => (
                      <div key={r.label} className="aa-row">
                        <span className="aa-row-k">{tx(r.label)}</span>
                        <span className="aa-row-v">{tx(r.new)}</span>
                      </div>
                    ))}
                  </Fold>
                )}
              </>
            )}
          </div>

          <div className="aa-card aa-pane">
            <span className="aa-sub">{t("v8.power.title")}</span>
            <div className="aa-diff-head">
              <span>{t("v8.col.setting")}</span>
              <span>{t("diff.now")}</span>
              <span>{t("v8.col.optimal")}</span>
            </div>
            {(recTdp != null || power.theirs) && (
              <div className={"aa-diff" + (!pdc || tdpTodo ? " aa-chg" : power.theirs || there("power") ? " aa-ok" : "")}>
                <span className="aa-diff-k">
                  {!pdc || tdpTodo ? <span className="aa-ico aa-ico-bad" /> : (power.theirs || there("power")) && <FaCheck size={11} className="aa-ico" />}
                  {t("v8.power.limit")}
                </span>
                <span className="aa-diff-now">{curW != null ? `${curW} W` : "—"}</span>
                <span className="aa-diff-new">
                  {power.theirs ? t("caps.st.yours") : useAuto ? `Auto · ${power.fps} FPS` : `${recTdp} W`}
                  {pr?.tdp_new && tdpTodo && <span className="aa-later"> · {t("v8.new")}</span>}
                  {!!pdc && !tdpTodo && waitsOpen("power")}
                </span>
              </div>
            )}
            {capOk && (
              <div className={"aa-diff" + (capTodo ? " aa-chg" : there("fps_limit") ? " aa-ok" : "")}>
                <span className="aa-diff-k">
                  {capTodo ? <span className="aa-ico aa-ico-bad" /> : there("fps_limit") && <FaCheck size={11} className="aa-ico" />}
                  {t("v8.fps.limit")}
                </span>
                <span className="aa-diff-now">{(info as any).fps_cap?.value ?? "—"}</span>
                <span className="aa-diff-new">{recFps}{!capTodo && waitsOpen("fps_limit")}</span>
              </div>
            )}
            {recTdp != null && !pdc && (
              <div className="aa-note">
                {pdcInstalled()
                  ? t("energy.pdcNoResponse")
                  : steamTdp(dev)
                  ? t("energy.steamTdp", { w: recTdp, device: dev!.name })
                  : t("energy.noPdc", { w: recTdp })}
              </div>
            )}
            {recTdp == null && !power.theirs && <div className="aa-note">{power.known ? t("v8.power.unknown") : `${t("fs.unchecked")}.`}</div>}
          </div>

          {ev?.state.actions.some((a) => a.id === "recheck") && (
            <div className="aa-card aa-pane">
              <DialogButton disabled={busy} onClick={() => reload(appid, true)}>{t("caps.recheck")}</DialogButton>
              <div className="aa-status">{t("caps.recheckNote")}</div>
            </div>
          )}
          {/* (with an evaluation of something else the button only keeps its place: not its parts, nor what's worked out here when there's none) */}
          {(ev ? !!optimizeLabel(ev) : !optimizedNow) && (
            <div className="aa-card aa-pane">
              <DialogButton className="aa-primary" disabled={working || fpsDraft !== undefined || unloaded || (!ev && nTodo === 0) || evStale} onClick={doOptimize}>
                {busy
                  ? t("profile.applying")
                  : evStale
                  ? t(late && !working ? "fs.unchecked" : "caps.state.analysing")
                  : ev
                  ? optimizeLabel(ev)
                  : improve
                  ? t("v8.improve.apply")
                  : gState === "rows"
                  ? t("v8.optimize")
                  : t("v8.optimizePowerOnly")}
              </DialogButton>
              <div className="aa-status">
                {evStale && !busy
                  ? t(late && !working ? "fs.next.reopen" : "fs.why.checking")
                  : gfxQueued
                  ? t("v8.pendingClose")
                  : improve
                  ? gTodo.length
                    ? t("v8.improve.noteGfx")
                    : t("v8.improve.notePower")
                  : gManualOnly
                  ? t("v13.manual.note")
                  : t("v8.optimize.note")}
              </div>
            </div>
          )}

          {info.can_apply_graphics && pr && !pr.captured_at && (
            <Section id="editor" title={t("editor.title")}
              hint={pr.overridden ? t("editor.changedByYou", { n: pr.overridden }) : PRESET_LABEL[preset]}
              open={open} setOpen={setOpen}>
              <Editor key={info.whose} appid={appid} whose={info.whose} onStray={strayed.met} cameBack={cameBack} preset={preset} onChange={() => reload(appid)} />
            </Section>
          )}
        </>
      )}

      {tab === "medir" && (
        <MeasureTab
          key={info.whose}
          whose={info.whose}
          onStray={strayed.met}
          cameBack={cameBack}
          appid={appid}
          goal={preset}
          goalLabel={PRESET_LABEL[preset]}
          fps={recFps}
          active={qamVisible}
          onCompat={() => setTab("juego")}
          tr={tr}
          running={!!info.running}
        />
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
                <DialogButton className="aa-secondary" disabled={working} onClick={doLaunch}>
                  {t("game.launch.apply")}
                </DialogButton>
              )}
            </>
          )}
          {launchSaved && (
            <DialogButton className="aa-secondary" disabled={working} onClick={doRestoreLaunch}>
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
        title={t("game.adv.title")}
        hint={info.learning ? t("game.file.detecting") : t(info.backups.length ? "game.adv.hint" : "game.adv.hintFile")}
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
            <div className="aa-sub">
              {t("game.file.title")}
              {` · ${info.capture_info ? t("game.file.keys", { n: info.capture_info.count }) : gfxChip[0]}`}
            </div>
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
            {info.backups.length > 0 && (
              <>
                <div className="aa-sub" style={{ marginTop: 8 }}>{t("copies.title")}</div>
                <div className="aa-note aa-pad">{t("copies.intro")}</div>
                {[...info.backups.filter((b) => b.original), ...info.backups.filter((b) => !b.original)].map((b, i) => (
                  <Fragment key={b.stamp}>
                    {i === 1 && <div className="aa-sub">{t("copies.recent")}</div>}
                    <div className={"aa-copy" + (b.original ? " aa-copy-orig" : "")}>
                      <div className="aa-copy-w">
                        <span className="aa-copy-d">{b.original ? t("copies.original") : copyDate(b.at)}</span>
                        <span className="aa-copy-s">
                          {b.original
                            ? [copyDate(b.at), t("copies.beforeSweetSpot")].filter(Boolean).join(" · ")
                            : b.kind === "restore"
                            ? t("copies.beforeRestore")
                            : b.preset && b.preset in PRESET_LABEL
                            ? t("copies.beforeOptimize", { goal: PRESET_LABEL[b.preset as PresetKey] })
                            : t("copies.beforeOptimizeAny")}
                        </span>
                      </div>
                      <DialogButton
                        className="aa-danger aa-copy-btn"
                        disabled={busy || info.running}
                        onClick={() => doRestoreCopy(b)}
                      >
                        {t("copies.restore")}
                      </DialogButton>
                    </div>
                  </Fragment>
                ))}
                {info.running && <div className="aa-note aa-pad">{t("copies.closeGame")}</div>}
                <div className="aa-note aa-pad">{t("copies.keep", { n: info.backups_keep ?? 5 })}</div>
              </>
            )}
          </>
        )}
      </Section>
      )}

      {tab === "perfil" && info.backups.length > 0 && (
        <DialogButton className="aa-danger" disabled={working || info.running} onClick={doRestoreMine}>
          {t("v8.restore")}
        </DialogButton>
      )}

      {tab === "perfil" && (
        <ResearchCard key={info.whose} here={onVisit} appid={appid} whose={info.whose} game={appName(appid)} device={deviceName()} research={info.research}
          applied={!!info.last_applied} busyName={info.research?.busy_other ? appName(info.research.busy_other) : ""}
          reload={() => reload(appid)} />
      )}

      {tab === "perfil" && info.can_capture && (
        <DialogButton className="aa-secondary" disabled={busy || info.running} onClick={doCapture}>
          {t("profile.saveMine")}
        </DialogButton>
      )}

      <div className="aa-foot">{t("footer.onlyThisGame")}</div>
      <UpdateFooter />
    </div>
  );
}

// ------------------------------------------------------------- editor

const same = (a: any, b: any) => JSON.stringify(a) === JSON.stringify(b);

function Editor({ appid, whose, onStray, cameBack, preset, onChange }: {
  appid: number; whose?: string; onStray: (appid: number, whose: string | undefined) => void; cameBack: number; preset: PresetKey; onChange: () => void;
}) {
  // What's on screen: another one each time the game or the priority changes, also on coming back to it. Rows are shown, and changed, only on their own
  const view = useRef({ appid, preset });
  if (view.current.appid !== appid || view.current.preset !== preset) view.current = { appid, preset };
  const here = view.current;
  const [got, setGot] = useState<{ of: typeof here; rows: EditorRow[] } | null>(null);
  const rows = got?.of === here ? got.rows : null;
  const [lost, setLost] = useState<{ of: typeof here; again: boolean } | null>(null); // they couldn't be read: it's said, instead of waiting for ever or showing what may not be there any more
  const reads = useRef(0); // only the newest read counts, whichever answers last
  const again = useRef<number | null>(null); // the read the player asked for that's still to answer
  const alive = useRef(true); // it's still on screen
  const load = () => {
    const of = view.current, n = ++reads.current;
    return readsOf(look, whose)<EditorRow[]>("get_editor")(of.appid, of.preset).then((r) => { if (n === reads.current) setGot({ of, rows: r }), setLost(null); }).catch((e) => {
      if (n !== reads.current) return;
      setLost((x) => x && { ...x, again: false });
      if (e instanceof Another) return onStray(of.appid, whose); // (another game's by now: the data are loaded again, and these rows with them if it's this one after all)
      setGot(null);
      setLost({ of, again: false });
    });
  };
  const edit = async (name: string, ...args: unknown[]) => {
    if (!alive.current || view.current !== here) return; // a menu left open from before: what it was opened on isn't on screen
    const o = ordersOn(order, whose);
    await o(name)(appid, preset, ...args).catch((e) => {
      // (it may have been kept or not: what there is is read again. Said only where it was pressed: anywhere else, also once you're back, it'd seem another's)
      if (!(e instanceof Refused) && alive.current && view.current === here) toaster.toast({ title: "SweetSpot", body: t("common.error") });
    });
    if (o.refused() !== null) sayRefused(o); // these rows are another game's: onChange loads it
    else if (alive.current && view.current.appid === appid && view.current.preset === preset) await load(); // (not of the priority there is now, if it's another)
    onChange();
  };
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  useEffect(() => {
    setGot(null);
    setLost(null);
    load();
  }, [here, cameBack]);
  const retry = () => { // (the button stays till they come, so that the pad's focus has where to be; pressed again meanwhile, it asks for nothing more)
    if (!alive.current || view.current !== here || again.current === reads.current) return;
    setLost({ of: here, again: true });
    const mine = load();
    const n = (again.current = reads.current);
    void mine.finally(() => { if (again.current === n) again.current = null; });
  };
  if (!rows && lost?.of === here)
    return (
      <>
        <div className="aa-note aa-pad">{t("editor.failed")}</div>
        <DialogButton className="aa-secondary" onClick={retry}>{t(lost.again ? "common.retrying" : "m3.retry")}</DialogButton>
      </>
    );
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
                onChange={(o: any) => edit("set_override", r.key, r.options[o.data].value)}
              />
            </div>
          </div>
        );
      })}
      {anyChanged && (
        <DialogButton
          className="aa-secondary"
          onClick={() => edit("clear_overrides")}
        >
          {t("editor.reset")}
        </DialogButton>
      )}
    </>
  );
}

// ------------------------------------------------------------- UI pieces

type Tone = "ok" | "warn" | "info" | "muted" | "gold" | "bad";

function OptimalExtras(props: {
  appid: number;
  whose?: string;
  /** What it reads is another game's by now */
  onStray: (appid: number, whose: string | undefined) => void;
  preset: PresetKey;
  running: boolean;
  onDone: () => void;
  alone?: boolean;
  onUnknown?: (n: number) => void;
  /** Its graphics can be neither optimized nor learned */
  manual?: boolean;
  /** Changes when Optimize writes the graphics: the list is read again */
  rev?: string;
  open: string | null;
  setOpen: (v: string | null) => void;
}) {
  const { appid, preset } = props;
  const read = readsOf(look, props.whose), getOptimal = read<Optimal>("get_optimal"), presetsStatus = read<LearnState>("presets_status");
  // Whose answers they are: the table's is of the game and the priority on screen, the learning's of the game. Another one each time you come to it,
  // so what was read on an earlier visit is never shown
  const game = useRef({ appid, whose: props.whose }), view = useRef({ game: game.current, preset });
  if (game.current.appid !== appid || game.current.whose !== props.whose) game.current = { appid, whose: props.whose };
  if (view.current.game !== game.current || view.current.preset !== preset) view.current = { game: game.current, preset };
  const here = view.current;
  const [gotOpt, setOpt] = useState<{ of: typeof here; r: Optimal | null } | null>(null);
  const [gotLs, setLs] = useState<{ of: typeof here.game; r: LearnState | null } | null>(null);
  const opt = gotOpt?.of === here ? gotOpt.r : null;
  const ls = gotLs?.of === here.game ? gotLs.r : null;
  const [busy, setBusy] = useState(false);
  const optAsked = useRef(0); // only the newest table asked for counts, whichever answers last
  // The learning is also looked at every so often, maybe faster than it answers: each look counts if none asked later has answered, and it was
  // asked for since the last time that something could have changed (from)
  const lsAsked = useRef({ n: 0, from: 0, shown: 0 });
  const askLs = (since: boolean, failed?: (e: unknown) => void) => { // failed: with none, one that fails takes nothing away
    const of = view.current.game, q = lsAsked.current, n = ++q.n;
    if (since) q.from = n;
    const put = (r: LearnState | null) => (n < q.from || n < q.shown ? false : (q.shown = n, setLs({ of, r }), true));
    presetsStatus(of.appid).then(put).catch((e) => { if (failed && put(null)) failed(e); });
  };
  const load = () => {
    const of = view.current, n = ++optAsked.current;
    const lost = (e: unknown) => void (e instanceof Another && props.onStray(of.game.appid, props.whose));
    const put = (r: Optimal | null) => n === optAsked.current && (setOpt({ of, r }), true);
    getOptimal(of.game.appid, of.preset).then(put).catch((e) => { if (put(null)) lost(e); });
    askLs(true, lost);
  };
  useEffect(load, [here, props.rev]);
  useEffect(() => {
    const load1 = (a: number) => {
      if (a === appid) load();
    };
    const f = (a: number) => {
      if (a === appid) {
        load();
        props.onDone();
      }
    };
    learnedListeners.add(f);
    researchListeners.add(load1);
    return () => {
      researchListeners.delete(load1);
      learnedListeners.delete(f);
    };
  }, [appid, preset]);
  useEffect(() => {
    if (!ls?.active) return;
    const id = setInterval(() => askLs(false), 2000);
    return () => clearInterval(id);
  }, [appid, ls?.active]);

  const unknown = opt?.unknown ?? [];
  const untouched = opt?.untouched ?? [];
  useEffect(() => {
    if (opt) props.onUnknown?.(unknown.length);
  }, [opt]);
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
  const stop = async () => {
    const o = ordersOn(order, props.whose);
    await o("presets_cancel")(appid).catch(() => {});
    if (o.refused() !== null) return sayRefused(o), props.onDone();
    load();
  };
  const start = async () => {
    setBusy(true);
    const o = ordersOn(order, props.whose);
    const r = await o<{ ok: boolean; error?: string }>("learn_presets")(appid).catch(() => ({ ok: false, error: "error" }));
    setBusy(false);
    if (o.refused() !== null) return sayRefused(o), props.onDone();
    if (!r.ok) toaster.toast({ title: "SweetSpot", body: t(("learn.err." + (r.error || "error")) as any), duration: 6000 } as any);
    askLs(true);
  };

  return (
    <>
      {props.manual && (
        <>
          <div className="aa-note">{t("v13.manual.body")}</div>
          <div className="aa-note"><b>{t("v13.manual.what")}</b> {t("v13.manual.do")}</div>
        </>
      )}
      {untouched.length > 0 && (
        <Fold id="untouched" open={props.open} setOpen={props.setOpen}
          title={props.alone
            ? t("v13.manual.list", { n: untouched.length })
            : t(untouched.length === 1 ? "v13.title.one" : "v13.title.other", { n: untouched.length })}>
          {(["inactive", "taste", "unclear"] as const).map((g) => {
            const list = untouched.filter((u) => u.group === g);
            if (!list.length) return null;
            return (
              <div key={g} className="aa-unk">
                <div className="aa-unk-t">{t(`v13.${g}`)}</div>
                <div className="aa-note">{t(`v13.${g}.why`)}</div>
                {list.map((u, i) => (
                  <div key={i} className="aa-row">
                    <span className="aa-row-k">{tx(u.label)}</span>
                    <span className="aa-row-v">
                      {g === "inactive" ? t("v13.noEffect") : u.off ? t("v13.off") : t("v13.asIs")}
                    </span>
                  </div>
                ))}
              </div>
            );
          })}
        </Fold>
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
          <DialogButton className="aa-secondary" onClick={stop}>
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

type ListItem = {
  appid: number;
  eval?: Eval | null;
  panel: PanelState | null;
  gfx_optimized: string | null;
  has_goals: boolean;
  goal: string | null;
  unsettled?: boolean; // a shortcut whose game can't be told now
};
const listGames = callable<[], ListItem[]>("list_games");

const LIST_LONG_MS = 60000; // the longest list seen took 32 s, in the simulator with 1000 games: asking for it twice before would only make both slower. Provisional
const LISTS_MAX = 2; // on their way at once, for each time it's opened: one that never ends can't be called off

/** No game chosen: the games SweetSpot knows, with their state (design board "Tus juegos"). */
function GameList() {
  const [items, setItems] = useState<ListItem[] | null>(null);
  const [why, setWhy] = useState<"failed" | "slow" | null>(null); // there's no list yet, and that isn't having none: it couldn't be read, or it takes long
  const [retry, setRetry] = useState<"try" | "again" | null>(null); // it can be asked for again. again: it has been
  const [both, setBoth] = useState(false); // LISTS_MAX are on their way: there's nothing to press till one of them ends
  const asking = useRef(false), here = useRef(true), asked = useRef(0), shown = useRef(0), going = useRef(0), times = useRef<ReturnType<typeof setTimeout>[]>([]);
  const stopTimes = () => times.current.splice(0).forEach((h) => clearTimeout(h));
  const wait = () => { // the time of the last one asked for
    stopTimes();
    times.current = [
      setTimeout(() => setWhy("slow"), WAIT_MS),
      setTimeout(() => { asking.current = false; setRetry("try"); }, LIST_LONG_MS),
    ];
  };
  const now = (n: number) => { going.current += n; if (here.current) setBoth(going.current >= LISTS_MAX); };
  // A call to the backend has no time of its own, and may never end. Taking long isn't having failed: whatever comes is shown, unless one asked for later already has been.
  // Never asked for again by itself, and one at a time till it's been LIST_LONG_MS: then the player may, once. With both still on their way it waits for either.
  const load = () => {
    if (asking.current || going.current >= LISTS_MAX || shown.current || !here.current) return; // (shown: a button of before the list came asks for nothing)
    asking.current = true;
    const k = ++asked.current;
    now(1);
    setRetry((x) => (x && going.current < LISTS_MAX ? "again" : null));
    if (going.current >= LISTS_MAX) setWhy("slow"); // (there's one that already takes long: if either fails, the other's waited for)
    wait();
    listGames().then((r) => {
      now(-1);
      if (!here.current) return;
      stopTimes(), asking.current = false;
      if (k > shown.current) shown.current = k, setItems(r);
    }, () => {
      now(-1);
      if (here.current && k === asked.current) stopTimes(), asking.current = false, setWhy("failed"), setRetry("try");
    });
  };
  useEffect(() => {
    here.current = true;
    now(0);
    // (React may clean up and run this again with all of the above as it was: what's on its way isn't asked for twice)
    if (asking.current && going.current) wait();
    else if (asking.current || !asked.current) asking.current = false, load(); // (asking, and none on its way: it came with nobody here)
    return () => { here.current = false; stopTimes(); };
  }, []);
  const installed = (id: number) => {
    try {
      return !!(window as any).appStore?.GetAppOverviewByAppID(id)?.installed;
    } catch {
      return false;
    }
  };
  const goalName = (g?: string | null) => (g ? PRESET_LABEL[g as PresetKey] ?? g : "");
  const rows = (items ?? [])
    .filter((x) => installed(x.appid) && (x.panel || x.gfx_optimized || x.has_goals || x.unsettled))
    .map((x) => {
      const p = x.panel;
      if (x.eval) {
        // The backend's state, the same as the panel's: the goal, then the first thing that happened or waits
        const e = x.eval;
        return { ...x, st: e.state.code as string, tone: e.state.tone as Tone, label: stateLabel(e.state.code),
          line: [goalName(e.goal), stateLines(e)[0] ?? ""].filter(Boolean).join(" · ") };
      }
      // Never looked at in the panel: only the graphics are known, so it isn't called optimized (power and FPS unchecked)
      // (nor is one the panel's last look left with nothing to change: that says neither that it was applied nor that it's still there)
      const st = p?.state === "optimized" ? "unchecked" : p?.state ?? "unchecked";
      const goal = goalName(p?.goal ?? x.gfx_optimized ?? x.goal);
      const line =
        st === "learning"
          ? t("list.learning")
          : st === "to_learn"
          ? [goal, t("list.toLearn")].filter(Boolean).join(" · ")
          : st === "unchecked"
          ? x.gfx_optimized
            ? t("list.gfxOnly", { goal: goalName(x.gfx_optimized) })
            : t("list.open")
          : [goal, p?.todo ? t(p.todo === 1 ? "v8.line.todo.one" : "v8.line.todo.other", { n: p.todo }) : t("list.open")]
              .filter(Boolean)
              .join(" · "); // (none left when it was looked at, and it isn't there any more: how many isn't known)
      return { ...x, st, line, tone: TONE[st], label: t(STATE_KEY[st] as any) };
    })
    .sort((a, b) => (ORDER[a.st] ?? 9) - (ORDER[b.st] ?? 9) || appName(a.appid).localeCompare(appName(b.appid)));
  const count = (...s: string[]) => rows.filter((r) => s.includes(r.st)).length;
  const open = (id: number) => openOn(id);
  return (
    <div className="aa-root">
      <style>{CSS + RS_CSS}</style>
      <div className="aa-head">
        <div className="aa-title">{t("list.title")}</div>
      </div>
      {items == null && why ? (
        <div className="aa-card aa-pane">
          <div className="aa-note">{t(both ? "list.both" : why === "slow" ? "list.slow" : "list.failed")}</div>
          {/* (the same button all along, and never disabled: the pad's focus is on it) */}
          {retry && !both ? <DialogButton className="aa-secondary" onClick={load}>{t(retry === "again" ? "common.retrying" : "m3.retry")}</DialogButton>
            : <Spinner style={{ width: "32px", margin: "auto" }} />}
        </div>
      ) : items == null ? (
        <Spinner style={{ width: "32px", margin: "auto" }} />
      ) : rows.length === 0 ? (
        <div className="aa-card aa-pane">
          <div className="aa-note">{t("noGame")}</div>
        </div>
      ) : (
        <>
          <div className="aa-stats">
            <Stat k={t("list.optimized")} v={String(count("optimized"))} />
            <Stat k={t("list.attention")} v={String(count("incomplete", "goal_missed"))} />
            <Stat k={t("list.notOptimized")} v={String(count("not_optimized", "improve"))} />
            <Stat k={t("list.notChecked")} v={String(count("applied", "configured", "unchecked"))} />
          </div>
          <div className="aa-note">{t("list.hint")}</div>
          <Focusable className="aa-card aa-pane" flow-children="column">
            {rows.map((r) => (
              <Focusable key={r.appid} className="aa-game" onActivate={() => open(r.appid)} onClick={() => open(r.appid)}>
                <div className="aa-game-t">
                  <span className="aa-game-n">{appName(r.appid)}</span>
                  <span className="aa-game-l">{r.line}</span>
                </div>
                <Chip tone={r.tone}>{r.label}</Chip>
              </Focusable>
            ))}
          </Focusable>
        </>
      )}
      <UpdateCard />
      <AdvancedSettings />
      <DiagnosisRow />
      <UpdateFooter />
      <UpdateToggle />
    </div>
  );
}
// What needs attention first, then what can be done, then what is done (old states: a list from before U1)
const ORDER: Record<string, number> = { incomplete: 0, goal_missed: 1, improve: 2, not_optimized: 3, apply_pending: 4, analysing: 4,
  applied: 5, configured: 5, optimized: 6, measure_only: 7, measure_pending: 7, no_functions: 8,
  to_learn: 3, learning: 4, unchecked: 4 };
const TONE: Record<string, Tone> = {
  not_optimized: "muted", // a new game isn't a problem: amber is for what needs attention
  improve: "info",
  to_learn: "info",
  learning: "info",
  unchecked: "muted",
};
const STATE_KEY: Record<string, string> = {
  not_optimized: "v8.state.notOptimized",
  improve: "v8.state.improve",
  to_learn: "v8.state.toLearn",
  learning: "v8.state.learning",
  unchecked: "list.unchecked",
};

/** A collapsed list inside a card ("3 already optimal", "Set by hand"). */
function Fold(props: {
  id: string;
  title: string;
  open: string | null;
  setOpen: (v: string | null) => void;
  ok?: boolean;
  children: React.ReactNode;
}) {
  const isOpen = props.open === props.id;
  return (
    <>
      <Focusable
        className="aa-fold"
        onActivate={() => props.setOpen(isOpen ? null : props.id)}
        onClick={() => props.setOpen(isOpen ? null : props.id)}
      >
        <span>
          {props.ok && <FaCheck size={11} className="aa-ico aa-l-ok" />} {props.title}
        </span>
        <FaChevronDown size={11} style={{ transform: isOpen ? "rotate(180deg)" : undefined }} />
      </Focusable>
      {isOpen && <div className="aa-fold-body">{props.children}</div>}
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

// ------------------------------------------------------------------ Measure (block U2.1)
// Summary, observed differences, compact history and each session's detail. Evidence and thresholds come from the
// backend (get_sessions, energy_evidence); src/measure.ts picks what each row shows. Read-only: nothing here writes
// settings, changes power or starts a trial.
type MeasureSessions = Omit<Sessions, "history" | "group" | "live" | "regress"> & {
  appid?: number; goal?: string | null; fps?: number | null;
  history?: M.MeasureItem[];
  sids?: string[];
  regress?: (Regress & { goal?: string; target?: number }) | null;
  group?: (SesGroup & { n_w?: number; n_cmp?: number; reached?: number; reach_pct?: number; n_hist?: number; states?: Partial<Record<M.PerfState, number>> }) | null;
  live: (NonNullable<Sessions["live"]> & { warmup_min?: number; save_min?: number }) | null;
};
type MeasureEvidence = { appid?: number; goal?: string | null; fps?: number | null; observed?: M.Observed[]; limits?: M.Limits | null };

/** "Today, 19:40" from a session's "YYYY-MM-DD HH:MM". */
function sesDate(at: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})/.exec(at);
  if (!m) return at;
  return copyDate(new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]).getTime() / 1000);
}
/** A reason's text, or a plain "unrecognized" for a code this version doesn't know. */
function reasonText(key: string | null, code?: string | null): string {
  if (!key) return "";
  const s = t(key as any);
  return s === key ? t("m3.r.other", { code: code ?? key }) : s;
}
const cap1 = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);
const watts = (n: number) => dec(n);

function Verdict({ tone, children }: { tone: "ok" | "warn" | "no"; children: React.ReactNode }) {
  const Icon = tone === "ok" ? FaCheck : tone === "warn" ? FaExclamationTriangle : FaInfoCircle;
  return (
    <div className={`aa-m3-v aa-m3-${tone}`}>
      <Icon size={13} />
      <span>{children}</span>
    </div>
  );
}
function KV({ rows }: { rows: [string, string][] }) {
  return (
    <div className="aa-m3-kv">
      {rows.map(([k, v]) => (
        <Fragment key={k}>
          <span>{k}</span>
          <span>{v}</span>
        </Fragment>
      ))}
    </div>
  );
}
function ConfChip({ c }: { c: "high" | "low" }) {
  return (
    <span className="aa-m3-chips">
      <span className="aa-m3-obs">{t("m3.obs")}</span>
      <span className={`aa-m3-conf aa-m3-conf-${c}`}>{t(c === "high" ? "m3.conf.high" : "m3.conf.low")}</span>
    </span>
  );
}
const deltaText = (d: number) => (d < 0 ? t("m3.less", { n: watts(-d) }) : d > 0 ? t("m3.more", { n: watts(d) }) : t("m3.same"));

type MView = { kind: "ses"; id: string } | { kind: "cmp"; id: string } | null;

const POLL_MS = 30000;
/** One of Measure's two reads, each on its own: what's shown of the view on screen (key), and what asks for it. The poll asks for nothing while one's still to
 * answer; only the player does, or another view. With no answer in a while (two polls, with something on screen) it's said as not updated, with a way to
 * try again; a slow one is shown whenever it comes, if it's still the last one asked for. */
function useMeasured<T extends { appid?: number; goal?: string | null; fps?: number | null }>(key: string, ask: () => Promise<T>, onAnother: () => void) {
  const [got, setGot] = useState<M.Slot<T> | null>(null);
  const [again, setAgain] = useState<string | null>(null); // the view the player asked for again: its button stays meanwhile, with the pad's focus
  const loads = useRef(perGame<string>()).current;
  const now = useRef<{ key: string | null; got: typeof got; again: string | null }>({ key, got, again });
  now.current = { key, got, again };
  useEffect(() => () => { loads.stop(); now.current = { key: null, got: null, again: null }; }, []);
  const failed = () => setGot((p) => M.settle(p, key, { ok: false })); // (what there was of this view stays, marked)
  const load = (pressed = false) => {
    const has = now.current.got?.key === key && now.current.got.d !== undefined;
    const done = () => setAgain((x) => (x === key && !loads.pending(key) ? null : x));
    void loads(key, ask, () => now.current.key, (e) => (e instanceof Another ? onAnother() : failed()), () => { failed(); setAgain(null); }, has && !pressed ? 2 * POLL_MS : WAIT_MS)
      // (one for another game, priority or target is never shown)
      .then((d) => { if (d && M.current(key, d, 0, 0)) setGot((p) => M.settle(p, key, { ok: true, d, at: Date.now() })); })
      .catch(() => {}).then(done);
  };
  return {
    got: got?.key === key ? got : null, load, again: again === key,
    poll: () => { if (!loads.pending(key)) load(); },
    retry: () => { if (now.current.again !== key) setAgain((now.current.again = key)), load(true); },
  };
}

function MeasureTab({
  appid, whose, onStray, cameBack, goal, goalLabel, fps, active, onCompat, tr, running = false,
}: {
  appid: number; whose?: string; onStray: (appid: number, whose: string | undefined) => void; cameBack: number; goal: string; goalLabel: string; fps: number | null; active: boolean; onCompat: () => void;
  tr?: Trial; running?: boolean;
}) {
  const key = M.viewKey(appid, goal, fps);
  const [view, setView] = useState<MView>(null);
  const [back, setBack] = useState<string | null>(null); // the row to focus again when coming back from a detail
  const read = readsOf(look, whose), another = () => onStray(appid, whose);
  const ses = useMeasured(key, () => read<MeasureSessions>("get_sessions")(appid, goal, fps), another);
  const evd = useMeasured(key, () => read<MeasureEvidence>("energy_evidence")(appid, goal, fps), another);
  useEffect(() => {
    setView(null);
    setBack(null);
  }, [key]);
  const loaded = useRef(""); // the view, and the time it was loaded again for being another's: what was asked for before isn't for it
  useEffect(() => {
    if (!active) return;
    const mine = `${key}|${cameBack}`, both = [ses, evd];
    both.forEach((x) => (loaded.current === mine ? x.poll() : x.load()));
    loaded.current = mine;
    const iv = setInterval(() => both.forEach((x) => x.poll()), POLL_MS);
    return () => clearInterval(iv);
  }, [key, active, cameBack]);

  const s = ses.got, e = evd.got;
  const evAgain = <DialogButton className="aa-secondary" onClick={evd.retry}>{t(evd.again ? "common.retrying" : "m3.retry")}</DialogButton>;
  if (!s || (!s.d && !s.err)) {
    return (
      <div className="aa-card aa-pane">
        <div className="aa-note">{t("m3.loading")}</div>
        <Spinner style={{ width: "24px", margin: "auto" }} />
      </div>
    );
  }
  if (s.err || !s.d) {
    return (
      <div className="aa-m3">
        {tr && <TrialCard appid={appid} game={appName(appid)} tr={tr} running={running} place="top" />}
        <div className="aa-card aa-pane aa-m3-warnb">
          <div className="aa-sub">{t("m3.err.title")}</div>
          <div className="aa-note">{t("m3.err.body")}</div>
          <DialogButton className="aa-secondary" onClick={() => { ses.retry(); evd.poll(); }}>
            {t(ses.again ? "common.retrying" : "m3.retry")}
          </DialogButton>
        </div>
      </div>
    );
  }
  const d = s.d;
  const hist = d.history ?? [];
  const grp = d.group ?? null;
  // a session being played is only shown while it is being followed: never frozen from an old answer
  // (a trial's session has its own card with its valid time: never two cards for the same game being played)
  const live = s.stale || tr?.data?.trial?.live ? null : d.live ?? null;
  const pct = grp?.reach_pct ?? 97;
  // only comparisons of sessions in this answer's history (the two answers can come from different moments)
  const observed = M.linked(e?.d?.observed ?? [], hist, d.sids);
  const limits = M.limitsView(e?.d?.limits);
  const said = (l: M.Line) => t(l.key as any, l.vars);
  const since = (x: M.Slot<unknown>) => new Date(x.at ?? Date.now()).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" });
  const goBack = () => setView(null);

  // ---- a comparison's detail (screen 03)
  if (view?.kind === "cmp") {
    const c = observed.find((x) => M.cmpId(x) === view.id);
    if (c) {
      const [la, lb] = c.limit;
      return (
        <Focusable className="aa-m3" onCancelButton={goBack} onCancelActionDescription={t("m3.back")}>
          <DialogButton className="aa-secondary" preferredFocus onClick={goBack}>{t("m3.back")}</DialogButton>
          <div className="aa-card aa-pane">
            <div className="aa-sub">{t("m3.cmp.title")}</div>
            <ConfChip c={c.confidence} />
            <div className="aa-m3-strong">
              {t(c.pct_w ? "m3.cmp.sum" : "m3.cmp.sum0", {
                wa: watts(c.w[0]), wb: watts(c.w[1]), d: deltaText(c.delta_w), pct: Math.abs(c.pct_w ?? 0),
                fa: dec(c.fps[0]), fb: dec(c.fps[1]),
              })}
            </div>
            <KV rows={[
              [t("m3.cmp.a"), t("m3.cmp.when", { date: sesDate(c.trace.a), l: la })],
              [t("m3.cmp.b"), t("m3.cmp.when", { date: sesDate(c.trace.b), l: lb })],
            ]} />
            <div className="aa-m3-cmp">
              <span />
              <span>{t("m3.cmp.a")}</span>
              <span>{t("m3.cmp.b")}</span>
              {([
                [t("m3.cmp.k.limit"), `${la} W`, `${lb} W`],
                [t("m3.cmp.k.apu"), `${watts(c.w[0])} W`, `${watts(c.w[1])} W`],
                [t("m3.cmp.k.fps"), dec(c.fps[0]), dec(c.fps[1])],
                ...(c.low[0] != null && c.low[1] != null
                  ? [[t("m3.cmp.k.low"), String(Math.round(c.low[0])), String(Math.round(c.low[1]))]]
                  : []),
              ] as string[][]).map((r) => (
                <Fragment key={r[0]}>
                  <span>{r[0]}</span>
                  <span>{r[1]}</span>
                  <span>{r[2]}</span>
                </Fragment>
              ))}
            </div>
            <div className="aa-note">{t(c.confidence === "high" ? "m3.conf.high.body" : "m3.conf.low.body")}</div>
            <div className="aa-note">{t("m3.obsNote")}</div>
          </div>
        </Focusable>
      );
    }
  }

  // ---- a session's detail (screens 06 and 07)
  if (view?.kind === "ses") {
    const h = hist.find((x) => x.kind === "ses" && M.rowId(x) === view.id);
    if (h) {
      const ev = h.ev;
      const lines = M.useLines(h);
      const tgt = h.tgt ?? null;
      const held = M.heldLine(h);
      return (
        <Focusable className="aa-m3" onCancelButton={goBack} onCancelActionDescription={t("m3.backHist")}>
          <DialogButton className="aa-secondary" preferredFocus onClick={goBack}>{t("m3.backHist")}</DialogButton>
          <div className="aa-card aa-pane">
            <div className="aa-sub">{t("m3.d.title", { date: sesDate(h.at) })}</div>
            <KV rows={[
              [t("m3.d.played"), t("m3.live.minV", { n: h.min })],
              [h.fps_n ? t("m3.d.fps", { n: h.fps_n }) : t("m3.d.fps0"),
                h.fps == null ? "—" : tgt ? t("m3.v.fps", { fps: dec(h.fps), tgt }) : dec(h.fps)],
              ...(h.low != null ? [[t("m3.d.low"), String(Math.round(h.low))] as [string, string]] : []),
              [h.apu_n ? t("m3.d.apu", { n: h.apu_n }) : t("m3.d.apu0"), h.w != null ? `${watts(h.w)} W` : t("m3.v.noApu")],
              [t("m3.d.bat"), h.bat != null ? `${h.bat} %` : h.ctx0?.plugged || ev?.power.why?.includes("plugged") ? t("m3.d.batPlug") : t("m3.d.batNo")],
            ]} />
            {h.w != null && <div className="aa-note">{t("m3.d.apuNote")}</div>}
            {ev && (ev.fps.ok ? (
              <>
                <Verdict tone="ok">{t("m3.v.valid")}</Verdict>
                {held ? <Verdict tone={held.tone}>{t(held.key as any, { fps: dec(h.fps), tgt: tgt ?? 0, pct })}</Verdict> : null}
              </>
            ) : (
              <Verdict tone="no">{t("m3.v.invalid")}</Verdict>
            ))}
          </div>
          {lines.length > 0 && (
            <div className="aa-card aa-pane">
              <div className="aa-sub">{t("m3.uses")}</div>
              {lines.map((l) => {
                const code = ({ fps: ev?.fps.why, power: ev?.power.why, graphics: ev?.graphics.why } as any)[l.use];
                return (
                  <div key={l.use} className="aa-m3-use">
                    <span className={l.ok ? "aa-m3-ok" : "aa-m3-no"}>{l.ok ? <FaCheck size={12} /> : <FaInfoCircle size={12} />}</span>
                    <div>
                      <div className="aa-m3-usen">
                        <span>{t(`m3.use.${l.use}` as any)}</span>
                        <b>{t(l.ok ? "m3.yes" : "m3.no")}</b>
                      </div>
                      <div className="aa-note">{l.ok ? t(l.why as any) : `${cap1(reasonText(l.why, code))}.`}</div>
                      {!l.ok && l.next && <div className="aa-m3-next">{t("m3.next", { s: reasonText(l.next, code) })}</div>}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Focusable>
      );
    }
  }

  // ---- the tab (screens 01, 02, 04, 05, 08, 09)
  const diff = !!grp && grp.n > 0 && (grp.n_w ?? 0) > 0; // the comparisons' card is there: it has the evidence's own "try again"
  const inGroup = hist.filter((h) => h.kind === "ses" && h.gk === goal && h.tgt === fps);
  const sessions = hist.filter((h) => h.kind === "ses");
  const open = (v: MView, rowKey: string) => {
    setBack(rowKey);
    setView(v);
  };
  return (
    <div className="aa-m3">
      {s.stale && (
        <div className="aa-card aa-pane aa-m3-warnb">
          <div className="aa-m3-alert">
            <FaExclamationTriangle size={11} />
            <span>{t("m3.stale.ses", { time: since(s) })}</span>
          </div>
          <DialogButton className="aa-secondary" onClick={() => { ses.retry(); evd.poll(); }}>{t(ses.again ? "common.retrying" : "m3.retry")}</DialogButton>
        </div>
      )}
      {tr && <TrialCard appid={appid} game={appName(appid)} tr={tr} running={running} place="top" />}
      {live && (
        <div className="aa-card aa-pane">
          <div className="aa-goal-h">
            <span className="aa-sub"><span className="aa-livedot" />{t("m3.live.title")}</span>
            <span className="aa-goal-hint">{t("m3.live.chip")}</span>
          </div>
          <KV rows={[
            [t("m3.live.min"), t("m3.live.minV", { n: live.min })],
            [t("m3.live.fps"), live.fps != null ? (live.target ? t("m3.v.fps", { fps: dec(live.fps), tgt: live.target }) : dec(live.fps)) : t("m3.live.warming")],
            [t("m3.k.apu"), live.w != null ? `${watts(live.w)} W` : live.min < (live.warmup_min ?? 4) ? t("m3.live.apuFrom", { n: live.warmup_min ?? 4 }) : t("m3.v.noApu")],
            ...(live.temp != null ? [[t("m3.live.temp"), `${live.temp} °C`] as [string, string]] : []),
          ]} />
          <div className="aa-note">{t("m3.live.note", { w: live.warmup_min ?? 4, s: live.save_min ?? 5 })}</div>
        </div>
      )}
      {sessions.length === 0 && !live ? (
        <div className="aa-card aa-pane">
          <div className="aa-sub">{t("m3.sum.title")}</div>
          <div className="aa-note aa-m3-body">{t("m3.empty.body")}</div>
          <div className="aa-note">{t("m3.empty.hint")}</div>
        </div>
      ) : grp && grp.n > 0 && fps ? (
        <div className="aa-card aa-pane">
          <div className="aa-sub">{t("m3.sum.title")}</div>
          <div className="aa-note">{t("m3.sum.goal", { fps, min: grp.min })}</div>
          {(() => {
            const v = M.heldSummary(grp.states, grp.n);
            const parts = v.parts.map((p) => t(p.key as any, { k: p.k })).join(" · ");
            return <Verdict tone={v.tone}>{t(v.key as any, { r: grp.n, n: grp.n, pct, parts })}</Verdict>;
          })()}
          <div className="aa-m3-sum">
            <span>{t("m3.k.fps")}</span>
            <b>{grp.fps != null ? t("m3.v.fps", { fps: dec(grp.fps), tgt: fps }) : "—"}</b>
            <span>{t("m3.k.apu")}</span>
            <b>{grp.w != null ? t("m3.v.apu", { w: watts(grp.w) }) : t("m3.v.noApu")}</b>
            <span>{t("m3.k.ses")}</span>
            <b className="aa-m3-small">
              {grp.n_w ? t("m3.v.ses", { n: grp.n, nw: grp.n_w, nc: grp.n_cmp ?? 0 }) : t("m3.v.sesNoW", { n: grp.n })}
            </b>
          </div>
          <div className="aa-note">
            {[
              t("m3.foot.fps", { n: grp.n }),
              grp.n_w ? t("m3.foot.apu", { n: grp.n_w }) : t("m3.foot.noApu"),
              grp.n_hist ? t("m3.foot.hist", { n: grp.n_hist }) : "",
            ].filter(Boolean).join(" ")}
          </div>
        </div>
      ) : sessions.length > 0 && fps ? (
        <div className="aa-card aa-pane">
          <div className="aa-sub">{t("m3.sum.title")}</div>
          <div className="aa-note">{t("m3.sum.none", { goal: goalLabel, fps })}</div>
        </div>
      ) : null}
      {diff && (
        <div className={"aa-card aa-pane" + (e?.err ? " aa-m3-warnb" : "")}>
          <div className="aa-goal-h">
            <span className="aa-sub">{t("m3.diff.title")}</span>
            {observed.length > 0 && <span className="aa-goal-hint">{observed.length}</span>}
          </div>
          {e?.stale && (
            <>
              <div className="aa-m3-alert">
                <FaExclamationTriangle size={11} />
                <span>{t("m3.stale.ev", { time: since(e) })}</span>
              </div>
              {evAgain}
            </>
          )}
          {!e ? (
            <div className="aa-note">{t("m3.diff.loading")}</div>
          ) : e.err ? (
            <>
              <div className="aa-note aa-m3-body">{t("m3.diff.err")}</div>
              {evAgain}
            </>
          ) : observed.length === 0 ? (
            <div className="aa-note aa-m3-body">
              {(() => {
                const why = M.noComparison(inGroup);
                return why === "graphics"
                  ? t("m3.diff.none.graphics")
                  : why === "no_pair"
                    ? t("m3.diff.none.noPair", { n: grp.n_cmp ?? 0 })
                    : t("m3.diff.none.few");
              })()}
            </div>
          ) : (
            <>
              {observed.map((c) => {
                const id = M.cmpId(c);
                return (
                  <Focusable
                    key={id}
                    className="aa-m3-cmprow"
                    preferredFocus={back === `cmp:${id}`}
                    onActivate={() => open({ kind: "cmp", id }, `cmp:${id}`)}
                    onClick={() => open({ kind: "cmp", id }, `cmp:${id}`)}
                  >
                    <ConfChip c={c.confidence} />
                    <div className="aa-m3-line">
                      {t("m3.diff.line", {
                        la: c.limit[0], lb: c.limit[1], wa: watts(c.w[0]), wb: watts(c.w[1]), d: deltaText(c.delta_w),
                        fa: dec(c.fps[0]), fb: dec(c.fps[1]),
                      })}
                    </div>
                    <div className="aa-note">{t("m3.diff.open")}</div>
                  </Focusable>
                );
              })}
              <div className="aa-note">{t("m3.obsNote")}</div>
            </>
          )}
        </div>
      )}
      {sessions.length > 0 && fps && e && !limits && (
        <div className="aa-card aa-pane">
          <div className="aa-sub">{t("m3.pl.title", { fps })}</div>
          <div className="aa-note aa-m3-body">{t("m3.pl.err")}</div>
          {e.err && !diff && evAgain}
        </div>
      )}
      {sessions.length > 0 && fps && limits && (
        <div className="aa-card aa-pane">
          <div className="aa-sub">{t("m3.pl.title", { fps })}</div>
          {e?.stale && <div className="aa-note">{t("m3.pl.stale", { time: since(e) })}</div>}
          {e?.stale && !diff && evAgain}
          <Verdict tone={limits.tone}>{said(limits.head)}</Verdict>
          {limits.why && <div className="aa-note aa-m3-body">{said(limits.why)}</div>}
          {limits.rows.length > 0 && <KV rows={limits.rows.map((r) => [t("m3.pl.row", { w: watts(r.w) }), said(r.line)])} />}
          {limits.control && <div className="aa-note aa-m3-body">{said(limits.control)}</div>}
          <div className="aa-note">{t("m3.pl.foot")}</div>
        </div>
      )}
      {d.regress && d.regress.goal === goal && d.regress.target === fps && (
        <Notice tone="warn">
          {t(d.regress.w_before != null && d.regress.w_after != null ? "m3.regressW" : "m3.regress", {
            goal: goalLabel, tgt: fps, after: dec(d.regress.fps_after), before: dec(d.regress.fps_before),
            wb: dec(d.regress.w_before), wa: dec(d.regress.w_after),
          })}
        </Notice>
      )}
      {hist.length > 0 && (
        <div className="aa-card aa-pane">
          <div className="aa-sub">{t("m3.hist.title")}</div>
          <div className="aa-m3-row aa-m3-head" aria-hidden="true">
            <span>{t("m3.col.ses")}</span>
            <span>{t("m3.col.fps")}</span>
            <span>{t("m3.col.apu")}</span>
            <span />
          </div>
          {hist.map((h) => {
            const rk = M.rowId(h);
            const w = M.rowWarn(h);
            const warnText = w ? t(w.key as any, { ...w.vars, fps: typeof w.vars?.fps === "number" ? dec(w.vars.fps) : w.vars?.fps, why: w.vars?.why ? reasonText(String(w.vars.why)) : "" }) : "";
            const isSes = h.kind === "ses";
            return (
              <Focusable
                key={rk}
                className="aa-m3-hrow"
                preferredFocus={back === rk}
                onActivate={() => (isSes ? open({ kind: "ses", id: rk }, rk) : onCompat())}
                onClick={() => (isSes ? open({ kind: "ses", id: rk }, rk) : onCompat())}
              >
                <div className="aa-m3-row">
                  <span className="aa-m3-date">{sesDate(h.at)}</span>
                  <span>{isSes && h.fps != null ? dec(h.fps) : "—"}</span>
                  <span>{isSes && h.w != null ? `${watts(h.w)} W` : "—"}</span>
                  <span className="aa-m3-chev">›</span>
                </div>
                {w && (
                  <div className="aa-m3-alert">
                    <FaExclamationTriangle size={11} />
                    <span>{warnText}</span>
                  </div>
                )}
                {!isSes && (
                  <div className="aa-note">
                    {h.tool ? `${t("history.withTool", { tool: toolLabel(h.tool) })} · ` : ""}
                    {t("m.seeCompat")}
                  </div>
                )}
              </Focusable>
            );
          })}
        </div>
      )}
      {tr && <TrialCard appid={appid} game={appName(appid)} tr={tr} running={running} place="bottom" />}
    </div>
  );
}

type TabKey = "perfil" | "medir" | "juego";
let lastTab: TabKey = "perfil"; // remembered while Steam is running
const TABS: [TabKey, string][] = [
  ["perfil", t("tab.profile")],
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

const CSS = UPDATE_CSS + `
.aa-copy{display:flex;align-items:center;gap:8px;padding:6px 8px;border-radius:8px;box-shadow:inset 0 0 0 1px rgba(255,255,255,.06)}
.aa-copy-orig{box-shadow:inset 0 0 0 1px rgba(78,161,255,.35)}
.aa-copy-w{flex:1;min-width:0;display:flex;flex-direction:column;gap:2px}
.aa-copy-d{font-size:13px;font-weight:700;color:#fff}
.aa-copy-s{font-size:11px;color:rgba(255,255,255,.55)}
.aa-copy-btn{flex:none !important;width:auto !important;min-width:0 !important;padding:6px 12px !important;font-size:13px !important}
.aa-root{display:flex;flex-direction:column;gap:10px;padding:4px 2px 16px;color:#dcdedf}
.aa-head{display:flex;flex-direction:column;gap:6px;padding:0 2px}
.aa-title{font-size:17px;font-weight:700;color:#fff;line-height:1.2}
.aa-chips{display:flex;flex-wrap:wrap;gap:5px}
.aa-chip{white-space:nowrap;font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;background:#2a2f38;color:#c7cbd1}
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
.aa-chip.aa-muted{background:#2a2f38;color:#c7cbd1}
.aa-chip-on{background:#1a9fff;color:#fff;font-weight:600}
.aa-chip.gpfocus{outline:2px solid #fff}
.aa-read.gpfocus{outline:2px solid rgba(255,255,255,.55);outline-offset:1px}
.aa-stats{display:flex;gap:6px}
.aa-sub2{font-size:12px;font-weight:600;color:#9aa3b2;margin-top:4px}
.aa-livedot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#7ee0a0;margin-right:6px;vertical-align:middle}
.aa-m3{display:flex;flex-direction:column;gap:10px}
.aa-m3-v{display:flex;gap:7px;align-items:flex-start;font-size:13px;font-weight:600;line-height:1.35}
.aa-m3-v svg{flex:none;margin-top:2px}
.aa-m3-ok{color:#7fd88f}.aa-m3-warn{color:#ffcf8a}.aa-m3-no{color:#c9ced6}
.aa-m3-warnb{box-shadow:inset 0 0 0 1px rgba(255,183,77,.55)}
.aa-m3-sum{display:grid;grid-template-columns:auto 1fr;gap:4px 10px;align-items:baseline;font-size:13px}
.aa-m3-sum>b{text-align:right;font-size:15px}
.aa-m3-sum>b.aa-m3-small{font-size:12px}
.aa-m3-kv{display:grid;grid-template-columns:1fr auto;gap:4px 10px;font-size:13px;align-items:baseline}
.aa-m3-kv>span:nth-child(2n){text-align:right;font-weight:600}
.aa-m3-body{font-size:13px;color:#d5d9df}
.aa-m3-chips{display:flex;gap:6px;flex-wrap:wrap}
.aa-m3-obs,.aa-m3-conf{font-size:11px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;border-radius:4px;padding:2px 6px;border:1px solid rgba(255,255,255,.3);color:#c9ced6}
.aa-m3-conf-high{border-color:#7fd88f;color:#7fd88f}
.aa-m3-conf-low{border-color:#ffcf8a;color:#ffcf8a}
.aa-m3-line{font-size:13px;line-height:1.4;color:#e6e9ee}
.aa-m3-strong{font-size:13px;font-weight:700;line-height:1.4}
.aa-m3-cmprow{display:flex;flex-direction:column;gap:6px;padding:9px;border-radius:8px;background:rgba(255,255,255,.04);border:2px solid transparent}
.aa-m3-cmprow.gpfocus,.aa-m3-hrow.gpfocus{border-color:#fff;background:rgba(255,255,255,.08)}
.aa-m3-cmp{display:grid;grid-template-columns:1fr auto auto;gap:4px 12px;font-size:13px}
.aa-m3-cmp>span:nth-child(-n+3){font-size:11px;color:#a9b0b8}
.aa-m3-cmp>span:nth-child(3n+2),.aa-m3-cmp>span:nth-child(3n){text-align:right;font-weight:600}
.aa-m3-row{display:grid;grid-template-columns:1fr 3em 4.5em 1em;gap:6px;align-items:baseline;font-size:13px}
.aa-m3-row>span:nth-child(2),.aa-m3-row>span:nth-child(3){text-align:right}
.aa-m3-head{font-size:11px;color:#a9b0b8;padding:0 9px}
.aa-m3-hrow{display:flex;flex-direction:column;gap:4px;padding:8px 9px;border-radius:8px;background:rgba(255,255,255,.04);border:2px solid transparent}
.aa-m3-date{font-weight:600}
.aa-m3-chev{color:#a9b0b8;text-align:right}
.aa-m3-alert{display:flex;gap:6px;align-items:flex-start;font-size:12px;line-height:1.35;color:#ffcf8a}
.aa-m3-alert svg{flex:none;margin-top:2px}
.aa-m3-use{display:grid;grid-template-columns:16px 1fr;gap:8px;align-items:flex-start}
.aa-m3-use>span{margin-top:3px}
.aa-m3-usen{display:flex;justify-content:space-between;gap:8px;font-size:13px}
.aa-m3-usen b{font-size:12px}
.aa-m3-next{font-size:12px;color:#8cc8ff;margin-top:3px;line-height:1.4}
.aa-mt{margin-top:6px}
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
.aa-game{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 4px;border-top:1px solid #2f333c;border-radius:6px}
.aa-game:first-child{border-top:none}
.aa-game.gpfocus{background:#2a2f38}
.aa-game-t{display:flex;flex-direction:column;min-width:0}
.aa-game-n{font-size:13px;color:#fff;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.aa-game-l{font-size:11px;color:#8b929a}
.aa-state-line{font-size:12px;color:#b8bcbf;line-height:1.3}
.aa-goal-h{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.aa-goal-hint{font-size:11px;color:#8b929a;text-align:right}
.aa-live{box-shadow:inset 0 0 0 1px rgba(240,179,90,.45)}
.aa-cap{display:block;font-size:11px;color:#8b929a;margin-top:6px}
.aa-goals{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin-top:6px}
.aa-goalbtn{display:flex;flex-direction:column;gap:2px;padding:8px 6px;border-radius:8px;background:#23262e;border:1px solid #2f333c;font-size:12px;line-height:1.25}
.aa-goalbtn span{font-size:10.5px;color:#8b929a}
.aa-goalbtn.aa-on{border-color:#1a9fff;background:#1a2d40}
.aa-goalbtn.gpfocus{border-color:#4cb4ff}
.aa-first-kv{display:grid;grid-template-columns:minmax(0,76px) minmax(0,1fr);gap:5px 8px;font-size:13px;line-height:1.35;color:#d5d9df;overflow-wrap:anywhere}
.aa-first-kv>span:nth-child(odd):not(.aa-first-all){font-size:12px;color:#a9b0b8}
.aa-first-stop{padding:4px 0}
.aa-first-stop.gpfocus{background:#2a2f38;border-radius:4px}
.aa-first-all{grid-column:1/-1;font-size:12px;color:#a9b0b8}
.aa-fold{display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-top:1px solid #2f333c;font-size:12px;color:#b8bcbf}
.aa-fold.gpfocus{background:#2a2f38}
.aa-fold-body{padding-bottom:4px}
.aa-later{color:#8b929a;font-size:10.5px}
.aa-danger.DialogButton,.aa-danger{background:transparent !important;border:1px solid #6b2b2b !important;color:#ff8a80 !important;min-height:40px}
.aa-danger.gpfocus{background:#3a1f1f !important}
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
.aa-unk .aa-row-v{white-space:nowrap;flex:none}
.aa-unk{padding-top:6px;display:flex;flex-direction:column;gap:4px}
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
.aa-pair{display:flex;gap:6px}
.aa-pair>*{flex:1 1 0}
.aa-pair .DialogButton{min-width:0 !important;padding:0 6px !important;font-size:13px !important;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.aa-foot{font-size:10.5px;color:#8b929a;text-align:center;padding:0 4px}
`;

/** A game's, one at a time: asked for again while it runs (it's known at last where it's played), it runs once more. */
const pushPendingTdp = O.oneMore((appid: number) => pushTdp(appid));
/** A write of Power Control's limit for a game (src/power.ts, claim). mine: it will be SweetSpot's; not an Auto-TDP of the player's
 * that they asked to move. o: the orders of the press it's for; without them, it's what waited for the game to open. */
const panelWrite = (id: number, key: string, w: number, fps: number | null, live: () => boolean, mine = true, o?: Orders) => {
  const write = (accepted = () => {}) => {
    o?.perhaps(); // Power Control's to say from here
    return fps ? pdcWriteAuto(key, fps, w, live, accepted) : pdcWriteTdp(key, w, live, accepted);
  };
  if (!mine) return { write: () => write(), seen: async () => false, end: async () => {} };
  const intent = o ? o<boolean>("panel_intent") : panelIntent, left = o ? o<boolean>("panel_left") : panelLeft;
  const kept = (p: Promise<boolean>) => O.within(p, false).catch(() => false);
  return claim({
    intend: (l) => kept(intent(id, l)), own: (l) => kept(left(id, l)),
    read: () => O.within(pdcTdp(id), null).catch(() => null), write, live, sleep: pause,
  }, w, fps);
};
async function pushTdp(appid: number) {
  let op: ReturnType<typeof panelWrite> | null = null;
  if (!pdcInstalled()) return; // pending Panel writes: kept for when it comes back (native TDP does not use pending writes)
  const r = await O.pushWaiting({
    waiting: async (id) => { // (one accepted for another priority isn't there; one the player's own limit ended, neither)
      const now = await pdcTdp(id);
      if (!now || now.native) throw new Error("Power Control doesn't answer");
      const r = await tdpPendingNow(id, liveLimit(now));
      if (r?.why === "unknown") throw new Error("the screen or the charger can't be read"); // not nothing, nor to be written
      return r?.order ?? null;
    },
    here: pdcInstalled,
    running: (id) => !!(Router as any).RunningApps?.some((a: any) => Number(a.appid) === id),
    write: (w, live) => (op = panelWrite(appid, pdcKey(appid) || w.key, w.watts, w.fps ?? null, live, !(w.for as Partial<O.Asked> | undefined)?.over)).write(),
    read: async (id) => {
      const now = await pdcTdp(id);
      await op?.seen(now);
      return !now || now.native ? null : now.own ? { watts: now.watts, fps: now.auto ? now.targetFps : null } : { watts: null, fps: null };
    },
    done: tdpPendingDone,
    tried: tdpPendingTried,
    sleep: pause,
  }, appid);
  await (op as ReturnType<typeof panelWrite> | null)?.end();
  if (!r) return;
  const { w, result } = r;
  if (result.state !== "applied" && w.tried) return; // said the first time; the panel shows it
  const game = appName(appid), parts = partList(["power"]);
  toaster.toast({
    title: "SweetSpot",
    body: result.state === "applied"
      ? t("toast.tdp.pushed", { game, what: w.fps ? t("tdp.what.auto", { fps: w.fps }) : `${w.watts} W` })
      : `${game}: ${t(result.state === "failed" ? "caps.line.notApplied" : "result.unconfirmed", { parts })}`,
    icon: <AllyIcon size={28} />,
  } as any);
}

// Samples 3 s of FPS every 30 s while the game is in the foreground and sends it to the backend (per-session log).
const sampling = new Set<number>();
const starts = new Map<number, number>(); // how many times each game has been opened, as the backend tells it
async function sampleSession(appid: number) {
  starts.set(appid, (starts.get(appid) ?? 0) + 1); // (opened again while the one before is still being waited for, too)
  if (sampling.has(appid)) return;
  sampling.add(appid);
  try {
    await new Promise((r) => setTimeout(r, 60000)); // let the initial loading pass
    // Open by Steam's list. null: there's no list, or it fails. That leaves a reading out, but only a list without it is a close, whatever Steam gives as the one on screen
    const open = orIf(() => ((Router as any).RunningApps?.some((a: any) => Number(a.appid) === appid) ?? null) as boolean | null, null);
    const on = orIf(() => open() === true && Number((Router as any).MainRunningApp?.appid) === appid, false);
    // Closed, or another one is on screen: its warnings are about nothing the player has in front. Steam not saying isn't that
    const gone = orIf(() => open() === false || ![0, appid].includes(Number((Router as any).MainRunningApp?.appid) || 0), false);
    const unsaid = new Set<string>(); // what came too late to be shown: the backend looks at it again once the game's back
    let of = starts.get(appid);
    // Opened again since it was last asked: what was read, and what wasn't shown, was the session's before. Steam may have given it as on screen all along
    const another = () => {
      if (starts.get(appid) === of) return false;
      of = starts.get(appid), unsaid.clear();
      return true;
    };
    while (open() !== false) {
      if (on()) {
        another();
        // 4 s of FPS with our own reader (Panel as fallback). The player may leave the game while it's being read, and be back by the end:
        // what isn't drawn meanwhile would look like a freeze, and that reading isn't the game's
        const f = await whileOn(on, () => readFps(appid, 4));
        let avg = !another() && f ? f.avg : null;
        if (f && avg != null) await addFps(appid, avg, f.low, f.n, f.source).catch(() => {});
        // In-game warnings: suggestions only, tapping opens SweetSpot on the game
        if (another()) avg = null;
        const said = await liveCheck(appid, avg, [...unsaid]).catch(() => null);
        const warns = starts.get(appid) === of ? said : null;
        if (warns) unsaid.clear();
        for (const w of warns ?? []) {
          if (gone()) {
            if (w.kind !== "fps") unsaid.add(w.kind); // (the panel keeps that one)
            continue;
          }
          toaster.toast({
            title: `${w.kind === "temp" ? "🌡" : w.kind === "fps" ? "⚠" : "🔋"} ${appName(appid)}: ${w.title}`,
            body: w.body,
            icon: <AllyIcon size={28} />,
            duration: 10000,
            onClick: () => {
              if (!on()) return; // an old one, or Steam doesn't say: the panel could open on another game
              // From the Notifications list Decky closes the side menu right after this: open it once that's done
              clearTimeout(opening); // (the last one pressed is the one that counts, whether it goes to the game's page or not)
              opening = setTimeout(() => {
                if (!on()) return;
                lastTab = "perfil";
                openAllyTab();
              }, 300);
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

let opening: ReturnType<typeof setTimeout> | undefined;
/** A game's notice, or its row on the list, pressed: to its page, and the panel there (on that tab) if it's that game the panel would be about: the one on screen or, with
 * none, as after a crash, the page's. Another one, or one Steam can't tell, and neither the panel nor its tab are touched. Only the last one pressed
 * opens it: the page of the one before may still be there while the last one's comes. */
function openOn(appid: number, tab?: TabKey) {
  clearTimeout(opening);
  Navigation.Navigate(`/library/app/${appid}`);
  opening = setTimeout(() => {
    if (orIf(steamAppId, null)() !== appid) return;
    if (tab) lastTab = tab;
    openAllyTab();
  }, 400);
}

function onAllyEvent(kind: string, appid: number, detail: string) {
  if (kind === "steam_perf") {
    // The backend's power and FPS limits for a game, written into Steam's own settings (src/steamperf.ts)
    try {
      steamPerfWant(appid, JSON.parse(detail));
    } catch {}
    return;
  }
  if (kind === "steam_trial") {
    // a controlled trial's temporary power limit (block U2.2), or the original put back
    try {
      steamPerfTrial(appid, JSON.parse(detail));
    } catch {}
    return;
  }
  if (kind === "trial") {
    // the trial's notices (block U2.3): its screens reload, a few are also a toast
    try {
      trialEvent(appid, JSON.parse(detail));
    } catch {}
    return;
  }
  const name = appName(appid);
  if (kind === "notice") {
    // At launch (first time: getting to know it; later: goal and state) and after the first close
    let d: any = {};
    try {
      d = JSON.parse(detail);
    } catch {}
    const open = () => openOn(appid, "perfil");
    const show = (title: string, body: string, duration = 5000) =>
      toaster.toast({ title, body, icon: <AllyIcon size={28} />, duration, onClick: open } as any);
    if (d.kind === "learning") show("SweetSpot", t("notice.learning", { game: name }), 7000);
    else if (d.kind === "first_close") show("SweetSpot", t("notice.firstClose", { game: name }), 8000);
    else if (d.kind === "gfx_applied")
      show("SweetSpot", t("notice.gfxApplied", { game: name, goal: PRESET_LABEL[d.preset as PresetKey] ?? d.preset }));
    else if (d.kind === "gfx_failed") show("SweetSpot", t("notice.gfxFailed", { game: name, error: d.error ?? "" }), 8000);
    else if (d.kind === "improve") {
      const c = d.change ?? {};
      const body =
        c.kind === "cause_pending"
          ? t("notice.causePending", { game: name })
          : c.kind === "cant_reach"
          ? t("notice.cantReach", { game: name, fps: c.target })
          : t("notice.improve", { game: name });
      show("SweetSpot", body, 8000);
    }
    else if (d.kind === "status") {
      void (async () => {
        let w: number | null = d.watts ?? null;
        // (without them if Power Control takes long: it's the notice of the game that has just opened)
        if (w == null) w = await Promise.race([pdcTdp(appid).then((p) => (p?.own ? p.watts : null)).catch(() => null), new Promise<null>((ok) => setTimeout(() => ok(null), 2000))]);
        const goal = d.preset ? PRESET_LABEL[d.preset as PresetKey] ?? d.preset : null;
        const parts = [d.fps ? `${d.fps} FPS` : null, w ? `${w} W` : null].filter(Boolean).join(" · ");
        // the backend's state, the same as the panel's; without it, never "optimized"
        if (d.state) show(`${name} · ${stateLabel(d.state)}`, [goal, parts].filter(Boolean).join(" · "));
        else show(name, goal ? t("notice.notOptimizedGoal", { goal }) : t("notice.notOptimized"));
      })();
    }
    return;
  }
  if (kind === "learn_cmd") {
    // "Learn this game": the backend asks Steam to open or close the game. Closing through Steam is the last resort,
    // after Alt+F4: Steam ends a Windows game's processes and it may not save (its file is put back anyway)
    try {
      if (detail === "run") SteamClient.Apps.RunGame(steamGameId(appid), "", -1, 100);
      else SteamClient.Apps.TerminateApp(steamGameId(appid), false);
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
  if (kind === "tdp_pending") return void pushPendingTdp(appid); // it waited to know where the game is being played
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
    researchEvent(appid, detail);
    researchListeners.forEach((f) => f(appid));
    toaster.toast({
      title: d.ok ? t("event.research.ok", { game: name }) : t("event.research.fail", { game: name }),
      body: d.ok
        ? t("event.research.body", { n: d.presets, confidence: d.confidence })
        : d.error,
      icon: <AllyIcon size={28} />,
      duration: 8000,
      onClick: () => openOn(appid, "perfil"),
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
      onClick: () => openOn(appid, "juego"),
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
      onClick: () => openOn(appid),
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

// Registers only its own tab, and has Decky rebuild the menu's plugin tabs when it does (qamTabs.ts). It does not touch
// the menu's render function: when it was replaced, two copies of the plugin (e.g. after a rename) chained unloaded
// code and Steam froze.
//
// If the tabs can't be rebuilt, Steam keeps the panel of the previous version until it restarts. The tab therefore
// mounts QamHost, which renders whichever version registered last in window[QAM_UI] and re-renders when a new one does.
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
  resetSteamTabs();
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
  resetSteamTabs();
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
  const [got, setGot] = useState<{ appid: number; r: Awaited<ReturnType<typeof gameStatus>> } | null>(null);
  const st = got?.appid === appid ? got.r : null; // (Steam may go from one game's page to another's with this same button)
  useEffect(() => {
    setGot(null); // nor is it kept for when it comes back to that one: a shortcut may open another game by then
    let alive = true, asked = 0, told = 0;
    const load = () => {
      const k = ++asked;
      gameStatus(appid)
        .then((r) => {
          if (!alive || k < told) return; // a newer look has already answered
          told = k;
          setGot({ appid, r });
        })
        .catch(() => {});
    };
    load();
    // the panel saved a new state for this game (e.g. after Optimize from the side menu)
    const f = (e: Event) => (e as CustomEvent).detail === appid && load();
    window.addEventListener(PANEL_SAVED, f);
    return () => {
      alive = false;
      window.removeEventListener(PANEL_SAVED, f);
    };
  }, [appid]);
  const ps = (st as any)?.panel as PanelState | undefined;
  const gfxOk = (st as any)?.gfx_optimized as string | undefined;
  const e = st?.eval;
  const judged = (e?.perf as { target?: number | null } | undefined)?.target; // the FPS it holds, not the ones of the panel's last look
  // The backend's state, the same as the panel's
  const label = e
    ? stateLabel(e.state.code) + (e.state.code === "optimized" && judged ? ` · ${judged} FPS` : "")
    : ps?.state === "optimized" // without the backend's answer: neither optimized nor applied, that only the evaluation says
      ? t("list.unchecked")
      : ps?.state === "improve"
      ? t("v8.state.improve")
      : ps?.state === "learning"
      ? `${t("v8.state.learning")}…`
      : ps?.state === "to_learn"
      ? t("v8.state.toLearn")
      : ps
      ? t("v8.state.notOptimized")
      : st?.has_profile || gfxOk
      ? t("list.unchecked") // like the game list: only the graphics are known until the panel looks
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
          // neutral: it informs, it doesn't nag
          background: "rgba(35,38,46,.92)",
          color: "#dcdedf",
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
  steamPerfStart();
  steamPerfReady().catch(() => {});
  checkUpdates(false, true).catch(() => {}); // on each Steam start (the backend may have stayed loaded) and after an update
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
    launchAsked.end();
    removeQamTab();
    routerHook.removePatch("/library/app/:appid", libraryPatch);
    removeEventListener("ally_event", listener);
    steamPerfStop();
  },
  };
});
