"""Settings that go together (one name in the menu for two keys, or a group Unreal keeps twice) and the first graphics step down: docs/USER_JOURNEY.md, "Learning from sessions". Made-up games in a folder of the run's own.  Usage: python3 tests/test_group_step.py"""
import contextlib
import inspect
import json
import re
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import watch_bench as W  # noqa: E402
from origin_bench import entries, m  # noqa: E402
from test_decision import pair  # noqa: E402
from test_origin_real import FAR, GOAL, HERE, POWER, S, SHORT, STEADY, eq, game, go  # noqa: E402
from test_session_ids import R, T  # noqa: E402

from advisor import learn  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


# As the plugin was before: what the tests go by to say that the fault is there without the fix (tests/test_step_applied.py too)
WAS = (('if "rest" in ck and not told:', "if False:"), ("if not alone and (", "if False and ("), ('in_file.get(r["key"]) if r.get("also") else r["optimal"]', 'r["optimal"]'), ('if told and r["key"] not in mine and any(k in learned', 'if False and any(k in learned'))


# And with the rule for a group, but without asking, of one that's left out before it's looked at as a whole, whether something of it could still go down
NOT_ASKED = (('for k in [r["key"], *r["also"]] if r.get("also") else []:', "for k in []:"),)

# And with one by itself that the game writes as it was till then: noted as lowered though Optimize doesn't write it, checked, and nothing said of what it leaves out (docs/design/b06/APPLIED.md)
THEN = (("moves = ()  # Optimize", 'apart |= left or bool(r.get("also")) and -1 in moves and could(r); moves = () if r.get("also") else tuple(n for n in moves if n != 1)  # Optimize'), ("for x in theirs]))", "for x in theirs if False]))"),
        ("and not by_the_game & places and all(", "and not (len({*keys, *there}) > 1 and by_the_game & places) and all("), (" or mine & {*keys} or by_the_game & places):", "):"))


@contextlib.contextmanager
def before(changes=WAS, as_a_whole=False):
    """The plugin with this taken out, in memory: the step is written in all of them, whatever each one has, and judged whatever was played. changes: only those; as_a_whole: the rule for a group stays"""
    real, whole, out = m.Plugin._learn_from, m._as_a_whole, {}
    src = inspect.getsource(real)
    for a, b in changes:
        assert src.count(a) == 1, a
        src = src.replace(a, b)
    exec(compile(textwrap.dedent(src), "learn_from_before", "exec"), m.__dict__, out)
    m.Plugin._learn_from, m._as_a_whole = out["_learn_from"], whole if as_a_whole else lambda *x: ((-2, -1, 1), False)
    try:
        yield
    finally:
        m.Plugin._learn_from, m._as_a_whole = real, whole


def wrote(a) -> tuple:
    """What the game's file says, (S, R)"""
    t = B.file_of(a).read_text()
    return tuple(re.search(re.escape(k.rpartition("/")[2]) + r"\s*=\s*(\S+)", t).group(1) for k in (S, R))


def life(a, *kinds) -> list:
    """What the file has as each session is played, and after the last Optimize"""
    out = []
    for x in kinds:
        go(a, x)
        if x != "optimize" or x is kinds[-1]:
            out.append(wrote(a))
    return [x for i, x in enumerate(out) if not i or x != out[i - 1]]


LIFE = ("optimize", SHORT, SHORT, "optimize", SHORT, SHORT, "optimize")


def said(a) -> dict:
    e = (entries(a) or {}).get(HERE) or {}
    return {"gfx": e.get("gfx"), "watts": e.get("watts"), "check": (e.get("check") or {}).get("key"), "helps": bool(e.get("checked")), "doesnt": bool(e.get("cpu_limited")), "told": (m._tune_get(a, GOAL).get("note") or {}).get("kind")}


NOTHING = {"gfx": None, "watts": None, "check": None, "helps": False, "doesnt": False, "told": None}


def own(a, k, v):
    B.run(m.Plugin().set_override(a, GOAL, k, v))


def put(a, **k):
    """In what's learned, by hand"""
    d = json.loads(m.TUNE_FILE.read_text()) if m.TUNE_FILE.exists() else {}
    d.setdefault(str(a), {})[HERE] = k
    m.TUNE_FILE.write_text(json.dumps(d))


def two_and_one(values, **k) -> int:
    """S and R go together, and T goes by itself"""
    a = game(values, **k)
    f = m.PROFILES_DIR / f"{a}.json"
    d = json.loads(f.read_text())
    for e in d["presets"][GOAL]["files"]:
        if e["key"] in (S, R):
            e["label"] = "Same"
    f.write_text(json.dumps(d))
    return a


@test
def the_same_in_both():
    """CONTROL: at 3 and 3 both go down one step, it's judged, and they go back to what each had"""
    a = pair()
    eq(life(a, *LIFE), [("3", "3"), ("2", "2"), ("3", "3")])
    eq([said(a)["gfx"], said(a)["doesnt"]], [{S: "3", R: "3"}, True])
    a = pair()
    eq(life(a, "optimize", SHORT, SHORT, "optimize", STEADY, STEADY, "optimize"), [("3", "3"), ("2", "2")])
    eq(said(a)["helps"], True)


@test
def not_the_same_in_each():
    """One step would lower one and leave the other, or raise it, and going back would put in both a value one of them never had: 3 and 1 ended at 3 and 3 in the game's file. They aren't moved, nothing's said to have been seen, and no more watts are proposed for that, however long it goes on"""
    for values in (("3", "1"), ("3", "2"), ("2", "3"), ("1", "3")):
        a = pair(((S, values[0]), (R, values[1])))
        eq(life(a, *LIFE, SHORT, SHORT, "optimize", SHORT, SHORT, "optimize"), [values])
        eq(said(a), NOTHING, values)


@test
def as_it_was_the_fault_is_there():
    """NEGATIVE CONTROL: without the fix, up to the last Optimize, the game's file ends at what one of them never had; and one that's the player's, or another setting that changes, is judged as the step"""
    with before():
        for values, seen in ((("3", "3"), [("3", "3"), ("2", "2"), ("3", "3")]), (("3", "2"), [("3", "2"), ("2", "2"), ("3", "3")]), (("3", "1"), [("3", "1"), ("2", "2"), ("3", "3")]), (("2", "3"), [("2", "3"), ("1", "1"), ("2", "2")])):
            a = pair(((S, values[0]), (R, values[1])))
            eq([life(a, *LIFE), said(a)["doesnt"]], [seen, True], values)
        a = pair()
        own(a, R, "1")
        go(a, *LIFE)
        eq([said(a)["doesnt"], said(a)["gfx"]], [True, {S: "3", R: "3"}])
        a = game()
        go(a, "optimize", SHORT, SHORT, "optimize")
        own(a, R, "1")
        go(a, "optimize", SHORT, SHORT)
        eq(said(a)["doesnt"], True)


@test
def another_setting_goes_down_instead():
    """With another one that can: that's the step, it's checked, and the two that go together stay as they are to the end"""
    a = two_and_one(((S, "3"), (R, "1"), (T, "3")))
    go(a, "optimize", SHORT, SHORT)
    eq([said(a)["gfx"], said(a)["check"]], [{T: "2"}, T])
    go(a, "optimize", SHORT, SHORT, "optimize")
    eq([said(a)["gfx"], said(a)["doesnt"], wrote(a)], [{T: "3"}, True, ("3", "1")])


@test
def one_is_the_players():
    """Whichever it is, at whatever value, also the very one the step would give: the group isn't moved, and leaving it out asks for no more watts. Each stays at theirs"""
    for k, v, there in ((R, "1", ("3", "1")), (R, "2", ("3", "2")), (R, "3", ("3", "3")), (S, "2", ("2", "3")), (S, "3", ("3", "3"))):
        a = pair()
        own(a, k, v)
        eq(life(a, *LIFE, SHORT, SHORT, "optimize"), [there], (k, v))
        eq([said(a), m._load_overrides(a)], [NOTHING, {GOAL: {k: v}}], (k, v))


@test
def one_is_the_players_after_it_was_learned():
    """The two were learned together, and then the player sets one. With the other at its lowest there's nothing left out, and more watts are proposed. What was raised before still goes back when it no longer holds. And what's theirs stays"""
    a = pair()
    put(a, gfx={S: "0", R: "0"}, build="1")
    own(a, R, "3")
    go(a, "optimize", SHORT, SHORT)
    eq([wrote(a), said(a)["watts"]], [("0", "3"), 17])
    a = pair()
    put(a, gfx={S: "3", R: "3"}, build="1", raised=[S], mirrors={S: [R]}, spent="gfx")
    own(a, R, "1")
    go(a, "optimize", SHORT, SHORT, "optimize")
    eq([said(a)["gfx"][S], entries(a)[HERE].get("no_raise"), wrote(a), said(a)["watts"]], ["2", [S], ("2", "1"), None])


@test
def all_of_them_are_the_players():
    """As it's always been with a setting of theirs: there's nothing SweetSpot may lower, and more watts are proposed. Nothing is left out of a step for not being sure"""
    a = pair()
    own(a, S, "3")
    own(a, R, "3")
    go(a, "optimize", SHORT, SHORT)
    eq([said(a)["gfx"], said(a)["watts"], wrote(a)], [None, 17, ("3", "3")])


@test
def the_whole_power_limit_used_is_another_thing():
    """More watts because the limit is what's short don't come from leaving the group out: they're proposed the same"""
    seen = []
    for values in (((S, "3"), (R, "3")), ((S, "3"), (R, "1"))):
        a = pair(values)
        go(a, "optimize", POWER, POWER)
        seen.append([said(a)["watts"], said(a)["gfx"]])
    eq(seen, [[17, None]] * 2)


@test
def theirs_while_its_looked_at():
    """The step is there whole, and the player sets one of the two before its sessions or between them: it isn't judged, nor taken back from what's theirs"""
    for n in (0, 1):
        for v in ("2", "3"):
            for kind in (SHORT, STEADY):
                a = pair()
                go(a, "optimize", SHORT, SHORT, "optimize", *[kind] * n)
                own(a, R, v)
                go(a, "optimize", *[kind] * (2 - n), "optimize")
                x = said(a)
                eq([x["helps"], x["doesnt"], x["told"], x["check"], x["watts"], wrote(a)], [False, False, None, None, None, ("2", v)], (n, v))


@test
def another_setting_changes_meanwhile():
    """Not one of the step's: what's compared isn't the step alone. Before its first session, between the two, or only for the first. It isn't said to help nor not to, and with nothing changed it is"""
    for make, them in ((game, (S,)), (lambda: two_and_one(((S, "3"), (R, "3"), (T, "3"))), (S, R))):
        k = R if make is game else T
        for kind, what in ((SHORT, "doesnt"), (STEADY, "helps")):
            for there in (("1", "1"), ("3", "1"), ("1", "3"), ("3", "3")):
                a = make()
                go(a, "optimize", SHORT, SHORT, "optimize")
                eq(said(a)["check"], S)
                last = "3"
                for v in there:
                    if v != last:
                        own(a, k, v)
                        go(a, "optimize")
                        last = v
                    go(a, kind)
                x = said(a)
                eq([x["helps"], x["doesnt"], x["watts"]], [there == ("3", "3") and what == "helps", there == ("3", "3") and what == "doesnt", None], (them, there, what))
                if there != ("3", "3"):
                    # the step stays. Changed before both, those two are alike and ask for another, to be looked at from the start
                    again = there == ("1", "1") and kind is SHORT
                    eq([{q: x["gfx"].get(q) for q in them}, x["check"], (entries(a)[HERE].get("check") or {}).get("after")], [dict.fromkeys(them, "1" if again else "2"), S if again else None, [] if again else None], there)


@test
def when_it_cant_be_told():
    """The profile can't be read as one session is learned: that one isn't counted, and the next ones judge it"""
    a = pair()
    go(a, "optimize", SHORT, SHORT, "optimize")
    real, load = m.Plugin._learn_from, m._load_profile

    async def learns(p, x, rec, *y, **k):
        m._load_profile = lambda *z, **q: None
        try:
            return await real(p, x, rec, *y, **k)
        finally:
            m._load_profile = load
    m.Plugin._learn_from = learns
    try:
        go(a, SHORT)
    finally:
        m.Plugin._learn_from = real
    eq([said(a)["check"], entries(a)[HERE]["check"]["after"]], [S, []])
    go(a, SHORT, SHORT)
    eq(said(a)["doesnt"], True)


@test
def one_kept_by_an_earlier_version():
    """It doesn't say what else there was, nor what each one had. Of two that go together, it's let go; of only one, it's looked at as it was then"""
    for make, judged in ((lambda: pair(((S, "3"), (R, "3"))), False), (game, True)):
        a = make()
        go(a, "optimize", SHORT, SHORT, "optimize")
        d = json.loads(m.TUNE_FILE.read_text())
        assert d[str(a)][HERE]["check"].pop("rest")
        m.TUNE_FILE.write_text(json.dumps(d))
        go(a, SHORT, SHORT)
        eq([said(a)["doesnt"], said(a)["gfx"][S]], [judged, "3" if judged else ("1" if said(a)["check"] else "2")], judged)


@test
def the_one_that_isnt_written_yet():
    """The second isn't among what Optimize writes, and it's there in the file: it's that value that has to be the same"""
    for value, moves in (("3", True), ("1", False)):
        a = pair()
        f = m.PROFILES_DIR / f"{a}.json"
        go(a, "optimize")
        d = json.loads(f.read_text())
        d["presets"]["calidad"] = json.loads(json.dumps(d["presets"][GOAL]))  # (the name they share is known by another priority's)
        d["presets"][GOAL]["files"] = [e for e in d["presets"][GOAL]["files"] if e["key"] != R]
        f.write_text(json.dumps(d))
        g = B.file_of(a)
        g.write_text(re.sub(r"(ReflectionQuality\s*=\s*)\S+", rf"\g<1>{value}", g.read_text()))
        go(a, "optimize", SHORT, SHORT, "optimize")
        eq(wrote(a), ("2", "2") if moves else ("3", value), said(a))


def only_one_written(key, value, a=None):
    """A game whose goal writes just one of the two, and the other (key) is in the file at value, or isn't there (None)"""
    a = a or pair()
    f = m.PROFILES_DIR / f"{a}.json"
    go(a, "optimize")
    d = json.loads(f.read_text())
    d["presets"]["calidad"] = json.loads(json.dumps(d["presets"][GOAL]))  # (the name they share is known by another priority's)
    d["presets"][GOAL]["files"] = [e for e in d["presets"][GOAL]["files"] if e["key"] != key]
    f.write_text(json.dumps(d))
    g, name = B.file_of(a), key.rpartition("/")[2]
    g.write_text(re.sub(rf"{name}\s*=\s*\S+\n?", "" if value is None else f"{name}={value}\n", g.read_text()))
    return a, lambda: (re.search(rf"{name}\s*=\s*(\S+)", g.read_text()) or [None, None])[1]


@test
def one_at_a_value_nobody_knows():
    """One of the two is at a value that isn't on its scale, or isn't in the file, whichever of them it is. The other could still go down, and so neither more power nor "it can't reach it" comes of leaving the group out. The unknown one isn't touched"""
    for key, other in ((S, R), (R, S)):
        for value in ("9", "custom", None):
            a, now = only_one_written(key, value)
            go(a, "optimize", SHORT, SHORT)
            if value is None:  # (not in the file, it's no part of what goes together there: the other one is by itself, a step down from its own and back to it)
                eq([said(a)["gfx"], said(a)["watts"], now()], [{other: "2"}, None, None], key)
                go(a, "optimize", SHORT, SHORT)
                eq([said(a)["gfx"], said(a)["watts"], now()], [{other: "3"}, None, None], key)
            else:
                go(a, "optimize", SHORT, SHORT)
                eq([said(a), now()], [NOTHING, value], (key, value))
            # NOT for that: the limit used up is something else, and it's what's short
            a, now = only_one_written(key, value)
            go(a, "optimize", POWER, POWER)
            eq([said(a)["watts"], said(a)["gfx"], now()], [17, None, value], (key, value))
            # nor when there's nothing left that could go down: at its lowest, or the player's
            for theirs in (False, True):
                a, now = only_one_written(key, value)
                if theirs:
                    own(a, other, "3")
                else:
                    f = m.PROFILES_DIR / f"{a}.json"
                    d = json.loads(f.read_text())
                    d["presets"][GOAL]["files"] = [{**e, "value": "0"} if e["key"] == other else e for e in d["presets"][GOAL]["files"]]
                    f.write_text(json.dumps(d))
                go(a, "optimize", SHORT, SHORT)
                eq([said(a)["watts"], said(a)["gfx"], now()], [17, None, value], (key, value, theirs))


@test
def without_asking_the_fault_is_there():
    """NEGATIVE CONTROL: not asking it, one at a value nobody knows gives more power, though the other could still go down"""
    for key in (S, R):
        for value in ("9", "custom"):
            for asked in (True, False):
                a, now = only_one_written(key, value)
                with contextlib.nullcontext() if asked else before(NOT_ASKED, True):
                    go(a, "optimize", SHORT, SHORT)
                eq([said(a)["watts"], said(a)["gfx"], now()], [None if asked or key == R else 17, None, value], (key, value, asked))


@test
def the_other_ways_of_being_left_out():
    """One that Optimize can't write, one whose step would bring frame generation, and what was learned and isn't written: nothing's proposed while something of the group could go down, and more power is when nothing could"""
    entry, brings = m._tune_entry, m._generates
    for name, key, other in (("not writable", S, R), ("not writable", R, S), ("frame generation", S, R), ("frame generation", R, S), ("learned", S, R)):
        for lowest in (False, True):
            if name == "not writable":
                a, now = only_one_written(key, "3")
                m._tune_entry = lambda spec, k, v: None if k == key else entry(spec, k, v)
            elif name == "frame generation":
                a = pair()
                m._generates = lambda e, menus: e["key"] == key and str(e.get("value")) == "2" or brings(e, menus)
            else:  # (the one that names the group is at its lowest: it's the other one that could go down)
                a, now = only_one_written(key, "0")
                put(a, gfx={key: "1", other: "3"}, build="1")
                real = m._apply_tune
                m._apply_tune = lambda *x: None
            try:
                if lowest:
                    own(a, other, "3")
                go(a, "optimize", SHORT, SHORT)
            finally:
                m._tune_entry, m._generates = entry, brings
                if name == "learned":
                    m._apply_tune = real
            eq([said(a)["watts"], (said(a)["gfx"] or {}).get(other, "3")], [17 if lowest else None, "3"], (name, key, lowest))


@test
def nor_that_it_cant_be_reached():
    """The same at the most watts there are, with another setting at its lowest: "it can't reach it" isn't said while the other of the two could go down, and it is when it couldn't"""
    for key, other in ((S, R), (R, S)):
        seen = []
        for theirs in (False, True):
            a, now = only_one_written(key, "9", two_and_one(((S, "3"), (R, "3"), (T, "0")), limit=30))
            if theirs:
                own(a, other, "3")
            go(a, "optimize", SHORT, SHORT)
            seen.append([said(a)["watts"], said(a)["gfx"], said(a)["told"], now()])
        eq(seen, [[None, None, None, "9"], [None, None, "cant_reach", "9"]], key)


@test
def a_group_unreal_keeps_twice():
    """The same in both places, it's a step as any. With the player's own on the second one, it isn't whole: nothing's judged by it, and it isn't lowered"""
    a = W.unreal()
    go(a, SHORT, SHORT)
    e = entries(a)[HERE]
    k = e["check"]["key"]
    second = next(c for c, group in m._second_places(m._load_profile(a)["presets"][GOAL]["files"]).items() if group["key"] == k).split("::", 1)[1]
    go(a, "optimize", SHORT, SHORT)
    eq([bool(entries(a)[HERE].get("cpu_limited")), entries(a)[HERE]["gfx"][k]], [True, e["check"]["before"]])
    b = W.unreal()
    own(b, second, "1")
    go(b, "optimize", SHORT, SHORT)
    x = entries(b)[HERE]
    eq([k in (x.get("gfx") or {}), (x.get("check") or {}).get("key") not in (None, k), x.get("watts")], [False, True, None], "another one goes down")


@test
def none_of_them_is_written():
    """Optimize writes neither, and what it'd have for them (2) isn't what the file has (3): the step goes from 3, and back to 3"""
    a = pair()
    f = m.PROFILES_DIR / f"{a}.json"
    go(a, "optimize")
    d = json.loads(f.read_text())
    d["presets"]["calidad"] = json.loads(json.dumps(d["presets"][GOAL]))
    d["presets"][GOAL]["files"] = [{**d["presets"][GOAL]["files"][0], "key": T, "label": "Other", "value": "3"}]
    f.write_text(json.dumps(d))
    real = m._optimal_table
    m._optimal_table = lambda x, g, *y: (lambda t: {**t, "rows": [{**r, "optimal": "2"} if r["key"] == S and not (entries(a).get(HERE) or {}).get("gfx") else r for r in t["rows"]]})(real(x, g, *y))
    try:
        own(a, T, "3")  # (so that the two are what's left to lower)
        seen = life(a, "optimize", SHORT, SHORT, "optimize", SHORT, SHORT, "optimize")
    finally:
        m._optimal_table = real
    eq(seen, [("3", "3"), ("2", "2"), ("3", "3")])


@test
def two_steps_at_once():
    """Far from the target it's two steps: the same rule, and the same way back"""
    a = pair()
    eq(life(a, "optimize", FAR, FAR, "optimize", FAR, FAR, "optimize"), [("3", "3"), ("1", "1"), ("3", "3")])
    a = pair(((S, "3"), (R, "2")))
    eq(life(a, "optimize", FAR, FAR, "optimize"), [("3", "2")])


@test
def one_the_game_writes_itself():
    """The game sets one of the two by itself: they aren't moved together, and if it's known while they're looked at, nothing's said of the step"""
    def by_the_game(a):
        f = next(e for e in m._load_profile(a)["presets"][GOAL]["files"] if e["key"] == R)
        m._set_last(a, game_sets=[m._gkey(f)])
    a = pair()
    go(a, "optimize")
    by_the_game(a)
    eq(life(a, SHORT, SHORT, "optimize"), [("3", "3")])
    eq(said(a), NOTHING)
    a = pair()
    go(a, "optimize", SHORT, SHORT, "optimize")
    by_the_game(a)
    go(a, SHORT, SHORT)
    x = said(a)
    eq([x["helps"], x["doesnt"], x["told"], x["watts"], x["gfx"]], [False, False, None, None, {S: "2", R: "2"}])


@test
def what_is_a_whole():
    """_as_a_whole by itself: (the steps that move all of it alike, some of it could still go down)"""
    ALL, NONE = (-2, -1, 1), ()
    sc = {"kind": "scale", "order": ["0", "1", "2", "3"]}
    f = lambda **v: [{"file": "f", "key": k, "value": x} for k, x in v.items()]  # noqa: E731
    w = lambda files, scales=None, mine=(), game=(), now=None, able=True: m._as_a_whole({"key": "a", "also": ["b"]}, files, {"a": sc, "b": sc} if scales is None else scales, set(mine), set(game), now or {}, lambda k: able)  # noqa: E731
    eq(w(f(a="3", b="3")), (ALL, False))
    eq(w(f(a=3, b="3")), (ALL, False), "said another way")
    eq([w(f(a="3", b="2")), w(f(a="0", b="3")), w(f(a="3", b="0"))], [(NONE, True)] * 3)
    eq(w(f(a="0", b="0")), (ALL, False), "at its lowest, as any other")
    eq([w(f(a="9", b="9")), w(f(a="3", b="3"), {"a": {"kind": "upscaler"}, "b": {"kind": "upscaler"}}), w(f(a="3", b="3"), {})], [(NONE, False)] * 3, "nothing of it can move: more watts aren't held for that")
    eq(w(f(a="3", b="3"), {"a": sc, "b": {"kind": "scale", "order": ["0", "2", "3"]}}), ((-1, 1), False), "one step down is the same, and two aren't")
    eq(w(f(a="3", b="3"), {"a": sc, "b": {"kind": "scale", "order": ["0", "1", "2", "3", "4"]}}), ((-2, -1), False), "both can go down, and only one up")
    eq([w(f(a="3", b="3"), mine="b"), w(f(a="3", b="3"), mine="a"), w(f(a="3", b="3"), mine="ab")], [(NONE, True), (NONE, True), (NONE, False)])
    eq(w(f(a="3", b="3"), game=["f::b"]), (NONE, True))
    eq([w(f(a="3"), now={"b": "3"}), w(f(a="3"), now={"b": "1"}), w(f(a="3")), w(f(a="3"), now={"b": "3"}, able=False)], [(ALL, False), (NONE, True), (NONE, True), (NONE, True)])
    g = lambda a, b, *bring: m._as_a_whole({"key": "a", "also": ["b"]}, f(a=a, b=b), {"a": sc, "b": sc}, set(), set(), {}, bool, lambda k, v: (k, v) in bring)  # noqa: E731
    eq([g("3", "3", ("b", "2")), g("3", "3", ("b", "1")), g("0", "3", ("b", "2")), g("2", "2", ("b", "3"))], [((-2, 1), True), ((-1, 1), False), (NONE, False), ((-2, -1), False)], "no step brings frame generation, by any of them, nor is that one something left to lower")
    eq(w([{"file": "f", "key": k, "value": v} for k, v in (("a", True), ("b", True))], {k: {"kind": "toggle"} for k in "ab"}), (ALL, False))
    eq(m._as_a_whole({"key": "a"}, f(a="3"), {"a": sc}, {"a"}, {"f::a"}, {}, bool), (ALL, False), "only one: it isn't of this")


@test
def what_learning_decides():
    """learn.decide by itself"""
    rows = [{"key": "a", "category": "shadows", "lowest": False, "highest": False, "moves": ()}, {"key": "b", "category": "detail", "lowest": False, "highest": False}]
    ctx = {"limit": 15, "min_w": 7, "max_w": 30, "step_w": 2, "fps_lower": 30, "priority": "calidad", "apart": True}
    d = lambda kinds, rows=rows, **k: learn.decide(kinds, {**ctx, "rows": rows, **k})  # noqa: E731
    low = [rows[0], {**rows[1], "lowest": True, "cap": True}]
    eq(d(["gpu", "gpu"]), {"kind": "gfx", "key": "b", "steps": -1})
    eq([d(["gpu", "gpu"], low), d(["gpu", "gpu"], low, limit=30)], [None, None], "nor more watts, nor that it can't")
    eq(d(["gpu", "gpu"], low, apart=False), {"kind": "power", "watts": 17}, "all of it at its lowest: as always")
    one = [{**rows[0], "moves": (-1,)}]
    eq([d(["gpu_far", "gpu_far"], one, apart=False), d(["spare", "spare"], one, apart=False)], [{"kind": "gfx", "key": "a", "steps": -1}, {"kind": "power", "watts": 13}], "one step if two aren't alike, and not up")
    eq(d(["power", "power"], low), {"kind": "power", "watts": 17})
    eq(d(["spare", "spare"], low), {"kind": "power", "watts": 13}, "not raised either: they'd go back to what they never had")
    eq(d(["gpu", "gpu"], low, last_raised="a"), {"kind": "gfx", "key": "a", "steps": -1, "undo_raise": True}, "what was raised before goes back as it did")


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
