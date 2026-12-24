"""An experiment's life (advisor/experiment.py, plan block 06), simulated on made-up games, with made-up sessions and a made-up clock.
Pure. Usage: python3 tests/test_experiment.py"""
import copy
import itertools
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
sys.path.insert(0, str(ROOT / "tests"))
from advisor import evidence, experiment as X, gains as G, identity as I  # noqa: E402
from test_one_session import kept  # noqa: E402
from test_gains import FOUR, R, S, T, TOP, play  # noqa: E402

TESTS, DAY = [], 24 * 3600
COSTS = {S: 0.0, R: 5.0}
ROWS = [{"key": R, "category": "reflections", "scale": FOUR, "also": ["Reflections2"]}, {"key": S, "category": "shadows", "scale": FOUR}]
LOW = {**TOP, R: "2", "Reflections2": "2"}


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def saved(x):
    return json.loads(json.dumps(x))


N = iter(range(10**6))


def whole(values, **more):
    """The whole print of what the file says: the made-up game's settings, and one the priority doesn't write."""
    vals = {**values, "Sky/CloudQuality": "2", **more}
    return I.graphics([{"file": "a.ini", "key": k, "name": k, "value": v, "mine": k in values} for k, v in vals.items()], [R, S], {R: ["Reflections2"]})


FILES = {k: "a.ini" for k in (*TOP, "Reflections2")}


def ses(values, n=1, costs=COSTS, id_=True, other=None, **k):
    out = play(values, n, costs, i0=next(N) % 6, **k)
    for r in out:
        i = next(N)
        r["ctx0"] = r["ctx1"] = {**r["ctx0"], "whole": whole(values, **(other or {}))}
        r["at"] = f"2026-{1 + i // 40000 % 12:02d}-{1 + i // 1440 % 28:02d} {i // 60 % 24:02d}:{i % 60:02d}"
        if id_:
            r["id"] = I.opened(I.launch_of("boot", 1000 + i))
    return out


def start(rows=ROWS[:1], values=TOP, history=2, costs=COSTS, **k):
    ctx = G.context(ses(values, costs=costs, **k)[0])
    e = G.propose(rows, values, {}, ctx)
    return X.offer("e1", e, values, [G.fingerprint(values), G.fingerprint(e["values"])], whole(values), FILES, ctx, ses(values, history, costs, **k) if history else [])


def through(x, recs, t, step=3600, **k):
    for r in recs:
        t += step
        x = X.session(x, r, t, **k)
    return x, t


@test
def an_offer_never_holds_learning():
    x = start()
    eq([x["state"], X.holds_learning(x), X.outcome(x)], ["offered", False, {"holds_learning": False, "writes": [], "conclusion": None, "hint": None, "offers": []}])
    later = X.session(X.tick(x, 400 * DAY), ses(TOP)[0], 400 * DAY)
    eq(later, x, "however long it's there, and whatever is played")
    eq([X.withdraw(x), X.holds_learning(None)], [None, False])
    y = X.accept(x, 0)
    eq([X.holds_learning(y), X.withdraw(y) == y, X.accept(y, 5) == y], [True, True, True])


@test
def without_a_place_it_ends_as_a_hint():
    x = X.accept(start(), 0)
    eq([x["place"], len(x["sides"][0]), X.may_apply(x, 5)], [None, 2, True], "the reference from before counts")
    x = X.applied(x, 10)
    x, t = through(x, ses(LOW, 2), 10)
    eq([x["state"], X.holds_learning(x)], ["applied", True], "a weak conclusion ends nothing by itself, though the two agree")
    third = X.session(X.accept(start(), 0), ses(TOP)[0], 5)
    x, t = through(X.applied(third, 10), ses(LOW, 3), 10)
    eq([x["state"], x["end"]["why"], x["end"]["result"]], ["ended", "three_each", None])
    eq([x["end"]["hint"]["state"], x["end"]["hint"]["confidence"]], ["better", "weak"])
    o = X.outcome(x, LOW)
    eq([o["holds_learning"], o["writes"], o["conclusion"], o["offers"], o["at_goal"]], [False, [], None, [{"do": "back", "values": {R: "3", "Reflections2": "3"}}, {"do": "mine", "values": {R: "2", "Reflections2": "2"}}], False],
       "only offered, and it says that it learns nothing meanwhile")
    eq(X.remember({"was": {}}, x), {"was": {}}, "and nothing is known from it")
    eq(G.propose(ROWS, TOP, X.remember({}, x), x["context"])["hypothesis"], "cost", "nor does it come first for it, nor is it taken for seen")


@test
def strong_only_with_the_place_confirmed_in_every_session_of_both_sides():
    def run(ref, cand, place="the harbour"):
        x, t = X.accept(start(), 0, place), 0
        for h in ref:
            t += 60
            x = X.session(x, ses(TOP)[0], t, here=h)
        x = X.applied(x, t)
        for h in cand:
            t += 60
            x = X.session(x, ses(LOW)[0], t, here=h)
        return x
    x = run([True, True], [True, True])
    eq([x["state"], x["end"]["why"], x["end"]["result"]["state"], x["end"]["result"]["confidence"], x["end"]["hint"]], ["ended", "concluded", "better", "strong", None])
    eq(X.outcome(x, LOW)["offers"], [{"do": "keep", "values": {R: "2", "Reflections2": "2"}}, {"do": "back", "values": {R: "3", "Reflections2": "3"}}], "to be accepted too, or not")
    notes = X.remember({}, x)
    eq(G.propose(ROWS, {**TOP, R: "2", "Reflections2": "2"}, notes, x["context"])["hypothesis"], "gave")
    # one session without it, on either side, whatever was said of the others
    for ref, cand in (([True, True, None], [True] * 3), ([True] * 3, [True, None, True]), ([True] * 3, [True, False, True]), ([None] * 3, [True] * 3), ([True] * 3, [None] * 3)):
        y = run(ref, cand)
        eq([y["state"], y["end"]["why"], y["end"]["result"], y["end"]["hint"]["confidence"]], ["ended", "three_each", None, "weak"], f"{ref} {cand}")
    y = run([True, True], [True, None])
    eq([y["state"], y["sides"][1][1].get("trial")], ["applied", None], "no answer is no yes")
    # "yes" with no place named is nothing; nor does a record's own scene count
    y = X.applied(X.accept(start(), 0), 1)
    y, _ = through(y, ses(LOW, 2, scene="lake"), 1, here=True)
    eq([y["state"], [r.get("trial") for r in y["sides"][1]]], ["applied", [None, None]])


@test
def the_place_isnt_given_to_what_was_played_before():
    x = X.accept(start(history=3), 0, "  the harbour ")
    eq([x["place"], len(x["sides"][0]), len(x["before"]), X.may_apply(x, 1)], ["the harbour", 0, 3, False], "both sides are played from then on")
    early = X.applied(x, 1)
    eq([early["state"], early["end"]["why"], [o["do"] for o in X.outcome(early, LOW)["offers"]]], ["ended", "no_reference", ["back", "mine"]], "nor is it applied before: if it was, it's over and it can go back")
    assert not any("harbour" in json.dumps(r) for r in x["before"])
    x = X.session(X.session(x, ses(TOP)[0], 2, here=True), ses(TOP)[0], 3, here=True)
    eq(X.may_apply(x, 4), True)
    x = X.session(X.applied(x, 4), ses(LOW)[0], 5, here=True)
    x = X.tick(x, 5 + 14 * DAY)
    eq([x["state"], x["end"]["why"], x["end"]["hint"]], ["ended", "idle", None], "one session of the change says nothing")
    eq([X.accept(start(), 0, p)["place"] for p in ("", "   ", None)], [None] * 3)


@test
def fourteen_days_with_no_progress():
    def fresh():
        return X.applied(X.accept(start(), 0), 0)
    eq([X.tick(fresh(), d * DAY)["state"] for d in (13.99, 14, 60)], ["applied", "ended", "ended"], "looked at every day or only once")
    x = X.session(fresh(), ses(LOW)[0], 10 * DAY)
    eq([x["gone"], X.tick(x, 23.9 * DAY)["state"], X.tick(x, 24 * DAY)["end"]["why"]], [0, "applied", "idle"], "from the last that counted")
    # what doesn't count isn't progress, and says why
    x = fresh()
    dud = {"short": {**ses(LOW)[0], "perf": {"state": "unknown", "reasons": ["few_readings"]}}, "other": ses({**LOW, S: "1"})[0], "parts": {**ses(LOW)[0], "id": {"sid": "z", "part": 2, "doubt": "resumed"}},
           "unseen": {**ses(LOW)[0], "id": {"sid": "y", "part": 1, "doubt": "unseen"}}, "auto": ses(LOW, auto=True)[0], "screen": ses(LOW, screen="external")[0], "ref": ses(TOP)[0]}
    for d, r in enumerate(dud.values(), 1):
        x = X.session(x, r, d * DAY)
    eq([w["why"] for w in x["thrown"]], ["no_verdict", "other_graphics", "identity_in_doubt", "identity_in_doubt", "context_unknown" if G.context(dud["auto"]) is None else "another_context", "another_context", "other_graphics"])
    eq([len(x["sides"][1]), x["gone"], X.tick(x, 14 * DAY)["state"]], [0, 7 * DAY, "ended"])
    # nor is one already counted
    r = ses(LOW)[0]
    x = X.session(X.session(fresh(), r, DAY), {**r, "ev": {"note": 1}}, 9 * DAY)
    eq([len(x["sides"][1]), x["thrown"][0]["why"], x["gone"]], [1, "already_counted", 8 * DAY])
    # playing on doesn't keep it open though the reference can't grow: with its three, it's over
    x = fresh()
    eq(len(x["sides"][0]), 2)
    for d in range(1, 40):
        x = X.session(x, ses(LOW)[0], d * DAY)
        if x["state"] == "ended":
            break
    eq([x["end"]["why"], d, len(x["sides"][1]), x["thrown"], x["end"]["hint"]["state"]], ["three_after", 3, 3, [], "better"])
    # and coming too late, it's over already
    x = X.session(fresh(), ses(LOW)[0], 15 * DAY)
    eq([x["state"], len(x["sides"][1])], ["ended", 0])


@test
def a_clock_that_goes_back_neither_gives_nor_takes():
    x = X.applied(X.accept(start(), 100 * DAY), 100 * DAY)
    x = X.tick(x, 106 * DAY)
    x = X.tick(x, 20 * DAY)
    eq([x["gone"], x["seen"]], [6 * DAY, 20 * DAY], "back 86 days: what went by is kept, and it's counted from here")
    eq([X.tick(x, 27.9 * DAY)["state"], X.tick(x, 28 * DAY)["state"]], ["applied", "ended"], "it isn't open for another 86")
    y = X.tick(X.accept(start(), 0), -5 * DAY)
    eq([y["gone"], y["state"]], [0, "accepted"])
    for i in range(40):  # back and forth: only what goes forward
        y = X.tick(y, (i % 2) * DAY / 2)
    eq(y["state"], "ended")


@test
def another_context_pauses_and_the_player_isnt_told_what_to_do():
    x = X.applied(X.accept(start(), 0), 0)
    was = json.dumps(x["reference"])
    for k, v, name in (("limit", 12, "power_limit"), ("screen", "external", "screen"), ("size", [1280, 720], "size"), ("target", 40, "target")):
        y = X.seen_context(x, G.context(ses(LOW, **{k: v})[0]), DAY)
        eq([y["state"], y["paused"], X.outcome(y, LOW)["writes"], X.outcome(y, LOW)["offers"], json.dumps(y["reference"])], ["applied", [name], [], [], was], k)
        eq(X.seen_context(y, x["context"], 2 * DAY)["paused"], None, "back to how it was, it goes on")
        eq([X.tick(y, 13 * DAY)["state"], X.tick(y, 14 * DAY)["state"]], ["applied", "ended"], "paused or not, the days go by")
    y = X.seen_context(X.session(x, ses(LOW)[0], 1), G.context(ses(LOW, limit=12)[0]), 2)
    eq(len(y["sides"][1]), 1, "what was measured is kept")
    eq(X.session(y, ses(LOW)[0], 3)["paused"], None, "one that counts says it's back")
    eq(X.seen_context(x, None, 1)["paused"], ["unknown"])
    y = X.seen_context(X.accept(start(history=2), 0), G.context(ses(LOW, limit=12)[0]), 1)
    eq([X.may_apply(y, 2), X.applied(y, 2)["state"], X.applied(y, 2)["paused"]], [False, "applied", ["power_limit"]], "not to be applied while it's paused; if it paused meanwhile, it's in the file")
    eq(X.outcome(X.stop(X.applied(y, 2)), LOW)["offers"][0]["do"], "back")
    y = X.seen_context(x, G.context(ses(LOW, build="2")[0]), 1)
    eq([y["state"], y["end"]["why"], y["end"]["hint"], y["end"]["result"]], ["ended", "another_version", None, None])


@test
def going_back_is_offered_and_keeps_what_was_edited_since():
    x = X.tick(through(X.applied(X.accept(start(), 0), 0), ses(LOW, 2), 0)[0], 20 * DAY)
    eq([x["end"]["why"], x["end"]["hint"]["state"]], ["idle", "better"])
    eq(X.outcome(x, LOW)["offers"][0], {"do": "back", "values": {R: "3", "Reflections2": "3"}})
    for y, now in ((x, {**LOW, R: "0"}), (x, {**LOW, "Reflections2": "1"}), (X.edited(x, [R]), LOW), (X.edited(x, [R, "Reflections2"]), LOW), (x, {R: "2"})):
        o = X.outcome(y, now)
        eq([o["offers"], o["left"]], [[], [R, "Reflections2"]], "one of the pair is somebody else's: half of it isn't put back")
    eq(X.outcome(x, {T: "2"})["offers"], [], "none of them there")
    y = X.edited(X.applied(X.accept(start(), 0), 0), [R])
    eq([y["state"], y["end"]["why"], X.holds_learning(y), X.outcome(y, {**LOW, R: "1"})["offers"]], ["ended", "edited", False, []])
    eq([X.edited(start(), ["Reflections2"]), X.edited(start(), [T])["state"]], [None, "offered"], "one only offered is gone: it was made for other values")
    eq(X.edited(X.accept(start(), 0), [T])["state"], "accepted", "a setting that isn't its own")
    y = X.tick(X.accept(start(), 0), 15 * DAY)
    eq([y["end"]["applied"], X.outcome(y, TOP)["offers"]], [False, []], "never applied: nothing to go back from")


@test
def what_makes_it_worse_or_gives_nothing_offers_going_back():
    x = X.accept(start(rows=ROWS[1:]), 0, "lake")
    x, t = through(x, ses(TOP, 2), 0, here=True)
    x, t = through(X.applied(x, t), ses({**TOP, S: "2"}, 2), t, here=True)
    eq([x["end"]["result"]["state"], X.outcome(x, {**TOP, S: "2"})["offers"][0]], ["same", {"do": "back", "values": {S: "3"}}])
    eq(G.propose(ROWS[1:], TOP, X.remember({}, x), x["context"]), None, "known for sure: it isn't tried again")


@test
def a_raise_below_its_target_offers_going_back_whatever_it_gave():
    def life(base, costs):
        x = None
        hist = ses(LOW, 2, costs, base=base)
        ctx = G.context(hist[0])
        e = G.propose(ROWS[:1], LOW, {}, ctx, dir="up")
        x = X.accept(X.offer("e", e, LOW, [G.fingerprint(LOW), e["config"]], whole(LOW), FILES, ctx, hist), 0, "port")
        x, t = through(x, ses(LOW, 2, costs, base=base), 0, here=True)
        return through(X.applied(x, t), ses(TOP, 2, costs, base=base), t, here=True)[0]
    for base, costs, state in ((40, {R: -5.0}, "better"), (40, {}, "same")):
        x = X.read(saved(life(base, costs)))
        o = X.outcome(x, TOP)
        eq([o["conclusion"]["state"], o["conclusion"]["held"], o["writes"], o["offers"]], [state, [0, 0], [], [{"do": "back", "values": {R: "2", "Reflections2": "2"}}, {"do": "mine", "values": {R: "3", "Reflections2": "3"}}]], "or the player's own, if they want it")
        eq(X.outcome(X.edited(x, [R]), TOP)["offers"], [], "what the player did with it stays")
        eq(X.outcome(x, {**TOP, "Reflections2": "1"})["offers"], [])
        eq(G.propose(ROWS[:1], {**LOW, S: "1"}, X.remember({}, x), x["context"], dir="up")["hypothesis"], "cost", "nor is it a gain to look for")
    x = life(65, {R: -5.0})
    eq([x["end"]["result"]["state"], X.outcome(x, TOP)["offers"]], ["better", [{"do": "keep", "values": {R: "3", "Reflections2": "3"}}, {"do": "back", "values": {R: "2", "Reflections2": "2"}}]])


@test
def the_reference_is_the_last_that_counts_however_it_went():
    good, bad = ses(TOP, 2, base=70), ses(TOP, 2, base=40)
    ctx = G.context(good[0])
    e = G.propose(ROWS[:1], TOP, {}, ctx)
    x = X.offer("e", e, TOP, [G.fingerprint(TOP), e["config"]], whole(TOP), FILES, ctx, [*good, ses(LOW)[0], *bad, {**bad[1], "ev": 1}, {**ses(TOP)[0], "id": {"sid": "q", "part": 2, "doubt": "resumed"}}])
    eq([r["at"] for r in x["sides"][0]], [r["at"] for r in (good[1], *bad)])
    # an older record, with no identity but its date, is as good; twice, once
    old = ses(TOP, 2, id_=False)
    eq(len(X.offer("e", e, TOP, [G.fingerprint(TOP), e["config"]], whole(TOP), FILES, ctx, [*old, old[0]])["sides"][0]), 2)
    y = X.applied(X.accept(x, 0), 0)
    eq(X.session(y, ses(LOW)[0], 1, since=False)["thrown"][0]["why"], "opened_before", "played before the change was there")


def refused(d):
    """None if a note isn't taken. If its change was in the file, all that may be left of it is the way back, over and with nothing said."""
    y = X.read(d)
    if y is None:
        return None
    assert d["state"] == "applied" or d["state"] == "ended" and d["end"]["applied"] is True, "nothing to go back from"
    eq([y["state"], y["end"], y["sides"], y["reference"]], ["ended", {"why": "damaged", "applied": True, "result": None, "hint": None}, [[], []], {R: "3", "Reflections2": "3"}])
    eq([X.holds_learning(y), X.may_apply(y, 1), X.remember({}, y), X.read(saved(y)) == y, X.tick(y, 9) == y, X.session(y, ses(LOW)[0], 9) == y], [False, False, {}, True, True, True])
    offers = X.outcome(y, LOW)["offers"]
    assert not offers and y["edited"] or offers[0] == {"do": "back", "values": {R: "3", "Reflections2": "3"}}, offers
    return None


@test
def it_can_be_stopped_anywhere_and_gone_on_with():
    steps = [lambda x, t: X.accept(x, t, "lake"), *[lambda x, t: X.session(x, ses(TOP)[0], t, here=True)] * 2, lambda x, t: X.applied(x, t),
             lambda x, t: X.seen_context(x, G.context(ses(LOW, limit=12)[0]), t), *[lambda x, t: X.session(x, ses(LOW)[0], t, here=True)] * 2]
    x, before = start(), None
    for t, f in enumerate(steps):
        before = json.dumps(x)
        y = f(x, t)
        eq(json.dumps(x), before, "what it was given isn't changed")
        x = X.read(json.loads(json.dumps(y)))
        assert x is not None and x == json.loads(json.dumps(y)), t
    eq([x["state"], x["end"]["result"]["state"]], ["ended", "better"])
    for bad in (None, {}, [], {**x, "v": 2}, {**x, "state": "?"}, {**x, "sides": [[]]}, {**x, "gone": "1"}, {**x, "end": None}, {**start(), "end": {"why": "x"}}, {**x, "exp": {}}, {**x, "reference": {}}):
        eq(refused(bad), None, str(bad)[:60])


@test
def keeping_is_of_the_whole_pair():
    x, t = through(X.accept(start(), 0, "lake"), ses(TOP, 2), 0, here=True)
    x, t = through(X.applied(x, t), ses(LOW, 2), t, here=True)
    eq([X.outcome(x, LOW)["offers"][0]["do"], X.outcome(X.edited(x, [R]), LOW)["offers"], X.outcome(x, {**LOW, R: "1"})["offers"]], ["keep", [], []])
    eq(X.outcome(x, {**LOW, "Reflections2": "3"})["left"], [R, "Reflections2"], "nor going back over half of it")


@test
def the_player_can_stop_it():
    x = through(X.applied(X.accept(start(), 0), 0), ses(LOW, 2), 0)[0]
    y = X.stop(x)
    eq([y["state"], y["end"]["why"], X.holds_learning(y), y["end"]["hint"]["state"]], ["ended", "stopped", False, "better"])
    eq([o["do"] for o in X.outcome(y, LOW)["offers"]], ["back", "mine"])
    eq([X.stop(y) == y, X.stop(start())["state"], X.stop(X.accept(start(), 0))["end"]["applied"]], [True, "offered", False])


@test
def its_time_is_looked_at_before_applying():
    x = X.accept(start(), 0)
    eq([X.may_apply(x, 13 * DAY), X.may_apply(x, 20 * DAY)], [True, False])
    y = X.applied(x, 20 * DAY)
    eq([y["state"], y["end"]["why"], X.holds_learning(y), X.outcome(y, LOW)["offers"][0]["do"]], ["ended", "idle", False, "back"], "it's in the file: there's something to go back from")
    eq(X.applied(y, 21 * DAY), y)
    for end in (X.stop, lambda z: X.tick(z, 20 * DAY), lambda z: X.seen_context(z, G.context(ses(TOP, build="2")[0]), 1)):
        z = end(x)
        eq([z["end"]["applied"], X.outcome(z, LOW)["offers"]], [False, []])
        eq([o["do"] for o in X.outcome(X.applied(z, 20 * DAY), LOW)["offers"]], ["back", "mine"], "it ended while it was being written")
    eq(X.applied(start(), 1)["state"], "offered")


@test
def one_that_turns_out_to_be_in_doubt_stops_counting():
    first, x = ses(LOW)[0], X.applied(X.accept(start(), 0), 0)
    x = X.session(x, first, 1)
    part = {**ses(LOW)[0], "id": I.opened(first["id"]["launch"], first["id"])}
    y = X.session(x, part, 2)
    eq([len(x["sides"][1]), len(y["sides"][1]), [w["why"] for w in y["thrown"]]], [1, 0, ["in_doubt_since", "already_counted"]] if y["thrown"][-1]["why"] == "already_counted" else [1, 0, ["in_doubt_since", "identity_in_doubt"]])
    y = X.session(y, first, 3)
    eq(len(y["sides"][1]), 0, "nor does it come back")
    eq(len(X.session(x, {**first, "fps": 99}, 2)["sides"][1]), 0, "one name, two stories: neither")
    eq(len(X.session(x, {**first, "ev": 1}, 2)["sides"][1]), 1, "saved twice, it still counts")
    old = x["sides"][0][0]
    y = X.session(x, {**ses(TOP)[0], "id": I.opened(old["id"]["launch"], old["id"])}, 2)
    eq([len(y["sides"][0]), y["end"]["why"], X.holds_learning(y), X.outcome(y, LOW)["offers"][0]["do"]], [1, "no_reference", False, "back"], "of the reference too, and it can't be played again: it's over")
    y = X.session(X.accept(start(), 0), {**ses(TOP)[0], "id": I.opened(None, None, True)}, 2)
    eq(y["state"], "accepted")


@test
def one_that_could_never_get_anywhere_isnt_offered():
    ctx = G.context(ses(TOP)[0])
    e = G.propose(ROWS[:1], TOP, {}, ctx)
    def of(w, files=FILES):
        return X.offer("e", e, TOP, [G.fingerprint(TOP), e["config"]], w, files, ctx, ses(TOP, 2))
    eq(of(whole(TOP))["state"], "offered")
    lost = whole({**TOP, T: None})
    eq([of(None), of(lost), of(whole(TOP), {R: "a.ini"}), of(whole(TOP), {}), of(whole({**TOP, R: "2", "Reflections2": "2"})), of(whole({k: v for k, v in TOP.items() if k != "Reflections2"}))], [None] * 6)


@test
def anything_else_that_moved_makes_it_another():
    x = X.applied(X.accept(start(), 0), 0)
    sky = ses(LOW, other={"Sky/CloudQuality": "0"})[0]
    eq(sky["ctx0"]["gfx"]["print"], ses(LOW)[0]["ctx0"]["gfx"]["print"], "today's print doesn't see it")
    half = ses(LOW)[0]
    half["ctx1"] = sky["ctx1"]
    none = ses(LOW)[0]
    none["ctx0"] = none["ctx1"] = {k: v for k, v in none["ctx0"].items() if k != "whole"}
    shut = ses(LOW)[0]
    shut["ctx1"] = {**shut["ctx1"], "whole": whole(LOW, **{"Sky/Odd": "1"})}
    eq(evidence.perf_block(shut), None, "something nobody knows saved on closing: today's verdict is the same as ever")
    for rec, why in ((shut, "graphics_unknown"), (sky, "other_graphics"), (half, "changed_while_played"), (none, "graphics_unknown"), (ses(LOW, other={"Sky/Odd": "1"})[0], "graphics_unknown")):
        y = X.session(x, rec, 1)
        eq([len(y["sides"][1]), y["thrown"][-1]["why"]], [0, why])
    y = X.session(X.accept(start(), 0), ses(TOP, other={"Sky/CloudQuality": "0"})[0], 1)
    eq([len(y["sides"][0]), y["thrown"][-1]["why"]], [2, "other_graphics"], "of the reference too")


@test
def a_controlled_trial_and_another_version():
    x = X.applied(X.accept(start(), 0), 0)
    y = X.session(x, {**ses(LOW)[0], "trial": {"id": "t", "n": 1, "scene": "lake"}}, 1)
    eq([len(y["sides"][1]), y["thrown"][-1]["why"]], [0, "controlled_trial"])
    y = X.session(x, ses(LOW, build="2")[0], 1)
    eq([y["state"], y["end"]["why"], y["end"]["hint"]], ["ended", "another_version", None])
    eq(X.session(x, ses(LOW, build="0")[0], 1, since=False)["state"], "applied", "one from before says nothing of now")


@test
def damaged_notes_never_hold_learning():
    x = json.loads(json.dumps(X.session(X.applied(X.accept(start(), 0), 0), ses(LOW)[0], 1)))
    assert X.read(x) == x
    nan, inf = float("nan"), float("inf")
    bad = [{"gone": v} for v in (nan, inf, 10 ** 400, -1e9, "1", None, True)] + [{"seen": v} for v in (None, "x", nan, 10 ** 400)] + [{"sides": v} for v in ([None, None], [[1], []], [[]], None)] \
        + [{"known": [[1]]}, {"known": [{}]}, {"known": [1]}, {"seal": "x"}, {"seal": None}, {"paused": []}, {"paused": ["what"]}, {"thrown": [{}]}, {"before": [2]}, {"thrown": None}, {"edited": [1]}, {"paused": "x"}, {"place": 3}, {"whole": 1}, {"moves": []}, {"context": [1]}, {"prints": "ab"}, {"exp": {}},
           {"exp": {**x["exp"], "keys": []}}, {"reference": {}}, {"end": {"why": "x"}}, {"state": "ended"}, {"state": []}]
    done = through(X.applied(through(X.accept(start(), 0, "lake"), ses(TOP, 2), 0, here=True)[0], 1), ses(LOW, 2), 1, here=True)[0]
    eq([done["end"]["why"], X.read(done)], ["concluded", done])
    for k in ("state", "confidence"):
        eq(refused({**done, "end": {**done["end"], "result": {n: v for n, v in done["end"]["result"].items() if n != k}}}), None, k)
    for k in ("dir", "to", "keys", "key", "config", "from", "reference"):
        for d in (done, x):
            eq(refused({**d, "exp": {n: v for n, v in d["exp"].items() if n != k}}), None, k)
    eq(refused({**x, "whole": {n: v for n, v in x["whole"].items() if n != "marks"}}), None)
    for b in bad:
        eq(refused({**x, **b}), None, str(b)[:80])
    for k in x:
        eq(refused({n: v for n, v in x.items() if n != k}), None, f"without {k}")


def saved(x):
    return json.loads(json.dumps(x))


def alias(rec, **id_):
    """The same record under other names, ended when it ended."""
    return {**copy.deepcopy(rec), "id": {**rec["id"], **id_}}


@test
def the_history_is_told_apart_before_choosing_its_last_ones():
    a, b, c, d = ses(TOP, 4)
    bad = {**a, "fps": 1}
    part = {**ses(TOP)[0], "id": I.opened(a["id"]["launch"], a["id"])}
    def of(rows):
        return start(rows)
    def start(rows):
        ctx = G.context(a)
        e = G.propose(ROWS[:1], TOP, {}, ctx)
        return X.offer("e", e, TOP, [G.fingerprint(TOP), e["config"]], whole(TOP), FILES, ctx, rows)
    for extra in (bad, part):
        for rows in itertools.permutations([a, b, extra]):
            x = of(rows)
            eq([[r["at"] for r in x["sides"][0]], X.may_apply(X.accept(x, 0), 1), X.read(saved(x)) == saved(x)], [[b["at"]], False, True], "one that says two things, or was seen in parts, is no reference")
    eq([r["at"] for r in of([a, b, c, d, {**d, "fps": 1}])["sides"][0]], [r["at"] for r in (a, b, c)], "thrown out before choosing: the ones before it have their place")
    eq([r["at"] for r in of([a, a, b, {**b, "ev": 1}, b])["sides"][0]], [a["at"], b["at"]], "the same twice doesn't take another's place")
    # a third that shares its launch with one and its name with the other: all three are one, and don't agree
    link = {**ses(TOP)[0], "id": {**a["id"], "launch": b["id"]["launch"]}}
    for rows in itertools.permutations([a, b, link, c]):
        eq([r["at"] for r in of(rows)["sides"][0]], [c["at"]])


@test
def one_that_comes_later_is_known_by_any_of_its_names():
    a, b, c = ses(TOP, 3)
    other = alias(a, sid="another", launch="l2")  # the same minute: it's a, under two more names
    ctx = G.context(a)
    e = G.propose(ROWS[:1], TOP, {}, ctx)
    def fresh():
        return X.accept(X.offer("e", e, TOP, [G.fingerprint(TOP), e["config"]], whole(TOP), FILES, ctx, [a, other, b]), 0)
    eq([len(fresh()["sides"][0]), len(I.sessions(fresh()["known"]))], [2, 2])
    late = {**ses(TOP)[0], "id": {"sid": "x9", "launch": "l2", "part": 2, "doubt": "resumed"}}
    y = X.session(fresh(), late, 1)
    eq([[r["at"] for r in y["sides"][0]], X.may_apply(y, 2), X.read(saved(y)) == saved(y)], [[b["at"]], False, True], "half of a, told only by its other name")
    y = X.session(y, {**ses(TOP)[0], "id": I.opened("l3", {"sid": "x9", "launch": "l3", "part": 0, "doubt": None})}, 3)
    y = X.session(y, {**ses(TOP)[0], "id": {"sid": "x9", "launch": "l9", "part": 1, "doubt": None}}, 4)
    eq([r["at"] for r in y["sides"][0]], [b["at"]], "nor does it come back by a name of a name")
    # one that says two that counted were the same
    y = X.session(fresh(), {**ses(TOP)[0], "id": {"sid": a["id"]["sid"], "launch": b["id"]["launch"], "part": 1, "doubt": None}}, 1)
    eq([len(y["sides"][0]), len(I.sessions(y["known"])), y["thrown"][0]["why"]], [0, 1, "in_doubt_since"])
    y = X.session(fresh(), alias(a, launch=b["id"]["launch"]), 1)
    eq(y["sides"][0], [], "though it says the same as one of them")
    # and one that didn't count doesn't by coming again as something else
    bad = ses(TOP, other={"Sky/CloudQuality": "0"})[0]
    y = X.session(X.session(fresh(), bad, 1), {**c, "id": bad["id"]}, 2)
    eq([len(y["sides"][0]), [w["why"] for w in y["thrown"]]], [2, ["other_graphics", "identity_conflict"]])
    y = X.session(X.session(fresh(), bad, 1), {k: v for k, v in bad.items() if k != "temp"}, 2)
    eq([len(y["sides"][0]), y["thrown"][-1]["why"]], [2, "already_seen"])
    # with the change applied, on either side
    z = X.session(X.applied(fresh(), 1), ses(LOW)[0], 2)
    got = z["sides"][1][0]
    eq(X.session(z, {**ses(LOW)[0], "id": I.opened(got["id"]["launch"], got["id"])}, 3)["sides"][1], [])
    eq(X.session(z, late, 3)["end"]["why"], "no_reference")


def reload(x):
    y = X.read(saved(x))
    assert y is not None
    return y


def on_a_deck(rec, fps):
    """Another console's session that ended in that minute."""
    rec = {**saved(rec), "fps": fps, "id": I.opened(I.launch_of("deck", fps))}
    for k in ("ctx0", "ctx1"):
        rec[k]["where"]["device"] = "steam_deck_lcd"
    return rec


@test
def a_copy_that_comes_late_is_told_as_if_it_had_been_there():
    """The two ways in, the history's and one by one, are one rule, with the plugin's own reduced copy."""
    x = start()
    a, b = x["sides"][0]
    old = kept({**a, "fps": a["fps"] + 0.5})  # filed before its FPS were worked out again: they share no sure name
    eq(I.proving([a, b, old]), [1])
    for back in (lambda y: y, reload):
        y = back(X.session(back(X.accept(x, 0)), old, 1))
        eq([y["sides"][0], X.may_apply(y, 2), [w["why"] for w in y["thrown"]]], [[b] if back is not reload else [saved(b)], False, ["in_doubt_since", "identity_conflict"]])
        y = back(X.session(back(y), a, 3))
        eq(len(y["sides"][0]), 1, "nor does it come back")
        # with the change applied: of the reference, there's nothing to compare with any more
        y = back(X.session(back(X.applied(X.accept(x, 0), 1)), old, 2))
        eq([y["state"], y["end"]["why"], y["end"]["applied"], [o["do"] for o in X.outcome(y, LOW)["offers"]]], ["ended", "no_reference", True, ["back", "mine"]])
        # and of the candidate
        c = ses(LOW)[0]
        y = back(X.session(back(X.applied(X.accept(x, 0), 1)), c, 2))
        eq(len(y["sides"][1]), 1)
        y = back(X.session(y, kept({**c, "fps": c["fps"] + 0.5}), 3))
        eq([y["state"], len(y["sides"][0]), len(y["sides"][1])], ["applied", 2, 0])
        # its own copy, as it is, takes nothing from it
        for rows in ([kept(a)], [kept(a), kept(b)], [kept(a), kept(a)]):
            y = X.accept(x, 0)
            for r in rows:
                y = back(X.session(y, r, 1))
            eq([len(y["sides"][0]), X.may_apply(y, 2)], [2, True])
    # the copy first, and its session afterwards
    c = ses(TOP)[0]
    for copy_, n in ((kept(c), 3), (kept({**c, "fps": c["fps"] + 0.5}), 2)):
        y = reload(X.session(X.accept(x, 0), copy_, 1))
        eq(len(X.session(y, c, 2)["sides"][0]), n)


@test
def a_number_written_in_two_ways_doesnt_lose_the_offer():
    a, b, c = ses(TOP, 3)
    for rows in itertools.permutations([{**a, "min": 20.0}, {**a, "ev": 1}, b]):
        x = start_with(rows)
        eq([len(x["sides"][0]), X.may_apply(X.accept(reload(x), 0), 1)], [2, True])
        y = reload(X.session(reload(X.session(X.accept(x, 0), {**b, "min": 20.0}, 1)), kept({**b, "min": 20.0}), 2))
        eq([len(y["sides"][0]), [w["why"] for w in y["thrown"]]], [2, ["already_counted"] * 2])
    # a damaged copy, that lost how it was played at its start, isn't another story
    for lost in ({k: v for k, v in a.items() if k != "ctx0"}, {**a, "ctx0": None}):
        eq(len(start_with([a, b, lost])["sides"][0]), 2)
        eq(len(X.session(X.accept(start_with([a, b]), 0), lost, 1)["sides"][0]), 2)


@test
def two_consoles_in_one_minute_arent_joined_by_coming_late():
    x = start()
    a, b = x["sides"][0]
    deck = on_a_deck(a, 33)
    for rows in itertools.permutations([kept(a), deck, kept(deck)]):
        y = X.accept(x, 0)
        for r in rows:
            y = reload(X.session(y, r, 1))
        want = [saved(r)["fps"] for r in (a, b)]
        got = [r["fps"] for r in y["sides"][0]]
        assert got == want or got == want[1:] and rows[0] == kept(deck), (got, [r["fps"] for r in rows])
    # after its own copy, or the other console's session, the other's copy is told apart
    for rows in ([kept(a), kept(deck)], [deck, kept(deck)], [deck, kept({**deck, "fps": 34})]):
        y = X.accept(x, 0)
        for r in rows:
            y = X.session(y, r, 1)
        eq([len(y["sides"][0]), X.may_apply(reload(y), 2)], [2, True])
    # with nothing else known it may be this one with other figures: the same as in the history
    eq([I.proving([a, b, kept(deck)]), len(X.session(X.accept(x, 0), kept(deck), 1)["sides"][0])], [[1], 1])


@test
def one_by_one_never_counts_what_the_history_wouldnt():
    rnd, same = random.Random(3), 0
    for _ in range(300):
        real = ses(TOP, 3)
        pool = [*real, *(kept(r) for r in real), kept({**real[0], "fps": 41.5}), {**real[1], "fps": 12}, on_a_deck(real[0], 33), kept(on_a_deck(real[0], 33)), {**ses(TOP)[0], "id": I.opened(real[2]["id"]["launch"], real[2]["id"])}, real[0]]
        rows = rnd.sample(pool, rnd.randint(2, 7))
        cut = rnd.randint(0, len(rows))
        x = start_with(rows[:cut])
        y = X.accept(x, 0)
        for r in rows[cut:]:
            y = reload(X.session(y, r, 1))
        one, all_ = ({r["at"] for r in z["sides"][0]} for z in (y, start_with(rows)))
        assert one <= all_, (one, all_, cut)
        eq(len(one), len(y["sides"][0]))
        same += one == all_
    assert same > 240, same  # (what a doubt took out doesn't come back, though something later would have cleared it)


def start_with(rows):
    ctx = G.context(ses(TOP)[0])
    e = G.propose(ROWS[:1], TOP, {}, ctx)
    return X.offer("e", e, TOP, [G.fingerprint(TOP), e["config"]], whole(TOP), FILES, ctx, rows)


@test
def what_is_left_after_a_doubt_may_be_enough_to_conclude():
    x = X.accept(start(), 0, "lake")
    for here in (True, True, None):
        x = X.session(x, ses(TOP)[0], 1, here=here)
    x = through(X.applied(x, 2), ses(LOW, 2), 2, here=True)[0]
    eq(x["state"], "applied", "one of them wasn't confirmed")
    odd = x["sides"][0][2]
    y = X.session(x, {**ses(LOW)[0], "id": I.opened(odd["id"]["launch"], odd["id"])}, 3)
    eq([y["state"], y["end"]["why"], y["end"]["result"]["confidence"], X.read(saved(y)) == saved(y)], ["ended", "concluded", "strong", True])


def placed(refs=(True, True), n=2, place="lake"):
    """Applied, with its reference played at a place."""
    x, t = X.accept(start(history=n), 0, place), 0
    for h in refs if place else ():
        t += 60
        x = X.session(x, ses(TOP)[0], t, here=h)
    return X.applied(x, t), t


def slower(rec, by):
    """The same session, some FPS under or over, all along it."""
    rec = copy.deepcopy(rec)
    rec["fps"] += by
    if (rec.get("perf") or {}).get("fps") is not None:
        rec["perf"]["fps"] += by
    return rec


@test
def two_before_and_three_after_is_the_end():
    for back in (lambda y: y, reload):
        # with no place, though all of them agree
        x = back(X.applied(X.accept(start(), 0), 0))
        for n, r in enumerate(ses(LOW, 3), 1):
            eq([x["state"], X.holds_learning(x)], ["applied", True], n)
            x = back(X.session(x, r, n * DAY))
        eq([x["state"], x["end"]["why"], x["end"]["result"], x["end"]["hint"]["state"], x["end"]["hint"]["confidence"], X.holds_learning(x), x["gone"]], ["ended", "three_after", None, "better", "weak", False, 0])
        eq([o["do"] for o in X.outcome(x, LOW)["offers"]], ["back", "mine"], "a hint is never kept")
        eq([X.remember({}, x), X.session(x, ses(LOW)[0], 9 * DAY) == x], [{}, True])
        # with one, and a session of either side that wasn't said to be there
        for refs, cand in (((True, None), (True, True, True)), ((True, True), (True, False, True)), ((True, True), (None, True, True))):
            x, t = placed(refs)
            for h in cand:
                eq(x["state"], "applied", (refs, cand))
                t += 60
                x = back(X.session(x, ses(LOW)[0], t, here=h))
            eq([x["end"]["why"], x["end"]["result"], x["end"]["hint"]["state"]], ["three_after", None, "better"], (refs, cand))
        # all there and agreeing, it doesn't wait for the third
        x, t = placed()
        x = through(x, ses(LOW, 2), t, here=True)[0]
        eq([x["end"]["why"], x["end"]["result"]["confidence"]], ["concluded", "strong"])


@test
def the_third_with_the_change_may_still_conclude():
    a, b, c = ses(LOW, 3)
    x, t = placed()
    x, t = through(x, [slower(a, -7), b], t, here=True)
    eq([x["state"], G.compare(*x["sides"])["why"]], ["applied", "they_disagree"])
    y = X.session(x, c, t + 1, here=True)
    eq([y["state"], y["end"]["why"], y["end"]["result"], y["end"]["hint"]["state"], y["end"]["hint"]["why"]], ["ended", "three_after", None, "unclear", "they_disagree"], "it can't ask for one more of the reference: nobody knows")
    eq([o["do"] for o in X.outcome(reload(y), LOW)["offers"]], ["back", "mine"])
    # nor with none from before to look at besides
    refs = ses(TOP, 2)
    x, t = through(X.accept(start(history=0), 0, "lake"), [slower(refs[0], 7), refs[1]], 0, here=True)
    y = through(X.applied(x, t), [a, b, c], t, here=True)[0]
    eq([G.compare(*y["sides"])["state"], y["before"], y["end"]["why"], y["end"]["result"], y["end"]["hint"] and y["end"]["hint"]["state"]], ["need_more", [], "three_after", None, "unclear"], "it's the reference that doesn't agree with itself")
    eq(X.read(saved(y)), saved(y))


@test
def the_fourteen_days_are_still_the_most_it_waits():
    x = through(X.applied(X.accept(start(), 0), 0), ses(LOW, 2), 0)[0]
    y = X.session(x, ses(LOW)[0], 15 * DAY)
    eq([y["end"]["why"], len(y["sides"][1])], ["idle", 2], "the third came late")
    eq(X.read(saved(y)), saved(y))
    # and one that doesn't count isn't the third
    y = X.session(x, ses(LOW, limit=12)[0], DAY)
    eq([y["state"], len(y["sides"][1])], ["applied", 2])


@test
def one_left_open_by_an_earlier_version_is_over():
    """It waited for the third of the reference: with 2 and 3 it was noted as applied."""
    x = through(X.applied(X.accept(start(), 0), 0), ses(LOW, 2), 0)[0]
    last = ses(LOW)[0]
    new = saved(X.session(x, last, 7200 + 60))
    old = {**new, "state": "applied", "end": None}
    eq(X.read(old), new, "as if its last session closed now")
    eq([X.holds_learning(X.read(old)), X.may_apply(old, 9999), [o["do"] for o in X.outcome(X.read(old), LOW)["offers"]]], [False, False, ["back", "mine"]])
    eq(old["state"], "applied", "what was given isn't touched")
    eq(X.read({**old, "paused": ["power_limit"]}), new, "paused or not")
    eq(X.edited(X.read(old), [R])["edited"], [R], "and the player's edits still win")
    # its other ends stay as they were noted
    for why, y in (("idle", {**new, "gone": X.IDLE_S}), ("stopped", new)):
        r, h = X._judge(y, why)
        y = saved({**y, "end": {"why": why, "applied": True, "result": r, "hint": h}})
        eq(X.read(y), y, why)
    # and with something wrong in it, it's as damaged as before: only the way back is left
    for k in ({"known": None}, {"sides": [old["sides"][0], [*old["sides"][1][:2], {}]]}, {"sides": [old["sides"][0], [old["sides"][1][0]] * 3]}, {"gone": X.IDLE_S}, {"edited": [R]}):
        y = X.read({**old, **k})
        eq([y["end"]["why"], y["end"]["hint"]], ["damaged", None], str(k)[:80])
    eq(X.read({**old, "seal": "x"}), None)
    # nor is an end that isn't so taken for one
    for k in ({"end": {**new["end"], "why": "three_each"}}, {"end": {**new["end"], "applied": False}}, {"sides": [new["sides"][0], new["sides"][1][:2]]}):
        eq(refused({**new, **k}), None, str(k)[:80])
    strong, t = placed()
    strong = saved(through(strong, ses(LOW, 2), t, here=True)[0])
    def forged(y):
        r, h = X._judge(y, "three_after")
        return saved({**y, "end": {"why": "three_after", "applied": True, "result": r, "hint": h}})
    more = saved(X._with_scene(ses(LOW)[0], "lake"))
    fuller = {**strong, "sides": [strong["sides"][0], [*strong["sides"][1], more]], "known": [*strong["known"], saved(I.brief(more))]}
    eq(refused(forged(strong)), None, "with two of the change")
    eq(refused(forged(fuller)), None, "or with a strong conclusion, that says why it ended")
    eq(refused(forged({**new, "sides": [new["sides"][0][:1], new["sides"][1]]})), None, "or with one of reference")


@test
def a_confirmed_gain_can_be_gone_back_from():
    up = {"do": "back", "values": {R: "3", "Reflections2": "3"}}
    x, t = placed()
    x = through(x, ses(LOW, 2), t, here=True)[0]
    for y in (x, reload(x)):
        o = X.outcome(y, LOW)
        eq([[q["do"] for q in o["offers"]], o["offers"][1], o["writes"], o["holds_learning"], o["at_goal"], o["conclusion"]["state"]], [["keep", "back"], up, [], False, False, "better"])
        # what the player did since is left alone, whole: neither is offered
        for z, now in ((X.edited(y, [R]), LOW), (X.edited(y, ["Reflections2"]), LOW), (y, {**LOW, R: "1"}), (y, {**LOW, "Reflections2": "3"}), (y, TOP), (y, {R: "2"})):
            eq([X.outcome(z, now)["offers"], X.outcome(z, now)["left"]], [[], [R, "Reflections2"]])
        eq([q["do"] for q in X.outcome(X.edited(y, [S]), {**LOW, S: "0"})["offers"]], ["keep", "back"], "another setting of theirs isn't this one's")
        eq([X.outcome(y)["offers"], X.outcome(y, {**LOW, R: 2})["offers"][1]], [[], up])
        eq(X.remember({}, y), X.remember({}, x), "and what's known of it is the same, whatever's chosen")
    o = X.outcome(x, LOW)
    o["offers"][1]["values"][R] = "zzz"
    eq(x["reference"][R], "3", "what's given is a copy")


def lives(n=60, steps=25, seed=7):
    """Made-up lives, one state after another."""
    rnd = random.Random(seed)
    for _ in range(n):
        x, t, been = start(history=rnd.randint(0, 4)), 0, []
        yield x, t
        x = X.accept(x, t, rnd.choice([None, "lake"]))
        for _ in range(steps):
            t += rnd.choice([60, 3600, DAY, 3 * DAY, -DAY])
            what = rnd.random()
            if what < 0.7:
                on = x["state"] == "applied"
                rec = rnd.choice(been) if been and rnd.random() < 0.2 else ses(LOW if on != (rnd.random() < 0.1) else TOP)[0]
                if been and rnd.random() < 0.1:
                    old = rnd.choice(been)
                    rec = {**rec, "id": I.opened(old["id"]["launch"], old["id"])}
                been.append(rec)
                x = X.session(x, rec, t, here=rnd.choice([True, True, True, None, False]), since=rnd.random() < 0.95)
            elif what < 0.85:
                x = X.applied(x, t) if X.may_apply(x, t) or rnd.random() < 0.05 else x
            elif what < 0.93:
                x = X.seen_context(x, G.context(ses(LOW, limit=rnd.choice([12, 15]))[0]), t)
            elif what < 0.95:
                x = X.edited(x, [R])
            elif what < 0.97:
                x = X.stop(x)
            else:
                x = X.tick(x, t)
            yield x, t


@test
def every_valid_state_goes_out_and_comes_back():
    seen = set()
    for x, t in lives():
        kept_ = saved(x)
        eq(X.read(kept_), kept_, f"{x['state']} {x['end'] and x['end']['why']}")
        eq([X.may_apply(kept_, t), X.outcome(kept_, LOW)], [X.may_apply(x, t), saved(X.outcome(x, LOW))])
        seen.add((x["state"], (x["end"] or {}).get("why")))
    assert seen >= {("offered", None), ("accepted", None), ("applied", None), *(("ended", w) for w in ("concluded", "three_each", "three_after", "idle", "stopped", "edited", "no_reference"))}, seen


def resealed(x, **k):
    """Damaged, and with its seal as if it weren't: what doesn't agree has to be seen all the same."""
    x = {**saved(x), **k}
    return {**x, "seal": X._seal(x)}


@test
def sessions_noted_are_judged_again_before_applying():
    x = X.accept(start(history=3), 0)
    eq([X.read(saved(x)) == saved(x), X.may_apply(x, 1)], [True, True])
    a, b, c = x["sides"][0]
    gone = {**a, "perf": {"state": "unknown", "reasons": ["few_readings"]}}
    moved = copy.deepcopy(a)
    moved["ctx0"]["whole"] = whole(LOW)
    elsewhere = ses(TOP, limit=12)[0]
    part = {**a, "id": {**a["id"], "part": 2}}
    for side in ([{}, {}], [a, {}], [a, a], [a, {**a, "fps": 1}], [a, {**a, "ev": 1}, b], [a, alias(b, launch=a["id"]["launch"])], [part, b], [{**a, "id": {}}, b], [gone, b], [moved, b], [elsewhere, b], [ses(LOW)[0], b],
                 [a, b, c, ses(TOP)[0]], [{**a, "trial": {"scene": "lake"}}, b], [{**a, "trial": {"id": "t"}}, b], [{**a, "power_user": True}, b]):
        for y in ({**x, "sides": [side, []]}, {**x, "sides": [side, []], "known": [I.brief(r) for r in side]}):
            eq([refused(saved(y)) is None, X.may_apply(y, 1)], [True, False], str([{k: r.get(k) for k in ("at", "fps", "id", "trial")} for r in side]))
    eq(refused({**saved(x), "sides": [[saved(a), saved(ses(TOP)[0])], []]}), None, "one that isn't among the known ones")
    known = x["known"]
    for bad in (known[:-1], [*known, {**known[0], "fps": 1}], [{**known[0], "fps": 1}, *known[1:]], [{**known[0], "ctx0": None}, *known[1:]], []):
        eq([refused({**saved(x), "known": bad}), X.may_apply({**x, "known": bad}, 1)], [None, False])
    for k, v in {"before": [a], "sides": [[a, b, c], [ses(LOW)[0]]], "place": " ", "gone": X.IDLE_S, "edited": [R], "seen": None}.items():
        eq([refused({**saved(x), k: v}), X.may_apply({**x, k: v}, 1)], [None, False], k)
    y = X.applied(x, 1)
    eq(refused({**saved(y), "sides": [[saved(a)], []]}), None, "applied with one of reference: it would have ended")
    placed = through(X.accept(start(), 0, "lake"), ses(TOP, 2), 0, here=True)[0]
    eq(refused({**saved(placed), "place": "harbour"}), None)
    eq(refused({**saved(placed), "before": saved(placed)["sides"][0]}), None)
    more = ses(TOP)[0]
    for y, rec, want in ((placed, more, True), (placed, {**more, "trial": {"scene": "lake"}}, False), (x, more, False)):
        y = saved({**y, "before": [rec], "known": [*y["known"], I.brief(rec)]})
        eq(X.read(y) == y, want, "what was played before has no place, and is only kept apart if there's one")


@test
def going_back_is_only_to_what_it_was():
    x = X.accept(start(), 0)
    def after(y):
        return X.stop(X.applied(y, 1))
    for full in (x, after(x)):
        ref, exp, moves = (saved(full)[k] for k in ("reference", "exp", "moves"))
        eq(X.read(saved(full)), saved(full))
        wrong = [{"reference": {**ref, R: "999"}}, {"reference": {k: "999" for k in ref}}, {"reference": {**ref, T: "1"}}, {"reference": {R: ref[R]}}, {"moves": moves[:1]}, {"moves": moves[::-1]}, {"moves": [moves[0], moves[0]]},
                 {"moves": [{**m, "from": "999"} for m in moves]}, {"moves": [{**m, "to": "1"} for m in moves]}, {"moves": [{**m, "file": "b.ini"} for m in moves]},
                 {"exp": {**exp, "from": "1"}}, {"exp": {**exp, "values": {**exp["values"], R: "0"}, "config": G.fingerprint({**exp["values"], R: "0"})}},
                 {"reference": {k: "999" for k in ref}, "exp": {**exp, "from": "999", "reference": G.fingerprint({**exp["values"], **{k: "999" for k in ref}})}},
                 {"exp": {**exp, "to": "1"}}, {"exp": {**exp, "from": "2"}}, {"exp": {**exp, "key": T}}, {"exp": {**exp, "keys": [R]}}, {"exp": {**exp, "keys": [R, R]}}, {"exp": {**exp, "dir": "side"}},
                 {"exp": {**exp, "values": {**exp["values"], R: "0"}}}, {"exp": {**exp, "values": {**exp["values"], T: "0"}}}, {"exp": {**exp, "config": "x"}}, {"exp": {**exp, "reference": "x"}},
                 {"prints": [full["prints"][0]] * 2}, {"prints": full["prints"][::-1]}, {"whole": whole(LOW)}, {"whole": None}, {"context": [*full["context"][:-1], "x"]},
                 {"reference": {k: "999" for k in ref}, "moves": [{**m, "from": "999"} for m in moves], "exp": {**exp, "from": "999"}}]
        for k in wrong:
            eq([refused({**saved(full), **k}), refused(resealed(full, **k))], [None, None], str(k))
        for k in ({"exp": {**exp, "dir": "up"}}, {"id": "other"}, {"prints": [full["prints"][0], "zzz"]}):
            eq(refused({**saved(full), **k}), None, f"nothing else in it says so, but its seal does: {k}")
    eq(X.outcome(X.read(saved(after(x))), LOW)["offers"][0]["values"], {R: "3", "Reflections2": "3"})


@test
def what_was_concluded_comes_out_of_its_sessions_again():
    x = through(X.accept(start(), 0, "lake"), ses(TOP, 2), 0, here=True)[0]
    x = saved(through(X.applied(x, 1), ses(LOW, 2), 1, here=True)[0])
    end = x["end"]
    eq([X.read(x) == x, end["why"], end["result"]["state"]], [True, "concluded", "better"])
    a, b = x["sides"]
    unsure = [{k: v for k, v in r.items() if k != "trial"} for r in b]
    for k in ({"sides": [a, []]}, {"sides": [a, b[:1]]}, {"sides": [[], []]}, {"sides": [b, a]}, {"sides": [a, unsure]}, {"place": None}, {"known": x["known"][:1]},
              {"end": {**end, "result": {**end["result"], "state": "same"}}}, {"end": {**end, "result": {**end["result"], "fps": {**end["result"]["fps"], "delta": 40}}}}, {"end": {**end, "result": None}},
              {"end": {**end, "result": {**end["result"], "confidence": "weak"}}}, {"end": {**end, "hint": end["result"]}}, {"end": {**end, "applied": False}}, {"end": {**end, "why": "three_each"}}, {"end": {**end, "why": "idle"}},
              {"end": {**end, "why": "no_reference"}}, {"end": {**end, "why": "edited"}}, {"end": {**end, "why": "stopped"}}, {"end": {**end, "why": "x"}}, {"end": None}, {"state": "applied"}, {"state": "applied", "end": None}):
        eq(refused({**x, **k}), None, str(k)[:200])
    weak = saved(X.stop(through(X.applied(X.accept(start(), 0), 0), ses(LOW, 2), 0)[0]))
    end = weak["end"]
    eq([X.read(weak) == weak, end["hint"]["state"]], [True, "better"])
    for k in ({**end, "result": {**end["hint"], "confidence": "strong"}, "hint": None}, {**end, "why": "concluded", "result": {**end["hint"], "confidence": "strong"}, "hint": None}, {**end, "hint": None},
              {**end, "hint": {**end["hint"], "confidence": "strong"}}, {**end, "why": "idle"}, {**end, "applied": False}):
        eq(refused({**weak, "end": k}), None, "a hint isn't made a conclusion")
    eq([X.remember({}, X.read(x)) != {}, X.remember({}, X.read(weak))], [True, {}])


@test
def the_way_back_isnt_lost_with_the_rest():
    back = [{"do": "back", "values": {R: "3", "Reflections2": "3"}}, {"do": "mine", "values": {R: "2", "Reflections2": "2"}}]
    open_ = saved(through(X.applied(X.accept(start(), 0), 0), ses(LOW, 2), 0)[0])
    hint = saved(X.stop(open_))
    placed = through(X.accept(start(), 0, "lake"), ses(TOP, 2), 0, here=True)[0]
    strong = saved(through(X.applied(placed, 1), ses(LOW, 2), 1, here=True)[0])
    # rules that another version of the plugin changed: of the noise, and of the whole print
    noise, marks = G.noise, I.V
    for x in (open_, hint, strong):
        eq(X.read(x), x)
        try:
            G.noise = lambda *a: 1.7
            G_said = X.read(x)
            G.noise, I.V = noise, marks + 1
            V_said = X.read(x)
        finally:
            G.noise, I.V = noise, marks
        eq([V_said["end"]["why"], X.holds_learning(V_said), X.outcome(V_said, LOW)["offers"]], ["damaged", False, back])
        eq([G_said["end"]["why"] if x is not open_ else "damaged", G_said["end"]["result"] if x is not open_ else None], ["damaged", None])
    # a session with something wrong, or anything else that isn't the change
    for x in (open_, hint, strong):
        for k in ({"sides": [[{}, {}], []]}, {"sides": None}, {"known": None}, {"gone": None}, {"seen": "x"}, {"place": 3}, {"thrown": 1}, {"before": [1]}, {"paused": "x"}):
            y = X.read({**x, **k})
            eq([y["end"]["why"], y["end"]["result"], X.outcome(y, LOW)["offers"], X.outcome(y, {**LOW, R: "0"})["offers"]], ["damaged", None, back, []], str(k))
        for k in ({"edited": None}, {"edited": ["zz"]}, {"edited": 3}, {"edited": [[1]]}):
            eq(X.outcome(X.read({**x, **k}), LOW)["offers"], [], "it can't be told what was edited: nothing is put back")
        for k in ({"reference": {R: "999", "Reflections2": "3"}}, {"seal": "x"}, {"exp": {}}, {"moves": None}, {"whole": None}, {"context": None}, {"v": 2}, {"id": 3}):
            eq(X.read({**x, **k}), None, f"what it was can't be told for sure: {k}")
    done = saved(X.edited(open_, [R]))
    for k in ({"edited": []}, {"edited": [], "known": None}, {"edited": [], "end": {**done["end"], "why": "x"}}, {"edited": [], "end": {**done["end"], "why": [1]}}):
        y = X.read({**done, **k})
        eq([y["end"]["why"], y["edited"], X.outcome(y, LOW)["offers"]], ["damaged", [R, "Reflections2"], []], "it ended by an edit, and nobody knows of which: none is touched")
    eq([X.may_apply(d, 1) for d in (None, {}, [], "x")], [False] * 4)
    left = X.read({**open_, "known": None})
    for k in ({"sides": [[{}], []]}, {"end": {**left["end"], "result": strong["end"]["result"]}}, {"known": [{"at": "x"}]}):
        eq(X.read({**left, **k}), left, "what's left says nothing else")
    # and nothing of the kind if the change was never applied
    for x in (start(), X.accept(start(), 0), X.stop(X.accept(start(), 0))):
        eq(X.read({**saved(x), "known": None}), None)


@test
def what_couldnt_be_read_back_isnt_offered():
    ctx = G.context(ses(TOP)[0])
    e = G.propose(ROWS[:1], TOP, {}, ctx)
    def of(prints=None, ref=TOP, exp=e):
        return X.offer("e", exp, ref, prints or [G.fingerprint(TOP), e["config"]], whole(TOP), FILES, ctx, ses(TOP, 2))
    assert of() is not None
    eq([of([e["config"]] * 2), of(ref={**TOP, R: "3.0", "Reflections2": "3.0"}), of(exp={**e, "from": "1"}), of(exp={**e, "config": "x"})], [None] * 4)


@test
def nothing_it_gives_is_a_write():
    x, t, all_ = start(), 0, []
    for f in (lambda x: x, lambda x: X.accept(x, 0), lambda x: X.applied(x, 1), lambda x: through(x, ses(LOW, 2), 1)[0], lambda x: X.tick(x, 99 * DAY)):
        x = f(x)
        all_.append(X.outcome(x, LOW))
    eq([o["writes"] for o in all_], [[]] * 5)
    eq([o["holds_learning"] for o in all_], [False, True, True, True, False])
    src = (ROOT / "py_modules" / "advisor" / "experiment.py").read_text()
    assert not any(w in src for w in ("open(", "write_text", "import os", "subprocess", "time.time")), "nor does it touch anything, the clock included"
    assert not any("experiment" in p.read_text().replace("experiment.py", "") and "import experiment" in p.read_text() for p in [ROOT / "main.py", *(ROOT / "py_modules" / "advisor").glob("*.py")]), "nobody calls it"


def at(rows, seal):
    """The same sessions on a console nobody knows, of the installation that has that mark (None: from before there was any)."""
    rows = saved(rows)
    for r in rows:
        r["id"] = {"sid": f"{seal and seal[0]}{r['at']}", "launch": None, "part": 1, "doubt": None}
        if seal:
            r["id"]["install"] = I.sealed(seal, r["id"]["sid"])
        for k in ("ctx0", "ctx1"):
            r[k]["where"]["device"] = "generic"
    return rows


@test
def another_installations_test_isnt_gone_on_with():
    """Its data brought here, or this one's mark is another since: nothing's concluded from it, and with its change in the file only going back is left."""
    mark, theirs = "a" * 32, "b" * 32
    good = at(ses(TOP, 3), mark)
    ctx = G.context(good[0])
    e = G.propose(ROWS[:1], TOP, {}, ctx)
    to = {**TOP, **{k: e["to"] for k in e["keys"]}}
    offered = X.offer("e", e, TOP, [G.fingerprint(TOP), e["config"]], whole(TOP), FILES, ctx, good, mark)
    accepted = X.accept(offered, 0)
    applied = X.applied(accepted, 1, mark)
    ended, t = applied, 1
    for r in at(ses(to, 3), mark):
        t += 1
        ended = X.session(ended, r, t, mark=mark)
    eq([ended["state"], bool(ended["end"]["result"] or ended["end"]["hint"])], ["ended", True])
    for x in (offered, accepted, applied, ended):
        eq(X.resume(saved(x), mark), x, "its own goes on as it was")
    done = {**ended, "end": {**ended["end"], "result": {"state": "same", "why": "noise", "confidence": "strong", "held": [0, 0]}, "hint": None}}
    eq([len(X.remember({}, done, m_)) for m_ in (mark, theirs, None)], [1, 0, 0], "nor does it teach anything there")
    bare = X.accept(X.offer("e", e, TOP, [G.fingerprint(TOP), e["config"]], whole(TOP), FILES, ctx, [], mark), 0)
    eq([X.resume(saved(bare), m_) for m_ in (mark, theirs, None)], [bare, None, None], "with no session yet either")
    for m_ in (theirs, None):
        eq([X.resume(x, m_) for x in (offered, accepted)], [None, None])
        for x in (applied, ended):
            y = X.resume(x, m_)
            eq([y["state"], y["end"], y["sides"], y["before"], y["known"]], ["ended", {"why": "damaged", "applied": True, "result": None, "hint": None}, [[], []], [], []])
            eq([o["do"] for o in X.outcome(y, to)["offers"]], ["back", "mine"], "going back isn't lost")
            eq([X.holds_learning(y), X.remember({}, y), X.resume(saved(y), m_)], [False, {}, y])
        eq(X.may_apply(accepted, 1, m_), False)
        eq(X.applied(accepted, 1, m_)["end"]["why"], "damaged", "it was written meanwhile: only the way back")
    eq(X.may_apply(accepted, 1, mark), True)
    new = at(ses(to, 1), theirs)[0]
    eq([X.session(applied, new, 2, mark=theirs)["end"]["why"], X.session(applied, new, 2, mark=None)["state"]], ["damaged", "applied"], "with no mark, nothing moves")
    # another's session, of another version of the game: it doesn't end this one's test
    for c in ("ctx0", "ctx1"):
        new[c]["version"] = "9"
    new["build"] = "9"
    y = X.session(applied, new, 2, mark=mark)
    eq([y["state"], y["paused"], y["thrown"][-1]["why"]], ["applied", None, "another_install"])


@test
def on_an_unknown_console_only_this_installations_count():
    """Its sessions as references and as candidates: another's, or older ones with no seal, are neither."""
    mark, theirs = "a" * 32, "b" * 32
    good = at(ses(TOP, 2), mark)
    ctx = G.context(good[0])
    e = G.propose(ROWS[:1], TOP, {}, ctx)
    offer = lambda rows, m_: X.offer("e", e, TOP, [G.fingerprint(TOP), e["config"]], whole(TOP), FILES, ctx, rows, m_)  # noqa: E731
    eq([len(offer(good, m_)["sides"][0]) for m_ in (mark, theirs, None)], [2, 0, 0])
    eq([len(offer(at(ses(TOP, 2), s), mark)["sides"][0]) for s in (theirs, None)], [0, 0])
    x = X.accept(offer(good, mark), 0)
    eq(X.read(saved(x)), x, "it can be read back")
    x["sides"][0][0]["id"].pop("install")
    eq(X.read(saved(x)), None, "and not with one that says of no installation")
    for seal, m_, why in ((theirs, mark, "another_install"), (None, mark, "another_install"), (mark, mark, None)):
        y = X.session(X.applied(X.accept(offer(good, mark), 0), 1, mark), at(ses({**TOP, **{k: e["to"] for k in e["keys"]}}, 1), seal)[0], 2, mark=m_)
        eq([y["thrown"][-1]["why"] if y["thrown"] else None, len(y["sides"][1])], [why, int(why is None)], f"{seal} {m_}")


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
