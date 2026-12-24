"""The Measure tab's answer (get_sessions) once a game has been updated: the notice of a drop, only between sessions played alike, and the history whatever there's in it. Through the backend, on made-up
games, with the history written and read back as JSON.  Usage: python3 tests/test_regression.py"""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import watch_bench as W  # noqa: E402
from test_origin_real import SHORT, STEADY, game, go, updated  # noqa: E402
from watch_bench import GOAL, m  # noqa: E402

E, TESTS = m.evidence, []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def saved(x):
    return json.loads(json.dumps(x))


def put(rows, a=1777000) -> int:
    """A history, as it's in the file."""
    d = m._sessions_all()
    m.SESSIONS.write_text(json.dumps({**d, str(a): rows}))
    return a


def asked(rows, goal=GOAL, fps=60) -> dict:
    """The whole call, over what's read from the file; and it isn't touched by asking."""
    a = put(rows)
    kept = m.SESSIONS.read_text()
    out = B.run(m.Plugin().get_sessions(a, goal, fps) if goal else m.Plugin().get_sessions(a))
    eq(m.SESSIONS.read_text(), kept, "asking writes nothing")
    json.dumps(out)
    return out


def ses(build="1", fps=60.0, at="2026-01-02 10:00", minutes=15, w=12.0, **c) -> dict:
    """A session as it's kept today. c: something else of how it was played, in both its ends."""
    x = {"goal": GOAL, "target": 60, "fps_limit": {"value": 60, "source": "confirmed"}, "plugged": False, "power": {"source": "steam", "limit": 15, "pending": False}, "gfx": {"state": "confirmed", "print": "g1", "at_goal": True},
         "where": {"device": "rog_ally_x", "screen": "own", "size": [1920, 1080]}, "version": build, **c}
    return {"preset": GOAL, "goal": GOAL, "target": 60, "min": minutes, "fps": fps, "low": fps - 3, "w": w, "fps_n": 11, "apu_n": 66 if w is not None else 0, "at": at, "build": build, "v0": build, "gpu": 90, "ctx0": x, "ctx1": saved(x)}


DROP = {"preset": GOAL, "goal": GOAL, "target": 60, "fps_before": 60.0, "fps_after": 48.0, "w_before": 12.0, "w_after": 12.0, "build": "2"}


def then(**c) -> dict:
    return ses("2", 48.0, "2026-01-03 10:00", **c)


@test
def after_an_update():
    """As it was reported: played, updated and played again, by the backend's own sessions. It raised, and the tab had nothing."""
    a = game()
    go(a, STEADY, STEADY)
    eq([B.run(m.Plugin().get_sessions(a, GOAL, 60))["regress"], len(B.rows(a))], [None, 2])
    updated(a)
    go(a, SHORT)
    kept = m.SESSIONS.read_text()
    for args in ((a, GOAL, 60), (a,)):
        r = B.run(m.Plugin().get_sessions(*args))
        eq([r["regress"][k] for k in ("goal", "target", "fps_before", "fps_after", "build")], [GOAL, 60, 60.0, 48.0, "2"], str(args))
        eq([len(r["history"]), len(r["sids"]), r["presets"][next(iter(r["presets"]))]["n"]], [3, 3, 3])
    eq([m.SESSIONS.read_text(), isinstance(B.rows(a)[0]["ctx0"]["where"]["size"], list)], [kept, True])
    # and back at its target, there's no drop
    a = game()
    go(a, STEADY)
    updated(a)
    go(a, STEADY)
    eq(B.run(m.Plugin().get_sessions(a, GOAL, 60))["regress"], None)


@test
def a_drop_between_sessions_played_alike():
    eq([asked([ses(), then()])["regress"], asked([ses(), then()], None)["regress"]], [DROP, DROP])
    eq(asked([ses(minutes=6), ses(minutes=6, at="2026-01-02 12:00"), then()])["regress"], DROP, "ten minutes a side, put together")
    eq(asked([ses(w=None), then(w=None)])["regress"], {**DROP, "w_before": None, "w_after": None}, "without watts, it's told without them")
    eq(asked([ses(), then(w=None)])["regress"], {**DROP, "w_before": None, "w_after": None}, "nor with only one side's")
    for name, rows in {"not enough of a drop": [ses(), {**then(), "fps": 55.0}], "too short": [ses(minutes=6), then()], "one version": [ses(), {**then(), "build": "1", "v0": "1", "ctx0": ses()["ctx0"], "ctx1": ses()["ctx1"]}],
                       "another priority asked": None}.items():
        r = asked(rows)["regress"] if rows else asked([ses(), then()], "calidad", 60)["regress"]
        eq(r, None, name)
    # a third version: it's the last two that count
    eq(asked([ses(), then(), ses("3", 47.0, "2026-01-04 10:00")])["regress"], None)


@test
def played_otherwise_it_isnt_compared():
    """Each thing that makes two sessions different, by itself; on both sides alike, they're compared again."""
    where = lambda **k: {"where": {"device": "rog_ally_x", "screen": "own", "size": [1920, 1080], **k}}  # noqa: E731
    for name, c in {"another resolution": where(size=[1280, 720]), "the same turned round": where(size=[1080, 1920]), "another screen": where(screen="external"), "another console": where(device="steam_deck_lcd"),
                    "plugged in": {"plugged": True}, "another power limit": {"power": {"source": "steam", "limit": 25, "pending": False}}, "nobody's limit": {"power": {"source": "none", "limit": None, "pending": False}},
                    "another FPS limit": {"fps_limit": {"value": 40, "source": "confirmed"}}, "other graphics": {"gfx": {"state": "confirmed", "print": "g2", "at_goal": True}}, "frame generation known to be off": {"fg": "off"},
                    "another power in force, with no limit of the game's": {"power": {"source": "steam", "limit": None, "pending": False}, "watts_on": 8}}.items():
        r = asked([ses(), then(**c)])
        eq([r["regress"], len(r["history"])], [None, 2], name)
        eq(asked([ses(**c), then(**c)])["regress"], DROP, f"{name}, both")
    eq(asked([ses(**where(size=[1920.0, 1080.0])), then()])["regress"], DROP, "the same figures")
    force = lambda w: {"power": {"source": "steam", "limit": None, "pending": False}, "watts_on": w}  # noqa: E731
    eq(asked([ses(**force(25)), then(**force(8))])["regress"], None, "nobody's limit, and another one in force")
    # each with its own: only the ones that go together
    r = asked([ses(), ses(fps=30.0, at="2026-01-02 12:00", **where(size=[3840, 2160])), then(), ses("2", 30.0, "2026-01-03 12:00", **where(size=[3840, 2160]))])
    eq(r["regress"], DROP)


@test
def every_way_of_playing_thats_known_is_compared():
    """In the shape main.py writes on each kind of console, and older versions did: none of what's refused elsewhere takes these with it."""
    power = lambda s, w, **k: {"power": {"source": s, "limit": w, "pending": False, **k}}  # noqa: E731
    for name, c in {"by the helper": power("helper", 15), "in force, with the helper": {**power("helper", None), "watts_on": 17}, "Power Control's": power("panel", 15, auto=False), "nobody's": power("none", None), "Steam's, none of the game's own": {**power("steam", None), "watts_on": 17},
                    "no FPS limit in Steam": {"fps_limit": {"value": None, "source": "confirmed"}}, "a shortcut's": {"fps_limit": {"value": 60, "source": "saved"}}, "graphics by themselves": {"gfx": {"state": "opaque", "print": "o1", "at_goal": None}}, "on a TV": {"where": {"device": "steam_deck_lcd", "screen": "external", "size": [3840, 2160]}, "plugged": True},
                    "a small size": {"where": {"device": "generic", "screen": "own", "size": [320, 200]}}, "a version nobody knows": {"version": None}}.items():
        eq(asked([ses(**c), then(**c)])["regress"], DROP, name)
    c = {"goal": "rendimiento", "target": 40}
    x = {"goal": "bateria", "target": 40, "preset": "rendimiento"}
    eq(asked([{**ses(**c), **x}, {**then(**c), **x, "fps": 30.0}], "bateria", 40)["regress"]["fps_after"], 30.0, "a preset's name for its priority")
    old = {"preset": GOAL, "opt": GOAL, "min": 15, "fps": 60.0, "low": 50.0, "w": 12.0, "at": "2025-12-01 10:00", "build": "1", "situ": "bateria", "target": 60, "limit": 15}
    for gone in ((), ("limit",), ("situ",), ("opt",), ("limit", "situ", "opt", "target")):
        y = {k: v for k, v in old.items() if k not in gone}
        eq(asked([y, {**y, "fps": 40.0, "build": "2", "at": "2025-12-02 10:00"}], None)["regress"]["w_after"], 12.0, f"an older one with no {gone}")


@test
def when_it_isnt_known_it_abstains():
    where = lambda **k: {"where": {"device": "rog_ally_x", "screen": "own", "size": [1920, 1080], **k}}  # noqa: E731
    unknown = {"the resolution": where(size=None), "the screen": where(screen=None), "the console": where(device=None), "whether it was plugged in": {"plugged": None}, "the limit, waiting": {"power": {"source": "steam", "limit": None, "pending": True}},
               "the FPS limit, waiting": {"fps_limit": {"value": None, "source": "pending"}}, "Auto-TDP": {"power": {"source": "panel", "limit": 15, "auto": True}}, "frame generation": {"fg": "ambiguous"},
               "its graphics": {"gfx": {"state": "unknown"}}, "nor its graphics": {"gfx": None}, "Power Control's limit": {"power": {"source": "panel", "limit": None, "auto": False}}, "the power in force": {"power": {"source": "steam", "limit": None, "pending": False}},
               "any power at all": {"power": None},
               "which version it was": {"version": "9"}}
    for name, c in unknown.items():
        for rows in ([ses(), then(**c)], [ses(**c), then()], [ses(**c), then(**c)]):
            r = asked(rows)
            eq([r["regress"], len(r["history"])], [None, 2], name)
    for name, k in {"changed": {"varied": ["watts"]}, "mixed": {"mixed": True}, "the player's": {"power_user": True}, "all warm-up": {"warm": True}, "another version as it was opened": {"v0": "1"}}.items():
        eq(asked([ses(), {**then(), **k}])["regress"], None, name)
    x = then()
    x["ctx1"]["where"]["size"] = [1280, 720]
    eq(asked([ses(), x])["regress"], None, "it changed while it was played")
    x = then()
    x["ctx1"] = None
    eq(asked([ses(), x])["regress"], None, "nobody knows how it ended")


@test
def figures_that_cant_be():
    """Readings that nobody could have got: the session's FPS aren't compared, or, being only its watts, they're compared with no watts. Its row stays, and says of them that they aren't known."""
    nowatts = {**DROP, "w_before": None, "w_after": None}
    for k, vs in {"fps": (-10, 0, -0.5, 0.04, 1e9), "fps_n": (0, 4, -1, None), "min": (-15, 0), "target": (-60, 1e9)}.items():
        for v in vs:
            for rows in ([ses(), {**then(), k: v}], [{**ses(fps=80.0), k: v}, then()]):
                for goal in (GOAL, None):
                    out = asked(rows, goal)
                    eq([out["regress"], len(out["history"]), len(out["sids"])], [None, 2, 2], f"{k} {v}")
            eq(asked([ses(), {**then(), "at": "2026-01-03 12:00", k: v}, then()])["regress"], DROP, f"{k} {v}: and the good one beside it is")
    for k, vs in {"w": (-1, 0, 1e6, "x", None), "apu_n": (0, -3, "x", None)}.items():
        for v in vs:
            for rows in ([ses(), {**then(), k: v}], [{**ses(), k: v}, then()], [{**ses(), k: v}, {**then(), k: v}]):
                out = asked(rows)
                eq(out["regress"], nowatts, f"{k} {v}")
                eq(sorted(str(x["w"]) for x in out["history"]), sorted("None" if x[k] == v and type(x[k]) is type(v) else "12.0" for x in rows), f"{k} {v}")
    eq([x["fps"] for x in asked([ses(), {**then(), "fps": -10}])["history"]], [None, 60.0])
    for k, v in {"low": -3, "gpu": -1, "temp": "x", "bat": "x"}.items():
        eq(asked([ses(), {**then(), k: v}])["regress"], DROP, f"{k}: it's not what's compared")
    old = {"preset": GOAL, "min": 15, "fps": 60.0, "low": 50.0, "w": 12.0, "at": "2025-12-01 10:00", "build": "1"}
    after = {**old, "fps": 48.0, "build": "2", "at": "2025-12-02 10:00"}
    auto = m._goal_fps(GOAL)
    eq([(asked([{**old, **x}, {**after, **x}], GOAL, auto)["regress"] or {}).get("w_after") for x in ({}, {"target": 0}, {"w": -1})], [12.0, 12.0, None], "older ones don't say how many readings")
    eq(asked([old, {**after, "w": -1}], GOAL, auto)["regress"]["fps_after"], 48.0)
    eq([asked([{**old, **x}, {**after, **y}], GOAL, auto)["regress"] is None for x, y in (({"limit": 25}, {"limit": 8}), ({"situ": "tv"}, {"situ": "bateria"}), ({}, {"v0": "9"}), ({}, {"lost": ["plugged"]}), ({"limit": 15, "situ": "tv"},) * 2)], [True] * 4 + [False], "what they did say")
    eq([asked([{**old, "target": v}, {**after, "target": v}], None)["regress"] is None for v in (-60, 1e9, 60)], [True, True, False], "a target nobody could ask for")
    eq([asked([old, {**after, **x}], GOAL, auto)["regress"] for x in ({"fps": -10}, {"fps_n": 0})], [None, None])


@test
def said_not_to_be_known_isnt_never_noted():
    """A context that says it doesn't know something abstains, on one side or on both; one from before it was noted is another thing."""
    for name, c in {"its limit can't be": {"power": {"source": "steam", "limit": -5}}, "nor be none by a figure": {"power": {"source": "steam", "limit": 0}}, "nor the one in force": {"power": {"source": "steam", "limit": None, "pending": False}, "watts_on": -8},
                    "where": {"where": None}, "a screen by that name": {"where": {"device": "rog_ally_x", "screen": "unknown", "size": [1920, 1080]}}, "a console by that name": {"where": {"device": "unknown", "screen": "own", "size": [1920, 1080]}}, "its graphics": {"gfx": None}, "where, with nothing in it": {"where": {}}, "the FPS limit can't be": {"fps_limit": {"value": -60, "source": "confirmed"}}, "the FPS limit": {"fps_limit": None}, "the FPS limit, with nothing in it": {"fps_limit": {"value": None}},
                    "an FPS limit that's none and 60": {"fps_limit": {"value": 60, "source": "none"}}, "one never handed over, of nothing": {"fps_limit": {"value": None, "source": "unverified"}}, "of who knows whom": {"fps_limit": {"value": None, "source": "unknown"}},
                    "whose the power is": {"power": {"source": "unknown", "limit": None}}, "nor by a figure": {"power": {"source": "unknown", "limit": 15}}, "a limit of nobody's": {"power": {"source": "none", "limit": 15}}, "it moved": {"power": {"source": "steam", "limit": "moved"}},
                    "its priority": {"goal": None}, "another priority": {"goal": "calidad"}, "its target": {"target": None}, "another target": {"target": 40}, "a target of 0": {"target": 0}, "a size that can't be": {"where": {"device": "rog_ally_x", "screen": "own", "size": [0.5, 0.5]}}}.items():
        for rows in ([ses(**c), then(**c)], [ses(), then(**c)], [ses(**c), then()]):
            for goal in (GOAL, None):
                out = asked(rows, goal)
                eq([out["regress"], len(out["history"])], [None, 2], name)
    for k in ("where", "fps_limit", "gfx"):
        rows = [ses(), then()]
        for x in rows:
            del x["ctx0"][k], x["ctx1"][k]
        eq(asked(rows)["regress"], DROP, f"{k}: from before it was noted, both")
        for end in ("ctx0", "ctx1"):
            y = saved(rows)
            y[1][end][k] = None
            eq(asked(y)["regress"], None, f"{k}: and said not to be known at one end")
        eq(asked([rows[0], then()])["regress"], None, f"{k}: noted in only one of them")
    # the whole of it: it couldn't be read, and that's no older session
    old = {k: v for k, v in ses().items() if k not in ("ctx0", "ctx1")}
    for none in (None, {}):
        for ends in (("ctx0", "ctx1"), ("ctx0",), ("ctx1",)):
            x = dict.fromkeys(ends, none)
            for rows in ([{**ses(), **x}, {**then(), **x}], [ses(), {**then(), **x}], [{**ses(), **x}, then()], [old, {**then(), **x}], [{**old, **x}, {**old, **x, "fps": 48.0, "build": "2", "v0": "2", "at": "2026-01-03 10:00"}]):
                for goal in (GOAL, None):
                    out = asked(rows, goal)
                    eq([out["regress"], len(out["history"])], [None, 2], f"{ends} {none}")
    # whose the FPS limit is: a figure alone doesn't say it, on one side, on both, nor at one end
    limit = lambda *s, v=60: {"fps_limit": {"value": v, **({"source": s[0]} if s else {})}}  # noqa: E731
    for bad in (limit(), limit(None), limit(""), limit("unknown"), limit("none"), limit("pending"), limit("Confirmed")):
        for rows in ([ses(), then(**bad)], [ses(**bad), then()], [ses(**bad), then(**bad)]):
            for goal in (GOAL, None):
                out = asked(rows, goal)
                eq([out["regress"], len(out["history"])], [None, 2], str(bad))
        for end in ("ctx0", "ctx1"):
            y = then()
            y[end].update(saved(bad))
            eq(asked([ses(), y])["regress"], None, f"{bad}, at one end")
    said = ("confirmed", "saved", "unverified")
    eq([[asked([ses(**limit(x)), then(**limit(y))])["regress"] for y in said] for x in said], [[DROP if x == y else None for y in said] for x in said], "the same figure held by another isn't the same limit")
    eq(asked([ses(**limit("unverified")), ses(at="2026-01-02 12:00"), then()])["regress"], DROP, "nor does an older one hide the ones that go together")
    eq(asked([ses(fps=80.0, **limit("unverified")), ses(at="2026-01-02 12:00"), then()])["regress"], DROP, "nor are they put together")
    # no limit at all is something that's known
    none, steam = ({"fps_limit": {"value": None, "source": x}} for x in ("none", "confirmed"))
    never = [ses(), then()]
    for x in never:
        del x["ctx0"]["fps_limit"], x["ctx1"]["fps_limit"]
    before, after = [ses(**none), ses(**steam), never[0]], [then(**none), then(**steam), never[1]]
    eq([[asked([x, y])["regress"] for y in after] for x in before], [[DROP if i == j else None for j in range(3)] for i in range(3)], "none noted, none in Steam, and never looked at: each with its like")


@test
def a_context_that_couldnt_be_read():
    """By the backend itself: when it can't be read how it's played, main.py keeps that it isn't known. There's a history, and no notice."""
    real = m.Plugin._session_ctx

    def fails(self, a):
        raise OSError("made up")
    m.Plugin._session_ctx = fails
    try:
        a = game()
        go(a, STEADY)
        updated(a)
        go(a, SHORT)
    finally:
        m.Plugin._session_ctx = real
    eq([(r["ctx0"], r["ctx1"]) for r in B.rows(a)], [(None, None)] * 2)
    for args in ((a, GOAL, 60), (a,)):
        out = B.run(m.Plugin().get_sessions(*args))
        eq([out["regress"], sorted(x["fps"] for x in out["history"])], [None, [48.0, 60.0]])
    x = {"goal": "foo"}
    eq(asked([{**ses(**x), **x}, {**then(**x), **x}], None)["regress"], None, "a priority there isn't")


@test
def older_histories():
    """From before it was noted where, or how at all: compared among themselves, as ever, and not with the ones of today."""
    def before(r, keep_ctx):
        r = saved(r)
        for c in ("ctx0", "ctx1"):
            if keep_ctx:
                r[c].pop("where")
            else:
                r.pop(c)
        return r
    for keep in (True, False):
        eq(asked([before(ses(), keep), before(then(), keep)])["regress"], DROP, str(keep))
        for rows in ([before(ses(), keep), then()], [ses(), before(then(), keep)]):
            r = asked(rows)
            eq([r["regress"], len(r["history"])], [None, 2], str(keep))
    eq(asked([before(ses(), True), before(then(), False)])["regress"], None)
    old = {"preset": GOAL, "min": 15, "fps": 60.0, "low": 50.0, "w": 12.0, "at": "2025-12-01 10:00", "build": "1"}
    r = asked([old, {**old, "fps": 48.0, "build": "2", "at": "2025-12-02 10:00"}], GOAL, m._goal_fps(GOAL))
    eq([r["regress"]["fps_after"], [x["legacy"] for x in r["history"]]], [48.0, [True, True]], "the very first ones")


def paths(x, at=()):
    yield at
    for k, v in x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ():
        yield from paths(v, (*at, k))


JUNK = (None, "x", 3, -1, [], [1], {}, {"a": 1}, True, float("nan"), float("inf"), 10 ** 400, "")


@test
def a_damaged_one_takes_nothing_else_with_it():
    """Anything at all in any one place of one session: the call answers, with all the rest of the history as it was, and a damaged session isn't compared."""
    good = [ses(), ses(at="2026-01-02 12:00"), then()]
    clean = {x["at"]: x for x in asked(good)["history"]}
    r = {**good[1], "fps": 30.0, "low": 25.0, "id": {"sid": "s", "launch": "l", "part": 1, "doubt": None}, "perf": {"state": "met", "fps": 60, "low": 57, "stable": True}, "varied": [], "lost": [], "mixed": False, "trial": {"id": "t", "scene": "s"}}
    n = seen = 0
    for at in paths(r):
        for v in JUNK:
            bad = copy.deepcopy(r)
            if at:
                x = bad
                for k in at[:-1]:
                    x = x[k]
                x[at[-1]] = v
            else:
                bad = v
            out = asked([good[0], bad, good[2]])
            there = {x["at"]: x for x in out["history"]}
            for g in (good[0], good[2]):
                eq(there[g["at"]], clean[g["at"]], f"{at} {v!r}")
            assert len(out["history"]) == 3 or at in ((), ("at",)), (at, v)
            # as it is, its 30 FPS hide the drop: with something damaged it's never one of those compared, and there's the drop. One of another version, or of nobody knows which, changes which are the last two
            other = at == () or at == ("build",) and v not in (None, "") or at == ("at",) and not isinstance(v, str)
            damaged = not other and at[0] not in E._BESIDE and E.legible(bad) != bad
            if other or damaged:
                eq(out["regress"], None if other else DROP, f"{at} {v!r}")
            else:  # (still one of them, of fewer minutes or other figures: or the drop's hidden, or it's told from the good one after)
                assert out["regress"] is None or (out["regress"]["fps_after"], out["regress"]["build"]) == (48.0, "2"), (at, v, out["regress"])
            seen += damaged
            eq([x["perf"]["state"] in ("met", "below", "unstable", "reached", "unknown") for x in out["history"]], [True] * len(out["history"]))
            n += 1
    assert n > 400 and seen > 200, (n, seen)
    eq(asked([good[0], r, good[2]])["regress"], None, "as it was, it counted")
    # damaged in what it's compared by: it isn't, though it says what the others do in all the rest
    for at, v in ((("ctx0", "where", "size"), [1920]), (("ctx0", "where", "size"), "1920x1080"), (("ctx0", "where", "size"), [1920, [1080]]), (("ctx0", "where"), "x"), (("ctx0",), "x"), (("ctx0", "gfx", "print"), ["g1"]), (("ctx0", "power", "limit"), "15"),
                  (("ctx0", "fps_limit"), []), (("ctx0", "goal"), [GOAL]), (("goal",), [GOAL]), (("fps",), "48"), (("min",), "15"), (("target",), "60")):
        x = then()
        for y in ([x] if at[0] != "ctx0" else [x, {"ctx0": x["ctx1"]}]):  # (the same at both ends, so that it isn't for having changed)
            z = y
            for k in at[:-1]:
                z = z[k]
            z[at[-1]] = copy.deepcopy(v)
        if at == ("ctx0",):
            x["ctx1"] = v
        out = asked([ses(), x])
        eq([out["regress"], len(out["history"])], [None, 2], f"{at} {v!r}")
        eq(asked([ses(), x, then()])["regress"], DROP, f"{at} {v!r}: and the good one beside it is")


@test
def damage_makes_nothing_better():
    """What can't be read never makes a session worth more than it'd be without it."""
    met = {"perf": {"state": "met", "fps": 60, "low": 57, "stable": True, "reasons": []}}
    pair_ = lambda **k: [{**ses(), **met}, {**ses(at="2026-01-02 12:00"), **met, **k}]  # noqa: E731
    state = lambda rows: ((asked(rows)["group"] or {}).get("perf") or {}).get("state")  # noqa: E731
    eq([state(pair_()), state(pair_(trial={"id": "t"}))], ["verified", "met"], "two that hold, and one that was a trial")
    for name, k in {"a trial": {"trial": "x"}, "whose trial": {"trial": {"id": ["t"]}}, "which of it": {"trial": {"id": "t", "n": []}}, "what changed": {"varied": "watts"}, "with a word that says it didn't": {"varied": "watts", "mixed": False}, "what was lost": {"lost": 3},
                    "whether it changed": {"mixed": "no"}, "warm-up": {"warm": "no"}}.items():
        assert state(pair_(**k)) != "verified", (name, state(pair_(**k)))
    # few readings that can't be counted aren't enough, and a verdict that can't be read isn't a good one
    h = [asked([{**ses(), "fps_n": n}])["history"][0]["ev"]["fps"]["ok"] for n in (2, "x", 11)]
    eq(h, [False, False, True])
    for bad in ("x", {"state": "x"}, {"state": 3}, {}):
        eq(asked([{**ses(), "perf": bad}])["history"][0]["perf"]["state"], "reached" if bad == {} else "unknown", repr(bad))
    # frame generation that can't be read isn't none
    x = ses()
    x["ctx0"]["fg"] = x["ctx1"]["fg"] = ["on"]
    h = asked([x])["history"][0]
    eq([h["ev"]["fps"]["ok"], h["ev"]["power"]["ok"]], [False, False])
    # a target that can't be read isn't the priority's own
    old = {"preset": GOAL, "min": 15, "fps": 60.0, "low": 50.0, "w": 12.0, "at": "2025-12-01 10:00", "build": "1", "target": "4x"}
    r = asked([old], GOAL, m._goal_fps(GOAL))
    eq([r["history"][0]["tgt"], (r["group"] or {}).get("n", 0)], [None, 0])
    # each one goes by the name the other calls give it
    x = {**then(), "low": "x"}
    a = put([ses(), x])
    eq([B.run(m.Plugin().get_sessions(a, GOAL, 60))["sids"], E.sids([ses(), x])], [E.sids(B.rows(a))] * 2)
    eq({y["sid"] for y in asked([ses(), x])["history"]}, set(E.sids([ses(), x])))


@test
def which_version_is_the_last():
    """With a session in between whose version can't be read, nobody knows which two are the last ones."""
    for v in (3, [], ["2"], {}, True):
        eq([asked([ses(), then(), {**then(), "build": v}])["regress"], asked([ses(), {**then(), "build": v}, then()])["regress"], asked([{**ses(), "build": v}, ses(), then()])["regress"]], [None, None, DROP], repr(v))
    for junk in (None, "x", 3, []):
        eq([asked([ses(), then(), junk])["regress"], asked([junk, ses(), then()])["regress"]], [None, DROP], repr(junk))
    eq(asked([ses(), {**then(), "build": None}, then()])["regress"], DROP, "one that says it isn't known is as ever")
    for whole in (None, "x", 3, {}):
        a = put(whole)
        eq(B.run(m.Plugin().get_sessions(a, GOAL, 60))["history"], [], repr(whole))


@test
def nothing_else_is_different():
    """What main.py writes is all legible: with a session of each kind it's looked at as it is, and nothing's guessed."""
    a = game()
    go(a, STEADY, SHORT)
    for during in (lambda s: s.update(trial={"scene": "s", "confirmed": True}), lambda s: s.update(varied=["fps_limit"]), lambda s: s.update(lost=["plugged"])):
        W.play(a, 1.0, 80, during=during)
    W.play(a, 1.0, None)
    with W.at(plugged=True, screen="external"):
        go(a, STEADY)
    b = W.unreal()
    go(b, SHORT)
    rows = [*B.rows(a), *B.rows(b)]
    assert len(rows) >= 7
    for r in rows:
        eq(E.legible(r), r)
    r = ses()
    before = copy.deepcopy(r)
    x = E.legible(r)
    x["ctx0"]["where"]["size"] = None
    x["ctx0"]["power"]["limit"] = 1
    eq([r["ctx0"]["power"], r["ctx0"]["where"]], [before["ctx0"]["power"], before["ctx0"]["where"]], "another one")
    trial = {**ses(), "trial": {"id": "t"}}
    trial["ctx1"]["power"]["limit"] = "moved"
    eq(E.legible(trial), trial, "a trial whose limit moved")
    newer = {**then(), "perf": {"state": "superb"}}
    eq(asked([ses(), newer])["regress"], DROP, "a verdict of a version to come isn't what's compared")
    for name, k in {"mixed": {"mixed": "x"}, "warm": {"warm": 3}, "what changed": {"varied": "watts"}, "what was lost": {"lost": [3]}}.items():
        y = E.legible({**ses(), **k})
        assert y.get("mixed") is True or y.get("warm") is True, f"{name}: it can't be told, so it isn't one that stayed the same"


@test
def no_exception_is_hushed():
    """What goes wrong in the comparison by itself is told, not taken for having nothing to say."""
    real = E.regression_key
    E.regression_key = lambda r: 1 / 0
    try:
        try:
            asked([ses(), then()])
        except ZeroDivisionError:
            return
        raise RuntimeError("it was hushed")
    finally:
        E.regression_key = real


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb, at = e.__traceback__, []
            while tb:
                if tb.tb_frame.f_code.co_filename == __file__:
                    at.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:600])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
