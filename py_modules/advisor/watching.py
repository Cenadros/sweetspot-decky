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


def equal(a, b) -> bool:
    """main.py's _same_value: 3 and "3.0" too."""
    return _same(a, b) or optimal._num(a) is not None and optimal._num(a) == optimal._num(b) and optimal._word(a) is None


def together(r: dict, values: dict, fixed=(), by_the_game=()) -> tuple:
    """main.py's _as_a_whole, on a row of gains.propose(): (the steps, of -2, -1 and 1, that move all that goes together alike; whether some of it could still go down if one down doesn't).
    They move only if all have the same value now and none is the player's nor set by the game itself, Unreal's second place ("second") too: that one, by itself, is nothing left to lower. Nor is one that can't be written ("unable"), and no step may bring frame generation ("barred")."""
    keys = [r["key"], *(r.get("also") or [])]
    if len(keys) < 2:
        return (-2, -1, 1), False
    has = [values.get(k) for k in keys]
    unable, barred = r.get("unable") or (), r.get("barred") or {}

    def way(k, v, n):
        x = optimal.shift((r.get("scales") or {}).get(k, r.get("scale")), v, n) if v is not None else None
        return None if x is None or not equal(x, v) and any(equal(x, b) for b in barred.get(k) or ()) else x
    to = [{n: way(k, v, n) for n in (-2, -1, 1)} for k, v in zip(keys, has)]
    ours = not {*fixed, *by_the_game, *unable} & set(keys) and all(v is not None and equal(v, has[0]) for v in has)
    moves = tuple(n for n in (-2, -1, 1) if ours and all(x[n] is not None and equal(x[n], to[0][n]) for x in to))
    return moves, -1 not in moves and any(k not in fixed and k not in unable and k not in (r.get("second") or ()) and x[-1] is not None and not equal(x[-1], v) for k, v, x in zip(keys, has, to))


def linked(rows: list, r: dict) -> set:
    """All that goes with a row, by any of the rows."""
    out = {r["key"], *(r.get("also") or [])}
    while more := {k for q in rows if out & (ks := {q["key"], *(q.get("also") or [])}) for k in ks} - out:
        out |= more
    return out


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
        if real(game) and any((game.get("limits") or {}).get(k) for k in LEARNED):
            game = {**game, "unsure": True}
    no = limits.get("no_raise") or ()
    return {**game, "limits": limits, "rows": [{**r, "cap": True} if r["key"] in no else r for r in game["rows"]]}


def new() -> dict:
    return {"v": V, "rows": [], "known": [], "entries": {}, "notes": {}, "following": None}


def _today(s: dict, rec: dict, game: dict) -> tuple:
    """(how the session is classified, the last two votes played alike, what learn.decide says, whether its votes are the ones the plugin has), by what main.py's _learn_from would give it:
    only from a session it learns from, with the votes kept apart by priority, target, screen, resolution and charger, that another
    version of the game starts over. Its check of the first step and its way back from what it spent aren't here."""
    ev, where = rec.get("ev") or {}, evidence.context(rec)
    if where is None or not rec.get("opt") or not (ev.get("graphics") or {}).get("ok"):
        return None, None, None, True
    of = [rec["opt"], rec.get("target"), where]
    if identity._where(rec) == identity.UNKNOWN:
        of.append(identity.signed(game["mark"], "votes", of))  # each installation's are its own (only its own sessions get here)
    e = s["entries"].setdefault(json.dumps(of), {"votes": [], "settled": None, "build": None})
    ver = evidence.version(rec)
    if e["build"] is not None and e["build"] != ver:
        e.update(votes=[], settled=None)
    e["build"] = ver
    known, there = True, game.get("votes")
    if there is not None:  # it started watching later than the plugin learning, stopped for a while, or the plugin started over
        if not there:
            e["votes"] = []
        if not game.get("settled"):
            e["settled"] = None
        known = there == [[v[k] for k in ("kind", "power", "as")] for v in e["votes"]] and bool(game.get("settled")) == (e["settled"] is not None)
    limits, limit, power = game.get("limits") or {}, rec.get("limit"), bool((ev.get("power") or {}).get("ok"))
    kind = learn.classify(rec if power else {**rec, "w": None}, rec.get("target"), limit if power else None, limits.get("max_w"))
    if not kind:
        return None, None, None, known
    sig = json.loads(json.dumps(evidence.same_config(rec)))
    e["votes"] = [*e["votes"], {"kind": kind, "power": power, "as": sig}][-VOTES:]
    votes = [v for v in e["votes"] if v["as"] == sig] if sig else e["votes"][-1:]  # (not knowing how it was played, it agrees with none)
    kinds = [v["kind"] for v in votes]
    pair = kinds[-2:] if len(kinds) >= 2 else None
    if e["settled"] is not None:
        if not sig or e["settled"] == sig and not learn.broke(kinds):  # (not knowing how it was played, it says nothing of it)
            return kind, pair, None, known
        e["settled"] = None
    fixed = game.get("fixed") or ()
    whole = {r["key"]: together(r, game["values"], fixed, game.get("by_the_game") or ()) for r in game["rows"] if r["category"] in optimal.COST_ORDER}
    sets = {r["key"]: r for r in game["rows"] if {r["key"], *(r.get("also") or [])} & set(game.get("by_the_game") or ())}  # Optimize doesn't write them: none is raised nor lowered
    # nor is one out of the way for there being nothing left in it to lower, unless what the file has is known to be its lowest (main.py's _all_least, that looks at each file too)
    more = any(not optimal.least((r.get("scales") or {}).get(k, r.get("scale")), game["values"].get(k)) for r in sets.values() if r.get("also") or r["key"] not in fixed for k in [r["key"], *(r.get("also") or [])] if k not in fixed)
    rows = [{**r, "moves": () if r["key"] in sets else whole[r["key"]][0]} for r in table(game["rows"], {**game["values"], **(game.get("writes") or {})}, fixed)]
    if rest := _rest(game):
        rows.append({"key": rest["key"], "category": rest["category"], "lowest": False, "highest": False, "cap": False, "moves": ()})  # (only to go back)
    d = learn.decide(kinds, {**limits, "limit": limit, "rows": rows, "apart": bool(game.get("apart")) or more or any(left for _, left in whole.values()), "priority": game["goal"], "power": len(votes) >= 2 and all(v["power"] for v in votes[-2:])})
    if not d:
        return kind, pair, None, known
    if game.get("cpu_limited") and d["kind"] == "gfx" and d["steps"] < 0 and not d.get("undo_raise"):
        d = {"kind": "cause_pending"}  # it checked already that lowering the graphics doesn't help here
    if d["kind"] == "settled":
        e["settled"] = sig
        return kind, pair, d, known
    spends = d["kind"] == "power" and d["watts"] < (limit or 0) or d["kind"] == "gfx" and d["steps"] > 0
    if spends and not evidence.certain(sig):
        return kind, pair, None, known
    e["votes"] = []
    # (with no graphics it could lower, that they're all at their lowest can't be said)
    return kind, pair, None if d["kind"] == "cant_reach" and not game["rows"] else d, known


def _way(pair: list | None, goal: str) -> str | None:
    """Which way block 06 would try a setting: the same two agreeing sessions as today."""
    if pair and all(k in ("gpu", "gpu_far") for k in pair):
        return "down"
    return "up" if pair == ["spare", "spare"] and goal in UP_FOR else None


def real(game: dict) -> bool:
    """The game comes with the prints of its files (prints.now, prints.steps), as sessions have them. Without them it's a simulation, and they're its values'."""
    return game.get("print") is not None or game.get("prints") is not None


def names(game: dict, values: dict) -> list:
    """The prints those values may go by, the one they'd be written with first. None of them: it can't be told, and nothing is made up for it."""
    mark, told = gains.fingerprint(values), game.get("prints")
    if not real(game):
        return [mark]
    said = told.get(mark) if isinstance(told, dict) else None
    return [x for x in said if isinstance(x, str) and x] if isinstance(said, list) else []


def _noted(exp: dict, game: dict, ctx: list, rows: list, prints: list) -> dict | None:
    return experiment.offer("watched", exp, game["values"], prints, game.get("whole"), game.get("files") or {}, ctx, rows, game.get("mark"))


def _offer(s: dict, rec: dict, game: dict, way: str) -> tuple:
    """(what would be offered, as noted; why nothing would)."""
    ctx = gains.context(rec)
    if ctx is None:
        return None, "context_unknown"
    if way == "up" and not evidence.certain(evidence.same_config(rec)):
        return None, "resolution_unknown"  # as today (block 03): no margin is spent on sessions that may not have been drawn alike

    def best(rows):
        return gains.propose(rows, game["values"], s["notes"], ctx, dir=way, fixed=game.get("fixed") or (), limit=rec.get("limit"), hidden=game.get("hidden") or (), mark=game.get("mark"))
    theirs = set(game.get("by_the_game") or ())  # Optimize doesn't write them, nor moves by halves what goes with one: there'd be no change to try
    exp = best([r for r in game["rows"] if not theirs & linked(game["rows"], r)])
    if not exp:
        return None, "the_games" if theirs and best(game["rows"]) else "nothing_to_try"
    here, there, on = names(game, game["values"]), names(game, exp["values"]), gains.print_of(rec)
    if real(game) and on not in here:
        return None, "graphics_moved" if on and here else "print_unknown"  # the file isn't as it was played, or nobody can say
    if not there or set(there) & set(here):
        return None, "print_unknown"  # nobody can say how it'd be left, or it couldn't be told from how it is
    x = _noted(exp, game, ctx, s["rows"], [on if on in here else here[0], there[0]])
    if x is None:
        return None, "graphics_unknown"
    return (x, None) if len(x["sides"][0]) >= gains.NEED else (None, "reference_short")


def _rest(game: dict) -> dict | None:
    """Some that go together, raised as one, whose first is the player's by now (observed.rest_up), if that's the raise that would go back: one that isn't gone by (learned()) takes it along."""
    x = game.get("rest")
    return x if x and (game.get("limits") or {}).get("last_raised") == x["key"] else None


def _moves(today: dict | None, game: dict) -> dict:
    """{key: value} today's answer comes to, as the plugin works it out (what the game writes by itself is among them, though it wouldn't get to the file: "not_written"): its steps on the setting's own scale, that stop at
    its ends, and the same value for the keys that go with it, but for those the player set. Nothing, if it's about something else or it'd stay as it is."""
    r = next((r for r in game["rows"] if today and today["kind"] == "gfx" and r["key"] == today["key"]), None)
    now = {**game["values"], **(game.get("writes") or {})}.get(r["key"]) if r else None
    if today and today.get("undo_raise") and (rest := _rest(game)) and rest["key"] == today["key"]:
        r, now = rest, rest["from"]  # (what it was raised to: in the file there's the player's)
    to = optimal.shift(r.get("scale"), now, today["steps"]) if now is not None else None
    return {} if to is None or _same(to, now) else {k: to for k in (r["key"], *(r.get("also") or [])) if k not in (game.get("fixed") or ())}


def _taken(x: dict, game: dict) -> set:
    """What it moves, or goes with it by any row, that the game writes by itself by now: Optimize would neither put it there nor back. The keys of the test that are left with it."""
    theirs = set(game.get("by_the_game") or ())
    return {k for k in x["exp"]["keys"] if theirs & linked(game["rows"], {"key": k})}


def _follow(x: dict, rec: dict, game: dict, now: float, rows: list, news: bool) -> dict | None:
    """What was offered, a session later. Followed only if it was played with that change; let go if with anything else. Till then, one more
    session as it was is one more to compare with. What the player sets by themselves is theirs from then on, also at the very same value, and
    by any of the keys that go together: that's looked at before anything else, its time included. So is what the game writes by itself by now: an offer isn't taken for
    accepted because the game left that very value, nor is anything concluded of a change that isn't Optimize's any more.
    news: it's a session that hadn't been seen, with how it was played. If not (its copy, or the same one again), it says nothing of how it's
    played now: only whether the ones it was built on still hold."""
    theirs = [k for k in x["exp"]["keys"] if k in (game.get("fixed") or ())]
    if theirs or (theirs := _taken(x, game)):
        return experiment.edited(x, theirs)
    if x["state"] == "offered":
        on, here = gains.print_of(rec) if news else x["prints"][0], names(game, game["values"])
        if real(game) and not (on and here):
            return x  # how it was played, or how the file is, can't be told: that isn't a change
        want, have = x["exp"]["values"], game["values"]
        same = set(want) == set(have) and all(optimal.alike(want[k], have[k]) for k in want)  # (the file has it, in this form or another)
        was, to = x["prints"][0], {x["prints"][1], *(here if same else names(game, want))}

        def again(prints, rows):
            y = _noted(x["exp"], {"mark": game.get("mark"), "values": {**game["values"], **x["reference"]}, "whole": x["whole"], "files": {m["key"]: m["file"] for m in x["moves"]}}, x["context"], rows, prints)
            return y if y and len(y["sides"][0]) >= gains.NEED else None
        if on not in to and on != was and on in here and all(optimal.alike(have.get(k), v) for k, v in {**want, **x["reference"]}.items()) and set(have) == set(want):
            return x  # as it was, in another form: it isn't another change, nor one more to compare with
        if on not in to:
            # it goes on if it was played as it was offered from, and the file is still like that or has the very change it's waiting for
            if on != was or not {was, *to} & set(here):
                return experiment.withdraw(x)
            return again(x["prints"], rows) or experiment.withdraw(x)
        if on != x["prints"][1] and not (x := again([was, on], rows[:-1] if news else rows)):  # (this very session is looked at below)
            return None  # (the same change, written in another form: it goes by the name it was played with)
        x = experiment.accept(x, now)
        if not experiment.may_apply(x, now, game.get("mark")):
            return None
        x = experiment.applied(x, now, game.get("mark"))
    if any(game["values"].get(k) is None for k in x["exp"]["keys"]):
        return x  # the file can't be read, or doesn't say it: nobody knows that it was changed, nor could going back be told if its time were up (it's counted at the next one that can)
    moved = [k for k in x["exp"]["keys"] if not optimal.alike(game["values"].get(k), x["exp"]["to"])]
    if moved:
        return experiment.edited(x, moved)
    return experiment.session(experiment.seen_context(x, gains.context(rec), now), rec, now, mark=game.get("mark")) if news else experiment.session(x, rec, now, since=False, mark=game.get("mark"))


def _beside(today: dict | None, moves: dict, offer: dict | None, open_: bool) -> str:
    """How both answers are to each other, by what each comes to (what wouldn't get to the file, for being the game's, is told apart: "not_written"). waits: with one accepted, today's learning would be on hold, and it had something to say."""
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
    min_w, max_w, step_w, fps_lower and what's been learned (LEARNED, with sign_learned's "of"; the limit is the session's), "fixed", "hidden"}. And of a real one (observed.game): "print", "prints" (names), "unsure": nobody knows where
    what was learned comes from, "checking": today's learning is checking its first step, "cpu_limited": it saw that lowering doesn't help, "blind": there's nothing to go by of its graphics, and why, "votes": the ones it has ([kind, power, as]), "settled": it has nothing more to say, till that no longer holds.
    Report: {"kind", "today": learn.decide()'s, "today_moves": {key: value} it'd recommend, "offer": {"key", "from", "to", "dir",
    "hypothesis", "hint", "moves"} | None, "no_offer": why, "beside": None (not counted) | "same" | "another_step" (the same
    setting and way, and not the same value) | "another" | "only_today" | "only_06" | "waits" | "none", "counted": it's a session, with how it was played, that hadn't been seen (the only ones that vote and are
    compared), "following": the state of the one followed, "concluded": None | {"why",
    "result", "hint", "offers"}, "repeated": it's a session already seen, "writes": always none}; "no_today", only if nothing could be said for it: why it's blind (observed.why_blind; "no_offer" too), "learned_unknown", "checking", "started_late" (the plugin had votes this didn't see); "not_written", only if there's any: [the keys of today_moves that the game writes by itself: it's what the plugin decides, and Optimize wouldn't put it in the file]; and "aside", only if there's any: [what can be offered to go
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


def _back(x: dict, game: dict) -> list:
    """What's left to offer of one that isn't of this console. Nothing, if the game writes any of it by now."""
    y = experiment.left_of(x)
    return experiment.outcome(y, game["values"])["offers"] if y and not _taken(x, game) else []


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
            out["concluded"] = {"why": "another_install", "result": None, "hint": None, "offers": _back(x, game)}
            aside, x = [*aside, x], None
        if not x and (mine := [y for y in aside if _here(y, where, mark)]):
            # (what it waited wasn't time with nothing done)
            x, aside = {**mine[0], "seen": mine[0]["seen"] if mine[0]["seen"] is None else now}, [y for y in aside if y is not mine[0]]
    if aside:
        s["aside"] = aside
        if (backs := [b for y in aside if (b := _back(y, game))]):
            out["aside"] = backs
    if x and not lost and experiment.own(x, mark):
        x = _follow(x, rec, game, now, s["rows"], out["counted"])
        if x and x["state"] == "ended":
            said = experiment.outcome(x, game["values"])
            taken = x["end"]["why"] == "edited" and _taken(x, game) and not set(x["exp"]["keys"]) & set(game.get("fixed") or ())
            out["concluded"] = {"why": "the_games" if taken else x["end"]["why"], "result": said["conclusion"], "hint": said["hint"], "offers": said["offers"]}
            s["notes"] = experiment.remember(s["notes"], x, mark)
            if said["hint"]:
                s["notes"] = gains.conclude(s["notes"], x["exp"], said["hint"], x["context"], mark)
            x = None
    if out["counted"]:
        # what today's learning goes by isn't known to be of this console, or it's busy with something that isn't looked at here: nothing is said for it
        held = game.get("blind") or ("learned_unknown" if game.get("unsure") else None)
        if game.get("checking"):
            pair, held = None, held or "checking"  # (nor does it vote)
        else:
            out["kind"], pair, out["today"], known = _today(s, rec, game)  # (its votes are kept, though nothing's said)
            held = held or (None if known else "started_late")
        if held:
            out.update(kind=None, today=None, no_today=held, no_offer=game.get("blind"))
            pair = None
        way = None if experiment.holds_learning(x) else _way(pair, game["goal"])
        if way:
            x, out["no_offer"] = _offer(s, rec, game, way)
            if x:
                out["offer"] = {k: x["exp"][k] for k in ("key", "from", "to", "dir", "hypothesis", "hint")}
                out["offer"]["moves"] = {k: x["exp"]["to"] for k in x["exp"]["keys"]}
        out["today_moves"] = _moves(out["today"], game)
        if unwritten := sorted({*out["today_moves"]} & {*(game.get("by_the_game") or ())}):
            out["not_written"] = unwritten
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
