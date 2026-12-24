"""Where each learned value was learned (advisor/origin.py, docs/design/b06/ORIGIN.md), on made-up entries. Pure.
Usage: python3 tests/test_origin.py"""
import ast
import copy
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
from advisor import identity as I, origin as O  # noqa: E402

TESTS = []
S, R, T = "Video/Shadow", "Video/Reflection", "Video/Texture"
WAY = "equilibrado@=60|own|1920x1080|bat"
MARK, THEIRS = "a" * 32, "b" * 32
ME = O.who("1", WAY, "rog_ally_x")
NEW = O.who("1", WAY, "generic", MARK)


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def saved(x):
    return json.loads(json.dumps(x))


def learn(was, change, learned, w=ME, sid="s1", back=()):
    """A session that decides something: change goes over the entry in place, as main.py's step(). Through JSON each time, as it'd be kept."""
    now = copy.deepcopy(was)
    change(now)
    before = saved([was, now])
    out = saved(O.decided(was, now, learned, w, sid, back))
    eq(saved([was, now]), before, "what it's given isn't changed")
    eq({k: v for k, v in out.items() if k != "origin"}, {k: v for k, v in saved(now).items() if k != "origin"}, "nor what an entry says")
    return out


def lower(was, key, value, w=ME, sid="s1"):
    return learn(was, lambda g: g.setdefault("gfx", {}).update({key: value}), [("gfx", key)], w, sid)


# ---------------------------------------------------------------- each row of the table in ORIGIN.md

@test
def a_step_in_the_graphics():
    e = learn({}, lambda g: g.update(gfx={S: 2, T: 2}, raised=[S], spent="gfx", mirrors={S: [T]}), [("gfx", S), ("gfx", T), ("raised", S), ("spent",), ("mirrors", S)])
    eq(O.known(e, ME), {"spent": True, "gfx": {S: True, T: True}, "mirrors": {S: True}, "raised": [True]})
    eq([O.accredited(e, ME), sorted(e["origin"]["gfx"][S])], [True, ["of", "sid"]])
    e2 = lower(e, R, 1, sid="s2")
    eq([O.accredited(e2, ME), e2["origin"]["gfx"][S], e2["origin"]["gfx"][R]["sid"]], [True, e["origin"]["gfx"][S], "s2"], "the rest keep their own")


@test
def a_step_in_the_watts_and_back():
    e = learn({}, lambda g: g.update(watts=17, lowered=[19], spent="watts"), [("watts",), ("lowered", 19), ("spent",)])
    e = learn(e, lambda g: g.update(watts=15, lowered=[19, 17]), [("watts",), ("lowered", 17), ("spent",)], sid="s2")
    eq([O.accredited(e, ME), [o["sid"] for o in e["origin"]["lowered"]]], [True, ["s1", "s2"]])
    # it didn't hold: back to where it did, and a floor
    e = learn(e, lambda g: g.update(watts=17, lowered=[19], floor=17), [("watts",), ("floor",)], sid="s3")
    eq([O.accredited(e, ME), e["origin"]["watts"]["sid"], [o["sid"] for o in e["origin"]["lowered"]]], [True, "s3", ["s1"]], "what's taken out takes its own along")


@test
def lowering_didnt_help():
    """The check undoes its step: the setting is as it was before it, with the origin it had, that the check kept; or with none, if it had none."""
    for before in (lower({}, S, 3, sid="s0"), {"gfx": {S: 3}}):
        e = lower(before, S, 2)
        e["check"] = {"key": S, **O.kept({"gfx": {S: 3}}, before)}
        e = saved(e)
        now = copy.deepcopy(e)
        check = now.pop("check")
        now["gfx"][S], now["cpu_limited"] = 3, {"label": "x", "base": 40}
        out = O.decided(e, now, [("cpu_limited",)], ME, "s2", [check])
        eq([O.known(out, ME), (out["origin"].get("gfx") or {}).get(S)], [{"cpu_limited": True, "gfx": {S: "origin" in before}}, (before.get("origin") or {}).get("gfx", {}).get(S)])


@test
def an_offer_taken_back():
    """unspent["was"] puts back what there was, each with the origin it had: also a list that's longer, and one that wasn't known."""
    before = learn({"gfx": {T: "1"}, "raised": [T]}, lambda g: (g.update(watts=19, lowered=[21]), g["gfx"].update({S: 2})), [("watts",), ("lowered", 21), ("gfx", S)])
    spends = ("watts", "gfx", "raised", "lowered", "spent", "dir")
    was = O.kept({k: before[k] for k in spends if k in before}, before)
    e = learn(before, lambda g: g.update(watts=17, lowered=[21, 19], spent="watts", unspent={"was": was}), [("watts",), ("lowered", 19), ("spent",)], sid="s2")
    now = copy.deepcopy(e)
    un = now.pop("unspent")
    for k in spends:
        now.pop(k, None)
    now.update({k: v for k, v in un["was"].items() if k != "origin"})
    out = O.decided(e, now, [], ME, "s3", [un["was"]])
    eq([O.known(out, ME), out["origin"]], [O.known(before, ME), before["origin"]])
    eq(O.known(out, ME), {"watts": True, "gfx": {T: False, S: True}, "lowered": [True], "raised": [False]})
    # an offer from before that was noted: the limit it was being played at is what there was, and nobody learned it
    old = learn(e, lambda g: g.update(watts=19), [], sid="s3")
    eq([O.known(old, ME)["watts"], O.accredited(old, ME)], [False, False])


@test
def an_offer_taken_back_that_had_changed_nothing():
    """A step that decides again what there already was, and is undone: it's as it was before it, known or not. The origin the step gave goes with it."""
    before = learn({"spent": "watts", "gfx": {T: 2}}, lambda g: (g.update(watts=19, lowered=[21]), g["gfx"].update({S: 1})), [("watts",), ("lowered", 21), ("gfx", S)])
    was = O.kept({k: v for k, v in before.items() if k != "origin"}, before)
    e = learn(before, lambda g: (g.update(watts=17, lowered=[21, 19]), g["gfx"].update({S: 2, T: 2})), [("watts",), ("lowered", 19), ("spent",), ("gfx", S), ("gfx", T)], sid="s2")
    eq(O.accredited(e, ME), True)
    out = learn(e, lambda g: (g.clear(), g.update({k: copy.deepcopy(v) for k, v in was.items() if k != "origin"})), [], sid="s3", back=[was])
    eq([O.known(out, ME), out["origin"]], [O.known(before, ME), before["origin"]])
    # the same in a row, decided again one by one: it's as it was kept
    row = {"raised": [S, T]}
    again = learn(row, lambda g: g.update(raised=[]), [])
    again = learn(again, lambda g: g.update(raised=[S, T]), [("raised", S), ("raised", T)], sid="s2")
    eq([O.accredited(again, ME), O.known(learn(again, lambda g: None, [], sid="s3", back=[O.kept(row, row)]), ME)], [True, {"raised": [False, False]}])
    eq([O.accredited(out, ME), O.known(out, ME)["spent"], O.known(out, ME)["gfx"]], [False, False, {T: False, S: True}])


@test
def the_first_step_doesnt_help():
    """With nothing learned of a setting before its step, undoing it is this session's own decision: it's told as learned. Without that, nobody would know where it comes from."""
    e = learn({}, lambda g: g.update(gfx={S: 2}, raised=[S]), [("gfx", S), ("raised", S)])
    undo = lambda g: (g["gfx"].update({S: 3}), g.update(cpu_limited={"base": 40}))  # noqa: E731
    eq([O.accredited(learn(e, undo, x, sid="s2"), ME) for x in ([("cpu_limited",), ("gfx", S)], [("cpu_limited",)])], [True, False])


@test
def what_changes_nothing_of_it():
    e = learn({}, lambda g: g.update(watts=17, floor=15, new=["watts"], votes=[1]), [("watts",), ("floor",)])
    e2 = learn(e, lambda g: (g.pop("new"), g.update(votes=[], at=5, note={"kind": "x"}, place=["x"])), [])
    eq([e2["origin"], O.accredited(e2, ME)], [e["origin"], True])
    e3 = learn(e2, lambda g: g.pop("floor"), [])
    eq([sorted(e3["origin"]), O.accredited(e3, ME)], [["watts"], True], "forgotten with an update, and its origin with it")


@test
def conclusions_too():
    e = learn({}, lambda g: g.update(checked=True, settled=True, settled_as=["1", 60, None]), [("checked",), ("settled",), ("settled_as",)])
    eq(O.known(e, ME), {"checked": True, "settled": True, "settled_as": True})
    eq(O.known({k: v for k, v in e.items() if k != "origin"}, ME), {"checked": False, "settled": False, "settled_as": False})


# ---------------------------------------------------------------- what's never given one

@test
def being_different_isnt_enough():
    e = learn({"watts": 17}, lambda g: g.update(watts=15, floor=15, gfx={S: 1}, lowered=[17]), [])
    eq(["origin" in e, O.accredited(e, ME)], [False, False])
    e = learn({}, lambda g: g.update(watts=15), [("watts",), ("floor",), ("gfx", S), ("lowered", 3)])
    eq(O.known(e, ME), {"watts": True}, "nor saying that something was learned that isn't there")


@test
def what_was_there_before_stays_unknown():
    """Any older shape: played and learned on top of, only what's decided now is known, and the whole of it isn't, for good."""
    for old in ({"watts": 15, "lowered": [21], "raised": [R], "spent": "watts"}, {"watts": 15, "place": ["rog_ally_x", "own", None]}, {"gfx": {S: 1, R: 1}, "place": None, "votes": []},
                {"watts": 15, "gfx": {S: "1"}, "origin": None}, {"watts": 15, "gfx": {S: "1"}, "origin": {"watts": "s1", "gfx": [1]}}, {"watts": 15, "gfx": {S: "1"}, "origin": {"watts": {"sid": "s", "of": "x"}}}):
        eq(O.accredited(old, ME), False, str(old))
        e = old
        for n in range(3):
            e = lower(e, T, n, sid=f"s{n}")
            k = O.known(e, ME)
            eq([k["gfx"][T], O.accredited(e, ME)], [True, False], str(old))
        for f in ("watts", "lowered", "raised"):
            if f in old:
                eq(k[f], False if f == "watts" else [False], str(old))
    # decided again, that value is its own; and once it's all been, or let go of, the whole is
    e = learn({"watts": 15, "lowered": [21]}, lambda g: g.update(watts=13, lowered=[21, 15]), [("watts",), ("lowered", 15)])
    eq(O.known(e, ME), {"watts": True, "lowered": [False, True]})
    e = learn(e, lambda g: g.update(lowered=[15]), [])
    eq(O.accredited(e, ME), True)


@test
def an_estimate_isnt_learned():
    """Worked out from a value that had its origin, it has none; changed in part, only that part has. And while it's an estimate nothing of it is known, whatever it says."""
    real = learn({}, lambda g: g.update(watts=17, gfx={S: 2}, lowered=[19]), [("watts",), ("gfx", S), ("lowered", 19)])
    for kind in ({"inherited": "context"}, {"inherited": "before"}, {"estimated": True}):
        guess = {**saved(real), **kind}
        eq([O.accredited(guess, ME), O.known(guess, ME)["watts"]], [False, False], str(kind))
        e = learn(guess, lambda g: (g.pop(next(iter(kind))), g["gfx"].update({R: 1})), [("gfx", R)], sid="s2")
        eq(O.known(e, ME), {"watts": False, "gfx": {S: False, R: True}, "lowered": [False]}, str(kind))
        eq("origin" in learn(guess, lambda g: g.update(at=1), []), False)
        eq("origin" in O.kept({"watts": 17}, guess), False, "nor does it have any to go back to")


@test
def turned_into_an_estimate():
    """It takes the origins away: they don't stand again once it's no longer said to be one."""
    e = learn({}, lambda g: g.update(watts=17, lowered=[19]), [("watts",), ("lowered", 19)])
    guess = learn(e, lambda g: g.update(estimated=True), [("watts",)], sid="s2")
    eq(["origin" in guess, O.accredited({k: v for k, v in guess.items() if k != "estimated"}, ME)], [False, False])


@test
def what_was_kept_is_only_for_what_isnt_as_it_was():
    """One that's as it was goes on as it was, known or not, though the same had been kept with an origin."""
    kept = O.kept({"watts": 17, "gfx": {S: 2}, "lowered": [19]}, learn({}, lambda g: g.update(watts=17, gfx={S: 2}, lowered=[19]), [("watts",), ("gfx", S), ("lowered", 19)]))
    here = {"watts": 17, "gfx": {S: 2}, "lowered": [19]}
    eq("origin" in O.decided(here, here, [], ME, "s2", [kept]), False)
    eq(O.accredited(O.decided({"watts": 15, "gfx": {S: 1}, "lowered": [21]}, here, [], ME, "s2", [kept]), ME), True, "and put back, it has it")


@test
def no_mark_or_no_name():
    """The value is learned all the same, and nobody will know: not even later, with the mark back."""
    for w, sid in ((O.who("1", WAY, "generic", None), "s1"), (O.who("1", WAY, "generic", "not a mark"), "s1"), (NEW, None), (NEW, ""), (NEW, 5), (O.who("1", WAY, None, MARK), "s1"),
                   (O.who("1", WAY, "", MARK), "s1"), (O.who(None, WAY, "generic", MARK), "s1"), (O.who("", WAY, "generic", MARK), "s1"), (O.who("1", None, "generic", MARK), "s1"), (None, "s1"), ({}, "s1")):
        e = learn({}, lambda g: g.update(watts=15, lowered=[17]), [("watts",), ("lowered", 17)], w, sid)
        eq(["origin" in e, e["watts"], O.accredited(e, NEW), O.accredited(e, w)], [False, 15, False, False], str((w, sid)))
    eq([O.accredited({}, w) for w in (None, {}, NEW)], [True] * 3, "with nothing learned there's nothing to know")


# ---------------------------------------------------------------- whose it is

@test
def only_for_that_game_way_and_console():
    for w in (ME, NEW):
        e = learn({}, lambda g: g.update(watts=17, gfx={S: 2}, raised=[S], checked=True), [("watts",), ("gfx", S), ("raised", S), ("checked",)], w)
        eq(O.accredited(e, w), True)
        for name, other in (("game", "2"), ("game", "1\nprogram"), ("way", WAY.replace("60", "45")), ("way", WAY.replace("bat", "ac")), ("device", "steam_deck_lcd")):
            eq(O.known(e, {**w, name: other}), {"watts": False, "checked": False, "gfx": {S: False}, "raised": [False]}, f"{name} {other}")
    eq(O.accredited(learn({}, lambda g: g.update(watts=17), [("watts",)], NEW), {**NEW, "mark": THEIRS}), False, "another installation")
    eq(O.accredited(learn({}, lambda g: g.update(watts=17), [("watts",)], ME), {**ME, "mark": MARK}), True, "a known console has no need of a mark, whatever it's given")


@test
def two_installations_with_one_file():
    """Each one knows its own values and not the other's; going back and forth, none is lost nor passes for the other's."""
    his = {**NEW, "mark": THEIRS}
    e = learn({}, lambda g: g.update(watts=17, gfx={S: 2}), [("watts",), ("gfx", S)], NEW)
    e = learn(e, lambda g: g["gfx"].update({R: 1}), [("gfx", R)], his, "s2")
    eq([O.known(e, NEW), O.known(e, his)], [{"watts": True, "gfx": {S: True, R: False}}, {"watts": False, "gfx": {S: False, R: True}}])
    e = learn(e, lambda g: g.update(watts=15), [("watts",)], his, "s3")
    eq([O.known(e, NEW)["watts"], O.known(e, his)["watts"], O.known(e, NEW)["gfx"][S]], [False, True, True])
    # the mark can't be read for a while: nothing's known, and nothing's thrown away
    lost = {**NEW, "mark": None}
    e2 = learn(e, lambda g: g.update(at=3, floor=9), [("floor",)], lost, "s4")
    eq([O.accredited(e2, lost), e2["origin"], O.known(e2, NEW)["gfx"], O.known(e2, NEW)["floor"]], [False, e["origin"], {S: True, R: False}, False])


@test
def a_shortcut_that_changes_hands_and_back():
    one, two = O.who("3000000001\n/games/a.exe", WAY, "generic", MARK), O.who("3000000001\n/games/b.exe", WAY, "generic", MARK)
    e = learn({}, lambda g: g.update(watts=17), [("watts",)], one)
    boxed = saved(e)
    eq([O.accredited(e, one), O.accredited(e, two)], [True, False], "one id, and two games")
    eq(O.accredited(boxed, one), True)


# ---------------------------------------------------------------- an older version in between

@test
def an_older_version_writes_in_between():
    """It leaves "origin" as it was and writes over the values: what isn't the one that was signed isn't known."""
    e = learn({}, lambda g: g.update(watts=17, lowered=[21, 19], gfx={S: 2, R: 2}, floor=11), [("watts",), ("lowered", 21), ("lowered", 19), ("gfx", S), ("gfx", R), ("floor",)])
    for change, want in ((lambda g: g.update(watts=15), {"watts": False}), (lambda g: g["gfx"].update({S: 1}), {"gfx": {S: False, R: True}}), (lambda g: g["gfx"].update({T: 1}), {"gfx": {S: True, R: True, T: False}}),
                         (lambda g: g["lowered"].append(17), {"lowered": [False] * 3}), (lambda g: g["lowered"].pop(), {"lowered": [False]}), (lambda g: g.update(lowered=[19, 21]), {"lowered": [False, False]}),
                         (lambda g: g.update(lowered="x"), {"lowered": False}), (lambda g: g.update(gfx=["x"]), {"gfx": False}), (lambda g: g.pop("floor"), {})):
        now = saved(e)
        change(now)
        eq(O.known(now, ME), {**{k: v for k, v in O.known(e, ME).items() if k in now}, **want}, str(want))
        # and the newer one again: it only knows what it decides
        after = learn(now, lambda g: g.update(checked=True), [("checked",)], sid="s9")
        eq({k: v for k, v in O.known(after, ME).items() if k != "checked"}, O.known(now, ME), str(want))
    eq(O.accredited({k: v for k, v in e.items() if k != "origin"}, ME), False, "or it takes it out")


@test
def one_values_isnt_anothers():
    """An origin moved to another place, key or value doesn't stand there: each says what it's of."""
    e = learn({}, lambda g: g.update(watts=17, floor=17, gfx={S: 2, R: 2}, raised=[S], no_raise=[S]), [("watts",), ("gfx", S), ("raised", S)])
    o = e["origin"]
    forged = {**e, "origin": {**o, "floor": o["watts"], "gfx": {S: o["gfx"][S], R: o["gfx"][S]}, "no_raise": o["raised"]}}
    eq(O.known(forged, ME), {"watts": True, "floor": False, "gfx": {S: True, R: False}, "raised": [True], "no_raise": [False]})
    for bad in ("x", 3, [], {}, {"sid": "s1"}, {"sid": None, "of": o["watts"]["of"]}, {"sid": "s2", "of": o["watts"]["of"]}, {"sid": "s1", "of": ["x"]}):
        eq(O.known({**e, "origin": {**o, "watts": bad}}, ME)["watts"], False, str(bad))


# ---------------------------------------------------------------- values in a row

@test
def cut_and_taken_out():
    e = {}
    for n in range(12):
        e = learn(e, lambda g: g.update(lowered=[*g.get("lowered", []), 30 - n][-8:], raised=[*g.get("raised", []), f"k{n}"][-8:]), [("lowered", 30 - n), ("raised", f"k{n}")], sid=f"s{n}")
    eq([len(e["lowered"]), [o["sid"] for o in e["origin"]["lowered"]], O.accredited(e, ME)], [8, [f"s{n}" for n in range(4, 12)], True], "the last eight, each with its own")
    e = learn(e, lambda g: g.update(raised=[k for k in g["raised"] if k != "k7"]), [])
    eq([O.accredited(e, ME), [o["sid"] for o in e["origin"]["raised"]]], [True, [f"s{n}" for n in range(4, 12) if n != 7]], "one taken out of the middle")


@test
def two_that_are_the_same():
    """With one known and another that isn't, which one is left can't be told: it isn't known."""
    e = learn({"lowered": [21]}, lambda g: g["lowered"].append(21), [("lowered", 21)])
    eq(O.known(e, ME), {"lowered": [False, True]})
    for left in ([21], [21, 19]):
        cut = learn(e, lambda g: g.update(lowered=left), [("lowered", 19)] if 19 in left else [])
        eq(O.known(cut, ME)["lowered"], [False, True][:len(left)] if len(left) == 2 else [False])
    # both known: it doesn't matter which
    e = learn(learn({}, lambda g: g.update(lowered=[21]), [("lowered", 21)]), lambda g: g["lowered"].append(21), [("lowered", 21)], sid="s2")
    one = learn(e, lambda g: g.update(lowered=[21]), [])
    eq([O.accredited(one, ME), one["origin"]["lowered"][0]["sid"]], [True, "s2"], "and it's said to be the last one")
    # one learned here and one that's another's, or nonsense: the one that's left isn't said to be from here
    his = learn({}, lambda g: g.update(lowered=[21]), [("lowered", 21)], {**NEW, "mark": THEIRS})
    for first in (his, {"lowered": [21], "origin": {"lowered": [{"sid": "x", "of": "junk"}]}}):
        both = learn(first, lambda g: g["lowered"].append(21), [("lowered", 21)], NEW, "s2")
        eq([O.known(both, NEW), O.known(learn(both, lambda g: g["lowered"].pop(), [], NEW), NEW)], [{"lowered": [False, True]}, {"lowered": [False]}])
    # both another's, and none of the two taken out: they're still its own
    two = learn(his, lambda g: g["lowered"].append(21), [("lowered", 21)], {**NEW, "mark": THEIRS}, "s2")
    eq(O.known(learn(two, lambda g: g["lowered"].append(19), [("lowered", 19)], NEW, "s3"), {**NEW, "mark": THEIRS}), {"lowered": [True, True, False]})
    # one that goes out at the start and another that comes in at the end aren't the same, though they say the same
    row = learn({}, lambda g: g.update(lowered=[21, 19, 18]), [("lowered", x) for x in (21, 19, 18)])
    eq(O.known(learn(row, lambda g: g.update(lowered=[19, 18, 21]), []), ME), {"lowered": [False] * 3})
    # and nothing was added to a row that's as it was, whatever's said
    eq(O.known(learn({"lowered": [21]}, lambda g: None, [("lowered", 21)]), ME), {"lowered": [False]})
    # more of them than there were, and nobody says they were learned
    eq(O.known(learn(e, lambda g: g.update(lowered=[21, 21, 21]), []), ME), {"lowered": [False] * 3})


# ---------------------------------------------------------------- shapes, and what leaves

@test
def the_same_value_in_another_form():
    e = learn({}, lambda g: g.update(watts=17, lowered=[19.0], settled_as=("1", 60)), [("watts",), ("lowered", 19), ("settled_as",)])
    eq(O.known({**e, "watts": 17.0, "lowered": [19]}, ME), {"watts": True, "settled_as": True, "lowered": [True]}, "60 and 60.0, a tuple and a list")
    turned = json.loads(json.dumps(e, sort_keys=True))
    eq(O.accredited(turned, ME), True)
    eq(O.known({**e, "watts": "17"}, ME)["watts"], False)


@test
def damaged_things_break_nothing():
    rnd = random.Random(4)
    junk = [None, 0, "", "x", [], {}, [1], {"a": 1}, float("nan"), True, [None], {"origin": {}}]
    for _ in range(3000):
        e = {f: rnd.choice(junk) for f in rnd.sample((*O.VALUES, *O.REST), 6)}
        w = {k: rnd.choice([*junk, "generic", MARK]) for k in ("game", "way", "device", "mark")}
        out = O.decided(rnd.choice([e, None, 3]), e, [rnd.choice([("watts",), ("gfx", S), ("lowered", 3)])], rnd.choice([w, ME]), rnd.choice(junk), [rnd.choice(junk)])
        json.dumps([out, O.known(out, w), O.accredited(out, w), O.bare(out), O.kept(e, out)])
        eq(O.known(e, ME) and O.accredited(e, ME), False if O.known(e, ME) else {}, "nothing damaged is known")


@test
def nothing_goes_by_what_it_says():
    """The mark isn't in it, nor the game or the console; and what goes out has none of it."""
    w = O.who("Some Game", WAY, "generic", MARK)
    was = learn({}, lambda g: g.update(watts=19), [("watts",)], w)
    e = learn(was, lambda g: g.update(watts=17, unspent={"was": O.kept({"watts": 19}, was)}, check=O.kept({"gfx": {}}, was) | {"key": S, "origin": was["origin"]}), [("watts",)], w)
    text = json.dumps(e["origin"])
    for x in (MARK, "Some Game", "generic", WAY, "17"):
        assert x not in text, x
    eq(["origin" in json.dumps(O.bare(e)), O.bare(e)["unspent"], "origin" in json.dumps(e)], [False, {"was": {"watts": 19}}, True])
    one, two = (learn({}, lambda g: g.update(watts=17), [("watts",)], w, s)["origin"]["watts"]["of"] for s in ("s1", "s2"))
    assert one != two, "nor is it the same twice"


@test
def whatever_happens_it_never_knows_more_than_it_should():
    """Made-up lives with everything at once: learning, other consoles, older versions, estimates, putting back, cutting, a mark that's lost. Next to it, who really learned each value."""
    rnd, sure, held = random.Random(7), 0, 0
    marks = {"me": NEW, "his": {**NEW, "mark": THEIRS}, "lost": {**NEW, "mark": None}}
    for life in range(400):
        e, truth, n, keep = {}, {}, 0, None  # truth: who learned the value there is now: {(field, key): who}, {field: [who, one for each]}
        for _ in range(rnd.randrange(3, 25)):
            n += 1
            does, by, now, learned, back = rnd.choice(["learn"] * 5 + ["foreign", "cut", "keep", "back", "guess"]), rnd.choice(["me"] * 4 + ["his", "lost"]), copy.deepcopy(e), [], []
            if does in ("learn", "foreign"):
                f, v, who_ = rnd.choice(["watts", "floor", "gfx", "lowered", "raised"]), rnd.randrange(3), by if does == "learn" else "nobody"
                if f in O.ROW:
                    now[f], learned = [*now.get(f, []), v][-3:], [(f, v)]
                    if now[f] != e.get(f):  # (the same, one by one, can't be told from nothing having happened)
                        truth[f] = [*truth.get(f, []), who_][-3:]
                else:
                    k = rnd.choice([S, R]) if f == "gfx" else None
                    there = (e.get(f) or {}).get(k) if k else e.get(f)
                    if k:
                        now.setdefault(f, {})[k] = v
                    else:
                        now[f] = v = v + 7
                    learned = [(f, k) if k else (f,)]
                    if does == "learn" or there != v:  # (written again as it was, it's still the one it was)
                        truth[(f, k)] = who_
                if does == "foreign":  # an older version: nobody says it was learned
                    learned = []
            elif does == "cut":
                for f in ("lowered", "raised"):
                    if now.get(f):
                        at = rnd.randrange(len(now[f]))
                        now[f].pop(at)
                        truth[f] = [x for i, x in enumerate(truth[f]) if i != at]
            elif does == "keep":
                keep = (saved(O.kept({k: e[k] for k in ("watts", "gfx", "lowered") if k in e}, e)), copy.deepcopy(truth))
            elif does == "back" and keep:
                for f in ("watts", "gfx", "lowered"):
                    now.pop(f, None)
                    if f in keep[0]:
                        now[f] = copy.deepcopy(keep[0][f])
                # what's put back is what it was then, also when it says the same as now
                truth = {**{p: x for p, x in truth.items() if p in (("floor", None), "raised")}, **{p: x for p, x in copy.deepcopy(keep[1]).items() if p not in (("floor", None), "raised")}}
                back = [keep[0]]
            elif does == "guess" and e:
                now, e = e, {**e, "inherited": "context"}
                truth, keep = {p: ["nobody"] * len(x) if isinstance(x, list) else "nobody" for p, x in truth.items()}, None
            e = saved(O.decided(e, now, learned, marks[by], f"s{n}", back))
            for name in ("me", "his"):
                for f, v in O.known(e, marks[name]).items():
                    for p, ok, t in ([(f, v, truth[(f, None)])] if f in O.ONE else [(x, y, truth[(f, x)]) for x, y in v.items()] if f in O.EACH else [(f, y, x) for x, y in zip(truth[f], v, strict=True)]):
                        held += 1
                        sure += ok
                        assert not ok or t == name, (life, n, does, f, p, t, name, e, truth)
    assert sure > 2000 and held > 3 * sure / 2, (sure, held)


@test
def with_only_this_one_nothing_is_lost():
    """Made-up lives of one installation that always has its mark, with steps like main.py's: down, back, up, undone, forgotten. All of it is known at each moment."""
    rnd, undone = random.Random(11), 0
    for life in range(300):
        e, was = {}, None
        for n in range(rnd.randrange(2, 20)):
            does, now, learned, back = rnd.choice(["down", "up", "failed", "undo", "update"]), copy.deepcopy(e), [], []
            w, k = e.get("watts", 25), rnd.choice([S, R])
            if does in ("down", "up"):
                was = saved(O.kept({x: v for x, v in e.items() if x != "origin"}, e))
            if does == "down":
                now.update(watts=w - 1, lowered=[*e.get("lowered", []), w][-8:], spent="watts")
                learned = [("watts",), ("lowered", w), ("spent",)]
            elif does == "up":
                now.setdefault("gfx", {}).update({k: n % 3, T: n % 3})
                now.update(raised=[*e.get("raised", []), k][-8:], spent="gfx")
                learned = [("gfx", k), ("gfx", T), ("raised", k), ("spent",)]
            elif does == "failed" and e.get("lowered"):
                now.update(watts=now["lowered"].pop(), floor=w + 1)
                learned = [("watts",), ("floor",)]
            elif does == "undo" and was is not None:
                now, back, was, undone = {x: v for x, v in was.items() if x != "origin"}, [was], None, undone + 1
            elif does == "update":
                now.pop("floor", None)
            e = learn(e, lambda g: (g.clear(), g.update(copy.deepcopy(now))), learned, NEW, f"s{n}", back)
            assert O.accredited(e, NEW), (life, n, does, O.known(e, NEW), e)
    assert undone > 200, undone


@test
def every_word_of_an_entry_is_one_or_the_other():
    """What main.py keeps in an entry of tune.json: a new one has to be told here whether it's learned."""
    t = (ROOT / "main.py").read_text()
    parts = [("async def _learn_from", "    @staticmethod\n    def _perf"), ("def _check_session", "def _below("), ("def _update_tune", "def _check_session"), ("def _tune_inherit", "def _estimated")]
    said = {k for a, b in parts for k in re.findall(r'\bgt(?:\[|\.(?:get|pop|setdefault)\()"(\w+)"', t[t.index(a):t.index(b)])}
    eq([sorted(said - {*O.VALUES, *O.REST}), len({*O.VALUES} & {*O.REST})], [[], 0])
    assert {"watts", "gfx", "lowered", "check", "unspent"} <= said


@test
def nobody_calls_it_and_it_touches_nothing():
    src = (ROOT / "py_modules/advisor/origin.py").read_text()
    brings = lambda s: {a.name for n in ast.walk(ast.parse(s)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}  # noqa: E731
    eq(brings(src), {"collections", "copy", "identity"})
    calls = {n.func.id if isinstance(n.func, ast.Name) else n.func.attr for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute))}
    assert not calls & {"open", "read_text", "write_text", "write_bytes", "exec", "eval", "time", "token_hex"}, calls
    eq({p.name for p in (ROOT / "main.py", *(ROOT / "py_modules").rglob("*.py")) if {"origin", "support"} & brings(p.read_text())}, {"support.py", "transition.py"}, "but for two that nobody calls either (test_support.py, test_transition.py)")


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
