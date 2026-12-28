"""What Measure says of the power limits played (powersearch.told, plan block 07), from the sessions the backend keeps to what the panel is given: played,
closed and read through the plugin's own steps. Only told: nothing's written, asked of Steam nor proposed. Made-up games in a folder of the run's own.
tests/frontend/measure.test.ts tells the same answers (fixtures/power_limits.json; SWEETSPOT_FIXTURES=1 makes it again when they change on purpose).
Usage: python3 tests/test_power_view.py"""
import json
import os
import sys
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
    """Every file there is, as it is"""
    return {str(f): (f.stat().st_mtime_ns, f.read_bytes()) for f in B.OWN.rglob("*") if f.is_file()}


def shown(a, name=None, fps=None) -> dict:
    """What the panel is given for the game, as it asks for it. Nothing is written by looking, nor taken to anybody"""
    p, out = B.plugin(), []
    B.run(p.get_game(a, True))  # (as the panel does before it shows anything)
    before, emit = kept(), m.decky.emit

    async def emits(*x):
        out.append(x)
    m.decky.emit = emits
    try:
        r = B.run(p.look(a, m._whose(a), "energy_evidence", [GOAL, fps or m._game_fps(a, GOAL)]))
    finally:
        m.decky.emit = emit
    eq([r["done"], out], [True, []])
    eq([k for k, v in kept().items() if before.get(k) != v] + [k for k in before if not Path(k).exists()], [], "looking writes nothing")
    x = json.loads(json.dumps(r["out"]["limits"]))
    eq(set(x), {"state", "lowest_measured", "lowest_stable", "highest_failed", "tried", "floor", "control"}, "and nothing of what to do")
    if name:
        SEEN[name] = x
    return x


def short(x):
    return [x[k] for k in ("state", "lowest_measured", "lowest_stable", "highest_failed", "control")]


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
