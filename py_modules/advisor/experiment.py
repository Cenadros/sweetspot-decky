"""An experiment's life, from its offer to its end (plan block 06, docs/design/b06/INTEGRATION.md). Pure and only simulated: nothing calls
it. Each function takes what's noted and what happened, and gives back what would be noted. None writes a setting, a limit nor a file, and
none asks for it: what's left for the player to accept comes out as an offer (outcome).

offered → accepted → applied → ended, and "paused" besides, with why. Only from accepted to the end does it hold today's learning."""
import copy
import math

from . import gains, identity, performance

V = 1
OPEN = ("accepted", "applied")
IDLE_S = 14 * 24 * 3600  # with no comparable progress
FIELDS = ("build", "goal", "target", "fps_limit", "plugged", "power_source", "power_limit", "graphics_state", "device", "screen", "size", "version", "frame_generation")


def _new(x: dict, **k) -> dict:
    return {**copy.deepcopy(x), **k}


def _with_scene(rec: dict, place: str | None) -> dict:
    """The record with the place the player confirmed for it, or with none: not another's nor one it brought from elsewhere."""
    trial = {k: v for k, v in (rec.get("trial") or {}).items() if k != "scene"}
    if place:
        trial["scene"] = place
    return {**{k: v for k, v in rec.items() if k != "trial"}, **({"trial": trial} if trial else {})}


def _why_not(x: dict, rec: dict, side: int) -> str | None:
    """Why a session doesn't count for a side (0, the reference; 1, the candidate)."""
    if not identity.whole(rec):
        return "identity_in_doubt"
    if identity.names(rec) & set(x["counted"]):
        return "already_counted"
    ctx = gains.context(rec)
    if ctx is None:
        return "context_unknown"
    if ctx != x["context"]:
        return "another_context"
    if (rec.get("trial") or {}).get("id"):
        return "controlled_trial"  # one of a controlled comparison belongs to it
    if gains.unstable(rec):
        return "changed_while_played"
    if not gains.power_fixed(rec):
        return "power_not_fixed"
    if performance.verdict(rec)["state"] == "unknown":
        return "no_verdict"
    if gains.print_of(rec) != x["prints"][side]:
        return "other_graphics"
    # today's print only knows of what the priority writes: the whole one says whether anything else moved
    start, end = ((rec.get(k) or {}).get("whole") for k in ("ctx0", "ctx1"))
    held = identity.compared(start, end)[0]
    if held != "same":
        return "graphics_unknown" if held is None else "changed_while_played"
    fits = {"same": True, "other": False, None: None}[identity.compared(x["whole"], start)[0]] if side == 0 else identity.is_the_change(x["whole"], start, x["moves"])[0]
    return None if fits else "graphics_unknown" if fits is None else "other_graphics"


def _sound(whole: dict | None, moves: list) -> bool:
    """The reference's whole print can be compared, and has every key that moves with the value it moves from."""
    return bool(moves) and identity.is_the_change(whole, whole, [{**m, "to": m["from"]} for m in moves]) == (False, "no_change")


def offer(id_: str, exp: dict, reference: dict, prints: list, whole: dict | None, files: dict, context: list, history: list = ()) -> dict | None:
    """What's noted when it's offered. exp: gains.propose()'s. reference: {key: value} of the keys it moves, as they are now: the last valid
    state. prints: [the reference's, the candidate's]. whole: identity.graphics() of the reference; sessions carry theirs in
    ctx0.whole and ctx1.whole (not in their gfx: today's verdicts compare all of it), and one without it is no evidence. None: with that
    print no session could ever count, and it isn't offered. files: {key: the file it's in}. history: earlier sessions, oldest first: the reference's are the last ones that
    count, however they went."""
    moves = [{"file": files.get(k), "key": k, "from": reference.get(k), "to": exp["to"]} for k in exp["keys"]]
    if not _sound(whole, moves):
        return None
    x = {"v": V, "id": id_, "state": "offered", "exp": copy.deepcopy(exp), "reference": {k: reference[k] for k in exp["keys"]}, "prints": list(prints), "whole": copy.deepcopy(whole),
         "moves": moves, "context": list(context),
         "sides": [[], []], "before": [], "counted": [], "thrown": [], "place": None, "paused": None, "gone": 0, "seen": None, "edited": [], "end": None}
    for r in history:
        r = _with_scene(r, None)
        if _why_not(x, r, 0) is None:
            x["sides"][0].append(r)
            x["counted"] = sorted({*x["counted"], *identity.names(r)})
    x["sides"][0] = x["sides"][0][-gains.MOST:]
    return x


def holds_learning(x: dict | None) -> bool:
    """Today's learning recommends nothing new meanwhile. Never for one that was only offered, nor once it ended."""
    return bool(x) and x.get("state") in OPEN


def _clock(x: dict, now: float) -> dict:
    """The time gone by with no progress. A date before the last one adds nothing, takes nothing, and is the one to count from."""
    seen = x["seen"]
    return {**x, "gone": x["gone"] + max(0, now - seen) if seen is not None else x["gone"], "seen": now}


def tick(x: dict, now: float) -> dict:
    """Time goes by, whatever it's paused for."""
    if x["state"] not in OPEN:
        return x
    x = _clock(_new(x), now)
    return _finish(x, "idle") if x["gone"] >= IDLE_S else x


def accept(x: dict, now: float, place: str | None = None) -> dict:
    """The player accepts it, naming a place or not. With one, the reference is played again too: its sessions from before have none."""
    if x["state"] != "offered":
        return x
    x = _new(x, state="accepted", gone=0, seen=now, place=(str(place).strip()[:80] or None) if place else None)
    if x["place"]:
        x["before"], x["sides"][0] = x["sides"][0], []
    return x


def withdraw(x: dict) -> dict | None:
    """Learning, or the player, does without an offer nobody accepted: nothing is left of it."""
    return None if x["state"] == "offered" else x


def may_apply(x: dict, now: float) -> bool:
    """The reference has the sessions it needs: the change can be offered to be applied now. To be asked before writing it."""
    x = tick(x, now)
    return x["state"] == "accepted" and not x["paused"] and len(x["sides"][0]) >= gains.NEED


def applied(x: dict, now: float) -> dict:
    """The player applied the change, and it was read back from the file. It's told, not asked (that's may_apply): paused meanwhile, with
    its time up or with no reference left, the change is in the file all the same, and going back has to be offered."""
    if x["state"] == "ended" and not x["end"]["applied"]:  # it ended while it was being written
        return _new(x, end={**x["end"], "applied": True})
    if x["state"] != "accepted":
        return x
    y = tick(x, now)
    if y["state"] == "ended":
        return {**y, "end": {**y["end"], "applied": True}}
    return _lost(_new(y, state="applied"))


def _lost(x: dict) -> dict:
    """With the change applied the reference isn't played any more: without the sessions it needs, it can't be concluded."""
    return _finish(x, "no_reference") if x["state"] == "applied" and len(x["sides"][0]) < gains.NEED else x


def stop(x: dict) -> dict:
    """The player stops it: learning is free at once, and what's left to offer is the same as in any other end."""
    return _finish(_new(x), "stopped") if x["state"] in OPEN else x


def seen_context(x: dict, ctx: list | None, now: float) -> dict:
    """What it would be played with now. Another version of the game ends it; anything else pauses it, till it's back."""
    x = tick(x, now)
    if x["state"] not in OPEN:
        return x
    if ctx is None:
        return _new(x, paused=["unknown"])
    if gains.build_of(ctx) != gains.build_of(x["context"]):
        return _finish(_new(x), "another_version")
    a, b = ([*c, *[None] * (len(FIELDS) - len(c))] for c in (x["context"], ctx))
    return _new(x, paused=[n for n, p, q in zip(FIELDS, a, b) if p != q] or None)


def session(x: dict, rec: dict, now: float, here: bool | None = None, since: bool = True) -> dict:
    """A session closed. here: the player says it was played at the place (True), that it wasn't (False), or nothing (None): only yes is
    yes. since: it was opened after what it's for (the acceptance, or the change applied and read back)."""
    x = tick(x, now)
    if x["state"] not in OPEN:
        return x
    x = _new(x)
    side = 1 if x["state"] == "applied" else 0
    ctx = gains.context(rec)
    if since and ctx is not None and gains.build_of(ctx) != gains.build_of(x["context"]):
        return _finish(x, "another_version")
    rec = _with_scene(rec, x["place"] if here is True else None)
    # one that counted and now is told to be half a session, or tells another story, doesn't count any more
    for rows in (*x["sides"], x["before"]):
        same = [r for r in rows if identity.names(r) & identity.names(rec)]
        if same and not identity.proving([*same, rec]):
            rows[:] = [r for r in rows if r not in same]
            x["thrown"].append({"names": sorted(set().union(*(identity.names(r) for r in same))), "why": "in_doubt_since"})
    if _lost(x)["state"] == "ended":
        return _lost(x)
    why = "opened_before" if not since else _why_not(x, rec, side) or ("enough" if len(x["sides"][side]) >= gains.MOST else None)
    if why:
        x["thrown"] = [*x["thrown"], {"names": sorted(identity.names(rec)), "why": why}][-20:]  # it's kept in the history; here, only why
        return x
    x["sides"][side].append(copy.deepcopy(rec))
    x["counted"] = sorted({*x["counted"], *identity.names(rec)})
    x.update(gone=0, paused=None)  # (it counted: it was played as it should)
    res = gains.compare(*x["sides"], prints=tuple(x["prints"]))
    if res.get("confidence") == "strong" and res["state"] in ("better", "worse", "same"):
        return _finish(x, "concluded")
    return _finish(x, "three_each") if all(len(s) >= gains.MOST for s in x["sides"]) else x


def edited(x: dict, keys) -> dict | None:
    """The player changed, captured or restored some settings by themselves. One of the experiment's ends it, and stays as they left it;
    if it was only offered, the offer is gone (None): it was made for other values."""
    mine = sorted(set(keys) & set(x["exp"]["keys"]))
    if not mine:
        return x
    if x["state"] == "offered":
        return None
    x = _new(x, edited=sorted({*x["edited"], *mine}))
    return _finish(x, "edited") if x["state"] in OPEN else x


def _finish(x: dict, why: str) -> dict:
    """The end: a conclusion only if it's strong; a hint, if there was something to compare; and nothing else."""
    was, res = x["state"], gains.compare(*x["sides"], prints=tuple(x["prints"]))
    strong = why == "concluded"
    said = {k: res[k] for k in ("state", "why", "confidence", "held", *gains.MEASURES) if k in res}
    # (with a place and too little played there, the reference's from before still say something, as a hint)
    if not strong and res["state"] in ("need_more", "incomparable") and x["before"]:
        old = gains.compare([_with_scene(r, None) for r in [*x["before"], *x["sides"][0]]][-gains.MOST:], [_with_scene(r, None) for r in x["sides"][1]], prints=tuple(x["prints"]))
        said = {k: old[k] for k in said.keys() | {"confidence", "held", *gains.MEASURES} if k in old} if old["state"] not in ("need_more", "incomparable") else said
    hint = None if strong or said["state"] in ("need_more", "incomparable") or why in ("another_version", "edited") else {**said, "confidence": "weak"}
    return {**x, "state": "ended", "paused": None, "end": {"why": why, "applied": was == "applied", "result": said if strong else None, "hint": hint}}


def outcome(x: dict, values: dict | None = None) -> dict:
    """What comes of it → {"holds_learning", "writes": always none, "conclusion", "hint", "offers": [what the player may accept]}.
    values: {key: value} in the file now. "back": {key: the last valid value}. "mine": keeping it as the player's own. "keep": what a
    strong conclusion found worth it. The keys that move together are one setting: with one of them edited, or with another value,
    they're all as the player or the game wants them ("left"), and nothing is offered: half of a pair is nobody's choice."""
    out = {"holds_learning": holds_learning(x), "writes": [], "conclusion": None, "hint": None, "offers": []}
    end = x.get("end")
    if not end:
        return out
    out.update(conclusion=end["result"], hint=end["hint"])
    if not end["applied"] or values is None:
        return out
    exp, to = x["exp"], x["exp"]["to"]
    if not all(k not in x["edited"] and k in values and gains.optimal._norm(values[k]) == gains.optimal._norm(to) for k in exp["keys"]):
        return {**out, "left": list(exp["keys"])}
    there = {k: to for k in exp["keys"]}
    if end["result"] and gains.after(exp, end["result"], x["reference"])["do"] == "keep":
        out["offers"].append({"do": "keep", "values": there})
    else:
        out["offers"] += [{"do": "back", "values": dict(x["reference"])}, {"do": "mine", "values": there}]
        out["at_goal"] = False  # till one of them is chosen, it's played with other graphics than the priority's: nothing's learned from it
    return out


def remember(notes: dict, x: dict) -> dict:
    """What's known of each setting, with this one's conclusion if it's strong. A hint goes nowhere near it: it doesn't put a candidate
    before another, nor takes one for seen."""
    end = x.get("end") or {}
    if not end.get("result"):
        return copy.deepcopy(notes or {})
    return gains.conclude(notes, x["exp"], {**end["result"], "ids": [[gains.id_of(r) for r in s] for s in x["sides"]], "sessions": [len(s) for s in x["sides"]]}, x["context"])


def _time(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _all(v, kind) -> bool:
    return isinstance(v, list) and all(isinstance(e, kind) for e in v)


def read(d) -> dict | None:
    """What was noted, if it can be gone on with: another shape, or damaged, and it's as if there were none. A damaged one may never hold
    learning: a time that can't be counted would never be up."""
    try:
        exp, state = d["exp"], d["state"]
        ok = d["v"] == V and isinstance(d["id"], str) and state in ("offered", *OPEN, "ended") and _all(exp["keys"], str) and bool(exp["keys"]) and "to" in exp \
            and isinstance(d["reference"], dict) and set(exp["keys"]) == set(d["reference"]) and len(d["prints"]) == 2 and _all(d["prints"], str) \
            and (d["whole"] is None or isinstance(d["whole"], dict)) and _all(d["moves"], dict) and {m["key"] for m in d["moves"]} == set(exp["keys"]) \
            and isinstance(d["context"], list) and len(d["context"]) > gains.VERSION and len(d["sides"]) == 2 and all(_all(s, dict) for s in (*d["sides"], d["before"], d["thrown"])) \
            and _all(d["counted"], str) and _all(d["edited"], str) and (d["place"] is None or isinstance(d["place"], str)) and (d["paused"] is None or _all(d["paused"], str)) \
            and _time(d["gone"]) and d["gone"] >= 0 and (_time(d["seen"]) or state == "offered" and d["seen"] is None)
        end = d["end"]
        ok = ok and (end is None if state != "ended" else isinstance(end["why"], str) and isinstance(end["applied"], bool) and all(end[k] is None or isinstance(end[k], dict) for k in ("result", "hint")))
        if not ok or not _sound(d["whole"], d["moves"]) or end and end["result"] and end["result"]["confidence"] != "strong":
            return None
        # and all that's asked of it can be answered
        gains.compare(*d["sides"], prints=tuple(d["prints"]))
        for y in (d, _finish(d, "stopped")):
            outcome(y, {k: exp["to"] for k in exp["keys"]})
            remember({}, y)
        gains.conclude({}, exp, {"state": "same", "why": None}, d["context"])
        gains.after(exp, {"state": "same", "why": None, "confidence": "strong"}, d["reference"])
        return copy.deepcopy(d)
    except (KeyError, TypeError, IndexError, AttributeError, ValueError, OverflowError):
        return None
