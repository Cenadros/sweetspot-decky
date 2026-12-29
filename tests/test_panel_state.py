"""What get_game answers of a game in each of the states the panel has to tell apart when it draws them (plan blocks 04 and 08): verified, only applied, waiting for the game to open,
missed, only measured, and with something left to change. Made-up games (test_first_screen.py's and test_session_ids.py's folder): no hardware, no Steam.
tests/frontend/fixtures/panel_state.json is those answers, for tests/frontend/panel_state.test.ts to draw them with the panel's own code, with the backend's evaluation, without
it and with another target's; made again with SWEETSPOT_FIXTURES=1.  Usage: python3 tests/test_panel_state.py"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as h  # noqa: E402
from test_first_screen import limit  # noqa: E402
from watch_bench import GOAL, game, m, play  # noqa: E402

eq, run, TESTS = h.eq, h.run, []
FIXTURE = Path(__file__).parent / "frontend" / "fixtures" / "panel_state.json"
INFO = ("fps_cap", "fps_target", "auto_fps", "gfx_pending", "gfx_stale", "gfx_manual", "gfx_gave_up", "running", "can_apply_graphics", "diffs", "live", "goal", "capture_info")


def test(f):
    TESTS.append(f)
    return f


def proposed(a) -> int:
    return m._proposed_watts(a, GOAL)


def as_proposed(a, **more):
    """Its two limits are the ones proposed, in Steam's profile."""
    w, fps = proposed(a), m._game_fps(a, GOAL)
    m._set_last(a, preset=GOAL, goal_key=GOAL, steam={"fps": fps, "watts": w}, **more)
    m.NATIVE_TDP.write_text(json.dumps({**json.loads(m.NATIVE_TDP.read_text() if m.NATIVE_TDP.exists() else "{}"), str(a): w}))


def verified():
    a = game()
    limit(a, proposed(a) or 15)
    as_proposed(a)
    play(a, 1.02), play(a, 1.02)
    return a


def missed():
    a = game()
    as_proposed(a)
    play(a, 0.8), play(a, 0.8)
    return a


def applied():
    a = game()
    as_proposed(a)
    return a


def waiting():
    a = game()
    w, fps = proposed(a), m._game_fps(a, GOAL)
    m._set_last(a, preset=GOAL, goal_key=GOAL, steam={"fps": 40, "watts": 9}, steam_pending={"fps": fps, "watts": w, "req": 1}, steam_req=1, fps_cap=fps)
    m.NATIVE_TDP.write_text(json.dumps({**(json.loads(m.NATIVE_TDP.read_text()) if m.NATIVE_TDP.exists() else {}), str(a): w}))
    return a


def mixed():
    """Missed at 60, after longer sessions with the same priority at another target, which it held."""
    a = game()
    as_proposed(a)
    run(h.plugin().set_fps_target(a, 90))
    for _ in range(3):
        play(a, 1.02)
    run(h.plugin().set_fps_target(a, None))
    as_proposed(a)
    play(a, 0.8), play(a, 0.8)
    return a


def something_left():
    a = game()
    m._set_last(a, goal_key=GOAL)
    return a


def only_measured():
    """A shortcut whose settings weren't found, closed enough times to stop waiting for them, on a console whose power can't be limited."""
    a = m.STEAM_SHORTCUT_MIN + 77
    m._set_last(a, goal_key=GOAL)
    m.LEARN_DIR.mkdir(parents=True, exist_ok=True)
    (m.LEARN_DIR / f"{a}.closes").write_text(str(m.discovery.WAIT_CLOSES))
    play(a, 0.8)
    return a


MADE = {"verified": verified, "missed": missed, "mixed": mixed, "applied": applied, "waiting": waiting, "something left": something_left, "only measured": only_measured}
READ = ("goal", "state", "config")


def answer(name) -> dict:
    a, p = MADE[name](), h.plugin()
    p._power_backend = lambda: None if name == "only measured" else "steamos-manager"
    p._native_ok = lambda: name != "only measured"
    p._power_read = lambda: {"current": 15, "min": 7, "max": 35}
    info = run(p.get_game(a, True))
    out = {k: info.get(k) for k in INFO}
    out["presets"] = {g: {k: x for k, x in pr.items() if k in ("tdp_w", "tdp_new", "overridden")} for g, pr in ((info.get("profile") or {}).get("presets") or {}).items()}
    out["native"] = run(p.native_tdp_state(a))
    out["sessions"] = run(p.get_sessions(a))["presets"]
    ev = info["eval"]
    out["eval"] = {**{k: ev[k] for k in READ}, "perf": {k: ev["perf"].get(k) for k in ("target", "verdict")} | {"seen": ev["perf"].get("seen") and {"fps": ev["perf"]["seen"]["fps"]}}, "proposal": {GOAL: {"parts": {"power": ev["proposal"][GOAL]["parts"]["power"]}}}}
    return json.loads(json.dumps(out, default=str).replace(str(a), "1000000"))


SAID = {name: answer(name) for name in MADE}


@test
def each_one_is_in_the_state_it_says():
    eq({k: (x["eval"]["state"]["code"], x["eval"]["perf"]["verdict"]) for k, x in SAID.items()},
       {"verified": ("optimized", "meets"), "missed": ("goal_missed", "misses"), "mixed": ("goal_missed", "misses"), "applied": ("applied", None), "waiting": ("apply_pending", None), "something left": ("not_optimized", None),
        "only measured": ("measure_only", None)})


@test
def what_waits_is_the_value_asked_for_and_isnt_there_yet():
    """The panel's own figures are of what was asked for: that it isn't in Steam's profile yet, only the evaluation says."""
    x = SAID["waiting"]
    c = x["eval"]["config"]
    eq((x["fps_cap"]["value"], x["native"]["watts"]), (c["fps_limit"]["recommended"], c["power"]["recommended"]))
    eq([(c[k]["matches"], c[k].get("wait")) for k in ("fps_limit", "power")], [(False, "open")] * 2)


@test
def the_panel_is_tested_with_these_answers():
    if os.environ.get("SWEETSPOT_FIXTURES"):
        FIXTURE.write_text(json.dumps(SAID, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    eq(json.loads(FIXTURE.read_text()), SAID)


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
