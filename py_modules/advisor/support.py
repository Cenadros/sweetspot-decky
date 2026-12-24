"""Which session each vote and each look at a step being checked is of, and whether what a decision went by proves anything (plan block 06, docs/design/b06/SUPPORT.md). Pure: it's given
entries, what main.py says it decided (DECISION.md) and the sessions' rows, and gives back others; it reads and writes nothing, and nothing in the plugin calls it.

An entry keeps votes and looks, and not whose they are. Here each has a note next to it, {"sid", "of"}: the session's name and a seal of that very vote or look, that game, that way of playing
and this console. Being noted isn't proving: that's asked each time, of the sessions there are (judged). Whatever's missing, unclear, old or wrong says nothing: it's nobody's."""
import copy

from . import evidence, identity, origin

KEY = "support"  # next to what an entry says: {"votes": [note or None, one for each], "step": [...], "after": [...]}
VOTES = 8  # the ones main.py keeps
GOES_BY = {"gfx": 2, "power": 2, "settled": 3}  # how many votes learn.decide() goes by; what a check comes to goes by the last two looks, and the two sessions its step came from

# what's known of each thing a decision went by. Only the first is worth anything; none of the others says that it isn't of here
PROVED = "proved"
MISSING = "missing"          # nobody noted whose it is: from before, from a version that doesn't, or from a session nobody could name
INVALID = "invalid"          # its seal isn't of this vote or look, game, way of playing or console
GONE = "out_of_history"      # noted, and its session is no longer among the ones kept: nobody can ask it any more. Neither for nor against
UNPROVEN = "unproven"        # its session isn't whole: it has parts, or two stories (identity.proving)
ELSEWHERE = "elsewhere"      # nor is it known to be of this console
DISAGREES = "disagrees"      # the session says another thing than the vote or the look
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
    except (TypeError, ValueError, AttributeError, KeyError, IndexError):
        return default


def _which(check: dict) -> list:
    """Which check it is: a look at another one says nothing of this."""
    return [check.get(k) for k in ("key", "also", "before", "base", "target", "limit")]


def _name(row, w: dict) -> str | None:
    """The name of a session that may be noted: seen whole as far as it says itself, and of this console."""
    row = _dict(row)
    here = isinstance(row.get("id"), dict) and _asks(identity.whole, row) and _asks(identity.ours, row, _dict(w).get("mark")) and _device(row) == _dict(w).get("device")
    return row["id"]["sid"] if here else None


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


def judged(notes: dict | None, was: dict | None, said: dict | None, w: dict, row: dict | None, rows) -> dict:
    """What a decision went by, and whether it can be said to be of here → {"credited": bool, "supports": [{"what": "vote" | "look" | "step", "ago", "state"}]}. notes, was: from before the
    session. row: it, and rows: all the ones of the game that are kept, it among them. credited only with every one of them proved, no more nor fewer than what it goes by, and each a
    different session. It says nothing of the values: whether the one it goes back to is known is origin.py's to say."""
    notes, was, said, w, row = _dict(notes), _dict(was), _dict(said), _dict(w), _dict(row)
    rows = [r for r in _list(rows) if isinstance(r, dict)]
    proving = set(_asks(identity.proving, rows, default=()))
    named: dict = {}
    for n, r in enumerate(rows):
        if isinstance(r.get("id"), dict) and isinstance(r["id"].get("sid"), str):
            named.setdefault(r["id"]["sid"], []).append(n)
    out, taken = [], set()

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
        if not _asks(identity.ours, r, w.get("mark")) or _device(r) != w.get("device"):
            return ELSEWHERE
        if what != "step" and not _fits(r, what, x) or what != "vote" and not _alike(r, row) or what == "step" and r.get("target") != x[4]:
            return DISAGREES
        if note["sid"] in taken:
            return REPEATED
        taken.add(note["sid"])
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
        step = _list(notes.get("step"))
        out += [{"what": "step", "ago": None, "state": state(n, "step", which)} for n in step]
        whole = look.get("event") == {"checked": "passed", "undo": "failed"}[kind] and look.get("after") == after and [look.get(k) for k in ("key", "also", "before", "base")] == [
            check.get("key"), _list(check.get("also")), check.get("before"), check.get("base")] and len(used) == 2 and 0 in used and len(step) == 2 and _based(check, step, rows, named)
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
        agos = [v.get("ago") for v in used]
        whole = said.get("voted") is True and len(used) == GOES_BY[kind] and agos[0] == 0 and len({identity._text_of(_dict(v.get("vote")).get("as")) for v in used}) == 1
    return {"credited": bool(whole and out and all(x["state"] == PROVED for x in out)), "supports": out}


def _alike(a: dict, b: dict) -> bool:
    """Two sessions of one check: the same version, in the same place."""
    x, y = ([_asks(evidence.version, r), _asks(evidence.context, r)] for r in (a, b))
    return None not in x and x == y


def _based(check: dict, step: list, rows: list, named: dict) -> bool:
    """What the step is measured against is what those two sessions gave."""
    fps = [rows[named[n["sid"]][0]].get("fps") for n in step if origin._o(n) and n["sid"] in named]
    return len(fps) == 2 and all(isinstance(f, (int, float)) and not isinstance(f, bool) for f in fps) and round(sum(fps) / 2, 1) == check.get("base")


def bare(x):
    """Anything with none of this, nor of origin.py's, however deep: for the panel, the log or whatever leaves the console. Another one."""
    if isinstance(x, dict):
        return {k: bare(v) for k, v in x.items() if not (k in (KEY, "origin") and isinstance(v, dict)) and not _of_ours(v)}
    if isinstance(x, (list, tuple)):
        return [bare(v) for v in x if not _of_ours(v)]
    return copy.deepcopy(x)


def _of_ours(v) -> bool:
    return isinstance(v, dict) and set(v) == {"sid", "of"}
