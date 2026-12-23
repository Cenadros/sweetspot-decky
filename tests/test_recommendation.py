"""One proposal (py_modules/advisor/recommendation.py, plan block 04). Pure. Usage: python3 tests/test_recommendation.py
recommendation_cases.json: "want" is what's proposed; "before", what the panel decided on its own until block 04.
tests/frontend/fixtures/power_parts.json is what tests/frontend/power.test.ts shows and writes; made again with SWEETSPOT_FIXTURES=1."""
import json
import os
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
        eq([p["value"], p["source"]], c["want"], c["name"])


@test
def the_players_limit_is_never_written_over():
    for by in ("player", None, "?"):
        for tune in (None, {"watts": 9}, {"watts": 9, "inherited": "context"}):
            for suggest in (None, 7):
                p = R.power(40, 15, tune, {"best": 8, "target": 40}, {"watts": 18, "by": by}, suggest, proven=True)
                eq((p["value"], p["blocked"], p["differs"], p["source"]), (18, "player_limit", False, "player"), f"{by} {tune}")
                assert p["disagree"], "and what SweetSpot would use is said"
    p = R.power(40, 15, limit={"auto": True, "fps": 60, "by": None})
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


def views() -> list:
    """What the panel gets for each way of having the power: (name, part, the limit as it's read there, what waits)."""
    def live(watts, own=True, auto=False, fps=None, writable=True, running=True):
        return {"writable": writable, "running": running, "own": own, "watts": watts, "auto": auto, "targetFps": fps}
    ours, out = {"by": "sweetspot"}, []
    for name, limit, auto, read, waits in (
            ("no limit of its own", None, False, live(20, own=False), None),
            ("SweetSpot's, another", {"watts": 18, **ours}, False, live(18), None),
            ("SweetSpot's, in place", {"watts": 15, **ours}, False, live(15), None),
            ("the player's", {"watts": 18}, False, live(18), None),
            ("the player's, the same", {"watts": 15}, False, live(15), None),
            ("everybody's Auto-TDP", None, True, live(20, own=False, auto=True), None),
            ("SweetSpot's Auto-TDP, another target", {"auto": True, "watts": 15, "fps": 60, **ours}, False, live(15, auto=True, fps=60), None),
            ("SweetSpot's Auto-TDP, in place", {"auto": True, "watts": 11, "fps": 40, **ours}, False, live(11, auto=True, fps=40), None),
            ("the player's Auto-TDP", {"auto": True, "watts": 15, "fps": 60}, False, live(15, auto=True, fps=60), None),
            ("waiting for the launch", {"watts": 18, **ours}, False, live(18, running=False), {"watts": 15}),
            ("waiting, another", {"watts": 18, **ours}, False, live(18, running=False), {"watts": 13}),
            ("tried with it open", {"watts": 18, **ours}, False, live(18), {"watts": 15, "tried": True}),
            ("Auto-TDP waiting", None, True, live(20, own=False, auto=True, running=False), {"watts": 15, "fps": 40}),
            ("fixed waiting, Auto-TDP wanted", None, True, live(20, own=False, auto=True, running=False), {"watts": 15}),
            ("nothing may be written", None, False, live(20, own=False, writable=False), None),
            ("no power control", None, False, None, None)):
        out.append({"name": name, "part": R.power(40, 15, limit=limit, auto=auto, suggest=9), "live": read, "pending": waits})
    out.append({"name": "nothing known", "part": R.power(40, None), "live": live(20, own=False), "pending": None})
    return out


@test
def what_the_panel_gets_is_what_its_tests_use():
    f = Path(__file__).parent / "frontend" / "fixtures" / "power_parts.json"
    if os.environ.get("SWEETSPOT_FIXTURES"):
        f.write_text("[\n" + ",\n".join(" " + json.dumps(x) for x in views()) + "\n]\n")
    eq(json.loads(f.read_text()), views(), "made again with SWEETSPOT_FIXTURES=1")


@test
def an_auto_tdp_goes_by_its_target():
    p = R.power(40, 15, auto=True)
    eq((p["value"], p["auto"], p["fps"], p["differs"]), (15, True, 40, True), "everybody's: this game gets one of its own, at its target")
    p = R.power(40, 15, limit={"auto": True, "watts": 9, "fps": 40, "by": "sweetspot"})
    eq((p["differs"], p["fps"]), (False, 40), "in place, wherever its watts are now")
    p = R.power(46, 15, limit={"auto": True, "watts": 9, "fps": 40, "by": "sweetspot"})
    eq((p["differs"], p["fps"]), (True, 46))
    eq(R.power(40, 15, seen=False)["differs"], None, "the limit there not seen: nobody can say")


@test
def watts_this_device_cant_take_dont_speak():
    lab, deck = {"best": 28, "target": 60}, (3, 15)

    def of(*a, **k):
        p = R.power(60, *a, span=deck, **k)
        return [p["value"], p["source"], [(d["source"], d["why"]) for d in p.get("dropped") or []]]
    eq(of(12, lab=lab), [12, "profile", [("lab", "out_of_range")]], "the next one does")
    eq(of(12, {"watts": 28}, {"best": 11, "target": 60}), [11, "estimate", [("local", "out_of_range")]])
    eq(of(28, {"watts": 28}, lab), [None, None, [("local", "out_of_range"), ("lab", "out_of_range"), ("profile", "out_of_range")]], "or nobody: none is proposed")
    eq(of(12, {"watts": 28, "played": (28, 30)})[:2], [28, "local"], "played here at it")
    eq(of(12, {"watts": 15.4})[0], 12, "nor rounded into it")
    eq(of(12, lab={"best": 11, "target": 60}, nameless=False), [12, "profile", [("lab", "nameless")]])
    eq(of(12, lab={"best": 28, "target": 45}), [12, "profile", []], "one that has nothing to say isn't dropped")
    fits = {"best": 14, "target": 60}
    eq(of(12, lab={**fits, "device": "rog_ally_x"}, device="steam_deck_lcd"), [12, "profile", [("lab", "other_device")]], "another's, though it fits")
    eq(of(12, lab={**fits, "device": "steam_deck_lcd"}, device="steam_deck_lcd"), [14, "estimate", []], "its own")
    eq(of(12, lab=fits, device="steam_deck_lcd"), [14, "estimate", []], "it doesn't say, and this one is known")
    for name in ("rog_ally_x", "anything", 5):
        p = R.power(60, lab={"best": 28, "target": 60, "device": name}, nameless=False, device="generic")
        eq((p["value"], p["blocked"]), (None, "no_recommendation"), f"a device nobody knows: {name} isn't it")
    eq(R.power(60, lab={"best": 28, "target": 60, "device": "rog_ally_x"}, span=None, nameless=False)["value"], None)
    eq(R.power(60, lab={"best": 11, "target": 60, "device": "generic"}, nameless=False, device="generic")["value"], 11)
    p = R.power(60, 12, lab=lab, limit={"watts": 28, "by": "player"}, span=deck)
    eq((p["value"], p["blocked"], p["now"]), (28, "player_limit", 28), "the player's limit isn't judged")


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
