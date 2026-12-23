"""An experiment's life (advisor/experiment.py, plan block 06), simulated on made-up games, with made-up sessions and a made-up clock.
Pure. Usage: python3 tests/test_experiment.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
sys.path.insert(0, str(ROOT / "tests"))
from advisor import experiment as X, gains as G, identity as I  # noqa: E402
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


def ses(values, n=1, costs=COSTS, id_=True, **k):
    out = play(values, n, costs, i0=next(N) % 6, **k)
    for r in out:
        i = next(N)
        r["at"] = f"2026-{1 + i // 40000 % 12:02d}-{1 + i // 1440 % 28:02d} {i // 60 % 24:02d}:{i % 60:02d}"
        if id_:
            r["id"] = I.opened(I.launch_of("boot", 1000 + i))
    return out


def start(rows=ROWS[:1], values=TOP, history=2, costs=COSTS, **k):
    ctx = G.context(ses(values, costs=costs, **k)[0])
    e = G.propose(rows, values, {}, ctx)
    return X.offer("e1", e, values, [G.fingerprint(values), G.fingerprint(e["values"])], ctx, ses(values, history, costs, **k) if history else [])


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
    eq([x["place"], len(x["sides"][0]), X.may_apply(x)], [None, 2, True], "the reference from before counts")
    x = X.applied(x, 10)
    x, t = through(x, ses(LOW, 2), 10)
    eq([x["state"], X.holds_learning(x)], ["applied", True], "a weak conclusion ends nothing by itself")
    third = X.session(X.accept(start(), 0), ses(TOP)[0], 5)
    x, t = through(X.applied(third, 10), ses(LOW, 3), 10)
    eq([x["state"], x["end"]["why"], x["end"]["result"]], ["ended", "three_each", None])
    eq([x["end"]["hint"]["state"], x["end"]["hint"]["confidence"]], ["better", "weak"])
    o = X.outcome(x, LOW)
    eq([o["holds_learning"], o["writes"], o["conclusion"], o["offers"], o["at_goal"]], [False, [], None, [{"do": "back", "values": {R: "3", "Reflections2": "3"}, "left": []}, {"do": "mine", "values": {R: "2", "Reflections2": "2"}}], False],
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
    eq([x["place"], len(x["sides"][0]), len(x["before"]), X.may_apply(x)], ["the harbour", 0, 3, False], "both sides are played from then on")
    eq(X.applied(x, 1), x, "nor can it be applied before")
    assert not any("harbour" in json.dumps(r) for r in x["before"])
    x = X.session(X.session(x, ses(TOP)[0], 2, here=True), ses(TOP)[0], 3, here=True)
    eq(X.may_apply(x), True)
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
    eq([X.may_apply(y), X.applied(y, 2)["state"]], [False, "accepted"], "nor is it applied while it's paused")
    y = X.seen_context(x, G.context(ses(LOW, build="2")[0]), 1)
    eq([y["state"], y["end"]["why"], y["end"]["hint"], y["end"]["result"]], ["ended", "another_version", None, None])


@test
def going_back_is_offered_and_keeps_what_was_edited_since():
    x = X.tick(through(X.applied(X.accept(start(), 0), 0), ses(LOW, 2), 0)[0], 20 * DAY)
    eq([x["end"]["why"], x["end"]["hint"]["state"]], ["idle", "better"])
    eq(X.outcome(x, LOW)["offers"][0], {"do": "back", "values": {R: "3", "Reflections2": "3"}, "left": []})
    eq(X.outcome(x, {**LOW, R: "0"})["offers"][0], {"do": "back", "values": {"Reflections2": "3"}, "left": [R]}, "another value there: it's somebody else's")
    eq(X.outcome(X.edited(x, [R]), LOW)["offers"][0]["left"], [R], "edited to the same value, it's the player's all the same")
    eq(X.outcome(X.edited(x, [R, "Reflections2"]), LOW)["offers"], [])
    eq(X.outcome(x, {T: "2"})["offers"], [], "none of them there")
    y = X.edited(X.applied(X.accept(start(), 0), 0), [R])
    eq([y["state"], y["end"]["why"], X.holds_learning(y), X.outcome(y, {**LOW, R: "1"})["offers"][0]], ["ended", "edited", False, {"do": "back", "values": {"Reflections2": "3"}, "left": [R]}])
    eq(X.edited(X.accept(start(), 0), [T])["state"], "accepted", "a setting that isn't its own")
    y = X.tick(X.accept(start(), 0), 15 * DAY)
    eq([y["end"]["applied"], X.outcome(y, TOP)["offers"]], [False, []], "never applied: nothing to go back from")


@test
def what_makes_it_worse_or_gives_nothing_offers_going_back():
    x = X.accept(start(rows=ROWS[1:]), 0, "lake")
    x, t = through(x, ses(TOP, 2), 0, here=True)
    x, t = through(X.applied(x, t), ses({**TOP, S: "2"}, 2), t, here=True)
    eq([x["end"]["result"]["state"], X.outcome(x, {**TOP, S: "2"})["offers"][0]], ["same", {"do": "back", "values": {S: "3"}, "left": []}])
    eq(G.propose(ROWS[1:], TOP, X.remember({}, x), x["context"]), None, "known for sure: it isn't tried again")


@test
def the_reference_is_the_last_that_counts_however_it_went():
    good, bad = ses(TOP, 2, base=70), ses(TOP, 2, base=40)
    ctx = G.context(good[0])
    e = G.propose(ROWS[:1], TOP, {}, ctx)
    x = X.offer("e", e, TOP, [G.fingerprint(TOP), e["config"]], ctx, [*good, ses(LOW)[0], *bad, {**bad[1], "ev": 1}, {**ses(TOP)[0], "id": {"sid": "q", "part": 2, "doubt": "resumed"}}])
    eq([r["at"] for r in x["sides"][0]], [r["at"] for r in (good[1], *bad)])
    # an older record, with no identity but its date, is as good; twice, once
    old = ses(TOP, 2, id_=False)
    eq(len(X.offer("e", e, TOP, [G.fingerprint(TOP), e["config"]], ctx, [*old, old[0]])["sides"][0]), 2)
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
