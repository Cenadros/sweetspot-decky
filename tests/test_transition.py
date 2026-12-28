"""What's known of an entry as it goes from one state to the next (advisor/transition.py, docs/design/b06/TRANSITION.md), with the real decisions of the plugin's backend on made-up games. The origins' bench
goes on beside it, with its own notes and its own answer. Nothing's kept, shown nor connected.  Usage: python3 tests/test_transition.py"""
import ast
import functools
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import origin_bench as OB  # noqa: E402
import test_origin_real as T  # noqa: E402
import test_group_step as GS  # noqa: E402
import test_raise_applied as X2  # noqa: E402
import test_session_ids as B  # noqa: E402
import test_support_real as X  # noqa: E402
import watch_bench as W  # noqa: E402
from origin_bench import entries, m, origin, saved, who  # noqa: E402
from test_origin_real import FAR, GOAL, HERE, OLD, POWER, R, S, SHORT, SPARE, STEADY, eq, game, go, late, low, limit as limit_, optimize, pair, retune, updated  # noqa: E402, F401

from advisor import support, transition  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def aside(a) -> dict:
    """What was the player's and what the game writes by itself, as main.py has them as it decides"""
    return {"fixed": sorted(m._load_overrides(a).get(GOAL) or {}), "by_the_game": sorted((m._get_last(a) or {}).get("game_sets") or [])}


class Through(X.Watched):
    """The bench and support.py's contrast as they are, and every change through transition.moved(), with its own notes out as JSON and back."""
    lives: list = []

    def __init__(self):
        super().__init__()
        self.mine, self.more, self.less, self.told, self.calls, self.others, self.lies = {}, [], [], [], [], [], False

    def _note(self, a, way, before, now, was, said, step):
        w, (how, rec, _, word) = who(a, way), OB.NOW.get()
        name = (str(a), w["game"], way)
        rows = m._sessions_all().get(str(a)) or []
        plain = {k: v for k, v in saved(rec).items() if isinstance(v, (str, int, float))}
        row = next((r for r in reversed(rows) if all(r.get(k) == v for k, v in plain.items())), None) if step else None
        event = transition.SESSION if step else transition.BACK if how == "again" and said else transition.OTHER
        given = saved([self.mine.get(name), before, was, now, w, event, word if step else None, row, rows, X.where(a), aside(a)])
        kept = saved(given)
        r = transition.moved(*given)
        assert given == kept, "nothing it's given is touched"
        assert set(r) == {"notes", "credited", "why"} and set(r["notes"]) <= {"origin", "support", "check", "unspent"}, r
        super()._note(a, way, before, now, was, said, step)
        self.lies |= bool(step and word != self.true)
        self.mine[name] = saved(r["notes"])
        self.calls.append(given)
        self.told.append({"kind": word.get("kind") if step else event, "credited": r["credited"], "why": r["why"]})
        # what it knows, the bench has to know: never more. And less, only if it says what's missing
        ours, theirs = (dict(flat(origin.known(e, w))) for e in ({**now, "origin": r["notes"].get("origin")}, {**now, "origin": self.notes[name].get("origin")}))
        self.more += [(self.told[-1], k) for k, v in ours.items() if v and not theirs.get(k)]
        self.less += [(self.told[-1], k) for k, v in theirs.items() if v and not ours.get(k)]
        x, y = (dict(origin._said({**now, "origin": n.get("origin")})) for n in (r["notes"], self.notes[name]))
        for k in {*x, *y}:  # (and of the same session)
            for one, other in zip(*(v if isinstance(v, list) else [v] for v in (x.get(k), y.get(k)))):
                self.others += [(self.told[-1], k)] if one and other and one != other else []
        if step:
            assert r["credited"] is None or (r["why"] is None) == r["credited"], r

    def __exit__(self, *x):
        super().__exit__(*x)
        Through.lives.append(self)
        assert not self.more, ("it believes what the bench doesn't", self.more[:3])


def flat(x, at=()):
    for k, v in x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ():
        if isinstance(v, (dict, list)):
            yield from flat(v, (*at, k))
        else:
            yield (*at, k), v


def notes(o, a, way=HERE) -> dict:
    return o.mine.get((str(a), who(a, way)["game"], way)) or {}


def known(o, a, way=HERE) -> dict:
    return {k: v for k, v in origin.known({**entries(a)[way], "origin": notes(o, a, way).get("origin")}, who(a, way)).items() if v not in ([], {})}


def by(o, a, field, key=None, way=HERE):
    """Which session a value says it's of: its place among the game's."""
    x = (notes(o, a, way).get("origin") or {}).get(field)
    x = (x or {}).get(key) if key else x
    n = lambda y: T.sids(a).index(y["sid"]) + 1 if y else None  # noqa: E731
    return [n(y) for y in x] if isinstance(x, list) else n(x)


def said(o) -> list:
    return [(x["kind"], x["credited"], x["why"]) for x in o.told if x["credited"] is not None]


def clear_history():
    m.SESSIONS.write_text("{}")
    m.TUNE_FILE.write_text("{}")
    m.EVIDENCE.write_text(json.dumps(m.proofs.empty()))


@test
def the_same_as_the_bench_in_all_its_lives():
    """All of the origins' bench's own lives. It never knows what the bench doesn't, and it only knows less where what main.py says was made false, or it says what's missing."""
    real, T.Origins, Through.lives = T.Origins, Through, []
    try:
        for f in T.TESTS:
            f()
            clear_history()
    finally:
        T.Origins = real
    lied = [o for o in Through.lives if o.lies]
    told = [x for o in Through.lives for x in said(o)]
    eq({k for k, credited, _ in told if credited}, {"gfx", "power", "settled", "checked", "undo"}, "each kind of decision was signed")
    assert {k for k, credited, _ in told if not credited} >= {"gfx", "power", "settled", "undo"}, "and each was refused some time"
    assert {why for *_, why in told} >= {None, "missing", "unproven", "taken"}, {why for *_, why in told}
    eq([x for o in Through.lives if o not in lied for x in o.less], [], "with all the sessions there, it knows as much")
    eq([x for o in Through.lives for x in o.others], [], "and of the same session")
    assert all(any(x["credited"] is False for x in o.told) for o in Through.lives if o.less), "and where it's made false, it says that it isn't signed"


@test
def from_nothing():
    """The first session teaches nothing, and the second decides: its values are its own, on each kind of file. With none of its sessions in the history, nobody's."""
    for name, make in {"ini": game, "json": W.in_json, "unreal": W.unreal, "pair": pair}.items():
        a = make()
        with Through() as o:
            go(a, SHORT)
            eq([known(o, a), said(o), set(notes(o, a))], [{}, [], {"support"}], name)
            go(a, SHORT)
            e = entries(a)[HERE]
            eq([said(o), known(o, a), {by(o, a, "gfx", k) for k in e["gfx"]}], [[("gfx", True, None)], {"gfx": dict.fromkeys(e["gfx"], True)}, {2}], name)
            eq([set(notes(o, a)), set(notes(o, a)["check"]), set(notes(o, a)["check"]["fresh"])], [{"origin", "support", "check"}, {"fresh"}, set(e["gfx"])], f"{name}: it goes back to nothing the entry had")


def raises(theirs=(), games=(), group=False, kind=SHORT):
    """Two raised apart, or as one, and what's the player's or the game's by the time it falls short: → (what moved() was given as it decided, the way back's keys)"""
    a = X2.two_and_one(X2.LOW) if group else game(X2.LOW)
    with Through() as o:
        go(a, "optimize", SPARE, SPARE, *(() if group else ("optimize", SPARE, SPARE)))
        for k, v in theirs:
            X2.own(a, k, v)
        go(a, "optimize")
        X2.by_the_game(a, *games)
        go(a, kind, kind)
    eq(o.told[-1]["kind"], "gfx")
    return a, o


def one_by_one(given, x, how):
    """Not signed: nothing it decided is, and what was known goes on being"""
    r, sid = transition.moved(*x), given[7]["id"]["sid"]
    eq([r["credited"], r["why"], sid in json.dumps(r["notes"].get("origin") or {})], [False, "said", False], how)
    assert {k for k, v in flat(origin.known({**x[3], "origin": r["notes"].get("origin")}, x[4])) if v} <= {k for k, v in flat(origin.known({**x[2], "origin": support._dict(x[0]).get("origin")}, x[4])) if v}, how


@test
def a_raise_thats_not_the_last():
    """R is raised, then S, and by the time it falls short S is the player's, or the game writes it: R goes back, and it's signed, for it's shown that S couldn't. NEGATIVE CONTROLS: without being told, told otherwise, or with anything in what's said that doesn't go with it, nobody's"""
    for name, k in (("theirs, the same", {"theirs": [(S, "1")]}), ("theirs, another", {"theirs": [(S, "2")]}), ("the game's", {"games": [S]})):
        a, o = raises(**k)
        eq([said(o)[-1], entries(a)[HERE]["raised"], entries(a)[HERE]["no_raise"], entries(a)[HERE]["gfx"]], [("gfx", True, None), [S], [R], {R: "0", S: "1"}], name)
        n = len(T.sids(a))
        eq([by(o, a, "gfx", R), by(o, a, "no_raise"), by(o, a, "gfx", S), by(o, a, "raised")], [n, [n], 4, [4]], f"{name}: and what was of the other is still of the one that raised it")
        given = o.calls[-1]
        eq([given[2]["raised"], given[6]["taken"]], [[R, S], ["raised", R]])
        f = given[9][S][0][0]
        for told in (None, {}, "x", {"by_the_game": [S]}, {"by_the_game": [f"{{user}}/Docs/other.ini::{S}"]}, {"fixed": [S], "by_the_game": [f"{f}::{R}"]}, {"fixed": [S], "by_the_game": [f"other::{R}"]}, {"fixed": []}, {"fixed": [R]}, {"fixed": "S"}, {"fixed": [None, 3, {}]}):
            one_by_one(given, [*saved(given[:10]), told], f"{name}: told {told!r}")
        one_by_one(given, saved(given[:10]), f"{name}: not told")
        if name == "the game's":
            one_by_one(given, [*saved(given[:9]), None, saved(given[10])], "nor where each is written")
        for change in (lambda x: x[6]["moved"][0].update(played="0"), lambda x: x[6]["moved"][0].update(held=False), lambda x: x[6]["moved"][0].pop("played"), lambda x: x[3].update(raised=[]), lambda x: x[3].update(raised=[R, S]),
                       lambda x: [x[n]["raised"].append(T.T) for n in (1, 2, 3)], lambda x: [x[n]["raised"].append(99) for n in (1, 2, 3)], lambda x: [x[n].update(mirrors={S: [T.T]}) for n in (1, 2, 3)] if name != "the game's" else x[6].update(taken=None)):
            x = saved(given)
            change(x)
            one_by_one(given, x, name)


@test
def it_goes_by_its_own_place_in_the_row():
    """Whether it's known who raised it is asked of the one that goes back, by its own place. And of a later one that's the player's, to know that it was raised by itself"""
    given = raises(theirs=[(S, "1")])[1].calls[-1]
    for lost, why in ((0, "taken"), (1, "said")):  # (of the later one: nobody saw whether others went along with it, that aren't theirs)
        x = saved(given)
        x[0]["origin"]["raised"][lost] = None
        r = transition.moved(*x)
        eq([r["credited"], r["why"]], [False, why], lost)
        eq(r["notes"]["origin"].get("raised"), [x[0]["origin"]["raised"][1]] if lost == 0 else None)
    given = raises(games=[S])[1].calls[-1]  # what the game writes is out of the way whoever raised it
    x = saved(given)
    x[0]["origin"]["raised"][1] = None
    eq(transition.moved(*x)["credited"], True)


@test
def the_rest_of_a_group_going_back():
    """Raised as one and one of them the player's: it's the last raise, and it goes back. As one raised after another, it's only out of the way if all of it is theirs"""
    for theirs in (S, R):
        a, o = raises(theirs=[(theirs, "1")], group=True)
        eq([said(o)[-1], entries(a)[HERE]["gfx"]], [("gfx", True, None), {S: "0", R: "0"}], theirs)
    x = saved(raises(theirs=[(S, "1")])[1].calls[-1])
    for n in (1, 2, 3):
        x[n]["mirrors"] = {S: [T.T]}
    seen = origin._new(x[4], x[0]["origin"]["raised"][1]["sid"], "mirrors", S, [T.T])
    for fixed, note, credited in (([S], seen, False), ([S, T.T], seen, True), ([S, T.T], None, False)):
        y = saved(x)
        y[0]["origin"]["mirrors"] = {S: note} if note else {}
        eq(transition.moved(*y[:10], {"fixed": fixed, "by_the_game": []})["credited"], credited, (fixed, bool(note)))
    # what went along is gone from the entry, and its value still says it's of the session that raised that one: it wasn't by itself. CONTROL: of another session, it says nothing
    given = raises(theirs=[(S, "1")])[1].calls[-1]
    for sid, credited in ((given[0]["origin"]["raised"][1]["sid"], False), ("another", True)):
        y = saved(given)
        for n in (1, 2, 3):
            y[n]["gfx"][T.T] = "1"
        y[0]["origin"]["gfx"][T.T] = origin._new(y[4], sid, "gfx", T.T, "1")
        eq(transition.moved(*y)["credited"], credited, sid)


@test
def what_the_game_writes_doesnt_go_back():
    """The only one raised, and the game took it over: main.py says it goes back, and Optimize doesn't write it. Told, it isn't signed; not told, nobody could know, as before"""
    a = game(((S, "1"), (R, "0")))
    with Through() as o:
        go(a, "optimize", SPARE, SPARE, "optimize")
        X2.by_the_game(a, R)
        go(a, SHORT, SHORT)
    eq([entries(a)[HERE]["no_raise"], said(o)[-1]], [[R], ("gfx", False, "said")])
    eq(transition.moved(*saved(o.calls[-1])[:10])["credited"], True)


@test
def whats_all_the_players_doesnt_go_back():
    """The last raise, by itself or as one, told that all that went back is the player's by now: nothing of it is Optimize's to take back, and it isn't signed. CONTROLS: nobody's, another one the player's, a part of the group free, and not told"""
    a = game(((S, "1"), (R, "0")))
    with Through() as o:
        go(a, "optimize", SPARE, SPARE, "optimize", SHORT, SHORT)
    group = [raises(theirs=[(k, "1")], group=True)[1].calls[-1] for k in (S, R)]
    for given, went in ((o.calls[-1], [R]), *((x, sorted([S, R])) for x in group)):
        eq([sorted(x["key"] for x in given[6]["moved"]), transition.moved(*given)["credited"]], [went, True])
        eq(transition.moved(*saved(given[:10]))["credited"], True, "not told")
        for fixed in ([], [T.T], *([[k] for k in went] if went[1:] else [[S]])):
            eq(transition.moved(*saved(given[:10]), {"fixed": fixed, "by_the_game": []})["credited"], True, (went, fixed))
        for fixed in (went, [*went, T.T], set(went)):
            one_by_one(given, [*saved(given[:10]), {"fixed": fixed, "by_the_game": []}], (went, fixed))


@test
def a_damaged_row_shows_nothing():
    """The last raise goes back, with something in the row that isn't a setting's key, before or after, or an aside that isn't as it should be: nobody's, whether the game writes it or not, and nothing's thrown. It's what let the game's one through.
    CONTROLS: whole, nobody's is signed and the game's isn't; and with another key before it, the same"""
    a = game(((S, "1"), (R, "0")))
    with Through() as o:
        go(a, "optimize", SPARE, SPARE, "optimize")
        X2.by_the_game(a, R)
        go(a, SHORT, SHORT)
    games, free = saved(o.calls[-1]), saved(o.calls[-1])
    free[10] = {"fixed": [], "by_the_game": []}
    eq([games[2]["raised"], games[3]["raised"], games[10]["by_the_game"]], [[R], [], [f"{games[9][R][0][0]}::{R}"]])

    def with_(given, junk, at=0):
        x = saved(given)
        for n in (1, 2, 3):
            x[n]["raised"].insert(at, junk)
        x[0]["origin"]["raised"].insert(at, None)
        return x
    for given, credited in ((games, False), (free, True)):
        eq(transition.moved(*given)["credited"], credited)
        eq(transition.moved(*with_(given, "abc"))["credited"], credited, "another key")
        for junk in ("", " ", "\t\n", 99, {}, [], None, True, 1.5, [R], {R: R}):
            one_by_one(given, with_(given, junk), f"before it: {junk!r}")
            one_by_one(given, with_(given, junk, 1), f"after it: {junk!r}")
        for n, rows in ((2, (None, R, {}, {R: 1}, 7, [], [[R]])), (3, (None, "x", {}, 7, [99], [None], ["abc"], [""], [" "], [R]))):
            for row in rows:
                x = saved(given)
                x[n]["raised"] = row
                one_by_one(given, x, f"{n}: {row!r}")
        for told in ("x", [], 7, True, {}, {"fixed": []}, {"by_the_game": []}, *({"fixed": [], "by_the_game": [v]} for v in (S, "", " ", "::", "f::", "f:: ", f"::{S}", f" ::{S}")), *({"fixed": [], "by_the_game": [], k: v} for k in ("fixed", "by_the_game") for v in (None, "x", {}, 7, [99], [None], [{}], [[R]], [""], [" "], [S, "\t"]))):
            one_by_one(given, [*saved(given[:10]), told], f"told {told!r}")
        # sets, as main.py has them, are as good as lists
        eq(transition.moved(*saved(given[:10]), {k: set(v) for k, v in given[10].items()})["credited"], credited)
        for along in ([], "", "x", 7, [R], {R: "x"}, {R: {}}, {S: [99]}, {S: [""]}, {R: [" "]}, {"": [S]}, {" ": None}):
            x = saved(given)
            for n in (1, 2, 3):
                x[n]["mirrors"] = along
            one_by_one(given, x, f"along {along!r}")
        for junk in ("", " ", 99, None, {}):
            x = saved(given)
            x[3]["no_raise"].insert(0, junk)
            one_by_one(given, x, f"no_raise {junk!r}")
        for rows in (["abc", R], [R, "abc"], [R, R]):  # (not the ones there were and that one)
            x = saved(given)
            x[3]["no_raise"] = rows
            one_by_one(given, x, f"no_raise {rows!r}")
        for n_ in (1, 19, 20, 25):  # CONTROL: more there before, cut as main.py cuts it
            x = saved(given)
            for n in (1, 2):
                x[n]["no_raise"] = [f"k{i}" for i in range(n_)]
            x[3]["no_raise"] = [*x[2]["no_raise"], R][-20:]
            eq(transition.moved(*x)["credited"], credited, n_)
        for junk in (T.T, "", " "):  # (one that went back with it, all the rest of what's said and written agreeing. CONTROL: a good key)
            x = saved(given)
            for n in (1, 2):
                x[n]["gfx"][junk] = "1"
            x[3]["gfx"][junk] = "0"
            x[6]["moved"].append({**x[6]["moved"][0], "key": junk})
            x[6]["decided"].append(["gfx", junk])
            if junk == T.T and credited:
                eq(transition.moved(*x)["credited"], True)
            else:
                one_by_one(given, x, f"moved {junk!r}")
        x = saved(given)  # CONTROL: one that goes along and that the entry said nothing of, as an earlier version left them
        x[3]["gfx"][T.T] = "0"
        x[6]["moved"].append({"key": T.T, "was": None, "held": False, "to": "0"})
        x[6]["decided"].append(["gfx", T.T])
        eq(transition.moved(*x)["credited"], credited)
        for change in (lambda x: [x[6]["moved"].append(dict(x[6]["moved"][0])), x[6]["decided"].append(["gfx", R])], lambda x: x[6]["moved"][0].update(held=False), lambda x: x[6]["moved"][0].update(held="yes"), lambda x: x[6]["moved"][0].pop("held"),
                       lambda x: x[6]["moved"][0].pop("was"), lambda x: x[6]["moved"][0].update(was="9"), lambda x: [x[n]["gfx"].update({R: "0"}) for n in (1, 2)],
                       lambda x: [[x[n]["gfx"].update({R: "0"}) for n in (1, 2)], x[6]["moved"][0].update(was="0", played="0")], lambda x: [x[n]["gfx"].pop(R) for n in (1, 2)], lambda x: [x[n].update(gfx="x") for n in (1, 2)],
                       lambda x: [[x[n]["gfx"].update({R: None}) for n in (1, 2)], x[6]["moved"][0].pop("was")], lambda x: [[x[n]["gfx"].update({R: None}) for n in (1, 2)], x[6]["moved"][0].update(was=None)]):
            x = saved(given)
            change(x)
            one_by_one(given, x, "said twice, or not what the entry had, or nothing went back")

    def noted(given, along, games_, places):
        x = saved(given)
        for n in (1, 2, 3):
            x[n]["mirrors"] = along
        x[9], x[10] = places, {"fixed": [], "by_the_game": games_}
        return x
    places = free[9]
    eq(transition.moved(*noted(free, None, [], places))["credited"], True)
    # the entry says that T went along, and what's said to have moved leaves it out: with T the game's, it isn't signed. CONTROL: with another one the game's, it is, if it's told where T is written
    whole = {**places, T.T: [["f", T.T]]}
    for games_, at, credited in (([f"f::{T.T}"], whole, False), ([f"f::{S}"], whole, True), ([f"f::{S}"], places, False)):
        eq(transition.moved(*noted(free, {R: [T.T]}, games_, at))["credited"], credited, games_)
    # the game writes its second place, that has another name: by where it's written, and if that isn't told, nobody knows. CONTROL: with nothing the game's there's nothing to look at
    second = {**places, R: [*places[R], ["f", "Other"]]}
    eq(transition.moved(*noted(free, None, ["Other"], second))["credited"], False, "without its file it can't be told apart")
    for at, credited in ((second, False), (places, True), (None, False), ({}, False), ("x", False), ({**places, R: "x"}, False), ({**places, R: [99]}, False), ({**places, R: [*places[R], 99]}, False), ({**places, R: [*places[R], ["f", ""]]}, False), ({**places, R: [*places[R], [" ", R]]}, False)):
        eq(transition.moved(*noted(free, None, ["f::Other"], at))["credited"], credited, str(at))
        eq(transition.moved(*noted(free, None, [], at))["credited"], True, str(at))


def then(f):
    """With main.py as it was till it took no step of what the game writes by itself: what transition.py is still asked not to sign, in notes from then too"""
    @functools.wraps(f)
    def g():
        with X2.before(GS.THEN, as_a_whole=True):
            f()
    return g


def down(values=((S, "3"), (R, "0")), games=(), theirs=None, old=False):
    """S goes down, or doesn't, after two short ones, and Optimize is pressed → (the game, the notes). games: written by the game since before. theirs: (setting, value) the player puts then. old: the check is one of an earlier version's, that didn't say "rest\""""
    a = game(values)
    o = Through()
    with o:
        go(a, "optimize")
        X2.by_the_game(a, *games)
        go(a, SHORT, SHORT, "optimize")
        if old:
            d = json.loads(m.TUNE_FILE.read_text())
            d[str(a)][HERE]["check"].pop("rest")
            m.TUNE_FILE.write_text(json.dumps(d))
        if theirs:
            X2.own(a, *theirs)
            go(a, "optimize")
    return a, o


def more(a, o, *kinds):
    with o:
        for k in kinds:
            go(a, k, "optimize")
    return said(o)


@test
@then
def the_games_own_doesnt_go_down():
    """S by itself, and the game writes it: main.py says it goes to 2, and Optimize leaves it at 3. It isn't signed, nor is what the check says of a step that never was. CONTROLS: nobody's, another one the game's, and not told, as before"""
    for games, wrote_, credited in (((S,), "3", False), ((), "2", True), ((R,), "2", True)):
        for kind, end, holds in ((SHORT, "undo", "cpu_limited"), (STEADY, "checked", "checked")):
            a, o = down(games=games)
            eq([X2.wrote(a), entries(a)[HERE]["gfx"], said(o)], [(wrote_, "0"), {S: "2"}, [("gfx", credited, None if credited else "said")]], games)
            eq([known(o, a), "step" in (notes(o, a).get("support") or {})], [{"gfx": {S: credited}} if not credited else {"gfx": {S: True}}, True], games)
            first = o.calls[-1]
            told = more(a, o, kind, kind)
            eq([told[1][:2], bool(entries(a)[HERE].get(holds)), known(o, a).get(holds)], [(end, credited), True, credited], (games, end))
            # not told: the step is signed, as before
            eq(transition.moved(*saved(first[:10]))["credited"], True)
            # told of it only as the check ends, for the game took it over since: nor then
            if credited:
                x = saved(o.calls[-1])
                eq([transition.moved(*x)["credited"], transition.moved(*x[:10])["credited"]], [True, True])
                for whose in ({"fixed": [], "by_the_game": [f"{x[9][S][0][0]}::{S}"]}, {"fixed": [S], "by_the_game": []}, "x", {"fixed": []}, {"fixed": [""], "by_the_game": []}, {"fixed": [], "by_the_game": [S]}):
                    one_by_one(x, [*x[:10], whose], (end, whose))


@test
@then
def an_old_check_of_what_the_player_set_since():
    """The check is from before they said "rest", and main.py goes on with it though S is the player's by now. At another value the looks aren't of the step; at the very same (2) all agrees, and it was signed. CONTROLS: the same check with nothing of theirs, with R theirs, and not told"""
    for kind, end, holds in ((SHORT, "undo", "cpu_limited"), (STEADY, "checked", "checked")):
        for theirs, why in (((S, "2"), "said"), ((S, "1"), "said"), ((S, "3"), "said"), (None, None), ((R, "0"), None)):
            a, o = down(theirs=theirs, old=True)
            told = more(a, o, kind, kind)
            eq([told, bool(entries(a)[HERE].get(holds)), known(o, a).get(holds)], [[("gfx", True, None), (end, why is None, why)], True, why is None], (end, theirs))
            if theirs == (S, "2"):
                eq(transition.moved(*saved(o.calls[-1][:10]))["credited"], True, "as it was: nobody told it")
        # one of today's is let go as soon as it's theirs: there's nothing to sign
        a, o = down(theirs=(S, "2"))
        eq([more(a, o, kind, kind)[1:], entries(a)[HERE].get("cpu_limited"), entries(a)[HERE].get("checked")], [[("power", True, None)] if kind == SHORT else [], None, None], "the same two sessions vote")


@test
@then
def what_comes_after_a_step_that_never_was():
    """What main.py does today with it, to be mended there or not (APPLIED.md, "A step down that Optimize doesn't write"). The power is only what's proposed: nothing's applied"""
    low, other = ((S, "3"), (R, "0")), ((S, "3"), (R, "2"))
    # it says that lowering didn't help, and there it stays: no more watts, and R isn't lowered either
    for values in (low, other):
        a, o = down(values, games=[S])
        told = more(a, o, *[SHORT] * 8)
        e = entries(a)[HERE]
        eq([told, X2.wrote(a), e["gfx"], bool(e["cpu_limited"]), e.get("watts"), e["note"]["kind"]], [[("gfx", False, "said"), ("undo", False, "said")], ("3", values[1][1]), {S: "3"}, True, None, "cause_pending"])
        eq([known(o, a)["cpu_limited"], known(o, a)["gfx"]], [False, {S: False}], "and none of it is said to be known")
    # with it the player's since the start: R, if it can, and if not the watts, that are signed
    a = game(other)
    with Through() as o:
        go(a, "optimize")
        X2.own(a, S, "3")
        go(a, SHORT, SHORT, "optimize")
    eq([X2.wrote(a), said(o)], [("3", "1"), [("gfx", True, None)]])
    a = game(low)
    with Through() as o:
        go(a, "optimize")
        X2.own(a, S, "3")
        go(a, SHORT, SHORT)
    eq([entries(a)[HERE]["watts"], said(o)], [17, [("power", True, None)]])
    # an old check, and S theirs since: the watts come with their own votes, and they're signed. One of today's: two sessions before
    for old, n in ((True, 4), (False, 2)):
        a, o = down(theirs=(S, "3"), old=old)
        told = more(a, o, *[SHORT] * (n - 1))
        eq([entries(a)[HERE].get("watts"), told[-1][0] != "power"], [None, True], (old, "not yet"))
        told = more(a, o, SHORT)
        eq([entries(a)[HERE]["watts"], told[-1], known(o, a)["watts"]], [17, ("power", True, None), True], old)
        eq(known(o, a).get("cpu_limited"), False if old else None)


@test
def whats_mended():
    """The game's since before, the game's once the step is written, and the player's since with an old check: as it was, as it is, and with only a part of it. CONTROL: nobody's is the same"""
    def after(values, whose, n):
        a, o = down(values, games=[S] if whose == "game" else (), theirs=(S, "3") if whose == "old" else None, old=whose == "old")
        if whose == "taken":
            X2.by_the_game(a, S)
        told, e = more(a, o, *[SHORT] * n), entries(a)[HERE]
        lie = any(k != "gfx" and k != "power" and not c for k, c, _ in told)  # something was concluded, of a check that wasn't Optimize's
        return {"lie": lie, "R": (e.get("gfx") or {}).get(R), "lowered R": (e.get("check") or {}).get("key") == R, "watts": e.get("watts")}
    low, other = ((S, "3"), (R, "0")), ((S, "3"), (R, "2"))
    sessions, nothing = {"game": 0, "taken": 2, "old": 2}, {"R": None, "lowered R": False, "watts": None}
    for whose, n in sessions.items():
        with X2.before(GS.THEN, as_a_whole=True):
            for values in (low, other):  # as it was: a false word, and nothing comes of it, but the watts with an old check and nothing left to lower
                eq(after(values, whose, 6), {"lie": True, **nothing, "watts": 19 if whose == "old" and values == low else None}, whose)
        # as it is: with nothing else to lower, the watts only if it's the player's. What the game writes could still go down
        eq(after(low, whose, n), {"lie": False, **nothing, "watts": 17 if whose == "old" else None}, whose)
        eq(after(other, whose, n), {"lie": False, "R": "1", "lowered R": True, "watts": None}, whose)
    with X2.before(GS.THEN[2:], as_a_whole=True):  # with no step of it, but its check going on: what's under way still ends so
        eq([after(other, w, 2)["lie"] for w in sessions], [False, True, True])
    with X2.before(GS.THEN[3:], as_a_whole=True):
        eq([after(other, w, 2)["lie"] for w in sessions], [False, False, True])

    def right(make, *kinds, old=False):  # what's Optimize's: all that's learned, written and signed
        a = make()
        with Through() as o:
            go(a, "optimize", SHORT, SHORT, "optimize")
            if old:
                d = json.loads(m.TUNE_FILE.read_text())
                d[str(a)][HERE]["check"].pop("rest")
                m.TUNE_FILE.write_text(json.dumps(d))
        more(a, o, *kinds)
        e = entries(a)[HERE]
        return [{k: e.get(k) for k in ("gfx", "raised", "no_raise", "checked", "cpu_limited", "watts")}, X2.wrote(a), said(o)]

    def back():
        a = game(X2.LOW)
        with Through() as o:
            go(a, "optimize", SPARE, SPARE, "optimize", SHORT, SHORT, "optimize")
        return [entries(a)[HERE]["gfx"], entries(a)[HERE]["no_raise"], X2.wrote(a), said(o)]
    lives = [lambda v=v, kind=kind, old=old: right(lambda: game(v), *[kind] * 4, old=old) for v in (low, other) for kind in (SHORT, STEADY) for old in (False, True)]
    lives += [lambda kind=kind: right(lambda: X2.two_and_one(((S, "3"), (R, "3"))), *[kind] * 4) for kind in (SHORT, STEADY)] + [back]
    now = [f() for f in lives]
    assert {k for x in now for k, c, _ in x[-1] if c} >= {"gfx", "undo", "checked"}, now
    with X2.before(GS.THEN, as_a_whole=True):
        eq([f() for f in lives], now, "nobody's, today's check or an old one, passed or not, of a group too, and a way back")
    # with the watts at their most, and nothing else to lower: it can't, and the lower FPS
    kinds = []
    for was in (True, False):
        with X2.before(GS.THEN, as_a_whole=True) if was else X2.contextlib.nullcontext():
            a = game(low)
            limit_(a, 35)
            go(a, "optimize")
            X2.by_the_game(a, S)
            go(a, *[SHORT] * 4)
            note = entries(a)[HERE].get("note") or {}
            kinds.append([note.get("kind"), bool(note.get("fps"))])
    eq(kinds, [["cause_pending", True], [None, False]], "S could still go down: neither that it can't, nor the lower FPS")
    # and reaching it: S went on being lowered, only in what's learned
    with X2.before(GS.THEN, as_a_whole=True):
        a, o = down(games=[S])
        told = more(a, o, STEADY, STEADY, *[SHORT] * 4)
    eq([entries(a)[HERE]["gfx"], X2.wrote(a), entries(a)[HERE].get("watts"), {c for _, c, _ in told}], [{S: "0"}, ("3", "0"), None, {False}])


@test
def a_step_thats_partly_somebody_elses():
    """Up or down, some that go together are moved all or none: with any of it the player's or the game's, or its second place, it isn't signed. CONTROLS: another one's, and with one that this priority doesn't write yet"""
    every = decisions()
    for name in ("gfx down", "gfx up", "undo", "checked"):
        given = saved(every[name])
        check = given[2].get("check") or {}
        keys = [x["key"] for x in given[6]["moved"]] or [check["key"], *(check.get("also") or [])]
        places = {**given[9], **{k: given[9].get(k) or [["f", k]] for k in keys}}
        of = lambda fixed=(), games=(), at=places: transition.moved(*saved(given[:9]), at, {"fixed": list(fixed), "by_the_game": list(games)})  # noqa: E731, B023
        eq([of()["credited"], of(["else"])["credited"], of((), ["f::else"])["credited"]], [True] * 3, name)
        for k in keys:
            eq([of([k])["why"], of((), [f"{places[k][0][0]}::{k}"])["why"], of((), [f"elsewhere::{k}"])["why"]], ["said"] * 3, (name, k))
            second = {**places, k: [*places[k], ["f", "Second"]]}
            if name.startswith("gfx"):  # (a check with a place more isn't proved: support.py's)
                eq([of(["else"], (), second)["credited"], of(["Second"], (), second)["why"], of((), ["f::Second"], second)["why"]], [True, "said", "said"], (name, k))
                without_ = {x: v for x, v in places.items() if x != k}
                eq([of(["else"], ["f::else"], without_)["credited"], of([k], (), without_)["why"], of((), [f"f::{k}"], without_)["why"]], [True, "said", "said"], (name, k, "not written yet"))
                for bad in ("x", [], [99], [["f"]], [["f", ""]]):
                    eq([of((), (), {**places, k: bad})["credited"], of(["else"], (), {**places, k: bad})["why"], of((), ["f::else"], {**places, k: bad})["why"]], [True, "said", "said"], (name, k, bad))
        if name.startswith("gfx"):
            for bad in (None, "x", []):
                eq([of((), (), bad)["credited"], of(["else"], (), bad)["why"], of((), ["f::else"], bad)["why"]], [True, "said", "said"], (name, bad))


@test
def undone():
    """A step that didn't help. What the entry had goes back to whose it was, known or not; what it said nothing of is of the session that puts it."""
    a = game()
    with Through() as o:
        go(a, SHORT, SHORT, "optimize", SHORT)
        eq([known(o, a), "check" in notes(o, a)], [{"gfx": {S: True}}, True])
        go(a, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a), by(o, a, "gfx", S), by(o, a, "cpu_limited"), set(notes(o, a))], [{S: "3"}, {"gfx": {S: True}, "cpu_limited": True}, 4, 4, {"origin"}])
    # it had one, and nobody knows whose
    a = game()
    retune(a, lambda g: g.update({HERE: {"gfx": {S: "3"}, "place": ["rog_ally_x", "own", [1920, 1080]]}}))
    with Through() as o:
        go(a, SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a), set(notes(o, a))], [{S: "2"}, {"gfx": {S: True}}, {"origin", "support"}], "the step is its own, and there's nothing to note of what it goes back to")
        go(a, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a)], [{S: "3"}, {"gfx": {S: False}, "cpu_limited": True}], "it's as unknown as it was, though a session of here put it back")
    # it had one learned here: it goes back to being of the session that learned it, not of the one that undoes the step
    a = game()
    with Through() as o:
        go(a, SHORT, SHORT, "optimize")
        updated(a)
        go(a, SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], by(o, a, "gfx", S), set(notes(o, a)["check"])], [{S: "1"}, 4, {"origin"}])
        go(a, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a), by(o, a, "gfx", S), by(o, a, "cpu_limited")], [{S: "2"}, {"gfx": {S: True}, "cpu_limited": True}, 2, 6])


@test
def a_step_whose_notes_were_lost():
    """The check was already there, and nobody noted what it goes back to, or whose it was: what it leaves isn't known."""
    for part in ("check", "support", "origin", "all"):
        a = game()
        with Through() as o:
            go(a, SHORT, SHORT, "optimize", SHORT)
            for n in o.mine.values():
                [n.pop(k, None) for k in ([part] if part != "all" else list(n))]
            go(a, SHORT)
            eq(entries(a)[HERE]["gfx"], {S: "3"})
            want = {"check": ({"gfx": {S: False}, "cpu_limited": True}, ("undo", True, None)), "support": ({"gfx": {S: False}, "cpu_limited": False}, ("undo", False, "missing")),
                    "origin": ({"gfx": {S: False}, "cpu_limited": False}, ("undo", False, "step")), "all": ({"gfx": {S: False}, "cpu_limited": False}, ("undo", False, "missing"))}[part]
            eq((known(o, a), said(o)[-1]), want, part)


@test
def an_offer_taken_back():
    """unspent["was"] is put back with whose it was. With its notes lost, or a part of it, what's put back isn't known: that a session of here took it back says nothing of who learned it."""
    def life():
        a = game()
        go(a, SPARE, SPARE, "optimize", SPARE, SPARE)
        return a
    for lost in (None, "unspent", "origin"):
        with Through() as o:
            a = life()
            n = notes(o, a)
            eq([entries(a)[HERE]["unspent"]["was"]["watts"], set(n["unspent"]["origin"]), by(o, a, "watts")], [13, {"watts", "lowered", "spent"}, 4])
            if lost:
                n.pop(lost)
            go(a, SHORT)
            eq([entries(a)[HERE]["watts"], entries(a)[HERE]["lowered"], "unspent" in entries(a)[HERE], o.told[-1]["credited"]], [13, [15], False, None], str(lost))
            eq([known(o, a), "unspent" in notes(o, a)], [dict(watts=lost != "unspent", lowered=[lost != "unspent"], spent=lost is None), False], str(lost))  # (`spent` is the same before and after: not known now, it isn't by having been kept)
            if not lost:
                eq([by(o, a, k) for k in ("watts", "lowered", "spent")], [2, [2], 2])
    # what there was before the offer was already nobody's
    a = game()
    retune(a, lambda g: g.update({HERE: {**OLD, "place": ["rog_ally_x", "own", [1920, 1080]]}}))
    with Through() as o:
        go(a, SPARE, SPARE)
        eq([entries(a)[HERE]["watts"], known(o, a)], [13, {"watts": True, "lowered": [False, True], "spent": True}])
        go(a, SHORT)
        eq([entries(a)[HERE]["watts"], known(o, a)], [15, {"watts": False, "lowered": [False], "spent": False}])
    # an offer that only kept a part of it, and one from before that kept nothing
    for name, fn in {"a part": lambda e: e["unspent"]["was"].pop("lowered"), "nothing": lambda e: e.pop("unspent")}.items():
        with Through() as o:
            a = life()
            retune(a, lambda g: fn(g[HERE]))
            go(a, SHORT)
            k = known(o, a)
            eq([k.get("watts"), k.get("spent")], [name == "a part", True], f"{name}: {k} {entries(a)[HERE]}")


@test
def what_was_there_before():
    """Entries of older versions, in each of their shapes, and what's learned over them: only what this decides from what was played is known, and never by being the same."""
    for name, fn in T.SHAPES.items():
        a = game()
        retune(a, fn)
        optimize(a)
        with Through() as o:
            go(a, SHORT, SHORT)
            eq(["True" in str(known(o, a)), said(o)[-1][1:]], [False, (False, "taken")], name)
            go(a, "optimize", SHORT, SHORT)
            k = known(o, a)
            eq([k["gfx"].pop(S), "True" in str(k)], [True, False], name)


@test
def with_a_part_of_the_notes_it_never_knows_more():
    """Each change of some lives, given again with notes that are missing here and there, of another entry, or with one value's in another's place: what's known is some of what's known with all, and it says no more."""
    rng, n = random.Random(6), 0
    for make, kinds in ((game, (SHORT, SHORT, "optimize", SHORT, SHORT, "optimize", SPARE, SPARE, "optimize", SPARE, SPARE, SHORT)), (pair, (FAR, FAR, "optimize", SHORT, SHORT, "optimize", SHORT, SHORT)), (low, (SPARE, SPARE, "optimize", SHORT, SHORT))):
        a = make()
        with Through() as o:
            go(a, *kinds)
        every = [c[0] for c in o.calls if c[0]]
        for given in o.calls:
            full = what(given)
            again = [[drop(given[0], rng) or None, *given[1:]] for _ in range(12)] + [[None, *given[1:]]]
            for args in again:
                assert what(args) <= full, (what(args) - full, args[0])
                n += what(args) < full
            for other in rng.sample(every, min(4, len(every))):  # (the notes of another moment of the same entry: a value that's the same was learned here all the same, and it decides no more)
                r = transition.moved(other, *given[1:])
                assert not r["credited"] or transition.moved(*given)["credited"]
            for elsewhere in ({"game": "1"}, {"way": "calidad@=60|own|1920x1080|bat"}, {"device": "steam_deck_lcd"}, {"device": "generic", "mark": None}, {"game": None}):
                w = {**given[4], **elsewhere}
                r = transition.moved(*given[:4], w, *given[5:])
                if given[0] or not r["credited"]:
                    eq([r["credited"] or False, "True" in str(origin.known({**given[3], "origin": r["notes"].get("origin")}, w))], [False, False], str(elsewhere))
        eq(what(o.calls[-1]), {k for k, v in flat(known(o, a)) if v})
    assert n > 50, n


def what(args) -> set:
    r = transition.moved(*args)
    return {k for k, v in flat(origin.known({**args[3], "origin": r["notes"].get("origin")}, args[4])) if v}


def drop(x, rng):
    """Some notes, with some missing."""
    if isinstance(x, dict) and set(x) == {"sid", "of"}:
        return None if rng.random() < 0.25 else {**x, "of": "0" * len(x["of"])} if rng.random() < 0.15 else x
    if isinstance(x, dict):
        return {k: drop(v, rng) for k, v in x.items() if rng.random() > 0.15}
    return [drop(v, rng) for v in x][:len(x) - (rng.random() < 0.1)] if isinstance(x, list) else x


@test
def the_ones_that_go_along():
    """Two settings under one name of the menu, lowered, checked and undone, and raised: each has its own note, and one that's called as a note is stays a setting."""
    a = pair()
    with Through() as o:
        go(a, FAR, FAR)
        eq([known(o, a), set(notes(o, a)["check"]["fresh"])], [{"gfx": {S: True, R: True}}, {S, R}])
        go(a, "optimize", SHORT, SHORT, "optimize", SHORT, SHORT)
        eq([known(o, a), by(o, a, "gfx", S), by(o, a, "gfx", R)], [{"gfx": {S: True, R: True}, "checked": True}, 6, 6])
    a = pair()
    with Through() as o:
        go(a, SHORT, SHORT, "optimize", SHORT, SHORT)
        eq([known(o, a), by(o, a, "gfx", S), by(o, a, "gfx", R)], [{"gfx": {S: True, R: True}, "cpu_limited": True}, 4, 4])
    # one of them was there from before
    a = pair()
    retune(a, lambda g: g.update({HERE: {"gfx": {R: "3"}, "place": ["rog_ally_x", "own", [1920, 1080]]}}))
    with Through() as o:
        go(a, SHORT, SHORT, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["gfx"], known(o, a)["gfx"]], [{S: "3", R: "3"}, {S: True, R: False}])
    # raised together
    files = game(((S, "0"), (R, "0")))
    f = m.PROFILES_DIR / f"{files}.json"
    d = json.loads(f.read_text())
    for x in d["presets"][GOAL]["files"]:
        x["label"] = "Same"
    f.write_text(json.dumps(d))
    with Through() as o:
        go(files, SPARE, SPARE)
        eq([entries(files)[HERE]["mirrors"], known(o, files)], [{S: [R]}, {"gfx": {S: True, R: True}, "mirrors": {S: True}, "raised": [True], "spent": True}])
        go(files, SHORT)
        eq([entries(files)[HERE].get("gfx"), known(o, files), by(o, files, "mirrors", S)], [None, {"mirrors": {S: True}}, 2], "taken back, which ones go together is all that's left")
    # the same life in a game whose settings are called as the notes are: they're settings, each with its own
    def named(x):
        text = json.dumps(x)
        for k, v in {S: "origin", R: "support"}.items():
            text = text.replace(json.dumps(k), json.dumps(v))
        return json.loads(text)
    left, way = {}, []
    for given in o.calls:
        plain, other = transition.moved(left.get("plain"), *given[1:]), transition.moved(left.get("other"), *named(given[1:]))
        left = {"plain": plain["notes"], "other": other["notes"]}
        eq([other["credited"], what([None, *named(given[1:])]) <= set(), named([[k, 1] for k, v in flat(origin.known({**given[3], "origin": plain["notes"].get("origin")}, given[4])) if v])],
           [plain["credited"], what([None, *given[1:]]) <= set(), [[list(k), 1] for k, v in flat(origin.known({**named(given[3]), "origin": other["notes"].get("origin")}, given[4])) if v]])
        way.append(other["notes"].get("origin"))
    eq([set(x["gfx"]) for x in way if x and "gfx" in x], [{"origin", "support"}] * sum("gfx" in (x or {}) for x in way))
    assert any(x and set(x.get("mirrors") or ()) == {"origin"} for x in way), way


@test
def another_installation():
    """On a console nobody knows, the notes are of the installation. With another's, nothing's known nor decided on it, also half way through a check; with its own back, it's all there."""
    B.forget()
    try:
        with B.Unknown():
            a = game()
            with Through() as o:
                go(a, SHORT, SHORT, "optimize", SHORT)
                way, mark, had = next(iter(entries(a))), m.INSTALL_MARK.read_text(), None
                had = saved(notes(o, a, way))
                eq(known(o, a, way), {"gfx": {S: True}})
                assert mark.strip() not in json.dumps(had)
                B.forget()
                go(a, SHORT)  # the look that ends it: played here, and all the rest was measured by the other one
                assert m.INSTALL_MARK.read_text() != mark
                eq([entries(a)[way]["gfx"], known(o, a, way), said(o)[-1][1]], [{S: "3"}, {"gfx": {S: False}, "cpu_limited": False}, False])
            # an offer of the other's, taken back here; and with the first mark back
            a = game()
            with Through() as o:
                go(a, SPARE, SPARE, "optimize", SPARE, SPARE)
                way, mark = next(iter(entries(a))), m.INSTALL_MARK.read_text()
                assert "unspent" in notes(o, a, way)
                B.forget()
                go(a, SHORT)
                eq([entries(a)[way]["watts"], "True" in str(known(o, a, way))], [13, False])
                m.INSTALL_MARK.write_text(mark)
                eq(known(o, a, way), {"watts": True, "lowered": [True], "spent": True}, "what it had learned is still its own")
    finally:
        B.forget()


@test
def votes_that_are_gone():
    """Votes cut at eight, and votes whose session is no longer in the history: nobody can ask them, and nothing decided with them is signed. It's decided just the same."""
    a = game()
    with Through() as o:
        go(a, *[STEADY] * 11)
        e = entries(a)[HERE]
        eq([len(e["votes"]), len(notes(o, a)["support"]["votes"]), None in notes(o, a)["support"]["votes"], "settled" in e], [8, 8, False, True])
        eq([known(o, a).get("settled"), by(o, a, "settled")], [True, by(o, a, "settled")])
        assert by(o, a, "settled") in range(2, 12)
    for keep, credited, why in ((9, True, None), (0, False, "out_of_history")):
        clear_history()
        a = game()
        with Through() as o:
            go(a, SHORT)
            d = json.loads(m.SESSIONS.read_text())
            d[str(a)] = d[str(a)][-keep:] if keep else []
            m.SESSIONS.write_text(json.dumps(d))
            go(a, SHORT)
            eq([entries(a)[HERE]["gfx"], said(o), known(o, a)], [{S: "2"}, [("gfx", credited, why)], {"gfx": {S: credited}}], f"{keep} kept")
            # what was signed with its sessions there goes on being so once they're gone
            if credited:
                m.SESSIONS.write_text("{}")
                go(a, STEADY)
                eq(known(o, a)["gfx"], {S: True})
            else:
                eq(o.less[0][0]["why"], why)
    # the ones a step came from, gone while it's checked; and a list somebody cut
    a = game()
    with Through() as o:
        go(a, SHORT, SHORT, "optimize", SHORT)
        d = json.loads(m.SESSIONS.read_text())
        d[str(a)] = d[str(a)][-1:]
        m.SESSIONS.write_text(json.dumps(d))
        go(a, SHORT)
        eq([said(o)[-1], known(o, a)], [("undo", False, "out_of_history"), {"gfx": {S: False}, "cpu_limited": False}])
    a = game()
    with Through() as o:
        go(a, STEADY, STEADY, SHORT)
        retune(a, lambda g: g[HERE].update(votes=g[HERE]["votes"][-1:]))
        go(a, SHORT)
        eq([said(o)[-1][:2], known(o, a)], [("gfx", False), {"gfx": {S: False}}])


@test
def only_what_was_decided_and_with_what():
    """What a session is said to have learned, past what that kind of decision learns or the settings it moved, isn't signed; nor what's taken from a value nobody knows; nor does a check's note serve another."""
    a = game()
    with Through() as o:
        go(a, SHORT, SHORT, "optimize", SHORT, SHORT)
    first = next(c for c in o.calls if c[6].get("kind") == "gfx")
    for place, change in {("floor",): lambda e: e.update(floor=9), ("gfx", T.T): lambda e: e["gfx"].update({T.T: "1"}), ("settled",): lambda e: e.update(settled=True), ("raised", S): lambda e: e.update(raised=[S])}.items():
        given = saved(first)
        change(given[3])
        given[6]["decided"].append(list(place))
        eq([what(given), transition.moved(*given)["why"]], [set(), "said"], str(place))
    undo = o.calls[-1]
    eq([undo[6]["kind"], what(undo)], ["undo", {("gfx", S), ("cpu_limited",)}])
    b = game()
    with Through() as other:
        go(b, SHORT, SHORT, "optimize", SHORT)
    mine = undo[0]["check"]["fresh"][S]
    earlier = support._note(undo[4], "fresh", [support._which(undo[2]["check"]), S], "another")  # (an identical check of before, whose note got here)
    for note in (notes(other, b)["check"]["fresh"][S], {**mine, "of": "0" * 64}, earlier):
        given = saved(undo)
        given[0]["check"]["fresh"][S] = note
        eq(what(given), {("cpu_limited",)}, "that it was new is only so if it's noted of this very check")
    looked = saved(o.calls[-2])
    assert looked[0]["check"] and looked[3]["check"]
    eq(transition.moved(*looked)["notes"].get("check"), looked[0]["check"])
    looked[3]["check"]["before"] = "9"
    eq(transition.moved(*looked)["notes"].get("check"), None, "another check")
    # down to a floor nobody knows, and a row that main.py cuts before it works on it
    a = game()
    retune(a, lambda g: g.update({HERE: {"floor": 14, "place": ["rog_ally_x", "own", [1920, 1080]]}}))
    with Through() as o:
        go(a, SPARE, SPARE)
        eq([entries(a)[HERE]["watts"], known(o, a), said(o)[-1]], [14, {"watts": False, "lowered": [False], "spent": False, "floor": False}, ("power", False, "taken")])
    clear_history()
    a = game()
    with Through() as o:
        go(a, SPARE, SPARE, "optimize", SPARE, SPARE)
    given = saved(o.calls[-1])
    n, before, w = transition.moved(*given)["notes"], given[3], given[4]
    cut = {**before, "lowered": before["lowered"][1:]}
    r = transition.moved(n, before, cut, {**cut, "votes": []}, w, transition.SESSION, {"voted": False})
    eq([len(n["origin"]["lowered"]), r["notes"]["origin"]["lowered"]], [2, n["origin"]["lowered"][1:]], "the ones that are left go on being whose they were")


def decisions() -> dict:
    """One of each kind that learns something, by the real backend: {which: what the function was given}, all of them signed."""
    out = {}

    def life(make, *kinds, before=None):
        a = make()
        if before:
            retune(a, before)
        with Through() as o:
            go(a, *kinds)
        for c in o.calls:
            r = transition.moved(*c)
            if r["credited"]:
                out.setdefault(f"{c[6]['kind']} {c[3].get('dir') if c[6]['kind'] in ('power', 'gfx') else ''}".strip(), c)
        clear_history()
    life(game, SHORT, SHORT, "optimize", SHORT, SHORT)
    life(game, FAR, FAR, "optimize", SHORT, SHORT)
    life(game, SPARE, SPARE, "optimize", SPARE, SPARE, "optimize", SHORT, SHORT)
    life(low, SPARE, SPARE, "optimize", SHORT, SHORT)
    life(game, STEADY, STEADY, STEADY)
    life(lambda: game(limit=15), POWER, POWER)
    return out


@test
def what_wasnt_written_or_isnt_said_whole():
    """Each kind of decision, whole, is signed. With anything missing of what's said, said twice or false, or an entry that hasn't got it, nothing that wasn't known before is."""
    every = decisions()
    assert set(every) >= {"gfx down", "gfx up", "gfx back", "power down", "power back", "power up", "settled", "checked", "undo"}, set(every)
    for name, given in every.items():
        def had(args):
            return {k for k, v in flat(origin.known({**args[2], "origin": support._dict(args[0]).get("origin")}, args[4])) if v}

        def refused(args, how):
            r, now = transition.moved(*args), args[3]
            eq(r["credited"], False, f"{name}: {how}")
            sid = args[7]["id"]["sid"]
            assert sid not in json.dumps(r["notes"].get("origin") or {}), f"{name}: {how}"
        for back, other in ((given[1], {}), (given[2], {}), (given[2], {"at": 7}), (given[2], {"note": {"kind": "x"}}), (given[2], {"origin": support._dict(given[0]).get("origin") or {}})):
            args = saved(given)
            args[3] = {**saved(back), **other}  # (or something else was)
            refused(args, "not written")
            assert what(args) >= had(args), f"{name}: what was known goes on being"
            again = saved(given)
            again[0] = transition.moved(*args)["notes"]
            if name in ("undo", "checked"):  # (its check is still there, with its looks: written the next time, it's signed)
                eq([transition.moved(*again)["credited"], what(again)], [True, what(given)], f"{name}: and it can be decided later")
        for k in ("decided", *(("check",) if name in ("undo", "checked") else ("votes", "voted")), "moved" if name.startswith(("gfx", "undo")) else "decided"):
            for v in (None, [], {}, "x"):
                args = saved(given)
                args[6][k] = v
                if k == "decided" and not v and name not in ("undo",):
                    eq(what(args) - had(args), set(), f"{name}: it says it decided nothing")
                refused(args, f"{k} {v!r}")
        for n, x in enumerate(given[6]["decided"]):
            for change in (lambda d: d.pop(n), lambda d: d.append(d[n]), lambda d: d.__setitem__(n, ["floor"] if x != ["floor"] else ["spent"])):
                args = saved(given)
                change(args[6]["decided"])
                refused(args, f"decided {args[6]['decided']}")
        for n in range(len(given[6]["moved"])):
            args = saved(given)
            args[6]["moved"][n]["to"] = "9"
            refused(args, "moved to another value")
        for v in (None, [], "x", ["floor"], ["lowered", 99], ["raised", "x"], ["floor", 1], {"a": 1}):
            if v != given[6]["taken"]:
                args = saved(given)
                args[6]["taken"] = v
                refused(args, f"taken {v!r}")
        args = saved(given)
        args[6].pop("taken")
        if given[6]["taken"]:
            refused(args, "nothing said of what it's taken from")
        if name != "settled":
            for change in (lambda e: e.update(votes=given[2]["votes"] or [{"kind": "ok"}]), *([lambda e: e.update(dir="x"), lambda e: e.update(new=["x"])] if name != "checked" else [])):
                args = saved(given)
                change(args[3])
                refused(args, "the entry isn't as such a decision leaves it")
        # what the entry has of it, one thing at a time, is another
        for change in {"power down": (lambda e: e.update(watts=99), lambda e: e.update(lowered=[*e["lowered"], 99]), lambda e: e.update(spent="gfx")), "power back": (lambda e: e.update(floor=9), lambda e: e.update(watts=9)), "power up": (lambda e: e.update(watts=5),),
                       "gfx up": (lambda e: e.update(raised=["x"]), lambda e: e.update(spent="watts")), "gfx back": (lambda e: e.update(no_raise=["x"]),), "settled": (lambda e: e.update(settled_as=["x"]), lambda e: e.update(votes=[]))}.get(name, ()):
            args = saved(given)
            change(args[3])
            refused(args, "the entry has another thing")
        if name in ("power back", "gfx back"):  # what it was taken from wasn't the last one there
            args = saved(given)
            for n in (1, 2):
                args[n]["lowered" if name == "power back" else "raised"].append(99)
            eq(transition.moved(*args)["why"], "said", name)
        # written, and not told right: what's new is nobody's, and what there was goes on being whose it was
        for wrong in (lambda s: s.update(taken="x"), lambda s: s.update(decided=[["watts"]] if name != "power up" else [["floor"]]), lambda s: s.update(decided="x")):
            args = saved(given)
            wrong(args[6])
            n, whole_, before_ = (transition.moved(*x)["notes"].get("origin") or {} for x in (args, given, [given[0], given[2], given[2], given[2], given[4], transition.OTHER, None, None, given[8], None]))
            for f in origin.ROW:
                eq(n.get(f) or [], [o if o in (before_.get(f) or []) else None for o in whole_.get(f) or []] if any(o in (before_.get(f) or []) for o in whole_.get(f) or []) else [], f"{name}: {f}")
    # a row that already had one of here
    a = game()
    with Through() as o:
        go(a, SPARE, SPARE, "optimize", SPARE, SPARE)
    given = o.calls[-1]
    eq([given[3]["lowered"], {k for k in what(given) if k[0] == "lowered"}], [[15, 13], {("lowered", 0), ("lowered", 1)}])
    for wrong in ({"taken": "x"}, {"decided": []}, {"decided": [["watts"]]}):
        args = saved(given)
        args[6].update(wrong)
        eq({k for k in what(args) if k[0] in ("watts", "lowered")}, {("lowered", 0)}, str(wrong))
    full = [30 - n for n in range(8)]  # cut at eight
    args = saved(given)
    w, args[2]["lowered"], args[3]["lowered"] = args[4], full, [*full[1:], 13]
    args[1], args[0]["origin"] = saved(args[2]), {"lowered": [origin._new(w, "s", "lowered", None, x) for x in full]}
    args[6]["taken"] = "x"
    eq({k for k in what(args)}, {("lowered", n) for n in range(7)})
    # settled for one way of playing, and in one session for another: it says yes before and after
    a = game()
    with Through() as o:
        for watts, times in ((17, 2), (15, 3), (17, 1)):
            limit_(a, watts)
            go(a, *[STEADY] * times)
        eq([said(o)[-1], by(o, a, "settled"), by(o, a, "settled_as")], [("settled", True, None), 6, 6])
    given = o.calls[-1]
    eq([given[2]["settled"], origin._same(given[2]["settled_as"], given[3]["settled_as"])], [True, False])
    for wrong in ({"taken": "x"}, {"decided": [["settled"]]}, {"decided": []}, {"votes": []}):
        args = saved(given)
        args[6].update(wrong)
        eq(what(args), set(), str(wrong))
    eq(what([*given[:5], transition.OTHER, None, None, given[8], None]), set())
    # taken from something nobody knows, and not said: in each older shape, and down to a floor
    for shape, fn in {**T.SHAPES, "a floor": lambda g: g.update({HERE: {"floor": 14, "place": ["rog_ally_x", "own", [1920, 1080]]}})}.items():
        a = game()
        retune(a, fn)
        optimize(a)
        with Through() as o:
            go(a, *(SPARE, SPARE) if shape == "a floor" else (SHORT, SHORT))
        eq(transition.moved(*o.calls[-1])["why"], "taken", shape)
        for v in (None, [], "gone"):
            args = saved(o.calls[-1])
            args[6].pop("taken") if v == "gone" else args[6].update(taken=v)
            eq([transition.moved(*args)["why"], what(args)], ["said", set()], f"{shape} {v!r}")
    # of two that are the same in a row, the one there was isn't signed by saying it twice
    given = saved(every["power down"])
    limit = given[7]["limit"]
    given[0].pop("origin", None)
    for n in (1, 2):
        given[n]["lowered"] = [limit]
    given[3]["lowered"] = [limit, limit]
    eq({k for k in what(given) if k[0] == "lowered"}, {("lowered", 1)})
    given[6]["decided"].append(["lowered", limit])
    eq(what(given), set())


@test
def the_very_watts_that_were_decided():
    """Down, up and back: the entry has just the watts that main.py says it decided, or none of it is signed. Whatever's put in one side, or something that can't be in both."""
    every = decisions()
    odd = (-10, 0, -0.5, 0.05, 10000, 10 ** 400, float("nan"), float("inf"), True, False, None, "", "13", [13], {"w": 13})
    for name, right, near in (("power down", 13, (12, 14, 13.5, 9)), ("power up", 17, (18, 16, 16.5, 25)), ("power back", 13, (12, 14, 13.5, 15))):
        given = every[name]
        eq([given[6]["watts"], given[3]["watts"], transition.moved(*given)["credited"], ("watts",) in what(given)], [right, right, True, True], name)
        sid = given[7]["id"]["sid"]

        def refused(args, how):
            r = transition.moved(*args)
            eq([r["credited"], r["why"], sid in json.dumps(r["notes"].get("origin") or {}), ("watts",) in what(args)], [False, "said", False, False], f"{name}: {how}")
        for v in (*near, *odd):
            entry, says, both = saved(given), saved(given), saved(given)
            entry[3]["watts"] = says[6]["watts"] = v
            refused(entry, f"the entry has {v!r}")
            refused(says, f"it says {v!r}")
            if v in odd or name == "power back":  # (what it goes back to is in the entry already: another in both isn't that)
                both[3]["watts"] = both[6]["watts"] = v
                refused(both, f"{v!r} on both sides")
        for side in (3, 6):
            args = saved(given)
            args[side].pop("watts")
            refused(args, "missing")
        args = saved(given)
        args[3]["watts"], args[6]["watts"] = near[0], near[1]
        refused(args, "each says another")
        # on the wrong side of the limit it was played at, though both say it
        if name != "power back":
            args = saved(given)
            args[3]["watts"] = args[6]["watts"] = 16 if name == "power down" else 14
            refused(args, "that's not the way it went")
    # and back, with all that goes with it moved along but what the entry had
    args = saved(every["power back"])
    args[3]["watts"] = args[3]["floor"] = args[6]["watts"] = 14
    args[6]["taken"] = ["lowered", 14]
    eq([transition.moved(*args)["why"], what(args) & {("watts",), ("floor",)}], ["said", set()])
    # never under the floor there was, whatever both say, nor without saying that it got to it
    for floor in (13, 14):
        a = game()
        retune(a, lambda g: g.update({HERE: {"floor": floor, "place": ["rog_ally_x", "own", [1920, 1080]]}}))
        with Through() as o:
            go(a, SPARE, SPARE)
        given = o.calls[-1]
        eq([given[3]["watts"], given[6]["watts"], given[6]["taken"], transition.moved(*given)["why"]], [floor, floor, ["floor", floor], "taken"])
        for v, taken in ((12, None), (12, ["floor", 12]), (12, ["floor", floor]), (floor, None)):
            args = saved(given)
            args[3]["watts"] = args[6]["watts"] = v
            args[6]["taken"] = taken
            eq([transition.moved(*args)["why"], what(args)], ["said", set()], f"{v} with a floor of {floor}, {taken}")
    # and what can't be told: another good figure on both sides, on its side of the limit. It's main.py's word, and TRANSITION.md says so
    for name, v in (("power down", 12), ("power up", 18)):
        args = saved(every[name])
        args[3]["watts"] = args[6]["watts"] = v
        eq(transition.moved(*args)["credited"], True, name)
    # another kind of decision decides no watts
    for name in set(every) - {"power down", "power up", "power back"}:
        args = saved(every[name])
        eq(args[6]["watts"], None, name)
        args[6]["watts"] = 13
        eq(transition.moved(*args)["why"], "said", name)
    # the figure's the same written in another way of a number
    args = saved(every["power down"])
    args[3]["watts"] = 13.0
    eq(transition.moved(*args)["credited"], origin._same(13, 13.0))


@test
def nothing_taken_back_and_nothing_taught():
    """Told that an offer was taken back when it's still there, or of a session that taught nothing, all is as it was."""
    a = game()
    with Through() as o:
        go(a, SPARE, SPARE, "optimize", SPARE, SPARE)
        n, e, w = notes(o, a), entries(a)[HERE], who(a, HERE)
        eq(transition.moved(n, e, e, e, w, transition.BACK)["notes"], n)
    clear_history()
    a = game()
    with Through() as o:
        go(a, *[STEADY] * 9)
        n, e, w = notes(o, a), entries(a)[HERE], who(a, HERE)
        eq([len(n["support"]["votes"]), transition.moved(n, e, e, e, w, transition.SESSION, {}, B.rows(a)[-1], B.rows(a))["notes"]], [8, n])
        eq(transition.moved(n, e, e, e, w, transition.SESSION, None, B.rows(a)[-1], B.rows(a))["notes"]["support"]["votes"], [None] * 8, "but if nobody says whether it voted, it can't be told")


@test
def one_launch_in_two_parts():
    """A session that turns out to be a part of another proves nothing, and nor does what it had decided, once the history says so. In a history that can't be read, nobody's asked."""
    a = game()
    with Through() as o:
        go(a, SHORT, SHORT)
    given = saved(o.calls[-1])
    r = transition.moved(*given)
    now, w, rows = given[3], given[4], given[8]
    after = lambda rows: transition.moved(r["notes"], now, now, now, w, transition.OTHER, None, None, rows)["notes"]  # noqa: E731
    knows = lambda n: origin.known({**now, "origin": n.get("origin")}, w)["gfx"]  # noqa: E731
    cut = saved(rows)
    cut.append(saved(rows[-1]))
    cut[-1]["id"].update(sid="another", part=2)
    eq([knows(after(rows)), knows(after(cut)), knows(after([])), knows(after(None))], [{S: True}, {S: False}, {S: True}, {S: True}])


@test
def whatever_its_given():
    """Junk in any one place of what it's given: it answers and touches nothing of it. In its notes, what there was, what's said, the session or the places, it signs nothing that it wouldn't otherwise."""
    rng, n = random.Random(7), 0
    a = game()
    with Through() as o:
        go(a, SHORT, SHORT, "optimize", SHORT, SHORT, "optimize", SPARE, SPARE, "optimize", SPARE, SPARE, SHORT)
    for given in o.calls:
        full = what(given)
        for i in range(len(given)):
            spots = [at for at in deep(given[i]) if len(at) < 6]
            for at in rng.sample(spots, min(12, len(spots))):
                args = saved(given)
                junk = rng.choice((None, "x", 3, [], {}, [1], {"a": 1}, True, float("nan"), [None], [["watts"]]))
                put(args, (i, *at), junk)
                text = repr(args)
                r = transition.moved(*args)
                eq(repr(args), text)
                json.dumps(r)
                n += 1
                if i in (0, 1, 2, 6, 7, 9):  # (its notes, what there was, what's said, the session and the places. With another value, name or history it's another question)
                    entry = args[3] if isinstance(args[3], dict) else {}
                    got = {k for k, v in flat(origin.known({**entry, "origin": r["notes"].get("origin")}, args[4] if isinstance(args[4], dict) else {})) if v}
                    assert got <= full, (i, at, junk, got - full)
    assert n > 500, n
    for x in (None, [], "x", 3):
        eq(transition.moved(x, x, x, x, x, x, x, x, x, x), {"notes": {}, "credited": None, "why": None})


def deep(x, at=()):
    yield at
    for k, v in x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ():
        yield from deep(v, (*at, k))


def put(x, at, v):
    for k in at[:-1]:
        x = x[k]
    x[at[-1]] = v


@test
def nothing_is_decided_otherwise():
    """The same sessions with this looking and with nobody: what's learned, the history, the panel and the game's file are the same, none of it is in them, and it has no entry to give back."""
    kinds = (SHORT, SHORT, "optimize", SHORT, SHORT, "optimize", SPARE, SPARE, "optimize", SPARE, SPARE, SHORT, STEADY, STEADY, STEADY)
    for make in (game, pair):
        out, sealed = [], set()
        for look in (False, True):
            a = make()
            if look:
                with Through() as o:
                    go(a, *kinds)
                    sealed = {v for k, v in flat(list(o.mine.values())) if k[-1] in ("sid", "of")}
                eq(o.wrote, [])
            else:
                go(a, *kinds)
            panel = B.run(m.Plugin().get_game(a, True))["tune"]
            out.append([W.plain([entries(a), B.rows(a), panel], a), W.settings(a).read_text()])
            if look:
                text = json.dumps([entries(a), panel])
                assert sealed and not any(x in text for x in sealed)
        eq(out[0], out[1], make.__name__)


def brings(text: str) -> bool:
    """Whether some code imports it, in any way of writing it, or names it for something else to."""
    for x in ast.walk(ast.parse(text)):
        names = [y.name for y in x.names] + [getattr(x, "module", None) or ""] if isinstance(x, (ast.Import, ast.ImportFrom)) else [x.value] if isinstance(x, ast.Constant) and isinstance(x.value, str) and " " not in x.value else []
        if any(n.split(".")[-1] == "transition" or ".transition." in n for n in names):
            return True
    return False


@test
def nobody_brings_it():
    for x in ("from advisor import origin, transition", "from advisor.transition import moved", "from .transition import moved", "from . import transition as t", "import advisor.transition", "import advisor.transition as t",
              "from advisor import (\n    origin,\n    transition,\n)", "importlib.import_module('advisor.transition')"):
        assert brings(x), x
    assert not brings("from advisor import trial  # a transition\nx = 'a transition of it'")
    root = Path(__file__).resolve().parent.parent
    code = ast.parse((root / "py_modules/advisor/transition.py").read_text())
    eq({y.name for x in ast.walk(code) if isinstance(x, (ast.Import, ast.ImportFrom)) for y in x.names}, {"evidence", "identity", "origin", "support"}, "nor does it reach for anything")
    calls = {x.func.id if isinstance(x.func, ast.Name) else x.func.attr for x in ast.walk(code) if isinstance(x, ast.Call) and isinstance(x.func, (ast.Name, ast.Attribute))}
    assert not calls & {"open", "read_text", "write_text", "write_bytes", "exec", "eval", "time", "token_hex", "print"}, calls
    for f in (root / "main.py", *(root / "py_modules").rglob("*.py")):
        assert not brings(f.read_text()), f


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
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:900])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
