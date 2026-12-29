"""What the first screen tells of how the game does (main.py, _seen; plan block 08): the very sessions the verdict goes by, played as the game is set up now,
and none of another way of playing it, target or game. Only read. Made-up games in a folder of the run's own (watch_bench.py).
tests/frontend/firstscreen.test.ts tells the same answers (fixtures/first_screen.json; SWEETSPOT_FIXTURES=1 makes it again when they change on purpose).
Usage: python3 tests/test_first_screen.py"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402

POWER = B.m._power_now
from watch_bench import GOAL, game, m, play, settings  # noqa: E402

TESTS, SEEN = [], {}
FIXTURE = Path(__file__).resolve().parent / "frontend" / "fixtures" / "first_screen.json"
eq = B.eq
m._power_now = POWER


def test(f):
    TESTS.append(f)
    return f


def limit(a, w):
    m._set_last(a, preset=GOAL, steam={"fps": m._game_fps(a, GOAL), "watts": w})
    m.NATIVE_TDP.write_text(json.dumps({str(a): w}))


def told(a, name=None) -> dict:
    """The answer the panel gets, that writes nothing"""
    p = B.plugin()
    B.run(p.get_game(a, True))
    B.run(p.game_state(a, {}))
    was = {str(f): (f.stat().st_mtime_ns, f.read_bytes()) for f in B.OWN.rglob("*") if f.is_file()}
    ev = json.loads(json.dumps(B.run(p._eval_safe(a)), default=str))
    eq({str(f): (f.stat().st_mtime_ns, f.read_bytes()) for f in B.OWN.rglob("*") if f.is_file()}, was, "looking writes nothing")
    if name:
        SEEN[name] = {k: ev[k] for k in ("goal", "caps", "config", "state", "perf")}
    return ev


def seen(a, name=None):
    ev = told(a, name)
    s = ev["perf"]["seen"]
    return ev["perf"]["verdict"], s and [s["fps"], s["n"], s["as_now"]]


@test
def nothing_played():
    eq(seen(game(), "nothing"), (None, None))


@test
def it_goes_by_the_last_two():
    a = game()
    limit(a, 15)
    play(a, 0.9)
    v, s = seen(a, "one")
    eq((v, s), (None, [[54], 1, True]), "one alone proves nothing")
    play(a, 0.92)
    eq(seen(a, "misses"), ("misses", [[54, 55], 2, True]))
    x = told(a)["perf"]["seen"]
    last = B.rows(a)[-1]
    eq((x["at"], x["min"]), (last["at"], sum(r["min"] for r in B.rows(a))))
    for _ in range(2):
        play(a, 1.02)
    eq(seen(a, "meets"), ("meets", [[61, 61], 4, True]))


@test
def another_way_of_playing_it_says_nothing():
    a, b = game(), game()
    for x in (a, b):
        limit(x, 15)
    play(a, 1.02), play(a, 1.02)
    eq(seen(a)[0], "meets")
    f = settings(a)
    text = f.read_text()
    f.write_text(text.replace("ShadowQuality=3", "ShadowQuality=1"))
    eq(seen(a, "other_graphics"), (None, None), "they were played with other graphics")
    f.write_text(text)
    limit(a, 17)
    eq(seen(a), (None, None), "nor with other watts")
    limit(a, 15)
    eq(seen(a)[1], [[61, 61], 2, True], "and back as it was")
    eq(seen(b), (None, None), "nor of another game")
    B.run(B.plugin().set_game_goal(a, "calidad"))
    eq(told(a)["perf"]["seen"], None, "nor of another priority")


@test
def its_settings_cant_be_read():
    a = game()
    limit(a, 15)
    play(a, 1.02), play(a, 1.02)
    settings(a).unlink()
    v, s = seen(a, "unknown")
    eq((v, s and s[2]), (None, False))


@test
def the_watts_in_force_arent_known():
    a = game()
    m._set_last(a, preset=GOAL, steam={"fps": m._game_fps(a, GOAL)})
    m.NATIVE_TDP.write_text("{}")
    play(a, 1.02), play(a, 1.02)
    eq(seen(a), ("meets", [[61, 61], 2, False]), "proven with those it was played with, that may not be the ones there are now")


@test
def a_damaged_figure_isnt_one():
    s = m._seen([{"fps": "x", "target": 60, "min": None, "perf": {"state": "met", "fps": float("nan")}}], True)
    eq([s["fps"], s["min"], s["at"], m._seen([], True)], [["x"], 0, None, None])


@test
def the_panel_is_tested_with_these_answers():
    if os.environ.get("SWEETSPOT_FIXTURES"):
        FIXTURE.write_text(json.dumps(SEEN, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    eq(json.loads(FIXTURE.read_text()), SEEN)


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, repr(e)[:900])
    print(f"\n{len(TESTS) - bad}/{len(TESTS)} passed")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
