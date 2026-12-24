"""What the whole console drains and how long that'd last (advisor/drain.py, plan block 07, point 3), on made-up sessions and batteries. Pure.
Usage: python3 tests/test_drain.py"""
import ast
import copy
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
sys.path.insert(0, str(ROOT / "tests"))
from advisor import drain as D, identity as I, sensors  # noqa: E402
from test_gains import R, TOP, play  # noqa: E402

TESTS, N = [], itertools.count()
FULL = 80.0


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def saved(x):
    return json.loads(json.dumps(x))


def on_battery(w, n=1, secs=1800, apu=10, start=60.0, light=0.5, hz=60, scene="lake", battery=None, plugged=False, base=62, values=TOP, **k):
    """n sessions that drain w watts, the whole console, as they'd be noted."""
    out = play(values, n, {}, base=base, scene=scene, **k)
    for r in out:
        i = next(N)
        r.update(at=f"2026-{1 + i // 40000 % 12:02d}-{1 + i // 1440 % 28:02d} {i // 60 % 24:02d}:{i % 60:02d}", w=apu, min=round((secs + 120) / 60), id=I.opened(I.launch_of("boot", 1000 + i)))
        r["ctx0"] = r["ctx1"] = {**r["ctx0"], "plugged": plugged}
        end = start - w * secs / 3600
        r["battery"] = {"start": {"t": 120, "now_wh": start, "full_wh": FULL, "status": "Discharging"}, "end": {"t": 120 + secs, "now_wh": end, "full_wh": FULL, "status": "Discharging"},
                        "readings": {"w": w, "n": secs // 30, "secs": secs}, "from": "energy", "plugged_any": False, "slept": False, "brightness": [light, light], "hz": [hz, hz], **(battery or {})}
    return out


def changed(r, **k):
    return {**r, "battery": {**r["battery"], **k}}


def end(r, which, **k):
    return changed(r, **{which: {**r["battery"][which], **k}})


@test
def a_session_drains_what_its_battery_says():
    r = on_battery(20)[0]
    eq(D.drained(r), {"w": 20, "wh": 10, "hours": 0.5, "by": "both"})
    eq(D.drained(changed(r, readings=None)), {"w": 20, "wh": 10, "hours": 0.5, "by": "energy"})
    gone = end(end(r, "start", now_wh=None), "end", now_wh=None)
    eq(D.drained(gone), {"w": 20, "wh": 10, "hours": 0.5, "by": "readings"})
    # each way has to be enough by itself
    for few in ({"w": 20, "n": 3, "secs": 1800}, {"w": 20, "n": 60, "secs": 600}, {"w": 20, "n": 60}, {"w": 20, "n": 60, "secs": 9000}, "x"):
        eq([D.drained(changed(r, readings=few))["by"], D.drained({**gone, "battery": {**gone["battery"], "readings": few}})], ["energy", {"why": "no_energy"}], str(few))
    eq(D.drained(changed(end(r, "end", now_wh=59.8), readings=None)), {"why": "too_little"}, "a drop as small as its rounding")
    # and they have to agree
    eq(D.drained(changed(r, readings={"w": 27, "n": 60, "secs": 1800})), {"why": "readings_disagree"})
    eq(D.drained(changed(r, readings={"w": 21, "n": 60, "secs": 1800}))["w"], 20)
    # a battery that didn't move, and a draw that says it should have
    still = end(r, "end", now_wh=60.0)
    eq([D.drained(still), D.drained({**changed(still, readings={"w": 1.0, "n": 60, "secs": 1800}), "w": None})["by"]], [{"why": "readings_disagree"}, "readings"])
    for w, drop in ((10, 1.2), (7, 0.67), (5, 0.5)):
        short = {**on_battery(w, secs=600)[0], "w": None}
        eq(D.drained(end(short, "end", now_wh=60 - drop)), {"why": "readings_disagree"}, f"{w} W and {drop} Wh in ten minutes")
        eq(D.drained(short)["w"], w)
    # of the whole session, or of nobody knows which part
    eq([D.drained({**r, "min": m}).get("why") for m in (32, 30, 36, 37, 39, 29, 28, 120, 5, None, "x")], [None, None, None, None, "not_the_whole_session", None, "not_the_whole_session", *["not_the_whole_session"] * 4])
    # worked out from a charge by the voltage of the moment, or nobody knows how: only its draw is taken
    for origin, why in (("charge", "energy_by_charge"), (None, "energy_origin_unknown"), ("x", "energy_origin_unknown")):
        eq([D.drained(changed(r, **{"from": origin}))["by"], D.drained(changed(r, readings=None, **{"from": origin}))], ["readings", {"why": why}])
    before = saved(r)
    D.drained(r)
    eq(saved(r), before)


@test
def the_four_things_arent_each_other():
    r = on_battery(20)[0]
    # another limit, or other APU watts: the drain is the same
    for k in ({"w": 5}, {"w": 19}, {"w": None}):
        eq(D.drained({**r, **k})["w"], 20)
    eq(D.drained(on_battery(20, limit=25)[0])["w"], 20)
    # with nothing of the battery there's no drain, whatever else is known
    bare = {k: v for k, v in r.items() if k != "battery"}
    eq([D.drained(bare), D.drained({**bare, "w": 15})], [{"why": "no_battery"}] * 2)
    # the APU can't draw more than the whole: that says it's wrong, and not how much it is
    eq(D.drained({**r, "w": 30}), {"why": "below_the_apu"})
    eq(D.drained({**r, "w": 30, "apu_n": 2})["w"], 20, "with no readings to speak of, it says nothing")
    # what there is and what it holds: none stands for the other, nor the factory's
    for k in ({"full_wh": None}, {"now_wh": None}):
        eq(D.drained(changed(end(r, "start", **k), readings=None)), {"why": "no_energy"}, str(k))
    eq(D.lasts(on_battery(20, 2), r, {"now_wh": None, "full_wh": 80, "design_wh": 80, "status": "Discharging", "from": "energy"})["why"], "no_energy")
    eq(D.lasts(on_battery(20, 2), r, {"now_wh": 40, "full_wh": None, "design_wh": 80, "pct": 50, "status": "Discharging"})["full"], None)


@test
def only_unplugged_from_start_to_end():
    r = on_battery(20)[0]
    for x, why in ((changed(r, plugged_any=True), "plugged_in"), (on_battery(20, plugged=True)[0], "plugged_in"), ({**r, "ctx1": {**r["ctx1"], "plugged": True}}, "plugged_in"), ({**r, "varied": ["plugged"]}, "plugged_in"),
                   ({**r, "lost": ["plugged"]}, "charger_unknown"), ({**r, "ctx0": {**r["ctx0"], "plugged": None}}, "charger_unknown"), (end(r, "start", status="Charging"), "not_discharging"), (end(r, "end", status="Full"), "not_discharging"),
                   (end(r, "end", status="Unknown"), "not_discharging"), (end(r, "end", status=None), "not_discharging"), (end(r, "end", now_wh=61), "charged"), (changed(r, slept=True), "slept"),
                   (changed(r, plugged_any=None), "incomplete"), (changed(r, slept=None), "incomplete")):
        eq(D.drained(x), {"why": why})
    # it charged half way and went down again: how much it had at each end looks right, and the charger was seen
    eq(D.drained(changed(end(r, "end", now_wh=58), plugged_any=True, readings=None)), {"why": "plugged_in"})


@test
def what_isnt_right_says_nothing():
    r, nan, inf = on_battery(20)[0], float("nan"), float("inf")
    for k in ({"now_wh": -1}, {"now_wh": 90}, {"now_wh": nan}, {"now_wh": inf}, {"now_wh": "60"}, {"now_wh": True}, {"full_wh": 0}, {"full_wh": -80}, {"full_wh": nan}):
        for which in ("start", "end"):
            eq(D.drained(end(r, which, **k)), {"why": "invalid_energy"}, f"{which} {k}")
    eq(D.drained(end(r, "end", full_wh=70)), {"why": "capacity_changed"})
    for w in (0, -5, nan, inf, "20", True):
        eq(D.drained(changed(r, readings={"w": w, "n": 60, "secs": 1800})), {"why": "invalid_draw"}, str(w))
    for t in (None, nan, 120, 50, "x"):
        eq(D.drained(end(r, "end", t=t)), {"why": "no_time"}, str(t))
    eq(D.drained(on_battery(20, secs=300)[0]), {"why": "short"})
    for b in ({}, [], "x", {"start": None}, {"start": 3, "end": 4}, {"plugged_any": False, "slept": False}, {"plugged_any": False, "slept": False, "start": [], "end": {}}):
        assert "why" in D.drained({**r, "battery": b}), b


@test
def todays_sessions_dont_say_it():
    """What the plugin notes today: a rounded share of the battery, and nothing of how much that is, the screen's light nor its refresh."""
    olds = play(TOP, 3, {}, base=62, scene="lake", bat=12)
    for r in olds:
        r["ctx0"] = r["ctx1"] = {**r["ctx0"], "plugged": False}
    eq([D.drained(r) for r in olds], [{"why": "old_record"}] * 3)
    x = D.compare(olds[:2], on_battery(20, 2))
    eq([x["state"], x["why"], x["left_out"], x["a"]], ["need_more", "two_of_each", {"old_record": 2}, None])
    x = D.lasts(olds, on_battery(20)[0], {"now_wh": 40, "full_wh": 80, "status": "Discharging"})
    eq([x["why"], x["left"], x["full"], x["left_out"]], ["need_more", None, None, {"old_record": 3}])
    # what the sensor does say today, by its own names
    eq({"now_wh", "full_wh", "power_w", "status"} <= set(sensors.battery("/nowhere")), True)
    eq(D.energy(sensors.battery("/nowhere")), "no_energy")
    # half of a new one
    whole = on_battery(20)[0]
    for k in whole["battery"]:
        r = {**whole, "battery": {a: b for a, b in whole["battery"].items() if a != k}}
        assert k in ("readings", "from") or D.usable([r])[1], k


@test
def two_limits_compared():
    a, b = on_battery(24, 2, limit=17, apu=15), on_battery(20, 2, limit=15, apu=13)
    x = D.compare(a, b, "limit")
    eq([x["state"], x["why"], x["delta_w"], x["a"], x["b"]], ["less", "measured", -4, {"w": 24, "from": 24, "to": 24, "sessions": 2, "held": True, "apu_w": 15, "limit": [17]}, {"w": 20, "from": 20, "to": 20, "sessions": 2, "held": True, "apu_w": 13, "limit": [15]}])
    eq(D.compare(b, a, "limit")["state"], "more")
    eq(saved(x), x)
    # less limit and the same drain: the limit doesn't say what's drained
    eq(D.compare(a, on_battery(24, 2, limit=15, apu=13), "limit")["state"], "same")
    eq(D.compare(a, on_battery(26, 2, limit=15, apu=9), "limit")["state"], "more", "nor do the APU's watts")
    # less, by not holding the target: it's told
    x = D.compare(a, on_battery(20, 2, limit=15, base=50), "limit")
    eq([x["state"], x["a"]["held"], x["b"]["held"]], ["less", True, False])
    x = D.compare(on_battery(24, 2), on_battery(20, 2, values={**TOP, R: "1"}), "graphics")
    eq([x["state"], x["a"]["limit"], x["b"]["limit"]], ["less", [15], [15]])


@test
def the_noise_and_the_sessions_that_dont_agree():
    a = on_battery(20, 2)
    low = lambda *ws: [on_battery(w, limit=13)[0] for w in ws]  # noqa: E731
    for ws, state in (((19.6, 19.6), "same"), ((19, 19), "same"), ((18.9, 18.9), "less"), ((21.2, 21.2), "more"), ((16, 23), "unclear"), ((14, 17), "less"), ((17, 21), "unclear")):
        eq(D.compare(a, low(*ws), "limit")["state"], state, str(ws))
    # whichever comes first
    for one, two in ((10, 10.51), (20, 21.04), (20, 21.1), (40, 42.1), (3, 3.5), (3, 3.6)):
        x, y = (D.compare(on_battery(p, 2, limit=17, apu=2), on_battery(q, 2, limit=15, apu=2), "limit") for p, q in ((one, two), (two, one)))
        eq([x["state"], x["noise"], x["delta_w"]], [{"less": "more", "more": "less"}.get(y["state"], y["state"]), y["noise"], -y["delta_w"]], f"{one} {two}")
    half = [low(18)[0], {**low(18)[0], "w": None}]
    eq(D.compare(a, half, "limit")["b"]["apu_w"], None, "the APU's, only if all of them have it")
    for n in (0, 1):
        x = D.compare(a, low(*[15] * n), "limit")
        eq([x["state"], x["b"] and x["b"]["sessions"]], ["need_more", n or None])
    # one session is one, and on one side only
    one = low(15)[0]
    x = D.compare(a, [one, one, {**one, "ev": 1}], "limit")
    eq([x["state"], x["b"]["sessions"]], ["need_more", 1])
    eq(D.compare(a, [a[0], one], "limit")["why"], "session_on_both_sides")
    x = D.compare(a, [one, {**one, "fps": 1}, *low(15)], "limit")
    eq([x["state"], x["left_out"]], ["need_more", {"identity_conflict": 1}])


@test
def everything_else_has_to_be_the_same():
    a = on_battery(24, 2, limit=17)
    same = {"limit": 15}
    for k, v in {"light": 0.6, "hz": 40, "scene": "city", "target": 40, "screen": "external", "size": [1280, 720], "build": "2", "values": {**TOP, R: "1"}, "fg": "off", "source": "helper", "cap": 45}.items():
        x = D.compare(a, on_battery(20, 2, **{**same, k: v}), "limit")
        eq([x["state"], x["why"].split(":")[0], x["delta_w"]], ["incomparable", "differs", None], k)
        x = D.compare(a, on_battery(20, 1, **same) + on_battery(20, 1, **{**same, k: v}), "limit")
        eq([x["state"], x["why"] in ("side_mixed", "differs:brightness")], ["incomparable", True], f"{k}, in one of them")
    eq(D.compare(a, on_battery(20, 2, **same, light=0.51), "limit")["state"], "less", "as near as a hand puts it")
    for lo, hi in ((0.03, 0.05), (0.5, 0.52), (0.28, 0.3)):
        eq(D.usable([changed(on_battery(20)[0], brightness=[lo, hi])])[1], {}, f"{lo} {hi}")
    # what's told to be another has to be, and only that
    eq([D.compare(a, on_battery(20, 2, limit=17), "limit")["why"], D.compare(a, on_battery(20, 2, **same))["why"], D.compare(a, on_battery(20, 2, **same), "graphics")["why"]], ["nothing_differs", "differs:config", "differs:config"])
    eq(D.compare(a, on_battery(20, 2, limit=17))["state"], "less", "the same thing in two moments: something nobody knows of")
    try:
        D.compare(a, a, "scene")
        raise AssertionError("scene")
    except ValueError:
        pass


@test
def what_isnt_known_or_didnt_hold_still_is_left_out():
    def why(f, **k):
        rows = [f(r) for r in on_battery(20, 2, **k)]
        used, left = D.usable(rows)
        eq(used, [])
        (w, n), = left.items()
        eq(n, 2)
        return w
    same = lambda r: r  # noqa: E731

    def both(**k):
        def f(r):
            c = {**r["ctx0"], **k}
            return {**r, "ctx0": c, "ctx1": c}
        return f
    for got, want in ((why(lambda r: changed(r, brightness=None)), "brightness_unknown"), (why(lambda r: changed(r, brightness=[0.3, 0.7])), "brightness_changed"), (why(lambda r: changed(r, brightness=[50, 50])), "brightness_unknown"),
                      (why(lambda r: changed(r, brightness=[0.7, 0.3])), "brightness_unknown"), (why(lambda r: changed(r, hz=None)), "refresh_unknown"), (why(lambda r: changed(r, hz=[40, 60])), "refresh_changed"),
                      (why(lambda r: changed(r, hz=[60])), "refresh_unknown"), (why(same, scene=None), "scene_unknown"), (why(lambda r: {**r, "trial": {"scene": "lake", "confirmed": False}}), "scene_unknown"), (why(same, scene="  "), "scene_unknown"), (why(same, scene=5), "scene_unknown"), (why(same, size=None), "resolution_unknown"), (why(lambda r: {**r, "varied": ["watts"]}), "changed_while_played"),
                      (why(both(power={"source": "steam", "limit": 15, "auto": True})), "limit_not_fixed"), (why(both(power={"source": "steam", "limit": None})), "limit_not_fixed"), (why(both(gfx={"state": "opaque", "print": "x"})), "graphics_unknown"),
                      (why(lambda r: {**r, "trial": {"id": "t", "scene": "lake"}}), "controlled_trial"), (why(lambda r: {**r, "id": I.opened(None, None, True)}), "identity_in_doubt"), (why(lambda r: {**r, "ctx1": {**r["ctx1"], "target": 40}}), "changed_while_played")):
        eq(got, want)


@test
def a_damaged_record_breaks_nothing():
    good, now, bat = on_battery(20, 2), on_battery(20)[0], {"now_wh": 40.0, "full_wh": 80.0, "status": "Discharging", "from": "energy"}
    for k in ({"ctx0": "x"}, {"ctx1": 3}, {"trial": "x"}, {"perf": [1]}, {"ctx0": {**good[0]["ctx0"], "power": "x"}}, {"ctx0": {**good[0]["ctx0"], "gfx": 1}}, {"ctx1": {**good[0]["ctx1"], "where": "x"}},
              {"varied": -1}, {"varied": [[1]]}, {"lost": "plugged"}, {"apu_n": "40"}, {"build": ["1"]}, {"v0": {}}, {"ctx0": {**good[0]["ctx0"], "version": [1]}}):
        bad = {**on_battery(20)[0], **k}
        eq([D.drained(bad), D.played(bad)], [{"why": "damaged"}, (None, "damaged")], str(k)[:60])
        eq([D.usable([bad, *good])[1], len(D.usable([bad, *good])[0])], [{"damaged": 1}, 2])
        x = D.compare([bad, *good], on_battery(18, 2, limit=13), "limit")
        eq([x["state"], x["left_out"]], ["less", {"damaged": 1}])
        eq([D.lasts([bad, *good], now, bat)["full"]["hours"], D.lasts(good, bad, bat)["why"]], [4.0, "damaged"])


@test
def nor_does_any_field_of_it():
    """Each field, whatever's put in it, in each of the ways in."""
    good, other, now = on_battery(20, 2, fg="off"), on_battery(18, 2, limit=13, fg="off"), on_battery(20, fg="off")[0]
    good[0] = {**good[0], "varied": [], "lost": [], "v0": "1"}  # (all the fields a session may have)
    bat = {"now_wh": 40.0, "full_wh": 80.0, "status": "Discharging", "from": "energy"}

    def paths(d, p=()):
        for k, v in d.items():
            yield (*p, k)
            if isinstance(v, dict):
                yield from paths(v, (*p, k))
    for p in paths(good[0]):
        for v in (None, -1, "x", [], {}, [1], {"a": 1}, True, float("nan"), float("inf"), 10 ** 400):
            r = copy.deepcopy(good[0])
            t = r
            for k in p[:-1]:
                t = t[k]
            t[p[-1]] = v
            for x in (D.drained(r), D.compare([r, *good], other, "limit"), D.lasts([r, *good], now, bat), D.lasts(good, r, bat)):
                assert isinstance(x, dict), (p, v)
            assert "why" in D.drained(r) or D.drained(r)["w"] == 20, (p, v, D.drained(r))


@test
def how_long_it_would_last_is_always_an_estimate():
    rows, now = on_battery(20, 1) + on_battery(21, 1), on_battery(5)[0]
    bat = {"now_wh": 41.0, "full_wh": 82.0, "design_wh": 90.0, "power_w": 7, "pct": 50, "status": "Discharging", "from": "energy"}
    x = D.lasts(rows, now, bat)
    eq(x, {"estimated": True, "why": None, "drain": {"w": 20.5, "from": 20, "to": 21, "sessions": 2}, "left": {"hours": 2.0, "from": 2.0, "to": 2.0, "wh": 41.0}, "full": {"hours": 4.0, "from": 3.9, "to": 4.1, "wh": 82.0}, "left_out": {}},
       "by what was measured: neither what's read at this moment nor the factory's capacity")
    eq(D.lasts(rows, D.played(now)[0], bat), x)
    # plugged in, what's left isn't told; what it'd last when full is
    for s in ("Charging", "Full", "Not charging", "Unknown", None):
        y = D.lasts(rows, now, {**bat, "status": s})
        eq([y["left"], y["full"], y["why"], y["estimated"]], [None, x["full"], "not_discharging", True])
    for k in ({"now_wh": None}, {"full_wh": 0}, {"now_wh": 100}, {"now_wh": float("nan")}):
        y = D.lasts(rows, now, {**bat, **k})
        eq([y["left"], y["full"], y["drain"]["w"], y["why"] in ("no_energy", "invalid_energy")], [None, None, 20.5, True], str(k))
    for b in (None, "x", [], {}):
        eq(D.lasts(rows, now, b)["why"], "no_energy")
    eq([D.lasts(rows, now, {**bat, "from": f})["why"] for f in ("charge", None)], ["energy_by_charge", "energy_origin_unknown"])
    for n in (None, "x", {}, {"config": None}, {"config": None, "scene": "lake", "hz": 60, "light": [0.5, 0.5]}, {**D.played(now)[0], "light": None}):
        y = D.lasts(rows, n, bat)
        assert y["why"] and y["left"] is None and y["full"] is None and y["drain"] is None, n


BAT = {"now_wh": 40.0, "full_wh": 80.0, "status": "Discharging", "from": "energy"}


@test
def a_reading_that_isnt_one_is_left_out_before_anything_is_worked_out():
    for w in (0.001, 0.0049, 0.01, 0.3, 0.49):
        rows = on_battery(w, 2, apu=None)
        eq([D.drained(r) for r in rows], [{"why": "too_little"}] * 2, str(w))
        x = D.lasts(rows, rows[0], BAT)
        eq([x["why"], x["left_out"], x["left"], x["full"]], ["need_more", {"too_little": 2}, None, None])
        eq(D.compare(rows, on_battery(w, 2, limit=13, apu=None), "limit")["state"], "need_more")
        # nor in a very long one, that adds up to something
        eq(D.drained({**on_battery(w, secs=400000 if w > 0.01 else 9000000, start=79, apu=None)[0]})["why"] in ("too_little", "invalid_energy"), True, str(w))
    rows = on_battery(1, 2, apu=None)
    eq([D.drained(rows[0])["w"], D.lasts(rows, rows[0], BAT)["full"]["hours"]], [1, 80.0], "the least that's taken")


@test
def the_copies_of_a_session_have_to_agree_on_its_battery():
    a, b = on_battery(20, 2)
    side = on_battery(17, 2, limit=13)
    says = {"battery": on_battery(30)[0]["battery"], "brightness": [0.2, 0.2], "hz": [40, 40], "slept": True, "plugged_any": True, "from": "charge", "readings": {**a["battery"]["readings"], "w": 21}, "end": {**a["battery"]["end"], "now_wh": 49}}
    for k, v in says.items():
        c = {**a, "battery": v} if k == "battery" else changed(a, **{k: v})
        for rows in itertools.permutations([a, b, c]):
            for back in (list, saved):
                rows = back(rows)
                eq([len(D.usable(rows)[0]), D.usable(rows)[1]], [1, {"battery_conflict": 1}], k)
                eq([D.lasts(rows, b, BAT)[n] for n in ("why", "left", "full")], ["need_more", None, None])
                for x in (D.compare(rows, side, "limit"), D.compare(side, rows, "limit")):
                    eq([x["state"], x["left_out"]], ["need_more", {"battery_conflict": 1}])
        eq(D.lasts([a, b, c, *on_battery(20, 2)], a, BAT)["why"], "battery_conflict", "nor is it known how it's played now, if that's the one")
    # one that keeps quiet isn't against it: with no battery, with half of it, or evidence.json's own copy
    from advisor import proofs
    quiet = [{k: v for k, v in a.items() if k != "battery"}, {**a, "battery": None}, changed(a, readings=None), {**a, "battery": {"slept": False, "brightness": [0.5, 0.5]}}, end(a, "end", now_wh=None), saved(proofs.sample(a)),
             changed(a, hz=[60.0, 60.0]), {**{k: v for k, v in a.items() if k != "battery"}, "more": 1, "notes": 2, "gpu_n": 3}]
    whole = D.lasts([a, b], b, BAT)
    for c in quiet:
        for rows in itertools.permutations([a, b, c]):
            rows = saved(rows)
            eq([D.lasts(rows, b, BAT), D.usable(rows)[1]], [whole, {}])
            eq(D.compare(rows, side, "limit")["state"], "less")
    # one that says it all and not how it was played doesn't take the place of the one that does
    poor = {k: v for k, v in a.items() if k not in ("ctx0", "ctx1")}
    for rows in ([changed(a, readings=None), poor], [poor, changed(a, readings=None)]):
        eq([D.usable(rows)[0][0][1]["by"], D.usable(rows)[1]], ["energy", {}])
    for rows in ([a, b, {**a, "battery": "x"}], [{**a, "battery": [1]}, a, b]):
        eq(D.usable(rows)[1], {"battery_conflict": 1}, "a damaged one isn't one that keeps quiet")
    # as much said of the battery by several: which one is looked at doesn't depend on which came first
    three = [changed(a, readings=None), {**a, "trial": None}, {**a, "w": None}, {**a, "temp": None}]
    for some in (three, three[:3], three[1:], three[1:3], three[:2]):
        got = {json.dumps([D.usable(list(rows))[1], [x[1] for x in D.usable(list(rows))[0]]]) for rows in itertools.permutations(some)}
        eq(len(got), 1, str(got))
    # the one it's played in now, told in another way: nobody knows how it's played
    good = on_battery(20, 2)
    for k in ({"trial": {"scene": "city"}}, {"fps": 1}, {"power_user": True}):
        for rows in ([{**a, **k}, *good], [*good, {**a, **k}]):
            eq([D.lasts(rows, a, BAT)[n] for n in ("why", "full")], ["identity_conflict", None], str(k))
    eq(D.lasts([a, saved(proofs.sample(a)), *good], a, BAT)["full"]["hours"], 4.0)
    late = {**a, "id": {**a["id"], "part": 2, "doubt": "resumed"}}
    eq(D.lasts(good, late, BAT)["full"]["hours"], 4.0, "the plugin came back half way: how it's played is known all the same")
    eq(D.lasts([a, *good], late, BAT)["why"], None)
    for k in ({"trial": {"scene": "city"}}, {"battery": {**a["battery"], "hz": [40, 40]}}):
        for rows in ([{**a, **k}, *good], [*good, {**a, **k}]):
            assert D.lasts(rows, late, BAT)["why"] in ("identity_conflict", "battery_conflict"), "a doubt doesn't hide that they say two things"
    eq(D.lasts([{**a, "trial": {"scene": "city"}}, *good], late, BAT)["why"], "identity_conflict")
    # two halves aren't put together
    one, two = changed(a, readings=None, brightness=None), changed(a, hz=None)
    eq(D.usable([one, two])[0], [])


@test
def the_light_is_the_same_among_all_of_them_and_now():
    def at(*lights, now=0.5):
        rows = [on_battery(20, light=x)[0] for x in lights]
        out = [D.lasts(saved(r), on_battery(20, light=now)[0], BAT) for r in (rows, rows[::-1])]
        eq(out[0], out[1])
        return [out[0]["why"], out[0]["full"] and out[0]["full"]["hours"]]
    eq(at(0.48, 0.52), ["differs:brightness", None])
    for lights in ((0.5, 0.5), (0.48, 0.5), (0.5, 0.52), (0.49, 0.51), (0.48, 0.49), (0.51, 0.52)):
        eq(at(*lights), [None, 4.0], str(lights))
    eq(at(0.48, 0.505), ["differs:brightness", None])
    eq([at(0.47, 0.47), at(0.47, 0.5), at(0.47, 0.5, 0.5)], [["need_more", None], ["need_more", None], [None, 4.0]], "one that isn't like now isn't asked")
    # as compare does, with a light that moved within what's allowed too
    r = [changed(on_battery(20)[0], brightness=x) for x in ([0.49, 0.5], [0.5, 0.515])]
    eq([D.lasts(r, on_battery(20)[0], BAT)["why"], D.compare(r, on_battery(17, 2, limit=13), "limit")["why"]], ["differs:brightness"] * 2)


@test
def and_it_abstains():
    bat = {"now_wh": 40.0, "full_wh": 80.0, "status": "Discharging", "from": "energy"}
    rows, now = on_battery(20, 3), on_battery(20)[0]
    for k in ({"light": 0.9}, {"hz": 40}, {"scene": "city"}, {"limit": 17}, {"target": 40}, {"values": {**TOP, R: "1"}}, {"build": "2"}):
        x = D.lasts(rows, on_battery(20, **k)[0], bat)
        eq([x["why"], x["left"], x["full"], x["left_out"]], ["need_more", None, None, {"another_context": 3}], str(k))
    eq(D.lasts(rows[:1], now, bat)["why"], "need_more")
    eq(D.lasts([rows[0]] * 3, now, bat)["why"], "need_more", "one, three times")
    x = D.lasts(on_battery(14) + on_battery(24), now, bat)
    eq([x["why"], x["left"], x["drain"]], ["they_disagree", None, None])
    for f, why in ((lambda r: changed(r, brightness=None), "brightness_unknown"), (lambda r: {**r, "trial": {}}, "scene_unknown")):
        eq(D.lasts(rows, f(now), bat)["why"], why, "nobody knows how it's played now")
    # it's never said from what isn't the battery
    apu_only = [{k: v for k, v in r.items() if k != "battery"} for r in rows]
    eq([D.lasts(apu_only, now, bat)[k] for k in ("why", "left_out")], ["need_more", {"no_battery": 3}])


@test
def nobody_calls_it_and_it_reads_nothing():
    src = (ROOT / "py_modules" / "advisor" / "drain.py").read_text()
    names = {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    eq(names, {"evidence", "gains", "identity", "performance"}, "nor the sensors")
    assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open" for n in ast.walk(ast.parse(src)))
    assert not any("import drain" in p.read_text() or ", drain" in p.read_text() for p in [ROOT / "main.py", *(ROOT / "py_modules" / "advisor").glob("*.py")])
    rows = on_battery(20, 2)
    before = copy.deepcopy(rows)
    D.compare(rows, on_battery(18, 2, limit=13), "limit")
    D.lasts(rows, rows[0], {"now_wh": 40.0, "full_wh": 80.0, "status": "Discharging"})
    eq(rows, before)


def unknown(rows, mark):
    """On a console nobody knows, of the installation that has that mark (None: from before there was any)."""
    rows = saved(rows)
    for r in rows:
        r["id"] = {**r["id"], **({"install": I.sealed(mark, r["id"]["sid"])} if mark else {})}
        for k in ("ctx0", "ctx1"):
            r[k]["where"]["device"] = "generic"
    return rows


@test
def another_consoles_battery_isnt_this_one():
    a, b = "a" * 32, "b" * 32
    mine, theirs, older = unknown(on_battery(20, 2), a), unknown(on_battery(10, 3), b), unknown(on_battery(10, 3), None)
    now, full = unknown(on_battery(20), a)[0], {"now_wh": 40, "full_wh": 80, "status": "Discharging", "from": "energy"}
    alone = D.lasts(mine, now, full, a)
    eq([alone["drain"]["w"], alone["left"]["hours"]], [20, 2.0])
    for rest in (theirs, older):
        for rows in ([*rest, *mine], [*mine, *rest]):
            x = D.lasts(rows, now, full, a)
            eq([{**x, "left_out": {}}, x["left_out"]], [alone, {"another_install": 3}])
    for m in (b, None):
        x = D.lasts(mine, D.played(now)[0], full, m)
        eq([x["drain"], x["left"], x["why"], x["left_out"]], [None, None, "need_more", {"another_install": 2}], "with another mark or none, there's nothing to go by; and nothing is thrown away")
    eq(D.lasts(mine, theirs[0], full, a)["why"], "another_install", "nor is it played now as another's was")
    # comparing, whichever side they're on
    low, high = unknown(on_battery(15, 2, limit=10), a), unknown(on_battery(20, 2, limit=15), a)
    want = D.compare(high, low, "limit", a)
    eq([want["state"], want["left_out"]], ["less", {}])
    far = unknown(on_battery(5, 2, limit=10), b)
    x = D.compare(high, [*low, *far], "limit", a)
    eq([{**x, "left_out": {}}, x["left_out"]], [want, {"another_install": 2}])
    eq([D.compare(high, far, "limit", a)[k] for k in ("state", "why", "b")], ["need_more", "two_of_each", None])
    eq(D.compare(high, low, "limit")["state"], "need_more")
    # they're still looked at to tell which are one session, and whether they agree
    eq(D.compare([*high, far[0]], [*low, far[0]], "limit", a)["why"], "session_on_both_sides")
    twice = changed(saved(mine[0]), readings={"w": 21, "n": 60, "secs": 1800})
    twice["id"].pop("install")
    eq(D.usable([*mine, twice], a)[1], {"battery_conflict": 1}, "one session, told in two ways: nobody's")
    half = {**saved(mine[0]), "at": "2026-12-30 10:00", "id": {k: v for k, v in {**mine[0]["id"], "part": 2, "doubt": "resumed"}.items() if k != "install"}}
    eq(D.usable([*mine, half], a)[1], {"identity_in_doubt": 1})


@test
def a_known_console_is_as_ever():
    rows, now = on_battery(20, 3), on_battery(20)[0]
    full = {"now_wh": 40, "full_wh": 80, "status": "Discharging", "from": "energy"}
    other = on_battery(15, 2, limit=10)
    eq(len({json.dumps([D.lasts(rows, now, full, m), D.compare(rows, other, "limit", m), D.usable(rows, m)]) for m in ("a" * 32, "b" * 32, None, "x")}), 1)
    eq(D.lasts(rows, now, full)["left_out"], {})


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
