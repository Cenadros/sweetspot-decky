"""What the plugin knows of a game as a session closes, as watching.look() takes it (plan block 06, docs/design/b06/WATCHING.md, step 2). Pure: it's given what
main.py's own functions read, it opens nothing, writes nothing, and nothing in the plugin calls it.

What's learned is told apart from what the game's menu or its table say, and it's only gone by if it says that it was learned here."""
from . import identity, optimal, prints

POWER = ("watts", "lowered", "floor")
LEARNED = (*POWER, "gfx", "raised", "no_raise", "spent", "cpu_limited")  # of an entry of tune.json


def _says(gt: dict) -> bool:
    return any(gt.get(k) for k in LEARNED)


def learned_here(gt: dict, device: str) -> bool:
    """Whether what an entry of tune.json holds is known to have been learned on this very console. An estimate, one that doesn't say where, and any on a
    console nobody knows (they aren't signed) aren't."""
    p = gt.get("place")
    return not _says(gt) or device != identity.UNKNOWN and not gt.get("inherited") and not gt.get("estimated") and isinstance(p, (list, tuple)) and bool(p) and p[0] == device


def rows(table: list, scales: dict, written: dict, fixed=(), capped=(), skip=()) -> list:
    """gains.propose()'s rows, from the reference table (main.py's _optimal_table): the ones today's learning would move. written: {key: what Optimize writes}. fixed: the player's.
    capped: at their most by the table alone (never by what was learned: that's limits["no_raise"]). skip: the ones it can't write, or that would bring frame generation."""
    out = []
    for r in table:
        sc = scales.get(r["key"])
        base = written.get(r["key"], r.get("optimal"))
        if r["key"] in fixed or r["key"] in skip or None in (optimal.shift(sc, base, -1), optimal.shift(sc, base, 1)):
            continue
        out.append({"key": r["key"], "category": r["category"], "scale": sc, "also": list(r.get("also") or []), "cap": r["key"] in capped})
    return out


def game(goal: str, device: str, values: dict, look: dict, io: dict, table: list, learned: dict, whole: dict | None = None, mark: str | None = None, hidden=(), limits: dict | None = None) -> dict:
    """watching.look()'s game. values: {key: value}, all the file says now, or {} if it can't be read. look, io: prints.now()'s. table: rows()'s. learned: the entry of
    tune.json for this way of playing, as it was before this session taught it anything. limits: what the console takes ("min_w", "max_w", "step_w") and "fps_lower"."""
    places: dict = {}
    for e in look["entries"]:
        places.setdefault(e["key"], set()).add(e["file"])
    out = {"goal": goal, "values": dict(values), "rows": table, "fixed": sorted(look.get("fixed") or ()), "hidden": sorted(hidden), "mark": mark, "whole": whole,
           # (a key that's in two files: nobody says which, and it isn't followed)
           "files": {k: next(iter(fs)) for k, fs in places.items() if len(fs) == 1},
           "print": prints.now(look, io)["print"], "prints": prints.steps(look, io, table, values) if values else {},
           "limits": {**(limits or {}), "last_raised": (learned.get("raised") or [None])[-1], "last_lowered": (learned.get("lowered") or [None])[-1],
                      "undo_first": learned.get("spent"), "floor": learned.get("floor"), "no_raise": list(learned.get("no_raise") or [])}}
    if not learned_here(learned, device):
        out["unsure"] = True
    for k, v in (("checking", learned.get("check")), ("cpu_limited", learned.get("cpu_limited"))):
        if v:
            out[k] = True
    return out


def beside_real(said: dict, real: dict | None, moves: dict | None = None) -> str:
    """What watching said of today's learning, next to what it really did with the same session. real: {"kind", and "key", "steps" or "watts"}, or None. moves: {key: value} it
    left recommended: two steps down from the last but one are the same as one. "same" | "abstained" (it said why: no_today) | "other"."""
    if said.get("no_today"):
        return "abstained"
    mine, real = said.get("today") or {}, real or {}
    if mine.get("kind") != real.get("kind") or mine.get("watts") != real.get("watts") or mine.get("key") != real.get("key"):
        return "other"
    if moves is None:
        return "same" if mine.get("steps") == real.get("steps") else "other"
    return "same" if {k: optimal._norm(v) for k, v in said["today_moves"].items()} == {k: optimal._norm(v) for k, v in moves.items()} else "other"
