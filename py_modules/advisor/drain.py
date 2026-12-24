"""What the whole console drains from its battery, and how long that'd last (plan block 07, point 3). Pure: nothing calls it, it reads no
sensor and writes nothing. It works on sessions that would carry a "battery" record; today's don't (docs/design/b07/BATTERY.md), and of
those it says so and nothing else.

Four things that aren't each other, and none is worked out from another:
  the energy there is now (Wh), what the battery holds when full (Wh), what the whole console drains (W), and what the APU draws (W).
The power limit isn't any of them: it's what the APU is allowed.

A drain is measured, from the battery alone. Hours are always an estimate, and say so.

rec["battery"] = {"start", "end": {"t": seconds played, "now_wh", "full_wh", "status"}, "readings": {"w": the mean of the battery's own draw,
"n", "secs": how long they cover} | None, "from": "energy", the battery says its Wh | "charge", it says Ah, and they were worked out by a voltage, "plugged_any": plugged in at any moment, "slept": suspended meanwhile, "brightness": [lowest,
highest] (0 to 1), "hz": [lowest, highest] the screen's}"""
from . import evidence, gains, identity, performance

MIN_S = 600          # shorter than this, a drain is mostly the battery's own rounding
MIN_WH = 0.5         # and so is a smaller drop
MIN_W = 0.5          # no console being played drains less: it's a reading that isn't one
MIN_READINGS = 20    # of the battery's draw
COVER = 0.8          # and how much of the session they have to cover
AGREE = 0.15         # how far apart both ways of measuring one session may be
SAME_LIGHT = 0.02    # of the screen's whole range
NEED = 2             # sessions, of each side or to estimate
FLOOR_W, FLOOR = 0.5, 0.05  # less than this between two drains is no difference: watts, and share
FULL_MOVES = 0.02    # what the battery holds when full doesn't change in one session
APU_SLACK = 0.10     # the whole can't drain less than one of its parts; they're read apart, so with some room


def _num(v) -> bool:
    return performance._num(v) and abs(v) < 1e9  # (no figure here is anywhere near; one that is can't even be worked with)


def _part(d: dict, k: str) -> dict:
    return d.get(k) if isinstance(d.get(k), dict) else {}


def _sound(rec) -> bool:
    """A record whose parts are what they should be. A damaged one says nothing, and breaks nothing."""
    return isinstance(rec, dict) and all(rec.get(k) is None or isinstance(rec[k], dict) for k in ("ctx0", "ctx1", "trial", "perf")) \
        and all((rec.get(c) or {}).get(k) is None or isinstance(rec[c][k], dict) for c in ("ctx0", "ctx1") for k in ("power", "gfx", "where", "fps_limit")) \
        and all(rec.get(k) is None or isinstance(rec[k], list) and all(isinstance(x, str) for x in rec[k]) for k in ("varied", "lost")) and (rec.get("apu_n") is None or _num(rec["apu_n"])) \
        and not any(isinstance(v, (list, dict)) for v in (rec.get("build"), rec.get("v0"), *((rec.get(c) or {}).get(k) for c in ("ctx0", "ctx1") for k in ("version", "fg"))))


def _range(v, lo: float, hi: float) -> list | None:
    return list(v) if isinstance(v, (list, tuple)) and len(v) == 2 and all(_num(x) and lo <= x <= hi for x in v) and v[0] <= v[1] else None


def energy(b: dict) -> str | None:
    """Why a reading of the battery (sensors.battery) can't be right, or None. What there is and what it holds are two things: both are
    asked for, and one doesn't stand for the other. Nor are they taken when they were worked out from a charge by the voltage of the moment,
    that falls as it empties, or when nobody knows where they come from."""
    if b.get("now_wh") is not None and b.get("full_wh") is not None and b.get("from") != "energy":
        return "energy_by_charge" if b.get("from") == "charge" else "energy_origin_unknown"
    now, full = b.get("now_wh"), b.get("full_wh")
    if now is None or full is None:
        return "no_energy"
    return None if _num(now) and _num(full) and full > 0 and 0 <= now <= full * (1 + FULL_MOVES) else "invalid_energy"


def drained(rec: dict) -> dict:
    """What the whole console drained in one session → {"w", "wh", "hours", "by": "both" | "energy" (the drop of what there was) | "readings"
    (the mean of the battery's draw)}, or {"why"}: it can't be told. Only unplugged from start to end, and never suspended."""
    if not _sound(rec):
        return {"why": "damaged"}
    b = rec.get("battery")
    if not isinstance(b, dict):
        return {"why": "old_record" if rec.get("bat") is not None else "no_battery"}  # (a rounded share of nobody knows how much)
    a, z = _part(b, "start"), _part(b, "end")
    if b.get("plugged_any") is None or b.get("slept") is None:
        return {"why": "incomplete"}
    if b["plugged_any"] or not evidence.plug_known(rec) or any((rec.get(k) or {}).get("plugged") is not False for k in ("ctx0", "ctx1")) or "plugged" in (rec.get("varied") or []):
        return {"why": "charger_unknown" if not b["plugged_any"] and not evidence.plug_known(rec) else "plugged_in"}
    if any(x.get("status") != "Discharging" for x in (a, z)):
        return {"why": "not_discharging"}
    if b["slept"]:
        return {"why": "slept"}
    if not _num(a.get("t")) or not _num(z.get("t")) or not 0 <= a["t"] < z["t"]:
        return {"why": "no_time"}
    secs, r, whole = z["t"] - a["t"], _part(b, "readings"), rec["min"] * 60 if _num(rec.get("min")) else 0
    if secs < MIN_S:
        return {"why": "short"}
    if not COVER * whole <= secs <= whole + 60:
        return {"why": "not_the_whole_session"}  # its target and its other watts are of another stretch of time (its minutes are rounded)
    # by what it had at each end
    bad, drop = energy({**a, "from": b.get("from")}) or energy({**z, "from": b.get("from")}), None
    if bad == "invalid_energy":
        return {"why": bad}
    if not bad:
        if abs(z["full_wh"] - a["full_wh"]) > FULL_MOVES * a["full_wh"]:
            return {"why": "capacity_changed"}
        if z["now_wh"] > a["now_wh"]:
            return {"why": "charged"}  # it had more at the end: something charged it, whatever its state said
        drop = a["now_wh"] - z["now_wh"]
    # by its own draw, read all along
    mean = None
    if r.get("w") is not None:
        if not _num(r["w"]) or r["w"] <= 0:
            return {"why": "invalid_draw"}
        if _num(r.get("n")) and r["n"] >= MIN_READINGS and _num(r.get("secs")) and COVER * secs <= r["secs"] <= secs * 1.05:
            mean = r["w"]
    if drop is not None and mean is not None:
        # (looked at before a small drop is let go: a battery that doesn't move says something too; there, its rounding is allowed for)
        drew = mean * secs / 3600
        if abs(drop - drew) > (AGREE * max(drop, drew) if drop >= MIN_WH else max(MIN_WH, AGREE * drew)):
            return {"why": "readings_disagree"}
    drop = drop if drop is not None and drop >= MIN_WH else None
    if drop is None and mean is None:
        return {"why": bad or "too_little"}
    by_drop = drop * 3600 / secs if drop is not None else None
    w = by_drop if by_drop is not None else mean
    if w < MIN_W:
        return {"why": "too_little"}
    if _num(rec.get("w")) and (rec.get("apu_n") or 0) >= evidence.MIN_APU_SAMPLES and w < rec["w"] * (1 - APU_SLACK):
        return {"why": "below_the_apu"}  # the APU's watts say it can't be right; they never say how much it is
    return {"w": round(w, 2), "wh": round(w * secs / 3600, 2), "hours": round(secs / 3600, 2), "by": "both" if by_drop is not None and mean is not None else "energy" if by_drop is not None else "readings"}


def played(rec: dict) -> tuple:
    """(how it was played, all that matters to the drain; why it can't be told). As evidence.same_config, with the resolution and the graphics
    known, one limit from start to end (gains.power_fixed), the place the player said, and the screen's light and refresh held still."""
    if not _sound(rec):
        return None, "damaged"
    if evidence.perf_block(rec):
        return None, "changed_while_played"
    if not gains.power_fixed(rec):
        return None, "limit_not_fixed"
    cfg = evidence.same_config(rec)
    if cfg is None or (rec.get("trial") or {}).get("id"):
        return None, "context_unknown" if cfg is None else "controlled_trial"
    if not evidence.certain(cfg):
        return None, "resolution_unknown"
    if cfg[evidence.WATTS + 1] != "confirmed":
        return None, "graphics_unknown"
    scene = (rec.get("trial") or {}).get("scene")
    if not isinstance(scene, str) or not scene.strip() or (rec.get("trial") or {}).get("confirmed") is False:
        return None, "scene_unknown"
    b = _part(rec, "battery")
    light, hz = _range(b.get("brightness"), 0, 1), _range(b.get("hz"), 1, 1000)
    if light is None:
        return None, "brightness_unknown"
    if hz is None:
        return None, "refresh_unknown"
    if light[1] - light[0] > SAME_LIGHT + 1e-9:
        return None, "brightness_changed"
    if hz[0] != hz[1]:
        return None, "refresh_changed"
    return {"config": cfg, "scene": scene, "hz": hz[0], "light": light}, None


# what may be another between two sides, one at a time → where same_config says it
MAY_DIFFER = {None: (), "limit": (evidence.WATTS,), "graphics": (evidence.WATTS + 2,)}


def _differs(a: dict, b: dict, free: tuple) -> list:
    out = [n for n, (x, y) in enumerate(zip(a["config"], b["config"])) if x != y and n not in free]
    return ["config"] * bool(out or len(a["config"]) != len(b["config"])) + [k for k in ("scene", "hz") if a[k] != b[k]]


def _side(rows: list) -> dict:
    ws = sorted(d["w"] for _, d, _ in rows)
    mid = (ws[len(ws) // 2] + ws[(len(ws) - 1) // 2]) / 2
    apu = [r["w"] for r, _, _ in rows if _num(r.get("w")) and (r.get("apu_n") or 0) >= evidence.MIN_APU_SAMPLES]
    return {"w": round(mid, 2), "from": ws[0], "to": ws[-1], "sessions": len(ws), "held": all(performance.verdict(r)["state"] == "met" for r, _, _ in rows),
            # next to it, and never in its place
            "apu_w": round(sum(apu) / len(apu), 1) if len(apu) == len(rows) else None, "limit": sorted({p["config"][evidence.WATTS] for _, _, p in rows})}


def _tells(rec: dict) -> dict:
    """What a record says of its battery, part by part: nothing of what it doesn't have. A copy without them, or without any, keeps quiet."""
    b = rec.get("battery")
    if not isinstance(b, dict):
        return {} if b is None else {"battery": "damaged"}
    out = {"battery": "whole"}
    for k, v in b.items():
        out.update({f"{k}.{n}": x for n, x in v.items()} if isinstance(v, dict) else {k: v})
    return {k: [float(x) if _num(x) else repr(x) for x in (v if isinstance(v, (list, tuple)) else [v])] for k, v in out.items() if v is not None}


def _two_stories(recs: list) -> bool:
    """One session, told by several records that don't agree on its battery, its light, its refresh or whether it slept. identity.py looks at all
    the rest, and knows nothing of these."""
    said: dict = {}
    return any(said.setdefault(k, v) != v for r in recs for k, v in _tells(r).items())


def usable(rows: list, mark: str | None = None) -> tuple:
    """([(session, its drain, how it was played)], each session once; {why: how many were left out}). Of one saved several times, all of them
    have to agree, whichever comes first; and it's the one that says more of its battery that's looked at, as it is. mark: this installation's: on a console nobody knows only its own
    sessions are of this battery (identity.foreign), and the rest are left out once they've been grouped and agree."""
    out, left = [], {}
    if (bad := sum(not _sound(r) for r in rows)):
        left["damaged"], rows = bad, [r for r in rows if _sound(r)]
    for s in identity.sessions(rows):
        why = s["why"] or ("battery_conflict" if _two_stories([rows[n] for n in s["rows"]]) else None)
        best = None if why else max(s["rows"], key=lambda n: (rows[n].get("ctx0") is not None, len(_tells(rows[n])), n == s["best"], len(identity._says(rows[n])), identity._text_of(rows[n])))
        why = why or ("another_install" if identity.foreign(rows[best], mark) else None)
        r = None if why else rows[best]
        d = drained(r) if r is not None else {"why": why}
        p, why = played(r) if r is not None and "w" in d else (None, d.get("why"))
        if why:
            left[why] = left.get(why, 0) + 1
        else:
            out.append((best, r, d, p))
    return [x[1:] for x in sorted(out, key=lambda x: x[0])], left


def compare(a: list, b: list, differs: str | None = None, mark: str | None = None) -> dict:
    """The drain of two sides, each its sessions, oldest first. differs: the one thing that's another between them ("limit" or "graphics"); all
    the rest has to be the same, in every session of both.
    → {"state": "less" | "more" (b drains less or more than a), "same" (nothing to tell from the noise), "unclear" (their sessions overlap),
    "need_more", "incomparable"; "why"; "a", "b": {"w": the middle one, "from", "to", "sessions", "held": all of them met their target, "apu_w",
    "limit"}; "delta_w", "noise"; "left_out": {why: how many}}. Draining less by not holding the target is told ("held"), and it's no saving."""
    if differs not in MAY_DIFFER:
        raise ValueError(differs)
    out = {"state": "incomparable", "why": None, "a": None, "b": None, "delta_w": None, "noise": None, "left_out": {}}
    a, b, bad = [r for r in a if _sound(r)], [r for r in b if _sound(r)], sum(not _sound(r) for r in (*a, *b))
    if any({n >= len(a) for n in s["rows"]} == {True, False} for s in identity.sessions([*a, *b])):
        return {**out, "why": "session_on_both_sides"}
    (xa, la), (xb, lb) = usable(a, mark), usable(b, mark)
    out["left_out"] = {k: la.get(k, 0) + lb.get(k, 0) for k in {*la, *lb}} | ({"damaged": bad} if bad else {})
    if len(xa) < NEED or len(xb) < NEED:
        return {**out, "state": "need_more", "why": "two_of_each", **({"a": _side(xa)} if xa else {}), **({"b": _side(xb)} if xb else {})}
    every = [p for _, _, p in (*xa, *xb)]
    if any(_differs(x, y, ()) for s in (xa, xb) for (_, _, x), (_, _, y) in zip(s, s[1:])):
        return {**out, "why": "side_mixed"}
    if (odd := _differs(xa[0][2], xb[0][2], MAY_DIFFER[differs])):
        return {**out, "why": "differs:" + ",".join(odd)}
    if differs and not _differs(xa[0][2], xb[0][2], ()):
        return {**out, "why": "nothing_differs"}
    if max(p["light"][1] for p in every) - min(p["light"][0] for p in every) > SAME_LIGHT + 1e-9:
        return {**out, "why": "differs:brightness"}
    sa, sb = _side(xa), _side(xb)
    least = max(FLOOR_W, FLOOR * max(sa["w"], sb["w"]))  # (whichever comes first)
    delta, noise = sb["w"] - sa["w"], max(least, sa["to"] - sa["from"], sb["to"] - sb["from"])
    out.update(a=sa, b=sb, delta_w=round(delta, 2), noise=round(noise, 2))
    if abs(delta) <= noise + 1e-9:
        return {**out, "state": "same" if noise <= least else "unclear", "why": "noise"}
    return {**out, "state": "less" if delta < 0 else "more", "why": "measured"}


def lasts(rows: list, now: dict, battery: dict, mark: str | None = None) -> dict:
    """How long it would last, played as now. rows: the game's sessions. now: one played as it'd be now, or how (played()'s). battery:
    sensors.battery(), as it's at the moment, with "from" as in a session's.
    → {"estimated": True, always, "why", "drain": {"w", "from", "to", "sessions"} | None, "left": {"hours", "from", "to", "wh"} | None: with what
    there is now, and only while it's discharging, "full": the same, with what it holds when full, "left_out"}. From the whole console's
    drain, measured in two sessions at least played the same way. Never from the APU's watts, the limit nor the factory's capacity."""
    out = {"estimated": True, "why": None, "drain": None, "left": None, "full": None, "left_out": {}}
    if isinstance(now, dict) and {"config", "scene", "hz", "light"} <= set(now):
        how, why = (now, None) if isinstance(now["config"], list) and _range(now["light"], 0, 1) else (None, "damaged")
    else:
        how, why = played(now)
        if how:  # the session it's played in now may be among them too, told in another way
            all_ = [*(r for r in rows if _sound(r)), now]
            me = next(s for s in identity.sessions(all_) if len(all_) - 1 in s["rows"])
            # (a doubt about which session it is is no matter here, unless they say it was played in other ways)
            other = me["why"] == "identity_in_doubt" and any(h and _differs(h, how, ()) for h in (played(all_[n])[0] for n in me["rows"]))
            why = "identity_conflict" if other or me["why"] == "identity_conflict" else "battery_conflict" if _two_stories([all_[n] for n in me["rows"]]) else "another_install" if identity.foreign(now, mark) else None
            how = None if why else how
    if how is None:
        return {**out, "why": why}
    xs, out["left_out"] = usable(rows, mark)
    like = [x for x in xs if not _differs(x[2], how, ())]
    near = [x for x in like if max(x[2]["light"][1], how["light"][1]) - min(x[2]["light"][0], how["light"][0]) <= SAME_LIGHT + 1e-9]
    if len(xs) > len(near):
        out["left_out"] = {**out["left_out"], "another_context": len(xs) - len(near)}
    if len(near) < NEED:
        return {**out, "why": "need_more"}
    lights = [x[2]["light"] for x in near]
    if max(x[1] for x in lights) - min(x[0] for x in lights) > SAME_LIGHT + 1e-9:
        return {**out, "why": "differs:brightness"}  # each is near to now's, and not to another: as in compare
    side = _side(near)
    if side["to"] - side["from"] > max(FLOOR_W, AGREE * side["w"]):
        return {**out, "why": "they_disagree"}
    out["drain"] = {k: side[k] for k in ("w", "from", "to", "sessions")}
    battery = battery if isinstance(battery, dict) else {}
    if (bad := energy(battery)):
        return {**out, "why": bad}

    def hours(wh) -> dict:
        return {"hours": round(wh / side["w"], 1), "from": round(wh / side["to"], 1), "to": round(wh / side["from"], 1), "wh": round(wh, 1)}
    out["full"] = hours(battery["full_wh"])
    if battery.get("status") == "Discharging":
        out["left"] = hours(battery["now_wh"])
    else:
        out["why"] = "not_discharging"
    return out
