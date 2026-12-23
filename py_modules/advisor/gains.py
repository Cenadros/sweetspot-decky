"""What each graphics setting is worth in a game (plan block 06, docs/design/b06). Pure: sessions and settings in, one thing to try or
one conclusion out. Nothing calls it yet, and it writes nothing.

One effective change at a time, against a reference, with everything else fixed: the power limit, the FPS limit, the screen, the
charger, the game's version. The keys an engine keeps together move together. Two sessions of each side that agree; if they don't, a
third; if it doesn't settle it, nobody knows. What's bigger than the noise of playing the same thing twice is a change, and only that.

Watts here are the processor's (APU). The battery's drain is another measurement and never goes with them."""
import hashlib
import json

from . import evidence, optimal, performance

# Hypotheses, to be looked at with real sessions (block 09): under these, two sessions of the same thing may differ
FLOOR = {"fps": 0.03, "low": 0.05, "w": 0.03}
FLOOR_W, FLOOR_TEMP = 0.3, 2.0  # watts, °C
NEED, MOST = 2, 3  # sessions of each side; and with the one asked for when they don't agree
IMAGE_FOR = 0.05  # Balanced: one more step of image is worth up to this much more power than the most efficient
NEVER_UP = {"raytracing", "camera", "vsync", "textures"}
VERSION = 11  # where context() says the program's version (the build is the first)
MEASURES = ("fps", "low", "w", "temp")


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x


def context(rec: dict) -> list | None:
    """All a session was played with but its graphics (evidence.same_config). None: part of it isn't known, or its frames aren't all
    drawn by the game: it's compared with nothing."""
    cfg = evidence.same_config(rec)
    if cfg is None:
        return None
    return [*cfg[:8], *cfg[10:]]  # (without the graphics' fingerprint nor the trial's id)


def key_of(ctx: list | None) -> str | None:
    """A context's name in the notes, without the game's version: what's known of another version waits to be seen again."""
    return None if ctx is None else hashlib.sha256(json.dumps([*ctx[1:VERSION], *ctx[VERSION + 1:]]).encode()).hexdigest()[:16]


def build_of(ctx: list | None):
    return None if ctx is None else ctx[0]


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


def _capped(recs: list) -> bool:
    """They ran at their FPS limit: more room wouldn't show in the FPS."""
    caps = [((r.get("ctx0") or {}).get("fps_limit") or {}).get("value") for r in recs]
    return any(_num(c) and c > 0 and _num(_figure(r, "fps")) and performance.at_least(_figure(r, "fps"), performance.MEDIAN_PCT, c) for r, c in zip(recs, caps))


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


def compare(ref: list, cand: list) -> dict:
    """A candidate's sessions against the reference's, oldest first.
    → {"state": "need_more" (which side, how many), "incomparable", "better", "worse", "same" or "unclear"; "why"; "confidence":
    "strong" (all in one same scene, told by the player, and its resolution known) | "weak"; "capped": the FPS say nothing, they ran at
    their limit; each measure: {"from", "to", "delta", "noise", "way": 1 up, -1 down, 0 nothing to tell from noise}}.
    Better: more FPS, better lows, or fewer watts, and nothing worse. Worse: it holds its target less than before, or loses FPS or lows."""
    every = [*ref, *cand]
    ctxs = [context(r) for r in every]
    if any(c is None for c in ctxs):
        return {"state": "incomparable", "why": "context_unknown"}
    if len({json.dumps(c) for c in ctxs}) > 1:
        return {"state": "incomparable", "why": "context_differs"}
    if any(performance.verdict(r)["state"] == "unknown" for r in every):
        return {"state": "incomparable", "why": "no_verdict"}
    if len(ref) < NEED or len(cand) < NEED:
        return {"state": "need_more", "why": "two_of_each", "reference": max(0, NEED - len(ref)), "candidate": max(0, NEED - len(cand))}
    ref, cand = ref[-MOST:], cand[-MOST:]
    scenes = {(r.get("trial") or {}).get("scene") for r in every}
    out = {"confidence": "strong" if len(scenes) == 1 and None not in scenes and evidence.certain(evidence.same_config(every[0])) else "weak",
           "capped": _capped(ref) and _capped(cand), "sessions": [len(ref), len(cand)]}
    said, apart = {}, []
    for m in MEASURES:
        a, b = [_figure(r, m) for r in ref], [_figure(r, m) for r in cand]
        if None in a or None in b:
            continue  # not measured in one of them: it says nothing, and it isn't zero
        mid, n = _median(a), noise(m, a)  # what the reference itself moves
        ways = [_way(x - mid, n) for x in b]
        if len(set(ways)) > 1:
            apart.append(m)
        n = noise(m, a, b)
        d = _median(b) - mid
        said[m] = {"from": round(mid, 1), "to": round(_median(b), 1), "delta": round(d, 1), "noise": round(n, 1), "way": _way(d, n)}
    out.update(said)
    held = [[HOLDS[performance.verdict(r)["state"]] for r in s] for s in (ref, cand)]
    split = len(set(held[1])) > 1 or len(set(held[0])) > 1
    telling = [m for m in apart if m != "temp" and not (m == "fps" and out["capped"])]
    if (split or telling) and (len(cand) < MOST or len(ref) < NEED):
        return {**out, "state": "need_more", "why": "they_disagree", "reference": 0, "candidate": 1}
    lost = _median(held[1]) < _median(held[0])
    down = [m for m in ("fps", "low") if said.get(m, {}).get("way") == -1 and not (m == "fps" and out["capped"])]
    if lost or down:
        return {**out, "state": "worse", "why": "holds_less" if lost else down[0]}
    up = [m for m in ("fps", "low") if said.get(m, {}).get("way") == 1 and not (m == "fps" and out["capped"])]
    less = said.get("w", {}).get("way") == -1
    more = said.get("w", {}).get("way") == 1
    gained = _median(held[1]) > _median(held[0])
    if gained or up or less and not more:
        return {**out, "state": "better", "why": "holds_more" if gained else up[0] if up else "w"}
    if telling:
        return {**out, "state": "unclear", "why": "they_disagree"}
    if more:
        return {**out, "state": "worse", "why": "w"}
    if out["capped"] and "w" not in said:
        return {**out, "state": "unclear", "why": "capped"}  # at the limit and with no watts: there's nothing left to see it by
    return {**out, "state": "same", "why": "noise"}


# ---------------------------------------------------------------- what's known, and what to try

def conclude(notes: dict, exp: dict, res: dict, ctx: list) -> dict:
    """notes with an experiment's conclusion in its context: {context: {"build", "keys": {setting: {...}}, "seen": {config: state}}}.
    From another version of the game, what was known there is only kept as something to see again ("before"). A new dict."""
    out = json.loads(json.dumps(notes or {}))
    k = key_of(ctx)
    if k is None or res["state"] not in ("better", "worse", "same", "unclear"):
        return out
    here = out.setdefault(k, {"build": build_of(ctx), "keys": {}, "seen": {}})
    if here["build"] != build_of(ctx):
        here = out[k] = {"build": build_of(ctx), "keys": {}, "seen": {}, "before": here["keys"]}
    here["seen"][exp["config"]] = res["state"]
    here["seen"].setdefault(exp["reference"], "reference")
    here["keys"][exp["key"]] = {"dir": exp["dir"], "state": res["state"], "why": res["why"], "confidence": res.get("confidence"), "from": exp["from"], "to": exp["to"],
                                "steps": exp["steps"], **{m: res[m]["delta"] for m in MEASURES if m in res}, "sessions": res.get("sessions")}
    return out


def _worth(known: dict | None) -> tuple:
    """How soon to try a setting: what gave something first, the most first; then what nobody has tried; never what gave nothing."""
    if not known:
        return (1, 0)
    if known["state"] != "better" or known["dir"] != "down":
        return (2, 0)
    gain = max(known.get("fps") or 0, known.get("low") or 0, -(known.get("w") or 0))
    return (0, -gain)


def propose(rows: list, values: dict, notes: dict, ctx: list, dir: str = "down", fixed=(), limit=None) -> dict | None:
    """The one change to try next → an experiment: {"key", "keys": [every key that moves with it], "from", "to", "dir", "steps",
    "category", "values": the whole candidate, "reference", "config", "limit", "hypothesis": "gave" | "gave_before" | "cost"}, or None.
    rows: [{"key", "category", "scale", "also": the keys its engine keeps with it}]. fixed: what the player set: never moved. limit: the
    power limit, that stays. It never goes to a set of values already seen here (A → B → A), nor up in what nobody can answer for."""
    k = key_of(ctx)
    here = (notes or {}).get(k) or {}
    same = here.get("build") == build_of(ctx)
    known, before = (here.get("keys") or {}) if same else {}, (here.get("before") or {}) if same else here.get("keys") or {}
    seen = {*(here.get("seen") or {})} if same else set()
    ref = fingerprint(values)
    out = []
    for i, r in enumerate(sorted(rows, key=lambda r: optimal.COST_ORDER.index(r["category"]) if r["category"] in optimal.COST_ORDER else 99)):
        keys = [r["key"], *(r.get("also") or [])]
        if set(keys) & set(fixed) or any(x not in values for x in keys) or dir == "up" and r["category"] in NEVER_UP:
            continue
        to = optimal.shift(r.get("scale"), values[r["key"]], -1 if dir == "down" else 1)
        if to is None or optimal._norm(to) == optimal._norm(values[r["key"]]):
            continue
        new = {**values, **{x: to for x in keys}}
        if fingerprint(new) in seen:
            continue
        w = _worth(known.get(r["key"])) if dir == "down" else (1, 0)
        if w[0] == 2:
            continue
        old = _worth(before.get(r["key"]))
        out.append(((w[0], w[1], 0 if old[0] == 0 else 1 if old[0] == 1 else 2, -i if dir == "up" else i),
                    {"key": r["key"], "keys": keys, "from": values[r["key"]], "to": to, "dir": dir, "steps": 1, "category": r["category"], "values": new, "reference": ref,
                     "config": fingerprint(new), "limit": limit, "hypothesis": "gave" if w[0] == 0 else "gave_before" if old[0] == 0 else "cost"}))
    return min(out, key=lambda x: x[0])[1] if out else None


def after(exp: dict, res: dict, reference: dict) -> dict:
    """What to say when an experiment ends: "keep" it, "back" to the reference (the last that's known to be good: it got worse, or gave
    nothing for what it costs to see), or "wait". Offered, never done by itself."""
    if res["state"] == "better":
        return {"do": "keep", "values": exp["values"], "why": res["why"]}
    if res["state"] in ("need_more", "incomparable"):
        return {"do": "wait", "values": exp["values"], "why": res["why"]}
    if exp["dir"] == "up" and res["state"] == "same":
        return {"do": "keep", "values": exp["values"], "why": "no_cost"}  # more image, and nothing measured against it
    return {"do": "back", "values": reference, "why": res["why"]}


# ---------------------------------------------------------------- choosing among the ones that hold

def frontier(cands: list) -> list:
    """Those no other beats in both watts and image. cands: [{"w": APU watts, "noise", "image": ordinal, more is better, "holds"}];
    only the ones that hold their target and were measured. By watts."""
    ok = [c for c in cands if c.get("holds") and _num(c.get("w")) and _num(c.get("image"))]
    return sorted((c for c in ok if not any((o["w"] <= c["w"] and o["image"] >= c["image"]) and (o["w"] < c["w"] or o["image"] > c["image"]) for o in ok)), key=lambda c: c["w"])


def pick(goal: str, cands: list) -> dict | None:
    """Battery: the fewest watts. Quality: the best image. Balanced: from the most efficient, one more step of image if it takes up to
    IMAGE_FOR more, or no more than the noise."""
    f = frontier(cands)
    if not f:
        return None
    if goal != "equilibrado":
        return f[0] if goal == "bateria" else f[-1]
    best = f[0]
    ok = [c for c in f[1:] if c["image"] == best["image"] + 1 and c["w"] - best["w"] <= max(IMAGE_FOR * best["w"], c.get("noise") or 0, best.get("noise") or 0) + 1e-9]
    return min(ok, key=lambda c: c["w"]) if ok else best
