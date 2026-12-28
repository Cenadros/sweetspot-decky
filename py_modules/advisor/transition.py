"""What's known of an entry of tune.json once something has changed it (plan block 06, docs/design/b06/TRANSITION.md): origin.py's notes of each value and support.py's of each vote and look, taken
from one entry to the next by what main.py says it decided (DECISION.md). Pure: it's given what there was and what there is, and gives back other notes; it never gives back an entry, for it has no say in
what's learned. It reads and writes nothing, and nothing in the plugin calls it.

A value a session decided is signed only if what's said was decided is just what that kind of decision leaves, and the entry has it so; and if all that it was decided with is known to be of here too: its votes or
its looks (support.judged), the step that was being checked, and the value it was taken from. If any of it isn't, the value is nobody's: it's learned all the same, and nobody says where."""
from . import evidence, identity, origin, support

# what's happened to an entry
SESSION = "session"  # one taught it something, or nothing: said has it
BACK = "back"        # an offer nobody applied was taken back (_withdraw_spend): what unspent["was"] kept is put back
OTHER = "other"      # anything else: nobody learned anything

def moved(notes: dict | None, before: dict | None, was: dict | None, now: dict | None, w: dict, event: str, said: dict | None = None, row: dict | None = None, rows=(), places: dict | None = None, aside: dict | None = None) -> dict:
    """→ {"notes": the ones the entry has now, "credited": whether what this session decided is signed as its own (None: it decided nothing), "why": if it isn't, what was missing}.

    notes: the ones it had, as this gave them: {"origin", "support", "check": {"origin", "fresh"}, "unspent": {"origin"}}, each only if there's any. before: the entry as it was in the file. was: as main.py
    worked on it, its own filters gone through, or an estimate. now: as it's left. w: origin.who(). event: SESSION, BACK or OTHER. said, row, rows, places: as support.judged() takes them, of a session.
    aside: {"fixed": [the keys that were the player's], "by_the_game": ["file::key", for each one the game writes by itself]}, both, lists or sets, as main.py had them as it decided. Without it nobody can tell why a raise that isn't the last one went back, and it isn't signed; and any other step is taken as Optimize's."""
    nothing = event != SESSION or said == {}  # (it taught nothing: nor did it vote)
    notes, before, was, now, w, said, row = (support._dict(x) for x in (notes, before, was, now, w, said, row))
    rows = support._list(rows)
    gone = _undone(rows)
    had = {k: _without(support._dict(notes.get(k)), gone) for k in ("origin", "check", "unspent")}
    # what main.py leaves out of it before it's worked on, and what it puts in it, go through the same
    start = origin.decided({**before, "origin": had["origin"]}, was)
    learned, sid, back, credited, why = [], None, [], None, None
    if event == SESSION and (said.get("kind") in KINDS or support._list(said.get("decided"))):
        learned = _left(said, start, now, row, (aside, places, origin.known(start, w)))
        if learned is None:  # (what's different is nobody's, and what's as it was goes on being whose it was)
            credited, why, learned = False, "said", _added(start, now)
        else:
            credited, why = _stands(support.judged(notes.get("support"), was, said, w, row, rows, places), said, start, w)
        sid = support._sid(row) if credited else None
        if said.get("kind") == "undo" and "check" not in now:  # (still there, it wasn't written)
            learned = [*learned, *(("gfx", k) for k in _fresh(had["check"], notes.get("support"), was, w))]
            back = [_step(was.get("check"), had["check"])]
    elif event == BACK and isinstance(was.get("unspent"), dict) and "unspent" not in now:  # (still there, it wasn't taken back)
        back = [{**support._dict(was["unspent"].get("was")), "origin": support._dict(had["unspent"].get("origin"))}]
    signed = origin.decided(start, now, learned, w, sid, back).get("origin") or {}
    if ("settled",) not in learned and not origin._same(start.get("settled_as"), now.get("settled_as")):
        signed.pop("settled", None)  # (it says yes before and after, and it's of another way of playing: not the one that was settled)
    out = {"origin": signed,
           "support": support.counted(notes.get("support"), was, now, {"voted": False} if nothing else said, w, row)}
    if isinstance(now.get("check"), dict):
        out["check"] = _checking(start, now["check"], had["check"], w, row if event == SESSION and support._dict(said.get("check")).get("event") == "started" else None)
    if isinstance(now.get("unspent"), dict):
        same = isinstance(was.get("unspent"), dict) and origin._same(was["unspent"], now["unspent"])
        out["unspent"] = had["unspent"] if same else _only(origin.kept(support._dict(now["unspent"].get("was")), start))
    return {"notes": {k: v for k, v in out.items() if v}, "credited": credited, "why": why}


def _undone(rows: list) -> set:
    """The names of the sessions of the history that prove nothing: not seen whole, or one that turned out to be a part of another. One that's no longer there can't be asked, and isn't one of these."""
    proving = set(support._asks(identity.proving, [support._dict(r) for r in rows], default=()))
    good = {support._sid(r) for n, r in enumerate(rows) if n in proving and support._asks(identity.whole, r)}
    return {sid for r in rows if (sid := support._sid(r))} - good


def _without(x, gone: set):
    """Notes with none of those sessions': in a row, its place is left empty."""
    if origin._o(x):
        return None if x["sid"] in gone else x
    if isinstance(x, dict):
        return {k: y for k, v in x.items() if (y := _without(v, gone)) is not None}
    return [_without(v, gone) for v in x] if isinstance(x, list) else x


def _only(entry: dict) -> dict:
    return {"origin": entry["origin"]} if entry.get("origin") else {}


def _keys(check) -> list:
    """The settings of a step that's being checked: the one it's about and the ones that go along."""
    check = support._dict(check)
    return [k for k in (check.get("key"), *support._list(check.get("also"))) if isinstance(k, str) and k]


def _step(check, notes: dict) -> dict:
    """What a step goes back to, as an entry has it."""
    return {"gfx": {k: support._dict(check).get("before") for k in _keys(check)}, "origin": support._dict(notes.get("origin"))}


def _checking(start: dict, check: dict, had: dict, w: dict, row: dict | None) -> dict:
    """The notes of a check: whose the values it goes back to are, and for which settings the entry said nothing before the step. row: the session that started it; None, it was already there or nobody says."""
    old = start.get("check")
    if isinstance(old, dict) and support._which(old) == support._which(check):
        return had
    if row is None:
        return {}
    sid, held = support._name(row, w), support._dict(start.get("gfx"))
    fresh = {k: n for k in _keys(check) if k not in held and (n := support._note(w, "fresh", [support._which(check), k], sid))}
    return {**_only(origin.kept(_step(check, {}), start)), **({"fresh": fresh} if fresh else {})}


def _fresh(notes: dict, backing, was: dict, w: dict) -> list:
    """The settings the entry said nothing of before the step that's being checked, as far as that very check noted it here: by the session that started it, one of the two its step came from."""
    check, step = support._dict(was.get("check")), {n["sid"] for n in map(origin._o, support._list(support._dict(backing).get("step"))) if n}
    said = {k: support._dict(notes.get("fresh")).get(k) for k in _keys(check)}
    return [k for k, n in said.items() if support._stands(n, w, "fresh", [support._which(check), k]) and n["sid"] in step]


def _added(start: dict, now: dict) -> list:
    """What an entry has one more of at the end of a row, by itself: the others go on being whose they were."""
    out = []
    for f in origin.ROW:
        old, new = ([identity._text_of(x) for x in support._list(e.get(f))] for e in (start, now))
        if new and new != old and len(new) >= len(old) and new[:-1] == old[len(old) - len(new) + 1:]:
            out.append((f, now[f][-1]))
    return out


def _places(said: dict) -> list:
    """What a session says it decided, as origin.decided() takes it, if it may be that."""
    return [tuple(x) for x in support._list(said.get("decided")) if isinstance(x, (list, tuple)) and x
            and (len(x) == 1 if x[0] in origin.ONE else len(x) == 2 and (x[0] in origin.ROW or x[0] in origin.EACH and isinstance(x[1], str)))]


KINDS = ("power", "gfx", "settled", "checked", "undo")  # the decisions that learn something


def _names(x, *more) -> bool:
    """Whether they're settings' keys, and nothing else: one with nothing in it, or only blanks, isn't one."""
    return isinstance(x, (list, *more)) and all(isinstance(k, str) and k.strip() for k in x)


def _whose(aside) -> tuple | None:
    """(the keys that were the player's, the "file::key" of the ones the game writes), as they're told. Not told, none. None: it isn't as it should be."""
    if aside is None:
        return set(), set()
    if not isinstance(aside, dict) or not all(_names(aside.get(f), tuple, set, frozenset) for f in ("fixed", "by_the_game")) or not all(_names([*x.rpartition("::")[::2]]) for x in aside["by_the_game"]):
        return None
    return set(aside["fixed"]), set(aside["by_the_game"])


def _written(k: str, places) -> set:
    """Where a setting is written, as main.py's _step_places. Nothing: it isn't told, or not whole."""
    at = support._list(support._dict(places).get(k))
    return {f"{x[0]}::{x[1]}" for x in at} if all(_names(x, tuple) and len(x) == 2 for x in at) else set()


def _optimizes(keys: list, aside, places) -> bool:
    """Whether a step, up or down, or one that was being checked, was Optimize's to take, as far as it's told: none of it the player's, for it moves all that go together or none, nor written by the game.
    One that places doesn't have isn't written yet for this priority: by its key in any file, then. One it has and doesn't say whole may be anybody's, if anything is."""
    if aside is None:
        return True
    if (told := _whose(aside)) is None or not _names(keys):
        return False
    (fixed, games), at = told, {k: _written(k, places) for k in keys}
    if (fixed or games) and any(not at[k] for k in keys if k in support._dict(places)) or games and not isinstance(places, dict):
        return False
    every = {*keys, *(x.rpartition("::")[2] for p in at.values() for x in p)}
    return not every & fixed and not set(keys) & {x.rpartition("::")[2] for x in games} and not any(p & games for p in at.values())


def _went_back(key: str, went: list, start: dict, now: dict, aside, places, knows: dict) -> bool:
    """Whether it's shown that this is the raise that went back. Some of it has to be free, and to have moved from what was learned: what's all the player's by now doesn't go back. Then the last one, as ever; one before it, only if every one raised after couldn't: all of it was the player's, or the game writes some of it. And then
    what went back has to have been in place as it was played, and nothing else be gone from the row. That all of a later one was the player's is only known if it was seen being raised here, with all that went along. What the game writes isn't written back, whichever it is, if it's told.
    A row with anything in it that isn't a setting's key, before or after, shows nothing, whichever went back; nor do what moved, if it's told twice or not as the entry had it, and a no_raise that isn't the one before and that key; nor does an aside that hasn't its two fields as they should be, or what's noted as going along of another shape. None: it isn't told."""
    row, along, told = start.get("raised"), start.get("mirrors"), _whose(aside)
    along = {} if along is None else along
    keys, had, held_back = [x["key"] for x in went], support._dict(start.get("gfx")), start.get("no_raise") or []
    if not _names(row) or key not in row or now.get("raised") != [k for k in row if k != key]:
        return False
    if not _names(held_back) or now.get("no_raise") != [*held_back, key][-20:]:  # (as many as main.py keeps)
        return False
    if not _names(keys) or len(set(keys)) != len(keys) or not all(x.get("held") is (x["key"] in had) and origin._same(x.get("was"), had.get(x["key"])) for x in went):
        return False  # (what's said they had is what the entry had)
    if not isinstance(along, dict) or not _names([*along]) or not all(v is None or _names(v) for v in along.values()):
        return False
    if told is None:
        return False
    (fixed, games), written = told, lambda k: _written(k, places)
    moved_ = {key, *(x["key"] for x in went), *(along.get(key) or [])}
    if moved_ & {x.rpartition("::")[2] for x in games} or games and not all((at_ := written(k)) and not at_ & games for k in moved_):
        return False  # (by its key in whatever file, and by its second place, that may have another name: if it isn't told where one's written, nobody knows)
    free = [x for x in went if x["key"] not in fixed]
    if not any(x["held"] and origin._holds(x.get("was")) and not origin._same(x["to"], x["was"]) for x in free):
        return False
    at = len(row) - row[::-1].index(key)
    if at == len(row):
        return True
    seen = support._list(knows.get("raised"))
    notes = origin._said(start)

    def aside_(n):
        k = row[n]
        whole = {k, *(along.get(k) or [])}
        if any(written(x) & games for x in whole):
            return True
        known = fixed >= whole and seen[n:n + 1] == [True] and (k not in along or support._dict(knows.get("mirrors")).get(k) is True)
        return known and not any(o["sid"] == notes["raised"][n]["sid"] for at_, o in notes.items() if at_[0] == "gfx" and len(at_) == 2 and at_[1] not in whole)  # (a session decides one thing: that one went along)
    return all(aside_(n) for n in range(at, len(row))) \
        and all("played" in x and x.get("held") is True and origin._same(x.get("was"), x["played"]) for x in free)


def _left(said: dict, start: dict, now: dict, row: dict, shown: tuple = (None, None, {})) -> list | None:
    """What was decided, as origin.decided() takes it, if it's all that such a decision leaves, once each, it's what the entry has, and it says what it was taken from. None: it isn't, or it wasn't written.
    Of the watts, the very ones it says it decided, and a figure that can be."""
    kind, says, went = said.get("kind"), _places(said), [support._dict(x) for x in support._list(said.get("moved"))]
    keys, way, votes, last = [x.get("key") for x in went], now.get("dir"), support._list(now.get("votes")), lambda f, e=now: (support._list(e.get(f)) or [None])[-1]
    gfx, watts, limit = support._dict(now.get("gfx")), now.get("watts"), row.get("limit")
    if len(says) != len(support._list(said.get("decided"))) or kind != "settled" and (votes or now.get("votes") is None) or not all(isinstance(k, str) and k in gfx and "to" in x and origin._same(gfx[k], x["to"]) for k, x in zip(keys, went)):
        return None
    leaves, fine, taken = [], False, None
    if kind == "power" and not all(evidence._of("amount", x) for x in (said.get("watts"), watts)) or not origin._same(said.get("watts"), watts if kind == "power" else None):
        return None
    if kind == "power" and evidence._of("amount", limit) and now.get("new") == ["watts"] and not went:
        if way == "down":  # (never under the floor there was: learn.decide)
            leaves, fine = [("watts",), ("lowered", limit), ("spent",)], watts < limit and (not support._number(start.get("floor")) or watts >= start["floor"]) and origin._same(last("lowered"), limit) and now.get("spent") == "watts"
            taken = ["floor", watts] if origin._same(start.get("floor"), watts) else None
        elif way == "back":
            leaves, fine, taken = [("watts",), ("floor",)], origin._same(now.get("floor"), watts) and origin._same(last("lowered", start), watts), ["lowered", watts]
        elif way == "up":
            leaves, fine = [("watts",)], watts > limit
    elif kind == "gfx" and keys and now.get("new") == keys[:1]:
        key, leaves = keys[0], [("gfx", k) for k in keys]
        ours = _optimizes(keys, *shown[:2])
        if way == "down":
            fine = ours
        elif way == "back":
            leaves, fine, taken = [*leaves, ("no_raise", key)], last("no_raise") == key and _went_back(key, went, start, now, *shown), ["raised", key]
        elif way == "up":
            leaves += [("raised", key), ("spent",), *([("mirrors", key)] if keys[1:] else [])]
            fine = ours and last("raised") == key and now.get("spent") == "gfx" and (not keys[1:] or support._dict(now.get("mirrors")).get(key) == keys[1:])
    elif kind == "settled" and not went:
        mine = support._dict(next((x.get("vote") for x in map(support._dict, support._list(said.get("votes"))) if x.get("ago") == 0), None))
        leaves, fine = [("settled",), ("settled_as",)], now.get("settled") is True and bool(mine.get("as")) and origin._same(now.get("settled_as"), mine["as"]) and bool(votes) and origin._same(votes[-1], mine)
    elif kind in ("checked", "undo") and "check" not in now:
        check = support._dict(start.get("check"))
        if kind == "checked":
            leaves, fine = [("checked",)], now.get("checked") is True and not went
        else:
            leaves, fine = [("cpu_limited",)], way == "undo" and keys == _keys(check) and now.get("new") == keys[:1] and all(origin._same(x["to"], check.get("before")) for x in went) and isinstance(now.get("cpu_limited"), dict)
        fine = fine and _optimizes(_keys(check), *shown[:2])
    count = lambda xs: sorted(identity._text_of(list(x)) for x in xs)  # noqa: E731
    return says if fine and count(says) == count(leaves) and origin._same(said.get("taken"), taken) else None


def _stands(judged: dict, said: dict, start: dict, w: dict) -> tuple:
    """Whether what was decided can be said to be of here → (that, what's missing if not). said: as _left() found it to be right."""
    if not judged["credited"]:
        bad = next((x["state"] for x in judged["supports"] if x["state"] != support.PROVED), None)
        return False, bad or "together"
    knows = origin.known(start, w)
    if said["kind"] in ("checked", "undo"):
        gfx = knows.get("gfx") if isinstance(knows.get("gfx"), dict) else {}
        return (True, None) if all(gfx.get(k) for k in _keys(start.get("check"))) else (False, "step")
    if said.get("taken"):
        known = knows.get(said["taken"][0])
        if said["taken"][0] == "raised" and isinstance(known, list):
            known = known[:len(known) - start["raised"][::-1].index(said["taken"][1])]  # (up to the one that went back: it may not be the last)
        if known is not True if said["taken"][0] == "floor" else not (isinstance(known, list) and known[-1:] == [True]):  # (it's the one that's gone back to)
            return False, "taken"
    return True, None
