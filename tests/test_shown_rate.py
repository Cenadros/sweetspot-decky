"""The FPS target and the refresh rate that the panel shows are the ones the backend goes by (plan blocks 04 and 08), on every screen it knows and one it doesn't: a target
kept on a faster screen, and back on it; whole multiples; screens with variable refresh rate; and a game that Steam has no FPS limit for. Made-up games and consoles
(test_session_ids.py's folder): no hardware, no Steam. tests/frontend/fixtures/shown_rate.json is what the backend asks of Steam for each target, and
shown_rate_ways.json how the limit may be, for tests/frontend/shown_rate.test.ts to put next to what the panel says; made again with SWEETSPOT_FIXTURES=1.  Usage: python3 tests/test_shown_rate.py"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as h  # noqa: E402

m, eq, run, GOAL = h.m, h.eq, h.run, h.GOAL
FIXTURE = Path(__file__).parent / "frontend" / "fixtures" / "shown_rate.json"
WAYS = FIXTURE.with_name("shown_rate_ways.json")
CONSOLES = {
    "rog_ally_x": {"sys_vendor": "ASUSTeK COMPUTER INC.", "board_name": "RC72LA"},
    "rog_ally": {"sys_vendor": "ASUSTeK COMPUTER INC.", "board_name": "RC71L"},
    "steam_deck_lcd": {"sys_vendor": "Valve", "product_name": "Jupiter"},
    "steam_deck_oled": {"sys_vendor": "Valve", "product_name": "Galileo"},
    "legion_go": {"sys_vendor": "LENOVO", "product_name": "83E1"},
    "legion_go_s": {"sys_vendor": "LENOVO", "product_name": "83L3"},
    "msi_claw": {"sys_vendor": "Micro-Star International Co., Ltd.", "product_name": "Claw 8 AI+"},
    "generic": {"sys_vendor": "Nobody", "product_name": "Made up"},
}
TESTS: list = []


def test(f):
    TESTS.append(f)
    return f


def on(which: str) -> dict:
    """This run's on that console from now on."""
    dev = m.device.build(CONSOLES[which], "/nowhere")
    eq(dev["id"], which)
    m.device.detect = lambda root=None: json.loads(json.dumps(dev))
    return dev


def kept() -> dict:
    return {str(f): (f.stat().st_mtime_ns, f.read_bytes()) for f in h.OWN.rglob("*") if f.is_file()}


def looked(a: int) -> dict:
    """What the panel gets, once it has all been looked at before: getting it again writes nothing."""
    p = h.plugin()
    run(p.get_game(a, True))
    was = kept()
    info = run(p.get_game(a, True))
    eq(kept(), was, "looking writes nothing")
    return info


def said(info: dict) -> dict:
    ev = info["eval"]
    return {"kept": info["fps_target"], "limit": ev["config"]["fps_limit"]["recommended"], "sessions": ev["perf"]["target"],
            "profile": info["profile"]["presets"][GOAL]["target_fps"]}


@test
def every_console_there_is():
    eq(sorted(CONSOLES), sorted([*m.device.KNOWN, "generic"]), "one more console: put it here too")


@test
def one_target_everywhere_on_any_screen():
    """A game whose target was kept at the most of the fastest screen, taken to each of the others."""
    a = h.game()
    top = max(on(c)["max_hz"] for c in CONSOLES)
    on("legion_go")
    m._set_last(a, goal_key=GOAL)
    assert run(h.plugin().set_fps_target(a, top))
    for c in CONSOLES:
        want = min(top, on(c)["max_hz"])
        eq(said(looked(a)), dict.fromkeys(("kept", "limit", "sessions", "profile"), want), c)
        eq(m._get_last(a)["fps_target"], top, f"{c}: the one kept is as the player left it")
    on("legion_go")
    eq(said(looked(a))["kept"], top, "back on the faster screen, it's theirs again")


@test
def whats_shown_is_taken_as_the_games():
    """What Optimize says it was accepted for is the target on screen: it isn't refused as another one."""
    on("legion_go")
    a = h.game()
    m._set_last(a, goal_key=GOAL)
    run(h.plugin().set_fps_target(a, 120))
    on("steam_deck_lcd")
    shown = looked(a)["fps_target"]
    eq([m._moved_on(a, {"goal": GOAL, "target": x}) for x in (shown, 120, 40)], [False, True, True])


@test
def the_others_are_as_they_were():
    a = h.game()
    for c in CONSOLES:
        dev = on(c)
        for kept_, want in ((None, None), (40, 40), (dev["max_hz"], dev["max_hz"]), (20, 20), (7, m.FPS_MIN)):
            m._set_last(a, goal_key=GOAL, fps_target=kept_, targets={})
            info = looked(a)
            eq(info["fps_target"], want, f"{c}, {kept_}")
            eq(info["eval"]["perf"]["target"], want or info["auto_fps"][GOAL]["fps"], f"{c}, {kept_}")
    m._set_last(a, goal_key=GOAL, fps_target=None, targets={GOAL: 120})  # kept the way it was before Dec 17
    on("steam_deck_oled")
    eq([looked(a)["fps_target"], m._get_last(a)["fps_target"]], [90, 120])


@test
def the_rate_that_steam_is_asked_for():
    """Each target of each screen: what an FPS limit asks of Steam, that's what the panel may announce."""
    a, asked = h.game(), {}
    for c in CONSOLES:
        dev = on(c)
        rates = {}
        for fps in range(m.FPS_MIN, dev["max_hz"] + 1):
            want = m.Plugin._fps_want(a, fps)
            hz = want.get("refresh")
            eq((want["fps"], hz is None), (fps, not dev["refresh_min"]), f"{c}, {fps}: only a screen without variable refresh rate has its rate set")
            assert hz is None or dev["refresh_min"] <= hz <= dev["max_hz"], (c, fps, hz)
            rates[fps] = hz
        asked[c] = {"dev": {k: dev[k] for k in ("max_hz", "refresh_min")}, "rates": rates if dev["refresh_min"] else None}
    asked = json.loads(json.dumps(asked))
    if os.environ.get("SWEETSPOT_FIXTURES"):
        FIXTURE.write_text(json.dumps(asked, indent=1, sort_keys=True) + "\n")
    eq(json.loads(FIXTURE.read_text()), asked)


@test
def the_rate_thats_there_may_be_another():
    """Every way the limit of 25 FPS may be in on a screen that would suit at 50 Hz: SweetSpot's, waiting, or the player's own. The panel's note is told in all of them (they're
    in the fixture), so it can't say what the screen has or will have."""
    on("steam_deck_lcd")
    ways = {
        "the player's": dict(steam={"fps": 25, "refresh": 60}, steam_player={"fps": True}, steam_pending={}),
        "the player's, another": dict(steam={"fps": 40, "refresh": 60}, steam_player={"fps": True}, steam_pending={}),
        "waiting": dict(steam={"fps": 60, "refresh": 60}, steam_pending={"fps": 25, "refresh": 50, "req": 1}, steam_req=1, fps_cap=25),
        "SweetSpot's": dict(steam={"fps": 25, "refresh": 50}, steam_pending={}, fps_cap=25),
        "none": {},
    }
    out = {}
    for name, x in ways.items():
        a = h.game()
        m._set_last(a, goal_key=GOAL, fps_target=25, **x)
        info = looked(a)
        cfg, last = info["eval"]["config"]["fps_limit"], m._get_last(a)
        out[name] = {"available": info["fps_cap"]["available"], "shown": info["fps_target"], "matches": cfg["matches"], "applied": cfg["applied"], "wait": cfg.get("wait"),
                     "asks": any("fps_limit" in (x.get("parts") or []) for x in info["eval"]["state"]["actions"]), "hz": (last.get("steam") or {}).get("refresh")}
    eq(out["the player's"], {"available": True, "shown": 25, "matches": True, "applied": False, "wait": None, "asks": False, "hz": 60}, "nothing's asked, and the screen stays at 60")
    eq([out["waiting"]["wait"], out["waiting"]["hz"], out["SweetSpot's"]["applied"], out["SweetSpot's"]["hz"]], ["open", 60, True, 50])
    if os.environ.get("SWEETSPOT_FIXTURES"):
        WAYS.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    eq(json.loads(WAYS.read_text()), out)


@test
def a_shortcuts_rate_isnt_set():
    """Steam has no FPS limit for them: nothing's asked, neither the limit nor the screen's rate."""
    on("steam_deck_lcd")
    a = m.STEAM_SHORTCUT_MIN + 5
    eq(h.plugin()._steam_asking(a, **m.Plugin._fps_want(a, 25)), None)
    assert h.plugin()._steam_asking(h.game(), **m.Plugin._fps_want(1, 25)), "a Steam game's is"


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
