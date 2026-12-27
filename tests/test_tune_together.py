"""An entry of tune.json written with whose each thing in it is, in one go (main.py's _update_tune, given a `note` that nobody in the plugin gives; advisor/transition.py and noted.py, docs/design/b06/NOTES.md). With the
backend's own decisions on made-up games, in files of the run's own: nothing's kept nor connected.  Usage: python3 tests/test_tune_together.py"""
import ast
import itertools
import json
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import origin_bench as OB  # noqa: E402
import test_noted as N  # noqa: E402
import test_notes_out as P  # noqa: E402
import test_session_ids as B  # noqa: E402
import test_support_real as X  # noqa: E402
import test_transition as M  # noqa: E402
import watch_bench as W  # noqa: E402
from origin_bench import entries, m, origin, saved, who  # noqa: E402
from test_noted import go_on  # noqa: E402
from test_origin_real import GOAL, HERE, S, SHORT, SPARE, STEADY, eq, game, go, late, low, optimize, pair, retune  # noqa: E402
from test_outward import Out  # noqa: E402
from test_tune_plain import others, rest, without  # noqa: E402

from advisor import filesafe, noted, outward, transition  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


class Written(M.Through):
    """Every change of an entry written by main.py's own _update_tune with its notes, that transition.py works out as it asks for them. What there's of them is in the file and nowhere else. Beside it, the bench that keeps its own
    apart (Through) and the origins' one go on looking at what the entries say: the file has to have the same notes as the first, each time."""

    def __enter__(self):
        self.plain_, me = m._update_tune, self
        self.asked, self.apart_, self.twice = [], [], 0

        def update(a, goal, fn, fps=None, ctx=None, **k):
            g = m.optimal.GOAL_OF_PRESET.get(goal, goal)
            way = m._tune_key(g, int(fps or m._game_fps(a, g)), ctx or m._tune_ctx(a, g))

            # (all that may take a lock, before: `note` is asked with the one of tune.json taken)
            w, places, rows, (how, rec, _, word) = who(a, way), X.where(a), m._sessions_all().get(str(a)) or [], OB.NOW.get()
            same = {k: v for k, v in saved(rec).items() if isinstance(v, (str, int, float))}
            row = next((r for r in reversed(rows) if all(r.get(k) == v for k, v in same.items())), None)

            def note(notes, says, was, now, out):
                assert m._TUNE_LOCK.locked(), "under the same lock"
                assert not any(noted.apart(x)[1] for x in (says, was, now)), "by what it says alone"
                step = bool(word)  # (it's been told by now)
                event = transition.SESSION if step else transition.BACK if how == "again" and out else transition.OTHER
                r = transition.moved(notes, says, was, now, w, event, word if step else None, row if step else None, rows, places)
                me.asked.append((way, event, r["credited"], r["why"]))
                return r["notes"]

            def alone(gt):
                assert not noted.apart(gt)[1], "who decides finds none in it"
                out = fn(gt)
                assert not noted.apart(gt)[1], "nor puts any: what an offer had, back over what there is now"
                return out
            real, times = m._write_atomic, []
            m._write_atomic = lambda p, text: (times.append(p) if p == m.TUNE_FILE else None, real(p, text))[1]
            try:
                return me.plain_(a, goal, alone, fps, ctx, note=note, **k)
            finally:
                m._write_atomic = real
                me.twice += len(times) > 1
        m._update_tune = update
        return super().__enter__()

    def __exit__(self, *x):
        try:
            super().__exit__(*x)
        finally:
            m._update_tune = self.plain_  # (whatever it finds, the next test has its own)
        assert not self.twice, "one write each time, at most"
        assert not self.apart_, ("what's in the file isn't what was worked out", self.apart_[:2])

    def _note(self, a, way, before, now, was, said, step):
        super()._note(a, way, outward.tune(before), outward.tune(now), was, said, step)
        says, notes = noted.apart(now)
        if notes != M.notes(self, a, way):
            self.apart_.append((way, notes, M.notes(self, a, way)))


def known(a, way=HERE) -> dict:
    e = entries(a).get(way) or {}
    return {k: v for k, v in origin.known(e, who(a, way)).items() if v not in ([], {})}


def by(a, field, key=None, way=HERE):
    """Which session of the game's a value is said to be of, by its place in the history."""
    x = (entries(a)[way].get("origin") or {}).get(field)
    x = (x or {}).get(key) if key else x
    n = lambda y: sids(a).index(y["sid"]) + 1 if y else None  # noqa: E731
    return [n(y) for y in x] if isinstance(x, list) else n(x)


def sids(a) -> list:
    return [r["id"]["sid"] for r in B.rows(a)]


# ---------------------------------------------------------------- the way of writing

@test
def the_same_is_learned_and_its_kept_in_one_go():
    """Whole lives on each kind of game: the entry says the same as with nobody noting, at each step; the file has its notes, just what they'd be kept apart; and the others are as they were."""
    for name, make, but in (("ini", game, None), ("unreal", W.unreal, None), ("two under one name", pair, None), ("at its lowest", low, None), ("among others", game, ())):
        out, writes = [], []
        for noting in (True, False):
            a, B.CLOCK, steps = make(), itertools.count(1), []
            retune(a, lambda g: None)
            if but is not None:
                others(a, but)
                if not noting:
                    without()
            was, real = rest(a, HERE), m._write_atomic
            m._write_atomic = lambda p, t, real=real: (writes.append((noting, p == m.TUNE_FILE)), real(p, t))
            try:
                with (Written() if noting else M.Through()):
                    for x in N.SEQ:
                        go_on(a, (x,))
                        steps.append(W.plain(noted.plain(entries(a)), a))
                        eq(rest(a, HERE), was, name)
            finally:
                m._write_atomic = real
            out.append(steps)
        eq(out[0], out[1], name)
        eq(noted.apart(entries(a)[HERE])[1], {}, "with nobody noting there's nothing")
        noting, not_ = (sum(n is x and t for n, t in writes) for x in (True, False))
        assert noting >= not_ > 5, f"{name}: as many writes, and one more only when the notes alone are others: {noting}, {not_}"


@test
def nobody_in_the_plugin_asks_for_it():
    """main.py calls it as ever: with no `note`, whatever's in the entry goes on in it, nothing's looked at, and none is made."""
    tree = ast.parse((Path(__file__).resolve().parent.parent / "main.py").read_text())
    calls = [x for x in ast.walk(tree) if isinstance(x, ast.Call) and "_update_tune" in (ast.unparse(x.func), *(ast.unparse(y) for y in x.args))]
    eq(len(calls), 3, "taken back, in place and voted")
    for x in calls:
        inner = x.args if ast.unparse(x.func) == "_update_tune" else x.args[1:]  # (handed to a thread)
        assert len(inner) <= 5 and not any(k.arg in ("note", None) for k in x.keywords) and not any(isinstance(y, ast.Starred) for y in inner), ast.unparse(x)[:120]
    assert not any("transition" in ast.unparse(x) for x in ast.walk(tree) if isinstance(x, (ast.Import, ast.ImportFrom, ast.Attribute)))
    a = game()
    go(a, SHORT, SHORT, "optimize", SPARE, SPARE)
    eq(noted.apart(entries(a)[HERE])[1], {})


# ---------------------------------------------------------------- a value that comes back

def there_and_back(last) -> tuple:
    """Down to 13 W (A), and what it's lowered from goes back by two sessions of here, 15 (B); then down again to where it was (A): it's that last time that `last` plays. → the game"""
    a = game()
    go(a, SPARE, SPARE)
    eq([entries(a)[HERE]["watts"], known(a)["watts"], by(a, "watts")], [13, True, 2], "A, of the second")
    go(a, "optimize", SHORT, SHORT)
    eq([entries(a)[HERE]["watts"], known(a)["watts"], by(a, "watts")], [15, True, 4], "B, of the fourth")
    retune(a, lambda g: g[HERE].pop("floor"))  # (it wouldn't go under it again by itself: what's tried is whose it is)
    optimize(a)
    last(a)
    eq(entries(a)[HERE]["watts"], 13, "and A again")
    return a


@test
def the_same_value_again_isnt_the_first_ones():
    """A → B → A. With nothing that proves the last, it's nobody's: it doesn't get back whose the first was, though the value, and so its seal, would be the same. With sessions of here it's of the last. Left as they were, with nobody
    working them out, the first's would stand again."""
    with Written() as o:
        first = {}

        def unproven(a):
            first["o"] = [r["id"]["sid"] for r in B.rows(a)][1]
            late(a, SPARE)
            go(a, SPARE)
        a = there_and_back(unproven)
        eq([known(a)["watts"], (entries(a)[HERE].get("origin") or {}).get("watts"), o.asked[-1][1:3]], [False, None, (transition.SESSION, False)])
        assert first["o"] not in json.dumps((entries(a)[HERE].get("origin") or {}).get("watts") or ""), "not of the first"
        a = there_and_back(lambda a: go(a, SPARE, SPARE))
        eq([known(a)["watts"], by(a, "watts"), o.asked[-1][1:3]], [True, 6, (transition.SESSION, True)], "with new evidence, it's the new one's")
    # nobody works them out: what was noted of A, left next to whatever comes, is believed as A comes back
    a = game()
    with Written():
        go(a, SPARE, SPARE)
    old, w = noted.apart(entries(a)[HERE])[1], who(a, HERE)
    seen = [origin.known(noted.together({**noted.plain({"x": entries(a)[HERE]})["x"], "watts": v}, old), w)["watts"] for v in (13, 15, 13)]
    eq(seen, [True, False, True], "which is why it isn't left there")


@test
def what_is_put_back_is_whose_it_was():
    """A → B → A as what was kept is put back: an offer that's taken back, and a step in the graphics that didn't help. It's nothing learned again: it's of the session that first learned it, and with that lost it's nobody's, whoever puts
    it back."""
    for lost in (False, True):
        with Written() as o:
            a = game()
            go(a, SPARE, SPARE, "optimize", SPARE, SPARE)
            eq([entries(a)[HERE]["watts"], by(a, "watts"), entries(a)[HERE]["unspent"]["was"]["watts"]], [11, 4, 13])
            if lost:
                retune(a, lambda g: g[HERE]["unspent"]["was"].pop("origin"))
                for n in o.mine.values():
                    n.pop("unspent")
            go(a, SHORT)
            eq([entries(a)[HERE]["watts"], known(a)["watts"]], [13, not lost])
            if not lost:
                eq(by(a, "watts"), 2, "of the second, that learned it, and not of the one that took the offer back")
            assert any(x[1] == transition.BACK for x in o.asked), "it was taken back"
    for lost in (False, True):
        with Written() as o:
            a = game()
            go_on(a, (SHORT, SHORT, "optimize", "update", SHORT, SHORT, "optimize"))
            eq([entries(a)[HERE]["gfx"], by(a, "gfx", S), entries(a)[HERE]["check"]["before"]], [{S: "1"}, 4, "2"])
            if lost:
                retune(a, lambda g: g[HERE]["check"].pop("origin"))
                for n in o.mine.values():
                    n["check"].pop("origin")
            go(a, SHORT, SHORT)
            eq([entries(a)[HERE]["gfx"], known(a)["gfx"][S], known(a)["cpu_limited"]], [{S: "2"}, not lost, True])
            if not lost:
                eq([by(a, "gfx", S), by(a, "cpu_limited")], [2, 6], "the value's of who learned it, and that it didn't help, of who saw it")


# ---------------------------------------------------------------- eight alike

@test
def one_more_vote_when_they_are_all_alike():
    """Eight votes alike and one more: the entry's just what it was, and whose they are isn't. That's written, and nothing else is another, nor when it was. With nobody noting, nothing's written, as ever."""
    a = game()
    with Written() as o:
        go(a, *[STEADY] * 8)
        e = entries(a)[HERE]
        eq([len(e["votes"]), len({json.dumps(v) for v in e["votes"]}), [n["sid"] for n in e["support"]["votes"]]], [8, 1, sids(a)[-8:]])
        for _ in range(3):
            asked, kept = len(o.asked), m.TUNE_FILE.read_text()
            go(a, STEADY)
            now = entries(a)[HERE]
            eq([outward.tune(now), [n["sid"] for n in now["support"]["votes"]]], [outward.tune(e), sids(a)[-8:]], "the last eight, one by one")
            assert len(o.asked) > asked and m.TUNE_FILE.read_text() != kept
    had = (m.TUNE_FILE.read_bytes(), m.TUNE_FILE.stat().st_mtime_ns)
    go(a, STEADY)
    eq((m.TUNE_FILE.read_bytes(), m.TUNE_FILE.stat().st_mtime_ns), had, "with nobody noting, there's nothing to write")
    # one that isn't seen from its start is a vote of nobody's, among seven of here
    a = game()
    with Written():
        go(a, *[STEADY] * 9)
        late(a, STEADY)
        ns = entries(a)[HERE]["support"]["votes"]
        eq([n and n["sid"] for n in ns], [*sids(a)[-8:-1], None])


# ---------------------------------------------------------------- nothing written

@test
def when_it_cant_be_written():
    """The disk says no at any of the changes: neither the entry nor its notes are others, and from there it goes on by what's in the file. A session that wasn't written is no vote, and signs nothing. When only the notes would change
    too, and when it's working them out that fails."""
    kinds = {"a vote": ((), SHORT), "a step": ((SHORT,), SHORT), "undone": ((SHORT, SHORT, "optimize", SHORT), SHORT), "an offer": ((SPARE,), SPARE), "taken back": ((SPARE, SPARE, "optimize", SPARE, SPARE), SHORT), "one more alike": ((STEADY,) * 8, STEADY)}
    for name, (before, x) in kinds.items():
        for where, what in ((m, "_write_atomic"), (os, "replace")):
            a = game()
            retune(a, lambda g: None)
            with Written():
                go_on(a, before)
            had, real = m.TUNE_FILE.read_bytes(), getattr(where, what)
            seen = []

            def no(*args, **k):
                if any(str(y).startswith(str(m.TUNE_FILE)) for y in args):
                    seen.append(1)
                    raise OSError("made up: no room")
                return real(*args, **k)
            with Written() as o:
                o.mine = {(str(a), who(a, way)["game"], way): noted.apart(e)[1] for way, e in entries(a).items()}
                setattr(where, what, no)
                try:
                    go(a, x)
                finally:
                    setattr(where, what, real)
            assert seen, f"{name}: it did try to write"
            eq(m.TUNE_FILE.read_bytes(), had, f"{name} {what}")
            assert not m._TUNE_LOCK.locked()
            sid = sids(a)[-1]
            eq(sid in m.TUNE_FILE.read_text(), False)
    # as they're worked out
    a = game()
    with Written():
        go(a, SPARE, SPARE)
    had = m.TUNE_FILE.read_bytes()

    def fails(*_):
        raise ValueError("made up")
    for fn in (lambda g: g.update(floor=11), lambda g: None):
        try:
            m._update_tune(a, GOAL, fn, 60, None, note=fails)
            raise RuntimeError("it was hushed")
        except ValueError:
            pass
        eq([m.TUNE_FILE.read_bytes(), m._TUNE_LOCK.locked()], [had, False])


@test
def after_a_write_that_failed():
    """The next ones go on from what the file says, and it's learned the same as with nobody noting. The session that was lost is still in the history, and nobody noted it: a decision that may go by it isn't signed. One it couldn't be
    a vote of is, by the ones that are noted. The benches beside it are there all along, and see nothing that's believed and shouldn't be."""
    def no(p, text, real=m._write_atomic):
        if p == m.TUNE_FILE:
            raise OSError("made up")
        return real(p, text)

    def life(noting, before, lost, *then):
        a, B.CLOCK, seen, real = game(), itertools.count(1), [], m._write_atomic
        with (Written() if noting else M.Through()) as o:
            go_on(a, before)
            m._write_atomic = no
            try:
                go(a, lost)
            finally:
                m._write_atomic = real
            o.mine = {(str(a), who(a, way)["game"], way): noted.apart(e)[1] for way, e in entries(a).items()}  # (what was kept apart went on; what's in the file is what there is)
            for x in then:
                go_on(a, x)
                seen.append([noted.plain(entries(a))[HERE].get("watts"), known(a).get("watts"), by(a, "watts") if noting else None, o.asked[-1][2:] if noting else None])
        return W.plain(noted.plain(entries(a)), a), seen
    between, first = ((SPARE,), SPARE, (SPARE,), ("optimize", SPARE, SPARE)), ((), SPARE, (SPARE, SPARE))
    for case, want in ((between, [[13, False, None, (False, "together")], [11, True, 5, (True, None)]]), (first, [[13, True, 3, (True, None)]])):
        (x, seen), (y, _) = life(True, *case), life(False, *case)
        eq([x, seen], [y, want])


@test
def what_was_left_out_is_still_its_own():
    """Watts that can't be are left out before the entry's worked on, and stay in the file. A session that teaches nothing leaves them there with whose they were."""
    a = game()
    with Written():
        go(a, SPARE, SPARE)
    w, says = who(a, HERE), {**noted.plain(entries(a))[HERE], "watts": 300, "lowered": [300, 15]}
    says.pop("new", None)
    n = {"origin": origin.decided({}, says, [("watts",), ("spent",), ("lowered", 300), ("lowered", 15)], w, "s1")["origin"]}
    e = noted.together(says, n)
    assert all(origin.known(e, w)["lowered"]) and origin.known(e, w)["watts"] and m._tune_get(a, GOAL) != says
    retune(a, lambda g: g.update({HERE: e}))
    had, given = m.TUNE_FILE.read_bytes(), []

    def note(notes, says, was, now, out):
        given.append([saved(x) for x in (notes, says, was, now)])
        r = transition.moved(notes, says, was, now, w, transition.OTHER)
        for x in (notes, says, was, now):
            x.clear()  # (they're copies: nothing that's done with them gets to the file)
        return r["notes"]
    assert "watts" not in m._tune_get(a, GOAL), "it's left out"
    m._update_tune(a, GOAL, lambda g: None, 60, None, note=note)
    eq([m.TUNE_FILE.read_bytes(), given], [had, [[n, says, says, says]]])
    # what fn answered is what's answered, whatever's done with it
    def touches(notes, says, was, now, out):
        out["kind"] = "other"
        return notes
    eq(m._update_tune(a, GOAL, lambda g: {"kind": "x"}, 60, None, note=touches), {"kind": "x"})
    # and what isn't notes is no answer: nothing's written, and it's told
    for odd in (None, [], "x", 3):
        for fn in (lambda g: None, lambda g: g.update(floor=9)):
            try:
                m._update_tune(a, GOAL, fn, 60, None, note=lambda *_, odd=odd: odd)
                raise RuntimeError("it was taken for good")
            except ValueError:
                pass
            eq([m.TUNE_FILE.read_bytes(), m._TUNE_LOCK.locked()], [had, False], repr(odd))


@test
def another_games_by_now():
    """What's learned was of another game than the one the data are of now: nobody's asked whose anything is, and neither the entry nor its notes are touched"""
    a = game()
    with Written():
        go(a, SPARE, SPARE)
    had, asked = m.TUNE_FILE.read_bytes(), []
    for fn in (lambda g: g.update(floor=9), lambda g: None):
        eq(m._update_tune(a, GOAL, lambda g, fn=fn: (asked.append("fn"), fn(g)), 60, None, owner="another", note=lambda *x: asked.append("note") or {}), None)
    eq([asked, m.TUNE_FILE.read_bytes() == had], [[], True])


# ---------------------------------------------------------------- what isn't learned leaves no note

def copies() -> set:
    return {x.name for x in m.TUNE_FILE.parent.iterdir() if ".damaged-" in x.name}


def changes(**what):
    """Another process's, as the session waits: the entry says something else, with the notes it had"""
    def does(a):
        d = json.loads(m.TUNE_FILE.read_text())
        d[str(a)][HERE].update(what)
        m.TUNE_FILE.write_text(json.dumps(d))
    return does


def unread(a):
    def no(path, *x, real=m._to_change):
        if path == m.TUNE_FILE:
            raise OSError(5, "made up")
        return real(path, *x)
    m._to_change = no


def busy(a):
    def no():
        raise filesafe.Failed("busy", "made up")
    m._tune_turn = no


def unopened(a):
    m._tune_kept = lambda *_: None


INSTEAD = {"another offer": changes(watts=21, new=["watts"]), "the same, offered again": changes(new=["watts"], dir="up"), "one that isn't understood": changes(votes=1), "it can't be read": unread, "its turn doesn't come": busy}


def one_more(does, at, before=(SPARE, SPARE, "optimize"), x=SPARE, **says) -> tuple:
    """Two sessions that get 13 W on offer, with whose everything is in the file, they're applied, and one more played with them; does(it) as it opens, or as it's to say that they're in place, to vote or to take them back. says: what that one is made to say.
    → (the game, that session, what the file was from then, how many times `note` was asked since, the copies there were, all that came out)"""
    a, classify = game(), m.learn.classify
    keep = {n: getattr(m, n) for n in ("_to_change", "_tune_turn", "_tune_kept")}
    with Written() as o:
        go(a, *before)
        assert noted.apart(entries(a)[HERE])[1], "there are some to lose"
        had, real, left, whole = copies(), m._update_tune, [], m.TUNE_FILE.read_bytes()

        def then(app, goal, fn, *x, **k):
            if not left and at in (sys._getframe(1).f_code.co_name, fn.__name__):
                does(app)
                left.extend((m.TUNE_FILE.read_bytes(), len(o.asked)))
            return real(app, goal, fn, *x, **k)
        if at == "opening":
            does(a)
            left.extend((whole, len(o.asked)))
        m._update_tune = then
        if says:
            m.learn.classify = lambda *_: says["kind"]
        try:
            with Out() as out:
                go(a, x)
                for n, f in keep.items():
                    setattr(m, n, f)
                kept = m.TUNE_FILE.read_bytes()
                said = [*P.asked(a), B.run(m.Plugin().game_state(a, {}))]
        finally:
            m._update_tune, m.learn.classify = real, classify
            for n, f in keep.items():
                setattr(m, n, f)
        assert left, f"{at}: it got there"
        return a, sids(a)[-1], left[0], kept, len(o.asked) - left[1], had, out, said


@test
def what_a_session_doesnt_teach_leaves_no_note():
    """The offer is another by the time it's to be noted in place or voted on, or it isn't understood, or what's learned can't be read then or as it was opened: `note` isn't asked, the file's the very one there was, with no copy, and that
    session is nowhere in it. Nor is any note told to the panel, the list, a notice or the log. The control: with nothing in between, it's noted, and it isn't told either"""
    for at in ("_confirm_new", "step"):
        for name, does in INSTEAD.items():
            if at == "_confirm_new" and name.startswith("the same"):
                continue  # (its own is on offer just like that, then)
            a, sid, left, now, asked, had, out, said = one_more(does, at)
            eq([now == left, asked, copies() == had, sid.encode() in now], [True, 0, True, False], (at, name))
            out.clean(P.names(a) | P.secrets(json.loads(now)), said)
    a, sid, left, now, asked, had, out, said = one_more(unopened, "opening")
    eq([now == left, asked, copies() == had, sid.encode() in now], [True, 0, True, False], "nobody knows what it was opened with")
    assert any("as it was opened: the session says nothing" in x for x in out.lines), "it got there"
    out.clean(P.names(a) | P.secrets(json.loads(now)), said)
    a, sid, left, now, asked, had, out, said = one_more(lambda a: None, "step")
    eq([now == left, asked, copies() == had, sid.encode() in now], [False, 1, True, True], "the control")
    out.clean(P.names(a) | P.secrets(json.loads(now)), said)


@test
def one_that_would_be_taken_back():
    """The same as a session that doesn't hold is to take an offer back. The control: it does, and what's back is noted"""
    unapplied = {"before": (SPARE, SPARE), "x": SHORT}
    for name, does in INSTEAD.items():
        a, sid, left, now, asked, had, out, said = one_more(does, "_reconsider", **unapplied)
        eq([now == left, asked, copies() == had, sid.encode() in now], [True, 0, True, False], name)
        out.clean(P.names(a) | P.secrets(json.loads(now)), said)
    a, _sid, left, now, asked, had, out, said = one_more(lambda a: None, "_reconsider", **unapplied)
    eq([now == left, asked > 0, copies() == had, entries(a)[HERE].get("new")], [False, True, True, None], "the control")
    out.clean(P.names(a) | P.secrets(json.loads(now)), said)


@test
def a_session_that_says_nothing():
    """It gets to the vote, and it's neither one nor another: whose each thing is stays as it was, also with eight votes alike, and it's nowhere in the file"""
    for before in ((SPARE, SPARE, "optimize"), (STEADY,) * 8):
        _a, sid, left, now, asked, had, _out, _said = one_more(lambda a: None, "step", before, STEADY, kind=None)
        eq([now == left, asked, copies() == had, sid.encode() in now], [True, 1, True, False], len(before))


@test
def what_fails_isnt_told():
    """Whoever works out whose each thing is fails, and what it says has a session's name: the log only says of what kind it was"""
    a, asked = game(), []
    with Written():
        go(a, SPARE, SPARE, "optimize")
    had, real = m.TUNE_FILE.read_bytes(), m._update_tune

    def fails(*_):
        asked.append(1)
        raise KeyError(sids(a)[0])
    m._update_tune = lambda *x, **k: real(*x, **{**k, "note": fails})
    try:
        with Out() as out:
            go(a, SPARE)
    finally:
        m._update_tune = real
    assert asked and any("KeyError" in x for x in out.lines), out.lines[-4:]
    eq(m.TUNE_FILE.read_bytes(), had)
    out.clean(P.names(a) | P.secrets(json.loads(had)), [])


@test
def nor_what_it_came_from():
    """The error that comes out has nothing behind it: its whole traceback, with whatever it's chained to, has neither the session's name nor the text of the first one, and says what it was. Whatever kind that was (a disk's too, or a
    turn's, that aren't taken for a write that failed), chained to another or not, and with the entry changed or only its notes"""
    sid, text = "5e5510nf1c71c1a0", "synthetic text of the first error"

    def chained(*_):
        try:
            raise LookupError(text, sid)
        except LookupError as e:
            raise RuntimeError(f"{text}: {sid}") from e

    def raises(e):
        def note(*_):
            raise e
        return note
    kinds = {"RuntimeError": chained, "KeyError": raises(KeyError(sid, text)), "OSError": raises(OSError(28, text, sid)), "Failed": raises(filesafe.Failed("busy", f"{text} {sid}"))}
    a = game()
    with Written():
        go(a, SPARE, SPARE)
    had = m.TUNE_FILE.read_bytes()
    for kind, note in kinds.items():
        try:
            note()
        except Exception as e:  # noqa: BLE001
            first = "".join(traceback.format_exception(e))
        assert sid in first and text in first, "they'd be seen, if it were there"
        for name, fn in (("changed", lambda g: g.update(floor=9)), ("only its notes", lambda g: None)):
            whole = None
            try:
                m._update_tune(a, GOAL, fn, 60, None, note=note)
            except Exception as e:  # noqa: BLE001
                whole = "".join(traceback.format_exception(e))
            assert whole, f"{kind}, {name}: it was hushed"
            eq([sid in whole, text in whole], [False, False], (kind, name))
            eq(whole.splitlines()[-1], f"ValueError: whose each thing is couldn't be worked out: {kind}", name)
            eq([m.TUNE_FILE.read_bytes() == had, m._TUNE_LOCK.locked()], [True, False], (kind, name))


@test
def an_answer_that_says_no_isnt_asked_whose_it_is():
    """Whoever's to change it says it was of something else (False) and leaves it as it was: nothing's written, though `note` would have given others. If it says nothing (None), it's asked: with eight alike, whose they are does change"""
    a = game()
    with Written():
        go(a, SPARE, SPARE)
    had, new, asked = m.TUNE_FILE.read_bytes(), {"support": {"votes": [None]}}, []

    def note(*x):
        asked.append(x[-1])
        return new
    eq([m._update_tune(a, GOAL, lambda g: False, 60, None, note=note), asked, m.TUNE_FILE.read_bytes() == had], [False, [], True])
    d = {**json.loads(had), "7000001": ["unexpected"]}  # (and what nobody understands of another game goes on being there, with only the notes written)
    m.TUNE_FILE.write_text(json.dumps(d))
    eq([m._update_tune(a, GOAL, lambda g: None, 60, None, note=note), asked, noted.apart(entries(a)[HERE])[1]], [None, [None], new])
    eq([json.loads(m.TUNE_FILE.read_text())["7000001"], outward.tune(entries(a)[HERE])], [["unexpected"], outward.tune(d[str(a)][HERE])])


@test
def over_one_that_isnt_understood():
    """It vouches for nothing: `note` is given none of its notes, nor what it said. If it fails, or gives what can't be kept, there's no copy of the file either; if it doesn't, the file's kept first, whole, and the new one has only the new notes"""
    a = game()
    with Written():
        go(a, SPARE, SPARE)
    changes(votes=1)(a)
    had, whole, given = copies(), m.TUNE_FILE.read_bytes(), []

    around = {}
    around["x"] = around
    bad = [None, {"support": {"votes": {"a"}}}, {"support": {("a", 1): 1}}, {"support": around}, {"origin": object()}]  # (fails, and what can't be kept)

    def note(notes, says, was, now, out):
        given.append([notes, says])
        if len(given) > len(bad):
            return {}
        if len(given) == 1:
            raise KeyError("made up")
        return bad[len(given) - 1]
    for _ in bad:
        try:
            m._update_tune(a, GOAL, lambda g: g.update(floor=9), 60, None, note=note)
            raise RuntimeError("it was hushed")
        except ValueError as e:
            assert str(e).startswith("whose each thing is couldn't be worked out: ") and "made up" not in str(e), e
        eq([m.TUNE_FILE.read_bytes(), copies()], [whole, had])
    m._update_tune(a, GOAL, lambda g: g.update(floor=9), 60, None, note=note)
    (kept,) = copies() - had
    eq([given, json.loads((m.TUNE_FILE.parent / kept).read_text()), noted.apart(entries(a)[HERE])[1]], [[[{}, {}]] * (len(bad) + 1), json.loads(whole), {}])


DAMAGED = {"cut short": b"{", "a list": b"[]", "empty": b"", "none": b"null", "not text": b'{"7": "\xff\xfe"}', "its line ends": b'{"7000001":\r\n {"x": 1}'}


def folder() -> dict:
    """All there is next to tune.json, byte by byte, and which file each is"""
    return {x.name: (x.read_bytes(), x.stat().st_ino) for x in m.TUNE_FILE.parent.iterdir() if x.is_file() and x.name.startswith(m.TUNE_FILE.name)}


def reads_once(f) -> tuple:
    """→ (what f gives, or the error it raises; how many times tune.json was read to be written again: what only looks at it, _load_tune, is another thing)"""
    keep, seen = (Path.read_text, Path.read_bytes), []

    def counted(real):
        def read(path, *x, **k):
            if path == m.TUNE_FILE and sys._getframe(1).f_code.co_name == "_to_change":
                assert m._TUNE_LOCK.locked(), "under the lock"
                seen.append(1)
            return real(path, *x, **k)
        return read
    Path.read_text, Path.read_bytes = map(counted, keep)
    try:
        out = f()
    except Exception as e:  # noqa: BLE001
        out = e
    finally:
        Path.read_text, Path.read_bytes = keep
    return out, len(seen)


@test
def a_file_damaged_whole_is_left_as_it_is():
    """With a `note`, the whole file damaged: if the notes fail, aren't any or can't be kept, or nothing's learned, or it's another game's, the very same file is there, and no copy. It's read once"""
    a, asked = game(), []

    def fails(*_):
        asked.append(1)
        raise KeyError("made up")

    def change(g):
        g.update(watts=16)
    ways = {"it fails": (change, fails, {}, "KeyError"), "no notes": (change, lambda *_: None, {}, "it isn't a dict"), "can't be kept": (change, lambda *_: {"origin": object()}, {}, "TypeError"),
            "of something else": (lambda g: False, fails, {}, False), "nothing learned": (lambda g: None, fails, {}, None), "another game's": (change, fails, {"owner": "another"}, None)}
    for name, raw in DAMAGED.items():
        m.TUNE_FILE.write_bytes(raw)
        had = folder()
        for way, (fn, note, k, want) in ways.items():
            asked.clear()
            out, n = reads_once(lambda: m._update_tune(a, GOAL, fn, 60, None, **{"owner": m._standing(a), **k}, note=note))  # noqa: B023
            eq([str(out) if isinstance(out, ValueError) else out, len(asked), n],
               [f"whose each thing is couldn't be worked out: {want}" if isinstance(want, str) else want, int(way == "it fails"), int(way != "another game's")], (name, way))
            eq([folder() == had, m._TUNE_LOCK.locked()], [True, False], (name, way))


@test
def a_file_damaged_whole_is_kept_as_its_written_over():
    """With a `note` and something to write: there's one copy, byte by byte, before tune.json is another, and then the entry with its notes. If the copy can't be whole, or what comes after it fails, the very same file is there and no copy
    nor part of one. So with an entry that isn't understood in a file that's fine"""
    a, new = game(), {"support": {"votes": [None]}}
    odd = json.dumps({str(a): {HERE: {"votes": 1}}, "7000001": ["unexpected"]}, indent=3).encode()

    def learn():
        return m._update_tune(a, GOAL, lambda g: g.update(watts=16) or True, 60, None, owner=m._standing(a), note=lambda *_: new)
    for name, raw in {**DAMAGED, "only its entry": odd}.items():
        m.TUNE_FILE.write_bytes(raw)
        had, replace, sync = folder(), os.replace, os.fsync
        order = []

        def full(*_):
            raise OSError(28, "No space left on device")

        def fails(at):
            def no(x, to, *y, **k):
                if at(Path(to)):
                    full()
                return replace(x, to, *y, **k)
            return no
        for where, what, f in ((os, "fsync", full), (os, "replace", fails(lambda p: ".damaged-" in p.name)), (os, "replace", fails(lambda p: p == m.TUNE_FILE))):
            setattr(os, what, f)
            try:
                out, _n = reads_once(learn)
            finally:
                os.replace, os.fsync = replace, sync
            assert isinstance(out, OSError), (name, what, out)
            left = folder()
            left.pop(m.TUNE_FILE.name + ".tmp", None)  # (_write_atomic's own, that the next write goes over)
            eq([left == had, m._TUNE_LOCK.locked()], [True, False], (name, what))
        m.TUNE_FILE.with_name(m.TUNE_FILE.name + ".tmp").unlink(missing_ok=True)
        dumps = json.dumps

        def no_text(x, *y, **k):  # (what's to be written can't be made, and it isn't the disk's doing)
            if isinstance(x, dict) and isinstance(x.get(str(a)), dict) and x[str(a)].get(HERE, {}).get("watts") == 16:
                raise MemoryError("made up")
            return dumps(x, *y, **k)
        json.dumps = no_text
        try:
            out, _n = reads_once(learn)
        finally:
            json.dumps = dumps
        eq([type(out), folder() == had, m._TUNE_LOCK.locked()], [MemoryError, True, False], name)

        def seen(x, to, *y, **k):
            if str(to).startswith(str(m.TUNE_FILE)):
                order.append((".damaged-" in str(to), m.TUNE_FILE.read_bytes() == raw))
            return replace(x, to, *y, **k)
        os.replace = seen
        try:
            out = learn()
        finally:
            os.replace = replace
        eq([out, order], [True, [(True, True), (False, True)]], name)
        (kept,) = set(folder()) - set(had)
        eq([(m.TUNE_FILE.parent / kept).read_bytes(), entries(a)[HERE]["watts"], noted.apart(entries(a)[HERE])[1]], [raw, 16, new], name)
        now = folder()
        eq([learn(), folder() == now], [True, True], "and no more copies: the same again isn't written")


@test
def with_no_note_a_damaged_one_is_set_aside_as_ever():
    """As it's read, by its own name changed: also if nothing's learned"""
    a = game()
    for name, raw in DAMAGED.items():
        for learns in (False, True):
            m.TUNE_FILE.write_bytes(raw)
            had, ino = folder(), m.TUNE_FILE.stat().st_ino
            _out, n = reads_once(lambda: m._update_tune(a, GOAL, lambda g: g.update(watts=16) if learns else None, 60, None, owner=m._standing(a)))  # noqa: B023
            now = folder()
            (kept,) = set(now) - set(had)
            eq([n, now[kept]], [1, (raw, ino)], name)
            eq(entries(a)[HERE]["watts"] if m.TUNE_FILE.exists() else None, 16 if learns else None, name)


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
