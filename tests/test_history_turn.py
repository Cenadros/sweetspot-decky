"""The history (sessions.json) and what it proves (evidence.json) are one file each for every game, read, changed and written whole. Two processes of the plugin that close a session at once, or one that does as the other hands a shortcut's data to another
game, take turns: no session is lost, nor left as another game's. Real processes over made-up games, stopped between what's read and what's written.  Usage: python3 tests/test_history_turn.py"""
import ast
import asyncio
import contextlib
import json
import os
import sys
import threading
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_tune_hands as H  # noqa: E402  (first: it takes the plugin as it's then)
from test_two_backends import ALIVE, FS, Backend, Gate, says_if_it_waits  # noqa: E402
from origin_bench import m  # noqa: E402
from test_origin_real import SPARE, STEADY, eq, game, go  # noqa: E402
from test_outward import Out  # noqa: E402

TESTS, B = [], H.B
FILES = (m.SESSIONS, m.EVIDENCE)


def test(f):
    TESTS.append(f)
    return f


def one_row() -> dict:
    """A session as a close leaves it, to make others of"""
    a = game()
    go(a, SPARE)
    return B.rows(a)[-1]


ROW = one_row()


def row(sid: str) -> dict:
    n = zlib.crc32(sid.encode())  # (what it proves is told by its time and what was read: each has its own, whichever process makes it)
    return {**ROW, "at": f"20{n % 60 + 30}-{n // 60 % 12 + 1:02d}-{n // 720 % 28 + 1:02d} {n // 20160 % 24:02d}:{n // 483840 % 60:02d}", "id": {**ROW["id"], "sid": sid}}


def sids(a) -> list:
    return [r["id"]["sid"] for r in B.rows(a)]


def proved(a) -> list:
    d = json.loads(m.EVIDENCE.read_text()) if m.EVIDENCE.exists() else {}
    return sorted(x["id"]["sid"] for way in (d.get(str(a)) or {}).values() for x in way["samples"])


def both(a) -> list:
    """The sessions the history has, and the ones that prove something: the same, unless some were pushed out"""
    return [sids(a), proved(a)]


def left_behind() -> list:
    return sorted(x.name for x in m.SESSIONS.parent.iterdir() if x.name.endswith(".tmp") or ".damaged-" in x.name)


def stops_reading(path, there: Gate, on: Gate):
    """As it has read that file to write it again, it says so and waits"""
    real, been = m._to_change, []

    def f(p, *x):
        out = real(p, *x)
        if p == path and not been:
            been.append(1)
            there.open(), on.wait()
        return out
    m._to_change = f


class Filing:
    """Another process that has read `path` with a session to file, and hasn't written it"""

    def __init__(self, does, path=m.SESSIONS, before=lambda: None):
        self.at, self.on = Gate(), Gate()

        def work(says):
            before(), stops_reading(path, self.at, self.on)
            does(says)
        self.it = Backend(work)
        self.at.wait()

    def ends(self) -> list:
        self.on.open()
        return self.it.end()

    def killed(self):
        self.it.kill(), self.it.end()


def files(a, *names):
    return lambda says=None: [m._file_session(a, row(x)) for x in names]


def waits_and_files(a, sid, there: Gate, before=lambda: None):
    return Backend(lambda says: (before(), says_if_it_waits(there), m._file_session(a, row(sid)), says("filed")))


def no_turn():
    """As it was before: each process by itself"""
    @contextlib.contextmanager
    def alone(*_x):
        with m._HISTORY_LOCK:
            yield
    m._history_turn = alone


# ---------------------------------------------------------------- two processes

@test
def two_at_once():
    """One has read a file and not written it as the other files a session, of another game or of the same: the second waits, reads what the first has written, and both are there, in the history and in what it proves"""
    for path in FILES:
        for same in (False, True):
            a = game()
            b = a if same else game()
            files(a, "a0")(), files(b, "b0")()
            had, there = (both(a), both(b)), Gate()
            one = Filing(files(a, "a1"), path)
            two = waits_and_files(b, "b1", there)
            there.wait()
            if path == m.SESSIONS:
                eq((both(a), both(b)), had, "the other one waits")
            eq([one.ends(), two.end()], [[], [["filed"]]])
            if same:
                eq(both(a), [["a0", "b0", "a1", "b1"], ["a0", "a1", "b0", "b1"]], path.name)
            else:
                eq([both(a), both(b)], [[["a0", "a1"]] * 2, [["b0", "b1"]] * 2], path.name)
    eq(left_behind(), [])


@test
def without_the_turn_one_is_lost():
    """NEGATIVE CONTROL. As it was: with each process by itself, the second one's session goes, in the history or in what it proves, whichever the first had read"""
    for path in FILES:
        for same in (False, True):
            a = game()
            b = a if same else game()
            files(a, "a0")(), files(b, "b0")()
            one = Filing(files(a, "a1"), path, no_turn)
            Backend(lambda says: (no_turn(), files(b, "b1")())).end()  # noqa: B023
            eq("b1" in both(b)[FILES.index(path)], True, "written")
            one.ends()
            eq(["b1" in both(b)[FILES.index(path)], "a1" in both(a)[FILES.index(path)]], [False, True], (path.name, same))


@test
def killed_as_it_has_the_turn():
    """The system lets go of its turn: the other one files its own over what there was. Killed with its temporary file written, that one's nobody's: it isn't read, nor taken for this one's"""
    for path in FILES:
        a, b, there = game(), game(), Gate()
        files(a, "a0")()
        one = Filing(files(a, "a1"), path)
        two = waits_and_files(b, "b1", there)
        there.wait()
        one.killed()
        eq([two.end(), both(b), sids(a), proved(a)], [[["filed"]], [["b1"]] * 2, ["a0"] if path == m.SESSIONS else ["a0", "a1"], ["a0"]], path.name)
    a, at, on = game(), Gate(), Gate()

    def stops_replacing(says):
        real = os.replace

        def f(x, y, **k):
            if Path(y) == m.SESSIONS:
                at.open(), on.wait()
            return real(x, y, **k)
        os.replace = f
        files(a, "a1")()
    one = Backend(stops_replacing)
    at.wait()
    one.kill(), one.end()
    left = left_behind()
    files(a, "a2")()
    eq([len(left), left_behind(), sids(a)], [1, left, ["a2"]])
    (m.SESSIONS.parent / left[0]).unlink()


@test
def thirty_at_most():
    """The last thirty of each game, whoever files them, and the two of now among them: only the oldest go, and another game's stay"""
    a, b, c, there = game(), game(), game(), Gate()
    files(a, *(f"a{n}" for n in range(29)))(), files(b, *(f"b{n}" for n in range(30)))(), files(c, "c0")()
    one = Filing(files(a, "one"))
    two = Backend(lambda says: (says_if_it_waits(there), files(a, "two")(), files(b, "b30")()))
    there.wait()
    one.ends(), two.end()
    eq([sids(a), sids(b), sids(c)], [[*(f"a{n}" for n in range(1, 29)), "one", "two"], [f"b{n}" for n in range(1, 31)], ["c0"]])
    assert {"one", "two"} <= set(proved(a)), proved(a)


@test
def many_at_once():
    """Four processes, three threads each and with no order: every session's there, once"""
    a, b = game(), game()

    def work(n):
        def f(says):
            ts = [threading.Thread(target=files(x, f"{n}.{i}")) for i, x in enumerate((a, b, a))]
            [x.start() for x in ts], [x.join(30) for x in ts]
        return f
    for x in [Backend(work(n)) for n in range(4)]:
        x.end()
    eq([sorted(sids(a)), sorted(sids(b))], [sorted(f"{n}.{i}" for n in range(4) for i in (0, 2)), sorted(f"{n}.1" for n in range(4))])
    eq(left_behind(), [])


# ---------------------------------------------------------------- with a shortcut's change of hands

def two_games():
    """A shortcut with a session of each of its two games, and the first one there"""
    t = H.Two()
    files(t.a, "first")()
    t.to("B")
    files(t.a, "second")()
    t.to("A")
    eq(both(t.a), [["first"]] * 2)
    return t


def each_its_own(t, first: list, second: list, msg=""):
    t.look()
    now = {t.now: both(t.a)}
    other = "A" if t.now == "B" else "B"
    t.to(other)
    now[other] = both(t.a)
    eq(now, {"A": [first, sorted(first)], "B": [second, sorted(second)]}, msg)


@test
def handed_over_as_a_session_is_filed():
    """One's filing the first game's as the other finds that the shortcut opens the second: it can't change hands till that's done, and the session goes with its game. Killed there, what there was goes"""
    for path in FILES:
        for ends in (True, False):
            t = two_games()
            one = Filing(lambda says: m._file_closed(t.a, row("late"), m._standing(t.a)), path)  # noqa: B023
            t.opens("B")
            t.look()
            eq(m._other_program(t.a), True, "not yet")
            one.ends() if ends else one.killed()
            if path == m.EVIDENCE and not ends:  # (it was in the history already: both files aren't one write)
                t.look()
                eq(sids(t.a), ["second"])
                t.to("A")
                eq(both(t.a), [["first", "late"], ["first"]])
            else:
                each_its_own(t, ["first", "late"] if ends else ["first"], ["second"], (path.name, ends))


@test
def filed_as_its_handed_over():
    """The other way round: the other process is putting the first game's data away, or bringing the second's back, as this one has its session to file. It waits, looks whose they are by then, and it isn't left as the second one's. Another game's is filed"""
    for step in ("put_away", "bring_back"):
        t, g = two_games(), game()
        whose, at, on, there = m._standing(t.a), Gate(), Gate(), Gate()

        def hands(says):
            real = getattr(m.custody, step)  # noqa: B023

            def f(*x):
                at.open(), on.wait()  # noqa: B023
                return real(*x)  # noqa: B023
            setattr(m.custody, step, f)  # noqa: B023
            t.look()  # noqa: B023
        t.opens("B")
        one = Backend(hands)
        at.wait()
        two = Backend(lambda says: (says_if_it_waits(there), says("kept", m._file_closed(t.a, row("late"), whose), m._file_closed(g, row("g"), m._standing(g)))))  # noqa: B023
        there.wait()
        on.open(), one.end()
        eq([two.end(), both(g)], [[["kept", False, True]], [["g"]] * 2], step)
        each_its_own(t, ["first"], ["second"], step)


@test
def without_the_turn_nor_the_look_it_crosses():
    """NEGATIVE CONTROL. Handed over between the read and the write with no turn, the first one's come back to the second's place; and with the turn and nobody looking whose they are, the late one's left as the second one's"""
    t = two_games()
    one = Filing(files(t.a, "late"), before=no_turn)
    t.to("B")
    eq(sids(t.a), ["second"])
    one.ends()
    eq(sids(t.a), ["first", "late"], "the first one's, under the second")
    t = two_games()
    t.to("B")
    eq(m._file_closed(t.a, row("late"), None), True)
    eq(sids(t.a), ["second", "late"])


# ---------------------------------------------------------------- the close, as the plugin does it

def closing(does, during):
    """does(), with the plugin's own loop looked at meanwhile, and during(p, a) once a close begins. → (the longest it was held up, what's logged)"""
    real, gaps = m.Plugin._on_exit, [0]

    async def closes(p, a, *x, **k):
        async def ticks():
            last = time.monotonic()
            while True:
                await asyncio.sleep(0.01)
                gaps.append(time.monotonic() - last)
                last = time.monotonic()
        tick = asyncio.create_task(ticks())
        try:
            during(p, a)
            return await real(p, a, *x, **k)
        finally:
            tick.cancel()
    m.Plugin._on_exit = closes
    try:
        with Out() as o:
            does()
        return max(gaps), o.lines
    finally:
        m.Plugin._on_exit = real


@test
def closed_as_the_other_has_the_turn():
    """The loop goes on, and once the other one lets go the session's in the history, next to its own, and it's learned from. Alone, it's filed as it was, with nobody waited for"""
    for busy in (False, True):
        a, g, seen, real = game(), game(), [], asyncio.to_thread
        go(a, STEADY)
        one = Filing(files(g, "g1")) if busy else None

        async def looks(f, *x, **k):
            if f.__name__ == "_file_waiting":  # (off the event loop)
                seen.append(len(B.rows(a)))  # noqa: B023
            return await real(f, *x, **k)
        asyncio.to_thread = looks
        timer = threading.Timer(0.8, one.on.open) if busy else None
        try:
            held, _ = closing(lambda: go(a, STEADY), lambda p, x: timer.start() if timer else None)  # noqa: B023
        finally:
            asyncio.to_thread = real
        if busy:
            one.it.end()
            eq(both(g), [["g1"]] * 2)
        eq([seen, len(B.rows(a)), len(proved(a)), [len(e["votes"]) for e in m._load_tune()[str(a)].values()]], [[1] if busy else [], 2, 2, [2]], busy)
        assert held < 0.5, held


@test
def one_that_never_lets_go():
    """It isn't waited for ever: it's said in the log, what there was is as it was, the close ends and the loop has gone on. The session waits in memory, and goes in, first, with the next close; that one waits its whole time too, though the other
    was given up on a moment ago. What another game's become of by then isn't given the first one's"""
    a, g, t, wait = game(), game(), two_games(), m.TUNE_WAIT
    p = B.plugin()
    go(a, STEADY, p=p)
    had = [f.read_bytes() for f in FILES]
    one = Filing(files(g, "g1"))
    m._TUNE_GAVE_UP[0], m.TUNE_WAIT = None, 1.5
    try:
        for n, x in enumerate((a, t.a, a)):
            start = time.monotonic()
            held, lines = closing(lambda: go(x, STEADY, p=p), lambda *x: None)  # noqa: B023
            took = time.monotonic() - start
            eq([[f.read_bytes() for f in FILES] == had, len(p._unfiled), sum("wait to be saved" in x for x in lines)], [True, n + 1, 1])
            assert held < 0.5 and 1.5 <= took < 6, (held, took)
    finally:
        m.TUNE_WAIT = wait
        one.ends()
    t.to("B")
    was = [r["id"]["sid"] for _, r, _ in p._unfiled]
    lost, real = [], m.Plugin._session_lost

    async def loses(p, *x):
        lost.append(x[0])
        return await real(p, *x)
    m.Plugin._session_lost = loses
    try:
        p._unfiled, rest, asks, asked = p._unfiled[:2], p._unfiled[2:], p._file_waiting, []
        p._file_waiting = lambda closing: (asked.append(closing), asks(closing))[1]
        go(g, STEADY, p=p, minutes=1)  # (too short to be kept: what's said of the shortcut's, the last one that waits, isn't said of it)
        eq([p._unfiled, lost, sids(g), asked], [[], [], ["g1"], [None]])
        p._unfiled = rest
        go(g, STEADY, p=p)
    finally:
        m.Plugin._session_lost = real
    eq([p._unfiled, sids(a)[1:], sids(t.a), sids(g)[0], len(sids(g))], [[], [was[0], was[2]], ["second"], "g1", 2])
    t.to("A")
    eq(sids(t.a), ["first"], "it wasn't its game's any more as it was filed")


@test
def a_thread_of_its_own_has_the_turn():
    """One that waits for the other process with what's measured: the loop doesn't wait for that one either, and the session's filed"""
    a, there, go_on = game(), threading.Event(), threading.Event()
    go(a, STEADY)

    def has():
        with m._POWER_LOG_LOCK:
            there.set(), go_on.wait(20)
    x = []

    def filing(appid, rec, owner, real=m._file_closed):
        if not x:
            x.append(threading.Thread(target=has))
            x[0].start(), there.wait(20)
        try:
            return real(appid, rec, owner)
        except OSError:
            go_on.set()
            raise
    real, m._file_closed = m._file_closed, filing
    try:
        held, _ = closing(lambda: go(a, STEADY), lambda *x: None)
    finally:
        m._file_closed = real
        go_on.set(), x[0].join(20)
    eq(len(B.rows(a)), 2)
    assert held < 0.8, held


@test
def closed_as_the_shortcut_changes_hands():
    """The whole close, with the other process giving the shortcut's data to its second game once this one has looked whose they are: the session isn't the second one's, nor is anything learned from it"""
    t = two_games()
    whose, at, on, real = m._standing(t.a), Gate(), Gate(), m._file_closed

    def hands(says):
        put = m.custody.put_away

        def f(*x):
            at.open(), on.wait()
            return put(*x)
        m.custody.put_away = f
        t.look()
    one, seen = [], []

    def filing(appid, rec, owner):
        if not one:  # (right before it's filed)
            t.opens("B")
            one.append(Backend(hands))
            at.wait()
        try:
            seen.append(real(appid, rec, owner))
        except OSError as e:
            seen.append(e.errno)
            on.open()  # (only now does the other one go on)
            raise
        return seen[-1]
    m._file_closed, lost, was, learn, learned = filing, [], m.Plugin._session_lost, m.Plugin._learn_from, []

    async def learns(p, *x, **k):
        learned.append(x[0])
        return await learn(p, *x, **k)

    async def loses(p, *x):
        lost.append(x[0])
        return await was(p, *x)
    m.Plugin._session_lost, m.Plugin._learn_from = loses, learns
    try:
        go(t.a, SPARE)
    finally:
        m._file_closed, m.Plugin._session_lost, m.Plugin._learn_from = real, was, learn
    one[0].end()
    eq([lost, learned], [[t.a], []], "the rest of the close isn't done for it")
    eq([seen, m._standing(t.a) != whose], [[m.errno.EBUSY, False], True], "not its turn, and then another's")
    each_its_own(t, ["first"], ["second"])


def waits(p, *rows_):
    p._unfiled = [(a, row(x) if isinstance(x, str) else x, m._standing(a)) for a, x in rows_]
    return p


@test
def whatever_is_wrong_with_one_that_waits():
    """The ones behind it go in all the same, once each: with one that can't be made into a file, one there's no room for, and one of a shortcut nobody can tell whose data it has right now, that goes on waiting and goes in once it's known"""
    a, t = game(), two_games()
    p = waits(B.plugin(), (a, "a0"), (a, {**row("bad"), "fps": {1, 2}}), (t.a, "late"), (a, "a1"))
    was = m.INSTALLS.read_text()
    for halfway in (False, True):  # (its note is damaged; or its data are changing hands, cut short)
        m.INSTALLS.write_text(json.dumps({**json.loads(was), str(t.a): {**json.loads(was)[str(t.a)], "moving": {"from": "x", "in": True}}}) if halfway else was[:-3])
        try:
            eq([p._file_waiting(), sids(a), sids(t.a), [x[1]["id"]["sid"] for x in p._unfiled]], [None, ["a0", "a1"], ["first"], ["late"]], halfway)
        finally:
            m.INSTALLS.write_text(was)
    t.opens("B")  # (nobody has looked yet: the data are still the first one's)
    eq([p._file_waiting(), p._unfiled, both(t.a)], [None, [], [["first", "late"]] * 2])
    each_its_own(t, ["first", "late"], ["second"])
    real, full = os.replace, []

    def no_room(x, y, **k):
        if Path(y) == m.SESSIONS and not full:
            full.append(1)
            raise OSError(28, "No space left on device")
        return real(x, y, **k)
    os.replace = no_room
    try:
        eq([waits(p, (a, "a2"), (a, "a3"))._file_waiting(True), p._unfiled, sids(a)], [True, [], ["a0", "a1", "a3"]])
    finally:
        os.replace = real


def whole(a) -> list:
    """All that both files say of that game, whatever its id"""
    return [json.loads(json.dumps(json.loads(f.read_text()).get(str(a))).replace(str(a), "it")) for f in FILES]


def in_order(*names) -> list:
    """whole() of a game that had those filed one after the other, with nothing wrong"""
    t = two_games()
    files(t.a, *names)()
    return whole(t.a)


def queue(p) -> list:
    return [x[1]["id"]["sid"] for x in p._unfiled]


@contextlib.contextmanager
def halfway(a):
    """Its data are changing hands, cut short: whose they are can't be told"""
    was = m.INSTALLS.read_text()
    d = json.loads(was)
    m.INSTALLS.write_text(json.dumps({**d, str(a): {**d[str(a)], "moving": {"from": "x", "in": True}}}))
    try:
        yield
    finally:
        m.INSTALLS.write_text(was)


@test
def in_the_order_they_were_played():
    """The first one can't be told whose it is, only then: the ones behind it of the same game wait with it, and the other games' go in. All in their order later, in the history and in what it proves, as if nothing had been wrong; also as a close asks for its own,
    that's the last, or that's behind one that can't be told"""
    right = in_order("early", "later", "last")
    for closing in (None, True):
        t, g = two_games(), game()
        p = waits(B.plugin(), (g, "g1"), (t.a, "early"), (g, "g2"), (t.a, "later"), (g, "g3"), (t.a, "last"))
        with failing(m.INSTALLS, 1) as n:
            eq([p._file_waiting(closing), queue(p), sids(t.a), both(g)], [None, ["early", "later", "last"], ["first"], [["g1", "g2", "g3"]] * 2], closing)
        eq(n[0], 1, "it isn't asked again for the ones behind it")
        eq([p._file_waiting(closing), queue(p), sids(t.a), whole(t.a) == right], [closing, [], ["first", "early", "later", "last"], True], closing)
        t = two_games()  # (the first one goes in, and it's the second that can't be told)
        p = waits(B.plugin(), (t.a, "early"), (t.a, "later"), (t.a, "last"))
        with failing(m.INSTALLS, 2):
            eq([p._file_waiting(closing), queue(p), sids(t.a)], [None, ["later", "last"], ["first", "early"]], closing)
        eq([p._file_waiting(closing), whole(t.a) == right], [closing, True], closing)


@test
def in_their_order_by_owner_too():
    """Under the same id, one of another game's doesn't wait for the first one's, nor goes in with it"""
    t = two_games()
    p = waits(B.plugin(), (t.a, "early"), (t.a, "b1"), (t.a, "later"))
    p._unfiled[1] = (t.a, row("b1"), "somebody")
    with failing(m.INSTALLS, 1):
        eq([p._file_waiting(), queue(p), sids(t.a)], [None, ["early", "later"], ["first"]], "looked at by itself: it's another's")
    eq([p._file_waiting(), whole(t.a) == in_order("early", "later")], [None, True])
    each_its_own(t, ["first", "early", "later"], ["second"])


@test
def in_their_order_with_the_queue_full():
    """More than the ones that fit, of a game that can't be told and of others: the oldest go, and what's left goes in in its order"""
    for closing in (None, True):
        t, g = two_games(), game()
        names = [f"a{n:02d}" for n in range(m.UNFILED + 2)]
        p = waits(B.plugin(), *((t.a, x) for x in names[:5]), (g, "g1"), *((t.a, x) for x in names[5:-1]), (g, "g2"), (t.a, names[-1]))
        with halfway(t.a):
            # (what a close asks for by itself is told at once that it isn't known: here it's behind the ones that wait)
            eq([p._file_waiting(closing), queue(p), sids(t.a), both(g)], [None, names[2:], ["first"], [["g1", "g2"]] * 2], closing)
            p._unfiled.append((t.a, row("new"), m._standing(t.a)))
            eq([p._file_waiting(closing), queue(p)], [None, [*names[3:], "new"]], "one more, and the oldest goes")
        eq([p._file_waiting(closing), queue(p), sids(t.a)], [closing, [], [*names[3:], "new"]], closing)
        eq(whole(t.a), in_order(*names[3:], "new"), closing)


@test
def still_in_the_queue_as_the_others_go_in():
    """While another game's is being filed, the one that can't be told is seen to wait: a session closed right then goes behind it, and not straight into the history"""
    t, g = two_games(), game()
    p, real, seen = waits(B.plugin(), (t.a, "early"), (g, "g1")), m._file_late, []

    def late(a, *x):
        if a == g:
            seen.append(queue(p))
        return real(a, *x)
    m._file_late = late
    try:
        with failing(m.INSTALLS, 1):
            p._file_waiting()
    finally:
        m._file_late = real
    eq([seen, queue(p)], [[["early", "g1"]], ["early"]])


@test
def what_a_close_is_told_is_of_its_own():
    """Another close leaves its own behind as this one asks, or gets to this one's first: each one is told what was said of its own. And closed behind one that can't be told, it waits: it isn't lost, nor goes in first"""
    lost, real = [], m.Plugin._session_lost

    async def loses(p, *x):
        lost.append(x[0])
        return await real(p, *x)
    m.Plugin._session_lost = loses
    try:
        for before in (False, True):  # (the other one only comes; or it files them all, this one's too, before it's asked for)
            a, b, c = game(), game(), game()
            p = waits(B.plugin(), (c, "c1"))
            asks, told = p._file_waiting, []

            def cross(mine):
                p._unfiled.append(m._Unfiled((b, row("b1"), "somebody")))  # noqa: B023
                theirs = p._unfiled[-1]  # noqa: B023
                if before:  # noqa: B023
                    asks(theirs)  # noqa: B023
                told.extend([asks(mine), asks(theirs)])  # noqa: B023
                return told[0]  # noqa: B023
            p._file_waiting = cross
            go(a, STEADY, p=p)
            eq([told, lost, len(sids(a)), sids(b), sids(c), p._unfiled], [[True, False], [], 1, [], ["c1"], []], before)
        a, c = game(), game()  # (the other one leaves none waiting, and what it was told of this one is that it's another game's)
        p = waits(B.plugin(), (c, "c1"))
        closes, late = p._close_session, m._file_late

        def then_the_other(x):
            rec = closes(x)
            m._file_late = lambda y, *z: y != a and late(y, *z)
            try:
                p._file_waiting()
            finally:
                m._file_late = late
            return rec
        p._close_session = then_the_other
        go(a, STEADY, p=p)
        eq([lost, sids(a), sids(c), p._unfiled], [[a], [], ["c1"], []], "said before it asked")
        lost.clear()
        t = two_games()
        p = waits(B.plugin(), (t.a, "early"))
        late, once = m._file_late, []

        def unsure(*x):
            if not once:
                once.append(1)
                raise m.NotKnown(5, "Input/output error")
            return late(*x)
        m._file_late = unsure
        try:
            go(t.a, STEADY, p=p)
        finally:
            m._file_late = late
        eq([lost, sids(t.a), queue(p)[:1], len(p._unfiled)], [[], ["first"], ["early"], 2])
        mine = queue(p)[1]
        p._file_waiting()
        eq([sids(t.a), p._unfiled], [["first", "early", mine], []])
    finally:
        m.Plugin._session_lost = real


@test
def thirty_wait_at_most():
    """And not for longer than two waits in all, though the turn comes and goes"""
    a, g, wait = game(), game(), m.TUNE_WAIT
    p = waits(B.plugin(), *((a, f"a{n}") for n in range(35)))
    one, m.TUNE_WAIT = Filing(files(g, "g1")), 0.3
    try:
        with Out() as o:
            eq([p._file_waiting(), [x[1]["id"]["sid"] for x in p._unfiled]], [None, [f"a{n}" for n in range(5, 35)]])
        eq(sum("5 sessions, the oldest" in x for x in o.lines), 1)
        one.ends()
        real, n = m._file_late, []

        def slow(*x):
            n.append(1)
            time.sleep(0.2)
            return real(*x)
        m._file_late = slow
        try:
            p._file_waiting()
        finally:
            m._file_late = real
        eq([len(p._unfiled), 0 < len(n) < 5, len(sids(a))], [30 - len(n), True, len(n)])
    finally:
        m.TUNE_WAIT = wait
    p._file_waiting()
    eq([p._unfiled, sids(a)], [[], [f"a{n}" for n in range(5, 35)]])


@test
def let_go_as_it_waits():
    """The close is cancelled with its session waiting, as a process that finds a newer one next to it does: its round goes on in its thread, that one asks once more before it's idle, and each goes in once. With no round going, it's that one's asking that files it"""
    a, g, there = game(), game(), threading.Event()
    p, one, real, newer, every = waits(B.plugin(), (a, "a0"), (a, "a1")), Filing(files(g, "g1")), m._file_late, m._newer_backends, m.STALE_CHECK_S

    def says(*x):
        there.set()
        return real(*x)

    async def cancelled():
        p.watch_task = asyncio.create_task(asyncio.to_thread(p._file_waiting))
        await real_to_thread(there.wait, 20)
        asyncio.get_running_loop().call_later(0.3, one.on.open)
        await p._yield_to_newer()
        assert p.watch_task.cancelled()
    real_to_thread = asyncio.to_thread
    m._file_late, m._newer_backends, m.STALE_CHECK_S = says, lambda: [1], 0
    try:
        B.run(cancelled())
        one.it.end()
        eq([p._unfiled, both(a)], [[], [["a0", "a1"]] * 2])
        p = waits(B.plugin(), (a, "a2"))
        B.run(p._yield_to_newer())
        eq([p._unfiled, sids(a)], [[], ["a0", "a1", "a2"]], "with no round going")
    finally:
        m._file_late, m._newer_backends, m.STALE_CHECK_S = real, newer, every


def anywhere(a) -> list:
    """Where that game's late session is, by name: the history, what it proves, or what's put away of each game that shortcut has been ("box: …", what came late to it too)"""
    said = lambda f: f.is_file() and f'"late{a}"' in f.read_text(errors="replace")  # noqa: E731
    settings, boxes = m.SESSIONS.parent, m.OTHER_PROGRAMS
    assert boxes.exists() and not boxes.is_relative_to(settings), "they're looked through apart"
    return sorted([f.name for f in settings.rglob("*") if said(f)] + ["box: " + "/".join(f.relative_to(boxes).parts[2:]) for f in boxes.rglob("*") if said(f)])


def starts_again(a):
    """The plugin, just started in a process of its own: what was cut short is ended, and the game's looked at"""
    def work(says):
        p = B.plugin(fresh=True)
        p._settle_installs()
        B.run(p.get_game(a))
        says(getattr(p, "_unfiled", []), sids(a), proved(a), bool(m._install_note(a).get("moving")))
    return Backend(work).end()[0]


@contextlib.contextmanager
def cut_short(where: str):
    """There's no room, at that point of a change of hands"""
    real = {n: getattr(m.custody, n) for n in ("put_away", "bring_back", "write")}

    def no_room(*x):
        raise OSError(28, "No space left on device")

    def halfway(path, data):
        return no_room() if path.parent.name == "shared" and path.name == m.EVIDENCE.name else real["write"](path, data)
    if where == "its evidence":
        m.custody.write = halfway
    elif where:
        setattr(m.custody, where, no_room)
    try:
        yield
    finally:
        for n, f in real.items():
            setattr(m.custody, n, f)


def with_other_options(where: str) -> tuple:
    """A shortcut with a session, another that waits, and its options changed, that may open another game: the player starts over with them, whole or cut short there. → (it, the plugin with the one that waits, its options as they were)"""
    t = H.Two()
    files(t.a, "first")()
    p, f = waits(B.plugin(), (t.a, f"late{t.a}")), m.STEAM / "userdata/1/config/shortcuts.vdf"
    was = f.read_bytes()
    H.options(t, "--something-made-up 7 ")
    assert m._unconfirmed(t.a), "it isn't known to be the same"
    with cut_short(where):
        try:
            B.run(p.forget_detection(t.a))
        except OSError as e:
            assert where and e.errno == 28, e
    eq(bool(m._install_note(t.a).get("moving")), bool(where), where)
    return t, p, lambda: f.write_bytes(was)


@test
def its_found_wherever_it_is():
    """POSITIVE CONTROL of anywhere(), and of filing one with nothing wrong: a session that waits goes in with its game; put away with it, it's in its box and nowhere else, there after a restart too; and if its game's data were written to halfway, among what came late"""
    t = two_games()
    p = waits(B.plugin(), (t.a, f"late{t.a}"))
    eq([anywhere(t.a), p._file_waiting(), anywhere(t.a)], [[], None, ["evidence.json", "sessions.json"]])
    t.to("B")
    eq([anywhere(t.a), starts_again(t.a), anywhere(t.a)], [["box: shared/evidence.json", "box: shared/sessions.json"], [[], ["second"], ["second"], False], ["box: shared/evidence.json", "box: shared/sessions.json"]])
    t.to("A")
    eq(anywhere(t.a), ["evidence.json", "sessions.json"])
    t = two_games()
    t.opens("B")
    with cut_short("bring_back"):
        t.look()
    m._file_session(t.a, row(f"late{t.a}"))  # (with nobody looking whose they are)
    t.look()
    eq(anywhere(t.a), ["box: later/shared/evidence.json", "box: later/shared/sessions.json"])


@test
def started_over_as_a_session_waits():
    """The player starts over with the options there are now as a session of before waits: it isn't the new start's, whether it's tried again there and then, or once the plugin has started again and ended what was cut short. With the options as they were, it's not
    come back either; and if it hadn't been tried till then, it goes in with its own"""
    for where in ("", "put_away", "its evidence", "bring_back"):
        t, p, as_it_was = with_other_options(where)
        if where:
            eq([p._file_waiting(), len(p._unfiled), anywhere(t.a)], [None, 1, []], (where, "halfway, it goes on waiting"))
        eq(starts_again(t.a), [[], [], [], False], (where, "the new start has none, and a plugin that has just started knows of none that waits"))
        eq([p._file_waiting(), p._unfiled, anywhere(t.a)], [None, [], []], (where, "it isn't its own"))
        files(t.a, "new")()
        eq(starts_again(t.a), [[], ["new"], ["new"], False], where)
        as_it_was()
        eq(starts_again(t.a), [[], ["first"], ["first"], False], (where, "the first one's, as it was"))
        eq(anywhere(t.a), [], where)
        t, p, as_it_was = with_other_options(where)
        as_it_was()
        eq(starts_again(t.a), [[], ["first"], ["first"], False], where)
        eq([p._file_waiting(), p._unfiled, both(t.a)], [None, [], [["first", f"late{t.a}"]] * 2], (where, "tried only once it's back"))


@test
def started_over_by_the_new_one_as_the_old_one_waits():
    """After a reload, the process of before is still waiting for its turn with a session, and the new one has it, for the player starts over: once it's let go, that session isn't filed"""
    for where in ("put_away", "bring_back"):
        t, at, on, there = H.Two(), Gate(), Gate(), Gate()
        files(t.a, "first")()
        old = waits(B.plugin(), (t.a, f"late{t.a}"))
        H.options(t, "--something-made-up 7 ")

        def starts_over(says):
            real = getattr(m.custody, where)  # noqa: B023

            def f(*x):
                at.open(), on.wait()  # noqa: B023
                return real(*x)  # noqa: B023
            setattr(m.custody, where, f)  # noqa: B023
            B.run(B.plugin(fresh=True).forget_detection(t.a))  # noqa: B023
        new = Backend(starts_over)
        at.wait()
        two = Backend(lambda says: (says_if_it_waits(there), says(old._file_waiting(), len(old._unfiled))))  # noqa: B023
        there.wait()
        on.open(), new.end()
        eq([two.end(), anywhere(t.a), starts_again(t.a)], [[[None, 0]], [], [[], [], [], False]], where)


def failing(path, nth: int):
    """Only the nth time it's read. → how many times it was"""
    real, n = Path.read_text, [0]

    @contextlib.contextmanager
    def f():
        def read_text(p, *x, **k):
            if p == path:
                n[0] += 1
                if n[0] == nth:
                    raise OSError(5, "Input/output error")
            return real(p, *x, **k)
        Path.read_text = read_text
        try:
            yield n
        finally:
            Path.read_text = real
    return f()


@test
def whose_it_is_cant_be_read_at_one_of_the_looks():
    """An error of the disk at only one of the readings of whose the data are, whichever: a session is never left in a game that isn't known to be its own. Halfway from one to another, with the first one's name still noted; and with the second one there"""
    for late in (True, False):  # (nothing's wrong, and it's the first one's still: it's filed)
        t = two_games()
        p = waits(B.plugin(), (t.a, f"late{t.a}"))
        p._file_waiting() if late else m._file_closed(*p._unfiled[0])
        eq(anywhere(t.a), ["evidence.json", "sessions.json"])
    for state in ("halfway", "the second one's"):
        for late in (True, False):
            nth, reads = 0, 0
            while nth <= reads:  # (the first time none fails, and they're counted)
                t = H.Two()
                files(t.a, "first")()
                whose = m._standing(t.a)
                t.opens("B")
                with cut_short("bring_back" if state == "halfway" else ""):
                    t.look()
                eq([bool(m._install_note(t.a).get("moving")), sids(t.a)], [state == "halfway", []])
                for owner in (whose, ""):  # ("": as it was closed, it was nobody's yet)
                    with failing(m.INSTALLS, nth) as n:
                        if late:
                            p = B.plugin()
                            p._unfiled = [(t.a, row(f"late{t.a}"), owner)]
                            p._file_waiting()
                        else:
                            m._file_closed(t.a, row(f"late{t.a}"), owner)
                    if not nth:
                        reads = max(reads, n[0])
                    eq([sids(t.a), anywhere(t.a)], [[], []], (state, "late" if late else "closing", owner == whose, f"reading {nth} of {n[0]}"))
                eq(starts_again(t.a), [[], [], [], False], state)
                t.to("A")
                eq([both(t.a), anywhere(t.a)], [[["first"]] * 2, []])
                nth += 1
            assert reads
            print("     ", state, "waiting" if late else "closing", reads, "readings", flush=True)


def copies_failing(a, nth):
    """Only the nth time anything of that game's copies is read, or "all" of them; "loud": all, and looking for files says so as well, as in Python 3.11 (Path.glob and Path.exists pass over it in later ones). → how many times it was"""
    copies, real, n = m.BACKUP_DIR / str(a), (Path.read_text, os.listdir, os.scandir), [0]
    looks = Path.glob, Path.exists

    def but(f):
        def g(p=".", *x, **k):
            if isinstance(p, (str, Path)) and copies in (Path(p), *Path(p).parents):
                n[0] += 1
                if nth in ("all", "loud", n[0]):
                    raise OSError(5, "Input/output error")
            return f(p, *x, **k)
        return g

    @contextlib.contextmanager
    def f():
        Path.read_text, os.listdir, os.scandir = map(but, real)
        if nth == "loud":
            Path.glob, Path.exists = map(but, looks)
        try:
            yield n
        finally:
            Path.read_text, os.listdir, os.scandir = real
            Path.glob, Path.exists = looks
    return f()


def its_note_lost(data: str, opens: str) -> tuple:
    """A shortcut with a session of the game its data are of, that opens that one or another; what's noted of it is lost, and only its copies say whose they are. → (it, {game: its name})"""
    t = H.Two()
    files(t.a, "first")()
    names = {"A": m._standing(t.a), "": ""}
    t.to("B")
    t.plays_its_own(True)
    files(t.a, "second")()
    names["B"] = m._standing(t.a)
    if data == "A":
        t.to("A")
    t.opens(opens)
    noted = json.loads(m.INSTALLS.read_text())
    del noted[str(t.a)]
    m.INSTALLS.write_text(json.dumps(noted))
    return t, names


def each_reading_of_the_copies(cases):
    """Nothing's noted of whose the data are, and the copies that say it can't be read, at one of the readings or at any: nobody's told to be their owner by that, and no session is left in a game that isn't known to be its own, nor once they can be read, after
    a restart. CONTROL: with them read, each goes in with its own only"""
    for data, opens in cases:
        its = "first" if data == "A" else "second"
        for owner in ("A", "B", ""):
            for late in (True, False):
                nth, reads = 0, 0
                while nth != "end":
                    t, names = its_note_lost(data, opens)
                    with copies_failing(t.a, nth) as n:
                        if late:
                            p = B.plugin()
                            p._unfiled = [(t.a, row(f"late{t.a}"), names[owner])]
                            p._file_waiting()
                        else:
                            m._file_closed(t.a, row(f"late{t.a}"), names[owner])
                    what, own = (data, opens, owner, "waiting" if late else "closing", nth), owner == data
                    if nth == 0:
                        reads = n[0]
                        eq(anywhere(t.a), ["evidence.json", "sessions.json"] if own and (late or opens == data) else [], what)
                    elif not own or nth in ("all", "loud"):
                        eq(anywhere(t.a), [], what)
                    if nth in ("all", "loud"):
                        eq([bool(m._install_note(t.a).get("real")), len(p._unfiled) if late else 0], [False, int(late)], (what, "nobody's told to be its owner"))
                        eq(starts_again(t.a)[1:3], [["first" if opens == "A" else "second"]] * 2, (what, "after a restart"))
                        eq([anywhere(t.a), m._standing(t.a)], [[], names[opens]], what)
                    else:
                        eq(m._standing(t.a), names[data], (what, "nor is anybody else"))
                    t.to(data)
                    eq([x for x in sids(t.a) if not x.startswith("late")], [its], (what, "what it had is its own still"))
                    nth = {"all": "loud", "loud": "end"}.get(nth) or (nth + 1 if nth < reads else "all")
                assert reads


@test
def its_note_is_lost_and_the_copies_cant_be_read():
    each_reading_of_the_copies((("A", "A"),))


@test
def its_note_is_lost_and_the_second_ones_copies_cant_be_read():
    each_reading_of_the_copies((("B", "B"),))


@test
def its_note_is_lost_the_copies_cant_be_read_and_it_opens_another():
    each_reading_of_the_copies((("A", "B"),))


@test
def its_note_is_lost_the_copies_cant_be_read_and_it_opens_the_first_one():
    each_reading_of_the_copies((("B", "A"),))


@test
def closed_with_its_note_lost_and_its_copies_unreadable():
    """The same through a whole close, with everything that looks at whose they are on the way: B is played, over the data of A, and nothing's left of it in A's, nor after a restart"""
    for how in ("all", "loud"):
        t, names = its_note_lost("A", "B")
        with copies_failing(t.a, how) as n:
            go(t.a, STEADY)
        assert n[0], "they were looked at"
        eq([both(t.a), bool(m._install_note(t.a).get("real"))], [[["first"]] * 2, False])
        eq(starts_again(t.a)[1:3], [["second"]] * 2)
        t.to("A")
        eq(both(t.a), [["first"]] * 2)


@test
def one_whose_copies_cant_be_read_doesnt_stop_the_others_power():
    """With its note lost and its copies unreadable, what that shortcut was measured to draw stays in the file as it was, and the others' is read and saved. Once they can be read, each has its own"""
    t, names = its_note_lost("A", "A")
    g, first, more = str(game()), {"p": {"secs": 5, "wh": 1.0}}, {"p": {"secs": 10, "wh": 2.0}}
    a = str(t.a)
    m.POWER_LOG.write_text(json.dumps({a: first, g: first}))
    saved = lambda: json.loads(m.POWER_LOG.read_text())  # noqa: E731
    p = B.plugin(fresh=True)
    with copies_failing(t.a, "all"):
        p._load_power_log()
        eq(sorted(p._power_log), sorted([a, g]), "read, but for it")
        p._power_log[g], p._power_log[a] = more, more
        p._save_power_log()
        eq([saved(), p._power_dirty], [{a: first, g: more}, 1], "its own waits")
        eq(p._still_theirs(t.a), False, "nothing's measured for it")
    p._save_power_log()
    eq([saved(), p._power_dirty, m._standing(t.a)], [{a: first, g: more}, 0, names["A"]], "read again, for it wasn't known whose what was in memory was")
    p._power_log[a] = more
    with copies_failing(t.a, "all"):
        p._save_power_log()
        eq(saved(), {a: first, g: more})
    p._save_power_log()
    eq(saved(), {a: more, g: more}, "known to be its own before and after: what was measured isn't lost")


@test
def its_power_isnt_anothers_that_had_the_id_while_it_couldnt_be_told():
    """Loaded while whose it is can't be told, or measured before, and the data are another game's by the time it can: neither is saved as the other's"""
    of = {"A": {"p": {"secs": 5, "wh": 1.0}}, "B": {"p": {"secs": 7, "wh": 3.0}}}
    saved = lambda a: json.loads(m.POWER_LOG.read_text()).get(a)  # noqa: E731
    t, _ = its_note_lost("A", "A")  # (seen as A's; what's loaded is B's; and it's A's again)
    a, p = str(t.a), B.plugin(fresh=True)
    p._surely_theirs(t.a)
    m.POWER_LOG.write_text(json.dumps({a: of["B"]}))
    with copies_failing(t.a, "all"):
        p._load_power_log()
        said = dict(p._power_said)
        p._load_power_log()
        eq([list(said), p._power_said], [[f"of {a} not looked at yet"], said], "it's told")
    m.POWER_LOG.write_text(json.dumps({a: of["A"]}))
    p._save_power_log()
    eq(saved(a), of["A"], "A's own")
    t, _ = its_note_lost("A", "A")  # (measured of A, not saved; and it's B's)
    a, p = str(t.a), B.plugin(fresh=True)
    m.POWER_LOG.write_text(json.dumps({a: of["A"]}))
    p._load_power_log()
    p._power_log[a] = {"p": {"secs": 99, "wh": 9.0}}
    with copies_failing(t.a, "all"):
        p._save_power_log()
        eq(saved(a), of["A"])
    note = json.loads(m.INSTALLS.read_text())
    t.opens("B")
    m._install_note(t.a, **m._who(t.a))
    m.POWER_LOG.write_text(json.dumps({a: of["B"]}))
    p._save_power_log()
    eq([saved(a), str(t.a) in note], [of["B"], False], "B's own")


@test
def searched_again_with_its_copies_unreadable():
    """Two accounts with different options, and nothing noted: the player's word that it's one game doesn't make it the owner of what can't be told whose it is"""
    t, _ = its_note_lost("A", "B")
    real, m._unconfirmed = m._unconfirmed, lambda *x: True
    try:
        with copies_failing(t.a, "all"):
            try:
                B.run(B.plugin().forget_detection(t.a))
                raise AssertionError("it's done")
            except m.NotKnown:
                pass
        eq(m._install_note(t.a), {})
    finally:
        m._unconfirmed = real


@test
def closed_with_the_games_folders_unreadable():
    """Where it was played can't be looked at as it's closed (in Python 3.11 even Path.exists says so): the session is filed all the same, and the close is ended"""
    for what in ("_root_leads", "_search_scope"):
        a, real, n = game(), getattr(m, what), []

        def unread(*x, **k):
            if not n:  # noqa: B023
                n.append(1)  # noqa: B023
                raise OSError(5, "Input/output error")
            return real(*x, **k)  # noqa: B023
        p = B.plugin()
        opened = p._on_start

        async def then(x):
            out = await opened(x)  # noqa: B023
            setattr(m, what, unread)  # noqa: B023
            return out
        p._on_start = then
        try:
            go(a, STEADY, p=p)
        finally:
            setattr(m, what, real)
        eq([n, len(sids(a)), sids(a) == proved(a), a in p._sessions], [[1], 1, True, False], what)


@test
def gone_from_steam_with_its_copies_unreadable():
    """The shortcut isn't there any more, and whose its data are can't be told: it isn't taken for one that never was anybody's. CONTROL: with nothing kept of it, it's nobody's"""
    t, _ = its_note_lost("A", "A")
    real, m._who = m._who, lambda *x: None
    try:
        eq([m._unknown_owner(t.a), bool(m._not_its_turn(t.a))], [True, True])
        for how in ("all", "loud"):
            with copies_failing(t.a, how):
                eq([m._unknown_owner(t.a), bool(m._not_its_turn(t.a))], [True, True], how)
        eq(m._unknown_owner(t.a + 7), False)
    finally:
        m._who = real


# ---------------------------------------------------------------- what may go wrong

@test
def what_cant_be_read_isnt_written_over():
    """The history can't be read now: nothing's written, in neither file. The evidence can't: the session's in the history all the same. A damaged one is kept whole aside, once, though two processes come upon it"""
    a = game()
    files(a, "a0")()
    real = Path.read_text
    for path in FILES:
        had = [f.read_bytes() for f in FILES]

        def fails(p, *x, **k):
            if p == path:  # noqa: B023
                raise OSError(5, "Input/output error")
            return real(p, *x, **k)
        Path.read_text = fails
        try:
            out = None
            try:
                files(a, "a1")()
            except OSError as e:
                out = e.errno
        finally:
            Path.read_text = real
        eq([out, *(f.read_bytes() == x for f, x in zip(FILES, had))], [5, True, True] if path == m.SESSIONS else [None, False, True], path.name)
    eq(sids(a), ["a0", "a1"])
    damaged, b, there = m.SESSIONS.read_text()[:-4], game(), Gate()
    m.SESSIONS.write_text(damaged)
    one = Filing(files(a, "a2"))
    two = waits_and_files(b, "b1", there)
    there.wait()
    one.ends(), two.end()
    aside = [m.SESSIONS.parent / x for x in left_behind()]
    eq([[x.read_text() for x in aside], sids(a), sids(b)], [[damaged], ["a2"], ["b1"]])
    aside[0].unlink()


@test
def what_cant_be_written():
    """No room for either: the file's as it was, with no temporary one left, and the turn's let go, for the next one and for the other process"""
    a = game()
    files(a, "a0")()
    real = os.replace
    for path in FILES:
        had = path.read_bytes()

        def full(x, y, **k):
            if Path(y) == path:  # noqa: B023
                raise OSError(28, "No space left on device")
            return real(x, y, **k)
        os.replace = full
        try:
            out = None
            try:
                files(a, "a1")()
            except OSError as e:
                out = e.errno
        finally:
            os.replace = real
        eq([out, path.read_bytes() == had, left_behind()], [28 if path == m.SESSIONS else None, True, []], path.name)
        eq(getattr(m._HISTORY_HELD, "on", False), False)
        Backend(files(a, "next")).end()
        eq(sids(a)[-1], "next")


@test
def the_turn_cant_be_asked_for():
    """An error with the lock itself, that isn't somebody having it: nothing's read nor written, and it's an error of the write"""
    a = game()
    files(a, "a0")()
    real = FS.fcntl.flock

    def fails(*x):
        raise OSError(37, "No locks available")
    FS.fcntl.flock = fails
    try:
        files(a, "a1")()
    except OSError as e:
        eq(e.errno, m.errno.EBUSY)
    else:
        raise AssertionError("it was filed with no turn")
    finally:
        FS.fcntl.flock = real
    eq(both(a), [["a0"]] * 2)


@test
def nobody_writes_them_any_other_way():
    """Looked for in main.py: only _file_session, in the turn, writes them; and a change of hands, that has it too (custody, by the files _stores names)"""
    tree, where = ast.parse(Path(m.__file__).read_text()), {}
    for f in ast.walk(tree):
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for x in ast.walk(f):
                if isinstance(x, ast.Name) and x.id in ("SESSIONS", "EVIDENCE"):
                    where.setdefault(f.name, set()).add(x.id)
    writes = {n for n in where for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name == n for x in ast.walk(f)
              if isinstance(x, ast.Call) and ast.unparse(x.func).split(".")[-1] in ("_write_own", "_write_atomic", "_to_change", "write_text", "write_bytes", "replace", "unlink")
              and any(isinstance(y, ast.Name) and y.id in ("SESSIONS", "EVIDENCE") for y in ast.walk(x))}
    eq([writes, "_stores" in where], [{"_file_session"}, True])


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
        finally:
            for x in list(ALIVE):  # nobody's left behind, whatever went wrong
                x.kill(), x._gone()
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
