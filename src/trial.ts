// "Comparar dos límites de potencia": which screen the controlled trial shows (block U2.3, docs/design/u2 screens
// 10–23). Pure: the trial's state comes from the backend (trial_get, py_modules/advisor/trial.py, block U2.2) and
// this module only picks the screen, its texts (i18n keys with their values) and the actions it offers. Tested with
// node (tests/frontend/trial.test.ts): every key must exist in both languages.
//
// The engine decides; this never says more than it knows: a limit is "confirmed" only once read back, a restore is
// never announced before it is read back, a value the player set is theirs.

// evidence.py's reasons as the Measure tab names them (src/measure.ts reasonKey: same keys, kept in step)
const CHANGED_ORDER = ["unknown", "plugged", "power", "fps_limit", "goal", "target", "gfx"];
function reasonKey(why: string): string {
  if (why.startsWith("changed:")) {
    const keys = why.slice(8).split(",");
    return `r.changed.${CHANGED_ORDER.find((x) => keys.includes(x)) ?? keys[0]}`;
  }
  return `r.${why}`;
}

export type TrialLive = {
  n: number;
  valid_s: number;
  needed_s: number;
  limit: number | null;
  moved: boolean;
  cut: string | null;
  started: boolean;
};
export type TrialSession = {
  at?: string | null;
  sid?: string | null;
  limit?: number | null;
  win_min?: number | null;
  fps?: number | null;
  w?: number | null;
  ok?: boolean;
  why?: string | null;
};
export type TrialResult = {
  comparable: boolean;
  confidence?: "high" | "low";
  limit?: [number, number];
  w?: [number, number];
  fps?: [number, number];
  low?: [number | null, number | null];
  delta_w?: number;
  delta_fps?: number;
  trace?: { a?: string; b?: string; window_min?: number };
};
export type TrialView = {
  id: string;
  state: string;
  mode: "auto" | "manual" | null;
  graphics: "readable" | "opaque" | null;
  confidence: "high" | "low";
  scene: string | null;
  next_session: 1 | 2;
  limit_a: number | null;
  limit_b: number | null;
  expires: number | null;
  why: string | null;
  session_a: TrialSession | null;
  session_b: TrialSession | null;
  result: TrialResult | null;
  original: number | null;
  restore: { result: string | null; value: number | null; refused: number; auto_stopped: boolean; why: string | null };
  last_restore: { original?: number | null; result?: string | null; value?: number | null; verified?: number | null } | null;
  remind: boolean;
  owner?: string | null; // the trial's controller: "steam", "helper" or "panel"
  live: TrialLive | null;
};
export type Offer = {
  ok: boolean;
  why: string | null;
  note?: string | null;
  mode?: "auto" | "manual";
  graphics?: "readable" | "opaque";
  owner?: string;
  range?: [number, number];
  step?: number;
  current?: number | null; // the limit read now (only read): the second one is suggested from it
};

export type Vars = Record<string, string | number | null | undefined>;
export type Txt = { k: string; v?: Vars };
export type Tone = "info" | "warn" | "bad" | "ok" | "muted";
export type Act = "start" | "prepare1" | "prepare2" | "cancel" | "retry" | "keep" | "ack" | "close" | "newTrial";
export type Action = { id: Act; label: Txt; primary?: boolean };
export type Model = {
  id: string; // the design's screen: "10".."23", or a state of the engine with no screen of its own
  tone: Tone; // the card's frame
  icon: "flask" | "back" | "warn" | "check" | "info" | "off";
  chip: (Txt & { tone: Tone }) | null; // in the game's header while the trial runs (screens 12–21)
  line: Txt | null; // under the chip
  title: Txt;
  lead?: Txt | null; // said before the rows (screen 23: who sets the limit)
  rows: [Txt, Txt][];
  wait: { icon: "clock" | "check"; title: Txt; body: Txt } | null; // the boxed line of screens 14, 16, 17, 19
  body: Txt[];
  small: Txt[];
  actions: Action[];
  limitPick?: { min: number; max: number; value: number } | null; // the second limit, before session 2 is written
  result?: ResultModel | null;
  extra?: { title: Txt; body: Txt } | null; // the "when to start again" box of screen 21
};
export type ResultModel = {
  tiles: { big: string; label: Txt; sub: string }[];
  rows: [Txt, string, string][];
  dates: [Txt, Txt];
  conf: Txt;
  note: Txt;
};

const T = (k: string, v?: Vars): Txt => (v ? { k, v } : { k });
const mins = (s: number) => Math.floor(Math.max(0, s) / 60);

/** The text of why a session or a write didn't count, for the player: the trial's own reasons first, then
 * evidence.py's (the Measure tab's texts, block U2.1). */
export function whyKey(why: string | null | undefined): string {
  if (!why) return "tr.why.invalid";
  let w = why.split(",")[0];
  if (/^[ab]:/.test(w)) w = w.slice(2); // compare(): one session's own reason
  if (TRIAL_WHY.has(w)) return `tr.why.${w}`;
  if (w.startsWith("differs:")) return DIFFERS.includes(w.slice(8)) ? `tr.why.differs.${w.slice(8)}` : "tr.why.invalid";
  // _incompatible(): the game changed since session 1 (the same keys as differs:)
  if (w.startsWith("changed:") && CTX.includes(w.slice(8))) return `tr.why.differs.${w.slice(8)}`;
  if (w.startsWith("trial:")) return "tr.why.invalid";
  return reasonKey(w);
}
export const TRIAL_WHY = new Set([
  "cut", "cancelled", "other_game", "refused", "not_applied", "changed", "voided", "window_short", "window_coverage",
  "no_window", "short", "invalid", "limit_b", "range", "not_lower", "session_1_missing", "expired", "pending", "context",
  "no_session_1", "owner",
]);
const CTX = ["build", "goal", "target", "fps_limit", "source"]; // trial.CTX_KEYS
export const DIFFERS = ["plugged", "build", "goal", "target", "fps_limit", "source", "graphics", "trial"];

/** Why the trial can't be offered (screen 22). */
export function offerKey(why: string | null | undefined): string {
  return `tr.off.${why && ["no_telemetry", "shortcut", "no_power_control", "no_read_back", "store", "range", "fg_on", "fg_ambiguous"].includes(why) ? why : "other"}`;
}

/** What the card shows. tv: the game's trial (null: none); offer: whether one can be started; acked: the player
 * already said "Entendido"/"Ahora no" to this very state (it folds the card, never hides a warning). */
export function model(tv: TrialView | null, offer: Offer | null, acked = false, f: (n: number) => string = String): Model | null {
  const base = (o: Partial<Model> & Pick<Model, "id" | "title">): Model => ({
    tone: "info", icon: "flask", chip: null, line: null, rows: [], wait: null, body: [], small: [], actions: [], ...o,
  });
  // the limit SweetSpot puts back: the original it read before writing session 2's (the player may have changed
  // theirs since session 1); before that, session 1's
  const a = tv?.original ?? tv?.limit_a ?? null;
  const st = tv?.state ?? null;
  const live = tv?.live ?? null;
  const steamMan = offer?.note === "profile_not_ours";
  // a reminder to put the player's own limit back: Panel de Control (limit and Auto-TDP) or Steam, by the trial's
  // own controller (the offer's may have changed since)
  const remindKey = tv?.owner ? (tv.owner === "panel" ? "tr.res.remind" : "tr.res.remindSteam") : steamMan ? "tr.res.remindSteam" : "tr.res.remind";

  // no trial running: what it is, or why not here (screens 10, 22, 23)
  if (!tv || st === "done" || st === "cancelled" || st === "expired") {
    if (tv && !acked) return ended(tv);
    if (!offer) return null;
    if (!offer.ok) {
      return base({ id: "22", tone: "muted", title: T("tr.title"), icon: "off",
        wait: { icon: "clock", title: T("tr.off.title"), body: T(offerKey(offer.why)) } });
    }
    if (offer.mode === "manual") {
      return base({ id: "23", title: T("tr.titleOpt"),
        lead: T(steamMan ? "tr.man.whoSteam" : "tr.man.who"),
        rows: [[T("tr.k.s1"), T("tr.man.s1")], [T("tr.k.s2"), T("tr.man.s2")]],
        small: [T(steamMan ? "tr.man.autoSteam" : "tr.man.auto"), T(steamMan ? "tr.man.endSteam" : "tr.man.end")],
        actions: [{ id: "start", label: T("tr.continue") }] });
    }
    return base({ id: "entry", title: T("tr.titleOpt"), body: [T("tr.entry")],
      actions: [{ id: "start", label: T("tr.entry.btn") }] });
  }

  const s1chip = { ...T("tr.chip.s1"), tone: "info" as Tone };
  const s2chip = { ...T("tr.chip.s2"), tone: "info" as Tone };
  const scene = tv.scene ? T("tr.line.scene", { scene: tv.scene }) : null;
  const cancel: Action = { id: "cancel", label: T("tr.cancel") };
  const cancelBack: Action = { id: "cancel", label: a != null && !live?.moved ? T("tr.cancelBack", { a }) : T("tr.cancel") };
  // what a restore under way says of session 2: saved only when it counted (restoring is not measuring)
  const s2line = tv.session_b?.ok ? T("tr.line.s2saved") : T("tr.line.s2notCounted");
  const manual = tv.mode === "manual";

  const m = byState(tv);
  // "Entendido" on a restore still under way folds its card to the notice itself: it stays until it is settled
  // (and the way to set the limit by hand stays while it waits for another controller)
  if (m && acked && (m.id === "16" || m.id === "17")) {
    if (!(tv.restore.why === "panel" || tv.restore.why === "owner")) m.small = [];
    m.actions = m.actions.filter((x) => x.id !== "ack");
  }
  return m;

  /** A session being played that the engine already knows won't count: say so, never "you have 10 minutes". */
  function lost(l: TrialLive | null): Txt[] | null {
    if (!l) return null;
    if (l.cut) return [T("tr.live.lost"), T(whyKey(l.cut))];
    if (l.moved) return [T("tr.live.lost"), T("tr.live.moved")];
    return null;
  }

  function byState(tv: TrialView): Model | null {
  switch (st) {
    case "armed_1":
      return base({ id: "armed_1", chip: s1chip, line: scene, title: T("tr.s1.armedT"),
        body: [T(manual ? "tr.s1.armedMan" : "tr.s1.armed")], small: [T("tr.window")],
        actions: [cancel] });
    case "active_1": {
      const v = live ? mins(live.valid_s) : 0;
      const gone = lost(live);
      return base({ id: "12", tone: gone ? "warn" : "info", chip: s1chip, line: scene,
        title: live?.started && live.limit != null ? T("tr.s1.title", { a: live.limit }) : T("tr.s1.titleNo"),
        rows: [
          [T("tr.k.limit"), live?.moved ? T("tr.v.moved") : live?.started && live.limit != null ? T("tr.v.checked", { w: live.limit }) : T("tr.v.checking")],
          [T("tr.k.valid"), T("tr.v.valid", { n: v, m: 10 })],
        ],
        body: gone ?? [T(v >= 10 ? "tr.s1.enough" : "tr.s1.play")],
        small: gone ? [T("tr.s1.early")] : [T(live?.started ? "tr.s1.started" : "tr.s1.notYet"), T("tr.s1.early")],
        actions: [cancel] });
    }
    case "ready_1":
      return base({ id: "ready_1", tone: "warn", icon: "warn", chip: { ...T("tr.chip.s1"), tone: "warn" }, line: scene,
        title: T("tr.s1.badT"), body: [T(whyKey(tv.why))], small: [T("tr.s1.badNote")],
        actions: [{ id: "prepare1", label: T("tr.s1.again"), primary: true }, cancel] });
    case "ready_2":
      return ready2(tv, acked);
    case "armed_2":
      return base({ id: "armed_2", chip: s2chip, line: summaryA(tv),
        title: T(manual ? "tr.s2.armedTMan" : "tr.s2.armedT", { b: tv.limit_b }),
        body: [T(manual ? "tr.s2.armedMan" : "tr.s2.armed", manual ? { a } : { b: tv.limit_b })],
        actions: [cancel] });
    case "applying":
      return base({ id: "14", chip: s2chip, line: scene, title: T("tr.ap.title"),
        wait: { icon: "clock", title: T("tr.ap.wait", { b: tv.limit_b }), body: T("tr.ap.body", { a }) },
        actions: [cancelBack] });
    case "active_2": {
      const v = live ? mins(live.valid_s) : 0;
      const gone = lost(live);
      if (manual) {
        // nothing written: the limit is the player's, only what was seen is shown, nothing is put back
        const seen = live?.started && live.limit != null && !live.moved;
        return base({ id: "15m", tone: gone ? "warn" : "info", chip: s2chip, line: scene,
          title: T("tr.s2.titleMan"),
          rows: [
            [T("tr.k.now"), live?.moved ? T("tr.v.moved") : seen ? T("tr.v.seen", { w: live!.limit }) : T("tr.v.notSeen")],
            [T("tr.k.valid"), T("tr.v.valid", { n: v, m: 10 })],
          ],
          body: gone ?? [T(v >= 10 ? "tr.s2.enough" : seen ? "tr.s2.play" : "tr.s2.setMan", { a })],
          small: [T(remindKey)], actions: [cancel] });
      }
      return base({ id: "15", tone: gone ? "warn" : "info", chip: s2chip,
        // once moved: the player's (or another plugin's) setting is respected, nothing announced as temporary
        line: live?.moved ? T("tr.line.moved") : T("tr.line.temp", { b: tv.limit_b, a }),
        // once moved, session 2's limit is only the one it started with
        title: live?.moved ? T("tr.s2.titleMoved", { b: tv.limit_b }) : T("tr.s2.title", { b: tv.limit_b }),
        rows: [
          [T("tr.k.now"), live?.moved ? T("tr.v.moved") : T("tr.v.confirmed", { w: tv.limit_b })],
          // once moved, what is put back depends on what is read then (someone else's value is kept)
          ...(live?.moved ? [] : [[T("tr.k.end"), T("tr.v.end", { a })] as [Txt, Txt]]),
          [T("tr.k.valid"), T("tr.v.valid", { n: v, m: 10 })],
        ],
        body: gone ?? [T(v >= 10 ? "tr.s2.enough" : "tr.s2.play")],
        small: [live?.moved ? T("tr.s2.movedNote", { a, b: tv.limit_b }) : T("tr.s2.only", { a })], actions: [cancelBack] });
    }
    case "restore_pending": {
      const why = tv.restore.why;
      if (why === "panel" || why === "owner") {
        return base({ id: "16", tone: "warn", icon: "back", chip: { ...T("tr.chip.back"), tone: "warn" },
          line: s2line, title: T("tr.back.title"),
          wait: { icon: "clock", title: T(why === "panel" ? "tr.back.panelT" : "tr.back.ownerT"),
            body: T(why === "panel" ? "tr.back.panel" : "tr.back.owner", { a, b: tv.limit_b }) },
          small: [T("tr.back.keepNote", { a })],
          actions: [{ id: "ack", label: T("tr.ok"), primary: true }, { id: "keep", label: T("tr.keep") }] });
      }
      return base({ id: "16", icon: "back", chip: { ...T("tr.chip.back"), tone: "info" }, line: s2line,
        title: T("tr.back.title"),
        wait: { icon: "clock", title: T("tr.back.wait", { a }), body: T("tr.back.body", { b: tv.limit_b }) },
        small: [T("tr.back.note")], actions: [{ id: "ack", label: T("tr.ok"), primary: true }] });
    }
    case "restore_on_launch":
      return base({ id: "17", icon: "back", chip: { ...T("tr.chip.launch"), tone: "info" }, line: s2line,
        title: T("tr.launch.title"),
        wait: { icon: "clock", title: T("tr.launch.waitT"), body: T("tr.launch.wait", { a }) },
        small: [T("tr.launch.note")], actions: [{ id: "ack", label: T("tr.ok"), primary: true }] });
    case "restore_failed": {
      const now = tv.restore.value;
      return base({ id: "18", tone: "bad", icon: "warn", chip: { ...T("tr.chip.failed"), tone: "bad" },
        line: s2line, title: T("tr.fail.title", { a }),
        rows: [[T("tr.k.orig"), T("tr.v.w", { w: a })], [T("tr.k.nowRead"), now != null ? T("tr.v.w", { w: now }) : T("tr.v.unknown")]],
        // nothing was sent when the limit can't be put back safely: nobody refused it
        body: [tv.restore.why === "range" ? T("tr.fail.range", { a }) : tv.restore.why === "value" ? T("tr.fail.value")
          : T(tv.restore.auto_stopped ? "tr.fail.stopped" : "tr.fail.body", { n: tv.restore.refused })],
        small: tv.restore.why === "range" || tv.restore.why === "value" ? [] : [T("tr.fail.manual", { a })],
        actions: [{ id: "retry", label: T("tr.retry"), primary: true }, { id: "keep", label: T("tr.keepNow") }] });
    }
    default:
      return null;
  }
  }

  /** What happened to the player's limit when the last session 2 ended (the engine's last_restore): only a value
   * read back is "confirmed"; theirs is said as theirs; nothing written, nothing claimed. */
  function backLine(lr: { result?: string | null; value?: number | null; verified?: number | null } | null | undefined): Txt | null {
    if (!lr) return null;
    if (lr.result === "restored") return T("tr.line.limitOk", { a: lr.verified ?? lr.value });
    if (lr.result === "changed") return T("tr.line.kept", { v: lr.value });
    if (lr.result === "kept") return T("tr.line.keptByYou");
    return null;
  }

  function ready2(t: TrialView, ack: boolean): Model {
    const lb = t.last_restore;
    const b = t.session_b;
    const pick = t.mode === "auto" && t.limit_a != null && offer?.range
      ? { min: offer.range[0], max: t.limit_a - 1, value: t.limit_b ?? t.limit_a - (offer.step ?? 1) } : null;
    // a launch skipped since (the engine's current reason): said first, it is what the next launch depends on
    const skip = t.why && SKIP.has(t.why) ? t.why : null;
    // the engine arms session 2 only with a second limit within the device's range and below the first (automatic)
    const okB = canB(t, offer);
    // session 1 at the controller's lowest (known): no lower limit for session 2, automatic or manual
    const lowest = atLowest(t, offer);
    const again = (label: string): Action[] => (okB ? [{ id: "prepare2", label: T(label), primary: true }] : []);
    const remind = t.remind ? [T(remindKey)] : [];
    const skipTxt = skip === "limit_b" ? limitBTxt(t) : skip ? T(whyKey(skip)) : null;
    // screen 19: the console went off during session 2; the limit was checked on the way back
    if (t.why === "cut" && b && !b.ok && !ack) {
      const r = lb?.result;
      const back = r === "restored";
      const v = lb?.verified ?? lb?.value;
      if (t.mode === "manual") {
        // nothing was written: nothing to check, the player puts theirs back
        return base({ id: "19", tone: "warn", icon: "back", chip: { ...T("tr.chip.s2missing"), tone: "warn" },
          line: T("tr.line.off"), title: T("tr.off2.title"),
          wait: { icon: "clock", title: T("tr.off2.manT"), body: T("tr.off2.other") },
          small: [...(lowest ? [T("tr.s2.noLower"), T("tr.s2.noLowerHow")] : []), ...remind],
          actions: [...again("tr.s2.repeat"), { id: "ack", label: T("tr.notNow") }] });
      }
      return base({ id: "19", tone: back ? "ok" : "warn", icon: "back",
        chip: back ? { ...T("tr.chip.backOk", { a: v }), tone: "ok" } : { ...T("tr.chip.s2missing"), tone: "warn" },
        line: T("tr.line.off"), title: T("tr.off2.title"),
        wait: { icon: back ? "check" : "clock",
          title: back ? T("tr.off2.okT", { a: v }) : r === "changed" ? T("tr.off2.keptT", { v: lb?.value })
            : r === "kept" ? T("tr.off2.leftT") : T("tr.off2.noneT"),
          body: T(back ? "tr.off2.ok" : "tr.off2.other", { b: t.limit_b }) },
        small: lowest ? [T("tr.s2.noLower"), T("tr.s2.noLowerHow")] : [],
        actions: [...again("tr.s2.repeat"), { id: "ack", label: T("tr.notNow") }] });
    }
    // screen 21: session 2 didn't count; session 1 still holds
    if (b && !b.ok) {
      return base({ id: "21", tone: "warn", icon: "warn", chip: { ...T("tr.chip.s2missing"), tone: "warn" },
        line: backLine(lb), title: T("tr.rep.title"),
        body: skipTxt ? [T("tr.s2.skipped"), skipTxt] : [T(whyKey(b.why ?? t.why))],
        actions: [...again("tr.rep.again"), cancel],
        // (said once: the skipped launch's reason may already be "no lower limit")
        small: [...(lowest ? [...(skip === "limit_b" ? [] : [T("tr.s2.noLower")]), T("tr.s2.noLowerHow")] : [T("tr.rep.holds")]), ...remind],
        extra: lowest ? null : { title: T("tr.rep.zeroT"), body: T("tr.rep.zero") }, limitPick: lowest ? null : pick });
    }
    // no second limit is possible (session 1 at the device's lowest): only a way out, and how to compare instead
    if (lowest) {
      return base({ id: "13x", tone: "warn", icon: "warn", chip: { ...T("tr.chip.s2missing"), tone: "warn" }, line: summaryA(t),
        title: T("tr.s2.noLowerT"), body: [T("tr.s2.noLower")], small: [T("tr.s2.noLowerHow"), ...remind], actions: [cancel] });
    }
    // screen 13: prepare session 2
    return base({ id: "13", tone: skip ? "warn" : "info", chip: { ...T("tr.chip.s2missing"), tone: "info" }, line: summaryA(t),
      title: T(manual ? "tr.s2.prepTMan" : "tr.s2.prepT", { b: t.limit_b }),
      body: [...(skipTxt ? [T("tr.s2.skipped"), skipTxt] : []), ...(skip === "limit_b" ? [] : [T(manual ? "tr.s2.prepMan" : "tr.s2.prep", { a, b: t.limit_b })])],
      small: [T("tr.s2.notArmedNote", { a }), T("tr.s2.holds")],
      actions: [...again("tr.s2.prepBtn"), cancel], limitPick: pick });
  }

  /** limit_b: session 1's limit is already the device's lowest, or the player's limit is now at or below the
   * second one (set by them since): choose another or put theirs back. */
  function limitBTxt(t: TrialView): Txt {
    const lo = offer?.range?.[0];
    if (t.limit_a != null && lo != null && t.limit_a <= lo) return T("tr.s2.noLower");
    return T("tr.s2.playerLower", { b: t.limit_b });
  }

  function summaryA(t: TrialView): Txt | null {
    const s = t.session_a;
    if (!s) return null;
    return s.w != null && s.fps != null
      ? T("tr.line.s1", { min: s.win_min, fps: s.fps, w: s.w })
      : T("tr.line.s1min", { min: s.win_min });
  }

  function ended(t: TrialView): Model {
    // the restore of this very trial (its read value is the one verified), else the last session 2's
    const rs = t.restore?.result ? { result: t.restore.result, value: t.restore.value, verified: t.restore.result === "restored" ? t.restore.value : null } : t.last_restore;
    const r = t.result;
    const limitLine = backLine(rs);
    const remind = t.remind ? [T(remindKey)] : [];
    if (t.state === "done" && r && r.comparable && r.w && r.fps && r.limit) {
      return base({ id: "20", chip: null, line: limitLine, title: T("tr.res.title"), result: resultModel(t, r, f),
        small: remind, actions: [{ id: "close", label: T("tr.close"), primary: true }] });
    }
    const title = t.state === "cancelled" ? "tr.end.cancelled" : t.state === "expired" ? "tr.end.expired" : "tr.end.done";
    // expired: what ended session 1 (the engine sets it only for a change; at 7 days it says nothing)
    const why = t.why && (t.why.startsWith("changed:") || ["expired", "no_session_1", "owner"].includes(t.why)) ? t.why : "expired";
    return base({ id: "end", tone: "muted", icon: "info", line: limitLine, title: T(title),
      body: t.state === "expired" ? [T(whyKey(why))] : [], small: remind,
      actions: [{ id: "close", label: T("tr.close"), primary: true }] });
  }
}

/** Whether the engine would arm session 2 (trial.py _limit_b_why): manual always; automatic only with a second
 * limit within the device's range and below the first. */
export function canB(t: TrialView, offer: Offer | null): boolean {
  // manual: the player sets session 2's limit; it only has to be lower than session 1's (main's _trial_judge),
  // impossible when session 1 was at the controller's known lowest; with the lowest unknown, offered
  if (t.mode === "manual") return !atLowest(t, offer);
  const a = t.limit_a, b = t.limit_b;
  if (a == null || b == null) return false;
  const [lo, hi] = offer?.range ?? [-Infinity, Infinity];
  return lo <= b && b < a && b <= hi;
}

/** Session 1 was played at the controller's lowest limit (known from the offer's range): no session 2 can count. */
export function atLowest(t: TrialView, offer: Offer | null): boolean {
  const lo = offer?.range?.[0];
  return t.limit_a != null && lo != null && t.limit_a <= lo;
}

/** The text of the "cancel the comparison?" dialog: what cancelling will do from this state, never a restore
 * SweetSpot can't do (manual: it wrote nothing) nor one it hasn't read for (a limit someone else moved). */
export function cancelText(t: TrialView | null): Txt {
  if (!t) return T("tr.cancelQ.body");
  const a = t.original ?? t.limit_a;
  if (t.mode === "manual") {
    if (t.state === "active_2" || t.state === "armed_2" && t.live) return T(t.owner === "panel" ? "tr.cancelQ.man" : "tr.cancelQ.manSteam");
    return T("tr.cancelQ.body");
  }
  if (t.state === "applying" || t.state === "active_2") {
    if (a == null) return T("tr.cancelQ.check", { b: t.limit_b });
    return t.live?.moved ? T("tr.cancelQ.moved", { a, b: t.limit_b }) : T("tr.cancelQ.back", { a });
  }
  return T("tr.cancelQ.body");
}

/** What the card's orders go by: the trial they're for (the backend is only told the game), where it is and what would be asked or written. While two
 * readings say the same here, what was drawn from the first can still be answered; not its progress, nor what's only told. */
export function standing(t: TrialView | null, offer: Offer | null): string {
  const under = !!t && !["done", "cancelled", "expired"].includes(t.state);
  const trial = t && [t.id, t.state, t.mode, t.graphics, t.owner ?? null, t.limit_a, t.limit_b, t.original, t.why,
    t.restore?.result ?? null, t.restore?.value ?? null, t.restore?.why ?? null, cancelText(t)];
  // under way, only session 2's limits come from the offer; if not, all of what would be started
  const from = !offer || under && t.state !== "ready_2" ? null : under ? [offer.range, offer.step]
    : [offer.ok, offer.mode, offer.note, offer.graphics, offer.owner, offer.range, offer.step, offer.mode === "auto" ? offer.current : null];
  return JSON.stringify([trial, from]);
}

/** Reasons a launch of session 2 was skipped (trial.py, armed_2 at launch, or the second limit at the write). */
export const SKIP = new Set(["pending", "context", "limit_b"]);

/** Screen 20: the result, numeric summary first, as an observation. */
export function resultModel(t: TrialView, r: TrialResult, f: (n: number) => string = String): ResultModel {
  const [wa, wb] = r.w!, [fa, fb] = r.fps!, [la, lb] = r.limit!;
  const [lo_a, lo_b] = r.low ?? [null, null];
  const pct = wa ? Math.round((100 * (wb - wa)) / wa) : 0;
  const rd = (x: number) => Math.round(x * 10) / 10;
  const d = (x: number) => (x > 0 ? `+${f(x)}` : x < 0 ? `−${f(-x)}` : "0");
  const tiles = [
    { big: `${Math.abs(pct)}\u00a0%`, label: T(pct < 0 ? "tr.res.less" : pct > 0 ? "tr.res.more" : "tr.res.same"), sub: `${f(wa)} → ${f(wb)} W` },
    { big: d(rd(fb - fa)), label: T("tr.res.fps"), sub: `${f(fa)} → ${f(fb)}` },
  ];
  if (lo_a != null && lo_b != null) tiles.push({ big: d(rd(lo_b - lo_a)), label: T("tr.res.low"), sub: `${f(lo_a)} → ${f(lo_b)}` });
  const rows: [Txt, string, string][] = [
    [T("tr.res.kLimit"), `${f(la)} W`, `${f(lb)} W`],
    [T("tr.res.kApu"), `${f(wa)} W`, `${f(wb)} W`],
    [T("tr.res.kFps"), f(fa), f(fb)],
  ];
  if (lo_a != null && lo_b != null) rows.push([T("tr.res.kLow"), f(lo_a), f(lo_b)]);
  return {
    tiles,
    rows,
    dates: [T("tr.res.s", { at: t.session_a?.at ?? r.trace?.a ?? "", w: la }), T("tr.res.s", { at: t.session_b?.at ?? r.trace?.b ?? "", w: lb })],
    conf: r.confidence === "high"
      ? T("tr.res.confHigh", { n: r.trace?.window_min ?? 10 })
      : T(t.scene ? "tr.res.confLow" : "tr.res.confLowNo", { scene: t.scene, n: r.trace?.window_min ?? 10 }),
    note: T("tr.res.note"),
  };
}

/** The second limits offered: below the first, within the device's range, on its step (the engine checks again). */
export function limitOptions(offer: Offer, below: number | null): number[] {
  const [lo, hi] = offer.range ?? [0, 0];
  const step = offer.step ?? 1;
  const top = Math.min(hi, (below ?? hi + step) - step);
  const out: number[] = [];
  for (let w = top; w >= lo && out.length < 40; w -= step) out.push(w);
  if (out.length && out[out.length - 1] > lo) out.push(lo); // off the step grid: the device's lowest still offered
  return out;
}

/** Every key the module can return, for the tests (both languages). */
export function keysOf(m: Model | null): string[] {
  if (!m) return [];
  const out: string[] = [m.title.k];
  const add = (x: Txt | null | undefined) => x && out.push(x.k);
  add(m.chip);
  add(m.lead);
  add(m.line);
  m.rows.forEach(([k, v]) => (add(k), add(v)));
  if (m.wait) (add(m.wait.title), add(m.wait.body));
  m.body.forEach(add);
  m.small.forEach(add);
  m.actions.forEach((x) => add(x.label));
  if (m.extra) (add(m.extra.title), add(m.extra.body));
  if (m.result) {
    m.result.tiles.forEach((x) => add(x.label));
    m.result.rows.forEach(([k]) => add(k));
    m.result.dates.forEach(add);
    add(m.result.conf);
    add(m.result.note);
  }
  return out;
}

/** The text vars a screen uses that must never be empty (a number never split from its unit, no "undefined"). */
export function missing(m: Model | null): string[] {
  if (!m) return [];
  const bad: string[] = [];
  const chk = (x: Txt | null | undefined) => {
    if (!x?.v) return;
    for (const [k, v] of Object.entries(x.v)) if (v === undefined || v === null || v === "") bad.push(`${x.k}.${k}`);
  };
  chk(m.chip);
  chk(m.line);
  chk(m.title);
  m.rows.forEach(([k, v]) => (chk(k), chk(v)));
  if (m.wait) (chk(m.wait.title), chk(m.wait.body));
  m.body.forEach(chk);
  m.small.forEach(chk);
  return bad;
}
