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
import { trialQueue, type TrialWant } from "./trialqueue";

declare const SteamClient: any;

const F_FPS = 21002; // gamescope_app_target_framerate
const F_FPS_ON = 21003; // gamescope_enable_app_target_framerate
const F_FPS_OFF = 21004; // gamescope_disable_framelimit
const F_REFRESH = 21005; // gamescope_display_refresh_rate
const F_TDP_ON = 22001; // steamos_tdp_limit_enabled
const F_TDP = 22002; // steamos_tdp_limit
const FIELDS = [F_FPS, F_FPS_ON, F_FPS_OFF, F_REFRESH, F_TDP_ON, F_TDP];
const WHOLE = 12; // from how many settings on a message is all of them
const STEAM_UI = 769; // current_game_id with no game on screen

/** watts / fps: write them (watts 0 = power limit off, fps 0 = no limit); off: back to the profile every game
 * shares; enable: the game's per-game profile isn't on yet. */
type Want = { watts?: number; fps?: number; refresh?: number; off?: boolean; enable?: boolean; req?: number };

const steamWritten = callable<[appid: number, data: string], boolean>("steam_written");
/** Right before writing: does this very request still stand? The player may have changed their mind since it was handed over. */
const steamPerfCheck = callable<[appid: number, data: string], boolean>("steam_perf_check");
const steamTrialWritten = callable<[appid: number, data: string], boolean>("steam_trial_written");
const steamTrialCheck = callable<[appid: number, data: string], boolean>("steam_trial_check");

/** A controlled trial's temporary power limit (block U2.2), kept apart from SweetSpot's own limits: the second
 * limit for one session, or the verified original put back (src/trialqueue.ts). */
const trials = trialQueue({
  current: () => (loading ? 0 : current),
  ready: (appid) => {
    if (loading || current !== appid) return false;
    return ownReady(appid); // the game's own profile, not everybody's
  },
  check: (appid, w) => steamTrialCheck(appid, JSON.stringify(w)),
  write: (appid, w) => {
    put = appid;
    const before = { on: settings.get(F_TDP_ON), tdp: settings.get(F_TDP) };
    setSetting(F_TDP_ON, 1);
    setSetting(F_TDP, w.watts);
    return before;
  },
  answer: (appid, data) => {
    steamTrialWritten(appid, JSON.stringify(data)).catch(() => {});
  },
});

const settings = new Map<number, number>();
const wanted = new Map<number, Want>();
let stands: Want | null = null; // the request the backend has just said still stands, with this game on screen
let asking: Want | null = null;
const TURN_ON_MS = 5000, TURN_ON_TRIES = 3;
/** The game's own profile being turned on: asked for, and not confirmed by Steam yet. shared: the power limit in everybody's. */
let turning: { appid: number; tries: number; shared: number; timer?: ReturnType<typeof setTimeout>; gaveUp?: boolean } | null = null;
let unread: { appid: number; tries: number; timer?: ReturnType<typeof setTimeout> } | null = null; // its power limit can't be read
let backTimer: ReturnType<typeof setTimeout> | undefined; // a profile turned on for nothing, to be turned off again
let stopped = false;
let put = 0; // the game SweetSpot has written something in, in this session
let copied: { appid: number; shared: number } | null = null; // turned on by SweetSpot in this session, and loaded
let offTimer: ReturnType<typeof setTimeout> | undefined;
let ownProfile = 0; // the game whose own performance profile is in use (0: everybody's)
let current = 0; // the game whose profile Steam has loaded (0: none)
let loading = false; // Steam said which game is on screen but hasn't sent its settings yet
let loadTimer: ReturnType<typeof setTimeout> | undefined;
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

const tdpNow = () => (settings.get(F_TDP_ON) === 1 ? settings.get(F_TDP) ?? 0 : 0);

/** Steam says that the profile in use is this game's own. If not, it's turned on, and nothing is written till Steam says so: written
 * before, it would land in everybody's. Steam not saying it leaves everything waiting, however long it takes. */
function ownReady(appid: number): boolean {
  if (ownProfile === appid) return true;
  if (!turning || turning.appid !== appid) turning = { appid, tries: 0, shared: tdpNow() };
  const mine = turning;
  if (mine.timer || mine.gaveUp) return false;
  const ask = () => {
    if (turning !== mine || current !== appid) return;
    if (mine.tries >= TURN_ON_TRIES) {
      mine.timer = undefined;
      mine.gaveUp = true; // asked again when the game comes on screen again, or for a new request; written if Steam says it at last
      const w = wanted.get(appid);
      if (w && !w.off) steamWritten(appid, JSON.stringify({ failed: true, req: w.req, ...values(w) })).catch(() => {});
      return;
    }
    mine.tries++;
    perGameProfile(appid, true);
    mine.timer = setTimeout(ask, TURN_ON_MS);
  };
  ask();
  return false;
}
function stopTurning() {
  clearTimeout(turning?.timer);
  turning = null;
}
/** Steam's settings as they are right now: it sends them to whoever subscribes, and there's no other way to ask. false: no answer. */
function fresh(): Promise<boolean> {
  return new Promise((res) => {
    let h: { unregister(): void } | undefined, done = false;
    const end = (ok: boolean) => {
      if (done) return;
      done = true;
      clearTimeout(limit);
      setTimeout(() => { try { h?.unregister(); } catch { /* already gone */ } }, 0);
      res(ok);
    };
    const limit = setTimeout(() => end(false), 2000);
    try {
      h = SteamClient.Settings.RegisterForSettingsArrayChanges((b: ArrayBuffer) => {
        const ints = parseInts(b);
        // The answer is all of them; a change of something else, just then, is one or two. A limit never used may not be among them
        if (done || (!ints.has(F_TDP_ON) && ints.size < WHOLE)) return;
        if (!ints.has(F_TDP_ON)) ints.set(F_TDP_ON, 0);
        // what there is, whoever put it there: not a change of the player's (those come by themselves; one missed is told by its value)
        for (const f of FIELDS) if (ints.has(f)) settings.set(f, ints.get(f)!);
        end(true);
      });
    } catch {
      end(false);
    }
  });
}
/** The power limit in force isn't known: nothing is written over it. Asked again a few times, and then when Steam says something. */
function waitUnread(appid: number, w: Want) {
  if (unread?.appid !== appid) unread = { appid, tries: 0 };
  const mine = unread;
  if (mine.timer) return;
  if (++mine.tries > TURN_ON_TRIES) {
    if (mine.tries === TURN_ON_TRIES + 1) steamWritten(appid, JSON.stringify({ failed: true, req: w.req, ...values(w) })).catch(() => {});
    return;
  }
  mine.timer = setTimeout(() => { mine.timer = undefined; if (unread === mine) flush(); }, TURN_ON_MS);
}
const values = (w: Want) => Object.fromEntries((["watts", "fps", "refresh"] as const).filter((k) => w[k] != null).map((k) => [k, w[k]]));

function flush() {
  if (stopped || !current || loading) return;
  const w = wanted.get(current);
  if (!w) {
    flushTrial();
    return;
  }
  const appid = current;
  if (w.off) {
    wanted.delete(appid);
    perGameProfile(appid, false);
    ownProfile = 0; // by SweetSpot: not something the player did. The next write turns it on again, and waits
    copied = null;
    stopTurning();
    ours = new Map();
    steamWritten(appid, JSON.stringify({ off: true })).catch(() => {});
    flushTrial();
    return;
  }
  if (w.req != null && stands !== w) {
    // asked now, with the game's profile loaded: never written on the strength of what was wanted when it was handed over
    void check(appid, w);
    return;
  }
  if (!ownReady(appid)) return; // asked again once it's on, with what Steam loaded in it
  wanted.delete(appid);
  try {
    write(appid, w);
  } catch (e) {
    // Steam refused: the backend keeps these parts unapplied (and pending: sent again when the game is on screen)
    steamWritten(appid, JSON.stringify({ failed: true, req: w.req, ...values(w) })).catch(() => {});
  }
  flushTrial();
}

async function check(appid: number, w: Want) {
  if (asking === w) return;
  asking = w;
  let ok: boolean | null;
  const known = await fresh();
  if (wanted.get(appid) !== w || current !== appid || loading) {
    if (asking === w) asking = null;
    flush(); // replaced, dropped, or another profile on its way in meanwhile
    return;
  }
  if (!known && w.watts) {
    asking = null;
    waitUnread(appid, w);
    return;
  }
  unread = null;
  try {
    // and the power limit that's really in the profile in use: in the game's own it may be the player's. shared: what everybody's had
    // when SweetSpot turned this one on
    const there = { own: ownProfile === appid, watts: tdpNow(), ...(copied?.appid === appid ? { shared: copied.shared } : {}) };
    ok = (await steamPerfCheck(appid, JSON.stringify({ ...w, there }))) === true;
  } catch {
    ok = null; // it can't say: not written; it stays for the next time the game comes on screen, or the next request
  }
  if (asking === w) asking = null;
  if (wanted.get(appid) !== w) {
    flush(); // replaced or dropped while asking
    return;
  }
  if (ok === null) return;
  if (current !== appid || loading) return; // left the screen, or loading again: asked again then
  if (ok) stands = w;
  else {
    wanted.delete(appid);
    if (copied?.appid === appid && put !== appid)
      // turned on for this, and there's nothing to write after all: back as the player had it (unless something else is left to do)
      backTimer = setTimeout(() => {
        if (stopped || current !== appid || copied?.appid !== appid || put === appid || wanted.has(appid) || trials.pending().some(([a]) => a === appid)) return;
        perGameProfile(appid, false);
        ownProfile = 0;
        copied = null;
      }, 3000);
  }
  flush();
}

function flushTrial() {
  void trials.flush();
}

/** A trial's temporary limit for a game: written now if that game is on screen, else when it is. */
export function steamPerfTrial(appid: number, want: TrialWant) {
  trials.want(appid, want);
  if (turning?.gaveUp) turning = null;
  flush();
}

function write(appid: number, w: Want) {
  put = appid;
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
  if (turning?.gaveUp) turning = null;
  if (!unread?.timer) unread = null;
  flush();
}

function onSettings(buf: ArrayBuffer) {
  seen.settings++;
  const ints = parseInts(buf);
  const changed: number[] = [];
  for (const f of FIELDS) {
    if (ints.has(f) && settings.get(f) !== ints.get(f)) {
      settings.set(f, ints.get(f)!);
      changed.push(f);
    }
  }
  if (turning && !turning.gaveUp) return; // another profile on its way in: not the player's doing
  if (loading) {
    // the game's settings are in: ours can go on top of them now
    loading = false;
    clearTimeout(loadTimer);
    flush();
    return;
  }
  if (unread && !unread.timer && wanted.has(current)) {
    unread = null;
    setTimeout(flush, 0); // it answers again
  }
  // Steam's sliders moved while a game is on screen: the player's value stays in its profile (the backend keeps
  // it only for games whose profile SweetSpot wrote)
  if (!current) return;
  const d: Record<string, number> = {};
  const wattsNow = settings.get(F_TDP_ON) === 0 ? 0 : settings.get(F_TDP)!;
  const oursW = ours.get(F_TDP_ON) === 0 ? 0 : ours.get(F_TDP);
  if ((changed.includes(F_TDP) || changed.includes(F_TDP_ON)) && wattsNow !== oursW) {
    trials.playerChanged(current); // at once: a trial's write queued or being checked must not land on it
    d.watts = wattsNow; // 0: the player switched Steam's power limit off
    ours.set(F_TDP_ON, wattsNow ? 1 : 0);
    if (wattsNow) ours.set(F_TDP, wattsNow);
  }
  const fpsNow = settings.get(F_FPS_OFF) === 1 ? settings.get(F_REFRESH) ?? 0 : settings.get(F_FPS) ?? 0;
  if ((changed.includes(F_FPS) || changed.includes(F_FPS_OFF)) && fpsNow !== ours.get(F_FPS)) {
    ours.set(F_FPS, fpsNow);
    d.fps = fpsNow >= (settings.get(F_REFRESH) ?? Infinity) ? 0 : fpsNow; // at the refresh rate: no limit
  }
  if (Object.keys(d).length) clearTimeout(backTimer), (copied = null); // the player is using it: it's not SweetSpot's to turn off
  if (Object.keys(d).length) steamWritten(current, JSON.stringify({ ...d, player: true, own: ownProfile === current })).catch(() => {});
}

function onPerfState(buf: ArrayBuffer) {
  seen.perf++;
  const ints = parseInts(buf), g = ints.get(3) ?? 0; // current_game_id
  const was = ownProfile;
  ownProfile = ints.get(4) ?? 0; // active_profile_game_id
  const game = g > 0 && g !== STEAM_UI ? g : 0;
  if (game === current) {
    if (!game || was === ownProfile) return;
    stands = null;
    if (ownProfile === game) {
      // The game's own profile is in use, asked for by SweetSpot or not: its settings come now, and they're looked at before anything
      if (turning?.appid === game) copied = { appid: game, shared: turning.shared };
      stopTurning();
      wait(3000);
    } else if (was === game) {
      // "Use per-game profile" turned off with the game on screen. Still off a moment later: nothing in it is in force any more
      copied = null;
      wait(3000);
      clearTimeout(offTimer);
      offTimer = setTimeout(() => {
        if (current === game && ownProfile !== game && !turning && !wanted.has(game)) steamWritten(game, JSON.stringify({ player: true, off: true, own: false, profile: true })).catch(() => {});
      }, 3000);
    }
    return;
  }
  current = game;
  stands = null;
  ours = new Map();
  copied = null;
  put = 0;
  clearTimeout(unread?.timer);
  unread = null;
  stopTurning();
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
  stopped = false;
  // for tests over CDP: what this module knows
  (window as any).__sweetspotSteamPerf = () => ({ seen, current, loading, wanted: [...wanted], trial: trials.pending(), ours: [...ours], settings: [...settings] });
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
  clearTimeout(offTimer);
  clearTimeout(backTimer);
  clearTimeout(unread?.timer);
  stopTurning();
  stopped = true; // a newer copy of the plugin may be at it already
  wanted.clear();
  for (const h of handles.splice(0)) {
    try {
      h.unregister();
    } catch {
      /* already gone */
    }
  }
}
