"""One proposal (py_modules/advisor/recommendation.py, plan block 04). Pure. Usage: python3 tests/test_recommendation.py
The cases are shared with tests/frontend/recommendation-today.test.ts, that runs what the panel decides today."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import recommendation as R  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def of(i):
    tune = {"watts": i["profile"], "inherited": i.get("estimate")} if i.get("tuned") else None
    pdc = i.get("pdc") or {}
    return R.power(40, None if tune else i["profile"], tune, i.get("lab"),
                   {"watts": pdc["watts"], "auto": pdc.get("auto"), "by": pdc.get("by")} if pdc.get("own") else None,
                   (i.get("measured") or {}).get("suggest"))


@test
def the_shared_cases():
    for c in json.loads((Path(__file__).parent / "recommendation_cases.json").read_text()):
        p = of(c["in"])
        eq([p["value"], p["source"]], c["proposed"], c["name"])


@test
def the_players_limit_is_never_written_over():
    for by in ("player", None, "?"):
        for tune in (None, {"watts": 9}, {"watts": 9, "inherited": "context"}):
            for suggest in (None, 7):
                p = R.power(40, 15, tune, {"best": 8, "target": 40}, {"watts": 18, "by": by}, suggest, proven=True)
                eq((p["value"], p["blocked"], p["differs"], p["source"]), (18, "player_limit", False, "player"), f"{by} {tune}")
                assert p["disagree"], "and what SweetSpot would use is said"
    p = R.power(40, 15, limit={"auto": True, "fps": 40, "by": None})
    eq((p["auto"], p["blocked"], p["value"]), (True, "player_limit", None), "their Auto-TDP too")
    for odd in (15.5, "15", -1):
        eq(R.power(40, 15, limit={"watts": odd})["blocked"], "player_limit", f"{odd}: not understood isn't none")
    p = R.power(40, None, limit={"watts": 18})
    eq((p["value"], p["blocked"], p["disagree"]), (18, "player_limit", []))


@test
def power_controls_suggestion_only_informs():
    for tune in (None, {"watts": 13}):
        with_, without = (R.power(40, 15, tune, suggest=s) for s in (7, None))
        eq({k: v for k, v in with_.items() if k != "disagree"}, {k: v for k, v in without.items() if k != "disagree"})
        eq([d for d in with_["disagree"] if d["source"] == "power_control"], [{"source": "power_control", "value": 7, "why": "not_verified"}])
    eq(R.power(40, None, suggest=7)["value"], None, "nor when nobody else has anything to say")


@test
def the_old_lab_is_an_estimate():
    p = R.power(40, 15, lab={"best": 9, "target": 40}, limit={"watts": 9, "by": "sweetspot"})
    eq((p["value"], p["source"], p["why"], p["confidence"], p["differs"]), (9, "estimate", "lab", "estimated", False))
    eq(R.power(46, 15, lab={"best": 9, "target": 40})["value"], 15, "at another target it says nothing")
    eq(R.power(40, 15, {"watts": 13}, {"best": 9, "target": 40})["source"], "local", "learned here wins")


@test
def confidence_and_nonsense():
    mine = {"watts": 13, "by": "sweetspot"}
    eq([R.power(40, 15, {"watts": 13}, limit=mine, proven=x)["confidence"] for x in (True, False)], ["proven", "learned"])
    eq(R.power(40, 15, {"watts": 13}, limit={"watts": 15, "by": "sweetspot"}, proven=True)["confidence"], "learned", "it isn't what's in place")
    for bad in (0, -5, float("nan"), True, "15", 5000, None):
        eq(R.power(40, bad)["blocked"], "no_recommendation", str(bad))
    eq(R.power(40, 15, limit={"watts": 0})["blocked"], None, "no limit isn't one of theirs")


@test
def its_identity_is_what_it_would_write():
    ctx = {"goal": "bateria", "fps": 40, "screen": "own", "size": [1920, 1080], "plugged": False, "version": "1"}
    a = R.power(40, 15, limit={"watts": 18, "by": "sweetspot"})
    same = R.power(40, 15, limit={"watts": 15, "by": "sweetspot"}, suggest=7)
    eq(R.fingerprint(ctx, {"power": a}), R.fingerprint(ctx, {"power": same}), "what's there now and what others say don't count")
    others = [({**ctx, k: v}, {"power": a}) for k, v in (("goal", "calidad"), ("fps", 46), ("screen", "external"), ("size", None), ("plugged", True), ("version", "2"))]
    others += [(ctx, {"power": R.power(40, 14)}), (ctx, {"power": R.power(40, 15, limit={"watts": 15.5})}), (ctx, {})]
    ids = {R.fingerprint(*x) for x in others}
    eq((len(ids), R.fingerprint(ctx, {"power": a}) in ids), (len(others), False))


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
