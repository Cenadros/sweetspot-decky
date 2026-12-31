"""A diagnosis that can be handed to somebody (plan block 08), worked out and nothing else. Pure: it reads and writes
nothing. main.py's diagnosis_preview shows it when the player asks for it; from there they can copy it (src/diagnosis.ts), and it isn't sent anywhere.

It's made of counts and middle values, under names and codes written here, one by one. Whatever comes in, what goes out is only that: no
free text, path, name, identifier, argument, place nor history. What isn't on the lists isn't copied, not even to say what it was: it's
counted as left out."""
import json
import re

from . import capabilities, device, evidence, identity, performance

SCHEMA, V = "sweetspot.diagnostics", 2
MAX_BYTES = 16 * 1024
MAX_ROWS = 1000   # games, and sessions (the last ones), it looks at
MAX_COUNT = 9999  # "that many, or more"
ENOUGH = 5        # sessions, for a middle value: with fewer, it'd be one session's

DEVICES = (*sorted(device.KNOWN), "generic")
# why something can't be done with a game (docs/CAPABILITIES.md)
CAP_REASONS = ("no_file_yet", "file_missing", "binary", "not_found", "cloud", "template", "ambiguous", "unknown_scale", "profile_unchecked", "write_failed", "manual", "no_backend",
               "shortcut", "panel_owns", "panel_no_answer", "player_owns", "has_limit", "in_profile", "no_sensor", "plugged_in", "no_session_yet")
# why a session proves nothing of its FPS or its watts (evidence.fps_ok, power_ok); what changed while it was played goes by its own list
SESSION_REASONS = ("mixed", "short", "few_samples", "no_fps", "no_target", "fg_on", "fg_ambiguous", "no_watts", "coverage", "charger_unknown", "fps_limit_pending", "limit_pending",
                   "auto_tdp", "auto_unknown", "limit_unknown", "player_changed", "graphics_unknown", "changed", "same_name_two_stories", "in_doubt")
CHANGES = (*evidence.SAME_KEYS, "unknown")
# what decided a verdict (performance.judge)
VERDICT_REASONS = ("median", "readings", "lows", "one_dip", "fps_limit", "lows_unknown", "few_readings", "short_span", "sources_disagree", "no_target", "mixed", "changed",
                   "fg_on", "fg_ambiguous")
# all that's looked at of a session, and of how it was played: the rest isn't even read
FIELDS = ("id", "sid", *identity.SAID, "gpu", "bat", "v0")
PLAYED = (*evidence.SAME_KEYS, "fg")
LEFT = ("unknown_codes", "damaged", "too_many", "out_of_range", "unsure_owner")  # what isn't told, and why
# each figure: the least and the most it can be, and how finely it's told
METRICS = {"fps_of_target_pct": (0, 1000, 1), "low_of_target_pct": (0, 1000, 1), "apu_w": (0, 200, 0.5), "temp_c": (0, 150, 1), "gpu_pct": (0, 100, 1), "battery_pct_h": (0, 600, 1), "minutes": (0, 1440, 1)}
PERCENTILES = {"p25": 0.25, "p50": 0.5, "p75": 0.75}


def _num(v) -> bool:
    return performance._num(v) and abs(v) < 1e9


class _Tally:
    """Counts under known names. One that isn't known is only one more left out."""

    def __init__(self, allowed: tuple, out: dict):
        self.n, self.out = dict.fromkeys(allowed, 0), out

    def add(self, code):
        if isinstance(code, str) and code in self.n:
            self.n[code] += 1  # (never more than the rows it looks at)
        elif code is not None:
            _left(self.out, "unknown_codes")


def _left(out: dict, k: str):
    out[k] = min(MAX_COUNT, out[k] + 1)


def _dict(v, left: dict | None = None) -> dict:
    """What should be a dict. Something else there is one damaged."""
    if left is not None and v is not None and not isinstance(v, dict):
        _left(left, "damaged")
    return v if isinstance(v, dict) else {}


def _rows(v, left: dict) -> list:
    """The last ones of a list, those that are what they should be."""
    if not isinstance(v, (list, tuple)):
        if v is not None:
            _left(left, "damaged")
        return []
    for _ in range(min(MAX_COUNT, max(0, len(v) - MAX_ROWS))):
        _left(left, "too_many")
    out = []
    for r in v[-MAX_ROWS:]:
        if isinstance(r, dict):
            out.append(r)
        else:
            _left(left, "damaged")
    return out


def _spread(name: str, values: list) -> dict:
    """How many there are and, if they're enough, their middle and quarters, coarsely."""
    xs, (_, _, grain) = sorted(values), METRICS[name]
    out = {"n": len(xs), **dict.fromkeys(PERCENTILES)}
    if len(xs) >= ENOUGH:
        for k, p in PERCENTILES.items():
            v = round(xs[round(p * (len(xs) - 1))] / grain) * grain
            out[k] = int(v) if float(v).is_integer() else v
    return out


def _short(r: dict) -> dict:
    """A session with only what's looked at."""
    out = {k: r[k] for k in FIELDS if k in r}
    for c in ("ctx0", "ctx1"):
        if isinstance(out.get(c), dict):
            out[c] = {k: out[c][k] for k in PLAYED if k in out[c]}
    return out


def _figures(r: dict) -> dict:
    """A session's own figures, that only come out together with others'. The FPS only if the game drew them, at one target and for long
    enough (evidence.fps_ok): if not, "no_proof" says why."""
    target, mins = r.get("target"), r.get("min")
    drawn = evidence.fps_ok(r)[0]
    share = lambda v: 100 * v / target if drawn and _num(v) and _num(target) and target > 0 else None  # noqa: E731
    return {"fps_of_target_pct": share(r.get("fps")), "low_of_target_pct": share(evidence.lows(r)), "apu_w": r.get("w") if _num(r.get("apu_n")) and r["apu_n"] >= evidence.MIN_APU_SAMPLES else None,
            "temp_c": r.get("temp"), "gpu_pct": r.get("gpu"), "battery_pct_h": r["bat"] * 60 / mins if _num(r.get("bat")) and _num(mins) and mins >= evidence.MIN_MIN else None, "minutes": mins}


def _read(r: dict) -> tuple:
    """(its verdict, why it proves nothing of its FPS or its watts). Raises if it's damaged where it's looked at."""
    v = performance.verdict(r)
    ok, why, _ = evidence.power_ok(r)
    identity.sessions([r]), identity._text_of(r)
    return v, None if ok else why


def build(facts) -> dict:
    """The diagnosis, from what's given → a document that valid() takes, always. facts: {"plugin": "1.2.3", "device": device.detect()["id"],
    "games": [{"state": capabilities.evaluate(), "caps": {"graphics" | "power" | "fps_limit": capabilities.cap(), "measure":
    capabilities.measures()}}], as main.py has them, "sessions": [as main.py notes them, oldest first],
    "unsure_owner": how many games and sessions weren't given, for not knowing whose they are,
    "more_games": how many weren't, for being too many}. Whatever else comes with them isn't looked at."""
    left = dict.fromkeys(LEFT, 0)
    facts = _dict(facts, left)
    for given, k in (("unsure_owner", "unsure_owner"), ("more_games", "too_many")):
        n = facts.get(given)
        if type(n) is int and n >= 0:
            left[k] = min(MAX_COUNT, n)
        elif n is not None:
            _left(left, "damaged")
    plugin, dev = facts.get("plugin"), facts.get("device")
    version = [int(x) for x in plugin.split(".")] if isinstance(plugin, str) and re.fullmatch(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}", plugin) else None
    known = isinstance(dev, str) and dev in DEVICES
    for there, ok in ((plugin, version), (dev, known)):
        if there is not None and not ok:
            _left(left, "unknown_codes")

    games, states = _rows(facts.get("games"), left), _Tally(capabilities.STATES, left)
    parts = (*capabilities.COMPONENTS, *capabilities.METRICS)
    can = {k: (_Tally(capabilities.STATUSES, left), _Tally(CAP_REASONS, left)) for k in parts}
    for g in games:
        states.add(_dict(g.get("state"), left).get("code"))
        caps = _dict(g.get("caps"), left)
        seen = _dict(caps.get("measure"), left)
        for k in parts:
            c = _dict((caps if k in capabilities.COMPONENTS else seen).get(k), left)
            can[k][0].add(c.get("status"))
            can[k][1].add(c.get("reason"))

    sound, read = [], []
    for r in _rows(facts.get("sessions"), left):
        try:
            r = _short(r)
            read.append(_read(r))
            sound.append(r)
        except (TypeError, ValueError, KeyError, AttributeError, OverflowError, IndexError, RecursionError):
            _left(left, "damaged")
    verdicts, why, whys, changed = _Tally(performance.STATES, left), _Tally(VERDICT_REASONS, left), _Tally(SESSION_REASONS, left), _Tally(CHANGES, left)
    values: dict = {k: [] for k in METRICS}
    once = identity.sessions(sound)  # each once, however many times it was saved
    for s in once:
        if s["best"] is None:
            whys.add("same_name_two_stories" if s["why"] == "identity_conflict" else "in_doubt")
            continue
        (v, reason), r = read[s["best"]], sound[s["best"]]
        verdicts.add(v.get("state"))
        for x in _codes(v.get("reasons")):
            why.add(x)
        if isinstance(reason, str):
            whys.add(reason.partition(":")[0])
            for x in filter(None, reason.partition(":")[2].split(",")):
                changed.add(x)
        for k, x in _figures(r).items():
            if x is None:
                continue
            if _num(x) and METRICS[k][0] <= x <= METRICS[k][1]:
                values[k].append(x)
            else:
                _left(left, "out_of_range")
    return {"schema": SCHEMA, "v": V, "plugin": version, "device": dev if known else None,
            "games": {"total": len(games), "states": states.n, "can": {k: {"status": a.n, "reason": b.n} for k, (a, b) in can.items()}},
            "sessions": {"total": len(once), "verdicts": verdicts.n, "verdict_reasons": why.n, "no_proof": whys.n, "changed": changed.n},
            "metrics": {k: _spread(k, xs) for k, xs in values.items()}, "left_out": left}


def _codes(v) -> list:
    """Each one once, and no more than there can be."""
    return list(dict.fromkeys(x.partition(":")[0] for x in v[:100] if isinstance(x, str))) if isinstance(v, (list, tuple)) else []


def _counts(d, names) -> bool:
    return isinstance(d, dict) and set(d) == set(names) and all(type(n) is int and 0 <= n <= MAX_COUNT for n in d.values())


def valid(d) -> bool:
    """Exactly this schema: each key and each code is one of ours, and all the rest are numbers within their bounds. It's asked again before
    any of it is written down, whoever made it."""
    if not isinstance(d, dict) or set(d) != {"schema", "v", "plugin", "device", "games", "sessions", "metrics", "left_out"}:
        return False
    p, g, s, m = d["plugin"], d["games"], d["sessions"], d["metrics"]
    return d["schema"] == SCHEMA and type(d["v"]) is int and d["v"] == V and (d["device"] is None or isinstance(d["device"], str) and d["device"] in DEVICES) \
        and (p is None or isinstance(p, list) and len(p) == 3 and all(type(x) is int and 0 <= x <= 999 for x in p)) \
        and isinstance(g, dict) and set(g) == {"total", "states", "can"} and _counts({"total": g["total"]}, ("total",)) and _counts(g["states"], capabilities.STATES) \
        and isinstance(g["can"], dict) and set(g["can"]) == {*capabilities.COMPONENTS, *capabilities.METRICS} \
        and all(isinstance(c, dict) and set(c) == {"status", "reason"} and _counts(c["status"], capabilities.STATUSES) and _counts(c["reason"], CAP_REASONS) for c in g["can"].values()) \
        and isinstance(s, dict) and set(s) == {"total", "verdicts", "verdict_reasons", "no_proof", "changed"} and _counts({"total": s["total"]}, ("total",)) and _counts(s["verdicts"], performance.STATES) \
        and _counts(s["verdict_reasons"], VERDICT_REASONS) and _counts(s["no_proof"], SESSION_REASONS) and _counts(s["changed"], CHANGES) \
        and isinstance(m, dict) and set(m) == set(METRICS) and all(_told(k, x) for k, x in m.items()) \
        and _counts(d["left_out"], LEFT)


def _told(name: str, x) -> bool:
    """A figure as _spread gives it: with too few sessions there's only how many."""
    lo, hi, grain = METRICS[name]
    if not isinstance(x, dict) or set(x) != {"n", *PERCENTILES} or type(x["n"]) is not int or not 0 <= x["n"] <= MAX_COUNT:
        return False
    ps = [x[k] for k in PERCENTILES]
    if x["n"] < ENOUGH:
        return ps == [None] * len(ps)
    return all(_num(v) and lo <= v <= hi and float(v / grain).is_integer() for v in ps) and ps == sorted(ps)


def text(d) -> str | None:
    """The document as it'd be handed over: plain ASCII JSON, always written the same. None: it isn't one of ours, or it's too big."""
    if not valid(d):
        return None
    out = json.dumps(d, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    return out if len(out) <= MAX_BYTES else None
