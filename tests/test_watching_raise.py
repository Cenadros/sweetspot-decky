"""Block 06's watching next to the plugin, for a way back with several settings raised and the player's own, or the game's, on some (docs/design/b06/APPLIED.md, "A step up"). Not connected: made-up games in a folder of the run's own.
Usage: python3 tests/test_watching_raise.py"""
import collections
import contextlib
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import test_watching_wide as V  # noqa: E402
from test_group_step import THEN, before, own, two_and_one, wrote  # noqa: E402
from test_origin_real import POWER, SHORT, SPARE, STEADY, eq, game, go  # noqa: E402
from test_raise_applied import LOW, by_the_game  # noqa: E402
from test_session_ids import R, T  # noqa: E402
from watch_bench import GOAL, S, Watch, m, observed, watching  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


@contextlib.contextmanager
def as_it_was(*parts):
    """Watching before this, the negative control: the last one noted as raised, whoever has it; no rest of a group; and what the game writes raised like any other"""
    back, rest, today = observed.goes_back, observed.rest_up, watching._today
    if "last" in parts:
        observed.goes_back = lambda raised, rows, sets=(): (raised or [None])[-1]
    if "rest" in parts:
        observed.rest_up = lambda *x: []
    if "game" in parts:
        watching._today = lambda s, rec, g: today(s, rec, {k: v for k, v in g.items() if k != "by_the_game"})
    try:
        yield
    finally:
        observed.goes_back, observed.rest_up, watching._today = back, rest, today


ALL = ("last", "rest")  # (without "game": it'd take the groups' own rule out too)


def told(w) -> list:
    """What each session with something decided, by either, was said and was"""
    out = [(V.how(x), (x["real"] or {}).get("key") or (x["real"] or {}).get("watts"), (x["real"] or {}).get("steps")) for x in w.said if x["real"] or x["said"].get("today")]
    eq([w.wrote, w.failed], [[], []])
    return out


def raised(w, a, group=False):
    go(a, "optimize", SPARE, SPARE, *(() if group else ("optimize", SPARE, SPARE)))
    eq({h for h, *_ in told(w)}, {"same"})
    n = len(w.said)
    return n


def after(w, n) -> list:
    keep, w.said = w.said, w.said[n:]
    try:
        return told(w)
    finally:
        w.said = keep


@test
def the_players_on_the_last_one():
    """The first raise goes back, in both. As it was, watching had no way back to say"""
    for v in ("1", "2"):
        for parts in ((), ("last",)):
            with as_it_was(*parts), Watch() as w:
                a = game(LOW)
                n = raised(w, a)
                own(a, S, v)
                go(a, "optimize", SHORT, SHORT)
                eq(after(w, n)[-1], ("same", R, -1), "the same step: as it was, by chance, as if it had never been raised")
                x = w.said[-1]["said"]
                eq([x["today"].get("undo_raise"), x["today_moves"]], [None if parts else True, {R: "0"}], (v, parts))


@test
def the_rest_of_a_group():
    """Raised as one, and the player's on either: the other one goes back, in both, and theirs isn't in what's said to move. As it was, with theirs on the first, watching lowered the textures"""
    for theirs, other in ((S, R), (R, S)):
        for v in ("0", "1", "2"):
            for parts in ((), ("rest",)):
                with as_it_was(*parts), Watch() as w:
                    a = two_and_one((*LOW, (T, "3")))
                    n = raised(w, a, True)
                    own(a, theirs, v)
                    go(a, "optimize", SHORT, SHORT)
                    off = parts and theirs == S
                    eq([[h for h, *_ in after(w, n)], w.said[-1]["said"]["today_moves"]], [["other" if off else "same"], {T: "2"} if off else {other: "0"}], (theirs, v, parts))


@test
def the_games():
    """What the game took over stands behind the raise that Optimize can put back, and what it writes isn't raised, in both"""
    for parts in ((), ("last",)):
        with as_it_was(*parts), Watch() as w:
            a = game(LOW)
            n = raised(w, a)
            go(a, "optimize")
            by_the_game(a, S)
            go(a, SHORT, SHORT)
            eq([h for h, *_ in after(w, n)], ["other" if parts else "same"], parts)
    for parts in ((), ("game",)):
        with as_it_was(*parts), Watch() as w:
            a = game(LOW)
            by_the_game(a, R)
            go(a, SPARE, SPARE)
            eq(told(w), [("other" if parts else "same", S, 1)], parts)


@test
def once_its_back_what_the_game_writes_is_as_optimize_would():
    """Both raises are back, and the file still has the game's 1 for S, that Optimize would have at 0: it could go down, and nothing's asked for in its place, in both. As the plugin was, it went by the 0, and it was the watts. With 0 in the file, they are"""
    for there, then in (("1", False), ("1", True), ("0", False)):
        with before(THEN, as_a_whole=True) if then else contextlib.nullcontext(), Watch() as w:
            a = game(LOW)
            n = raised(w, a)
            go(a, "optimize")
            by_the_game(a, S)
            f = B.file_of(a)
            f.write_text(f.read_text().replace("ShadowQuality=1", f"ShadowQuality={there}"))
            go(a, SHORT, SHORT, "optimize", SHORT, SHORT, "optimize", SHORT, SHORT)
            watts = there == "0"
            eq([wrote(a), [h for h, *_ in after(w, n)][:2], w.said[-1]["real"], w.said[-1]["said"]["today"]],
               [(there, "0"), ["same", "same"], {"kind": "power", "watts": 17} if watts or then else None, {"kind": "power", "watts": 17} if watts else None], (there, then))


@test
def one_that_another_priority_writes():
    """The game sets R, that this priority doesn't list and goes with S: neither moves, in both"""
    for low, kind in (("0", SPARE), ("3", SHORT)):
        for known in (True, False):
            real = observed.game
            if not known:
                observed.game = lambda *x: real(*x[:-1])
            try:
                with Watch() as w:
                    a = two_and_one(((S, low), (R, low)))
                    by_the_game(a, R)
                    f = m.PROFILES_DIR / f"{a}.json"
                    d = json.loads(f.read_text())
                    d["presets"]["calidad"] = json.loads(json.dumps(d["presets"][GOAL]))
                    d["presets"][GOAL]["files"] = [x for x in d["presets"][GOAL]["files"] if x["key"] != R]
                    f.write_text(json.dumps(d))
                    go(a, kind, kind)
                    eq([(w.said[-1]["said"].get("today") or {}).get("kind"), V.how(w.said[-1])], [{"0": "power", "3": None}[low] if known else "gfx", "same" if known else "other"], (low, known))
            finally:
                observed.game = real


def offer(w):
    x = w.said[-1]["said"]
    return x["offer"] and x["offer"]["moves"], x["no_offer"]


@test
def what_the_game_writes_isnt_tried():
    """With the files' own prints: another one is, and with none left it's said why. With all of it the game's, how it was played isn't known to be the priority's, and the session votes for nothing. NEGATIVE CONTROL: nobody's, or nobody saying it, S is tried"""
    for theirs, own_, said in (((), (), ({S: "2"}, None)), ((S,), (), ({R: "2"}, None)), ((S,), (R,), (None, "the_games")), ((S, R), (), (None, None)), ((), (S,), ({R: "2"}, None))):
        with Watch() as w:
            a = game(((S, "3"), (R, "3")))
            for k in own_:
                own(a, k, "3")
            if theirs:
                by_the_game(a, *theirs)
            go(a, SHORT, SHORT)
            eq([offer(w), {h for h, *_ in told(w)} - {"same"}], [said, set()], (theirs, own_))
    for theirs in (S, R):
        with Watch() as w:
            a = two_and_one(((S, "3"), (R, "3"), (T, "3")))
            by_the_game(a, theirs)
            go(a, SHORT, SHORT)
            eq([offer(w), {h for h, *_ in told(w)}], [({T: "2"}, None), {"same"}], theirs)


@test
def with_no_prints_nothing_is_tried():
    """Nobody can say how the file would be left: neither what's Optimize's, nor what the game writes for want of it"""
    real = observed.game
    for lost, how in (({"prints": {}}, "print_unknown"), ({"prints": None}, "print_unknown")):
        for theirs, own_, said in (((S,), (), how), ((S,), (R,), "the_games")):
            observed.game = lambda *x, **k: {**real(*x, **k), **lost}  # noqa: B023
            try:
                with Watch() as w:
                    a = game(((S, "3"), (R, "3")))
                    for k in own_:
                        own(a, k, "3")
                    by_the_game(a, *theirs)
                    go(a, SHORT, SHORT)
                    eq([offer(w), w.said[-1]["said"]["following"]], [(None, said), None], (lost, own_))
            finally:
                observed.game = real


@test
def the_game_takes_it_half_way():
    """Offered, and the game writes the very change: it isn't followed as if it had been accepted. Applied, and the game takes it: it ends, with nothing concluded nor to go back to. NEGATIVE CONTROL: with nobody saying it's the game's, the first is followed"""
    for says in (True, False):
        with Watch() as w:
            a = game(((S, "3"), (R, "3")))
            go(a, SHORT, SHORT)
            eq(offer(w), ({S: "2"}, None))
            f = B.file_of(a)
            f.write_text(f.read_text().replace("ShadowQuality=3", "ShadowQuality=2"))
            if says:
                by_the_game(a, S)
            go(a, SHORT)
            x = w.said[-1]["said"]
            eq([x["following"], x["concluded"], w.wrote], [None if says else "applied", None, []], says)
    for there in ("2", "3"):
        with Watch() as w:
            a = game(((S, "3"), (R, "3")))
            go(a, SHORT, SHORT, "optimize", SHORT)
            eq(w.said[-1]["said"]["following"], "applied")
            f = B.file_of(a)
            f.write_text(f.read_text().replace("ShadowQuality=2", f"ShadowQuality={there}"))
            by_the_game(a, S)
            go(a, SHORT)
            eq([w.said[-1]["said"]["concluded"], w.wrote], [{"why": "the_games", "result": None, "hint": None, "offers": []}, []], there)


@test
def what_isnt_known_to_be_learned_here():
    """Watching that starts later doesn't know who raised it: it abstains, with the rest of a group too"""
    a = two_and_one((*LOW, (T, "3")))
    go(a, "optimize", SPARE, SPARE)
    own(a, S, "1")
    with Watch() as w:
        go(a, "optimize", SHORT, SHORT)
        x = w.said[-1]
        eq([bool(x["said"].get("no_today")), V.how(x), x["real"]["key"], w.wrote], [True, "abstained", S, []])


@test
def what_would_be_proposed():
    """proposals.choose, not connected either, with what's gathered of a real close and the file's own prints: the way back is the plugin's, and not without what it was raised to"""
    from advisor import evidence, powersearch, proposals
    for group, theirs, moves in ((True, S, {R: "0"}), (True, R, {S: "0"}), (False, S, {R: "0"})):
        with Watch() as w:
            a = two_and_one((*LOW, (T, "3"))) if group else game(LOW)
            n = raised(w, a, group)
            own(a, theirs, "2")
            go(a, "optimize", SHORT, SHORT)
            eq([h for h, *_ in after(w, n)], ["same"])
            x = w.said[-1]
        rows = m._sessions_all()[str(a)]
        g = {**x["game"], "steps": powersearch.steps_of(7, 29, 2), "power": {"limit": 15, "source": "steam", "auto": False}, "context": evidence.same_config(rows[-1])}
        o = proposals.choose(rows, g)
        eq(o["proposal"] and [o["proposal"]["moves"], o["proposal"]["back"]], [moves, True], (group, theirs, o["why"], o["passed"]))
        eq(moves, x["said"]["today_moves"])
        if group and theirs == S:
            o = proposals.choose(rows, {k: v for k, v in g.items() if k != "rest"})
            assert not (o["proposal"] or {}).get("back"), o["proposal"]
    # the game took over what was raised: with the file's own prints, what it writes isn't offered, and half of a group has no print yet
    for group, theirs, moves in ((True, S, None), (True, R, None), (False, S, {R: "0"})):
        with Watch() as w:
            a = two_and_one((*LOW, (T, "3"))) if group else game(LOW)
            raised(w, a, group)
            go(a, "optimize")
            by_the_game(a, theirs)
            go(a, SHORT, SHORT)
            x = w.said[-1]
        rows = m._sessions_all()[str(a)]
        g = {**x["game"], "steps": powersearch.steps_of(7, 29, 2), "power": {"limit": 15, "source": "steam", "auto": False}, "context": evidence.same_config(rows[-1])}
        o = proposals.choose(rows, g)
        back = o["proposal"] if (o["proposal"] or {}).get("back") else None
        eq(back and back["moves"], moves, (group, theirs, o["why"], o["passed"]))
        assert theirs not in ((o["proposal"] or {}).get("moves") or {}), o["proposal"]
        if group:
            assert "print_unknown" in {q["why"] for q in o["passed"]}, o["passed"]


def lives(kinds, control=False):
    """Two raises or a group, whoever has each by then, and three turns: what's said is what's done, or it's said why not. NEGATIVE CONTROL: as it was, not"""
    count = {}
    for parts in ((), ALL) if control else ((),):
        seen = count[bool(parts)] = collections.Counter()
        for group, (who, v) in itertools.product((False, True), ((S, "1"), (R, "2"), ("game", S), ("game", R), ("both", "1"))):
            with as_it_was(*parts), Watch() as w:
                a = two_and_one((*LOW, (T, "3"))) if group else game(LOW)
                go(a, "optimize", SPARE, SPARE, *(() if group else ("optimize", SPARE, SPARE)))
                go(a, "optimize")
                if who == "game":
                    by_the_game(a, v)
                for k in (S, R) if who == "both" else (who,) if who != "game" else ():
                    own(a, k, v)
                before = wrote(a) if who == "both" else None
                for k in kinds:
                    go(a, "optimize", k, k)
                if before:
                    eq(wrote(a), (v, v), "theirs stay")
                for h, *_ in told(w):
                    seen[h] += 1
    print("      ", {("as it was" if k else "now"): dict(v) for k, v in count.items()})
    eq(count[False]["other"], 0)
    assert count[False]["same"] > 10 and (not control or count[True]["other"] > 0), count


@test
def lives_that_fall_short():
    lives((SHORT, SHORT, SHORT), True)


@test
def lives_short_of_power():
    lives((POWER, SHORT, SPARE))


@test
def lives_with_room_first():
    lives((SPARE, SHORT, STEADY))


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
