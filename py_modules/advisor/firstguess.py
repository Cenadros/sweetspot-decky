"""The first recommendation's FPS and watts, before anything is learned (plan block 05, docs/design/b05). Pure.

Four numbers that aren't the same one:
  asked       the FPS the player chose, if they did: always kept
  automatic   with Automatic FPS: the one already in use, else a documented reference's, else the priority's (the device's ladder)
  reference   what a profile says: its watts go with its own FPS and no others
  observed    what sessions gave: learning's (blocks 01 to 03), never mixed in here
A reference is "documented" when the plugin ships it for this very device (a place to start), and "measured" when it was also played
at those watts and held those FPS. Anything else is an "estimate": another target, another device's, a profile that doesn't say whose
it is or that the plugin doesn't ship, or a number cut or rounded to what this device takes. Only what's measured, and exactly it,
is told as measured."""


def _n(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and 0 < x < 1000 else None


def reference(profile: dict | None, goal: str) -> dict | None:
    """What a profile says for a goal, as its file has it: {"fps" (None: it doesn't say), "watts", "device", "documented",
    "measured"}. None: no watts and no FPS. Where the file is ("_source", noted by who read it) says whether the plugin ships it: what
    a file outside says of its own origin proves nothing."""
    p = profile or {}
    pr = (p.get("presets") or {}).get(goal) or {}
    fps, watts, m = _n(pr.get("target_fps")), _n(pr.get("tdp_w")), pr.get("measured")
    if not fps and not watts:
        return None
    prov = p.get("provenance")
    ours = p.get("_source") == "incluido" and isinstance(prov, dict) and prov.get("source") == "bundled"
    documented = bool(fps and watts and p.get("device") and ours)
    return {"fps": fps, "watts": watts, "device": p.get("device"), "shipped": ours, "documented": documented,
            "measured": documented and isinstance(m, dict) and (_n(m.get("fps")), _n(m.get("watts"))) == (fps, watts)}


def here(ref: dict | None, dev: dict) -> bool:
    return bool(ref) and bool(dev.get("known", True)) and ref["device"] == dev["id"]


def automatic(dev: dict, ladder: int, ref: dict | None = None, held=None, used: bool = False) -> tuple:
    """(FPS, where from) with Automatic FPS. held: the one this game was applied or played with; used: it was, by a version that
    only knew the ladder. Neither moves because a profile says something else now."""
    documented = here(ref, dev) and ref["documented"] and ref["fps"] <= dev["max_hz"]
    fps = _n(held) or (ladder if used or not documented else ref["fps"])
    return int(fps), "priority" if fps == ladder else "reference" if documented and fps == ref["fps"] else "held"


def _step(dev: dict) -> int:
    return 1 if dev["tdp_range"][1] <= 15 else 2


def _needs(watts, measured_at, fps, dev: dict) -> float:
    lo = dev["tdp_range"][0]
    return lo + (max(watts, lo) - lo) * fps / measured_at


def scale(watts, measured_at, fps, dev: dict) -> int:
    """Watts for another FPS target, from the one they go with: the part above the device's lowest goes with the FPS. In the
    device's steps and range; the same target, the same watts."""
    lo, hi = dev["tdp_range"]
    if fps == measured_at:
        return int(max(lo, min(hi, round(watts))))
    v = _needs(watts, measured_at, fps, dev)
    return int(max(lo, min(hi, round(v / _step(dev)) * _step(dev))))


def watts(dev: dict, ladder: int, default, ref: dict | None, fps: int) -> dict:
    """→ {"watts" (None: none can be said), "sure": "measured" | "documented" | "estimate" | None, "why", "at": the FPS and watts
    it starts from}. why: None (measured, and exactly it), "documented" (the reference as it is, that nobody measured), "ref_fps"
    (another target), "ref_top" (it would take more than the most this device is asked for), "ref_low" (it's under the least),
    "ref_round" (not a number of watts that can be asked for), "no_fps" (it doesn't say at what FPS), "other_device" (a seed, not
    validated here), "no_device" (it doesn't say whose), "external" (the plugin doesn't ship it), "device" (no reference: the device's own), "unknown_device". ladder, default: the priority's FPS and watts on this device."""
    if not dev.get("known", True):
        return {"watts": None, "sure": None, "why": "unknown_device", "at": None}  # its range isn't known: it would be made up
    if ref and ref["watts"]:
        at = ref["fps"] or ladder  # one that doesn't say its FPS was written for the priority's
        w = scale(ref["watts"], at, fps, dev)
        if not ref["device"]:
            why = "no_device"
        elif not here(ref, dev):
            why = "other_device"
        elif not ref["shipped"]:
            why = "external"
        elif not ref["fps"]:
            why = "no_fps"
        elif ref["watts"] < dev["tdp_range"][0]:
            why = "ref_low"
        elif _needs(ref["watts"], at, fps, dev) > dev["tdp_range"][1]:
            why = "ref_top"
        elif fps != at:
            why = "ref_fps"
        elif w != ref["watts"]:
            why = "ref_round"
        else:
            why = None if ref["measured"] else "documented"
        return {"watts": w, "sure": "measured" if why is None else "documented" if why == "documented" else "estimate", "why": why,
                "at": {"fps": int(at), "watts": ref["watts"], "measured": ref["measured"]}}
    w = _n(default)
    return {"watts": scale(w, ladder, fps, dev) if w else None, "sure": "estimate" if w else None, "why": "device", "at": None}


def before(dev: dict, ladder: int, default, ref: dict | None, fps: int) -> int | None:
    """What versions before block 05 asked for: the reference's watts as if they were the ladder's. Never proposed any more: it only
    tells a limit SweetSpot left, or that waits, from any other, so that updating doesn't undo it."""
    lo, hi = dev["tdp_range"]
    w = _n((ref or {}).get("watts")) or _n(default)
    if w is None:
        return None
    if ref and ref["watts"] and ref["device"] and ref["device"] != dev["id"]:
        w = max(lo, min(hi, int(w)))
    return int(w) if fps == ladder else int(max(lo, min(hi, round((lo + (float(w) - lo) * fps / ladder) / _step(dev)) * _step(dev))))
