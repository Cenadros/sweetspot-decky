"""An experiment's life (advisor/experiment.py, plan block 06), simulated on made-up games, with made-up sessions and a made-up clock.
Pure. Usage: python3 tests/test_experiment.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
sys.path.insert(0, str(ROOT / "tests"))
from advisor import evidence, experiment as X, gains as G, identity as I  # noqa: E402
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
    eq([x["state"], X.holds_learning(x)], ["applied", True], "a weak conclusion ends nothing by itself")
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
    eq(X.outcome(x, LOW)["offers"], [{"do": "keep", "values": {R: "2", "Reflections2": "2"}}], "to be accepted too")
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
    # playing on, once its side has its three, doesn't keep it open though the other one can't grow
    x = fresh()
    eq(len(x["sides"][0]), 2)
    for d in range(1, 40):
        x = X.session(x, ses(LOW)[0], d * DAY)
        if x["state"] == "ended":
            break
    eq([x["end"]["why"], d, len(x["sides"][1]), x["thrown"][-1]["why"], x["end"]["hint"]["state"]], ["idle", 17, 3, "enough", "better"])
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
        eq(X.read(bad), None, str(bad)[:60])


@test
def keeping_is_of_the_whole_pair():
    x, t = through(X.accept(start(), 0, "lake"), ses(TOP, 2), 0, here=True)
    x, t = through(X.applied(x, t), ses(LOW, 2), t, here=True)
    eq([X.outcome(x, LOW)["offers"][0]["do"], X.outcome(X.edited(x, [R]), LOW)["offers"], X.outcome(x, {**LOW, R: "1"})["offers"]], ["keep", [], []])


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
        + [{"counted": [[1]]}, {"before": [2]}, {"thrown": None}, {"edited": [1]}, {"paused": "x"}, {"place": 3}, {"whole": 1}, {"moves": []}, {"context": [1]}, {"prints": "ab"}, {"exp": {}},
           {"exp": {**x["exp"], "keys": []}}, {"reference": {}}, {"end": {"why": "x"}}, {"state": "ended"}, {"state": []}]
    done = through(X.applied(through(X.accept(start(), 0, "lake"), ses(TOP, 2), 0, here=True)[0], 1), ses(LOW, 2), 1, here=True)[0]
    eq([done["end"]["why"], X.read(done)], ["concluded", done])
    for k in ("state", "confidence"):
        eq(X.read({**done, "end": {**done["end"], "result": {n: v for n, v in done["end"]["result"].items() if n != k}}}), None, k)
    for k in ("dir", "to", "keys", "key", "config", "from", "reference"):
        for d in (done, x):
            eq(X.read({**d, "exp": {n: v for n, v in d["exp"].items() if n != k}}), None, k)
    eq(X.read({**x, "whole": {n: v for n, v in x["whole"].items() if n != "marks"}}), None)
    for b in bad:
        eq(X.read({**x, **b}), None, str(b)[:80])
    for k in x:
        eq(X.read({n: v for n, v in x.items() if n != k}), None, f"without {k}")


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
