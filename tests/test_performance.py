"""The performance verdict (py_modules/advisor/performance.py, plan block 01). Pure: made-up readings, no files, no games,
no processes. Usage: python3 tests/test_performance.py"""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import fpsprobe, performance as P  # noqa: E402

TESTS = []
TARGETS = (30, 40, 45, 60, 90, 120)


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def play(fps, low=None, n=10, start=240, step=30, source="gamescope", slept=0):
    """n readings from start. fps, low: a number or a list."""
    f = fps if isinstance(fps, list) else [fps] * n
    lo = low if isinstance(low, list) else [f[i] if low is None else low for i in range(len(f))]
    return [[f[i], lo[i], 8, start + i * step, source, slept] for i in range(len(f))]


def J(*a, target=60, **k):
    kw = {x: k.pop(x) for x in ("blocked", "cap") if x in k}
    return P.judge(play(*a, **k), target, **kw)


# ------------------------------------------------------------------ the plan's thresholds, at every target

@test
def the_numbers_for_60():
    eq([round(60 * x, 6) for x in (P.MEDIAN_PCT, P.READING_PCT, P.LOW_PCT)], [58.8, 57.0, 48.0])


@test
def the_median_at_its_exact_edge():
    for t in TARGETS:
        edge = t * 0.98
        eq(J(edge, t, target=t)["state"], "met", f"{t}: exactly 98 %")
        v = J(edge - 0.01, t, target=t)
        eq((v["state"], v["reasons"]), ("below", ["median"]), f"{t}: just under")
        eq((P.reached(edge, t), P.reached(edge - 0.01, t)), (True, False), str(t))


@test
def poor_readings_at_their_exact_edge():
    for t in TARGETS:
        ok, bad = t * 0.95, t * 0.95 - 0.01
        v = J([t] * 9 + [ok], t, target=t)
        eq((v["state"], v["poor"]), ("met", 0.0), f"{t}: a reading at exactly 95 % isn't poor")
        v = J([t] * 9 + [bad], t, target=t)
        eq((v["state"], v["poor"]), ("met", 0.1), f"{t}: exactly 90 % good")
        v = J([t] * 17 + [bad] * 2, t, target=t)
        eq((v["state"], v["reasons"]), ("unstable", ["readings"]), f"{t}: 17 of 19 is under 90 %")
        v = J([t] * 3 + [bad] * 2, t, target=t)
        eq((v["state"], v["reasons"]), ("unstable", ["readings"]), f"{t}: two of five")


@test
def lows_at_their_exact_edge():
    for t in TARGETS:
        eq(J(t, t * 0.80, target=t)["state"], "met", f"{t}: exactly 80 %")
        v = J(t, t * 0.80 - 0.01, target=t)
        eq((v["state"], v["reasons"], v["stable"]), ("unstable", ["lows"], False), f"{t}: under")
        one = [t] * 9 + [t * 0.3]
        eq(J(t, one, target=t)["state"], "met", f"{t}: ten readings: one bad low is under the 10th percentile")
        eq(J(t, one[2:] + one[-1:], n=9, target=t)["state"], "unstable", f"{t}: nine, two of them bad")


@test
def coverage_at_its_exact_edge():
    eq(J(60, n=5)["state"], "met", "five readings over two minutes")
    v = J(60, n=4, step=60)
    eq((v["state"], v["reasons"], v["fps"]), ("unknown", ["few_readings"], 60), "four: kept as information")
    v = J(60, n=5, step=29)
    eq((v["state"], v["reasons"]), ("unknown", ["short_span"]), "five over 116 s")
    eq(P.judge(play(60, n=9, start=0), 60)["reasons"], ["few_readings"], "one reading at 240 s: the warm-up never fills in")
    v = P.judge(play(60, n=20, start=0), 60)
    eq((v["n"], v["left_out"]), (12, {"warmup": 8}), "240 s itself counts")


@test
def one_bad_moment_in_a_short_session_tells_neither_way():
    """A loading screen: it can't prove the game smooth, nor take back what was working."""
    for n in range(5, 10):
        for f, lo in (([20] + [60] * (n - 1), None), (60, [20] + [60] * (n - 1)), ([20] + [60] * (n - 1), [5] + [60] * (n - 1))):
            v = J(f, lo, n=n)
            eq((v["state"], v["stable"], v["reasons"]), ("unknown", None, ["one_dip"]), f"{n} readings")
        eq(J([20, 20] + [60] * (n - 2))["state"], "unstable", f"{n}: two aren't a moment")
        eq(J([60] * n, [20, 60] + [20] + [60] * (n - 3))["state"], "unstable", f"{n}: two lows")
    eq(J([20] + [60] * 9)["state"], "met", "ten: the percentages can tell")
    eq(J([20] * 1 + [50] * 5)["state"], "below", "a miss stays a miss")


@test
def nothing_and_nonsense():
    for raw in (None, [], [[]], [None], [[None, None, None, None]], ["x"], [[60, 60, 8]]):
        v = P.judge(raw, 60)
        eq((v["state"], v["fps"], v["stable"]), ("unknown", None, None), repr(raw))
    for t in (None, 0, -5, "60", float("nan"), True):
        v = P.judge(play(60), t)
        eq((v["state"], v["reasons"], v["fps"]), ("unknown", ["no_target"], 60), repr(t))
        eq(P.reached(60, t), None, repr(t))
    v = P.judge(play([60, 0, None, float("nan"), 60, 60, 60, 60, -3, 60], 55), 60)
    eq((v["n"], v["left_out"]), (6, {"invalid": 4}), "empty readings are left out, not counted as zero FPS")
    eq((P.reached(None, 60), P.live_dip([], 60), P.live_dip(None, 60), P.live_dip([50] * 6, None)), (None,) * 4)


# ------------------------------------------------------------------ sources and units

@test
def another_reader_leaves_stability_unknown():
    for s in ("panel", None, "other"):
        v = J(60, 60, source=s)
        eq((v["state"], v["stable"], v["low"], v["reasons"]), ("reached", None, None, ["lows_unknown"]), str(s))
        eq(J(60, 20, source=s)["state"], "reached", "its lows aren't judged either way")
        eq(J([60] * 5 + [40] * 3, source=s)["state"], "unstable", "poor readings are poor whoever reads them")
        eq(J(50, source=s)["state"], "below", "and a miss is a miss")
    old = [[60, 55, 8, 240 + 30 * i] for i in range(8)]  # as readings were kept before
    eq(P.judge(old, 60)["state"], "reached", "from before the source was noted")
    eq(J(60, [55] * 9 + [None])["state"], "reached", "a reading without its low: not comparable")


@test
def two_readers_never_make_one_figure():
    two = lambda a, b, **k: P.judge(a + b, 60, **k)
    late = lambda f, lo, n, at=450: play(f, lo, n=n, start=at, source="panel")
    v = two(play(60, 58, n=5), late(32, 24, 10, 390))  # the owner's review of #82, as reproduced
    eq((v["state"], v["reasons"], v["fps"], v["stable"]), ("unknown", ["sources_disagree"], 60, None))
    v = two(play(60, 55, n=6), late(30, 10, 8))
    eq(v["reasons"], ["sources_disagree"])
    v = two(play(60, 55, n=6), late(60, 10, 8))
    eq((v["state"], v["source"], v["n"], v["low"], v["left_out"]), ("met", "gamescope", 6, 55, {"source": 8}),
       "they agree; the other's lows are never looked at")
    eq(two(play(40, 30, n=6), late(60, 60, 8))["state"], "unknown", "a miss the other doesn't see isn't one either")
    eq(two(play(40, 30, n=6), late(41, 60, 8))["state"], "below", "both see it")
    eq(two(play(60, 55, n=12), late(20, 5, 1, 630))["state"], "met", "one odd reading of thirteen")
    eq(two(play(60, 55, n=12), late(20, 5, 2, 630))["state"], "unknown", "two: over a tenth of the session")
    eq(two(play(60, 55, n=40), late(20, 5, 5, 1470))["state"], "unknown", "few of many, but enough to be believed by themselves")
    v = two(play(60, 55, n=3), late(60, 55, 8))
    eq((v["state"], v["source"], v["n"]), ("reached", "panel", 8), "too few of the comparable ones")
    v = two(play(60, 55, n=3), late(60, 55, 4))
    eq(v["reasons"], ["few_readings"], "neither covers enough")
    eq(two(play(60, 55, n=6), late(30, 10, 8), blocked="mixed")["reasons"], ["mixed"])


# ------------------------------------------------------------------ what can't be about one configuration

@test
def a_change_while_playing_concludes_nothing():
    for why in ("mixed", "changed:power", "changed:unknown"):
        for fps in (60, 40):
            v = J(fps, blocked=why)
            eq((v["state"], v["reasons"], v["fps"], v["stable"]), ("unknown", [why], fps, None), why)


@test
def sleeping_in_the_middle():
    a, b = play(60, 55, n=4), play(60, 55, n=8, start=360, slept=600)
    b[0][0] = b[1][0] = 12.0  # waking up
    v = P.judge(a + b, 60)
    eq((v["state"], v["n"], v["left_out"]), ("met", 10, {"resume": 2}), "the minute after waking is left out")
    v = P.judge(a[:2] + b[:3], 60)
    eq((v["state"], v["reasons"]), ("unknown", ["few_readings"]), "without enough around it: nothing")
    j = play(60, 55, n=8)
    for i, x in enumerate(j):
        x[5] = i * 0.5
    eq(P.judge(j, 60)["left_out"], {}, "clocks that drift a little didn't sleep")


@test
def a_lower_fps_limit_is_said():
    v = J(40, cap=40)
    eq((v["state"], v["reasons"]), ("below", ["median", "readings", "lows", "fps_limit"]))
    eq(J(40, cap=60)["reasons"], ["median", "readings", "lows"])
    eq((J(60, cap=60)["reasons"], J(60, cap=0)["reasons"], J(40, cap=None)["reasons"]), ([], [], ["median", "readings", "lows"]))


# ------------------------------------------------------------------ the plan's table

@test
def the_plan_s_cases():
    v = J(55, 50)
    eq((v["state"], v["stable"]), ("below", False), "55 of 60")
    v = J(60, 28)
    eq((v["state"], v["reasons"]), ("unstable", ["lows"]), "60 FPS, repeated lows of 28")
    v = J(59.9, 53.3)
    eq((v["state"], v["stable"], v["low"]), ("met", True, 53.3), "59.9 with lows of 53.3")
    eq(P.summary([v]), {"state": "met", "n": 1, "met": 1, "unstable": 0, "below": 0}, "one session isn't a verification")
    eq(P.summary([v, v])["state"], "verified", "two are")
    eq(P.judge(play(60, n=6, start=30), 60)["state"], "unknown", "only menus")


@test
def a_failed_median_is_a_miss_whatever_else_is_missing():
    v = J(50, source="panel")
    eq((v["state"], v["reasons"]), ("below", ["median", "readings", "lows_unknown"]))


# ------------------------------------------------------------------ several sessions

@test
def sessions_together():
    m, u, b, r, x = ({"state": s} for s in ("met", "unstable", "below", "reached", "unknown"))
    for vs, want in (([], "unknown"), ([x], "unknown"), ([m], "met"), ([m, m], "verified"), ([m, x, m], "verified"),
                     ([m, m, u], "unstable"), ([m, m, b], "below"), ([m, u, m], "met"), ([b, m, m], "verified"),
                     ([r, r], "reached"), ([m, r], "reached"), ([u, u, u], "unstable")):
        eq(P.summary(vs)["state"], want, str([v["state"] for v in vs]))
    eq(P.summary([m, x, u, b])["n"], 3)


@test
def sessions_from_before():
    eq(P.verdict({"fps": 59, "target": 60}), {"state": "reached", "reasons": ["lows_unknown"], "stable": None})
    eq(P.verdict({"fps": 55, "target": 60})["state"], "below")
    eq(P.verdict({"fps": 59}, 60)["state"], "reached")
    for rec in ({}, {"fps": 60}, {"fps": 60, "target": 60, "mixed": True}, {"fps": None, "target": 60}):
        eq(P.verdict(rec)["state"], "unknown", str(rec))
    p = J(60)
    eq(P.verdict({"fps": 1, "target": 60, "perf": p}), p, "its own, when it has one")
    eq(P.verdict({"fps": 60, "target": 60, "perf": {"state": "odd"}})["state"], "reached", "a damaged one: as if it had none")
    eq(P.summary([P.verdict({"fps": 60, "target": 60})] * 4)["state"], "reached", "old sessions never verify")


# ------------------------------------------------------------------ the probable cause, apart

@test
def causes():
    C = lambda gpu, w=8, limit=15, hi=30, **k: P.cause({"gpu": gpu, "w": w, **k}, limit, hi)
    eq([C(95), C(85), C(84.9), C(60), C(None)], ["gpu", "gpu", "pending", "pending", "none"])
    eq([C(60, 13.5), C(60, 13.4), C(95, 15), C(None, 15)], ["power", "pending", "power", "power"])
    eq(C(95, 30, 30), "gpu", "no more power to give")
    eq((C(95, 15, temp=94), C(60, 15, temp=95), C(95, 15, temp=93.9)), ("gpu", "pending", "power"),
       "at its thermal ceiling more power isn't the answer")
    eq((C(60, None), C(60, 15, None), C(60, 15, 15, None)), ("pending",) * 3, "without its readings, no power")
    names = {C(g, w) for g in (0, 50, 84, 85, 99, None) for w in (None, 0, 14, 15, 30)}
    assert names <= {"power", "gpu", "pending", "none"}, names
    assert "cpu" not in names, "nothing here can say it's the processor"


# ------------------------------------------------------------------ the warning while playing

@test
def the_live_warning_is_its_own_thing():
    eq(P.live_dip([50] * 6, 60), 50)
    eq((P.live_dip([50] * 5, 60), P.live_dip([54] * 6, 60)), (None, None), "five aren't enough; 90 % isn't a dip")
    eq(P.live_dip([20, 60, 60, 60, 60, 60], 60), None, "one bad moment")
    eq(round(P.live_dip([50, 50, 50, 50, 60, 60], 60), 1), 53.3, "four of six")
    eq(P.live_dip([53.9] * 4 + [60, 60], 60), None, "four, but the average holds")
    eq(P.live_dip([60] * 20 + [40] * 6, 60), 40, "only the last ones")
    eq(J([60] * 14 + [50] * 1, 60)["state"], "met", "and a dip doesn't sink a session that holds")


@test
def the_reader_s_half_seconds():
    """fpsprobe.py: whole half-seconds only; what's left at the end isn't one."""
    ms = 1_000_000
    even = [(i / 60, 1e9 / 60) for i in range(241)]
    eq((len(fpsprobe.windows_of(even)), set(fpsprobe.windows_of(even))), (8, {60.0}), "4 s at 60")
    tail = even + [(even[-1][0] + 0.2, 200 * ms)]  # one long frame after the last whole one
    eq(min(fpsprobe.windows_of(tail)), 60.0, "a lone slow frame at the end isn't the slowest half-second")
    stall = [(t + (0.25 if t > 2 else 0), 266 * ms if 2 < t < 2.02 else ft) for t, ft in even]
    assert min(fpsprobe.windows_of(stall)) < 45, "a real stall in the middle is"
    for s in (1.0, 2.6):  # frozen: nothing arrives for a while, then one frame that took all of it
        cut = [x for x in even if not 1 < x[0] <= 1 + s] + [(1 + s, s * 1e9)]
        w = fpsprobe.windows_of(sorted(cut))
        eq((len(w), min(w) < 5, sum(1 for x in w if x < 48) >= 2 * s - 1), (8, True, True), f"a {s} s freeze is all there: {w}")
    for at in (1.5, 2.0, 3.0):  # and one that's still on when it stops looking
        w = fpsprobe.windows_of([x for x in even if x[0] < at], 4.02)
        eq((len(w), sum(1 for x in w if x < 48) >= 2 * (4 - at) - 1), (8, True), f"frozen from {at} s: {w}")
    eq(len(fpsprobe.windows_of(even, 4.3)), 8, "the wait for the last answer isn't a freeze")
    eq((fpsprobe.windows_of([]), fpsprobe.windows_of(even[:5])), ([], []))


def run():
    bad = 0
    for f in TESTS:
        try:
            f()
            print(f"ok    {f.__name__}")
        except Exception:
            bad += 1
            print(f"FAIL  {f.__name__}")
            traceback.print_exc()
    print(f"\n{len(TESTS) - bad}/{len(TESTS)} passed")
    return bad


if __name__ == "__main__":
    sys.exit(1 if run() else 0)
