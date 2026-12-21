"""What a session is evidence for (py_modules/advisor/evidence.py, plan block U2). Pure: no files, no devices."""

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import evidence as E  # noqa: E402
from advisor import learn  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


FL40 = {"value": 40, "source": "confirmed"}
CTX = {"goal": "bateria", "target": 40, "fps_limit": FL40, "plugged": False,
       "power": {"source": "steam", "limit": 15, "pending": False},
       "gfx": {"state": "confirmed", "print": "abc", "at_goal": True}}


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
    eq(c["reached"], [True, True])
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
    eq(learn.classify({"fps": 58.5, "gpu": 60, "w": 14.5}, 60, 15, 30), "spare", "97 % counts as reached")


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
