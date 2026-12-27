"""The notice after a game's first close (Plugin._close_notice), and its mark, as the shortcut opens another game while the close is looked at: they're of the game that was closed, or there are none.
Simulated, over made-up files (test_two_backends.py's bench): nothing goes by how long anything takes.
Plain script:  python3 tests/test_first_close.py"""
import contextlib
import errno
import json
import sys
import time

import test_last_record as L
from test_last_record import Holds, T, cant, hands, no_tries, shortcut
from test_two_backends import eq, m, run

TESTS = []
OTHERS = {"7": {"launch": 5, "close": 6}, "of a newer version": [1, "é"]}


def test(f):
    TESTS.append(f)
    return f


def marks(a):
    """This id's, with the others' as they were"""
    d = json.loads(m.NOTICES.read_text())
    eq({k: d[k] for k in OTHERS}, OTHERS)
    return d.get(str(a), {})


def closed_first():
    """A shortcut never optimized, on its first game, launched before. → (id, opens)"""
    a, opens, _ = shortcut()
    m._set_last(a, gfx_pending=None, gfx_waits=None)
    m.NOTICES.parent.mkdir(parents=True, exist_ok=True)
    m.NOTICES.write_text(json.dumps({**OTHERS, str(a): {"launch": 3}}))
    return a, opens


def not_whole():
    """Steam's list can't be read whole. → put back"""
    was = m.installs.shortcuts
    m.installs.shortcuts = lambda *x: type(was(*x))()
    return lambda: setattr(m.installs, "shortcuts", was)


def becomes(a, opens, how):
    """→ put back, if it has to be"""
    if how in ("seen", "there and back"):
        hands(a, opens, 1)
    if how == "there and back":
        hands(a, opens, 0)
    if how == "not seen":
        opens(1)
    return cant(m.INSTALLS) if how == "no owner" else not_whole() if how == "no list" else None


class Told(list):
    written = 0  # times the marks were


@contextlib.contextmanager
def bench(at=None, do=None):
    """There's something to optimize and nothing optimized; do() as the notice gets to `at`, once. → (its Plugin class, what's told)"""
    told, been, backs = Told(), [], []

    def now(name):
        if name == at and not been:
            been.append(1)
            backs.append(do())

    class P(m.Plugin):
        async def _notice(self, appid, d):
            told.append(d["kind"])

        async def _check_graphics(self, *x):
            now("graphics")

        async def _shortcuts_whole(self, appid):
            if been or at != "saving" or sys._getframe(1).f_code.co_name == "_close_notice":
                now("saving")

        def _power_closed(self, *x):
            now("power")

    def goals(appid):
        now("goals")
        return True

    def optimized(appid, *x):
        now("optimized")
        return None, None

    def marked(path, *x, **k):
        out = write(path, *x, **k)
        if path == m.NOTICES:
            told.written += 1
            now("marked")
        return out
    was, write = (m._has_goals, m._optimized_preset, m._write_atomic), m._write_atomic
    m._has_goals, m._optimized_preset, m._write_atomic = goals, optimized, marked
    try:
        yield P, told
    finally:
        m._has_goals, m._optimized_preset, m._write_atomic = was
        for x in backs:
            if x:
                x()
        assert at is None or been, f"it never got to {at}"


def told_once(a, opens, at):
    """Back at its game, its next close tells it and marks it; and the one after doesn't"""
    opens(0), T.look(a)
    with bench() as (P, told):
        run(P()._close_notice(a))
        eq([told, set(marks(a))], [["first_close"], {"launch", "close"}], at)
        run(P()._close_notice(a))
        eq(told, ["first_close"], at)


@test
@no_tries()
def another_game_as_its_told():
    """As it's worked out, as Steam's list is waited for, or once it's marked: the shortcut becomes another game's (seen or not, there and back), or it can't be told whose it is. Nothing's told nor marked"""
    for at in ("goals", "optimized", "saving", "marked"):
        for how in ("seen", "not seen", "there and back", "no owner", "no list"):
            if at == "marked" and how in ("seen", "there and back"):
                continue  # (its data can't change hands inside the records' turn)
            a, opens = closed_first()
            with bench(at, lambda: becomes(a, opens, how)) as (P, told):  # noqa: B023
                run(P()._close_notice(a))
            eq([told, marks(a), told.written], [[], {"launch": 3}, 2 if at == "marked" else 0], (at, how))
            told_once(a, opens, (at, how))


@test
@no_tries()
def another_game_as_its_closed():
    """The whole close: the game that's told is the one that was closed, also if it changes before the notice's turn (as its limits are let go, or its graphics looked at). With a session, by whose it was as it was opened"""
    for session in (True, False):
        for at in ("power", "graphics", "optimized", None):
            for how in ("seen", "not seen", "no owner", "no list") if at else ("neither",):
                a, opens = closed_first()
                with bench(at, lambda: becomes(a, opens, how)) as (P, told):  # noqa: B023
                    p = P()
                    p._sessions = {a: {"who": m._tenant(m._who(a)), "owner": m._session_owner(a), "t0": time.time(), "m0": time.monotonic(), "boot0": time.clock_gettime(time.CLOCK_BOOTTIME),
                                       "fps": [], "apu_s": 0.0, "apu_n": 0}} if session else {}
                    run(p._on_exit(a))
                if at:
                    eq([told, marks(a)], [[], {"launch": 3}], (session, at, how))
                    told_once(a, opens, (session, at, how))
                else:
                    eq([told, set(marks(a))], [["first_close"], {"launch", "close"}], session)


@test
@no_tries()
def opened_when_it_couldnt_be_told():
    """Whose it was as it was opened isn't known: nothing's told by whoever's there at the close"""
    a, opens = closed_first()
    back = cant(m.INSTALLS)
    owner = m._session_owner(a)
    back()
    with bench() as (P, told):
        p = P()
        p._sessions = {a: {"who": m._tenant(m._who(a)), "owner": owner, "t0": time.time(), "m0": time.monotonic(), "boot0": time.clock_gettime(time.CLOCK_BOOTTIME), "fps": [], "apu_s": 0.0, "apu_n": 0}}
        run(p._on_exit(a))
    eq([told, marks(a)], [[], {"launch": 3}])
    told_once(a, opens, "later")


@test
@no_tries()
def what_cant_be_read_or_written():
    """The marks, or the game's record, can't be read or aren't whole; another process has the records; there's no room. Nothing's told, nobody's mark is lost, and it's told at a later close"""
    wait = m.LAST_WAIT_LOOP
    for how in ("marks", "marks not whole", "record", "record not whole", "held", "no room"):
        a, opens = closed_first()
        f, backs = {"marks": m.NOTICES, "record": m._last_file(a)}.get(how.split()[0]), []
        whole = f.read_bytes() if f else None
        with bench() as (P, told):
            if "not whole" in how:
                f.write_bytes(whole[:-3])
                backs.append(lambda: f.write_bytes(whole))  # noqa: B023
            elif f:
                backs.append(cant(f))
            elif how == "held":
                m.LAST_WAIT_LOOP = 0.05
                backs.append(Holds().__enter__().__exit__)
            else:
                write = m._write_atomic

                def full(path, *x, **k):
                    raise OSError(errno.ENOSPC, "made up")
                m._write_atomic = full
                backs.append(lambda: setattr(m, "_write_atomic", write))  # noqa: B023
            was = f.read_bytes() if f else None
            try:
                run(P()._close_notice(a))
            finally:
                m.LAST_WAIT_LOOP = wait
                same = not f or f.read_bytes() == was
                for x in backs:
                    x()
        eq([told, marks(a), same], [[], {"launch": 3}, True], how)
        told_once(a, opens, how)


@test
@no_tries()
def the_marks_fail_halfway():
    """They're read as it begins and not as they're to be written: the others' aren't lost. And one that can't be taken off, as the shortcut changed: nobody's told"""
    a, opens = closed_first()
    whole = m.NOTICES.read_bytes()
    with bench("optimized", lambda: cant(m.NOTICES)) as (P, told):
        run(P()._close_notice(a))
    eq([told, m.NOTICES.read_bytes()], [[], whole])
    told_once(a, opens, "later")
    a, opens = closed_first()  # (nor if they can't be read any more right after having been, as they're to be written)
    at, looks, backs = m._last_file, [], []

    def asked(appid):
        if sys._getframe(1).f_code.co_name == "left":
            looks.append(1)
            if len(looks) == 2:
                backs.append(cant(m.NOTICES))
        return at(appid)
    m._last_file = asked
    try:
        with bench() as (P, told):
            run(P()._close_notice(a))
    finally:
        m._last_file = at
        for x in backs:
            x()
    eq([len(looks), told, set(marks(a))], [2, ["first_close"], {"launch", "close"}])
    a, opens = closed_first()

    def change():
        opens(1)
        write = m._write_atomic

        def full(*x, **k):
            raise OSError(errno.ENOSPC, "made up")
        m._write_atomic = full
        return lambda: setattr(m, "_write_atomic", write)
    with bench("marked", change) as (P, told):
        run(P()._close_notice(a))
    eq([told, set(marks(a))], [[], {"launch", "close"}])


@test
@no_tries()
def told_as_ever():
    """A shortcut's and a Steam game's, with no marks yet or with others'; and never one that's optimized, or told by another process as this one worked it out"""
    for a in (closed_first()[0], 4242002):
        for there in (True, False):
            m.NOTICES.write_text(json.dumps(OTHERS)) if there else m.NOTICES.unlink(missing_ok=True)
            with bench() as (P, told):
                run(P()._close_notice(a)), run(P()._close_notice(a))
            eq([told, set(json.loads(m.NOTICES.read_text())[str(a)])], [["first_close"], {"close"}], (a, there))
    for what in ("told", "optimized"):
        a, _ = closed_first()

        def other():
            if what == "told":  # noqa: B023
                m.NOTICES.write_text(json.dumps({**OTHERS, str(a): {"close": 9}}))  # noqa: B023
            else:
                m._set_last(a, preset=L.GOAL)  # noqa: B023
        with bench("optimized", other) as (P, told):
            run(P()._close_notice(a))
        eq([told, marks(a)], [[], {"close": 9} if what == "told" else {"launch": 3}], what)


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
            print("FAIL ", f.__name__, type(e).__name__, str(e)[:900], flush=True)
        finally:
            for x in list(T.ALIVE):  # nobody's left behind, whatever went wrong
                x.kill(), x._gone()
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
