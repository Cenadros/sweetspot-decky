"""An entry of tune.json that's one, and has something in it of a shape nobody here keeps: it's no evidence of anything. The game's panel opens all the same, nothing's estimated from it, whatever else was learned goes on
counting, and reading it doesn't touch the file. Made-up games.  Usage: python3 tests/test_tune_odd.py"""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_tune_turns as T  # noqa: E402  (first: it takes the plugin as it's then)
from origin_bench import m  # noqa: E402
from test_origin_real import B, GOAL, SHORT, SPARE, eq, game, go  # noqa: E402

TESTS = []
W = 16  # watts of the odd entry
GOOD = {"watts": 22, "gfx": {"a": "1"}, "at": 5}
AS = ["1", GOAL, 60]


def test(f):
    TESTS.append(f)
    return f


# {what: it}: over an entry that's right but for it
ODD = {
    "lowered": [1, True, "x", {"a": 1}, ["x"], [None], [{}], [float("nan")], [10 ** 400]],
    "gfx": [["x"], 1, True, "x", {"a": ["x"]}, {"a": {"b": 1}}],
    "unspent": [True, 1, "x", ["x"], {"was": 5}, {"was": ["x"]}, {"as": 7, "was": {}}, {"as": ["1"], "was": {}}, {"as": AS, "was": {"watts": "x"}}, {"as": AS, "was": {"gfx": ["x"]}},
                {"as": AS, "was": {"lowered": 1}}, {"as": AS, "was": {"raised": 1}}],
    "raised": [1, True, "x", {"a": 1}, [["x"]], [1]],
    "mirrors": [1, ["x"], "x", {"a": 1}, {"a": "xy"}, {"a": [["x"]]}],
    "new": [True, 1, "watts", {"watts": 1}, [["x"]], [1]],
    "watts": ["x", True, ["x"], {"a": 1}, float("nan"), float("inf"), 10 ** 400],
    "votes": [1, True, "x", {"a": 1}, [1], ["x"]],
    "check": [1, True, "x", ["x"], {"after": [60]}, {"key": "a", "after": 1}, {"key": "a", "after": ["x"]}, {"key": "a", "also": 1}, {"key": "a", "base": "x"}, {"key": "a", "target": "x"}, {"key": ["a"]}],
    "note": [1, True, "x", ["x"]],
    "cpu_limited": [1, True, "x", ["x"]],
    "floor": ["x", True, ["x"], {"a": 1}],
    "no_raise": [1, True, "x", [["x"]]],
    "dir": [1, ["x"], {"a": 1}],
    "spent": [1, ["x"], {"a": 1}],
}
CASES = [(k, x) for k, xs in ODD.items() for x in xs]


def key(a, fps=60):
    return m._tune_key(GOAL, fps, m._tune_ctx(a, GOAL))


def keep(a, entries):
    d = json.loads(m.TUNE_FILE.read_text()) if m.TUNE_FILE.exists() else {}
    m.TUNE_FILE.write_text(json.dumps({**d, str(a): entries}))


def entry(k, x):
    return {"watts": W, "new": ["watts"], "dir": "down", "gfx": {"a": "2"}, k: x}


def each(f):
    """All of them, and what went wrong with each"""
    bad = []
    for k, x in CASES:
        try:
            f(k, x)
        except Exception as e:  # noqa: BLE001
            bad.append(f"{k}={str(x)[:40]}: {type(e).__name__} {str(e)[:120]}")
    assert not bad, f"{len(bad)} of {len(CASES)}: " + " | ".join(bad[:6])


def read_only(f):
    had = m.TUNE_FILE.read_bytes(), sorted(x.name for x in m.TUNE_FILE.parent.iterdir())
    out = f()
    eq((m.TUNE_FILE.read_bytes(), sorted(x.name for x in m.TUNE_FILE.parent.iterdir())), had, "the file's as it was")
    return out


@test
def as_it_was_seen():
    """The very ones it was seen with: at 60 FPS, and at 45, where it's estimated"""
    a, bad = game(), []
    for more in ({"lowered": 1}, {"gfx": ["x"]}, {"unspent": True}, {"raised": 1}):
        for new in (True, ["watts"]):
            keep(a, {key(a): {"new": new, "watts": W, **more}})
            for fps in (60, 45):
                try:
                    eq(read_only(lambda: m._tune_get(a, GOAL, fps)), {})
                except Exception as e:  # noqa: BLE001
                    bad.append((more, new, fps, f"{type(e).__name__} {e}"[:90]))
    assert not bad, bad


@test
def its_read_and_isnt_evidence():
    """At its own target, below it, and in another place: as if it weren't there, with the limits that can't be here too (raw)"""
    a = game()

    def one(k, x):
        keep(a, {key(a): entry(k, x)})
        elsewhere = [m._here()["screen"], [640, 360], True]
        for raw in (False, True):
            eq([read_only(lambda: m._tune_get(a, GOAL, fps, ctx, raw)) for fps, ctx in ((60, None), (45, None), (60, elsewhere))], [{}, {}, {}], raw)
    each(one)


@test
def the_ones_from_before():
    """The same in one learned by the FPS stop alone, at its own and below"""
    a = game()

    def one(k, x):
        for stop in (60, 90):
            keep(a, {f"{GOAL}@{stop}": entry(k, x)})
            eq([read_only(lambda: m._tune_get(a, GOAL, fps)) for fps in (60, 45)], [{}, {}], stop)
    each(one)


@test
def whats_right_goes_on_counting():
    """With a good one next to it, it's the good one that's read and estimated from: just as with the odd one gone"""
    a, me, up = game(), None, None
    me, up = key(a), key(a, 90)

    def one(k, x):
        for odd_at, good_at in ((me, up), (up, me)):
            keep(a, {good_at: GOOD})
            want = [m._tune_get(a, GOAL, fps) for fps in (45, 60, 90)]
            assert any(w.get("watts") for w in want), want
            keep(a, {odd_at: entry(k, x), good_at: GOOD})
            eq([read_only(lambda: m._tune_get(a, GOAL, fps)) for fps in (45, 60, 90)], want)
    each(one)


@test
def the_panel_opens():
    """What get_game and get_optimal tell, whichever it is, and nothing of it in there"""
    a = game()
    keep(a, {})
    p = m.Plugin()
    want = B.run(p.get_game(a))["tune"]

    def one(k, x):
        keep(a, {key(a): entry(k, x)})
        got = read_only(lambda: (B.run(p.get_game(a)), B.run(p.get_optimal(a, GOAL))))
        eq(got[0]["tune"], want)
        assert got[1] is not None
    each(one)


@test
def it_learns_all_the_same():
    """A session's learned from as if there were nothing there, and what there was is kept whole first; the other entries stay as they were"""
    clean = game()
    go(clean, SPARE)
    go(clean, SPARE)

    def said(a):
        return {k: v for k, v in m._load_tune()[str(a)][key(a)].items() if k in ("watts", "new", "dir", "lowered", "gfx", "raised")}
    want = said(clean)
    assert want.get("watts"), want
    bad = []
    for k, xs in ODD.items():
        a = game()
        other = {"calidad@=60|x|?|?": entry(k, xs[0]), "odd": 5}
        keep(a, {key(a): entry(k, xs[0]), **other})
        had, before = json.loads(m.TUNE_FILE.read_text())[str(a)], set(m.TUNE_FILE.parent.glob("tune.json.damaged-*"))
        try:
            go(a, SPARE)
            go(a, SPARE)
            eq(said(a), want)
            now = json.loads(m.TUNE_FILE.read_text())[str(a)]
            eq({n: now.get(n) for n in other}, other)
            new = set(m.TUNE_FILE.parent.glob("tune.json.damaged-*")) - before
            eq([json.loads(x.read_text())[str(a)] for x in new], [had], "kept once, whole")
        except Exception as e:  # noqa: BLE001
            bad.append(f"{k}: {type(e).__name__} {str(e)[:200]}")
    assert not bad, bad


@test
def a_key_that_isnt_a_number():
    a = game()
    good, tail = key(a), key(a).partition("|")[2]
    for fps in ("²", "9" * 5000, "x", ""):
        keep(a, {f"{GOAL}@={fps}|{tail}": GOOD, good: GOOD})
        eq(m._tune_get(a, GOAL, 45).get("inherited"), "fps", fps[:5])


@test
def whats_right_is_read_as_ever():
    """All that's kept, by this version or by one before, and what's empty or isn't there: none of it is taken for odd"""
    a = game()
    full = {"watts": W, "gfx": {"a": "1", "b": 2, "c": 0.5, "d": True, "e": None}, "raised": ["a"], "mirrors": {"a": ["b"], "c": None}, "lowered": [18, 20.5], "spent": "watts", "dir": "down", "new": ["watts"],
            "unspent": {"as": [*AS, None, {"x": 1}], "was": {"watts": 18, "gfx": {"a": "0"}, "raised": [], "lowered": [20]}}, "votes": [{"kind": "ok", "fps": 60, "as": None}], "note": {"kind": "x"},
            "cpu_limited": {"label": "x"}, "check": {"key": "a", "also": ["b"], "before": None, "base": 50.5, "target": 60, "limit": None, "after": [51, None]}, "floor": 12, "no_raise": ["a"], "settled": True,
            "settled_as": ["x"], "build": "1", "checked": True, "at": 5, "a_newer_one": {"x": [1]}}
    keep(a, {key(a): full})
    eq(m._ours(json.loads(json.dumps({"x": full}))), {"x": full})
    eq(m._tune_get(a, GOAL, 60).get("watts"), W)
    for k in full:
        for x in ("gone", None, [], {}, False, "", 0):  # (nothing in it: as if it weren't there)
            e = copy.deepcopy(full)
            e.pop(k) if x == "gone" else e.update({k: x})
            keep(a, {key(a): e})
            got = m._tune_get(a, GOAL, 60)
            assert not got.get("watts") if k == "watts" else got.get("watts") == W, (k, x, got)
            m._tune_get(a, GOAL, 45), m._tune_get(a, GOAL, 45, raw=True)


@test
def odd_where_an_old_name_meets_todays():
    """An entry from before Dec 17 is under its goal alone, and takes today's name as the file's read. If either of the two has something odd, or the old one does and it's alone, both stay under the name they have: learning of
    another game writes them back whole, with no copy, and neither what's odd nor what's under the old name is recommended. Both right: today's is the one that counts, as ever"""
    now = f"{GOAL}@{m._fps_stop(m._goal_fps(GOAL))}"
    eq(now, "equilibrado@60")
    b, right = game(), {**GOOD, "watts": 18}
    # [(what there is of the game, what it is once it's written, what's recommended before and after)]
    cases = [({GOAL: GOOD, now: {"gfx": ["x"]}}, None, None),  # (as it was found)
             ({GOAL: GOOD}, {now: GOOD}, 22), ({GOAL: GOOD, now: right}, {now: right}, 18)]
    for k, x in CASES:
        cases += [({GOAL: GOOD, now: entry(k, x)}, None, None), ({GOAL: entry(k, x), now: right}, None, 18), ({GOAL: entry(k, x)}, None, None), ({GOAL: entry(k, x), now: entry(k, x)}, None, None)]
    all_of = dict(enumerate(cases, 7_000_001))  # (only what's learned of them: nobody plays them)
    d = json.loads(m.TUNE_FILE.read_text()) if m.TUNE_FILE.exists() else {}
    m.TUNE_FILE.write_text(json.dumps({**d, **{str(a): had for a, (had, _w, _r) in all_of.items()}}))
    copies = {x.name for x in m.TUNE_FILE.parent.glob("tune.json.damaged-*")}

    def told():
        for a, (had, _w, watts) in all_of.items():
            gt = m._tune_get(a, GOAL)
            eq([gt.get("watts"), gt.get("gfx"), gt.get("new")], [watts, watts and {"a": "1"}, None], had)
    read_only(told)
    for w in (19, 20):  # (and over what it wrote itself)
        assert m._update_tune(b, GOAL, lambda g, w=w: g.update(watts=w) or True)
        now_there = json.loads(m.TUNE_FILE.read_text())
        eq(now_there[str(b)][key(b)]["watts"], w)
        for a, (had, want, _r) in all_of.items():
            eq(json.dumps(now_there[str(a)], sort_keys=True), json.dumps(want or had, sort_keys=True))
        read_only(told)
    eq({x.name for x in m.TUNE_FILE.parent.glob("tune.json.damaged-*")}, copies)
    m.TUNE_FILE.write_text(json.dumps(d))  # (so many games aren't left for the next ones to read)


@test
def an_old_name_says_it_was_played():
    """Something learned of a priority, though it isn't understood and so keeps its old name, says that the game was in use there: its automatic FPS target isn't taken for a new game's. Another priority's says nothing"""
    other = "calidad"
    for has, want in (({}, False), ({GOAL: GOOD}, True), ({GOAL: {"gfx": ["x"]}}, True), ({f"{GOAL}@60": {"gfx": ["x"]}}, True), ({other: {"gfx": ["x"]}}, False), ({"unknown": {"gfx": ["x"]}}, False)):
        a = game()
        (m.APPLIED_DIR / f"{a}.last.json").unlink(missing_ok=True)
        keep(a, has)
        eq(read_only(lambda a=a: m._used_before(a, GOAL, 60)), want, has)


# ---------------------------------------------------------------- and what's recommended, looked at again as its turn comes (test_tune_turns.py)

def left_by(f) -> list:
    """tune.json as another process left it, right before a turn, and the copies there were"""
    left = []

    def does(a):
        f(a)
        left.extend((m.TUNE_FILE.read_bytes(), copies()))
    return [left, does]


def copies() -> set:
    return {x.name for x in m.TUNE_FILE.parent.glob("tune.json.damaged-*")}


def spoils(k, x):
    """What was on offer has something odd in it by then"""
    def does(a):
        d = json.loads(m.TUNE_FILE.read_text())
        for e in d[str(a)].values():
            e[k] = x
        m.TUNE_FILE.write_text(json.dumps(d))
    return does


FEW = [(k, xs[-1] if k == "votes" else xs[0]) for k, xs in ODD.items()]  # (one of each: which are odd is told above)


@test
def odd_by_the_time_a_session_has_its_turn():
    """What it was played with can't be told to be that any more: it neither notes it as in place nor votes, and the file's just what the other one left, with no copy"""
    bad = []
    for at, new in T.WRITES:
        for k, x in FEW:
            left, does = left_by(spoils(k, x))
            T.session(at, new, does)
            if (m.TUNE_FILE.read_bytes(), copies()) != tuple(left):
                bad.append((at, new, k))
    assert not bad, bad


@test
def odd_by_the_time_the_panel_has_its_turn():
    """The same for whoever saw it in place: it isn't noted, and the panel looks again"""
    for who in T.WHO:
        for k, x in FEW:
            o = T.Offered()
            left, does = left_by(spoils(k, x))
            out = o.says(who, lambda: does(o.a))
            eq((m.TUNE_FILE.read_bytes(), copies()), tuple(left), (who, k))
            if who == "panel":
                eq([out, (m._get_last(o.a).get("panel") or {}).get("state")], [False, None], k)


def votes(f, before, applied=False) -> tuple:
    """A session of a game that has that entry (applied: and is played with what's recommended), and f(it) as its vote is about to have its turn → (the game, what the file was right then, the copies there were)"""
    a, real, left = game(), m._update_tune, []
    keep(a, before(a))
    if applied:
        go(a, "optimize")

    def then(app, goal, fn, *x, **k):
        if fn.__name__ == "step" and not left:
            f(a)
            left.extend((json.loads(m.TUNE_FILE.read_text())[str(a)], copies()))
        return real(app, goal, fn, *x, **k)
    m._update_tune = then
    try:
        go(a, SPARE)
    finally:
        m._update_tune = real
    assert left, "it was about to vote"
    return a, *left


def kept_now(a) -> dict:
    return json.loads(m.TUNE_FILE.read_text())[str(a)]


@test
def an_odd_one_put_right_meanwhile():
    """It was odd as the session was looked at, so nothing was recommended; by its turn another process has left one that's right: it isn't what it was played with"""
    for k, x in FEW:
        a, left, had = votes(lambda a: keep(a, {key(a): {"watts": 21, "new": ["watts"]}}), lambda a: {key(a): entry(k, x)})
        eq([kept_now(a), copies()], [left, had], k)


@test
def odd_all_along():
    """Nothing was recommended there as it was opened, and it's the very same: the session votes, over what was odd, that's kept whole first"""
    for k, x in [*FEW, (None, None)]:
        a, left, had = votes(lambda a: None, lambda a: {key(a): entry(k, x) if k else 5})
        eq([v["kind"] for v in kept_now(a)[key(a)]["votes"]], ["spare"], k)
        (new,) = copies() - had
        eq(json.loads((m.TUNE_FILE.parent / new).read_text())[str(a)], left, k)


def played(a, kind, before=None, after=None, reload=False):
    """A session, and what goes on as it's played: before the plugin's loaded again, if it is, and after. → How many votes there are, or None if what's learned of the game is just what was left, with no copy"""
    left = []

    def does(f):
        if f:
            f(a)
        left[:] = [json.loads(m.TUNE_FILE.read_text()).get(str(a)), copies()] if m.TUNE_FILE.exists() else [None, copies()]
    n, launch = len(B.rows(a)), {}
    if reload:
        go(a, kind, p=B.plugin(), end=False)
        launch = {"launch": B.LAUNCH[a], "p": B.plugin(fresh=True)}
        does(before)
    go(a, kind, during=lambda _s: does(after or (None if reload else before)), **launch)
    eq([len(B.rows(a)), B.rows(a)[-1]["id"]["doubt"]], [n + 1, "resumed" if reload else None], "it's recorded all the same")
    now = json.loads(m.TUNE_FILE.read_text()).get(str(a)) if m.TUNE_FILE.exists() else None
    return None if [now, copies()] == left and now is not None else sum(len(e.get("votes") or []) for e in (now or {}).values())


def puts(x):
    """Another version's, that nobody here understands: what there's of the place, or of the whole game (not even entries)"""
    def does(a):
        d = json.loads(m.TUNE_FILE.read_text()) if m.TUNE_FILE.exists() else {}
        m.TUNE_FILE.write_text(json.dumps({**d, str(a): x(a)}))
    return does


COMES = [*((k, lambda a, k=k, x=x: {key(a): entry(k, x)}) for k, x in FEW), ("no entry", lambda a: {key(a): 5}), ("an empty one", lambda a: {key(a): []}), ("no entries", lambda a: ["unexpected"]), ("nothing in it", lambda a: 0)]


@test
def an_odd_one_that_comes_as_its_played():
    """There was nothing as it was opened, and there's something odd by the close: it may be what a newer version recommends. The session neither votes, takes back nor writes, reload or not, and it's left as it is"""
    for name, x in COMES:
        for kind in (SPARE, SHORT):
            eq([played(game(), kind, puts(x)), played(game(), kind, puts(x), reload=True), played(game(), kind, None, puts(x), reload=True)], [None] * 3, (name, kind))
    # nor over it when it comes right as the vote is to be written, or when what was recommended is an estimate, that's still the same
    for k, x in FEW:
        a, left, had = votes(lambda a: keep(a, {key(a): entry(k, x)}), lambda a: {})
        eq([kept_now(a), copies()], [left, had], k)
        above = {**GOOD, "gfx": {}}
        a, left, had = votes(lambda a: keep(a, {key(a, 90): above, key(a): entry(k, x)}), lambda a: {key(a, 90): above}, applied=True)
        eq([kept_now(a), copies()], [left, had], (k, "an estimate"))


@test
def with_nothing_there():
    """The control: there was nothing, and there's nothing. The session votes, reload or not; and next to something odd of another place, that's left as it is"""
    for kind in (SPARE, SHORT):
        eq([played(game(), kind), played(game(), kind, reload=True)], [1, 1], kind)
    for reload in (False, True):
        a, odd = game(), entry("floor", "x")
        elsewhere = {f"{GOAL}@=60|x|1x1|ac": odd}
        had = copies()
        played(a, SPARE, puts(lambda a: elsewhere), reload=reload)
        now = kept_now(a)
        eq([now[f"{GOAL}@=60|x|1x1|ac"], [v["kind"] for v in now[key(a)]["votes"]], copies()], [odd, ["spare"], had], reload)


@test
def odd_as_it_was_opened():
    """And then: the same, it votes over it, but after a reload nobody knows that it's the same; another odd one, it's left as it is; one that's right, it isn't what it was played with"""
    right = lambda a: {key(a): {"watts": 16}}  # noqa: E731
    for name, x in COMES[:4] + COMES[-4:]:
        for reload in (False, True):
            for then, want in ((None, None if reload else 1), (puts(lambda a: {key(a): entry("floor", {"another": 1})}), None), (puts(right), None)):
                a = game()
                puts(x)(a)
                eq(played(a, SPARE, then, reload=reload), want, (name, reload, want))


@test
def right_as_it_was_opened_and_odd_by_the_reload():
    """By any of its fields, also the ones that recommend nothing: what it was opened with isn't there any more"""
    for k, x in FEW:
        for kind in (SPARE, SHORT):
            for new in ({}, {"new": ["watts"]}):
                a = game()
                keep(a, {key(a): {"watts": 16, **new}})
                go(a, "optimize")
                keep(a, {key(a): {"watts": 16, **new}})
                eq(played(a, kind, spoils(k, x), reload=True), None, (k, kind, new))


@test
def another_place_is_odd():
    """What's odd is elsewhere, before or by then: the session votes on what it was played with, and that one's left as it was"""
    for n, (k, x) in enumerate(FEW):
        where = ("calidad@=60|x|?|?", f"{GOAL}@=60|x|1x1|ac")[n % 2]  # (another priority's, or this one's with another screen)
        odd = {where: entry(k, x)}
        for at, new in T.WRITES:
            seen = []

            def does(a):
                d = json.loads(m.TUNE_FILE.read_text())
                d[str(a)].update(odd)
                m.TUNE_FILE.write_text(json.dumps(d))
                seen.append(a)
            had = copies()
            T.session(at, new, does)
            now = kept_now(seen[0])
            eq([now[where], [(e["watts"], e.get("new"), len(e["votes"])) for n, e in now.items() if n not in odd], copies()], [odd[where], [(16, None, 1)], had], (k, at, new))


@test
def its_own_is_odd_and_an_older_one_isnt():
    """What's on offer is what an earlier version learned by the FPS stop alone, for the entry of just this place is odd: it's played with it, noted as in place and voted on, over the odd one, that's kept whole first"""
    for k, x in FEW:
        a, had = game(), copies()
        keep(a, {key(a): entry(k, x), f"{GOAL}@60": {"watts": 16, "new": ["watts"]}})
        was = kept_now(a)
        go(a, "optimize", SPARE)
        e = kept_now(a)[key(a)]
        eq([e["watts"], e.get("new"), [v["kind"] for v in e["votes"]]], [16, None, ["spare"]], k)
        (new,) = copies() - had
        eq([json.loads((m.TUNE_FILE.parent / new).read_text())[str(a)], kept_now(a)[f"{GOAL}@60"]], [was, was[f"{GOAL}@60"]], k)


@test
def odd_by_the_time_one_is_taken_back():
    """An offer from sessions like this one, that doesn't hold: it's taken back, unless it has something odd in it by then. Then it's left as it is"""
    a, recs, real = game(), [], m.Plugin._reconsider
    m.Plugin._reconsider = staticmethod(lambda app, rec, *x, **k: (recs.append(rec), real(app, rec, *x, **k))[1])
    try:
        keep(a, {key(a): {"watts": 16}})
        go(a, "optimize", SHORT)
    finally:
        m.Plugin._reconsider = staticmethod(real)
    un = {"as": m.evidence.same_config(recs[0], plug=False, build=False), "was": {"watts": 16}}
    update = m._update_tune
    for k, x in [(None, None), *FEW]:
        a, left = game(), []
        keep(a, {key(a): {"watts": 16}})
        go(a, "optimize")
        keep(a, {key(a): {"watts": 13, "new": ["watts"], "dir": "down", "spent": "watts", "lowered": [16], "unspent": un}})

        def then(*y, **z):
            if not left and sys._getframe(1).f_code.co_name == "_reconsider":
                if k:
                    spoils(k, x)(a)
                left.extend((kept_now(a), copies()))
            return update(*y, **z)
        m._update_tune = then
        try:
            go(a, SHORT)
        finally:
            m._update_tune = update
        assert left, "it was about to take it back"
        if k:
            eq([kept_now(a), copies()], left, k)
        else:
            eq([kept_now(a)[key(a)].get("new"), kept_now(a)[key(a)]["watts"]], [None, 16], "the control")


@test
def an_odd_one_comes_and_the_offer_is_an_older_ones():
    """What's on offer is under the FPS stop alone, so an odd entry of just this place doesn't change it: it's left as it is all the same, neither noting the offer as in place nor taking it back over it. And the controls:
    with none, and with one that was there as it was opened, that's written over with the file kept first"""
    old, recs, real, update = f"{GOAL}@60", [], m.Plugin._reconsider, m._update_tune
    m.Plugin._reconsider = staticmethod(lambda app, rec, *x, **k: (recs.append(rec), real(app, rec, *x, **k))[1])
    try:
        a = game()
        keep(a, {key(a): {"watts": 16}})
        go(a, "optimize", SHORT)
    finally:
        m.Plugin._reconsider = staticmethod(real)
    un = {"as": m.evidence.same_config(recs[0], plug=False, build=False), "was": {"watts": 16}}
    for kind, offer in ((SPARE, {"watts": 16, "new": ["watts"]}), (SHORT, {"watts": 13, "new": ["watts"], "dir": "down", "spent": "watts", "lowered": [16], "unspent": un})):
        for k, x in FEW:
            for when in ("played", *(("_confirm_new", "step") if kind is SPARE else ("_reconsider",)), "opened", "none"):  # (as it's played, or right before that turn)
                a, waited = game(), []
                keep(a, {old: {"watts": 16}})
                go(a, "optimize")
                both = {old: offer, key(a): entry(k, x)}
                keep(a, both if when == "opened" else {old: offer})
                had = copies()

                def then(app, goal, fn, *y, **z):
                    if when in (sys._getframe(1).f_code.co_name, fn.__name__) and not waited:
                        waited.append(1)
                        keep(a, both)
                    return update(app, goal, fn, *y, **z)
                m._update_tune = then
                try:
                    go(a, kind, **({"during": lambda _s: keep(a, both)} if when == "played" else {}))
                finally:
                    m._update_tune = update
                now, new = kept_now(a), len(copies() - had)
                eq(len(waited), int(when in ("_confirm_new", "step", "_reconsider")), (kind, k, when))
                if when not in ("opened", "none"):
                    eq([now, new], [both, 0], (kind, k, when))
                else:
                    eq([now[key(a)].get("new"), now[key(a)]["watts"], new], [None, 16, int(when == "opened")], (kind, k, when))


def older(a, x=None) -> dict:
    """What's on offer is under the FPS stop alone; x: what there is of just this place"""
    keep(a, {f"{GOAL}@60": {"watts": 16, "new": ["watts"]}, **({} if x is None else {key(a): x})})
    return kept_now(a)


def panel_of(a) -> dict:
    return m._get_last(a).get("panel") or {}


@test
def seen_in_place_and_its_own_isnt_understood():
    """The panel, or what it sees: the older one's being in place tells nothing of one that isn't understood. It's left as it is, before or by its turn, however many times it's said, with no copy; it goes on being on offer, and
    the panel isn't asked to look again. Once that one's right or gone, it's noted as ever"""
    for who in T.WHO:
        for n, (k, x) in enumerate([*FEW, (None, 5), (None, [])]):
            odd = entry(k, x) if k else x
            for late in (False, True):
                o = T.Offered()
                was = older(o.a, None if late else odd)
                had, whole = copies(), m.TUNE_FILE.read_bytes()

                def comes():
                    nonlocal was, whole
                    was = older(o.a, odd)
                    whole = m.TUNE_FILE.read_bytes()
                said, writes, real = [], [], m._set_last
                m._set_last = lambda *y, **z: (writes.append(z), real(*y, **z))[1]
                try:
                    said.append(o.says(who, comes if late else lambda: None))
                    first = len(writes)
                    said += [o.says(who) for _ in range(2)]
                finally:
                    m._set_last = real
                eq([m.TUNE_FILE.read_bytes(), copies(), len(writes)], [whole, had, first], (who, k, x, late))
                eq(m._offered(o.a, GOAL)["gt"].get("new"), ["watts"], (who, k, late))
                if who == "panel":
                    eq([said, panel_of(o.a)["state"]], [[True] * 3, "improve"], (k, x, late))
                else:
                    assert all(e and e["state"]["code"] for e in said), "it answers"
            older(o.a, {"watts": 16, "new": ["watts"]} if n % 2 else None)
            o.says(who)
            eq([kept_now(o.a)[key(o.a)].get("new"), copies()], [None, had], (who, k, "put right" if n % 2 else "gone"))
            if who == "panel":
                eq(panel_of(o.a)["state"], "optimized")


@test
def seen_in_place_over_an_odd_one_and_then():
    """The FPS target or the screen change as it waits: it was seen at another place, so the panel looks again and nothing's kept. The turn can't be had: it isn't kept as optimized either. With nothing odd there, both as ever"""
    for odd in (5, None):
        for name, there in (("_game_fps", 45), ("_tune_ctx", ["own", "1280x720", "ac"])):
            o = T.Offered()
            older(o.a, odd)
            whole, had, real = m.TUNE_FILE.read_bytes(), copies(), getattr(m, name)
            try:
                eq(o.says("panel", lambda: setattr(m, name, lambda *y, **z: there)), False, (odd, name))
            finally:
                setattr(m, name, real)
            eq([m.TUNE_FILE.read_bytes(), copies(), panel_of(o.a)], [whole, had, {}], (odd, name))
        o = T.Offered()
        older(o.a, odd)
        whole, had, real = m.TUNE_FILE.read_bytes(), copies(), m._to_change

        def fails(path, *y):  # (what's learned, and not the game's own record)
            if path == m.TUNE_FILE:
                raise OSError(5, "made up")
            return real(path, *y)
        try:
            eq(o.says("panel", lambda: setattr(m, "_to_change", fails)), True, odd)
        finally:
            m._to_change = real
        eq([m.TUNE_FILE.read_bytes(), copies(), panel_of(o.a)["state"]], [whole, had, "improve" if odd else "optimized"], odd)
        # the game's own record can't be read: it isn't said to be kept, and both are as they were
        o = T.Offered()
        older(o.a, odd)
        whole, had, its = m.TUNE_FILE.read_bytes(), copies(), m._last_file(o.a).read_bytes()

        def fails_too(path, *y):
            if path == m._last_file(o.a):  # noqa: B023
                raise OSError(5, "made up")
            return real(path, *y)
        try:
            o.says("panel", lambda: setattr(m, "_to_change", fails_too))  # noqa: B023
            raise AssertionError("it was hushed")
        except OSError as e:
            eq(e.errno, 5)
        finally:
            m._to_change = real
        eq([m._last_file(o.a).read_bytes(), panel_of(o.a)], [its, {}], odd)
        if odd:
            eq([m.TUNE_FILE.read_bytes(), copies()], [whole, had])


@test
def seen_in_place_and_its_own_is_right_or_isnt_there():
    """The control: an older one's offer is noted in the entry of just this place, that starts from it; one of its own is noted there. The older one's left"""
    for who in T.WHO:
        for own in (None, {"watts": 16, "new": ["watts"]}):
            o = T.Offered()
            older(o.a, own)
            had = copies()
            o.says(who)
            now = kept_now(o.a)
            eq([now[key(o.a)]["watts"], now[key(o.a)].get("new"), now[f"{GOAL}@60"], copies()], [16, None, {"watts": 16, "new": ["watts"]}, had], (who, own))
            eq(m._offered(o.a, GOAL)["gt"].get("new"), None, (who, own))
            if who == "panel":
                eq(panel_of(o.a)["state"], "optimized")


@test
def odd_as_it_was_opened_and_put_right_by_the_reload():
    """Only by a field that recommends nothing: all that does is the same, but it wasn't recommended then. It's neither noted as in place nor voted on"""
    for k, x in FEW:
        if k in m.LEARNED:
            continue
        for new in ({}, {"new": ["watts"]}):
            a = game()
            keep(a, {key(a): {"watts": 16}})
            go(a, "optimize")
            keep(a, {key(a): {"watts": 16, **new, k: x}})
            eq(played(a, SPARE, lambda a: keep(a, {key(a): {"watts": 16, **new}}), reload=True), None, (k, new))


@test
def what_its_estimated_from_is_odd_by_then():
    """What was recommended came from another target's, that can't be gone by any more: it's another recommendation, and there's no vote on it. Next to it, the same with nothing odd"""
    for k, x in [(None, None), *FEW]:
        a, left, had = votes(lambda a: keep(a, {key(a, 90): {**GOOD, "gfx": {}, **({k: x} if k else {})}}), lambda a: {key(a, 90): {**GOOD, "gfx": {}}}, applied=True)
        eq([len(e.get("votes") or []) for n, e in kept_now(a).items() if n == key(a)], [] if k else [1], k)
        if k:
            eq([kept_now(a), copies()], [left, had], k)


def main():
    bad = 0
    for f in TESTS:
        try:
            for x in (m.TUNE_FILE, m.SESSIONS):  # (each with its own games: the ones before it only make every read longer)
                x.unlink(missing_ok=True)
            f()
            print("ok   ", f.__name__, flush=True)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, str(e)[:900], flush=True)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
