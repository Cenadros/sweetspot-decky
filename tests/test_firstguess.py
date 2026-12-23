"""The first FPS and watts (py_modules/advisor/firstguess.py, plan block 05). Pure but for reading profiles/.
Usage: python3 tests/test_firstguess.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
from advisor import device, firstguess as F, learn  # noqa: E402


def _dev(i):
    k = device.KNOWN[i]
    return {"id": i, "known": True, "max_hz": k["max_hz"], "tdp_range": list(k.get("tdp_range", device.TDP_RANGE))}


ALLY, DECK = _dev("rog_ally_x"), _dev("steam_deck_lcd")
ODD = {"id": "generic", "known": False, "max_hz": 60, "tdp_range": list(device.TDP_RANGE)}
GOALS = ("bateria", "equilibrado", "calidad")
LADDER = {"rog_ally_x": dict(zip(GOALS, (40, 60, 60))), "steam_deck_lcd": dict(zip(GOALS, (30, 40, 40)))}
SHIPPED = {f.name: d for f in sorted((ROOT / "profiles").glob("*.json")) if isinstance(d := json.loads(f.read_text()), dict) and "presets" in d}
TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def made(fps=60, w=17, dev="rog_ally_x", source="bundled", **k):
    pr = {n: v for n, v in {"target_fps": fps, "tdp_w": w, **k}.items() if v is not None}
    return F.reference({"device": dev, "provenance": {"source": source}, "presets": {"bateria": pr}}, "bateria")


@test
def measured_is_only_what_was():
    eq(made()["measured"], False)
    eq(made(measured={"fps": 60, "watts": 17})["measured"], True)
    for other in ({"fps": 60, "watts": 15}, {"fps": 40, "watts": 17}, {}, True, None):
        eq(made(measured=other)["measured"], False, str(other))
    for f, d in SHIPPED.items():
        for g, pr in d["presets"].items():
            if "measured" in pr:
                eq(F.reference(d, g)["measured"], True, f"{f} {g}: what was measured is what's proposed")


@test
def the_automatic_target():
    ref = made(45)
    eq(F.automatic(ALLY, 60, ref), (45, "reference"))
    eq(F.automatic(ALLY, 60, ref, held=60), (60, "priority"), "in use")
    eq(F.automatic(ALLY, 60, ref, used=True), (60, "priority"), "in use, from before")
    eq(F.automatic(ALLY, 60, made(50), held=45), (45, "held"), "in use, and the profile says another now")
    eq(F.automatic(ALLY, 60, None), (60, "priority"))
    for bad in (made(45, None), made(None), made(45, source="ai_research"), made(45, dev="rog_ally"), made(45, dev=None), made(144)):
        eq(F.automatic(ALLY, 60, bad), (60, "priority"), str(bad))
    eq(F.automatic(ODD, 30, made(45, dev="generic")), (30, "priority"), "a console nobody knows has no reference")


@test
def half_a_reference():
    eq(F.reference({"presets": {"bateria": {}}}, "bateria"), None)
    eq(F.reference(None, "bateria"), None)
    for bad in (0, -5, True, "60", float("nan"), 1e9):
        eq(made(bad)["fps"], None, str(bad))
        eq(made(60, bad)["watts"], None, str(bad))


@test
def watts_for_another_target():
    eq(F.watts(ALLY, 40, 12, made(), 60), {"watts": 17, "sure": "documented", "why": None, "at": {"fps": 60, "watts": 17, "measured": False}})
    eq([(x := F.watts(ALLY, 40, 12, made(), f))["watts"] for f in (30, 40, 90)] + [x["sure"], x["why"]], [12, 14, 22, "estimate", "ref_fps"])
    eq(F.watts(ALLY, 60, 22, made(45, 28), 60)["why"], "ref_top", "more than this console is asked for")
    eq([(x := F.watts(ALLY, 40, 12, made(60, 7), f))["watts"] for f in (40, 60, 90)] + [x["sure"], x["why"]], [8, 8, 8, "estimate", "ref_low"], "under the least")
    eq(F.watts(DECK, 30, 6, made(), 30)["why"], "other_device")
    eq(F.watts(DECK, 30, 6, made(), 60)["sure"], "estimate", "its very FPS, and still another console's")
    eq(F.watts(ODD, 30, 12, made(dev="generic"), 60)["watts"], None)
    eq(F.watts(ALLY, 40, None, None, 40)["watts"], None)


@test
def every_bundled_profile_in_order_and_in_range():
    for f, d in SHIPPED.items():
        for dev in (ALLY, DECK):
            for g in GOALS:
                ref, ladder = F.reference(d, g), LADDER[dev["id"]][g]
                ws = [F.watts(dev, ladder, 12, ref, x)["watts"] for x in (30, 40, 60, 90)]
                assert ws == sorted(ws) and dev["tdp_range"][0] <= ws[0] <= ws[-1] <= dev["tdp_range"][1], (f, dev["id"], g, ws)


@test
def what_was_asked_for_before():
    """The numbers of the version before block 05, worked out by it (main.py at 65bf1ac): only to know its limits by."""
    eq([F.before(ALLY, 40, 12, made(), f) for f in (30, 40, 60, 90)], [14, 17, 22, 28])
    eq([F.before(DECK, 30, 6, made(), f) for f in (30, 40, 60)], [15, 15, 15])
    eq([F.before(ALLY, 60, 18, None, f) for f in (30, 60)], [12, 18])


@test
def not_knowing_the_most_isnt_having_reached_it():
    at = {"limit": 15, "step_w": 2, "rows": [], "fps_lower": 45}
    for power in (True, False):
        eq(learn.decide(["gpu", "gpu"], {**at, "min_w": None, "max_w": None, "power": power}), None, "a device whose limits nobody knows")
    eq(learn.decide(["gpu", "gpu"], {**at, "min_w": 8, "max_w": 15})["kind"], "cant_reach", "one that is at its most")


@test
def every_reason_has_its_words():
    code = (ROOT / "main.py").read_text()
    said = {*__import__("re").search(r'first.get\("why"\) in \(([^)]*)\)', code).group(1).replace('"', "").split(", "), "unknown_kept", "kept_other"}
    assert "ref_fps" in said and len(said) == 8, said
    for lang in ("es", "en"):
        words = (ROOT / "src" / "i18n" / f"{lang}.ts").read_text()
        eq([w for w in sorted(said) if f'"caps.line.first.{w}"' not in words], [], lang)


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
