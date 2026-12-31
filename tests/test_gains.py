"""What each setting is worth (advisor/gains.py, plan block 06): made-up games, where what each setting costs is known, played by a
simulator. Pure. Usage: python3 tests/test_gains.py"""
import json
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


MINUTE = __import__("itertools").count()


def play(values, n, costs, target=60, base=40.0, cap=None, scene=None, i0=0, **over):
    """n sessions of a made-up game: each step a setting is lowered gives costs[setting] FPS (capped, that many tenths of a watt)."""
    out = []
    for i in range(i0, i0 + n):
        raw = base + sum((3 - int(values[k])) * c for k, c in costs.items()) + WOBBLE[i % 6]
        fps = round(min(raw, cap or 999), 1)
        w = round(15 - (max(0, raw - cap) * 0.2 if cap else 0) + WOBBLE[(i + 1) % 6] * 0.2, 2)
        low = round(fps * 0.9, 1)
        shown = [[fps, low, None, 300 + 60 * k, "gamescope"] for k in range(12)]
        ctx = {"goal": "equilibrado", "target": target, "fps_limit": {"value": cap}, "plugged": False, "power": {"source": over.get("source", "steam"), "limit": over.get("limit", 15), "auto": over.get("auto", False)},
               "where": {"device": "rog_ally_x", "screen": over.get("screen", "own"), "size": over.get("size", [1920, 1080])}, "version": over.get("build", "1"),
               "gfx": {"state": "confirmed", "print": G.fingerprint(values), "at_goal": True}, **({"fg": over["fg"]} if over.get("fg") else {})}
        out.append({"at": f"2026-12-{1 + i % 28:02d} {over.get('hour', 10)}:{next(MINUTE) % 60:02d}", "min": 20, "fps": fps, "fps_n": 40, "target": target, "w": w, "apu_n": 40, "temp": 70 + over.get("hot", 0), "build": over.get("build", "1"), "ctx0": ctx, "ctx1": ctx,
                    "perf": performance.judge(shown, target, 0, None, cap), "bat": over.get("bat"), **({"trial": {"scene": scene}} if scene else {})})
    return out


NOTHING, CLEAR = 0.0, 5.0
GAME = {S: NOTHING, R: CLEAR}


def try_(values, exp, costs, n=2, scene="lake", **k):
    """Tried in one same place, as the player said: strong. scene=None: wherever it was played."""
    k["scene"] = scene
    return G.compare(play(values, 2, costs, **k), play(exp["values"], n, costs, i0=2, **k))


@test
def shadows_that_give_nothing_and_reflections_that_do():
    ctx = G.context(play(TOP, 1, GAME)[0])
    notes, values = {}, dict(TOP)
    first = G.propose(ROWS, values, notes, ctx, limit=15)
    eq([first["key"], first["from"], first["to"], first["steps"], first["hypothesis"], first["limit"]], [S, "3", "2", 1, "cost", 15], "nobody knows yet: the usual order")
    eq({k for k in values if first["values"][k] != values[k]}, {S}, "one setting, and nothing else")
    res = try_(values, first, GAME)
    eq([res["state"], res["fps"]["way"], res["confidence"]], ["same", 0, "strong"])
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
        eq([x["state"] for x in notes[G.key_of(old)]["keys"][key].values()], [state])
    x = G.propose(ROWS, TOP, notes, new)
    eq([x["key"], x["hypothesis"]], [S, "cost"], "the usual order: nothing's been seen in this one")
    x = G.propose(ROWS[1:], TOP, notes, new)
    eq([x["key"], x["hypothesis"]], [R, "gave_before"], "when it comes, it's told as something to see")
    # it gives nothing any more: in the new version that's what counts
    flat = {S: NOTHING, R: NOTHING}
    after = G.conclude(notes, x, try_(TOP, x, flat, build="2"), new)
    here = after[G.key_of(new)]
    eq([here["build"], here["keys"][R]["down:3>2"]["state"], sorted(here["before"])], ["2", "same", [R, S]])
    eq(G.propose(ROWS, TOP, after, new)["key"], S, "what gave nothing before is in its usual place")
    eq(G.propose(ROWS[1:], TOP, after, new)["key"], T, "and what gave nothing in this one doesn't come")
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
    fell = G.compare(play(TOP, 2, GAME, base=62, cap=60), [*play(low, 1, GAME, base=62, cap=60, i0=2), *play(low, 1, {}, base=50, cap=60, i0=3)])
    eq([fell["state"], fell["candidate"], fell["capped"]], ["need_more", 1, False], "one of them fell under the limit: that's something to see")
    fell = G.compare(play(TOP, 2, GAME, base=62, cap=60), play(low, 2, {}, base=50, cap=60, i0=2))
    eq([fell["state"], fell["why"]], ["worse", "holds_less"])
    odd = [{**x, "w": w} for x, w in zip(play({**TOP, S: "1"}, 2, GAME, base=62, cap=60, i0=2), (14.4, 12.0))]
    eq([G.compare(play(TOP, 2, GAME, base=62, cap=60), odd)[k] for k in ("state", "candidate")], ["need_more", 1], "with nothing in the FPS, the watts have to agree")
    # the battery's drain is no watts
    r = G.compare(play(TOP, 2, GAME, base=62, cap=60, bat=20), [{**x, "bat": 5} for x in dark])
    eq([r["state"], "bat" in r], ["unclear", False])


@test
def what_makes_it_worse_goes_back_and_isnt_tried_again():
    ctx = G.context(play(TOP, 1, GAME)[0])
    start = {**TOP, R: "2", "Reflections2": "2"}
    up = G.propose(ROWS, start, {}, ctx, dir="up")
    eq([up["key"], up["to"]], [R, "3"], "the cheapest to run first, and never the textures")
    bad = G.compare(play(start, 2, GAME, base=56, scene="lake"), play(up["values"], 2, GAME, base=56, i0=2, scene="lake"))
    eq([bad["state"], bad["why"]], ["worse", "holds_less"])
    eq(G.after(up, bad, start), {"do": "back", "values": start, "why": "holds_less"})
    notes = G.conclude({}, up, bad, ctx)
    eq(G.propose(ROWS, start, notes, ctx, dir="up"), None, "A → B → A: neither again")
    down = G.propose(ROWS, up["values"], notes, ctx, dir="down")
    assert G.fingerprint(down["values"]) != up["reference"], down
    free = G.compare(play(start, 2, {}, base=62, scene="lake"), play(up["values"], 2, {}, base=62, i0=2, scene="lake"))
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
    r = G.compare(wild, play({**TOP, R: "2"}, 2, GAME, i0=2))
    eq([r["state"], r["reference"], r["candidate"], r["fps"]["way"]], ["need_more", 1, 0, 0], "a gain smaller than what it moves by itself isn't one, and it's the reference that isn't settled")


@test
def balanced_takes_a_step_of_image_for_a_little_more():
    def c(w, image, holds=True, noise=0.3):
        return {"w": w, "image": image, "holds": holds, "noise": noise}
    cands = [c(10, 1), c(10.4, 2), c(12, 3), c(11, 1), c(9, 0, holds=False), c(13, 2)]
    eq([x["w"] for x in G.frontier(cands)], [10, 10.4, 12], "none that another beats in both, nor one that doesn't hold")
    eq([G.pick(g, cands)["w"] for g in ("bateria", "equilibrado", "calidad")], [10, 10.4, 12])
    eq(G.pick("equilibrado", [c(10, 1), c(10.8, 2)])["w"], 10, "8 % for one step is too much")
    # 5 % of the most efficient one, all in all: not for each step, nor from one to the next
    eq(G.pick("equilibrado", [c(10, 1), c(11, 3)])["w"], 10, "two steps don't allow 10 %")
    eq(G.pick("equilibrado", [c(10, 1), c(10.4, 2), c(10.8, 3), c(11.2, 4)])["w"], 10.4, "nor does each one start again")
    eq([G.pick("equilibrado", [c(10, 1), c(x, 3)])["w"] for x in (10.5, 10.51)], [10.5, 10])
    # nor does the noise make room for more: with more of it than that, nobody can tell
    eq([G.pick("equilibrado", [c(10, 1, noise=a), c(10.4, 2, noise=b)])["w"] for a, b in ((0.5, 0.5), (0.3, 0.6), (0.6, 0.3), (None, 0.3), (2, 2))], [10.4, 10, 10, 10, 10])
    eq(G.pick("equilibrado", [c(10, 1), c(10.8, 2, noise=1)])["w"], 10)
    eq(G.pick("equilibrado", [c(10, 1), c(10.4, 2, holds=False)])["w"], 10, "one that doesn't hold isn't an image to take")
    eq(G.pick("equilibrado", [c(10, 1), {**c(3, 5), "metric": "battery"}])["w"], 10, "another kind of watts isn't compared")
    eq(G.pick("equilibrado", [c(10, 1), c(10.4, 2), c(10.3, 3)])["w"], 10.3, "a better one never leads to a worse choice")
    base = [c(10, 1), c(10.4, 2)]
    for w in (9.8, 10, 10.1, 10.3, 10.4):  # wherever it falls: more image, for no more watts than what was taken
        got = G.pick("equilibrado", [*base, c(w, 3)])
        assert got["image"] >= 2 and got["w"] <= 10.4, (w, got)
    eq([G.pick("calidad", []), G.pick("bateria", [{"w": None, "image": 1, "holds": True}])], [None, None], "not measured isn't free")


GOALS = ("bateria", "equilibrado", "calidad")
NOT_NUMBERS = (None, True, "10", float("nan"), float("inf"), float("-inf"), 10 ** 400)


@test
def only_what_holds_for_sure_and_was_measured_is_chosen_from():
    good = {"w": 10, "image": 1, "noise": 0.3, "holds": True}
    better = {"w": 10.4, "image": 2, "noise": 0.3, "holds": True}
    bad = [{**better, "w": w} for w in (-1, 0, 0.0, -0.0, *NOT_NUMBERS)] + [{**better, "image": x} for x in NOT_NUMBERS]
    bad += [{**better, "holds": h} for h in ("false", "true", "", 1, 0, None, [1], False)] + [{**better, "w": 3, "metric": m} for m in ("battery", None)]
    bad += [{k: v for k, v in better.items() if k != gone} for gone in ("w", "image", "holds")]
    for x in bad:
        for cands in ([good, x], [x, good]):
            eq(G.frontier(cands), [good], x)
            eq([G.pick(g, cands) for g in GOALS], [good] * 3, x)
        eq([G.frontier([x]), *(G.pick(g, [x]) for g in GOALS)], [[], None, None, None], x)
    eq([G.frontier(bad), *(G.pick(g, bad) for g in GOALS)], [[], None, None, None], "none that will do")
    eq([G.pick(g, [good, better]) for g in GOALS], [good, better, better])
    eq([G.pick(g, [{**good, "w": 0.1, "image": x}])["image"] for g in GOALS for x in (0, -1)], [0, -1] * 3, "an image is only an order: any finite one, and any watts there are")


@test
def a_noise_that_cant_be_is_one_nobody_knows():
    good = {"w": 10, "image": 1, "noise": 0.3, "holds": True}
    better = {"w": 10.4, "image": 2, "noise": 0.3, "holds": True}
    for n in (-1, -0.001, *NOT_NUMBERS):
        for a, b in (({**good, "noise": n}, better), (good, {**better, "noise": n})):
            for cands in ([a, b], [b, a]):
                eq(G.frontier(cands), [a, b], f"{n}: it's still measured")
                eq([G.pick(g, cands) for g in GOALS], [a, a, b], n)
    none = {k: v for k, v in better.items() if k != "noise"}
    eq(G.pick("equilibrado", [good, none]), good)
    eq(G.pick("equilibrado", [{**good, "noise": 0}, {**better, "noise": 0}])["w"], 10.4, "none at all is known")


@test
def the_order_they_come_in_doesnt_choose():
    from itertools import permutations
    def c(w, image, noise=0.3, **more):
        return {"w": w, "image": image, "noise": noise, "holds": True, **more}
    for cands, front, picks in (
        ([c(10, 1), c(10.4, 2), c(12, 3), c(11, 1), c(9, 9, holds="false")], [(10, 1), (10.4, 2), (12, 3)], [(10, 1, 0.3), (10.4, 2, 0.3), (12, 3, 0.3)]),
        # the same watts and image twice: the one whose noise is known, and is less
        ([c(10, 1), c(10, 1, None), c(10, 1, -1), c(10.4, 2)], [(10, 1)] * 3 + [(10.4, 2)], [(10, 1, 0.3), (10.4, 2, 0.3), (10.4, 2, 0.3)]),
        ([c(10, 1), c(10.4, 2, 0.4), c(10.4, 2, 0.2), c(10.4, 2, 2)], [(10, 1)] + [(10.4, 2)] * 3, [(10, 1, 0.3), (10.4, 2, 0.2), (10.4, 2, 0.2)]),
        ([c(10, 1), c(10, 2), c(10.4, 2)], [(10, 2)], [(10, 2, 0.3)] * 3),
    ):
        for some in permutations(cands):
            before = [dict(x) for x in some]
            eq([(x["w"], x["image"]) for x in G.frontier(list(some))], front, some)
            eq([tuple(G.pick(g, list(some))[k] for k in ("w", "image", "noise")) for g in GOALS], picks, some)
            eq(list(some), before, "and they stay as they were")


@test
def each_side_is_one_set_of_graphics_and_not_the_same():
    e = {**TOP, R: "2", "Reflections2": "2"}
    a, b, other = play(TOP, 2, GAME), play(e, 2, GAME, i0=2), play({**TOP, S: "1"}, 1, GAME)
    eq([G.compare(x, y)["why"] for x, y in (([a[0], *other], b), (a, [b[0], *other]), (a, play(TOP, 2, GAME, i0=2)))], ["graphics_mixed", "graphics_mixed", "graphics_same"])
    want = (G.fingerprint(TOP), G.fingerprint(e))
    eq([G.compare(a, b, want)["state"], G.compare(a, play({**e, S: "1"}, 2, GAME, i0=2), want)["why"]], ["better", "graphics_other"], "two settings at once aren't the one proposed")


@test
def a_few_tenths_across_the_line_are_no_change():
    e, flat = {**TOP, S: "2"}, {}
    for one, two in ((58.6, 58.9), (58.9, 58.6)):
        x = G.compare(play(TOP, 2, flat, base=one), play(e, 2, flat, base=two, i0=2))
        eq([x["state"] in ("same", "need_more"), x["fps"]["way"]], [True, 0], f"{one} → {two} of 60: neither better nor worse")
    level = [{**v, "perf": {**v["perf"], "state": "met"}} for v in play(e, 2, flat, base=58.6, i0=2)]
    eq(G.compare(play(TOP, 2, flat, base=58.9), level)["state"], "same")


@test
def more_image_isnt_kept_if_the_target_isnt_held_any_more():
    ctx, start = G.context(play(TOP, 1, GAME)[0]), {**TOP, R: "2", "Reflections2": "2"}
    up = G.propose(ROWS, start, {}, ctx, dir="up")
    for one, two, do, why in ((59.2, 58.2, "back", "target_lost"), (62, 61.5, "keep", "no_cost")):
        x = G.compare(play(start, 2, {}, base=one, scene="lake"), play(up["values"], 2, {}, base=two, i0=2, scene="lake"))
        eq([x["state"], G.after(up, x, start)["do"], G.after(up, x, start)["why"]], ["same", do, why], f"{one} → {two}")


@test
def what_is_never_clear_is_left_after_two_tries():
    ctx, notes, n = G.context(play(TOP, 1, GAME)[0]), {}, 0
    while n < 9 and (e := G.propose(ROWS[:1], TOP, notes, ctx)):
        notes, n = G.conclude(notes, e, {"state": "unclear", "why": "capped", "confidence": "strong"}, ctx), n + 1
    eq(n, 2)
    new = [*ctx[:G.VERSION], "2", *ctx[G.VERSION + 1:]]
    assert G.propose(ROWS[:1], TOP, notes, new), "another version is another matter"


@test
def it_asks_the_side_that_isnt_settled():
    e, flat = {**TOP, S: "2"}, {}
    odd, sure = [*play(TOP, 1, flat, base=50), *play(TOP, 1, flat, base=60)], play(e, 3, flat, base=60, i0=2)
    x = G.compare(odd, sure[:2])
    eq([x["state"], x["reference"], x["candidate"]], ["need_more", 1, 0])
    eq(G.compare(odd, sure)["reference"], 1, "more of the other doesn't settle it")
    eq(G.compare([*odd, *play(TOP, 1, flat, base=50)], sure)["state"], "unclear")
    x = G.compare(odd, [*play(e, 1, flat, base=50), *play(e, 1, flat, base=60)])
    eq([x["state"], x["reference"] + x["candidate"] > 0], ["need_more", True])


@test
def one_step_known_doesnt_write_over_another():
    ctx = G.context(play(TOP, 1, GAME)[0])

    def said(state, w=1):
        return {"state": state, "why": "x", "confidence": "strong", "fps": {"delta": 5 * w, "rel": 0.1 * w, "way": w}}
    at = {n: {**TOP, R: str(n), "Reflections2": str(n)} for n in range(4)}
    one = [ROWS[1]]
    a = G.propose(one, at[3], {}, ctx)
    notes = G.conclude({}, a, said("better"), ctx)
    b = G.propose(one, at[2], notes, ctx)
    eq([b["from"], b["to"], b["hypothesis"]], ["2", "1", "gave"])
    notes = G.conclude(notes, b, said("same", 0), ctx)
    eq(sorted(notes[G.key_of(ctx)]["keys"][R]), ["down:2>1", "down:3>2"])
    eq(G.propose(one, {**at[3], S: "1"}, notes, ctx)["hypothesis"], "gave", "3 → 2 is as good as it was")
    eq(G.propose(one, {**at[2], S: "1"}, notes, ctx), None, "and 2 → 1 as useless")
    notes = G.conclude(notes, {**a, "dir": "up", "from": "2", "to": "3"}, said("worse", -1), ctx)
    eq(G.propose(one, {**at[3], S: "1"}, notes, ctx)["hypothesis"], "gave", "raising it made it worse: lowering it is still good")
    dim = G.conclude({}, G.propose(ROWS[:1], TOP, {}, ctx), {"state": "unclear", "why": "capped", "confidence": "strong"}, ctx)
    eq([G.propose(ROWS, TOP, dim, ctx)["key"], G.propose(ROWS[:1], TOP, dim, ctx)["key"]], [R, S], "not clear: behind the others, and not ruled out")
    big = {S: {"down:3>2": {**said("better"), "fps": {}, "w": {"delta": -3, "rel": -0.02, "way": -1}}}, R: {"down:3>2": {**said("better"), "fps": {"delta": 2, "rel": 0.05, "way": 1}}}}
    eq(G.propose(ROWS, {**TOP, T: "1"}, {G.key_of(ctx): {"build": "1", "keys": big, "seen": {}}}, ctx)["key"], R, "5 % of FPS before 2 % of watts, though it's 2 against 3")


@test
def it_never_goes_round_in_circles():
    ctx, costs = G.context(play(TOP, 1, GAME)[0]), {S: 5.0, R: 5.0}
    values, notes, been = dict(TOP), {}, [G.fingerprint(TOP)]
    for i in range(20):  # whichever way it's asked to go
        e = G.propose(ROWS, values, notes, ctx, dir="down" if i % 2 == 0 else "up")
        if not e:
            continue
        assert e["config"] not in been, (i, e["key"], e["from"], e["to"])
        been.append(e["config"])
        res = try_(values, e, costs)
        notes, values = G.conclude(notes, e, res, ctx), G.after(e, res, values)["values"]
    assert len(been) > 3, been


@test
def a_shortcut_forgets_too():
    old, new = ([None, *G.context(play(TOP, 1, GAME, build=b)[0])[1:]] for b in "12")
    e = G.propose(ROWS[1:2], TOP, {}, old)
    notes = G.conclude({}, e, {"state": "better", "why": "fps", "confidence": "strong", "fps": {"delta": 5, "rel": 0.1, "way": 1}}, old)
    eq([[x["key"], x["hypothesis"]] for x in (G.propose(rows, {**TOP, T: "1"}, notes, c) for rows, c in ((ROWS, old), (ROWS, new), (ROWS[1:2], new)))], [[R, "gave"], [S, "cost"], [R, "gave_before"]])


@test
def what_isnt_moved():
    ctx = G.context(play(TOP, 1, GAME)[0])
    eq(G.propose(ROWS[1:2], {**TOP, "Reflections2": "1"}, {}, ctx), None, "two places that don't agree: lowering one would raise the other")
    eq(G.propose([{"key": "Upscaler", "category": None, "scale": FOUR}], {"Upscaler": "2"}, {}, ctx), None, "of no known kind")
    fg = {"kind": "scale", "order": ["0", "1", "2"], "labels": {}, "source": "profile", "texts": {"0": "Off", "1": "On", "2": "On + Frame Generation"}}
    for v, d in (("1", "up"), ("2", "down")):
        eq(G.propose([{"key": "Post", "category": "post", "scale": fg}], {"Post": v}, {}, ctx, dir=d), None, "nor in or out of frame generation")
    eq(G.propose([{"key": "Post", "category": "post", "scale": fg}], {"Post": "1"}, {}, ctx)["to"], "0")


@test
def a_session_that_says_nothing_doesnt_spoil_the_rest():
    e = {**TOP, R: "2", "Reflections2": "2"}
    dud = {**play(e, 1, GAME)[0], "perf": {"state": "unknown", "reasons": ["few_readings"]}}
    x = G.compare(play(TOP, 2, GAME), [*play(e, 2, GAME, i0=2), dud])
    eq([x["state"], x["left_out"], x["sessions"]], ["better", 1, [2, 2]])
    x = G.compare(play(TOP, 2, GAME), [play(e, 1, GAME)[0], dud])
    eq([x["state"], x["candidate"], x["left_out"]], ["need_more", 1, 1])


@test
def saving_power_is_no_improvement_if_the_target_is_lost():
    v, ctx = {**TOP, S: "2"}, G.context(play(TOP, 1, GAME)[0])
    up = G.propose(ROWS[:1], v, {}, ctx, dir="up")
    a, b = play(v, 2, GAME, base=59.4, scene="lake"), [{**x, "w": 10} for x in play(TOP, 2, GAME, base=58.2, scene="lake")]
    x = G.compare(a, b)
    eq([x["state"], x["why"], x["held"], x["fps"]["way"], x["w"]["way"]], ["unclear", "target_lost", [3, 0], 0, -1], "held in both, and in neither")
    eq(G.after(up, x, v), {"do": "back", "values": v, "why": "target_lost"})
    notes = G.conclude({}, up, x, ctx)
    eq([s["state"] for s in notes[G.key_of(ctx)]["keys"][S].values()], ["unclear"], "nor is it remembered as one")
    down = {**up, "dir": "down"}
    eq(G.after(down, x, v)["do"], "back")
    # another measure's gain is no better: smoother lows, and the target gone
    low = [{**r, "perf": {**r["perf"], "low": r["perf"]["low"] + 6}} for r in b]
    eq([G.compare(a, low)[k] for k in ("state", "why")], ["unclear", "target_lost"])
    # held in one session and not in the other: it's seen again, and then it's known or it isn't
    one = [b[0], {**play(TOP, 1, GAME, base=59.4, scene="lake", i0=3)[0], "w": 10}]
    x = G.compare(a, one)
    eq([x["state"], x["why"], x["reference"], x["candidate"]], ["need_more", "target_doubtful", 0, 1])
    third = {**play(TOP, 1, GAME, base=59.4, scene="lake", i0=5)[0], "w": 10}
    eq([G.compare(a, [*one, third])[k] for k in ("state", "why")], ["unclear", "target_doubtful"])
    eq(G.compare(a, [one[1], third])["state"], "better", "held in both: then it is")
    x = G.compare([a[0], play(v, 1, GAME, base=58.2, scene="lake", i0=3)[0]], b)
    eq([x["state"], x["why"], x["reference"], x["candidate"]], ["need_more", "target_doubtful", 1, 0], "it's the reference that doesn't always hold")
    # with nothing else moving, and more image: one that loses it is seen again too, and it isn't kept on a doubt
    flat = {}
    ok, dip = play(TOP, 3, flat, base=59.4, i0=3, scene="lake"), play(TOP, 1, flat, base=59, i0=2, scene="lake")
    x = G.compare(play(v, 2, flat, base=59.4, scene="lake"), [ok[0], *dip])
    eq([x["state"], x["why"], x["candidate"], G.after(up, x, v)["do"]], ["need_more", "target_doubtful", 1, "wait"])
    x = G.compare(play(v, 2, flat, base=59.4, scene="lake"), [ok[0], *dip, ok[1]])
    eq([x["state"], x["why"], G.after(up, x, v)["do"]], ["unclear", "target_doubtful", "back"], "one of three")
    eq(G.after(up, G.compare(play(v, 2, flat, base=59.4, scene="lake"), ok[:2]), v)["do"], "keep")
    # how smooth it was, not seen, isn't the target lost: and it's no improvement either
    rough = [{**s, "perf": {**s["perf"], "state": "reached"}} for s in play(TOP, 2, flat, base=66)]
    eq([G.compare(play(v, 2, flat, base=60), rough)[k] for k in ("state", "why")], ["unclear", "smoothness_unknown"])
    near = [{**s, "perf": {**s["perf"], "state": "reached"}} for s in play(TOP, 2, flat, base=60, scene="lake")]
    x = G.compare(play(v, 2, flat, base=60, scene="lake"), near)
    eq([x["state"], G.after(up, x, v)["why"]], ["same", "smoothness_unknown"])
    # by itself, with nothing else moving, a few tenths across the line are still no change
    eq([G.compare(a, play(TOP, 2, GAME, base=b_, scene="lake"))["state"] for b_ in (58.2, 58.4)], ["same", "need_more"], "both under it; one on each side")


def read_by(rows, who, low=0.9, hidden=5):
    """The same sessions, with their readings by one reader ("panel" is Power Control's), by both, or with one that came without its low. low: of the target.
    hidden: the lows of a reader that aren't comparable, noted in the record too, where nothing of this may look."""
    out = []
    for r in rows:
        f, lo = r["fps"], round(r["target"] * low, 1)
        raw = [[f, hidden if who == "panel" or who == "both" and i > 5 else lo, 8, 300 + 60 * i, "panel" if who == "panel" or who == "both" and i > 5 else "gamescope", 0] for i in range(12)]
        if who == "one missing":
            raw[4][1] = 0
        out.append({**r, "low": hidden, "perf": performance.judge(raw, r["target"], 0)})
    return out


@test
def another_reader_is_no_worse_nor_better():
    """Shadows that give nothing and reflections that do, at the target, and only who read each side changes: how smooth it was isn't known by both, and that's
    said as it is. Lows that couldn't be used count for nothing, nor take the reflections from being the ones worth it."""
    v, ctx = dict(TOP), G.context(play(TOP, 1, GAME)[0])
    shadows = G.propose(ROWS, v, {}, ctx)
    reflections = G.propose(ROWS, v, {}, ctx, fixed=[S])
    eq([shadows["key"], reflections["key"]], [S, R])
    def pair(exp, was, now, a=0.9, b=0.9, **k):
        return G.compare(read_by(play(v, 2, GAME, base=60, scene="lake"), was, a, **k), read_by(play(exp["values"], 2, GAME, base=60, scene="lake", i0=2), now, b, **k))
    said = lambda z: {k: x for k, x in z.items() if k != "ids"}  # noqa: E731
    readers = ("gamescope", "panel", "both", "one missing")
    for was in readers:
        for now in readers:
            x, y = pair(shadows, was, now), pair(reflections, was, now)
            eq([said(pair(e, was, now, hidden=h)) for e in (shadows, reflections) for h in (1, 60)], [said(x)] * 2 + [said(y)] * 2, f"{was}, {now}: whatever those lows were")
            known = {was, now} <= {"gamescope", "both"}
            eq(["low" in x, x["state"], "low" in y, y["fps"]["way"]], [known, "same", known, 1], f"{was}, {now}")
    # held smoothly for sure, and nobody saw it with the change: neither lost nor better. And it's the same the other way
    for was, now, a, b in (("gamescope", "panel", 0.9, 0.9), ("panel", "gamescope", 0.5, 0.5)):
        x = pair(reflections, was, now, a, b)
        eq([x["state"], x["why"], G.after(reflections, x, v)["why"]], ["unclear", "smoothness_unknown", "smoothness_unknown"], f"{was} {a}, {now} {b}")
    for was, now, a, b in (("panel", "gamescope", 0.9, 0.9), ("gamescope", "panel", 0.5, 0.5)):
        x = pair(reflections, was, now, a, b)
        eq([x["state"], x["why"], G.after(reflections, x, v)["do"]], ["better", "fps", "keep"], f"{was} {a}, {now} {b}: more FPS, and not that it holds it more")
    # one reader: what's seen is said
    eq([pair(reflections, "gamescope", "gamescope", a, b)[k] for a, b in ((0.9, 0.5), (0.5, 0.9)) for k in ("state", "why")], ["worse", "holds_less", "better", "holds_more"])
    lost = G.compare(read_by(play(v, 2, {}, base=59.4, scene="lake"), "panel"), read_by([{**r, "w": 10} for r in play({**TOP, S: "2"}, 2, {}, base=58.2, scene="lake")], "panel"))
    eq([lost["state"], lost["why"]], ["unclear", "target_lost"], "below the target is less, whoever read it")
    # more image: one that's known not to be smooth isn't kept, and it's said why
    up = {**shadows, "dir": "up"}
    x = pair(shadows, "panel", "gamescope", 0.5, 0.5)
    eq([x["state"], G.after(up, x, v)], ["same", {"do": "back", "values": v, "why": "target_not_held"}])


@test
def lows_that_fall_again_and_again_arent_hidden_by_one_nobody_read():
    """More FPS and worse lows, three sessions a side. One that Power Control read says nothing of the lows, and the others go on saying it."""
    v, ctx = dict(TOP), G.context(play(TOP, 1, GAME)[0])
    exp = G.propose(ROWS, v, {}, ctx, fixed=[S])
    def side(values, base, who, lows, i0, hidden):
        rows = play(values, len(who), {}, base=base, scene="lake", i0=i0)
        return [read_by([r], "panel" if w == "p" else "gamescope", x / 60, hidden)[0] for r, w, x in zip(rows, who, lows)]
    def pair(was, now, a=(59, 59, 59), b=(49, 49, 49), fps=69, hidden=5):
        return G.compare(side(v, 62, was, a, 0, hidden), side(exp["values"], fps, now, b, 3, hidden))
    says = lambda *k, **o: [pair(*k, **o)[x] for x in ("state", "why")]  # noqa: E731
    one, all_, bad = ("pgg", "gpg", "ggp"), "ggg", ["worse", "low"]
    eq(says(all_, all_), bad, "read in all of them")
    for was, now in [(a, b) for a in one for b in one] + [(a, all_) for a in one] + [(all_, b) for b in one]:
        for hidden in (1, 60):
            x = pair(was, now, hidden=hidden)
            eq([x["state"], x["why"], [x["low"][k] for k in ("from", "to", "way")], G.after(exp, x, v)["do"]], [*bad, [59, 49, -1], "back"], f"{was}, {now}: by the ones that were read, whatever the other said")
        # it doesn't fall: nothing's taken from the FPS
        x = pair(was, now, b=(59, 59, 59))
        eq([x["low"]["way"], x["state"] in ("better", "unclear"), x["why"] in ("fps", "target_doubtful")], [0, True, True], f"{was}, {now}")
        eq(x["state"], "unclear" if was == all_ else "better", f"{was}, {now}: as it was before")
        eq(pair(was, now, b=(57, 57, 57))["low"]["way"], 0, "less than the noise is no fall")
    # what isn't remembered as a gain isn't put first
    notes = G.conclude({}, exp, pair("pgg", "gpg"), ctx)
    eq(G.propose(ROWS, v, notes, ctx, fixed=[S, T]), None)
    # those that were read don't agree: nobody knows, and with room for one more it's asked for
    eq(says("pgg", "gpg", b=(49, 49, 59)), ["unclear", "they_disagree"])
    eq(says("pgg", "gpg", a=(59, 49, 59)), ["unclear", "they_disagree"])
    x = pair("pgg", "gg", b=(49, 59))
    eq([x["state"], x["why"], x["reference"], x["candidate"]], ["need_more", "they_disagree", 0, 1])
    # fewer than two of a side: it isn't known, and so neither lost nor told
    for was, now in (("ppp", all_), (all_, "ppp"), ("ppg", all_), (all_, "gpp"), ("gp", "pg"), ("ppp", "ppp")):
        x = pair(was, now)
        eq(["low" in x, x["state"] == "worse", x["fps"]["way"]], [False, False, 1], f"{was}, {now}")
    # and the same rule when they're better
    x = pair("pgg", "gpg", (49, 49, 49), (59, 59, 59), fps=62)
    eq([x["state"], x["why"], x["low"]["way"]], ["better", "low", 1])


@test
def the_power_has_to_stay_still():
    e = {**TOP, R: "2", "Reflections2": "2"}

    def of(change, **k):
        sides = []
        for vals, i in ((TOP, 0), (e, 2)):
            rs = play(vals, 2, GAME, scene="lake", i0=i, **k)
            for r in rs:
                r.update(change(r) or {})
            sides.append(rs)
        return [G.compare(*sides)[x] for x in ("state", "why")], G.power_fixed(sides[0][0]), sides[0][0]["fps"] is not None
    no = [["incomparable", "power_not_fixed"], False, True]
    eq(of(lambda r: None), (["better", "fps"], True, True))
    eq(list(of(lambda r: None, auto=True, limit=None)), no, "an Auto-TDP at both ends: measured, and no experiment")
    eq(list(of(lambda r: None, auto=True)), no)
    x = of(lambda r: None, source="panel", auto=None)
    eq([x[0][0], x[1]], ["incomparable", False], "Power Control's not known to be off")
    for name, end in (("nobody's limit", {"source": "steam", "limit": None, "auto": False}), ("another at the end", {"source": "steam", "limit": 12, "auto": False}), ("one that waits", {"source": "steam", "limit": 15, "pending": True})):
        got = of(lambda r: {"ctx1": {**r["ctx1"], "power": end}})
        eq([got[0][0], got[1]], ["incomparable", False], name)
    in_force = {"source": "steam", "limit": None, "auto": False}
    eq(of(lambda r: {"ctx0": {**r["ctx0"], "power": in_force, "watts_on": 15}, "ctx1": {**r["ctx1"], "power": in_force}})[0][1], "power_not_fixed", "read once, and nobody's")
    eq(of(lambda r: {"varied": ["steam_watts"]})[1], False)
    eq(of(lambda r: {"power_user": True})[1], False)


@test
def one_session_is_one_observation():
    e = {**TOP, R: "2", "Reflections2": "2"}
    a, b = play(TOP, 3, GAME), play(e, 3, GAME, i0=3)
    x = G.compare([a[0]] * 2, [b[0]] * 2)
    eq([x["state"], x["reference"], x["candidate"], x["left_out"]], ["need_more", 1, 1, 2])
    eq(G.compare([a[0], {**a[0], "ev": {"seen": "again"}}], b)["reference"], 1, "read again with something noted on it, it's that one")
    eq(G.compare([{**a[0], "sid": 0}, {**a[0], "sid": 0, "ev": 1}], b)["reference"], 1, "by its own identity, if it brings it")
    eq(G.compare([{**a[0], "sid": 0}, {**a[0], "sid": 1}], b)["reference"], 1, "two names for the very same one")
    eq(G.compare(a[:2], b[:2])["state"], "better")
    eq(G.compare([{**a[0], "at": "2026-12-01 10:00"}, {**a[0], "at": "2026-12-02 10:00"}], b)["state"], "better", "two that went exactly the same are two")
    bare = [{k: v for k, v in r.items() if k != "at"} for r in (a[0], a[0], a[1])]
    eq([G.compare(bare[:2], b)["state"], G.compare(bare[1:], b)["state"]], ["incomparable"] * 2, "with neither identity nor date, there's no telling: it proves nothing")
    # nor is looking at the same ones again another try
    ctx = G.context(a[0])
    exp, res = G.propose(ROWS[1:2], TOP, {}, ctx), {**G.compare(a, b), "state": "unclear", "why": "capped", "confidence": "strong"}
    notes = G.conclude(G.conclude({}, exp, res, ctx), exp, res, ctx)
    eq([s["tries"] for s in notes[G.key_of(ctx)]["keys"][R].values()], [1])
    other = {**res, "ids": [["x"], ["y"]]}
    eq([s["tries"] for s in G.conclude(notes, exp, other, ctx)[G.key_of(ctx)]["keys"][R].values()], [2])


@test
def a_session_isnt_on_both_sides_nor_two_things():
    def sides(**k):
        return play(TOP, 2, GAME, scene="lake", **k), play({**TOP, S: "2"}, 2, GAME, base=55, scene="lake")
    a, b = sides()
    eq([G.compare(a, b)[k] for k in ("state", "confidence")], ["better", "strong"])
    named = [[{**r, "sid": i} for i, r in enumerate(s)] for s in (a, b)]
    x = G.compare(*named)
    eq([x["state"], x["why"], "confidence" in x], ["incomparable", "session_on_both_sides", False], "0 and 1 on each side aren't four sessions")
    eq(G.compare([{**r, "sid": f"a{i}"} for i, r in enumerate(a)], [{**r, "sid": f"b{i}"} for i, r in enumerate(b)])["state"], "better")
    eq(G.compare(named[0], [named[1][0], b[1]])["why"], "session_on_both_sides", "one is enough")
    copy = {**a[0], "sid": "another", "ctx0": b[0]["ctx0"], "ctx1": b[0]["ctx1"]}
    eq(G.compare(a, [copy, b[1]])["why"], "session_on_both_sides", "with another name and other graphics, it was still played then")
    eq(G.compare([{**r, "sid": "same"} for r in a], b)["why"], "identity_conflict", "one name, two sessions")
    # one ended in one minute: the same with a figure worked out again isn't another
    for k, v in {"fps": a[0]["fps"] + 0.1, "w": a[0]["w"] + 0.1, "fps_n": 41}.items():
        copy = {**a[0], k: v}
        eq(G.compare([a[0], copy], b)["state"] in ("incomparable", "need_more"), True, k)
        eq(G.compare(a, [*b, {**copy, "ctx0": b[0]["ctx0"], "ctx1": b[0]["ctx1"]}])["why"], "session_on_both_sides", k)
    other = {**a[0], "ctx0": {**a[0]["ctx0"], "where": {**a[0]["ctx0"]["where"], "device": "steam_deck_lcd"}}}
    assert not {G.id_of(a[0])} & {G.id_of(other)}, "another console may end in that minute"
    # saved once with its verdict and once without: one session, and the one that says more
    bare = {k: v for k, v in b[0].items() if k != "perf"}
    for side in ([bare, b[0], b[1]], [b[0], bare, b[1]]):
        x = G.compare(a, side)
        eq([x["state"], x["left_out"], x["sessions"]], ["better", 1, [2, 2]])
    good = play({**TOP, S: "2"}, 2, GAME, base=66, scene="lake")
    bare = {k: v for k, v in good[0].items() if k != "perf"}
    for side in ([bare, *good], [good[0], bare, good[1]]):
        eq(G.compare(a, side)["held"], [0, 3], "how smooth it was is what the one with a verdict says")
    eq(G.compare(a, [*b, {**b[0], "ctx1": {**b[0]["ctx1"], "plugged": True}}])["why"], "identity_conflict", "nor two stories of one")
    ctx = G.context(a[0])
    eq(G.conclude({}, G.propose(ROWS[:1], TOP, {}, ctx), G.compare(*named), ctx), {}, "nothing's remembered of it")


@test
def what_changed_while_playing_proves_nothing_whatever_its_verdict():
    ctx = G.context(play(TOP, 1, GAME)[0])
    exp = G.propose(ROWS[:1], TOP, {}, ctx)
    power = {"source": "helper", "limit": 15, "auto": False}
    for name, change in {"gfx": lambda a: {"gfx": a["gfx"]}, "target": lambda a: {"target": 30}, "fps_limit": lambda a: {"fps_limit": {"value": 30}}, "power": lambda a: {"power": power},
                         "goal": lambda a: {"goal": "calidad"}, "version": lambda a: {"version": "2"}, "where": lambda a: {"where": {**a["where"], "screen": "external"}}, "fg": lambda a: {"fg": "off"}}.items():
        for perf in ("none", "saved"):
            for side in (0, 1):
                s = [play(TOP, 2, GAME, scene="lake"), play(exp["values"], 2, GAME, base=55, scene="lake")]
                other = s[1 - side][0]["ctx0"]
                for r in s[side]:
                    if perf == "none":
                        r.pop("perf")
                    r["ctx1"] = {**r["ctx0"], **change(other)}
                x = G.compare(*s)
                eq([x["state"], "confidence" in x], ["incomparable", False], f"{name}, {perf}, {side}: {x['why']}")
                eq(G.conclude({}, exp, x, ctx), {}, name)
                assert s[side][0]["fps"] and G.after(exp, x, TOP)["do"] == "wait", name  # what it measured stays there
    a, b = play(TOP, 2, GAME, scene="lake"), play(exp["values"], 2, GAME, base=55, scene="lake")
    for k, v in {"varied": ["fps_limit"], "mixed": True, "lost": ["screen"], "target": 30, "goal": "calidad"}.items():
        eq(G.compare(a, [{**r, k: v} for r in b])["state"], "incomparable", k)
    eq(G.compare(a, [{k: v for k, v in r.items() if k != "ctx1"} for r in b])["state"], "incomparable", "with no note of how it ended")
    old = [[{k: v for k, v in r.items() if k != "perf"} for r in s] for s in (a, b)]
    eq(G.compare(*old)["state"], "better", "an old one that didn't change is as good as it was")
    # a priority by the name it had is the same one, there and in the notes
    named = [[{**r, "goal": "bateria", **{c: {**r[c], "goal": g} for c in ("ctx0", "ctx1")}} for r in s] for s, g in ((a, "rendimiento"), (b, "bateria"))]
    eq(G.compare(*named)["state"], "better")
    eq(G.key_of(G.context(named[0][0])), G.key_of(G.context(named[1][0])))
    # one that changed doesn't spoil the ones that didn't
    c = play(exp["values"], 1, GAME, base=55, scene="lake", i0=4)[0]
    x = G.compare(a, [*b, {**c, "ctx1": {**c["ctx1"], "target": 30}}])
    eq([x["state"], x["left_out"], x["sessions"]], ["better", 1, [2, 2]])


@test
def every_key_that_would_move_is_looked_at():
    ctx = G.context(play(TOP, 1, GAME)[0])

    def of(also, v="0", dir="up", row=None, **k):
        e = G.propose([{"key": S, "category": "shadows", "scale": FOUR, "also": [also] if also else [], **(row or {})}], {S: v, **({also: v} if also else {})}, {}, ctx, dir=dir, **k)
        return e and e["to"]
    eq([of(None), of("Shadows2")], ["1", "1"], "it does propose, when it may")
    for k in ("FrameGeneration", "framegenerationenabled", "Graphics/DLSSGMode", "FrameGeneration/Enabled"):
        eq([of(k), of(k, "2", "down")], [None, None], f"{k}: neither way")
    for k in ("TextureQuality", "sg.TextureQuality", "StreamingPoolSize", "MotionBlur", "RayTracing"):
        eq(of(k), None, f"{k}: not up with another's name")
    eq(of("sg.TextureQuality", "2", "down"), "1", "down is fine")
    menu = {**FOUR, "texts": {"0": "Off", "1": "On + Frame Generation", "2": "On", "3": "High"}}
    eq([of("Shadows2", row={"scales": {"Shadows2": menu}}), of("Shadows2", "1", row={"scales": {"Shadows2": menu}})], [None, None], "by its own menu: into it, nor out of it")
    eq(of("Shadows2", row={"scale": menu}), None)
    eq(of("Shadows2", row={"scales": {"Shadows2": {**FOUR, "order": ["0", "2", "3"]}}}), None, "a value the other place doesn't take")
    for k in ("fixed", "hidden"):
        eq([of("Shadows2", **{k: [x]}) for x in (S, "Shadows2")], [None, None], k)
    eq([of("Shadows2", row={"cap": True}), of("Shadows2", "2", "down", row={"cap": True})], [None, "1"], "at its most: only down")


@test
def more_image_is_only_a_gain_with_the_target_held():
    low, ctx = {**TOP, R: "2", "Reflections2": "2"}, G.context(play(TOP, 1, GAME)[0])
    up = G.propose(ROWS, low, {}, ctx, dir="up")

    def raised(base, state=None, n=2, was=None, **k):
        a, b = play(low, n, {}, base=was or base, scene="port", **k), play(up["values"], n, {}, base=base, scene="port", i0=3, **k)
        if state:
            a, b = ([{**r, "perf": {**r["perf"], "state": s}} for r, s in zip(side, state)] for side in (a, b))
        return G.compare(a, b)

    def says(res):
        x = G.after(up, res, low)
        return [res["state"], res["confidence"], res["held"], x["do"], x["why"], x["values"]]
    eq(says(raised(40)), ["same", "strong", [0, 0], "back", "target_not_held", low], "40 of 60 before and after")
    eq(says(raised(62)), ["same", "strong", [3, 3], "keep", "no_cost", up["values"]])
    eq(says(raised(60.4)), ["same", "strong", [3, 3], "keep", "no_cost", up["values"]])
    # the line is the verdict's own, session by session
    seen = set()
    for tenths in range(570, 610):
        a, b = play(low, 2, {}, base=tenths / 10, scene="port"), play(up["values"], 2, {}, base=tenths / 10, scene="port", i0=3)
        res = G.compare(a, b)
        if res["state"] == "same":
            met = all(r["perf"]["state"] == "met" for r in b)
            eq(G.after(up, res, low)["do"], "keep" if met else "back", str(tenths))
            seen.add(met)
    eq(seen, {True, False})
    edge = [{**r, "fps": f, "perf": performance.judge([[f, f, None, 300 + 60 * k, "gamescope"] for k in range(12)], 60, 0)} for f in (58.8, 58.7) for r in play(low, 1, {}, base=f)]
    eq([r["perf"]["state"] for r in edge], ["met", "below"], "98 % of it is there, and a tenth less isn't")
    # there, but not smoothly, or nobody saw how smoothly; and one session that doesn't is enough
    for state, held, why in ((("unstable",) * 2, 1, "target_not_held"), (("reached",) * 2, 2, "smoothness_unknown"), (("met", "unstable"), 1, "target_not_held"), (("met", "reached"), 2, "smoothness_unknown")):
        eq(says(raised(62, state)), ["same", "strong", [held, held], "back", why, low], str(state))
    eq(says(raised(62, ("met", "met", "below"), n=3)), ["same", "strong", [0, 0], "back", "target_not_held", low], "two of three")
    # it can't be told how it was held: it isn't said it was
    ok = raised(62)
    for held in (None, [], [3], [3, None], [None, None], ["3", "3"], [3, 4], [3, 2.5], [3, True], "33", 3, {}):
        eq([G.after(up, {**ok, "held": held}, low)[k] for k in ("do", "why")], ["back", "target_unknown"], str(held))
    eq(G.after(up, {k: v for k, v in ok.items() if k != "held"}, low)["why"], "target_unknown")
    eq(G.after(up, {**ok, "held": [0, 3]}, low)["do"], "keep", "it holds it now")
    # only the target was missing: the same values don't come again, and with something else lowered it's worth seeing
    notes = G.conclude({}, up, raised(40), ctx)
    eq(G.propose(ROWS[1:2], low, notes, ctx, dir="up"), None, "the same set of values was seen")
    eq(G.propose(ROWS[1:2], {**low, S: "1"}, notes, ctx, dir="up")["to"], "3")
    eq([G.propose(ROWS, {**low, S: "1"}, notes, ctx, dir="up")["key"], G.propose(ROWS, {**low, S: "1"}, {}, ctx, dir="up")["key"]], [S, up["key"]], "behind what nobody has tried")
    for res in ({**raised(40), "state": "worse", "why": "fps"}, raised(62)):
        eq(G.propose(ROWS[1:2], {**low, S: "1"}, G.conclude({}, up, res, ctx), ctx, dir="up"), None, "worse, or known to cost nothing with the target held: not again")
    # a weak one goes on being a hint, whatever it held
    for base in (40, 62):
        res = G.compare(play(low, 2, {}, base=base), play(up["values"], 2, {}, base=base, i0=3))
        eq([res["confidence"], G.after(up, res, low)["do"], G.after(up, res, low)["why"]], ["weak", "wait", "weak"])


@test
def a_raise_that_measures_better_needs_the_target_too():
    low, ctx = {**TOP, R: "2", "Reflections2": "2"}, G.context(play(TOP, 1, GAME)[0])
    up = G.propose(ROWS, low, {}, ctx, dir="up")
    eq(up["key"], R)
    odd = {R: -5}  # a made-up game where more image runs better

    def raised(base, n=2, state=None, **k):
        a, b = play(low, n, odd, base=base, scene="port", **k), play(up["values"], n, odd, base=base, scene="port", i0=3, **k)
        return G.compare(a, [{**r, "perf": {**r["perf"], "state": s}} for r, s in zip(b, state)] if state else b)
    far, there = raised(40), raised(65)
    eq([far["state"], far["confidence"], far["held"], far["fps"]["from"], far["fps"]["to"]], ["better", "strong", [0, 0], 35.2, 40.0])
    eq(G.after(up, far, low), {"do": "back", "values": low, "why": "target_not_held", "measured": "fps"}, "35 → 40 of 60: what it measured is told")
    eq([there["state"], there["held"]], ["better", [3, 3]])
    eq(G.after(up, there, low), {"do": "keep", "values": up["values"], "why": "fps"})
    x = raised(62)
    eq([x["state"], x["held"], G.after(up, x, low)["do"]], ["better", [0, 3], "keep"], "57 → 62: it wasn't there, and now it is")
    # one session that doesn't is enough, and so is not knowing
    for state, why in ((("met", "met", "below"), "target_not_held"), (("met", "unstable", "met"), "target_not_held"), (("met", "reached", "met"), "smoothness_unknown")):
        x = raised(62, n=3, state=state)
        eq([x["state"], G.after(up, x, low)["do"], G.after(up, x, low)["why"]], ["better", "back", why], str(state))
    for held in (None, [3], [3, None]):
        eq(G.after(up, {**there, "held": held}, low), {"do": "back", "values": low, "why": "target_unknown", "measured": "fps"})
    # fewer watts are no room to spend either
    a, b = play(low, 2, {}, base=40, scene="port"), [{**r, "w": 10} for r in play(up["values"], 2, {}, base=40, scene="port", i0=3)]
    x = G.compare(a, b)
    eq([x["state"], x["why"], G.after(up, x, low)["do"], G.after(up, x, low)["measured"]], ["better", "w", "back", "w"])
    # what's remembered: the figure, and no reason to raise it before the rest, nor to rule it out
    notes = G.conclude({}, up, far, ctx)
    step = notes[G.key_of(ctx)]["keys"][R]["up:2>3"]
    eq([step["state"], step["fps"]["delta"], step["held"]], ["better", 4.8, 0], "what it measured is kept")
    later = {**low, S: "1", R: "1", "Reflections2": "1"}
    for v in ({**low, S: "1"}, later):  # the same step, and another one of it
        eq([(e["key"], e["hypothesis"]) for e in [G.propose(ROWS, v, notes, ctx, dir="up")]], [(S, "cost")], "behind what nobody has tried")
        eq(G.propose(ROWS[1:2], v, notes, ctx, dir="up")["hypothesis"], "cost", "and it may come")
    eq(G.propose(ROWS[1:2], low, notes, ctx, dir="up"), None, "never the same set of values")
    new = [*ctx[:G.VERSION], "2", *ctx[G.VERSION + 1:]]
    eq(G.propose(ROWS[1:2], low, notes, new, dir="up")["hypothesis"], "cost", "nor is it told as a gain in another version")
    sure_ = G.conclude({}, up, there, ctx)
    eq([G.propose(ROWS, later, sure_, ctx, dir="up")[k] for k in ("key", "hypothesis")], [R, "gave"], "one that held it is")
    # what it gave in another version is no reason either, once it fell short in this one
    e = G.propose(ROWS[1:2], low, sure_, new, dir="up")
    eq(e["hypothesis"], "gave_before")
    both = G.conclude(sure_, e, far, new)
    for v in ({**low, S: "1"}, later):
        eq(G.propose(ROWS[1:2], v, both, new, dir="up")["hypothesis"], "cost")
        eq(G.propose(ROWS, v, both, new, dir="up")["key"], S)
    eq(G.propose(ROWS[1:2], later, G.conclude(sure_, e, there, new), new, dir="up")["hypothesis"], "gave", "and if it held it in this one too, it is")
    # lowering goes on by its own
    eq(G.propose(ROWS, TOP, notes, ctx)["key"], S)


@test
def lowering_what_does_give_fps_is_a_gain_below_the_target_too():
    e = G.propose(ROWS[1:2], TOP, {}, G.context(play(TOP, 1, GAME)[0]))
    res = try_(TOP, e, GAME, base=40)
    eq([res["state"], res["why"], res["held"], G.after(e, res, TOP)["do"]], ["better", "fps", [0, 0], "keep"], "40 → 45 of 60: a step nearer")
    res = try_(TOP, e, {}, base=40)
    eq([res["state"], G.after(e, res, TOP)["do"], G.after(e, res, TOP)["why"]], ["same", "back", "noise"], "for nothing, it isn't")


@test
def a_weak_one_is_only_a_hint():
    ctx = G.context(play(TOP, 1, GAME)[0])
    first = G.propose(ROWS, TOP, {}, ctx)
    eq(first["hint"], None)
    lighter = {S: CLEAR, R: CLEAR}
    for costs, want in ((lighter, "better"), (GAME, "same")):
        res = try_(TOP, first, costs, scene=None)
        eq([res["state"], res["confidence"]], [want, "weak"])
        eq(G.after(first, res, TOP), {"do": "wait", "values": first["values"], "why": "weak", "hint": {"state": want, "why": res["why"], "held": res["held"][1]}}, "neither kept nor gone back from: played again")
        notes = {}
        for n in range(5):  # as many times as it's seen
            notes = G.conclude(notes, first, res, ctx)
        here = notes[G.key_of(ctx)]
        eq([here["keys"], here["seen"]], [{}, {}], "nothing's known by it, nor taken for seen")
        again = G.propose(ROWS, TOP, notes, ctx)
        eq({**again, "hint": None}, first, "the same comes next, for the same reason")
        eq([again["hint"][k] for k in ("state", "confidence", "held")], [want, "weak", res["held"][1]], "and what it seemed is told")
        eq(G.propose(ROWS, first["values"], notes, ctx, dir="up")["to"], "3", "nor is where it came from")
    worse = {**G.compare(play(TOP, 2, GAME, base=62), play(first["values"], 2, GAME, base=50, i0=2)), "state": "worse"}
    for state in ("worse", "unclear"):
        eq(G.after(first, {**worse, "state": state}, TOP)["do"], "wait", state)
        eq({**G.propose(ROWS, TOP, G.conclude({}, first, {**worse, "state": state}, ctx), ctx), "hint": None}, first, state)
    # nothing said of how sure it is, or something else, isn't strong
    for conf in ({}, {"confidence": None}, {"confidence": "Strong"}, {"confidence": True}):
        r = {"state": "better", "why": "fps", "fps": {"delta": 5, "rel": 0.1, "way": 1}, **conf}
        eq([G.after(first, r, TOP)["do"], G.conclude({}, first, r, ctx)[G.key_of(ctx)]["keys"]], ["wait", {}], str(conf))


@test
def a_hint_doesnt_change_what_is_known():
    ctx, new = (G.context(play(TOP, 1, GAME, build=b)[0]) for b in "12")
    e = next(G.propose([r], TOP, {}, ctx) for r in ROWS if r["key"] == R)
    known = G.conclude({}, e, try_(TOP, e, GAME), ctx)
    strong = known[G.key_of(ctx)]["keys"]
    flat = try_(TOP, e, {}, scene=None)
    eq([flat["state"], flat["confidence"]], ["same", "weak"])
    after = G.conclude(known, e, flat, ctx)
    eq([after[G.key_of(ctx)][k] for k in ("keys", "seen")], [strong, known[G.key_of(ctx)]["seen"]], "a weak one against it doesn't write over a strong one")
    low = {S: "3", R: "2", "Reflections2": "2", T: "1"}
    eq([G.propose(ROWS, low, n, ctx)["hypothesis"] for n in (known, after)], ["gave", "gave"])
    # in another version it doesn't throw away what was known of this one, nor is it this one's hint
    other = G.conclude(known, e, {**flat, "why": "noise"}, new)
    here = other[G.key_of(ctx)]
    eq([here["build"], here["keys"], here["seen"]], ["1", strong, known[G.key_of(ctx)]["seen"]])
    eq([(x["key"], x["hypothesis"], x["hint"] and x["hint"]["state"]) for x in (G.propose(ROWS[1:], TOP, other, new), G.propose(ROWS, TOP, other, new), G.propose([ROWS[0]], TOP, other, ctx))], [(R, "gave_before", "same"), (S, "cost", None), (S, "cost", None)])
    eq(G.propose(ROWS, low, other, ctx)["hypothesis"], "gave")
    # a strong one takes the hint's place, of its own step only
    s = G.propose(ROWS[:1], TOP, {}, ctx)
    hints = G.conclude(G.conclude({}, e, flat, ctx), s, flat, ctx)
    done = G.conclude(hints, e, try_(TOP, e, GAME), ctx)[G.key_of(ctx)]
    eq([done["hints"]["keys"][R], list(done["hints"]["keys"][S]), done["keys"][R]["down:3>2"]["state"]], [{}, ["down:3>2"], "better"])
    eq(G.propose(ROWS[1:2], {**TOP, T: "1"}, other, ctx)["hint"], None, "seen in the other version")
    both = G.conclude(G.conclude({}, e, flat, ctx), s, flat, new)[G.key_of(ctx)]["hints"]
    eq([both["build"], list(both["keys"])], ["2", [S]], "one version's hints at a time")
    moved = G.conclude(G.conclude(known, s, flat, new), e, try_(TOP, e, GAME, build="2"), new)[G.key_of(ctx)]
    eq([moved["build"], list(moved["keys"]), list(moved["hints"]["keys"])], ["2", [R], [S]], "a strong one of another setting leaves it there")
    # a weak one noted among the known, by whoever, doesn't count either
    odd = {G.key_of(ctx): {"build": "1", "keys": {R: {"down:3>2": {"state": "better", "confidence": "weak", "fps": {"delta": 5, "rel": 0.1, "way": 1}}}}, "seen": {}}}
    eq([G.propose(ROWS, TOP, odd, c)["hypothesis"] for c in (ctx, new)], ["cost", "cost"])
    assert json.loads(json.dumps(after)) == after


@test
def on_an_unknown_console_each_installation_has_its_own_notes():
    """What one found doesn't say what to try on another, nor bars it; and it's there, as it was, for whoever has its mark."""
    from advisor import identity as I
    a, b = "a" * 32, "b" * 32
    known = G.context(play(TOP, 1, GAME)[0])
    ctx = [*known[:G.DEVICE], "generic", *known[G.DEVICE + 1:]]
    e = G.propose(ROWS, TOP, {}, ctx, mark=a)
    flat = {"state": "same", "why": "noise", "confidence": "strong", "held": [0, 0]}
    notes = G.conclude({}, e, flat, ctx, a)
    first = lambda n, m: (lambda x: x and x["key"])(G.propose(ROWS, TOP, n, ctx, mark=m))  # noqa: E731
    eq([first(notes, a) != e["key"], first(notes, b), first(notes, None)], [True, e["key"], e["key"]], "only its own bars it")
    both = G.conclude(notes, e, {**flat, "state": "better", "why": "fps", "fps": {"delta": 5, "rel": 0.1, "way": 1}}, ctx, b)
    eq([{k: both[k] for k in notes}, len(both), first(both, a) != e["key"]], [notes, 2, True])
    eq(json.loads(json.dumps(both)), both)
    eq(G.conclude(both, e, flat, ctx), both, "with no mark nobody knows whose it'd be: nothing is noted, and nothing is lost")
    old = {k.partition("-")[0]: v for k, v in notes.items()}
    eq([first(old, a), G.conclude(old, e, flat, ctx, a).keys() >= old.keys()], [e["key"], True], "from before there was a mark: kept, and not gone by")
    assert a not in json.dumps(both) and I.sealed(a, "x") != I.signed(a, "x", None)
    # a known console: with one, with another or with none, all the same
    eq(len({json.dumps([G.key_of(known, m), G.conclude({}, e, flat, known, m), G.propose(ROWS, TOP, G.conclude({}, e, flat, known), known, mark=m)]) for m in (a, b, None)}), 1)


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
