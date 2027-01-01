"""Not a test: block 06's watching over the plugin's real backend (docs/design/b06/WATCHING.md), on made-up games in a folder of the run's own. Each session goes
through the backend's own steps (test_session_ids.py); as it closes, what main.py's functions read is given to advisor/observed.py, and what watching says is put next
to what today's learning really did. Only this looks: nothing of it is in the plugin."""
import asyncio
import contextlib
import itertools
import json
import os
import shutil
import struct
import tempfile
from pathlib import Path

import test_session_ids as B
from test_session_ids import GOAL, m  # noqa: F401

from advisor import identity, observed, watching  # noqa: E402

IO = {f: (m.GETTERS[f], m.SETTERS[f]) for f in m.GETTERS}
GPU = [97]
m.sensors.gpu_busy = lambda *a, **k: GPU[0]
m._panel_active = lambda: False
m._power_now = lambda appid, backend: {"source": "steam", "limit": (m._get_last(appid) or {}).get("steam", {}).get("watts"), "pending": False}
m.Plugin._power_backend = lambda self: "steamos-manager"
m._som_get = lambda prop="TdpLimit": {"TdpLimit": 15, "TdpLimitMin": 7, "TdpLimitMax": 30}.get(prop)


NOBODY_KNOWS = {"a request waits": {"source": "steam", "limit": None, "pending": True}, "Power Control, not looked at": {"source": "panel", "limit": None, "auto": None, "pending": False}}


@contextlib.contextmanager
def power_unknown(power: dict):
    """It isn't known what power limit it's played at, from start to end: its graphics teach, and nobody can say it was played as another session."""
    real = m._power_now
    m._power_now = lambda appid, backend: dict(power)
    try:
        yield
    finally:
        m._power_now = real


def tree() -> dict:
    """All that's kept, the plugin's data and working files and the games': which file each one is, and when the disk says it last changed, that nobody can set back."""
    out = {}
    for root in (m.SESSIONS.parent, m.OPEN_SESSIONS.parent, m.STEAM, m.PROFILES_DIR):
        for where, _, names in os.walk(root):
            for n in names:
                st = os.lstat(os.path.join(where, n))
                out[os.path.join(where, n)] = (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    return out


VARIES = ("at", "checked_at", "stamp", "date", "sid", "launch", "install", "backup")  # of one run and the next: when it was, and names given at random


def plain(x, a, varies=VARIES):
    """What was kept or told of a game, to be put next to another's that did the same. Each field keeps its name and what kind of thing it says: only what it says is left out, of the ones
    that vary, and the game's number. One that says nothing (null) goes on saying nothing, and one that isn't there isn't."""
    def kind(v):
        return v if v is None or isinstance(v, (bool, dict, list)) else "a number" if isinstance(v, (int, float)) else "a text" if v else ""

    def walk(v):
        if isinstance(v, dict):
            out = {k.replace(str(a), "GAME"): walk(kind(y) if k in varies else y) for k, y in v.items()}
            assert len(out) == len(v), "two fields became one"
            return out
        return [walk(y) for y in v] if isinstance(v, list) else v.replace(str(a), "GAME") if isinstance(v, str) else "GAME" if type(v) is int and v == a else v
    return walk(json.loads(json.dumps(x, default=str)))


def way(a, rec: dict) -> list:
    return [a, m._rec_goal(rec) or m._game_goal(a), rec.get("target"), m.evidence.context(rec) if rec.get("ctx0") else None]


def entry(w: list) -> dict:
    """What today's learning holds for that way of playing."""
    return json.loads(json.dumps(m._tune_get(w[0], w[1], w[2], w[3]))) if w[3] else {}


def the_mark() -> str | None:
    """This installation's, if it has one: never made here, only looked at."""
    try:
        mark = m.INSTALL_MARK.read_bytes().decode("ascii", "replace").strip()
    except OSError:
        return None
    return mark if identity.is_mark(mark) else None


@contextlib.contextmanager
def only_reading():
    """main.py keeps a game's original values the first time anybody asks for its profile (_baseline). Looking isn't to be the reason: they're worked out
    the same way, and what it'd keep goes to a folder of this run's own, that's thrown away."""
    real, here = m._baseline, m.DISCOVERED_DIR

    def baseline(a, spec):
        kept = here / f"{a}.baseline.json"
        with tempfile.TemporaryDirectory(dir=B.OWN) as d:
            if kept.exists():  # (it's written again if it's of another file, or a key is missing)
                shutil.copy2(kept, d)
            m.DISCOVERED_DIR = Path(d)
            try:
                return real(a, spec)
            finally:
                m.DISCOVERED_DIR = here
    m._baseline = baseline
    try:
        yield
    finally:
        m._baseline = real


def gather(p, a, rec: dict, origins: dict | None = None) -> dict:
    """observed.game() from main.py's own functions, only reading. Called as the session closed, before it teaches anything."""
    with only_reading():
        return _gather(p, a, rec, origins)


def as_written(entries: list, values: dict) -> list:
    """What Optimize would write, as it says it. test_offer_pending.py has another"""
    return entries


def _gather(p, a, rec: dict, origins: dict | None) -> dict:
    goal = m._game_goal(a)
    profile = m._load_profile(a) or {}
    spec, pr = profile.get("capture"), (profile.get("presets") or {}).get(goal) or {}
    entries = [dict(f) for f in pr.get("files") or []]
    dev, mark = m.device.detect(), the_mark()
    lo, hi = dev["tdp_range"] if dev["known"] else p._power_range() or (None, None)
    limits = {"min_w": lo, "max_w": hi, "step_w": m._tdp_step(), "fps_lower": m._fps_lower(rec.get("target") or 0)}
    if (why := observed.why_blind(profile, m.GETTERS, bool(spec and spec.get("file")) and m._expand(spec["file"], a).exists(), entries)):
        return observed.blind(goal, why, mark, limits, entry(way(a, rec)))
    mine = set(m._load_overrides(a).get(goal) or {})
    places = {f: str(m._expand(f, a)) for f in {e["file"] for e in entries} | {spec["file"]}}

    def read(x):
        try:
            return m._read_raw(Path(x))
        except OSError:
            return None
    look = {"entries": entries, "places": places, "real": {x: str(Path(x).resolve()) for x in places.values()}, "texts": {x: read(x) for x in places.values()},
            "game_sets": (m._get_last(a) or {}).get("game_sets") or [], "fixed": sorted(mine), "captured": bool(pr.get("captured_at"))}
    try:
        look["mirrors"], values = (m._graphics_parts(a, spec, profile) or {}).get("mirrors") or {}, m._read_values(a, spec)
    except OSError:
        values = {}
    entries = look["entries"] = as_written(entries, values)
    learned = entry(way(a, rec))
    try:
        table = m._optimal_table(a, goal)
        top = {r["key"]: r["optimal"] for r in m._optimal_table(a, "calidad", False).get("rows") or []} if goal == "equilibrado" else {}
    except OSError:
        table, top = {"rows": [], "scales": {}}, {}
    written, scales = {e["key"]: e.get("value") for e in entries}, table.get("scales") or {}
    able = lambda k: bool(m._tune_entry(spec, k, None))  # noqa: E731
    brings = lambda k, v: bool(m._generates({"key": k, "value": v, "format": spec["format"]}, profile.get("menus")))  # noqa: E731
    skip = set()
    for r in table["rows"]:
        base = observed.base_of(r, written, values)
        steps = [m.optimal.shift(scales.get(r["key"]), base, n) if base is not None else None for n in (-1, 1)]
        if pr.get("captured_at") or r["key"] not in written and not able(r["key"]) or any(v is not None and brings(r["key"], v) for v in steps):
            skip.add(r["key"])
    capped = {r["key"] for r in table["rows"] if r["key"] in top and not m._below(scales.get(r["key"]), written.get(r["key"], r["optimal"]), top[r["key"]])}
    rows = observed.rows(table["rows"], scales, written, mine, capped, skip, look.get("mirrors"), values, able, brings)
    apart = not pr.get("captured_at") and observed.left_apart(table["rows"], rows, scales, written, values, mine, able, brings)
    return observed.game(goal, dev["id"], values, look, IO, rows, learned, m.Plugin._whole(a), mark,
                         profile.get("not_in_menu") or (), limits,
                         observed.learned_here(origins, way(a, rec), learned, dev["id"], mark), m.evidence.version(rec), rec.get("target"), apart,
                         [] if pr.get("captured_at") else observed.rest_up(table["rows"], scales, written, learned, mine, look.get("mirrors")), spec["file"])


class Watch:
    """Looks at each session as it closes, with what's noted going out as JSON and back each time."""

    def __init__(self):
        self.seen, self.said, self.wrote, self.on, self.origins, self.failed = None, [], [], True, {}, []
        self.key, self.kept = None, {}

    def __enter__(self):
        self.close, self.learn, self.exit, self.t = m.Plugin._close_session, m.Plugin._learn_from, m.Plugin._look_at_close, 0
        watch = self

        def close(p, a):
            rec = watch.close(p, a)
            if rec and watch.on:
                watch.look(p, a, m._sessions_all()[str(a)][-1])  # (the row as it's kept: with its identity and its whole print)
            return rec

        async def learn(p, a, rec, gone=None, said=None, **k):  # (said: whoever else asks what was decided, DECISION.md)
            try:
                goal, where = m._rec_goal(rec), m.evidence.context(rec)
                before, was = json.loads(json.dumps(m._tune_get(a, goal, rec.get("target"), where))), would(a)
                await watch.learn(p, a, rec, gone, said, **k)
                if watch.said and watch.on:
                    after, last = m._tune_get(a, goal, rec.get("target"), where), watch.said[-1]
                    last["real"] = decided(before, after, last["game"])
                    last["moves"] = {k: v for k, v in would(a).items() if not m._same_value(v, was.get(k))}
            except Exception as e:
                watch.failed.append(repr(e))  # (the backend only logs it: it'd look as if it had decided nothing)
                raise

        async def exits(p, a):
            n = len(watch.said)
            done = await watch.exit(p, a)
            if len(watch.said) > n:  # all the close may have changed what's learned, not only this session's lesson
                last = watch.said[-1]
                w = way(a, last["rec"])
                watch.origins = json.loads(json.dumps(observed.attest(watch.origins, w, last["held"], entry(w), m.device.detect()["id"], the_mark())))
            return done
        m.Plugin._close_session, m.Plugin._learn_from, m.Plugin._look_at_close = close, learn, exits
        return self

    def __exit__(self, *_):
        m.Plugin._close_session, m.Plugin._learn_from, m.Plugin._look_at_close = self.close, self.learn, self.exit
        assert not self.failed, self.failed

    def turn(self, a):
        """What's noted is of a game, and a shortcut's id may be another's now: each one's waits apart, when the rest of its data does (_standing)."""
        key = (a, m._standing(a))
        if self.key is not None and key != self.key:
            self.kept[self.key] = self.seen, self.origins
            self.seen, self.origins = self.kept.pop(key, (None, {}))
        self.key = key

    def look(self, p, a, rec: dict, game: dict | None = None) -> dict:
        self.turn(a)
        before = tree()
        rec = json.loads(json.dumps(rec))
        held, game = entry(way(a, rec)), game or gather(p, a, rec, self.origins)
        assert json.loads(json.dumps(game)) == game, "it's all JSON"
        self.t += 3600
        seen, r = watching.look(self.seen, rec, game, self.t)
        self.seen = json.loads(json.dumps(seen))
        now = tree()
        self.wrote += [k for k in {**before, **now} if before.get(k) != now.get(k)]
        assert r["writes"] == []
        self.said.append({"rec": rec, "game": game, "said": r, "real": None, "moves": {}, "held": held})
        return r


def would(a) -> dict:
    """{key: value} Optimize would write now for its priority, everything that goes along with it too."""
    return {f["key"]: f.get("value") for f in ((m._load_profile(a) or {}).get("presets") or {}).get(m._game_goal(a), {}).get("files") or []}


def decided(was: dict, now: dict, game: dict) -> dict | None:
    """What today's learning did with a session, by what it changed in tune.json: as learn.decide() says it."""
    if now.get("settled") and not was.get("settled"):
        return {"kind": "settled"}
    moved = {k for k, v in (now.get("gfx") or {}).items() if (was.get("gfx") or {}).get(k) != v}
    if moved:
        rest = game.get("rest")
        if rest and rest["key"] in moved:
            to = next(n for n in (-1, 1, -2, 2) if m._same_value(m.optimal.shift(rest["scale"], rest["from"], n), now["gfx"][rest["key"]]))
            return {"kind": "gfx", "key": rest["key"], "steps": to}
        r = next((r for r in game["rows"] if r["key"] in moved), None)
        if r is None:
            return {"kind": "gfx", "key": sorted(moved)[0], "steps": None}  # one the watcher has no row for: it's said, and it's another answer than any of its own
        base, to = {**game["values"], **(game.get("writes") or {})}[r["key"]], now["gfx"][r["key"]]
        steps = next(n for n in (-1, 1, -2, 2, -3, 3) if m._same_value(m.optimal.shift(r["scale"], base, n), to))
        return {"kind": "gfx", "key": r["key"], "steps": steps}
    if now.get("watts") and now["watts"] != was.get("watts"):  # (one it let go of, that wasn't its own, is no decision)
        return {"kind": "power", "watts": now["watts"]}
    note, fps = (now.get("note") or {}).get("kind"), (now.get("note") or {}).get("fps")
    # (each time it decides something its votes start over, though it's the note that was already there)
    return {"kind": note, **({"fps": fps} if note == "cant_reach" else {})} if note and was.get("votes") and now.get("votes") == [] else None


TEXT = "[Video]\nShadowQuality=3\nReflectionQuality=3\nTextureQuality=3\nVSync=1\nScreenWidth=1920\nScreenHeight=1080\nFullscreen=1\n[Audio]\nMusic=7\n"
S, R, T = B.S, B.R, B.T
SHORTCUTS, ALL = itertools.count(3111000000), []
LAUNCHES = itertools.count(5000000)  # each one is another launch
LEVELS = {"0": "Low", "1": "Medium", "2": "High", "3": "Ultra"}


def ready(a, limit=15) -> int:
    """Optimized for its priority, with its FPS limit and its power limit in force."""
    r = asyncio.run(m.Plugin().apply_graphics(a, GOAL))
    assert r["ok"], r
    fps = m._game_fps(a, GOAL)
    m._set_last(a, steam={"fps": fps, "watts": limit}, fps_cap=fps)
    return a


def game(values=((S, "3"), (R, "3")), text=TEXT, limit=15, **more) -> int:
    """A made-up game with a checked profile and an ini file."""
    a = B.game(text, values, **more)
    f = m.PROFILES_DIR / f"{a}.json"
    d = json.loads(f.read_text())
    for e in d["presets"][GOAL]["files"]:
        e["options"] = LEVELS
    d["capture"]["keys"] = [S, R, T]
    f.write_text(json.dumps(d))
    return ready(a, limit)


def settings(a) -> Path:
    """Its settings file, whichever it is."""
    return m._expand(m._load_profile(a)["capture"]["file"], a)


def bare(files=None, a=None) -> int:
    """A game just installed, that nobody knows anything of: no profile. files: {path under its user folder: text}."""
    a = a or next(B._ID)
    if a < m.STEAM_SHORTCUT_MIN:
        (m.STEAM / f"steamapps/common/Game{a}").mkdir(parents=True)
        (m.STEAM / f"steamapps/appmanifest_{a}.acf").write_text(f'"AppState"\n{{\n"appid" "{a}"\n"name" "Game{a}"\n"installdir" "Game{a}"\n"buildid" "1"\n}}\n')
    user = m.STEAM / f"steamapps/compatdata/{a}/pfx/drive_c/users/steamuser"
    user.mkdir(parents=True)
    for rel, text in (files or {}).items():
        (user / rel).parent.mkdir(parents=True, exist_ok=True)
        (user / rel).write_text(text)
    asyncio.run(m.Plugin().set_game_goal(a, GOAL))
    return a


def in_json(limit=15) -> int:
    """A made-up game with a checked profile and a JSON file, with its values as numbers."""
    a = bare({"Docs/a.json": json.dumps({"video": {"ShadowQuality": 3, "ReflectionQuality": 3, "TextureQuality": 3, "VSync": True}, "display": {"ScreenWidth": 1920, "ScreenHeight": 1080}, "audio": {"music": 7}}, indent=1)})
    f, keys = "{user}/Docs/a.json", ["video.ShadowQuality", "video.ReflectionQuality"]
    (m.PROFILES_DIR / f"{a}.json").write_text(json.dumps({
        "appid": a, "name": f"Game{a}", "adapter_verified": True, "capture": {"file": f, "format": "json", "keys": [*keys, "video.TextureQuality"], "method": "manual"},
        "presets": {GOAL: {"files": [{"file": f, "format": "json", "key": k, "value": 3, "label": k, "options": LEVELS} for k in keys], "tdp_w": 15}}}))
    return ready(a, limit)


SEC, UE_FILE = "/Script/Made.MadeSettings", "AppData/Local/Made/Saved/Config/Windows/GameUserSettings.ini"
GROUPS = list(m.engines.UE_GROUP_LABEL)


def unreal_text(level=3) -> str:
    """Unreal's file, that says each quality group twice."""
    return f"[{SEC}]\nbUseVSync=True\nResolutionSizeX=1920\nResolutionSizeY=1080\nOverallScalabilityOption=High\n" + "".join(f"CustomScalabilityGroupSettings[{i}]={level}\n" for i in range(12)) \
        + "[ScalabilityGroups]\nsg.ResolutionQuality=100\n" + "".join(f"sg.{g}={level}\n" for g in GROUPS)


def unreal(level=3, limit=15) -> int:
    """An Unreal game nobody has a profile of: found by the plugin itself."""
    a = bare({UE_FILE: unreal_text(level)})
    assert asyncio.run(m.Plugin().get_game(a))["can_apply_graphics"]
    return ready(a, limit)


def write_shortcuts():
    """Steam's list of them, as they are now."""
    b = b"\0shortcuts\0"
    for i, (n, e) in enumerate(ALL):
        b += b"\0" + str(i).encode() + b"\0" + b"\x02appid\0" + struct.pack("<I", n)
        for k, v in (("AppName", f"Made {n}"), ("Exe", f'"{e}"'), ("StartDir", f'"{e.parent}"'), ("LaunchOptions", "")):
            b += b"\x01" + k.encode() + b"\0" + v.encode() + b"\0"
        b += b"\x02IsHidden\0" + struct.pack("<I", 0) + b"\0tags\0\x08\x08"
    f = m.STEAM / "userdata/1/config/shortcuts.vdf"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b + b"\x08\x08")


def shortcut(files=None) -> int:
    """A game that isn't Steam's, added as a shortcut, with its program and its own prefix."""
    a = next(SHORTCUTS)
    exe = m.HOME / f"Games/{a}/Made/Made.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ made up")
    ALL.append((a, exe))
    write_shortcuts()
    return bare(files, a)


@contextlib.contextmanager
def at(screen="own", plugged=False):
    """Where it's played: the console's own screen or another, on battery or on its charger."""
    was = m._screen_now, m._plugged_now, m._battery
    m._screen_now, m._plugged_now = lambda: screen, lambda b=None: plugged
    m._battery = lambda: {"status": "Charging" if plugged else "Discharging", "pct": 80, "power_w": None}
    try:
        yield
    finally:
        m._screen_now, m._plugged_now, m._battery = was


def play(a, share=0.8, gpu=97, p=None, watts=10.0, launch=None, **k):
    """One session at that share of its target."""
    B.LAUNCH[a] = launch or next(LAUNCHES)
    GPU[0], m._apu_watts = gpu, lambda: watts
    B.run(B.play(p or B.plugin(), a, fps=round(m._game_fps(a, GOAL) * share), **k))
