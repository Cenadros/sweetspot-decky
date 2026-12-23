"""Which session it is, and which graphics it was played with (plan block 06, docs/design/b06/INTEGRATION.md). Pure: nothing calls it yet,
and it reads and writes nothing.

A session has a random name of its own. When the plugin is reloaded with the game open, it's still that session if the launch can be
told; if it can't, nobody says it's another one. An older record goes by when it ended, on which console and its figures.

The graphics are every setting that matters to the image or its cost, whoever writes it, with what's changed and its mirrors. Each one
leaves a mark, short and with no name nor value in it, so two sessions can be told apart by which setting moved. What can't be read,
what the game sets by itself and a setting said in two ways are told, and never taken for "the same"."""
import hashlib
import json
import re
import secrets

from . import discovery, evidence, optimal, rendering

V = 1  # the marks' rules: others can't be compared with these
SIZE = re.compile(r"(resolution|screen|window|display).*(width|height|size|mode)|^(width|height)$|(size|res)_?[xy]$|defaultres|fullscreen|borderless|dynamic_?res", re.I)

# they go by names of graphics and change by themselves, or are about something else
ASIDE = re.compile(r"window_?(pos|left|top|x$|y$)|(^|_)pos_?[xy]$|position|version|benchmark|average|score|timestamp|(^|_)last_?(played|run|used)|monitor|adapter|device_?id", re.I)


# ---------------------------------------------------------------- the session

def new_sid(token=secrets.token_hex) -> str:
    """Random: it says nothing of the player, the console nor when."""
    return token(8)


def launch_of(boot, started) -> str | None:
    """Which launch of a game this is: the console's boot and when its process started in it (the kernel's ticks, not the clock's
    hour, that may go back). Not kept as they are: only to be compared. None: one of them isn't known."""
    if not boot or isinstance(started, bool) or not isinstance(started, (int, float)) or started <= 0:
        return None
    return hashlib.sha256(json.dumps([str(boot), int(started)]).encode()).hexdigest()[:16]


def opened(launch: str | None, kept: dict | None = None, late: bool = False, token=secrets.token_hex) -> dict:
    """The identity a session starts with → {"sid", "launch", "part", "doubt"}. kept: the one noted for the game when the plugin last
    saw it open and not closed. late: it was already running when the plugin came.
    doubt: None | "resumed" (the same launch, seen in parts: what went in between isn't known) | "unseen" (its start wasn't seen, or it
    may be the one kept and there's no telling)."""
    kept = kept if isinstance(kept, dict) and kept.get("sid") else None
    if kept and launch and kept.get("launch") == launch:
        part = kept.get("part") if isinstance(kept.get("part"), int) and not isinstance(kept.get("part"), bool) else 1
        return {"sid": str(kept["sid"]), "launch": launch, "part": part + 1, "doubt": "resumed"}
    unsure = late or bool(kept) and (launch is None or not kept.get("launch"))
    return {"sid": new_sid(token), "launch": launch, "part": 1, "doubt": "unseen" if unsure else None}


def whole(rec: dict) -> bool:
    """Seen from its start to its end, as far as its identity says. An older record says nothing, and nobody knows of any doubt."""
    i = rec.get("id")
    return not isinstance(i, dict) or i.get("doubt") is None and i.get("part") in (None, 1)


def names(rec: dict) -> set:
    """Every name a session may go by: two records that share one are the same session. Its own; its launch, that all its parts share;
    the minute it ended on its console (no two do); and what evidence.sid makes of an older one."""
    i, out = rec.get("id") if isinstance(rec.get("id"), dict) else {}, set()
    for kind, x in (("sid", i.get("sid") or rec.get("sid")), ("launch", i.get("launch"))):
        if x not in (None, ""):
            out.add(f"{kind}:{x}")
    if rec.get("at"):
        out |= {f"at:{rec['at']} on {((rec.get('ctx0') or {}).get('where') or {}).get('device')}", f"sid:{evidence.sid(rec)}"}
    return out or {"all:" + hashlib.sha256(json.dumps(rec, sort_keys=True, default=str).encode()).hexdigest()[:16]}


def observations(rows: list) -> list:
    """The records grouped by session: [[indexes]], in the order they came. Two that only share a name through a third are one too."""
    groups: list = []
    for n, r in enumerate(rows):
        mine = names(r)
        near = [g for g in groups if g[1] & mine]
        for g in near:
            groups.remove(g)
        groups.append((sorted([n, *(x for g in near for x in g[0])]), mine.union(*(g[1] for g in near))))
    return sorted((g[0] for g in groups), key=lambda g: g[0])


# ---------------------------------------------------------------- its graphics

def classic(entries: list) -> str | None:
    """Today's print (main.py, _gfx_now), as it is: [(file, key, the value read)] of what the priority writes. None: one can't be read."""
    if not entries or any(v is None for _, _, v in entries):
        return None
    return hashlib.sha256(json.dumps(sorted([str(f), str(k), str(v)] for f, k, v in entries)).encode()).hexdigest()[:16]


def matters(name: str) -> bool:
    """A setting of the image or its cost, by its name (with its section, if it's in one: "Section/Name")."""
    own = str(name).rpartition("/")[2]
    return not ASIDE.search(own) and bool(discovery.is_gfx(own) or SIZE.search(own) or rendering.is_upscaler(own) or rendering.about(name)[1] or optimal.category(own))


def _means(v) -> str:
    """A value by what it says: 2, "2" and 2.0 are the same, and so are "High" and "high"."""
    n = optimal._num(v) if not isinstance(v, bool) else None
    s = optimal._norm(v).lower()
    return f"n:{n:g}" if n is not None and s not in ("true", "false", "on", "off", "yes", "no", "enabled", "disabled") else f"s:{s}"


def _short(*x) -> str:
    return hashlib.sha256(json.dumps([V, *map(str, x)]).encode()).hexdigest()[:10]


def graphics(rows: list, change=(), mirrors: dict | None = None) -> dict:
    """What a session was played with. rows: [{"file", "key", "name", "value" (None: it can't be read), "mine": the priority writes it,
    "game": the game sets it by itself}], every setting its files have, as many times as they say it. change: the keys being tried, that
    count though their name says nothing. mirrors: {key: [keys that say the same setting]}.
    → {"v", "print" (None: it can't be told), "marks": {setting: value} in short hashes, "game": [settings it sets itself], "why": None |
    "nothing" | "unread" | "twice" | "split"}. twice: one key with two values; split: two places of one setting that don't agree."""
    change, group = set(change), {}
    for k, also in (mirrors or {}).items():
        for x in (k, *also):
            group.setdefault(x, set()).update((k, *also))
    keep = change | {x for k in change for x in group.get(k, ())}
    keep |= {r["key"] for r in rows if r.get("mine") or matters(r.get("name") or r["key"])}
    keep |= {x for k in list(keep) for x in group.get(k, ())}
    marks, said, game, why = {}, {}, set(), None
    for r in rows:
        if r["key"] not in keep:
            continue
        me = _short("key", r.get("file"), r["key"])
        if r.get("game"):
            game.add(me)
            continue
        if r.get("value") is None:
            why = why or "unread"
            continue
        v = _means(r["value"])
        if marks.setdefault(me, _short("value", me, v)) != _short("value", me, v):
            why = "twice"
        said.setdefault(r["key"], set()).add(v)
    if not {k for k in change} <= {r["key"] for r in rows}:
        why = why or "unread"  # what's being tried isn't in the file
    for k in {k for k in said if group.get(k)}:
        if len(set().union(*(said.get(x, set()) for x in group[k]))) > 1:
            why = "split"
    if not marks:
        why = why or "nothing"
    return {"v": V, "print": None if why else hashlib.sha256(json.dumps(sorted(marks.items())).encode()).hexdigest()[:16], "marks": marks, "game": sorted(game), "why": why}


def compared(a: dict | None, b: dict | None) -> tuple:
    """Two sessions' graphics → ("same" | "other" | None, [settings that differ]). None: they can't be compared: one of them isn't
    known, was marked by other rules, or they don't go over the same settings."""
    if not a or not b or a.get("v") != b.get("v") or a.get("why") or b.get("why") or not a.get("print") or not b.get("print"):
        return None, []
    if set(a["marks"]) != set(b["marks"]) or a.get("game") != b.get("game"):
        return None, sorted(set(a["marks"]) ^ set(b["marks"]))
    diff = sorted(k for k in a["marks"] if a["marks"][k] != b["marks"][k])
    return ("other" if diff else "same"), diff


def is_the_change(reference: dict | None, candidate: dict | None, entries: list) -> tuple:
    """Whether what differs between them is the change proposed, whole and nothing else → (True | False | None: it can't be told, why).
    entries: [{"file", "key", "from", "to"}], each key that moves, its mirrors too."""
    state, diff = compared(reference, candidate)
    if state is None:
        return None, "not_comparable"
    if not entries:
        return False, "no_change"
    moved = {_short("key", e.get("file"), e["key"]): e for e in entries}
    if set(diff) - set(moved):
        return False, "something_else"
    for me, e in moved.items():
        for side, v in ((reference, e["from"]), (candidate, e["to"])):
            if me in side.get("game", []):
                return None, "the_games"
            if side["marks"].get(me) != _short("value", me, _means(v)):
                return False, "not_as_proposed"
    return (True, None) if diff else (False, "no_change")
