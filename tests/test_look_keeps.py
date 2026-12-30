"""What each call of the panel leaves kept of a game with an improvement on offer, all in place (plan block 08): loading its data (get_game and the reads after it) leaves its record and the
offer as they were; the look (set_panel_state, game_state) keeps the panel's state and what it sees, and takes the offer's mark "new" off. So with no game in Steam the panel
loads and shows, and doesn't look (tests/frontend/loads.test.ts, whose made-up backend stands for this one). Made-up games: no hardware, no Steam.
Usage: python3 tests/test_look_keeps.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as h  # noqa: E402
from watch_bench import GOAL, game, m  # noqa: E402

eq, run, TESTS = h.eq, h.run, []


def test(f):
    TESTS.append(f)
    return f


def offered():
    """In place as it's offered: its graphics, and the watts saved"""
    a, p = game(), h.plugin()
    p._power_backend = lambda: "steamos-manager"
    w = m._proposed_watts(a, GOAL)
    m._set_last(a, preset=GOAL, goal_key=GOAL, steam={"fps": 60, "watts": w})
    m.NATIVE_TDP.write_text(json.dumps({str(a): w}))
    ctx = m._tune_ctx(a, GOAL, m._load_profile(a))
    m.TUNE_FILE.write_text(json.dumps({str(a): {m._tune_key(GOAL, 60, ctx): {"watts": w, "new": ["watts"], "dir": "down"}}}))
    eq(m._tune_get(a, GOAL).get("new"), ["watts"])
    return a, p, w


def kept(a):
    last = m._get_last(a) or {}
    return last.get("panel"), last.get("obs"), m._tune_get(a, GOAL).get("new")


@test
def loading_a_game_keeps_nothing_of_the_look():
    a, p, _w = offered()
    was = kept(a)
    for fresh in (False, True):
        g = run(p.get_game(a, fresh))
        eq(g["eval"]["goal"], GOAL, "and it brings its evaluation")
        for name in ("tdp_pending_shown", "get_battery", "get_sessions", "get_crashes"):
            run(p.look(a, g["whose"], name, []))
        eq(kept(a), was, f"fresh: {fresh}")
    eq(was, (None, None, ["watts"]))


@test
def each_half_of_the_look_keeps_something():
    a, p, w = offered()
    assert run(p.set_panel_state(a, {"state": "optimized", "goal": GOAL, "fps": 60, "todo": 0, "whose": m._whose(a)}))
    panel, obs, new = kept(a)
    eq((panel["state"], obs, new), ("optimized", None, None), "the state, and the mark")
    a, p, w = offered()
    run(p.game_state(a, {"power": {"backend": "steamos-manager", "writable": True, "owner": None, "current": w, "own": True, "auto": False}, "whose": m._whose(a)}))
    panel, obs, new = kept(a)
    eq((panel, obs["power"]["current"], new), (None, w, None), "what it sees, and the mark")


if __name__ == "__main__":
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, repr(e)[:900])
    print(f"\n{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(1 if bad else 0)
