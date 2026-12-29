"""What the game list and a game's page are told when the panel's last look left nothing to change ("optimized"), with the evaluation and without it, that failed (plan block 08):
verified, only applied, waiting for the game to open, only measured, with the power limit now of another owner, and with a setting changed since. Made-up games (watch_bench.py's folder): no hardware, no Steam.
tests/frontend/fixtures/library_state.json is those answers, for tests/frontend/library.test.ts to draw them with the list's and the button's own code; made again with
SWEETSPOT_FIXTURES=1.  Usage: python3 tests/test_library_state.py"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as h  # noqa: E402
from test_first_screen import limit  # noqa: E402
from watch_bench import GOAL, game, m, play, settings  # noqa: E402

eq, run, TESTS = h.eq, h.run, []
FIXTURE = Path(__file__).parent / "frontend" / "fixtures" / "library_state.json"
LOOKED = {"state": "optimized", "goal": GOAL, "fps": 60, "auto": True, "todo": 0}  # what the panel sends when it finds nothing left to change (src/index.tsx, panelState)


def test(f):
    TESTS.append(f)
    return f


def saved(a, w):
    old = json.loads(m.NATIVE_TDP.read_text()) if m.NATIVE_TDP.exists() else {}
    m.NATIVE_TDP.write_text(json.dumps({**old, str(a): w}))


def applied():
    a = game()
    w = m._proposed_watts(a, GOAL)
    m._set_last(a, preset=GOAL, goal_key=GOAL, steam={"fps": 60, "watts": w})
    saved(a, w)
    return a


def verified():
    a = applied()
    limit(a, m._proposed_watts(a, GOAL))
    play(a, 1.02), play(a, 1.02)
    return a


def waiting():
    a = game()
    w = m._proposed_watts(a, GOAL)
    m._set_last(a, preset=GOAL, goal_key=GOAL, steam={"fps": 40, "watts": 9}, steam_pending={"fps": 60, "watts": w, "req": 1}, steam_req=1, fps_cap=60)
    saved(a, w)
    return a


def another_owner():
    """Applied, and since then the power limit is Power Control's, that has another one."""
    a = applied()
    m._set_last(a, obs={"power": {"backend": "panel", "writable": False, "owner": "panel", "current": 9, "own": True, "auto": False, "ctx": m._obs_ctx(m._get_last(a))}})
    return a


def setting_changed():
    """Applied, and since then the game's own file has another setting."""
    a = applied()
    f = settings(a)
    before = f.read_text()
    f.write_text(before.replace("ShadowQuality=3", "ShadowQuality=1"))
    assert f.read_text() != before
    return a


def only_measured():
    a = m.STEAM_SHORTCUT_MIN + 78
    m._set_last(a, goal_key=GOAL)
    m.LEARN_DIR.mkdir(parents=True, exist_ok=True)
    (m.LEARN_DIR / f"{a}.closes").write_text(str(m.discovery.WAIT_CLOSES))
    play(a, 0.8)
    return a


MADE = {"verified": verified, "applied": applied, "waiting": waiting, "another owner": another_owner, "only measured": only_measured, "setting changed": setting_changed}


def told(name) -> dict:
    a, p = MADE[name](), h.plugin()
    p._power_backend = lambda: None if name == "only measured" else "steamos-manager"
    active = m._panel_active
    if name == "another owner":
        m._panel_active = lambda: True  # Power Control was turned on since
    known = 0 if name == "only measured" else 2
    assert run(p.set_panel_state(a, {**LOOKED, "known": known, "total": known, "whose": m._whose(a)}))

    def answers() -> dict:
        row = next(x for x in run(p.list_games()) if x["appid"] == a)
        page = run(p.game_status(a))
        for x in (row, page):
            (x["panel"] or {}).pop("at", None)
            if x["eval"]:
                e = x["eval"]
                x["eval"] = {"goal": e["goal"], "state": {k: e["state"][k] for k in ("code", "tone", "lines")}, "perf": {k: e["perf"].get(k) for k in ("target", "verdict")}}
        return {"row": row, "page": {k: page[k] for k in ("has_profile", "panel", "gfx_optimized", "eval")}}
    out = {"evaluated": answers()}
    real = m._game_eval

    def fails(*x, **k):
        raise RuntimeError("made up")
    m._game_eval = fails
    try:
        out["failed"] = answers()
    finally:
        m._game_eval, m._panel_active = real, active
    return json.loads(json.dumps(out).replace(str(a), "1000000"))


TOLD = {name: told(name) for name in MADE}


@test
def the_panels_last_look_is_the_same_for_all_of_them_and_only_the_evaluation_tells_them_apart():
    eq({k: x["evaluated"]["row"]["eval"]["state"]["code"] for k, x in TOLD.items()},
       {"verified": "optimized", "applied": "applied", "waiting": "apply_pending", "another owner": "applied", "only measured": "measure_only", "setting changed": "not_optimized"})
    for k, x in TOLD.items():
        for where in ("row", "page"):
            eq((x["failed"][where]["eval"], x["failed"][where]["panel"]["state"]), (None, "not_optimized" if k == "setting changed" else "optimized"), f"{k}, {where}")
            eq(x["evaluated"][where]["eval"], x["evaluated"]["row"]["eval"], f"{k}, {where}")


@test
def the_frontend_is_tested_with_these_answers():
    if os.environ.get("SWEETSPOT_FIXTURES"):
        FIXTURE.write_text(json.dumps(TOLD, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    eq(json.loads(FIXTURE.read_text()), TOLD)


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
