"""What a session is evidence for (plan block U2). Pure: a session's record in, verdicts with reasons out.

Every session long enough is an observation and is kept. On top of that, each use has its own test, so a missing
capability only loses that use (docs/EVIDENCE.md):

  fps       the FPS measured against an explicit target, even without a verifiable FPS limit
  power     comparing energy: valid APU telemetry, an effective power limit known (never a pending one, never one
            moved by an external Auto-TDP), the same context at the start and the end, and graphics known to stay
            the same (confirmed by their values, or, when they are opaque, by the player in a controlled trial, at
            lower confidence)
  graphics  learning the graphics: the graphics confirmed at the goal's values, start to end

A reason is always given when a use is refused; unknown is never read as fine.
"""

from . import performance  # one rule for "the target was reached", and for how smoothly (performance.py)

MIN_MIN = 5            # minutes played: shorter sessions say little
MIN_FPS_SAMPLES = 5    # FPS readings
MIN_APU_SAMPLES = 10   # APU power readings: below this the average isn't telemetry, it's a guess
REACHED_PCT = round(performance.MEDIAN_PCT * 100)  # shown to the player as the margin ("98 % of the target or more")
SAME_KEYS = ("goal", "target", "fps_limit", "plugged", "power", "gfx", "where", "version")  # what must not change for energy
GFX_KEYS = ("goal", "target", "fps_limit", "gfx", "where", "version")  # what must not change to learn graphics (power, plug don't)


def _same(a: dict | None, b: dict | None) -> bool:
    return (a or {}) == (b or {})


def frames(rec: dict) -> str | None:
    """Frame generation while it was played (rendering.frames, noted at both ends): "on", "off", "ambiguous" (also when the ends don't
    say the same), or None: nothing hinted at it, or it's from before it was looked at."""
    s = [(rec.get(k) or {}).get("fg") for k in ("ctx0", "ctx1") if rec.get(k)]
    return "on" if "on" in s else "ambiguous" if "ambiguous" in s or len(set(s)) > 1 else s[0] if s else None


def generated(rec: dict) -> str | None:
    """Why its FPS aren't the ones the game drew: the ones shown may have generated ones among them. None: no reason to think so."""
    return {"on": "fg_on", "ambiguous": "fg_ambiguous"}.get(frames(rec))


def fps_ok(rec: dict) -> tuple[bool, str | None]:
    if rec.get("mixed"):
        return False, "mixed"  # its FPS target or limit changed mid-game
    if (rec.get("min") or 0) < MIN_MIN:
        return False, "short"
    if (rec.get("fps_n") if rec.get("fps_n") is not None else MIN_FPS_SAMPLES) < MIN_FPS_SAMPLES:
        return False, "few_samples"
    if rec.get("warm"):
        return False, "few_samples"  # its readings are the warm-up's: menus and loading, not the game
    if rec.get("fps") is None:
        return False, "no_fps"
    if not rec.get("target"):
        return False, "no_target"
    if (why := generated(rec)):
        return False, why  # what's shown is kept and told; it proves nothing of a target the game has to draw
    return True, None


# what changed at some point while playing (noted as it happened, even if back by the close) → the context key
VARIED = {"fps_limit": "fps_limit", "goal": "goal", "target": "target", "plugged": "plugged", "screen": "where", "watts": "power",
          "steam_watts": "power", "panel": "power"}


def plug_known(rec: dict) -> bool:
    """Whether it was plugged in is known from start to end. A battery that couldn't be read says neither, nor that it changed."""
    return all((rec.get(k) or {}).get("plugged") is not None for k in ("ctx0", "ctx1") if k in rec) \
        and "plugged" not in (rec.get("lost") or [])


def _changed(rec: dict, keys=SAME_KEYS) -> list:
    s, e = rec.get("ctx0"), rec.get("ctx1")
    if not s or not e:
        return ["unknown"]
    out = [k for k in keys if not _same(s.get(k), e.get(k)) and not (k == "plugged" and None in (s.get(k), e.get(k)))]
    if "where" in keys and "where" not in out and "screen" in (rec.get("lost") or []):
        out.append("where")
    for v in rec.get("varied") or []:
        k = VARIED.get(v)
        if k in keys and k not in out:
            out.append(k)
    return out


def power_ok(rec: dict) -> tuple[bool, str | None, str | None]:
    """→ (ok, reason when not, confidence "high" | "low")."""
    ok, why = fps_ok(rec)
    if not ok:
        return False, why, None
    if rec.get("w") is None:
        return False, "no_watts", None
    if (rec.get("apu_n") if rec.get("apu_n") is not None else 0) < MIN_APU_SAMPLES:
        return False, "coverage", None
    ch = _changed(rec)
    if ch:
        return False, "changed:" + ",".join(ch), None
    if not plug_known(rec):
        return False, "charger_unknown", None
    ctx = rec["ctx0"]
    if (ctx.get("fps_limit") or {}).get("source") == "pending":
        return False, "fps_limit_pending", None
    pw = ctx.get("power") or {}
    if pw.get("pending"):
        return False, "limit_pending", None
    if pw.get("auto"):
        return False, "auto_tdp", None  # an external Auto-TDP moves the watts itself: measured, never compared
    if pw.get("source") == "panel" and pw.get("auto") is None:
        return False, "auto_unknown", None  # Panel de Control's Auto-TDP not known to be off
    if pw.get("limit") is None:
        return False, "limit_unknown", None
    if rec.get("power_user"):
        return False, "player_changed", None
    g = ctx.get("gfx") or {}
    if g.get("state") == "confirmed" and g.get("print"):
        return True, None, "high"
    trial = rec.get("trial") or {}
    if trial.get("confirmed") and (trial.get("scene") or trial.get("id")):
        return True, None, "low"  # opaque graphics: the player says scene and settings stayed the same
    return False, "graphics_unknown", None


def graphics_ok(rec: dict) -> tuple[bool, str | None]:
    ok, why = fps_ok(rec)
    if not ok:
        return False, why
    ch = _changed(rec, GFX_KEYS)
    if ch:
        return False, "changed:" + ",".join(ch)
    if ((rec.get("ctx0") or {}).get("fps_limit") or {}).get("source") == "pending":
        return False, "fps_limit_pending"
    g = (rec.get("ctx0") or {}).get("gfx") or {}
    if g.get("state") != "confirmed":
        return False, "graphics_unconfirmed"
    if not g.get("at_goal"):
        return False, "not_at_goal"
    return True, None


def assess(rec: dict) -> dict:
    """Each use of the session, with why not."""
    f, fw = fps_ok(rec)
    p, pw, conf = power_ok(rec)
    g, gw = graphics_ok(rec)
    return {"observation": True, "fps": {"ok": f, "why": fw}, "power": {"ok": p, "why": pw, "confidence": conf},
            "graphics": {"ok": g, "why": gw}}


def _key(rec: dict) -> dict:
    """What two sessions must share to compare their energy: everything but the power limit. A session of a
    controlled trial (block U2.2) is linked by the trial's id, never by its scene's name: it is compared only with
    the other session of the same trial, never with an ordinary one."""
    c = rec.get("ctx0") or {}
    g = c.get("gfx") or {}
    trial = rec.get("trial") or {}
    return {"goal": c.get("goal"), "target": c.get("target"), "fps_limit": c.get("fps_limit"),
            "plugged": c.get("plugged"), "source": (c.get("power") or {}).get("source"), "build": rec.get("build"),
            "where": c.get("where"), "version": version(rec),
            "graphics": g.get("print") if g.get("state") == "confirmed" else ("trial", trial.get("id") or
                                                                              trial.get("scene")),
            "trial": trial.get("id")}


WINDOW_MIN = 10  # a controlled trial's sessions: minutes of valid window (block U2.2)


def _first(win: dict, n: int) -> dict:
    """The first n minutes of a trial session's valid window (minutes: [fps, low, watts, FPS readings, APU
    readings]): FPS the median of the minutes', watts the mean of the readings."""
    b = ((win or {}).get("b") or [])[:n]
    fs = sorted(x[0] for x in b if x[0] is not None)
    lows = [x[1] for x in b if x[1] is not None]
    wn = sum(x[4] for x in b if x[2] is not None)
    ws = sum(x[2] * x[4] for x in b if x[2] is not None)
    return {"fps": round(fs[len(fs) // 2], 1) if fs else None, "low": min(lows) if lows else None,
            "w": round(ws / wn, 1) if wn else None, "fps_n": sum(x[3] for x in b), "apu_n": sum(x[4] for x in b)}


def _windows(a: dict, b: dict):
    """Two trial sessions over equivalent windows: the first N minutes of each valid window, N the shorter (at
    least WINDOW_MIN). → (a, b, N) with their FPS and watts over those minutes, or a reason."""
    wa, wb = a.get("win") or {}, b.get("win") or {}
    n = min(int(wa.get("min") or 0), int(wb.get("min") or 0))
    if n < WINDOW_MIN:
        return None, None, "window_short"
    fa, fb = _first(wa, n), _first(wb, n)
    for f in (fa, fb):
        if f["fps"] is None or f["w"] is None or f["fps_n"] < MIN_FPS_SAMPLES or f["apu_n"] < MIN_APU_SAMPLES:
            return None, None, "window_coverage"
    return {**a, **fa}, {**b, **fb}, n


def _trial_pair(a: dict, b: dict, provisional: bool) -> list:
    """Two sessions of a controlled trial (block U2.2) compare only as its session 1 and its session 2, each with
    its verdict saved as valid. provisional: session 2's verdict is being decided now (main's judge), so only its
    number counts; everywhere else (Measure, energy_evidence) only the saved verdicts do: a cancelled, discarded or
    earlier attempt never pairs."""
    ta, tb = a.get("trial") or {}, b.get("trial") or {}
    if not ta.get("id") and not tb.get("id"):
        return []
    if {ta.get("n"), tb.get("n")} != {1, 2}:
        return ["trial:pair"]
    why = []
    for name, t in (("a", ta), ("b", tb)):
        if provisional and t.get("n") == 2:
            continue
        if t.get("ok") is not True:
            why.append(f"trial:{name}:{t.get('why') or 'not_valid'}")
    return why


def compare(a: dict, b: dict, provisional: bool = False) -> dict:
    """Two sessions' energy, side by side, only when both may be compared and share their context. The trace names
    both sessions and the context, so the result can be checked; nothing is learned or applied from it here (block
    U2 keeps new proposals as observations until 01, 02 and 03)."""
    why = []
    for name, r in (("a", a), ("b", b)):
        ok, w, _ = power_ok(r)
        if not ok:
            why.append(f"{name}:{w}")
    ka, kb = _key(a), _key(b)
    if not why:
        why += [f"differs:{k}" for k in ka if ka[k] != kb[k]]
    if not why:
        why += _trial_pair(a, b, provisional)
    n = None
    if not why and (a.get("win") or b.get("win")):
        a2, b2, n = _windows(a, b)
        if a2 is None:
            why.append(n)
        else:
            a, b = a2, b2
    out = {"comparable": not why, "why": why,
           "trace": {"a": a.get("at"), "b": b.get("at"), "context": ka}}
    if n and not why:
        out["trace"]["window_min"] = n
    if why:
        return out
    conf = "low" if "low" in (power_ok(a)[2], power_ok(b)[2]) else "high"
    if (place(a) or [None])[-1] is None:
        conf = "low"  # it isn't known that both were drawn at the same resolution
    la, lb = a["ctx0"]["power"]["limit"], b["ctx0"]["power"]["limit"]
    out.update(confidence=conf, limit=[la, lb], w=[a["w"], b["w"]], fps=[a["fps"], b["fps"]], low=[lows(a), lows(b)],
               delta_w=round(b["w"] - a["w"], 1), delta_fps=round(b["fps"] - a["fps"], 1),
               reached=[held(a), held(b)])
    return out


def reached(fps, target) -> bool | None:
    """The target reached (performance.MEDIAN_PCT or more), apart from whether the measurement is valid and from how
    smooth it was. None when either is unknown."""
    return performance.reached(fps, target)


def _power_seen(rec: dict):
    """The power a session was played with, as [source, limit] or [source, "auto"] (an Auto-TDP is a way of playing of
    its own); None when nobody knows. Power Control's limit is only known once the panel has looked: a look during the
    session counts, whichever end it's at. With no limit of the game's own that SweetSpot knows of, the one in force as it was
    played ("watts_on", read while it ran). A device where nothing sets a limit is a known case: ["none", None]."""
    ends = [(rec.get(k) or {}).get("power") or {} for k in ("ctx0", "ctx1")]
    if any(p.get("pending") for p in ends) or not rec.get("ctx0"):
        return None
    src = ends[0].get("source")
    if any(p.get("auto") for p in ends):
        return [src, "auto"]
    if src == "panel":
        known = [p.get("limit") for p in ends if p.get("limit") is not None and p.get("auto") is False]
        return [src, known[-1]] if known else None
    if ends[0].get("limit") is not None or src not in ("steam", "helper"):
        return [src, ends[0].get("limit")]
    on = rec["ctx0"].get("watts_on")
    return None if on is None else [src + IN_FORCE, on]  # nobody's limit for the game: not the same as its own


def held(rec: dict, target=None) -> bool | None:
    """The session held its target, smoothness included (True), missed it (False), or neither can be said (None): what
    Measure calls "reached"."""
    return {"met": True, "below": False}.get(performance.verdict(rec, target)["state"])


def lows(rec: dict) -> float | None:
    """A session's lows, to be shown or put next to another's: None if its verdict couldn't use them (another reader's, two readers',
    or a reading without its own), or if they may be of a reading it left out: a trial's window has them all (the minute after waking
    up too), and doesn't say which. One from before the verdict says what it always did. The record keeps its figure."""
    p, low = rec.get("perf"), rec.get("low")
    if not isinstance(p, dict):
        return low
    left = p.get("left_out")
    left = left if isinstance(left, dict) else {}
    if p.get("low") is None or left.get("source"):
        return None
    if left.get("resume") or left.get("invalid"):
        # any other session's was noted without those: it's the one that was judged. A trial's is known by its id where its window isn't at hand
        trial = rec.get("trial")
        guided = rec.get("win") or isinstance(trial, dict) and trial.get("id")
        return low if not guided and performance._num(low) and low == p["low"] else None
    return low


def perf_block(rec: dict) -> str | None:
    """Why a session's readings can't be about one configuration, or None: what it's played at, its power limit, its
    graphics or its screen changed while playing, or it isn't known that they didn't. (Plugged in or out by itself changes neither, and
    Power Control's limit seen for the first time isn't a change.)"""
    if rec.get("mixed"):
        return "mixed"
    ch = _changed(rec, ("goal", "target", "fps_limit", "power", "gfx", "where", "version"))
    if "power" in ch and not {"watts", "steam_watts", "panel"} & set(rec.get("varied") or []):
        a, b = ((rec.get(k) or {}).get("power") or {} for k in ("ctx0", "ctx1"))
        if a.get("source") == b.get("source") == "panel" and None in (a.get("limit"), b.get("limit")):
            ch.remove("power")
    return "changed:" + ",".join(ch) if ch else generated(rec)


FG_OFF = "fg:off"  # at the end of same_config and regression_key, when it was known to be off
IN_FORCE = ": in force"  # after who sets the power: nobody's limit for this game
PLUG, WATTS, SIZE = 4, 6, 12  # where same_config says whether it was plugged in, the power limit and the resolution


def place(rec: dict) -> list | None:
    """The console and screen a session was played on (block 03), and the game's own resolution where its settings say it.
    None: not known (recorded before block 03, or the screen couldn't be told). A resolution that isn't known is said as
    such (None in its place): it's grouped with others not known on the same screen, for the history and estimates, and that
    proves nothing (certain())."""
    w = (rec.get("ctx0") or {}).get("where") or {}
    if not w.get("device") or not w.get("screen"):
        return None
    return [w["device"], w["screen"], w.get("size")]


def certain(cfg: list | None) -> bool:
    """Two sessions with this same_config were played alike for sure: its resolution is known too. Without it they may be
    grouped, never taken as proof nor to spend margin."""
    return bool(cfg) and len(cfg) > SIZE and cfg[SIZE] is not None


def context(rec: dict) -> list | None:
    """[screen, resolution or None, plugged in] a whole session was played with: what learning is kept apart by. None: it
    changed while playing (or the game's version did), or it isn't known."""
    at = place(rec)
    plug = (rec.get("ctx0") or {}).get("plugged")
    if at is None or not plug_known(rec) or version(rec) is None or _changed(rec, ("where", "plugged")):
        return None
    return [at[1], at[2], bool(plug)]


def version(rec: dict):
    """The game's version a session was played with, from its launch to its close: Steam's build, or a shortcut's program as it
    was. None: unknown at any of them, or not the same: it's no version's proof."""
    seen = [(rec.get(k) or {}).get("version") for k in ("ctx0", "ctx1") if k in rec]
    if "v0" in rec:
        seen.append(rec["v0"])  # as it was launched
    if rec.get("build"):
        seen.append(rec["build"])
    return seen[0] if seen and len(set(seen)) == 1 else None


def same_config(rec: dict, plug: bool = True, build: bool = True) -> list | None:
    """What two sessions must share for their FPS to say the same thing twice, power limit and graphics included; None
    when part of it isn't known or changed, so it matches no other. A plain list, to be kept with what was learned.
    plug, build: plugged in or not, and the game's version, count too."""
    c = rec.get("ctx0") or {}
    fl, g, pw = c.get("fps_limit") or {}, c.get("gfx") or {}, _power_seen(rec)
    if g.get("state") not in ("confirmed", "opaque") or not g.get("print"):
        return None  # nobody knows what graphics it was played with: it was measured, and it confirms no other
    if pw is None or fl.get("source") == "pending" or plug and (not plug_known(rec) or "plugged" in _changed(rec, ("plugged",))):
        return None
    at = place(rec)
    if at is None or "ctx1" in rec and "where" in _changed(rec, ("where",)) or build and version(rec) is None:
        return None  # history: it says how it went, not that it's still so here
    if generated(rec):
        return None
    return [rec.get("build") if build else None, c.get("goal"), c.get("target"), fl.get("value"),
            c.get("plugged") if plug else None, *pw, g.get("state"), g.get("print"), (rec.get("trial") or {}).get("id"),
            *at, version(rec) if build else None,
            # known to be off, where there is one: not the same as nobody having looked, or no hint of any (as it's always been)
            *([FG_OFF] if frames(rec) == "off" else [])]


def sid(rec: dict) -> str:
    """A session's identity for the panel: its record's own values, so it survives the list being trimmed and two
    sessions saved in the same minute stay apart."""
    return "|".join(str(rec.get(k)) for k in ("at", "min", "fps", "low", "w", "fps_n", "apu_n"))


def sids(recs: list) -> list:
    """Each session's identity in a list, oldest first: identical records (impossible in play, a session lasts 5
    minutes) are told apart by their order, the same in any part of the list that keeps them."""
    seen: dict = {}
    out = []
    for r in recs:
        k = sid(r) if isinstance(r, dict) else ""
        n = seen.get(k, 0)
        seen[k] = n + 1
        out.append(k if n == 0 else f"{k}#{n}")
    return out


def observed(recs: list, limit: int = 3) -> list:
    """The comparisons Measure shows (block U2.1): comparable pairs played at two different power limits, newest
    first, each session in at most one of them so every comparison points at its own two sessions. recs: one
    game's sessions, oldest first, already narrowed to one priority and FPS target. Observation only."""
    ids = {id(r): i for r, i in zip(recs, sids(recs))}
    ok = [r for r in recs if isinstance(r, dict) and power_ok(r)[0]]
    pairs = []
    for i, a in enumerate(ok):
        for b in ok[i + 1:]:
            c = compare(a, b)
            if c["comparable"] and c["limit"][0] != c["limit"][1]:
                pairs.append((max(str(a.get("at")), str(b.get("at"))), c, a, b))
    pairs.sort(key=lambda p: p[0], reverse=True)
    used, out = set(), []
    for _, c, a, b in pairs:
        ia, ib = ids[id(a)], ids[id(b)]
        if ia in used or ib in used:
            continue
        used |= {ia, ib}
        out.append(dict(c, sids=[ia, ib], min=[a.get("min"), b.get("min")],
                        target=a.get("target"), pct_w=round(100 * c["delta_w"] / c["w"][0]) if c["w"][0] else None))
        if len(out) >= limit:
            break
    return out


BEYOND = 10000  # FPS or watts that nothing here gets anywhere near: a figure that's been damaged. Under 0.1 there's none either: they're kept with one decimal


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e12  # (nor one with no end, nor nothing at all)


def _of(kind: str, v) -> bool:
    return {"word": isinstance(v, str), "number": _number(v), "count": _number(v) and v >= 0, "amount": _number(v) and 0.1 <= v < BEYOND, "target": _number(v) and 0 <= v < BEYOND, "yes": isinstance(v, bool), "names": isinstance(v, list) and all(isinstance(x, str) for x in v), "part": isinstance(v, dict),
            "size": isinstance(v, (list, tuple)) and len(v) == 2 and all(_number(x) and 200 <= x <= 16000 and x == int(x) for x in v)}[kind]


# what a session's record has in each place, of all that's read of it. None in any of them is "not known"
_PLACES = {(): {**dict.fromkeys(("preset", "goal", "opt", "build", "v0", "tool", "situ"), "word"), **dict.fromkeys(("temp", "tmax", "bat"), "number"),
                **dict.fromkeys(("min", "low", "fps_n", "apu_n", "gpu", "gpu_n"), "count"), "target": "target", **dict.fromkeys(("fps", "w", "limit"), "amount"),  # (an old one's target may be 0: its priority's own)
                **dict.fromkeys(("mixed", "warm", "power_user"), "yes"), "varied": "names", "lost": "names", **dict.fromkeys(("ctx0", "ctx1", "perf", "trial", "id"), "part")},
           ("ctx",): {**dict.fromkeys(("goal", "version", "fg"), "word"), "target": "target", "watts_on": "amount", "plugged": "yes", **dict.fromkeys(("fps_limit", "power", "gfx", "where", "whole"), "part")},
           ("ctx", "fps_limit"): {"value": "amount", "source": "word"}, ("ctx", "power"): {"source": "word", "limit": "amount", "auto": "yes", "pending": "yes"},
           ("ctx", "gfx"): {"state": "word", "print": "word", "at_goal": "yes"}, ("ctx", "where"): {"device": "word", "screen": "word", "size": "size"},
           ("perf",): {"state": "word", "fps": "count", "low": "count", "stable": "yes", "reasons": "names"}, ("trial",): {"id": "word", "scene": "word", "confirmed": "yes", "n": "number"}}
_NO_VERDICT = {"state": "unknown", "reasons": []}  # (without one at all, it'd be judged by its median alone)
_BESIDE = ("low", "w", "apu_n", "gpu", "gpu_n", "temp", "tmax", "bat", "perf")  # what's told of a session next to its FPS: they can be compared without it
_DOUBT = ("varied", "lost", "trial", "id", "n")  # without these nobody can say that it was one same thing from its start to its end, nor whose it is


def legible(rec) -> dict | None:
    """A session's record with only what can be read of it: something else in the place of a figure, a word or a part, or a figure that can't be (FPS or watts of nothing or less, or of thousands and thousands), isn't known, and the rest is as it was → another one, equal to it if nothing's wrong.
    None: not even when it was. If it can't be read whether something changed while it was played, it's taken that it did. For looking at a history that has something damaged in it: nothing's written back."""
    doubt = []

    def read(x: dict, at: tuple) -> dict:
        out = {}
        for k, v in x.items():
            kind = _PLACES[at].get(k)
            if v is not None and kind and not _of(kind, v) and not (at == ("ctx", "power") and k == "limit" and v == "moved"):  # (a trial says that its limit moved)
                out[k] = True if kind == "yes" and not at else "ambiguous" if k == "fg" else 0 if k == "fps_n" else dict(_NO_VERDICT) if k == "perf" else None
                if not at and k in _DOUBT[:3] or at == ("trial",) and k in _DOUBT[3:]:
                    doubt.append(k)
                if at == () and k == "target" and "goal" not in x:
                    out["goal"] = None  # (nor is it the one its priority would have)
                continue
            inside = (*at, "ctx" if k in ("ctx0", "ctx1") else k)
            out[k] = read(v, inside) if kind == "part" and v and inside in _PLACES else v
        return dict(_NO_VERDICT) if at == ("perf",) and out.get("state") not in performance.STATES else out
    if not isinstance(rec, dict) or not isinstance(rec.get("at"), str):
        return None
    out = read(rec, ())
    if out.get("w") is not None and "apu_n" in out and not out["apu_n"]:
        out["w"] = None  # watts that nobody read (an older session doesn't say how many readings there were)
    return {**out, "mixed": True} if doubt else out


LIMITED = ("confirmed", "saved", "unverified")  # who may say an FPS limit's figure (main.py's _fps_limit_now): Steam, SweetSpot for a shortcut that Steam says nothing of, or an older version that never handed it to Steam


def regression_key(rec: dict):
    """The context a session's FPS can be compared in across game builds (block U2.1, the update notice): None when
    it can't serve: changed mid-game (noted or between start and close), a pending FPS limit or power limit, an FPS limit nobody
    says whose it is (one an older version saved and never handed to Steam isn't the same as one Steam holds, with the
    same figure; nor is having noted none the same as Steam saying there's none, or as never having looked), an external Auto-TDP, Panel de Control's Auto-TDP unknown, or a player's power change. Sessions from before U2 (no
    context recorded) are compared only among themselves. Watts aren't needed. What isn't known (the graphics, the power in force,
    the FPS limit, the screen, the game's resolution) isn't the same as another that isn't known either; what an older session
    doesn't have at all is another thing, and it's compared with the ones that don't either. Nor does a session serve that was
    all warm-up, that says it had too few readings, that says two versions of the game, or whose record is damaged in what
    it's compared by (legible)."""
    r = {"at": "", **{k: v for k, v in rec.items() if k not in _BESIDE}}
    if legible(r) != r or rec.get("warm") or "fps_n" in rec and (rec["fps_n"] or 0) < MIN_FPS_SAMPLES:
        return None
    if rec.get("mixed") or rec.get("varied") or rec.get("power_user"):
        return None
    c0, c1 = rec.get("ctx0"), rec.get("ctx1")
    if any(v not in (None, rec.get("build")) for v in (rec.get("v0"), (c0 or {}).get("version"))) or not plug_known(rec):
        return None
    if "ctx0" not in rec and "ctx1" not in rec:  # (with one that says nothing, it couldn't be read: that's not an older session)
        return ("legacy", *((k, rec[k]) for k in ("limit", "situ") if rec.get(k)))  # (what those did say of how they were played)
    if not c0 or not c1 or _changed(rec) or generated(rec):
        return None
    fl, pw, g = c0.get("fps_limit") or {}, c0.get("power") or {}, c0.get("gfx") or {}
    if pw.get("source") not in ("steam", "helper", "panel", "none") or pw.get("limit") == "moved" or pw["source"] == "none" and pw.get("limit") is not None:
        return None  # nobody knows whose it is, or it says one thing and the opposite
    if any("fps_limit" in c and (c["fps_limit"] or {}).get("source") not in (LIMITED if (c["fps_limit"] or {}).get("value") else ("none", "confirmed")) for c in (c0, c1)):
        return None  # the same of the FPS limit: a figure is of somebody who's known, and that there's none is only known when it's said
    if pw.get("pending") or pw.get("auto") \
            or (pw.get("source") == "panel" and pw.get("auto") is None) or ("fps_limit" in c0) != ("fps_limit" in c1):
        return None
    power = _power_seen(rec)
    if power is None or ("gfx" in c0 or "gfx" in c1) and (g.get("state") not in ("confirmed", "opaque") or not g.get("print")):
        return None
    at = ("before",)  # (from before it was noted where)
    if "where" in c0 or "where" in c1:
        at = place(rec)
        if at is None or at[1] not in ("own", "external") or at[0] == "unknown" or at[2] is None:
            return None
        at = (*at[:2], tuple(at[2]))  # (from JSON it's a list, and this is a key)
    return ("ctx", c0.get("goal"), c0.get("target"), fl.get("value"), fl.get("source"), c0.get("plugged"), *power, g.get("state"), g.get("print"), *at, *([FG_OFF] if frames(rec) else []))
