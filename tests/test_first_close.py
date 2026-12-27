"""What's told as a game closes, as the shortcut opens another one meanwhile: the notice of a first close (Plugin._close_notice) and its mark, that there's an improvement to try (_learn_from), and what's left of what was applied (_check_graphics). They're of the game that was closed, or there are none.
And what's told as it's opened (_launch_notice), of that very session and game; and everybody's marks (notices.json), that a game's opening writes too: nobody's is lost, whoever writes at once.
Simulated, over made-up files (test_two_backends.py's bench): nothing goes by how long anything takes.
Plain script:  python3 tests/test_first_close.py"""
import asyncio
import contextlib
import errno
import json
import os
import sys
import threading
import time

import test_last_record as L
from test_last_record import Holds, T, cant, hands, no_tries, shortcut
from test_two_backends import Backend, Gate, eq, m, run, says_if_it_waits, stops_at

TESTS = []
REAL = m._has_goals, m._optimized_preset, m._write_own, m._update_tune, m._last_file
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

        def _close_mark(self, *x):
            now("turn to come")
            out = super()._close_mark(*x)
            now("turn over")
            return out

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
    was, write = (m._has_goals, m._optimized_preset, m._write_own), m._write_own
    m._has_goals, m._optimized_preset, m._write_own = goals, optimized, marked
    try:
        yield P, told
    finally:
        for x in backs:  # (first: what they put back may be this one's own)
            if x:
                x()
        m._has_goals, m._optimized_preset, m._write_own = was
        assert at is None or been, f"it never got to {at}"


def no_room():
    """The marks can't be written. → put back"""
    was = m._write_own

    def full(path, *x, **k):
        if path == m.NOTICES:
            raise OSError(errno.ENOSPC, "made up")
        return was(path, *x, **k)
    m._write_own = full
    return lambda: setattr(m, "_write_own", was)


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
    """As it's worked out, as Steam's list is waited for, right before the turn, once it's marked, or with its turn over: the shortcut becomes another game's (seen or not, there and back), or it can't be told whose it is. Nothing's told nor marked"""
    for at in ("goals", "optimized", "saving", "turn to come", "marked", "turn over"):
        for how in ("seen", "not seen", "there and back", "no owner", "no list"):
            if at == "marked" and how in ("seen", "there and back"):
                continue  # (its data can't change hands inside the records' turn)
            a, opens = closed_first()
            with bench(at, lambda: becomes(a, opens, how)) as (P, told):  # noqa: B023
                run(P()._close_notice(a))
            eq([told, marks(a), told.written], [[], {"launch": 3}, 2 if at in ("marked", "turn over") or at == "turn to come" and how not in ("seen", "no owner") else 0], (at, how))  # (in the turn it's seen whose it's noted to be, and the rest right after)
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
    wait = m.LAST_WAIT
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
                m.LAST_WAIT = 0.05
                backs.append(Holds().__enter__().__exit__)
            else:
                backs.append(no_room())
            was = f.read_bytes() if f else None
            try:
                run(P()._close_notice(a))
            finally:
                m.LAST_WAIT = wait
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
    for fails in (no_room, lambda: cant(m.NOTICES)):  # (nor as they're to be taken off, or with no room for it: this game's stays, and nobody's told)
        a, opens = closed_first()
        with bench("turn over", lambda: (opens(1), fails())[1]) as (P, told):  # noqa: B023
            run(P()._close_notice(a))
        eq([told, set(marks(a))], [[], {"launch", "close"}])
    a, opens = closed_first()  # (nor is another one that's there by then: a process of an earlier version takes no turns)

    def another():
        opens(1)
        m.NOTICES.write_text(json.dumps({**OTHERS, str(a): {"close": 9}}))
    with bench("turn over", another) as (P, told):
        run(P()._close_notice(a))
    eq([told, marks(a)], [[], {"close": 9}])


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


@test
@no_tries()
def an_improvement_for_the_game_that_was_played():
    """What a session taught is noted, and before it's told the shortcut opens another game (seen or not), or it can't be told which. It isn't told, and what was learned is the first game's all the same. With no change, or there and back, or with Steam only saving its list, it's told once"""
    c = {"plugged": False, "where": {"device": "generic", "screen": "own", "size": None}, "version": "p"}
    rec = {"opt": L.GOAL, "target": 60, "fps": 40, "limit": 15, "w": 14, "ctx0": c, "ctx1": c}
    learned = {}
    for owned in (True, False):  # (whose it was, said by the close; or as it begins)
        for at in ("noted", "saving"):
            for how in ("seen", "not seen", "no owner", "no list", "there and back", "Steam saves its list", "neither"):
                a, opens = closed_first()
                told, been, backs, real = [], [], [], m._update_tune

                def now(name):
                    if name == at and not been:  # noqa: B023
                        been.append(1)  # noqa: B023
                        if how == "Steam saves its list":  # noqa: B023
                            backs.append(not_whole())  # noqa: B023
                        else:
                            backs.append(becomes(a, opens, how))  # noqa: B023

                class P(m.Plugin):
                    async def _notice(self, appid, d):
                        told.append((d["kind"], d["change"]))  # noqa: B023

                    async def _shortcuts_whole(self, appid):
                        now("saving")  # noqa: B023
                        if how == "Steam saves its list":  # (it ends)  # noqa: B023
                            backs.pop()()  # noqa: B023

                def updates(*x, **k):
                    real(*x, **k)  # noqa: B023
                    now("noted")  # noqa: B023
                    return {"kind": "made up"}
                m._update_tune = updates
                try:
                    run(P()._learn_from(a, rec, **({"owner": m._standing(a)} if owned else {})))
                finally:
                    m._update_tune = real
                    for x in backs:
                        if x:
                            x()
                sure = how in ("there and back", "Steam saves its list", "neither")
                eq([been, told], [[1], [("improve", {"kind": "made up"})] if sure else []], (owned, at, how))
                opens(0), T.look(a)
                learned[owned, at, how] = {g: {k: v for k, v in x.items() if k != "at"} for g, x in (m._load_tune().get(str(a)) or {}).items()}  # (but when)
    usual = learned[True, "noted", "neither"]
    assert usual, "it learned something"
    eq({k: v for k, v in learned.items() if v != usual}, {}, f"the same is learned, told or not: {usual}")


@test
@no_tries()
def what_was_applied_of_the_game_that_was_closed():
    """The graphics are looked at and noted, and before it's told the shortcut opens another game (seen or not), or it can't be told which. It isn't told, and what was counted is the first game's all the same. With no change, or there and back, or with Steam only saving its list, it's told once"""
    noted = {}
    for at in ("labels", "saving"):
        for how in ("seen", "not seen", "no owner", "no list", "there and back", "Steam saves its list", "neither"):
            a, opens, files = shortcut()
            m._set_last(a, gfx_pending=None, gfx_waits=None)
            before = files[0].read_text()
            assert run(m.Plugin().apply_graphics(a, L.GOAL))["ok"]
            rec = m._get_applied(a)
            m._save_applied(a, {**rec, "at": 1_700_000_000.5})  # (a while ago)
            files[0].write_text(before)  # (the game put its own back as it opened)
            owner, told, been, backs = m._standing(a), [], [], []

            def now(name):
                if name == at and not been:  # noqa: B023
                    been.append(1)  # noqa: B023
                    backs.append(not_whole() if how == "Steam saves its list" else becomes(a, opens, how))  # noqa: B023

            class P(m.Plugin):
                def _watch_graphics(self, *x):
                    pass  # (what it saw is given)

                async def _shortcuts_whole(self, appid):
                    now("saving")  # noqa: B023
                    if how == "Steam saves its list" and backs:  # (it ends)  # noqa: B023
                        backs.pop()()  # noqa: B023

            async def gone():
                return bool(m._changed_since(a, owner))  # noqa: B023

            async def emit(name, what, appid, d):
                told.append((what, json.loads(d)))  # noqa: B023

            def reads(appid):
                if sys._getframe(1).f_code.co_name == "_check_graphics":
                    now("labels")  # noqa: B023
                return real[1](appid)  # noqa: B023
            p, rows = P(), m._compare_applied(a, m._get_applied(a))
            assert p._still_theirs(a), "(as it's opened: this process knows whose it is)"
            p._gfx = {a: {"t0": 1_700_000_100, "first": {x["key"]: 1_700_000_101 for x in rows}, "times": {}}}
            real = m.decky.emit, m._read_profile_file
            m.decky.emit, m._read_profile_file = emit, reads
            try:
                ok = run(p._check_graphics(a, gone))
            finally:
                m.decky.emit, m._read_profile_file = real
                for x in backs:
                    if x:
                        x()
            sure = how in ("there and back", "Steam saves its list", "neither")
            eq([ok, been, [(what, d["by"], d["n_game"], d["total"]) for what, d in told]], [True, [1], [("status", "game", len([x for x in rows if not x["kept"]]), len(rows))]  # (one was as it's written already)
                if sure else []], (at, how))
            opens(0), T.look(a)
            x = m._get_last(a)
            noted[at, how] = [{k: x.get(k) for k in ("verified", "total", "confidence", "game_suspects", "suspected_at", "game_sets")}, m._get_applied(a)["known"]]
    usual = noted["labels", "neither"]
    assert usual[0]["game_suspects"] and usual[1] and usual[0]["total"], usual
    eq({k: v for k, v in noted.items() if v != usual}, {}, f"the same is noted, told or not: {usual}")


OTHER = 99  # a Steam game, that's opened meanwhile


def as_before(self, appid, what, at=None):
    """The mark as it was put: with no turn, over what was read before"""
    d = json.loads(m.NOTICES.read_text())
    d.setdefault(str(appid), {})[what] = int(time.time())
    m._write_atomic(m.NOTICES, json.dumps(d))


def closes(a, opens=None):
    """The whole notice of its first close; with `opens`, the shortcut changes once it's marked, so that the mark's taken off. → what's told"""
    with bench("turn over" if opens else None, lambda: opens(1)) as (P, told):
        run(P()._close_notice(a))
    return list(told)


@test
@no_tries()
def two_processes_mark_at_once():
    """One has read everybody's marks and is to write them, stopped there, and the other one goes to write its own: it waits, and both marks are there, whichever is first; also as a mark is taken off. With no turn (as it was) one of the two is lost: the bench does tell"""
    for first in ("close", "launch", "off"):
        for turns in (True, False):
            a, opens = closed_first()
            at, on, there = Gate(), Gate(), Gate()

            def close(says, stop):
                if first == "off":
                    def off(self, *x):  # (only that one's stopped, not the mark before it)
                        stop()
                        return real(self, *x)
                    real, m.Plugin._notice_unmark = m.Plugin._notice_unmark, off
                else:
                    stop()
                says(closes(a, opens if first == "off" else None))  # noqa: B023

            def launch(says, stop):
                if not turns:  # noqa: B023
                    m.Plugin._notice_mark = as_before
                stop()
                m.Plugin()._notice_mark(OTHER, "launch"), says("marked")

            def stopped():
                stops_at(m, "_write_own" if turns or first != "launch" else "_write_atomic", at, on)  # noqa: B023

            def waits():
                m.LAST_WAIT = T.WAIT
                says_if_it_waits(there)  # noqa: B023
            one, two = (launch, close) if first == "launch" else (close, launch)
            A, B = Backend(lambda says: one(says, stopped)), None  # noqa: B023
            try:
                at.wait()
                B = Backend(lambda says: two(says, waits))  # noqa: B023
                if turns:
                    there.wait(), on.open()
                    said = [A.end(), B.end()]
                else:
                    done = B.end()  # (nothing keeps it waiting)
                    on.open()
                    said = [A.end(), done]
            finally:
                for x in (A, B):
                    if x:
                        x.kill()
                for g in (at, on, there):
                    g.close()
            its, other = [["first_close"]] if first != "off" else [[]], ["marked"]
            eq(said, [[other], [its]] if first == "launch" else [[its], [other]], (first, turns))
            left = [set(marks(a)), set(json.loads(m.NOTICES.read_text()).get(str(OTHER), {}))]
            whole = [{"launch"} if first == "off" else {"launch", "close"}, {"launch"}]
            if turns:
                eq(left, whole, first)
            else:
                eq(left, [{"launch"}, {"launch"}] if first == "launch" else [whole[0], set()], (first, "as it was, one's lost"))
            eq([x for x in os.listdir(m.NOTICES.parent) if "notices" in x], ["notices.json"], "no temporary file's left")


class Watched:
    """_LAST_LOCK, that says who has to wait for it"""

    def __init__(self, real, waited):
        self.real, self.waited = real, waited

    def __enter__(self):
        if not self.real.acquire(blocking=False):
            self.waited.set()
            self.real.acquire()

    def __exit__(self, *x):
        self.real.release()


@test
@no_tries()
def two_threads_mark_at_once():
    """The same in one process: another game's launch as the close is to write, and the close as the launch is to. With no turn, the launch's is over before the close writes, and lost"""
    for first in ("close", "launch"):
        for turns in (True, False) if first == "close" else (True,):
            a, _ = closed_first()
            waited, over, bad, threads, been = threading.Event(), threading.Event(), [], [], []
            write, lock, mark = m._write_own, m._LAST_LOCK, m.Plugin._notice_mark

            def work(f):
                try:
                    f()
                except BaseException as e:  # noqa: BLE001
                    bad.append(e)  # noqa: B023
                finally:
                    over.set(), waited.set()  # noqa: B023
            told = []

            def other():
                if first == "close":  # noqa: B023
                    (mark if turns else as_before)(m.Plugin(), OTHER, "launch")  # noqa: B023
                else:
                    told.extend(closes(a))  # noqa: B023

            def writes(path, *x, **k):
                if path == m.NOTICES and not been:  # noqa: B023
                    been.append(1)  # noqa: B023
                    x_ = threading.Thread(target=work, args=(other,))  # noqa: B023
                    threads.append(x_), x_.start()  # noqa: B023
                    assert waited.wait(T.WAIT)  # noqa: B023
                    been.append(over.is_set())  # noqa: B023
                return write(path, *x, **k)  # noqa: B023
            m._write_own, m._LAST_LOCK = writes, Watched(lock, waited)
            try:
                if first == "close":
                    told.extend(closes(a))
                else:
                    m.Plugin()._notice_mark(OTHER, "launch")
                for x in threads:
                    x.join(T.WAIT)
            finally:
                m._write_own, m._LAST_LOCK = write, lock
            eq([bad, any(x.is_alive() for x in threads), been, told], [[], False, [1, not turns], ["first_close"]], (first, turns))
            eq([set(marks(a)), set(json.loads(m.NOTICES.read_text()).get(str(OTHER), {}))], [{"launch", "close"}, {"launch"} if turns else set()], (first, turns))


@test
@no_tries()
def the_loop_goes_on_as_another_has_the_turn():
    """Another process has the records as a first close is to be marked, as the mark's taken off, and as a game opens: the event loop goes on meanwhile (it's what makes the other one let go), and it ends as ever"""
    for what in ("close", "off", "launch"):
        a, opens = closed_first()
        there = Gate()

        def work(says):
            m.LAST_WAIT, held = T.WAIT, []
            says_if_it_waits(there)  # noqa: B023

            def hold():
                held.append(Holds().__enter__())

            async def lets_go(it):
                loop, seen = asyncio.get_running_loop(), asyncio.Event()
                loop.add_reader(there.r, seen.set)  # noqa: B023
                await asyncio.wait_for(seen.wait(), T.WAIT)
                loop.remove_reader(there.r), held[0].__exit__()  # noqa: B023
                return await it
            if what == "launch":  # noqa: B023
                m.NOTICES.write_text(json.dumps(OTHERS)), hold()
                says(launched(a, lets_go))  # noqa: B023
            else:
                at = "optimized" if what == "close" else "turn over"  # noqa: B023
                with bench(at, lambda: (hold(), opens(1) if what == "off" else None)[1]) as (P, told):  # noqa: B023
                    async def both():
                        await lets_go(asyncio.ensure_future(P()._close_notice(a)))  # noqa: B023
                    run(both())
                says(told)
        A = Backend(work)
        try:
            eq(A.end(), [[{"close": ["first_close"], "off": [], "launch": ["learning"]}[what]]], what)
        finally:
            A.kill(), there.close()
        eq(set(marks(a)), {"close": {"launch", "close"}, "off": {"launch"}, "launch": {"launch"}}[what], what)


def launched(a, through=None) -> list:
    """A game's launch notice, with something to optimize. → what's told"""
    told = []

    class P(m.Plugin):
        async def _notice(self, appid, d):
            told.append(d["kind"])

        async def _eval_safe(self, *x, **k):
            return {"state": {"code": "none"}}
    was, m.LAUNCH_NOTICE_S, m._has_goals = (m.LAUNCH_NOTICE_S, m._has_goals), 0, lambda *x: True
    p = P()
    p._sessions = {a: {}}

    async def go():
        it = asyncio.ensure_future(p._launch_notice(a))
        await (through(it) if through else it)
    try:
        run(go())
    finally:
        m.LAUNCH_NOTICE_S, m._has_goals = was
    return told


@test
@no_tries()
def a_launch_with_marks_that_cant_be_read_or_written():
    """They aren't taken for none: nobody's is lost, and that SweetSpot is getting to know a game isn't told again to who was told, nor to who couldn't be noted; it's told once they can. What's told at every launch is told all the same"""
    wait = m.LAST_WAIT
    for how in ("unreadable", "not whole", "not marks", "held", "no room"):
        for optimized in (False, True):
            a, _ = closed_first()
            m.NOTICES.write_text(json.dumps(OTHERS))
            if optimized:
                m._set_last(a, preset=L.GOAL)
            whole = m.NOTICES.read_bytes()
            if how in ("not whole", "not marks"):
                m.NOTICES.write_bytes(whole[:-3] if how == "not whole" else b"[1]")
            was = m.NOTICES.read_bytes()
            back = cant(m.NOTICES) if how == "unreadable" else no_room() if how == "no room" else Holds().__enter__().__exit__ if how == "held" else lambda: None
            m.LAST_WAIT = 0.05 if how == "held" else wait
            try:
                told = launched(a)
            finally:
                m.LAST_WAIT = wait
                back()
            eq([told, m.NOTICES.read_bytes() == was], [["status"] if optimized else [], True], (how, optimized))
            m.NOTICES.write_bytes(whole)
            eq([launched(a), launched(a)], [["status"]] * 2 if optimized else [["learning"], ["status"]], (how, optimized))
            eq(set(marks(a)), {"launch"}, (how, optimized))


@test
@no_tries()
def getting_to_know_it_is_told_once():
    """Two processes at the same launch: one of them tells it"""
    a, _ = closed_first()
    m.NOTICES.write_text(json.dumps(OTHERS))
    at, on, there = Gate(), Gate(), Gate()

    def waits(says):
        m.LAST_WAIT = T.WAIT
        says_if_it_waits(there), says(launched(a))
    A, B = Backend(lambda says: (stops_at(m, "_write_own", at, on), says(launched(a)))), None
    try:
        at.wait()
        B = Backend(waits)
        there.wait(), on.open()
        eq([A.end(), B.end()], [[[["learning"]]], [[["status"]]]])
    finally:
        for x in (A, B):
            if x:
                x.kill()
        for g in (at, on, there):
            g.close()
    eq(set(marks(a)), {"launch"})


@test
@no_tries()
def a_launch_thats_over_by_the_time_its_told():
    """As its moment's waited for, as it's to be marked, in its turn, once it's marked, as the game's state is worked out or as Steam's list is waited for, the game's closed, or it's being closed, closed and opened again, or the shortcut opens another one (seen or not), or it can't be told which. Nothing's told of that session, its mark's taken off (one from before isn't, nor anybody else's), and whoever's opened next has its own notice. With no change, it's told as ever.
    What happens, happens on the event loop, with the thread stopped there"""
    for kind in ("learning", "status", "status, marked before"):
        for at in ("waiting", "to be marked", "in the turn", "marked", "looking") + (("state",) if kind != "learning" else ()):
            for how in ("closed", "closing", "opened again", "not seen", "seen", "no owner", "no list", "neither"):
                if at == "in the turn" and how in ("seen", "no owner"):
                    continue  # (its data can't change hands inside it, and whose it is has been read by then)
                case = kind, at, how
                a, opens = closed_first()
                before = {"launch": 3} if "before" in kind else {}
                m.NOTICES.write_text(json.dumps({**OTHERS, str(a): before} if before else OTHERS))
                if kind != "learning":
                    m._set_last(a, preset=L.GOAL)
                there, go, been, backs, told, looked, written, write = threading.Event(), threading.Event(), [], [], [], [], [], m._write_own

                def writes(path, *x, **k):
                    written.extend([1] if path == m.NOTICES else [])  # noqa: B023
                    return write(path, *x, **k)  # noqa: B023

                def new():
                    return {"owner": m._session_owner(a)}  # noqa: B023

                def happens():
                    if how in ("closed", "opened again"):  # noqa: B023
                        p._sessions.pop(a)  # noqa: B023
                        if how == "opened again":  # noqa: B023
                            p._sessions[a] = new()  # noqa: B023
                            backs.append(asyncio.ensure_future(p._launch_notice(a)))  # noqa: B023
                    elif how == "closing":  # noqa: B023
                        p._sessions[a]["closing"] = True  # (as _look_at_close: it's there till the close is over)  # noqa: B023
                    elif how != "neither":  # noqa: B023
                        backs.append(becomes(a, opens, how))  # noqa: B023

                def now(name, thread=True):
                    if name != at or been:  # noqa: B023
                        return
                    been.append(1)  # noqa: B023
                    if thread:
                        there.set()  # noqa: B023
                        assert go.wait(T.WAIT)  # noqa: B023
                    else:
                        happens()  # noqa: B023

                class P(m.Plugin):
                    async def _notice(self, appid, d):
                        told.append([d["kind"], asyncio.current_task() is first[0]])  # noqa: B023

                    def _launch_mark(self, *x):
                        now("to be marked")  # noqa: B023
                        out = super()._launch_mark(*x)
                        now("marked")  # noqa: B023
                        return out

                    def _notice_mark(self, *x):
                        now("in the turn")  # noqa: B023
                        return super()._notice_mark(*x)

                    async def _shortcuts_whole(self, appid):
                        looked.extend([1] if asyncio.current_task() is first[0] else [])  # noqa: B023
                        now("looking", False)  # noqa: B023

                    async def _eval_safe(self, *x, **k):
                        now("state", False)  # noqa: B023
                        return {"state": {"code": "none"}}
                was, m.LAUNCH_NOTICE_S, m._has_goals = (m.LAUNCH_NOTICE_S, m._has_goals), 0, lambda *x: True
                m._write_own = writes
                p, first = P(), []
                p._sessions = {a: new()}

                async def go_on():
                    first.append(asyncio.ensure_future(p._launch_notice(a)))  # noqa: B023
                    if at == "waiting":  # noqa: B023
                        await asyncio.sleep(0)  # (it knows its session by now)
                        now("waiting", False)  # noqa: B023
                    if at in ("to be marked", "in the turn", "marked"):  # noqa: B023
                        until = time.monotonic() + T.WAIT
                        while not there.is_set():  # noqa: B023
                            assert time.monotonic() < until, "it never got there"
                            await asyncio.sleep(0.001)
                        happens()  # noqa: B023
                        for _ in range(20):  # (the one that's opened again gets as far as it can)
                            await asyncio.sleep(0)
                        go.set()  # noqa: B023
                    await first[0]  # noqa: B023
                    if how == "opened again":  # noqa: B023
                        await backs.pop()  # noqa: B023
                try:
                    run(go_on())
                    for x in backs:
                        if x:
                            x()
                    usual = kind.split(",")[0]
                    eq([been, told], [[1], [[usual, True]] if how == "neither" else [[usual, False]] if how == "opened again" else []], case)
                    eq(marks(a), before if before or how not in ("neither", "opened again") else {"launch": marks(a).get("launch")}, case)
                    if at != "looking" and how in ("closed", "closing", "opened again"):
                        eq(looked, [], (case, "one that's over doesn't wait for Steam's list"))
                    if not before and at in ("waiting", "to be marked") and how in ("closed", "closing", "seen", "no owner"):
                        eq(written, [], (case, "nothing's written of one that's known to be over"))
                    if how in ("closed", "closing", "not seen", "seen"):  # whoever's opened next
                        T.look(a)
                        told.clear()
                        p._sessions[a], first[0] = new(), None
                        run(p._launch_notice(a))
                        eq([x[0] for x in told], ["learning" if not before and (kind == "learning" or how not in ("closed", "closing")) else "status"], (case, "the next one"))
                        eq(set(marks(a)), {"launch"}, case)
                finally:
                    m.LAUNCH_NOTICE_S, m._has_goals = was
                    m._write_own = write
                    go.set()


@test
@no_tries()
def a_launch_as_the_watcher_opens_it():
    """The session's as _on_start makes it: a shortcut nobody has looked at before, one that's known, and a Steam game. Getting to know it, and then its state, at each launch"""
    def never_seen():
        a = 3190700001
        T.two_programs(a, f"first{a}", f"second{a}")
        assert str(a) not in json.loads(m.INSTALLS.read_text()), "nobody has looked at it"
        return a
    for which in (lambda: closed_first()[0], lambda: 4242003, never_seen):  # (each made as its turn comes: Steam's list is only of the last one)
        a = which()
        m.NOTICES.write_text(json.dumps(OTHERS))
        told = []

        class P(m.Plugin):
            async def _notice(self, appid, d):
                told.append(d["kind"])  # noqa: B023

            async def _eval_safe(self, *x, **k):
                return {"state": {"code": "none"}}
        was, m.LAUNCH_NOTICE_S, m._has_goals = (m.LAUNCH_NOTICE_S, m._has_goals), 0, lambda *x: True

        async def opened(p):
            p._watch_ticked = True  # (it wasn't open already as the plugin was loaded)
            await p._on_start(a)  # noqa: B023
            for x in [x for x in asyncio.all_tasks() if getattr(x.get_coro(), "__name__", "") == "_launch_notice"]:
                await x
        try:
            for _ in range(2):
                run(opened(P()))
        finally:
            m.LAUNCH_NOTICE_S, m._has_goals = was
        eq([told, set(marks(a))], [["learning", "status"], {"launch"}], a)


@test
def nobody_else_writes_them():
    """Every write goes by _change_notices: nothing else has the file's name next to something that writes"""
    import ast
    from pathlib import Path
    tree = ast.parse(Path(m.__file__).read_text())
    who = set()
    for f in ast.walk(tree):
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for c in ast.walk(f):
                if isinstance(c, ast.Call) and getattr(c.func, "id", getattr(c.func, "attr", "")) not in ("_read_whole",) and any(isinstance(x, ast.Name) and x.id == "NOTICES" for x in c.args):
                    who.add(f.name)
                if isinstance(c, ast.Attribute) and isinstance(c.value, ast.Name) and c.value.id == "NOTICES" and c.attr != "name":
                    who.add(f.name)
    eq(who, {"_change_notices"})


def main():
    bad = 0
    for f in TESTS:
        if sys.argv[1:] and f.__name__ not in sys.argv[1:]:
            continue
        try:
            f()
            eq((m._has_goals, m._optimized_preset, m._write_own, m._update_tune, m._last_file), REAL, "all put back")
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
