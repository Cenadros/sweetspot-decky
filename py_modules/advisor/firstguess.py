"""The first recommendation's FPS and watts, before anything is learned (plan block 05, docs/design/b05). Pure. Nothing reads it yet.

Four numbers that aren't the same one, and today share a denominator:
  asked       the FPS the player chose, if they did: always kept
  automatic   the priority's own, from the device's ladder
  reference   what a profile was measured at: its FPS and its watts go together, or say nothing
  observed    what sessions gave: learning's (blocks 01 to 03), never mixed in here"""


def _n(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and 0 < x < 1000 else None


def reference(profile: dict | None, goal: str) -> dict | None:
    """A profile's measured pair for a goal: {"fps", "watts", "device"}. None: not both, or not said on what."""
    pr = ((profile or {}).get("presets") or {}).get(goal) or {}
    fps, watts, on = _n(pr.get("target_fps")), _n(pr.get("tdp_w")), (profile or {}).get("device")
    return {"fps": fps, "watts": watts, "device": on} if fps and watts and on else None


def scale(watts, measured_at, fps, dev: dict) -> int:
    """Watts for another FPS target, from the one they were measured at: the part above the device's lowest goes with the FPS. In
    the device's steps and range."""
    lo, hi = dev["tdp_range"]
    step = 1 if hi <= 15 else 2
    if fps == measured_at:
        return int(max(lo, min(hi, round(watts))))
    v = lo + (max(watts, lo) - lo) * fps / measured_at
    return int(max(lo, min(hi, round(v / step) * step)))


def first(goal: str, dev: dict, automatic: int, defaults: dict, ref: dict | None = None, asked=None) -> dict:
    """→ {"fps", "fps_from": "asked" | "reference" | "automatic", "watts" (None: none can be said), "watts_from": "reference" |
    "device" | None, "sure": "measured" | "estimate" | "seed" | None, "why"}.
    dev: device.detect(). defaults: the device's watts for each goal, at its automatic target."""
    here = bool(ref) and ref["device"] == dev["id"] and dev.get("known", True)
    top = dev["max_hz"]
    if _n(asked):
        fps, by = int(min(asked, top)), "asked"
    elif here and ref["fps"] <= top:
        fps, by = int(ref["fps"]), "reference"
    else:
        fps, by = int(automatic), "automatic"
    out = {"fps": fps, "fps_from": by, "watts": None, "watts_from": None, "sure": None, "why": "unknown_device"}
    if not dev.get("known", True):
        return out  # its range isn't known: a number would be made up
    if ref:
        same = fps == ref["fps"]
        return {**out, "watts": scale(ref["watts"], ref["fps"], fps, dev), "watts_from": "reference",
                "sure": "seed" if not here else "measured" if same else "estimate",
                "why": "other_device" if not here else None if same else "other_fps"}
    w = _n(defaults.get(goal))
    return {**out, "watts": scale(w, automatic, fps, dev) if w else None, "watts_from": "device" if w else None, "sure": "estimate" if w else None,
            "why": "no_reference"}
