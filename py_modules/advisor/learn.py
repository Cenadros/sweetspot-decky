"""Learning from sessions (docs/USER_JOURNEY.md, "Learning from sessions"): what two agreeing sessions played with
the game optimized say about its recommendation. Pure: sessions and the current recommendation in, one change out.

FPS can't show spare room, because the FPS limit caps it at the target: how busy the GPU was (the share of each
frame's time it worked) and the watts against the power limit say it instead.
"""

MISS = 0.90  # average FPS below 90 % of the target: the target was missed
FAR = 0.75  # below 75 %: far below, two steps
SPARE_GPU = 70  # GPU busy under 70 % of the time: room to spare
BUSY_GPU = 85  # GPU busy at least 85 %: the GPU is what's short
AT_LIMIT = 0.9  # the processor drew at least 90 % of the power limit: it used all of it
SETTLED_AFTER = 3  # sessions that change nothing before the recommendation stops changing

# Raised first when there is room: the cheapest settings that show (the cost table, from the bottom), never the
# ones that are off for every goal (ray tracing, camera effects, VSync)
NEVER_RAISE = {"raytracing", "camera", "vsync"}


def classify(ses: dict, target: float | None, limit: float | None, max_w: float | None) -> str | None:
    """One session: "power" (missed, the processor used the whole power limit and the device allows more), "gpu" /
    "gpu_far" (missed, GPU busy), "cpu" (missed, GPU not busy: the processor limits it), "spare", "ok", or None
    when it can't say (no FPS target, no GPU reading)."""
    fps, gpu, w = ses.get("fps"), ses.get("gpu"), ses.get("w")
    if not target or fps is None:
        return None
    ratio = fps / target
    if ratio < MISS:
        if limit and w is not None and w >= limit * AT_LIMIT and max_w and limit < max_w:
            return "power"
        if gpu is None:
            return None
        if gpu >= BUSY_GPU:
            return "gpu_far" if ratio < FAR else "gpu"
        return "cpu"
    if gpu is None:
        return None
    return "spare" if gpu < SPARE_GPU else "ok"


def decide(kinds: list, ctx: dict) -> dict | None:
    """The change two agreeing sessions ask for. kinds: classify() of the sessions played since the last change,
    oldest first. ctx: limit, min_w, max_w, step_w (the power limit, the device's range and step), rows (graphics
    settings, most expensive first: {key, category, lowest, highest}), fps_lower (the next step down the FPS ladder).
    → {"kind": "power", "watts"} | {"kind": "gfx", "key", "steps"} | {"kind": "cpu_limited"} |
      {"kind": "cant_reach", "fps"} | {"kind": "settled"} | None (nothing yet)."""
    kinds = [k for k in kinds if k]
    if len(kinds) >= SETTLED_AFTER and all(k == "ok" for k in kinds[-SETTLED_AFTER:]):
        return {"kind": "settled"}
    if len(kinds) < 2:
        return None
    a, b = kinds[-2], kinds[-1]
    base = lambda k: "gpu" if k == "gpu_far" else k
    if base(a) != base(b) or b == "ok":
        return None
    limit, lo, hi, step = ctx.get("limit"), ctx.get("min_w"), ctx.get("max_w"), ctx.get("step_w") or 1
    rows = ctx.get("rows") or []
    can_up = limit is not None and hi is not None and limit < hi
    if b == "power":
        return {"kind": "power", "watts": min(hi, limit + step)} if can_up else None
    if base(b) == "gpu":
        for r in rows:
            if not r.get("lowest"):
                return {"kind": "gfx", "key": r["key"], "steps": -2 if a == b == "gpu_far" else -1}
        if can_up:
            return {"kind": "power", "watts": min(hi, limit + step)}
        return {"kind": "cant_reach", "fps": ctx.get("fps_lower")}
    if b == "cpu":
        return {"kind": "cpu_limited"}
    if b == "spare":
        if limit is not None and lo is not None and limit > lo:
            return {"kind": "power", "watts": max(lo, limit - step)}
        for r in reversed(rows):
            if r.get("category") not in NEVER_RAISE and not r.get("highest"):
                return {"kind": "gfx", "key": r["key"], "steps": 1}
    return None
