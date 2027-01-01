"""Did a session hold its FPS target, and smoothly? (docs/PLAN_OPTIMIZACION.es.md, block 01; docs/EVIDENCE.md, "The
performance verdict"). Pure: readings in, a verdict with its reasons out. The only place that answers it: Measure, the
learning between sessions and the in-game warning all read it from here.

The verdict (judge) and what probably causes a miss (cause) are kept apart: the first is measured, the second is a guess
that says "pending" when the signals don't settle it.

A reading is one look at the game's FPS while it's on screen: 4 s, every 30 s or so.
  [average FPS, lowest, how many half-second windows, seconds played, source, seconds asleep so far]
Its "lowest" is the slowest HALF-SECOND of those 4 s. It isn't a "1 % low" of the session, nor of the reading, and is
never shown as one. It can only be judged when it comes from gamescope's own frames (SOURCES); another reader's comes at
another grain, so with it, or with readings from before the source was noted, stability is unknown: never assumed.

Every number below is a hypothesis to be calibrated with real sessions (block 09), and they're all here.
"""

WARMUP_S = 240  # title screen, menus and loading
MIN_READINGS = 5  # valid readings after the warm-up...
MIN_SPAN_S = 120  # ...spread over at least this long
MEDIAN_PCT = 0.98  # the median reading, against the target: 58.8 of 60
READING_PCT = 0.95  # a reading under this share of the target is a poor one (57 of 60)...
READING_SHARE = 0.90  # ...and at least this share of them must not be
LOW_PCT = 0.80  # the low half-seconds (their 10th percentile): 48 of 60
LOW_TENTH = 10
ENOUGH = 10  # with fewer readings, a single bad moment (a loading screen) tells neither way: stability unknown
RESUME_S = 60  # readings this soon after the console wakes up don't count
SLEEP_JUMP_S = 5  # the clocks drifted apart this much between two readings: it slept in between
MISS_PCT = 0.90  # under this the target is plainly missed; from here to MEDIAN_PCT it nearly was

GPU_BUSY = 85  # % of the time: the GPU has no room
GPU_SPARE = 70  # under this it has, which alone proves nothing about the frame rate
AT_LIMIT = 0.90  # the processor drew this share of its power limit: it used all of it
HOT_C = 94  # the average of a session this hot: more power wouldn't become more speed

LIVE_READINGS = 6  # the in-game warning looks at this many (about 3 minutes)...
LIVE_POOR = 4  # ...and wants this many of them, and their average, under MISS_PCT
LIVE_GAP_S = 60  # seconds played. The panel waits 30 s between two looks, so two readings this far apart have one missing in between: the game wasn't on screen, or couldn't be read

SOURCES = {"gamescope"}  # readers whose half-second windows are made of single frames, all at the same grain

STATES = ("unknown", "below", "unstable", "reached", "met")
_EPS = 1e-9


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and x not in (float("inf"), float("-inf"))


def at_least(value, share: float, target) -> bool:
    """value >= share of target, without a decimal's noise deciding (0.98 × 45 is 44.1)."""
    return value >= share * target - _EPS


def reached(fps, target) -> bool | None:
    """The median reading is at the target (MEDIAN_PCT or more). Says nothing about stability. None: can't be told."""
    if not _num(fps) or not _num(target) or target <= 0:
        return None
    return at_least(fps, MEDIAN_PCT, target)


def _median(xs: list) -> float:
    xs = sorted(xs)
    return xs[len(xs) // 2]  # the one every version has recorded, so sessions stay comparable


def tenth(xs: list) -> float:
    """The 10th percentile as every version has recorded it (the lowest, with fewer than ten)."""
    xs = sorted(xs)
    return xs[len(xs) // LOW_TENTH]


def readings(raw: list, start: float = WARMUP_S) -> tuple[list, dict]:
    """The readings that count, and how many were left out and why. start: seconds played."""
    return _sift(raw, start)[:2]


def waking(raw: list) -> list:
    """When it was just awake again, by its readings: [(from, to)] in seconds played, from the first one since each sleep. None of those
    in there counts, and what else was measured meanwhile isn't of the same moments as the ones that do."""
    return [(at, at + RESUME_S) for at in _sift(raw, 0)[2]]


def _sift(raw: list, start: float) -> tuple[list, dict, list]:
    """→ (readings()'s two, when each sleep was first seen to be over)."""
    out, left, woke = [], {}, []
    slept, awake_from = 0, None

    def skip(why):
        left[why] = left.get(why, 0) + 1
    for x in raw or []:
        try:
            fps, low, played = x[0], x[1], x[3]
        except (TypeError, IndexError, KeyError):
            skip("invalid")
            continue
        s = x[5] if len(x) > 5 and _num(x[5]) else slept
        if s - slept >= SLEEP_JUMP_S and _num(played):
            awake_from = played  # the first reading since it woke: the pause is somewhere before it
            woke.append(played)
        slept = max(slept, s)
        if not _num(fps) or fps <= 0 or not _num(played):
            skip("invalid")
        elif played < start:
            skip("warmup")
        elif awake_from is not None and played < awake_from + RESUME_S:
            skip("resume")
        else:
            out.append({"fps": fps, "low": low if _num(low) and low > 0 else None, "at": played,
                        "source": x[4] if len(x) > 4 else None})
    return out, left, woke


def _covers(rs: list) -> bool:
    return len(rs) >= MIN_READINGS and rs[-1]["at"] - rs[0]["at"] >= MIN_SPAN_S


def _look(rs: list, target) -> tuple:
    """What averages alone say, whoever took them: (the median is there, few readings are poor)."""
    there = bool(reached(_median([r["fps"] for r in rs]), target))
    return there, there and sum(at_least(r["fps"], READING_PCT, target) for r in rs) >= READING_SHARE * len(rs) - _EPS


def _disagree(rs: list, every: list, target) -> bool:
    """The readings judged don't stand for the session: all of them together, or the other reader's by themselves, say
    something else about the target. Then neither is believed, for good or for bad."""
    rest = [r for r in every if r not in rs]
    return _look(rs, target) != _look(every, target) \
        or len(rest) >= MIN_READINGS and _look(rest, target) != _look(rs, target)


def judge(raw: list, target, start: float = WARMUP_S, blocked: str | None = None, cap=None) -> dict:
    """The verdict on one session.
    blocked: why its readings can't be about one configuration (its limit or settings changed while playing...): what was
    measured is kept, nothing is concluded. cap: the FPS limit it ran with, if known.
    → state    "unknown"   nothing can be said (reasons): also a short session, there but for one bad moment, or two
                           readers that contradict each other
               "below"     the median misses the target, whatever else is known
               "unstable"  the median is there, the smoothness isn't
               "reached"   the median is there; the smoothness can't be told (another reader)
               "met"       both, measured
      reasons  what decided it, most telling first
      (fps is the median of the readings judged; the session's own, over all of them, is its record's)
      fps, low (10th percentile of the readings' lowest half-second; only from a comparable source), poor (share of
      readings under READING_PCT), stable (True, False, None: unknown), source, n, span, left_out"""
    rs, left = readings(raw, start)
    every, by = rs, {}
    for x in rs:
        by.setdefault(x["source"], []).append(x)
    # Two readers in one session (gamescope didn't answer for a while): judged by one's readings, the comparable one if it
    # covers enough by itself, never both in one figure of lows. The other's must not say otherwise (_disagree)
    source = max(by, key=lambda s: (s in SOURCES and _covers(by[s]), len(by[s]), str(s))) if by else None
    if len(by) > 1:
        rs = by[source]
        left["source"] = len(every) - len(rs)
    out = {"state": "unknown", "reasons": [], "fps": None, "low": None, "poor": None, "stable": None, "source": source,
           "n": len(rs), "span": round(rs[-1]["at"] - rs[0]["at"]) if rs else 0, "left_out": left, "target": target}
    if rs:
        out["fps"] = round(_median([r["fps"] for r in rs]), 1)
    comparable = bool(rs) and source in SOURCES and all(r["low"] is not None for r in rs)
    if comparable:
        low = min(tenth([r["low"] for r in rs]), _median([r["fps"] for r in rs]))
        out["low"] = round(low, 1)
    if blocked:
        out["reasons"].append(blocked)
        return out
    if not _num(target) or target <= 0:
        out["reasons"].append("no_target")
        return out
    if len(by) > 1 and _disagree(rs, every, target):
        out["reasons"].append("sources_disagree")
    elif len(rs) < MIN_READINGS:
        out["reasons"].append("few_readings")
    elif rs[-1]["at"] - rs[0]["at"] < MIN_SPAN_S:
        out["reasons"].append("short_span")
    if out["reasons"]:
        return out
    good = sum(1 for r in rs if at_least(r["fps"], READING_PCT, target))
    one = False  # a short session with one bad moment: not smooth, not proof that it isn't
    if len(rs) < ENOUGH:
        bad = [r for r in rs if not at_least(r["fps"], READING_PCT, target)
               or comparable and not at_least(r["low"], LOW_PCT, target)]
        one = len(bad) == 1
    out["poor"] = round(1 - good / len(rs), 3)
    steady = good >= READING_SHARE * len(rs) - _EPS
    lows = at_least(low, LOW_PCT, target) if comparable else None
    out["stable"] = None if one else False if not steady or lows is False else True if lows else None
    miss = not reached(_median([r["fps"] for r in rs]), target)
    why = ["median"] if miss else []
    why += ["one_dip"] if one else ([] if steady else ["readings"]) + (["lows"] if lows is False else [])
    if miss and _num(cap) and 0 < cap < target:
        why.append("fps_limit")  # it ran under a lower limit: not the game's fault
    if lows is None:
        why.append("lows_unknown")
    out["reasons"] = why
    out["state"] = "below" if miss else "unknown" if one else {False: "unstable", None: "reached", True: "met"}[out["stable"]]
    return out


def cause(ses: dict, limit=None, max_w=None) -> str:
    """What probably keeps a session that missed its target from it. A guess, apart from the verdict:
      "power"    it used the whole power limit, the device allows more, and it wasn't at its thermal ceiling
      "gpu"      the GPU was busy nearly all the time
      "pending"  neither: an engine's own limit, one busy core, streaming, heat... A GPU with room isn't a proof that the
                 processor is what's short, and nothing here can measure that.
    ses: gpu (%), w (APU watts), temp (°C, the average). None: not even enough to guess (no GPU reading)."""
    gpu, w, temp = ses.get("gpu"), ses.get("w"), ses.get("temp")
    hot = _num(temp) and temp >= HOT_C
    if limit and _num(w) and w >= limit * AT_LIMIT and max_w and limit < max_w and not hot:
        return "power"
    if gpu is None:
        return "none"
    return "gpu" if gpu >= GPU_BUSY else "pending"


def verdict(rec: dict, target=None) -> dict:
    """A recorded session's verdict. One from before this module has only its median: whether it reached the target can
    be told, never whether it was smooth."""
    p = rec.get("perf")
    if isinstance(p, dict) and p.get("state") in STATES:
        return p
    r = reached(rec.get("fps"), target if target is not None else rec.get("target"))
    if r is None or rec.get("mixed"):
        return {"state": "unknown", "reasons": ["mixed" if rec.get("mixed") else "no_target"], "stable": None}
    return {"state": "reached" if r else "below", "reasons": ([] if r else ["median"]) + ["lows_unknown"], "stable": None}


def judged_fps(rec: dict):
    """The FPS a session was judged by: its verdict's, or its record's if it has none of its own. They only differ when two
    readers measured it, and what compares sessions goes by this one: the other may move with who measured, and not with the game."""
    fps = verdict(rec).get("fps")
    return fps if _num(fps) else rec.get("fps")


def summary(verdicts: list) -> dict:
    """What the sessions played in one same context say together, oldest first. "verified" wants the last two to be "met";
    one session is only that one. Sessions that say nothing are skipped, not counted for or against.
    → {"state": "verified" | a judge() state, "n": sessions with a verdict, "met", "unstable", "below"}"""
    vs = [v["state"] for v in verdicts if v.get("state") not in (None, "unknown")]
    out = {"state": vs[-1] if vs else "unknown", "n": len(vs), **{k: vs.count(k) for k in ("met", "unstable", "below")}}
    if len(vs) >= 2 and vs[-1] == vs[-2] == "met":
        out["state"] = "verified"
    return out


def goal(verdicts: list) -> tuple:
    """Whether the game meets its goal as it's set up now (docs/CAPABILITIES.md, "Performance"), from the sessions played
    that way, oldest first: ("meets" | "misses" | None, what's missing when None). Two sessions that agree, never one."""
    vs = [v for v in verdicts if v.get("state") not in (None, "unknown")]
    if not vs:
        return None, "not_enough_sessions" if verdicts else "no_session_yet"
    last = [v["state"] for v in vs[-2:]]
    if last == ["met", "met"]:
        return "meets", None
    if last == ["below", "below"]:
        return "misses", None
    return None, {"unstable": "unstable", "reached": "stability_unknown"}.get(last[-1], "not_enough_sessions")


def live_dip(fps: list, target) -> float | None:
    """The average of the last LIVE_READINGS when the game is running plainly under its target right now, else None. A
    warning while playing, never a verdict: a scene can be heavy and the session still hold."""
    ring = [x for x in (fps or [])[-LIVE_READINGS:] if _num(x)]
    if not _num(target) or target <= 0 or len(ring) < LIVE_READINGS:
        return None
    avg = sum(ring) / len(ring)
    poor = sum(1 for x in ring if not at_least(x, MISS_PCT, target))
    return avg if poor >= LIVE_POOR and not at_least(avg, MISS_PCT, target) else None
