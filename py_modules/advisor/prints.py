"""The graphics' print as sessions have it (main.py, _gfx_now), of the files as they are and as they'd be with a change (plan block 06,
docs/design/proposals/README.md). Pure: it opens nothing, and main.py only calls whole(), to note it with each session. It's given the texts, already read, and main.py's own readers
and writers (GETTERS, SETTERS): what a value is and how it's written is theirs, and isn't said again here.

A print goes over the text of each value: 0.50 and 0.5 are the same setting and not the same print. So the one there'd be is worked out as it'd
come to be: written on a copy, everything Optimize would write with it, and read again. When that isn't sure, there's none, and why."""
from . import evidence, gains, identity, optimal

UE_COPY = "CustomScalabilityGroupSettings"  # Unreal's second place for the sg.* groups: main.py moves it along by its label


def _alike(a, b) -> bool:
    """One value, written either way (as main.py's _same_value)."""
    return optimal._norm(a) == optimal._norm(b) or optimal._num(a) is not None and optimal._num(a) == optimal._num(b) and optimal._word(a) is None


def _own(e: dict) -> str:
    return f"{e['file']}::{e['key']}"  # as main.py's _gkey


def _place(look: dict, file) -> str | None:
    """The file it really is: two names may be of one ({user}/... and {prefix}/...)."""
    p = (look.get("places") or {}).get(file)
    return None if p is None else str(p)


def _texts(look: dict) -> dict:
    return {str(k): None if t is None else t.replace("\r\n", "\n") for k, t in (look.get("texts") or {}).items()}


def _read(look: dict, io: dict, texts: dict) -> list:
    """[(entry, its value or None)] of what the priority writes and the game doesn't set by itself."""
    theirs, out = set(look.get("game_sets") or ()), []
    for e in look["entries"]:
        if _own(e) in theirs:
            continue
        text = texts.get(_place(look, e["file"]))
        try:
            v = io[e["format"]][0](text, e["key"]) if text is not None else None
        except Exception:  # noqa: BLE001  (a file that isn't in the shape it should be: as _gfx_now, it isn't known)
            v = None
        out.append((e, v))
    return out


def _one_each(look: dict) -> bool:
    """Each place is another file for sure. Through a linked folder two of them may be the same one: each would be written from its own copy, and the last one
    undoes the other. With more than one, where each really leads has to be said."""
    places = {_place(look, e["file"]) for e in look["entries"]}
    real = [(look.get("real") or {}).get(p) for p in places]
    return len(places) == 1 or None not in real and len(set(map(str, real))) == len(places)


def _print(read: list) -> str | None:
    return identity.classic([(e["file"], e["key"], v) for e, v in read])


DAMAGED = (KeyError, TypeError, AttributeError, ValueError, IndexError)  # what's given isn't what it should be: nothing is told from it


def now(look: dict, io: dict) -> dict:
    """The print there is → {"state": "confirmed" | "unknown", "print"}: what _gfx_now says of the same files, but for whether they're the
    priority's own values and a file it can't interpret. look: {"entries": the priority's files as the profile has them ({"file", "key",
    "format", "value", "label"}), "places": {file: its path, as _expand says it}, "real": {place: where it leads, links followed}, "texts": {place: what it says, or None}, "game_sets": ["file::key"
    the game sets by itself], "fixed": keys the player set, "mirrors": {key: [the ones that go with it]}, "captured": they're the player's own}.
    io: {format: (reads, writes)}."""
    try:
        p = _print(_read(look, io, _texts(look)))
    except DAMAGED:
        p = None
    return {"state": "confirmed", "print": p} if p else {"state": "unknown", "print": None}


MARKS = 100  # settings that matter, in one game: with more they'd fill the history, and none is kept ("many")
ROWS = 3000  # and what a file says, of anything: one with more isn't a settings file to be read twice a session


def whole(look: dict, io: dict, every, name) -> dict:
    """identity.graphics() of all the settings' files say. look: now()'s, with "files": [(file, format)] and "mine": {"file::key"} any of the priorities
    writes. every(format, text) → [(key, value)], each time the file says it. name(format, key) → its readable name. One that can't be read: it isn't
    known."""
    texts, theirs, mine = _texts(look), set(look.get("game_sets") or ()), set(look.get("mine") or ())
    names: dict = {}  # {place: the name it goes by}: one file with two names is one
    for f in (*(e["file"] for e in look["entries"]), *(f for f, _ in look["files"])):
        names.setdefault(_place(look, f), f)
    own = {(_place(look, e["file"]), e["key"]): e for e in look["entries"]}
    aka = lambda keys: {(_place(look, f), k) for f, _, k in (x.partition("::") for x in keys)}  # noqa: E731
    theirs, mine = aka(theirs), aka(mine)
    rows, done = [], set()
    try:
        for f, fmt in [(e["file"], e["format"]) for e in look["entries"]] + list(look["files"]):
            at = _place(look, f)
            if (at, fmt) in done:
                continue
            done.add((at, fmt))
            said = list(every(fmt, texts[at])) if texts.get(at) is not None else None
            if len(said or []) > ROWS:
                return {**identity.graphics([]), "why": "many"}
            if said is None and not any(p == at for p, _ in own):
                raise ValueError("a file that isn't there, or can't be read")
            for key, v in said or []:
                rows.append({"file": names[at], "key": key, "name": name(fmt, key), "value": v, "mine": (at, key) in mine, "game": (at, key) in theirs})
            for (p, key), e in own.items():
                if p == at and e["format"] == fmt:  # as today's print reads it, too: if the file says it in two ways, it's seen
                    v = io[fmt][0](texts[at], key) if said is not None else None
                    rows.append({"file": names[at], "key": key, "name": name(fmt, key), "value": v, "mine": True, "game": (at, key) in theirs})
    except Exception:  # noqa: BLE001  (a file that isn't in the shape it should be)
        return {**identity.graphics([]), "why": "unread"}
    g = identity.graphics(rows, mirrors=look.get("mirrors"))
    return {**g, "marks": {}, "game": [], "print": None, "why": "many"} if len(g["marks"]) > MARKS else g


def _fit(value, to):
    """The new value in the type the profile has it in (as main.py's _apply_tune)."""
    if isinstance(value, bool):
        return str(to).strip().lower() in ("true", "1", "on", "yes", "enabled")
    n = optimal._num(to) if isinstance(value, (int, float)) else None
    return to if n is None else int(n) if float(n).is_integer() else n


def written(look: dict, io: dict) -> str | None:
    """The print there'd be if Optimize wrote these same graphics again, in its own form. None: it'd write something else, or it can't be told."""
    try:
        texts = _texts(look)
        read = _read(look, io, texts)
        return None if _print(read) is None or not _one_each(look) or _write(look, io, texts, read, {}) else _print(_read(look, io, _texts({"texts": texts})))
    except DAMAGED:
        return None


def _write(look: dict, io: dict, texts: dict, read: list, to: dict) -> str | None:
    """Writes on the copies all that Optimize would, each in the profile's own form: it counts in the text though it means the same. to: {(place,
    key): the move}. Why it can't be told, if it can't."""
    for e, v in read:
        at = (_place(look, e["file"]), e["key"])
        if e.get("value") is None:
            return "no_value"
        want = _fit(e["value"], to[at]["to"]) if at in to else e["value"]
        if at not in to and not _alike(v, want):
            return "others_pending"
        try:
            texts[at[0]] = io[e["format"]][1](texts[at[0]], e["key"], want)
        except Exception:  # noqa: BLE001  (its writer can't: there's no knowing how it'd be left)
            return "cant_write"
    for e, v in _read(look, io, _texts({"texts": texts})):
        at = (_place(look, e["file"]), e["key"])
        if v is None or not _alike(v, to[at]["to"] if at in to else e["value"]):
            return "not_taken"
    return None


def _group(look: dict, key: str) -> set:
    """A key with all that go with it, whichever of them says so."""
    out, more = set(), {key}
    while more:
        k = more.pop()
        out.add(k)
        more |= ({x for a, also in (look.get("mirrors") or {}).items() if k in (a, *also) for x in (a, *also)}) - out
    return out


def after(look: dict, io: dict, moves: list, half: bool = False) -> dict:
    """The print there'd be with a change → {"print", "kept": the one it'd have if the rest stayed as it's
    said in the file now (0.50 where Optimize writes 0.5): the same graphics, that sessions from before may go by, "why": why there's none}. moves: [{"file" (None: it's only in one), "key", "from", "to"}],
    each key that moves, its mirrors too. half: what the player set of a pair may be left out, as today's learning does (never what a test moves).
    why: "unknown_now", "no_change", "not_written" (the priority doesn't write one of them), "which_file" (the same key in another file, and it
    isn't said), "two_ways" (a key given twice), "fixed", "captured", "the_games", "moved_since" (it isn't at "from"), "split" (what goes together doesn't
    agree now, or wouldn't), "mirror_left_out", "no_value", "others_pending" (Optimize would write something else too), "cant_write", "not_taken" (read
    again, it isn't what was written), "one_file" (two places may be the same file), "damaged"."""
    try:
        return _after(look, io, moves, half)
    except DAMAGED:
        return {"print": None, "kept": None, "why": "damaged"}


def _after(look: dict, io: dict, moves: list, half: bool) -> dict:
    def no(why):
        return {"print": None, "kept": None, "why": why}
    texts = _texts(look)
    read = _read(look, io, texts)
    if _print(read) is None:
        return no("unknown_now")
    if look.get("captured"):
        return no("captured")
    if not _one_each(look):
        return no("one_file")
    if not moves:
        return no("no_change")
    theirs, to = set(look.get("game_sets") or ()), {}
    for m in moves:
        there = [e for e in look["entries"] if e["key"] == m["key"] and (m.get("file") is None or _place(look, e["file"]) == _place(look, m["file"]))]
        if not there or m.get("file") is not None and _place(look, m["file"]) is None:
            return no("not_written")
        if any(_own(e) in theirs for e in there):
            return no("the_games")
        at = (_place(look, there[0]["file"]), m["key"])
        if at in to:
            return no("two_ways")
        to[at] = m
    # what's learned is kept by its key: with one of its places left out, that one would move all the same
    if any(e["key"] == k and _own(e) not in theirs and (_place(look, e["file"]), k) not in to for e in look["entries"] for _, k in to):
        return no("which_file")
    keys = {k for _, k in to}
    fixed = set(look.get("fixed") or ())
    if keys & fixed:
        return no("fixed")
    # what's learned doesn't move Unreal's second place from under a group the player set (main.py's _apply_tune)
    own = {(_place(look, e["file"]), e.get("label")) for e in look["entries"] if e["key"] in fixed and e["key"].rpartition("/")[2].startswith("sg.")}
    if any(UE_COPY in e["key"] and e["key"] in keys and e.get("label") and (_place(look, e["file"]), e["label"]) in own for e in look["entries"]):
        return no("fixed")
    left = fixed if half else set()
    whole = set().union(*(_group(look, k) for k in keys))
    labels = {e.get("label") for e in look["entries"] if e["key"] in keys}  # (with none, or one that several have, main.py doesn't move it: which would be left isn't told either)
    if whole - keys - left or any(UE_COPY in e["key"] and e.get("label") in labels and e["key"] not in keys | left for e in look["entries"]):
        return no("mirror_left_out")
    here = {(_place(look, e["file"]), e["key"]): v for e, v in read}
    for at, m in to.items():
        if m.get("to") is None or m.get("from") is None:
            return no("no_value")
        if not _alike(here[at], m["from"]):
            return no("moved_since")
        if _alike(m["from"], m["to"]):
            return no("no_change")
    for k in keys:
        g = [at for at in to if at[1] in _group(look, k)]
        if any(not _alike(here[g[0]], here[at]) or not _alike(to[g[0]]["to"], to[at]["to"]) for at in g):
            return no("split")
    if (why := _write(look, io, texts, read, to)):
        return no(why)
    then = _read(look, io, _texts({"texts": texts}))
    # the rest as it's said now, too: it's how the same graphics were named before anything was written
    return {"print": _print(then), "kept": _print([(e, w if (_place(look, e["file"]), e["key"]) in to else v) for (e, v), (_, w) in zip(read, then)]), "why": None}


def steps(look: dict, io: dict, rows: list, values: dict) -> dict:
    """The prints of what may be proposed → {gains.fingerprint(the values there'd be): [the print there'd be, and any
    other the same graphics may go by]}, for proposals.choose
    (game["prints"]). rows: gains.propose()'s. values: {key: value} in the file. The values there are now, and each setting one and two steps each way, with all that go with it. One
    that can't be told isn't there. Of a pair the player set a key of, the other by itself, that today's learning moves."""
    try:
        return _steps(look, io, rows, values)
    except DAMAGED:
        return {}


def _steps(look: dict, io: dict, rows: list, values: dict) -> dict:
    out: dict = {}
    # all that's known to go together, by the files and by every row, one that comes twice too: none takes another's place
    mirrors = {k: set(also) for k, also in (look.get("mirrors") or {}).items()}
    for r in rows:
        mirrors.setdefault(r["key"], set()).update(r.get("also") or ())
    look = {**look, "mirrors": {k: sorted(also) for k, also in mirrors.items()}}
    if any(e["key"] in values and (v is None or not _alike(v, values[e["key"]])) for e, v in _read(look, io, _texts(look))):
        return out  # they aren't the file's any more
    here = [now(look, io)["print"], written(look, io)]
    if here[0]:
        out[gains.fingerprint(values)] = [p for p in dict.fromkeys(here) if p]
    for r in rows:
        keys = [k for k in (r["key"], *(r.get("also") or [])) if k not in (look.get("fixed") or ())]
        if r["key"] not in keys or any(k not in values for k in keys):
            continue
        for n in (-2, -1, 1, 2):
            v = optimal.shift(r.get("scale"), values[r["key"]], n)
            if v is None or _alike(v, values[r["key"]]):
                continue
            moves = [{"file": _place_of(look, k), "key": k, "from": values[k], "to": v} for k in keys]
            p = after(look, io, moves, half=True)
            if p["print"]:
                out[gains.fingerprint({**values, **{k: v for k in keys}})] = list(dict.fromkeys([p["print"], p["kept"]]))
    return out


def _place_of(look: dict, key: str):
    """The file of a key that's only in one; if it's in several, nobody says which."""
    files = {_place(look, e["file"]): e["file"] for e in look["entries"] if e["key"] == key}
    return next(iter(files.values())) if len(files) == 1 else None


def context(ctx: dict | None, build, gfx: dict) -> list | None:
    """How it'd be played now, as evidence.same_config says it of a session, for proposals.choose (game["context"]). ctx: what main.py notes of
    a session (_played_ctx), taken at this moment; build: Steam's, or None. gfx: now()'s. None: part of it isn't known.
    It takes no session, and there's nothing of the last one in it: something that says how it went is refused."""
    if not isinstance(ctx, dict) or not isinstance(gfx, dict) or {"ctx0", "ctx1", "at", "fps", "min", "perf"} & set(ctx):
        return None
    c = {**ctx, "gfx": {"state": gfx.get("state"), "print": gfx.get("print")}}
    try:
        return evidence.same_config({"ctx0": c, "ctx1": c, "build": build})
    except DAMAGED:
        return None
