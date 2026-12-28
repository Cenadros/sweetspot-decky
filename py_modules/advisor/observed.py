"""What the plugin knows of a game as a session closes, as watching.look() takes it (plan block 06, docs/design/b06/WATCHING.md, step 2). Pure: it's given what
main.py's own functions read, it opens nothing, writes nothing, and nothing in the plugin calls it.

What's learned is told apart from what the game's menu or its table say. And it's only gone by if it was seen being learned: an entry of tune.json says where it was played last, and
not where what's in it was learned."""
from . import identity, optimal, prints, watching

LEARNED = ("watts", "lowered", "floor", "gfx", "raised", "no_raise", "spent", "cpu_limited")  # of an entry of tune.json
AN_UPDATE = ("settled", "check", "checked", "note", "cpu_limited", "floor", "no_raise")  # what main.py forgets with another version of the game


def _holds(gt: dict) -> list:
    return [gt.get(k) or None for k in LEARNED]


def _seal(way: list, gt: dict, device: str, mark: str | None) -> str | None:
    """Of what an entry holds, for that way of playing on this very console. None: nobody could say it's this one."""
    if device == identity.UNKNOWN and not identity.is_mark(mark):
        return None
    return identity.signed(mark if device == identity.UNKNOWN else device, "origin", [way, _holds(gt)])


def learned_here(origins: dict | None, way: list, gt: dict, device: str, mark: str | None = None) -> bool:
    """Whether all that an entry holds was seen being learned here. Holding nothing, there's nothing to know. way: [game, priority, target, evidence.context()]."""
    seal = _seal(way, gt, device, mark)
    return not any(_holds(gt)) or seal is not None and (origins or {}).get(_name(way)) == seal


def _name(way: list) -> str:
    return identity.signed("", "way", way)


def attest(origins: dict | None, way: list, before: dict, after: dict, device: str, mark: str | None = None) -> dict:
    """A session that was watched is over: what the entry holds now was learned here if what it held before was, for all that came since came of it. If it wasn't, none of it is: what
    came from elsewhere is still in there. → the new origins, to be kept with what's watched. The first one always comes from an entry with nothing in it."""
    out = {k: v for k, v in (origins or {}).items() if k != _name(way)}
    seal = _seal(way, after, device, mark)
    return {**out, _name(way): seal} if any(_holds(after)) and seal is not None and learned_here(origins, way, before, device, mark) else out


def rows(table: list, scales: dict, written: dict, fixed=(), capped=(), skip=(), mirrors: dict | None = None, values: dict | None = None, able=lambda k: True, brings=lambda k, v: False) -> list:
    """gains.propose()'s rows, from the reference table (main.py's _optimal_table): the ones today's learning would move. written: {key: what Optimize writes}. fixed: the player's.
    capped: at their most by the table alone (never by what was learned: that's limits["no_raise"]). skip: the ones it can't write, or that would bring frame generation. mirrors: {key: [the ones that go
    with it]}, whichever says it: Unreal's group and its second place, that Optimize moves together though the table and what's learned only name the group.
    values: {key: value} in the file. able: whether Optimize could write a key it doesn't yet; brings: whether a value brings frame generation."""
    out, along = [], _along(mirrors)
    for r in table:
        sc = scales.get(r["key"])
        base = base_of(r, written, values)
        if r["key"] in fixed or r["key"] in skip or None in (optimal.shift(sc, base, -1), optimal.shift(sc, base, 1)):
            continue
        own = [r["key"], *(r.get("also") or [])]
        also = list(dict.fromkeys([*own[1:], *(y for x in own for y in along.get(x, ()) if y != r["key"])]))
        second = [k for k in also if k not in own]  # only the files say that it goes along: it has no scale nor place of its own in the table
        scaled = {k: scales.get(k) for k in own[1:] if scales.get(k) != sc}  # (none: it can't be told where a step takes it, and it isn't its companion's)
        out.append({"key": r["key"], "category": r["category"], "scale": sc, "also": also, "cap": r["key"] in capped, **({"second": second} if second else {}), **({"scales": scaled} if scaled else {})})
        unable, barred = [k for k in own[1:] if k not in written and not able(k)], {}
        for k in also:
            v = written.get(k, (values or {}).get(k))
            to = [optimal.shift(sc if k in second else scales.get(k), v, n) for n in (-2, -1, 1)] if v is not None else []
            if no := [x for x in to if x is not None and not watching.equal(x, v) and brings(k, x)]:
                barred[k] = no
        out[-1].update({k: v for k, v in (("unable", unable), ("barred", barred)) if v})
    return out


def base_of(r: dict, written: dict, values: dict | None):
    """What a step of a row of the table starts from, as main.py: what Optimize writes; if it doesn't, what the file has, for some that go together, or the reference."""
    return written.get(r["key"], (values or {}).get(r["key"]) if r.get("also") and values is not None else r.get("optimal"))


def _along(mirrors: dict | None) -> dict:
    out: dict = {}
    for k, also in (mirrors or {}).items():
        for x in (k, *also):
            out.setdefault(x, []).extend(y for y in (k, *also) if y != x)
    return out


def rest_up(table: list, scales: dict, written: dict, learned: dict, fixed=(), mirrors: dict | None = None) -> list:
    """Some that go together, raised as one, whose first is the player's by now: rows() leaves them out, and the way back is for the rest, from what they were raised to ("from"). As main.py's rest_up, in _learn_from."""
    gfx, along = learned.get("gfx") or {}, _along(mirrors)
    return [{"key": r["key"], "category": r["category"], "scale": scales.get(r["key"]), "also": list(dict.fromkeys([*r["also"], *(y for x in r["also"] if x not in fixed for y in along.get(x, ()) if y != r["key"])])), "from": gfx[r["key"]]} for r in table
            if r.get("also") and r["key"] in fixed and r["key"] in gfx and any(k not in fixed and k in gfx and k in written and watching.equal(written[k], gfx[k]) for k in r["also"])]


def goes_back(raised: list, rows: list, by_the_game=()) -> str | None:
    """The last raise that can be taken back, as main.py: not one that's the player's by now, nor, while there's another, one that Optimize doesn't write. rows: rows(), and rest_up()."""
    can = {r["key"]: {r["key"], *(r.get("also") or [])} for r in rows}
    left = [k for k in raised if k in can]
    return ([k for k in left if not can[k] & set(by_the_game)] or left or [None])[-1]


def left_apart(table: list, kept: list, scales: dict, written: dict, values: dict, fixed=(), able=lambda k: True, brings=lambda k, v: False) -> bool:
    """Some that go together were left out of rows() (kept) before being looked at as a whole, and any of them, not the player's, still could go down: main.py's could(), in _learn_from.
    One that isn't among them can't say so by itself, and it's no reason for more power."""
    def could(k):
        v = written.get(k, values.get(k))
        to = optimal.shift(scales.get(k), v, -1) if v is not None and k not in fixed and (k in written or able(k)) else None
        return to is not None and not watching.equal(to, v) and not brings(k, to)
    there = {r["key"] for r in kept}
    return any(could(k) for r in table if r.get("also") and r["key"] not in there for k in (r["key"], *r["also"]))


def game(goal: str, device: str, values: dict, look: dict, io: dict, table: list, learned: dict, whole: dict | None = None, mark: str | None = None, hidden=(), limits: dict | None = None,
         sure: bool = False, version=None, target=None, apart: bool = False, rest: list | None = None, file: str | None = None) -> dict:
    """watching.look()'s game. values: {key: value}, all the file says now, or {} if it can't be read. look, io: prints.now()'s. table: rows()'s. learned: the entry of
    tune.json for this way of playing, as it was before this session taught it anything. sure: learned_here(). apart: left_apart(). rest: rest_up(). file: where Optimize would write a setting that its priority doesn't list. version, target: the session's. limits: what the console takes ("min_w", "max_w", "step_w") and "fps_lower"."""
    if version and learned.get("build") and learned["build"] != version:
        learned = {**{k: v for k, v in learned.items() if k not in AN_UPDATE}, "votes": []}
    places: dict = {}
    for e in look["entries"]:
        places.setdefault(e["key"], set()).add(e["file"])
    sets = look.get("game_sets") or ()
    theirs = sorted({e["key"] for e in look["entries"] if f"{e['file']}::{e['key']}" in sets} | {k for r in table for k in (r["key"], *(r.get("also") or [])) if k not in places and f"{file}::{k}" in sets})  # (main.py's _gkey)
    back = goes_back(learned.get("raised") or [], [*(rest or []), *table], theirs)
    one = next((r for r in rest or [] if r["key"] == back), None)
    free = [k for k in one["also"] if k not in (look.get("fixed") or ())] if one else []
    going = [*table, *([{**one, "key": free[0], "also": [one["key"], *(k for k in one["also"] if k != free[0])]}] if free else [])]  # (for its print: it's told by the ones that would move)
    out = {"goal": goal, "values": dict(values), "rows": table, "fixed": sorted(look.get("fixed") or ()), "hidden": sorted(hidden), "mark": mark, "whole": whole,
           # (a key that's in two files: nobody says which, and it isn't followed)
           "files": {k: next(iter(fs)) for k, fs in places.items() if len(fs) == 1},
           "print": prints.now(look, io)["print"], "prints": prints.steps(look, io, going, values) if values else {},
           "limits": {**(limits or {}), "last_raised": back, "last_lowered": (learned.get("lowered") or [None])[-1],
                      "undo_first": learned.get("spent"), "floor": learned.get("floor"), "no_raise": list(learned.get("no_raise") or [])},
           "votes": [[v.get(k) for k in ("kind", "power", "as")] for v in learned.get("votes") or []], "settled": bool(learned.get("settled"))}
    if theirs:
        out["by_the_game"] = theirs
        if said := {e["key"]: e["value"] for e in look["entries"] if e["key"] in theirs and "value" in e}:
            out["writes"] = said  # what the plugin goes by, though the file has the game's: it's what a step of them starts from
    if one:
        out["rest"] = one
    if apart:
        out["apart"] = True
    if not sure:
        out["unsure"] = True
    elif device == identity.UNKNOWN:
        out["limits"] = watching.sign_learned(out["limits"], mark)
    for k, v in (("checking", (learned.get("check") or {}).get("target", target) == target and learned.get("check")), ("cpu_limited", learned.get("cpu_limited"))):
        if v:
            out[k] = True
    return out


def why_blind(profile: dict | None, formats, there: bool, entries: list) -> str | None:
    """Why there's nothing to say of a game's graphics. Not finding them is no fault of the session: it's measured, and kept, all the same. formats: the ones that can be read.
    there: its file is where it says. entries: what its priority would write."""
    spec = (profile or {}).get("capture")
    if not profile:
        return "no_profile"  # nothing known of it yet: a new game, or one with nothing to be found
    if (profile.get("unsupported") or {}).get("file"):
        return "format_unknown"  # (who read it says so, and left it out)
    if not spec or not spec.get("file"):
        return "no_settings_file"
    if spec.get("format") not in formats:
        return "format_unknown"
    if not there:
        return "file_missing"
    return None if entries else "not_editable"


def blind(goal: str, why: str, mark: str | None = None, limits: dict | None = None, learned: dict | None = None) -> dict:
    """The game when there's nothing to go by of its graphics (why_blind): nothing's offered, nothing's said for today's learning, and what was going on stays."""
    return {"goal": goal, "values": {}, "rows": [], "fixed": [], "hidden": [], "mark": mark, "whole": None, "files": {}, "print": None, "prints": {}, "limits": dict(limits or {}), "blind": why,
            "votes": [[v.get(k) for k in ("kind", "power", "as")] for v in (learned or {}).get("votes") or []], "settled": bool((learned or {}).get("settled"))}


def beside_real(said: dict, real: dict | None, moves: dict | None = None) -> str:
    """What watching said of today's learning, next to what it really did with the same session. real: {"kind", and "key", "steps" or "watts"}, or None. moves: {key: value} it
    left recommended: two steps down from the last but one are the same as one. "same" | "abstained" (it said why: no_today) | "other"."""
    if said.get("no_today"):
        return "abstained"
    mine, real = said.get("today") or {}, real or {}
    if mine.get("kind") != real.get("kind") or mine.get("watts") != real.get("watts") or mine.get("key") != real.get("key") \
            or mine.get("kind") == "cant_reach" and mine.get("fps") != real.get("fps"):
        return "other"
    if moves is None:
        return "same" if mine.get("steps") == real.get("steps") else "other"
    return "same" if {k: optimal._norm(v) for k, v in said["today_moves"].items()} == {k: optimal._norm(v) for k, v in moves.items()} else "other"
