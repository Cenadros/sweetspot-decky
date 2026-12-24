"""Which session it is, and which graphics it was played with (plan block 06, docs/design/b06/INTEGRATION.md). Pure: it
reads and writes nothing. main.py notes both in each new session (docs/design/b06/IDENTITY.md), and nothing decides by them yet.

A session has a random name of its own. When the plugin is reloaded with the game open, it's still that session if the launch can be
told; if it can't, nobody says it's another one. An older record goes by when it ended, on which console and its figures.

The graphics are every setting that matters to the image or its cost, whoever writes it, with what's changed and its mirrors. Each one
leaves a mark, short and with no name nor value in it, so two sessions can be told apart by which setting moved. What can't be read,
what the game sets by itself and a setting said in two ways are told, and never taken for "the same"."""
import copy
import hashlib
import json
import re
import secrets
from datetime import datetime
from decimal import Decimal, InvalidOperation

from . import discovery, evidence, optimal, rendering

V = 1  # the marks' rules: others can't be compared with these
SIZE = re.compile(r"(resolution|screen|window|display).*(width|height|size|mode)|^(width|height)$|(size|res)_?[xy]$|defaultres|fullscreen|borderless|dynamic_?res", re.I)

# of the image or its cost, by names discovery.py doesn't need to know (it only looks for what SweetSpot could write)
COSTS = re.compile(r"screen_?percent|nanite|lumen|streaming|pool_?size|(gpu|cpu|mem|csm)_?(level|enabled|quality)|csm|multi_?sampl|ray_?recon|^use_?dx|dx1[12]|vulkan|"
                   r"(graphics|render)\w*_?api|field_?of_?view|fov|decal|npc_?count|crowd|^r_mode$|vram|video_?mem|half_?res|hdr", re.I)
# about something else, by whole words: they may change by themselves, or by the player, and the image is the same
ELSE = {"volume", "audio", "sound", "music", "voice", "speech", "speaker", "language", "locale", "subtitle", "subtitles", "mouse", "sensitivity", "key", "keys", "bind", "binding",
        "bindings", "controller", "gamepad", "vibration", "rumble", "hud", "ui", "crosshair", "tutorial", "save", "slot", "score", "played", "playtime", "launches",
        "timestamp", "account", "benchmark", "difficulty", "chat"}
# these only when nothing else in the name is of the image: LastUserConfirmedResolutionSizeX, PlayerShadowQuality
IMAGE = {"fog", "light", "lights", "lighting", "shadow", "shadows", "texture", "textures", "quality", "resolution", "render", "rendering", "shader", "shading", "volumetric", "cloud",
         "clouds", "reflection", "reflections", "effect", "effects", "depth", "precision", "format", "power", "battery", "detail", "lod", "graphics", "probe", "buffer",
         "distance", "draw", "space", "gamut", "grading"}
# which screen, how often it's refreshed, or which GPU draws: with one of these a name is never told to have nothing to do
SETUP = {"monitor", "adapter", "gpu", "hz", "refresh", "frequency", "display", "card", "vendor", "driver", "renderer", "directx", "dx", "opengl", "vulkan", "metal", "rhi", "api", "feature"}
# and these, when what goes with them is only a maybe: LastDeviceName, LastFrameRate, PlayerCount
ABOUT = {"config", "configuration", "settings", "file", "schema", "game", "build", "profile", "data", "app", "patch", "player"}  # a version is only ignored if it's one of these'
PERHAPS = {"device", "screen", "video", "frame", "framerate", "fps", "rate", "count"}
FILLED = {"fog", "light", "lights", "lighting", "shadow", "shadows", "cloud", "clouds", "volumetric", "render", "shader", "probe"}  # a volume of these isn't a sound's
MAYBE = {"input", "player", "name", "path", "color", "colour", "invert", "pos", "position", "last"}


# ---------------------------------------------------------------- the session

def new_sid(token=secrets.token_hex) -> str:
    """Random: it says nothing of the player, the console nor when."""
    return token(8)


def _date(v) -> bool:
    try:
        return isinstance(v, str) and datetime.strptime(v, "%Y-%m-%d %H:%M").strftime("%Y-%m-%d %H:%M") == v
    except ValueError:
        return False


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def launch_of(boot, started) -> str | None:
    """Which launch of a game this is: the console's boot and when its process started in it (the kernel's ticks, not the clock's
    hour, that may go back). Not kept as they are: only to be compared. None: one of them isn't known, or isn't what it should be: a
    number that isn't whole isn't rounded into another launch's."""
    if not _text(boot) or type(started) is not int or started <= 0:
        return None
    return hashlib.sha256(json.dumps([boot, started]).encode()).hexdigest()[:16]


def opened(launch: str | None, kept: dict | None = None, late: bool = False, token=secrets.token_hex) -> dict:
    """The identity a session starts with → {"sid", "launch", "part", "doubt"}. kept: the one noted for the game when the plugin last
    saw it open and not closed. late: it was already running when the plugin came.
    doubt: None | "resumed" (the same launch, seen in parts: what went in between isn't known) | "unseen" (its start wasn't seen, or it
    may be the one kept and there's no telling)."""
    noted = kept is not None
    kept = kept if isinstance(kept, dict) and _text(kept.get("sid")) and (kept.get("launch") is None or _text(kept["launch"])) else None
    if kept and launch and kept.get("launch") == launch:
        part = max(kept["part"], 1) if type(kept.get("part")) is int else 1
        return {"sid": kept["sid"], "launch": launch, "part": part + 1, "doubt": "resumed"}
    unsure = late or noted and (kept is None or launch is None or not kept.get("launch"))  # (a damaged note is no "nothing was open")
    return {"sid": new_sid(token), "launch": launch, "part": 1, "doubt": "unseen" if unsure else None}


def whole(rec: dict) -> bool:
    """Seen from its start to its end, as far as its own record says. An older one has no "id" at all, and nobody knows of any doubt; one
    that has it and it isn't whole (opened's four, each as it should be) was damaged, and that's a doubt. The first
    part of a session cut later doesn't know it either: ask it of all of them (proving)."""
    if "id" not in rec:
        return _date(rec.get("at"))  # (they all say when they ended: without it, there's no telling one from another)
    i = rec["id"]
    return isinstance(i, dict) and {"sid", "launch", "part", "doubt"} <= set(i) and _text(i["sid"]) and (i["launch"] is None or _text(i["launch"])) \
        and type(i["part"]) is int and i["part"] == 1 and i["doubt"] is None


UNKNOWN = "generic"  # device.detect()'s name for every console nobody knows


def new_mark(token=secrets.token_hex) -> str:
    """This installation's: random, so it says nothing of the console, the account nor when. It never goes in a record (sealed)."""
    return token(16)


def is_mark(v) -> bool:
    return isinstance(v, str) and re.fullmatch(r"[0-9a-f]{32}", v) is not None


def sealed(mark: str, sid: str) -> str:
    """What a session keeps of the mark: another one each time, so that two sessions seen elsewhere don't even say they're of one installation. Only
    who has the mark can tell it's theirs."""
    return hashlib.sha256(json.dumps(["install", mark, sid]).encode()).hexdigest()[:16]


def signed(mark: str, what: str, data) -> str:
    """The same seal for something that isn't a session: an answer, what's known of a setting, a vote. what: which kind it is, so that one's is never another's."""
    return sealed(mark, f"{what}:{_text_of(data)}")


def ours(rec: dict, mark: str | None) -> bool:
    """Whether a session can be taken as played on this console, as far as telling it apart goes. A known console says which it is, and its context is
    compared as ever; "generic" is the name of all the others: only with this installation's seal. One from before there was any, brought from another, or
    with this one's mark lost, isn't: it's history."""
    where, i = _where(rec), rec.get("id")
    if where != UNKNOWN:
        return bool(where)
    return is_mark(mark) and isinstance(i, dict) and _text(i.get("sid")) and i.get("install") == sealed(mark, i["sid"])


def foreign(rec: dict, mark: str | None) -> bool:
    """On a console nobody knows, and not known to be this one."""
    return _where(rec) == UNKNOWN and not ours(rec, mark)


def _where(rec: dict):
    where = rec["ctx0"].get("where") if isinstance(rec.get("ctx0"), dict) else None
    return where.get("device") if isinstance(where, dict) else None


def names(rec: dict) -> set:
    """Every name a session may go by: two records that share one are the same session. Its own; its launch, that all its parts share;
    the minute it ended on its console, if it says which (no two do); and what evidence.sid makes of an older one."""
    i, out = rec.get("id") if isinstance(rec.get("id"), dict) else {}, set()
    for kind, x in (("sid", i.get("sid") or rec.get("sid")), ("launch", i.get("launch"))):
        if x not in (None, ""):
            out.add(f"{kind}:{x}")
    if rec.get("at"):
        out.add(f"sid:{evidence.sid(rec)}")
        if _where(rec) is not None:
            out.add(f"at:{rec['at']} on {_where(rec)}")
    return out or {"all:" + hashlib.sha256(json.dumps(rec, sort_keys=True, default=str).encode()).hexdigest()[:16]}


def _grouped(rows: list) -> list:
    """[(indexes, adrift)]. First by the names that tell a session for sure. Only then, the ones that say when they ended and not on which
    console: with one session of that minute that has no copy yet, it's that one's; with several, or if it has its own, nobody knows whose
    it is (adrift); and with none, they may be all the same one."""
    groups: list = []
    for n, r in enumerate(rows):
        mine = names(r)
        near = [g for g in groups if g[1] & mine]
        groups = [g for g in groups if g not in near] + [(sorted([n, *(x for g in near for x in g[0])]), mine.union(*(g[1] for g in near)))]
    idx = [g[0] for g in groups]
    known = [g for g in idx if any(_where(rows[n]) is not None for n in g)]
    lost = [g for g in idx if g not in known and any(rows[n].get("at") for n in g)]
    ends = lambda g: {str(rows[n]["at"]) for n in g if rows[n].get("at")}  # noqa: E731
    out, adrift, alone = {id(g): list(g) for g in idx if g not in lost}, [], []
    for g in lost:  # (each by what there was before any was joined: it doesn't depend on which comes first)
        near = [k for k in known if ends(k) & ends(g)]
        if len(near) == 1 and all(_where(rows[n]) is not None for n in near[0]):
            out[id(near[0])] += g
        elif near:
            adrift.append(g)
        else:
            same = [a for a in alone if ends(a) & ends(g)]
            alone = [a for a in alone if a not in same] + [sorted([*g, *(n for a in same for n in a)])]
    return sorted([(sorted(g), False) for g in (*out.values(), *alone)] + [(g, True) for g in adrift])


def observations(rows: list) -> list:
    """The records grouped by session: [[indexes]], in the order they came. Two that only share a name through a third are one too. One
    that ended in the same minute as another, with nothing in it saying on which console, is that one's if it can be no other's."""
    return [g[0] for g in _grouped(rows)]


# what a session says of how it went and what it was played with
SAID = ("at", "min", "fps", "low", "w", "fps_n", "apu_n", "temp", "target", "goal", "build", "mixed", "varied", "warm", "lost", "power_user", "trial", "ctx0", "ctx1", "perf")
# noted only when they happened: one that says what it was played with and not this, says it didn't
ONLY_IF = ("mixed", "varied", "warm", "lost", "power_user")


def _plain(v):
    """The same number is the same, written as 60 or as 60.0."""
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return int(v) if isinstance(v, float) and v.is_integer() else v


def _text_of(v) -> str:
    return json.dumps(_plain(v), sort_keys=True, default=str)


def _says(rec: dict) -> dict:
    """What a record says, to be compared with another's: nothing of what it doesn't have. The copy in evidence.json (proofs.sample) has
    no context, and keeps part of the verdict: each part is told by itself."""
    out = {k: rec[k] for k in SAID if rec.get(k) is not None and k != "perf"}
    if rec.get("ctx0") is not None:
        out.update({k: rec.get(k) or False for k in ONLY_IF})
    perf = rec.get("perf")
    if isinstance(perf, dict):
        out.update({"perf": {}, **{f"perf.{k}": v for k, v in perf.items() if v is not None}})
    elif perf is not None:
        out["perf"] = perf  # damaged: it isn't a verdict that says less
    return {k: _text_of(v) for k, v in out.items()}


def sessions(rows: list) -> list:
    """Each session once → [{"rows": its records' indexes, "best": the one that says more (None: it proves nothing), "why": None |
    "identity_in_doubt" (seen in parts, damaged, its start wasn't seen, or it may be
    any of several) | "identity_conflict" (one name, two stories)}]. Nothing is put
    together from several: it's one of them as it is, whatever order they come in."""
    def worth(n: int) -> tuple:  # by what's in it, down to its text: never by which came first
        r = rows[n]
        return r.get("ctx0") is not None, len(_says(r)), r.get("w") is not None and bool(r.get("apu_n")), sum(v is not None for v in r.values()), _text_of(r), -n
    out = []
    for g, adrift in _grouped(rows):
        said, why = {n: _says(rows[n]) for n in g}, None
        if adrift or not all(whole(rows[n]) for n in g):
            why = "identity_in_doubt"
        elif any(len({s[k] for s in said.values() if k in s}) > 1 for k in set().union(*said.values())):
            why = "identity_conflict"
        out.append({"rows": g, "why": why, "best": None if why else max(g, key=worth)})
    return out


def brief(rec: dict) -> dict:
    """What has to be kept of a record to tell later which session it is and whether another says the same of it: sessions() groups and
    rejects these as it would the whole ones. What it was played with is only a hash, and its console."""
    out = {k: copy.deepcopy(rec[k]) for k in ("id", "sid", *SAID) if k in rec and (k == "id" or rec[k] is not None)}
    for k in {"ctx0", "ctx1"} & set(out):
        out[k] = {"of": hashlib.sha256(_text_of(rec[k]).encode()).hexdigest()[:16], **({"where": {"device": _where(rec)}} if k == "ctx0" else {})}
    return out


def noted(rec: dict, id_: dict | None, start: dict | None, end: dict | None) -> dict:
    """A session's record as it's kept: another one, with its identity and its whole print at both ends next to what it already said. Those of a
    controlled trial's aren't there: its context starts at its window, and these weren't read then."""
    out = {**rec, **({"id": dict(id_)} if id_ else {})}
    for k, whole_ in (("ctx0", start), ("ctx1", end)) if not (rec.get("trial") or {}).get("id") else ():
        if whole_ and isinstance(out.get(k), dict):
            out[k] = {**out[k], "whole": whole_}
    return out


def bare(rec: dict) -> dict:
    """A record without them: what it said before there were any."""
    out = {k: v for k, v in rec.items() if k != "id"}
    for k in ("ctx0", "ctx1"):
        if isinstance(out.get(k), dict) and "whole" in out[k]:
            out[k] = {x: v for x, v in out[k].items() if x != "whole"}
    return out


def short(rec: dict) -> dict | None:
    """Its whole print for evidence.json's sample, without each setting's mark: the start's, if it was the same at the end. None: it has none. "why":
    it can't be told, or it "moved"."""
    a, b = ((rec.get(k) or {}).get("whole") for k in ("ctx0", "ctx1"))
    if not isinstance(a, dict):
        return None
    state = compared(a, b if isinstance(b, dict) else None)[0]
    return {"v": a.get("v"), "print": a.get("print") if state == "same" else None, "loose": a.get("loose") if state == "same" else None,
            "why": None if state == "same" else "moved" if state == "other" else a.get("why") or (b or {}).get("why") or "not_comparable"}


def proving(rows: list) -> list:
    """The records that may prove something, one of each session: [index]. A session seen in parts proves nothing, not by its first one
    either, nor one name with two stories. Of one saved twice, or next to its copy in evidence.json, the one that says more."""
    return sorted(s["best"] for s in sessions(rows) if s["best"] is not None)


# ---------------------------------------------------------------- its graphics

def classic(entries: list) -> str | None:
    """Today's print (main.py, _gfx_now), as it is: [(file, key, the value read)] of what the priority writes. None: one can't be read."""
    if not entries or any(v is None for _, _, v in entries):
        return None
    return hashlib.sha256(json.dumps(sorted([str(f), str(k), str(v)] for f, k, v in entries)).encode()).hexdigest()[:16]


def matters(name: str) -> bool | None:
    """Whether a setting is of the image or its cost, by its name (with its section, if it's in one: "Section/Name"). None: its name
    doesn't say it isn't."""
    own = str(name).rpartition("/")[2]
    ws = set(re.findall(r"[a-z]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", own).lower()))
    if rendering.is_upscaler(own) or rendering.about(name)[1]:
        return True  # (its version is what it is)
    if re.search(r"window_?(pos|left|top)", own, re.I) or ws & ELSE and (not ws & (IMAGE | SETUP) or own.lower().endswith("volume") and not ws & (FILLED | SETUP)):
        return False
    if ws & ELSE or ws & SETUP and not (COSTS.search(own) or SIZE.search(own) or discovery.is_gfx(own)):
        return None  # both: a fog volume, a key light, saving power. Nobody knows, and it isn't said it has nothing to do
    if COSTS.search(own) or SIZE.search(own) or discovery.is_gfx(own) or optimal.category(own) and not discovery.NOT_GFX.search(own):
        return True
    if "version" in ws and not ws & ABOUT:
        return None  # of what draws, or of nobody knows what: DirectXVersion, D3DVersion
    if ws & MAYBE or "version" in ws:
        return None if ws & (IMAGE | PERHAPS) else False
    section = set(re.findall(r"[a-z]+", str(name).rpartition("/")[0].lower()))
    return False if section & ELSE and not ws & IMAGE else None


def _means(v) -> str:
    """A value by what it says: 2, "2" and 2.0 are the same, and so are "High" and "high". To its last figure."""
    s = optimal._norm(v).lower()
    try:
        n = None if isinstance(v, bool) or "_" in s else Decimal(s)
    except InvalidOperation:
        n = None
    if n is None or not n.is_finite() or abs(n.adjusted()) > 40:
        return f"s:{s}"
    n = f"{abs(n):f}" if n == 0 else f"{n:f}"
    return "n:" + (n.rstrip("0").rstrip(".") if "." in n else n)


def _short(*x) -> str:
    return hashlib.sha256(json.dumps([V, *map(str, x)]).encode()).hexdigest()[:10]


def graphics(rows: list, change=(), mirrors: dict | None = None) -> dict:
    """What a session was played with. rows: [{"file", "key", "name", "value" (None: it can't be read), "mine": the priority writes it,
    "game": the game sets it by itself}], every setting its files have, as many times as they say it. change: the keys being tried, that
    count though their name says nothing. mirrors: {key: [keys that say the same setting]}.
    → {"v", "print" (None: it can't be told), "marks": {setting: value} in short hashes, "loose": one hash of what may matter and nobody
    knows by its name (None: one of them can't be read), "game": [settings it sets itself], "why": None | "nothing" | "unread" | "twice" | "split"}. twice: one key with two
    values; split: two places of one setting, in one file, that don't agree."""
    change, group = set(change), {}
    for k, also in (mirrors or {}).items():
        for x in (k, *also):
            group.setdefault(x, set()).update((k, *also))
    keep = change | {x for k in change for x in group.get(k, ())}
    known = {r["key"]: matters(r.get("name") or r["key"]) for r in rows}
    keep |= {r["key"] for r in rows if r.get("mine") or known[r["key"]]}
    keep |= {x for k in list(keep) for x in group.get(k, ())}
    marks, said, loose, game, why = {}, {}, [], set(), None
    for r in rows:
        if r["key"] not in keep:
            if known[r["key"]] is None and not r.get("game"):
                loose.append([str(r.get("file")), r["key"], None if r.get("value") is None else _means(r["value"])])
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
        said.setdefault((r.get("file"), r["key"]), set()).add(v)
    if not {k for k in change} <= {r["key"] for r in rows}:
        why = why or "unread"  # what's being tried isn't in the file
    for f, k in {x for x in said if group.get(x[1])}:
        if len(set().union(*(said.get((f, x), set()) for x in group[k]))) > 1:
            why = "split"
    if not marks:
        why = why or "nothing"
    return {"v": V, "print": None if why else hashlib.sha256(json.dumps(sorted(marks.items())).encode()).hexdigest()[:16], "marks": marks,
            "loose": None if any(v is None for _, _, v in loose) else _short("loose", json.dumps(sorted(loose))), "game": sorted(game), "why": why}


def compared(a: dict | None, b: dict | None) -> tuple:
    """Two sessions' graphics → ("same" | "other" | None, [settings that differ]). None: they can't be compared: one of them isn't
    known, was marked by other rules, they don't go over the same settings, or something nobody knows by its name is another."""
    if not a or not b or a.get("v") != b.get("v") or a.get("why") or b.get("why") or not a.get("print") or not b.get("print"):
        return None, []
    if set(a["marks"]) != set(b["marks"]) or a.get("game") != b.get("game"):
        return None, sorted(set(a["marks"]) ^ set(b["marks"]))
    if a.get("loose") is None or a["loose"] != b.get("loose"):
        return None, []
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
