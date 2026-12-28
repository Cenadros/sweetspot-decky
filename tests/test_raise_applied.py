"""A graphics step up and its way back, with the player's own value on it or one the game writes itself (docs/design/b06/APPLIED.md, "A step up"). Each case as it was, for the fault to be seen, and as the plugin is. Made-up games in a folder of the run's own.
Usage: python3 tests/test_raise_applied.py"""
import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from origin_bench import entries, m  # noqa: E402
from test_group_step import before, own, two_and_one, wrote  # noqa: E402
from test_origin_real import GOAL, HERE, S, SHORT, SPARE, eq, game, go  # noqa: E402
from test_session_ids import R, T  # noqa: E402

TESTS, LOW = [], ((S, "0"), (R, "0"))  # both can go up to 1, where the Image column has them
# As it was: the last one noted as raised, whoever has it by now; nothing for the rest of a group; and what the game writes raised like any other
WAS = (('raised = [k for k in gt.get("raised") or [] if k in can_undo]', 'raised = gt.get("raised") or []'), ("if not by_the_game & _step_places([k, *can_undo", "if True or not by_the_game & _step_places([k, *can_undo"),
       ('if r["key"] in mine and r["key"] in learned and any(', "if False and any("), ('if by_the_game & {*_step_places([r["key"], *(r.get("also") or [])], files), *(_gkey(e) for e in goes_to if e)}:', "if False:"))


def was():
    return before(WAS, as_a_whole=True)


def test(f):
    TESTS.append(f)
    return f


def says(a) -> dict:
    e = (entries(a) or {}).get(HERE) or {}
    return {"gfx": e.get("gfx") or {}, "raised": e.get("raised") or [], "no_raise": e.get("no_raise") or [], "watts": e.get("watts"), "doesnt": bool(e.get("cpu_limited")), "check": (e.get("check") or {}).get("key")}


def new_in_panel(a) -> list:
    """The settings the panel would tell as new, that Optimize is still to write"""
    f = {x["key"]: x for x in m._load_profile(a)["presets"][GOAL]["files"]}
    return [k for k in (S, R, T) if (f.get(k) or {}).get("tuned_new")]


def by_the_game(a, *keys):
    m._set_last(a, game_sets=[m._gkey(f) for f in m._load_profile(a)["presets"][GOAL]["files"] if f["key"] in keys])


def raised_twice():
    a = game(LOW)
    go(a, "optimize", SPARE, SPARE, "optimize", SPARE, SPARE)
    eq(says(a)["raised"], [R, S])
    return a


@test
def the_players_on_the_last_one():
    """R is raised, then S, and before that one's applied the player sets S, at the very value or over it. It's short: R goes back, that's in the file since. AS IT WAS: S, that's theirs, stood for both: R was lowered as if it had never been raised, checked, said not to help, and left raised for good"""
    for v in ("1", "2"):
        for old in (True, False):
            a = raised_twice()
            own(a, S, v)
            go(a, "optimize")
            eq(wrote(a), (v, "1"))
            with was() if old else contextlib.nullcontext():
                go(a, SHORT, SHORT)
                x = says(a)
                eq([x["gfx"], x["raised"], x["no_raise"], x["check"], x["watts"]], [{R: "0", S: "1"}, [S], [] if old else [R], R if old else None, None], (v, old))
                go(a, "optimize")
                eq(wrote(a), (v, "0"), "theirs stays")
                go(a, SHORT, SHORT, "optimize")
            eq([wrote(a), says(a)["doesnt"]], [(v, "1" if old else "0"), old], (v, old))
            eq(says(a)["watts"], None if old else 17, "with nothing left to take back nor lower, the watts, as with nothing of theirs (nobodys). As it was, that false word on R kept anything from being proposed")
            eq(m._load_overrides(a), {GOAL: {S: v}})


@test
def the_players_at_what_it_had():
    """They set it as it was, before it's applied: the file is the one it was offered over. The first session that falls short takes the offer back, as it did, and the next two the raise before it"""
    for old in (True, False):
        with was() if old else contextlib.nullcontext():
            a = raised_twice()
            own(a, S, "0")
            go(a, "optimize", SHORT)
            eq([says(a)["raised"], wrote(a)], [[R], ("0", "1")])
            go(a, SHORT, SHORT, "optimize")
            eq([says(a)["raised"], says(a)["no_raise"], wrote(a)], [[], [R], ("0", "0")])


@test
def nobodys():
    """CONTROL: each goes back in its turn, the last one first, the same in both; and the watts come when they came"""
    seen = []
    for old in (True, False):
        with was() if old else contextlib.nullcontext():
            a, out = raised_twice(), []
            go(a, "optimize")
            for _ in range(3):
                go(a, SHORT, SHORT, "optimize")
                out.append([wrote(a), says(a)])
            seen.append(out)
    eq(seen[0], seen[1])
    eq([[f, x["watts"]] for f, x in seen[1]], [[("0", "1"), None], [("0", "0"), None], [("0", "0"), 17]])


@test
def theirs_taken_off_afterwards():
    """What's noted as raised stays noted under theirs: taken off, Optimize writes it, and falling short with it takes it back"""
    a = game(LOW)
    go(a, "optimize", SPARE, SPARE)
    own(a, R, "2")
    go(a, "optimize", SHORT)
    eq([says(a)["raised"], says(a)["no_raise"], wrote(a)], [[R], [], ("0", "2")])
    B.run(m.Plugin().clear_overrides(a, GOAL))
    go(a, "optimize")
    eq(wrote(a), ("0", "1"))
    go(a, SHORT, SHORT, "optimize")
    eq([says(a)["raised"], says(a)["no_raise"], wrote(a)], [[], [R], ("0", "0")])


@test
def one_of_a_group():
    """S and R are raised as one, and the player sets one of them, whichever, before it's applied. It's short: the other one goes back. AS IT WAS, with theirs on the first it stayed raised, and the textures were lowered instead"""
    for theirs, other in ((S, R), (R, S)):
        for v in ("0", "1", "2"):
            for old in (True, False):
                a = two_and_one((*LOW, (T, "3")))
                go(a, "optimize", SPARE, SPARE)
                eq(says(a)["gfx"], {S: "1", R: "1"})
                own(a, theirs, v)
                eq(new_in_panel(a), [other], "it's told as new, whichever is theirs")
                go(a, "optimize")
                eq(wrote(a), (v, "1") if theirs == S else ("1", v))
                with was() if old else contextlib.nullcontext():
                    go(a, SHORT, SHORT)
                stays = old and theirs == S
                eq(new_in_panel(a), [T] if stays else [other], "and so is its way back")
                go(a, "optimize")
                x = says(a)
                eq([wrote(a)[(S, R).index(other)], wrote(a)[(S, R).index(theirs)], x["raised"], x["no_raise"], x["gfx"].get(T), x["check"], x["watts"]],
                   ["1", v, [S], [], "2", T, None] if stays else ["0", v, [], [S], None, None, None], (theirs, v, old))
                if not old:
                    B.run(m.Plugin().clear_overrides(a, GOAL))
                    go(a, "optimize")
                    eq(wrote(a), ("0", "0"), "and without theirs, what there was before it was raised")


@test
def all_of_a_group():
    """CONTROL: all of them the player's: nothing to take back, as it was"""
    seen = []
    for old in (True, False):
        with was() if old else contextlib.nullcontext():
            a = two_and_one((*LOW, (T, "3")))
            go(a, "optimize", SPARE, SPARE)
            own(a, S, "1")
            own(a, R, "1")
            go(a, "optimize", SHORT, SHORT, "optimize")
            seen.append([wrote(a), says(a)])
    eq(seen[0], seen[1])
    eq([seen[1][0], seen[1][1]["raised"]], [("1", "1"), [S]])


@test
def one_the_game_writes():
    """Optimize doesn't write what the game sets by itself. AS IT WAS, it was noted as raised and never was: now another one is, or it's as with nothing to raise"""
    for old in (True, False):
        a = game(LOW)
        by_the_game(a, R)
        with was() if old else contextlib.nullcontext():
            go(a, SPARE, SPARE, "optimize")
        eq([says(a)["raised"], wrote(a)], [[R], ("0", "0")] if old else [[S], ("1", "0")], old)
    a = game(((S, "1"), (R, "0")))  # S has nothing over it
    by_the_game(a, R)
    go(a, SPARE, SPARE)
    eq([says(a)["raised"], says(a)["watts"]], [[], 13], "the next one, by the rule there was: the watts")


@test
def one_of_a_group_that_another_priority_writes():
    """The game sets R, noted as another priority wrote it, and this one doesn't list it: it goes with S, and neither is moved. AS IT WAS, both were learned, up or down, and only S was written"""
    for low, kinds, was_at in (("0", (SPARE, SPARE), "1"), ("3", (SHORT, SHORT), "2")):
        for old in (True, False):
            a = two_and_one(((S, low), (R, low)))
            by_the_game(a, R)
            f = m.PROFILES_DIR / f"{a}.json"
            d = json.loads(f.read_text())
            d["presets"]["calidad"] = json.loads(json.dumps(d["presets"][GOAL]))
            d["presets"][GOAL]["files"] = [x for x in d["presets"][GOAL]["files"] if x["key"] != R]
            f.write_text(json.dumps(d))
            with was() if old else contextlib.nullcontext():
                go(a, *kinds, "optimize")
            eq([says(a)["gfx"], wrote(a)], [{S: was_at, R: was_at}, (was_at, low)] if old else [{}, (low, low)], (low, old))
            if not old:
                eq(says(a)["watts"], 13 if low == "0" else None, "short, no more power is asked for in its place")


@test
def the_game_writes_the_last_one():
    """Raised and written, and then the game takes S over: what Optimize can put back goes first. AS IT WAS, S, that it doesn't write any more. The watts come no sooner than they came"""
    for old in (True, False):
        a, out = raised_twice(), []
        go(a, "optimize")
        by_the_game(a, S)
        with was() if old else contextlib.nullcontext():
            for _ in range(3):
                go(a, SHORT, SHORT, "optimize")
                out.append([wrote(a), says(a)["raised"], says(a)["watts"]])
        eq(out, [[("1", "1"), [R], None], [("1", "0"), [], None], [("1", "0"), [], 17]] if old else [[("1", "0"), [S], None], [("1", "0"), [], None], [("1", "0"), [], 17]], old)


@test
def the_watts_lowered_later():
    """Lowered after the raises, they go back first, as they did, whoever has the last raise"""
    for theirs in (False, True):
        a = raised_twice()
        if theirs:
            own(a, S, "1")
        go(a, "optimize", SPARE, SPARE)
        eq(says(a)["watts"], 13)
        go(a, "optimize", SHORT, SHORT)
        eq([says(a)["watts"], says(a)["raised"]], [15, [R, S]])
        go(a, "optimize", SHORT, SHORT)
        eq([says(a)["watts"], says(a)["raised"]], [15, [S] if theirs else [R]])


def main():
    bad = 0
    for f in TESTS:
        if sys.argv[1:] and f.__name__ not in sys.argv[1:]:
            continue
        try:
            f()
            print("ok   ", f.__name__, flush=True)
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb, at = e.__traceback__, []
            while tb:
                if tb.tb_frame.f_code.co_filename == __file__:
                    at.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:900], flush=True)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
