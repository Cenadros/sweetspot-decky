"""What was measured, kept by how it was played (py_modules/advisor/proofs.py, plan block 03). Pure: made-up records.
Usage: python3 tests/test_proofs.py"""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import evidence as E, performance, proofs as P  # noqa: E402
from test_context import at as where, ses  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def rec(n=1, state="met", w=12.0, build="1", **ctx):
    r = ses(build, **ctx)
    r.update(at=f"2026-12-21 {10 + n // 60}:{n % 60:02d}", w=w, perf={"state": state, "reasons": [], "stable": state == "met"})
    return r


def stood(d, r, appid=7):
    """What evidence.json says of playing it as in r, now."""
    got = P.like(d, appid, E.same_config(r, plug=False), [E.PLUG])
    return performance.goal([performance.verdict(s) for cfg, s in got if cfg == got[-1][0]])[0] if got else None


@test
def any_dimension_changing_breaks_it_and_going_back_finds_it():
    d = P.empty()
    for n in (1, 2):
        P.add(d, 7, rec(n))
    eq(stood(d, rec()), "meets")
    others = {"version": dict(build="2"), "device": dict(where=where(device="deck-lcd")), "screen": dict(where=where(screen="external")),
              "resolution": dict(where=where(size=[1280, 720])), "resolution not known": dict(where=where(size=None)),
              "priority": dict(goal="calidad"), "46 and 60": dict(target=60, fps_limit={"value": 60, "source": "confirmed"}),
              "FPS limit": dict(fps_limit={"value": 60, "source": "confirmed"}),
              "power limit": dict(power={"source": "steam", "limit": 17, "pending": False}),
              "backend": dict(power={"source": "helper", "limit": 15, "pending": False}),
              "graphics": dict(gfx={"state": "confirmed", "print": "xyz", "at_goal": True})}
    for k, c in others.items():
        eq(stood(d, rec(**c)), None, k)
        P.add(d, 7, rec(3, "below", **c))
        P.add(d, 7, rec(4, "below", **c))
        eq((stood(d, rec(**c)), stood(d, rec())), ("misses", "meets"), k + ": measured apart, and the first one stands")
    P.add(d, 7, rec(5, "below", plugged=True))
    eq(stood(d, rec()), None, "the charger: the way it was last played, once isn't enough")
    eq(stood(d, rec(), 8), None, "another game")


@test
def only_proof_gets_in():
    d = P.empty()
    bad = {"mixed": dict(mixed=True), "warm": dict(warm=True), "a trial": dict(trial={"id": "t"}), "no verdict": dict(perf=None),
           "unknown": dict(perf={"state": "unknown"}), "before block 01": dict(perf={}), "docked half way": dict(varied=["screen"]),
           "no version": dict(build=None, v0=None)}
    for k, x in bad.items():
        eq(P.add(d, 7, {**rec(), **x}), False, k)
    for k, c in {"before block 03": dict(where=None), "no screen": dict(where=where(screen=None)), "graphics": dict(gfx={"state": "unknown"}),
                 "limit": dict(power={"source": "steam", "limit": None, "pending": False}, watts_on=None)}.items():
        eq(P.add(d, 7, rec(**c)), False, k)
    for x in (None, [], "x", {}):
        eq(P.add(d, 7, x), False, str(x))
    eq(d, P.empty())


@test
def once_each_bounded_and_with_its_best():
    d = P.empty()
    for n in range(1, 21):
        P.add(d, 7, rec(n, w=10.0 if n == 2 else 9.0 if n == 3 else 12.0, state="unstable" if n == 3 else "met"))
    before = json.dumps(d)
    eq(P.add(d, 7, rec(20)), False, "adding it again")
    eq(json.dumps(d), before)
    (e,) = d["7"].values()
    eq((e["n"], e["met"], e["unstable"], len(e["samples"]), e["best"]["w"], e["best"]["at"]), (20, 19, 1, P.KEEP, 10.0, "2026-12-21 10:02"),
       "the older ones stay in the count and the best that held")
    eq(e["family"], {"version": "1", "device": "ally-x", "screen": "own", "size": [1920, 1080], "plugged": False, "goal": "bateria", "target": 46})
    for w in range(P.WAYS + 5):
        P.add(d, 7, rec(30 + w, power={"source": "steam", "limit": 20 + w, "pending": False}))
    eq((len(d["7"]), stood(d, rec())), (P.WAYS, None), "the ways not played for longest go")


@test
def the_order_is_the_one_played_not_the_clocks():
    d = P.empty()
    for n in (50, 51, 52, 53, 54, 55):
        P.add(d, 7, rec(n, "below"))
    for n in (1, 2):  # the clock went back: a trip, a wrong one at boot
        eq(P.add(d, 7, rec(n)), True)
    eq(stood(d, rec()), "meets")


@test
def made_again_from_the_history():
    rows = [rec(1), rec(2), rec(3, where=None), None, "x", {"fps": 1}]
    a, b = P.rebuild({"7": rows, "x": rows, "8": None}), P.rebuild({"7": rows})
    eq((a, stood(a, rec())), (b, "meets"))
    eq([P.add(copy.deepcopy(a), 7, r) for r in rows], [False] * 6, "twice is once")
    odd = {**P.empty(), "7": [], "8": {"x": None, "y": []}}
    eq((P.add(odd, 7, rec()), P.add(odd, 8, rec()), stood({**P.empty(), "7": []}, rec())), (True, True, None), "another shape")
    eq([P.readable(x) for x in (a, {}, None, [], {"_v": P.V + 1})], [True, False, False, False, False])
    old = copy.deepcopy(a)
    next(iter(old["7"].values()))["algo"] = 0
    eq(stood(old, rec()), None, "judged by other rules: measured again")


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
