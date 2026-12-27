"""Going back to an earlier version with whose each thing is noted in tune.json, and coming back (docs/design/b06/NOTES.md, "Going back to an earlier version"): the version that notes, on the bench, teaches an entry; an earlier one, by its
own reading and writing, goes on with it; and the one that notes comes back. Made-up games in a folder of the run's own. Nobody in the plugin notes anything: nothing here is connected.  Usage: python3 tests/test_notes_back.py"""
import hashlib
import itertools
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import test_tune_together as TT  # noqa: E402
from origin_bench import entries, m, origin, saved, who  # noqa: E402
from test_origin_real import FAR, GOAL, HERE, S, SHORT, SPARE, STEADY, eq, game, go, optimize, retune  # noqa: E402

from advisor import noted, support  # noqa: E402

TESTS = []
HELD = (0.95, 97, 10.0)

# How the earlier versions read and write an entry, as it was written in them (without what's said of it). All the rest they go by here is today's: what's looked at before voting or taking an offer back, too, that they did with fewer
# questions. They're kept here since a copy of the repository may not have its history.
# main.py at d4f0d8a, the last before what's learned was filtered on its way out: never released. Its _withdraw_spend is the same as today's, letter by letter. The ones before it had others, and aren't tried
BEFORE = r'''
def _update_tune(appid: int, goal: str, fn, fps=None, ctx: list | None = None):
    with _TUNE_LOCK:
        try:
            _to_change(TUNE_FILE)
        except OSError as e:
            decky.logger.error(f"Learning {appid}: {e}")
            return None
        d = _load_tune()
        goal = optimal.GOAL_OF_PRESET.get(goal, goal)
        exact = int(fps or _game_fps(appid, goal))
        game = d.setdefault(str(appid), {})
        ctx = ctx or _tune_ctx(appid, goal)
        key = _tune_key(goal, exact, ctx)
        ours = _ours(game)
        ours = _sound(appid, ours)  # its own too: what's learned now isn't put on top of watts that can't be, nor vouches for them
        kept = ours.get(key)
        gt = _with_estimate(ours, kept, goal, exact, ctx)
        est = json.loads(json.dumps(gt))
        out = fn(gt)
        if json.loads(json.dumps(gt)) == est:
            return out  # nothing learned: an estimate isn't written down as if it were
        own = kept is not None and not kept.get("estimated")
        if not own and not gt.get("settled") and all(gt.get(k) == est.get(k) for k in LEARNED):
            # played here, and nothing learned yet: what was noted is kept, and the estimate goes on being worked out
            gt = {k: v for k, v in gt.items() if k not in LEARNED and k != "inherited"}
            gt["estimated"] = True
        else:
            gt.pop("inherited", None)
            gt.pop("estimated", None)
        gt["at"] = int(time.time())
        game[key] = gt
        _write_atomic(TUNE_FILE, json.dumps(d))
        return out


def _tune_get(appid: int, goal: str, fps=None, ctx: list | None = None, raw: bool = False) -> dict:
    goal = optimal.GOAL_OF_PRESET.get(goal, goal)
    exact = int(fps or _game_fps(appid, goal))
    d = _ours(_load_tune().get(str(appid), {}))
    if not d:
        return {}
    ctx = ctx or _tune_ctx(appid, goal)
    d = d if raw else _sound(appid, d)
    return _with_estimate(d, d.get(_tune_key(goal, exact, ctx)), goal, exact, ctx)
'''
# main.py at v0.1.6, released
RELEASED = r'''
def _load_tune() -> dict:
    try:
        d = json.loads(TUNE_FILE.read_text())
    except (OSError, ValueError):
        return {}
    for game in d.values():  # before Dec 17 learning was kept per goal: the goal at its old FPS stop
        for k in [k for k in game if "@" not in k]:
            g = optimal.GOAL_OF_PRESET.get(k, k)
            game.setdefault(f"{g}@{_fps_stop(_goal_fps(g))}", game[k])
            del game[k]
    return d


def _update_tune(appid: int, goal: str, fn, fps=None):
    with _TUNE_LOCK:
        d = _load_tune()
        goal = optimal.GOAL_OF_PRESET.get(goal, goal)
        stop = _fps_stop(fps or _game_fps(appid, goal))
        game = d.setdefault(str(appid), {})
        key = f"{goal}@{stop}"
        if key not in game:
            game[key] = _tune_inherit(game, goal, stop)
        gt = game[key]
        gt.pop("inherited", None)
        if not gt.get("cpu_limited") and (mark := _tune_mark(game, goal, stop, gt.get("build"))):
            gt["cpu_limited"] = mark
        out = fn(gt)
        _write_atomic(TUNE_FILE, json.dumps(d))
        return out


def _stops(d: dict, goal: str) -> list:
    out = []
    for k, v in d.items():
        g, _, st = k.partition("@")
        if g == goal and st.isdigit() and isinstance(v, dict):
            out.append((int(st), v))
    return sorted(out, key=lambda x: x[0])


def _tune_mark(d: dict, goal: str, stop: int, build=None):
    return next((v["cpu_limited"] for s, v in reversed(_stops(d, goal)) if s < stop and v.get("cpu_limited")
                 and (not build or not v.get("build") or v["build"] == build)), None)


def _tune_inherit(d: dict, goal: str, stop: int) -> dict:
    out = {"inherited": True}
    for s, v in _stops(d, goal):
        if s > stop and (v.get("gfx") or v.get("watts")):
            if v.get("gfx"):
                out["gfx"] = dict(v["gfx"])
            if v.get("watts"):
                out["watts"] = _scale_watts(v["watts"], s, stop)
            if v.get("build"):
                out["build"] = v["build"]
            break
    mark = _tune_mark(d, goal, stop)
    if mark:
        out["cpu_limited"] = mark
    return out


def _tune_get(appid: int, goal: str, fps=None) -> dict:
    goal = optimal.GOAL_OF_PRESET.get(goal, goal)
    stop = _fps_stop(fps or _game_fps(appid, goal))
    d = _load_tune().get(str(appid), {})
    gt = d.get(f"{goal}@{stop}")
    if gt is None:
        return _tune_inherit(d, goal, stop)
    mark = not gt.get("cpu_limited") and _tune_mark(d, goal, stop, gt.get("build"))
    return {**gt, "cpu_limited": mark} if mark else gt
'''


def test(f):
    TESTS.append(f)
    return f


class Notes(TT.Written):
    """The version that notes, by main.py's own way of writing. (Without the benches beside it: they only know what they saw, and here somebody else wrote.)"""

    def _note(self, *x):
        pass

    def __exit__(self, *x):
        m._update_tune, m.Plugin._learn_from, m.Plugin._reconsider = self.plain_, self.learn, self.again
        assert not self.failed, self.failed

    @staticmethod
    def of(a) -> dict:
        return noted.apart(entries(a).get(HERE) or {})[1]


class Apart(Notes):
    """The protection that's proposed, only here: the notes are in a file of their own, and each entry's go by what the entry was as it was written, whole. One that says anything else by now has none.
    They're written before the entry, with the ones it had: whichever of the two entries the file ends up with, it finds its own."""
    FILE = m.TUNE_FILE.with_name("made_up_notes.json")

    @classmethod
    def all(cls) -> dict:
        return json.loads(cls.FILE.read_text()) if cls.FILE.exists() else {}

    @staticmethod
    def print_(entry: dict) -> str:
        return hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()

    @classmethod
    def of(cls, a) -> dict:
        e = entries(a).get(HERE)
        return cls.all().get(f"{a} {HERE}", {}).get(cls.print_(e), {}) if e else {}

    def __enter__(self):
        super().__enter__()
        inner = self.plain_
        self.first = inner

        def plain(a, goal, fn, fps, ctx, note, **k):
            def aside(notes, says, was, now, out):
                assert not notes, "the entry has none in it"
                new, d = note(self.of(a), says, was, now, out), self.all()
                d[f"{a} {HERE}"] = {self.print_(says): self.of(a), self.print_(now): new}
                m._write_own(self.FILE, json.dumps(d))
                return {}
            return inner(a, goal, fn, fps, ctx, note=aside, **k)
        self.plain_ = plain
        return self

    def __exit__(self, *x):
        self.plain_ = self.first
        super().__exit__(*x)


class Earlier:
    """The build before, that reads and writes an entry with all it has in it. Its sessions have no name, and are hours later."""
    hours = itertools.count(1)

    def __init__(self, a, named=False):
        self.a, self.named = a, named

    def __enter__(self):
        self.real, there = (m._tune_get, m._update_tune), dict(m.__dict__)
        exec(BEFORE, there)  # noqa: S102  (what's written above)
        get, put = there["_tune_get"], there["_update_tune"]

        def update(a, goal, fn, fps=None, ctx=None, **_k):
            clock, at = time.time, time.time() + 3600 * next(self.hours)
            time.time = lambda: at
            try:
                return put(a, goal, fn, fps, ctx)
            finally:
                time.time = clock
        m._tune_get, m._update_tune = lambda *x, kept=None, **k: get(*x, **k), update
        self.had = len(B.rows(self.a))
        return self

    def __exit__(self, *_):
        m._tune_get, m._update_tune = self.real
        if not self.named:
            d = json.loads(m.SESSIONS.read_text())
            for r in d[str(self.a)][self.had:]:
                r.pop("id", None)
            m.SESSIONS.write_text(json.dumps(d))


def build(a, n):
    f = m.STEAM / f"steamapps/appmanifest_{a}.acf"
    f.write_text(re.sub(r'"buildid" "[0-9]+"', f'"buildid" "{n}"', f.read_text()))


def known(a, v) -> dict:
    """What's known of the entry by the notes that version finds"""
    e = noted.apart(entries(a)[HERE])[0]
    return {k: x for k, x in origin.known({**e, "origin": v.of(a).get("origin")}, who(a, HERE)).items() if x not in ([], {})}


def says(a) -> dict:
    return {k: v for k, v in noted.apart(entries(a)[HERE])[0].items() if k != "at"}


def judged(o) -> list:
    """What the version that notes said of each decision: signed or not, and why"""
    return [x[2:] for x in o.asked if x[2] is not None]


def back_to_13(a):
    """13 W (A) → 15, that's what it was before (B) → and 13 again, by other sessions"""
    go(a, "optimize", SHORT, SHORT)
    eq(entries(a)[HERE]["watts"], 15, "B")
    retune(a, lambda g: g[HERE].pop("floor"))  # (or it wouldn't go under it again)
    go(a, "optimize", SPARE, SPARE)
    eq(entries(a)[HERE]["watts"], 13, "A again")


# ---------------------------------------------------------------- the one before, with the notes in the entry

@test
def a_value_that_came_back_is_taken_for_the_first_ones():
    """THE LIMIT. A → B → A by the earlier build: its sessions decided the last A, and it's said to be known, of the first one's session. What's decided from it is signed too. In the version that notes, with nobody in between, it's of who decided it.
    With the notes apart nothing's known of it, nor of what comes from it."""
    for v, reused in ((Notes, True), (Apart, False)):
        for named in (False, True):
            a = game()
            with v():
                go(a, SPARE, SPARE)
            eq([known(a, v)["watts"], known(a, v)["lowered"]], [True, [True]])
            first = v.of(a)["origin"]["watts"]
            eq(first["sid"], B.rows(a)[1]["id"]["sid"])
            with Earlier(a, named):
                back_to_13(a)
            eq([known(a, v)["watts"], known(a, v)["lowered"]], [reused, [reused]], (v.__name__, named))
            eq(v.of(a).get("origin", {}).get("watts"), first if reused else None)
            with v() as o:  # what it was lowered from, by the earlier build's sessions, is put back
                go(a, "optimize", SHORT, SHORT)
            eq([entries(a)[HERE]["watts"], known(a, v)["watts"], judged(o)], [15, reused, [(True, None) if reused else (False, "taken")]], (v.__name__, named))
    a = game()
    with Notes():
        go(a, SPARE, SPARE)
        back_to_13(a)
    eq([known(a, Notes)["watts"], Notes.of(a)["origin"]["watts"]["sid"]], [True, B.rows(a)[-1]["id"]["sid"]], "with nobody in between, of the last")


@test
def an_offer_taken_back_by_the_one_before():
    """It puts back what there was with whose it was, and that's right; but over whose everything is now, so what isn't of the offer is no longer known (never more than there was). With the notes apart, none of it is known. Either way it's learned the same"""
    out = []
    for v, left in ((Notes, {"watts": True, "gfx": {S: True}, "checked": False}), (Apart, {"watts": False, "gfx": {S: False}, "checked": False})):
        a, B.CLOCK = game(), itertools.count(1)
        with v():
            go(a, FAR, FAR, "optimize", HELD, HELD, "optimize", SPARE, SPARE, "optimize", SPARE, SPARE)
        eq([entries(a)[HERE]["watts"], known(a, v)["checked"], known(a, v)["watts"], "unspent" in entries(a)[HERE]], [11, True, True, True])
        before = known(a, v)
        with Earlier(a):
            go(a, SHORT)
        now = known(a, v)
        assert all(before.get(k) is True for k, x in now.items() if x is True) and all(before["gfx"].get(k) for k, x in now["gfx"].items() if x) and sum(now["lowered"]) <= sum(before["lowered"]), "nothing's known that wasn't"
        eq([entries(a)[HERE]["watts"], "unspent" in entries(a)[HERE], {k: known(a, v)[k] for k in left}], [13, False, left], v.__name__)
        out.append(says(a))
    eq(out[0], out[1])


@test
def an_offer_made_by_the_one_before():
    """The version that notes takes back what the earlier one offered over something known: what there was before it was kept without whose it was, so it's nobody's"""
    for v in (Notes, Apart):
        a = game()
        with v():
            go(a, SPARE, SPARE)
        with Earlier(a):
            go(a, "optimize", SPARE, SPARE)
        eq([entries(a)[HERE]["watts"], known(a, v)["watts"]], [11, False])
        with v():
            go(a, SHORT)
        eq([entries(a)[HERE]["watts"], "True" in str(known(a, v))], [13, False], v.__name__)


@test
def a_vote_isnt_counted_as_anothers():
    """A vote that's gone, and another just like it by the earlier build (its offer taken back, or the game updated and put back): the note left there is of the first one's session, and says it's of that vote. It's the history that tells, for the
    sessions in between are there and nobody noted them: what's decided with it isn't signed. Cut as it's cut, the oldest first, it isn't either: the one that's noted goes before them. With theirs never written, and the first one's there, it would be. With the notes apart, never"""
    def withdrawn(a):
        go(a, SPARE, SHORT, SPARE)

    def updated_and_back(a):
        build(a, 2)
        go(a, SPARE)
        build(a, 1)
        go(a, SPARE)
    for name, meanwhile in (("withdrawn", withdrawn), ("build 1, 2, 1", updated_and_back)):
        for v in (Notes, Apart):
            for history in ("whole", "cut", "without theirs"):
                a = game()
                with v():
                    go(a, SPARE)
                sid = B.rows(a)[0]["id"]["sid"]
                with Earlier(a):
                    meanwhile(a)
                e = noted.apart(entries(a)[HERE])[0]
                eq([len(e["votes"]), e.get("watts"), e["build"]], [1, None, "1"], name)
                stale = [n["sid"] for n in v.of(a).get("support", {}).get("votes", []) if support._stands(n, who(a, HERE), "vote", e["votes"][0])]
                eq(stale, [sid] if v is Notes else [], (name, "the first one's, over a vote that isn't its own"))
                if history != "whole":
                    d = json.loads(m.SESSIONS.read_text())
                    d[str(a)] = d[str(a)][1:] if history == "cut" else d[str(a)][:1]
                    m.SESSIONS.write_text(json.dumps(d))
                with v() as o:
                    go(a, SPARE)
                believed = v is Notes and history == "without theirs"
                eq([entries(a)[HERE]["watts"], known(a, v)["watts"], judged(o)[-1][0]], [13, believed, believed], (name, v.__name__, history))


@test
def another_build_of_the_game():
    """The votes and the check start over, and the earlier build says so in the entry: the ones that were noted aren't of the votes there are, for each says its build. The values stay, as with nobody in between: being known is that they were learned
    here, and not that they hold in this build of the game"""
    for v in (Notes, Apart):
        a = game()
        with v():
            go(a, SPARE)
        with Earlier(a):
            build(a, 2)
            go(a, SPARE)
        with v() as o:
            go(a, SPARE)
        eq([entries(a)[HERE]["build"], entries(a)[HERE]["watts"], known(a, v)["watts"], judged(o)[-1]], ["2", 13, False, (False, "invalid" if v is Notes else "missing")], v.__name__)
    seen = []
    for between in (True, False):
        a = game()
        with Notes():
            go(a, SPARE, SPARE)
        build(a, 2)
        with (Earlier(a) if between else Notes()):
            go(a, "optimize", STEADY)
        seen.append([entries(a)[HERE]["build"], known(a, Notes)])
    eq(seen, [["2", {"watts": True, "spent": True, "lowered": [True]}]] * 2, "learned in build 1, and known in 2: with the earlier one in between or not")


@test
def a_step_being_checked():
    """The earlier build ends the check, or starts another: the notes of the first one's looks and votes stay next to it. They're of another check, so nothing's signed with them"""
    for name, ends in (("ended", lambda a: go(a, SHORT)), ("another one", lambda a: (build(a, 2), go(a, SHORT, SHORT, "optimize", SHORT)))):
        for v in (Notes, Apart):
            a = game()
            with v():
                go(a, SHORT, SHORT, "optimize", SHORT)
            assert v.of(a)["support"]["step"] and v.of(a)["support"]["after"] and known(a, v)["gfx"][S]
            with Earlier(a):
                ends(a)
            eq("check" in entries(a)[HERE], name == "another one")
            eq("True" in str(known(a, v)), False, (name, v.__name__))
            with v() as o:
                go(a, SHORT)
            eq([x[0] for x in judged(o)], [False] if name == "another one" else [], (name, v.__name__))
            eq("True" in str(known(a, v)), False, (name, v.__name__))


@test
def the_one_before_shows_them():
    """THE LIMIT. What the earlier build reads is what its panel is given, and it has the notes in it: names of sessions and seals. With the notes apart it finds none, and says the same. Today's reading has none either way"""
    for v in (Notes, Apart):
        a = game()
        with v():
            go(a, FAR, FAR, "optimize", HELD, HELD, "optimize", SPARE, SPARE, "optimize", SPARE, SPARE)
        with Earlier(a):
            given = m._tune_get(a, GOAL)
        sids = {r["id"]["sid"] for r in B.rows(a)}
        shown = {s for s in sids if s in json.dumps(given)}
        eq([bool(shown), "of" in json.dumps(given.get("origin") or {})], [v is Notes] * 2, v.__name__)
        eq([noted.apart(given)[0], any(s in json.dumps(m._tune_get(a, GOAL)) for s in sids)], [m._tune_get(a, GOAL), False])


# ---------------------------------------------------------------- the released one

@test
def the_released_one_neither_reads_nor_touches_them():
    """With the file whole. v0.1.6 knows an entry by its FPS stop alone, and one of these also says where: it doesn't find it, so it shows none, and as it learns it writes the whole file with it as it was. Back again, it's all known as before, and what it learned meanwhile isn't"""
    for v in (Notes, Apart):
        a = game()
        with v():
            go(a, SPARE, SPARE, "optimize", SPARE, SPARE)
        was, before, there = entries(a)[HERE], known(a, v), dict(m.__dict__)
        exec(RELEASED, there)  # noqa: S102
        eq([there["_tune_get"](a, g) for g in m.optimal.GOALS], [{"inherited": True}] * len(m.optimal.GOALS))
        there["_update_tune"](a, GOAL, lambda g: g.update(watts=9, gfx={S: "1"}, votes=[{"kind": "ok"}], build="2"))
        eq([entries(a)[HERE], known(a, v), before["watts"]], [was, before, True], "as it was")
        eq(entries(a)[f"{GOAL}@60"]["watts"], 9, "its own, apart")
        eq(m._tune_get(a, GOAL)["watts"], 11, "and what's learned here goes first")
        b = game()
        there["_update_tune"](b, GOAL, lambda g: g.update(watts=9))
        eq([[m._tune_get(b, GOAL, f).get(k) for k in ("inherited", "watts")] for f in (60, 40)], [["before", 9], ["fps", 8]], "with nothing else, it's an estimate, at that target or a lower one")
        with v():
            go(a, SHORT)
        eq([entries(a)[HERE]["watts"], known(a, v)["watts"], entries(a)[f"{GOAL}@60"]["watts"]], [13, True, 9], "it goes on from there")


@test
def the_released_ones_sessions_in_the_history():
    """Its rows have no name nor say how it was played. In between, they're no vote of this entry: the next decision here is signed by its own. Enough of them push the noted one out of the history, and then it isn't: what was known stays"""
    for many in (1, 29, 30):
        a = game()
        with Notes():
            go(a, SPARE)
        d = json.loads(m.SESSIONS.read_text())
        row = {k: d[str(a)][0].get(k) for k in ("preset", "min", "fps", "low", "gpu", "w", "bat", "tool", "opt", "target", "limit", "build")}
        d[str(a)] = [*d[str(a)], *({**row, "at": f"2026-01-01 {n // 60:02d}:{n % 60:02d}"} for n in range(many))][-30:]
        m.SESSIONS.write_text(json.dumps(d))
        with Notes() as o:
            go(a, SPARE)
        signed = many < 29
        eq([entries(a)[HERE]["watts"], known(a, Notes)["watts"], judged(o)[-1]], [13, signed, (True, None) if signed else (False, "out_of_history")], many)


@test
def the_released_one_and_a_damaged_file():
    """THE LIMIT, with notes or without. It takes a file it can't read for an empty one, and as it learns it writes its own entry over it: all that was learned goes, and no copy is left. Today's keeps the damaged one first"""
    a = game()
    with Notes():
        go(a, SPARE, SPARE)
    whole, there = m.TUNE_FILE.read_text(), dict(m.__dict__)
    exec(RELEASED, there)  # noqa: S102
    for writes, copies, at in ((there["_update_tune"], 0, f"{GOAL}@60"), (m._update_tune, 1, HERE)):
        for f in m.TUNE_FILE.parent.glob("tune*.json.*"):
            f.unlink()
        had = set(m.TUNE_FILE.parent.iterdir())
        m.TUNE_FILE.write_text(whole[:-3])
        writes(a, GOAL, lambda g: g.update(watts=9))
        left = [f for f in set(m.TUNE_FILE.parent.iterdir()) - had if f.read_text() == whole[:-3]]
        eq([{k: v["watts"] for k, v in entries(a).items()}, len(left)], [{at: 9}, copies], "only what it has just written")
    m.TUNE_FILE.write_text("{}")


# ---------------------------------------------------------------- the protection, by itself

@test
def apart_and_with_nobody_in_between_nothing_is_lost():
    """Whole lives: it's learned the same, as much is known at each step as with the notes in the entry, and the file of what's learned has none"""
    out = []
    for v in (Notes, Apart):
        a, B.CLOCK, steps = game(), itertools.count(1), []
        for x in TT.N.SEQ:
            with v():
                TT.go_on(a, (x,))
            steps.append([TT.W.plain({"x": says(a)}, a) if HERE in entries(a) else None, known(a, v) if HERE in entries(a) else None, sorted(v.of(a))])
            assert v is Notes or '"sid"' not in json.dumps(entries(a))
        out.append(steps)
    eq(out[0], out[1])
    assert {x for *_, n in out[0] for x in n} == {"origin", "support", "check", "unspent"}


@test
def apart_and_cut_short():
    """The two files aren't written at once. The notes can't be written: nothing is. The entry can't: it's as it was, and finds the notes it had. The notes are lost: nothing's known, and it's learned the same"""
    for what in (Apart.FILE, m.TUNE_FILE):
        a = game()
        with Apart():
            go(a, SPARE, SPARE, "optimize")
        had, before, writers, tried = entries(a)[HERE], known(a, Apart), (m._write_own, m._write_atomic), []

        def no(real):
            def write(p, text):
                if p == what:  # noqa: B023
                    tried.append(1)  # noqa: B023
                    raise OSError("made up: no room")
                return real(p, text)
            return write
        with Apart():
            m._write_own, m._write_atomic = map(no, writers)
            try:
                go(a, SPARE)
            finally:
                m._write_own, m._write_atomic = writers
        eq([bool(tried), entries(a)[HERE], known(a, Apart), before["watts"]], [True, had, before, True], what.name)
        with Apart():
            go(a, SPARE, SPARE)
        eq([entries(a)[HERE]["watts"], known(a, Apart)["watts"]], [11, True], "and it goes on")
    Apart.FILE.unlink()
    eq("True" in str(known(a, Apart)), False)
    with Apart():
        go(a, SHORT)
    eq([entries(a)[HERE]["watts"], "True" in str(known(a, Apart))], [13, False])


@test
def what_it_goes_by_is_when_it_was_written_too():
    """A → B → A, each of them in place and played, leaves the entry saying just what it said, but for when: that's what tells them apart. Without it, the first one's notes would be found again"""
    a = game()
    with Apart():
        go(a, SPARE, SPARE, "optimize", STEADY)
    e = saved(entries(a)[HERE])
    with Earlier(a):
        back_to_13(a)
        go(a, "optimize", STEADY)
    now = entries(a)[HERE]
    eq([{k: v for k, v in now.items() if k != "at"} == {k: v for k, v in e.items() if k != "at"}, now["at"] > e["at"], Apart.of(a)], [True, True, {}])


@test
def the_very_same_entry_put_back_cant_be_told_from_one_nobody_touched():
    """THE LIMIT of going by what the entry says, all of it, when it was written included. An earlier build goes on with it, and then the whole entry is put back just as it was (a copy of the file, say), with nobody that notes writing in between: it
    has the same print as one nobody touched, so it has its notes, and what's decided next is signed the same. Nor does its having been read in between. With the one that notes having written, they're no longer kept, and nothing's known"""
    seen = {}
    for way in ("untouched", "put back", "put back, and read in between", "put back, and noted in between"):
        a = game()
        with Apart():
            go(a, SPARE, SPARE)
        e, file, n = saved(entries(a)[HERE]), m.TUNE_FILE.read_bytes(), saved(Apart.of(a))
        assert n["origin"]["watts"]
        if way != "untouched":
            with Earlier(a):
                go(a, "optimize", SHORT, SHORT)
            eq([entries(a)[HERE]["watts"], Apart.of(a)], [15, {}], "as it's left by the other, it has none")
            if "read" in way:
                with Apart():
                    assert m._tune_get(a, GOAL)["watts"] == 15 and not Apart.of(a)
            if "noted" in way:
                with Apart():
                    go(a, "optimize", STEADY)
            m.TUNE_FILE.write_bytes(file)
        kept = Apart.of(a) == n
        eq([entries(a)[HERE], kept], [e, "noted" not in way], way)
        with Apart() as o:
            go(a, "optimize", SHORT, SHORT)
        seen[way] = [kept, entries(a)[HERE]["watts"], known(a, Apart)["watts"], judged(o)]
    eq([seen["put back"], seen["put back, and read in between"]], [seen["untouched"]] * 2, "nothing tells them apart")
    eq([seen["untouched"], seen["put back, and noted in between"]], [[True, 15, True, [(True, None)]], [False, 15, False, [(False, "taken")]]])


@test
def a_session_that_leaves_the_entry_as_it_was():
    """THE LIMIT, and with no need of putting anything back: with eight votes alike and one more, the earlier build has nothing to write. The last vote is its session's, and the eight notes, in the entry or apart, go on being the ones of before"""
    for v in (Notes, Apart):
        a = game()
        with v():
            go(a, *[STEADY] * 8)
        file, sids = m.TUNE_FILE.read_bytes(), [r["id"]["sid"] for r in B.rows(a)]
        with Earlier(a):
            go(a, STEADY)
        eq([m.TUNE_FILE.read_bytes() == file, len(B.rows(a)), [n["sid"] for n in v.of(a)["support"]["votes"]]], [True, 9, sids], v.__name__)


def main():
    bad = 0
    for f in TESTS:
        if sys.argv[1:] and f.__name__ not in sys.argv[1:]:
            continue
        try:
            f()
            print("ok   ", f.__name__, flush=True)
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb, at = e.__traceback__, []
            while tb:
                if tb.tb_frame.f_code.co_filename == __file__:
                    at.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:900], flush=True)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
