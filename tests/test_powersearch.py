"""The lowest power limit that holds the target (advisor/powersearch.py, plan block 07), between made-up sessions. Pure.
Usage: python3 tests/test_powersearch.py"""
import ast
import itertools
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
sys.path.insert(0, str(ROOT / "tests"))
from advisor import evidence, identity as I, performance, powersearch as P  # noqa: E402
from test_gains import R, TOP, play  # noqa: E402

TESTS = []
TWO = P.steps_of(7, 29, 2)  # 7, 9, 11, 13, 15, 17, 19...
N = itertools.count()


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def saved(x):
    return json.loads(json.dumps(x))


def at(limit, ok=True, n=1, w=None, values=TOP, **k):
    """n sessions at a limit: they held 60, or fell short of it having drawn all they were allowed."""
    out = play(values, n, {}, base=62 if ok else 50, limit=limit, **k)
    for r in out:
        i = next(N)
        r.update(at=f"2026-{1 + i // 40000 % 12:02d}-{1 + i // 1440 % 28:02d} {i // 60 % 24:02d}:{i % 60:02d}", w=(limit if w is None else w) if w != "none" else None, gpu=95)
        r["id"] = I.opened(I.launch_of("boot", 1000 + i))
    return out


def now(limit=None, source="steam", **k):
    return {"limit": limit, "source": source, "auto": False, **k}


def find(rows, steps=TWO, limit=None, **k):
    before = saved(rows)
    x = P.search(rows, steps, now(limit) if not k else {**now(limit), **k})
    eq(saved(rows), before, "what it's given isn't changed")
    eq(saved(x), x, "and what it gives can be kept")
    return x


def says(x, *keys):
    return [x[k] for k in keys or ("state", "lowest_measured", "lowest_stable", "recommend", "next", "why")]


@test
def fifteen_falls_short_and_seventeen_holds():
    for rows in (at(15, False, 2) + at(17, True, 2), at(17, True, 2) + at(15, False, 2), at(17) + at(15, False) + at(17) + at(15, False)):
        x = find(rows, limit=15)
        eq(says(x), ["stable", 17, 17, 17, None, "found"])
        eq([x["highest_failed"], [(v["limit"], v["state"], v["met"], v["missed"]) for v in x["limits"]]], [15, [(15, "fails", 0, 2), (17, "holds", 2, 0)]])
        eq(json.dumps(find(rows, limit=17)["recommend"]), "17", "wherever it is now")


@test
def one_step_at_a_time():
    """A player that plays what comes next, in a made-up game that needs a certain limit."""
    for steps in (TWO, [7, 8, 10, 13, 17, 18, 25], [3, 4, 5, 6, 9, 15], P.steps_of(7, 30, 2)):
        for need in (*steps, 99):
            for start in steps:
                rows, limit, been = [], start, []
                for _ in range(80):
                    rows += at(limit, limit >= need)
                    x = find(rows, steps, limit)
                    been.append(limit)
                    to = (x["next"] or {}).get("limit") or x["recommend"]
                    if x["next"] is None and x["recommend"] in (None, limit):
                        break
                    i, j = steps.index(limit), steps.index(to)
                    assert abs(i - j) <= 1, (steps, need, start, been, to)
                    limit = to
                if need == 99:
                    eq(says(x), ["out_of_reach", None, None, None, None, "hardware_max"], f"{steps} {start}")
                elif start < need:
                    eq([x["state"], x["recommend"]], ["stable", need], f"{steps} {need} {start} {been}")
                else:
                    # it holds from the start: it goes down till it falls short once, and isn't sent back there to be surer
                    want = ["measured", need, None, need, None, "hardware_min" if need == steps[0] else "fell_short_below"]
                    eq(says(x), want, f"{steps} {need} {start} {been}")


@test
def an_odd_session_now_and_then_errs_towards_the_target():
    """Made-up games where one in ten sessions goes the other way: it may stay above what's needed (nobody's sent back to a limit that fell
    short once), hardly ever under it, and it doesn't go up and down."""
    rnd, where, late = random.Random(5), [], 0
    for _ in range(60):
        need, limit, rows, went = rnd.choice(TWO[1:9]), rnd.choice(TWO), [], []
        for _ in range(36):
            rows += at(limit, (limit >= need) != (rnd.random() < 0.1))
            went.append(limit)
            x = find(rows, limit=limit)
            limit = (x["next"] or {}).get("limit") or x["recommend"] or limit
        where.append(TWO.index(limit) - TWO.index(need))
        late += sum(a != b for a, b in zip(went[-10:], went[-9:]))
    if "-v" in sys.argv:
        print({n: where.count(n) for n in sorted(set(where))}, late)
    assert sum(n < 0 for n in where) <= 3 and late <= 60, (where, late)


@test
def an_odd_one_above_doesnt_come_back_later():
    """Doing what comes next, session after session, from where it held with one above that fell short once."""
    for before in ([], at(21, n=2)):
        for need in (7, 11, 13, 15, 17):
            rows, limit, went = at(17, n=6) + before + at(19, False), 17, []
            for _ in range(20):
                x = find(rows, limit=limit)
                limit = (x["next"] or {}).get("limit") or x["recommend"] or limit
                rows += at(limit, limit >= need)
                went.append(limit)
            assert max(went) <= 17 and went[-6:] == [need] * 6, (need, bool(before), went)
            assert all(abs(TWO.index(a) - TWO.index(b)) <= 1 for a, b in zip(went, went[1:])), went


@test
def lowest_measured_isnt_lowest_stable():
    x = find(at(17, n=2), limit=17)
    eq(says(x), ["measured", 17, None, 17, {"limit": 15, "why": "lower"}, None], "nobody has played under it")
    x = find(at(17, n=2) + at(15, False), limit=17)
    eq(says(x), ["measured", 17, None, 17, None, "fell_short_below"], "once isn't for sure")
    x = find(at(17, n=2) + at(13, False, 2), limit=17)
    eq(says(x) + [x["highest_failed"]], ["measured", 17, None, 17, {"limit": 15, "why": "lower"}, None, 13], "15 is in between")
    x = find(at(17, n=2) + at(13, False, 2), [7, 13, 17, 20], limit=17)
    eq(says(x)[:3], ["stable", 17, 17], "and here there's nothing in between")
    x = find(at(17, n=2) + at(15), limit=15)
    eq(says(x), ["measured", 17, None, 17, {"limit": 15, "why": "confirm"}, None], "it's there already, and it held: it isn't sent up to come down again")
    eq(says(find(at(17, n=2) + at(15), limit=21))[4:], [None, "not_there_now"])
    x = find(at(17, n=2) + at(15, False), limit=15)
    eq([x["recommend"], x["next"], x["highest_failed"]], [17, None, None], "it fell short: back to where it holds; and once isn't known for sure")
    eq(find(at(17, n=2) + at(15), limit=17)["next"], {"limit": 15, "why": "confirm"})
    x = find(at(17, n=2) + at(15, n=2), limit=15)
    eq(says(x)[:4], ["measured", 15, None, 15])
    eq(says(find(at(19, n=2), limit=25)), ["measured", 19, None, 19, None, "not_there_now"], "first, to be where it's known to hold")


@test
def the_least_and_the_most_the_console_takes():
    x = find(at(7, n=2), limit=7)
    eq(says(x), ["measured", 7, None, 7, None, "hardware_min"], "there's nothing under it to try, and nothing that says it's the least the game needs")
    x = find(at(29, False, 2), limit=29)
    eq(says(x), ["out_of_reach", None, None, None, None, "hardware_max"])
    x = find(at(8, n=2) + at(7, False, 2), [7, 8, 12], limit=8)
    eq(says(x)[:3], ["stable", 8, 8])


@test
def the_steps_when_the_limits_played_arent_on_the_grid():
    eq(P.around([15, 17], 8, 30, 2)[:6], [8, 9, 11, 13, 15, 17])
    eq(P.around([13, 17], 8, 12, 2), [8, 10, 12, 13, 15, 17], "15 is missed, and what was played past the console's range counts")
    eq([P.around([], 3, 5, 1), P.around([15, 16, 17], 15, 17, 2)], [[3, 4, 5], [15, 16, 17]])
    eq([P.around([15], *bad) for bad in ((None, 30, 2), (8, None, 2), (8, 30, 0), (30, 8, 2), (8, 30, None))], [[]] * 5)
    for lo, hi, step in ((8, 30, 2), (3, 15, 1), (7, 25.5, 1.5)):
        for played in ([], [9], [9, 14], [8, 9.5, 14]):
            s = P.around(played, lo, hi, step)
            assert s == sorted(set(s)) and {lo, hi, *played} <= set(s) and all(b - a <= step for a, b in zip(s, s[1:])), s


@test
def what_the_player_is_told():
    def told(rows, limit=17, span=(8, 30), **k):
        here = {**now(limit), **k}
        x = P.told(rows, here, evidence.same_config(at(17)[0]), span, 2)
        eq([k for k in x if k in ("next", "recommend")], [], "never what to do")
        return x
    short = lambda x: [x[k] for k in ("state", "lowest_measured", "lowest_stable", "highest_failed", "floor", "control")]  # noqa: E731
    eq(short(told(at(15, False, 2) + at(17, n=2))), ["stable", 17, 17, 15, False, None], "15 and 17 aren't whole steps from 8, and count")
    eq(short(told(at(17, n=2))), ["measured", 17, None, None, False, None])
    eq(short(told(at(15, False) + at(17, n=2)))[:4], ["measured", 17, None, None], "once isn't proof")
    eq(short(told(at(13, False, 2) + at(17, n=2)))[:4], ["measured", 17, None, 13], "15 is in between")
    eq(short(told(at(15, False, 2) + at(16) + at(17, n=2)))[:3], ["measured", 17, None], "and 16, played, too")
    eq(short(told(at(8, n=2)))[:5], ["measured", 8, None, None, True])
    eq(short(told(at(7, n=2)))[:5], ["measured", 7, None, None, False], "past its range: it isn't its least")
    eq(short(told(at(15, False, 2) + at(17, n=2), span=None)), ["measured", 17, None, 15, False, None], "nobody knows what's right under it")
    eq(short(told(at(15, False, 2) + at(17, n=2), manual=True)), ["stable", 17, 17, 15, False, "manual"], "told all the same")
    eq(short(P.told(at(17, n=2), now(17), None, (8, 30), 2)), ["context_unknown", None, None, None, False, None])
    eq(short(told([])), ["nothing", None, None, None, False, None])


@test
def the_steps_a_console_takes():
    eq(P.steps_of(7, 15, 2), [7, 9, 11, 13, 15])
    eq(P.steps_of(7, 30, 2)[-3:], [27, 29, 30], "its top is one of them")
    eq([P.steps_of(3, 5, 1), P.steps_of(5, 5, 1), P.steps_of(3, 4, 0.5)], [[3, 4, 5], [5], [3, 3.5, 4]])
    eq([P.steps_of(3, 3.3, 0.1), P.steps_of(1.1, 1.3, 0.1)], [[3, 3.1, 3.2, 3.3], [1.1, 1.2, 1.3]])
    for bad in ((None, 30, 1), (7, None, 1), (7, 30, None), (7, 30, 0), (30, 7, 1), (0, 30, 1), (7, 30, -1), (True, 30, 1), ("7", 30, 1), (float("nan"), 30, 1)):
        eq(P.steps_of(*bad), [], str(bad))
    # given in any order, twice, or with rubbish in it
    rows = at(15, False, 2) + at(17, n=2)
    eq(find(rows, [17, 15, 17, None, "19", -2, 25], limit=17)["lowest_stable"], 17)
    # one played at a limit the console doesn't take isn't a step to go by
    x = find(at(16, n=2) + rows, limit=17)
    eq([x["lowest_stable"], x["left_out"]], [17, {"not_a_step": 2}])
    # nobody knows which ones there are: what was measured is told, and none is proposed
    x = find(rows, [], limit=15)
    eq([x["blocked"], x["lowest_measured"], x["lowest_stable"], x["recommend"], x["next"]], ["no_steps", 17, None, None, None])


@test
def sessions_that_dont_agree():
    # the same limit
    x = find(at(17) + at(17, False), limit=17)
    eq(says(x), ["unconfirmed", None, None, None, {"limit": 17, "why": "confirm"}, None])
    state = lambda s: find([r for ok in s for r in at(17, ok == "y")], limit=17)["limits"][0]["state"]  # noqa: E731
    eq([state(s) for s in ("yny", "nyn", "ynyn", "ynyny", "nynyn", "yynyn")], ["mixed", "mixed", "mixed", "unclear", "unclear", "unclear"], "it's asked for up to five")
    eq([state(s) for s in ("yyn", "yynn", "yyny", "y" * 10 + "n", "y" * 10 + "ny", "nny", "nnyn", "nnyy")], ["mixed", "fails", "holds", "mixed", "holds", "mixed", "fails", "holds"], "an odd one is seen again, and undoes nothing by itself")
    eq(says(find(at(17, False) + at(17, n=2), limit=17))[:2], ["measured", 17], "the last two agree")
    for n in (2, 10):
        x = find(at(17, n=n) + at(17, False), limit=17)
        eq(says(x), ["unconfirmed", None, None, None, {"limit": 17, "why": "confirm"}, None], "it held, and once it didn't: seen again there, and no more watts for it")
    eq(find(at(17) + at(21), limit=17)["next"], {"limit": 21, "why": "confirm"}, "of two seen once, the likeliest to hold")
    eq(find(at(15, False) + at(15) + at(17, False, 2), limit=17)["next"], {"limit": 19, "why": "higher"}, "15 isn't clear, and 17 falls short: it's no use to settle 15")
    # less was enough and more wasn't
    x = find(at(15, n=2) + at(17, False, 2), limit=17)
    eq(says(x), ["contradiction", None, None, None, {"limit": 17, "why": "contradiction"}, None])
    eq(find(at(15, n=2) + at(17, False), limit=17)["next"]["limit"], 17, "the one with fewer sessions")
    eq(find(at(15) + at(17, False, 2), limit=17)["next"]["limit"], 15)
    eq(find(at(15, n=2) + at(17) + at(17, False), limit=17)["state"], "contradiction")
    # further down, and another that holds above both: it isn't undone, nor is anybody sent down to settle it
    x = find(at(9) + at(11, False) + at(29, n=2), limit=29)
    eq(says(x), ["measured", 29, None, 29, {"limit": 27, "why": "lower"}, None])
    x = find(at(13) + at(15, False, 2) + at(17, n=2), limit=17)
    eq(says(x), ["measured", 17, None, 17, None, "contradiction"], "13 seemed to be enough: 17 isn't told to be the least")
    # it holds where it's played: one above that fell short once doesn't take it off there; twice, it does
    for above in (at(19, False), at(19, n=2) + at(19, False)):
        for more in ([], at(21, n=2)):
            x = find(at(17, n=6) + more + above, limit=17)
            eq(says(x), ["measured", 17, None, 17, {"limit": 15, "why": "lower"}, None], "and it goes on from there")
            eq([v["limit"] for v in x["limits"]][-2:], [17, 19] if not more else [19, 21], "it's told all the same")
            eq(find(at(17, n=6) + more + above + at(15, n=2), limit=17)["lowest_measured"], 15)
    eq(find(at(17, n=6) + at(21, n=2) + at(19, False, 2), limit=17)["recommend"], 21)
    eq(find(at(17, n=6) + at(19, False), limit=19)["next"], {"limit": 19, "why": "contradiction"}, "being there, it's seen again there")
    x = find(at(15, n=5) + at(17, False, 5), limit=15)
    eq(says(x), ["contradiction", None, None, None, None, "unclear"], "it isn't asked for ever")
    x = find(at(15, n=2) + at(17, False) + at(17, n=2), limit=15)
    eq(says(x)[:2], ["measured", 15], "seen again, and it did hold")
    # one that falls short is seen again where it's played, before asking for more
    eq(says(find(at(15, False), limit=15)), ["unconfirmed", None, None, None, {"limit": 15, "why": "confirm"}, None])
    eq(says(find(at(29, False), limit=15)), ["unconfirmed", None, None, None, {"limit": 29, "why": "confirm"}, None], "one isn't enough to say it can't")
    x = find([*at(15, False, w=14.9), *at(15, False, w=8)], limit=15)
    eq([x["limits"][0]["cause"], x["why"]], ["they_differ", "cause_unclear"])
    eq(says(find(at(15, False), limit=17)), ["unconfirmed", None, None, None, {"limit": 17, "why": "confirm"}, None], "and from anywhere else it isn't sent back to it")
    eq(find(at(17, n=2) + at(19, n=2) + at(19, False), limit=19)["next"], {"limit": 19, "why": "contradiction"}, "where it's played, though the other has fewer")
    for lower in (1, 2, 5):
        eq(find(at(15, n=lower) + at(17, n=10) + at(17, False), limit=17)["next"]["limit"], 17, "an odd one after many is seen again there")
    # five each, and where it's played it goes on falling short for want of power: it isn't left there
    x = find(at(15, n=5) + at(17, False, 9), limit=17)
    eq(says(x), ["contradiction", None, None, None, {"limit": 19, "why": "higher"}, None])
    eq(says(find(at(15, n=5) + at(17, False, 9, w=8), limit=17))[4:], [None, "unclear"])
    eq(says(find(at(27, n=5) + at(29, False, 9), limit=29))[4:], [None, "unclear"], "nor is there more to give")
    x = find(at(15) + at(17, False, 2) + at(15, False, 2), limit=17)
    eq(says(x), ["short", None, None, None, {"limit": 19, "why": "higher"}, None])


@test
def what_wasnt_measured_says_nothing():
    gone = [{**r, "fps": None, "perf": {"state": "unknown", "reasons": ["few_readings"]}} for r in at(15, False, 2)]
    x = find(gone + at(17, n=2), limit=17)
    eq([says(x)[0], x["next"], x["left_out"]], ["measured", {"limit": 15, "why": "lower"}, {"no_fps": 2}], "nobody saw how 15 went")
    unread = [{**r, "perf": {"state": "unknown", "reasons": ["few_readings"]}} for r in at(15, False, 2)]
    eq(find(unread, limit=15)["left_out"], {"no_verdict": 2})
    # what learning doesn't take either (evidence.fps_ok): older records, too short, cut by their menus
    for k, v in {"min": 2, "warm": True, "fps_n": 2}.items():
        x = find([{a: b for a, b in {**r, k: v}.items() if a != "perf"} for r in at(15, False, 2)] + at(17, n=2), limit=17)
        eq([x["lowest_stable"], x["limits"][0]["limit"], sum(x["left_out"].values())], [None, 17, 2], k)
    # it got there, and nobody saw how smoothly: it neither holds nor falls short
    rough = [{**r, "perf": {**r["perf"], "state": "reached"}} for r in at(17, n=3)]
    eq(says(find(at(15, False) + rough, limit=17))[4:], [None, "smoothness_unknown"])
    eq(says(find(rough, limit=17)), ["unconfirmed", None, None, None, None, "smoothness_unknown"])
    eq(says(find(at(19, n=2) + rough, limit=19)), ["measured", 19, None, 19, None, "smoothness_unknown"])
    eq(says(find(at(15, False, 2) + rough, limit=15)), ["short", None, None, None, None, "smoothness_unknown"])
    eq(find([{**r, "perf": {**r["perf"], "state": "unstable"}} for r in at(17, n=2)], limit=17)["limits"][0]["state"], "fails", "there, with stutters: it doesn't hold")
    # with no watts the limit is known all the same; only what kept it from the target isn't
    x = find(at(15, False, 2, w="none") + at(17, n=2, w="none"), limit=17)
    eq([says(x)[:3], [v["drew"] for v in x["limits"]]], [["stable", 17, 17], [None, None]])
    eq(says(find(at(15, False, 2, w="none"), limit=15)), ["short", None, None, None, None, "no_watts"], "more isn't asked for without knowing it's what's short")
    few = [{**r, "apu_n": 3} for r in at(15, False, 2)]
    eq([find(few, limit=15)["why"], find(few, limit=15)["limits"][0]["drew"]], ["no_watts", None])
    eq(says(find([], limit=17))[0], "nothing")


@test
def what_it_drew_isnt_its_limit():
    # allowed 17 and drew 9: what holds is 17, and nobody says 9 would do
    x = find(at(17, n=2, w=9), limit=17)
    eq([x["lowest_measured"], x["recommend"], x["next"], x["limits"][0]["drew"]], [17, 17, {"limit": 15, "why": "lower"}, 9])
    # with the same watts drawn under two limits, they're still two limits
    x = find(at(15, False, 2, w=14) + at(17, n=2, w=14), limit=17)
    eq([x["lowest_stable"], [(v["limit"], v["drew"]) for v in x["limits"]]], [17, [(15, 14), (17, 14)]])
    # it fell short with room to draw more: another limit isn't what it needs
    x = find(at(15, False, 2, w=9), limit=15)
    eq(says(x), ["short", None, None, None, None, "not_the_power"])
    eq(find(at(15, False, 2), limit=15)["next"], {"limit": 17, "why": "higher"})
    hot = [{**r, "temp": 96} for r in at(15, False, 2)]
    eq(find(hot, limit=15)["why"], "not_the_power", "at its thermal ceiling")
    # and a limit nobody knows isn't worked out from what it drew
    blind = at(17, n=2)
    for r in blind:
        r["ctx0"] = r["ctx1"] = {**r["ctx0"], "power": {"source": "steam", "limit": None}, "watts_on": 17}
    eq([says(find(blind, limit=17))[0], find(blind)["left_out"]], ["nothing", {"limit_unknown": 2}])


@test
def another_way_of_playing_is_another_search():
    base = at(15, False, 2)
    for k, v in {"target": 40, "screen": "external", "size": [1280, 720], "build": "2", "values": {**TOP, R: "1"}, "fg": "off"}.items():
        x = find(base + at(17, n=2, **{k: v}), limit=17)
        eq([x["state"], x["lowest_measured"], x["lowest_stable"], x["left_out"]], ["measured", 17, None, {"another_context": 2}], k)
    # in whose hands the power is now
    theirs = at(15, False, 2, source="helper") + at(17, n=2, source="helper")
    x = find(theirs, limit=17)
    eq([x["state"], x["recommend"], x["left_out"]], ["nothing", None, {"another_context": 4}])
    eq(find(base + at(17, n=2) + theirs[2:], limit=17)["lowest_stable"], 17)
    other = at(17, n=2)
    for r in other:
        r["ctx0"] = r["ctx1"] = {**r["ctx0"], "plugged": True}
    eq(find(base + other, limit=17)["lowest_stable"], None, "on the charger")
    # how it's played now is what counts, though nobody has played like that yet
    here = evidence.same_config(at(17, screen="external")[0])
    x = P.search(base + at(17, n=2), TWO, now(17), here)
    eq([x["state"], x["limits"], x["left_out"]], ["nothing", [], {"another_context": 4}])
    eq(P.search(base + at(17, n=2), TWO, now(17), evidence.same_config(at(25)[0]))["lowest_stable"], 17, "whatever limit it has now")
    # nobody knows at which resolution: it's told, and no margin is spent on it
    x = find(at(17, n=2, size=None), limit=17)
    eq(says(x), ["unverified", None, None, None, None, "resolution_unknown"])
    eq([(v["limit"], v["state"], v["met"]) for v in x["limits"]], [(17, "holds", 2)], "what was seen is told all the same")
    # by no way at all: neither to go down, nor to stay, nor to see it again
    for rows in (at(15, False, 2, size=None) + at(17, n=2, size=None), at(15, n=2, size=None), at(15, size=None), at(15, size=None) + at(15, False, size=None), at(15, False, 2, size=None), at(29, False, 2, size=None),
                 at(17, n=2, size=None) + at(15, size=None), at(15, n=2, size=None) + at(17, False, 2, size=None)):
        for limit in (7, 15, 17, 19, 29):
            x = find(rows, limit=limit)
            eq(says(x) + [x["highest_failed"]], ["unverified", None, None, None, None, "resolution_unknown", None])
            eq(sum(v["sessions"] for v in x["limits"]), len(rows))
    hidden = at(17, n=2)
    for r in hidden:
        r["ctx0"] = r["ctx1"] = {**r["ctx0"], "gfx": {"state": "opaque", "print": "x"}}
    eq(says(find(hidden, limit=17)), ["unverified", None, None, None, None, "graphics_unknown"], "nor on settings nobody can read")
    eq(says(find(hidden, limit=19)), ["unverified", None, None, None, None, "graphics_unknown"])


@test
def the_context_it_is_given_has_to_be_that_of_now():
    theirs, ours = at(17, n=2, source="panel", auto=False), at(17, n=2)
    for rows, cfg, who in ((theirs, theirs, "steam"), (ours, ours, "helper"), (theirs + ours, theirs, "steam"), (ours, ours, "panel")):
        x = P.search(rows, TWO, now(19, who), evidence.same_config(cfg[-1]))
        eq([x["state"], x["limits"], x["lowest_measured"], x["recommend"], x["next"]], ["nothing", [], None, None, None], who)
        eq(x["why"], None if who == "panel" else "context_mismatch")
    eq(P.search(ours, TWO, now(19), evidence.same_config(ours[-1]))["recommend"], 17)
    eq(P.search(theirs, TWO, now(19, "panel"), evidence.same_config(theirs[-1]))["lowest_measured"], 17, "it's told, and nothing is proposed")
    # with no limit of the game's yet, it's how it'd be played with one
    free = at(15)[0]
    free["ctx0"] = free["ctx1"] = {**free["ctx0"], "power": {"source": "steam", "limit": None}, "watts_on": 15}
    cfg = evidence.same_config(free)
    eq([cfg[evidence.PLUG + 1], P.search(ours, TWO, now(None), cfg)["recommend"]], ["steam: in force", 17])
    for bad in ([], [1], "x", {}, [None] * 14):
        eq([P.search(ours, TWO, now(19), bad)[k] for k in ("state", "why", "recommend")], ["nothing", "context_mismatch", None], str(bad))


@test
def what_isnt_clear_didnt_fall_short():
    def seq(limit, s):
        return [r for ok in s for r in at(limit, ok == "y")]
    for s in ("ynyny", "nynyn", "yynyn"):
        x = find(seq(29, s), limit=29)
        eq(says(x) + [x["limits"][0]["state"]], ["unconfirmed", None, None, None, None, "unclear", "unclear"], "at the most it takes, it isn't said it can't")
        for limit in (15, 17):
            eq(says(find(seq(17, s), limit=limit)), ["unconfirmed", None, None, None, None, "unclear"], "nor are more watts asked for")
        eq(says(find(at(15, False, 2) + seq(17, s), limit=17)), ["short", None, None, None, None, "unclear"], "with 15 short")
        eq(says(find(at(15, False, 2) + seq(17, s), limit=15)), ["short", None, None, None, {"limit": 17, "why": "higher"}, None], "from 15 it's 15 that asks for it: nobody stays where it falls short")
        eq(says(find(at(15, False, 2, w=8) + seq(17, s), limit=15))[4:], [None, "not_the_power"])
        x = find(at(15, False) + seq(17, s), limit=17)
        eq(says(x), ["unconfirmed", None, None, None, None, "unclear"], "nor sent down to one that fell short")
        # another that holds above isn't gone up to because of it
        x = find(at(15, n=5) + at(19, n=2) + seq(17, s), limit=17)
        eq(says(x), ["contradiction", None, None, None, None, "unclear"])
        eq(find(at(15, n=5) + at(19, n=2) + seq(17, s), limit=15)["recommend"], 15)
        x = find(at(19, n=2) + seq(17, s), limit=19)
        eq(says(x) + [x["highest_failed"]], ["measured", 19, None, 19, None, "unclear", None], "nor is 19 the least")


@test
def more_is_asked_for_only_if_they_agree_on_the_power():
    full, room, blind = {}, {"w": 8}, {"w": "none"}
    for one, two, cause, why in ((full, room, "they_differ", "cause_unclear"), (room, full, "they_differ", "cause_unclear"), (full, blind, "no_watts", "no_watts"), (blind, full, "no_watts", "no_watts"), (room, room, "gpu", "not_the_power"),
                                 (room, blind, "no_watts", "no_watts")):
        x = find(at(15, False, **one) + at(15, False, **two), limit=15)
        eq([says(x), x["limits"][0]["state"], x["limits"][0]["cause"], x["highest_failed"]], [["short", None, None, None, None, why], "fails", cause, 15], "that it fell short is known all the same")
    eq(find(at(15, False, 2), limit=15)["next"], {"limit": 17, "why": "higher"})
    eq(find(at(15, False, w=8) + at(15, False, 2), limit=15)["next"], {"limit": 17, "why": "higher"}, "the last two, that are the ones that say it")
    eq(find(at(15, False, w=8) + at(15, False) + at(17, n=2), limit=15)["lowest_stable"], 17, "and what's known to hold doesn't need a cause")
    # one alone asks for nothing more
    for limit in (7, 15):
        eq(find(at(15, False), limit=limit)["next"], {"limit": 15, "why": "confirm"})


@test
def what_changed_while_playing_isnt_one_limits():
    def with_(change, n=2):
        rows = at(17, n=n)
        for r in rows:
            change(r)
        x = find(rows, limit=17)
        return [x["state"], x["left_out"]]

    def power(**k):
        return lambda r: r.update(ctx1={**r["ctx1"], "power": {**r["ctx1"]["power"], **k}})

    def both(**k):
        def f(r):
            r["ctx0"] = r["ctx1"] = {**r["ctx0"], "power": {**r["ctx0"]["power"], **k}}
        return f
    for f, why in ((power(limit=15), "limit_not_fixed"), (lambda r: r.update(varied=["watts"]), "limit_not_fixed"), (lambda r: r.update(power_user=True), "player_changed"), (power(limit=None), "limit_unknown"),
                   (both(pending=True), "limit_pending"), (both(auto=True), "auto_tdp"), (power(auto=True), "auto_tdp"), (both(source="panel", auto=None), "auto_unknown"), (lambda r: r.update(varied=["target"]), "changed_while_played"),
                   (lambda r: r.update(mixed=True), "changed_while_played"), (lambda r: r.update(ctx1={**r["ctx1"], "plugged": True}), "context_unknown"), (lambda r: r.update(trial={"id": "t", "n": 1}), "controlled_trial"),
                   (lambda r: r.update(ctx1={**r["ctx1"], "version": "2"}), "changed_while_played"), (lambda r: r.update(id=I.opened(None, None, True)), "identity_in_doubt")):
        eq(with_(f), ["nothing", {why: 2}], why)


@test
def one_session_is_one():
    a, b = at(17, n=2)
    x = find([a, a, {**a, "ev": 1}], limit=17)
    eq([x["limits"][0]["state"], x["left_out"]], ["held_once", {"repeated": 2}], "three times the same isn't for sure")
    x = find([a, {**a, "fps": 1}, b], limit=17)
    eq([x["limits"][0]["state"], x["left_out"]], ["held_once", {"identity_conflict": 2}])


@test
def in_other_hands_nothing_is_proposed():
    rows = at(15, False, 2) + at(17, n=2)
    for k, why in (({"manual": True}, "manual"), ({"source": "panel"}, "external"), ({"source": "panel", "auto": None}, "auto_unknown"), ({"auto": True}, "auto_tdp"), ({"source": "panel", "auto": True}, "auto_tdp"),
                   ({"source": "none"}, "no_control"), ({"source": None}, "no_control"), ({"pending": True}, "limit_pending")):
        how = {"source": "panel", "auto": False} if k.get("source") == "panel" else {}
        for r, stable in ((at(15, False, 2, **how) + at(17, n=2, **how), 17), (at(17, n=2, **how), None), (at(15, False, 2, **how), None)):
            stable = stable if k.get("source", "steam") in ("steam", "panel", None) else None
            x = find(r, limit=17, **k)
            eq([x["blocked"], x["recommend"], x["next"], x["why"], x["lowest_stable"]], [why, None, None, None, stable], f"{k}: what's known is told, and nothing else")
    eq(P.search(rows, TWO, None)["blocked"], "no_control", "nor if nobody knows whose hands they are")
    # sessions played with Power Control's own limit are its, not those of the game's limit
    theirs = at(17, n=2, source="panel", auto=False)
    x = find(rows[:2] + theirs, limit=17, source="panel")
    eq([x["lowest_measured"], x["blocked"], x["left_out"]], [17, "external", {"another_context": 2}])


@test
def nothing_is_ever_said_without_reason():
    """Random histories: whatever comes out is backed by the sessions, looked at from outside."""
    rnd, states = random.Random(7), set()
    for _ in range(1500):
        steps = sorted(rnd.sample(range(5, 31), rnd.randint(1, 6)))
        rows, need = [], rnd.choice(steps)
        for _ in range(rnd.randint(0, 9)):
            s = rnd.choice(steps)
            rows += at(s, (s >= need) != (rnd.random() < 0.15), w=rnd.choice([None, None, 4, "none"]))
        limit = rnd.choice(steps)
        x = find(rows, steps, limit)
        states.add(x["state"])
        went = {s: [performance.verdict(r)["state"] == "met" for r in rows if r["ctx0"]["power"]["limit"] == s] for s in steps}
        low, stable, nxt = x["lowest_measured"], x["lowest_stable"], x["next"]
        if low is not None:
            near = went[low][-5:]
            assert near[-1] and (near[-2:] == [True, True] or 2 * sum(near) - len(near) >= 2), (went, x)
            over = [went[s] for s in steps if s > low and went[s][-1:] == [False]]
            assert not any(o[-2:] == [False, False] for o in over) and (not over or went[limit][-1:] != [False] or limit <= low), (went, x)
        if stable is not None:
            assert stable == low and went[steps[steps.index(stable) - 1]][-1] is False and went[steps[steps.index(stable) - 1]].count(False) >= 2, (went, x)
        eq(x["recommend"], low)
        if nxt:
            assert nxt["limit"] in steps and (nxt["why"] != "lower" or limit == low and nxt["limit"] == steps[steps.index(low) - 1] and went[nxt["limit"]] == []), (went, x)
            assert nxt["why"] != "higher" or not went[nxt["limit"]][-1:] == [True] or nxt["limit"] == limit, (went, x)
        assert (nxt is None) == (x["why"] is not None) or x["state"] == "nothing", x
    eq(states, {"nothing", "contradiction", "short", "out_of_reach", "unconfirmed", "measured", "stable"})


@test
def its_only_told_and_it_touches_nothing():
    src = (ROOT / "py_modules" / "advisor" / "powersearch.py").read_text()
    names = {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    eq(names, {"evidence", "gains", "identity", "performance", "proofs"})
    assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open" for n in ast.walk(ast.parse(src)))
    assert not any("powersearch" in p.read_text() for p in (ROOT / "py_modules" / "advisor").glob("*.py") if p.name not in ("powersearch.py", "proposals.py")), \
        "but the selector, that nobody calls (test_proposals.py)"
    eq([x for x in (ROOT / "main.py").read_text().split() if "powersearch." in x], ["(powersearch.told).", "powersearch.told([x"], "Measure tells what's known, and only that")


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
