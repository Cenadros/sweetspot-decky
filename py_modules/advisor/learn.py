"""Learning from sessions (docs/USER_JOURNEY.md, "Learning from sessions"): what two agreeing sessions played with
the game optimized say about its recommendation. Pure: sessions and the current recommendation in, one change out.

Smoothness first (plan block 01): whether a session held its target comes from performance.py, and only one that held
it, measured, may lead to spending what's left over (fewer watts, or better graphics). FPS can't show spare room,
because the FPS limit caps it at the target: how busy the GPU was says it, but only once the target is known to hold.
"""
from . import performance as perf

FAR = 0.75  # below 75 %: far below, two steps
SETTLED_AFTER = 3  # sessions that change nothing before the recommendation stops changing
CHECK_GAIN = 0.06  # the first graphics step down must raise the average FPS this much, or it didn't help

# Raised first when there is room: the cheapest settings that show (the cost table, from the bottom), never the
# ones that are off for every goal (ray tracing, camera effects, VSync)
NEVER_RAISE = {"raytracing", "camera", "vsync", "textures"}  # textures stay as the table sets them (memory)


REGRESSED = {"near", "unstable", "power", "gpu", "gpu_far", "unclear"}  # the target, or its smoothness, didn't hold


def classify(ses: dict, target: float | None, limit: float | None, max_w: float | None) -> str | None:
    """One session, in one word:
    it held the target, measured: "spare" (the GPU has room) or "ok";
    it reached it but nothing says how smoothly: "reached";
    it reached it with stutters: "unstable";
    it nearly reached it (90 % to 98 %): "near";
    it missed it: "power" (the whole power limit used and the device allows more), "gpu" / "gpu_far" (GPU busy) or
    "unclear" (neither: the cause is pending, never "the processor");
    None when it can't say (no target, not enough readings, something changed while playing, no GPU reading)."""
    v = perf.verdict(ses, target)
    fps, state = v.get("fps") or ses.get("fps"), v["state"]
    if not target or fps is None or state == "unknown":
        return None
    if state == "below":
        if perf.at_least(fps, perf.MISS_PCT, target):
            return "near"
        why = perf.cause(ses, limit, max_w)
        return {"none": None, "pending": "unclear", "gpu": "gpu" if fps >= FAR * target else "gpu_far"}.get(why, why)
    if state in ("unstable", "reached"):
        return state
    if ses.get("gpu") is None:
        return None
    return "spare" if ses["gpu"] < perf.GPU_SPARE else "ok"


def decide(kinds: list, ctx: dict) -> dict | None:
    """The change two agreeing sessions ask for. kinds: classify() of the comparable sessions played since the last
    change, oldest first. ctx: limit, min_w, max_w, step_w (the power limit, the device's range and step), rows (graphics
    settings, most expensive first: {key, category, lowest, highest, cap, moves: the steps of -2, -1 and 1 that some that go
    together can take as one, else any}), apart (whether any of those left out could still go down), fps_lower (the next step down the FPS ladder),
    priority (bateria, equilibrado, calidad: where room to spare goes), last_raised (the setting raised last, if the
    recommendation still holds it raised), last_lowered (the power limit from before the last time it was lowered here),
    undo_first ("watts" or "gfx", the latest of the two) and floor (watts it's known not to hold under).
    → {"kind": "power", "watts"} | {"kind": "gfx", "key", "steps"} | {"kind": "cause_pending"} |
      {"kind": "cant_reach", "fps"} | {"kind": "settled"} | None (nothing yet)."""
    kinds = [k for k in kinds if k]
    if len(kinds) >= SETTLED_AFTER and all(k == "ok" for k in kinds[-SETTLED_AFTER:]):
        return {"kind": "settled"}
    if len(kinds) < 2:
        return None
    a, b = kinds[-2], kinds[-1]
    limit, lo, hi, step = ctx.get("limit"), ctx.get("min_w"), ctx.get("max_w"), ctx.get("step_w") or 1
    rows = ctx.get("rows") or []
    power = ctx.get("power", True)  # False: no energy evidence for these sessions, the watts stay as they are
    can_up = power and limit is not None and hi is not None and limit < hi
    if a in REGRESSED and b in REGRESSED:
        # it no longer holds with something SweetSpot spent: that goes back first, whatever the cause is
        undo = {}
        if ctx.get("last_raised") and any(r["key"] == ctx["last_raised"] for r in rows):
            undo["gfx"] = {"kind": "gfx", "key": ctx["last_raised"], "steps": -1, "undo_raise": True}
        was = ctx.get("last_lowered")
        if was and limit is not None and hi is not None and limit < was <= hi:
            undo["watts"] = {"kind": "power", "watts": was, "undo_lower": True}  # to where it held: needs no more proof
        if undo:
            return undo.get(ctx.get("undo_first")) or next(iter(undo.values()))
    can = lambda r, n: n in r.get("moves", (n,))  # noqa: E731
    base = lambda k: "gpu" if k == "gpu_far" else k
    if base(a) != base(b) or b in ("ok", "near", "unstable", "reached"):
        return None
    if b == "power":
        return {"kind": "power", "watts": min(hi, limit + step)} if can_up else None
    if base(b) == "gpu":
        for r in rows:
            if not r.get("lowest") and can(r, -1):
                return {"kind": "gfx", "key": r["key"], "steps": -2 if a == b == "gpu_far" and can(r, -2) else -1}
        if ctx.get("apart"):
            return None  # some graphics can still go down, and not as one step: neither more watts for that, nor "it can't"
        if can_up:
            return {"kind": "power", "watts": min(hi, limit + step)}
        if not power and limit is not None and hi is not None and limit < hi:
            return None  # more watts might reach it: wait for energy evidence before saying it can't
        if limit is not None and hi is None:
            return None  # how far it can go isn't known: nor, then, that it can't
        return {"kind": "cant_reach", "fps": ctx.get("fps_lower")}
    if b == "unclear":
        return {"kind": "cause_pending"}
    if b == "spare":
        up = next((r for r in reversed(rows)
                   if r.get("category") not in NEVER_RAISE and not r.get("highest") and not r.get("cap") and can(r, 1)), None)
        down = max(x for x in (lo, ctx.get("floor") or 0, (limit or 0) - step) if x is not None)
        can_down = power and limit is not None and lo is not None and limit > down
        if ctx.get("priority") in ("equilibrado", "calidad"):  # Balanced and Image: the image first
            if up:
                return {"kind": "gfx", "key": up["key"], "steps": 1}
            return {"kind": "power", "watts": down} if can_down else None
        if can_down:  # Battery: fewer watts
            return {"kind": "power", "watts": down}
        if up and ctx.get("priority") != "bateria":  # (no priority given: the cheapest visible setting up)
            return {"kind": "gfx", "key": up["key"], "steps": 1}
    return None


def broke(kinds: list) -> bool:
    """A settled recommendation no longer holds: the last two comparable sessions didn't."""
    kinds = [k for k in kinds if k]
    return len(kinds) >= 2 and kinds[-1] in REGRESSED and kinds[-2] in REGRESSED


def check_step(base: float, after: list, target: float | None = None) -> str | None:
    """The first graphics step down, checked (USER_JOURNEY.md, "A busy GPU doesn't prove the graphics are what's
    short"): base, the mean FPS of the two sessions that asked for it; after, the FPS of the sessions played with it
    since, same goal, target and power limit. "pass" (CHECK_GAIN better, or both now at the target when it wasn't
    before: the FPS limit leaves no room to gain more), "fail" or None (fewer than two)."""
    if len(after) < 2 or not base:
        return None
    if target and not perf.reached(base, target) and all(perf.reached(x, target) for x in after[-2:]):
        return "pass"
    mean = sum(after[-2:]) / 2
    return "pass" if mean / base - 1 >= CHECK_GAIN - 1e-9 else "fail"
