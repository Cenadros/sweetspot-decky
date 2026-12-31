"""What a session was played with is noted at the first look past its menus (main.py, _sample_power). When it can't be, with two games open or a look that fails, what's
read of its FPS meanwhile isn't known to be of what's noted later. Through the backend's own steps, with a clock of the test's; made-up games, no processes, no network.
Usage: python3 tests/test_late_context.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from test_session_ids import GOAL, INI, R, S, eq, file_of, m, plugin, rows, run  # noqa: E402

TESTS = []
LOW = INI.replace("ShadowQuality=2", "ShadowQuality=0")  # what it was played with at first; INI is the goal's
m._power_now = lambda appid, backend: {"source": "steam", "limit": 15, "pending": False}
m._fps_limit_now = lambda a: {"value": m._game_fps(a, GOAL), "source": "confirmed"}


def test(fn):
    TESTS.append(fn)
    return fn


async def session(p, a, looks, end=60 * 45, off=0, slept=0):
    """a, played till `end`, looked at every 5 s and with a reading every 35 s from the first minute. looks(at): (the games open, its FPS), or what happens at that second.
    off: how far the looks are from whole ones: a reading may come between two of them. slept: for how long, by its readings. A look with no FPS reads none."""
    p._starts = {a: B.LAUNCH[a]}
    await p._on_start(a)
    ses = p._sessions[a]
    m0, boot0 = ses["m0"], ses["boot0"]
    for at in range(off, end + 1, 5):
        ses["m0"], ses["boot0"] = m0 - at, boot0 - at
        others, fps = looks(at)
        if fps is not None and at >= 60 and at % 35 == (33 if off else 5):
            ses["fps"].append([fps, fps - 3, 8, at - (2 if off else 0), "gamescope", slept])
        p._sample_power({a} | others)
    await p._on_exit(a)
    return rows(a)[-1]


def proves(r):
    return [r["perf"]["state"], m.evidence.same_config(r) is not None, r["ev"]["graphics"]["ok"]]


@test
def changed_with_another_game_open():
    """Played with low shadows as another game's still open; then the shadows go up, the other one's closed, and the game drops to 45 FPS: it isn't the high ones that held 60."""
    a, other, p = B.game(), B.game(), plugin()
    goal = m._game_fps(a, GOAL)
    file_of(a).write_text(LOW)

    def looks(at):
        if at == 2500:
            file_of(a).write_text(INI)
        return ({other} if at < 2520 else set()), goal if at < 2500 else goal * .75
    r = run(session(p, a, looks))
    eq(proves(r), ["unknown", False, False], r["perf"])


@test
def the_same_all_along_and_nobody_knows():
    """Nothing's changed, but nobody could tell: an observation, that keeps its figures and its target."""
    a, other, p = B.game(), B.game(), plugin()
    goal = m._game_fps(a, GOAL)
    r = run(session(p, a, lambda at: ({other} if at < 600 else set(), goal)))
    eq(proves(r), ["unknown", False, False])
    eq([r["perf"]["reasons"], r["fps"], r["target"]], [["changed:unknown"], goal, goal])


@test
def one_look_that_fails():
    """Tried again at the next one. With no reading in between it's noted then, as ever; with one, that reading isn't known to be of it."""
    real = m.Plugin._played_ctx
    for fails, want in (((240,), ["met", True, True]), ((240, 245), ["unknown", False, False]), ((300,), ["met", True, True])):
        a, p, at = B.game(), plugin(), [0]
        goal = m._game_fps(a, GOAL)

        def looks(now):
            at[0] = now
            return set(), goal

        def once(self, appid):
            if at[0] in fails:  # noqa: B023
                raise OSError("made up")
            return real(self, appid)
        m.Plugin._played_ctx = once
        try:
            eq(proves(run(session(p, a, looks))), want, fails)
        finally:
            m.Plugin._played_ctx = real


@test
def only_readings_that_count():
    """With another game open past its menus, what's read then and the verdict leaves out anyway (it had just woken up, or it's no figure) takes nothing from the session. One that counts does."""
    def reads(p, a, rows_):
        for x in rows_:
            p._sessions[a]["fps"].append(x)
    for name, odd, want in (("just awake", [[60, 57, 8, 250, "gamescope", 300], [60, 57, 8, 285, "gamescope", 300]], ["met", True, True]),
                            ("no figure", [[float("nan"), 57, 8, 250, "gamescope", 0], [0, 0, 8, 285, "gamescope", 0]], ["met", True, True]),
                            ("awake for a while", [[60, 57, 8, 250, "gamescope", 300], [60, 57, 8, 311, "gamescope", 300]], ["unknown", False, False])):
        a, other, p = B.game(), B.game(), plugin()
        goal = m._game_fps(a, GOAL)
        slept = 300 if odd[0][5] else 0

        def looks(at):
            if at == 315:
                reads(p, a, odd)  # noqa: B023
            return ({other} if at < 325 else set()), None if at < 330 else goal  # noqa: B023
        eq(proves(run(session(p, a, looks, slept=slept))), want, name)


@test
def the_other_ones_readings():
    """The other game's on screen and it's its FPS that are read, through the backend's own door: each reading is of its game's session, and this one's stays clean."""
    a, other, p = B.game(), B.game(), plugin()
    goal = m._game_fps(a, GOAL)

    async def both():
        p._starts = {other: B.LAUNCH[other]}
        await p._on_start(other)
        for k in ("m0", "boot0"):
            p._sessions[other][k] -= 1000

        def looks(at):
            if at < 605 and at % 35 == 5:
                B.asyncio.get_running_loop().create_task(p.add_fps(other, 30, 25, 8, "gamescope"))
            return ({other} if at < 605 else set()), None if at < 610 else goal
        r = await session(p, a, looks)
        await B.asyncio.sleep(0)
        return r
    r = run(both())
    eq([proves(r), r["fps"], len(p._sessions[other]["fps"]) > 5, m._read_unseen(p._sessions[other])], [["met", True, True], goal, True, True])


@test
def closed_and_opened_again():
    """The one that nobody could tell, and the next one, on its own: nothing of the first is the second's, nor of the plugin's before it was loaded again."""
    for again in (False, True):
        a, other, p = B.game(), B.game(), plugin()
        goal = m._game_fps(a, GOAL)
        first = run(session(p, a, lambda at: ({other} if at < 600 else set(), goal)))  # noqa: B023
        eq([proves(first), a in p._sessions], [["unknown", False, False], False])
        B.LAUNCH[a] += 1
        q = plugin() if again else p
        second = run(session(q, a, lambda at: (set(), goal)))  # noqa: B023
        eq([proves(second), len(rows(a)), any("unseen" in r for r in rows(a))], [["met", True, True], 2, False], again)


@test
def read_between_two_looks():
    """The usual one: its menus are over at 240 s, it's read at 241 and looked at at 243. Nothing was missed."""
    a, p = B.game(), plugin()
    goal = m._game_fps(a, GOAL)
    r = run(session(p, a, lambda at: (set(), goal), off=3))
    eq([proves(r), r["perf"]["left_out"]], [["met", True, True], {"warmup": 5}])


@test
def another_game_that_doesnt_matter():
    """Closed before this one's menus are over, or with nothing read meanwhile, or opened once it's been noted: the session proves what it always has."""
    for name, there in (("in its menus", lambda at: at < 235), ("nothing read", lambda at: at < 245), ("later", lambda at: 1000 <= at < 1200)):
        a, other, p = B.game(), B.game(), plugin()
        goal = m._game_fps(a, GOAL)
        eq(proves(run(session(p, a, lambda at: ({other} if there(at) else set(), goal)))), ["met", True, True], name)  # noqa: B023


@test
def the_other_one_is_judged_by_its_own():
    """The one opened later, that's left alone before its own menus are over, is noted as ever."""
    a, first, p = B.game(), B.game(), plugin()
    goal = m._game_fps(a, GOAL)

    async def both():
        p._starts = {first: B.LAUNCH[first]}
        await p._on_start(first)
        for k in ("m0", "boot0"):
            p._sessions[first][k] -= 1000
        p._sample_power({first})
        return await session(p, a, lambda at: ({first} if at < 200 else set(), goal))
    r = run(both())
    eq([proves(r), "unseen" in p._sessions[first], "ctx0" in p._sessions[first]], [["met", True, True], False, True])


if __name__ == "__main__":
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, e)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))
