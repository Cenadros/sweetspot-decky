"""What's told as a game closes, as the shortcut opens another one meanwhile: the notice of a first close (Plugin._close_notice) and its mark, that there's an improvement to try (_learn_from), and what's left of what was applied (_check_graphics). They're of the game that was closed, or there are none.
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
REAL = m._has_goals, m._optimized_preset, m._write_atomic, m._update_tune, m._last_file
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
        for x in backs:  # (first: what they put back may be this one's own)
            if x:
                x()
        m._has_goals, m._optimized_preset, m._write_atomic = was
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


def main():
    bad = 0
    for f in TESTS:
        if sys.argv[1:] and f.__name__ not in sys.argv[1:]:
            continue
        try:
            f()
            eq((m._has_goals, m._optimized_preset, m._write_atomic, m._update_tune, m._last_file), REAL, "all put back")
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
