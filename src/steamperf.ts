// Steam's own performance settings: the power limit and the framerate limit, kept in the game's own Steam profile.
//
// Steam loads a performance profile when a game opens and applies it again after resume; anything set outside it
// (SteamOS Manager, gamescope) is overwritten a few seconds later. So SweetSpot turns on Steam's per-game profile
// for the game ("Use per-game profile") and writes its values there, once. From then on Steam applies them itself,
// other games keep theirs, and Steam's sliders edit the same values: a change by the player stays, and is reported
// to the backend so the panel shows it as "Yours".
//
// Steam only edits the profile of the game on screen, so a value waits until that game's profile is loaded.
// The settings are protobuf messages (CMsgClientSettings, CMsgSystemPerfState / CMsgSystemPerfUpdateSettings)
// passed as bytes or base64; only the fields below are read or written.

import { callable } from "@decky/api";

declare const SteamClient: any;

const F_FPS = 21002; // gamescope_app_target_framerate
const F_FPS_ON = 21003; // gamescope_enable_app_target_framerate
const F_FPS_OFF = 21004; // gamescope_disable_framelimit
const F_REFRESH = 21005; // gamescope_display_refresh_rate
const F_TDP_ON = 22001; // steamos_tdp_limit_enabled
const F_TDP = 22002; // steamos_tdp_limit
const STEAM_UI = 769; // current_game_id with no game on screen

/** watts / fps: write them (watts 0 = power limit off, fps 0 = no limit); off: back to the profile every game
 * shares; enable: the game's per-game profile isn't on yet. */
type Want = { watts?: number; fps?: number; refresh?: number; off?: boolean; enable?: boolean; req?: number };

const steamWritten = callable<[appid: number, data: string], boolean>("steam_written");
const steamTrialWritten = callable<[appid: number, data: string], boolean>("steam_trial_written");

/** A controlled trial's temporary power limit (block U2.2), kept apart from SweetSpot's own limits: the second
 * limit for one session, or the original put back. Answered with the trial's id and request number, and with
 * Steam's own values before the write (restored as they were). */
type TrialWant = { tid: string; req: number; watts: number; restore?: boolean; before?: { on?: number; tdp?: number } };
const trialWanted = new Map<number, TrialWant>();
let trialEnabled = 0; // game whose per-game profile was made sure of for a trial's write in this session

const settings = new Map<number, number>();
const wanted = new Map<number, Want>();
let current = 0; // the game whose profile Steam has loaded (0: none)
let loading = false; // Steam said which game is on screen but hasn't sent its settings yet
let loadTimer: ReturnType<typeof setTimeout> | undefined;
let enabled = 0; // game whose per-game profile we just turned on: its values go in once Steam has loaded it
let ours = new Map<number, number>(); // field -> value we wrote in this game's session (not the player's)
const handles: { unregister(): void }[] = [];
const seen = { settings: 0, perf: 0, err: "" };

function varint(n: number): number[] {
  const out: number[] = [];
  do {
    let b = n % 128;
    n = Math.floor(n / 128);
    if (n) b |= 0x80;
    out.push(b);
  } while (n);
  return out;
}

const field = (num: number, value: number) => [...varint(num * 8), ...varint(value)];
const bytesField = (num: number, bytes: number[]) => [...varint(num * 8 + 2), ...varint(bytes.length), ...bytes];
const b64 = (bytes: number[]) => btoa(String.fromCharCode(...bytes));

/** Top-level varint fields of a protobuf message. */
function parseInts(buf: ArrayBuffer | Uint8Array): Map<number, number> {
  const u = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  const ints = new Map<number, number>();
  let i = 0;
  const v = () => {
    let r = 0, s = 1, c;
    do {
      c = u[i++];
      r += (c & 0x7f) * s;
      s *= 128;
    } while (c & 0x80 && i < u.length);
    return r;
  };
  while (i < u.length) {
    const key = v(), f = Math.floor(key / 8), w = key & 7;
    if (w === 0) ints.set(f, v());
    else if (w === 2) {
      const len = v(); // not "i += v()": that adds to i as it was before v() moved it
      i += len;
    }
    else if (w === 5) i += 4;
    else if (w === 1) i += 8;
    else break;
  }
  return ints;
}

function setSetting(num: number, value: number) {
  ours.set(num, value);
  if (settings.get(num) === value) return;
  SteamClient.Settings.SetSetting(b64(field(num, value)));
  settings.set(num, value);
}

/** Steam's "Use per-game profile" for a game. */
function perGameProfile(appid: number, on: boolean) {
  const perApp = field(14, on ? 1 : 0); // is_game_perf_profile_enabled
  const delta = bytesField(2, perApp); // settings_delta.per_app
  SteamClient.System.Perf.UpdateSettings(b64([...field(1, appid), ...bytesField(3, delta)]));
}

function flush() {
  if (!current || loading) return;
  const w = wanted.get(current);
  if (!w) {
    flushTrial();
    return;
  }
  const appid = current;
  if (w.off) {
    wanted.delete(appid);
    perGameProfile(appid, false);
    ours = new Map();
    steamWritten(appid, JSON.stringify({ off: true })).catch(() => {});
    flushTrial();
    return;
  }
  if (w.enable && enabled !== appid) {
    // Turning it on makes Steam load the game's own profile (new: a copy of the shared one) a moment later;
    // written before that, our values would land in the shared one. Wait for those settings.
    perGameProfile(appid, true);
    enabled = appid;
    wait(5000);
    return;
  }
  wanted.delete(appid);
  try {
    write(appid, w);
  } catch (e) {
    // Steam refused: the backend keeps these parts unapplied (and pending: sent again when the game is on screen)
    const failed: Record<string, any> = { failed: true, req: w.req };
    for (const k of ["watts", "fps", "refresh"] as const) if (w[k] != null) failed[k] = w[k];
    steamWritten(appid, JSON.stringify(failed)).catch(() => {});
  }
  flushTrial();
}

/** The trial's write, after SweetSpot's own ones, into the game's per-game profile while the game is on screen. */
function flushTrial() {
  if (!current || loading) return;
  const t = trialWanted.get(current);
  if (!t) return;
  const appid = current;
  if (trialEnabled !== appid && enabled !== appid) {
    // the game's own profile, not the shared one: turned on (nothing happens if it already is), then loaded
    perGameProfile(appid, true);
    trialEnabled = appid;
    wait(5000);
    return;
  }
  trialWanted.delete(appid);
  const before = { on: settings.get(F_TDP_ON), tdp: settings.get(F_TDP) };
  try {
    const b = t.restore ? t.before : undefined;
    if (b && b.on === 0) setSetting(F_TDP_ON, 0);
    else {
      setSetting(F_TDP_ON, 1);
      setSetting(F_TDP, b && b.tdp != null ? b.tdp : t.watts);
    }
    steamTrialWritten(appid, JSON.stringify({ tid: t.tid, req: t.req, watts: t.watts, before })).catch(() => {});
  } catch {
    steamTrialWritten(appid, JSON.stringify({ tid: t.tid, req: t.req, failed: true })).catch(() => {});
  }
}

/** A trial's temporary limit for a game: written now if that game is on screen, else when it is. */
export function steamPerfTrial(appid: number, want: TrialWant) {
  trialWanted.set(appid, want);
  flush();
}

function write(appid: number, w: Want) {
  perGameProfile(appid, true); // already on: Steam does nothing
  const done: Record<string, any> = {};
  if (w.watts != null) {
    if (w.watts === 0) setSetting(F_TDP_ON, 0);
    else {
      setSetting(F_TDP_ON, 1);
      setSetting(F_TDP, w.watts);
    }
    done.watts = w.watts;
  }
  if (w.refresh != null) {
    // screens without variable refresh rate (Steam Deck): the refresh rate follows the FPS target where it can.
    // Before the FPS limit: "no limit" is the refresh rate the screen will have
    setSetting(F_REFRESH, w.refresh);
    done.refresh = w.refresh;
  }
  if (w.fps != null) {
    // no limit: the screen's refresh rate, like Steam's slider at its top
    setSetting(F_FPS_OFF, 0);
    setSetting(F_FPS_ON, 1);
    setSetting(F_FPS, w.fps || w.refresh || settings.get(F_REFRESH) || 60);
    done.fps = w.fps;
  }
  if (w.req != null) done.req = w.req; // which request this answers: an older answer never confirms a newer one
  steamWritten(appid, JSON.stringify(done)).catch(() => {});
}

/** What SweetSpot still has to write in a game's Steam profile (the backend sends all of it each time): written
 * now if that game is on screen, else when it is. */
export function steamPerfWant(appid: number, want: Want) {
  wanted.set(appid, want);
  flush();
}

function onSettings(buf: ArrayBuffer) {
  seen.settings++;
  const ints = parseInts(buf);
  const changed: number[] = [];
  for (const f of [F_FPS, F_FPS_ON, F_FPS_OFF, F_REFRESH, F_TDP_ON, F_TDP]) {
    if (ints.has(f) && settings.get(f) !== ints.get(f)) {
      settings.set(f, ints.get(f)!);
      changed.push(f);
    }
  }
  if (loading) {
    // the game's settings are in: ours can go on top of them now
    loading = false;
    clearTimeout(loadTimer);
    flush();
    return;
  }
  // Steam's sliders moved while a game is on screen: the player's value stays in its profile (the backend keeps
  // it only for games whose profile SweetSpot wrote)
  if (!current) return;
  const d: Record<string, number> = {};
  const wattsNow = settings.get(F_TDP_ON) === 0 ? 0 : settings.get(F_TDP)!;
  const oursW = ours.get(F_TDP_ON) === 0 ? 0 : ours.get(F_TDP);
  if ((changed.includes(F_TDP) || changed.includes(F_TDP_ON)) && wattsNow !== oursW) {
    d.watts = wattsNow; // 0: the player switched Steam's power limit off
    ours.set(F_TDP_ON, wattsNow ? 1 : 0);
    if (wattsNow) ours.set(F_TDP, wattsNow);
  }
  const fpsNow = settings.get(F_FPS_OFF) === 1 ? settings.get(F_REFRESH) ?? 0 : settings.get(F_FPS) ?? 0;
  if ((changed.includes(F_FPS) || changed.includes(F_FPS_OFF)) && fpsNow !== ours.get(F_FPS)) {
    ours.set(F_FPS, fpsNow);
    d.fps = fpsNow >= (settings.get(F_REFRESH) ?? Infinity) ? 0 : fpsNow; // at the refresh rate: no limit
  }
  if (Object.keys(d).length) steamWritten(current, JSON.stringify({ ...d, player: true })).catch(() => {});
}

function onPerfState(buf: ArrayBuffer) {
  seen.perf++;
  const g = parseInts(buf).get(3) ?? 0; // current_game_id
  const game = g > 0 && g !== STEAM_UI ? g : 0;
  if (game === current) return;
  current = game;
  ours = new Map();
  enabled = 0;
  trialEnabled = 0;
  // Steam sends the game's settings right after this; written before them, ours would land in the previous ones
  wait(3000);
}

/** Hold writes until Steam sends the settings it is loading (or, if it sends none, they were already these). */
function wait(ms: number) {
  loading = true;
  clearTimeout(loadTimer);
  loadTimer = setTimeout(() => {
    loading = false;
    flush();
  }, ms);
}

export function steamPerfStart() {
  // for tests over CDP: what this module knows
  (window as any).__sweetspotSteamPerf = () => ({ seen, current, loading, wanted: [...wanted], trial: [...trialWanted], ours: [...ours], settings: [...settings] });
  const perf = SteamClient.System?.Perf;
  if (!SteamClient.Settings?.RegisterForSettingsArrayChanges || !perf?.RegisterForStateChanges) {
    seen.err = "no API";
    return;
  }
  const guard = (f: (b: ArrayBuffer) => void) => (b: ArrayBuffer) => {
    try {
      f(b);
    } catch (e) {
      seen.err = String(e);
    }
  };
  handles.push(SteamClient.Settings.RegisterForSettingsArrayChanges(guard(onSettings)));
  handles.push(perf.RegisterForStateChanges(guard(onPerfState)));
}

export function steamPerfStop() {
  clearTimeout(loadTimer);
  for (const h of handles.splice(0)) {
    try {
      h.unregister();
    } catch {
      /* already gone */
    }
  }
}
