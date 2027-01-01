"""An FPS limit that the player moves in Steam, in a profile SweetSpot doesn't keep (the game's own, or everybody's). Nothing is saved of it, but the session is played at two
limits: it's evidence for none, and the in-game warning goes by what there is. Whole sessions through the backend's own steps, with a clock of the test's; made-up games, no
processes, no network, no Steam. Usage: python3 tests/test_player_limit.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from test_session_ids import GOAL, eq, m, plugin, rows, run  # noqa: E402

TESTS = []
T = 60
m._power_now = lambda appid, backend: {"source": "steam", "limit": 15, "pending": False}


def test(fn):
    TESTS.append(fn)
    return fn


def session(events, fps, steam=None, **last):
    """45 minutes of a made-up game, with a reading every 35 s. events: {second: what the panel tells of Steam's sliders then}; fps(second). steam: what SweetSpot keeps of
    its profile. → (its record, when it warned of its FPS, what's kept of the game before and after)"""
    return run(_session(B.game(), events, fps, {"steam": steam or {}, **last}))


async def _session(a, events, fps, last, p=None):
    p, warned = p or plugin(), []
    await p.set_fps_target(a, T)
    m._set_last(a, **last)
    p._starts = {a: B.LAUNCH[a]}
    await p._on_start(a)
    ses, before = p._sessions[a], json.dumps(m._get_last(a), sort_keys=True)
    ses["target"] = T
    m0, boot0 = ses["m0"], ses["boot0"]
    for at in range(0, 45 * 60 + 1, 5):
        ses["m0"], ses["boot0"] = m0 - at, boot0 - at
        for d in events.get(at, ()):
            eq(await p.steam_written(a, json.dumps({"player": True, **d})), True)
        if at >= 60 and at % 35 == 5:
            await p.add_fps(a, fps(at), fps(at) - 2, 8, "gamescope")
            warned += [at for w in await p.live_check(a, fps(at)) if w["kind"] == "fps"]
        p._sample_power({a})
    after = json.dumps(m._get_last(a), sort_keys=True)
    await p._on_exit(a)
    return rows(a)[-1], warned, (before, after)


def says(r):
    return [r.get("varied"), bool(r.get("mixed")), r["target"], r["perf"]["state"], r["ev"]["graphics"]["ok"]]


ALONE, NEITHER = [None, False, T, "met", True], [["fps_limit"], True, None, "unknown", False]


def limit(*values, own=True):
    return [{"fps": v, "own": own} for v in values]


@test
def moved_while_playing():
    for own in (True, False):
        for name, events, fps in (
                ("60 → 40", {1500: limit(40, own=own)}, lambda at: 60 if at < 1500 else 40),
                ("60 → 40 → 60", {1500: limit(40, own=own), 1900: limit(60, own=own)}, lambda at: 40 if 1500 <= at < 1900 else 60),
                ("60 → 40 → 60, between two readings", {1500: limit(40, 60, own=own)}, lambda at: 60),
                # SweetSpot took it for one with no limit: it didn't know of any
                ("60 → none", {1500: limit(0, own=own)}, lambda at: 60)):
            r, warned, (before, after) = session(events, fps)
            eq(says(r), NEITHER, f"{name}, own {own}")
            eq(warned, [], f"{name}, own {own}: at the limit there is, it isn't running badly")
            eq(after, before, f"{name}, own {own}: nothing is saved of a profile that isn't SweetSpot's")


@test
def nothing_moved():
    eq(says(session({}, lambda at: 60)[0]), ALONE)
    eq(session({1500: [{"watts": 12, "own": True}, {"watts": 9, "own": True}]}, lambda at: 60)[0]["varied"], ["steam_watts"], "the watts are another thing")
    eq(says(session({1500: [{"own": True}, {"fps": None, "own": True}]}, lambda at: 60)[0]), ALONE, "a limit that isn't said isn't another")


@test
def the_warning_goes_by_the_limit_there_is():
    low = lambda since: lambda at: 60 if at < since else 40  # noqa: E731
    first = lambda since: next(x for x in range(since, 9999) if x % 35 == 5)  # noqa: E731
    eq(session({}, low(1500))[1], [first(1500) + 35 * 3], "with no word of a limit, it runs under its target")
    eq(session({1500: limit(40)}, low(1500))[1], [], "limited to 40")
    eq(session({1500: limit(40), 2000: limit(40, 40)}, low(1500))[1], [], "said again")
    eq(session({1500: limit(40), 2000: limit(0)}, low(1500))[1], [first(2000) + 35 * 5], "and with the limit off it still doesn't go over 40: six readings from then on")
    eq(session({1500: limit(40), 2000: limit(60)}, low(1500))[1], [first(2000) + 35 * 5], "or up at its target")
    eq(session({1500: limit(40), 2000: [{"off": True, "own": False, "profile": True}]}, low(1500))[1], [first(2000) + 35 * 5],
       "what the profile had isn't in force once it's turned off")
    eq(session({1500: limit(60), 1600: limit(60), 1650: limit(60)}, low(1500))[1], [first(1500) + 35 * 5], "the same said again doesn't start it again")
    eq(session({1500: limit(60), 1600: limit(40, 60)}, low(1500))[1], [first(1600) + 35 * 5], "another and back, between two readings, does")


@test
def one_that_sweetspot_keeps():
    """As it was: it's known what there was, so the same number isn't another limit."""
    kept = {"steam": {"fps": 60}}
    eq(says(session({1500: limit(60, 60)}, lambda at: 60, **kept)[0]), ALONE)
    eq(says(session({1500: limit(40, 60)}, lambda at: 60, **kept)[0]), NEITHER)
    eq(says(session({1500: limit(60)}, lambda at: 60, fps_cap=60)[0]), ALONE, "saved by an older version")
    eq(says(session({1500: limit(0)}, lambda at: 60, steam={"watts": 15})[0])[0], ["fps_limit"], "it keeps its watts only: of its FPS nothing was known")


async def opened(p, *games):
    """Those games open, each with its session."""
    for a in games:
        p._starts = {**getattr(p, "_starts", {}), a: B.LAUNCH[a]}
        await p._on_start(a)
    return [p._sessions[a] for a in games]


@test
def steam_s_word_of_sweetspot_s_own_comes_after():
    """The player's 40 is what there is until Steam says that it has SweetSpot's: not while that's waiting, nor by an answer that isn't to what was asked last."""
    def after(*answers, wants=None):
        a, p = B.game(), plugin()

        async def go():
            ses, = await opened(p, a)
            await p.steam_written(a, json.dumps({"player": True, "own": True, "fps": 40}))
            caps = []
            for d in answers:
                if d == "asked":
                    m._set_last(a, steam_pending={"req": 5, **wants}, steam_req=5)
                elif d == "dropped":
                    m._set_last(a, steam_pending={})
                else:
                    await p.steam_written(a, json.dumps(d))
                await p.live_check(a, 60)
                caps.append(ses["cap"])
            return caps, ses["varied"]
        return run(go())
    sixty, none = {"fps": 60}, {"fps": 0}
    eq(after("asked", {"fps": 60, "req": 5}, wants=sixty), ([60, 60], ["fps_limit"]), "60, and it's there")
    eq(after("asked", {"fps": 0, "req": 5}, wants=none), ([40, None], ["fps_limit"]), "no limit: once it's there")
    eq(after("asked", {"fps": 60, "req": 4}, "dropped", wants=sixty)[0][-1], 40, "an older request's answer, and this one's taken back")
    eq(after("asked", {"fps": 60, "req": 5, "failed": True}, "dropped", wants=sixty)[0][-1], 40, "Steam refused it")
    eq(after("asked", {"watts": 15, "req": 5}, wants={"watts": 15})[0], [40, 40], "only its watts: of the FPS nothing's said")
    eq(after("asked", {"fps": 60, "req": 5}, {"off": True}, wants=sixty)[0][-1], None, "and nor does the player's come back once that's gone")
    eq(after("asked", {"fps": 60, "req": 5}, {"player": True, "own": True, "fps": 45}, wants=sixty)[0], [60, 60, 45], "the player's again, after it")


@test
def it_ends_with_its_session():
    """Opened again, the game has nothing of the last time's: neither when it's told while it's closed."""
    a, p = B.game(), plugin()

    async def go(events, fps):
        await _session(a, events, fps, {"steam": {}}, p)
        return rows(a)[-1]
    eq(says(run(go({1500: limit(40)}, lambda at: 60 if at < 1500 else 40))), NEITHER)
    eq(a in p._sessions, False)
    eq(run(p.steam_written(a, json.dumps({"player": True, "own": True, "fps": 40}))), True)
    eq(says(run(go({}, lambda at: 60))), ALONE, "the next one")
    ses, = run(opened(p, a))
    eq(("steam_fps" in ses, ses.get("varied"), run(p.live_check(a, 60)), ses["cap"]), (False, None, [], None))


@test
def another_game_s():
    """Told of another game, open or not: the one that is stays as it was."""
    for both in (True, False):
        a, other, p = B.game(), B.game(), plugin()

        async def go():
            ses = (await opened(p, *((a, other) if both else (a,))))  # noqa: B023
            for d in ({"fps": 40, "own": True}, {"fps": 45, "own": False}, {"off": True, "own": False, "profile": True}, {"fps": 30, "own": False}):
                eq(await p.steam_written(other, json.dumps({"player": True, **d})), True)  # noqa: B023
            await p.live_check(a, 60)  # noqa: B023
            return [[x.get("varied") and "fps_limit" in x["varied"], x.get("steam_fps"), x.get("cap")] for x in ses]
        eq(run(go()), [[None, None, None]] + [[True, 30, None]] * both, f"both open: {both}")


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
