"""What's known of an entry of tune.json (transition.py's notes), told apart from what the entry says and put back next to it (plan block 06, docs/design/b06/NOTES.md). Pure: it's given entries and notes and
gives back others; it reads and writes nothing. The plugin calls plain(), to read what's learned; the rest, only for whoever gives _update_tune a `note`, and nobody in it does yet.

They're kept in the entry, and they aren't for who works on it: main.py puts unspent["was"] back over an entry, or makes an estimate of it, with whatever there is in it, and whose its values were would go over
whose the ones there are now are. So they're taken apart as it's read, and put together as it's kept. It judges none of them: whether they're worth anything is for origin.py and support.py to say."""
import copy

from . import outward

# where each goes in an entry, and what it's called among the notes
PLACES = (((), "origin", ()), ((), "support", ()), (("check",), "origin", ("check",)), (("check",), "fresh", ("check",)), (("unspent", "was"), "origin", ("unspent",)))


def _at(x, path: tuple):
    """What there is in there, if it's something that things are put in. None: there's no such place."""
    for k in path:
        x = x.get(k) if isinstance(x, dict) else None
    return x if isinstance(x, dict) else None


def apart(entry) -> tuple:
    """An entry → (what it says, its notes as transition.moved() takes them). By where they are and never by their name wherever it is: a game may have settings called the same. One of no shape that a note has is let go,
    and so is any by those names where nobody puts it (outward.py takes it for one). Both are others."""
    notes: dict = {}
    for path, name, among in PLACES:
        x = (_at(entry, path) or {}).get(name)
        if isinstance(x, dict) and x:
            to = notes
            for k in among:
                to = to.setdefault(k, {})
            to[name] = copy.deepcopy(x)
    return outward.tune(entry), notes


def together(entry, notes) -> dict:
    """An entry with those notes, each where it goes, in the place of any it had → another one. The ones of a check or of an offer that the entry hasn't got have nowhere to go, and no place is made for them: what it says
    is just what it said."""
    out = outward.tune(entry)
    for path, name, among in PLACES:
        x, to = (_at(notes, among) or {}).get(name), _at(out, path)
        if isinstance(x, dict) and x and to is not None:
            to[name] = copy.deepcopy(x)
    return out


def plain(game) -> dict:
    """All the entries of a game, by what they say alone: what an estimate is to be made of. Another one."""
    return {k: outward.tune(v) if isinstance(v, dict) else copy.deepcopy(v) for k, v in game.items()} if isinstance(game, dict) else {}
