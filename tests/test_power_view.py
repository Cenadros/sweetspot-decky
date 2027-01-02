"""What Measure says of the power limits played (powersearch.told, plan block 07), from the sessions the backend keeps to what the panel is given: played,
closed and read through the plugin's own steps. Only told: nothing's written, asked of Steam nor proposed. Made-up games in a folder of the run's own.
tests/frontend/measure.test.ts tells the same answers (fixtures/power_limits.json; SWEETSPOT_FIXTURES=1 makes it again when they change on purpose).
Usage: python3 tests/test_power_view.py"""
import asyncio
import contextlib
import json
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402

POWER = B.m._power_now  # (watch_bench goes by one of its own: here it's the plugin's)
from watch_bench import GOAL, S, game, m, play, settings  # noqa: E402

TESTS, SEEN = [], {}
FIXTURE = Path(__file__).resolve().parent / "frontend" / "fixtures" / "power_limits.json"
eq = B.eq


def test(f):
    TESTS.append(f)
    return f


def manager(**says):
    """SteamOS Manager, made up: it only answers what it's asked"""
    m._som_get = lambda prop="TdpLimit": {"TdpLimit": 17, "TdpLimitMin": 8, "TdpLimitMax": 30, **says}.get(prop)


def limit(a, w, **more):
    m._set_last(a, steam={"fps": m._game_fps(a, GOAL), "watts": w}, **more)


def plays(a, *what):
    """Sessions one after another: (its limit, whether it held)"""
    for w, ok in what:
        limit(a, w)
        play(a, 1.02 if ok else 0.8, watts=w - 0.1)


def kept() -> dict:
    """Every file and folder there is, as it is"""
    return {str(f): (f.lstat().st_mtime_ns, f.lstat().st_ino, f.read_bytes() if f.is_file() else None) for f in B.OWN.rglob("*")}


WROTE, WATCHED = [], threading.local()
WRITES = {"os.rename", "os.remove", "os.mkdir", "os.rmdir", "os.link", "os.symlink", "os.truncate", "os.chmod", "os.utime", "shutil.move", "shutil.copyfile"}


def _seen(event, args):
    """Whatever's written, also a file that's gone by the time it's looked for"""
    if getattr(WATCHED, "on", False) and (event in WRITES or event == "open" and isinstance(args[2], int) and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)):
        WROTE.append((event, str(args[0])))


sys.addaudithook(_seen)


@contextlib.contextmanager
def nothing_written():
    """In whichever thread it's looked at, nor in any other"""
    was, to_thread = kept(), asyncio.to_thread
    WROTE.clear()

    async def watched(f, *x, **k):
        def go():
            WATCHED.on = True
            try:
                return f(*x, **k)
            finally:
                WATCHED.on = False
        return await to_thread(go)
    asyncio.to_thread, WATCHED.on = watched, True
    try:
        yield
    finally:
        asyncio.to_thread, WATCHED.on = to_thread, False
    now = kept()
    eq([WROTE, sorted(k for k in {*was, *now} if was.get(k) != now.get(k))], [[], []], "looking writes nothing")


def shown(a, name=None, fps=None) -> dict:
    """What the panel is given for the game, as it asks for it. Nothing is written by looking, nor taken to anybody"""
    p, out = B.plugin(), []
    B.run(p.get_game(a, True))  # (as the panel does before it shows anything)
    emit = m.decky.emit

    async def emits(*x):
        out.append(x)
    m.decky.emit = emits
    try:
        whose, fps = m._whose(a), fps or m._game_fps(a, GOAL)
        with nothing_written():
            r = B.run(p.look(a, whose, "energy_evidence", [GOAL, fps]))
    finally:
        m.decky.emit = emit
    eq([r["done"], out], [True, []])
    x = json.loads(json.dumps(r["out"]["limits"]))
    eq(set(x), {"state", "lowest_measured", "lowest_stable", "highest_failed", "tried", "floor", "control"}, "and nothing of what to do")
    if name:
        SEEN[name] = x
    return x


def short(x):
    return [x[k] for k in ("state", "lowest_measured", "lowest_stable", "highest_failed", "control")]


def cold(kind: str) -> int:
    """A game that nobody has looked at since the plugin was installed"""
    a = B.game(adapter_verified=False)
    if kind == "an old target":
        m._last_file(a).parent.mkdir(parents=True, exist_ok=True)
        m._last_file(a).write_text(json.dumps({"targets": {GOAL: 45}, "goal_key": GOAL}))
    if kind == "a shortcut":
        (m.PROFILES_DIR / f"{a}.json").unlink()
        a = m.STEAM_SHORTCUT_MIN + a
        exe = m.HOME / f"Games/{a}/run.exe"
        exe.parent.mkdir(parents=True)
        exe.write_text("x")
        real = m._who
        m._who = lambda g: {"program": str(exe), "real": str(exe), "picks": "", "unsure": ""} if g == a else real(g)
    return a


@test
def looked_at_before_anything_else():
    """Without get_game before, that notes a game's original values and where its folders are: this doesn't, and get_game does as ever, before, meanwhile and after"""
    for kind in ("a game", "an old target", "a shortcut"):
        a, p = cold(kind), B.plugin()
        base = m.DISCOVERED_DIR / f"{a}.baseline.json"
        settles = p._settle_first
        if kind == "a shortcut":  # (which game it opens is seen to before any call about it, not by this one: here, only the read)
            async def not_yet(_):
                pass
            p._settle_first = not_yet
        with nothing_written():
            x = B.run(p.energy_evidence(a, GOAL, 45))
            y = B.run(p.energy_evidence(a))
        eq([(x["limits"] or {}).get("lowest_measured"), y["limits"], base.exists(), m._ONLY_LOOKING.get()], [None, None, False, False], kind)
        if kind == "a shortcut":
            p._settle_first = settles
            eq(str(a) in m._installs_known(), False)
            B.run(p.get_sessions(a, GOAL, 45))  # (any other does the same)
            assert m._installs_known()[str(a)]["real"].endswith("run.exe"), "and whose it is goes on being noted"
            with nothing_written():
                eq(B.run(p.energy_evidence(a, GOAL, 45)), x)
        else:
            with nothing_written():
                r = B.run(p.look(a, m._whose(a), "energy_evidence", [GOAL, 45]))
            eq([r["done"], r["out"]], [True, x], "as the panel asks for it")
            B.run(p.get_game(a, True))
            eq([base.exists(), str(a) in m._installs_known()], [True, True], "the panel notes it all the same")
            eq(B.run(p.energy_evidence(a, GOAL, 45)), x, "and it's told the same")
        if kind == "an old target":
            eq([bool((m._get_last(a) or {}).get("targets")), m._game_fps(a, GOAL)], [False, 45])


@test
def whats_done_meanwhile_is_noted():
    """While it looks, in its own thread, another one does as ever; and if it goes wrong, nothing's left on"""
    a, b, p = cold("a game"), cold("a game"), B.plugin()
    real, inside, go = m._limits_told, threading.Event(), threading.Event()

    def slow(*x):
        inside.set()
        assert go.wait(20)
        return real(*x)
    m._limits_told = slow

    async def both():
        t = asyncio.ensure_future(p.energy_evidence(a, GOAL, 45))
        try:
            assert await asyncio.to_thread(inside.wait, 20)
            await p.get_game(b, True)
        finally:
            go.set()
        return await t
    try:
        eq(B.run(both())["limits"]["state"], "nothing")
        eq([(m.DISCOVERED_DIR / f"{x}.baseline.json").exists() for x in (a, b)], [False, True])
        eq([str(x) in m._installs_known() for x in (a, b)], [False, True])
        # looked at in the very same thread: what comes after isn't looking any more
        c, to_thread = cold("a game"), asyncio.to_thread

        async def here(f, *x):
            return f(*x)
        asyncio.to_thread, m._sessions_all, every = here, lambda: 1 / 0, m._sessions_all
        try:
            async def after():
                with contextlib.suppress(ZeroDivisionError):
                    await p.energy_evidence(c, GOAL, 45)
                eq(m._ONLY_LOOKING.get(), False)
            B.run(after())
        finally:
            asyncio.to_thread, m._sessions_all = to_thread, every
    finally:
        m._limits_told = real


@test
def a_damaged_note_stays_where_it_is():
    a, was, wait = cold("a game"), m.INSTALLS.read_text() if m.INSTALLS.exists() else None, m.BAD_S
    m.INSTALLS.parent.mkdir(parents=True, exist_ok=True)
    m.INSTALLS.write_text("{not whole")
    m.BAD_S = 0
    try:
        with nothing_written():
            B.run(B.plugin().energy_evidence(a, GOAL, 45))
            token = m._ONLY_LOOKING.set(True)
            try:
                m._set_aside_discovery(a, "options")
            finally:
                m._ONLY_LOOKING.reset(token)
    finally:
        m.BAD_S = wait
        m.INSTALLS.unlink() if was is None else m.INSTALLS.write_text(was)


@test
def fifteen_isnt_enough_and_seventeen_is():
    a = game()
    plays(a, (15, False), (15, False), (17, True), (17, True))
    x = shown(a, "stable")
    eq(short(x), ["stable", 17, 17, 15, None])
    eq(x["tried"], [{"limit": 15, "state": "fails", "met": 0, "missed": 2}, {"limit": 17, "state": "holds", "met": 2, "missed": 0}])
    limit(a, 15)
    eq(short(shown(a)), short(x), "whichever is there now")
    # the same sessions say nothing of another target
    eq(short(shown(a, fps=m._game_fps(a, GOAL) - 10)), ["nothing", None, None, None, None])


@contextlib.contextmanager
def console(name):
    """On another made-up console, and back"""
    was = os.environ["SWEETSPOT_SYSROOT"]
    try:
        os.environ["SWEETSPOT_SYSROOT"] = str(B.t.ROOTS[name])
        m.device.clear_cache()
        yield
    finally:
        os.environ["SWEETSPOT_SYSROOT"] = was
        m.device.clear_cache()


@test
def with_smaller_steps_fifteen_isnt_right_under_seventeen():
    """The very same sessions: "stable" is of the steps there are as it's looked at, and isn't kept from the last look"""
    a, span = game(), m._span
    plays(a, (15, False), (15, False), (17, True), (17, True))
    was = shown(a)
    eq(short(was), ["stable", 17, 17, 15, None])
    try:
        m._span = lambda: (8, 15)
        x = shown(a, "smaller_step")
        eq(short(x), ["measured", 17, None, 15, None], "nobody has played 16")
        eq(x["tried"], was["tried"], "and what was played is told as it was")
        m._span = span
        eq(shown(a), was, "as before")
        m._span = lambda: (8, 15)
        plays(a, (16, False), (16, False))
        eq(short(shown(a)), ["stable", 17, 17, 16, None], "16 is right under it")
    finally:
        m._span = span


@test
def a_console_nobody_knows_goes_by_the_most_it_says_it_takes():
    """1 W at a time up to 15, 2 over that, and with no range nothing's proven stable. What learning goes by there stays as it was"""
    far, near = [], []
    try:
        with console("unknown"):
            for ways, under in ((far, 11), (near, 12)):
                ways.append(game())
                plays(ways[0], (under, False), (under, False), (13, True), (13, True))
            for top, says in ((14, "measured"), (15, "measured"), (16, "stable"), (15, "measured")):
                manager(TdpLimitMin=3, TdpLimitMax=top)
                m._SYS_RANGE["at"] = -1e9  # (looked at once a minute)
                eq(short(shown(far[0])), [says, 13, 13 if says == "stable" else None, 11, None], f"up to {top}, 11 and 13")
                eq(short(shown(near[0])), ["stable", 13, 13, 12, None], f"up to {top}, 12 and 13")
                eq(m._tdp_step(), 2)
            for gone in ({"TdpLimitMin": None, "TdpLimitMax": None}, {"TdpLimitMax": None}, {"TdpLimitMin": None}):
                manager(**gone)
                m._SYS_RANGE["at"] = -1e9
                for a, under in ((far[0], 11), (near[0], 12)):
                    x = shown(a)
                    eq([*short(x), x["floor"]], ["measured", 13, None, under, None, False], f"{gone}")
            # looked at once: the range and the step are of the same reading
            looks, span = [], m._span

            def moves():
                if sys._getframe(1).f_code.co_name != "_limits_told":
                    return span()
                looks.append(1)
                return (3, 15) if len(looks) == 1 else (3, 30)
            m._span = moves
            try:
                eq([short(shown(far[0])), len(looks)], [["measured", 13, None, 11, None], 1])
            finally:
                m._span = span
    finally:
        manager()
        m._SYS_RANGE["at"] = -1e9


@test
def the_step_is_the_consoles_own():
    a = game()
    plays(a, (11, False), (11, False), (13, True), (13, True))
    eq(short(shown(a)), ["stable", 13, 13, 11, None], "2 W at a time")
    with console("steam_deck_lcd"):
        eq(short(shown(a)), ["nothing", None, None, None, None], "played on another console")
        for under, says in ((11, ["measured", 13, None, 11, None]), (12, ["stable", 13, 13, 12, None])):  # 1 W at a time
            b = game()
            plays(b, (under, False), (under, False), (13, True), (13, True))
            eq(short(shown(b)), says, f"{under}")
    eq(short(shown(a)), ["stable", 13, 13, 11, None], "and back")


@test
def nothing_fell_short_below():
    a = game()
    plays(a, (17, True), (17, True))
    eq(short(shown(a, "measured")), ["measured", 17, None, None, None])
    plays(a, (15, False))
    eq(short(shown(a, "once")), ["measured", 17, None, None, None], "once proves nothing")


@test
def there_is_no_evidence():
    eq(short(shown(game(), "nothing")), ["nothing", None, None, None, None])
    a = game()
    plays(a, (17, True))
    eq(short(shown(a, "unconfirmed")), ["unconfirmed", None, None, None, None])
    a = game()
    plays(a, (15, False), (15, False))
    eq(short(shown(a, "short")), ["short", None, None, 15, None])


@test
def the_sessions_dont_agree():
    """What's known is the search's (unchanged): how it's told is tests/frontend/measure.test.ts's"""
    a = game()
    plays(a, (15, True), (17, False))
    eq(short(shown(a, "contradiction")), ["contradiction", None, None, None, None])
    a = game()
    plays(a, (13, True), (13, True), (15, False), (15, False), (17, True), (17, True))
    eq(short(shown(a, "held_under")), ["measured", 17, None, 15, None], "13 held too: 17 isn't proven the least")
    for name, now, sessions in (("doubt_under", "short", ((15, True), (15, True), (15, False), (17, False), (17, False))),
                                ("doubt_over", "short", ((15, False), (15, False), (17, True), (17, False), (17, True), (17, False), (17, True)))):
        a = game()
        plays(a, *sessions)
        x = shown(a, name)
        eq([x["state"], x["lowest_measured"], x["lowest_stable"]], [now, None, None], name)


@test
def the_context_changes_and_comes_back():
    a = game()
    plays(a, (15, False), (15, False), (17, True), (17, True))
    was, none = shown(a), ["nothing", None, None, None, None]
    real = m._screen_now, m._plugged_now
    for k, there in (("_screen_now", lambda: "external"), ("_plugged_now", lambda b=None: True)):
        setattr(m, k, there)
        eq(short(shown(a)), none, k)
        m._screen_now, m._plugged_now = real
    f = settings(a)
    text = f.read_text()
    f.write_text(text.replace("ShadowQuality=3", "ShadowQuality=1"))
    eq(short(shown(a, "changed")), none, "other graphics")
    f.write_text(text)
    acf = m.STEAM / f"steamapps/appmanifest_{a}.acf"
    old = acf.read_text()
    acf.write_text(old.replace('"buildid" "1"', '"buildid" "2"'))
    eq(short(shown(a)), none, "another version")
    acf.write_text(old)
    last = m._get_last(a)["steam"]
    m._set_last(a, steam={**last, "fps": 40})
    eq(short(shown(a)), none, "another FPS limit")
    m._set_last(a, steam=last)
    eq(shown(a), was, "and all of it back as it was")
    f.unlink()
    eq(shown(a, "unknown")["state"], "context_unknown", "its graphics can't be read")


@test
def in_other_hands():
    a = game()
    plays(a, (15, False), (15, False), (17, True), (17, True))
    # the player's own, in the game's Steam profile, where SweetSpot only had the FPS limit: what's known is told all the same
    m._set_last(a, steam={"fps": m._game_fps(a, GOAL)})
    eq(short(shown(a))[4], None)
    B.run(B.plugin().steam_written(a, {"player": True, "watts": 13}))
    eq([m._get_last(a).get("player_watts"), (m._get_last(a).get("steam_player") or {}).get("watts")], [13, None])
    eq(short(shown(a, "manual")), ["stable", 17, 17, 15, "manual"])
    # and moved on Steam's slider, where SweetSpot had one: it's known, and it counts once it's played
    m._set_last(a, player_watts=None)
    r = B.run(B.plugin().apply_graphics(a, GOAL))
    assert r["ok"], r
    m.NATIVE_TDP.write_text(json.dumps({str(a): 17}))
    limit(a, 17)
    B.run(B.plugin().steam_written(a, {"player": True, "watts": 13}))
    eq([m._get_last(a)["steam"]["watts"], m._get_last(a)["steam_player"]["watts"]], [13, True])
    eq(short(shown(a)), ["stable", 17, 17, 15, "manual"])
    limit(a, 17, steam_player={}, steam_pending={"watts": 15})
    eq(short(shown(a)), ["stable", 17, 17, 15, "limit_pending"])
    m._set_last(a, steam_pending={"fps": 50})
    eq(shown(a, "fps_pending")["state"], "fps_pending")
    m._set_last(a, steam_pending={})
    real_fg, m._fg_now = m._fg_now, lambda *_: "on"
    try:
        eq([shown(a, "generated")[k] for k in ("state", "tried", "lowest_stable")], ["generated", [], None])
    finally:
        m._fg_now = real_fg
    # Power Control's: those sessions weren't played with it
    real = m._panel_active, m._power_now
    m._panel_active = lambda: True
    try:
        eq(short(shown(a, "external")), ["nothing", None, None, None, "auto_unknown"])
        for auto, says in ((True, "auto_tdp"), (False, "external")):
            m._power_now = lambda *_, auto=auto: {"source": "panel", "limit": 17, "auto": auto, "pending": False}
            eq(short(shown(a, says)), ["nothing", None, None, None, says])
        # and played with it, held still, they're told, and still in its hands
        for w, ok in ((15, False), (15, False), (17, True), (17, True)):
            m._power_now = lambda *_, w=w: {"source": "panel", "limit": w, "auto": False, "pending": False}
            play(a, 1.02 if ok else 0.8, watts=w - 0.1)
        eq(short(shown(a, "external_known")), ["stable", 17, 17, 15, "external"])
        m._power_now = lambda *_: {"source": "panel", "limit": None, "auto": None, "pending": False}
        eq(short(shown(a)), ["stable", 17, 17, 15, "auto_unknown"], "with the game closed its limit isn't known, and it's no other context")
    finally:
        m._panel_active, m._power_now = real
    eq(short(shown(a)), ["stable", 17, 17, 15, None])


@test
def it_goes_wrong_and_the_rest_is_shown():
    a = game()
    plays(a, (17, True))
    real = m.powersearch.told

    def broken(*_):
        raise ValueError("made up")
    m.powersearch.told = broken
    try:
        r = B.run(B.plugin().energy_evidence(a, GOAL, m._game_fps(a, GOAL)))
    finally:
        m.powersearch.told = real
    eq([r["limits"], len(r["sessions"])], [None, 1])
    d = json.loads(m.SESSIONS.read_text())
    d[str(a)] = [7, {"ctx0": 3, "min": "x"}, *d[str(a)]]
    m.SESSIONS.write_text(json.dumps(d))
    eq(shown(a)["state"], "unconfirmed", "a damaged session doesn't take the rest with it")
    eq(B.run(B.plugin().energy_evidence(a))["limits"], None, "without a priority and a target, there's nothing to say")


@test
def looking_never_makes_the_consoles_mark():
    a = game()
    real = m._install_mark

    def makes():
        raise AssertionError("made")
    m._install_mark = makes
    m.INSTALL_MARK.unlink(missing_ok=True)
    try:
        shown(a)
    finally:
        m._install_mark = real
    assert not m.INSTALL_MARK.exists()


@test
def the_panel_is_tested_with_these_answers():
    if os.environ.get("SWEETSPOT_FIXTURES"):
        FIXTURE.write_text(json.dumps(SEEN, indent=1, sort_keys=True) + "\n")
    eq(SEEN, json.loads(FIXTURE.read_text()), "what Measure is given changed: make the fixture again")


def main():
    manager()
    m._power_now = POWER
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__)
        except Exception as e:  # noqa: BLE001
            import traceback
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, e)
            traceback.print_exc()
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
