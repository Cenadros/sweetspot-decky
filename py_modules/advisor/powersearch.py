"""The lowest power limit that holds the target, looked for between sessions (plan block 07, first part). Pure: it
writes nothing. From sessions already played it says what's known of each limit, and which one would be worth playing next, one step at a
time. Nothing is tried while playing. Measure tells what's known (told()), and none of what would come next.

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


def around(played: list, lo, hi, step) -> list:
    """The limits to go by when the ones played aren't whole steps from the console's least one (its slider takes any watt, and SweetSpot's steps
    start wherever the player's limit was): the ones played, and steps in between, down from each, wherever there's more than one to the next.
    So the one right under another is never further than a step, and one played in between is never passed over."""
    if not all(_num(x) and x > 0 for x in (lo, hi, step)) or lo > hi:
        return []
    ends = sorted({x for x in (*played, lo, hi) if _num(x) and x > 0})
    out = set(ends)
    for a, b in zip(ends, ends[1:]):
        while (b := round(b - step, 3)) > a:
            out.add(b)
    return sorted(out)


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
    why = {("no_watts" if _drew(r) is None else performance.cause(r, limit, top)) for r in [r for r, ok in said if not ok][-AGREE:]}
    return {"limit": limit, "state": state, "sessions": len(recs), "met": sum(ok for _, ok in said), "missed": sum(not ok for _, ok in said),
            "drew": round((drew[len(drew) // 2] + drew[(len(drew) - 1) // 2]) / 2, 1) if drew else None,
            # that it fell short is one thing, and what kept it from the target another (performance.cause). Of the last two that did: "power" only if both
            # had drawn all they were allowed and the console takes more; "no_watts", one of them can't tell; "they_differ"
            "cause": None if not why else "no_watts" if "no_watts" in why else why.pop() if len(why) == 1 else "they_differ"}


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


def search(rows: list, steps: list, now: dict, context: list | None = None, mark: str | None = None) -> dict:
    """What's known, and what would be worth playing next. rows: one game's sessions, oldest first. steps: the limits the console takes, as
    irregular as they are (steps_of, if it only says a range). now: {"limit", "source", "auto", "pending", "manual": the player set it}, as
    it is at the moment. context: how it would be played now (evidence.same_config); if it isn't given, as in the last session that says
    something with the power in the same hands as now. mark: this installation's: on a console nobody knows, only its own sessions count (identity.ours); the
    rest are looked at only to tell which are one session. One that says it's in other hands than now is nobody's, and nothing is told of it.
    → {"state":
         "nothing"        no session says anything of a limit, played this way
         "contradiction"  a limit held and a higher one didn't, and none above both holds: nothing is concluded till one is seen again
         "short"          the limits played fell short, and none above them is known to hold
         "out_of_reach"   the most it takes falls short too
         "unconfirmed"    none is known to hold for sure yet
         "unverified"     nobody knows the resolution or the graphics it was played with: what was seen is told, and proves nothing
         "measured"       "lowest_measured" holds; under it, nobody knows
         "stable"         "lowest_stable" holds, and the step right under it falls short
       "limits": [_level()], "lowest_measured", "lowest_stable", "highest_failed": the ones known for sure, or None,
       "recommend": the limit to stay at or to go back to, or None, "next": {"limit", "why": "confirm" (again, or where it's played now) | "contradiction" | "lower" | "higher"} | None,
       "why": why there's no next, "blocked": why nothing is proposed, whatever is known, "left_out": {why: how many}}.
    Only offered, by whoever calls it: with "blocked", what's known is told and neither "recommend" nor "next" say anything."""
    steps = sorted({s for s in steps or [] if _num(s) and s > 0})
    left: dict = {}

    def out(why):
        left[why] = left.get(why, 0) + 1
    fit, one = [], {n: s for s in identity.sessions(rows) for n in s["rows"]}
    for n, r in enumerate(rows):
        s = one[n]
        why = s["why"] or (None if n == s["best"] else "repeated") or ("another_install" if identity.foreign(r, mark) else why_not(r))
        if why:
            out(why)
        else:
            fit.append(r)
    hands, odd = (now or {}).get("source"), False
    if context is not None:
        context = list(context) if isinstance(context, (list, tuple)) and len(context) > evidence.SIZE else None
        if context and hands is not None and context[evidence.PLUG + 1] == str(hands) + evidence.IN_FORCE:
            context[evidence.PLUG + 1] = hands  # nobody has set the game's limit yet: it's how it'd be played with one
        odd = context is None or hands is not None and context[evidence.PLUG + 1] != hands
        context = None if odd else context
    else:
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
    if odd:
        res["why"] = "context_mismatch"
    elif levels and not evidence.certain(context):
        res.update(state="unverified", why="resolution_unknown")
    elif levels and context[evidence.WATTS + 1] != "confirmed":
        res.update(state="unverified", why="graphics_unknown")
    elif levels:
        _conclude(res, levels, steps, now or {})
    if res["blocked"]:
        res.update(recommend=None, next=None, why=None)
    return res


def told(rows: list, now: dict, context: list | None, span: tuple | None, step, mark: str | None = None) -> dict:
    """What the player is shown (Measure): what's known of the limits played as the game is set up now, and never what to do about it.
    context: None, it isn't known how it is now: no session is told to be like it. → {"state": search()'s, or "context_unknown",
    "lowest_measured", "lowest_stable", "highest_failed", "tried": [{"limit", "state", "met", "missed"}], "floor": the lowest measured is the least
    the console takes, "control": whose the limit is, when it isn't SweetSpot's to propose (_hold)}"""
    first = search(rows, [], now, context or [], mark)
    steps = around([v["limit"] for v in first["limits"]], *(span or (None, None)), step)
    x = search(rows, steps, now, context or [], mark) if steps else first
    low = x["lowest_measured"]
    return {"state": x["state"] if context else "context_unknown", "lowest_measured": low, "lowest_stable": x["lowest_stable"], "highest_failed": x["highest_failed"],
            "tried": [{k: v[k] for k in ("limit", "state", "met", "missed")} for v in x["limits"]], "floor": bool(steps) and low == span[0],
            "control": None if x["blocked"] == "no_steps" else x["blocked"]}


def _conclude(res: dict, levels: dict, steps: list, now: dict):
    def those(*states) -> list:
        return [k for k, v in levels.items() if v["state"] in states]

    def ask(limit, why):
        res["next"] = {"limit": limit, "why": why}

    def count(k) -> int:
        return levels[k]["met"] + levels[k]["missed"]
    here, sure = now.get("limit"), min(those("holds"), default=None)
    if sure is not None:
        # one is known to hold: another above it that fell short only once says nothing against it, unless it's where it's played now
        levels = {k: v for k, v in levels.items() if k <= sure or k == here or v["state"] not in ("failed_once", "mixed")}
    # what isn't clear didn't fall short: it's never a reason for more watts. Where it's played, it's one not to conclude
    good, bad = those(*GOOD), [*those(*BAD, "mixed"), *(k for k in those("unclear") if k == here)]
    odd = bool(good and bad) and min(good) < max(bad)
    doubtful = odd and max(bad) == here and levels[here]["state"] != "fails"  # where it's played: seen again there, before going anywhere else
    if odd and (doubtful or not any(k > max(bad) for k in those("holds"))):
        # less was enough and more wasn't: the one with fewer sessions is seen again, and the higher one if they're even
        res["state"] = "contradiction"
        again = [k for k in (min(good), max(bad)) if count(k) < MOST or k == here and levels[k]["state"] == "mixed"]
        up = next((s for s in steps if here is not None and s > here), None)
        if again:
            ask(here if doubtful and here in again else min(again, key=lambda k: (count(k), -k)), "contradiction")
        elif up is not None and levels.get(here, {}).get("state") == "fails" and levels[here]["cause"] == "power":
            ask(up, "higher")  # neither is asked for any more, and where it's played it goes on falling short
        else:
            res["why"] = "unclear"
        return
    fell = max(those(*BAD), default=None)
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
        elif below in ("unclear", "smoothness_unknown"):
            res["why"] = below
        elif under and under[-1] == fell:
            res["why"] = "fell_short_below"  # once: it isn't sent back there only to be sure
        elif below in ("held_once", "mixed") and here == under[-1]:
            ask(under[-1], "confirm")  # it's there already: it isn't sent up to come down again
        elif here != low:
            res["why"] = "not_there_now"  # first, to be where it's known to hold
        elif under:
            ask(under[-1], "confirm" if below in ("held_once", "mixed") else "lower")
        return
    res["state"] = "unconfirmed"
    doubt = [k for k in those("held_once", "mixed") if fell is None or k > fell]
    if doubt:
        ask(max(doubt), "confirm")  # the highest: the likeliest to hold
        return
    if fell is None:
        res["why"] = "unclear" if those("unclear") else "smoothness_unknown"
        return
    above = [s for s in steps if s > fell]
    if levels[fell]["state"] == "failed_once":
        # one isn't enough to ask for more: it's seen again, or where it's played now, if that's higher
        if here in above and here in levels:
            res["why"] = levels[here]["state"]  # it isn't sent back to one that fell short
        else:
            ask(here if here in above else fell, "confirm")
        return
    res["state"] = "short"
    if steps and not above:
        res.update(state="out_of_reach", why="hardware_max")
    elif above and (levels.get(above[0], {}).get("state") == "smoothness_unknown" or levels.get(above[0], {}).get("state") == "unclear" and here == above[0]):
        res["why"] = levels[above[0]]["state"]  # (from the one that falls short, it's gone up to all the same: for that one, not for this)
    elif levels[fell]["cause"] == "power" and above:
        ask(above[0], "higher")
    else:
        # it had more to draw and didn't, or they don't agree on it, or nobody knows: more isn't known to help
        res["why"] = {"no_watts": "no_watts", "they_differ": "cause_unclear"}.get(levels[fell]["cause"], "not_the_power")
