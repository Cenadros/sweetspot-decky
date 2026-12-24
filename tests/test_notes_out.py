"""Whose each learned value is (origin.py), and of which session each vote and each look is (support.py), as they'd be kept: the real notes of real learning, put in tune.json where they go, on
made-up games; and the ones that transition.py gives of all of it together. None of it leaves the plugin (outward.py, docs/design/b06/EXITS.md), what's kept has it whole, and it's learned the same. A game's own settings called origin and support stay.
Usage: python3 tests/test_notes_out.py"""
import itertools
import json
import re
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import test_support_real as X  # noqa: E402
import test_transition as M  # noqa: E402
import watch_bench as W  # noqa: E402
from test_origin_real import SHORT, SPARE, STEADY, entries, game, go, optimize, pair, retune, updated  # noqa: E402
from test_outward import Out  # noqa: E402
from watch_bench import GOAL, R, S, m, plain  # noqa: E402

from advisor import identity, noted, outward, support  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def notes_of(o, a) -> dict:
    """{way of playing: (whose its values are and what's kept to go back to, by the origins' bench; whose its votes and looks are, by the module)}."""
    mine = lambda d: {k[2]: v for k, v in d.items() if k[0] == str(a)}  # noqa: E731
    values, sessions = mine(o.notes), mine(o.backing)
    return {way: (values.get(way) or {}, sessions.get(way) or {}) for way in {*values, *sessions}}


def with_notes(e: dict, values: dict, sessions: dict) -> dict:
    """An entry as it'd be kept: each thing in its place."""
    e = {**e, **({"origin": values["origin"]} if values.get("origin") else {}), **({support.KEY: sessions} if sessions else {})}
    if e.get("check"):
        back = ((values.get("check") or {}).get("was") or {}).get("origin")
        e["check"] = {**e["check"], **({"origin": back} if back else {}), support.KEY: {k: v for k, v in sessions.items() if k != "votes"}}
    if e.get("unspent") and values.get("unspent"):
        e["unspent"] = {**e["unspent"], "was": {**(e["unspent"].get("was") or {}), **({"origin": values["unspent"]["origin"]} if values["unspent"].get("origin") else {}), support.KEY: sessions}}
    return e


def moved_of(o, a) -> dict:
    """{way of playing: (all that's known of it, as transition.moved() gave it,)}."""
    return {k[2]: (v,) for k, v in o.mine.items() if k[0] == str(a)}


def with_moved(e: dict, notes: dict | None = None) -> dict:
    """An entry with those, each where TRANSITION.md says it goes. One that isn't known here has to be given a place, and a way out."""
    notes, e = notes or {}, {k: v for k, v in e.items() if k not in ("origin", "support")}  # (in the place of the ones there were, not on top of them)
    of = {k: set(notes.get(k) or {}) for k in ("check", "unspent")}
    assert set(notes) <= {"origin", "support", "check", "unspent"} and of["check"] <= {"origin", "fresh"} and of["unspent"] <= {"origin"}, (set(notes), of)
    e = {**e, **{k: notes[k] for k in ("origin", "support") if notes.get(k)}}
    if e.get("check"):
        e["check"] = {**{k: v for k, v in e["check"].items() if k not in ("origin", "fresh")}, **(notes.get("check") or {})}
    if e.get("unspent"):
        e["unspent"] = {**e["unspent"], "was": {**{k: v for k, v in (e["unspent"].get("was") or {}).items() if k != "origin"}, **(notes.get("unspent") or {})}}
    return e


APART, TOGETHER = (X.Watched, notes_of, with_notes, ({}, {})), (M.Through, moved_of, with_moved, ({},))  # who gives them: the bench and support.py each its own, or transition.py all of them


def secrets(x) -> set:
    """Every name and seal there is in some notes."""
    if isinstance(x, dict):
        return {x["sid"], x["of"]} if {"sid", "of"} <= set(x) else set().union(*map(secrets, x.values()), set())
    return set().union(*map(secrets, x), set()) if isinstance(x, (list, tuple)) else set()


def places(e: dict) -> set:
    """Where an entry has any."""
    un = e.get("unspent") or {}
    return {f"{n}.{k}" for n, x in (("entry", e), ("check", e.get("check") or {}), ("was", un.get("was") or {})) for k in (*outward.INTERNAL, *(outward.OF_A_CHECK if n == "check" else ())) if x.get(k)}


def names(a) -> set:
    return {str(x) for r in B.rows(a) for x in (r["id"]["sid"], r["id"]["launch"], r["id"].get("install")) if x}


def asked(a) -> list:
    """What the panel, the game's page and the list are told."""
    p = m.Plugin()
    return [B.run(p.get_game(a, True)), B.run(p.get_optimal(a, GOAL)), B.run(p.game_status(a)), B.run(p.get_sessions(a, GOAL, 60)), B.run(p.energy_evidence(a, GOAL, 60)), [x for x in B.run(p.list_games()) if x["appid"] == a]]


def life(a, seq, keep: bool, extra=(), by=APART):
    """Sessions of a game, with the notes kept in the file as each one ends or, not keeping them, beside it. → (all that came out, what's kept, where there were notes, their names and seals)"""
    where, known, (bench, notes_, put, none) = set(), set(), by
    with bench() as o:
        for x in seq:
            with Out() as out:
                updated(a) if x == "update" else go(a, x)
                if not entries(a):
                    continue
                every = notes_(o, a)
                known |= secrets([list(every.values())])
                if keep:
                    retune(a, lambda g: [g.update({k: put(e, *every.get(k, none))}) for k, e in list(g.items())])
                    kept = m.TUNE_FILE.read_text()
                    said = asked(a)
                    eq(m.TUNE_FILE.read_text(), kept, "asking doesn't touch what's kept")
                    where |= set().union(*(places(e) for e in entries(a).values()))
                else:
                    said = asked(a)
                said.append(B.run(m.Plugin().game_state(a, {})))  # (this one notes that what was new is applied, as ever)
                out.clean(known | names(a) | set(extra), said)
                yield_ = [said, [json.loads(e[3]) if e[1] == "notice" else e[1] for e in out.events], [re.sub(rf"{a}|\d{{8}}-\d{{6}}-\d\d|\d{{4}}-\d\d-\d\d \d\d:\d\d", "", x) for x in out.lines]]
            life.told.append(plain(yield_, a, (*W.VARIES, "detected_at")))
    return where, known


KINDS = {"ini": game, "json": W.in_json, "unreal": W.unreal, "two under one name": pair}
SEQ = (SHORT, SHORT, "optimize", "update", SHORT, SHORT, "optimize", SHORT, SHORT, "optimize", SPARE, SPARE, SHORT, "optimize", SPARE, SPARE, STEADY, STEADY, STEADY)


@test
def none_of_it_leaves():
    """After each session, with that session's own notes in the file: every answer, event and line of the log. And all of it's just what it is with nothing kept, and so is what's learned."""
    # (what there was before an offer has no votes of its own: a_games_own_settings_stay puts them there too)
    eq(kept_and_not(APART), {"entry.origin", "entry.support", "check.origin", "check.support", "was.origin"}, "there were some in every place they go")


@test
def nor_of_what_transition_gives():
    """The same with the notes transition.py gives, from one state of the entry to the next: also which settings of a step were new, that only a check has."""
    eq(kept_and_not(TOGETHER), {"entry.origin", "entry.support", "check.origin", "check.fresh", "was.origin"}, "there were some in every place they go")


def kept_and_not(by) -> set:
    """The same life with the notes in the file and with none, on each kind of game → where there were. As main.py is: read without them, and none let out (each by itself: either_of_the_two_is_enough)."""
    every = set()
    for name, make in KINDS.items():
        told, left = [], []
        for keep in (False, True):
            a, B.CLOCK, life.told = make(), itertools.count(1), []  # (both end at the same minutes)
            where, known = life(a, SEQ, keep, by=by)
            assert known, "there were notes"
            told.append(life.told)
            sessions = [x[0][3] for x in life.told]
            assert len({r["build"] for r in B.rows(a)}) == 2 and all(x["history"] and x["sids"] for x in sessions), "the sessions' call is asked each time, also once the game's been updated"
            left.append(plain([{k: outward.tune(e) for k, e in entries(a).items()}, W.settings(a).read_text()], a))
            if keep:
                every |= where
                assert by is APART or "check.fresh" in where, f"{name}: a step was being checked, with what was new in it"
                assert any(places(e) for e in entries(a).values()), f"{name}: they're where they were put"
        eq(left[0], left[1], name)
        eq(told[0], told[1], name)
    return every


@test
def nor_in_the_notice_of_a_drop():
    """A drop after an update is told, with the notes of that very entry in the file: what it says is what it says without them."""
    told = []
    for keep in (False, True):
        a, B.CLOCK, life.told = game(), itertools.count(1), []
        where, known = life(a, (STEADY, STEADY, "update", SHORT, SHORT), keep)
        assert known and (not keep or {"entry.support"} <= where), where
        told.append([x[0][3]["regress"] for x in life.told])
    eq(told[0], told[1])
    eq([x and (x["fps_before"], x["fps_after"], x["build"]) for x in told[1][-2:]], [(60.0, 48.0, "2")] * 2)
    eq(set(told[1][-1]), {"preset", "goal", "target", "fps_before", "fps_after", "w_before", "w_after", "build"})


@test
def nor_on_a_console_nobody_knows():
    """There the notes are sealed with this installation's mark, and each session with it too."""
    B.forget()
    try:
        with B.Unknown():
            a = game()
            go(a, SHORT)
            mark = m.INSTALL_MARK.read_text().strip()
            assert identity.is_mark(mark)
            life.told = []
            where, known = life(a, SEQ[:11], True, extra=(mark,))
            assert known and "entry.origin" in where and "entry.support" in where, where
            assert mark not in m.TUNE_FILE.read_text(), "nor is the mark in what's kept"
    finally:
        B.forget()


@test
def a_games_own_settings_stay():
    """Settings called origin and support, that go by one name in the game's menu: learned, in mirrors, raised, being checked and in what there was. With real notes next to them, they're shown, written and kept through
    more sessions as any other, and it's only the notes that go."""
    b = game()  # (the notes of a real life)
    with X.Watched() as o:
        go(b, SPARE, SPARE, "optimize", SPARE, SPARE)
        values, sessions = notes_of(o, b)[next(iter(entries(b)))]
        go(b, "optimize", STEADY)
        sessions = {**sessions, **notes_of(o, b)[next(iter(entries(b)))][1]}
    assert values.get("origin") and values.get("unspent") and secrets(sessions), (values, sessions)
    a = W.bare({"Docs/a.cfg": "origin 0\nsupport 0\nother 3\nScreenWidth 1920\nScreenHeight 1080\n"})
    f = "{user}/Docs/a.cfg"
    files = [{"file": f, "format": "kv", "key": k, "value": "0", "label": "Same", "options": W.LEVELS} for k in ("origin", "support")]
    (m.PROFILES_DIR / f"{a}.json").write_text(json.dumps({"appid": a, "name": f"Game{a}", "adapter_verified": True, "capture": {"file": f, "format": "kv", "keys": ["origin", "support", "other", "ScreenWidth", "ScreenHeight"]},
                                                          "presets": {GOAL: {"files": files, "tdp_w": 15}}}))
    W.ready(a)
    way = m._tune_key(GOAL, m._game_fps(a, GOAL), m._tune_ctx(a, GOAL))
    e = {"gfx": {"origin": "1", "support": "2"}, "mirrors": {"support": ["origin"], "origin": ["support"]}, "raised": ["support", "origin"], "no_raise": ["origin"], "new": ["support"], "dir": "up", "place": ["rog_ally_x", "own", [1920, 1080]], "build": "1",
         "check": {"key": "support", "also": ["origin"], "before": "0", "after": [48], "base": 40.0, "target": 60, "limit": 15}, "unspent": {"as": ["1", GOAL, 60], "was": {"gfx": {"support": "0", "origin": "0"}, "raised": ["origin"], "mirrors": {"support": ["origin"]}}}}
    full = with_notes(e, {**values, "check": {"was": {"origin": values["origin"]}}}, sessions)
    full["check"][support.KEY] = sessions  # (this life left only votes: here too, so that there are some in every place)
    eq([len(places(full)), outward.tune(full)], [6, e])
    retune(a, lambda g: g.update({way: full}))
    known = secrets(full)
    with Out() as out:
        said = asked(a)
        eq(said[0]["tune"][GOAL], e, "the panel has every one of its settings")
        eq({x["key"]: x["value"] for x in said[0]["profile"]["presets"][GOAL]["files"]}, {"origin": "1", "support": "2"})
        optimize(a)
        eq(W.settings(a).read_text().split("Screen")[0], "origin 1\nsupport 2\nother 3\n")
        go(a, STEADY, STEADY, STEADY)
        said += asked(a)
        out.clean(known | names(a), said)
    kept, shown = entries(a)[way], B.run(m.Plugin().get_game(a, True))["tune"][GOAL]
    eq([shown[k] for k in ("gfx", "mirrors", "raised", "no_raise")], [e[k] for k in ("gfx", "mirrors", "raised", "no_raise")])
    assert {"origin", support.KEY} <= set(kept) and secrets(kept), "and the notes are still in the file"


@test
def it_would_be_told():
    """A way out that doesn't go through it, or one that forgets a place, isn't taken for good. (One that goes by the name is told by a_games_own_settings_stay.) What's read of an entry has none in it already
    (_tune_get, by noted.plain), so here it's read as it's kept: it's the way out that's tried. Each of the two by itself, in either_of_the_two_is_enough."""
    real = outward.tune
    broken = {"nothing taken out": lambda e: json.loads(json.dumps(e)), "not in the check": lambda e: {**real(e), **({"check": e["check"]} if "check" in e else {})}, "not in what there was": lambda e: {**real(e), **({"unspent": e["unspent"]} if "unspent" in e else {})},
              "only one of them": lambda e: {**real(e), **({support.KEY: e[support.KEY]} if support.KEY in e else {})}}
    # each of the places where what transition.py gives goes, forgotten by itself
    def but(at: tuple, k: str):
        def f(e):
            out = real(e)
            x, y = e, out
            for p in at:
                x, y = (x or {}).get(p), (y or {}).get(p)
            if x and y is not None and x.get(k):
                y[k] = x[k]
            return out
        return f
    each = {f"{'.'.join(at) or 'entry'}.{k}": but(at, k) for at, k in (((), "origin"), ((), "support"), (("check",), "origin"), (("check",), "fresh"), (("unspent", "was"), "origin"))}
    for name, f, by in [*((n, f, APART) for n, f in broken.items()), ("nothing taken out", broken["nothing taken out"], TOGETHER), *((n, f, TOGETHER) for n, f in each.items())]:
        a = game()
        m.outward, m.noted = types.SimpleNamespace(tune=f), AS_KEPT  # (main.py's: what's looked at beside goes on by the real ones)
        life.told = []
        try:
            life(a, SEQ, True, by=by)
        except AssertionError as e:
            assert "an answer" in str(e), (name, e)
        else:
            raise RuntimeError(f"it wasn't told: {name}")
        finally:
            m.outward, m.noted = outward, noted


AS_KEPT = types.SimpleNamespace(plain=lambda g: g)  # read with all there is in it


@test
def either_of_the_two_is_enough():
    """What's read has none, and what goes out has none. Without the first, the way out still stops them, and it's seen in what's read; without the second, there's nothing to stop; without both, they're in the answer."""
    through = types.SimpleNamespace(tune=lambda e: json.loads(json.dumps(e)))
    for by in (APART, TOGETHER):
        seen = {}
        for name, reads, leaves in (("both", noted, outward), ("only the way out", AS_KEPT, outward), ("only what's read", noted, through), ("neither", AS_KEPT, through)):
            a = game()
            m.noted, m.outward, life.told = reads, leaves, []
            try:
                life(a, SEQ[:3], True, by=by)
                told = None
            except AssertionError as e:
                told = str(e)[:10]
            known = secrets(list(entries(a).values()))
            in_answer = json.dumps(B.run(m.Plugin().get_game(a, True))["tune"])
            in_read = json.dumps([m._tune_get(a, g) for g in m.optimal.GOALS])
            m.noted, m.outward = noted, outward
            assert known, "there were some in the file"
            seen[name] = [told, any(x in in_read for x in known), any(x in in_answer for x in known)]
        eq(seen, {"both": [None, False, False], "only the way out": [None, True, False], "only what's read": [None, False, False], "neither": ["an answer:", True, True]})
    # and the way out by itself, given an entry as it's kept
    e = next(x for x in entries(a).values() if places(x))
    eq([bool(secrets(e)), secrets(outward.tune(e)), bool(secrets(through.tune(e)))], [True, set(), True])


@test
def an_older_layout_once_its_been_applied():
    """game_state notes that what was new is in place, with everything still in the entry, also where the bench puts what noted.py knows no place for (check.support, and the one of what there was). It's told nothing of it; the file keeps
    all but what was new; and what noted.py would let go of is just those, where nobody but the bench puts any: nothing of what's learned."""
    a = game()
    with X.Watched() as o:
        go(a, SHORT, SHORT, "optimize", SHORT)  # (a step being checked, with a look at it)
        way = next(iter(entries(a)))
        values, sessions = notes_of(o, a)[way]
    e = {**entries(a)[way], "new": [S], "dir": "down", "unspent": {"as": ["1", GOAL, 60], "was": {"gfx": {S: "3"}}}}
    assert set(sessions) == {"step", "after"} and e["check"], sessions
    mine = with_notes(e, {**values, "unspent": {"origin": {"gfx": values["origin"]["gfx"]}}}, sessions)
    retune(a, lambda g: g.update({way: mine}))
    known = secrets(mine)
    eq({"check.support", "was.support"} <= places(mine), True, f"{places(mine)}")
    said = {k: v for k, v in noted.plain({"x": mine})["x"].items()}
    optimize(a)
    before = entries(a)[way]
    with Out() as out:
        answers = [B.run(m.Plugin().game_state(a, {})), B.run(m.Plugin().get_game(a, True))]
        out.clean(known | names(a), answers)
    after = entries(a)[way]
    eq(["new" in before, "new" in after], [True, False], "it did write")
    eq({k: v for k, v in after.items() if k != "at"}, {k: v for k, v in mine.items() if k not in ("new", "at")}, "and all the rest is there, notes and all")
    says, notes = noted.apart(after)
    eq({k: v for k, v in says.items() if k != "at"}, {k: v for k, v in said.items() if k not in ("new", "at")}, "what's learned is whole")
    eq(m._tune_get(a, GOAL), says)
    back = noted.together(says, notes)
    gone = {(p, k) for p, x, y in (("check", after["check"], back["check"]), ("was", after["unspent"]["was"], back["unspent"]["was"]), ("entry", after, back), ("unspent", after["unspent"], back["unspent"])) for k in x if k not in y}
    eq(gone, {("check", support.KEY), ("was", support.KEY)}, "what it has no place for")
    eq([notes[support.KEY], notes["origin"], notes["unspent"]["origin"]], [mine[support.KEY], mine["origin"], mine["unspent"]["was"]["origin"]], "and all it has a place for is there")
    # one that were only there would be let go with it, and it's not one that transition.py gives
    lone = json.loads(json.dumps(after))
    lone["check"][support.KEY]["step"] = [{"sid": "only", "of": "here"}]
    eq(["only" in secrets(lone), "only" in secrets(noted.together(*noted.apart(lone)))], [True, False])
    eq({k for given in M.decisions().values() for k in (M.transition.moved(*given)["notes"].get("check") or {})} <= {"origin", "fresh"}, True)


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
