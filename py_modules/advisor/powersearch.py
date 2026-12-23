"""The lowest power limit that holds the target, looked for between sessions (plan block 07, first part). Pure: nothing calls it, and it
writes nothing. From sessions already played it says what's known of each limit, and which one would be worth playing next, one step at a
time. Nothing is tried while playing.

A limit is what the console was allowed to draw, never what it drew: the search goes by limits alone. The watts measured are told next to
them, and only used to tell whether a session that fell short had used what it was allowed.

"Lowest measured" isn't "lowest stable": the second needs the step right under it to have been played and to have fallen short."""
from . import evidence, gains, identity, performance, proofs

AGREE = 2  # sessions in a row that say the same, for a limit to be known
MOST = 5   # the last sessions of one limit that are looked at when those don't agree: no more are asked for
OURS = ("steam", "helper")  # who sets it when SweetSpot may propose another
GOOD, BAD = ("holds", "held_once"), ("fails", "failed_once")


def _num(v) -> bool:
    return performance._num(v)


def steps_of(lo, hi, step) -> list:
    """The limits a console takes, when it only says from where to where and how far apart. Its top is one, though it isn't a whole number
    of steps away. Nothing, if it doesn't say: they aren't made up."""
    if not all(_num(x) and x > 0 for x in (lo, hi, step)) or lo > hi:
        return []
    out = [round(lo + i * step, 3) for i in range(int((hi - lo) / step) + 1)]
    return out if out[-1] == hi else [*out, hi]


def why_not(rec: dict) -> str | None:
    """Why a session says nothing of a limit. The same care as anywhere else (evidence, gains, identity): one limit, the game's own, from start
    to end, and all of how it was played known and held still."""
    ends = [(rec.get(k) or {}).get("power") or {} for k in ("ctx0", "ctx1")]
    if any(p.get("auto") for p in ends):
        return "auto_tdp"
    if any(p.get("source") == "panel" and p.get("auto") is None for p in ends):
        return "auto_unknown"
    if any(p.get("pending") for p in ends):
        return "limit_pending"
    if rec.get("power_user"):
        return "player_changed"
    if any(p.get("limit") is None for p in ends):
        return "limit_unknown"
    if not gains.power_fixed(rec):
        return "limit_not_fixed"
    if (rec.get("trial") or {}).get("id"):
        return "controlled_trial"
    if evidence.perf_block(rec):
        return "changed_while_played"
    if evidence.same_config(rec) is None:
        return "context_unknown"
    ok, why = evidence.fps_ok(rec)
    if not ok:
        return why  # too short, too few readings, cut by its menus: what learning doesn't take either
    return "no_verdict" if performance.verdict(rec)["state"] == "unknown" else None


def _alike(a: list, b: list) -> bool:
    """Played the same way, but for the watts of the limit."""
    return proofs.alike(a, b, [evidence.WATTS])


def _drew(rec: dict):
    """The watts it drew, if there were readings enough. Never its limit."""
    return rec["w"] if _num(rec.get("w")) and (rec.get("apu_n") or 0) >= evidence.MIN_APU_SAMPLES else None


def _level(limit, recs: list, top) -> dict:
    """What's known of one limit, from its sessions, oldest first. state: "holds" | "fails" (the last two say so; or they don't agree, and
    the odd one was before and the rest are clearly more), "held_once" | "failed_once" (there's only one), "mixed" (the last one says something else than the
    rest: one more settles it), "unclear" (nor after MOST), "smoothness_unknown" (it got there, and nobody could see
    how smoothly: it neither holds nor fails)."""
    seen = [(r, performance.verdict(r)["state"]) for r in recs]
    said = [(r, s == "met") for r, s in seen if s != "reached"]
    last = [ok for _, ok in said[-AGREE:]]
    near = [ok for _, ok in said[-MOST:]]
    more = 2 * sum(near) - len(near)  # how many more held than fell short, of the last ones
    if not last:
        state = "smoothness_unknown"
    elif len(last) < AGREE:
        state = "held_once" if last[0] else "failed_once"
    elif len(set(last)) == 1:
        state = "holds" if last[0] else "fails"
    elif abs(more) >= 2 and (more > 0) == last[-1]:
        state = "holds" if last[-1] else "fails"  # one odd session doesn't undo what many proved, once the next one says as they did
    else:
        state = "mixed" if len(said) < MOST or abs(more) >= 2 else "unclear"
    drew = sorted(w for w in map(_drew, recs) if w is not None)
    short = next((r for r, ok in reversed(said) if not ok), None)
    return {"limit": limit, "state": state, "sessions": len(recs), "met": sum(ok for _, ok in said), "missed": sum(not ok for _, ok in said),
            "drew": round((drew[len(drew) // 2] + drew[(len(drew) - 1) // 2]) / 2, 1) if drew else None,
            # what kept the last one that fell short from it (performance.cause): "power", it used all it was allowed and could take more
            "cause": None if short is None else "no_watts" if _drew(short) is None else performance.cause(short, limit, top)}


def _hold(now: dict, steps: list) -> str | None:
    """Why no other limit would be proposed: it's in somebody else's hands, or nobody knows which ones there are."""
    if now.get("auto"):
        return "auto_tdp"
    if now.get("source") == "panel":
        return "external" if now.get("auto") is False else "auto_unknown"
    if now.get("source") not in OURS:
        return "no_control"
    if now.get("pending"):
        return "limit_pending"
    if now.get("manual"):
        return "manual"
    return None if steps else "no_steps"


def search(rows: list, steps: list, now: dict, context: list | None = None) -> dict:
    """What's known, and what would be worth playing next. rows: one game's sessions, oldest first. steps: the limits the console takes, as
    irregular as they are (steps_of, if it only says a range). now: {"limit", "source", "auto", "pending", "manual": the player set it}, as
    it is at the moment. context: how it would be played now (evidence.same_config); if it isn't given, as in the last session that says
    something with the power in the same hands as now.
    → {"state":
         "nothing"        no session says anything of a limit, played this way
         "contradiction"  a limit held and a higher one didn't, and none above both holds: nothing is concluded till one is seen again
         "short"          the limits played fell short, and none above them is known to hold
         "out_of_reach"   the most it takes falls short too
         "unconfirmed"    none is known to hold for sure yet
         "measured"       "lowest_measured" holds; under it, nobody knows
         "stable"         "lowest_stable" holds, and the step right under it falls short
       "limits": [_level()], "lowest_measured", "lowest_stable", "highest_failed": the ones known for sure, or None,
       "recommend": the limit to stay at or to go back to, or None, "next": {"limit", "why": "confirm" | "contradiction" | "lower" | "higher"} | None,
       "why": why there's no next, "blocked": why nothing is proposed, whatever is known, "left_out": {why: how many}}.
    Only offered, by whoever calls it: with "blocked", what's known is told and neither "recommend" nor "next" say anything."""
    steps = sorted({s for s in steps or [] if _num(s) and s > 0})
    left: dict = {}

    def out(why):
        left[why] = left.get(why, 0) + 1
    fit, one = [], {n: s for s in identity.sessions(rows) for n in s["rows"]}
    for n, r in enumerate(rows):
        s = one[n]
        why = s["why"] or (None if n == s["best"] else "repeated") or why_not(r)
        if why:
            out(why)
        else:
            fit.append(r)
    if context is None:
        hands = (now or {}).get("source")
        context = next((c for c in map(evidence.same_config, reversed(fit)) if hands is None or c[evidence.PLUG + 1] == hands), None)
    by: dict = {}
    for r in fit:
        cfg = evidence.same_config(r)
        if context is None or not _alike(cfg, context):
            out("another_context")
        elif steps and cfg[evidence.WATTS] not in steps:
            out("not_a_step")
        else:
            by.setdefault(cfg[evidence.WATTS], []).append(r)
    top = steps[-1] if steps else None
    levels = {k: _level(k, by[k], top) for k in sorted(by)}
    res = {"state": "nothing", "limits": list(levels.values()), "lowest_measured": None, "lowest_stable": None, "highest_failed": None, "recommend": None, "next": None, "why": None,
           "blocked": _hold(now or {}, steps), "left_out": left}
    if levels:
        _conclude(res, levels, steps, now or {}, None if evidence.certain(context) and context[evidence.WATTS + 1] == "confirmed" else "resolution_unknown" if not evidence.certain(context) else "graphics_unknown")
    if res["blocked"]:
        res.update(recommend=None, next=None, why=None)
    return res


def _conclude(res: dict, levels: dict, steps: list, now: dict, unsure: str | None):
    def those(*states) -> list:
        return [k for k, v in levels.items() if v["state"] in states]

    def ask(limit, why):
        res["next"] = {"limit": limit, "why": why}
    good, bad = those(*GOOD), those(*BAD, "mixed", "unclear")
    odd = bool(good and bad) and min(good) < max(bad)
    here = now.get("limit")
    if odd and here in those("holds") and here < max(bad) and not any(k > here for k in those("fails", "unclear")):
        # it holds where it's played, and something above fell short only once: that alone doesn't take it off there
        res.update(state="measured", lowest_measured=here, recommend=here, why="contradiction", highest_failed=max(those("fails"), default=None))
        return
    if odd and not any(k > max(bad) for k in those("holds")):
        # less was enough and more wasn't: the one with fewer sessions is seen again, and the higher one if they're even
        pair = [min(good), max(bad)]
        res["state"] = "contradiction"
        again = [k for k in pair if levels[k]["met"] + levels[k]["missed"] < MOST]
        if again:
            ask(min(again, key=lambda k: (levels[k]["met"] + levels[k]["missed"], -k)), "contradiction")
        else:
            res["why"] = "unclear"
        return
    fell = max(those(*BAD, "unclear"), default=None)
    holds = [k for k in those("holds") if not odd or k > max(bad)]  # (above whatever doesn't: what's said further down doesn't undo it)
    res["highest_failed"] = max(those("fails"), default=None)
    if holds:
        low = min(holds)
        under = [s for s in steps if s < low]
        res.update(state="measured", lowest_measured=low, recommend=low)
        below = levels.get(under[-1], {}).get("state") if under else None
        if below == "fails" and odd:
            res["why"] = "contradiction"  # and further down it seemed to be enough: it isn't told to be the least
        elif below == "fails":
            res.update(state="stable", lowest_stable=low, why="found")
        elif steps and not under:
            res["why"] = "hardware_min"
        elif under and under[-1] == fell:
            res["why"] = "fell_short_below"  # once, or not clearly: it isn't sent back there only to be sure
        elif below in ("held_once", "mixed") and now.get("limit") == under[-1]:
            ask(under[-1], "confirm")  # it's there already: it isn't sent up to come down again
        elif now.get("limit") != low:
            res["why"] = "not_there_now"  # first, to be where it's known to hold
        elif unsure:
            res["why"] = unsure  # nobody knows whether they were all drawn alike: no margin is spent on it
        elif under:
            if below == "smoothness_unknown":
                res["why"] = below
            else:
                ask(under[-1], "confirm" if below in ("held_once", "mixed") else "lower")
        return
    doubt = [k for k in those("held_once", "mixed") if fell is None or k > fell]
    if doubt:
        res["state"] = "unconfirmed"
        ask(max(doubt), "confirm")  # the highest: the likeliest to hold
        return
    if fell is None:
        res.update(state="unconfirmed", why="smoothness_unknown")
        return
    above = [s for s in steps if s > fell]
    if levels[fell]["state"] == "failed_once" and (now.get("limit") == fell or not above):
        res["state"] = "unconfirmed"
        ask(fell, "confirm")  # two that agree, as for anything else: where it's played anyway, or at the most it takes
        return
    res["state"] = "short" if levels[fell]["state"] != "failed_once" else "unconfirmed"
    if steps and not above:
        res.update(state="out_of_reach", why="hardware_max")
    elif above and levels.get(above[0], {}).get("state") == "smoothness_unknown":
        res["why"] = "smoothness_unknown"
    elif levels[fell]["cause"] == "power" and above:
        ask(above[0], "higher")
    else:
        res["why"] = "no_watts" if levels[fell]["cause"] == "no_watts" else "not_the_power"  # it had more to draw, and didn't: more won't help
