"""Which session each vote and each look at a step being checked is of, and whether what a decision went by proves anything (plan block 06, docs/design/b06/SUPPORT.md). Pure: it's given
entries, what main.py says it decided (DECISION.md) and the sessions' rows, and gives back others; it reads and writes nothing, and nothing in the plugin calls it.

An entry keeps votes and looks, and not whose they are. Here each has a note next to it, {"sid", "of"}: the session's name and a seal of that very vote or look, that game, that way of playing
and this console. Being noted isn't proving: that's asked each time, of the sessions there are (judged). Whatever's missing, unclear, old or wrong says nothing: it's nobody's."""
import copy

from . import evidence, identity, learn, origin, performance

KEY = "support"  # next to what an entry says: {"votes": [note or None, one for each], "step": [...], "after": [...]}
VOTES = 8  # the ones main.py keeps
GOES_BY = {"gfx": 2, "power": 2, "settled": learn.SETTLED_AFTER}  # how many votes learn.decide() goes by; what a check comes to goes by the last two looks, and the two sessions its step came from

# what's known of each thing a decision went by. Only the first is worth anything; none of the others says that it isn't of here
PROVED = "proved"
MISSING = "missing"          # nobody noted whose it is: from before, from a version that doesn't, or from a session nobody could name
INVALID = "invalid"          # its seal isn't of this vote or look, game, way of playing or console
GONE = "out_of_history"      # noted, and its session is no longer among the ones kept: nobody can ask it any more. Neither for nor against
UNPROVEN = "unproven"        # its session proves nothing: it has parts, two stories (identity.proving), or it's one nothing is learned from
ELSEWHERE = "elsewhere"      # nor is it known to be of this console
DISAGREES = "disagrees"      # the session says another thing than the vote or the look, or wasn't played like the others
REPEATED = "repeated"        # it's already counted: one session is one


def _seal(w: dict, what: str, x, sid: str) -> str | None:
    by = origin._signs(w)
    return None if by is None else identity.signed(by, f"support:{what}", [w["game"], w["way"], x, sid])


def _note(w: dict, what: str, x, sid: str | None) -> dict | None:
    of = _seal(w, what, x, sid) if isinstance(sid, str) and sid else None
    return None if of is None else {"sid": sid, "of": of}


def _stands(n, w: dict, what: str, x) -> bool:
    n = origin._o(n)
    return n is not None and n["of"] == _seal(w, what, x, n["sid"])


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def _list(x) -> list:
    return x if isinstance(x, list) else []


def _asks(f, *x, default=None):
    """What the pure modules say of a session. One so damaged that they can't look at it says nothing."""
    try:
        return f(*x)
    except (TypeError, ValueError, AttributeError, KeyError, IndexError, OverflowError):
        return default


def _which(check: dict) -> list:
    """Which check it is: a look at another one says nothing of this."""
    return [check.get(k) for k in ("key", "also", "before", "base", "target", "limit")]


def _sid(row) -> str | None:
    """The name a session's row says, if it's one: a damaged row may have anything there."""
    sid = _dict(_dict(row).get("id")).get("sid")
    return sid if isinstance(sid, str) and sid else None


def _name(row, w: dict) -> str | None:
    """The name of a session that may be noted: seen whole as far as it says itself, and of this console."""
    row = _dict(row)
    here = isinstance(row.get("id"), dict) and _asks(identity.whole, row) and _asks(identity.ours, row, _dict(w).get("mark")) and _device(row) == _dict(w).get("device")
    return _sid(row) if here else None


def _device(row: dict):
    return _dict(_dict(row.get("ctx0")).get("where")).get("device")


def _fits(row: dict, what: str, x) -> bool:
    """Whether a session says the same as what's noted as its own. x: a vote, or [which check, what the look measured]."""
    if what == "vote":
        x = _dict(x)
        return x.get("as") is not None and identity._text_of(x.get("as")) == identity._text_of(_asks(evidence.same_config, row)) and x.get("fps") is not None and x.get("fps") == row.get("fps")
    of, fps = x
    return fps is not None and fps == row.get("fps") and of[4] == row.get("target") and of[5] == row.get("limit")


def _row(xs, notes) -> list:
    """The notes of a list, one for each; of another length, nobody's."""
    xs, notes = _list(xs), _list(notes)
    return [origin._o(n) for n in notes] if len(notes) == len(xs) else [None] * len(xs)


def _counted(w: dict, what: str, had: list, was: list, now: list, own: dict | None, counted, most: int | None = None) -> list:
    """The notes of a list once a session is over: the ones there were and, if it was counted, its own at the end; the first ones go as they're cut. Changed in any other way, or with nobody
    saying whether it was counted, none that can't be told."""
    if counted is False:
        return had if now == was else [None] * len(now)
    if counted is True:
        then = [*was, now[-1]] if now else []
        if now and now == (then[-most:] if most else then):
            return [*had, own][-len(now):]
        return [None] * len(now)
    return had if now == was and not (most and len(now) >= most) else [None] * len(now)  # (a full list may be the same with one more)


def counted(notes: dict | None, was: dict | None, now: dict | None, said: dict | None, w: dict, row: dict | None) -> dict:
    """The notes of an entry after a session → another dict. was, now: the entry before it and after. said: what main.py says it decided. w: origin.who(). row: the session, as it's kept.
    One that can't be named, or that doesn't say what the entry says of it, leaves its own place empty."""
    notes, was, now, w = _dict(notes), _dict(was), _dict(now), _dict(w)
    told = isinstance(said, dict) and bool(said)
    said, sid, row = _dict(said), _name(row, w), _dict(row)
    votes, left = _list(was.get("votes")), _list(now.get("votes"))
    anew = bool(was.get("build")) and now.get("build") != was["build"]  # another version of the game: its votes and its check start over
    had = _row(votes, notes.get("votes"))
    if anew:
        votes, had = [], []
    voted = said.get("voted") if told and isinstance(said.get("voted"), bool) else None
    used = [v for v in _list(said.get("votes")) if isinstance(v, dict)]
    mine = left[-1] if left else next((v.get("vote") for v in used if v.get("ago") == 0), None)
    own = _note(w, "vote", mine, sid) if voted and sid and _fits(row, "vote", mine) else None
    out = {"votes": _counted(w, "vote", had, votes, left, own, voted, VOTES)}

    check, old = _dict(now.get("check")), {} if anew else _dict(was.get("check"))
    event = _dict(said.get("check")).get("event")
    if check:
        looks, before = _list(check.get("after")), _list(old.get("after"))
        if old and _which(old) == _which(check):
            seen = _note(w, "look", [_which(check), looks[-1] if looks else None], sid) if event == "looked" and sid and looks and _fits(row, "look", [_which(check), looks[-1]]) else None
            out["step"] = [n if _stands(n, w, "step", _which(check)) else None for n in map(origin._o, _list(notes.get("step")))]
            out["after"] = _counted(w, "look", _row(before, notes.get("after")), before, looks, seen, None if not told else event == "looked")
        else:  # it starts now: the sessions its step came from are the ones that voted for it, and there's no other place that says so
            whose = [own if v.get("ago") == 0 else _at(had, votes, v, w) for v in used] if event == "started" and not looks else []
            out["step"] = [_note(w, "step", _which(check), n["sid"]) if n else None for n in whose]
            out["after"] = [None] * len(looks)
    return {k: copy.deepcopy(v) for k, v in out.items() if v}


def _at(had: list, votes: list, v: dict, w: dict) -> dict | None:
    """The note of a vote that was used, by how many votes ago it was, if it's that one."""
    ago = v.get("ago")
    if type(ago) is not int or not 0 < ago <= len(votes) or votes[-ago] != v.get("vote"):
        return None
    return had[-ago] if _stands(had[-ago], w, "vote", votes[-ago]) else None


def judged(notes: dict | None, was: dict | None, said: dict | None, w: dict, row: dict | None, rows, places: dict | None = None) -> dict:
    """What a decision went by, and whether it can be said to be of here → {"credited": bool, "together": bool, "supports": [{"what": "vote" | "look" | "step", "ago", "state"}]}. notes, was: from before the
    session. row: it, and rows: all the ones of the game that are kept, it among them. credited only with every one of them proved, each a different session, and together: they're the ones
    it goes by, no more nor fewer, they were played alike, and they do say what was decided. places: {key: [[file, key], ...]}, where each setting of a step that's being checked is written, with the second place that some have
    (Unreal's): without it nobody can tell that they're all that changed. It says nothing of the values: whether the one it goes back to is known is origin.py's to say."""
    notes, was, said, w, row = _dict(notes), _dict(was), _dict(said), _dict(w), _dict(row)
    rows = [r if isinstance(r, dict) else {} for r in _list(rows)]  # (one that isn't a session's keeps its place: it was something)
    proving = set(_asks(identity.proving, rows, default=()))
    named: dict = {}
    for n, r in enumerate(rows):
        if (sid := _sid(r)):
            named.setdefault(sid, []).append(n)
    out, taken, proof = [], set(), {}  # proof: {name: the row it's asked of}

    def state(note, what: str, x, own: bool = False) -> str:
        if own:  # this session: there's no note of it to look at yet
            sid = _name(row, w)
            if sid is None and isinstance(row.get("id"), dict) and not _asks(identity.whole, row):
                return UNPROVEN
            note = _note(w, what, x, sid)
        note = origin._o(note)
        if note is None:
            return MISSING
        if not _stands(note, w, what, x):
            return INVALID
        at = named.get(note["sid"])
        if not at:
            return GONE
        good = [n for n in at if n in proving and _asks(identity.whole, rows[n])]
        if not good:
            return UNPROVEN
        r = rows[good[0]]
        if (r.get("trial") or {}).get("id") if isinstance(r.get("trial") or {}, dict) else True:
            return UNPROVEN
        if not (_asks(evidence.graphics_ok, r) or (False,))[0]:
            return UNPROVEN
        if not _asks(identity.ours, r, w.get("mark")) or _device(r) != w.get("device"):
            return ELSEWHERE
        if what != "step" and not _fits(r, what, x) or what != "vote" and not _alike(r, row) or what == "step" and r.get("target") != x[4]:
            return DISAGREES
        if note["sid"] in taken:
            return REPEATED
        taken.add(note["sid"])
        proof[note["sid"]] = r
        return PROVED

    kind, whole = said.get("kind") if isinstance(said.get("kind"), str) else None, False
    if kind in ("checked", "undo"):
        check, look = _dict(was.get("check")), _dict(said.get("check"))
        which, after = _which(check), [*_list(check.get("after")), row.get("fps")]
        had = [*_row(check.get("after"), notes.get("after")), None]
        used = _list(look.get("used"))
        for ago in used:
            fine = type(ago) is int and 0 <= ago < len(after)
            out.append({"what": "look", "ago": ago, "state": state(had[-1 - ago], "look", [which, after[-1 - ago]], ago == 0) if fine else INVALID})
        step = [origin._o(n) for n in _list(notes.get("step"))]
        out += [{"what": "step", "ago": None, "state": state(n, "step", which)} for n in step]
        whole = look.get("event") == {"checked": "passed", "undo": "failed"}[kind] and look.get("after") == after and [look.get(k) for k in ("key", "also", "before", "base")] == [
            check.get("key"), _list(check.get("also")), check.get("before"), check.get("base")] and used == _last(after) and len(step) == 2 \
            and _learned(check, after) == look.get("event") and bool(_asks(_the_step, check, _dict(was.get("gfx")), places, [proof.get(n["sid"]) if n else None for n in step],
                                                                             [proof.get(sid) for sid in [*(_dict(had[-1 - x]).get("sid") for x in used if x), _name(row, w)]])) \
            and not _between(step, proof, rows)
    elif kind in GOES_BY:
        anew = bool(was.get("build")) and bool(row) and _asks(evidence.version, row) not in (None, was["build"])
        votes = [] if anew else _list(was.get("votes"))
        had, used = _row(votes, notes.get("votes")) if not anew else [], [v if isinstance(v, dict) else {} for v in _list(said.get("votes"))]
        for v in used:
            ago, vote = v.get("ago"), v.get("vote")
            fine = type(ago) is int and 0 <= ago <= len(votes)
            if fine and ago and votes[-ago] != vote:
                out.append({"what": "vote", "ago": ago, "state": DISAGREES})
            else:
                out.append({"what": "vote", "ago": ago, "state": state(had[-ago] if ago else None, "vote", vote, ago == 0) if fine else INVALID})
        mine = _dict(used[0].get("vote")) if used else {}
        like = [0, *(n for n in range(1, len(votes) + 1) if mine.get("as") is not None and _dict(votes[-n]).get("as") == mine.get("as"))][:GOES_BY[kind]]
        whole = said.get("voted") is True and len(used) == GOES_BY[kind] and [v.get("ago") for v in used] == like and all(type(v.get("ago")) is int for v in used) \
            and (kind != "settled" or all(_dict(v.get("vote")).get("kind") == "ok" for v in used)) and not _strays([v.get("vote") for v in used], {n["sid"] for n in had if n} | {_sid(row)}, _first(proof, rows), rows)
    return {"credited": bool(whole and out and all(x["state"] == PROVED for x in out)), "together": bool(whole), "supports": out}


def _alike(a: dict, b: dict) -> bool:
    """Two sessions of one check: the same version, in the same place."""
    x, y = ([_asks(evidence.version, r), _asks(evidence.context, r)] for r in (a, b))
    return None not in x and x == y


def _last(after: list) -> list:
    """The last two looks that measured something, by how many ago they were, the older first: the ones a check goes by."""
    return [len(after) - 1 - n for n in [n for n, f in enumerate(after) if f is not None][-2:]]


def _learned(check: dict, after: list) -> str | None:
    """What learn.py makes of those looks."""
    verdict = _asks(learn.check_step, check.get("base"), [f for f in after if f is not None], check.get("target"))
    return {"pass": "passed", "fail": "failed"}.get(verdict)


def _played(row: dict):
    """How a session was played, but for its graphics. None: it isn't known."""
    g = dict(row["ctx0"]["gfx"])
    return evidence.same_config({**row, "ctx0": {**row["ctx0"], "gfx": {**g, "print": "-"}}}) if g.get("print") else None


def _graphics(row: dict) -> dict | None:
    """All the graphics a session was played with, if they were the same from its start to its end."""
    a, b = row["ctx0"].get("whole"), _dict(row.get("ctx1")).get("whole")
    return a if identity.compared(a, b)[0] == "same" else None


def _the_step(check: dict, gfx: dict, places: dict | None, before: list, after: list) -> bool:
    """Whether the sessions of a check were played alike but for the step: the two it came from with the same graphics, the two it was looked at in with the same ones too, and between them only
    the settings that moved, that are where the step left them. And that the first two gave what it's measured against."""
    if len(before) != 2 or len(after) != 2 or None in before or None in after:
        return False
    how = [_played(r) for r in (*before, *after)]
    if None in how or any(h != how[0] for h in how) or before[0].get("limit") != check.get("limit"):
        return False
    if round(sum(r["fps"] for r in before) / 2, 1) != check.get("base"):
        return False
    a, b, x, y = (_graphics(r) for r in (*before, *after))
    if identity.compared(a, b)[0] != "same" or identity.compared(x, y)[0] != "same":
        return False
    state, other = identity.compared(a, x)
    mark = lambda at, v: (identity._short("key", *at), identity._short("value", identity._short("key", *at), identity._means(v)))  # noqa: E731
    spots = {k: [at for at in _list(_dict(places).get(k)) if isinstance(at, (list, tuple)) and len(at) == 2] for k in (check["key"], *_list(check.get("also")))}
    if state != "other" or any(not s or gfx.get(k) is None for k, s in spots.items()):
        return False
    left = dict(mark(at, gfx[k]) for k, s in spots.items() for at in s)
    began = dict(mark(at, check.get("before")) for at in spots[check["key"]] if at[1] == check["key"])
    return set(other) <= set(left) and all(x["marks"].get(me) == v for me, v in left.items()) and bool(began) and all(me in other and a["marks"].get(me) == v for me, v in began.items())


def _first(proof: dict, rows: list) -> int:
    """Where in the history the first session of those is."""
    return min((n for n, r in enumerate(rows) if any(r is x for x in proof.values())), default=0)


def _strays(used: list, known: set, first: int, rows: list) -> bool:
    """A version that doesn't note lets a session in, or takes votes out and lets others in, and the list may end up as it was, with the notes of others. If the history has a session that may be one of
    the votes a decision goes by, from the first of those on, and it isn't noted, it can't be told whose that vote is."""
    return any(_sid(r) not in known and any(_may_be(r, v) for v in used) for r in rows[first:])


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e12  # (neither endless nor nothing at all)


def _is(kind, v) -> bool:
    """Whether something may be there, as main.py writes it: one of some words, or a "word", a "number", "some" (more than zero), "yes" (or no), "names" (a list of them), "size"."""
    if isinstance(kind, tuple):
        return isinstance(v, str) and v in kind
    return {"word": isinstance(v, str) and v != "", "number": _number(v) and v >= 0, "some": _number(v) and v > 0, "yes": isinstance(v, bool), "names": isinstance(v, list) and all(isinstance(x, str) for x in v),
            "size": isinstance(v, (list, tuple)) and len(v) == 2 and all(_number(x) and x > 0 for x in v)}[kind]


# what's read of a session to tell how it was played and whether something's learned from it. In a context, (what it is, whether it always says it: 2, and never that it isn't known; 1, it may; 0, only when there is)
_GOALS = ("bateria", "equilibrado", "rendimiento", "calidad")
_OF_ROW = {"fps": "number", "min": "number", "target": "some", "limit": "some", "w": "number", "gpu": "number", "temp": "number", "fps_n": "number", "build": "word", "goal": _GOALS, "opt": _GOALS, "v0": "word",
           "mixed": "yes", "warm": "yes", "varied": "names", "lost": "names"}
_IF_THERE = ("opt", "gpu", "temp", "fps_n", "mixed", "warm", "varied", "lost", "perf", "trial")  # main.py leaves them out, and never says that they're nothing
_OF_CONTEXT = {("goal",): (_GOALS, 2), ("target",): ("some", 2), ("plugged",): ("yes", 1), ("version",): ("word", 1), ("fg",): ("word", 0), ("watts_on",): ("some", 0),
               ("fps_limit", "value"): ("some", 1), ("fps_limit", "source"): (("confirmed", "saved", "unverified", "pending", "none"), 2), ("power", "source"): (("panel", "steam", "helper", "none"), 2), ("power", "limit"): ("some", 1),
               ("power", "auto"): ("yes", 0), ("power", "pending"): ("yes", 0), ("gfx", "state"): (("confirmed", "opaque", "unknown"), 2), ("gfx", "print"): ("word", 0), ("gfx", "at_goal"): ("yes", 0),
               ("where", "device"): ("word", 2), ("where", "screen"): (("own", "external"), 1), ("where", "size"): ("size", 1)}
_NONE = object()


def _at_(c: dict, path: tuple, default=None):
    for k in path:
        if not isinstance(c, dict) or k not in c:
            return default
        c = c[k]
    return c


def _written(c: dict, named: bool, trial: bool) -> bool:
    """Whether a context is one main.py writes. named: by a version that gives sessions a name; one from before may not say where it was played, nor the game's version, and the rest it always did. A
    trial's says that its limit moved."""
    for path, (kind, always) in _OF_CONTEXT.items():
        if not named and path[0] in ("where", "version") and path[0] not in c:
            continue
        v = _at_(c, path, _NONE)
        if v is _NONE and always or v is None and always == 2 or v not in (None, _NONE) and not _is(kind, v) and not (trial and path == ("power", "limit") and v == "moved"):
            return False
    return c["gfx"]["state"] == "unknown" or bool(c["gfx"].get("print")) and (c["gfx"]["state"] == "opaque" or isinstance(c["gfx"].get("at_goal"), bool))


def _sound(r: dict) -> bool:
    """Whether a row is one main.py may have written, in all that's read of it: not what it says, but that it can be what it's in the place of."""
    if "fps" not in r or "id" in r and _sid(r) is None or not all(r.get(k) is None or _is(kind, r[k]) for k, kind in _OF_ROW.items()):
        return False
    if not all(r.get(k) is None or isinstance(r[k], dict) for k in ("trial", "perf")) or r.get("perf") and (
            r["perf"].get("state") not in performance.STATES or not all(r["perf"].get(k) is None or _number(r["perf"][k]) for k in ("fps", "low"))) or "id" in (r.get("trial") or {}) and not _is("word", r["trial"]["id"]):
        return False
    if "build" not in r or type(r.get("min")) is not int or r["min"] < 5 or r["fps"] is None and not (r.get("trial") or {}).get("id") or any(k in r and r[k] is None for k in _IF_THERE) or r.get("opt") and r.get("target") is None:
        return False
    for k in ("ctx0", "ctx1"):
        c = r.get(k)
        if c is None and k in r and (k == "ctx1" or not r.get("opt")):  # (it couldn't be told, and then nothing's learned from it)
            continue
        if not {"ctx0", "ctx1", "id"} & set(r):  # (from before there was any)
            continue
        if not isinstance(c, dict) or not _written(c, "id" in r, bool(r.get("trial"))):
            return False
    return True


def _otherwise(r: dict, vote: dict) -> bool:
    """Whether something that can still be read of a damaged row says that it isn't the session of that vote."""
    said = vote.get("as")
    if _is("number", r.get("fps")) and r["fps"] != vote.get("fps"):
        return True
    if not isinstance(said, list) or len(said) < 14:
        return False
    build, goal, target, value, plugged, source, limit, state, print_, trial, device, screen, size, version = said[:14]
    source = source.removesuffix(evidence.IN_FORCE) if isinstance(source, str) else source
    there = [("word", r.get("build"), build), ("some", r.get("target"), target), ("word", _dict(r.get("trial")).get("id"), trial)]
    for c in (_dict(r.get("ctx0")), _dict(r.get("ctx1"))):
        there += [(_OF_CONTEXT[path][0], _at_(c, path), x) for path, x in {("goal",): goal, ("target",): target, ("fps_limit", "value"): value, ("plugged",): plugged, ("power", "source"): source, ("gfx", "state"): state,
                                                                         ("gfx", "print"): print_, ("where", "device"): device, ("where", "screen"): screen, ("where", "size"): size, ("version",): version}.items()]
        if _at_(c, ("power", "source")) == source != "panel" and _number(limit):  # (Power Control's is known by a look, at whichever end)
            there.append(("some", _at_(c, ("power", "limit")), limit))
    return any(v is not None and _is(kind, v) and identity._text_of(v) != identity._text_of(x) for kind, v, x in there)


def _may_be(r: dict, vote) -> bool:
    """Whether a session nobody noted may have cast a vote. One that's as it should be says it: what it measured, how it was played, and whether something's learned from it. In a damaged one, what can't
    be read isn't taken for another thing: only what can, and says otherwise, tells that it isn't."""
    vote = _dict(vote)
    if not _sound(r):
        return not _otherwise(r, vote)
    return _fits(r, "vote", vote) and bool(r.get("opt")) and (_asks(evidence.graphics_ok, r) or (False,))[0] \
        and _asks(learn.classify, r, r.get("target"), r.get("limit"), float("inf"), default="?") is not None  # (the most watts there are isn't known: as if there were more)


def _between(step: list, proof: dict, rows: list) -> bool:
    """The same of the first vote a step came from, once it's gone: between that session and the one that decided the step."""
    at = sorted(next((n for n, r in enumerate(rows) if r is proof.get(s["sid"])), 0) for s in step if s)
    first = rows[at[0]] if at else {}
    return bool(at) and _strays([{"fps": first.get("fps"), "as": _asks(evidence.same_config, first)}], {s["sid"] for s in step if s}, at[0], rows[:at[-1] + 1])


def bare(x):
    """Anything with none of this, nor of origin.py's, however deep: for the panel, the log or whatever leaves the console. Another one."""
    if _of_ours(x):
        return None
    if isinstance(x, dict):
        return {k: bare(v) for k, v in x.items() if not (k in (KEY, "origin") and isinstance(v, (dict, list))) and not _of_ours(v)}
    if isinstance(x, (list, tuple)):
        return [bare(v) for v in x if not _of_ours(v)]
    return copy.deepcopy(x)


def _of_ours(v) -> bool:
    return isinstance(v, dict) and {"sid", "of"} <= set(v)
