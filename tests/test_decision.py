"""What a session decided, told by who decides it (main.py's step() and _check_session, docs/design/b06/DECISION.md) to whoever asks: what it learned, the settings that go along with what they
had before, the votes and looks it went by, and what a check or settling came to. Through the backend's own steps, on made-up games; and that asking changes nothing, nor does anything ask.
Usage: python3 tests/test_decision.py"""
import ast
import collections
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import watch_bench as W  # noqa: E402
from watch_bench import GOAL, R, S, game, m, play  # noqa: E402

TESTS = []
SHORT, FAR, SPARE, POWER, STEADY = (0.8, 97, 10.0), (0.6, 97, 10.0), (1.0, 55, 9.0), (0.85, 70, 14.9), (1.0, 80, 10.0)
HERE = "equilibrado@=60|own|1920x1080|bat"
PLACE = ["rog_ally_x", "own", [1920, 1080]]
ONE, EACH, ROW = ("watts", "floor", "spent", "cpu_limited", "checked", "settled", "settled_as"), ("gfx", "mirrors"), ("lowered", "raised", "no_raise")


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def saved(x):
    return json.loads(json.dumps(x))


def entry(a, way=HERE) -> dict:
    return saved((m._load_tune().get(str(a)) or {}).get(way) or {})


class Asked:
    """Every session is asked what it decided. on: False, nobody asks, as in the plugin."""

    def __init__(self, on=True):
        self.on, self.said, self.was, self.now = on, [], [], []

    def __enter__(self):
        self.real, me = m.Plugin._learn_from, self

        async def learn(p, a, rec, gone=None, said=None, **k):
            said, was = {} if said is None else said, entry(a)
            await (me.real(p, a, rec, gone, said, **k) if me.on else me.real(p, a, rec, gone, **k))
            me.said.append(said)
            me.was.append(was)
            me.now.append(entry(a))
        m.Plugin._learn_from = learn
        return self

    def __exit__(self, *_):
        m.Plugin._learn_from = self.real


def optimize(a):
    r = B.run(m.Plugin().apply_graphics(a, GOAL))
    assert r["ok"], r
    if n := m._tune_get(a, GOAL).get("watts"):
        m._set_last(a, steam={"fps": m._game_fps(a, GOAL), "watts": n})


def go(a, *kinds, **k):
    for x in kinds:
        optimize(a) if x == "optimize" else play(a, x[0], x[1], watts=x[2], **k)


def limit(a, watts):
    m._set_last(a, steam={"fps": m._game_fps(a, GOAL), "watts": watts})


def retune(a, fn):
    d = m._load_tune()
    fn(d.setdefault(str(a), {}))
    m.TUNE_FILE.write_text(json.dumps(d))


def pair(values=((S, "3"), (R, "3"))) -> int:
    """One whose menu has a single name for two settings: they're moved together."""
    a = game(values)
    f = m.PROFILES_DIR / f"{a}.json"
    d = json.loads(f.read_text())
    for e in d["presets"][GOAL]["files"]:
        e["label"] = "Same"
    f.write_text(json.dumps(d))
    return a


def updated(a):
    f = m.STEAM / f"steamapps/appmanifest_{a}.acf"
    f.write_text(f.read_text().replace('"buildid" "1"', '"buildid" "2"'))


def few(said: dict, *keys) -> dict:
    return {k: said[k] for k in keys}


def ago(said: dict) -> list:
    return [v["ago"] for v in said["votes"]]


def moved(key, was, played, to) -> dict:
    return {"key": key, "held": was is not None, "was": was, "played": played, "to": to}


@test
def a_step_in_the_graphics_and_its_check():
    a = pair()
    with Asked() as q:
        go(a, FAR, FAR)
        eq(q.said[0], {"kind": None, "decided": [], "moved": [], "watts": None, "taken": None, "voted": True, "votes": [], "check": None, "dropped": None, "unsettled": False, "forgot": [], "estimate": None})
        x = q.said[1]
        eq(few(x, "kind", "decided", "moved", "taken"), {"kind": "gfx", "decided": [["gfx", S], ["gfx", R]], "moved": [moved(S, None, "3", "1"), moved(R, None, "3", "1")], "taken": None})
        eq([ago(x), [v["vote"]["fps"] for v in x["votes"]], [v["vote"] for v in x["votes"]][1]], [[0, 1], [36, 36], q.was[1]["votes"][0]], "the votes it went by, this one's first")
        eq(x["check"], {"event": "started", "key": S, "also": [R], "before": "3", "base": 36.0, "after": [], "used": []})
        go(a, "optimize", SHORT)
        eq([q.said[2]["voted"], q.said[2]["kind"], q.said[2]["check"]["event"], q.said[2]["check"]["after"]], [False, None, "looked", [48]])
        go(a, SHORT)
        eq(few(q.said[3], "kind", "decided", "moved", "votes", "voted"), {"kind": "checked", "decided": [["checked"]], "moved": [], "votes": [], "voted": False})
        eq(few(q.said[3]["check"], "event", "after", "used"), {"event": "passed", "after": [48, 48], "used": [1, 0]})
        # and with no check any more, the ones that go along are told the same
        go(a, "optimize", SHORT, SHORT)
        eq(few(q.said[-1], "kind", "decided", "moved", "check"), {"kind": "gfx", "decided": [["gfx", S], ["gfx", R]], "moved": [moved(S, "1", "1", "0"), moved(R, "1", "1", "0")], "check": None})


@test
def a_step_that_didnt_help():
    a = pair()
    with Asked() as q:
        go(a, SHORT, SHORT, "optimize", SHORT, SHORT)
        x = q.said[-1]
        eq(few(x, "kind", "decided", "moved", "voted"), {"kind": "undo", "decided": [["cpu_limited"]], "moved": [moved(S, "2", "2", "3"), moved(R, "2", "2", "3")], "voted": False})
        eq(few(x["check"], "event", "key", "also", "before", "used"), {"event": "failed", "key": S, "also": [R], "before": "3", "used": [1, 0]})
        eq(q.now[-1]["gfx"], {S: "3", R: "3"})
        # the player set another than what was learned: it wasn't played with the step, that's let go with nothing said of it, and the next one that isn't theirs goes down
        b = game()
        go(b, SHORT, SHORT, "optimize")
        B.run(m.Plugin().set_override(b, GOAL, S, "0"))
        go(b, "optimize", SHORT, SHORT)
        eq([q.said[-2]["dropped"], q.said[-2]["decided"], q.said[-1]["kind"], q.said[-1]["moved"]], ["changed", [], "gfx", [moved(R, None, "3", "2")]])
        # and after it, lowering isn't what's said
        go(a, "optimize", SHORT, SHORT)
        eq(few(q.said[-1], "kind", "decided", "moved"), {"kind": "cause_pending", "decided": [], "moved": []})


def readers(main, other, n=7, o=8):
    """A session gamescope measured for a while and Power Control for longer: it's judged by the first, and the median of all its readings is the other's."""
    def during(ses):
        ses["fps"] = [[f, f - 3, 8, 240 + i * 34, who, 0] for i, (f, who) in enumerate([(main, "gamescope")] * n + [(other, "panel")] * o)]
    return during


def checked(before, after, between=lambda a: None) -> tuple:
    """A step and its check → (what it came to, the FPS its looks gave, what they were measured against). Each session: its FPS, or (gamescope's, Power Control's)."""
    a = game()

    def one(x):
        go(a, SHORT, during=readers(*(x if isinstance(x, tuple) else (x, x, 15, 0))))
        r, (main, other) = m._sessions_all()[str(a)][-1], x if isinstance(x, tuple) else (x, x)
        eq([r["fps"], r["perf"]["fps"], r["perf"]["state"]], [other, main, "below"], "the history keeps both, as always")
    with Asked() as q:
        for x in before:
            one(x)
        go(a, "optimize")
        between(a)
        for x in after:
            one(x)
    said = q.said[-1]["check"] or {}
    return said.get("event"), said.get("after"), said.get("base"), entry(a)


@test
def a_check_goes_by_what_each_session_was_judged_by():
    """Who measured longer isn't the game going better or worse: the same figure before and after, the verdict's."""
    for before, after, event, seen, base in (
            ((48, 48), ((48, 52), (48, 52)), "failed", [48, 48], 48.0),  # no better by the reader both have
            ((48, 48), ((52, 48), (52, 48)), "passed", [52, 52], 48.0),  # better, and all of the readings hide it
            (((48, 52), (48, 52)), (51, 51), "passed", [51, 51], 48.0),  # the votes too: 51 is 6 % over 48
            (((52, 48), (52, 48)), (52, 52), "failed", [52, 52], 52.0),
            (((48, 52), (48, 52)), ((48, 52), (48, 52)), "failed", [48, 48], 48.0),
            ((48, (48, 52)), (51, (51, 48)), "passed", [51, 51], 48.0),
            ((48, 48), (51, 51), "passed", [51, 51], 48.0), ((48, 48), (50, 50), "failed", [50, 50], 48.0)):  # with one reader, as it was
        got = checked(before, after)
        eq(got[:3], (event, seen, base), (before, after))
        eq([got[3]["gfx"][S], bool(got[3].get("checked")), (got[3].get("cpu_limited") or {}).get("after")], ["2", True, None] if event == "passed" else ["3", False, float(seen[-1])], (before, after))


@test
def a_check_from_before_isnt_mixed_with_the_verdicts():
    """One kept by an earlier version doesn't say which FPS it has. A session with a single figure is looked at as then; one with two isn't counted, and neither is the check let go."""
    def old(after):
        def was(a):
            def fn(tune):
                tune[HERE]["check"].pop("by")
                tune[HERE]["check"]["after"] = list(after)
            retune(a, fn)
        return was
    eq(checked((48, 48), (51,), old([51]))[:3], ("passed", [51, 51], 48.0), "what it had already seen counts")
    for two in ((48, 52), (52, 48)):
        got = checked((48, 48), (two,), old([48]))
        eq([got[0], got[3]["check"]["after"], got[3]["gfx"][S]], [None, [48], "2"], two)
    eq(checked((48, 48), ((48, 52), 48), old([48]))[0], "failed", "and the next one ends it")
    # a vote from before is one all the same, and the step that comes of it is checked as those are
    a = game()
    go(a, SHORT)
    retune(a, lambda tune: tune[HERE]["votes"][0].pop("by"))
    go(a, SHORT)
    eq(["by" in entry(a)["check"], entry(a)["check"]["base"]], [False, 48.0])
    b = game()
    go(b, SHORT, SHORT)
    eq(entry(b)["check"]["by"], "verdict")


@test
def the_watts():
    a = game()
    with Asked() as q:
        go(a, SPARE, SPARE)
        eq(few(q.said[-1], "kind", "decided", "watts", "taken", "check"), {"kind": "power", "decided": [["watts"], ["lowered", 15], ["spent"]], "watts": 13, "taken": None, "check": None})
        go(a, "optimize", SHORT, SHORT)
        eq([few(q.said[-1], "kind", "decided", "watts", "taken"), ago(q.said[-1])], [{"kind": "power", "decided": [["watts"], ["floor"]], "watts": 15, "taken": ["lowered", 15]}, [0, 1]], "back to one the entry had")
    a = game()
    with Asked() as q:
        go(a, POWER, POWER)
        eq(few(q.said[-1], "kind", "decided", "watts", "taken"), {"kind": "power", "decided": [["watts"]], "watts": q.now[-1]["watts"], "taken": None})
    for floor, taken in ((14, ["floor", 14]), (13, ["floor", 13]), (9, None)):
        a = game()
        retune(a, lambda g: g.update({HERE: {"floor": floor, "place": PLACE}}))
        with Asked() as q:
            go(a, SPARE, SPARE)
            eq([q.said[-1]["taken"], q.said[-1]["watts"], q.now[-1]["watts"]], [taken, max(floor, 13), max(floor, 13)], f"a floor of {floor}: one that's just where the step gets to, too")


@test
def raised_and_undone():
    a = pair(((S, "0"), (R, "0")))
    with Asked() as q:
        go(a, SPARE, SPARE)
        x = q.said[-1]
        k = x["moved"][0]["key"]
        eq([x["kind"], x["decided"], sorted(y["key"] for y in x["moved"])], ["gfx", [["gfx", S], ["gfx", R], ["raised", S], ["mirrors", S], ["spent"]], sorted([S, R])])
        go(a, "optimize", SHORT, SHORT)
        eq(few(q.said[-1], "kind", "decided", "moved", "taken", "check"), {"kind": "gfx", "decided": [["gfx", S], ["gfx", R], ["no_raise", S]], "moved": [moved(S, "1", "1", "0"), moved(R, "1", "1", "0")],
                                                                          "taken": ["raised", k], "check": None})
    # told apart by the menu since: only the one that moves is told, whatever an old entry says goes with it
    a = game()
    retune(a, lambda g: g.update({HERE: {"gfx": {S: "2", R: "1"}, "mirrors": {S: [R]}, "checked": True, "place": PLACE}}))
    optimize(a)
    with Asked() as q:
        go(a, SHORT, SHORT)
        eq(few(q.said[-1], "decided", "moved"), {"decided": [["gfx", S]], "moved": [moved(S, "2", "2", "1")]})


@test
def it_settles():
    a = game()
    with Asked() as q:
        go(a, STEADY, STEADY, STEADY)
        eq([few(q.said[-1], "kind", "decided", "unsettled"), ago(q.said[-1])], [{"kind": "settled", "decided": [["settled"], ["settled_as"]], "unsettled": False}, [0, 1, 2]], "that main.py answers with nothing")
        go(a, STEADY)
        eq(few(q.said[-1], "kind", "decided", "voted", "votes", "unsettled"), {"kind": None, "decided": [], "voted": True, "votes": [], "unsettled": False})
        # another way of playing in between: the votes it goes by are the ones like it, wherever they are
        limit(a, 17)
        go(a, STEADY)
        eq(few(q.said[-1], "kind", "unsettled"), {"kind": None, "unsettled": True})
        limit(a, 15)
        go(a, STEADY)
        eq([q.said[-1]["kind"], ago(q.said[-1])], ["settled", [0, 2, 3]])
        go(a, SHORT, SHORT)
        eq([few(q.said[-1], "kind", "unsettled"), q.said[-1]["decided"]], [{"kind": "gfx", "unsettled": True}, [["gfx", S]]])


@test
def one_played_nobody_knows_how_doesnt_unsettle():
    """Nor does one played at two FPS limits. Neither is another way of playing, nor one of the two in a row that don't hold; and what comes after is as if it weren't there."""
    bad = (0.95, 80, 10.0)
    for name, power in W.NOBODY_KNOWS.items():
        for odd in (STEADY, bad):
            a = game()
            with Asked() as q:
                go(a, STEADY, STEADY, STEADY)
                was = entry(a)
                for _ in range(2):
                    with W.power_unknown(power):
                        go(a, odd)
                    eq([few(q.said[-1], "kind", "decided", "voted", "votes", "unsettled"), q.now[-1]["votes"][-1]["as"]],
                       [{"kind": None, "decided": [], "voted": True, "votes": [], "unsettled": False}, None], name)
                eq([entry(a).get(k) for k in ("settled", "settled_as")], [True, was["settled_as"]], name)
                go(a, SPARE, SPARE)
                eq([entry(a).get(k) for k in ("settled", "new", "gfx", "watts")], [True, None, None, None], f"{name}: settled, room to spare changes nothing")
                go(a, bad)
                with W.power_unknown(power):
                    go(a, odd)
                eq(entry(a).get("settled"), True, f"{name}: one that doesn't hold")
                go(a, bad)
                eq([entry(a).get("settled"), q.said[-1]["unsettled"]], [None, True], f"{name}: and two, played alike")
    # at two FPS limits: it isn't even asked
    for first, kind in ((SPARE, "power"), (bad, None)):
        a = game()
        with Asked() as q:
            go(a, STEADY, STEADY, STEADY)
            n, was = len(q.said), entry(a)
            go(a, bad, bad, during=lambda ses: ses.update(varied=["fps_limit"]))
            eq([len(q.said), entry(a)], [n, was])
        b = game()
        with Asked() as q:
            go(b, first)
            go(b, bad, during=lambda ses: ses.update(varied=["fps_limit"]))
            go(b, first)
            eq([q.said[-1]["kind"], ago(q.said[-1]), len(q.said)], [kind, [0, 1] if kind else [], 2])


@test
def eight_votes_and_one_that_isnt():
    """A full list that looks the same with one more, and a session that doesn't vote: they're told apart."""
    a = game()
    with Asked() as q:
        go(a, *[STEADY] * 8)
        was = entry(a)["votes"]
        go(a, STEADY)
        eq([entry(a)["votes"] == was, len(was), q.said[-1]["voted"]], [True, 8, True])
        play(a, 1.0, None, watts=10.0)
        eq([entry(a)["votes"] == was, q.said[-1]["voted"], q.said[-1]["kind"]], [True, False, None])


@test
def a_check_that_ends_with_nothing():
    a = game()
    with Asked() as q:
        go(a, SHORT, SHORT, "optimize")
        updated(a)
        go(a, SHORT)
        eq([few(q.said[-1], "dropped", "forgot", "check", "voted"), "check" in q.now[-1]], [{"dropped": "version", "forgot": [], "check": None, "voted": True}, False])
        b = game()
        go(b, STEADY, STEADY, STEADY)
        updated(b)
        go(b, STEADY)
        eq([few(q.said[-1], "dropped", "forgot", "unsettled"), "settled" in q.now[-1]], [{"dropped": None, "forgot": ["settled"], "unsettled": False}, False])
        c = game()
        go(c, SPARE, SPARE, "optimize", SHORT, SHORT)
        updated(c)
        go(c, "optimize", STEADY)
        eq([few(q.said[-1], "forgot"), "floor" in q.now[-1]], [{"forgot": ["floor"]}, False])
    # one of another FPS target, that an older version may have left there
    a = game()
    with Asked() as q:
        go(a, SHORT, SHORT, "optimize")
        retune(a, lambda g: g[HERE]["check"].update(target=45))
        go(a, SHORT)
        eq([few(q.said[-1], "dropped", "check", "voted"), "check" in q.now[-1]], [{"dropped": "target", "check": None, "voted": True}, False])
    # not a look: played at another limit
    a = game()
    with Asked() as q:
        go(a, SHORT, SHORT, "optimize")
        limit(a, 17)
        go(a, SHORT)
        eq([few(q.said[-1], "check", "voted", "kind"), q.now[-1]["check"]["after"]], [{"check": None, "voted": False, "kind": None}, []])
    # by itself: the same answer and the same entry, asked or not
    for after, event, used in (([48, 48], "failed", [1, 0]), ([60, 60], "passed", [1, 0]), ([None, 48], "looked", []), ([48, None, 48], "failed", [2, 0])):
        out = []
        for ask in (False, True):
            gt = {"gfx": {"A/b": "1", "A/c": "9"}, "check": {"key": "A/b", "also": ["A/d"], "before": "3", "base": 48.0, "target": 60, "limit": 15, "label": "x", "from": "f", "to": "t", "after": after[:-1]}}
            real, m.performance.verdict = m.performance.verdict, lambda rec: {"state": "below"}
            said = {}
            try:
                r = m._check_session(gt, gt["check"], {"target": 60, "limit": 15, "fps": after[-1]}, 45, GOAL, *([said] if ask else []))
            finally:
                m.performance.verdict = real
            out.append(saved([r, gt]))
        eq([out[0], said["check"]["event"], said["check"]["used"]], [out[1], event, used], str(after))
        if event == "looked":
            said["check"]["after"].append(1)
            eq(gt["check"]["after"], after, "it's a copy: nothing of the entry is in the asker's hands")
        if event == "failed":
            eq(said["moved"], [moved("A/b", "1", None, "3"), moved("A/d", None, None, "3")])


@test
def an_estimate_says_so():
    a = game()
    with Asked() as q:
        go(a, POWER, POWER, "optimize")
        with W.at(plugged=True):
            go(a, SHORT, SHORT)
            eq([x["estimate"] for x in q.said], [None, None, "context", "context"])
            eq(few(q.said[-1], "decided"), {"decided": [["gfx", S]]}, "the watts it starts from are nobody's decision here")


@test
def nothing_more_to_try():
    """All at its lowest and at the most watts there are: it's said, and nothing's learned. The votes are gone."""
    a = game(((S, "0"), (R, "0")), limit=30)
    with Asked() as q:
        go(a, SHORT, SHORT)
        eq([few(q.said[-1], "kind", "decided", "moved"), ago(q.said[-1]), q.now[-1]["votes"], q.now[-1]["note"]["kind"]], [{"kind": "cant_reach", "decided": [], "moved": []}, [0, 1], [], "cant_reach"])
        # said again, main.py answers nothing: what's decided is still told
        go(a, SHORT, SHORT)
        eq([q.said[-1]["kind"], ago(q.said[-1])], ["cant_reach", [0, 1]])
    # a step that has nowhere to go
    a, real = game(), m.learn.decide
    m.learn.decide = lambda kinds, ctx: {"kind": "gfx", "key": S, "steps": 0} if len(kinds) > 1 else None
    try:
        with Asked() as q:
            go(a, SHORT, SHORT)
            eq([few(q.said[-1], "kind", "decided", "moved"), ago(q.said[-1]), q.now[-1].get("gfx"), q.now[-1]["votes"]], [{"kind": None, "decided": [], "moved": []}, [0, 1], None, []])
    finally:
        m.learn.decide = real


@test
def room_to_spare_that_isnt_sure():
    """Two sessions that may not have been drawn alike: it decides nothing, and says so."""
    a, real = game(), m.evidence.certain
    m.evidence.certain = lambda sig: False
    try:
        with Asked() as q:
            go(a, SPARE, SPARE)
            eq([few(q.said[-1], "kind", "decided", "votes", "voted"), len(q.now[-1]["votes"])], [{"kind": None, "decided": [], "votes": [], "voted": True}, 2])
    finally:
        m.evidence.certain = real


def fits(said: dict, was: dict, now: dict, first: dict):
    """What's told is what the file says it did, field by field; and all it did is told. was, now: the entry before and after. first: what the entry was worked from (an estimate, or it)."""
    eq(said["watts"], now["watts"] if said["kind"] == "power" else None, "how many watts, and only if it's them")
    for x in said["decided"]:
        f, key = x[0], x[1] if len(x) > 1 else None
        assert now.get(f) is not None and (key is None or (key in now[f] if f in EACH else now[f][-1] == key)), (x, now)
    for x in said["moved"]:
        eq([now["gfx"][x["key"]], (first.get("gfx") or {}).get(x["key"]), x["key"] in (first.get("gfx") or {})], [x["to"], x["was"], x["held"]], "moved")
    told = {(x[0], x[1] if len(x) > 1 and x[0] in EACH else None) for x in said["decided"]} | {("gfx", x["key"]) for x in said["moved"]}
    for f in ONE:
        assert now.get(f) in (None, first.get(f)) or (f, None) in told, (f, first.get(f), now.get(f), said)
    for f in EACH:
        for k, v in (now.get(f) or {}).items():
            assert (first.get(f) or {}).get(k) == v or (f, k) in told, (f, k, said)
    for f in ROW:
        more = collections.Counter(map(str, now.get(f) or [])) - collections.Counter(map(str, first.get(f) or []))
        assert not more or (f, None) in told, (f, more, said)
    had, back = first.get("votes") or [], len(now.get("votes") or [])
    for v in said["votes"]:
        assert v["ago"] == 0 or had[len(had) - v["ago"]] == v["vote"], (v, had)
    if now.get("votes"):
        assert said["voted"] == (now["votes"] != had or back == 8 and all(x == had[0] for x in had) and said["voted"]), (said["voted"], had, now["votes"])


@test
def made_up_lives():
    rnd, kinds = random.Random(21), collections.Counter()
    for life in range(16):
        make = pair if life % 3 == 0 else game
        a = make(((S, rnd.choice("0123")), (R, rnd.choice("0123"))))
        if life % 5 == 4:
            retune(a, lambda g: g.update({HERE: {"watts": 17, "lowered": [23, 21], "spent": "watts", "raised": [R], "gfx": {R: "2"}, "mirrors": {R: [S]}, "place": PLACE}}))
            optimize(a)
        with Asked() as q:
            for _ in range(9):
                x = rnd.choice([SHORT, SHORT, FAR, SPARE, SPARE, SPARE, POWER, STEADY])
                go(a, *[x] * rnd.choice([1, 2, 2]))
                if rnd.random() < 0.7:
                    optimize(a)
                if rnd.random() < 0.05:
                    updated(a)
        for said, was, now in zip(q.said, q.was, q.now):
            if said:
                fits(said, was, now, was)
                kinds[said["kind"]] += 1
                kinds[(said["check"] or {}).get("event")] += 1
                kinds["dropped"] += bool(said["dropped"])
    assert min(kinds[k] for k in ("gfx", "power", "started", "looked", "passed")) >= 5 and kinds["failed"] >= 2, kinds


@test
def asking_changes_nothing():
    """The same lives, asked and not: what's learned, the history, the proofs, the files, the panel, the notices and the log are the same."""
    lines, real, notes = [], m.decky.logger, []

    class Log:
        def __getattr__(self, name):
            return lambda msg, *x, **k: lines.append((name, str(msg)))
    notice = m.Plugin._notice

    async def told(p, a, n):
        notes.append(saved(n))
        return await notice(p, a, n)
    m.decky.logger, m.Plugin._notice = Log(), told
    try:
        for seed in range(6):
            for make in (game, pair):
                out = []
                for on in (False, True):
                    rnd = random.Random(seed)
                    a = make(((S, rnd.choice("0123")), (R, rnd.choice("0123"))))
                    lines.clear()
                    notes.clear()
                    with Asked(on) as q:
                        for _ in range(6):
                            go(a, *[rnd.choice([SHORT, FAR, SPARE, SPARE, POWER, STEADY])] * 2)
                            if rnd.random() < 0.7:
                                optimize(a)
                    eq([bool(x) for x in q.said].count(True) > 0, on)
                    p = m.Plugin()
                    log = [(n, re.sub(rf"{a}|\d{{8}}-\d{{6}}-\d\d|\d{{4}}-\d\d-\d\d \d\d:\d\d", "", x)) for n, x in lines]
                    out.append(W.plain([m._load_tune()[str(a)], B.rows(a), B.run(p.get_game(a, True)), B.run(p.get_optimal(a, GOAL)), m._load_profile(a), m._get_last(a), notes, B.file_of(a).read_text()], a) + [log])
                for name, x, y in zip(("learned", "history", "panel", "optimal", "profile", "last", "notices", "file", "log"), *out):
                    eq(x, y, f"{name} {seed} {make.__name__}")
                assert out[0][6], "something was told to the player"
    finally:
        m.decky.logger, m.Plugin._notice = real, notice


@test
def nobody_asks_in_the_plugin():
    root = Path(__file__).resolve().parent.parent
    tree = ast.parse((root / "main.py").read_text())
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    name = lambda n: n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", None)  # noqa: E731
    eq([[len(n.args), [k.arg for k in n.keywords]] for n in calls if name(n) == "_learn_from"], [[3, ["owner", "opened"]]], "the one call says nothing of it: only whose the session is, and what there was as it was opened")
    eq([ast.unparse(n.args[5]) for n in calls if name(n) == "_check_session"], ["said"], "and step() only hands on what it was given")
    # what's told goes to the one that asked, and nowhere else
    uses = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "said" and isinstance(n.ctx, ast.Load)]
    fns = {f.name: f for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name in ("_learn_from", "_check_session", "_tell")}
    for f in fns.values():
        for n in ast.walk(f):
            if isinstance(n, ast.Call) and any(isinstance(x, ast.Name) and x.id == "said" for x in [*n.args, *[k.value for k in n.keywords]]):
                assert name(n) in ("_tell", "_check_session"), ast.unparse(n)
            if isinstance(n, ast.Return) and n.value is not None and not isinstance(n.value, ast.Call):
                assert "said" not in {x.id for x in ast.walk(n.value) if isinstance(x, ast.Name)}, ast.unparse(n)
    assert uses
    # with nobody asking, nothing of it is worked out: it could break and nobody would know
    real = m._moved, m._tell
    asked = []

    def breaks(*x, **k):
        raise RuntimeError("worked out")
    m._moved, m._tell = breaks, lambda said, **k: asked.append(said)
    try:
        a = pair()
        with Asked(False) as q:
            go(a, SHORT, SHORT, "optimize", SHORT, SHORT)
        eq([q.now[-1]["gfx"], set(asked)], [{S: "3", R: "3"}, {None}])
    finally:
        m._moved, m._tell = real


@test
def one_looks_and_another_asks():
    """The watching bench, put over the same session as who asks: it hands on the question. (It didn't, and the backend only logged that it had failed: nothing was learned.)"""
    errors, real = [], m.decky.logger

    class Log:
        def __getattr__(self, name):
            return (lambda msg, *x, **k: errors.append(str(msg))) if name == "error" else (lambda *x, **k: None)
    m.decky.logger = Log()
    try:
        for first in (True, False):
            a = game()
            with (W.Watch() if first else Asked()) as x, (Asked() if first else W.Watch()) as y:
                q, w = (y, x) if first else (x, y)
                go(a, SHORT, SHORT)
            eq([entry(a)["gfx"], errors, w.said[-1]["real"], w.wrote], [{S: "2"}, [], {"kind": "gfx", "key": S, "steps": -1}, []], first)
            eq(q.said[-1]["decided"], [["gfx", S]], first)
    finally:
        m.decky.logger = real


@test
def what_was_told_is_a_copy():
    a = game()
    with Asked() as q:
        go(a, SHORT, SHORT)
        was = entry(a)
        x = q.said[-1]
        x["votes"][0]["vote"]["as"].append("x")
        x["check"]["after"].append(1)
        x["moved"].clear()
        eq(entry(a), was)
        json.dumps(q.said)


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
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:700])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
