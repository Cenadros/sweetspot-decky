"""An experiment's life, from its offer to its end (plan block 06, docs/design/b06/INTEGRATION.md). Pure and only simulated: nothing calls
it. Each function takes what's noted and what happened, and gives back what would be noted. None writes a setting, a limit nor a file, and
none asks for it: what's left for the player to accept comes out as an offer (outcome).

offered → accepted → applied → ended, and "paused" besides, with why. Only from accepted to the end does it hold today's learning."""
import copy
import hashlib
import json
import math

from . import gains, identity, performance

V = 1
OPEN = ("accepted", "applied")
IDLE_S = 14 * 24 * 3600  # with no comparable progress
LAST = 20  # of what was left out, why
FIELDS = ("build", "goal", "target", "fps_limit", "plugged", "power_source", "power_limit", "graphics_state", "device", "screen", "size", "version", "frame_generation")
ENDS = ("concluded", "three_each", "three_after", "idle", "no_reference", "stopped", "edited", "another_version", "damaged")
FIXED = ("v", "id", "exp", "reference", "prints", "whole", "moves", "context")  # never changes from the offer on


def _new(x: dict, **k) -> dict:
    return {**copy.deepcopy(x), **k}


def _with_scene(rec: dict, place: str | None) -> dict:
    """The record with the place the player confirmed for it, or with none: not another's nor one it brought from elsewhere."""
    trial = {k: v for k, v in (rec.get("trial") or {}).items() if k != "scene"}
    if place:
        trial["scene"] = place
    return {**{k: v for k, v in rec.items() if k != "trial"}, **({"trial": trial} if trial else {})}


def _why_not(x: dict, rec: dict, side: int) -> str | None:
    """Why a session, by itself, doesn't count for a side (0, the reference; 1, the candidate)."""
    if not identity.whole(rec):
        return "identity_in_doubt"
    if ((rec.get("ctx0") or {}).get("where") or {}).get("device") == identity.UNKNOWN and not isinstance(rec["id"].get("install") if isinstance(rec.get("id"), dict) else None, str):
        return "another_install"  # (whose it is, is looked at as it comes in: identity.ours)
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


def _seal(x: dict) -> str:
    """Of what never changes: told at once if any of it was damaged."""
    return hashlib.sha256(json.dumps({k: x[k] for k in FIXED}, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _noted(x: dict, rec: dict) -> int | None:
    """Where a session that counts is among the known records (the place is told apart: it's the player's word, not the record's)."""
    def bare(b: dict) -> str:
        return _text({k: v for k, v in b.items() if k != "trial"})
    me = bare(identity.brief(rec))
    return next((n for n, b in enumerate(x["known"]) if bare(b) == me), None)


def offer(id_: str, exp: dict, reference: dict, prints: list, whole: dict | None, files: dict, context: list, history: list = (), mark: str | None = None) -> dict | None:
    """What's noted when it's offered. exp: gains.propose()'s. reference: {key: value} of the keys it moves, as they are now: the last valid
    state. prints: [the reference's, the candidate's]. whole: identity.graphics() of the reference; sessions carry theirs in
    ctx0.whole and ctx1.whole (not in their gfx: today's verdicts compare all of it), and one without it is no evidence. None: with that
    print no session could ever count, and it isn't offered. files: {key: the file it's in}. mark: this installation's: on a console nobody knows, only its own sessions count (identity.ours). history: earlier sessions, oldest first: the reference's are the last ones that
    count, however they went."""
    moves = [{"file": files.get(k), "key": k, "from": reference.get(k), "to": exp["to"]} for k in exp["keys"]]
    if not _sound(whole, moves):
        return None
    x = {"v": V, "id": id_, "state": "offered", "exp": copy.deepcopy(exp), "reference": {k: reference[k] for k in exp["keys"]}, "prints": list(prints), "whole": copy.deepcopy(whole),
         "moves": moves, "context": list(context),
         "sides": [[], []], "before": [], "known": [], "thrown": [], "place": None, "paused": None, "gone": 0, "seen": None, "edited": [], "end": None}
    # which are one session, and which of them prove something, is seen in all of it; only then, the last ones
    history = list(history)
    x["known"] = list({_text(b): b for b in map(identity.brief, history)}.values())  # (as it's written: 20 and 20.0 give a session two names)
    fit = [_with_scene(history[n], None) for n in identity.proving(history)]
    x["sides"][0] = copy.deepcopy([r for r in fit if identity.ours(r, mark) and _why_not(x, r, 0) is None][-gains.MOST:])
    x["seal"] = _seal(x)
    if identity.UNKNOWN in x["context"][FIELDS.index("device"):][:1] and identity.is_mark(mark):
        x["of"] = identity.sealed(mark, x["seal"])
    return x if read(x) else None  # (what couldn't be read back would hold learning for nothing)


def own(x: dict, mark: str | None) -> bool:
    """It's this installation's, by its own seal and by that of each session it goes by (identity.foreign)."""
    if x["context"][FIELDS.index("device")] == identity.UNKNOWN and not (identity.is_mark(mark) and x.get("of") == identity.sealed(mark, x["seal"])):
        return False
    return not any(identity.foreign(r, mark) for rows in (*x["sides"], x["before"]) for r in rows)


def resume(d, mark: str | None = None) -> dict | None:
    """What was noted, to go on with it: read(), and that it's this installation's. mark: its own. Another's (its data was brought here, or the mark is another since) isn't
    gone on with, nor is anything concluded from it: if its change was applied, only the way back is left, as with a damaged one; if not, nothing. With no mark to tell by it's the same, for now: what's noted isn't to be written over then."""
    x = read(d)
    return x if x is None or own(x, mark) else _try(_way_back, x)


def left_of(x: dict) -> dict | None:
    """What's left of one that isn't gone on with here: only the way back, if its change was applied."""
    return _try(_way_back, x)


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


def may_apply(x: dict, now: float, mark: str | None = None) -> bool:
    """The reference has the sessions it needs: the change can be offered to be applied now. To be asked before writing it, and all
    that's noted is looked at again."""
    noted = resume(x, mark)
    if noted is None or noted["state"] != x["state"]:
        return False
    x = tick(x, now)
    return x["state"] == "accepted" and not x["paused"] and len(x["sides"][0]) >= gains.NEED


def applied(x: dict, now: float, mark: str | None = None) -> dict:
    """The player applied the change, and it was read back from the file. It's told, not asked (that's may_apply): paused meanwhile, with
    its time up or with no reference left, the change is in the file all the same, and going back has to be offered."""
    if x["state"] == "ended" and not x["end"]["applied"]:  # it ended while it was being written
        return _new(x, end={**x["end"], "applied": True})
    if x["state"] != "accepted":
        return x
    y = tick(x, now)
    if y["state"] == "ended":
        return {**y, "end": {**y["end"], "applied": True}}
    y = _new(y, state="applied")
    return _settle(y) if own(y, mark) else _way_back(y) or y


def _settle(x: dict) -> dict:
    """Ends it if there's nothing more to wait for: a strong conclusion, three with the change, or a reference that fell short. Once the
    change is applied the reference isn't played any more: with two of it, waiting for its third would only be waiting for the time to run out."""
    if x["state"] != "applied":
        return x
    if len(x["sides"][0]) < gains.NEED:
        return _finish(x, "no_reference")
    res = gains.compare(*x["sides"], prints=tuple(x["prints"]))
    if res.get("confidence") == "strong" and res["state"] in ("better", "worse", "same"):
        return _finish(x, "concluded")
    a, b = map(len, x["sides"])
    return x if b < gains.MOST else _finish(x, "three_each" if a >= gains.MOST else "three_after")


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


def session(x: dict, rec: dict, now: float, here: bool | None = None, since: bool = True, mark: str | None = None) -> dict | None:
    """A session closed. mark: this installation's, as in resume(): another's test isn't gone on with, and another's session neither counts, ends it nor pauses it. here: the player says it was played at the place (True), that it wasn't (False), or nothing (None): only yes is
    yes. since: it was opened after what it's for (the acceptance, or the change applied and read back)."""
    x = tick(x, now)
    if x["state"] not in OPEN:
        return x
    if not own(x, mark):
        return resume(x, mark) if identity.is_mark(mark) else x  # (with no mark to tell by, nothing moves)
    x, foreign = _new(x), identity.foreign(rec, mark)
    side = 1 if x["state"] == "applied" else 0
    ctx = gains.context(rec)
    if since and not foreign and ctx is not None and gains.build_of(ctx) != gains.build_of(x["context"]):
        return _finish(x, "another_version")
    # the same question as when it was offered, over all that's known and this one: which are one session, and which prove something
    me = identity.brief(rec)
    at = next((n for n, b in enumerate(x["known"]) if _text(b) == _text(me)), None)
    again = at is not None
    if not again:
        at = len(x["known"])
        x["known"].append(me)
    group = {n: s for s in identity.sessions(x["known"]) for n in s["rows"]}
    mine = group[at]
    counted = False
    for rows in (*x["sides"], x["before"]):
        for r in list(rows):
            s = group[_noted(x, r)]
            counted = counted or s is mine
            if s["why"]:  # it's told now to be half a session, or another story (two that counted are, if they turn out to be one)
                rows[:] = [o for o in rows if o is not r]
                x["thrown"].append({"names": sorted(identity.names(r)), "why": "in_doubt_since"})
    # (a copy with no context couldn't have counted: it may come before its session)
    again = again or any(x["known"][n].get("ctx0") is not None for n in mine["rows"] if n != at)
    rec = _with_scene(rec, x["place"] if here is True else None)
    why = "another_install" if foreign else "opened_before" if not since else mine["why"] or ("already_counted" if counted else "already_seen" if again else None) \
        or _why_not(x, rec, side) or ("enough" if len(x["sides"][side]) >= gains.MOST else None)
    if why:
        x["thrown"].append({"names": sorted(identity.names(rec)), "why": why})  # it's kept in the history; here, only why
    else:
        x["sides"][side].append(copy.deepcopy(rec))
        x.update(gone=0, paused=None)  # (it counted: it was played as it should)
    x["thrown"] = x["thrown"][-LAST:]
    return _settle(x)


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


def _judge(x: dict, why: str) -> tuple:
    """(the conclusion, only if it's strong; the hint, if there was something to compare), from the sessions it has."""
    res = gains.compare(*x["sides"], prints=tuple(x["prints"]))
    said = {k: res[k] for k in ("state", "why", "confidence", "held", *gains.MEASURES) if k in res}
    if why == "concluded":
        return said, None
    if why == "three_after" and res["state"] == "need_more" and res["why"] != "two_of_each":
        said["state"] = "unclear"  # it'd ask for one more of the reference, and there won't be any: they don't agree, and that's all that's known
    # (with a place and too little played there, the reference's from before still say something, as a hint)
    if res["state"] in ("need_more", "incomparable") and x["before"]:
        old = gains.compare([_with_scene(r, None) for r in [*x["before"], *x["sides"][0]]][-gains.MOST:], [_with_scene(r, None) for r in x["sides"][1]], prints=tuple(x["prints"]))
        said = {k: old[k] for k in said.keys() | {"confidence", "held", *gains.MEASURES} if k in old} if old["state"] not in ("need_more", "incomparable") else said
    return None, None if said["state"] in ("need_more", "incomparable") or why in ("another_version", "edited") else {**said, "confidence": "weak"}


def _finish(x: dict, why: str) -> dict:
    """The end, with what comes out of its sessions and nothing else."""
    result, hint = _judge(x, why)
    return {**x, "state": "ended", "paused": None, "end": {"why": why, "applied": x["state"] == "applied", "result": result, "hint": hint}}


def outcome(x: dict, values: dict | None = None) -> dict:
    """What comes of it → {"holds_learning", "writes": always none, "conclusion", "hint", "offers": [what the player may accept]}.
    values: {key: value} in the file now. "back": {key: the last valid value}. "mine": keeping it as the player's own. "keep": what a
    strong conclusion found worth it. The keys that move together are one setting: with one of them edited, or with another value,
    they're all as the player or the game wants them ("left"), and nothing is offered: half of a pair is nobody's choice.
    Going back is always there with the change in the file, a confirmed gain included: how it looks is the player's to judge."""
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
    there, back = {k: to for k in exp["keys"]}, {"do": "back", "values": dict(x["reference"])}
    worth = end["result"] and gains.after(exp, end["result"], x["reference"])["do"] == "keep"
    out["offers"] = [{"do": "keep", "values": there}, back] if worth else [back, {"do": "mine", "values": there}]
    out["at_goal"] = False  # it holds nothing back any more; but till one is chosen the file isn't the priority's, and today's learning takes no lesson from that
    return out


def remember(notes: dict, x: dict, mark: str | None = None) -> dict:
    """What's known of each setting, with this one's conclusion if it's strong. A hint goes nowhere near it: it doesn't put a candidate
    before another, nor takes one for seen. mark: this installation's: another's test teaches nothing here, and on a console nobody knows what's learned is kept as its own (gains.key_of)."""
    end = x.get("end") or {}
    if not end.get("result") or not own(x, mark):
        return copy.deepcopy(notes or {})
    return gains.conclude(notes, x["exp"], {**end["result"], "ids": [[gains.id_of(r) for r in s] for s in x["sides"]], "sessions": [len(s) for s in x["sides"]]}, x["context"], mark)


def _time(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _all(v, kind) -> bool:
    return isinstance(v, list) and all(isinstance(e, kind) for e in v)


def _shaped(d: dict) -> bool:
    """Every field is there and is what it should be."""
    exp, state, end = d["exp"], d["state"], d["end"]
    return d["v"] == V and isinstance(d["id"], str) and state in ("offered", *OPEN, "ended") and isinstance(d["seal"], str) and _all(exp["keys"], str) and bool(exp["keys"]) \
        and isinstance(exp["values"], dict) and isinstance(d["reference"], dict) and _all(d["prints"], str) and len(d["prints"]) == 2 and isinstance(d["whole"], dict) and _all(d["moves"], dict) \
        and isinstance(d["context"], list) and len(d["context"]) > gains.VERSION and isinstance(d["sides"], list) and len(d["sides"]) == 2 and all(_all(s, dict) for s in (*d["sides"], d["before"])) \
        and _all(d["known"], dict) and all(d["known"]) and _all(d["thrown"], dict) and len(d["thrown"]) <= LAST \
        and all(_all(w["names"], str) and isinstance(w["why"], str) for w in d["thrown"]) and _all(d["edited"], str) and (d["place"] is None or isinstance(d["place"], str) and bool(d["place"].strip())) \
        and (d["paused"] is None or _all(d["paused"], str) and bool(d["paused"]) and set(d["paused"]) <= {*FIELDS, "unknown"}) and _time(d["gone"]) and d["gone"] >= 0 \
        and (_time(d["seen"]) or state == "offered" and d["seen"] is None) \
        and (end is None if state != "ended" else end["why"] in ENDS and isinstance(end["applied"], bool) and all(end[k] is None or isinstance(end[k], dict) for k in ("result", "hint")))


def _one_change(d: dict) -> bool:
    """The change, the last valid state, what moves and the prints say the same, and nothing of it was touched since the offer."""
    exp, ref, same = d["exp"], d["reference"], lambda a, b: gains.optimal._norm(a) == gains.optimal._norm(b)
    keys = exp["keys"]
    return d["seal"] == _seal(d) and len(set(keys)) == len(keys) and exp["key"] in keys and set(ref) == set(keys) and [m["key"] for m in d["moves"]] == keys and exp["dir"] in ("up", "down") \
        and all(same(ref[k], exp["from"]) and same(m["from"], ref[k]) and same(m["to"], exp["to"]) and same(exp["values"][k], exp["to"]) for k, m in zip(keys, d["moves"])) \
        and not same(exp["from"], exp["to"]) and d["prints"][0] != d["prints"][1] \
        and exp["config"] == gains.fingerprint(exp["values"]) and exp["reference"] == gains.fingerprint({**exp["values"], **ref})


def _backed(d: dict) -> bool:
    """Each session noted counts by itself for the side it's on, at the place that was confirmed, once, and is among the known ones."""
    a, b = d["sides"]
    every = [*d["before"], *a, *b]
    group = {n: g for g, s in enumerate(identity.sessions(d["known"])) if s["why"] is None for n in s["rows"]}
    where = [group.get(_noted(d, r)) for r in every]
    return all(len(s) <= gains.MOST for s in (a, b, d["before"])) and all(_why_not(d, r, side) is None for side, rows in ((0, d["before"]), (0, a), (1, b)) for r in rows) \
        and None not in where and len(set(where)) == len(every) \
        and all((r.get("trial") or {}).get("scene") in (None, d["place"]) for r in (*a, *b)) and all((r.get("trial") or {}).get("scene") is None for r in d["before"])


def _where_it_is(d: dict) -> bool:
    """Its state is the one its sessions, its time and its end lead to, and what's concluded comes out of them again."""
    (a, b), state, end = d["sides"], d["state"], d["end"]
    if d["before"] and not d["place"] or d["edited"] and (state != "ended" or not set(d["edited"]) <= set(d["exp"]["keys"])):
        return False
    if state == "offered":
        return not b and not d["place"] and not d["paused"] and not d["gone"] and d["seen"] is None
    if state in OPEN:
        return (state == "applied" or not b) and d["gone"] < IDLE_S and _settle(d)["state"] == state
    why, there = end["why"], end["applied"]
    if why == "damaged":
        return there and not (a or b or d["before"] or d["known"] or d["place"] or d["paused"] or end["result"] or end["hint"])
    fits = {"concluded": there and _settle({**d, "state": "applied"})["end"]["why"] == "concluded" if why == "concluded" else True, "three_each": there and len(a) == len(b) == gains.MOST,
            "three_after": _settle({**d, "state": "applied"})["end"]["why"] == why if why == "three_after" else True,
            "no_reference": there and len(a) < gains.NEED, "idle": d["gone"] >= IDLE_S, "edited": bool(d["edited"])}
    return fits.get(why, True) and (there or not b) and d["paused"] is None and _text({"result": end["result"], "hint": end["hint"]}) == _text(dict(zip(("result", "hint"), _judge(d, why))))


def _text(v) -> str:
    return json.dumps(v, sort_keys=True)


def _way_back(d: dict) -> dict | None:
    """What's left of a note with something in it that doesn't hold, or that today's rules judge in another way, when the change is in the
    file: it's over, with nothing concluded, but the last valid state is as it was noted, and going back can still be offered."""
    end = d.get("end") if isinstance(d.get("end"), dict) else {}
    if d["state"] != "applied" and not (d["state"] == "ended" and end.get("applied") is True):
        return None
    keys, was = d["exp"]["keys"], d.get("edited")
    known = _all(was, str) and set(was) <= set(keys) and (was or d["state"] == "applied" or end.get("why") in ENDS and end["why"] != "edited")  # (if it can't be told what was edited, all of it may have been)
    y = {**{k: d[k] for k in (*FIXED, "seal")}, **({"of": d["of"]} if isinstance(d.get("of"), str) else {}), "state": "ended", "sides": [[], []], "before": [], "known": [], "thrown": [], "place": None, "paused": None, "gone": 0, "seen": 0,
         "edited": sorted(set(was if known else keys)), "end": {"why": "damaged", "applied": True, "result": None, "hint": None}}
    return copy.deepcopy(y) if _shaped(y) and _one_change(y) and _where_it_is(y) else None


def _up_to_date(d: dict) -> dict:
    """One noted as still open by an earlier version, that waited for a third of the reference that couldn't come: it's over, as it would be
    if its last session closed now. Whatever else is wrong with it is looked at afterwards, as in any other."""
    a, b = map(len, d["sides"])
    return _settle(d) if d["state"] == "applied" and gains.NEED <= a < gains.MOST <= b and d["gone"] < IDLE_S and not d["edited"] else d


def _try(f, d) -> bool | dict | None:
    try:
        return f(d)
    except (KeyError, TypeError, IndexError, AttributeError, ValueError, OverflowError):
        return None


def read(d) -> dict | None:
    """What was noted, if it can be gone on with: another shape, damaged, or with parts that don't agree, and it's as if there were none.
    Nothing it says is taken for good: its sessions are judged again, and so is what was concluded from them. A damaged one may never hold
    learning, let a change be applied, nor offer going back to what never was. If the change was applied and what it was is still told
    for sure, only that is left, ended ("damaged"): the way back isn't lost with the rest."""
    if not isinstance(d, dict):
        return None
    d = _try(_up_to_date, d) or d
    over = isinstance(d.get("end"), dict) and d["end"].get("why") == "damaged"
    if _try(lambda d: _shaped(d) and _one_change(d) and _where_it_is(d) and (over or _sound(d["whole"], d["moves"]) and _backed(d)), d):
        return copy.deepcopy(d)
    return _try(_way_back, d)
