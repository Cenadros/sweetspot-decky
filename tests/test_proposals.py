"""One proposal at a time (advisor/proposals.py): block 06, block 07 and today's learning over the same made-up sessions. Pure.
Usage: python3 tests/test_proposals.py"""
import ast
import contextlib
import itertools
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
sys.path.insert(0, str(ROOT / "tests"))
from advisor import evidence, experiment as X, gains as G, powersearch, proposals as P, watching as W  # noqa: E402
from test_experiment import FILES, at, saved, ses, whole  # noqa: E402
from test_gains import FOUR, R, ROWS, S, T, TOP, read_by  # noqa: E402
from test_one_session import kept_now  # noqa: E402
from test_watching import close  # noqa: E402

TESTS, R2 = [], "Reflections2"
STEPS = powersearch.steps_of(7, 29, 2)
LIMITS = {"min_w": 7, "max_w": 29, "step_w": 2, "fps_lower": 45}
MID = {S: "2", R: "2", R2: "2", T: "2"}


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def gpu(n=2, values=TOP, **k):
    """They fell short with the GPU busy, and watts to spare."""
    return [close(values, 97, {}, **{"w": 10, "base": 50, **k}) for _ in range(n)]


def power(n=2, values=TOP, limit=15, **k):
    """They fell short having drawn all they were allowed."""
    return [close(values, 97, {}, **{"w": limit, "limit": limit, "base": 50, **k}) for _ in range(n)]


def spare(n=2, values=TOP, **k):
    """They held it, smoothly, with the GPU half idle."""
    return [close(values, 40, {}, **{"w": 9, "base": 62, **k}) for _ in range(n)]


def game(rows, values=TOP, goal="equilibrado", limit=15, limits=None, power_=None, **k):
    return {"goal": goal, "values": dict(values), "rows": ROWS, "whole": whole(values), "files": FILES, "limits": {**LIMITS, **(limits or {})}, "steps": STEPS,
            "power": {"limit": limit, "source": "steam", "auto": False, **(power_ or {})}, "context": evidence.same_config(rows[-1]) if rows else None, **k}


def choose(rows, g=None, log=None, **k):
    """Nothing given is changed, it's all JSON, it writes nothing, and it says the same once everything has gone out and come back."""
    g = g or game(rows)
    given = [rows, g, log, k]
    before = saved(given)
    out = P.choose(rows, g, log, **k)
    eq(saved(given), before, "what it's given isn't changed: neither is what's recommended")
    eq([out["writes"], saved(out) == out], [[], True])
    r, g2, l, k2 = saved(given)
    eq(P.choose(r, g2, l, **k2), out, "after a reload")
    return out


def says(o):
    p = o["proposal"]
    return p and (p["source"], p["moves"])


# ---------------------------------------------------------------- one card, or only today's

@test
def the_same_change_is_one_card():
    o = choose(gpu())
    eq([says(o), o["proposal"]["uncompared"], o["proposal"]["test"]["key"], o["said"]], [("test", {S: "2"}), True, S, "gpu"])
    # with the key that goes with it
    low = {**TOP, S: "0"}
    rows = gpu(values=low)
    o = choose(rows, game(rows, low))
    eq([says(o), o["proposal"]["uncompared"]], [("test", {R: "2", R2: "2"}), True])
    # without comparing only if it's all that Optimize would write
    eq(choose(rows, game(rows, low, pending=["Sky"]))["proposal"]["uncompared"], False)
    # more image, the same
    rows = spare(values=MID)
    o = choose(rows, game(rows, MID))
    eq([says(o), o["proposal"]["dir"], o["proposal"]["uncompared"], o["said"]], [("test", {R: "3", R2: "3"}), "up", True, "room"])


@test
def another_step_of_the_same_setting_is_only_todays():
    rows = gpu(base=30)  # very short: today goes two steps
    o = choose(rows)
    eq([says(o), o["proposal"]["test"], o["proposal"]["uncompared"], o["proposal"]["back"]], [("today", {S: "1"}), None, True, False])
    # with what the file would really end up with: its scale ends before, and it's the same change
    one = {**TOP, S: "1"}
    rows = gpu(base=30, values=one)
    eq(says(choose(rows, game(rows, one))), ("test", {S: "0"}))
    # its pair goes along
    low = {**TOP, S: "0"}
    rows = gpu(base=30, values=low)
    eq(says(choose(rows, game(rows, low))), ("today", {R: "1", R2: "1"}))
    # what the player set stays, by itself or as part of the pair, and what the menu hides too
    for k in ("fixed", "hidden"):
        if k == "fixed":
            eq(says(choose(rows, game(rows, low, fixed=[R2]))), ("today", {T: "0"}), "no half of a pair, from either: the next setting")
            o = choose(rows, game(rows, low, fixed=[R2, T]))
            eq([says(o), o["why"], o["passed"]], [None, "nothing_left", [{"source": "today", "key": R, "dir": "down", "why": "group_split"}]], "nor today's: with one of them theirs, the other isn't moved by itself")
        else:
            # hidden and not set by them, the plugin would write it all the same: that change isn't told by halves
            o = choose(rows, game(rows, low, hidden=[R2]))
            eq([says(o), o["passed"][0]], [("today", {T: "0"}), {"source": "today", "key": R, "dir": "down", "why": "mirror_hidden"}])
            eq([choose(rows, game(rows, low, hidden=[R2, T]))[q] for q in ("proposal", "why")], [None, "nothing_left"])
            eq(says(choose(rows, game(rows, low, hidden=[R2, T], fixed=[R2]))), None, "hidden, and set by them: the same")
        o = choose(rows, game(rows, low, **{k: [R, R2]}))
        eq([says(o), o["why"]], [("today", {T: "0"}), None])
        rows3 = gpu(base=30)
        eq(says(choose(rows3, game(rows3, **{k: [S]}))), ("today", {R: "1", R2: "1"}))
    # turned down, a smaller step of the same isn't offered next: the next setting is
    rows = gpu(base=30)
    o = choose(rows)
    log = P.answer([], o["proposal"], "refused")["log"]
    o = choose(rows, log=log)
    eq(says(o), ("today", {R: "1", R2: "1"}))
    eq(o["passed"], [{"source": "today", "key": S, "dir": "down", "why": "refused"}])


@contextlib.contextmanager
def by_halves():
    """As it was, the negative control: a step of some that go together is taken by the first one's value, whatever each of them has"""
    real = P._Choice.steps
    P._Choice.steps = lambda *x, **k: (-2, -1, 1)
    try:
        yield
    finally:
        P._Choice.steps = real


def of(table, rows, v, **k):
    return {**game(rows, v, **k), "rows": table}


SWAP = [{**r, "key": R2, "also": [R]} if r["key"] == R else r for r in ROWS]  # the same two, named by the other one


@test
def some_that_go_together_move_as_one_or_not_at_all():
    """docs/design/b06/GROUPS.md. Going down two steps or one, by either of the two: at another value, at one nobody knows, the player's or set by the game, neither is moved, and that's said. NEGATIVE CONTROL: as it was, one went up in a step to lower, and the unknown one was written over"""
    for main, other, table in ((R, R2, ROWS), (R2, R, SWAP)):
        for base in (30, 50):
            for value, more, before in (("0", {}, True), ("custom", {}, True), ("2", {}, True), ("3", {"fixed": [T, other]}, False), ("3", {"by_the_game": [other]}, False), ("3", {"by_the_game": [main]}, False)):
                v = {**TOP, S: "0", other: value}
                rows = gpu(base=base, values=v)
                g = of(table, rows, v, **{"fixed": [T], **more})
                o = choose(rows, g)
                eq([says(o), o["why"], o["passed"]], [None, "the_games" if "by_the_game" in more else "nothing_left", [{"source": "today", "key": main, "dir": "down", "why": "group_split"}]], (main, base, value, more))
                o = choose(rows, g, asked={"kind": "gfx", "key": main, "dir": "down"})
                eq([o["proposal"], o["why"], o["passed"]], [None, "cant_now", [{"source": "test", "key": main, "dir": "down", "why": "group_split"}]], "nor asked for")
                if before:
                    with by_halves():
                        eq(says(choose(rows, g)), ("today", dict.fromkeys((main, other), "1" if base == 30 else "2")), (main, base, value))
                # what goes by itself is offered all the same
                o = choose(rows, {**g, "fixed": [k for k in g["fixed"] if k != T]})
                eq([o["proposal"]["key"], set(o["proposal"]["moves"])], [T, {T}], (main, base, value, more))
            # the first one at a value nobody knows: it wasn't moved before either
            v = {**TOP, S: "0", main: "custom"}
            rows = gpu(base=base, values=v)
            eq(says(choose(rows, of(table, rows, v, fixed=[T]))), None)
            # CONTROL: alike, they go down as one, said another way too; and one that isn't in the file is no part of it
            for value in ("3", 3):
                v = {**TOP, S: "0", other: value}
                rows = gpu(base=base, values=v)
                eq(choose(rows, of(table, rows, v, fixed=[T]))["proposal"]["moves"], dict.fromkeys((main, other), "1" if base == 30 else "2"), (main, base, value))
            v = {k: x for k, x in {**TOP, S: "0"}.items() if k != other}
            rows = gpu(base=base, values=v)
            eq(says(choose(rows, of(table, rows, v, fixed=[T]))), ("today", {main: "1" if base == 30 else "2"}))


@test
def nor_to_raise():
    """With room to spare, the same: neither is raised, and the watts are looked at as with nothing to raise. NEGATIVE CONTROL: as it was, the other one was lowered in a step to raise"""
    for main, other, table in ((R, R2, ROWS), (R2, R, SWAP)):
        for value, more in (("3", {}), ("custom", {}), ("1", {"fixed": [S, other]}), ("1", {"by_the_game": [other]})):
            v = {S: "3", main: "1", other: value, T: "3"}
            rows = spare(values=v)
            g = of(table, rows, v, **{"fixed": [S], **more})
            o = choose(rows, g)
            eq([main in (o["proposal"] or {"moves": {}})["moves"], other in (o["proposal"] or {"moves": {}})["moves"]], [False, False], (main, value, more))
            assert {"source": "today", "key": main, "dir": "up", "why": "group_split"} in o["passed"], (main, value, more)
            if not more:
                with by_halves():
                    eq(says(choose(rows, g)), ("today", {main: "2", other: "2"}), (main, value))
        v = {S: "3", main: "1", other: "1", T: "3"}
        rows = spare(values=v)
        eq(choose(rows, of(table, rows, v, fixed=[S]))["proposal"]["moves"], {main: "2", other: "2"}, "CONTROL")


@test
def whatever_each_of_them_has():
    """Every pair of values, whoever set each, short or with room to spare: what's offered moves both, from the same, or neither. NEGATIVE CONTROL: as it was, some moved by halves, or from two values"""
    def tried():
        bad = moved = 0
        for a, b in itertools.product(("0", "1", "2", "3", "custom"), repeat=2):
            v = {S: "0", R: a, R2: b, T: "3"}
            for rows in (gpu(values=v), gpu(base=30, values=v), spare(values=v)):
                for theirs in ((), (R,), (R2,), (R, R2)):
                    for table in (ROWS, SWAP):
                        p = P.choose(rows, of(table, rows, v, fixed=[S, T, *theirs]))["proposal"]
                        touched = {R, R2} & set(p["moves"] if p else ())
                        moved += bool(touched)
                        bad += bool(touched) and (len(touched) < 2 or a != b or bool(theirs))
        return bad, moved > 0
    eq(tried(), (0, True))
    with by_halves():
        assert tried()[0] > 0


@test
def nor_going_back():
    """What was raised and no longer holds goes back as one if it's still one. With one of them the player's by now, that one stays, and the other goes back by itself, as the plugin does; at another value that nobody set, neither"""
    for main, other, table in ((R, R2, ROWS), (R2, R, SWAP)):
        for value, more, moves in (("3", [], {main: "2", other: "2"}), ("1", [other], {main: "2"}), ("custom", [other], {main: "2"}), ("1", [], None), ("custom", [], None)):
            v = {**TOP, S: "0", other: value}
            rows = gpu(values=v)
            g = of(table, rows, v, fixed=[T, *more], limits={"last_raised": main, "undo_first": "gfx"})
            o = choose(rows, g)
            eq(o["proposal"] and [o["proposal"]["moves"], o["proposal"]["back"]], moves and [moves, True], (main, value, more))
            if moves:
                p = choose(rows, {**g, "by_the_game": [other]})["proposal"]
                eq([p["moves"], p["back"]], [{main: "2"}, True], "Optimize puts back what's its own, and the game's stays where it is")


@test
def nor_going_back_with_the_first_the_players():
    """Raised as one, and the player's own on the one that names them. Without being told what they were raised to nothing's proposed: that the other one is at 3 doesn't say it. Told (observed.rest_up), the other one goes back a step from that, if it's still there. By either of the two, whatever theirs is"""
    for main, other, table in ((R, R2, ROWS), (R2, R, SWAP)):
        row = next(r for r in table if r["key"] == main)
        rest = {"key": main, "category": row["category"], "scale": row["scale"], "also": [other], "from": "3"}
        for value in ("1", "3", "custom"):
            v = {**TOP, S: "0", main: value}
            rows = gpu(values=v)
            g = of(table, rows, v, fixed=[T, main], limits={"last_raised": main, "undo_first": "gfx"})
            for alone in (g, {**g, "rows": [r for r in table if r["key"] != main]}):  # (observed.rows leaves it out)
                eq([choose(rows, alone)[k] for k in ("proposal", "why")], [None, "nothing_left"], (main, value, "not told"))
                p = choose(rows, {**alone, "rest": rest})["proposal"]
                eq([p["moves"], p["from"], p["to"], p["dir"], p["back"]], [{other: "2"}, "3", "2", "down", True], (main, value))
                # another one was raised last, it isn't where it was raised to, it's the player's too, or the menu hides it
                eq(choose(rows, {**alone, "rest": rest, "limits": {**alone["limits"], "last_raised": T}})["proposal"], None)
                for change, why in (({"rest": {**rest, "from": "2"}}, "group_split"), ({"fixed": [T, main, other]}, "group_split"), ({"hidden": [other]}, "mirror_hidden")):
                    o = choose(rows, {**alone, "rest": rest, **change})
                    eq([o["proposal"], o["passed"]], [None, [{"source": "today", "key": main, "dir": "down", "why": why}]], (main, value, change))
                eq(choose(rows, {**alone, "rest": 3})["why"], "game_unknown")
        # three of them, one hidden by the menu: neither of the others goes back, it's said, and the next setting is looked at
        for hidden, moves in (([T], {S: "2"}), ([], {other: "2", T: "2"})):
            v = {**TOP, T: "3", main: "1"}
            rows = gpu(values=v)
            three = {**of([r for r in table if r["key"] not in (main, T)], rows, v, fixed=[main], hidden=hidden, limits={"last_raised": main, "undo_first": "gfx"}), "rest": {**rest, "also": [other, T]}}
            o = choose(rows, three)
            eq([o["why"], o["proposal"] and o["proposal"]["moves"], [q["why"] for q in o["passed"]][:1]], [None, moves, ["mirror_hidden"] if hidden else []], (main, hidden))


@contextlib.contextmanager
def raising_the_games():
    """As it was, the negative control: one by itself that the game writes went up like any other"""
    real = P._Choice.steps
    P._Choice.steps = lambda c, r, locked, undo=False: (-2, -1, 1) if not undo and not r.get("also") else real(c, r, locked, undo)
    try:
        yield
    finally:
        P._Choice.steps = real


@test
def one_that_the_game_writes_isnt_raised():
    """docs/design/b06/APPLIED.md, "A step up": Optimize doesn't write it, so it'd be raised in vain. By itself and by being asked, and it's said why. NEGATIVE CONTROL: as it was, it was offered"""
    ask = {"kind": "gfx", "key": S, "dir": "up"}
    for value in ("0", "1", "2"):
        v = {**TOP, S: value}
        rows = spare(values=v)
        alone = game(rows, v, fixed=[T, R, R2], by_the_game=[S])
        for asked, source in ((None, "today"), (ask, "test")):
            o = choose(rows, alone, asked=asked)
            assert S not in ((o["proposal"] or {}).get("moves") or {}), (value, asked, o["proposal"])
            eq([q for q in o["passed"] if q["key"] == S], [{"source": source, "key": S, "dir": "up", "why": "the_games"}], (value, asked))
            with raising_the_games():
                eq(choose(rows, alone, asked=asked)["proposal"]["moves"], {S: str(int(value) + 1)}, (value, asked))
            # CONTROL: nobody's, it goes up
            eq(choose(rows, {**alone, "by_the_game": []}, asked=asked)["proposal"]["moves"], {S: str(int(value) + 1)}, (value, asked))
        # what comes instead, with nothing else to raise, is what came with it at its most: the watts, by the same rule
        o, top = choose(rows, alone), choose(spare(), game(spare(), fixed=[T, R, R2]))
        eq([says(o), o["proposal"]["kind"]], [says(top), "power"])
        # another one that can go up does
        v = {**v, R: "1", R2: "1"}
        rows = spare(values=v)
        eq(choose(rows, game(rows, v, fixed=[T], by_the_game=[S]))["proposal"]["moves"], {R: "2", R2: "2"}, value)
    # at its most, there's nothing to say of it
    eq([q for q in choose(spare(), game(spare(), by_the_game=[S]))["passed"] if q["key"] == S], [])


@test
def down_the_games_isnt_why():
    """S has a row of its own and another one names it: by halves it isn't lowered. Its row doesn't name anything else, so what's said is that the game writes it, up or down"""
    table = [r if r["key"] != T else {**r, "also": [S]} for r in ROWS]
    for v, rows, dir_, why in (({**TOP, S: "2"}, gpu, "down", "the_games"), ({**TOP, S: "1"}, spare, "up", "the_games")):
        rows = rows(values=v)
        o = choose(rows, of(table, rows, v, fixed=[R, R2], by_the_game=[S]), asked={"kind": "gfx", "key": S, "dir": dir_})
        eq([o["proposal"], [q["why"] for q in o["passed"] if q["key"] == S]], [None, [why]], dir_)


@contextlib.contextmanager
def lowering_the_games():
    """As it was, the negative control: one by itself that the game writes went down like any other"""
    real = P._Choice.steps
    P._Choice.steps = lambda c, r, locked, undo=False: (-2, -1) if not undo and not r.get("also") else real(c, r, locked, undo)
    try:
        yield
    finally:
        P._Choice.steps = real


DOWN, MORE = {"kind": "gfx", "key": S, "dir": "down"}, {"kind": "power", "key": "watts", "dir": "up"}


@test
def one_that_the_game_writes_isnt_lowered():
    """docs/design/b06/APPLIED.md, "A step down": Optimize doesn't write it. By itself and by being asked, and it's said why. Nothing's asked for in its place, and it isn't said that there's nothing left. NEGATIVE CONTROL: as it was, it was offered. CONTROL: nobody's, it's lowered"""
    for value in ("1", "2", "3"):
        v = {**TOP, S: value}
        for base in (50, 30):
            rows = gpu(values=v, base=base)
            g = game(rows, v, fixed=[T, R, R2], by_the_game=[S])
            for limit in (None, {"max_w": 15}, {"max_w": None}):  # with watts left, without, and nobody knowing
                o = choose(rows, {**g, "limits": {**g["limits"], **(limit or {})}})
                eq([o["proposal"], o["why"], o["passed"]], [None, "the_games", [{"source": "today", "key": S, "dir": "down", "why": "the_games"}]], (value, base, limit))
            o = choose(rows, g, asked=DOWN)
            eq([o["proposal"], o["why"], o["passed"]], [None, "cant_now", [{"source": "test", "key": S, "dir": "down", "why": "the_games"}]], (value, base))
            eq(choose(rows, g, asked=MORE)["proposal"], None, "nor the watts for being asked: nothing says that they'd help")
            for asked in (None, DOWN):
                with lowering_the_games():
                    assert S in choose(rows, g, asked=asked)["proposal"]["moves"], (value, asked)
                assert S in choose(rows, {**g, "by_the_game": []}, asked=asked)["proposal"]["moves"], (value, asked)
            # what Optimize would write of it says nothing: neither that it's at its lowest, nor where a step would start from
            for writes in ("0", "3"):
                eq(choose(rows, {**g, "writes": {S: writes}})["why"], "the_games", (value, writes))
            # the player's too, or hidden by the menu: it's left alone by that, as it was
            for more in ({"fixed": [S, T, R, R2]}, {"hidden": [S]}):
                eq([choose(rows, {**g, **more})[k] for k in ("proposal", "why", "passed")], [None, "nothing_left", []], (value, more))


@test
def the_games_at_its_lowest():
    """Known by what the file has: there's nothing left, as with nobody's. At a value nobody knows, not in the file, of no scale, or with no row, it isn't known"""
    def why(v, **more):
        rows = gpu(values=v)
        o = choose(rows, {**game(rows, v, fixed=[T, R, R2], by_the_game=[S]), **more})
        eq(o["proposal"], None)
        return o["why"]
    low = {**TOP, S: "0"}
    others = [r for r in ROWS if r["key"] != S]
    eq([why(low), why({**TOP, S: 0}), why(low, writes={S: "3"}), why(low, by_the_game=[])], ["nothing_left"] * 4)
    eq([why({**TOP, S: "custom"}), why({**TOP, S: "9"}), why({k: x for k, x in TOP.items() if k != S}), why(low, rows=others), why(low, rows=[*others, {"key": S, "category": "shadows", "scale": None}])], ["the_games"] * 5)
    # one with no row, by its own name and not its section's: no graphics that cost, or the player's too
    for key, more, told in (("Fullscreen", {}, "nothing_left"), ("Shadow/Fullscreen", {}, "nothing_left"), ("Software\\SoundCo|ShadowQuality", {}, "the_games"), ("Sound/ShadowQuality", {}, "the_games"), ("Sound/ShadowQuality", {"fixed": [T, R, R2, "Sound/ShadowQuality"]}, "nothing_left")):
        eq(why(low, by_the_game=[key], **more), told, (key, more))
    # its own row's scale, and not another's that names it
    back = {**next(r for r in ROWS if r["key"] == T), "also": [S], "scale": {"kind": "scale", "order": ["3", "2", "1", "0"]}}
    eq([why({**low, T: "3", S: v}, rows=[back, *(r for r in ROWS if r["key"] not in (T,))], fixed=[R, R2, T]) for v in ("0", "3")], ["nothing_left", "the_games"])


@test
def another_one_goes_down_all_the_same():
    """What's Optimize's is offered as with S out of the way by being the player's, tested or not, and asked for"""
    for v in (TOP, {**TOP, S: "1"}, {**TOP, R: "1", R2: "1"}):
        for base in (50, 30):
            rows = gpu(values=v, base=base)
            for asked in (None, {**DOWN, "key": R}, {**DOWN, "key": T}):
                a, b = choose(rows, game(rows, v, by_the_game=[S]), asked=asked), choose(rows, game(rows, v, fixed=[S]), asked=asked)
                eq(a["proposal"], b["proposal"], (v, base, asked))
                assert a["proposal"] and S not in a["proposal"]["moves"], (v, base, asked)


@test
def some_that_go_with_the_games():
    """Neither moves, and it could go down unless both are known to be at their lowest. One that isn't in the file, and is the game's, leaves the other one out too: it isn't known"""
    for main, other, table in ((R, R2, ROWS), (R2, R, SWAP)):
        for theirs in ([main], [other], [main, other]):
            for a, b, why in (("3", "3", "the_games"), ("0", "3", "the_games"), ("3", "0", "the_games"), ("0", "0", "nothing_left")):
                v = {**TOP, S: "0", main: a, other: b}
                rows = gpu(values=v)
                eq([choose(rows, of(table, rows, v, fixed=[T], by_the_game=theirs))[k] for k in ("proposal", "why")], [None, why], (main, theirs, a, b))
        v = {k: x for k, x in {**TOP, S: "0"}.items() if k != other}
        rows = gpu(values=v)
        for asked, source in ((None, "today"), ({**DOWN, "key": main}, "test")):
            o = choose(rows, of(table, rows, v, fixed=[T], by_the_game=[other]), asked=asked)
            eq([o["proposal"], o["why"], o["passed"]], [None, "cant_now" if asked else "the_games", [{"source": source, "key": main, "dir": "down", "why": "the_games"}]], (main, asked))


@test
def the_watts_come_of_what_was_measured():
    """Short of power, or a limit that held before: the same as with nobody's, whatever S could do. With none left to give, it's S that's left out"""
    for v in (TOP, {**TOP, S: "1"}):
        for rows, more in ((power(values=v), {}), (spare(values=v, limit=17) + power(values=v, limit=15), {"limits": {"last_lowered": 17}}), (spare(values=v, limit=17) + gpu(values=v), {"limits": {"last_lowered": 17}})):
            a, b = (choose(rows, game(rows, v, fixed=[T, R, R2], by_the_game=x, **more)) for x in ([S], []))
            eq(a["proposal"]["kind"], "power", (v, more))
            eq(a["proposal"], b["proposal"], (v, more))
        rows = power(values=v)
        eq([choose(rows, game(rows, v, fixed=[T, R, R2], by_the_game=[S], limits={"max_w": 15}))[k] for k in ("proposal", "why")], [None, "the_games"], v)


@test
def only_whats_optimizes_goes_back():
    """A raise of S, that the game writes by now, can't be put back: it isn't offered, and what else was spent is. Of some raised as one, the ones that are Optimize's go back, and the game's stays; if it's the first one that's the game's, only while it's still where the others are"""
    v = {**TOP, S: "2"}
    rows = spare(values=v, limit=17) + gpu(values=v)
    g = game(rows, v, fixed=[T, R, R2], limits={"last_raised": S, "undo_first": "gfx"})
    eq([says(choose(rows, g)), choose(rows, g)["proposal"]["back"]], [("today", {S: "1"}), True], "CONTROL: nobody's")
    rows = gpu(values=v)
    o = choose(rows, game(rows, v, fixed=[T, R, R2], by_the_game=[S], limits={"last_raised": S, "undo_first": "gfx"}))
    eq([o["proposal"], o["why"], {q["why"] for q in o["passed"]}], [None, "the_games", {"the_games"}])
    rows = spare(values=v, limit=17) + gpu(values=v)
    o = choose(rows, {**g, "by_the_game": [S], "limits": {**g["limits"], "last_lowered": 17}})
    eq([o["proposal"]["moves"], o["proposal"]["back"]], [{"watts": 17}, True])
    for main, other, table in ((R, R2, ROWS), (R2, R, SWAP)):
        for theirs, there, moves in ((other, "3", {main: "2"}), (other, "1", {main: "2"}), (main, "3", {other: "2"}), (main, "1", None)):
            v = {**TOP, S: "0", theirs: there}
            rows = gpu(values=v)
            for hidden in ([], [other]) if theirs == other else ([],):  # (hidden by the menu too: it isn't Optimize's to write either way. With the first one hidden, none of it moves, whoever writes it)
                o = choose(rows, of(table, rows, v, fixed=[T], hidden=hidden, by_the_game=[theirs], limits={"last_raised": main, "undo_first": "gfx"}))
                eq(o["proposal"] and [o["proposal"]["moves"], o["proposal"]["back"], o["proposal"]["from"], o["proposal"]["key"]], moves and [moves, True, "3", next(iter(moves))], (main, theirs, there, hidden))


@test
def a_test_of_what_the_game_writes_by_now():
    """It can be stopped, and going back isn't offered, nor half of a pair, going on or over. CONTROL: another one the game's"""
    for pair, mid, keys in ((False, {**TOP, S: "2"}, [S]), (True, {**TOP, S: "0", R: "2", R2: "2"}, [R, R2])):
        rows, e, x = tested(True, {**TOP, S: "0"}) if pair else tested(True)
        eq(e["keys"], keys)
        now = gpu(values=mid)
        for theirs in (*([k] for k in keys), keys):
            eq(choose(rows + now, game(now, mid, by_the_game=theirs), test=x)["exits"], [{"do": "stop"}], theirs)
            eq(choose(rows + now, game(now, mid, by_the_game=theirs), test=X.stop(x))["undecided"], [], theirs)
        put = {**mid, keys[0]: "3"}  # it leaves its own value: over, as if the player had changed it
        o = choose(rows + now, game(gpu(values=put), put, by_the_game=[keys[0]]), test=x)
        eq([o["edited"], o["exits"], o["undecided"]], [[keys[0]], [], []])
        g = game(now, mid, by_the_game=[T])
        eq([[q["do"] for q in choose(rows + now, g, test=x)["exits"]], [q["do"] for q in choose(rows + now, g, test=X.stop(x))["undecided"]]], [["stop", "stop_and_back"], ["back", "mine"]])


@test
def nothing_offered_ever_moves_the_games():
    """Whatever each has, whoever set it, what was raised last, short or with room, by itself or asked for. NEGATIVE CONTROL: as it was"""
    def tried():
        bad = moved = 0
        for a, b in itertools.product(("0", "1", "3", "custom"), repeat=2):
            v = {S: a, R: b, R2: "3", T: "3"}
            for rows in (gpu(values=v), power(values=v), spare(values=v)):
                for theirs in ([S], [R], [R2], [S, R2]):
                    for last in (None, S, R):
                        for asked in (None, DOWN, {**DOWN, "key": R}):
                            for searching in (False, True):
                                o = P.choose(rows, game(rows, v, by_the_game=theirs, limits={"last_raised": last, "undo_first": "gfx"}), asked=asked, searching=searching)
                                for p in (o["proposal"], *(n.get("proposal") for n in o["notices"])):
                                    moved += bool(p)
                                    bad += bool(p and set(p["moves"]) & set(theirs))
        return bad, moved > 100
    eq(tried(), (0, True))
    with lowering_the_games():
        assert tried()[0] > 0


@test
def one_said_in_two_rows():
    """The other one has a row of its own that doesn't name the first, or the first comes twice: never by halves, in any order. NEGATIVE CONTROL: as it was, by halves"""
    v = {**TOP, S: "0"}
    alone = {k: x for k, x in next(r for r in ROWS if r["key"] == R).items() if k != "also"}
    halves = 0
    for more in ({**alone, "key": R2}, alone):
        for table in ([*ROWS, more], [more, *ROWS]):
            for base in (30, 50):
                rows = gpu(base=base, values=v)
                g = of(table, rows, v, fixed=[T])
                for asked in (None, *({"kind": "gfx", "key": k, "dir": "down"} for k in (R, R2))):
                    p = choose(rows, g, asked=asked)["proposal"]
                    assert not p or set(p["moves"]) == {R, R2}, (more["key"], base, asked, p)
                    with by_halves():
                        p = choose(rows, g, asked=asked)["proposal"]
                        halves += bool(p) and set(p["moves"]) != {R, R2}
    assert halves
    # CONTROL: with the whole one first, it's offered
    rows = gpu(values=v)
    eq(choose(rows, of([*ROWS, {**alone, "key": R2}], rows, v, fixed=[T]))["proposal"]["moves"], {R: "2", R2: "2"})


@test
def its_told_where_its_the_reason():
    """Also with the power short and no more of it to give; not of what wouldn't be raised anyhow"""
    v = {**TOP, S: "0", R2: "0"}
    rows = power(values=v, limit=29)
    o = choose(rows, game(rows, v, limit=29, limits={"max_w": 40}, fixed=[T]))
    eq([o["proposal"], o["said"]], [None, "power"])
    assert {"source": "test", "key": R, "dir": "down", "why": "group_split"} in o["passed"], o["passed"]
    v = {S: "3", R: "1", R2: "0", T: "3"}
    rows = spare(values=v)
    for more in ({"cap": True}, {"category": "textures"}):
        o = choose(rows, of([{**r, **more} if r["key"] == R else r for r in ROWS], rows, v, fixed=[S]))
        eq([q for q in o["passed"] if q["why"] == "group_split"], [], more)


@test
def another_setting_is_the_one_that_is_known_to_give():
    ctx, base = G.context(gpu(1)[0]), G.propose(ROWS, TOP, {}, G.context(gpu(1)[0]))
    flat = {"state": "same", "why": "noise", "confidence": "strong", "held": [0, 0]}
    notes = G.conclude({}, base, flat, ctx)
    o = choose(gpu(), notes=notes)
    eq([says(o), o["proposal"]["uncompared"]], [("test", {R: "2", R2: "2"}), False], "shadows gave nothing here: it isn't today's change, that lowers them, and can't be applied as if it were")


@test
def with_nothing_to_compare_by_it_is_todays():
    rows = gpu()
    for k in ({"whole": None}, {"whole": whole(MID)}, {"files": {S: None}, "whole": {}}):
        o = choose(rows, game(rows, **k))
        eq([says(o), o["proposal"]["test"], o["proposal"]["uncompared"]], [("today", {S: "2"}), None, True], str(k)[:60])
        eq(o["passed"], [{"source": "test", "key": S, "dir": "down", "why": "graphics_unknown"}])


@test
def an_unknown_consoles_by_this_installations_mark():
    """Nothing's proposed from sessions that aren't known to be this one's."""
    mark = "a" * 32
    for seal, has, want in ((mark, mark, ("test", {S: "2"})), (mark, None, None), ("b" * 32, mark, None), (None, mark, None)):
        rows = at(gpu(), seal)
        o = choose(rows, game(rows, mark=has))
        eq([says(o), o["why"]], [want, None if want else "not_enough"], f"{seal} {has}")


@test
def another_installations_limits_arent_gone_by():
    """The watts too, whoever asks: by itself, asked for, with the search open, and to get back what held."""
    a, b = "a" * 32, "b" * 32
    mine, theirs = at(power(limit=15), a), at(power(limit=19), b)
    g = game(mine, mark=a)
    ways = ({}, {"searching": True}, {"asked": {"kind": "power", "dir": "up"}})
    for k in ways:
        alone = choose(mine, g, **k)
        eq(says(alone), ("limit", {"watts": 17}), str(k))
        for rows in (theirs + mine, mine + theirs, at(power(limit=19), None) + mine):
            eq(choose(rows, g, **k), alone, f"{k}: as if they weren't there")
    # 19 held, there: it isn't what to get back to here
    held = at(spare(limit=19), b)
    for k in ways:
        eq(choose(held + mine, g, **k), choose(mine, g, **k), str(k))
    own = at(spare(limit=19), a)
    eq([says(choose(own + mine, g)), choose(own + mine, g)["proposal"]["back"]], [("limit", {"watts": 19}), True], "this one's is")
    # and they still count to tell which are one session: the same one told in two ways is nobody's
    two = [*mine, *({**saved(r), "fps": 7, "id": {k: v for k, v in r["id"].items() if k != "install"}} for r in mine)]
    eq([says(choose(two, g, **k)) for k in ways], [None] * 3)


@test
def another_installations_test_isnt_gone_on_with_here():
    a, b = "a" * 32, "b" * 32
    rows = at(gpu(), a)
    g = game(rows, mark=a)
    e = choose(rows, g)["proposal"]["test"]
    x = X.accept(X.offer("t", e, TOP, [G.print_of(rows[0]), e["config"]], g["whole"], FILES, G.context(rows[-1]), rows, a), 0)
    eq(choose(rows, g, test=x)["why"], "test_open")
    here = at(gpu(), b)
    o = choose(here, game(here, mark=b), test=x)
    eq([o["exits"], says(o)], [[], ("test", {S: "2"})], "another's holds nothing here")
    # undone by the player there: it's as turned down for that one, and says nothing here
    undone = X.edited(X.applied(x, 1, a), [S])
    eq([says(choose(rows, g, test=undone))[1], says(choose(here, game(here, mark=b), test=undone)), says(choose(here, game(here, mark=b)))], [{R: "2", R2: "2"}, ("test", {S: "2"}), ("test", {S: "2"})])
    # (its own, damaged and with only the way back left, still says it was undone)
    eq(says(choose(rows, g, test={**saved(undone), "known": [[1]]}))[1], {R: "2", R2: "2"})
    low = {**TOP, S: "2"}
    here = at(gpu(values=low), b)
    o = choose(here, game(here, low, mark=b), test=X.applied(x, 1, a))
    eq([[u["do"] for u in o["undecided"]], o["exits"]], [["back", "mine"], []])


@test
def another_installations_answers_arent_gone_by():
    """What was turned down, applied or ended on another console says nothing here; and it's kept, in case its mark is back."""
    a, b = "a" * 32, "b" * 32
    mine, theirs = at(gpu(), a), at(gpu(), b)
    ga, gb = game(mine, mark=a), game(theirs, mark=b)
    p = choose(mine, ga)["proposal"]
    for how in ("refused", "applied", "ended"):
        log = saved(P.answer([], p, how, a)["log"])
        eq([len(log), "of" in log[0], a in json.dumps(log)], [1, True, False], how)
        here, there = says(choose(mine, ga, log=log)), says(choose(theirs, gb, log=log))
        eq([here != says(choose(mine, ga)), there], [True, says(choose(theirs, gb))], how)
        # from before there was a mark, altered since, or signed for another answer
        for odd in ({k: v for k, v in log[0].items() if k != "of"}, {**log[0], "said": None}, {**log[0], "of": "x"}, {**log[0], "of": P.answer([], p, "applied" if how != "applied" else "ended", a)["log"][0]["of"]}):
            eq(says(choose(mine, ga, log=[odd])), says(choose(mine, ga)), f"{how} {str(odd)[-40:]}")
    # both on one log: each goes by its own, and reads the other's back as it was
    log = P.answer(P.answer([], p, "refused", a)["log"], choose(theirs, gb)["proposal"], "refused", b)["log"]
    eq([len(log), P.read(saved(log)), P.read(saved(log), a), P.read(saved(log), b)], [2, log, log, log])
    eq([says(choose(mine, ga, log=log)), says(choose(theirs, gb, log=log))], [says(choose(mine, ga, log=log[:1])), says(choose(theirs, gb, log=log[1:]))])
    # answered with no mark: noted, and gone by for nobody. What's recommended is what they accepted, all the same
    o = P.answer([], p, "applied")
    eq([len(o["log"]), "of" in o["log"][0], o["recommend"], says(choose(mine, ga, log=o["log"]))], [1, False, {S: "2"}, says(choose(mine, ga))])
    # however many of another's there are, they don't take the place of its own, nor its own of theirs
    many = [{**log[1], "to": str(n)} for n in range(P.MOST + 20)]
    many = [{**e, "of": P._sign(e, b)} for e in many]
    kept_ = P.read([log[0], *many], a)
    eq([kept_[0], len(kept_), len(P.read([log[0], *many])), len(P.read([log[0], *many], b))], [log[0], P.MOST + 1, P.MOST + 21, P.MOST + 1])
    # a known console's: no signature, whatever the mark is
    known = gpu()
    q = choose(known)["proposal"]
    eq([P.answer([], q, "refused", m)["log"] for m in (a, b)], [P.answer([], q, "refused")["log"]] * 2)
    eq("of" in P.answer([], q, "refused", a)["log"][0], False)


@test
def another_installations_learning_isnt_gone_by():
    """What had been recommended there: raised, lowered, its floor, and what didn't hold. The way back to what held here is still there, by its own sessions."""
    a, b = "a" * 32, "b" * 32
    rows = at(power(), a)
    learned = {**LIMITS, "last_raised": R}
    g = lambda m, limits, rows=rows, *x, **k: game(rows, *x, mark=m, limits=limits, **k)  # noqa: E731
    want = ("today", {R: "2", R2: "2"})
    eq(says(choose(rows, g(a, W.sign_learned(learned, a)))), want)
    for limits in (learned, W.sign_learned(learned, b), {**W.sign_learned(learned, a), "last_raised": S}, {**learned, "of": 3}):
        eq(says(choose(rows, g(a, limits))), says(choose(rows, g(a, {}))), str(limits)[-50:])
    eq([W.sign_learned(learned, None), W.sign_learned({**learned, "of": "x"}, None)], [learned, learned])
    held = at(spare(limit=17), a) + at(power(limit=15), a)
    o = choose(held, g(a, {"last_lowered": 19}, held))
    eq([says(o)[1], o["proposal"]["back"]], [{"watts": 17}, True], "to what it saw hold, not to what another had")
    # its floor, and what was raised once and didn't hold
    down = at(spare(values=MID, goal="bateria"), a)
    eq([says(choose(down, g(a, x, down, MID, "bateria"))) for x in ({"floor": 15}, W.sign_learned({**LIMITS, "floor": 15}, b))], [says(choose(down, g(a, {}, down, MID, "bateria")))] * 2)
    assert says(choose(down, g(a, W.sign_learned({**LIMITS, "floor": 15}, a), down, MID, "bateria"))) != says(choose(down, g(a, {}, down, MID, "bateria")))
    up = at(spare(values=MID, goal="calidad"), a)
    free = says(choose(up, g(a, {}, up, MID, "calidad")))
    no = {**LIMITS, "no_raise": [next(iter(free[1]))]}
    eq([says(choose(up, g(a, x, up, MID, "calidad"))) == free for x in (no, W.sign_learned(no, b), W.sign_learned(no, a))], [True, True, False])
    # a known console: signed or not, the same
    known = power()
    eq(len({json.dumps(choose(known, game(known, limits=x, mark=m))) for x in (learned, W.sign_learned(learned, a)) for m in (a, b, None)}), 1)


@test
def what_puts_a_session_in_doubt_is_seen_before_whose_it_is():
    """On a known console too: the copies in evidence.json don't say where they were played, and one that tells another story counts against its session."""
    rows = gpu()
    assert says(choose(rows)), "without them, it's proposed"
    for change in ({"fps": 7}, {"id": {**rows[0]["id"], "part": 2, "doubt": "resumed"}}):
        o = choose([*rows, *({**kept_now(r), **change, **({"id": {**r["id"], **{k: v for k, v in change["id"].items() if k != "sid"}}} if "id" in change else {})} for r in rows)], game(rows))
        eq([says(o), o["why"]], [None, "not_enough"], str(change)[:30])
    mark = "a" * 32
    mine = at(gpu(), mark)
    halves = [{**saved(r), "at": "2026-12-30 10:0" + str(n), "id": {k: v for k, v in {**r["id"], "part": 2, "doubt": "resumed"}.items() if k != "install"}} for n, r in enumerate(mine)]
    eq(says(choose([*mine, *halves], game(mine, mark=mark))), None, "their other half had no seal: they're halves all the same")


# ---------------------------------------------------------------- getting it back comes first

@test
def performance_first():
    # short for want of power: a step up. By the player's own limit, or at the most: lighter graphics
    rows = power()
    eq(says(choose(rows)), ("limit", {"watts": 17}))
    for g in (game(rows, power_={"manual": True}), game(rows, steps=[])):
        eq(says(choose(rows, g)), ("test", {S: "2"}))
    top = gpu(limit=29, w=29)
    eq(says(choose(top, game(top, limit=29))), ("test", {S: "2"}))
    # turned down, too
    log = P.answer([], choose(rows)["proposal"], "refused")["log"]
    eq(says(choose(rows, log=log)), ("test", {S: "2"}))
    # all at its lowest and power left unused: nothing that's known to help
    bottom = {S: "0", R: "0", R2: "0", T: "0"}
    rows = gpu(values=bottom)
    o = choose(rows, game(rows, bottom))
    eq([says(o), o["why"], o["notices"]], [None, "nothing_left", [{"kind": "short", "cause": "gpu"}]])


@test
def what_held_is_got_back_before_anything_else():
    # the limit it was lowered from, by today's learning or by what block 07 saw
    rows = spare(limit=17) + power(limit=15)
    for limits in ({"last_lowered": 17}, {}):
        o = choose(rows, game(rows, limits=limits))
        eq([says(o)[1], o["proposal"]["back"]], [{"watts": 17}, True], str(limits))
    # the setting it raised last, though it's the power that's short
    rows = power()
    o = choose(rows, game(rows, limits={"last_raised": R}))
    eq([says(o), o["proposal"]["back"], o["proposal"]["test"]], [("today", {R: "2", R2: "2"}), True, None])
    # even with a cause nobody knows
    rows = [close(TOP, 80, {}, w=10, base=50) for _ in range(2)]
    eq([choose(rows)[k] for k in ("proposal", "why", "said")], [None, "cause_unknown", "unknown"])
    eq(says(choose(rows, game(rows, limits={"last_raised": R}))), ("today", {R: "2", R2: "2"}))
    # it's another's limit: not by the watts, and what else can be done still is
    rows = spare(limit=17) + power(limit=15)
    o = choose(rows, game(rows, limits={"last_lowered": 17}, power_={"manual": True}))
    eq(says(o), ("test", {S: "2"}))
    # what was applied once doesn't bar the way back; turned down, it does
    rows = spare(limit=17) + power(limit=15)
    g = game(rows, limits={"last_lowered": 17})
    p = choose(rows, g)["proposal"]
    eq(says(choose(rows, g, P.answer([], p, "applied")["log"])), ("today", {"watts": 17}))
    eq(says(choose(rows, g, P.answer([], p, "refused")["log"])), ("test", {S: "2"}))


@test
def spending_only_when_it_is_known_to_hold():
    rows = spare()
    eq(says(choose(rows)), ("limit", {"watts": 13}), "all at its most but what's never raised")
    rows = spare(values=MID, goal="bateria")
    eq(says(choose(rows, game(rows, MID, "bateria"))), ("limit", {"watts": 13}))
    rows = spare(values=MID, goal="bateria")
    o = choose(rows, game(rows, MID, "bateria", limits={"floor": 15}))
    eq([says(o), o["why"]], [None, "nothing_left"], "under that, it's known not to")
    # there, and nobody knows how smoothly
    def blind(r):
        return {**r, "perf": {**r["perf"], "state": "reached"}}
    rows = [blind(r) for r in spare(values=MID)]
    o = choose(rows, game(rows, MID))
    eq([says(o), o["why"], o["target"]["state"]], [None, "smoothness_unknown", "reached"])
    # the resolution isn't known
    rows = spare(values=MID, size=None)
    eq([choose(rows, game(rows, MID))[k] for k in ("proposal", "why")], [None, "resolution_unknown"])


# ---------------------------------------------------------------- not enough, or in other hands

@test
def not_enough_to_say():
    eq([choose([])[k] for k in ("proposal", "why", "target")], [None, "not_enough", None])
    eq([choose(gpu(1))[k] for k in ("proposal", "why")], [None, "not_enough"])
    a = gpu(1)
    eq(choose(a + saved(a))["why"], "not_enough", "one session seen twice")
    rows = gpu(1) + spare(1)
    eq([choose(rows)[k] for k in ("proposal", "why")], [None, "they_differ"])
    # another way of playing says nothing of this one
    for k in ({"limit": 13}, {"screen": "external"}, {"build": "2"}, {"plug": True}, {"target": 40}):
        rows = gpu(2, **k) + gpu(1)
        eq([choose(rows)[w] for w in ("proposal", "why")], [None, "not_enough"], str(k))
    rows = gpu()
    for now in (None, [], "x", evidence.same_config(gpu(1, build="2")[0])):
        eq([choose(rows, {**game(rows), "context": now})[w] for w in ("proposal", "why", "target")], [None, "not_enough", None], str(now))
    # graphics that aren't the priority's own teach nothing: the target is told all the same
    def away(r):
        r = {**r, "ctx0": {**r["ctx0"], "gfx": {**r["ctx0"]["gfx"], "at_goal": False}}}
        return {**r, "ctx1": r["ctx0"], "ev": evidence.assess({**r, "ctx1": r["ctx0"]})}
    o = choose([away(r) for r in gpu()])
    eq([o["proposal"], o["why"], o["notices"]], [None, "not_enough", [{"kind": "short", "cause": None}]])


ASK = {"kind": "gfx", "key": S, "dir": "down"}
ROUTES = ({}, {"asked": ASK}, {"asked": {"kind": "power", "key": "watts", "dir": "up"}}, {"asked": {"kind": "power", "key": "watts", "dir": "down"}}, {"searching": True})


@test
def what_the_player_set_since_ends_the_test_though_its_note_doesnt_know():
    """At the very value the test put, and with the note still open, stopped or concluded: neither going back nor keeping it."""
    low = {**TOP, S: "2"}
    rows, _, x = tested(True)
    now = gpu(values=low)
    for t in (x, X.seen_context(x, G.context(gpu(1, limit=12)[0]), 5), X.stop(x), X.tick(x, 99 * 24 * 3600), {**saved(x), "known": None}):
        o = choose(rows + now, game(now, low, fixed=[S]), test=t)
        eq([says(o), o["exits"], o["undecided"], o["edited"]], [("test", {R: "2", R2: "2"}), [], [], [S]], t["state"])
        eq(X.outcome(X.edited(X.read(saved(t)), o["edited"]), low)["offers"], [], "and the note, once it's told, says the same")
        eq(choose(rows + now, game(now, low, fixed=[S]), test=t, asked=ASK)["proposal"], None)
        o = choose(rows + now, game(now, low, fixed=[S]), test=t, searching=True)
        eq([o["exits"], o["undecided"]], [[{"do": "stop"}], []], "that's the search's")
        eq(choose(rows + now, game(now, low, fixed=[S]), test=X.edited(X.read(saved(t)), [S]))["edited"], [], "it knows already")
    # by its value, without fixing it: back to what it was, or to another one
    for v in ("3", "0"):
        other = {**TOP, S: v}
        now2 = gpu(values=other)
        o = choose(rows + now2, game(now2, other), test=x)
        eq([bool(o["proposal"]), o["exits"], o["undecided"], o["edited"]], [True, [], [], [S]], v)
        done = X.edited(x, o["edited"])
        eq(X.outcome(done, other)["offers"], [])
        for t in (x, done):
            eq(choose(rows + now2, game(now2, other), test=t)["proposal"]["key"], R, "what they've just undone isn't offered again")
        if v == "3":
            eq(says(choose(rows + now2, game(now2, other), test=done, asked=ASK)), ("test", {S: "2"}), "but if they ask for it")
    waits = tested()[2]
    for v, over in (("3", []), ("2", []), ("1", [S])):  # (the test's own may be there already, just written)
        other = {**TOP, S: v}
        o = choose(rows, game(gpu(values=other), other), test=waits)
        eq([o["edited"], o["exits"]], [over, [] if over else [{"do": "stop"}]], v)
    gone = {k: v for k, v in low.items() if k != S}
    eq([choose(rows, game(gpu(values=gone | {S: "2"}), gone), test=x)[k] for k in ("edited", "exits")], [[], [{"do": "stop"}]], "it isn't in the file: nobody knows, and there's nothing to go back over")
    # still waiting for its change, or only offered
    o = choose(rows, game(rows, fixed=[S]), test=tested()[2])
    eq([says(o), o["exits"], o["edited"]], [("test", {R: "2", R2: "2"}), [], [S]])
    # one key of a pair is all of it
    high = {**TOP, S: "0"}
    rows, e, x = tested(True, high)
    eq(e["keys"], [R, R2])
    mid = {**high, R: "2", R2: "2"}
    now = gpu(values=mid)
    for mine in ([R], [R2]):
        for t in (x, X.stop(x)):
            o = choose(rows + now, game(now, mid, fixed=mine), test=t)
            eq([o["exits"], o["undecided"], o["edited"], {R, R2} & {*((o["proposal"] or {}).get("moves") or {})}], [[], [], mine, set()], str(mine))
    # another setting of theirs isn't this one's
    eq([q["do"] for q in choose(rows + now, game(now, mid, fixed=[S]), test=x)["exits"]], ["stop", "stop_and_back"])


@test
def nobody_skips_how_it_is_now():
    """By itself, asked for or with a search going on: a limit that waits, other hands, another limit or other graphics than the sessions'."""
    def none(rows, g, why):
        for k in ROUTES:
            o = choose(rows, g, **k)
            eq([o["proposal"], o["why"], [n for n in o["notices"] if n["kind"] == "recover"]], [None, why, []], str(k))
    for rows in (gpu(), power(), spare(), spare(limit=17) + power(limit=15)):
        undo = {"last_raised": R, "last_lowered": 17}
        for limits in ({}, undo):
            none(rows, game(rows, limits=limits, power_={"pending": True}), "limit_pending")
            for k in ({"source": "panel", "auto": True}, {"source": "panel"}, {"source": "helper"}, {"auto": True}, {"source": None}):
                none(rows, game(rows, limits=limits, power_=k), "control_differs")
            for limit in (9, None):
                none(rows, game(rows, limits=limits, limit=limit), "limit_differs")
            none(rows, game(rows, values=MID, limits=limits), "graphics_differ")
            none(rows, game(rows, goal="bateria", limits=limits), "goal_differs")
    rows = gpu(auto=True)
    none(rows, game(rows), "control_differs")
    # nobody says how it's played now: it isn't taken from the last session
    for rows in (power(), spare(limit=17) + power(limit=15), spare()):
        eq([choose(rows, {**game(rows), "context": None}, **k)["proposal"] for k in ROUTES], [None] * len(ROUTES))
    # the same hands, and nobody knows now whether there's an Auto-TDP: today's graphics, and no test
    rows = gpu(source="panel")
    o = choose(rows, game(rows, power_={"source": "panel", "auto": None}))
    eq([says(o), o["passed"]], [("today", {S: "2"}), [{"source": "test", "key": None, "dir": "down", "why": "auto_unknown"}]])
    eq(choose(rows, game(rows, power_={"source": "panel", "auto": None}), asked=ASK)["why"], "cant_now")
    # a test going on is only looked after
    _, _, x = tested()
    rows = gpu()
    for g in (game(rows, power_={"pending": True}), game(rows, limit=9), game(rows, values=MID)):
        o = choose(rows, g, test=x)
        eq([o["proposal"], o["why"], o["exits"], o["waiting"]], [None, "test_open", [{"do": "stop"}], []])
    # the plugin's own print, that isn't the one worked out from the values
    def by_file(r):
        c = {**r["ctx0"], "gfx": {**r["ctx0"]["gfx"], "print": "by-file"}}
        return {**r, "ctx0": c, "ctx1": c}
    rows = [by_file(r) for r in gpu()]
    eq(choose(rows, game(rows))["why"], "graphics_differ")
    there = {G.fingerprint({**TOP, S: "2"}): ["by-file-2"]}
    eq(says(choose(rows, game(rows, print="by-file", prints=there))), ("test", {S: "2"}))
    o = choose(rows, game(rows, print="by-file"))
    eq([o["proposal"], {q["why"] for q in o["passed"]}], [None, {"print_unknown"}], "with nobody knowing how it'd be named, nor is it known whether it was already there")
    been = [by_file(r) for r in gpu(1, values={**TOP, S: "2"})]
    been = [{**r, **{k: {**r[k], "gfx": {**r[k]["gfx"], "print": "by-file-2"}} for k in ("ctx0", "ctx1")}} for r in been]
    o = choose(been + rows, game(rows, print="by-file", prints={**there, G.fingerprint({**TOP, R: "2", R2: "2"}): ["by-file-3"]}))
    eq([says(o), o["passed"][0]], [("test", {R: "2", R2: "2"}), {"source": "today", "key": S, "dir": "down", "why": "been_there"}], "and its graphics are known by the real print")
    eq(choose(rows, game(rows, print="another"))["why"], "graphics_differ")


@test
def no_real_graphics_without_knowing_how_they_would_be_left():
    """With the files' own prints, whoever proposes it: today's step, a test, a way back, a notice or what the player asks for."""
    def real(rows, prints, values=TOP, **k):
        g = game(rows, values, **k)
        return {**g, "print": g["context"][evidence.WATTS + 2], "prints": prints}
    fp = lambda **v: G.fingerprint({**TOP, **v})  # noqa: E731
    pair, shadows = {**TOP, R: "2", R2: "2"}, {**TOP, S: "2"}
    now = G.fingerprint(TOP)
    bad = ({}, None, 3, {G.fingerprint(pair): []}, {G.fingerprint(pair): None}, {G.fingerprint(pair): "abc"}, {G.fingerprint(pair): [3, ""]}, {G.fingerprint(pair): [now]}, {fp(**{R: "2"}): ["half"]})
    asks = {"kind": "gfx", "key": R, "dir": "down"}
    for rows in (power(), gpu()):
        for prints in bad:
            for hidden in ([], [R2]):
                g = real(rows, prints, limits={"last_raised": R}, hidden=hidden)
                for k in (*ROUTES, {"asked": asks}):
                    o = choose(rows, g, **k)
                    assert (o["proposal"] or {}).get("kind") != "gfx", (prints, hidden, k, o)
                    eq([n for n in o["notices"] if n["kind"] == "recover"], [], "nor is it said to be there for later")
                eq([n["kind"] for n in choose(rows, g, test=tested()[2])["notices"]], ["short"])
        # with it, all of them
        good = {G.fingerprint(pair): ["pair"], G.fingerprint(shadows): ["shadows"]}
        g = real(rows, good, limits={"last_raised": R})
        o = choose(rows, g)
        eq([says(o), o["proposal"]["back"]], [("today", {R: "2", R2: "2"}), True])
        eq(says(choose(rows, real(rows, good), asked=asks)), ("test", {R: "2", R2: "2"}))
        eq(choose(rows, g, test=tested()[2])["notices"][1]["proposal"]["moves"], {R: "2", R2: "2"})
        # its hidden mirror, though it had been foretold
        for prints in (good, {**good, fp(**{R: "2"}): ["half"]}):
            o = choose(rows, real(rows, prints, limits={"last_raised": R}, hidden=[R2]))
            assert R not in ((o["proposal"] or {}).get("moves") or {}), o
            eq(o["passed"][0]["why"], "mirror_hidden")
        o = choose(rows, real(rows, {**good, fp(**{R: "2"}): ["half"]}, limits={"last_raised": R}, fixed=[R2]))
        eq(says(o), ("today", {R: "2"}), "set by them: today's learning leaves it")
    # told by their prints alone, without the one there is: neither
    rows = gpu()
    eq(choose(rows, {**game(rows), "prints": {}})["proposal"], None)
    # going back from a test isn't a proposal: what it was is noted, and it stays
    rows, _, x = tested(True)
    at = gpu(values=shadows)
    for prints in ({}, None):
        g = {**game(at, shadows), "print": G.fingerprint(shadows), "prints": prints}
        eq(choose(rows + at, g, test=x)["exits"], [{"do": "stop"}, {"do": "stop_and_back", "values": {S: "3"}}])
        eq([q["do"] for q in choose(rows + at, g, test=X.stop(x))["undecided"]], ["back", "mine"])


@test
def only_the_limits_there_are_now():
    rows = spare(limit=17) + power(limit=15)
    g = game(rows, limits={"last_lowered": 17}, steps=[7, 15, 19])
    o = choose(rows, g)
    eq([says(o), o["passed"][0]], [("limit", {"watts": 19}), {"source": "today", "key": "watts", "dir": "up", "why": "not_a_step"}], "never the nearest one: it's a step up, and not a way back")
    eq(o["proposal"]["back"], False)
    eq(says(choose(rows, g, asked={"kind": "power", "key": "watts", "dir": "up"})), ("limit", {"watts": 19}))
    eq(says(choose(rows, g, searching=True)), ("limit", {"watts": 19}))
    o = choose(rows, g, test=tested()[2])
    eq([n["kind"] for n in o["notices"]], ["short"], "nor is it promised for when the test is stopped")
    # none above: lighter graphics
    eq(says(choose(rows, game(rows, limits={"last_lowered": 17}, steps=[7, 15]))), ("test", {S: "2"}))
    eq(says(choose(rows, game(rows, limits={"last_lowered": 17}, steps=[7, 15, 17]))), ("today", {"watts": 17}))
    eq(says(choose(rows, game(rows, limits={"last_lowered": 17}, steps=[7, 15, 17.0]))), ("today", {"watts": 17}))


@test
def within_what_the_console_takes():
    rows = spare(limit=17) + power(limit=15)
    for limits in ({"last_lowered": 17, "max_w": 16}, {"max_w": 16}):
        for k in ({}, {"asked": {"kind": "power", "key": "watts", "dir": "up"}}, {"searching": True}):
            assert "watts" not in ((choose(rows, game(rows, limits=limits), **k)["proposal"] or {}).get("moves") or {}), (limits, k)
    rows = spare(limit=9)
    eq([choose(rows, game(rows, limit=9, limits={"min_w": n}))["why"] for n in (7, 9)], [None, "nothing_left"])
    eq(choose(rows, game(rows, limit=9, limits={"min_w": None, "max_w": None}))["proposal"]["moves"], {"watts": 7})


@test
def asking_opens_only_what_was_asked_for():
    rows = power()
    log = P.answer([], choose(rows)["proposal"], "refused")["log"]
    for asked in (None, ASK, {"kind": "power", "key": "watts", "dir": "up"}):
        o = choose(rows, log=log, asked=asked, searching=True)
        eq([o["proposal"], o["why"]], [None, "search_open"], str(asked))
    eq(says(choose(rows, log=log, asked={"kind": "power", "key": "watts", "dir": "up"})), ("limit", {"watts": 17}))
    rows = spare(limit=17) + power(limit=15)
    g = game(rows, limits={"last_lowered": 17})
    log = P.answer([], choose(rows, g)["proposal"], "refused")["log"]
    for asked in (None, ASK):
        eq([n["kind"] for n in choose(rows, g, log, test=tested()[2], asked=asked)["notices"]], ["short"])


@test
def what_isnt_in_the_file_isnt_moved():
    one = {k: v for k, v in {**TOP, S: "0"}.items() if k != R2}
    rows = gpu(values=one)
    eq(says(choose(rows, game(rows, one, fixed=[T]))), ("today", {R: "2"}))


@test
def damaged_or_missing_it_proposes_nothing_and_doesnt_break():
    rows, g = gpu(), game(gpu())
    rows, g = rows, game(rows)
    eq(says(choose([None, 3, *rows, "x", {}], g)), ("test", {S: "2"}), "what isn't a session isn't looked at")
    for bad in (None, {}, 3, *({k: v for k, v in g.items() if k != q} for q in ("goal", "values", "rows")), {**g, "rows": [3]}, {**g, "rows": [{}]}, {**g, "values": []}, {**g, "goal": 3}, {**g, "power": 3}, {**g, "limits": []}, {**g, "steps": 3}, {**g, "fixed": 3}, {**g, "by_the_game": 3}, {**g, "by_the_game": R}):
        o = P.choose(rows, bad)
        eq([o["proposal"], o["why"], o["writes"]], [None, "game_unknown", []], str(bad)[:60])
        eq(P.choose(rows, bad, test=tested()[2])["exits"], [{"do": "stop"}], "and what's going on can be stopped")
    row = ROWS[0]
    for bad in ({"limits": {"max_w": "x"}}, {"whole": 3}, {"fixed": [[1]]}, {"rows": [{**row, "scale": 3}]}, {"rows": [{**row, "also": 3}]}, {"power": {"limit": "x"}}, {"steps": ["x"]}, {"context": [[]] * 14}):
        o = P.choose(rows, {**g, **bad}, test=tested()[2])
        eq([o["proposal"], o["writes"], o["exits"][0]], [None, [], {"do": "stop"}], str(bad))
        P.choose(rows, {**g, **bad})
    key = G.key_of(G.context(rows[-1]))
    for bad in (3, [], "x", {key: 3}, {key: {"build": "1", "keys": 3}}, {key: {"build": "1", "keys": {S: {"down:3>2": 5}}}}, {key: {"build": "1", "keys": {S: 1}, "seen": 4}}):
        eq(says(choose(rows, notes=bad)), ("test", {S: "2"}), str(bad))
    for bad in ({}, 3, "x", {"kind": "gfx"}, {"kind": "gfx", "dir": "down"}, {"kind": "x", "dir": "up", "key": S}, {"kind": "gfx", "key": "Gone", "dir": "down"}, {"kind": "gfx", "key": S, "dir": "side"}):
        eq([choose(rows, asked=bad)[k] for k in ("proposal", "why")], [None, "cant_now"], str(bad))
    for bad in (None, 3, [], "x"):
        eq(P.choose(bad, g)["why"], "not_enough")
    # the limit there is isn't the one of those sessions
    eq([choose(power(), game(power(), limit=9))[k] for k in ("proposal", "why", "target")], [None, "limit_differs", None])


@test
def in_other_hands():
    for k, how in (({"manual": True}, {}), ({"source": "panel", "auto": False}, {"source": "panel"}), ({"source": "panel", "auto": None}, {"source": "panel"}), ({"auto": True}, {"auto": True}),
                   ({"source": "panel", "auto": True}, {"source": "panel", "auto": True}), ({"source": None}, {"source": None})):
        rows = spare(goal="bateria", **how)
        o = choose(rows, game(rows, goal="bateria", power_=k))
        eq([says(o), o["why"]], [None, "nothing_left"], str(k))
    # its limit seen, by whoever sets it: the graphics may still be compared; an Auto-TDP isn't still, and it's only today's
    rows = gpu(source="panel")
    eq(says(choose(rows, game(rows, power_={"source": "panel"}))), ("test", {S: "2"}))
    for limit in (15, None):
        rows = gpu(auto=True)
        o = choose(rows, game(rows, power_={"auto": True, "limit": limit}))
        eq([says(o), o["passed"][0]["why"]], [("today", {S: "2"}), "auto_tdp"])
    # nobody set a limit for this game: it's played with the one in force
    def loose(rs):
        out = []
        for r in rs:
            c = {**r["ctx0"], "power": {"source": "steam", "limit": None, "auto": False}, "watts_on": 15}
            r = {**r, "ctx0": c, "ctx1": c}
            out.append({**r, "ev": evidence.assess(r)})
        return out
    rows = loose(gpu())
    eq(rows[0]["limit"], 15)
    cfg = evidence.same_config(rows[0])
    eq(cfg[evidence.PLUG + 1:evidence.PLUG + 3], ["steam" + evidence.IN_FORCE, 15])
    g = game(rows, power_={"limit": None})
    eq(says(choose(rows, g)), ("today", {S: "2"}))
    eq(choose(rows, g, P.answer([], choose(rows, g)["proposal"], "refused")["log"])["proposal"]["key"], R)
    seen = loose(gpu(1, values={**TOP, S: "2"})) + rows
    eq(says(choose(seen, g)), ("today", {R: "2", R2: "2"}), "and what was left behind is known by that limit")
    rows = gpu()
    eq([choose(rows, game(rows, power_={"pending": True}))[k] for k in ("proposal", "why")], [None, "limit_pending"])


# ---------------------------------------------------------------- what was answered

@test
def turned_down_it_is_left_and_the_rest_isnt():
    rows, log, been = gpu(), [], []
    for _ in range(9):
        o = choose(rows, log=log)
        if not o["proposal"]:
            break
        been.append(says(o))
        log = saved(P.answer(log, o["proposal"], "refused")["log"])
    eq(been, [("test", {S: "2"}), ("test", {R: "2", R2: "2"}), ("test", {T: "1"})])
    eq([o["why"], o["notices"]], ["nothing_left", [{"kind": "short", "cause": "gpu"}]], "and that it falls short is still said")
    # more sessions that say the same aren't news; nor is another limit or the charger by itself
    for more in (rows + gpu(5), gpu(limit=17, w=11), gpu(plug=True)):
        g = game(more, limit=more[-1]["limit"])
        eq([choose(more, g, log)["proposal"], {x["why"] for x in choose(more, g, log)["passed"]}], [None, {"refused"}])
    # another version, objective, screen or cause, yes
    for new, k in ((gpu(build="2"), {}), (gpu(target=40, base=30), {}), (gpu(screen="external"), {}), (gpu(goal="calidad"), {"goal": "calidad"})):
        assert says(choose(new, game(new, **k), log)), k
    rows = power()
    o = choose(rows, game(rows, power_={"manual": True}), log)
    eq(says(o), ("test", {S: "2"}), "now it's the power that's short, and that way is closed")
    # asked for by the player
    rows = gpu()
    o = choose(rows, log=log, asked={"kind": "gfx", "key": R, "dir": "down"})
    eq(says(o), ("test", {R: "2", R2: "2"}))
    eq([choose(rows, game(rows, fixed=[R2]), log, asked={"kind": "gfx", "key": R, "dir": "down"})[k] for k in ("proposal", "why")], [None, "cant_now"], "what they fixed since is theirs")
    eq(choose(gpu(1), log=log, asked={"kind": "gfx", "key": R, "dir": "down"})["why"], "cant_now", "nor with nothing to compare with")


@test
def it_doesnt_go_back_to_what_was_left_but_to_get_back_what_held():
    # it was at more reflections, and somebody lowered them: by itself, not there again, and yes to another setting
    high = {**MID, R: "3", R2: "3"}
    rows = spare(1, values=high) + spare(values=MID)
    o = choose(rows, game(rows, MID))
    eq([says(o), [(q["key"], q["why"]) for q in o["passed"]]], [("test", {S: "3"}), [(R, "been_there")]])
    eq(says(choose(rows, game(rows, MID), asked={"kind": "gfx", "key": R, "dir": "up"})), ("test", {R: "3", R2: "3"}))
    rows = spare(1, limit=13, goal="bateria") + spare(goal="bateria")
    # a limit that held once is seen again, for block 07 asks so: both ways, and with its search going on
    eq(says(choose(rows, game(rows, goal="bateria"))), ("limit", {"watts": 13}))
    rows = spare(1, limit=17) + power(limit=15)
    for k in ({}, {"searching": True}):
        o = choose(rows, **k)
        eq([says(o), o["proposal"]["again"]], [("limit", {"watts": 17}), True])
        log = P.answer([], o["proposal"], "applied")["log"]
        eq(says(choose(rows, log=log, **k)), ("limit", {"watts": 17}))
        eq((choose(rows, log=P.answer([], o["proposal"], "refused")["log"], **k)["proposal"] or {}).get("source"), None if k else "test", "turned down, it isn't")
    # what was tried is that very step: 17 W fell short too, and it's 19 what's asked for from 15
    p = choose(power())["proposal"]
    rows = power() + power(limit=17) + power()
    eq(says(choose(rows, log=P.answer([], p, "applied")["log"])), ("limit", {"watts": 19}))
    # today's bigger step wasn't enough: a test of half of it isn't offered, and the next setting is
    rows = gpu(values={**TOP, S: "1"}, base=30) + gpu(base=30)
    eq(says(choose(rows)), ("today", {R: "1", R2: "1"}))
    # what held on the charger isn't known to hold on battery
    low = {**TOP, S: "2"}
    log = P.answer([], choose(gpu())["proposal"], "ended")["log"]
    eq(says(choose(spare(values=low, plug=True) + gpu(), log=log)), ("test", {R: "2", R2: "2"}))
    eq(says(choose(spare(values=low) + gpu(), log=log)), ("test", {S: "2"}))
    # and lower, where it's known to have held, when it falls short
    p = choose(gpu())["proposal"]
    log = P.answer([], p, "applied")["log"]
    rows = spare(values=low) + gpu()
    eq(says(choose(rows, log=log))[1], {S: "2"}, "though it was applied once")
    rows = gpu(values=low) + gpu()
    eq(says(choose(rows, log=log)), ("test", {R: "2", R2: "2"}), "it fell short there too")


@test
def a_test_that_ended_isnt_offered_again_by_itself():
    rows = gpu()
    p = choose(rows)["proposal"]
    log = P.answer([], p, "ended")["log"]
    eq(says(choose(rows, log=log)), ("test", {R: "2", R2: "2"}))
    more = gpu(limit=17, w=11)
    eq(says(choose(more, game(more, limit=17), log)), ("test", {R: "2", R2: "2"}), "nor with another limit")
    eq(says(choose(rows, log=log, asked={"kind": "gfx", "key": S, "dir": "down"})), ("test", {S: "2"}))


@test
def offering_changes_nothing_of_what_is_recommended():
    rows = gpu()
    p = choose(rows)["proposal"]
    got = {how: P.answer([], p, how) for how in ("refused", "applied", "tested", "ended", "kept")}
    eq({h: a["recommend"] for h, a in got.items()}, {"refused": None, "applied": {S: "2"}, "tested": None, "ended": None, "kept": {S: "2"}})
    eq({h: [e["how"] for e in a["log"]] for h, a in got.items()}, {"refused": ["refused"], "applied": ["applied"], "tested": [], "ended": ["ended"], "kept": ["applied"]})
    got["applied"]["recommend"][S] = "x"
    eq(p["moves"], {S: "2"}, "it's a copy")
    try:
        P.answer([], p, "shown")
        raise AssertionError("an answer that isn't one")
    except ValueError:
        pass


@test
def a_damaged_log_loses_only_what_is_damaged():
    p = choose(gpu())["proposal"]
    log = P.answer([], p, "refused")["log"]
    good = log[0]
    for bad in (None, 3, "x", {}, {**good, "how": "x"}, {**good, "place": None}, {**good, "said": []}, {**good, "at": [1]}, {k: v for k, v in good.items() if k != "from"}, {**good, "said": {}}):
        eq(P.read([bad, good, bad]), [good], str(bad)[:80])
        eq(says(choose(gpu(), log=[bad, good])), ("test", {R: "2", R2: "2"}))
    for bad in (None, {}, "x", 3):
        eq(P.read(bad), [])
        eq(says(choose(gpu(), log=bad)), ("test", {S: "2"}))
    eq(len(P.read([{**good, "from": n} for n in range(300)] + [good, good])), P.MOST)


# ---------------------------------------------------------------- one going on

def tested(applied=False, values=TOP, **k):
    rows = gpu(values=values, **k)
    g = game(rows, values)
    e = choose(rows, g)["proposal"]["test"]
    x = X.accept(X.offer("t", e, values, [G.print_of(rows[0]), e["config"]], g["whole"], FILES, G.context(rows[-1]), rows), 0)
    return rows, e, X.applied(x, 1) if applied else x


@test
def with_a_test_going_on_the_rest_wait():
    rows, e, x = tested()
    eq(says(choose(rows)), ("test", {S: "2"}))
    o = choose(rows, test=x)
    eq([o["proposal"], o["why"], o["waiting"], o["exits"], o["notices"]], [None, "test_open", ["test"], [{"do": "stop"}], [{"kind": "short", "cause": "gpu"}]])
    # only offered, it holds nothing
    off = X.offer("t", e, TOP, [G.print_of(rows[0]), e["config"]], whole(TOP), FILES, G.context(rows[-1]), rows)
    eq(says(choose(rows, test=off)), ("test", {S: "2"}))
    # the watts too, and asked for or not
    short = power()
    for k in ({}, {"asked": {"kind": "power", "key": "watts", "dir": "up"}}):
        o = choose(rows + short, test=x, **k)
        eq([o["proposal"], o["why"], o["waiting"]], [None, "test_open", [] if k else ["limit"]])
    # what held before can be got back, once it's stopped; and it's said now
    rows2 = spare(limit=17) + power(limit=15)
    o = choose(rows2, game(rows2, limits={"last_lowered": 17}), test=x)
    eq([o["proposal"], o["exits"], [n["kind"] for n in o["notices"]], o["notices"][1]["after"], o["notices"][1]["proposal"]["moves"]], [None, [{"do": "stop"}], ["short", "recover"], "stop", {"watts": 17}])
    eq(says(choose(rows2, game(rows2, limits={"last_lowered": 17}), test=X.stop(x))), ("today", {"watts": 17}), "and stopped, it's the first thing")


@test
def paused_it_still_waits_and_can_be_left():
    rows, e, x = tested(True)
    low = {**TOP, S: "2"}
    y = X.seen_context(x, G.context(gpu(1, limit=12)[0]), 5)
    eq(y["paused"], ["power_limit"])
    now = gpu(1, values=low, limit=12)
    o = choose(rows + now, game(now, low, limit=12), test=y)
    eq([o["proposal"], o["why"], o["exits"], o["notices"]], [None, "test_paused", [{"do": "stop"}, {"do": "stop_and_back", "values": {S: "3"}}], [{"kind": "short", "cause": None}]])
    # edited by the player since: there's stopping it, and nothing to go back to
    o = choose(rows + now, game(now, {**TOP, S: "0"}, limit=12), test=y)
    eq([o["exits"], o["edited"], o["why"]], [[], [S], "graphics_differ"], "it's over: it's theirs")


@test
def worse_with_the_change_is_said():
    rows, e, x = tested(True)
    low = {**TOP, S: "2"}
    def after(base, **k):
        r = ses(low, 1, {}, base=base, **k)[0]
        y = X.session(x, r, 9)
        eq([y["state"], len(y["sides"][1])], ["applied", 1])
        o = choose(rows + [r], game(rows + [r], low), test=y)
        eq([o["proposal"], o["why"], o["exits"][1]], [None, "test_open", {"do": "stop_and_back", "values": {S: "3"}}])
        return [n["kind"] for n in o["notices"]]
    eq([after(44), after(50), after(57)], [["short", "worse"], ["short"], ["short"]])
    # from held to not
    rows = spare(values=TOP)
    y = {**x, "sides": [rows, gpu(1, values=low, base=58.5)]}
    eq([P._worse(y), P._worse({**y, "sides": [rows, spare(1)]}), P._worse({**y, "sides": [rows, []]}), P._worse({**y, "sides": [[], rows]})], [True, False, False, False])
    stutters = [{**r, "perf": {**r["perf"], "state": "unstable"}} for r in spare(1)]
    eq(P._worse({**y, "sides": [rows, stutters]}), True, "the same FPS, and not smooth any more")
    # nobody saw how smooth it was, in one or in the others: that isn't worse. Below the target it is, whoever read it
    unseen = [{**r, "perf": {**r["perf"], "state": "reached", "low": None}} for r in spare(2)]
    under = [{**r, "perf": {**r["perf"], "low": None}} for r in gpu(1, values=low, base=58.5)]
    eq([P._worse({**y, "sides": s}) for s in ([rows, unseen[:1]], [unseen, stutters], [unseen, unseen[:1]], [unseen, under])], [False, False, False, True])


@test
def worse_is_told_by_the_last_one_against_what_was_read_before():
    """Three sessions before, up to three with the change, and which reader each had: the notice is about the last one, by its own figures only."""
    low = {**TOP, S: "2"}
    def side(values, base, who, lows, hidden=5):
        rows = ses(values, len(who), {}, base=base)
        return [read_by([r], "panel" if w == "p" else "gamescope", x / 60, hidden)[0] for r, w, x in zip(rows, who, lows)]
    def told(was, now, a=(59, 59, 59), b=(49, 49, 49), to=69, base=62, hidden=5):
        rows, news = side(TOP, base, was, a, hidden), side(low, to, now, b, hidden)
        e = G.propose(ROWS, TOP, {}, G.context(rows[-1]))
        eq(e["values"], low)
        x = X.applied(X.accept(X.offer("t", e, TOP, [G.print_of(rows[0]), G.print_of(news[0])], whole(TOP), FILES, G.context(rows[-1]), rows), 0), 1)
        eq([x["state"], len(x["sides"][0])], ["applied", len(was)])
        for t, r in enumerate(news):
            x = X.session(x, r, 9 + t)
        eq(x["sides"], [rows, news], "each of them was noted")
        o, worse = choose(rows + news, game(rows + news, low), test=x), P._worse(x)
        # (with three of each it's over: what's said then is what it's concluded, and not this)
        open_ = x["state"] == "applied"
        eq([open_, o["why"] == "test_open", {"kind": "worse"} in o["notices"]], [len(now) < 3 or len(was) < 3, open_, open_ and worse])
        return worse
    one, every = ("pgg", "gpg", "ggp"), [w for n in (1, 2, 3) for w in map("".join, itertools.product("gp", repeat=n))]
    for was in ("ggg", *one):
        for now in every:
            for hidden in (5, 60):
                eq(told(was, now, hidden=hidden), now[-1] == "g", f"{was}, {now}: more FPS and the lows fallen, if the last one says so")
            eq(told(was, now, b=(59, 59, 59), to=62), False, f"{was}, {now}: all the same, and only who read it changes")
            eq(told(was, now, b=(57, 57, 57), to=62), False, f"{was}, {now}: less than the noise")
            eq(told(was, now, to=57), True, f"{was}, {now}: the target's lost, and the FPS, whoever read it")
            eq(told(was, now, base=75, to=65, b=(59, 59, 59)), True, f"{was}, {now}: the FPS fell, over the target too")
        # only the last one counts, not what those before it said
        eq([told(was, "ggg", b=(49, 49, 59)), told(was, "ggg", b=(59, 59, 49))], [False, True], was)
        # seen to be smooth before, and seen not to be now, though it's within the noise of the lows
        eq(told(was, "g", (49, 49, 49), (47, 47, 47), 62), True, was)
    # those before don't agree on their lows: that's their noise
    eq([told(w, "g", a, (52, 52, 52)) for w, a in (("ggg", (59, 50, 59)), ("pgg", (59, 59, 50)))], [False, False])
    # fewer than two that say how the lows were: nobody knows
    eq([told(w, "g") for w in ("ppg", "pgp", "gpp", "ppp", "gp", "pp")], [False] * 6)
    eq(told("ppg", "g", (59, 59, 59), (40, 40, 40), 62), False, "nor that it isn't smooth any more")
    eq(told("ppp", "p", to=57), True, "the target needs no lows")
    eq([told(w, "p", base=59.4, to=58.2) for w in ("ppp", "pgp", "ggg")], [True] * 3, "nor does losing it by less than the noise of the FPS")
    eq([told("pgg", "gg", (49, 49, 49), b, 62) for b in ((47, 49), (49, 47))], [False, True], "the one that isn't smooth has to be the last")


@test
def over_it_holds_nothing_and_what_is_undecided_is_only_its_own():
    rows, e, x = tested(True)
    low = {**TOP, S: "2"}
    y = X.stop(x)
    now = gpu(values=low)
    o = choose(rows + now, game(now, low), test=y)
    eq([says(o), [q["do"] for q in o["undecided"]], o["exits"]], [("test", {R: "2", R2: "2"}), ["back", "mine"], []], "another setting may be proposed, and that one is for its own card")
    # a confirmed gain, till it's kept or gone back from
    z = X.accept(X.offer("t", e, TOP, [G.print_of(rows[0]), e["config"]], whole(TOP), FILES, G.context(rows[-1]), []), 0, "lake")
    for n, r in enumerate(gpu()):
        z = X.session(z, r, n, here=True)
    z = X.applied(z, 5)
    better = gpu(values=low, base=56)
    for n, r in enumerate(better):
        z = X.session(z, r, 6 + n, here=True)
    o = choose(rows + better, game(better, low), test=z)
    eq([z["end"]["why"], says(o), [q["do"] for q in o["undecided"]]], ["concluded", None, ["keep", "back"]])
    eq(X.read(saved({**x, "known": None}))["end"]["why"], "damaged")
    o = choose(rows + now, game(now, low), test={**saved(x), "known": None})
    eq([says(o), [q["do"] for q in o["undecided"]]], [("test", {R: "2", R2: "2"}), ["back", "mine"]], "one that can't be read holds nothing, and its way back stays")
    eq(says(choose(gpu(), test={"v": 1})), ("test", {S: "2"}))


@test
def while_a_limit_is_looked_for_only_that():
    rows = spare(values=MID)
    g = game(rows, MID)
    eq(says(choose(rows, g))[0], "test")
    o = choose(rows, g, searching=True)
    eq([says(o), o["exits"]], [("limit", {"watts": 13}), [{"do": "stop"}]])
    # it fell short there: back to where it held is its own next thing
    rows = spare(values=MID, limit=15) + power(values=MID, limit=13)
    o = choose(rows, game(rows, MID, limit=13), searching=True)
    eq([says(o), o["proposal"]["back"], o["why"]], [("limit", {"watts": 15}), True, None])
    # with the GPU busy it isn't its business, and it's told who waits
    rows = gpu()
    o = choose(rows, searching=True)
    eq([o["proposal"], o["why"], o["waiting"], o["notices"]], [None, "search_open", ["test"], [{"kind": "short", "cause": "gpu"}]])
    o = choose(rows, game(rows, limits={"last_raised": R}), searching=True)
    eq([o["proposal"], o["notices"][1]["proposal"]["moves"]], [None, {R: "2", R2: "2"}])


# ---------------------------------------------------------------- it goes nowhere twice

def life(rnd, goal, costs, need, says_yes, n=26):
    """A made-up player and game, where each setting costs something and each limit gives something → what was offered and what was played."""
    values, limit, rows, log, limits, offers, been = dict(rnd.choice([TOP, MID])), rnd.choice(STEPS[2:8]), [], [], {}, [], []
    for _ in range(n):
        fps = min(62, 40 + sum((3 - int(values[k])) * c for k, c in costs.items()) + (limit - need) * 2)
        held = fps >= 60
        rows.append(close(values, 40 if held and rnd.random() < 0.8 else 97, {}, w=min(limit, 9 if held else 40), base=fps, limit=limit, goal=goal))
        been.append((G.fingerprint(values), limit))
        g = game(rows, values, goal, limit, limits)
        o = P.choose(rows, g, saved(log))
        p = o["proposal"]
        if not p:
            continue
        offers.append((json.dumps(p["place"]), p["said"], p["kind"], p["key"], str(p["from"]), p["dir"], p["back"]))
        yes = rnd.random() < says_yes
        log = P.answer(log, p, "applied" if yes else "refused")["log"]
        if yes and p["kind"] == "gfx":
            values = {**values, **p["moves"]}
            limits = {**limits, "last_raised": p["key"] if p["dir"] == "up" else None}
        elif yes:
            limits = {**limits, "last_lowered": limit if p["dir"] == "down" else None}
            limit = p["to"]
    return offers, been, rows


@test
def made_up_lives_settle():
    rnd = random.Random(11)
    kinds = set()
    for i in range(60):
        goal = rnd.choice(["bateria", "equilibrado", "calidad"])
        costs = {S: rnd.choice([0, 1, 4]), R: rnd.choice([0, 2, 6]), T: rnd.choice([0, 1])}
        offers, been, rows = life(rnd, goal, costs, rnd.choice([5, 9, 13, 17]), rnd.choice([0, 0.5, 1, 1]))
        kinds |= {(o[2], o[5], o[6]) for o in offers}
        own = [o[:-1] for o in offers if not o[-1]]
        again = [o for o in own if own.count(o) > 2]
        eq(again, [], f"{i}: the same thing isn't offered again and again")
        steps = [k for k, _ in itertools.groupby(been)]
        steps = list(zip(steps, steps[1:]))
        eq(len(steps), len(set(steps)), f"{i} {goal} {costs}: no step is taken twice, there and back is at most once: {steps}")
    assert len(kinds) >= 5, kinds


@test
def nothing_is_touched():
    src = (ROOT / "py_modules" / "advisor" / "proposals.py").read_text()
    names = {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    eq(names, {"json", "evidence", "experiment", "gains", "identity", "learn", "optimal", "performance", "powersearch", "watching"})
    calls = {n.func.id for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert not calls & {"open", "exec", "eval", "__import__"}, calls
    for p in [ROOT / "main.py", *(ROOT / "py_modules").rglob("*.py")]:
        brought = [n for n in ast.walk(ast.parse(p.read_text())) if isinstance(n, (ast.Import, ast.ImportFrom))]
        assert not any("proposals" in f"{getattr(n, 'module', None)}.{a.name}".split(".") for n in brought for a in n.names), f"nobody calls it: {p.name}"


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb = e.__traceback__
            while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == __file__:
                tb = tb.tb_next
            print("FAIL ", f.__name__, tb.tb_lineno, type(e).__name__, str(e)[:700])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
