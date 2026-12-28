"""The game is updated and put back, build 1 → 2 → 1 (docs/design/b06/BUILDS.md): what's known, what's recommended, what's written and what's learned from, each by itself; and what goes first, reflections or shadows. As it is, and as it
was, that's only put in here, in memory, for the fault to be seen. Made-up games in a folder of the run's own.  Usage: python3 tests/test_build_back.py"""
import contextlib
import inspect
import itertools
import json
import re
import sys
import textwrap
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_gains as TG  # noqa: E402
import test_notes_back as N  # noqa: E402
from origin_bench import entries, m  # noqa: E402
from test_notes_back import Notes, build, known  # noqa: E402
from test_origin_real import GOAL, HERE, S, SHORT, SPARE, STEADY, eq, game, go  # noqa: E402

B, G, R = N.B, TG.G, N.B.R
TESTS = []


def test(f):
    TESTS.append(f)
    return f


# ---------------------------------------------------------------- as it was: the negative controls

def changed(src: str, *pairs) -> str:
    for a, b in pairs:
        assert src.count(a) == 1, (src.count(a), a)
        src = src.replace(a, b)
    return src


def was_gains():
    """gains.py going by what was known of another build, as it did"""
    mod = types.ModuleType("advisor.gains_was")
    mod.__package__ = "advisor"
    src = changed(Path(G.__file__).read_text(), ("(*w, -i if", "(*w, old[0], old[1], -i if"))
    exec(compile(src, "gains_was", "exec"), mod.__dict__)
    return mod


@contextlib.contextmanager
def was_learning():
    """_learn_from without two of the things that another build forgets: that lowering the graphics was seen to help, and what's told of what was seen there"""
    real, out = m.Plugin._learn_from, {}
    src = changed(textwrap.dedent(inspect.getsource(real)), ('for k in ("settled", "settled_as", "check", "checked", "note", "cpu_limited",', 'for k in ("settled", "settled_as", "check", "cpu_limited",'))
    exec(compile(src, "learn_from_was", "exec"), m.__dict__, out)
    m.Plugin._learn_from = out["_learn_from"]
    try:
        yield
    finally:
        m.Plugin._learn_from = real


# ---------------------------------------------------------------- what the plugin learns from today

def wrote(a) -> dict:
    """What the game's file says"""
    t = B.file_of(a).read_text()
    return {k: re.search(re.escape(k.rpartition("/")[2]) + r"\s*=\s*(\S+)", t).group(1) for k in (S, R)}


def said(a) -> dict:
    """Each by itself: the build the entry is of, whether it's known whose its watts are, what's recommended, what Optimize would write, what the file has, and how many votes there are"""
    e, g, pr = entries(a).get(HERE) or {}, m._tune_get(a, GOAL), m._load_profile(a)["presets"][GOAL]
    return {"build": e.get("build"), "known": bool(known(a, Notes).get("watts")) if e else False, "recommends": (g.get("watts"), g.get("gfx") or {}), "would_write": ({f["key"]: f["value"] for f in pr["files"]}, pr["tdp_w"]),
            "wrote": wrote(a), "votes": len(e.get("votes") or [])}


def few(a, *names) -> list:
    x = said(a)
    return [x[n] for n in names]


@test
def the_four_things_apart():
    """13 W learned in build 1. In 2, before anything's played there: known whose they are, recommended and applied, all three. A session in 2 starts its votes over, and takes none of that back; nor does going back to 1"""
    a = game()
    names = ("build", "known", "recommends", "votes")
    with Notes():
        go(a, SPARE, SPARE)
        eq(few(a, *names), ["1", True, (13, {}), 0])
        build(a, 2)
        eq(few(a, *names), ["1", True, (13, {}), 0], "updated, and not played: the plugin doesn't look at the build to recommend")
        go(a, "optimize")
        eq(said(a)["would_write"][1], 13, "nor for what Optimize writes")
        go(a, STEADY)
        eq(few(a, *names), ["2", True, (13, {}), 1], "one vote, of build 2: not a confirmation, and nobody asks for one")
        build(a, 1)
        go(a, STEADY)
        eq(few(a, *names), ["1", True, (13, {}), 1], "and one of build 1: the one of 2 is gone")


@test
def written_in_the_other_build():
    """A step of the graphics learned in 1 and not applied there: in 2, with nothing played, Optimize puts it in the game's file"""
    a = game()
    go(a, SHORT, SHORT)
    eq([wrote(a)[S], said(a)["recommends"][1]], ["3", {S: "2"}])
    build(a, 2)
    go(a, "optimize")
    eq([wrote(a)[S], entries(a)[HERE]["build"]], ["2", "1"])


@test
def votes_of_another_build_dont_count():
    """Two alike decide. One in 1, one in 2 and one in 1 decide nothing; two in a row in one build do. With nothing played in 2, the two of 1 are of 1. CONTROL: with no update, the second one decides"""
    for builds, decides in (((1, 1), True), ((1, 2), False), ((1, 2, 1), False), ((1, 2, 1, 1), True), ((1, 2, 2), True)):
        a = game()
        for n in builds:
            build(a, n)
            go(a, SPARE)
        eq(few(a, "recommends", "votes"), [(13 if decides else None, {}), 0 if decides else 1], builds)
    a = game()
    go(a, SPARE)
    build(a, 2)
    B.run(m.Plugin().get_game(a))
    build(a, 1)
    go(a, SPARE)
    eq(said(a)["recommends"], (13, {}), "only looked at in 2")
    a = game()  # (a session in 2 that casts no vote, for there's no reading of the GPU, starts them over all the same)
    go(a, SPARE)
    build(a, 2)
    go(a, (0.8, None, 10.0))
    eq(few(a, "build", "votes"), ["2", 0])
    build(a, 1)
    go(a, SPARE)
    eq(few(a, "recommends", "votes"), [(None, {}), 1])


@test
def settled_is_told_till_its_played():
    """That it's settled is said in 2 till the first session there, that takes it away. Going back to 1 doesn't bring it back: it has to be seen again"""
    a = game()
    go(a, *[STEADY] * 8)
    seen = [bool(m._tune_get(a, GOAL).get("settled"))]
    for n, plays in ((2, 0), (2, 1), (1, 0), (1, 1)):
        build(a, n)
        go(a, *[STEADY] * plays)
        seen.append(bool(m._tune_get(a, GOAL).get("settled")))
    eq(seen, [True, True, False, False, False])


@test
def the_players_own_stay():
    """The player puts shadows back to what they were after a step down was learned. Through 1 → 2 → 1, with Optimize and more learned in each, theirs is kept and written, whatever is learned; and what's learned goes to the other setting"""
    a = game()
    go(a, SHORT, SHORT)
    eq(said(a)["recommends"][1], {S: "2"})
    B.run(m.Plugin().set_override(a, GOAL, S, "3"))
    own, seen = {GOAL: {S: "3"}}, []
    for n in (1, 2, 1):
        build(a, n)
        go(a, "optimize", SHORT, SHORT, "optimize")
        x = said(a)
        eq([m._load_overrides(a), x["would_write"][0][S], x["wrote"][S]], [own, "3", "3"], n)
        seen.append(x["wrote"][R])
    eq([seen[-1] < "3", seen == sorted(seen, reverse=True)], [True, True], "reflections go down, a step or none in each")
    eq(m._load_overrides(a), own)


@test
def that_lowering_helps_is_seen_again_in_another_build():
    """In 1 a step down was checked, and it helped. In 2 that's forgotten, as that it didn't help and all the rest, and the first step in
    each build is checked"""
    def checks(a, *builds) -> list:
        out = []
        for n in builds:
            build(a, n)
            go(a, "optimize", SHORT, SHORT)
            e = entries(a)[HERE]
            out.append((bool(e.get("checked")), bool(e.get("check"))))
        return out
    fresh = game()
    build(fresh, 2)
    go(fresh, SHORT, SHORT)
    eq(bool(entries(fresh)[HERE].get("check")), True, "CONTROL: with nothing from before, it's checked")
    for was in (True, False):
        a = game()
        with was_learning() if was else contextlib.nullcontext():
            go(a, SHORT, SHORT, "optimize", STEADY, STEADY)
            eq([entries(a)[HERE].get("checked"), said(a)["recommends"][1]], [True, {S: "2"}], "seen to help")
            eq(checks(a, 2), [(True, False)] if was else [(False, True)], was)
            eq(said(a)["recommends"][1][S], "1", "the step itself is the same: what changes is whether it's looked at after")
            if not was:
                go(a, "optimize", SHORT, SHORT)  # (it doesn't help here)
                e = entries(a)[HERE]
                eq([bool(e.get("cpu_limited")), e["gfx"][S]], [True, "2"], "and it's undone: it goes back to what there was")
    a = game()  # (within one build it's the same with both)
    go(a, SHORT, SHORT, "optimize", STEADY, STEADY)
    eq(checks(a, 1), [(True, False)])


@test
def what_the_player_is_told_isnt_of_another_build():
    """In 1 lowering the graphics was checked, and it didn't help. A first bad session in 2 takes that away for learning, and what the player is told, that has the figures of 1, goes as well. As it was, it stayed"""
    for was in (True, False):
        a = game()
        with was_learning() if was else contextlib.nullcontext():
            go(a, SHORT, SHORT, "optimize", SHORT, SHORT)
            told = m._tune_get(a, GOAL)["note"]
            eq([told["kind"], told["via"], bool(entries(a)[HERE].get("cpu_limited"))], ["cause_pending", "check", True], "seen in 1")
            build(a, 2)
            eq(m._tune_get(a, GOAL).get("note"), told, "updated, and not played")
            go(a, "optimize", SHORT)
            eq([entries(a)[HERE].get("cpu_limited"), m._tune_get(a, GOAL).get("note")], [None, told if was else None], was)


# ---------------------------------------------------------------- reflections or shadows (gains.py: nobody calls it yet)

ROWS, TOP, GAME = TG.ROWS, TG.TOP, TG.GAME
CTX = {b: G.context(TG.play(TOP, 1, GAME, build=b)[0]) for b in "12"}
LOW = {**TOP, TG.T: "1"}


def concluded(g, notes: dict, key: str, costs: dict, b: str, **k) -> dict:
    e = next(x for x in (g.propose([r], TOP, {}, CTX[b]) for r in ROWS) if x["key"] == key)
    return g.conclude(notes, e, TG.try_(TOP, e, costs, build=b, **k), CTX[b])


def first(g, notes: dict, b: str, **k) -> tuple:
    e = g.propose(ROWS, LOW, notes, CTX[b], **k)
    return (e["key"], e["hypothesis"]) if e else None


@test
def reflections_first_only_where_they_were_seen_to_give():
    """The plan's exit: the preference is forgotten in another build till it's confirmed again. In 1 shadows gave nothing and reflections did. In 2, with nothing seen there, the usual order, as with
    nothing known; and first again once they're seen to give in 2"""
    for g, there in ((was_gains(), (TG.R, "gave_before")), (G, (TG.S, "cost"))):
        eq([first(g, {}, b) for b in "12"], [(TG.S, "cost")] * 2, "CONTROL: nothing known")
        notes = concluded(g, concluded(g, {}, TG.S, GAME, "1"), TG.R, GAME, "1")
        eq([first(g, notes, "1"), first(g, notes, "2")], [(TG.R, "gave"), there])
        # a weak try there confirms nothing
        eq(first(g, concluded(g, notes, TG.R, GAME, "2", scene=None), "2"), there, "weak")
        again = concluded(g, notes, TG.R, GAME, "2")
        eq(first(g, again, "2"), (TG.R, "gave"), "confirmed in 2")
        # what's known of the other one is still told, if it's what comes
        e = g.propose(ROWS[1:2], LOW, notes, CTX["2"])
        eq([e["key"], e["hypothesis"]], [TG.R, "gave_before"], "told as something to see again")


@test
def and_back_to_the_first_build():
    """Back in 1. With something concluded in 2, what was known of 1 isn't there any more, and what they gave in 2 doesn't count: the usual order. With nothing concluded in 2, the notes are 1's own and nobody knows it was
    updated: reflections first (decided: it's the same build)"""
    flat = {TG.S: 0.0, TG.R: 0.0}
    for g, gave in ((was_gains(), (TG.R, "gave_before")), (G, (TG.S, "cost"))):
        notes = concluded(g, concluded(g, {}, TG.S, GAME, "1"), TG.R, GAME, "1")
        eq(first(g, notes, "1"), (TG.R, "gave"), "nothing concluded in 2")
        eq(first(g, concluded(g, notes, TG.R, GAME, "2"), "1"), gave, "they gave in 2")
        eq(first(g, concluded(g, notes, TG.R, flat, "2"), "1"), (TG.S, "cost"), "they didn't")
        both = concluded(g, concluded(g, notes, TG.R, GAME, "2"), TG.R, GAME, "1")
        eq(first(g, both, "1"), (TG.R, "gave"), "seen again in 1")


@test
def what_gave_nothing_there_isnt_put_behind_either():
    """The same the other way: in 1 shadows gave nothing. In 2 they're in their usual place, and not behind what's never been tried"""
    for g, there in ((was_gains(), TG.R), (G, TG.S)):
        notes = concluded(g, {}, TG.S, GAME, "1")
        eq([first(g, notes, "1"), first(g, notes, "2")], [(TG.R, "cost"), (there, "cost")])


@test
def nor_with_only_a_part_concluded_there():
    """In 2 something else is concluded, and reflections aren't: what they gave in 1 still doesn't count. It did before ("before" is kept next to what's concluded in 2). And in 2 what's concluded there does"""
    for g, there in ((was_gains(), (TG.R, "gave_before")), (G, (TG.T, "cost"))):
        notes = concluded(g, concluded(g, {}, TG.R, GAME, "1"), TG.S, GAME, "2")
        eq(sorted(notes[g.key_of(CTX["2"])]["before"]), [TG.R])
        e = g.propose([ROWS[1], ROWS[2]], TOP, notes, CTX["2"])
        eq((e["key"], e["hypothesis"]), there if g is not G else (TG.R, "gave_before"), "between the two nobody tried there, the usual order")
        rows = [{**r, "category": {"reflections": "textures", "textures": "reflections"}.get(r["category"], r["category"])} for r in ROWS]
        e = g.propose(rows, TOP, notes, CTX["2"])  # (the same with reflections the last of the usual order)
        eq((e["key"], e["hypothesis"]), there)
        eq(g.propose(ROWS[:1], TOP, notes, CTX["2"]), None, "shadows gave nothing in 2: that's of 2")


@test
def nor_to_raise():
    """The same for more image, that goes the other way round: in 2, with nothing concluded and with something, the usual order"""
    low = {**TOP, TG.S: "1", TG.R: "1", "Reflections2": "1"}
    held = {"state": "better", "why": "fps", "confidence": "strong", "held": [G.HOLDS["met"]] * 2, "fps": {"delta": 5, "rel": 0.1, "way": 1}}
    for g, moves in ((was_gains(), True), (G, False)):
        up = {r["key"]: g.propose([r], low, {}, CTX["1"], dir="up") for r in ROWS[:2]}
        usual = g.propose(ROWS[:2], low, {}, CTX["2"], dir="up")["key"]
        other = next(k for k in up if k != usual)
        notes = g.conclude({}, up[other], held, CTX["1"])
        now = {**low, TG.T: "1"}  # (with something else moved: the very same set isn't tried twice)
        eq([g.propose(ROWS[:2], now, notes, CTX[b], dir="up")["key"] for b in "12"], [other, other if moves else usual], "it's first in 1")
        part = concluded(g, notes, TG.S, GAME, "2")  # (one down, in 2)
        eq(g.propose(ROWS[:2], now, part, CTX["2"], dir="up")["key"], other if moves else usual, "nor with something concluded in 2")


@test
def nothing_known_before_ever_chooses():
    """Whatever was concluded in 1 of each setting, whatever part of it in 2, whichever kind each one is, down and up: what comes first in 2 is what comes with nothing of 1. NEGATIVE CONTROL: as it was, some of them come in another order"""
    kinds, low = [r["category"] for r in ROWS], {TG.S: "2", TG.R: "2", "Reflections2": "2", TG.T: "2"}
    was, other, all_, told = was_gains(), {"down": 0, "up": 0}, 0, 0
    def noted(notes, r, dir, state, b, rel=0.1):
        e = G.propose([r], TOP if dir == "down" else {k: "1" for k in TOP}, {}, CTX[b], dir=dir)
        if state is None or e is None:
            return notes
        return G.conclude(notes, e, {"state": state, "why": "fps", "confidence": "strong", "held": [G.HOLDS["met"]] * 2, "fps": {"delta": 5, "rel": rel, "way": {"better": 1, "worse": -1}.get(state, 0)}}, CTX[b])
    for dir in ("down", "up"):
        for order in itertools.permutations(kinds):
            rows = [{**r, "category": c} for r, c in zip(ROWS, order)]
            for states in itertools.product((None, "better", "same", "worse", "unclear"), repeat=3):
                one = {}
                for n, (r, state) in enumerate(zip(rows, states)):
                    one = noted(one, r, dir, state, "1", 0.1 + n / 10)
                for part in (None, *((r, state) for r in rows for state in ("better", "same", "worse"))):
                    two, alone = (noted(x, *(part[0], dir, part[1]), "2") if part else x for x in (one, {}))
                    now, usual, old = (g.propose(rows, low, x, CTX["2"], dir=dir) for g, x in ((G, two), (G, alone), (was, two)))
                    what = lambda e: e and (e["key"], e["to"], e["values"])  # noqa: E731
                    eq(what(now), what(usual), (dir, order, states, part and (part[0]["key"], part[1])))
                    other[dir] += what(old) != what(usual)
                    all_, told = all_ + 1, told + bool(now and now["hypothesis"] == "gave_before")
    eq([all_, all(other.values()), told > 0], [2 * 6 * 125 * 10, True, True], "and that it gave something before is still told")


@test
def what_was_checked_in_the_first_counts_there():
    """Updated and put back with nothing played in 2: what was seen in 1 goes on, that it helps or that it doesn't, and what's told. With a session in 2 it's forgotten, and back in 1 it has to be seen again, as all the rest. What was learned stays in all of them, where to start from"""
    for looks, field in (((STEADY, STEADY), "checked"), ((SHORT, SHORT), "cpu_limited")):
        for plays in (0, 1):
            a = game()
            go(a, SHORT, SHORT, "optimize", *looks)
            gfx, seen = entries(a)[HERE]["gfx"], []
            for n, k in ((1, 0), (2, plays), (1, 0), (1, 1)):
                build(a, n)
                if k:
                    go(a, "optimize", SHORT)
                e = entries(a)[HERE]
                seen.append([bool(e.get(field)), e["gfx"]])
            eq(seen, [[True, gfx]] + [[not plays, gfx]] * 3, (field, plays))


@test
def back_in_the_first_its_own_counts_only_there():
    """DECIDED: back in 1 with nothing concluded in 2, what was seen in 1 counts, if all it was played with is the same. On another screen, limit, size, target, priority, charger or console it doesn't"""
    for g in (was_gains(), G):
        notes = concluded(g, concluded(g, {}, TG.S, GAME, "1"), TG.R, GAME, "1")
        g.propose(ROWS, LOW, notes, CTX["2"])  # (asked in 2: nothing's concluded)
        eq(first(g, notes, "1"), (TG.R, "gave"))
        for k, v in {"screen": "external", "limit": 20, "size": [1280, 720], "fg": "off", "target": 40}.items():
            e = g.propose(ROWS, LOW, notes, g.context(TG.play(TOP, 1, GAME, **{k: v})[0]))
            eq((e["key"], e["hypothesis"]), (TG.S, "cost"), k)
        for k, v in {"plugged": True, "goal": "calidad", "device": "steam_deck_lcd"}.items():
            rec = json.loads(json.dumps(TG.play(TOP, 1, GAME)[0]))
            for c in ("ctx0", "ctx1"):
                where = rec[c]["where"] if k == "device" else rec[c]
                assert where[k] != v
                where[k] = v
            here = g.context(rec)
            assert here and here != CTX["1"], k
            e = g.propose(ROWS, LOW, notes, here)
            eq((e["key"], e["hypothesis"]), (TG.S, "cost"), k)


@test
def what_the_player_set_isnt_moved_in_any():
    """Reflections, or shadows, set by the player: never what's tried, in 1, in 2 nor back, by either of their keys"""
    for g in (was_gains(), G):
        notes = concluded(g, concluded(g, {}, TG.S, GAME, "1"), TG.R, GAME, "1")
        for x in (notes, concluded(g, notes, TG.R, GAME, "2")):
            for b in "121":
                for mine in (TG.R, "Reflections2", TG.S):
                    e = g.propose(ROWS, LOW, x, CTX[b], fixed=[mine])
                    eq([mine in e["keys"], all(e["values"][k] == LOW[k] for k in [mine])], [False, True], (b, mine))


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
