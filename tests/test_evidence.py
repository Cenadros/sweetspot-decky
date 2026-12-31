"""What a session is evidence for (py_modules/advisor/evidence.py, plan block U2). Pure: no files, no devices."""

import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import evidence as E  # noqa: E402
from advisor import learn, performance, trial  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


FL40 = {"value": 40, "source": "confirmed"}
CTX = {"goal": "bateria", "target": 40, "fps_limit": FL40, "plugged": False,
       "power": {"source": "steam", "limit": 15, "pending": False},
       "gfx": {"state": "confirmed", "print": "abc", "at_goal": True},
       "where": {"device": "ally-x", "screen": "own", "size": [1920, 1080]}, "version": "1"}


def rec(**kw):
    r = {"min": 12, "fps": 40, "fps_n": 12, "w": 12.0, "apu_n": 40, "target": 40, "at": "2026-12-21 10:00",
         "build": "1", "ctx0": dict(CTX), "ctx1": dict(CTX)}
    for k, v in kw.items():
        if k.startswith("ctx_"):  # change the context: ctx_both_power=..., ctx_end_power=...
            _, where, key = k.split("_", 2)
            for c in (("ctx0", "ctx1") if where == "both" else ("ctx1",)):
                r[c] = {**r[c], key: v}
        else:
            r[k] = v
    if "build" in kw:  # (played with that version from start to end)
        for c in ("ctx0", "ctx1"):
            r[c] = {**r[c], "version": kw["build"]} if r[c] else r[c]
    return r


@test
def a_good_session_is_evidence_for_all_three():
    a = E.assess(rec())
    eq((a["fps"]["ok"], a["power"]["ok"], a["power"]["confidence"], a["graphics"]["ok"]), (True, True, "high", True))


@test
def fps_only_is_history_not_energy():
    a = E.assess(rec(w=None, apu_n=0))
    eq((a["observation"], a["fps"]["ok"], a["power"]["why"]), (True, True, "no_watts"))


@test
def each_reason_on_its_own():
    eq(E.fps_ok(rec(mixed=True)), (False, "mixed"))
    eq(E.fps_ok(rec(min=3)), (False, "short"))
    eq(E.fps_ok(rec(target=None)), (False, "no_target"))
    eq(E.power_ok(rec(apu_n=4))[1], "coverage")
    eq(E.power_ok(rec(ctx_end_power={"source": "steam", "limit": 13, "pending": False}))[1], "changed:power")
    eq(E.power_ok(rec(ctx_end_plugged=True))[1], "changed:plugged")
    eq(E.power_ok(rec(ctx_both_power={"source": "steam", "limit": None, "pending": True}))[1], "limit_pending")
    eq(E.power_ok(rec(ctx_both_power={"source": "panel", "limit": 15, "auto": True}))[1], "auto_tdp")
    eq(E.power_ok(rec(ctx_both_power={"source": "none", "limit": None}))[1], "limit_unknown")
    eq(E.power_ok(rec(power_user=True))[1], "player_changed")
    eq(E.power_ok(rec(ctx0=None))[1], "changed:unknown", "no context at the start: never assumed the same")


@test
def opaque_graphics_need_a_confirmed_trial():
    opaque = {"state": "opaque", "print": "f00"}
    eq(E.power_ok(rec(ctx_both_gfx=opaque))[1], "graphics_unknown")
    eq(E.power_ok(rec(ctx_both_gfx=opaque, trial={"scene": "Harbour", "confirmed": False}))[1], "graphics_unknown")
    eq(E.power_ok(rec(ctx_both_gfx=opaque, trial={"scene": "Harbour", "confirmed": True})), (True, None, "low"))
    eq(E.graphics_ok(rec(ctx_both_gfx=opaque, trial={"scene": "Harbour", "confirmed": True}))[1],
       "graphics_unconfirmed", "a trial never makes graphics learnable")
    eq(E.graphics_ok(rec(ctx_both_gfx={"state": "confirmed", "print": "x", "at_goal": False}))[1], "not_at_goal")
    eq(E.power_ok(rec(ctx_end_gfx={"state": "confirmed", "print": "changed", "at_goal": True}))[1], "changed:gfx")


@test
def graphics_learning_ignores_what_doesnt_touch_graphics():
    """Second review: plugging in or Panel de Control's limit moving mid-session loses the energy comparison only."""
    r = rec(ctx_end_plugged=True)
    eq((E.graphics_ok(r), E.power_ok(r)[1]), ((True, None), "changed:plugged"))
    r = rec(ctx_end_power={"source": "panel", "limit": 18, "auto": True})
    eq((E.graphics_ok(r), E.power_ok(r)[1]), ((True, None), "changed:power"))
    eq(E.graphics_ok(rec(ctx_end_fps_limit={"value": 60, "source": "confirmed"}))[1], "changed:fps_limit")


@test
def a_change_undone_before_the_close_still_counts():
    """Codex review of #73 (3f56b3e): start and close alike, but noted as changed while playing."""
    r = rec(varied=["plugged"])
    eq((E.graphics_ok(r), E.power_ok(r)[1]), ((True, None), "changed:plugged"))
    eq(E.power_ok(rec(varied=["watts"]))[1], "changed:power")
    eq(E.power_ok(rec(varied=["panel"]))[1], "changed:power")
    eq(E.graphics_ok(rec(varied=["fps_limit"]))[1], "changed:fps_limit")


@test
def a_pending_fps_limit_is_never_evidence():
    pend = {"value": None, "source": "pending"}
    r = rec(ctx_both_fps_limit=pend)
    eq((E.graphics_ok(r)[1], E.power_ok(r)[1]), ("fps_limit_pending", "fps_limit_pending"))
    for src in ("saved", "unverified"):  # a shortcut's saved limit, an older version's: kept, with where from
        eq(E.graphics_ok(rec(ctx_both_fps_limit={"value": 40, "source": src})), (True, None), src)


@test
def comparison_is_traceable_and_abstains_on_doubt():
    a, b = rec(at="A"), rec(at="B", w=11.0, fps=40.5)
    c = E.compare(a, b)
    eq((c["comparable"], c["confidence"], c["delta_w"], c["delta_fps"], c["trace"]["a"], c["trace"]["b"]),
       (True, "high", -1.0, 0.5, "A", "B"))
    eq(c["reached"], [None, None], "at the target, and nothing says how smoothly")
    met = {"perf": {"state": "met"}}
    eq(E.compare({**a, **met}, {**b, "perf": {"state": "below"}})["reached"], [True, False])
    c = E.compare(a, rec(at="B", ctx_both_target=60, ctx_both_fps_limit={"value": 60, "source": "confirmed"},
                         target=60))
    assert not c["comparable"] and "differs:target" in c["why"], c
    c = E.compare(a, rec(at="B", build="2"))
    assert not c["comparable"] and "differs:build" in c["why"], c
    c = E.compare(a, rec(at="B", apu_n=2))
    eq(c["why"], ["b:coverage"])
    assert "delta_w" not in c, "nothing measured is reported when it can't be compared"
    t = {"scene": "Harbour", "confirmed": True}
    o = {"state": "opaque", "print": "f"}
    c = E.compare(rec(ctx_both_gfx=o, trial=t), rec(ctx_both_gfx=o, trial={"scene": "Forest", "confirmed": True}))
    assert not c["comparable"] and "differs:graphics" in c["why"], c
    eq(E.compare(rec(ctx_both_gfx=o, trial=t), rec(ctx_both_gfx=o, trial=t))["confidence"], "low")


@test
def fifty_five_of_sixty_never_saves_power():
    k = learn.classify({"fps": 55, "gpu": 60, "w": 14.5}, 60, 15, 30)
    eq(k, "near")
    ctx = dict(limit=15, min_w=8, max_w=30, step_w=1, rows=[{"key": "shadows", "category": "shadows"}],
               priority="bateria")
    eq(learn.decide([k, k], ctx), None)
    eq(learn.decide([k, k, k], ctx), None, "nor settles: it never reached its target")
    eq(learn.classify({"fps": 58.8, "gpu": 60, "w": 14.5}, 60, 15, 30), "reached", "98 %, its stability not known")
    eq(learn.classify({"fps": 58.7, "gpu": 60, "w": 14.5}, 60, 15, 30), "near", "just under")



@test
def reached_is_apart_from_a_valid_measurement():
    eq(E.REACHED_PCT, 98)
    eq((E.reached(59, 60), E.reached(58, 60), E.reached(None, 60), E.reached(40, None)), (True, False, None, None))
    a = E.assess(rec(fps=36))  # a valid measurement that didn't reach its target
    eq((a["fps"]["ok"], E.reached(36, 40)), (True, False))


def _pw(limit):
    return {"source": "steam", "limit": limit, "pending": False}


@test
def observed_links_each_comparison_to_its_own_two_sessions():
    s = [rec(at="2026-12-20 17:00", w=15.1, fps=40, low=35, ctx_both_power=_pw(15)),
         rec(at="2026-12-20 19:00", w=13.9, fps=39, low=33, ctx_both_power=_pw(13)),
         rec(at="2026-12-21 10:00", w=15.0, fps=40, ctx_both_power=_pw(15)),
         rec(at="2026-12-21 12:00", w=12.0, fps=40, ctx_both_power=_pw(12), ctx_end_plugged=True)]
    o = E.observed(s)
    # newest pair first; the plugged session isn't comparable; a session already shown isn't paired again
    eq([(c["trace"]["a"], c["trace"]["b"]) for c in o], [("2026-12-20 19:00", "2026-12-21 10:00")])
    eq(o[0]["sids"], [E.sid(s[1]), E.sid(s[2])], "each comparison names its own two sessions")
    c = o[0]
    eq((c["limit"], c["w"], c["fps"], c["low"], c["delta_w"], c["pct_w"], c["confidence"]),
       ([13, 15], [13.9, 15.0], [39, 40], [33, None], 1.1, 8, "high"))
    two = E.observed(s[:2])  # the two sessions alone: their own comparison, with its numbers
    eq((two[0]["trace"]["a"], two[0]["trace"]["b"], two[0]["delta_w"], two[0]["pct_w"]),
       ("2026-12-20 17:00", "2026-12-20 19:00", -1.2, -8))


@test
def lows_the_verdict_could_not_use_are_not_told():
    ok_ = {"state": "met", "low": 35, "left_out": {}}
    for perf, want in ((None, 35), (ok_, 35), ({**ok_, "left_out": {"warmup": 3}}, 35), ({**ok_, "state": "unstable"}, 35),
                       ({**ok_, "state": "reached", "low": None}, None), ({**ok_, "left_out": {"source": 8}}, None),
                       ({"state": "unknown", "reasons": []}, None), ({**ok_, "left_out": "?"}, 35)):
        r = rec(low=35, perf=perf)
        eq((E.lows(r), r["low"]), (want, 35), repr(perf))
    a = rec(at="2026-12-20 17:00", w=15.1, low=35, perf=ok_, ctx_both_power=_pw(15))
    b = rec(at="2026-12-20 19:00", w=13.9, low=20, perf={**ok_, "state": "reached", "low": None}, ctx_both_power=_pw(13))
    c = E.compare(a, b)
    eq((c["comparable"], c["low"], E.observed([a, b])[0]["low"]), (True, [35, None], [35, None]))


@test
def a_guided_comparison_cut_to_its_window_does_not_bring_them_back():
    """Readings at 60 FPS every 10 s from the warm-up on. The window's lows come from the readings themselves, whoever took them."""
    def played(n, limit, low, source, late=None):
        fps = [[60, low if late is None or i < 60 else late, 8, 240 + 10 * i, source, 0] for i in range(60 if late is None else 90)]
        end = 240 + 10 * len(fps)
        win = trial.window(fps, [[240 + 10 * i, limit - 1.0] for i in range(len(fps))], 240, end)
        f = E._first(win, win["min"])
        ctx = {**CTX, "target": 60, "fps_limit": {"value": 60, "source": "confirmed"}, "power": _pw(limit)}
        r = rec(at=f"2026-12-20 1{n}:00", min=win["min"], target=60, **f, ctx0=ctx, ctx1=ctx, trial={"id": "t", "n": n, "ok": True}, win=win)
        r["perf"] = performance.judge(fps, 60)
        return r
    first = played(1, 15, 54, "gamescope")
    for source, low, judged, told in (("panel", 12, None, None), ("gamescope", 54, 54, 54), ("gamescope", 12, 12, 12)):
        b = played(2, 13, low, source)
        was = json.dumps([first, b])
        ids = E.sids([first, b])
        eq((b["perf"]["low"], E._first(b["win"], 10)["low"]), (judged, low), f"{source} {low}: the window keeps what was read")
        c = E.compare(first, b, provisional=True)
        eq((c["comparable"], c["trace"].get("window_min"), c["low"]), (True, 10, [54, told]), f"{source} {low}: what the guided comparison gives")
        eq(E.compare(b, first)["low"], [told, 54], f"{source} {low}: the other way round")
        eq([x["low"] for x in E.observed([first, b])], [[54, told]], f"{source} {low}: and Measure")
        eq((json.dumps([first, b]), E.sids([first, b])), (was, ids), "records and identities as they were")
    longer = played(1, 15, 54, "gamescope", late=30)  # 15 minutes: worse after the tenth
    eq((longer["low"], longer["perf"]["low"]), (30, 30))
    for source, low, told in (("gamescope", 54, 54), ("gamescope", 12, 12), ("panel", 12, None)):
        b = played(2, 13, low, source)
        was = json.dumps([longer, b])
        for x, y, want in ((longer, b, [54, told]), (b, longer, [told, 54])):
            eq((E.compare(x, y)["low"], [c["low"] for c in E.observed([x, y])]), (want, [want]), f"{source} {low}: the window's own, never the whole session's in its place, and Measure the same")
        eq(json.dumps([longer, b]), was)


@test
def a_window_with_readings_left_out_does_not_tell_its_lows():
    """It slept half way: the minute after waking isn't judged, but the window has it, and doesn't say which readings those were."""
    def played(n, limit, awake=54, asleep=0, source="gamescope", fps_awake=60):
        fps = [[fps_awake if 420 <= t < 480 else 60, awake if 420 <= t < 480 else 54, 8, t, source, asleep if t >= 420 else 0] for t in range(240, 840, 10)]
        # (as windows were saved before: with every reading, and no word of the sleep)
        win = trial.window([[x[0] or 1, *x[1:4]] for x in fps], [[t, limit - 1.0] for t in range(240, 840, 10)], 240, 840)
        ctx = {**CTX, "target": 60, "fps_limit": {"value": 60, "source": "confirmed"}, "power": _pw(limit)}
        r = rec(at=f"2026-12-20 1{n}:00", min=10, target=60, **E._first(win, 10), ctx0=ctx, ctx1=ctx, trial={"id": "t", "n": n, "ok": True}, win=win)
        return {**r, "perf": performance.judge(fps, 60)}
    first = played(1, 15)
    for what, b, left, low, told in (("slept", played(2, 13, 12, 120), {"resume": 6}, 12, None), ("slept, and nothing to be seen", played(2, 13, 54, 120), {"resume": 6}, 54, None),
                                     ("awake", played(2, 13, 12), {}, 12, 12), ("awake and smooth", played(2, 13), {}, 54, 54), ("no FPS", played(2, 13, 12, fps_awake=0), {"invalid": 6}, 12, None)):
        was, ids = json.dumps([first, b]), E.sids([first, b])
        eq((b["perf"]["left_out"], b["low"], b["perf"]["state"]), (left, low, "met"), what)
        c = E.compare(first, b, provisional=True)
        eq((c["comparable"], c["low"], E.lows(b), E.observed([first, b])[0]["low"]), (True, [54, told], told, [54, told]), what)
        eq((json.dumps([first, b]), E.sids([first, b])), (was, ids), what + ": the record as it was")
    # one that isn't cut to a window was noted without them already: its own is the one judged, and it's told
    whole = {k: v for k, v in played(2, 13, 12, 120).items() if k not in ("win", "trial")}
    eq((E.lows({**whole, "low": 54}), E.lows({**whole, "low": 12})), (54, None))
    # what's known of a guided one without its window (the diagnosis doesn't read it) goes the same way; a trial with no id, or that can't be read, is nobody's
    eq([E.lows({**whole, "low": 54, "trial": x}) for x in ({"id": "t", "n": 2}, {"scene": "Harbour"}, None, "?")], [None, 54, 54, 54])
    eq(E.lows({**whole, "low": 54, "win": played(2, 13)["win"]}), None, "nor one with a window and no id")


@test
def the_share_of_watts_is_of_the_minutes_compared():
    def guided(n, limit, watts):
        win = {"min": len(watts), "b": [[40, 35, w, 2, 12] for w in watts]}
        return rec(at=f"2026-12-20 1{n}:00", **E._first(win, len(watts)), ctx_both_power=_pw(limit), trial={"id": "t", "n": n, "ok": True}, win=win)
    b = guided(2, 13, [12] * 10)
    for tail in ([], [2] * 10, [8] * 10, [14] * 10, [20] * 10):  # what was played past the ten minutes of the other one isn't compared
        a = guided(1, 15, [14] * 10 + tail)
        was = json.dumps([a, b])
        for x, y, w, pct in ((a, b, [14, 12], -14), (b, a, [12, 14], 17)):
            c = E.observed([x, y])[0]
            eq((c["w"], c["delta_w"], c["pct_w"]), (w, w[1] - w[0], pct), f"{tail[:1]}")
        eq(json.dumps([a, b]), was)
    plain = [rec(at="2026-12-20 17:00", w=14.0, ctx_both_power=_pw(15)), rec(at="2026-12-20 19:00", w=12.0, ctx_both_power=_pw(13))]
    eq([E.observed(x)[0]["pct_w"] for x in (plain, plain[::-1])], [-14, 17], "not guided: its own watts")
    eq([E.observed(x)[0]["pct_w"] for x in ([{**plain[0], "w": 0}, plain[1]], [guided(1, 15, [0] * 10 + [9] * 10), b])], [None, None], "none to share")


@test
def two_sessions_in_the_same_minute_stay_apart():
    a = rec(at="2026-12-21 13:39", w=15.0, ctx_both_power=_pw(15))
    b = rec(at="2026-12-21 13:39", w=12.0, ctx_both_power=_pw(12))
    assert E.sid(a) != E.sid(b)
    o = E.observed([a, b])
    eq(o[0]["sids"], [E.sid(a), E.sid(b)])
    eq(E.sids([a, dict(a), b]), [E.sid(a), E.sid(a) + "#1", E.sid(b)], "identical records by their order")


@test
def observed_never_pairs_equal_limits_or_other_contexts():
    same = [rec(at="2026-12-20 17:00", ctx_both_power=_pw(15)), rec(at="2026-12-20 19:00", ctx_both_power=_pw(15))]
    eq(E.observed(same), [], "the same limit isn't a difference")
    other = [rec(at="2026-12-20 17:00", ctx_both_power=_pw(15)),
             rec(at="2026-12-20 19:00", ctx_both_power=_pw(13), build="2")]
    eq(E.observed(other), [], "another build")
    opaque = [rec(at="2026-12-20 17:00", ctx_both_power=_pw(15), ctx_both_gfx={"state": "opaque"}),
              rec(at="2026-12-20 19:00", ctx_both_power=_pw(13), ctx_both_gfx={"state": "opaque"})]
    eq(E.observed(opaque), [], "graphics unknown, no trial")


@test
def regression_key_only_for_steady_known_contexts():
    k = E.regression_key(rec())
    assert k and k[0] == "ctx", k
    eq(E.regression_key(rec(w=None, apu_n=0)), k, "watts aren't needed")
    eq(E.regression_key({"fps": 40, "min": 15}), ("legacy",), "older sessions only among themselves")
    for name, r in (("varied", rec(varied=["watts"])), ("mixed", rec(mixed=True)), ("player", rec(power_user=True)),
                    ("changed", rec(ctx_end_plugged=True)),
                    ("pending", rec(ctx_both_power={"source": "steam", "limit": 15, "pending": True})),
                    ("auto", rec(ctx_both_power={"source": "panel", "limit": 15, "auto": True})),
                    ("auto_unknown", rec(ctx_both_power={"source": "panel", "limit": 15})),
                    ("fps_pending", rec(ctx_both_fps_limit={"value": 40, "source": "pending"}))):
        eq(E.regression_key(r), None, name)
    assert E.regression_key(rec(ctx_both_fps_limit={"value": 30, "source": "confirmed"})) != k, "another FPS limit"
    assert E.regression_key(rec(ctx_both_gfx={"state": "confirmed", "print": "zz", "at_goal": True})) != k

@test
def the_same_way_of_playing_must_be_known():
    pw = lambda **k: {"ctx_both_power": k}
    k = E.same_config
    assert k(rec()) == k(rec(at="x", fps=1)), "the same"
    panel = {"source": "panel", "limit": None, "auto": None, "pending": False}
    seen = {"source": "panel", "limit": 15, "auto": False, "pending": False}
    eq(k(rec(ctx_both_power=panel)), None, "Power Control never looked at: it matches nothing, not even itself")
    late = {**rec(ctx_both_power=panel), "ctx1": {**CTX, "power": seen}}
    eq((k(late), E.perf_block(late)), (k(rec(ctx_both_power=seen)), None), "looked at while playing: known, and no change")
    eq(E.perf_block({**late, "varied": ["panel"]}), "changed:power", "moved while it was watched")
    eq(E.perf_block({**rec(ctx_both_power=seen), "ctx1": {**CTX, "power": {**seen, "limit": 20}}}), "changed:power")
    auto = k(rec(**pw(source="panel", limit=15, auto=True, pending=False)))
    eq(auto, k(rec(**pw(source="panel", limit=19, auto=True, pending=False))), "an Auto-TDP is one way of playing")
    assert auto != k(rec(ctx_both_power=seen)), "of its own"
    for p in (dict(source="steam", limit=None, pending=True), dict(source="steam", limit=None, pending=False),
              dict(source="helper", limit=None, pending=False)):
        eq(k(rec(ctx_both_power=p)), None, str(p))
    def on(w):
        r = rec(**pw(source="steam", limit=None, pending=False))
        return {**r, "ctx0": {**r["ctx0"], "watts_on": w}}
    a, b = k(on(15)), k(on(20))
    assert a and b and a != b, "without its own limit, the one in force: two of them aren't the same"
    eq(E.perf_block(on(15)), None, "it's gone at the close, which isn't a change")
    assert k(rec(**pw(source="none", limit=None, pending=False))), "nothing sets a limit there: known"
    eq(k(rec(ctx_both_fps_limit={"value": 40, "source": "pending"})), None)
    for r in (rec(ctx_end_plugged=True), rec(varied=["plugged"])):
        eq((k(r), k(r, plug=False) is None), (None, False), "plugged in half way: of neither kind")
    assert k(rec(build="2")) != k(rec()) and k(rec(build="2"), build=False) == k(rec(), build=False)
    eq(k({"fps": 40}), None, "from before: not known how")
    eq(k(rec(ctx_both_where=None)), None, "from before block 03: history")
    hazy = {"device": "ally-x", "screen": "own", "size": None}
    eq([E.certain(k(r)) for r in (rec(), rec(ctx_both_where=hazy))] + [E.certain(None)], [True, False, False], "grouped, not proven alike")
    c = E.compare(rec(ctx_both_where=hazy), rec(ctx_both_where=hazy, ctx_both_power={"source": "steam", "limit": 13, "pending": False}))
    eq((c["comparable"], c["confidence"]), (True, "low"), "an observation, with that said")
    # the charger not read: neither side's, nor said to have changed
    dark = [rec(ctx_both_plugged=None), rec(ctx_end_plugged=None), rec(lost=["plugged"])]
    eq([(k(r), k(r, plug=False) is None, E.power_ok(r)[1], E.context(r), E.perf_block(r)) for r in dark], [(None, False, "charger_unknown", None, None)] * 3)
    eq([E.regression_key(r) for r in dark], [None] * 3)
    # updated under it, or its version lost: measured, and no version's
    up = [rec(ctx_end_version="2"), rec(ctx_end_version=None)]
    eq([(k(r), k(r, build=False) is None, E.power_ok(r)[1], E.graphics_ok(r)[1], E.context(r), E.perf_block(r), E.fps_ok(r)[0]) for r in up],
       [(None, False, "changed:version", "changed:version", None, "changed:version", True)] * 2)
    eq([E.context(r) for r in (rec(), rec(ctx_end_plugged=True), rec(varied=["screen"]), rec(ctx_both_where=None))],
       [["own", [1920, 1080], False], None, None, None])
    for g in ({}, None, {"state": "unknown"}, {"state": "unknown", "print": "x"}, {"state": "confirmed"}, {"state": "opaque", "print": None}):
        r = rec(ctx_both_gfx=g)
        eq((k(r), E.perf_block(r)), (None, None), f"{g}: measured, comparable to nothing")
    o = rec(ctx_both_gfx={"state": "opaque", "print": "x"})
    assert k(o) and k(o) != k(rec(ctx_both_gfx={"state": "opaque", "print": "y"}))
    eq([E.held(rec(perf={"state": s})) for s in ("met", "below", "unstable", "reached", "unknown")], [True, False, None, None, None])


def run():
    failed = 0
    for f in TESTS:
        try:
            f()
            print(f"ok    {f.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL  {f.__name__}")
            traceback.print_exc()
    print(f"\n{len(TESTS) - failed}/{len(TESTS)} passed")
    return failed


if __name__ == "__main__":
    sys.exit(1 if run() else 0)
