"""Where each learned value of an entry of tune.json was learned (plan block 06, docs/design/b06/ORIGIN.md). Pure: it's given entries and gives back others, it reads and writes
nothing, and nothing in the plugin calls it.

An entry's "place" says where it was played last. Here each value says which session decided it, signed for that value, that way of playing, that game and this console. What
isn't signed isn't known, and stays so: nothing from before is given an origin, nor an estimate, nor what only happens to be the same. Next to the values, "origin": {field: o}, {field:
{key: o}} or {field: [o or None, one for each]}, with o {"sid", "of"}."""
import collections
import copy

from . import identity

ONE = ("watts", "floor", "spent", "cpu_limited", "checked", "settled", "settled_as")  # one value (the last four are conclusions, that today's learning goes by later)
EACH = ("gfx", "mirrors")               # a value for each setting
ROW = ("lowered", "raised", "no_raise")  # one after another, the oldest first
VALUES = (*ONE, *EACH, *ROW)
# and what else an entry has: how it was played, what's under way and what's told. "check" and "unspent" keep values to go back to (kept)
REST = ("at", "build", "place", "votes", "note", "new", "dir", "check", "unspent", "estimated", "inherited", "origin")


def who(game, way, device: str | None, mark: str | None = None) -> dict:
    """Whose a value is. game: what tells it from any other, and for a shortcut that's its program too, for two may share its id. way: the entry's own name. device: device.detect()'s
    id. mark: this installation's, that only a console nobody knows needs. None of it is kept."""
    return {"game": game, "way": way, "device": device, "mark": mark}


NOT = object()  # it isn't that value


def _signs(w: dict) -> str | None:
    """What it's signed with. None: nobody could tell it from another's."""
    if not isinstance(w, dict) or w.get("game") in (None, "") or w.get("way") in (None, "", []):
        return None
    if w.get("device") == identity.UNKNOWN:
        return w["mark"] if identity.is_mark(w.get("mark")) else None
    return f"model:{w['device']}" if isinstance(w.get("device"), str) and w["device"] else None


def _seal(w: dict, sid: str, field: str, key, value) -> str | None:
    by = _signs(w)
    return None if by is None else identity.signed(by, "learned", [w["game"], w["way"], field, key, value, sid])


def _new(w: dict, sid, field: str, key, value) -> dict | None:
    of = _seal(w, sid, field, key, value) if isinstance(sid, str) and sid else None
    return None if of is None else {"sid": sid, "of": of}


def _o(o) -> dict | None:
    """One as it should be, whoever's. Anything else is none."""
    return {"sid": o["sid"], "of": o["of"]} if isinstance(o, dict) and all(isinstance(o.get(k), str) and o[k] for k in ("sid", "of")) else None


def _stands(o, w: dict, field: str, key, value) -> bool:
    o = _o(o)
    return o is not None and o["of"] == _seal(w, o["sid"], field, key, value)


def _holds(v) -> bool:
    return v is not None and v is not False and v != [] and v != {}


def _guess(entry: dict) -> bool:
    """Worked out from what was learned elsewhere: whatever it says, it wasn't learned."""
    return bool(entry.get("inherited") or entry.get("estimated"))


def _same(a, b) -> bool:
    return identity._text_of(a) == identity._text_of(b)


def _said(entry) -> dict:
    """The origins an entry has, each where its value is: {(field,): o}, {(field, key): o}, {field: [o or None]} for the ones in a row. Those of a row that don't go with it one by one aren't
    anybody's."""
    out: dict = {}
    if not isinstance(entry, dict) or _guess(entry) or not isinstance(entry.get("origin"), dict):
        return out
    has = entry["origin"]
    for f in ONE:
        if (o := _o(has.get(f))) and _holds(entry.get(f)):
            out[(f,)] = o
    for f in EACH:
        if isinstance(entry.get(f), dict) and isinstance(has.get(f), dict):
            out.update({(f, k): o for k in entry[f] if (o := _o(has[f].get(k)))})
    for f in ROW:
        if isinstance(entry.get(f), list) and isinstance(has.get(f), list) and len(has[f]) == len(entry[f]):
            out[f] = [_o(o) for o in has[f]]
    return out


def _row(field: str, before: list, now: list, fresh: collections.Counter, w: dict, sid) -> list:
    """The origins of values in a row, after some were added at its end, taken out of it or cut from its start. Changed in any other way, nobody's. Which of two that are the same is the one
    that's left can't be told: if they weren't all learned here, it isn't known. before: [(value, its origin or None)]."""
    out, old, new = [None] * len(now), [identity._text_of(v) for v, _ in before], [identity._text_of(v) for v in now]
    if old == new:
        return [o for _, o in before]
    fresh, end = collections.Counter(fresh), len(now)
    while end and fresh[new[end - 1]]:
        end -= 1
        fresh[new[end]] -= 1
        out[end] = _new(w, sid, field, None, now[end])
    rest = iter(old)
    if not all(x in rest for x in new[:end]):  # (what's left has to be in the order it was)
        return out
    for text in set(new[:end]):
        left, had = [n for n in range(end) if new[n] == text], [o for (_, o), x in zip(before, old) if x == text]
        if len(left) == len(had) or all(_stands(o, w, field, None, now[left[0]]) for o in had):
            for n, o in zip(left, had[len(had) - len(left):]):
                out[n] = o
    return out


def decided(was: dict | None, now: dict, learned=(), w: dict | None = None, sid: str | None = None, back=()) -> dict:
    """An entry as a change leaves it, with its origins → another one. was, now: before and after, as main.py's _update_tune has them. learned: what this session decided, said by whoever
    decides it, for being different isn't enough: ("watts",), ("gfx", key), ("lowered", the value added). sid: the session's name. back: what was kept to go back to (kept): a value that's put back
    has the origin it had there.

    What's the same as before keeps its own, whoever's it is, though nobody can check it now: with the mark lost for a while, or another's, nothing's thrown away. But if it's also what's
    put back, the origin it has now is of the step that's being undone: it goes back to the one it was kept with, known or not. All the rest has none."""
    was, out = was if isinstance(was, dict) else {}, {k: copy.deepcopy(v) for k, v in (now if isinstance(now, dict) else {}).items() if k != "origin"}
    one, rows = set(), {f: collections.Counter() for f in ROW}
    for x in learned:
        if x[0] in ROW:
            rows[x[0]][identity._text_of(x[1])] += 1
        else:
            one.add(tuple(x))
    before, kept_, origin = [(was, _said(was))], [(b, _said(b)) for b in back if isinstance(b, dict)], {}

    def of(place: tuple, value):
        if place in one:
            return _new(w or {}, sid, place[0], place[1] if len(place) > 1 else None, value)
        there = []
        for entry, said in (*before, *kept_):
            v = entry.get(place[0])
            if len(place) > 1:
                v = v.get(place[1]) if isinstance(v, dict) else None
            there.append(said.get(place) if v is not None and _same(v, value) else NOT)
        now_, put = there[0], next((o for o in there[1:] if o is not NOT), NOT)
        if now_ is NOT:
            return None if put is NOT else put
        return now_ if put is NOT or now_ is None else put  # (what isn't known isn't by having been kept the same)
    for f in ONE:
        if _holds(out.get(f)) and (o := of((f,), out[f])):
            origin[f] = o
    for f in EACH:
        if isinstance(out.get(f), dict) and (os_ := {k: o for k, v in out[f].items() if (o := of((f, k), v))}):
            origin[f] = os_
    for f in ROW:
        if isinstance(out.get(f), list) and out[f]:
            has = [(entry[f], said.get(f) or [None] * len(entry[f])) for entry, said in (*before, *kept_) if isinstance(entry.get(f), list)]
            # (put back whole, it's as it was kept; if not, it comes from what there was)
            put = next((list(zip(v, o)) for v, o in has[1 if isinstance(was.get(f), list) else 0:] if _same(v, out[f])), None) if not rows[f] else None
            now_ = list(zip(*has[0])) if isinstance(was.get(f), list) else []
            if put is not None and _same(was.get(f), out[f]):
                put = [(v, o and x) for (v, o), (_, x) in zip(now_, put)]  # (as it was, and as it was kept: as above, one by one)
            os_ = _row(f, now_ if put is None else put, out[f], rows[f], w or {}, sid)
            if any(os_):
                origin[f] = os_
    if origin and not _guess(out):
        out["origin"] = origin
    return out


def kept(part: dict, entry: dict) -> dict:
    """Some values of an entry, to go back to later (check, unspent["was"]), with the origins they have in it. One that isn't the entry's has none. Another dict."""
    return decided(entry, part)


def known(entry: dict, w: dict) -> dict:
    """For each value an entry holds, whether it's known to have been learned here: {field: bool}, {field: {key: bool}}, {field: [bool]}. One of the wrong shape: False."""
    entry = entry if isinstance(entry, dict) else {}
    said, out = _said(entry), {}
    for f in ONE:
        if _holds(entry.get(f)):
            out[f] = _stands(said.get((f,)), w, f, None, entry[f])
    for f in EACH:
        if _holds(entry.get(f)):
            out[f] = {k: _stands(said.get((f, k)), w, f, k, v) for k, v in entry[f].items()} if isinstance(entry[f], dict) else False
    for f in ROW:
        if _holds(entry.get(f)):
            out[f] = [_stands(o, w, f, None, v) for v, o in zip(entry[f], said.get(f) or [None] * len(entry[f]))] if isinstance(entry[f], list) else False
    return out


def accredited(entry: dict, w: dict) -> bool:
    """Whether everything an entry holds was learned here. Holding nothing, there's nothing to know. One value that isn't, and whoever asks has to abstain."""
    def all_(v) -> bool:
        return all(map(all_, v.values())) if isinstance(v, dict) else all(map(all_, v)) if isinstance(v, list) else v
    return all_(known(entry, w))


def bare(entry: dict) -> dict:
    """An entry with none of this, nor what it keeps to go back to: for the panel, the log or anything that leaves the console. Another dict."""
    out = {k: copy.deepcopy(v) for k, v in (entry if isinstance(entry, dict) else {}).items() if k != "origin"}
    if isinstance(out.get("check"), dict):
        out["check"].pop("origin", None)
    if isinstance(out.get("unspent"), dict) and isinstance(out["unspent"].get("was"), dict):
        out["unspent"]["was"].pop("origin", None)
    return out
