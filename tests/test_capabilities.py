"""The game's capabilities and state (py_modules/advisor/capabilities.py, docs/CAPABILITIES.md).

Fictional games only: no profiles, no history, no optional services. Plain script:  python3 tests/test_capabilities.py
"""
import itertools
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import capabilities as C  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


# ----- building blocks
GFX_READY = {"found": True, "file_exists": True, "writable": True}
SEEN_ALL = {m: True for m in C.METRICS}
SEEN_NONE = {m: False for m in C.METRICS}
POWER_NATIVE = {"backend": "steamos-manager", "writable": True}
POWER_PANEL_OWNS = {"backend": "panel", "writable": False}
POWER_NONE = {"backend": None}


def caps(gfx=GFX_READY, pw=POWER_NATIVE, shortcut=False, seen=None):
    return {"graphics": C.graphics(gfx), "power": C.power(pw, shortcut), "fps_limit": C.fps_limit(shortcut),
            "measure": C.measures(seen)}


ALL_MATCH = {"graphics": {"matches": True, "applied": True}, "power": {"matches": True, "applied": True},
             "fps_limit": {"matches": True, "applied": True}}
ALL_DIFFER = {k: {"matches": False} for k in C.COMPONENTS}


def state(c, config=None, **kw):
    return C.evaluate(c, config, **kw)["code"]


# ----- capabilities, each on its own
@test
def unknown_is_never_no():
    eq(C.graphics(None)["status"], "unknown")
    eq(C.power(None, False)["status"], "unknown")
    eq(C.power({}, False)["status"], "unknown", "observation without a backend check")
    eq(C.fps_limit(None)["status"], "unknown")
    m = C.measures(None)
    eq({c["status"] for c in m.values()}, {"unknown"})
    eq(m["fps"]["exists"], None, "an unchecked capability has null fields")


@test
def graphics_statuses():
    eq(C.graphics(GFX_READY)["status"], "ready")
    g = C.graphics({"found": False})
    eq((g["status"], g["reason"], g["next"]), ("pending", "no_file_yet", "open_once"), "new game, file not written yet")
    g = C.graphics({"found": True, "file_exists": False, "writable": True})
    eq((g["status"], g["reason"]), ("pending", "file_missing"), "can_apply never means the file exists")
    eq(C.graphics({"found": True, "file_exists": True, "template": True, "writable": True})["reason"], "template")
    g = C.graphics({"found": True, "file_exists": True, "learnable": True})
    eq((g["status"], g["reason"], g["next"]), ("read_only", "unknown_scale", "learn"))
    eq(C.graphics({"found": True, "file_exists": True, "manual": True})["reason"], "manual")
    eq(C.graphics({"found": False, "binary": True})["status"], "unavailable")
    eq(C.graphics({"found": False, "gave_up": True})["next"], "recheck")


@test
def power_statuses():
    eq(C.power(POWER_NATIVE, False)["status"], "ready")
    eq(C.power(POWER_NONE, False)["reason"], "no_backend")
    eq(C.power(POWER_PANEL_OWNS, False)["status"], "external")
    eq(C.power({"backend": "panel", "writable": True}, False)["status"], "ready")
    eq(C.power({"backend": "panel", "writable": True, "owner": "player"}, False)["reason"], "player_owns")
    eq(C.power(POWER_NATIVE, True)["reason"], "shortcut", "Steam's per-game power needs a Steam game")
    eq(C.power({"backend": "helper", "writable": True}, True)["status"], "ready", "the Ally's helper works for shortcuts")


@test
def missing_optional_extras_are_not_device_problems():
    # No Panel de Control is just another backend (or none): never a reason code of its own
    for pw in (POWER_NATIVE, POWER_NONE, {"backend": "helper", "writable": True}):
        assert C.power(pw, False)["reason"] not in ("no_panel", "install_backend")


@test
def fps_limit_and_shortcuts():
    eq(C.fps_limit(False)["status"], "ready")
    eq(C.fps_limit(True)["reason"], "shortcut")


@test
def measuring_is_per_metric():
    m = C.measures({"fps": True, "stability": True, "apu_w": False})
    eq(m["fps"]["status"], "ready")
    eq(m["apu_w"]["status"], "unavailable", "FPS without watts still measures FPS")
    eq(m["battery"]["status"], "unknown")


# ----- states
@test
def new_game_is_not_optimized_neutral():
    c = caps(gfx={"found": False})
    r = C.evaluate(c, {"power": {"matches": False}, "fps_limit": {"matches": False}})
    eq(r["code"], "not_optimized")
    eq(r["tone"], "muted", "a new game isn't a problem")
    eq([a["id"] for a in r["actions"]], ["optimize", "open_once"])
    eq(r["actions"][0]["parts"], ["power", "fps_limit"], "graphics can't be offered before the file exists")


@test
def nothing_is_optimized_by_default():
    # The old panel said "Optimized" whenever nothing was left to do: no file, no backend, a shortcut
    for c in (caps(gfx={"found": False, "gave_up": True}, pw=POWER_NONE, shortcut=True, seen=SEEN_NONE),
              caps(gfx={"found": False}, pw=POWER_NONE, shortcut=True),
              caps(gfx=None, pw=None, shortcut=None)):
        for cfg in (None, ALL_MATCH):
            assert state(c, cfg) != "optimized"


@test
def applied_is_not_optimized_without_evidence():
    eq(state(caps(seen=SEEN_ALL), ALL_MATCH), "applied")
    eq(state(caps(seen=SEEN_ALL), ALL_MATCH, verdict="meets"), "optimized")
    eq(state(caps(seen=SEEN_ALL), ALL_MATCH, verdict="misses"), "goal_missed")
    r = C.evaluate(caps(), ALL_MATCH)
    eq([l["code"] for l in r["lines"]][-1], "not_checked")


@test
def already_matching_is_configured():
    cfg = {k: {"matches": True} for k in C.COMPONENTS}
    r = C.evaluate(caps(), cfg)
    eq(r["code"], "configured")
    assert {"code": "already_matched"} in r["lines"]


@test
def graphics_are_not_required_to_be_optimized():
    c = caps(gfx={"found": True, "file_exists": True, "manual": True}, seen=SEEN_ALL)
    cfg = {"power": {"matches": True, "applied": True}, "fps_limit": {"matches": True, "applied": True}}
    eq(state(c, cfg), "applied")
    eq(state(c, cfg, verdict="meets"), "optimized")


@test
def all_graphics_applied_but_missing_the_goal():
    eq(state(caps(seen=SEEN_ALL), ALL_MATCH, verdict="misses"), "goal_missed")


@test
def goal_missed_outranks_an_improvement_which_becomes_its_fix():
    cfg = {"graphics": {"matches": False, "applied": True}, "power": {"matches": True, "applied": True},
           "fps_limit": {"matches": True, "applied": True}}
    r = C.evaluate(caps(seen=SEEN_ALL), cfg, improve=True, verdict="misses")
    eq(r["code"], "goal_missed")
    eq(r["actions"][0], {"id": "optimize", "parts": ["graphics"], "secondary": True})
    eq(state(caps(seen=SEEN_ALL), cfg, improve=True), "improve")


@test
def measured_before_anything_applied_is_not_optimized():
    eq(state(caps(seen=SEEN_ALL), ALL_DIFFER, verdict="misses"), "not_optimized",
       "a miss of a configuration SweetSpot never set isn't 'goal not reached'")


@test
def incomplete_application_stays_while_it_needs_attention():
    eq(state(caps(), ALL_MATCH, op={"graphics": "file_missing"}), "incomplete")
    # the file went away: the capability is pending now, the failure is still shown
    c = caps(gfx={"found": True, "file_exists": False})
    r = C.evaluate(c, ALL_MATCH, op={"graphics": "file_missing"})
    eq(r["code"], "incomplete")
    assert {"id": "retry", "parts": ["graphics"]} in r["actions"]
    # even when the capability disappears altogether
    eq(state(caps(gfx={"found": False, "binary": True}), ALL_MATCH, op={"graphics": "write_failed"}), "incomplete")
    eq(state(caps(), ALL_MATCH, op={"graphics": "x"}, verdict="misses"), "incomplete", "attention first")


@test
def measure_only_needs_a_confirmed_measurement():
    nothing = dict(gfx={"found": False, "binary": True}, pw=POWER_NONE, shortcut=True)
    eq(state(caps(**nothing, seen={"fps": True})), "measure_only")
    eq(state(caps(**nothing, seen=None)), "measure_pending", "unknown measuring is not measure only")
    eq(state(caps(**nothing, seen=SEEN_NONE)), "no_functions")
    eq(state(caps(**nothing, seen={"fps": False, "apu_w": True})), "measure_only")


@test
def no_functions_only_when_everything_is_checked():
    eq(state(caps(gfx={"found": False, "binary": True}, pw=None, shortcut=True, seen=SEEN_NONE)), "analysing",
       "power not checked yet: not 'no functions'")
    r = C.evaluate(caps(gfx={"found": False, "gave_up": True}, pw=POWER_NONE, shortcut=True, seen=SEEN_NONE))
    eq(r["code"], "no_functions")
    assert {"id": "recheck"} in r["actions"]


@test
def analysing_while_nothing_is_known():
    eq(state(caps(gfx=None, pw=None, shortcut=None)), "analysing")


@test
def external_power_never_counts():
    c = caps(gfx={"found": True, "file_exists": True, "learnable": True}, pw=POWER_PANEL_OWNS, seen=SEEN_ALL)
    r = C.evaluate(c, {"fps_limit": {"matches": True, "applied": True}})
    eq(r["code"], "applied")
    eq(r["lines"][0], {"code": "applied", "parts": ["fps_limit"]},
       "Panel de Control's limit is never listed as applied by SweetSpot")
    assert {"code": "external", "part": "power", "reason": "panel_owns"} in r["lines"]
    assert {"id": "learn"} in r["actions"]
    # Panel's watts differing from the recommendation never make it "not optimized"
    eq(state(c, {"power": {"matches": False}, "fps_limit": {"matches": True, "applied": True}}), "applied")


@test
def shortcut_with_an_editable_file():
    c = caps(pw={"backend": "helper", "writable": True}, shortcut=True, seen=SEEN_ALL)
    cfg = {"graphics": {"matches": True, "applied": True}, "power": {"matches": True, "applied": True}}
    r = C.evaluate(c, cfg)
    eq(r["code"], "applied")
    eq(r["lines"][0]["parts"], ["graphics", "power"])


@test
def binary_game_with_sensors_is_measure_only():
    eq(state(caps(gfx={"found": False, "binary": True}, pw=POWER_NATIVE, shortcut=True, seen={"fps": True})),
       "measure_only")


@test
def a_change_waiting_is_never_applied():
    """Codex review of #72: queued graphics, an FPS limit Steam hasn't confirmed, a power limit saved for the launch."""
    cfg = {**ALL_MATCH, "graphics": {"matches": False, "wait": "close", "applied": False}}
    r = C.evaluate(caps(), cfg)
    eq(r["code"], "apply_pending", "graphics written at the close aren't applied yet")
    assert {"code": "waiting", "parts": ["graphics"], "when": "close"} in r["lines"], r["lines"]
    eq(r["lines"][0], {"code": "applied", "parts": ["power", "fps_limit"]}, "only what was written")
    eq([a["id"] for a in r["actions"]], [], "nothing to apply again while it waits for the close")
    # a stale "applied" or "matches" alongside a wait still counts for neither
    cfg = {**ALL_MATCH, "fps_limit": {"matches": True, "applied": True, "wait": "open"}}
    r = C.evaluate(caps(), cfg)
    eq(r["code"], "apply_pending")
    assert all(l["code"] != "applied" or "fps_limit" not in l["parts"] for l in r["lines"]), r["lines"]
    eq(state(caps(), {**ALL_MATCH, "power": {"matches": True, "wait": "confirm"}}), "apply_pending")
    # one part still to apply outranks one waiting: the button applies what's left
    r = C.evaluate(caps(), {**ALL_MATCH, "graphics": {"matches": False}, "fps_limit": {"wait": "open"}})
    eq(r["code"], "not_optimized")
    eq(r["actions"][0], {"id": "optimize", "parts": ["graphics"]})
    assert {"code": "waiting", "parts": ["fps_limit"], "when": "open"} in r["lines"]
    # waiting is never evidence for a miss either
    eq(state(caps(), {**ALL_MATCH, "graphics": {"matches": False, "wait": "close", "applied": True}}, verdict="misses"),
       "apply_pending")


@test
def panel_without_an_answer_is_unknown():
    c = C.power({"backend": "panel"}, False)
    eq(c["status"], "unknown", "Panel de Control on, not answering: never 'ready'")
    eq(c["writable"], None)
    eq(state(caps(gfx={"found": True, "file_exists": True, "manual": True}, pw={"backend": "panel"}),
             {"fps_limit": {"matches": True}}), "configured", "the power limit isn't offered; the rest still counts")


@test
def a_failure_whose_capability_went_away_says_why():
    c = caps(pw=POWER_PANEL_OWNS)
    r = C.evaluate(c, ALL_MATCH, op={"power": "rejected"})
    eq(r["code"], "incomplete")
    assert all(a["id"] != "retry" for a in r["actions"]), "can't be retried while Panel de Control owns it"
    nl = next(l for l in r["lines"] if l["code"] == "not_applied")
    eq(nl["blocked"], {"power": "panel_owns"})
    r = C.evaluate(caps(), {**ALL_MATCH, "power": {"matches": False}}, op={"power": "rejected"})
    assert {"id": "retry", "parts": ["power"]} in r["actions"]


@test
def only_executable_actions():
    # power differs but Panel owns it, FPS limit unavailable: nothing to optimize
    c = caps(pw=POWER_PANEL_OWNS, shortcut=True)
    r = C.evaluate(c, {"graphics": {"matches": True, "applied": True}, "power": {"matches": False}})
    eq([a for a in r["actions"] if a["id"] == "optimize"], [])


@test
def unknown_comparison_is_not_a_difference():
    # the frontend hasn't sent what it sees yet: power can't be compared
    r = C.evaluate(caps(pw=None), {"graphics": {"matches": True, "applied": True}, "fps_limit": {"matches": True, "applied": True}})
    eq(r["code"], "applied")


@test
def quick_game_change_keeps_states_apart():
    # Evaluation is per call: one game's facts never leak into the next (no module state)
    a = C.evaluate(caps(), ALL_DIFFER)
    b = C.evaluate(caps(gfx={"found": False, "binary": True}, pw=POWER_NONE, shortcut=True, seen={"fps": True}))
    a2 = C.evaluate(caps(), ALL_DIFFER)
    eq((a["code"], b["code"], a2["code"]), ("not_optimized", "measure_only", "not_optimized"))
    eq(a, a2)


@test
def every_combination_resolves_to_one_known_state():
    gfx = [None, GFX_READY, {"found": False}, {"found": True, "file_exists": False}, {"found": True, "file_exists": True, "learnable": True},
           {"found": False, "binary": True}]
    pws = [None, POWER_NATIVE, POWER_NONE, POWER_PANEL_OWNS]
    seens = [None, SEEN_ALL, SEEN_NONE, {"fps": True}]
    cfgs = [None, ALL_MATCH, ALL_DIFFER]
    ops = [None, {"graphics": "write_failed"}]
    n = 0
    for g, p, sc, s, cfg, op, imp, v in itertools.product(gfx, pws, [False, True], seens, cfgs, ops, [False, True],
                                                            [None, "meets", "misses"]):
        r = C.evaluate(caps(g, p, sc, s), cfg, op=op, improve=imp, verdict=v)
        assert r["code"] in C.STATES, r["code"]
        if r["code"] == "optimized":
            assert v == "meets" and not op, (g, p, sc, s, cfg)
        if r["code"] == "goal_missed":
            assert v == "misses" and not op
        if op:
            eq(r["code"], "incomplete", "a failure is never hidden")
        for a in r["actions"]:
            if a["id"] == "optimize":
                for part in a["parts"]:
                    eq(r_caps_status(caps(g, p, sc, s), part), "ready", "Optimize only offers what can run")
        n += 1
    assert n > 1000


def r_caps_status(c, part):
    return c[part]["status"]


@test
def an_uncompared_part_is_never_called_configured():
    """Independent review: a ready part whose comparison is unknown, a part with nothing recommended, graphics still
    waiting for the first launch."""
    fps_ok = {"fps_limit": {"matches": True}}
    eq(state(caps(pw=POWER_NONE), {"graphics": {"matches": None}, **fps_ok}), "analysing", "graphics not compared")
    eq(state(caps(gfx={"found": True, "file_exists": True, "manual": True}), {**fps_ok}), "analysing",
       "power ready, no comparison sent")
    eq(state(caps(gfx={"found": True, "file_exists": True, "manual": True}),
             {"power": {"no_recommendation": True}, **fps_ok}), "configured", "no watts recommended: nothing to compare")
    eq(state(caps(gfx={"found": False}, pw=POWER_NONE), {"fps_limit": {"matches": True, "applied": True}}),
       "not_optimized", "graphics never applied: they wait for the first launch")


@test
def external_power_never_makes_it_applied():
    c = caps(pw=POWER_PANEL_OWNS)
    cfg = {"graphics": {"matches": True}, "fps_limit": {"matches": True}, "power": {"matches": True, "applied": True}}
    r = C.evaluate(c, cfg)
    eq(r["code"], "configured", "Panel de Control's limit isn't SweetSpot's doing")
    assert all(l["code"] != "applied" for l in r["lines"])


@test
def card_folds_only_when_nothing_relevant_is_missing():
    assert C.folded(caps())
    assert not C.folded(caps(shortcut=True))
    assert not C.folded(caps(pw=POWER_PANEL_OWNS))
    assert not C.folded(caps(gfx={"found": False}))


@test
def in_place_and_proven_are_two_things():
    """Block 02: how much is applied, whatever the sessions say, and the other way round."""
    def inst(c, cfg, **kw):
        return C.evaluate(c, cfg, **kw)["install"]
    c = caps(seen=SEEN_ALL)
    eq((inst(c, ALL_MATCH), inst(c, ALL_MATCH, verdict="misses"), inst(c, ALL_MATCH, verdict="meets")), ("applied",) * 3)
    eq(inst(c, ALL_DIFFER), "recommended")
    eq(inst(c, {**ALL_MATCH, "power": {"matches": False}, "graphics": {"matches": True, "applied": True}}), "partial")
    eq(inst(c, {**ALL_MATCH, "graphics": {"matches": False, "wait": "close"}}), "pending")
    eq(inst(c, ALL_MATCH, op={"power": "rejected"}), "partial", "a failure is never hidden")
    eq([C.evidence(*x) for x in (("meets", None, 2), ("misses", None, 2), (None, "unstable", 2), (None, "not_enough_sessions", 1),
                                 (None, "no_session_yet", 0), (None, "no_session_yet", 3), (None, "power_unknown", 3),
                                 (None, "graphics_unknown", 3), (None, "stability_unknown", 2), (None, None, 0))],
       ["verified", "below", "unstable", "measuring", "unmeasured", "unmeasured", "unknown", "unknown", "unknown", "unmeasured"])
    got = {C.evaluate(caps(seen=SEEN_ALL), cfg, op=op)["install"] for cfg in (ALL_MATCH, ALL_DIFFER) for op in ({}, {"power": "x"})}
    assert got <= set(C.INSTALL), got


def run():
    ok = 0
    for f in TESTS:
        try:
            f()
            print(f"ok    {f.__name__}")
            ok += 1
        except Exception:
            print(f"FAIL  {f.__name__}")
            traceback.print_exc()
    print(f"\n{ok}/{len(TESTS)} passed")
    sys.exit(0 if ok == len(TESTS) else 1)


if __name__ == "__main__":
    run()
