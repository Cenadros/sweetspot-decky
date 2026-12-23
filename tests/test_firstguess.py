"""The first FPS and watts (py_modules/advisor/firstguess.py, plan block 05), against what the code does today with the bundled
profiles. Pure but for reading profiles/. Usage: python3 tests/test_firstguess.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
from advisor import device, firstguess as F  # noqa: E402

ALLY = {"id": "rog_ally_x", "known": True, "max_hz": 120, "tdp_range": list(device.KNOWN["rog_ally_x"].get("tdp_range", device.TDP_RANGE))}
DECK = {"id": "steam_deck_lcd", "known": True, "max_hz": 60, "tdp_range": list(device.KNOWN["steam_deck_lcd"].get("tdp_range", device.TDP_RANGE))}
ODD = {"id": "generic", "known": False, "max_hz": 60, "tdp_range": list(device.TDP_RANGE)}
FORZA = json.loads((ROOT / "profiles" / "2483190.json").read_text())
AUTO = {"bateria": 40, "equilibrado": 60, "calidad": 60}  # the Ally X's ladder
AUTO_DECK = {"bateria": 30, "equilibrado": 40, "calidad": 40}
W = {"bateria": 12, "equilibrado": 18, "calidad": 22}
TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def forza(goal, dev=ALLY, asked=None, auto=AUTO):
    g = F.first(goal, dev, auto[goal], W, F.reference(FORZA, goal), asked)
    return [g["fps"], g["fps_from"], g["watts"], g["sure"]]


def today(goal, asked=None, dev=ALLY, auto=AUTO):
    """What main.py does now (_load_profile): the profile's watts over the priority's automatic FPS, whatever they were measured at."""
    pr = FORZA["presets"][goal]
    fps = asked or auto[goal]
    lo, hi = dev["tdp_range"]
    w = max(lo, min(hi, pr["tdp_w"]))
    return [fps, w if fps == auto[goal] else F.scale(w, auto[goal], fps, dev)]


@test
def a_reference_keeps_its_own_fps_and_watts():
    eq(forza("calidad"), [45, "reference", 28, "measured"], "Image keeps its 45")
    eq(forza("bateria"), [60, "reference", 17, "measured"], "Battery keeps 60 FPS at 17 W")
    eq(forza("equilibrado"), [60, "reference", 25, "measured"])
    eq([today("calidad"), today("bateria")], [[60, 28], [40, 17]], "today: the watts of 45 for 60, and those of 60 for 40")


@test
def the_players_number_stays_and_the_watts_go_by_what_was_measured():
    got = {f: forza("bateria", asked=f) for f in (30, 40, 60, 90)}
    eq({f: g[:2] for f, g in got.items()}, {f: [f, "asked"] for f in got}, "asked, kept")
    eq(got[60][2:], [17, "measured"])
    assert got[30][2] <= got[40][2] < 17 < got[90][2], str(got)
    eq({g[3] for f, g in got.items() if f != 60}, {"estimate"})
    assert today("bateria", 60)[1] > 17, "today 60 FPS asks for more than what was measured at 60"
    eq(forza("calidad", asked=60)[0], 60, "a profile at 45 doesn't move it")
    assert forza("calidad", asked=60)[2] >= 28


@test
def another_device_is_a_seed():
    g = forza("bateria", DECK, auto=AUTO_DECK)
    eq((g[0], g[1], g[3]), (30, "automatic", "seed"), "its FPS aren't this one's")
    assert DECK["tdp_range"][0] <= g[2] <= DECK["tdp_range"][1]
    eq(F.first("bateria", ODD, 30, W, F.reference(FORZA, "bateria"))["watts"], None, "not known: no number is made up")
    eq(F.first("bateria", ODD, 30, W, asked=90)["fps"], 60, "nor more than its screen shows")


@test
def with_no_reference_the_device_s_own():
    for dev, auto in ((ALLY, AUTO), (DECK, AUTO_DECK)):
        for goal in AUTO:
            g = F.first(goal, dev, auto[goal], {k: min(v, dev["tdp_range"][1]) for k, v in W.items()})
            eq((g["fps"], g["fps_from"], g["watts_from"], g["sure"], g["why"]), (auto[goal], "automatic", "device", "estimate", "no_reference"))
    eq(F.first("bateria", ALLY, 40, {})["watts"], None)


@test
def half_a_reference_is_none():
    base = {"device": "rog_ally_x", "presets": {"bateria": {"target_fps": 60, "tdp_w": 17}}}
    for change in ({"device": None}, {"presets": {"bateria": {"tdp_w": 17}}}, {"presets": {"bateria": {"target_fps": 60}}},
                   {"presets": {"bateria": {"target_fps": 0, "tdp_w": 17}}}, {"presets": {"bateria": {"target_fps": True, "tdp_w": 17}}}, {"presets": {}}):
        eq(F.reference({**base, **change}, "bateria"), None, str(change))
    eq(F.reference(None, "bateria"), None)


@test
def in_order_and_in_range_for_every_bundled_profile():
    for f in sorted((ROOT / "profiles").glob("*.json")):
        d = json.loads(f.read_text())
        if not isinstance(d, dict) or "presets" not in d:
            continue
        for dev in (ALLY, DECK):
            for goal in AUTO:
                ref = F.reference(d, goal)
                ws = [F.first(goal, dev, AUTO[goal], W, ref, x)["watts"] for x in (30, 40, 60)]
                assert ws == sorted(ws) and dev["tdp_range"][0] <= ws[0] <= ws[-1] <= dev["tdp_range"][1], (dev["id"], goal, ws)


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, e)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
