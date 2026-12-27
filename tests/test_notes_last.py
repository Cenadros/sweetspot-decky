"""Whether it helps that whose each thing is goes by the last session of the history too, and not only by a print of the entry (docs/design/b06/NOTES.md, "Going by the last session too"). An entry that's the same again, with others having come in
between, and one nobody touched: which of them each way of asking tells, and what it throws away for nothing. All on the bench, with made-up games in a folder of the run's own: nobody in the plugin notes anything.
Usage: python3 tests/test_notes_last.py"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_notes_back as NB  # noqa: E402
import test_session_ids as B  # noqa: E402
import test_tune_together as TT  # noqa: E402
import watch_bench as W  # noqa: E402
from origin_bench import NOW, entries, m, saved  # noqa: E402
from test_notes_back import Earlier  # noqa: E402
from test_origin_real import GOAL, HERE, SHORT, SPARE, STEADY, eq, game, go, optimize, play, retune  # noqa: E402

from advisor import evidence  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def print_(x) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()


def name(row: dict) -> str:
    """A session's own name; one with none, by all it says"""
    return (row.get("id") or {}).get("sid") or print_(row)


def rows(a) -> list | None:
    """The game's sessions. None: the history can't be read, and nobody knows"""
    try:
        return json.loads(m.SESSIONS.read_text()).get(str(a)) or []
    except FileNotFoundError:
        return []
    except ValueError:
        return None


def where(row: dict) -> str | None:
    """The entry a session is of. None: it doesn't say"""
    ctx = evidence.context(row)
    return m._tune_key(row["goal"], row["target"], ctx) if ctx and row.get("goal") and row.get("target") else None


class Last(NB.Notes):
    """The notes in a file of their own, by the print of the entry (test_notes_back's Apart) and, each WAY but the first, by the session that was the last of the history as well. All the ways at once, each with its own notes: what's decided doesn't
    go by them, so they're all of the very same life."""
    FILE = m.TUNE_FILE.with_name("made_up_last.json")
    # name: (goes by the last session, it's moved on as each session is closed, which of the ones after it are let through)
    WAYS = {
        "print": (False, False, None),
        "last": (True, False, lambda at, way: False),                           # any session after it is another's
        "each close": (True, True, lambda at, way: False),                      # the ones closed here aren't
        "of this entry": (True, True, lambda at, way: at not in (None, way)),   # nor one that says it's of another entry
        "that can teach": (True, True, lambda at, way: at != way),              # nor one that doesn't say, for no version learns from it
    }
    cut = False  # (the close ends between the history and the notes)

    @classmethod
    def all(cls) -> dict:
        return json.loads(cls.FILE.read_text()) if cls.FILE.exists() else {}

    @classmethod
    def good(cls, kept: dict, a, way: str, how: str, closing: str | None = None) -> bool:
        by, _, through = cls.WAYS[how]
        if not by:
            return True
        now = rows(a)
        at = -1 if kept["last"] is None else next((n for n, r in enumerate(now or []) if name(r) == kept["last"]), None)  # (there twice: the first)
        return now is not None and at is not None and all(name(r) == closing or through(where(r), way) for r in now[at + 1:])

    @classmethod
    def of(cls, a, how: str = "print", way: str = HERE, closing: str | None = None) -> dict:
        e = entries(a).get(way)
        kept = cls.all().get(f"{a} {way}", {}).get(how, {}).get(print_(e)) if e else None
        return kept["notes"] if kept and cls.good(kept, a, way, how, closing) else {}

    def __enter__(self):
        super().__enter__()
        self.first, self.filing, self.closing = self.plain_, m._file_session, None

        def plain(a, goal, fn, fps, ctx, note, **k):
            g = m.optimal.GOAL_OF_PRESET.get(goal, goal)
            way = m._tune_key(g, int(fps or m._game_fps(a, g)), ctx or m._tune_ctx(a, g))

            def aside(notes, says, was, now, out):
                assert not notes, "the entry has none in it"
                d, there = self.all(), rows(a)
                last = name(there[-1]) if there else None if there == [] else "nobody knows"
                mine = self.closing if NOW.get()[0] in ("learn", "again") else None  # the one that's being closed, by its own name, and only if it's been filed
                d[f"{a} {way}"] = {how: {**{p: x for p, x in d.get(f"{a} {way}", {}).get(how, {}).items() if p == print_(says)},
                                         print_(now): {"notes": note(self.of(a, how, way, mine), says, was, now, out), "last": last}} for how in self.WAYS}
                m._write_own(self.FILE, json.dumps(d))
                return {}
            return self.first(a, goal, fn, fps, ctx, note=aside, **k)

        def file(a, rec):
            d = self.all()
            mine = [kept for at, ways in d.items() if at.split(" ", 1)[0] == str(a) for how, prints in ways.items() if self.WAYS[how][1] for kept in prints.values() if self.good(kept, a, at.split(" ", 1)[1], how)]
            self.closing = None
            self.filing(a, rec)
            self.closing = name(rec)
            if mine and not self.cut:
                for kept in mine:
                    kept["last"] = self.closing
                m._write_own(self.FILE, json.dumps(d))
        self.plain_, m._file_session = plain, file
        return self

    def __exit__(self, *x):
        self.plain_, m._file_session = self.first, self.filing
        super().__exit__(*x)


def history(a, fn):
    d = json.loads(m.SESSIONS.read_text())
    d[str(a)] = fn(d[str(a)])
    m.SESSIONS.write_text(json.dumps(d))


def elsewhere(a, n=1):
    """On its charger: another entry of the same game"""
    with W.at(plugged=True):
        go(a, *[STEADY] * n)


def silent(a):
    """Played here, and it says nothing: the GPU couldn't be read"""
    play(a, 1.0, None, watts=10.0)


def released(a, n=1):
    """Sessions of v0.1.6: no name, and nothing of how it was played"""
    history(a, lambda r: [*r, *({**{k: r[0].get(k) for k in ("preset", "min", "fps", "low", "gpu", "w", "bat", "tool", "opt", "target", "limit", "build")}, "at": f"2026-02-01 10:{x:02d}"} for x in range(n))][-30:])


def by_the_one_before(a, fn, named=False):
    with Earlier(a, named):
        fn(a)


def ours(a, fn, cut=False):
    with Last() as o:
        o.cut = cut
        fn(a)


def went_on(a, named=False):
    by_the_one_before(a, lambda a: go(a, "optimize", SHORT, SHORT), named)


def put_back(a, fn, *files):
    """What's done, and those files as they were"""
    had = {f: f.read_bytes() for f in files}
    fn(a)
    for f, x in had.items():
        f.write_bytes(x)


def damaged(a):
    m.SESSIONS.write_text(m.SESSIONS.read_text()[:-3])


TWO, EIGHT = (SPARE, SPARE), (STEADY,) * 8
WAYS = tuple(Last.WAYS)


def found(first: tuple, fn) -> tuple:
    """Taught by the version that notes, what happens then, and which ways still have its notes. The entry's the same in all of them: by itself it says nothing"""
    a = game()
    with Last():
        go(a, *first)
    e = entries(a)[HERE]
    assert all(Last.of(a, w) for w in WAYS)
    try:
        fn(a)
        eq(entries(a)[HERE], e, "the very same entry")
        return a, "".join("k" if Last.of(a, w) else "-" for w in WAYS)
    finally:
        if rows(a) is None:
            m.SESSIONS.write_text("{}")


# What each way does, in the order of WAYS. k: it has the notes; -: it doesn't. Others came in between, and learned from their sessions here (or we did, and it's the entry of before): whoever keeps them is wrong
STALE = {
    "a ninth vote like the eight": (EIGHT, lambda a: by_the_one_before(a, lambda a: go(a, STEADY)), "k----"),
    "a ninth vote, by a session with a name": (EIGHT, lambda a: by_the_one_before(a, lambda a: go(a, STEADY), True), "k----"),
    "a ninth vote, and we go on elsewhere": (EIGHT, lambda a: (by_the_one_before(a, lambda a: go(a, STEADY)), ours(a, lambda a: elsewhere(a, 3))), "k----"),
    "a ninth vote, and it's no longer in the history": (EIGHT, lambda a: (by_the_one_before(a, lambda a: go(a, STEADY)), ours(a, elsewhere), history(a, lambda r: r[-1:])), "k----"),
    "the entry put back": (TWO, lambda a: put_back(a, went_on, m.TUNE_FILE), "k----"),
    "the entry put back, by sessions with a name": (TWO, lambda a: put_back(a, lambda a: went_on(a, True), m.TUNE_FILE), "k----"),
    "the entry put back, the history cut the oldest first": (TWO, lambda a: (put_back(a, went_on, m.TUNE_FILE), history(a, lambda r: r[2:])), "k----"),
    "the entry put back, the history can't be read": (TWO, lambda a: (put_back(a, went_on, m.TUNE_FILE), damaged(a)), "k----"),
    "the entry put back, the history was set aside, and we go on elsewhere": (TWO, lambda a: (put_back(a, went_on, m.TUNE_FILE), damaged(a), ours(a, elsewhere)), "k----"),
    "the entry put back, and the last one's twice in the history": (TWO, lambda a: (put_back(a, went_on, m.TUNE_FILE), history(a, lambda r: [*r, r[1]])), "k----"),
    "we went on, and the entry's put back with the notes' file": (TWO, lambda a: put_back(a, lambda a: ours(a, lambda a: go(a, "optimize", SHORT, SHORT)), m.TUNE_FILE, Last.FILE), "k----"),
    # nothing's left that tells them
    "the entry put back, and the history too": (TWO, lambda a: put_back(a, went_on, m.TUNE_FILE, m.SESSIONS), "kkkkk"),
    "the entry put back, their sessions lost": (TWO, lambda a: (put_back(a, went_on, m.TUNE_FILE), history(a, lambda r: r[:2])), "kkkkk"),
    "the entry put back, and theirs say not where": (TWO, lambda a: (put_back(a, went_on, m.TUNE_FILE), history(a, lambda r: [*r[:2], *({k: v for k, v in x.items() if k not in ("ctx0", "ctx1")} for x in r[2:])])), "k---k"),
}
# Nobody else learned anything here: whoever doesn't have them has thrown them away for nothing
CLEAN = {
    "untouched": (TWO, lambda a: None, "kkkkk"),
    "another game's played": (TWO, lambda a: (ours(game(), lambda b: go(b, STEADY)), by_the_one_before(game(), lambda b: go(b, STEADY))), "kkkkk"),
    "the one before accepts the offer, and it's put back": (TWO, lambda a: put_back(a, lambda a: by_the_one_before(a, optimize), m.TUNE_FILE), "kkkkk"),
    "we play elsewhere": (TWO, lambda a: ours(a, elsewhere), "k-kkk"),
    "we play here, and it says nothing": (TWO, lambda a: ours(a, silent), "k-kkk"),
    "we play elsewhere, till the last one is out of the history": (TWO, lambda a: ours(a, lambda a: elsewhere(a, 31)), "k-kkk"),
    "the one before plays elsewhere": (TWO, lambda a: by_the_one_before(a, elsewhere), "k--kk"),
    "the one before plays here, and it says nothing": (TWO, lambda a: by_the_one_before(a, silent), "k----"),
    "v0.1.6 plays": (TWO, released, "k---k"),
    "v0.1.6 plays thirty": (TWO, lambda a: released(a, 30), "k----"),
    "the history cut, and the last one's there": (TWO, lambda a: history(a, lambda r: r[-1:]), "kkkkk"),
    "the history without the last one": (TWO, lambda a: history(a, lambda r: r[:-1]), "k----"),
    "the history lost": (TWO, lambda a: history(a, lambda r: []), "k----"),
    "the history can't be read": (TWO, damaged, "k----"),
    "the history was set aside, and we go on elsewhere": (TWO, lambda a: (damaged(a), ours(a, elsewhere)), "k----"),
    "our close was cut between the two files": (TWO, lambda a: ours(a, elsewhere, cut=True), "k--kk"),
    "our close was cut, playing here": (TWO, lambda a: ours(a, silent, cut=True), "k----"),
}


@test
def the_same_entry_with_others_having_been_there():
    """What it's for. Going by the last session tells the ninth vote and the entry that's put back, unless what says it is gone as well"""
    eq({k: found(first, fn)[1] for k, (first, fn, _) in STALE.items()}, {k: x[2] for k, x in STALE.items()})


@test
def the_same_entry_with_nobody_having_touched_it():
    """What it costs"""
    eq({k: found(first, fn)[1] for k, (first, fn, _) in CLEAN.items()}, {k: x[2] for k, x in CLEAN.items()})


@test
def how_many_of_each():
    """The counts that NOTES.md gives: of the ones where others learned, how many it lets through; of the rest, how many it throws away"""
    eq([len(STALE), len(CLEAN)], [14, 17])
    eq({w: (sum(x[2][n] == "k" for x in STALE.values()), sum(x[2][n] == "-" for x in CLEAN.values())) for n, w in enumerate(WAYS)},
       {"print": (14, 0), "last": (2, 13), "each close": (2, 10), "of this entry": (2, 8), "that can teach": (3, 7)})


@test
def what_is_decided_next():
    """With the entry put back, what's decided from it is signed by whoever still has its notes, and by nobody else. It's decided the same, and from there on each knows what it has seen"""
    for files, signed in (((m.TUNE_FILE,), {"print"}), ((m.TUNE_FILE, m.SESSIONS), set(WAYS))):
        a = game()
        with Last():
            go(a, *TWO)
        put_back(a, went_on, *files)
        with Last() as o:
            go(a, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["watts"], dict(zip(WAYS, [x[2] for x in o.asked[-len(WAYS):]]))], [15, {w: w in signed for w in WAYS}])
        with Last() as o:
            go(a, "optimize", STEADY, STEADY, STEADY)
        eq([entries(a)[HERE].get("settled"), [x[2] for x in o.asked[-len(WAYS):]]], [True, [True] * len(WAYS)], "by votes of its own")


@test
def a_session_of_ours_that_couldnt_be_filed():
    """The last one of the history isn't the one that's being closed: it's of the one before, that cast the ninth vote. With ours learned from all the same, the notes of the eight aren't taken up again"""
    a = game()
    with Last():
        go(a, *EIGHT)
    old = {r["id"]["sid"] for r in rows(a)}
    by_the_one_before(a, lambda a: go(a, STEADY))
    real, tried, n = {w: getattr(m, w) for w in ("_write_atomic", "_write_own")}, [], len(rows(a))  # (whichever the history is written with)

    def full(write):
        def f(p, *x, **k):
            if p == m.SESSIONS:
                tried.append(1)
                raise OSError("made up: no room")
            return write(p, *x, **k)
        return f
    with Last() as o:
        for w, f in real.items():
            setattr(m, w, full(f))
        try:
            go(a, STEADY)
        finally:
            for w, f in real.items():
                setattr(m, w, f)
        eq([bool(tried), len(rows(a)), bool(o.asked)], [True, n, True], "learned from, and not in the history")
    eq({w: bool(old & {s for s in old if s in json.dumps(Last.of(a, w))}) for w in WAYS}, {w: w == "print" for w in WAYS})


@test
def a_value_that_came_back_in_the_same_second():
    """A → B → A with the very same time, that the print can't tell: the sessions in between do"""
    a = game()
    with Last():
        go(a, *TWO, "optimize", STEADY)
    e = saved(entries(a)[HERE])
    with Earlier(a):
        NB.back_to_13(a)
        go(a, "optimize", STEADY)
    eq([bool(Last.of(a, w)) for w in WAYS], [False] * len(WAYS), "by its date, all of them")
    retune(a, lambda g: g[HERE].update(at=e["at"]))
    eq([bool(Last.of(a, w)) for w in WAYS], [True, False, False, False, False])


@test
def whole_lives_with_nobody_else():
    """Each step of a life, and after each one something else is played: elsewhere, or here with nothing to say. How many times there are fewer notes than by the print alone, that here is never wrong. With its mark moved on at each close, never"""
    lost, steps = dict.fromkeys(WAYS, 0), 0
    for then in (elsewhere, silent):
        a = game()
        for x in TT.N.SEQ:
            with Last():
                TT.go_on(a, (x,))
                if then:
                    then(a)
            if HERE in entries(a):
                steps += 1
                for w in WAYS:
                    lost[w] += Last.of(a, w) != Last.of(a, "print")
    eq([steps, lost], [38, {**dict.fromkeys(WAYS, 0), "last": 37}])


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
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:3000], flush=True)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
