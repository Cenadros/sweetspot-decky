"""What each graphics setting is worth in a game (plan block 06, docs/design/b06). Pure: sessions and settings in, one thing to try or
one conclusion out. Nothing calls it yet, and it writes nothing.

One effective change at a time, against a reference, with everything else fixed: the power limit, the FPS limit, the screen, the
charger, the game's version. The keys an engine keeps together move together. Two sessions of each side that agree; if they don't, a
third; if it doesn't settle it, nobody knows. What's bigger than the noise of playing the same thing twice is a change, and only that.

Watts here are the processor's (APU). The battery's drain is another measurement and never goes with them."""
import hashlib
import json
import sys

from . import candidates, evidence, identity, optimal, performance

# Hypotheses, to be looked at with real sessions (block 09): under these, two sessions of the same thing may differ
FLOOR = {"fps": 0.03, "low": 0.05, "w": 0.03}
FLOOR_W, FLOOR_TEMP = 0.3, 2.0  # watts, °C
TRIES = 2  # an experiment that isn't clear, before it's left
NEED, MOST = 2, 3  # sessions of each side; and with the one asked for when they don't agree
IMAGE_FOR = 0.05  # Balanced: at least one more step of image is worth up to this share more than the most efficient one's watts: all in
# all, and not for each step
NEVER_UP = {"raytracing", "camera", "vsync", "textures"}
VERSION = 11  # where context() says it; Steam's build is also the first
DEVICE = 8    # and the console
MEASURES = ("fps", "low", "w", "temp")


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x


def _finite(x) -> bool:
    return _num(x) and abs(x) <= sys.float_info.max


def _goal(g):
    return optimal.GOAL_OF_PRESET.get(g, g)  # (a priority may go by the name it had)


def context(rec: dict) -> list | None:
    """All a session was played with but its graphics (evidence.same_config). None: part of it isn't known, or its frames aren't all
    drawn by the game: it's compared with nothing."""
    cfg = evidence.same_config(rec)
    if cfg is None:
        return None
    return [cfg[0], _goal(cfg[1]), *cfg[2:8], *cfg[10:]]  # (without the graphics' fingerprint nor the trial's id)


def key_of(ctx: list | None, mark: str | None = None) -> str | None:
    """A context's name in the notes, without the game's version: what's known of another version waits to be seen again. mark: this installation's. On a
    console nobody knows each installation has its own names (identity.signed): what another one found is there, untouched, and isn't found. None: with no
    mark nobody can tell whose it'd be."""
    if ctx is None:
        return None
    k = hashlib.sha256(json.dumps([*ctx[1:VERSION], *ctx[VERSION + 1:]]).encode()).hexdigest()[:16]
    if len(ctx) <= DEVICE or ctx[DEVICE] != identity.UNKNOWN:
        return k
    return f"{k}-{identity.signed(mark, 'notes', k)}" if identity.is_mark(mark) else None


def build_of(ctx: list | None):
    """The version it was played at: Steam's build, or a shortcut's program."""
    return None if ctx is None else ctx[VERSION]


def fingerprint(values: dict) -> str:
    return hashlib.sha256(json.dumps(sorted((k, optimal._norm(v)) for k, v in values.items())).encode()).hexdigest()[:16]


def _median(xs: list) -> float:
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def _figure(rec: dict, m: str):
    """A session's own figure for a measure, or None: watts only if it's evidence for energy, lows only if they were comparable."""
    if m == "w":
        return rec.get("w") if evidence.power_ok(rec)[0] and _num(rec.get("w")) else None
    if m == "temp":
        return rec.get("temp") if _num(rec.get("temp")) else None
    p = performance.verdict(rec)
    v = p.get(m) if _num(p.get(m)) else rec.get(m) if m == "fps" else None
    return v if _num(v) else None


def figures(side: list, m: str) -> list | None:
    """A side's figures for a measure, or None: not measured in one of them says nothing, and it isn't zero. The lows go by the sessions that have them, two at
    least: one whose lows can't be compared doesn't hide what the others say."""
    xs = [_figure(r, m) for r in side]
    if m == "low":
        xs = [x for x in xs if x is not None]
        return xs if len(xs) >= NEED else None
    return None if None in xs else xs


def _capped(recs: list) -> bool:
    """All of them ran at their FPS limit: more room wouldn't show in the FPS. (One that fell under it does say something.)"""
    caps = [((r.get("ctx0") or {}).get("fps_limit") or {}).get("value") for r in recs]
    return all(_num(c) and c > 0 and _num(_figure(r, "fps")) and performance.at_least(_figure(r, "fps"), performance.MEDIAN_PCT, c) for r, c in zip(recs, caps))


def noise(m: str, *sides: list) -> float | None:
    """How far apart two sessions of the very same thing were (the most seen on either side), and never under the floor."""
    sides = [[x for x in s if _num(x)] for s in sides]
    if not all(sides):
        return None
    floor = FLOOR_TEMP if m == "temp" else max(FLOOR[m] * _median(sides[0]), FLOOR_W if m == "w" else 0)
    return max(floor, *(max(s) - min(s) for s in sides))


def _way(d: float, n: float) -> int:
    return 0 if abs(d) <= n + 1e-9 else 1 if d > 0 else -1


HOLDS = {"below": 0, "unstable": 1, "reached": 2, "met": 3}


def print_of(rec: dict):
    """The graphics a session was played with (its context's fingerprint of them)."""
    return ((rec.get("ctx0") or {}).get("gfx") or {}).get("print")


def power_fixed(rec: dict) -> bool:
    """One power limit from start to end, and known at both: an experiment holds it still. An Auto-TDP, one that waits, one the player
    moved meanwhile or one nobody could read may be measured, and proves nothing of what the graphics did."""
    ends = [(rec.get(k) or {}).get("power") or {} for k in ("ctx0", "ctx1")]
    if rec.get("power_user") or {"watts", "steam_watts", "panel"} & set(rec.get("varied") or []):
        return False
    return all(_num(p.get("limit")) and p["limit"] > 0 and not p.get("pending") and not p.get("auto") and not (p.get("source") == "panel" and p.get("auto") is None)
               for p in ends) and ends[0]["limit"] == ends[1]["limit"]


def id_of(rec: dict) -> str:
    """The name a session is noted with: its own, or when it ended and on which console; which records are one session, identity.py says."""
    i = rec.get("id") if isinstance(rec.get("id"), dict) else {}
    own = i.get("sid") or rec.get("sid")
    return str(own) if own not in (None, "") else f"{rec['at']} on {((rec.get('ctx0') or {}).get('where') or {}).get('device')}" if rec.get("at") else min(identity.names(rec))


def unstable(rec: dict) -> str | None:
    """Why a session wasn't played with one same thing from start to end, from what was noted as it was played and not from its verdict,
    that may have been worked out later or saved without it: evidence.perf_block (what changed, or frames the game didn't draw), or what
    it says of itself isn't what it was played with."""
    why = evidence.perf_block(rec)
    if why:
        return why
    c = rec.get("ctx0") or {}
    p = rec.get("perf") if isinstance(rec.get("perf"), dict) else {}
    if any(x is not None and x != c.get("target") for x in (rec.get("target"), p.get("target"))) or rec.get("goal") is not None and _goal(rec["goal"]) != _goal(c.get("goal")):
        return "changed:target"
    return None


def _once(ref: list, cand: list) -> tuple:
    """(why they can't be told to be different sessions: one's on both sides, or one name says two things; [ref, cand] with each session
    once, by the record that says more; why some are left out: a session in doubt proves nothing, by none of its parts)."""
    out, doubt = ([], []), [None, None]
    for s in identity.sessions([*ref, *cand]):
        sides = {n >= len(ref) for n in s["rows"]}
        if len(sides) > 1:
            return "session_on_both_sides", out, doubt
        if s["why"] == "identity_conflict":
            return s["why"], out, doubt
        side = int(sides.pop())
        if s["why"]:
            doubt[side] = s["why"]
        else:
            out[side].append(s["best"])
    every = [*ref, *cand]
    return None, tuple([every[n] for n in sorted(side)] for side in out), doubt


def _usable(side: list, why: str | None = None) -> tuple:
    """(the sessions that may be compared; why the others may not). Each comes once: the one that says more is the one that's judged, and
    if it won't do, another copy that keeps quiet about it won't either."""
    out = []
    for r in side:
        w = "context_unknown" if context(r) is None else "not_the_same_throughout" if unstable(r) else "power_not_fixed" if not power_fixed(r) \
            else "no_verdict" if performance.verdict(r)["state"] == "unknown" else None
        why = why or w
        if not w:
            out.append(r)
    return out, why


def less(a, b) -> bool:
    """b holds the target less than a, for sure (HOLDS). At the target with nobody knowing how smoothly ("reached") may be as good as "met" or as bad as
    "unstable": it's no less than the one, nor the other than it."""
    return b < a and (b == HOLDS["below"] or HOLDS["reached"] not in (a, b))


def _less(a, b) -> str:
    """Why a side holds its target less than the other: it was seen, or its smoothness couldn't be."""
    return "target_lost" if less(a, b) else "smoothness_unknown"


def _apart(side: list, mid: float, n: float) -> bool:
    """The sessions of one side don't say the same of the other's middle: one's a change and another isn't, or it's the other way."""
    return len({_way(x - mid, n) for x in side}) > 1


def compare(ref: list, cand: list, prints: tuple | None = None) -> dict:
    """A candidate's sessions against the reference's, oldest first: different sessions, each played from start to end with one same
    thing; each side with one set of graphics, and not the same.
    prints: the two they should be, when they're known.
    → {"state": "need_more" ("reference", "candidate": how many of each), "incomparable", "better", "worse", "same" or "unclear";
    "why"; "left_out": sessions that say nothing, or said it already; "ids": the ones it's concluded from; "confidence": "strong" (all in one same scene, told by the player, and its resolution
    known) | "weak"; "held": how each side held its target, at least (HOLDS); "capped": the FPS say nothing, they ran at their limit; each measure: {"from", "to", "delta", "rel": its share of
    where it was, "noise", "way": 1 up, -1 down, 0 nothing to tell from noise}}.
    Better: more FPS, better lows, or fewer watts, nothing worse, and the target held as it was: if every session of the candidate holds
    it less than every one of the reference, whatever else it gives is no improvement ("target_lost"; or "smoothness_unknown", if nobody could see how smooth it was); if only some, it asks again. Worse: it loses FPS or lows, or takes more watts for nothing.
    By itself, holding it or not is no change when nothing moved more than the noise."""
    given = len(ref) + len(cand)
    why, (ref, cand), doubt = _once(ref, cand)
    if why:
        return {"state": "incomparable", "why": why, "left_out": given}
    (ref, no_a), (cand, no_b) = _usable(ref, doubt[0]), _usable(cand, doubt[1])
    left = {"left_out": given - len(ref) - len(cand)}
    if no_a and not ref or no_b and not cand:
        return {"state": "incomparable", "why": no_a if no_a and not ref else no_b, **left}
    every = [*ref, *cand]
    if len({json.dumps(context(r)) for r in every}) > 1:
        return {"state": "incomparable", "why": "context_differs", **left}
    a, b = ({print_of(r) for r in s} for s in (ref, cand))
    if len(a) > 1 or len(b) > 1:
        return {"state": "incomparable", "why": "graphics_mixed", **left}
    if a and a == b:
        return {"state": "incomparable", "why": "graphics_same", **left}
    if prints and (a and a != {prints[0]} or b and b != {prints[1]}):
        return {"state": "incomparable", "why": "graphics_other", **left}
    if len(ref) < NEED or len(cand) < NEED:
        return {"state": "need_more", "why": "two_of_each", "reference": max(0, NEED - len(ref)), "candidate": max(0, NEED - len(cand)), **left}
    ref, cand = ref[-MOST:], cand[-MOST:]
    scenes = {(r.get("trial") or {}).get("scene") for r in every}
    out = {"confidence": "strong" if len(scenes) == 1 and None not in scenes and evidence.certain(evidence.same_config(every[0])) else "weak",
           "capped": _capped(ref) and _capped(cand), "sessions": [len(ref), len(cand)], "ids": [[id_of(r) for r in s] for s in (ref, cand)], **left}
    level = [[HOLDS[performance.verdict(r)["state"]] for r in s] for s in (ref, cand)]
    out["held"] = [min(x) for x in level]  # what all of its sessions do: one that doesn't hold it is enough not to say it does
    lost = max(level[1]) < min(level[0])
    split = {}
    for m in MEASURES:
        a, b = figures(ref, m), figures(cand, m)
        if a is None or b is None:
            continue
        mid, to, n = _median(a), _median(b), noise(m, a, b)
        d = to - mid
        out[m] = {"from": round(mid, 1), "to": round(to, 1), "delta": round(d, 1), "rel": round(d / mid, 4) if mid else 0, "noise": round(n, 1), "way": _way(d, n)}
        if m != "temp":
            split[m] = [_apart(a, to, noise(m, [to])), _apart(b, mid, noise(m, a))]
    # the FPS and their lows first; the watts only have a say when those have none
    seen = [split[m] for m in ("fps", "low") if m in split]
    if not any(map(any, seen)) and not lost and "w" in split and not any(out[m]["way"] for m in ("fps", "low") if m in out):
        seen.append(split["w"])

    def again(apart, why):
        """Another session of each side that doesn't agree with itself; with no more to ask for, nobody knows."""
        ask = [int(x and len(s) < MOST) for x, s in zip(apart, (ref, cand))]
        return {**out, "state": "need_more" if any(ask) else "unclear", "why": why, **({"reference": ask[0], "candidate": ask[1]} if any(ask) else {})}

    def better(why, only_watts=False):
        """An improvement, unless the target is held less: then it isn't one, or it has to be seen again."""
        if lost:
            return {**out, "state": "unclear", "why": _less(min(level[0]), max(level[1]))}
        if min(level[1]) < (max if only_watts else min)(level[0]):
            return again([len(set(x)) > 1 for x in level], "target_doubtful")
        return {**out, "state": "better", "why": why}
    apart = [any(s[i] for s in seen) for i in (0, 1)]
    if any(apart):
        return again(apart, "they_disagree")
    ways = {m: out[m]["way"] for m in MEASURES if m in out}
    held = out["held"]
    down, up = ([m for m in ("fps", "low") if ways.get(m) == w] for w in (-1, 1))
    if down:
        return {**out, "state": "worse", "why": "holds_less" if less(*held) else down[0]}
    if up:
        return better("holds_more" if less(*held[::-1]) else up[0])
    if ways.get("w"):
        return better("w", only_watts=True) if ways["w"] == -1 else {**out, "state": "worse", "why": "w"}
    if out["capped"] and "w" not in out:
        return {**out, "state": "unclear", "why": "capped"}  # at the limit and with no watts: there's nothing left to see it by
    if not lost and min(level[1]) < min(level[0]):
        return again([len(set(x)) > 1 for x in level], "target_doubtful")  # one of them holds it less, with nothing else to see it by
    return {**out, "state": "same", "why": "noise"}


# ---------------------------------------------------------------- what's known, and what to try

def _step(dir: str, a, b) -> str:
    return f"{dir}:{optimal._norm(a)}>{optimal._norm(b)}"


def _held(res: dict) -> tuple:
    """How each side held its target (HOLDS), or (None, None): it can't be told."""
    held = res.get("held")
    return tuple(held) if isinstance(held, (list, tuple)) and len(held) == 2 and all(type(x) is int and x in HOLDS.values() for x in held) else (None, None)


def sure(res: dict | None) -> bool:
    """A result that may decide something: strong, said so by whoever compared. Weak, or with nothing said of it, it's only a hint."""
    return bool(res) and res.get("confidence") == "strong"


def _hint_of(here: dict, ctx: list, key: str, step: str) -> dict | None:
    """What a weak try seemed to say of this very step, in this version of the game."""
    hints = here.get("hints") or {}
    return ((hints.get("keys") or {}).get(key) or {}).get(step) if hints.get("build") == build_of(ctx) else None


def conclude(notes: dict, exp: dict, res: dict, ctx: list, mark: str | None = None) -> dict:
    """notes with an experiment's conclusion in its context: {context: {"build", "keys": {setting: {step: {...}}}, "seen": {config:
    state}}}. Each step of a setting, each way, has its own: one doesn't write over another. From another version of the game, what was
    known there is only kept as something to see again ("before"). A new dict.
    A weak one is told apart ("hints": {"build", "keys": {setting: {step: {...}}}}): it's no try, takes no set of values for seen, and
    changes nothing of what's known, of this version or another. A strong one of the same step takes its place."""
    out = json.loads(json.dumps(notes or {}))
    k = key_of(ctx, mark)
    if k is None or res["state"] not in ("better", "worse", "same", "unclear"):
        return out
    here, s = out.setdefault(k, {"build": build_of(ctx), "keys": {}, "seen": {}}), _step(exp["dir"], exp["from"], exp["to"])
    if not sure(res):
        if (here.get("hints") or {}).get("build") != build_of(ctx):
            here["hints"] = {"build": build_of(ctx), "keys": {}}
        here["hints"]["keys"].setdefault(exp["key"], {})[s] = {"state": res["state"], "why": res["why"], "confidence": "weak", "sessions": res.get("sessions"), "held": _held(res)[1]}
        return out
    if here["build"] != build_of(ctx):
        here = out[k] = {"build": build_of(ctx), "keys": {}, "seen": {}, "before": here["keys"], **({"hints": here["hints"]} if here.get("hints") else {})}
    if _hint_of(here, ctx, exp["key"], s):
        del here["hints"]["keys"][exp["key"]][s]
    here["seen"].setdefault(exp["reference"], "reference")
    if res["state"] != "unclear":
        here["seen"][exp["config"]] = res["state"]
    steps = here["keys"].setdefault(exp["key"], {})
    was, ids = steps.get(s) or {}, sorted(sum(res.get("ids") or [], []))
    # (the same sessions looked at again are the same try)
    steps[s] = {"tries": was.get("tries", 0) + (0 if ids and ids == was.get("ids") else 1), **({"ids": ids} if ids else {}),
        "state": res["state"], "why": res["why"], "confidence": res.get("confidence"), "sessions": res.get("sessions"), "held": _held(res)[1],
        **{m: {n: res[m][n] for n in ("delta", "rel", "way")} for m in MEASURES if m in res}}
    return out


def _unproved(step: str, x: dict) -> bool:
    """More image that got no worse, without its target held, or with nobody knowing."""
    return step.split(":")[0] == "up" and x["state"] in ("better", "same") and x.get("held") != HOLDS["met"]


def _worth(known: dict | None, step: str) -> tuple:
    """How soon to try a step, from what's known of its setting: one that gave something first, the most first; then what nobody has
    tried; then what wasn't clear, or a setting whose other steps gave nothing; and last (3), never, this very step if it gave nothing, or wasn't clear twice.
    More image that only lacked the target may be worth it with something else lowered: it goes behind, and isn't ruled out. What it gave
    then is no reason to raise it, nor any other of its steps, before the rest."""
    known = {s: x for s, x in (known or {}).items() if sure(x)}
    me, way = known.get(step), step.split(":")[0]
    if me and _unproved(step, me):
        return (2, 0)
    if me and (me["state"] in ("same", "worse") or me["state"] == "unclear" and me.get("tries", 1) >= TRIES):
        return (3, 0)
    said = [x for s, x in known.items() if s.split(":")[0] == way]
    held = [x for s, x in known.items() if s.split(":")[0] == way and not _unproved(s, x)]
    # (each as a share of where it was: watts and FPS aren't added up nor compared as they are)
    gains = [max((x.get(m) or {}).get("rel", 0) * w for m, w in (("fps", 1), ("low", 1), ("w", -1)) if ((x.get(m) or {}).get("way") or 0) * w > 0)
             for x in held if x["state"] == "better" and any(((x.get(m) or {}).get("way") or 0) * w > 0 for m, w in (("fps", 1), ("low", 1), ("w", -1)))]
    return (0, -max(gains)) if gains else (2, 0) if said else (1, 0)


def _may(r: dict, keys: list, values: dict, to, dir: str) -> bool:
    """Every key that would move, by its own name, scale and menu: one that can't, and none does. Not what brings frame generation, or
    comes with it now; upwards, nor textures or their memory, nor what's never raised, nor what's said to be at its most ("cap")."""
    if dir == "up" and (r["category"] in NEVER_UP or r.get("cap")):
        return False
    for k in keys:
        sc = (r.get("scales") or {}).get(k) or r.get("scale")
        texts = {optimal._norm(o): x for o, x in ((sc or {}).get("texts") or {}).items()}
        if candidates.held(k, to, values[k], sc, texts.get(optimal._norm(to)), texts.get(optimal._norm(values[k]))):
            return False
        if dir == "up" and optimal.category(k.rpartition("/")[2]) in NEVER_UP or not candidates.legal(to, values[k], sc):
            return False
    return True


def propose(rows: list, values: dict, notes: dict, ctx: list, dir: str = "down", fixed=(), limit=None, hidden=(), mark: str | None = None) -> dict | None:
    """The one change to try next → an experiment: {"key", "keys": [every key that moves with it], "from", "to", "dir", "steps",
    "category", "values": the whole candidate, "reference", "config", "limit", "hypothesis": "gave" | "gave_before" | "cost", "hint": what a weak try of
    this very step seemed to say, or None: only to be told, it doesn't change which one comes}, or None. "gave_before", in the version before, is told and nothing else: it doesn't change which one comes either.
    rows: [{"key", "category", "scale", "also": the keys its engine keeps with it, "scales": {key: its own, if it has one}, "cap": it's at
    its most}]. fixed: what the player set, hidden: what the game's menu doesn't show: never moved, by any of its keys. limit: the power
    limit, that stays. It never goes to a set of values already seen here (A → B → A), nor up in what nobody can answer for, nor
    moves a setting of no known kind, or said in two places that don't agree. mark: key_of's."""
    here = (notes or {}).get(key_of(ctx, mark)) or {}
    same = here.get("build") == build_of(ctx)
    known, before = (here.get("keys") or {}, here.get("before") or {}) if same else ({}, here.get("keys") or {})
    seen, ref, out = {*(here.get("seen") or {})} if same else set(), fingerprint(values), []
    for i, r in enumerate(sorted((r for r in rows if r["category"] in optimal.COST_ORDER), key=lambda r: optimal.COST_ORDER.index(r["category"]))):
        keys = [r["key"], *(r.get("also") or [])]
        if set(keys) & {*fixed, *hidden} or any(x not in values for x in keys) or len({optimal._norm(values[x]) for x in keys}) > 1:
            continue
        to = optimal.shift(r.get("scale"), values[r["key"]], -1 if dir == "down" else 1)
        if to is None or optimal._norm(to) == optimal._norm(values[r["key"]]) or not _may(r, keys, values, to, dir):
            continue
        new, step = {**values, **{x: to for x in keys}}, _step(dir, values[r["key"]], to)
        w, old = _worth(known.get(r["key"]), step), _worth(before.get(r["key"]), step)
        if dir == "up" and any(sure(x) and _unproved(s, x) for s, x in (known.get(r["key"]) or {}).items()):
            old = (1, 0)  # it fell short in this version: what it gave in another is no reason any more
        if fingerprint(new) in seen or w[0] == 3:
            continue
        out.append(((*w, -i if dir == "up" else i),
                    {"key": r["key"], "keys": keys, "from": values[r["key"]], "to": to, "dir": dir, "steps": 1, "category": r["category"], "values": new, "reference": ref,
                     "config": fingerprint(new), "limit": limit, "hypothesis": "gave" if w[0] == 0 else "gave_before" if old[0] == 0 else "cost", "hint": _hint_of(here, ctx, r["key"], step)}))
    return min(out, key=lambda x: x[0])[1] if out else None


def after(exp: dict, res: dict, reference: dict) -> dict:
    """What to say when an experiment ends: "keep" it, "back" to the reference (the last that's known to be good: it got worse, or gave
    nothing for what it costs to see), or "wait". More image is
    kept only if every session with it held the target, and smoothly, whatever else it gave: if not, "back", with what it did give
    ("measured"). Less image that gives FPS is kept though the target is still out of reach. Offered, never done by itself. A weak result decides neither: "wait", with what it seems
    to say ("hint"), to play it again."""
    if res["state"] in ("need_more", "incomparable"):
        return {"do": "wait", "values": exp["values"], "why": res["why"]}
    if not sure(res):
        return {"do": "wait", "values": exp["values"], "why": "weak", "hint": {"state": res["state"], "why": res["why"], "held": _held(res)[1]}}
    a, b = _held(res)
    if exp["dir"] == "up" and res["state"] in ("better", "same"):
        gave = {"measured": res["why"]} if res["state"] == "better" else {}  # (what it measured is told, and it isn't room to spend)
        if a is not None and less(a, b):
            return {"do": "back", "values": reference, "why": "target_lost", **gave}  # it held its target before
        if b != HOLDS["met"]:
            return {"do": "back", "values": reference, "why": {None: "target_unknown", HOLDS["reached"]: "smoothness_unknown"}.get(b, "target_not_held"), **gave}
        return {"do": "keep", "values": exp["values"], "why": res["why"] if gave else "no_cost"}
    if res["state"] == "better":
        return {"do": "keep", "values": exp["values"], "why": res["why"]}
    return {"do": "back", "values": reference, "why": res["why"]}


# ---------------------------------------------------------------- choosing among the ones that hold

def _noise(c: dict) -> float | None:
    """What it moves by itself; None: nobody knows, as when it says what no noise can be"""
    n = c.get("noise")
    return n if _finite(n) and n >= 0 else None


def measured(rows: list, ctx: list | None, scene: str | None, images: dict) -> dict:
    """The candidates frontier() and pick() choose from, out of the sessions they were played in → {"cands": [{"print", "w", "metric", "noise", "image", "holds",
    "ids"}], "left_out": {print: why it isn't one}}.
    rows: sessions, oldest first. ctx, scene: how it's played now (context()) and the place the player said: only what was played so counts, at this version of the
    game too. images: {print: ordinal, more is better}, all on one same order: whoever calls answers for that. Nothing here works it out, and a set of graphics
    with none is no candidate.
    Of each set, its last sessions (MOST), two at least, by compare()'s rules. Watts are the processor's, as they were measured: never the limit nor the battery's, and
    if one of them has none, or none that can be, it wasn't measured. "holds": all of them held the target, and smoothly; False, one is known not to; None, it can't be told."""
    sides, why = {}, {}
    for s in identity.sessions(rows):
        prints = {print_of(rows[n]) for n in s["rows"]} - {None}  # (which graphics it had isn't known: it's of no set)
        if s["why"] == "identity_conflict" or len(prints) > 1:
            why.update(dict.fromkeys(prints, "identity_conflict"))  # one name, two stories: nothing's concluded with it, as in compare()
        for p in prints:
            sides.setdefault(p, []).append((s["best"], s["why"]))
    out = {"cands": [], "left_out": why}
    for p, side in sides.items():
        if p in why:
            continue
        doubt = next((w for _, w in side if w), None)
        side, no = _usable([rows[n] for n in sorted(n for n, w in side if not w)], doubt)
        here = [r for r in side if ctx is not None and json.dumps(context(r)) == json.dumps(ctx)]
        there = [r for r in here if scene and (r.get("trial") or {}).get("scene") == scene][-MOST:]
        ws = [_figure(r, "w") for r in there]
        no = no or "two_of_each" if not side else "context_differs" if not here else "scene_differs" if not there \
            else "resolution_unknown" if not evidence.certain(evidence.same_config(there[0])) else "two_of_each" if len(there) < NEED \
            else "no_watts" if not all(_finite(w) and w > 0 for w in ws) else "image_unknown" if not _finite(images.get(p)) else None
        if no:
            why[p] = no
            continue
        level = [performance.verdict(r)["state"] for r in there]
        out["cands"].append({"print": p, "w": _median(ws), "metric": "apu_w", "noise": noise("w", ws), "image": images[p], "ids": [id_of(r) for r in there],
                             "holds": True if set(level) == {"met"} else False if {"below", "unstable"} & set(level) else None})
    return out


def frontier(cands: list) -> list:
    """Those no other beats in both watts and image. cands: [{"w": watts, "metric": what they measure (the APU's, unless it says
    another: those aren't compared), "noise", "image": ordinal, more is better, "holds"}]; only the ones that hold their target for sure
    (True, and nothing that looks like it) and were measured: watts there can be, and an image. By watts; the same ones twice, first the one whose noise
    is known, and is less: whichever comes first in cands."""
    ok = [c for c in cands if c.get("holds") is True and c.get("metric", "apu_w") == "apu_w" and _finite(c.get("w")) and c["w"] > 0 and _finite(c.get("image"))]
    return sorted((c for c in ok if not any((o["w"] <= c["w"] and o["image"] >= c["image"]) and (o["w"] < c["w"] or o["image"] > c["image"]) for o in ok)), key=lambda c: (c["w"], _noise(c) is None, _noise(c) or 0))


def pick(goal: str, cands: list) -> dict | None:
    """Battery: the fewest watts. Quality: the best image. Balanced: from the most efficient, one with at least a step more of image if it takes
    up to IMAGE_FOR more than that one, however many steps it is. Where the noise is bigger than that share, or isn't known, nobody can
    tell: the most efficient."""
    f = frontier(cands)
    if not f:
        return None
    if goal != "equilibrado":
        return f[0] if goal == "bateria" else max(f, key=lambda c: c["image"])
    best = f[0]
    most = IMAGE_FOR * best["w"] + 1e-9
    ok = [c for c in f[1:] if c["image"] >= best["image"] + 1 and c["w"] - best["w"] <= most and all(_noise(x) is not None and _noise(x) <= most for x in (c, best))]
    return min(ok, key=lambda c: c["w"]) if ok else best
