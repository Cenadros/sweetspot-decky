"""One session told by several records (advisor/identity.py and gains.py, plan block 06): the history's, and the reduced copy evidence.json
keeps of it, made by the real projection (proofs.sample, through proofs.add) from made-up sessions. Pure.
Usage: python3 tests/test_one_session.py"""
import itertools
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
sys.path.insert(0, str(ROOT / "tests"))
from advisor import gains as G, identity as I, proofs  # noqa: E402
from test_gains import GAME, R, TOP, play  # noqa: E402

TESTS = []
LOW = {**TOP, R: "2", "Reflections2": "2"}


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def saved(x):
    return json.loads(json.dumps(x))


def kept(rec):
    """Its copy as evidence.json has those filed before they had their identity (docs/design/b06/IDENTITY.md), and read back."""
    return {k: v for k, v in kept_now(rec).items() if k != "id"}


def kept_now(rec):
    """Its copy as evidence.json has it: filed by the plugin's own function, and read back."""
    d = {}
    assert proofs.add(d, 1, rec), "the made-up session is one it keeps"
    (way,) = d["1"].values()
    (s,) = way["samples"]
    return saved(s)


def sides(n=2):
    a, b = saved(play(TOP, n, GAME)), saved(play(LOW, n, GAME, i0=3))
    for i, r in enumerate([*a, *b]):
        r["id"] = I.opened(I.launch_of("boot", 100 + i))
        r["low"] = round(r["fps"] * 0.9, 1)
    return a, b


def orders(xs):
    return [list(p) for p in itertools.permutations(xs)]


@test
def the_copy_is_the_real_one_and_says_less():
    r = sides()[0][0]
    c = kept(r)
    assert set(c["perf"]) < set(r["perf"]) and "ctx0" not in c and "id" not in c, c
    eq([c[k] for k in ("at", "fps", "w", "fps_n")], [r[k] for k in ("at", "fps", "w", "fps_n")])


@test
def the_copy_filed_today_says_which_session_it_is():
    (r, other), _ = sides()
    c = kept_now(r)
    eq([c["id"], {k: v for k, v in c.items() if k != "id"}], [r["id"], kept(r)], "and nothing else is new in it")
    for rows in orders([r, c, other, kept_now(other)]) + orders([r, c, kept(r), other]):
        eq(sorted(I.proving(rows)), sorted([rows.index(r), rows.index(other)]))
    # of a session seen in parts, or that wasn't seen from its start: the copy alone doesn't count either
    for doubt in ("resumed", "unseen"):
        eq(I.proving([kept_now({**r, "id": {**r["id"], "doubt": doubt}})]), [], doubt)
    eq(I.proving([r, {**c, "fps": 7}]), [], "one name and two stories")
    old = {k: v for k, v in r.items() if k != "id"}
    eq(kept_now(old), kept(old), "an older one's is as it was")


@test
def a_session_and_its_copy_count_once_and_the_whole_one_stays():
    (r, other), _ = sides()
    c = kept(r)
    for rec in (r, {k: v for k, v in r.items() if k != "id"}):  # an older one too, with no identity
        for rows in orders([rec, c]) + orders([rec, c, saved(c)]) + orders([rec, c, other, kept(other)]):
            before = saved(rows)
            got = [rows[n] for n in I.proving(rows)]
            eq([rec in got, len(got), c in got], [True, 2 if other in rows else 1, False])
            eq(rows, before, "nothing is put together: it's one of them, as it was")
    eq([I.proving([c, c]), I.proving([c])], [[0], [0]], "the copy alone is what's left of it, once")
    # a copy filed before the history's figures or another field were worked out again
    eq([s["why"] for s in I.sessions([{**r, "temp": 80, "ev": {"n": 1}, "gfx_of": "x"}, c])], [None], "what the copy doesn't keep isn't against it")


@test
def the_comparison_takes_it_once_in_any_order():
    a, b = sides()
    want = G.compare(a, b)
    eq([want["state"], want["sessions"]], ["better", [2, 2]])
    for ref in orders([*a, kept(a[0])]):
        for cand in orders([*b, kept(b[1])]):
            x = G.compare(ref, cand)
            eq([x["state"], x["sessions"], x["left_out"], x["fps"], [sorted(s) for s in x["ids"]]], ["better", [2, 2], 2, want["fps"], [sorted(s) for s in want["ids"]]])
    eq([G.compare(p, b)["state"] for p in orders([a[0], kept(a[0])])], ["need_more"] * 2, "one session isn't two")
    eq([G.compare(*x)["why"] for x in (([*a, kept(b[0])], b), (a, [*b, kept(a[0])]))], ["session_on_both_sides"] * 2)
    x = G.compare([kept(r) for r in a], b)
    eq([x["state"], x["why"]], ["incomparable", "context_unknown"], "a copy with nothing else doesn't say how it was played")


@test
def another_story_is_rejected_in_any_order():
    a, b = sides()
    r, c = a[0], kept(a[0])
    worse = {"below": "met", "met": "below"}.get(c["perf"]["state"], "met")
    for bad in ({**c, "fps": c["fps"] + 1}, {**c, "low": 1}, {**c, "w": 3}, {**c, "min": 99}, {**c, "target": 40}, {**c, "fps_n": 7}, {**c, "perf": {**c["perf"], "state": worse}},
                {**c, "perf": {**c["perf"], "reasons": ["other"]}}, {**c, "perf": "x"}, {**c, "at": "2026-01-01 10:00"}, {**c, "power_user": True}, {**c, "lost": ["power"]}):
        for rows in orders([r, bad]) + orders([r, c, bad]):
            eq([I.proving(rows), [s["why"] for s in I.sessions(rows)]], [[], ["identity_conflict"]], str(bad))
        for side in orders([*a, bad]):
            eq(G.compare(side, b)["why"], "identity_conflict", str(bad))


@test
def what_one_whole_record_says_and_another_keeps_quiet_is_a_discrepancy():
    a, b = sides()
    r = a[0]
    for k, v in {"lost": ["power"], "power_user": True, "varied": ["watts"], "mixed": True, "warm": True}.items():
        for rows in orders([r, {**r, k: v}]) + orders([{**r, "ev": {"more": 1}, "tool": "x"}, {**r, k: v}]):
            eq(I.proving(rows), [], k)
            eq(G.compare([*rows, a[1]], b)["why"], "identity_conflict", k)
        eq(len(I.proving([r, {**r, k: None}])), 1, "nothing there is nothing said")
    # with the copy it isn't one: the copy can't say it. The whole one stays, with what it says, and won't do by it
    for k, v in {"lost": ["power"], "power_user": True}.items():
        for rows in orders([{**r, k: v}, kept(r)]):
            eq([rows[n].get(k) for n in I.proving(rows)], [v])
        for rows in orders([{**r, "power_user": True}, kept(r), a[1]]):
            x = G.compare(rows, b)
            eq([x["state"], x.get("reference")], ["need_more", 1], "nor is it taken by its copy, that keeps quiet")
    bare = {k: v for k, v in r.items() if k != "perf"}
    for rows in orders([bare, kept(r), r]):
        eq([rows[n] for n in I.proving(rows)], [r])
    noisy = {**bare, **{f"note{i}": i for i in range(40)}}
    for rows in orders([noisy, r]):
        eq([rows[n] for n in I.proving(rows)], [r], "by what it says of the session, not by how much is noted on it")
    poor = {k: v for k, v in bare.items() if k not in ("target", "fps_n", "apu_n", "temp", "ctx1", "build")}
    for rows in orders([poor, kept(r)]):
        eq([rows[n] for n in I.proving(rows)], [poor], "the one that knows how it was played, though the copy has more figures")


@test
def parts_and_doubts_prove_nothing_nor_by_their_copy():
    a, b = sides()
    r, c = a[0], kept(a[0])
    part = {**a[1], "at": "2026-12-20 23:10", "id": I.opened(r["id"]["launch"], r["id"])}
    for rows in orders([r, part]) + orders([r, c, part]) + orders([r, part, kept(part)]):
        eq([I.proving(rows), [s["why"] for s in I.sessions(rows)]], [[], ["identity_in_doubt"]])
        x = G.compare([*rows, a[1]], b)
        eq([x["state"], x["reference"]], ["need_more", 1], "the others go on")
    for id_ in (I.opened(None, None, True), {}, "x", {**r["id"], "part": 2}, {**r["id"], "doubt": "unseen"}):
        for rows in orders([{**r, "id": id_}, c]):
            eq(I.proving(rows), [], str(id_))
            x = G.compare(rows, b)
            eq([x["state"], x["why"]], ["incomparable", "identity_in_doubt"], str(id_))
    for side in orders([part, *b]):
        eq(G.compare([r, a[1]], side)["why"], "session_on_both_sides", "a part on each side")


@test
def a_copy_with_other_figures_is_still_of_that_minute():
    (r, other), _ = sides()
    again = {**r, "fps": r["fps"] + 0.5}  # worked out again after it was filed: they share no name but when it ended
    c = kept(r)
    lone = {k: v for k, v in c.items() if k != "sid"}
    for rows in orders([again, c]) + orders([again, lone]):
        eq([len(I.observations(rows)), I.proving(rows)], [1, []], "not two sessions")
    # two consoles in one minute: the copy goes with the one it shares a name with, and the other isn't touched
    deck = {**saved(r), "fps": 33, "id": I.opened(I.launch_of("other", 5))}
    for k in ("ctx0", "ctx1"):
        deck[k]["where"]["device"] = "steam_deck_lcd"
    for rows in orders([r, deck, c]):
        eq(sorted(rows[n]["fps"] for n in I.proving(rows)), sorted([33, r["fps"]]))
    # each with its own copy, that share the minute and nothing else
    mine, other_ = kept(r), kept(deck)
    for rows in orders([r, deck, mine, other_]):  # (24)
        eq([len(I.sessions(rows)), [s["why"] for s in I.sessions(rows)]], [2, [None, None]])
        eq(sorted(rows[n]["fps"] for n in I.proving(rows)), sorted([33, r["fps"]]))
        assert all(rows[n] in (r, deck) for n in I.proving(rows)), "the whole ones"
    twice = [r, deck, mine, other_, saved(mine), saved(other_), saved(r)]
    for rows in [random.Random(i).sample(twice, len(twice)) for i in range(200)]:
        eq([len(I.sessions(rows)), sorted(rows[n]["fps"] for n in I.proving(rows))], [2, sorted([33, r["fps"]])], "each once, however many times it's there")
    # the other's whole one is gone: its copy isn't this one's, that has its own, nor is it worth a session of its own
    for rows in orders([r, mine, other_]):
        eq([[rows[n] for n in I.proving(rows)], sorted(str(s["why"]) for s in I.sessions(rows))], [[r], ["None", "identity_in_doubt"]])
    for rows in orders([r, other_]) + orders([mine, other_]) + orders([again, mine, other_]):
        eq(I.proving(rows), [], "it may be this one with other figures: neither counts, and never two")
    noname = {k: v for k, v in mine.items() if k != "sid"} | {"fps": 51}
    for rows in orders([r, deck, mine, other_, noname]):
        eq(sorted(rows[n]["fps"] for n in I.proving(rows)), sorted([33, r["fps"]]), "one more, of nobody knows which")
    for bad in ({**mine, "w": 3}, {**other_, "sid": mine["sid"]}):  # it says whose it is, and doesn't agree
        for rows in orders([r, deck, bad, other_]):
            got = [rows[n]["fps"] for n in I.proving(rows)]
            assert r["fps"] not in got and len(got) <= 1, (bad, got)
    eq(I.proving([{"at": ["x"]}, {"at": ["x"], "fps": 1}, r]), [2], "a damaged date breaks nothing")
    a, b = sides()
    for ref in orders([*a, kept(a[0]), {**kept(deck), "at": a[0]["at"]}]):
        x = G.compare(ref, b)
        eq([x["state"], x["sessions"]], ["better", [2, 2]], "the comparison doesn't lose it either")
    stray = {**{k: v for k, v in c.items() if k != "sid"}, "fps": 50}
    for rows in orders([r, deck, stray]):
        eq(sorted(rows[n]["fps"] for n in I.proving(rows)), sorted([33, r["fps"]]), "it may be either's: it proves nothing, and takes nothing from them")


@test
def which_one_stays_doesnt_depend_on_the_order():
    (r, _), _ = sides()
    less = [{k: v for k, v in r.items() if k != gone} for gone in ("temp", "apu_n", "build", "fps_n")]
    for rows in orders(less):
        eq([rows[n] for n in I.proving(rows)], [I_best(less)])
    pair = [less[0], less[1]]
    for rows in orders(pair):
        eq(rows[I.proving(rows)[0]], less[0], "with its watts known")
    same = [{**r, "fps": 60, "low": 50}, {**r, "fps": 60.0, "low": 50.0}]
    for rows in orders(same):
        eq([s["why"] for s in I.sessions(rows)], [None], "60 and 60.0 are one number")
    eq(I.proving([{**r, "fps": 60}, {**r, "fps": 60.1}]), [])
    eq(I.proving([{**r, "mixed": 1}, {**r, "mixed": True}]), [], "a number isn't a yes")


@test
def what_is_kept_of_a_record_tells_the_same():
    (r, other), (low, _) = sides()
    part = {**other, "at": "2026-12-20 23:10", "id": I.opened(r["id"]["launch"], r["id"])}
    pool = [r, other, low, kept(r), kept(other), part, {**r, "fps": 61.5}, {**r, "power_user": True}, {**r, "lost": ["screen"]}, kept({**r, "fps": 7}), {**r, "ctx1": low["ctx1"]}, {**r, "id": None}, {k: v for k, v in r.items() if k != "id"},
            {**r, "min": float(r["min"])}, {**r, "ctx0": {**r["ctx0"], "target": float(r["ctx0"]["target"])}}, {"at": ["x"]}, {}, {**r, "ctx0": None}, {k: v for k, v in r.items() if k != "ctx0"}, {**r, "ctx0": "x"}, {**r, "ctx0": {"where": 3}}, {"at": "", "ctx0": "x"}, {**r, "mixed": 1}, {**r, "mixed": True}]
    rnd = random.Random(5)
    for _ in range(1500):
        rows = rnd.sample(pool, rnd.randint(1, 6))
        short = saved([I.brief(x) for x in rows])
        eq([(s["rows"], s["why"]) for s in I.sessions(short)], [(s["rows"], s["why"]) for s in I.sessions(rows)], str([pool.index(x) for x in rows]))
    assert len(json.dumps(I.brief(r))) < len(json.dumps(r)) * 0.8 and "gfx" not in json.dumps(I.brief(r)), "without what it was played with"


def I_best(rows):
    """The one that stays in the order they're given: it has to be the same in any other."""
    return rows[I.proving(rows)[0]]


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
