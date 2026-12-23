"""Each new session's own identity and whole print (docs/design/b06/IDENTITY.md), from the game opening to its row and its sample, through the backend's
own steps, and that nothing else changes. Made-up games in a folder of this run's own, that's checked for room and removed at the end. No network, no
processes, no real library.  Usage: python3 tests/test_session_ids.py"""
import asyncio
import atexit
import itertools
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def _blocked(*a, **k):
    raise OSError("blocked in tests")


subprocess.run = subprocess.Popen = subprocess.check_output = _blocked
socket.socket.connect = socket.create_connection = _blocked
if not hasattr(time, "CLOCK_BOOTTIME"):  # macOS, tests only
    time.CLOCK_BOOTTIME, _clock = -7, getattr(time, "clock_gettime", None)
    time.clock_gettime = lambda c: time.monotonic() if c == time.CLOCK_BOOTTIME else _clock(c)
OWN = Path(tempfile.mkdtemp(prefix="sweetspot-ids-")).resolve()  # (the temporary folder may be behind a link itself: the only ones here are the made-up ones)
atexit.register(shutil.rmtree, OWN, True)
if shutil.disk_usage(OWN).free < 100 << 20:
    raise SystemExit("Not enough room for the made-up games: 100 MB")
tempfile.tempdir = str(OWN)  # all that this run makes, test_device.py's consoles included, is in it
os.environ.update(HOME=str(OWN / "home"), DECKY_PLUGIN_SETTINGS_DIR=str(OWN / "settings"))
for _k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME"):
    os.environ.pop(_k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_device as t  # noqa: E402

os.environ["SWEETSPOT_SYSROOT"] = str(t.ROOTS["rog_ally_x"])
m = t.import_main()
for _d in (m.HOME, m.STEAM, m.BACKUP_DIR, m.OVERRIDES_DIR, t.TMP):
    assert _d.resolve().is_relative_to(OWN.resolve()), _d
os.environ["HOME"] = str(m.HOME)
m._game_running = lambda a: False
m._situation = lambda: "bateria"
m._http_json = lambda *a, **k: None
m.CLOSED_QUIET_S = 0
m.ludusavi.DATA, m.ludusavi.FRESH = OWN / "no-index", OWN / "no-index"
m.PROFILES_DIR = OWN / "profiles"
m.PROFILES_DIR.mkdir(parents=True)

TESTS, _ID = [], itertools.count(1888000)
GOAL = "equilibrado"
INI = ("[Video]\nShadowQuality=2\nReflectionQuality=3\nTextureQuality=3\nVSync=true\n[Audio]\nVolume=7\nVoiceLanguage=es\n"
       "[Player]\nAccountName=somebody\nFoo=1\n")
S, R, T = "Video/ShadowQuality", "Video/ReflectionQuality", "Video/TextureQuality"
CLOCK = itertools.count(1)  # each session ends in another minute
_strftime = time.strftime
LAUNCH: dict = {}  # {game: what _launch_now says}
_real = {k: getattr(m, k) for k in ("_launch_now", "_whole_now", "_open_session")}
m._launch_now = lambda a: LAUNCH.get(a)
m._apu_watts = lambda: 9.0


def test(fn):
    TESTS.append(fn)
    return fn


def eq(a, b, what=""):
    assert a == b, f"{what}: {a!r} != {b!r}"


def file_of(a) -> Path:
    return m.STEAM / f"steamapps/compatdata/{a}/pfx/drive_c/users/steamuser/Docs/a.ini"


def game(text=INI, keys=((S, "2"), (R, "3")), **more) -> int:
    """A made-up Steam game with a checked profile that writes those keys, and no others of its file."""
    a = next(_ID)
    (m.STEAM / f"steamapps/common/Game{a}").mkdir(parents=True)
    (m.STEAM / f"steamapps/appmanifest_{a}.acf").write_text(f'"AppState"\n{{\n"appid" "{a}"\n"name" "Game{a}"\n"installdir" "Game{a}"\n"buildid" "1"\n}}\n')
    file_of(a).parent.mkdir(parents=True)
    file_of(a).write_text(text)
    f = "{user}/Docs/a.ini"
    (m.PROFILES_DIR / f"{a}.json").write_text(json.dumps({
        "appid": a, "name": f"Game{a}", "adapter_verified": True, "capture": {"file": f, "format": "ini", "keys": [k for k, _ in keys], "method": "manual"},
        "presets": {GOAL: {"files": [{"file": f, "format": "ini", "key": k, "value": v, "label": k} for k, v in keys], "tdp_w": 15}}, **more}))
    LAUNCH[a] = m.identity.launch_of("made-up boot", a)
    asyncio.run(m.Plugin().set_game_goal(a, GOAL))
    return a


def plugin(fresh=False):
    """The backend. fresh: it has just been loaded, and what's running was already."""
    p = m.Plugin()
    p._watch_ticked = not fresh
    return p


async def play(p, a, minutes=12, fps=60, during=None, end=True):
    """A session through the backend's own steps: it opens, it's sampled past its menus, and it closes."""
    await p._on_start(a)
    ses = p._sessions[a]
    ses["m0"] -= minutes * 60
    ses["boot0"] -= minutes * 60
    ses["fps"] = [[fps, fps - 3, 8, 60 * (i + 1), "gamescope", 0] for i in range(minutes)]
    for _ in range(12):
        p._sample_power({a})
    if during:
        during(ses)
    if end:
        at = f"2026-01-02 {next(CLOCK) // 60:02d}:{(next(CLOCK)) % 60:02d}"
        m.time.strftime = lambda f, *x: at if f == "%Y-%m-%d %H:%M" and not x else _strftime(f, *x)
        try:
            await p._on_exit(a)
        finally:
            m.time.strftime = _strftime


def rows(a) -> list:
    return m._sessions_all().get(str(a)) or []


def samples(a) -> list:
    d = json.loads(m.EVIDENCE.read_text())
    return [s for w in (d.get(str(a)) or {}).values() for s in w["samples"]]


def run(coro):
    return asyncio.run(coro)


@test
def a_new_session_has_its_identity_and_both_whole_prints():
    a, p = game(), plugin()
    run(play(p, a))
    (r,), (s,) = rows(a), samples(a)
    eq([sorted(r["id"]), r["id"]["launch"], r["id"]["part"], r["id"]["doubt"], m.identity.whole(r)], [["doubt", "launch", "part", "sid"], LAUNCH[a], 1, None, True])
    w0, w1 = r["ctx0"]["whole"], r["ctx1"]["whole"]
    eq([w0["why"], m.identity.compared(w0, w1)], [None, ("same", [])])
    eq(len(w0["marks"]), 4, "shadows, reflections, V-Sync and the textures, that the priority doesn't write")
    eq([s["id"], s["whole"]], [r["id"], {"v": m.identity.V, "print": w0["print"], "loose": w0["loose"], "why": None}])
    eq([len(m.identity.sessions([r, s])), m.identity.proving([r, s])], [1, [0]], "the row and its sample are one session")
    eq([s["sid"], m.evidence.sid(r)], [m.evidence.sid(m.identity.bare(r))] * 2, "the usual name is the usual one")
    eq(json.loads(m.OPEN_SESSIONS.read_text()), {}, "nothing's left noted as open")
    run(play(p, a))
    eq(len({x["id"]["sid"] for x in rows(a)}), 2)


@test
def what_todays_print_doesnt_see():
    """The textures aren't the priority's: today's print is the same with others, and the whole one isn't. The volume changes neither."""
    a, p = game(), plugin()
    run(play(p, a))
    file_of(a).write_text(INI.replace("TextureQuality=3", "TextureQuality=1"))
    run(play(p, a))
    file_of(a).write_text(INI.replace("Volume=7", "Volume=2"))
    run(play(p, a))
    file_of(a).write_text(INI.replace("Foo=1", "Foo=2"))  # nobody knows what it is
    run(play(p, a))
    one, textures, volume, foo = rows(a)
    eq(len({r["ctx0"]["gfx"]["print"] for r in rows(a)}), 1)
    state, diff = m.identity.compared(one["ctx0"]["whole"], textures["ctx0"]["whole"])
    eq([state, len(diff)], ["other", 1])
    eq(m.identity.compared(one["ctx0"]["whole"], volume["ctx0"]["whole"])[0], "same")
    eq(m.identity.compared(one["ctx0"]["whole"], foo["ctx0"]["whole"])[0], None)

    def moved(_):
        file_of(a).write_text(INI.replace("TextureQuality=3", "TextureQuality=0"))
    file_of(a).write_text(INI)
    run(play(p, a, during=moved))
    eq([samples(a)[-1]["whole"]["print"], samples(a)[-1]["whole"]["why"]], [None, "moved"], "changed while played: it's nobody's")


@test
def a_reload_with_the_game_open():
    a, p = game(), plugin()
    run(play(p, a, end=False))
    was = p._sessions[a]["id"]
    run(play(plugin(fresh=True), a))  # another process of the plugin: nothing in memory, the game goes on
    (r,) = rows(a)
    eq([r["id"]["sid"], r["id"]["part"], r["id"]["doubt"]], [was["sid"], 2, "resumed"])
    eq([m.identity.whole(r), m.identity.proving([r])], [False, []])
    run(play(plugin(), a))
    eq([rows(a)[1]["id"]["doubt"], rows(a)[1]["id"]["sid"] != was["sid"]], [None, True], "and the next one is a new one, whole")
    # reloaded twice; and with another launch that nobody saw open
    a = game()
    run(play(plugin(), a, end=False))
    run(play(plugin(fresh=True), a, end=False))
    run(play(plugin(fresh=True), a))
    eq([rows(a)[0]["id"]["part"], rows(a)[0]["id"]["doubt"]], [3, "resumed"])
    a = game()
    run(play(plugin(), a, end=False))
    LAUNCH[a] = m.identity.launch_of("made-up boot", 5)
    run(play(plugin(fresh=True), a))
    eq([rows(a)[0]["id"]["part"], rows(a)[0]["id"]["doubt"]], [1, "unseen"])


@test
def when_it_cant_be_told_its_in_doubt():
    a = game()
    run(play(plugin(fresh=True), a))
    eq(rows(a)[0]["id"]["doubt"], "unseen", "already running when the plugin came")
    # one left open whose launch, or this one's, isn't known
    for first, second in ((None, "x"), ("x", None), (None, None)):
        a = game()
        LAUNCH[a] = first and m.identity.launch_of(first, 7)
        run(play(plugin(), a, end=False))
        LAUNCH[a] = second and m.identity.launch_of(second, 7)
        run(play(plugin(), a))
        eq([rows(a)[0]["id"]["doubt"], rows(a)[0]["id"]["part"]], ["unseen", 1], f"{first} {second}")
    # the console was turned off with it open: another boot, and its start was seen
    a = game()
    run(play(plugin(), a, end=False))
    LAUNCH[a] = m.identity.launch_of("another boot", a)
    run(play(plugin(), a))
    eq(rows(a)[0]["id"]["doubt"], None)
    # a damaged note, and one that isn't as it should be
    for text in ("{", "[]", None):
        a = game()
        m.OPEN_SESSIONS.write_text(text if text else json.dumps({str(a): {"sid": 3}}))
        run(play(plugin(), a))
        eq(rows(a)[0]["id"]["doubt"], "unseen", str(text))
        eq(json.loads(m.OPEN_SESSIONS.read_text()), {})
    # it can't be noted, or something fails: the session is recorded as ever
    a, write = game(), m._write_atomic

    def full(path, text):
        if path == m.OPEN_SESSIONS:
            raise OSError(28, "made up")
        return write(path, text)
    m._write_atomic = full
    try:
        run(play(plugin(), a))
    finally:
        m._write_atomic = write
    eq([len(rows(a)), rows(a)[0]["id"]["doubt"]], [1, None])

    def fails(*_a):
        raise ValueError("made up")
    a, m._open_session, m._whole_now = game(), fails, fails
    try:
        run(play(plugin(), a))
    finally:
        m._open_session, m._whole_now = _real["_open_session"], _real["_whole_now"]
    eq([rows(a)[0]["id"]["doubt"], "whole" in rows(a)[0]["ctx0"], samples(a)[0].get("whole")], ["unseen", False, None])


@test
def gone_for_a_moment():
    """The watcher gives a game ten seconds before closing its session: if what comes back isn't known to be the same launch, there may be two in it."""
    for now, doubt in ((lambda a: LAUNCH[a], None), (lambda a: "another", "unseen"), (lambda a: None, "unseen")):
        a, p = game(), plugin()

        async def both():
            await play(p, a, end=False)
            LAUNCH[a] = now(a)
            await p._still_that_launch(a)
        run(both())
        eq(p._sessions[a]["id"]["doubt"], doubt)
    run(plugin()._still_that_launch(1))  # (no session: nothing)


@test
def another_backend_keeps_its_note():
    """A newer one took the session over: the old one closing doesn't take its note away."""
    a, old = game(), plugin()
    run(play(old, a, end=False))
    new = plugin(fresh=True)
    run(play(new, a, end=False))
    run(old._on_exit(a))
    eq(json.loads(m.OPEN_SESSIONS.read_text())[str(a)]["part"], 2)
    run(new._on_exit(a))
    assert str(a) not in json.loads(m.OPEN_SESSIONS.read_text())
    eq([len(m.identity.sessions(rows(a))), m.identity.proving(rows(a))], [1, []], "two rows of one session, and neither proves anything")


@test
def a_lost_or_short_one_is_let_go():
    a, p = game(), plugin()
    run(play(p, a, minutes=1))
    eq([rows(a), str(a) in json.loads(m.OPEN_SESSIONS.read_text())], [[], False])
    run(play(p, a, end=False))
    run(p._session_lost(a, "made up"))
    eq([rows(a), str(a) in json.loads(m.OPEN_SESSIONS.read_text())], [[], False])


@test
def the_launch_is_the_oldest_process():
    """With this very process standing for the game's: none is started, and none has Steam's variables."""
    mine, known = Path("/proc/self/environ"), m._env_appids
    if not mine.exists():
        return  # (only Linux has it)
    env = mine.read_bytes().split(b"\0")
    m._env_appids = lambda e: {42} if e == env else set()
    try:
        x = _real["_launch_now"](42)
        eq([x, _real["_launch_now"](43)], [_real["_launch_now"](42), None])
        eq(x, m.identity.launch_of(m.filesafe._owner()["boot"], min(m._proc_start(d.name) for d in Path("/proc").glob("[0-9]*") if _env(d) == env)))
    finally:
        m._env_appids = known


def _env(d):
    try:
        return (d / "environ").read_bytes().split(b"\0")
    except OSError:
        return None


@test
def an_unknown_console_says_nothing_more():
    """generic is the name of every console that isn't known: the session has its name and says it's there, and nothing tells whose it is."""
    detect = m.device.detect
    m.device.detect = lambda *x, **k: {**detect(*x, **k), "id": "generic"}
    try:
        a = game()
        run(play(plugin(), a))
    finally:
        m.device.detect = detect
    (r,) = rows(a)
    eq([r["ctx0"]["where"]["device"], sorted(r["id"])], ["generic", ["doubt", "launch", "part", "sid"]])


@test
def nothing_of_the_player_is_in_it():
    a = game()
    run(play(plugin(), a))
    (r,), (s,) = rows(a), samples(a)
    new = json.dumps([r["id"], r["ctx0"]["whole"], r["ctx1"]["whole"], s["id"], s["whole"], json.loads(m.OPEN_SESSIONS.read_text())])
    for x in ("somebody", "Account", "Shadow", "Texture", "Docs", "steamuser", "{user}", "made-up boot", str(a), str(m.HOME), "2026"):
        assert x not in new, x
    import re
    for v in (*r["ctx0"]["whole"]["marks"], *r["ctx0"]["whole"]["marks"].values()):
        assert re.fullmatch("[0-9a-f]{10}", v), v


@test
def the_whole_print_of_each_kind_of_file():
    P = m.prints

    def look(fmt, text, keys, name="{user}/x", extra=(), **k):
        return P.whole({"entries": [{"file": name, "key": x, "format": fmt} for x in keys], "files": [(name, fmt), *extra], "places": {name: "x", "{prefix}/x": "x"},
                        "texts": {"x": text}, "mine": [f"{name}::{x}" for x in keys], **k}, {f: (g, None) for f, g in m.GETTERS.items()},
                       lambda f, t: [(x, m._setting_path(f, x), v) for x, v in m.discovery.every_pair(f, t)])
    for fmt, text, key in (("ini", "[V]\nShadowQuality=2\n", "V/ShadowQuality"), ("kv", "ShadowQuality 2\n", "ShadowQuality"), ("json", '{"v": {"ShadowQuality": 2, "on": true}}', "v.ShadowQuality"),
                           ("json", '{"v": {"ShadowQuality": true}}', "v.ShadowQuality"), ("json", '{"v": {"ShadowQuality": 0.50}}', "v.ShadowQuality"),
                           ("xml_elem", "<a><ShadowQuality>2</ShadowQuality></a>", "ShadowQuality"), ("xml_attr", '<ShadowQuality value="2"/>', "ShadowQuality@value"),
                           ("vdf", '"setting.shadowquality"  "2"\n', "setting.shadowquality")):
        g = look(fmt, text, [key])
        eq([g["why"], len(g["marks"])], [None, 1], f"{fmt} {text}")
        eq(g, look(fmt, text, [key], extra=[("{prefix}/x", fmt)]), "a file with two names is one")
    eq(look("ini", "[V]\nShadowQuality=2\nShadowQuality=1\n", ["V/ShadowQuality"])["why"], "twice")
    eq(look("ini", "[V]\nA=2\n", ["V/ShadowQuality"])["why"], "unread")
    eq(look("ini", None, ["V/ShadowQuality"])["why"], "unread")
    eq(look("ini", None, [])["why"], "unread")
    eq(look("json", "{", ["v"])["why"], "unread")
    many = "[V]\n" + "".join(f"Shadow{i}Quality=1\n" for i in range(P.MARKS + 1))
    g = look("ini", many, [])
    eq([g["why"], g["print"], g["marks"]], ["many", None, {}])
    eq(look("ini", "[V]\nShadowQuality=2\n", ["V/ShadowQuality"], game_sets=["{prefix}/x::V/ShadowQuality"])["why"], "nothing", "the game sets it itself")


@test
def older_rows_are_as_they_were():
    """A history from before, as it is: not one byte of it changes, and the next session goes after it."""
    a, p = game(), plugin()
    run(play(p, a))
    d = m._sessions_all()
    old = [m.identity.bare(r) for r in d[str(a)]] + [{"preset": GOAL, "min": 20, "fps": 58, "low": 50, "w": 9, "at": "2025-01-01 10:00"}, "damaged"]
    m.SESSIONS.write_text(json.dumps({**d, str(a): old}))
    m.EVIDENCE.unlink()
    m._PROOFS_SEEN.clear()
    text = m.SESSIONS.read_bytes()
    before = m._proofs()
    assert all("id" not in s and "whole" not in s for w in before[str(a)].values() for s in w["samples"])
    run(m.Plugin().get_sessions(a, GOAL, 60))
    eq(m.SESSIONS.read_bytes(), text, "looking at it writes nothing")
    run(play(p, a))
    eq(rows(a)[:3], old)
    eq(["id" in s for s in samples(a)], [False, True])


def panel(a, seen):
    async def all_():
        p = m.Plugin()
        return [await p.get_sessions(a, GOAL, 60), await p.get_sessions(a), await p.get_game(a)]
    out = json.loads(json.dumps(run(all_()), default=str).replace(str(a), "1000000"))
    return seen(out)


@test
def everything_else_comes_out_the_same():
    """The same sessions with the new part and with it taken out: the old fields, what's returned to who learns, what's learned, what's proved and what the
    panel is told are the same ones."""
    def story(on):
        a = game()
        if not on:
            m._open_session, m._whole_now = (lambda *x: None), (lambda *x: None)
        p, back, close = plugin(), [], m.Plugin._close_session

        def seen(self, appid):
            back.append(close(self, appid))
            return back[-1]
        m.Plugin._close_session = seen
        clock = globals()["CLOCK"]
        globals()["CLOCK"] = itertools.count(1)
        try:
            for fps, text in ((60, INI), (60, INI), (41, INI), (60, INI.replace("TextureQuality=3", "TextureQuality=1")), (60, INI.replace("ShadowQuality=2", "ShadowQuality=1"))):
                file_of(a).write_text(text)
                run(play(p, a, fps=fps))
            run(play(plugin(fresh=True), a))
            run(play(p, a, minutes=1))
        finally:
            m.Plugin._close_session = close
            globals()["CLOCK"] = clock
            m._open_session, m._whole_now = _real["_open_session"], _real["_whole_now"]
        say = lambda x: json.loads(json.dumps(x, default=str).replace(str(a), "1000000"))  # noqa: E731
        d = json.loads(m.EVIDENCE.read_text())[str(a)]
        ways = {k: {**w, "samples": [{x: v for x, v in s.items() if x not in ("id", "whole")} for s in w["samples"]],
                    "best": w["best"] and {x: v for x, v in w["best"].items() if x not in ("id", "whole")}} for k, w in d.items()}
        tune = json.loads(m.TUNE_FILE.read_text()).get(str(a)) if m.TUNE_FILE.exists() else None
        return a, [say(back), say([m.identity.bare(r) for r in rows(a)]), say(ways), say(tune), panel(a, say)], back
    (a, new, back), (b, old, _) = story(True), story(False)
    eq([len(rows(a)), len(rows(b))], [6, 6])
    assert all("id" in r for r in rows(a)) and not any("id" in r or "whole" in r["ctx0"] for r in rows(b))
    assert not any(r and ("id" in r or "whole" in r["ctx0"]) for r in back), "who learns gets what they always did"
    for name, x, y in zip(("returned", "rows", "proofs", "learned", "panel"), new, old):
        eq(x, y, name)
    assert "whole" not in json.dumps(new[4][:2]) and "launch" not in json.dumps(new[4][:2])


@test
def a_controlled_trials_has_only_its_identity():
    r = {"trial": {"id": "x"}, "ctx0": {"a": 1}, "ctx1": {"a": 1}}
    eq(m.identity.noted(r, {"sid": "s"}, {"print": 1}, {"print": 1}), {**r, "id": {"sid": "s"}})
    eq(r, {"trial": {"id": "x"}, "ctx0": {"a": 1}, "ctx1": {"a": 1}})


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb = e.__traceback__
            while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == __file__:
                tb = tb.tb_next
            print("FAIL ", f.__name__, tb.tb_lineno, type(e).__name__, str(e)[:900])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
