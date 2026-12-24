"""What's known of an entry of tune.json once something has changed it (plan block 06, docs/design/b06/TRANSITION.md): origin.py's notes of each value and support.py's of each vote and look, taken
from one entry to the next by what main.py says it decided (DECISION.md). Pure: it's given what there was and what there is, and gives back other notes; it never gives back an entry, for it has no say in
what's learned. It reads and writes nothing, and nothing in the plugin calls it.

A value a session decided is signed only if all that it was decided with is known to be of here too: its votes or its looks (support.judged), the step that was being checked, and the value it was taken from.
If any of it isn't, the value is nobody's: it's learned all the same, and nobody says where."""
from . import identity, origin, support

# what's happened to an entry
SESSION = "session"  # one taught it something, or nothing: said has it
BACK = "back"        # an offer nobody applied was taken back (_withdraw_spend): what unspent["was"] kept is put back
OTHER = "other"      # anything else: nobody learned anything

# what each kind of decision may have learned. Anything else it's said to have, isn't
_LEARNS = {"power": ("watts", "lowered", "spent", "floor"), "gfx": ("gfx", "raised", "mirrors", "spent", "no_raise"), "settled": ("settled", "settled_as"), "checked": ("checked",), "undo": ("cpu_limited",)}


def moved(notes: dict | None, before: dict | None, was: dict | None, now: dict | None, w: dict, event: str, said: dict | None = None, row: dict | None = None, rows=(), places: dict | None = None) -> dict:
    """→ {"notes": the ones the entry has now, "credited": whether what this session decided is signed as its own (None: it decided nothing), "why": of what isn't, what was missing}.

    notes: the ones it had, as this gave them: {"origin", "support", "check": {"origin", "fresh"}, "unspent": {"origin"}}, each only if there's any. before: the entry as it was in the file. was: as main.py
    worked on it, its own filters gone through, or an estimate. now: as it's left. w: origin.who(). event: SESSION, BACK or OTHER. said, row, rows, places: as support.judged() takes them, of a session."""
    notes, before, was, now, w, said, row = (support._dict(x) for x in (notes, before, was, now, w, said, row))
    rows = support._list(rows)
    gone = _undone(rows)
    had = {k: _without(support._dict(notes.get(k)), gone) for k in ("origin", "check", "unspent")}
    # what main.py leaves out of it before it's worked on, and what it puts in it, go through the same
    start = origin.decided({**before, "origin": had["origin"]}, was)
    learned, sid, back, credited, why = [], None, [], None, None
    if event == SESSION:
        learned = _learned(said, _fresh(had["check"], was, w))
        if learned:
            credited, why = _stands(support.judged(notes.get("support"), was, said, w, row, rows, places), said, start, w)
            sid = support._sid(row) if credited else None
        if said.get("kind") == "undo":
            back = [_step(was.get("check"), had["check"])]
    elif event == BACK and isinstance(was.get("unspent"), dict):
        back = [{**support._dict(was["unspent"].get("was")), "origin": support._dict(had["unspent"].get("origin"))}]
    out = {"origin": origin.decided(start, now, learned, w, sid, back).get("origin"),
           "support": support.counted(notes.get("support"), was, now, said if event == SESSION else {"voted": False}, w, row)}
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


def _fresh(notes: dict, was: dict, w: dict) -> list:
    """The settings the entry said nothing of before the step that's being checked, as far as that very check noted it here."""
    check = support._dict(was.get("check"))
    return [k for k in _keys(check) if support._stands(support._dict(notes.get("fresh")).get(k), w, "fresh", [support._which(check), k])]


def _learned(said: dict, fresh: list) -> list:
    """What a session decided, as origin.decided() takes it. As a step is undone, the settings that the entry said nothing of are given a value by this session; the others go back to what was kept."""
    kind = said.get("kind") if isinstance(said.get("kind"), str) else None
    went = [k for x in support._list(said.get("moved")) if isinstance(k := support._dict(x).get("key"), str)]
    out = [tuple(x) for x in support._list(said.get("decided")) if isinstance(x, (list, tuple)) and x and x[0] in _LEARNS.get(kind, ())
           and (len(x) == 1 if x[0] in origin.ONE else len(x) == 2 and (x[0] in origin.ROW or isinstance(x[1], str))) and (x[0] != "gfx" or x[1] in went)]
    return [*out, *(("gfx", k) for k in went if k in fresh)] if kind == "undo" else out


def _stands(judged: dict, said: dict, start: dict, w: dict) -> tuple:
    """Whether what was decided can be said to be of here → (that, what's missing if not)."""
    if not judged["credited"]:
        bad = next((x["state"] for x in judged["supports"] if x["state"] != support.PROVED), None)
        return False, bad or "together"
    knows = origin.known(start, w)
    if said["kind"] in ("checked", "undo"):
        gfx = knows.get("gfx") if isinstance(knows.get("gfx"), dict) else {}
        return (True, None) if all(gfx.get(k) for k in _keys(start.get("check"))) else (False, "step")
    if (taken := said.get("taken")):
        field = taken[0] if isinstance(taken, (list, tuple)) and len(taken) == 2 and isinstance(taken[0], str) else None
        known = knows.get(field)
        if field == "floor":
            fine = known is True and origin._same(start.get("floor"), taken[1])
        else:  # (the last one of its row is the one that's gone back to)
            fine = field in ("lowered", "raised") and isinstance(known, list) and known[-1:] == [True] and origin._same(start[field][-1], taken[1])
        if not fine:
            return False, "taken"
    return True, None
