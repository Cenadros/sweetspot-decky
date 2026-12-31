"""Balanced's exit of block 06, from made-up sessions to the choice (advisor/gains.py: measured, frontier, pick). Pure: nothing of the plugin calls it.
Usage: python3 tests/test_measured.py"""
import copy
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_gains import G, GOALS, NOT_NUMBERS, S, TOP, eq, performance, play  # noqa: E402
from advisor import identity  # noqa: E402

TESTS = []
STEPS = ("1", "2", "3")  # of one setting, with everything else the same: the one order of images there is without comparing settings
SETS = {v: {**TOP, S: v} for v in STEPS}
PRINT = {v: G.fingerprint(x) for v, x in SETS.items()}
IMAGES = {PRINT[v]: int(v) for v in STEPS}
TIME = itertools.count()


def test(f):
    TESTS.append(f)
    return f


def side(v, w, n=2, fps=66, **k):
    """n sessions with the shadows at v, at the FPS limit, and the watts that were measured. w: one for each, or all alike"""
    ws = w if isinstance(w, (list, tuple)) else [w] * n
    rows = play(SETS[v], len(ws), {}, base=fps, cap=60, **{"scene": "lake", **k})
    out = []
    for r, x in zip(rows, ws):  # (each at a minute of its own: play()'s come round again, and two at the same one would be the same session)
        t = next(TIME)
        out.append({**r, "w": x, "at": f"2026-{1 + t // 40320:02d}-{1 + t // 1440 % 28:02d} {t // 60 % 24:02d}:{t % 60:02d}"})
    return out


def now(**k):
    return G.context(side("3", 10, 1, **k)[0])


def made(rows, ctx=None, scene="lake", images=IMAGES):
    """Nothing given changes, and it's all JSON"""
    given = [rows, ctx or now(), images]
    before = copy.deepcopy(given)
    out = G.measured(rows, given[1], scene, images)
    eq(given, before, "what it's given stays as it was")
    eq(json.loads(json.dumps(out)), out)
    return out


def chosen(rows, **k):
    cands = made(rows, **k)["cands"]
    return ["".join(v for v in STEPS if got and PRINT[v] == got["print"]) for got in (G.pick(g, cands) for g in GOALS)]


def out_of(rows, **k):
    left = made(rows, **k)["left_out"]
    return {v: left[p] for v, p in PRINT.items() if p in left}


@test
def from_sessions_to_the_choice():
    rows = [*side("1", (10.1, 9.9)), *side("2", (10.4, 10.4)), *side("3", (12, 12.2))]
    got = made(rows)
    eq([[c["w"], c["metric"], round(c["noise"], 3), c["image"], c["holds"], len(c["ids"])] for c in got["cands"]],
       [[10, "apu_w", 0.3, 1, True, 2], [10.4, "apu_w", 0.312, 2, True, 2], [12.1, "apu_w", 0.363, 3, True, 2]])
    eq([got["left_out"], [c["image"] for c in G.frontier(got["cands"])]], [{}, [1, 2, 3]])
    eq(chosen(rows), ["1", "2", "3"], "the fewest watts, a step more for 4 %, and the best image")
    # one that another beats in both isn't in the frontier
    eq([c["image"] for c in G.frontier(made([*side("1", 10.8), *side("2", 10.4), *side("3", 12)])["cands"])], [2, 3])
    # the 5 %, all in all, to the hundredth
    eq([chosen([*side("1", 10), *side("2", w)])[1] for w in (10.5, 10.51)], ["2", "1"])
    eq(chosen([*side("1", 10), *side("2", 10.6), *side("3", 10.9)])[1], "1", "nor for two steps")
    # whichever set was played first
    for some in itertools.permutations([side("1", 10), side("2", 10.4), side("3", 12)]):
        eq(chosen(sum(some, [])), ["1", "2", "3"])
    eq([chosen([]), made([])], [["", "", ""], {"cands": [], "left_out": {}}])


@test
def the_noise_is_what_its_sessions_moved():
    calm, loud = side("1", 10), side("2", (10, 10.8))
    eq([round(c["noise"], 3) for c in made([*calm, *loud])["cands"]], [0.3, 0.8])
    eq(chosen([*calm, *loud]), ["1", "1", "2"], "10.4 W, and nobody can tell it from 11")
    eq(chosen([*side("1", (9.6, 10.4)), *side("2", 10.4)])[1], "1", "nor if it's the most efficient that moves")
    # the last three count: the middle one is its figure, and how far apart they were stays
    c = made(side("1", (20, 10, 10.6, 10.2)))["cands"][0]
    eq([c["w"], round(c["noise"], 3), len(c["ids"])], [10.2, 0.6, 3])


@test
def two_sessions_that_are_two():
    good = side("1", 10)
    one = side("2", 10.4, 1)
    eq([chosen([*good, *one]), out_of([*good, *one])], [["1"] * 3, {"2": "two_of_each"}])
    eq(out_of([*good, *one, copy.deepcopy(one[0])]), {"2": "two_of_each"}, "the same one twice is one")
    # one that says nothing is left out, and the rest count
    lost = [{**r, "perf": {"state": "unknown", "reasons": ["few_readings"]}} for r in side("2", 3, 1)]
    eq(chosen([*good, *side("2", 10.4), *lost]), ["1", "2", "2"])
    eq(out_of([*good, *one, *lost]), {"2": "two_of_each"})
    eq(out_of([*good, *lost, *lost]), {"2": "no_verdict"})
    # nobody knows its graphics: of no set
    blind = [{**r, **{c: {**r[c], "gfx": {"state": "unknown", "print": None}} for c in ("ctx0", "ctx1")}} for r in side("2", 3)]
    eq(made([*good, *blind]), made(good))
    # one name for two stories: nothing's concluded with it, though each set has two more; and the others go on
    a, b = side("2", 10.4, 3), side("3", 10.5, 3)
    b[0]["id"] = a[0]["id"] = identity.opened(identity.launch_of("boot", 1))
    eq([chosen([*good, *a, *b]), out_of([*good, *a, *b])], [["1"] * 3, {"2": "identity_conflict", "3": "identity_conflict"}])


@test
def only_the_processors_watts():
    good = side("1", 10)
    # the battery's drain and the limit change nothing, there or not
    for bat in (None, {"w": 3.0, "wh": 1}, {"w": 40.0}):
        got = [*good, *side("2", 10.4, bat=bat)]
        eq([[c["w"] for c in made(got)["cands"]], chosen(got)], [[10, 10.4], ["1", "2", "2"]], bat)
    # with none, it isn't measured: neither the limit nor the battery take their place
    for hole in ({"w": None}, {"apu_n": 0}, {"apu_n": None}):
        bad = side("2", 10.4, bat={"w": 5.0})
        bad[1] = {**bad[1], **hole}
        eq([chosen([*good, *bad]), out_of([*good, *bad])], [["1"] * 3, {"2": "no_watts"}], hole)
    # a limit that moved, or isn't the same one
    eq(out_of([*good, *side("2", 10.4, auto=True)]), {"2": "power_not_fixed"})
    eq(out_of([*good, *side("2", 5, limit=12)]), {"2": "context_differs"})


@test
def watts_that_cant_be_arent_measured():
    """Looked at one by one: the middle of 0 and 12 is a 6 that nobody measured, and the fewest."""
    good = side("1", 10)
    for bad in (0, 0.0, -0.0, -1, -0.001, *NOT_NUMBERS):
        for n in (2, 3):
            for at in range(n):
                ws = [12] * n
                ws[at] = bad
                rows = [*good, *side("2", ws)]
                got = G.measured(rows, now(), "lake", IMAGES)
                eq([[c["print"] for c in got["cands"]], got["left_out"]], [[PRINT["1"]], {PRINT["2"]: "no_watts"}], f"{bad!r}, {at + 1} of {n}")
                eq([G.pick(g, got["cands"])["w"] for g in GOALS], [10] * 3)
                # those before aren't brought back to make up for it
                got = G.measured([*good, *side("2", 12, 3), *rows[2:]], now(), "lake", IMAGES)
                eq(got["left_out"], {PRINT["2"]: "no_watts"}, f"{bad!r}, {at + 1} of {n}, with three before")
        # once it's no longer among the last ones, it says nothing
        eq(G.measured([*good, *side("2", [bad, 10.4, 10.4, 10.4])], now(), "lake", IMAGES)["left_out"], {}, repr(bad))
    # few watts are watts
    for n in (2, 3):
        got = made([*good, *side("2", 0.1, n)])
        eq([got["left_out"], [c["w"] for c in got["cands"]], chosen([*good, *side("2", 0.1, n)])], [{}, [10, 0.1], ["2"] * 3])


@test
def one_that_doesnt_hold_isnt_chosen():
    good, less = side("2", 10.4), side("1", 8, fps=50)
    eq([[c["holds"] for c in made([*less, *good])["cands"]], chosen([*less, *good])], [[False, True], ["2"] * 3], "fewer watts for falling short")
    # held in one and not in the other, or in one of three: not held for sure
    for falls in itertools.product((66, 50), repeat=3):
        rows = [r for f in falls for r in side("1", 8, 1, fps=f)]
        eq(chosen([*rows, *good])[0], "1" if 50 not in falls else "2", falls)
    # nobody saw how smooth it was, or it wasn't
    for state, holds in (("reached", None), ("unstable", False)):
        for n in (1, 2):
            rows = side("1", 8)
            for r in rows[:n]:
                r["perf"] = {**r["perf"], "state": state}
            eq([made(rows)["cands"][0]["holds"], chosen([*rows, *good])], [holds, ["2"] * 3], f"{state} in {n}")
    shaky = [{**r, "perf": performance.judge([[60, 10, 8, 300 + 60 * k, "gamescope"] for k in range(12)], 60, 0, None, 60)} for r in side("1", 8)]
    eq(chosen([*shaky, *good]), ["2"] * 3, "by the plugin's own verdict")
    eq(chosen(less), [""] * 3, "with none that holds, none")


@test
def another_version_starts_again():
    old = [*side("1", 10), *side("2", 10.4)]
    new = now(build="2")
    eq([chosen(old, ctx=new), out_of(old, ctx=new)], [[""] * 3, {"1": "context_differs", "2": "context_differs"}])
    one = side("1", 10, 1, build="2")
    eq(out_of([*old, *one], ctx=new), {"1": "two_of_each", "2": "context_differs"}, "one here and two there aren't three")
    seen = [*old, *side("1", 11, build="2"), *side("2", 11.2, build="2")]
    eq([[c["w"] for c in made(seen, ctx=new)["cands"]], chosen(seen, ctx=new)], [[11, 11.2], ["1", "2", "2"]], "seen again there, by what it takes there")
    eq(chosen(seen), ["1", "2", "2"], "and the version before, by its own")
    eq([c["w"] for c in made(seen)["cands"]], [10, 10.4])


@test
def one_same_way_of_playing_and_one_place():
    good = side("1", 10)
    for k in ({"screen": "external"}, {"size": [1280, 720]}, {"target": 50}, {"fg": "off"}):
        eq([chosen([*good, *side("2", 10.4, **k)]), out_of([*good, *side("2", 10.4, **k)])["2"]], [["1"] * 3, "context_differs"], k)
    # another place, or none said, on either side
    for place in ("cave", None):
        eq([chosen([*good, *side("2", 10.4, scene=place)]), out_of([*good, *side("2", 10.4, scene=place)])], [["1"] * 3, {"2": "scene_differs"}], place)
    eq([out_of(x, scene=None) for x in (good, side("1", 10, scene=None))], [{"1": "scene_differs"}] * 2, "nor is no place one same place")
    # a resolution nobody knows
    odd = {"size": None}
    eq(out_of([*side("1", 10, **odd), *side("2", 10.4, **odd)], ctx=now(**odd)), {"1": "resolution_unknown", "2": "resolution_unknown"})
    eq(G.measured(good, None, "lake", IMAGES), {"cands": [], "left_out": {PRINT["1"]: "context_differs"}}, "nobody knows how it's played now")


@test
def the_image_is_said_and_never_worked_out():
    rows = [*side("1", 10), *side("2", 10.4)]
    for x in (None, True, "2", float("nan"), float("inf")):
        got = G.measured(rows, now(), "lake", {**IMAGES, PRINT["2"]: x})
        eq([got["left_out"], [G.pick(g, got["cands"])["image"] for g in GOALS]], [{PRINT["2"]: "image_unknown"}, [1] * 3], repr(x))
    eq(out_of(rows, images={}), {"1": "image_unknown", "2": "image_unknown"})
    # two settings lowered once each: nothing says which one looks better, and it isn't a tie nor a choice
    other = {**TOP, "Reflections": "2", "Reflections2": "2"}
    odd = [{**r, "w": 9} for r in play(other, 2, {}, base=66, cap=60, scene="lake")]
    got = made([*rows, *odd])
    eq([got["left_out"], len(got["cands"])], [{G.fingerprint(other): "image_unknown"}, 2])


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, e)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
