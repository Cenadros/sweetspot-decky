"""Each new session's own identity and whole print (docs/design/b06/IDENTITY.md), from the game opening to its row and its sample, through the backend's
own steps, and that nothing else changes. Made-up games in a folder of this run's own, that's checked for room and removed at the end. No network, no
processes, no real library.  Usage: python3 tests/test_session_ids.py"""
import asyncio
import atexit
import hashlib
import inspect
import itertools
import json
import os
import re
import secrets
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
LAUNCH: dict = {}  # {game: when its oldest process started, as _running_appids tells it}
BOOT = ["made-up boot"]
_real = {k: getattr(m, k) for k in ("_up_for", "_whole_now", "_open_session")}
m.filesafe._owner = lambda: {"boot": BOOT[0], "pid": os.getpid()}
m._up_for = lambda start: 3.0  # just opened
m._apu_watts = lambda: 9.0
# nothing of the machine this runs on: neither its screen nor its charger
m._screen_now = lambda: "own"
m._plugged_now = lambda b=None: False
m._battery = lambda: {"status": "Discharging", "pct": 80, "power_w": None}
m._apu_temp = m.sensors.gpu_busy = lambda *a, **k: None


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
    LAUNCH[a] = a
    asyncio.run(m.Plugin().set_game_goal(a, GOAL))
    return a


def plugin(fresh=False):
    """The backend. fresh: it has just been loaded, and what's running was already."""
    p = m.Plugin()
    p._watch_ticked = not fresh
    return p


async def play(p, a, minutes=12, fps=60, during=None, end=True):
    """A session through the backend's own steps: it opens, it's sampled past its menus, and it closes."""
    p._starts = {a: LAUNCH[a]} if LAUNCH[a] else {}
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
    eq([sorted(r["id"]), r["id"]["launch"], r["id"]["part"], r["id"]["doubt"], m.identity.whole(r)], [["doubt", "launch", "part", "sid"], m.identity.launch_of(BOOT[0], a), 1, None, True])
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
    LAUNCH[a] = 5
    run(play(plugin(fresh=True), a))
    eq([rows(a)[0]["id"]["part"], rows(a)[0]["id"]["doubt"]], [1, "unseen"])


@test
def when_it_cant_be_told_its_in_doubt():
    a = game()
    run(play(plugin(fresh=True), a))
    eq(rows(a)[0]["id"]["doubt"], "unseen", "already running when the plugin came")
    a = game()
    LAUNCH[a] = None
    run(play(plugin(), a))
    eq(rows(a)[0]["id"]["doubt"], "unseen", "no telling which launch it is, nor whether it's another later")
    # one left open whose launch, or this one's, isn't known
    for first, second in ((None, 7), (7, None), (None, None)):
        a = game()
        LAUNCH[a] = first
        run(play(plugin(), a, end=False))
        LAUNCH[a] = second
        run(play(plugin(), a))
        eq([rows(a)[0]["id"]["doubt"], rows(a)[0]["id"]["part"]], ["unseen", 1], f"{first} {second}")
    # the console was turned off with it open: another boot, and its start was seen
    a = game()
    run(play(plugin(), a, end=False))
    BOOT[0] = "another boot"  # (the same ticks after it: it's another launch all the same)
    try:
        run(play(plugin(), a))
    finally:
        BOOT[0] = "made-up boot"
    eq(rows(a)[0]["id"]["doubt"], None)
    # the watcher was busy, and got to it when it had been open for a while
    a, m._up_for = game(), lambda start: m.OPENED_S + 1
    try:
        run(play(plugin(), a))
    finally:
        m._up_for = lambda start: 3.0
    eq(rows(a)[0]["id"]["doubt"], "unseen")
    # a damaged note, and one that isn't as it should be
    for text in ("{", "[]", "[" * 200000, None):
        a = game()
        m.OPEN_SESSIONS.write_text(text if text else json.dumps({str(a): {"sid": 3}}))
        run(play(plugin(), a))
        eq(rows(a)[0]["id"]["doubt"], "unseen", str(text)[:9])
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


async def watched(p, looks):
    """The backend's own watcher, with what it finds each time it looks: {game: when its oldest process started (None: it can't be read)}."""
    looks, find, sleep = list(looks), m._running_appids, asyncio.sleep

    def finds(marks=None, starts=None):
        now = looks.pop(0)
        starts.update({a: s for a, s in now.items() if s})
        return set(now)

    async def soon(s):
        if s == 5 and not looks:
            raise asyncio.CancelledError
        await sleep(0)
    m._running_appids, asyncio.sleep = finds, soon
    try:
        await p._watch()
    except asyncio.CancelledError:
        pass
    finally:
        m._running_appids, asyncio.sleep = find, sleep


@test
def the_watcher_tells_two_launches_from_one():
    for looks, doubt in (([5, 5, 5], None), ([5, 5, None, 5], None), ([5, 9], "unseen"), ([5, "-", 5], None), ([5, "-", 9], "unseen"), ([5, "-", None], "unseen"), ([None, 5], "unseen")):
        a, p = game(), plugin()
        run(watched(p, [{}] + [{} if x == "-" else {a: x} for x in looks]))
        eq([p._sessions[a]["id"]["doubt"], p._sessions[a]["id"]["part"]], [doubt, 1], str(looks))
    a, p = game(), plugin(fresh=True)
    run(watched(p, [{a: 5}]))
    eq(p._sessions[a]["id"]["doubt"], "unseen", "it was there the first time it looked")


@test
def ended_as_it_was_being_named():
    a, p, real = game(), plugin(), m._open_session

    def ends(*x):
        i = real(*x)
        p._sessions.pop(a)
        return i

    async def go():
        p._sessions = {a: {}}
        await p._identify(a)
    m._open_session = ends
    try:
        run(go())
    finally:
        m._open_session = real
    assert str(a) not in json.loads(m.OPEN_SESSIONS.read_text())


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
        starts: dict = {}
        eq(m._running_appids(None, starts), {42})
        eq(starts, {42: min(m._proc_start(d.name) for d in Path("/proc").glob("[0-9]*") if _env(d) == env)})
        assert 0 <= _real["_up_for"](m._proc_start("self")) < 3600
        eq(m._running_appids(), {42})
    finally:
        m._env_appids = known


def _env(d):
    try:
        return (d / "environ").read_bytes().split(b"\0")
    except OSError:
        return None


@test
def a_screen_that_cant_be_told():
    """The session is still recorded, with its identity and what was measured, and it's proof of nothing: no sample, and it says the screen wasn't known.
    With the new part taken out, the same."""
    def one(on):
        if not on:
            m._open_session, m._whole_now = (lambda *x: None), (lambda *x: None)
        a, known, m._screen_now = game(), m._screen_now, lambda: None
        try:
            run(play(plugin(), a))
        finally:
            m._screen_now, m._open_session, m._whole_now = known, _real["_open_session"], _real["_whole_now"]
        return a, rows(a)
    (a, (r,)), (b, (old,)) = one(True), one(False)
    eq([r["id"]["doubt"], r["ctx0"]["whole"]["why"], r["fps"], r["w"], r["min"]], [None, None, 60, 9.0, 12], "what was seen is kept")
    eq([r["lost"], r["ctx0"]["where"]["screen"], r["ctx1"]["where"]["screen"], m.evidence.same_config(r)], [["screen"], None, None, None])
    eq([str(x) in json.loads(m.EVIDENCE.read_text()) for x in (a, b)], [False, False], "no sample is made up")
    when = lambda x: {k: v for k, v in m.identity.bare(x).items() if k != "at"}  # noqa: E731
    eq(when(r), when(old))
    # not known for a moment only, while it was played: the same
    a, p = game(), plugin()

    def blinks(_):
        known, m._screen_now = m._screen_now, lambda: None
        p._sample_power({a})
        m._screen_now = known
    run(play(p, a, during=blinks))
    eq([rows(a)[0]["lost"], str(a) in json.loads(m.EVIDENCE.read_text())], [["screen"], False])


class Unknown:
    """The console is one nobody knows."""
    def __enter__(self):
        self.detect = m.device.detect
        m.device.detect = lambda *x, **k: {**self.detect(*x, **k), "id": "generic"}

    def __exit__(self, *_):
        m.device.detect = self.detect


def marks() -> list:
    """What there is of it, but for the empty file by which they take turns."""
    return sorted(p.name for p in m.INSTALL_MARK.parent.glob("install_mark*") if p.name != "install_mark.lock")


def forget():
    """Another installation: with no mark yet."""
    for f in m.INSTALL_MARK.parent.glob("install_mark*"):
        f.unlink()


@test
def an_unknown_consoles_sessions_are_told_by_its_installation():
    I, a, forget_ = m.identity, game(), forget
    forget_()
    with Unknown():
        run(play(plugin(), a))
        run(play(plugin(), a))
        mark = m.INSTALL_MARK.read_text()
        one, two = rows(a)
        eq([one["ctx0"]["where"]["device"], sorted(one["id"])], ["generic", ["doubt", "install", "launch", "part", "sid"]])
        eq([I.is_mark(mark), I.ours(one, mark), I.ours(two, mark), one["id"]["install"] != two["id"]["install"]], [True] * 4)
        eq(m.INSTALL_MARK.stat().st_mode & 0o777, 0o600)
        everything = "".join(p.read_text(errors="replace") for d in (m.SESSIONS.parent, m.INSTALL_MARK.parent) for p in d.rglob("*") if p.is_file() and p != m.INSTALL_MARK)
        assert mark not in everything, "it's only in its own file: neither in the history nor in its samples"
        eq(samples(a)[0]["id"], one["id"])
        # its data brought to another installation, or this one's mark lost: they aren't its own, and the next ones are
        forget_()
        run(play(plugin(), a))
        other = m.INSTALL_MARK.read_text()
        eq([I.ours(r, other) for r in rows(a)], [False, False, True])
        eq([I.ours(r, None) for r in rows(a)], [False] * 3)
        # one from before there was any, one that says another's seal as its own, and a damaged one
        old = {k: v for k, v in one.items() if k != "id"}
        for r in (old, {**two, "id": {**two["id"], "install": one["id"]["install"]}}, {**one, "id": {**one["id"], "install": None}}, {**one, "id": 3}, {**one, "ctx0": None}):
            eq(I.ours(r, mark), False)
        # a reload keeps it: it's still that session
        a = game()
        run(play(plugin(), a, end=False))
        run(play(plugin(fresh=True), a))
        eq([rows(a)[0]["id"]["doubt"], I.ours(rows(a)[0], other)], ["resumed", True])


@test
def a_known_console_has_no_mark():
    forget()
    a = game()
    run(play(plugin(), a))
    eq([m.INSTALL_MARK.exists(), "install" in rows(a)[0]["id"], m.identity.ours(rows(a)[0], None)], [False, False, True])


@test
def the_mark_cant_be_kept_or_is_damaged():
    I = m.identity
    with Unknown():
        for text in ("", "x" * 32, "ab" * 17):
            forget()
            m.INSTALL_MARK.write_text(text)
            a = game()
            run(play(plugin(), a))
            assert I.ours(rows(a)[0], m.INSTALL_MARK.read_text())
            eq(marks(), ["install_mark"], "nothing of the damaged one is left")
        forget()
        m.INSTALL_MARK.write_bytes(b"\xff\xfe")
        assert I.is_mark(m._install_mark())
        # no room for it: the session is recorded as ever, and claims nothing
        forget()
        real = os.fsync

        def full(*_a, **_k):
            raise OSError(28, "made up")
        os.fsync, a = full, game()
        try:
            run(play(plugin(), a))
        finally:
            os.fsync = real
        eq([len(rows(a)), rows(a)[0]["id"]["doubt"], "install" in rows(a)[0]["id"], marks()], [1, None, False, []])
        # it can't be read: no seal, and it isn't written over
        forget()
        mark = m._install_mark()
        m.INSTALL_MARK.chmod(0)
        if not os.access(m.INSTALL_MARK, os.R_OK):
            a = game()
            run(play(plugin(), a))
            eq(["install" in rows(a)[0]["id"], rows(a)[0]["id"]["doubt"]], [False, None])
        m.INSTALL_MARK.chmod(0o600)
        eq(m._install_mark(), mark)
        forget()


@test
def a_name_already_taken_is_left():
    """The temporary file's name is somebody's: a file, or a link to one. It's neither written, used nor removed, and another name is tried."""
    token, I = m.secrets.token_hex, m.identity
    theirs = OWN / "theirs.txt"
    theirs.write_text("theirs")
    for kind in ("file", "link"):
        forget()
        taken = m.INSTALL_MARK.with_name("install_mark.0badcafe.tmp")
        taken.symlink_to(theirs) if kind == "link" else taken.write_text("theirs")
        for names, made in ((["0badcafe", "12345678"], True), (["0badcafe"] * 5, False)):
            left = iter(names)
            m.INSTALL_MARK.unlink(missing_ok=True)
            m.secrets.token_hex = lambda n=None: next(left) if n == 4 else token(n)
            try:
                got = m._install_mark()
            finally:
                m.secrets.token_hex = token
            eq([I.is_mark(got), taken.is_symlink(), taken.read_text(), theirs.read_text(), marks()], [made, kind == "link", "theirs", "theirs", ["install_mark"] * made + [taken.name]], f"{kind} {names}")
    # it can't take its place, and somebody's file has its name by then: that one stays
    forget()
    replace = os.replace

    def swapped(x, y):
        os.unlink(x)
        Path(x).write_text("theirs")
        raise OSError(5, "made up")
    os.replace = swapped
    try:
        m._install_mark()
        raise AssertionError("it was made")
    except OSError:
        pass
    finally:
        os.replace = replace
    eq([p.read_text() for p in m.INSTALL_MARK.parent.glob("install_mark.*.tmp")], ["theirs"])
    forget()


@test
def put_right_by_several_at_once():
    """All of them see it's missing or damaged at the same time: one makes it, and nobody replaces a good one."""
    import threading
    I = m.identity
    for was in (None, "damaged"):
        for _ in range(20):
            forget()
            if was:
                m.INSTALL_MARK.write_text(was)
            together, got, valid, n = threading.Barrier(8), [], I.is_mark, threading.local()

            def looks(v):
                ok = valid(v)
                if not getattr(n, "seen", False):  # nobody goes on till all have looked
                    n.seen = True
                    together.wait(10)
                return ok

            def one():
                if was is None:
                    together.wait(10)
                got.append(m._install_mark())
            if was:
                I.is_mark = looks
            ts = [threading.Thread(target=one) for _ in range(8)]
            try:
                [x.start() for x in ts]
                [x.join(20) for x in ts]
            finally:
                I.is_mark = valid
            eq([len(got), set(got), marks()], [8, {m.INSTALL_MARK.read_text()}, ["install_mark"]], str(was))
    forget()


@test
def the_mark_isnt_taken_anywhere():
    """Neither in the copy made of the data before an update, nor to the panel."""
    import tarfile
    forget()
    with Unknown():
        a = game()
        run(play(plugin(), a))
        mark = m.INSTALL_MARK.read_text()
        m.INSTALL_MARK.with_name("install_mark.12ab.tmp").write_text(mark)  # (the console went off as it was made)
        out = m.datastore.snapshot(m.SESSIONS.parent, m.INSTALL_MARK.parent, "test")
        with tarfile.open(out) as t:
            assert not any("install_mark" in n for n in t.getnames()) and any("sessions.json" in n for n in t.getnames())
        told = json.dumps(run(m.Plugin().get_sessions(a, GOAL, 60)), default=str) + json.dumps(run(m.Plugin().get_game(a)), default=str)
        assert mark not in told and rows(a)[0]["id"]["install"] not in told


HEX10, HEX16, HEX32 = (re.compile(f"[0-9a-f]{{{n}}}") for n in (10, 16, 32))


# What each hash has to be is worked out here, not by the functions that are being looked at: a date in them would be in both
def hashed(x, n: int) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()[:n]


def hashed_launch(started: int) -> str:
    return hashed([BOOT[0], started], 16)


def hashed_prints() -> dict:
    """INI's: the shadows, the reflections, the textures and V-Sync are of the image, and Foo is what nobody knows."""
    f, marks = "{user}/Docs/a.ini", {}
    for key, says in ((S, "n:2"), (R, "n:3"), (T, "n:3"), ("Video/VSync", "s:true")):
        name = hashed([1, "key", f, key], 10)
        marks[name] = hashed([1, "value", name, says], 10)
    return {"v": 1, "print": hashed(sorted(marks.items()), 16), "marks": marks, "loose": hashed([1, "loose", json.dumps([[f, "Player/Foo", "n:1"]])], 10), "game": [], "why": None}


def not_its_own(kept: dict, sid: str, launch: str, prints: dict, offer: list) -> list:
    """What a session keeps that isn't what it should → the fields. Random and hashed text may have any figures in it, the year's or a game's too, so those are
    never looked for inside it: each field is of its kind, there are no others, and each hash is the very one there should be.
    sid, launch: what it was given, and what its launch comes to. prints: the whole one of its graphics.
    offer: the marks of what was recommended as it opened."""
    bad = []

    def look(where, d, fields):
        if type(d) is not dict or set(d) != set(fields):
            bad.append(f"{where}: its fields")
        bad.extend(f"{where}.{k}" for k, fine in fields.items() if type(d) is dict and k in d and not fine(d[k]))

    def of(form):
        return lambda v: type(v) is str and form.fullmatch(v) is not None

    def number(n):
        return lambda v: type(v) is int and v == n
    own = {"sid": lambda v: of(HEX16)(v) and v == sid, "launch": lambda v: of(HEX16)(v) and v == launch, "part": number(1), "doubt": lambda v: v is None}
    short = {"v": number(1), "print": lambda v: of(HEX16)(v) and v == prints["print"], "loose": lambda v: of(HEX10)(v) and v == prints["loose"], "why": lambda v: v is None}
    whole = {**short, "game": lambda v: v == [], "marks": lambda v: type(v) is dict and all(of(HEX10)(x) for x in (*v, *v.values())) and v == prints["marks"]}
    note = {**{x: own[x] for x in ("sid", "launch", "part")}, "offer": lambda v: type(v) is list and all(of(HEX32)(x) for x in v) and v == offer}
    for where, fields in (("id", own), ("note", note), ("ctx0", whole), ("ctx1", whole), ("sample_id", own), ("sample", short)):
        look(where, kept.get(where), fields)
    if set(kept) != {"id", "note", "ctx0", "ctx1", "sample_id", "sample", "open"}:
        bad.append("others")
    return bad + (["open"] if kept.get("open") != {} else [])


def kept_with(sid: str, a: int) -> tuple:
    """All that a session of that game leaves, its random name being that one. note: what's noted while it's open; open: what of it is left noted once it's over.
    And the marks its note should have, with nothing recommended yet."""
    noted = lambda: json.loads(m.OPEN_SESSIONS.read_text()) if m.OPEN_SESSIONS.exists() else {}  # noqa: E731
    real, was, note, whose = m.identity.opened, noted(), {}, []
    assert inspect.signature(real).parameters["token"].default is secrets.token_hex, "what's replaced here is the system's own chance"

    def opened(*x, **k):
        assert len(x) < 4 and "token" not in k, "and nobody gives it another"
        return real(*x, **k, token=lambda n: sid)
    m.identity.opened = opened
    try:
        run(play(plugin(), a, during=lambda ses: (note.update(noted()), whose.append(ses["who"]))))
    finally:
        m.identity.opened = real
    assert {x: v for x, v in note.items() if x != str(a)} == was, "the other games' are as they were"
    r, s = rows(a)[-1], samples(a)[-1]
    return {"id": r["id"], "note": note[str(a)], "ctx0": r["ctx0"]["whole"], "ctx1": r["ctx1"]["whole"], "sample_id": s["id"], "sample": s["whole"],
            "open": {x: v for x, v in noted().items() if was.get(x) != v}}, [hashed([[sid, *whose], {}], 32)] * 2


@test
def nothing_of_the_player_is_in_it():
    prints, a = hashed_prints(), game()
    # a launch whose hash has the year in it, as a name may
    LAUNCH[a] = next(n for n in itertools.count(1) if "2026" in hashed_launch(n))
    launch = hashed_launch(LAUNCH[a])
    for sid in ("abcdefababcdefab", "abcd2026abcdefab", f"abcd{a}abcde", "2026010200012026"):
        k, offer = kept_with(sid, a)
        eq([k["id"]["sid"], not_its_own(k, sid, launch, prints, offer)], [sid, []], "figures that are only a coincidence")
        # and the words that no hash can have, anywhere
        for x in ("somebody", "Account", "Shadow", "Texture", "Docs", "steamuser", "{user}", BOOT[0], str(m.HOME)):
            assert x not in json.dumps(k) + m.OPEN_SESSIONS.read_text(), x
    # nor in what's noted of other games, that were left open
    for g, v in json.loads(m.OPEN_SESSIONS.read_text()).items():
        assert g != str(a) and {"sid", "launch", "part"} <= set(v) <= {"sid", "launch", "part", "offer"}, v
        assert HEX16.fullmatch(v["sid"]) and (v["launch"] is None or HEX16.fullmatch(v["launch"])) and type(v["part"]) is int and v["part"] < 10, v
        assert "offer" not in v or [bool(HEX32.fullmatch(x)) for x in v["offer"]] == [True, True], v
    # the graphics' marks may have them too (only their form is looked at here)
    odd = {**prints, "print": "ab2026cdef201802", "loose": "2026abcdef", "marks": {"ab2026cdef": "cd20262026"}}
    k = {**k, "ctx0": odd, "ctx1": odd, "sample": {x: odd[x] for x in ("v", "print", "loose", "why")}}
    eq(not_its_own(k, sid, launch, odd, offer), [])


@test
def something_of_the_player_would_be_seen():
    """The check above, with a leak in each field: as it's written, and passed off as a hash."""
    prints, a, sid = hashed_prints(), game(), "abcd2026abcdefab"
    launch, (k, offer) = hashed_launch(a), kept_with(sid, a)
    eq(not_its_own(k, sid, launch, prints, offer), [])
    minute, stamp, padded = rows(a)[0]["at"], "2026010200010000", f"{a:016d}"
    assert minute.startswith("2026-")
    mark = next(iter(prints["marks"]))
    leaks = [(w, f, v) for w in ("id", "note", "sample_id") for f, vs in (("sid", (minute, stamp, padded, a, sid + "\n", sid.upper())), ("launch", (minute, stamp, padded, BOOT[0], a)),
                                                                 ("part", (2026, "1", True, a)), ("doubt", ("somebody", minute, 2026)), ("at", (minute,)), ("name", (f"Game{a}",))) for v in vs]
    leaks += [(w, f, v) for w in ("ctx0", "ctx1", "sample") for f, vs in (("v", (2026, True)), ("print", (minute, stamp, padded, None)), ("loose", (minute, "2026010200", f"{a:010d}", "Foo=1")),
                                                                         ("why", ("somebody", "2026")), ("file", (str(file_of(a)),))) for v in vs]
    leaks += [(w, f, v) for w in ("ctx0", "ctx1") for f, vs in (("game", ([S], ["2026010200"], [f"{a:010d}"])),
                                                               ("marks", ({**prints["marks"], S: "2"}, {**prints["marks"], mark: "2"}, {**prints["marks"], mark: "2026010200"},
                                                                          {**prints["marks"], f"{a:010d}": prints["marks"][mark]}))) for v in vs]
    leaks += [("note", "offer", v) for v in ([], offer[:1], [offer[0], f"{a:032d}"], [offer[0], "somebody"], {"watts": 15})]
    for where, field, v in leaks:
        got = not_its_own({**k, where: {**k[where], field: v}}, sid, launch, prints, offer)
        eq(got, [f"{where}.{field}" if field in k[where] else f"{where}: its fields"], f"{where}.{field} = {v!r}")
    eq([not_its_own({**k, "open": {str(a): {"sid": sid}}}, sid, launch, prints, offer), not_its_own({**k, "account": "somebody"}, sid, launch, prints, offer)], [["open"], ["others"]])
    # and through the backend's own steps: a name made of when it's played, or of the game, that looks like any other
    for made in (stamp, padded):
        real, m.identity.new_sid = m.identity.new_sid, lambda token=None: made
        try:
            k, offer = kept_with(sid, a)
            eq(not_its_own(k, sid, launch, prints, offer), ["id.sid", "note.sid", "note.offer", "sample_id.sid"], made)
        finally:
            m.identity.new_sid = real


@test
def the_whole_print_of_each_kind_of_file():
    P = m.prints

    def look(fmt, text, keys, name="{user}/x", extra=(), **k):
        return P.whole({"entries": [{"file": name, "key": x, "format": fmt} for x in keys], "files": [(name, fmt), *extra], "places": {name: "x", "{prefix}/x": "x"},
                        "texts": {"x": text}, "mine": [f"{name}::{x}" for x in keys], **k}, {f: (g, None) for f, g in m.GETTERS.items()},
                       m.discovery.every_pair, m._setting_path)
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
    eq(look("ini", "[V]\n" + "".join(f"Volume{i}=1\n" for i in range(P.ROWS + 1)), [])["why"], "many")
    eq(look("ini", "[V]\nShadowQuality=2\n", ["V/ShadowQuality"], game_sets=["{prefix}/x::V/ShadowQuality"])["why"], "nothing", "the game sets it itself")


def with_format(a, fmt, text, keys):
    """The game's file is of another kind."""
    file_of(a).write_text(text)
    f = m.PROFILES_DIR / f"{a}.json"
    d = json.loads(f.read_text())
    d["capture"].update(format=fmt, keys=keys)
    d["presets"][GOAL]["files"] = [{"file": d["capture"]["file"], "format": fmt, "key": keys[0], "value": "2", "label": "x"}]
    f.write_text(json.dumps(d))


@test
def a_registry_is_looked_through_once():
    a, real, n = game(), m.discovery.reg_sections, []
    keys = [f"Software\\\\Made\\\\Up|{x}" for x in ("ShadowQuality", "TextureQuality", "Volume")]
    with_format(a, "reg", "WINE REGISTRY Version 2\n\n[Software\\\\Made\\\\Up] 1700000000\n\"ShadowQuality\"=dword:00000002\n\"TextureQuality\"=dword:00000003\n\"Volume\"=dword:00000007\n", keys)
    assert m.discovery.get_reg(file_of(a).read_text(), keys[0]) is not None, "the made-up registry is one"
    m._load_profile(a)  # (it reads it too, once, and that's as ever)
    m.discovery.reg_sections = lambda text: (n.append(1), real(text))[1]
    try:
        w = m._whole_now(a, GOAL)
    finally:
        m.discovery.reg_sections = real
    eq([w["why"], len(w["marks"]), len(n)], [None, 2, 1])


@test
def a_file_that_cant_be_read_says_so():
    a = game()
    run(play(plugin(), a, end=False))
    file_of(a).chmod(0)
    try:
        if os.access(file_of(a), os.R_OK):
            return  # (as root everything can be)
        eq(m._whole_now(a, GOAL)["why"], "unread")
    finally:
        file_of(a).chmod(0o644)
    file_of(a).write_text(INI + "; " + "x" * m.discovery.MAX_SIZE)
    eq(m._whole_now(a, GOAL)["why"], "unread", "too big")
    file_of(a).unlink()
    eq(m._whole_now(a, GOAL)["why"], "unread")


@test
def unreals_second_place_goes_with_its_group():
    a, k = game(), ("/Script/X.Y/sg.ShadowQuality", "/Script/X.Y/CustomScalabilityGroupSettings[1]")
    e = [{"file": "f", "key": x, "label": "Shadows"} for x in k]
    eq(m._said_twice({GOAL: {"files": e}, "calidad": {"files": e}}), {k[0]: [k[1]]})
    for bad in ([e[0], {**e[1], "label": ""}], [{**x, "label": None} for x in e], [*e, {**e[0], "key": k[0] + "2"}], [e[0], {**e[1], "file": "g"}]):
        eq(m._said_twice({GOAL: {"files": bad}}), {})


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


async def trial_of_two(a):
    """A controlled trial of two power limits, whole, through the backend: prepared, played, the second limit asked of a made-up Steam and answered, and
    judged. → the trial as the panel is told it."""
    p, sent, answered = plugin(), [], set()
    lo, hi = m.device.detect()["tdp_range"]
    con = {"game": 15, "on": False}
    fps = m._game_fps(a, GOAL)
    m._set_last(a, steam={"fps": fps, "watts": 15}, fps_cap=fps)
    m._som_get = lambda prop="TdpLimit": {"TdpLimit": con["game"] if con["on"] else hi, "TdpLimitMin": lo, "TdpLimitMax": hi}.get(prop)
    m._apu_watts = lambda: 11.0 if con["game"] == 15 else 9.5
    m._panel_active = lambda: False
    gone = [0]
    m._played = lambda ses: gone[0]  # what it's been played is what's said here, however long this machine takes
    p._power_backend = lambda: "steamos-manager"

    def emit(kind, appid, data):
        if kind == "steam_trial" and not data.get("drop"):
            sent.append(data)
            if con["on"] and p._tr().check(appid, data):
                con["game"] = data["watts"]
    p._emit_threadsafe = emit
    for n in (1, 2):
        got = await p.trial_prepare(a)
        assert got["ok"], got
        p._starts = {a: LAUNCH[a] + n}
        await p._on_start(a)
        con["on"], p._running_now, ses, gone[0] = True, {a}, p._sessions[a], 0
        for i in range(18 * 6):  # every 10 s of play
            gone[0] += 10
            for k in ("m0", "boot0", "t0"):
                ses[k] -= 10
            p._sample_power({a})
            if i % 6 == 5:
                await p.add_fps(a, 40.0, 35.0, 8, "gamescope")
            await asyncio.to_thread(p._trial_tick, {a})
            if sent and sent[-1]["req"] not in answered:
                d = sent[-1]
                answered.add(d["req"])
                assert await p.steam_trial_written(a, json.dumps({"tid": d["tid"], "req": d["req"], "watts": d["watts"], "before": {"on": 1, "tdp": 15}}))
        con["on"], p._running_now = False, set()
        await p._on_exit(a)
    return (await p.trial_get(a))["trial"]


@test
def a_controlled_trial_from_end_to_end():
    """Both sessions have their identity and neither has a whole print; and the trial is judged as with the new part taken out."""
    kept = {k: getattr(m, k) for k in ("_som_get", "_apu_watts", "_panel_active", "_played")}

    def one(on):
        a = game()
        if not on:
            m._open_session, m._whole_now = (lambda *x: None), (lambda *x: None)
        m.time.strftime = lambda f, *x: f"2026-01-03 10:{len(rows(a)):02d}" if f == "%Y-%m-%d %H:%M" and not x else _strftime(f, *x)
        try:
            t = run(trial_of_two(a))
        finally:
            m.time.strftime = _strftime
            m._open_session, m._whole_now = _real["_open_session"], _real["_whole_now"]
            for k, v in kept.items():
                setattr(m, k, v)
        return a, t, rows(a)
    (a, t, new), (b, u, old) = one(True), one(False)
    eq([[r["trial"]["n"], r["trial"]["ok"]] for r in new], [[1, True], [2, True]], "the two of them, and both valid")
    eq([t["result"]["comparable"], u["result"]["comparable"]], [True, True])
    eq([[r["id"]["doubt"], r["id"]["part"], m.identity.whole(r)] for r in new], [[None, 1, True]] * 2)
    eq(len({r["id"]["sid"] for r in new}), 2)
    assert not any("whole" in r[k] for r in new for k in ("ctx0", "ctx1")), "its context starts at its window, and the print wasn't read then"
    assert not any("id" in r for r in old)
    eq([str(x) in json.loads(m.EVIDENCE.read_text()) for x in (a, b)], [False, False], "a trial's are compared between them, and are no other's proof")

    def same(x, app, tid):
        x = {k: v for k, v in x.items() if k not in ("created", "expires")}
        return json.loads(json.dumps(x, default=str).replace(tid, "TRIAL").replace(str(app), "1000000"))
    eq([same(m.identity.bare(r), a, t["id"]) for r in new], [same(r, b, u["id"]) for r in old])
    eq(same(t, a, t["id"]), same(u, b, u["id"]))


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
