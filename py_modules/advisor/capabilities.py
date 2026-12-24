"""What SweetSpot can do for a game, what it applied, what playing showed, and the game's state (docs/CAPABILITIES.md).

Pure: facts in, dicts out (no disk, no network, no clock). main.py gathers the facts; the panel, the game list, the
library label and the launch notice all show this module's answer, so they can't disagree.

A fact that hasn't been checked is None, and None is never read as "no": a capability nobody looked at is "unknown".
"""

STATUSES = ("ready", "pending", "read_only", "external", "unavailable", "unknown", "failed")
COMPONENTS = ("graphics", "power", "fps_limit")  # what SweetSpot can change
METRICS = ("fps", "stability", "apu_w", "battery", "temp", "gpu")  # what it can measure, each on its own

# The game's states, first that holds wins (docs/CAPABILITIES.md, "The game's state")
STATES = ("incomplete", "analysing", "no_functions", "goal_missed", "improve", "not_optimized", "apply_pending",
          "measure_only", "measure_pending", "applied", "configured", "optimized")
WAITS = ("open", "close", "confirm")  # a change requested, not written yet: at the game's launch, at its close, or
#                                       as soon as Steam confirms the write (the game is open)
# The chip's tone: green only for optimized, red for a measured miss, amber for what needs attention
TONE = {"analysing": "muted", "no_functions": "muted", "incomplete": "warn", "goal_missed": "bad", "improve": "info",
        "not_optimized": "muted", "apply_pending": "info", "measure_only": "muted", "measure_pending": "muted", "applied": "info",
        "configured": "info", "optimized": "ok"}

CHANGEABLE = ("ready", "pending", "failed")  # SweetSpot can change it now, after the player does something, or retry


def cap(status: str, reason: str | None = None, nxt: str | None = None, source: str | None = None,
        exists=None, readable=None, writable=None, verifiable=None) -> dict:
    assert status in STATUSES, status
    return {"status": status, "exists": exists, "readable": readable, "writable": writable, "verifiable": verifiable,
            "reason": reason, "source": source, "next": nxt}


def graphics(f: dict | None) -> dict:
    """The game's settings file.
    f: found (a settings file is known), file_exists, writable (SweetSpot has values it may write), template,
    manual (found, but SweetSpot can neither optimize nor learn it), learnable ("Learn this game" can run),
    binary, gave_up (its files can't be read, or it was played and closed several times without one), source."""
    if f is None:
        return cap("unknown")
    src = f.get("source")
    if f.get("found"):
        if f.get("file_exists") is False:
            return cap("pending", "file_missing", "open_once", src, exists=False)
        if f.get("template"):
            return cap("pending", "template", "open_once", src, exists=True, readable=False, writable=False)
        if f.get("writable"):
            return cap("ready", None, None, src, exists=True, readable=True, writable=True, verifiable=True)
        if f.get("manual"):
            return cap("read_only", "manual", None, src, exists=True, readable=True, writable=False)
        return cap("read_only", "unknown_scale", "learn" if f.get("learnable") else None, src,
                   exists=True, readable=True, writable=False)
    if f.get("binary"):
        return cap("unavailable", "binary", None, src, exists=f.get("file_exists") is not False, readable=False, writable=False)
    if f.get("gave_up"):
        return cap("unavailable", "not_found", "recheck", src, exists=False)
    if f.get("found") is None:
        return cap("unknown")
    # Not found yet: most games write their settings the first time they're played
    return cap("pending", "no_file_yet", "open_once", src, exists=False)


def power(obs: dict | None, shortcut: bool) -> dict:
    """The power limit. obs, from the frontend (only it sees Panel de Control) and the backend's backend check:
    backend ("panel", "steamos-manager", "helper" or None for none), writable, owner ("panel", "player" or None)."""
    if obs is None or "backend" not in obs:
        return cap("unknown")
    b = obs.get("backend")
    if b is None:
        return cap("unavailable", "no_backend", None, None, exists=False)
    if obs.get("owner") == "player":
        return cap("external", "player_owns", None, b, exists=True, readable=True, writable=False)
    if obs.get("owner") == "game":  # it has a limit of its own that SweetSpot didn't leave there: the player's, as far as is known
        return cap("external", "has_limit", None, b, exists=True, readable=True, writable=False)
    if obs.get("owner") == "profile":  # in the game's own profile in Steam, that may be off: theirs, in force or not
        return cap("external", "in_profile", None, b, exists=True, readable=True, writable=False)
    if b == "panel" and (obs.get("writable") is False or obs.get("owner") == "panel"):
        return cap("external", "panel_owns", None, b, exists=True, readable=True, writable=False)
    if b == "panel" and obs.get("writable") is None:
        return cap("unknown", "panel_no_answer", None, b)  # Panel de Control is on but hasn't said what it allows
    if b == "steamos-manager" and shortcut:
        return cap("unavailable", "shortcut", None, b, exists=False)
    return cap("ready", None, None, b, exists=True, readable=True, writable=True, verifiable=True)


def fps_limit(shortcut: bool | None) -> dict:
    """Steam's per-game FPS limit: Steam games only."""
    if shortcut is None:
        return cap("unknown")
    if shortcut:
        return cap("unavailable", "shortcut", None, "steam", exists=False)
    return cap("ready", None, None, "steam", exists=True, readable=True, writable=True, verifiable=True)


def measures(seen: dict | None) -> dict:
    """Each metric on its own, from what this device's sessions gave: True (it answered), False (a long enough session
    without it), None (no session long enough yet). Battery drain also needs playing unplugged."""
    seen = seen or {}
    out = {}
    for m in METRICS:
        v = seen.get(m)
        out[m] = cap("ready", None, None, "device", exists=True, readable=True) if v is True else \
            cap("unavailable", "no_sensor", None, "device", exists=False) if v is False else \
            cap("unknown", "no_session_yet", "play")
    return out


def _applied(c: dict) -> bool:
    """Written by SweetSpot and confirmed: a change still waiting is never applied."""
    return bool(c and c.get("applied") and not c.get("wait"))


INSTALL = ("unsupported", "recommended", "partial", "pending", "applied")
EVIDENCE = ("unmeasured", "measuring", "verified", "below", "unstable", "unknown")


def install(state: dict, counted: int, matched: int) -> str:
    """How much of the recommendation is in place, apart from whether it's been proven to work (block 02).
    counted, matched: the parts that can be changed here, and how many hold what's recommended now."""
    lines = {x["code"]: x for x in state.get("lines") or []}
    if "not_applied" in lines:
        return "partial"
    if not counted:
        return "unsupported"
    if "waiting" in lines:
        return "pending"
    return "applied" if matched == counted else "partial" if "applied" in lines else "recommended"


def evidence(verdict: str | None, lacking: str | None, sessions: int) -> str:
    """What the sessions played as it's set up now say (performance.goal's answer), in one word."""
    if verdict:
        return "verified" if verdict == "meets" else "below"
    if lacking == "unstable":
        return "unstable"
    if lacking in ("power_unknown", "graphics_unknown", "stability_unknown", "resolution_unknown", "fg_on", "fg_ambiguous"):
        return "unknown"
    return "measuring" if sessions and lacking == "not_enough_sessions" else "unmeasured"


def evaluate(caps: dict, config: dict | None = None, op: dict | None = None, improve: bool = False,
             verdict: str | None = None, sessions: int = 0, target: int | None = None, lacking: str | None = None,
             estimate: str | None = None) -> dict:
    """The game's state from its three dimensions.

    caps: {"graphics", "power", "fps_limit": cap, "measure": {metric: cap}}
    config: per component {"matches": bool|None (what is written now, against the recommendation; None = not
            compared), "applied": bool (SweetSpot wrote it and the write is confirmed), "wait": "open" | "close" |
            "confirm" | None (requested, not written yet), "no_recommendation": bool, "todo": int, "known": int}
    sessions, target: sessions measured at this goal and FPS target (not mixed), and that target
    lacking: why there's no verdict (performance.goal), said when playing more wouldn't change it
    estimate: what's recommended starts from what was learned elsewhere ("context", "before", "fps"), not as it's played now
    op: the last operation's components left unapplied {component: reason}; kept until that component is applied or
        restored, even if the capability went away meanwhile
    improve: what was learned changed the recommendation and it isn't applied yet
    verdict: "meets" / "misses" / None: performance evidence at this goal, context and configuration (block 01; None
             until then)
    """
    config = config or {}
    op = op or {}
    meas = caps.get("measure") or {}
    comp = {k: caps.get(k) or cap("unknown") for k in COMPONENTS}
    st = {k: c["status"] for k, c in comp.items()}

    ready = [k for k in COMPONENTS if st[k] == "ready"]
    changeable = [k for k in COMPONENTS if st[k] in CHANGEABLE]
    cf = {k: config.get(k) or {} for k in COMPONENTS}
    # A part with nothing recommended (no watts known yet) has nothing to compare: it doesn't count either way
    counted = [k for k in changeable if not cf[k].get("no_recommendation")]
    # Requested but not written yet: neither applied nor matching, whatever the file or profile says meanwhile
    waiting = [k for k in counted if st[k] == "ready" and cf[k].get("wait") in WAITS]
    differs = [k for k in ready if k in counted and k not in waiting and cf[k].get("matches") is False]
    matched = [k for k in counted if st[k] == "ready" and k not in waiting and cf[k].get("matches") is True]
    pending = [k for k in counted if st[k] == "pending"]  # waits for the player (open the game once)
    not_compared = [k for k in counted if st[k] == "ready" and k not in differs + matched + waiting]
    all_matched = bool(counted) and len(matched) == len(counted)
    # Only what SweetSpot itself can change: a limit another plugin or the player owns is never "applied by SweetSpot"
    applied_any = any(_applied(cf[k]) for k in counted)
    measure_ready = [m for m, c in meas.items() if c["status"] == "ready"]
    measure_unknown = [m for m, c in meas.items() if c["status"] == "unknown"]
    failed = {k: r for k, r in op.items() if k in COMPONENTS}

    unknown = [k for k in COMPONENTS if st[k] == "unknown"]
    if failed:
        code = "incomplete"  # stays even if the capabilities went away meanwhile: it still needs attention
    elif not counted and unknown and not measure_ready:
        code = "analysing"  # nothing to do now, and part of what SweetSpot could do isn't checked yet
    elif not changeable and not unknown and meas and all(c["status"] == "unavailable" for c in meas.values()):
        code = "no_functions"
    elif verdict == "misses" and (all_matched or (applied_any and not pending and not waiting)):
        code = "goal_missed"  # an evaluated configuration misses; an improvement is its fix (secondary action)
    elif improve and differs:
        code = "improve"
    elif differs or pending:
        code = "not_optimized"  # something to apply, or something the player must do first (open the game once)
    elif waiting:
        code = "apply_pending"  # requested; written when the game opens, closes or Steam confirms it
    elif not_compared:
        code = "analysing"  # a part SweetSpot can change wasn't compared yet: never called configured
    elif not counted:
        code = "measure_only" if measure_ready else "measure_pending" if measure_unknown or not meas else "no_functions"
    elif verdict == "meets":
        code = "optimized"
    else:
        code = "applied" if applied_any else "configured"

    # What can run now (docs/CAPABILITIES.md, rule 3). A failed part whose capability went away meanwhile can't be
    # retried: it stays shown, with why, until a Restore or the capability coming back
    actions = []
    if differs:
        actions.append({"id": "optimize", "parts": differs})
    if code == "goal_missed" and improve and differs:
        actions[0]["secondary"] = True  # the fix of a measured miss: offered, not the headline
    g = comp["graphics"]
    if g["next"] in ("open_once", "learn"):
        actions.append({"id": g["next"]})
    if code in ("no_functions",) or (g["next"] == "recheck" and not changeable):
        actions.append({"id": "recheck"})
    retry = sorted(k for k in failed if st[k] in CHANGEABLE)
    if retry:
        actions.append({"id": "retry", "parts": retry})

    lines = []
    done = [k for k in counted if _applied(cf[k])]
    if done:
        lines.append({"code": "applied", "parts": done})
    for w in WAITS:
        parts = [k for k in waiting if cf[k].get("wait") == w]
        if parts:
            lines.append({"code": "waiting", "parts": parts, "when": w})
    if failed:
        lines.append({"code": "not_applied", "parts": sorted(failed), "reasons": failed,
                      "blocked": {k: comp[k]["reason"] or comp[k]["status"] for k in sorted(failed)
                                  if st[k] not in CHANGEABLE}})
    for k in COMPONENTS:
        if st[k] == "external":
            lines.append({"code": "external", "part": k, "reason": comp[k]["reason"]})
        elif st[k] == "pending" and k not in failed:
            lines.append({"code": "pending", "part": k, "reason": comp[k]["reason"]})
        elif st[k] == "read_only":
            lines.append({"code": "read_only", "part": k, "reason": comp[k]["reason"]})
    if code == "configured":
        lines.append({"code": "already_matched"})
    if code in ("applied", "configured"):
        lines.append({"code": "not_checked", "sessions": sessions, "fps": target,
                      **({"why": lacking} if lacking in ("resolution_unknown", "fg_on", "fg_ambiguous") and sessions else {})})
    if estimate and counted:
        lines.append({"code": "estimate", "from": estimate})

    return {"code": code, "tone": TONE[code], "actions": actions, "lines": lines,
            "install": install({"lines": lines}, len(counted), len(matched)),
            "summary": {"can_change": ready, "can_measure": measure_ready, "later": [k for k in COMPONENTS if st[k] == "pending"],
                        "unknown_measure": bool(measure_unknown)}}


def folded(caps: dict) -> bool:
    """The capability card folds to one line when nothing relevant is missing, failed or unlockable."""
    return not any((caps.get(k) or {}).get("status") in ("pending", "read_only", "failed", "unavailable", "external")
                   for k in COMPONENTS)
