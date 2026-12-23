"""What each setting is worth (advisor/gains.py, plan block 06): made-up games, where what each setting costs is known, played by a
simulator. Pure. Usage: python3 tests/test_gains.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
from advisor import gains as G, performance  # noqa: E402

TESTS = []
FOUR = {"kind": "scale", "order": ["0", "1", "2", "3"], "labels": {}, "source": "profile"}
S, R, T = "Shadows", "Reflections", "Textures"
ROWS = [{"key": S, "category": "shadows", "scale": FOUR}, {"key": R, "category": "reflections", "scale": FOUR, "also": ["Reflections2"]}, {"key": T, "category": "textures", "scale": FOUR}]
TOP = {S: "3", R: "3", "Reflections2": "3", T: "2"}


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


WOBBLE = (0.0, 0.4, -0.4, 0.2, -0.2, 0.3)


def play(values, n, costs, target=60, base=40.0, cap=None, scene=None, i0=0, **over):
    """n sessions of a made-up game: each step a setting is lowered gives costs[setting] FPS (capped, that many tenths of a watt)."""
    out = []
    for i in range(i0, i0 + n):
        raw = base + sum((3 - int(values[k])) * c for k, c in costs.items()) + WOBBLE[i % 6]
        fps = round(min(raw, cap or 999), 1)
        w = round(15 - (max(0, raw - cap) * 0.2 if cap else 0) + WOBBLE[(i + 1) % 6] * 0.2, 2)
        low = round(fps * 0.9, 1)
        shown = [[fps, low, None, 300 + 60 * k, "gamescope"] for k in range(12)]
        ctx = {"goal": "equilibrado", "target": target, "fps_limit": {"value": cap}, "plugged": False, "power": {"source": "steam", "limit": over.get("limit", 15), "auto": False},
               "where": {"device": "rog_ally_x", "screen": over.get("screen", "own"), "size": over.get("size", [1920, 1080])}, "version": over.get("build", "1"),
               "gfx": {"state": "confirmed", "print": G.fingerprint(values), "at_goal": True}, **({"fg": over["fg"]} if over.get("fg") else {})}
        out.append({"min": 20, "fps": fps, "fps_n": 40, "target": target, "w": w, "apu_n": 40, "temp": 70 + over.get("hot", 0), "build": over.get("build", "1"), "ctx0": ctx, "ctx1": ctx,
                    "perf": performance.judge(shown, target, 0, None, cap), "bat": over.get("bat"), **({"trial": {"scene": scene}} if scene else {})})
    return out


NOTHING, CLEAR = 0.0, 5.0
GAME = {S: NOTHING, R: CLEAR}


def try_(values, exp, costs, n=2, **k):
    return G.compare(play(values, 2, costs, **k), play(exp["values"], n, costs, i0=2, **k))


@test
def shadows_that_give_nothing_and_reflections_that_do():
    ctx = G.context(play(TOP, 1, GAME)[0])
    notes, values = {}, dict(TOP)
    first = G.propose(ROWS, values, notes, ctx, limit=15)
    eq([first["key"], first["from"], first["to"], first["steps"], first["hypothesis"], first["limit"]], [S, "3", "2", 1, "cost", 15], "nobody knows yet: the usual order")
    eq({k for k in values if first["values"][k] != values[k]}, {S}, "one setting, and nothing else")
    res = try_(values, first, GAME)
    eq([res["state"], res["fps"]["way"], res["confidence"]], ["same", 0, "weak"])
    eq(G.after(first, res, values), {"do": "back", "values": TOP, "why": "noise"}, "it gives nothing for what it takes from the image")
    notes = G.conclude(notes, first, res, ctx)
    second = G.propose(ROWS, values, notes, ctx)
    eq([second["key"], second["keys"]], [R, [R, "Reflections2"]], "the next, with the key its engine keeps with it")
    eq({k for k in values if second["values"][k] != values[k]}, {R, "Reflections2"})
    res = try_(values, second, GAME)
    eq([res["state"], res["why"], res["fps"]["way"]], ["better", "fps", 1])
    eq(G.after(second, res, values)["do"], "keep")
    notes = G.conclude(notes, second, res, ctx)
    # from now on, in this context, reflections come first; and shadows aren't proposed again for nothing
    fresh = {S: "3", R: "2", "Reflections2": "2", T: "1"}
    eq([G.propose(ROWS, fresh, notes, ctx)[k] for k in ("key", "hypothesis")], [R, "gave"])
    eq(G.propose(ROWS, {**fresh, R: "0", "Reflections2": "0"}, notes, ctx)["key"], T, "with none left to lower, not the shadows")
    # the player's own aren't touched, by either of its keys
    for mine in (R, "Reflections2"):
        eq(G.propose(ROWS, fresh, notes, ctx, fixed=[mine])["key"], T, mine)
    eq(G.propose(ROWS, fresh, notes, ctx, fixed=[R, T]), None)
    # another context doesn't know of it
    for k, v in {"screen": "external", "limit": 20, "size": [1280, 720], "fg": "off"}.items():
        eq(G.propose(ROWS, fresh, notes, G.context(play(TOP, 1, GAME, **{k: v})[0]))["key"], S, k)


@test
def another_version_of_the_game_forgets_till_it_is_seen_again():
    old, new = (G.context(play(TOP, 1, GAME, build=b)[0]) for b in "12")
    notes = {}
    for key, state in ((S, "same"), (R, "better")):
        e = next(x for x in (G.propose([r], TOP, {}, old) for r in ROWS) if x["key"] == key)
        notes = G.conclude(notes, e, try_(TOP, e, GAME), old)
        eq(notes[G.key_of(old)]["keys"][key]["state"], state)
    x = G.propose(ROWS, TOP, notes, new)
    eq([x["key"], x["hypothesis"]], [R, "gave_before"], "worth seeing first, and told as something to see")
    # it gives nothing any more: in the new version that's what counts
    flat = {S: NOTHING, R: NOTHING}
    after = G.conclude(notes, x, try_(TOP, x, flat, build="2"), new)
    here = after[G.key_of(new)]
    eq([here["build"], here["keys"][R]["state"], sorted(here["before"])], ["2", "same", [R, S]])
    eq(G.propose(ROWS, TOP, after, new)["key"], T, "nor does it come first; and what gave nothing before comes last")
    eq(G.propose(ROWS[:2], TOP, after, new)["key"], S, "though it may be seen again")
    eq(notes[G.key_of(old)]["build"], "1", "the ones given aren't changed")


@test
def sessions_that_dont_agree_ask_for_another():
    e = G.propose(ROWS, TOP, {}, G.context(play(TOP, 1, GAME)[0]))
    ref, up, flat = play(TOP, 2, GAME), play({**TOP, S: "2"}, 1, {S: 5.0}, i0=2), play({**TOP, S: "2"}, 3, GAME, i0=3)
    r = G.compare(ref, [*up, flat[0]])
    eq([r["state"], r["why"], r["candidate"]], ["need_more", "they_disagree", 1])
    eq(G.after(e, r, TOP)["do"], "wait")
    eq(G.compare(ref, [*up, flat[0], flat[1]])["state"], "unclear", "nor with a third")
    eq(G.compare(ref, [*up, *flat])["state"], "same", "the last three agree")
    for a, b, want in ((1, 2, [1, 0]), (2, 1, [0, 1]), (0, 0, [2, 2])):
        r = G.compare(play(TOP, a, GAME), play(e["values"], b, GAME))
        eq([r["state"], r["reference"], r["candidate"]], ["need_more", *want])


@test
def at_the_fps_limit_only_the_watts_say_it():
    low = {S: "3", R: "1", "Reflections2": "1", T: "2"}
    r = G.compare(play(TOP, 2, GAME, base=62, cap=60), play(low, 2, GAME, base=62, cap=60, i0=2))
    eq([r["state"], r["why"], r["capped"], r["fps"]["way"], r["w"]["way"]], ["better", "w", True, 0, -1])
    flat = G.compare(play(TOP, 2, GAME, base=62, cap=60), play({**TOP, S: "1"}, 2, GAME, base=62, cap=60, i0=2))
    eq([flat["state"], flat["capped"]], ["same", True])
    dark = [{**x, "w": None, "apu_n": 0} for x in play(low, 2, GAME, base=62, cap=60, i0=2)]
    r = G.compare(play(TOP, 2, GAME, base=62, cap=60), dark)
    eq([r["state"], r["why"], "w" in r], ["unclear", "capped", False], "with no watts, no gain is made up")
    # the battery's drain is no watts
    r = G.compare(play(TOP, 2, GAME, base=62, cap=60, bat=20), [{**x, "bat": 5} for x in dark])
    eq([r["state"], "bat" in r], ["unclear", False])


@test
def what_makes_it_worse_goes_back_and_isnt_tried_again():
    ctx = G.context(play(TOP, 1, GAME)[0])
    start = {**TOP, R: "2", "Reflections2": "2"}
    up = G.propose(ROWS, start, {}, ctx, dir="up")
    eq([up["key"], up["to"]], [R, "3"], "the cheapest to run first, and never the textures")
    bad = G.compare(play(start, 2, GAME, base=56), play(up["values"], 2, GAME, base=56, i0=2))
    eq([bad["state"], bad["why"]], ["worse", "holds_less"])
    eq(G.after(up, bad, start), {"do": "back", "values": start, "why": "holds_less"})
    notes = G.conclude({}, up, bad, ctx)
    eq(G.propose(ROWS, start, notes, ctx, dir="up"), None, "A → B → A: neither again")
    down = G.propose(ROWS, up["values"], notes, ctx, dir="down")
    assert G.fingerprint(down["values"]) != up["reference"], down
    free = G.compare(play(start, 2, {}, base=62), play(up["values"], 2, {}, base=62, i0=2))
    eq(G.after(up, free, start), {"do": "keep", "values": up["values"], "why": "no_cost"}, "more image, and nothing against it")


@test
def only_the_graphics_may_differ():
    a, b = play(TOP, 2, GAME), {**TOP, S: "2"}
    for k, v in {"limit": 13, "build": "2", "screen": "external", "size": [1280, 720], "fg": "off"}.items():
        r = G.compare(a, play(b, 2, GAME, **{k: v}))
        eq([r["state"], r["why"]], ["incomparable", "context_differs"], k)
    for k, v in {"fg": "on", "limit": None}.items():
        eq(G.compare(a, play(b, 2, GAME, **{k: v}))["why"], "context_unknown", k)
    unread = [{**x, "perf": {"state": "unknown", "reasons": ["few_readings"]}} for x in play(b, 2, GAME)]
    eq(G.compare(a, unread)["why"], "no_verdict")
    eq(G.conclude({}, G.propose(ROWS, TOP, {}, G.context(a[0])), {"state": "incomparable", "why": "x"}, G.context(a[0])), {}, "nothing is noted of it")


@test
def the_same_scene_is_stronger_than_wherever_it_was_played():
    e = {**TOP, R: "2", "Reflections2": "2"}

    def conf(s1, s2, **k):
        return G.compare(play(TOP, 2, GAME, scene=s1, **k), play(e, 2, GAME, scene=s2, i0=2, **k))["confidence"]
    eq([conf("harbour", "harbour"), conf("harbour", "forest"), conf(None, None), conf("harbour", None), conf("harbour", "harbour", size=None)], ["strong", "weak", "weak", "weak", "weak"])


@test
def the_noise_is_what_playing_the_same_twice_gives():
    eq(G.noise("fps", [60, 60.5]), 0.03 * 60.25)
    eq(G.noise("fps", [50, 60], [55, 56]), 10)
    eq([G.noise("w", [5, 5.1]), G.noise("temp", [70, 71])], [0.3, 2.0])
    eq(G.noise("w", [], [5]), None)
    wild = [*play(TOP, 1, GAME), *play(TOP, 1, GAME, base=48)]
    eq(G.compare(wild, play({**TOP, R: "2"}, 2, GAME, i0=2))["fps"]["way"], 0, "a gain smaller than what it moves by itself isn't one")


@test
def balanced_takes_a_step_of_image_for_a_little_more():
    def c(w, image, holds=True, noise=0.3):
        return {"w": w, "image": image, "holds": holds, "noise": noise}
    cands = [c(10, 1), c(10.4, 2), c(12, 3), c(11, 1), c(9, 0, holds=False), c(13, 2)]
    eq([x["w"] for x in G.frontier(cands)], [10, 10.4, 12], "none that another beats in both, nor one that doesn't hold")
    eq([G.pick(g, cands)["w"] for g in ("bateria", "equilibrado", "calidad")], [10, 10.4, 12])
    eq(G.pick("equilibrado", [c(10, 1), c(10.8, 2)])["w"], 10, "8 % for one step is too much")
    eq(G.pick("equilibrado", [c(5, 1), c(5.29, 2)])["w"], 5.29, "nor is it more, under the noise")
    eq(G.pick("equilibrado", [c(10, 1), c(10.2, 3)])["w"], 10, "one step, not two")
    eq([G.pick("calidad", []), G.pick("bateria", [{"w": None, "image": 1, "holds": True}])], [None, None], "not measured isn't free")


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
