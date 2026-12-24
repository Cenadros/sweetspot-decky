"""Watching, simulated (plan block 06, docs/design/b06/INTEGRATION.md, step 2): with each session that closes, what block 06 would offer and
conclude, next to what today's learning (learn.decide) says of the same sessions. Pure, and nothing calls it: it writes nothing, asks for
nothing and doesn't change today's answer. What's noted is only its own (JSON), given back and never kept.

Nobody accepts anything here. If the player ends up playing with the very change block 06 would have offered, because today's learning said
it too or by themselves, that's followed as if it had been accepted, to see what it would conclude. Nobody is asked for the place, so
all that comes out is a hint."""
import copy
import json

from . import evidence, experiment, gains, identity, learn, optimal

V = 1
KEEP = 20  # sessions it looks back at, whole
KNOWN = 300  # and, only to tell whether one was already seen, in short (identity.brief)
VOTES = 8  # as main.py
UP_FOR = ("equilibrado", "calidad")  # where room to spare goes to the image


def _same(a, b) -> bool:
    return optimal._norm(a) == optimal._norm(b)


def table(rows: list, values: dict, fixed=()) -> list:
    """gains.propose()'s rows as learn.decide() takes them, the most expensive first: without what the player set nor what can't be moved."""
    out = []
    for r in sorted((r for r in rows if r["category"] in optimal.COST_ORDER), key=lambda r: optimal.COST_ORDER.index(r["category"])):
        v = values.get(r["key"])
        down, up = (optimal.shift(r.get("scale"), v, n) if v is not None else None for n in (-1, 1))
        if r["key"] not in fixed and down is not None and up is not None:
            out.append({"key": r["key"], "category": r["category"], "lowest": _same(down, v), "highest": _same(up, v), "cap": bool(r.get("cap"))})
    return out


LEARNED = ("floor", "last_raised", "last_lowered", "undo_first", "no_raise")  # of "limits": what today's learning had recommended, or left out


def sign_learned(limits: dict, mark: str | None) -> dict:
    """limits, with what was learned here signed as this installation's: for whoever keeps it, as it's learned. Another dict."""
    out = {k: v for k, v in limits.items() if k != "of"}
    return {**out, "of": identity.signed(mark, "learned", [out.get(k) for k in LEARNED])} if identity.is_mark(mark) else out


def learned(game: dict, device: str | None) -> dict:
    """The game with its "limits" as they can be gone by: on a console nobody knows, what was recommended only if it's signed by this installation. What the console takes is
    of the console, and stays. The settings in "no_raise" (raised once, and it didn't hold) are at their most: a row's own "cap" is only what its menu or its table says."""
    limits, mark = game.get("limits") or {}, game.get("mark")
    if device == identity.UNKNOWN and not (identity.is_mark(mark) and limits.get("of") == identity.signed(mark, "learned", [limits.get(k) for k in LEARNED])):
        limits = {k: v for k, v in limits.items() if k not in LEARNED}
    no = limits.get("no_raise") or ()
    return {**game, "limits": limits, "rows": [{**r, "cap": True} if r["key"] in no else r for r in game["rows"]]}


def new() -> dict:
    return {"v": V, "rows": [], "known": [], "entries": {}, "notes": {}, "following": None}


def _today(s: dict, rec: dict, game: dict) -> tuple:
    """(how the session is classified, the last two votes played alike, what learn.decide says), by what main.py's _learn_from would give it:
    only from a session it learns from, with the votes kept apart by priority, target, screen, resolution and charger, that another
    version of the game starts over. Its check of the first step and its way back from what it spent aren't here."""
    ev, where = rec.get("ev") or {}, evidence.context(rec)
    if where is None or not rec.get("opt") or not (ev.get("graphics") or {}).get("ok"):
        return None, None, None
    of = [rec["opt"], rec.get("target"), where]
    if identity._where(rec) == identity.UNKNOWN:
        of.append(identity.signed(game["mark"], "votes", of))  # each installation's are its own (only its own sessions get here)
    e = s["entries"].setdefault(json.dumps(of), {"votes": [], "settled": None, "build": None})
    ver = evidence.version(rec)
    if e["build"] is not None and e["build"] != ver:
        e.update(votes=[], settled=None)
    e["build"] = ver
    limits, limit, power = game.get("limits") or {}, rec.get("limit"), bool((ev.get("power") or {}).get("ok"))
    kind = learn.classify(rec if power else {**rec, "w": None}, rec.get("target"), limit if power else None, limits.get("max_w"))
    if not kind:
        return None, None, None
    sig = json.loads(json.dumps(evidence.same_config(rec)))
    e["votes"] = [*e["votes"], {"kind": kind, "power": power, "as": sig}][-VOTES:]
    votes = [v for v in e["votes"] if v["as"] == sig] if sig else e["votes"][-1:]  # (not knowing how it was played, it agrees with none)
    kinds = [v["kind"] for v in votes]
    pair = kinds[-2:] if len(kinds) >= 2 else None
    if e["settled"] is not None:
        if e["settled"] == sig and not learn.broke(kinds):
            return kind, pair, None
        e["settled"] = None
    d = learn.decide(kinds, {**limits, "limit": limit, "rows": table(game["rows"], game["values"], game.get("fixed") or ()), "priority": game["goal"], "power": len(votes) >= 2 and all(v["power"] for v in votes[-2:])})
    if not d:
        return kind, pair, None
    if d["kind"] == "settled":
        e["settled"] = sig
        return kind, pair, d
    spends = d["kind"] == "power" and d["watts"] < (limit or 0) or d["kind"] == "gfx" and d["steps"] > 0
    if spends and not evidence.certain(sig):
        return kind, pair, None
    e["votes"] = []
    return kind, pair, d


def _way(pair: list | None, goal: str) -> str | None:
    """Which way block 06 would try a setting: the same two agreeing sessions as today."""
    if pair and all(k in ("gpu", "gpu_far") for k in pair):
        return "down"
    return "up" if pair == ["spare", "spare"] and goal in UP_FOR else None


def _noted(exp: dict, game: dict, ctx: list, rows: list) -> dict | None:
    return experiment.offer("watched", exp, game["values"], [gains.fingerprint(game["values"]), exp["config"]], game.get("whole"), game.get("files") or {}, ctx, rows, game.get("mark"))


def _offer(s: dict, rec: dict, game: dict, way: str) -> tuple:
    """(what would be offered, as noted; why nothing would)."""
    ctx = gains.context(rec)
    if ctx is None:
        return None, "context_unknown"
    if way == "up" and not evidence.certain(evidence.same_config(rec)):
        return None, "resolution_unknown"  # as today (block 03): no margin is spent on sessions that may not have been drawn alike
    exp = gains.propose(game["rows"], game["values"], s["notes"], ctx, dir=way, fixed=game.get("fixed") or (), limit=rec.get("limit"), hidden=game.get("hidden") or (), mark=game.get("mark"))
    if not exp:
        return None, "nothing_to_try"
    x = _noted(exp, game, ctx, s["rows"])
    if x is None:
        return None, "graphics_unknown"
    return (x, None) if len(x["sides"][0]) >= gains.NEED else (None, "reference_short")


def _moves(today: dict | None, game: dict) -> dict:
    """{key: value} the file would have by today's answer, as the plugin works it out: its steps on the setting's own scale, that stop at
    its ends, and the same value for the keys that go with it, but for those the player set. Nothing, if it's about something else or it'd stay as it is."""
    r = next((r for r in game["rows"] if today and today["kind"] == "gfx" and r["key"] == today["key"]), None)
    now = game["values"].get(r["key"]) if r else None
    to = optimal.shift(r.get("scale"), now, today["steps"]) if now is not None else None
    return {} if to is None or _same(to, now) else {k: to for k in (r["key"], *(r.get("also") or [])) if k not in (game.get("fixed") or ())}


def _follow(x: dict, rec: dict, game: dict, now: float, rows: list, news: bool) -> dict | None:
    """What was offered, a session later. Followed only if it was played with that change; let go if with anything else. Till then, one more
    session as it was is one more to compare with. What the player sets by themselves is theirs from then on, also at the very same value, and
    by any of the keys that go together: that's looked at before anything else, its time included.
    news: it's a session that hadn't been seen, with how it was played. If not (its copy, or the same one again), it says nothing of how it's
    played now: only whether the ones it was built on still hold."""
    theirs = [k for k in x["exp"]["keys"] if k in (game.get("fixed") or ())]
    if theirs:
        return experiment.edited(x, theirs)
    if x["state"] == "offered":
        on = gains.print_of(rec) if news else x["prints"][0]
        if on != x["prints"][1]:
            # it goes on if it was played as it was offered from, and the file is still like that or has the very change it's waiting for
            if on != x["prints"][0] or gains.fingerprint(game["values"]) not in x["prints"]:
                return experiment.withdraw(x)
            y = _noted(x["exp"], {"mark": game.get("mark"), "values": {**game["values"], **x["reference"]}, "whole": x["whole"], "files": {m["key"]: m["file"] for m in x["moves"]}}, x["context"], rows)
            return y if y and len(y["sides"][0]) >= gains.NEED else experiment.withdraw(x)
        x = experiment.accept(x, now)
        if not experiment.may_apply(x, now, game.get("mark")):
            return None
        x = experiment.applied(x, now, game.get("mark"))
    moved = [k for k in x["exp"]["keys"] if not _same(game["values"].get(k), x["exp"]["to"])]
    if moved:
        return experiment.edited(x, moved)
    return experiment.session(experiment.seen_context(x, gains.context(rec), now), rec, now, mark=game.get("mark")) if news else experiment.session(x, rec, now, since=False, mark=game.get("mark"))


def _beside(today: dict | None, moves: dict, offer: dict | None, open_: bool) -> str:
    """How both answers are to each other, by what the file would end up with. waits: with one accepted, today's learning would be on hold, and it had something to say."""
    if open_:
        return "waits" if today and today["kind"] != "settled" else "none"
    if moves and offer:
        if {k: optimal._norm(v) for k, v in moves.items()} == {k: optimal._norm(v) for k, v in offer["moves"].items()}:
            return "same"
        return "another_step" if set(moves) == set(offer["moves"]) and (today["steps"] > 0) == (offer["dir"] == "up") else "another"
    return "only_06" if offer else "only_today" if today and today["kind"] != "settled" else "none"


def look(seen: dict | None, rec: dict, game: dict, now: float) -> tuple:
    """A session closed → (what's noted, the report). game: what's in the game's files now, and what's known of it: {"goal", "values":
    {key: value}, "whole": identity.graphics() of them, "files": {key: file}, "mark": this installation's (identity.ours), "rows": gains.propose()'s, "limits": learn.decide()'s
    min_w, max_w, step_w, fps_lower and what's been learned (LEARNED, with sign_learned's "of"; the limit is the session's), "fixed", "hidden"}.
    Report: {"kind", "today": learn.decide()'s, "today_moves": {key: value} it'd leave in the file, "offer": {"key", "from", "to", "dir",
    "hypothesis", "hint", "moves"} | None, "no_offer": why, "beside": None (not counted) | "same" | "another_step" (the same
    setting and way, and not the same value) | "another" | "only_today" | "only_06" | "waits" | "none", "counted": it's a session, with how it was played, that hadn't been seen (the only ones that vote and are
    compared), "following": the state of the one followed, "concluded": None | {"why",
    "result", "hint", "offers"}, "repeated": it's a session already seen, "writes": always none}, and "aside", only if there's any: [what can be offered to go
    back from a change that was being followed on another installation, and is in the file]."""
    if read(seen):
        try:
            return _look(copy.deepcopy(seen), rec, game, now)
        except (KeyError, TypeError, AttributeError, ValueError, IndexError):
            pass  # what was noted is damaged inside: it starts again, as it was only watching
    return _look(new(), rec, game, now)


def _here(x: dict, where: str, mark: str | None) -> bool:
    """Whether what's followed is of the console it's being played on. Between two known ones it's their context that says so, as ever; a known one and
    one nobody knows are two; and among these, by the mark. where: the session's."""
    return (where == identity.UNKNOWN) == (x["context"][gains.DEVICE] == identity.UNKNOWN) and experiment.own(x, mark)


def _back(x: dict, values: dict) -> list:
    """What's left to offer of one that isn't of this console."""
    y = experiment.left_of(x)
    return experiment.outcome(y, values)["offers"] if y else []


def _look(s: dict, rec: dict, game: dict, now: float) -> tuple:
    out = {"kind": None, "today": None, "today_moves": {}, "offer": None, "no_offer": None, "beside": None, "following": None, "concluded": None, "repeated": False, "counted": False, "writes": []}
    game = learned(game, identity._where(rec))
    mark, foreign = game.get("mark"), identity.foreign(rec, game.get("mark"))
    s["known"].append(identity.brief(rec))
    last = len(s["known"]) - 1
    others = [s["known"][n] for n in next(g for g in identity.observations(s["known"]) if last in g) if n != last]
    out["repeated"] = bool(others)
    # a copy with no context may come before its session, and takes nothing from it
    # (another installation's says nothing of how it's played here: it's only kept to tell which are one session)
    out["counted"] = not foreign and rec.get("ctx0") is not None and all(o.get("ctx0") is None for o in others)
    # (one already seen that says the same takes nobody's place; one that doesn't has to be there to be seen)
    if not others and not foreign or out["counted"] or (others or not foreign) and next(g for g in identity.sessions(s["known"]) if last in g["rows"])["why"]:
        s["rows"] = [*s["rows"], copy.deepcopy(rec)][-KEEP:]
    s["known"] = s["known"][-KNOWN:]
    x, aside = s["following"], [y for y in s.pop("aside", None) or [] if experiment.read(y) == y]
    where = identity._where(rec)
    lost = where == identity.UNKNOWN and not identity.is_mark(mark)  # with no mark to tell by, everything's left as it is
    if where and not lost:  # (a copy that doesn't say where it was played decides nothing of this)
        # one followed on another installation waits, whole, till it's played there again; meanwhile its change may be in the file, and going back is told each time
        if x and not _here(x, where, mark):
            out["concluded"] = {"why": "another_install", "result": None, "hint": None, "offers": _back(x, game["values"])}
            aside, x = [*aside, x], None
        if not x and (mine := [y for y in aside if _here(y, where, mark)]):
            # (what it waited wasn't time with nothing done)
            x, aside = {**mine[0], "seen": mine[0]["seen"] if mine[0]["seen"] is None else now}, [y for y in aside if y is not mine[0]]
    if aside:
        s["aside"] = aside
        if (backs := [b for y in aside if (b := _back(y, game["values"]))]):
            out["aside"] = backs
    if x and not lost and experiment.own(x, mark):
        x = _follow(x, rec, game, now, s["rows"], out["counted"])
        if x and x["state"] == "ended":
            said = experiment.outcome(x, game["values"])
            out["concluded"] = {"why": x["end"]["why"], "result": said["conclusion"], "hint": said["hint"], "offers": said["offers"]}
            s["notes"] = experiment.remember(s["notes"], x, mark)
            if said["hint"]:
                s["notes"] = gains.conclude(s["notes"], x["exp"], said["hint"], x["context"], mark)
            x = None
    if out["counted"]:
        out["kind"], pair, out["today"] = _today(s, rec, game)
        way = None if experiment.holds_learning(x) else _way(pair, game["goal"])
        if way:
            x, out["no_offer"] = _offer(s, rec, game, way)
            if x:
                out["offer"] = {k: x["exp"][k] for k in ("key", "from", "to", "dir", "hypothesis", "hint")}
                out["offer"]["moves"] = {k: x["exp"]["to"] for k in x["exp"]["keys"]}
        out["today_moves"] = _moves(out["today"], game)
        out["beside"] = _beside(out["today"], out["today_moves"], out["offer"], experiment.holds_learning(x))
    s["following"], out["following"] = x, x and x["state"]
    return s, out


def read(d) -> bool:
    """What was noted looks like it. If not, or if it breaks when it's gone on with, it starts again."""
    try:
        return isinstance(d, dict) and d["v"] == V and isinstance(d["rows"], list) and all(isinstance(r, dict) for r in d["rows"]) and len(d["rows"]) <= KEEP and isinstance(d["known"], list) and all(isinstance(r, dict) for r in d["known"]) and len(d["known"]) <= KNOWN and isinstance(d["notes"], dict) \
            and isinstance(d["entries"], dict) and all((e["settled"] is None or isinstance(e["settled"], list)) and "build" in e and len(e["votes"]) <= VOTES
                                                       and all(isinstance(v["kind"], str) and isinstance(v["power"], bool) and "as" in v for v in e["votes"]) for e in d["entries"].values()) \
            and isinstance(d.get("aside") or [], list) and (d["following"] is None or experiment.read(d["following"]) == d["following"] and d["following"]["state"] != "ended")
    except (KeyError, TypeError, AttributeError):
        return False


def summary(reports: list) -> dict:
    """Many sessions' reports in figures, each session once; what one seen again brings to an end counts all the same: {"sessions", "beside": {...}, "no_offer": {...}, "concluded": {...}, "writes": how many}."""
    def count(xs) -> dict:
        xs = [x for x in xs if x]
        return {x: xs.count(x) for x in sorted(set(xs))}
    return {"sessions": sum(r["counted"] for r in reports), "beside": count(r["beside"] for r in reports), "no_offer": count(r["no_offer"] for r in reports),
            "concluded": count(((r["concluded"] or {}).get("result") or (r["concluded"] or {}).get("hint") or {}).get("state") or (r["concluded"] or {}).get("why") for r in reports),
            "writes": sum(len(r["writes"]) for r in reports)}
