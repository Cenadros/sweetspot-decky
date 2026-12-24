"""Where each learned value comes from (advisor/origin.py), noted on a bench as the plugin's real backend learns from made-up sessions, and checked against what it really decided
(docs/design/b06/ORIGIN.md). Made-up games in a folder of this run's own, removed at the end; nothing real is read nor written.  Usage: python3 tests/test_origin_real.py"""
import collections
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import watch_bench as W  # noqa: E402
from origin_bench import ELSEWHERE, NOBODY, Origins, entries, origin, saved, who  # noqa: E402
from watch_bench import GOAL, R, S, T, Watch, game, m, plain, play  # noqa: E402

TESTS = []
SHORT, FAR, SPARE, POWER, STEADY = (0.8, 97, 10.0), (0.6, 97, 10.0), (1.0, 55, 9.0), (0.85, 70, 14.9), (1.0, 80, 10.0)
HERE = "equilibrado@=60|own|1920x1080|bat"


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def optimize(a):
    """What's learned is accepted: its graphics are written, and its power limit is in force."""
    r = B.run(m.Plugin().apply_graphics(a, GOAL))
    assert r["ok"], r
    if n := m._tune_get(a, GOAL).get("watts"):
        m._set_last(a, steam={"fps": m._game_fps(a, GOAL), "watts": n})


def go(a, *kinds, **k):
    for x in kinds:
        optimize(a) if x == "optimize" else play(a, x[0], x[1], watts=x[2], **k)


def sids(a) -> list:
    return [r["id"]["sid"] for r in B.rows(a)]


def updated(a):
    f = m.STEAM / f"steamapps/appmanifest_{a}.acf"
    f.write_text(f.read_text().replace('"buildid" "1"', '"buildid" "2"'))


def late(a, x):
    """A session that was already open when the plugin loaded: not seen from its start."""
    real, m._up_for = m._up_for, lambda start: 999.0
    try:
        go(a, x)
    finally:
        m._up_for = real


def held(o, a, way=HERE) -> dict:
    return o.held(a).get(way) or {}


def known(o, a, way=HERE) -> dict:
    return {k: v for k, v in (o.known(a).get(way) or {}).items() if v != []}


def by(o, a, field, key=None, way=HERE):
    """Which session a value says it's of: its place among the game's."""
    x = (held(o, a, way).get("origin") or {}).get(field)
    x = x.get(key) if key else x
    n = lambda y: sids(a).index(y["sid"]) + 1 if y else None  # noqa: E731
    return [n(y) for y in x] if isinstance(x, list) else n(x)


def retune(a, fn):
    """tune.json changed by hand: what another version, or another console, had left."""
    d = m._load_tune()
    fn(d.setdefault(str(a), {}))
    m.TUNE_FILE.write_text(json.dumps(d))


def whole(o):
    eq([o.unsure, o.wrote], [[], []], "all that changed was told why, and nothing was written")


# ---------------------------------------------------------------- what each decision leaves

@test
def graphics_lowered_and_put_back():
    a = game()
    with Origins() as o:
        go(a, SHORT)
        eq([known(o, a), o.accredited(a)], [{}, {HERE: True}], "one session decides nothing")
        go(a, SHORT)
        eq([known(o, a), by(o, a, "gfx", S)], [{"gfx": {S: True}}, 2])
        go(a, "optimize", SHORT)
        eq(by(o, a, "gfx", S), 2, "played with it, it's still of the one that decided it")
        go(a, SHORT)  # it didn't help: it goes back, and the entry had said nothing of that setting before
        eq([entries(a)[HERE]["gfx"], known(o, a), by(o, a, "gfx", S), by(o, a, "cpu_limited")], [{S: "3"}, {"gfx": {S: True}, "cpu_limited": True}, 4, 4])
        whole(o)


@test
def graphics_lowered_twice():
    a = game()
    with Origins() as o:
        go(a, FAR, FAR, "optimize", SHORT, SHORT)
        eq([known(o, a), by(o, a, "gfx", S), by(o, a, "checked")], [{"gfx": {S: True}, "checked": True}, 2, 4], "it did help, and that's learned too")
        go(a, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], by(o, a, "gfx", S), by(o, a, "checked")], [{S: "0"}, 6, 4], "each value, the last one that decided it")
        eq(o.accredited(a), {HERE: True})
        whole(o)


@test
def watts_down_and_back():
    a = game()
    with Origins() as o:
        go(a, SPARE, SPARE, "optimize", SPARE, SPARE)
        eq([entries(a)[HERE]["lowered"], by(o, a, "watts"), by(o, a, "lowered"), by(o, a, "spent")], [[15, 13], 4, [2, 4], 4])
        go(a, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["watts"], entries(a)[HERE]["lowered"], by(o, a, "watts"), by(o, a, "floor"), by(o, a, "lowered"), by(o, a, "spent")], [13, [15], 6, 6, [2], 4], "the one that's left keeps its own")
        eq(o.accredited(a), {HERE: True})
        whole(o)


@test
def an_offer_taken_back():
    a = game()
    with Origins() as o:
        go(a, SPARE, SPARE, "optimize", SPARE, SPARE)
        go(a, SHORT)  # not applied yet, and played as before it doesn't hold
        eq([entries(a)[HERE]["watts"], entries(a)[HERE]["lowered"], "unspent" in entries(a)[HERE]], [13, [15], False])
        eq([known(o, a), by(o, a, "watts"), by(o, a, "lowered"), by(o, a, "spent")], [{"watts": True, "lowered": [True], "spent": True}, 2, [2], 2], "as before it was offered")
        whole(o)
    # with something nobody knew before it, that's as unknown as it was
    a = game()
    with Origins() as o:
        go(a, SHORT)
        retune(a, lambda g: g.update({HERE: {**g[HERE], "watts": 15, "lowered": [21], "spent": "watts", "place": ["rog_ally_x", "own", [1920, 1080]]}}) or g[HERE].pop("estimated", None))
        go(a, SPARE, SPARE)
        eq([entries(a)[HERE]["watts"], known(o, a)], [13, {"watts": True, "lowered": [False, True], "spent": True}])
        go(a, SHORT)
        eq([entries(a)[HERE]["watts"], known(o, a)], [15, {"watts": False, "lowered": [False], "spent": False}], "decided again and undone, it's no better known than before")
        whole(o)


@test
def a_step_that_goes_back_to_one_that_was_learned():
    """What a check undoes goes back to the value there was, and that one has its own session, not the one that undoes it."""
    a = game()
    with Origins() as o:
        go(a, SHORT, SHORT, "optimize")
        updated(a)  # the check is dropped, and the step stays
        go(a, SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], by(o, a, "gfx", S), entries(a)[HERE]["check"]["before"]], [{S: "1"}, 4, "2"])
        go(a, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a), by(o, a, "gfx", S), by(o, a, "cpu_limited")], [{S: "2"}, {"gfx": {S: True}, "cpu_limited": True}, 2, 6])
        whole(o)


def limit(a, watts):
    m._set_last(a, steam={"fps": m._game_fps(a, GOAL), "watts": watts})


@test
def settled_again_for_another_way_of_playing():
    a = game()
    with Origins() as o:
        go(a, STEADY, STEADY)
        limit(a, 17)
        go(a, STEADY, STEADY, STEADY)
        eq([by(o, a, "settled"), by(o, a, "settled_as")], [5, 5])
        limit(a, 15)
        go(a, STEADY)
        eq([known(o, a), by(o, a, "settled"), by(o, a, "settled_as")], [{"settled": True, "settled_as": True}, 6, 6])
        whole(o)


@test
def votes_that_look_the_same():
    """Eight alike, and one more: the list doesn't change, and it's another session's."""
    a = game()
    with Origins() as o:
        go(a, *[STEADY] * 8)
        late(a, STEADY)
        late(a, STEADY)
        limit(a, 17)
        go(a, STEADY)
        limit(a, 15)
        go(a, STEADY)
        eq([known(o, a), {x[2] for x in o.unsure}], [{"settled": False, "settled_as": False}, {ELSEWHERE}])


@test
def a_session_that_doesnt_vote():
    """It says nothing (no reading of the GPU), and it was played like the others: its name isn't put on a vote of another."""
    a = game()
    with Origins() as o:
        late(a, STEADY)
        go(a, STEADY)
        play(a, 1.0, None, watts=10.0)
        eq(len(entries(a)[HERE]["votes"]), 2)
        go(a, STEADY)
        eq([entries(a)[HERE]["settled"], known(o, a)], [True, {"settled": False, "settled_as": False}])


@test
def whose_each_vote_is():
    """The notes next to the votes, one by one, as a session is counted or not."""
    import origin_bench as OB
    w = {"game": "1", "way": HERE, "device": "rog_ally_x", "mark": None}
    v, u = {"kind": "ok", "fps": 60}, {"kind": "ok", "fps": 59}
    n = lambda sid, x=v: OB.seal(w, sid, "vote", x)  # noqa: E731
    say = lambda *x, sid="new", voted=True: OB.grown(w, sid, "vote", *x, voted)  # noqa: E731
    eq(say([n("a")], [v], [v, u]), [n("a"), n("new", u)], "one more")
    eq(say([n("a")], [v], [v, u], sid=None), [n("a"), None])
    eq(say([n("a"), n("b")], [v, v], [v, v], sid=None, voted=False), [n("a"), n("b")], "not counted")
    eq(say([n(str(i)) for i in range(7)] + [n("7", u)], [v] * 7 + [u], [v] * 6 + [u, v]), [n(str(i)) for i in range(1, 7)] + [n("7", u), n("new")], "a full one, and the first goes")
    full = [n(str(i)) for i in range(8)]
    eq(say(full, [v] * 8, [v] * 8), [*full[1:], n("new")], "all alike, and it's one more: the list doesn't say, and main.py does")
    eq(say(full, [v] * 8, [v] * 8, sid=None), [*full[1:], None], "of nobody")
    eq(say(full, [v] * 8, [v] * 8, voted=False), full, "or none more")
    eq(say(full, [v] * 8, [u]), [n("new", u)], "started over, as with an update: the one there is, is this one's")
    eq(say(full, [v] * 8, [u, u]), [None, None], "another list: nobody's")
    eq(say(full, [v] * 8, [u], voted=False), [None], "nor one that changed with nobody counted")
    eq(OB.ours(w, [n("a"), n("b", u)], "vote", [v, v]), [n("a"), None], "one that was changed isn't the one that was sealed")
    eq(OB.ours(w, [n("a")], "vote", [v, v]), [None, None])


@test
def settled_again_with_votes_of_nobody():
    a = game()
    with Origins() as o:
        late(a, STEADY)
        late(a, STEADY)
        limit(a, 17)
        go(a, STEADY, STEADY, STEADY)
        eq(known(o, a), {"settled": True, "settled_as": True})
        limit(a, 15)
        go(a, STEADY)
        eq([known(o, a), sorted(x[1][0] for x in o.unsure)], [{"settled": False, "settled_as": False}, ["settled", "settled_as"]], "nor of the one that had settled it before")


@test
def an_old_offer_taken_back():
    """From before what there was got noted: it goes to the limit it's being played at, that nobody learned."""
    a = game()
    retune(a, lambda g: g.update({HERE: {"watts": 13, "lowered": [15], "new": ["watts"], "dir": "down", "place": ["rog_ally_x", "own", [1920, 1080]]}}))
    with Origins() as o:
        go(a, SHORT)
        eq([entries(a)[HERE]["watts"], known(o, a), [x[1] for x in o.unsure]], [15, {"watts": False, "lowered": [False]}, [("watts",)]])


@test
def one_launch_in_two_parts():
    """The plugin was loaded again half way: two rows, and one session. It decides nothing by itself, and if it had, it no longer says."""
    a = game()
    with Origins() as o:
        go(a, SHORT, launch=777000)
        go(a, SHORT, launch=777000)
        eq([entries(a)[HERE]["gfx"], known(o, a), {x[2] for x in o.unsure}], [{S: "2"}, {"gfx": {S: False}}, {NOBODY}])
    a = game()
    with Origins() as o:
        go(a, SHORT)
        go(a, SHORT, launch=777001)
        eq(known(o, a), {"gfx": {S: True}})
        go(a, STEADY, launch=777001)
        eq(known(o, a), {"gfx": {S: False}}, "the one that decided it turned out to be cut")
    # nor what's taken from it later
    a = game()
    with Origins() as o:
        go(a, SPARE)
        go(a, SPARE, launch=777010)
        go(a, "optimize")
        go(a, STEADY, launch=777010)
        eq(known(o, a), {"watts": False, "lowered": [False], "spent": False})
        go(a, SHORT, SHORT)
        eq([entries(a)[HERE]["watts"], "True" in str(known(o, a)), {x[1][0] for x in o.unsure}], [15, False, {"watts", "floor"}])
    a = game()
    with Origins() as o:  # a step that's being checked
        go(a, SHORT)
        go(a, SHORT, launch=777011)
        go(a, "optimize")
        limit(a, 17)  # (at another one, the second part isn't a look at the step)
        go(a, STEADY, launch=777011)
        limit(a, 15)
        go(a, SHORT, SHORT)
        eq([known(o, a), "check" in entries(a)[HERE]], [{"gfx": {S: False}, "cpu_limited": False}, False])


@test
def followed_from_half_way():
    """It starts being noted with a step under way: what it's checked with isn't known, and nothing breaks."""
    for x, left in ((SHORT, {"gfx": {S: False}, "cpu_limited": False}), (STEADY, {"gfx": {S: False}, "checked": False})):
        a = game()
        with Origins() as o:
            o.on = False
            go(a, SHORT, SHORT, "optimize")
            o.on = True
            go(a, x, x)
            eq(["check" in entries(a)[HERE], known(o, a), {y[2] for y in o.unsure}], [False, left, {ELSEWHERE}])


def low() -> int:
    """One with room to raise."""
    return game(((S, "0"), (R, "0")))


@test
def graphics_raised_and_undone():
    a = low()
    with Origins() as o:
        go(a, SPARE, SPARE)
        e = entries(a)[HERE]
        k = e["raised"][0]
        eq([known(o, a), by(o, a, "gfx", k), by(o, a, "raised"), by(o, a, "spent")], [{"gfx": {k: True}, "raised": [True], "spent": True}, 2, [2], 2])
        go(a, "optimize", SHORT, SHORT)
        e = entries(a)[HERE]
        eq([e["raised"], e["no_raise"], by(o, a, "no_raise"), by(o, a, "gfx", k), o.accredited(a)], [[], [k], [4], 4, {HERE: True}])
        whole(o)
    a = low()
    with Origins() as o:
        go(a, SPARE, SPARE, SHORT)
        eq([entries(a)[HERE].get("gfx"), entries(a)[HERE].get("raised"), known(o, a)], [None, None, {}], "never applied: it leaves nothing")


@test
def it_settles():
    a = game()
    with Origins() as o:
        go(a, STEADY, STEADY, STEADY)
        eq([known(o, a), by(o, a, "settled"), by(o, a, "settled_as")], [{"settled": True, "settled_as": True}, 3, 3])
        go(a, SHORT, SHORT)
        eq([known(o, a), by(o, a, "gfx", S)], [{"gfx": {S: True}}, 5], "it no longer holds: gone, with its origin")
        whole(o)


@test
def cut_from_the_start():
    """The last eight limits it was lowered from: each keeps its own as the first ones go."""
    a = game(limit=30)
    with Origins() as o:
        go(a, SPARE, SPARE)
        for _ in range(9):
            go(a, "optimize", *[(1.0, 55, 5.0)] * 2)
        e = entries(a)[HERE]
        eq([len(e["lowered"]), known(o, a)["lowered"], by(o, a, "lowered")], [8, [True] * 8, sorted(by(o, a, "lowered"))])
        assert by(o, a, "lowered")[0] > 2 and len(set(by(o, a, "lowered"))) == 8, by(o, a, "lowered")
        # one nobody knows among them: it's cut, and then all that's left is known
        eq([sids(a)[n - 1] in str(o.held(a)) for n in by(o, a, "lowered")], [True] * 8)
        whole(o)


@test
def what_main_leaves_out_before_a_step():
    """A limit past what this console takes counts while it's seen to have been played at. With that session gone from the history it's left out, and the ones that stay keep their own."""
    hi = m.device.detect()["tdp_range"][1]
    a = game(limit=hi + 2)
    with Origins() as o:
        go(a, SPARE, SPARE, "optimize", SPARE, SPARE, "optimize")
        eq([entries(a)[HERE]["lowered"], known(o, a)["lowered"], by(o, a, "lowered")], [[hi + 2, hi], [True, True], [2, 4]])
        second = sids(a)[3]
        d = json.loads(m.SESSIONS.read_text())
        m.SESSIONS.write_text(json.dumps({**d, str(a): [r for r in d[str(a)] if r.get("limit") != hi + 2]}))
        go(a, STEADY)
        eq([entries(a)[HERE]["lowered"], known(o, a)["lowered"], held(o, a)["origin"]["lowered"][0]["sid"]], [[hi], [True], second])
        whole(o)


@test
def an_update_forgets():
    a = game()
    with Origins() as o:
        go(a, SPARE, SPARE, "optimize", SHORT, SHORT)
        eq(sorted(known(o, a)), ["floor", "spent", "watts"])
        updated(a)
        go(a, "optimize", STEADY)
        eq([sorted(known(o, a)), by(o, a, "watts"), "floor" in (held(o, a).get("origin") or {}), o.accredited(a)], [["spent", "watts"], 4, False, {HERE: True}])
        whole(o)


# ---------------------------------------------------------------- what was there before, and estimates

OLD = {"watts": 15, "lowered": [21], "spent": "watts"}
SHAPES = {"by stops": lambda g: g.update({"equilibrado@60": dict(OLD)}), "with its place": lambda g: g.update({HERE: {**OLD, "place": ["rog_ally_x", "own", [1920, 1080]]}}),
          "with no place": lambda g: g.update({HERE: dict(OLD)}), "with graphics": lambda g: g.update({HERE: {"gfx": {R: "2", T: "2"}, "raised": [R], "place": ["rog_ally_x", "own", [1920, 1080]]}}),
          "that says an origin": lambda g: g.update({HERE: {**OLD, "origin": {"watts": {"sid": "x", "of": "y"}, "lowered": [{"sid": "x", "of": "y"}], "spent": {"sid": "x", "of": "y"}}}})}


@test
def what_was_there_before():
    """Learned before anybody noted where: by an older version, in any of its shapes. Today's learning goes on with it, and nothing it says is known; nor what's taken from it, though a
    session here decides to go back to it. Only what's worked out from what was played."""
    for name, fn in SHAPES.items():
        a = game()
        retune(a, fn)
        optimize(a)
        with Origins() as o:
            eq([any(o.accredited(a).values()), "True" in str(o.known(a))], [False, False], name)
            go(a, SHORT)
            eq("True" in str(o.known(a)), False, name)
            go(a, SHORT)  # what was spent goes back first: to the 21 W it says, or without the raise it says
            e, back = entries(a)[HERE], {"watts": 21, "floor": 21} if name != "with graphics" else {"no_raise": [R]}
            eq([{k: e[k] for k in back}, "True" in str(o.known(a)), {x[2] for x in o.unsure}], [back, False, {ELSEWHERE}], f"{name}: {e}")
            go(a, "optimize", SHORT, SHORT)
            e, k = entries(a)[HERE], known(o, a)
            eq([e["gfx"][S], k["gfx"].pop(S), "True" in str(k), o.accredited(a)[HERE]], ["2", True, False, False], f"{name}: a step from what's played is its own, and nothing else is")
            eq([v for w, v in o.accredited(a).items() if w != HERE], [False] * (name == "by stops"), "and the old one stays as it was")
            eq(o.wrote, [])
    # down to a floor nobody knows
    a = game()
    retune(a, lambda g: g.update({HERE: {"floor": 14, "place": ["rog_ally_x", "own", [1920, 1080]]}}))
    with Origins() as o:
        go(a, SPARE, SPARE)
        eq([entries(a)[HERE]["watts"], known(o, a)], [14, {"watts": False, "lowered": [False], "spent": False, "floor": False}])


@test
def what_starts_over_is_no_decision():
    """After an update the votes and the check are gone, and nobody decided it; nor does a session that says nothing."""
    quiet = (1.0, None, 10.0)
    for before in ((STEADY,), (STEADY,) * 3, (SHORT, SHORT, "optimize"), (SHORT, SHORT, "optimize", SHORT), (SPARE, SPARE, "optimize", SHORT, SHORT, "optimize"), (STEADY,) * 8):
        for after in ((quiet,), (STEADY,), (quiet, SHORT, SHORT), (SHORT, quiet, SHORT)):
            a = game()
            with Origins() as o:
                go(a, *before)
                updated(a)
                go(a, *after)
                whole(o)
    a = game(((S, "0"), (R, "0")), limit=30)
    with Origins() as o:  # and nothing more to try, said and said again
        go(a, SHORT, SHORT, SHORT, SHORT, quiet)
        eq([entries(a)[HERE]["note"]["kind"], known(o, a)], ["cant_reach", {}])


@test
def a_floor_just_where_the_step_gets_to():
    """The limit it was put back to by a session nobody saw whole is the floor, and one step down from the next one is just there: nobody knows that it's of here, though the step would get there by itself."""
    a = game()
    with Origins() as o:
        go(a, SPARE, SPARE, "optimize", SHORT)
        late(a, SHORT)
        eq([entries(a)[HERE]["floor"], known(o, a)["floor"]], [15, False])
        go(a, "optimize", POWER, POWER, "optimize")
        eq([entries(a)[HERE]["watts"], known(o, a)["watts"]], [17, True])
        go(a, SPARE, SPARE)
        eq([entries(a)[HERE]["watts"], known(o, a)["watts"], known(o, a)["floor"], o.unsure[-1][2]], [15, False, False, ELSEWHERE])
    a = game()
    retune(a, lambda g: g.update({HERE: {"floor": 13, "place": ["rog_ally_x", "own", [1920, 1080]]}}))
    with Origins() as o:
        go(a, SPARE, SPARE)
        eq([entries(a)[HERE]["watts"], "True" in str(known(o, a))], [13, False])


@test
def raised_by_an_older_version_that_didnt_say_with_what():
    """What goes along isn't in the entry, and main.py names it as it's undone."""
    a = pair()
    retune(a, lambda g: g.update({HERE: {"gfx": {S: "2", R: "2"}, "raised": [S], "spent": "gfx", "place": ["rog_ally_x", "own", [1920, 1080]]}}))
    optimize(a)
    with Origins() as o:
        go(a, SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], o.log[-1]["said"]["undo_raise"], "True" in str(known(o, a)), sorted(x[1] for x in o.unsure)], [{S: "1", R: "1"}, True, False, [("gfx", R), ("gfx", S), ("no_raise", S)]])


@test
def going_back_to_an_estimate():
    """The watts it goes back to were scaled from another FPS target: nobody ever played at them."""
    a = game()
    retune(a, SHAPES["by stops"])
    B.run(m.Plugin().set_fps_target(a, 45))
    top = m._tune_get(a, GOAL)["lowered"][-1]
    m._set_last(a, steam={"fps": 45, "watts": m._tune_get(a, GOAL)["watts"]}, fps_cap=45)
    with Origins() as o:
        go(a, SHORT, SHORT)
        there = HERE.replace("60", "45")
        eq([entries(a)[there]["watts"], "True" in str(o.known(a))], [top, False])


@test
def an_estimate_isnt_learned():
    """Worked out from what was learned here, with its origin, for its charger or for another FPS target: it has none, and only what a session decides there does."""
    a = game()
    with Origins() as o:
        go(a, POWER, POWER, "optimize")
        eq([known(o, a), m._tune_get(a, GOAL)["watts"]], [{"watts": True}, 17])
        with W.at(plugged=True):
            there = HERE.replace("|bat", "|ac")
            eq([m._tune_get(a, GOAL)["inherited"], m._tune_get(a, GOAL)["watts"]], ["context", 17])
            go(a, SHORT)
            eq([entries(a)[there].get("estimated"), known(o, a, there), origin.accredited({**held(o, a, there), **m._tune_get(a, GOAL)}, who(a, there))], [True, {}, False])
            go(a, SHORT)
            eq([entries(a)[there]["watts"], known(o, a, there), o.accredited(a)], [17, {"watts": False, "gfx": {S: True}}, {HERE: True, there: False}], "its watts came from there, and nobody decided them here")
            eq(by(o, a, "gfx", S, there), 4)
        eq(known(o, a), {"watts": True}, "and there it's as it was")
        whole(o)
    a = game()
    with Origins() as o:
        go(a, POWER, POWER, "optimize")
        B.run(m.Plugin().set_fps_target(a, 45))
        m._set_last(a, steam={"fps": 45, "watts": m._tune_get(a, GOAL)["watts"]}, fps_cap=45)
        eq(m._tune_get(a, GOAL)["inherited"], "fps")
        go(a, SHORT, SHORT)
        there = HERE.replace("60", "45")
        eq([known(o, a, there), o.accredited(a)[there]], [{"watts": False, "gfx": {S: True}}, False])
        whole(o)


# ---------------------------------------------------------------- whose it is

@test
def when_its_not_known_who_decided_it():
    """The value is learned all the same, and nobody says it is."""
    a = game()
    with Origins() as o:
        go(a, SHORT)
        late(a, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a), o.log[-1]["learned"], o.log[-1]["sid"]], [{S: "2"}, {"gfx": {S: False}}, [["gfx", S]], None])
        go(a, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a)], [{S: "3"}, {"gfx": {S: False}, "cpu_limited": False}], "nor what's concluded from checking that step")
    # nor what a whole session decides with the vote of one that wasn't
    a = game()
    with Origins() as o:
        late(a, SHORT)
        go(a, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a), [x[1:] for x in o.unsure]], [{S: "2"}, {"gfx": {S: False}}, [(("gfx", S), ELSEWHERE)]])
    # nor what's concluded from checking a step with one that wasn't
    a = game()
    with Origins() as o:
        go(a, SHORT, SHORT, "optimize")
        late(a, SHORT)
        eq(known(o, a), {"gfx": {S: True}})
        go(a, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a)], [{S: "3"}, {"gfx": {S: False}, "cpu_limited": False}])
    # or with votes that were there before anybody looked, nor with one that was changed since
    for how in ("before", "changed"):
        a = game()
        with Origins() as o:
            o.on = how == "changed"
            go(a, SHORT)
            o.on = True
            if how == "changed":
                retune(a, lambda g: g[HERE]["votes"][0].update(fps=47))
            go(a, SHORT)
            eq([entries(a)[HERE]["gfx"], known(o, a)], [{S: "2"}, {"gfx": {S: False}}], how)
    # an entry changed by who isn't followed: another version, or the bench not looking
    a = game()
    with Origins() as o:
        go(a, SPARE, SPARE, "optimize")
        o.on = False
        go(a, SPARE, SPARE)
        o.on = True
        eq([entries(a)[HERE]["lowered"], known(o, a)], [[15, 13], {"watts": False, "lowered": [False, False], "spent": True}], "the very one that was signed stands: it was learned here")
        go(a, "optimize", SPARE, SPARE)
        eq(known(o, a), {"watts": True, "lowered": [False, False, True], "spent": True})


def pair() -> int:
    """One whose menu has a single name for two settings: they're learned together."""
    a = game()
    f = m.PROFILES_DIR / f"{a}.json"
    d = json.loads(f.read_text())
    for e in d["presets"][GOAL]["files"]:
        e["label"] = "Same"
    f.write_text(json.dumps(d))
    return a


@test
def the_ones_that_go_along():
    """main.py says which ones move with a setting, also as it's lowered once its first step was checked: neither its answer nor the entry names them then."""
    a = pair()
    with Origins() as o:
        go(a, FAR, FAR)
        eq([entries(a)[HERE]["check"]["also"], known(o, a)], [[R], {"gfx": {S: True, R: True}}])
        go(a, "optimize", SHORT, SHORT, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a), [x[1:] for x in o.unsure]], [{S: "0", R: "0"}, {"gfx": {S: True, R: True}, "checked": True}, []])
        eq([by(o, a, "gfx", S), by(o, a, "gfx", R), o.accredited(a)], [6, 6, {HERE: True}])
        eq(o.log[-1]["learned"], [["gfx", S], ["gfx", R]])
        whole(o)
    # one that weren't named would be nobody's, and it'd be told
    a, tell = pair(), m._tell
    m._tell = lambda said, **k: tell(said, **{x: [y for y in v if R not in (y if isinstance(y, list) else y.values())] if x in ("decided", "moved") else v for x, v in k.items()})
    try:
        with Origins() as o:
            go(a, FAR, FAR)
            o.apart.clear()  # (that one it named by itself in its check: they don't agree)
            go(a, "optimize", SHORT, SHORT, "optimize", SHORT, SHORT)
            eq([known(o, a)["gfx"], o.accredited(a), o.unsure[-1][1:]], [{S: True, R: False}, {HERE: False}, (("gfx", R), "nobody says it was decided")])
    finally:
        m._tell = tell
    # an old entry that says they go together, and they don't now: it already had the value the other one gets
    a = game()
    retune(a, lambda g: g.update({HERE: {"gfx": {S: "2", R: "1"}, "mirrors": {S: [R]}, "checked": True, "place": ["rog_ally_x", "own", [1920, 1080]]}}))
    optimize(a)
    with Origins() as o:
        go(a, SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a)["gfx"]], [{S: "1", R: "1"}, {S: True, R: False}])
    # raised together, and then the menu tells them apart: the one that stays isn't of the session that lowers the other
    a = game(((S, "0"), (R, "0")))
    f = m.PROFILES_DIR / f"{a}.json"
    apart = f.read_text()
    d = json.loads(apart)
    for e in d["presets"][GOAL]["files"]:
        e["label"] = "Same"
    f.write_text(json.dumps(d))
    with Origins() as o:
        go(a, SPARE, SPARE)
        eq([entries(a)[HERE]["gfx"], known(o, a)], [{S: "1", R: "1"}, {"gfx": {S: True, R: True}, "mirrors": {S: True}, "raised": [True], "spent": True}])
        f.write_text(apart)
        go(a, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], by(o, a, "gfx", S), by(o, a, "gfx", R)], [{S: "0", R: "1"}, 4, 2])
        whole(o)
    a = pair()
    with Origins() as o:
        go(a, SHORT, SHORT, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a)], [{S: "3", R: "3"}, {"gfx": {S: True, R: True}, "cpu_limited": True}])
        whole(o)


@test
def on_a_console_nobody_knows():
    a = game()
    B.forget()
    try:
        with B.Unknown(), Origins() as o:
            go(a, SHORT, SHORT)
            way = next(k for k in entries(a) if entries(a)[k].get("gfx"))
            mark = m.INSTALL_MARK.read_text().strip()
            eq([known(o, a, way), mark in json.dumps(list(o.notes.values()))], [{"gfx": {S: True}}, False])
            was = saved(held(o, a, way)["origin"])
            m.INSTALL_MARK.write_text("damaged")
            eq([known(o, a, way), held(o, a, way)["origin"]], [{"gfx": {S: False}}, was], "with no mark that can be read nothing's known, and nothing's lost")
            m.INSTALL_MARK.write_text(mark)
            eq(known(o, a, way), {"gfx": {S: True}})
            B.forget()  # another installation, and all of it was brought there
            go(a, "optimize", SHORT)
            assert m.INSTALL_MARK.read_text().strip() != mark
            eq([known(o, a, way), o.accredited(a)[way]], [{"gfx": {S: False}}, False])
            go(a, SHORT)
            k = known(o, a, way)
            eq([entries(a)[way]["gfx"], k], [{S: "3"}, {"gfx": {S: False}, "cpu_limited": False}], "decided here, with what the other one had measured: nobody's")
            assert {x[2] for x in o.unsure} == {ELSEWHERE}, o.unsure
    finally:
        B.forget()


@test
def a_shortcut_that_opens_another_game():
    a = W.shortcut({W.UE_FILE: W.unreal_text()})
    assert B.run(m.Plugin().get_game(a))["can_apply_graphics"]
    W.ready(a)
    with Origins() as o:
        go(a, SHORT, SHORT)
        way = next(k for k in entries(a) if entries(a)[k].get("gfx"))
        was, first_known = saved(held(o, a, way)), known(o, a, way)
        assert first_known["gfx"] and all(first_known["gfx"].values()), first_known
        i, first = next((i, e) for i, (n, e) in enumerate(W.ALL) if n == a)
        second = first.parent.parent / "Another/Another.exe"
        second.parent.mkdir()
        second.write_bytes(b"MZ another game")
        try:
            W.ALL[i] = (a, second)
            W.write_shortcuts()
            go(a, SHORT)
            eq([known(o, a, way), "True" in str(o.known(a))], [{}, False], "it starts from nothing")
            # the first one's entry, put under the second's name by whoever: it isn't its own
            other = who(a, way)
            eq([other["game"] != f"{a}", origin.accredited(was, other)], [True, False])
        finally:
            W.ALL[i] = (a, first)
            W.write_shortcuts()
        go(a, STEADY)
        eq([known(o, a, way)["gfx"], held(o, a, way)["origin"]["gfx"]], [first_known["gfx"], was["origin"]["gfx"]], "and it's where it was as the first one's back")
        eq(o.wrote, [])


# ---------------------------------------------------------------- it changes nothing, and it isn't seen

@test
def looking_changes_nothing():
    """The same sessions with it and without it: what's learned, the history, the panel and the file are the same. And nothing of what's noted is in any of them, nor in the log."""
    lines, logs = [], {}

    class Log:
        def __getattr__(self, name):
            return lambda msg, *x, **k: lines.append(str(msg))
    seq = (SPARE, SPARE, "optimize", SPARE, SPARE, SHORT, "optimize", SHORT, SHORT, "optimize", SHORT, SHORT, "optimize", SHORT, SHORT)

    def story(on, a, seq=seq):
        lines.clear()
        with Origins() as o:
            o.on = on
            go(a, *seq)
        eq(o.wrote, [])
        logs[on] = [re.sub(rf"{a}|\d{{8}}-\d{{6}}-\d\d|\d{{4}}-\d\d-\d\d \d\d:\d\d", "", x) for x in lines]
        p = m.Plugin()
        out = plain([entries(a), B.run(p.get_game(a, True)), B.run(p.get_optimal(a, GOAL)), m._load_profile(a), B.rows(a)], a)
        return [out, B.file_of(a).read_text()], o
    log, m.decky.logger = m.decky.logger, Log()
    try:
        for make in (game, low, pair):
            a, b = make(), make()
            with_it, o = story(True, a)
            eq(with_it, story(False, b)[0], make.__name__)
            eq(logs[True], logs[False], "nor does the log say another thing")
            assert all(r["id"]["sid"] and "launch" in r["id"] for r in with_it[0][4]), "the history whole, with its sessions' names"
            seals = {x["of"] for n in o.notes.values() for x in walk(n)}
            assert len(o.log) >= 5 and seals, "there was something to note"
            kept = "\n".join(p.read_text(errors="replace") for root in {m.SESSIONS.parent, m.OPEN_SESSIONS.parent, m.STEAM, m.PROFILES_DIR} for p in root.rglob("*") if p.is_file())
            told = json.dumps([B.run(m.Plugin().get_game(a, True)), B.run(m.Plugin().get_optimal(a, GOAL))], default=str) + "\n".join(lines)
            eq([s for s in seals if s in kept or s in told], [], "no seal is kept, told or logged")
            eq([s for s in sids(a) if s in told or s in m.TUNE_FILE.read_text()], [], "nor the sessions' names")
            eq('"origin"' in json.dumps(entries(a)), False)
            # nor would they be, had they been in the entry, going through bare(); nor do they say whose they are
            for way, e in o.held(a).items():
                eq(origin.bare(e), entries(a)[way])
                assert not re.search(f"{a}|rog_ally|equilibrado|Video", json.dumps(walk(e.get("origin") or {}))), e.get("origin")
    finally:
        m.decky.logger = log


def walk(x) -> list:
    if isinstance(x, dict):
        return [x] if set(x) == {"sid", "of"} else [y for v in x.values() for y in walk(v)]
    return [y for v in x for y in walk(v)] if isinstance(x, list) else []


@test
def made_up_lives_against_what_was_really_decided():
    """Each value that's known says a session. Looked at apart, in the file as it was before that one and after it (the watching bench's own way of telling what was decided): it did
    decide something then, and it left that very value. What was there before anybody looked, never."""
    rnd, sure, of, kinds = random.Random(9), 0, 0, collections.Counter()
    for life in range(16):
        a = game(((S, rnd.choice("123")), (R, rnd.choice("123"))), W.TEXT.replace("ShadowQuality=3", f"ShadowQuality={rnd.choice('123')}"))
        seeded = life % 4 == 3
        if seeded:
            retune(a, lambda g: g.update({HERE: {"watts": 17, "lowered": [23, 21], "spent": "watts", "place": ["rog_ally_x", "own", [1920, 1080]]}}))
            optimize(a)
        left = {}  # {session: (what was held before it, and after it)}
        with Origins() as o:
            for _ in range(10):
                x = rnd.choice([SHORT, SHORT, FAR, SPARE, SPARE, SPARE, POWER, STEADY])
                for _ in range(rnd.choice([1, 2, 2])):
                    was = saved(entries(a).get(HERE) or {})
                    go(a, x)
                    left[sids(a)[-1]] = was, saved(entries(a).get(HERE) or {})
                    check(o, a, left)
                    k = known(o, a)
                    flat = [y for v in k.values() for y in (v.values() if isinstance(v, dict) else v if isinstance(v, list) else [v])]
                    sure, of = sure + sum(flat), of + len(flat)
                    if not seeded:
                        eq([o.accredited(a).get(HERE, True), o.unsure], [True, []], "all of it was seen being learned, and nothing's lost")
                    elif {23, 21} & set((entries(a)[HERE].get("lowered") or [])):
                        eq(o.accredited(a)[HERE], False)
                if rnd.random() < 0.7:
                    optimize(a)
            kinds.update((r["said"] or {}).get("kind") for r in o.log if r["how"] == "step")
            kinds.update(["again"] * sum(r["how"] == "again" and bool(r["was"].get("unspent")) and not r["now"].get("unspent") for r in o.log))
            eq(o.wrote, [])
    assert sure > 300 and of > sure and kinds["gfx"] >= 10 and kinds["power"] >= 10 and kinds["again"] >= 1, (sure, of, kinds)


def check(o, a, left: dict):
    e = held(o, a)
    for f, v in known(o, a).items():
        for key, ok in v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else [(None, v)]:
            if not ok:
                continue
            x, value = e["origin"][f] if key is None else e["origin"][f][key], e[f] if key is None else e[f][key]
            was, now = left[x["sid"]]
            if f in ("watts", "floor") and now.get("dir") == "back" and value == now.get("watts") and was.get("watts") != value:  # it went back to a limit: one that a session here had left
                assert any(q.get("lowered", []).count(value) > p.get("lowered", []).count(value) for p, q in left.values()), (f, value, "it was there from before")
            assert was != now, (f, key, "that session changed nothing")
            if f in origin.ROW:
                assert now.get(f, []).count(value) > was.get(f, []).count(value) or len(now[f]) == len(was[f]) and now[f][-1] == value, (f, value, was.get(f), now.get(f))
            else:
                then = now.get(f) if key is None else (now.get(f) or {}).get(key)
                assert m._same_value(then, value) if not isinstance(value, (list, dict, bool)) else then == value, (f, key, value, then)
                assert f == "spent" or f == "settled" and was.get("settled_as") != now["settled_as"] or (was.get(f) if key is None else (was.get(f) or {}).get(key)) != then, (f, key, "it was already so")


@test
def beside_the_watcher_s_own():
    """What the watcher goes by today, one seal for a whole entry: where all of it was seen being learned both say so; with something from before, the watcher says nothing of any of it."""
    a = game()
    with Watch() as w, Origins() as o:
        go(a, SPARE, SPARE, "optimize", SHORT, SHORT)
        e = entries(a)[HERE]
        eq([W.observed.learned_here(w.origins, W.way(a, w.said[-1]["rec"]), W.entry(W.way(a, w.said[-1]["rec"])), "rog_ally_x"), o.accredited(a)[HERE]], [True, True], str(e))
    a = game()
    retune(a, SHAPES["with its place"])
    optimize(a)
    with Watch() as w, Origins() as o:
        go(a, SHORT, SHORT, "optimize", SHORT, SHORT)
        eq([bool(w.origins), o.accredited(a)[HERE], "True" in str(known(o, a))], [False, False, True], "each value by itself says more, and all of it together the same")


def refuses(fn, what: str):
    """The bench, as it ends, says the two don't agree."""
    try:
        with Origins() as o:
            fn(o)
    except AssertionError as e:
        assert what in str(e), e
        return
    raise RuntimeError(f"it wasn't told: {what}")


@test
def the_bench_would_tell():
    """What main.py says it decided and what's worked out apart have to agree. Either of them saying another thing, it's told: neither is believed by itself."""
    import origin_bench as OB
    not_it = "isn't what it did"

    def old():
        a = game()
        retune(a, SHAPES["with its place"])
        optimize(a)
        return a
    seq = (SHORT, SHORT, "optimize", SHORT, SHORT)
    # one that takes what's there for decided, wherever it's from: each of the two sides
    real = OB.worked_out
    OB.worked_out = lambda change, was, now, rec, fresh=(): [("watts",)] if now.get("watts") else []
    try:
        a = old()
        refuses(lambda o: go(a, *seq), not_it)
    finally:
        OB.worked_out = real
    tell = m._tell
    for name, lies in {"what wasn't decided": lambda k: {**k, "decided": [["watts"], *k["decided"]]} if k.get("decided") else k, "less than it was": lambda k: {**k, "decided": k["decided"][1:]} if k.get("decided") else k,
                       "votes of others": lambda k: {**k, "votes": []} if "votes" in k else k, "not from where it was taken": lambda k: {**k, "taken": None}, "another kind": lambda k: {**k, "kind": "power"} if k.get("kind") == "gfx" else k, "older votes": lambda k: {**k, "votes": [{**v, "ago": 0} for v in k["votes"]]} if k.get("votes") else k,
                       "no vote": lambda k: {**k, "voted": False} if "voted" in k else k, "no looks": lambda k: {**k, "check": {**k["check"], "used": []}} if k.get("check") else k,
                       "one that moved, left out": lambda k: {**k, "moved": k["moved"][:-1]} if k.get("moved") else k, "its own vote": lambda k: {**k, "votes": [{"ago": 0, "vote": {"fps": 1}}, *k["votes"][1:]]} if k.get("votes") else k,
                       "it passed": lambda k: {**k, "check": {**k["check"], "event": "passed"}} if k.get("check") and k["check"]["event"] == "failed" else k,
                       "another start": lambda k: {**k, "check": {**k["check"], "base": 1}} if k.get("check") and k["check"]["event"] == "started" else k, "a look nobody took": lambda k: {**k, "check": None} if k.get("check") else k,
                       "a kind of nothing": lambda k: {**k, "kind": "power"} if "kind" in k and k["kind"] is None else k, "another check": lambda k: {**k, "check": {**k["check"], "before": "9"}} if k.get("check") and k["check"]["event"] != "started" else k, "moved from another": lambda k: {**k, "moved": [{**x, "was": "9"} for x in k["moved"]]} if k.get("moved") else k}.items():
        m._tell = lambda said, **k: tell(said, **lies(k))
        try:
            a = old() if name not in ("votes of others", "no looks", "another check", "it passed", "another start", "a look nobody took") else game()
            if name == "votes of others":  # (one of them wasn't seen whole: it's the votes that say it can't be known)
                refuses(lambda o: (late(a, SHORT), go(a, SHORT)), not_it)
            else:
                refuses(lambda o: go(a, *seq), not_it)
        finally:
            m._tell = tell
    # one that goes along, left out of what moved as it's undone, and that the entry had something of before
    m._tell = lambda said, **k: tell(said, **({**k, "moved": k["moved"][:1]} if k.get("kind") == "undo" else k))
    try:
        a = pair()
        retune(a, lambda g: g.update({HERE: {"gfx": {S: "3", R: "3"}, "place": ["rog_ally_x", "own", [1920, 1080]]}}))
        refuses(lambda o: go(a, SHORT, SHORT, "optimize", SHORT, SHORT), not_it)
    finally:
        m._tell = tell
    # what it says when there's nothing more to do, said again
    m._tell = lambda said, **k: tell(said, **({**k, "kind": "cause_pending"} if k.get("kind") == "cant_reach" else k))
    try:
        a = game(((S, "0"), (R, "0")), limit=30)
        go(a, SHORT, SHORT)
        refuses(lambda o: go(a, SHORT, SHORT), not_it)
    finally:
        m._tell = tell
    # nothing more to try, and the votes it was said with
    m._tell = lambda said, **k: tell(said, **({**k, "votes": []} if k.get("votes") else k))
    try:
        a = game(((S, "0"), (R, "0")), limit=30)
        refuses(lambda o: go(a, SHORT, SHORT), not_it)
    finally:
        m._tell = tell
    # an error of the bench's own isn't hidden, nor does it stop the backend
    a = game()
    OB.told = (lambda f: lambda *x, **k: 1 / 0)(told := OB.told)
    try:
        refuses(lambda o: go(a, SHORT, SHORT), "division")
        eq(entries(a)[HERE]["gfx"], {S: "2"})
    finally:
        OB.told = told


@test
def nothing_of_it_is_in_the_plugin():
    root = Path(__file__).resolve().parent.parent
    for f in (root / "main.py", *(root / "py_modules").rglob("*.py")):
        t = f.read_text()
        assert "origin_bench" not in t and (f.name == "transition.py" or not re.search(r"import[^\n]*\bsupport\b", t)), f
        assert f.name in ("support.py", "transition.py") or not re.search(r"import[^\n]*\borigin\b", t), f  # (that nobody brings either)


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb = e.__traceback__
            at = []
            while tb:
                if tb.tb_frame.f_code.co_filename == __file__:
                    at.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:700])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
