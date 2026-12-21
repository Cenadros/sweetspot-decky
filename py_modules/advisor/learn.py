"""Learning from sessions (docs/USER_JOURNEY.md, "Learning from sessions"): what two agreeing sessions played with
the game optimized say about its recommendation. Pure: sessions and the current recommendation in, one change out.

FPS can't show spare room, because the FPS limit caps it at the target: how busy the GPU was (the share of each
frame's time it worked) and the watts against the power limit say it instead.
"""

MISS = 0.90  # average FPS below 90 % of the target: the target was missed
REACHED = 0.97  # at 97 % of the target or more it was reached; in between (55 of 60) it nearly was: no change, and
#                 never fewer watts (plan U2: power isn't saved when the target, or reaching it, is in doubt)
FAR = 0.75  # below 75 %: far below, two steps
SPARE_GPU = 70  # GPU busy under 70 % of the time: room to spare
BUSY_GPU = 85  # GPU busy at least 85 %: the GPU is what's short
AT_LIMIT = 0.9  # the processor drew at least 90 % of the power limit: it used all of it
SETTLED_AFTER = 3  # sessions that change nothing before the recommendation stops changing
CHECK_GAIN = 0.06  # the first graphics step down must raise the average FPS this much, or it didn't help

# Raised first when there is room: the cheapest settings that show (the cost table, from the bottom), never the
# ones that are off for every goal (ray tracing, camera effects, VSync)
NEVER_RAISE = {"raytracing", "camera", "vsync", "textures"}  # textures stay as the table sets them (memory)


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
    if ratio < REACHED:
        return "near"  # neither missed nor reached: nothing to change, and nothing to save
    if gpu is None:
        return None
    return "spare" if gpu < SPARE_GPU else "ok"


def decide(kinds: list, ctx: dict) -> dict | None:
    """The change two agreeing sessions ask for. kinds: classify() of the sessions played since the last change,
    oldest first. ctx: limit, min_w, max_w, step_w (the power limit, the device's range and step), rows (graphics
    settings, most expensive first: {key, category, lowest, highest, cap}), fps_lower (the next step down the FPS ladder),
    priority (bateria, equilibrado, calidad: where room to spare goes) and last_raised (the setting raised last, if
    the recommendation still holds it raised).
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
    power = ctx.get("power", True)  # False: no energy evidence for these sessions, the watts stay as they are
    can_up = power and limit is not None and hi is not None and limit < hi
    raised = ctx.get("last_raised")
    if b in ("power", "gpu", "gpu_far") and raised and any(r["key"] == raised for r in rows):
        # Balanced and Image: a miss first takes back the last graphics raise (before more watts or other settings)
        return {"kind": "gfx", "key": raised, "steps": -1, "undo_raise": True}
    if b == "power":
        return {"kind": "power", "watts": min(hi, limit + step)} if can_up else None
    if base(b) == "gpu":
        for r in rows:
            if not r.get("lowest"):
                return {"kind": "gfx", "key": r["key"], "steps": -2 if a == b == "gpu_far" else -1}
        if can_up:
            return {"kind": "power", "watts": min(hi, limit + step)}
        if not power and limit is not None and hi is not None and limit < hi:
            return None  # more watts might reach it: wait for energy evidence before saying it can't
        return {"kind": "cant_reach", "fps": ctx.get("fps_lower")}
    if b == "cpu":
        return {"kind": "cpu_limited"}
    if b == "spare":
        up = next((r for r in reversed(rows)
                   if r.get("category") not in NEVER_RAISE and not r.get("highest") and not r.get("cap")), None)
        can_down = power and limit is not None and lo is not None and limit > lo
        if ctx.get("priority") in ("equilibrado", "calidad"):  # Balanced and Image: the image first
            if up:
                return {"kind": "gfx", "key": up["key"], "steps": 1}
            return {"kind": "power", "watts": max(lo, limit - step)} if can_down else None
        if can_down:  # Battery: fewer watts
            return {"kind": "power", "watts": max(lo, limit - step)}
        if up and ctx.get("priority") != "bateria":  # (no priority given: the cheapest visible setting up)
            return {"kind": "gfx", "key": up["key"], "steps": 1}
    return None


def check_step(base: float, after: list) -> str | None:
    """The first graphics step down, checked (USER_JOURNEY.md, "A busy GPU doesn't prove the graphics are what's
    short"): base, the mean FPS of the two sessions that asked for it; after, the FPS of the sessions played with it
    since, same goal, target and power limit. "pass", "fail" (under CHECK_GAIN better) or None (fewer than two)."""
    if len(after) < 2 or not base:
        return None
    mean = sum(after[-2:]) / 2
    return "pass" if mean / base - 1 >= CHECK_GAIN - 1e-9 else "fail"
